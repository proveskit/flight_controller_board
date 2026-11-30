"""f9nets.py: net sets of the F9 replay (stands in for s7nets.py). F9_MOV = replay (every recipe-laid net movable: the 24 of the s7r replay that still hold
plan copper + the 11 laid since) | joint (reviewed I2C and FIRE signal copper movable; everything else fixed) | frozen."""
import os as _os
SCOPE = ["FACE0_ENABLE", "FACE1_ENABLE", "FACE2_ENABLE", "FACE3_ENABLE", "FACE4_ENABLE", "FACE5_ENABLE", "PAYLOAD_PWR_ENABLE", "PAYLOAD_BATT_ENABLE", "ENABLE_Heater",
         "~{EFUSE_FLT}", "INH_EN1", "INH_EN2", "INH_EN3", "ILM_F0", "ILM_F1", "ILM_F2", "ILM_F3", "ILM_F4", "ILM_F5", "ILM_PAY3V3", "ILM_HEATER", "ILM_PAYBATT", "ILM_ARM"]
I2C = ["SCL1", "SDA1", "SCL0", "SDA0", "BATT_SCL", "BATT_SDA", "F0_SCL", "F0_SDA", "F1_SCL", "F1_SDA", "F2_SCL", "F2_SDA", "F3_SCL", "F3_SDA", "F4_SCL", "F4_SDA", "F5_SCL", "F5_SDA",
       "SCL_Top", "SDA_Top", "~{MUX_RESET}"]
FIRE = ["FIRE_DEPLOY1_A", "FIRE_DEPLOY1_B", "FIRE_DEPLOY2_B"]
SINCE = ["ENABLE_Heater", "FACE0_ENABLE", "FACE1_ENABLE", "FACE4_ENABLE", "ILM_F5", "ILM_PAY3V3", "ILM_PAYBATT", "INH_EN1", "INH_EN2", "PAYLOAD_BATT_ENABLE", "~{EFUSE_FLT}"]
ALL = SCOPE + I2C + FIRE
MODE = _os.environ.get("F9_MOV", "replay")
MOVABLE = {"replay": I2C + FIRE + SINCE, "joint": I2C + FIRE, "frozen": []}[MODE]
if _os.environ.get("F9_MOVSET"): MOVABLE = [x for x in _os.environ["F9_MOVSET"].split(",") if x]
