#!/bin/sh
# gt.sh <tag> <build tag>: the full gates_test.py and planner_test.py on the tree of the s11b worktree, with the pre-feeds board and the built pair of
# that build. HUBCORE_PLANNER_PY is NOT set. Run through build_locked.sh.
S=$HOME/hub-core-evidence/scratch/s11b; cd $S/wt || exit 1
KP=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
unset HUBCORE_PLANNER_PY
echo "start $(date -u +%H:%M:%SZ) head $(git rev-parse --short HEAD) tree $(git write-tree); unstaged files: $(git diff --name-only | wc -l | tr -d ' ')"
$KP FC_V3.2_Hub_Core/tools/gates_test.py $S/pf_$2/pre_feeds.kicad_pcb $S/bpair_$2/FC_V3.2_Hub_Core.kicad_pcb 2>&1 | grep -v "^./src/common\|Debug: " > $S/logs/gt_$1.log
echo "$(grep '^gates_test:' $S/logs/gt_$1.log | cut -c1-300); FAIL lines $(grep -c '^FAIL' $S/logs/gt_$1.log)"
(cd FC_V3.2_Hub_Core/tools/planner && $HOME/hub-core-evidence/routing/stage5/review2/venv/bin/python3 -B planner_test.py > $S/logs/pt_$1.log 2>&1; echo "planner_test rc $?: $(tail -1 $S/logs/pt_$1.log | cut -c1-300)")
echo "tree after $(git write-tree); unstaged files: $(git diff --name-only | wc -l | tr -d ' ')"; git status --short | cut -c1-100 | head -12
echo "end $(date -u +%H:%M:%SZ)"; echo S11B_GT_END_$1
