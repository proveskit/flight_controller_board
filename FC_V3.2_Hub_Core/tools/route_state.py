"""Which routing stages a board holds, on record beside it, and the locked board kept from it (route.sh, variants.sh).

Any python: route_state.py read <board.kicad_pcb>               the stages on record for this very board, in order ("" for a
                                                                placed board); exit 1 when the record is of another board
            route_state.py write <board.kicad_pcb> [stage ...]  put on record that the board as it stands holds these stages
                                                                (each once, in the order given)
            route_state.py keep <board.kicad_pcb> <run dir>     keep the board as <run dir>/hubcore_locked.* with its record
            route_state.py take <run dir> <board.kicad_pcb>     put the kept board in place as <board>, record and all
The record is <board>.route_state beside the board: the board's key (board_key.py), the hashes of its project and rules
files, the commit of the tools and the stages. A board that was changed by anything but route.sh no longer has the key
on record, so its stages are unknown: route.sh then keeps no locked board from it and moves no tile on it.
keep writes each file under another name and renames it, the record last; take holds the copies it made against the
record before it trusts them, so a board caught half way between two builds is refused."""
import hashlib
import json
import os
import shutil
import subprocess
import sys

import board_key

HERE = os.path.dirname(os.path.abspath(__file__))
# every stage that lays copper after the locked tile stages: the net stages, the late recipe pass, the signal stages
# and the hand-sketched copper laid after them
NET_STAGES = ("pack", "outputs", "feeds", "late", "drops", "mcubus", "i2c", "sketch", "sw")
EXTS = ("kicad_pcb", "kicad_pro", "kicad_dru")


def beside(board, ext):
    return board[:-len("kicad_pcb")] + ext


def sha(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except FileNotFoundError:
        return "none"


def commit():
    try:
        head = subprocess.run(["git", "-C", HERE, "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        changed = subprocess.run(["git", "-C", HERE, "status", "--porcelain", "--", "."], capture_output=True, text=True, check=True).stdout
        return head + ("+%d changed tool files" % len(changed.splitlines()) if changed.strip() else "")
    except (OSError, subprocess.CalledProcessError):
        return "no repository"


def record(board):
    """The record beside the board when it is of the board as it stands, else None."""
    try:
        with open(beside(board, "route_state")) as f:
            rec = json.load(f)
    except (OSError, ValueError):
        return None
    return rec if rec.get("board") == board_key.key(board) else None


def write(board, stages):
    stages = list(dict.fromkeys(stages))      # a stage run twice stands once: the record says what the board holds
    rec = dict(board=board_key.key(board), pro=sha(beside(board, "kicad_pro")), dru=sha(beside(board, "kicad_dru")), commit=commit(), stages=stages)
    tmp = beside(board, "route_state.tmp%d" % os.getpid())
    with open(tmp, "w") as f:
        json.dump(rec, f, indent=1)
    os.replace(tmp, beside(board, "route_state"))


def keep(board, run):
    rec = record(board)
    if rec is None or set(rec["stages"]) & set(NET_STAGES):
        sys.exit("route_state: %s is not on record as a board without net-stage copper" % board)
    for ext in EXTS + ("route_state",):
        dst = os.path.join(run, "hubcore_locked." + ext)
        if os.path.exists(beside(board, ext)):
            shutil.copyfile(beside(board, ext), dst + ".tmp%d" % os.getpid())
            os.replace(dst + ".tmp%d" % os.getpid(), dst)


def take(run, board):
    src = os.path.join(run, "hubcore_locked.kicad_pcb")
    tmps = []
    try:
        for ext in EXTS + ("route_state",):
            tmps.append((beside(board, ext) + ".take%d" % os.getpid(), beside(board, ext)))
            shutil.copyfile(beside(src, ext), tmps[-1][0])
        with open(tmps[3][0]) as f:
            rec = json.load(f)
        if rec.get("board") != board_key.key(tmps[0][0]) or rec.get("pro") != sha(tmps[1][0]) or rec.get("dru") != sha(tmps[2][0]):
            raise ValueError("its record is of another board, project or rules file")
        if set(rec["stages"]) & set(NET_STAGES):
            raise ValueError("its record lists net stages: %s" % " ".join(rec["stages"]))
    except (OSError, ValueError, KeyError) as e:
        for tmp, _ in tmps:
            if os.path.exists(tmp):
                os.remove(tmp)
        sys.exit("route_state: %s cannot be the base of a build: %s. Run route.sh from the locked stages once, or use full" % (src, e))
    for tmp, dst in tmps:
        os.replace(tmp, dst)
    print("locked board %s, stages %s, tools %s" % (rec["board"][:16], " ".join(rec["stages"]) or "none", rec.get("commit")))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 2 else ""
    if cmd == "read":
        rec = record(sys.argv[2])
        if rec is None:
            sys.exit(1)
        print(" ".join(rec["stages"]))
    elif cmd == "write":
        write(sys.argv[2], sys.argv[3:])
    elif cmd == "keep":
        keep(sys.argv[2], sys.argv[3])
    elif cmd == "take":
        take(sys.argv[2], sys.argv[3])
    else:
        sys.exit(__doc__)
