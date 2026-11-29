@echo off
set "VERSION=0.1"
title A7R V open gate screen putback - kit %VERSION%
rem A7R V (firmware 4.00): put back only the screen step (S17).
rem UNTESTED ON AN A7R V. WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock; so does a restart of the camera core. Whether the power switch alone does on the A7R V is not known.
cd /d "%~dp0"
echo ==== A7R V open gate screen putback, kit %VERSION%: a7r5_apply.py screen-putback (dd8aa0dfacc3); S17 447c7cb9 ====
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\a7r5_apply.py" screen-putback %*
echo.
echo (A7R V open gate screen putback, kit %VERSION%, finished)
pause
