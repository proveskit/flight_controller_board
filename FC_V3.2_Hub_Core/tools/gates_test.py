"""Test of the build's gates: each one is held against a fault put into a copy of tools/, and against the tools as they stand.

KiCad python: gates_test.py <board before feeds.kicad_pcb> <routed board.kicad_pcb> [--keep]
The first board is one the feeds stage can start from (route.sh keeps $HUBCORE_LOGDIR/pre_feeds.kicad_pcb when
HUBCORE_STAGE_TIMES is set), the second the routed board; each with its project and rules file beside it. Nothing is
written beside either: the boards and tools/ are copied to a temporary directory (kept with --keep). The libraries
must be built (build_maze_rs.sh). One line per case; exit 1 when a fault passes a gate or the sound tools fail one.
  narrow_gate   a comma missing in ACCEPTED, a stale entry
  stage inputs  an edit to buses.py changes the key of drops, mcubus and power; a new tools/ module imported at the top of maze_route.py and in maze_net.py is in the key; an edit to
                it changes the key; one imported where --inputs does not see it stops the stage
  stage cache   off without HUBCORE_STAGE_CACHE; no store when the board's hash is not the key's
  ABI           a field added to maze_rs_glue.Search, another ABI number, a field added to maze_route._Grid
  source hash   a .rs file added below src/
  DRC           a track put 0.1 mm from a pad of another net; the board with another build's project file (pairing check and DRC); one
                error that is not excluded; an excluded violation of a type the rule does not write
  late moves    a part that is not where tiles.LATE_MOVE says, or not turned as it says; a target that overlaps a courtyard; R169 on a keep
                box of another unit of its own tile (review C2-4); a copper_late_off list the board does not follow (C2-5)
  crystals      a via inside a crystal's keep-out without a waiver; a second via of a waived net; an L3 track of any net under a crystal
  hole gaps     every drilled hole against every other, slots too (run s10f: KiCad's hole-to-hole test reads round holes only): the routed
                board passes; the three vias found on 1a843a2 put back (a BM via in BT13.2's slot, two GND vias at J12.S1's) fail by the
                measured -0.025, 0.024 and 0.145 mm (and the drop that moved 0.3 mm fails against its old place, two round holes); a via on the diagonal off a slot's round end fails at 0.24 mm and passes at 0.26;
                the 0.26 mm board fails once its project file says 0.30 (the bound is the project's, not a constant); no project file
                fails; two round holes 0.20 mm apart fail; with slots left out, as KiCad reads them, the three vias pass; the test's own
                holes are chosen by net and place, not by the board file's item order (review AA, AA6)
  slot rule     the router's rule for a via beside a slot (slot_rule.py, review AA, AA1 / AA2): slot_rule_test.py passes on the routed
                board's slots; a slot entered as its two ends, the own-net exception on a pad that is not wide or given to any
                net, and wide without its plated clause or its every-copper-layer clause each fail it; the feeds and drops stages
                laid from the pre-feeds board pass the hole gate, and laid by a router that does not ask the rule (its three askings
                answered "allowed") they fail it at J12.S1's slots (review AB, AB1)
  pair          a stub off a line of the USB pair; the J16 branch without its named stub waiver; a bound under the branch's length
  i2c           a via limit under what the buses hold; a via waiver; a kept lane over laid I2C copper; a via land 0.05 mm inside the inhibit lane
                with its centre outside; a second break of a net listed open; USB as a fast line
  escape        the first I2C lay's BATT_SCL line round face 2's e-fuse block, which walls FACE2_ENABLE in; no python with shapely; a pad with a
                via spot under 0.05 mm2 without its entry; a stale entry; a bound over the measure; a board without the entries' stages;
                two pads that reach only each other in a closed pocket with no via spot (review C2-2: Q41.4 and R136.1), a bound over their spot;
                the PACK- tap back on its old diagonal through Q11.1's named via spot (review C2-1); a PACK- stub 0.237 mm from that pad (C2-6);
                pads whose one via spot needs the via's land on a pad of the net (ruling 04:27Z: U31.1, and R177.1 with U41.2) without
                their entries; with via-in-pad spots counted again U31.1's entry is not needed and R177.1's still is (run s7q: ILM_F3 on L3
                passes 0.64 mm from the centre of its via-in-pad spot and leaves 0.0056 mm2 of it). Since run s9a PROT_DOUT is whole and
                U31.1 has no entry: its cases are read on the board with PROT_DOUT's lines and vias taken off, the entry put back on
                the routed board fails as not needed, and the pocket at Q41 (bound 0.004 by the owner's decision of 2026-12-08, spot
                0.0051 mm2) fails at the 0.008 it held before
  shared pocket item B laid again (INH_EN3 through the door at D20.3: one via site left for BIAS_BAT, BIAS_SOL and RBF_IN, review I F1); the same with
                no room asked between two sites
  double escape one barrel taken away at each of the four MCU pads; the L3 strap taken away; a line that hangs on one barrel without its reason
  inductor rule the fault line's four runs at L5 and ~{CHG_INT}'s beside SW2 without their entries; the fault line 1 mm longer under L5; a second
                via of it there; INH_EN3 and ~{CHG_INT} inside a courtyard
  FIRE keep-out a FIRE track inside another inductor's courtyard; the named run past L4 longer than its bound; the runs under L4 on L3 and
                B.Cu without their entries (three fail, FIRE_DEPLOY2_B's passes beyond planes solid near it); the same with L2 and L4
                ground made solid under L4 (they pass); entries that a solid plane makes needless; one solid plane is enough
                (ruling 02:33Z): an antipad cut under FIRE_DEPLOY2_B's B.Cu run into L2 alone or L4 alone passes, into both fails,
                into both 2.5 mm from the run passes; under the L3 run, with L2 the one plane between, a cut into L2 fails and into L4 passes;
                the keep zone 0.25 mm round a courtyard (review F, F1): FIRE_DEPLOY1_A's run 5 um outside L4's line is a named run, fails
                without its entry, fails 0.1 mm closer, and 0.3 mm further off its entry is not needed; an antipad outside the courtyard
                line beside the passing run fails it (review E, E1)
  fault chain   ~{EFUSE_FLT} (group FAULT, review F, F5): listed with its links, its named pieces and open pads and its entry of 7 vias (U18.84 to
                U43.6, run s7w), and fails without that entry; a 9-via link fails, with an entry of 8 too; an 8-via link fails over the entry
                of 7 and without an entry, and is held by one of 8; the entry fails as not needed once the chain's tracks are off; a link
                drawn over copper of its own net is refused
                (review G: such a link is joined part way and reads fewer vias than it holds)
  connectivity  bus_report.py holds the pads its via walk joins against KiCad's connectivity (review G, G2 / G3): the sound board agrees on
                every net, the twin pads of U49 pins 1 and 4 taken as one land each; a pad joined only by the middle of a track (its track
                drawn on past the pad) fails with the net, the pads and both sources
  via keep-clear  a via between the pads of TH1, 0.23 mm from a pad of the radio module, under its body, 0.2 mm from a finger of another net;
                an earlier via closer than its named bound
  MAZE_RUST=2   a search counted as different
  variants      a variant with default's clearance errors; a default that fails
  placement     J24 9 nm north of the placement on record (named, with the distance); no record; a second footprint with the
                reference C1 (review D); placement_gate.sh: a moved part stops it, HUBCORE_PLACEMENT=new passes it with a
                "placement gate OFF" line, a check that crashed fails with or without that variable
  rf feed       the feeds' segments in each of their 6 orders in the board file give one fence-via figure (review D); counted
                in file order they give several
  FAIL lines    every gate failure prints a line that starts with FAIL (run s7j, build b3: the angle gate failed route.sh without one):
                the angle gate on a board with one corner sharper than 45 degrees prints one, naming the place and the net; with 25
                it prints 20 and the number left out; route.sh with a gate that exits 1 without a word prints
                "FAIL <gate>: exited 1 without a FAIL line", counts it and fails; a gate that prints its own gets no second line; the PACK- join of run s10c
                (two round ends overlapping, no end on the other's centre line) fails both ends (review X, X3); R136.2's PACK- line stopped 0.24 mm
                from the y 172.9 run's centre line (0.25 mm lines: the copper overlaps 0.01 mm, KiCad joins it, no end lies inside the other
                track) fails that end, and at 0.26 mm (no touch) the rule is silent (review Y, Y1: the rule read "inside" at the half width)
  courtyard     a 20000 nm and a 40000 nm step in J24's courtyard (KiCad chains end points within 20000 nm, starting from a line it
                picks by memory address: two polygons from the same lines); a 40001 nm step passes
  planner       the planner's own cases (planner/planner_test.py, the planner's python): the angle gate and the own-copper measure of the virtual board,
                the bus-spacing rules, the held via spots, the search's least run and its T lane, the plane gates on made-up planes
  virtual planes  the build's L5 leg, plane slot and whole-pour gates on the planner's virtual board (planner/planes.py) of the routed board:
                the bare board prints the leg gate's own lines; build b1's via of ~{EFUSE_FLT} at (177.50, 131.35) fails the VBUSP leg from Q38
                under 2.8 mm; plan pb of run s7u passes; with the new vias' antipads left out the same via passes
                review M's four places in the second VBUSP leg (Q38 to U48) fail it with one more via, and viabar.txt shuts each
  leg boxes     one more via 0.2 mm outside the leg boxes of planner/viabar.txt (planner/legprobe.py outside) leaves every leg of tiles.L5_FEED
                its 2.8 mm; with each box 0.3 mm smaller the check finds vias that do not
  plane gates   the three plane gates of route.sh themselves (l5_leg_check.py, plane_slot_check.py, layer_plan.py --check) on the routed board
                and on fault boards KiCad's own filler filled (review L, L4): the board passes, and filled again unchanged it prints the same
                lines; the via of ~{EFUSE_FLT} moved from (177.50, 131.20) to (177.50, 131.35) fails the VBUSP leg from Q38 to five loads under
                2.8 mm and nothing else; a FACE5_ENABLE line on L5 across the neck fails the leg and the whole-pour count; a FACE1_ENABLE stub
                on L3 into a VBUSP via row's slot fails the slot gate on L2 and L4; with the leg gate's loader giving back no hole the via passes
                a line that ends on a through-hole pad of its own net, anywhere on the pad, is no crossing of that pad's cut (review Z, Z1: RX0 into
                J18.6, 0.699 mm from the pad's centre); with the pad's land read as its drill's radius it is two
  plane bounds  the size bounds of the slot gate (review O, O1): five SDA1 vias 0.9 mm apart and six VSOLAR vias 1.35 mm apart, crossed by no
                line, fail as a slot and as a row on L2, L4 and L5, on the planner's virtual planes and on KiCad's fill by the same lines; with
                the bounds left out of the report both pass; the routed board without its named entries; an entry that gives more than the
                board holds; an entry that is not needed; review P's three rows (P1: 8 vias from the plane's edge, 39 vias along y 187.00,
                6 vias beside a through-hole void) fail on both readings by the same lines
  plane crossing  the crossing rule on the cuts the bounds read (review Q, Q1): a line of another net between two vias 1.25 mm apart at the planes'
                west edge fails on the virtual planes and on KiCad's fill by the same line; with the rule reading holes alone it passes; the
                routed board's one named crossing (F2_SCL), without its entry, with an entry that gives more, with a measure under the line's
  vcheck        the planner's verdict on a virtual board (planner/vcheck.sh after mkbase.sh, an empty plan on the routed board): PASS; with a named
                plane slot entry that gives more than the board holds FAIL, as the loop and route.sh (review P, P3); with an entry that is not
                needed PASS, the line printed
"""
import collections
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
KICAD_CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
RESULTS = []


def tools(work, name, edits=(), files=()):
    """A copy of tools/ with each (file, old, new) edit made once and each (file, text) written."""
    d = os.path.join(work, name)
    shutil.copytree(HERE, d, ignore=shutil.ignore_patterns("__pycache__", "debug", "build", "deps", "incremental", ".fingerprint"))
    for f, old, new in edits:
        with open(os.path.join(d, f)) as fh:
            text = fh.read()
        assert text.count(old) == 1, "%s: %r is there %d times" % (f, old, text.count(old))
        with open(os.path.join(d, f), "w") as fh:
            fh.write(text.replace(old, new))
    for f, text in files:
        os.makedirs(os.path.dirname(os.path.join(d, f)), exist_ok=True)
        with open(os.path.join(d, f), "w") as fh:
            fh.write(text)
    return d


def run(args, **env):
    e = dict(os.environ, PYTHONHASHSEED="0", **env)
    for k in ("HUBCORE_STAGE_CACHE", "MAZE_RUST", "MAZE_PAINT", "MAZE_VARIANT"):
        if k not in env:
            e.pop(k, None)
    p = subprocess.run(args, env=e, capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def case(name, ok, detail=""):
    RESULTS.append(ok)
    print("%s  %s%s" % ("ok  " if ok else "FAIL", name, (": " + detail.strip().splitlines()[-1][:150]) if detail.strip() else ""))


def on_one_line(out, *parts):
    """Some one line of the output holds every part (review S, S1: two parts tested apart were met by two different lines)."""
    return any(all(p in line for p in parts) for line in out.splitlines())


def copy_board(src, dst):
    for e in ("kicad_pcb", "kicad_pro", "kicad_dru"):
        shutil.copyfile(src[:-len("kicad_pcb")] + e, dst[:-len("kicad_pcb")] + e)
    return dst


def near_pad_track(board, out):
    """The board with a 0.2 mm track of another net 0.1 mm from an F.Cu pad's edge."""
    import pcbnew
    b = pcbnew.LoadBoard(board)
    pads = sorted((p for f in b.GetFootprints() for p in f.Pads() if p.IsOnLayer(pcbnew.F_Cu) and p.GetNetname() and not p.HasHole()),
                  key=lambda p: (p.GetParentFootprint().GetReference(), p.GetNumber()))
    pad = pads[0]
    other = next(p for p in pads if p.GetNetname() != pad.GetNetname())
    box = pad.GetBoundingBox()
    x = box.GetRight() + pcbnew.FromMM(0.2)      # the track's edge 0.1 mm from the pad's
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I(x, box.GetTop()))
    t.SetEnd(pcbnew.VECTOR2I(x, box.GetBottom()))
    t.SetWidth(pcbnew.FromMM(0.2))
    t.SetLayer(pcbnew.F_Cu)
    t.SetNet(other.GetNet())
    b.Add(t)
    b.Save(out)
    return "%s.%s" % (pad.GetParentFootprint().GetReference(), pad.GetNumber())


def crystal_copper(board, out, kind):
    """The board with one more piece of copper at a crystal, on a spot where it touches no other copper (KiCad gives a
    track that touches another net that net): kind "via", a second SPI0_MISO via 0.9 mm from Y2's courtyard (the
    waived one stands 0.76 mm away); kind "L3", an unlocked 0.4 mm SPI0_SCK track on L3 under Y3's courtyard."""
    import pcbnew
    b = pcbnew.LoadBoard(board)
    mm_ = pcbnew.FromMM
    fps = {f.GetReference(): f for f in b.GetFootprints()}
    want = "SPI0_MISO" if kind == "via" else "SPI0_SCK"
    net = next(p.GetNet() for f in b.GetFootprints() for p in f.Pads() if p.GetNetname().split("/")[-1] == want)
    copper = list(b.GetTracks()) + [p for f in b.GetFootprints() for p in f.Pads()]

    def free(x, y, layer=None):
        return not any(c.HitTest(pcbnew.VECTOR2I(x, y), mm_(0.45)) for c in copper if layer is None or c.IsOnLayer(layer))

    if kind == "via":
        box = fps["Y2"].GetCourtyard(pcbnew.F_CrtYd).BBox()
        x, y = next((x, y) for x in (box.GetLeft() - mm_(0.9 + 0.3), box.GetRight() + mm_(0.9 + 0.3))
                    for y in range(box.GetTop(), box.GetBottom(), mm_(0.1)) if free(x, y))
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(x, y))
        v.SetWidth(mm_(0.6))
        v.SetDrill(mm_(0.3))
        v.SetNet(net)
        b.Add(v)
        pcbnew.ZONE_FILLER(b).Fill([z for z in b.Zones() if not z.GetIsRuleArea()])      # the planes open round it, or it would take their net
    else:
        box = fps["Y3"].GetCourtyard(pcbnew.F_CrtYd).BBox()
        x, y = next((x, y) for y in range(box.GetTop() + mm_(0.2), box.GetBottom() - mm_(0.2), mm_(0.1))
                    for x in range(box.GetLeft() + mm_(0.2), box.GetRight() - mm_(0.6), mm_(0.1)) if free(x, y, pcbnew.In2_Cu) and free(x + mm_(0.4), y, pcbnew.In2_Cu))
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(x, y))
        t.SetEnd(pcbnew.VECTOR2I(x + mm_(0.4), y))
        t.SetWidth(mm_(0.2))
        t.SetLayer(pcbnew.In2_Cu)
        t.SetNet(net)
        b.Add(t)
    b.Save(out)
    return out


def with_vias(board, out, vias):
    """The board with one more 0.6 / 0.3 mm via per (net's last name, x mm, y mm). Nothing is filled: only the hole gate reads these boards."""
    import pcbnew
    b = pcbnew.LoadBoard(board)
    nets = {p.GetNetname().split("/")[-1]: p.GetNet() for f in b.GetFootprints() for p in f.Pads()}
    for net, x, y in vias:
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
        v.SetWidth(pcbnew.FromMM(0.6))
        v.SetDrill(pcbnew.FromMM(0.3))
        v.SetNet(nets[net])
        b.Add(v)
    b.Save(out)
    return out


def free_hole_spots(board, order=None):
    """Two places for a 0.3 mm GND test hole that the board's other holes leave alone (0.5 mm at least to every other edge at the first gap asked):
    (slot, at), at(gap) the centre gap mm off a slot's round end on the 45 degree diagonal away from the slot, where the gap is read
    against the end's radius and not against the slot's side; (via, at), at(gap) the centre gap mm east of a via's hole.
    order: the board's holes are read in the order this gives them (a test of the choice itself)."""
    import math
    import pcbnew
    sys.path.insert(0, HERE)
    import hole_gap_check as H
    holes = H.holes_of(pcbnew.LoadBoard(board))
    if order:
        holes = order(holes)

    def alone(i, x, y):
        return all(H.seg_dist((x, y, x, y), h) - h[4] - 0.15 >= 0.5 for j, h in enumerate(holes) if j != i)

    def off_end(h):
        ux, uy = (h[2] - h[0]) / math.dist(h[:2], h[2:4]), (h[3] - h[1]) / math.dist(h[:2], h[2:4])
        dx, dy = (ux - uy) / math.sqrt(2), (uy + ux) / math.sqrt(2)
        return lambda gap: (h[2] + dx * (h[4] + 0.15 + gap), h[3] + dy * (h[4] + 0.15 + gap))

    def east(h):
        return lambda gap: (h[0] + h[4] + 0.15 + gap, h[1])

    # the hole is chosen by a rule, never by its place in the board file (review AA, AA6: the order of items differs from
    # build to build of the same copper): of the GND holes with a free place, the one lowest by (x, y). GND, because the
    # test via is put on GND and pcbnew writes a via that touches a land with that land's net
    by_place = sorted(enumerate(holes), key=lambda ih: ih[1][:4])
    slot = next((h[5], off_end(h)) for i, h in by_place if h[6] and " GND (" in h[5] and alone(i, *off_end(h)(0.24)))
    via = next((h[5], east(h)) for i, h in by_place if not h[6] and h[5].startswith("via GND (") and alone(i, *east(h)(0.2)))
    return slot, via


def walled_pad(board, out):
    """The board with the F.Cu line of BATT_SCL that the first I2C lay (732d126) held east of face 2's e-fuse block: from
    the net's line south of the block up to R89. It closes R176.1 / U40.2 (FACE2_ENABLE) in between that line and the
    B.Cu pour under the block, which leaves no via spot. Same net as the copper it joins, on copper that was legal."""
    import pcbnew
    b = pcbnew.LoadBoard(board)
    net = next(p.GetNet() for f in b.GetFootprints() for p in f.Pads() if p.GetNetname().split("/")[-1] == "BATT_SCL")
    pts = [(128.25, 182.85), (129.8, 181.3), (129.8, 176.05), (128.2, 174.45)]
    for a, e in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(a[0]), pcbnew.FromMM(a[1])))
        t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(e[0]), pcbnew.FromMM(e[1])))
        t.SetWidth(pcbnew.FromMM(0.2))
        t.SetLayer(pcbnew.F_Cu)
        t.SetNet(net)
        b.Add(t)
    b.Save(out)
    return out


def with_track(board, out, net, a, e, w):
    """The board with one more F.Cu track of the named net (short name) from a to e, mm."""
    import pcbnew
    b = pcbnew.LoadBoard(board)
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(a[0]), pcbnew.FromMM(a[1])))
    t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(e[0]), pcbnew.FromMM(e[1])))
    t.SetWidth(pcbnew.FromMM(w))
    t.SetLayer(pcbnew.F_Cu)
    t.SetNet(next(p.GetNet() for f in b.GetFootprints() for p in f.Pads() if p.GetNetname().split("/")[-1] == net))
    b.Add(t)
    b.Save(out)
    return out


def dump_with_fire_track(dump, out, net, ref, layer="F.Cu"):
    """The board dump with a 1 mm track of the named net (short name) on the layer through the middle of the part's courtyard."""
    import json
    d = json.load(open(dump))
    full = next(p["net"] for p in d["pads"] if p["net"].split("/")[-1] == net)
    xs, ys = zip(*next(f["court"] for f in d["fps"] if f["ref"] == ref)[0][0])
    x, y = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    d["tracks"].append(dict(net=full, layer=layer, w=0.2, x1=x - 0.5, y1=y, x2=x + 0.5, y2=y, arc=False))
    json.dump(d, open(out, "w"))
    return out


def dump_with_plane(dump, out, ref, cut=(), at=None):
    """The board dump with the ground planes (L2, L4) solid under the part's courtyard, but for a 1.0 mm antipad at the point `at` (the
    courtyard's middle without it) on each layer named in cut: the GND fill of each plane layer becomes one rectangle, the courtyard
    and 2.5 mm round it (all the gate measures), with the antipad as its hole."""
    import json
    import math
    d = json.load(open(dump))
    xs, ys = zip(*next(f["court"] for f in d["fps"] if f["ref"] == ref)[0][0])
    x0, y0, x1, y1 = min(xs) - 2.5, min(ys) - 2.5, max(xs) + 2.5, max(ys) + 2.5
    cx, cy = at or ((x0 + x1) / 2, (y0 + y1) / 2)
    hole = [(cx + 0.5 * math.cos(i * math.pi / 32), cy + 0.5 * math.sin(i * math.pi / 32)) for i in range(64)]
    for l in ("L2_GND", "L4_GND"):
        zs = [z for z in d["zones"] if not z["keepout"] and z["net"].split("/")[-1] == "GND" and l in z["fill"]]
        for z in zs:
            del z["fill"][l]
        zs[0]["fill"][l] = [[[(x0, y0), (x1, y0), (x1, y1), (x0, y1)], [hole] if l in cut else []]]
    json.dump(d, open(out, "w"))
    return out


def run_middle(dump, net, layer, ref):
    """The middle sample (mm) of the named net's centre line on a layer inside the box of the part's courtyard."""
    import json
    import math
    d = json.load(open(dump))
    xs, ys = zip(*next(f["court"] for f in d["fps"] if f["ref"] == ref)[0][0])
    pts = []
    for t in d["tracks"]:
        if t["net"].split("/")[-1] == net and t["layer"] == layer:
            n = int(math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"]) / 0.05) + 1
            pts += [(t["x1"] + (t["x2"] - t["x1"]) * k / n, t["y1"] + (t["y2"] - t["y1"]) * k / n) for k in range(n + 1)]
    pts = sorted(p for p in pts if min(xs) < p[0] < max(xs) and min(ys) < p[1] < max(ys))
    return pts[len(pts) // 2]


def dump_with_antipad(dump, out, layers, x, y):
    """The board dump with a 1.0 mm antipad at (x, y) cut into the GND fill of each named plane layer, the fill otherwise as the board holds it
    (the hole goes into the fill polygon whose outline holds the point; the planes must be whole there)."""
    import json
    import math
    d = json.load(open(dump))
    hole = [(x + 0.5 * math.cos(i * math.pi / 32), y + 0.5 * math.sin(i * math.pi / 32)) for i in range(64)]
    inside = lambda ring: sum(1 for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]) if (y1 > y) != (y2 > y) and x < x1 + (x2 - x1) * (y - y1) / (y2 - y1)) % 2 == 1
    for l in layers:
        hit = [pg for z in d["zones"] if not z["keepout"] and z["net"].split("/")[-1] == "GND" and l in z["fill"] for pg in z["fill"][l]
               if inside(pg[0]) and not any(inside(h) for h in pg[1])]
        assert len(hit) == 1, "%s: %d fill polygons hold (%.2f, %.2f)" % (l, len(hit), x, y)
        hit[0][1].append(hole)
    json.dump(d, open(out, "w"))
    return out


def dump_with_run_moved(dump, out, net, layer, y, dy):
    """The board dump with the named net's tracks on the layer that lie along the line y (mm) moved by dy. The gate reads copper, not
    connections, so the ends of the moved run are left where they come to lie."""
    import json
    d = json.load(open(dump))
    ts = [t for t in d["tracks"] if t["net"].split("/")[-1] == net and t["layer"] == layer and t["y1"] == y and t["y2"] == y]
    assert ts, "%s has no %s track along y %g" % (net, layer, y)
    for t in ts:
        t["y1"] += dy
        t["y2"] += dy
    json.dump(d, open(out, "w"))
    return out


