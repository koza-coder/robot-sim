# setup-libero-pro-windows.ps1 (Claude 2026-12-26): LIBERO-PRO for Windows, all inside THIS folder; the work is done by setup_libero_pro.py with LIBERO's Python. Log: logs\setup-libero-pro.log.
$ErrorActionPreference = 'Stop'
$H = Split-Path -Parent $MyInvocation.MyCommand.Path; $R = Split-Path -Parent $H
$L = Join-Path $R 'logs'; New-Item -ItemType Directory -Force -Path $L | Out-Null; $PY = Join-Path $R '.venv\Scripts\python.exe'
if (-not (Test-Path $PY)) { Write-Host 'FAILED setup-libero-pro: run setup-libero-windows.bat first' -ForegroundColor Red; exit 1 }
$env:MUJOCO_GL = 'wgl'; $env:PYTHONUTF8 = '1'; $env:PYTHONUNBUFFERED = '1'
$ErrorActionPreference = 'Continue'; & $PY (Join-Path $H 'setup_libero_pro.py') 2>&1 | ForEach-Object { "$_" } | Tee-Object -FilePath (Join-Path $L 'setup-libero-pro.log')
if ($LASTEXITCODE) { Write-Host "FAILED setup-libero-pro (exit $LASTEXITCODE). Log: logs\setup-libero-pro.log" -ForegroundColor Red; exit 1 }
