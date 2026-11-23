"""Cache of routed stages: a stage whose inputs are all unchanged gets the board it produced last time (route.sh).

KiCad python: stage_cache.py key <board.kicad_pcb> <stage>               prints the key of this stage on this board, the
                                                                         hash of the router's own inputs in it, and
                                                                         the hash of the board and its rule files in it
              stage_cache.py restore <board.kicad_pcb> <key> <log>       exit 0: board, project file and stage log put back
              stage_cache.py store <board.kicad_pcb> <key> <log> <inputs> <board>   keep the routed board, project file and stage log
The cache is OFF unless HUBCORE_STAGE_CACHE names its directory: there is no default one, so no build takes a board
from a cache it did not ask for, and two worktrees never meet in one by accident. HUBCORE_STAGE_CACHE=off, or unset,
or empty: no cache. The committed board (tiles/board.hash) comes from a build without it: repro_check.sh turns it off.

The key is a hash of everything the stage's result depends on:
  - the stage name
  - the board the stage starts from, as board_key.py reads it (the whole file but uuids and top-level order)
  - the project file (uuids and the order of the DRC exclusions taken out) and the rules file beside the board
  - what `maze_route.py --inputs <stage>` lists: the router's sources as this stage loads them, the Rust libraries,
    the KiCad and python versions, and the MAZE_*, TILE_ORDER and PYTHONHASHSEED settings
The key is taken before the stage runs, and the router reads its files after that. So the run prints the hash of the
same list made from the bytes it loaded ("inputs <hash>" in the stage log), and of the board, project and rules files
as they stood when it loaded the board ("board <hash>"), and store keeps a result only when both are the hashes the
key was made of: a file saved while the stage ran never stands under the key of the file before it.
An entry is written to a temporary directory and renamed, so a build that is stopped half way leaves no entry.
Several builds may share one cache (variants.sh): an entry is never changed once it stands (a second build with the
same key keeps the first one's entry), a hit copies the kept files beside their targets, checks the copies against
the hashes written at store time and only then puts them in place, so an entry that goes away under a reader is a
miss with the project untouched. The newest KEEP entries stay, and none younger than YOUNG seconds is removed.
stage_cache_test.py holds this with several processes on one cache."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

import board_key

KEEP = int(os.environ.get("HUBCORE_STAGE_CACHE_KEEP", "60"))
YOUNG = float(os.environ.get("HUBCORE_STAGE_CACHE_YOUNG", "3600"))
FORMAT = "stage-cache 1"
_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
HERE = os.path.dirname(os.path.abspath(__file__))


def root():
    """The cache directory, None when the cache is off: it is on only when HUBCORE_STAGE_CACHE names a directory."""
    d = os.environ.get("HUBCORE_STAGE_CACHE", "")
    return None if d in ("", "off") else d


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def beside(board, ext):
    return board[:-len("kicad_pcb")] + ext


def pro_key(text):
    """Hash of the project file's text without what changes from build to build of the same board: the uuids, and the
    order of the DRC exclusions (cradle_exclusions.py writes them in the order of a DRC report, KiCad sorts them on save)."""
    cfg = json.loads(text)
    design = cfg.get("board", {}).get("design_settings", {})
    if isinstance(design.get("drc_exclusions"), list):
        design["drc_exclusions"] = sorted(_UUID.sub("", json.dumps(e)) for e in design["drc_exclusions"])
    return hashlib.sha256(_UUID.sub("", json.dumps(cfg, sort_keys=True)).encode()).hexdigest()


def board_rows(board):
    """(the key rows of the board, its project file and its rules file, the sha256 of the bytes they were made of):
    each file is read once, so the rows are of exactly the bytes the second value names."""
    rows, raw = [], hashlib.sha256()
    for ext, row in (("kicad_pcb", lambda t: "board " + board_key.key_text(t)), ("kicad_pro", lambda t: "pro " + pro_key(t)),
                     ("kicad_dru", lambda t: "dru " + hashlib.sha256(t.encode()).hexdigest())):
        if os.path.exists(beside(board, ext)):
            with open(beside(board, ext), "rb") as f:
                data = f.read()
            raw.update(data)
            rows.append(row(data.decode("utf-8")))
        elif ext == "kicad_dru":
            rows.append("dru none")
        raw.update(b"\0" + ext.encode() + b"\0")
    return rows, raw.hexdigest()


def raw_stamp(board):
    """The second value of board_rows, without reading what the files say."""
    raw = hashlib.sha256()
    for ext in ("kicad_pcb", "kicad_pro", "kicad_dru"):
        if os.path.exists(beside(board, ext)):
            with open(beside(board, ext), "rb") as f:
                raw.update(f.read())
        raw.update(b"\0" + ext.encode() + b"\0")
    return raw.hexdigest()


def rows_hash(rows):
    return hashlib.sha256("\n".join(rows).encode()).hexdigest()[:16]


def key(board, stage):
    """(key, every row of it, hash of the router's rows, hash of the board's rows)."""
    on_disk = board_rows(board)[0]
    rows = [FORMAT, "stage " + stage] + on_disk
    listed = subprocess.run([sys.executable, os.path.join(HERE, "maze_route.py"), "--inputs", stage],
                            check=True, capture_output=True, text=True).stdout.splitlines()
    return hashlib.sha256("\n".join(rows + listed).encode()).hexdigest()[:32], rows + listed, rows_hash(listed), rows_hash(on_disk)


def files(board, log):
    """Kept name -> where it lives in the project."""
    out = {"board.kicad_pcb": board, "stage.log": log}
    if os.path.exists(beside(board, "kicad_pro")):
        out["board.kicad_pro"] = beside(board, "kicad_pro")
    return out


def _drop(d):
    """Take an entry or a left-over temporary directory away: renamed first, so no reader meets it half gone."""
    gone = os.path.join(os.path.dirname(d), ".tmp_gone_%s_%d" % (os.path.basename(d).lstrip("."), os.getpid()))
    try:
        os.rename(d, gone)
    except OSError:
        return
    shutil.rmtree(gone, ignore_errors=True)


def restore(board, k, log):
    d = root() and os.path.join(root(), k)
    if not d:
        return False
    where = files(board, log)
    tmps = []
    try:
        with open(os.path.join(d, "meta.json")) as f:
            meta = json.load(f)
        os.utime(d)      # in use: not the oldest entry any more
        for n, h in meta["sha"].items():
            tmps.append((where[n] + ".cache_tmp%d" % os.getpid(), where[n]))
            shutil.copyfile(os.path.join(d, n), tmps[-1][0])
            if sha(tmps[-1][0]) != h:
                print("stage cache: entry %s is damaged, routing afresh" % k, file=sys.stderr)
                _drop(d)
                raise ValueError(k)
    except (OSError, ValueError, KeyError):      # no entry, or it went away while it was read
        for tmp, _ in tmps:
            if os.path.exists(tmp):
                os.remove(tmp)
        return False
    for tmp, dst in tmps:
        os.replace(tmp, dst)
    return True


def ran_as_keyed(log, inputs, board):
    """Whether the run that wrote this stage log loaded the router's inputs and the board the key was made of (their
    hashes: key()'s third and fourth values)."""
    with open(log) as f:
        text = f.read()
    ok = True
    for what, name, keyed in (("inputs", "the router's files", inputs), ("board", "the board, its project or its rules file", board)):
        ran = re.search(r"^%s (\w+)$" % what, text, re.M)
        if ran is None or ran.group(1) != keyed:
            print("stage cache: not stored, %s changed between the key and the stage's load (key made of %s %s, the run loaded %s)"
                  % (name, what, keyed, ran.group(1) if ran else "none it names"))
            ok = False
    return ok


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
    try:
        os.rename(tmp, os.path.join(root(), k))      # fails when the entry stands: same key, same result, the first one stays
    except OSError:
        shutil.rmtree(tmp, ignore_errors=True)
    now = time.time()
    kept = []
    for e in os.scandir(root()):
        try:
            if e.is_dir():
                kept.append((e.stat().st_mtime, e.path, e.name.startswith(".tmp_")))
        except OSError:
            pass
    for i, (mtime, path, temporary) in enumerate(sorted((t for t in kept if not t[2]), reverse=True)):
        if i >= KEEP and now - mtime > YOUNG:
            _drop(path)
    for mtime, path, temporary in kept:
        if temporary and now - mtime > 3600:      # left by a build that was killed
            shutil.rmtree(path, ignore_errors=True)


