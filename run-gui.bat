@echo off
rem run-gui.bat (Claude 2026-12-16): the robot-sim launcher window (classic-renderer\launcher.pyw). Needs setup-libero-windows.bat (LIBERO) or setup-simulators-windows.bat (gym-aloha, Meta-World) done.
set "PYW=%~dp0.venv\Scripts\pythonw.exe"
if not exist "%PYW%" set "PYW=%~dp0simulators\.venv\Scripts\pythonw.exe"
if not exist "%PYW%" (echo FAILED run-gui: run setup-libero-windows.bat or setup-simulators-windows.bat first ^(no Python here yet^) & pause & exit /b 1)
start "" "%PYW%" "%~dp0classic-renderer\launcher.pyw"
