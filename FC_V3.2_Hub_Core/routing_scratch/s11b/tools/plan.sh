#!/bin/sh
# plan.sh <tag>: plan p of run s11b on the worktree's board with the worktree's own tools: a what-if base as run s9b made it (drop.py: the F.Cu pieces of
# F0_SDA and BATT_SDA in the neck north of BT13.1 off, var/off_f0sda.json, var/off_battsda.json), every open signal net in scope (F9_EXTRA), frozen, F9_ALONE,
# BIAS_BAT and F0_SDA first, then ~{EFUSE_FLT} (6 then 8 vias) and BATT_SDA (SWQ_ONLY: the four nets), BIAS_BAT 4 / 6 / 8, two lanes in the spec (var/lanes.json).
S=$HOME/hub-core-evidence/scratch/s11b; tag=$1; D=$S/wt/FC_V3.2_Hub_Core; T=$D/tools; V=$HOME/hub-core-evidence/routing/stage5/review2/venv/bin/python3
export PLANNER_WORK=$S/pw/$tag PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0; unset HUBCORE_PLANNER_PY; mkdir -p $PLANNER_WORK
echo "start $(date -u +%H:%M:%SZ) $tag head $(git -C $S/wt rev-parse --short HEAD)"
sh $T/planner/mkbase.sh $D/FC_V3.2_Hub_Core.kicad_pcb > $PLANNER_WORK/mkbase.out 2>&1; grep -q BASEDONE $PLANNER_WORK/mkbase.out || { echo FAILED mkbase; tail -3 $PLANNER_WORK/mkbase.out; exit 1; }
echo "base copper $(cat $PLANNER_WORK/base0/copper.txt); viabar names $(head -1 $T/planner/viabar.txt)"
for o in off_f0sda.json off_battsda.json; do TOOLS_PLANNER=$T/planner $V $S/tools/drop.py $PLANNER_WORK $S/var/$o >> $PLANNER_WORK/drop.out 2>&1 || { echo "FAILED drop $o"; exit 1; }; done; grep " off$" $PLANNER_WORK/drop.out
$V $S/tools/openlinks.py $PLANNER_WORK/base0/now.json $PLANNER_WORK/links.json > $PLANNER_WORK/links.out; tail -1 $PLANNER_WORK/links.out
export F9_EXTRA=$($V $S/tools/mkspec.py $PLANNER_WORK/links.json $PLANNER_WORK/spec.json) F9_ALONE=1; echo "$F9_EXTRA" > $PLANNER_WORK/f9extra.txt
$V -c "import json,sys; s=json.load(open(sys.argv[1])); s['lanes']=json.load(open(sys.argv[2])); json.dump(s,open(sys.argv[1],'w'))" $PLANNER_WORK/spec.json $S/var/lanes.json
( cd $T/planner; export SWQ_NETS="$($V -c "import f9nets; print(','.join(f9nets.ALL))")"; $V gridr.py $PLANNER_WORK/basef/now.json $PLANNER_WORK/basef/gate.npz > $PLANNER_WORK/basef/gate.log 2>&1 || echo "FAILED gridr"; $V slots.py $PLANNER_WORK/basef/now.json $PLANNER_WORK/basef/slots.json > $PLANNER_WORK/basef/slots.log 2>&1 || echo "FAILED slots" )
export SWQ_KEEPS= SWQ_LIM=4 SWQ_HARD=6 SWQ_VERB=1 SWQ_FIRST=BIAS_BAT,F0_SDA "SWQ_ONLY=BIAS_BAT,F0_SDA,BATT_SDA,~{EFUSE_FLT}" "SWQ_NETLIM=BIAS_BAT=4:6:8,~{EFUSE_FLT}=6:8"
sh $T/planner/plan.sh $tag frozen "$(cat $PLANNER_WORK/spec.json)" > $PLANNER_WORK/plan.out 2>&1; echo "plan rc $?"; tail -2 $PLANNER_WORK/plan.out | cut -c1-240
sh $T/planner/vcheck.sh $tag > $PLANNER_WORK/vcheck.out 2>&1; echo "vcheck rc $?: $(tail -2 $PLANNER_WORK/vcheck.out | head -1 | cut -c1-420)"
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 $S/tools/holegap.py $D/FC_V3.2_Hub_Core.kicad_pcb $PLANNER_WORK/runs/$tag.rep.json $T > $PLANNER_WORK/holegap.out 2>/dev/null; tail -2 $PLANNER_WORK/holegap.out | cut -c1-200
echo "end $(date -u +%H:%M:%SZ)"; echo PLAN_END_$tag
