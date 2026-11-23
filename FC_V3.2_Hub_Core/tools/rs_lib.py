"""The router's two Rust libraries (build_maze_rs.sh): where each lives, the source it was built from, and a load that
refuses a library built from other source.

Any python: rs_lib.py hash <crate>       the hash of the crate's source as it stands
            rs_lib.py current <crate>    exit 0 when the library is there and was built from this source
            rs_lib.py check              exit 1, naming each library this environment asks for (MAZE_PAINT, MAZE_RUST not 0)
                                         that is missing or built from other source
Each crate's build.rs bakes the hash of its source into the library: FNV-1a 64 over the name and the bytes of Cargo.toml,
build.rs and every .rs file under src/ (at any depth), names sorted. source_hash() is the same sum in Python, and load() compares the two, so a
library left from older source stops the run instead of routing another board."""
import ctypes
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CRATES = {"paint_rs": ("MAZE_PAINT", "pt_src_hash"), "maze_rs": ("MAZE_RUST", "mz_src_hash")}      # crate -> its switch, its hash symbol
LOADED = {}      # crate -> the source hash of the library load() returned


def path(crate):
    return os.path.join(HERE, crate, "target", "release", "lib%s.dylib" % crate)


def source_hash(crate):
    root = os.path.join(HERE, crate)
    names = ["Cargo.toml", "build.rs"] + sorted(
        os.path.relpath(os.path.join(d, n), root).replace(os.sep, "/")
        for d, _, ns in os.walk(os.path.join(root, "src")) for n in ns if n.endswith(".rs"))
    h = 0xcbf29ce484222325
    for n in names:
        with open(os.path.join(root, n), "rb") as f:
            for b in n.encode() + f.read():
                h = ((h ^ b) * 0x100000001b3) & 0xffffffffffffffff
    return "%016x" % h


def stale(crate):
    """None when the library is there and built from this source, else what is wrong with it."""
    if not os.path.exists(path(crate)):
        return "%s is not built" % crate
    try:
        fn = getattr(ctypes.CDLL(path(crate)), CRATES[crate][1])
    except AttributeError:
        return "%s was built before its source hash was baked in" % crate
    fn.restype = ctypes.c_char_p
    built, now = fn().decode(), source_hash(crate)
    return None if built == now else "%s was built from source %s, the source is now %s" % (crate, built, now)


def load(crate):
    """The library, or None when it has not been built. Built from other source: the run stops."""
    if not os.path.exists(path(crate)):
        return None
    why = stale(crate)
    if why:
        sys.exit("%s: run tools/build_maze_rs.sh" % why)
    LOADED[crate] = source_hash(crate)
    return ctypes.CDLL(path(crate))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "hash":
        print(source_hash(sys.argv[2]))
    elif cmd == "current":
        why = stale(sys.argv[2])
        sys.exit(why and "%s: run tools/build_maze_rs.sh" % why)
    elif cmd == "check":
        bad = [w for w in (stale(c) for c, (switch, _) in CRATES.items() if os.environ.get(switch, "") != "0") if w]
        sys.exit("; ".join(bad) + ": run tools/build_maze_rs.sh, or set MAZE_PAINT=0 and MAZE_RUST=0 for the Python router" if bad else 0)
    else:
        sys.exit(__doc__)
