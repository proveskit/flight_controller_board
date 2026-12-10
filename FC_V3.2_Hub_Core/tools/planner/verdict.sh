#!/bin/sh
# verdict.sh <vb dir>: the last two lines of vcheck.sh, read from the logs vcheck.sh wrote in that folder (esc, bus, held, check, via, fire,
# joints, planes, viacount). Exit 0 on VIRTUAL BOARD PASS. A file of its own so planner_test.py can hold the verdict to its logs (review W, W2).
O=$1
W=$(grep '^FAIL' "$O/esc.log" | grep -vc 'is not needed'); BU=$(grep -c '^FAIL' "$O/bus.log")
HE=$(grep -c '^FAIL' "$O/held.log"); BR=$(grep '^BREACHES' "$O/check.log" | awk '{print $2}'); VK=$(grep -c '^FAIL' "$O/via.log"); FI=$(grep '^FAIL' "$O/fire.log" | grep -vc 'is not needed')
OV=$(grep -c ': OVER$' "$O/viacount.log"); grep -q "^via count: " "$O/viacount.log" || OV=unread
J=$(grep -o '[0-9]* acute' "$O/joints.log" | awk '{print $1}'); OW=$(grep -o '[0-9]* pairs' "$O/joints.log" | awk '{print $1}')
# the plane counts are planes.py's own, from its last line: what the loop takes a link off for (review P, P3: a pattern of this script's own missed
# "the NAMED entry ... gives ... more than the board holds", so a plan the loop and route.sh fail passed here). No such line: nothing was read, FAIL
pl() { sed -n "s/^virtual planes: L5 leg \([0-9]*\) FAIL, L5 pours whole \([0-9]*\) FAIL, plane slots \([0-9]*\) FAIL, MCU fan-out \([0-9]*\) FAIL\$/\\$1/p" "$O/planes.log"; }
LG=$(pl 1); WH=$(pl 2); PS=$(pl 3); FO=$(pl 4); [ -n "$LG" ] || LG=unread
V_=PASS; [ "$W" = 0 ] && [ "$BU" = 0 ] && [ "$J" = 0 ] && [ "$OW" = 0 ] && [ "$HE" = 0 ] && [ "$BR" = 0 ] && [ "$VK" = 0 ] && [ "$FI" = 0 ] && [ "$LG" = 0 ] && [ "$WH" = 0 ] && [ "$PS" = 0 ] && [ "$FO" = 0 ] && [ "$OV" = 0 ] || V_=FAIL
echo "VIRTUAL BOARD $V_: walled pads and shared pockets $W, bus spacing $BU, angle joints $J, lines on own copper $OW, held spots taken $HE, clearance breaches $BR, via keep-clear $VK, FIRE keep-out $FI, L5 legs under the limit $LG, L5 pours not whole $WH, plane slot crossings and slots or rows over a bound $PS, MCU fan-out $FO, via counts over their limit $OV"
echo VCHECKDONE; [ $V_ = PASS ]
