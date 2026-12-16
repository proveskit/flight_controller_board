"""mkspec.py <links.json> <out spec> [extra net ...]: the plan spec of a variant: every open signal link as a leg (ground and J42 fingers named open
by ruling stay out), FC_RESET with review V's settings, the TP2 / J16 openings of spec_v1. Prints the F9_EXTRA list."""
import json, sys
L = json.load(open(sys.argv[1])); legs = {}
for n, ls in L.items():
    if n in ("GND", "F2_SCL", "F2_SDA"): continue
    legs[n] = [[l["a"], l["b"], {"lc": [1.5, 1.0, 1.3]} if n == "FC_RESET" else {}] for l in ls if l["a"] != l["b"]]
json.dump({"legs": legs, "open": [[154.3, 100.4, 171.0, 101.3], [154.3, 100.4, 155.3, 105.3]]}, open(sys.argv[2], "w"))
print(",".join(sorted(legs)))
