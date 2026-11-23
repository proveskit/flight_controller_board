"""Router variants: a named, recorded change of the net stages' inputs (variants.sh runs several side by side).

Any python: variant.py canon <spec> [scope]     the spec with every knob's stage written out, knobs in a fixed order
            variant.py stage <spec> <stage>     the part of the spec that decides this stage's result (stage cache key)
            variant.py shift <spec>             "tile axis" when the spec moves a tile, else nothing
            variant.py label <spec>             the spec as a directory name
The name of a variant IS its spec, so the name alone rebuilds its board:  MAZE_VARIANT=<spec> sh route.sh ...
No spec, or "default", changes nothing. A spec is knobs joined by "+"; a knob is name[.stage]=value. With a stage
(pack, outputs, feeds) the knob binds that net stage only, without one it binds all three.
  order=reverse | rotN | longest | shortest   the stage table's net order: reversed, rotated left by N, or by the
                                              length of each net's ratsnest (minimum spanning tree of its pads)
  via=1.6     VIA_COST        turn=0.05   TURN        hw=1.1      N_HW, the weight on the distance still to go
  nodes=120000   N_NODES, the search budget           lcost=1.0:1.15:2.5   cost per mm on F.Cu, L3 and B.Cu
  shift=TILE:x | TILE:y     one tile moved one lattice step (0.1 mm) before the first net stage (tile_shift_test.py)
Only the net stages read a variant: the locked stages (power, mcu, radio, sensors) and their cache entries stay as
they are. SHADOW is not a knob: the net stages' search does not use it.
"""
import math
import re
import sys

NET_STAGES = ("pack", "outputs", "feeds")
_NUM = {"via": float, "turn": float, "hw": float, "nodes": int}


def _value(knob, text):
    """The knob's value as the router takes it; ValueError when the text is not one."""
    if knob in _NUM:
        v = _NUM[knob](text)
        if not math.isfinite(v) or v <= 0:      # nan passes "<= 0" and stops the Rust search with a panic
            raise ValueError
        return v
    if knob == "lcost":
        v = [float(x) for x in text.split(":")]
        if len(v) != 3 or not all(math.isfinite(x) and x > 0 for x in v):
            raise ValueError
        return v
    if knob == "order":
        if not re.fullmatch(r"reverse|longest|shortest|rot[1-9]\d*", text):
            raise ValueError
        return text
    if knob == "shift":
        if not re.fullmatch(r"\w+:[xy]", text):
            raise ValueError
        return tuple(text.split(":"))
    raise ValueError


def parse(spec, scope=None):
    """spec -> {(knob, stage): text}, a knob without a stage written out for scope (a net stage) or for all three."""
    out = {}
    if spec in ("", "default"):
        return out
    for part in spec.split("+"):
        m = re.fullmatch(r"([a-z]+)(?:\.([a-z]+))?=(.+)", part)
        if not m:
            sys.exit("variant: cannot read %r in %r" % (part, spec))
        knob, stage, text = m.groups()
        try:
            _value(knob, text)
        except ValueError:
            sys.exit("variant: %r is not a knob and value (see variant.py)" % part)
        if knob == "shift":
            stages = [None] if stage is None else sys.exit("variant: shift takes no stage")
        elif stage is None:
            stages = [scope] if scope else NET_STAGES
        elif stage in NET_STAGES:
            stages = [stage]
        else:
            sys.exit("variant: %r is not a net stage" % stage)
        for s in stages:
            if (knob, s) in out:
                sys.exit("variant: %s set twice for %s in %r" % (knob, s or "the board", spec))
            out[knob, s] = text
    return out


def canon(spec, scope=None):
    knobs = parse(spec, scope)
    for k in {k for k, s in knobs if s}:      # the same value on all three stages is written once, without a stage
        if len({knobs.get((k, s)) for s in NET_STAGES}) == 1:
            knobs[k, None] = knobs[k, NET_STAGES[0]]
            for s in NET_STAGES:
                del knobs[k, s]
    return "+".join("%s%s=%s" % (k, "." + s if s else "", knobs[k, s]) for k, s in sorted(knobs, key=lambda t: (t[0], t[1] or ""))) or "default"


def for_stage(spec, stage):
    """The knobs that bind this net stage: {knob: value}."""
    return {k: _value(k, t) for (k, s), t in parse(spec).items() if s == stage}


def stage_key(spec, stage):
    return "+".join("%s=%s" % (k, t) for (k, s), t in sorted(parse(spec).items(), key=lambda kv: kv[0][0]) if s == stage)


def shift(spec):
    return next((_value(k, t) for (k, s), t in parse(spec).items() if k == "shift"), None)


def label(spec):
    return re.sub(r"[^A-Za-z0-9.]+", "_", canon(spec)).strip("_")


def ratsnest(points):
    """Length of the minimum spanning tree of the points."""
    if len(points) < 2:
        return 0.0
    left, total = set(range(1, len(points))), 0.0
    best = {i: math.dist(points[0], points[i]) for i in left}
    while left:
        i = min(left, key=lambda k: (best[k], k))
        total += best[i]
        left.remove(i)
        for j in left:
            best[j] = min(best[j], math.dist(points[i], points[j]))
    return total


def reorder(table, how, pads):
    """The stage table {net: width} in the order the variant names. pads: net -> [(x, y)] for the ratsnest orders."""
    names = list(table)
    if how == "reverse":
        names.reverse()
    elif how.startswith("rot"):
        k = int(how[3:]) % len(names)
        names = names[k:] + names[:k]
    else:
        sign = -1.0 if how == "longest" else 1.0
        names.sort(key=lambda n: (sign * round(ratsnest(sorted(pads.get(n, []))), 3), table and list(table).index(n)))
    return {n: table[n] for n in names}


if __name__ == "__main__":
    cmd, spec = (sys.argv[1:3] + ["", ""])[:2]
    if cmd == "canon":
        print(canon(spec, sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] != "full" else None))
    elif cmd == "stage":
        print(stage_key(spec, sys.argv[3]))
    elif cmd == "shift":
        print(" ".join(shift(spec) or ()))
    elif cmd == "label":
        print(label(spec))
    else:
        sys.exit(__doc__)
