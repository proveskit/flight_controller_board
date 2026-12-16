"""mkvar.py <base.kicad_pcb> <spec.json> <out.kicad_pcb>: a study variant of the board (never the repository's file): parts moved / rotated,
the copper the move rips up taken off, zones redrawn where named, every zone filled again, saved with the base's .kicad_pro / .kicad_dru beside it.
spec: {"moves": {ref: [x, y, rot]}, "turn": [a tile turned rigidly with its own copper, see below], "rip": [{"net": short, "box": [x0, y0, x1, y1]} | {"net": short, "all": 1}],
       "autorip": 1 (tracks / vias of another net within 0.2 mm of a moved pad come off too, box = their own extent),
       "zdel": [{"net": short, "at": [x, y]}], "zadd": [{"net": short, "layer": "F.Cu", "pts": [[x, y], ...], "prio": n, "name": s}]}
Prints every item taken off (net, kind, length) and courtyard overlaps of moved parts; tracks left dangling by a rip come off as well."""
import json, math, os, shutil, sys
import pcbnew
src, spec, out = sys.argv[1], json.load(open(sys.argv[2])), sys.argv[3]
b = pcbnew.LoadBoard(src); MM = 1e6; mm = lambda v: v / MM
short = lambda n: n.split("/")[-1]
moved = []
for ref, (x, y, r) in spec.get("moves", {}).items():
    f = b.FindFootprintByReference(ref); assert f, ref
    print("move %s (%.2f, %.2f) r%.0f -> (%.2f, %.2f) r%.0f" % (ref, mm(f.GetPosition().x), mm(f.GetPosition().y), f.GetOrientationDegrees(), x, y, r))
    f.SetPosition(pcbnew.VECTOR2I(int(round(x * MM)), int(round(y * MM)))); f.SetOrientationDegrees(r); moved.append(f)
tracks = list(b.GetTracks()); turned = []      # copper that turns with a tile: it is the tile's own drawn copper, kept as drawn
def _in(t, bx):
    pts = [t.GetPosition()] if t.Type() == pcbnew.PCB_VIA_T else [t.GetStart(), t.GetEnd()]
    return all(bx[0] <= mm(p.x) <= bx[2] and bx[1] <= mm(p.y) <= bx[3] for p in pts)
for g in spec.get("turn", []):      # {"refs": [...], "about": [x, y], "deg": d (KiCad's sense, as SetOrientationDegrees adds), "dx": mm, "dy": mm, "box": the tile's copper box before the turn, "nets": short names whose copper inside the box turns with it}
    c = pcbnew.VECTOR2I(int(round(g["about"][0] * MM)), int(round(g["about"][1] * MM))); ang = pcbnew.EDA_ANGLE(-g["deg"], pcbnew.DEGREES_T); mv = pcbnew.VECTOR2I(int(round(g.get("dx", 0) * MM)), int(round(g.get("dy", 0) * MM)))
    for ref in g["refs"]:
        f = b.FindFootprintByReference(ref); assert f, ref; o = (mm(f.GetPosition().x), mm(f.GetPosition().y), f.GetOrientationDegrees())
        f.Rotate(c, ang); f.Move(mv); moved.append(f)
        print("turn %s (%.2f, %.2f) r%.0f -> (%.2f, %.2f) r%.0f" % (ref, o[0], o[1], o[2], mm(f.GetPosition().x), mm(f.GetPosition().y), f.GetOrientationDegrees()))
    n = 0; L = 0.0
    for t in tracks:
        if short(t.GetNetname()) in g.get("nets", []) and _in(t, g["box"]):
            L += mm(t.GetLength()) if t.Type() != pcbnew.PCB_VIA_T else 0; t.Rotate(c, ang); t.Move(mv); turned.append(t); n += 1
    print("turned with the tile: %d items, %.1f mm of track, %d vias" % (n, L, sum(1 for t in turned if t.Type() == pcbnew.PCB_VIA_T)))
