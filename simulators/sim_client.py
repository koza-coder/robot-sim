# sim_client.py (2026-12-25, Claude): plays gym-aloha or Meta-World episodes with a robot model served by vla-server. No torch, no LeRobot.
# Sources: request format and image handling from vla.cpp eval/client/vla_cpp_client.py (Apache 2.0); the Meta-World camera setup, picture flip,
# task sentences (metaworld_config.json) and step limits from LeRobot v0.6.0 envs/metaworld.py (Apache 2.0).
# usage: python sim_client.py aloha|metaworld [--task T] [--episodes N] [--seed S] [--replay K] [--addr tcp://127.0.0.1:5555] [--out DIR] [--no-model] [--view]
#        [--server VLA_SERVER_EXE --model FILE.gguf]  = starts the server itself on a free port and stops it at the end
#   aloha tasks: transfer_cube, insertion. metaworld tasks: e.g. button-press-v3, drawer-open-v3 (list: --task list)
#   --no-model = zero actions, tests drawing and physics only
# Prints one EPISODE line per episode and a RESULT line. Drawing: MUJOCO_GL=egl (Linux) or wgl (Windows), both OpenGL.
import argparse, json, os, sys, time
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "wgl" if sys.platform == "win32" else "egl")
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "setup"))  # vla_pb2.py


def resize_with_pad(img, size):
    """HWC float image -> size x size, bilinear with half-pixel centres, padding on the left and top (as torch interpolate + pad in the vla.cpp client)."""
    h, w = img.shape[:2]
    r = max(w / size, h / size)
    nh, nw = int(h / r), int(w / r)

    def axis(n, m):
        x = np.clip((np.arange(m) + 0.5) * n / m - 0.5, 0, n - 1)
        lo = np.floor(x).astype(int)
        return lo, np.minimum(lo + 1, n - 1), (x - lo).astype(np.float32)

    y0, y1, fy = axis(h, nh)
    x0, x1, fx = axis(w, nw)
    fy, fx = fy[:, None, None], fx[None, :, None]
    top = img[y0][:, x0] * (1 - fx) + img[y0][:, x1] * fx
    bot = img[y1][:, x0] * (1 - fx) + img[y1][:, x1] * fx
    out = np.zeros((size, size, 3), np.float32)
    out[size - nh:, size - nw:] = top * (1 - fy) + bot * fy
    return out


