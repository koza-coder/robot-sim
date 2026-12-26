# shrink_robocasa.py (Claude 2026-12-26): reduces RoboCasa's surface pictures to at most SIZE pixels (default 512) in place, so a kitchen fits into a Raspberry Pi's memory.
# The robot cameras have 256 pixels. usage: shrink_robocasa.py ASSETS_DIR [SIZE]
import os, sys, concurrent.futures as cf
from PIL import Image
A, S = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 512
def one(p):
    try:
        with Image.open(p) as i:
            if max(i.size) <= S: return 0
            if i.mode == 'P': i = i.convert('RGBA' if 'transparency' in i.info else 'RGB')
            if i.mode not in ('RGB', 'RGBA', 'L', 'LA'): return 'mode %s %s' % (i.mode, p)
            k = S / max(i.size); j = i.resize((max(1, round(i.width * k)), max(1, round(i.height * k))), Image.LANCZOS)
        j.save(p + '.tmp', 'PNG', compress_level=3); os.replace(p + '.tmp', p); return 1
    except Exception as e:
        return 'FAILED %s %r' % (p, e)
if __name__ == '__main__':
    P = [os.path.join(r, n) for d in ('textures', 'generative_textures', 'fixtures', 'objects/lightwheel') for r, _, f in os.walk(os.path.join(A, d)) for n in f if n.lower().endswith('.png')]
    with cf.ProcessPoolExecutor(2) as x: R = list(x.map(one, P, chunksize=8))
    print('pictures', len(P), 'reduced', R.count(1), 'already small', R.count(0)); bad = [r for r in R if isinstance(r, str)]; print(len(bad), 'left as they are', *bad[:5], sep='\n')
