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
  So "4 vias between two parts" cannot be traded for cost. Storage: lazily allocated 64x64 tiles.
- **Pair as one object**: the state is the pair's centre line; a move checks both track cells at +/-0.2 mm (4 cells,
  (3,3) on diagonals) plus the outer corner. A layer change is one macro move: both lines splay to two vias 1.4 mm
  apart and close again on the new layer (straight through the vias). The two tracks are generated from the centre
  line, never searched apart, so side-by-side holds by construction between the merge points. Each end joins its
  pads by two single-net breakouts no longer than `alone_max`; their vias come out of the same budget.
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
   costs computed in one fixed order. Every setting is echoed into the result.

## Outputs
- `result.txt` (Rust): tracks and vias per net, per-leg status / vias / length / pair side-by-side and alone mm.
- `plan.json` (same shape as s6n's, so s6n `check.py` is the independent exact check) -> recipe file laid by
  `route_recipes.py --sketch --sketch-recipe` (the existing generator path, locked copper, 0.15 mm cut in the MCU area).
- `report.json` / decision table: one row per leg (closed / open / pre-approved class), soft moves, settings.
- `near_miss.json`: for each OPEN leg up to 3 options, measured: +1 via, +2 vias, unpaired; vias, length, what moves.
- Re-run named objects: `--only NAME,...` loads the previous result, keeps every other object as fixed claims.

## Inputs reused, not re-derived
s6n `dump.py` / `grid.py` / `slots.py` (static maps, validated by a real DRC run), `defs.ALL` (the 69 links),
`RES_*` / `KEEP_PADS` reservations, `check.py`, `emit.py`. The s6n FAN recipe is NOT used: the mux fan-out is the
router's job here, because that recipe was cut from an unpaired 6-via plan.
