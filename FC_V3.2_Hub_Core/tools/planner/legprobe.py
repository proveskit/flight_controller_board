"""legprobe.py: where one more via would cut an L5 leg under the leg gate's limit, measured point by point; the source of the leg boxes of viabar.txt.
Every leg the gate judges is measured: each pour of tiles.L5_FEED from its source to each of its gated loads. No list of places is kept: the
points are a grid over each fed pour's own bounds.

  legprobe.py probe <now.json> <out.tsv> <step> [k n]
      one new 0.6 mm via of another net at each point of the grid (multiples of <step>) over the fed pours; where its antipad reaches a pour,
      that pour's legs read by l5_leg_check.judge() on the virtual planes (planes.py) of the base dump (mkbase.sh, base0/now.json). One row a
      point and pour: x, y, the least cut in mm, 1 when a leg is under the limit, the pour, the cut of each leg ("U45=2.8,..."). k n: rows k
      of every n (to run n processes).
  legprobe.py boxes <tsv> [<tsv> ...] [margin [step]]
      the points under the limit as boxes "x0,y0,x1,y1;..." for viabar.txt: each point with <margin> mm round it (default: the grid's step,
      so that no place between a measured failure and the next point stays open), runs of a row joined, rows of one run joined.
  legprobe.py fill <now.json> <out.tsv> [k n]
      every node of the planner's 0.05 mm grid that viabar.txt leaves open and whose via reaches a fed pour. The gate rasters a pour at 0.1 mm
      and an antipad is 1.101 mm wide, so a via takes 11 or 12 rows of cells with its place, and a leg at the limit fails along lines one node
      wide that no coarser grid sees. Nodes are read four at a time (2 x 2, all four vias at once: a pour that keeps its cut with the four
      antipads out keeps it with any one of them); the nodes of a block that fails, and of a block by a leg's feed, one by one. Rows as
      `probe`, for the nodes read one by one. Make its boxes with `boxes <tsv> ... 0.02 0.05`.
  legprobe.py legs <tsv> [<tsv> ...]
      per leg: the least cut over all points, how many points take it under the limit, and how many leg boxes of viabar.txt hold them.
  legprobe.py outside <now.json> <gap> [every]
      one more via at points <gap> mm outside the leg boxes of viabar.txt: exit 1 when one takes a leg under the limit.
  legprobe.py nodes <now.json> <reach> <n>
      one more via at n of the planner's nodes within <reach> mm of a leg box and in none: exit 1 when one takes a leg under the limit.
  legprobe.py check <now.json> <n> <tsv> [<tsv> ...]
      judge() with nothing replaced at n points of the files (those nearest the limit first): every leg's cut must be the row's.
The measure is judge() itself but for two functions it calls. The cut's value is solved in C (gridflow.c: the same unit flow on the gate's own
grid, feeds and cells; the gate's solver in python takes 2.5 s a leg), and not at all where the via takes no cell the base's flow runs through.
The grid is the gate's own on the base, and with a via only the rows that a changed ring spans are rastered again, by the gate's own lines.
`check` and a case of planner_test.py hold both against the gate's functions.
Every measure is of one copper (review P, P6). `probe` and `fill` write "# copper <hash>" as the first line of their file, the hash mkbase.sh put
beside the dump (base0/copper.txt); `boxes` prints it before its boxes and stops when its files name two coppers; `viabar.py write` takes only
boxes of the base's copper. `fill`, `outside` and `nodes` read viabar.txt as the list of shut nodes: each stops with the FAIL line of
viabar.hold() when the list is of other copper than the base, so pass 2 cannot run against the old list and be named for the new copper.
`check` stops when its files are not of the base's copper, `legs` when they are not of viabar.txt's (review Q, Q4). A file that names a copper
in any line but its first (two files joined by hand) stops `boxes`, `legs` and `check`, and a boxes file of that kind stops `viabar.py write`.
What stays open: the rows carry no copper, so rows moved by hand into a file of other copper, or a joined file with its second line taken out,
read as that file's copper.
Planner's python (numpy, shapely); cc for gridflow.c."""
import sys, os, json, re, math, ctypes, subprocess, tempfile, atexit, shutil
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
VIA = dict(net="PROBE", d=0.6, drill=0.3, top="F.Cu", bot="B.Cu"); NODE = 0.05
LEGLINE = re.compile(r"L5 leg (\S+) (\S+) -> (\S+): minimum cut ([0-9.]+) mm")
KNOWN = {}      # (grid's frame, source cells, load cells) -> (the pour's cells, the cells a maximum flow runs through, its value) of the first pour solved
GRIDS = {}      # a pour's bounds -> [(its edges, its grid)] of up to four pours rastered by the gate's function
LIB = []
ROWWISE = [0]   # rows fast_grid has rastered again by itself: planner_test.py reads it, to know that its case ran that path


