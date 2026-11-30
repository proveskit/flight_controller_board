"""viabar.py: the named boxes of viabar.txt, shut to every new via ("x0,y0,x1,y1;..." in mm, one line). A via stands at a grid node, and a
node is shut when it lies in a box, edges included. planlib.Plan stamps them into its via map; gndv.py keeps its ground vias out of them.
The first ten boxes are the list plan pa ran with (run s7u). The 31 after them are the VBUSP neck on L5 north-west of Q38 (review L, L1; run
s7x): every place where one more 0.6 mm via of another net leaves the leg from Q38 under the leg gate's 2.8 mm, measured point by point on a
0.25 mm grid over (172..183, 128..138) on the board of copper hash c5e1c7c34d828bce by legprobe.py, with 0.25 mm round each such point. The
leg reads 2.8 mm of 2.8 there, so the neck has no via left to give; the standing vias in it stand (a bar shuts new vias only)."""
import os
FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "viabar.txt")


def boxes(text=None):
    """[(x0, y0, x1, y1)] of the list (the file's when text is None)."""
    text = open(FILE).read() if text is None else text
    return [tuple(float(c) for c in q.split(",")) for q in text.strip().split(";") if q.strip()]


def stamp(m, bit, ix, iy, text=None):
    """Set bit in the via map m at every node of every box. ix, iy: mm to the map's column and row."""
    for x0, y0, x1, y1 in boxes(text):
        m[iy(y0):iy(y1) + 1, ix(x0):ix(x1) + 1] |= bit
