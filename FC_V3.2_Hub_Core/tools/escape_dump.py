"""Dump a board to JSON for escape_check.py (KiCad python, LoadBoard only, never Save).

KiCad python: escape_dump.py <board.kicad_pcb> <out.json>
The copy of the stage 5 review's dump.py that the escape gate reads: tracks, vias, pads with their shapes per layer,
zone fills, footprints (with the body box drawn on the fab layer) and the board edge, in mm.
"""
import json, sys
import pcbnew
mm = pcbnew.ToMM
b = pcbnew.LoadBoard(sys.argv[1])
CU = [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu, pcbnew.B_Cu]
LN = {l: b.GetLayerName(l) for l in CU}


def chain(c):
    return [(round(mm(c.CPoint(i).x), 4), round(mm(c.CPoint(i).y), 4)) for i in range(c.PointCount())]


def polyset(ps):
    out = []
    for i in range(ps.OutlineCount()):
        o = chain(ps.Outline(i))
        hs = [chain(ps.Hole(i, h)) for h in range(ps.HoleCount(i))]
        out.append([o, hs])
    return out


d = dict(tracks=[], vias=[], pads=[], zones=[], fps=[], nets={})
for t in b.GetTracks():
    if t.Type() == pcbnew.PCB_VIA_T:
        p = t.GetPosition()
        d["vias"].append(dict(net=t.GetNetname(), x=mm(p.x), y=mm(p.y), d=mm(t.GetWidth(pcbnew.F_Cu)), drill=mm(t.GetDrillValue()),
                              top=b.GetLayerName(t.TopLayer()), bot=b.GetLayerName(t.BottomLayer())))
    else:
        s, e = t.GetStart(), t.GetEnd()
        d["tracks"].append(dict(net=t.GetNetname(), layer=LN.get(t.GetLayer(), str(t.GetLayer())), w=mm(t.GetWidth()),
                                x1=mm(s.x), y1=mm(s.y), x2=mm(e.x), y2=mm(e.y), arc=t.Type() == pcbnew.PCB_ARC_T))
for f in b.GetFootprints():
    bb = f.GetBoundingBox(False)
    cy = None
    try:
        side = pcbnew.F_CrtYd if f.GetLayer() == pcbnew.F_Cu else pcbnew.B_CrtYd
        cy = polyset(f.GetCourtyard(side))
    except Exception as ex:
        cy = None
    pos = f.GetPosition()
    fab = None      # the body as drawn on the fab layer: the box round its shapes' centre lines (half the line width taken off)
    for g in f.GraphicalItems():
        if g.GetClass() == "PCB_SHAPE" and g.GetLayer() == (pcbnew.F_Fab if f.GetLayer() == pcbnew.F_Cu else pcbnew.B_Fab):
            r, h = g.GetBoundingBox(), mm(g.GetWidth()) / 2
            q = [mm(r.GetLeft()) + h, mm(r.GetTop()) + h, mm(r.GetRight()) - h, mm(r.GetBottom()) - h]
            fab = q if fab is None else [min(fab[0], q[0]), min(fab[1], q[1]), max(fab[2], q[2]), max(fab[3], q[3])]
    d["fps"].append(dict(ref=f.GetReference(), val=f.GetValue(), fp=str(f.GetFPID().GetLibItemName()), x=mm(pos.x), y=mm(pos.y),
                         rot=f.GetOrientationDegrees(), side=b.GetLayerName(f.GetLayer()), court=cy, fab=fab,
                         bbox=[mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())]))
    for p in f.Pads():
        c = p.GetPosition()
        layers = [LN[l] for l in CU if p.IsOnLayer(l)]
        polys = {}
        for l in CU:
            if p.IsOnLayer(l):
                ps = pcbnew.SHAPE_POLY_SET()
                p.TransformShapeToPolygon(ps, l, 0, 5000, pcbnew.ERROR_INSIDE)
                polys[LN[l]] = polyset(ps)
                if l != pcbnew.F_Cu and l != pcbnew.B_Cu and len(polys) > 1:
                    pass
        # keep only first and last layer polygon to keep the file small for PTH
        keep = {}
        for k in polys:
            if k in ("F.Cu", "B.Cu") or len(polys) == 1:
                keep[k] = polys[k]
        if not keep and polys:
            k = list(polys)[0]; keep[k] = polys[k]
        d["pads"].append(dict(ref=f.GetReference(), pin=p.GetNumber(), net=p.GetNetname(), x=mm(c.x), y=mm(c.y), layers=layers,
                              pth=p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH, npth=p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH,
                              drill=mm(p.GetDrillSize().x), drilly=mm(p.GetDrillSize().y), poly=keep,
                              sx=mm(p.GetSize(pcbnew.F_Cu).x) if hasattr(p, "GetSize") else 0,
                              zc=str(p.GetLocalZoneConnection()) if hasattr(p, "GetLocalZoneConnection") else ""))
for z in b.Zones():
    zd = dict(net=z.GetNetname(), name=z.GetZoneName(), layers=[b.GetLayerName(l) for l in z.GetLayerSet().Seq()],
              keepout=z.GetIsRuleArea(), prio=z.GetAssignedPriority(), outline=polyset(z.Outline()),
              clearance=mm(z.GetLocalClearance().value()) if hasattr(z.GetLocalClearance(), "value") and z.GetLocalClearance().has_value() else None,
              minw=mm(z.GetMinThickness()), conn=int(z.GetPadConnection()), thermal_gap=mm(z.GetThermalReliefGap()),
              spoke=mm(z.GetThermalReliefSpokeWidth()), fill={})
    if z.GetIsRuleArea():
        zd["ko"] = dict(tracks=z.GetDoNotAllowTracks(), vias=z.GetDoNotAllowVias(), pours=z.GetDoNotAllowZoneFills() if hasattr(z, "GetDoNotAllowZoneFills") else z.GetDoNotAllowCopperPour(),
                        pads=z.GetDoNotAllowPads(), fps=z.GetDoNotAllowFootprints())
    else:
        for l in z.GetLayerSet().Seq():
            if z.HasFilledPolysForLayer(l):
                zd["fill"][b.GetLayerName(l)] = polyset(z.GetFilledPolysList(l))
    d["zones"].append(zd)
edge = pcbnew.SHAPE_POLY_SET()
b.GetBoardPolygonOutlines(edge, True)
d["edge"] = polyset(edge)
ds = b.GetDesignSettings()
d["rules"] = dict(clearance=mm(ds.m_MinClearance), track=mm(ds.m_TrackMinWidth), via=mm(ds.m_ViasMinSize), hole=mm(ds.m_MinThroughDrill),
                  h2h=mm(ds.m_HoleToHoleMin), h2c=mm(ds.m_HoleClearance), edge=mm(ds.m_CopperEdgeClearance))
json.dump(d, open(sys.argv[2], "w"))
print(len(d["tracks"]), "tracks", len(d["vias"]), "vias", len(d["pads"]), "pads", len(d["zones"]), "zones", len(d["fps"]), "fps")
