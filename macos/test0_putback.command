#!/bin/bash
# A7R V (firmware 4.00): put back test0 (B6). After any other test use its own put back, open_gate_putback or a cold boot.
# UNTESTED ON AN A7R V. WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock; so does a restart of the camera core. Whether the power switch alone does on the A7R V is not known.
VERSION="0.1"
printf '\033]0;%s\007' "A7R V open gate test0 putback - kit $VERSION"
echo "==== A7R V open gate test0 putback, kit $VERSION: a7r5_apply.py putback-test0 (dd8aa0dfacc3); B6 4e6b9e96 ===="
cd "$(dirname "$0")" || exit 1
"$PWD/run.sh" apply putback-test0 "$@"
rc=$?
echo "(A7R V open gate test0 putback, kit $VERSION, finished)"
exit $rc
