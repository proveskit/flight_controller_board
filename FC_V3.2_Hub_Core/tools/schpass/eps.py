"""Layout stage for eps_side.kicad_sch. The charger, monitors and regulators are heritage and stay put.

- the card-edge note sat on top of the 5 V regulator: it moves beside the card-edge connectors,
  which drop 7.62 mm to clear the regulator block
- three GND global labels drawn 0.254 mm tall beside wires that already reach a GND symbol are removed
- an empty dashed frame at the bottom left is removed, and the Load Switches sheet symbol moves there
- every block gets a title on the same style
- L1, L4, L5 no longer draw pin numbers on their coils; the 5vSW label slides clear of C5
"""
import os

from layout import Layout

G = 1.27


def run(board_dir):
    lay = Layout(os.path.join(board_dir, "eps_side.kicad_sch"))
    lay.delete(lay.graphics())
    gnd = [it for it in lay.items if it.kind == "global_label" and it.ref == "GND"]
    assert len(gnd) == 3
    lay.delete(gnd)
    for ref in ("J40", "J41", "J42", "J43"):
        lay.move(lay.island_of(ref), 0, 6 * G)
    for lib_id in ("easyeda2kicad:SPM6530T-4R7M-HZ", "easyeda2kicad:SPM6530T-3R3M-HZ"):
        lay.hide_lib_pin_text(lib_id)  # "1" and "2" were drawn on top of the inductor coils
    lay.set_label("5vSW", (351.79, 135.89), 350.52, 135.89, 0)  # it read across C5's lead
    sheet = [it for it in lay.items if it.kind == "sheet"]
    lay.move(sheet, -231 * G, 14 * G)
    lay.commit()

    lay.put("Solar power monitor", 19.05, 17.78)
    lay.put("I2C address 0x41", 54.61, 46.99)
    lay.put("Solar charger", 88.9, 40.64)
    lay.put("VSOLAR: 9 V to 32 V", 88.9, 41.91)
    lay.put("The charger output", 88.9, 45.72)
    lay.put("Battery power monitor", 101.6, 124.46)
    lay.put("I2C address 0x40", 101.6, 125.73)
    lay.put("3V3 regulator", 266.7, 53.34)
    lay.add_title("5 V regulator (radio supply)", 317.5, 113.03)
    lay.add_title("Heater and deploy outputs", 19.05, 121.92)
    lay.add_title("Face Pico-Locks", 208.28, 144.78)
    lay.add_title("Face card edges", 259.08, 144.78)
    lay.put("J40-J43 are the card-edge", 313.69, 187.96)
    lay.commit()
