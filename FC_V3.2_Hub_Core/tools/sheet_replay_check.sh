#!/bin/sh
# sheet_replay_check.sh <base commit> <script> [script ...]: replay sheet scripts and hold the result against the sheets in the tree.
# Takes the sheets of <base commit> (git archive, into a fresh folder under the caller's HUBCORE_LOGDIR or a temporary one), runs each
# named script of tools/ (today's, in the order given, as "<script>.py <board dir>") on two copies, and exits 1 unless the two copies and
# the working tree's sheets are the same bytes, sheet for sheet. The scripts draw no random UUID (sch.py derives each from the content it
# splices in), so the same scripts on the same sheets give the same bytes on every run (review G, G7).
# The sheets of 2026-11-29 hold: sheet_replay_check.sh b2f4d06^ ilm_f5_pd11 ilm_arm_local
# Scripts applied before that base keep the UUIDs they drew at random then: no replay of them gives today's sheets.
PY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
T=$(dirname "$0")
[ $# -ge 2 ] || { echo "usage: sheet_replay_check.sh <base commit> <script> [script ...]" >&2; exit 64; }
base=$1; shift
W=$(mktemp -d "${HUBCORE_LOGDIR:-${TMPDIR:-/tmp}}/sheet_replay.XXXXXX") || exit 1
rc=0
for k in a b; do
    mkdir $W/$k && git archive "$base" FC_V3.2_Hub_Core | tar -x -C $W/$k || { echo "FAIL sheet replay: no sheets of $base"; exit 1; }
    for s in "$@"; do
        $PY $T/$s.py $W/$k/FC_V3.2_Hub_Core > $W/$k.$s.log 2>&1 || { echo "FAIL sheet replay: $s.py failed on copy $k ($W/$k.$s.log)"; exit 1; }
    done
done
n=0
for f in FC_V3.2_Hub_Core/*.kicad_sch; do
    n=$((n + 1))
    cmp -s $W/a/$f $W/b/$f || { echo "FAIL sheet replay: $(basename $f) differs between two replays"; rc=1; }
    cmp -s $W/a/$f $f || { echo "FAIL sheet replay: $(basename $f) in the tree is not the replay ($(diff $W/a/$f $f | grep -c '^[<>]') lines differ; $W/a/$f)"; rc=1; }
done
echo "sheet replay: $# scripts from $base, $n sheets, $([ $rc = 0 ] && echo "two replays and the tree are the same bytes" || echo "FAILED")"
[ $rc = 0 ] && rm -rf $W
exit $rc
