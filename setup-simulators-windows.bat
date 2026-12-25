@echo off
rem setup-simulators-windows.bat (Claude 2026-12-25): installs the simulators gym-aloha and Meta-World into this folder (about 1.3 GB with the download cache).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup\setup-simulators-windows.ps1"
pause
