"""Turn the owner's hand sketch of the I2C tracks into drawn recipe copper (tools/recipes_sketch.py).

WHAT "ROUGH" MAY MEAN, for the person sketching. Draw in the sketch copy only, with KiCad's interactive router in its
45-degree mode, on any grid. Draw tracks and vias on the I2C nets (the net class "I2C") on F.Cu, L3_SIG or B.Cu, at
the sizes the net class gives: 0.2 mm tracks and 0.6 / 0.3 mm vias (0.15 mm tracks and 0.5 / 0.2 mm vias only wholly
inside the MCU's courtyard, U18). Every track end must land where KiCad's snapping puts it: on a pad of the net (its
centre is best; anywhere in the pad is taken and noted), on the centre of a via of the net, on the end of another
track of the net, or on the centre line of one. A net may be left part done: the pads that stay open are listed and
left for the router or a later sketch. Do not move, delete or edit anything that was on the board already (it is
locked), and draw no arcs. Nothing is repaired for you: a segment that is not horizontal, vertical or at 45 degrees,
a wrong width or via size, another layer, an end that stops short of its target (even by 0.01 mm), copper too close
to other copper, copper in a keep-out, copper on a net that is not I2C and any change to locked copper are each
listed with the net, the layer, the coordinates and the measure, and the import fails until the sketch is corrected.
The one repair on offer is --snap: an end that is under 0.01 mm and under 0.5 degrees off line is moved onto the
line, and every such move is listed. Sharp and right-angled corners are imported as drawn and listed, because the
build's angle gate (routing_debt.py) fails on them: chamfer them at 45 degrees. Positions are compared to 0.001 mm.

KiCad python: sketch_import.py <sketch.kicad_pcb> <base.kicad_pcb> [--emit tools/recipes_sketch.py] [--report FILE]
                               [--snap] [--allow-other-nets] [--allow-dangling] [--emit-partial] [--no-gates]
                               [--work DIR] [--jobs N]
              sketch_import.py --selftest <board.kicad_pcb> [--work DIR]
The base is the board the sketch copy was made from (make_sketch.py; sketch_base.json names it). Steps:
  1 drawn    tracks and vias of the sketch that the base does not hold (net, layer, geometry, size, to TOL). A base
             track, via, footprint or zone outline that is missing or changed in the sketch is an error. A base track
             that KiCad cut in two where a new track joins it is the same copper and is a note.
  2 nets     only the I2C nets are imported (I2C_NET, the pattern of make_sketch.py). Copper drawn on another net is
             listed as not imported and is an error unless --allow-other-nets.
  3 checks   direction, arcs, width, via size, layer, dangling ends (--allow-dangling makes them notes: a stub left
             for the router), DRC of the sketch (kicad-cli, zones refilled on a copy: every violation that names a
             drawn item), U13's courtyard on F.Cu, and the gates crystal_keepout_check.py, plane_slot_check.py,
             l5_leg_check.py and rf_feed_check.py run on the sketch and on the base: a FAIL or WARN line the base
             does not print is the sketch's. Per I2C net: whole or the groups of pads that stay apart, and the most
             vias between two parts (notes).
  4 emit     with --emit and no error: the recipe module, each item in the frame of a part of its net, with the
             places of the parts the copper touches (PLACED). route_recipes.py --sketch lays it, locked, after the
             mcubus stage (route.sh) and stops when one of those parts stands elsewhere. --emit-partial writes the
             items that have no error of their own while others fail (the exit code stays 1). With --snap the recipe
             holds the snapped points; DRC and the gates read the sketch as drawn (at most 0.01 mm apart).
Exit 0: nothing drawn, or everything drawn was imported with no error. Exit 1: any ERROR line.
--selftest draws known cases on free copper of a copy of the board, imports them and lays the recipe on a second
copy with route_recipes.py --sketch: each bad case must be reported and the good items must come back to 0.001 mm.
"""
import collections
import concurrent.futures
import dataclasses
import datetime
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import recipes as R  # noqa: E402
import tiles as T  # noqa: E402
from tilelib import rot  # noqa: E402

KICAD_CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
I2C_NET = re.compile(r"(SCL|SDA)|MUX_RESET")      # make_sketch.py puts these nets in the class "I2C"
TOL = 0.001              # mm: two positions are the same
WIDTH = 0.2
VIA = (0.6, 0.3)         # route_recipes.py VIA_D, VIA_DR
ESC_WIDTH = 0.15         # FC_V3.2_Hub_Core.kicad_dru, rule "MCU escape under U18"
ESC_VIA = R.MCU_VIA
ESC_PART = dict(t["rule_area"] for t in T.TILES if t.get("rule_area"))["mcu_escape"]
LAYER = {pcbnew.F_Cu: "F", pcbnew.In2_Cu: "L3", pcbnew.B_Cu: "B"}      # the names route_recipes.py lays
ANGLE_MAX, SNAP_MAX = 0.5, 0.01      # degrees and mm an end may be off line and still be snapped
NEAR = 0.3               # a dangling end this close to something of its net "missed" it
NOGO_F = "U13"           # maze_route.N_NOGO: nothing on F.Cu under the radio module but its own nets
GATES = ("crystal_keepout_check.py", "plane_slot_check.py", "l5_leg_check.py", "rf_feed_check.py")
# DRC types that are an error on a drawn item at any severity (drc_gate.COPPER and the size rules); others are notes
DRC_ERROR = ("clearance", "hole_clearance", "shorting_items", "tracks_crossing", "copper_edge_clearance", "hole_to_hole", "annular_width",
             "via_diameter", "track_width", "drill_out_of_range", "items_not_allowed")
mm = pcbnew.ToMM


@dataclasses.dataclass(eq=False)
class Item:
    """One track, arc or via; positions in nm as KiCad holds them."""
    kind: str            # "trk", "arc" or "via"
    net: str
    layer: int
    a: tuple
    b: tuple
    w: int
    drill: int
    uuid: str
    through: bool = True

    def key(self):
        return self.kind, self.net, self.layer, tuple(sorted((self.a, self.b))), self.w, self.drill


def P(q):
    return f"({q[0] / 1e6:.3f}, {q[1] / 1e6:.3f})"


def dist(p, q):
    return math.hypot(p[0] - q[0], p[1] - q[1]) / 1e6


def pseg(q, a, b):
    """Distance in mm from q to the segment a-b, and where along it (0 to 1)."""
    vx, vy = b[0] - a[0], b[1] - a[1]
    L2 = vx * vx + vy * vy
    u = 0.0 if not L2 else max(0.0, min(1.0, ((q[0] - a[0]) * vx + (q[1] - a[1]) * vy) / L2))
    return dist(q, (a[0] + u * vx, a[1] + u * vy)), u


def load(path):
    b = pcbnew.LoadBoard(path)
    items = []
    for t in b.GetTracks():
        c, u = t.GetClass(), t.m_Uuid.AsString()
        if c == "PCB_VIA":
            p = (t.GetPosition().x, t.GetPosition().y)
            items.append(Item("via", t.GetNetname(), pcbnew.F_Cu, p, p, t.GetWidth(pcbnew.F_Cu), t.GetDrill(), u, t.GetViaType() == pcbnew.VIATYPE_THROUGH))
        else:
            items.append(Item("arc" if c == "PCB_ARC" else "trk", t.GetNetname(), t.GetLayer(), (t.GetStart().x, t.GetStart().y),
                              (t.GetEnd().x, t.GetEnd().y), t.GetWidth(), 0, u))
    return b, items


def parts(b):
    return {f.GetReference(): (f.GetPosition().x, f.GetPosition().y, round(f.GetOrientationDegrees(), 3), f.IsFlipped()) for f in b.GetFootprints()}


def zones(b):
    def one(z):
        bb = z.Outline().BBox()
        return (z.GetZoneName(), z.GetNetname(), tuple(z.GetLayerSet().CuStack()), z.GetIsRuleArea(), bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom(), z.Outline().FullPointCount())
    return collections.Counter(one(z) for z in b.Zones())


def same(m, d):
    if (m.kind, m.net, m.layer, m.drill) != (d.kind, d.net, d.layer, d.drill) or abs(m.w - d.w) > TOL * 1e6:
        return False
    return max(dist(m.a, d.a), dist(m.b, d.b)) <= TOL or max(dist(m.a, d.b), dist(m.b, d.a)) <= TOL


def diff(base, sketch):
    """(drawn: sketch items the base does not hold, missing: base items the sketch does not hold)."""
    left = collections.defaultdict(list)
    for it in base:
        left[it.key()].append(it)
    drawn = [it for it in sketch if not (left.get(it.key()) and left[it.key()].pop())]
    missing = [it for v in left.values() for it in v]
    for m in list(missing):
        d = next((d for d in drawn if same(m, d)), None)
        if d:
            missing.remove(m)
            drawn.remove(d)
    return drawn, missing


def split_of(m, drawn):
    """The drawn tracks that are base track m cut in pieces (KiCad cuts a track where a new one joins it), or None."""
    if m.kind != "trk":
        return None
    on = [d for d in drawn if d.kind == "trk" and (d.net, d.layer, d.w) == (m.net, m.layer, m.w) and pseg(d.a, m.a, m.b)[0] <= TOL and pseg(d.b, m.a, m.b)[0] <= TOL]
    spans = sorted(tuple(sorted((pseg(d.a, m.a, m.b)[1], pseg(d.b, m.a, m.b)[1]))) for d in on)
    eps = TOL / max(dist(m.a, m.b), TOL)
    at = 0.0
    for lo, hi in spans:
        if abs(lo - at) > eps:
            return None
        at = hi
    return on if len(on) > 1 and abs(at - 1.0) <= eps else None


def off_line(a, b):
    """('ok' | 'snap' | 'off', degrees off the nearest of H, V, 45, mm an end is off that line)."""
    dx, dy = abs(b[0] - a[0]) / 1e6, abs(b[1] - a[1]) / 1e6
    drift = min(dx, dy, abs(dx - dy))
    ang = math.degrees(math.atan2(dy, dx)) % 45
    dev = min(ang, 45 - ang)
    return ("ok" if drift <= TOL else "snap" if drift <= SNAP_MAX and dev <= ANGLE_MAX else "off"), dev, drift


