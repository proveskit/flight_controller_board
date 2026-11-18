#!/usr/bin/env python3
"""Generate a 3D model (STEP + KiCad VRML) of the G-NiceRF LoRa1121F33-2G4 module.

Coordinates follow the KiCad footprint NiceRF_LoRa1121F33.kicad_mod:
origin = footprint origin (module centre), +X toward the antenna end (pins 9/10),
+Z up from the host board top. KiCad 3D model space is Y-up while footprint Y is
screen-down, so footprint y values are placed at model y = -y (helper my()).

Dimension sources (datasheet Rev 1.3, section 9 "Mechanism Dimension", page 6):
  body 39.00 x 21.00 mm, overall height 3.30 mm, castellation hole 0.80 mm,
  first pin 3.78 mm from end, pitch 3.93 mm, bottom pad 1.60 x 1.80 mm,
  bottom exposed pads 5.50 x 5.51 (15.36 / 3.22 from edges) and 4.09 x 2.71
  (8.44 / 4.82 from edges).
Estimates (read off the drawing proportions, not dimensioned): PCB thickness,
shield-can outline and notches, IPEX positions, top castellation pad size.

Rerun:  <venv>/bin/python gen_lora1121f33_3d.py [--outdir DIR]
"""
import argparse
import os

import cadquery as cq

# ---- dimensions (mm) --------------------------------------------------------
L, W = 39.0, 21.0                 # p.6
H_TOTAL = 3.30                    # p.6 side view
T_PCB = 1.0                       # estimate (side view band ~0.9 mm)
CU = 0.035                        # copper/plating thickness (cosmetic)
PITCH = 3.93                      # p.6
FIRST = 3.78                      # p.6, pin centre from short edge
N_SIDE = 9
HOLE_D = 0.80                     # p.6 castellation hole
PLATE = 0.05                      # barrel plating wall (cosmetic)
BOT_PAD = (1.60, 1.80)            # p.6, width x depth from edge
TOP_PAD = (1.20, 0.90)            # estimate (top-view ring size)

# shield can (estimates from top-view proportions, p.6)
CAN_X0, CAN_X1 = -19.35, 19.40
CAN_Y = 9.40                      # half-width
NOTCH_X = 15.50                   # can notched for IPEX at x > NOTCH_X ...
NOTCH_Y = 5.90                    # ... and |y| > NOTCH_Y
CAN_R = 0.30

# IPEX (U.FL) receptacles, estimates from top view
IPEX = [(18.20, -8.45), (18.20, 8.45)]

def my(y_fp):
    """Footprint y (screen-down) -> KiCad 3D model y (up)."""
    return -y_fp


PIN_X = [-L / 2 + FIRST + k * PITCH for k in range(N_SIDE)]   # pins 1..9 (y=+), 18..10 (y=-)

# pin names from the bottom view (p.6), mapped to footprint numbering
NAMES_POS_Y = ["VCC", "GND", "GND", "GND", "CE", "GND", "GND", "GND", "ANT_2G4"]   # pins 1..9
NAMES_NEG_Y = ["IRQ", "RESET", "MISO", "MOSI", "BUSY", "NSS", "SCK", "GND", "ANT"]  # pins 18..10

FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"

COL = {
    "pcb": (0.07, 0.17, 0.45),
    "gold": (0.86, 0.68, 0.30),
    "can": (0.66, 0.67, 0.69),
    "ink": (0.42, 0.42, 0.44),
    "silk": (0.95, 0.95, 0.95),
    "plastic": (0.90, 0.85, 0.70),
    "tin": (0.75, 0.75, 0.77),
}


def box(x0, x1, y0, y1, z0, z1):
    return (cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False)
            .translate((x0, y0, z0)))


def cyl(x, y, r, z0, z1):
    return cq.Workplane("XY").workplane(offset=z0).center(x, y).circle(r).extrude(z1 - z0)


def castellation_sites():
    for x in PIN_X:
        for s in (1, -1):
            yield x, s * W / 2, s


def build_pcb():
    body = box(-L / 2, L / 2, -W / 2, W / 2, CU, T_PCB - CU)
    for x, y, _ in castellation_sites():
        body = body.cut(cyl(x, y, HOLE_D / 2 + PLATE, 0, T_PCB))
    return body