def lib():
    if not LIB:
        d = tempfile.mkdtemp(prefix="legprobe_"); atexit.register(shutil.rmtree, d, ignore_errors=True)
        subprocess.check_call(["cc", "-O2", "-shared", "-o", d + "/gridflow.dylib", os.path.join(HERE, "gridflow.c")])
        L = ctypes.CDLL(d + "/gridflow.dylib"); L.gridflow.restype = ctypes.c_int
        L.gridflow.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]; LIB.append(L)
    return LIB[0]


def flow_cut(g, src, dst):
    """l5_leg_check.min_cut()'s value (flow, None): the maximum flow from the cells src to the cells dst over the pour's grid, one unit per
    shared cell edge, capped at CAP. A pour that is a pour solved before less some cells, none of them on that flow's paths, has that flow
    still and no larger one: it is not solved again (a via away from a leg's paths, most of the probe's points)."""
    import numpy as np
    import planes as PL
    CAP = PL.LEG.CAP; x0, y0, nx, ny, m = g; src, dst = set(src), set(dst)
    if src & dst: return CAP, None
    a = np.frombuffer(bytes(m), np.uint8); key = (x0, y0, nx, ny, frozenset(src), frozenset(dst)); old = KNOWN.get(key)
    if old is not None and not (a & ~old[0]).any() and not (old[1] & ~a).any(): return old[2], None
    s = np.array(sorted(src), np.int32); t = np.array(sorted(dst), np.int32); used = np.zeros(len(a), np.uint8)
    flow = lib().gridflow(nx, ny, a.tobytes(), s.ctypes.data, len(s), t.ctypes.data, len(t), CAP, used.ctypes.data)
    if old is None and len(KNOWN) < 64: KNOWN[key] = (a.copy(), used, flow)
    return flow, None


def fast_grid(rings):
    """l5_leg_check.grid(): a pour by the gate's function when it shares few edges with those rastered before (the base as dumped; the first
    pour with a via, whose rings shapely has written its own way); else from the nearest of them, with the rows that an edge not in both
    spans rastered again (a row's cells follow from the edges that cross it alone)."""
    import planes as PL
    if not rings: return None
    H = PL.LEG.H; rs = [tuple(map(tuple, r)) for r in rings]; edges = [(a, e) for r in rs for a, e in zip(r, r[1:] + r[:1])]
    key = (min(x for r in rs for x, _ in r), min(y for r in rs for _, y in r), max(x for r in rs for x, _ in r), max(y for r in rs for _, y in r))
    refs = GRIDS.setdefault(key, []); now = set(edges)
    ch, old = min((([q for q in edges if q not in r[0]] + [q for q in r[0] if q not in now], r) for r in refs), key=lambda c: len(c[0]), default=(None, None))
    if ch is None or len(ch) > len(edges) / 4:
        g = GATE[0](rings)
        if len(refs) < 4: refs.append((frozenset(edges), g))
        return g
    x0, y0, nx, ny, m0 = old[1]
    if not ch: return old[1]
    m = bytearray(m0); rows = sorted({j for a, e in ch for j in range(max(0, int((min(a[1], e[1]) - y0) / H) - 1), min(ny, int((max(a[1], e[1]) - y0) / H) + 2))})
    runs = [[rows[0], rows[0]]]      # the rows to raster, as runs: the changed edges of two vias lie far apart
    for j in rows[1:]:
        if j == runs[-1][1] + 1: runs[-1][1] = j
        else: runs.append([j, j])
    ROWWISE[0] += len(rows)
    for j0, j1 in runs:
        ylo, yhi = y0 + (j0 + 0.5) * H, y0 + (j1 + 0.5) * H; near = [(a, e) for a, e in edges if max(a[1], e[1]) >= ylo and min(a[1], e[1]) <= yhi]
        for j in range(j0, j1 + 1):
            y = y0 + (j + 0.5) * H; m[j * nx:(j + 1) * nx] = bytes(nx)
            xs = sorted(a[0] + (y - a[1]) * (e[0] - a[0]) / (e[1] - a[1]) for a, e in near if (a[1] <= y < e[1]) or (e[1] <= y < a[1]))
            for xa, xb in zip(xs[0::2], xs[1::2]):
                ia, ib = max(0, math.ceil((xa - x0) / H - 0.5)), min(nx - 1, math.floor((xb - x0) / H - 0.5))
                if ib >= ia: m[j * nx + ia:j * nx + ib + 1] = b"\x01" * (ib - ia + 1)
    return x0, y0, nx, ny, m


