#!/bin/sh
# repro.sh: repro_check.sh 2, cache off, in the s11b worktree; run through build_locked.sh
S=$HOME/hub-core-evidence/scratch/s11b; cd $S/wt || exit 1
unset HUBCORE_PLANNER_PY HUBCORE_STAGE_CACHE HUBCORE_STAGE_TIMES
export HUBCORE_LOGDIR=$S/logs/repro_$1; mkdir -p $HUBCORE_LOGDIR
echo "start $(date -u +%H:%M:%SZ)"; sh FC_V3.2_Hub_Core/tools/repro_check.sh 2; echo "repro rc $?"; echo "end $(date -u +%H:%M:%SZ)"; echo S11B_REPRO_END
