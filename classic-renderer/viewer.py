# viewer.py (Claude 2026-12-03, interactive 2026-12-14): live 3D window for the robot simulation. Fed pickled messages on stdin:
#   ('model', mjb_path, task_text)                       a new scene (every episode)
#   ('state', qpos, mocap_pos, mocap_quat, episode, step) the joint positions after a simulator step
#   ('ui', dict)                                          interactive.py only: mode, command, step, result, known commands ...
# Mouse: left drag = rotate, right drag = move, wheel = zoom (Shift = the other plane). Keys: C = next view, V = reset camera (R too, except in the interactive console: there R resets the layout), Esc = close.
# Picture in picture: one of three views is big (free 3D view, front camera, wrist camera), the other two are small squares
# bottom right (square like the images the policy gets). The mouse always moves the free view.
# Interactive mode (after the first 'ui' message, started by interactive.py): toolbar top right like 3ds Max
# (Select Q, Select and Move W, Select and Rotate E, Play/Pause Space, Stop S), command line (T or Enter, type, Enter),
# known commands 1..9,0, N next scene, L next layout, A auto reset before each command. Objects move only while the robot is paused or idle; the window sends
# its requests as JSON lines on stdout ({"t": "cmd"|"toggle"|"stop"|"scene"|"layout"|"same"|"auto"|"move"|"quit", ...}).
# The window stays open after the run ends; close it by hand.
# Test switches: ROBOT_SIM_VIEWER_EXIT=1 closes at end of input; ROBOT_SIM_VIEWER_SNAP=DIR saves snap-N.jpg every 40th state;
# ROBOT_SIM_VIEWER_HIDDEN=1 no window at all (off-screen EGL/OSMesa context per MUJOCO_GL, no desktop needed); ROBOT_SIM_VIEWER_SCRIPT=FILE runs scripted clicks/keys (see Script below); ROBOT_SIM_VIEWER_DEBUG=1 logs every pick.
import json, math, os, pickle, sys, threading, time
import numpy as np
import mujoco
import glfw

# protocol channel = the real stdout; everything else printed (also by C code) goes to stderr
_proto = os.fdopen(os.dup(1), 'w')
os.dup2(2, 1)
sys.stdout = sys.stderr

# (label, camera name in the model; None = the free camera)
VIEWS = (('free view', None), ('front camera', 'agentview'), ('wrist camera', 'robot0_eye_in_hand'),
         ('top camera', 'top'), ('left wrist', 'left_wrist'), ('gripper camera', 'gripperPOV'))   # gym-aloha, Meta-World (folder simulators)
AXES = np.eye(3)
AXIS_RGBA = ((0.95, 0.2, 0.2, 1.0), (0.2, 0.85, 0.2, 1.0), (0.25, 0.4, 1.0, 1.0))
HOT_RGBA = (1.0, 0.9, 0.1, 1.0)

HEADLESS_SIZE = (1000, 800)
_closing = [False]


def win_size(win):
    return HEADLESS_SIZE if win is None else glfw.get_window_size(win)


def fb_size(win):
    return HEADLESS_SIZE if win is None else glfw.get_framebuffer_size(win)


def close_window(win):
    _closing[0] = True
    if win is not None:
        glfw.set_window_should_close(win, True)


lock = threading.Lock()
latest = {'model': None, 'state': None, 'ui': None, 'contrast': None, 'eof': False}


def send(**msg):
    try:
        _proto.write(json.dumps(msg) + '\n')
        _proto.flush()
    except Exception:
        pass


def reader():
    try:
        while True:
            msg = pickle.load(sys.stdin.buffer)
            with lock:
                if msg[0] == 'model':
                    latest['model'], latest['state'] = msg, None
                elif msg[0] == 'ui':
                    latest['ui'] = msg[1]
                elif msg[0] == 'contrast':
                    latest['contrast'] = msg[1]
                else:
                    latest['state'] = msg
    except Exception:
        pass
    with lock:
        latest['eof'] = True


# ---- toolbar icons: 32x32 masks drawn as rectangles (mjr_drawPixels crashes on the Pi's mujoco 2.3.2 build)
def _poly(pts):
    m = np.zeros((32, 32), bool)
    ys, xs = np.mgrid[0:32, 0:32] + 0.5
    inside = np.zeros((32, 32), bool)
    n = len(pts)
    for i in range(n):
        (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % n]
        cross = ((y0 > ys) != (y1 > ys)) & (xs < (x1 - x0) * (ys - y0) / ((y1 - y0) or 1e-9) + x0)
        inside ^= cross
    return m | inside


def _line(x0, y0, x1, y1, w):
    ys, xs = np.mgrid[0:32, 0:32] + 0.5
    d = np.array([x1 - x0, y1 - y0], float)
    t = np.clip(((xs - x0) * d[0] + (ys - y0) * d[1]) / max(1e-9, d @ d), 0, 1)
    return (xs - x0 - t * d[0]) ** 2 + (ys - y0 - t * d[1]) ** 2 <= (w / 2) ** 2


