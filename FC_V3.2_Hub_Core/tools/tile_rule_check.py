"""Fail the build when a cited datasheet layout rule got worse on the board than in its floor-planned tile.

KiCad python: tile_rule_check.py <board.kicad_pcb> <tiles_dir>
For every tile step that cites a rule (tools/tiles.py `rule=`), the floor plan (tiles/<name>.json) records the
distance from the part's pad on the target's net to the target pin. The same distance is measured on the board.
A rule fails when the board value exceeds the floor-plan value by more than SLACK mm and by more than RATIO.
"Away" rules (keep a part at least d mm from a net) are checked directly on the board.
Review 2 L14: the on-board re-solve of the charger moved L1 from 3.5 mm to 8.0 mm with no check catching it.
"""
import json
import math
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tiles as T  # noqa: E402

SLACK, RATIO = 1.5, 1.5
b = pcbnew.LoadBoard(sys.argv[1])
TD = sys.argv[2]
mm = pcbnew.ToMM
pads = {}
for f in b.GetFootprints():
    for p in f.Pads():
        pads.setdefault(f.GetReference(), []).append((p.GetNumber(), p.GetNetname(), mm(p.GetPosition().x), mm(p.GetPosition().y)))


def pin(target):
    ref, num = target.split(".")
    return next(((net, x, y) for n, net, x, y in pads.get(ref, []) if n == num), None)


def short(net):
    return net.split("/")[-1]


fails, checked = [], 0
for t in T.TILES:
    path = os.path.join(TD, t["name"] + ".json")
    if not os.path.exists(path):
        continue
    plan = {(r["ref"], r["target"]): r["mm"] for r in json.load(open(path)).get("rules", [])}
    for ref, target, opt in t["steps"]:
        tp = pin(target) if target else None
        if opt.get("rule") and tp and (ref, target) in plan:
            d = min((math.hypot(x - tp[1], y - tp[2]) for _, net, x, y in pads.get(ref, []) if net == tp[0]), default=None)
            if d is None:
                continue
            checked += 1
            fp = plan[(ref, target)]
            slack = opt.get("tol", SLACK)   # tiles.py tol=: a rule whose datasheet gives no distance
            if d > fp + slack and d > fp * RATIO:
                fails.append(f"{t['name']}: {ref} -> {target} {d:.2f} mm on the board, {fp:.2f} mm in the floor plan ({opt['rule']})")
        if opt.get("max") and tp:      # an absolute datasheet limit, pad to pin centre
            d = min((math.hypot(x - tp[1], y - tp[2]) for _, net, x, y in pads.get(ref, []) if net == tp[0]), default=None)
            if d is not None:
                checked += 1
                if d > opt["max"]:
                    fails.append(f"{t['name']}: {ref} -> {target} {d:.2f} mm, limit {opt['max']} mm ({opt.get('rule', 'tile limit')})")
        for net, dmin in opt.get("away", []):
            pts = [(x, y) for r, pl in pads.items() if r != ref for _, n, x, y in pl if short(n) == net]
            mine = [(x, y) for _, _, x, y in pads.get(ref, [])]
            if pts and mine:
                checked += 1
                near = min(math.hypot(a - c, bb - dd) for a, bb in mine for c, dd in pts)
                if near < dmin - 0.5:
                    fails.append(f"{t['name']}: {ref} is {near:.2f} mm from {net}, rule keeps it {dmin} mm away")
# run s10c: a part moved after placement (tiles.LATE_MOVE) is held to its own rule (tiles.LATE_RULE), pad on the target's net to the target pin
for ref, (target, lim, why) in T.LATE_RULE.items():
    tp = pin(target)
    d = min((math.hypot(x - tp[1], y - tp[2]) for _, net, x, y in pads.get(ref, []) if net == tp[0]), default=None)
    checked += 1
    if d is None or d > lim:
        fails.append(f"late rule: {ref} -> {target} " + ("no pad on its net" if d is None else f"{d:.2f} mm, limit {lim} mm") + f" ({why})")
