# live_view.py (Claude 2026-12-03): sends the simulator state to viewer.py. Used by run_client.py when ROBOT_SIM_VIEWER=1.
# It must never break a run: any error switches the live view off with one line and the episode goes on.
import json, os, pickle, subprocess, sys, tempfile, threading

import contrast

_proc = None
_dead = False
_count = 0
_dir = None
_log = None
_lock = threading.Lock()
ARCH = sys.argv[sys.argv.index('--arch') + 1] if '--arch' in sys.argv[:-1] else ''


def _off(why):
    global _dead
    _dead = True
    print('live view off: %s' % why, flush=True)


def _start():
    global _proc, _dir, _log
    here = os.path.dirname(os.path.abspath(__file__))
    _dir = tempfile.mkdtemp(prefix='robot-sim-view-')
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
    path = os.environ.get('ROBOT_SIM_VIEWER_LOG') or os.path.join(_dir, 'viewer.log')
    _log = open(path, 'w')
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    _proc = subprocess.Popen([sys.executable, os.path.join(here, 'viewer.py')], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=_log, env=env, creationflags=flags)
    print('live view: started, log %s' % path, flush=True)
    threading.Thread(target=_read, daemon=True).start()
    if ARCH in contrast.MODELS:
        _send(('contrast', contrast.state['on']))


def _send(msg):
    if _proc.poll() is not None:
        raise RuntimeError('the viewer window was closed or failed (exit %s)' % _proc.returncode)
    with _lock:
        pickle.dump(msg, _proc.stdin, protocol=4)
        _proc.stdin.flush()


def _read():
    """clicks in the window (JSON lines): only the ContrastFlow switch"""
    for line in _proc.stdout:
        try:
            if json.loads(line).get('t') == 'contrast' and ARCH in contrast.MODELS:
                _send(('contrast', contrast.switch()))
        except Exception as e:
            print('live view: click ignored (%s: %s)' % (type(e).__name__, e), flush=True)


def install():
    from sim.libero.libero_env import LiberoEnv
    reset0, frame0, step0 = LiberoEnv.reset, LiberoEnv._append_video_frame, LiberoEnv.step

    def reset(self, *args, **kwargs):
        global _count
        if '_record_video' not in kwargs:      # the client's reset = a new episode (step() resets with _record_video=False)
            self._lv_episode = getattr(self, '_lv_episode', 0) + 1
        self._lv_new_scene = True
        self._lv_step = 0
        return reset0(self, *args, **kwargs)

    def step(self, action):
        self._lv_step = getattr(self, '_lv_step', 0) + 1
        return step0(self, action)

    def append_frame(self, observation):
        frame0(self, observation)
        global _count
        if _dead:
            return
        try:
            import mujoco
            inner = self._env
            sim = getattr(inner, 'sim', None) or inner.env.sim
            model = getattr(sim.model, '_model', sim.model)
            data = getattr(sim.data, '_data', sim.data)
            if _proc is None:
                _start()
            if getattr(self, '_lv_new_scene', True):
                _count += 1
                path = os.path.join(_dir, 'scene-%d.mjb' % _count)
                mujoco.mj_saveModel(model, path, None)
                _send(('model', path, self.task_description))
                self._lv_new_scene = False
            _send(('state', data.qpos.copy(), data.mocap_pos.copy(), data.mocap_quat.copy(), getattr(self, '_lv_episode', 1), getattr(self, '_lv_step', 0)))
        except Exception as e:
            _off('%s: %s' % (type(e).__name__, e))

    LiberoEnv.reset, LiberoEnv.step, LiberoEnv._append_video_frame = reset, step, append_frame
