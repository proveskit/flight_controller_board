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
    # Samtec HSEC8-110-01-L-DV-A (print HSEC8-1XX-XX-XX-DV-X-XX rev K, hsec8.pdf sheet 1): body 7.98 +/-0.15 above
    # the face board, body (10 x 0.8) + 4.60 = 12.60 long, card cavity 9.40 REF. The cavity floor sits 2.03 above
    # the face board and the contact 3.03 REF above the floor (section A-A, scaled; 4.25 +/-0.20 is the tail-to-tail
    # span, not a height: Review 2 M1). Tip 2.50 above the face board (0.47 off the floor) = travel 5.48 past the
    # mouth, so the tongue reaches 2.00 past the 91 mm core edge and the contact lands 2.56 from the tip, on the
    # 1.00-3.80 fingers. Tongue 9.25 +/-0.10 per Samtec's mating card (hsec8-footprint.pdf p8 Fig 13, Table 13).
    # Evidence: ~/hub-core-evidence/hsec8-card/spec.json.
    "HSEC8": dict(h=7.98, insert=5.48, notch_w=13.8, tongue_w=9.25),
}


def geom():
    g = dict(SLOTS[os.environ.get("CARD_SLOT", "HSEC8")])  # HSEC8 chosen 2026-11-18; AVX cut on branch -avx
    g["mouth"] = FACE - g["h"]
    g["notch_in"] = g["mouth"] - 0.5
    g["tip"] = g["mouth"] + g["insert"]
    return g
