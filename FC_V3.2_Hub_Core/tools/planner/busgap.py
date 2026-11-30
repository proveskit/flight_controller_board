"""busgap.py <vb dir or board.json>: the beside-rules of bus_report.py --check on the virtual board (vb.json), with the gate's own measure and the
gate's own tables (tools/buses.py), for EVERY net the gate judges, planned or not (a line that is laid again changes the reading of the lines beside it):
  - an I2C net beside a fast or switching line (buses.I2C_FAST: FIRE, heater, PWM, VSOLAR, BST, SDRV, SPI0, OSPI, SDMMC1_CK, USB, SW1, SW2, 3v3SW,
    5vSW) closer than I2C_FAST_GAP for more than I2C_FAST_MAX mm;
  - an analog ILM line beside a switching line (buses.SW_NOISY) closer than SW_NOISY_GAP for more than SW_NOISY_MAX mm;
  - a load-switching enable (buses.SW_LOAD) beside an ILM line or an I2C clock (buses.SW_LOAD_QUIET), same numbers.
The measure is bus_report.measure(): the net's lines are walked in 0.1 mm steps; a step counts beside another net when that net's copper on the
layer is closer than the gap (copper to copper) and runs within 26 degrees of the same direction; summed per neighbour, the worst neighbour is
judged. Run s7j, build b2: plan jg8 passed the virtual board and the build found ILM_F2 10.6 mm beside F5_SCL. One FAIL line per breach, exit 1."""
import sys, os, json, math
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buses as B
STEP = 0.1; sh = lambda n: n.split("/")[-1]


def pdist(q, a, e):
    dx, dy = e[0] - a[0], e[1] - a[1]; L = dx * dx + dy * dy
    u = 0.0 if L == 0 else max(0.0, min(1.0, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / L))
    return math.hypot(q[0] - a[0] - u * dx, q[1] - a[1] - u * dy)


def beside_table(tracks):
    """{net: {other net: mm beside it at under gap}} as a function of gap, for the tracks of a board dump (net, layer, x1, y1, x2, y2, w)."""
    segs, grid = {}, {}
    for t in tracks:
        a, e = (t["x1"], t["y1"]), (t["x2"], t["y2"]); sg = (sh(t["net"]), a, e, t["w"] / 2, t["layer"]); segs.setdefault(sg[0], []).append(sg)
        for i in range(int(min(a[0], e[0]) - 1), int(max(a[0], e[0]) + 1) + 1):
            for j in range(int(min(a[1], e[1]) - 1), int(max(a[1], e[1]) + 1) + 1): grid.setdefault((sg[4], i, j), []).append(sg)

    def beside(n, gap):
        out = {}
        for _, a, e, hw, L in segs.get(n, ()):
            ln = math.dist(a, e); k = max(1, int(round(ln / STEP)))
            for s in range(k + 1):
                q = (a[0] + (e[0] - a[0]) * s / k, a[1] + (e[1] - a[1]) * s / k); near = set()
                for o in grid.get((L, int(q[0]), int(q[1])), ()):
                    if o[0] != n and pdist(q, o[1], o[2]) - o[3] - hw < gap - 1e-6:
                        lo = math.dist(o[1], o[2])
                        if ln > 1e-6 and lo > 1e-6 and abs(((e[0] - a[0]) * (o[2][0] - o[1][0]) + (e[1] - a[1]) * (o[2][1] - o[1][1])) / (ln * lo)) > 0.9: near.add(o[0])
                for o in near: out[o] = out.get(o, 0.0) + ln / k
        return out
    return segs, beside


def breaches(tracks, planned=()):
    """[(net, rule, neighbour, mm, gap, limit)] over the limit, and the worst reading per rule. planned: the nets of the plan: those the gate's
    tables do not hold yet are judged as nets of the enable, fault and current-monitor groups (the emitter adds them there)."""
    segs, beside = beside_table(tracks); bad = []; worst = {}
    fast = lambda o: any(k in o for k in B.I2C_FAST[0]) or o in B.I2C_FAST[1]
    noisy = lambda o: "ILM" not in o and (any(k in o for k in B.SW_NOISY[0]) or o in B.SW_NOISY[1])
    quiet = lambda o: any(k in o for k in B.SW_LOAD_QUIET)
    i2c = [n for v in B.I2C.values() for n in v["nets"]]; sw = sorted({n for v in B.SW.values() for n in v["nets"]} | {n for n in planned if n not in i2c})
    rules = [("an I2C line beside a fast line", i2c, fast, B.I2C_FAST_GAP, B.I2C_FAST_MAX),
             ("an analog ILM line beside a switching line", [n for n in sw if "ILM" in n], noisy, B.SW_NOISY_GAP, B.SW_NOISY_MAX),
             ("a load-switching enable beside an ILM line or an I2C clock", [n for n in sw if B.SW_LOAD(n)], quiet, B.SW_NOISY_GAP, B.SW_NOISY_MAX)]
    for what, nets, pick, gap, lim in rules:
        w = (0.0, "none", "none"); cnt = 0
        for n in nets:
            if n not in segs: continue
            cnt += 1; o, L = max(((o, L) for o, L in beside(n, gap).items() if pick(o)), key=lambda kv: kv[1], default=("none", 0.0))
            if L > w[0]: w = (L, n, o)
            if L > lim: bad.append((n, what, o, L, gap, lim))
        worst[what] = (cnt,) + w
    return bad, worst


if __name__ == "__main__":
    f = sys.argv[1]; d = json.load(open(f if f.endswith(".json") else f + "/vb.json"))
    bad, worst = breaches(d["tracks"], () if f.endswith(".json") else [n for n in json.load(open(f + "/plan.json")) if not n.startswith("_")])
    for n, what, o, L, gap, lim in bad: print("FAIL %s (%s) runs %.1f mm beside %s at under %g mm (limit %g)" % (n, what, L, o, gap, lim))
    for what, (cnt, L, n, o) in worst.items(): print("  %s: %d nets, worst %.1f mm (%s beside %s)" % (what, cnt, L, n, o))
    print("bus spacing on the virtual board: %d breaches" % len(bad)); sys.exit(1 if bad else 0)
