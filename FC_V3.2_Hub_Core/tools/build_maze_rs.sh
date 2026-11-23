#!/bin/sh
# build_maze_rs.sh: build the two Rust libraries maze_route.py loads when they are there: paint_rs (the obstacle paint,
# every stage; MAZE_PAINT=0 runs without it) and maze_rs (the net stages' search; MAZE_RUST=0 runs without it)
cd "$(dirname "$0")" && (cd paint_rs && cargo build --release --offline) && (cd maze_rs && cargo build --release --offline)
