"""Build the V3.2 hub core board from the schematic netlist: 91x91 mm, 6 layers, every footprint with nets.

Heritage footprints are cloned from the V5e Rev3 board when the ref and footprint id match, so their
pads and 3D models stay as validated. New parts load from the project or KiCad libraries.
Footprints land parked off-board; place.py positions them.
Run with KiCad's bundled python:
  build_board.py <board_dir> <netlist.xml> <heritage.kicad_pcb>
"""
import os
import sys
import xml.etree.ElementTree as ET

import pcbnew

B, NETLIST, HERITAGE = sys.argv[1:4]
PCB = f"{B}/FC_V3.2_Hub_Core.kicad_pcb"
KLIB = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints"
PROJ_LIBS = {"FC_DEV_BOARD": f"{B}/footprints.pretty", "RTC": f"{B}/Backup_Footprints/RTC",
             "SOT26": f"{B}/Backup_Footprints/SOT26",
             "RP2350_60QFN_minimal": f"{B}/Backup_Footprints/RP2350/RP2350_60QFN_minimal.pretty"}
X0, Y0, SIZE = 100.0, 100.0, 91.0
mm = pcbnew.FromMM


def libpath(nick):
    return PROJ_LIBS.get(nick) or f"{KLIB}/{nick}.pretty"


old = pcbnew.LoadBoard(HERITAGE)
old_fps = {f.GetReference(): f for f in old.GetFootprints()}

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sch import parse  # noqa: E402

txt = open(HERITAGE).read()
root = parse(txt)
drop = {"footprint", "segment", "via", "arc", "zone", "gr_line", "gr_arc", "gr_circle", "gr_rect", "gr_poly",
        "gr_text", "gr_text_box", "dimension", "group", "image", "generated", "table", "target"}
cuts = sorted(((n.start, n.end) for n in root if not isinstance(n, str) and n.head in drop), reverse=True)
for a, b_ in cuts:
    txt = txt[:a] + txt[b_:]
stripped = PCB.replace(".kicad_pcb", "_stripped.kicad_pcb")
open(stripped, "w").write(txt)
board = pcbnew.LoadBoard(stripped)
os.remove(stripped)
board.SetCopperLayerCount(6)
ds = board.GetDesignSettings()
ds.SetBoardThickness(mm(1.6))

pts = [(X0, Y0), (X0 + SIZE, Y0), (X0 + SIZE, Y0 + SIZE), (X0, Y0 + SIZE)]
if os.environ.get("CARDEDGE"):
    # notch + gold-finger tongue at each edge midpoint (see place_cardedge.py for the numbers)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from slot_geom import geom
    g = geom()
    c = SIZE / 2
    notch_in, tip, nw, tw = g["notch_in"], g["tip"], g["notch_w"] / 2, g["tongue_w"] / 2
    north = [(-c, -c), (-nw, -c), (-nw, -notch_in), (-tw, -notch_in), (-tw, -tip), (tw, -tip), (tw, -notch_in),
             (nw, -notch_in), (nw, -c)]
    pts = []
    for k in range(4):  # rotate the north edge pattern clockwise around the centre
        for x, y in north:
            for _ in range(k):
                x, y = -y, x
            pts.append((X0 + c + x, Y0 + c + y))
for (xa, ya), (xb, yb) in zip(pts, pts[1:] + pts[:1]):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(pcbnew.VECTOR2I(mm(xa), mm(ya)))
    s.SetEnd(pcbnew.VECTOR2I(mm(xb), mm(yb)))
    s.SetLayer(pcbnew.Edge_Cuts)
    s.SetWidth(mm(0.1))
    board.Add(s)

nl = ET.parse(NETLIST)
pinnet = {}
netcodes = {}
for n in nl.iter("net"):
    name = n.get("name")
    ni = pcbnew.NETINFO_ITEM(board, name)
    board.Add(ni)
    netcodes[name] = ni
    for nd in n.iter("node"):
        pinnet[(nd.get("ref"), nd.get("pin"))] = name

