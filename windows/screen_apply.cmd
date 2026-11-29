@echo off
set "VERSION=0.1"
title A7R V open gate screen apply - kit %VERSION%
rem A7R V (firmware 4.00): only the screen step S16 (the 3:2 rear screen filled, the focus frames moved), on top of an applied open gate. Sent only if the read-only check reads rear panel type 3.
rem UNTESTED ON AN A7R V. WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock; so does a restart of the camera core. Whether the power switch alone does on the A7R V is not known.
cd /d "%~dp0"
echo ==== A7R V open gate screen apply, kit %VERSION%: a7r5_apply.py screen (dd8aa0dfacc3); check d6750d80 S16 7feb50ce ====
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\a7r5_apply.py" screen %*
echo.
echo (A7R V open gate screen apply, kit %VERSION%, finished)
pause
