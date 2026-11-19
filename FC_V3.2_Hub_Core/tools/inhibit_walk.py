"""Prove the inhibit chain from a KiCad netlist: for every switch state with one switch (or the RBF) open,
show that no discharge, charge or solar path exists. FETs are modelled from their pin functions in the
netlist: channel conducts both ways when the FET is on; body diode conducts drain->source for a P-FET and
source->drain for an N-FET. A FET is on when its gate net is driven by a closed switch (directly for the
low-side N-FETs, through a 2N7002 for the P-FET gates). Usage: inhibit_walk.py netlist.xml
"""
import itertools
import sys
import xml.etree.ElementTree as ET

nl = ET.parse(sys.argv[1])
pinnet, val = {}, {}
for c in nl.iter("comp"):
    val[c.get("ref")] = c.findtext("value") or ""
for n in nl.iter("net"):
    name = n.get("name").split("/")[-1]
    for d in n.iter("node"):
        pinnet[(d.get("ref"), d.get("pin"))] = name
PFET = ("AONR21357", "SI9407BDY")
NFET = ("AON7400A",)
DRIVER = "2N7002"
EN = {"J8": "INH_EN1", "J29": "INH_EN2", "J15": "INH_EN3"}


def fets():
    for ref, v in val.items():
        if v in PFET or v in NFET:
            yield ref, ("P" if v in PFET else "N"), pinnet[(ref, "1")], pinnet[(ref, "4")], pinnet[(ref, "5")]


def gate_on(gate, kind, live):
    if kind == "N":
        return gate in live                       # gate is an INH_EN net
    # P-FET: on when a 2N7002 whose gate is a live INH_EN pulls this gate net low, directly or through one
    # series resistor (the solar FETs: gate - 47k - 2N7002 drain)
    pulled = {gate} | {pinnet.get((r, "2" if pinnet.get((r, "1")) == gate else "1")) for r in val
                       if r.startswith("R") and gate in (pinnet.get((r, "1")), pinnet.get((r, "2")))}
    return any(val[r] == DRIVER and pinnet.get((r, "3")) in pulled and pinnet.get((r, "1")) in live
               and pinnet.get((r, "2")) in ("PACK-", "GND") for r in val)


def charger():
    """BQ25798 (SLUSDV2C fig 8-1): the buck-boost moves power VBUS -> SYS whenever VBUS is valid; the BATFET
    joins SYS and BAT both ways when on, and its body diode always conducts BAT -> SYS. Shunts (mOhm) conduct."""
    e = []
    for ref, v in val.items():
        if v.startswith("BQ25798"):
            vbus, sys_, bat = pinnet[(ref, "2")], pinnet[(ref, "25")], pinnet[(ref, "22")]
            e += [(vbus, sys_, ref + " converter"), (sys_, bat, ref + " BATFET"), (bat, sys_, ref + " BATFET diode")]
        if ref.startswith("R") and "mOhm" in v:
            a, b = pinnet[(ref, "1")], pinnet[(ref, "2")]
            e += [(a, b, ref), (b, a, ref)]
    return e


def edges(live):
    e = charger()
    for ref, kind, s, g, d in fets():
        if gate_on(g, kind, live):
            e += [(s, d, ref), (d, s, ref)]
        else:
            e.append((d, s, ref + " diode") if kind == "P" else (s, d, ref + " diode"))
    return e


def reach(e, a, b):
    seen, todo = {a}, [a]
    while todo:
        x = todo.pop()
        for u, v, _ in e:
            if u == x and v not in seen:
                seen.add(v)
                todo.append(v)
    return b in seen


cases = [("all closed", set(EN.values()))] + [(f"{sw} open", set(EN.values()) - {en}) for sw, en in EN.items()] + [("RBF open", set())]
ok = True
print(f"{'state':12s} {'discharge':>10s} {'charge':>8s} {'solar':>6s} {'sun->cells':>10s}")
for name, live in cases:
    e = edges(live)
    dis = reach(e, "VBATT_SENSE", "VBUSP") and reach(e, "GND", "PACK_LS")
    chg = reach(e, "VBUSP", "VBATT_SENSE") and reach(e, "PACK_LS", "GND")
    sol = reach(e, "VSOLAR", "VSOLAR_INH")
    sun = reach(e, "VSOLAR", "VBATT_SENSE") and reach(e, "PACK_LS", "GND")   # through the charger into the cells
    print(f"{name:12s} {'PATH' if dis else 'blocked':>10s} {'PATH' if chg else 'blocked':>8s} {'PATH' if sol else 'blocked':>6s} {'PATH' if sun else 'blocked':>10s}")
    if name != "all closed" and (dis or chg or sol or sun):
        ok = False
    if name == "all closed" and not (dis and chg and sol and sun):
        ok = False
print("INHIBITS OK" if ok else "INHIBITS FAIL")
sys.exit(0 if ok else 1)
