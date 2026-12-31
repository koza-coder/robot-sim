# interactive.py (Claude 2026-12-14): interactive robot console. Opens the live 3D window (viewer.py) with a command line,
# a 3ds Max style toolbar (select / move / rotate objects, play/pause, stop) and the scene's known commands.
# You type an instruction; the robot (SmolVLA via vla-server) runs it until LIBERO says it is done (known commands only),
# you stop it, or the step limit. The scene does not reset between commands, so commands can be chained.
# Pause (Space) -> move/rotate objects with the toolbar tools -> resume (Space): the robot re-plans from the new scene.
# A (auto reset) on: the layout is reset before a command if another command ran since the last reset.
# Commands can also be typed into this console: plain text = a command; /pause /resume /stop /reset /scene /layout /auto /quit.
# usage: python interactive.py [--suite goal] [--task 0] [--start 0] [--vla-addr tcp://127.0.0.1:5555] [--max-steps 300]
#                              [--replay 10] [--video DIR]
import argparse, difflib, json, os, pickle, queue, re, subprocess, sys, tempfile, threading, time
here = os.path.dirname(os.path.abspath(__file__))
root = os.path.dirname(here)  # install root (this file sits in classic-renderer)
sys.path.insert(0, os.path.join(root, 'setup'))
import vla_pb2  # noqa: F401  (vla_cpp_client._load_pb returns this module from sys.modules)
ev = os.path.join(root, 'vla-eval', 'eval')
sys.path.insert(0, ev)
import numpy as np
import mujoco
from client.vla_cpp_client import VlaCppClient
from client.adapters import LeRobotPipelineAdapter, Evo1PipelineAdapter, OctoPipelineAdapter, Gr00tPipelineAdapter
from sim.libero.libero_env import LiberoEnv
import contrast
contrast.install()
if os.environ.get('ROBOT_SIM_N16_MODEL'):  # GR00T N1.6: 224 or 252 px, from the model file
    import gr00t_n16
    gr00t_n16.install(os.environ['ROBOT_SIM_N16_MODEL'])


def log(text):
    print('%s %s' % (time.strftime('%H:%M:%S'), text), flush=True)


def closest(text, known):  # the known command that shares most words with the text
    words = lambda t: set(re.findall('[a-z]+', t.lower())) - {'the', 'a', 'and', 'it', 'of', 'to'}
    w = words(text)
    return max(known, key=lambda k: (2 * len(w & words(k)) / (len(w) + len(words(k)) or 1), difflib.SequenceMatcher(None, text.lower(), k.lower()).ratio()))


def flat_names(d):
    out = set()
    for v in (d or {}).values():
        out.update(v if isinstance(v, (list, tuple)) else [v])
    return out


class Viewer:
    """viewer.py as a child process: pickles to its stdin, JSON lines back from its stdout."""

    def __init__(self, inbox, log_path):
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
        if sys.platform.startswith('linux') and env.get('WAYLAND_DISPLAY') and not env.get('DISPLAY'):
            env.setdefault('PYGLFW_LIBRARY_VARIANT', 'wayland')
        self.dir = tempfile.mkdtemp(prefix='robot-sim-view-')
        self.log = open(log_path or os.path.join(self.dir, 'viewer.log'), 'w')
        flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        self.proc = subprocess.Popen([sys.executable, os.path.join(here, 'viewer.py')], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=self.log, env=env, creationflags=flags)
        self.count = 0
        threading.Thread(target=self._read, args=(inbox,), daemon=True).start()
        log('window: started, log %s' % self.log.name)

    def _read(self, inbox):
        for line in self.proc.stdout:
            try:
                inbox.put(json.loads(line))
            except ValueError:
                pass
        inbox.put({'t': 'quit', 'why': 'window closed'})

    def send(self, msg):
        if self.proc.poll() is not None:
            return
        try:
            pickle.dump(msg, self.proc.stdin, protocol=4)
            self.proc.stdin.flush()
        except OSError:
            pass

    def scene(self, model, task):
        self.count += 1
        path = os.path.join(self.dir, 'scene-%d.mjb' % self.count)
        mujoco.mj_saveModel(model, path, None)
        self.send(('model', path, task))


def console(inbox):
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        if line.startswith('/'):
            word = line[1:].split()[0].lower()
            inbox.put({'t': {'pause': 'toggle', 'resume': 'toggle', 'reset': 'same'}.get(word, word), 'want': word})
        else:
            inbox.put({'t': 'cmd', 'text': line})


