"""Stage 1 of the schematic readability pass: cut the text notes down to requirements.

RULES maps each sheet to (first words of the existing note, action, new text):
  DROP   delete the note: narrative, history, a restatement of the drawing, a duplicate, or stale
  NOTE   keep as a requirement note, reworded to the plain fact
  TITLE  keep as a block title
Every note on a sheet must match exactly one rule, so a note added later cannot slip through unreviewed.
The pass keeps each note's uuid and anchor; the layout stage moves notes to their final place.
"""
import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sch import Sheet, at_of, fmt, unq

DROP, NOTE, TITLE, PINMAP = "drop", "note", "title", "pinmap"
SIZE = {NOTE: 1.27, TITLE: 2.54}

PINMAP_HEAD = "STM32U575VIT6 pin map (checked by tools/u5_pinmap.py)"

RULES = {
    "FC_V3.2_Hub_Core.kicad_sch": [
        ("2 Gbit SD NAND", TITLE, "SD NAND (SDMMC1)"),
        ("Radio: U13", DROP, None),
        ("Radio module:", TITLE, "Radio"),
        ("Sensor Multiplexer", TITLE, "Face I2C mux"),
        ("RESET", TITLE, "Reset and boot"),
        ("IMU", TITLE, "IMU and magnetometer"),
        ("Do not select a TCA9548A", NOTE,
         "Firmware: deselect a face's mux channel before FACEx_ENABLE = 0.\n"
         "Select it only after the face rail is up, plus 150 us.\n"
         "~{MUX_RESET} (MCU PB12) recovers a parked bus."),
        ("Firmware: never select", DROP, None),
        ("Face I2C pull-ups", NOTE,
         "Face I2C pull-ups go to the switched face rail, not +3V3:\n"
         "an unpowered face must not be back-powered."),
        ("V3.2 VARIANT E RADIO", NOTE,
         "U13 must be NiceRF LoRa1121F33-2G4-433MHz. One band at a time.\n"
         "Firmware: 433 MHz output at most 30 dBm unless licensed.\n"
         "Firmware: 2.4 GHz TxPower at most 5.\n"
         "RF_VCC: 5 V from U12, module peak 1.2 A at TxPower 5.\n"
         "RF_CE low = sleep (module pull-up).\n"
         "Open: footprint pad x positions are approximate."),
    ],
    "RP2350.kicad_sch": [
        ("16 MHz HSE crystal", TITLE, "Clocks"),
        ("PSRAM: U5", TITLE, "PSRAM (OCTOSPI1)"),
        ("MCU ISLAND", NOTE,
         "U18: never fit a Q-suffix (SMPS) STM32U5, the pinout differs.\n"
         "Non-Q LQFP-100 U575, U585 and U5A5 share this footprint.\n"
         "BOOT0: USBBOOT is active low. Q12 inverts it, R142 holds BOOT0 low."),
        ("\nPC7 ", PINMAP, None),
        ("STM32U575VIT6 PIN MAP", PINMAP, None),
    ],
    "battery_pack_v2.kicad_sch": [
        ("2S2P 18650 CELLS", TITLE, "Pack (2S2P 18650), fuses and protector"),
        ("PER-CELL FUSES", DROP, None),
        ("PROTECTOR R5460N208AA", DROP, None),
        ("CELL TEMPERATURE", TITLE, "Cell temperature (mux channel 4)"),
        ("INHIBIT SWITCH INPUTS", TITLE, "Inhibit switches and RBF"),
        ("HIGH-SIDE INHIBITS", TITLE, "High-side inhibits (J8, J29)"),
        ("LOW-SIDE INHIBIT", TITLE, "Low-side inhibit (J15)"),
        ("SOLAR INHIBITS", TITLE, "Solar inhibits (J8, J29, J15 in series)"),
        ("BATTERY PACK AND INHIBITS", NOTE,
         "U31 must be R5460N208AA (not N233AF).\n"
         "TMP112: U32 0x48 over BT11, U33 0x49 over BT12, U34 0x4A over BT13, U35 0x4B over BT14.\n"
         "Cell holders on the back side. Polarity: silk + and - at every holder; the + end is the single 2.4 mm peg hole.\n"
         "Dir_Chrg_In is raw battery + after F5, upstream of every inhibit.\n"
         "\n"
         "Inhibit topology: three independent inhibits, each a back-to-back FET pair on its own switch.\n"
         "Any one open switch blocks both discharge and charge:\n"
         "J8 -> Q1+Q2 (high side), J29 -> Q37+Q38 (high side), J15 -> Q41+Q3 (low side).\n"
         "J30 RBF is in series with the common switch feed: RBF out = every inhibit off.\n"
         "Solar: VSOLAR -> Q4 (J8) -> Q39 (J29) -> Q40 (J15) -> VSOLAR_INH, sources toward the panel.\n"
         "USB VBUS (D15) can feed VBUSP on the bench; the J8 and J29 pairs block it from the cells.\n"
         "Switches are normally closed foot switches: pressed (stowed) = open = inhibited. Under 1 mA per pin.\n"
         "Proof: tools/inhibit_walk.py walks the netlist for every single open switch."),
    ],
    "eps_side.kicad_sch": [
        ("I2C Address: 0x41", NOTE, "I2C address 0x41"),
        ("Regulator - 3.3V OUT", TITLE, "3V3 regulator"),
        ("I2C Address: 0x40", NOTE, "I2C address 0x40"),
        ("Solar Power Monitor", TITLE, "Solar power monitor"),
        ("Battery Power Monitor", TITLE, "Battery power monitor"),
        ("VBATT 4.5 to 18V", DROP, None),
        ("VSOLAR 9 V to 32 V", NOTE, "VSOLAR: 9 V to 32 V (LT3652 VIN limit)."),
        ("2S Li-Ion Battery Solar", TITLE, "Solar charger (2S Li-ion)"),
        ("Schottky Diode", DROP, None),
        ("Test Points", DROP, None),
        ("V3.2: LT3652 BAT", NOTE,
         "The charger output (IC6 BAT, R75, R71, D12, C42) sits on VBUSP,\n"
         "behind the battery inhibits: the float voltage reads about 40 mV high\n"
         "at 1 A (inhibit FETs + shunt).\n"
         "U8 and R108 measure VSOLAR_INH, after the solar inhibits."),
        ("V3.2 CARD-EDGE FACE LINKS", NOTE,
         "J40-J43 are the card-edge tongues to faces F0-F3: the core is the card.\n"
         "Face slot part: Samtec HSEC8-110-01-L-DV-A-K-TR (C4613666).\n"
         "FlatSat and test fixtures: the -S part, HSEC8-110-01-S-DV-A (C4572809).\n"
         "Fab: hard gold fingers on both faces of all four tongues, 0.8 mm pitch,\n"
         "bevelled leading edge. ENIG alone is not enough.\n"
         "Hold the face-to-core gap to +/-0.15 mm or the card bottoms out.\n"
         "The frame and face fasteners carry all mechanical load;\n"
         "the edge connectors only float and conduct.\n"
         "The Pico-Locks stay as the fallback face link."),
    ],
    "load_switches.kicad_sch": [
        ("Current Limit Approx 600mA", NOTE, "Limit about 600 mA per face (47k on ILIM)."),
        ("ILIM set by RLIM", NOTE,
         "Open: confirm RLIM (R83, R84) and the resulting limit\n"
         "against TPS2HB50-Q1 datasheet Eq. 7 before ordering."),
        ("TPS Load Swtiches", NOTE, "U25 and U6 inputs have internal pull-downs."),
        ("Add Diode?", NOTE, "Open: add a diode on High Power Interstage?"),
        ("Note Variences", NOTE, "Keep the U25 limit at or below about 2.4 A, part tolerance included:\nmore can damage other systems."),
        ("2A Current Limit", NOTE, "U6 limit: 2 A (R102)."),
        ("AP22652 is Enable Low", NOTE, "U19, U21-U24, U27 and U29 must be AP22653AW6-7 (enable high). AP22652 is enable low."),
        ("Enable Pull Downs", TITLE, "Enable pull-downs (off at power-up)"),
        ("Face Load Switches", TITLE, "Face load switches"),
        ("U6 ENABLE MAP", NOTE,
         "Firmware, U6 enable map (V5e firmware has these two swapped):\n"
         "ENABLE_Heater (MCU PD15) -> IN4 -> OUT4 -> J21 heater.\n"
         "FIRE_DEPLOY2_B (MCU PE6) -> IN3 -> OUT3 -> J24 DEPLOY2."),
    ],
    "watchdog.kicad_sch": [
        ("Pull-up on battery pack", DROP, None),
        ("Do Not Consolidate", NOTE, "Do not consolidate the BOM on this circuit."),
        ("Pulse integrator", NOTE, "Pulse integrator"),
        ("Disable shutdown during", NOTE, "C24 holds off the shutdown\nduring power-up."),
        ("~ 24 s period", NOTE, "Timeout about 24 s (36 s after power-up)."),
        ("D7 MUST be", NOTE, "D7 must be 1N4151WS."),
        ("WDT timing:", NOTE,
         "Timing network: C21, C24, R17, R18, R29, R30.\n"
         "Check against the V5e watchdog before changing any value."),
        ("TLV1704AMPWPSEP", NOTE, "U1: TLV1704AMPWPSEP (radiation tolerant) for flight.\nTLV1704AQPWRQ1 for non-flight boards."),
        ("Select 15V-25V", NOTE, "C21, C22, C23: 15 V to 25 V rating."),
        ("DC block and pulse", NOTE, "DC block and pulse detector"),
        ("Oscillator", NOTE, "Oscillator"),
        ("Output buffer", NOTE, "Output buffer"),
        ("External Watch-Dog", TITLE, "External watchdog timer"),
        ("Not Required if Power", DROP, None),
    ],
}