def _icons():
    ic = {}
    ic['select'] = _poly([(9, 4), (9, 26), (14, 21), (18, 29), (21.5, 27.5), (17.5, 19.5), (24, 19.5)])
    mv = _line(16, 6, 16, 26, 3) | _line(6, 16, 26, 16, 3)
    for tri in ([(16, 2), (11, 8), (21, 8)], [(16, 30), (11, 24), (21, 24)], [(2, 16), (8, 11), (8, 21)], [(30, 16), (24, 11), (24, 21)]):
        mv |= _poly(tri)
    ic['move'] = mv
    ys, xs = np.mgrid[0:32, 0:32] + 0.5
    r = np.hypot(xs - 16, ys - 16)
    ang = np.degrees(np.arctan2(-(ys - 16), xs - 16)) % 360
    rot = (abs(r - 10) <= 1.6) & ((ang >= 60) | (ang <= 0) | (ang >= 330)) & ~((ang > 0) & (ang < 60))
    a = math.radians(60)
    ex, ey = 16 + 10 * math.cos(a), 16 - 10 * math.sin(a)
    rot |= _poly([(ex - 5.5, ey - 1.5), (ex + 4, ey - 5), (ex + 2, ey + 5)])
    ic['rotate'] = rot
    eye = (abs(np.hypot(xs - 16, ys - 26) - 17) <= 1.4) & (ys < 17.5) | (abs(np.hypot(xs - 16, ys - 6) - 17) <= 1.4) & (ys > 14.5)
    ic['contrast'] = eye & (abs(xs - 16) < 14) | (np.hypot(xs - 16, ys - 16) <= 4)
    ic['play'] = _poly([(10, 6), (10, 26), (26, 16)])
    ic['pause'] = _poly([(9, 7), (14, 7), (14, 25), (9, 25)]) | _poly([(18, 7), (23, 7), (23, 25), (18, 25)])
    ic['stop'] = _poly([(8, 8), (24, 8), (24, 24), (8, 24)])
    runs = {}
    for k, mask in ic.items():
        out = []
        for row in range(32):
            col = 0
            while col < 32:
                if mask[row, col]:
                    c0 = col
                    while col < 32 and mask[row, col]:
                        col += 1
                    out.append((c0, row, col - c0))
                else:
                    col += 1
        runs[k] = out
    return runs


ICONS = _icons()
TOOL_KEYS = {'select': 'Q', 'move': 'W', 'rotate': 'E'}


def _quat_mul(a, b):
    out = np.zeros(4)
    mujoco.mju_mulQuat(out, np.asarray(a, float), np.asarray(b, float))
    return out


def _axis_quat(axis, angle):
    out = np.zeros(4)
    mujoco.mju_axisAngle2Quat(out, np.asarray(axis, float), float(angle))
    return out


