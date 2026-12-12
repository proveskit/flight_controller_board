# Planner (tools/planner)

The grid planner that makes the plans behind `tools/recipes_i2c.py` and `tools/recipes_sw.py`. It reads a routed board, plans the open
links of the enable, fault, inhibit and current-monitor nets, and may lay reviewed I2C copper again where a new link needs its place.
It writes no board: a plan becomes copper only through the recipe passes of `route.sh`.

A plan is a claim until a build. The virtual board runs three of the repository's gates and the beside-rules, the angle gate and the via count as
the build reads them, and the build's three plane gates on planes derived from the base's fill (`planes.py`); the build runs every gate.

## Steps

```sh
export PLANNER_WORK=<work folder outside the repository>
sh tools/planner/mkbase.sh FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb   # dumps, maps, slots (about 1 minute)
sh tools/planner/plan.sh <tag> joint                                    # or frozen; about 20 minutes, one process
sh tools/planner/vcheck.sh <tag>                                        # the plan on a virtual board, through the gates; last line VIRTUAL BOARD PASS or FAIL
<KiCad python> tools/planner/kfill.py <board> $PLANNER_WORK/base0/now.json $PLANNER_WORK/vb/<tag>/vb.json tools   # optional: the plane gates on KiCad's own fill (in memory, 40 s)
python3 tools/planner/gndv.py <tag>                                     # ground vias for the re-laid I2C nets; then vcheck.sh again
python3 tools/planner/emit_recipes.py $PLANNER_WORK/runs/<tag>.rep.json <GROUP>   # with the planner's python and PLANNER_WORK set
sh ~/hub-core-evidence/build_locked.sh <owner> sh tools/planner/preflight.sh <name> <nets laid again, or ->   # every gate that reads copper, on a copy (2 min)
```

Then build (`rebuild_cardedge.sh`, `route.sh`) and read every gate. Run `mkbase.sh` again after any build that changes copper.

