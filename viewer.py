# viewer.py (Claude 2026-12-03): live 3D window for the robot simulation. Started by live_view.py, which feeds it pickled messages on stdin:
#   ('model', mjb_path, task_text)                       a new scene (every episode)
#   ('state', qpos, mocap_pos, mocap_quat, episode, step) the joint positions after a simulator step
# Mouse: left drag = rotate, right drag = move, wheel = zoom (Shift = the other plane). Keys: C = next view, R = reset camera, Esc = close.
# Picture in picture: one of three views is big (free 3D view, front camera, wrist camera), the other two are small squares
# bottom right (square like the images the policy gets). The mouse always moves the free view.
# The window stays open after the run ends; close it by hand.
# Test switches: ROBOT_SIM_VIEWER_EXIT=1 closes at end of input; ROBOT_SIM_VIEWER_SNAP=DIR saves snap-N.jpg every 40th state.
import math, os, pickle, sys, threading
import numpy as np
import mujoco
import glfw

# (label, camera name in the model; None = the free camera)
VIEWS = (('free view', None), ('front camera', 'agentview'), ('wrist camera', 'robot0_eye_in_hand'))

lock = threading.Lock()
latest = {'model': None, 'state': None, 'eof': False}


def reader():
    try:
        while True:
            msg = pickle.load(sys.stdin.buffer)
            with lock:
                if msg[0] == 'model':
                    latest['model'], latest['state'] = msg, None
                else:
                    latest['state'] = msg
    except Exception:
        pass
    with lock:
        latest['eof'] = True


class View:
    def __init__(self, win):
        self.win = win
        self.model = self.data = self.scene = self.context = None
        self.cam = mujoco.MjvCamera()
        mujoco.mjv_defaultCamera(self.cam)
        self.opt = mujoco.MjvOption()
        self.opt.geomgroup[0] = 0      # collision shapes, hidden as in the camera images
        self.opt.sitegroup[:] = 0
        self.home = None
        self.task = ''
        self.label = ''
        self.last = (0.0, 0.0)
        self.main = 0
        self.views = [(VIEWS[0][0], self.cam)]
        self.fixed_scene = None
        glfw.set_cursor_pos_callback(win, self.on_move)
        glfw.set_mouse_button_callback(win, self.on_button)
        glfw.set_scroll_callback(win, self.on_scroll)
        glfw.set_key_callback(win, self.on_key)

    def load(self, path, task):
        model = mujoco.MjModel.from_binary_path(path)
        try:
            os.remove(path)
        except OSError:
            pass
        if self.context is not None:
            self.context.free()
        self.model, self.data = model, mujoco.MjData(model)
        self.scene = mujoco.MjvScene(model, maxgeom=10000)
        self.context = mujoco.MjrContext(model, mujoco.mjtFontScale.mjFONTSCALE_150.value)
        self.fixed_scene = mujoco.MjvScene(model, maxgeom=10000)   # its own scene: mouse moves use the free view's
        self.views = [(VIEWS[0][0], self.cam)]
        for label, name in VIEWS[1:]:
            i = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_CAMERA.value, name)
            if i >= 0:
                c = mujoco.MjvCamera()
                c.type = mujoco.mjtCamera.mjCAMERA_FIXED.value
                c.fixedcamid = i
                self.views.append((label, c))
        self.task = task
        mujoco.mj_forward(model, self.data)
        if self.home is None:
            self.home = self.camera_from_scene()
            self.reset_camera()

    def camera_from_scene(self):
        # start close to the camera the policy sees ('agentview'), a little farther out
        i = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_CAMERA.value, 'agentview')
        if i < 0:
            return (self.model.stat.center.copy(), 1.5 * self.model.stat.extent, 180.0, -30.0)
        pos = self.data.cam_xpos[i].copy()
        fwd = -self.data.cam_xmat[i].reshape(3, 3)[:, 2]
        dist = 1.2
        look = pos + fwd * dist
        return (look, dist * 1.25, math.degrees(math.atan2(fwd[1], fwd[0])), math.degrees(math.asin(max(-1.0, min(1.0, fwd[2])))))

    def reset_camera(self):
        if self.home is None:
            return
        look, dist, az, el = self.home
        self.cam.type = mujoco.mjtCamera.mjCAMERA_FREE.value
        self.cam.lookat[:] = look
        self.cam.distance, self.cam.azimuth, self.cam.elevation = dist, az, el

    def set_state(self, msg):
        _, qpos, mpos, mquat, episode, step = msg
        if self.model is None or len(qpos) != self.model.nq:
            return
        self.data.qpos[:] = qpos
        if self.model.nmocap:
            self.data.mocap_pos[:] = mpos
            self.data.mocap_quat[:] = mquat
        mujoco.mj_forward(self.model, self.data)
        self.label = 'episode %d   step %d' % (episode, step)

    def render_view(self, camera, rect):
        scene = self.scene if camera is self.cam else self.fixed_scene
        mujoco.mjv_updateScene(self.model, self.data, self.opt, None, camera, mujoco.mjtCatBit.mjCAT_ALL.value, scene)
        mujoco.mjr_render(rect, scene, self.context)

    def text(self, rect, text):
        mujoco.mjr_overlay(mujoco.mjtFont.mjFONT_NORMAL.value, mujoco.mjtGridPos.mjGRID_TOPLEFT.value, rect, text, '', self.context)

    def draw(self, rect):
        main = self.main % len(self.views)
        label, camera = self.views[main]
        self.render_view(camera, rect)
        self.text(rect, self.task + '\n' + self.label + '\n' + label + ' (C: next view)')
        others = [v for i, v in enumerate(self.views) if i != main]
        side = max(80, min(int(rect.height * 0.34), int(rect.width * 0.3)))
        gap, edge = 10, 3
        x = rect.left + rect.width - side - gap
        for k, (name, cam) in enumerate(others):
            y = rect.bottom + gap + (len(others) - 1 - k) * (side + gap)
            mujoco.mjr_rectangle(mujoco.MjrRect(x - edge, y - edge, side + 2 * edge, side + 2 * edge), 0.9, 0.9, 0.9, 1.0)
            box = mujoco.MjrRect(x, y, side, side)
            self.render_view(cam, box)
            self.text(box, name)

    def snapshot(self, path):
        import imageio
        mujoco.mjr_setBuffer(mujoco.mjtFramebuffer.mjFB_OFFSCREEN.value, self.context)
        w, h = self.context.offWidth, self.context.offHeight
        rect = mujoco.MjrRect(0, 0, w, h)
        self.draw(rect)
        rgb = np.zeros((h, w, 3), dtype=np.uint8)
        mujoco.mjr_readPixels(rgb, None, rect, self.context)
        mujoco.mjr_setBuffer(mujoco.mjtFramebuffer.mjFB_WINDOW.value, self.context)
        imageio.imwrite(path, rgb[::-1])

    def on_button(self, win, button, action, mods):
        self.last = glfw.get_cursor_pos(win)

    def on_move(self, win, x, y):
        dx, dy = x - self.last[0], y - self.last[1]
        self.last = (x, y)
        if self.model is None:
            return
        left = glfw.get_mouse_button(win, glfw.MOUSE_BUTTON_LEFT) == glfw.PRESS
        right = glfw.get_mouse_button(win, glfw.MOUSE_BUTTON_RIGHT) == glfw.PRESS
        if not (left or right):
            return
        shift = glfw.get_key(win, glfw.KEY_LEFT_SHIFT) == glfw.PRESS or glfw.get_key(win, glfw.KEY_RIGHT_SHIFT) == glfw.PRESS
        m = mujoco.mjtMouse
        if left:
            act = m.mjMOUSE_ROTATE_H if shift else m.mjMOUSE_ROTATE_V
        else:
            act = m.mjMOUSE_MOVE_H if shift else m.mjMOUSE_MOVE_V
        height = max(1, glfw.get_window_size(win)[1])
        mujoco.mjv_moveCamera(self.model, act.value, dx / height, dy / height, self.scene, self.cam)

    def on_scroll(self, win, xoff, yoff):
        if self.model is not None:
            mujoco.mjv_moveCamera(self.model, mujoco.mjtMouse.mjMOUSE_ZOOM.value, 0.0, 0.05 * yoff, self.scene, self.cam)

    def on_key(self, win, key, scancode, action, mods):
        if action != glfw.PRESS:
            return
        if key == glfw.KEY_ESCAPE:
            glfw.set_window_should_close(win, True)
        elif key == glfw.KEY_R:
            self.reset_camera()
        elif key == glfw.KEY_C:
            self.main = (self.main + 1) % len(self.views)


