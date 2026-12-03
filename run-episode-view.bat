@echo off
rem run-episode-view.bat (Claude 2026-12-03): run-episode.bat with the live 3D window. Same arguments.
setlocal
set ROBOT_SIM_VIEWER=1
call "%~dp0run-episode.bat" %*
