"""netcu.py <now.json> <x0,y0,x1,y1> [net,net]: the copper of each net inside a box: mm by layer and width, vias (with places), for the study's rip counts."""
import json, sys, math, collections
d = json.load(open(sys.argv[1])); x0, y0, x1, y1 = map(float, sys.argv[2].split(',')); only = set(sys.argv[3].split(',')) if len(sys.argv) > 3 else None
sh = lambda n: n.split('/')[-1]; inb = lambda x, y: x0 <= x <= x1 and y0 <= y <= y1
T = collections.defaultdict(lambda: collections.Counter()); Vs = collections.defaultdict(list)
for t in d['tracks']:
    if inb((t['x1'] + t['x2']) / 2, (t['y1'] + t['y2']) / 2): T[sh(t['net'])][(t['layer'], t['w'])] += math.hypot(t['x2'] - t['x1'], t['y2'] - t['y1'])
for v in d['vias']:
    if inb(v['x'], v['y']): Vs[sh(v['net'])].append((round(v['x'], 2), round(v['y'], 2)))
for n in sorted(set(T) | set(Vs)):
    if only and n not in only: continue
    print('%-22s %s | vias %d %s' % (n, '; '.join('%s w%.2f %.1f mm' % (L, w, mm) for (L, w), mm in sorted(T[n].items())), len(Vs[n]), Vs[n][:14]))
