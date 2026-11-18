"""Support-part families from a KiCad netlist, for the placer (review finding L6).

families(netlist, two_pin_prefixes) -> {ic_ref: [(part_ref, ic_pin), ...]} with, per IC:
- satellites: 2-pin parts sharing a local net (at most MAX_NET members, GND excluded) with the IC, crystals
  first, and each crystal's load caps;
- decoupling: rail caps (one pin on GND) on the IC's own sheet whose other pin is on one of the IC's power-pin
  rails, one per power pin, smallest value first.
Each part belongs to the first IC (in the given order) that claims it.
"""
import xml.etree.ElementTree as ET

MAX_NET = 6
POWER_PIN = ("VDD", "VCC", "VIN", "V+", "VBAT", "PVIN", "AVDD", "VDDA", "VDDIO", "VS_", "VREF", "VCAP", "VDDUSB",
             "VDDSMPS", "VDD11")
TWO_PIN = ("R", "C", "L", "D", "Y", "FB")


def _farads(v):
    m = {"p": 1e-12, "n": 1e-9, "u": 1e-6}
    try:
        return float(v[:-2]) * m[v[-2]] if v.endswith("F") and v[-2] in m else 1.0
    except ValueError:
        return 1.0


def families(netlist, order):
    nl = ET.parse(netlist)
    members, pinfn, pinnet = {}, {}, {}
    for n in nl.iter("net"):
        nodes = [(d.get("ref"), d.get("pin")) for d in n.iter("node")]
        members[n.get("name")] = nodes
        for d in n.iter("node"):
            pinfn[(d.get("ref"), d.get("pin"))] = (d.get("pinfunction") or "").upper()
            pinnet[(d.get("ref"), d.get("pin"))] = n.get("name")
    sheet = {c.get("ref"): c.find("sheetpath").get("names") for c in nl.iter("comp")}
    val = {c.get("ref"): c.findtext("value") or "" for c in nl.iter("comp")}
    ok = lambda r: r.startswith(TWO_PIN) and not r.startswith(("BT", "RF"))  # noqa: E731
    taken, out = set(), {}
    for ic in order:
        fam = []
        for name, nodes in members.items():
            apins = [p for r, p in nodes if r == ic]
            if not apins or len(nodes) > MAX_NET or name.endswith("GND"):
                continue
            for r, _ in nodes:
                if r != ic and ok(r) and r not in taken:
                    fam.append((r, apins[0]))
                    taken.add(r)
        for y, pin in [x for x in fam if x[0].startswith("Y")]:
            for name, nodes in members.items():
                if any(r == y for r, _ in nodes) and len(nodes) <= MAX_NET:
                    for r, _ in nodes:
                        if r.startswith("C") and r not in taken:
                            fam.append((r, pin))
                            taken.add(r)
        for (r, pin), fn in sorted(pinfn.items()):
            if r != ic or not any(k in fn for k in POWER_PIN):
                continue
            rail = pinnet[(r, pin)]
            caps = sorted((c for c, _ in members.get(rail, []) if c.startswith("C") and c not in taken
                           and sheet.get(c) == sheet.get(ic) and any(pinnet.get((c, q)) == "GND" for q in ("1", "2"))),
                          key=lambda c: _farads(val[c]))
            if caps:
                fam.append((caps[0], pin))
                taken.add(caps[0])
        fam.sort(key=lambda x: (not x[0].startswith(("Y", "L")), x[0]))
        if fam:
            out[ic] = fam
    return out
