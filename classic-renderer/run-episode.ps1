# run-episode.ps1: LIBERO episodes (default 1) with SmolVLA through our DX12 vla-server.
# server\vla-server.exe = the DX12 vla-server (uses the ggml DLLs next to it). On the author's AMD PC it is instead the GPU guard llama-gpumon (kills the run
# at edge >= 95 C, csv every 10 s), which starts the real server, renamed server\llama-gpumon-real.exe, with the same arguments. Needs setup-libero-windows.bat done (SETUP-DONE.txt).
# Usage: run-episode.bat [arch] [model file] [task-id] [replay] [episodes] [suite] [start] [after] [max-steps]   default: smolvla smolvla-libero.gguf 0 10 1 object 0 0 0
# max-steps = step limit per episode; 0 = vla.cpp's 500 (NVIDIA's own GR00T LIBERO eval: 720 steps, replay 8)
# episodes = how many of the task's initial states are run one after another (the success rate is over all of them).
# suite = LIBERO task suite: spatial, object, goal, 10 (long tasks) or 90 (also with the libero_ prefix); task-id 0-9 (0-89 for 90).
# LIBERO-PRO (setup-libero-pro-windows.bat): spatial, object, goal or 10 plus _lan (reworded), _object (other objects), _swap (positions) or _task (other task), e.g. goal_swap
# start = index of the first of the task's 50 stored initial states (0-49); episodes then take start, start+1, ...
# after = extra simulator steps recorded after a success (arm holds still, scene settles; no model calls), e.g. 20; 0 = stop at success
# replay = actions executed from each predicted 50-action chunk before the next server call (vla.cpp run_libero.sh: 10 for SmolVLA, its 89.5 % reference)
param([string] $Arch = 'smolvla', [string] $Model = 'smolvla-libero.gguf', [int] $TaskId = 0, [int] $Replay = 10, [int] $Episodes = 1, [string] $Suite = 'object', [int] $Start = 0, [int] $After = 0, [int] $MaxSteps = 0)
$ErrorActionPreference = 'Stop'
$lim = if ($MaxSteps -gt 0) { $MaxSteps } else { 500 }  # vla.cpp's LIBERO step limit
$H = Split-Path -Parent $MyInvocation.MyCommand.Path; $R = Split-Path -Parent $H  # install root (scripts sit one folder down)
$L = Join-Path $R 'logs'; New-Item -ItemType Directory -Force -Path $L | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'; $Sum = Join-Path $L "episode-$stamp.txt"
function Say([string] $t) { $t | Tee-Object -FilePath $Sum -Append | Out-Host }
$S = $Suite.ToLower() -replace '^libero_', ''
$Pro = $S -match '^(spatial|object|goal|10)_(lan|object|swap|task)$'; $Base = if ($Pro) { $Matches[1] } else { $S }
if (-not $Pro -and $S -notin @('spatial', 'object', 'goal', '10', '90')) { Say "FAILED episode: suite '$Suite' unknown (spatial, object, goal, 10, 90)"; exit 1 }
$TaskSuite = "libero_$S"; $maxTask = if ($S -eq '90') { 89 } else { 9 }
if ($TaskId -lt 0 -or $TaskId -gt $maxTask) { Say "FAILED episode: task-id $TaskId out of range 0-$maxTask for $TaskSuite"; exit 1 }
if ($Start -lt 0 -or $Start -gt 49) { Say "FAILED episode: start $Start out of range 0-49"; exit 1 }
if (-not ((Test-Path (Join-Path $R 'setup\SETUP-DONE.txt')) -or (Test-Path (Join-Path $R 'SETUP-DONE.txt')))) { Say 'FAILED episode: run setup-libero-windows.bat first (no SETUP-DONE.txt)'; exit 1 }
if ($Pro -and -not (Test-Path (Join-Path $R 'libero-pro-config\config.yaml'))) { Say 'FAILED episode: run setup-libero-pro-windows.bat first'; exit 1 }
$m = $null; $p = Join-Path $R "models\$Model"; if (Test-Path $p) { $m = $p }
if (-not $m) { foreach ($d in [char[]]'CDEFGHIJKLMNOPQRSTUVWXYZ') { $p = "${d}:\llamacppdx12\models\$Model"; if (Test-Path $p) { $m = $p; break } } }
if (-not $m) { Say "FAILED episode: $Model not found in $R\models (or <drive>:\llamacppdx12\models). SmolVLA: curl.exe -L --create-dirs -o models\smolvla-libero.gguf https://huggingface.co/vrfai/smolvla-libero-gguf/resolve/main/smolvla-libero.gguf"; exit 1 }
Say "model $m, arch $Arch, task $TaskSuite $TaskId, replay $Replay, step limit $lim, model on $(if ($env:VLA_DEVICE -eq 'cpu') { 'CPU' } else { 'GPU' }), episodes $Episodes (initial states $Start-$($Start + $Episodes - 1)), start $(Get-Date -Format 'HH:mm:ss')"
# Octo: its checkpoint holds statistics for several datasets; the server needs the one of the LIBERO task suite (vla.cpp run_libero.sh does the same)
if ($Arch -eq 'octo' -and -not $env:VLA_OCTO_UNNORM_DATASET) { $env:VLA_OCTO_UNNORM_DATASET = "libero_$Base" }
# GR00T N1.6: tokenizer files and dataset_statistics.json sit next to the model file (whole HF repo vrfai/gr00tn1d6-libero-gguf in one folder)
$extra = @(); $env:ROBOT_SIM_N16_MODEL = $(if ($Arch -eq 'gr00t_n1_6') { $m } else { '' })
if ($Arch -in 'gr00t_n1_6', 'gr00t_n1_7') { $md = Split-Path -Parent $m; if ($Arch -eq 'gr00t_n1_6' -and -not $env:VLA_GR00T_EMBODIMENT) { $env:VLA_GR00T_EMBODIMENT = 'libero_panda' }; if (-not (Test-Path (Join-Path $md 'tokenizer_config.json'))) { Say "FAILED episode: tokenizer files missing in $md (only the model is there) - launcher, tab Models, select the model, Download selected (fetches only the missing files)"; exit 1 }; $extra = @('--tokenizer', "`"$md`"", '--stats-json', "`"$(Join-Path $md 'dataset_statistics.json')`"") }
$slog = Join-Path $L "server-$stamp.log"
Get-Process vla-server, llama-gpumon-real -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$R\server\*" } | ForEach-Object { Say "stopping a leftover server from an earlier run, PID $($_.Id)"; Stop-Process -Id $_.Id -Force }; Start-Sleep -Seconds 1  # it holds port 5555
# ROBOT_SIM_PHYS=1 (launcher: 'physical cores only'): the server gets one thread per physical core and only those cores (Windows numbers
# the two hardware threads of a core next to each other, so every second logical processor). Its child processes inherit it; the simulator does not.
$aff = $null; if ($env:ROBOT_SIM_PHYS -eq '1') { $cpu = Get-CimInstance Win32_Processor; $nc = [int]($cpu | Measure-Object NumberOfCores -Sum).Sum; $nl = [int]($cpu | Measure-Object NumberOfLogicalProcessors -Sum).Sum; $env:VLA_N_THREADS = "$nc"; if ($nl -eq 2 * $nc -and $nl -le 64) { [long] $mask = 0; for ($i = 0; $i -lt $nc; $i++) { $mask = $mask -bor ([long] 1 -shl (2 * $i)) }; $me = [System.Diagnostics.Process]::GetCurrentProcess(); $aff = $me.ProcessorAffinity; $me.ProcessorAffinity = [IntPtr] $mask; Say ("server on physical cores only: {0} threads, affinity 0x{1:X}" -f $nc, $mask) } else { Say "server: $nc threads (no SMT pairs found: $nl logical processors)" } }
$srv = Start-Process -FilePath (Join-Path $R 'server\vla-server.exe') -ArgumentList @('--bind', 'tcp://127.0.0.1:5555', "`"$m`"") -WorkingDirectory (Join-Path $R 'server') -RedirectStandardOutput $slog -RedirectStandardError "$slog.err" -PassThru -WindowStyle Hidden
if ($aff) { $me.ProcessorAffinity = $aff }  # the simulator and client get every core again
$null = $srv.Handle
$ready = $false
for ($i = 0; $i -lt 300; $i++) { Start-Sleep 1; if ($srv.HasExited) { break }; if ((Test-Path $slog) -and (Select-String -Path $slog -Pattern 'ready\.' -Quiet)) { $ready = $true; break } }
if (-not $ready) { Say 'FAILED episode: server not ready after 300 s (see logs)'; if (-not $srv.HasExited) { & taskkill.exe /T /F /PID $srv.Id | Out-Null }; Get-Content $slog, "$slog.err" -ErrorAction SilentlyContinue | Select-Object -Last 20 | Out-Host; exit 1 }
Say "server ready after $i s: $((Select-String -Path $slog -Pattern 'vla-server: loaded' | Select-Object -First 1).Line)"
$clog = Join-Path $L "client-$stamp.log"; $out = Join-Path $R "outputs\$stamp"
$env:LIBERO_CONFIG_PATH = Join-Path $R $(if ($Pro) { 'libero-pro-config' } else { 'libero-config' }); $env:ROBOT_SIM_PRO = $(if ($Pro) { '1' } else { '0' }); $env:MUJOCO_GL = 'wgl'; $env:PYTHONUTF8 = '1'; $env:PYTHONUNBUFFERED = '1'; $env:ROBOT_SIM_START = "$Start"; $env:ROBOT_SIM_AFTER = "$After"; $env:ROBOT_SIM_MAX_STEPS = "$MaxSteps"
$cli = Start-Process -FilePath (Join-Path $R '.venv\Scripts\python.exe') -ArgumentList (@("`"$(Join-Path $H 'run_client.py')`"", '--arch', $Arch, '--task', $TaskSuite, '--task-id', "$TaskId", '--n-episodes', "$Episodes", '--n-action-steps', "$Replay", '--output-dir', "`"$out`"", '--vla-addr', 'tcp://127.0.0.1:5555') + $extra) -WorkingDirectory $R -RedirectStandardOutput $clog -RedirectStandardError "$clog.err" -PassThru -WindowStyle Hidden
$null = $cli.Handle
$t0 = Get-Date; $last = -1; $timeout = $false; $limitMin = [math]::Max(20, [int]($Episodes * $lim / 100))  # about 0.6 s per step at most; if ($env:VLA_DEVICE -eq 'cpu') { $limitMin *= 5 }  # model on the CPU (reference run)
while (-not $cli.WaitForExit(5000)) {
  $sec = [int]((Get-Date) - $t0).TotalSeconds
  if ($sec -ge $limitMin * 60) { & taskkill.exe /T /F /PID $cli.Id | Out-Null; $timeout = $true; break }
  $ep = 1; $el = Select-String -Path $clog -Pattern '^\*\*\* Episode (\d+)/' -ErrorAction SilentlyContinue | Select-Object -Last 1
  if ($el) { $ep = [int]$el.Matches[0].Groups[1].Value }
  $from = 0; if ($el) { $from = $el.LineNumber }
  $step = 0; $pl = Select-String -Path $clog -Pattern '^PROGRESS step (\d+)' -ErrorAction SilentlyContinue | Where-Object { $_.LineNumber -gt $from } | Select-Object -Last 1
  if ($pl) { $step = [int]$pl.Matches[0].Groups[1].Value }
  $pct = [math]::Min(100, [int](100 * $step / $lim))
  Write-Progress -Activity "LIBERO episode $ep of $Episodes (task $TaskId, replay $Replay)" -Status "step $step of max $lim, $sec s" -PercentComplete $pct
  if ([int]($sec / 30) -ne $last) { $last = [int]($sec / 30); $bar = ('#' * [int]($pct / 5)).PadRight(20, '.'); Write-Host "[$bar] episode $ep/$Episodes step $step/$lim (limit; success ends earlier)  $sec s" }
}
Write-Progress -Activity 'LIBERO episode' -Completed
if ($timeout) { Say "client TIMEOUT after $limitMin min" }
if (-not $srv.HasExited) { & taskkill.exe /T /F /PID $srv.Id | Out-Null }
$null = $srv.WaitForExit(15000)
foreach ($f in @($slog, $clog)) {
  if (-not (Test-Path "$f.err")) { continue }
  $ok = $false
  for ($k = 0; $k -lt 10 -and -not $ok; $k++) { try { Get-Content "$f.err" -ErrorAction Stop | Add-Content $f -ErrorAction Stop; Remove-Item "$f.err" -ErrorAction Stop; $ok = $true } catch { Start-Sleep 1 } }
  if (-not $ok) { Write-Host "note: $f.err kept as a separate file (still locked)" }
}
$rate = Select-String -Path $clog -Pattern 'Success rate' | Select-Object -Last 1
$guard = Select-String -Path $slog -Pattern 'gpumon: ' | Select-Object -First 2
$guard | ForEach-Object { Say $_.Line }
if ($rate) { Say "RESULT $($rate.Line.Trim())  (video and summary in $out)" } else { Say 'FAILED episode: no success line from the client - send the logs folder'; Get-Content $clog | Select-Object -Last 25 | Out-Host }
Say "end $(Get-Date -Format 'HH:mm:ss'); send $Sum (and the logs folder) to Claude"