if __name__ == "__main__":
    cmd, board = sys.argv[1], sys.argv[2]
    if cmd == "key":
        k, rows, inputs, on_disk = key(board, sys.argv[3])
        print(k, inputs, on_disk)
        if root():      # what changed since this stage's key was last asked for, so a miss explains itself
            os.makedirs(root(), exist_ok=True)
            last = os.path.join(root(), "inputs_%s.txt" % sys.argv[3])
            old = open(last).read().splitlines() if os.path.exists(last) else []
            changed = [r.split(" ")[0] if not r.startswith("file ") else r.rsplit(" ", 1)[0] for r in rows if r not in old]
            if old and changed:
                print("stage cache: %s inputs changed: %s" % (sys.argv[3], ", ".join(changed)), file=sys.stderr)
            with open(last + ".tmp%d" % os.getpid(), "w") as f:
                f.write("\n".join(rows) + "\n")
            os.replace(last + ".tmp%d" % os.getpid(), last)
    elif cmd == "restore":
        sys.exit(0 if restore(board, sys.argv[3], sys.argv[4]) else 1)
    elif cmd == "store":
        if root() and ran_as_keyed(sys.argv[4], sys.argv[5], sys.argv[6]):
            store(board, sys.argv[3], sys.argv[4])
    else:
        sys.exit(__doc__)
