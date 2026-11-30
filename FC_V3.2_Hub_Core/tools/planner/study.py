"""study.py: pin study helpers. A scenario = (pin map {net: U18 pin}, via radius, nets ripped). Board variants are JSON only; the board is never written."""
import os, json, math, copy
SCOPE = ["FACE0_ENABLE", "FACE1_ENABLE", "FACE2_ENABLE", "FACE3_ENABLE", "FACE4_ENABLE", "FACE5_ENABLE", "PAYLOAD_PWR_ENABLE", "PAYLOAD_BATT_ENABLE", "ENABLE_Heater",
         "~{EFUSE_FLT}", "INH_EN1", "INH_EN2", "INH_EN3", "ILM_F0", "ILM_F1", "ILM_F2", "ILM_F3", "ILM_F4", "ILM_F5", "ILM_PAY3V3", "ILM_HEATER", "ILM_PAYBATT", "ILM_ARM"]
os.environ["SWQ_NETS"] = ",".join(SCOPE)
TODAY = {"FACE0_ENABLE": 38, "FACE1_ENABLE": 39, "FACE2_ENABLE": 40, "FACE3_ENABLE": 59, "FACE4_ENABLE": 60, "FACE5_ENABLE": 61, "ENABLE_Heater": 62, "PAYLOAD_PWR_ENABLE": 63,
         "PAYLOAD_BATT_ENABLE": 64, "~{EFUSE_FLT}": 84, "ILM_HEATER": 17, "ILM_PAYBATT": 18, "ILM_ARM": 25}
FREE = [29, 37, 52, 55, 56, 57, 58, 67, 81, 82, 85, 86, 87, 88, 90, 97, 98]      # no net today (29 = SPARE_PA4 test point); 53 54 77 91 (UCPD), 89 (SWO), 95 96 (FDCAN spare) left alone
CAND = sorted(set(FREE) | set(TODAY.values()))
os.environ["SWQ_OWNPADS"] = ",".join(map(str, CAND))
sh = lambda n: n.split("/")[-1]
def legs(pm):
    """Every link of the scope: {net: [(pad a, pad b, options)]}, the same list in every scenario (U18 pins by the pin map)."""
    import defq
    L = {}
    u = lambda n: "U18.%d" % pm[n]
    for n, r in (("FACE0_ENABLE", "U38.2"), ("FACE1_ENABLE", "R175.1"), ("FACE2_ENABLE", "R176.1"), ("FACE3_ENABLE", "R177.1"), ("FACE4_ENABLE", "R178.1"), ("FACE5_ENABLE", "U43.2"),
                 ("PAYLOAD_PWR_ENABLE", "R180.1"), ("PAYLOAD_BATT_ENABLE", "U49.1"), ("ENABLE_Heater", "U48.2")):
        L[n] = [(u(n), r, defq.LONG)]
    f = u("~{EFUSE_FLT}")
    L["~{EFUSE_FLT}"] = [("U49.4", f, {}), ("U44.6", "U49.4", defq.LONG), ("R186.2", "U44.6", {}), ("U40.6", "R186.2", {}), ("U41.6", "R186.2", defq.LONG), ("U48.6", f, defq.LONG), ("U38.6", "U48.6", {}),
                         ("U43.6", f, defq.LONG), ("U39.6", "U43.6", defq.LONG), ("U42.6", "U39.6", defq.LONG), ("U47.6", "U42.6", defq.LONG), ("U46.6", "U47.6", {})]
    for n in ("INH_EN1", "INH_EN2", "INH_EN3"): L[n] = [tuple(l) + (({},) if len(l) == 2 else ()) for l in defq.G["g2"]["nets"][n]]
    for n in ("ILM_F0", "ILM_F1", "ILM_F2", "ILM_F3", "ILM_F4", "ILM_F5", "ILM_PAY3V3"): L[n] = [tuple(l) for l in defq.G["g3"]["nets"][n]]
    L["ILM_HEATER"] = [(u("ILM_HEATER"), "U48.7", defq.ILM)]; L["ILM_PAYBATT"] = [(u("ILM_PAYBATT"), "R173.1", defq.ILM)]; L["ILM_ARM"] = [(u("ILM_ARM"), "U45.7", defq.LONG)]
    return L


OWN2 = [(170.5, 129.0, 172.3, 130.7), (135.9, 174.2, 137.3, 175.8), (133.9, 177.0, 135.6, 178.1), (176.1, 116.7, 176.6, 117.3), (175.1, 117.6, 175.7, 118.3), (170.3, 128.3, 171.5, 129.5)]
