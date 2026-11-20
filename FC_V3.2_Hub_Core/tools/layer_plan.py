"""Layer plan F zones (JLC06161H-7628; Michael 2026-11-20): GND planes on L2 (In1), L4 (In3) and L6 (B.Cu) over the
whole outline, tongues included (the 0.5 mm copper-to-edge rule pulls them back from the edges and bevels);
L5 (In4) power pours: +3V3 background, with VBUSP, RF_VCC and VSOLAR islands around each cluster of their pads.
Idempotent: zones named plan:* are replaced and refilled. KiCad python: layer_plan.py <board.kicad_pcb>
"""
import math
import sys

import pcbnew

ISLANDS = [("VBUSP", 3), ("RF_VCC", 2), ("VSOLAR", 1)]   # net, priority over the +3V3 background
LINK, GROW = 8.0, 1.5                                     # pads within LINK mm form one island; island margin, mm
P = sys.argv[1]
b = pcbnew.LoadBoard(P)
mm, MM = pcbnew.ToMM, pcbnew.FromMM
for z in list(b.Zones()):
    if z.GetZoneName().startswith("plan:"):
        b.Remove(z)
bb = b.GetBoardEdgesBoundingBox()
X0, Y0, X1, Y1 = mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())


def zone(name, layer, net, box, prio):
    z = pcbnew.ZONE(b)
    z.SetZoneName(name)
    z.SetLayer(layer)
    z.SetNet(b.FindNet(net))
    z.SetAssignedPriority(prio)
    z.SetLocalClearance(MM(0.25))
    z.SetMinThickness(MM(0.2))
    z.SetThermalReliefGap(MM(0.3))
    z.SetThermalReliefSpokeWidth(MM(0.4))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    o = z.Outline()
    o.NewOutline()
    for x, y in ((box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])):
        o.Append(MM(x), MM(y))
    b.Add(z)
    return z


full = (X0, Y0, X1, Y1)
for layer, nm in ((pcbnew.In1_Cu, "L2"), (pcbnew.In3_Cu, "L4"), (pcbnew.B_Cu, "L6")):
    zone(f"plan:{nm} GND", layer, "GND", full, 0)
zone("plan:L5 +3V3", pcbnew.In4_Cu, "+3V3", full, 0)
for net, prio in ISLANDS:
    pts = [(mm(p.GetPosition().x), mm(p.GetPosition().y)) for f in b.GetFootprints() for p in f.Pads() if p.GetNetname() == net]
    groups = []
    for q in pts:                                       # single-linkage clusters
        near = [g for g in groups if any(math.dist(q, r) < LINK for r in g)]
        merged = [q] + [r for g in near for r in g]
        groups = [g for g in groups if g not in near] + [merged]
    for k, g in enumerate(groups):
        box = (min(x for x, _ in g) - GROW, min(y for _, y in g) - GROW, max(x for x, _ in g) + GROW, max(y for _, y in g) + GROW)
        zone(f"plan:L5 {net} {k + 1}", pcbnew.In4_Cu, net, box, prio)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(P)
print(f"layer plan F zones: {sum(1 for z in b.Zones() if z.GetZoneName().startswith('plan:'))} (GND L2/L4/L6, L5 power)")
