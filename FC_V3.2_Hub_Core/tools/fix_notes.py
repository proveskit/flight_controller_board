"""Review finding E10: rewrite schematic text notes left over from V5e / the RP2350 and E22/E28 builds.
Notes are requirements (CLAUDE.md), so each new text states what this board actually has. Idempotent.
Usage: fix_notes.py <board_dir>"""
import re
import sys

B = sys.argv[1]
EDITS = {
    "FC_V3.2_Hub_Core.kicad_sch": [
        ('(text "4 GBit SD NAND Flash"', '(text "2 Gbit SD NAND (U2 ZDSD02GLGEAG) on SDMMC1"'),
        ('(text "Radio #1"', '(text "Radio: U13 LoRa1121F33 (LR1121)"'),
        ('(text "Modular Radios (HopeRF format)"', '(text "Radio module: NiceRF LoRa1121F33, sub-GHz + 2.4 GHz, one band at a time"'),
        ("~MUX_RESET (GPIO26) recovers a parked bus.", "~MUX_RESET (MCU PB12) recovers a parked bus."),
    ],
    "RP2350.kicad_sch": [
        ('(text "12MHz Crystal"', '(text "16 MHz HSE crystal (Y2)"'),
        ('(text "Flash"', '(text "PSRAM: U5 APS6404L 8 MB on OCTOSPI1"'),
    ],
    "watchdog.kicad_sch": [
        ('(text "D5 and D7 MUST be 1N4151WS"', '(text "D7 MUST be 1N4151WS"'),
        ('(text "C112+C114 and R62+R63 \\nset the WDT frequency"',
         '(text "WDT timing: the V5e note named C112/C114 and R62/R63; on this\\nboard the U1 timing network is C21, C24 with R17, R18, R29, R30.\\nCheck against the V5e watchdog before changing any value."'),
    ],
    "eps_side.kicad_sch": [
        ('(text "VSOLAR 9V to 40V"', '(text "VSOLAR 9 V to 32 V max (LT3652 VIN 4.95-32 V)"'),
    ],
    "load_switches.kicad_sch": [
        ('(text "ILIM Of Approximately 4A\\nRLIM = 40*kOhms/4A\\nSee Eq.7 for more\\n\\n"',
         '(text "ILIM set by RLIM per the TPS2HB50-Q1 datasheet (Eq. 7).\\nThe V5e note (RLIM = 40 kOhm*A / 4 A) does not match this part:\\nconfirm RLIM and the resulting limit before ordering."'),
    ],
}
for f, pairs in EDITS.items():
    p = f"{B}/{f}"
    s = open(p).read()
    for a, b in pairs:
        if a in s:
            s = s.replace(a, b, 1)
            print(f, "->", b[:60])
        elif b not in s:
            raise SystemExit(f"{f}: neither old nor new text found: {a[:50]}")
    open(p, "w").write(s)
# TP8 sits on RF1_IO0 (LR1121 BUSY), not reset
p = f"{B}/FC_V3.2_Hub_Core.kicad_sch"
s = open(p).read()
i = s.index('(property "Reference" "TP8"')
st = s.rindex("(symbol\n", 0, i)
en = s.index("(instances", st)
seg = re.sub(r'\(property "Value" "RESET"', '(property "Value" "RF_BUSY"', s[st:en], count=1)
open(p, "w").write(s[:st] + seg + s[en:])
print("TP8 value RF_BUSY")
