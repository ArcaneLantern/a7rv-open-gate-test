#!/bin/bash
# A7R V (firmware 4.00): put back only the screen step (S17).
# UNTESTED ON AN A7R V. WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock; so does a restart of the camera core. Whether the power switch alone does on the A7R V is not known.
VERSION="0.1"
printf '\033]0;%s\007' "A7R V open gate screen putback - kit $VERSION"
echo "==== A7R V open gate screen putback, kit $VERSION: a7r5_apply.py screen-putback (dd8aa0dfacc3); S17 447c7cb9 ===="
cd "$(dirname "$0")" || exit 1
"$PWD/run.sh" apply screen-putback "$@"
rc=$?
echo "(A7R V open gate screen putback, kit $VERSION, finished)"
exit $rc
