# Planner (tools/planner)

The grid planner that makes the plans behind `tools/recipes_i2c.py` and `tools/recipes_sw.py`. It reads a routed board, plans the open
links of the enable, fault, inhibit and current-monitor nets, and may lay reviewed I2C copper again where a new link needs its place.
It writes no board: a plan becomes copper only through the recipe passes of `route.sh`.

A plan is a claim until a build. The virtual board runs three of the repository's gates; the build runs all of them.

## Steps

```sh
export PLANNER_WORK=<work folder outside the repository>
sh tools/planner/mkbase.sh FC_V3.2_Hub_Core/FC_V3.2_Hub_Core.kicad_pcb   # dumps, maps, slots (about 1 minute)
sh tools/planner/plan.sh <tag> joint                                    # or frozen; about 13 minutes, one process
sh tools/planner/vcheck.sh <tag>                                        # the plan on a virtual board, through the gates
python3 tools/planner/gndv.py <tag>                                     # ground vias for the re-laid I2C nets; then vcheck.sh again
python3 tools/planner/emit_recipes.py $PLANNER_WORK/runs/<tag>.rep.json <GROUP>   # with the planner's python and PLANNER_WORK set
```

Then build (`rebuild_cardedge.sh`, `route.sh`) and read every gate. Run `mkbase.sh` again after any build that changes copper.

Pythons: `HUBCORE_PLANNER_PY` (numpy, scipy, shapely) for the planner, `HUBCORE_SHAPELY_PY` for the gates, KiCad's python for the dumps
(`env.sh`). `mkbase.sh` compiles `astar.c` with `cc`.

## Files

| File | What it does |
| --- | --- |
| `mkbase.sh`, `dump.py`, `mkblobs.py`, `gridr.py`, `grid.py`, `slots.py` | The base: board dump, the plan-laid copper per recipe net, static maps with the reason of every shut cell, plane slots. |
| `plan.sh`, `f9joint.py`, `planlib.py`, `astar.c` | The plan: negotiation with rip-up over a 0.05 mm grid, 45 degree turns, three signal layers. |
| `cal.py` | Every margin of the maps, with the gate it mirrors. `F9_CAL=stock` gives the old values back (for a replay only). |
| `f9nets.py`, `study.py`, `defq.py`, `defs.py`, `i2cdefs.py`, `via_bars.json`, `viabar.txt` | Net sets, link lists, reserved lanes and via bars. |
| `keeps_j2.json`, `keeps_f1.json`, `keepsapply.py`, `indkeep.py` | Kept via spots of open pads; inductor and switch-node bars. |
| `vcheck.sh`, `vb.py`, `check.py`, `fastgap.py`, `viacount.py`, `joints.py`, `buses_lim.py` | The virtual board and its checks. |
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
| Switch node | Scope nets: 1.0 mm from SW1 / SW2 / 3v3SW / 5vSW copper. I2C: a price in the search, measured after | `buses.FIRE_SW_GAP` 1.0; `buses.I2C_FAST_GAP` 0.31 over `I2C_FAST_MAX` 5 mm (`bus_report.py --check`) | `indkeep.py`; `fastgap.py` |
| ILM line by a switching line | Line centre 0.415 mm from the copper of a switching line where it stood when the plan started; free within 1.5 mm of an ILM pad. Measured after on the virtual board | `buses.SW_NOISY_GAP` 0.31 over `SW_NOISY_MAX` 5 mm (`bus_report.py --check`) | `S7_ILMGAP` in `f9joint.py`; `fastgap.py` |
| Kept via spots | Line centre 0.6 mm, via centre 0.8 mm from a kept spot's core; kept way 0.4 mm | `escape_check.py`: 0.05 mm2 of spot must remain, via land 0.5 mm and line centre 0.3 mm from foreign copper | `cal.GATEX` keepspot, keepway; `keepsapply.py` |
| Kept spot of D20.3 | True distance 0.6 / 0.8 mm (round corners), not a grown box | `escape_check.py` | `S7_ROUNDSPOT` in `plan.sh`, `f9joint.py` |
| Pad exit lanes | Held only for pads of nets with an open link | None (`escape_check.py` judges a walled pad) | `cal.GATEX` exits_open_only |
| Via at a card-edge finger | Own reviewed via sites stand; another net's finger 0.6 mm box | `via_keepout_check.py` rule 3 | `i2cdefs.VIA_BARS`, `cal.GATEX` gf |
| Via at the radio module | Not under the body, 0.3 mm from its pads | `via_keepout_check.py` rule 1 | `i2cdefs.VIA_BARS` |
| Via by a high-impedance watchdog track | Land 0.3 mm from the track | `tile_rule_check.py` hiz track_keep 0.3 | `cal.GATEX` hizvia; `indkeep.py` |
| Crystal keep-out | Via land 1.0 mm, F.Cu track edge 0.8 mm from the courtyard | `crystal_keepout_check.py` KEEP 1.0 / 0.8 | `cal.GATEX` xtal |
| Least run after a turn | 0.15 mm (3 nodes; 0.21 on a diagonal) | `routing_debt.py` angle gate: a piece under 0.12 mm next to a turn is an acute joint of near ends | `cal.GATEX` minrun |
| Via limit | 6 between two parts; SDA0 7, FACE4_ENABLE 8 | `buses.I2C_VIAS`, `I2C_VIA_WAIVER`, `SW_VIAS`, `SW_VIA_WAIVER` | `buses_lim.py`; `viacount.py` counts standing vias too |
| L5 leg via bars | Named boxes shut to new vias | `l5_leg_check.py` (least cut 2.8 mm, measured on the filled pour) | `viabar.txt` |
| Thermal box at through-hole ground pads | No new F.Cu / B.Cu line within 0.85 mm of the pad's box | KiCad DRC starved_thermal (no distance in the gate) | `gridr.py` gndth |
| Plane web between vias | Via centre 1.30 mm from another net's barrel | Stricter than DRC (0.80 mm): keeps `plane_slot_check.py` from finding a new slot under standing tracks | `cal.STOCK` web |
| Board edge, RF corridor, fuses, reserved lanes, FIRE to FIRE 0.45 mm | Unchanged | Same reading as their gates | `grid.py`, `defq.py`, `f9joint.py` |

