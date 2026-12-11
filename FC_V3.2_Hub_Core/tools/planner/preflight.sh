#!/bin/sh
# preflight.sh <name> <net,net,...|->: the check before a build, not a build (run s10a's preflight3.sh, brought into the tree in run s10b; review V,
# V6). On a COPY of the committed board pair of this worktree: the plan-laid copper of the reviewed nets the plan lays again (the list; - for none)
# comes off (dropblobs.py, from $PLANNER_WORK/base0/blobs.json, so mkbase.sh must have run on the committed board), the recipe passes of the
# worktree's tools lay the plan (route_recipes.py --i2c, then --sw), then the gates that read copper run as route.sh runs them, and KiCad's DRC
# gives its first report (before the build's exclusions). It finds table needs (buses.py groups, SW_OPEN) and gate failures in about 2 minutes,
# where the build takes 7. Output in $PLANNER_WORK/pre/<name>/; the last line is PREFLIGHT PASS or FAIL. Run it through build_locked.sh (DRC).
. "$(dirname "$0")/env.sh"; R=$(git -C "$P" rev-parse --show-toplevel) || exit 1; cd "$R" || exit 1
n=$1; nets=$2; [ "$nets" = - ] && nets=; D=$PLANNER_WORK/pre/$n; L=$D/logs; mkdir -p "$L"; T=FC_V3.2_Hub_Core/tools; B=$D/FC_V3.2_Hub_Core.kicad_pcb
for e in kicad_pcb kicad_pro; do git show HEAD:FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.$e > $D/FC_V3.2_Hub_Core.$e; done; cp FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_dru $D/      # the rules of the working tree
echo "start $(date -u +%H:%M:%SZ); head $(git rev-parse --short HEAD); hash before $($KP $T/board_hash.py $B 2>/dev/null | cut -d' ' -f1)"
$KP $P/dropblobs.py $B "$PLANNER_WORK/base0/blobs.json" "$nets" 2>&1 | grep "^dropblobs" || { echo "dropblobs.py failed"; echo "PREFLIGHT FAIL"; exit 1; }
F=0
$KP $T/route_recipes.py $B --i2c > $L/recipes_i2c.log 2>&1 || F=$((F + 1)); echo "i2c pass: $(grep '^reference copper' $L/recipes_i2c.log | tr '\n' ' ' | cut -c1-200)"; grep "^FAIL" $L/recipes_i2c.log | head -5
$KP $T/route_recipes.py $B --sw > $L/recipes_sw.log 2>&1 || F=$((F + 1)); echo "sw pass: $(grep '^switch control pass\|^reference copper' $L/recipes_sw.log | tr '\n' ' ' | cut -c1-200)"; grep "^FAIL" $L/recipes_sw.log | head -5
echo "hash after $($KP $T/board_hash.py $B 2>/dev/null | cut -d' ' -f1)"
g() { name=$1; shift; "$@" > $L/$name.log 2> $L/$name.err; r=$?; k=$(grep -c '^FAIL' $L/$name.log); [ $r = 0 ] || [ $k != 0 ] || k=1; F=$((F + k)); echo "$name rc $r: $k FAIL; $(tail -1 $L/$name.log | cut -c1-160)"; grep '^FAIL' $L/$name.log | cut -c1-300 | head -6; }
g debt $KP $T/routing_debt.py $B --json $L/debt.json
g rules $KP $T/tile_rule_check.py $B FC_V3.2_Hub_Core/tiles
g rf $KP $T/rf_feed_check.py $B
g l5 $KP $T/layer_plan.py $B --check
g l5leg $KP $T/l5_leg_check.py $B --list
g slots $KP $T/plane_slot_check.py $B
g bus $KP $T/bus_report.py $B --check
g fanout $KP $T/fanout_report.py $B --check
g access $KP $T/access_check.py $B
g crystal $KP $T/crystal_keepout_check.py $B
g holegap $KP $T/hole_gap_check.py $B
g escape sh $T/escape_gate.sh $B $L "?"
mkdir -p $L/drc; for e in kicad_pcb kicad_pro kicad_dru; do cp $D/FC_V3.2_Hub_Core.$e $L/drc/board.$e; done
/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli pcb drc --severity-all --all-track-errors --format json -o $L/drc/drc_first.json $L/drc/board.kicad_pcb > $L/drc/drc_first.log 2>&1
$KP - $L/drc/drc_first.json <<'PYEOF'
import json, sys, collections
d = json.load(open(sys.argv[1])); c = collections.Counter((v["type"], v["severity"]) for v in d.get("violations", [])); print("DRC first report (before the build's exclusions):", dict(c), "unconnected", len(d.get("unconnected_items", [])))
for v in d.get("violations", []):
    if v["type"] in ("clearance", "shorting_items", "tracks_crossing", "hole_clearance"): print("  ", v["type"], v["description"][:80], [(round(i["pos"]["x"], 2), round(i["pos"]["y"], 2)) for i in v["items"]][:2])
PYEOF
echo "end $(date -u +%H:%M:%SZ); $F FAIL lines and failed passes (the DRC report is read by eye: its exclusions are the build's)"; [ $F = 0 ] && echo "PREFLIGHT PASS" || echo "PREFLIGHT FAIL"