def build_gold():
    r = HOLE_D / 2
    clip = box(-L / 2, L / 2, -W / 2, W / 2, -1, 5)
    g = None

    def add(a, b):
        return b if a is None else a.union(b)

    for x, y, s in castellation_sites():
        barrel = cyl(x, y, r + PLATE, 0, T_PCB).cut(cyl(x, y, r, 0, T_PCB)).intersect(clip)
        bw, bd = BOT_PAD
        ye = y - s * bd
        bot = box(x - bw / 2, x + bw / 2, min(y, ye), max(y, ye), 0, CU).cut(cyl(x, y, r, -1, 2))
        tw, td = TOP_PAD
        ye = y - s * td
        top = box(x - tw / 2, x + tw / 2, min(y, ye), max(y, ye), T_PCB - CU, T_PCB).cut(cyl(x, y, r, -1, 2))
        g = add(g, barrel.union(bot).union(top))

    # bottom exposed pads (p.6). Bottom view is mirrored in x: fp_x = L/2 - x_bv.
    # Footprint y: pad A spans -W/2+3.22 .. +5.51, pad B spans W/2-4.82-2.71 .. W/2-4.82.
    g = g.union(box(L / 2 - (15.36 + 5.50), L / 2 - 15.36, my(-W / 2 + 3.22 + 5.51), my(-W / 2 + 3.22), 0, CU))
    g = g.union(box(L / 2 - (8.44 + 4.09), L / 2 - 8.44, my(W / 2 - 4.82), my(W / 2 - 4.82 - 2.71), 0, CU))

    # IPEX land pads on the top side
    for xc, yc in IPEX:
        g = g.union(box(xc - 1.75, xc - 0.95, yc - 0.5, yc + 0.5, T_PCB - CU, T_PCB))       # signal
        for dy in (-1.3, 1.3):
            y0 = max(-W / 2 + 0.05, min(W / 2 - 0.05 - 0.75, yc + dy - 0.375))
            g = g.union(box(xc - 1.1, xc + 1.1, y0, y0 + 0.75, T_PCB - CU, T_PCB))       # ground
        # metal shell parts of the receptacle
        g = g.union(box(xc - 1.3, xc + 1.3, yc - 1.0, yc + 1.0, T_PCB, T_PCB + 0.10))
        g = g.union(cyl(xc, yc, 1.0, T_PCB + 0.10, T_PCB + 1.25).cut(cyl(xc, yc, 0.8, T_PCB, T_PCB + 2)))
        g = g.union(cyl(xc, yc, 0.22, T_PCB + 0.60, T_PCB + 1.00))
    return g


def build_plastic():
    p = None
    for xc, yc in IPEX:
        part = box(xc - 1.0, xc + 1.0, yc - 1.0, yc + 1.0, T_PCB + 0.10, T_PCB + 0.40)
        part = part.cut(cyl(xc, yc, 1.0, T_PCB, T_PCB + 1)).union(cyl(xc, yc, 0.8, T_PCB + 0.10, T_PCB + 0.60))
        p = part if p is None else p.union(part)
    return p


def build_tin():
    """Small tinned oval marks seen on the bottom view."""
    t = None
    for x, y in [(-17.9, -9.05), (-17.9, 9.15), (6.1, 9.15)]:  # footprint coords
        o = cq.Workplane("XY").center(x, my(y)).slot2D(1.0, 0.5).extrude(CU)
        t = o if t is None else t.union(o)
    return t


def can_outline():
    pts = [(CAN_X0, -CAN_Y), (NOTCH_X, -CAN_Y), (NOTCH_X, -NOTCH_Y), (CAN_X1, -NOTCH_Y),
           (CAN_X1, NOTCH_Y), (NOTCH_X, NOTCH_Y), (NOTCH_X, CAN_Y), (CAN_X0, CAN_Y)]
    return cq.Workplane("XY").workplane(offset=T_PCB - CU).polyline(pts).close()


def text_solid(txt, size, x, y, z, depth, angle=0.0, mirror=False):
    t = (cq.Workplane("XY").text(txt, size, depth, fontPath=FONT, halign="center", valign="center")
         .rotate((0, 0, 0), (0, 0, 1), angle))
    if mirror:
        t = t.mirror("YZ")
    return t.translate((x, y, z))


def build_can_and_ink(with_text=True):
    can = can_outline().extrude(H_TOTAL - (T_PCB - CU))
    try:
        can = can.edges("|Z").fillet(CAN_R)
        can = can.faces(">Z").edges().fillet(0.25)
    except Exception as exc:  # fillets are cosmetic
        print("can fillet skipped:", exc)
    ink = None
    if with_text:
        d = 0.02
        ink = text_solid("LoRa1121F33-2G4", 2.7, 0.25, my(-1.65), H_TOTAL - d, d)
        ink = ink.union(text_solid("G-NiceRF®", 1.9, -0.8, my(2.8), H_TOTAL - d, d))
        can = can.cut(ink)
    return can, ink