Pythons: `HUBCORE_PLANNER_PY` (numpy, scipy, shapely) for the planner, `HUBCORE_SHAPELY_PY` for the gates, KiCad's python for the dumps
(`env.sh`). One rule finds both: the variable when it is set, else `~/hub-core-evidence/routing/stage5/review2/venv/bin/python3` (numpy 2.5.5,
scipy 1.18.1, shapely 2.2.0 on 2026-12-06). When the planner's python is not there, every planner script stops with one line,
`FAIL planner python: no python at ...`, and `tools/gates_test.py` with `FAIL gates_test: no python at ...` before its first case; the same when it is there and cannot import numpy, scipy and shapely (`... cannot import ...`; review P, P7). `mkbase.sh` compiles `astar.c` with `cc`. `planner_test.py` (the planner's python; a case of `tools/gates_test.py`) holds the checks
and the search against made-up boards.

## Files

| File | What it does |
| --- | --- |
| `mkbase.sh`, `dump.py`, `mkblobs.py`, `gridr.py`, `grid.py`, `slots.py` | The base: board dump, the plan-laid copper per recipe net, static maps with the reason of every shut cell, plane slots. |
| `plan.sh`, `f9joint.py`, `planlib.py`, `astar.c` | The plan: negotiation with rip-up over a 0.05 mm grid, 45 degree turns, three signal layers. |
| `cal.py` | Every margin of the maps, with the gate it mirrors, and the width of a planned line (`linew()`: 0.15 mm for `buses.NARROW_NETS`). `F9_CAL=stock` gives the old values back (for a replay only). |
| `f9nets.py`, `study.py`, `defq.py`, `defs.py`, `i2cdefs.py`, `via_bars.json`, `viabar.txt` | Net sets, link lists, reserved lanes and via bars. |
| `viabar.py`, `legprobe.py`, `gridflow.c` | The boxes of `viabar.txt` as the plan and `gndv.py` read them; the point-by-point measure of where one more via cuts any L5 leg of `tiles.L5_FEED` under the limit, the boxes made from it, and the checks of those boxes ("Leg boxes" below). |
| `keepspots.py`, `keepsapply.py`, `keepsrefresh.py`, `keeps_j2.json`, `keeps_f1.json`, `indkeep.py` | The via spot and the way of an open pad, from the escape gate's own measure, and their bars; the F9 replay's start lists; inductor and switch-node bars. |
| `vcheck.sh`, `verdict.sh`, `vb.py`, `check.py`, `busgap.py`, `viacount.py`, `joints.py`, `heldcheck.py`, `buses_lim.py` | The virtual board and its checks; `verdict.sh` reads their logs into the last line (a via count over its limit fails it). |
| `retry.py` | What the loop does with a link a gate refused: `judged()` takes every link (a way is kept only when the gates pass the plan as it then stands), `on()` reads `S7_SLOTRETRY`, `place()` reads the place to bar from a plane gate's FAIL lines and `bars()` gives the bars for the next search (`slot_of()`, `slot_bars()`, `via_bars()`; "Run s10a", "Run s10b"). |
| `planes.py` | The build's plane gates on the virtual board, by the gates' own code: `l5_leg_check.judge()`, `plane_slot_check.judge()`, `l5_whole.count()` (the count of `layer_plan.py --check`), and the two plane rules of `fanout_report.py --check` on the escapes of its table (`base0/fan.log`; "Run s10b"). |
| `preflight.sh`, `dropblobs.py` | The check before a build: on a copy of the committed pair, the reviewed copper of the nets the plan lays again comes off, the recipe passes lay the plan, and every gate that reads copper runs, with KiCad's first DRC report ("Run s10b"). |
| `kfill.py` | The leg, slot and pour gates on KiCad's own fill: the virtual board's vias and tracks put on the base board in memory, the zones filled, nothing saved. The measure `planes.py` is held against. |
| `pb_s7u.json` | Plan pb of run s7u as tracks and vias off and on: a case of `gates_test.py`. |
| `planner_test.py` | Cases for the checks and the search (no board needed). |
| `dropnet.py` | A plan with the new links of named nets taken out after the search. |
| `gndv.py` | The ground vias beside the layer changes of long B.Cu runs of the re-laid I2C nets (`runs/<tag>.gnd.json`; `vb.py` and `emit_recipes.py` read it). |
| `gndfinger.py` | One ground via and its F.Cu line for each card-edge ground finger that stands alone, or the finger named open ("Ground fingers" below). |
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
| L5 leg via bars | Named boxes shut to new vias (`viabar.txt`: every place where one more via takes a leg of `tiles.L5_FEED` under the limit, as measured, see "Leg boxes"; plan pa's ten hand-drawn boxes stood first in the list until run s7z). Since run s7v the leg gate itself runs in the loop: a link whose via leaves a cut under 2.8 mm is laid again with the via barred from that place (a disc of 0.15 mm, then 0.3 mm, then the cut's box) | `l5_leg_check.py` (least cut 2.8 mm, measured on the filled pour) | `viabar.txt`; `retry.bars()`, taken by `refuse()` in `f9joint.py` |
| Thermal box at through-hole ground pads | No new F.Cu / B.Cu line within 0.85 mm of the pad's box | KiCad DRC starved_thermal (no distance in the gate) | `gridr.py` gndth |
| Plane web between vias | Via land 0.2 mm from another net's land or through-hole pad (0.80 mm between two 0.6 mm vias). Until run s7z: centre 1.30 mm, both antipads and a 0.2 mm web | KiCad DRC 0.2 mm. What a merged antipad does to a plane is judged on the virtual board: `plane_slot_check.py` (crossings, and since run s8a the size of a slot or row of vias alone, see "Plane bounds"), `l5_leg_check.py` (`planes.py`, in the loop and in `vcheck.sh`). `check.py` prints the least web and does not judge it | `cal.GATE` web; `planlib.WEB` |
| Board edge, RF corridor, fuses, reserved lanes, FIRE to FIRE 0.45 mm | Unchanged | Same reading as their gates | `grid.py`, `defq.py`, `f9joint.py` |

Inside a reviewed net's own old copper these bars are not asked again (`cal.GATEX` gf): the copper passes every gate there, by measure
or by a named entry. Copper clearance is never relaxed below the rule file: since run s10b a line of `buses.NARROW_NETS` reads its own 0.15 mm rule.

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

Since run s7v the same virtual board must also pass the build's plane gates (`planes.py`; `S7_PLANES=0` leaves them out): the L5 leg check, the
plane slot check and the count of `layer_plan.py --check`. A link whose via cuts an L5 leg under the limit comes off and is searched again
with its via barred from where it stood: a disc of 0.15 mm round the via, then 0.3 mm (`S7_LEGDISC`), and last the box of the cut as the gate
prints it with 0.6 mm round it. The gate judges each new place. Every bar stays for the rest of the plan (`legbars` in the report). A link that
fails the slot gate is searched again in the same way since run s10a ("Run s10a": its own line across a slot shuts that layer in the slot's box,
else its vias are barred as for a leg cut; `S7_SLOTRETRY=0` leaves it open as before). Since run s10b the same holds for the plane rules of the
MCU fan-out gate: a link whose via merges with an escape, or stands in one hole with a drawn escape, is searched again with its vias barred from a
box round that escape ("Run s10b"). A link that splits a pour comes off and stays open.

### The virtual planes

The plane gates read filled zones. `planes.py` makes them from the base board's own fill (`dump.py` writes it as `rings`: holes as holes,
nothing rounded): round every new via that is not of the zone's net it cuts the hole KiCad's filler leaves (24 sides round the land radius +
0.25 mm + 0.0005 mm, read off the base's fill), then takes out copper narrower than the zone's least width within reach of those holes, as the
filler prunes it. The antipad of a via the plan takes off is filled back where the void round it holds nothing but antipads of standing vias;
elsewhere it stays open (less copper than the build, never more). A zone no new via touches keeps the base's polygons to the last digit.

Measured against `kfill.py` (KiCad's filler on the same vias) for the bare board and plans pa and pb: the L5 leg lines and the pour counts are
equal to the letter; pa reads build b1's own eleven leg lines. The slots are the same slots with areas within 0.01 mm2, but one that holds an
antipad left open (0.99 mm2 more). Where two antipads merge through a pruned web, the void's edge on the web is within 0.011 mm of KiCad's (one
case, F4_SDA by a ground via at (123.8, 157.75)). The slot gate samples a line every 0.02 mm against 0.05 mm, so a line along such a web can read
on either side of the limit: `kfill.py` settles it.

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

## Run s7v: the plane gates on the virtual board (2026-11-30)

Build b1 failed a gate the virtual board did not run. `planes.py` now runs the build's three plane gates there, `vcheck.sh` counts them in its
verdict, and the loop holds every link to them. Plans pa and pb are run s7u's; pc and pd are pa's settings planned again with the gates in the
loop (`viabar.txt` as pa had it). Build b2 of plan pb (run s7u) reads the same leg, pour and slot lines as the virtual planes of pb, but for the
L5 slot area (303.5 mm2 built, 304.4 virtual: the antipad left open).

| Plan | Links closed | New vias | New mm | L5 leg, virtual board | KiCad's fill (`kfill.py`) | Build |
| --- | --- | --- | --- | --- | --- | --- |
| pa | 25 of 41 | 31 | 538 | FAIL, 5 lines: VBUSP Q38 to U45, U49, U10, U12, U37 at 2.6 mm, box (175.4..179.4, 131.6..132.8) | the same 11 lines | b1: the same 11 lines |
| pb | 24 of 41 | 25 | 498 | pass, 2.8 mm | pass, 2.8 mm | b2: pass, 2.8 mm |
| pc: the loop bars the cut's box | 24 of 41 | 25 | 498 | pass, 2.8 mm (the plan is pb's, item for item) | pass, 2.8 mm | not built |
| pd: the loop bars a disc round the via first | 25 of 41 | 31 | 538 | pass, 2.8 mm | pass, 2.8 mm | not built |

In pd the link U43.6 to U18.84 comes off once (2.6 mm), a disc of 0.15 mm round (177.50, 131.35) is shut, and the link is laid again with
its via at (177.50, 131.20). Every other net's copper is pa's. The leg then reads 2.8 mm against a limit of 2.8: no margin, as on the base
board, where the same neck reads 2.8 before any plan. `~{EFUSE_FLT}` still needs its via entry (7 between U18 and U43), as in pa.

What run s7j found, and what holds now (run s7jfix, 2026-11-30):

| Defect of plan jg8 and its re-plans | Cause | Now |
| --- | --- | --- |
| 62 acute or right-angle joints in the build (`b3`) | Links of one net laid on top of each other with their ends a grid step apart: own copper was no bar inside a re-laid net and within 0.35 mm of every anchor. A turn's jump ended early at any goal. A link turned 0.03 mm after a stub's end | Own-copper rule and land-only short pieces in the search. `joints.py` counts the gate's joints and lines on their own net's copper |
| `ILM_F2` 10.6 mm beside `F5_SCL` in the build (`b2`) | The virtual board did not hold the beside-rules | `busgap.py` reads 10.6 mm on jg8, the build's figure |
| Four re-plans walled R161.1 and left D20's three nets one via site | The kept spots were a list made from earlier trials. The kept core of R161.1 held 0.0036 mm2 once the gate refused a via in a pad; jg8 passed because R161.1 still reached D20.2 and a spot west of it, which BATT_SCL took in the re-plans | The gates in the loop. The same four settings, planned again, pass: the link that closed the pocket comes off, five spots are held, and the link is laid another way |

## Run s7w: plan pb extended by one link (2026-11-30)

The merge of run s7v into the board of plan pb (aa76790), then the one link plan pb left out, `~{EFUSE_FLT}` U43.6 to U18.84.

- The plan (pe) is pb extended, not a new joint plan: `mkbase.sh` on the pb board, `plan.sh pe frozen` with `SWQ_ONLY='~{EFUSE_FLT}'`, the
  fault line's link list cut to that one link in the spec, and the start list measured again on that base (`keepsrefresh.py`, 16 keeps).
  No reviewed copper moves and no line of pb is touched. The emitter wrote it as its own group S7W, laid after S7U.
- The loop laid the link with its via at (177.50, 131.35), read the L5 leg at 2.6 mm, took it off, barred 0.15 mm round that place and laid
  it again with the via at (177.50, 131.20): 39.4 mm, 6 vias. The virtual board and `kfill.py` both read the VBUSP leg at 2.8 mm
  (limit 2.8) at (175.4..179.4, 132.8), pours whole, 0 slot crossings. The build read the same line.
- The link holds 7 vias from U18.84 to U43.6 (the MCU's escape via and six more): `buses.SW_VIA_WAIVER` names it with a bound of 7.
- The leg has no margin. It reads 2.8 mm against a limit of 2.8 before and after this link, as on main.

## Run s7x: the VBUSP neck is barred as measured (2026-11-30)

Review L, L1: the leg from Q38 reads 2.8 mm of 2.8, the via of `~{EFUSE_FLT}` at (177.50, 131.20) stands in its minimum cut, and the loop finds
a via's place by stepping 0.15 mm off a failure, so the next link through the neck would land on the limit again. `legprobe.py probe` put one
0.6 mm via of another net at each point of a 0.25 mm grid over (172..183, 128..138) on the board of copper hash c5e1c7c34d828bce and read the
leg Q38 to U37 with the leg gate's own `judge()` on the virtual planes: 476 of 1845 points leave it under 2.8 mm (1.4 mm at the least).
`legprobe.py boxes` wrote them as 31 boxes with 0.25 mm round each point, and `viabar.txt` holds them after plan pa's ten. All 476 failing points
are shut; so are 173 of the 1369 passing ones (the margin, and places inside standing antipads where no via fits). The neck's ends run on out
of the window: west along y 131.75 and south along x 178.75 the leg is as narrow, and there the loop's leg gate still judges each via.
The standing vias in the neck stand: a bar shuts new vias only. `planner_test.py` holds the list to build b1's place, to every node within
0.15 mm of the standing via and to every node of the minimum cut.

## Leg boxes: every L5 leg is barred as measured (run s7y, 2026-11-30)

Review M, M2: the 31 boxes of run s7x came from one leg (Q38 to U37) probed over one hand-named window. The second VBUSP leg, Q38 to U48, stood
open: HS2_G's via (181.75, 152.80) and HS3_G's (182.95, 150.05) had taken 1.495 mm2 of it, and one more via leaves as little as 1.7 mm.
`legprobe.py` now names no place and no leg. It reads `tiles.L5_FEED`, the leg gate's own table, and `l5_leg_check.judge()` reads every gated
leg of a pour, on the virtual planes, with one more 0.6 mm via of another net. Two passes make the boxes:

```sh
sh tools/planner/mkbase.sh <routed board>                                                # base0/now.json
N=$PLANNER_WORK/base0/now.json; L=tools/planner/legprobe.py                              # the planner's python below
B0=$PLANNER_WORK/base0; V=tools/planner/viabar.py                                         # base0/copper.txt: the board's copper hash
for k in 0 1 2 3; do python3 $L probe $N c$k.tsv 0.25 $k 4 & done; wait                  # pass 1: a 0.25 mm grid over each fed pour
python3 $L boxes c?.tsv > c.box; python3 $V write $B0 c.box                              # viabar.txt = its boxes, named for this copper
for k in 0 1 2 3; do python3 $L fill $N f$k.tsv $k 4 & done; wait                        # pass 2: every planner node the list leaves open (15 minutes)
python3 $L boxes f?.tsv 0.02 0.05 > f.box; python3 $V write $B0 c.box f.box              # viabar.txt = both passes' boxes
python3 $L legs c?.tsv f?.tsv                                                            # per leg: least cut, points under the limit, boxes
python3 $L outside $N 0.2; python3 $L nodes $N 0.5 6000                                  # vias outside the boxes: none may fail a leg
python3 $L check $N 60 c?.tsv f?.tsv                                                     # judge() with nothing replaced, at the points nearest the limit
```

Pass 2 is there because pass 1 is not enough. The gate rasters a pour at 0.1 mm and an antipad is 1.101 mm wide, so a via takes 11 rows of
cells where its centre lies on a cell centre (a coordinate ending .x0) and 12 between two (.x5). The VBUSP legs read 2.8 mm of 2.8, so the
twelfth row fails them: along lines ONE planner node wide (a row at y 132.15 between passing rows at 132.10 and 132.20, a column at
x 132.15, diagonals). A 0.25 mm grid passes over them: with pass 1's boxes alone, 9 of 3000 nodes drawn near the boxes and 1 of 860 points
0.2 mm outside them failed a leg (2.5 to 2.7 mm), and the 31 boxes of run s7x had the same gap. Pass 2 reads the nodes four at a time
(2 x 2, the four vias at once: a pour that keeps its cut with all four antipads out keeps it with any one), and the nodes of a failing block
and those within 1.5 mm of a leg's feed vias one by one.

On the board of copper hash f3002d2cd0683f69 (9dba783):

| Pass | Points read | Reach a fed pour | Take a leg under 2.8 mm | Boxes | Area |
| --- | --- | --- | --- | --- | --- |
| 1, 0.25 mm grid | 70840 | 22888 | 4002 | 353, 0.25 mm round each point | 314.1 mm2 |
| 2, every open node (0.05 mm) | 1562532 (37869 one by one) | | 626 | 47, 0.02 mm round each run of nodes | 1.3 mm2 |

The 31 boxes of run s7x (35.8 mm2) lie inside pass 1's node for node. Pass 1's margin shuts 1944 of its 18886 passing points too.

| Leg | Cut on the board | Least cut with one more via | Points under the limit | Boxes that hold them |
| --- | --- | --- | --- | --- |
| VBUSP Q38 to U45 | 2.8 mm | 1.4 mm at (178.75, 131.00) | 3231 | 298 |
| VBUSP Q38 to U49 | 2.8 mm | 1.4 mm at (178.75, 131.00) | 1787 | 177 |
| VBUSP Q38 to U48 | 2.8 mm | 1.4 mm at (182.50, 158.00) | 1114 | 72 |
| VBUSP Q38 to U10 | 2.8 mm | 1.4 mm at (178.75, 131.00) | 2382 | 219 |
| VBUSP Q38 to U12 | 2.8 mm | 1.4 mm at (178.75, 131.00) | 2042 | 191 |
| VBUSP Q38 to U37 | 2.8 mm | 1.4 mm at (178.75, 131.00) | 1547 | 150 |
| RF_VCC L5 to U13 | 3.4 mm | 1.7 mm at (144.50, 130.00) | 187 | 26 |

A box may hold points of several legs: 400 leg boxes in all, 4628 points. The boxes hold for the copper they were measured on. A build that
puts a via of another net into a fed pour, or takes one out, moves the failing places: run both passes again on its board. The loop's own
leg gate still judges every via the plan sets, so a stale list costs tries, not a failed build.

Run s7z measured both passes again on the board of copper hash 8945b19243553f02, after `~{EFUSE_FLT}`'s via at (156.40, 119.20) went into
the VBUSP pour, and with plan pa's ten boxes out of the list (pass 2 of run s7y did not read the nodes those boxes shut):

| Pass | Points read | Reach a fed pour | Take a leg under 2.8 mm | Boxes | Area |
| --- | --- | --- | --- | --- | --- |
| 1, 0.25 mm grid | 70840 | 22888 | 4083 | 361 | 320.4 mm2 |
| 2, every open node (0.05 mm) | 1630602 (45758 one by one) | | 694 | 53 | 321.8 mm2 with pass 1's |

`viabar.txt` is these 414 boxes. Least cut with one more via: 1.4 mm on every VBUSP leg, 1.7 mm on RF_VCC, as before; points under the
limit per leg: U45 3380, U49 1898, U48 1114, U10 2495, U12 2153, U37 1658, RF_VCC U13 187 (4777 in all). `outside 0.2`: 0 of 1406 fail;
`nodes 0.5 6000`: 0 fail; `check 60`: 60 points by the gate's own grid and solver, 0 differ.

**The list names its copper (run s8a; review N, N3).** The first line of `viabar.txt` is `# copper <hash>`, the hash `tools/board_hash.py`
gives the board the boxes were measured on. `mkbase.sh` writes the hash of the board it dumps to `base0/copper.txt` and prints whether the
list is that copper's. `f9joint.py`, `gndv.py` and `gndfinger.py` stop with one line, `FAIL viabar: ...`, when it is not (`viabar.hold()`;
`plan.sh` prints the line). The boxes still answer
"one more via" only: review N found 39 of 400 pairs of open nodes that fail a leg together, and the leg gate in the loop judges those.

**The order after a build that changes copper (run s8b; review P, P6).** `mkbase.sh`; pass 1 (`probe`, `boxes`); `viabar.py write` of pass
1's boxes; pass 2 (`fill`, `boxes`); `viabar.py write` of both: the block above, line by line. Run s8a's text put both passes before the
one `write`. Pass 2 reads the nodes the list leaves open, so it then read the OLD list, and `write` named the result for the new copper.
That order now stops: `fill`, `outside` and `nodes` hold the list against the base's copper (`FAIL viabar: ...`) before they read a
node, `probe` and `fill` write `# copper <hash>` as the first line of their files, `boxes` carries it into its output and refuses files
of two coppers, and `viabar.py write` writes nothing when a boxes file names other copper than the base, or none.

**What review Q found open (run s8c; Q4).** `check` and `legs` read probe files without a look at their copper, and two files of two
coppers joined into one by hand were stamped for the first one's (a later `# copper` line was read as a comment).

| Entry point | Stops with one `FAIL` line when |
| --- | --- |
| `legprobe.py check` | its files are not of the base's copper, or name none |
| `legprobe.py legs` | its files are not of `viabar.txt`'s copper, or name none |
| `legprobe.py boxes`, `check`, `legs` | a file names a copper in any line but its first |
| `viabar.py write` | a boxes file names a copper in any line but its first |

Not closed, because it is not cheap: a row carries no copper. Rows moved by hand into a file of other copper, or a joined file whose
second `# copper` line was taken out, read as that file's copper. The README's block never joins or edits files.

**Tests of the measure (run s8a; review N, N1).** Until then the case of `planner_test.py` that named the row-wise grid never ran it:
its pour had 44 edges, and `fast_grid` rasters rows by itself only when a quarter of the edges or fewer change. The cases now use a pour of
236 edges and read `legprobe.ROWWISE` to know the path ran; `gridflow.c` is held against the gate's solver on 120 seeded random pours;
`fill` is held node for node over two windows, one at the edge of the failing places and one on a feed's via. Each of review N's five
broken variants fails a case. `legprobe.py check` on the real board stays the measure to read after a regeneration.

The measure is `judge()` with two of its functions replaced, each held to the gate's own by `legprobe.py check` and by `planner_test.py`: the
cut's value comes from `gridflow.c` (the gate's solver in python takes 2.5 s a leg and gave 19 s a point; now 0.012 s), and the grid is
rastered again only in the rows a changed edge spans. A leg whose flow on the base runs through no cell the via takes is not solved again.

## Run s7x: nets outside the planner's own scope (2026-11-30)

The planner's scope was the enable, fault, inhibit and current-monitor nets. Two settings open it to another subsystem, on frozen copper:

- `F9_EXTRA=<nets>` names more planned nets for every step of one plan (`mkbase.sh`, `keepsrefresh.py`, `plan.sh`, `vcheck.sh`,
  `emit_recipes.py`); `F9_ALONE=1` plans those nets alone, every other net being standing copper on the static maps. A plan holds 64 nets at
  most (one bit each), and the scope, the I2C plan and the FIRE lines are 47.
