"""emit_recipes.py <runs/tag.rep.json> <GROUP> [--check]: a plan written into the recipe files as drawn copper.

  tools/recipes_i2c.py   the block of every reviewed I2C net the plan laid again is replaced by the plan's lines and vias (the mux
                         fan-out FAN, the other nets and the ground vias stand as they are; the sites of gndv.py, runs/tag.gnd.json,
                         are added to the GND block);
  tools/recipes_sw.py    the new links become the group GROUP (laid last; written again when it is there already), PLACED gains the
                         parts of their nets.
Lines are cut at the edge of the 0.15 mm region inside the mcu_escape area (0.15 mm wide inside); in recipes_sw.py a via wholly
inside the MCU's courtyard is 0.5 / 0.2, as emit_sw.py wrote the groups before. The base is $PLANNER_WORK/base0/now.json (mkbase.sh):
the plan holds for that board only. A reviewed FIRE line laid again is refused (its groups are plans of their own).
--check  writes nothing; prints what would change.
Running it twice gives the same files."""
import sys, os, json, math, re
os.environ.setdefault("SWQ_NETS", "")
from rv import *
from emit_cut import cut, inside
from cal import linew
import f9nets

HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.dirname(HERE); WORK = os.environ["PLANNER_WORK"]
LN = ("F", "L3", "B"); sh = lambda n: n.split("/")[-1]


def items(b, net, e, pad, small):
    f18 = b.fp["U18"]; assert abs(f18["rot"]) < 1e-6
    rel = lambda q: (round(q[0] - f18["x"], 4), round(q[1] - f18["y"], 4)); court = poly(f18["court"]); out = []
    for k, pl in e["tracks"]:
        ps = []
        for a, c in zip(pl, pl[1:]):
            ts = [0.0] + cut(a, c) + [1.0]
            for t0, t1 in zip(ts, ts[1:]):
                p0 = (a[0] + t0 * (c[0] - a[0]), a[1] + t0 * (c[1] - a[1])); p1 = (a[0] + t1 * (c[0] - a[0]), a[1] + t1 * (c[1] - a[1])); mid = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
                w = 0.15 if inside(mid) and inside(p0) and inside(p1) else linew(net)
                assert w >= linew(net) or linew(net) == 0.2, "%s: a wide line inside the 0.15 mm region" % net
                if ps and ps[-1][0] == w and math.dist(ps[-1][1][-1], p0) < 1e-9:
                    pp = ps[-1][1]      # a point on a straight run is not kept
                    if len(pp) >= 2 and abs((pp[-1][0] - pp[-2][0]) * (p1[1] - pp[-1][1]) - (pp[-1][1] - pp[-2][1]) * (p1[0] - pp[-1][0])) < 1e-9: pp[-1] = p1
                    else: pp.append(p1)
                else: ps.append((w, [p0, p1]))
        for w, pts in ps: out.append(("trk", pad + "@U18", [rel(q) for q in pts], w, LN[k]))
    for x, y in e["vias"]:
        out.append(("via", pad + "@U18", rel((x, y))) + ((0.5, 0.2) if small and court.contains(Point(x, y).buffer(0.3)) else ()))
    return out


