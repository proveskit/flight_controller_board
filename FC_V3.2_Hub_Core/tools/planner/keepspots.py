"""keepspots.py <escape board.json of the base (tools/escape_dump.py)> <keeps.json> <nets of the plan, comma separated>: the via spots the plan must
not take. For every pad cluster with an open connection that the escape gate passes on the base board by a via spot of its own, and that is no
net of the plan: a core of the spot (CORE mm2, the gate's least is 0.05) and the way to it from the cluster's copper, both read off the gate's own
measure (escape_check.main() run on the base board; its regions through escape_check.REGIONS). keepsapply.py bars the plan's lines and vias from
each core and way, so no link and no rip-up can wall such a pad. Cores of different nets lie SITE_GAP apart or more (the gate's shared-pocket
rule: every net its own site at the same time). f9joint.py calls keeps() for the pads a link has just walled (only=...), on the plan as it stood
before that link; run as a script it writes the list for every open pad of a board (89 on main: held all from the start they cost the plan links).
Run s7j: the keeps were a list made by hand from the pads earlier trial plans had walled (keeps_j2.json): after the gate learned "no via in a pad"
the kept core of R161.1 held 0.0036 mm2, and four re-plans walled R161.1 and left D20's three nets one site. Python with shapely."""
import sys, os, json, io, contextlib, collections, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import escape_check as E
from shapely.geometry import Point, Polygon, LineString, box
from shapely.ops import unary_union
from shapely.prepared import prep
CORE, STEP, FAR = 0.08, 0.05, 0.75      # mm2 of a core; the grid of the candidates and of the way; a core this far from the plan's own pads leaves them their way out (its bar is 0.6 mm)


def gate(d):
    """escape_check.main() on a board dump (a dict): its result rows, its regions per cluster, and what it printed."""
    fb = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False); json.dump(d, fb); fb.close()
    f = tempfile.NamedTemporaryFile(suffix=".json", delete=False); f.close(); E.REGIONS = {}; av = sys.argv; said = io.StringIO()
    try:
        sys.argv = ["escape_check.py", fb.name, f.name, "?"]
        with contextlib.redirect_stdout(said): E.main()
        res = json.load(open(f.name))
    finally: sys.argv = av; os.unlink(f.name); os.unlink(fb.name)
    reg, E.REGIONS = E.REGIONS, None
    return res, reg, said.getvalue()


def walled(said):
    """The gate's failures that copper makes, read off its lines: [(line, the pads it names)]. A list entry that is no longer needed is none
    (the emitter takes it off when the plan is laid)."""
    out = []
    for ln in said.splitlines():
        if not ln.startswith("FAIL escape:") or "is not needed" in ln: continue
        body = ln[len("FAIL escape: "):]
        if body.startswith("shared pocket: "): pads = [p for part in body[len("shared pocket: "):].split(" reach via spots")[0].split("; ") for p in part.split(" [")[0].split(", ")]
        elif "is walled in" in body: pads = body.split(" [")[0].split(", ")
        else: pads = []
        out.append((ln, pads))
    return out


NECK = 0.036      # the gate follows a region through a neck of any width: a grid node this near the region counts (no neck falls between the nodes)


def way_in(region, src, dst, margin=2.0):
    """A polyline along region from the copper src to the core dst (breadth first on a STEP grid, its nodes within NECK of the region): under two
    points when they touch, None when no way is found."""
    if src.distance(dst) < STEP: return []
    x0, y0, x1, y1 = box(*src.union(dst).bounds).buffer(margin).bounds
    nx, ny = int((x1 - x0) / STEP) + 1, int((y1 - y0) / STEP) + 1; R = prep(region.buffer(NECK)); S = prep(src.buffer(STEP)); D = prep(dst.buffer(NECK))
    pt = lambda i, j: Point(x0 + i * STEP, y0 + j * STEP); inr = {}
    ok = lambda i, j: inr.setdefault((i, j), 0 <= i < nx and 0 <= j < ny and R.contains(pt(i, j)))
    sx0, sy0, sx1, sy1 = src.buffer(STEP).bounds
    start = [(i, j) for i in range(int((sx0 - x0) / STEP), int((sx1 - x0) / STEP) + 2) for j in range(int((sy0 - y0) / STEP), int((sy1 - y0) / STEP) + 2) if S.contains(pt(i, j)) and ok(i, j)]
    par = {q: None for q in start}; todo = collections.deque(start)
    while todo:
        q = todo.popleft()
        if D.contains(pt(*q)):
            path = []
            while q is not None: path.append([round(x0 + q[0] * STEP, 4), round(y0 + q[1] * STEP, 4)]); q = par[q]
            return path[::-1]
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            n = (q[0] + di, q[1] + dj)
            if n not in par and ok(*n): par[n] = q; todo.append(n)
    return None


