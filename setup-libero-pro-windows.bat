@echo off
rem setup-libero-pro-windows.bat (Claude 2026-12-26): adds LIBERO-PRO (LIBERO with changed wording, objects, positions, tasks) to this folder. Run setup-libero-windows.bat first.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup\setup-libero-pro-windows.ps1"
pause
