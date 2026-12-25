# setup-libero-windows.ps1 (Claude 2026-11-12): LIBERO robot simulator for Windows, all inside THIS folder.
# Steps run one after another, each with its own log in logs\, a kill timer, and a final line
#   STEP-END <name> exit=<code|TIMEOUT> secs=<n>
# Re-run = steps that already ended with exit=0 are skipped. Summary: summary.txt; done marker: SETUP-DONE.txt.
# Changes nothing outside this folder (no PATH, no registry, no settings); keeps the PC awake only while it runs.
$ErrorActionPreference = 'Stop'
$H = Split-Path -Parent $MyInvocation.MyCommand.Path; $R = Split-Path -Parent $H  # install root (scripts sit one folder down)
$L = Join-Path $R 'logs'; New-Item -ItemType Directory -Force -Path $L | Out-Null
$Sum = Join-Path $H 'summary.txt'
Add-Type -Namespace W -Name P -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint f);'
[W.P]::SetThreadExecutionState([uint32]'0x80000041') | Out-Null   # ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_AWAYMODE_REQUIRED

function Say([string] $t) { $t | Tee-Object -FilePath $Sum -Append | Out-Host }
$UV = Join-Path $R 'tools\uv.exe'
$PY = Join-Path $R '.venv\Scripts\python.exe'
# every step gets these (per step, never global): uv cache, Python installs and the LIBERO config stay in this folder
$envLine = "`$env:UV_CACHE_DIR='$R\uv-cache'; `$env:UV_PYTHON_INSTALL_DIR='$R\python'; `$env:LIBERO_CONFIG_PATH='$R\libero-config'; `$env:VIRTUAL_ENV='$R\.venv'; `$env:MUJOCO_GL='wgl'; `$env:PYTHONUTF8='1'; Set-Location '$R'; "

function Step([string] $name, [int] $minutes, [string] $cmd) {
    $log = Join-Path $L "$name.log"
    if ((Test-Path $log) -and (Select-String -Path $log -Pattern "^STEP-END $name exit=0 " -Quiet)) { $script:stepNo++; Say "SKIP  $name (done before)"; return $true }
    Say "== $name start $(Get-Date -Format 'HH:mm:ss')"
    $ps1 = Join-Path $L "$name.cmd.ps1"
    Set-Content -Path $ps1 -Encoding UTF8 -Value ($envLine + "`r`n" + $cmd + "`r`nexit `$LASTEXITCODE")
    $t0 = Get-Date
    $p = Start-Process -FilePath 'powershell.exe' -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $ps1) -RedirectStandardOutput $log -RedirectStandardError "$log.err" -PassThru -WindowStyle Hidden
    $null = $p.Handle   # Windows PowerShell returns an empty ExitCode unless the handle is opened before the process ends
    $script:stepNo++; $limit = $minutes * 60; $timedOut = $false; $lastShown = 0
    while (-not $p.WaitForExit(2000)) {
        $el = [int]((Get-Date) - $t0).TotalSeconds
        $tail = ''; try { $tail = ([string]::Join(' ', @(Get-Content $log -Tail 1 -ErrorAction Stop))) -replace '\s+', ' ' } catch { }
        if ($tail.Length -gt 90) { $tail = $tail.Substring(0, 90) }
        $pct = [int]((($script:stepNo - 1) + [Math]::Min(0.95, $el / [double]$limit)) * 100 / $script:stepCount)
        Write-Progress -Id 1 -Activity "Robot simulator setup: step $($script:stepNo) of $($script:stepCount) ($name)" -Status "$el s (limit $limit s)  $tail" -PercentComplete $pct
        if ($el - $lastShown -ge 30) { $lastShown = $el; $bar = ('#' * [int]($pct / 5)).PadRight(20, '.'); Write-Host ("  [{0}] {1,3}%  {2,4} s  {3}" -f $bar, $pct, $el, $tail) }
        if ($el -ge $limit) { & taskkill.exe /T /F /PID $p.Id | Out-Null; $timedOut = $true; break }
    }
    Write-Progress -Id 1 -Activity 'Robot simulator setup' -Completed
    if ($timedOut) { $code = 'TIMEOUT' } else { $p.WaitForExit(); $code = $p.ExitCode; if ($null -eq $code -or "$code" -eq '') { $code = 'UNKNOWN' } }
    if (Test-Path "$log.err") { Get-Content "$log.err" | Add-Content $log; Remove-Item "$log.err" }
    $secs = [int]((Get-Date) - $t0).TotalSeconds
    Add-Content $log "STEP-END $name exit=$code secs=$secs"
    Say "STEP-END $name exit=$code secs=$secs"
    return ($code -eq 0)
}

