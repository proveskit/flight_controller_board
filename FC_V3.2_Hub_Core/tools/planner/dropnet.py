"""dropnet.py <tag> <new tag> NET [NET ...]: a plan with the new links of the named nets taken out after the search (runs/<new tag>.rep.json): for a
link the build's gates refuse where planning again without it gives a worse plan (run s7j: ILM_F2 of plan ja, 10.6 mm beside F5_SCL; without it
in the search BATT_SCL keeps a via that walls R161.1). Only copper comes off, so every clearance the virtual board measured still holds; a reviewed
line that was laid again to make room for the link stays where the plan put it. A re-laid reviewed net is refused. Then vcheck.sh, gndv.py and
emit_recipes.py on the new tag."""
import sys, os, json
W = os.environ["PLANNER_WORK"]; rep = json.load(open("%s/runs/%s.rep.json" % (W, sys.argv[1]))); nets = sys.argv[3:]
for n in nets:
    e = rep["plan"][n]; assert not e["blob"] and n not in rep.get("relaid", []), "%s is reviewed copper: not dropped here" % n
    print("%s: %d lines and %d vias taken out of the plan" % (n, len(e["tracks"]), len(e["vias"]))); e["tracks"] = []; e["vias"] = []
    for l in rep["links"]:
        if l["net"] == n and l["closed"]: l["closed"] = False; rep["open"][n] = rep["open"].get(n, 0) + 1
rep["tag"] = sys.argv[2]; rep["dropped_after"] = sorted(set(rep.get("dropped_after", [])) | set(nets))
json.dump(rep, open("%s/runs/%s.rep.json" % (W, sys.argv[2]), "w"))
