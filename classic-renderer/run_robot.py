# run_robot.py (Claude 2026-12-27): starts the robot model server (server/vla-server) and the LIBERO client, shows the progress and the result. The launcher uses it; also from a command line:
#   app\.venv\Scripts\python.exe classic-renderer\run_robot.py episode [--suite object] [--task 0] [--episodes 1] [--start 0] [--view] ...      closed-loop episodes with a success rate
#   app\.venv\Scripts\python.exe classic-renderer\run_robot.py interactive [--suite goal] [--task 0] [--record] ...                              type commands to the robot
# suite: spatial, object, goal, 10 (long tasks) or 90; episode also LIBERO-PRO: spatial, object, goal, 10 plus _lan (reworded), _object (other objects), _swap (positions), _task (other task)
# start = first of the task's 50 stored layouts (0-49); replay = steps taken from each model answer; after = extra steps recorded after a success; max-steps = step limit
# On the author's AMD PC server\vla-server.exe is a temperature guard that starts the real server (llama-gpumon-real.exe) with the same arguments.
import argparse, os, re, subprocess, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); J = os.path.join
WIN = os.name == 'nt'; HIDE = 0x08000000 if WIN else 0
if WIN:
    import ctypes
    from ctypes import wintypes
    K = ctypes.WinDLL('kernel32', use_last_error=True)
    K.GetCurrentProcess.restype = K.OpenProcess.restype = wintypes.HANDLE
    K.SetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.c_size_t]
    K.GetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_size_t)]
    K.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    K.CloseHandle.argtypes = [wintypes.HANDLE]


def fail(t):
    say('FAILED: ' + t); sys.exit(1)


def say(t):
    print(t, flush=True)
    if LOG:
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write(t + '\n')


def kill(p):
    if p and p.poll() is None:
        if WIN:
            if subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], capture_output=True, creationflags=HIDE).returncode:
                p.kill()  # some Windows accounts may not run taskkill ("Access denied"): end at least the process itself
        else:
            p.kill()
        try:
            p.wait(15)
        except subprocess.TimeoutExpired:
            pass


