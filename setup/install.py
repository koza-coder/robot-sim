# install.py (Claude 2026-12-27): downloads and sets up the optional packages of robot-sim, everything inside this folder. Standard library only; no PowerShell, no batch files.
# The setup program starts it with the chosen packages; "Add packages" in the launcher and the Start menu opens it with a list to choose from.
# usage: install.py [PACKAGE ...] [--window]      packages: libero, libero-pro, simulators, model:NAME (names: KEYS in classic-renderer/models.py)
# Every finished step is remembered (setup/done/), so running it again continues. Logs: logs/setup-*.log. Exit code: 0 all done, 1 something failed, 2 cancelled.
import os, queue, re, shutil, subprocess, sys, threading, time, urllib.request, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'classic-renderer'))
import models
WIN = os.name == 'nt'; J = os.path.join
UV = J(ROOT, 'tools', 'uv.exe' if WIN else 'uv'); LOGS = J(ROOT, 'logs'); DONE = J(HERE, 'done')
PACKAGES = [('libero', 'LIBERO simulator (scenes, live 3D view, typing commands)', 3000), ('libero-pro', 'LIBERO-PRO: LIBERO with changed wording, objects, positions, tasks', 350),
            ('simulators', 'gym-aloha and Meta-World simulators', 700)]  # name, text, download in MB (about; only for the progress bar)
PACKAGES += [('model:' + k, 'Robot model ' + d[0], sum(f[1] for f in d[4]) / 1e6) for k, d in zip(models.KEYS, models.DOWNLOADS)]
LIBERO = 'https://codeload.github.com/Lifelong-Robot-Learning/LIBERO/zip/8f1084e3132a39270c3a13ebe37270a43ece2a01'
EVAL = 'https://codeload.github.com/VinRobotics/vla.cpp/zip/1012c05'


def python(env):
    return J(env, 'Scripts', 'python.exe') if WIN else J(env, 'bin', 'python')


VENV = J(ROOT, '.venv'); PY = python(VENV); SIM_VENV = J(ROOT, 'simulators', '.venv'); SIM_PY = python(SIM_VENV)


class Stopped(Exception):
    pass


