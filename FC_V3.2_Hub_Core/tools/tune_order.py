"""Search the tile placement order (tiles.ORDER) by hill climbing; the pipeline itself stays deterministic.

python3 tune_order.py <placed_or_unplaced_board.kicad_pcb> <netlist.xml> <tiles_dir> <work_dir> [evaluations]
Each evaluation runs place_cardedge.py on a scratch copy with TILE_ORDER set and scores the result:
  ratsnest mm + crossings + sprawl of tiles that lost their floor-planned shape + 3000 per unplaced tile.
Prints every improvement; paste the best order into tiles.py.
"""
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys

T = os.path.dirname(os.path.abspath(__file__))
PY = "/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3"
sys.path.insert(0, T)
import tiles  # noqa: E402

CRITICAL = {"mcu", "charger", "buck5v", "buck3v3", "deploy", "inh_batt", "protector", "psram", "sdnand", "i2cmux", "battsense", "inh_ls"}
LIGHT = {"ui": 0.2}
HEAD = ["radio", "usb", "mag"]


def evaluate(order, board, netlist, tdir, work):
    wb = os.path.join(work, "FC.kicad_pcb")
    shutil.copy(board, wb)
    wt = os.path.join(work, "tiles")
    shutil.rmtree(wt, ignore_errors=True)
    shutil.copytree(tdir, wt)
    env = dict(os.environ, PYTHONHASHSEED="0", TILE_ORDER=",".join(order), CARDEDGE="1", CARD_SLOT=os.environ.get("CARD_SLOT", "HSEC8"))
    log = subprocess.run([PY, os.path.join(T, "place_cardedge.py"), wb, netlist], env=env, capture_output=True, text=True).stdout
    rats = subprocess.run([PY, os.path.join(T, "ratsnest.py"), wb], capture_output=True, text=True).stdout
    m = re.search(r"ratsnest (\d+) mm.*crossings (\d+)", rats)
    if not m:
        return 1e9, "failed"
    length, cross = int(m.group(1)), int(m.group(2))
    size = {}
    for t in tiles.TILES:
        f = os.path.join(tdir, t["name"] + ".json")
        if os.path.exists(f):
            size[t["name"]] = json.load(open(f))["size"]
    sprawl = 0.0
    adapted = re.findall(r"ADAPTED tile (\w+):.* ([\d.]+) x ([\d.]+) mm", log)
    for n, w, h in adapted:
        extra = max(0.0, math.sqrt(float(w) * float(h)) - math.sqrt(size[n][0] * size[n][1]))
        sprawl += (3.0 if n in CRITICAL else LIGHT.get(n, 1.0)) * (40.0 * extra + (150.0 if n in CRITICAL else 20.0))
    lost = len(re.findall(r"NO ROOM for tile", log)) + (0 if "overflow 0" in log else 1)
    # datasheet rules and the sensor distances count too: an order that places everything but breaks a rule is no result
    rules = subprocess.run([PY, os.path.join(T, "tile_rule_check.py"), wb, wt], capture_output=True, text=True, env=env).stdout
    nfail = len(re.findall(r"^FAIL", rules, re.M))
    sens = subprocess.run([PY, os.path.join(T, "sensor_place_check.py"), wb], capture_output=True, text=True).stdout
    m2 = re.search(r"penalty (\d+)", sens)
    pen = int(m2.group(1)) if m2 else 2000
    # the L5 pours have to come out whole on this placement: lay the reference copper and plan the pours as the build does
    subprocess.run([PY, os.path.join(T, "route_recipes.py"), wb], capture_output=True, text=True, env=env)
    l5 = subprocess.run([PY, os.path.join(T, "layer_plan.py"), wb], capture_output=True, text=True, env=env).stdout
    split = sum(int(n) - 1 for n in re.findall(r"^L5 [^:]+: (\d+) pieces", l5, re.M)) + len(re.findall(r"no corridor", l5))
    if not re.search(r"^L5 ", l5, re.M):
        split = 3
    reshaped = len(re.findall(r"ADAPTED tile (charger|buck5v|buck3v3|deploy|heater|paybatt|fsw\w+|radio|mcu)\b", log))   # a drawn layout must keep its shape
    offzone = len(re.findall(r"OUT OF ZONE tile (tmp_|buck5v)", log)) + split + reshaped     # a thermometer off its cell, or the 5 V buck away from the radio supply pin
    return length + cross + sprawl + 3000 * lost + 2000 * nfail + pen + 3000 * offzone, \
        f"ratsnest {length} crossings {cross} adapted {len(adapted)} unplaced {lost} rule fails {nfail} sensor penalty {pen} L5 extra pieces {split} reshaped {reshaped}"


def main():
    board, netlist, tdir, work = sys.argv[1:5]
    n = int(sys.argv[5]) if len(sys.argv) > 5 else 30
    os.makedirs(work, exist_ok=True)
    rng = random.Random(1121)
    best = [t["name"] for t in tiles.TILES]

    score, note = evaluate(best, board, netlist, tdir, work)
    print(f"start {score:.0f}: {note}", flush=True)
    for k in range(n):
        cand = best[:]
        for _ in range(rng.choice((1, 1, 2))):
            i = rng.randrange(len(HEAD), len(cand))
            name = cand.pop(i)
            cand.insert(rng.randrange(len(HEAD), len(cand) + 1), name)
        s, nt = evaluate(cand, board, netlist, tdir, work)
        if s < score:
            best, score, note = cand, s, nt
            print(f"{k}: {score:.0f}: {note}\n   ORDER = {json.dumps(best)}", flush=True)
    print(f"best {score:.0f}: {note}\nORDER = {json.dumps(best)}")


if __name__ == "__main__":
    main()
