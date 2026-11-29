#!/bin/sh
# placement_gate.sh <board.kicad_pcb> <log folder>: every part stands where the placement on record has it, to the
# nanometre (placement_check.py against tiles/placement.tsv beside the board). rebuild_cardedge.sh runs it on the board
# it leaves and stops on exit 1. A placement that is meant to differ is built with HUBCORE_PLACEMENT=new: the gate then
# says in one line that it is OFF and passes whatever differs, but a check that did not finish (no "placement check:"
# line: a crash, no KiCad python) fails either way.
T=$(dirname "$0")
PY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
B=$1; L=$2
$PY $T/placement_check.py $B --out $L/hubcore_placement.tsv 2>$L/hubcore_placement.err > $L/hubcore_placement.log; rc=$?
grep -E "^FAIL|^placement check" $L/hubcore_placement.log | head -20
grep -q "^placement check: " $L/hubcore_placement.log || { echo "FAIL placement: placement_check.py did not finish (exit $rc; $L/hubcore_placement.log, $L/hubcore_placement.err)"; exit 1; }
if [ "$HUBCORE_PLACEMENT" = new ]; then
    echo "placement gate OFF (HUBCORE_PLACEMENT=new)"
    exit 0
fi
[ $rc = 0 ] || { echo "FAIL placement: not the placement on record ($L/hubcore_placement.log; HUBCORE_PLACEMENT=new builds a new one)"; exit 1; }