class Net:
    """The copper of one net on the sketch board: what a track end may land on, and how the pads hang together."""

    def __init__(self, b, name, items):
        self.name = name
        self.pads = [(p, f.GetReference(), p.GetNumber(), (p.GetPosition().x, p.GetPosition().y)) for f in b.GetFootprints() for p in f.Pads() if p.GetNetname() == name and p.GetNumber()]
        self.trk = [i for i in items if i.net == name and i.kind in ("trk", "arc")]
        self.via = [i for i in items if i.net == name and i.kind == "via"]

    def pad_at(self, q, layer=None):
        v = pcbnew.VECTOR2I(int(q[0]), int(q[1]))
        return [x for x in self.pads if (layer is None or x[0].IsOnLayer(layer)) and x[0].HitTest(v)]

    def landing(self, t, q):
        """(what the end q of track t lands on or None, nearest thing of the net and its distance)."""
        pads = self.pad_at(q, t.layer)
        if pads:
            off = dist(q, pads[0][3])
            return f"pad {pads[0][1]}.{pads[0][2]}" + (f", {off:.3f} mm off its centre" if off > TOL else ""), None
        near = [(dist(q, v.a), f"the via at {P(v.a)}") for v in self.via]
        near += [(dist(q, x[3]), f"the centre of pad {x[1]}.{x[2]}") for x in self.pads if x[0].IsOnLayer(t.layer)]
        for o in self.trk:
            if o is not t and o.layer == t.layer:
                d, u = pseg(q, o.a, o.b)
                near.append((d, f"the track {P(o.a)}-{P(o.b)}" if 0 < u < 1 else f"the track end at {P(o.a if u == 0 else o.b)}"))
        best = min(near, default=None)
        return (best[1] if best and best[0] <= TOL else None), best

    def graph(self):
        """Adjacency over pads, tracks and vias that touch: [(kind, object)], {index: set of indexes}."""
        nodes = [("pad", x) for x in self.pads] + [("trk", t) for t in self.trk] + [("via", v) for v in self.via]
        adj = collections.defaultdict(set)

        def touch(i, j):
            (ki, x), (kj, y) = nodes[i], nodes[j]
            if ki == "pad" and kj == "pad":
                return False
            if ki == "pad":
                ends = [y.a] if kj == "via" else [y.a, y.b]
                return any((kj == "via" or x[0].IsOnLayer(y.layer)) and x[0].HitTest(pcbnew.VECTOR2I(int(q[0]), int(q[1]))) for q in ends)
            if ki == "trk" and kj == "trk":
                return x.layer == y.layer and (min(pseg(x.a, y.a, y.b)[0], pseg(x.b, y.a, y.b)[0]) <= mm(y.w) / 2 or min(pseg(y.a, x.a, x.b)[0], pseg(y.b, x.a, x.b)[0]) <= mm(x.w) / 2)
            if ki == "trk":
                return min(dist(x.a, y.a), dist(x.b, y.a)) <= mm(y.w) / 2
            return dist(x.a, y.a) <= TOL
        for i in range(len(nodes)):
            for j in range(i + 1, len(nodes)):
                if touch(i, j):
                    adj[i].add(j)
                    adj[j].add(i)
        return nodes, adj

    def summary(self):
        """(groups of pad names that hang together, most vias between pads of two parts, that pair)."""
        nodes, adj = self.graph()
        n_pad = len(self.pads)
        name = [f"{x[1]}.{x[2]}" for x in self.pads]
        seen, groups, worst = {}, [], (0, None)
        for s in range(n_pad):
            cost = {s: 0}
            dq = collections.deque([s])
            while dq:      # fewest vias from pad s: a step onto a via costs one
                i = dq.popleft()
                for j in adj[i]:
                    c = cost[i] + (nodes[j][0] == "via")
                    if c < cost.get(j, 1e9):
                        cost[j] = c
                        (dq.append if nodes[j][0] == "via" else dq.appendleft)(j)
            for e in range(s + 1, n_pad):
                if e in cost and self.pads[e][1] != self.pads[s][1] and cost[e] > worst[0]:
                    worst = (cost[e], f"{name[s]} to {name[e]}")
            if s not in seen:
                grp = sorted(i for i in cost if i < n_pad)
                seen.update((i, len(groups)) for i in grp)
                groups.append([name[i] for i in grp])
        return groups, worst


def drc(work, stem):
    """Refill the zones of work/<stem>.kicad_pcb, save it, and return its DRC violations."""
    out = os.path.join(work, stem + "_drc.json")
    r = subprocess.run([KICAD_CLI, "pcb", "drc", "--severity-all", "--all-track-errors", "--refill-zones", "--save-board", "--format", "json", "-o", out,
                        os.path.join(work, stem + ".kicad_pcb")], capture_output=True, text=True)
    if r.returncode or not os.path.exists(out):
        raise RuntimeError(f"kicad-cli DRC failed on {stem}: {(r.stderr or r.stdout).strip()[-300:]}")
    with open(out) as f:
        return json.load(f)["violations"]


def gate(script, board):
    r = subprocess.run([sys.executable, os.path.join(HERE, script), board], capture_output=True, text=True)
    return r.returncode, [x for x in r.stdout.splitlines() if x.startswith(("FAIL", "WARN"))]


def copy_board(src, work, stem):
    for ext in ("kicad_pcb", "kicad_pro", "kicad_dru"):
        s = src[:-len("kicad_pcb")] + ext
        if os.path.exists(s):
            shutil.copyfile(s, os.path.join(work, f"{stem}.{ext}"))
    return os.path.join(work, stem + ".kicad_pcb")


