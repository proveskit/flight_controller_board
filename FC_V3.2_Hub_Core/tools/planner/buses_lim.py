"""buses_lim.py: the via limits as the gate reads them (tools/buses.py of the board under test): I2C_VIAS 6 (SDA0 7 by I2C_VIA_WAIVER), SW_VIAS 6,
FACE4_ENABLE 8 by SW_VIA_WAIVER; a net in SW_CHAIN (~{EFUSE_FLT}) is counted per link."""
LIM = {"SDA0": 7, "FACE4_ENABLE": 8}
