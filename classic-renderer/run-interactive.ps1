# run-interactive.ps1 (Claude 2026-12-14): interactive robot console. Starts the DX12 vla-server (as run-episode.ps1) and interactive.py,
# which opens the live 3D window. In the window: T (or Enter) type a command + Enter, 1-9,0 a known command of the scene,
# Space pause/resume, S stop, N next scene, L next layout; toolbar top right like 3ds Max: Select (Q), Select and Move (W),
# Select and Rotate (E). Objects move while the robot is paused or idle: pause -> drag arrows/rings or the object -> Space.
# Commands can also be typed into this console window (plain text; /pause /resume /stop /scene /layout /quit).
# Usage: run-interactive.bat [suite] [task-id] [start] [max-steps] [model file] [arch] [replay] [after] [record]   (record 1 = mp4 per command in outputs\interactive-<time>; after = extra steps after a DONE, arm still; arch gr00t_n1_6: model file gr00tn1d6-libero\gr00tn1d6-libero.gguf, replay 16)   default: goal 0 0 300 smolvla-libero.gguf smolvla 10
# suite goal = 10 commands share one kitchen (best for chaining); spatial, object, 10, 90 also work.
param([string] $Suite = 'goal', [int] $TaskId = 0, [int] $Start = 0, [int] $MaxSteps = 300, [string] $Model = 'smolvla-libero.gguf', [string] $Arch = 'smolvla', [int] $Replay = 10, [int] $After = 0, [int] $Record = 0)
$ErrorActionPreference = 'Stop'
$H = Split-Path -Parent $MyInvocation.MyCommand.Path; $R = Split-Path -Parent $H  # install root (scripts sit one folder down)
$L = Join-Path $R 'logs'; New-Item -ItemType Directory -Force -Path $L | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$S = $Suite.ToLower() -replace '^libero_', ''
if ($S -notin @('spatial', 'object', 'goal', '10', '90')) { Write-Host "FAILED interactive: suite '$Suite' unknown (spatial, object, goal, 10, 90)"; exit 1 }
$maxTask = if ($S -eq '90') { 89 } else { 9 }
if ($TaskId -lt 0 -or $TaskId -gt $maxTask) { Write-Host "FAILED interactive: task-id $TaskId out of range 0-$maxTask"; exit 1 }
if ($Start -lt 0 -or $Start -gt 49) { Write-Host "FAILED interactive: start $Start out of range 0-49"; exit 1 }
if (-not ((Test-Path (Join-Path $R 'setup\SETUP-DONE.txt')) -or (Test-Path (Join-Path $R 'SETUP-DONE.txt')))) { Write-Host 'FAILED interactive: run setup-libero-windows.bat first (no SETUP-DONE.txt)'; exit 1 }
$m = $null; $p = Join-Path $R "models\$Model"; if (Test-Path $p) { $m = $p }
if (-not $m) { foreach ($d in [char[]]'CDEFGHIJKLMNOPQRSTUVWXYZ') { $p = "${d}:\llamacppdx12\models\$Model"; if (Test-Path $p) { $m = $p; break } } }
if (-not $m) { Write-Host "FAILED interactive: $Model not found in $R\models (or <drive>:\llamacppdx12\models). SmolVLA: curl.exe -L --create-dirs -o models\smolvla-libero.gguf https://huggingface.co/vrfai/smolvla-libero-gguf/resolve/main/smolvla-libero.gguf"; exit 1 }
$slog = Join-Path $L "server-$stamp.log"; $clog = Join-Path $L "interactive-$stamp.log"
Write-Host "model $m, scene libero_$S task $TaskId, layout $Start, step limit $MaxSteps per command, start $(Get-Date -Format 'HH:mm:ss')"
if ($Arch -eq 'octo' -and -not $env:VLA_OCTO_UNNORM_DATASET) { $env:VLA_OCTO_UNNORM_DATASET = "libero_$S" }  # as run-episode.ps1
# GR00T N1.6: tokenizer files and dataset_statistics.json sit next to the model file (whole HF repo vrfai/gr00tn1d6-libero-gguf in one folder)
$extra = @(); $env:ROBOT_SIM_N16_MODEL = $(if ($Arch -eq 'gr00t_n1_6') { $m } else { '' })
$video = @(); if ($Record) { $video = @('--video', (Join-Path $R "outputs\interactive-$stamp")) }  # one mp4 per command
if ($Arch -in 'gr00t_n1_6', 'gr00t_n1_7') { $md = Split-Path -Parent $m; if ($Arch -eq 'gr00t_n1_6' -and -not $env:VLA_GR00T_EMBODIMENT) { $env:VLA_GR00T_EMBODIMENT = 'libero_panda' }; if (-not (Test-Path (Join-Path $md 'tokenizer_config.json'))) { Write-Host "FAILED interactive: tokenizer files missing in $md (only the model is there) - launcher, tab Models, select the model, Download selected (fetches only the missing files)"; exit 1 }; $extra = @('--tokenizer', $md, '--stats-json', (Join-Path $md 'dataset_statistics.json')) }
Get-Process vla-server, llama-gpumon-real -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$R\server\*" } | ForEach-Object { Write-Host "stopping a leftover server from an earlier run, PID $($_.Id)"; Stop-Process -Id $_.Id -Force }; Start-Sleep -Seconds 1  # it holds port 5555
# ROBOT_SIM_PHYS=1 (launcher: 'physical cores only'): the server gets one thread per physical core and only those cores (Windows numbers
# the two hardware threads of a core next to each other, so every second logical processor). Its child processes inherit it; the simulator does not.
$aff = $null; if ($env:ROBOT_SIM_PHYS -eq '1') { $cpu = Get-CimInstance Win32_Processor; $nc = [int]($cpu | Measure-Object NumberOfCores -Sum).Sum; $nl = [int]($cpu | Measure-Object NumberOfLogicalProcessors -Sum).Sum; $env:VLA_N_THREADS = "$nc"; if ($nl -eq 2 * $nc -and $nl -le 64) { [long] $mask = 0; for ($i = 0; $i -lt $nc; $i++) { $mask = $mask -bor ([long] 1 -shl (2 * $i)) }; $me = [System.Diagnostics.Process]::GetCurrentProcess(); $aff = $me.ProcessorAffinity; $me.ProcessorAffinity = [IntPtr] $mask; Write-Host ("server on physical cores only: {0} threads, affinity 0x{1:X}" -f $nc, $mask) } else { Write-Host "server: $nc threads (no SMT pairs found: $nl logical processors)" } }
$srv = Start-Process -FilePath (Join-Path $R 'server\vla-server.exe') -ArgumentList @('--bind', 'tcp://127.0.0.1:5555', "`"$m`"") -WorkingDirectory (Join-Path $R 'server') -RedirectStandardOutput $slog -RedirectStandardError "$slog.err" -PassThru -WindowStyle Hidden
if ($aff) { $me.ProcessorAffinity = $aff }  # the simulator and client get every core again
$null = $srv.Handle
try {
  $ready = $false
  for ($i = 0; $i -lt 300; $i++) { Start-Sleep 1; if ($srv.HasExited) { break }; if ((Test-Path $slog) -and (Select-String -Path $slog -Pattern 'ready\.' -Quiet)) { $ready = $true; break } }
  if (-not $ready) { Write-Host 'FAILED interactive: server not ready after 300 s (see logs)'; Get-Content $slog, "$slog.err" -ErrorAction SilentlyContinue | Select-Object -Last 20 | Out-Host; exit 1 }
  Write-Host "server ready after $i s. Opening the window ..."
  $env:LIBERO_CONFIG_PATH = Join-Path $R 'libero-config'; $env:MUJOCO_GL = 'wgl'; $env:PYTHONUTF8 = '1'; $env:PYTHONUNBUFFERED = '1'
  $ErrorActionPreference = 'Continue'
  & (Join-Path $R '.venv\Scripts\python.exe') (Join-Path $H 'interactive.py') --suite $S --task $TaskId --start $Start --max-steps $MaxSteps --arch $Arch --replay $Replay --after $After @video --vla-addr tcp://127.0.0.1:5555 --viewer-log (Join-Path $L "viewer-$stamp.log") @extra 2>&1 | ForEach-Object { "$_" } | Tee-Object -FilePath $clog
  Write-Host "end $(Get-Date -Format 'HH:mm:ss'); logs: $clog"
} finally {
  if (-not $srv.HasExited) { & taskkill.exe /T /F /PID $srv.Id | Out-Null }
}
