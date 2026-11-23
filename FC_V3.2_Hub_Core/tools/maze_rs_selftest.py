"""maze_rs_selftest.py: the float primitives of maze_rs against this Python's own (math.hypot, ** 2, round in K).
KiCad python. Exits 1 on any difference: the Rust search may then lay another board."""
import math
import random
import sys
import ctypes

import maze_rs_glue as RS

lib = RS.load()
if lib is None:
    sys.exit("maze_rs is not built: run tools/build_maze_rs.sh")
X0, Y0, R, NX, NY = -1.0, 3.7, 0.025, 4000, 4000
m = RS.Maps(X0, Y0, R, 0.1, NX, NY)
m.pow = RS.LIBM_POW
lib.mz_set_maps(ctypes.byref(m))


def K(x, y):
    i, j = int(round((x - X0) / R)), int(round((y - Y0) / R))
    return j * NX + i if 0 <= i < NX and 0 <= j < NY else -1


random.seed(7)
bad = {"hypot": 0, "sq": 0, "K": 0}
n = 400000
for q in range(n):
    s = 10.0 ** random.randint(-6, 3)
    a, c = random.uniform(-s, s), random.uniform(-s, s)
    if q % 50 == 0:
        a = 0.0
    if q % 77 == 0:
        c = a
    bad["hypot"] += lib.mz_test_hypot(a, c) != math.hypot(a, c)
    bad["sq"] += lib.mz_test_sq(a) != a ** 2
    # cell centres and exact half cells, on and off the map
    x = X0 + random.randint(-40, 4040) * R / 2 + random.choice((0.0, 0.0, 1e-13, -1e-13, random.uniform(-R, R)))
    y = Y0 + random.randint(-40, 4040) * R / 2 + random.choice((0.0, 0.0, 1e-13, -1e-13, random.uniform(-R, R)))
    bad["K"] += lib.mz_test_k(x, y) != K(x, y)
print("maze_rs selftest: %d samples, differences %r" % (n, bad))
sys.exit(1 if any(bad.values()) else 0)
