"""Per-tile record and card-edge fan-out for the evidence folder.

python3 tile_report.py <tiles_dir> <netlist.xml> <board_dump.json> <out_dir>
Writes <out_dir>/tiles-table.json and tiles-table.html (source, bounding box, exit nets per tile edge, rule
steps with their measured distance on the board) and tongues.json / tongues.html (every HSEC8 finger: net,
where it goes, straight-line distance).
"""
import html
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tiles as T  # noqa: E402
from tilelib import Netlist, short  # noqa: E402

tdir, netlist, dump, out = sys.argv[1:5]
NL = Netlist(netlist)
D = json.load(open(dump))["parts"]
FP = json.load(open(os.path.join(tdir, "floorplan.json")))
pad = {(r, q[0]): (q[2], q[3]) for r, p in D.items() for q in p["pads"]}
tile_of = {r: t["name"] for t in T.TILES for r in T.members(t)}
EDGE = {0: {"N": "N", "E": "E", "S": "S", "W": "W"}, 90: {"N": "W", "W": "S", "S": "E", "E": "N"},
        180: {"N": "S", "S": "N", "E": "W", "W": "E"}, 270: {"N": "E", "E": "S", "S": "W", "W": "N"}}

rows = []
for t in T.TILES:
    rec = json.load(open(os.path.join(tdir, t["name"] + ".json")))
    state = "adapted" if t["name"] in FP["adapted"] else "fixed anchor" if t.get("fixed") else "as floor-planned"
    pose = FP["adapted"].get(t["name"]) or FP["placed"].get(t["name"]) or {}
    deg = int(pose.get("rot", 0)) % 360
    refs = [r for r in T.members(t) if r in D]
    bx = [min(D[r]["box"][0] for r in refs) - 100, min(D[r]["box"][1] for r in refs) - 100,
          max(D[r]["box"][2] for r in refs) - 100, max(D[r]["box"][3] for r in refs) - 100]
    steps = []
    for ref, target, opt in t["steps"]:
        tr, tp = target.split(".")
        tnet = NL.pinnet.get((tr, tp))
        own = [q for q in D[ref]["pads"] if q[1] == tnet] or D[ref]["pads"]
        d = min(math.dist((q[2], q[3]), pad[(tr, tp)]) for q in own)
        steps.append(dict(ref=ref, target=target, mm=round(d, 2), rule=opt.get("rule", "")))
    by_edge = {}
    for e in rec["exits"]:
        by_edge.setdefault(EDGE[deg][e["edge"]] if state != "adapted" else "-", []).append(short(e["net"]))
    rows.append(dict(name=t["name"], subsystem=t["subsystem"], anchor=t["anchor"], parts=len(refs), state=state,
                     source="; ".join(c for _, c in t["source"]), template_size=rec["size"],
                     board_bbox=[round(v, 1) for v in bx], rot=deg, exits=by_edge, steps=steps,
                     worst=max((s["mm"] for s in steps), default=0.0)))
json.dump(rows, open(os.path.join(out, "tiles-table.json"), "w"), indent=1)

h = ["<table><tr><th>Tile</th><th>Subsystem</th><th>Source</th><th>Tile box (mm)</th><th>On board (x0,y0,x1,y1), rot</th>"
     "<th>Nets leaving, by board edge of the tile</th><th>Rule steps: part to pin, mm</th></tr>"]
for r in rows:
    ex = "<br>".join(f"<b>{k}</b>: {html.escape(', '.join(v))}" for k, v in sorted(r["exits"].items()))
    st = "<br>".join(f"{s['ref']}&rarr;{s['target']} <b>{s['mm']}</b>" + (f" <span class=r>{html.escape(s['rule'])}</span>" if s["rule"] else "")
                     for s in r["steps"])
    h.append(f"<tr><td><b>{r['name']}</b><br>{r['anchor']}, {r['parts']} parts<br><i>{r['state']}</i></td><td>{r['subsystem']}</td>"
             f"<td>{html.escape(r['source'])}</td><td>{r['template_size'][0]} x {r['template_size'][1]}</td>"
             f"<td>{r['board_bbox']}, {r['rot']}&deg;</td><td>{ex}</td><td>{st}</td></tr>")
h.append("</table>")
open(os.path.join(out, "tiles-table.html"), "w").write("\n".join(h))

tong = []
for j, face in (("J40", "east, face 0"), ("J41", "north, face 1"), ("J42", "west, face 2"), ("J43", "south, face 3")):
    seen = {}
    for q in D[j]["pads"]:
        net = q[1]
        if not net or net in seen:
            continue
        others = [(r, p) for r, p in NL.members[net] if r != j and (r, p) in pad]
        near = sorted(others, key=lambda rp: math.dist(pad[rp], (q[2], q[3])))[:3] if not NL.is_plane(net) else []
        seen[net] = dict(connector=j, face=face, net=short(net), fingers=sorted({x[0] for x in D[j]["pads"] if x[1] == net}),
                         goes_to=[f"{r}.{p} ({tile_of.get(r, 'fixed')}) {math.dist(pad[(r, p)], (q[2], q[3])):.0f} mm" for r, p in near]
                         or ["plane"])
    tong += list(seen.values())
json.dump(tong, open(os.path.join(out, "tongues.json"), "w"), indent=1)
h = ["<table><tr><th>Tongue</th><th>Net</th><th>Fingers</th><th>Nearest destinations (tile), straight-line</th></tr>"]
for r in tong:
    h.append(f"<tr><td>{r['connector']} ({r['face']})</td><td>{html.escape(r['net'])}</td><td>{len(r['fingers'])}: {', '.join(r['fingers'][:8])}</td>"
             f"<td>{html.escape('; '.join(r['goes_to']))}</td></tr>")
h.append("</table>")
open(os.path.join(out, "tongues.html"), "w").write("\n".join(h))
print(f"tiles {len(rows)}, as floor-planned {sum(r['state'] == 'as floor-planned' for r in rows)}, adapted {sum(r['state'] == 'adapted' for r in rows)}; "
      f"tongue nets {len(tong)}")
