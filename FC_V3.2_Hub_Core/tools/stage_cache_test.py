"""Test of the stage cache under several builds at once (variants.sh shares one cache between its variants).

Any python: stage_cache_test.py [--tools DIR] [--workers 6] [--rounds 300]
Workers store and restore a few keys in one cache whose KEEP is 3 and whose entries may be removed at once, so
entries are written twice and go away under readers all the time. Held for every restore:
  a hit puts back exactly the files stored under that key (each key has its own content);
  a miss leaves the project's files as they were.
Then, one process: an entry with a changed file is a miss and is dropped, and a second store of a key keeps the first.
--tools runs the same test on another copy of stage_cache.py. Exit 1 on any difference.
"""
import multiprocessing
import os
import random
import shutil
import sys
import tempfile

NAMES = ("board.kicad_pcb", "board.kicad_pro", "stage.log")
KEYS = ["%032x" % (0xabc0 + i) for i in range(8)]


def content(key, name, who=""):
    return ("%s %s %s\n" % (key, name, who)).encode() * 20000      # about 1 MB: a copy takes long enough to be met half way


def project(work, tag):
    d = os.path.join(work, tag)
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "board.kicad_pcb"), os.path.join(d, "stage.log")


def fill(board, log, key, who=""):
    for n, p in zip(NAMES, (board, board[:-len("kicad_pcb")] + "kicad_pro", log)):
        with open(p, "wb") as f:
            f.write(content(key, n, who))


def read(board, log):
    return [open(p, "rb").read() for p in (board, board[:-len("kicad_pcb")] + "kicad_pro", log)]


def worker(args):
    tools, work, cache, w, rounds = args
    os.environ.update(HUBCORE_STAGE_CACHE=cache, HUBCORE_STAGE_CACHE_KEEP="3", HUBCORE_STAGE_CACHE_YOUNG="0")
    sys.path.insert(0, tools)
    import stage_cache
    rnd = random.Random(w)
    board, log = project(work, "w%d" % w)
    bad, hits, misses, errors = [], 0, 0, 0
    for i in range(rounds):
        k = rnd.choice(KEYS)
        try:
            if rnd.random() < 0.4:
                fill(board, log, k)
                stage_cache.store(board, k, log)
                continue
            fill(board, log, "before", "w%d" % w)
            hit = stage_cache.restore(board, k, log)
        except Exception as e:      # a build would stop here
            errors += 1
            bad.append("worker %d round %d key %s: %s: %s" % (w, i, k[-4:], type(e).__name__, e))
            continue
        want = [content(k, n) for n in NAMES] if hit else [content("before", n, "w%d" % w) for n in NAMES]
        hits, misses = hits + hit, misses + (not hit)
        if read(board, log) != want:
            bad.append("worker %d round %d key %s: %s, but the project holds other files" % (w, i, k[-4:], "hit" if hit else "miss"))
    return bad, hits, misses, errors


def main():
    args = sys.argv[1:]

    def opt(name, default):
        return args[args.index(name) + 1] if name in args else default
    tools = os.path.abspath(opt("--tools", os.path.dirname(os.path.abspath(__file__))))
    workers, rounds = int(opt("--workers", "6")), int(opt("--rounds", "300"))
    work = tempfile.mkdtemp(prefix="stage_cache_test_")
    cache = os.path.join(work, "cache")
    with multiprocessing.get_context("spawn").Pool(workers) as pool:
        res = pool.map(worker, [(tools, work, cache, w, rounds) for w in range(workers)])
    bad = [b for r in res for b in r[0]]
    print("shared cache: %d workers x %d rounds, %d hits, %d misses, %d raised, %d wrong"
          % (workers, rounds, sum(r[1] for r in res), sum(r[2] for r in res), sum(r[3] for r in res), len(bad)))
    left = [e for e in os.listdir(cache) if e.startswith(".tmp_")]
    if left:
        bad.append("temporary directories left in the cache: %s" % " ".join(left[:4]))

    os.environ.update(HUBCORE_STAGE_CACHE=os.path.join(work, "cache1"), HUBCORE_STAGE_CACHE_KEEP="60", HUBCORE_STAGE_CACHE_YOUNG="3600")
    sys.path.insert(0, tools)
    import stage_cache
    board, log = project(work, "one")
    k = KEYS[0]
    fill(board, log, k, "first")
    stage_cache.store(board, k, log)
    fill(board, log, k, "second")
    stage_cache.store(board, k, log)
    fill(board, log, "before")
    if not stage_cache.restore(board, k, log) or read(board, log) != [content(k, n, "first") for n in NAMES]:
        bad.append("a second store of a key did not keep the first entry")
    with open(os.path.join(work, "cache1", k, "stage.log"), "ab") as f:
        f.write(b"x")
    fill(board, log, "before")
    if stage_cache.restore(board, k, log) or read(board, log) != [content("before", n) for n in NAMES]:
        bad.append("a damaged entry was taken, or the project was changed on the way")
    if os.path.exists(os.path.join(work, "cache1", k)):
        bad.append("a damaged entry was left in the cache")
    for b in bad[:12]:
        print("FAIL", b)
    print("stage cache test: %s" % ("PASS" if not bad else "%d FAIL" % len(bad)))
    shutil.rmtree(work, ignore_errors=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
