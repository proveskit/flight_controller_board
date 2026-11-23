"""Silkscreen policy: no reference designators, functional labels for the parts a person touches.

KiCad python: silk.py <board.kicad_pcb> [--check]
Without --check it rewrites the board (run when the footprints are final, before routing; running it again gives the
same board):
  - every footprint's reference field is hidden (the field stays: BOM, CPL and netlist read it);
  - every footprint has a visible ${REFERENCE} text on the Fab layer of its side (assembly drawing);
  - every part in tiles.SILK_LABELS and SILK_LABELS_IF_ROOM gets its label on the silk of its side, on the nearest
    spot within tiles.SILK_REACH mm that covers no pad, courtyard, silk line or other label and stays SILK_EDGE mm
    inside the board (exit 1 when a SILK_LABELS part finds none);
  - the board name and revision (the root sheet's title block) go on the silk, front if it has the room.
With --check it changes nothing and exits 1 with one FAIL line per broken rule: a reference visible on silk, a part
without a Fab reference, a SILK_LABELS part without its label, a connector, jumper, test point, switch, cell holder
or LED in neither table, no board name.
"""
import os
import re
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tiles as T  # noqa: E402

PCB = sys.argv[1]
CHECK = "--check" in sys.argv
SILK = (pcbnew.F_SilkS, pcbnew.B_SilkS)
SIZES = ((1.0, 0.15), (0.8, 0.15))      # text height and stroke, mm: the V5e board's labels, then the board's minimum
SILK_EDGE = 0.6                         # label to Edge.Cuts, mm
SHORT, SMALL = 2.0, 0.25                # what a shorter form and the smaller size cost in place(), as mm of distance
GAP = 0.1                               # label to anything else, mm
MM = pcbnew.ToMM

b = pcbnew.LoadBoard(PCB)
fps = {f.GetReference(): f for f in b.GetFootprints()}
LABELS = {**T.SILK_LABELS, **T.SILK_LABELS_IF_ROOM}


def title():
    s = open(os.path.splitext(PCB)[0] + ".kicad_sch").read()
    name, rev = (re.search(r'\(%s "([^"]*)"' % k, s).group(1) for k in ("title", "rev"))
    return name.split(":")[0] + " rev " + rev


def user_facing(ref):
    """A connector, jumper, test point, switch, cell holder or LED: a part whose function a person must read."""
    led = ref[0] == "D" and fps[ref].GetFPID().GetLibItemName().wx_str().startswith("LED")
    return ref not in T.SILK_NO_LABEL and (led or re.match(r"[A-Z]+", ref).group(0) in T.SILK_USER)


def silk_of(f):
    return pcbnew.B_SilkS if f.IsFlipped() else pcbnew.F_SilkS


def fab_of(f):
    return pcbnew.B_Fab if f.IsFlipped() else pcbnew.F_Fab


def texts(f, layer):
    return [g for g in f.GraphicalItems() if g.GetClass() == "PCB_TEXT" and g.GetLayer() == layer]


def has_fab_ref(f):
    r = f.Reference()
    return (r.IsVisible() and r.GetLayer() == fab_of(f)) or any(g.GetText() == "${REFERENCE}" for g in texts(f, fab_of(f)))


def ref_on_silk(f):
    """The reference field shown on a silk layer, or a text on silk that prints the reference."""
    r = f.Reference()
    return (r.IsVisible() and r.GetLayer() in SILK) or any(
        g.GetShownText(True) == f.GetReference() for layer in SILK for g in texts(f, layer))


def make(parent, text, layer, size, thick):
    t = pcbnew.PCB_TEXT(parent)
    t.SetText(text)
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(size), pcbnew.FromMM(size)))
    t.SetTextThickness(pcbnew.FromMM(thick))
    t.SetMirrored(layer in (pcbnew.B_SilkS, pcbnew.B_Fab))
    return t


def label_of(f):
    return [g for g in texts(f, silk_of(f)) if g.GetText() in LABELS.get(f.GetReference(), ())]


def name_texts():
    return [d for d in b.GetDrawings() if d.GetClass() == "PCB_TEXT" and d.GetLayer() in SILK and d.GetText() == title()]


