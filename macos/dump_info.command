#!/bin/bash
# A7R V (firmware 4.00): read-only dump of facts for the port (the logs that show a restart, tables, memory map).
# READ-ONLY: nothing in the camera's memory or settings is changed. Extra options are passed on, e.g.  --dry-run  --selftest
VERSION="0.1"
printf '\033]0;%s\007' "A7R V open gate dump info - kit $VERSION"
echo "==== A7R V open gate dump info, kit $VERSION: a7r5_run.py dump; dump c72d8d93 ===="
cd "$(dirname "$0")" || exit 1
case " $* " in
  *" --dry-run "*|*" --selftest "*) "$PWD/run.sh" run dump "$@"; rc=$?; echo "(A7R V open gate dump info, kit $VERSION, finished)"; exit $rc ;;
esac
read -r -p "Firmware version shown in the camera's menu (Setup, Version), e.g. 4.00: " FWV
echo "The results go to windows/camera_private (newest folder). Zip that folder and send it back."
"$PWD/run.sh" run dump --go --firmware-shown "$FWV" "$@"
rc=$?
echo "(A7R V open gate dump info, kit $VERSION, finished)"
exit $rc
