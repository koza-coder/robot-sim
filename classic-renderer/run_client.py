# run_client.py (Claude 2026-11-12): starts vla.cpp's LIBERO client with the shipped vla_pb2.py, so no protoc is needed on Windows.
# usage: python run_client.py <args of eval/client/run_sim_client_direct.py>
import os, sys, runpy
here = os.path.dirname(os.path.abspath(__file__))
root = os.path.dirname(here)  # install root (this file sits in classic-renderer)
sys.path.insert(0, os.path.join(root, 'setup'))
import vla_pb2  # noqa: F401  (vla_cpp_client._load_pb returns this module from sys.modules)
ev = os.path.join(root, "vla-eval", "eval")
sys.path.insert(0, ev)
# progress: one flushed "PROGRESS step N" line every 10 env steps (run_robot.py draws its bar from it)
from client.vla_cpp_client import VlaCppClient
if os.environ.get('ROBOT_SIM_PRO') == '1':  # LIBERO-PRO's changed sets
    import libero_pro
    libero_pro.install()
if os.environ.get('ROBOT_SIM_N16_MODEL'):  # GR00T N1.6: 224 or 252 px, from the model file
    import gr00t_n16
    gr00t_n16.install(os.environ['ROBOT_SIM_N16_MODEL'])
import contrast
contrast.install()
_ga, _rs, _n = VlaCppClient.get_action, VlaCppClient.reset, [0]
def _get_action(self, obs):
    _n[0] += 1
    if _n[0] % 10 == 0:
        print(f"PROGRESS step {_n[0]}", flush=True)
    return _ga(self, obs)
def _reset(self):
    _n[0] = 0
    return _rs(self)
VlaCppClient.get_action, VlaCppClient.reset = _get_action, _reset
# first initial state (run_robot.py "start" argument): the LIBERO env takes episode_index, the client has no option for it
_start = int(os.environ.get("ROBOT_SIM_START", "0") or 0)
# step limit per episode (run_robot.py "max-steps" argument; 0 = vla.cpp's 500). NVIDIA's own GR00T LIBERO eval uses 720.
_maxs = int(os.environ.get("ROBOT_SIM_MAX_STEPS", "0") or 0)
if _start or _maxs:
    import gymnasium as gym
    _make = gym.make
    def _make_start(env_id, *a, **kw):
        kw.setdefault("episode_index", _start)
        if _maxs:
            kw["episode_length"] = _maxs
            print(f"step limit {_maxs}", flush=True)
        env = _make(env_id, *a, **kw)
        print(f"initial states from {env.unwrapped.init_state_id}", flush=True)
        return env
    gym.make = _make_start
# after a success, N more steps in the video (run_robot.py "after" argument): arm holds still, gripper keeps its last command,
# the scene settles; no model calls. The env would otherwise close the video on the success step.
_after = int(os.environ.get("ROBOT_SIM_AFTER", "0") or 0)
if _after > 0:
    import numpy as np
    from sim.libero.libero_env import LiberoEnv
    _lstep, _lfin = LiberoEnv.step, LiberoEnv._finalize_episode_video
    def _step_keep(self, action):
        self._robot_sim_last = np.asarray(action, dtype=np.float64)
        return _lstep(self, action)
    def _fin_after(self):
        last = getattr(self, "_robot_sim_last", None)
        if self._video_writer is not None and last is not None and self._env.check_success():
            hold = np.zeros_like(last); hold[-1] = last[-1]
            for _ in range(_after):
                raw_obs, _r, _d, _i = self._env.step(hold)
                self._append_video_frame(self._format_raw_obs(raw_obs))
            print(f"after success: {_after} more steps recorded", flush=True)
            self._robot_sim_last = None
        _lfin(self)
    LiberoEnv.step, LiberoEnv._finalize_episode_video = _step_keep, _fin_after
# live 3D window (viewer.py), only when ROBOT_SIM_VIEWER=1
if os.environ.get("ROBOT_SIM_VIEWER") == "1":
    try:
        import live_view
        live_view.install()
    except Exception as e:
        print(f"live view off: {type(e).__name__}: {e}", flush=True)
sys.argv = [os.path.join(ev, "client", "run_sim_client_direct.py")] + sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