class View:
    def __init__(self, win):
        self.win = win
        self.model = self.data = self.scene = self.context = None
        self.cam = mujoco.MjvCamera()
        mujoco.mjv_defaultCamera(self.cam)
        self.opt = mujoco.MjvOption()
        self.opt.sitegroup[:] = 0
        self.pert = mujoco.MjvPerturb()
        self.home = None
        self.task = ''
        self.label = ''
        self.main = 0
        self.views = [(VIEWS[0][0], self.cam)]
        self.fixed_scene = None
        # interactive state
        self.contrast = None           # ContrastFlow: True / False, None = this model does not have it
        self.ui = None                 # last 'ui' dict from interactive.py; None = plain live view
        self.tool = 'move'
        self.sel = -1                  # selected body (root body with a free joint)
        self.typing = False
        self.typed = ''
        self.skip_char = None
        self.cursor = (0.0, 0.0)       # window coordinates, y down
        self.last = (0.0, 0.0)
        self.press = None
        self.buttons = set()
        self.drag = None               # ('camera',) or ('gizmo', handle, start data)
        self.hot = None
        self.rect = None               # main view rect in framebuffer pixels
        self.glcam = None              # main free view camera of the last render (for picking)
        self.toolbar = []              # (rect, name)
        self.note, self.note_until = '', 0.0
        self.input_time = 0.0
        if win is not None:
            glfw.set_cursor_pos_callback(win, self.on_move)
            glfw.set_mouse_button_callback(win, self.on_button)
            glfw.set_scroll_callback(win, self.on_scroll)
            glfw.set_key_callback(win, self.on_key)
            glfw.set_char_callback(win, self.on_char)

    # ---------------------------------------------------------------- scene
    def load(self, path, task):
        model = mujoco.MjModel.from_binary_path(path)
        try:
            os.remove(path)
        except OSError:
            pass
        if self.context is not None:
            self.context.free()
        fw, fh = fb_size(self.win)
        model.vis.global_.offwidth = max(model.vis.global_.offwidth, fw)     # snapshots at the window size
        model.vis.global_.offheight = max(model.vis.global_.offheight, fh)
        model.vis.global_.glow *= 3                                          # selected object 3x brighter (user 2026-12-18)
        self.model, self.data = model, mujoco.MjData(model)
        libero = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_CAMERA.value, 'agentview') >= 0
        self.opt.geomgroup[0] = 0 if libero else 1      # LIBERO: collision shapes, hidden as in the camera images; other simulators: the robot itself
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
        self.sel, self.drag = -1, None
        mujoco.mj_forward(model, self.data)
        if self.home is None:
            self.home = self.camera_from_scene()
            self.reset_camera()
        names = [self.body_name(b) for b in range(model.nbody) if self.movable(b)]
        print('viewer: movable objects: %s' % ' '.join(names), file=sys.stderr, flush=True)

    def camera_from_scene(self):
        # start close to the camera the policy sees ('agentview'), a little farther out
        i = max(mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_CAMERA.value, n) for n in ('agentview', 'angle', 'corner3'))   # LIBERO, gym-aloha, Meta-World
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
        if self.drag and self.drag[0] == 'gizmo':
            return                     # the object under the mouse wins until the drag ends
        self.data.qpos[:] = qpos
        if self.model.nmocap:
            self.data.mocap_pos[:] = mpos
            self.data.mocap_quat[:] = mquat
        mujoco.mj_forward(self.model, self.data)
        self.label = 'episode %d   step %d' % (episode, step)

    def body_name(self, b):
        return mujoco.mj_id2name(self.model, mujoco.mjtObj.mjOBJ_BODY.value, b) or 'body%d' % b

    def movable(self, b):
        m = self.model
        if b <= 0 or m.body_jntnum[b] < 1:
            return False
        return m.jnt_type[m.body_jntadr[b]] == mujoco.mjtJoint.mjJNT_FREE.value

    def editable(self):
        return self.ui is not None and self.ui.get('mode') in ('idle', 'paused')

    def set_pose(self, b, pos, quat):
        adr = self.model.jnt_qposadr[self.model.body_jntadr[b]]
        self.data.qpos[adr:adr + 3] = pos
        self.data.qpos[adr + 3:adr + 7] = quat / np.linalg.norm(quat)
        mujoco.mj_forward(self.model, self.data)

    def pose(self, b):
        adr = self.model.jnt_qposadr[self.model.body_jntadr[b]]
        return self.data.qpos[adr:adr + 3].copy(), self.data.qpos[adr + 3:adr + 7].copy()

    # ---------------------------------------------------------------- drawing
    def gizmo_size(self):
        return 0.11 * max(0.2, float(self.cam.distance))

    def add_geom(self, scene, gtype, size, pos, rgba, mat=None):
        if scene.ngeom >= scene.maxgeom:
            return None
        g = scene.geoms[scene.ngeom]
        mujoco.mjv_initGeom(g, gtype, np.asarray(size, float), np.asarray(pos, float),
                            (np.eye(3) if mat is None else mat).reshape(-1).astype(float), np.asarray(rgba, np.float32))
        g.emission = 0.6
        scene.ngeom += 1
        return g

    def add_connector(self, scene, gtype, width, a, b, rgba):
        g = self.add_geom(scene, gtype, (width, width, width), a, rgba)
        if g is None:
            return
        if hasattr(mujoco, 'mjv_connector'):
            mujoco.mjv_connector(g, gtype, width, np.asarray(a, float), np.asarray(b, float))
        else:
            mujoco.mjv_makeConnector(g, gtype, width, a[0], a[1], a[2], b[0], b[1], b[2])
        g.emission = 0.6

    def ring_points(self, center, axis_i, n=48):
        L = self.gizmo_size()
        u, v = AXES[(axis_i + 1) % 3], AXES[(axis_i + 2) % 3]
        return [center + L * (math.cos(2 * math.pi * k / n) * u + math.sin(2 * math.pi * k / n) * v) for k in range(n + 1)]

    def draw_gizmo(self, scene):
        if self.sel < 0 or self.tool == 'select':
            return
        p = self.data.xpos[self.sel].copy()
        L = self.gizmo_size()
        active = self.drag[1] if self.drag and self.drag[0] == 'gizmo' else self.hot
        if self.tool == 'move':
            for i in range(3):
                col = HOT_RGBA if active == 'xyz'[i] else AXIS_RGBA[i]
                self.add_connector(scene, mujoco.mjtGeom.mjGEOM_ARROW.value, 0.06 * L, p, p + L * AXES[i], col)
            col = HOT_RGBA if active == 'xy' else (0.95, 0.85, 0.2, 0.55)
            self.add_geom(scene, mujoco.mjtGeom.mjGEOM_BOX.value, (0.13 * L, 0.13 * L, 0.004 * L), p + 0.3 * L * (AXES[0] + AXES[1]), col)
        else:
            for i in range(3):
                col = HOT_RGBA if active == 'r' + 'xyz'[i] else AXIS_RGBA[i]
                pts = self.ring_points(p, i, 40)
                for a, b in zip(pts[:-1], pts[1:]):
                    self.add_connector(scene, mujoco.mjtGeom.mjGEOM_CAPSULE.value, 0.025 * L, a, b, col)

    def render_view(self, camera, rect):
        scene = self.scene if camera is self.cam else self.fixed_scene
        self.pert.select = self.sel if (self.ui is not None and self.sel > 0) else 0
        mujoco.mjv_updateScene(self.model, self.data, self.opt, self.pert, camera, mujoco.mjtCatBit.mjCAT_ALL.value, scene)
        if camera is self.cam and self.ui is not None:
            self.draw_gizmo(scene)
        mujoco.mjr_render(rect, scene, self.context)

    def text(self, rect, text, where=None, right=''):
        where = mujoco.mjtGridPos.mjGRID_TOPLEFT.value if where is None else where
        mujoco.mjr_overlay(mujoco.mjtFont.mjFONT_NORMAL.value, where, rect, text, right, self.context)

    def icon(self, name, x, y, rgb):
        for c0, row, n in ICONS[name]:
            mujoco.mjr_rectangle(mujoco.MjrRect(x + c0, y + 31 - row, n, 1), rgb[0], rgb[1], rgb[2], 1.0)

    def draw_toolbar(self, rect):
        self.toolbar = []
        mode = (self.ui or {}).get('mode', 'idle')
        items = ['select', 'move', 'rotate', None, 'pause' if mode == 'running' else 'play', 'stop'] if self.ui is not None else []
        if self.contrast is not None:
            items += [None, 'contrast']
        size, gap = 44, 4
        x = rect.left + rect.width - (len(items) * (size + gap)) - 10
        y = rect.bottom + rect.height - size - 10
        for it in items:
            if it is None:
                x += 12
                continue
            on = (it == self.tool) or (it == 'pause' and mode == 'paused') or (it == 'contrast' and self.contrast)
            bg = (0.25, 0.47, 0.82) if on else (0.22, 0.22, 0.24)
            mujoco.mjr_rectangle(mujoco.MjrRect(x - 1, y - 1, size + 2, size + 2), 0.55, 0.55, 0.58, 1.0)
            mujoco.mjr_rectangle(mujoco.MjrRect(x, y, size, size), bg[0], bg[1], bg[2], 1.0)
            col = (1.0, 0.35, 0.3) if it == 'stop' else ((0.4, 1.0, 0.45) if it == 'play' else (0.95, 0.95, 0.95))
            self.icon(it, x + 6, y + 6, col)
            self.toolbar.append((mujoco.MjrRect(x, y, size, size), it))
            x += size + gap

    def ui_text(self, rect):
        u = self.ui
        mode = u.get('mode', 'idle')
        lines = ['scene: ' + u.get('scene', self.task) + '   auto reset: ' + ('ON' if u.get('auto_reset') else 'off') + ' (A)']
        cmd = u.get('command', '')
        lines.append('robot task: ' + (cmd or '(none: press T and type one, or pick 1-9)'))
        if u.get('tip'):
            lines.append('! other words than TurboVLA knows; closest: ' + u['tip'])
        state = mode.upper()
        if mode != 'idle' or u.get('step'):
            state += '   step %d / %d' % (u.get('step', 0), u.get('max_steps', 0))
        if u.get('ms'):
            state += '   model call %.0f ms' % u['ms']
        if u.get('result'):
            state += '   -> ' + u['result']
        lines.append(state)
        sel = ('selected: ' + self.body_name(self.sel)) if self.sel > 0 else 'click an object to select it'
        lines.append(sel + ('' if self.editable() else '   (pause with Space to move objects)'))
        if self.note and time.time() < self.note_until:
            lines.append('! ' + self.note)
        label = self.views[self.main % len(self.views)][0]
        lines.append(label + ' (C: next view)')
        if self.contrast is not None:
            lines.append('ContrastFlow: ' + ('ON' if self.contrast else 'off') + ' (F)')
        self.text(rect, '\n'.join(lines))
        known = u.get('known', [])
        bottom = []
        if mode == 'idle' or self.typing:
            bottom = ['%d  %s' % ((k + 1) % 10, t) for k, t in enumerate(known[:10])] + ['']
        if self.typing:
            bottom.append('> ' + self.typed + '_      (Enter = run, Esc = cancel)')
        else:
            bottom.append('T type  1-9,0 known  Space pause  S stop  R reset  N scene  L layout')
            bottom.append('Q select  W move  E rotate  C view  V camera  Esc quit')
        self.text(rect, '\n'.join(bottom), mujoco.mjtGridPos.mjGRID_BOTTOMLEFT.value)
        names = {'select': 'Select (Q)', 'move': 'Select and Move (W)', 'rotate': 'Select and Rotate (E)'}
        below = mujoco.MjrRect(rect.left, rect.bottom, rect.width - 10, max(1, rect.height - 62))
        self.text(below, '', mujoco.mjtGridPos.mjGRID_TOPRIGHT.value, names[self.tool])

    def draw(self, rect, interactive_geometry=True):
        main = self.main % len(self.views)
        label, camera = self.views[main]
        self.render_view(camera, rect)
        if interactive_geometry:
            self.rect = rect
            # the scene holds two eye cameras (stereo, +-ipd/2); mono rendering uses their average
            self.glcam = mujoco.mjv_averageCamera(self.scene.camera[0], self.scene.camera[1]) if camera is self.cam else None
        if self.ui is not None:
            self.ui_text(rect)
            if interactive_geometry:
                self.draw_toolbar(rect)
        else:
            self.text(rect, self.task + '\n' + self.label + '\n' + label + ' (C: next view)' + ('' if self.contrast is None else '\nContrastFlow: %s (F)' % ('ON' if self.contrast else 'off')))
            if interactive_geometry:
                self.draw_toolbar(rect)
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
        if not interactive_geometry:
            self.draw_toolbar(rect)

    def snapshot(self, path):
        import imageio
        keep = (self.rect, self.glcam, self.toolbar)
        mujoco.mjr_setBuffer(mujoco.mjtFramebuffer.mjFB_OFFSCREEN.value, self.context)
        w, h = self.context.offWidth, self.context.offHeight
        rect = mujoco.MjrRect(0, 0, w, h)
        self.draw(rect, interactive_geometry=False)
        rgb = np.zeros((h, w, 3), dtype=np.uint8)
        mujoco.mjr_readPixels(rgb, None, rect, self.context)
        if self.win is not None:
            mujoco.mjr_setBuffer(mujoco.mjtFramebuffer.mjFB_WINDOW.value, self.context)
        self.rect, self.glcam, self.toolbar = keep
        imageio.imwrite(path, rgb[::-1])

    # ---------------------------------------------------------------- picking (framebuffer pixels, y up)
    def fb_point(self, x, y):
        ww, wh = win_size(self.win)
        fw, fh = fb_size(self.win)
        sx, sy = fw / max(1, ww), fh / max(1, wh)
        return x * sx, fh - y * sy

    def win_point(self, px, py):
        ww, wh = win_size(self.win)
        fw, fh = fb_size(self.win)
        sx, sy = fw / max(1, ww), fh / max(1, wh)
        return px / sx, (fh - py) / sy

    def _frame(self):
        g = self.glcam
        fwd = np.array(g.forward, float)
        up = np.array(g.up, float)
        right = np.cross(fwd, up)
        hh = (g.frustum_top - g.frustum_bottom) / 2.0
        hw = hh * self.rect.width / max(1, self.rect.height)
        cy = (g.frustum_top + g.frustum_bottom) / 2.0
        return np.array(g.pos, float), fwd, up, right, hw, hh, float(g.frustum_center), cy, float(g.frustum_near)

    def project(self, pt):
        pos, fwd, up, right, hw, hh, cx, cy, near = self._frame()
        v = np.asarray(pt, float) - pos
        z = v @ fwd
        if z <= 1e-6:
            return None
        x, y = (v @ right) * near / z, (v @ up) * near / z
        r = self.rect
        return (r.left + (x - cx + hw) / (2 * hw) * r.width, r.bottom + (y - cy + hh) / (2 * hh) * r.height)

    def ray(self, px, py):
        pos, fwd, up, right, hw, hh, cx, cy, near = self._frame()
        r = self.rect
        x = (px - r.left) / r.width * 2 * hw - hw + cx
        y = (py - r.bottom) / r.height * 2 * hh - hh + cy
        d = fwd * near + right * x + up * y
        return pos, d / np.linalg.norm(d)

    def in_main(self, px, py):
        r = self.rect
        return r is not None and r.left <= px < r.left + r.width and r.bottom <= py < r.bottom + r.height

    def pick(self, px, py):
        r = self.rect
        relx, rely = (px - r.left) / r.width, (py - r.bottom) / r.height
        selpnt = np.zeros(3)
        geom = np.zeros(1, np.int32)
        skin = np.zeros(1, np.int32)
        aspect = r.width / max(1, r.height)
        try:
            mujoco.mjv_select(self.model, self.data, self.opt, aspect, relx, rely, self.scene, selpnt, geom, skin)
        except TypeError:
            flex = np.zeros(1, np.int32)
            mujoco.mjv_select(self.model, self.data, self.opt, aspect, relx, rely, self.scene, selpnt, geom, flex, skin)
        if os.environ.get('ROBOT_SIM_VIEWER_DEBUG') == '1':
            print('viewer: pick rel %.3f %.3f -> geom %d body %d' % (relx, rely, geom[0], self.model.geom_bodyid[geom[0]] if geom[0] >= 0 else -1), file=sys.stderr, flush=True)
        if geom[0] < 0:
            return -1
        b = self.model.body_rootid[self.model.geom_bodyid[geom[0]]]
        return b if self.movable(b) else -1

    def handle_at(self, px, py):
        if self.sel < 0 or self.tool == 'select' or self.glcam is None:
            return None
        p = self.data.xpos[self.sel].copy()
        L = self.gizmo_size()
        best, bd = None, 12.0
        if self.tool == 'move':
            c = self.project(p + 0.3 * L * (AXES[0] + AXES[1]))
            if c is not None and math.hypot(px - c[0], py - c[1]) < 14:
                return 'xy'
            a0 = self.project(p)
            for i in range(3):
                a1 = self.project(p + L * AXES[i])
                if a0 is None or a1 is None or math.hypot(a1[0] - a0[0], a1[1] - a0[1]) < 25:
                    continue
                segs = [(p + L * AXES[i] * t) for t in np.linspace(0.3, 1.0, 10)]
                for s in segs:
                    q = self.project(s)
                    if q is not None and math.hypot(px - q[0], py - q[1]) < bd:
                        best, bd = 'xyz'[i], math.hypot(px - q[0], py - q[1])
        else:
            for i in range(3):
                for s in self.ring_points(p, i, 48):
                    q = self.project(s)
                    if q is not None and math.hypot(px - q[0], py - q[1]) < bd:
                        best, bd = 'r' + 'xyz'[i], math.hypot(px - q[0], py - q[1])
        return best

    def note_msg(self, text):
        self.note, self.note_until = text, time.time() + 4.0

    # ---------------------------------------------------------------- dragging objects
    def start_drag(self, handle, px, py):
        if not self.editable():
            self.note_msg('the robot is running: press Space to pause, then move objects')
            return False
        pos, quat = self.pose(self.sel)
        start = {'pos': pos, 'quat': quat, 'mouse': (px, py), 'center': self.project(self.data.xpos[self.sel])}
        if handle == 'xy':
            o, d = self.ray(px, py)
            if abs(d[2]) < 1e-3:
                return False
            t = (pos[2] - o[2]) / d[2]
            start['offset'] = (o + t * d) - pos
        self.drag = ('gizmo', handle, start)
        return True

    def update_drag(self, px, py):
        _, h, s = self.drag
        pos, quat = s['pos'].copy(), s['quat'].copy()
        L = self.gizmo_size()
        if h in ('x', 'y', 'z'):
            i = 'xyz'.index(h)
            a, b = self.project(pos), self.project(pos + L * AXES[i])
            if a is None or b is None:
                return
            sd = np.array([b[0] - a[0], b[1] - a[1]])
            n2 = sd @ sd
            if n2 < 25:
                return
            t = (np.array([px - s['mouse'][0], py - s['mouse'][1]]) @ sd) / n2 * L
            pos = pos + t * AXES[i]
        elif h == 'xy':
            o, d = self.ray(px, py)
            if abs(d[2]) < 1e-3:
                return
            t = (s['pos'][2] - o[2]) / d[2]
            if t <= 0:
                return
            pos = (o + t * d) - s['offset']
            pos[2] = s['pos'][2]
        else:
            i = 'xyz'.index(h[1])
            c = s['center']
            if c is None:
                return
            a0 = math.atan2(s['mouse'][1] - c[1], s['mouse'][0] - c[0])
            a1 = math.atan2(py - c[1], px - c[0])
            da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
            fwd = np.array(self.glcam.forward, float)
            sign = 1.0 if (AXES[i] @ -fwd) >= 0 else -1.0
            if abs(AXES[i] @ fwd) < 0.15:      # ring seen edge on: horizontal mouse motion turns it
                da = (px - s['mouse'][0]) * 0.01
                sign = 1.0
            quat = _quat_mul(_axis_quat(AXES[i], sign * da), s['quat'])
        self.set_pose(self.sel, pos, quat)

    def end_drag(self):
        pos, quat = self.pose(self.sel)
        start = self.drag[2]
        self.drag = None
        if np.allclose(pos, start['pos'], atol=1e-5) and np.allclose(quat, start['quat'], atol=1e-6):
            return
        send(t='move', body=self.body_name(self.sel), id=int(self.sel), pos=[float(v) for v in pos], quat=[float(v) for v in quat])
        print('viewer: moved %s to %s quat %s' % (self.body_name(self.sel), np.round(pos, 3).tolist(), np.round(quat, 3).tolist()),
              file=sys.stderr, flush=True)

    # ---------------------------------------------------------------- input
    def toolbar_hit(self, px, py):
        for r, name in self.toolbar:
            if r.left <= px < r.left + r.width and r.bottom <= py < r.bottom + r.height:
                return name
        return None

    def do_tool(self, name):
        if name in TOOL_KEYS:
            self.tool = name
        elif name in ('play', 'pause'):
            send(t='toggle')
        elif name == 'stop':
            send(t='stop')
        elif name == 'contrast':
            send(t='contrast')

    def on_button(self, win, button, action, mods):
        self.input_time = time.time()
        self.last = self.cursor
        if action == glfw.PRESS:
            self.buttons.add(button)
        else:
            self.buttons.discard(button)
        if self.model is None or button != glfw.MOUSE_BUTTON_LEFT:
            return
        px, py = self.fb_point(*self.cursor)
        if self.ui is None:            # plain live view: only the ContrastFlow button
            if action == glfw.PRESS and self.toolbar_hit(px, py) == 'contrast':
                send(t='contrast')
            return
        if action == glfw.PRESS:
            self.press = (px, py)
            name = self.toolbar_hit(px, py)
            if name:
                self.do_tool(name)
                self.drag = ('none',)
                return
            if not self.in_main(px, py) or self.glcam is None:
                self.drag = ('camera',)
                return
            h = self.handle_at(px, py)
            if h and self.start_drag(h, px, py):
                return
            b = self.pick(px, py)
            if b > 0:
                self.sel = b
                if self.tool == 'move' and self.start_drag('xy', px, py):
                    return
                if self.tool == 'rotate' and self.start_drag('rz', px, py):
                    return
                self.drag = ('none',)
                return
            self.drag = ('camera',)
        else:
            d = self.drag
            if d and d[0] == 'gizmo':
                self.end_drag()
            elif d and d[0] == 'camera' and self.press and math.hypot(px - self.press[0], py - self.press[1]) < 3:
                self.sel = -1          # a click on empty space clears the selection
            self.drag = None

    def on_move(self, win, x, y):
        self.input_time = time.time()
        dx, dy = x - self.last[0], y - self.last[1]
        self.last = (x, y)
        self.cursor = (x, y)
        if self.model is None:
            return
        left = glfw.MOUSE_BUTTON_LEFT in self.buttons
        right = glfw.MOUSE_BUTTON_RIGHT in self.buttons
        if self.ui is not None:
            px, py = self.fb_point(x, y)
            if self.drag and self.drag[0] == 'gizmo':
                self.update_drag(px, py)
                return
            if self.drag and self.drag[0] == 'none':
                return
            if not (left or right):
                self.hot = self.handle_at(px, py) if self.in_main(px, py) else None
        if not (left or right):
            return
        shift = win is not None and (glfw.get_key(win, glfw.KEY_LEFT_SHIFT) == glfw.PRESS or glfw.get_key(win, glfw.KEY_RIGHT_SHIFT) == glfw.PRESS)
        m = mujoco.mjtMouse
        if left:
            act = m.mjMOUSE_ROTATE_H if shift else m.mjMOUSE_ROTATE_V
        else:
            act = m.mjMOUSE_MOVE_H if shift else m.mjMOUSE_MOVE_V
        height = max(1, win_size(win)[1])
        mujoco.mjv_moveCamera(self.model, act.value, dx / height, dy / height, self.scene, self.cam)

    def on_scroll(self, win, xoff, yoff):
        self.input_time = time.time()
        if self.model is not None:
            mujoco.mjv_moveCamera(self.model, mujoco.mjtMouse.mjMOUSE_ZOOM.value, 0.0, 0.05 * yoff, self.scene, self.cam)

    def on_char(self, win, code):
        self.input_time = time.time()
        if not self.typing:
            return
        ch = chr(code)
        if self.skip_char is not None:
            skip, self.skip_char = self.skip_char, None
            if ch.lower() == skip:
                return
        if len(self.typed) < 200:
            self.typed += ch

    def on_key(self, win, key, scancode, action, mods):
        self.input_time = time.time()
        if self.typing:
            if action not in (glfw.PRESS, glfw.REPEAT):
                return
            if key in (glfw.KEY_ENTER, glfw.KEY_KP_ENTER):
                text = self.typed.strip()
                self.typing, self.typed = False, ''
                if text:
                    send(t='cmd', text=text)
            elif key == glfw.KEY_ESCAPE:
                self.typing, self.typed = False, ''
            elif key == glfw.KEY_BACKSPACE:
                self.typed = self.typed[:-1]
            return
        if action != glfw.PRESS:
            return
        if key == glfw.KEY_ESCAPE:
            close_window(win)
        elif key == glfw.KEY_V or (key == glfw.KEY_R and self.ui is None):
            self.reset_camera()
        elif key == glfw.KEY_R:
            send(t='same')  # interactive: the current layout again
        elif key == glfw.KEY_C:
            self.main = (self.main + 1) % len(self.views)
        elif key == glfw.KEY_F and self.contrast is not None:
            send(t='contrast')
        if self.ui is None:
            return
        if key in (glfw.KEY_T, glfw.KEY_ENTER, glfw.KEY_KP_ENTER):
            self.typing, self.typed = True, ''
            self.skip_char = 't' if key == glfw.KEY_T else None
        elif key == glfw.KEY_Q:
            self.tool = 'select'
        elif key == glfw.KEY_W:
            self.tool = 'move'
        elif key == glfw.KEY_E:
            self.tool = 'rotate'
        elif key == glfw.KEY_SPACE:
            send(t='toggle')
        elif key == glfw.KEY_S:
            send(t='stop')
        elif key == glfw.KEY_N:
            send(t='scene')
        elif key == glfw.KEY_L:
            send(t='layout')
        elif key == glfw.KEY_A:
            send(t='auto')
        elif glfw.KEY_0 <= key <= glfw.KEY_9:
            k = (key - glfw.KEY_0 - 1) % 10
            known = self.ui.get('known', [])
            if k < len(known):
                send(t='cmd', text=known[k])


