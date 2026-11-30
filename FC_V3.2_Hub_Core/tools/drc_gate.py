"""The DRC gate of route.sh and variants_score.py: a board passes when KiCad's own DRC report holds no error that is not excluded.

Any python: drc_gate.py <drc.json>      the report of `kicad-cli pcb drc --severity-all --all-track-errors --format json`,
                                        made with the board's own project file beside it; prints the counts by type;
                                        exit 1 on any failure
There is no allowance by count. A violation passes only when KiCad itself marks it excluded, by an exclusion of the
project file that travels with the board, and only a type in EXCLUDABLE may be excluded: cradle_exclusions.py writes
those by rule, each with its reason. So the gate reads what the owner sees when he opens the board in KiCad.
Failures, by type: an error that is not excluded; an excluded violation of a type outside EXCLUDABLE; a COPPER
violation at any severity, excluded or not. COPPER are the checks that say a track stands too near other copper, a hole
or the edge, or on another net. Each must be an error in the project's rule severities: one set to warning or ignore
would pass any board, so a report that lists one as ignored fails too.
Unconnected items are in a section of their own in the report and are not read here: routing_debt.py and the bus gates
own the open connections."""
import collections
import json
import sys

EXCLUDABLE = ("pth_inside_courtyard", "npth_inside_courtyard")      # through-hole pads inside a courtyard: the cell cradle (cradle_exclusions.py)
COPPER = ("clearance", "hole_clearance", "shorting_items", "tracks_crossing", "copper_edge_clearance")


def read(text):
    """(failures by type, excluded by type, unconnected items) of a DRC report's text."""
    report = json.loads(text)
    ignored = [c["key"] for c in report.get("ignored_checks", []) if c["key"] in COPPER]
    if ignored:
        raise ValueError("the project ignores %s: the DRC report says nothing of it" % ", ".join(ignored))
    if "error" not in report.get("included_severities", ["error"]):
        raise ValueError("the DRC report was made without errors")
    fails, excluded = collections.Counter(), collections.Counter()
    for v in report.get("violations", []):
        t = v["type"]
        if v.get("excluded") and t in EXCLUDABLE:
            excluded[t] += 1
        elif v.get("excluded"):
            fails[t + " (excluded, and only %s may be)" % " / ".join(EXCLUDABLE)] += 1
        elif v.get("severity") == "error" or t in COPPER:
            fails[t] += 1
    return fails, excluded, len(report.get("unconnected_items", []))


def errors(text):
    """The failures by type alone (variants_score.py)."""
    return read(text)[0]


if __name__ == "__main__":
    try:
        with open(sys.argv[1]) as f:
            fails, excluded, unconnected = read(f.read())
    except (OSError, ValueError, KeyError) as e:
        print("FAIL DRC gate: no usable report: %s" % e)
        sys.exit(1)
    by_type = lambda c: ", ".join("%s %d" % (t, n) for t, n in sorted(c.items())) or "none"      # noqa: E731
    if fails:
        print("FAIL DRC gate: %d errors not excluded: %s" % (sum(fails.values()), by_type(fails)))
    print("DRC gate: %s; errors not excluded: %s; excluded by the project file: %s; unconnected items %d (not read here)"
          % ("FAIL, %d not excluded" % sum(fails.values()) if fails else "pass, 0 not excluded", by_type(fails), by_type(excluded), unconnected))
    sys.exit(1 if fails else 0)
