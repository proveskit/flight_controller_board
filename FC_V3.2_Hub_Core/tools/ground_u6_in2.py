"""Review finding E8: with the aux-deploy connector J23 gone, U6 OUT2 drives nothing, but IN2 was still tied to
IN1 (Deploy1_EN), so channel 2 switched on with every deploy-1 fire. Tie IN2 (pin 4) to GND instead.
Idempotent (repin.py skips a pin already on the net). Usage: ground_u6_in2.py <board_dir>"""
import subprocess
import sys

T = __file__.rsplit("/", 1)[0]
subprocess.run([sys.executable, f"{T}/repin.py", f"{sys.argv[1]}/load_switches.kicad_sch", "U6.4=GND:global"], check=True)
