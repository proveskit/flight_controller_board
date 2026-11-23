#!/bin/sh
# build_maze_rs.sh: build the two Rust libraries maze_route.py loads: paint_rs (the obstacle paint, every stage;
# MAZE_PAINT=0 runs without it) and maze_rs (the net stages' search; MAZE_RUST=0 runs without it). A library that was
# built from the source as it stands is left alone (rs_lib.py), so route.sh calls this on every run. After a build of
# maze_rs, maze_rs_selftest.py holds its float primitives against this Python's; its pass is kept beside the library.
PY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
cd "$(dirname "$0")" || exit 1
for c in paint_rs maze_rs; do
    python3 rs_lib.py current $c 2>/dev/null && continue
    (cd $c && cargo build --release --offline) || exit 1
    python3 rs_lib.py current $c || exit 1
done
ok=maze_rs/target/release/selftest.ok
[ "$(cat $ok 2>/dev/null)" = "$(python3 rs_lib.py hash maze_rs)" ] && exit 0
rm -f $ok
$PY maze_rs_selftest.py || exit 1
python3 rs_lib.py hash maze_rs > $ok
