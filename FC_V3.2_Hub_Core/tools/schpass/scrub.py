"""Stage 2 of the schematic readability pass: one text size, no stray fields, honest page numbers.

- every symbol field and every label is drawn at the 1.27 mm sheet default, upright and regular weight
- symbol fields other than Reference and Value are hidden
- the sheets are numbered 1 to 6 in reading order, and each title block says what the sheet is for
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sch import Sheet, unq

DEFAULT = "1.27"
SHOWN = {"Reference", "Value", "Sheetname", "Sheetfile"}
# the inductance of these parts is drawn from Description because Value holds the part number
ANNOTATION = {("L1", "Description"), ("L4", "Description"), ("L5", "Description")}
REV, DATE = "V3.2 E", "2026-11-18"
TITLES = {
    "FC_V3.2_Hub_Core.kicad_sch": ("Hub core", "USB, debug, sensors, face I2C mux, storage, RTC, radio, connectors"),
    "RP2350.kicad_sch": ("MCU", "STM32U575 with clocks, boot, decoupling, PSRAM and its pin map"),
    "watchdog.kicad_sch": ("Watchdog", "External watchdog: power-cycles the 3V3 regulator when WDT_WDI stops toggling"),
    "eps_side.kicad_sch": ("Power systems", "Solar charger, power monitors, 3V3 and 5 V regulators, face links"),
    "load_switches.kicad_sch": ("Load switches", "Face, payload, deploy and heater switches"),
    "battery_pack_v2.kicad_sch": ("Battery pack and inhibits", "2S2P pack, protector, three inhibits, solar inhibits, cell temperature"),
}
# sheet file -> page number, keyed by the sheet symbol that instantiates it
PAGES = {"RP2350.kicad_sch": "2", "watchdog.kicad_sch": "3", "eps_side.kicad_sch": "4",
         "load_switches.kicad_sch": "5", "battery_pack_v2.kicad_sch": "6"}


def hidden(prop):
    return prop.get("hide") is not None


def set_size(sh, node):
    font = node.get("effects").get("font")
    size = font.get("size")
    for style in ("bold", "italic"):
        if font.get(style) is not None:
            sh.delete(font.get(style))
    if size[1] != DEFAULT or size[2] != DEFAULT:
        sh.queue(size.start, size.end, "(size %s %s)" % (DEFAULT, DEFAULT))
        return 1
    return 0


def title_block(title, purpose):
    return ('(title_block\n\t\t(title "FC V3.2 Hub Core: %s")\n\t\t(date "%s")\n\t\t(rev "%s")\n'
            '\t\t(comment 1 "%s")\n\t)' % (title, DATE, REV, purpose))


def run(board_dir, log=None):
    counts = {}
    for name in TITLES:
        sh = Sheet(os.path.join(board_dir, name))
        resized = hid = 0
        for s in sh.symbols():
            for p in s.all("property"):
                if hidden(p):
                    continue
                if unq(p[1]) not in SHOWN and unq(p[2]) and (s.prop("Reference"), unq(p[1])) not in ANNOTATION:
                    at = p.get("at")
                    sh.queue(at.end, at.end, "\n\t\t\t(hide yes)")
                    hid += 1
                else:
                    resized += set_size(sh, p)
        for kind in ("label", "global_label", "hierarchical_label"):
            for n in sh.items(kind):
                resized += set_size(sh, n)
        for s in sh.items("sheet"):
            page = PAGES.get(s.prop("Sheetfile"))
            for pg in (n for n in walk(s) if n.head == "page"):
                if page and unq(pg[1]) != page:
                    sh.queue(pg.start, pg.end, '(page "%s")' % page)
        tb = sh.root.get("title_block")
        new = title_block(*TITLES[name])
        if tb is not None:
            sh.queue(tb.start, tb.end, new)
        else:
            paper = sh.root.get("paper")
            sh.queue(paper.end, paper.end, "\n\t" + new)
        sh.commit()
        counts[name] = (resized, hid)
        if log is not None:
            log.append((name, resized, hid))
    return counts


def walk(node):
    yield node
    for c in node:
        if hasattr(c, "head"):
            yield from walk(c)


if __name__ == "__main__":
    for name, (resized, hid) in run(sys.argv[1]).items():
        print("%-28s %3d texts resized to %s mm, %d stray fields hidden" % (name, resized, DEFAULT, hid))
