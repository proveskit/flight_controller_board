"""Last stage of the schematic readability pass: move every Reference and Value that cannot be read.

Works from the plotted SVG, not from font estimates: plot the sheets, find each visible symbol field in
the plot, and if its box overlaps other text, is crossed by a wire or outline, hangs off the sheet or
has drifted away from its symbol, try the usual spots around the symbol body (right, left, above, below,
the corners, then the same a little further out) and take the first that is clear. Fields that already
read fine are not touched. Repeats until a plot comes back clean or nothing improves.
"""
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from layout import KICAD_CLI, Layout
from sch import at_of, fmt, unq
from svgtext import WIRE, Drawing, boxes_overlap, inside, seg_hits_box, shrink

MARGIN = 0.2    # same slack as text_lint
GAP = 0.9       # clear space between a field and its symbol body
CLEAR = 0.5     # clear space a newly placed field must have all round
LINE = 2.1      # pitch of stacked Reference and Value lines
PASSES = 6
SHEETS = ("FC_V3.2_Hub_Core.kicad_sch", "RP2350.kicad_sch", "watchdog.kicad_sch", "eps_side.kicad_sch",
          "load_switches.kicad_sch", "battery_pack_v2.kicad_sch")


def plot(board_dir):
    """{sheet file: Drawing} for the sheets as they are on disk."""
    root = [f for f in os.listdir(board_dir) if f.endswith(".kicad_pro")][0][:-10] + ".kicad_sch"
    out = {}
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([KICAD_CLI, "sch", "export", "svg", "-o", tmp, os.path.join(board_dir, root)], check=True, capture_output=True)
        for f in os.listdir(tmp):
            if f.endswith(".svg"):
                d = Drawing(os.path.join(tmp, f))
                out[d.sheet_file()] = d
    return out


# Symbols the earlier stages redrew: their fields are parked beside the body, so they are placed afresh
# with full clearance instead of only when they collide. None means every symbol on the sheet.
REDRAWN = {"battery_pack_v2.kicad_sch": None, "RP2350.kicad_sch": None,
           "FC_V3.2_Hub_Core.kicad_sch": {"U13", "RF1", "RF2", "R13", "R97", "C11", "C14"},
           "load_switches.kicad_sch": {"R100", "R103", "R104"}}


def visible_fields(sym):
    return [p for p in sym.all("property") if p.get("hide") is None and unq(p[2])]


def find_text(prop, pool):
    """The plotted text for a field: same string, centre where one of the nine justifications would put it."""
    x, y, _ = at_of(prop)
    best = None
    for t in pool.get(unq(prop[2]), []):
        w, h = t.box[2] - t.box[0], t.box[3] - t.box[1]
        cx, cy = t.center
        d = min(abs(cx - (x + sx * w / 2)) + abs(cy - (y + sy * h / 2)) for sx in (-1, 0, 1) for sy in (-1, 0, 1))
        if best is None or d < best[0]:
            best = (d, t)
    if best and best[0] < 2.5:
        pool[unq(prop[2])].remove(best[1])
        return best[1]
    return None


class Page:
    def __init__(self, drawing):
        self.d = drawing
        self.segs = [s for s in drawing.segs if not self._frame(s)]
        self.texts = {id(t): t for t in drawing.sheet_texts()}

    def _frame(self, s):
        fx0, fy0, fx1, fy1 = self.d.frame
        return (s[0] <= fx0 or s[0] >= fx1 or s[1] <= fy0 or s[1] >= fy1) and (s[2] <= fx0 or s[2] >= fx1 or s[3] <= fy0 or s[3] >= fy1)

    def clashes(self, box, ignore=(), pad=-MARGIN):
        """How many things a text box at this spot collides with. pad < 0 forgives a touch (the lint's
        test for text that is already there); pad > 0 demands clear space (the test for a new spot)."""
        b = (box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad) if pad > 0 else shrink(box, -pad)
        n = sum(1 for k, t in self.texts.items() if k not in ignore and boxes_overlap(b, shrink(t.box, MARGIN)))
        n += sum(1 for s in self.segs if seg_hits_box(s, b))
        n += sum(1 for f in self.d.fills if boxes_overlap(b, f))
        if not inside(box, self.d.frame) or boxes_overlap(box, self.d.title_block):
            n += 5
        return n


