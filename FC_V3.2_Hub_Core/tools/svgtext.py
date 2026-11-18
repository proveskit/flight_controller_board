"""Read a kicad-cli schematic SVG back into geometry: every drawn text with its true bounding box,
and every non-text line segment (wires, symbol bodies, label outlines, note boxes).

kicad-cli plots text as stroked glyph paths in sheet millimetres, so the bounding boxes here are
what a reader sees, not an estimate from font metrics.
"""
import re

WIRE, BODY, NOTE = "#009600", "#840000", "#0000C2"
PT = 4.0 / 3.0  # svg font-size / schematic text size

TOKEN = re.compile(
    r'<g class="stroked-text"><desc>(?P<desc>.*?)</desc>(?P<glyphs>.*?)</g>'
    r'|<g transform="rotate\((?P<rot>[-0-9.]+) [-0-9. ]+\)">'
    r'|<text [^>]*?font-size="(?P<fs>[0-9.]+)"'
    r'|<g style="(?P<style>[^"]*)"'
    r'|<path (?:style="(?P<pstyle>[^"]*)"\s*)?d="(?P<path>[^"]*)"'
    r'|<rect x="(?P<rx>[-0-9.]+)" y="(?P<ry>[-0-9.]+)" width="(?P<rw>[0-9.]+)" height="(?P<rh>[0-9.]+)"'
    r'|<circle cx="(?P<cx>[-0-9.]+)" cy="(?P<cy>[-0-9.]+)" r="(?P<cr>[0-9.]+)"',
    re.S)
NUM = re.compile(r'-?\d+\.?\d*')
ENT = {"&lt;": "<", "&gt;": ">", "&amp;": "&", "&quot;": '"', "&apos;": "'"}


def _points(d):
    """Vertices of an M/L/A/Z path. Arc flags are dropped, so an arc counts as its chord."""
    pts = []
    for cmd, body in re.findall(r'([MLAZ])([^MLAZ]*)', d):
        n = [float(v) for v in NUM.findall(body)]
        if cmd in "ML":
            pts += list(zip(n[0::2], n[1::2]))
        elif cmd == "A" and len(n) >= 7:
            pts.append((n[5], n[6]))
        elif cmd == "Z" and pts:
            pts.append(pts[0])
    return pts


class Text:
    def __init__(self, s, box, color, rot, size, order):
        self.s, self.box, self.color, self.rot, self.size, self.order = s, box, color, rot, size, order

    @property
    def center(self):
        x0, y0, x1, y1 = self.box
        return (x0 + x1) / 2, (y0 + y1) / 2

    def __repr__(self):
        return "%r@(%.1f,%.1f %.1fx%.1f)" % ((self.s,) + self.center + (self.box[2] - self.box[0], self.box[3] - self.box[1]))


