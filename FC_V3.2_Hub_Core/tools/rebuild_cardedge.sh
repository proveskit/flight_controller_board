#!/bin/sh
# rebuild_cardedge.sh <heritage.kicad_pcb>: netlist -> board with notched tongues -> card-edge placement
set -e
# logs and scratch files of this run go to one folder: the caller's HUBCORE_LOGDIR (export it so the rebuild and the
# route of one build share it; no spaces in the path), or a fresh folder per invocation, named on stderr
[ -n "$HUBCORE_LOGDIR" ] || { HUBCORE_LOGDIR=$(mktemp -d "${TMPDIR:-/tmp}/hubcore.XXXXXX") && echo "logs: $HUBCORE_LOGDIR" >&2; }
mkdir -p "$HUBCORE_LOGDIR" || exit 1
export HUBCORE_LOGDIR
L=$HUBCORE_LOGDIR
export PYTHONHASHSEED=0      # set and dict-of-set iteration order is otherwise random per run: same inputs, different board
K=${KV:-$HOME/hub-core-evidence/tools/scripts/kv.py}
PY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
T=$(dirname "$0")
# every gate failure prints a line that starts with FAIL (gate_lib.sh: fail, record, gate), and so does a step that
# stops the run under set -e: the run ends on the count of its FAIL lines, and a run that fails has one at least
. $T/gate_lib.sh
step=start
trap 'rc=$?; [ $rc = 0 ] || [ -s "$FAILS" ] || fail "rebuild_cardedge.sh: exited $rc without a FAIL line (step: $step)"; echo "rebuild_cardedge.sh: $(grep -c "" "$FAILS") FAIL lines, exit $rc ($FAILS)"; exit $rc' EXIT
export KV_EVIDENCE_ROOT=$HOME/hub-core-evidence/runs CARDEDGE=1 CARD_SLOT=${CARD_SLOT:-HSEC8}
step="kv.py stage and netlist"
R=$(python3 $K stage FC_V3.2_Hub_Core); python3 $K netlist $R >/dev/null; echo $R > $HOME/hub-core-evidence/latest_run
$PY $T/build_board.py FC_V3.2_Hub_Core $R/netlist.xml "$1" > $L/hubcore_build.log 2>&1 || { grep "^FAIL" $L/hubcore_build.log; record $L/hubcore_build.log; fail "build_board.py ($L/hubcore_build.log)"; exit 1; }
grep -E "^(cloned|courtyard)" $L/hubcore_build.log
# no courtyard KiCad can build two ways (a courtyard box that differs by nanometres between processes moves the part
# the placer sets by it): build_board.py closed them, this is the gate on the board as written
gate "courtyards (courtyard_check.py)" $L/hubcore_courtyard.log "^courtyard check" $PY $T/courtyard_check.py FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb || exit 1
step="gen_tiles.py"
$PY $T/gen_tiles.py FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb $R/netlist.xml FC_V3.2_Hub_Core/tiles 2>/dev/null > $L/hubcore_tiles.log
$PY $T/place_cardedge.py FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb $R/netlist.xml > $L/hubcore_place.log 2>&1 || true
grep -E "^(overflow|top|FIXED|NO |valley|tiles|refine)" $L/hubcore_place.log || true
# placement is whole or the build stops here: every tile and fixed part placed, nothing handed to the block filler,
# nothing overflowing (a placer that died leaves none of these lines and fails the same way)
bad=""
grep -q "^NO ROOM" $L/hubcore_place.log && bad="$bad; $(grep -c "^NO ROOM" $L/hubcore_place.log) NO ROOM"
grep -q "^tiles placed [0-9]*, parts left to the block filler 0:" $L/hubcore_place.log || bad="$bad; parts left to the block filler"
grep -q "^overflow 0:" $L/hubcore_place.log || bad="$bad; overflow not 0"
[ -z "$bad" ] || { fail "placement${bad#;} ($L/hubcore_place.log)"; exit 1; }
# (cluster_satellites.py is superseded: every support part now has its place in a subsystem tile)
# critical short nets only (switch nodes, bootstrap, capacitor-to-pin stubs), 45-degree, clearance-checked
step="route_critical.py"
$PY $T/route_critical.py FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb $R/netlist.xml 2>/dev/null | tee $L/hubcore_route.log
# locked reference copper of the power tiles (recipes.py): laid before anything else is routed
$PY $T/route_recipes.py FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb 2>/dev/null > $L/hubcore_recipes.log || true
cat $L/hubcore_recipes.log
grep -q "^reference copper: .*; 0 drawing errors$" $L/hubcore_recipes.log || { record $L/hubcore_recipes.log; fail "reference copper: drawing errors, or route_recipes.py did not finish ($L/hubcore_recipes.log)"; exit 1; }
# footprints are final: references off the silk and onto Fab, functional labels on (tiles.SILK_LABELS)
$PY $T/silk.py FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb 2>/dev/null > $L/hubcore_silk.log || { grep "^FAIL" $L/hubcore_silk.log; record $L/hubcore_silk.log; fail "silk.py ($L/hubcore_silk.log)"; exit 1; }
grep "^silk: " $L/hubcore_silk.log
step="stackup.py"
python3 $T/stackup.py FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb
gate "L5 pours (layer_plan.py)" $L/hubcore_layer_plan.log . $PY $T/layer_plan.py FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb || L5_BAD=1
step="kv.py stage and drc"
# waive only the allowed through-hole-over-cradle overlaps (thermal vias, J12 relief, valley reliefs)
D=$(python3 $K stage FC_V3.2_Hub_Core); python3 $K drc $D >/dev/null
# the list of valley parts travels with the board (tiles/valley_relief.txt): route.sh writes the exclusions again from
# the same rule on the routed board, and the project file fits the board of its own build only
sed -n "s/^valley relief: //p" $L/hubcore_place.log > FC_V3.2_Hub_Core/tiles/valley_relief.txt
$PY $T/cradle_exclusions.py FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb $D/drc.json $(cat FC_V3.2_Hub_Core/tiles/valley_relief.txt) 2>/dev/null || { fail "cradle exclusions: cradle_exclusions.py exited $? ($D/drc.json)"; exit 1; }
# every hand-serviced part reachable (tiles.ACCESS); a failure fails the build
gate "access (access_check.py)" $L/hubcore_access.log "^access check" $PY $T/access_check.py FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb || exit 1
# every cited datasheet layout rule held on the board, and no part parked off the board
gate "tile rules (tile_rule_check.py)" $L/hubcore_rules.log "^tile rule" $PY $T/tile_rule_check.py FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb FC_V3.2_Hub_Core/tiles || exit 1
# no reference designator on silk, a Fab reference on every part, every user-serviced part labelled
gate "silk (silk.py --check)" $L/hubcore_silkcheck.log "^silk check" $PY $T/silk.py FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb --check || exit 1
# RF feeds: coplanar gap, via fence, clear corridor, solid L2 (measured)
gate "RF feeds (rf_feed_check.py)" $L/hubcore_rf.log . $PY $T/rf_feed_check.py FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb || exit 1
# BOM: every capacitor rated at 1.5 x its node voltage or more (ratings read from the JLC part pages)
gate "BOM capacitor ratings (bom_cap_check.py)" $L/hubcore_bom.log "" $PY $T/bom_cap_check.py FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb FC_V3.2_Hub_Core/jlcpcb/project.db || { tail -1 $L/hubcore_bom.log; exit 1; }
tail -1 $L/hubcore_bom.log
# watchdog: every part's LCSC number, value and nets equal the set whose timing was verified (watchdog_pins.json)
step="kicad-cli sch export netlist"
/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli sch export netlist -o $L/hubcore_wd.net FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_sch >/dev/null 2>&1
gate "watchdog parts (watchdog_timing.py --check-pins)" $L/hubcore_wd.log "" python3 $T/watchdog_timing.py $L/hubcore_wd.net FC_V3.2_Hub_Core/jlcpcb/project.db $T/watchdog_parts.json --check-pins $T/watchdog_pins.json || { tail -1 $L/hubcore_wd.log; exit 1; }
tail -1 $L/hubcore_wd.log
# every L5 net in one piece holding all of its plane vias
[ -z "$L5_BAD" ] || { fail "L5 pours: not whole ($L/hubcore_layer_plan.log)"; exit 1; }
# every part stands where the placement on record has it, to the nanometre (tiles/placement.tsv); a placement that is
# meant to differ is built with HUBCORE_PLACEMENT=new (the gate prints that it is OFF) and put on record with
# placement_check.py --write; a check that crashed fails with or without it (placement_gate.sh)
gate "placement (placement_gate.sh)" $L/hubcore_placement_gate.log . sh $T/placement_gate.sh FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb $L || exit 1
step="route_state.py write"
# on record: this board holds no routing stage yet (route_state.py; route.sh adds each stage it runs)
python3 $T/route_state.py write FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb
