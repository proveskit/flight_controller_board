"""Proof that later routing stages left the copper before them as it was.

KiCad python: locked_copper_check.py <board before.kicad_pcb> <board after.kicad_pcb> <net,net,...>
The nets named are the ones the later stages may add copper to (short names). Compared without regard to order or
UUIDs: every footprint (reference, position, angle, side), every track (net, layer, ends, width), every via (net,
position, size, drill) and every zone outline (net, layer, name, corners). Passes when the board after holds every
track and via of the board before, the same footprints and zone outlines, and nothing new but tracks and vias on the
nets named. Zone fills are not compared: a new via opens its antipad in the planes. Exits 1 otherwise.
"""
import sys

import pcbnew

mm = pcbnew.ToMM


def dump(path):
    b = pcbnew.LoadBoard(path)

    def q(p):
        return (round(mm(p.x), 4), round(mm(p.y), 4))
    fps = {(f.GetReference(), q(f.GetPosition()), round(f.GetOrientationDegrees(), 2), f.GetLayer()) for f in b.GetFootprints()}
    trk, via = {}, {}
    for t in b.GetTracks():
        n = t.GetNetname().split("/")[-1]
        if t.GetClass() == "PCB_VIA":
            k = (n, q(t.GetPosition()), round(mm(t.GetWidth(pcbnew.F_Cu)), 4), round(mm(t.GetDrill()), 4))
            via[k] = via.get(k, 0) + 1
        else:
            k = (n, t.GetLayer(), tuple(sorted((q(t.GetStart()), q(t.GetEnd())))), round(mm(t.GetWidth()), 4))
            trk[k] = trk.get(k, 0) + 1
    zones = set()
    for z in b.Zones():
        o = z.Outline()
        pts = tuple(sorted(q(o.Outline(i).CPoint(k)) for i in range(o.OutlineCount()) for k in range(o.Outline(i).PointCount())))
        zones.add((z.GetNetname().split("/")[-1], tuple(sorted(z.GetLayerSet().Seq())), z.GetZoneName(), pts))
    return fps, trk, via, zones


before, after = dump(sys.argv[1]), dump(sys.argv[2])
may = set(sys.argv[3].split(","))
bad = []
if before[0] != after[0]:
    bad.append(f"footprints differ: {len(before[0] ^ after[0])} entries")
if before[3] != after[3]:
    bad.append(f"zone outlines differ: {len(before[3] ^ after[3])} entries")
new = [0, 0]
for i, name in ((1, "tracks"), (2, "vias")):
    gone = [k for k, n in before[i].items() if after[i].get(k, 0) < n]
    more = [k for k, n in after[i].items() if n > before[i].get(k, 0)]
    new[i - 1] = sum(after[i][k] - before[i].get(k, 0) for k in more)
    if gone:
        bad.append(f"{len(gone)} {name} of the board before are missing, e.g. {gone[0]}")
    foreign = sorted({k[0] for k in more if k[0] not in may})
    if foreign:
        bad.append(f"new {name} on nets not named: {', '.join(foreign[:8])}")
for l in bad:
    print("FAIL", l)
print(f"locked copper: {len(before[0])} footprints, {sum(before[1].values())} tracks, {sum(before[2].values())} vias and {len(before[3])} zone outlines of the board before "
      f"{'all stand' if not bad else 'do NOT all stand'} in the board after; {new[0]} tracks and {new[1]} vias added, on the nets named only" if not bad else
      f"locked copper: {len(bad)} failures")
sys.exit(1 if bad else 0)