$ok = $true
$script:stepNo = 0; $script:stepCount = 8
# 1 uv 0.13.7 (2026-11-03), sha256 from the GitHub release asset
$ok = $ok -and (Step '01-uv' 10 @"
New-Item -ItemType Directory -Force -Path '$R\tools' | Out-Null
`$z = '$R\tools\uv.zip'
Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/astral-sh/uv/releases/download/0.13.7/uv-x86_64-pc-windows-msvc.zip' -OutFile `$z
`$h = (Get-FileHash -Algorithm SHA256 `$z).Hash.ToLower()
if (`$h -ne '0cdc5b38fe5a8168ed6a25814f5ba43c21d313dd3187314fccb37b7cec46e021') { Write-Output "FAILED 01-uv: hash `$h"; exit 1 }
Expand-Archive -Force `$z '$R\tools'
& '$UV' --version
"@)
# 2 Python 3.10 + venv (the versions LIBERO / robosuite 1.4 / mujoco 2.3.2 need)
if ($ok) { $ok = Step '02-python' 15 @"
& '$UV' python install 3.10; if (`$LASTEXITCODE) { exit `$LASTEXITCODE }
& '$UV' venv '$R\.venv' --python 3.10; if (`$LASTEXITCODE) { exit `$LASTEXITCODE }
& '$PY' --version
"@ }
# 3 sources: LIBERO (commit 8f1084e, 2025-03-15) and vla.cpp eval scripts (commit 1012c05; the newer server in server\ speaks the same protocol)
if ($ok) { $ok = Step '03-sources' 15 @"
Invoke-WebRequest -UseBasicParsing -Uri 'https://codeload.github.com/Lifelong-Robot-Learning/LIBERO/zip/8f1084e3132a39270c3a13ebe37270a43ece2a01' -OutFile '$R\libero.zip'
Expand-Archive -Force '$R\libero.zip' '$R\src-tmp'
if (Test-Path '$R\LIBERO') { Remove-Item -Recurse -Force '$R\LIBERO' }
Move-Item '$R\src-tmp\LIBERO-8f1084e3132a39270c3a13ebe37270a43ece2a01' '$R\LIBERO'
Invoke-WebRequest -UseBasicParsing -Uri 'https://codeload.github.com/VinRobotics/vla.cpp/zip/1012c05' -OutFile '$R\vlacpp.zip'
Expand-Archive -Force '$R\vlacpp.zip' '$R\src-tmp'
`$v = Get-ChildItem '$R\src-tmp' -Directory | Where-Object { `$_.Name -like 'vla.cpp-*' } | Select-Object -First 1
if (-not `$v) { Write-Output 'FAILED 03-sources: vla.cpp folder missing in zip'; exit 1 }
if (Test-Path '$R\vla-eval') { Remove-Item -Recurse -Force '$R\vla-eval' }
New-Item -ItemType Directory -Force -Path '$R\vla-eval' | Out-Null
Move-Item (Join-Path `$v.FullName 'eval') '$R\vla-eval\eval'
Remove-Item -Recurse -Force '$R\src-tmp', '$R\libero.zip', '$R\vlacpp.zip'
if (-not (Test-Path '$R\LIBERO\requirements.txt') -or -not (Test-Path '$R\vla-eval\eval\client\run_sim_client_direct.py')) { Write-Output 'FAILED 03-sources: files missing'; exit 1 }
Write-Output 'sources OK'
"@ }
# 4 LIBERO requirements; robomimic without its dependencies (it pulls egl-probe, which only builds on Linux; the simulator does not use it)
if ($ok) { $ok = Step '04-libero' 40 @"
Get-Content '$R\LIBERO\requirements.txt' | Where-Object { `$_ -notmatch 'robomimic' } | Set-Content '$H\req-no-robomimic.txt'
& '$UV' pip install --python '$PY' -r '$H\req-no-robomimic.txt'; if (`$LASTEXITCODE) { exit `$LASTEXITCODE }
& '$UV' pip install --python '$PY' --no-deps robomimic==0.2.0; if (`$LASTEXITCODE) { exit `$LASTEXITCODE }
& '$UV' pip install --python '$PY' -e '$R\LIBERO' --config-settings editable_mode=compat; if (`$LASTEXITCODE) { exit `$LASTEXITCODE }
"@ }
# 5 the client's packages, same pins and order as vla.cpp eval/sim/libero/setup_libero.sh (torch CPU only)
if ($ok) { $ok = Step '05-client-packages' 60 @"
& '$UV' pip install --python '$PY' lerobot==0.4.3; if (`$LASTEXITCODE) { exit `$LASTEXITCODE }
& '$UV' pip install --python '$PY' torch==2.5.1 torchvision==0.20.1 --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple; if (`$LASTEXITCODE) { exit `$LASTEXITCODE }
& '$UV' pip install --python '$PY' pydantic av tianshou==0.5.1 tyro pandas dm_tree einops==0.8.1 albumentations==1.4.18 zmq; if (`$LASTEXITCODE) { exit `$LASTEXITCODE }
& '$UV' pip install --python '$PY' transformers==4.51.3 msgpack==1.1.0 msgpack-numpy==0.4.8 gymnasium==0.29.1; if (`$LASTEXITCODE) { exit `$LASTEXITCODE }
& '$UV' pip install --python '$PY' pandas==2.0.3 pyarrow==12.0.1 diffusers==0.30.1 numpy==1.26.4 mujoco==2.3.2 imageio; if (`$LASTEXITCODE) { exit `$LASTEXITCODE }
& '$PY' -c "import mujoco, torch, zmq, google.protobuf; print('imports OK mujoco', mujoco.__version__, 'torch', torch.__version__, 'protobuf', google.protobuf.__version__)"
# (robosuite is imported in step 06, after its Windows fixes)
"@ }
# 6 Windows fixes for robosuite 1.4.0 (PyPI): it loads mujoco.dll from its own utils folder; macros.py forces Linux-only EGL rendering
#   (MUJOCO_GPU_RENDERING = True) and logs to /tmp/robosuite.log. macros.py does NOT read macros_private.py in this version, so the
#   two values are changed in macros.py itself (inside .venv only).
if ($ok) { $ok = Step '06-windows-fixes' 5 @"
`$sp = & '$PY' -c "import sysconfig; print(sysconfig.get_paths()['purelib'])"
Copy-Item -Force (Join-Path `$sp 'mujoco\mujoco.dll') (Join-Path `$sp 'robosuite\utils\mujoco.dll')
`$mf = Join-Path `$sp 'robosuite\macros.py'
`$t = Get-Content -Raw `$mf
`$t = `$t -replace '(?m)^MUJOCO_GPU_RENDERING = True', 'MUJOCO_GPU_RENDERING = False' -replace '(?m)^FILE_LOGGING_LEVEL = "DEBUG"', 'FILE_LOGGING_LEVEL = None'
Set-Content -Encoding UTF8 -NoNewline -Path `$mf -Value `$t
Set-Content -Encoding ASCII -Path (Join-Path `$sp 'robosuite\macros_private.py') -Value '# Windows: settings are changed in macros.py (this file only silences the startup warning)'
Copy-Item -Force '$H\vla_pb2.py' (Join-Path `$sp 'vla_pb2.py')
& '$PY' -c "import robosuite, robosuite.macros as m; print('robosuite', robosuite.__version__, 'GPU_RENDERING', m.MUJOCO_GPU_RENDERING, 'FILE_LOG', m.FILE_LOGGING_LEVEL); assert m.MUJOCO_GPU_RENDERING is False and m.FILE_LOGGING_LEVEL is None"
"@ }
# 7 LIBERO asks for a dataset folder on first import; answer N once so later runs never wait for input
if ($ok) { $ok = Step '07-libero-config' 5 @"
'N' | & '$PY' -c "import libero.libero; print('libero config OK')"
if (-not (Test-Path '$R\libero-config\config.yaml')) { Write-Output 'FAILED 07-libero-config: no config.yaml'; exit 1 }
"@ }
# 8 render test: one LIBERO scene, picture saved as render-test.png
if ($ok) { $ok = Step '08-render-test' 10 @"
& '$PY' '$H\render_test.py'; if (`$LASTEXITCODE) { exit `$LASTEXITCODE }
"@ }

[W.P]::SetThreadExecutionState([uint32]'0x80000000') | Out-Null
$render = (Test-Path (Join-Path $L '08-render-test.log')) -and (Select-String -Path (Join-Path $L '08-render-test.log') -Pattern 'RENDER-OK' -Quiet)
if ($ok -and $render) { Say 'ALL STEPS OK - render-test.png written. Send summary.txt (or the logs folder) to Claude.'; Set-Content (Join-Path $H 'SETUP-DONE.txt') (Get-Date -Format s) }
else { Say 'FAILED setup - send the logs folder to Claude (the last STEP-END line names the step).' }
