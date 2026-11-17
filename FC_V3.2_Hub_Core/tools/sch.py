"""Minimal KiCad 10 schematic s-expression lever: parse with byte spans, query, splice.

Edits are text splices on the original file so untouched content keeps KiCad's formatting.
"""
import math
import re
import uuid as _uuid

TOK = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+')


class Node(list):
    """List of children (str atoms or Node); .start/.end are byte offsets in the source."""
    start = 0
    end = 0

    @property
    def head(self):
        return self[0] if self and isinstance(self[0], str) else None

    def all(self, name):
        return [c for c in self if isinstance(c, Node) and c.head == name]

    def get(self, name):
        for c in self:
            if isinstance(c, Node) and c.head == name:
                return c
        return None

    def prop(self, key):
        for c in self.all("property"):
            if unq(c[1]) == key:
                return unq(c[2])
        return None


def unq(a):
    return a[1:-1].replace('\\"', '"') if a.startswith('"') else a


def parse(text):
    stack, root = [], None
    for m in TOK.finditer(text):
        t = m.group(0)
        if t == "(":
            n = Node()
            n.start = m.start()
            if stack:
                stack[-1].append(n)
            stack.append(n)
        elif t == ")":
            n = stack.pop()
            n.end = m.end()
            if not stack:
                root = n
        else:
            stack[-1].append(t)
    return root


def new_uuid():
    return str(_uuid.uuid4())


class Sheet:
    def __init__(self, path):
        self.path = path
        self.text = open(path).read()
        self.reparse()
        self.edits = []

    def reparse(self):
        self.root = parse(self.text)

    def items(self, name):
        return self.root.all(name)

    def symbols(self):
        return self.root.all("symbol")

    def sym(self, ref):
        for s in self.symbols():
            if s.prop("Reference") == ref:
                return s
        raise KeyError(ref)

    def lib_symbol(self, lib_id):
        for s in self.root.get("lib_symbols").all("symbol"):
            if unq(s[1]) == lib_id:
                return s
        raise KeyError(lib_id)

    def src(self, node):
        return self.text[node.start:node.end]

    def queue(self, start, end, new):
        self.edits.append((start, end, new))

    def delete(self, node):
        # remove the node plus its leading indentation/newline
        s = node.start
        while s > 0 and self.text[s - 1] in "\t ":
            s -= 1
        if s > 0 and self.text[s - 1] == "\n":
            s -= 1
        self.queue(s, node.end, "")

    def append_top(self, sexpr_text):
        """Insert before sheet_instances/embedded_fonts or the final paren."""
        anchor = None
        for name in ("sheet_instances", "embedded_fonts"):
            n = self.root.get(name)
            if n is not None:
                anchor = n.start
                break
        if anchor is None:
            anchor = self.root.end - 1
        self.queue(anchor, anchor, sexpr_text.strip() + "\n\t")

    def commit(self):
        for s, e, new in sorted(self.edits, key=lambda x: (x[0], x[1]), reverse=True):
            self.text = self.text[:s] + new + self.text[e:]
        self.edits = []
        open(self.path, "w").write(self.text)
        self.reparse()


def at_of(node):
    a = node.get("at")
    x, y = float(a[1]), float(a[2])
    r = float(a[3]) if len(a) > 3 else 0.0
    return x, y, r


def lib_pins(lib_sym, unit=None):
    """Yield (number, name, x, y, angle, length) for pins of a lib symbol (sub-units included)."""
    out = []
    subs = lib_sym.all("symbol")
    for sub in subs:
        m = re.match(r'.*_(\d+)_(\d+)$', unq(sub[1]))
        u = int(m.group(1)) if m else 0
        if unit is not None and u not in (0, unit):
            continue
        for p in sub.all("pin"):
            x, y, ang = at_of(p)
            ln = float(p.get("length")[1])
            out.append((unq(p.get("number")[1]), unq(p.get("name")[1]), x, y, ang, ln, unq(p[1])))
    return out


def pin_world(sym_inst, px, py):
    """Library pin coordinate (y up) -> schematic coordinate (y down) for a placed symbol."""
    x, y, r = at_of(sym_inst)
    mir = sym_inst.get("mirror")
    py = -py
    if mir is not None:
        if mir[1] == "x":
            py = -py
        elif mir[1] == "y":
            px = -px
    t = math.radians(-r)  # KiCad rotation is counter-clockwise on screen
    c, s = round(math.cos(t), 9), round(math.sin(t), 9)
    wx, wy = px * c - py * s, px * s + py * c
    return round(x + wx, 4), round(y + wy, 4)


def pin_out_dir(sym_inst, ang):
    """Unit vector pointing from the pin connection point away from the body."""
    x, y, r = at_of(sym_inst)
    a = (ang + 180.0) % 360.0  # pin angle points toward the body
    dx, dy = round(math.cos(math.radians(a)), 6), -round(math.sin(math.radians(a)), 6)
    mir = sym_inst.get("mirror")
    if mir is not None:
        if mir[1] == "x":
            dy = -dy
        elif mir[1] == "y":
            dx = -dx
    t = math.radians(-r)
    c, s = round(math.cos(t), 9), round(math.sin(t), 9)
    return round(dx * c - dy * s, 6), round(dx * s + dy * c, 6)


def fmt(v):
    v = round(v, 4)
    return str(int(v)) if v == int(v) else repr(v)


def wire(x1, y1, x2, y2):
    return (f'(wire\n\t\t(pts\n\t\t\t(xy {fmt(x1)} {fmt(y1)}) (xy {fmt(x2)} {fmt(y2)})\n\t\t)\n'
            f'\t\t(stroke\n\t\t\t(width 0)\n\t\t\t(type default)\n\t\t)\n\t\t(uuid "{new_uuid()}")\n\t)')


def label(name, x, y, angle, kind="label", shape="passive"):
    just = "left" if angle in (0, 90) else "right"
    shape_s = f"\n\t\t(shape {shape})" if kind == "global_label" else ""
    return (f'({kind} "{name}"{shape_s}\n\t\t(at {fmt(x)} {fmt(y)} {fmt(angle)})\n'
            f'\t\t(fields_autoplaced yes)\n\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1.27 1.27)\n\t\t\t)\n'
            f'\t\t\t(justify {just})\n\t\t)\n\t\t(uuid "{new_uuid()}")\n\t)')


def no_connect(x, y):
    return f'(no_connect\n\t\t(at {fmt(x)} {fmt(y)})\n\t\t(uuid "{new_uuid()}")\n\t)'


def text_note(body, x, y, size=1.27):
    b = body.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return (f'(text "{b}"\n\t\t(exclude_from_sim no)\n\t\t(at {fmt(x)} {fmt(y)} 0)\n'
            f'\t\t(effects\n\t\t\t(font\n\t\t\t\t(size {size} {size})\n\t\t\t)\n\t\t\t(justify left top)\n\t\t)\n'
            f'\t\t(uuid "{new_uuid()}")\n\t)')