def box(bb, grow=0.0):
    return (MM(bb.GetLeft()) - grow, MM(bb.GetTop()) - grow, MM(bb.GetRight()) + grow, MM(bb.GetBottom()) + grow)


def body(f):
    c = f.GetCourtyard(pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd)
    return box(c.BBox() if c.OutlineCount() else f.GetBoundingBox(False))


def overlap(a, c):
    return a[0] < c[2] and c[0] < a[2] and a[1] < c[3] and c[1] < a[3]


def check():
    fails = []
    for ref, f in sorted(fps.items()):
        if ref_on_silk(f):
            fails.append(f"{ref}: reference visible on silk")
        if not has_fab_ref(f):
            fails.append(f"{ref}: no reference on {b.GetLayerName(fab_of(f))}")
        if user_facing(ref) and ref not in LABELS:
            fails.append(f"{ref}: user-facing part in neither tiles.SILK_LABELS nor SILK_LABELS_IF_ROOM")
        if ref in T.SILK_LABELS and not label_of(f):
            fails.append(f"{ref}: label '{T.SILK_LABELS[ref][0]}' not on {b.GetLayerName(silk_of(f))}")
    for ref in sorted(set(LABELS) - set(fps)):
        fails.append(f"{ref}: in the tiles.py label tables, not on the board")
    if not name_texts():
        fails.append(f"board name '{title()}' not on silk")
    for line in fails:
        print("FAIL silk", line)
    bare = sorted(r for r in T.SILK_LABELS_IF_ROOM if r in fps and not label_of(fps[r]))
    print(f"silk check: {len(fps)} parts, {sum(map(ref_on_silk, fps.values()))} references on silk, {len(LABELS) - len(bare)} of {len(LABELS)} labels"
          f" (no room: {' '.join(bare) or 'none'}), {len(fails)} failures")
    return 1 if fails else 0


if CHECK:
    sys.exit(check())

# --- references off the silk, onto Fab ---
hidden = added = 0
for ref, f in sorted(fps.items()):
    if f.Reference().IsVisible() and f.Reference().GetLayer() in SILK:
        f.Reference().SetVisible(False)
        hidden += 1
    for g in [g for layer in SILK for g in texts(f, layer) if g.GetShownText(True) == ref]:
        f.Remove(g)
    if not has_fab_ref(f):
        t = make(f, "${REFERENCE}", fab_of(f), *SIZES[0])
        t.SetPosition(f.GetBoundingBox(False).GetCenter())
        f.Add(t)
        added += 1
print(f"silk: {hidden} references hidden, {added} Fab references added")

# --- labels ---
for ref in LABELS:          # a second run starts from a board without them
    for g in label_of(fps[ref]) if ref in fps else []:
        fps[ref].Remove(g)
for d in name_texts():
    b.Remove(d)

outline = pcbnew.SHAPE_POLY_SET()
b.GetBoardPolygonOutlines(outline, False)
outline.Deflate(pcbnew.FromMM(SILK_EDGE), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, pcbnew.FromMM(0.01))
ob = {pcbnew.F_SilkS: [], pcbnew.B_SilkS: []}      # per silk layer: boxes a label must not touch
for ref, f in sorted(fps.items()):
    mine, other = silk_of(f), (pcbnew.F_SilkS if f.IsFlipped() else pcbnew.B_SilkS)
    ob[mine].append(body(f))
    for g in f.GraphicalItems():
        if g.GetLayer() == mine:
            ob[mine].append(box(g.GetBoundingBox(), GAP))
    for p in f.Pads():
        through = p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH)
        ob[mine].append(box(p.GetBoundingBox(), GAP))
        if through:
            ob[other].append(box(p.GetBoundingBox(), GAP))


def ticks(a, e):
    n = max(1, round((e - a) / 0.25))
    return [a + (e - a) * i / n for i in range(n + 1)]


def on_board(bx):
    """Every point of the box's rim, 0.25 mm apart, inside the outline less SILK_EDGE."""
    pts = [(x, y) for x in ticks(bx[0], bx[2]) for y in (bx[1], bx[3])] + [(x, y) for y in ticks(bx[1], bx[3]) for x in (bx[0], bx[2])]
    return all(outline.Contains(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))) for x, y in pts)


def free(layer, bx):
    return not any(overlap(bx, o) for o in ob[layer]) and on_board(bx)


