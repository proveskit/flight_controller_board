"""split_net.py <tools dir>: move the net stages' block of maze_route.py into maze_net.py (rerunnable on any maze_route.py
that still holds the block: from its header line to the MAZE_MAP debug line)."""
import os
import sys

d = sys.argv[1]
p = os.path.join(d, "maze_route.py")
lines = open(p).read().split("\n")
a = next(i for i, l in enumerate(lines) if l.startswith("# --- net stages (STAGE in STAGE_NETS)"))
b = next(i for i, l in enumerate(lines) if l.startswith('if os.environ.get("MAZE_MAP")'))
head = '''"""The net stages of maze_route.py (STAGE_NETS: pack, outputs, feeds and the
signal stages drops and mcubus): executed inside maze_route.py's own namespace, and only
when the stage is a net stage. The tile stages (power, mcu, radio, sensors) never read this file, so a change
here leaves their results, and their stage cache entries (stage_cache.py), as they are. Not a module: do not import it."""
# flake8: noqa: F821
'''
stub = '''# --- net stages (STAGE in STAGE_NETS): maze_net.py, run here in this namespace ------------------------------------
# A tile stage never reads that file: what it lists at the end is empty for it.
pour_bad, early, on_board, thin_changes, narrows = [], [], [], [], []
if STAGE in STAGE_NETS:
    _net = os.path.join(os.path.dirname(os.path.abspath(__file__)), "maze_net.py")
    with open(_net, encoding="utf-8") as _f:
        exec(compile(_f.read(), _net, "exec"))'''
open(os.path.join(d, "maze_net.py"), "w").write(head + "\n".join(lines[a:b]) + "\n")
open(p, "w").write("\n".join(lines[:a] + [stub] + lines[b:]))
print("moved lines %d to %d" % (a + 1, b))
