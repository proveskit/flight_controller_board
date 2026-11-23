#!/bin/sh
# build_maze_rs.sh: build the Rust search (maze_rs) that maze_route.py loads for the net stages; MAZE_RUST=0 runs without it
cd "$(dirname "$0")/maze_rs" && cargo build --release --offline
