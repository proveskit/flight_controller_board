"""Prove the inhibit chain from a KiCad netlist. For every switch state, protector state and power source it
walks the netlist and reports whether a discharge, charge or solar path exists, then compares with what the
design must do: any one open switch (or the RBF) blocks everything, and a lit panel recharges a pack whose
protector has tripped on undervoltage. Usage: inhibit_walk.py netlist.xml

Model
  Power edges: FET channel both ways when on, body diode otherwise (P-FET drain->source, N-FET source->drain);
    shunts, fuses and inductors both ways; diodes anode->cathode; closed switches; the BQ25798.
  Bias edges: every other resistor, with its ohms.
  A gate is biased when a source that is present reaches its INH_EN net through power and bias edges without
    crossing a return rail, and PACK- (the driver return) reaches that source's negative terminal through
    power edges. FET states are the least fixed point of that rule, starting from every inhibit FET off.
  U31 (R5460N208AA, datasheet p9-10) drives Q5 from DOUT and Q6 from COUT. Undervoltage: DOUT low, COUT stays
    high, so charge still flows through the Q5 body diode. Overcharge: COUT low, DOUT high. The two never go
    low together; "both off" is kept as a worst case.
  Back-feed columns look at the bias network alone (resistors, diodes, closed switches): the least series
    resistance from panel to cells+ and from cells+ to panel, counted only when the matching return path
    exists. Reachability ignores voltage levels, so a path here is a path that could carry current.
"""
import heapq
import re
import sys
import xml.etree.ElementTree as ET

PFET = ("AONR21357", "SI9407BDY")
NFET = ("AON7400A", "IRF8736")
DRIVER = "2N7002"
ZENER = ("BZT52", "SMAJ")                           # clamp parts: forward edge only, breakdown is a fault
SCHOTTKY = ("DFLS", "BAT54", "BAS70", "SS1", "B5819")
SWITCH = {"J8": "J8", "J29": "J29", "J15": "J15", "J30": "RBF"}
RETURN = {"GND", "PACK-", "PACK_LS", "PROT_MID", "B-"}
SOURCE = {"battery": ("PACK_RAW", "B-"), "sun": ("VSOLAR", "GND")}
PROTECTOR = {"normal": {"DOUT", "COUT"}, "UV trip": {"COUT"}, "OV trip": {"DOUT"}, "both off": set()}
POWER = ("power", "switch", "active")               # edge kinds: power = passive and lossless, active = FET or charger
BIASNET = ("power", "switch", "bias")
LIMITED = 10e3                                     # ohms: a back-feed at or above this is bias current, under 1 mA

nl = ET.parse(sys.argv[1])
val = {c.get("ref"): c.findtext("value") or "" for c in nl.iter("comp")}
pinnet, pinfn = {}, {}
for n in nl.iter("net"):
    for d in n.iter("node"):
        pinnet[(d.get("ref"), d.get("pin"))] = n.get("name").split("/")[-1]
        pinfn[(d.get("ref"), d.get("pin"))] = (d.get("pinfunction") or "").split("_")[0]


def pins(ref, fn):
    return [net for (r, p), net in pinnet.items() if r == ref and pinfn[(r, p)] == fn]


def ohms(v):
    m = re.fullmatch(r"([\d.]+)\s*(mOhm|k|K|M|R|)", v)
    return float(m.group(1)) * {"mOhm": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6, "R": 1, "": 1}[m.group(2)] if m else None


def passives():
    """(a, b, name, ohms, kind) for every two-terminal part; kind is power or bias. Diodes are one-way."""
    out = []
    for ref, v in val.items():
        two = (pinnet.get((ref, "1")), pinnet.get((ref, "2")))
        if re.fullmatch(r"R\d+", ref) and ohms(v) is not None and None not in two:
            kind = "power" if ohms(v) < 1 else "bias"
            out += [(two[0], two[1], ref, ohms(v), kind), (two[1], two[0], ref, ohms(v), kind)]
        elif re.fullmatch(r"(F|L|FB)\d+", ref) and None not in two:
            out += [(two[0], two[1], ref, 0.0, "power"), (two[1], two[0], ref, 0.0, "power")]
        elif re.fullmatch(r"D\d+", ref):
            sort = "zener" if v.startswith(ZENER) else "Schottky" if v.startswith(SCHOTTKY) else "standard"
            out += [(a, k, f"{ref} {sort} diode", 0.0, "power") for (r, p), a in pinnet.items()
                    if r == ref and pinfn[(r, p)] == "A" for k in pins(ref, "K")]
    return out


def charger():
    """BQ25798 (SLUSDV2C fig 8-1): the buck-boost moves power VBUS -> SYS whenever VBUS is valid; the BATFET
    joins SYS and BAT both ways when on, and its body diode always conducts BAT -> SYS."""
    e = []
    for ref, v in val.items():
        if v.startswith("BQ25798"):
            vbus, sys_, bat = pinnet[(ref, "2")], pinnet[(ref, "25")], pinnet[(ref, "22")]
            e += [(vbus, sys_, ref + " converter", 0.0, "active"), (sys_, bat, ref + " BATFET", 0.0, "active"),
                  (bat, sys_, ref + " BATFET diode", 0.0, "active")]
    return e


