"""BOM gate: every capacitor's rated voltage is at least MARGIN times the highest voltage its node can see.
KiCad python: bom_cap_check.py <board.kicad_pcb> <jlcpcb/project.db>. Exits 1 on any failure.

Rated voltage comes from cap_ratings.json (LCSC number -> volts, read from the JLCPCB part pages); a capacitor whose
LCSC number is not in that file fails, so a new part cannot enter the BOM unrated. Node voltage comes from RAIL: the
worst-case voltage of each net a capacitor can sit on (the other pad on GND), by the net's short name; a capacitor
between two non-ground nets takes ACROSS. A capacitor on a net that is in neither table is listed as unassessed."""
import json
import os
import sqlite3
import sys

import pcbnew

MARGIN = 1.5
RAIL = {  # volts, worst case
    "VBUSP": 8.4, "PACK_RAW": 8.4, "Dir_Chrg_In": 8.4, "PAYLOAD_BATT": 8.4, "CHG_SYS": 8.4, "ARM_RAIL": 8.4,
    "+3V3": 3.3, "RF_VCC": 5.0, "VBUS": 5.5, "REGN": 5.5, "Net-(U10-VREG5)": 5.5, "Net-(U12-INTVCC)": 3.4,
    "VSOLAR": 16.0, "V_SOLAR_SENSE": 16.0, "VSOLAR_INH": 16.0, "PMID": 16.0,      # solar open-circuit voltage, cold (eps sheet note)
    "VCAP": 1.2, "RTC_VBACKUP": 3.3, "HSE_IN": 3.3, "HSE_OUT": 3.3, "LSE_IN": 3.3, "LSE_OUT": 3.3, "FC_RESET": 3.3,
    "ADC_DECAP": 1.8, "Net-(U15-CAP)": 3.3, "Net-(U10-SS)": 2.0, "Net-(U12-TR/SS)": 2.0, "Net-(U12-FB)": 1.0, "Net-(U37-SDRV)": 5.5,
    "F0_PWR": 3.3, "F1_PWR": 3.3, "F2_PWR": 3.3, "F3_PWR": 3.3, "F4_PWR": 3.3, "F5_PWR": 3.3, "PAYLOAD_PWR": 3.3,   # e-fuse outputs from +3V3
    "DEPLOY1": 8.4, "DEPLOY2": 8.4, "Heater Output": 8.4, "Net-(BT1-+-Pad1)": 3.3, "SS)": 2.0,                      # "SS)": Net-(U12-TR/SS)
    "WDT_WDI": 3.3, "Net-(U1B-+)": 8.4, "WDT_DISABLE": 8.4, "Net-(U1D--)": 3.7, "Net-(C21-Pad2)": 8.4, "Net-(C24-Pad2)": 3.7,      # the last two: C21, C24 behind series resistors (tiles.WATCHDOG_SERIES_R)
    "Net-(C20-Pad2)": 3.3,
}
ACROSS = {  # capacitors between two non-ground nets: (net fragment, volts across)
    "VBST": 5.5, "BST": 5.5, "BTST": 5.5, "SNUB": 8.4, "U12-FB": 5.0, "C20-Pad2": 3.3,
    "PROT_": 8.4, "PACK_LS": 8.4,          # battery protector filter capacitors, referred to B-
}
b = pcbnew.LoadBoard(sys.argv[1])
db = sqlite3.connect(sys.argv[2])
rated = {k: v for k, v in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "cap_ratings.json"))).items() if not k.startswith("_")}
lcsc = dict(db.execute("select reference, lcsc from part_info"))
skip = {r for r, x in db.execute("select reference, exclude_from_bom from part_info") if x}
fails, unassessed, n = [], [], 0
for f in sorted(b.GetFootprints(), key=lambda f_: f_.GetReference()):
    ref = f.GetReference()
    if not (ref[0] == "C" and ref[1:].isdigit()) or ref in skip:
        continue
    nets = sorted({p.GetNetname().split("/")[-1] for p in f.Pads() if p.GetNetname()})
    live = [x for x in nets if x != "GND"]
    part = lcsc.get(ref) or ""
    if part not in rated:
        fails.append(f"{ref} ({f.GetValue()}, LCSC '{part}'): no rated voltage in cap_ratings.json")
        continue
    if len(live) == 2:
        v = next((volts for frag, volts in ACROSS.items() if any(frag in x for x in live)), None)
    else:
        v = RAIL.get(live[0]) if live else 0.0
    if v is None:
        unassessed.append(f"{ref} on {live}")
        continue
    n += 1
    if rated[part] < MARGIN * v - 1e-9:
        fails.append(f"{ref} ({f.GetValue()}, {part}, {rated[part]} V) on {live}: node {v} V needs {MARGIN * v:.1f} V")
for x in fails:
    print("FAIL", x)
if unassessed:
    print(f"unassessed ({len(unassessed)}): " + "; ".join(unassessed))
print(f"bom capacitor check: {n} capacitors assessed at {MARGIN} x node voltage, {len(fails)} failures, {len(unassessed)} unassessed")
sys.exit(1 if fails else 0)