def run(sketch, base, emit=None, report=None, snap=False, allow_other=False, allow_dangling=False, partial=False, gates=True, work=None, jobs=2):
    """Import the sketch. Returns (exit code, report lines, findings [(level, code, text)], items in the recipe)."""
    sb, s_items = load(sketch)
    bb, b_items = load(base)
    lname = sb.GetLayerName
    found, bad_items = [], set()

    def say(level, code, text, *items):
        found.append((level, code, text))
        if level == "ERROR":
            bad_items.update(id(i) for i in items)

    def where(it):
        size = f"{mm(it.w):.3f} / {mm(it.drill):.3f} mm" if it.kind == "via" else f"{mm(it.w):.3f} mm"
        return f"{it.net} {'via' if it.kind == 'via' else lname(it.layer)} {P(it.a)}{'' if it.kind == 'via' else '-' + P(it.b)} {size}"

    # 1: what was drawn, and what of the base is gone
    drawn, missing = diff(b_items, s_items)
    for m in list(missing):
        pieces = split_of(m, drawn)
        if pieces:
            missing.remove(m)
            drawn = [d for d in drawn if not any(d is p for p in pieces)]
            say("NOTE", "split", f"base track {where(m)} stands in {len(pieces)} pieces (KiCad cut it where a track joins): the same copper")
    for m in missing:
        cand = [d for d in drawn if (d.kind, d.net, d.layer, d.w, d.drill) == (m.kind, m.net, m.layer, m.w, m.drill)]
        d = min(cand, key=lambda d: min(dist(m.a, d.a) + dist(m.b, d.b), dist(m.a, d.b) + dist(m.b, d.a)), default=None)
        if d and min(dist(m.a, d.a) + dist(m.b, d.b), dist(m.a, d.b) + dist(m.b, d.a)) < 5.0:
            drawn.remove(d)
            say("ERROR", "locked", f"locked copper moved: {where(m)} now stands at {P(d.a)}{'' if d.kind == 'via' else '-' + P(d.b)}")
        else:
            say("ERROR", "locked", f"locked copper removed or changed: {where(m)} is not in the sketch")
    bp, sp = parts(bb), parts(sb)
    for ref in sorted(set(bp) | set(sp)):
        if bp.get(ref) != sp.get(ref):
            x, y = bp.get(ref), sp.get(ref)
            say("ERROR", "locked", f"part {ref}: " + ("removed" if y is None else "added" if x is None else f"moved from {P(x)} turned {x[2]:g} to {P(y)} turned {y[2]:g}" + (", other side" if x[3] != y[3] else "")))
    bz, sz = zones(bb), zones(sb)
    for z in sorted((bz - sz) + (sz - bz), key=str):
        say("ERROR", "locked", f"zone '{z[0]}' on {z[1] or 'no net'} ({', '.join(lname(x) for x in z[2])}): its outline was {'changed or removed' if z in bz - sz else 'changed or added'}")
    # 2: the I2C nets only
    keep = [d for d in drawn if I2C_NET.search(d.net)]
    for d in drawn:
        if not I2C_NET.search(d.net):
            say("NOTE" if allow_other else "ERROR", "other-net", f"not imported, {'no net' if not d.net else 'not an I2C net'}: {where(d)}")
    lines = [f"sketch import: {os.path.basename(sketch)} against {os.path.basename(base)}"]
    try:      # make_sketch.py leaves the name of the board it copied beside the sketch
        with open(os.path.join(os.path.dirname(os.path.abspath(sketch)), "sketch_base.json")) as f:
            named = os.path.join(json.load(f)["source"], "FC_V3.2_Hub_Core.kicad_pcb")
        if os.path.exists(named) and not os.path.samefile(named, base):
            lines.append(f"NOTE base: sketch_base.json names {named} as the board the sketch was copied from; this import compares against {base}")
    except (OSError, ValueError, KeyError):
        pass
    if not drawn and not found:
        lines.append("sketch import: nothing drawn" + (f"; {emit} left as it is" if emit else ""))
        return finish(0, lines, found, [], report)
    # 3: checks on the drawn I2C copper
    nets = {n: Net(sb, n, s_items) for n in sorted({str(k) for k in sb.GetNetsByName().keys() if I2C_NET.search(str(k))})}
    esc = sb.FindFootprintByReference(ESC_PART).GetCourtyard(pcbnew.F_CrtYd).BBox()
    nogo = sb.FindFootprintByReference(NOGO_F)
    nogo_box = nogo.GetCourtyard(pcbnew.F_CrtYd).BBox() if nogo else None

    def inside(box, q, r):
        return box.GetLeft() + r <= q[0] <= box.GetRight() - r and box.GetTop() + r <= q[1] <= box.GetBottom() - r

    for d in keep:
        if d.kind == "arc":
            say("ERROR", "arc", f"arc, not accepted (draw straight segments): {where(d)}", d)
            continue
        in_esc = inside(esc, d.a, d.w / 2) and inside(esc, d.b, d.w / 2)
        if d.kind == "via":
            size = (round(mm(d.w), 4), round(mm(d.drill), 4))
            if not d.through:
                say("ERROR", "via", f"blind or buried via, not accepted: {where(d)}", d)
            elif size != VIA and not (size == ESC_VIA and in_esc):
                say("ERROR", "via", f"via size {size[0]} / {size[1]} mm, wants {VIA[0]} / {VIA[1]}" + (f" ({ESC_VIA[0]} / {ESC_VIA[1]} only wholly inside {ESC_PART}'s courtyard)" if size == ESC_VIA else "") + f": {where(d)}", d)
        else:
            w = round(mm(d.w), 4)
            if d.layer not in LAYER:
                say("ERROR", "layer", f"layer {lname(d.layer)}, wants {', '.join(lname(x) for x in LAYER)}: {where(d)}", d)
            if w != WIDTH and not (w == ESC_WIDTH and in_esc):
                say("ERROR", "width", f"width {w} mm, wants {WIDTH}" + (f" ({ESC_WIDTH} only wholly inside the mcu_escape area on {ESC_PART}'s courtyard)" if w == ESC_WIDTH else "") + f": {where(d)}", d)
        if nogo_box and (d.kind == "via" or d.layer == pcbnew.F_Cu) and not any(x[1] == NOGO_F for x in nets[d.net].pads):
            n = max(1, int(dist(d.a, d.b) / 0.05))
            if any(not (q[0] < nogo_box.GetLeft() - d.w / 2 or q[0] > nogo_box.GetRight() + d.w / 2 or q[1] < nogo_box.GetTop() - d.w / 2 or q[1] > nogo_box.GetBottom() + d.w / 2)
                   for q in ((d.a[0] + (d.b[0] - d.a[0]) * k / n, d.a[1] + (d.b[1] - d.a[1]) * k / n) for k in range(n + 1))):
                say("ERROR", "keep-out", f"on F.Cu inside {NOGO_F}'s courtyard (nothing under the radio module but its own nets): {where(d)}", d)
    trks = [d for d in keep if d.kind == "trk"]
    base_ids = {id(i) for i in s_items} - {id(i) for i in drawn}

    def fixed(q, net):
        """A point --snap may not move: in a pad, on base copper, or on the centre line of another track."""
        n = nets[net]
        if n.pad_at(q):
            return True
        for o in n.via + n.trk:
            on_end = min(dist(q, o.a), dist(q, o.b)) <= TOL
            if (id(o) in base_ids and (on_end or (o.kind != "via" and pseg(q, o.a, o.b)[0] <= TOL))) or (o.kind != "via" and not on_end and pseg(q, o.a, o.b)[0] <= TOL):
                return True
        return False

    moved = {}      # (net, drawn point) -> snapped point

    def cur(net, q):
        return moved.get((net, q), q)

    for _ in range(8 if snap else 0):
        again = False
        for t in trks:
            a, b = cur(t.net, t.a), cur(t.net, t.b)
            if off_line(a, b)[0] != "snap":
                continue
            src = t.b if not fixed(t.b, t.net) else t.a if not fixed(t.a, t.net) else None
            if src is None:
                continue
            p, r = (b, a) if src is t.b else (a, b)
            dx, dy = p[0] - r[0], p[1] - r[1]
            to = (p[0], r[1]) if abs(dy) <= min(abs(dx), abs(abs(dx) - abs(dy))) else (r[0], p[1]) if abs(dx) <= abs(abs(dx) - abs(dy)) else (p[0], r[1] + int(math.copysign(abs(dx), dy)))
            if dist(to, src) <= SNAP_MAX:
                moved[(t.net, src)] = to
                again = True
        if not again:
            break
    for (net, q), to in sorted(moved.items()):
        if to != q:
            say("NOTE", "snapped", f"{net} point {P(q)} moved to {P(to)} ({dist(q, to):.4f} mm), with every drawn track end and via on it")
    for t in trks:
        kind, dev, drift = off_line(cur(t.net, t.a), cur(t.net, t.b))
        if kind != "ok":
            why = ("within snap range: correct it, or import with --snap" if not snap else "cannot be snapped: both ends are on fixed copper, or the move is over the limit") if kind == "snap" else \
                f"over the limit of {ANGLE_MAX} degrees or {SNAP_MAX} mm: not H, V or 45 degrees"
            say("ERROR", "angle", f"segment {dev:.2f} degrees off H / V / 45, an end {drift:.4f} mm off line ({why}): {where(t)}", t)
        for q in (t.a, t.b):
            hit, near = nets[t.net].landing(t, q)
            if hit is None:
                miss = f": missed {near[1]} by {near[0]:.3f} mm" if near and near[0] < NEAR else ""
                say("NOTE" if allow_dangling else "ERROR", "dangling", f"track end at {P(q)} ends on nothing of its net{miss}: {where(t)}", t)
            elif "off its centre" in hit:
                say("NOTE", "pad-centre", f"track end at {P(q)} lands in {hit}: {where(t)}")
    # joints the house rule wants chamfered: the measure of routing_debt.py's angle gate, on joints a drawn track makes
    for name, n in nets.items():
        ends = collections.defaultdict(list)
        for t in n.trk:
            for p, q in ((t.a, t.b), (t.b, t.a)):
                ends[(t.layer, round(p[0], -3), round(p[1], -3))].append((q[0] - p[0], q[1] - p[1], t))
        for (layer, x, y), vs in sorted(ends.items()):
            if len(vs) < 2 or not any(v[2] in keep for v in vs) or n.pad_at((x, y), layer) or any(dist((x, y), v.a) <= mm(v.w) / 2 - 0.1 for v in n.via):
                continue
            for i in range(len(vs)):
                for j in range(i + 1, len(vs)):
                    u, v = vs[i], vs[j]
                    ang = math.degrees(math.acos(max(-1.0, min(1.0, (u[0] * v[0] + u[1] * v[1]) / (math.hypot(u[0], u[1]) * math.hypot(v[0], v[1]) + 1e-9)))))
                    if ang < (134.5 if len(vs) == 2 else 89.5):
                        say("NOTE", "joint", f"{name} {lname(layer)} joint at {P((x, y))}: inside angle {ang:.1f} degrees, the house rule wants 45-degree chamfers (135); routing_debt.py's angle gate fails the build on it")
    # DRC and the gates, on copies with the zones refilled
    by_uuid = {d.uuid: d for d in drawn}
    tmp = None if work else tempfile.mkdtemp(prefix="sketch_import.")
    work = work or tmp
    os.makedirs(work, exist_ok=True)
    try:
        s_copy, b_copy = copy_board(sketch, work, "sketch"), copy_board(base, work, "base")
        if not os.path.exists(os.path.join(work, "sketch.kicad_pro")):
            say("NOTE", "drc", "the sketch has no project file beside it: DRC ran on KiCad's default rules, not the board's")
        for v in drc(work, "sketch"):
            mine = [by_uuid[i["uuid"]] for i in v["items"] if i.get("uuid") in by_uuid]
            if mine:
                level = "ERROR" if v["type"] in DRC_ERROR or v["severity"] == "error" else "NOTE"
                things = "; ".join(f"{i['description']} at ({i['pos']['x']:.3f}, {i['pos']['y']:.3f})" for i in v["items"])
                say(level, "drc", f"DRC {v['type']} ({v['severity']}): {v['description']}: {things}", *[m for m in mine if I2C_NET.search(m.net)])
        if gates:
            drc(work, "base")
            with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as ex:
                res = {(g, brd): ex.submit(gate, g, brd) for g in GATES for brd in (s_copy, b_copy)}
            for g in GATES:
                (rc_s, out_s), (rc_b, out_b) = res[(g, s_copy)].result(), res[(g, b_copy)].result()
                new = [x for x in out_s if x not in out_b]
                for x in new:
                    say("ERROR" if x.startswith("FAIL") else "NOTE", "gate", f"{g} on the sketch, not on the base: {x}")
                if rc_s and not rc_b and not new:
                    say("ERROR", "gate", f"{g} fails on the sketch and passes on the base (no FAIL line to show: run it on {s_copy})")
        else:
            say("NOTE", "gate", "NOT CHECKED: the keep-out gates (" + ", ".join(GATES) + ") were not run (--no-gates)")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
    # per net: whole or not, and the vias between parts
    touched = {d.net for d in keep}
    for name, n in nets.items():
        groups, worst = n.summary()
        vias = f"at most {worst[0]} vias between two parts ({worst[1]})" if worst[1] else "no two parts joined"
        state = "whole" if len(groups) == 1 else f"{len(groups)} groups of pads stay apart: " + " | ".join(" ".join(g) for g in groups)
        if name in touched:
            say("NOTE", "net", f"{name}: {sum(1 for d in keep if d.net == name and d.kind != 'via')} tracks and {sum(1 for d in keep if d.net == name and d.kind == 'via')} vias drawn; {state}; {vias}")
        else:
            say("NOTE", "net", f"{name}: nothing drawn; {state}")
    # 4: the recipe
    errors = sum(1 for f in found if f[0] == "ERROR")
    good = [d for d in keep if id(d) not in bad_items and d.kind != "arc"]
    for level in ("ERROR", "NOTE"):
        lines += [f"{level} {code}: {text}" for lv, code, text in found if lv == level]
    wrote = "no recipe asked for (--emit)"
    recipe = []
    if emit and (not errors or partial):
        recipe = good
        text, emit_errors = recipe_text(sb, nets, good, cur, sketch, base)
        lines += [f"ERROR emit: {x}" for x in emit_errors]
        errors += len(emit_errors)
        if emit_errors:
            wrote, recipe = f"{emit} NOT written", []
        else:
            with open(emit, "w") as f:
                f.write(text)
            wrote = f"{emit} written with {len(good)} of {len(keep)} drawn I2C items" + (" (PARTIAL: the items with an error of their own are left out)" if errors else "")
    elif emit:
        wrote = f"{emit} NOT written: correct the errors and import again (or --emit-partial)"
    lines.append(f"sketch import: {len(drawn)} items drawn, {len(keep)} on {len(touched)} I2C nets ({sum(1 for d in keep if d.kind != 'via')} tracks, {sum(1 for d in keep if d.kind == 'via')} vias); "
                 f"{errors} errors, {sum(1 for f in found if f[0] == 'NOTE')} notes; {wrote}")
    return finish(1 if errors else 0, lines, found, [(d, cur(d.net, d.a), cur(d.net, d.b)) for d in recipe], report)