def fets():
    for ref, v in val.items():
        if v in PFET or v in NFET:
            yield ref, ("P" if v in PFET else "N"), pins(ref, "S")[0], pins(ref, "G")[0], pins(ref, "D")[0]


def protector_gates(state):
    """Gate nets U31 holds high in this protector state."""
    return {pinnet[(r, p)] for (r, p), fn in pinfn.items() if val[r].startswith("R5460") and fn in PROTECTOR[state]}


def gate_on(gate, kind, live):
    if kind == "N":
        return gate in live                       # an INH_EN net, or a U31 output
    # P-FET: on when a 2N7002 whose gate is a live INH_EN pulls this gate net low, directly or through one
    # series resistor (the solar FETs: gate - 47k - 2N7002 drain)
    pulled = {gate} | {pinnet.get((r, "2" if pinnet.get((r, "1")) == gate else "1")) for r in val
                       if r.startswith("R") and gate in (pinnet.get((r, "1")), pinnet.get((r, "2")))}
    return any(val[r] == DRIVER and pins(r, "D")[0] in pulled and pins(r, "G")[0] in live
               and pins(r, "S")[0] in ("PACK-", "GND") for r in val)


STATIC = passives() + charger()


def edges(live, closed, shorted=()):
    e = list(STATIC)
    e += [(k, a, name + " SHORTED", 0.0, "power") for a, k, name, _, _ in STATIC
          if any(name.startswith(ref + " ") and a == net for ref, net in shorted)]
    for ref in closed:
        a, b = pinnet[(ref, "1")], pinnet[(ref, "2")]
        e += [(a, b, ref, 0.0, "switch"), (b, a, ref, 0.0, "switch")]
    for ref, kind, s, g, d in fets():
        if gate_on(g, kind, live):
            e += [(s, d, ref, 0.0, "active"), (d, s, ref, 0.0, "active")]
        else:
            e.append((d, s, ref + " diode", 0.0, "active") if kind == "P" else (s, d, ref + " diode", 0.0, "active"))
    return e


def least_ohms(e, a, b, kinds, avoid=()):
    """Least series resistance from a to b over edges of the given kinds, or None when there is no path."""
    best, todo = {a: 0.0}, [(0.0, a)]
    while todo:
        r, x = heapq.heappop(todo)
        if x == b:
            return r
        for u, v, _, o, kind in e:
            if u == x and kind in kinds and v not in avoid and r + o < best.get(v, float("inf")):
                best[v] = r + o
                heapq.heappush(todo, (r + o, v))
    return None


def reach(e, a, b):
    return least_ohms(e, a, b, POWER) is not None


def settle(closed, sources, protector, shorted=()):
    """Least fixed point of the gate-bias rule. Returns the edges of the settled state."""
    en = {pinnet[(ref, "2")] for ref in SWITCH if ref != "J30"}
    live = protector_gates(protector)
    while True:
        e = edges(live, closed, shorted)
        new = {n for n in en - live for pos, neg in (SOURCE[s] for s in sources)
               if least_ohms(e, pos, n, POWER + ("bias",), RETURN) is not None and reach(e, "PACK-", neg)}
        if not new:
            return e
        live |= new


def walk(closed, sources, protector, shorted=()):
    e = settle(closed, sources, protector, shorted)
    pos, neg = SOURCE["battery"]
    out = {"discharge": "battery" in sources and reach(e, pos, "VBUSP") and reach(e, "GND", neg),
           "charge": reach(e, "VBUSP", pos) and reach(e, neg, "GND"),
           "solar": "sun" in sources and reach(e, "VSOLAR", "VSOLAR_INH"),
           "sun->cells": "sun" in sources and reach(e, "VSOLAR", pos) and reach(e, neg, "GND")}
    s2c = least_ohms(e, "VSOLAR", pos, BIASNET, RETURN) if "sun" in sources and reach(e, neg, "GND") else None
    c2s = least_ohms(e, pos, "VSOLAR", BIASNET, RETURN) if "battery" in sources and reach(e, "GND", neg) else None
    return out, s2c, c2s


ALL = set(SWITCH)
PATHS = ("discharge", "charge", "solar", "sun->cells")
NONE, FULL = (), PATHS
BOTH = ("battery", "sun")
# (switches, closed set, U31 state, sources, paths that must exist)
cases = [("all closed", ALL, "normal", BOTH, FULL)]
cases += [(f"{name} open", ALL - {ref}, "normal", BOTH, NONE) for ref, name in SWITCH.items()]
cases += [("all closed", ALL, "normal", ("battery",), ("discharge", "charge")),
          ("all closed", ALL, "UV trip", BOTH, ("charge", "solar", "sun->cells"))]
