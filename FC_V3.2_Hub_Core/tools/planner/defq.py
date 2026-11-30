"""defq.py: the switch-control groups of stage 6 step 5 (s6q) as legs per net. A leg (pad a, pad b, options) joins the piece
of the net that holds a to the piece that holds b (a tee onto b's drawn lines is allowed). Reserves: boxes kept free
for nets that are not planned in the group (layer index or None, box, via too)."""
LONG = dict(lc=(1.5, 1.0, 1.3))
ILM = dict(lc=(1.3, 1.0, 1.6))
RES_FIRE = [(1, (140.0, 141.0, 156.0, 144.8), True), (1, (153.3, 141.0, 155.6, 152.0), True), (None, (145.5, 141.8, 153.0, 147.5), True)]
RES_INHLANE = [(1, (112.0, 184.5, 188.0, 185.5), True)]
RES_FCRESET = [(0, (154.3, 100.4, 171.0, 101.3), True), (0, (154.3, 100.4, 155.3, 105.3), True)]
KEEP = {      # via spots and lanes kept for pads of nets still open: name -> [(layers, box)]
    "INH_EN3": [((0, 1, 2), (170.5, 129.0, 172.3, 130.7))],
    "FACE2_ENABLE": [((0, 1, 2), (126.9, 180.0, 128.5, 181.7)), ((0,), (128.0, 181.1, 134.05, 182.0)), ((0, 1, 2), (132.75, 181.75, 134.05, 183.05))],
    "ILM_F3": [((0, 1, 2), (135.9, 174.2, 137.3, 175.8))],
    "ILM_F0": [((0, 1, 2), (133.9, 177.0, 135.6, 178.1))],
}
def keeps(names):
    return [(k, bx, True) for n in names for ks, bx in KEEP[n] for k in ks]
import importlib.util as _u, os as _o
_s = _u.spec_from_file_location("i2cdefs", _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), "i2cdefs.py")); _m = _u.module_from_spec(_s); _s.loader.exec_module(_m)
RES_KEEP = _m.RES_INH      # the inhibit lane, FC_RESET's way, the kept via spots and lanes of pads still open, the via bars (U13, two-pad parts, fingers): as the I2C plan held them
G = {
 "g1": dict(nets={
    "FIRE_DEPLOY1_A": [("U18.3", "R181.1", LONG)],
    "FIRE_DEPLOY1_B": [("U18.4", "R182.1", LONG)],
    "FIRE_DEPLOY2_B": [("U18.5", "R183.1", LONG)],
    "ILM_ARM": [("U18.25", "U45.7", LONG)]},
    reserve=RES_INHLANE + RES_FCRESET + keeps(KEEP) + RES_KEEP),
 "g2": dict(nets={
    "INH_EN1": [("Q7.1", "R134.1"), ("Q8.1", "Q7.1"), ("R134.1", "J8.2", LONG), ("Q9.1", "Q8.1", LONG)],
    "INH_EN2": [("Q42.1", "R135.1"), ("Q43.1", "Q42.1"), ("Q10.1", "Q43.1"), ("R135.1", "J29.2", LONG)],
    "INH_EN3": [("Q41.4", "R136.1"), ("Q3.4", "Q41.4"), ("J15.2", "Q3.4", LONG), ("Q11.1", "R136.1", LONG)],
    "ENABLE_Heater": [("U18.62", "U48.2")],
    "FACE0_ENABLE": [("U18.38", "U38.2", LONG)],
    "FACE1_ENABLE": [("U18.39", "R175.1", LONG)],
    "FACE2_ENABLE": [("U18.40", "R176.1", LONG)],
    "FACE3_ENABLE": [("U18.59", "R177.1", LONG)],
    "FACE4_ENABLE": [("U18.60", "R178.1", LONG)],
    "FACE5_ENABLE": [("U18.61", "U43.2", LONG)],
    "PAYLOAD_BATT_ENABLE": [("U18.64", "U49.1", LONG)],
    "PAYLOAD_PWR_ENABLE": [("U18.63", "R180.1", LONG)]},
    reserve=RES_FCRESET + keeps(("ILM_F3", "ILM_F0"))),
 "g3": dict(nets={
    "~{EFUSE_FLT}": [("U49.4", "U18.84"), ("U44.6", "U49.4", LONG), ("R186.2", "U44.6"), ("U40.6", "R186.2"), ("U41.6", "R186.2", LONG), ("U48.6", "U18.84", LONG), ("U38.6", "U48.6"),
                     ("U43.6", "U18.84", LONG), ("U39.6", "U43.6", LONG), ("U42.6", "U39.6", LONG), ("U47.6", "U42.6", LONG), ("U46.6", "U47.6"), ("U45.6", "U46.6")],
    "ILM_F0": [("U50.15", "U38.7", ILM)], "ILM_F1": [("U50.16", "U39.7", ILM)], "ILM_F2": [("U50.1", "U40.7", ILM)], "ILM_F3": [("U50.2", "U41.7", ILM)],
    "ILM_F4": [("U50.3", "U42.7", ILM)], "ILM_F5": [("U50.4", "R167.1", ILM)], "ILM_PAY3V3": [("U50.5", "R168.1", ILM)],
    "ILM_HEATER": [("U18.17", "U48.7", ILM)], "ILM_PAYBATT": [("U18.18", "R173.1", ILM)]},
    reserve=RES_FCRESET),
}
G["all"] = dict(nets={n: l for g in ("g1", "g2", "g3") for n, l in G[g]["nets"].items()}, reserve=RES_FCRESET)
GROUP_OF = {n: g for g in ("g1", "g2", "g3") for n in G[g]["nets"]}
# review C: sample groups on the final board (base_c)
G["u49"] = dict(nets={"PAYLOAD_BATT_ENABLE": G["g2"]["nets"]["PAYLOAD_BATT_ENABLE"], "ILM_PAYBATT": G["g3"]["nets"]["ILM_PAYBATT"], "~{EFUSE_FLT}": [("U49.4", "U18.84")]}, reserve=RES_FCRESET)
G["rest"] = dict(nets={n: l for g in ("g2", "g3") for n, l in G[g]["nets"].items()}, reserve=RES_FCRESET)
G["rest"]["nets"]["ILM_ARM"] = G["g1"]["nets"]["ILM_ARM"]
G["door"] = dict(nets={**{n: G["g1"]["nets"][n] for n in ("FIRE_DEPLOY1_A", "FIRE_DEPLOY1_B", "FIRE_DEPLOY2_B")}, "PAYLOAD_BATT_ENABLE": G["g2"]["nets"]["PAYLOAD_BATT_ENABLE"],
                       "ILM_PAYBATT": G["g3"]["nets"]["ILM_PAYBATT"], "PAYLOAD_PWR_ENABLE": G["g2"]["nets"]["PAYLOAD_PWR_ENABLE"]}, reserve=G["g1"]["reserve"])
