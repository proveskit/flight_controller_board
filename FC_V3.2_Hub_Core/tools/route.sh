#!/bin/sh
# route.sh [stage ...]: run the scripted routing stages on the placed board (after rebuild_cardedge.sh), then the gates
# that read copper. Stages run in the order given (default: power). The full build is
#   power mcu radio sensors outputs feeds drops mcubus
# (tile stages, the locked net stages pack / outputs / feeds, then the bulk-signal stages of stage 6: drops = GND and
# plane-net drops and the RTC backup link, mcubus = the buses at the MCU, from the escape vias of its drawn fan-out). Exits 1 when a
# stage leaves a connection it should have made, or a gate fails. The scorecard is written to hubcore_debt.json in the run's log folder.
# The net stages (pack, outputs, feeds, drops, mcubus) search in Rust when tools/maze_rs is built (build_maze_rs.sh, offline;
# each stage log names the search it ran); MAZE_RUST=0 runs the Python search, which lays the same board about 2.5 times slower.
# MAZE_VARIANT=<spec> routes the net stages as that variant (variant.py); without it, the committed board.
PY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
T=$(dirname "$0")
B=FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb
rc=0
# logs and scratch files of this run go to one folder: the caller's HUBCORE_LOGDIR (export it so the rebuild and the
# route of one build share it; no spaces in the path), or a fresh folder per invocation, named on stderr
[ -n "$HUBCORE_LOGDIR" ] || { HUBCORE_LOGDIR=$(mktemp -d "${TMPDIR:-/tmp}/hubcore.XXXXXX") && echo "logs: $HUBCORE_LOGDIR" >&2; }
mkdir -p "$HUBCORE_LOGDIR" || exit 1
export HUBCORE_LOGDIR
L=$HUBCORE_LOGDIR
# the stage cache (stage_cache.py) is off unless HUBCORE_STAGE_CACHE names a directory: no committed board comes from it
export HUBCORE_STAGE_CACHE=${HUBCORE_STAGE_CACHE:-off}
export PYTHONHASHSEED=0      # set and dict-of-set iteration order is otherwise random per run: same inputs, different board
# entry gate of the bulk-signal stage: the high-current outputs, the battery entry and the solar nets are routed first
# (1.9-2 A on F.Cu or 1.5 mm and wider, three or more vias at Q38), and VSOLAR has its lanes before signals take L3
# and the pack and solar current loop is whole (stage 5 review B1)
BULK_NEEDS="DEPLOY1,DEPLOY2,Heater Output,PAYLOAD_BATT,ARM_RAIL,VBUSP,VSOLAR,VSOLAR_INH,V_SOLAR_SENSE"
BULK_NEEDS="$BULK_NEEDS,C11P,C12P,C13P,C14P,BM,VBATT_SENSE,PACK_LS,PROT_MID,INHIB_B,INHIB_MID,INHIB_MID2,SOL_M1,SOL_M2,B-,PACK-,PACK_RAW,Dir_Chrg_In"
# the pack stage (pack and solar current loop) always goes before outputs, whose copper would stand in its links
# and the buses drawn across those stages' trunks (tiles copper_late=) are laid before the first signal stage
STAGES=$(for s in ${@:-power}; do [ "$s" = outputs ] && echo pack; if [ "$s" = drops ] || [ "$s" = mcubus ]; then [ -n "$late" ] || echo late; late=1; fi; echo $s; done)
for s in $STAGES; do
    if [ "$s" = late ]; then
        $PY $T/route_recipes.py $B --late 2>/dev/null > $L/hubcore_recipes_late.log || rc=1
        cat $L/hubcore_recipes_late.log
        grep -q "^reference copper, late pass: .*; 0 drawing errors$" $L/hubcore_recipes_late.log || { echo "FAIL late reference copper ($L/hubcore_recipes_late.log)"; rc=1; }
        continue
    fi
    if [ "$s" = bulk ] || [ "$s" = drops ] || [ "$s" = mcubus ]; then
        $PY $T/routing_debt.py $B --require "$BULK_NEEDS" 2>/dev/null | grep "^required nets"
        $PY $T/routing_debt.py $B --require "$BULK_NEEDS" >/dev/null 2>&1 || { echo "$s stage refused: power outputs and solar nets first"; exit 1; }
    fi
    # the board as the locked stages left it, kept for tile_shift_test.py (run on demand)
    case $s in pack|outputs|feeds) [ -n "$kept" ] || { cp $B $L/hubcore_locked.kicad_pcb; for e in kicad_pro kicad_dru; do cp ${B%.kicad_pcb}.$e $L/hubcore_locked.$e; done; kept=1; };; esac
    # a variant that moves a tile (variant.py, shift=TILE:x) moves it here, once, on the board the net stages start from
    case $s in pack|outputs|feeds) if [ -z "$shifted" ]; then
        shifted=$($PY $T/variant.py shift "$MAZE_VARIANT") || exit 1
        [ -z "$shifted" ] || { $PY $T/tile_shift_test.py --shift $B $L/hubcore_shifted.kicad_pcb $shifted 2>/dev/null > $L/hubcore_shift.log && cp $L/hubcore_shifted.kicad_pcb $B && echo "variant: $(cat $L/hubcore_shift.log) ($shifted)" || { echo "variant: tile shift $shifted failed"; exit 1; }; }
        shifted=${shifted:-none}
    fi;; esac
    # HUBCORE_STAGE_TIMES=file: keep the board each stage started from and log "stage seconds cpu-seconds hash-after"
    TM=
    [ -z "$HUBCORE_STAGE_TIMES" ] || { cp $B $L/pre_$s.kicad_pcb; TM="/usr/bin/time -p -o $L/hubcore_stage_time.txt"; }
    # a stage whose inputs are all as they were when it last ran gets that run's board back (stage_cache.py)
    key=$($PY $T/stage_cache.py key $B $s) || { echo "stage $s: no cache key"; exit 1; }
    if $TM $PY $T/stage_cache.py restore $B $key $L/hubcore_stage_$s.log; then
        echo "stage $s: from the stage cache ($key)"
    else
        $TM $PY $T/maze_route.py $B $s 2>/dev/null > $L/hubcore_stage_$s.raw; mrc=$?
        grep -v "^  connect" $L/hubcore_stage_$s.raw > $L/hubcore_stage_$s.log; rm -f $L/hubcore_stage_$s.raw
        if [ $mrc = 0 ]; then $PY $T/stage_cache.py store $B $key $L/hubcore_stage_$s.log; else echo "stage $s: maze_route.py exit $mrc"; rc=1; fi
    fi
    [ -z "$HUBCORE_STAGE_TIMES" ] || echo "$s $(awk '/^real/{r=$2} /^user/{u=$2} END{print r, u}' $L/hubcore_stage_time.txt) $($PY $T/board_hash.py $B 2>/dev/null | cut -d' ' -f1)" >> $HUBCORE_STAGE_TIMES
    cat $L/hubcore_stage_$s.log
    grep -q " 0 failed" $L/hubcore_stage_$s.log || rc=1
