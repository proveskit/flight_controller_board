"""Tile shift test of the net stages: does a 0.1 mm move of one tile change which connections complete?

KiCad python: tile_shift_test.py [board after the locked stages] [--cases deploy:x,fsw0:y,...] [--jobs N] [--keep DIR]

route.sh keeps the board as it stood before its first net stage as hubcore_locked.kicad_pcb in its log folder
(HUBCORE_LOGDIR): that file is the default input when HUBCORE_LOGDIR is set, otherwise name the board.
For each case a scratch copy has one tile moved by one router lattice step (0.1 mm) along x or y: the tile's parts,
and every track, via and reference pour that lies wholly inside the box of those parts. Copper that crosses the box
edge stays where it is, so nothing is bent off 45 degrees (it then ends 0.1 mm off its pad or via centre, which still
joins). The plane zones are refilled, the net stages pack, outputs and feeds are routed on the copy, and the result
is compared with the same stages on an unmoved copy ("base"):
  0 failed, 0 THIN, no NARROW line that base does not have, and no angle-gate line that the copy did not have before
  its net stages (the kept copper makes a few; they are counted before and after).
Exit 1 when a case differs. Default cases: deploy, fsw0 (a face e-fuse tile) and watchdog, each along x and along y.

It is run on demand, not from route.sh: every case routes the three net stages (about 15 min of one core; --jobs
cases at a time, 7 by default).
Measured 2026-11-22 on the board with hash d0d1f9a83dc27124 (10-core Mac mini, a full build running beside it):
26 min for the default set. 5 of 6 cases PASS. watchdog +0.1 mm x DIFFERS: one new line, NARROW VSOLAR J41.2 0.5 mm.
The pack stage lays other copper once the watchdog has moved, VSOLAR's run from the north connector J41 to its trunk
then finds no way at 1.5 mm in either direction, and the join is made at the finger's width. Open: that run has one
corridor on this placement, and the search does not know where a path's own vias stand (it finds the same path with
two vias too close again after n_check turns it down).
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
STEP = 0.1
STAGES = ("pack", "outputs", "feeds")
DEFAULT = "deploy:x,deploy:y,fsw0:x,fsw0:y,watchdog:x,watchdog:y"


def shift(src, dst, tile, axis):
    """Copy src to dst with the tile moved one step along axis. Returns (moved parts, moved copper, kept crossings)."""
    import pcbnew
    sys.path.insert(0, HERE)
    import tiles as T
    b = pcbnew.LoadBoard(src)
    mm, MM = pcbnew.ToMM, pcbnew.FromMM
    refs = set(T.members(next(t for t in T.TILES if t["name"] == tile)))
    fps = [f for f in b.GetFootprints() if f.GetReference() in refs]
    x0 = min(mm(f.GetBoundingBox(False).GetLeft()) for f in fps) - 0.3
    y0 = min(mm(f.GetBoundingBox(False).GetTop()) for f in fps) - 0.3
    x1 = max(mm(f.GetBoundingBox(False).GetRight()) for f in fps) + 0.3
    y1 = max(mm(f.GetBoundingBox(False).GetBottom()) for f in fps) + 0.3
    d = pcbnew.VECTOR2I(MM(STEP if axis == "x" else 0.0), MM(STEP if axis == "y" else 0.0))

    def inside(p):
        return x0 <= mm(p.x) <= x1 and y0 <= mm(p.y) <= y1
    moved = kept = 0
    for t in list(b.GetTracks()):
        ends = [t.GetPosition()] if t.GetClass() == "PCB_VIA" else [t.GetStart(), t.GetEnd()]
        if all(inside(p) for p in ends):
            t.Move(d)
            moved += 1
        elif any(inside(p) for p in ends):
            kept += 1
    for z in b.Zones():
        bb = z.GetBoundingBox()
        if z.GetZoneName().startswith("recipe:") and inside(pcbnew.VECTOR2I(bb.GetLeft(), bb.GetTop())) and inside(pcbnew.VECTOR2I(bb.GetRight(), bb.GetBottom())):
            z.Move(d)
            moved += 1
    for f in fps:
        f.Move(d)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(dst)
    return len(fps), moved, kept


def main():
    args = sys.argv[1:]

    def opt(name, default):
        return args[args.index(name) + 1] if name in args else default
    if "--shift" in args:      # worker: one case, in its own process (pcbnew holds one board at a time)
        src, dst, tile, axis = args[args.index("--shift") + 1:args.index("--shift") + 5]
        print("shifted %d parts, %d copper items; %d crossings kept" % shift(src, dst, tile, axis))
        return 0
    logdir = os.environ.get("HUBCORE_LOGDIR")
    board = next((a for a in args if a.endswith(".kicad_pcb")), os.path.join(logdir, "hubcore_locked.kicad_pcb") if logdir else None)
    if not board or not os.path.exists(board):
        print("tile shift test: no board. Name it, or set HUBCORE_LOGDIR to the log folder of the route.sh run that kept it")
        return 2
    cases = [("base", None)] + [tuple(c.split(":")) for c in opt("--cases", DEFAULT).split(",")]
    jobs = int(opt("--jobs", "7"))
    work = opt("--keep", None) or tempfile.mkdtemp(prefix="hubcore_shift_")
    os.makedirs(work, exist_ok=True)
    env = dict(os.environ, PYTHONHASHSEED="0")
    script = {}
    for tile, axis in cases:
        tag = tile if axis is None else f"{tile}_{axis}"
        pcb = os.path.join(work, tag + ".kicad_pcb")
        for ext in (".kicad_pro", ".kicad_dru"):      # the project's rules decide the zone fills
            if os.path.exists(board[:-len(".kicad_pcb")] + ext):
                shutil.copy(board[:-len(".kicad_pcb")] + ext, pcb[:-len(".kicad_pcb")] + ext)
        first = f'cp "{board}" "{pcb}"' if axis is None else f'"{PY}" "{__file__}" --shift "{board}" "{pcb}" {tile} {axis} > "{work}/{tag}.shift.log" 2>/dev/null'
        gate0 = f'"{PY}" "{HERE}/routing_debt.py" "{pcb}" > "{work}/{tag}.gate0.log" 2>/dev/null'
        runs = " ; ".join(f'"{PY}" "{HERE}/maze_route.py" "{pcb}" {s} 2>/dev/null | grep -v "^  connect" > "{work}/{tag}.{s}.log"' for s in STAGES)
        gate1 = f'"{PY}" "{HERE}/routing_debt.py" "{pcb}" > "{work}/{tag}.gate1.log" 2>/dev/null'
        script[tag] = f"{first} && ({gate0} ; {runs} ; {gate1})"
    todo, running = list(script.items()), {}
    while todo or running:
        while todo and len(running) < jobs:
            tag, cmd = todo.pop(0)
            running[tag] = subprocess.Popen(cmd, shell=True, env=env)
        for tag in [t for t, p in running.items() if p.poll() is not None]:
            del running[tag]
        if running:
            next(iter(running.values())).wait()

    def read(tag):
        text = "".join(open(f"{work}/{tag}.{s}.log").read() for s in STAGES if os.path.exists(f"{work}/{tag}.{s}.log"))
        stages = re.findall(r"^stage (\w+): (\d+) connections routed, \d+ GND straps, (\d+) failed", text, re.M)

        def lines(key):
            return sorted(l for l in text.splitlines() if l.startswith(key))

        def acute(name):
            try:
                out = open(f"{work}/{tag}.{name}.log").read().splitlines()
            except FileNotFoundError:
                return set()
            k = next((i for i, l in enumerate(out) if l.startswith("angle gate:")), len(out))
            return set(out[k + 1:])
        return dict(stages=stages, fail=lines("FAIL"), thin=lines("THIN"), narrow={" ".join(l.split()[1:3]) for l in lines("NARROW")},
                    gate=sorted(acute("gate1") - acute("gate0")))
    base = read("base")
    bad = 0
    for tile, axis in cases:
        tag = tile if axis is None else f"{tile}_{axis}"
        r = read(tag)
        new_narrow = sorted(r["narrow"] - base["narrow"])
        ok = len(r["stages"]) == len(STAGES) and not r["fail"] and not r["thin"] and not new_narrow and not r["gate"] and \
            [s[:2] for s in r["stages"]] == [s[:2] for s in base["stages"]]
        bad += not ok
        print(f"{tag}: {'PASS' if ok else 'DIFFERS'}  " + ", ".join(f"{s} {n} routed {f} failed" for s, n, f in r["stages"])
              + f"; THIN {len(r['thin'])}; NARROW {len(r['narrow'])} ({len(new_narrow)} new); new angle-gate lines {len(r['gate'])}")
        for l in r["fail"] + r["thin"] + [f"NARROW (new) {x}" for x in new_narrow] + [f"angle gate (new) {x}" for x in r["gate"]]:
            print("   ", l[:220])
    print(f"tile shift test: {len(cases) - 1} cases of {STEP} mm, {bad} differ from base (logs in {work})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
