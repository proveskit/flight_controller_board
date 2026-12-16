"""near.py <now.json> x0,y0,x1,y1 [layer]: pads, vias and tracks touching the box, by net (study aid)."""
import json, sys
d = json.load(open(sys.argv[1])); x0, y0, x1, y1 = map(float, sys.argv[2].split(',')); lay = sys.argv[3] if len(sys.argv) > 3 else None
sh = lambda s: s.split('/')[-1]; inb = lambda x, y: x0 <= x <= x1 and y0 <= y <= y1
for p in d['pads']:
    if inb(p['x'], p['y']): print("pad %s.%s %s (%.3f, %.3f) %s" % (p['ref'], p.get('num', p.get('pad')), sh(p['net']), p['x'], p['y'], {k: p[k] for k in p if k in ('w', 'h', 'sx', 'sy', 'layers', 'layer', 'rot', 'shape', 'drill')}))
for v in d['vias']:
    if inb(v['x'], v['y']): print("via %s (%.3f, %.3f) %s" % (sh(v['net']), v['x'], v['y'], {k: v[k] for k in v if k not in ('x', 'y', 'net')}))
for t in d['tracks']:
    if (lay is None or t['layer'] == lay) and (inb(t['x1'], t['y1']) or inb(t['x2'], t['y2'])): print("trk %s %s (%.3f, %.3f)-(%.3f, %.3f) w%.2f" % (t['layer'], sh(t['net']), t['x1'], t['y1'], t['x2'], t['y2'], t['w']))
