"""The DRC gate of route.sh and variants_score.py: a board passes when its DRC report holds no error beyond the waived ones.

Any python: drc_gate.py <drc.json>      the report of `kicad-cli pcb drc --severity-all --all-track-errors --format json`;
                                        prints the count by type; exit 1 on an error beyond WAIVED, or on a copper
                                        check that did not run as an error
WAIVED is the whole allowance, by type and count: a type not in it may have no error, a type in it no more than its
count. COPPER are the checks that say a track stands too near other copper, a hole or the edge, or on another net.
Each must be an error in the project's rule severities: one set to warning or ignore would pass any board, so a
violation of these types at any severity fails, and so does a report that lists one as ignored."""
import collections
import json
import sys

WAIVED = {"pth_inside_courtyard": 66}      # through-hole pads inside a courtyard: the cradle and the card edge, the same on every variant
COPPER = ("clearance", "hole_clearance", "shorting_items", "tracks_crossing", "copper_edge_clearance")


def errors(text):
    """Count by type of what the gate reads in a DRC report's text: errors of any type, and COPPER violations of any severity."""
    report = json.loads(text)
    ignored = [c["key"] for c in report.get("ignored_checks", []) if c["key"] in COPPER]
    if ignored:
        raise ValueError("the project ignores %s: the DRC report says nothing of it" % ", ".join(ignored))
    if "error" not in report.get("included_severities", ["error"]):
        raise ValueError("the DRC report was made without errors")
    return collections.Counter(v["type"] for v in report.get("violations", []) if v.get("severity") == "error" or v["type"] in COPPER)


def beyond(counts):
    """{type: count over the waived allowance}, empty when the board passes."""
    return {t: n - WAIVED.get(t, 0) for t, n in sorted(counts.items()) if n > WAIVED.get(t, 0)}


if __name__ == "__main__":
    try:
        with open(sys.argv[1]) as f:
            counts = errors(f.read())
    except (OSError, ValueError, KeyError) as e:
        sys.exit("DRC gate: FAIL, no usable report: %s" % e)
    over = beyond(counts)
    print("DRC gate: %s; errors by type: %s" % ("FAIL, %s beyond the waived" % ", ".join("%d %s" % (n, t) for t, n in over.items()) if over else "pass",
                                               ", ".join("%s %d (waived %d)" % (t, n, WAIVED.get(t, 0)) for t, n in sorted(counts.items())) or "none"))
    sys.exit(1 if over else 0)
