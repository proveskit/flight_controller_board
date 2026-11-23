"""Table and choice of a variants.sh batch.

Any python: variants_score.py <batch directory>
One row per variant, best first: failed connections, then vias, length ratio, detours, NARROW (the routing_debt.py
scorecard of the whole board and the net stages' logs). gates: route.sh's exit, which is every stage 0 failed and
every copper gate. Names the best variant that passes every gate, writes its name to <batch>/best.variant and the
table to <batch>/results.tsv. Exit 1 when no variant passes.
"""
import json
import os
import re
import sys

STAGES = ("pack", "outputs", "feeds")


def read(d, name):
    try:
        with open(os.path.join(d, name)) as f:
            return f.read()
    except FileNotFoundError:
        return None


def score(out, label, name):
    run = os.path.join(out, label, "run")
    failed, narrow, thin, missing = 0, 0, 0, []
    for s in STAGES:
        log = read(run, "hubcore_stage_%s.log" % s)
        m = log and re.search(r"^stage %s: \d+ connections routed, \d+ GND straps, (\d+) failed" % s, log, re.M)
        if not m:
            missing.append(s)
            continue
        failed += int(m.group(1))
        narrow += len(re.findall(r"^NARROW", log, re.M))
        thin += len(re.findall(r"^THIN", log, re.M))
    card = json.loads(read(run, "hubcore_debt.json") or '{"card": {}}')["card"]
    rc = (read(run, "route.rc") or "none").strip()
    return dict(variant=name, label=label, failed=failed, missing=missing, vias=card.get("vias"), ratio=card.get("length_ratio"),
                detours=len(card["detours"]) if "detours" in card else None, narrow=narrow, thin=thin, gates=rc == "0" and not missing,
                wall=float(read(run, "wall") or "nan"), hash=(read(run, "board.hash") or "").strip() or "none")


def main():
    out = sys.argv[1]
    rows = [score(out, *line.rstrip("\n").split("\t")) for line in open(os.path.join(out, "variants.txt"))]
    big = float("inf")
    rows.sort(key=lambda r: (bool(r["missing"]), r["failed"], r["vias"] if r["vias"] is not None else big, r["ratio"] or big,
                             r["detours"] if r["detours"] is not None else big, r["narrow"], r["variant"] != "default", r["variant"]))
    best = next((r for r in rows if r["gates"]), None)
    cols = ("variant", "failed", "vias", "ratio", "detours", "NARROW", "THIN", "gates", "wall s", "board hash")
    table = [[r["variant"], "%d%s" % (r["failed"], " (no %s)" % ",".join(r["missing"]) if r["missing"] else ""),
              r["vias"], r["ratio"], r["detours"], r["narrow"], r["thin"], "pass" if r["gates"] else "FAIL", "%.0f" % r["wall"], r["hash"]] for r in rows]
    table = [["-" if c is None else str(c) for c in row] for row in table]
    with open(os.path.join(out, "results.tsv"), "w") as f:
        f.write("\n".join("\t".join(row) for row in [list(cols)] + table) + "\n")
    wide = [max(len(row[i]) for row in [list(cols)] + table) for i in range(len(cols))]
    for row in [list(cols)] + table:
        print("  ".join(c.ljust(w) for c, w in zip(row, wide)).rstrip())
    same = {}
    for r in rows:
        same.setdefault(r["hash"], []).append(r["variant"])
    for h, names in same.items():
        if len(names) > 1 and h != "none":
            print("same board %s: %s" % (h, ", ".join(names)))
    if best is None:
        print("no variant passes every gate; closest: %s (%d failed). Boards and logs in %s" % (rows[0]["variant"], rows[0]["failed"], out))
        return 1
    with open(os.path.join(out, "best.variant"), "w") as f:
        f.write(best["variant"] + "\n")
    print("best that passes every gate: %s (board %s, kept as %s)" % (best["variant"], best["hash"], os.path.join(out, best["label"], "board.kicad_pcb")))
    print("rebuild it: %ssh FC_V3.2_Hub_Core/tools/route.sh power mcu radio sensors outputs feeds   (after rebuild_cardedge.sh)"
          % ("" if best["variant"] == "default" else "MAZE_VARIANT='%s' " % best["variant"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