def build_silk():
    """Bottom silkscreen: pin names and module name, readable when viewed from below."""
    z0, d = CU - 0.015, 0.015
    s = None

    def add(a, b):
        return b if a is None else a.union(b)

    for x, name in zip(PIN_X, NAMES_POS_Y):
        s = add(s, text_solid(name, 0.55, x, my(8.4 - 0.19 * len(name)), z0, d, angle=90, mirror=True))
    for x, name in zip(PIN_X, NAMES_NEG_Y):
        if name in ("NSS", "BUSY"):  # printed small and horizontal above the exposed pad (p.6)
            s = add(s, text_solid(name, 0.40, x, my(-8.25), z0, d, mirror=True))
        else:
            s = add(s, text_solid(name, 0.55, x, my(-8.4 + 0.19 * len(name)), z0, d, angle=90, mirror=True))
    s = add(s, text_solid("LoRa1121F33-2G4", 0.7, 5.2, my(-1.1), z0, d, mirror=True))
    s = add(s, text_solid("V1.0", 0.7, 5.2, my(-0.1), z0, d, mirror=True))
    return s


def build(with_text=True):
    parts = {
        "pcb": (build_pcb(), "pcb"),
        "castellations_pads_ipex": (build_gold(), "gold"),
        "ipex_insulator": (build_plastic(), "plastic"),
        "bottom_marks": (build_tin(), "tin"),
    }
    can, ink = build_can_and_ink(with_text)
    parts["shield_can"] = (can, "can")
    if ink is not None:
        parts["can_marking"] = (ink, "ink")
        parts["bottom_silk"] = (build_silk(), "silk")
    return parts


# ---- export -----------------------------------------------------------------

def export_step(parts, path):
    assy = cq.Assembly(name="NiceRF_LoRa1121F33")
    for name, (wp, col) in parts.items():
        assy.add(wp, name=name, color=cq.Color(*COL[col]))
    assy.save(path, "STEP")


def export_wrl(parts, path, tol=0.01, ang=0.2):
    """VRML 2.0 in KiCad units (1 unit = 2.54 mm), one Shape per part."""
    k = 1 / 2.54
    out = ["#VRML V2.0 utf8", "# NiceRF LoRa1121F33-2G4, units 0.1 in (mm / 2.54)", ""]
    for name, (wp, col) in parts.items():
        shape = wp.val() if len(wp.vals()) == 1 else cq.Compound.makeCompound(wp.vals())
        verts, tris = shape.tessellate(tol, ang)
        r, g, b = COL[col]
        shin = 0.6 if col in ("gold", "can", "tin") else 0.2
        spec = 0.5 if col in ("gold", "can", "tin") else 0.1
        out.append(f"DEF {name} Shape {{")
        out.append("  appearance Appearance { material Material {")
        out.append(f"    diffuseColor {r:.3f} {g:.3f} {b:.3f}")
        out.append(f"    specularColor {spec:.2f} {spec:.2f} {spec:.2f} shininess {shin:.2f} }} }}")
        out.append("  geometry IndexedFaceSet { creaseAngle 0.5 solid FALSE")
        out.append("    coord Coordinate { point [")
        out.append(",\n".join(f"      {v.x * k:.5f} {v.y * k:.5f} {v.z * k:.5f}" for v in verts))
        out.append("    ] }")
        out.append("    coordIndex [")
        out.append(",\n".join(f"      {a},{b2},{c},-1" for a, b2, c in tris))
        out.append("    ] } }")
        out.append("")
    with open(path, "w") as f:
        f.write("\n".join(out))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", default=os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument("--no-text", action="store_true")
    a = ap.parse_args()
    parts = build(not a.no_text)
    step = os.path.join(a.outdir, "NiceRF_LoRa1121F33.step")
    wrl = os.path.join(a.outdir, "NiceRF_LoRa1121F33.wrl")
    export_step(parts, step)
    export_wrl(parts, wrl)
    for name, (p, _) in parts.items():
        b = cq.Compound.makeCompound(p.vals()).BoundingBox()
        print(f"  {name:24s} x {b.xmin:7.3f}..{b.xmax:7.3f} y {b.ymin:7.3f}..{b.ymax:7.3f} z {b.zmin:6.3f}..{b.zmax:6.3f}")
    bb = cq.Compound.makeCompound([v for p, _ in parts.values() for v in p.vals()]).BoundingBox()
    print(f"bbox x {bb.xmin:.3f}..{bb.xmax:.3f} y {bb.ymin:.3f}..{bb.ymax:.3f} z {bb.zmin:.3f}..{bb.zmax:.3f}")
    print("wrote", step, wrl)


if __name__ == "__main__":
    main()