# a tile with over= sits over its cell: the anchor's centre lies inside the cell holder's courtyard box (the placer's
# whole-board fallback for a full zone would otherwise move a cell thermometer off its cell without a word)
for t in T.TILES:
    if t.get("over"):
        checked += 1
        fa, fc = b.FindFootprintByReference(t["anchor"]), b.FindFootprintByReference(t["over"])
        bb = fc.GetCourtyard(pcbnew.B_CrtYd if fc.GetLayer() == pcbnew.B_Cu else pcbnew.F_CrtYd).BBox()
        if not bb.Contains(fa.GetPosition()):
            fails.append(f"{t['name']}: {t['anchor']} at ({mm(fa.GetPosition().x):.1f}, {mm(fa.GetPosition().y):.1f}) is not over {t['over']}")
# small vias (0.5 / 0.2 mm) exist only inside the MCU's courtyard: anywhere else a via is at least 0.5 mm with a
# 0.3 mm hole (0.6 / 0.3 is the board default; the charger's switch-node vias are 0.5 / 0.3)
_u18 = b.FindFootprintByReference("U18")
if _u18:
    _cy = _u18.GetCourtyard(pcbnew.F_CrtYd).BBox()
    checked += 1
    _small = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and mm(t.GetDrill()) < 0.3 - 1e-6]
    _out = 0
    for t in _small:
        q = t.GetPosition()
        r = int(t.GetWidth(pcbnew.F_Cu) / 2)
        if not (_cy.GetLeft() + r <= q.x <= _cy.GetRight() - r and _cy.GetTop() + r <= q.y <= _cy.GetBottom() - r):
            _out += 1
            fails.append(f"small via {mm(t.GetWidth(pcbnew.F_Cu)):.2f} / {mm(t.GetDrill()):.2f} mm on {t.GetNetname()} at ({mm(q.x):.2f}, {mm(q.y):.2f}) is outside U18's courtyard")
    print(f"small vias: {len(_small)}, {_out} outside U18's courtyard")
# decoupling loop after routing (Michael rule 4): a capacitor step with gnd= must reach the GND plane within LOOP_VIA
# of its GND pad (a GND via, or a track to the IC's GND pin), once any track touches that capacitor
LOOP_VIA = 1.5
vias = [(mm(t.GetPosition().x), mm(t.GetPosition().y)) for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]
touched = set()          # capacitors whose GND pad already has copper on it (its loop is routed)
gnd_ends = [t.GetStart() for t in b.GetTracks() if t.GetNetname() == "GND"] + [t.GetEnd() for t in b.GetTracks() if t.GetNetname() == "GND"]
for f in b.GetFootprints():
    if any(p.GetNetname() == "GND" and any(p.HitTest(q) for q in gnd_ends) for p in f.Pads()):
        touched.add(f.GetReference())
loops = 0
for t in T.TILES:
    for ref, target, opt in t["steps"]:
        g = opt.get("gnd")
        if not g or ref not in touched or not any(k in opt.get("rule", "").lower() for k in ("capacitor", "ceramic", "bypass", "decoupl", " uf ", "nf")):
            continue
        gp = [(x, y) for n, net, x, y in pads.get(ref, []) if short(net) == "GND"]
        gpin = pin(g)
        if not gp:
            continue
        checked += 1
        loops += 1
        d = min((math.hypot(x - vx, y - vy) for x, y in gp for vx, vy in vias), default=99.0)
        direct = False
        if gpin:        # distance to the copper of the IC's ground pin (its pad box), not to the pad centre: an LQFP pad is 1.6 mm long
            gf = b.FindFootprintByReference(g.split(".")[0])
            bb = next(p for p in gf.Pads() if p.GetNumber() == g.split(".")[1]).GetBoundingBox()
            x0, y0, x1, y1 = mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())
            direct = min(math.hypot(max(x0 - x, 0, x - x1), max(y0 - y, 0, y - y1)) for x, y in gp) <= LOOP_VIA
        if d > LOOP_VIA and not direct:
            fails.append(f"{t['name']}: {ref} GND pad is {d:.2f} mm from the nearest GND via (decoupling loop, limit {LOOP_VIA} mm)")
