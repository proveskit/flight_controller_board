"""mkoff2.py <tools dir> <base0/now_orig.json> <group> <off.json> [<off.json> ...] [--check]: recipes_sw.OFF[<group>] written from the drop lists of the what-if
base (drop.py), one list per net: the same segments and vias in the frame of U18, like the groups, each item anchored on the first pad of its net. After run
s9b's mkoff.py, which wrote one net and replaced the whole table: this one keeps every other group's list and writes its own again when it is there.
The planner's python."""
import sys, os, json, re
args = [a for a in sys.argv[1:] if a != "--check"]; T, nowf, group = args[:3]; d = json.load(open(nowf))
u = next(f for f in d["fps"] if f["ref"] == "U18"); assert abs(u["rot"]) < 1e-6
rel = lambda x, y: (round(x - u["x"], 6), round(y - u["y"], 6)); LN = {"F.Cu": "F", "L3_SIG": "L3", "B.Cu": "B"}; near = lambda a, b: abs(a - b) < 0.002; sh = lambda n: n.split("/")[-1]; its = []; said = []
for offf in args[3:]:
    off = json.load(open(offf)); net = off["net"]
    pad = next("%s.%s" % (p["ref"], p["pin"]) for p in sorted(d["pads"], key=lambda p: (p["ref"], p["pin"])) if sh(p["net"]) == net)
    for l, x1, y1, x2, y2 in off["tracks"]:      # the dump's own coordinates (to the nm): the list is rounded
        hit = [t for t in d["tracks"] if sh(t["net"]) == net and t["layer"] == l and ((near(t["x1"], x1) and near(t["y1"], y1) and near(t["x2"], x2) and near(t["y2"], y2)) or (near(t["x2"], x1) and near(t["y2"], y1) and near(t["x1"], x2) and near(t["y1"], y2)))]
        assert len(hit) == 1, (net, l, x1, y1, x2, y2, len(hit)); t = hit[0]; its.append(("trk", pad + "@U18", [rel(t["x1"], t["y1"]), rel(t["x2"], t["y2"])], t["w"], LN[l]))
    for x, y in off["vias"]:
        hit = [v for v in d["vias"] if sh(v["net"]) == net and near(v["x"], x) and near(v["y"], y)]; assert len(hit) == 1, (net, x, y, len(hit)); its.append(("via", pad + "@U18", rel(hit[0]["x"], hit[0]["y"])))
    said.append("%d segments, %d vias of %s" % (len(off["tracks"]), len(off["vias"]), net))
g = os.path.join(T, "recipes_sw.py"); t = open(g).read(); m = re.search(r"(?ms)^OFF = \{\n(.*?)^\}\n", t); assert m, "recipes_sw.py holds no OFF table"
body = re.sub(r"(?ms)^    %r: \[\n.*?^    \],\n" % group.lower(), "", m.group(1)) + "    %r: [\n%s    ],\n" % (group.lower(), "".join("        %r,\n" % (it,) for it in its))
t2 = t[:m.start(1)] + body + t[m.end(1):]
print("recipes_sw.OFF[%r]: %s" % (group.lower(), "; ".join(said)))
if "--check" not in sys.argv: open(g, "w").write(t2)
