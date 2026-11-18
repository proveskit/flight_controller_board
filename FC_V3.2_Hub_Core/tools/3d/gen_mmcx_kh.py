"""Simple 3D body for the KH-MMCX-Z straight PCB jack (LCSC C530664), for renders and fit checks only.
Dimensions are estimates from the LCSC drawing class of part: 4.5 mm above the board, square base, 4 ground
legs on a 2.5 mm square and a centre pin, legs 3.0 mm long. Origin = footprint origin (centre pin), +Z up.
Run: <cq-venv>/bin/python gen_mmcx_kh.py <out.step>"""
import sys

import cadquery as cq

base = cq.Workplane("XY").box(3.8, 3.8, 1.0, centered=(True, True, False))
shell = cq.Workplane("XY").workplane(offset=1.0).circle(1.65).circle(1.2).extrude(3.5)
pin = cq.Workplane("XY").workplane(offset=1.0).circle(0.25).extrude(2.6)
legs = cq.Workplane("XY")
for x, y in ((1.25, 1.25), (-1.25, 1.25), (-1.25, -1.25), (1.25, -1.25)):
    legs = legs.union(cq.Workplane("XY").center(x, y).rect(0.6, 0.6).extrude(-3.0))
tail = cq.Workplane("XY").circle(0.25).extrude(-3.0)
asm = cq.Assembly()
asm.add(base, name="base", color=cq.Color(0.83, 0.69, 0.22))
asm.add(shell, name="shell", color=cq.Color(0.83, 0.69, 0.22))
asm.add(pin, name="pin", color=cq.Color(0.95, 0.8, 0.3))
asm.add(legs.union(tail), name="legs", color=cq.Color(0.83, 0.69, 0.22))
asm.save(sys.argv[1])
print("wrote", sys.argv[1])
