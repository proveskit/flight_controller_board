"""kfill.py <board> <base now.json> <virtual board json> <tools dir> [--nofill] [--slots]   (KiCad python)
The plane gates on KiCad's own fill of a virtual board: the vias and tracks of vb.json are put on the base board IN MEMORY (the board file is
read and never saved), the zones are filled by KiCad's filler, and l5_leg_check.py and plane_slot_check.py are read on the result with --list.
About 40 s. This is what planes.py is held against: on the bare board and on plans pa and pb its lines are the build's (run s7v)."""
import sys, json
import pcbnew
MM = pcbnew.FromMM; sh = lambda n: n.split("/")[-1]; r4 = lambda v: round(v, 4)
b = pcbnew.LoadBoard(sys.argv[1]); base = json.load(open(sys.argv[2])); vb = json.load(open(sys.argv[3])); sys.path.insert(0, sys.argv[4])
LID = {"F.Cu": pcbnew.F_Cu, "L3_SIG": pcbnew.In2_Cu, "B.Cu": pcbnew.B_Cu}
tk = lambda t: (t["net"], t["layer"], r4(t["x1"]), r4(t["y1"]), r4(t["x2"]), r4(t["y2"])); vk = lambda v: (v["net"], r4(v["x"]), r4(v["y"]))
bt = {tk(t) for t in base["tracks"]}; bv = {vk(v) for v in base["vias"]}; nt = {tk(t) for t in vb["tracks"]}; nv = {vk(v) for v in vb["vias"]}
mm = pcbnew.ToMM; off = on = 0; KEEP = []      # removed items stay referenced: a collected wrapper frees an item the board still knows
for t in list(b.GetTracks()):
    if t.GetClass() == "PCB_VIA":
        k = (t.GetNetname(), r4(mm(t.GetPosition().x)), r4(mm(t.GetPosition().y)))
        if k in bv and k not in nv: b.Remove(t); KEEP.append(t); off += 1
    else:
        k = (t.GetNetname(), b.GetLayerName(t.GetLayer()), r4(mm(t.GetStart().x)), r4(mm(t.GetStart().y)), r4(mm(t.GetEnd().x)), r4(mm(t.GetEnd().y)))
        if k in bt and k not in nt: b.Remove(t); KEEP.append(t); off += 1
for t in vb["tracks"]:
    if tk(t) not in bt:
        s = pcbnew.PCB_TRACK(b); s.SetStart(pcbnew.VECTOR2I(MM(t["x1"]), MM(t["y1"]))); s.SetEnd(pcbnew.VECTOR2I(MM(t["x2"]), MM(t["y2"]))); s.SetWidth(MM(t["w"])); s.SetLayer(LID[t["layer"]]); s.SetNet(b.FindNet(t["net"])); b.Add(s); on += 1
for v in vb["vias"]:
    if vk(v) not in bv:
        s = pcbnew.PCB_VIA(b); s.SetPosition(pcbnew.VECTOR2I(MM(v["x"]), MM(v["y"]))); s.SetWidth(pcbnew.F_Cu, MM(v["d"])); s.SetDrill(MM(v["drill"])); s.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu); s.SetNet(b.FindNet(v["net"])); b.Add(s); on += 1
print("kfill: %d items off, %d on" % (off, on), flush=True)
b.BuildConnectivity()
if "--nofill" not in sys.argv: pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.LoadBoard = lambda p: b
import l5_leg_check as L, plane_slot_check as S
L.judge(*L.board("x"), list_=True); S.report(S.check(b), True)
if "--slots" in sys.argv:      # every slot with its area, to hold planes.py's slots against
    for plane, r in S.check(b).items():
        for void, box, area, inb in r["slots"]: print("SLOT %s (%.2f..%.2f, %.2f..%.2f) %.3f mm2 %d barrels" % (plane, box[0], box[2], box[1], box[3], area, len(inb)))
