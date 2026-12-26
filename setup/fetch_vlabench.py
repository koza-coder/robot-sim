# fetch_vlabench.py (Claude 2026-12-26): downloads the VLABench objects of three tasks (cards, flowers, fruit with plates; 10210 files, 2.9 GB) from Hugging Face, at most 5 files per second because more is refused without an account.
# Run again = continues. usage: fetch_vlabench.py FOLDER
import concurrent.futures as cf, json, os, sys, threading, time, urllib.error, urllib.parse, urllib.request
D = sys.argv[1]; A = 'lerobot/vlabench-assets'; REV = '08d7a4479a55c8fbb89ac0fd6fcf06e53d65b4a4'
PARTS = ['obj/meshes/' + x + '/' for x in ('poker', 'table', 'counters', 'containers', 'flowers', 'fruit', 'tablewares/plates')] + ['obj/assets/', 'scenes/default/']
with urllib.request.urlopen('https://huggingface.co/api/datasets/%s/revision/%s?blobs=true' % (A, REV), timeout=120) as r: L = [(s['rfilename'], s['size']) for s in json.load(r)['siblings']]
W = [x for x in L if x[0].startswith(tuple(PARTS))]; T = [x for x in W if not (os.path.isfile(os.path.join(D, x[0])) and os.path.getsize(os.path.join(D, x[0])) == x[1])]
if len(W) != 10210: sys.exit('FAILED: %d objects listed, 10210 expected' % len(W))
print('objects: %d files missing, %.2f GB, at least %d minutes' % (len(T), sum(s for _, s in T) / 1e9, len(T) / 300), flush=True)
lock = threading.Lock(); nxt = [time.time()]; done = [0]


def get(x):
    n, s = x; p = os.path.join(D, n); os.makedirs(os.path.dirname(p), exist_ok=True)
    for _ in range(8):
        with lock: t = max(nxt[0], time.time()); nxt[0] = t + 0.2
        time.sleep(max(0, t - time.time()))
        try:
            with urllib.request.urlopen('https://huggingface.co/datasets/%s/resolve/%s/%s' % (A, REV, urllib.parse.quote(n)), timeout=120) as r: b = r.read()
            if len(b) != s: continue
            with open(p + '.part', 'wb') as f: f.write(b)
            os.replace(p + '.part', p)
            with lock:
                done[0] += 1
                if done[0] % 1000 == 0: print(done[0], 'of', len(T), time.strftime('%T'), flush=True)
            return True
        except urllib.error.HTTPError as e:
            if e.code == 429:
                with lock: nxt[0] = max(nxt[0], time.time() + int(e.headers.get('Retry-After') or 120))
            else: time.sleep(3)
        except OSError: time.sleep(3)
    return False


with cf.ThreadPoolExecutor(6) as ex: bad = list(ex.map(get, T)).count(False)
if bad: sys.exit('FAILED: %d files missing, run again' % bad)
