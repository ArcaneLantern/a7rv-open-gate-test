#!/bin/bash
# A7R V (firmware 4.00): only the screen step S16 (the 3:2 rear screen filled, the focus frames moved), on top of an applied open gate. Sent only if the read-only check reads rear panel type 3.
# UNTESTED ON AN A7R V. WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock; so does a restart of the camera core. Whether the power switch alone does on the A7R V is not known.
VERSION="0.1"
printf '\033]0;%s\007' "A7R V open gate screen apply - kit $VERSION"
echo "==== A7R V open gate screen apply, kit $VERSION: a7r5_apply.py screen (dd8aa0dfacc3); check d6750d80 S16 7feb50ce ===="
cd "$(dirname "$0")" || exit 1
"$PWD/run.sh" apply screen "$@"
rc=$?
echo "(A7R V open gate screen apply, kit $VERSION, finished)"
exit $rc
