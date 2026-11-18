"""Review finding L9: give the KH-MMCX-Z (RF1, RF2) a project footprint with a courtyard and a project-relative
3D model, and point the symbols at it. The pads, silk and fab come from the V5e heritage footprint
(easyeda2kicad:MMCX-TH_KH-MMCX-Z, whose library is not in this project's fp-lib-table), turned to 0 degrees.
Courtyard: pads (1.7 mm on a 2.5 mm square) plus 0.25 mm = 4.7 mm square. Model: 3dmodels/KH-MMCX-Z.step from
tools/3d/gen_mmcx_kh.py (estimated body). KiCad python: mmcx_fp.py <board_dir> <heritage.kicad_pcb>"""
import re
import sys

import pcbnew

B, HER = sys.argv[1:3]
NAME = "MMCX_KH-MMCX-Z"
mm = pcbnew.FromMM
src = pcbnew.LoadBoard(HER).FindFootprintByReference("RF1")
fp = pcbnew.Cast_to_FOOTPRINT(src.Duplicate(False)) if hasattr(pcbnew, "Cast_to_FOOTPRINT") else src.Duplicate(False)
fp.SetOrientationDegrees(0)
fp.SetPosition(pcbnew.VECTOR2I(0, 0))
fp.SetFPID(pcbnew.LIB_ID("FC_DEV_BOARD", NAME))
fp.SetReference("REF**")
for x1, y1, x2, y2 in ((-2.35, -2.35, 2.35, -2.35), (2.35, -2.35, 2.35, 2.35), (2.35, 2.35, -2.35, 2.35), (-2.35, 2.35, -2.35, -2.35)):
    s = pcbnew.PCB_SHAPE(fp)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetLayer(pcbnew.F_CrtYd)
    s.SetStart(pcbnew.VECTOR2I(mm(x1), mm(y1)))
    s.SetEnd(pcbnew.VECTOR2I(mm(x2), mm(y2)))
    s.SetWidth(mm(0.05))
    fp.Add(s)
fp.Models().clear()
m = pcbnew.FP_3DMODEL()
m.m_Filename = "${KIPRJMOD}/3dmodels/KH-MMCX-Z.step"
fp.Models().push_back(m)
pcbnew.FootprintSave(f"{B}/footprints.pretty", fp)
p = f"{B}/FC_V3.2_Hub_Core.kicad_sch"
s = open(p).read()
n = s.count('(property "Footprint" "easyeda2kicad:MMCX-TH_KH-MMCX-Z"')
s = s.replace('(property "Footprint" "easyeda2kicad:MMCX-TH_KH-MMCX-Z"', f'(property "Footprint" "FC_DEV_BOARD:{NAME}"')
open(p, "w").write(s)
print("footprint saved; symbol footprint fields retargeted:", n)