def seg_box_d(t, bx):      # distance from a track's centre line to a box (x0, y0, x1, y1), mm
    ax, ay, cx, cy = mm(t.GetStart().x), mm(t.GetStart().y), mm(t.GetEnd().x), mm(t.GetEnd().y); best = 9e9
    for k in range(21):
        px, py = ax + (cx - ax) * k / 20, ay + (cy - ay) * k / 20
        best = min(best, math.hypot(max(bx[0] - px, 0, px - bx[2]), max(bx[1] - py, 0, py - bx[3])))
    return best
gone = []
def take(t, why):
    if t in gone: return
    gone.append(t); L = mm(t.GetLength()) if t.Type() != pcbnew.PCB_VIA_T else 0
    print("off %-22s %-5s %6.2f mm  %s" % (short(t.GetNetname()), "via" if t.Type() == pcbnew.PCB_VIA_T else b.GetLayerName(t.GetLayer())[:5], L, why))
def inbox(t, bx):
    if t.Type() == pcbnew.PCB_VIA_T:
        x, y = mm(t.GetPosition().x), mm(t.GetPosition().y); return bx[0] <= x <= bx[2] and bx[1] <= y <= bx[3]
    return seg_box_d(t, bx) == 0
for r in spec.get("rip", []):
    for t in tracks:
        if short(t.GetNetname()) == r["net"] and (r.get("all") or ("seg" in r and t.Type() != pcbnew.PCB_VIA_T and max(abs(mm(t.GetStart().x) - r["seg"][0]), abs(mm(t.GetStart().y) - r["seg"][1]), abs(mm(t.GetEnd().x) - r["seg"][2]), abs(mm(t.GetEnd().y) - r["seg"][3])) < 0.01) or ("box" in r and inbox(t, r["box"]))) and (not r.get("layer") or (t.Type() != pcbnew.PCB_VIA_T and t.GetLayerName() == r["layer"])): take(t, "rip")
if spec.get("autorip"):      # true shapes: a track or via of another net within 0.2 mm of a moved pad on a shared layer
    for f in moved:
        for p in f.Pads():
            for t in tracks:
                if t.GetNetCode() == p.GetNetCode() and p.GetNetCode() > 0: continue
                for L in ([t.GetLayer()] if t.Type() != pcbnew.PCB_VIA_T else [pcbnew.F_Cu, pcbnew.B_Cu]):
                    if not p.IsOnLayer(L): continue
                    if p.GetEffectiveShape(L).Collide(t.GetEffectiveShape(L), int(0.2 * MM)):
                        take(t, "autorip: within 0.2 mm of %s.%s" % (f.GetReference(), p.GetNumber())); break
    for m in turned:      # and copper of another net within 0.15 mm of copper that turned with a tile
        for t in tracks:
            if t in turned or t.GetNetCode() == m.GetNetCode(): continue
            for L in ({pcbnew.F_Cu, b.GetLayerID("L3_SIG"), pcbnew.B_Cu} if pcbnew.PCB_VIA_T in (t.Type(), m.Type()) else {t.GetLayer()}):
                if (t.Type() == pcbnew.PCB_VIA_T or t.GetLayer() == L) and (m.Type() == pcbnew.PCB_VIA_T or m.GetLayer() == L) and m.GetEffectiveShape(L).Collide(t.GetEffectiveShape(L), int(0.15 * MM)):
                    take(t, "autorip: within 0.15 mm of turned %s copper" % short(m.GetNetname())); break
for t in gone: b.Remove(t)
for z in list(b.Zones()):
    for zd in spec.get("zdel", []):
        if short(z.GetNetname()) == zd["net"] and z.Outline().Contains(pcbnew.VECTOR2I(int(zd["at"][0] * MM), int(zd["at"][1] * MM))):
            print("zone off %s %s" % (zd["net"], z.GetZoneName())); b.Remove(z); break
