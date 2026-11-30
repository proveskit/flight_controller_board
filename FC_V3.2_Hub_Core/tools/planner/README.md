# Planner (tools/planner)

The grid planner that makes the plans behind `tools/recipes_i2c.py` and `tools/recipes_sw.py`. It reads a routed board, plans the open
links of the enable, fault, inhibit and current-monitor nets, and may lay reviewed I2C copper again where a new link needs its place.
It writes no board: a plan becomes copper only through the recipe passes of `route.sh`.

A plan is a claim until a build. The virtual board runs three of the repository's gates and the beside-rules, the angle gate and the via count as
the build reads them; the build runs every gate.

## Steps

```sh
export PLANNER_WORK=<work folder outside the repository>
sh tools/planner/mkbase.sh FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb   # dumps, maps, slots (about 1 minute)
sh tools/planner/plan.sh <tag> joint                                    # or frozen; about 20 minutes, one process
sh tools/planner/vcheck.sh <tag>                                        # the plan on a virtual board, through the gates; last line VIRTUAL BOARD PASS or FAIL
python3 tools/planner/gndv.py <tag>                                     # ground vias for the re-laid I2C nets; then vcheck.sh again
python3 tools/planner/emit_recipes.py $PLANNER_WORK/runs/<tag>.rep.json <GROUP>   # with the planner's python and PLANNER_WORK set
```

Then build (`rebuild_cardedge.sh`, `route.sh`) and read every gate. Run `mkbase.sh` again after any build that changes copper.