import planes as _PL      # noqa: E402
GATE = (_PL.LEG.grid, _PL.LEG.min_cut)      # the gate's own functions


def measure(now, gate=False, feed=None):
    """f(x, y) -> [(pour, least cut, fails, {load: cut})] for one more via at (x, y): a row for each fed pour its antipad reaches. f.at(points)
    is the same for all the vias at once. gate: with nothing of judge() replaced. feed: the pours with their sources and loads (tiles.L5_FEED,
    the gate's own table, when None)."""
    import planes as PL
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    import shapely
    legs = {net: (source, loads, ()) for net, (source, loads, info) in (feed or PL.LEG.CUTS).items()}; P = {}; area = {}; fed = {}
    for net in legs:      # one virtual board a pour: its planes hold that pour's zones alone, so a via is cut out of nothing else
        zs = [z for z in now["zones"] if PL.sh(z["net"]) == net and PL.PLANE["L5"] in z.get("rings", {})]
        P[net] = PL.Planes(dict(now, zones=zs), cuts={net: legs[net]})
        area[net] = unary_union([Polygon(r[0], r[1:]) for z in zs for r in z["rings"][PL.PLANE["L5"]]]); shapely.prepare(area[net])
        g = GATE[0]([r for z in zs for poly in z["rings"][PL.PLANE["L5"]] for r in poly])
        pts = [(q["x"], q["y"]) for q in now["vias"] + [p for p in now["pads"] if p["drill"] > 0] if PL.sh(q["net"]) == net]
        fed[net] = sorted({q for ref in (legs[net][0],) + legs[net][1] for q in PL.LEG.feeds([(p["x"], p["y"]) for p in now["pads"] if p["ref"] == ref and PL.sh(p["net"]) == net], pts, g)})

    def read(net, d):
        saved = PL.LEG.grid, PL.LEG.min_cut; PL.LEG.grid, PL.LEG.min_cut = GATE if gate else (fast_grid, flow_cut)
        try: bad = P[net].check(d, only=("leg",), say=lambda t: None)["leg"]
        finally: PL.LEG.grid, PL.LEG.min_cut = saved
        cuts = {m.group(3): float(m.group(4)) for m in map(LEGLINE.search, P[net].memo["leg"]) if m}
        assert set(cuts) == set(legs[net][1]), (net, P[net].memo["leg"])
        return net, min(cuts.values()), len(bad), cuts

    def at(points):
        vs = [dict(VIA, x=x, y=y) for x, y in points]; d = dict(now, vias=now["vias"] + vs)
        return [read(net, d) for net in legs if any(area[net].intersects(PL.antipad(v)) for v in vs)]
    f = lambda x, y: at([(x, y)])
    f.at = at; f.base = [read(net, dict(now)) for net in legs]; f.bounds = {net: area[net].bounds for net in legs}; f.limit = PL.LEG.MIN_CUT
    f.by_feed = lambda x, y, r=1.5: any(math.hypot(x - a, y - b) < r for net in legs for a, b in fed[net])      # a via this near a feed's via may take its cells
    return f


def copper_of(now):
    """The copper hash of the base a dump lies in (mkbase.sh writes copper.txt beside now.json); None for a board given as a dict, not a file."""
    if not isinstance(now, str): return None
    f = os.path.join(os.path.dirname(os.path.abspath(now)), "copper.txt")
    if not os.path.exists(f): sys.exit("FAIL legprobe: no copper.txt beside %s (the copper its measure is of): run mkbase.sh again" % now)
    return open(f).read().strip()


def hold(now):
    """Stop when viabar.txt, about to be read as the list of shut nodes, was measured on other copper than the base of the dump (a file)."""
    import viabar
    if isinstance(now, str): viabar.hold(os.path.dirname(os.path.abspath(now)))


