@echo off
rem run-episode.bat (Claude 2026-11-12): one LIBERO episode, SmolVLA on the R9700 (DX12). Args (optional): arch model-file task-id replay (default 10)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run-episode.ps1" %*
pause
