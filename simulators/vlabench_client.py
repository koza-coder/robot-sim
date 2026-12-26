# vlabench_client.py (Claude 2026-12-26): plays VLABench tasks (Franka arm, MuJoCo) with a SmolVLA model on vla-server. Position values, movement values and inverse kinematics follow
# LeRobot's src/lerobot/sim/integrations/vlabench.py (Apache-2.0). open3d, rrt_algorithms and openai are only needed to record training data and are replaced by empty modules.
# usage: vlabench_client.py TASK [--check] [--server EXE --model GGUF] [--episodes N] [--seed S] [--replay 20] [--steps 300] [--out DIR]
import argparse, os, random, sys, time
from pathlib import Path
from unittest.mock import MagicMock
import numpy as np
for m in ('open3d', 'rrt_algorithms', 'rrt_algorithms.rrt', 'rrt_algorithms.rrt.rrt', 'rrt_algorithms.rrt.rrt_star', 'rrt_algorithms.search_space', 'rrt_algorithms.search_space.search_space', 'rrt_algorithms.utilities', 'rrt_algorithms.utilities.plotting', 'openai'):
    sys.modules[m] = MagicMock()
_ls = os.listdir
def _listdir(p='.'):  # only the objects of a few tasks are installed; VLABench lists all object folders when it starts
    try: return _ls(p)
    except FileNotFoundError:
        if 'VLABench/assets' in str(p).replace(os.sep, '/'): return []
        raise
os.listdir = _listdir
import cv2
from scipy.spatial.transform import Rotation


class Env:
    def __init__(self, task, seed):
        random.seed(seed); np.random.seed(seed)
        import VLABench.robots, VLABench.tasks  # noqa: F401
        from dm_control.rl.control import PhysicsError
        from VLABench.envs import load_env
        for k in range(20):  # some random layouts are unstable
            try: self.env = load_env(task=task, robot='franka'); break
            except PhysicsError as e: print('unstable layout, next one:', str(e)[:80], flush=True)
        else: sys.exit('FAILED no stable layout')
        t = self.env.task.get_instruction(); self.text = 'primitive: ' + (t if isinstance(t, str) else t[0])  # the training texts (lerobot/vlabench_unified meta/tasks) start with this word
        self.base = np.asarray(self.env.get_robot_frame_position(), float).reshape(3)

    def obs(self, draw=True):
        p = self.env.physics
        img = [p.render(camera_id=c, height=480, width=480) for c in (2, 0, 3)] if draw else None  # front, right, wrist: the order of the training pictures (lerobot/vlabench_unified); LeRobot's player sends 0, 1, 2
        e = np.asarray(self.env.robot.get_ee_state(p), float).ravel()
        r = Rotation.from_quat([e[4], e[5], e[6], e[3]]).as_euler('xyz')
        return img, np.concatenate([e[:3] - self.base, r, e[7:8]])

    def step(self, a):
        from dm_control.utils.inverse_kinematics import qpos_from_site_pose
        p = self.env.physics; rob = self.env.task.robot; q = Rotation.from_euler('xyz', a[3:6]).as_quat()
        ik = qpos_from_site_pose(p, site_name=rob.end_effector_site.full_identifier, target_pos=np.asarray(a[:3], float) + self.base, target_quat=np.array([q[3], q[0], q[1], q[2]]), inplace=False, max_steps=100)
        c = np.zeros(p.data.ctrl.shape[0]); c[:rob.n_dof] = ik.qpos[:rob.n_dof]; c[rob.n_dof:] = 0.04 * float(np.clip(a[6], 0, 1))
        self.env.step(c); return bool(self.env.task.should_terminate_episode(self.env.physics))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('task'); ap.add_argument('--check', action='store_true')
    for k, d in (('server', None), ('model', None), ('out', 'out')): ap.add_argument('--' + k, default=d)
    for k, d in (('episodes', 1), ('seed', 1000), ('replay', 20), ('steps', 300)): ap.add_argument('--' + k, type=int, default=d)
    a = ap.parse_args(); out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    import imageio.v2 as imageio
    import sim_client as sc
    srv = model = None; wins = 0
    if not a.check:
        srv, addr = sc.start_server(str(Path(a.server).resolve()), str(Path(a.model).resolve()), 'f16', out); model = sc.Model(addr, str(Path(__file__).resolve().parent / 'smolvlm2-tokenizer.json'), 300000)
    try:
        for ep in range(a.episodes):
            t0 = time.time(); env = Env(a.task, a.seed + ep); print('instruction: %s | cameras %d | loaded in %.0f s' % (env.text, env.env.physics.model.ncam, time.time() - t0), flush=True)
            img, st = env.obs(); print('position values', st.round(3), flush=True); fr = []; queue = []; ok = False; n = 0; t0 = time.time()
            show = lambda: fr.append(np.concatenate([cv2.resize(i, (256, 256), interpolation=cv2.INTER_AREA) for i in img], 1))
            show()
            if a.check:
                for _ in range(5): env.step(st)
                img, s2 = env.obs(); show(); print('after 5 steps at the same place, moved by', np.abs(s2[:3] - st[:3]).max().round(4), '| %.2f s per step' % ((time.time() - t0) / 5)); imageio.imwrite(out / (a.task + '.png'), np.concatenate(fr, 0)); return
            while n < a.steps and not ok:
                if not queue:
                    q = [sc.resize_with_pad(cv2.resize(i, (224, 224), interpolation=cv2.INTER_AREA).astype(np.float32) / 255, 512) for i in img]
                    s = np.zeros(32, np.float32); s[:7] = st; queue = list(chunk(model, q, s, env.text)[:a.replay, :7])
                ok = env.step(queue.pop(0)); n += 1; d = ok or not queue or n % 2 == 0; i2, st = env.obs(d); img = i2 or img; d and show()
                if n % 100 == 0: print('step', n, flush=True)
            f = out / ('%s-seed%d-%s.mp4' % (a.task, a.seed + ep, 'success' if ok else 'fail')); imageio.mimsave(f, fr, fps=10, macro_block_size=8); wins += ok
            print('EPISODE %d/%d vlabench %s seed %d: %s after %d steps, %.0f s, model %.0f ms per call, %s' % (ep + 1, a.episodes, a.task, a.seed + ep, 'SUCCESS' if ok else 'FAILED', n, time.time() - t0, np.mean(model.ms), f), flush=True)
    finally:
        if srv: srv.kill()


def chunk(m, imgs, state, text):
    q = m.pb.PredictRequest(request_id=m.n); m.n += 1
    for i in imgs: p = q.images.add(); p.encoding, p.height, p.width, p.data = m.pb.Image.F32_RGB_01, 512, 512, np.ascontiguousarray(i, np.float32).tobytes()
    q.lang_tokens.extend(m.tok.encode(text + '\n').ids[:48]); q.state.extend(state.tolist()); m.sock.send(q.SerializeToString())
    r = m.pb.PredictResponse(); r.ParseFromString(m.sock.recv())
    if r.error: raise RuntimeError('vla-server: ' + r.error)
    m.ms.append(r.latency_ms_total); c = np.array(r.action_chunk, np.float32).reshape(r.chunk_size, r.action_dim); assert np.isfinite(c).all(); return c


if __name__ == '__main__':
    main(); sys.stdout.flush(); os._exit(0)