# ground web under a switching IC (review round 1): antipads of two different non-GND nets under the anchor of a
# "switcher" tile must leave WEB mm of L2/L4 ground between them (antipad = via land + the plane zones' 0.25 mm)
WEB, ANTIPAD = 1.0, 0.25
allvias = [(mm(t.GetPosition().x), mm(t.GetPosition().y), mm(t.GetWidth(pcbnew.F_Cu)) / 2, t.GetNetname())
           for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() != "GND"]
for t in T.TILES:
    if t.get("kind") != "switcher":
        continue
    f = next((f for f in b.GetFootprints() if f.GetReference() == t["anchor"]), None)
    if f is None:
        continue
    bb = f.GetBoundingBox(False)
    under = [v for v in allvias if mm(bb.GetLeft()) <= v[0] <= mm(bb.GetRight()) and mm(bb.GetTop()) <= v[1] <= mm(bb.GetBottom())]
    worst = min((math.hypot(a[0] - c[0], a[1] - c[1]) - a[2] - c[2] - 2 * ANTIPAD for i, a in enumerate(under) for c in under[i + 1:] if a[3] != c[3]),
                default=None)
    if worst is not None:
        checked += 1
        print(f"ground web under {t['anchor']}: {worst:.2f} mm between antipads of different nets")
        if worst < WEB:
            fails.append(f"{t['name']}: {worst:.2f} mm of ground between antipads under {t['anchor']}, limit {WEB} mm")
# exposed-pad thermal vias: at least ep_vias plated holes on the anchor's GND exposed pad (tiles.py ep_vias=)
for t in T.TILES:
    if t.get("ep_vias"):
        f = next((f for f in b.GetFootprints() if f.GetReference() == t["anchor"]), None)
        n = sum(1 for p in f.Pads() if p.GetNetname() == "GND" and p.GetDrillSize().x > 0) if f else 0
        checked += 1
        if n < t["ep_vias"]:
            fails.append(f"{t['name']}: {t['anchor']} exposed pad has {n} thermal vias, the datasheet layout wants {t['ep_vias']} or more")
# cell thermometers keep KEEP_T from the VBUSP e-fuses (tiles.py)
cen = {r: (sum(p[2] for p in pl) / len(pl), sum(p[3] for p in pl) / len(pl)) for r, pl in pads.items()}
for t_ in T.TEMP:
    for h in T.HOT:
        if t_ in cen and h in cen:
            checked += 1
            d = math.hypot(cen[t_][0] - cen[h][0], cen[t_][1] - cen[h][1])
            if d < T.KEEP_T - 0.5:
                fails.append(f"{t_} is {d:.1f} mm from e-fuse {h}, cell thermometers keep {T.KEEP_T} mm (tiles.py)")
