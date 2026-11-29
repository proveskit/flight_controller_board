"""Courtyards that KiCad can build two ways: found, closed (build_board.py), and gated (rebuild_cardedge.sh).

KiCad python: courtyard_check.py <board.kicad_pcb> [--trials N]

KiCad chains a footprint's courtyard lines into a polygon by joining end points that lie within CHAIN of each other, and
the line it starts from depends on where the line objects sit in memory. When two different end points of one courtyard
are CHAIN or less apart (the Molex Pico-Lock courtyard has a 0.02 mm step), the chain can join across the step or walk
it: two polygons from the same lines, and a courtyard box that differs by about 10 nm from one process to the next.
The placer sets edge connectors by that box (place_cardedge.py put_edge), so the part itself moved: J24 stood 9 nm
north in 1 build of 4 (2026-11-28).

Exits 1 when a footprint has two different courtyard end points NEAR or less apart. --trials N proves it by
experiment as well: every all-line courtyard is made again N times from new line objects created in a random order
(other memory addresses, same coordinates) and its box must come out the same every time.
"""
import math
import random
import sys

import pcbnew

CHAIN = 20000       # nm: KiCad joins courtyard end points this close (measured: a 20000 nm step builds two ways, 20001 one)
NEAR = 2 * CHAIN    # nm: the gate's margin over CHAIN
CY = (pcbnew.F_CrtYd, pcbnew.B_CrtYd)
OPEN = (pcbnew.SHAPE_T_SEGMENT, pcbnew.SHAPE_T_ARC)


def shapes(f):
    return [g for g in f.GraphicalItems() if g.GetLayer() in CY and g.GetClass() == "PCB_SHAPE"]


def near_ends(f, limit=NEAR):
    """[(layer, (x, y), (x, y), nm apart)] for every two different courtyard end points of f within limit."""
    pts = sorted({(g.GetLayer(), q.x, q.y) for g in shapes(f) if g.GetShape() in OPEN for q in (g.GetStart(), g.GetEnd())})
    return [(a[0], a[1:], c[1:], round(math.hypot(a[1] - c[1], a[2] - c[2])))
            for i, a in enumerate(pts) for c in pts[i + 1:]
            if a[0] == c[0] and math.hypot(a[1] - c[1], a[2] - c[2]) <= limit]


def close_steps(f, limit=NEAR):
    """Take out every courtyard line of f no longer than limit: the lines that met its inner end now meet its outer
    end (the end further from the footprint's origin), so the outline stays closed and keeps its box. Returns the
    lines removed as [(layer, kept end, dropped end)]."""
    done = []
    o = f.GetPosition()
    while True:
        segs = [g for g in shapes(f) if g.GetShape() == pcbnew.SHAPE_T_SEGMENT]
        short = sorted((g for g in segs if 0 < math.hypot(g.GetStart().x - g.GetEnd().x, g.GetStart().y - g.GetEnd().y) <= limit),
                       key=lambda g: (g.GetLayer(), g.GetStart().x, g.GetStart().y, g.GetEnd().x, g.GetEnd().y))
        if not short:
            return done
        g = short[0]
        keep, drop = sorted(((g.GetStart().x, g.GetStart().y), (g.GetEnd().x, g.GetEnd().y)),
                            key=lambda p: (-math.hypot(p[0] - o.x, p[1] - o.y), p))
        layer = g.GetLayer()
        f.Remove(g)
        for s in segs:
            if s.GetLayer() != layer or (s.GetStart() == g.GetStart() and s.GetEnd() == g.GetEnd()):
                continue
            if (s.GetStart().x, s.GetStart().y) == drop:
                s.SetStart(pcbnew.VECTOR2I(*keep))
            if (s.GetEnd().x, s.GetEnd().y) == drop:
                s.SetEnd(pcbnew.VECTOR2I(*keep))
        done.append((layer, keep, drop))


def box(f):
    out = []
    p = f.GetPosition()
    for layer in CY:
        c = f.GetCourtyard(layer)
        if c.OutlineCount():
            bb = c.BBox()
            out.append((layer, bb.GetLeft() - p.x, bb.GetTop() - p.y, bb.GetRight() - p.x, bb.GetBottom() - p.y, c.OutlineCount()))
    return tuple(out)


def trial_boxes(f, n, rng):
    """The courtyard boxes of f over n rebuilds from new line objects made in a random order: {box: times seen}."""
    f.BuildCourtyardCaches()
    seen = {box(f): 1}
    for _ in range(n):
        old = shapes(f)
        geo = [(g.GetLayer(), g.GetStart(), g.GetEnd(), g.GetWidth()) for g in old]
        for g in old:
            f.Remove(g)
        made = {}
        for i in rng.sample(range(len(geo)), len(geo)):
            s = pcbnew.PCB_SHAPE(f, pcbnew.SHAPE_T_SEGMENT)
            s.SetLayer(geo[i][0])
            s.SetStart(geo[i][1])
            s.SetEnd(geo[i][2])
            s.SetWidth(geo[i][3])
            made[i] = s
        for i in range(len(geo)):
            f.Add(made[i])
        f.BuildCourtyardCaches()
        seen[box(f)] = seen.get(box(f), 0) + 1
    return seen


def main():
    trials = int(sys.argv[sys.argv.index("--trials") + 1]) if "--trials" in sys.argv else 0
    b = pcbnew.LoadBoard(sys.argv[1])
    fps = sorted(b.GetFootprints(), key=lambda f: f.GetReference())
    rng = random.Random(1)
    fails = tried = 0
    for f in fps:
        for layer, p, q, d in near_ends(f):
            fails += 1
            print(f"FAIL courtyard {f.GetReference()} ({f.GetFPIDAsString()}): end points {p} and {q} on {b.GetLayerName(layer)}"
                  f" are {d} nm apart (KiCad joins within {CHAIN}): the outline can build two ways")
        if trials and shapes(f) and all(g.GetShape() == pcbnew.SHAPE_T_SEGMENT for g in shapes(f)):
            tried += 1
            seen = trial_boxes(f, trials, rng)
            if len(seen) > 1:
                fails += 1
                print(f"FAIL courtyard {f.GetReference()}: {len(seen)} boxes from the same lines over {trials} rebuilds: "
                      + "; ".join(f"{v} x {k}" for k, v in sorted(seen.items(), key=lambda kv: -kv[1])))
    print(f"courtyard check: {len(fps)} footprints, two different courtyard end points must be over {NEAR} nm apart"
          + (f", {tried} all-line courtyards rebuilt {trials} times each" if trials else "") + f"; {fails} failures")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
