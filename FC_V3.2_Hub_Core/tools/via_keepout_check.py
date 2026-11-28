"""Fail the build when a via land stands where a later assembly step or a later net needs the room.

python with shapely: via_keepout_check.py <board.json from escape_dump.py>
Three rules (stage 6 review B, F7 and F8; layout calls relayed by the project's coordinator session on 2026-11-28),
each on the via's land as drawn (its copper, not its centre), numbers in buses.py:
1. Module body (buses.VIA_BODY, the radio module U13): no land under the body and none within VIA_CLEAR of one of its
   pads. The body is the box round the centre lines of the footprint's fab-layer drawing (escape_dump.py, "fab"), not
   the courtyard: a tented via in the courtyard margin outside the body is allowed. A via of a pad's own net that
   stands in that pad is the pad's own connection and passes.
2. Two-pad parts: no land closer than VIA_CLEAR to BOTH pads of a surface-mount part with two pads (a via between the
   pads), unless the via is on the net of one of them.
3. Card-edge fingers (buses.CARD_EDGE): no land within VIA_CLEAR of a finger pad of another net. A via of the
   finger's own net is its connection (the generator's vias stand in the fingers).
buses.VIA_EARLIER names vias of earlier, reviewed copper that break a rule, each with the bound it may not pass and
the reason; an entry that is not needed fails on a board that holds the entry's stage (the stages the board holds are
the second argument; without them, or with "?", every entry is expected). One FAIL line per via and rule, exit 1.
"""
import collections
import json
import os
import sys

from shapely.geometry import Point, box

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from buses import CARD_EDGE, VIA_BODY, VIA_CLEAR, VIA_EARLIER  # noqa: E402
from escape_check import pad_geom  # noqa: E402

sh = lambda n: n.split("/")[-1]


def breaches(d):
    """[(rule, what, via, measure mm)] for every via of the dump that breaks a rule."""
    byref = collections.defaultdict(list)
    for p in d["pads"]:
        if not p["npth"]:
            byref[p["ref"]].append((p, {l: pad_geom(p, l) for l in p["poly"]}))
    fab = {f["ref"]: f.get("fab") for f in d["fps"]}
    two = {r: ps for r, ps in byref.items() if len(ps) == 2 and not any(p["pth"] for p, _ in ps)}
    out = []
    for v in d["vias"]:
        land = Point(v["x"], v["y"]).buffer(v["d"] / 2, quad_segs=32)
        near = lambda g: land.distance(g)
        shape = lambda gs: next(iter(gs.values()))
        for ref in VIA_BODY:
            if fab.get(ref) is None:
                out.append(("body", f"{ref} has no fab-layer body in the dump", v, 0.0))
                continue
            own = any(p["net"] == v["net"] and near(shape(gs)) <= 0 for p, gs in byref[ref])
            if own:
                continue
            if land.intersects(box(*fab[ref])):
                out.append(("body", f"under the body of {ref}", v, 0.0))
                continue
            p, m = min(((p, near(shape(gs))) for p, gs in byref[ref] if p["net"] != v["net"]), key=lambda t: t[1])
            if m < VIA_CLEAR - 1e-6:
                out.append(("body", f"{m:.3f} mm from pad {ref}.{p['pin']} [{sh(p['net'])}]", v, m))
        for ref, ps in two.items():
            if abs(ps[0][0]["x"] - v["x"]) > 4 or abs(ps[0][0]["y"] - v["y"]) > 4 or v["net"] in (ps[0][0]["net"], ps[1][0]["net"]):
                continue
            ms = [near(shape(gs)) for _, gs in ps]
            if max(ms) < VIA_CLEAR - 1e-6:
                out.append(("two-pad", f"between the pads of {ref} ({ms[0]:.3f} and {ms[1]:.3f} mm)", v, max(ms)))
        for ref in CARD_EDGE:
            for p, gs in byref[ref]:
                if p["net"] == v["net"] or abs(p["x"] - v["x"]) > 6 or abs(p["y"] - v["y"]) > 6:
                    continue
                m = near(shape(gs))
                if m < VIA_CLEAR - 1e-6:
                    out.append(("finger", f"{m:.3f} mm from finger {ref}.{p['pin']} [{sh(p['net'])}]", v, m))
    seen, uniq = set(), []
    for o in out:      # a finger's front and back pad are one place
        k = (o[0], o[1].split(" mm from ")[-1], round(o[2]["x"], 3), round(o[2]["y"], 3))
        if k not in seen:
            seen.add(k)
            uniq.append(o)
    return uniq


def main():
    d = json.load(open(sys.argv[1]))
    bad, used = [], set()
    for rule, what, v, m in breaches(d):
        key = (rule, sh(v["net"]), round(v["x"], 2), round(v["y"], 2))
        w = VIA_EARLIER.get(key)
        if w and m >= w[0] - 1e-6:
            used.add(key)
            print(f"    earlier copper: {sh(v['net'])} via at ({v['x']:.2f}, {v['y']:.2f}) {what} (bound {w[0]}): {w[2]}")
            continue
        bad.append(f"via keep-clear ({rule}): {sh(v['net'])} via at ({v['x']:.3f}, {v['y']:.3f}) stands {what}"
                   + (f", closer than its entry's bound {w[0]}" if w else f" (limit {VIA_CLEAR})"))
    held = sys.argv[2].split() if len(sys.argv) > 2 and "?" not in sys.argv[2] else None      # None: stages not known, every entry is expected
    bad += [f"via keep-clear: the VIA_EARLIER entry {k} is not needed" for k in sorted(set(VIA_EARLIER) - used) if held is None or VIA_EARLIER[k][1] in held]
    for l in bad:
        print("FAIL", l)
    print(f"via keep-clear check: {len(d['vias'])} vias, {len(VIA_BODY)} module bodies, {len(CARD_EDGE)} card-edge connectors, {len(used)} named earlier vias, {len(bad)} failures")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
