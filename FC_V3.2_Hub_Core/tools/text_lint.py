"""Count text a reader cannot read, per sheet, from the plotted SVG plus the schematic source.

Usage: text_lint.py RUN_DIR [--list] [--json OUT]
RUN_DIR is a kv.py run that has been rendered (RUN/render/sch/*.svg, RUN/src/*.kicad_sch).

Categories (one text can fall in several):
  overlap      its box overlaps another text's box
  on_wire      a wire runs through it
  on_graphic   a symbol outline, label outline or note box runs through it, or a note or label sits on a filled body
  off_sheet    outside the drawing frame, or on the title block
  upside_down  drawn at an angle other than 0 or 90 (reads from the bottom or from the right)
  undersize    smaller than the 1.27 mm sheet default
  stray_field  a symbol field other than Reference or Value left visible (from the source)
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sch import Sheet, unq
from svgtext import WIRE, Drawing, boxes_overlap, inside, seg_hits_box, shrink

CATS = ["overlap", "on_wire", "on_graphic", "off_sheet", "upside_down", "undersize", "stray_field"]
DEFAULT_SIZE = 1.27
SHOWN = {"Reference", "Value", "Sheetname", "Sheetfile"}
ANNOTATION = {("L1", "Description"), ("L4", "Description"), ("L5", "Description")}  # inductance, drawn on purpose
MARGIN = 0.2  # mm of slack so text that only touches its own wire or outline is not counted


def stray_fields(sheet_path):
    out = []
    sh = Sheet(sheet_path)
    for s in sh.symbols():
        for p in s.all("property"):
            name, value = unq(p[1]), unq(p[2])
            hidden = p.get("hide") is not None or (p.get("effects") is not None and p.get("effects").get("hide") is not None)
            if name not in SHOWN and value and not hidden and (s.prop("Reference"), name) not in ANNOTATION:
                out.append((s.prop("Reference"), name, value))
    return out


def lint(svg_path, src_dir):
    d = Drawing(svg_path)
    texts = d.sheet_texts()
    hits = {c: [] for c in CATS}
    fx0, fy0, fx1, fy1 = d.frame

    def on_frame(x, y):
        return x <= fx0 + 1e-6 or x >= fx1 - 1e-6 or y <= fy0 + 1e-6 or y >= fy1 - 1e-6

    # the border and its ticks lie on the frame or outside it; text there is already counted as off_sheet
    drawn = [s for s in d.segs if not (on_frame(s[0], s[1]) and on_frame(s[2], s[3]))]
    body_segs = [s for s in drawn if s[4] != WIRE]
    wire_segs = [s for s in drawn if s[4] == WIRE]
    boxes = [shrink(t.box, MARGIN) for t in texts]
    for i, t in enumerate(texts):
        b = boxes[i]
        if any(j != i and boxes_overlap(b, boxes[j]) for j in range(len(texts))):
            hits["overlap"].append(t)
        if any(seg_hits_box(s, b) for s in wire_segs):
            hits["on_wire"].append(t)
        if any(seg_hits_box(s, b) for s in body_segs) or \
           (t.color != "#006464" and t.color != "#A90000" and any(boxes_overlap(b, f) for f in d.fills)):
            hits["on_graphic"].append(t)
        if not inside(t.box, d.frame) or boxes_overlap(t.box, d.title_block):
            hits["off_sheet"].append(t)
        if t.rot not in (0.0, -90.0):
            hits["upside_down"].append(t)
        if t.size < DEFAULT_SIZE - 0.01:
            hits["undersize"].append(t)
    name = d.sheet_file()
    hits["stray_field"] = stray_fields(os.path.join(src_dir, name))
    return name, len(texts), hits


def main():
    run = sys.argv[1]
    rows = {}
    for svg in sorted(glob.glob(os.path.join(run, "render", "sch", "*.svg"))):
        name, n, hits = lint(svg, os.path.join(run, "src"))
        rows[name] = {"texts": n, **{c: len(hits[c]) for c in CATS}}
        flagged = {id(t) for c in CATS[:-1] for t in hits[c]}
        rows[name]["any"] = len(flagged) + len(hits["stray_field"])
        if "--list" in sys.argv:
            for c in CATS:
                for t in hits[c]:
                    print(name, c, t)
    cols = ["texts"] + CATS + ["any"]
    print("%-28s" % "sheet" + "".join("%12s" % c for c in cols))
    total = dict.fromkeys(cols, 0)
    for name, r in rows.items():
        print("%-28s" % name + "".join("%12d" % r[c] for c in cols))
        for c in cols:
            total[c] += r[c]
    print("%-28s" % "TOTAL" + "".join("%12d" % total[c] for c in cols))
    if "--json" in sys.argv:
        json.dump(rows, open(sys.argv[sys.argv.index("--json") + 1], "w"), indent=1)


if __name__ == "__main__":
    main()
