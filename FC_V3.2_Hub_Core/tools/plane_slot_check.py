"""Plane slot gate (stage 5 review 2, X3): no track of another net over or under a slot in a plane.

KiCad python: plane_slot_check.py <board.kicad_pcb> [--list]
A slot is a void enclosed by the copper of a plane layer (L2 and L4 ground, the L5 power pours) that holds two or more
barrels (vias, through-hole pads): their antipads have merged, and the return current of a track that crosses it has
to go round. Voids over SLOT_MAX mm2 are plane splits and cut-outs, not slots.
For every slot the tracks on the adjacent signal layers are tested (F.Cu and L3 against L2; L3 and B.Cu against L4;
B.Cu against L5):
  FAIL  the centre line of a track of a net that has no barrel in the slot runs MIN_IN mm or more inside it
  WARN  a track of one of the slot's own nets has OWN_MIN mm or more of centre line inside it and its centre line
        meets the land of none of the slot's barrels: it runs across the slot. (A track that ends on a barrel, or
        straps the row from barrel to barrel, has to lie in the slot; a shorter stretch is a track passing the rim.)
  graze the body of a foreign track overlaps the slot but its centre line does not (listed with --list, not failed)
Printed per plane: slots, their area, and the same for the slots made by vias alone (no through-hole pad) that hold
a net of the net stages (the three-via rows: the number the reviews track). Exits 1 on any FAIL.

judge() and report() read slots, barrels and tracks in mm and no KiCad object: the planner runs them on its virtual
board (planner/planes.py). A slot is (inside, box, area, barrels): inside(x, y) says whether a point lies in the void.
"""
import math
import sys

SLOT_MAX = 200.0
MIN_IN = 0.05
OWN_MIN = 0.5
STEP = 0.02
ADJ = {"L2": ("F.Cu", "L3"), "L4": ("L3", "B.Cu"), "L5": ("B.Cu",)}      # plane -> the signal layers next to it
# nets the net stages route (maze_route.py STAGE_NETS): their via rows are the slots a routing change can remove
STAGE = {"VSOLAR", "DEPLOY1", "DEPLOY2", "Heater Output", "PAYLOAD_BATT", "VBUSP", "VSOLAR_INH", "C11P", "C12P", "C13P", "C14P", "BM",
         "VBATT_SENSE", "PACK_LS", "PACK-", "B-", "Dir_Chrg_In", "PACK_RAW", "V_SOLAR_SENSE", "PROT_MID", "INHIB_B", "INHIB_MID",
         "INHIB_MID2", "SOL_M1", "SOL_M2", "PAYLOAD_PWR", "VBUS", "F0_PWR", "F1_PWR", "F2_PWR", "F3_PWR", "F4_PWR", "F5_PWR"}


def short(n):
    return n.split("/")[-1]


def slots(b, layer, barrels):
    """The slots of one plane layer of a board (a pcbnew layer id)."""
    import pcbnew
    mm, MM = pcbnew.ToMM, pcbnew.FromMM
    fill = pcbnew.SHAPE_POLY_SET()
    for z in b.Zones():
        if not z.GetIsRuleArea() and z.IsOnLayer(layer) and z.IsFilled():
            fill.BooleanAdd(pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(layer)))      # the sum comes back with its holes as holes
    out = []
    for i in range(fill.OutlineCount()):
        for h in range(fill.HoleCount(i)):
            ring = fill.Hole(i, h)
            void = pcbnew.SHAPE_POLY_SET()
            void.NewOutline()
            for q in range(ring.PointCount()):
                void.Append(ring.CPoint(q).x, ring.CPoint(q).y)
            void.BooleanSubtract(fill)          # a pour that stands inside the hole is not void
            bx = void.BBox()
            box = (mm(bx.GetLeft()), mm(bx.GetTop()), mm(bx.GetRight()), mm(bx.GetBottom()))
            area = void.Area() / 1e12
            if area > SLOT_MAX:
                continue
            inb = [q for q in barrels if box[0] <= q[0] <= box[2] and box[1] <= q[1] <= box[3] and void.Contains(pcbnew.VECTOR2I(MM(q[0]), MM(q[1])))]
            if len(inb) >= 2:
                out.append((lambda x, y, v=void: v.Contains(pcbnew.VECTOR2I(MM(x), MM(y))), box, area, inb))
    return sorted(out, key=lambda s: (s[1], s[2]))


def inside_len(inside, a, e, off=0.0):
    """mm of the line a-e (moved off mm to its left) that lies in the void."""
    L = math.dist(a, e)
    if L < 1e-9:
        return 0.0
    ux, uy = (e[0] - a[0]) / L, (e[1] - a[1]) / L
    n = max(1, int(L / STEP))
    hit = sum(1 for k in range(n + 1) if inside(a[0] + ux * L * k / n - uy * off, a[1] + uy * L * k / n + ux * off))
    return hit * L / (n + 1)


