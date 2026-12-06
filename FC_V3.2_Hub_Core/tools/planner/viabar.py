"""viabar.py: the named boxes of viabar.txt, shut to every new via ("x0,y0,x1,y1;..." in mm, one line). A via stands at a grid node, and a
node is shut when it lies in a box, edges included. planlib.Plan stamps them into its via map; gndv.py keeps its ground vias out of them.
Until run s7z the first ten boxes were the list plan pa ran with (run s7u): hand-drawn boxes over the RF_VCC pour and two other places, wider than
any measure (they shut places where no leg fails). They are gone: the list is the L5 legs alone (review L, L1; review M, M2): every place
where one more 0.6 mm via of another net leaves a leg the leg gate judges (tiles.L5_FEED: each pour from its source to each gated load) under
the gate's 2.8 mm, as legprobe.py measures it on the routed board. The VBUSP legs read 2.8 mm of 2.8, so they have no via left to give; the
standing vias in the boxes stand (a bar shuts new vias only). The leg boxes hold for the copper they were measured on (README, "Leg boxes"):
measure them again after a build that puts a via into a fed pour or moves one there."""
import os
FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "viabar.txt")
PLAN_PA = 0      # plan pa's ten coarse boxes stood here until run s7z; the list is the leg boxes of legprobe.py alone


def boxes(text=None):
    """[(x0, y0, x1, y1)] of the list (the file's when text is None)."""
    text = open(FILE).read() if text is None else text
    return [tuple(float(c) for c in q.split(",")) for q in text.strip().split(";") if q.strip()]


def stamp(m, bit, ix, iy, text=None):
    """Set bit in the via map m at every node of every box. ix, iy: mm to the map's column and row."""
    for x0, y0, x1, y1 in boxes(text):
        m[iy(y0):iy(y1) + 1, ix(x0):ix(x1) + 1] |= bit