def pinmap_rows(old):
    """[(pin, function, net)] from one half of the old space-padded pin table."""
    return [tuple(line.split()) for line in old.split("\n")
            if line.strip() and not line.startswith(("STM32U575VIT6 PIN MAP", "Freed by the LR1121 swap:"))]


def pinmap_notes(rows):
    """The pin table as notes that line up when drawn: [(tag, text)].

    The stroke font is proportional, so space-padded columns drift. Each column becomes its own note.
    The old trailing line listing pins freed by the LR1121 swap is history and is dropped: the
    no-connect flags on U18 show every unused pin.
    """
    return [("head", PINMAP_HEAD)] + [(tag, "\n".join(r[i] for r in rows)) for i, tag in enumerate(("pin", "func", "net"))]


def render(body, x, y, kind, uuid):
    size = SIZE[kind]
    b = body.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    just = "left bottom" if kind == TITLE else "left top"
    return (f'(text "{b}"\n\t\t(exclude_from_sim no)\n\t\t(at {fmt(x)} {fmt(y)} 0)\n'
            f'\t\t(effects\n\t\t\t(font\n\t\t\t\t(size {size} {size})\n\t\t\t)\n\t\t\t(justify {just})\n\t\t)\n'
            f'\t\t(uuid "{uuid}")\n\t)')


