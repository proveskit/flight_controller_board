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
# every gate failure prints a line that starts with FAIL, and the run ends on their count (gate_lib.sh: fail, record,
# gate; a gate that exits non-zero without a FAIL line gets one there). A run that fails has one FAIL line at least
. $T/gate_lib.sh
finish() {
    n=$(grep -c "" "$FAILS")
    [ $rc = 0 ] || [ "$n" != 0 ] || { fail "route.sh: exited $rc without a FAIL line"; n=1; }
    echo "route.sh: $n FAIL lines, exit $rc ($FAILS)"
    exit $rc
}
stop() { fail "$*"; rc=1; finish; }
export PYTHONHASHSEED=0      # set and dict-of-set iteration order is otherwise random per run: same inputs, different board
# the Rust libraries, built from the source as it stands (nothing to do when they are). A library that is missing or
# old would leave the Python paint or search without a word: the run stops unless MAZE_PAINT=0 / MAZE_RUST=0 ask for that
sh $T/build_maze_rs.sh > $L/hubcore_build_rs.log 2>&1 || echo "build_maze_rs.sh failed ($L/hubcore_build_rs.log)"
gate "Rust libraries (rs_lib.py check)" $L/hubcore_rs_lib.log . python3 $T/rs_lib.py check || { rc=1; finish; }
gate "narrow_gate selftest" $L/hubcore_narrow_selftest.log "^narrow_gate selftest: [0-9]" python3 $T/narrow_gate.py --selftest || { rc=1; finish; }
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
        gate "late reference copper (route_recipes.py --late)" $L/hubcore_recipes_late.log . $PY $T/route_recipes.py $B --late || rc=1
        # the late pass draws on the board: on record as a stage of its own, so the board's record stays its own
        case " $state " in *" ? "*) ;; *) state="$state late"; python3 $T/route_state.py write $B $state;; esac
        grep -q "^reference copper, late pass: .*; 0 drawing errors$" $L/hubcore_recipes_late.log || { fail "late reference copper ($L/hubcore_recipes_late.log)"; rc=1; }
        continue
    fi
    if [ "$s" = i2c ]; then
        # drawn after every stage that searches: no earlier copper moves for it. A board that holds the pass already
        # gets nothing new (an item that is on the board is not laid again)
        gate "I2C reference copper (route_recipes.py --i2c)" $L/hubcore_recipes_i2c.log . $PY $T/route_recipes.py $B --i2c || rc=1
        case " $state " in *" ? "*|*" i2c "*) ;; *) state="$state i2c"; python3 $T/route_state.py write $B $state;; esac
        grep -q "^reference copper, I2C pass: .*; 0 drawing errors$" $L/hubcore_recipes_i2c.log || { fail "I2C reference copper ($L/hubcore_recipes_i2c.log)"; rc=1; }
        continue
    fi
    if [ "$s" = sketch ]; then
        # the hand sketch (sketch_import.py -> recipes_sketch.py) was drawn on the board as mcubus leaves it: laid after
        # every stage that searches, so no earlier copper moves for it, and locked, so a later stage routes round it.
        # Without a recipe the pass does not touch the board and its record stays as it is
        gate "sketch reference copper (route_recipes.py --sketch)" $L/hubcore_recipes_sketch.log . $PY $T/route_recipes.py $B --sketch || rc=1
        if ! grep -q "^sketch pass: nothing to lay" $L/hubcore_recipes_sketch.log; then
            case " $state " in *" ? "*|*" sketch "*) ;; *) state="$state sketch"; python3 $T/route_state.py write $B $state;; esac
        fi
        grep -q "^reference copper, sketch pass: .*; 0 drawing errors$" $L/hubcore_recipes_sketch.log || { fail "sketch reference copper ($L/hubcore_recipes_sketch.log)"; rc=1; }
        continue
    fi
    if [ "$s" = sw ]; then
        # the switch control and fault lines (recipes_sw.py), planned on the board as the I2C pass leaves it: laid
        # after it and after the sketch pass, group by group, so no earlier copper moves for them
        gate "switch control reference copper (route_recipes.py --sw)" $L/hubcore_recipes_sw.log . $PY $T/route_recipes.py $B --sw || rc=1
        case " $state " in *" ? "*|*" sw "*) ;; *) state="$state sw"; python3 $T/route_state.py write $B $state;; esac
        grep -q "^reference copper, switch control pass: .*; 0 drawing errors$" $L/hubcore_recipes_sw.log || { fail "switch control reference copper ($L/hubcore_recipes_sw.log)"; rc=1; }
        continue
    fi
    if [ "$s" = bulk ] || [ "$s" = drops ] || [ "$s" = mcubus ]; then
        gate "$s stage entry (routing_debt.py --require)" $L/hubcore_require_$s.log "^required nets" $PY $T/routing_debt.py $B --require "$BULK_NEEDS" || stop "$s stage refused: power outputs and solar nets first"
    fi
    case $s in pack|outputs|feeds) if [ -z "$first_net" ]; then
        first_net=1
        # the board as the locked stages left it, kept for tile_shift_test.py and variants.sh: only a board on record
        # with no net stage is one (route.sh feeds alone starts from a board that holds pack and outputs)
        if net_copper; then echo "route.sh: $L/hubcore_locked.* left as it is: this board holds net-stage copper, or its stages are not on record ($state)"
        else python3 $T/route_state.py keep $B $L || stop "route_state.py keep: the board the locked stages left was not kept"; fi
        # a variant that moves a tile (variant.py, shift=TILE:x) moves it here, once, on the board the net stages start
        # from. On record as a stage of its own: asked for again on the board that has it, nothing moves; on a board
        # with net-stage copper the move would leave that copper behind, and is refused
        shift=$($PY $T/variant.py shift "$MAZE_VARIANT") || stop "variant: variant.py cannot read MAZE_VARIANT=$MAZE_VARIANT"
        if [ -n "$shift" ]; then
            tag="shift=$(echo $shift | tr ' ' ':')"
            case " $state " in
            *" $tag "*) echo "variant: $tag is on this board already";;
            *" shift="*) stop "variant: $tag refused: this board holds another shift ($state)";;
            *) if net_copper; then stop "variant: $tag refused: this board holds net-stage copper, or its stages are not on record ($state)"; fi
               $PY $T/tile_shift_test.py --shift $B $L/hubcore_shifted.kicad_pcb $shift 2>/dev/null > $L/hubcore_shift.log || stop "variant: $tag failed: $(tail -1 $L/hubcore_shift.log)"
               cp $L/hubcore_shifted.kicad_pcb $B && echo "variant: $(tail -1 $L/hubcore_shift.log) ($shift)" || stop "variant: $tag: the shifted board was not copied over $B"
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
    key=$($PY $T/stage_cache.py key $B $s) || stop "stage $s: no cache key (stage_cache.py key)"
    inputs=${key#* }; key=${key%% *}      # inputs: the hash of the router's rows and the hash of the board's rows
    mrc=0
    if $TM $PY $T/stage_cache.py restore $B $key $L/hubcore_stage_$s.log; then
        echo "stage $s: from the stage cache ($key)"
    else
        $TM $PY $T/maze_route.py $B $s 2>$L/hubcore_stage_$s.err > $L/hubcore_stage_$s.raw; mrc=$?
        grep -v "^  connect" $L/hubcore_stage_$s.raw > $L/hubcore_stage_$s.log; rm -f $L/hubcore_stage_$s.raw
        if [ $mrc = 0 ]; then $PY $T/stage_cache.py store $B $key $L/hubcore_stage_$s.log $inputs; else fail "stage $s: maze_route.py exit $mrc: $(tail -1 $L/hubcore_stage_$s.err)"; rc=1; fi
    fi
    # on record beside the board; after a stage that stopped, the board's stages are not known any more
    if [ $mrc = 0 ]; then state="$state $s"; else state="?"; fi
    case " $state " in *" ? "*) rm -f ${B%.kicad_pcb}.route_state;; *) python3 $T/route_state.py write $B $state;; esac
    [ -z "$HUBCORE_STAGE_TIMES" ] || echo "$s $(awk '/^real/{r=$2} /^user/{u=$2} END{print r, u}' $L/hubcore_stage_time.txt) $($PY $T/board_hash.py $B 2>/dev/null | cut -d' ' -f1)" >> $HUBCORE_STAGE_TIMES
    cat $L/hubcore_stage_$s.log
    record $L/hubcore_stage_$s.log
    grep -q " 0 failed" $L/hubcore_stage_$s.log || { grep -q "^FAIL" $L/hubcore_stage_$s.log || fail "stage $s: no '0 failed' line in its log ($L/hubcore_stage_$s.log)"; rc=1; }
    # NARROW and THIN are gates, on a cache hit too (the log comes back with the board)
    gate "narrow gate, stage $s (narrow_gate.py)" $L/hubcore_narrow_$s.log . python3 $T/narrow_gate.py $L/hubcore_stage_$s.log || rc=1