class Drawing:
    """texts: [Text]; segs: [(x0,y0,x1,y1,color)]; fills: filled body rects; size: (w,h) in mm."""

    def __init__(self, path):
        svg = open(path).read()
        m = re.search(r'viewBox="[0-9.]+ [0-9.]+ ([0-9.]+) ([0-9.]+)"', svg)
        self.size = float(m.group(1)), float(m.group(2))
        self.texts, self.segs, self.fills = [], [], []
        color, fill, rot, fs = None, None, 0.0, 1.27 * PT
        pending_rot = None
        seen = set()
        for m in TOKEN.finditer(svg):
            if m.group("style") is not None:
                st = m.group("style")
                c = re.search(r'stroke:(#[0-9A-Fa-f]{6})', st)
                f = re.search(r'fill:(#[0-9A-Fa-f]{6})', st)
                color = c.group(1).upper() if c else None
                fill = f.group(1).upper() if f else None
            elif m.group("rot") is not None:
                pending_rot = float(m.group("rot"))
            elif m.group("fs") is not None:
                fs = float(m.group("fs"))
                rot, pending_rot = (pending_rot or 0.0), None
            elif m.group("desc") is not None:
                pts = [p for d in re.findall(r'd="([^"]*)"', m.group("glyphs")) for p in _points(d)]
                s = m.group("desc")
                for k, v in ENT.items():
                    s = s.replace(k, v)
                if pts:
                    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                    box = (min(xs), min(ys), max(xs), max(ys))
                    key = (s,) + tuple(round(v, 2) for v in box)
                    if key not in seen:  # kicad-cli plots some symbol fields twice
                        seen.add(key)
                        self.texts.append(Text(s, box, color, rot, fs / PT, len(self.texts)))
            elif m.group("path") is not None:
                pts = _points(m.group("path"))
                c = color
                if m.group("pstyle") is not None:  # polygons (label outlines, symbol shapes) carry their own style
                    own = re.search(r'stroke:(#[0-9A-Fa-f]{6})', m.group("pstyle"))
                    c = own.group(1).upper() if own else None
                    if "fill:#FFFFC2" in m.group("pstyle") and pts:
                        xs, ys = [q[0] for q in pts], [q[1] for q in pts]
                        if len(set(xs)) <= 2 and len(set(ys)) <= 2:  # an axis-aligned filled rectangle
                            self.fills.append((min(xs), min(ys), max(xs), max(ys)))
                if c:
                    for a, b in zip(pts, pts[1:]):
                        self.segs.append((a[0], a[1], b[0], b[1], c))
            elif m.group("rx") is not None:
                x, y, w, h = (float(m.group(k)) for k in ("rx", "ry", "rw", "rh"))
                if fill == "#FFFFC2":
                    self.fills.append((x, y, x + w, y + h))
                elif color:
                    for a, b in (((x, y), (x + w, y)), ((x + w, y), (x + w, y + h)), ((x + w, y + h), (x, y + h)), ((x, y + h), (x, y))):
                        self.segs.append((a[0], a[1], b[0], b[1], color))

    @property
    def frame(self):
        w, h = self.size
        return 12.0, 12.0, w - 12.0, h - 12.0

    @property
    def title_block(self):
        w, h = self.size
        return w - 12.0 - 108.0, h - 12.0 - 32.0, w - 12.0, h - 12.0

    def is_frame_text(self, t):
        """The worksheet (border zone letters, title block) is plotted first and ends with its 'Sheet:' line."""
        return t.order <= self.last_frame_text

    @property
    def last_frame_text(self):
        i = next(t.order for t in self.texts if t.s.startswith("Sheet: /"))
        tb = self.title_block
        while i + 1 < len(self.texts) and self.texts[i + 1].color == BODY and self.texts[i + 1].rot == 0 \
                and inside(self.texts[i + 1].box, tb):
            i += 1  # title-block comment lines
        return i

    def sheet_texts(self):
        return [t for t in self.texts if not self.is_frame_text(t)]

    def sheet_file(self):
        return next(t.s[6:] for t in self.texts if t.s.startswith("File: "))


def inside(a, b):
    return a[0] >= b[0] and a[1] >= b[1] and a[2] <= b[2] and a[3] <= b[3]


def shrink(b, d):
    x0, y0, x1, y1 = b
    dx, dy = min(d, (x1 - x0) / 2.01), min(d, (y1 - y0) / 2.01)
    return x0 + dx, y0 + dy, x1 - dx, y1 - dy


def boxes_overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def seg_hits_box(s, b):
    """Liang-Barsky: does segment s cross the open rectangle b."""
    x0, y0, x1, y1 = s[:4]
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0 - b[0]), (dx, b[2] - x0), (-dy, y0 - b[1]), (dy, b[3] - y0)):
        if p == 0:
            if q <= 0:
                return False
        else:
            r = q / p
            if p < 0:
                t0 = max(t0, r)
            else:
                t1 = min(t1, r)
            if t0 >= t1:
                return False
    return True