def chain_link(board, out, net, a, e, n):
    """The board with a new link of the named net (short name) from pad a to pad e (ref.pin, both on F.Cu) that holds n vias (3 or more): n + 1
    0.2 mm pieces on the straight line between the pads with a via at each joint. The pieces change between F.Cu and B.Cu; for an odd n the last
    three vias go F.Cu, L3, B.Cu, F.Cu, so the link ends on the pad's layer. The link crosses other nets as it comes: bus_report.py reads one
    net. From its first via to its last it may touch no copper its own net already holds (ValueError): a link drawn over a stub of one of its
    pads or over a track of its net is joined there, the vias beyond are no longer on the path, and bus_report.py rightly reads fewer than n
    (review G: U48.6 to U38.6 with 9 vias read 6, over U38.6's stub)."""
    import math
    import pcbnew
    b = pcbnew.LoadBoard(board)
    pad = {"%s.%s" % (f.GetReference(), p.GetNumber()): p for f in b.GetFootprints() for p in f.Pads() if p.GetNetname().split("/")[-1] == net}
    (ax, ay), (ex, ey) = ((pad[k].GetPosition().x, pad[k].GetPosition().y) for k in (a, e))
    own = [t for t in b.GetTracks() if t.GetNetname().split("/")[-1] == net] + [p for k, p in pad.items() if k not in (a, e)]
    ln, step, reach = math.hypot(ex - ax, ey - ay), pcbnew.FromMM(0.05), pcbnew.FromMM(0.225 + 0.01)      # the link's widest copper is a via land, 0.45 mm; 10 um over
    for s in range(int(ln / (n + 1) / step), int(ln * n / (n + 1) / step) + 2):
        q = pcbnew.VECTOR2I(int(ax + (ex - ax) * s * step / ln), int(ay + (ey - ay) * s * step / ln))
        hit = next((o for o in own if o.HitTest(q, reach)), None)
        if hit is not None:
            raise ValueError("chain_link %s to %s: the link touches copper its net already holds (a %s at (%.3f, %.3f) mm): it would be joined there and hold fewer than %d vias on the path"
                             % (a, e, hit.GetClass(), pcbnew.ToMM(q.x), pcbnew.ToMM(q.y), n))
    layers = [pcbnew.F_Cu, pcbnew.B_Cu] * ((n - 3 * (n % 2)) // 2) + ([pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu] if n % 2 else []) + [pcbnew.F_Cu]
    assert len(layers) == n + 1
    at = lambda k: pcbnew.VECTOR2I(int(ax + (ex - ax) * k / (n + 1)), int(ay + (ey - ay) * k / (n + 1)))
    for k, l in enumerate(layers):
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(at(k))
        t.SetEnd(at(k + 1))
        t.SetWidth(pcbnew.FromMM(0.2))
        t.SetLayer(l)
        t.SetNet(pad[a].GetNet())
        b.Add(t)
        if k:
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(at(k))
            v.SetWidth(pcbnew.F_Cu, pcbnew.FromMM(0.45))
            v.SetDrill(pcbnew.FromMM(0.2))
            v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            v.SetNet(pad[a].GetNet())
            b.Add(v)
    b.Save(out)
    return out


def track_past_pad(board, out, net, pad):
    """The board with the one track of the named net (short name) that ends in the pad (ref.pin) drawn on, straight, to 0.2 mm past the pad:
    the pad is then joined by the middle of that track only. ValueError unless one track end and no via stand in the pad and the new end is
    0.3 mm clear of the net's other copper."""
    import math
    import pcbnew
    b = pcbnew.LoadBoard(board)
    p = next(p for f in b.GetFootprints() for p in f.Pads() if p.GetNetname().split("/")[-1] == net and "%s.%s" % (f.GetReference(), p.GetNumber()) == pad)
    own = [t for t in b.GetTracks() if t.GetNetname().split("/")[-1] == net]
    ends = [(t, k) for t in own if t.GetClass() == "PCB_TRACK" and p.IsOnLayer(t.GetLayer()) for k in (0, 1) if p.HitTest((t.GetStart(), t.GetEnd())[k])]
    if len(ends) != 1 or any(t.GetClass() == "PCB_VIA" and p.HitTest(t.GetPosition()) for t in own):
        raise ValueError("track_past_pad %s: %d track ends in the pad, or a via: one track end and no via wanted" % (pad, len(ends)))
    t, k = ends[0]
    a, e = (t.GetEnd(), t.GetStart()) if k == 0 else (t.GetStart(), t.GetEnd())      # e: the end in the pad
    ln = math.hypot(e.x - a.x, e.y - a.y)
    at = lambda d: pcbnew.VECTOR2I(int(e.x + (e.x - a.x) * d / ln), int(e.y + (e.y - a.y) * d / ln))
    d = next(d for d in range(0, pcbnew.FromMM(10), pcbnew.FromMM(0.05)) if not p.HitTest(at(d), pcbnew.FromMM(0.2)))
    if p.HitTest(a) or any(o is not t and o.HitTest(at(d), pcbnew.FromMM(0.3)) for o in own):
        raise ValueError("track_past_pad %s: the track lies in the pad, or its new end would touch copper of its net" % pad)
    (t.SetStart if k == 0 else t.SetEnd)(at(d))
    b.Save(out)
    return out


def plane_fault(board, out, kind):
    """The routed board with one fault for the plane gates, its zones filled by KiCad's own filler, saved with its project file. Every piece
    added joins copper of its own net: KiCad gives a loose piece the net of what it lies on. Returns the number of items changed. kind:
    "none"   filled again, nothing changed (the control)
    "via"    the via of ~{EFUSE_FLT} at (177.50, 131.20) and the track ends on it moved to (177.50, 131.35): build b1's via (run s7u)
    "l5line" a 0.3 mm line of FACE5_ENABLE on L5 through its own via (177.05, 132.65), x 168 to 186: it cuts the VBUSP pour in two
    "slot"   a 0.2 mm stub of FACE1_ENABLE on L3 from its own line at (148.10, 148.10) to (148.10, 147.50), into the slot of the VBUSP via row
    "viarows" the vias of VIAROWS with no other barrel within 1.4 mm and no line of another net over them: VSOLAR's on a line of their net, SDA1's on no
             copper at all since run s10a (the net's line left the place; a via on another net's pad took that net when the board was read again)"""
    import pcbnew
    copy_board(board, out)
    mm_, b = pcbnew.FromMM, pcbnew.LoadBoard(board)
    short = lambda t: t.GetNetname().split("/")[-1]
    at = lambda p, x, y: abs(p.x - mm_(x)) < 2000 and abs(p.y - mm_(y)) < 2000

    def line(layer, name, x0, y0, x1, y1, w):
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(mm_(x0), mm_(y0)))
        t.SetEnd(pcbnew.VECTOR2I(mm_(x1), mm_(y1)))
        t.SetWidth(mm_(w))
        t.SetLayer(layer)
        t.SetNetCode(next(q.GetNetCode() for q in b.GetTracks() if short(q) == name))
        b.Add(t)
        return 1
    n = 0
    if kind == "via":
        to = pcbnew.VECTOR2I(mm_(177.50), mm_(131.35))
        for t in b.GetTracks():
            if short(t) != "~{EFUSE_FLT}":
                continue
            if t.GetClass() == "PCB_VIA":
                if at(t.GetPosition(), 177.50, 131.20):
                    t.SetPosition(to)
                    n += 1
            else:
                for end, put in ((t.GetStart(), t.SetStart), (t.GetEnd(), t.SetEnd)):
                    if at(end, 177.50, 131.20):
                        put(to)
                        n += 1
    elif kind == "l5line":
        n = line(pcbnew.In4_Cu, "FACE5_ENABLE", 168.0, 132.65, 177.05, 132.65, 0.3) + line(pcbnew.In4_Cu, "FACE5_ENABLE", 177.05, 132.65, 186.0, 132.65, 0.3)
    elif kind == "slot":
        n = line(pcbnew.In2_Cu, "FACE1_ENABLE", 148.10, 148.10, 148.10, 147.50, 0.2)
    elif kind == "viarows":
        for name, pts in VIAROWS:
            for x, y in pts:
                v = pcbnew.PCB_VIA(b)
                v.SetPosition(pcbnew.VECTOR2I(mm_(x), mm_(y)))
                v.SetWidth(pcbnew.F_Cu, mm_(0.6))
                v.SetDrill(mm_(0.3))
                v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                v.SetNetCode(next(q.GetNetCode() for q in b.GetTracks() if short(q) == name))
                b.Add(v)
                n += 1
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(out)
    return n


# review O, O1: five vias 0.9 mm apart named SDA1 (their antipads merge into one slot 4.70 mm long) and six vias 1.35 mm apart on VSOLAR's
# F.Cu line (webs of 0.25 mm between their antipads: a row 7.85 mm long). No line of another net crosses either: the slot gate read nothing there
# Until run s10a the SDA1 row stood on that net's B.Cu line along y 153.55. The net is laid again elsewhere, and on KiCad's board the via at (137.55, 153.55), then
# on no copper of its own, took the net of the RF1_RST pad it stands on. The row now stands 0.95 mm north, on no pad and no track of any net and 1.45 mm or more
# from every other barrel (scratch/s10a/rowplace.py), so the five keep the net they are given
VIAROWS = (("SDA1", tuple((134.85 + 0.9 * k, 152.60) for k in range(5))), ("VSOLAR", tuple((185.90, 169.50 + 1.35 * k) for k in range(6))))


# review P, P1: rows at legal nodes that every plane gate passed, because the bounds read holes of vias alone. r1 starts 0.70 mm from the planes' west
# edge and cuts 6.7 mm into L2, L4 and the +3V3 pour; r2 cuts 31.5 mm; k3's antipads merge into the void of a through-hole part, 0.25 mm apart
PROWS = (("ILM_F0", tuple((101.20 + 0.80 * k, 165.65) for k in range(8))), ("ILM_F0", tuple((107.35 + 0.80 * k, 187.00) for k in range(39))),
         ("ILM_F0", tuple((173.00 + 1.35 * k, 177.40) for k in range(6))))


# review Q, Q1: two vias 1.25 mm apart at legal nodes, the first 0.70 mm from the planes' west edge, and a line of another net on F.Cu between
# them. The same copper in open ground failed the crossing rule; here it passed every plane gate on both readings, because the rule read holes
XE = (("ILM_F0", ((101.20, 165.65), (102.45, 165.65))),)
XE_LINE = ("SDA0", "F.Cu", (101.825, 164.65), (101.825, 166.65))
XE_FAIL = r"FAIL L2 slot \(100\.6\d\.\.103\.0\d, 165\.\d\d\.\.166\.\d\d\) \[ILM_F0\]: F\.Cu SDA0 0\.20 mm track \(101\.8\d,164\.65\)-\(101\.8\d,166\.65\), centre line (0\.\d\d) mm in the slot \(a cut of merged antipads that no hole holds\)$"


def slot_gate_filled(board, rows, lines=()):
    """The slot gate's lines on KiCad's own fill of the routed board with the vias of rows and the 0.2 mm tracks of lines (net, layer, start, end) on
    it, in memory (nothing saved: a via that touches no copper of its net keeps its net until a board is read again)."""
    import pcbnew
    import plane_slot_check
    mm_, b = pcbnew.FromMM, pcbnew.LoadBoard(board)
    for name, layer, a, e in lines:
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(mm_(a[0]), mm_(a[1])))
        t.SetEnd(pcbnew.VECTOR2I(mm_(e[0]), mm_(e[1])))
        t.SetWidth(mm_(0.2))
        t.SetLayer(b.GetLayerID(layer))
        t.SetNetCode(next(q.GetNetCode() for q in b.GetTracks() if q.GetNetname().split("/")[-1] == name))
        b.Add(t)
    for name, pts in rows:
        code = next(q.GetNetCode() for q in b.GetTracks() if q.GetNetname().split("/")[-1] == name)
        for x, y in pts:
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(pcbnew.VECTOR2I(mm_(x), mm_(y)))
            v.SetWidth(pcbnew.F_Cu, mm_(0.6))
            v.SetDrill(mm_(0.3))
            v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            v.SetNetCode(code)
            b.Add(v)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    lines = []
    plane_slot_check.report(plane_slot_check.check(b), False, say=lines.append)
    return lines


def dump_with_via(dump, out, net, x, y):
    """The board dump (escape_dump.py) with one more 0.6 / 0.3 mm via of the named net (short name) at (x, y) mm. The fault goes into
    the dump and not the board: KiCad gives a via that touches no copper of its net the net of the plane it stands in when the board is read."""
    import json
    d = json.load(open(dump))
    full = next(p["net"] for p in d["pads"] if p["net"].split("/")[-1] == net)
    d["vias"].append(dict(net=full, x=x, y=y, d=0.6, drill=0.3, top="F.Cu", bot="B.Cu"))
    json.dump(d, open(out, "w"))
    return out


def dump_with_plan(dump, out, fixture):
    """The board dump with a plan's change laid on it (planner/pb_s7u.json: tracks and vias off, tracks and vias on). Every item is keyed by net,
    layer and place, so a board that already holds the plan comes out as it is."""
    import json
    d, fx = json.load(open(dump)), json.load(open(fixture))
    r4 = lambda v: round(v, 4)
    tk = lambda t: (t["net"], t["layer"], r4(t["x1"]), r4(t["y1"]), r4(t["x2"]), r4(t["y2"]))
    vk = lambda v: (v["net"], r4(v["x"]), r4(v["y"]))
    off_t, off_v = {tuple(t) for t in fx["off"]["tracks"]}, {tuple(v) for v in fx["off"]["vias"]}
    d["tracks"] = [t for t in d["tracks"] if tk(t) not in off_t]
    d["vias"] = [v for v in d["vias"] if vk(v) not in off_v]
    have_t, have_v = {tk(t) for t in d["tracks"]}, {vk(v) for v in d["vias"]}
    for net, layer, x1, y1, x2, y2, w in fx["on"]["tracks"]:
        if (net, layer, x1, y1, x2, y2) not in have_t:
            d["tracks"].append(dict(net=net, layer=layer, w=w, x1=x1, y1=y1, x2=x2, y2=y2, arc=False))
    for net, x, y, dia, drill in fx["on"]["vias"]:
        if (net, x, y) not in have_v:
            d["vias"].append(dict(net=net, x=x, y=y, d=dia, drill=drill, top="F.Cu", bot="B.Cu"))
    json.dump(d, open(out, "w"))
    return out


ITEM_B = (("F.Cu", [(13.8, 23.9), (10.65, 27.05), (-8.05, 27.05), (-9.7, 25.4), (-10.0, 25.4), (-10.65, 24.75), (-10.65, 23.6), (-9.8, 22.75), (-9.8, 21.15), (-10.55, 20.4),
                     (-13.35, 20.4), (-13.9, 19.85), (-14.45, 19.85)]),
          ("B.Cu", [(-14.45, 19.85), (-14.9, 19.4), (-19.1, 19.4), (-19.65, 18.85)]),
          ("F.Cu", [(-19.65, 18.85), (-17.1, 16.3)]))


def with_item_b(board, out):
    """The board with item B of the placement proposal laid again as run s7q planned it: INH_EN3 from J15.2 to Q3.4 through the door at
    D20.3, 0.2 mm lines and a via at each change of layer (ITEM_B, frame of U18). Legal copper that passed every gate of 743c7a7 and left
    BIAS_BAT, BIAS_SOL and RBF_IN at D20 one shared via site (review I, F1)."""
    import pcbnew
    b = pcbnew.LoadBoard(board)
    u = next(f for f in b.GetFootprints() if f.GetReference() == "U18").GetPosition()
    net = next(p.GetNet() for f in b.GetFootprints() for p in f.Pads() if p.GetNetname().split("/")[-1] == "INH_EN3")
    at = lambda q: pcbnew.VECTOR2I(u.x + pcbnew.FromMM(q[0]), u.y + pcbnew.FromMM(q[1]))
    for layer, pts in ITEM_B:
        for a, e in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(at(a))
            t.SetEnd(at(e))
            t.SetWidth(pcbnew.FromMM(0.2))
            t.SetLayer(b.GetLayerID(layer))
            t.SetNet(net)
            b.Add(t)
    for q in (ITEM_B[1][1][0], ITEM_B[1][1][-1]):
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(at(q))
        v.SetWidth(pcbnew.F_Cu, pcbnew.FromMM(0.6))
        v.SetDrill(pcbnew.FromMM(0.3))
        v.SetNet(net)
        b.Add(v)
    b.Save(out)
    return out


def without_via_at(board, out, net, at):
    """The board without the via of the named net that stands nearest to the point at (x, y) in mm."""
    import pcbnew
    b = pcbnew.LoadBoard(board)
    vs = [t for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname().split("/")[-1] == net]
    b.Remove(min(vs, key=lambda v: (pcbnew.ToMM(v.GetPosition().x) - at[0]) ** 2 + (pcbnew.ToMM(v.GetPosition().y) - at[1]) ** 2))
    b.Save(out)
    return out


REMOVED = []      # items taken off a board stay referenced: once the wrappers of the fault line's 156 tracks were collected, every later LoadBoard of the process gave a bare SwigPyObject (run s7w)


def without_tracks(board, out, net, vias=False, box=None, width=None):
    """The board without the tracks of the named net (its vias stay unless vias is set). box (x0, y0, x1, y1) in mm: only the tracks with both
    ends inside it; width in mm: only the tracks of that width."""
    import pcbnew
    b = pcbnew.LoadBoard(board)
    mm = pcbnew.ToMM
    inside = lambda q: box is None or (box[0] <= mm(q.x) <= box[2] and box[1] <= mm(q.y) <= box[3])
    ts = [t for t in b.GetTracks() if (vias or t.Type() != pcbnew.PCB_VIA_T) and t.GetNetname().split("/")[-1] == net
          and inside(t.GetStart()) and inside(t.GetEnd()) and (width is None or abs(mm(t.GetWidth()) - width) < 1e-6)]
    for t in ts:
        b.Remove(t)
    REMOVED.extend(ts)
    b.Save(out)
    return out


def r136_back(board, out, stub=True):
    """The routed board as the pocket at Q41 stood before run s10c moved R136 (tiles.LATE_MOVE): R136 back where the tile placed it, INH_EN3's copper
    between Q41, Q3 and R136's new place taken off (plan p1's gate tie), and run s7u's stub Q41.4 to R136.1 drawn again (stub=False leaves it off)."""
    import pcbnew
    b = pcbnew.LoadBoard(board); MM = pcbnew.FromMM
    f = b.FindFootprintByReference("R136"); f.SetPosition(pcbnew.VECTOR2I(MM(145.75), MM(173.5))); f.SetOrientationDegrees(0)
    ts = [t for t in b.GetTracks() if t.GetNetname().split("/")[-1] == "INH_EN3" and all(142.5 <= pcbnew.ToMM(q.x) <= 151.0 and 172.8 <= pcbnew.ToMM(q.y) <= 178.0
          for q in ((t.GetPosition(),) if t.Type() == pcbnew.PCB_VIA_T else (t.GetStart(), t.GetEnd())))]
    for t in ts:
        b.Remove(t)
    REMOVED.extend(ts)
    if stub:
        net = next(p.GetNet() for p in f.Pads() if p.GetNumber() == "1")
        for a, e in (((144.05, 173.95), (144.3, 173.7)), ((144.3, 173.7), (145.1, 173.7))):
            t = pcbnew.PCB_TRACK(b); t.SetLayer(pcbnew.F_Cu); t.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1]))); t.SetEnd(pcbnew.VECTOR2I(MM(e[0]), MM(e[1])))
            t.SetWidth(MM(0.2)); t.SetNet(net); b.Add(t)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(out)
    for e in ("kicad_pro", "kicad_dru"):
        shutil.copyfile(board[:-len("kicad_pcb")] + e, out[:-len("kicad_pcb")] + e)
    return out


def without_longest(board, out, net, layer):
    """The board without the longest track of the named net on one layer (a second break of the net)."""
    import pcbnew
    b = pcbnew.LoadBoard(board)
    ts = [t for t in b.GetTracks() if t.Type() != pcbnew.PCB_VIA_T and t.GetNetname().split("/")[-1] == net and b.GetLayerName(t.GetLayer()) == layer]
    b.Remove(max(ts, key=lambda t: t.GetLength()))
    b.Save(out)
    return out


def without_track_at(board, out, net, layer, at):
    """The board without the track of the named net on one layer that passes nearest to the point at (x, y) in mm."""
    import pcbnew
    b = pcbnew.LoadBoard(board)
    q = pcbnew.VECTOR2I(pcbnew.FromMM(at[0]), pcbnew.FromMM(at[1]))
    ts = [t for t in b.GetTracks() if t.Type() != pcbnew.PCB_VIA_T and t.GetNetname().split("/")[-1] == net and b.GetLayerName(t.GetLayer()) == layer]
    def dist(t):
        s, e = t.GetStart(), t.GetEnd(); dx, dy = e.x - s.x, e.y - s.y; L2 = dx * dx + dy * dy
        u = 0 if L2 == 0 else max(0.0, min(1.0, ((q.x - s.x) * dx + (q.y - s.y) * dy) / L2))
        return ((s.x + u * dx - q.x) ** 2 + (s.y + u * dy - q.y) ** 2) ** 0.5
    b.Remove(min(ts, key=dist))
    b.Save(out)
    return out


def acute_corners(board, out, n):
    """The board with n more corners of 45 degrees inside (two F.Cu GND tracks from one point each), 3 mm apart from (5, 5) mm on, off every pad and via."""
    import pcbnew
    b = pcbnew.LoadBoard(board)
    net = next(p.GetNet() for f in b.GetFootprints() for p in f.Pads() if p.GetNetname() == "GND")
    for i in range(n):
        for dy in (0, 2):
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(5), pcbnew.FromMM(5 + 3 * i)))
            t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(7), pcbnew.FromMM(5 + 3 * i + dy)))
            t.SetWidth(pcbnew.FromMM(0.2))
            t.SetLayer(pcbnew.F_Cu)
            t.SetNet(net)
            b.Add(t)
    b.Save(out)
    return out


def pack_overlap(board, out):
    """The routed board with PACK-'s join at R136's first place as run s10c laid it: the late line from Q3.1 north to (146.16, 173.55), and the pack
    stage's line from (146.26, 173.50) to (147.16, 172.60), in place of run s10d's line through (146.16, 173.60). Two round ends 0.112 mm apart."""
    import pcbnew
    b = pcbnew.LoadBoard(board); MM = pcbnew.FromMM
    gone = {((146.16, 173.8), (146.16, 173.6)), ((146.16, 173.6), (147.16, 172.6))}
    ts = [t for t in b.GetTracks() if t.Type() == pcbnew.PCB_TRACE_T and t.GetNetname().split("/")[-1] == "PACK-"
          and ((round(pcbnew.ToMM(t.GetStart().x), 3), round(pcbnew.ToMM(t.GetStart().y), 3)), (round(pcbnew.ToMM(t.GetEnd().x), 3), round(pcbnew.ToMM(t.GetEnd().y), 3))) in gone]
    assert len(ts) == 2, "pack_overlap: run s10d's two segments are not on the board"
    net = ts[0].GetNet()
    for t in ts:
        b.Remove(t)
    for a, e in (((146.16, 173.8), (146.16, 173.55)), ((146.26, 173.5), (147.16, 172.6))):
        t = pcbnew.PCB_TRACK(b); t.SetLayer(pcbnew.F_Cu); t.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1]))); t.SetEnd(pcbnew.VECTOR2I(MM(e[0]), MM(e[1])))
        t.SetWidth(MM(0.25)); t.SetNet(net); b.Add(t)
    b.Save(out)
    return out


def pack_body_end(board, out, end):
    """The routed board with R136.2's PACK- line stopped short of the y 172.9 run: its 45-degree line (150.40, 174.15)-(151.40, 173.15) cut at
    (150.90, 173.65) and its vertical stub (151.40, 173.15)-(151.40, 172.90) re-drawn as the line's second half, to `end`: on no end, pad or via
    (review Y's mutate2.py; both tracks are moved, none removed: a removed track makes this process's next LoadBoard return a bare SWIG object)."""
    import pcbnew
    b = pcbnew.LoadBoard(board); P = lambda x, y: pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)); n = 0
    for t in b.GetTracks():
        if t.Type() != pcbnew.PCB_TRACE_T or t.GetNetname().split("/")[-1] != "PACK-": continue
        e = {(round(pcbnew.ToMM(t.GetStart().x), 3), round(pcbnew.ToMM(t.GetStart().y), 3)), (round(pcbnew.ToMM(t.GetEnd().x), 3), round(pcbnew.ToMM(t.GetEnd().y), 3))}
        if e == {(150.4, 174.15), (151.4, 173.15)}: t.SetStart(P(150.4, 174.15)); t.SetEnd(P(150.9, 173.65)); n += 1
        elif e == {(151.4, 173.15), (151.4, 172.9)}: t.SetStart(P(150.9, 173.65)); t.SetEnd(P(*end)); n += 1
    assert n == 2, "pack_body_end: R136.2's stub and 45-degree line are not on the board"
    b.Save(out)
    return out