Inside a reviewed net's own old copper these bars are not asked again (`cal.GATEX` gf): the copper passes every gate there, by measure
or by a named entry. Copper clearance is never relaxed.

### The margin that stays at round obstacles

A planned line is tested at its grid nodes, 0.05 mm apart (0.0707 on a diagonal). Past a round obstacle it comes closer between two
nodes than at either, by `r - sqrt(r^2 - h^2)`: 2.1 um at r 0.3 mm. `cal.sag` adds that at track ends, vias, pad corners and pours. Along a
straight side the nearest point is a node and no margin is added. Without it the virtual board showed a line 0.1999 mm from a via.

## Open defects (run s7j, 2026-11-30)

No plan of this planner has passed a build yet. Plan jg8 (here: ja) passed every check the virtual board had and failed two gates of the build
(`b2`): `ILM_F2` ran 10.6 mm beside `F5_SCL`, and the angle gate of `routing_debt.py` found 62 acute or right-angle joints. Both are now
measured on the virtual board (`fastgap.py`, `joints.py`), and neither is fixed:

- **Links of one net beside each other.** A link that ends on its net's own copper is laid a grid step beside that copper instead of on it
  (SCL0 28 joints on copper that did not move, F4_SDA 11, F0_SDA 9, three more nets 2 each), and a link meets a tile's pad stub 0.03 mm off its
  end (`~{EFUSE_FLT}`, 8). The search has to end a link on the net's standing copper at a via, a pad or a right angle.
- **The plan is not stable under a dropped link.** With `ILM_F2` out by its spec, or moved by the ILM bar, BATT_SCL keeps a via at
  (147.55, 182.55) that walls R161.1 although the kept spot's bar holds (plans jc, jd, je): in jg8 the rip-up for `ILM_F2` happened to move it.

## Not modelled

- KiCad DRC, plane slots, the L5 leg, tile rules and `bus_report.py` need the filled board.
- The planner's own via count leaves out vias inside standing copper. `viacount.py` on the virtual board is the figure to read.
- `via_bars.json` holds the via bars of the board the I2C plan was made on. A two-pad part moved since keeps its bar at the old place.
- The ILM bar does not follow a movable line that is laid again, and the load-enable rule (`buses.SW_LOAD`) has no bar: `fastgap.py` measures the
  first on the virtual board, the build measures both.
- `plan.sh` with `S7_ILMGAP=0 F9_MINRUN=2` gives run jg8 of the F9 replay back but for one equal-length corner of `~{EFUSE_FLT}` on L3. Two runs of this
  planner on one base give the same plan (runs ja and jb of run s7j).
- The shared-pocket rule of `escape_check.py` is not a bar: `vcheck.sh` runs the gate. A link that leaves several nets one via site is
  taken out of the plan by its spec and the plan is made again.
