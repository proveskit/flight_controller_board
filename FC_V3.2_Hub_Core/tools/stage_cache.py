"""Cache of routed stages: a stage whose inputs are all unchanged gets the board it produced last time (route.sh).

KiCad python: stage_cache.py key <board.kicad_pcb> <stage>             prints the key of this stage on this board
              stage_cache.py restore <board.kicad_pcb> <key> <log>     exit 0: board, project file and stage log put back
              stage_cache.py store <board.kicad_pcb> <key> <log>       keep the routed board, project file and stage log
The cache lives in $HUBCORE_STAGE_CACHE (default $HUBCORE_RUN_DIR/stage_cache, /tmp/stage_cache without a run
directory). HUBCORE_STAGE_CACHE=off: no cache.

The key is a hash of everything the stage's result depends on:
  - the stage name
  - the board the stage starts from, as board_key.py reads it (the whole file but uuids and top-level order)
  - the project file (uuids and the order of the DRC exclusions taken out) and the rules file beside the board
  - what `maze_route.py --inputs <stage>` lists: the router's sources as this stage loads them, the Rust library for
    the net stages, the KiCad and python versions, and the MAZE_*, TILE_ORDER and PYTHONHASHSEED settings
A hit is only taken when the kept files still have the hashes written at store time. An entry is written to a
temporary directory and renamed, so a build that is stopped half way leaves no entry. The newest KEEP entries stay."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

import board_key

KEEP = 60
FORMAT = "stage-cache 1"
_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
HERE = os.path.dirname(os.path.abspath(__file__))


def root():
    d = os.environ.get("HUBCORE_STAGE_CACHE") or os.path.join(os.environ.get("HUBCORE_RUN_DIR", "/tmp"), "stage_cache")
    return None if d == "off" else d


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def beside(board, ext):
    return board[:-len("kicad_pcb")] + ext


def pro_key(pro):
    """Hash of the project file without what changes from build to build of the same board: the uuids, and the order of
    the DRC exclusions (cradle_exclusions.py writes them in the order of a DRC report, KiCad sorts them on save)."""
    with open(pro, encoding="utf-8") as f:
        cfg = json.load(f)
    design = cfg.get("board", {}).get("design_settings", {})
    if isinstance(design.get("drc_exclusions"), list):
        design["drc_exclusions"] = sorted(_UUID.sub("", json.dumps(e)) for e in design["drc_exclusions"])
    return hashlib.sha256(_UUID.sub("", json.dumps(cfg, sort_keys=True)).encode()).hexdigest()


def key(board, stage):
    rows = [FORMAT, "stage " + stage, "board " + board_key.key(board)]
    pro, dru = beside(board, "kicad_pro"), beside(board, "kicad_dru")
    if os.path.exists(pro):
        rows.append("pro " + pro_key(pro))
    rows.append("dru " + (sha(dru) if os.path.exists(dru) else "none"))
    listed = subprocess.run([sys.executable, os.path.join(HERE, "maze_route.py"), "--inputs", stage],
                            check=True, capture_output=True, text=True).stdout.splitlines()
    for line in listed:
        kind, _, rest = line.partition(" ")
        rows.append("file %s %s" % (rest, sha(os.path.join(HERE, rest))) if kind == "file" else line)
    return hashlib.sha256("\n".join(rows).encode()).hexdigest()[:32], rows


def files(board, log):
    """Kept name -> where it lives in the project."""
    out = {"board.kicad_pcb": board, "stage.log": log}
    if os.path.exists(beside(board, "kicad_pro")):
        out["board.kicad_pro"] = beside(board, "kicad_pro")
    return out


def restore(board, k, log):
    d = root() and os.path.join(root(), k)
    if not d or not os.path.exists(os.path.join(d, "meta.json")):
        return False
    with open(os.path.join(d, "meta.json")) as f:
        meta = json.load(f)
    if any(not os.path.exists(os.path.join(d, n)) or sha(os.path.join(d, n)) != h for n, h in meta["sha"].items()):
        print("stage cache: entry %s is damaged, routing afresh" % k, file=sys.stderr)
        shutil.rmtree(d, ignore_errors=True)
        return False
    where = files(board, log)
    for n in meta["sha"]:
        tmp = where[n] + ".cache_tmp"
        shutil.copyfile(os.path.join(d, n), tmp)
        os.replace(tmp, where[n])
    os.utime(d)
    return True


def store(board, k, log):
    if not root():
        return
    os.makedirs(root(), exist_ok=True)
    tmp = os.path.join(root(), ".tmp_%s_%d" % (k, os.getpid()))
    os.makedirs(tmp)
    meta = {"key": k, "stored": time.strftime("%Y-%m-%dT%H:%M:%S"), "sha": {}}
    for n, src in files(board, log).items():
        shutil.copyfile(src, os.path.join(tmp, n))
        meta["sha"][n] = sha(os.path.join(tmp, n))
    with open(os.path.join(tmp, "meta.json"), "w") as f:
        json.dump(meta, f, indent=1)
    d = os.path.join(root(), k)
    shutil.rmtree(d, ignore_errors=True)
    os.replace(tmp, d)
    kept = sorted((e for e in os.scandir(root()) if e.is_dir() and not e.name.startswith(".tmp_")), key=lambda e: -e.stat().st_mtime)
    for e in kept[KEEP:]:
        shutil.rmtree(e.path, ignore_errors=True)


if __name__ == "__main__":
    cmd, board = sys.argv[1], sys.argv[2]
    if cmd == "key":
        k, rows = key(board, sys.argv[3])
        print(k)
        if root():      # what changed since this stage's key was last asked for, so a miss explains itself
            os.makedirs(root(), exist_ok=True)
            last = os.path.join(root(), "inputs_%s.txt" % sys.argv[3])
            old = open(last).read().splitlines() if os.path.exists(last) else []
            changed = [r.split(" ")[0] if not r.startswith("file ") else r.rsplit(" ", 1)[0] for r in rows if r not in old]
            if old and changed:
                print("stage cache: %s inputs changed: %s" % (sys.argv[3], ", ".join(changed)), file=sys.stderr)
            with open(last, "w") as f:
                f.write("\n".join(rows) + "\n")
    elif cmd == "restore":
        sys.exit(0 if restore(board, sys.argv[3], sys.argv[4]) else 1)
    elif cmd == "store":
        store(board, sys.argv[3], sys.argv[4])
    else:
        sys.exit(__doc__)