# ---------------------------------------------------------------- Script (tests): one command per line, '#' comments
#   wait_ui MODE [SECS]   wait until the robot is idle/running/paused     wait_step N [SECS]   wait until step >= N
#   sleep SECS            key NAME (T ENTER SPACE S Q W E N L A R C ESCAPE 0-9)     type TEXT
#   click_body PREFIX     click the first movable body whose name starts with PREFIX
#   drag_handle H DX DY   drag gizmo handle H (x y z xy rx ry rz) by DX,DY framebuffer pixels (y up)
#   drag_body DX DY       drag the selected object itself      click_tool NAME   press a toolbar button
#   snap NAME             save NAME.png (needs ROBOT_SIM_VIEWER_SNAP)   pos   print the selected object's pose   quit
def script_runner(view, lines, snapdir):
    def ui():
        return view.ui or {}

    def wait(cond, secs):
        t0 = time.time()
        while not cond():
            if time.time() - t0 > secs:
                print('viewer script: TIMEOUT waiting', file=sys.stderr, flush=True)
                return
            yield

    def press_at(px, py):
        view.cursor = view.win_point(px, py)
        view.on_move(view.win, *view.cursor)
        view.on_button(view.win, glfw.MOUSE_BUTTON_LEFT, glfw.PRESS, 0)

    def drag_to(px0, py0, dx, dy):
        for k in range(1, 11):
            view.cursor = view.win_point(px0 + dx * k / 10, py0 + dy * k / 10)
            view.on_move(view.win, *view.cursor)
            yield
        view.on_button(view.win, glfw.MOUSE_BUTTON_LEFT, glfw.RELEASE, 0)

    keys = {'T': glfw.KEY_T, 'ENTER': glfw.KEY_ENTER, 'SPACE': glfw.KEY_SPACE, 'S': glfw.KEY_S, 'Q': glfw.KEY_Q, 'W': glfw.KEY_W,
            'E': glfw.KEY_E, 'N': glfw.KEY_N, 'L': glfw.KEY_L, 'A': glfw.KEY_A, 'R': glfw.KEY_R, 'V': glfw.KEY_V, 'C': glfw.KEY_C, 'F': glfw.KEY_F, 'ESCAPE': glfw.KEY_ESCAPE}
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        print('viewer script: %s' % line, file=sys.stderr, flush=True)
        op, _, rest = line.partition(' ')
        args = rest.split()
        while view.model is None or view.rect is None or (view.ui is None and view.contrast is None):
            yield
        if op == 'wait_ui':
            yield from wait(lambda: ui().get('mode') == args[0], float(args[1]) if len(args) > 1 else 600)
        elif op == 'wait_step':
            yield from wait(lambda: ui().get('step', 0) >= int(args[0]) or ui().get('mode') == 'idle', float(args[1]) if len(args) > 1 else 600)
        elif op == 'sleep':
            yield from wait(lambda t0=time.time(): time.time() - t0 >= float(args[0]), 1e9)
        elif op == 'key':
            k = keys.get(args[0]) or (glfw.KEY_0 + int(args[0]) if args[0].isdigit() else None)
            view.on_key(view.win, k, 0, glfw.PRESS, 0)
            view.on_key(view.win, k, 0, glfw.RELEASE, 0)
            if k == glfw.KEY_T:
                view.on_char(view.win, ord('t'))
        elif op == 'type':
            for ch in rest:
                view.on_char(view.win, ord(ch))
        elif op == 'click_body':
            names = [b for b in range(view.model.nbody) if view.movable(b) and view.body_name(b).startswith(args[0])]
            if not names:
                print('viewer script: no movable body %s' % args[0], file=sys.stderr, flush=True)
                continue
            m, b0 = view.model, names[0]
            vis = [g for g in range(m.ngeom) if m.body_rootid[m.geom_bodyid[g]] == b0 and view.opt.geomgroup[m.geom_group[g]]]
            q = view.project(np.mean([view.data.geom_xpos[g] for g in vis], axis=0) if vis else view.data.xpos[b0])   # middle of the visible shapes
            press_at(*q)
            view.on_button(view.win, glfw.MOUSE_BUTTON_LEFT, glfw.RELEASE, 0)
            print('viewer script: selected %s' % (view.body_name(view.sel) if view.sel > 0 else 'nothing'), file=sys.stderr, flush=True)
        elif op == 'click_tool':
            for r, name in view.toolbar:
                if name == args[0]:
                    press_at(r.left + r.width / 2, r.bottom + r.height / 2)
                    view.on_button(view.win, glfw.MOUSE_BUTTON_LEFT, glfw.RELEASE, 0)
        elif op in ('drag_handle', 'drag_body'):
            if view.sel < 0:
                print('viewer script: nothing selected', file=sys.stderr, flush=True)
                continue
            p, L = view.data.xpos[view.sel].copy(), view.gizmo_size()
            if op == 'drag_body':
                q, (dx, dy) = view.project(p), map(float, args)
            else:
                h, dx, dy = args[0], float(args[1]), float(args[2])
                if h == 'xy':
                    q = view.project(p + 0.3 * L * (AXES[0] + AXES[1]))
                elif h in 'xyz':
                    q = view.project(p + 0.7 * L * AXES['xyz'.index(h)])
                else:
                    pts = view.ring_points(p, 'xyz'.index(h[1]), 48)
                    cands = [view.project(s) for s in pts]
                    c = view.project(p)
                    q = max((s for s in cands if s), key=lambda s: math.hypot(s[0] - c[0], s[1] - c[1]))
            press_at(*q)
            print('viewer script: grabbed %s' % (view.drag[1] if view.drag and view.drag[0] == 'gizmo' else view.drag), file=sys.stderr, flush=True)
            yield from drag_to(q[0], q[1], dx, dy)
        elif op == 'snap':
            if snapdir:
                view.snapshot(os.path.join(snapdir, args[0] + '.png'))
        elif op == 'pos':
            if view.sel > 0:
                pos, quat = view.pose(view.sel)
                print('viewer script: pose %s %s %s' % (view.body_name(view.sel), np.round(pos, 4).tolist(), np.round(quat, 4).tolist()), file=sys.stderr, flush=True)
        elif op == 'quit':
            send(t='quit')
            close_window(view.win)
        yield
    print('viewer script: end', file=sys.stderr, flush=True)