from courtyard_check import close_steps, near_ends  # noqa: E402
cloned, loaded, skipped, closed = 0, 0, [], []
park = 0
for c in nl.iter("comp"):
    ref, fpid = c.get("ref"), c.findtext("footprint") or ""
    if not fpid:
        skipped.append(ref)
        continue
    of = old_fps.get(ref)
    if of is None or of.GetFPIDAsString() != fpid:  # a new ref may reuse a heritage footprint (e.g. RF2 = RF1's MMCX)
        of = next((f for f in old_fps.values() if f.GetFPIDAsString() == fpid and not os.path.isdir(libpath(fpid.split(":")[0]))), of)
    if of is not None and of.GetFPIDAsString() == fpid:
        fp = pcbnew.Cast_to_FOOTPRINT(of.Duplicate(False)) if hasattr(pcbnew, "Cast_to_FOOTPRINT") else of.Duplicate(False)
        if fp.IsFlipped():
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetOrientationDegrees(0)
        cloned += 1
    else:
        nick, name = fpid.split(":", 1)
        fp = pcbnew.FootprintLoad(libpath(nick), name) if os.path.isdir(libpath(nick)) else None
        if fp is None:
            skipped.append(f"{ref}({fpid})")
            continue
        loaded += 1
    fp.SetReference(ref)
    fp.SetValue(c.findtext("value") or "")
    # a courtyard step KiCad can chain two ways is closed here, before anything reads the courtyard (courtyard_check.py)
    for _layer, _keep, _drop in close_steps(fp):
        closed.append(f"{ref} {abs(_keep[0] - _drop[0]) + abs(_keep[1] - _drop[1])} nm")
    fp.SetPosition(pcbnew.VECTOR2I(mm(220 + (park % 20) * 12), mm(100 + (park // 20) * 12)))
    park += 1
    board.Add(fp)
    for p in fp.Pads():
        net = pinnet.get((ref, p.GetNumber()))
        if net:
            p.SetNet(netcodes[net])
        else:
            p.SetNetCode(0)

# LCSC lives in jlcpcb/project.db (CLAUDE.md rule 2: a footprint field overrides it), so any LCSC field a cloned
# heritage footprint carries is set to the database value, or cleared when the database has none
import sqlite3  # noqa: E402
_db = f"{B}/jlcpcb/project.db"
_lcsc = dict(sqlite3.connect(_db).execute("select reference, lcsc from part_info")) if os.path.exists(_db) else {}
for fp in board.GetFootprints():
    for fld in fp.GetFields():
        if "lcsc" in fld.GetName().lower() and fld.GetText().strip() not in ("", _lcsc.get(fp.GetReference(), "")):
            fld.SetText(_lcsc.get(fp.GetReference(), ""))
# U12 LT8610AB exposed pad: 2 x 3 thermal vias at 1.0 mm pitch (LT8610A/AB Figure 4 p20 shows a via array under
# the pad; the heritage footprint had 2 x 2 at 1.0 mm in x and y)
for fp in board.GetFootprints():
    if fp.GetReference() == "U12":
        old = [p for p in fp.Pads() if p.GetNumber() == "17" and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
        if len(old) != 6 and old:
            tmpl = old[0]
            for p in old:
                fp.Remove(p)
            for vx in (-1.0, 0.0, 1.0):
                for vy in (-0.5, 0.5):
                    q = pcbnew.PAD(tmpl)
                    q.SetFPRelativePosition(pcbnew.VECTOR2I(pcbnew.FromMM(vx), pcbnew.FromMM(vy)))
                    fp.Add(q)
# U12 exposed-pad thermal vias and the U13 underside GND via-in-pad arrays sit over the cell cradle: tent them both sides like U10's (copper only,
# no mask, no paste), so no open copper faces the cells and no solder wicks through
for fp in board.GetFootprints():
    if fp.GetReference() in ("U12", "U13"):
        for p in fp.Pads():
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and pcbnew.ToMM(p.GetDrillSize().x) <= 0.35:
                p.SetLayerSet(pcbnew.LSET.AllCuMask())
_two_ways = sorted(fp.GetReference() for fp in board.GetFootprints() if near_ends(fp))
if _two_ways:
    sys.exit(f"FAIL build_board: courtyards KiCad can build two ways (courtyard_check.py): {' '.join(_two_ways)}")
board.Save(PCB)
print(f"cloned {cloned}, loaded {loaded}, skipped {skipped}")
print(f"courtyard steps closed {len(closed)}: {', '.join(sorted(closed))}")