done
# ROUTE_GATES=0: stages only (variants.sh routes the locked stages once this way, for every variant's cache hit)
[ "$ROUTE_GATES" != 0 ] || exit $rc
$PY $T/routing_debt.py $B --json $L/hubcore_debt.json 2>/dev/null || rc=1
$PY $T/tile_rule_check.py $B FC_V3.2_Hub_Core/tiles 2>/dev/null > $L/hubcore_rules.log || rc=1
grep -E "^FAIL|^tile rule" $L/hubcore_rules.log
$PY $T/rf_feed_check.py $B 2>/dev/null > $L/hubcore_rf.log || rc=1
grep -E "^FAIL|^rf feed" $L/hubcore_rf.log
$PY $T/layer_plan.py $B --check 2>/dev/null > $L/hubcore_l5.log || rc=1
grep "^L5" $L/hubcore_l5.log
# no L5 pour necked between its source and a heavy load: the minimum cut of copper, mm (stage 5 review 3, M1)
$PY $T/l5_leg_check.py $B --list 2>/dev/null > $L/hubcore_l5leg.log || rc=1
grep -E "^FAIL|^L5 leg [A-Z_0-9]*:|^L5 leg check" $L/hubcore_l5leg.log
# no track of another net over or under a slot of merged antipads in L2, L4 or an L5 pour (stage 5 review 2, X3)
$PY $T/plane_slot_check.py $B 2>/dev/null > $L/hubcore_slots.log || rc=1
grep -E "^FAIL|^WARN|^plane slot" $L/hubcore_slots.log
# the signal buses (buses.py), once their stage has run: every net whole (the ones buses.LEFT_OPEN names excepted) and
# within its via limit, no clock beside another bus's net for more than 5 mm
case " $(echo $STAGES) " in *" mcubus "*)
    $PY $T/bus_report.py $B --check 2>/dev/null > $L/hubcore_bus.log || rc=1
    grep -E "^FAIL|^bus " $L/hubcore_bus.log
    # the MCU's fan-out (recipes.MCU_FAN): every escape via where it was drawn, a ground-plane web between it and its
    # neighbours, and no signal pin left bare
    $PY $T/fanout_report.py $B --check 2>/dev/null > $L/hubcore_fanout.log || rc=1
    grep -E "^FAIL|^fan-out|^USB pair" $L/hubcore_fanout.log;;
esac
# the routed board still prints no reference designator and still has its labels
$PY $T/silk.py $B --check 2>/dev/null > $L/hubcore_silkcheck.log || rc=1
grep -E "^FAIL|^silk check" $L/hubcore_silkcheck.log
exit $rc
