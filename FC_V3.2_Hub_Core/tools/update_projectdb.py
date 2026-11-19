"""Sync jlcpcb/project.db to the V3.2 board: drop rows for removed refs, add rows for new parts, set U18.
Value/footprint are copied from the board so the plugin's update_from_board keeps the LCSC (hard rule 2).
KiCad python: update_projectdb.py <board_dir>"""
import sqlite3, sys, pcbnew
B = sys.argv[1]
import os
U5_BRANCH = os.environ.get("HUBCORE_MCU") == "U575"
LCSC = {"U18": "C42415655", "U31": "C259714", "Q5": "C51630", "Q6": "C51630", "Q1": "C431196", "Q2": "C431196",
        "Q3": "C85734", "Q4": "C141567", "D16": "C173429", "U32": "C28927", "U33": "C28927", "U34": "C28927", "U35": "C28927",
        "F1": "C14165", "F2": "C14165", "F3": "C14165", "F4": "C14165", "F5": "C57525",
        "BT11": "C19184084", "BT12": "C19184084", "BT13": "C19184084", "BT14": "C19184084",
        "J8": "C5119943", "J29": "C5119943", "J30": "C5119943", "J15": "C5119943"}
if U5_BRANCH:
    LCSC.update({"U18": "C5270999", "U5": "C5333729", "Y2": "C13738", "Y3": "C97604", "Q12": "C15127"})
if os.environ.get("HUBCORE_RADIO") == "LR1121":  # variant E: one LoRa1121F33 (433 MHz), MMCX for both bands
    LCSC.update({"U13": "C53243927", "RF2": "C530664"})  # RF2 = same KH-MMCX-Z as RF1
    # fix pass: U6 TPS4H160A; added inhibit FETs and zeners (Q42/Q43, R147-R152 resolve by value)
    LCSC.update({"U6": "C485918", "Q37": "C431196", "Q38": "C431196", "Q41": "C85734",
                 "Q39": "C141567", "Q40": "C141567", "D17": "C173429", "D18": "C173429",
                 "U36": "C7519",  # U36 ST USBLC6-2SC6 USB ESD array
                 "IC3": "C5366550",  # RV-3032-C7 2.5 ppm TA QA (RV-3028-C7 stock gone, 2026-11)
                 "C114": "C1525", "R83": "C25962", "R84": "C25962",
                 "U15": "C404329", "C31": "C15850", "C32": "C52923", "C91": "C1576", "C92": "C1576",   # MMC5983MA, LSE 6.8 pF
                 "U25": "C1857514"})  # Review 2: VBACKUP cap, U25 RILIM 24.9k 0603
for _f in ("charger_lcsc.json", "inhibit_bias_lcsc.json"):  # charger_bq25798.py, inhibit_bias_or.py: LCSC by ref
    _chg = os.path.join(os.path.dirname(os.path.abspath(__file__)), _f)
    if os.path.exists(_chg):
        import json
        LCSC.update(json.load(open(_chg)))
BYVAL = {("12pF", "C_0402_1005Metric"): "C1547", ("10pF", "C_0402_1005Metric"): "C32949",
         ("4.7uF", "C_0402_1005Metric"): "C23733", ("1uF", "C_0402_1005Metric"): "C52923",("2N7002", "SOT-23"): "C8545", ("100nF", "C_0402_1005Metric"): "C1525", ("10k", "R_0402_1005Metric"): "C25744",
         ("100k", "R_0402_1005Metric"): "C25741", ("1k", "R_0402_1005Metric"): "C11702", ("330", "R_0402_1005Metric"): "C25104",
         ("47k", "R_0402_1005Metric"): "C25792"}
b = pcbnew.LoadBoard(f"{B}/FC_V3.2_Hub_Core.kicad_pcb")
fps = {f.GetReference(): (f.GetValue(), str(f.GetFPID().GetLibItemName())) for f in b.GetFootprints()}
db = sqlite3.connect(f"{B}/jlcpcb/project.db")
rows = {r[0]: r for r in db.execute("select reference, value, footprint, lcsc from part_info")}
gone = sorted(set(rows) - set(fps))
db.executemany("delete from part_info where reference=?", [(r,) for r in gone])
added, changed = [], []
for ref, (val, fp) in sorted(fps.items()):
    l = LCSC.get(ref) or BYVAL.get((val, fp))
    if ref in rows and ref not in LCSC:
        continue
    if l is None:
        continue
    if ref in rows:
        db.execute("update part_info set value=?, footprint=?, lcsc=? where reference=?", (val, fp, l, ref)); changed.append(ref)
    else:
        db.execute("insert into part_info (reference, value, footprint, lcsc, stock, exclude_from_bom, exclude_from_pos) values (?,?,?,?,?,0,0)", (ref, val, fp, l, None)); added.append(ref)
db.commit()
missing = sorted(r for r in fps if r not in {x[0] for x in db.execute("select reference from part_info")})
print("removed", gone); print("added", len(added), added); print("updated", changed); print("no row (needs LCSC)", missing)