cases += [(f"{name} open", ALL - {ref}, "UV trip", BOTH, NONE) for ref, name in SWITCH.items()]
cases += [("all closed", ALL, "UV trip", ("battery",), NONE),
          ("all closed", ALL, "OV trip", BOTH, ("discharge", "solar")),
          ("all closed", ALL, "both off", BOTH, ("solar",))]
# one shorted leg of a diode that joins the cells and the panel bus: the back-feed must stay resistor-limited
join = sorted({(name.split()[0], a) for a, k, name, _, _ in STATIC if "diode" in name and k == "RBF_IN"})
faults = [(f"{sw}, {ref} {net} leg short", closed, "normal", BOTH, want, ((ref, net),))
          for ref, net in join
          for sw, closed, want in (("all closed", ALL, FULL), ("J8 open", ALL - {"J8"}, NONE), ("RBF open", ALL - {"J30"}, NONE))]


def show(r):
    return "blocked" if r is None else f"{r / 1e3:.0f}k" if r >= 1e3 else f"{r:.0f}R"


ok = True
print(f"{'switches':34s} {'U31':8s} {'sources':11s} {'discharge':>9s} {'charge':>7s} {'solar':>7s} {'sun->cells':>10s} "
      f"{'bias sun>cells':>14s} {'bias cells>sun':>14s}  result")
for name, closed, prot, sources, want, *fault in cases + faults:
    got, s2c, c2s = walk(closed, sources, prot, *fault)
    good = all(got[p] == (p in want) for p in PATHS) and all(r is None or (fault and r >= LIMITED) for r in (s2c, c2s))
    ok &= good
    print(f"{name:34s} {prot:8s} {'+'.join(sources):11s} " + " ".join(
        f"{'PATH' if got[p] else 'blocked':>{w}s}" for p, w in zip(PATHS, (9, 7, 7, 10)))
        + f" {show(s2c):>14s} {show(c2s):>14s}  {'ok' if good else 'FAIL'}")


# --- load switches (option A): the burn path needs ARM and FIREx, the heater stands alone, PAYLOAD_BATT blocks ---
# TPS259570 (SLVSE57C): one N-FET, IN -> OUT when EN is high; off, its body diode still conducts OUT -> IN.
# TPS259470A (SLVSFC9C p1): back-to-back FETs, IN -> OUT when EN is high, nothing back.
EFUSE = {"TPS259570": ("3", "5", "2", True), "TPS259470A": ("5", "6", "1", False)}   # IN, OUT, EN, body diode
EN = ("FIRE_DEPLOY1_A", "FIRE_DEPLOY1_B", "FIRE_DEPLOY2_B", "ENABLE_Heater", "PAYLOAD_BATT_ENABLE")


def efuse_edges(on):
    e = []
    for ref, v in val.items():
        k = next((k for k in EFUSE if v.startswith(k)), None)
        if k:
            i, o, en, diode = EFUSE[k]
            a, b = pinnet[(ref, i)], pinnet[(ref, o)]
            if pinnet[(ref, en)] in on:
                e.append((a, b, ref, 0.0, "active"))
            elif diode:
                e.append((b, a, ref + " body diode", 0.0, "active"))
    return e


print(f"\n{'inhibits':12s} {'enables high':52s} {'DEPLOY1':>8s} {'DEPLOY2':>8s} {'heater':>7s} {'pay->bus':>9s}  result")
for sw, closed in (("all closed", ALL), ("J8 open", ALL - {"J8"})):
    base = settle(closed, ("battery",), "normal")
    for mask in range(1 << len(EN)):
        on = {n for k, n in enumerate(EN) if mask >> k & 1}
        e = base + efuse_edges(on)
        bus = reach(e, SOURCE["battery"][0], "VBUSP") and reach(e, "GND", SOURCE["battery"][1])
        got = (bus and reach(e, "VBUSP", "DEPLOY1"), bus and reach(e, "VBUSP", "DEPLOY2"),
               bus and reach(e, "VBUSP", "Heater Output"), reach(base + efuse_edges(on), "PAYLOAD_BATT", "VBUSP")
               and "PAYLOAD_BATT_ENABLE" not in on)
        arm = "FIRE_DEPLOY1_A" in on
        want = (bus and arm and "FIRE_DEPLOY1_B" in on, bus and arm and "FIRE_DEPLOY2_B" in on,
                bus and "ENABLE_Heater" in on, False)
        good = got == want
        ok &= good
        if not good or mask in (0, 1, 2, 3, 5, 7, 8, 16, (1 << len(EN)) - 1):
            print(f"{sw:12s} {' '.join(n for n in EN if n in on) or '-':52s} " + " ".join(
                f"{'PATH' if g else 'blocked':>{w}s}" for g, w in zip(got, (8, 8, 7, 9))) + f"  {'ok' if good else 'FAIL'}")
print(f"burn walk: 2 inhibit states x {1 << len(EN)} enable states checked")
print("INHIBITS OK" if ok else "INHIBITS FAIL")
sys.exit(0 if ok else 1)
