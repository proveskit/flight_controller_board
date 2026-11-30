"""fastgap.py <vb dir>: buses.I2C_FAST and buses.SW_NOISY on the virtual board: per planned ILM net
the length of its lines closer than SW_NOISY_GAP (0.31 mm) to a switching line, over SW_NOISY_MAX (5.0 mm) fails; per planned I2C net the length of its lines closer than I2C_FAST_GAP (0.31 mm, copper to
copper, same layer) to a fast or switching net, summed per neighbour; over I2C_FAST_MAX (5.0 mm) fails (bus_report.py --check reads the same rule)."""
import sys, json, collections
from rv import *
d = sys.argv[1]; b = Board(d + "/now.json"); plan = json.load(open(d + "/plan.json")); sh = lambda n: n.split("/")[-1]; RL = ["F.Cu", "L3_SIG", "B.Cu"]
FAST = (("FIRE", "ENABLE_Heater", "Heater Output", "PWM", "VSOLAR", "BST", "SDRV", "SPI0_SCK", "SPI0_MOSI", "SPI0_MISO", "OSPI", "SDMMC1_CK", "USB_DP", "USB_DM", "USB_D+", "USB_D-"), ("SW1", "SW2", "3v3SW", "5vSW"))
NOISY = (("FIRE", "ENABLE", "INH_EN", "Heater Output", "DEPLOY", "PWM", "VSOLAR", "BST", "SDRV", "SPI0_SCK", "OSPI", "SCL"), ("SW1", "SW2", "3v3SW", "5vSW"))      # buses.SW_NOISY
isi2c = lambda n: "SCL" in n or "SDA" in n; isilm = lambda n: "ILM" in n


def measure(what, quiet, names, label):
    isfast = lambda n: "ILM" not in n and (any(k in n for k in names[0]) or n in names[1])
    cu = collections.defaultdict(list)
    for t in b.tracks:
        if t["layer"] in RL and isfast(sh(t["net"])): cu[(sh(t["net"]), RL.index(t["layer"]))].append(seg_geom(t))
    for v in b.vias:
        if isfast(sh(v["net"])):
            for k in range(3): cu[(sh(v["net"]), k)].append(Point(v["x"], v["y"]).buffer(v["d"] / 2))
    for n, e in plan.items():
        if isfast(n):
            for k, pl in e["tracks"]: cu[(n, k)].append(LineString(pl).buffer(0.1))
            for x, y in e["vias"]:
                for k in range(3): cu[(n, k)].append(Point(x, y).buffer(0.3))
    G = {key: unary_union(g).buffer(0.31 + 0.1) for key, g in cu.items()}; bad = 0; worst = (0, "")
    for n, e in plan.items():
        if not quiet(n): continue
        tot = collections.Counter()
        for k, pl in e["tracks"]:
            ln = LineString(pl)
            for (m, kk), g in G.items():
                if kk == k and m != n: tot[m] += ln.intersection(g).length
        for m, L in tot.items():
            if L > worst[0]: worst = (L, "%s beside %s" % (n, m))
            if L > 5.0: bad += 1; print("FAIL %s runs %.1f mm beside the %s %s at under 0.31 mm (limit 5.0)" % (n, L, label, m))
    print("%s measure: %d planned nets, worst %.1f mm (%s), %d failures" % (what, sum(1 for n in plan if quiet(n)), worst[0], worst[1], bad))


measure("ILM switching-line", isilm, NOISY, "switching line")
measure("I2C fast-line", isi2c, FAST, "fast line")
