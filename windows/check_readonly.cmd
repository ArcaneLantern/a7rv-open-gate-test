@echo off
set "VERSION=0.1"
title A7R V open gate check readonly - kit %VERSION%
rem A7R V (firmware 4.00): read-only check of the open-gate sites and the panel types. Verdict READY / NOT READY.
rem READ-ONLY: nothing in the camera's memory or settings is changed. Extra options are passed on, e.g.  --dry-run  --selftest
cd /d "%~dp0"
echo ==== A7R V open gate check readonly, kit %VERSION%: a7r5_run.py check; check d6750d80 ====
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
set /p FWV=Firmware version shown in the camera's menu (Setup, Version), e.g. 4.00:
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\a7r5_run.py" check --go --firmware-shown %FWV% %*
echo.
echo The results are in windows\camera_private (newest folder). Zip that folder and send it back.
echo (A7R V open gate check readonly, kit %VERSION%, finished)
pause
