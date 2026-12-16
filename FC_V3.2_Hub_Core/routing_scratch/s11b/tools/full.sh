#!/bin/sh
# full.sh <tag>: one from-scratch build of the s11b worktree (cache off, stage times on). Run through build_locked.sh. Keeps the built pair in the tree.
S=$HOME/hub-core-evidence/scratch/s11b; cd $S/wt || exit 1; tag=$1
KP=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
unset HUBCORE_PLANNER_PY PLANNER_WORK
export HUBCORE_LOGDIR=$S/logs/$tag HUBCORE_STAGE_TIMES=$S/logs/$tag/stage_times.txt HUBCORE_STAGE_CACHE=off
mkdir -p $HUBCORE_LOGDIR; : > $HUBCORE_STAGE_TIMES
echo "start $(date -u +%H:%M:%SZ) head $(git rev-parse --short HEAD); uncommitted files: $(git status --porcelain | wc -l | tr -d ' ')"
sh FC_V3.2_Hub_Core/tools/build_maze_rs.sh > $HUBCORE_LOGDIR/rsbuild.log 2>&1; echo "rs rc $?"
sh FC_V3.2_Hub_Core/tools/rebuild_cardedge.sh $HOME/hub-core-evidence/heritage_V5e_Rev3.kicad_pcb > $HUBCORE_LOGDIR/rebuild.log 2>&1; r1=$?; echo "rebuild rc $r1"
[ $r1 = 0 ] && { sh FC_V3.2_Hub_Core/tools/route.sh power mcu radio sensors outputs feeds drops mcubus > $HUBCORE_LOGDIR/route.log 2>&1; echo "route rc $?"; }
echo "hash $($KP FC_V3.2_Hub_Core/tools/board_hash.py FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb 2>/dev/null | cut -d' ' -f1) committed $(git show HEAD:FC_V3.2_Hub_Core/tiles/board.hash)"
echo "FAIL lines in rebuild.log: $(grep -c '^FAIL' $HUBCORE_LOGDIR/rebuild.log); in route.log: $(grep -c '^FAIL' $HUBCORE_LOGDIR/route.log)"
grep "^DRC gate\|^exclusion pairing\|^angle gate\|^late moves\|reference copper, late" $HUBCORE_LOGDIR/route.log | cut -c1-200
mkdir -p $S/pf_$tag $S/bpair_$tag; cp $HUBCORE_LOGDIR/pre_feeds.kicad_pcb $S/pf_$tag/; for e in kicad_pro kicad_dru; do cp FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.$e $S/pf_$tag/pre_feeds.$e; done
for e in kicad_pcb kicad_pro kicad_dru; do cp FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.$e $S/bpair_$tag/; done
git status --short | cut -c1-120 | head -12
echo "build end $(date -u +%H:%M:%SZ)"; echo S11B_BUILD_END_$tag
