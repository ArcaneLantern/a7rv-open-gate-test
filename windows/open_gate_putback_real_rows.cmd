@echo off
set "VERSION=0.1"
title A7R V open gate putback real rows - kit %VERSION%
rem A7R V (firmware 4.00): put every step back to stock after open_gate_apply_real_rows or test2 (R6 for L6).
rem UNTESTED ON AN A7R V. WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock; so does a restart of the camera core. Whether the power switch alone does on the A7R V is not known.
cd /d "%~dp0"
echo ==== A7R V open gate putback real rows, kit %VERSION%: a7r5_apply.py putback --real-rows (dd8aa0dfacc3); S17 447c7cb9 J20 0d081f79 M20 9b1be301 L17 0ba305d0 R6 465bfdfa ====
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\a7r5_apply.py" putback --real-rows %*
echo.
echo (A7R V open gate putback real rows, kit %VERSION%, finished)
pause
