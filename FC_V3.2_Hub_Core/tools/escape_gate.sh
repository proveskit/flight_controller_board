#!/bin/sh
# escape_gate.sh <routed board.kicad_pcb> <log folder> ["the stages the board holds"]: the escape flood as a gate (escape_dump.py + escape_check.py), and
# on the same board dump the via keep-clear rules (via_keepout_check.py) and the FIRE lines' keep-out from inductors and
# switch nodes (fire_keepout_check.py).
# No pad of a net with an open connection may be walled in by other nets' copper; the pads earlier copper has walled
# (buses.WALLED_EARLIER) are printed as WALLED-EARLIER lines. With the stages given, a named entry is expected only on
# a board that holds its stage; without them, or with "?", every entry is. escape_check.py needs shapely, which
# KiCad's python does not carry: HUBCORE_SHAPELY_PY names a python that has it (default: the stage 5 review's venv).
# A missing interpreter or a missing shapely FAILS the gate; it is never skipped.
T=$(cd "$(dirname "$0")" && pwd)
PY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
SPY=${HUBCORE_SHAPELY_PY:-$HOME/hub-core-evidence/routing/stage5/review2/venv/bin/python3}
B=$1; L=$2
if ! [ -x "$SPY" ] || ! "$SPY" -c "import shapely" 2>/dev/null; then
    echo "FAIL escape check: no python with shapely at $SPY (set HUBCORE_SHAPELY_PY); the gate did not run"
    exit 1
fi
if ! $PY $T/escape_dump.py $B $L/hubcore_escape_board.json > $L/hubcore_escape.log 2>/dev/null; then
    echo "FAIL escape check: escape_dump.py could not read $B"
    exit 1
fi
"$SPY" $T/escape_check.py $L/hubcore_escape_board.json $L/hubcore_escape.json ${3:+"$3"} >> $L/hubcore_escape.log 2>&1; rc=$?
# the via keep-clear rules on the same dump (via_keepout_check.py: the radio module's body and pads, two-pad parts, card-edge fingers)
"$SPY" $T/via_keepout_check.py $L/hubcore_escape_board.json ${3:+"$3"} > $L/hubcore_via_keepout.log 2>&1 || rc=1
grep -E "^FAIL|^    named|^    WALLED-EARLIER|^escape check" $L/hubcore_escape.log || { echo "FAIL escape check: escape_check.py printed no result (see $L/hubcore_escape.log)"; rc=1; }
# the FIRE lines out of inductor courtyards and away from switch-node copper (fire_keepout_check.py, buses.FIRE_KEEP_NAMED)
"$SPY" $T/fire_keepout_check.py $L/hubcore_escape_board.json ${3:+"$3"} > $L/hubcore_fire_keepout.log 2>&1 || rc=1
grep -E "^FAIL|^    earlier copper|^via keep-clear check" $L/hubcore_via_keepout.log || { echo "FAIL via keep-clear check: via_keepout_check.py printed no result (see $L/hubcore_via_keepout.log)"; rc=1; }
grep -E "^FAIL|^    named|^    plane|^FIRE keep-out check" $L/hubcore_fire_keepout.log || { echo "FAIL FIRE keep-out check: fire_keepout_check.py printed no result (see $L/hubcore_fire_keepout.log)"; rc=1; }
rm -f $L/hubcore_escape_board.json
exit $rc
