"""keepsrefresh.py <escape board.json of the base (mkbase.sh: base0/esc.json)> <old start list> <new start list>: a start list of plan.sh
(keeps_j2.json, keeps_f1.json) made again for the board the plan starts from. The pads are the old list's; every core and way is measured anew by
keepspots.keeps() from the escape gate's own regions on this board (the gate's rules as they stand, no via in a pad among them). A pad that is
whole on this board, or that the gate gives no via spot of MIN_SPOT, gets no keep and is printed. Each new core is then measured against the
gate's via spot of its pad: one that holds less than MIN_SPOT of it fails (exit 1) and nothing is written.
Run s7u: keeps_j2.json was made on main's copper before the gate refused a via in a pad; its core for R161.1 held 0.0036 mm2 of the spot.
Python with shapely (HUBCORE_SHAPELY_PY)."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import keepspots as K, f9nets
from shapely.geometry import Polygon

E = K.E


def inside(core, reg, net, pads, res):
    """mm2 of a core that lies in the gate's via spot of the cluster that holds one of pads (None: no such open cluster on this board)."""
    for r in res:
        if r["net"] == net and set(r["pads"]) & set(pads): return Polygon(core).intersection(reg[net, r["ci"]]["vs"]).area, r["spot"]
    return None, None


def main():
    d = json.load(open(sys.argv[1])); old = json.load(open(sys.argv[2])); plan = set(f9nets.ALL)
    res, reg, _ = K.gate(d); bad = 0
    new = K.keeps(d, plan, only={p for k in old for p in k["pads"]})
    got = {(k["net"], p): k for k in new for p in k["pads"]}
    print("net\tpads of the old list\told core in today's spot mm2\tspot today mm2\tnew core in the spot mm2\tnew keep")
    for k in old:
        if "core" not in k: continue
        a0, spot = inside(k["core"], reg, k["net"], k["pads"], res); n = next((got[k["net"], p] for p in k["pads"] if (k["net"], p) in got), None)
        if n is None:
            print("%s\t%s\t%s\t%s\t-\tnone: %s" % (k["net"], ",".join(k["pads"]), "-" if a0 is None else "%.4f" % a0, "-" if spot is None else "%.4f" % spot,
                                                    "no open connection at this pad on this board" if spot is None else "the gate's spot is under %g mm2" % E.MIN_SPOT if spot < E.MIN_SPOT else "keepspots.py found no core in it (its NO KEEP line)")); continue
        a1, _ = inside(n["core"], reg, n["net"], n["pads"], res)
        if a1 is None or a1 < E.MIN_SPOT: bad += 1; print("FAIL start list: the new core of %s [%s] holds %.4f mm2 of the gate's via spot (under %g)" % (",".join(n["pads"]), n["net"], a1 or 0.0, E.MIN_SPOT))
        print("%s\t%s\t%s\t%.4f\t%.4f\t%s" % (k["net"], ",".join(k["pads"]), "-" if a0 is None else "%.4f" % a0, spot, a1 or 0.0, ",".join(n["pads"]) + (" (own lane)" if n.get("own") else "")))
    seen = []; new = [k for k in new if not (id(k) in seen or seen.append(id(k)))]
    least = min((inside(k["core"], reg, k["net"], k["pads"], res)[0] for k in new), default=0.0)
    print("start list: %d keeps of %d old entries, least core in its spot %.4f mm2 (the gate's least %g), %d failures" % (len(new), len(old), least, E.MIN_SPOT, bad))
    if bad: sys.exit(1)
    json.dump(new, open(sys.argv[3], "w"), indent=0)


if __name__ == "__main__":
    main()
