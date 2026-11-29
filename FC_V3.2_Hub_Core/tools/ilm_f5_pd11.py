"""Pin set B of the stage 6 pin study: ILM_F5 (the current readout of face 5's e-fuse U43, across R167) leaves the ADS7128
U50 pin 4 (AIN5) and goes to the MCU U18 pin 58 (PD11, ADC4_IN15: DS13737 Table 26 p116). U50.4 becomes a spare input
with a no-connect flag, like AIN7.
FIRMWARE-VISIBLE CHANGE: face 5's current is read from ADC4 channel 15 on PD11, not from ADS7128 channel 5; the scale
(1.22 V/A across R167) is as it was.
Why: U50 stands west of the board's heavy copper and U43 / R167 east of it; the line had no way across within the via
limit (pin study, routing/stage6/pinstudy/), while PD11 stands on R167's side.
The script takes the label and its wire off U50.4, sets the no-connect flag there, makes ILM_F5's two labels at U43 and
R167 global (the net now spans two sheets, so its name loses the sheet path, like ILM_HEATER's), draws the global label
on PD11 in place of its no-connect flag, adds PD11 / ADC4_IN15 / ILM_F5 to the MCU sheet's pin list (review F, F6),
and writes the readout table and two dated notes on the load switch sheet: the change, and what firmware does with the
unused U50 AIN5 (review F, F10). No other net, no footprint and no value changes. Idempotent.
Usage: ilm_f5_pd11.py <board_dir>"""
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, at_of, label, no_connect, text_note, unq, wire  # noqa: E402

B = sys.argv[1]
NET = "ILM_F5"
U50_PIN, U50_LABEL = (63.5, 259.08), (66.04, 259.08)
PD11, PD11_LABEL = (231.14, 157.48), (228.6, 157.48)
OLD_ROW = "F0-F5, PAY3V3  TPS259570   4.42k   0.46 / 0.49 / 0.52 A  (ds)  ADS7128 AIN0-6, 1.22 V/A"
NEW_ROWS = ("F0-F4, PAY3V3  TPS259570   4.42k   0.46 / 0.49 / 0.52 A  (ds)  ADS7128 AIN0-4, AIN6, 1.22 V/A\\n"
            "F5             TPS259570   4.42k   0.46 / 0.49 / 0.52 A  (ds)  PD11 ADC4_IN15, 1.22 V/A")
NOTE = ("ILM_F5 is read by the MCU: PD11 (pin 58), ADC4_IN15\n"
        "(DS13737 Table 26 p116), not by the ADS7128.\n"
        "U50 AIN5 (pin 4) is a spare input, like AIN7.\n"
        "FIRMWARE: face 5 current = ADC4 channel 15.\n"
        "(pin set B of the stage 6 pin study, 2026-11-29)")
NOTE_AT = (40.64, 271.78)
SPARE = ("U50 AIN5 (pin 4) is unused and floats.\n"
         "FIRMWARE keeps it an analog input and out of the\n"
         "scan, or drives it low as a GPO; it is never set\n"
         "as a digital input (a floating digital input).\n"
         "(review F, F10, 2026-11-29)")
SPARE_AT = (40.64, 297.18)
# the MCU sheet's pin list: three columns of text, one line per pin in the same order (pin, function, net)
PIN, PIN_BEFORE, FUNCTION = "PD11", "PD12", "ADC4_IN15"


def at(node):
    return at_of(node)[:2]


def ends(w):
    p = w.get("pts")
    return {(float(p[1][1]), float(p[1][2])), (float(p[2][1]), float(p[2][2]))}


done = []
ls = Sheet(f"{B}/load_switches.kicad_sch")
for n in ls.items("label"):
    if unq(n[1]) != NET:
        continue
    if at(n) == U50_LABEL:
        ls.delete(n)
        done.append("label off U50.4")
    else:
        t = ls.src(n)
        ls.queue(n.start, n.end, t.replace(f'(label "{NET}"', f'(global_label "{NET}"\n\t\t(shape passive)', 1))
        done.append("label at (%g, %g) made global" % at(n))
for w in ls.items("wire"):
    if ends(w) == {U50_PIN, U50_LABEL}:
        ls.delete(w)
        done.append("wire off U50.4")
if not any(at(n) == U50_PIN for n in ls.items("no_connect")):
    ls.append_top(no_connect(*U50_PIN))
    done.append("no-connect flag on U50.4")
for n in ls.items("text"):
    t = ls.src(n)
    if OLD_ROW in t:
        ls.queue(n.start, n.end, t.replace(OLD_ROW, NEW_ROWS))
        done.append("readout table")
if not any(unq(n[1]).startswith("ILM_F5 is read by the MCU") for n in ls.items("text")):
    ls.append_top(text_note(NOTE, *NOTE_AT))
    done.append("sheet note")
if not any(unq(n[1]).startswith("U50 AIN5 (pin 4) is unused") for n in ls.items("text")):
    ls.append_top(text_note(SPARE, *SPARE_AT))
    done.append("sheet note on the unused U50 AIN5")
ls.commit()

mcu = Sheet(f"{B}/RP2350.kicad_sch")
if not any(unq(n[1]) == NET for n in mcu.items("global_label")):
    nc = [n for n in mcu.items("no_connect") if at(n) == PD11]
    assert len(nc) == 1, f"U18.58 (PD11) is not a free pin with a no-connect flag: {len(nc)} flags at {PD11}"
    assert not any(PD11 in ends(w) for w in mcu.items("wire")), "a wire ends on U18.58 (PD11)"
    mcu.delete(nc[0])
    mcu.append_top(wire(*PD11, *PD11_LABEL))
    mcu.append_top(label(NET, *PD11_LABEL, 180, kind="global_label", shape="input"))
    done.append("global label on U18.58 (PD11)")
lines = lambda n: mcu.src(n).split('"')[1].split("\\n")
pins = [n for n in mcu.items("text") if PIN_BEFORE in lines(n) and "PA0" in lines(n)]
assert len(pins) == 1, f"the MCU sheet's pin list: {len(pins)} text items list {PIN_BEFORE}"
if PIN not in lines(pins[0]):
    k, rows = lines(pins[0]).index(PIN_BEFORE), len(lines(pins[0]))
    cols = [n for n in mcu.items("text") if n is not pins[0] and at_of(n)[1] == at_of(pins[0])[1] and len(lines(n)) == rows]
    net = [n for n in cols if lines(n)[k] == "FACE3_ENABLE"]
    fn = [n for n in cols if n not in net]
    assert len(net) == 1 and len(fn) == 1, f"the MCU sheet's pin list: {len(cols)} columns beside the pins, {len(net)} with FACE3_ENABLE in the row of {PIN_BEFORE}"
    for n, new in ((pins[0], PIN), (fn[0], FUNCTION), (net[0], NET)):
        t, old = mcu.src(n), lines(n)
        mcu.queue(n.start, n.end, t.replace("\\n".join(old), "\\n".join(old[:k] + [new] + old[k:]), 1))
    done.append("pin list")
mcu.commit()
print("; ".join(done) if done else "already applied")
