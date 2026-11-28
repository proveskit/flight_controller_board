# nroute: rule-aware negotiated router (hub core), design

Scope tonight: the I2C + west crossing group (10 buses + MUX_RESET, 69 links). Code in `FC_V3.2_Hub_Core/tools/`:
`nroute_rs/` (Rust, all search + negotiation), `nroute_rules.py` (the rule table, data only), `nroute_prep.py`
(board dump -> maps + job), `nroute_emit.py` (result -> plan.json, recipe, run report, near_miss.json).

## Data shapes (first)
- **Grid**: 0.05 mm lattice over the board, 3 signal layers (F.Cu, L3, B.Cu), cells are track centre lines.
- **Net id** = a bit (0..31). Every per-cell rule is a u32 of net bits, so one map serves all nets:
  `SB[l]` static track block per net (board copper + clearance, no-go, plane slots, reserved lanes, quiet parts,
  other nets' pads); `SV` static via block; `OC[l]` claims of routed tracks/vias on track centres;
  `OV` claims on via centres; `VD` plane-web claims of routed vias (binds the own net too);
  `OWN[l]` centre cells of a net's own routed copper. `MULT[l]`, `VIAC` f32 base costs; `HIST[l]`, `HISTV` f32 history.
- **Rule table** (`nroute_rules.py`, the thing agents edit): per class `maxv` (vias between two parts), `pair`
  (gap, `alone_max` per end, via spread), widths, `near_cost` (beside switching), layer cost, reserved boxes, keep
  boxes, `via5_class` (Q9: nets allowed 5 vias, at most 2 per bus group), lock tier per existing item kind.
- **Lock tier**: `HARD` items are in `SB`/`SV` and never move. `SOFT` items are listed with a tier field in the job;
  this first cut keeps SOFT copper fixed too and reports `soft moves: 0` (re-laying foreign nets is the next unit).
- **Routing object** = one bus group: a single net, or an SCL/SDA pair, with all its legs in order. It is the rip-up
  unit. A leg is `Single(net, padA, padB)` or `Pair(netA, a1, b1, netB, a2, b2)`.
- **Piece graph** per net: nodes = base copper pieces (pads), leg ends, tee points; edges carry via counts.
  `ecc(point)` = most vias from the point to any pad of its piece.
- **Search state** = (layer, i, j, dir 0..7 or 8 = free, vias used). The via budget is a state dimension: a via
  move exists only while `v + 1 <= maxv`; a goal cell accepts only `v <= maxv - ecc(goal)`. Start `v = ecc(start)`.
  So "4 vias between two parts" cannot be traded for cost. Storage: lazily allocated 32x32 tiles.
- **Pair as one object**: the state is the pair's centre line; a move checks both track cells at +/-0.2 mm (4 cells,
  (3,3) on diagonals) plus the outer corner. A layer change is one macro move: both lines splay to two vias 1.4 mm
  apart and close again on the new layer (straight through the vias). The two tracks are generated from the centre
  line, never searched apart, so side-by-side holds by construction between the two ends. An end is priced and
  bounded by **reach maps**: per line, a flood from its pads no longer than `alone_max` gives the cost and vias of the
  way out from every cell; the pair may start and end only where both lines have one, and those vias come out of the
  same budget. The two ways out are then searched for real; a failure retries without that end's layer.
- Moves are 8-neighbour steps; a turn is 45 degrees and costs a jump of `minrun` cells: H / V / 45 only, no acute.

## Negotiation loop (PathFinder)
1. Pass 0: route every object in table order with `pen = pen0`; foreign claims cost `pen` per claiming net, they do
   not block. Static rules, the own object's copper and the via budget always block.
2. After a pass: an object is in conflict when one of its track cells or vias lies in another object's claim. Each
   conflict cell gets `HIST += h_inc`. `pen *= grow`.
3. Next pass: rip up and re-route only conflicted or incomplete objects (whole object: claims of its nets are
   cleared and re-stamped).
4. Stop when no conflict, or after `max_pass`. Then legalise: objects still in conflict are ripped in reverse table
   order and re-routed with foreign claims as hard blocks. A leg with no way stays OPEN. The result never holds a
   conflict and never a waiver the table did not pre-approve.
5. Deterministic: fixed object and leg order, heap ordered by (f, push counter), no threads, no randomness, f32
   costs computed in one fixed order. Every setting is echoed into the result; wall-clock time is not in it.
6. Search order: the distance left is the exact distance of the relaxed problem (single steps, any turn, no via
   limit), swept backward from the goal cells per search with the same prices. A state reached as cheaply with
   fewer vias prunes the one with more. One search settles at most `max_pops` states; running out counts as no way.
7. Via thrift on buses of many parts (preferences, not limits): a drop (one part joining a bus of several) is first
   tried with `drop_vias` vias of its own, and a group of more than `multidrop_parts` parts prices a via higher.

## Search aids added on Opus (2026-11-28, each measured in trail.tsv)
- Via bound: a 0-1 sweep from the goal gives the fewest vias any way still needs; a state that cannot end within
  the limit is never searched (exact). The relaxed map of a pair steps only where both lines beside the step's
  heading are free and changes layer where the via macro lands. Reach floods are priced by length only.
- A pair end may tee onto any laid line of its piece inside the window (a drop joining its bus). A pair leg that
  fails is searched again from its other end; its two ways out are retried with the other line first.
- Rule table: buses as chains or drops, never three pairs into one part's two pins; legs ordered by the via
  budget (forced finger hop, pair, pull-ups teeing on); minrun 2 so a line can jog onto 0.5 / 0.65 mm pins.

## Outputs
- `result.txt` (Rust): tracks and vias per net; per leg its status, vias, length, side-by-side and alone mm, and why
  it found no way. `nroute_emit.py`: `plan.json` (s6n's shape, so s6n `check.py` is the independent exact check),
  `report.json` (the decision table: one row per leg, soft moves, settings) and the recipe that
  `route_recipes.py --sketch --sketch-recipe` lays as locked copper (0.15 mm cut in the MCU area).
- `near_miss.json`: for each OPEN leg up to 3 options, measured: +1 via, +2 vias, unpaired; vias, length, what moves.
- Re-run named objects: `--only NAME,...` loads the previous result, keeps every other object as fixed claims.

## Inputs reused, not re-derived
s6n `dump.py` / `grid.py` / `slots.py` (static maps, validated by a real DRC run), `defs.ALL` (the 69 links), the
`RES_*` / `KEEP_PADS` reservations, `check.py`. The s6n FAN recipe is NOT used: the mux fan-out is the router's job.
