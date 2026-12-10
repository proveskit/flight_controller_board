"""retry.py: what the loop of f9joint.py does with a link that a gate refused (run s10a; item J3 of the open-links study, routing/stage6/scope3).

A link is taken by judged() alone: a way is laid, the gates judge the plan as it then stands, and the link stays only when they name nothing.
After a refusal the way is off again; the caller may bar the place the gate named and search once more, and the new way is judged like the
first. No path through judged() keeps a way the gates refused.

Until run s10a a link the plane slot gate refused came off and stayed open. slot_of() reads the place from the gate's own FAIL line and
slot_bars() gives the bars for the next search:
  the line across the slot is the link's own      the slot stands and the line went over it: that layer is shut to lines in the slot's box
  another net's line across, or a size bound      the link's vias made or grew the cut: they are barred from where they stood, as for an L5
                                                  leg cut (via_bars(): a disc round each via, a wider disc, and last the box itself)
A FAIL line that names no slot's box (a named entry that gives more than the board holds) gives no bar, and the link stays open as before.
So does a row over its length bound: its box is the whole row's, 6.5 mm long or more, and the last bar of via_bars() would shut that box to
vias for the rest of the plan (tried in run s10a, plans jn and jt: FACE3_ENABLE's row refusal ended with (153.2..157.1, 169.8..172.7) barred and
the plan took another course). The study's patch did not retry a row either.
"""
import re

LAYER = {"F.Cu": 0, "L3": 1, "B.Cu": 2}      # the slot gate's names of the signal layers (plane_slot_check.ADJ) -> the planner's layer index
_SLOT = re.compile(r"^FAIL L\d slot \(([0-9.]+)\.\.([0-9.]+), ([0-9.]+)\.\.([0-9.]+)\) \[[^\]]*\]: (.*)$")
_LINE = re.compile(r"^(\S+) (\S+) [0-9.]+ mm track \(")


def slot_of(line):
    """A FAIL line of plane_slot_check.py -> (the slot's box (x0, x1, y0, y1), the line across it as (layer index, net) or None when the line
    names a size alone). None when the line names no one slot's box (a row of cuts, an entry that gives more than the board holds, another gate)."""
    m = _SLOT.match(line)
    if not m: return None
    c = _LINE.match(m.group(5))
    return tuple(float(v) for v in m.group(1, 2, 3, 4)), ((LAYER.get(c.group(1)), c.group(2)) if c else None)


def via_bars(boxes, vias, k, discs, reach, have=()):
    """The k-th bars for a link whose vias cut a plane at boxes ((x0, x1, y0, y1), as the gates print them). vias: the vias the link set.
    While k is under len(discs), each of those vias within reach of a box is barred by a disc of discs[k] mm; after that, or when no via
    stands there, the boxes themselves are. Returns the bars that are not in have: ("disc", x, y, r) or ("box", x0, x1, y0, y1)."""
    new = []
    if k < len(discs):
        new = [("disc", x, y, discs[k]) for x, y in sorted(vias) if any(x0 - reach <= x <= x1 + reach and y0 - reach <= y <= y1 + reach for x0, x1, y0, y1 in boxes)]
    if not new: new = [("box",) + tuple(q) for q in boxes]
    return [q for q in new if q not in have]


def slot_bars(slot, net, vias, k, discs, reach, have=()):
    """The k-th bars for a link of net that the slot gate refused at slot (slot_of()): ("trk", layer index, x0, x1, y0, y1) when the line
    across is the link's own, else via_bars() of the slot's box."""
    box, cross = slot
    if cross and cross[1] == net:
        q = ("trk", cross[0]) + box
        return [] if cross[0] is None or q in have else [q]
    return via_bars([box], vias, k, discs, reach, have)


def on(env):
    """The slot retry is on unless S7_SLOTRETRY is "0" (f9joint.py reads its setting here and nowhere else)."""
    return env.get("S7_SLOTRETRY", "1") != "0"


_BOX = re.compile(r"at \(([0-9.]+)\.\.([0-9.]+), ([0-9.]+)\.\.([0-9.]+)\)")
_ESC = re.compile(r"^FAIL pin \d+ \S+: the via at \(([0-9.]+), ([0-9.]+)\) ")
FAN_BAR = 0.7      # half the side of the box barred round an MCU escape: with an antipad's reach (0.6 mm) round it, every via within 1.30 mm of the escape


def place(gate, lines, slot_on):
    """What the loop may bar after a plane gate refused a link: (boxes, slot). gate: "leg", "slots", "whole" or "fanout" (planes.Planes.check());
    lines: that gate's FAIL lines. A leg cut: its boxes. A slot: slot_of() of the first line when slot_on, else nothing. An MCU escape the link's
    via merged with (run s10b): a box round each escape named. A pour split: nothing (the link stays open)."""
    if gate == "leg": return sorted({tuple(float(v) for v in m) for t in lines for m in _BOX.findall(t)}), None
    if gate == "slots":
        slot = slot_of(lines[0]) if slot_on else None
        return ([slot[0]] if slot else []), slot
    if gate == "fanout":
        return sorted({(x - FAN_BAR, x + FAN_BAR, y - FAN_BAR, y + FAN_BAR) for x, y in ((float(m.group(1)), float(m.group(2))) for m in map(_ESC.match, lines) if m)}), None
    return [], None


def bars(why, net, vias, again, tries, discs, reach, have=()):
    """The bars for the next search after the gates refused a link of net (f9joint.py's refuse()). why: the loop's reason (text, pads, boxes,
    slot) as place() gave its last two; vias: the vias the refused way set; again: how many refusals came before at this price. No boxes, or
    tries used up: none."""
    if not why[2] or again >= tries: return []
    return slot_bars(why[3], net, vias, again, discs, reach, have) if why[3] else via_bars(why[2], vias, again, discs, reach, have)


def judged(lay, judge, refuse, tries):
    """One link at one price. lay() lays a way and says whether it did (when it did not, it leaves the plan as it was). judge() gives None when
    the gates pass the plan as it stands, else their reason. refuse(why, again) takes the way off again, may bar what the gate named, and
    says whether another search is worth it. At most 1 + tries ways are laid. True only when the gates passed the way that stands."""
    for again in range(1 + tries):
        if not lay(): return False
        why = judge()
        if why is None: return True
        if not refuse(why, again): return False
    return False