- The spec takes the links (`"legs"`), reserves of `defq.RES_KEEP` opened to this plan (`"open"`: boxes) and lanes held for named nets
  (`"lanes"`). `vb.py` writes the opened boxes as `open.json` and `check.py` does not count a line in one as a breach.

Links come from a spanning tree over each net's pieces, nearest pads first. `SWQ_LIM` and `SWQ_HARD` are the via limits tried in turn.

| Plan | Nets | Settings | Links closed | New vias | New mm | Virtual board | KiCad's fill | Build |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| a1 | the 20 gate, bias and sense nets of the pack, inhibit and solar sheets (34 links) | frozen, alone, 2 vias then 6, the start list measured on the base (16 keeps) | 23 of 34 | 11 | 126 | PASS | leg 2.8 mm, slots 0 | not built |
| a2 | the same | as a1 without the 11 keeps of the planned nets' own pads, two passes | 24 of 34 | 13 | 155 | PASS | leg 2.8 mm, slots 0 | b1: every gate passes, hash d43a86f5bf131c6b, 55 unconnected items (79) |

Plan a2 is a1 and HS2_G Q2.4 to Q8.3 (29 mm, 2 vias). It is group `S7XA` of `recipes_sw.py` and group `SENSE` of `buses.SW`. Left open, each
by the planner's own line: PROT_VM U31.3 to C83.1, PROT_COUT U31.2 to Q6.4 and PROT_DOUT U31.1 to Q5.4 (laid, each leaves INH_EN3's pocket
Q41.4 / R136.1 a via spot of 0.0051 mm2, where its entry holds 0.008, and the escape gate fails it; the loop took them off again); HS4_G Q38.4
to Q43.3, SOL_G3 Q40.4 to R152.1 and to R150.2, BIAS_BAT R133.2 to D20.1, SW_COM J30.2 to D21.1 and J15.1 to D21.1, TS R159.2 to TH1.1 (no
way within 6 vias on this copper).

Run s9a (2026-12-08) laid the three PROT links as group `S9A` of `recipes_sw.py` (plan c2: the three nets alone, frozen, no start list, 4 vias then
6; 22.8 mm, 4 vias), with the bound of the pocket's entry `buses.WALLED_EARLIER` "Q41.4" at 0.004 by the owner's decision of that day; the pocket
holds 0.0051 mm2. For a plan of nets outside the stock scope, set `F9_ALONE` and `F9_EXTRA` before `mkbase.sh` as well as before `plan.sh`: a base
made without them holds the pads of those nets as standing copper of another net, and every link reads "no way even across other lines" (plan c1).

### Subsystem (b), switch control: no link closes on this copper

The planner's own scope holds 16 open links on the board of build b1 (d43a86f5bf131c6b): FACE2_ENABLE U18.40 to R176.1, FACE3_ENABLE U18.59
to R177.1, PAYLOAD_PWR_ENABLE U18.63 to R180.1, `~{EFUSE_FLT}` U49.4 to U18.84, U48.6 to U18.84, U38.6 to U48.6 and U39.6 to U43.6, INH_EN1
R134.1 to J8.2, INH_EN2 R135.1 to J29.2, INH_EN3 Q3.4 to Q41.4, J15.2 to Q3.4 and Q11.1 to R136.1, ILM_F0 U50.15 to U38.7, ILM_F1 U50.16
to U39.7, ILM_F4 U50.3 to U42.7, ILM_HEATER U18.17 to U48.7.

| Plan | Settings | Links closed | The planner's line for each of the 16 |
| --- | --- | --- | --- |
| b1 | frozen, the start list measured on the base (6 keeps), 6 vias then 8 | 0 of 16 | `no way`, and `no way even across other lines` |
| b2 | frozen, no start list | 0 of 16 | the same |
| bj, for the record only | joint: the reviewed I2C and FIRE copper free to be laid again | 0 of 16 | the same |

Nothing was laid and nothing built for this subsystem. These are the 16 links plans pa to pe left open (25 of 41 closed): the copper of
subsystem (a) changed none of them, and laying the I2C copper again opens no way either.

### Subsystem (c), FC_RESET: the button, the test point and the header are joined; the MCU is not

FC_RESET planned alone (`F9_ALONE=1 F9_EXTRA=FC_RESET`) on the board of build b1, with the F.Cu way kept for it since review A5
(`defs.RES_FCRESET`) opened in the spec. Four links: SW2.A to SW2.A', TP2.1 to J16.2, SW2.A to TP2.1, U18.14 to SW2.A'.

| Plan | Settings | Links closed | New vias | New mm | Virtual board | KiCad's fill | Build |
| --- | --- | --- | --- | --- | --- | --- | --- |
| c1 | frozen, alone, 4 vias then 6 | 3 of 4 | 2 | 73 | PASS | leg 2.8 mm, slots 0 | b2: every gate passes, hash f3002d2cd0683f69, 52 unconnected items (55) |
| c2, for the record | as c1 with 6 vias then 8 | 3 of 4 | 2 | 73 | not run | not run | not built |

The link from the MCU's pin U18.14 (with R1 and C94) to the rest has `no way`, at 6 vias and at 8: it has to cross the MCU's west side. So
the reset button does not reach the MCU yet; `buses.SW_OPEN` names the MCU's piece. The laid copper is group `S7XC` of `recipes_sw.py` and
group `RESET` of `buses.SW`: 2 vias between SW2 and TP2 (50.2 mm of it on L3), and 9.6 mm beside USB_D- at under 0.31 mm in the kept lane.
The first `vcheck.sh` of c1 counted 7 breaches, each FC_RESET's own line in the way kept for FC_RESET: `check.py` now leaves out a reserve
the plan's spec opened.

## Run s7z: the links that close today, and the ground fingers (2026-12-06)

The open-links study (routing/stage6/scope2, run v0o) found four links that close on the frozen board with the bars as they stand. Plan a1
plans their four nets alone (`F9_ALONE=1`, no start list, 4 vias then 6) on the board of copper hash f3002d2cd0683f69.

| Plan | Nets | Links closed | New vias | New mm | Virtual board | KiCad's fill | Build |
| --- | --- | --- | --- | --- | --- | --- | --- |
| a1 | Net-(D1-K), Net-(D2-K), Net-(D3-A), `~{CHARGE}` | 4 of 4 | 3 | 49 | PASS | leg 2.8 mm, slots 0 | b1: every gate passes, hash cdb492c8f892657c, 48 unconnected items (52) |

The three LED links are 0.95 mm of F.Cu each. `~{CHARGE}` runs from its pull-up R70.2 to the MCU's pin U18.7 on B.Cu and L3 with 3 new vias,
two of them inside the MCU's courtyard (0.5 / 0.2); between U18 and U37 the net holds 6 vias, the limit, so it takes no via entry. The three
new vias stand in the +3V3 pour of L5 and in no fed pour, so the leg boxes stand as measured. It is group `S7ZA` of `recipes_sw.py` and group
`STATUS` of `buses.SW`.

### Ground fingers

Six card-edge ground fingers stand alone on F.Cu: J40.3 at (190.60, 141.90) and (190.60, 149.10), J41.3 at (144.30, 100.40), J42.3 at
(100.40, 144.30), J43.3 at (144.30, 190.60) and (149.10, 190.60). `gndfinger.py <tag> <out tag>` looks for one ground via for each and the
F.Cu line to it, on the virtual board of a plan, and writes the plan again with the net GND added; a finger with no site stays open and is
named. The rules are in its head: a ground via's own reading of the bars (0.21 mm of copper, 0.75 mm from another net's barrel, 0.9 mm from a
ground barrel, `buses.VIA_CLEAR` from another net's finger, out of the fed L5 pours), a 0.2 mm line that leaves the finger inwards, and no line
or via in the contact area of a card-edge part (its fingers' box, out to the tongue's tip and sides).

On the board of plan a1 no finger has a site within 5 mm of line, so none is laid. Each finger's line reaches a small pocket in front of
its inner end, walled by its neighbours' copper, and no via fits in it:

| Finger | F.Cu the line reaches | Farthest | Via sites in reach | Walled by |
| --- | --- | --- | --- | --- |
| J40.3 (190.60, 141.90) | 1.62 mm2 | 2.04 mm | 0 | VSOLAR |
| J40.3 (190.60, 149.10) | 1.69 mm2 | 2.19 mm | 0 | F0_PWR |
| J41.3 (144.30, 100.40) | 1.39 mm2 | 1.96 mm | 0 | VSOLAR, F1_SCL |
| J42.3 (100.40, 144.30) | 2.53 mm2 | 3.09 mm | 0 | F2_PWR, F2_SDA, VSOLAR, F2_SCL |
| J43.3 (144.30, 190.60) | 1.33 mm2 | 1.65 mm | 0 | F3_PWR, F3_SDA |
| J43.3 (149.10, 190.60) | 44.44 mm2 | 12.38 mm | 4101, the nearest by 8.31 mm of line in 7 pieces, via (153.25, 187.05) | VSOLAR, PAYLOAD_PWR, BIAS_BAT |

The via spots `escape_check.py` counts for these fingers (0.10 to 7.74 mm2) lie on ground copper that stands (a sibling finger's via) or are
reached across a sibling ground finger: the gate does not count ground copper as a wall. Without the contact-area rule four more fingers find a via
within 10 mm (J40.3 at 149.10, J41.3, J42.3, J43.3 at 144.30), each by 8.0 to 9.1 mm of line round the tongue's tip and over a sibling finger;
those lines are not laid. The one way that keeps every rule (J43.3
at 149.10, 8.31 mm) is longer than the 5 mm the tool takes (`GNDF_REACH` sets another length for a measure) and is not laid either: the
sibling fingers' lines are 1.8 to 2.2 mm of 0.25 or 0.3 mm line. `emit_recipes.py` does not write the net GND yet, and `joints.py` counts
two pairs of standing ground lines once GND is a planned net; both wait for the first plan that holds a finger.

## Run s7z: the two bars that were stricter than their gates (2026-12-06)

The open-links study (routing/stage6/scope2, runs v1b, v2b, v3b, v3o) measured two bars that refuse copper their gates pass. Each alone
closes no link; both set to the gate's reading close one.

- **The ten boxes of plan pa.** `viabar.txt` began with ten hand-drawn boxes (run s7u): the RF_VCC pour and its surroundings
  (125..140, 122..136), (150..158, 117.6..123.5) and (147.9..148.6, 107.4..108.5), 253.2 mm2 in all. The leg gate
  measures a cut; a box is no measure. They are gone, and the list is the measured leg boxes alone. Three places they shut where one
  more via takes no leg under the limit are a case of `planner_test.py`.
- **The plane web.** A via kept 1.30 mm (centre to centre) from another net's barrel, so that the two antipads leave a 0.2 mm web in
  the planes. DRC asks 0.2 mm of copper, 0.80 mm. `cal.GATE` web is now that, the static map's web reason and the plan's own via web
  (`planlib.WEB`) read it, and `check.py` prints the least web without judging it. A merged antipad is a slot in a plane: the slot gate
  and the leg gate judge every new via on the virtual board, in the loop and in `vcheck.sh`, and `kfill.py` on KiCad's fill.
  `F9_CAL=stock` still gives 1.30 mm. `gndv.py` keeps its own 1.30 mm for the ground vias of re-laid I2C nets (not changed here).

| Plan | Settings | Links closed | New vias | New mm | Virtual board | KiCad's fill | Build |
| --- | --- | --- | --- | --- | --- | --- | --- |
| b1 | the planner's own scope (16 open links), frozen, no start list, as study run v3b | 1 of 16: `~{EFUSE_FLT}` U39.6 to U43.6 | 3 | 56.3 | PASS | leg 2.8 mm, slots 0 failures | b2: every gate passes, hash 8945b19243553f02, 47 unconnected items (48) |

The link's vias stand at (151.95, 115.80), (156.40, 119.20) and (181.85, 117.70). The first is 0.838 mm from F1_SDA's barrel and
0.920 mm from Dir_Chrg_In's: the three antipads merge into one slot of 2.68 mm2 at (150.59..152.50, 114.45..116.80) on the planes
(`kfill.py --slots`), and no line of another net crosses it (slot gate 0 failures). The second stands in the VBUSP pour of L5, inside
one of the ten boxes that went: every gated leg still reads 2.8 mm of 2.8, and the leg boxes are measured again on the built board
("Leg boxes", the last table). The fault chain's worst link is still U18 to U43 at 7 vias, the bound of its entry in `buses.SW_VIA_WAIVER`; no entry
changed. `buses.SW_OPEN` names two pieces less one: the MCU's piece and the first are one. The other 15 links of the scope have no way
or are taken off by the escape gate (FACE2_ENABLE, PAYLOAD_PWR_ENABLE, INH_EN3 J15.2 to Q3.4), as in the study.

## Plane bounds: the size of what vias cut out of a plane (run s8a, 2026-12-06; review P's fixes, run s8b; review Q's, run s8c)

Review O, O1: at the 0.80 mm web the slot gate failed a slot only where a line of another net crossed it, and the leg gate reads VBUSP
and RF_VCC only. A row of vias 0.80 to 1.29 mm apart could cut L2 or L4 through, or neck the +3V3 pour, wherever no line crossed.
`plane_slot_check.bounds()` bounds it, and one function reads both the planner's virtual planes (`planes.py`: in the loop, in
`vcheck.sh`) and KiCad's fill (`route.sh`, `kfill.py`).