# the magnetometer keeps T.MAG_KEEP mm, in plan, from the VBUSP pour on L5 (stage 5 review 3, M2: the bus current under it)
_mag = b.FindFootprintByReference(T.MAG)
if _mag:
    bx = [p.GetBoundingBox() for p in _mag.Pads()]
    mx0, my0, mx1, my1 = mm(min(q.GetLeft() for q in bx)), mm(min(q.GetTop() for q in bx)), mm(max(q.GetRight() for q in bx)), mm(max(q.GetBottom() for q in bx))
    near = None
    for z in b.Zones():
        if z.GetLayer() == pcbnew.In4_Cu and short(z.GetNetname()) == "VBUSP" and z.IsFilled():
            ps = z.GetFilledPolysList(pcbnew.In4_Cu)
            for i in range(ps.OutlineCount()):
                o = ps.Outline(i)
                pts = [(mm(o.CPoint(k).x), mm(o.CPoint(k).y)) for k in range(o.PointCount())]
                for a_, e_ in zip(pts, pts[1:] + pts[:1]):
                    if max(a_[0], e_[0]) < mx0 - 25 or min(a_[0], e_[0]) > mx1 + 25 or max(a_[1], e_[1]) < my0 - 25 or min(a_[1], e_[1]) > my1 + 25:
                        continue
                    n_ = max(1, int(math.dist(a_, e_) / 0.05))
                    for k in range(n_ + 1):
                        x, y = a_[0] + (e_[0] - a_[0]) * k / n_, a_[1] + (e_[1] - a_[1]) * k / n_
                        d = math.hypot(max(mx0 - x, 0, x - mx1), max(my0 - y, 0, y - my1))
                        near = d if near is None else min(near, d)
                if ps.Contains(pcbnew.VECTOR2I(pcbnew.FromMM((mx0 + mx1) / 2), pcbnew.FromMM((my0 + my1) / 2))):
                    near = 0.0
    if near is not None:
        checked += 1
        print(f"magnetometer {T.MAG} to the VBUSP pour on L5: {'%.2f mm' % near if near < 25 else 'over 25 mm'} in plan (keeps {T.MAG_KEEP})")
        if near < T.MAG_KEEP - 0.01:
            fails.append(f"{T.MAG} is {near:.2f} mm in plan from the VBUSP pour on L5, the magnetometer keeps {T.MAG_KEEP} mm (tiles.py MAG_KEEP)")
# fuses (stage 5 review 2, X4): no copper between the two pads of a fuse on its own layer, of any net. A track, via or
# pour under the body is one solder bridge away from by-passing the fuse or joining what it separates.
MM = pcbnew.FromMM
fuses = 0
for f in sorted(b.GetFootprints(), key=lambda f_: f_.GetReference()):
    ref = f.GetReference()
    if not (ref[0] == "F" and ref[1:].isdigit()) or len(f.Pads()) != 2:
        continue
    checked += 1
    fuses += 1
    bx = [p.GetBoundingBox() for p in f.Pads()]
    x0, x1 = sorted((min(q.GetRight() for q in bx), max(q.GetLeft() for q in bx)))
    y0, y1 = max(q.GetTop() for q in bx), min(q.GetBottom() for q in bx)
    if min(q.GetBottom() for q in bx) < max(q.GetTop() for q in bx):          # pads one above the other
        y0, y1 = sorted((min(q.GetBottom() for q in bx), max(q.GetTop() for q in bx)))
        x0, x1 = max(q.GetLeft() for q in bx), min(q.GetRight() for q in bx)
    x0, y0, x1, y1 = mm(x0), mm(y0), mm(x1), mm(y1)
    body = pcbnew.SHAPE_POLY_SET()
    body.NewOutline()
    for q in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        body.Append(MM(q[0]), MM(q[1]))
    under = set()
    for t in b.GetTracks():
        via = t.GetClass() == "PCB_VIA"
        if not via and t.GetLayer() != f.GetLayer():
            continue
        a_, e_ = (mm(t.GetStart().x), mm(t.GetStart().y)), (mm(t.GetEnd().x), mm(t.GetEnd().y))
        r = mm(t.GetWidth(f.GetLayer()) if via else t.GetWidth()) / 2
        n_ = max(1, int(math.dist(a_, e_) / 0.05))
        if any(x0 - r < a_[0] + (e_[0] - a_[0]) * k / n_ < x1 + r and y0 - r < a_[1] + (e_[1] - a_[1]) * k / n_ < y1 + r for k in range(n_ + 1)):
            under.add(f"{'via' if via else 'track'} of {short(t.GetNetname())}")
    for z in b.Zones():
        if not z.GetIsRuleArea() and z.IsOnLayer(f.GetLayer()) and z.IsFilled():
            cut = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(f.GetLayer()))
            cut.BooleanIntersection(body)
            if cut.Area() > 1e6:          # over 0.001 mm2
                under.add(f"pour of {short(z.GetNetname())}")
    if under:
        fails.append(f"fuse {ref}: copper between its pads ({x0:.2f}..{x1:.2f}, {y0:.2f}..{y1:.2f}): {', '.join(sorted(under))}")
