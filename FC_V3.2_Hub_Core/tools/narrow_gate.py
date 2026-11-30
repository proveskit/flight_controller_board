"""The NARROW and THIN gate of the net stages (pack, outputs, feeds and the signal stages drops and mcubus): a stage log passes when every NARROW or THIN line in it is an accepted one.

Any python: narrow_gate.py <stage log> [...]      prints each line that is not accepted and each accepted entry its
                                                  stage's log no longer holds; exit 1 when there is one of either
            narrow_gate.py --selftest             the gate held against broken ACCEPTED lists; exit 1 when one passes
A net stage prints NARROW for a load connection it laid below its table width and THIN for a 2 A layer change on fewer
than three vias (maze_net.py). Both are debt a variant must not win by: the three-via rule binds from 1.0 mm up, so a
join laid narrow costs fewer vias and scored better than the board that kept the rule (VSOLAR J41.2 and J42.2 at 0.5 mm).
ACCEPTED lists the lines that are allowed to stand, one tuple each:
    (stage, "NARROW", net, pad, width, reason)      "NARROW VSOLAR J41.2 0.5 mm, ..." in the feeds log is
                                                    ("feeds", "NARROW", "VSOLAR", "J41.2", "0.5", "why it may stand")
    (stage, "THIN", net, place, vias, reason)       "THIN VBUSP changes layer on 2 via(s) at (101.20,96.40)" is
                                                    ("feeds", "THIN", "VBUSP", "(101.20,96.40)", "2", "why it may stand")
A line is accepted when its net, its pad (or place) and its width (or via count) are those of an entry of its stage,
each whole: no entry accepts a line by being the start of it. The list is checked when this file loads (check()): a
missing comma joins two strings or makes the list one entry, and neither is a tuple of six-field tuples any more. An
entry whose line is not in its stage's log is stale and fails the gate.
It is empty: the committed board has no NARROW and no THIN line."""
import re
import sys

ACCEPTED = ()

KINDS = {      # kind -> the line a net stage prints, read as net, pad or place, width or via count
    "NARROW": re.compile(r"NARROW (?P<net>\S.*?) (?P<where>[A-Za-z]+\d+\.\w+) (?P<value>\d+\.\d) mm\b.*"),
    "THIN": re.compile(r"THIN (?P<net>\S.*?) changes layer on (?P<value>\d+) via\(s\) at (?P<where>\(-?\d+\.\d+,-?\d+\.\d+\))"),
}
STAGES = ("pack", "outputs", "feeds", "drops", "mcubus")
_WHERE = {"NARROW": re.compile(r"[A-Za-z]+\d+\.\w+"), "THIN": re.compile(r"\(-?\d+\.\d+,-?\d+\.\d+\)")}
_VALUE = {"NARROW": re.compile(r"\d+\.\d"), "THIN": re.compile(r"\d+")}


def check(accepted):
    """The accepted list as {(stage, kind, net, where, value): reason}; ValueError naming what is wrong with it."""
    if not isinstance(accepted, tuple):
        raise ValueError("ACCEPTED is a %s, not a tuple of entries" % type(accepted).__name__)
    out = {}
    for i, e in enumerate(accepted):
        if not isinstance(e, tuple) or len(e) != 6 or not all(isinstance(f, str) and f and f.strip() == f for f in e):
            raise ValueError("ACCEPTED[%d] is not (stage, kind, net, pad or place, width or vias, reason), six non-empty strings "
                             "(a comma is missing?): %r" % (i, e))
        stage, kind, net, where, value, reason = e
        if stage not in STAGES or kind not in KINDS:
            raise ValueError("ACCEPTED[%d]: %r is not a net stage, or %r is not NARROW or THIN" % (i, stage, kind))
        if not _WHERE[kind].fullmatch(where) or not _VALUE[kind].fullmatch(value):
            raise ValueError("ACCEPTED[%d]: %r, %r is not a pad and a width (J41.2, 0.5) or a place and a via count "
                             "((101.20,96.40), 2)" % (i, where, value))
        if e[:5] in out:
            raise ValueError("ACCEPTED[%d] is there twice: %r" % (i, e[:5]))
        out[e[:5]] = reason
    return out