Pythons: `HUBCORE_PLANNER_PY` (numpy, scipy, shapely) for the planner, `HUBCORE_SHAPELY_PY` for the gates, KiCad's python for the dumps
(`env.sh`). `mkbase.sh` compiles `astar.c` with `cc`. `planner_test.py` (the planner's python; a case of `tools/gates_test.py`) holds the checks
and the search against made-up boards.

## Files

| File | What it does |
| --- | --- |
| `mkbase.sh`, `dump.py`, `mkblobs.py`, `gridr.py`, `grid.py`, `slots.py` | The base: board dump, the plan-laid copper per recipe net, static maps with the reason of every shut cell, plane slots. |
| `plan.sh`, `f9joint.py`, `planlib.py`, `astar.c` | The plan: negotiation with rip-up over a 0.05 mm grid, 45 degree turns, three signal layers. |
| `cal.py` | Every margin of the maps, with the gate it mirrors. `F9_CAL=stock` gives the old values back (for a replay only). |
| `f9nets.py`, `study.py`, `defq.py`, `defs.py`, `i2cdefs.py`, `via_bars.json`, `viabar.txt` | Net sets, link lists, reserved lanes and via bars. |
| `keepspots.py`, `keepsapply.py`, `keepsrefresh.py`, `keeps_j2.json`, `keeps_f1.json`, `indkeep.py` | The via spot and the way of an open pad, from the escape gate's own measure, and their bars; the F9 replay's start lists; inductor and switch-node bars. |
| `vcheck.sh`, `vb.py`, `check.py`, `busgap.py`, `viacount.py`, `joints.py`, `heldcheck.py`, `buses_lim.py` | The virtual board and its checks. |
| `planner_test.py` | Cases for the checks and the search (no board needed). |
| `dropnet.py` | A plan with the new links of named nets taken out after the search. |
| `gndv.py` | The ground vias beside the layer changes of long B.Cu runs of the re-laid I2C nets (`runs/<tag>.gnd.json`; `vb.py` and `emit_recipes.py` read it). |
| `emit_recipes.py`, `emit_cut.py` | The plan written into the recipe files. |
| `bars.tsv` | The record of the F9 replay: each stock bar, its gate, and what it was set to. The source of the table below. |

## Bars and the gates they mirror

Each bar is held at its gate's own reading. A bar stricter than its gate refuses copper the gate passes; with the stock bars the planner
gave back 11 of 35 reviewed nets inside their own copper, with these 35 of 35 (F9 replay, `bars.tsv`).

| Bar | Value | Gate it mirrors | Where |
| --- | --- | --- | --- |
| Clearance, line or via to copper | 0.2 mm along straight sides; 0.2 mm + sag at round ends, vias and pad corners; +0.006 at rounded pad corners | KiCad DRC, netclass clearance 0.2 mm (`drc_gate.py`) | `cal.GATE` ct, cvv, clr, padx_round; `cal.sag`, `cal.stamp_exact` |
| Clearance inside the MCU area | 0.15 mm line and gap between items wholly inside `mcu_escape` | `.kicad_dru` "MCU escape under U18" | `cal.GATE` mcu_pad, mcu_trk; `cal.GATEX` mcu_occ |
| Planned net to planned net | 0.2 mm copper to copper, pad of another planned net 0.3 mm from a line centre | KiCad DRC 0.2 mm | `cal.GATEX` occv, occvia, padkeep |
| Inductor courtyard | Every planned net but the I2C lines: line centre 0.352 mm outside the courtyard on every layer (0.25 mm zone of copper) | `fire_keepout_check.py`, `buses.FIRE_KEEP_NETS`, `FIRE_COURT_MARGIN` 0.25 | `cal.GATEX` ind_all, ind_court; `indkeep.py` |
| Switch node | Scope nets: 1.0 mm from SW1 / SW2 / 3v3SW / 5vSW copper. I2C: a price in the search, judged after every link | `buses.FIRE_SW_GAP` 1.0; `buses.I2C_FAST_GAP` 0.31 over `I2C_FAST_MAX` 5 mm (`bus_report.py --check`) | `indkeep.py`; `busgap.py` |
| ILM line by a switching line | Line centre 0.415 mm from the copper of a switching line where it stood when the plan started; free within 1.5 mm of an ILM pad. Judged after every link | `buses.SW_NOISY_GAP` 0.31 over `SW_NOISY_MAX` 5 mm (`bus_report.py --check`) | `S7_ILMGAP` in `f9joint.py`; `busgap.py` |
| Beside-rules (I2C by a fast line, ILM by a switching line, load enable by an ILM line or a clock) | The gate's own measure and tables on the virtual board, for every net the gate judges, after every link | `bus_report.measure()`, `buses.I2C_FAST`, `SW_NOISY`, `SW_LOAD` | `busgap.py`; the gates in the loop, `f9joint.py` |
| Own copper | A line keeps 0.3 mm (centre to centre) from its own net's copper. It meets it inside a pad, at a via, straight on from a stub's open end, or at a right-angle T 0.3 mm or more from the line's corners | `routing_debt.py` angle gate (acute joints, near ends, mid-span joins) | `cal.GATEX` ownkeep; `planlib.lands`, the T lane in `planlib._route1`; `joints.py` |
| Held via spots | Line centre 0.6 mm, via centre 0.8 mm from a held spot's core; held way 0.44 mm on its layer. A spot is held from the moment a link would wall its pad | `escape_check.py`: 0.05 mm2 of spot must remain, via land 0.5 mm and line centre 0.3 mm from foreign copper; shared pockets | `keepspots.py`, `keepsapply.hold`; the gates in the loop, `f9joint.py`; `heldcheck.py` |
| Kept spot of D20.3 | True distance 0.6 / 0.8 mm (round corners), not a grown box | `escape_check.py` | `S7_ROUNDSPOT` in `plan.sh`, `f9joint.py` |
| Pad exit lanes | Held only for pads of nets with an open link | None (`escape_check.py` judges a walled pad) | `cal.GATEX` exits_open_only |
| Via at a card-edge finger | Own reviewed via sites stand; another net's finger 0.6 mm box | `via_keepout_check.py` rule 3 | `i2cdefs.VIA_BARS`, `cal.GATEX` gf |
| Via at the radio module | Not under the body, 0.3 mm from its pads | `via_keepout_check.py` rule 1 | `i2cdefs.VIA_BARS` |
| Via by a high-impedance watchdog track | Land 0.3 mm from the track | `tile_rule_check.py` hiz track_keep 0.3 | `cal.GATEX` hizvia; `indkeep.py` |
| Crystal keep-out | Via land 1.0 mm, F.Cu track edge 0.8 mm from the courtyard | `crystal_keepout_check.py` KEEP 1.0 / 0.8 | `cal.GATEX` xtal |
| Least run after a turn | 0.15 mm (3 nodes; 0.21 on a diagonal). A shorter piece only on a land (two nodes inside a pad, at a via); a line that goes straight on from a stub's end runs 3 nodes before it turns, from the end itself when that is off the grid | `routing_debt.py` angle gate: a piece under 0.12 mm next to a turn is an acute joint of near ends | `cal.GATEX` minrun; `astar.c` (goal bit 0x200); `planlib.find_tails` |
| Via limit | 6 between two parts; SDA0 7, FACE4_ENABLE 8 | `buses.I2C_VIAS`, `I2C_VIA_WAIVER`, `SW_VIAS`, `SW_VIA_WAIVER` | `buses_lim.py`; `viacount.py` counts standing vias too |
| L5 leg via bars | Named boxes shut to new vias. The last box (174.4..180.4, 130.6..133.8) is run s7u's: a via of `~{EFUSE_FLT}` at (177.50, 131.35) cut the VBUSP leg from Q38 to 2.6 mm in build b1 | `l5_leg_check.py` (least cut 2.8 mm, measured on the filled pour) | `viabar.txt` |
| Thermal box at through-hole ground pads | No new F.Cu / B.Cu line within 0.85 mm of the pad's box | KiCad DRC starved_thermal (no distance in the gate) | `gridr.py` gndth |
| Plane web between vias | Via centre 1.30 mm from another net's barrel | Stricter than DRC (0.80 mm): keeps `plane_slot_check.py` from finding a new slot under standing tracks | `cal.STOCK` web |
| Board edge, RF corridor, fuses, reserved lanes, FIRE to FIRE 0.45 mm | Unchanged | Same reading as their gates | `grid.py`, `defq.py`, `f9joint.py` |

Inside a reviewed net's own old copper these bars are not asked again (`cal.GATEX` gf): the copper passes every gate there, by measure
or by a named entry. Copper clearance is never relaxed.

### The margin that stays at round obstacles

A planned line is tested at its grid nodes, 0.05 mm apart (0.0707 on a diagonal). Past a round obstacle it comes closer between two
nodes than at either, by `r - sqrt(r^2 - h^2)`: 2.1 um at r 0.3 mm. `cal.sag` adds that at track ends, vias, pad corners and pours. Along a
straight side the nearest point is a node and no margin is added. Without it the virtual board showed a line 0.1999 mm from a via.

## The gates in the loop

`f9joint.py` takes a link only when the virtual board of the plan as it then stands passes `escape_check.py` (with its shared-pocket rule),
the beside-rules (`busgap.py`) and the angle gate (`joints.py`). A link that fails one comes off again. When it walled a pad, the via spot and
the way of that pad are measured by the gate on the plan as it stood before the link (`keepspots.py`), held from then on, and the link is
searched once more. Every state the plan passes through holds 0 walled pads, 0 shared pockets, 0 bus breaches and 0 joints, so a rip-up for one
net cannot wall another, and a line that is laid again cannot end up beside a line the plan never touches. `S7_ORACLE=0` turns the loop off.

`plan.sh` also holds a start list (`keeps_j2.json`, `keeps_f1.json`): the spots the F9 replay kept after its trial plans. The lists guard
nothing by themselves any more, because the gate has changed since they were made. They shape the plan: with `keeps_j2.json` 25 of 41 links
close, with no list 23 (run s7jfix). `keepspots.py` run as a script writes the spots of every open pad of a board (89 on main); held all from the
start they cost links (24 of 41) and do not cover the pads of the plan's own nets.

Plan ng of run s7jfix (`plan.sh ng joint`, then `gndv.py`) is the first plan that passes the virtual board with these checks: 25 of 41 links
closed, 63 new vias, 1282 mm, 7 I2C nets laid again, 0 walled pads, 0 shared pockets, 0 bus breaches, 0 joints. It lays every link jg8 laid
but `ILM_F2` U50.1 to U40.7, the link that broke the bus rule in build b2. It is not built: a plan is a claim until a build.

## Run s7u on Package 2 (2026-11-30)

`keeps_j2.json` is now measured on the Package 2 board (branch `claude/hub-core-s7q`, copper hash 5d172bc57f746753) by `keepsrefresh.py`:
the pads of the old list, each core and way read from the escape gate's regions on that board. 16 keeps of the 18 old entries, the least core
0.0812 mm2 inside its pad's via spot. On that board four old cores held nothing of today's spots (R161.1, Q3.4, R172.1 with U48.7, TP47.1) and
one held 0.0465 mm2 (U31.2). FACE5_ENABLE's pads are whole there, and R186.2's spot of 0.058 mm2 holds no core 0.8 mm from the other nets'
cores. `keeps_f1.json` is still the F9 replay's list. After a build that changes copper, run `mkbase.sh` and then
`keepsrefresh.py base0/esc.json <old list> <new list>` (the gates' python) before `plan.sh`.

| Plan | Board | Links closed | New vias | New mm | I2C nets laid again | Virtual board | Build |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ng (run s7jfix) | main | 25 of 41 (15 before) | 63 | 1282 | 7 | PASS | not built |
| pa | Package 2 | 25 of 41 (18 before) | 31 | 538 | BATT_SCL, BATT_SDA, F4_SDA | PASS | b1: fails the L5 leg check only |
| pb = pa with the via bar below | Package 2 | 24 of 41 | 25 | 498 | the same three, the same copper | PASS | b2: every gate passes; two more builds give the same board |

Build b1 of plan pa passed every gate but `l5_leg_check.py`: the VBUSP leg from Q38 to U45, U49, U10, U12 and U37 was cut to 2.6 mm (limit
2.8) at (175.4..179.4, 131.6..132.8) by the new via of `~{EFUSE_FLT}` at (177.50, 131.35), on the link U43.6 to U18.84. The planner does not
model the L5 legs, so the neck is now a box of `viabar.txt`. With it the link has no way and plan pb is plan pa without it.

Plan pb is the board's copper (build b2, copper hash 247304436344e13b, 80 unconnected items; 86 before). The VBUSP leg reads 2.8 mm, as
before the plan. `mkbase.sh` and `keepsrefresh.py` run again on this board before the next plan.

What run s7j found, and what holds now (run s7jfix, 2026-11-30):

| Defect of plan jg8 and its re-plans | Cause | Now |
| --- | --- | --- |
| 62 acute or right-angle joints in the build (`b3`) | Links of one net laid on top of each other with their ends a grid step apart: own copper was no bar inside a re-laid net and within 0.35 mm of every anchor. A turn's jump ended early at any goal. A link turned 0.03 mm after a stub's end | Own-copper rule and land-only short pieces in the search. `joints.py` counts the gate's joints and lines on their own net's copper |
| `ILM_F2` 10.6 mm beside `F5_SCL` in the build (`b2`) | The virtual board did not hold the beside-rules | `busgap.py` reads 10.6 mm on jg8, the build's figure |
| Four re-plans walled R161.1 and left D20's three nets one via site | The kept spots were a list made from earlier trials. The kept core of R161.1 held 0.0036 mm2 once the gate refused a via in a pad; jg8 passed because R161.1 still reached D20.2 and a spot west of it, which BATT_SCL took in the re-plans | The gates in the loop. The same four settings, planned again, pass: the link that closed the pocket comes off, five spots are held, and the link is laid another way |

## Not modelled

- KiCad DRC, plane slots, the L5 leg, tile rules and `bus_report.py` need the filled board.
- The planner's own via count leaves out vias inside standing copper. `viacount.py` on the virtual board is the figure to read.
- `via_bars.json` holds the via bars of the board the I2C plan was made on. A two-pad part moved since keeps its bar at the old place.
- The ILM bar does not follow a movable line that is laid again, and the load-enable rule (`buses.SW_LOAD`) has no bar: the loop refuses the
  link that breaks either rule, it does not steer the search away.
- Run jg8 of the F9 replay cannot be made again: its links lie on their own net's copper.
- A link the loop refuses is not searched another way, but for the held spots: a refused link stays open.
- The loop runs the escape gate, the beside-rules and the angle gate. The via and FIRE keep-outs and the clearance check run in `vcheck.sh` only
  (their bars held in every plan so far).