def files_copper(files):
    """The copper the probe files name in their first lines: one hash, None when none names one; stops when they name two, and when a file
    names a copper in any later line (two files joined by hand: `rows_of` reads such a line as a comment; review Q, Q4)."""
    import viabar
    got = set()
    for fn in files:
        with open(fn) as fh:
            got.add(viabar.copper(fh.readline()))
            late = next((k for k, t in enumerate(fh, 2) if t.startswith(viabar.HEAD)), None)
        if late: sys.exit("FAIL legprobe: %s names a copper again in line %d (files joined by hand?): a file names its copper in its first line alone" % (fn, late))
    if len(got) > 1: sys.exit("FAIL legprobe: the files were measured on more than one copper (%s): %s" % (", ".join(sorted(str(c) for c in got)), " ".join(files)))
    return got.pop() if got else None


def same_copper(files, want, what):
    """Stop when the probe files were not measured on the copper `want` (of `what`: the base, or viabar.txt)."""
    cu = files_copper(files)
    if cu != want or cu is None:
        sys.exit("FAIL legprobe: the files were measured on %s and %s is %s: %s" % ("copper " + cu if cu else "no copper they name", what, "copper " + want if want else "of no copper it names", " ".join(files)))


def rows_of(files):
    """{(x, y): [(least cut, fails, pour, {load: cut})]} of probe files."""
    out = {}
    for fn in files:
        for t in open(fn):
            c = t.split()
            if c and not t.startswith("#"): out.setdefault((float(c[0]), float(c[1])), []).append((float(c[2]), int(c[3]), c[4], {k: float(q) for k, q in (e.split("=") for e in c[5].split(","))} if len(c) > 5 else {}))
    return out


ROW = lambda x, y, got: "".join("%.3f\t%.3f\t%.1f\t%d\t%s\t%s\n" % (x, y, cut, 1 if bad else 0, net, ",".join("%s=%.1f" % e for e in cuts.items())) for net, cut, bad, cuts in got) or "%.3f\t%.3f\t%.1f\t0\t-\n" % (x, y, 8.0)
REACH = 0.6 / 2 + 0.3      # an antipad's reach from its via, rounded up


def probe(now, out, st, k=0, n=1, feed=None):
    cu = copper_of(now); now = json.load(open(now)) if isinstance(now, str) else now; f = measure(now, feed=feed)
    for net, cut, bad, cuts in f.base: print("base: %s %.1f mm, %d FAIL (%s)" % (net, cut, bad, ", ".join("%s %.1f" % c for c in cuts.items())), flush=True)
    N = lambda v: int(round(v / st)); pts = set()
    for x0, y0, x1, y1 in f.bounds.values():
        pts |= {(i, j) for i in range(N(x0 - REACH), N(x1 + REACH) + 1) for j in range(N(y0 - REACH), N(y1 + REACH) + 1)}
    todo = [q for q in sorted(pts, key=lambda q: (q[1], q[0])) if q[1] % n == k]; print("%d points" % len(todo), flush=True)
    with open(out, "w") as fo:
        if cu: fo.write("# copper %s\n" % cu)
        for c, (i, j) in enumerate(todo):
            x, y = round(i * st, 4), round(j * st, 4); fo.write(ROW(x, y, f(x, y)))
            if c % 500 == 499: fo.flush(); print("%d of %d" % (c + 1, len(todo)), flush=True)
    print("PROBEDONE %d points" % len(todo))


