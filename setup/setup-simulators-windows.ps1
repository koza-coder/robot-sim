# setup-simulators-windows.ps1 (Claude 2026-12-25): gym-aloha and Meta-World for Windows, all inside THIS folder (simulators\.venv, its own Python 3.12).
# LIBERO's setup is not needed and not touched. Changes nothing outside this folder. Log: logs\setup-simulators.log. Run again = continues with what is cached.
$ErrorActionPreference = 'Stop'
$H = Split-Path -Parent $MyInvocation.MyCommand.Path; $R = Split-Path -Parent $H
$L = Join-Path $R 'logs'; New-Item -ItemType Directory -Force -Path $L | Out-Null
$S = Join-Path $R 'simulators'; $PY = Join-Path $S '.venv\Scripts\python.exe'; $UV = Join-Path $R 'tools\uv.exe'
$env:UV_CACHE_DIR = Join-Path $R 'uv-cache'; $env:UV_PYTHON_INSTALL_DIR = Join-Path $R 'python'; $env:MUJOCO_GL = 'wgl'; $env:PYTHONUTF8 = '1'
Start-Transcript -Path (Join-Path $L 'setup-simulators.log') | Out-Null
function Run([string] $name, [scriptblock] $b) {
    Write-Host "== $name $(Get-Date -Format 'HH:mm:ss')"; $global:LASTEXITCODE = 0
    $ErrorActionPreference = 'Continue'; & $b; $ErrorActionPreference = 'Stop'
    if ($LASTEXITCODE) { throw "$name (exit $LASTEXITCODE)" }
}
try {
    if (-not (Test-Path $UV)) {
        Run 'download uv 0.13.7' {
            New-Item -ItemType Directory -Force -Path (Join-Path $R 'tools') | Out-Null; $z = Join-Path $R 'tools\uv.zip'
            $ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol = 'Tls12'
            Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/astral-sh/uv/releases/download/0.13.7/uv-x86_64-pc-windows-msvc.zip' -OutFile $z
            $sum = (Get-FileHash -Algorithm SHA256 $z).Hash.ToLower()
            if ($sum -ne '0cdc5b38fe5a8168ed6a25814f5ba43c21d313dd3187314fccb37b7cec46e021') { throw "uv.zip hash $sum" }
            Expand-Archive -Force $z (Join-Path $R 'tools')
        }
    }
    if (-not (Test-Path $PY)) { Run 'Python 3.12' { & $UV venv (Join-Path $S '.venv') --python 3.12 } }
    Run 'packages' { & $UV pip install --python $PY --only-binary ':all:' -r (Join-Path $H 'requirements-simulators.txt') }
    foreach ($sim in 'aloha', 'metaworld') { Run "drawing test $sim" { & $PY (Join-Path $S 'sim_client.py') $sim --no-model --steps 40 --out (Join-Path $R 'outputs\simulators\setup-test') } }
    Write-Host 'ALL OK - gym-aloha and Meta-World are ready (the drawing test says FAILED after 40 steps: no robot model was used there). Next: run-gui.bat, tab Models, then tab Other simulators.'
} catch { Write-Host "FAILED setup-simulators: $_" -ForegroundColor Red; Write-Host 'Log: logs\setup-simulators.log' }
Stop-Transcript | Out-Null