print(f"fuse bodies: {fuses} fuses, {sum(1 for x in fails if x.startswith('fuse '))} with copper between their pads")
# high-impedance nodes of a drawn tile (tiles.py hiz=), measured on the board's copper, F.Cu: their pads keep pad_keep
# from the nets named there, their tracks and vias keep track_keep from every other net but GND (the anchor's own pads
# excepted: the package's pitch), and no L3 track of a net foreign to the tile lies under the parts of l3


def _seg_d(a, b, c, d):
    """Distance between segments ab and cd."""
    def pt(p, q, r):
        vx, vy = r[0] - q[0], r[1] - q[1]
        L = vx * vx + vy * vy
        t = 0.0 if L == 0 else max(0.0, min(1.0, ((p[0] - q[0]) * vx + (p[1] - q[1]) * vy) / L))
        return math.hypot(p[0] - q[0] - t * vx, p[1] - q[1] - t * vy)

    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    if side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0:
        return 0.0
    return min(pt(a, c, d), pt(b, c, d), pt(c, a, b), pt(d, a, b))


def _dist(s1, s2):
    """Copper to copper: a shape is (segments, radius, box or None); a box is a filled rectangle."""
    for u_, v_ in ((s1, s2), (s2, s1)):
        if u_[2] and any(u_[2][0] <= q[0] <= u_[2][2] and u_[2][1] <= q[1] <= u_[2][3] for sg in v_[0] for q in sg):
            return 0.0
    return max(0.0, min(_seg_d(a_, b_, c_, d_) for a_, b_ in s1[0] for c_, d_ in s2[0]) - s1[1] - s2[1])


def _rect(x0, y0, x1, y1):
    q = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    return (list(zip(q, q[1:] + q[:1])), 0.0, (x0, y0, x1, y1))


