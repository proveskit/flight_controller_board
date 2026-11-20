"""Placement distances the stage 4 review asked for, measured on a placed board (pad box to pad box, mm), and a
penalty the order tuner adds for each one that is short. KiCad python: sensor_place_check.py <board.kicad_pcb>
  magnetometer U15 to the solar pass FETs Q4, Q39, Q40 (current beside the sensor)        want >= 10
  NTC TH1 to the inductors L1, L4, L5 (it must read the cell, not the buck)               want >= 8
  cell thermometers U32-U35 to the fuses F1-F5                                            want >= 6
  ADC U50 reference capacitor C138 to any switch-node pad or pour                         want >= 5
  IMU U7 to the RF connectors RF1, RF2 and the coin cell holder BT1                       want >= 5"""
import math
import sys

import pcbnew

b = pcbnew.LoadBoard(sys.argv[1])
mm = pcbnew.ToMM


def boxes(ref):
    return [p.GetBoundingBox() for p in b.FindFootprintByReference(ref).Pads()]


def gap(A, B):
    best = 9e9
    for a in A:
        for c in B:
            dx = max(mm(a.GetLeft()) - mm(c.GetRight()), mm(c.GetLeft()) - mm(a.GetRight()), 0)
            dy = max(mm(a.GetTop()) - mm(c.GetBottom()), mm(c.GetTop()) - mm(a.GetBottom()), 0)
            best = min(best, math.hypot(dx, dy))
    return best


sw = [p.GetBoundingBox() for f in b.GetFootprints() for p in f.Pads() if p.GetNetname().split("/")[-1] in ("SW1", "SW2", "3v3SW", "5vSW")]
# U15 is the coarse backup magnetometer (decision 2026-11-20; a clean one goes on a face board): its distance to the
# solar FETs is a preference with a small weight, not something that should decide the placement
rows = [("U15 to solar FETs", min(gap(boxes("U15"), boxes(q)) for q in ("Q4", "Q39", "Q40")), 10.0, 60),
        ("TH1 to inductors", min(gap(boxes("TH1"), boxes(q)) for q in ("L1", "L4", "L5")), 8.0, 300),
        ("thermometers to fuses", min(gap(boxes(u), boxes(f)) for u in ("U32", "U33", "U34", "U35") for f in ("F1", "F2", "F3", "F4", "F5")), 6.0, 300),
        ("C138 to switch nodes", gap(boxes("C138"), sw), 5.0, 300),
        ("U7 to RF connectors and BT1", min(gap(boxes("U7"), boxes(q)) for q in ("RF1", "RF2", "BT1")), 5.0, 200)]
pen = 0.0
# the PSRAM beside its OSPI pins (U18 to U5, pad to pad): every mm of the six lines over 60 mm in total costs
u18 = {p.GetNetname(): p.GetPosition() for p in b.FindFootprintByReference("U18").Pads()}
ospi = sum(mm((u18[p.GetNetname()] - p.GetPosition()).EuclideanNorm()) for p in b.FindFootprintByReference("U5").Pads()
           if "OSPI" in p.GetNetname() and p.GetNetname() in u18)
print(f"OSPI pad to pad, sum of six: {ospi:.1f} mm (want <= 60)" + ("  LONG" if ospi > 60 else ""))
pen += 15.0 * max(0.0, ospi - 60.0)
for name, d, want, w in rows:
    short = max(0.0, want - d)
    pen += w * short / want * 3
    print(f"{name}: {d:.2f} mm (want {want})" + ("  SHORT" if short else ""))
print(f"penalty {pen:.0f}")