def fill(now, out, k=0, n=1, feed=None, bars=None):
    """bars: the boxes that shut nodes (viabar.txt's when None). Returns (nodes read, of them in blocks that passed, read one by one, failing)."""
    import numpy as np, viabar
    cu = copper_of(now)
    if bars is None: hold(now)
    now = json.load(open(now)) if isinstance(now, str) else now; f = measure(now, feed=feed); N = lambda v: int(round(v / NODE))
    lo = min(N(b[0] - REACH) for b in f.bounds.values()) // 2 * 2, min(N(b[1] - REACH) for b in f.bounds.values()) // 2 * 2
    hi = max(N(b[2] + REACH) for b in f.bounds.values()), max(N(b[3] + REACH) for b in f.bounds.values())
    shut = np.zeros((hi[1] - lo[1] + 2, hi[0] - lo[0] + 2), bool)
    for x0, y0, x1, y1 in (viabar.boxes() if bars is None else bars):
        shut[max(0, math.ceil(y0 / NODE - 1e-6) - lo[1]):max(0, math.floor(y1 / NODE + 1e-6) - lo[1] + 1), max(0, math.ceil(x0 / NODE - 1e-6) - lo[0]):max(0, math.floor(x1 / NODE + 1e-6) - lo[0] + 1)] = True
    seen = block = single = bad = 0
    with open(out, "w") as fo:
        if cu: fo.write("# copper %s\n" % cu)
        for J in range(lo[1], hi[1] + 1, 2):
            if (J // 2) % n != k: continue
            for I in range(lo[0], hi[0] + 1, 2):
                four = [(round(i * NODE, 4), round(j * NODE, 4)) for j in (J, J + 1) for i in (I, I + 1) if not shut[j - lo[1], i - lo[0]]]
                if not four: continue
                seen += len(four)
                if len(four) > 1 and not any(f.by_feed(x, y) for x, y in four) and not any(r[2] for r in f.at(four)): block += len(four); continue
                for x, y in four:
                    got = f(x, y); single += 1; bad += any(r[2] for r in got); fo.write(ROW(x, y, got))
            fo.flush(); print("row %d of %d: %d nodes, %d in blocks that pass, %d one by one, %d under the limit" % ((J - lo[1]) // 2, (hi[1] - lo[1]) // 2 + 1, seen, block, single, bad), flush=True)
    print("FILLDONE %d open nodes: %d in blocks that pass, %d read one by one, %d under the limit" % (seen, block, single, bad)); return seen, block, single, bad


def boxes(files, margin=None, st=None):
    R = rows_of(files); xs = sorted({x for x, _ in R}); st = round(min(b - a for a, b in zip(xs, xs[1:])), 4) if st is None else st; m = st if margin is None else margin
    runs = []      # (y, x first, x last) of each run of failing points in a row
    for y, x in sorted((y, x) for (x, y), rs in R.items() if any(q[1] for q in rs)):
        if runs and runs[-1][0] == y and abs(x - runs[-1][2] - st) < 1e-6: runs[-1][2] = x
        else: runs.append([y, x, x])
    out = []       # [x first, x last, y first, y last]: rows of one run joined
    for y, xa, xb in runs:
        q = next((o for o in out if o[0] == xa and o[1] == xb and abs(y - o[3] - st) < 1e-6), None)
        if q: q[3] = y
        else: out.append([xa, xb, y, y])
    return ";".join("%g,%g,%g,%g" % (round(xa - m, 4), round(ya - m, 4), round(xb + m, 4), round(yb + m, 4)) for xa, xb, ya, yb in out)


def inbox(x, y, bx): return any(x0 - 1e-9 <= x <= x1 + 1e-9 and y0 - 1e-9 <= y <= y1 + 1e-9 for x0, y0, x1, y1 in bx)


def legs(files, bx=None):
    """[(pour, load, (least cut, x, y), points under the limit, boxes of bx that hold one of them)], and a last row for all legs together.
    bx: the leg boxes of viabar.txt when None."""
    import planes as PL, viabar
    if bx is None: same_copper(files, viabar.copper(), "viabar.txt")      # its boxes are counted against the files' points
    R = rows_of(files); least = {}; fails = {}; inb = {}; bx = viabar.boxes()[viabar.PLAN_PA:] if bx is None else bx
    for (x, y), rs in R.items():
        for cut, bad, net, cuts in rs:
            for load, c in cuts.items():
                k = (net, load)
                if k not in least or c < least[k][0]: least[k] = (c, x, y)
                if c < PL.LEG.MIN_CUT - 1e-9: fails[k] = fails.get(k, 0) + 1; inb.setdefault(k, set()).update(i for i, q in enumerate(bx) if inbox(x, y, [q]))
    return [(k[0], k[1], least[k], fails.get(k, 0), len(inb.get(k, ()))) for k in sorted(least)] + [("all", "legs", min(least.values()), sum(1 for rs in R.values() if any(r[1] for r in rs)), len(set().union(*inb.values()) if inb else ()))]


def outside_points(gap):
    """Points <gap> mm outside the leg boxes of viabar.txt: off the middle of each side and off each corner, at the planner's 0.05 mm nodes,
    in no box of the list. Returns (points, number of leg boxes)."""
    import viabar
    bx = viabar.boxes(); leg = bx[viabar.PLAN_PA:]; node = lambda v: round(round(v / NODE) * NODE, 4); pts = set()
    for x0, y0, x1, y1 in leg:
        xs = (x0 - gap, (x0 + x1) / 2, x1 + gap); ys = (y0 - gap, (y0 + y1) / 2, y1 + gap)
        pts |= {(node(x), node(y)) for i, x in enumerate(xs) for j, y in enumerate(ys) if (i, j) != (1, 1)}
    return sorted(q for q in pts if not inbox(q[0], q[1], bx)), len(leg)


def held(now, pts, name, what):
    """One more via at each point: prints and returns those that take a leg under the limit."""
    f = measure(json.load(open(now))); bad = []; hit = 0
    for x, y in pts:
        got = f(x, y); hit += bool(got)
        for net, cut, nbad, cuts in got:
            if nbad: bad.append((x, y, net, cut)); print("FAIL legprobe %s: a via at (%.2f, %.2f), in no box, leaves %s %.1f mm" % (name, x, y, net, cut), flush=True)
    print("legprobe %s: %d %s (%d reach a fed pour), %d take a leg under %.1f mm" % (name, len(pts), what, hit, len(bad), f.limit)); return bad


def outside(now, gap, every=1):
    hold(now); pts, nleg = outside_points(gap); pts = pts[::every]; return held(now, pts, "outside", "points %g mm outside the %d leg boxes" % (gap, nleg))


def nodes(now, reach, n, seed=1):
    """n of the planner's 0.05 mm nodes that lie within <reach> mm of a leg box of viabar.txt and in no box, drawn with a fixed seed."""
    import random, viabar
    hold(now); bx = viabar.boxes(); leg = bx[viabar.PLAN_PA:]; rnd = random.Random(seed); pts = set(); N = lambda v: int(round(v / NODE))
    while len(pts) < n:
        x0, y0, x1, y1 = rnd.choice(leg); q = (round(rnd.randint(N(x0 - reach), N(x1 + reach)) * NODE, 4), round(rnd.randint(N(y0 - reach), N(y1 + reach)) * NODE, 4))
        if not inbox(q[0], q[1], bx): pts.add(q)
    return held(now, sorted(pts), "nodes", "nodes within %g mm of the %d leg boxes and in none" % (reach, len(leg)))


def check(now, n, files, feed=None):
    same_copper(files, copper_of(now), "the base"); now = json.load(open(now)); slow = measure(now, gate=True, feed=feed); R = rows_of(files); lim = slow.limit
    order = sorted((q for q in R if any(r[3] for r in R[q])), key=lambda q: (abs(min(r[0] for r in R[q]) - lim + 0.05), q))[:n]; off = 0
    for x, y in order:
        got = {net: cuts for net, cut, bad, cuts in slow(x, y)}; want = {r[2]: r[3] for r in R[(x, y)] if r[3]}
        if got != want: off += 1; print("DIFFER (%.3f, %.3f): judge %s, file %s" % (x, y, got, want), flush=True)
    print("CHECKDONE %d points by the gate's own grid and solver, %d differ" % (len(order), off)); return off


if __name__ == "__main__":
    a = sys.argv[2:]
    if sys.argv[1] == "probe": probe(a[0], a[1], float(a[2]), *map(int, a[3:5]))
    elif sys.argv[1] == "fill": fill(a[0], a[1], *map(int, a[2:4]))
    elif sys.argv[1] == "legs":
        for net, load, (c, x, y), nbad, nbox in legs(a): print("%s -> %s: least cut with one more via %.1f mm at (%.3f, %.3f); %d points under the limit, in %d boxes" % (net, load, c, x, y, nbad, nbox))
    elif sys.argv[1] == "outside": sys.exit(1 if outside(a[0], float(a[1]), int(a[2]) if len(a) > 2 else 1) else 0)
    elif sys.argv[1] == "nodes": sys.exit(1 if nodes(a[0], float(a[1]), int(a[2])) else 0)
    elif sys.argv[1] == "check": sys.exit(1 if check(a[0], int(a[1]), a[2:]) else 0)
    else:
        fs = [x for x in a if os.path.exists(x)]; ms = [float(x) for x in a if not os.path.exists(x)]; cu = files_copper(fs)
        print(("# copper %s\n" % cu if cu else "") + boxes(fs, *ms[:2]))