def keeps(d, plan_nets, only=None, held=()):
    """The keeps of a board dump d. only: pad names: the clusters that hold one of them, a net of the plan among them (its keep is marked own:
    held against the other nets, open to its own). held: keeps that stand already: the new cores keep the gap from theirs."""
    sh = lambda n: n.split("/")[-1]; res, reg, _ = gate(d); out = []; cores = [(h["net"], Polygon(h["core"])) for h in held if "core" in h]      # cores: (net, geometry) chosen so far
    laid = unary_union([E.pad_geom(p, l) for p in d["pads"] if sh(p["net"]) in plan_nets and not (only and (p["ref"] + "." + p["pin"]) in only) for l in p["poly"]] or [Polygon()])
    for r in sorted(res, key=lambda r: (r["spot"], r["net"], r["pads"])):      # the pads with the least room choose first
        if r["net"] == "GND" or r["spot"] < E.MIN_SPOT or (only is None and r["net"] in plan_nets) or (only is not None and not set(r["pads"]) & set(only)): continue
        g = reg[r["net"], r["ci"]]; own = unary_union([o for o in g["own"].values() if not o.is_empty]); gap = E.SITE_GAP[1] if g["mcu"] else E.SITE_GAP[0]
        cands = []      # the best core of each of the four pieces nearest the cluster's copper
        for tight in (False, True):      # tight: no core stands the full gap from the other nets' cores: the one farthest from them is held
          if cands: break
          for piece in sorted((p for p in E.parts(g["vs"]) if p.area >= E.MIN_SPOT), key=lambda p: own.distance(p))[:4]:
              x0, y0, x1, y1 = piece.bounds; step = max(STEP, ((x1 - x0) * (y1 - y0) / 400) ** 0.5); P_ = prep(piece); best = None
              for i in range(int((x1 - x0) / step) + 2):
                  for j in range(int((y1 - y0) / step) + 2):
                      q = Point(x0 + i * step, y0 + j * step)
                      if not P_.contains(q): continue
                      for rr in (0.17, 0.2, 0.25, 0.3, 0.4, 0.5):
                          c = piece.intersection(q.buffer(rr)); c = max(E.parts(c), key=lambda w: w.area) if not c.is_empty else c
                          if not c.is_empty and c.area >= CORE: break
                      else: continue
                      apart = min((c.distance(cg) for n, cg in cores if n != r["net"]), default=99.0)
                      if apart < gap and not tight: continue
                      score = ((min(apart, gap),) if tight else ()) + (min(laid.distance(c), FAR) if not laid.is_empty else FAR, -own.distance(c), -rr)
                      if best is None or score > best[0]: best = (score, c)
              if best: cands.append(best)
        picks = []      # (not far enough from the plan's pads, mm of way, layer, way, core): the shortest way wins
        for score, core in cands:
            for l in E.RL:
                if not g["got"][l].is_empty and g["got"][l].buffer(NECK).intersects(core):
                    src = g["own"][l] if not g["own"][l].is_empty else own; w = [] if src.distance(core) < STEP else way_in(g["got"][l], src, core)
                    if w is None: w = way_in(g["got"][l], src, core, 10.0)
                    if w is None: continue      # no way found on the grid: not this core on this layer
                    if len(w) < 2: w = None      # the core touches the copper: nothing to hold between them
                    picks.append((score[-3] < FAR, 0.0 if w is None else LineString(w).length, E.RL.index(l), w, core))
        if not picks:
            print("  NO KEEP %s %s: spot %.3f mm2 holds no core %g mm from the cores of the other nets with a way found on the grid" % (r["net"], ",".join(r["pads"]), r["spot"], gap)); continue
        _, length, wk, w, core = min(picks, key=lambda t: t[:3])
        near = min((core.distance(cg) for n, cg in cores if n != r["net"]), default=99.0); cores.append((r["net"], core))
        if near < gap: print("  TIGHT %s %s: its core lies %.2f mm from another net's (under %g): the gate's shared-pocket rule decides on the virtual board" % (r["net"], ",".join(r["pads"]), near, gap))
        out.append(dict(net=r["net"], pads=r["pads"], spot=r["spot"], core=[list(q) for q in core.exterior.coords], core_area=round(core.area, 4), way=w, wayk=wk, mcu=g["mcu"], own=r["net"] in plan_nets))
        print("  keep %s %s: spot %.3f mm2, core %.3f mm2 round (%.2f, %.2f), %.2f mm from the plan's pads, way %.2f mm on %s" % (r["net"], ",".join(r["pads"][:3]), r["spot"], core.area, core.centroid.x, core.centroid.y, laid.distance(core) if not laid.is_empty else 99, length, E.RL[wk]))
    return out


if __name__ == "__main__":
    ks = keeps(json.load(open(sys.argv[1])), set(sys.argv[3].split(","))); json.dump(ks, open(sys.argv[2], "w"), indent=0); print("%d via spots to hold in %s" % (len(ks), sys.argv[2]))
