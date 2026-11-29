#!/bin/bash
# A7R V (firmware 4.00): the open gate without the screen step: the read-only check, then L5, L16, L19, I19, all in ONE USB session (use this if the check says the rear panel is not type 3).
# UNTESTED ON AN A7R V. WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock; so does a restart of the camera core. Whether the power switch alone does on the A7R V is not known.
VERSION="0.1"
printf '\033]0;%s\007' "A7R V open gate apply no screen - kit $VERSION"
echo "==== A7R V open gate apply no screen, kit $VERSION: a7r5_apply.py apply --no-screen (dd8aa0dfacc3); check d6750d80 L5 d21a90b0 L16 e22dfe6c L19 21fad849 I19 54520a7e ===="
cd "$(dirname "$0")" || exit 1
"$PWD/run.sh" apply apply --no-screen "$@"
rc=$?
echo "(A7R V open gate apply no screen, kit $VERSION, finished)"
exit $rc