class Session:
    def __init__(self, a):
        self.a = a
        self.suite = 'libero_' + a.suite if not a.suite.startswith('libero_') else a.suite
        self.task = a.task
        self.inbox = queue.Queue()
        client = VlaCppClient(vla_addr=a.vla_addr, arch=a.arch, tokenizer_name=a.tokenizer, image_size=None, max_state_dim=None,
                              real_action_dim=7, image_keys=['observation.images.image', 'observation.images.image2'],
                              max_length=None, recv_timeout_ms=a.timeout * 1000, n_action_steps=a.replay, stats_json=a.stats_json,
                              bitvla_unnorm_key=None)
        adapter = {'evo1': Evo1PipelineAdapter, 'octo': OctoPipelineAdapter, 'gr00t_n1_6': Gr00tPipelineAdapter, 'gr00t_n1_7': Gr00tPipelineAdapter}.get(a.arch, LeRobotPipelineAdapter)  # as vla.cpp's LIBERO client
        self.policy = adapter(client=client)
        self.view = Viewer(self.inbox, a.viewer_log)
        self.env = None
        self.mode, self.command, self.goal, self.step, self.result, self.ms = 'idle', '', None, 0, '', 0.0
        self.replan = False
        self.tip = None                        # TurboVLA: the closest known command when the typed one is worded differently
        self.hold, self.after_left = None, 0   # after a DONE: hold action and steps still to run (--after)
        self.auto_reset, self.used = a.auto_reset or a.arch in ('turbovla', 'smolvla', 'pi05', 'evo1'), False   # used = a command ran since the last reset
        self.sent = None                       # the instruction the model got last (logged when it changes)
        self.n_scene = 0                       # --video: scenes opened so far (one folder each, never overwritten)
        self.t_model = self.t_rest = 0.0
        self.make_env(a.start)

    # ---- scene
    def make_env(self, start):
        if self.env is not None:
            self.env.close()
        t0 = time.time()
        self.n_scene += 1
        video = os.path.join(self.a.video, '%02d-%s-task%d' % (self.n_scene, self.suite, self.task)) if self.a.video else None
        if video:
            os.makedirs(video, exist_ok=True)
        self.env = LiberoEnv(self.suite, self.task, output_video_dir=video, episode_index=start)
        self.scene_text = self.env.task_description
        self.known = self.known_commands()
        log('scene: %s task %d "%s" (%.1f s), known commands: %d' % (self.suite, self.task, self.scene_text, time.time() - t0, len(self.known)))
        self.new_layout(first=True)

    def new_layout(self, first=False):
        self.env.task_description = self.scene_text      # forget the last command
        obs, _ = self.env.reset(_record_video=False)   # --video: only frames of robot steps (and the after-success steps)
        self.inner.ignore_done = True          # chained commands: no 1000-step horizon
        self.obs = obs
        self.used, self.replan, self.sent = False, False, None
        self.hold = None
        self.policy.reset()
        self.mode, self.command, self.goal, self.step, self.result = 'idle', '', None, 0, ''
        self.view.scene(self.model, self.scene_text)
        self.send_state()
        self.send_ui()
        if not first:
            log('layout: initial state %d' % (self.env.init_state_id - 1))

    @property
    def inner(self):
        return self.env._env.env

    @property
    def model(self):
        m = self.inner.sim.model
        return getattr(m, '_model', m)

    @property
    def data(self):
        d = self.inner.sim.data
        return getattr(d, '_data', d)

    def known_commands(self):
        from libero.libero import get_libero_path
        from libero.libero.envs.bddl_utils import robosuite_parse_problem
        here_objs = flat_names(self.inner.parsed_problem.get('objects')) | flat_names(self.inner.parsed_problem.get('fixtures'))
        out = {}
        suite = self.env.task_suite
        order = [self.task] + [i for i in range(suite.n_tasks) if i != self.task]
        for i in order:
            t = suite.get_task(i)
            try:
                prob = robosuite_parse_problem(os.path.join(get_libero_path('bddl_files'), t.problem_folder, t.bddl_file))
            except Exception:
                continue
            objs = flat_names(prob.get('objects')) | flat_names(prob.get('fixtures'))
            if objs == here_objs and t.language not in out:
                out[t.language] = prob['goal_state']
        return out

    # ---- viewer traffic
    def send_state(self):
        d = self.data
        self.view.send(('state', d.qpos.copy(), d.mocap_pos.copy(), d.mocap_quat.copy(), 1, self.step))

    def send_ui(self):
        if self.a.arch in contrast.MODELS:
            self.view.send(('contrast', contrast.state['on']))
        self.view.send(('ui', {'mode': self.mode, 'command': self.command, 'step': self.step, 'max_steps': self.a.max_steps,
                               'ms': self.ms, 'result': self.result, 'known': list(self.known), 'goal_known': self.goal is not None,
                               'auto_reset': self.auto_reset, 'tip': self.tip,
                               'scene': '%s %d, layout %d' % (self.suite.replace('libero_', ''), self.task, self.env.init_state_id - 1)}))

    # ---- requests
    def handle(self, m):
        t = m.get('t')
        if t == 'cmd':
            text = ' '.join(str(m.get('text', '')).split())
            if not text:
                return True
            if self.auto_reset and self.used:
                log('auto reset')
                self.same_layout()
            match = {k.lower(): k for k in self.known}.get(text.lower().rstrip('.'))
            self.command = match or text
            self.goal = self.known.get(match) if match else None
            self.env.task_description = self.command
            # self.obs was made before this command and still carries the previous instruction: without this line the
            # model's first answer (all --replay actions of it) is for the previous command
            self.obs = dict(self.obs, task_description=self.command)
            self.used, self.sent, self.hold = True, None, None
            self.policy.reset()
            self.step, self.result, self.ms, self.mode, self.replan = 0, '', 0.0, 'running', False
            self.t_model = self.t_rest = 0.0
            log('command: "%s" (%s)' % (self.command, 'known: LIBERO checks DONE' if self.goal else 'free text: no DONE check, stop it yourself'))
            self.tip = closest(text, self.known) if not match and self.known and self.a.arch == 'turbovla' else None
            if self.tip:
                log('tip: TurboVLA often does something else when a command is worded differently. Closest known command: "%s"' % self.tip)
        elif t == 'toggle':
            want = m.get('want')
            if self.mode == 'running' and want != 'resume':
                self.mode = 'paused'
                log('paused at step %d' % self.step)
            elif self.mode == 'paused' and want != 'pause':
                self.mode = 'running'
                if self.replan:
                    self.policy.reset()        # objects moved: drop the rest of the old action chunk, ask the model again
                    self.replan = False
                log('resumed at step %d' % self.step)
        elif t == 'stop':
            if self.mode != 'idle':
                self.mode, self.result, self.hold = 'idle', 'STOPPED', None
                self.policy.reset()
                log('stopped at step %d %s' % (self.step, self.timing()))
        elif t == 'scene':
            self.task = (self.task + 1) % self.env.task_suite.n_tasks
            self.make_env(0)
        elif t == 'layout':
            self.new_layout()
        elif t == 'same':  # R / reset: the layout shown now again (reset() moves on to the next stored layout)
            self.same_layout()
        elif t == 'auto':
            self.auto_reset = not self.auto_reset
            log('auto reset before a command: %s' % ('on' if self.auto_reset else 'off'))
        elif t == 'contrast' and self.a.arch in contrast.MODELS:
            contrast.switch()
        elif t == 'move':
            self.move(m)
        elif t == 'quit':
            log('quit (%s)' % m.get('why', 'asked'))
            return False
        self.send_ui()
        return True

    def same_layout(self):
        self.env.init_state_id -= getattr(self.env, '_reset_stride', 1)
        self.new_layout()

    def move(self, m):
        if self.mode == 'running':
            log('move refused: the robot is running')
            return
        b = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY.value, m.get('body', ''))
        if b < 0 or self.model.body_jntnum[b] < 1:
            log('move refused: no movable body %s' % m.get('body'))
            return
        j = self.model.body_jntadr[b]
        if self.model.jnt_type[j] != mujoco.mjtJoint.mjJNT_FREE.value:
            log('move refused: %s has no free joint' % m.get('body'))
            return
        qa, da = self.model.jnt_qposadr[j], self.model.jnt_dofadr[j]
        quat = np.asarray(m['quat'], float)
        self.data.qpos[qa:qa + 3] = m['pos']
        self.data.qpos[qa + 3:qa + 7] = quat / np.linalg.norm(quat)
        self.data.qvel[da:da + 6] = 0
        mujoco.mj_forward(self.model, self.data)
        self.replan = True
        self.obs = self.env._format_raw_obs(self.inner._get_observations(force_update=True))
        log('moved %s to %s' % (m.get('body'), np.round(self.data.qpos[qa:qa + 3], 3).tolist()))
        self.send_state()

    # ---- robot
    def timing(self):
        n = max(1, self.step)
        return '(model %.1f s, simulator + window + video %.1f s = %.0f ms per step)' % (self.t_model, self.t_rest, 1000 * self.t_rest / n)

    def run_step(self):
        if self.hold is not None:              # after a DONE: arm holds still, gripper keeps its last command, scene settles
            raw, _r, _d, _i = self.env._env.step(self.hold)
            self.obs = self.env._format_raw_obs(raw)
            self.env._append_video_frame(self.obs)
            self.send_state()
            self.after_left -= 1
            if self.after_left <= 0:
                self.hold, self.mode = None, 'idle'
                log('after success: %d more steps done' % self.a.after)
            self.send_ui()
            return
        if self.obs['task_description'] != self.sent:
            self.sent = self.obs['task_description']
            log('step %d: the model gets "%s"' % (self.step, self.sent))
        t0 = time.time()
        action = self.policy.get_action(self.obs)
        dt = time.time() - t0
        if dt > 0.05:
            self.ms = dt * 1000
        self.t_model += dt
        t1 = time.time()
        raw, _r, _d, _i = self.env._env.step(action)
        self.obs = self.env._format_raw_obs(raw)
        self.env._append_video_frame(self.obs)
        self.step += 1
        self.send_state()
        self.t_rest += time.time() - t1
        if self.goal is not None:
            self.inner.parsed_problem['goal_state'] = self.goal
            try:
                done = bool(self.env._env.check_success())
            except Exception as e:
                log('DONE check failed (%s: %s), switched off for this command' % (type(e).__name__, e))
                self.goal, done = None, False
            if done:
                self.result = 'DONE'
                log('DONE after %d steps: "%s" %s' % (self.step, self.command, self.timing()))
                if self.a.after > 0:
                    self.hold = np.zeros_like(np.asarray(action, dtype=np.float64))
                    self.hold[-1] = np.asarray(action, dtype=np.float64)[-1]
                    self.after_left = self.a.after
                else:
                    self.mode = 'idle'
        if self.mode == 'running' and self.hold is None and self.step >= self.a.max_steps:
            self.mode = 'idle'
            self.result = 'NOT DONE (step limit)' if self.goal is not None else 'step limit'
            log('%s after %d steps: "%s" %s' % (self.result, self.step, self.command, self.timing()))
        self.send_ui()

    def loop(self):
        threading.Thread(target=console, args=(self.inbox,), daemon=True).start()
        while True:
            try:
                msgs = [self.inbox.get(timeout=None if self.mode != 'running' else 0)]
            except queue.Empty:
                msgs = []
            while True:
                try:
                    msgs.append(self.inbox.get_nowait())
                except queue.Empty:
                    break
            for m in msgs:
                if not self.handle(m):
                    return
            if self.mode == 'running':
                self.run_step()
            if self.mode == 'idle':
                self.end_clip()

    def end_clip(self):
        # --video: one mp4 per command (its robot steps + the after-success steps), closed when the robot is idle again,
        # so the Stop button of the launcher (kills the process) cannot leave a broken file
        if self.env._video_writer is not None:
            path = os.path.join(str(self.env._output_video_dir), 'episode_%06d.mp4' % self.env._episode_index)
            self.env._finalize_episode_video()
            log('video saved: %s' % path)

    def close(self):
        try:
            self.env.close()
        except Exception:
            pass
        try:
            self.view.proc.stdin.close()
        except OSError:
            pass


