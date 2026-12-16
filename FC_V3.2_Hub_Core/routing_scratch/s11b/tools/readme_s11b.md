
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
- Review AC's AC2 (the D20.1 bound) is moot: no entry is used. AC5 (the planner holds a refused pad's whole spot) stands.
