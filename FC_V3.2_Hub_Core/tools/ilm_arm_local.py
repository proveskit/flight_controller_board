"""ILM_ARM stays local: the current-monitor line of the ARM e-fuse U45 no longer goes to the MCU (owner's decision, relayed
by the project's coordinator session 2026-11-29 07:07Z: "leave this one unconnected"; burn activity is read from the
system power monitor). U18 pin 25 (PA2, ADC1_IN7) comes off the net and is a FREE pin with a no-connect flag; ILM_ARM
still joins U45 pin 7 (ILM) and its set resistor R169, which sets the ARM current limit as before.
FIRMWARE-VISIBLE CHANGE: ILM_ARM was read on PA2 / ADC1_IN7; there is no ARM current readout at the MCU any more, and
PA2 is free.
The script takes the global label and its wire off PA2 on the MCU sheet, sets the no-connect flag there, renames the pin
in that sheet's pin list, and writes the readout table and two dated notes on the load switch sheet: the change, and
what firmware does with PA2, which keeps its escape stub and via on the board (review F, F11). No other net, no
footprint and no value changes. Idempotent.
Usage: ilm_arm_local.py <board_dir>"""
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, at_of, no_connect, text_note, unq  # noqa: E402

B = sys.argv[1]
NET = "ILM_ARM"
PA2, PA2_LABEL = (276.86, 68.58), (279.4, 68.58)
OLD_ROW = "ARM            TPS259570   1.00k   1.90 / 2.05 / 2.19 A (est)  PA2  ADC1_IN7, 0.276 V/A"
NEW_ROW = "ARM            TPS259570   1.00k   1.90 / 2.05 / 2.19 A (est)  not read at the MCU (system power monitor)"
NOTE = ("ILM_ARM stays local: U45 pin 7 and R169 only.\n"
        "It no longer goes to the MCU; PA2 (U18 pin 25,\n"
        "ADC1_IN7) is a FREE pin. Burn activity is read\n"
        "from the system power monitor.\n"
        "(owner's decision, relayed 2026-11-29 07:07Z)")
NOTE_AT = (40.64, 284.48)
STUB = ("PA2 (U18 pin 25) keeps a short escape stub and a\n"
        "via on the board, joined to nothing.\n"
        "FIRMWARE leaves PA2 analog (its reset state) or\n"
        "drives it low; never a floating digital input.\n"
        "(review F, F11, 2026-11-29)")
STUB_AT = (40.64, 309.88)


def at(node):
    return at_of(node)[:2]


def ends(w):
    p = w.get("pts")
    return {(float(p[1][1]), float(p[1][2])), (float(p[2][1]), float(p[2][2]))}


done = []
mcu = Sheet(f"{B}/RP2350.kicad_sch")
for n in mcu.items("global_label"):
    if unq(n[1]) == NET:
        assert at(n) == PA2_LABEL, f"{NET} label at {at(n)}, expected on PA2 at {PA2_LABEL}"
        mcu.delete(n)
        done.append("global label off PA2")
for w in mcu.items("wire"):
    if ends(w) == {PA2, PA2_LABEL}:
        mcu.delete(w)
        done.append("wire off PA2")
if not any(at(n) == PA2 for n in mcu.items("no_connect")):
    mcu.append_top(no_connect(*PA2))
    done.append("no-connect flag on U18.25 (PA2)")
for n in mcu.items("text"):
    t = mcu.src(n)
    if "\\nILM_ARM\\n" in t:
        mcu.queue(n.start, n.end, t.replace("\\nILM_ARM\\n", "\\nfree (PA2)\\n"))
        done.append("pin list")
mcu.commit()

ls = Sheet(f"{B}/load_switches.kicad_sch")
for n in ls.items("text"):
    t = ls.src(n)
    if OLD_ROW in t:
        ls.queue(n.start, n.end, t.replace(OLD_ROW, NEW_ROW))
        done.append("readout table")
if not any(unq(n[1]).startswith("ILM_ARM stays local") for n in ls.items("text")):
    ls.append_top(text_note(NOTE, *NOTE_AT))
    done.append("sheet note")
if not any(unq(n[1]).startswith("PA2 (U18 pin 25) keeps a short escape stub") for n in ls.items("text")):
    ls.append_top(text_note(STUB, *STUB_AT))
    done.append("sheet note on PA2's stub")
ls.commit()
print("; ".join(done) if done else "already applied")
