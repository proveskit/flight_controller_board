"""The schematic readability pass, as one rerunnable pipeline.

    git checkout 98013c5 -- FC_V3.2_Hub_Core/*.kicad_sch     # the pass always starts from the base sheets
    python3 FC_V3.2_Hub_Core/tools/schpass.py FC_V3.2_Hub_Core [--through STAGE]

Stages, in order: notes, scrub, then one layout stage per sheet, then fields.
Close Eeschema first. Prove the result with kv.py netdiff and kv.py erc against 98013c5.

Each stage edits the sheets in place and is not idempotent: rerun the pipeline from the base sheets.
"""
import importlib
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "schpass"))
STAGES = ["notes", "scrub", "watchdog", "load_switches", "eps", "root", "mcu", "battery", "fields"]


def main():
    board = os.path.abspath(sys.argv[1])
    last = sys.argv[sys.argv.index("--through") + 1] if "--through" in sys.argv else STAGES[-1]
    if subprocess.run(["pgrep", "-fl", "eeschema"], capture_output=True).stdout.strip() or \
            any(f.startswith("~") and f.endswith(".lck") for f in os.listdir(board)):
        raise SystemExit("Eeschema is open on this project: close it before scripted edits")
    for stage in STAGES[:STAGES.index(last) + 1]:
        importlib.import_module(stage).run(board)
        print("stage %s done" % stage)


if __name__ == "__main__":
    main()