class Installer:
    def __init__(self, say, progress):
        self.say, self.progress = say, progress  # say(line), progress(fraction of everything or None, text)
        self.stop, self.proc, self.log, self.span = False, None, None, (0, 0)  # span = start and share of the running package in the bar
        self.env = dict(os.environ, UV_CACHE_DIR=J(ROOT, 'uv-cache'), UV_PYTHON_INSTALL_DIR=J(ROOT, 'python'), UV_PYTHON_INSTALL_BIN='0', UV_PYTHON_INSTALL_REGISTRY='0', UV_HTTP_TIMEOUT='900',
                        LIBERO_CONFIG_PATH=J(ROOT, 'libero-config'), MUJOCO_GL='wgl' if WIN else 'egl', PYTHONUTF8='1', PYTHONUNBUFFERED='1')
        for k in ('PYTHONHOME', 'PYTHONPATH', 'VIRTUAL_ENV'):
            self.env.pop(k, None)

    def line(self, t):
        self.say(t)
        if self.log:
            self.log.write(t + '\n'); self.log.flush()

    def cancel(self):
        self.stop = True; p = self.proc
        if p and p.poll() is None:
            if WIN:
                subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], capture_output=True, creationflags=0x08000000)
            else:
                p.kill()

    def check(self):
        if self.stop:
            raise Stopped()

    def run(self, cmd, minutes, stdin=None):
        """One program, output line by line into the window and the log; ends it after MINUTES. Returns its output."""
        self.check(); late = []
        self.proc = p = subprocess.Popen(cmd, cwd=ROOT, env=self.env, stdin=subprocess.PIPE if stdin else subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=0x08000000 if WIN else 0)
        t = threading.Timer(minutes * 60, lambda: (late.append(1), self.cancel())); t.daemon = True; t.start()
        if stdin:
            p.stdin.write(stdin); p.stdin.close()
        out = []
        for raw in p.stdout:
            l = raw.decode('utf-8', 'replace').rstrip()
            if l:
                out.append(l); self.line('  ' + l)
        rc = p.wait(); t.cancel(); self.proc = None
        if late:
            self.stop = False; raise RuntimeError('no end after %d minutes' % minutes)
        self.check()
        if rc:
            raise RuntimeError('exit code %d: %s' % (rc, out[-1] if out else 'no output'))
        return '\n'.join(out)

    def step(self, name, text, work):
        mark = J(DONE, name)
        if os.path.exists(mark):
            self.line(text + ': already done'); return
        m = re.search(r'(\d+) of (\d+)', text); self.check(); self.line('== %s  %s' % (text, time.strftime('%H:%M:%S')))
        self.progress(self.span[0] + self.span[1] * (int(m[1]) - 1) / int(m[2]) if m else None, text); work()
        os.makedirs(DONE, exist_ok=True); open(mark, 'w').write(time.strftime('%Y-%m-%d %H:%M:%S'))

    def zip(self, url, name, keep, to):
        """Downloads a source zip and moves its folder KEEP ('' = all) to TO"""
        z, tmp = J(ROOT, name + '.zip'), J(ROOT, 'src-tmp')
        for k in range(4):
            try:
                with urllib.request.urlopen(url, timeout=120) as r, open(z, 'wb') as f:
                    n = 0
                    while True:
                        self.check(); b = r.read(1 << 20)
                        if not b:
                            break
                        f.write(b); n += len(b); self.progress(None, '%s: %.0f MB' % (name, n / 1e6))
                with zipfile.ZipFile(z) as a:
                    shutil.rmtree(tmp, ignore_errors=True); a.extractall(tmp)
                break
            except (OSError, zipfile.BadZipFile) as e:
                if k == 3:
                    raise
                self.line('  %s, once more' % e); time.sleep(5)
        shutil.rmtree(to, ignore_errors=True); os.makedirs(os.path.dirname(to), exist_ok=True)
        shutil.move(J(tmp, os.listdir(tmp)[0], keep) if keep else J(tmp, os.listdir(tmp)[0]), to); shutil.rmtree(tmp, ignore_errors=True); os.remove(z)

    def pip(self, py, *a, minutes=60):
        self.run([UV, 'pip', 'install', '--python', py, *a], minutes)

    def venv(self, d, version):
        if not os.path.exists(python(d)):
            self.run([UV, 'venv', d, '--python', version], 20)

    # LIBERO: the versions that robosuite 1.4 / mujoco 2.3.2 need; same packages and order as vla.cpp's setup_libero.sh, torch for the CPU only
    def libero(self):
        if os.path.exists(J(HERE, 'SETUP-DONE.txt')) and os.path.exists(PY):
            self.line('LIBERO: already installed'); return
        self.step('libero-1-python', 'LIBERO 1 of 7: Python 3.10', lambda: self.venv(VENV, '3.10'))
        self.step('libero-2-source', 'LIBERO 2 of 7: source files', lambda: (self.zip(LIBERO, 'LIBERO source', '', J(ROOT, 'LIBERO')), self.zip(EVAL, 'vla.cpp client', 'eval', J(ROOT, 'vla-eval', 'eval'))))

        def base():
            req = J(HERE, 'req-no-robomimic.txt')  # robomimic pulls egl-probe, which only builds on Linux; the simulator does not use it
            with open(J(ROOT, 'LIBERO', 'requirements.txt'), encoding='utf-8') as f, open(req, 'w', encoding='utf-8') as o:
                o.writelines(l for l in f if 'robomimic' not in l)
            self.pip(PY, '-r', req); self.pip(PY, '--no-deps', 'robomimic==0.2.0')
            self.pip(PY, '-e', J(ROOT, 'LIBERO'), '--config-settings', 'editable_mode=compat')
        self.step('libero-3-packages', 'LIBERO 3 of 7: its Python packages', base)

        def client():
            self.pip(PY, 'lerobot==0.4.3')
            self.pip(PY, 'torch==2.5.1', 'torchvision==0.20.1', '--index-url', 'https://download.pytorch.org/whl/cpu', '--extra-index-url', 'https://pypi.org/simple')
            self.pip(PY, 'pydantic', 'av', 'tianshou==0.5.1', 'tyro', 'pandas', 'dm_tree', 'einops==0.8.1', 'albumentations==1.4.18', 'zmq')
            self.pip(PY, 'transformers==4.51.3', 'msgpack==1.1.0', 'msgpack-numpy==0.4.8', 'gymnasium==0.29.1')
            self.pip(PY, 'pandas==2.0.3', 'pyarrow==12.0.1', 'diffusers==0.30.1', 'numpy==1.26.4', 'mujoco==2.3.2', 'imageio')
            self.run([PY, '-c', "import mujoco, torch, zmq, google.protobuf; print('imports OK', mujoco.__version__, torch.__version__)"], 10)
        self.step('libero-4-client', 'LIBERO 4 of 7: packages of the robot client (the biggest part)', client)

        self.step('libero-pi05', 'pi0.5 tokenizer support', lambda: self.pip(PY, 'sentencepiece==0.2.1'))

        def fixes():
            # robosuite 1.4.0 loads mujoco.dll from its own folder, forces Linux-only drawing and logs to /tmp; macros.py does not read macros_private.py in this version
            sp = self.run([PY, '-c', "import sysconfig; print(sysconfig.get_paths()['purelib'])"], 5).splitlines()[-1].strip(); rs = J(sp, 'robosuite')
            if WIN:
                shutil.copyfile(J(sp, 'mujoco', 'mujoco.dll'), J(rs, 'utils', 'mujoco.dll'))
            with open(J(rs, 'macros.py'), encoding='utf-8') as f:
                t = f.read()
            t = re.sub(r'(?m)^MUJOCO_GPU_RENDERING = True', 'MUJOCO_GPU_RENDERING = False', t); t = re.sub(r'(?m)^FILE_LOGGING_LEVEL = "DEBUG"', 'FILE_LOGGING_LEVEL = None', t)
            with open(J(rs, 'macros.py'), 'w', encoding='utf-8') as f:
                f.write(t)
            with open(J(rs, 'macros_private.py'), 'w') as f:
                f.write('# settings are changed in macros.py (this file only silences the startup warning)\n')
            shutil.copyfile(J(HERE, 'vla_pb2.py'), J(sp, 'vla_pb2.py'))
            self.run([PY, '-c', "import robosuite, robosuite.macros as m; assert m.MUJOCO_GPU_RENDERING is False and m.FILE_LOGGING_LEVEL is None; print('robosuite', robosuite.__version__)"], 10)
        self.step('libero-5-fixes', 'LIBERO 5 of 7: Windows settings', fixes)

        def config():  # LIBERO asks for a dataset folder on its first start; answer N once
            self.run([PY, '-c', "import libero.libero; print('libero config OK')"], 10, stdin=b'N\n')
            if not os.path.exists(J(ROOT, 'libero-config', 'config.yaml')):
                raise RuntimeError('no libero-config/config.yaml')
        self.step('libero-6-config', 'LIBERO 6 of 7: configuration', config)

        def picture():
            if 'RENDER-OK' not in self.run([PY, J(HERE, 'render_test.py')], 15):
                raise RuntimeError('the test picture is black: update the graphics driver')
        self.step('libero-7-picture', 'LIBERO 7 of 7: test picture', picture)
        open(J(HERE, 'SETUP-DONE.txt'), 'w').write(time.strftime('%Y-%m-%dT%H:%M:%S'))

    def libero_pro(self):
        self.step('libero-pro', 'LIBERO-PRO: source, task files, test picture', lambda: self.run([PY, J(HERE, 'setup_libero_pro.py')], 90))

    def simulators(self):
        self.step('simulators-1-python', 'gym-aloha and Meta-World 1 of 3: Python 3.12', lambda: self.venv(SIM_VENV, '3.12'))
        self.step('simulators-2-packages', 'gym-aloha and Meta-World 2 of 3: packages', lambda: self.pip(SIM_PY, '--only-binary', ':all:', '-r', J(HERE, 'requirements-simulators.txt')))

        def draw():
            for s in ('aloha', 'metaworld'):  # says FAILED after 40 steps: no robot model is used here, only drawing and physics
                self.run([SIM_PY, J(ROOT, 'simulators', 'sim_client.py'), s, '--no-model', '--steps', '40', '--out', J(ROOT, 'outputs', 'simulators', 'setup-test')], 15)
        self.step('simulators-3-picture', 'gym-aloha and Meta-World 3 of 3: drawing test', draw)

    def model(self, key, begin, share):
        d = models.DOWNLOADS[models.KEYS.index(key)]; self.line('== Robot model %s  %s' % (d[0], time.strftime('%H:%M:%S')))
        bad = models.fetch(d, J(ROOT, 'models'), lambda f, t: self.progress(begin + share * f, t), lambda: self.stop); self.check()
        if bad:
            raise RuntimeError(bad)
        self.line('  ready, checked')

    def all(self, names):
        """Installs the packages one after the other; a failed one does not stop the others. Returns the exit code."""
        names = [n for n, _, _ in PACKAGES if n in names or (n == 'libero' and 'libero-pro' in names)]
        size = {n: mb for n, _, mb in PACKAGES}; total = sum(size[n] for n in names) or 1; begin = 0; failed = []
        os.makedirs(LOGS, exist_ok=True); awake(True)
        try:
            with open(J(LOGS, 'setup-%s.log' % time.strftime('%Y%m%d-%H%M%S')), 'w', encoding='utf-8') as self.log:
                for n in names:
                    self.span = begin, size[n] / total; self.progress(begin, '')
                    try:
                        if n == 'libero-pro' and 'libero' in failed:
                            raise RuntimeError('needs LIBERO')
                        if n.startswith('model:'):
                            self.model(n[6:], begin, size[n] / total)
                        else:
                            getattr(self, n.replace('-', '_'))()
                    except Stopped:
                        self.line('Cancelled. Finished parts are kept; "Add packages" continues here.'); return 2
                    except Exception as e:
                        failed.append(n); self.line('FAILED %s: %s' % (n, e))
                    begin += size[n] / total; self.progress(begin, '')
                if not failed:
                    shutil.rmtree(J(ROOT, 'uv-cache'), ignore_errors=True)  # downloaded packages, not needed any more
                self.line('FAILED: %s. Log: %s. "Add packages" tries again and keeps the finished parts.' % (', '.join(failed), self.log.name) if failed else 'All done.')
                return 1 if failed else 0
        finally:
            self.log = None; awake(False)


