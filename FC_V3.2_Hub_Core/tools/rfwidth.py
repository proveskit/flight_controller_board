"""50-ohm width on L1 over L2 ground: microstrip (Hammerstad-Jensen) and grounded CPW (Wadell conformal map).
Usage: rfwidth.py  -> table for the JLC stackups considered."""
import math
def K_ratio(k):  # K(k)/K'(k)
    kp = math.sqrt(1 - k * k)
    if k <= 0.7071:
        return math.pi / math.log(2 * (1 + math.sqrt(kp)) / (1 - math.sqrt(kp)))
    return math.log(2 * (1 + math.sqrt(k)) / (1 - math.sqrt(k))) / math.pi
def ms_z(w, h, er, t):
    w = w + t / math.pi * math.log(4 * math.e / math.sqrt((t / h) ** 2 + (t / (w * math.pi + 1.1 * t * math.pi)) ** 2)) * (1 + 1 / er) / 2
    u = w / h
    a = 1 + math.log((u**4 + (u / 52) ** 2) / (u**4 + 0.432)) / 49 + math.log(1 + (u / 18.1) ** 3) / 18.7
    b = 0.564 * ((er - 0.9) / (er + 3)) ** 0.053
    ee = (er + 1) / 2 + (er - 1) / 2 * (1 + 10 / u) ** (-a * b)
    f = 6 + (2 * math.pi - 6) * math.exp(-((30.666 / u) ** 0.7528))
    return 60 / math.sqrt(ee) * math.log(f / u + math.sqrt(1 + (2 / u) ** 2)), ee
def gcpw_z(w, s, h, er):
    k1 = w / (w + 2 * s)
    k3 = math.tanh(math.pi * w / (4 * h)) / math.tanh(math.pi * (w + 2 * s) / (4 * h))
    r1, r3 = K_ratio(k1), K_ratio(k3)
    ee = (1 + er * r3 / r1) / (1 + r3 / r1)
    return 60 * math.pi / math.sqrt(ee) / (r1 + r3), ee
def solve(fn, lo=0.05, hi=2.0):
    for _ in range(60):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if fn(m) > 50 else (lo, m)
    return (lo + hi) / 2
T = 0.035
rows = [("V5e JLC04161H-7628 (heritage)", 0.2104, 4.4), ("JLC06161H-7628 (chosen)", 0.2104, 4.4),
        ("JLC06161H-3313", 0.0994, 4.1), ("JLC06161H-2116", 0.127 + 0.0964, 4.2)]
print(f"{'stackup':34} {'h mm':>7} {'Er':>5} {'MS w50':>7} {'GCPW w50 (s=0.2)':>17} {'Z of V5e 0.3424/0.2':>20}")
for name, h, er in rows:
    wms = solve(lambda w: ms_z(w, h, er, T)[0])
    wg = solve(lambda w: gcpw_z(w, 0.2, h, er)[0])
    print(f"{name:34} {h:7.4f} {er:5.2f} {wms:7.3f} {wg:17.3f} {gcpw_z(0.342392, 0.2, h, er)[0]:20.1f}")
