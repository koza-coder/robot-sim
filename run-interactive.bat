@echo off
rem run-interactive.bat (Claude 2026-12-14): interactive robot console with the live 3D window. Args (optional): suite (default goal) task-id (0) start (0) max-steps (300) model-file
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0classic-renderer\run-interactive.ps1" %*
pause