def main():
    p = argparse.ArgumentParser(description='interactive robot console (LIBERO + SmolVLA via vla-server)')
    p.add_argument('--suite', default='goal', help='goal, spatial, object, 10 or 90 (default goal: 10 commands share one kitchen)')
    p.add_argument('--task', type=int, default=0, help='scene = this task of the suite (default 0)')
    p.add_argument('--start', type=int, default=0, help='initial layout (0-49)')
    p.add_argument('--vla-addr', default='tcp://127.0.0.1:5555')
    p.add_argument('--max-steps', type=int, default=300, help='step limit per command (default 300)')
    p.add_argument('--arch', default='smolvla', help='model type: smolvla, turbovla, pi05, evo1, octo, gr00t_n1_6, gr00t_n1_7 (default smolvla)')
    p.add_argument('--tokenizer', default=None, help='tokenizer folder or HF id (GR00T N1.6: the model folder)')
    p.add_argument('--stats-json', default=None, help='dataset statistics file (GR00T N1.6: dataset_statistics.json in the model folder)')
    p.add_argument('--replay', type=int, default=10, help='actions used from each model answer (default 10)')
    p.add_argument('--timeout', type=int, default=300, help='seconds to wait for one model answer (default 300)')
    p.add_argument('--after', type=int, default=0, help='extra steps after a DONE: arm holds still, the scene settles (default 0)')
    p.add_argument('--auto-reset', action='store_true', help='reset the layout before each new command (key A switches it; always on at the start with TurboVLA, SmolVLA, pi0.5 and Evo-1)')
    p.add_argument('--video', default=None, help='folder for the session videos: one mp4 per command, robot camera views (optional)')
    p.add_argument('--viewer-log', default=None)
    a = p.parse_args()
    s = Session(a)
    log('ready: type a command in the window (T) or here; Space pauses, S stops, Esc closes the window')
    try:
        s.loop()
    except KeyboardInterrupt:
        log('interrupted (Ctrl-C): closing the scene')
    finally:
        s.close()


if __name__ == '__main__':
    main()
