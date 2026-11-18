"""U6 (TPS4H160A) channel 2 has no load since the aux-deploy connector was removed, and IN2 is tied to GND,
so OUT2 (pins 25/26) never switches. Drop its stale DEPLOY1_AUX label and the wire run to it and mark the pin
no-connect: the TPS4H160 datasheet leaves an unused OUTx open. Idempotent. Usage: u6_out2_nc.py <board_dir>"""
import re
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, at_of, no_connect, unq  # noqa: E402

P = f"{sys.argv[1]}/load_switches.kicad_sch"
sh = Sheet(P)
lab = [n for n in sh.items("global_label") + sh.items("label") if unq(n[1]) == "DEPLOY1_AUX"]
if not lab:
    print("already applied")
    sys.exit(0)
PIN = (325.12, 92.71)  # U6 pins 25/26 (stacked), from tools/attach.py
lx, ly, _ = at_of(lab[0])
R = lambda x, y: (round(x, 3), round(y, 3))  # noqa: E731
wires = [(w, [R(float(a), float(b)) for a, b in re.findall(r"\(xy ([\d.\-]+) ([\d.\-]+)\)", sh.src(w))]) for w in sh.items("wire")]
# walk from the label to the pin along single wires
cur, run = R(lx, ly), []
while cur != R(*PIN):
    nxt = [(w, pts) for w, pts in wires if cur in pts and w not in [r[0] for r in run]]
    if len(nxt) != 1:
        raise SystemExit(f"ambiguous run at {cur}")
    w, pts = nxt[0]
    run.append((w, pts))
    cur = pts[1] if pts[0] == cur else pts[0]
for w, _ in run:
    sh.delete(w)
sh.delete(lab[0])
sh.append_top(no_connect(*PIN))
sh.commit()
print(f"removed DEPLOY1_AUX label and {len(run)} wire(s); no-connect on U6 OUT2")