def judge(text, accepted=None):
    """(NARROW lines, THIN lines, stale entries) of a stage log's text: the lines no entry accepts, and the entries of
    this log's stage whose line it does not hold. A NARROW or THIN line the gate cannot read is not accepted."""
    entries = check(ACCEPTED if accepted is None else accepted)
    stage = re.search(r"^stage (\w+): \d+ connections routed", text, re.M)
    stage = stage.group(1) if stage else None
    out, met = {"NARROW": [], "THIN": []}, set()
    for m in re.finditer(r"^(NARROW|THIN)\b.*$", text, re.M):
        f = KINDS[m.group(1)].fullmatch(m.group())
        k = f and (stage, m.group(1), f.group("net"), f.group("where"), f.group("value"))
        if k in entries:
            met.add(k)
        else:
            out[m.group(1)].append(m.group())
    return out["NARROW"], out["THIN"], [" ".join(k) for k in entries if k[0] == stage and k not in met]


def lines(text):
    """(NARROW lines, THIN lines) of a stage log's text that are not accepted."""
    return judge(text)[:2]


def selftest():
    log = ("stage feeds: 8 connections routed, 0 GND straps, 0 failed, 0 neck-downs: \n"
           "NARROW VSOLAR J41.2 0.5 mm, 1 searches at 1.5 mm, window searched out\n"
           "NARROW Heater Output J4.12 0.4 mm for 1.70 mm then 1.5 mm, no start clears\n"
           "THIN VBUSP changes layer on 2 via(s) at (101.20,96.40)\n")
    a = ("feeds", "NARROW", "VSOLAR", "J41.2", "0.5", "reviewed")
    b = ("feeds", "NARROW", "Heater Output", "J4.12", "0.4", "reviewed")
    c = ("feeds", "THIN", "VBUSP", "(101.20,96.40)", "2", "reviewed")
    bad = []

    def want(name, got, expected):
        if got != expected:
            bad.append("%s: %r, not %r" % (name, got, expected))

    def refused(name, accepted):
        try:
            judge(log, accepted)
        except ValueError:
            return
        bad.append("%s: the list was not refused" % name)

    want("an empty list accepts nothing", [len(x) for x in judge(log, ())], [2, 1, 0])
    want("each line by its own entry", [len(x) for x in judge(log, (a, b, c))], [0, 0, 0])
    want("one entry accepts one line", [len(x) for x in judge(log, (a,))], [1, 1, 0])
    want("another pad of the net", len(judge(log, (("feeds", "NARROW", "VSOLAR", "J41.1", "0.5", "r"), b, c))[0]), 1)
    want("a pad that starts like the entry's", len(judge(log.replace("J41.2", "J41.22"), (a, b, c))[0]), 1)
    want("another width", len(judge(log, (("feeds", "NARROW", "VSOLAR", "J41.2", "0.4", "r"), b, c))[0]), 1)
    want("another via count", len(judge(log, (a, b, ("feeds", "THIN", "VBUSP", "(101.20,96.40)", "1", "r")))[1]), 1)
    want("a stale entry", judge(log, (a, b, c, ("feeds", "NARROW", "VSOLAR", "J42.2", "0.5", "r")))[2], ["feeds NARROW VSOLAR J42.2 0.5"])
    want("an entry of another stage is not stale here", judge(log, (a, b, c, ("pack", "NARROW", "PACK-", "Q3.1", "0.4", "r")))[2], [])
    want("another stage's entry accepts nothing here", len(judge(log, (("pack",) + a[1:], b, c))[0]), 1)
    want("a line the gate cannot read", len(judge(log + "NARROW something else\n", (a, b, c))[0]), 1)
    refused("a comma missing between two fields", (("feeds", "NARROW", "VSOLAR", "J41.2", "0.5" "reviewed"),))
    refused("a single entry without its comma", (a))
    refused("a comma missing between two prefix strings", ("NARROW VSOLAR J41.2 " "NARROW VSOLAR J42.2 "))
    refused("a prefix string as an entry", ("NARROW ",))
    refused("an empty field", (("feeds", "NARROW", "VSOLAR", "J41.2", "0.5", ""),))
    refused("an empty net", (("feeds", "NARROW", "", "J41.2", "0.5", "r"),))
    refused("a pad that is a pattern", (("feeds", "NARROW", "VSOLAR", "J.*", "0.5", "r"),))
    refused("an entry twice", (a, a))
    for b_ in bad:
        print("FAIL narrow_gate selftest: " + b_)
    print("narrow_gate selftest: %s" % ("%d FAILED" % len(bad) if bad else "pass"))
    return 1 if bad else 0


check(ACCEPTED)

if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    bad = []
    for p in sys.argv[1:]:
        with open(p) as f:
            narrow, thin, stale = judge(f.read())
        bad += ["not accepted: " + l[:200] for l in narrow + thin] + ["accepted, but not in %s: %s" % (p, s) for s in stale]
    for l in bad:
        print("FAIL narrow gate: " + l)
    sys.exit(1 if bad else 0)
