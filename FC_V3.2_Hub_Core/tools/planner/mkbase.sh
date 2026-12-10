#!/bin/sh
# mkbase.sh <routed board.kicad_pcb>: everything a plan starts from, read from the board (LoadBoard only, nothing saved), into $PLANNER_WORK:
#   astar.dylib           the search (astar.c)
#   base0/copper.txt      the board's copper hash (tools/board_hash.py): a plan stops when viabar.txt was measured on other copper (viabar.py)
#   base0/now.json        the board dump (dump.py); base0/esc.json the gates' dump (tools/escape_dump.py), the base of the virtual board
#   base0/fan.log         the MCU fan-out gate's table of the base (tools/fanout_report.py): planes.py reads its drawn escapes (run s10b)
#   base0/blobs.json      the plan-laid copper of every recipe net (mkblobs.py: recipes_i2c.I2C and every group of recipes_sw.GROUPS)
#   basef/gate.npz        the static maps with the reason of every shut cell (gridr.py; bars at the gates' reading, cal.py)
#   basef/gate_w.npz      with F9_WIDE set: the same maps for a line of that width (a wider planned net reads these: cal.py, planlib.py)
#   basef/slots.json      the merged-antipad slots of the planes (slots.py)
# About 2 minutes. Run it again after any build that changes copper: a plan holds for the board it was made on.
B=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
. "$(dirname "$0")/env.sh"; cd "$P" || exit 1; W=$PLANNER_WORK
cc -O2 -shared -o "$W/astar.dylib" astar.c || { echo "FAILED: astar.c"; exit 1; }
$KP dump.py "$B" "$W/base0/now.json" > "$W/base0/dump.log" 2>&1 || { echo "FAILED: dump.py"; exit 1; }
$KP "$T/board_hash.py" "$B" 2> /dev/null | awk 'NR == 1 { print $1 }' > "$W/base0/copper.txt"; [ -s "$W/base0/copper.txt" ] || { echo "FAILED: board_hash.py"; exit 1; }
$KP "$T/escape_dump.py" "$B" "$W/base0/esc.json" > "$W/base0/escdump.log" 2>&1 || { echo "FAILED: escape_dump.py"; exit 1; }
$KP "$T/fanout_report.py" "$B" > "$W/base0/fan.log" 2> /dev/null; grep -q "| drawn |" "$W/base0/fan.log" || { echo "FAILED: fanout_report.py"; exit 1; }
$KP mkblobs.py "$B" "$W/base0/now.json" "$W/base0/pre.json" "$W/base0/blobs.json" > "$W/base0/blobs.log" 2>&1 || { echo "FAILED: mkblobs.py"; exit 1; }
rm -f "$W/base0/pre.json"; cp "$W/base0/now.json" "$W/basef/now.json"
export SWQ_NETS="$($V -c "import f9nets; print(','.join(f9nets.ALL))")"
$V gridr.py "$W/basef/now.json" "$W/basef/gate.npz" > "$W/basef/gate.log" 2>&1 || { echo "FAILED: gridr.py"; exit 1; }
# a wider line (F9_WIDE, cal.py) reads static maps made for its width
[ -z "$F9_WIDE" ] || F9_HALFW=$($V -c "import cal; print(max(cal.WIDE.values()) / 2)") $V gridr.py "$W/basef/now.json" "$W/basef/gate_w.npz" > "$W/basef/gate_w.log" 2>&1 || { echo "FAILED: gridr.py (wide)"; exit 1; }
$V slots.py "$W/basef/now.json" "$W/basef/slots.json" > "$W/basef/slots.log" 2>&1 || { echo "FAILED: slots.py"; exit 1; }
tail -1 "$W/base0/dump.log"; head -1 "$W/base0/blobs.log"; $V viabar.py check "$W/base0"; echo BASEDONE
