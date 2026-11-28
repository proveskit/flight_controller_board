"""Table and choice of a variants.sh batch.

Any python: variants_score.py <batch directory>
One row per variant, best first: failed connections, NARROW, THIN, DRC errors not excluded, then vias, length ratio, detours
(the net stages' logs, the DRC report and the routing_debt.py scorecard of the whole board). A variant passes when
  - route.sh exits 0: every stage 0 failed, no NARROW or THIN line that is not accepted, every copper gate
  - its net stage logs (pack, outputs, feeds, drops, mcubus) are there and hold no NARROW or THIN line that is not accepted (narrow_gate.py)
  - its DRC report (kicad-cli pcb drc, run/drc.json) has no error that is not excluded (drc_gate.py): the same
    rule for every variant, default among them. No variant is held against what default happens to have.
The reasons a variant fails are listed under the table. Names the best variant that passes, writes its name to
<batch>/best.variant and the table to <batch>/results.tsv. Exit 1 when no variant passes. No best is named when
default fails a gate (the batch has no sound board to hold the others against), and a batch that started from a kept
locked board (<batch>/source.hash) names no best unless default gives that very board.
"""
import json
import os
import re
import sys

import drc_gate
import narrow_gate

STAGES = ("pack", "outputs", "feeds", "drops", "mcubus")


def drc_errors(run):
    """Count by type of what the DRC gate reads in the variant's report (drc_gate.errors), None when there is no usable report."""
    text = read(run, "drc.json")
    try:
        return None if text is None else drc_gate.errors(text)
    except (ValueError, KeyError):
        return None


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
        n_, t_ = narrow_gate.lines(log)
        narrow, thin = narrow + len(n_), thin + len(t_)
    card = json.loads(read(run, "hubcore_debt.json") or '{"card": {}}')["card"]
    rc = (read(run, "route.rc") or "none").strip()
    return dict(variant=name, label=label, failed=failed, missing=missing, vias=card.get("vias"), ratio=card.get("length_ratio"),
                detours=len(card["detours"]) if "detours" in card else None, narrow=narrow, thin=thin, rc=rc, drc=drc_errors(run),
                wall=float(read(run, "wall") or "nan"), hash=(read(run, "board.hash") or "").strip() or "none")


def judge(rows):
    """Set each row's DRC errors that are not excluded ({type: count}, None without a report) and why it fails ([] when it passes)."""
    for r in rows:
        r["new"] = None if r["drc"] is None else {t: n for t, n in sorted(r["drc"].items()) if n}
        why = []
        if r["rc"] != "0":
            why.append("route.sh exit %s" % r["rc"])
        if r["missing"]:
            why.append("no stage log of %s" % ", ".join(r["missing"]))
        if r["failed"]:
            why.append("%d failed" % r["failed"])
        if r["narrow"] or r["thin"]:
            why.append("%d NARROW, %d THIN" % (r["narrow"], r["thin"]))
        if r["drc"] is None:
            why.append("no usable DRC report")
        elif r["new"]:
            why.append("DRC errors not excluded: " + ", ".join("%d %s" % (n, t) for t, n in r["new"].items()))
        r["why"] = why


def main():
    out = sys.argv[1]
    rows = [score(out, *line.rstrip("\n").split("\t")) for line in open(os.path.join(out, "variants.txt"))]
    judge(rows)
    big = float("inf")
    rows.sort(key=lambda r: (bool(r["missing"]), r["failed"], r["narrow"], r["thin"], sum(r["new"].values()) if r["new"] is not None else big,
                             r["vias"] if r["vias"] is not None else big, r["ratio"] or big,
                             r["detours"] if r["detours"] is not None else big, r["variant"] != "default", r["variant"]))
    best = next((r for r in rows if not r["why"]), None)
    cols = ("variant", "failed", "NARROW", "THIN", "DRC over", "vias", "ratio", "detours", "gates", "wall s", "board hash")
    table = [[r["variant"], "%d%s" % (r["failed"], " (no %s)" % ",".join(r["missing"]) if r["missing"] else ""),
              r["narrow"], r["thin"], None if r["new"] is None else sum(r["new"].values()), r["vias"], r["ratio"], r["detours"],
              "FAIL" if r["why"] else "pass", "%.0f" % r["wall"], r["hash"]] for r in rows]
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
    for r in rows:
        if r["why"]:
            print("FAIL %s: %s" % (r["variant"], "; ".join(r["why"])))
    if os.path.exists(os.path.join(out, "best.variant")):
        os.remove(os.path.join(out, "best.variant"))      # named below, so no run reads the one a previous scoring named
    source = (read(out, "source.hash") or "").strip()
    default = next(r for r in rows if r["variant"] == "default")
    if source and default["hash"] != source:
        print("no best named: default routed from the kept locked board gives %s, the source board is %s. The kept board is not "
              "the base of the source board (or the tools changed since): route the source project once, or use full" % (default["hash"], source))
        return 1
    if default["why"]:
        print("no best named: default fails a gate (%s), so the batch has no sound board to hold the others against" % "; ".join(default["why"]))
        return 1
    if best is None:
        print("no variant passes every gate; closest: %s (%d failed). Boards and logs in %s" % (rows[0]["variant"], rows[0]["failed"], out))
        return 1
    with open(os.path.join(out, "best.variant"), "w") as f:
        f.write(best["variant"] + "\n")
    print("best that passes every gate: %s (board %s, kept as %s)" % (best["variant"], best["hash"], os.path.join(out, best["label"], "board.kicad_pcb")))
    print("rebuild it: %ssh FC_V3.2_Hub_Core/tools/route.sh power mcu radio sensors outputs feeds drops mcubus   (after rebuild_cardedge.sh)"
          % ("" if best["variant"] == "default" else "MAZE_VARIANT='%s' " % best["variant"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
