"""Variant E: drop the never-used heater output (J21, Pico-Lock 4-pin) and auxiliary deploy (J23, DF11 4-pin SMT)
connectors, plus the TPS4H160 output caps that only served them (C58 on Heater Output, C56 on DEPLOY1_AUX).
U6 stays: it still drives DEPLOY1 (J16 pin 10) and DEPLOY2 (J24). Idempotent. Usage: drop_heater_aux.py <board_dir>
"""
import subprocess
import sys

B = sys.argv[1]
T = __file__.rsplit("/", 1)[0]
for sheet, refs in (("eps_side", ["J21", "J23"]), ("load_switches", ["C56", "C58"])):
    path = f"{B}/{sheet}.kicad_sch"
    present = [r for r in refs if f'"Reference" "{r}"' in open(path).read()]
    if present:
        subprocess.run([sys.executable, f"{T}/delete_parts.py", path, *present], check=True)
    print(sheet, "removed", present)