def seg_dist(a, e, q):
    L2 = (e[0] - a[0]) ** 2 + (e[1] - a[1]) ** 2
    u = 0.0 if L2 == 0 else max(0.0, min(1.0, ((q[0] - a[0]) * (e[0] - a[0]) + (q[1] - a[1]) * (e[1] - a[1])) / L2))
    return math.hypot(q[0] - a[0] - u * (e[0] - a[0]), q[1] - a[1] - u * (e[1] - a[1]))


def judge(plane, ss, tracks):
    """One plane's slots ss against the tracks next to it. tracks: {layer name: [(start, end, width, net)]}."""
    fails, warns, grazes = [], [], []
    rows = [s for s in ss if all(q[3] == "via" for q in s[3]) and {short(q[2]) for q in s[3]} & STAGE]
    for void, box, area, inb in ss:
        nets = {q[2] for q in inb}
        where = f"{plane} slot ({box[0]:.2f}..{box[2]:.2f}, {box[1]:.2f}..{box[3]:.2f}) [{','.join(sorted(short(n) for n in nets))}]"
        for al in ADJ[plane]:
            for a, e, w, net in tracks.get(al, ()):
                r = w / 2
                if max(a[0], e[0]) + r < box[0] or min(a[0], e[0]) - r > box[2] or max(a[1], e[1]) + r < box[1] or min(a[1], e[1]) - r > box[3]:
                    continue
                cl = inside_len(void, a, e)
                text = f"{where}: {al} {short(net)} {w:.2f} mm track ({a[0]:.2f},{a[1]:.2f})-({e[0]:.2f},{e[1]:.2f}), centre line {cl:.2f} mm in the slot"
                if net not in nets:
                    if cl >= MIN_IN:
                        fails.append(text)
                    elif cl > 0 or inside_len(void, a, e, r) > 0 or inside_len(void, a, e, -r) > 0:
                        grazes.append(text)
                elif cl >= OWN_MIN and not any(q[2] == net and seg_dist(a, e, q[:2]) <= q[4] + 0.01 for q in inb):
                    warns.append(text)
    return dict(slots=ss, rows=rows, fails=fails, warns=warns, grazes=grazes)


def check(b):
    import pcbnew
    mm = pcbnew.ToMM
    ids = {"L2": pcbnew.In1_Cu, "L4": pcbnew.In3_Cu, "L5": pcbnew.In4_Cu, "F.Cu": pcbnew.F_Cu, "L3": pcbnew.In2_Cu, "B.Cu": pcbnew.B_Cu}
    name = {i: n for n, i in ids.items()}
    barrels = [(mm(t.GetPosition().x), mm(t.GetPosition().y), t.GetNetname(), "via", mm(t.GetWidth(pcbnew.F_Cu)) / 2)
               for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]
    barrels += [(mm(p.GetPosition().x), mm(p.GetPosition().y), p.GetNetname(), "pth", mm(p.GetDrillSize().x) / 2)
                for f in b.GetFootprints() for p in f.Pads() if p.GetDrillSize().x > 0]
    tracks = {}
    for t in b.GetTracks():
        if t.GetClass() != "PCB_VIA" and t.GetLayer() in name:
            tracks.setdefault(name[t.GetLayer()], []).append(((mm(t.GetStart().x), mm(t.GetStart().y)), (mm(t.GetEnd().x), mm(t.GetEnd().y)), mm(t.GetWidth()), t.GetNetname()))
    return {plane: judge(plane, slots(b, ids[plane], barrels), tracks) for plane in ADJ}


def report(res, list_=False, say=print):
    """Print the gate's lines for {plane: judge()}; returns the number of failures."""
    bad = 0
    for plane, r in res.items():
        say(f"plane slots {plane}: {len(r['slots'])} slots, {sum(s[2] for s in r['slots']):.1f} mm2; via rows of the net stages "
            f"{len(r['rows'])}, {sum(s[2] for s in r['rows']):.1f} mm2; foreign crossings {len(r['fails'])}, own-net crossings {len(r['warns'])}, grazes {len(r['grazes'])}")
        for t in r["fails"]:
            say("FAIL " + t)
        for t in r["warns"]:
            say("WARN " + t)
        if list_:
            for t in r["grazes"]:
                say("graze " + t)
            for void, box, area, inb in r["rows"]:
                say(f"  row slot ({box[0]:.2f}..{box[2]:.2f}, {box[1]:.2f}..{box[3]:.2f}) {area:.2f} mm2, {len(inb)} vias {','.join(sorted({short(q[2]) for q in inb}))} at "
                    + " ".join(f"({q[0]:.2f},{q[1]:.2f})" for q in inb))
        bad += len(r["fails"])
    say(f"plane slot check: {bad} failures, {sum(len(r['warns']) for r in res.values())} own-net crossings")
    return bad


if __name__ == "__main__":
    import pcbnew
    sys.exit(1 if report(check(pcbnew.LoadBoard(sys.argv[1])), "--list" in sys.argv) else 0)
