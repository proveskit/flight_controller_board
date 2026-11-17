#!/bin/sh
# rebuild.sh: netlist -> board -> placement for FC_V3.2_Hub_Core (run from the worktree root)
set -e
K=/private/tmp/claude-501/-Users-ossf-1-GitHut/792b78b7-2a7b-57ec-9911-68e8cf1eb262/scratchpad/verify/.claude/skills/verify/scripts/kv.py
PY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
T=$(dirname "$0")
export KV_EVIDENCE_ROOT=$HOME/hub-core-evidence/runs
R=$(python3 $K stage FC_V3.2_Hub_Core); python3 $K netlist $R >/dev/null; echo $R > $HOME/hub-core-evidence/latest_run
$PY $T/build_board.py FC_V3.2_Hub_Core $R/netlist.xml "$1" 2>&1 | grep -E "^cloned"
$PY $T/place.py FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb $R/netlist.xml 2>&1 | grep -E "^(overflow|top|FIXED)"
python3 $T/stackup.py FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb
