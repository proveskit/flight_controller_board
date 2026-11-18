"""Move parts of a schematic sheet without touching connectivity.

A Layout reads one sheet and groups everything that is electrically joined on the page (symbol pins,
wires, junctions, labels, no-connect flags) into islands. An island moves as one rigid piece, so every
pin stays on the same wire and label it had. Moves are whole multiples of the 1.27 mm grid.

    lay = Layout("eps_side.kicad_sch")
    lay.move(lay.island_of("J40"), dx, dy)        # one island, by a reference on it
    lay.move(lay.in_rect(x0, y0, x1, y1), dx, dy)  # everything inside a rectangle; refuses to cut a wire
    lay.stretch(x0, y0, x1, y1, dx, dy)            # the same, but wires leaving the rectangle stretch

New items (wires, notes, cloned power symbols) get uuids derived from the sheet name and their
geometry, so rerunning a script on the same input writes the same file.
    lay.commit()

Nothing here proves the result: run `kv.py netdiff` against the base revision after every use.
"""
import math
import os
import re
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sch import Sheet, at_of, fmt, lib_pins, parse, unq

GRID = 1.27
CONNECTED = ("wire", "junction", "no_connect", "label", "global_label", "hierarchical_label", "bus", "bus_entry")
GRAPHIC = ("text", "text_box", "polyline", "rectangle", "circle", "arc", "image")


def key(x, y):
    return round(x, 2), round(y, 2)


def on_grid(v):
    return abs(v / GRID - round(v / GRID)) < 1e-3


def unit_of(sym):
    u = sym.get("unit")
    return int(u[1]) if u is not None else 1


def lib_extent(lib, unit):
    """Corner points of a lib symbol's drawn body and pins, in library coordinates (y up)."""
    pts = []
    for sub in lib.all("symbol"):
        m = re.match(r'.*_(\d+)_(\d+)$', unq(sub[1]))
        if m and int(m.group(1)) not in (0, unit):
            continue
        for g in sub:
            if not hasattr(g, "head"):
                continue
            if g.head == "rectangle":
                pts += [(float(g.get(k)[1]), float(g.get(k)[2])) for k in ("start", "end")]
            elif g.head in ("polyline", "bezier"):
                pts += [(float(p[1]), float(p[2])) for p in g.get("pts").all("xy")]
            elif g.head == "circle":
                cx, cy = float(g.get("center")[1]), float(g.get("center")[2])
                r = float(g.get("radius")[1])
                pts += [(cx - r, cy - r), (cx + r, cy + r)]
            elif g.head == "arc":
                pts += [(float(g.get(k)[1]), float(g.get(k)[2])) for k in ("start", "mid", "end")]
            elif g.head == "pin":
                x, y, _ = at_of(g)
                pts.append((x, y))
    return pts or [(0.0, 0.0)]


class Item:
    """One top-level sheet item with the points where it can connect and a rough bounding box."""

    def __init__(self, node, kind, pts, box, ref=None):
        self.node, self.kind, self.pts, self.box, self.ref = node, kind, pts, box, ref
        self.uuid = unq(node.get("uuid")[1]) if node.get("uuid") is not None else None

    def __repr__(self):
        return "%s:%s" % (self.kind, self.ref or self.uuid)


def box_of(pts, pad=0.0):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad


def union_box(boxes):
    boxes = list(boxes)
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)


class Layout:
    power_base = 9  # new power symbols are numbered #PWR<power_base>001 upward; set it per sheet

    def __init__(self, path):
        self.sheet = Sheet(path)
        self.load()

    def load(self):
        sh = self.sheet
        self.items = []
        for s in sh.symbols():
            lib = sh.lib_symbol(unq((s.get("lib_name") or s.get("lib_id"))[1]))
            u = unit_of(s)
            tf = sym_transform(s)
            pins = [transform(*tf, px, py) for _, _, px, py, _, _, _ in lib_pins(lib, u)]
            body = [transform(*tf, x, y) for x, y in lib_extent(lib, u)]
            self.items.append(Item(s, "symbol", pins, box_of(body), s.prop("Reference")))
        for kind in CONNECTED:
            for n in sh.items(kind):
                if n.get("pts") is not None:
                    pts = [(float(p[1]), float(p[2])) for p in n.get("pts").all("xy")]
                else:
                    x, y, _ = at_of(n)
                    pts = [(x, y)]
                ref = unq(n[1]) if kind.endswith("label") else None
                self.items.append(Item(n, kind, pts, box_of(pts), ref))
        for kind in GRAPHIC + ("sheet",):
            for n in sh.items(kind):
                if n.get("pts") is not None:
                    pts = [(float(p[1]), float(p[2])) for p in n.get("pts").all("xy")]
                elif n.get("start") is not None:
                    pts = [(float(n.get(k)[1]), float(n.get(k)[2])) for k in ("start", "mid", "end") if n.get(k) is not None]
                elif n.get("center") is not None:
                    cx, cy, r = float(n.get("center")[1]), float(n.get("center")[2]), float(n.get("radius")[1])
                    pts = [(cx - r, cy - r), (cx + r, cy + r)]
                else:
                    x, y, _ = at_of(n)
                    pts = [(x, y)]
                    if n.get("size") is not None:
                        pts.append((x + float(n.get("size")[1]), y + float(n.get("size")[2])))
                it = Item(n, kind, [], box_of(pts), unq(n[1]) if kind == "text" else None)
                if kind == "sheet":
                    it.ref = n.prop("Sheetname")
                    it.pts = [at_of(p)[:2] for p in n.all("pin")]
                self.items.append(it)
        self._islands()

    def _islands(self):
        parent = list(range(len(self.items)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        at = {}
        for i, it in enumerate(self.items):
            for p in it.pts:
                at.setdefault(key(*p), []).append(i)
        for group in at.values():
            for j in group[1:]:
                parent[find(j)] = find(group[0])
        wires = [(i, it) for i, it in enumerate(self.items) if it.kind == "wire"]
        for (x, y), group in at.items():
            for i, w in wires:
                (x0, y0), (x1, y1) = w.pts[0], w.pts[-1]
                if min(x0, x1) - 1e-3 <= x <= max(x0, x1) + 1e-3 and min(y0, y1) - 1e-3 <= y <= max(y0, y1) + 1e-3 \
                        and abs((x1 - x0) * (y - y0) - (y1 - y0) * (x - x0)) < 1e-3:
                    parent[find(group[0])] = find(i)
        self.island = {}
        for i, it in enumerate(self.items):
            if it.pts:
                self.island.setdefault(find(i), []).append(it)
        self._of = {id(it): root for root, its in self.island.items() for it in its}

    def by_ref(self, ref):
        return next(it for it in self.items if it.kind == "symbol" and it.ref == ref)

    def island_of(self, ref):
        """Every item joined on the page to the symbol with this reference."""
        return list(self.island[self._of[id(self.by_ref(ref))]])

    def islands(self):
        return list(self.island.values())

    def in_rect(self, x0, y0, x1, y1, graphics=True):
        """Items wholly inside the rectangle. Raises if a wire or island is cut by its edge."""
        r = (x0, y0, x1, y1)

        def inside(b):
            return b[0] >= r[0] and b[1] >= r[1] and b[2] <= r[2] and b[3] <= r[3]

        def touches(b):
            return b[0] <= r[2] and r[0] <= b[2] and b[1] <= r[3] and r[1] <= b[3]

        picked = []
        for its in self.island.values():
            b = union_box(it.box for it in its)
            if inside(b):
                picked += its
            elif any(touches(box_of(it.pts)) for it in its):
                raise ValueError("rect %s cuts island with %s" % (r, sorted({str(i) for i in its if i.kind == "symbol"})[:6]))
        if graphics:
            picked += [it for it in self.items if not it.pts and it.kind != "sheet" and inside(it.box)]
        return picked

    def bbox(self, items):
        return union_box(it.box for it in items)

    def move(self, items, dx, dy):
        """Translate items by (dx, dy) mm. Both must be whole grid steps so on-grid points stay on grid."""
        assert on_grid(dx) and on_grid(dy), (dx, dy)
        sh = self.sheet
        seen = set()
        for it in items:
            if id(it.node) in seen:
                continue
            seen.add(id(it.node))
            for n in walk(it.node):
                if n.head == "at" and len(n) >= 3:
                    n2 = "(at %s %s%s)" % (fmt(float(n[1]) + dx), fmt(float(n[2]) + dy), "".join(" " + a for a in n[3:]))
                    sh.queue(n.start, n.end, n2)
                elif n.head in ("xy", "start", "end", "mid", "center") and len(n) == 3:
                    sh.queue(n.start, n.end, "(%s %s %s)" % (n.head, fmt(float(n[1]) + dx), fmt(float(n[2]) + dy)))

    def move_to(self, items, x, y):
        """Move items so the top-left of their bounding box lands at (x, y), snapped to whole grid steps."""
        b = self.bbox(items)
        dx, dy = round((x - b[0]) / GRID) * GRID, round((y - b[1]) / GRID) * GRID
        self.move(items, dx, dy)
        return dx, dy

    def stretch(self, x0, y0, x1, y1, dx, dy):
        """Move everything inside the rectangle; a wire with one end inside keeps its other end.

        Such a wire must run along the move direction, so it only gets longer or shorter.
        """
        assert on_grid(dx) and on_grid(dy), (dx, dy)

        def inside(p):
            return x0 <= p[0] <= x1 and y0 <= p[1] <= y1

        whole = []
        for it in self.items:
            if it.kind == "sheet":
                continue
            pts = it.pts or [(it.box[0], it.box[1]), (it.box[2], it.box[3])]
            if it.kind == "symbol":
                pts = pts + [(it.box[0], it.box[1]), (it.box[2], it.box[3])]
            n_in = sum(inside(p) for p in pts)
            if n_in == len(pts):
                whole.append(it)
            elif n_in and it.kind == "wire":
                (ax, ay), (bx, by) = it.pts
                if (dx and ay != by) or (dy and ax != bx):
                    raise ValueError("wire %s-%s would be skewed" % (it.pts[0], it.pts[1]))
                for xy, p in zip(it.node.get("pts").all("xy"), it.pts):
                    if inside(p):
                        self.sheet.queue(xy.start, xy.end, "(xy %s %s)" % (fmt(p[0] + dx), fmt(p[1] + dy)))
            elif n_in and it.pts:
                raise ValueError("%s straddles the rectangle" % it)
        self.move(whole, dx, dy)

    def _uuid(self, *parts):
        name = os.path.basename(self.sheet.path) + "|" + "|".join(str(p) for p in parts)
        return str(uuid.uuid5(uuid.NAMESPACE_URL, "schpass:" + name))

    def add_wire(self, *pts):
        """Draw a wire through the points. Every leg must be horizontal or vertical."""
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            assert ax == bx or ay == by, ("diagonal wire", (ax, ay), (bx, by))
            if (ax, ay) == (bx, by):
                continue
            self.sheet.append_top(
                "(wire\n\t\t(pts\n\t\t\t(xy %s %s) (xy %s %s)\n\t\t)\n\t\t(stroke\n\t\t\t(width 0)\n\t\t\t(type default)\n\t\t)\n"
                "\t\t(uuid \"%s\")\n\t)" % (fmt(ax), fmt(ay), fmt(bx), fmt(by), self._uuid("wire", ax, ay, bx, by)))

    def add_junction(self, x, y):
        self.sheet.append_top(
            "(junction\n\t\t(at %s %s)\n\t\t(diameter 0)\n\t\t(color 0 0 0 0)\n\t\t(uuid \"%s\")\n\t)"
            % (fmt(x), fmt(y), self._uuid("junction", x, y)))

    def add_no_connect(self, x, y):
        self.sheet.append_top("(no_connect\n\t\t(at %s %s)\n\t\t(uuid \"%s\")\n\t)" % (fmt(x), fmt(y), self._uuid("nc", x, y)))

    def add_label(self, name, x, y, angle=0):
        just = "left" if angle in (0, 90) else "right"
        self.sheet.append_top(
            "(label \"%s\"\n\t\t(at %s %s %s)\n\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1.27 1.27)\n\t\t\t)\n"
            "\t\t\t(justify %s bottom)\n\t\t)\n\t\t(uuid \"%s\")\n\t)"
            % (name, fmt(x), fmt(y), fmt(angle), just, self._uuid("label", name, x, y)))

    def add_note(self, body, x, y, size=1.27, justify="left top"):
        b = body.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        self.sheet.append_top(
            "(text \"%s\"\n\t\t(exclude_from_sim no)\n\t\t(at %s %s 0)\n\t\t(effects\n\t\t\t(font\n\t\t\t\t(size %s %s)\n\t\t\t)\n"
            "\t\t\t(justify %s)\n\t\t)\n\t\t(uuid \"%s\")\n\t)" % (b, fmt(x), fmt(y), size, size, justify, self._uuid("text", body)))

    def add_title(self, body, x, y):
        """A block title: 2.54 mm, anchored at its bottom-left corner."""
        self.add_note(body, x, y, 2.54, "left bottom")

    def add_rect(self, x0, y0, x1, y1):
        self.sheet.append_top(
            "(rectangle\n\t\t(start %s %s)\n\t\t(end %s %s)\n\t\t(stroke\n\t\t\t(width 0)\n\t\t\t(type dash)\n\t\t)\n"
            "\t\t(fill\n\t\t\t(type none)\n\t\t)\n\t\t(uuid \"%s\")\n\t)"
            % (fmt(x0), fmt(y0), fmt(x1), fmt(y1), self._uuid("rect", x0, y0, x1, y1)))

    def clone_power(self, like_ref, new_ref, x, y, angle=0):
        """Add a power symbol: a copy of an existing one on this sheet, with pin (x, y) and a new reference.

        A power symbol only names the net its pin touches, so use it only on a net that already has that name.
        """
        src = self.by_ref(like_ref).node
        if any(it.ref == new_ref for it in self.items):
            raise ValueError("%s already exists" % new_ref)
        text = self.sheet.src(src)
        node = parse(text)
        ox, oy, _ = at_of(node)
        edits = []
        for n in walk(node):
            if n.head == "at" and len(n) >= 3:
                edits.append((n.start, n.end, "(at %s %s%s)" % (fmt(float(n[1]) - ox + x), fmt(float(n[2]) - oy + y), "".join(" " + a for a in n[3:]))))
            elif n.head == "uuid":
                edits.append((n.start, n.end, '(uuid "%s")' % self._uuid("clone", new_ref, len(edits))))
        if angle:
            a = node.get("at")
            edits = [e for e in edits if e[0] != a.start] + [(a.start, a.end, "(at %s %s %s)" % (fmt(x), fmt(y), fmt(angle)))]
        for s, e, new in sorted(edits, reverse=True):
            text = text[:s] + new + text[e:]
        text = text.replace('"%s"' % like_ref, '"%s"' % new_ref)
        self.sheet.append_top(text)

    def place_sheet(self, name, x, y, w, h):
        """Put a hierarchical sheet symbol at (x, y) with size (w, h). Only for sheet symbols without pins."""
        it = next(i for i in self.items if i.kind == "sheet" and i.ref == name)
        assert not it.pts, "sheet %s has pins" % name
        n = it.node
        self.sheet.queue(n.get("at").start, n.get("at").end, "(at %s %s)" % (fmt(x), fmt(y)))
        self.sheet.queue(n.get("size").start, n.get("size").end, "(size %s %s)" % (fmt(w), fmt(h)))
        for p in n.all("property"):
            py = y - 0.7116 if unq(p[1]) == "Sheetname" else y + h + 0.5846
            self.sheet.queue(p.get("at").start, p.get("at").end, "(at %s %s 0)" % (fmt(x), fmt(py)))

    def set_lib_text_size(self, lib_id, size=1.27):
        """Draw the pin names and numbers of one embedded library symbol at the given size."""
        for n in walk_all(self.sheet.lib_symbol(lib_id)):
            if n.head == "size" and len(n) == 3 and float(n[1]) < size:
                self.sheet.queue(n.start, n.end, "(size %s %s)" % (size, size))

    # ---- redrawing a block: strip its wiring, place its symbols, route it again ----

    def strip(self, refs):
        """Delete the wiring of the islands these symbols sit on: wires, junctions, labels, no-connects
        and power symbols. The parts themselves stay. Power symbols and global labels are remembered as
        templates so power() and glabel() can draw new ones in the sheet's own style."""
        self._templates = getattr(self, "_templates", {})
        self._shapes = getattr(self, "_shapes", {})
        for it in self.items:
            if it.kind == "symbol" and it.ref.startswith("#"):
                self._templates.setdefault(it.node.prop("Value"), self.sheet.src(it.node))
            elif it.kind == "global_label":
                self._shapes.setdefault(it.ref, it.node.get("shape")[1])
        doomed = {}
        for ref in refs:
            for it in self.island_of(ref):
                if it.kind != "symbol" or it.ref.startswith("#"):
                    doomed[id(it)] = it
        self.delete(doomed.values())

    def strip_all(self):
        """strip() for the whole sheet: every wire, junction, label, no-connect and power symbol goes."""
        self.strip([])
        self.delete([it for it in self.items if it.pts and it.kind != "sheet" and (it.kind != "symbol" or it.ref.startswith("#"))])

    def place(self, ref, x, y, rot=0, mirror=None):
        """Put a symbol at (x, y) with the given rotation and mirror, and park its Reference and Value
        beside it (the fields stage finds them a clear spot)."""
        assert on_grid(x) and on_grid(y), (ref, x, y)
        it = self.by_ref(ref)
        n = it.node
        at = n.get("at")
        new = "(at %s %s %s)" % (fmt(x), fmt(y), fmt(rot))
        if mirror:
            new += "\n\t\t(mirror %s)" % mirror
        self.sheet.queue(at.start, at.end, new)
        if n.get("mirror") is not None:
            self.sheet.delete(n.get("mirror"))
        self._placed = getattr(self, "_placed", {})
        self._placed[ref] = (x, y, rot, mirror)
        lib = self.sheet.lib_symbol(unq((n.get("lib_name") or n.get("lib_id"))[1]))
        body = [transform(x, y, rot, mirror, px, py) for px, py in lib_extent(lib, unit_of(n))]
        bx1 = max(p[0] for p in body)
        angle = 0 if rot in (0, 180) else 90
        for p in n.all("property"):
            name = unq(p[1])
            if name in ("Reference", "Value"):
                w = 1.1 * len(unq(p[2]))
                fy = y - 1.27 if name == "Reference" else y + 1.27
                self.sheet.queue(p.get("at").start, p.get("at").end, "(at %s %s %s)" % (fmt(round(bx1 + 1.5 + w / 2, 2)), fmt(fy), angle))
                j = p.get("effects").get("justify")
                if j is not None:
                    self.sheet.delete(j)
            else:
                self.sheet.queue(p.get("at").start, p.get("at").end, "(at %s %s 0)" % (fmt(x), fmt(y)))

    def orient(self, ref, x, y, **toward):
        """place() with the rotation and mirror worked out from where pins should point.

        orient("Q5", x, y, p4="up", p1="left") turns Q5 so pin 4 is above its centre and pin 1 left of it.
        """
        n = self.by_ref(ref).node
        lib = self.sheet.lib_symbol(unq((n.get("lib_name") or n.get("lib_id"))[1]))
        at = {num: (px, py) for num, _, px, py, _, _, _ in lib_pins(lib, unit_of(n))}
        test = {"up": lambda d: d[1] < -0.01, "down": lambda d: d[1] > 0.01, "left": lambda d: d[0] < -0.01, "right": lambda d: d[0] > 0.01}
        for mirror in (None, "x", "y"):
            for rot in (0, 90, 180, 270):
                if all(test[way](transform(0, 0, rot, mirror, *at[key[1:]])) for key, way in toward.items()):
                    self.place(ref, x, y, rot, mirror)
                    return
        raise ValueError("no orientation of %s gives %s" % (ref, toward))

    def pin(self, ref, number):
        """Where a pin's connection point is, after any place() in this session."""
        n = self.by_ref(ref).node
        lib = self.sheet.lib_symbol(unq((n.get("lib_name") or n.get("lib_id"))[1]))
        placed = getattr(self, "_placed", {}).get(ref)
        for num, _, px, py, _, _, _ in lib_pins(lib, unit_of(n)):
            if num == str(number):
                if placed:
                    return transform(*placed, px, py)
                return transform(*sym_transform(n), px, py)
        raise KeyError("%s.%s" % (ref, number))

    def power(self, value, x, y, rot=0):
        """A power symbol (GND, +3V3, PWR_FLAG) with its pin at (x, y), drawn from the sheet's own template."""
        self._npower = getattr(self, "_npower", 0) + 1
        ref = "#PWR%d%03d" % (self.power_base, self._npower)
        node = parse(self._templates[value])
        text = self._templates[value]
        lib = self.sheet.lib_symbol(unq((node.get("lib_name") or node.get("lib_id"))[1]))
        px, py = lib_pins(lib, 1)[0][2:4]
        ox, oy = transform(0, 0, rot, None, px, py)  # the pin is not at the origin of every power symbol
        ax, ay = round(x - ox, 4), round(y - oy, 4)
        edits = []
        for n in walk(node):
            if n is node.get("at"):
                edits.append((n.start, n.end, "(at %s %s %s)" % (fmt(ax), fmt(ay), fmt(rot))))
            elif n.head == "mirror":
                edits.append((n.start, n.end, ""))
            elif n.head == "at" and len(n) >= 3:
                edits.append((n.start, n.end, "(at %s %s 0)" % (fmt(x), fmt(y + (3.81 if rot == 0 else -3.81) * (1 if value == "GND" else -1)))))
            elif n.head == "uuid":
                edits.append((n.start, n.end, '(uuid "%s")' % self._uuid("power", ref, len(edits))))
            elif n.head == "justify":
                edits.append((n.start, n.end, ""))
        for st, en, new in sorted(edits, reverse=True):
            text = text[:st] + new + text[en:]
        old_ref = node.prop("Reference")
        text = text.replace('"%s"' % old_ref, '"%s"' % ref)
        self.sheet.append_top(text)
        self._points = getattr(self, "_points", [])
        self._points.append((x, y))

    def glabel(self, name, x, y, angle=0):
        """A global label with its connection point at (x, y). angle 0 reads to the right of the point, 180 to the left."""
        just = "left" if angle in (0, 90) else "right"
        shape = self._shapes.get(name, "bidirectional")
        self.sheet.append_top(
            "(global_label \"%s\"\n\t\t(shape %s)\n\t\t(at %s %s %s)\n\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1.27 1.27)\n\t\t\t)\n"
            "\t\t\t(justify %s)\n\t\t)\n\t\t(uuid \"%s\")\n"
            "\t\t(property \"Intersheetrefs\" \"${INTERSHEET_REFS}\"\n\t\t\t(at %s %s 0)\n\t\t\t(hide yes)\n\t\t\t(show_name no)\n"
            "\t\t\t(do_not_autoplace no)\n\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t\t(justify %s)\n\t\t\t)\n\t\t)\n\t)"
            % (name, shape, fmt(x), fmt(y), fmt(angle), just, self._uuid("glabel", name, x, y), fmt(x), fmt(y), just))
        self._points = getattr(self, "_points", [])
        self._points.append((x, y))

    def route(self, *pts):
        """A wire through the points; consecutive points must share x or y. Use wire() for explicit corners."""
        pts = [tuple(round(v, 2) for v in p) for p in pts]
        for p in pts:
            assert on_grid(p[0]) and on_grid(p[1]), ("off grid", p)
        self.add_wire(*pts)
        self._wires = getattr(self, "_wires", [])
        self._wires += [(a, b) for a, b in zip(pts, pts[1:]) if a != b]

    def junctions(self):
        """Add a junction wherever routed wires need one: three or more wire ends at a point, or a wire end,
        pin, label or power symbol landing on the middle of a routed wire."""
        wires = getattr(self, "_wires", [])
        ends = {}
        for a, b in wires:
            for p in (a, b):
                ends[p] = ends.get(p, 0) + 1
        pins = {tuple(round(v, 4) for v in p) for p in getattr(self, "_points", [])}
        points = set(ends) | pins
        for ref in getattr(self, "_placed", {}):
            n = self.by_ref(ref).node
            lib = self.sheet.lib_symbol(unq((n.get("lib_name") or n.get("lib_id"))[1]))
            for num, _, px, py, _, _, _ in lib_pins(lib, unit_of(n)):
                pins.add(tuple(round(v, 4) for v in transform(*self._placed[ref], px, py)))
        points |= pins
        done = set()
        for p in sorted(points):
            mid = any(on_segment(p, a, b) and p not in (a, b) for a, b in wires)
            tee = ends.get(p, 0) >= 3 or (ends.get(p, 0) == 2 and p in pins)
            if (mid or tee) and p not in done:
                done.add(p)
                self.add_junction(*p)

    def hide_lib_pin_text(self, lib_id):
        """Stop drawing pin names and numbers on one embedded library symbol (a two-pin part needs neither)."""
        lib = self.sheet.lib_symbol(lib_id)
        assert lib.get("pin_numbers") is None and lib.get("pin_names") is None, lib_id
        first = lib.get("exclude_from_sim")
        self.sheet.queue(first.start, first.start, "(pin_numbers\n\t\t\t\t(hide yes)\n\t\t\t)\n\t\t\t(pin_names\n\t\t\t\t(offset 0.762)\n\t\t\t\t(hide yes)\n\t\t\t)\n\t\t\t")

    def set_label(self, name, old_xy, x, y, angle):
        """Slide a label to another point of the wire it names. The caller picks a point on the same wire."""
        it = next(i for i in self.items if i.kind.endswith("label") and i.ref == name and i.pts == [old_xy])
        self.sheet.delete(it.node)
        self.add_label(name, x, y, angle)

    def set_paper(self, size):
        paper = self.sheet.root.get("paper")
        self.sheet.queue(paper.start, paper.end, '(paper "%s")' % size)

    def note(self, starts):
        """The one text note whose text starts with this string."""
        found = [it for it in self.items if it.kind == "text" and it.ref.replace("\\n", "\n").startswith(starts)]
        if len(found) != 1:
            raise KeyError("%d notes start with %r" % (len(found), starts))
        return found[0]

    def put(self, starts, x, y):
        """Set the anchor of a text note. Notes carry no connectivity, so any coordinate is safe."""
        at = self.note(starts).node.get("at")
        self.sheet.queue(at.start, at.end, "(at %s %s 0)" % (fmt(x), fmt(y)))

    def delete(self, items):
        for it in items:
            self.sheet.delete(it.node)

    def graphics(self):
        return [it for it in self.items if it.kind in GRAPHIC and it.kind != "text"]

    def commit(self):
        self.sheet.commit()
        self.load()


KICAD_CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"


def pin_nets(board_dir):
    """{(ref, pin number): net name} for the whole project, exported from the sheets as they are now."""
    import subprocess
    import tempfile
    import xml.etree.ElementTree as ET
    root = [f for f in os.listdir(board_dir) if f.endswith(".kicad_pro")][0][:-10] + ".kicad_sch"
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "netlist.xml")
        subprocess.run([KICAD_CLI, "sch", "export", "netlist", "--format", "kicadxml", "-o", out, os.path.join(board_dir, root)],
                       check=True, capture_output=True)
        nets = ET.parse(out).getroot().find("nets")
        return {(n.get("ref"), n.get("pin")): net.get("name") for net in nets for n in net.findall("node")}


def transform(x, y, rot, mirror, px, py):
    """Library point (y up) -> sheet point for a symbol at (x, y) with this rotation and mirror.

    KiCad rotates first and mirrors second: (mirror x) flips the turned symbol top to bottom,
    (mirror y) flips it left to right. sch.pin_world mirrors first, which is only the same at 0 and 180.
    """
    t = math.radians(-rot)
    c, s = round(math.cos(t), 9), round(math.sin(t), 9)
    wx, wy = px * c + py * s, px * s - py * c
    if mirror == "x":
        wy = -wy
    elif mirror == "y":
        wx = -wx
    return round(x + wx, 4), round(y + wy, 4)


def sym_transform(node):
    x, y, rot = at_of(node)
    m = node.get("mirror")
    return x, y, rot, (m[1] if m is not None else None)


def on_segment(p, a, b):
    return min(a[0], b[0]) - 1e-6 <= p[0] <= max(a[0], b[0]) + 1e-6 and min(a[1], b[1]) - 1e-6 <= p[1] <= max(a[1], b[1]) + 1e-6 \
        and abs((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) < 1e-6


def walk(node):
    """The node and every nested node that carries a sheet coordinate, skipping instance data."""
    yield node
    for c in node:
        if hasattr(c, "head") and c.head not in ("instances", "lib_symbols"):
            yield from walk(c)


def walk_all(node):
    yield node
    for c in node:
        if hasattr(c, "head"):
            yield from walk_all(c)


if __name__ == "__main__":
    lay = Layout(sys.argv[1])
    for its in sorted(lay.islands(), key=lambda its: (lay.bbox(its)[1], lay.bbox(its)[0])):
        b = lay.bbox(its)
        refs = sorted({i.ref for i in its if i.kind == "symbol" and not i.ref.startswith("#")})
        labels = sorted({i.ref for i in its if i.kind.endswith("label")})
        print("%7.2f %7.2f %7.2f %7.2f  n=%-3d %s | %s" % (b + (len(its), " ".join(refs), " ".join(labels))))
