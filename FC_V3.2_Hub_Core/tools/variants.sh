#!/bin/sh
# variants.sh <full | pack | outputs | feeds> <variant> [variant ...]: route several variants of the board side by
# side, score them, and name the best one that passes every gate. Run from the repository root, like route.sh.
# A variant is a spec of variant.py (order=reverse, via=2.4, nodes=240000, shift=watchdog:x, knobs joined by "+");
# "default" is the board as committed. The spec is the variant's name, and the name alone rebuilds its board:
#   MAZE_VARIANT='<name>' sh FC_V3.2_Hub_Core/tools/route.sh power mcu radio sensors outputs feeds
# full:   one from-scratch rebuild_cardedge.sh and the locked stages, once, then every variant's net stages.
# stage:  no rebuild: the board the net stages start from is $HUBCORE_RUN_DIR/hubcore_locked.kicad_pcb (route.sh keeps
#         it on every run), and a knob written without a stage binds this stage only, so the net stages before it
#         come from the stage cache.
# At most 4 variants run at a time (VARIANTS_JOBS, never more than 4; each is one process). Every variant has its own
# copy of the project and its own run directory under $VARIANTS_OUT (default $HUBCORE_RUN_DIR/variants/<time>); they
# share the stage cache (stage_cache.py holds with several builds on one cache). Kept per variant: the routed board,
# its project and rules files, the stage logs, the scorecard. The table and the choice: variants_score.py.
# Exit 0 when a variant passes every gate.
PY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
P=FC_V3.2_Hub_Core
now() { perl -MTime::HiRes=time -e 'printf "%.1f", time'; }
since() { perl -MTime::HiRes=time -e "printf '%.1f', time - $1"; }

if [ "$1" = --one ]; then      # worker: one variant, in its own copy (called below through xargs)
    OUT=$2; name=$3; lab=$4
    D=$OUT/$lab; SB=$D/sb
    rm -rf $D; mkdir -p $D/run $SB
    cp -R $OUT/base/sb/$P $SB/$P
    export HUBCORE_RUN_DIR=$D/run KV_EVIDENCE_ROOT=$D/kv HUBCORE_LATEST_RUN=$D/latest_run HUBCORE_STAGE_TIMES=$D/run/stage.times
    export MAZE_VARIANT="$name"; [ "$name" != default ] || unset MAZE_VARIANT
    echo "$name" > $D/variant
    cd $SB || exit 1
    t0=$(now)
    sh $P/tools/route.sh outputs feeds > $D/run/route.log 2>&1
    echo $? > $D/run/route.rc
    since $t0 > $D/run/wall
    $PY $P/tools/board_hash.py $P/$P.kicad_pcb 2>/dev/null | cut -d' ' -f1 > $D/run/board.hash
    for e in kicad_pcb kicad_pro kicad_dru; do cp $P/$P.$e $D/board.$e; done
    cd $OUT && rm -rf $SB
    echo "variant $name: route.sh exit $(cat $D/run/route.rc), $(cat $D/run/wall) s"
    exit 0
fi

mode=$1; [ $# -ge 2 ] || { sed -n '2,7p' "$0"; exit 2; }
shift
case $mode in full) scope=;; pack|outputs|feeds) scope=$mode;; *) echo "variants.sh: $mode is not full, pack, outputs or feeds"; exit 2;; esac
[ -d $P/tools ] || { echo "variants.sh: run from the repository root"; exit 2; }
SRC=$(pwd); T=$SRC/$P/tools
RUN=${HUBCORE_RUN_DIR:-/tmp}
OUT=${VARIANTS_OUT:-$RUN/variants/$(date +%Y%m%d-%H%M%S)}
H=${HERITAGE:-$HOME/hub-core-evidence/heritage_V5e_Rev3.kicad_pcb}
J=${VARIANTS_JOBS:-4}; [ $J -le 4 ] || J=4
export HUBCORE_STAGE_CACHE=${HUBCORE_STAGE_CACHE:-$RUN/stage_cache}
mkdir -p $OUT/base/run || exit 1
OUT=$(cd $OUT && pwd)
: > $OUT/variants.txt
for v in "$@"; do      # name = the spec with its stages written out; one line "label<TAB>name" per variant
    name=$(python3 $T/variant.py canon "$v" $scope) || exit 2
    grep -q "	$name\$" $OUT/variants.txt || printf '%s\t%s\n' "$(python3 $T/variant.py label "$name")" "$name" >> $OUT/variants.txt
done
{ echo "mode $mode"; echo "source $SRC $(git rev-parse --short HEAD 2>/dev/null) $(git status --porcelain -- $P/tools 2>/dev/null | wc -l | tr -d ' ') changed tool files"
  echo "stage cache $HUBCORE_STAGE_CACHE"; echo "started $(date +%Y-%m-%dT%H:%M:%S)"; } > $OUT/batch.txt
t0=$(now)

# the base: the board every variant's net stages start from, in a copy of the project
rm -rf $OUT/base/sb; mkdir -p $OUT/base/sb
rsync -a --exclude '*-backups' --exclude __pycache__ --exclude '*.kicad_prl' --exclude '~*.lck' $SRC/$P $OUT/base/sb/
if [ $mode = full ]; then
    ( export HUBCORE_RUN_DIR=$OUT/base/run KV_EVIDENCE_ROOT=$OUT/base/kv HUBCORE_LATEST_RUN=$OUT/base/latest_run HUBCORE_STAGE_TIMES=$OUT/base/run/stage.times
      unset MAZE_VARIANT
      cd $OUT/base/sb || exit 1
      sh $P/tools/rebuild_cardedge.sh "$H" > $OUT/base/run/rebuild.log 2>&1 || { echo "variants.sh: rebuild failed ($OUT/base/run/rebuild.log)"; exit 1; }
      ROUTE_GATES=0 sh $P/tools/route.sh power mcu radio sensors > $OUT/base/run/route.log 2>&1 || { echo "variants.sh: a locked stage failed ($OUT/base/run/route.log)"; exit 1; }
    ) || exit 1
else
    for e in kicad_pcb kicad_pro kicad_dru; do
        cp $RUN/hubcore_locked.$e $OUT/base/sb/$P/$P.$e || { echo "variants.sh: no $RUN/hubcore_locked.$e: run route.sh once, or use full"; exit 1; }
    done
fi
since $t0 > $OUT/base/run/wall
echo "base ($mode): $(cat $OUT/base/run/wall) s; $(wc -l < $OUT/variants.txt | tr -d ' ') variants, $J at a time, in $OUT"

tr '\t' '\n' < $OUT/variants.txt | xargs -n 2 -P $J sh -c 'sh "$0" --one "$1" "$3" "$2"' $T/variants.sh $OUT
echo "batch $(since $t0) s" | tee -a $OUT/batch.txt
python3 $T/variants_score.py $OUT
