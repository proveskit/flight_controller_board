"""legprobe.py: where one more via would cut an L5 leg under the leg gate's limit, measured point by point; the source of the neck boxes of viabar.txt.

  legprobe.py probe <now.json> <out.tsv> <net> <source> <load> x0 x1 y0 y1 step
      one new 0.6 mm via of another net at each point of the grid, the leg from <source> to <load> read by l5_leg_check.judge() on the virtual
      planes (planes.py) of the base dump (mkbase.sh, base0/now.json). One row a point: x, y, the cut in mm, 1 when it is under the limit.
      About 2 s a point where the via stands in the pour; rows of several runs may be joined with cat.
  legprobe.py boxes <tsv> [<tsv> ...] [margin]
      the points under the limit as boxes "x0,y0,x1,y1;..." for viabar.txt: each point with <margin> mm round it (default: the grid's step, so that
      no place between a measured failure and the next point stays open), runs of a row joined, rows of one run joined.
Planner's python (numpy, shapely)."""
import sys, os, json, re
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)


def probe(now, out, net, source, load, x0, x1, y0, y1, st):
    import planes as PL
    now = json.load(open(now)); P = PL.Planes(now, cuts={net: (source, (load,), ())})
    read = lambda: next(float(m.group(1)) for m in (re.search(r"loads ([0-9.]+) mm \(limit", t) for t in P.memo["leg"]) if m)
    bad = P.check(dict(now), only=("leg",), say=lambda t: None)["leg"]
    print("base: %s %s -> %s %.1f mm, %d FAIL" % (net, source, load, read(), len(bad)), flush=True)
    nx, ny = int(round((x1 - x0) / st)) + 1, int(round((y1 - y0) / st)) + 1
    with open(out, "w") as f:
        for j in range(ny):
            for i in range(nx):
                x, y = round(x0 + i * st, 4), round(y0 + j * st, 4)
                d = dict(now, vias=now["vias"] + [dict(net="PROBE", x=x, y=y, d=0.6, drill=0.3, top="F.Cu", bot="B.Cu")])
                bad = P.check(d, only=("leg",), say=lambda t: None)["leg"]
                f.write("%.2f\t%.2f\t%.1f\t%d\n" % (x, y, read(), 1 if bad else 0))
            f.flush(); print("row %d of %d" % (j + 1, ny), flush=True)
    print("PROBEDONE %d points" % (nx * ny))


def boxes(files, margin=None):
    rows = sorted({(float(y), float(x), int(bad)) for f in files for x, y, cut, bad in (t.split() for t in open(f) if t.strip())})
    xs = sorted({x for _, x, _ in rows}); st = round(min(b - a for a, b in zip(xs, xs[1:])), 4); m = st if margin is None else margin
    runs = []      # (y, x first, x last) of each run of failing points in a row
    for y, x, bad in rows:
        if not bad: continue
        if runs and runs[-1][0] == y and abs(x - runs[-1][2] - st) < 1e-6: runs[-1][2] = x
        else: runs.append([y, x, x])
    out = []       # [x first, x last, y first, y last]: rows of one run joined
    for y, xa, xb in runs:
        q = next((o for o in out if o[0] == xa and o[1] == xb and abs(y - o[3] - st) < 1e-6), None)
        if q: q[3] = y
        else: out.append([xa, xb, y, y])
    return ";".join("%g,%g,%g,%g" % (round(xa - m, 4), round(ya - m, 4), round(xb + m, 4), round(yb + m, 4)) for xa, xb, ya, yb in out)


if __name__ == "__main__":
    a = sys.argv[2:]
    if sys.argv[1] == "probe": probe(a[0], a[1], a[2], a[3], a[4], *map(float, a[5:10]))
    else:
        fs = [x for x in a if os.path.exists(x)]; ms = [float(x) for x in a if not os.path.exists(x)]
        print(boxes(fs, ms[0] if ms else None))
