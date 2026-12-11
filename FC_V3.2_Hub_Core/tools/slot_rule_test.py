"""Test of slot_rule.py, the router's rule for a via beside a milled slot, on the slots of a routed board.

KiCad python: slot_rule_test.py <routed board.kicad_pcb>
The board is read and changed in memory only. The measure the rule is held against is the hole gate's own
(hole_gap_check.py: a slot as KiCad's line and width, the gap edge to edge), and the bound is the project file's.
One line per case; exit 1 when one fails. gates_test.py runs this on the tools as they stand and on copies with a fault.
  any slot      at every via site round each slot of the board, as it lies and turned 37, 53 and 90 degrees: another
                net's via is refused wherever the gate would read it under the bound, and no site the gate reads
                0.01 mm over the bound is refused
  own net       on a wide pad (a cell tab) the pad's net stands at every such site and land() names the pad; on a pad
                that is not wide (J12's shield pads) its own net is refused like any other
  wide          only a plated oval pad flashed on every copper layer whose land covers the whole zone: the same tab
                unplated, on the outer layers only, with its unused inner lands taken off, or with a 1 mm land is not
                wide, and its own net's via is refused; a round hole is not this table's
"""
import math
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hole_gap_check as H  # noqa: E402
import slot_rule  # noqa: E402

VIA_DR = 0.3      # the router's via drill (maze_route.VIA_DR)
OVER = 0.01       # mm over the bound at which the rule must let a site be
GRID = 0.043      # mm between test sites: on no multiple of the board's 0.025 mm grid or of slot_rule.STEP
RESULTS = []


def case(name, ok, detail=""):
    RESULTS.append(ok)
    print("%s  %s%s" % ("ok  " if ok else "FAIL", name, (": " + detail) if detail else ""))


def slot_of(pad):
    """(x1, y1, x2, y2, r) of the pad's hole by the gate's reading."""
    hole = pad.GetEffectiveHoleShape()
    g = hole.GetSeg()
    return tuple(pcbnew.ToMM(v) for v in (g.A.x, g.A.y, g.B.x, g.B.y)) + (pcbnew.ToMM(hole.GetWidth()) / 2,)


def sites(s, bound):
    """(x, y, gap) for every grid site whose 0.3 mm drill would lie within 3 * bound of the slot, edge to edge."""
    m = s[4] + VIA_DR / 2 + 3 * bound
    x0, x1, y0, y1 = min(s[0], s[2]) - m, max(s[0], s[2]) + m, min(s[1], s[3]) - m, max(s[1], s[3]) + m
    for i in range(int((x1 - x0) / GRID) + 1):
        for j in range(int((y1 - y0) / GRID) + 1):
            x, y = x0 + i * GRID, y0 + j * GRID
            gap = H.seg_dist((x, y, x, y), s) - s[4] - VIA_DR / 2
            if gap < 3 * bound:
                yield x, y, gap


def sweep(pad, bound, layers):
    """The rule for one pad alone against the gate's measure: (sites, under the bound, misses of another net, sites
    refused though clear, own-net sites under the bound that stand, of those the ones where land() names the pad, wide)."""
    t = slot_rule.Slots(VIA_DR / 2, bound, layers)
    t.add(pad, 1)
    wide = any(w for lst in t.cells.values() for *_, w in lst)
    n = under = missed = shut = own = named = 0
    for x, y, gap in sites(slot_of(pad), bound):
        n += 1
        if gap < bound - H.EPS:
            under += 1
            missed += t.via_ok(x, y, 2)
            own += t.via_ok(x, y, 1)
            named += t.land(x, y, 1) is pad
        elif gap >= bound + OVER:
            shut += not t.via_ok(x, y, 2) or not t.via_ok(x, y, 1)
    return n, under, missed, shut, own, named, wide