**It reads the vias, not the hole they end up in (review P, P1).** Run s8a read the holes of a plane that hold vias and no
through-hole pad. A row that opened to the plane's outer edge is no hole, and a row that merged into a through-hole pad's void was
skipped: 8 vias from (101.20, 165.65) cut 6.7 mm into L2, L4 and the +3V3 pour, 39 vias along y 187.00 cut 31.5 mm, and both
passed every plane gate. Now a CUT is what the merged antipads of vias take out of a plane, whatever else that void touches:

1. Every via that does not stand in the plane's copper has the circle of its antipad (land radius + 0.25 mm, and 0.006 mm for the
   way KiCad draws it).
2. Circles under the zones' least width (0.2 mm) from each other merge, as the filler prunes the web between them.
3. What is left after the plane's copper is taken off is the cuts. In open copper a cut is the hole itself: on the board all 551
   holes of vias alone on L2 and all 515 on L5 are cuts with the same vias and the same area (to 0.005 mm2).
4. A cut none of whose vias has copper at its antipad cuts nothing and is not read (six on L5, where the layer holds no pour).

| Rule | Fails when | Bound (`plane_slot_check.BOUND`) |
| --- | --- | --- |
| Slot | one cut with two or more vias is over the area or the length | `area` 4.0 mm2, `length` 4.0 mm |
| Row | cuts joined through webs under `neck` are together longer than `row` | `neck` 0.30 mm, `row` 6.5 mm |

**A length is the longest extent in any direction (`caliper()`; review P, P2).** Run s8a read the longer side of a box, which let a
row at 45 degrees run 8.7 mm under the bound of 6.5.

**The four numbers are proposals for the owner.** They stand in one table, `BOUND`, with the reason beside each. A slot or row that
stood over a bound when the rule was made is in `NAMED` with its measure and its reason: it fails when it grows past the measure, when
its entry is not needed, and when its entry gives more than the board holds (0.05 mm2 or mm of slack). In the planner's loop a link
whose via makes or grows a slot or row past a bound comes off, as for a crossing; so does a link that takes a via off a named item
(the entry then gives more than the board holds: the loop, `vcheck.sh` and `route.sh` all fail it, review P, P3). An entry that a
plan makes needless is printed and left to the emitter.

A least width for every single web cannot be a rule on this board: 202 of the 529 voids of vias alone on L2 stand with a web under
0.25 mm (the stock 1.30 mm bar left exactly 0.2 mm), and one thin web between two antipads sends no current far round. What cuts a
plane is a run of them. So `neck` says which webs count as no plane, and `row` bounds the run.

Measured on the board of copper hash 8945b19243553f02 (KiCad's fill; the virtual planes of its dump print the same lines):

| Plane | Vias not in the plane's copper | Cuts | Slots | Largest slots without a name | Rows at 0.30 mm | Longest rows without a name |
| --- | --- | --- | --- | --- | --- | --- |
| L2, L4 (each) | 619 | 561 | 37 | 2.94 mm2, 3.71 mm | 82 | 6.35 mm |
| L5 (three pours) | 752 | 600 | 84 | 3.70 mm2, 3.94 mm | 78 | 6.27 mm |

Named (eleven entries; every via of every one stands on f80a39a and on 010dd67, the boards of reviews N and O):

| Plane | Item | Measure | Why it is over |
| --- | --- | --- | --- |
| L2, L4 | slot, four +3V3 vias in a column at x 115.10 | 3.95 mm2, 4.70 mm | length (named in run s8a) |
| L5 | slot, six ground vias at y 140.55, x 160.25 to 165.50, with `~{CHARGE}`'s | 6.71 mm2, 6.55 mm | area and length (run s8a; 6.45 mm by box) |
| L5 | slot, six vias round (131, 171) | 5.57 mm2, 5.12 mm | area and length (run s8a; 4.40 mm by box) |
| L5 | slot, ten ground vias at y 140.55, x 145.80 to 155.25, with `~{CHG_INT}`'s | 10.58 mm2, 10.55 mm | P1: it opens into the gap between the +3V3 and VBUSP pours |
| L5 | slot, the charger's six vias (SW2, GND, SW1) at (156.70 to 158.90, 133.70 to 134.65) | 5.36 mm2, 3.39 mm | P1: area; between the same two pours |
| L5 | slot, five vias (two VSOLAR, two GND, F2_PWR) at (102.10 to 103.18, 145.48 to 149.10) | 4.56 mm2, 4.86 mm | P1: it opens to the +3V3 pour's west edge |
| L2, L4 | row, the SDA column of the I2C fan-out, nine vias | 10.32 mm | length (run s8a; 10.25 mm by box) |
| L5 | row, the SCL column of the I2C fan-out, six vias | 7.66 mm | length (run s8a) |
| L2, L4 | row, eight vias on a diagonal, (175.25, 124.90) to (180.50, 120.14) | 8.19 mm | P2: 6.35 mm by box |
| L5 | row, the same diagonal without its +3V3 via, seven vias | 6.94 mm | P2: 5.65 mm by box |
| L5 | row, eight vias in five cuts, (150.60, 170.62) to (155.47, 174.02) | 7.06 mm | P2: 6.18 mm by box |

**The crossing rule reads the same cuts (run s8c; review Q, Q1).** `judge()` failed a line of another net over or under a slot, and
a slot was a hole of a plane that holds two or more barrels. A cut that opens to the plane's outer edge, to the gap between two pours
or to a void over 200 mm2 is no hole. Two vias 1.25 mm apart with a line of another net between them failed in open copper and
passed 0.70 mm from the plane's west edge, on both readings. `judge()` now takes every cut of two or more vias that no slot holds as
a slot too (`open_cuts()`; a cut inside a slot is judged once, as that slot), by the same limits: 0.05 mm of a foreign line's centre
line fails, 0.5 mm of an own net's line that meets no barrel warns.

| Plane | Slots (holes with two or more barrels) | Cuts of two or more vias that no hole holds | Standing lines of another net over one |
| --- | --- | --- | --- |
| L2, L4 (each) | 53 | 0 | 0 |
| L5 (three pours) | 79 | 23 | 1, named |

The one standing line is in `NAMED_CROSS`, with its measure and reason, by the rules of `NAMED`: it fails when the net's centre line
in that cut grows past the measure, when the entry is not needed, and when the entry gives more than the board holds (0.05 mm of slack).

| Plane | Line | Measure | Why it stands |
| --- | --- | --- | --- |
| L5 | `F2_SCL` on B.Cu, (102.54, 145.69) to (103.60, 146.75), over the named slot at (102.40, 147.50) | 0.34 mm (entry 0.35) | the slot opens to the +3V3 pour's west edge, so no hole held it; it stood at f80a39a and 010dd67. FOR THE OWNER: keep it or lay `F2_SCL` again |

Limits. A cut is read only when copper stands within 0.01 mm of the circle of land radius + 0.25 + 0.006 mm round one of its vias
(`TOUCH`; review Q, Q5, read in the code, not measured). A via that the filler clears by more than that, for example one of a net
class with a clearance over 0.26 mm, would have no copper there, and its cuts would be read by neither the bounds nor the crossing
rule, with no line printed. The project has one net class at 0.2 mm and plane zones at 0.25 mm, so no such via exists today: look at
`TOUCH` before a wider class is added.
Two slots that stand one behind the other with a web of 0.30 mm or more between them are no row, however long the wall
(review P, P4: the owner's call). A cut is bounded; the void it opens into is not counted with it (review Q, Q2: the owner's call). A row is cuts joined through copper webs: two cuts that face each other across a void are joined
when the void is narrower than `neck`. The leg gate, not this rule, judges what a via does to a fed pour.
`python3 tools/plane_slot_check.py <board> --list` (KiCad python) prints the counts, the largest and each named item.

## Run s9b: a line of the pack stage laid again, and a wider line (2026-12-09)

Study step D (routing/stage6/scope2, runs pk6b, pk6o, pko): PACK-, the reference of the inhibit drivers, ran two 0.25 mm lines on L3 that the
pack stage had searched, and the study read them as the wall of 19 open links. Two things were missing to plan them again.

- **A net laid wider than 0.2 mm.** `F9_WIDE=<net>=<mm>` (one width, over 0.2 and under 0.3 mm; set it for every step, `mkbase.sh` too, like
  `F9_EXTRA`). `mkbase.sh` then writes a second set of static maps for that width (`gate_w.npz`: `gridr.py` with `F9_HALFW`), the search reads
  them for the named net, keeps it out of the MCU's escape area and 0.2 mm round it (a line is 0.15 mm wide inside), and reads the other planned
  nets' copper and pads at the wider line's own distance (`Plan.occ_wide`: their stamps made again for its half width; a frozen plan only).
  `check.py`, the virtual board and `emit_recipes.py` hold the line at its width. Two earlier forms are in the run's trail: one node grown round
  every shut cell cost PACK- a via at tight places and let it into the 0.15 mm region; one node more to planned nets alone shut it out at Q11.1.
- **Copper of an earlier stage taken off by the pass that lays it again.** `recipes_sw.OFF` names, group by group, segments and vias of an earlier
  stage in the groups' own form (frame of U18), to the nm: a searched stage's copper stands off the 0.1 um lattice of drawn copper.
  `route_recipes.py --sw` takes exactly those off before it lays the groups; a listed item that is not on the board is a drawing error, unless
  the board holds the group's copper already. The planner reads such a plan from a what-if base: the dump of `mkbase.sh` with the listed copper
  taken off (scratch/s9b/drop.py), and `kfill.py` is given the dump as it stood (`now_orig.json`) so that KiCad's fill takes it off too.

Measured on the board of copper hash d12011c1849fa465 (44 open links), every plan frozen, no start list, 4 vias then 6, PACK- at 0.25 mm:

| Trials | Off the base | Order | PACK- | Other links laid |
| --- | --- | --- | --- | --- |
| o2, o4 | both L3 runs | the other nets first | NOT whole: R134.2 to D21.2 has no way, also across other lines | 6 (o2), 6 (o4) |
| o1, w1, z1, z2 | both L3 runs | PACK- first | whole, 72.5 to 73.0 mm, 6 vias between its farthest parts (both runs moved) | 4: HS4_G, SOL_G3 x2 (34.0 mm and 3 vias, 2.1 mm), RX0 to J18.6 (76.4 mm, 2 vias) |
| w5 | both L3 runs | RX1, PACK-, RX0, SW_COM | whole, 6 vias | 4: RX1 in place of RX0 |
| w6, w7, v6 | both L3 runs | HS4_G, SOL_G3, PACK-, then the rest | whole; the south run comes back in its own lane (2 vias), the north-east link takes 4 | 4: HS4_G, SOL_G3 x2 on F.Cu, RX0 to D2.2 (67.5 mm, 6 vias) |
| j1 | both L3 runs, with the stock scope (64 nets) | PACK- first, 6 vias then 8 | NOT whole | INH_EN3 J15.2 to Q3.4 with rip-up; FDCAN1_RX at 8 vias |
| y1 | both L3 runs, all 29 open nets | switch control first | NOT whole: no way beside INH_EN3 J15.2 to Q3.4 | |
| f1, built | the north-east run alone | as w6 | whole: Q11.2 to Q10.2 26.6 mm, 4 vias; Q43.2 to Q10.2 9.0 mm of F.Cu | the same 4 as w6 |

No trial with PACK- whole closed more than four other links, and the study's estimate was five. The south run (27 mm under the MCU's south
edge) is the one way west to east there: SW_COM, RX0 and RX1 close together only without it (o2), and INH_EN3's link from J15.2 only with PACK-
at 5 vias (j1, read from its worst count), over 6 with the north-east link. Moving it buys a swap of one RX0 link for the other, so plan f1 leaves it where
it was reviewed and takes off the north-east run alone (14.4 mm of L3, 2 vias, with 17.7 mm of F.Cu at its ends). Plan f1 is group `S9B` of
`recipes_sw.py` with its `OFF` list, 44 -> 40 open links. PACK- is in no group of `buses.SW`: the via walk of `bus_report.py` cannot read its
pour over Q41 and Q3, so `buses.SW_WHOLE` holds it whole by KiCad's connectivity.

