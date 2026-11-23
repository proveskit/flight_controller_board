"""Hash of everything a board file says, for the stage cache (stage_cache.py): any python, no pcbnew.

board_key.py <board.kicad_pcb> [...]
board_hash.py reads what a board IS after routing (positions, copper, fills) and is blind to things a router reads:
pad nets and shapes, zone outlines, keep-outs, the outline, clearances. This hash covers the whole text of the file.
Only what KiCad changes from save to save of the same board is taken out: the uuids, and the order of the items at the
top level (footprints, tracks, zones), which are sorted by their own text."""
import hashlib
import re
import sys

_TOK = re.compile(r'"(?:\\.|[^"\\])*"|[()]')
_UUID = re.compile(r'\((?:uuid|tstamp) "?[0-9a-fA-F-]+"?\)')


def items(text):
    """The text of each child of the file's outer list, in file order."""
    out, depth, start = [], 0, None
    for m in _TOK.finditer(text):
        t = m.group()
        if t == "(":
            depth += 1
            if depth == 2:
                start = m.start()
        elif t == ")":
            depth -= 1
            if depth == 1:
                out.append(text[start:m.end()])
    assert depth == 0, "unbalanced board file"
    return out


def key(path):
    with open(path, encoding="utf-8") as f:
        return key_text(f.read())


def key_text(text):
    rows = sorted(" ".join(_UUID.sub("", i).split()) for i in items(text))
    return hashlib.sha256("\n".join(rows).encode()).hexdigest()


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(key(p)[:16], p)
