"""dropblobs.py <board copy.kicad_pcb> <base0/blobs.json> <net,net,...>: on a SCRATCH COPY of a committed board, take off the plan-laid copper of the
named nets as mkblobs.py recorded it, so that the recipe passes of the worktree's tools can lay a new plan on it (preflight.sh). Never run on the
worktree's board. An empty list takes nothing off. KiCad python. From run s10a's dropi2c.py (scratch/s10a), brought into the tree in run s10b."""
import sys, json, pcbnew
b = pcbnew.LoadBoard(sys.argv[1]); BL = json.load(open(sys.argv[2])); nets = [n for n in sys.argv[3].split(",") if n]; LN = {0: "F.Cu", 1: "L3_SIG", 2: "B.Cu"}
r4 = lambda v: round(v, 4); mm = lambda v: r4(v / 1e6); n_t = n_v = 0; miss = 0
ALL = list(b.GetTracks()); KEEP = []      # removed items stay referenced: a collected wrapper frees an item the board still knows (kfill.py)
for n in nets:
    segs = set(); vias = {(r4(x), r4(y)) for x, y, d in BL[n]["vias"]}
    for k, pts, w in BL[n]["tracks"]:
        for a, c in zip(pts, pts[1:]): segs.add((LN[k], r4(a[0]), r4(a[1]), r4(c[0]), r4(c[1]))); segs.add((LN[k], r4(c[0]), r4(c[1]), r4(a[0]), r4(a[1])))
    hit = set()
    for t in ALL:
        if t.GetNetname().split("/")[-1] != n: continue
        if t.GetClass() == "PCB_VIA":
            q = (mm(t.GetPosition().x), mm(t.GetPosition().y))
            if q in vias: b.Remove(t); KEEP.append(t); n_v += 1; hit.add(q)
        else:
            q = (b.GetLayerName(t.GetLayer()), mm(t.GetStart().x), mm(t.GetStart().y), mm(t.GetEnd().x), mm(t.GetEnd().y))
            if q in segs: b.Remove(t); KEEP.append(t); n_t += 1; hit.add(q); hit.add((q[0], q[3], q[4], q[1], q[2]))
    miss += len(vias - hit) + len(segs - hit) // 2
b.Save(sys.argv[1]); print("dropblobs: %d segments and %d vias of %s off the copy; %d recorded items not found" % (n_t, n_v, ",".join(nets) or "no net", miss))