def awake(on):
    """Keeps the PC from sleeping while packages are installed"""
    if WIN:
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)


def installed(name):
    if name.startswith('model:'):
        return models.state(models.DOWNLOADS[models.KEYS.index(name[6:])], J(ROOT, 'models')) == 'ready'
    return os.path.exists(J(HERE, 'SETUP-DONE.txt') if name == 'libero' else J(DONE, {'libero-pro': 'libero-pro', 'simulators': 'simulators-3-picture'}[name]))


def window(names):
    import tkinter as tk
    from tkinter import messagebox, ttk
    root = tk.Tk(); root.title('robot-sim packages'); WIN and root.iconbitmap(default=J(ROOT, 'classic-renderer', 'robot-sim.ico')); root.minsize(720, 460); q = queue.Queue(); result = [2]; busy = [None]
    f = ttk.Frame(root, padding=12); f.pack(fill='both', expand=True); f.columnconfigure(0, weight=1)
    chosen = {}; pick = ttk.Frame(f)
    if not names:
        pick.grid(row=0, column=0, sticky='w'); ttk.Label(pick, text='Choose what to download and install:').pack(anchor='w')
        for n, text, mb in PACKAGES:
            have = installed(n); chosen[n] = tk.BooleanVar(value=False)
            ttk.Checkbutton(pick, text='%s  (%s)' % (text, 'installed' if have else 'about %.1f GB' % (mb / 1000)), variable=chosen[n], state='disabled' if have else 'normal').pack(anchor='w')
    head = ttk.Label(f, text=''); head.grid(row=1, column=0, sticky='w', pady=(8, 2))
    bar = ttk.Progressbar(f, maximum=1000); bar.grid(row=2, column=0, sticky='ew')
    out = tk.Text(f, height=16, width=100, wrap='word', state='disabled'); out.grid(row=3, column=0, sticky='nsew', pady=8); f.rowconfigure(3, weight=1)
    b = ttk.Frame(f); b.grid(row=4, column=0, sticky='e')
    inst = Installer(lambda t: q.put(('say', t)), lambda p, t: q.put(('bar', p, t)))

    def start(what):
        if not what:
            head.configure(text='Nothing is ticked.'); return
        go.configure(state='disabled'); end.configure(text='Cancel'); inst.stop = False
        for w in pick.winfo_children():
            w.configure(state='disabled')

        def work():
            try:
                r = inst.all(what)
            except Exception as e:  # for example a full or read-only disk
                q.put(('say', 'FAILED: %s' % e)); r = 1
            q.put(('end', r))
        busy[0] = threading.Thread(target=work, daemon=True); busy[0].start()

    def close():
        if busy[0]:
            if messagebox.askyesno('robot-sim packages', 'Stop now? Finished parts are kept, you can continue later with "Add packages".', parent=root):
                head.configure(text='Stopping ...'); threading.Thread(target=inst.cancel, daemon=True).start()
        else:
            root.destroy()

    def pump():
        try:
            while True:
                m = q.get_nowait()
                if m[0] == 'say':
                    out.configure(state='normal'); out.insert('end', m[1][:300] + '\n'); out.see('end'); out.configure(state='disabled')
                elif m[0] == 'bar':
                    if m[1] is not None:
                        bar['value'] = int(m[1] * 1000)
                    if m[2]:
                        head.configure(text='%d %%   %s' % (bar['value'] // 10, m[2]))
                else:
                    busy[0] = None; result[0] = m[1]; end.configure(text='Close')
                    head.configure(text={0: 'All done.', 1: 'Not everything worked, see below.', 2: 'Cancelled.'}[m[1]])
                    if names and m[1] == 0:
                        root.destroy(); return  # back to the setup program
        except queue.Empty:
            pass
        root.after(150, pump)
    go = ttk.Button(b, text='Install', command=lambda: start([n for n in chosen if chosen[n].get()]))
    end = ttk.Button(b, text='Close', command=close); end.pack(side='right')
    if not names:
        go.pack(side='right', padx=6)
    root.protocol('WM_DELETE_WINDOW', close); root.after(150, pump)
    if names:
        root.after(300, lambda: start(names))
    root.mainloop(); return result[0]


if __name__ == '__main__':
    names = [a for a in sys.argv[1:] if a != '--window']; bad = [n for n in names if n not in [p[0] for p in PACKAGES]]
    if bad or not (names or '--window' in sys.argv):
        sys.exit('packages: ' + ' '.join(p[0] for p in PACKAGES))
    if '--window' in sys.argv:
        sys.exit(window(names))
    last = ['']
    def show(p, t):
        if t and t != last[0]:
            last[0] = t; print('   ', t, flush=True)
    sys.exit(Installer(lambda t: print(t, flush=True), show).all(names))
