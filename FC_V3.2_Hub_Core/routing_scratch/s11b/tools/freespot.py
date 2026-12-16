"""freespot.py <now.json> <net> <tx,ty> <R> [n] [w,h]: free F.Cu places for a part of courtyard w x h (default a 1.0 mm test pad, 2 x 2) near (tx, ty):
courtyard clear of every F courtyard, the pad disc + 0.2 mm clear of other nets' F.Cu copper (tracks, pads, vias, F.Cu fill). Nearest first, spaced 1 mm."""
import json, sys, math
from shapely.geometry import Polygon, Point, LineString, box
from shapely.strtree import STRtree
d = json.load(open(sys.argv[1])); net = sys.argv[2]; tx, ty = map(float, sys.argv[3].split(',')); R = float(sys.argv[4]); n = int(sys.argv[5]) if len(sys.argv) > 5 else 8
w, h = map(float, sys.argv[6].split(',')) if len(sys.argv) > 6 else (2.0, 2.0)
sh = lambda s: s.split('/')[-1]
court = [Polygon(c[0]) for f in d['fps'] if f['side'] == 'F.Cu' and not any(sh(p['net']) == net and p['ref'] == f['ref'] for p in d['pads'] if p['ref'].startswith('TP') and p['ref'] == f['ref']) for c in (f.get('court') or [])]
cu = []
for t in d['tracks']:
    if t['layer'] == 'F.Cu' and sh(t['net']) != net: cu.append(LineString([(t['x1'], t['y1']), (t['x2'], t['y2'])]).buffer(t['w'] / 2))
for v in d['vias']:
    if sh(v['net']) != net: cu.append(Point(v['x'], v['y']).buffer(v['d'] / 2))
for p in d['pads']:
    if sh(p['net']) != net and 'F.Cu' in p.get('poly', {}):
        for poly in p['poly']['F.Cu']: cu.append(Polygon(poly[0]))
for z in d['zones']:
    if z['keepout'] or sh(z['net']) == net: continue
    for poly in z.get('fill', {}).get('F.Cu', []): cu.append(Polygon(poly[0], [r for r in poly[1:] if len(r) > 2]))
edge = Polygon(d['edge'][0][0] if isinstance(d['edge'][0][0][0], list) else d['edge'][0]); tc, tu = STRtree(court), STRtree(cu); res = []
k = 0.25; N = int(R / k)
for i in range(-N, N + 1):
    for j in range(-N, N + 1):
        x, y = round(tx + i * k, 2), round(ty + j * k, 2)
        if math.hypot(x - tx, y - ty) > R: continue
        cb = box(x - w / 2, y - h / 2, x + w / 2, y + h / 2)
        if not edge.buffer(-0.5).contains(cb): continue
        if any(court[q].intersects(cb) for q in tc.query(cb)): continue
        pd = Point(x, y).buffer(0.5 + 0.2)
        if any(cu[q].intersects(pd) for q in tu.query(pd)): continue
        res.append((math.hypot(x - tx, y - ty), x, y))
res.sort(); out = []
for r, x, y in res:
    if all(math.hypot(x - a, y - b) >= 1.0 for _, a, b in out): out.append((r, x, y))
    if len(out) >= n: break
for r, x, y in out: print("%.2f,%.2f  %.2f mm" % (x, y, r))
print("free places:", len(res))
