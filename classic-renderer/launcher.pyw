# launcher.pyw (Claude 2026-12-16): one window instead of the run-*.bat arguments. Python standard library only (tkinter).
# Starts run-episode.ps1 or run-interactive.ps1 with the chosen values and shows their output. Start: run-gui.bat.
import ast, json, os, queue, subprocess, sys, threading
import tkinter as tk
from tkinter import font, ttk

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)  # install root (this file sits in classic-renderer)
SETTINGS = os.path.join(HERE, 'launcher-settings.json')
SUITES = [('goal', 'Goal - 10 commands in one kitchen (LIBERO-Goal)'), ('object', 'Object - pick a grocery item into the basket (LIBERO-Object)'),
          ('spatial', 'Spatial - which black bowl goes on the plate (LIBERO-Spatial)'), ('10', 'Long - 10 two-step tasks (LIBERO-10, LIBERO-Long)'), ('90', '90 - many scenes (LIBERO-90)')]
MODELS = [('SmolVLA', 'smolvla', 'smolvla-libero.gguf', 10), ('TurboVLA', 'turbovla', 'turbovla-libero-f32.gguf', 12),
          ('pi0.5 (slow)', 'pi05', 'pi05-libero.gguf', 10),
          ('GR00T N1.6', 'gr00t_n1_6', r'gr00tn1d6-libero\gr00tn1d6-libero.gguf', 16),
          ('Evo-1 (slow)', 'evo1', 'evo1-libero.gguf', 14), ('Octo-small (weak)', 'octo', 'octo-small-libero-f32.gguf', 4)]
TASK_MAP = os.path.join(ROOT, 'LIBERO', 'libero', 'libero', 'benchmark', 'libero_suite_task_map.py')
NO_WINDOW = 0x08000000 if os.name == 'nt' else 0


def task_names():
    """Task names per suite from LIBERO's own list (read, not imported); index = task id. Empty if LIBERO is not set up."""
    try:
        tree = ast.parse(open(TASK_MAP, encoding='utf-8').read())
        for node in tree.body:
            if isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', '') == 'libero_task_map':
                return ast.literal_eval(node.value)
    except (OSError, SyntaxError, ValueError):
        pass
    return {}


def pretty(name):
    words = name.split('_')
    while words and words[0].isupper():  # libero_10/90 names start with the scene, e.g. KITCHEN_SCENE3_
        words.pop(0)
    return ' '.join(words)