def main():
    snapdir = os.environ.get('ROBOT_SIM_VIEWER_SNAP')
    exit_at_end = os.environ.get('ROBOT_SIM_VIEWER_EXIT') == '1'
    script = os.environ.get('ROBOT_SIM_VIEWER_SCRIPT')
    hidden = os.environ.get('ROBOT_SIM_VIEWER_HIDDEN') == '1'
    if hidden:
        # tests: no window and no desktop session; an off-screen context (MUJOCO_GL, e.g. egl) and the off-screen buffer
        gl = mujoco.GLContext(*HEADLESS_SIZE)
        gl.make_current()
        win = None
    else:
        if not glfw.init():
            raise RuntimeError('glfw.init failed')
        win = glfw.create_window(1000, 800, 'robot-sim live view', None, None)
        if not win:
            raise RuntimeError('no OpenGL window')
        glfw.make_context_current(win)
        glfw.swap_interval(1)
    view = View(win)
    threading.Thread(target=reader, daemon=True).start()
    runner = None
    if script:
        with open(script) as f:
            runner = script_runner(view, f.readlines(), snapdir)
    shown_model = shown_state = shown_ui = None
    states = snaps = frames = 0
    last_draw = 0.0
    # draw only when something changed (new state, ui, input) and at most 30 times a second, else twice a second:
    # the window shares the GPU with the simulator's camera images (on the Pi 5 a busy window made each step several times slower)
    while not _closing[0] and not (win is not None and glfw.window_should_close(win)):
        with lock:
            model_msg, state_msg, ui, eof = latest['model'], latest['state'], latest['ui'], latest['eof']
        if model_msg is not None and model_msg is not shown_model:
            view.load(model_msg[1], model_msg[2])
            if win is None:
                mujoco.mjr_setBuffer(mujoco.mjtFramebuffer.mjFB_OFFSCREEN.value, view.context)
            shown_model = model_msg
            print('viewer: scene loaded, nq=%d' % view.model.nq, file=sys.stderr, flush=True)
        dirty = False
        if ui is not None and ui is not shown_ui:
            view.ui, shown_ui, dirty = ui, ui, True
        if latest['contrast'] != view.contrast:
            view.contrast, dirty = latest['contrast'], True
        if state_msg is not None and state_msg is not shown_state:
            view.set_state(state_msg)
            shown_state = state_msg
            states += 1
            dirty = True
            if snapdir and not script and states % 40 == 5 and snaps < 6:
                view.snapshot(os.path.join(snapdir, 'snap-%d.jpg' % snaps))
                snaps += 1
        now = time.time()
        dirty = dirty or view.input_time > last_draw
        w, h = fb_size(win)
        if view.model is not None and w > 0 and h > 0 and ((dirty and now - last_draw >= 1 / 30) or now - last_draw >= 0.5):
            view.draw(mujoco.MjrRect(0, 0, w, h))
            frames += 1
            last_draw = now
            if win is not None:
                glfw.swap_buffers(win)
        if win is not None:
            glfw.wait_events_timeout(1 / 60)
        else:
            time.sleep(1 / 60)
        if runner is not None:
            try:
                next(runner)
            except StopIteration:
                runner = None
        if eof and (exit_at_end or view.ui is not None):
            break
    if view.ui is not None:
        send(t='quit')
    print('viewer: end, %d states shown, %d frames drawn, %d snapshots' % (states, frames, snaps), file=sys.stderr, flush=True)
    if win is not None:
        glfw.terminate()
    _proto.flush()
    os._exit(0)                        # the stdin reader thread may sit in a read: skip the interpreter shutdown


if __name__ == '__main__':
    main()
