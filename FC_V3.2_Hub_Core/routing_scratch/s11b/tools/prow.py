import sys
sys.path.insert(0, sys.argv[1]); import gates_test as G
for t in G.slot_gate_filled(sys.argv[2], G.PROWS):
    if t.startswith("FAIL"): print(t[:300])
