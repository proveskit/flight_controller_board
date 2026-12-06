# env.sh: sourced by the planner's scripts. PLANNER_WORK = the work folder (dumps, maps, runs, virtual boards): never inside the repository.
# HUBCORE_PLANNER_PY names a python with numpy, scipy and shapely (the planner); HUBCORE_SHAPELY_PY one with shapely (the gates, as escape_gate.sh).
# One rule for both: the variable when it is set, else the venv of the stage 5 review, ~/hub-core-evidence/routing/stage5/review2/venv (it holds all
# three). A planner python that is not there, or that lacks one of the three (review P, P7: /usr/bin/python3 passed and the plan died in a traceback),
# stops the script with one line.
P=$(cd "$(dirname "$0")" && pwd); T=$(dirname "$P")
: "${PLANNER_WORK:?set PLANNER_WORK to a work folder outside the repository}"
export PLANNER_WORK
VENV=$HOME/hub-core-evidence/routing/stage5/review2/venv/bin/python3
V=${HUBCORE_PLANNER_PY:-$VENV}
SP=${HUBCORE_SHAPELY_PY:-$VENV}
[ -x "$V" ] || { echo "FAIL planner python: no python at $V (set HUBCORE_PLANNER_PY to one with numpy, scipy and shapely)"; exit 1; }
"$V" -c "import numpy, scipy, shapely" 2> /dev/null || { echo "FAIL planner python: $V cannot import numpy, scipy and shapely (set HUBCORE_PLANNER_PY to a python that holds all three)"; exit 1; }
[ "$SP" = "$V" ] || "$SP" -c "import shapely" 2> /dev/null || { echo "FAIL planner python: $SP cannot import shapely (HUBCORE_SHAPELY_PY: the python of the gates)"; exit 1; }
KP=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
export PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 SWQ_OWNPADS=58 SWQ_VIAR=0.3
mkdir -p "$PLANNER_WORK/runs" "$PLANNER_WORK/vb" "$PLANNER_WORK/base0" "$PLANNER_WORK/basef"
