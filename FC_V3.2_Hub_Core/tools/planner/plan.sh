#!/bin/sh
# plan.sh <tag> joint|frozen [spec json]: one plan on the base of mkbase.sh; log and result in $PLANNER_WORK/runs/<tag>.log and <tag>.rep.json.
#   joint   the reviewed I2C and FIRE copper may be laid again where a new link needs its place (MOVSET below; F0_SCL and F5_SDA are held: laid
#           again they came out at 7 vias between two parts, run jg7), two passes, the via spots of keeps_j2.json held from the start
#   frozen  no reviewed copper moves, one pass, the via spots of keeps_f1.json held from the start
# Both: the gates in the loop (f9joint.py: every link the plan takes leaves the virtual board passing the escape gate with its shared-pocket rule,
# the bus-spacing rules and the angle gate; the via spot of a pad a link would wall is held from then on; S7_ORACLE=0 turns them off), D20.3's
# spot of the F9 replay held by true distance (ROUNDSPOT), ILM_ARM local, FACE5_ENABLE dropped (it walls TP47.1 without the TP47 move).
# The two start lists are the F9 replay's, made from the pads its trial plans walled. They guard nothing by themselves any more (the gate has
# changed since: the kept core of R161.1 holds 0.0036 mm2); they shape the plan: with keeps_j2.json more links close than with none (run s7jfix).
# SWQ_KEEPS= (empty) starts with no list; SWQ_KEEPS=<file> with another (keepspots.py writes one for every open pad of a board).
# The settings are those of runs jg8 and fg10 of the F9 replay (routing/stage6/f9replay); with S7_ILMGAP=0 F9_MINRUN=2 this script gives jg8 back (but for one
# equal-length corner of ~{EFUSE_FLT} on L3). Since run s7j an ILM line also keeps 0.31 mm from switching lines (S7_ILMGAP, f9joint.py) and the
# least run after a turn is 3 nodes (cal.py).
# About 20 minutes (joint), one process.
. "$(dirname "$0")/env.sh"; cd "$P" || exit 1
SPEC=${3:-'{"drop":["ILM_ARM","FACE5_ENABLE"],"legs":{"ILM_F5":[["U18.58","R167.1",{}]]}}'}
MOVSET="SCL1,SDA1,SCL0,SDA0,BATT_SCL,BATT_SDA,F0_SDA,F1_SCL,F1_SDA,F2_SCL,F2_SDA,F3_SCL,F3_SDA,F4_SCL,F4_SDA,F5_SCL,SCL_Top,SDA_Top,~{MUX_RESET},FIRE_DEPLOY1_A,FIRE_DEPLOY1_B,FIRE_DEPLOY2_B"
export S7_ROUNDSPOT=${S7_ROUNDSPOT-150.45,183.2,151.3,183.8} SWQ_INDKEEP=${SWQ_INDKEEP:-1}
case $2 in
    joint) export F9_MOV=joint F9_MOVSET=${F9_MOVSET-$MOVSET} SWQ_KEEPS=${SWQ_KEEPS-$P/keeps_j2.json} SWQ_PASSES=${SWQ_PASSES:-2} ;;
    frozen) export F9_MOV=frozen SWQ_KEEPS=${SWQ_KEEPS-$P/keeps_f1.json} SWQ_PASSES=${SWQ_PASSES:-1} ;;
    *) echo "usage: plan.sh <tag> joint|frozen [spec json]"; exit 64 ;;
esac
$V f9joint.py "$1" "$SPEC" > "$PLANNER_WORK/runs/$1.log" 2>&1; rc=$?; echo END >> "$PLANNER_WORK/runs/$1.log"
grep "^DONE\|^FAIL viabar" "$PLANNER_WORK/runs/$1.log" | cut -c1-300; exit $rc