# s6w (review C fixes): the FIRE lines planned together with the nets of U49 that share the MCU's west door, ILM_ARM and U45's fault link held on the maps
KEEP["Q11.1"] = [((0, 1, 2), (170.3, 128.3, 171.5, 129.5))]      # the named via spot of maze_route.N_SPOT (170.9, 128.9)
_D = {**{n: G["g1"]["nets"][n] for n in ("FIRE_DEPLOY1_A", "FIRE_DEPLOY1_B", "FIRE_DEPLOY2_B")}, "PAYLOAD_BATT_ENABLE": G["g2"]["nets"]["PAYLOAD_BATT_ENABLE"],
      "ILM_PAYBATT": G["g3"]["nets"]["ILM_PAYBATT"], "PAYLOAD_PWR_ENABLE": G["g2"]["nets"]["PAYLOAD_PWR_ENABLE"], "ILM_ARM": G["g1"]["nets"]["ILM_ARM"], "~{EFUSE_FLT}": [("U45.6", "U46.6")]}
G["d"] = dict(nets=_D, reserve=G["g1"]["reserve"] + keeps(("Q11.1",)))
# s6w step 4 what-if: FIRE_DEPLOY1_A kept out of the void in the VBUSP pour (it has a way round within 6 vias), so that ILM_ARM can take the void's third via site
_E = dict(_D); _E["FIRE_DEPLOY1_A"] = [("U18.3", "R181.1", dict(LONG, extra_block=[(129.0, 126.5, 134.5, 129.5, 1), (129.0, 126.5, 134.5, 129.5, 2)]))]
G["e"] = dict(nets=_E, reserve=G["d"]["reserve"])
# s6z (stage 6 step 5b, enables and fault lines): every open enable but FACE5_ENABLE and INH_EN3, and the whole fault chain, one plan.
# The inhibit lane on L3 is taken out of the reserves and held as a lane for INH_EN1 / INH_EN2 only (jobq: G[grp]["lanes"]).
_LANE = lambda e: abs(e[1][0] - 112.0) < 0.3 and abs(e[1][1] - 184.5) < 0.3
_Z = {n: G["g2"]["nets"][n] for n in ("FACE0_ENABLE", "FACE1_ENABLE", "FACE2_ENABLE", "FACE3_ENABLE", "FACE4_ENABLE", "PAYLOAD_PWR_ENABLE", "ENABLE_Heater", "INH_EN1", "INH_EN2")}
_Z["~{EFUSE_FLT}"] = [l for l in G["g3"]["nets"]["~{EFUSE_FLT}"] if l[:2] != ("U45.6", "U46.6")]
# spots and lanes that earlier plans kept FOR pads of nets planned here (U40.6 / U41.6 of the fault line, FACE2_ENABLE at R176.1): open to this plan
_OWN = [(116.3, 181.85, 117.3, 182.2), (146.0, 183.3, 146.8, 183.9), (117.9, 181.8, 123.2, 182.45), (126.9, 180.0, 128.5, 181.7), (128.0, 181.1, 134.05, 182.0), (132.75, 181.75, 134.05, 183.05)]
_ISOWN = lambda e: any(e[1][0] >= o[0] - 0.85 and e[1][1] >= o[1] - 0.85 and e[1][2] <= o[2] + 0.85 and e[1][3] <= o[3] + 0.85 for o in _OWN)
_ZRES = [e for e in RES_KEEP + keeps(("INH_EN3", "ILM_F3", "ILM_F0", "Q11.1")) if not _LANE(e) and not _ISOWN(e)]
_ZLANES = [(1, (111.95, 184.45, 188.05, 185.55), ("INH_EN1", "INH_EN2")), (None, (111.75, 184.25, 188.25, 185.75), ("INH_EN1", "INH_EN2"))]
G["z"] = dict(nets=_Z, reserve=_ZRES, lanes=_ZLANES)
# s6z run z4 on: U49.4 has no via site on the maps (pocket 0.8 mm2 between U49's pads), so the west cluster (U44, R186, U40, U41) hangs on U47's piece instead of on U49
_Z2 = dict(_Z); _Z2["~{EFUSE_FLT}"] = [("U44.6", "U47.6", LONG) if l[:2] == ("U44.6", "U49.4") else l for l in _Z["~{EFUSE_FLT}"]]
G["z2"] = dict(nets=_Z2, reserve=_ZRES, lanes=_ZLANES)
# s6z run z5: the fault chain's one crossing from its west half to its east half kept out of the single-file north way (x 138..172, y 99..111), which is FACE4_ENABLE's only way within 8 vias
_NB = [(138.0, 99.0, 172.0, 111.0, k) for k in (0, 1, 2)]
_Z3 = dict(_Z2); _f = [l for l in _Z2["~{EFUSE_FLT}"] if l[:2] != ("U42.6", "U39.6")]
_Z3["~{EFUSE_FLT}"] = _f + [("U42.6", "U39.6", dict(LONG, extra_block=_NB))]
G["z3"] = dict(nets=_Z3, reserve=_ZRES, lanes=_ZLANES)
# s6z final group: FACE0_ENABLE, ENABLE_Heater, FACE4_ENABLE and the fault chain are laid (jobq SWQ_SKIP names the rest, which stay on the maps);
# FACE2_ENABLE's kept lane and via spots stay reserved, only the fault line's own kept spots (U40.6, U41.6) are open
_OWNF = _OWN[:3]
_ISOWNF = lambda e: any(e[1][0] >= o[0] - 0.85 and e[1][1] >= o[1] - 0.85 and e[1][2] <= o[2] + 0.85 and e[1][3] <= o[3] + 0.85 for o in _OWNF)
_ZFRES = [e for e in RES_KEEP + keeps(("INH_EN3", "ILM_F3", "ILM_F0", "Q11.1", "FACE2_ENABLE")) if not _LANE(e) and not _ISOWNF(e)]
G["zf"] = dict(nets=_Z2, reserve=_ZFRES, lanes=_ZLANES)
# s6z group zg (the plan of record): the fault chain without U44.6, U48.6 and U49.4. At U44 and U48 the line out of pin 6 runs 0.28 mm beside the ILM resistor's pad
# (R168.1, R172.1), which holds the ILM line's only via spot by the escape gate's measure: laid, it walls ILM_PAY3V3 / ILM_HEATER (trial t4), so those two pins wait
# for the ILM step; U49.4 has no via site clear of its own pad. The west cluster hangs on R186.2 -> U47's piece, U38.6 goes to the MCU's piece itself.
_ZG = dict(_Z)
_ZG["~{EFUSE_FLT}"] = [("U46.6", "U47.6"), ("U47.6", "U42.6", LONG), ("U43.6", "U18.84", LONG), ("U39.6", "U43.6", LONG), ("U38.6", "U18.84", LONG),
                       ("U42.6", "U39.6", LONG), ("R186.2", "U47.6", LONG), ("U40.6", "R186.2"), ("U41.6", "R186.2", LONG)]
G["zg"] = dict(nets=_ZG, reserve=_ZFRES, lanes=_ZLANES)
# s6z what-if zh: FACE2_ENABLE laid too, D20.3's kept via spot (review B's box 150.45..151.3, 183.2..183.8) not held as a box: the escape gate on the trial board
# judges whether RBF_IN keeps a spot beside FACE2_ENABLE's via there (keepspots.py then holds a 0.056 mm2 core of it)
_D20 = (150.45, 183.2, 151.3, 183.8)
_ISD20 = lambda e: e[1][0] >= _D20[0] - 0.85 and e[1][1] >= _D20[1] - 0.85 and e[1][2] <= _D20[2] + 0.85 and e[1][3] <= _D20[3] + 0.85
G["zh"] = dict(nets=_ZG, reserve=[e for e in _ZRES if not _ISD20(e)], lanes=_ZLANES)
# s6z option study: FACE5_ENABLE and ILM_PAY3V3 alone on the board with group ENABLES laid (base_o)
G["o"] = dict(nets={"FACE5_ENABLE": G["g2"]["nets"]["FACE5_ENABLE"], "ILM_PAY3V3": G["g3"]["nets"]["ILM_PAY3V3"]}, reserve=RES_FCRESET)
