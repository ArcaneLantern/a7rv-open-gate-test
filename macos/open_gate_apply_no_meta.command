#!/bin/bash
# A7R V (firmware 4.00): the open gate with the MP4 headers left at 3840x2160 (N19 for L19).
# UNTESTED ON AN A7R V. WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock; so does a restart of the camera core. Whether the power switch alone does on the A7R V is not known.
VERSION="0.1"
printf '\033]0;%s\007' "A7R V open gate apply no meta - kit $VERSION"
echo "==== A7R V open gate apply no meta, kit $VERSION: a7r5_apply.py apply --no-meta (dd8aa0dfacc3); check d6750d80 L5 d21a90b0 L16 e22dfe6c N19 cc60a388 I19 54520a7e S16 7feb50ce ===="
cd "$(dirname "$0")" || exit 1
"$PWD/run.sh" apply apply --no-meta "$@"
rc=$?
echo "(A7R V open gate apply no meta, kit $VERSION, finished)"
exit $rc
