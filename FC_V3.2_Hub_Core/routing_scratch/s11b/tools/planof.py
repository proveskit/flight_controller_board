"""planof.py <rep.json> [net ...]: each planned net's lines and vias (study aid)."""
import json, sys
r = json.load(open(sys.argv[1]))
for n, p in r["plan"].items():
    if (p["tracks"] or p["vias"]) and (len(sys.argv) < 3 or n in sys.argv[2:]):
        for k, pts in p["tracks"]: print(n, "FLB"[k] if k < 3 else k, " ".join("(%.2f,%.2f)" % tuple(q) for q in pts))
        print(n, "vias", p["vias"])
