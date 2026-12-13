# run_client.py (Claude 2026-11-12): starts vla.cpp's LIBERO client with the shipped vla_pb2.py, so no protoc is needed on Windows.
# usage: python run_client.py <args of eval/client/run_sim_client_direct.py>
import os, sys, runpy
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
import vla_pb2  # noqa: F401  (vla_cpp_client._load_pb returns this module from sys.modules)
ev = os.path.join(here, "vla-eval", "eval")
sys.path.insert(0, ev)
# progress: one flushed "PROGRESS step N" line every 10 env steps (run-episode.ps1 draws its bar from it)
from client.vla_cpp_client import VlaCppClient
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
# first initial state (run-episode.ps1 "start" argument): the LIBERO env takes episode_index, the client has no option for it
_start = int(os.environ.get("ROBOT_SIM_START", "0") or 0)
if _start:
    import gymnasium as gym
    _make = gym.make
    def _make_start(env_id, *a, **kw):
        kw.setdefault("episode_index", _start)
        env = _make(env_id, *a, **kw)
        print(f"initial states from {env.unwrapped.init_state_id}", flush=True)
        return env
    gym.make = _make_start
# live 3D window (viewer.py), only when ROBOT_SIM_VIEWER=1
if os.environ.get("ROBOT_SIM_VIEWER") == "1":
    try:
        import live_view
        live_view.install()
    except Exception as e:
        print(f"live view off: {type(e).__name__}: {e}", flush=True)
sys.argv = [os.path.join(ev, "client", "run_sim_client_direct.py")] + sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