done
# ROUTE_GATES=0: stages only (variants.sh routes the locked stages once this way, for every variant's cache hit)
[ "$ROUTE_GATES" != 0 ] || finish
gate "routing debt and angle gate (routing_debt.py)" $L/hubcore_debt.log . $PY $T/routing_debt.py $B --json $L/hubcore_debt.json || rc=1
gate "tile rules (tile_rule_check.py)" $L/hubcore_rules.log "^tile rule" $PY $T/tile_rule_check.py $B FC_V3.2_Hub_Core/tiles || rc=1
gate "RF feeds (rf_feed_check.py)" $L/hubcore_rf.log "^rf feed" $PY $T/rf_feed_check.py $B || rc=1
gate "L5 pours (layer_plan.py --check)" $L/hubcore_l5.log "^L5" $PY $T/layer_plan.py $B --check || rc=1
# no L5 pour necked between its source and a heavy load: the minimum cut of copper, mm (stage 5 review 3, M1)
gate "L5 legs (l5_leg_check.py)" $L/hubcore_l5leg.log "^L5 leg [A-Z_0-9]*:|^L5 leg check" $PY $T/l5_leg_check.py $B --list || rc=1
# no track of another net over or under a slot of merged antipads in L2, L4 or an L5 pour (stage 5 review 2, X3)
gate "plane slots (plane_slot_check.py)" $L/hubcore_slots.log "^WARN|^plane slot" $PY $T/plane_slot_check.py $B || rc=1
# the signal buses (buses.py), once their stage has run: every net whole (the ones buses.LEFT_OPEN names excepted) and
# within its via limit, no clock beside another bus's net for more than 5 mm
case " $(echo $STAGES) " in *" mcubus "*)
    gate "buses (bus_report.py --check)" $L/hubcore_bus.log "^bus " $PY $T/bus_report.py $B --check || rc=1
    # the MCU's fan-out (recipes.MCU_FAN): every escape via where it was drawn, a ground-plane web between it and its
    # neighbours, and no signal pin left bare
    gate "MCU fan-out (fanout_report.py --check)" $L/hubcore_fanout.log "^fan-out|^USB pair" $PY $T/fanout_report.py $B --check || rc=1;;
