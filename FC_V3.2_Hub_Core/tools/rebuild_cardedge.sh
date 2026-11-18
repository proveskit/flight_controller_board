#!/bin/sh
# rebuild_cardedge.sh <heritage.kicad_pcb>: netlist -> board with notched tongues -> card-edge placement
set -e
K=/private/tmp/claude-501/-Users-ossf-1-GitHut/792b78b7-2a7b-57ec-9911-68e8cf1eb262/scratchpad/verify/.claude/skills/verify/scripts/kv.py
PY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
T=$(dirname "$0")
export KV_EVIDENCE_ROOT=$HOME/hub-core-evidence/runs CARDEDGE=1 CARD_SLOT=${CARD_SLOT:-AVX9159}
R=$(python3 $K stage FC_V3.2_Hub_Core); python3 $K netlist $R >/dev/null; echo $R > $HOME/hub-core-evidence/latest_run
$PY $T/build_board.py FC_V3.2_Hub_Core $R/netlist.xml "$1" 2>&1 | grep -E "^cloned"
$PY $T/place_cardedge.py FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb $R/netlist.xml > /tmp/hubcore_place.log 2>&1 || true
grep -E "^(overflow|top|FIXED|NO |valley)" /tmp/hubcore_place.log
$PY $T/cluster_satellites.py FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb $R/netlist.xml 2>/dev/null > /tmp/hubcore_satellites.log || true
python3 $T/stackup.py FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb
# waive only the allowed through-hole-over-cradle overlaps (thermal vias, J12 relief, valley reliefs)
D=$(python3 $K stage FC_V3.2_Hub_Core); python3 $K drc $D >/dev/null
VALLEY=$(sed -n "s/^valley relief: //p" /tmp/hubcore_place.log)
python3 $T/cradle_exclusions.py FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pro $D/drc.json $VALLEY
