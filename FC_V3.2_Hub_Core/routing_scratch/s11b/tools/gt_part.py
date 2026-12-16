"""gt_part.py <tools dir> <pre_feeds board> <routed board> <start marker> <end marker>: the cases of gates_test.main() between two source lines, run alone
(KiCad python). The setup main() makes before them is made here: work folder, the sound tools copy, pre.kicad_pcb, routed.kicad_pcb, gap_gate."""
import os, sys, tempfile, textwrap, shutil
T, pre, routed, a, e = sys.argv[1:6]
sys.path.insert(0, T); sys.argv = [sys.argv[0], pre, routed]
import gates_test as G
src = open(os.path.join(T, "gates_test.py")).read().splitlines()
i = next(k for k, l in enumerate(src) if l.strip().startswith(a)); j = next(k for k, l in enumerate(src) if k > i and l.strip().startswith(e))
work = tempfile.mkdtemp(prefix="gt_part_", dir=os.environ.get("GT_PART_TMP"))
ns = dict(vars(G)); ns.update(work=work, py=sys.executable, sound=G.tools(work, "sound"), board=G.copy_board(pre, os.path.join(work, "pre.kicad_pcb")))
G.copy_board(routed, os.path.join(work, "routed.kicad_pcb")); ns["routed_b"] = os.path.join(work, "routed.kicad_pcb"); ns["gap_gate"] = os.path.join(ns["sound"], "hole_gap_check.py")
_case = G.case
def case(name, ok, detail=""):
    _case(name, ok, detail)
    if not ok and os.environ.get("GT_PART_VERBOSE"):
        print("\n".join("    | " + l[:420] for l in detail.splitlines() if l.startswith(("FAIL", "    WALLED", "    named", "escape check"))))
ns["case"] = case
ns.update(br="bus_report.py", rb=os.path.join(work, "routed.kicad_pcb"), w0='"FACE4_ENABLE": (8, 8,', routed=routed, fk="fire_keepout_check.py", lm="late_move_check.py")
exec(compile(textwrap.dedent("\n".join(src[i:j])), "gates_test_part", "exec"), ns)
print("gt_part: %d cases, %d failed" % (len(G.RESULTS), G.RESULTS.count(False))); shutil.rmtree(work)
