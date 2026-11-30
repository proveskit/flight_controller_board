#!/bin/sh
# repro_check.sh [n] [heritage.kicad_pcb]: the reproducibility gate. Builds the board from scratch n times (default 1:
# rebuild_cardedge.sh, then every routing stage, STAGES below) and compares each result with the hash committed in tiles/board.hash
# (board_hash.py: footprints, tracks, vias, zones and fill areas, not the file's UUIDs) and, before any routing, its placement with
# tiles/placement.tsv to the nanometre (placement_check.py, in rebuild_cardedge.sh: a drift names its part and stops the build). Exits 1 when a build fails a
# gate, gives another board, or leaves a project file whose DRC exclusions do not name items of its board. Each build
# writes the board AND the .kicad_pro (new UUIDs each time): the two travel as a pair, never restore one without the other. Every build routes every stage: the stage cache is off here, whatever the environment
# says, so a second build is never the first one put back. After an intended change: run once, check the gates, then write the new hash with
#   board_hash.py <board> | cut -d' ' -f1 > FC_V3.2_Hub_Core/tiles/board.hash
# and run it again so two builds agree.
PY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
T=$(dirname "$0")
B=FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb
H=${2:-$HOME/hub-core-evidence/heritage_V5e_Rev3.kicad_pcb}
STAGES="power mcu radio sensors outputs feeds drops mcubus"
want=$(cat FC_V3.2_Hub_Core/tiles/board.hash 2>/dev/null)
export HUBCORE_STAGE_CACHE=off
rc=0
# logs: a folder per build under the caller's HUBCORE_LOGDIR, or under a fresh folder named on stderr
base=${HUBCORE_LOGDIR:-$(mktemp -d "${TMPDIR:-/tmp}/hubcore.XXXXXX")} || exit 1
[ -n "$HUBCORE_LOGDIR" ] || echo "logs: $base" >&2
i=1
while [ $i -le ${1:-1} ]; do
    export HUBCORE_LOGDIR=$base/build$i      # one folder per build, shared by its rebuild and its route
    mkdir -p $HUBCORE_LOGDIR || exit 1
    sh $T/rebuild_cardedge.sh "$H" > $HUBCORE_LOGDIR/hubcore_repro_rebuild.log 2>&1 || { grep "^FAIL" $HUBCORE_LOGDIR/hubcore_repro_rebuild.log | head -12; echo "FAIL reproducibility gate: build $i: rebuild failed ($HUBCORE_LOGDIR/hubcore_repro_rebuild.log)"; exit 1; }
    echo "build $i: $(grep "^placement check" $HUBCORE_LOGDIR/hubcore_repro_rebuild.log)"
    sh $T/route.sh $STAGES > $HUBCORE_LOGDIR/hubcore_repro_route.log 2>&1 || { grep "^FAIL" $HUBCORE_LOGDIR/hubcore_repro_route.log | head -12; echo "FAIL reproducibility gate: build $i: route.sh failed ($HUBCORE_LOGDIR/hubcore_repro_route.log)"; exit 1; }
    got=$($PY $T/board_hash.py $B 2>/dev/null | cut -d' ' -f1)
    echo "build $i: $got (committed $want)"
    [ "$got" = "$want" ] || { echo "FAIL reproducibility gate: build $i gives board $got, not the committed $want"; rc=1; }
    # the board and the project file this build left are a pair (route.sh checked it too; here it is on the line)
    echo "build $i: $(python3 $T/exclusion_pairs.py $B | tail -1)"
    python3 $T/exclusion_pairs.py $B > /dev/null || { echo "FAIL reproducibility gate: build $i: the project file's DRC exclusions do not name items of its board (exclusion_pairs.py)"; rc=1; }
    i=$((i + 1))
done
[ $rc = 0 ] && echo "reproducibility gate: ${1:-1} build(s) equal the committed board" || echo "FAIL reproducibility gate: FAILED"
exit $rc