def spots(body, sizes):
    """Candidate layouts for one or two text boxes round a body box, most conventional first.
    Yields a list of centre points, one per text."""
    x0, y0, x1, y1 = body
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    n = len(sizes)
    wmax = max(w for w, _ in sizes)
    ys = [(-LINE / 2, LINE / 2), (0,)][n == 1]
    for out in (0, 1.27, 2.54, 5.08, 7.62):
        g = GAP + out
        for anchor in (cy, y0 + LINE, y1 - LINE, y0 - LINE, y1 + LINE):
            yield [(x1 + g + w / 2, anchor + dy) for (w, _), dy in zip(sizes, ys)]          # right, left-aligned
            yield [(x0 - g - w / 2, anchor + dy) for (w, _), dy in zip(sizes, ys)]          # left, right-aligned
        for ax in (cx, x0 + wmax / 2, x1 - wmax / 2, x0 - wmax / 2 - GAP, x1 + wmax / 2 + GAP):
            top = y0 - g - 0.7
            yield [(ax, top - (n - 1 - i) * LINE) for i in range(n)]                         # above, stacked
            bottom = y1 + g + 0.7
            yield [(ax, bottom + i * LINE) for i in range(n)]                                # below, stacked
        if n == 2:
            (wr, _), (wv, _) = sizes
            total = wr + 1.2 + wv
            for ax in (cx, x0 + total / 2, x1 - total / 2):
                for yy in (y0 - g - 0.7, y1 + g + 0.7):
                    yield [(ax - total / 2 + wr / 2, yy), (ax + total / 2 - wv / 2, yy)]     # one line: ref then value


def box_at(center, size):
    return center[0] - size[0] / 2, center[1] - size[1] / 2, center[0] + size[0] / 2, center[1] + size[1] / 2


def set_field(sh, sym, prop, center):
    rot = at_of(sym)[2]
    at = prop.get("at")
    sh.queue(at.start, at.end, "(at %s %s %s)" % (fmt(round(center[0], 2)), fmt(round(center[1], 2)), 0 if rot in (0, 180) else 90))
    just = prop.get("effects").get("justify")
    if just is not None:
        sh.delete(just)


def one_pass(board_dir, first):
    """Move the unreadable fields once. Returns {sheet: number of symbols whose fields moved}."""
    moved = {}
    drawings = plot(board_dir)
    for name in SHEETS:
        lay = Layout(os.path.join(board_dir, name))
        page = Page(drawings[name])
        pool = {}
        for t in page.texts.values():
            pool.setdefault(t.s, []).append(t)
        jobs = []
        for it in lay.items:
            if it.kind != "symbol":
                continue
            found = [(p, find_text(p, pool)) for p in visible_fields(it.node)]
            found = [(p, t) for p, t in found if t is not None]
            if not found:
                continue
            own = {id(t) for _, t in found}
            reach = 14 + max(it.box[2] - it.box[0], it.box[3] - it.box[1]) / 2
            bx, by = (it.box[0] + it.box[2]) / 2, (it.box[1] + it.box[3]) / 2
            redrawn = first and name in REDRAWN and (REDRAWN[name] is None or it.ref in REDRAWN[name] or it.ref.startswith("#PWR9"))
            bad = sum(page.clashes(t.box, ignore={id(t)}, pad=CLEAR if redrawn else -MARGIN) for _, t in found)
            bad += sum(1 for _, t in found if t.rot != 0)
            bad += sum(1 for _, t in found if abs(t.center[0] - bx) > reach or abs(t.center[1] - by) > reach)
            if bad:
                jobs.append((it, found, own, bad))
        for it, found, own, bad in jobs:
            for k in own:
                page.texts.pop(k)
            sizes = []
            for _, t in found:
                w, h = t.box[2] - t.box[0], t.box[3] - t.box[1]
                sizes.append((w, h) if t.rot == 0 else (h, w))
            best = None
            for centers in spots(it.box, sizes):
                boxes = [box_at(c, s) for c, s in zip(centers, sizes)]
                n = sum(page.clashes(b, pad=CLEAR) for b in boxes)
                if best is None or n < best[0]:
                    best = (n, centers, boxes)
                if n == 0:
                    break
            n, centers, boxes = best
            for (p, t), c, b in zip(found, centers, boxes):
                set_field(lay.sheet, it.node, p, c)
                t.box = b
                page.texts[id(t)] = t
            moved[name] = moved.get(name, 0) + 1
        lay.sheet.commit()
    return moved


def run(board_dir):
    last = None
    for i in range(PASSES):
        moved = one_pass(board_dir, i == 0)
        total = sum(moved.values())
        print("fields pass %d: %s" % (i + 1, ", ".join("%s %d" % (k.split(".")[0], v) for k, v in moved.items()) or "nothing to move"))
        if not total or total == last:
            break
        last = total


if __name__ == "__main__":
    run(os.path.abspath(sys.argv[1]))