def main():
    snapdir = os.environ.get('ROBOT_SIM_VIEWER_SNAP')
    exit_at_end = os.environ.get('ROBOT_SIM_VIEWER_EXIT') == '1'
    if not glfw.init():
        raise RuntimeError('glfw.init failed')
    win = glfw.create_window(1000, 800, 'robot-sim live view', None, None)
    if not win:
        raise RuntimeError('no OpenGL window')
    glfw.make_context_current(win)
    glfw.swap_interval(1)
    view = View(win)
    threading.Thread(target=reader, daemon=True).start()
    shown_model = shown_state = None
    states = snaps = frames = 0
    while not glfw.window_should_close(win):
        with lock:
            model_msg, state_msg, eof = latest['model'], latest['state'], latest['eof']
        if model_msg is not None and model_msg is not shown_model:
            view.load(model_msg[1], model_msg[2])
            shown_model = model_msg
            print('viewer: scene loaded, nq=%d' % view.model.nq, file=sys.stderr, flush=True)
        if state_msg is not None and state_msg is not shown_state:
            view.set_state(state_msg)
            shown_state = state_msg
            states += 1
            if snapdir and states % 40 == 5 and snaps < 6:
                view.snapshot(os.path.join(snapdir, 'snap-%d.jpg' % snaps))
                snaps += 1
        w, h = glfw.get_framebuffer_size(win)
        if view.model is not None and w > 0 and h > 0:
            view.draw(mujoco.MjrRect(0, 0, w, h))
            frames += 1
        glfw.swap_buffers(win)
        glfw.poll_events()
        if eof and exit_at_end:
            break
    print('viewer: end, %d states shown, %d frames drawn, %d snapshots' % (states, frames, snaps), file=sys.stderr, flush=True)
    glfw.terminate()


if __name__ == '__main__':
    main()
