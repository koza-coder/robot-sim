# gr00t_n16.py: GR00T N1.6 at the vision size its checkpoint was trained with (252 px, 81 image tokens per camera).
# The published gr00tn1d6-libero.gguf was converted at vla.cpp's default 224 px (64 tokens).
# usage: python gr00t_n16.py <gr00tn1d6-libero.gguf> <new file>    writes a 252 px copy (needs numpy only)
# run_client.py / interactive.py call install(<model file>), which sets the client to the size stored in the model file.
import os, struct, sys

SIDE, PATCH = 252, 14
SCALAR = {0: 'B', 1: 'b', 2: 'H', 3: 'h', 4: 'I', 5: 'i', 6: 'f', 7: '?', 10: 'Q', 11: 'q', 12: 'd'}


def read_header(f):
    """-> header bytes, {kv name: (position, type, value)} (scalars only), {tensor: (dims position, dims, type, offset position, offset)}, data start"""
    f.seek(0)
    b, p = f.read(64 << 20), 0

    def num(c):
        nonlocal p
        v = struct.unpack_from('<' + c, b, p)[0]
        p += struct.calcsize('<' + c)
        return v

    def text():
        nonlocal p
        n = num('Q')
        p += n
        return b[p - n:p].decode('utf8', 'replace')

    def value(t):
        nonlocal p
        if t == 8:
            return text()
        if t == 9:
            e, n = num('I'), num('Q')
            if e in SCALAR:
                p += n * struct.calcsize(SCALAR[e])
            else:
                for _ in range(n):
                    value(e)
            return None
        return num(SCALAR[t])

    if b[:4] != b'GGUF':
        raise SystemExit('FAILED: not a GGUF file')
    p = 4
    num('I')
    nt, nk = num('Q'), num('Q')
    kv, ten = {}, {}
    for _ in range(nk):
        k, t = text(), num('I')
        kv[k] = (p, t, value(t))
    for _ in range(nt):
        k, nd = text(), num('I')
        dp = p
        dims = [num('Q') for _ in range(nd)]
        t = num('I')
        ten[k] = (dp, dims, t, p, num('Q'))
    al = kv['general.alignment'][2] if 'general.alignment' in kv else 32
    start = (p + al - 1) // al * al
    return bytearray(b[:start]), kv, ten, start


def resize_table(raw, grid):
    """BF16 position table, native square grid -> grid x grid, bilinear (align_corners=False), as SiglipVisionEmbeddings does"""
    import numpy as np
    u = np.frombuffer(raw, dtype='<u2').astype(np.uint32) << 16
    t = u.view(np.float32).reshape(-1, 1152)
    n = int(round(len(t) ** 0.5))
    x = np.clip((np.arange(grid) + 0.5) * n / grid - 0.5, 0, n - 1)
    lo = np.floor(x).astype(int)
    hi, w = np.minimum(lo + 1, n - 1), (x - lo).astype(np.float32)
    m = np.zeros((grid, n), np.float32)
    m[np.arange(grid), lo] += 1 - w
    m[np.arange(grid), hi] += w
    r = np.einsum('ai,bj,ijc->abc', m, m, t.reshape(n, n, -1)).astype(np.float32).reshape(grid * grid, -1)
    v = np.ascontiguousarray(r).view(np.uint32)
    return ((v + 0x7fff + ((v >> 16) & 1)) >> 16).astype('<u2').tobytes()  # round to nearest even, as torch


def patch_header(h, kv, ten):
    """header for SIDE px -> (offset, old bytes, new bytes) of the position table in the data part"""
    grid = SIDE // PATCH
    a = 'gr00t_n1_6.'
    if a + 'image_size' not in kv:
        raise SystemExit('FAILED: not a GR00T N1.6 model')
    if kv[a + 'image_size'][2] != 224:
        raise SystemExit('FAILED: the model is not a 224 px one (image_size %s)' % kv[a + 'image_size'][2])
    for k, v in (('image_size', SIDE), ('vit_num_patches', grid * grid), ('n_img_tokens', (grid // 2) ** 2)):
        struct.pack_into('<' + SCALAR[kv[a + k][1]], h, kv[a + k][0], v)
    dp, dims, t, _, off = ten['vit.pos_embd']
    if dims != [1152, 256] or t != 30:
        raise SystemExit('FAILED: unexpected position table %s type %s' % (dims, t))
    struct.pack_into('<Q', h, dp + 8, grid * grid)
    old, new = 1152 * 256 * 2, 1152 * grid * grid * 2  # both multiples of 32: no padding changes
    for _, _, _, op, o in ten.values():
        if o > off:
            struct.pack_into('<Q', h, op, o + new - old)
    return off, old, new


def convert(src, dst):
    if os.path.exists(dst):
        raise SystemExit('FAILED: %s exists' % dst)
    with open(src, 'rb') as f:
        h, kv, ten, start = read_header(f)
        off, old, new = patch_header(h, kv, ten)
        size = os.path.getsize(src)
        tmp = dst + '.part'
        with open(tmp, 'wb') as g:
            g.write(h)
            f.seek(start)
            left = off
            while left:
                c = f.read(min(left, 16 << 20))
                g.write(c)
                left -= len(c)
            g.write(resize_table(f.read(old), SIDE // PATCH))
            done = start + off + old
            while True:
                c = f.read(16 << 20)
                if not c:
                    break
                g.write(c)
                done += len(c)
                print('\r%3d %%' % (100 * done // size), end='', flush=True)
    if os.path.getsize(tmp) != size + new - old:
        raise SystemExit('FAILED: wrong size %d' % os.path.getsize(tmp))
    os.replace(tmp, dst)
    print('\rDONE %s: %d px, %d bytes' % (dst, SIDE, size + new - old))


def image_252(img, target_size, crop_fraction):
    """as NVIDIA's N1.6 eval: pad to square, 256 px, centre crop, back to 256 px (cv2 area), then 252 px (Pillow's default filter)"""
    import cv2
    import numpy as np
    from PIL import Image
    h, w = img.shape[:2]
    s = max(h, w)
    if h != w:
        pad = np.zeros((s, s, 3), dtype=img.dtype)
        pad[(s - h) // 2:(s - h) // 2 + h, (s - w) // 2:(s - w) // 2 + w] = img
        img = pad
    if s != 256:
        img = cv2.resize(img, (256, 256), interpolation=cv2.INTER_AREA)
    n = int(256 * crop_fraction)
    o = (256 - n) // 2
    img = cv2.resize(img[o:o + n, o:o + n], (256, 256), interpolation=cv2.INTER_AREA)
    return np.array(Image.fromarray(img).resize((target_size, target_size)), dtype=np.uint8)


def install(model):
    """client side: image size and token count from the model file; a 224 px model keeps vla.cpp's code path"""
    with open(model, 'rb') as f:
        kv = read_header(f)[1]
    side = kv['gr00t_n1_6.image_size'][2]
    print('GR00T N1.6: %d px, %d image tokens per camera' % (side, (side // 28) ** 2), flush=True)
    if side == SIDE:
        from client import vla_cpp_client as c
        c.ARCH_PRESETS['gr00t_n1_6']['image_size'] = side
        c.VlaCppClient._GR00T_N16_N_TOK_PER_VIEW = (side // 28) ** 2
        c.VlaCppClient._gr00t_n16_image_transform = staticmethod(image_252)


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit(__doc__ or 'usage: python gr00t_n16.py <model.gguf> <new file>')
    convert(sys.argv[1], sys.argv[2])
