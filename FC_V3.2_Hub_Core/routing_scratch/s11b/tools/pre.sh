#!/bin/sh
# pre.sh <name> <plan tag> <nets laid again|->: planner/preflight.sh on the s11b worktree with the plan's base. Run through build_locked.sh (DRC).
S=$HOME/hub-core-evidence/scratch/s11b; cd $S/wt || exit 1; export PLANNER_WORK=$S/pw/$2 PYTHONDONTWRITEBYTECODE=1; unset HUBCORE_PLANNER_PY
sh FC_V3.2_Hub_Core/tools/planner/preflight.sh $1 $3; echo PRE_END_$1
