# launcher.pyw (Claude 2026-12-16): the robot-sim window. Python standard library only (tkinter).
# Starts run_robot.py or simulators/sim_client.py with the chosen values and shows their output. Start: the robot-sim shortcut (app\.venv\Scripts\pythonw.exe).
import ast, json, os, queue, subprocess, sys, threading
import tkinter as tk
from tkinter import font, ttk

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)  # install root (this file sits in classic-renderer)
sys.path.insert(0, HERE)
import models
SETTINGS = os.path.join(HERE, 'launcher-settings.json')
SUITES = [('goal', 'Goal - 10 commands in one kitchen (LIBERO-Goal)'), ('object', 'Object - pick a grocery item into the basket (LIBERO-Object)'),
          ('spatial', 'Spatial - which black bowl goes on the plate (LIBERO-Spatial)'), ('10', 'Long - 10 two-step tasks (LIBERO-10, LIBERO-Long)'), ('90', '90 - many scenes (LIBERO-90)')]
MODELS = [('SmolVLA', 'smolvla', 'smolvla-libero.gguf', 10), ('TurboVLA', 'turbovla', 'turbovla-libero-f32.gguf', 12),
          ('pi0.5 (slow)', 'pi05', 'pi05-libero.gguf', 10),
          ('GR00T N1.6', 'gr00t_n1_6', r'gr00tn1d6-libero\gr00tn1d6-libero.gguf', 16),
          ('GR00T N1.6 252 px (test)', 'gr00t_n1_6', r'gr00tn1d6-libero\gr00tn1d6-libero-252.gguf', 16),
          ('GR00T N1.7 (NVIDIA; Long only)', 'gr00t_n1_7', r'gr00tn1d7-libero-10\gr00tn1d7-libero-10.gguf', 16),
          ('Evo-1 (slow)', 'evo1', 'evo1-libero.gguf', 14), ('Octo-small (weak)', 'octo', 'octo-small-libero-f32.gguf', 4)]
# other simulators (simulators\\sim_client.py): name, key, model file, tasks
SIMS = [('gym-aloha - two arms (ACT model)', 'aloha', 'act-aloha-sim-transfer-cube-f32.gguf', ['transfer_cube']),
        ('Meta-World - one arm, 50 tasks (SmolVLA model)', 'metaworld', 'smolvla-metaworld.gguf', None)]  # None: from metaworld_config.json
DOWNLOADS = models.DOWNLOADS  # Models tab
# LIBERO-PRO: the same scene sets with one thing changed (package LIBERO-PRO)
CHANGES = [('', 'none (original LIBERO)'), ('lan', 'instruction reworded'), ('object', 'other objects (colour, size)'), ('swap', 'positions changed'), ('task', 'other task')]
PRO = os.path.join(ROOT, 'LIBERO-PRO', 'libero', 'libero')
TASK_MAP = os.path.join(ROOT, 'LIBERO', 'libero', 'libero', 'benchmark', 'libero_suite_task_map.py')
NO_WINDOW = 0x08000000 if os.name == 'nt' else 0


def console_python():
    """python.exe next to the pythonw.exe that runs this window"""
    p = os.path.join(os.path.dirname(sys.executable), 'python.exe')
    return p if os.path.isfile(p) else sys.executable


def pro_tasks(suite):
    """Instructions of a LIBERO-PRO set as the robot gets them (libero_pro.py); index = task id. Empty if not set up."""
    try:
        names = task_names(os.path.join(PRO, 'benchmark', 'libero_suite_task_map.py'))[suite]
        if not suite.endswith(('_lan', '_task')):
            return names if os.path.isdir(os.path.join(PRO, 'bddl_files', suite)) else []
        text = [open(os.path.join(PRO, 'bddl_files', suite, n + '.bddl'), encoding='utf-8').read() for n in names]
        return [' '.join(t.split('(:language', 1)[1].split(')', 1)[0].split()) for t in text]
    except (OSError, KeyError, IndexError):
        return []


def task_names(path=TASK_MAP):
    """Task names per suite from LIBERO's own list (read, not imported); index = task id. Empty if LIBERO is not set up."""
    try:
        tree = ast.parse(open(path, encoding='utf-8').read())
        for node in tree.body:
            if isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', '') == 'libero_task_map':
                return ast.literal_eval(node.value)
    except (OSError, SyntaxError, ValueError):
        pass
    return {}


