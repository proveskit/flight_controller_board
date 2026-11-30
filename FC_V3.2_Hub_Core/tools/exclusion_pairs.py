"""The pairing check of a board and its project file: every DRC exclusion names items that are in the board.

Any python: exclusion_pairs.py <board.kicad_pcb>      reads the .kicad_pro beside it; exit 1 when an exclusion names a
                                                      UUID the board does not hold, or the project file cannot be read
A DRC exclusion is keyed type|x|y|uuid|uuid and every rebuild makes new UUIDs, so a project file fits the board of
its own build only. A board with another build's project file shows every waived item as an error in KiCad (stage 6
review B2: 72aca7a held the board of one build and the project file of another, 0 of 61 exclusions matched).
route.sh and repro_check.sh run this on the pair as it stands; cradle_exclusions.py writes the list.
"""
import json
import re
import sys


def unpaired(board_text, pro_text):
    """(exclusions that name a UUID the board does not hold, all exclusions) of a board file's and a project file's text."""
    uuids = set(re.findall(r'\(uuid "?([0-9a-f-]{36})"?\)', board_text))
    excl = json.loads(pro_text).get("board", {}).get("design_settings", {}).get("drc_exclusions", [])
    keys = [e[0] if isinstance(e, list) else e for e in excl]
    return [k for k in keys if not all(u in uuids for u in k.split("|")[3:5])], keys


if __name__ == "__main__":
    pcb = sys.argv[1]
    try:
        with open(pcb) as f:
            board_text = f.read()
        with open(pcb[:-len("kicad_pcb")] + "kicad_pro") as f:
            bad, keys = unpaired(board_text, f.read())
    except (OSError, ValueError) as e:
        print("FAIL exclusion pairing: no usable board and project file: %s" % e)
        sys.exit(1)
    for k in bad[:5]:
        print("FAIL exclusion pairing: %s names an item that is not in the board" % k)
    print("exclusion pairing: %d of %d DRC exclusions of the project file name items of this board, %d failures%s"
          % (len(keys) - len(bad), len(keys), len(bad), " (the project file is of another build: the board and the project file travel as a pair)" if bad else ""))
    sys.exit(1 if bad else 0)