for za in spec.get("zadd", []):
    src_z = next(z for z in b.Zones() if short(z.GetNetname()) == za["net"]) if any(short(z.GetNetname()) == za["net"] for z in b.Zones()) else None
    z = src_z.Duplicate() if src_z else pcbnew.ZONE(b)
    if src_z is None: z.SetNet(next(n for c, n in b.GetNetsByNetcode().items() if short(n.GetNetname()) == za["net"]))
    z.SetLayer(b.GetLayerID(za["layer"])); z.SetAssignedPriority(za.get("prio", 28)); z.SetZoneName(za.get("name", "study"))
    o = z.Outline(); o.RemoveAllContours(); o.NewOutline()
    for x, y in za["pts"]: o.Append(int(x * MM), int(y * MM))
    b.Add(z); print("zone on %s %s %d points" % (za["net"], za["layer"], len(za["pts"])))
netof = lambda n: next(x for c, x in b.GetNetsByNetcode().items() if short(x.GetNetname()) == n)
for a in spec.get("add", []):      # copper the re-placement draws (a decap's new stub, a shared via): [net, layer, x1, y1, x2, y2, w] or [net, "via", x, y]
    if a[1] == "via":
        v = pcbnew.PCB_VIA(b); v.SetPosition(pcbnew.VECTOR2I(int(a[2] * MM), int(a[3] * MM))); v.SetWidth(int(0.6 * MM)); v.SetDrill(int(0.3 * MM)); v.SetNet(netof(a[0])); b.Add(v)
    else:
        t = pcbnew.PCB_TRACK(b); t.SetLayer(b.GetLayerID(a[1])); t.SetStart(pcbnew.VECTOR2I(int(a[2] * MM), int(a[3] * MM))); t.SetEnd(pcbnew.VECTOR2I(int(a[4] * MM), int(a[5] * MM)))
        t.SetWidth(int(a[6] * MM)); t.SetNet(netof(a[0])); b.Add(t)
    print("add", a)
for it in range(12):      # tracks a rip left dangling come off (a stub that joins nothing is no copper a route would keep)
    b.BuildConnectivity(); c = b.GetConnectivity(); dang = []
    hit = {t.GetNetCode() for t in gone}
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T or t.GetNetCode() not in hit: continue
        if c.TestTrackEndpointDangling(t, False): dang.append(t)
    vias = [v for v in b.GetTracks() if v.Type() == pcbnew.PCB_VIA_T and v.GetNetCode() in hit and len(c.GetConnectedItems(v)) <= 1]
    dang += vias
    if not dang: break
    for t in dang: take(t, "dangling"); b.Remove(t)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
for f in moved:       # courtyard overlaps of the moved parts
    cf = f.GetCourtyard(pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd)
    for g in b.GetFootprints():
        if g.GetReference() == f.GetReference() or g.IsFlipped() != f.IsFlipped(): continue
        cg = g.GetCourtyard(pcbnew.B_CrtYd if g.IsFlipped() else pcbnew.F_CrtYd)
        if cf.OutlineCount() and cg.OutlineCount() and cf.Collide(cg): print("COURTYARD overlap %s %s" % (f.GetReference(), g.GetReference()))
print("taken off: %d items, %.1f mm of track, %d vias" % (len(gone), sum(mm(t.GetLength()) for t in gone if t.Type() != pcbnew.PCB_VIA_T), sum(1 for t in gone if t.Type() == pcbnew.PCB_VIA_T)))
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True); b.Save(out)
for ext in (".kicad_pro", ".kicad_dru"):
    s = os.path.splitext(src)[0] + ext
    if os.path.exists(s): shutil.copy(s, os.path.splitext(out)[0] + ext)
for sub in ("tools", "tiles"):      # mkblobs.py and the gates read the board folder's tools / tiles
    dst = os.path.join(os.path.dirname(os.path.abspath(out)), sub)
    if not os.path.exists(dst): os.symlink(os.path.join(os.path.dirname(os.path.abspath(src)), sub), dst)
print("MKVAR_DONE", out)