def pair_stub(board, out):
    """The board with a 1.1 mm USB_D+ track on L3 that leaves the middle of the line's longest L3 run square to it, on
    the side away from USB_D-, and ends on free copper: a stub."""
    import pcbnew
    b = pcbnew.LoadBoard(board)
    mm_ = pcbnew.FromMM
    on = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetLayer() == pcbnew.In2_Cu]
    line = max((t for t in on if t.GetNetname().split("/")[-1] == "USB_D+"), key=lambda t: t.GetLength())
    a, e = line.GetStart(), line.GetEnd()
    mid, ln = pcbnew.VECTOR2I((a.x + e.x) // 2, (a.y + e.y) // 2), line.GetLength()
    for side in (1, -1):
        end = pcbnew.VECTOR2I(int(mid.x - side * (e.y - a.y) / ln * mm_(1.1)), int(mid.y + side * (e.x - a.x) / ln * mm_(1.1)))
        if not any(t.HitTest(end, mm_(0.6)) for t in b.GetTracks() if t is not line and (t.GetClass() == "PCB_VIA" or t.GetLayer() == pcbnew.In2_Cu)):
            break
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(mid)
    t.SetEnd(end)
    t.SetWidth(mm_(0.2))
    t.SetLayer(pcbnew.In2_Cu)
    t.SetNet(line.GetNet())
    b.Add(t)
    b.Save(out)
    return out


def moved_part(board, out, ref, dx, dy):
    """The board with one footprint moved by (dx, dy) nm."""
    import pcbnew
    b = pcbnew.LoadBoard(board)
    f = b.FindFootprintByReference(ref)
    f.SetPosition(pcbnew.VECTOR2I(f.GetPosition().x + dx, f.GetPosition().y + dy))
    b.Save(out)
    return out


def second_part(board, out, ref):
    """The board with one more footprint of the same reference, at another place (review D's mutation)."""
    import pcbnew
    b = pcbnew.LoadBoard(board)
    f = pcbnew.FOOTPRINT(b)
    f.SetReference(ref)
    f.SetPosition(pcbnew.VECTOR2I(1, 2))
    b.Add(f)
    b.Save(out)
    return out


def feed_orders(board, work):
    """The routed board 6 times, the three segments of each RF feed in each of their orders: the segment blocks stand in the file in that
    order and carry the feed's own UUIDs in rising order, so the order holds whether KiCad keeps the file's or sorts by UUID."""
    import itertools
    text = open(board).read()
    out = []
    for i, order in enumerate(itertools.permutations(range(3))):
        t = text
        for net in ("/RF1_ANT", "/RF2_ANT"):
            blocks = [m for m in re.finditer(r'\t\(segment\n(?:\t\t\((?!net|uuid).*\n)+\t\t\(net "%s"\)\n\t\t\(uuid "([0-9a-f-]+)"\)\n\t\)\n' % re.escape(net), t)]
            assert len(blocks) == 3 and all(a.end() == b.start() for a, b in zip(blocks, blocks[1:])), "%s: %d segment blocks, or not in a row" % (net, len(blocks))
            ids = sorted(m.group(1) for m in blocks)
            new = "".join(blocks[k].group(0).replace(blocks[k].group(1), "@%d@" % n) for n, k in enumerate(order))
            for n, u in enumerate(ids):
                new = new.replace("@%d@" % n, u)
            t = t[:blocks[0].start()] + new + t[blocks[-1].end():]
        out.append(copy_board(board, os.path.join(work, "feedorder%d.kicad_pcb" % i)))
        open(out[-1], "w").write(t)
    return out


def courtyard_step(board, out, ref, step):
    """The board with a step of `step` nm cut into one courtyard line of ref: the line starts `step` further on, and a
    new line of that length joins it to where it started (the Molex Pico-Lock courtyard as the library draws it)."""
    import pcbnew
    b = pcbnew.LoadBoard(board)
    f = b.FindFootprintByReference(ref)
    g = next(g for g in f.GraphicalItems() if g.GetLayer() == pcbnew.F_CrtYd and g.GetClass() == "PCB_SHAPE" and g.GetShape() == pcbnew.SHAPE_T_SEGMENT
             and (g.GetStart().x == g.GetEnd().x or g.GetStart().y == g.GetEnd().y))
    a, e = g.GetStart(), g.GetEnd()
    n = max(abs(e.x - a.x), abs(e.y - a.y))
    q = pcbnew.VECTOR2I(a.x + (e.x - a.x) * step // n, a.y + (e.y - a.y) * step // n)
    s = pcbnew.PCB_SHAPE(f, pcbnew.SHAPE_T_SEGMENT)
    s.SetLayer(pcbnew.F_CrtYd)
    s.SetStart(a)
    s.SetEnd(q)
    s.SetWidth(g.GetWidth())
    g.SetStart(q)
    f.Add(s)
    b.Save(out)
    return out


def foreign_exclusions(board, keep=0):
    """The project file beside the board with the item UUIDs of its DRC exclusions, all but the first `keep`, made another build's."""
    pro = board[:-len("kicad_pcb")] + "kicad_pro"
    with open(pro) as f:
        cfg = json.load(f)
    excl = cfg["board"]["design_settings"]["drc_exclusions"]
    for e in excl[keep:]:
        k = e[0].split("|")
        e[0] = "|".join(k[:3] + [str(uuid.uuid4()), str(uuid.uuid4())])
    with open(pro, "w") as f:
        json.dump(cfg, f, indent=2)


def drc(board, tools_dir):
    subprocess.run([KICAD_CLI, "pcb", "drc", "--severity-all", "--all-track-errors", "--format", "json", "-o", board + ".drc.json", board],
                   capture_output=True)
    return run(["python3", os.path.join(tools_dir, "drc_gate.py"), board + ".drc.json"])


def placement_cases(work, sound, pre, py):
    """The placement on record, and courtyards KiCad can build two ways (the J24 drift of 2026-11-28: 9 nm, another
    copper hash). pre: a board of this build, before or after routing."""
    pl = os.path.join(work, "placement")
    os.makedirs(os.path.join(pl, "tiles"))
    pb = shutil.copyfile(pre, os.path.join(pl, "b.kicad_pcb"))
    pc, cc = os.path.join(sound, "placement_check.py"), os.path.join(sound, "courtyard_check.py")
    run([py, pc, pb, "--write"])
    rc, out, err = run([py, pc, pb])
    case("placement: the board against its own record passes", rc == 0 and ", 0 differ" in out, out)
    rc, out, err = run([py, pc, moved_part(pb, os.path.join(pl, "b.kicad_pcb"), "J24", 0, -9)])
    case("placement: J24 9 nm north of the record fails, named with its distance",
         rc == 1 and "FAIL placement J24" in out and "-9 nm in y" in out and ", 1 differ" in out, out)
    rc, out, err = run([py, pc, second_part(pre, os.path.join(pl, "b.kicad_pcb"), "C1")])
    case("placement: a second footprint with the reference C1 fails", rc == 1 and "FAIL placement C1: 2 footprints share the reference" in out and ", 1 differ" in out, out)
    # the gate as rebuild_cardedge.sh runs it (placement_gate.sh), on the board with J24 moved
    pg, logs = os.path.join(sound, "placement_gate.sh"), os.path.join(pl, "logs")
    os.makedirs(logs)
    moved_part(pre, pb, "J24", 0, -9)
    rc, out, err = run(["sh", pg, pb, logs])
    case("placement gate: a moved part stops the build", rc == 1 and "FAIL placement: not the placement on record" in out and "gate OFF" not in out, out)
    rc, out, err = run(["sh", pg, pb, logs], HUBCORE_PLACEMENT="new")
    case("placement gate: HUBCORE_PLACEMENT=new passes the moved part and says the gate is off",
         rc == 0 and "FAIL placement J24" in out and out.strip().splitlines()[-1] == "placement gate OFF (HUBCORE_PLACEMENT=new)", out)
    crashed = tools(work, "place_crash", [("placement_check.py", "    on_board = rows(pcbnew.LoadBoard(pcb))\n", "    on_board = rows(pcbnew.LoadBoard(pcb))[0][9]\n")])
    for env in ({}, dict(HUBCORE_PLACEMENT="new")):
        rc, out, err = run(["sh", os.path.join(crashed, "placement_gate.sh"), pb, logs], **env)
        case("placement gate: a check that crashed fails%s" % (" with HUBCORE_PLACEMENT=new too" if env else ""),
             rc == 1 and "FAIL placement: placement_check.py did not finish" in out and "gate OFF" not in out, out)
    shutil.copyfile(pre, pb)
    rc, out, err = run(["sh", pg, pb, logs])
    case("placement gate: the board on its record passes, with no line about the gate being off", rc == 0 and ", 0 differ" in out and "gate OFF" not in out, out)
    os.remove(os.path.join(pl, "tiles", "placement.tsv"))
    rc, out, err = run([py, pc, pb])
    case("placement: no record fails", rc == 1 and "no record" in out, out)
    rc, out, err = run([py, cc, pre, "--trials", "20"])
    case("courtyard: no footprint of the board has a courtyard KiCad can build two ways (20 rebuilds each)", rc == 0 and "; 0 failures" in out, out)
    for step, want in ((20000, 1), (40000, 1), (40001, 0)):
        rc, out, err = run([py, cc, courtyard_step(pre, os.path.join(pl, "step.kicad_pcb"), "J24", step)])
        case("courtyard: a %d nm step in J24's courtyard %s" % (step, "fails" if want else "passes"),
             rc == want and (("FAIL courtyard J24" in out) == bool(want)), out)


def planner_python():
    """The planner's python by the rule of planner/env.sh: HUBCORE_PLANNER_PY when set, else the venv of the stage 5 review."""
    return os.environ.get("HUBCORE_PLANNER_PY") or os.path.expanduser("~/hub-core-evidence/routing/stage5/review2/venv/bin/python3")


def main():
    if not os.path.exists(planner_python()):      # before the first case: the planner's cases are the last ones
        print("FAIL gates_test: no python at %s (set HUBCORE_PLANNER_PY to one with numpy, scipy and shapely); no case ran" % planner_python())
        return 1
    if subprocess.run([planner_python(), "-c", "import numpy, scipy, shapely"], capture_output=True).returncode:      # review P, P7: found out 25 minutes in
        print("FAIL gates_test: %s cannot import numpy, scipy and shapely (set HUBCORE_PLANNER_PY to a python that holds all three); no case ran" % planner_python())
        return 1
    pre, routed = sys.argv[1], sys.argv[2]
    work = tempfile.mkdtemp(prefix="gates_test_")
    py = sys.executable
    sound = tools(work, "sound")
    board = copy_board(pre, os.path.join(work, "pre.kicad_pcb"))
    log = os.path.join(work, "narrow.log")
    with open(log, "w") as f:
        f.write("stage feeds: 8 connections routed, 0 GND straps, 0 failed, 0 neck-downs: \nNARROW VSOLAR J41.2 0.5 mm, 1 searches at 1.5 mm\n")

    # narrow_gate
    rc, out, err = run(["python3", os.path.join(sound, "narrow_gate.py"), "--selftest"])
    case("narrow_gate: selftest", rc == 0, out)
    rc, out, err = run(["python3", os.path.join(sound, "narrow_gate.py"), log])
    case("narrow_gate: a NARROW line is not accepted by the empty list", rc == 1 and "not accepted" in out, out)
    entry = '("feeds", "NARROW", "VSOLAR", "J41.2", "0.5", "test")'
    for name, accepted, want in (
            ("its own entry accepts the line", "(%s,)" % entry, 0),
            ("a comma missing after the only entry is refused", "(%s)" % entry, 1),
            ("a comma missing between two entries is refused", "(%s %s)" % (entry, entry.replace("J41.2", "J42.2")), 1),
            ("a comma missing between two prefix strings is refused", '("NARROW VSOLAR J41.2 " "NARROW VSOLAR J42.2 ")', 1),
            ("a stale entry fails", "(%s, %s)" % (entry, entry.replace("J41.2", "J42.2")), 1)):
        d = tools(work, "narrow_%d" % len(RESULTS), [("narrow_gate.py", "ACCEPTED = ()", "ACCEPTED = " + accepted)])
        rc, out, err = run(["python3", os.path.join(d, "narrow_gate.py"), log])
        case("narrow_gate: " + name, (rc != 0) == bool(want), out + err)

    # stage inputs
    probe = [("zz_probe.py", "X = 1\n")]
    rc, base_rows, err = run([py, os.path.join(sound, "maze_route.py"), "--inputs", "feeds"])
    case("stage inputs: --inputs lists the tools as they stand", rc == 0 and "file zz_probe.py" not in base_rows, err)
    for name, edit in (("at the top of maze_route.py", ("maze_route.py", "import rs_lib  # noqa: E402\n", "import rs_lib  # noqa: E402\nfrom zz_probe import X  # noqa\n")),
                       ("in maze_net.py", ("maze_net.py", "import variant as _variant  # noqa: E402\n", "import variant as _variant  # noqa: E402\nimport zz_probe  # noqa\n"))):
        d = tools(work, "inputs_%d" % len(RESULTS), [edit], probe)
        rc, rows, err = run([py, os.path.join(d, "maze_route.py"), "--inputs", "feeds"])
        with open(os.path.join(d, "zz_probe.py"), "w") as f:
            f.write("X = 2\n")
        rc2, rows2, err = run([py, os.path.join(d, "maze_route.py"), "--inputs", "feeds"])
        case("stage inputs: a module imported %s is in the key, and an edit to it changes the key" % name,
             rc == 0 and rc2 == 0 and "file zz_probe.py" in rows and rows != rows2, err)
    # a module every stage of this board loads without a word in any list: buses.py, and the signal stages' key with it
    d = tools(work, "buses", [("buses.py", '"""Signal buses of', '"""Edited. Signal buses of')])
    for stage in ("drops", "mcubus", "power"):
        rows = run([py, os.path.join(sound, "maze_route.py"), "--inputs", stage])[1]
        rows2 = run([py, os.path.join(d, "maze_route.py"), "--inputs", stage])[1]
        diff = [a.split()[1] for a, b in zip(rows.splitlines(), rows2.splitlines()) if a != b]
        case("stage inputs: an edit to buses.py changes the key of %s, and nothing else in it" % stage, diff == ["buses.py"], str(diff))
    rc, out, err = run([py, os.path.join(sound, "maze_route.py"), board, "feeds", "--dry"])
    key = run([py, os.path.join(sound, "stage_cache.py"), "key", board, "feeds"])[1].split()
    ran = dict(re.findall(r"^(inputs|board) (\w+)$", out, re.M))
    case("stage inputs: the sound feeds stage runs, and loaded the inputs and the board its key was made of",
         rc == 0 and " 0 failed" in out and key[1:] == [ran.get("inputs"), ran.get("board")], err)
    with open(os.path.join(work, "stage.log"), "w") as f:
        f.write(out)
    d = tools(work, "late", [("maze_route.py", "# a tools/ module imported where --inputs", "import zz_probe  # noqa\n# a tools/ module imported where --inputs")], probe)
    rc, out, err = run([py, os.path.join(d, "maze_route.py"), board, "feeds", "--dry"])
    case("stage inputs: a module imported where --inputs does not see it stops the stage", rc != 0 and "zz_probe.py imported where" in err, err)

    # stage cache
    cache = os.path.join(work, "cache")
    code = "import sys; sys.path.insert(0, %r); import stage_cache; print(stage_cache.root())" % sound
    case("stage cache: off without HUBCORE_STAGE_CACHE, with a log folder set", run(["python3", "-c", code], HUBCORE_LOGDIR=work)[1].strip() == "None")
    case("stage cache: off when HUBCORE_STAGE_CACHE=off", run(["python3", "-c", code], HUBCORE_STAGE_CACHE="off")[1].strip() == "None")
    rc, out, err = run([py, os.path.join(sound, "stage_cache.py"), "store", board, key[0], os.path.join(work, "stage.log"), key[1], "0" * 16], HUBCORE_STAGE_CACHE=cache)
    case("stage cache: no store when the board the run loaded is not the key's", "not stored" in out and not os.path.exists(os.path.join(cache, key[0])), out)
    rc, out, err = run([py, os.path.join(sound, "stage_cache.py"), "store", board, key[0], os.path.join(work, "stage.log")] + key[1:], HUBCORE_STAGE_CACHE=cache)
    case("stage cache: stored when both are", os.path.exists(os.path.join(cache, key[0], "meta.json")), out + err)

    # ABI
    load = "import sys; sys.path.insert(0, %r); import maze_rs_glue; maze_rs_glue.load()"
    case("ABI: the library fits maze_rs_glue.py", run([py, "-c", load % sound])[0] == 0)
    d = tools(work, "abi_field", [("maze_rs_glue.py", '("fin_ref", c_int), ("chain_len", c_int)]', '("fin_ref", c_int), ("chain_len", c_int), ("added", c_int64)]')])
    rc, out, err = run([py, "-c", load % d])
    case("ABI: a field added to maze_rs_glue.Search is refused", rc != 0 and "Search is" in err, err)
    d = tools(work, "abi_number", [("maze_rs_glue.py", "ABI = 2 ", "ABI = 3 ")])
    rc, out, err = run([py, "-c", load % d])
    case("ABI: another ABI number is refused", rc != 0 and "mz_abi() is 2" in err, err)
    d = tools(work, "abi_grid", [("maze_route.py", '("nx", ctypes.c_int), ("ny", ctypes.c_int)]', '("nx", ctypes.c_int), ("ny", ctypes.c_int), ("added", ctypes.c_double)]')])
    rc, out, err = run([py, os.path.join(d, "maze_route.py"), board, "feeds", "--dry"])
    case("ABI: a field added to maze_route._Grid is refused", rc != 0 and "Grid is" in err, err)

    # source hash
    case("source hash: the libraries were built from this source", run(["python3", os.path.join(sound, "rs_lib.py"), "check"])[0] == 0)
    d = tools(work, "nested", files=[("maze_rs/src/deep/more.rs", "// new\n")])
    rc, out, err = run(["python3", os.path.join(d, "rs_lib.py"), "check"])
    case("source hash: a .rs file added below src/ makes the library stale", rc != 0, err)

    # DRC
    rc, out, err = drc(copy_board(routed, os.path.join(work, "routed.kicad_pcb")), sound)
    case("DRC: the routed board passes", rc == 0, out + err)
    pad = near_pad_track(os.path.join(work, "routed.kicad_pcb"), copy_board(routed, os.path.join(work, "near.kicad_pcb")))
    rc, out, err = drc(os.path.join(work, "near.kicad_pcb"), sound)
    case("DRC: a track 0.1 mm from %s fails" % pad, rc == 1 and "clearance" in out.split("; excluded by the project file")[0], out + err)
    # stage 6 review B2: the waiver is the project file's exclusions, written by rule, and the pair of board and project file
    rc, out, err = run(["python3", os.path.join(sound, "exclusion_pairs.py"), os.path.join(work, "routed.kicad_pcb")])
    n_excl = int(re.search(r"exclusion pairing: (\d+) of", out + " exclusion pairing: 0 of").group(1))
    case("DRC pair: every exclusion of the routed board's project file names items of the board", rc == 0 and n_excl > 0 and ", 0 failures" in out, out + err)
    other = copy_board(routed, os.path.join(work, "otherpro.kicad_pcb"))
    foreign_exclusions(other)
    rc, out, err = run(["python3", os.path.join(sound, "exclusion_pairs.py"), other])
    case("DRC pair: a project file whose exclusions name the UUIDs of another build fails the pairing check",
         rc == 1 and "exclusion pairing: 0 of %d" % n_excl in out and "%d failures" % n_excl in out, out + err)
    rc, out, err = drc(other, sound)
    case("DRC: the board with another build's project file fails, every waived pad an error that is not excluded",
         rc == 1 and "FAIL, %d not excluded" % n_excl in out and "errors not excluded: pth_inside_courtyard %d;" % n_excl in out, out + err)
    one = copy_board(routed, os.path.join(work, "oneless.kicad_pcb"))
    foreign_exclusions(one, keep=n_excl - 1)
    rc, out, err = drc(one, sound)
    case("DRC: one error that is not excluded fails (no allowance by count)", rc == 1 and "errors not excluded: pth_inside_courtyard 1;" in out, out + err)
    report = '{"violations": [{"type": "silk_overlap", "severity": "error", "excluded": true}, {"type": "pth_inside_courtyard", "severity": "error", "excluded": true}], "unconnected_items": [{}]}'
    with open(os.path.join(work, "excl.drc.json"), "w") as f:
        f.write(report)
    rc, out, err = run(["python3", os.path.join(sound, "drc_gate.py"), os.path.join(work, "excl.drc.json")])
    case("DRC: an excluded violation of a type the rule does not write fails; unconnected items do not",
         rc == 1 and "FAIL, 1 not excluded" in out and "silk_overlap (excluded" in out and "unconnected items 1" in out, out + err)
    rc, out, err = run([py, os.path.join(sound, "cradle_exclusions.py"), other, os.path.join(work, "otherpro.kicad_pcb.drc.json")])
    rc2, out2, err2 = drc(other, sound)
    case("DRC: cradle_exclusions.py on that board and its report writes the pair again, and the board passes",
         rc == 0 and rc2 == 0 and "pth_inside_courtyard %d;" % n_excl in out2 and "cradle exclusions: %d written by rule" % n_excl in out, out + out2 + err2)

    # late moves (tiles.LATE_MOVE): the routed board passes; a target inside a courtyard fails once the part is moved there,
    # and a table the board does not follow fails as it stands
    lm = "late_move_check.py"
    rc, out, err = run([py, os.path.join(sound, lm), os.path.join(work, "routed.kicad_pcb")])
    case("late move: the routed board passes", rc == 0 and ", 0 failures" in out, out + err)
    d = tools(work, "late_court", [("tiles.py", '"TP8": ("U13", (-1.965, -13.22)),', '"TP8": ("U13", (-0.9, -13.22)),')])
    rc, out, err = run([py, os.path.join(d, lm), os.path.join(work, "routed.kicad_pcb")])
    case("late move: a part that is not where the table says fails", rc == 1 and "tiles.LATE_MOVE says" in out, out + err)
    moved = copy_board(routed, os.path.join(work, "late_court.kicad_pcb"))
    run([py, os.path.join(d, "route_recipes.py"), moved, "--late"])
    rc, out, err = run([py, os.path.join(d, lm), moved])
    case("late move: a target that overlaps a courtyard fails", rc == 1 and "courtyard overlaps the courtyard of R110" in out and "tiles.LATE_MOVE says" not in out, out + err)

    # R169 (the RILM of U45, moved 0.35 mm along its own row in tile deploy: stage 6 step 5c): a table the board does not follow
    # fails; its own tile's keep boxes are the only ones not counted for it (with that rule off it fails on them)
    d = tools(work, "late_r169", [("tiles.py", "R169_SHIFT = 0.35", "R169_SHIFT = 0.45")])
    rc, out, err = run([py, os.path.join(d, lm), os.path.join(work, "routed.kicad_pcb")])
    case("late move: R169 not where the table says fails", rc == 1 and "R169: at (104.220, 123.150), tiles.LATE_MOVE says (104.120, 123.150)" in out, out + err)
    d = tools(work, "late_own", [(lm, "        if OWN.get(ref) == name and on == u:\n            continue\n", "")])
    rc, out, err = run([py, os.path.join(d, lm), os.path.join(work, "routed.kicad_pcb")])
    case("late move: R169 measured against its own tile's keep boxes fails (only those are left out for it)", rc == 1 and "R169: pad copper with its 0.2 mm clearance reaches" in out and "keep box of tile deploy" in out and "FAIL late move R7" not in out and "FAIL late move TP8" not in out, out + err)

    # review C2-4: only the boxes on the part it stands beside (U45) are left out: R169 on the side keep box of U47, 6 mm away in its own tile, fails
    r169 = '"R169": ("U45", (2.1, round(-0.93 - R169_SHIFT, 4))),'
    d = tools(work, "late_unit", [("tiles.py", r169, '"R169": ("U45", (10.4, 6.25)),')])
    moved = copy_board(routed, os.path.join(work, "late_unit.kicad_pcb"))
    run([py, os.path.join(d, "route_recipes.py"), moved, "--late"])
    rc, out, err = run([py, os.path.join(d, lm), moved])
    case("late move: R169 on a keep box of another unit of its own tile fails", rc == 1 and "R169: pad copper with its 0.2 mm clearance reaches 1.070 mm into a keep box of tile deploy" in out
         and "tiles.LATE_MOVE says" not in out, out + err)
    # review C2-5: a copper_late_off list the board does not follow fails the late pass; the pass run again on the routed board takes nothing off and passes
    moved = copy_board(routed, os.path.join(work, "late_again.kicad_pcb"))
    rc, out, err = run([py, os.path.join(sound, "route_recipes.py"), moved, "--late"])
    case("late pass: run again on the routed board it moves nothing and passes", rc == 0 and "late moves: 0 of 14 moved now" in out and "0 drawing errors" in out, out + err)
    d = tools(work, "late_stale", [("tiles.py", "R169_SHIFT = 0.35", "R169_SHIFT = 0.45")])
    rc, out, err = run([py, os.path.join(d, "route_recipes.py"), copy_board(routed, os.path.join(work, "late_stale.kicad_pcb")), "--late"])
    case("late pass: a copper_late_off segment that is not on the board fails", rc == 1 and out.count("FAIL deploy U45.") == 3 and "copper_late_off segment" in out and "is not on the board" in out, out + err)

    # run s10c: copper_late_off takes listed vias off too (C93's ground via, C73 moved beside it); a listed via that is not on the board fails
    import recipes as _rc
    _vx = _rc.mcu_vcap_shared("U18")[0][1][2]
    moved = copy_board(pre, os.path.join(work, "late_via.kicad_pcb"))
    rc, out, err = run([py, os.path.join(sound, "route_recipes.py"), moved, "--late"])
    rc2, vias, err2 = run([py, "-c", "import sys, pcbnew\nb = pcbnew.LoadBoard(sys.argv[1]); u = b.FindFootprintByReference('U18').GetPosition()\n"
                          "print(sum(1 for v in b.GetTracks() if v.GetClass() == 'PCB_VIA' and v.GetNetname() == 'GND' and abs(pcbnew.ToMM(v.GetPosition().x - u.x) - %r) < 1e-4 "
                          "and abs(pcbnew.ToMM(v.GetPosition().y - u.y) - %r) < 1e-4))" % _vx, moved])
    case("late pass: on the board before feeds it takes C93's ground via off with C73's move (copper_late_off holds vias since run s10c)",
         rc == 0 and "0 drawing errors" in out and vias.strip().endswith("0"), out[-300:] + err + vias + err2)
    d = tools(work, "late_viaoff", [("recipes.py", "(\"via\", f\"{u}.49\", P(49, 3.6))", "(\"via\", f\"{u}.49\", P(49, 3.5))")])
    rc, out, err = run([py, os.path.join(d, "route_recipes.py"), copy_board(pre, os.path.join(work, "late_viaoff.kicad_pcb")), "--late"])
    case("late pass: a copper_late_off via that is not on the board fails", rc == 1 and "FAIL mcu U18.49: copper_late_off via at" in out and "is not on the board" in out, out[-400:] + err)
    # run s10c: a part moved late is held to its own rule (tiles.LATE_RULE): R136 about 6 mm from Q41.4 passes, 5 mm fails
    rc, out, err = run([py, os.path.join(sound, "tile_rule_check.py"), os.path.join(work, "routed.kicad_pcb"), os.path.join(os.path.dirname(HERE), "tiles")])
    case("late rule: the routed board holds R136 within its 6 mm of Q41.4", rc == 0 and ", 0 failures" in out, out[-300:] + err)
    d = tools(work, "late_rule", [("tiles.py", '"R136": ("Q41.4", 6.0, ', '"R136": ("Q41.4", 5.0, ')])
    rc, out, err = run([py, os.path.join(d, "tile_rule_check.py"), os.path.join(work, "routed.kicad_pcb"), os.path.join(os.path.dirname(HERE), "tiles")])
    case("late rule: R136 over a 5 mm limit fails, by name", rc == 1 and "FAIL" in out and "late rule: R136 -> Q41.4" in out and "limit 5.0 mm" in out, out[-300:] + err)
    d = tools(work, "late_turn", [("tiles.py", '"R7": ("U36", (-3.205, -0.3), -90),', '"R7": ("U36", (-3.205, -0.3), 0),')])
    rc, out, err = run([py, os.path.join(d, lm), os.path.join(work, "routed.kicad_pcb")])
    case("late move: a part that is not turned as the table says fails", rc == 1 and "R7: turned" in out and "tiles.LATE_MOVE says (" not in out, out + err)

    # crystal keep-out, every net: the routed board passes with its waivers; a breach without a waiver fails, and so do a
    # second item under a waiver and a track no late recipe drew
    rc, out, err = run([py, os.path.join(sound, "crystal_keepout_check.py"), os.path.join(work, "routed.kicad_pcb")])
    case("crystal keep-out: the routed board passes", rc == 0 and ", 0 failures" in out, out + err)
    d = tools(work, "xtal", [("buses.py", '    ("SPI0_MOSI", "Y2", "via"): (0.24, _SPI0_XTAL + "; the via site (147.9, 163.35)"),\n', "")])
    rc, out, err = run([py, os.path.join(d, "crystal_keepout_check.py"), os.path.join(work, "routed.kicad_pcb")])
    case("crystal keep-out: a late via 0.25 mm from Y2 without a waiver fails", rc == 1 and "FAIL crystal keep-out SPI0_MOSI at Y2: via" in out, out + err)
    xt = crystal_copper(os.path.join(work, "routed.kicad_pcb"), os.path.join(work, "xtal_via.kicad_pcb"), "via")
    rc, out, err = run([py, os.path.join(sound, "crystal_keepout_check.py"), xt])
    case("crystal keep-out: a second via of a waived net, no nearer than the first, fails",
         rc == 1 and "FAIL crystal keep-out SPI0_MISO at Y2: 2 items (via) inside the keep-out, the waiver covers 1" in out and "worse than" not in out, out + err)
    xt = crystal_copper(os.path.join(work, "routed.kicad_pcb"), os.path.join(work, "xtal_l3.kicad_pcb"), "L3")
    rc, out, err = run([py, os.path.join(sound, "crystal_keepout_check.py"), xt])
    case("crystal keep-out: an L3 track of a net with no late copper under Y3 fails",
         rc == 1 and "FAIL crystal keep-out SPI0_SCK at Y3:" in out and "on L3 under its courtyard" in out, out + err)

    # hole gaps: every hole against every other, a slot as the line and width KiCad gives it; the bound is the project file's
    routed_b = os.path.join(work, "routed.kicad_pcb")
    gap_gate = os.path.join(sound, "hole_gap_check.py")
    rc, out, err = run([py, gap_gate, routed_b])
    case("hole gaps: the routed board passes", rc == 0 and "bound 0.250 mm from the project file, 0 pairs under it" in out and "FAIL" not in out, out + err)
    found = with_vias(routed_b, copy_board(routed_b, os.path.join(work, "holes_found.kicad_pcb")),
                      [("BM", 158.025, 111.925), ("GND", 173.150, 107.940), ("GND", 180.850, 108.240)])
    rc, out, err = run([py, gap_gate, found])
    case("hole gaps: the three vias found on 1a843a2, put back, fail by their measured gaps (a drill inside BT13.2's slot, two beside J12.S1's)",
         rc == 1 and on_one_line(out, "FAIL hole gap: via /Battery Pack and Inhibits/BM (158.025, 111.925)", "pad BT13.2", "slot 8.600 x 0.600: -0.025 mm, the drills overlap")
         and on_one_line(out, "FAIL hole gap: via GND (173.150, 107.940)", "pad J12.S1 GND (172.680, 107.325) slot 0.600 x 1.700: 0.024 mm, under the bound (min_hole_to_hole 0.250)")
         and on_one_line(out, "FAIL hole gap: via GND (180.850, 108.240)", "pad J12.S1 GND (181.320, 107.325) slot 0.600 x 1.700: 0.145 mm")
         and on_one_line(out, "FAIL hole gap: via GND (180.850, 108.", "via GND (180.850, 108.540) drill 0.300", "via GND (180.850, 108.240) drill 0.300", ": 0.000 mm, under the bound") and ", 4 pairs under it" in out, out + err)
    d = tools(work, "holes_round_only", [("hole_gap_check.py", "            if d.x <= 0 or d.y <= 0:\n", "            if d.x <= 0 or d.x != d.y:\n")])
    rc, out, err = run([py, os.path.join(d, "hole_gap_check.py"), found])
    case("hole gaps: with slots left out, as KiCad's own test reads the board, the same three vias pass (the one pair left is two round holes: the drop that moved, 0.3 mm from its old place)",
         rc == 1 and "(0 slots)" in out and ", 1 pairs under it" in out and not any("slot" in t for t in out.splitlines() if t.startswith("FAIL")), out + err)
    (slot, at_end), (via, at_east) = free_hole_spots(routed_b)
    near, far = (with_vias(routed_b, copy_board(routed_b, os.path.join(work, "holes_end_%s.kicad_pcb" % n)), [("GND",) + at_end(g)]) for n, g in (("024", 0.24), ("026", 0.26)))
    rc, out, err = run([py, gap_gate, near])
    case("hole gaps: a via 0.24 mm off a slot's round end, on the diagonal, fails against that slot alone",
         rc == 1 and on_one_line(out, "FAIL hole gap: via GND (%.3f, %.3f)" % at_end(0.24), slot, ": 0.240 mm, under the bound") and ", 1 pairs under it" in out, out + err)
    rc, out, err = run([py, gap_gate, far])
    case("hole gaps: the same via at 0.26 mm passes", rc == 0 and ", 0 pairs under it" in out, out + err)
    with open(far[:-len("kicad_pcb")] + "kicad_pro") as fh:
        pro = json.load(fh)
    pro["board"]["design_settings"]["rules"]["min_hole_to_hole"] = 0.3
    with open(far[:-len("kicad_pcb")] + "kicad_pro", "w") as fh:
        json.dump(pro, fh)
    rc, out, err = run([py, gap_gate, far])
    case("hole gaps: the 0.26 mm board fails once its project file says min_hole_to_hole 0.30",
         rc == 1 and on_one_line(out, "FAIL hole gap: via GND (%.3f, %.3f)" % at_end(0.26), slot, ": 0.260 mm, under the bound (min_hole_to_hole 0.300)"), out + err)
    os.remove(far[:-len("kicad_pcb")] + "kicad_pro")
    rc, out, err = run([py, gap_gate, far])
    case("hole gaps: a board with no project file beside it fails, the bound unread", rc == 1 and "FAIL hole gap: no project file" in out and "hole gap check:" not in out, out + err)
    two = with_vias(routed_b, copy_board(routed_b, os.path.join(work, "holes_round.kicad_pcb")), [("GND",) + at_east(0.2)])
    rc, out, err = run([py, gap_gate, two])
    case("hole gaps: two round holes 0.20 mm apart fail",
         rc == 1 and on_one_line(out, "FAIL hole gap: via ", via, "via GND (%.3f, %.3f) drill 0.300" % at_east(0.2), ": 0.200 mm, under the bound") and ", 1 pairs under it" in out, out + err)
    case("hole gaps: the test's two holes are chosen by net and place, the same ones with the board's holes read backwards and from a third of the way in (review AA, AA6)",
         all((s_, v_) == (slot, via) for (s_, _), (v_, _) in (free_hole_spots(routed_b, order) for order in (lambda h: h[::-1], lambda h: h[len(h) // 3:] + h[:len(h) // 3])))
         and via.startswith("via GND (") and " GND (" in slot, slot + "; " + via)

    # the router's rule for a via beside a slot (slot_rule.py; review AA, AA1 / AA2): held against the hole gate's own measure on
    # the routed board's slots, as they lie and turned; each clause of the rule taken out fails slot_rule_test.py
    rc, out, err = run([py, os.path.join(sound, "slot_rule_test.py"), routed_b])
    case("slot rule: the router's rule passes its cases on the routed board's slots (slot_rule_test.py)", rc == 0 and ", 0 failed" in out and "FAIL" not in out, out + err)
    for name, old, new, want in (
            ("a slot entered as its two ends only", "for k in range(n + 1)]", "for k in (0, n)]", "FAIL  any slot: another net's via is refused at every site"),
            ("the own-net exception on a pad that is not wide", "all(hc == c and wide for", "all(hc == c for", "FAIL  own net: stands on a wide pad"),
            ("the exception given to any net", "all(hc == c and wide for", "all(wide for", "FAIL  land: another net there is given nothing and refused"),
            ("wide without the plated clause", "pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and ", "", "FAIL  wide: the tab unplated"),
            ("wide without the every-copper-layer clause (AA1)", " and all(pad.FlashLayer(L) for L in layers)", "", "FAIL  wide: the tab on the outer copper layers only")):
        rc, out, err = run([py, os.path.join(tools(work, "slot_%d" % len(RESULTS), [("slot_rule.py", old, new)]), "slot_rule_test.py"), routed_b])
        case("slot rule: %s fails" % name, rc == 1 and want in out, out + err)
    # review AB, AB1: the router asks the rule. The feeds and drops stages laid from the pre-feeds board pass the hole gate; laid by a router whose
    # three askings (via_ok, add_via's land, the Rust search's walls) answer "allowed", the ground drops beside J12.S1's slots fail it
    asks = [("maze_route.py", "    return MILLED.via_ok(x, y, c)\n", "    return True\n"), ("maze_route.py", "    pad = MILLED.land(x, y, c)\n", "    pad = None\n"),
            ("maze_net.py", "for hx, hy, hr, gx, gy in MILLED.walls(c))), 7)", "for hx, hy, hr, gx, gy in ())), 7)")]
    for name, d, want in (("asked", sound, lambda rc, out: rc == 0 and ", 0 pairs under it" in out and "FAIL" not in out),
                          ("not asked", tools(work, "slot_unasked", asks), lambda rc, out: rc == 1 and sum("FAIL hole gap: via GND" in t and "pad J12.S1 GND" in t and " slot 0.600 x 1.700" in t for t in out.splitlines()) >= 2)):
        laid = copy_board(board, os.path.join(work, "slot_%s.kicad_pcb" % name.replace(" ", "_")))
        rcs = [run([py, os.path.join(d, "maze_route.py"), laid, stage])[0] for stage in ("feeds", "drops")]
        rc, out, err = run([py, gap_gate, laid])
        case("slot rule: feeds and drops laid with the rule %s by the router %s the hole gate" % (name, "pass" if d == sound else "fail (two ground drops under 0.25 mm from J12.S1's slots)"), rcs == [0, 0] and want(rc, out), "stage rc %s; " % rcs + out + err)

    # the pair gate (buses.PAIRS): the routed board passes with its named stub waiver; a stub on free copper fails, and so
    # do the J16 branch once its waiver is gone and a bound under the branch's length
    br, waiver = "bus_report.py", 'stubs={"J16 USB": dict(pads=("J16.4", "J16.3"), bound=25.5, match=1.0, why=_J16_USB)}'
    rc, out, err = run([py, os.path.join(sound, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
    case("pair: the routed board passes with the stub waiver J16 USB", rc == 0 and ", 0 failures" in out and "stub waiver J16 USB:" in out, out + err)
    st = pair_stub(os.path.join(work, "routed.kicad_pcb"), copy_board(routed, os.path.join(work, "pair_stub.kicad_pcb")))
    rc, out, err = run([py, os.path.join(sound, br), st, "--check"])
    case("pair: a 1.1 mm stub off a line of the pair fails", rc == 1 and "USB_D+ has a track end at" in out and "a stub" in out, out + err)
    # run s10b: the .kicad_dru's two rules of the 0.15 mm class name exactly buses.NARROW_NETS (Michael's ruling 12-10: the named open nets only)
    rc, out, err = run([py, os.path.join(sound, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
    case("narrow rule: the routed board's .kicad_dru names the nets of buses.NARROW_NETS in its two rules", rc == 0 and "narrow rule: 2 rules of the .kicad_dru name the " in out and "with differences" not in out, out[-300:] + err)
    import buses as _bz
    d = tools(work, "narrow_more", [("buses.py", "NARROW_NETS = (", 'NARROW_NETS = ("GND", ')])
    rc_, out_, err_ = run([py, os.path.join(d, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
    case("narrow rule: a net in buses.NARROW_NETS that the rules do not name fails on both rules (the class would reach copper the DRC holds at 0.2 mm)",
         rc_ == 1 and out_.count("lacks GND") == 2, out_[-400:] + err_)
    d = tools(work, "narrow_less", [("buses.py", 'NARROW_NETS = ("%s", ' % _bz.NARROW_NETS[0], "NARROW_NETS = (")])
    rc_, out_, err_ = run([py, os.path.join(d, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
    case("narrow rule: a net the rules name and buses.NARROW_NETS does not fails on both rules (the DRC would pass 0.15 mm for a net the planner holds at 0.2)",
         rc_ == 1 and out_.count("names %s beyond" % _bz.NARROW_NETS[0]) == 2, out_[-400:] + err_)
    # review W, W1: the clearance rule's zone clause holds every pour at its own clearance; without it the class reaches the fills
    nz = copy_board(os.path.join(work, "routed.kicad_pcb"), os.path.join(work, "narrow_nozone.kicad_pcb")); dz = nz[:-len("kicad_pcb")] + "kicad_dru"
    zt = open(dz).read(); open(dz, "w").write(zt.replace(_bz.NARROW_ZONE + " && (", "(", 1))
    rc_, out_, err_ = run([py, os.path.join(sound, br), nz, "--check"])
    case("narrow rule: the clearance rule without its zone clause fails, by the rule's name (review W, W1: a pour would lose its own clearance)",
         zt.count(_bz.NARROW_ZONE + " && (") == 1 and rc_ == 1 and "FAIL narrow rule '%s: clearance': its condition does not begin with" % _bz.NARROW_RULE in out_, out_[-400:] + err_)
    d = tools(work, "pair_nowaiver", [("buses.py", waiver, "stubs={}")])
    rc, out, err = run([py, os.path.join(d, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
    case("pair: the J16 branch without its waiver fails", rc == 1 and out.count("a branch that buses.PAIRS does not name") == 2, out + err)
    d = tools(work, "pair_bound", [("buses.py", waiver, waiver.replace("bound=25.5", "bound=25.0"))])
    rc, out, err = run([py, os.path.join(d, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
    case("pair: a branch longer than its waiver's bound fails", rc == 1 and out.count("over the bound 25.0 of its waiver") == 2, out + err)

    # the I2C gate (buses.I2C): a lower via limit, any via waiver, and a kept lane over laid I2C copper each fail
    gate = ["sh", os.path.join(HERE, "escape_gate.sh")]
    os.makedirs(os.path.join(work, "esc"), exist_ok=True)
    rc, out, err = run(gate + [os.path.join(work, "routed.kicad_pcb"), os.path.join(work, "esc")])
    case("escape: the routed board has no walled pad but the listed one: R177.1 with U41.2, no via spot clear of their own pads (since run s10c the pocket at Q41 is open: "
         "R136 moved, the gate tie Q3.4 to Q41.4 laid)",
         rc == 0 and " 0 walled in and not listed, 1 walled in by earlier copper and listed" in out and out.count("WALLED-EARLIER:") == 1
         and "WALLED-EARLIER: R177.1, U41.2 [FACE3_ENABLE]" in out and "Q41.4" not in out, out + err)
    # the pocket at Q41 as it stood before run s10c (r136_back: R136 where the tile placed it, the gate tie off, run s7u's stub drawn again): the gate
    # reads it as before, and its old entry passes it
    pocket = ['    "%s": ("INH_EN3", 0.004, "late", _Q41_POCKET + _Q41_BOUND),\n' % k for k in ("Q41.4", "R136.1")]
    back = r136_back(os.path.join(work, "routed.kicad_pcb"), os.path.join(work, "r136_back.kicad_pcb"))
    d = tools(work, "esc_pocket_listed", [("buses.py", "WALLED_EARLIER = {\n", "WALLED_EARLIER = {\n" + pocket[0])])
    rc, out, err = run(["sh", os.path.join(d, "escape_gate.sh"), back, os.path.join(work, "esc")])
    case("escape: with R136 put back the pocket at Q41 reads as before run s10c (0.0051 mm2, 5.62 mm2) and its old entry passes it",
         rc == 0 and " 0 walled in and not listed, 2 walled in by earlier copper and listed" in out
         and "WALLED-EARLIER: Q41.4, R136.1 [INH_EN3] largest via spot 0.0051 mm2, under 0.05 (bound 0.004)" in out
         and on_one_line(out, "WALLED-EARLIER: Q41.4, R136.1 [INH_EN3]", "5.62 mm2 since run s9a", "a sliver between U31's pad rows 4.3 mm north of Q41.4")      # review S, S2: the entry's text names where each figure stood
         and "0.0084 mm2 with the via's land" not in out, out + err)
    # run s9a: Q5.4 to U31.1 is laid, PROT_DOUT is whole and U31.1's WALLED_EARLIER entry is gone: put back, the gate names it not needed
    u31 = '    "U31.1": ("PROT_DOUT", 0.008, "i2c", "put back"),\n'
    d = tools(work, "esc_u31_back", [("buses.py", "WALLED_EARLIER = {\n", "WALLED_EARLIER = {\n" + u31)])
    rc, out, err = run(["sh", os.path.join(d, "escape_gate.sh"), os.path.join(work, "routed.kicad_pcb"), os.path.join(work, "esc")])
    case("escape: U31.1 listed again as walled by earlier copper fails on the routed board, PROT_DOUT is whole (run s9a)",
         rc == 1 and "the WALLED_EARLIER entry U31.1 is not needed" in out and "FAIL escape: U31.1" not in out and ", 1 failures" in out, out + err)
    # ruling 04:27Z: a via spot counts only with the via's land clear of the net's surface-mount pads. U31.1's cases are read on the board with
    # PROT_DOUT's lines and vias taken off again (the pad as it stood before run s9a, beside the new PROT_COUT and PROT_VM copper)
    nodout = without_tracks(os.path.join(work, "routed.kicad_pcb"), os.path.join(work, "prot_dout_off.kicad_pcb"), "PROT_DOUT", vias=True)
    d = tools(work, "esc_ownpad", [("buses.py", '    "R177.1": ("FACE3_ENABLE", 0.0, "i2c", ', '    "R177.0": ("FACE3_ENABLE", 0.0, "?", ')])
    rc, out, err = run(["sh", os.path.join(d, "escape_gate.sh"), nodout, os.path.join(work, "esc")])
    case("escape: a pad whose only via spot stands on a pad of its net fails without its entry",
         rc == 1 and on_one_line(out, "FAIL escape: R177.1, U41.2 [FACE3_ENABLE]", "is walled in: no via spot in reach")
         and on_one_line(out, "FAIL escape: U31.1 [PROT_DOUT]", "largest via spot 0.0141 mm2") and " 2 walled in and not listed" in out, out + err)
    # review S, S1: until run s9c this case tested U31.1's name and its figure as two substrings, and on 342d1d2 two different lines met them (U31.1's own
    # line read 0.0168, the 0.0084 was the pocket's). The two lines as that board printed them: the old test passes on them, the one-line test must not
    two = ("    WALLED-EARLIER: Q41.4, R136.1 [INH_EN3] largest via spot 0.0084 mm2, under 0.05 (bound 0.008): text\n"
           "FAIL escape: U31.1 [PROT_DOUT] at (145.92, 168.72) is walled in: largest via spot 0.0168 mm2 (under 0.05), no way to another island of the net\n")
    case("escape: a pad's name and a figure count only on one line of the gate's output (342d1d2's two lines: U31.1 with 0.0168, the pocket with 0.0084)",
         "FAIL escape: U31.1 [PROT_DOUT]" in two and "largest via spot 0.0084 mm2" in two and not on_one_line(two, "FAIL escape: U31.1 [PROT_DOUT]", "largest via spot 0.0084 mm2")
         and on_one_line(two, "FAIL escape: U31.1 [PROT_DOUT]", "largest via spot 0.0168 mm2"), two)
    d = tools(work, "esc_viainpad", [("escape_check.py", "                if smd:      # no via in a pad", "                if False:      # no via in a pad"),
                                     ("buses.py", "WALLED_EARLIER = {\n", "WALLED_EARLIER = {\n" + u31)])
    rc, out, err = run(["sh", os.path.join(d, "escape_gate.sh"), nodout, os.path.join(work, "esc"), "power mcu radio sensors pack outputs feeds late drops mcubus i2c sketch sw"])
    case("escape: with via-in-pad spots counted again U31.1 passes and its entry fails as not needed; R177.1 with U41.2 stays walled and listed (run s7q)",
         rc == 1 and "the WALLED_EARLIER entry U31.1 is not needed" in out and "the WALLED_EARLIER entry R177.1 is not needed" not in out
         and " 0 walled in and not listed, 1 walled in by earlier copper and listed" in out and ", 1 failures" in out, out + err)      # 1 since run s10c (the pocket at Q41 is open)
    # review C2-2: Q41.4 and R136.1 reach only each other in a closed pocket with a 0.027 mm2 via spot (0.0084 clear of their pads); each passed as the other's way out.
    # [review S, S2: that 0.0084 was a sliver between U31's pad rows, not the band at Q41, which held 0.0051 then as now: buses._Q41_POCKET]
    # Run s7u laid the link between them (one cluster, one entry), so the two-pad case is read on the board with that 1.2 mm line taken off.
    # Since run s10c both read the board with R136 put back (r136_back), and the tools as they stand hold no entry for the pocket
    rc, out, err = run(gate + [back, os.path.join(work, "esc")])
    case("escape: the pocket's two joined pads fail as one cluster without their entry",
         rc == 1 and "FAIL escape: Q41.4, R136.1 [INH_EN3]" in out and " 1 walled in and not listed" in out, out + err)
    apart = r136_back(os.path.join(work, "routed.kicad_pcb"), os.path.join(work, "inh3_apart.kicad_pcb"), stub=False)
    rc, out, err = run(gate + [apart, os.path.join(work, "esc")])
    case("escape: two pads that reach only each other in a closed pocket with no via spot fail without their entries",
         rc == 1 and "FAIL escape: Q41.4 [INH_EN3]" in out and "it reaches only R136.1, walled in with it" in out and "FAIL escape: R136.1 [INH_EN3]" in out
         and "it reaches only Q41.4, walled in with it" in out and " 2 walled in and not listed" in out, out + err)
    # run s9a: the bound is 0.004 by the owner's decision (2026-12-08); at the 0.008 it held before, the pocket's 0.0051 mm2 fails
    d = tools(work, "esc_pocket_bound", [("buses.py", "WALLED_EARLIER = {\n", "WALLED_EARLIER = {\n" + pocket[0].replace("0.004", "0.008"))])
    rc, out, err = run(["sh", os.path.join(d, "escape_gate.sh"), back, os.path.join(work, "esc")])
    case("escape: a pad of the pocket fails once its via spot is under its entry's bound (0.0051 mm2 under the 0.008 of before run s9a)",
         rc == 1 and "FAIL escape: Q41.4, R136.1 [INH_EN3]" in out and "largest via spot 0.0051 mm2" in out and "worse than the bound 0.008 of its entry" in out, out + err)
    # review I, F1: pads of different nets that share a pocket are tested together. Item B laid again (INH_EN3 through the door at D20.3) leaves
    # D20's three pads 0.09 / 0.09 / 0.12 mm2 of via spot each, so each passes alone, in one 0.25 mm2 site that holds one via
    # Run s7x laid BIAS_SOL (D20.2 to R161.1) and RBF_IN (J30.1 to D20.3): those two pads need no via spot any more, so the case is read on the
    # board with the copper of the two nets taken off, tracks and vias (RBF_IN's own via stands in the pocket)
    d20 = without_tracks(os.path.join(work, "routed.kicad_pcb"), os.path.join(work, "d20_a.kicad_pcb"), "BIAS_SOL", vias=True)
    # Run s11b laid BIAS_BAT (R133.2 to D20.1, F.Cu, no via) and ~{EFUSE_FLT} past D20 (0.15 mm, from the chain's end at (146.95, 185.95) under BIAS_BAT on L3
    # between its vias (148.45, 184.20) and (152.65, 183.35), the second in D20's pocket, to the via at (158.30, 188.10)): the case is read with BIAS_BAT's
    # copper and those pieces and two vias of the fault line taken off as well (the pocket as item B met it)
    d20 = without_tracks(d20, os.path.join(work, "d20_b.kicad_pcb"), "RBF_IN", vias=True)
    d20 = without_tracks(d20, os.path.join(work, "d20_c.kicad_pcb"), "BIAS_BAT", vias=True)
    d20 = without_tracks(d20, os.path.join(work, "d20_d.kicad_pcb"), "~{EFUSE_FLT}", box=(146.9, 180.0, 158.4, 188.2), width=0.15)
    d20 = without_via_at(d20, os.path.join(work, "d20_e.kicad_pcb"), "~{EFUSE_FLT}", (148.45, 184.20))
    d20 = without_via_at(d20, os.path.join(work, "d20_open.kicad_pcb"), "~{EFUSE_FLT}", (152.65, 183.35))
    ib = with_item_b(d20, os.path.join(work, "item_b.kicad_pcb"))
    rc, out, err = run(gate + [ib, os.path.join(work, "esc")])
    case("escape: item B laid again fails for the pocket it leaves D20's three nets (one via site between them), though each pad passes alone",
         rc == 1 and "FAIL escape: shared pocket: D20.1 [BIAS_BAT]; D20.2 [BIAS_SOL]; D20.3 [RBF_IN]" in out and "is found for 1 of them" in out
         and " 0 walled in and not listed" in out and out.count("FAIL escape") == 1, out + err)
    d = tools(work, "esc_site_gap", [("escape_check.py", "SITE_GAP = (0.8, 0.65)", "SITE_GAP = (0.05, 0.05)")])
    rc, out, err = run(["sh", os.path.join(d, "escape_gate.sh"), ib, os.path.join(work, "esc")])
    case("escape: the same board passes when two vias may stand 0.05 mm apart (the failure is the room between the sites and nothing else)",
         rc == 0 and "shared pocket" not in out, out + err)
    wp = walled_pad(os.path.join(work, "routed.kicad_pcb"), os.path.join(work, "walled.kicad_pcb"))
    rc, out, err = run(gate + [wp, os.path.join(work, "esc")])
    case("escape: a line that walls FACE2_ENABLE in fails", rc == 1 and "FAIL escape: R176.1, U40.2 [FACE2_ENABLE]" in out, out + err)
    rc, out, err = run(gate + [os.path.join(work, "routed.kicad_pcb"), os.path.join(work, "esc")], HUBCORE_SHAPELY_PY=os.path.join(work, "no_python"))
    case("escape: no python with shapely fails the gate", rc == 1 and "the gate did not run" in out, out + err)
    # stage 6 review B: the stricter escape flood (F5), the named entries, the via keep-clear rules (F7, F8)
    rb = os.path.join(work, "routed.kicad_pcb")
    j426 = '    "J42.6": ("F2_SDA", 0.036, '
    d = tools(work, "esc_unnamed", [("buses.py", j426, '    "J42.0": ("F2_SDA", 0.036, ')])
    rc, out, err = run(["sh", os.path.join(d, "escape_gate.sh"), rb, os.path.join(work, "esc")])
    case("escape: a pad whose largest via spot is under 0.05 mm2 fails without its named entry, and the entry that names no walled pad fails",
         rc == 1 and "FAIL escape: J42.6 [F2_SDA]" in out and "largest via spot 0.036" in out and "the ESCAPE_NAMED entry J42.0 is not needed" in out, out + err)
    d = tools(work, "esc_bound", [("buses.py", j426, '    "J42.6": ("F2_SDA", 0.037, ')])
    rc, out, err = run(["sh", os.path.join(d, "escape_gate.sh"), rb, os.path.join(work, "esc")])
    case("escape: a listed pad fails once its via spot is under the entry's bound",
         rc == 1 and "FAIL escape: J42.6 [F2_SDA]" in out and "worse than the bound 0.037 of its entry" in out, out + err)
    d = tools(work, "esc_q11", [("buses.py", "WALLED_EARLIER = {\n", 'WALLED_EARLIER = {\n    "Q11.1": ("INH_EN3", 0.047, "late", "put back"),\n')])
    rc, out, err = run(["sh", os.path.join(d, "escape_gate.sh"), rb, os.path.join(work, "esc"), "power mcu radio sensors pack outputs feeds late drops mcubus i2c sketch sw"])
    case("escape: Q11.1 listed again as walled by earlier copper fails, the pad has its via spot",
         rc == 1 and "the WALLED_EARLIER entry Q11.1 is not needed" in out and "FAIL escape: Q11.1" not in out, out + err)
    # review C2-1: the named via spot of Q11.1 (maze_route.N_SPOT) counts only where the via's land is clear of the pad, round the named centre.
    # The PACK- tap back on its old diagonal leaves a 0.064 mm2 sliver on the gate pad, which passed as a spot. C2-6: N_PAD_KEEP is measured
    n1 = with_track(rb, os.path.join(work, "q11_diag.kicad_pcb"), "PACK-", (170.1, 129.8625), (171.7, 128.2625), 0.25)
    rc, out, err = run(gate + [n1, os.path.join(work, "esc")])
    case("escape: the PACK- tap through Q11.1's named via spot fails", rc == 1 and "FAIL escape: Q11.1 [INH_EN3]" in out and "the named via spot (maze_route.N_SPOT) is not free" in out, out + err)
    n3 = with_track(rb, os.path.join(work, "q11_stub.kicad_pcb"), "PACK-", (170.6241, 130.6866), (173.1491, 130.6866), 0.25)
    rc, out, err = run(gate + [n3, os.path.join(work, "esc")])
    case("escape: a PACK- stub 0.237 mm from Q11.1 fails", rc == 1 and "FAIL escape: Q11.1 keeps 0.3 mm from other nets' copper" in out and "is 0.237 mm from it" in out, out + err)
    # B2-6: an entry is expected only on a board that holds its stage; a board whose stages are not known is held to every entry
    pb = os.path.join(work, "pre.kicad_pcb")
    rc, out, err = run(gate + [pb, os.path.join(work, "esc"), "power mcu radio sensors pack outputs"])
    case("escape: a board without the stages of the named entries passes with none of them needed", rc == 0 and "not needed" not in out and out.count(", 0 failures") == 3, out + err)
    rc, out, err = run(gate + [pb, os.path.join(work, "esc"), "power mcu radio sensors pack outputs feeds late drops mcubus i2c"])
    case("escape: the same board said to hold every stage fails for each entry that is not needed",
         rc == 1 and all("entry %s is not needed" % k in out for k in ("J42.5", "J42.6", "('finger', 'GND', 102.3, 146.3)")), out + err)
    rc, out, err = run(gate + [pb, os.path.join(work, "esc"), "?"])
    # 8 since run s7r (12 before): the three FIRE_KEEP_NAMED entries of FIRE_DEPLOY1_A and ILM_ARM's are gone with their runs; 9 with the
    # entry of FIRE_DEPLOY1_A's run in L4's keep zone (review F, F1)
    # 13 since run s7q3: the four FIRE_KEEP_NAMED entries of the fault line at L5 (stage sw) are not needed on this board either
    # 12 since run s7u: R136.1's WALLED_EARLIER entry is gone with the link Q41.4 to R136.1 laid
    # 11 since run s9a: U31.1's is gone with the link Q5.4 to U31.1 laid
    # 10 since run s10c: Q41.4's entry is gone with R136 moved and the gate tie Q3.4 to Q41.4 laid
    case("escape: and so does a board whose stages are not known", rc == 1 and out.count("is not needed") == 10, out + err)
    spy = os.environ.get("HUBCORE_SHAPELY_PY", os.path.expanduser("~/hub-core-evidence/routing/stage5/review2/venv/bin/python3"))
    dump = os.path.join(work, "routed_dump.json")
    run([py, os.path.join(sound, "escape_dump.py"), rb, dump])
    rc, out, err = run([spy, os.path.join(sound, "via_keepout_check.py"), dump])
    case("via keep-clear: the routed board passes with its one named earlier via", rc == 0 and "1 named earlier vias, 0 failures" in out, out + err)
    for name, net, x, y, want in (("between the pads of a two-pad part (TH1)", "F4_SDA", 114.4, 158.0, "FAIL via keep-clear (two-pad): F4_SDA via at (114.400, 158.000) stands between the pads of TH1"),
                                  ("0.23 mm from a pad of the radio module", "SCL1", 120.3, 155.55, "FAIL via keep-clear (body): SCL1 via at (120.300, 155.550) stands 0.230 mm from pad U13.13"),
                                  ("under the radio module's body", "SCL1", 120.3, 150.0, "FAIL via keep-clear (body): SCL1 via at (120.300, 150.000) stands under the body of U13"),
                                  ("0.2 mm from a card-edge finger of another net", "F3_SCL", 146.7, 188.7, "FAIL via keep-clear (finger): F3_SCL via at (146.700, 188.700) stands 0.200 mm from finger J43.3 [GND]")):
        fb = dump_with_via(dump, os.path.join(work, "viafault.json"), net, x, y)
        rc, out, err = run([spy, os.path.join(sound, "via_keepout_check.py"), fb])
        case("via keep-clear: a via %s fails" % name, rc == 1 and want in out and ", 1 failures" in out, out + err)
    # the FIRE lines' keep-out (review C2-3): the routed board passes with the one named run past L4; another FIRE track in an inductor's courtyard fails
    fk = "fire_keepout_check.py"
    rc, out, err = run([spy, os.path.join(sound, fk), dump])
    # run s7r: ILM_ARM no longer goes to the MCU and FIRE_DEPLOY1_A was planned again out of L4's courtyard: FIRE_DEPLOY1_B's B.Cu run is named, and
    # so is FIRE_DEPLOY1_A's, 5 um outside the courtyard line in the keep zone (review F, F1). The voids are measured 1.25 mm round the courtyard
    # (review E, E1): the third +3V3 antipad north of the line is part of the measure
    case("FIRE keep-out: the routed board passes with its two named runs at L4 (FIRE_DEPLOY1_A's 5 um outside the courtyard line); FIRE_DEPLOY2_B's B.Cu run passes beyond planes solid near it",
         rc == 0 and "7 named runs, 0 failures" in out and out.count("NOT SOLID, 3 voids, 3.3538 mm2 open") == 2
         and "named: FIRE_DEPLOY1_A: 8.18 mm of track and 0 vias inside the courtyard of inductor L4 on B.Cu or within 0.25 mm of it, 0.005 mm outside the courtyard line at the least "
             "(bounds 8.19 mm, 0 vias, 0.005 mm outside the courtyard line)" in out
         and "FIRE_DEPLOY2_B 3.70 mm on B.Cu, reaching inside it: passes, beyond L2_GND and L4_GND, solid within 1 mm of the run" in out, out + err)
    # review I, F2 / F3: INH_EN3, ~{CHG_INT} and ~{EFUSE_FLT} are under the inductor rule. The fault line's link of run s7q breaks it four times at
    # L5 and is named and bounded (pending the owner's yes); the charger's interrupt line beside SW2 is the one other run the wider rule counts
    flt = [k for k in out.splitlines() if k.startswith("    named: ~{EFUSE_FLT}:")]
    case("FIRE keep-out: the fault line's four runs at L5 and ~{CHG_INT} beside SW2 pass by named, bounded entries; its B.Cu run under L4 passes beyond solid planes",
         rc == 0 and len(flt) == 4 and all("pending the owner's yes (review I F2): coupled noise under 10 mV against 2.3 V margin, estimate" in k for k in flt)
         and "named: ~{CHG_INT}: 5.50 mm of track and 1 vias within 1 mm of SW2 copper, 0.243 mm from it at the least" in out
         and "under L4, ~{EFUSE_FLT} 8.23 mm on B.Cu, reaching inside it: passes, beyond L2_GND and L4_GND" in out, out + err)
    d = tools(work, "fire_flt", [("buses.py", '    ("~{EFUSE_FLT}", %s): dict(' % k, '    ("~{EFUSE_FLT}", %s, "x"): dict(' % k)
                                 for k in ('"courtyard", "L5", "B.Cu"', '"courtyard", "L5", "L3_SIG"', '"courtyard", "L5", "F.Cu"', '"switch node", "5vSW"')]
              + [("buses.py", '    ("~{CHG_INT}", "switch node", "SW2"): dict(', '    ("~{CHG_INT}", "switch node", "SW2", "x"): dict(')])
    rc, out, err = run([spy, os.path.join(d, fk), dump])
    case("FIRE keep-out: without their entries the fault line fails four times at L5 (track on B.Cu and L3, the via's land on F.Cu, the via 0.55 mm from 5vSW) and ~{CHG_INT} once",
         rc == 1 and all(("FAIL FIRE keep-out ~{EFUSE_FLT}: " + k) in out for k in ("1.64 mm of track and 0 vias inside the courtyard of inductor L5 on B.Cu", "9.38 mm of track and 0 vias inside the courtyard of inductor L5 on L3_SIG",
                                                                                     "0.00 mm of track and 1 vias inside the courtyard of inductor L5 on F.Cu", "0.00 mm of track and 1 vias within 1 mm of 5vSW copper, 0.550 mm from it"))
         and "FAIL FIRE keep-out ~{CHG_INT}: 5.50 mm of track and 1 vias within 1 mm of SW2 copper" in out and out.count("(no entry of buses.FIRE_KEEP_NAMED names it)") == 5, out + err)
    rc, out, err = run([spy, os.path.join(sound, fk), dump_with_fire_track(dump, os.path.join(work, "firefault.json"), "~{EFUSE_FLT}", "L5", layer="L3_SIG")])
    case("FIRE keep-out: 1 mm more of the fault line on L3 under L5 fails its entry's bound (worse than what is named)",
         rc == 1 and "FAIL FIRE keep-out ~{EFUSE_FLT}: 10.38 mm of track" in out and "worse than its entry's bound (length over 9.39 mm)" in out and ", 1 failures" in out, out + err)
    rc, out, err = run([spy, os.path.join(sound, fk), dump_with_via(dump, os.path.join(work, "firefault.json"), "~{EFUSE_FLT}", 141.5, 119.0)])
    case("FIRE keep-out: a second via of the fault line in L5's courtyard fails (new, over the one via named)",
         rc == 1 and "FAIL FIRE keep-out ~{EFUSE_FLT}:" in out and "worse than its entry's bound" in out and "more than 1 vias" in out, out + err)
    for net, ref in (("INH_EN3", "L4"), ("~{CHG_INT}", "L1")):
        rc, out, err = run([spy, os.path.join(sound, fk), dump_with_fire_track(dump, os.path.join(work, "firefault.json"), net, ref)])
        case("FIRE keep-out: a track of %s inside %s's courtyard fails (the net is under the rule and no entry names the run)" % (net, ref),
             rc == 1 and "FAIL FIRE keep-out %s: 1.00 mm of track and 0 vias inside the courtyard of inductor %s on F.Cu" % (net, ref) in out and "(no entry of buses.FIRE_KEEP_NAMED names it)" in out, out + err)
    moved = os.path.join(work, "firemoved.json")
    rc, out, err = run([spy, os.path.join(sound, fk), dump_with_run_moved(dump, moved, "FIRE_DEPLOY1_A", "B.Cu", 132.0, -0.1)])
    case("FIRE keep-out: FIRE_DEPLOY1_A's run beside L4 moved 0.1 mm closer (0.095 mm inside the courtyard line) fails its entry's bound",
         rc == 1 and "FAIL FIRE keep-out FIRE_DEPLOY1_A:" in out and "reaching inside it: worse than its entry's bound (length over 8.19 mm, closer to the courtyard line than 0.005 mm)" in out and ", 1 failures" in out, out + err)
    rc, out, err = run([spy, os.path.join(sound, fk), dump_with_run_moved(dump, moved, "FIRE_DEPLOY1_A", "B.Cu", 132.0, -0.002)])
    case("FIRE keep-out: the same run 2 um closer fails too (3 um outside the line, bound 5 um)",
         rc == 1 and "0.003 mm outside the courtyard line at the least: worse than its entry's bound (closer to the courtyard line than 0.005 mm)" in out, out + err)
    rc, out, err = run([spy, os.path.join(sound, fk), dump_with_run_moved(dump, moved, "FIRE_DEPLOY1_A", "B.Cu", 132.0, 0.3)])
    case("FIRE keep-out: the same run 0.3 mm further off (0.305 mm outside the line, out of the keep zone) is no run: its entry fails as not needed",
         rc == 1 and "the buses.FIRE_KEEP_NAMED entry ('FIRE_DEPLOY1_A', 'courtyard', 'L4', 'B.Cu') is not needed" in out and ", 1 failures" in out, out + err)
    rc, out, err = run([spy, os.path.join(sound, fk), dump_with_fire_track(dump, os.path.join(work, "firefault.json"), "FIRE_DEPLOY1_B", "L1")])
    case("FIRE keep-out: a FIRE track inside the courtyard of another inductor fails",
         rc == 1 and "FAIL FIRE keep-out FIRE_DEPLOY1_B: 1.00 mm of track and 0 vias inside the courtyard of inductor L1 on F.Cu" in out, out + err)
    rc, out, err = run([spy, os.path.join(sound, fk), dump_with_fire_track(dump, os.path.join(work, "firefault.json"), "FIRE_DEPLOY1_A", "L4")])
    case("FIRE keep-out: FIRE_DEPLOY1_A back on F.Cu inside L4's courtyard fails (it has no entry on that layer)",
         rc == 1 and "FAIL FIRE keep-out FIRE_DEPLOY1_A: 1.00 mm of track and 0 vias inside the courtyard of inductor L4 on F.Cu" in out, out + err)
    d = tools(work, "fire_bound", [("buses.py", '("FIRE_DEPLOY1_B", "courtyard", "L4", "B.Cu"): dict(length=8.24,', '("FIRE_DEPLOY1_B", "courtyard", "L4", "B.Cu"): dict(length=7.24,')])
    rc, out, err = run([spy, os.path.join(d, fk), dump])
    case("FIRE keep-out: the named run under L4 1 mm longer than its entry's bound fails", rc == 1 and "inside the courtyard of inductor L4 on B.Cu" in out and "worse than its entry's bound (length over 7.24 mm)" in out, out + err)
    # the plane check (coordinator rulings 2026-11-29 01:17Z, 02:33Z): a run on L3 / B.Cu under an inductor passes only beyond one ground plane the gate has measured as solid near the run
    # Since run s7q the fault line's link U42.6 to U39.6 is a fourth run under L4 (8.23 mm on B.Cu, beside FIRE_DEPLOY1_B's): it passes beyond planes solid near
    # it and is counted in the passes below; its runs at L5 keep their entries in these cases (only the entries at L4 are taken away)
    under = ("FIRE_DEPLOY1_B", "B.Cu"), ("FIRE_DEPLOY2_B", "B.Cu"), ("FIRE_DEPLOY1_A", "B.Cu")
    fails = lambda out, ks: all(any(x.startswith("FAIL FIRE keep-out %s:" % n) and "inductor L4 on %s " % l in x and "no entry" in x for x in out.splitlines()) == ((n, l) in ks) for n, l in under)
    d = tools(work, "fire_bare", [("buses.py", 'SW = {\n    "FIRE"', 'for _k in [k for k in FIRE_KEEP_NAMED if len(k) == 4 and k[2] == "L4"]:\n    del FIRE_KEEP_NAMED[_k]\nSW = {\n    "FIRE"')])
    rc, out, err = run([spy, os.path.join(d, fk), dump])
    case("FIRE keep-out: without their entries FIRE_DEPLOY1_B's run under L4 and FIRE_DEPLOY1_A's beside it fail (no plane solid near them), FIRE_DEPLOY2_B's does not",
         rc == 1 and fails(out, (under[0], under[2])) and ", 2 failures" in out, out + err)
    solid = dump_with_plane(dump, os.path.join(work, "firesolid.json"), "L4")
    rc, out, err = run([spy, os.path.join(d, fk), solid])
    case("FIRE keep-out: with L2 and L4 ground solid under L4 the same three runs pass with no entry (and the fault line's, as before)",
         rc == 0 and out.count("SOLID, 0 voids") == 2 and out.count(": passes, beyond ") == 4 and "5 named runs, 0 failures" in out, out + err)
    rc, out, err = run([spy, os.path.join(sound, fk), solid])
    case("FIRE keep-out: an entry for a run that a solid plane now covers fails as not needed (both)", rc == 1 and out.count("is not needed (the run is gone, or beyond a solid plane)") == 2, out + err)
    # one solid plane between is enough (ruling 02:33Z), and it is the plane near the run that counts
    cut = os.path.join(work, "firecut.json")
    bx, by = run_middle(dump, "FIRE_DEPLOY2_B", "B.Cu", "L4")
    for layers, want in ((("L2_GND",), "beyond L4_GND, solid"), (("L4_GND",), "beyond L2_GND, solid")):
        rc, out, err = run([spy, os.path.join(sound, fk), dump_with_antipad(dump, cut, layers, bx, by)])
        case("FIRE keep-out: an antipad cut into %s alone under FIRE_DEPLOY2_B's B.Cu run passes (the other plane is solid there)" % layers[0],
             rc == 0 and "FIRE_DEPLOY2_B 3.70 mm on B.Cu, reaching inside it: passes, " + want in out and "4 voids" in out and "7 named runs, 0 failures" in out, out + err)
    rc, out, err = run([spy, os.path.join(sound, fk), dump_with_antipad(dump, cut, ("L2_GND", "L4_GND"), bx, by)])
    case("FIRE keep-out: the antipad cut into L2 and L4 under the passing run fails it, and the fault line's B.Cu run within 1 mm of the same antipad",
         rc == 1 and fails(out, under[1:2]) and "no solid plane between it and F.Cu: L2_GND open by" in out
         and any(x.startswith("FAIL FIRE keep-out ~{EFUSE_FLT}: 8.23 mm of track") and "inductor L4 on B.Cu " in x and "no entry" in x for x in out.splitlines()) and ", 2 failures" in out, out + err)
    # review E, E1: the voids are not cut off at the courtyard line. A 1.0 mm antipad wholly outside L4's courtyard (its edge 0.235 mm north
    # of the line) and within 1 mm of FIRE_DEPLOY2_B's run was no void to the gate
    rc, out, err = run([spy, os.path.join(sound, fk), dump_with_antipad(dump, cut, ("L2_GND", "L4_GND"), 120.5, 124.0)])
    case("FIRE keep-out: an antipad in L2 and L4 outside the courtyard line, beside the passing run, fails the run",
         rc == 1 and fails(out, under[1:2]) and "no solid plane between it and F.Cu: L2_GND open by" in out and ", 1 failures" in out, out + err)
    # the courtyard's middle: 1.9 mm from FIRE_DEPLOY1_B's run north of it, 3.1 mm from FIRE_DEPLOY1_A's south of it (its far corners are near that run)
    rc, out, err = run([spy, os.path.join(d, fk), dump_with_plane(dump, cut, "L4", cut=("L2_GND", "L4_GND"))])
    case("FIRE keep-out: planes solid but for an antipad in L2 and L4 in the courtyard's middle: no run near it fails",
         rc == 0 and out.count("NOT SOLID, 1 voids, 0.78") == 2 and out.count(": passes, beyond ") == 4, out + err)
    # no FIRE line runs on L3 under L4 any more: the L3 cases are tested on a 1 mm L3 run of FIRE_DEPLOY1_A put through the middle of L4's courtyard
    l3 = dump_with_fire_track(dump, os.path.join(work, "firel3.json"), "FIRE_DEPLOY1_A", "L4", layer="L3_SIG")
    rc, out, err = run([spy, os.path.join(d, fk), dump_with_plane(l3, cut, "L4", cut=("L2_GND",))])
    case("FIRE keep-out: L2 is the one plane between an L3 run and the inductor: an antipad cut into it under the run fails the run",
         rc == 1 and any(x.startswith("FAIL FIRE keep-out FIRE_DEPLOY1_A:") and "inductor L4 on L3_SIG " in x for x in out.splitlines()), out + err)
    rc, out, err = run([spy, os.path.join(d, fk), dump_with_plane(l3, cut, "L4", cut=("L4_GND",))])
    case("FIRE keep-out: the same antipad cut into L4 alone passes the L3 run (L4 is not between) and the B.Cu runs (L2 is solid)",
         rc == 0 and out.count(": passes, beyond ") == 5, out + err)
    d = tools(work, "via_earlier", [("buses.py", '    ("finger", "GND", 102.3, 146.3): (0.21, ', '    ("finger", "GND", 102.3, 146.3): (0.22, ')])
    rc, out, err = run(["sh", os.path.join(d, "escape_gate.sh"), rb, os.path.join(work, "esc")])
    case("via keep-clear: an earlier via closer than its entry's bound fails", rc == 1 and "closer than its entry's bound 0.22" in out, out + err)
    # F4: the kept lanes are tested on the copper. The inhibit box drawn 0.05 mm wider: the land of F3_SCL's via at (141.9, 184.2) then
    # reaches 0.05 mm into it while its centre stays 0.25 mm outside (the centre-line test passed three such vias on dd505ac)
    d = tools(work, "i2c_land", [("buses.py", '("L3", (112.0, 184.5, 188.0, 185.5)', '("L3", (112.0, 184.45, 188.0, 185.5)')])
    rc, out, err = run([py, os.path.join(d, br), rb, "--check"])
    case("i2c: a via land 0.05 mm inside the inhibit lane, centre outside its box, fails",
         rc == 1 and "F3_SCL has 4 items whose copper reaches into a lane kept for later nets (INH_EN1 / INH_EN2" in out and "via 0.050 mm in" in out, out + err)
    # F6: a second break of a net that I2C_OPEN lists (the reviewer's fault board O1)
    fb = without_longest(rb, copy_board(routed, os.path.join(work, "openfault.kicad_pcb")), "F2_SCL", "B.Cu")
    rc, out, err = run([py, os.path.join(sound, br), fb, "--check"])
    case("i2c: a second break of F2_SCL fails though the net is listed open", rc == 1 and "F2_SCL is open at other pads than I2C_OPEN names" in out, out + err)
    # F11: USB counts as a fast line (seen with the gap opened to 1.5 mm, where F5_SDA runs beside USB_DP)
    d = tools(work, "i2c_fast", [("buses.py", "I2C_FAST_GAP = 0.31", "I2C_FAST_GAP = 1.5")])
    rc, out, err = run([py, os.path.join(d, br), rb, "--check"])
    case("i2c: an I2C net beside USB_DP fails once the gap reaches it", rc == 1 and "runs beside the fast line USB_DP" in out, out + err)
    d = tools(work, "i2c_vias", [("buses.py", "I2C_VIAS = 6", "I2C_VIAS = 1")])
    rc, out, err = run([py, os.path.join(d, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
    case("i2c: a net over the via limit between two parts fails", rc == 1 and "vias between two parts" in out and "over the 1 it may" in out, out + err)
    # the one named via waiver (SDA0, 7 vias between R25.1 and U3.23; stage 6 step 5a) is gated by its bound and its pad pair
    wv = '"SDA0": (7, ("R25.1", "U3.23"), _SDA0_7)'
    for name, new, want in (
            ("without its waiver SDA0 fails", "", "SDA0 holds 7 vias between two parts (R25.1 to U3.23), over the 6 it may"),
            ("a waiver bound under the board fails", '"SDA0": (6, ("R25.1", "U3.23"), _SDA0_7)', "over the 6 its waiver allows"),
            ("a waiver that names another pad pair fails", '"SDA0": (7, ("R25.1", "U16.6"), _SDA0_7)', "its waiver names R25.1 to U16.6"),
            ("a waiver for a net within the limit fails", wv + ', "SCL0": (7, ("R6.1", "U3.22"), "test")', "its I2C_VIA_WAIVER entry is not needed"),
            ("a waiver for a net that is no I2C net fails", wv + ', "RF_CE": (7, ("U13.1", "U18.1"), "test")', "I2C_VIA_WAIVER names RF_CE: no I2C net")):
        d = tools(work, "i2c_waiver_%d" % len(RESULTS), [("buses.py", "I2C_VIA_WAIVER = {" + wv + "}", "I2C_VIA_WAIVER = {" + new + "}")])
        rc, out, err = run([py, os.path.join(d, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
        case("i2c: " + name, rc == 1 and want in out, out + err)
    # review I, F5: the double escapes (buses.DOUBLE_ESCAPE). Run s7q's first board (98c2627) had one barrel per pad and passed every gate
    rc, out, err = run([py, os.path.join(sound, br), rb, "--check"])
    case("double escape: the routed board holds two barrels at the MCU pads of the three FIRE lines and RF1_RST (7 / 7 / 6 / 5 vias on the net); FIRE_DEPLOY1_A / 1_B hang on the deeper one by name",
         rc == 0 and all("double escape %s: 2 barrels at its U18 pad" % n in out and ", %d vias on the net" % v in next(x for x in out.splitlines() if x.startswith("double escape " + n))
                         for n, v in (("FIRE_DEPLOY1_A", 7), ("FIRE_DEPLOY1_B", 7), ("FIRE_DEPLOY2_B", 6), ("RF1_RST", 5)))
         and out.count("either barrel alone carries the line") == 2 and out.count("the line hangs on the one at") == 2 and "4 double escapes, 0 failures" in out, out + err)
    for n, pin, at in (("RF1_RST", 2, (158.875, 155.25)), ("FIRE_DEPLOY1_A", 3, (156.875, 155.75)), ("FIRE_DEPLOY1_B", 4, (155.875, 156.25)), ("FIRE_DEPLOY2_B", 5, (156.875, 156.75))):
        rc, out, err = run([py, os.path.join(sound, br), without_via_at(rb, os.path.join(work, "one_barrel.kicad_pcb"), n, at), "--check"])
        case("double escape: %s with one barrel taken away fails" % n, rc == 1 and "FAIL double escape %s: U18.%d holds 1 escape barrel" % (n, pin) in out and "under the 2 of buses.DOUBLE_ESCAPE" in out, out + err)
    rc, out, err = run([py, os.path.join(sound, br), without_track_at(rb, os.path.join(work, "no_strap.kicad_pcb"), "FIRE_DEPLOY2_B", "L3_SIG", (157.375, 156.75)), "--check"])
    case("double escape: two barrels joined on F.Cu only (the L3 strap of FIRE_DEPLOY2_B taken away) fail",
         rc == 1 and "FAIL double escape FIRE_DEPLOY2_B: U18.5 holds 2 escape barrels" in out and "0 of them joined a second time off the pad's layer" in out, out + err)
    d = tools(work, "dbl_reason", [("buses.py", 'DOUBLE_ESCAPE = {"FIRE_DEPLOY1_A": _B_LEAVE, "FIRE_DEPLOY1_B": _B_LEAVE, "FIRE_DEPLOY2_B": None,', 'DOUBLE_ESCAPE = {"FIRE_DEPLOY1_A": None, "FIRE_DEPLOY1_B": _B_LEAVE, "FIRE_DEPLOY2_B": _B_LEAVE,')])
    rc, out, err = run([py, os.path.join(d, br), rb, "--check"])
    case("double escape: a line that hangs on one barrel fails without its named reason, and a reason for a line either barrel carries fails as not needed",
         rc == 1 and "FAIL double escape FIRE_DEPLOY1_A: the line hangs on the barrel at (157.88, 155.75)" in out
         and "FAIL double escape FIRE_DEPLOY2_B: the reason in buses.DOUBLE_ESCAPE is not needed" in out and ", 2 failures" in out, out + err)
    # the switch control groups (buses.SW): whole but for the named open nets, within SW_VIAS. Since run s7r the named open nets are INH_EN1 and
    # INH_EN2 (their long links to the inhibit connectors); ILM_ARM, the old subject of these cases, is a local net of no group
    named = 'SW_OPEN = {\n    "FIRE_DEPLOY2_B": (("U18.5@F.Cu",), "test"),\n'
    d = tools(work, "sw_open", [("buses.py", "SW_OPEN = {\n", named)])
    rc, out, err = run([py, os.path.join(d, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
    case("sw: an SW_OPEN entry for a net that is whole fails", rc == 1 and "FIRE_DEPLOY2_B is whole: its SW_OPEN entry is not needed" in out, out + err)
    # review C-3: SW_OPEN names pads. INH_EN2 is open at J29.2 and named there: listed; with its entry given to another net it fails as not whole;
    # a second break (its longest F.Cu line taken out) fails though the net is listed; an entry that names another pad than the loose one fails
    rc, out, err = run([py, os.path.join(sound, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
    case("sw: INH_EN2 open at the one pad SW_OPEN names is listed, not failed", rc == 0 and "left open: J29.2@F.Cu (2 pieces; named open: J29.2@F.Cu)" in out, out + err)
    # run s7j: SW_OPEN may name a laid piece (a tuple of pads) that is not joined to the rest yet. Until run s10b the case named the fault chain's
    # pieces; run s10b joined them (~{EFUSE_FLT} U49.4 to U18.84), so it reads FC_RESET's: the MCU's pin with its pull-up and capacitor (C94.1, R1.2,
    # U18.14) is one laid piece, the button, test point and header the rest. Named as a tuple: listed; the piece named one pad short fails
    rc, out, err = run([py, os.path.join(sound, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
    case("sw: a laid piece named as a tuple in SW_OPEN is listed, not failed", rc == 0 and "named open: (C94.1@F.Cu R1.2@F.Cu U18.14@F.Cu))" in out, out[-600:] + err)
    d = tools(work, "sw_open_short", [("buses.py", '    "FC_RESET": ((("C94.1@F.Cu", "R1.2@F.Cu", "U18.14@F.Cu"),),', '    "FC_RESET": ((("C94.1@F.Cu", "U18.14@F.Cu"),),')])
    rc, out, err = run([py, os.path.join(d, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
    case("sw: a named piece one pad short fails", rc == 1 and "FC_RESET is open at other pads than SW_OPEN names" in out, out[-600:] + err)
    d = tools(work, "sw_open_none", [("buses.py", '    "INH_EN2": (("J29.2@F.Cu",), ', '    "FIRE_DEPLOY2_B": (("U18.5@F.Cu",), ')])
    rc, out, err = run([py, os.path.join(d, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
    case("sw: a net of a group that is open and not named fails", rc == 1 and "FAIL INH_EN2 is not whole" in out, out + err)
    fb2 = without_longest(rb, copy_board(routed, os.path.join(work, "swopen2.kicad_pcb")), "INH_EN2", "F.Cu")
    rc, out, err = run([py, os.path.join(sound, br), fb2, "--check"])
    case("sw: a second break of INH_EN2 fails though the net is listed open", rc == 1 and "INH_EN2 is open at other pads than SW_OPEN names" in out, out + err)
    d = tools(work, "sw_open_pad", [("buses.py", '    "INH_EN2": (("J29.2@F.Cu",), ', '    "INH_EN2": (("Q10.1@F.Cu",), ')])
    rc, out, err = run([py, os.path.join(d, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
    case("sw: an SW_OPEN entry that names another pad than the loose one fails", rc == 1 and "INH_EN2 is open at other pads than SW_OPEN names" in out and "named Q10.1@F.Cu" in out, out + err)
    fb = without_longest(rb, copy_board(routed, os.path.join(work, "paybattfault.kicad_pcb")), "PAYLOAD_BATT_ENABLE", "B.Cu")
    rc, out, err = run([py, os.path.join(sound, br), fb, "--check"])
    case("sw: PAYLOAD_BATT_ENABLE with a line taken out fails as not whole (group PAYBATT)", rc == 1 and "FAIL PAYLOAD_BATT_ENABLE is not whole" in out, out + err)
    d = tools(work, "sw_vias", [("buses.py", "SW_VIAS = 6", "SW_VIAS = 5")])
    rc, out, err = run([py, os.path.join(d, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
    case("sw: a FIRE line over the via limit between two parts fails", rc == 1 and "FIRE_DEPLOY1_B holds 6 vias between two parts" in out and "over the 5 it may" in out, out + err)
    fb = without_longest(rb, copy_board(routed, os.path.join(work, "swfault.kicad_pcb")), "FIRE_DEPLOY2_B", "L3_SIG")
    rc, out, err = run([py, os.path.join(sound, br), fb, "--check"])
    case("sw: a FIRE line with a line taken out fails as not whole", rc == 1 and "FAIL FIRE_DEPLOY2_B is not whole" in out, out + err)
    # run s9b: PACK- is a net that a group of recipes_sw.py lays copper of and that stands in no group of SW (buses.SW_WHOLE): held whole by KiCad's
    # connectivity. The pass that lays the group takes off exactly the copper recipes_sw.OFF names (the pack stage's L3 run from Q11.2 to Q43.2)
    fb = without_longest(rb, copy_board(routed, os.path.join(work, "packfault.kicad_pcb")), "PACK-", "L3_SIG")
    rc, out, err = run([py, os.path.join(sound, br), fb, "--check"])
    case("sw: PACK- with its longest L3 line taken out fails as not whole (SW_WHOLE), and by no other line", rc == 1 and "FAIL PACK- is not whole" in out and out.count("FAIL") == 1, out + err)
    # review T, T3: the SW_WHOLE entry names the vias the net holds (PACK-: 6, all in series on the solar drivers' reference) and the gate holds the board to it
    rc, out, err = run([py, os.path.join(sound, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
    case("sw: PACK- passes with the 6 vias its SW_WHOLE entry names", rc == 0 and on_one_line(out, "sw whole PACK-: whole", "6 vias on the net (its entry names 6)"), out + err)
    v7 = copy_board(routed, os.path.join(work, "pack_via7.kicad_pcb"))      # a seventh via on PACK-'s own F.Cu line Q43.2 to Q10.2, by a process of its own
    rc, out, err = run([py, "-c", "import sys, pcbnew\nb = pcbnew.LoadBoard(sys.argv[1])\n"
                        "t = max((t for t in b.GetTracks() if t.GetClass() == 'PCB_TRACK' and t.GetNetname().endswith('/PACK-') and t.GetLayer() == pcbnew.F_Cu), key=lambda t: (t.GetLength(), t.GetStart().x, t.GetStart().y))\n"
                        "v = pcbnew.PCB_VIA(b); v.SetPosition(pcbnew.VECTOR2I((t.GetStart().x + t.GetEnd().x) // 2, (t.GetStart().y + t.GetEnd().y) // 2)); v.SetWidth(pcbnew.FromMM(0.6)); v.SetDrill(pcbnew.FromMM(0.3))\n"
                        "v.SetNet(t.GetNet()); b.Add(v); b.Save(sys.argv[1]); print('VIA7', sum(1 for x in b.GetTracks() if x.GetClass() == 'PCB_VIA' and x.GetNetname().endswith('/PACK-')))", v7])
    seven = "VIA7 7" in out
    rc, out, err = run([py, os.path.join(sound, br), v7, "--check"])
    case("sw: PACK- with a seventh via fails (review T, T3), whole as it is, and by that line alone",
         seven and rc == 1 and "FAIL PACK- holds 7 vias, over the 6 its SW_WHOLE entry names" in out and "FAIL PACK- is not whole" not in out and out.count("FAIL") == 1, out + err)
    d = tools(work, "sw_whole_loose", [("buses.py", '    "PACK-": (6, "run s9b', '    "PACK-": (7, "run s9b')])
    rc, out, err = run([py, os.path.join(d, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
    case("sw: a SW_WHOLE entry that names more vias than the net holds fails (no room kept in the table)",
         rc == 1 and "FAIL PACK- holds 6 vias: its SW_WHOLE entry names 7, write the count the board holds" in out and out.count("FAIL") == 1, out + err)
    d = tools(work, "sw_whole_twice", [("buses.py", '    "UART": dict(nets=("RX0", "RX1", "TX0")),', '    "UART": dict(nets=("RX0", "RX1", "TX0", "PACK-")),')])
    rc, out, err = run([py, os.path.join(d, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
    case("sw: a net named in SW_WHOLE and in a group of SW fails", rc == 1 and "SW_WHOLE names PACK-: a net of a group in buses.SW is held by that group" in out, out + err)
    rr = "route_recipes.py"
    rc, out, err = run([py, os.path.join(sound, rr), copy_board(routed, os.path.join(work, "sw_again.kicad_pcb")), "--sw"])
    case("sw pass: run again on the routed board it takes nothing off, lays nothing, names the 15 listed items as off the board already and passes",      # review T, T8: the line of the 15 is what a pass without OFF does not print
         rc == 0 and "taken off" not in out and "switch control pass: 0 segments, 0 vias, 0 zones, all locked; 0 drawing errors" in out
         and "switch control pass: 15 segments and vias of recipes_sw.OFF are off the board already, their groups' copper is laid (the pass run again)" in out, out + err)
    # one standing F.Cu segment of the pack stage's PACK- copper, from U18's centre, read by a process of its own (a board loaded here leaves later loads bare)
    rc, seg, err = run([py, "-c", "import sys, pcbnew\nb = pcbnew.LoadBoard(sys.argv[1]); u = b.FindFootprintByReference('U18').GetPosition()\n"
                        "t = min((t for t in b.GetTracks() if t.GetClass() == 'PCB_TRACK' and not t.IsLocked() and t.GetNetname().endswith('/PACK-') and t.GetLayer() == pcbnew.F_Cu), "
                        "key=lambda t: (t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y))\nprint('SEG', [(round((q.x - u.x) / 1e6, 6), round((q.y - u.y) / 1e6, 6)) for q in (t.GetStart(), t.GetEnd())])", routed])
    seg = next(l[4:] for l in seg.splitlines() if l.startswith("SEG "))
    d = tools(work, "sw_off_more", [("recipes_sw.py", "OFF = {\n    's9b': [\n", "OFF = {\n    's9b': [\n        ('trk', 'D21.2@U18', %s, 0.25, 'F'),\n" % seg)])
    rc, out, err = run([py, os.path.join(d, rr), copy_board(routed, os.path.join(work, "sw_off_more.kicad_pcb")), "--sw"])
    case("sw pass: a standing segment of the pack stage named in recipes_sw.OFF comes off, matched to the nm (1 taken off, 0 drawing errors)",
         rc == 0 and "switch control pass: 1 segments and vias of an earlier stage taken off (recipes_sw.OFF)" in out and "; 0 drawing errors" in out, out + err)
    # review T, T1: OFF may name copper only of a net that buses.SW_WHOLE or a group of buses.SW holds. The reviewer's case: one more item naming the standing
    # L3 segment of B- (the cells' negative, pack stage) from (141.65, 169.38) took it off with 0 FAIL lines in every gate. It fails now, and the board file is not written
    rc, seg, err = run([py, "-c", "import sys, pcbnew\nb = pcbnew.LoadBoard(sys.argv[1]); u = b.FindFootprintByReference('U18').GetPosition()\n"
                        "t = next(t for t in b.GetTracks() if t.GetClass() == 'PCB_TRACK' and t.GetNetname().endswith('/B-') and b.GetLayerName(t.GetLayer()) == 'L3_SIG' and (t.GetStart().x, t.GetStart().y) == (141650000, 169380000))\n"
                        "print('SEG', [(round((q.x - u.x) / 1e6, 6), round((q.y - u.y) / 1e6, 6)) for q in (t.GetStart(), t.GetEnd())])", routed])
    seg = next((l[4:] for l in seg.splitlines() if l.startswith("SEG ")), "[(0, 0), (1, 0)]")
    d = tools(work, "sw_off_foreign", [("recipes_sw.py", "OFF = {\n    's9b': [\n", "OFF = {\n    's9b': [\n        ('trk', 'U31.6@U18', %s, 0.25, 'L3'),\n" % seg)])
    fb = copy_board(routed, os.path.join(work, "sw_off_foreign.kicad_pcb"))
    before = open(fb, "rb").read()
    rc, out, err = run([py, os.path.join(d, rr), fb, "--sw"])
    case("sw pass: a recipes_sw.OFF item naming a B- segment fails, B- is held by no table; nothing is taken off and the board file is not written (review T, T1)",
         rc == 1 and seg.startswith("[(-20.6, 8.63)") and "FAIL s9b U31.6@U18: recipes_sw.OFF names copper of B-, a net that neither buses.SW_WHOLE nor a group of buses.SW holds" in out
         and out.count("FAIL") == 1 and "taken off" not in out and "; 1 drawing errors" in out and open(fb, "rb").read() == before, out + err)
    d = tools(work, "sw_off_unheld", [("buses.py", '    "PACK-": (6, "run s9b', '    "PACK--": (6, "run s9b')])
    fb = copy_board(routed, os.path.join(work, "sw_off_unheld.kicad_pcb"))
    rc, out, err = run([py, os.path.join(d, rr), fb, "--sw"])
    case("sw pass: with PACK- out of SW_WHOLE each of the 15 items of the s9b list fails, and the board file is not written",
         rc == 1 and out.count("FAIL s9b D21.2@U18: recipes_sw.OFF names copper of PACK-, a net that neither buses.SW_WHOLE nor a group of buses.SW holds") == 15
         and "taken off" not in out and open(fb, "rb").read() == before, out + err)
    # review U, U1: a group of buses.SW holds a net's pads, not its copper. The reviewer's case: the five F.Cu segments of ~{EFUSE_FLT}'s escape at pad U38.6
    # (3.886 mm to (178.15, 166.53); SW_OPEN names that pad open), named in OFF under group s9b, came off and were not laid again, with 0 FAIL lines in
    # every gate. An OFF item now names copper only of a net its own group lays copper of; s9b lays none of ~{EFUSE_FLT}
    esc = [(17.0, 8.8), (17.0, 7.255), (16.8, 7.055), (16.1, 7.055), (15.9, 6.855), (15.9, 5.78)]
    rc, on, err = run([py, "-c", "import sys, pcbnew\nb = pcbnew.LoadBoard(sys.argv[1]); u = b.FindFootprintByReference('U18').GetPosition(); esc = %r\n"
                       "P = [(u.x + int(round(x * 1e6)), u.y + int(round(y * 1e6))) for x, y in esc]\n"
                       "n = sum(1 for a, e in zip(P, P[1:]) for t in b.GetTracks() if t.GetClass() == 'PCB_TRACK' and t.GetNetname().split('/')[-1] == '~{EFUSE_FLT}' and t.GetLayer() == pcbnew.F_Cu "
                       "and {(t.GetStart().x, t.GetStart().y), (t.GetEnd().x, t.GetEnd().y)} == {a, e})\n"
                       "pad = next(p for p in b.FindFootprintByReference('U38').Pads() if p.GetNumber() == '6')\nprint('ESC', n, pad.HitTest(pcbnew.VECTOR2I(*P[0])))" % (esc,), routed])
    d = tools(work, "sw_off_unlaid", [("recipes_sw.py", "OFF = {\n    's9b': [\n", "OFF = {\n    's9b': [\n" + "".join("        ('trk', 'U38.6@U18', %r, 0.2, 'F'),\n" % ([q0, q1],) for q0, q1 in zip(esc, esc[1:])))])
    fb = copy_board(routed, os.path.join(work, "sw_off_unlaid.kicad_pcb"))
    before = open(fb, "rb").read()
    rc, out, err = run([py, os.path.join(d, rr), fb, "--sw"])
    case("sw pass: the five segments of ~{EFUSE_FLT}'s escape at pad U38.6, named in recipes_sw.OFF under group s9b, fail item by item: s9b lays no copper of that net; nothing is taken off and the board file is not written (review U, U1)",
         "ESC 5 True" in on and rc == 1 and out.count("FAIL s9b U38.6@U18: recipes_sw.OFF names copper of ~{EFUSE_FLT}, and group s9b lays no copper of that net") == 5 and out.count("FAIL") == 5
         and "taken off" not in out and "; 5 drawing errors" in out and open(fb, "rb").read() == before, on + out + err)
    # the group's first PACK- line named on B.Cu: the board then does not hold the group's copper, and the listed copper is off it since the build
    d = tools(work, "sw_stale", [("recipes_sw.py", "    ('trk', 'D21.2@U18', [(23.0, -14.05), (23.85, -14.9), (23.85, -21.15), (22.75, -22.25)], 0.25, 'F'),", "    ('trk', 'D21.2@U18', [(23.0, -14.05), (23.85, -14.9), (23.85, -21.15), (22.75, -22.25)], 0.25, 'B'),")])
    rc, out, err = run([py, os.path.join(d, rr), copy_board(routed, os.path.join(work, "sw_stale.kicad_pcb")), "--sw"])
    case("sw pass: a recipes_sw.OFF list the board does not follow fails item by item when the group's copper is not all laid (13 segments and 2 vias, each a FAIL line)",
         rc == 1 and out.count("FAIL s9b D21.2@U18: recipes_sw.OFF ") == 15 and out.count("is not on the board (a stale list), and the group's copper is not laid yet") == 15 and "taken off" not in out, out + err)
    # the enables of run s6z (group ENABLES): FACE4_ENABLE holds 8 vias by its named, bounded entry of SW_VIA_WAIVER and by nothing else
    w0 = '"FACE4_ENABLE": (8, 8,'
    for name, edits, want in (
            ("without its waiver FACE4_ENABLE fails at the limit of 6", None, "FACE4_ENABLE holds 8 vias between two parts (U18.60 to R178.1), over the 6 it may"),
            ("a waiver bound under the board fails", [("buses.py", w0, '"FACE4_ENABLE": (7, 8,')], "over the 7 it may by its SW_VIA_WAIVER entry"),
            ("a waiver bound over the most a waiver may hold fails", [("buses.py", w0, '"FACE4_ENABLE": (9, 8,')], "a bound of 9 vias, over the 8 a named waiver may hold"),
            ("a waiver for a net within the limit fails", [("buses.py", '    ' + w0, '    "FACE0_ENABLE": (8, 2, "test"),\n    ' + w0)], "FACE0_ENABLE holds 2 vias at most: its SW_VIA_WAIVER entry is not needed"),
            ("a waiver for a net of no group fails", [("buses.py", '    ' + w0, '    "RF_CE": (8, 2, "test"),\n    ' + w0)], "SW_VIA_WAIVER names RF_CE: no net of a group in buses.SW")):
        if edits is None:      # the entry taken out: the dict is left empty
            src = open(os.path.join(sound, "buses.py")).read(); a_ = src.index("SW_VIA_WAIVER = {"); e_ = src.index("\n}\n", a_)
            edits = [("buses.py", src[a_:e_ + 3], "SW_VIA_WAIVER = {\n}\n")]
        d = tools(work, "sw_waiver_%d" % len(RESULTS), edits)
        rc, out, err = run([py, os.path.join(d, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
        case("sw: " + name, rc == 1 and want in out, out + err)
    # review F, F5: the fault chain ~{EFUSE_FLT} is a net of group FAULT, so its via rule is gated per link of the chain. Since run s7w the chain
    # holds 7 vias from U18.84 to U43.6 by a named entry of 7. The fault boards joined the loose pad U48.6 to the MCU's pin U18.84 by a link of 9
    # and of 8 vias (U43.6 to U48.6, the pair used before, now crosses the laid link). Since run s10b (U49.4 to U18.84 laid) the pull-up's piece is
    # part of the MCU's, and three pieces stood: the chain and the two loose pads. Since run s11b (U48.6 joined, group S11B) two stand, the chain and
    # U38.6, and the fault boards join U38.6 to U44.6 (a straight line to the MCU's pin now crosses the net's own copper)
    rc, out, err = run([py, os.path.join(sound, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
    case("fault chain: listed in group FAULT with 7 vias at most on a link under its named entry of 7, its one loose pad named open, not failed",
         rc == 0 and "sw FAULT: 1 nets" in out and "~{EFUSE_FLT}: OPEN" in out and "7 vias at most on a link of the chain (U18.84 to U43.6;" in out
         and "via waiver ~{EFUSE_FLT}: 7 vias (bound 7, 8 when laid; limit 6 without it)" in out
         and "(2 pieces; named open: U38.6@F.Cu)" in out, out[-600:] + err)
    flt = lambda n: "~{EFUSE_FLT} holds %d vias on a link of its chain (U38.6 to U44.6), over the " % n
    w7 = '"~{EFUSE_FLT}": (7, 8,'
    w8 = [("buses.py", w7, '"~{EFUSE_FLT}": (8, 8,')]
    src = open(os.path.join(sound, "buses.py")).read(); a_ = src.index("    # run s7w (plan pe on the board of plan pb)"); e_ = src.index('    ' + w0)
    assert a_ < src.index(w7) < e_
    noentry = tools(work, "flt_noentry", [("buses.py", src[a_:e_], "")])
    f9 = chain_link(rb, copy_board(routed, os.path.join(work, "flt9.kicad_pcb")), "~{EFUSE_FLT}", "U38.6", "U44.6", 9)
    f8 = chain_link(rb, copy_board(routed, os.path.join(work, "flt8.kicad_pcb")), "~{EFUSE_FLT}", "U38.6", "U44.6", 8)
    try:      # review G: U38.6 holds a 4.2 mm F.Cu stub that runs back along the line to U48.6, so a link drawn there joins it part way
        chain_link(rb, copy_board(routed, os.path.join(work, "flt_touch.kicad_pcb")), "~{EFUSE_FLT}", "U48.6", "U38.6", 9)
        touch = "built: bus_report.py reads 6 vias on this 9-via link, the copper's least is 4"
    except ValueError as x:
        touch = str(x)
    case("fault chain: a link drawn over copper its net already holds is refused (it would read fewer vias than it holds)", "touches copper its net already holds" in touch, touch)
    # review G, G2 / G3: the via walk joins tracks by their ends; KiCad's connectivity is the second source for the pads it reaches
    rc, out, err = run([py, os.path.join(sound, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
    m = re.search(r"^connectivity: (\d+) nets walked for their vias, (\d+) join the same pads as KiCad's connectivity, piece for piece \(twin pads taken as one land: U49\.1, U49\.4\)$", out, re.M)
    case("connectivity: on the sound board every walked net joins the pads KiCad's connectivity joins, the twin pads of U49 pins 1 and 4 one land each",
         rc == 0 and m is not None and m.group(1) == m.group(2) and int(m.group(1)) >= 63, out + err)
    mid = track_past_pad(rb, copy_board(routed, os.path.join(work, "midtrack.kicad_pcb")), "FACE0_ENABLE", "U38.2")
    rc, out, err = run([py, os.path.join(sound, br), mid, "--check"])
    case("connectivity: a pad joined only by the middle of a track fails, with the net, the pads and both sources (the net still reads whole and 2 vias)",
         rc == 1 and "FACE0_ENABLE: whole" in out and "FAIL connectivity FACE0_ENABLE: the copper walk of path_vias and KiCad's connectivity join different pads; in pieces that differ: "
         "R174.1, U18.38, U38.2; the walk (track ends only): R174.1, U18.38 | U38.2; KiCad (pcbnew connectivity): R174.1, U18.38, U38.2." in out and out.count("\nFAIL ") == 1, out + err)
    rc, out, err = run([py, os.path.join(sound, br), f9, "--check"])
    case("fault chain: a link of 9 vias fails over its entry of 7", rc == 1 and "FAIL " + flt(9) + "7 it may by its SW_VIA_WAIVER entry" in out, out + err)
    rc, out, err = run([py, os.path.join(sound, br), f8, "--check"])
    case("fault chain: a link of 8 vias fails over its entry of 7", rc == 1 and "FAIL " + flt(8) + "7 it may by its SW_VIA_WAIVER entry" in out, out + err)
    rc, out, err = run([py, os.path.join(noentry, br), f8, "--check"])
    case("fault chain: a link of 8 vias fails without a named entry", rc == 1 and "FAIL " + flt(8) + "6 it may" in out, out + err)
    rc, out, err = run([py, os.path.join(noentry, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
    case("fault chain: without its named entry the chain as laid (7 vias from U18.84 to U43.6) fails at the limit of 6",
         rc == 1 and "FAIL ~{EFUSE_FLT} holds 7 vias on a link of its chain (U18.84 to U43.6), over the 6 it may" in out and out.count("\nFAIL ") == 1, out + err)
    d = tools(work, "flt_waiver", w8)
    rc, out, err = run([py, os.path.join(d, br), f9, "--check"])
    case("fault chain: a link of 9 vias fails with a named entry of 8 too", rc == 1 and "FAIL " + flt(9) + "8 it may by its SW_VIA_WAIVER entry" in out, out + err)
    rc, out, err = run([py, os.path.join(d, br), f8, "--check"])
    case("fault chain: a link of 8 vias is held by a named entry of 8 (the board still fails: U38.6 is no longer loose, the net is whole)",
         rc == 1 and "via waiver ~{EFUSE_FLT}: 8 vias (bound 8" in out and "holds 8 vias" not in out and "~{EFUSE_FLT} is whole: its SW_OPEN entry is not needed" in out, out + err)
    rc, out, err = run([py, os.path.join(sound, br), without_tracks(rb, copy_board(routed, os.path.join(work, "flt_notrk.kicad_pcb")), "~{EFUSE_FLT}"), "--check"])
    case("fault chain: with the chain's tracks taken off (no link, 0 vias) its named entry fails as not needed", rc == 1 and "~{EFUSE_FLT} holds 0 vias at most: its SW_VIA_WAIVER entry is not needed" in out, out + err)
    d = tools(work, "sw_load", [("buses.py", 'SW_LOAD_QUIET = ("ILM", "SCL")', 'SW_LOAD_QUIET = ("ILM", "SCL", "F4_SDA")')])
    rc, out, err = run([py, os.path.join(d, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
    case("sw: a load-switching enable beside a quiet line for more than 5 mm fails (FACE4_ENABLE beside F4_SDA, named quiet for the test)", rc == 1 and "FACE4_ENABLE (a load-switching enable) runs beside F4_SDA" in out, out + err)
    d = tools(work, "i2c_lane", [("buses.py", '("via", (145.5, 141.8, 153.0, 147.5)', '("via", (121.0, 167.0, 126.0, 176.0)')])
    rc, out, err = run([py, os.path.join(d, br), os.path.join(work, "routed.kicad_pcb"), "--check"])
    case("i2c: I2C copper in a lane kept for later nets fails", rc == 1 and "copper reaches into a lane kept for later nets (the north pocket's via sites)" in out, out + err)

    # MAZE_RUST=2
    rc, out, err = run([py, os.path.join(sound, "maze_route.py"), board, "feeds", "--dry"], MAZE_RUST="2")
    case("MAZE_RUST=2: the sound feeds stage has 0 differ", rc == 0 and ", 0 differ" in out, out)
    d = tools(work, "differ", [("maze_net.py", "_rs_diff = [0, 0]", "_rs_diff = [0, 1]")])
    rc, out, err = run([py, os.path.join(d, "maze_route.py"), board, "feeds", "--dry"], MAZE_RUST="2")
    case("MAZE_RUST=2: a search counted as different fails the stage", rc != 0 and "1 of" in err, err)

    # variants
    sys.path.insert(0, sound)
    import variants_score
    row = dict(rc="0", missing=[], failed=0, narrow=0, thin=0)
    rows = [dict(row, variant="default", drc=collections.Counter(clearance=2)), dict(row, variant="via=2.4", drc=collections.Counter(clearance=2))]
    variants_score.judge(rows)
    case("variants: a variant with default's clearance errors fails, and so does default", all(r["why"] for r in rows), str([r["why"] for r in rows]))
    rows = [dict(row, variant="default", drc=collections.Counter()), dict(row, variant="via=2.4", drc=collections.Counter(pth_inside_courtyard=1))]
    variants_score.judge(rows)
    case("variants: no error that is not excluded passes, one courtyard error that is not excluded fails", [bool(r["why"]) for r in rows] == [False, True])

    placement_cases(work, sound, pre, py)

    # every gate failure prints a FAIL line: the angle gate, and route.sh's rule for a gate that prints none
    fail_lines = lambda out: [l for l in out.splitlines() if l.startswith("FAIL")]
    rc, out, err = run([py, os.path.join(sound, "routing_debt.py"), rb])
    case("FAIL lines: the angle gate passes the sound board and prints none", rc == 0 and not fail_lines(out), out + err)
    rc, out, err = run([py, os.path.join(sound, "routing_debt.py"), acute_corners(rb, os.path.join(work, "acute1.kicad_pcb"), 1)])
    case("FAIL lines: the angle gate on a board with one acute joint prints one FAIL line with the place and the net", rc == 1 and fail_lines(out)
         == ["FAIL angle gate: 0 segments off 45-degree multiples and 1 acute or right-angle joints: corner sharper than 45 degrees at (5.00, 5.00) net GND on F.Cu"], out + err)
    rc, out, err = run([py, os.path.join(sound, "routing_debt.py"), acute_corners(rb, os.path.join(work, "acute25.kicad_pcb"), 25)])
    got = fail_lines(out)
    case("FAIL lines: the angle gate on 25 acute joints prints 20 and the number left out", rc == 1 and len(got) == 21
         and got[-1] == "FAIL angle gate: 0 segments off 45-degree multiples and 25 acute or right-angle joints: 5 more not listed here (25 in all)", out + err)
    # review X, X3: the PACK- join at R136's first place as run s10c laid it (a stub whose round end lay in the pack line's, 0.112 mm off its centre)
    rc, out, err = run([py, os.path.join(sound, "routing_debt.py"), pack_overlap(rb, os.path.join(work, "pack_overlap.kicad_pcb"))])
    case("FAIL lines: the angle gate on the PACK- join of run s10c (two round ends overlapping) fails both ends by place and net", rc == 1 and sorted(fail_lines(out)) == [
         "FAIL angle gate: 0 segments off 45-degree multiples and 2 acute or right-angle joints: end joined only by overlap at (146.160, 173.550) net PACK- on F.Cu",
         "FAIL angle gate: 0 segments off 45-degree multiples and 2 acute or right-angle joints: end joined only by overlap at (146.260, 173.500) net PACK- on F.Cu"], out + err)
    # review Y, Y1: copper touch, not "inside the other track": the end 0.24 mm off the run's centre line joins by a 0.10 mm chord
    rc, out, err = run([py, os.path.join(sound, "routing_debt.py"), pack_body_end(rb, os.path.join(work, "pack_body24.kicad_pcb"), (151.41, 173.14))])
    case("FAIL lines: the angle gate on a PACK- end 0.24 mm off a 0.25 mm run's centre line (copper touching, end outside the run) fails that end", rc == 1 and fail_lines(out) == [
         "FAIL angle gate: 0 segments off 45-degree multiples and 1 acute or right-angle joints: end joined only by overlap at (151.410, 173.140) net PACK- on F.Cu"], out + err)
    rc, out, err = run([py, os.path.join(sound, "routing_debt.py"), pack_body_end(rb, os.path.join(work, "pack_body26.kicad_pcb"), (151.39, 173.16))])
    case("FAIL lines: the same end 0.26 mm off (no copper touch; the open link is the DRC gate's) passes the angle gate with no FAIL line", rc == 0 and not fail_lines(out), out + err)
    d = tools(work, "silent_gate", files=[("rs_lib.py", "import sys\nsys.exit(1)\n"), ("build_maze_rs.sh", "exit 0\n")])
    rc, out, err = run(["sh", os.path.join(d, "route.sh")], HUBCORE_LOGDIR=os.path.join(work, "silent_logs"))
    case("FAIL lines: route.sh with a gate that exits 1 without a word prints a FAIL line for it, counts it and fails", rc == 1 and len(fail_lines(out)) == 1
         and fail_lines(out)[0].startswith("FAIL Rust libraries (rs_lib.py check): exited 1 without a FAIL line") and "\nroute.sh: 1 FAIL lines, exit 1 " in out, out + err)
    with open(os.path.join(d, "rs_lib.py"), "w") as f:
        f.write("import sys\nprint('FAIL stub gate: its own cause')\nsys.exit(1)\n")
    rc, out, err = run(["sh", os.path.join(d, "route.sh")], HUBCORE_LOGDIR=os.path.join(work, "silent_logs"))
    case("FAIL lines: a gate that prints its own FAIL line gets no second one", rc == 1 and fail_lines(out) == ["FAIL stub gate: its own cause"]
         and "\nroute.sh: 1 FAIL lines, exit 1 " in out, out + err)

    # the RF feeds' fence figure does not follow the order of the segments in the board file (review D)
    figure = lambda out: tuple(re.findall(r"without a fence via abeam ([0-9.]+) mm", out))
    boards = feed_orders(rb, work)
    got = {figure(run([py, os.path.join(sound, "rf_feed_check.py"), fb])[1]) for fb in boards}
    case("rf feed: the feeds' segments in each of their 6 orders give one fence-via figure", len(got) == 1 and len(next(iter(got))) == 2, str(sorted(got)))
    d = tools(work, "feed_fileorder", [("rf_feed_check.py", "    line = path(segs, pads)\n", "    line = [((t.GetStart().x, t.GetStart().y), (t.GetEnd().x, t.GetEnd().y)) for t in segs]\n")])
    got = {figure(run([py, os.path.join(d, "rf_feed_check.py"), fb])[1]) for fb in boards}
    case("rf feed: counted in the file's order the same 6 boards give more than one figure", len(got) > 1, str(sorted(got)))

    # the planner's checks of the virtual board and its search (tools/planner/planner_test.py: joints, own copper, bus spacing, held via spots, astar.c)
    ppy = planner_python()

    # the build's plane gates on the planner's virtual board (planner/planes.py; run s7v). Build b1 of plan pa passed every check of the virtual board
    # and failed the L5 leg gate: a via of ~{EFUSE_FLT} at (177.50, 131.35) left the VBUSP leg from Q38 2.6 mm of 2.8
    planes = lambda tdir, now, board: run([ppy, "-B", os.path.join(tdir, "planner", "planes.py"), now, board, "--list"])
    legs = lambda text: [t for t in text.splitlines() if t.startswith(("L5 leg", "FAIL L5 leg"))]
    now = os.path.join(work, "planes_now.json")
    rc, out, err = run([py, os.path.join(sound, "planner", "dump.py"), rb, now])
    rc, out, err = run([py, os.path.join(sound, "board_hash.py"), rb])
    with open(os.path.join(work, "copper.txt"), "w") as fh:      # the dump's copper, as mkbase.sh writes it beside a base: legprobe.py holds viabar.txt against it
        fh.write(out.split()[0] + "\n")
    rc, out, err = run([py, os.path.join(sound, "fanout_report.py"), rb])
    with open(os.path.join(work, "fan.log"), "w") as fh:      # the fan-out gate's table beside the dump, as mkbase.sh writes it: planes.py reads its escapes
        fh.write(out)
    rc_real, real, err = run([py, os.path.join(sound, "l5_leg_check.py"), rb, "--list"])
    rc, out, err = planes(sound, now, now)
    case("virtual planes: the bare board passes, and its L5 leg lines are the leg gate's own on the board",
         rc == 0 and rc_real == 0 and legs(real) and legs(out) == legs(real) and "L5 leg 0 FAIL, L5 pours whole 0 FAIL, plane slots 0 FAIL, MCU fan-out 0 FAIL" in out, (out + err)[-300:])
    b1via = dump_with_via(now, os.path.join(work, "planes_b1via.json"), "~{EFUSE_FLT}", 177.50, 131.35)
    rc, out, err = planes(sound, now, b1via)
    cut = re.search(r"^FAIL L5 leg VBUSP Q38 -> U45: minimum cut ([0-9.]+) mm", out, re.M)
    case("virtual planes: build b1's via of ~{EFUSE_FLT} at (177.50, 131.35) fails the VBUSP leg from Q38 under 2.8 mm",
         rc == 1 and cut is not None and float(cut.group(1)) < 2.8 and "L5 pours whole 0 FAIL, plane slots 0 FAIL" in out, (out + err)[-300:])
    rc, out, err = planes(sound, now, dump_with_plan(now, os.path.join(work, "planes_pb.json"), os.path.join(sound, "planner", "pb_s7u.json")))
    case("virtual planes: plan pb of run s7u (pa without that via) passes the three plane gates",
         rc == 0 and "L5 leg 0 FAIL, L5 pours whole 0 FAIL, plane slots 0 FAIL, MCU fan-out 0 FAIL" in out and "new vias cut their antipads" in out, (out + err)[-300:])
    # run s10b, review V, V6: plan a3 of run s10a set a via of ~{MUX_RESET} 0.85 mm from OSPI_IO2's drawn escape and passed every check of the
    # virtual board; the build's fan-out gate failed it. The same via on the routed board's dump fails planes.py in the gate's own words
    rc, out, err = planes(sound, now, dump_with_via(now, os.path.join(work, "planes_fan.json"), "~{MUX_RESET}", 165.15, 171.00))
    case("virtual planes: a via of ~{MUX_RESET} 0.85 mm from OSPI_IO2's drawn escape (plan a3 of run s10a) fails the MCU fan-out rules as the build's gate did, and no other plane gate",
         rc == 1 and "FAIL pin 45 OSPI_IO2: the via at (165.75, 171.60) merges antipads with ~{MUX_RESET} (165.15, 171.00)" in out
         and "stands in one hole of the L2 fill with ~{MUX_RESET} (165.15, 171.00)" in out and "L5 leg 0 FAIL, L5 pours whole 0 FAIL, plane slots 0 FAIL, MCU fan-out " in out, (out + err)[-400:])
    d = tools(work, "planes_noantipad", [("planner/planes.py", 'cut = [antipad(v) for v in new if sh(v["net"]) != net]', "cut = []")])
    rc, out, err = planes(d, now, b1via)
    case("virtual planes: with the new vias' antipads left out of the planes the same via passes", rc == 0 and "L5 leg 0 FAIL" in out, (out + err)[-300:])
    # review M, M2: the bars of run s7x covered one hand-named neck, and the second VBUSP leg (Q38 to U48) stood open to a via that leaves it 1.7 mm.
    # The leg boxes of planner/viabar.txt are now measured over every leg the gate judges (planner/legprobe.py)
    sys.path.insert(0, os.path.join(sound, "planner"))
    import viabar
    shut = lambda x, y, bx: any(x0 - 1e-9 <= x <= x1 + 1e-9 and y0 - 1e-9 <= y <= y1 + 1e-9 for x0, y0, x1, y1 in bx)
    for x, y in ((180.60, 152.75), (182.70, 152.75), (181.50, 157.50), (182.00, 155.00)):
        rc, out, err = planes(sound, now, dump_with_via(now, os.path.join(work, "planes_m2.json"), "GND", x, y))
        cut = re.search(r"^FAIL L5 leg VBUSP Q38 -> U48: minimum cut ([0-9.]+) mm", out, re.M)
        case("virtual planes: one more via at (%.2f, %.2f) fails the VBUSP leg from Q38 to U48 under 2.8 mm (review M's probe), and viabar.txt shuts the place" % (x, y),
             rc == 1 and cut is not None and float(cut.group(1)) < 2.8 and shut(x, y, viabar.boxes()) and not shut(x, y, viabar.boxes()[:viabar.PLAN_PA]), (out + err)[-300:])
    lp = os.path.join("planner", "legprobe.py")
    rc, out, err = run([ppy, "-B", os.path.join(sound, lp), "outside", now, "0.2", "5"])
    n_out = re.search(r"^legprobe outside: (\d+) points 0.2 mm outside the (\d+) leg boxes \(\d+ reach a fed pour\), 0 take a leg under", out, re.M)
    case("leg boxes: one more via 0.2 mm outside the boxes of viabar.txt (every 5th of the points off their sides and corners) leaves every leg its 2.8 mm",
         rc == 0 and n_out is not None and int(n_out.group(1)) >= 40, (out + err)[-300:])
    text = "".join(t for t in open(viabar.FILE) if not t.startswith("#")).strip().split(";")
    small = "# copper %s\n" % viabar.copper() + ";".join(text[:viabar.PLAN_PA] + ["%g,%g,%g,%g" % (q[0] + 0.3, q[1] + 0.3, q[2] - 0.3, q[3] - 0.3) for q in viabar.boxes()[viabar.PLAN_PA:] if q[2] - q[0] >= 1.0 and q[3] - q[1] >= 1.0])
    d = tools(work, "planes_smallbox", files=[("planner/viabar.txt", small)])
    rc, out, err = run([ppy, "-B", os.path.join(d, lp), "outside", now, "0.2", "5"])
    case("leg boxes: with each box 0.3 mm smaller the same check finds vias that take a leg under the limit", rc == 1 and "FAIL legprobe outside: a via at" in out, (out + err)[-300:])
    # review P, P6: the check read whatever list stood in the file. With a list named for other copper it must stop, not measure
    d = tools(work, "planes_stalelist", files=[("planner/viabar.txt", "# copper 0123456789abcdef\n" + small.split("\n", 1)[1])])
    rc, out, err = run([ppy, "-B", os.path.join(d, lp), "outside", now, "0.2", "5"])
    case("leg boxes: with a list measured on other copper the same check stops with one FAIL line and measures nothing",
         rc == 1 and "FAIL viabar: the leg boxes of viabar.txt were measured on copper 0123456789abcdef and the base is copper " in err and "legprobe outside:" not in out, (out + err)[-300:])
    # the three plane gates themselves on boards KiCad's filler filled (review L, L4): the cases above reach their FAIL paths through planes.py only
    def plane_gates(tdir, board):
        """(rc, lines) of the leg gate, the slot gate and the whole-pour count as route.sh runs them, with the lists on."""
        res = []
        for args in (["l5_leg_check.py", board, "--list"], ["plane_slot_check.py", board, "--list"], ["layer_plan.py", board, "--check"]):
            rc, out, err = run([py, os.path.join(tdir, args[0])] + args[1:])
            res.append((rc, [t for t in out.splitlines() if t.startswith(("L5", "FAIL", "WARN", "plane slot", "graze"))]))
        return res
    leg0, slot0, whole0 = plane_gates(sound, rb)
    # RX0's B.Cu line (163.05, 190.00)-(159.80, 186.75) ends on its own through-hole pin J18.6, on the oval pad 0.699 mm from its centre, and lies
    # 0.58 mm in the cut of J18.5's and J18.6's antipads on L4 and on L5: a line that ends on a barrel, no crossing (review Z, Z1)
    case("plane gates: the routed board passes the leg gate (VBUSP from Q38 at 2.8 mm), the slot gate and the whole-pour count",
         (leg0[0], slot0[0], whole0[0]) == (0, 0, 0) and "L5 leg VBUSP: minimum cut Q38 to 6 loads 2.8 mm (limit 2.8)" in leg0[1]
         and "plane slot check: 0 failures, 0 own-net crossings" in slot0[1] and any(t.startswith("L5 VBUSP: 1 pieces") for t in whole0[1]), str((leg0[1][-2:], slot0[1][-1:], whole0[1][-1:])))
    d = tools(work, "slot_drill_land", [("plane_slot_check.py", " or (len(q) > 5 and (q[5](*a) or q[5](*e)))", "")])
    rc, out, err = run([py, os.path.join(d, "plane_slot_check.py"), rb, "--list"])
    case("plane gates: with a through-hole pad's land read as its drill's radius, RX0's line that ends on J18.6's oval pad off its centre counts as a crossing on L4 and on L5",
         rc == 0 and "plane slot check: 0 failures, 2 own-net crossings" in out and sum(1 for t in out.splitlines() if t.startswith("WARN") and "RX0" in t and "B.Cu" in t) == 2, out[-600:] + err)
    fb = os.path.join(work, "plane_none.kicad_pcb")
    n = plane_fault(rb, fb, "none")
    case("plane gates: filled again by KiCad with nothing changed, the three gates print the board's own lines", n == 0 and plane_gates(sound, fb) == [leg0, slot0, whole0])
    fb = os.path.join(work, "plane_via.kicad_pcb")
    n = plane_fault(rb, fb, "via")
    leg, slot, whole = plane_gates(sound, fb)
    fails = [re.match(r"FAIL L5 leg VBUSP Q38 -> (\w+): minimum cut ([0-9.]+) mm at \(175\.4\.\.179\.4, 131\.6\.\.132\.8\)$", t) for t in leg[1] if t.startswith("FAIL")]
    # the moved via comes under 0.30 mm of web to a neighbour's antipad: one row more on each plane (81, 81, 70 on the board), far under the bound
    rows1 = lambda lines: [re.sub(r"\); (\d+) rows", lambda m: "); %d rows" % (int(m.group(1)) - 1), t) if t.startswith("plane slot bounds") else t for t in lines]
    case("plane gates: the via of ~{EFUSE_FLT} moved to (177.50, 131.35) on a KiCad-filled board fails the VBUSP leg from Q38 to U45, U49, U10, U12 and U37 under 2.8 mm; the slot gate passes "
         "with the board's lines and one row more a plane, and the whole-pour count prints the board's lines",
         n == 3 and leg[0] == 1 and len(fails) == 5 and all(fails) and [m.group(1) for m in fails] == ["U45", "U49", "U10", "U12", "U37"] and all(float(m.group(2)) < 2.8 for m in fails)
         and "L5 leg check: 5 failures" in leg[1] and slot[0] == 0 and slot != slot0 and rows1(slot[1]) == slot0[1] and whole == whole0, str([t for t in leg[1] if t.startswith("FAIL")][:1] + leg[1][-1:] + slot[1][-1:]))
    d = tools(work, "leg_noholes", [("l5_leg_check.py", "for ring in [ps.Outline(i)] + [ps.Hole(i, k) for k in range(ps.HoleCount(i))]:", "for ring in [ps.Outline(i)]:")])
    rc, out, err = run([py, os.path.join(d, "l5_leg_check.py"), fb, "--list"])
    case("plane gates: with the leg gate's loader giving back the pours without their holes the same via passes", rc == 0 and "L5 leg check: 0 failures" in out, (out + err)[-300:])
    fb = os.path.join(work, "plane_l5line.kicad_pcb")
    n = plane_fault(rb, fb, "l5line")
    leg, slot, whole = plane_gates(sound, fb)
    case("plane gates: a FACE5_ENABLE line on L5 across the neck fails the leg gate (5 loads cut off) and the whole-pour count (VBUSP in 2 pieces, 6 in other pieces)",
         n == 2 and leg[0] == 1 and "L5 leg check: 5 failures" in leg[1] and "FAIL L5 leg VBUSP Q38 -> U37: minimum cut 0.0 mm" in leg[1] and whole[0] == 1
         and "FAIL L5 pour VBUSP: not whole: 6 vias and through-hole pads in other pieces, 0 outside the pour" in whole[1], str(leg[1][-1:] + whole[1][-1:]))
    fb = os.path.join(work, "plane_slot.kicad_pcb")
    n = plane_fault(rb, fb, "slot")
    leg, slot, whole = plane_gates(sound, fb)
    sf = [t for t in slot[1] if t.startswith("FAIL")]
    case("plane gates: a FACE1_ENABLE stub on L3 into the slot of a VBUSP via row fails the slot gate on L2 and L4, and the other two gates pass",
         n == 1 and slot[0] == 1 and len(sf) == 2 and all("[VBUSP]: L3 FACE1_ENABLE 0.20 mm track (148.10,148.10)-(148.10,147.50)" in t for t in sf) and sf[0].startswith("FAIL L2 slot")
         and sf[1].startswith("FAIL L4 slot") and "plane slot check: 2 failures, 0 own-net crossings" in slot[1] and (leg[0], whole[0]) == (0, 0), str(sf[:1] + slot[1][-1:]))
    # the size bounds of the slot gate (plane_slot_check.bounds(); review O, O1): one function reads the planner's virtual planes and KiCad's fill
    # an area is read to 0.01 mm2 and the virtual planes come within 0.01 mm2 of KiCad's (planner/README.md, "The virtual planes"): the lines are compared without it
    bfail = lambda lines: sorted(re.sub(r"[0-9.]+ mm2", "A mm2", t) for t in lines if t.startswith("FAIL") and ("vias whose antipads merge" in t or "a row of" in t or "plane slot bounds" in t))
    want = sorted(["FAIL %s slot (134.30..139.00, 152.05..153.15) [SDA1]: 5 vias whose antipads merge into one cut of A mm2, 4.70 mm long (bounds A mm2, 4 mm)" % pl for pl in ("L2", "L4", "L5")]
                  + ["FAIL %s slot row (185.35..186.45, 168.95..176.80) [VSOLAR]: a row of 6 vias in 6 cuts joined through webs under 0.3 mm, 7.85 mm long (bound 6.5 mm), A mm2 of void" % pl
                     for pl in ("L2", "L4", "L5")])
    rowj = os.path.join(work, "planes_viarows.json")
    shutil.copy(now, rowj)
    for name, pts in VIAROWS:
        for x, y in pts:
            dump_with_via(rowj, rowj, name, x, y)
    rc, out, err = planes(sound, now, rowj)
    vfail = [t for t in out.splitlines() if t.startswith("FAIL")]
    case("plane bounds: on the virtual planes five SDA1 vias 0.9 mm apart fail as a slot 4.70 mm long and six VSOLAR vias 1.35 mm apart as a row 7.85 mm long, on L2, L4 and L5, and nothing else fails",
         rc == 1 and len(vfail) == 6 and bfail(vfail) == want, str(vfail[:3]) + (out + err)[-200:])
    off = ("plane_slot_check.py", '        bd = r.get("bounds")\n', "        bd = None\n")
    d = tools(work, "bounds_off", [off])
    rc, out, err = planes(d, now, rowj)
    case("plane bounds: with the size bounds left out of the gate's report the same eleven vias pass every plane gate of the virtual board", rc == 0 and "L5 leg 0 FAIL, L5 pours whole 0 FAIL, plane slots 0 FAIL" in out, (out + err)[-300:])
    fb = os.path.join(work, "plane_viarows.kicad_pcb")
    n = plane_fault(rb, fb, "viarows")
    leg, slot, whole = plane_gates(sound, fb)
    case("plane bounds: on KiCad's fill of the same eleven vias the slot gate prints the same six FAIL lines (places, lengths and counts to the letter), and the other two gates pass",
         n == 11 and slot[0] == 1 and sum(t.startswith("FAIL") for t in slot[1]) == 6 and bfail(slot[1]) == want and (leg[0], whole[0]) == (0, 0), str(bfail(slot[1])[:2] + slot[1][-1:]))
    rc, out, err = run([py, os.path.join(d, "plane_slot_check.py"), fb])
    case("plane bounds: with the size bounds left out of its report the slot gate passes that board", rc == 0 and "plane slot check: 0 failures" in out, (out + err)[-300:])
    nb = [t for t in slot0[1] if t.startswith("plane slot bounds")]
    # run s9a: two more slots on each plane (37 -> 39, 84 -> 86): PROT_DOUT's via (141.25, 167.00) with the standing PACK_LS barrel at (141.93, 165.91), 1.93 mm2, and the vias of
    # PROT_COUT and PROT_DOUT at U31 (146.00, 169.60) and (146.00, 168.75), 1.80 mm2; both under the bounds, no line of another net across them
    # run s9b: four more slots on each plane (39 -> 43, 86 -> 90), all under the bounds, no line of another net across them. L2 and L4: PACK-'s via (173.20, 133.90)
    # with the standing VSOLAR barrel (172.95, 133.00), 1.85 mm2; RX0's (176.00, 150.70) with SCL0's (175.40, 150.10), 1.80 mm2; HS4_G's (178.95, 144.25) with HS2_G's
    # (178.10, 144.25), 1.80 mm2; RX0's (181.00, 134.85) and PACK-'s (182.05, 135.05) with SOL_G2's (181.65, 134.25), 2.69 mm2. L5: the last one (2.69 mm2); RX0's
    # (187.20, 113.75) with a ground barrel (187.84, 114.45), 1.87 mm2; two cuts that no hole holds (the crossing case below: 23 -> 25); and the slot at
    # (174.20..176.55, 148.10..151.25) holds RX0's via (176.00, 150.70) as its fourth barrel, 3.47 mm2 (2.63 before; bound 4). L5 rows 78 -> 77
    # run s10a (plan a4): four more slots on L2 and L4 (43 -> 47) and one more on L5 (90 -> 91), all under the bounds, no line of another net across them. L2 and L4:
    # SW_COM's via (120.55, 166.50) with a +3V3 barrel, 1.78 mm2; ~{MUX_RESET}'s (121.85, 169.55) with a +3V3 barrel, 1.88 mm2; the vias of Net-(IC3-EVI) (124.45, 156.30)
    # and SDA1 (124.55, 157.10) with F4_SDA's barrel, 2.69 mm2; RX1's (163.85, 173.25) with the barrels of Dir_Chrg_In and SCL0, 2.76 mm2 (the last on L5 too). L2 and L4
    # rows 82 -> 83 (~{MUX_RESET}'s via (167.85, 172.85) with two +3V3 barrels, 3.09 mm). Slots that grew on L5: (122.95..125.10, 155.75..159.55) holds the vias of
    # Net-(IC3-EVI) and SDA1 as its third and fourth barrels, 3.67 mm2 and 3.97 mm long (1.93 mm2, 2.39 mm before; bounds 4 and 4); (160.35..162.65, 149.85..152.20)
    # SDA1's new via (160.90, 151.30), 2.93 mm2 (1.95); (166.44..168.40, 170.65..173.40) ~{MUX_RESET}'s via, 2.77 mm2 (1.94). Figures: scratch/s10a/logs/slotlist_*.tsv
    # run s10b (the TP6 link off, ~{EFUSE_FLT} U49.4 to U18.84 laid): the L2 / L4 slot at (123.25..125.10, 156.55..158.30) holds SDA1 and F4_SDA again, 1.89 mm2
    # (2.69); the L5 slot (122.95..125.10, 156.55..159.55) 2.86 mm2 and 3.28 mm (3.67, 3.97); one more L5 slot (91 -> 92), the fault line's via (126.50, 158.30)
    # with a ground barrel, 1.90 mm2. Run s10b unit 3 (plan n2, the 0.15 mm class): ~{CHG_INT}'s via (156.05, 143.15) with SDA0's and a +3V3 barrel, a slot
    # on L2 / L4 of 2.73 mm2 that was a row, and with SDA0's on L5, 1.80 mm2; TX0's via (168.65, 172.80) joins ~{MUX_RESET}'s slot on all three planes
    # (L2 / L4 3.56 mm2 and 3.09 mm, was a row and a slot; L5 3.59 mm2 and 3.41 mm, 2.77 before). L2 / L4 48 slots, 82 rows; L5 93 slots
    # run s10f: L2 / L4 49 slots (50): BM's row across BT13.2 holds two vias 2.6 mm apart, the middle one not drilled
    # run s10c (placement: TP44-46 by the MCU, the UART LEDs under J18, R136 out of the FET strip, C93's ground via off; plan p1, group S10D): L2 / L4 50 slots,
    # 83 rows; L5 94 slots, 77 rows (scratch/s10c/logs/slotlist_*; all under the bounds, no line of another net across them)
    # run s10e (plan r1, group S10E: RX0 U18.69 to J18.6): RX0's via (174.85, 163.70) joins four ground vias' cut on L5, 4.60 mm2 and 3.76 mm, the one slot named
    # for a plan (the owner's exception of 2026-12-10); L5 94 slots, 76 rows, 6 + 3 named; L2 / L4 as before
    # run s11b (plan p2, group S11B: BIAS_BAT with no via, ~{EFUSE_FLT} to U48.6 with 5 vias): no new slot, one more row on each plane, all under the bounds;
    # L2 / L4 49 slots, 84 rows; L5 94 slots, 77 rows
    case("plane bounds: the routed board holds its twelve named items and none over a bound without a name (L2 and L4: 49 slots, 84 rows, 1 + 2 named; L5: 94 slots, 77 rows, 6 + 3 named)",
         len(nb) == 3 and all("49 slots of merged antipads" in t and "; 1 named); 84 rows" in t and t.endswith("; 2 named)") for t in nb[:2]) and "94 slots of merged antipads" in nb[2] and "; 6 named); 77 rows" in nb[2]
         and nb[2].endswith("; 3 named)"), str(nb))
    d = tools(work, "bounds_unnamed", [("plane_slot_check.py", "NAMED = (\n", "NAMED = ()\n_WAS = (\n")])
    rc, out, err = run([py, os.path.join(d, "plane_slot_check.py"), rb])
    case("plane bounds: without its named entries the routed board fails fifteen times (the +3V3 column, the SDA column and the diagonal row on L2 and L4; six slots, RX0's of run s10e "
         "at 4.60 mm2 among them, and three rows on L5)",
         rc == 1 and len(bfail(out.splitlines())) == 15 and "plane slot check: 15 failures" in out
         and "FAIL L5 slot (172.85..176.05, 162.20..165.30) [GND,RX0]: 5 vias whose antipads merge into one cut of 4.60 mm2, 3.76 mm long (bounds 4 mm2, 4 mm)" in out, (out + err)[-300:])
    d = d_loose = tools(work, "bounds_loose", [("plane_slot_check.py", '(("L5",), "slot", (164.45, 140.55), 6.71, 6.56,', '(("L5",), "slot", (164.45, 140.55), 7.21, 6.56,')])
    rc, out, err = run([py, os.path.join(d, "plane_slot_check.py"), rb])
    case("plane bounds: an entry that gives 0.5 mm2 more than its slot holds fails", rc == 1 and "gives 7.21 mm2 and 6.56 mm, more than the board holds (6.71 mm2, 6.55 mm)" in out and "plane slot check: 1 failures" in out, (out + err)[-300:])
    d = d_stale = tools(work, "bounds_stale", [("plane_slot_check.py", "NAMED = (\n", 'NAMED = (\n    (("L2",), "slot", (140.80, 121.00), 2.84, 2.41, "a slot within the bounds"),\n')])
    rc, out, err = run([py, os.path.join(d, "plane_slot_check.py"), rb])
    case("plane bounds: an entry for a slot within the bounds is not needed and fails", rc == 1 and "for the slot at (140.80, 121.00) on L2 is not needed (3 vias whose antipads merge into one cut of 2.83 mm2" in out and "plane slot check: 1 failures" in out, (out + err)[-300:])
    # review P, P1: the bounds read the vias' merged antipads, not the hole they end up in. His three rows passed every plane gate on both readings
    # (since run s11b the third row holds ~{EFUSE_FLT}'s via at (180.60, 177.95) as well: 9 vias on L2 / L4, 11 on L5, 8.73 mm; 8 / 10 vias and 7.85 mm before)
    pwant = sorted(t % pl for pl in ("L2", "L4", "L5") for t in (
        "FAIL %s slot (100.64..107.35, 165.10..166.20) [ILM_F0]: 8 vias whose antipads merge into one cut of A mm2, 6.71 mm long (bounds A mm2, 4 mm)",
        "FAIL %s slot (106.79..138.31, 186.45..187.55) [ILM_F0]: 39 vias whose antipads merge into one cut of A mm2, 31.51 mm long (bounds A mm2, 4 mm)")) + sorted(
        ["FAIL %s slot row (172.45..181.15, 175.60..178.51) [F0_SDA,FACE0_ENABLE,ILM_F0,~{EFUSE_FLT}]: a row of 9 vias in 6 cuts joined through webs under 0.3 mm, 8.73 mm long (bound 6.5 mm), A mm2 of void" % pl
         for pl in ("L2", "L4")] + ["FAIL L5 slot row (172.45..181.15, 174.90..178.51) [F0_SDA,FACE0_ENABLE,GND,ILM_F0,~{EFUSE_FLT}]: a row of 11 vias in 7 cuts joined through webs under 0.3 mm, 8.73 mm long (bound 6.5 mm), A mm2 of void"])
    prowj = os.path.join(work, "planes_prows.json")
    shutil.copy(now, prowj)
    for name, pts in PROWS:
        for x, y in pts:
            dump_with_via(prowj, prowj, name, x, y)
    rc, out, err = planes(sound, now, prowj)
    vfail = [t for t in out.splitlines() if t.startswith("FAIL")]
    case("plane bounds: on the virtual planes review P's 8 vias from the planes' west edge and his 39 vias along y 187.00 fail as slots 6.71 and 31.51 mm long, and his 6 vias beside a "
         "through-hole void as a row 8.73 mm long, on L2, L4 and L5, and nothing else fails", rc == 1 and len(vfail) == 9 and bfail(vfail) == sorted(pwant), str(vfail[:3]) + (out + err)[-200:])
    kfail = [t for t in slot_gate_filled(rb, PROWS) if t.startswith("FAIL")]
    case("plane bounds: on KiCad's fill of the same 53 vias the slot gate prints the same nine FAIL lines", len(kfail) == 9 and bfail(kfail) == sorted(pwant), str(kfail[:3]))
    # review Q, Q1: the crossing rule reads the cuts the bounds read. The pair and line of XE passed both readings (no hole holds their cut)
    xej = os.path.join(work, "planes_xe.json")
    shutil.copy(now, xej)
    for name, pts in XE:
        for x, y in pts:
            dump_with_via(xej, xej, name, x, y)
    with open(xej) as fh:
        xd = json.load(fh)
    xd["tracks"].append(dict(net=next(p["net"] for p in xd["pads"] if p["net"].split("/")[-1] == XE_LINE[0]), layer=XE_LINE[1], w=0.2, x1=XE_LINE[2][0], y1=XE_LINE[2][1], x2=XE_LINE[3][0], y2=XE_LINE[3][1]))
    with open(xej, "w") as fh:
        json.dump(xd, fh)
    rc, out, err = planes(sound, now, xej)
    vfail = [t for t in out.splitlines() if t.startswith("FAIL")]
    vm = re.match(XE_FAIL, vfail[0]) if len(vfail) == 1 else None
    case("plane crossing: on the virtual planes a line of SDA0 on F.Cu between two ILM_F0 vias 1.25 mm apart at the planes' west edge fails the slot gate on L2 (their cut opens to the edge: "
         "no hole holds it), and nothing else fails", rc == 1 and vm is not None and "plane slots 1 FAIL" in out, str(vfail[:2]) + (out + err)[-200:])
    kfail = [t for t in slot_gate_filled(rb, XE, [XE_LINE]) if t.startswith("FAIL")]
    km = re.match(XE_FAIL, kfail[0]) if len(kfail) == 1 else None
    case("plane crossing: on KiCad's fill of the same pair and line the slot gate prints the same one FAIL line (the length of line in the cut within one sample, 0.02 mm)",
         km is not None and vm is not None and abs(float(km.group(1)) - float(vm.group(1))) < 0.021, str(kfail[:2]))
    d = tools(work, "cross_holes", [("plane_slot_check.py", "    extra = open_cuts(ss, cuts)\n", "    extra = []\n")])
    rc, out, err = planes(d, now, xej)
    case("plane crossing: with the crossing rule reading holes alone the same pair and line pass every plane gate of the virtual board (the routed board's named crossing is then not needed)",
         rc == 0 and "L5 leg 0 FAIL, L5 pours whole 0 FAIL, plane slots 0 FAIL" in out and "SDA0" not in "".join(t for t in out.splitlines() if t.startswith("FAIL"))
         and sum(t.startswith("FAIL plane slot crossing: the NAMED_CROSS entry") and "is not needed" in t for t in out.splitlines()) == 1, (out + err)[-300:])
    nx = [t for t in slot0[1] if t.startswith("plane slot crossings")]
    case("plane crossing: the routed board holds one standing line over a cut that no hole holds, named with its measure (F2_SCL on B.Cu, 0.34 mm over the L5 cut at (102.40, 147.50)); "
         "25 such cuts are judged on L5 (23 before run s9b), none on L2 and L4",
         nx == ["plane slot crossings L5: 25 cuts of two or more vias that no hole holds are judged as slots; 1 standing crossings named"], str(nx))
    d = tools(work, "cross_unnamed", [("plane_slot_check.py", "NAMED_CROSS = (\n", "NAMED_CROSS = ()\n_WASX = (\n")])
    rc, out, err = run([py, os.path.join(d, "plane_slot_check.py"), rb])
    case("plane crossing: without its named entry the routed board fails once, by F2_SCL's line",
         rc == 1 and "plane slot check: 1 failures" in out and "FAIL L5 slot (101.55..103.73, 144.93..149.66) [F2_PWR,GND,VSOLAR]: B.Cu F2_SCL 0.20 mm track (102.54,145.69)-(103.60,146.75), "
         "centre line 0.34 mm in the slot (a cut of merged antipads that no hole holds)" in out, (out + err)[-400:])
    d = tools(work, "cross_loose", [("plane_slot_check.py", '("L5", "B.Cu", "F2_SCL", (102.40, 147.50), 0.35,', '("L5", "B.Cu", "F2_SCL", (102.40, 147.50), 0.85,')])
    rc, out, err = run([py, os.path.join(d, "plane_slot_check.py"), rb])
    case("plane crossing: an entry that gives 0.5 mm more than the board holds fails",
         rc == 1 and "plane slot check: 1 failures" in out and "for F2_SCL on B.Cu over the cut at (102.40, 147.50) on L5 gives 0.85 mm, more than the board holds (0.34 mm)" in out, (out + err)[-400:])
    d = tools(work, "cross_tight", [("plane_slot_check.py", '("L5", "B.Cu", "F2_SCL", (102.40, 147.50), 0.35,', '("L5", "B.Cu", "F2_SCL", (102.40, 147.50), 0.30,')])
    rc, out, err = run([py, os.path.join(d, "plane_slot_check.py"), rb])
    case("plane crossing: with a named measure under what the line holds the routed board fails over it",
         rc == 1 and "plane slot check: 1 failures" in out and "centre line 0.34 mm in the slot (a cut of merged antipads that no hole holds), 0.34 mm of the net in all, over its named measure of 0.3 mm" in out, (out + err)[-400:])
    # review P, P3: vcheck.sh counted the plane slot failures by a pattern of its own, which missed "the NAMED entry ... gives ... more than the board
    # holds": the loop took such a link off (planes.py) and route.sh failed such a board, and vcheck.sh printed PASS. It reads planes.py's own count now
    pw = os.path.join(work, "pw")
    os.makedirs(os.path.join(work, "vbase"))
    os.symlink(sound, os.path.join(work, "vbase", "tools"))      # mkblobs.py reads the recipes from tools/ beside the board
    rc, out, err = run(["sh", os.path.join(sound, "planner", "mkbase.sh"), copy_board(rb, os.path.join(work, "vbase", "routed.kicad_pcb"))], PLANNER_WORK=pw)
    based = rc == 0 and "BASEDONE" in out
    with open(os.path.join(pw, "runs", "bare.rep.json"), "w") as fh:
        json.dump({"plan": {}, "relaid": []}, fh)
    vcheck = lambda tdir: run(["sh", os.path.join(tdir, "planner", "vcheck.sh"), "bare"], PLANNER_WORK=pw)
    rc, out, err = vcheck(sound)
    case("vcheck: the routed board with an empty plan is VIRTUAL BOARD PASS, every count 0",
         based and rc == 0 and "\nVIRTUAL BOARD PASS: " in out and "L5 legs under the limit 0, L5 pours not whole 0, plane slot crossings and slots or rows over a bound 0, MCU fan-out 0, via counts over their limit 0\n" in out, (out + err)[-400:])
    rc, out, err = vcheck(d_loose)
    case("vcheck: with a named entry that gives 0.5 mm2 more than its slot holds the verdict is FAIL with one plane slot failure, as in the loop and in route.sh",
         rc == 1 and "\nVIRTUAL BOARD FAIL: " in out and "slots or rows over a bound 1, MCU fan-out 0, via counts over their limit 0\n" in out and "gives 7.21 mm2 and 6.56 mm, more than the board holds" in out, (out + err)[-400:])
    rc, out, err = vcheck(d_stale)
    case("vcheck: an entry that is not needed is printed and left to the emitter (PASS)",
         rc == 0 and "\nVIRTUAL BOARD PASS: " in out and "is not needed (3 vias whose antipads merge" in out, (out + err)[-400:])
    rc, out, err = run(["sh", os.path.join(tools(work, "vcheck_noplanes", files=[("planner/planes.py", "import sys\nsys.exit(3)\n")]), "planner", "vcheck.sh"), "bare"], PLANNER_WORK=pw)
    case("vcheck: when planes.py prints no count the verdict is FAIL (L5 legs unread)", rc == 1 and "\nVIRTUAL BOARD FAIL: " in out and "L5 legs under the limit unread" in out, (out + err)[-400:])
    rc, out, err = run([ppy, "-B", os.path.join(sound, "planner", "planner_test.py")])
    case("planner: its checks and its search pass their own cases (planner_test.py)", rc == 0 and ", 0 failed" in out, (out + err)[-600:])

    if "--keep" in sys.argv:
        print("kept: " + work)
    else:
        shutil.rmtree(work, ignore_errors=True)
    print("gates_test: %d cases, %d failed" % (len(RESULTS), RESULTS.count(False)))
    return 1 if False in RESULTS else 0


if __name__ == "__main__":
    sys.exit(main())