def models_dir():
    """Same search as run_robot.py: <install>\\models, else the first <drive>:\\llamacppdx12\\models, else <install>\\models (created)."""
    p = os.path.join(ROOT, 'models')
    if os.path.isdir(p) or os.name != 'nt':
        return p
    for c in 'CDEFGHIJKLMNOPQRSTUVWXYZ':
        if os.path.isdir(c + r':\llamacppdx12\models'):
            return c + r':\llamacppdx12\models'
    return p


def pretty(name):
    words = name.split('_')
    while words and words[0].isupper():  # libero_10/90 names start with the scene, e.g. KITCHEN_SCENE3_
        words.pop(0)
    return ' '.join(words)


class App:
    def __init__(self, root):
        self.root, self.proc, self.lines = root, None, queue.Queue()
        self.dl_q, self.dl_thread, self.dl_stop, self.mdir = queue.Queue(), None, False, models_dir()
        self.names = task_names()
        s = self.load()
        root.title('robot-sim')
        if os.name == 'nt':
            root.iconbitmap(default=os.path.join(HERE, 'robot-sim.ico'))
        nb = ttk.Notebook(root)
        nb.grid(sticky='nsew')
        self.nb = nb
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text='Run')
        t = ttk.Frame(nb, padding=8)
        nb.add(t, text='Models')
        self.models_tab(t)
        o = ttk.Frame(nb, padding=8)
        nb.add(o, text='Other simulators')
        self.sims_tab(o, s)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        f.columnconfigure(1, weight=1)
        self.mode = tk.StringVar(value=s.get('mode', 'interactive'))
        m = ttk.Frame(f)
        m.grid(row=0, column=0, columnspan=3, sticky='w')
        ttk.Radiobutton(m, text='Interactive (type commands to the robot)', variable=self.mode, value='interactive', command=self.sync).pack(side='left')
        ttk.Radiobutton(m, text='Watch episodes (success rate, video)', variable=self.mode, value='episodes', command=self.sync).pack(side='left', padx=12)
        self.suite = ttk.Combobox(f, state='readonly', values=[t for _, t in SUITES], width=64)
        self.change = ttk.Combobox(f, state='readonly', values=[t for _, t in CHANGES], width=30)
        self.task = ttk.Combobox(f, state='readonly', width=60)
        self.model = ttk.Combobox(f, state='readonly', values=[m[0] for m in MODELS], width=20)
        self.start = tk.IntVar(value=s.get('start', 0))
        self.episodes = tk.IntVar(value=s.get('episodes', 1))
        self.steps = tk.IntVar(value=s.get('steps', 300))
        self.ep_steps = tk.IntVar(value=s.get('ep_steps', 500))  # 500 = vla.cpp's LIBERO limit; NVIDIA's GR00T eval uses 720
        self.replay = tk.IntVar(value=0)  # set from the model (its default) in model_changed
        self.noise = tk.IntVar(value=s.get('noise', 0))  # 0 = run_robot.py's number (SmolVLA 2, pi0.5 2 or on long tasks 10, Evo-1 16), else the model's own
        self.after = tk.IntVar(value=s.get('after', 0))
        self.view = tk.BooleanVar(value=s.get('view', True))
        self.contrast = tk.BooleanVar(value=s.get('contrast', False))
        self.record = tk.BooleanVar(value=s.get('record', False))
        self.cpu = tk.BooleanVar(value=False)  # not remembered: a CPU run is a one-off reference check
        self.phys = tk.BooleanVar(value=s.get('phys', False))
        rows = [('Scene set', self.suite), ('Change (LIBERO-PRO)', self.change), ('Task', self.task), ('Model', self.model),
                ('Layout (0-49)', ttk.Spinbox(f, from_=0, to=49, textvariable=self.start, width=6)),
                ('Replay (steps per model answer)', ttk.Spinbox(f, from_=1, to=50, textvariable=self.replay, width=6)),
                ('Noise steps per answer (0 = default)', ttk.Spinbox(f, from_=0, to=100, textvariable=self.noise, width=6))]
        rows += [('', ttk.Checkbutton(f, text='ContrastFlow (pi0.5 only, slower, F in viewer)', variable=self.contrast))]
        self.ep_widgets = [ttk.Spinbox(f, from_=1, to=50, textvariable=self.episodes, width=6),
                           ttk.Spinbox(f, from_=100, to=1500, increment=20, textvariable=self.ep_steps, width=6),
                           ttk.Checkbutton(f, text='show the 3D window', variable=self.view)]
        self.in_widgets = [ttk.Spinbox(f, from_=50, to=1000, increment=50, textvariable=self.steps, width=6),
                           ttk.Checkbutton(f, text='record video (one mp4 per command, robot cameras)', variable=self.record)]
        rows += [('Extra steps after success', ttk.Spinbox(f, from_=0, to=200, textvariable=self.after, width=6)),
                 ('', ttk.Checkbutton(f, text='run the model on the CPU (reference for the GPU result, much slower)', variable=self.cpu)),
                 ('', ttk.Checkbutton(f, text='server on physical CPU cores only (no SMT; one thread per core)', variable=self.phys)),
                 ('Episodes', self.ep_widgets[0]), ('Step limit per episode', self.ep_widgets[1]), ('', self.ep_widgets[2]), ('Step limit per command', self.in_widgets[0]), ('', self.in_widgets[1])]
        for i, (label, w) in enumerate(rows, start=1):
            ttk.Label(f, text=label).grid(row=i, column=0, sticky='w', pady=2)
            w.grid(row=i, column=1, sticky='w', pady=2)
        b = ttk.Frame(f)
        b.grid(row=len(rows) + 1, column=0, columnspan=3, sticky='w', pady=6)
        self.go = ttk.Button(b, text='Start', command=self.run)
        self.go.pack(side='left')
        self.stop_b = ttk.Button(b, text='Stop', command=self.stop, state='disabled')
        self.stop_b.pack(side='left', padx=6)
        ttk.Button(b, text='Videos folder', command=lambda: self.open_dir('outputs')).pack(side='left', padx=6)
        ttk.Button(b, text='Logs folder', command=lambda: self.open_dir('logs')).pack(side='left')
        ttk.Button(b, text='Add packages ...', command=self.packages).pack(side='left', padx=6)
        self.out = tk.Text(f, height=18, width=100, wrap='word', state='disabled')
        self.out.grid(row=len(rows) + 2, column=0, columnspan=3, sticky='nsew')
        f.rowconfigure(len(rows) + 2, weight=1)
        self.suite.current([k for k, _ in SUITES].index(s.get('suite', 'goal')) if s.get('suite') in [k for k, _ in SUITES] else 0)
        self.model.current([m[0] for m in MODELS].index(s['model']) if s.get('model') in [m[0] for m in MODELS] else 0)
        self.change.current([k for k, _ in CHANGES].index(s.get('change', '')) if s.get('change', '') in [k for k, _ in CHANGES] else 0)
        for w in (self.suite, self.change):
            w.bind('<<ComboboxSelected>>', lambda e: self.fill_tasks(0))
        self.model.bind('<<ComboboxSelected>>', lambda e: (self.replay.set(MODELS[self.model.current()][3]), self.noise.set(0)))
        self.replay.set(s['replay'] if s.get('model') == MODELS[self.model.current()][0] and s.get('replay') else MODELS[self.model.current()][3])
        self.fill_tasks(s.get('task', 0))
        self.sync()
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(200, self.pump)

    def packages(self):
        """The download window of the setup program (setup/install.py); the lists here are read again when it closes"""
        p = subprocess.Popen([sys.executable, os.path.join(ROOT, 'setup', 'install.py'), '--window'], cwd=ROOT)

        def wait():
            if p.poll() is None:
                self.root.after(1000, wait)
                return
            self.mdir, self.names = models_dir(), task_names()
            self.fill_tasks(self.task.current())
            for i, d in enumerate(DOWNLOADS):
                self.tree.set(str(i), 'state', models.state(d, self.mdir))
        wait()

    def sims_tab(self, o, s):
        self.sim = ttk.Combobox(o, state='readonly', values=[x[0] for x in SIMS], width=50)
        self.sim_task = ttk.Combobox(o, state='readonly', width=50)
        self.sim_eps, self.sim_seed = tk.IntVar(value=1), tk.IntVar(value=1001)
        self.sim_view, self.sim_noise = tk.BooleanVar(value=True), tk.IntVar(value=0)
        rows = [('Simulator', self.sim), ('Task', self.sim_task), ('Episodes', ttk.Spinbox(o, from_=1, to=50, textvariable=self.sim_eps, width=6)),
                ('Layout (any number)', ttk.Spinbox(o, from_=0, to=99999, textvariable=self.sim_seed, width=8)),
                ('Noise steps per answer (0 = default)', ttk.Spinbox(o, from_=0, to=100, textvariable=self.sim_noise, width=6)),
                ('', ttk.Checkbutton(o, text='show the 3D window', variable=self.sim_view))]
        for i, (label, w) in enumerate(rows):
            ttk.Label(o, text=label).grid(row=i, column=0, sticky='w', pady=2)
            w.grid(row=i, column=1, sticky='w', pady=2)
        self.sim_go = ttk.Button(o, text='Start', command=self.run_sim)
        self.sim_go.grid(row=6, column=0, sticky='w', pady=6)
        ttk.Label(o, text='Needs the package gym-aloha and Meta-World (Run tab, Add packages) and the model from the Models tab. The output appears in the Run tab; Stop is there too.\n'
                          'Videos: outputs\\simulators').grid(row=7, column=0, columnspan=2, sticky='w')
        self.sim.current(0)
        self.sim.bind('<<ComboboxSelected>>', lambda e: self.fill_sim())
        self.fill_sim()

    def fill_sim(self):
        tasks = SIMS[self.sim.current()][3]
        if tasks is None:
            tasks = list(json.load(open(os.path.join(ROOT, 'simulators', 'metaworld_config.json'), encoding='utf-8'))['TASK_DESCRIPTIONS'])
        self.sim_task['values'] = tasks
        self.sim_task.current(tasks.index('button-press-v3') if 'button-press-v3' in tasks else 0)

    def run_sim(self):
        if self.proc:
            self.say('FAILED: something is still running; Stop it first\n')
            return
        py = os.path.join(ROOT, 'simulators', '.venv', 'Scripts', 'python.exe')
        model = os.path.join(self.mdir, SIMS[self.sim.current()][2])
        self.nb.select(0)
        for path, hint in ((py, 'install the package gym-aloha and Meta-World with Add packages'), (model, 'download it in the Models tab')):
            if not os.path.isfile(path):
                self.say('FAILED: %s is missing: %s\n' % (path, hint))
                return
        try:
            args = [SIMS[self.sim.current()][1], '--task', self.sim_task.get(), '--episodes', self.sim_eps.get(), '--seed', self.sim_seed.get()]
            noise = self.sim_noise.get()
        except tk.TclError:
            self.say('FAILED: a number field is not a number\n')
            return
        if not 0 <= noise <= 100:
            self.say('FAILED: noise steps must be 0-100\n')
            return
        args += ['--server', os.path.join(ROOT, 'server', 'vla-server.exe'), '--model', model, '--out', os.path.join(ROOT, 'outputs', 'simulators')]
        self.launch([py, '-u', os.path.join(ROOT, 'simulators', 'sim_client.py')] + [str(x) for x in args] + (['--view'] if self.sim_view.get() else []), dict(os.environ, VLA_NUM_STEPS=str(noise)) if noise else dict(os.environ))

    def models_tab(self, t):
        t.columnconfigure(0, weight=1)
        ttk.Label(t, text='Models folder: %s  (pinned Hugging Face versions; the big files are checked by sha256)' % self.mdir).grid(row=0, column=0, sticky='w')
        self.tree = ttk.Treeview(t, columns=('size', 'state'), height=len(DOWNLOADS))
        self.tree.heading('#0', text='Model', anchor='w')
        self.tree.heading('size', text='Size', anchor='w')
        self.tree.heading('state', text='State', anchor='w')
        self.tree.column('#0', width=480)
        self.tree.column('size', width=110)
        self.tree.column('state', width=380)
        for i, d in enumerate(DOWNLOADS):
            self.tree.insert('', 'end', iid=str(i), text=d[0], values=('%.2f GB' % (sum(x[1] for x in d[4]) / 1e9), models.state(d, self.mdir)))
        self.tree.grid(row=1, column=0, sticky='nsew', pady=6)
        b = ttk.Frame(t)
        b.grid(row=2, column=0, sticky='w')
        self.dl_go = ttk.Button(b, text='Download selected', command=self.download)
        self.dl_go.pack(side='left')
        self.dl_stop_b = ttk.Button(b, text='Stop download', command=self.download_stop, state='disabled')
        self.dl_stop_b.pack(side='left', padx=6)
        ttk.Button(b, text='Models folder', command=lambda: self.open_dir(self.mdir)).pack(side='left')
        self.dl_bar = ttk.Progressbar(t, maximum=1000, length=600)
        self.dl_bar.grid(row=3, column=0, sticky='w', pady=6)
        self.dl_msg = ttk.Label(t, text='Select one or more rows (Ctrl+click), then Download selected. A stopped download continues where it stopped.')
        self.dl_msg.grid(row=4, column=0, sticky='w')

    def download(self):
        rows = self.tree.selection()
        if not rows:
            self.dl_msg.configure(text='Select a model first.')
            return
        self.dl_stop = False
        self.dl_go.configure(state='disabled')
        self.dl_stop_b.configure(state='normal')
        self.dl_thread = threading.Thread(target=self.fetch, args=(rows,), daemon=True)
        self.dl_thread.start()

    def download_stop(self):
        self.dl_stop = True

    def fetch(self, rows):
        for iid in rows:
            self.dl_q.put(('row', iid, 'downloading'))
            bad = models.fetch(DOWNLOADS[int(iid)], self.mdir, lambda f, t: self.dl_q.put(('bar', f, t)), lambda: self.dl_stop)
            self.dl_q.put(('row', iid, 'stopped (Download continues it)' if self.dl_stop else 'FAILED: ' + bad if bad else 'ready (sha256 OK)'))
            if self.dl_stop:
                break
        self.dl_q.put(('done', 'stopped' if self.dl_stop else 'finished'))

    def load(self):
        try:
            return json.load(open(SETTINGS, encoding='utf-8'))
        except (OSError, ValueError):
            return {}

    def suite_key(self):
        return SUITES[self.suite.current()][0]

    def change_key(self):
        return CHANGES[self.change.current()][0]

    def fill_tasks(self, idx):
        change = self.change_key()
        names = pro_tasks('libero_%s_%s' % (self.suite_key(), change)) if change else self.names.get('libero_' + self.suite_key(), [])
        n = len(names) or (90 if self.suite_key() == '90' else 10)
        self.task['values'] = ['%d  %s' % (i, pretty(names[i]) if names else 'task %d' % i) for i in range(n)]
        self.task.current(min(idx, n - 1))

    def sync(self):
        inter = self.mode.get() == 'interactive'
        for w in self.ep_widgets:
            w.configure(state='disabled' if inter else 'normal')
        for w in self.in_widgets:
            w.configure(state='normal' if inter else 'disabled')

    def say(self, text):
        self.out.configure(state='normal')
        self.out.insert('end', text)
        self.out.see('end')
        self.out.configure(state='disabled')

    def run(self):
        try:
            start, eps, steps, after = self.start.get(), self.episodes.get(), self.steps.get(), self.after.get()
            replay, ep_steps, noise = self.replay.get(), self.ep_steps.get(), self.noise.get()
        except tk.TclError:
            self.say('FAILED: a number field is not a number\n')
            return
        if not 0 <= start <= 49:
            self.say('FAILED: layout must be 0-49\n')
            return
        if not 1 <= replay <= 50:
            self.say('FAILED: replay must be 1-50\n')
            return
        if not 0 <= noise <= 100:
            self.say('FAILED: noise steps must be 0-100\n')
            return
        name, arch, model, _ = MODELS[self.model.current()]
        suite, task = self.suite_key(), self.task.current()
        if arch == 'gr00t_n1_7' and suite != '10':
            self.say('FAILED: the GR00T N1.7 model here is NVIDIA\'s Long (LIBERO-10) model; choose the Long scene set\n')
            return
        change = self.change_key()
        if change and self.mode.get() == 'interactive':
            self.say('FAILED: the LIBERO-PRO changes work only with Watch episodes; set Change to none or choose Watch episodes\n')
            return
        if change and suite == '90':
            self.say('FAILED: LIBERO-PRO has no changed version of the 90 set; choose another scene set\n')
            return
        if change and not pro_tasks('libero_%s_%s' % (suite, change)):
            self.say('FAILED: LIBERO-PRO is not installed; use Add packages\n')
            return
        json.dump({'mode': self.mode.get(), 'suite': suite, 'change': change, 'task': task, 'model': name, 'start': start, 'episodes': eps,
                   'steps': steps, 'ep_steps': ep_steps, 'replay': replay, 'noise': noise, 'after': after, 'view': self.view.get(), 'contrast': self.contrast.get(), 'record': self.record.get(), 'phys': self.phys.get()}, open(SETTINGS, 'w', encoding='utf-8'))
        if suite == '10' and arch in ('smolvla', 'pi05'):
            self.say('Tip: for the Long scene set choose Evo-1 (solved 10 of 10 tasks in our test) or the much faster TurboVLA (9 of 10 on the S80). SmolVLA solved 4, pi0.5 3.\n')
        env = dict(os.environ)
        if self.cpu.get():
            env['VLA_DEVICE'] = 'cpu'  # vla-server: skip the D3D12 GPU, ggml CPU backend only
        if noise:
            env['VLA_NUM_STEPS'] = str(noise)  # vla-server: fewer passes of the action part (SmolVLA, Evo-1, pi0.5, GR00T); the other models ignore it
        env['ROBOT_SIM_CONTRAST'] = '1' if self.contrast.get() else '0'
        if self.phys.get():
            env['ROBOT_SIM_PHYS'] = '1'  # run_robot.py: VLA_N_THREADS = cores, affinity = one logical processor per core
        if self.mode.get() == 'interactive':
            args = ['interactive', '--max-steps', steps] + (['--record'] if self.record.get() else [])
        else:
            args = ['episode', '--max-steps', ep_steps, '--episodes', eps] + (['--view'] if self.view.get() else [])
        args = [str(a) for a in args + ['--suite', suite + ('_' + change if change else ''), '--task', task, '--start', start, '--model', model, '--arch', arch, '--replay', replay, '--after', after]]
        self.say('\n> run_robot.py %s\n' % ' '.join(args))
        self.launch([console_python(), '-u', os.path.join(HERE, 'run_robot.py')] + args, env)

    def launch(self, cmd, env):
        try:
            self.proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                         creationflags=NO_WINDOW)
        except OSError as e:
            self.say('FAILED: %s\n' % e)
            return
        self.go.configure(state='disabled')
        self.stop_b.configure(state='normal')
        threading.Thread(target=self.read, args=(self.proc,), daemon=True).start()

    def read(self, proc):
        for raw in proc.stdout:
            self.lines.put(raw.decode('utf-8', 'replace').replace('\r', ''))
        proc.wait()
        self.lines.put(None)

    def pump(self):
        try:
            while True:
                line = self.lines.get_nowait()
                if line is None:
                    self.say('[finished, exit %s]\n' % self.proc.returncode)
                    self.proc = None
                    self.go.configure(state='normal')
                    self.stop_b.configure(state='disabled')
                else:
                    self.say(line)
        except queue.Empty:
            pass
        try:
            while True:
                kind, a, *b = self.dl_q.get_nowait()
                if kind == 'bar':
                    self.dl_bar['value'] = int(a * 1000)
                    self.dl_msg.configure(text=b[0])
                elif kind == 'row':
                    self.tree.set(a, 'state', b[0])
                else:
                    self.dl_msg.configure(text='Download %s.' % a)
                    self.dl_go.configure(state='normal')
                    self.dl_stop_b.configure(state='disabled')
        except queue.Empty:
            pass
        self.root.after(200, self.pump)

    def stop(self):
        if self.proc and self.proc.poll() is None:  # the whole tree: run_robot.py, the server and the simulator
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(self.proc.pid)], capture_output=True, creationflags=NO_WINDOW)
            self.say('[stopped]\n')

    def open_dir(self, name):
        d = os.path.join(ROOT, name)  # an absolute name stays as it is
        os.makedirs(d, exist_ok=True)
        if os.name == 'nt':
            os.startfile(d)

    def close(self):
        self.stop()
        self.dl_stop = True  # a partial file stays as .part and resumes next time
        self.root.destroy()


if __name__ == '__main__':
    root = tk.Tk()
    for name in font.names(root):  # all standard fonts 25 % bigger (negative size = pixels, keeps its sign)
        f = font.nametofont(name, root)
        size = f.cget('size')
        f.configure(size=-(-abs(size) * 5 // 4) * (1 if size > 0 else -1))  # rounded up: at least +25 %
    App(root)
    root.mainloop()