def block(net, its):
    return "    # %s\n" % net + "".join("    %r,\n" % (it,) for it in its)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]; check = "--check" in sys.argv
    rep = json.load(open(args[0])); group = args[1]; assert re.fullmatch(r"[A-Z][A-Z0-9]*", group), group
    b = Board(WORK + "/base0/now.json")
    plan = {n: e for n, e in rep["plan"].items() if not e["blob"] and (e["tracks"] or e["vias"])}
    relaid = [n for n in sorted(plan) if n in rep.get("relaid", [])]; new = [n for n in sorted(plan) if n not in relaid]
    assert not [n for n in relaid if n not in f9nets.I2C], "a reviewed line outside the I2C plan was laid again: %s" % [n for n in relaid if n not in f9nets.I2C]
    pads = {sh(n): sorted(e["pads"], key=lambda p: (p["ref"], p["pin"])) for n, e in b.bynet.items() if n}
    first = lambda n, ref: next(("%s.%s" % (p["ref"], p["pin"]) for p in pads[n] if p["ref"] == ref), "%s.%s" % (pads[n][0]["ref"], pads[n][0]["pin"]))
    # recipes_i2c.py: the blocks of the nets laid again
    f = os.path.join(TOOLS, "recipes_i2c.py"); s = open(f).read(); a = s.index("\nI2C = [\n") + len("\nI2C = [\n"); z = s.index("\n]\n", a) + 1
    blocks = re.split(r"(?m)^(?=    # )", s[a:z]); names = [bl.split("\n")[0][6:] for bl in blocks]
    assert all(n in names for n in relaid), [n for n in relaid if n not in names]
    blocks = [block(n, items(b, n, plan[n], first(n, "U3"), False)) if n in relaid else bl for n, bl in zip(names, blocks)]
    gf = args[0].replace(".rep.json", ".gnd.json"); gp = "U3.%s" % next(p["pin"] for p in b.pads if p["ref"] == "U3" and sh(p["net"]) == "GND")
    gnd = [("via", gp + "@U18", (round(x - b.fp["U18"]["x"], 4), round(y - b.fp["U18"]["y"], 4))) for x, y in (json.load(open(gf))["vias"] if os.path.exists(gf) else [])]
    gi = next(i for i, n in enumerate(names) if n.startswith("GND vias"))
    blocks[gi] += "".join("    %r,\n" % (g,) for g in gnd if "%r," % (g,) not in blocks[gi])
    s2 = s[:a] + "".join(blocks) + s[z:]
    # recipes_sw.py: the group of the new links, PLACED, GROUPS
    g = os.path.join(TOOLS, "recipes_sw.py"); t = open(g).read()
    sys.path.insert(0, TOOLS); import recipes_sw
    body = "".join(block(n, items(b, n, plan[n], first(n, "U18"), True)) for n in new)
    t2 = re.sub(r"(?ms)^%s = \[\n.*?^\]\n" % group, "", t)
    t2 = t2.replace("\nGROUPS = [", "\n%s = [\n%s]\nGROUPS = [" % (group, body), 1)
    gs = [x for x in re.search(r"(?m)^GROUPS = \[(.*)\]$", t2).group(1).split("), (")]
    if not any("'%s'" % group.lower() in x for x in gs): t2 = re.sub(r"(?m)^(GROUPS = \[.*)\]$", r"\1, ('%s', %s)]" % (group.lower(), group), t2)
    placed = dict(recipes_sw.PLACED)
    for n in new:
        for p in pads[n]: placed[p["ref"]] = (round(b.fp[p["ref"]]["x"], 4), round(b.fp[p["ref"]]["y"], 4), round(b.fp[p["ref"]]["rot"] % 360, 1))
    for r, v in recipes_sw.PLACED.items(): assert placed[r] == v, "%s stands at %s on the base; recipes_sw.PLACED says %s" % (r, placed[r], v)
    t2 = re.sub(r"(?ms)^PLACED = \{\n.*?^\}\n", "PLACED = {\n" + "".join("    %r: %r,\n" % (r, placed[r]) for r in sorted(placed)) + "}\n", t2, count=1)
    cnt = lambda ns: (sum(len(plan[n]["tracks"]) for n in ns), sum(len(plan[n]["vias"]) for n in ns))
    print("recipes_i2c.py: %d nets laid again (%s): %d lines, %d vias; %d ground vias of gndv.py in the GND block" % ((len(relaid), " ".join(relaid)) + cnt(relaid) + (len(gnd),)))
    print("recipes_sw.py: group %s, %d nets (%s): %d lines, %d vias; PLACED %d -> %d parts" % ((group, len(new), " ".join(new)) + cnt(new) + (len(recipes_sw.PLACED), len(placed))))
    if check: print("nothing written (--check): recipes_i2c.py %s, recipes_sw.py %s" % ("would change" if s2 != s else "same", "would change" if t2 != t else "same")); return
    open(f, "w").write(s2); open(g, "w").write(t2)


if __name__ == "__main__":
    main()
