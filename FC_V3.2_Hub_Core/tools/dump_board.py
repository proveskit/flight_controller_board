"""Dump a placed board for the renderers. KiCad python: dump_board.py <board.kicad_pcb> <out.json>
Per footprint: reference, side, body box, pads (net, centre, half-size), plus tracks and the board outline box."""
import json
import sys

import pcbnew

b = pcbnew.LoadBoard(sys.argv[1])
mm = pcbnew.ToMM
out = dict(parts={}, tracks=[])
for f in b.GetFootprints():
    c = f.GetCourtyard(pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd)
    bb = c.BBox() if c.OutlineCount() else f.GetBoundingBox(False)
    pads = []
    for p in f.Pads():
        pb = p.GetBoundingBox()
        pads.append([p.GetNumber(), p.GetNetname(), mm(p.GetPosition().x), mm(p.GetPosition().y),
                     mm(pb.GetWidth()) / 2, mm(pb.GetHeight()) / 2,
                     p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH)])
    out["parts"][f.GetReference()] = dict(back=f.IsFlipped(), rot=f.GetOrientationDegrees(), value=f.GetValue(),
                                          box=[mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())], pads=pads)
for t in b.GetTracks():
    if t.GetClass() == "PCB_VIA":
        out["tracks"].append(dict(via=True, net=t.GetNetname(), x=mm(t.GetPosition().x), y=mm(t.GetPosition().y), d=mm(t.GetWidth(pcbnew.F_Cu))))
    else:
        out["tracks"].append(dict(net=t.GetNetname(), layer=b.GetLayerName(t.GetLayer()), w=mm(t.GetWidth()),
                                  a=[mm(t.GetStart().x), mm(t.GetStart().y)], b=[mm(t.GetEnd().x), mm(t.GetEnd().y)]))
json.dump(out, open(sys.argv[2], "w"))
