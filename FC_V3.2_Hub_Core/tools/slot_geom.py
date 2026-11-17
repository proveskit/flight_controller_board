"""Face-slot geometry for the card-edge hub core, one row per slot part (distances in mm, board centre origin).

h: slot body height above the face board (tails excluded). insert: card travel past the slot mouth at the
nominal seat. notch_w: core notch width around the slot body. tongue_w: tongue width (0.8 mm under the slot's
card width, so it floats +/-0.4 mm along the edge). Select with env CARD_SLOT.
"""
import os

FACE = 91.0 / 2 + 4.5  # face inner surface from the board centre
SLOTS = {
    # WingTAT ED08BGFBK: 15.60 overall - 3.80 tails = 11.8 body; 9.0 deep; card 13.0 wide
    "ED08": dict(h=11.8, insert=7.0, notch_w=17.5, tongue_w=12.2),
    # Kyocera AVX 00-9159-006-551-906: body 5.00 high, 14.00 long, 7.50 deep; card seats with its edge 0.00-1.00
    # above the face board (0.30 solder standoff), so travel past the mouth is 5.0 - 0.3 - 0.5 = 4.2 nominal.
    "AVX9159": dict(h=5.0, insert=4.2, notch_w=15.0, tongue_w=12.2),
}


def geom():
    g = dict(SLOTS[os.environ.get("CARD_SLOT", "AVX9159")])
    g["mouth"] = FACE - g["h"]
    g["notch_in"] = g["mouth"] - 0.5
    g["tip"] = g["mouth"] + g["insert"]
    return g