Four of the new vias stand at the edge of the VBUSP pour of L5 (HS4_G's at (178.95, 144.25), RX0's at (173.65, 157.55), (178.70, 147.65) and
(178.70, 145.95)); every gated leg still reads 2.8 mm of 2.8. The leg boxes were measured again on the built board (copper hash
522acae16fb28ea8): pass 1 372 boxes, both passes 426 (414 before); least cut with one more via 1.4 mm on every VBUSP leg and 1.7 mm on RF_VCC,
as before; points under the limit per leg: U45 3400, U49 1918, U48 1114, U10 2515, U12 2173, U37 1678, RF_VCC U13 187 (4797 in all).
`outside 0.2`: 0 of 1457 fail; `nodes 0.5 6000`: 0 fail; `check 60`: 0 differ.

## Run s9c: the conditions of reviews S and T, tools and text only (2026-12-09)

No copper moved (copper hash 522acae16fb28ea8 before and after).

| Finding | What holds it now | Where |
| --- | --- | --- |
| T1: `recipes_sw.OFF` could take off copper of any net with 0 FAIL lines | an OFF item may name copper only of a net in `buses.SW_WHOLE` or in a group of `buses.SW`; any other net fails the pass before it touches copper, and the board is not written | `route_recipes.py --sw` |
| T3: PACK-'s vias were printed, not held | the `SW_WHOLE` entry is (vias on the net, why): PACK- 6. More fails; fewer fails until the entry names the new count | `buses.py`, `bus_report.py` |
| T8: the case "run again on the routed board" passed on a pass without OFF | the second pass prints how many listed items are off the board already (15), and the case reads that line | `route_recipes.py`, `gates_test.py` |
| S1: U31.1's name and figure were tested as two substrings | `on_one_line()`: both on one line of the gate's output | `gates_test.py` |
| S2: the Q41.4 entry put 0.0084 mm2 in the band at Q41 | text only, bound 0.004 as decided 2026-12-08: the band held 0.0051 mm2 before and after; the 0.0084 mm2 was a sliver between U31's pad rows 4.3 mm north; the pocket is 5.62 mm2 (7.27 before run s9a) | `buses.py` |

**Routing debt named by review T (T2): RX0 U18.69 to D2.2.** 67.5 mm and 6 vias (the limit, no entry) for an LED tap, while the data link U18.69 to
J18.6 is open. It is the first copper to take off if a plan needs room from (173.65, 157.55) to (187.20, 113.75): its lines in `S9B`, the group
`UART` and the RX0 entry of `SW_OPEN` go together (41 open, 879 vias, the L5 slot at (174.20..176.55, 148.10..151.25) back at 2.63 mm2; review
T's figures, not built). The note stands in `buses.SW_OPEN["RX0"]`, which the bus gate prints.

## Run s10a: review U's condition, and the slot retry (2026-12-09)

**Review U, U1: an OFF item names copper only of a net its own group lays copper of.** A group of `buses.SW` holds a net's pads, not its copper.
Five F.Cu segments of `~{EFUSE_FLT}` (3.886 mm, the escape of pad U38.6, a pad `SW_OPEN` names open), named in `recipes_sw.OFF` under group
`s9b`, came off and were not laid again, with 0 FAIL lines in every gate. `route_recipes.py --sw` now fails such an item before it touches
copper, one FAIL line an item, and does not write the board: `s9b` lays no copper of that net. The 15 standing items name PACK-, which `s9b`
lays again. What it does not hold: a group that lays copper of a net may still name any copper of that net; whether the net's pads stay joined
is then the bus gate's to say, and a piece that joins no two pads of the tables is held by the fan-out gate (an MCU pin's stub) or by nothing.

**The slot retry (item J3 of the open-links study, routing/stage6/scope3).** Until this run a link that the plane slot gate refused came off and
stayed open. `retry.py` holds what the loop does with a refused link, and `f9joint.py` takes every link through `retry.judged()`: a way is laid,
the gates judge the plan as it then stands, and the link stays only when they name nothing. After a refusal the way is off again. `slot_of()` reads
the slot's box, and the layer and net of the line across it, from the gate's own FAIL line; `slot_bars()` gives the bars for the next search:

| The slot gate's line | Bar for the next search |
| --- | --- |
| the link's own line runs across a slot | that layer is shut to lines within 0.1 mm of the slot's box |
| another net's line across the cut that the link's via made, or a slot over its area or length bound | each via of the try within an antipad's reach of the box: a disc of 0.15 mm, then 0.3 mm (`S7_LEGDISC`), then the box with 0.6 mm round it, as for an L5 leg cut |
| a row over its length bound; an entry that gives more than the board holds | none: the link stays open |

A bar is no judgment: the way found after it goes through the same gates, and one they refuse comes off like the first (`planner_test.py`, the
"slot retry" cases, with the slot gate itself as the judge). Bars stay for the rest of the plan (`legbars` in the report). `S7_SLOTRETRY=0` gives
the loop as it was. A row is not retried: its box is the whole row's, and the last bar would shut that box to vias for the rest of the plan (plan
jn below: FACE3_ENABLE's row refusal ended with (153.2..157.1, 169.8..172.7) barred).

`SWQ_NETLIM=net=6:8,...` gives a named net its own via limits in place of `SWQ_LIM` and `SWQ_HARD` (`buses_lim.named()`, 8 at most). The study
planned the enable, fault and inhibit lines at 6 then 8 beside the other open nets at 4 then 6, and its run jt1 cannot be made again without the
setting. A link laid over the gate's limit still needs its named entry in `tools/buses.py`.

Measured on the board of copper hash 522acae16fb28ea8 (40 open links), no start list, 4 vias then 6. None of these plans is built.

| Plan | Settings | Links closed | Slot refusals (searched again) | Reviewed nets laid again | New mm, vias | `vcheck.sh` |
| --- | --- | --- | --- | --- | --- | --- |
| xold, x0, xs | frozen, the 26 open signal nets alone (32 links): the tools of a47c561, retry off, retry on | 0 of 32; the three logs are equal line for line | 0 | none | 0 | not run |
| j0 | joint, two passes: the stock scope and the 15 other open nets (62 nets, 58 links); retry off | 3: Net-(IC3-EVI) R14.1 to TP6.1, RX1 U18.24 to J18.10, and in pass 2 SW_COM J30.2 to D21.1 | 15 (0) | SDA1, `~{MUX_RESET}` | 381, 19 | PASS |
| jr | as j0 with the retry on and the study's `SWQ_NETLIM` (seven nets at 6:8) | the same 3 links, all in pass 1 | 11 (3; SW_COM's ends in the link) | BATT_SCL, SDA1, `~{MUX_RESET}` | 475, 25 | FAIL: 1 clearance breach |
| jn | as j0 with the retry on and rows retried too (not kept) | 4: `~{EFUSE_FLT}` U49.4 to U18.84, BIAS_BAT, SW_COM J30.2 to D21.1, Net-(IC3-EVI) | 9 (9) | BATT_SCL, BATT_SDA, F0_SDA, SCL0, SDA1 | 983, 38 | not run |

Plan jr is the study's run jt1 item for item (tracks, vias, links, held spots, bars) and its log line for line. **It fails the virtual board,
which the study did not run:** BATT_SCL laid again leaves pad U35.1 from (173.20, 143.05), 0.1 mm west of where its reviewed line left
(173.30, 143.05), and its F.Cu line to (174.15, 142.10) stands 0.175 mm from the ground pad U35.2 (`check.py`, 1 breach; the netclass asks 0.2).
The clearance check runs in `vcheck.sh` only, not in the loop ("Not modelled"), so the loop took the link that moved BATT_SCL. Why the search
left the pad from a node 0.275 mm from the neighbour pad's copper was not traced, and nothing is fixed here: read `vcheck.sh` before any use of a plan.

**The joint re-plan: three links, with SDA1 and `~{MUX_RESET}` laid again (plan a4, group `S10A`).** The study's run jt1 closed SW_COM J30.2 to
D21.1, Net-(IC3-EVI) R14.1 to TP6.1 and RX1 U18.24 to J18.10 by laying BATT_SCL, SDA1 and `~{MUX_RESET}` again. It is not built: plan jr above
is jt1 and fails `vcheck.sh` at BATT_SCL. Plan j0 closes the same three links with BATT_SCL where it was reviewed, so the built plan has its settings:
joint, the stock scope and the 15 other open nets (`F9_EXTRA`), no start list, 4 vias then 6, two passes, `S7_SLOTRETRY=0`.

| Plan | Settings | Result |
| --- | --- | --- |
| a3 | j0's, on the tree's tools | j0 item for item. `vcheck.sh` PASS twice, `gndv.py` 0 new ground vias, `kfill.py` 0 failures. The preflight (below) fails one gate of the build: `fanout_report.py --check`, 7 lines on 2 pins |
| a4, built | a3 with 16 via lanes in the spec (below) | the same three links; `vcheck.sh` PASS, `kfill.py` 0 failures, preflight 0 FAIL lines in every gate; build b1 below |

**The gate the planner does not mirror.** `fanout_report.py --check` fails a drawn escape of `MCU_FAN` that stands in one hole of a filled plane
with a barrel of another net. Since run s7z the planner's via web is DRC's 0.80 mm, and neither the loop nor `vcheck.sh` runs that gate. Plan a3
set SDA1's via at (160.60, 151.30), 1.12 mm from BOOT0's escape (159.85, 150.47), and `~{MUX_RESET}`'s at (165.15, 171.00), 0.85 mm from
OSPI_IO2's (165.75, 171.60). No tool is changed for it here. Plan a4 holds a via lane round each of the two escapes (spec `"lanes"`: eight boxes
that stand in for a disc of 1.30 mm and leave SDA1's reviewed site at (160.80, 151.40), 1.33 mm from BOOT0's escape, open). SDA1's via then
stands at (160.90, 151.30), 1.34 mm from BOOT0's escape, and `~{MUX_RESET}`'s at (167.85, 172.85). Before the next plan that sets vias near the
MCU: bar every drawn escape in the planner, or run the preflight. Scripts in scratch/s10a: `gen_lanes.py` (the lanes), `fancheck.py` (a plan's
vias under 1.30 mm from a drawn escape of another net), `preflight3.sh` with `dropi2c.py` (on a copy of the committed pair the reviewed copper
of the nets laid again comes off, the I2C and switch control recipe passes lay the plan, and every gate that reads copper runs; 2 minutes).

