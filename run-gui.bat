@echo off
rem run-gui.bat (Claude 2026-12-16): the robot-sim launcher window (classic-renderer\launcher.pyw). Needs setup-libero-windows.bat done.
if not exist "%~dp0.venv\Scripts\pythonw.exe" (echo FAILED run-gui: run setup-libero-windows.bat first ^(no .venv^) & pause & exit /b 1)
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0classic-renderer\launcher.pyw"
