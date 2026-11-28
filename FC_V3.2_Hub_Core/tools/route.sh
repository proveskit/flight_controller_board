#!/bin/sh
# route.sh [stage ...]: run the scripted routing stages on the placed board (after rebuild_cardedge.sh), then the gates
# that read copper. Stages run in the order given (default: power). The full build is
#   power mcu radio sensors outputs feeds drops mcubus
# (tile stages, the locked net stages pack / outputs / feeds, then the bulk-signal stages of stage 6: drops = GND and
# plane-net drops and the RTC backup link, mcubus = the buses at the MCU, from the escape vias of its drawn fan-out;
# the drawn I2C buses follow mcubus by themselves: route_recipes.py --i2c (the mux fan-out, then the plan), and then
# the owner's hand-sketched I2C copper: route_recipes.py --sketch, a no-op without tools/recipes_sketch.py, and then the
# switch control and fault lines: route_recipes.py --sw, recipes_sw.py, planned on the board with the I2C copper). Exits 1 when a
# stage leaves a connection it should have made, a net stage lays a connection NARROW or THIN that narrow_gate.py does
# not list as accepted, a MAZE_RUST=2 stage finds a search that differs, the board has a DRC error that its project file
# does not exclude by rule (cradle_exclusions.py, drc_gate.py, exclusion_pairs.py), or a gate fails. The scorecard is written to hubcore_debt.json in the run's log folder.
# The net stages (pack, outputs, feeds, drops, mcubus) search in Rust (tools/maze_rs) and every stage paints in Rust
# (tools/paint_rs); build_maze_rs.sh builds both offline and this script calls it. Each stage log names the engines it
# ran; MAZE_RUST=0 runs the Python search, which lays the same board about 2.5 times slower, MAZE_PAINT=0 the Python paint.
# The stage cache is off unless HUBCORE_STAGE_CACHE names a directory; the committed board never comes from it.
# MAZE_VARIANT=<spec> routes the net stages as that variant (variant.py); without it, the committed board.
# The stages a board holds are on record beside it (route_state.py). The board as the locked stages left it is kept in
# $L/hubcore_locked.* from a board on record with no net stage, and a variant's tile is moved on such a board only.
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
export PYTHONHASHSEED=0      # set and dict-of-set iteration order is otherwise random per run: same inputs, different board
# the Rust libraries, built from the source as it stands (nothing to do when they are). A library that is missing or
# old would leave the Python paint or search without a word: the run stops unless MAZE_PAINT=0 / MAZE_RUST=0 ask for that
sh $T/build_maze_rs.sh > $L/hubcore_build_rs.log 2>&1 || echo "build_maze_rs.sh failed ($L/hubcore_build_rs.log)"
python3 $T/rs_lib.py check || exit 1
python3 $T/narrow_gate.py --selftest > $L/hubcore_narrow_selftest.log || { cat $L/hubcore_narrow_selftest.log; exit 1; }
state=$(python3 $T/route_state.py read $B) || state="?"
net_copper() { case " $state " in *" ? "*|*" pack "*|*" outputs "*|*" feeds "*|*" late "*|*" drops "*|*" mcubus "*|*" i2c "*|*" sketch "*|*" sw "*) return 0;; esac; return 1; }
# entry gate of the bulk-signal stage: the high-current outputs, the battery entry and the solar nets are routed first
# (1.9-2 A on F.Cu or 1.5 mm and wider, three or more vias at Q38), and VSOLAR has its lanes before signals take L3
# and the pack and solar current loop is whole (stage 5 review B1)
BULK_NEEDS="DEPLOY1,DEPLOY2,Heater Output,PAYLOAD_BATT,ARM_RAIL,VBUSP,VSOLAR,VSOLAR_INH,V_SOLAR_SENSE"
BULK_NEEDS="$BULK_NEEDS,C11P,C12P,C13P,C14P,BM,VBATT_SENSE,PACK_LS,PROT_MID,INHIB_B,INHIB_MID,INHIB_MID2,SOL_M1,SOL_M2,B-,PACK-,PACK_RAW,Dir_Chrg_In"
# the pack stage (pack and solar current loop) always goes before outputs, whose copper would stand in its links
# and the buses drawn across those stages' trunks (tiles copper_late=) are laid before the first signal stage
# and the I2C buses, drawn on the board as the mcubus stage leaves it (recipes_i2c.py), are laid right after that stage
STAGES=$(for s in ${@:-power}; do [ "$s" = outputs ] && echo pack; if [ "$s" = drops ] || [ "$s" = mcubus ]; then [ -n "$late" ] || echo late; late=1; fi; echo $s; if [ "$s" = mcubus ]; then echo i2c; echo sketch; echo sw; fi; done)
for s in $STAGES; do
    if [ "$s" = late ]; then
        $PY $T/route_recipes.py $B --late 2>/dev/null > $L/hubcore_recipes_late.log || rc=1
        cat $L/hubcore_recipes_late.log
        # the late pass draws on the board: on record as a stage of its own, so the board's record stays its own
        case " $state " in *" ? "*) ;; *) state="$state late"; python3 $T/route_state.py write $B $state;; esac
        grep -q "^reference copper, late pass: .*; 0 drawing errors$" $L/hubcore_recipes_late.log || { echo "FAIL late reference copper ($L/hubcore_recipes_late.log)"; rc=1; }
        continue
    fi
    if [ "$s" = i2c ]; then
        # drawn after every stage that searches: no earlier copper moves for it. A board that holds the pass already
        # gets nothing new (an item that is on the board is not laid again)
        $PY $T/route_recipes.py $B --i2c 2>/dev/null > $L/hubcore_recipes_i2c.log || rc=1
        cat $L/hubcore_recipes_i2c.log
        case " $state " in *" ? "*|*" i2c "*) ;; *) state="$state i2c"; python3 $T/route_state.py write $B $state;; esac
        grep -q "^reference copper, I2C pass: .*; 0 drawing errors$" $L/hubcore_recipes_i2c.log || { echo "FAIL I2C reference copper ($L/hubcore_recipes_i2c.log)"; rc=1; }
        continue
    fi
    if [ "$s" = sketch ]; then
        # the hand sketch (sketch_import.py -> recipes_sketch.py) was drawn on the board as mcubus leaves it: laid after
        # every stage that searches, so no earlier copper moves for it, and locked, so a later stage routes round it.
        # Without a recipe the pass does not touch the board and its record stays as it is
        $PY $T/route_recipes.py $B --sketch 2>/dev/null > $L/hubcore_recipes_sketch.log || rc=1
        cat $L/hubcore_recipes_sketch.log
        if ! grep -q "^sketch pass: nothing to lay" $L/hubcore_recipes_sketch.log; then
            case " $state " in *" ? "*|*" sketch "*) ;; *) state="$state sketch"; python3 $T/route_state.py write $B $state;; esac
        fi
        grep -q "^reference copper, sketch pass: .*; 0 drawing errors$" $L/hubcore_recipes_sketch.log || { echo "FAIL sketch reference copper ($L/hubcore_recipes_sketch.log)"; rc=1; }
        continue
    fi
    if [ "$s" = sw ]; then
        # the switch control and fault lines (recipes_sw.py), planned on the board as the I2C pass leaves it: laid
        # after it and after the sketch pass, group by group, so no earlier copper moves for them
        $PY $T/route_recipes.py $B --sw 2>/dev/null > $L/hubcore_recipes_sw.log || rc=1
        cat $L/hubcore_recipes_sw.log
        case " $state " in *" ? "*|*" sw "*) ;; *) state="$state sw"; python3 $T/route_state.py write $B $state;; esac
        grep -q "^reference copper, switch control pass: .*; 0 drawing errors$" $L/hubcore_recipes_sw.log || { echo "FAIL switch control reference copper ($L/hubcore_recipes_sw.log)"; rc=1; }
        continue
    fi
    if [ "$s" = bulk ] || [ "$s" = drops ] || [ "$s" = mcubus ]; then
        $PY $T/routing_debt.py $B --require "$BULK_NEEDS" 2>/dev/null | grep "^required nets"
        $PY $T/routing_debt.py $B --require "$BULK_NEEDS" >/dev/null 2>&1 || { echo "$s stage refused: power outputs and solar nets first"; exit 1; }
    fi
    case $s in pack|outputs|feeds) if [ -z "$first_net" ]; then
        first_net=1
        # the board as the locked stages left it, kept for tile_shift_test.py and variants.sh: only a board on record
        # with no net stage is one (route.sh feeds alone starts from a board that holds pack and outputs)
        if net_copper; then echo "route.sh: $L/hubcore_locked.* left as it is: this board holds net-stage copper, or its stages are not on record ($state)"
        else python3 $T/route_state.py keep $B $L || exit 1; fi
        # a variant that moves a tile (variant.py, shift=TILE:x) moves it here, once, on the board the net stages start
        # from. On record as a stage of its own: asked for again on the board that has it, nothing moves; on a board
        # with net-stage copper the move would leave that copper behind, and is refused
        shift=$($PY $T/variant.py shift "$MAZE_VARIANT") || exit 1
        if [ -n "$shift" ]; then
            tag="shift=$(echo $shift | tr ' ' ':')"
            case " $state " in
            *" $tag "*) echo "variant: $tag is on this board already";;
            *" shift="*) echo "variant: $tag refused: this board holds another shift ($state)"; exit 1;;
            *) if net_copper; then echo "variant: $tag refused: this board holds net-stage copper, or its stages are not on record ($state)"; exit 1; fi
               $PY $T/tile_shift_test.py --shift $B $L/hubcore_shifted.kicad_pcb $shift 2>/dev/null > $L/hubcore_shift.log || { echo "variant: $tag failed: $(tail -1 $L/hubcore_shift.log)"; exit 1; }
               cp $L/hubcore_shifted.kicad_pcb $B && echo "variant: $(tail -1 $L/hubcore_shift.log) ($shift)" || exit 1
               state="$state $tag"; python3 $T/route_state.py write $B $state;;
            esac
        fi
    fi;; esac
    # a stage the board already holds is routed again on top of its own copper: it joins nothing (0 connections routed)
    # but the fill is drawn afresh, so the board is not the one the first run left
    case " $state " in *" $s "*) echo "stage $s: this board is on record as holding it already; routing it again lays no connection and refills the zones";; esac
    # HUBCORE_STAGE_TIMES=file: keep the board each stage started from and log "stage seconds cpu-seconds hash-after"
    TM=
    [ -z "$HUBCORE_STAGE_TIMES" ] || { cp $B $L/pre_$s.kicad_pcb; TM="/usr/bin/time -p -o $L/hubcore_stage_time.txt"; }
    # a stage whose inputs are all as they were when it last ran gets that run's board back (stage_cache.py), when
    # HUBCORE_STAGE_CACHE names a cache
    key=$($PY $T/stage_cache.py key $B $s) || { echo "stage $s: no cache key"; exit 1; }
    inputs=${key#* }; key=${key%% *}      # inputs: the hash of the router's rows and the hash of the board's rows
    mrc=0
    if $TM $PY $T/stage_cache.py restore $B $key $L/hubcore_stage_$s.log; then
        echo "stage $s: from the stage cache ($key)"
    else
        $TM $PY $T/maze_route.py $B $s 2>$L/hubcore_stage_$s.err > $L/hubcore_stage_$s.raw; mrc=$?
        grep -v "^  connect" $L/hubcore_stage_$s.raw > $L/hubcore_stage_$s.log; rm -f $L/hubcore_stage_$s.raw
        if [ $mrc = 0 ]; then $PY $T/stage_cache.py store $B $key $L/hubcore_stage_$s.log $inputs; else echo "stage $s: maze_route.py exit $mrc: $(tail -1 $L/hubcore_stage_$s.err)"; rc=1; fi
    fi
    # on record beside the board; after a stage that stopped, the board's stages are not known any more
    if [ $mrc = 0 ]; then state="$state $s"; else state="?"; fi
    case " $state " in *" ? "*) rm -f ${B%.kicad_pcb}.route_state;; *) python3 $T/route_state.py write $B $state;; esac
    [ -z "$HUBCORE_STAGE_TIMES" ] || echo "$s $(awk '/^real/{r=$2} /^user/{u=$2} END{print r, u}' $L/hubcore_stage_time.txt) $($PY $T/board_hash.py $B 2>/dev/null | cut -d' ' -f1)" >> $HUBCORE_STAGE_TIMES
    cat $L/hubcore_stage_$s.log
    grep -q " 0 failed" $L/hubcore_stage_$s.log || rc=1
    # NARROW and THIN are gates, on a cache hit too (the log comes back with the board)
    python3 $T/narrow_gate.py $L/hubcore_stage_$s.log || rc=1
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
# parts moved after placement (tiles.LATE_MOVE) stand where the placement-time gates would have let them, and the
# hand-serviced parts are still reachable with those parts where they ended
$PY $T/late_move_check.py $B 2>/dev/null > $L/hubcore_latemove.log || rc=1
grep -E "^FAIL|^late move" $L/hubcore_latemove.log
$PY $T/access_check.py $B 2>/dev/null > $L/hubcore_access_routed.log || rc=1
grep -E "^FAIL|^access check" $L/hubcore_access_routed.log
# no copper of another net inside the crystals' and their load capacitors' keep-out, whoever laid it (buses.CRYSTAL_WAIVER)
$PY $T/crystal_keepout_check.py $B 2>/dev/null > $L/hubcore_crystal.log || rc=1
grep -E "^FAIL|^crystal keep-out" $L/hubcore_crystal.log | cut -c1-200
# no pad of a net that still has an open connection is walled in by the copper laid so far (the escape flood of the
# stage 5 review as a gate: escape_gate.sh; the first I2C lay closed five pads in and nothing saw it)
sh $T/escape_gate.sh $B $L "$state" || rc=1
# DRC of the board as it stands, after the last copper change, on a copy (kicad-cli writes beside the board it reads).
# First the waiver: the project file's DRC exclusions are written by rule from a first report of this very board
# (cradle_exclusions.py; an exclusion names its items by UUID, so it fits this build's board only), into the project
# file that travels with the board. Then KiCad's own DRC with that project file: no error that is not excluded, no
# clearance, hole clearance, short or crossing at any severity (drc_gate.py; unconnected items are the debt gates').
# Last the pairing check on the pair in place: every exclusion names items of this board (exclusion_pairs.py).
KDRC="/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli pcb drc --severity-all --all-track-errors --format json"
rm -rf $L/hubcore_drc; mkdir -p $L/hubcore_drc
for e in kicad_pcb kicad_pro kicad_dru; do cp ${B%.kicad_pcb}.$e $L/hubcore_drc/board.$e; done
$KDRC -o $L/hubcore_drc/drc_first.json $L/hubcore_drc/board.kicad_pcb > $L/hubcore_drc/drc_first.log 2>&1
VALLEY=FC_V3.2_Hub_Core/tiles/valley_relief.txt      # the parts the placement set over a valley (rebuild_cardedge.sh)
if [ -f $VALLEY ] && $PY $T/cradle_exclusions.py $B $L/hubcore_drc/drc_first.json $(cat $VALLEY) 2>/dev/null > $L/hubcore_cradle.log; then
    cat $L/hubcore_cradle.log
    # the record beside the board names the project file by its hash
    case " $state " in *" ? "*) ;; *) python3 $T/route_state.py write $B $state;; esac
else
    echo "FAIL cradle exclusions: not written ($VALLEY missing: run rebuild_cardedge.sh; or no usable first DRC report, $L/hubcore_drc/drc_first.log)"; rc=1
fi
cp ${B%.kicad_pcb}.kicad_pro $L/hubcore_drc/board.kicad_pro
$KDRC -o $L/hubcore_drc/drc.json $L/hubcore_drc/board.kicad_pcb > $L/hubcore_drc/drc.log 2>&1
python3 $T/drc_gate.py $L/hubcore_drc/drc.json || rc=1
python3 $T/exclusion_pairs.py $B || rc=1
exit $rc
