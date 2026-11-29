#!/bin/bash
# A7R V (firmware 4.00): put back test5 (T6). After any other test use its own put back, open_gate_putback or a cold boot.
# UNTESTED ON AN A7R V. WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock; so does a restart of the camera core. Whether the power switch alone does on the A7R V is not known.
VERSION="0.1"
printf '\033]0;%s\007' "A7R V open gate test5 putback - kit $VERSION"
echo "==== A7R V open gate test5 putback, kit $VERSION: a7r5_apply.py putback-test5 (dd8aa0dfacc3); T6 b9acb1b2 ===="
cd "$(dirname "$0")" || exit 1
"$PWD/run.sh" apply putback-test5 "$@"
rc=$?
echo "(A7R V open gate test5 putback, kit $VERSION, finished)"
exit $rc
