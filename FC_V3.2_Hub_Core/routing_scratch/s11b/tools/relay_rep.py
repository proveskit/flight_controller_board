"""relay_rep.py <tools dir> <base0/now_orig.json> <rep in> <rep out> <off.json> [<off.json> ...]: a frozen plan on a what-if base (drop.py) that lays PART of a
reviewed I2C net again, written as emit_recipes.py reads a net laid again: the net's plan becomes its whole block of recipes_i2c.py as it stands (the polylines
and vias, in board coordinates) less the segments and vias of the off list, plus the plan's new lines and vias, and the net is named in "relaid". emit_recipes.py
then replaces the block by its own code. Every off item must be in the block, once (to 0.002 mm); nothing else of the block changes place."""
import sys, os, json, re, ast
T, nowf, repin, repout = sys.argv[1:5]; d = json.load(open(nowf)); rep = json.load(open(repin)); u = next(f for f in d["fps"] if f["ref"] == "U18"); assert abs(u["rot"]) < 1e-6
s = open(os.path.join(T, "recipes_i2c.py")).read(); a = s.index("\nI2C = [\n") + len("\nI2C = [\n"); z = s.index("\n]\n", a) + 1
blocks = {bl.split("\n")[0][6:]: bl for bl in re.split(r"(?m)^(?=    # )", s[a:z])}; K = {"F": 0, "L3": 1, "B": 2}; LAY = {"F.Cu": 0, "L3_SIG": 1, "B.Cu": 2}
ab = lambda q: (round(q[0] + u["x"], 4), round(q[1] + u["y"], 4)); near = lambda p, q: abs(p[0] - q[0]) < 0.002 and abs(p[1] - q[1]) < 0.002
for offf in sys.argv[5:]:
    off = json.load(open(offf)); net = off["net"]; e = rep["plan"][net]; assert not e["blob"] and net not in rep.get("relaid", []), net
    its = [ast.literal_eval(l.strip().rstrip(",")) for l in blocks[net].split("\n")[1:] if l.strip()]
    assert all(it[0] == "via" or (it[0] == "trk" and it[3] == 0.2) for it in its), "%s: a line of the block is not 0.2 mm wide" % net
    want = [(LAY[l], (x1, y1), (x2, y2)) for l, x1, y1, x2, y2 in off["tracks"]]; hit = [0] * len(want); tracks = []
    for it in its:
        if it[0] != "trk": continue
        k = K[it[4]]; pts = [ab(q) for q in it[2]]; run = [pts[0]]
        for p, q in zip(pts, pts[1:]):
            m = [i for i, (wk, w1, w2) in enumerate(want) if wk == k and ((near(p, w1) and near(q, w2)) or (near(p, w2) and near(q, w1)))]
            if m:
                assert len(m) == 1; hit[m[0]] += 1
                if len(run) > 1: tracks.append([k, run])
                run = [q]
            else: run.append(q)
        if len(run) > 1: tracks.append([k, run])
    assert hit == [1] * len(want), "%s: off items not once in the block: %s" % (net, [w for w, h in zip(want, hit) if h != 1])
    vias = [list(ab(it[2])) for it in its if it[0] == "via"]; assert all(len(it) == 3 for it in its if it[0] == "via")
    for x, y in off["vias"]:
        m = [v for v in vias if near(v, (x, y))]; assert len(m) == 1, (net, x, y); vias.remove(m[0])
    print("%s: block %d lines, %d vias; %d segments, %d vias off; plan adds %d lines, %d vias" % (net, sum(1 for it in its if it[0] == "trk"), sum(1 for it in its if it[0] == "via"), len(want), len(off["vias"]), len(e["tracks"]), len(e["vias"])))
    e["tracks"] = tracks + e["tracks"]; e["vias"] = vias + e["vias"]; rep["relaid"] = sorted(rep.get("relaid", []) + [net])
json.dump(rep, open(repout, "w")); print("relaid %s -> %s" % (rep["relaid"], repout))
