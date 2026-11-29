#!/bin/bash
# A7R V (firmware 4.00): put every step back to stock: S17, J20, M20, L17, L6 (steps that find stock say NOTHING TO DO; J20 and M20 put back whichever encoder steps were applied).
# UNTESTED ON AN A7R V. WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock; so does a restart of the camera core. Whether the power switch alone does on the A7R V is not known.
VERSION="0.1"
printf '\033]0;%s\007' "A7R V open gate putback - kit $VERSION"
echo "==== A7R V open gate putback, kit $VERSION: a7r5_apply.py putback (dd8aa0dfacc3); S17 447c7cb9 J20 0d081f79 M20 9b1be301 L17 0ba305d0 L6 eb1ba6cc ===="
cd "$(dirname "$0")" || exit 1
"$PWD/run.sh" apply putback "$@"
rc=$?
echo "(A7R V open gate putback, kit $VERSION, finished)"
exit $rc
