# build.py (Claude 2026-12-27): builds the Windows setup program with makensis (Debian: apt install nsis). usage: build.py VERSION COMMIT SERVER_DIR UV_EXE OUT.exe
# SERVER_DIR = folder with vla-server.exe, the ggml DLLs, cpu/, DXC and the shader cache. Files come from the git commit, not from the working folder.
import os, shutil, subprocess, sys, tempfile
V, COMMIT, SERVER, UV, OUT = sys.argv[1:]; REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); J = os.path.join
W = tempfile.mkdtemp(prefix='robot-sim-setup-'); S = J(W, 'stage'); os.mkdir(S)
subprocess.run(['bash', '-c', 'set -o pipefail; git -C "$0" archive "$1" | tar -x -C "$2"', REPO, COMMIT, S], check=True)
for n in ('.gitattributes', '.gitignore', 'pi', 'installer', 'build'):  # not needed on a Windows PC
    p = J(S, n); shutil.rmtree(p) if os.path.isdir(p) else os.path.exists(p) and os.remove(p)
bad = [n for _, _, f in os.walk(S) for n in f if n.lower().endswith(('.ps1', '.bat', '.cmd'))]; assert not bad, bad
shutil.copytree(SERVER, J(S, 'server'), dirs_exist_ok=True); os.mkdir(J(S, 'tools')); shutil.copy(UV, J(S, 'tools', 'uv.exe'))
sys.dont_write_bytecode = True; sys.path.insert(0, J(S, 'setup'))
import install  # the list of packages, so that the setup program and the download window cannot differ
DISK = {'libero': 7000, 'libero-pro': 700, 'simulators': 1400}  # MB on disk; models: their size
TICKED = ('libero', 'model:smolvla')
TIP = {'libero': 'The main simulator: 130 household tasks, live 3D view, type commands to the robot. About 30 minutes.', 'libero-pro': 'The LIBERO tasks with one thing changed: wording, objects, positions or the task. Needs LIBERO, which is then installed too.',
       'simulators': 'Two more simulators: gym-aloha (two arms) and Meta-World (one arm, 50 tasks). Each needs its robot model.',
       'model:smolvla': 'Recommended first model for LIBERO: small and fast.', 'model:turbovla': 'Small and fast model for LIBERO.', 'model:pi05': 'Big and slow model for LIBERO; needs a graphics card with 16 GB or more.',
       'model:gr00t-n16': 'GR00T N1.6 for LIBERO; big download.', 'model:gr00t-n17': "NVIDIA's own GR00T N1.7, only for the Long scene set.", 'model:act-aloha': 'Needed for gym-aloha.',
       'model:smolvla-metaworld': 'Needed for Meta-World.', 'model:evo1': 'Slow model for LIBERO.', 'model:octo': 'Small, weak model for LIBERO.'}
o, d = [], []
for title, group in (('Simulators (download)', [p for p in install.PACKAGES if ':' not in p[0]]), ('Robot models (download)', [p for p in install.PACKAGES if ':' in p[0]])):
    o.append('SectionGroup /e "%s"' % title)
    for n, text, mb in group:
        i = 'Sec_' + n.replace(':', '_').replace('-', '_'); text = text.split(':')[0].split(' (scenes')[0].replace('Robot model ', '')
        o += ['Section %s"%s, %s" %s' % ('' if n in TICKED else '/o ', text, '%.1f GB' % (mb / 1000), i), '  AddSize %d' % (DISK.get(n, mb) * 1000), '  StrCpy $Packages "$Packages %s"' % n, 'SectionEnd']
        d.append('!insertmacro MUI_DESCRIPTION_TEXT ${%s} "%s"' % (i, TIP[n]))
    o.append('SectionGroupEnd')
o += ['!macro DESCRIPTIONS'] + d + ['!macroend', '!macro UNFILES']
o += ['RMDir /r "$INSTDIR\\%s"' % n if os.path.isdir(J(S, n)) else 'Delete "$INSTDIR\\%s"' % n for n in sorted(os.listdir(S))] + ['!macroend']
open(J(W, 'packages.nsh'), 'w', encoding='utf-8-sig').write('\n'.join(o) + '\n')
for n in ('robot-sim.nsi', 'side.bmp'):
    shutil.copy(J(REPO, 'installer', n), W)
subprocess.run(['makensis', '-V2', '-WX', '-DVERSION=' + V, '-DSTAGE=' + S, '-DOUT=' + os.path.abspath(OUT), '-DPAGES=' + J(W, 'packages.nsh'), 'robot-sim.nsi'], check=True, cwd=W)
print(OUT, '%.1f MB' % (os.path.getsize(OUT) / 1e6), sum(len(f) for _, _, f in os.walk(S)), 'files'); shutil.rmtree(W)
