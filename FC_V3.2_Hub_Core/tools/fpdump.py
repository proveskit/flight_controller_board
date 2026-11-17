"""ref<TAB>w<TAB>h<TAB>value<TAB>fpname for every footprint (courtyard bbox, unrotated). KiCad python."""
import sys, pcbnew
b = pcbnew.LoadBoard(sys.argv[1])
for f in sorted(b.GetFootprints(), key=lambda f: f.GetReference()):
    bb = f.GetCourtyard(pcbnew.F_CrtYd).BBox() if f.GetCourtyard(pcbnew.F_CrtYd).OutlineCount() else f.GetBoundingBox(False)
    print(f"{f.GetReference()}\t{pcbnew.ToMM(bb.GetWidth()):.1f}\t{pcbnew.ToMM(bb.GetHeight()):.1f}\t{f.GetValue()[:18]}\t{f.GetFPID().GetLibItemName()}")