class App:
    def __init__(self, root):
        self.root, self.proc, self.lines = root, None, queue.Queue()
        self.names = task_names()
        s = self.load()
        root.title('robot-sim')
        f = ttk.Frame(root, padding=8)
        f.grid(sticky='nsew')
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        f.columnconfigure(1, weight=1)
        self.mode = tk.StringVar(value=s.get('mode', 'interactive'))
        m = ttk.Frame(f)
        m.grid(row=0, column=0, columnspan=3, sticky='w')
        ttk.Radiobutton(m, text='Interactive (type commands to the robot)', variable=self.mode, value='interactive', command=self.sync).pack(side='left')
        ttk.Radiobutton(m, text='Watch episodes (success rate, video)', variable=self.mode, value='episodes', command=self.sync).pack(side='left', padx=12)
        self.suite = ttk.Combobox(f, state='readonly', values=[t for _, t in SUITES], width=64)
        self.task = ttk.Combobox(f, state='readonly', width=60)
        self.model = ttk.Combobox(f, state='readonly', values=[m[0] for m in MODELS], width=20)
        self.start = tk.IntVar(value=s.get('start', 0))
        self.episodes = tk.IntVar(value=s.get('episodes', 1))
        self.steps = tk.IntVar(value=s.get('steps', 300))
        self.ep_steps = tk.IntVar(value=s.get('ep_steps', 500))  # 500 = vla.cpp's LIBERO limit; NVIDIA's GR00T eval uses 720
        self.replay = tk.IntVar(value=0)  # set from the model (its default) in model_changed
        self.after = tk.IntVar(value=s.get('after', 0))
        self.view = tk.BooleanVar(value=s.get('view', True))
        self.record = tk.BooleanVar(value=s.get('record', False))
        self.cpu = tk.BooleanVar(value=False)  # not remembered: a CPU run is a one-off reference check
        self.phys = tk.BooleanVar(value=s.get('phys', False))
        rows = [('Scene set', self.suite), ('Task', self.task), ('Model', self.model),
                ('Layout (0-49)', ttk.Spinbox(f, from_=0, to=49, textvariable=self.start, width=6)),
                ('Replay (steps per model answer)', ttk.Spinbox(f, from_=1, to=50, textvariable=self.replay, width=6))]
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
        self.out = tk.Text(f, height=18, width=100, wrap='word', state='disabled')
        self.out.grid(row=len(rows) + 2, column=0, columnspan=3, sticky='nsew')
        f.rowconfigure(len(rows) + 2, weight=1)
        self.suite.current([k for k, _ in SUITES].index(s.get('suite', 'goal')) if s.get('suite') in [k for k, _ in SUITES] else 0)
        self.model.current([m[0] for m in MODELS].index(s['model']) if s.get('model') in [m[0] for m in MODELS] else 0)
        self.suite.bind('<<ComboboxSelected>>', lambda e: self.fill_tasks(0))
        self.model.bind('<<ComboboxSelected>>', lambda e: self.replay.set(MODELS[self.model.current()][3]))
        self.replay.set(s['replay'] if s.get('model') == MODELS[self.model.current()][0] and s.get('replay') else MODELS[self.model.current()][3])
        self.fill_tasks(s.get('task', 0))
        self.sync()
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(200, self.pump)

    def load(self):
        try:
            return json.load(open(SETTINGS, encoding='utf-8'))
        except (OSError, ValueError):
            return {}

    def suite_key(self):
        return SUITES[self.suite.current()][0]

    def fill_tasks(self, idx):
        names = self.names.get('libero_' + self.suite_key(), [])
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
            replay, ep_steps = self.replay.get(), self.ep_steps.get()
        except tk.TclError:
            self.say('FAILED: a number field is not a number\n')
            return
        if not 0 <= start <= 49:
            self.say('FAILED: layout must be 0-49\n')
            return
        if not 1 <= replay <= 50:
            self.say('FAILED: replay must be 1-50\n')
            return
        name, arch, model, _ = MODELS[self.model.current()]
        suite, task = self.suite_key(), self.task.current()
        json.dump({'mode': self.mode.get(), 'suite': suite, 'task': task, 'model': name, 'start': start, 'episodes': eps,
                   'steps': steps, 'ep_steps': ep_steps, 'replay': replay, 'after': after, 'view': self.view.get(), 'record': self.record.get(), 'phys': self.phys.get()}, open(SETTINGS, 'w', encoding='utf-8'))
        env = dict(os.environ)
        if self.cpu.get():
            env['VLA_DEVICE'] = 'cpu'  # vla-server: skip the D3D12 GPU, ggml CPU backend only
        if self.phys.get():
            env['ROBOT_SIM_PHYS'] = '1'  # run-*.ps1: VLA_N_THREADS = cores, affinity = one logical processor per core
        if self.mode.get() == 'interactive':
            ps, args = 'run-interactive.ps1', [suite, task, start, steps, model, arch, replay, after, int(self.record.get())]
        else:
            ps, args = 'run-episode.ps1', [arch, model, task, replay, eps, suite, start, after, ep_steps]
            env['ROBOT_SIM_VIEWER'] = '1' if self.view.get() else '0'
        cmd = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', os.path.join(HERE, ps)] + [str(a) for a in args]
        self.say('\n> %s %s\n' % (ps, ' '.join(str(a) for a in args)))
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
        self.root.after(200, self.pump)

    def stop(self):
        if self.proc and self.proc.poll() is None:  # the whole tree: PowerShell, the server and the simulator
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(self.proc.pid)], capture_output=True, creationflags=NO_WINDOW)
            self.say('[stopped]\n')

    def open_dir(self, name):
        d = os.path.join(ROOT, name)
        os.makedirs(d, exist_ok=True)
        if os.name == 'nt':
            os.startfile(d)

    def close(self):
        self.stop()
        self.root.destroy()


if __name__ == '__main__':
    root = tk.Tk()
    for name in font.names(root):  # all standard fonts 25 % bigger (negative size = pixels, keeps its sign)
        f = font.nametofont(name, root)
        size = f.cget('size')
        f.configure(size=-(-abs(size) * 5 // 4) * (1 if size > 0 else -1))  # rounded up: at least +25 %
    App(root)
    root.mainloop()
