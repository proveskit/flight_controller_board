#!/bin/sh
# vcheck.sh <tag>: the plan runs/<tag>.rep.json on a VIRTUAL board (JSON, no KiCad build), in $PLANNER_WORK/vb/<tag>/:
#   the repository's own gates on the edited escape dump: escape_check.py with the shared-pocket rule, via_keepout_check.py, fire_keepout_check.py
#   (every named entry expected); the exact clearance check (check.py); the beside-rules of bus_report.py for I2C, ILM and load-enable lines
#   (busgap.py); the via count between two parts (viacount.py); the angle gate and lines on their own net's copper (joints.py); the via spots the
#   plan held (heldcheck.py); the build's plane gates by their own code on planes made from the base's fill (planes.py): the L5 leg check
#   (l5_leg_check.py), the plane slot check with its size bounds (plane_slot_check.py), the count of layer_plan.py --check (every L5 pour whole)
#   and the plane rules of the MCU fan-out gate (fanout_report.py --check: an escape's web, a drawn escape alone in its hole; run s10b).
# The last line is the verdict: VIRTUAL BOARD PASS when no pad is walled, no pocket shared, and the clearance, bus, angle, own-copper, held-spot
# and plane gate counts are 0 (exit 1 otherwise). An escape entry or a named plane slot entry that is no longer needed, and a via count that needs a
# named entry, are printed and left to the emitter.
# NOT run here (they need the filled board): KiCad DRC, crystal, tile rules. The plane gates read planes that planes.py derives; kfill.py reads
# them on KiCad's own fill of the same vias and tracks (in memory, about 40 s). A plan is a claim until a build.
. "$(dirname "$0")/env.sh"; cd "$P" || exit 1; O=$PLANNER_WORK/vb/$1; mkdir -p "$O"
$V vb.py "$PLANNER_WORK/runs/$1.rep.json" "$O" > "$O.vb.log" 2>&1 || { tail -3 "$O.vb.log"; exit 1; }; cut -c1-200 "$O.vb.log"
$SP -B "$T/escape_check.py" "$O/vb.json" "$O/esc.out.json" "?" > "$O/esc.log" 2>&1; $SP -B "$T/via_keepout_check.py" "$O/vb.json" "?" > "$O/via.log" 2>&1; $SP -B "$T/fire_keepout_check.py" "$O/vb.json" "?" > "$O/fire.log" 2>&1
SWQ_NETS=x SWQ_BASE="$O" $V check.py "$O/plan.json" all 40 > "$O/check.log" 2>&1
$V busgap.py "$O" > "$O/bus.log" 2>&1; $V viacount.py "$O" > "$O/viacount.log" 2>&1; $V joints.py "$O" > "$O/joints.log" 2>&1; $SP -B heldcheck.py "$O" > "$O/held.log" 2>&1
$V -B planes.py "$O" > "$O/planes.log" 2>&1
echo "escape: $(grep -c '^FAIL' "$O/esc.log") FAIL; $(tail -1 "$O/esc.log" | cut -c1-200)"; grep '^FAIL' "$O/esc.log" | cut -c1-400 | head -12
echo "via keep-clear: $(grep -c '^FAIL' "$O/via.log") FAIL"; grep '^FAIL' "$O/via.log" | cut -c1-200 | head -5
echo "FIRE keep-out: $(grep -c '^FAIL' "$O/fire.log") FAIL"; grep '^FAIL' "$O/fire.log" | cut -c1-300 | head -8
grep "min gap\|min hole\|min plane\|off H\|BREACHES" "$O/check.log" | cut -c1-200; grep -A8 "BREACHES" "$O/check.log" | tail -n +2 | cut -c1-200 | head -8
grep "^FAIL" "$O/bus.log" | cut -c1-240; tail -1 "$O/bus.log"; grep -v ": ok" "$O/viacount.log" | cut -c1-200
grep "^FAIL" "$O/joints.log" | head -6 | cut -c1-200; tail -2 "$O/joints.log" | cut -c1-240
grep "^FAIL" "$O/held.log" | head -6 | cut -c1-200; tail -1 "$O/held.log"
grep "^FAIL\|(limit\|^plane slot check\|^virtual planes" "$O/planes.log" | cut -c1-200 | head -20
W=$(grep '^FAIL' "$O/esc.log" | grep -vc 'is not needed'); BU=$(grep -c '^FAIL' "$O/bus.log")
HE=$(grep -c '^FAIL' "$O/held.log"); BR=$(grep '^BREACHES' "$O/check.log" | awk '{print $2}'); VK=$(grep -c '^FAIL' "$O/via.log"); FI=$(grep '^FAIL' "$O/fire.log" | grep -vc 'is not needed')
J=$(grep -o '[0-9]* acute' "$O/joints.log" | awk '{print $1}'); OW=$(grep -o '[0-9]* pairs' "$O/joints.log" | awk '{print $1}')
# the plane counts are planes.py's own, from its last line: what the loop takes a link off for (review P, P3: a pattern of this script's own missed
# "the NAMED entry ... gives ... more than the board holds", so a plan the loop and route.sh fail passed here). No such line: nothing was read, FAIL
pl() { sed -n "s/^virtual planes: L5 leg \([0-9]*\) FAIL, L5 pours whole \([0-9]*\) FAIL, plane slots \([0-9]*\) FAIL, MCU fan-out \([0-9]*\) FAIL\$/\\$1/p" "$O/planes.log"; }
LG=$(pl 1); WH=$(pl 2); PS=$(pl 3); FO=$(pl 4); [ -n "$LG" ] || LG=unread
V_=PASS; [ "$W" = 0 ] && [ "$BU" = 0 ] && [ "$J" = 0 ] && [ "$OW" = 0 ] && [ "$HE" = 0 ] && [ "$BR" = 0 ] && [ "$VK" = 0 ] && [ "$FI" = 0 ] && [ "$LG" = 0 ] && [ "$WH" = 0 ] && [ "$PS" = 0 ] && [ "$FO" = 0 ] || V_=FAIL
echo "VIRTUAL BOARD $V_: walled pads and shared pockets $W, bus spacing $BU, angle joints $J, lines on own copper $OW, held spots taken $HE, clearance breaches $BR, via keep-clear $VK, FIRE keep-out $FI, L5 legs under the limit $LG, L5 pours not whole $WH, plane slot crossings and slots or rows over a bound $PS, MCU fan-out $FO"
echo VCHECKDONE; [ $V_ = PASS ]
