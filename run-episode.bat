@echo off
rem run-episode.bat (Claude 2026-11-12): LIBERO episodes, SmolVLA (DX12). Args (optional): arch model-file task-id replay (default 10) episodes (default 1) suite (default object) start (default 0) after (default 0: extra steps recorded after a success)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0classic-renderer\run-episode.ps1" %*
pause