def finish(rc, lines, found, recipe, report):
    print("\n".join(lines))
    if report:
        with open(report, "w") as f:
            f.write("\n".join(lines) + "\n")
    return rc, lines, found, recipe


def recipe_text(b, nets, good, cur, sketch, base):
    """The generated module and the reasons it cannot be written."""
    fps = {f.GetReference(): f for f in b.GetFootprints()}
    bad, rows, placed = [], [], set()
    for name in sorted({d.net for d in good}):
        n = nets[name]
        mine = [d for d in good if d.net == name]
        pts = [q for d in mine for q in (cur(name, d.a), cur(name, d.b))]
        ok = [x for x in n.pads if "." not in x[1] and "." not in x[2] and "@" not in x[1] + x[2]]
        if not ok:
            bad.append(f"{name}: no pad to take the net and the frame from")
            continue
        _, ref, num, _ = min(ok, key=lambda x: (min(dist(x[3], q) for q in pts), x[1], x[2]))      # the pad nearest the drawn copper
        f = fps[ref]
        ox, oy, deg = f.GetPosition().x / 1e6, f.GetPosition().y / 1e6, int(round(f.GetOrientationDegrees())) % 360
        placed.add(ref)

        def local(q):
            x, y = rot(q[0] / 1e6 - ox, q[1] / 1e6 - oy, -deg)
            x, y = round(x, 4) + 0.0, round(y, 4) + 0.0
            back = rot(x, y, deg)
            if math.hypot(ox + back[0] - q[0] / 1e6, oy + back[1] - q[1] / 1e6) > TOL / 2:
                bad.append(f"{name}: {P(q)} does not come back from the frame of {ref} (turned {f.GetOrientationDegrees():g})")
            return x, y
        for d in sorted(mine, key=lambda d: (d.kind, d.layer, sorted((d.a, d.b)))):
            placed.update(x[1] for q in (d.a, d.b) for x in n.pad_at(q, None if d.kind == "via" else d.layer))
            if d.kind == "via":
                rows.append(f'    ("via", "{ref}.{num}", {local(cur(name, d.a))}, {mm(d.w):g}, {mm(d.drill):g}),')
            else:
                rows.append(f'    ("trk", "{ref}.{num}", [{local(cur(name, d.a))}, {local(cur(name, d.b))}], {mm(d.w):g}, "{LAYER[d.layer]}"),')
    with open(sketch, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    with open(base, "rb") as f:
        sha_b = hashlib.sha256(f.read()).hexdigest()
    head = ['"""GENERATED by tools/sketch_import.py from the owner\'s hand sketch of the I2C tracks. NEVER EDIT: change the sketch and re-import.',
            "", f"sketch   {os.path.basename(sketch)}", f"sha256   {sha}", f"base     {os.path.basename(base)} sha256 {sha_b}",
            f"imported {datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%MZ')}",
            f"holds    {sum(1 for d in good if d.kind != 'via')} tracks and {sum(1 for d in good if d.kind == 'via')} vias on {len({d.net for d in good})} nets", "",
            "Data only, laid and locked by route_recipes.py --sketch after the mcubus stage (route.sh). SKETCH: items in the form of",
            'recipes.py, ("trk", pad, [points], width, layer) and ("via", pad, point, land, hole): the net is that of the pad, the points',
            "are in the frame of the pad's part. PLACED: where the parts stood that the copper hangs on (x, y, degrees); the pass lays",
            'nothing and fails when one of them stands elsewhere, and the sketch is then to be redrawn on the new board.', '"""',
            f'SKETCH_SHA256 = "{sha}"', "PLACED = {"]
    for ref in sorted(placed):
        f = fps[ref]
        head.append(f'    "{ref}": ({f.GetPosition().x / 1e6:g}, {f.GetPosition().y / 1e6:g}, {f.GetOrientationDegrees():g}),')
    return "\n".join(head + ["}", "SKETCH = ["] + rows + ["]"]) + "\n", bad


def free_windows(b, n, w=5.0, h=2.5, g=0.25, margin=0.6):
    """n places (x, y) of a w x h mm box with no pad, track or via of any layer in it or within margin, inside the outline."""
    box = b.GetBoardEdgesBoundingBox()
    x0, y0 = mm(box.GetLeft()), mm(box.GetTop())
    nx, ny = int(mm(box.GetWidth()) / g) + 1, int(mm(box.GetHeight()) / g) + 1
    occ = [[False] * nx for _ in range(ny)]

    def block(bx, m):
        for j in range(max(0, int((mm(bx.GetTop()) - m - y0) / g)), min(ny, int((mm(bx.GetBottom()) + m - y0) / g) + 2)):
            for i in range(max(0, int((mm(bx.GetLeft()) - m - x0) / g)), min(nx, int((mm(bx.GetRight()) + m - x0) / g) + 2)):
                occ[j][i] = True
    for t in b.GetTracks():
        block(t.GetBoundingBox(), margin)
    for f in b.GetFootprints():
        for p in f.Pads():
            block(p.GetBoundingBox(), margin)
        if f.GetReference() in (NOGO_F, "Y2", "Y3", "C89", "C90", "C91", "C92", T.MAG):
            block(f.GetBoundingBox(), 2.0)
    outline = pcbnew.SHAPE_POLY_SET()
    b.GetBoardPolygonOutlines(outline, True)
    W, H = int(w / g), int(h / g)
    out = []
    for j in range(0, ny - H):
        for i in range(0, nx - W):
            if any(occ[jj][ii] for jj in range(j, j + H + 1) for ii in range(i, i + W + 1)):
                continue
            x, y = round(x0 + i * g, 2), round(y0 + j * g, 2)
            if all(outline.Contains(pcbnew.VECTOR2I(pcbnew.FromMM(cx), pcbnew.FromMM(cy))) for cx in (x, x + w) for cy in (y, y + h)):
                out.append((x, y))
                for jj in range(max(0, j - H), min(ny, j + H + 1)):
                    for ii in range(max(0, i - W), min(nx, i + W + 1)):
                        occ[jj][ii] = True
                if len(out) == n:
                    return out
    raise RuntimeError(f"selftest: only {len(out)} of {n} free places of {w} x {h} mm on this board")


def selftest(board, work=None):
    tmp = None if work else tempfile.mkdtemp(prefix="sketch_selftest.")
    work = work or tmp
    os.makedirs(work, exist_ok=True)
    base = copy_board(board, work, "st_base")
    sk = copy_board(board, work, "st_sketch")
    b = pcbnew.LoadBoard(sk)
    MM = pcbnew.FromMM
    i2c = sorted(str(k) for k in b.GetNetsByName().keys() if I2C_NET.search(str(k)))
    other = next(str(k) for k in sorted(str(k) for k in b.GetNetsByName().keys()) if str(k) and not I2C_NET.search(str(k)) and str(k).isalnum())
    win = free_windows(b, 8)

    def via(k, net, x, y, size=VIA):
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(MM(win[k][0] + x), MM(win[k][1] + y)))
        v.SetWidth(MM(size[0]))
        v.SetDrill(MM(size[1]))
        v.SetNet(b.FindNet(net))
        b.Add(v)

    def trk(k, net, pts, w=WIDTH, layer=pcbnew.In2_Cu, cls=pcbnew.PCB_TRACK):
        for a, e in zip(pts, pts[1:]):
            t = cls(b)
            t.SetStart(pcbnew.VECTOR2I(MM(win[k][0] + a[0]), MM(win[k][1] + a[1])))
            t.SetEnd(pcbnew.VECTOR2I(MM(win[k][0] + e[0]), MM(win[k][1] + e[1])))
            if cls is pcbnew.PCB_ARC:
                t.SetMid(pcbnew.VECTOR2I(MM(win[k][0] + (a[0] + e[0]) / 2), MM(win[k][1] + a[1] + 0.3)))
            t.SetWidth(MM(w))
            t.SetLayer(layer)
            t.SetNet(b.FindNet(net))
            b.Add(t)

    def at(k, x, y):
        return f"({win[k][0] + x:.3f}, {win[k][1] + y:.3f})"
    N = i2c[:8]
    via(0, N[0], 0.75, 0.75), via(0, N[0], 4.25, 1.25)                      # good: two vias, three segments with 45-degree chamfers
    trk(0, N[0], [(0.75, 0.75), (2.0, 0.75), (2.5, 1.25), (4.25, 1.25)])
    via(1, N[1], 0.75, 0.75), via(1, N[1], 0.75 + 2 * math.cos(math.radians(30)), 1.75)      # a segment at 30 degrees: 15 off the nearest of H, V, 45
    trk(1, N[1], [(0.75, 0.75), (0.75 + 2 * math.cos(math.radians(30)), 1.75)])
    via(2, N[2], 0.75, 1.25), via(2, N[2], 4.25, 1.25)                      # a wrong width
    trk(2, N[2], [(0.75, 1.25), (4.25, 1.25)], w=0.25)
    via(3, N[3], 0.75, 1.25), via(3, N[3], 4.25, 1.25)                      # an end 0.1 mm short of its via
    trk(3, N[3], [(0.75, 1.25), (4.15, 1.25)])
    trk(4, other, [(0.75, 1.25), (4.25, 1.25)])                             # a track on a net that is not I2C
    via(5, N[4], 0.75, 0.75), via(5, N[4], 2.75, 1.75)                      # a right-angled corner
    trk(5, N[4], [(0.75, 0.75), (2.75, 0.75), (2.75, 1.75)])
    via(6, N[5], 0.75, 1.25), via(6, N[5], 3.75, 1.254)                     # an end 0.004 mm off line: --snap
    trk(6, N[5], [(0.75, 1.25), (3.75, 1.254)])
    trk(7, N[6], [(0.75, 1.0), (2.75, 1.0)], cls=pcbnew.PCB_ARC)            # an arc
    via(7, N[7], 3.25, 1.25, size=ESC_VIA), via(7, N[7], 4.25, 1.25)        # a small via outside the MCU's courtyard (a via with no
    trk(7, N[7], [(3.25, 1.25), (4.25, 1.25)])                              # track on it takes the net of the pour it stands in when KiCad saves)
    victim = next(t for t in sorted(b.GetTracks(), key=lambda t: (t.GetStart().x, t.GetStart().y)) if t.GetClass() == "PCB_TRACK" and not I2C_NET.search(t.GetNetname()))
    v_at = P((victim.GetStart().x, victim.GetStart().y))
    victim.Move(pcbnew.VECTOR2I(MM(0.3), 0))                                # a moved locked track
    pcbnew.SaveBoard(sk, b)
    emit = os.path.join(work, "st_recipes_sketch.py")
    fails = []

    def expect(found, level, code, *words, n=1):
        got = [f for f in found if f[0] == level and f[1] == code and all(w in f[2] for w in words)]
        ok = len(got) == n
        print(("ok   " if ok else "FAIL ") + f"selftest: {n} x {level} {code} with {' + '.join(words)}" + ("" if ok else f" (found {len(got)})"))
        if not ok:
            fails.append((level, code, words))

    print("--- selftest import 1: --snap --emit-partial, DRC and gates")
    rc, _, found, recipe = run(sk, base, emit=emit, snap=True, partial=True, work=os.path.join(work, "st_run1"))
    expect(found, "ERROR", "angle", N[1], "15.00 degrees", at(1, 0.75, 0.75))
    expect(found, "ERROR", "width", N[2], "width 0.25", at(2, 0.75, 1.25))
    expect(found, "ERROR", "dangling", N[3], at(3, 4.15, 1.25), "missed the via at " + at(3, 4.25, 1.25) + " by 0.100 mm")
    expect(found, "ERROR", "other-net", other, at(4, 0.75, 1.25))
    expect(found, "NOTE", "joint", N[4], at(5, 2.75, 0.75), "90.0 degrees")
    expect(found, "NOTE", "snapped", N[5], at(6, 3.75, 1.254), at(6, 3.75, 1.25))
    expect(found, "ERROR", "arc", N[6])
    expect(found, "ERROR", "via", N[7], "0.5 / 0.2", at(7, 3.25, 1.25))
    expect(found, "ERROR", "locked", "locked copper moved", v_at)
    expect(found, "ERROR", "dangling", n=1)
    expect(found, "ERROR", "angle", n=1)
    expect(found, "ERROR", "locked", n=1)
    for k in (0, 5, 6):
        expect([f for f in found if f[0] == "ERROR"], "ERROR", "drc", N[{0: 0, 5: 4, 6: 5}[k]], n=0)
    expect(found, "NOTE", "net", N[0] + ":", "3 tracks and 2 vias drawn")
    if rc != 1:
        fails.append("exit code of an import with errors")
    want = {(N[0], "trk"): 3, (N[0], "via"): 2, (N[1], "via"): 2, (N[2], "via"): 2, (N[3], "via"): 2, (N[4], "trk"): 2, (N[4], "via"): 2, (N[5], "trk"): 1, (N[5], "via"): 2, (N[7], "trk"): 1, (N[7], "via"): 1}
    got = collections.Counter((d.net, d.kind) for d, _, _ in recipe)
    print(("ok   " if got == want else "FAIL ") + f"selftest: the recipe holds the {sum(want.values())} items without an error of their own" + ("" if got == want else f": {dict(got)}"))
    if got != want:
        fails.append("recipe content")
    print("--- selftest import 2: no --snap, --allow-other-nets, --allow-dangling, --no-gates")
    _, _, found2, _ = run(sk, base, allow_other=True, allow_dangling=True, gates=False, work=os.path.join(work, "st_run2"))
    expect(found2, "ERROR", "angle", N[5], "within snap range")
    expect(found2, "NOTE", "other-net", other)
    expect(found2, "NOTE", "dangling", N[3])
    expect(found2, "ERROR", "dangling", n=0)
    print("--- selftest: the recipe laid on a copy of the base by route_recipes.py --sketch")
    laid = copy_board(base, work, "st_laid")

    def lay(path, recipe_path):
        r = subprocess.run([sys.executable, os.path.join(HERE, "route_recipes.py"), path, "--sketch", "--sketch-recipe", recipe_path], capture_output=True, text=True)
        print("     " + (r.stdout.strip().splitlines() or ["(no output)"])[-1][:180])
        return r

    def check(ok, what):
        print(("ok   " if ok else "FAIL ") + "selftest: " + what)
        if not ok:
            fails.append(what)
    r = lay(laid, emit)
    lb, l_items = load(laid)
    new, gone = diff(load(base)[1], l_items)
    # the laid items against the sketch's own, the snapped points where --snap moved them
    wanted = [Item(d.kind, d.net, d.layer, a, e, d.w, d.drill, "") for d, a, e in recipe]
    left = list(new)
    for w_ in wanted:
        m = next((x for x in left if same(w_, x)), None)
        if m:
            left.remove(m)
    locked = {t.m_Uuid.AsString() for t in lb.GetTracks() if t.IsLocked()}
    check(r.returncode == 0 and not gone and len(new) == len(wanted) and not left, f"round trip: {len(new)} items laid, {len(wanted)} wanted, {len(left)} not as drawn to {TOL} mm, {len(gone)} base items lost")
    check(all(x.uuid in locked for x in new), "every laid item is locked")
    r = lay(laid, emit)
    check(r.returncode == 0 and diff(l_items, load(laid)[1]) == ([], []), "laid a second time: nothing new")
    absent = copy_board(base, work, "st_absent")
    before = open(absent, "rb").read()
    r = lay(absent, os.path.join(work, "no_such_recipe.py"))
    check(r.returncode == 0 and open(absent, "rb").read() == before, "no recipe file: the pass passes and the board file is untouched")
    with open(emit) as f:
        text = f.read()
    ref = re.search(r'^    "(\w+)": \(([-\d.e]+), ', text, re.M)
    with open(os.path.join(work, "st_recipes_moved.py"), "w") as f:
        f.write(text.replace(ref.group(0), f'    "{ref.group(1)}": ({float(ref.group(2)) + 0.5:g}, ', 1))
    before = open(absent, "rb").read()
    r = lay(absent, os.path.join(work, "st_recipes_moved.py"))
    check(r.returncode == 1 and "the sketch was drawn for" in r.stdout and open(absent, "rb").read() == before, f"a part that moved ({ref.group(1)}): the pass fails and lays nothing")
    if tmp:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"sketch import selftest: {'FAIL, ' + str(len(fails)) + ' checks' if fails else 'pass'}")
    return 1 if fails else 0


if __name__ == "__main__":
    args = sys.argv[1:]

    def opt(name, default=None):
        if name in args:
            v = args[args.index(name) + 1]
            del args[args.index(name):args.index(name) + 2]
            return v
        return default

    def flag(name):
        if name in args:
            args.remove(name)
            return True
        return False
    work, emit, report, jobs = opt("--work"), opt("--emit"), opt("--report"), int(opt("--jobs", "2"))
    if flag("--selftest"):
        if len(args) != 1:
            sys.exit(__doc__)
        sys.exit(selftest(args[0], work))
    kw = dict(snap=flag("--snap"), allow_other=flag("--allow-other-nets"), allow_dangling=flag("--allow-dangling"), partial=flag("--emit-partial"), gates=not flag("--no-gates"))
    if len(args) != 2 or any(a.startswith("--") for a in args):
        sys.exit(__doc__)
    sys.exit(run(args[0], args[1], emit=emit, report=report, work=work, jobs=jobs, **kw)[0])
