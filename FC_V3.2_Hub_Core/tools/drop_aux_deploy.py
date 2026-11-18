"""Variant E: drop the never-used auxiliary deploy connector J23 (DF11 4-pin SMT) and its TPS4H160 output cap C56
(on DEPLOY1_AUX). The heater output J21 and its cap C58 stay. Idempotent. Usage: drop_aux_deploy.py <board_dir>
"""
import subprocess
import sys

B = sys.argv[1]
T = __file__.rsplit("/", 1)[0]
for sheet, refs in (("eps_side", ["J23"]), ("load_switches", ["C56"])):
    path = f"{B}/{sheet}.kicad_sch"
    present = [r for r in refs if f'"Reference" "{r}"' in open(path).read()]
    if present:
        subprocess.run([sys.executable, f"{T}/delete_parts.py", path, *present], check=True)
    print(sheet, "removed", present)
