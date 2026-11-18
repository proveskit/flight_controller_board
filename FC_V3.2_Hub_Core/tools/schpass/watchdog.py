"""Layout stage for watchdog.kicad_sch. The circuit is hand-drawn heritage and stays where it is.

Removed: two empty boxes left over from parts that are gone. Notes move next to what they constrain.
"""
import os

from layout import Layout


def run(board_dir):
    lay = Layout(os.path.join(board_dir, "watchdog.kicad_sch"))
    lay.delete(lay.graphics())
    lay.put("External watchdog timer", 15.24, 22.86)
    lay.put("Do not consolidate", 15.24, 25.4)
    lay.put("U1: TLV1704AMPWPSEP", 15.24, 29.21)
    lay.put("Timeout about 24 s", 15.24, 165.1)
    lay.put("Timing network:", 15.24, 168.91)
    lay.put("C21, C22, C23:", 15.24, 175.26)
    lay.put("D7 must be", 15.24, 179.07)
    lay.put("C24 holds off", 245.11, 96.52)
    for stage, x in (("DC block and pulse detector", 91.44), ("Pulse integrator", 146.05), ("Oscillator", 208.28), ("Output buffer", 233.68)):
        lay.put(stage, x, 153.67)
    lay.commit()
