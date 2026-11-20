"""Picture of a board window for routing review: pads (numbered), tracks by layer, vias, L5 island outlines.

KiCad python: route_view.py <board.kicad_pcb> <x0,y0,x1,y1> <out.png> [scale px/mm]
Colours: F.Cu red, In2 (L3) green, B.Cu blue; GND grey; pours shaded in their layer colour; L5 islands as dashed
outlines.
Needs rsvg-convert (the KiCad python has no plotting library).
"""
import subprocess
import sys

import pcbnew

b = pcbnew.LoadBoard(sys.argv[1])
x0, y0, x1, y1 = map(float, sys.argv[2].split(","))
out = sys.argv[3]
S = float(sys.argv[4]) if len(sys.argv) > 4 else 60
mm = pcbnew.ToMM
COL = {"F.Cu": "#d22", "In2.Cu": "#1a1", "B.Cu": "#22d"}
o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{(x1 - x0) * S:.0f}" height="{(y1 - y0) * S:.0f}" '
     f'viewBox="{x0} {y0} {x1 - x0} {y1 - y0}"><rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" fill="white"/>']
for g in range(int(x0), int(x1) + 1):
    o.append(f'<line x1="{g}" y1="{y0}" x2="{g}" y2="{y1}" stroke="#e4e4e4" stroke-width="0.01"/>'
             f'<text x="{g + 0.03}" y="{y0 + 0.3}" font-size="0.28" fill="#77c">{g}</text>')
for g in range(int(y0), int(y1) + 1):
    o.append(f'<line x1="{x0}" y1="{g}" x2="{x1}" y2="{g}" stroke="#e4e4e4" stroke-width="0.01"/>'
             f'<text x="{x0 + 0.03}" y="{g - 0.03}" font-size="0.28" fill="#77c">{g}</text>')
for z in b.Zones():
    if z.GetLayer() == pcbnew.In4_Cu and z.GetNetname() != "+3V3":
        zb = z.GetBoundingBox()
        o.append(f'<rect x="{mm(zb.GetLeft())}" y="{mm(zb.GetTop())}" width="{mm(zb.GetWidth())}" height="{mm(zb.GetHeight())}" '
                 f'fill="#c6c" fill-opacity="0.08" stroke="#a4a" stroke-width="0.04" stroke-dasharray="0.2"/>'
                 f'<text x="{max(mm(zb.GetLeft()), x0) + 0.1}" y="{max(mm(zb.GetTop()), y0) + 0.7}" font-size="0.3" fill="#a4a">{z.GetZoneName()}</text>')
for z in b.Zones():          # reference pours on the routing layers, as filled
    ln = pcbnew.LayerName(z.GetLayer())
    if ln in COL and z.IsFilled() and not z.GetZoneName().startswith("plan:"):
        ps = z.GetFilledPolysList(z.GetLayer())
        for i in range(ps.OutlineCount()):
            d = ""
            for ring in [ps.Outline(i)] + [ps.Hole(i, k) for k in range(ps.HoleCount(i))]:
                d += "M" + " L".join(f"{mm(ring.CPoint(q).x):.3f},{mm(ring.CPoint(q).y):.3f}" for q in range(ring.PointCount())) + "Z "
            o.append(f'<path d="{d}" fill="{"#555" if z.GetNetname() == "GND" else COL[ln]}" fill-opacity="0.35" fill-rule="evenodd"/>')
for f in b.GetFootprints():
    p0 = f.GetPosition()
    if not (x0 - 3 < mm(p0.x) < x1 + 3 and y0 - 3 < mm(p0.y) < y1 + 3):
        continue
    for p in f.Pads():
        bb = p.GetBoundingBox()
        n = p.GetNetname()
        front = p.IsOnLayer(pcbnew.F_Cu)
        c = "#999" if n == "GND" else "#e8a" if front else "#aac"
        o.append(f'<rect x="{mm(bb.GetLeft())}" y="{mm(bb.GetTop())}" width="{mm(bb.GetWidth())}" height="{mm(bb.GetHeight())}" fill="{c}" fill-opacity="0.75"/>')
        o.append(f'<text x="{mm(bb.GetCenter().x)}" y="{mm(bb.GetCenter().y) + 0.05}" font-size="0.16" text-anchor="middle">{p.GetNumber()}</text>')
    fb = f.GetBoundingBox(False)
    o.append(f'<text x="{mm(fb.GetLeft())}" y="{mm(fb.GetTop()) - 0.05}" font-size="0.3" fill="#444">{f.GetReference()}</text>')
for t in b.GetTracks():
    if t.GetClass() == "PCB_VIA":
        x, y = mm(t.GetPosition().x), mm(t.GetPosition().y)
        if x0 < x < x1 and y0 < y < y1:
            c = "#777" if t.GetNetname() == "GND" else "#fb0"
            o.append(f'<circle cx="{x}" cy="{y}" r="{mm(t.GetWidth(pcbnew.F_Cu)) / 2}" fill="{c}" stroke="black" stroke-width="0.02"/>'
                     f'<circle cx="{x}" cy="{y}" r="{mm(t.GetDrill()) / 2}" fill="white"/>')
        continue
    c = COL.get(t.GetLayerName(), COL.get(pcbnew.LayerName(t.GetLayer()), "#0aa"))
    if t.GetNetname() == "GND":
        c = "#555"
    o.append(f'<line x1="{mm(t.GetStart().x)}" y1="{mm(t.GetStart().y)}" x2="{mm(t.GetEnd().x)}" y2="{mm(t.GetEnd().y)}" '
             f'stroke="{c}" stroke-width="{mm(t.GetWidth())}" stroke-linecap="round" stroke-opacity="0.6"/>')
o.append("</svg>")
svg = out.rsplit(".", 1)[0] + ".svg"
open(svg, "w").write("\n".join(o))
subprocess.run(["rsvg-convert", svg, "-o", out], check=True)
