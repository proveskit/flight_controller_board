"""Where every footprint stands, to the nanometre, against the placement on record (tiles/placement.tsv).

KiCad python: placement_check.py <board.kicad_pcb> [--write] [--out <file>]

The placement is the same from build to build or the build is not reproducible: the router follows a part that
stands 9 nm off, and the copper differs (J24, 2026-11-28). This compares reference, x, y (nm), rotation and side of
every footprint with the record and names each part that differs, by how much. Exits 1 on any difference, and when
two footprints share a reference (the record holds one row per reference: the second would never be compared).
rebuild_cardedge.sh runs it on the board it leaves (placement only: a late move comes after, in route.sh) and fails
the build; set HUBCORE_PLACEMENT=new there to build a placement that is meant to differ. After such a change write the
record again with --write, next to tiles/board.hash. --out also writes the rows of this board to a file.
"""
import os
import sys

import pcbnew


def rows(board):
    return sorted((f.GetReference(), f.GetPosition().x, f.GetPosition().y, round(f.GetOrientationDegrees(), 3),
                   "back" if f.IsFlipped() else "front") for f in board.GetFootprints())


def text(rs):
    return "".join("%s\t%d\t%d\t%s\t%s\n" % r for r in rs)


def parse(s):
    out = {}
    for line in s.splitlines():
        ref, x, y, deg, side = line.split("\t")
        out[ref] = (int(x), int(y), float(deg), side)
    return out


def main():
    pcb = sys.argv[1]
    record = os.path.join(os.path.dirname(os.path.abspath(pcb)), "tiles", "placement.tsv")
    on_board = rows(pcbnew.LoadBoard(pcb))
    got = text(on_board)
    refs = [r[0] for r in on_board]
    shared = sorted({r for r in refs if refs.count(r) > 1})
    for ref in shared:
        print(f"FAIL placement {ref}: {refs.count(ref)} footprints share the reference")
    if "--out" in sys.argv:
        open(sys.argv[sys.argv.index("--out") + 1], "w").write(got)
    if "--write" in sys.argv:
        if shared:
            print(f"placement check: record not written, {len(shared)} references shared ({record})")
            return 1
        open(record, "w").write(got)
        print(f"placement record written: {len(got.splitlines())} parts ({record})")
        return 0
    if not os.path.exists(record):
        print(f"FAIL placement: no record ({record}); write it with --write")
        print("placement check: no record, nothing compared")
        return 1
    want, have = parse(open(record).read()), parse(got)
    fails = len(shared)
    for ref in sorted(set(want) | set(have)):
        w, h = want.get(ref), have.get(ref)
        if w == h:
            continue
        fails += 1
        if w is None or h is None:
            print(f"FAIL placement {ref}: {'not on the board' if h is None else 'not in the record'}")
        else:
            print(f"FAIL placement {ref}: x {h[0]} y {h[1]} rot {h[2]} {h[3]}, on record x {w[0]} y {w[1]} rot {w[2]} {w[3]}"
                  f" (moved {h[0] - w[0]} nm in x, {h[1] - w[1]} nm in y)")
    print(f"placement check: {len(on_board)} parts against the record, {fails} differ")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
