"""fastgap.py <vb dir>: buses.I2C_FAST on the virtual board: per planned I2C net the length of its lines closer than I2C_FAST_GAP (0.31 mm, copper to
copper, same layer) to a fast or switching net, summed per neighbour; over I2C_FAST_MAX (5.0 mm) fails (bus_report.py --check reads the same rule)."""
import sys, json, collections
from rv import *
d = sys.argv[1]; b = Board(d + "/now.json"); plan = json.load(open(d + "/plan.json")); sh = lambda n: n.split("/")[-1]; RL = ["F.Cu", "L3_SIG", "B.Cu"]
FAST = (("FIRE", "ENABLE_Heater", "Heater Output", "PWM", "VSOLAR", "BST", "SDRV", "SPI0_SCK", "SPI0_MOSI", "SPI0_MISO", "OSPI", "SDMMC1_CK", "USB_DP", "USB_DM", "USB_D+", "USB_D-"), ("SW1", "SW2", "3v3SW", "5vSW"))
isfast = lambda n: any(k in n for k in FAST[0]) or n in FAST[1]; isi2c = lambda n: "SCL" in n or "SDA" in n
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
    if not isi2c(n): continue
    tot = collections.Counter()
    for k, pl in e["tracks"]:
        ln = LineString(pl)
        for (m, kk), g in G.items():
            if kk == k and m != n: tot[m] += ln.intersection(g).length
    for m, L in tot.items():
        if L > worst[0]: worst = (L, "%s beside %s" % (n, m))
        if L > 5.0: bad += 1; print("FAIL %s runs %.1f mm beside the fast line %s at under 0.31 mm (limit 5.0)" % (n, L, m))
print("I2C fast-line measure: %d planned I2C nets, worst %.1f mm (%s), %d failures" % (sum(1 for n in plan if isi2c(n)), worst[0], worst[1], bad))