def main(argv):
    board = argv[1]
    bound = H.bound_of(board)
    b = pcbnew.LoadBoard(board)
    layers = list(b.GetEnabledLayers().CuStack())
    slots = [(f, p) for f in b.GetFootprints() for p in f.Pads() if 0 < p.GetDrillSize().x != p.GetDrillSize().y > 0]
    name = lambda f, p: "%s.%s" % (f.GetReference(), p.GetNumber())  # noqa: E731
    case("the board has slots to test, and %d copper layers" % len(layers), len(slots) >= 2 and len(layers) >= 4, "%d slots" % len(slots))

    tot = [0, 0, 0, 0]
    wides, narrows, bad = [], [], []
    for f, p in slots:
        n, under, missed, shut, own, named, wide = sweep(p, bound, layers)
        tot = [a + c for a, c in zip(tot, (n, under, missed, shut))]
        (wides if wide else narrows).append(name(f, p))
        if (own, named) != ((under, under) if wide else (0, 0)):
            bad.append("%s %s: %d of %d own-net sites stand, land() names the pad at %d" % (name(f, p), "wide" if wide else "not wide", own, under, named))
    case("any slot: another net's via is refused at every site the gate reads under %.3f mm" % bound, tot[1] > 1000 and tot[2] == 0,
         "%d slots, %d sites, %d under the bound, %d stand" % (len(slots), tot[0], tot[1], tot[2]))
    case("any slot: no site the gate reads %.2f mm over the bound is refused" % OVER, tot[3] == 0, "%d refused" % tot[3])
    case("own net: stands on a wide pad at every site under the bound and land() names the pad; refused on a pad that is not wide", not bad and wides and narrows,
         "; ".join(bad) or "wide %s; not wide %s" % (" ".join(sorted(wides)), " ".join(sorted(narrows))))
    case("wide: the cell tabs are, J12's shield pads are not", wides and all(w.startswith("BT") for w in wides) and any(w.startswith("J12.") for w in narrows),
         "wide %s" % " ".join(sorted(wides)))

    f, tab = next((f, p) for f, p in slots if name(f, p) in wides)
    f2, thin = next((f, p) for f, p in slots if name(f, p) not in wides)
    for pad, ref in ((tab, name(f, tab)), (thin, name(f2, thin))):
        was = pad.GetOrientation()
        for deg in (37, 53, 90):
            pad.SetOrientation(was + pcbnew.EDA_ANGLE(deg, pcbnew.DEGREES_T))
            n, under, missed, shut, own, named, wide = sweep(pad, bound, layers)
            want = (under, under) if wide else (0, 0)
            case("any slot: %s turned %d degrees, another net refused under the bound, no clear site refused, its own net %s" % (ref, deg, "stands on the land" if wide else "refused"),
                 under > 100 and missed == 0 and shut == 0 and (own, named) == want and wide == (pad is tab),
                 "%d sites, %d under, %d stand, %d clear refused, own %d" % (n, under, missed, shut, own))
        pad.SetOrientation(was)

    def own_stands(pad):
        n, under, missed, shut, own, named, wide = sweep(pad, bound, layers)
        return "wide %s, own net stands at %d of %d, another net at %d" % (wide, own, under, missed), wide, own, missed

    def changed(what, pad, change, undo, said_more=lambda: ""):
        """The pad is wide as it stands; changed it is not, and its own net's via is refused; put back it is wide again."""
        _, wide0, own0, _ = own_stands(pad)
        change()
        said, wide, own, missed = own_stands(pad)
        said += said_more()
        undo()
        _, wide1, own1, _ = own_stands(pad)
        case("wide: %s is not wide, and its own net's via is refused (wide before and when put back)" % what,
             wide0 and own0 > 100 and not wide and own == 0 and missed == 0 and wide1 and own1 == own0, said)

    changed("the tab unplated", tab, lambda: tab.SetAttribute(pcbnew.PAD_ATTRIB_NPTH), lambda: tab.SetAttribute(pcbnew.PAD_ATTRIB_PTH))
    ls = pcbnew.LSET(tab.GetLayerSet())
    outer = pcbnew.LSET()
    for L in list(ls.Seq()):
        if L not in layers[1:-1]:
            outer.AddLayer(L)
    changed("the tab on the outer copper layers only (AA1)", tab, lambda: tab.SetLayerSet(outer), lambda: tab.SetLayerSet(ls),
            lambda: "; on %d copper layers" % sum(tab.IsOnLayer(L) for L in layers))

    def lands_off(on):
        tab.SetRemoveUnconnected(on)
        b.BuildConnectivity()
    changed("the tab with its unused lands taken off (AA1)", tab, lambda: lands_off(True), lambda: lands_off(False),
            lambda: "; flashed on %d of %d copper layers" % (sum(tab.FlashLayer(L) for L in layers), len(layers)))
    sx, sy = tab.GetSize(layers[0]).x, tab.GetSize(layers[0]).y
    thin_land = pcbnew.VECTOR2I(sx if sx >= sy else pcbnew.FromMM(1.0), pcbnew.FromMM(1.0) if sx >= sy else sy)

    def resize(v):
        for L in layers:
            tab.SetSize(L, v)
    changed("the tab with a land 1 mm across (0.2 mm round the slot)", tab, lambda: resize(thin_land), lambda: resize(pcbnew.VECTOR2I(sx, sy)))

    t = slot_rule.Slots(VIA_DR / 2, bound, layers)
    rounds = 0
    for g in b.GetFootprints():
        for p in g.Pads():
            d = p.GetDrillSize()
            if d.x == 0 or d.x == d.y:
                rounds += 1
                t.add(p, 1)
    case("a round hole and a pad with no hole are not this table's", rounds > 100 and not t.cells, "%d pads, %d squares" % (rounds, len(t.cells)))

    # the whole board's table, as the router fills it: land()'s three answers
    t = slot_rule.Slots(VIA_DR / 2, bound, layers)
    code = {}
    for g in b.GetFootprints():
        for p in g.Pads():
            if p.GetDrillSize().x > 0:
                t.add(p, code.setdefault(p.GetNetname(), len(code) + 1))
    s = slot_of(tab)
    ux, uy = (s[2] - s[0]) / math.dist(s[:2], s[2:4]), (s[3] - s[1]) / math.dist(s[:2], s[2:4])
    x, y = (s[0] + s[2]) / 2 - uy * 0.5, (s[1] + s[3]) / 2 + ux * 0.5      # beside the slot's middle, drill edge 0.05 mm from it
    own, other = code[tab.GetNetname()], code[thin.GetNetname()]
    every = [slot_of(p) for g, p in slots]
    case("land: that site is under the bound from the tab's slot and from no other", sum(H.seg_dist((x, y, x, y), o) - o[4] - VIA_DR / 2 < bound for o in every) == 1)
    got = t.land(x, y, own)      # another python object for the same pad: the table was filled from a second walk of the footprints
    case("land: the tab's own net beside its slot is given the pad and the site stands", got is not None and got.m_Uuid == tab.m_Uuid and t.via_ok(x, y, own), "(%.3f, %.3f)" % (x, y))
    case("land: another net there is given nothing and refused", own != other and t.land(x, y, other) is None and not t.via_ok(x, y, other))
    s = slot_of(thin)
    ux, uy = (s[2] - s[0]) / math.dist(s[:2], s[2:4]), (s[3] - s[1]) / math.dist(s[:2], s[2:4])
    x, y = s[2] + ux * 0.4 - uy * 0.2, s[3] + uy * 0.4 + ux * 0.2
    case("land: the net of a pad that is not wide, beside its own slot, is given nothing and refused", t.land(x, y, other) is None and not t.via_ok(x, y, other), "(%.3f, %.3f)" % (x, y))
    x, y = next((x, y) for k in range(1, 200) for x, y in ((s[2] + 0.5 * k, s[3]),) if all(H.seg_dist((x, y, x, y), o) - o[4] - VIA_DR / 2 >= 1.0 for o in every))
    case("land: a site 1 mm clear of every slot stands and is no land", t.via_ok(x, y, other) and t.via_ok(x, y, own) and t.land(x, y, own) is None, "(%.3f, %.3f)" % (x, y))

    print("slot_rule_test: %d cases, %d failed" % (len(RESULTS), RESULTS.count(False)))
    return 1 if False in RESULTS else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
