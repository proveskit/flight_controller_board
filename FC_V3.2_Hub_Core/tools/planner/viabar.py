"""viabar.py: the named boxes of viabar.txt, shut to every new via ("x0,y0,x1,y1;..." in mm, one line). A via stands at a grid node, and a
node is shut when it lies in a box, edges included. planlib.Plan stamps them into its via map; gndv.py keeps its ground vias out of them.
Until run s7z the first ten boxes were the list plan pa ran with (run s7u): hand-drawn boxes over the RF_VCC pour and two other places, wider than
any measure (they shut places where no leg fails). They are gone: the list is the L5 legs alone (review L, L1; review M, M2): every place
where one more 0.6 mm via of another net leaves a leg the leg gate judges (tiles.L5_FEED: each pour from its source to each gated load) under
the gate's 2.8 mm, as legprobe.py measures it on the routed board. The VBUSP legs read 2.8 mm of 2.8, so they have no via left to give; the
standing vias in the boxes stand (a bar shuts new vias only). The leg boxes hold for the copper they were measured on (README, "Leg boxes"):
measure them again after a build that puts a via into a fed pour or moves one there.
The file's first line, "# copper <hash>", names the copper the boxes were measured on (tools/board_hash.py; review N, N3). mkbase.sh writes
the hash of the board it dumps to base0/copper.txt, and hold() stops a plan whose base is other copper than the list's.
  viabar.py write <base0 dir> <boxes file> [<boxes file> ...]   viabar.txt from the output of `legprobe.py boxes`, named for the base's copper;
                                                                 each boxes file must name that copper in its first line (review P, P6)
                                                                 and no copper in a later line (review Q, Q4), or nothing is written
  viabar.py check <base0 dir>                                    one line: the list is this copper's, or the FAIL line of hold() (exit 1)"""
import os
import sys
FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "viabar.txt")
PLAN_PA = 0      # plan pa's ten coarse boxes stood here until run s7z; the list is the leg boxes of legprobe.py alone
HEAD = "# copper "


def boxes(text=None):
    """[(x0, y0, x1, y1)] of the list (the file's when text is None)."""
    text = open(FILE).read() if text is None else text
    return [tuple(float(c) for c in q.split(",")) for t in text.splitlines() if not t.startswith("#") for q in t.strip().split(";") if q.strip()]


def copper(text=None):
    """The copper hash the list names, None when it names none."""
    text = open(FILE).read() if text is None else text
    return next((t[len(HEAD):].strip() for t in text.splitlines() if t.startswith(HEAD)), None)


def stale(base, text=None):
    """None when the list was measured on the copper of the base (a folder mkbase.sh made), else the reason in one line."""
    f = os.path.join(base, "copper.txt"); mine = copper(text)
    if not os.path.exists(f): return "the base %s names no copper (no copper.txt): run mkbase.sh again" % base
    now = open(f).read().strip()
    if mine is None: return "viabar.txt names no copper (its first line must be '%s<hash>'); the base is %s" % (HEAD, now)
    if mine != now: return "the leg boxes of viabar.txt were measured on copper %s and the base is copper %s: measure them again on this board (README, 'Leg boxes') before a plan" % (mine, now)


def hold(base, text=None):
    """Stop, with one line, when the list is not of the base's copper: a via in or out of a fed pour moves the places where a leg fails."""
    why = stale(base, text)
    if why: sys.exit("FAIL viabar: " + why)


def stamp(m, bit, ix, iy, text=None):
    """Set bit in the via map m at every node of every box. ix, iy: mm to the map's column and row."""
    for x0, y0, x1, y1 in boxes(text):
        m[iy(y0):iy(y1) + 1, ix(x0):ix(x1) + 1] |= bit


if __name__ == "__main__":
    if sys.argv[1] == "write":
        now = open(os.path.join(sys.argv[2], "copper.txt")).read().strip(); texts = [open(f).read() for f in sys.argv[3:]]
        for f, t in zip(sys.argv[3:], texts):      # boxes measured on other copper, or on none that is known, never get this copper's name
            late = [k for k, line in enumerate(t.splitlines(), 1) if line.startswith(HEAD) and k > 1]
            if late: sys.exit("FAIL viabar: the boxes of %s name a copper again in line %d (files joined by hand?): nothing written" % (f, late[0]))
            if copper(t) != now: sys.exit("FAIL viabar: the boxes of %s were measured on %s and the base is copper %s: nothing written" % (f, "copper " + copper(t) if copper(t) else "no copper they name", now))
        bx = ";".join("%.10g,%.10g,%.10g,%.10g" % q for t in texts for q in boxes(t))
        open(FILE, "w").write("%s%s\n%s\n" % (HEAD, now, bx)); print("viabar.txt: %d boxes, copper %s" % (len(boxes()), now))
    else:
        why = stale(sys.argv[2]); print("FAIL viabar: " + why if why else "viabar.txt: %d boxes, measured on this copper (%s)" % (len(boxes()), copper())); sys.exit(1 if why else 0)
