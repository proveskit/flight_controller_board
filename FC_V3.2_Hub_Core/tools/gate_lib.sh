#!/bin/sh
# gate_lib.sh: sourced by route.sh and rebuild_cardedge.sh once $L (the run's log folder) is set. The rule it holds:
# every gate failure prints a line that starts with FAIL and names the gate and the cause, and every such line is
# counted ($FAILS). A gate that exits non-zero without one gets "FAIL <gate>: exited <rc> without a FAIL line" here
# (build b3 of run s7j: the angle gate failed route.sh and printed none, and nobody saw it for a build).
#   fail TEXT                  print "FAIL TEXT" and count it
#   record LOG                 count the FAIL lines of a log that was printed some other way
#   gate NAME LOG SHOW CMD...  run CMD with stdout to LOG and stderr to LOG.err; print LOG's FAIL lines and the lines
#                              that match the regex SHOW ("." prints all of it, "" the FAIL lines alone), GATE_W
#                              characters of each at most; returns CMD's exit status
FAILS=$L/hubcore_fails.log
: > "$FAILS"
fail() { echo "FAIL $*"; echo "FAIL $*" >> "$FAILS"; }
record() { grep "^FAIL" "$1" >> "$FAILS"; return 0; }
gate() {
    g_name=$1; g_log=$2; g_show=$3; shift 3
    "$@" > "$g_log" 2> "$g_log.err"; g_rc=$?
    grep -E "^FAIL${g_show:+|$g_show}" "$g_log" | cut -c1-${GATE_W:-100000}
    record "$g_log"
    if [ $g_rc != 0 ] && ! grep -q "^FAIL" "$g_log"; then
        g_err=$(grep -v "^ *$" "$g_log.err" | tail -1 | cut -c1-200)
        fail "$g_name: exited $g_rc without a FAIL line ($g_log${g_err:+; last error line: $g_err})"
    fi
    return $g_rc
}
