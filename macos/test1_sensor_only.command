#!/bin/bash
# A7R V (firmware 4.00): TEST 1 (optional; cold boot, SteadyShot OFF): only the sensor step L5 (full-height window, squeezed). In Movie: the whole sensor squeezed into the 16:9 view, no purple/black band, no restart? Then one read-only session. Put back with open_gate_putback.
# UNTESTED ON AN A7R V. WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock; so does a restart of the camera core. Whether the power switch alone does on the A7R V is not known.
VERSION="0.1"
printf '\033]0;%s\007' "A7R V open gate test1 sensor only - kit $VERSION"
echo "==== A7R V open gate test1 sensor only, kit $VERSION: a7r5_apply.py test1 --movie-check (dd8aa0dfacc3); check d6750d80 L5 d21a90b0 ===="
cd "$(dirname "$0")" || exit 1
"$PWD/run.sh" apply test1 --movie-check "$@"
rc=$?
echo "(A7R V open gate test1 sensor only, kit $VERSION, finished)"
exit $rc
