# env.sh: sourced by the planner's scripts. PLANNER_WORK = the work folder (dumps, maps, runs, virtual boards): never inside the repository.
# HUBCORE_PLANNER_PY names a python with numpy, scipy and shapely (the planner); HUBCORE_SHAPELY_PY one with shapely (the gates, as escape_gate.sh).
P=$(cd "$(dirname "$0")" && pwd); T=$(dirname "$P")
: "${PLANNER_WORK:?set PLANNER_WORK to a work folder outside the repository}"
export PLANNER_WORK
V=${HUBCORE_PLANNER_PY:-$HOME/GitHut/router-bakeoff/.venv/bin/python3}
SP=${HUBCORE_SHAPELY_PY:-$HOME/hub-core-evidence/routing/stage5/review2/venv/bin/python3}
KP=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
export PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 SWQ_OWNPADS=58 SWQ_VIAR=0.3
mkdir -p "$PLANNER_WORK/runs" "$PLANNER_WORK/vb" "$PLANNER_WORK/base0" "$PLANNER_WORK/basef"
