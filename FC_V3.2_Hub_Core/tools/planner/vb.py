"""vb.py <runs/tag.rep.json> <out dir>: the VIRTUAL board of a plan (JSON only, no KiCad): the escape dump of main with the reviewed copper of every
re-laid net taken off and the plan's lines and vias (new links and re-laid nets) put on. Writes <out>/vb.json (for escape_check.py, via_keepout_check.py,
fire_keepout_check.py), <out>/now.json + slots.json + plan.json (for check.py) and <out>/moved.json (what each re-laid reviewed net changed)."""
import sys, os, json, math
from emit_cut import cut, inside
from cal import linew
HERE = os.path.dirname(os.path.abspath(__file__)); S = os.environ["PLANNER_WORK"]
BL = json.load(open(S + "/base0/blobs.json")); RL = ["F.Cu", "L3_SIG", "B.Cu"]; sh = lambda n: n.split("/")[-1]; r4 = lambda v: round(v, 4)


def virtual(d, plan, relaid, gnd=()):
    """The board dump d (escape_dump.py or dump.py) with the reviewed copper of the re-laid nets off and the plan's lines and vias on, in place.
    Returns (segments off, vias off, segments on, vias on)."""
    full = {sh(p["net"]): p["net"] for p in d["pads"] if p["net"]}
    kt = set(); kv = set()
    for n in relaid:
        for k, pts, w in BL[n]["tracks"]:
            for a, c in zip(pts, pts[1:]): kt.add((full[n], RL[k], r4(a[0]), r4(a[1]), r4(c[0]), r4(c[1]))); kt.add((full[n], RL[k], r4(c[0]), r4(c[1]), r4(a[0]), r4(a[1])))
        for x, y, dd in BL[n]["vias"]: kv.add((full[n], r4(x), r4(y)))
    n0 = len(d["tracks"]), len(d["vias"])
    d["tracks"] = [t for t in d["tracks"] if (t["net"], t["layer"], r4(t["x1"]), r4(t["y1"]), r4(t["x2"]), r4(t["y2"])) not in kt]; d["vias"] = [v for v in d["vias"] if (v["net"], r4(v["x"]), r4(v["y"])) not in kv]
    off = n0[0] - len(d["tracks"]), n0[1] - len(d["vias"])
    nt = nv = 0; tmpl_t = dict(d["tracks"][0]); tmpl_v = dict(d["vias"][0])
    for n, e in plan.items():
        for k, pl in e["tracks"]:
            for a, c in zip(pl, pl[1:]):
                ts = [0.0] + cut(a, c) + [1.0]
                for t0, t1 in zip(ts, ts[1:]):
                    p0 = (a[0] + t0 * (c[0] - a[0]), a[1] + t0 * (c[1] - a[1])); p1 = (a[0] + t1 * (c[0] - a[0]), a[1] + t1 * (c[1] - a[1])); mid = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
                    w = 0.15 if inside(mid) and inside(p0) and inside(p1) else linew(n)
                    assert w >= linew(n) or linew(n) == 0.2, "%s: a wide line inside the 0.15 mm region" % n
                    d["tracks"].append(dict(tmpl_t, net=full[n], layer=RL[k], w=w, x1=p0[0], y1=p0[1], x2=p1[0], y2=p1[1], arc=False)); nt += 1
        for x, y in e["vias"]:
            d["vias"].append(dict(tmpl_v, net=full[n], x=x, y=y, d=0.6, drill=0.3, top="F.Cu", bot="B.Cu")); nv += 1
    for x, y in gnd: d["vias"].append(dict(tmpl_v, net="GND", x=x, y=y, d=0.6, drill=0.3, top="F.Cu", bot="B.Cu"))
    return off + (nt, nv)


if __name__ == "__main__":
    rep = json.load(open(sys.argv[1])); out = sys.argv[2]; os.makedirs(out, exist_ok=True)
    plan = {n: e for n, e in rep["plan"].items() if not e["blob"] and (e["tracks"] or e["vias"])}
    relaid = [n for n in plan if n in BL and n in rep.get("relaid", [])]
    gf = sys.argv[1].replace(".rep.json", ".gnd.json"); gnd = json.load(open(gf))["vias"] if os.path.exists(gf) else []      # gndv.py: the ground vias of the re-laid I2C nets
    d = json.load(open(S + "/base0/now.json")); virtual(d, {}, relaid); json.dump(d, open(out + "/now.json", "w"))      # check.py's board: without the plan
    d = json.load(open(S + "/base0/esc.json")); off = virtual(d, plan, relaid, gnd); json.dump(d, open(out + "/vb.json", "w"))
    print("virtual board: %d segments and %d vias of %d re-laid reviewed nets off; %d segments and %d vias of %d planned nets on" % (off[0], off[1], len(relaid), off[2], off[3], len(plan)))
    json.dump(plan, open(out + "/plan.json", "w")); json.dump(rep.get("held", []), open(out + "/held.json", "w")); json.dump((rep.get("spec") or {}).get("open", []), open(out + "/open.json", "w")); moved = {}
    L = lambda trs: sum(math.dist(a, c) for t in trs for a, c in zip(t, t[1:]))
    for n in relaid:
        old = [(k, [tuple(q) for q in pts]) for k, pts, w in BL[n]["tracks"]]; new = [(k, [tuple(q) for q in pts]) for k, pts in plan[n]["tracks"]]
        from shapely.geometry import LineString, MultiLineString
        from shapely.ops import unary_union
        dev = 0.0; away = 0.0
        for k in range(3):
            o = [LineString(p) for kk, p in old if kk == k and len(p) > 1]; nw = [LineString(p) for kk, p in new if kk == k and len(p) > 1]
            if not nw: continue
            ob = unary_union(o).buffer(0.08) if o else None
            for g in nw:
                rest = g if ob is None else g.difference(ob); away += rest.length
                if not rest.is_empty: dev = max(dev, (g.hausdorff_distance(unary_union(o)) if o else 99.0))
        ov = {(r4(x), r4(y)) for x, y, dd in BL[n]["vias"]}; nvs = {(r4(x), r4(y)) for x, y in plan[n]["vias"]}
        moved[n] = dict(len_old=round(L([p for k, p in old]), 1), len_new=round(L([p for k, p in new]), 1), vias_old=len(ov), vias_new=len(nvs), vias_moved=len(nvs - ov), mm_off_old_copper=round(away, 1), farthest_mm=round(dev, 2))
    json.dump(moved, open(out + "/moved.json", "w"), indent=1)
    for n, m in moved.items(): print("  re-laid %-16s %6.1f -> %6.1f mm, vias %d -> %d (%d at new places), %5.1f mm off its old copper, farthest %.2f mm" % (n, m["len_old"], m["len_new"], m["vias_old"], m["vias_new"], m["vias_moved"], m["mm_off_old_copper"], m["farthest_mm"]))
    os.system("cp %s/basef/slots.json %s/slots.json" % (S, out))