def stop_leftovers():
    """Ends a server of this folder that an earlier run left behind: it holds port 5555."""
    if not WIN:
        return
    ids = (wintypes.DWORD * 4096)(); n = wintypes.DWORD()
    if not ctypes.WinDLL('psapi').EnumProcesses(ids, ctypes.sizeof(ids), ctypes.byref(n)):
        return
    for pid in ids[:n.value // 4]:
        h = K.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            continue
        name = ctypes.create_unicode_buffer(1024); size = wintypes.DWORD(1024); ok = K.QueryFullProcessImageNameW(h, 0, name, ctypes.byref(size)); K.CloseHandle(h)
        d, exe = os.path.split(name.value.lower())
        if ok and d == J(ROOT, 'server').lower() and exe in ('vla-server.exe', 'llama-gpumon-real.exe'):
            say('stopping a leftover server from an earlier run, PID %d' % pid); subprocess.run(['taskkill', '/T', '/F', '/PID', str(pid)], capture_output=True, creationflags=HIDE); time.sleep(1)


def core_mask():
    """(number of physical cores, mask with one logical processor per core), one processor group"""
    size = wintypes.DWORD(0); K.GetLogicalProcessorInformation(None, ctypes.byref(size)); buf = (ctypes.c_ulonglong * (size.value // 8))()
    if not K.GetLogicalProcessorInformation(buf, ctypes.byref(size)):
        return 0, 0
    cores = [buf[i] for i in range(0, len(buf), 4) if buf[i + 1] & 0xffffffff == 0]  # 32 bytes each: mask, relationship (0 = core), 16 more
    return len(cores), sum(m & -m for m in cores)


def start_server(model, log):
    own = None
    if WIN and os.environ.get('ROBOT_SIM_PHYS') == '1':  # launcher: "physical CPU cores only"; the server inherits the mask, the simulator gets every core
        n, mask = core_mask()
        if n:
            os.environ['VLA_N_THREADS'] = str(n); own, _s, me = ctypes.c_size_t(), ctypes.c_size_t(), K.GetCurrentProcess()
            K.GetProcessAffinityMask(me, ctypes.byref(own), ctypes.byref(_s)); K.SetProcessAffinityMask(me, mask); say('server on physical cores only: %d threads, mask 0x%X' % (n, mask))
    try:
        with open(log, 'wb') as f:
            p = subprocess.Popen([J(ROOT, 'server', 'vla-server.exe' if WIN else 'vla-server'), '--bind', 'tcp://127.0.0.1:5555', model], cwd=J(ROOT, 'server'), stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, creationflags=HIDE)
    except OSError as e:
        fail('the server does not start: %s' % e)
    finally:
        if own is not None:
            K.SetProcessAffinityMask(K.GetCurrentProcess(), own.value)
    t = time.time()
    while time.time() - t < 300:
        text = open(log, encoding='utf-8', errors='replace').read()
        if re.search(r'ready\.', text):
            say('server ready after %d s' % (time.time() - t)); return p
        if p.poll() is not None:
            break
        time.sleep(0.5)
    kill(p); print(open(log, encoding='utf-8', errors='replace').read()[-2500:]); fail('server not ready, see ' + log)


def find_model(name):
    for p in [J(ROOT, 'models', name)] + ([c + ':\\llamacppdx12\\models\\' + name for c in 'CDEFGHIJKLMNOPQRSTUVWXYZ'] if WIN else []):
        if os.path.exists(p):
            return p
    fail('%s is not in %s: download it in the launcher, tab Models' % (name, J(ROOT, 'models')))


def main():
    global LOG
    a = argparse.ArgumentParser(); a.add_argument('mode', choices=['episode', 'interactive'])
    for k, d in (('arch', 'smolvla'), ('model', 'smolvla-libero.gguf'), ('suite', None)):
        a.add_argument('--' + k, default=d)
    for k, d in (('task', 0), ('start', 0), ('replay', 10), ('after', 0), ('max-steps', 0), ('episodes', 1)):
        a.add_argument('--' + k, type=int, default=d)
    a.add_argument('--view', action='store_true'); a.add_argument('--record', action='store_true'); a = a.parse_args()
    inter = a.mode == 'interactive'; logs = J(ROOT, 'logs'); os.makedirs(logs, exist_ok=True); stamp = time.strftime('%Y%m%d-%H%M%S'); LOG = J(logs, '%s-%s.txt' % (a.mode, stamp))
    suite = re.sub('^libero_', '', (a.suite or ('goal' if inter else 'object')).lower()); pro = re.fullmatch('(spatial|object|goal|10)_(lan|object|swap|task)', suite); base = pro[1] if pro else suite
    if base not in ('spatial', 'object', 'goal', '10', '90') or (pro and inter):
        fail('unknown suite ' + suite)
    if not 0 <= a.task <= (89 if suite == '90' else 9):
        fail('task %d does not exist in %s' % (a.task, suite))
    if not 0 <= a.start <= 49:
        fail('start must be 0-49')
    if not (os.path.exists(J(ROOT, 'setup', 'SETUP-DONE.txt')) or os.path.exists(J(ROOT, 'SETUP-DONE.txt'))):
        fail('LIBERO is not installed: "Add packages" in the launcher')
    if pro and not os.path.exists(J(ROOT, 'libero-pro-config', 'config.yaml')):
        fail('LIBERO-PRO is not installed: "Add packages" in the launcher')
    model = find_model(a.model); folder = os.path.dirname(model); extra = []; E = os.environ
    if a.arch == 'octo':  # its checkpoint holds statistics of several datasets
        E.setdefault('VLA_OCTO_UNNORM_DATASET', 'libero_' + base)
    E['ROBOT_SIM_N16_MODEL'] = model if a.arch == 'gr00t_n1_6' else ''
    if a.arch in ('gr00t_n1_6', 'gr00t_n1_7'):
        if a.arch == 'gr00t_n1_6':
            E.setdefault('VLA_GR00T_EMBODIMENT', 'libero_panda')
        if not os.path.exists(J(folder, 'tokenizer_config.json')):
            fail('tokenizer files missing in %s: launcher, tab Models, select the model, Download selected (fetches only the missing files)' % folder)
        extra = ['--tokenizer', folder, '--stats-json', J(folder, 'dataset_statistics.json')]
    # fewer noise steps than the model's own number (10, 10, 32), one episode per LIBERO task on an MTT S80: pi0.5 solved 14 of 15 (13 with 10), SmolVLA 15 of 20 (11 with 10), Evo-1 15 of 15 (15 with 32, 13 with 8)
    steps = {'pi05': '2', 'smolvla': '2', 'evo1': '16'}.get(a.arch)
    if a.arch == 'pi05' and (base in ('10', '90') or E.get('ROBOT_SIM_CONTRAST') == '1'):  # keeps its own 10: long tasks (LIBERO-10) 2 of 5 solved, 1 of 5 with 5, 1 of 10 with 2; ContrastFlow 5 of 5, 4 with 2; LIBERO-90 not tested
        steps = None
    if steps:
        E.setdefault('VLA_NUM_STEPS', steps)
    limit = a.max_steps or (300 if inter else 500)  # 500 = vla.cpp's LIBERO limit; NVIDIA's own GR00T evaluation uses 720
    say('model %s, libero_%s task %d, layout %d, replay %d, noise steps %s, step limit %d, model on the %s' % (model, suite, a.task, a.start, a.replay, E.get('VLA_NUM_STEPS') or 'model default', limit, 'CPU' if E.get('VLA_DEVICE') == 'cpu' else 'GPU'))
    E.update(LIBERO_CONFIG_PATH=J(ROOT, 'libero-pro-config' if pro else 'libero-config'), ROBOT_SIM_PRO='1' if pro else '0', MUJOCO_GL='wgl' if WIN else 'egl', PYTHONUTF8='1', PYTHONUNBUFFERED='1',
             ROBOT_SIM_START=str(a.start), ROBOT_SIM_AFTER=str(a.after), ROBOT_SIM_MAX_STEPS=str(a.max_steps))
    if a.view:
        E['ROBOT_SIM_VIEWER'] = '1'
    py = J(ROOT, '.venv', 'Scripts', 'python.exe') if WIN else J(ROOT, '.venv', 'bin', 'python'); out = J(ROOT, 'outputs', ('interactive-' if inter else '') + stamp); addr = ['--vla-addr', 'tcp://127.0.0.1:5555']
    if a.arch == 'pi05':
        tokenizer = J(ROOT, 'pi05-tokenizer')
        stats = J(tokenizer, 'stats.json')
        if not all(os.path.isfile(J(tokenizer, name)) for name in ('tokenizer.json', 'tokenizer_config.json', 'stats.json')):
            say('Preparing the public pi0.5 tokenizer and LIBERO statistics')
            subprocess.run([py, J(ROOT, 'setup', 'pi05.py'), tokenizer], check=True, creationflags=HIDE)
        extra = ['--tokenizer', tokenizer, '--stats-json', stats]
    stop_leftovers(); server = start_server(model, J(logs, 'server-%s.log' % stamp)); clog = J(logs, 'client-%s.log' % stamp); client = None; rate = None; late = []
    try:
        if inter:
            cmd = [py, J(HERE, 'interactive.py'), '--suite', suite, '--task', a.task, '--start', a.start, '--max-steps', limit, '--arch', a.arch, '--replay', a.replay, '--after', a.after, '--viewer-log', J(logs, 'viewer-%s.log' % stamp)] + (['--video', out] if a.record else [])
        else:
            cmd = [py, J(HERE, 'run_client.py'), '--arch', a.arch, '--task', 'libero_' + suite, '--task-id', a.task, '--n-episodes', a.episodes, '--n-action-steps', a.replay, '--output-dir', out]
        client = subprocess.Popen([str(c) for c in cmd + addr + extra], cwd=ROOT, stdin=None if inter else subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=HIDE)
        if not inter:  # about 0.6 s per step at most, five times that with the model on the CPU
            minutes = max(20, a.episodes * limit / 100) * (5 if E.get('VLA_DEVICE') == 'cpu' else 1); t = threading.Timer(minutes * 60, lambda: (late.append(minutes), kill(client))); t.daemon = True; t.start()
        t0 = shown = time.time(); episode = 1; last = []
        with open(clog, 'w', encoding='utf-8') as f:
            for raw in client.stdout:
                l = raw.decode('utf-8', 'replace').rstrip(); f.write(l + '\n'); f.flush(); last = last[-24:] + [l]
                if inter:
                    print(l, flush=True); continue
                m = re.match(r'\*\*\* Episode (\d+)/', l); episode = int(m[1]) if m else episode; m = re.match(r'PROGRESS step (\d+)', l)
                if m and time.time() - shown >= 5:
                    shown = time.time(); n = int(m[1]); print('[%s] episode %d/%d step %d/%d (limit; success ends earlier)  %d s' % (('#' * (20 * n // limit)).ljust(20, '.')[:20], episode, a.episodes, n, limit, shown - t0), flush=True)
                if 'Success rate' in l:
                    rate = l.strip(' -')
        client.wait()
    finally:
        kill(client); kill(server)
    if inter:
        say('end, log: ' + clog); return client.returncode
    if late:
        say('stopped after %d minutes' % late[0])
    if rate is None:
        print('\n'.join(last)); fail('no result from the simulator, log: ' + clog)
    say('RESULT %s  (video and summary in %s)' % (rate, out)); return 0


LOG = None
if __name__ == '__main__':
    sys.exit(main())
