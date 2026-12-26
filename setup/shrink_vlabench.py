# shrink_vlabench.py (Claude 2026-12-26): small copy of VLABench's objects for computers with little memory: pictures at most 512 pixels, .obj shapes with more than FACES faces simplified
# (points in the same small cell become one point; picture coordinates are kept per corner). Other files are copied. The robot cameras of the model have 224 pixels. usage: shrink_vlabench.py FROM TO [FACES 12000]
import os, sys, shutil, concurrent.futures as cf
import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None; A, B = sys.argv[1:3]; N = int(sys.argv[3]) if len(sys.argv) > 3 else 12000


def mesh(p, q):
    v, t, f, head = [], [], [], []
    for l in open(p, errors='replace'):
        if l.startswith('v '): v.append(l.split()[1:4])
        elif l.startswith('vt '): t.append(l.split()[1:3])
        elif l.startswith('f '):
            c = [x.split('/') for x in l.split()[1:]]; c = [(int(x[0]), int(x[1]) if len(x) > 1 and x[1] else 0) for x in c]
            f += [(c[0], c[i], c[i + 1]) for i in range(1, len(c) - 1)]
        elif l[:6] in ('mtllib', 'usemtl') and len(head) < 2: head.append(l)
    if len(f) <= N: return None
    v = np.array(v, float); t = np.array(t, float) if t else None; f = np.array(f); f = np.where(f < 0, f + np.array([len(v), len(t) if t is not None else 0]) + 1, f) - 1; fv, ft = f[..., 0], f[..., 1]
    lo = v.min(0); span = np.ptp(v, 0).max(); a, b = 4, 1024; best = None
    while a <= b:  # finest grid that stays below N faces
        g = (a + b) // 2; k = np.floor((v - lo) / span * g).astype(np.int64); _, inv = np.unique(k[:, 0] * 2000003 + k[:, 1] * 2003 + k[:, 2], return_inverse=True); c = inv[fv]
        keep = (c[:, 0] != c[:, 1]) & (c[:, 1] != c[:, 2]) & (c[:, 0] != c[:, 2]); _, u = np.unique(np.sort(c[keep], 1), axis=0, return_index=True)
        if len(u) <= N: best = (g, inv, c[keep][u], ft[keep][u]); a = g + 1
        else: b = g - 1
    g, inv, c, ct = best; n = inv.max() + 1; w = np.bincount(inv, minlength=n); m = np.stack([np.bincount(inv, v[:, i], n) / w for i in range(3)], 1)
    if len(c) < 100: return 'left as it is (would lose its shape) ' + p
    with open(q, 'w') as o:
        o.writelines(head); o.writelines('v %.6f %.6f %.6f\n' % tuple(x) for x in m)
        if t is not None and ct.min() >= 0:
            u, r = np.unique(ct, return_inverse=True); r = r.reshape(ct.shape) + 1; o.writelines('vt %.6f %.6f\n' % tuple(x) for x in t[u])
            o.writelines('f %d/%d %d/%d %d/%d\n' % (x[0], y[0], x[1], y[1], x[2], y[2]) for x, y in zip(c + 1, r))
        else: o.writelines('f %d %d %d\n' % tuple(x) for x in c + 1)
    return (len(f), len(c), g)


def one(n):
    p, q = os.path.join(A, n), os.path.join(B, n); e = n.lower().rsplit('.', 1)[-1]
    if os.path.exists(q): return 0
    os.makedirs(os.path.dirname(q), exist_ok=True); r = None; tmp = q + '.tmp'
    try:
        if e == 'png':
            with Image.open(p) as i:
                if max(i.size) > 512:
                    if i.mode == 'P': i = i.convert('RGBA' if 'transparency' in i.info else 'RGB')
                    if i.mode in ('RGB', 'RGBA', 'L', 'LA'): k = 512 / max(i.size); i.resize((max(1, round(i.width * k)), max(1, round(i.height * k))), Image.LANCZOS).save(tmp, 'PNG', compress_level=3); r = 1
        elif e == 'obj' and os.path.getsize(p) > 400000: r = mesh(p, tmp)
        if r is None or isinstance(r, str): shutil.copyfile(p, tmp)
        os.replace(tmp, q); return r or 0
    except Exception as x: return 'FAILED %s %r' % (n, x)


if __name__ == '__main__':
    F = sorted((os.path.relpath(os.path.join(r, n), A) for r, _, f in os.walk(A) for n in f if not n.endswith(('.part', '.tmp'))), key=lambda n: -os.path.getsize(os.path.join(A, n)))
    with cf.ProcessPoolExecutor(3) as x: R = list(x.map(one, F, chunksize=1))
    M = [r for r in R if isinstance(r, tuple)]; S = [r for r in R if isinstance(r, str)]
    print('files %d, pictures reduced %d, shapes simplified %d (%d -> %d faces), notes %d' % (len(F), R.count(1), len(M), sum(m[0] for m in M), sum(m[1] for m in M), len(S)), *S[:6], sep='\n'); sys.exit(any(s.startswith('FAILED') for s in S))