esac
# the routed board still prints no reference designator and still has its labels
gate "silk (silk.py --check)" $L/hubcore_silkcheck.log "^silk check" $PY $T/silk.py $B --check || rc=1
# parts moved after placement (tiles.LATE_MOVE) stand where the placement-time gates would have let them, and the
# hand-serviced parts are still reachable with those parts where they ended
gate "late moves (late_move_check.py)" $L/hubcore_latemove.log "^late move" $PY $T/late_move_check.py $B || rc=1
gate "access (access_check.py)" $L/hubcore_access_routed.log "^access check" $PY $T/access_check.py $B || rc=1
# no copper of another net inside the crystals' and their load capacitors' keep-out, whoever laid it (buses.CRYSTAL_WAIVER)
GATE_W=200
gate "crystal keep-out (crystal_keepout_check.py)" $L/hubcore_crystal.log "^crystal keep-out" $PY $T/crystal_keepout_check.py $B || rc=1
# every drilled hole against every other, slots too: KiCad's hole-to-hole test reads round holes only (hole_gap_check.py)
gate "hole gaps (hole_gap_check.py)" $L/hubcore_holegap.log "^hole gap check" $PY $T/hole_gap_check.py $B || rc=1
GATE_W=
# no pad of a net that still has an open connection is walled in by the copper laid so far (the escape flood of the
# stage 5 review as a gate: escape_gate.sh; the first I2C lay closed five pads in and nothing saw it)
gate "escape, via keep-clear and FIRE keep-out (escape_gate.sh)" $L/hubcore_escape_gate.log . sh $T/escape_gate.sh $B $L "$state" || rc=1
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
    fail "cradle exclusions: not written ($VALLEY missing: run rebuild_cardedge.sh; or no usable first DRC report, $L/hubcore_drc/drc_first.log)"; rc=1
fi
cp ${B%.kicad_pcb}.kicad_pro $L/hubcore_drc/board.kicad_pro
$KDRC -o $L/hubcore_drc/drc.json $L/hubcore_drc/board.kicad_pcb > $L/hubcore_drc/drc.log 2>&1
gate "DRC (drc_gate.py)" $L/hubcore_drc_gate.log . python3 $T/drc_gate.py $L/hubcore_drc/drc.json || rc=1
gate "exclusion pairing (exclusion_pairs.py)" $L/hubcore_pairs.log . python3 $T/exclusion_pairs.py $B || rc=1
finish