def extent(t):
    bb = t.GetBoundingBox()
    return MM(bb.GetWidth()) + 2 * GAP, MM(bb.GetHeight()) + 2 * GAP


def spots(fb, w, h):
    """(cost, box, angle) of every candidate around the part's box fb: touching and centred on a side is best."""
    steps = [i * 0.25 for i in range(int(T.SILK_REACH / 0.25) + 1)]
    for deg, (tw, th) in ((0, (w, h)), (90, (h, w))):
        for gap in steps:
            for side in range(4):       # above, below, left, right
                span = (fb[2] - fb[0] if side < 2 else fb[3] - fb[1]) / 2 + (tw if side < 2 else th) / 2
                for k in range(int(span / 0.25) + 1):
                    for s in ((0,) if k == 0 else (k * 0.25, -k * 0.25)):
                        if side < 2:
                            cx = (fb[0] + fb[2]) / 2 + s
                            cy = fb[1] - gap - th / 2 if side == 0 else fb[3] + gap + th / 2
                        else:
                            cy = (fb[1] + fb[3]) / 2 + s
                            cx = fb[0] - gap - tw / 2 if side == 2 else fb[2] + gap + tw / 2
                        yield (gap + abs(s) / 2, deg, side, s), (cx - tw / 2, cy - th / 2, cx + tw / 2, cy + th / 2), deg


def place(ref):
    """The label of ref on its best free spot: near, in full, at the larger size, traded by SHORT and SMALL."""
    f = fps[ref]
    layer, fb, best = silk_of(f), body(f), None
    for n, text in enumerate(LABELS[ref]):
        for m, (size, thick) in enumerate(SIZES):
            t = make(f, text, layer, size, thick)
            hit = next((c for c in sorted(spots(fb, *extent(t)), key=lambda c: c[0]) if free(layer, c[1])), None)
            if hit and (best is None or hit[0][0] + SHORT * n + SMALL * m < best[0]):
                best = (hit[0][0] + SHORT * n + SMALL * m, t, hit[1], hit[2])
    if best is None:
        return False
    _, t, bx, deg = best
    f.Add(t)
    t.SetTextAngleDegrees(deg)
    t.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM((bx[0] + bx[2]) / 2), pcbnew.FromMM((bx[1] + bx[3]) / 2)))
    ob[layer].append(bx)
    print(f"silk label {ref:5s} {t.GetText():14s} {MM(t.GetTextHeight())} mm at ({(bx[0] + bx[2]) / 2:.2f}, {(bx[1] + bx[3]) / 2:.2f}) rot {deg}")
    return True


# the parts a person services first: a test point or an LED never takes the spot of a connector's label
lost = [ref for ref in sorted(T.SILK_LABELS) if not place(ref)]
bare = [ref for ref in sorted(T.SILK_LABELS_IF_ROOM) if not place(ref)]

# board name: the first free spot, rows from the top edge; the front before the back, level before upright
name = title()
x0, y0, x1, y1 = box(b.GetBoardEdgesBoundingBox())
grid = [(x0 + j * 0.5, y0 + i * 0.5) for i in range(int((y1 - y0) / 0.5)) for j in range(int((x1 - x0) / 0.5))]
spot = None
for layer in SILK:
    t = make(b, name, layer, *SIZES[0])
    w, h = extent(t)
    spot = next(((x, y, tw, th, deg) for deg, (tw, th) in ((0, (w, h)), (90, (h, w))) for x, y in grid
                 if free(layer, (x, y, x + tw, y + th))), None)
    if spot:
        x, y, tw, th, deg = spot
        t.SetTextAngleDegrees(deg)
        t.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x + tw / 2), pcbnew.FromMM(y + th / 2)))
        b.Add(t)
        print(f"silk board name '{name}' on {b.GetLayerName(layer)} at ({x + tw / 2:.2f}, {y + th / 2:.2f}) rot {deg}")
        break
if not spot:
    lost.append("board name")
b.Save(PCB)
for x in lost:
    print(f"FAIL silk {x}: no free spot for its label")
print(f"silk: {len(LABELS) - len(lost) - len(bare)} of {len(LABELS)} labels placed; no room, left to the Fab drawing: {' '.join(bare) or 'none'}")
sys.exit(1 if lost else 0)
