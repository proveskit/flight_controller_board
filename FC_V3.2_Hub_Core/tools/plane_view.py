"""Picture of the L5 power pours as filled: one colour per net, vias and through-hole pads of the L5 nets on top.
KiCad python: plane_view.py <board.kicad_pcb> <out.png> [scale px/mm]. Needs rsvg-convert."""
import subprocess
import sys

import pcbnew

b = pcbnew.LoadBoard(sys.argv[1])
out = sys.argv[2]
S = float(sys.argv[3]) if len(sys.argv) > 3 else 10
mm = pcbnew.ToMM
bb = b.GetBoardEdgesBoundingBox()
x0, y0, w, h = mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetWidth()), mm(bb.GetHeight())
COL = {"+3V3": "#f2c14e", "VBUSP": "#d1495b", "RF_VCC": "#2e86ab", "VSOLAR": "#3b8b5a"}
o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w * S:.0f}" height="{h * S:.0f}" viewBox="{x0} {y0} {w} {h}">'
     f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" fill="white"/>']
for z in sorted(b.Zones(), key=lambda z: z.GetAssignedPriority()):
    n = z.GetNetname().split("/")[-1]
    if z.GetLayer() != pcbnew.In4_Cu or not z.IsFilled():
        continue
    ps = z.GetFilledPolysList(pcbnew.In4_Cu)
    for i in range(ps.OutlineCount()):
        d = ""
        for ring in [ps.Outline(i)] + [ps.Hole(i, k) for k in range(ps.HoleCount(i))]:
            d += "M" + " L".join(f"{mm(ring.CPoint(q).x):.2f},{mm(ring.CPoint(q).y):.2f}" for q in range(ring.PointCount())) + "Z "
        o.append(f'<path d="{d}" fill="{COL.get(n, "#999")}" fill-opacity="0.75" fill-rule="evenodd"/>')
for f in b.GetFootprints():
    for p in f.Pads():
        n = p.GetNetname().split("/")[-1]
        if n in COL and p.GetDrillSize().x > 0:
            o.append(f'<circle cx="{mm(p.GetPosition().x)}" cy="{mm(p.GetPosition().y)}" r="0.5" fill="{COL[n]}" stroke="black" stroke-width="0.12"/>')
for t in b.GetTracks():
    n = t.GetNetname().split("/")[-1]
    if t.GetClass() == "PCB_VIA" and n in COL:
        o.append(f'<circle cx="{mm(t.GetPosition().x)}" cy="{mm(t.GetPosition().y)}" r="0.35" fill="{COL[n]}" stroke="black" stroke-width="0.1"/>')
for k, (n, c) in enumerate(COL.items()):
    o.append(f'<rect x="{x0 + 1}" y="{y0 + 1 + 2.2 * k}" width="2" height="1.6" fill="{c}"/><text x="{x0 + 3.5}" y="{y0 + 2.3 + 2.2 * k}" font-size="1.6">{n}</text>')
o.append("</svg>")
svg = out.rsplit(".", 1)[0] + ".svg"
open(svg, "w").write("\n".join(o))
subprocess.run(["rsvg-convert", svg, "-o", out], check=True)
