"""Layout stage for load_switches.kicad_sch.

The U6 block ran off the right edge of A4, so the sheet becomes A3 and the U6 block slides right along
the High Power Interstage wire. The U6 enable inputs were joined by crossed local labels (the R100 row
sat level with IN3 but fed IN4); the two resistor rows swap so each sits level with its pin and is wired
to it. The GND label on IN2 becomes a GND symbol. The enable pull-downs are redrawn one per row.
"""
import os

from layout import Layout, pin_nets, transform
from sch import lib_pins, unq

G = 1.27
PULL_DOWNS = ("R67", "R68", "R76", "R77", "R78", "R79", "R87")


def pull_downs(lay, nets):
    """One row per enable line: label, resistor, ground rail. The old block stood the seven resistors
    4 mm apart with nowhere to write their references."""
    lay.strip(PULL_DOWNS)
    rows = sorted(PULL_DOWNS, key=lambda r: next(nets[(r, p)] for p in ("1", "2") if nets[(r, p)] != "GND"))
    ys = [round(142.24 + i * 6.35, 2) for i in range(len(rows))]
    for ref, y in zip(rows, ys):
        n = lay.by_ref(ref).node
        lib = lay.sheet.lib_symbol(unq((n.get("lib_name") or n.get("lib_id"))[1]))
        gnd_pin = next(p for p in ("1", "2") if nets[(ref, p)] == "GND")
        px, py = next((p[2], p[3]) for p in lib_pins(lib, 1) if p[0] == gnd_pin)
        rot = next(r for r in (0, 90, 180, 270) if transform(0, 0, r, None, px, py)[0] > 0 and transform(0, 0, r, None, px, py)[1] == 0)
        lay.place(ref, 142.24, y, rot)
        signal = lay.pin(ref, "2" if gnd_pin == "1" else "1")
        lay.route((134.62, y), signal)
        lay.glabel(nets[(ref, "2" if gnd_pin == "1" else "1")], 134.62, y, 180)
        lay.route(lay.pin(ref, gnd_pin), (149.86, y))
    for a, b in zip(ys, ys[1:]):
        lay.route((149.86, a), (149.86, b))
    lay.route((149.86, ys[-1]), (149.86, ys[-1] + 2.54))
    lay.power("GND", 149.86, round(ys[-1] + 2.54, 2))
    lay.junctions()


def run(board_dir):
    nets = pin_nets(board_dir)
    lay = Layout(os.path.join(board_dir, "load_switches.kicad_sch"))
    lay.power_base = 95
    lay.set_paper("A3")
    pull_downs(lay, nets)
    lay.delete([g for g in lay.graphics() if g.box[2] - g.box[0] < 55 and g.box[3] - g.box[1] < 10])  # three empty note boxes

    # U6 enable rows: R103 (FIRE_DEPLOY2_B) up to the IN3 row, R100 (ENABLE_Heater) down to the IN4 row
    r103, r100 = lay.island_of("R103"), lay.island_of("R100")
    lay.move(r103, -12 * G, -2 * G)
    lay.move(r100, -12 * G, 2 * G)
    lay.stretch(205, 80, 224, 82.5, -12 * G, 0)  # R104 row follows; its wire to IN1 stretches
    stub_labels = [it for it in lay.items if it.kind == "label" and it.pts[0][0] == 228.6]
    assert sorted(it.ref for it in stub_labels) == ["Deploy2_EN", "Heater_EN"]
    lay.delete(stub_labels)
    lay.add_wire((208.28, 86.36), (228.6, 86.36))
    lay.add_wire((208.28, 88.9), (228.6, 88.9))
    gnd = [it for it in lay.items if it.kind == "global_label" and it.ref == "GND"]
    assert len(gnd) == 1 and gnd[0].pts == [(231.14, 83.82)]
    lay.delete(gnd)
    lay.clone_power("#PWR01", "#PWR0501", 231.14, 83.82, 270)
    lay.commit()

    lay.stretch(195, 45, 300, 135, 50 * G, 0)  # the U6 block, along the interstage wire
    lay.move(lay.island_of("U29"), 50 * G, 30 * G)  # the payload switch goes under it
    lay.commit()

    lay.put("Face load switches", 19.05, 20.32)
    lay.add_title("High-power switch", 109.22, 20.32)
    lay.add_title("Deploy and heater switch", 251.46, 66.04)
    lay.add_title("Payload switch", 251.46, 172.72)
    lay.put("Enable pull-downs", 105.41, 132.08)
    lay.put("Limit about 600 mA", 19.05, 196.85)
    lay.put("U19, U21-U24", 19.05, 199.39)
    lay.put("Open: confirm RLIM", 109.22, 109.22)
    lay.put("Keep the U25 limit", 109.22, 115.57)
    lay.put("Open: add a diode", 109.22, 121.92)
    lay.put("U25 and U6 inputs", 109.22, 124.46)
    lay.put("Firmware, U6 enable map", 251.46, 138.43)
    lay.put("U6 limit: 2 A", 251.46, 146.05)
    lay.commit()
