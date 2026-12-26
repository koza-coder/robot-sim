# setup_libero_pro.py (Claude 2026-12-26): LIBERO-PRO for robot-sim, all inside this folder: source (pinned commit, about 0.35 GB download, 0.65 GB on disk),
# the task files of its 16 sets (pinned Hugging Face version, every file checked against its hash), its own config, one test picture.
# Needs the LIBERO setup (its Python environment). Run again = keeps the source, checks the task files. usage: python setup_libero_pro.py
import concurrent.futures as cf, hashlib, json, os, re, shutil, sys, urllib.parse, urllib.request, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); PRO = os.path.join(ROOT, 'LIBERO-PRO')
COMMIT = 'eafdb809426b13153aa1e4c42d6601844217dfec'
HF, NAME, REV = 'https://huggingface.co/', 'datasets/zhouxueyang/LIBERO-Pro', 'c86fc3b8293185a6f373677018ff3e37f8391602'
PKG = os.path.join(PRO, 'libero', 'libero')


def get(url):
    for k in range(4):
        try:
            return urllib.request.urlopen(url, timeout=60).read()
        except OSError as e:
            err = e
    raise err


def source():
    done = os.path.join(PRO, 'SOURCE-OK.txt')
    if os.path.exists(done) and open(done).read().strip() == COMMIT:
        print('source: already there'); return
    z = os.path.join(ROOT, 'libero-pro.zip'); print('downloading LIBERO-PRO (about 0.35 GB) ...', flush=True)
    with urllib.request.urlopen('https://codeload.github.com/Zxy-MLlab/LIBERO-PRO/zip/' + COMMIT, timeout=120) as r, open(z, 'wb') as f:
        shutil.copyfileobj(r, f, 1 << 20)
    if os.path.isdir(PRO):
        shutil.rmtree(PRO)
    top = 'LIBERO-PRO-' + COMMIT + '/'; n = 0
    with zipfile.ZipFile(z) as a:  # only the package and the licence; no notebooks, scripts, images
        for i in a.infolist():
            name = i.filename[len(top):]
            if i.is_dir() or not (name.startswith('libero/') or name == 'LICENSE') or '..' in name.split('/'):
                continue
            p = os.path.join(PRO, *name.split('/')); os.makedirs(os.path.dirname(p), exist_ok=True)
            with a.open(i) as s, open(p, 'wb') as d:
                shutil.copyfileobj(s, d)
            n += 1
    os.remove(z); open(done, 'w').write(COMMIT); print('source:', n, 'files')


def right(data, f):
    return hashlib.sha256(data).hexdigest() == f['lfs']['oid'] if f.get('lfs') else hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest() == f['oid']


def task_file(f):
    if not re.fullmatch(r'(bddl|init)_files/libero_\w+/[\w.\-]+', f['path']):
        raise SystemExit('FAILED: unexpected file name ' + f['path'])
    p = os.path.join(PKG, *f['path'].split('/'))
    if os.path.exists(p) and right(open(p, 'rb').read(), f):
        return 0
    data = get('%s%s/resolve/%s/%s' % (HF, NAME, REV, urllib.parse.quote(f['path'])))
    if not right(data, f):
        raise SystemExit('FAILED: hash of ' + f['path'])
    os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'wb').write(data)
    return 1


def tasks():
    folders = ['%s/libero_%s_%s' % (k, s, v) for k in ('bddl_files', 'init_files') for s in ('spatial', 'object', 'goal', '10') for v in ('lan', 'object', 'swap', 'task')]
    with cf.ThreadPoolExecutor(8) as x:
        files = [f for l in x.map(lambda d: json.loads(get('%sapi/%s/tree/%s/%s' % (HF, NAME, REV, d))), folders) for f in l if f['type'] == 'file']
        new = sum(x.map(task_file, files))
    if len(files) != 320:
        raise SystemExit('FAILED: %d task files, not 320' % len(files))
    print('task files: 320,', new, 'new')


def config():
    c = os.path.join(ROOT, 'libero-pro-config'); os.makedirs(c, exist_ok=True)
    os.makedirs(os.path.join(PRO, 'libero', 'datasets'), exist_ok=True)  # empty; LIBERO warns without it
    q = {'assets': 'assets', 'bddl_files': 'bddl_files', 'benchmark_root': '', 'datasets': '../datasets', 'init_states': 'init_files'}
    with open(os.path.join(c, 'config.yaml'), 'w', encoding='utf-8') as f:  # JSON strings are valid YAML, also with backslashes
        f.writelines('%s: %s\n' % (k, json.dumps(os.path.normpath(os.path.join(PKG, v)))) for k, v in q.items())
    os.environ['LIBERO_CONFIG_PATH'] = c


def picture():
    sys.path[:0] = [os.path.join(ROOT, 'vla-eval', 'eval'), os.path.join(ROOT, 'classic-renderer')]
    import libero_pro; libero_pro.install()
    import gymnasium as gym, numpy as np
    from PIL import Image
    env = gym.make('libero_object_task/task_0').unwrapped; env.reset()
    img = env._env.env._get_observations()['agentview_image'][::-1]; text = env.task_description; env.close()
    out = os.path.join(HERE, 'render-test-pro.png'); Image.fromarray(np.ascontiguousarray(img)).save(out)
    if 'cream cheese' not in text or img.mean() < 5:
        raise SystemExit('FAILED: test picture, instruction "%s", brightness %.1f' % (text, img.mean()))
    print('test picture:', out, '- instruction:', text)


source(); tasks(); config(); picture(); print('ALL OK - LIBERO-PRO is ready: run-gui.bat, Watch episodes, field "Change".')
