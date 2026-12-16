#!/bin/sh
# legs.sh: both legprobe passes on the built board of the s11b worktree (the built copper), by the README's "Leg boxes" recipe, 3 workers;
# viabar.txt = pass 1's boxes, then both passes' (viabar.py write, named for this copper). Then the checks: legs, outside 0.2, nodes 0.5 6000,
# check 60. Run through build_locked.sh (the load rule: nothing else builds meanwhile).
S=$HOME/hub-core-evidence/scratch/s11b; T=$S/${LW:-wt}/FC_V3.2_Hub_Core/tools; PR=$S/probe_$1; mkdir -p $PR
export PLANNER_WORK=$S/pwl_$1 PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 SWQ_NETS=x; unset HUBCORE_PLANNER_PY F9_ALONE F9_EXTRA F9_WIDE
V=$HOME/hub-core-evidence/routing/stage5/review2/venv/bin/python3; mkdir -p $PLANNER_WORK
echo "start $(date -u +%H:%M:%SZ)"
sh $T/planner/mkbase.sh $S/${LW:-wt}/FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb > $S/logs/mkbase_legs_$1.out 2>&1; tail -2 $S/logs/mkbase_legs_$1.out | head -1 | cut -c1-200
cd $T/planner || exit 1; N=$PLANNER_WORK/base0/now.json; B0=$PLANNER_WORK/base0; L=legprobe.py
for k in 0 1 2; do $V $L probe $N $PR/c$k.tsv 0.25 $k 3 > $S/logs/probe_$k.log 2>&1 & done; wait; echo "PASS1DONE $(date -u +%H:%M:%SZ)"
$V $L boxes $PR/c0.tsv $PR/c1.tsv $PR/c2.tsv > $PR/c.box; $V viabar.py write $B0 $PR/c.box
for k in 0 1 2; do $V $L fill $N $PR/f$k.tsv $k 3 > $S/logs/fill_$k.log 2>&1 & done; wait; echo "PASS2DONE $(date -u +%H:%M:%SZ)"
$V $L boxes $PR/f0.tsv $PR/f1.tsv $PR/f2.tsv 0.02 0.05 > $PR/f.box; $V viabar.py write $B0 $PR/c.box $PR/f.box
$V $L legs $PR/c?.tsv $PR/f?.tsv > $S/logs/legs.log 2>&1; echo "legs rc $?"; tail -7 $S/logs/legs.log | cut -c1-200
$V $L outside $N 0.2 > $S/logs/outside.log 2>&1; echo "outside rc $?: $(tail -1 $S/logs/outside.log | cut -c1-200)"
$V $L nodes $N 0.5 6000 > $S/logs/nodes.log 2>&1; echo "nodes rc $?: $(tail -1 $S/logs/nodes.log | cut -c1-200)"
$V $L check $N 60 $PR/c?.tsv $PR/f?.tsv > $S/logs/check.log 2>&1; echo "check rc $?: $(tail -1 $S/logs/check.log | cut -c1-200)"
echo "end $(date -u +%H:%M:%SZ)"; echo S11B_LEGS_END