def source_text(node):
    return unq(node[1]).replace("\\n", "\n")


def kind_of(node):
    """TITLE or NOTE, read back from the size the pass gave it."""
    return TITLE if float(node.get("effects").get("font").get("size")[1]) == SIZE[TITLE] else NOTE


def run(board_dir, log=None):
    for name, rules in RULES.items():
        sh = Sheet(os.path.join(board_dir, name))
        used = set()
        pinmap = {}
        for t in sh.items("text"):
            old = source_text(t)
            match = [i for i, r in enumerate(rules) if old.startswith(r[0])]
            if len(match) != 1:
                raise SystemExit("%s: note %r matches %d rules" % (name, old[:40], len(match)))
            used.add(match[0])
            _, action, new = rules[match[0]]
            if action == DROP:
                sh.delete(t)
            elif action == PINMAP:
                pinmap[old.startswith("STM32")] = t
                continue
            else:
                x, y, _ = at_of(t)
                sh.queue(t.start, t.end, render(new, x, y, action, unq(t.get("uuid")[1])))
            if log is not None:
                log.append((name, action, old, new))
        if pinmap:
            first, second = pinmap[True], pinmap[False]
            rows = pinmap_rows(source_text(first)) + pinmap_rows(source_text(second))
            x, y, _ = at_of(first)
            uid = unq(first.get("uuid")[1])
            sh.queue(first.start, first.end, "\n\t".join(
                render(body, x + 30 * i, y, NOTE, str(uuid.uuid5(uuid.UUID(uid), tag))) for i, (tag, body) in enumerate(pinmap_notes(rows))))
            sh.delete(second)
            if log is not None:
                log.append((name, PINMAP, source_text(first) + "\n" + source_text(second), "%d rows in three aligned columns" % len(rows)))
        missing = [rules[i][0] for i in range(len(rules)) if i not in used]
        if missing:
            raise SystemExit("%s: rules matched no note: %s" % (name, missing))
        sh.commit()


if __name__ == "__main__":
    rows = []
    run(sys.argv[1], rows)
    for name, action, old, new in rows:
        print("%s\t%s\t%s\t%s" % (name, action, old.replace("\n", " / "), (new or "").replace("\n", " / ")))