Build b1 (cache off): 0 FAIL lines, DRC 0 not excluded (66 excluded, pairing 66 of 66), copper hash 49018c9dbd37906e (522acae16fb28ea8 before; the
preflight's copy read the same hash), 37 unconnected items (40), 895 vias (885); two more builds give the same board. Against a47c561 exactly
five nets differ (`netdiff.py`):

| Net | Before | After | Vias between two parts (on the net) |
| --- | --- | --- | --- |
| SW_COM, link J30.2 to D21.1 | 34.1 mm, D21.1 and J15.1 open | 105.1 mm (the link 71.0 mm: F.Cu 56.2, L3 14.9; 3 vias); J15.1 open | 3 (3) to 5 (6) |
| Net-(IC3-EVI), link R14.1 to TP6.1 | 1.6 mm, open | 78.3 mm, whole (the link 76.7 mm: F.Cu 20.7, L3 55.9; 4 vias) | 4 (4) |
| RX1, link U18.24 to J18.10 | 0.4 mm, open | 37.3 mm, whole (the link 36.9 mm: F.Cu 7.7, L3 23.8, B.Cu 5.3; 3 vias) | 4 (4) |
| SDA1, laid again | 138.3 mm (F 23.0, L3 21.8, B 93.5) | 136.7 mm (F 22.6, L3 20.3, B 93.8); 124.0 mm of it new, 3 vias moved | 6 (7), as before |
| `~{MUX_RESET}`, laid again | 68.1 mm (F 4.0, L3 48.6, B 15.5) | 68.1 mm (F 3.2, L3 54.5, B 10.3); 65.6 mm of it new, 4 vias moved | 5 (5), as before |

`bus_report.py --check` passes with no entry changed: SDA1 58 pF and 231 ns before, 58 pF and 230 ns after; `~{MUX_RESET}` 29 pF and 115 ns
before and after (the gate's own estimates, 4.7 k). `~{MUX_RESET}` now runs 0.3 mm beside OSPI_IO2 (limit 5 mm) and 2.5 mm beside BATT_SDA.
BATT_SCL and BATT_SDA are not touched. PACK- is whole at 6 vias. Net-(IC3-EVI) runs beside F1_SDA 8.4 mm, F4_SDA 5.6 mm and SDA_Top 5.2 mm at
under 0.31 mm (printed by the bus gate, which passes). The tables: `buses.SW` group `UART` gains RX1, a new group `RTC` holds Net-(IC3-EVI),
`SW_OPEN` names SW_COM open at J15.1 alone. No bound, waiver, via entry, escape entry or named plane item is changed or added.

Slots of merged antipads: L2 and L4 43 to 47, L5 90 to 91; rows on L2 and L4 82 to 83; none over a bound, no line of another net across one
(`gates_test.py` names the new ones). Grown: the L5 slot at (122.95..125.10, 155.75..159.55) holds the vias of Net-(IC3-EVI) and SDA1 as its
third and fourth barrels, 3.67 mm2 and 3.97 mm long (1.93 mm2 and 2.39 mm; bounds 4.0 and 4.0), and its row is 5.59 mm2, 5.30 mm (3.85, 3.84;
bound 6.5); the row at (161.97..164.40, 171.50..174.70) holds RX1's via as a sixth, 4.93 mm2 (4.09). Via spots of open pads that shrank (the
escape gate's figure): PAYLOAD_PWR_ENABLE R180.1 with U44.2 3.47 to 0.079 mm2 (the gate asks 0.05; SW_COM's F.Cu line 3.5 mm west of the
pads cuts the pocket's reach from 64.2 to 14.9 mm2); TX1 U18.23 3.20 to 1.67; FC_RESET's MCU
piece 2.02 to 1.28; ILM_HEATER U18.17 3.20 to 2.08; WDT_WDI U18.1 and FDCAN1_RX / TX 2.54 to 1.88; SPARE_PA4 3.65 to 2.63; TX0 J18.5 and RX0
J18.6 15.72 to 14.31; TX1 J18.9 22.12 to 20.00; the pull-up's piece of `~{EFUSE_FLT}` 69.8 to 50.7.

The leg boxes are measured again on the built board (copper hash 49018c9dbd37906e; two vias of Net-(IC3-EVI), (126.65, 129.15) and (130.05, 122.15),
stand within 0.75 mm of the VBUSP pour): pass 1 373 boxes, both passes 427 (426 before); least cut with one more via 1.4 mm on every VBUSP leg and
1.7 mm on RF_VCC, as before; points under the limit per leg: U45 3407, U49 1918, U48 1114, U10 2515, U12 2173, U37 1678, RF_VCC U13 187 (4804
in all). `outside 0.2`: 0 of 1457 fail; `nodes 0.5 6000`: 0 fail; `check 60`: 0 differ.

## Run s10b: the MCU fan-out gate in the loop, the preflight in the tree (review V, V5 and V6; 2026-12-10)

**The fan-out gate.** `fanout_report.py --check` fails an escape via of the MCU whose antipad merges with a barrel of another net (its computed
web: land + 0.15 mm inside U18's courtyard box, + 0.25 outside), and a drawn escape of `MCU_FAN` that stands in one hole of the L2, L4 or L5 fill
with a barrel of another net. Neither rule was in the loop or in `vcheck.sh`; plan a3 of run s10a passed `vcheck.sh` twice and failed this gate in
its preflight. `planes.py` now holds both rules, in the gate's own words, on the virtual planes. The escapes are the gate's own table on the base
board: `mkbase.sh` writes it as `base0/fan.log`. `vcheck.sh` reads the count ("MCU fan-out" in its verdict) and the loop refuses a link that fails
either rule. `retry.place()` then gives a box 0.7 mm a side round each escape named, and `retry.bars()` bars the link's vias in it as for a leg cut
(a disc of 0.15 mm, then 0.3 mm, then the box with an antipad's reach, 1.30 mm round the escape). The 16 via lanes of plan a4 (scratch/s10a,
`gen_lanes.py`) stand in for those bars: they are not brought into the tree.

Measured with plans a3 and a4 of run s10a on a base of their own copper (522acae16fb28ea8; the gate's lines from the preflight of run s10a):

| Plan | The build's gate (preflight) | `planes.py` now | `vcheck.sh` before | `vcheck.sh` now |
| --- | --- | --- | --- | --- |
| a3 | 7 FAIL lines on 2 pins | 8 FAIL lines: the gate's 7, and a ground via (161.55, 150.40) in BOOT0's L5 hole, where KiCad's fill keeps a web | PASS | FAIL, MCU fan-out 8 |
| a4, built | 0 | 0 | PASS | PASS |

**The preflight.** `preflight.sh <name> <nets>` and `dropblobs.py` are run s10a's `preflight3.sh` and `dropi2c.py` without their paths. On the
unchanged board of b508bf9 (`-`, no net) the recipe passes leave copper hash 49018c9dbd37906e as it was and every gate gives 0 FAIL lines. A gate
that exits non-zero with no FAIL line counts as a failure.

**The retry's wiring (V5).** `f9joint.py` reads `S7_SLOTRETRY` through `retry.on()`, the place to bar through `retry.place()` and the bars through
`retry.bars()`; `legbar()` and `slotbar()` are gone. The cases of `planner_test.py` drive the same three functions. One more case reads
`f9joint.py` itself (Python's `ast`): `SLOTRETRY` is `retry.on(os.environ)`, `oracle()` calls `retry.place()`, `refuse()` calls `retry.bars()`.
Each piece undone in a copy of the tools (scratch/s10b/rev_u1.sh):

| Piece undone | planner_test |
| --- | --- |
| `SLOTRETRY` read in `f9joint.py` with a default of off (review V's revert) | 1 failed |
| `retry.on()` with a default of off | 4 failed |
| `oracle()` gives no place; `refuse()` sets no bar | 1 failed each |
| the fan-out rules give nothing | 3 failed |
| the web rule gives nothing | 1 failed |
| `retry.place()` gives no box for the fan-out gate | 2 failed |

## Run s10b, unit 2: the TP6 link off, the fault line's link to the MCU laid (review V, V1; 2026-12-10)

Review V found that the link Net-(IC3-EVI) R14.1 to TP6.1 of plan a4 (a test point, 76.7 mm, 4 vias) held the one corridor in which
`~{EFUSE_FLT}` U49.4 to U18.84 finds a way. Group `S10A` of `recipes_sw.py` loses that link and `buses.SW` its group `RTC`. Plan e1 lays the
fault line's link: frozen, the link alone (`SWQ_ONLY`), on a base with the TP6 link's 22 lines and 4 vias taken off the dumps
(review V's `off_evi.json`, `scratch/s9b/drop.py`), no start list, 4 vias then 6, `S7_SLOTRETRY` on (the default). It is review V's plan v2
item for item: 77.4 mm (L3 43.4, B.Cu 34.0), 2 vias (126.50, 158.30) and (132.65, 122.95). `vcheck.sh` PASS with MCU fan-out 0. Group `S10B`.

The chain's worst link is still U18.84 to U43.6 at 7 vias, under its entry of run s7w (7 of 8; Michael's allowance of 11-30: 8 vias on enable and
fault lines). `viacount.py` asked a named entry for it: it held a copy of two entries (SDA0, FACE4_ENABLE). It now reads `buses.I2C_VIA_WAIVER`
and `buses.SW_VIA_WAIVER`.

Build b2 (cache off): 0 FAIL lines, DRC 0 not excluded (66 excluded, pairing 66 of 66), copper hash 56cf32bda5cab3a0 (the preflight's copy read the
same), 37 unconnected items (37), 893 vias (895); two more builds give the same board. Against b508bf9 two nets differ: Net-(IC3-EVI) 78.3 to 1.6 mm
(4 to 0 vias) and `~{EFUSE_FLT}` 319.1 to 396.5 mm (23 to 25 vias). The L5 slot at (122.95..125.10, 155.75..159.55) of review V's V2 is 2.86 mm2 and
3.28 mm (3.67, 3.97); on L2 and L4 its slot is 1.89 mm2 (2.69). One more L5 slot (91 to 92): the fault line's via (126.50, 158.30) with a ground
barrel, 1.90 mm2 and 2.11 mm. `~{EFUSE_FLT}` stands in 3 pieces: the chain with the pull-up, and the loose pads U38.6 and U48.6.

## Run s10b, unit 3: the 0.15 mm class of the named open nets (Michael's ruling of 12-10; 2026-12-10)

Michael's ruling (relayed by the project's coordinator session as his): 0.15 mm track and 0.15 mm clearance for the NAMED OPEN NETS ONLY, 0.2 mm for
every other net. One list, `buses.NARROW_NETS`: the 27 nets with an open link after unit 2 (GND's six fingers left out: they stay open by the
agreement of 12-08, and the rule would reach every ground via and pad). The `.kicad_dru` holds two rules named `buses.NARROW_RULE` after the MCU
rules: track width 0.15 mm for those nets, and clearance 0.15 mm between an item of those nets and any item that is not a zone (a pour keeps its own
clearance, so no plane or pour fill changes). `bus_report.py --check` fails when either rule names other nets than the list, and when a track of a
listed net is under 0.15 mm.

The planner: `cal.linew()` gives 0.15 mm for a listed net; `gridr.py` makes a third set of track maps (`RTN`): the MCU area's maps inside it,
tracks, vias and pads at 0.15 mm outside it, pours at 0.2 mm; `planlib.py` reads them for a listed net. Vias of a listed net keep 0.2 mm, and two
planned nets keep 0.2 mm between them (both allowed tighter; not used). `check.py` measures a listed net's line at 0.15 mm to copper that is not a
pour. `preflight.sh` takes the `.kicad_dru` of the working tree (a rule change is part of the plan). The search is held at the rule's own 0.15 mm
with the exact stamps and the sag margin: the plans below read 0.155 mm least to board copper (study r1's c015, at scope3's margins, had 33 gaps
of 0.130 to 0.149 mm).

Plans on unit 2's board (copper 56cf32bda5cab3a0), frozen, each open link alone, no start list, 4 vias then 6, `S7_SLOTRETRY` on; the 28 links of
24 nets (the F2 fingers, the GND fingers and the TP6 link left out):

| Plan | Settings | Links laid | Kept |
| --- | --- | --- | --- |
| n1 | all 28 links | RX0 U18.69 to J18.6 (94.3 mm; 9 vias D2 to J18, over 6), FC_RESET U18.14 to SW2.A' (125.4 mm; 10 vias R1 to SW2) | none: both over their via limits (Michael 12-10 06:43Z: FC_RESET stays at its limit) |
| n9 | INH_EN1 alone, up to 9 vias (Michael 12-10 06:43Z allows a named entry of 9; `buses_lim.MOST` 9 in a copy) | no way even across other lines | - |
| n2, built | n1 without FC_RESET and RX0 | TX0 U18.68 to J18.5 (86.6 mm, 2 vias; 3 between U18 and J18), `~{CHG_INT}` R153.2 to U18.47 (31.8 mm, 3 vias; 6 between U18 and U37) | both; `vcheck.sh` PASS, breaches 0; `kfill.py` 0 failures |

Group `S10C`; `buses.SW` group UART gains TX0 (its LED tap D1.2 stays open, `SW_OPEN`), a new group CHG holds `~{CHG_INT}`. On the preflight's copy
KiCad's DRC gives 17 clearance and 25 track width violations with the `.kicad_dru` of unit 2, and none with the two rules.

Build b3 (cache off): 0 FAIL lines, DRC 0 not excluded (66 excluded, pairing 66 of 66), copper hash 57591a19292d6aa7 (the preflight's copy read the
same), 35 unconnected items (37), 898 vias (893). Two nets differ from unit 2: TX0 (0.6 to 87.2 mm, 1 to 3 vias) and `~{CHG_INT}` (23.4 to 55.2 mm,
3 to 6 vias). TX0 runs 17.2 mm beside VSOLAR at under 0.31 mm (no beside-rule names a UART line). Slots: `~{CHG_INT}`'s via (156.05, 143.15) makes a
slot of a row on L2 / L4 (2.73 mm2) and a new L5 slot with SDA0's barrel (1.80 mm2); TX0's via (168.65, 172.80) joins `~{MUX_RESET}`'s L5 slot,
3.59 mm2 and 3.41 mm (2.77, 2.97; bounds 4 and 4), and its row on L5, 4.55 mm2 and 4.25 mm (bound 6.5). L2 / L4 48 slots, 82 rows; L5 93 slots.

## Run s10c: the conditions of review W (2026-12-10)

| Condition | Now | Case that fails without it |
| --- | --- | --- |
| W1: the 0.15 mm clearance rule's zone clause | `bus_report.py --check` fails when the rule's condition does not begin with `buses.NARROW_ZONE && (` (without it 10 zone layers fill differently, review W) | `gates_test.py`: the routed board's rule file with the clause taken out |
| W2: via counts in the verdict | `verdict.sh` (the last lines of `vcheck.sh`) counts viacount.py's OVER lines; an unread count fails; NEEDS A NAMED ENTRY stays a note | `planner_test.py`: verdict on made-up logs, OVER, entry, clean, empty |
| W3: a ground via in an escape's hole; the inside / outside antipad margins | the existing rules of `planes.py`, now held by cases | `planner_test.py`: a GND via 0.9 mm from a drawn escape in an L5 pour; two vias 1.0 mm apart inside and outside the MCU courtyard's box |

Each case was checked against the mutant review W named (GND barrels left out of the hole rule; `FAN_IN` / `FAN_OUT` swapped; the OVER count left out of
the verdict): planner_test fails one case on each.

## Run s10c, unit 2: the re-placement of study r1 (Michael's calls of 2026-12-10 06:43Z)

Every move is a late move (`tiles.LATE_MOVE`): the power, pack, output and feed stages route the board they routed before, and the late pass moves
the parts, takes off the tile copper drawn for their first place (`copper_late_off`, which holds vias since this run) and draws it for the new place.
The plan-laid copper the moved parts took with them comes out of `recipes_sw.py` (S7ZA's two LED cathode links, S9B's RX0 route to D2.2, S7U's stub
Q41.4 to R136.1).

| Call | Parts | Where | Copper drawn late |
| --- | --- | --- | --- |
| NE-A | TP44, TP45, TP46 | beside the MCU (U18 frame (-2.75, -11.43), (0.75, -17.43), (-7.5, 8.43)) | none |
| NE-B | D1 / R4 (TX0), R3 / D2 (RX0) | under J18 at y 189.45: R3 / D2 west of J18's PAYLOAD label (x 152.8..157.6), D1 / R4 east of it (x 164.5..169.6) | none (the cathode links are plan p1's) |
| SE-A | R136 | (150.00, 174.25), out of the strip between Q41 / Q3 and R131 / C82; `tiles.LATE_RULE`: within 6.0 mm of Q41.4 (5.81 on the board) | PACK-: the pack stage's line from Q3.1 drawn on 0.25 mm into the line to (147.16, 172.6); R136.2 to the run at y 172.9 between two ground vias (0.211 mm gaps) |
| SE-B | C73 | 0.16 mm east; C93's ground line ends on C73's pad and C93's ground via comes off (`recipes.mcu_vcap_shared`) | C93.2 to C73.2 |

What the trials found (Build A, three tries): a `rule=` or `max=` on R136's tile step steers the tile solver (`gen_tiles.py`) and moved R136's first
place 0.215 mm (placement gate), so the rule is `tiles.LATE_RULE`, read by `tile_rule_check.py`; J18's PAYLOAD label lies on r1's LED strip (no pad
may lie under it); r1's R136.2 line north crossed a ground via of the I2C plan; with R3 east of D2 the drops stage's via of R3.2 stood 0.049 mm from
F5_SCL's L3 line of the I2C plan (laid after the drops stage). Every 45-degree bridge between the two PACK- ends at R136's first place puts a bend
within 0.15 mm of an end, which the angle gate reads as the router's near-ends artefact: the bridge is the pack stage's line drawn on straight.
Run s10d (review X, X3) replaced that join: the late pass takes the pack stage's 45-degree line off (`copper_late_off` takes a net stage's tracks
too, to the nm) and draws one line from Q3.1 north to (146.16, 173.60) and on at 45 degrees to (147.16, 172.60), on the old line's centre. The
angle gate (`routing_debt.py`) now fails an end joined to another track only by overlap, unless it is a T on that track's centre line.

Plan p1 (frozen, every open link alone, 4 then 6 vias, slot retry on, no start list, on Build A's copper; leg boxes measured on that copper equal the
427 before) closed 9 of 30 links: INH_EN3 Q3.4 to Q41.4 and R136.1 to Q3.4, FDCAN1_RX, FDCAN1_TX, SPARE_PA4, Net-(D1-K), Net-(D2-K), RX0 J18.6 to D2.2,
TX0 J18.5 to D1.2 (64 mm and 8 vias over the nine links; group S10D. TX0 holds 4 vias between parts, U18.68 to D1.2, 1 of them on the new
link; no via entry: review X, X4). Plan p2 (enable, fault and inhibit lines at 6 then 8) closed the same 9; plan p3 (INH_EN1 at 9 in a
tools copy) found no way (the L2 slot gate at (152.15..154.65, 183.15..185.65)). RX0 U18.69 to J18.6 found no way.

Build B: every gate 0 FAIL, DRC 0 not excluded (66 / 66), 30 unconnected (35 before), 899 vias (898), copper 2be89509647facfb, two more builds
equal (repro_check.sh 2). Least gap of the plan 0.1553 mm outside the MCU area, 0.1523 inside.

## Run s10d, unit 2: UART0 to J18 in both directions (Michael's ruling of 2026-12-10 17:18Z)

Both UART0 lines must reach the payload connector: RX0 U18.69 to J18.6 and TX0 U18.68 to J18.5. TX0's MCU-to-J18 copper (group S10C) and both
LED taps (group S10D) were taken off a copy of build b1 (copper 2d627176b1f4668d; the MCU's escapes kept) and the two lines planned together, then
RX0 alone beside TX0 as laid. Each plan: no start list, 4 vias then 6 (`SW_VIAS`; no entry), the 0.15 mm class, slot retry on.

| Plan | Board | Search | RX0 U18.69-J18.6 | TX0 U18.68-J18.5 |
| --- | --- | --- | --- | --- |
| u1 | both off | frozen, RX0 first | laid, 2 vias (168.65, 172.80), (185.80, 166.20) | no way |
| u2 | both off | frozen, TX0 first | no way | laid |
| u3 | both off | frozen, rip-up depth 3, two passes | laid | no way |
| j1 | both off | joint (I2C and FIRE nets movable) | laid | no way |
| f1 | both off, F5_SCL's corner east of the MCU off | frozen | laid | no way |
| x0 | TX0 as laid | frozen | no way | (laid) |
| x1 | TX0 as laid, F5_SCL's corner off | frozen | no way: the L5 slot alone | (laid) |
| x3 | TX0 as laid | frozen, 6 then 8 vias | no way | (laid) |
| jx | TX0 as laid | joint | no way | (laid) |
| x2 | TX0 as laid, slot area bound 5.0 mm2 (tools copy) | frozen | laid, 97 mm, 4 new vias, 5 between U18 and J18 | (laid) |

The two lines share one way from the MCU's east row round the east of the board to J18, and each needs a via at both ends of its L3 run. The
second line's via is refused, whichever line comes first, by one of three gates: the plane slot gate (the L2 slot of the two vias at the east
corner, (185.25..187.25, 165.65..167.65), which F5_SCL's L3 line crosses; or the L5 slot of five vias at (172.85..176.05, 162.20..165.30), 4.61 mm2
and 3.76 mm, over the 4.0 mm2 area bound), or the escape gate (a way past U48 walls R172.1 / U48.7 of ILM_HEATER). Eight vias do not help (x3),
nor does re-laying the I2C and FIRE nets (j1, jx). The board stays as built (TX0 to J18.5, RX0 U18.69 open). Measured alternative: with the slot
area bound at 5.0 mm2 (or that one L5 slot named), RX0 lays beside TX0 as laid (x2: every other check of the virtual board passes). The bounds of
`plane_slot_check.BOUND` are proposals waiting on the owner.

## Run s10e: review Y's condition, and RX0 to J18 through the one named slot (2026-12-10)

**Unit 1 (review Y, Y1).** The angle gate's overlap rule (`routing_debt.py`) and its copy for the planned nets (`joints.py`) read "joined by copper
alone" at copper touch: an end within (other width + own width) / 2 of another track of its net, on no end, pad or via, fails unless it is a T on
that track's centre line. Before, the rule asked that the end lie inside the other track (half its width), so an end 0.20 to 0.249 mm off a
0.25 mm run passed while KiCad joined it by a chord of about 0.1 mm. Cases: `gates_test.py` (R136.2's PACK- line stopped 0.24 mm off the y 172.9
run fails, 0.26 mm passes) and `planner_test.py`. The board held no such end.

**Unit 2 (Michael's typed ruling of 2026-12-10 21:14Z).** The L5 slot at (172.85..176.05, 162.20..165.30) is named in `plane_slot_check.NAMED`
as the owner's exception: the first entry made for a plan's via, every other entry being copper that stood when the rule was made. The bound
stays 4.0 mm2. With that one entry RX0 reaches the payload connector:

| Plan | Scope | RX0 U18.69-J18.6 | Vias | Between U18 and J18 | vcheck |
| --- | --- | --- | --- | --- | --- |
| r2 (review Y's yC again) | RX0 and TX0 in the plan's scope (`F9_EXTRA=RX0,TX0`), frozen | 97.1 mm (F 11.8, L3 31.2, B 54.1) | 4 new: (167.30, 163.60) (171.25, 166.45) (174.85, 163.70) (188.90, 158.20) | 5 | PASS |
| **r1 (built, group S10E)** | RX0 alone, TX0 standing copper (`F9_EXTRA=RX0`), frozen | 93.3 mm (F 7.8, L3 32.7, B 52.8) | 4 new: (171.20, 160.00) (171.25, 166.45) (174.85, 163.70) (188.90, 158.20) | 4 | PASS |

Both: `F9_ALONE=1`, no start list, 4 vias then 6 (`SW_VIAS`, no via entry), the 0.15 mm class (RX0 is in `buses.NARROW_NETS`), slot retry on, on
copper 2d627176b1f4668d. r1 is 3.8 mm shorter and holds one via fewer between the parts, so r1 is laid. With the stock table r1's only failure
is that slot (`vcheck.sh` of 1a843a2's tools: "L5 slot (172.85..176.05, 162.20..165.30) [GND,RX0]: 5 vias ... 4.61 mm2, 3.76 mm long").

On the built board (b2, copper 9820ebf96a59645d): RX0 is whole, 99.7 mm on the net with its LED tap (F.Cu 14.2, L3 32.7, B.Cu 52.8), 5 vias on the
net, 4 at most between two parts; 29 unconnected (30), 903 vias (899). The slot reads 4.60 mm2 and 3.76 mm on KiCad's fill (4.61 by the planner's
planes); L5 holds 94 slots and 76 rows (77), six slots and three rows named; L2 and L4 as before. The plan's least gap is 0.1553 mm, RX0's B.Cu line
to TX0's via at (162.95, 189.15) (review Z, Z2: not to J18.5's pad, which is 1.57 mm away; the same 0.1553 mm stands at five more vias, of
F0_SCL, GND, F0_PWR, PACK- and F5_SCL). The least gap to a pad is 0.163 mm, to Heater Output's D24.1 on F.Cu. Preflight gave the build's hash before the build.

What the route costs (measured on b2): on L3 RX0 runs 7.1 mm beside F0_PWR at 0.170 mm, 6.4 mm beside F5_SCL at 0.175 mm and 5.0 mm beside
Heater Output at 0.175 mm (the bus gate passes: no beside-rule names a UART line); B.Cu's ground fill loses 34.6 mm2 (4318.8 to 4284.2) and
stands in 68 pieces (66), none an island; L5's +3V3 pour loses 2.2 mm2 and VBUSP 1.0 mm2, both in one piece; L2 and L4 lose 3.8 mm2 each.
The F.Cu piece from the via at (171.25, 166.45) goes 0.85 mm north before it turns east (the planner's line, not straightened by hand).
RX0 passes 0.163 mm from Heater Output's pad D24.1 on F.Cu (debt, review Z, Z2).
RX0's B.Cu line into its own through-hole pin J18.6 lies 0.58 mm in the cut of J18.5's and J18.6's antipads on L4 and L5. Run s10e's slot gate
counted that as two own-net crossings; the line ends on J18.6's pad, 0.699 mm from its centre, and since run s10f the gate reads a through-hole
pad's copper as its land, not the drill's radius: 0 own-net crossings (review Z, Z1). Leg boxes measured again on this copper: 427, the same boxes (`viabar.txt`).

## Run s10f: holes beside slots (2026-12-11)

**The finding.** Three vias stood under the project's `min_hole_to_hole` (0.25 mm) from a plated slot of their own net, measured on 1a843a2: the
BM via at (158.025, 111.925), its drill 0.025 mm inside BT13.2's 8.6 x 0.6 mm slot; the GND vias at (173.150, 107.940) and (180.850, 108.240),
0.024 and 0.145 mm from J12.S1's 0.6 x 1.7 mm slots. KiCad 10.0.6's hole-to-hole test reads round drilled holes only, so DRC was silent.

**The gate.** `hole_gap_check.py` (in `route.sh` and `preflight.sh`) reads every via and every drilled pad, a slot as the line and width KiCad
gives it, and fails each pair of holes whose edges lie under `min_hole_to_hole` of the `.kicad_pro` beside the board: any net, the same net too.
On 81abc7c's board it fails those three pairs and nothing else (1018 holes, 12 slots).

**The cause and the fix.** The router (`maze_route.py`) entered a slot as one round hole at the pad's centre, of the drill's x size, in one 2 mm
square of a table that `via_ok` reads one square round a via: BT13.2's slot was not seen 2.5 mm east of its centre, and J12.S1's was read 0.6 mm
round. A slot is now entered as round holes 0.1 mm apart along its line (`add_slot`), and holds every net's via off by the hole spacing. One
exception (`slot_land`): where a plated pad's land covers every such place (the cell tabs: a 10.6 x 2.6 mm land round the slot), the pad's own
net may change layers there and no via is drilled, the slot's wall being the barrel. Without it the pack stage laid BM anew, 0.1 mm off, and the
drawn copper of seven nets collided with it (build b1: 17 FAIL lines, 186 DRC errors).

What changed on the board (build b3, 902 vias, 29 unconnected): BM's three-via row across BT13.2 keeps its vias at (158.025, 110.625) and
(158.025, 113.225), 0.425 and 1.275 mm from the slot, and the middle one is not drilled (its place lies on the tab's land, the 1.5 mm tracks on
F.Cu and B.Cu both cross the tab). The GND drop of J12.A12 / B1 goes west over the shield pad to a via at (171.150, 109.240), 1.60 mm from the
slot; the drop of J12.A1 / B12 has its via at (180.850, 108.540), 0.364 mm. No other net differs.

Not closed: the planner's virtual check (`vcheck.sh`) does not hold this rule (a planned via beside a slot is found by `preflight.sh` and the
build); the round hole at a slot's centre is still in the router's table, since today's copper is laid against it.

## Run s10g: review AA's conditions (2026-12-11, tools only)

Copper unchanged (b68de6ea3be8d864, 29 unconnected, 902 vias).

| Finding | Change |
|---|---|
| AA6: the `gates_test.py` case "two round holes 0.20 mm apart fail" took the first via in the board file with a free place and expected GND; the order of items differs from build to build | `free_hole_spots` picks among GND holes, the lowest by (x, y); a case reads the holes backwards and from a third of the way in and holds the same two |
| AA1: `wide` read the pad's outline with no layer | `wide` also needs the pad flashed on every enabled copper layer (`FlashLayer`). All 8 cell tab pads are flashed on 6 of 6, so nothing moved |
| AA2: no test held the router's slot rule | the rule of run s10f (`add_slot`, `slot_land`) now lives in `slot_rule.py` (`Slots.add`, `near`, `land`, `via_ok`, `walls`), which `maze_route.py` and `maze_net.py` call. `slot_rule_test.py` holds it against the hole gate's own measure at every site round each of the 12 slots, as they lie and turned 37, 53 and 90 degrees. `gates_test.py` runs it and five faults of the rule, each of which fails it |

Not closed (AA3): the round hole at a slot's centre stays in the router's table. A build without it (b3 of this run) gave hash
03885d3af9382394 and 191 DRC errors, so taking it out is a copper change for a pack-stage run.

## Run s11b: BIAS_BAT first, then the fault line, with no named pad (2026-12-12)

Michael's typed call of 2026-12-12 04:02Z held run s11a's copper (bcf7331, branch `claude/hub-core-s11a`, not on main): its link walled BIAS_BAT's
pad D20.1. BIAS_BAT R133.2 to D20.1 is the battery leg of the diode-OR that biases the RBF and inhibit chain (`tools/inhibit_bias_or.py`), so it
is laid first. This run lays both links on main 7c873f6 (copper b68de6ea3be8d864) with no part moved and **no `WALLED_EARLIER` entry for D20.1**:
once BIAS_BAT is whole, D20.1 needs no via spot.

**Why BIAS_BAT had no way.** D20.1's F.Cu pocket is closed by BT13.1's pad, VSOLAR and F0_SDA's F.Cu line; under it PAYLOAD_PWR (L3) and
PAYLOAD_BATT (B.Cu) close the other two layers. The one F.Cu way out is the neck north of BT13.1 (0.70 mm between BATT_SDA's line at y 177.40
and the pad at y 178.20), which F0_SDA held alone at y 177.85. Three lines fit there side by side when BATT_SDA moves north of the neck.

| Trial (scratch/s11b/trail.tsv) | Base | Result |
| --- | --- | --- |
| a1, a2 | today's copper; BIAS_BAT alone in scope, and with the 21 open links in scope; 4 / 6 / 8 vias | no way, also across other lines |
| b1 | F0_SDA off whole | BIAS_BAT 17.3 mm of F.Cu, no via; F0_SDA U3.4 to R62.1 has no way back |
| b3, b4 | joint plan, F0_SDA (and BATT_SDA) movable | no way: the joint loop lays a movable net again as a whole leg and does not push a second net |
| b7 | 5 F.Cu segments of F0_SDA and 5 of BATT_SDA off the dumps (`drop.py` of run s9b), two lanes | BIAS_BAT, F0_SDA and BATT_SDA all on F.Cu, no new via; `vcheck.sh` PASS |
| c2 = p1 | b7's base with the U34.6 stub off too (6 segments of BATT_SDA), `~{EFUSE_FLT}` after BIAS_BAT and F0_SDA | both links; `kfill.py` WARN: the fault line's L3 run lies 2.91 mm in the cut of its own last via |
| **p2 (built, group S11B)** | p1 with a third lane | both links; `vcheck.sh` PASS, `kfill.py` 0 failures, 0 own-net crossings |

Plan p2 (scratch/s11b/tools/plan.sh): `mkbase.sh` on the committed board, then `drop.py` takes F0_SDA's F.Cu from (147.25, 179.25) to its via
(155.60, 177.05) and BATT_SDA's F.Cu from U34.4 / U34.6 to (148.70, 177.65) off the dumps (11 segments, no via; `now_orig.json` is kept for
`kfill.py`). Frozen, `F9_ALONE=1`, every open signal net in scope, no start list, the 0.15 mm class for BIAS_BAT and `~{EFUSE_FLT}`, slot retry on;
`SWQ_FIRST=BIAS_BAT,F0_SDA`, `SWQ_ONLY` the four nets, BIAS_BAT 4 / 6 / 8 vias, `~{EFUSE_FLT}` 6 then 8. Three lanes in the spec
(scratch/s11b/var/lanes.json): F.Cu (148.5..156.2, 174.5..177.75) and vias (146.0..157.0, 174.0..179.0) for F0_SDA and BATT_SDA, so that BIAS_BAT
takes the south row of the neck; L3 (176.6..179.9, 177.65..178.4), so that the fault line does not run in the cut of its own last via.

| Net | Laid | Vias |
| --- | --- | --- |
| BIAS_BAT R133.2 to D20.1 | 17.3 mm of F.Cu at 0.15 mm: y 177.80 through the neck, x 149.85 past BT13.1's west end | 0 |
| `~{EFUSE_FLT}` U18.84 to U48.6 | 67.2 mm at 0.15 mm (F.Cu 30.6, L3 11.9, B.Cu 24.6): from the chain's end at (146.95, 185.95), under BIAS_BAT on L3, round the south edge | 5 new: (148.45, 184.20) (152.65, 183.35) (158.30, 188.10) (179.45, 184.20) (180.60, 177.95); 6 on the link |
| F0_SDA, laid again | 9.9 mm of F.Cu at y 177.40 to its standing via (9.5 mm before); the net 147.5 mm (147.1) | none moved; 4 on the net |
| BATT_SDA, laid again | 3.3 mm of F.Cu north of the neck, and U34.4 joined to U34.6 over U34.5 (1.6 mm); the net 133.8 mm (135.7) | none moved; 6 on the net |

**A reviewed I2C net laid again in part.** `emit_recipes.py` replaces the whole block of a net the joint plan laid again; a frozen plan on a
what-if base lays only pieces. scratch/s11b/tools/relay_rep.py writes such a plan as `emit_recipes.py` reads it: the net's block of
`recipes_i2c.py` as it stands, less the off list (each item must be in the block once), plus the plan's lines, and the net named in `relaid`.
`emit_recipes.py` then runs with `F9_ALONE` unset (it knows the I2C nets only then) and writes the two blocks and group `S11B` (BIAS_BAT and
`~{EFUSE_FLT}`). In `recipes_i2c.py` exactly the 11 segments differ. The tool is not in the tree; bring it in before the next plan of this kind.
`preflight.sh a F0_SDA,BATT_SDA` gave the build's hash before the build.

On the built board (b1, copper e2086755cda78d8b): 27 unconnected (29), 907 vias (902), 0 FAIL lines, DRC 0 not excluded, hole gaps 1022 holes,
least 0.275 mm (the plan's vias 0.990 mm or more). The escape gate lists R177.1 alone. BIAS_BAT is whole and joins group SENSE of `buses.SW`.
The fault chain: 463.7 mm, 30 vias on the net; the worst link is still U18.84 to U43.6 at 7 (entry bound 7, allowance 8); from U18.84 to the
farthest part, now U48.6, 23 vias in series (19 to U41.6 before). `SW_OPEN` names U38.6 alone.

What the route costs (measured on b1):
- BIAS_BAT runs 5.9 mm beside F0_SDA at under 0.31 mm (0.214 mm between the two at (150.00, 177.80)): a bias line through 10 k beside an I2C
  data line. No beside-rule names the pair.
- ILM_HEATER's pads R172.1 / U48.7 keep a via spot of 0.0603 mm2 (0.5277 before), just over the 0.05 bound; reach 3.05 mm2 (8.66). ILM_F0's
  R162.1 / U38.7 keep 1.396 mm2 (2.8932). The same as run s11a's link left them.
- The fault line runs 10.3 mm beside RX0 on B.Cu at under 0.31 mm (the bus gate passes: no beside-rule names the pair), and 3.6 mm of it is
  not over solid ground (0.0 before): its F.Cu run west of the last via at y 177.95 lies over the plane void round C14P's vias.
- The plan's least gap to standing copper is 0.157 mm, from the fault line's F.Cu corner at (176.45, 167.20) to Heater Output's via at
  (176.05, 166.85) (review AC, AC3).
- B.Cu's ground fill loses 10.4 mm2 (4284.2 to 4273.8), 68 pieces as before; L5's +3V3 pour loses 4.6 mm2, one piece; L2 and L4 lose 4.6 mm2
  each. Merged-antipad slots as on main (L2 / L4 49, L5 94); one more row on each plane (84 and 77), none over a bound.
- BATT_SDA's rise estimate stays over 300 ns (308 ns, 309 before; printed, not gated).
- Leg boxes measured again on this copper: 427, the same count (`viabar.txt`; outside 1453 / 0, nodes 6000 / 0, check 60 / 0 differ).
- Review AC's AC2 (the D20.1 bound) is moot: no entry is used. AC5 (the planner holds a refused pad's whole spot) stands.

## Not modelled

- KiCad DRC, tile rules and `bus_report.py` need the filled board. The plane gates run on derived planes (above), not on a fill.
- The planner's own via count leaves out vias inside standing copper. `viacount.py` on the virtual board is the figure to read.
- `via_bars.json` holds the via bars of the board the I2C plan was made on. A two-pad part moved since keeps its bar at the old place.
- The ILM bar does not follow a movable line that is laid again, and the load-enable rule (`buses.SW_LOAD`) has no bar: the loop refuses the
  link that breaks either rule, it does not steer the search away.
- Run jg8 of the F9 replay cannot be made again: its links lie on their own net's copper.
- A link the loop refuses is not searched another way, but for the held spots, the L5 leg cuts and (run s10a) the plane slots: a link refused by the
  beside-rules, the angle gate or a split pour stays open.
- The loop runs the escape gate, the beside-rules, the angle gate and the plane gates with the MCU fan-out rules. The via and FIRE keep-outs and the
  clearance check (`check.py`) run in `vcheck.sh` only: a plan the loop took can still fail `vcheck.sh` by clearance (plan jr of run s10a).
- The fan-out rules on the virtual planes are the gate's rules, not its fill: where the virtual planes merge two antipads that KiCad's fill keeps
  apart, the virtual gate fails and the build's passes (plan a3: one line more than the build's gate, a ground via in BOOT0's L5 hole). Never the other way
  round, for the same reason as the slots ("The virtual planes").
- KiCad DRC, the tile rules, the bus gate and the crystal keep-out read the filled board: `preflight.sh` runs them on a copy before the build.
