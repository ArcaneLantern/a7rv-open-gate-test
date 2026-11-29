@echo off
set "VERSION=0.1"
title A7R V open gate test2 real rows only - kit %VERSION%
rem A7R V (firmware 4.00): TEST 2 (optional; cold boot, SteadyShot OFF): only the real-rows sensor step R5. In Movie: a 16:9 picture, no purple/black band, no restart? Then one read-only session. Put back with open_gate_putback_real_rows.
rem UNTESTED ON AN A7R V. WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock; so does a restart of the camera core. Whether the power switch alone does on the A7R V is not known.
cd /d "%~dp0"
echo ==== A7R V open gate test2 real rows only, kit %VERSION%: a7r5_apply.py test2 --movie-check (dd8aa0dfacc3); check d6750d80 R5 de14e987 ====
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\a7r5_apply.py" test2 --movie-check %*
echo.
echo (A7R V open gate test2 real rows only, kit %VERSION%, finished)
pause
