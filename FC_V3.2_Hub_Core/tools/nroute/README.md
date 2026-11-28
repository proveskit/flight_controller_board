# nroute: the rule-aware negotiated router (first cut)

`nroute_rules.py` is the rule table (data). `nroute_prep.py` turns a board dump and the table into a job,
`../nroute_rs` routes it, `nroute_emit.py` turns the result into `plan.json`, `report.json` and a recipe.
Design: `../nroute_rs/DESIGN.md`.

    PY=<a python with numpy, shapely, scipy>      # not KiCad's; see the note below
    $KICAD_PY dump.py board.kicad_pcb base/now.json && $PY grid.py base/now.json base/static.npz && $PY slots.py base/now.json base/slots.json
    $PY nroute_prep.py base job && ../nroute_rs/target/release/nroute job && $PY nroute_emit.py job
    NROUTE_BASE=base $PY check.py job/plan.json          # the independent exact check
    ../nroute_rs/target/release/nroute job --only F0,F1 --prev job/result.txt      # lay the named groups again

`rv.py`, `conn.py`, `grid.py`, `dump.py`, `slots.py`, `check.py`, `emit_cut.py`, `view.py` are the map builder and
the exact checker of the second I2C attempt (scratch/s6n, 2026-11-28), copied unchanged but for their input paths.
They need numpy and shapely, which neither the system python nor KiCad's has on the build Mac: until the maps are
painted in Rust (paint_rs), this stage cannot run inside route.sh without naming such a python.