for t in T.TILES:
    hz = t.get("hiz")
    if not hz:
        continue
    mem, anchor = set(T.members(t)), t["anchor"]
    own_nets = {p.GetNetname() for f in b.GetFootprints() if f.GetReference() in mem for p in f.Pads() if p.GetNetname()}
    cu = []          # (net, kind, ref, shape) on F.Cu; a via is on every layer
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNumber() and p.IsOnLayer(pcbnew.F_Cu):
                q = p.GetBoundingBox()
                cu.append((short(p.GetNetname()), "pad", f.GetReference(), _rect(mm(q.GetLeft()), mm(q.GetTop()), mm(q.GetRight()), mm(q.GetBottom()))))
    l3 = []
    for k in b.GetTracks():
        if k.GetClass() == "PCB_VIA":
            q = (mm(k.GetPosition().x), mm(k.GetPosition().y))
            cu.append((short(k.GetNetname()), "via", "", ([(q, q)], mm(k.GetWidth(pcbnew.F_Cu)) / 2, None)))
        else:
            sg = ((mm(k.GetStart().x), mm(k.GetStart().y)), (mm(k.GetEnd().x), mm(k.GetEnd().y)))
            if k.GetLayer() == pcbnew.F_Cu:
                cu.append((short(k.GetNetname()), "track", "", ([sg], mm(k.GetWidth()) / 2, None)))
            elif k.GetLayer() == pcbnew.In2_Cu:
                l3.append((k.GetNetname(), sg, mm(k.GetWidth()) / 2))
    for z in b.Zones():
        if not z.GetIsRuleArea() and z.IsOnLayer(pcbnew.F_Cu) and z.IsFilled() and short(z.GetNetname()) in hz["pad_keep"]:
            ps = z.GetFilledPolysList(pcbnew.F_Cu)
            for i in range(ps.OutlineCount()):
                o = ps.Outline(i)
                q = [(mm(o.CPoint(k).x), mm(o.CPoint(k).y)) for k in range(o.PointCount())]
                cu.append((short(z.GetNetname()), "pour", "", (list(zip(q, q[1:] + q[:1])), 0.0, None)))
    hi = [c for c in cu if c[0] in hz["nets"]]
    worst = {}       # what -> (mm, text)
    for n1, k1, r1, s1 in hi:
        for n2, k2, r2, s2 in cu:
            if n2 == n1 or n2 == "GND" or (k1 == "pad" and k2 == "pad" and r1 == r2):
                continue
            if k1 == "pad" and r1 in mem and n2 in hz["pad_keep"]:
                key, need = f"pads to {n2}", hz["pad_keep"][n2]
            elif k1 != "pad" and not (k2 == "pad" and r2 == anchor):
                key, need = "tracks to other nets", hz["track_keep"]
            elif k1 != "pad":
                key, need = f"tracks to {anchor}'s own pads", 0.2
            else:
                continue
            xs1, xs2 = [q[0] for sg in s1[0] for q in sg], [q[0] for sg in s2[0] for q in sg]
            ys1, ys2 = [q[1] for sg in s1[0] for q in sg], [q[1] for sg in s2[0] for q in sg]
            if min(xs2) - max(xs1) > 3 or min(xs1) - max(xs2) > 3 or min(ys2) - max(ys1) > 3 or min(ys1) - max(ys2) > 3:
                continue
            d = _dist(s1, s2)
            if key not in worst or d < worst[key][0]:
                worst[key] = (d, need, f"{n1} {k1} {r1} to {n2} {k2} {r2}".replace("  ", " "))
    for key, (d, need, what) in sorted(worst.items()):
        checked += 1
        if d < need - 0.005:
            fails.append(f"{t['name']}: high-impedance {key}: {d:.3f} mm ({what}), keeps {need} mm")
    boxes = []
    for r in hz["l3"]:
        q = b.FindFootprintByReference(r).GetCourtyard(pcbnew.F_CrtYd).BBox()
        g = hz["l3_grow"]
        boxes.append((mm(q.GetLeft()) - g, mm(q.GetTop()) - g, mm(q.GetRight()) + g, mm(q.GetBottom()) + g))
    under = {}
    for n, sg, r in l3:
        k = max(1, int(math.dist(*sg) / 0.05))
        if any(x0 <= sg[0][0] + (sg[1][0] - sg[0][0]) * i / k <= x1 and y0 <= sg[0][1] + (sg[1][1] - sg[0][1]) * i / k <= y1 for i in range(k + 1) for x0, y0, x1, y1 in boxes):
            under[n] = under.get(n, 0) + 1
    foreign = sorted(short(n) for n in under if n not in own_nets)
    checked += 1
    if foreign:
        fails.append(f"{t['name']}: L3 tracks of {', '.join(foreign)} under the high-impedance nodes (tiles.py hiz l3)")
    print(f"high-impedance nodes of {t['name']}: " + "; ".join(f"{k} {v[0]:.2f} mm (keeps {v[1]})" for k, v in sorted(worst.items()))
          + f"; on L3 under them: {', '.join(sorted(short(n) for n in under if n in own_nets)) or 'nothing'} of the tile, {len(foreign)} foreign nets")
for line in fails:
    print("FAIL rule", line)
print(f"tile rule check: {checked} rules ({loops} decoupling loops), {len(fails)} failures")
sys.exit(1 if fails else 0)
