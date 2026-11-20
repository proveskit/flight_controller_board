#!/bin/sh
# route.sh [stage ...]: run the scripted routing stages on the placed board (after rebuild_cardedge.sh), then the gates
# that read copper. Stages run in the order given (default: every stage that exists). Exits 1 when a stage leaves a
# connection it should have made, or a gate fails. The scorecard is written to /tmp/hubcore_debt.json.
PY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
T=$(dirname "$0")
B=FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb
rc=0
for s in ${@:-power}; do
    $PY $T/maze_route.py $B $s 2>/dev/null | grep -v "^  connect" > /tmp/hubcore_stage_$s.log
    cat /tmp/hubcore_stage_$s.log
    grep -q " 0 failed" /tmp/hubcore_stage_$s.log || rc=1
done
$PY $T/routing_debt.py $B --json /tmp/hubcore_debt.json 2>/dev/null || rc=1
$PY $T/tile_rule_check.py $B FC_V3.2_Hub_Core/tiles 2>/dev/null > /tmp/hubcore_rules.log || rc=1
grep -E "^FAIL|^tile rule" /tmp/hubcore_rules.log
$PY $T/layer_plan.py $B --check 2>/dev/null > /tmp/hubcore_l5.log || rc=1
grep "^L5" /tmp/hubcore_l5.log
exit $rc
