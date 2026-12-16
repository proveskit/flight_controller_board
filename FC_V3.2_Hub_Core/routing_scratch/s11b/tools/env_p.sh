# env_p.sh: the environment of plan p1 for every later step of the plan (emit, kfill, preflight)
S=$HOME/hub-core-evidence/scratch/s11b; export PLANNER_WORK=$S/pw/p2 PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0 F9_ALONE=1 F9_EXTRA="$(cat $S/pw/p2/f9extra.txt)"; unset HUBCORE_PLANNER_PY