class LiveView:
    """Our robot-sim window (viewer.py): free 3D camera, zoom, side views. An error closes the view, never the episode."""

    def __init__(self):
        import subprocess, tempfile
        self.dir = tempfile.mkdtemp(prefix="sim-view-")
        self.log = open(Path(self.dir) / "viewer.log", "w")
        self.p = subprocess.Popen([sys.executable, str(HERE.parent / "classic-renderer" / "viewer.py")], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=self.log,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.n = 0
        print("live view started, log", self.log.name, flush=True)

    def send(self, msg):
        import pickle
        if self.p is None:
            return
        try:
            pickle.dump(msg, self.p.stdin, protocol=4)
            self.p.stdin.flush()
        except OSError as e:
            print("live view off:", e, flush=True)
            self.p = None

    def scene(self, model, text):
        import mujoco
        self.n += 1
        path = str(Path(self.dir) / f"scene-{self.n}.mjb")
        mujoco.mj_saveModel(model, path, None)
        self.send(("model", path, text))

    def state(self, data, episode, step):
        self.send(("state", data.qpos.copy(), data.mocap_pos.copy(), data.mocap_quat.copy(), episode, step))


class Aloha:
    """Two arms, 14 joints, one 480x640 camera from above. Model: ACT, raw picture and state, actions replayed in chunks of 100."""
    fps, max_steps, replay, tasks = 50, 400, 100, ("transfer_cube", "insertion")

    def __init__(self, task):
        from gym_aloha.env import AlohaEnv
        self.env = AlohaEnv(task, obs_type="pixels_agent_pos")
        self.text = None

    def reset(self, seed):
        return self._obs(self.env.reset(seed=seed)[0])

    def step(self, a):
        o, _, _, _, info = self.env.step(a.astype(np.float64))
        return self._obs(o), bool(info["is_success"])

    def _obs(self, o):
        return o["pixels"]["top"], o["agent_pos"]

    def prepare(self, img, state):
        return img.astype(np.float32) / 255.0, state

    def mj(self):
        ph = self.env._env.physics
        return ph.model.ptr, ph.data.ptr


class MetaWorld:
    """One arm, action = hand movement x y z + gripper, one 480x480 camera. Model: SmolVLA, 512x512 picture, chunks of 50."""
    fps, max_steps, replay = 80, 500, 50
    cfg = json.loads((HERE / "metaworld_config.json").read_text(encoding="utf-8"))
    tasks = tuple(cfg["TASK_DESCRIPTIONS"])

    def __init__(self, task):
        import metaworld
        mt1 = metaworld.MT1(task, seed=42)
        self.env = mt1.train_classes[task](render_mode="rgb_array", camera_name="corner2")
        self.env.set_task(mt1.train_tasks[0])
        self.env.model.cam_pos[2] = [0.75, 0.075, 0.7]
        self.env.reset()
        self.env._freeze_rand_vec = False  # otherwise every episode starts the same
        self.text = self.cfg["TASK_DESCRIPTIONS"][task]

    def reset(self, seed):
        return self._obs(self.env.reset(seed=seed)[0])

    def step(self, a):
        o, _, _, _, info = self.env.step(np.clip(a, -1, 1).astype(np.float32))
        return self._obs(o), bool(info.get("success", 0))

    def _obs(self, o):
        return np.flip(self.env.render(), (0, 1)).copy(), o[:4]  # this camera is upside down

    def prepare(self, img, state):
        s = np.zeros(32, np.float32)
        s[:4] = state
        return resize_with_pad(img.astype(np.float32) / 255.0, 512), s

    def mj(self):
        u = self.env.unwrapped
        return u.model, u.data


def start_server(exe, model, dtype, out):
    """-> (process, address); waits until the server answers requests"""
    import socket, subprocess
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        addr = f"tcp://127.0.0.1:{s.getsockname()[1]}"
    log = out / "server.log"
    cmd = [exe, "--bind", addr] + (["--weight-dtype", dtype] if dtype else []) + [model]
    p = subprocess.Popen(cmd, cwd=Path(exe).resolve().parent, stdout=open(log, "w"), stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    t0 = time.time()
    while "vla-server: bound" not in log.read_text(errors="replace"):
        if p.poll() is not None or time.time() - t0 > 600:
            p.kill()
            sys.exit("FAILED: the server did not start:\n" + log.read_text(errors="replace")[-1500:])
        time.sleep(0.5)
    print(f"server ready after {time.time() - t0:.0f} s, log {log}", flush=True)
    return p, addr


class Model:
    def __init__(self, addr, tokenizer, timeout_ms):
        import zmq
        import vla_pb2
        self.pb = vla_pb2
        self.sock = zmq.Context.instance().socket(zmq.REQ)
        self.sock.setsockopt(zmq.LINGER, 0)
        self.sock.setsockopt(zmq.RCVTIMEO, timeout_ms)
        self.sock.connect(addr)
        self.tok = None
        if tokenizer:
            from tokenizers import Tokenizer
            self.tok = Tokenizer.from_file(str(tokenizer))
        self.n, self.ms = 0, []

    def chunk(self, img, state, text):
        q = self.pb.PredictRequest(request_id=self.n)
        self.n += 1
        p = q.images.add()
        p.encoding, p.height, p.width, p.data = self.pb.Image.F32_RGB_01, img.shape[0], img.shape[1], np.ascontiguousarray(img, np.float32).tobytes()
        if text is not None:
            q.lang_tokens.extend(self.tok.encode(text + "\n").ids[:48])
        q.state.extend(np.asarray(state, np.float32).tolist())
        self.sock.send(q.SerializeToString())
        r = self.pb.PredictResponse()
        r.ParseFromString(self.sock.recv())
        if r.error:
            raise RuntimeError("vla-server: " + r.error)
        self.ms.append(r.latency_ms_total)
        a = np.array(r.action_chunk, np.float32).reshape(r.chunk_size, r.action_dim)
        if not np.isfinite(a).all():
            raise RuntimeError("model returned NaN or infinity")
        return a


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sim", choices=("aloha", "metaworld"))
    ap.add_argument("--task")
    ap.add_argument("--episodes", type=int, default=1)
    ap.add_argument("--seed", type=int, default=1000)
    ap.add_argument("--replay", type=int)
    ap.add_argument("--addr", default="tcp://127.0.0.1:5555")
    ap.add_argument("--server", help="vla-server to start (with --model)")
    ap.add_argument("--model")
    ap.add_argument("--weight-dtype", help="passed to the server (f16 on ARM)")
    ap.add_argument("--tokenizer", default=str(HERE / "smolvlm2-tokenizer.json"))
    ap.add_argument("--out", default="out")
    ap.add_argument("--steps", type=int)
    ap.add_argument("--timeout", type=int, default=300, help="seconds to wait for one model call")
    ap.add_argument("--view", action="store_true", help="show the robot-sim window")
    ap.add_argument("--no-model", action="store_true")
    a = ap.parse_args()
    S = Aloha if a.sim == "aloha" else MetaWorld
    if a.task == "list":
        print("\n".join(S.tasks))
        return 0
    task = a.task or ("transfer_cube" if a.sim == "aloha" else "button-press-v3")
    if task not in S.tasks:
        sys.exit(f"FAILED unknown task {task}; use --task list")
    import imageio.v2 as imageio
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    server = None
    if a.server and not a.no_model:
        if not a.model or not Path(a.model).is_file():
            sys.exit(f"FAILED: model file not found: {a.model}")
        server, a.addr = start_server(str(Path(a.server).resolve()), str(Path(a.model).resolve()), a.weight_dtype, out)
    try:
        return play(a, S, task, out, imageio)
    finally:
        if server:
            server.kill()


def play(a, S, task, out, imageio):
    env = S(task)
    limit, replay = a.steps or S.max_steps, a.replay or S.replay
    model = None if a.no_model else Model(a.addr, a.tokenizer if env.text else None, a.timeout * 1000)
    adim = 14 if a.sim == "aloha" else 4
    wins = 0
    view = LiveView() if a.view else None
    for ep in range(a.episodes):
        img, state = env.reset(a.seed + ep)
        t0, frames, queue, ok, n = time.time(), [img], [], False, 0
        if view:
            view.scene(env.mj()[0], env.text or task.replace('_', ' '))
        while n < limit and not ok:
            if model is None:
                act = np.array(state[:14], np.float32) if a.sim == "aloha" else np.zeros(4, np.float32)
            else:
                if not queue:
                    queue = list(model.chunk(*env.prepare(img, state), env.text)[:replay, :adim])
                act = queue.pop(0)
            (img, state), ok = env.step(act)
            n += 1
            frames.append(img)
            if view:
                view.state(env.mj()[1], ep + 1, n)
        dt = time.time() - t0
        name = out / f"{a.sim}-{task}-seed{a.seed + ep}-{'success' if ok else 'fail'}.mp4"
        imageio.mimsave(name, frames[::2], fps=S.fps // 2, macro_block_size=8)
        wins += ok
        ms = f", model {np.mean(model.ms):.0f} ms per call" if model else ""
        print(f"EPISODE {ep + 1}/{a.episodes} {a.sim} {task} seed {a.seed + ep}: {'SUCCESS' if ok else 'FAILED'} after {n} steps, {dt:.0f} s{ms}, picture mean {frames[-1].mean():.0f}, {name}", flush=True)
    print(f"RESULT {a.sim} {task}: {wins}/{a.episodes} successful")
    return 0


if __name__ == "__main__":
    rc = main()
    sys.stdout.flush()
    os._exit(rc)  # MuJoCo's drawing context prints harmless errors when Python tears it down
