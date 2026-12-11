"""The router's rule for a via beside a milled slot (a pad with an oval drill); maze_route.py's via_ok and add_via ask it.

A slot is read as round holes STEP apart along its own line (KiCad's reading of it, GetEffectiveHoleShape), each of
the radius that makes the row cover the slot (0.004 mm more than the slot's at 0.6 mm wide). No net's via may stand
under the hole spacing from the row. One exception, land(): on a wide pad the pad's own net changes layers with no
via drilled, the slot's plated wall being the barrel. Found 2026-12-10: a BM via was drilled into BT13.2's 8.6 mm
slot and two GND drops stood 0.024 and 0.145 mm from J12.S1's (hole_gap_check.py is the gate on the built board;
slot_rule_test.py holds this rule against the gate's measure).
"""
import math

import pcbnew

STEP = 0.1      # mm between the round holes a slot is entered as
mm, MM = pcbnew.ToMM, pcbnew.FromMM


def row(pad):
    """([(x, y)], r) in mm: the round holes that stand for the pad's slot, and their radius."""
    hole = pad.GetEffectiveHoleShape()
    g = hole.GetSeg()
    a, e = (mm(g.A.x), mm(g.A.y)), (mm(g.B.x), mm(g.B.y))
    n = max(1, math.ceil(math.dist(a, e) / STEP))
    r = math.hypot(mm(hole.GetWidth()) / 2, math.dist(a, e) / n / 2)
    return [(a[0] + (e[0] - a[0]) * k / n, a[1] + (e[1] - a[1]) * k / n) for k in range(n + 1)], r


def is_wide(pad, pts, reach, layers):
    """The pad's slot is a barrel for its own net: the pad is plated through, it is flashed on every copper layer of
    the board (review AA, AA1: a land drawn on the outer layers only, or with its unused inner lands taken off, has no
    copper to end a track on there), and its land covers every place a via would stand under the hole spacing from
    the slot (a cell tab's 10.6 x 2.6 mm land round its 8.6 x 0.6 mm slot; not J12's shield pads, 0.2 mm of land)."""
    return pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and all(pad.FlashLayer(L) for L in layers) and all(
        pad.HitTest(pcbnew.VECTOR2I(MM(x + reach * math.cos(t * math.pi / 8)), MM(y + reach * math.sin(t * math.pi / 8)))) for x, y in pts for t in range(16))


class Slots:
    """The slots of one board. via_r: a via's drill radius, clr: the hole spacing, mm. layers: the board's copper layers."""

    def __init__(self, via_r, clr, layers):
        self.via_r, self.clr, self.layers = via_r, clr, tuple(layers)
        self.cells = {}      # 2 mm square -> [(x, y, r, net code, pad, wide)]

    def add(self, pad, c):
        """Enter the pad's hole when it is a slot; a round hole is the hole table's (maze_route.add_hole)."""
        d = pad.GetDrillSize()
        if d.x <= 0 or d.y <= 0 or d.x == d.y:
            return
        pts, r = row(pad)
        wide = is_wide(pad, pts, r + self.via_r + self.clr, self.layers)
        for x, y in pts:
            self.cells.setdefault((int(x // 2), int(y // 2)), []).append((x, y, r, c, pad, wide))

    def near(self, x, y):
        """The slots a via at (x, y) would stand under the hole spacing from: [(net code, pad, wide)]."""
        gx, gy = int(x // 2), int(y // 2)
        return [(hc, p, wide) for ax in (gx - 1, gx, gx + 1) for ay in (gy - 1, gy, gy + 1) for hx, hy, hr, hc, p, wide in self.cells.get((ax, ay), ())
                if math.hypot(hx - x, hy - y) < hr + self.via_r + self.clr]

    def land(self, x, y, c):
        """Net c changes layers at (x, y) through a slot of its own, with no via: the spot is under the hole spacing
        from wide slots of net c alone, so it lies on their land (the tracks that end here are joined by the slot's
        plated wall). A via there would be drilled beside or into the slot. The pad when so, else None."""
        near = self.near(x, y)
        if near and all(hc == c and wide for hc, p, wide in near):
            return near[0][1]
        return None

    def via_ok(self, x, y, c):
        """A via site of net c at (x, y) stands by this rule: clear of every slot, or on the land of its own."""
        return not self.near(x, y) or self.land(x, y, c) is not None

    def walls(self, c):
        """(x, y, r, 2 mm square) of every slot hole that holds a via of net c off: all but the wide slots of c itself."""
        return ((hx, hy, hr, gx, gy) for (gx, gy), lst in self.cells.items() for hx, hy, hr, hc, _, wide in lst if not (hc == c and wide))
