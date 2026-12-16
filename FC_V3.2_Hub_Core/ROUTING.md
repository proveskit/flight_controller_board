# Hub core V3.2: where the router lives

This branch is a work-in-progress backup of the hub core board. The board is not finished: 27 connections are
still open at commit 6c9930b. Do not order from it.

## The router that built this board (in this branch)

The copper on this board is generated, not drawn by hand. Everything needed to rebuild it is under `tools/`.

| What | Where |
|---|---|
| Build entry points | `tools/rebuild_cardedge.sh`, then `tools/route.sh` |
| Stage router (maze search) | `tools/maze_route.py`, `tools/maze_net.py`, `tools/route_recipes.py` |
| Rust search core | `tools/maze_rs/`, built by `tools/build_maze_rs.sh`; `tools/paint_rs/` |
| Rule-checking planner for single links | `tools/planner/` (start with `tools/planner/README.md`) |
| Recipes: the routed copper as data | `tools/recipes*.py`, `tools/buses.py` |
| Build gates | `tools/*_check.py`, `tools/drc_gate.py`, `tools/hole_gap_check.py` |
| Tests | `tools/gates_test.py`, `tools/planner/planner_test.py` |

A build takes about 7 minutes on an Apple Silicon Mac with KiCad 10.0.6. The board file and the `.kicad_pro`
file travel as a pair: commit or restore both from the same build.

## The rule-aware router (separate branch, on hold)

A second router, which negotiates all nets against the hard rules at once, is on its own branch:

https://github.com/proveskit/flight_controller_board/tree/claude/nrouter

Its code is in `FC_V3.2_Hub_Core/tools/nroute/` and `FC_V3.2_Hub_Core/tools/nroute_rs/` on that branch. It was
paused on 2026-11-28 with 45 of 69 hard rules handled, and none of this board's copper comes from it.

## Scratch scripts kept for the next partial re-lay

`routing_scratch/s11b/` holds the unreviewed scripts and lane files that produced the BIAS_BAT plan of commit
6c9930b (`relay_rep.py`, `drop.py`, `mkspec.py`, `openlinks.py`, `var/lanes.json`). The build does not read
them. They have no tests. They contain paths of the machine they ran on.
