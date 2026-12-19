@echo off
rem setup-libero-windows.bat (Claude 2026-11-12): installs the LIBERO robot simulator into this folder. About 30-45 min, mostly downloads.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup\setup-libero-windows.ps1"
echo.
echo See summary.txt in this folder.
pause
