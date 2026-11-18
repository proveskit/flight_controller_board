"""Variant E fix pass: card-edge fab requirement on the face-link schematic note. The board copy of the same
text is written by place_cardedge.py (FAB_NOTE). Idempotent. Usage: fab_notes.py <board_dir>
"""
import sys

B = sys.argv[1]
P = f"{B}/eps_side.kicad_sch"
ADD = ("\\nFAB: the four card-edge tongues need JLC hard gold fingers (about 30 uin / 0.76 um) with a bevelled\\n"
       "(chamfered) leading edge, not ENIG alone. Structure: the frame and the face fasteners carry all mechanical\\n"
       "load; the edge connectors only float and conduct.")
s = open(P).read()
key = "V3.2 CARD-EDGE FACE LINKS J40-J43"
if "hard gold fingers" not in s:
    i = s.index(key)
    end = s.index('"', i)          # end of the note string
    s = s[:end] + ADD + s[end:]
    open(P, "w").write(s)
    print("fab note added")
else:
    print("already applied")
