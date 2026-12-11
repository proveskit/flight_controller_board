"""Grid maze router for what the reference layouts leave open (layer plan F).

KiCad python: maze_route.py <board.kicad_pcb> <stage> [--dry]     (MAZE_ONLY=text routes only the nets holding it;
                                                                    MAZE_LOG=1 prints every search of a net stage;
                                                                    MAZE_SEGS=1 the segments of a path n_check turned down;
                                                                    MAZE_ESC=REF.PAD the held way out of that pad, as a map)
The locked reference copper (recipes.py, laid by route_recipes.py) is taken as given: its tracks, vias and pours are
obstacles to other nets and part of their own net's tree. For the stage's tiles (STAGES):
  - GND pads, and rail pads over their own L5 pour, drop a via to the plane (shortest legal stub)
  - every other connection is routed to the net's tree; a pad that already carries reference copper is continued
    from that copper's free ends and vias, never from partway along a lane
  - signals go first on 0.2 mm, the wide joins of plane-net pads standing off their pour last
Obstacles live on a 0.025 mm map of where a 0.2 mm track centreline may go (other copper inflated by the 0.2 mm
clearance + half a track + 0.0125 mm rounding). Each search walks a 0.1 mm lattice anchored on its start, so a track
leaves a fine-pitch pad exactly on its centreline. Moves are 0/45/90 degrees and a turn is 45 degrees at most (no
90-degree corners). Tracks go on F.Cu, In2.Cu (L3) and B.Cu (L6, costed up for short hops); L2/L4 GND and L5 power
carry no tracks. Vias 0.6 / 0.3 mm keep 0.25 mm hole spacing and stay out of SMD pads (IC thermal pads excepted).
The RF feeds keep 1 mm of extra air on F.Cu. 0.5 mm to the board edge. Wide nets (WIDE) fall back to 0.2 mm when
the wide track cannot get in. Failures are listed by net and pad.
The net stages (STAGE_NETS: named nets across the whole board at set widths) share the obstacle map and nothing else
with the tile stages: they join a net piece by piece from exact anchors to pads (n_connect, further down). A net
stage first drops the plane-net pads that stand under its pours (n_drops_under_pours), draws the pours (N_POURS), holds
a way out for its own bare pads of the 0.5 mm class and of plane nets, then for every bare pad of the nets it does not
route (n_reserve_escapes), keeps out of the courtyards in N_NOGO and 0.5 mm off the high-impedance nodes in N_HIZ, sets
no via that would neck a current-carrying leg of an L5 pour (l5_leg), then joins the load pieces of all its nets, the
output clamps (N_OUT_CLAMP) and last the taps. A path's end in a pad does not depend on the phase of the search lattice
against that pad: n_exact moves it onto the pad's own lattice by sliding the corner before the last run.
tile_shift_test.py (on demand) moves a tile one lattice step and expects the same connections.
The bulk-signal stages (drops, mcubus: N_SIG) reuse the net-stage joins for 0.2 mm signals and plane drops; what they
add is described at STAGE_NETS and gated so the stages before them lay the same copper.
"""
import ast
import hashlib
import heapq
import importlib
import math
import os
import re
import sys
import time
import ctypes
import itertools
import weakref
from array import array

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tiles as T  # noqa: E402
from buses import BUSES, BUS_OF, FAN, LEFT_OPEN, LOCKED_VIAS  # noqa: E402
import rs_lib  # noqa: E402
import stage_cache  # noqa: E402

R = 0.025                          # obstacle map pitch
G = 0.1                            # search lattice pitch
CLR = 0.2 + R / 2
INF = CLR + 0.1                    # inflation for a 0.2 mm track centreline
EDGE = 0.5 + R / 2 + 0.1
VIA_D, VIA_DR, HOLE_CLR = 0.6, 0.3, 0.25
RF_EXTRA = 1.0
LAYERS = [pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu]
LCOST = [1.0, 1.15, 2.5]
VIA_COST = 1.6
SHADOW = 0.5         # extra cost per step inside the 0.25 mm margin of a track of the same net
TURN = 0.05
WIDE = {"VBUSP": 0.8, "VSOLAR": 0.8, "VSOLAR_INH": 0.8, "V_SOLAR_SENSE": 0.8, "RF_VCC": 0.8, "3v3SW": 0.8, "5vSW": 0.8,
        "Heater Output": 0.8, "DEPLOY1": 0.8, "DEPLOY2": 0.8, "PAYLOAD_BATT": 0.8, "ARM_RAIL": 0.8, "+3V3": 0.5,
        "PACK_RAW": 0.8, "CHG_SYS": 0.8, "PMID": 0.8, "SW1": 0.8, "SW2": 0.8, "PAYLOAD_PWR": 0.4,
        "F0_PWR": 0.4, "F1_PWR": 0.4, "F2_PWR": 0.4, "F3_PWR": 0.4, "F4_PWR": 0.4, "F5_PWR": 0.4}
VIA_SEP = 1.3        # vias of two different non-GND nets: their plane antipads must not merge into a slot (review B #2, #6)
NECK_OUT = 0.35      # a wide track leaves a narrow pad on a 0.2 mm stub this far past the pad end, then widens
STAGES = {"power": ["buck3v3", "buck5v", "charger", "deploy", "heater", "paybatt", "fsw0", "fsw1", "fsw2", "fsw3", "fsw4",
                    "fsw5", "fswp"],
          "mcu": ["mcu", "mcu_aux", "psram", "sdnand"],
          "radio": ["radio"],
          "sensors": ["i2cmux", "imu", "mag", "tmp_bt11", "tmp_bt12", "tmp_bt13", "tmp_bt14", "ntc_bt11", "rtc", "coin", "qwiic", "ilmadc"]}
# Stages that route named nets across the whole board (connector stage): net short name -> track width on outer
# copper, mm. Width goes by layer class (n_lcost): outer copper is 35 um, inner 15.2 um, so a net wider than INNER_MAX
# (the 1 A class and up) runs on F.Cu and B.Cu and pays INNER_COST per mm on L3, which leaves it a hop there and no
# run; a 2 A net changes layer on three vias (MULTI_VIA). Face power and USB at 0.5 mm; VSOLAR collects six faces on a
# 1.5 mm trunk.
# A net stage routes its nets in the order its table lists them. A load pad is joined at the table width, a tap at
# TAP_W (n_is_load says which is which).
# "pack": the pack and solar current loop, routed before any other net-stage copper (stage 5 review B1, B2).
# "feeds": VBUSP pads that stand off their L5 pour (battery entry Q38, D15) drop to it. The watchdog's V+ pads are
# part of its drawn tile (recipes.watchdog_tlv1704).
STAGE_NETS = {"feeds": {"VBUSP": 0.5},
              # short links first (the FET-to-FET and FET-to-shunt hops), then the cell and fuse runs, the long charge run last
              "pack": {"PROT_MID": 1.5, "PACK-": 1.5, "B-": 1.5, "INHIB_B": 1.5, "SOL_M1": 1.5, "SOL_M2": 1.5, "PACK_RAW": 1.5, "INHIB_MID": 1.5,
                       "INHIB_MID2": 1.5, "VSOLAR_INH": 1.5, "PACK_LS": 1.5, "VBATT_SENSE": 1.5, "C14P": 1.5, "C13P": 1.5, "C11P": 1.5, "C12P": 1.5,
                       "BM": 1.5, "Dir_Chrg_In": 0.8},
              # the e-fuse outputs leave fixed three-via rows for connectors close by: before VSOLAR, which can run anywhere
              "outputs": {"Heater Output": 1.5, "DEPLOY2": 1.5, "DEPLOY1": 1.5, "PAYLOAD_BATT": 1.5, "VSOLAR": 1.5,
                          "PAYLOAD_PWR": 0.5, "VBUS": 0.5,
                          "F0_PWR": 0.5, "F1_PWR": 0.5, "F2_PWR": 0.5, "F3_PWR": 0.5, "F4_PWR": 0.5, "F5_PWR": 0.5}}
# The bulk-signal stages (stage 6) run after the stages above, whose copper is locked (N_LOCKED): a locked stage plans
# with the locked tables only (n_tables), and every rule added for signals is gated on N_SIG, so a from-scratch build
# lays the locked copper as before. A signal stage routes every net at 0.2 mm on single vias, each piece as a tap,
# nearest to the net's tree first from its middle pad, on L3 for a long run (N_SIG_LCOST), with a limit on the vias a
# net may add (buses.py), the bus nets in the order of their pins on the MCU (n_river), and holds a way out for every
# bare pad it does not route.
# "drops", the scripted pre-pass, in table order: GND pads that no ground copper reaches drop to the planes
# (n_gnd_drops: 0.3 mm stub, via within N_DROP_NEAR of the pad, a second via for an IC ground or a hot-loop
# capacitor), plane-net copper that stands off its pour is joined to it, then the RTC backup link R64 to BT1.
# The watchdog's nets are not routed here: the tile is drawn whole (recipes.watchdog_tlv1704, tiles.py), after five
# trials of this stage left 7 to 9 of its 32 connections open on the solved tile. A signal stage keeps N_GUARD_CLR
# from the pads, tracks and vias of its input nets (N_GUARD_NETS). The timer node WDT_DISABLE leaves the tile on a
# via beside R31 / C23 and still has its leg to J16 pin 9 and J4 to make (a later step: on L3, north-west from the via).
# "mcubus": the buses that end on the MCU (buses.py), from the escape vias of its drawn fan-out (recipes.MCU_FAN): a
# pin that has its via is continued from the via only (n_anchors), on the escape class inside the mcu_escape area
# (N_ESC, further down), and a via of the other piece is an end as good as a pad (n_connect), so a bus whose far end is drawn too is
# joined via to via. Routed now: the SD NAND's six lines, SWCLK, SWDIO and BOOT0; the PSRAM's six lines are drawn
# whole (recipes.psram_landing, recipes.spi0_bus) and the stage finds them joined, and so are the radio's control lines
# (recipes.radio_control).
N_LOCKED = ("feeds", "pack", "outputs")
N_GUARD_NETS = ("Net-(U1D-+)", "Net-(U1D--)", "Net-(U1B-+)", "Net-(U1B--)", "Net-(U1C-+)", "Net-(U1A--)", "WDT-VP", "WDT_DISABLE",
                "Net-(C21-Pad2)", "Net-(C24-Pad2)")
N_GUARD_CLR = 0.3    # a signal stage's copper stays this far from a guarded net's pads, tracks and vias
N_DROP_NEAR = 1.5    # a GND drop's via stands within this of its pad
N_SIG_LCOST = (1.0, 0.8, 2.5)      # cost per mm on F.Cu, L3, B.Cu: two vias (VIA_COST each) pay for themselves on L3 after 16 mm
N_QUIET = ("U7", "U15", "IC3", "U32", "U33", "U34", "U35", "TH1")      # sensors: no signal of another part on their layer within 1 mm
STAGE_NETS["drops"] = dict([("GND", 0.3), ("+3V3", 0.3), ("RF_VCC", 0.3)] + [("Net-(BT1-+-Pad1)", 0.2)])
STAGE_NETS["mcubus"] = {n_: 0.2 for v_ in BUSES.values() for n_ in v_["nets"] if n_ not in LEFT_OPEN}
MULTI_VIA = {"VSOLAR_INH", "VSOLAR", "DEPLOY1", "DEPLOY2", "Heater Output", "PAYLOAD_BATT", "PACK_RAW", "B-", "PACK_LS", "VBATT_SENSE",
             "C11P", "C12P", "C13P", "C14P", "BM", "PROT_MID", "INHIB_B", "INHIB_MID", "INHIB_MID2", "SOL_M1", "SOL_M2"}
INNER_MAX = 0.5      # widest track a net stage lays on inner (0.5 oz) copper at no extra cost
INNER_COST = 30.0    # cost per mm of a wider track on inner copper, against 1.0 on F.Cu
TAP_W = 0.25         # a tap (no load current: sense, gate reference, clamp, pull resistor) is joined at this width, on single vias
# A net stage keeps out of these courtyards on the layers named (0 F.Cu, 1 L3, 2 B.Cu), vias included; a net with a
# pad on the part is excepted. U13: nothing under the radio module on F.Cu (stage 5 review M1). U18: no wall through
# the MCU on L3 or B.Cu, where its own signals fan out (M2).
# Each entry: part, layers, courtyard grown by (west, north, east, south) mm, whether the part's own nets may enter,
# and the other nets that may. The 3 mm east of U18 on L3 and B.Cu are the lanes its east pin rows escape through;
# Dir_Chrg_In and VBATT_SENSE ran 0.8 and 1.0 mm outside the courtyard there and closed them (stage 5 review 2, X5).
# F.Cu stays open. The heater e-fuse stands against the MCU and its exit row is inside the strip: Heater Output leaves it there.
# A sixth value holds options. wide: the entry binds only the nets this stage routes at that width or wider, and not a
# net with a pad of its own inside the box (it has to get there). pads: the box of the part's pads, not its courtyard.
# strip: the box is only the part the courtyard is grown by, east of it. The top-layer strip of N_EAST_VIA east of U18
# takes no via (a via stands on every layer) of a net foreign to the MCU: with the fan-out drawn no bare pad holds a
# lane there any more, and Heater Output set its three-via row at x 171.75, 0.42 mm from the MCU area and across the
# lanes of pins 59 to 64 (stage 6 review A, m1). Its tracks on L3 and B.Cu still pass. Trials: the L3 / B.Cu strip shut
# to it for 1.5 mm left it no way out at 1.5 mm (NARROW at U48.5); 1.0 mm of this strip moved the row 0.7 mm east
# (x 172.45) and left its B.Cu trunk across the pins; at 2.3 mm it stays on L3 from its exit vias at the e-fuse, with
# no via row and nothing on B.Cu beside the MCU.
# U15: no copper of the 1.5 mm class within T.MAG_KEEP of the magnetometer's body, on any layer (stage 5 review 3, M2).
# (Shutting the first 1.6 mm of the strip to Heater Output as well, stage 5 review 3, m1, left it no way out at 1.5 mm:
# D24's ground vias stand at x 172.3 and 173.2, the pack stage's trunk closes the south and east, and the stage joined
# U48.5 at 0.6 mm on single vias. The strip stays open to it.)
# Y2, Y3 and their load capacitors: no net-stage track on F.Cu and no via within 1.0 mm of the crystals' courtyards or
# 0.8 mm of the capacitors' (m3: PAYLOAD_BATT ran 0.255 mm from the LSE_IN pad on F.Cu). B.Cu and L3 stay open, with
# both ground planes between them and the crystals: shut too, PAYLOAD_BATT found no way from U49 to J18 at all (the
# ground vias of D25, C91 and C92 close the west, the MCU the east).
N_EAST_VIA = 2.3
N_NOGO = [("U13", (0,), (0, 0, 0, 0), True, ()), ("U18", (1, 2), (0, 0, 0, 0), True, ()),
          ("U18", (1, 2), (0, 0, 3.0, 0), False, ("Heater Output",)), ("U18", (0,), (0, 0, N_EAST_VIA, 0), True, (), dict(strip=True)),
          (T.MAG, (0, 1, 2), (T.MAG_KEEP,) * 4, False, (), dict(wide=1.5, pads=True))] + \
    [(y_, (0,), (1.0,) * 4, False, ()) for y_ in ("Y2", "Y3")] + [(c_, (0,), (0.8,) * 4, False, ()) for c_ in ("C89", "C90", "C91", "C92")]
# High-impedance nodes (tiles.py, the watchdog tile's hiz=): a net stage keeps N_HIZ_CLR from their pads (stage 5
# review 3, m5: a VBUSP track 0.22 mm from the watchdog's U1D+ feedback node, a BM tap 0.30 mm from WDT_DISABLE, which
# hangs on 4.7 M) and N_GUARD_CLR from their drawn tracks and vias. Round the pads of the watchdog tile's own parts
# only: the same room round the J4 header's WDT_DISABLE pin shut VSOLAR's one way out of the north connector J41 at
# 1.5 mm, 2 mm away (NARROW VSOLAR J41.2 0.5 mm). No net foreign to the tile runs on L3 under the parts of hiz l3
# (N_NOGO below): L2 is solid ground under the nodes, and nothing switches on the far side of it.
_WD = next(t_ for t_ in T.TILES if t_["name"] == "watchdog")
N_HIZ = _WD["hiz"]["nets"]
N_HIZ_CLR = max(_WD["hiz"]["pad_keep"].values())
N_HIZ_PARTS = set(T.members(_WD))
N_NOGO += [(r_, (1,), (_WD["hiz"]["l3_grow"],) * 4, False, (), dict(members=tuple(T.members(_WD)))) for r_ in _WD["hiz"]["l3"]]
# Plane slots (stage 5 review 2, X3). Two barrels whose antipads merge in a plane leave a slot there. A net stage lays
# no track centre line over a slot that holds no barrel of its net, pays SLOT_OWN per mm inside a slot of its own (it
# ends on the barrel, it does not cross), ROW_NARROW for a three-via row at the narrow pitch (its antipads merge) and
# NEAR_OWN for a single via that would merge with a barrel already standing.
SLOT_CLR = 0.25      # clearance of the plane zones (layer_plan.py): antipad radius = land radius + this
SLOT_WEB = 0.19      # antipads closer than this merge (the zones' minimum width is 0.2 mm)
SLOT_OWN, ROW_NARROW, NEAR_OWN = 2.0, 2.0, 2.0
# L5 pours a net stage keeps its vias out of, and an antipad clear of, at L5_COST mm of track per via (stage 5 review
# 2, X2: three via rows of this stage necked the 4 mm VBUSP strip to 1.2 mm). A cost, not a wall: the cell fuses stand
# on the strip's corner and BM has to go down beside them. The +3V3 background is not listed: it is the board.
# L5_SHUT: nets that set no via in a kept pour at all. VSOLAR collects six faces and can change layer anywhere; at the
# cost alone its run to the north connector laid two three-via rows across the VBUSP strip (y 125, x 148.2 to 152.9)
# once the cell fuses had moved away from there, and the strip's cut fell from 2.1 to 0.6 mm.
# (A wall for every net with no pad over the pour was tried: Dir_Chrg_In then found no way east of the MCU.)
L5_KEEP = ("VBUSP", "RF_VCC")
L5_COST = 15.0
L5_SHUT = ("VSOLAR",)
# The leg rule (stage 5 review 3, M1: three C12P vias stood diagonally across the 4 mm VBUSP strip and left 1.8 mm of
# it). No net-stage via of another net may leave less than L5_LEG_MIN of a kept pour's copper on a line through it
# from edge to edge of the pour: the two ways from the via's antipad to the pour's edge, nearly opposite (L5_LEG_TURN
# degrees apart or more, so the corner of a bend is no neck but the throat between two corners is), measured in
# copper, the antipads of other nets' barrels on the way left out. In a 4.0 mm leg that leaves a via the leg's edge
# (a bite of 1.0 mm); wider parts of a pour stay open. A rule about what is left, not a wall.
# The rule holds where the pour carries current from its source to a load (tiles.L5_FEED): the sheet is solved once
# per stage on a L5_CELL grid, one unit in at the source and an equal share out at every load, and a cell is live
# where more than L5_LIVE of one load's share crosses one of its edges. A dead end behind a load's own vias is not:
# with the whole of the heater e-fuse's island shut, Heater Output set its three-via row in the lanes east of the MCU.
# tools/l5_leg_check.py measures the result on the finished board as a minimum cut.
L5_LEG_MIN, L5_LEG_TURN = 3.0, 150.0
L5_CELL, L5_LIVE = 0.5, 0.02
# Vias a net stage sets in a pad before it routes: pad -> how many, in a row along the pad's long axis, VIP_PITCH apart
# (hole to hole 0.275 mm), joined on B.Cu. The cell side of each string fuse goes down in its pad and leaves on B.Cu,
# so no copper of a string terminal lies under a fuse body (stage 5 review 2, X4: C12P ran under F2 and F1 as a pour,
# the C13P and C14P via rows stood against and under F3 and F4). F2.1 and F1.1 stand over the gap between the RF_VCC
# and VBUSP pours, so neither row stands in the VBUSP strip any more (X2). A net stage lays nothing between the pads
# of a fuse (n_fuse_bodies); tile_rule_check.py fails the build on copper there.
# Tap pads of a stage's own nets that keep a way out like the bare pads of other nets do (n_reserve_escapes), via spot
# held on every layer: R139.1, the gate resistor of Q4 on VSOLAR, which VSOLAR's own trunk at Q4 closed in.
N_HOLD = {"outputs": ("R139.1",)}
# A bare pad whose way out is named, not searched: pad -> (dx, dy, r), the via spot's centre from the pad's centre and
# the radius held round it on the pad's layer (the via's land and r - 0.3 mm of room for its centre), with the lane
# from the pad. Every net stage holds it. Q11.1, the gate of the third solar inhibit FET (INH_EN3): the escape a
# stage searched was the nearest spot on F.Cu, between the gate and the source pad, and the USB pair on L3 shut it
# later; the two PACK- taps at Q11.2 then closed the pad in (stage 6 review B2). The L3 USB pair (x 171.6) and SDA1
# on B.Cu take no via between x 171.1 and 172.95, F5_SDA on L3 none west of 170.6: the spot stands north-west of the
# gate, on the side INH_EN3 leaves for, and the PACK- tap from Q11.2 to Q9.2 goes round it.
N_SPOT = {"Q11.1": (-0.5, -0.9625, 0.45)}
# Pads a locked stage keeps this far from, where the board's 0.2 mm is not enough: the same gate (layout call of
# 2026-11-28: no PACK- copper within 0.3 mm of it; the tap ran 0.237 mm under it).
N_PAD_KEEP = {"Q11.1": 0.3}
# Taps a net stage draws before it routes: (net, width, layer index, first pad, the points that follow, each from that
# pad's centre in mm). The stage finds the pads joined and searches the rest. Q11.2 to Q9.2 on F.Cu: north out of the
# source pad and east above Q11.1's named spot; its last 1.4 mm on x 171.7 and its end in Q9.2 are the searched tap's.
N_DRAWN = {"pack": [("PACK-", TAP_W, 0, "Q11.2", ((0.0, -1.4), (0.4, -1.8), (1.4, -1.8), (1.6, -2.0), (1.6, -3.4), (2.05, -3.85)))]}
# R131.1, BM's filter resistor at the protector, takes one via in its pad: the B- tap laid before BM's closed the pad in
# once its line moved 0.35 mm, and a held escape did not help (the PACK_LS run on B.Cu then boxed the held spot in).
# Set before anything is routed, the via is the tap's way down and the rest goes round it.
N_VIP = {"pack": {"F2.1": 3, "F1.1": 3, "F3.1": 3, "F4.1": 3, "R131.1": 1}}
VIP_PITCH = 0.575
# Pours a net stage draws before it routes: (net, layer, [rectangle, ...]); a rectangle is the box of the pads named,
# grown by (west, north, east, south) mm. KiCad's fill keeps the clearance to everything else; the pour then is copper
# of its net like a reference pour (zone name recipe:net:<stage>). Facing source or drain pads of series FETs are
# joined this way, with no track between them and no via (review B2, B4); a pin group narrower than its net gets a
# land the full-width track ends in. A rectangle marked "land" is where tracks leave the pour from.
N_POURS = {"pack": [("PACK-", "F", [("Q41.1 Q41.3 Q3.1 Q3.3", (0, 0, 0, 0))]),
                    ("PROT_MID", "F", [("Q6.5 Q6.8 Q5.5 Q5.8", (0, 0, 0, 0))]),
                    ("INHIB_B", "F", [("Q2.1 Q2.3 Q37.1 Q37.3", (0, 0, 0, 0))]),
                    ("SOL_M1", "F", [("Q4.5 Q4.8 Q39.1 Q39.3", (0, 0, 0, 0))]),
                    ("SOL_M2", "F", [("Q40.1 Q40.3 Q39.5 Q39.8", (0, 0, 0, 0))]),
                    # B- (both strings, 5 A): from the Q5 source pins under the package and down the free channel west
                    # of Q41 to the cell tab BT12.2 on F.Cu; tab to tab (one string) on B.Cu. No via (review B3).
                    ("B-", "F", [("Q5.1 Q5.3", (2.8, 0.2, 0, 1.65)), ("Q5.1 BT12.2", (-7.15, -0.85, -1.4, 0)), ("BT12.2", (0, 0, 0, 0))]),
                    # (wider between the tabs, where the vias of the face 2 switch stand in the strip)
                    ("B-", "B", [("BT11.2 BT12.2", (0, 0, 0, 0)), ("BT11.2 BT12.2", (-8.6, 1.0, -8.6, 3.0))]),
                    ("BM", "B", [("BT13.2 BT14.2", (0, 0, 0, 0))]),      # cell tab to cell tab, under the watchdog
                    ("PACK_RAW", "F", [("F3.2 F5.1", (0, 0, 0, 0)), ("F4.2 F3.2", (0, 0, 0, 0))]),
                    ("Dir_Chrg_In", "F", [("F5.2 R109.1", (0, 0, 0, 0))])],
           "outputs": []}
# The piece a net's tree grows from (the sink every branch should reach by a short way): with it, the load pieces are
# joined nearest-to-the-tree first, so a far connector meets the trunk and is not chained through another connector.
N_ROOT = {"VSOLAR": "Q4.3"}
# Search window margin, mm, beyond the box of the start and its goals (8 by default for a load connection): a net whose
# straight line is shut needs the room to go round. Dir_Chrg_In runs from J16 in the north to the shunt south of the MCU
# on one x, and has to pass east of the lanes kept free beside U18 (N_NOGO).
N_WINDOW = {"Dir_Chrg_In": 18.0}
N_SIG_WINDOW = 6.0   # the same for a signal stage's joins
DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]

# MAZE_TIMING=1 prints where the stage's wall time went: board load, map set-up, the searches, fill and save
_TIMING = bool(os.environ.get("MAZE_TIMING"))
_T = {"start": time.perf_counter()}
_CALLS = {}


def _timed(name, fn):
    if not _TIMING:
        return fn

    def run(*a, **k):
        t = time.perf_counter()
        try:
            return fn(*a, **k)
        finally:
            _T[name] = _T.get(name, 0.0) + time.perf_counter() - t
            _CALLS[name] = _CALLS.get(name, 0) + 1
    return run


PCB, STAGE = sys.argv[1], sys.argv[2]
N_SIG = STAGE in STAGE_NETS and STAGE not in N_LOCKED
if N_SIG:
    # signals: the MCU's own nets use the lanes kept free east of it; L3 stays clear under the crystals and their
    # capacitors as well; the sensors keep signals of other parts 1 mm off on their own layer
    N_NOGO = [e_[:3] + (True,) + e_[4:] if e_[:3] == ("U18", (1, 2), (0, 0, 3.0, 0)) else e_ for e_ in N_NOGO] + \
        [(r_, (1,), (0.0,) * 4, False, ()) for r_ in ("Y2", "Y3", "C89", "C90", "C91", "C92")] + \
        [(r_, None, (1.0,) * 4, True, ()) for r_ in N_QUIET]


def n_tables():
    """The net tables a stage plans with: a locked stage knows the locked stages only, as when its copper was laid."""
    return [STAGE_NETS[s_] for s_ in N_LOCKED] if STAGE in N_LOCKED else list(STAGE_NETS.values())
DRY = "--dry" in sys.argv
_HERE = os.path.dirname(os.path.abspath(__file__))
_LOADED = {}      # file, relative to tools/ -> sha256 of its bytes as this run loaded them


def _loaded(path, data=None):
    """Note a file this run has just loaded: the bytes it read (data), or the file as it stands at this moment."""
    if data is None:
        with open(path, "rb") as f_:
            data = f_.read()
    _LOADED[os.path.relpath(path, _HERE)] = hashlib.sha256(data).hexdigest()


def _tools_modules():
    """The file of every module this run has imported from tools/, this file among them."""
    out = set()
    for m_ in list(sys.modules.values()):
        f_ = os.path.abspath(getattr(m_, "__file__", None) or "")
        if f_.startswith(_HERE + os.sep) and f_.endswith(".py"):
            out.add(f_)
    return out


def _note_modules():
    """Note every tools/ module that has been imported since the last call, as it stands now: called right after each
    place this file imports, so the bytes noted are the bytes loaded."""
    for f_ in sorted(_tools_modules()):
        if os.path.relpath(f_, _HERE) not in _LOADED:
            _loaded(f_)


def _stage_imports(stage):
    """Import the tools/ modules this stage imports after this file's own top: the search's glue, and every module
    maze_net.py names in an import anywhere in it (maze_net.py is executed, not imported, so --inputs reads its
    imports from its text). Both --inputs and the run call this, so both list the same modules."""
    if stage in STAGE_NETS:
        if os.environ.get("MAZE_RUST", "") != "0":
            importlib.import_module("maze_rs_glue")
        with open(os.path.join(_HERE, "maze_net.py"), "rb") as f_:
            tree = ast.parse(f_.read())
        for n_ in ast.walk(tree):
            names = [a_.name for a_ in n_.names] if isinstance(n_, ast.Import) else [n_.module] if isinstance(n_, ast.ImportFrom) and n_.module else []
            for name in names:
                if os.path.exists(os.path.join(_HERE, name.split(".")[0] + ".py")):
                    importlib.import_module(name)
    _note_modules()


def _input_files(stage):
    """The files, beside the board and its rule files, that decide this stage's result: every tools/ module the run has
    imported (read from sys.modules, so a new import is in the stage cache's key without a word here), maze_net.py,
    which is executed and not imported, and the Rust libraries. A file a stage reads in another way (open, exec, a
    library) is in no list until it is added here: a missing one makes a stale hit in the stage cache."""
    files = sorted(_tools_modules())
    if os.environ.get("MAZE_PAINT", "") != "0" and os.path.exists(rs_lib.path("paint_rs")):
        files.append(rs_lib.path("paint_rs"))
    if stage in STAGE_NETS:
        if os.environ.get("MAZE_RUST", "") != "0" and os.path.exists(rs_lib.path("maze_rs")):
            files.append(rs_lib.path("maze_rs"))
        files.append(os.path.join(_HERE, "maze_net.py"))
    return files


def _input_rows(stage):
    """One row for everything but the board and its rule files that decides this stage's result (stage_cache.py makes
    the key of them): the files of _input_files with the hash _loaded noted, the KiCad and python versions, the
    settings. A file in the list that was never noted is a KeyError: the list and the loads have come apart."""
    rows = ["file %s %s" % (os.path.relpath(f_, _HERE), _LOADED[os.path.relpath(f_, _HERE)]) for f_ in _input_files(stage)]
    rows += ["kicad " + pcbnew.GetBuildVersion(), "python " + sys.version.split()[0]]
    rows += ["env %s %s" % (k_, os.environ[k_]) for k_ in sorted(os.environ)
             if (k_.startswith("MAZE_") and k_ != "MAZE_VARIANT") or k_ in ("PYTHONHASHSEED", "TILE_ORDER")]
    # a variant (variant.py) enters the key of the net stages it binds, as written for that stage: the locked stages
    # and the net stages it leaves alone keep their entries
    if stage in STAGE_NETS:
        import variant  # noqa: E402
        if variant.stage_key(os.environ.get("MAZE_VARIANT", ""), stage):
            rows.append("variant " + variant.stage_key(os.environ["MAZE_VARIANT"], stage))
    return rows


if PCB == "--inputs":
    # maze_route.py --inputs <stage>: the rows of this stage with the files as they stand now, before the stage runs.
    # The run itself prints "inputs <hash of the same rows>" from the bytes it loaded: stage_cache.py stores a result
    # only when the two agree, so a file saved while the stage ran is never kept under the key of the file before it.
    _stage_imports(STAGE)
    for f_ in _input_files(STAGE):
        _loaded(f_)
    print("\n".join(_input_rows(STAGE)))
    sys.exit(0)
# the run imports here what --inputs imported, and holds every later import against it (_late, before the board is
# written): a module --inputs does not see is in no key
_stage_imports(STAGE)
_KEYED = set(_input_files(STAGE))
# the board, its project file and its rules file as this run loads them, for the stage cache to hold against its key:
# read once before pcbnew reads them and compared after, so the rows are of the bytes pcbnew loaded
_BOARD_ROWS, _BOARD_RAW = stage_cache.board_rows(PCB)
b = pcbnew.LoadBoard(PCB)
if stage_cache.raw_stamp(PCB) != _BOARD_RAW:
    sys.exit("stage %s: %s, its project file or its rules file changed while the board was loaded" % (STAGE, PCB))
_T["loaded"] = time.perf_counter()
# The net stages' A* (n_search) runs in Rust (tools/maze_rs, built by build_maze_rs.sh): the same board as the Python
# search, bit for bit (same board hash on all nine stages, and no search of outputs, drops or mcubus differs in compare
# mode). Rust is the default when the library is built; without it the Python search runs. MAZE_RUST=0 keeps the
# Python search, 1 insists on Rust, 2 runs both on every search and names any difference.
MAZE_RUST = os.environ.get("MAZE_RUST", "")
_RS = None
if STAGE in STAGE_NETS:
    if MAZE_RUST != "0":
        import maze_rs_glue as RS  # noqa: E402
        try:
            _RS = RS.load()
        except RuntimeError as e_:
            print("FAIL", e_)
            sys.exit(1)
        if _RS is None and MAZE_RUST:
            print("FAIL MAZE_RUST=%s but %s is not built: run tools/build_maze_rs.sh" % (MAZE_RUST, RS.LIB))
            sys.exit(1)
        if _RS is not None:
            _loaded(RS.LIB)
            assert _RS.mz_slot_nets(0, None, 0) == 0      # SLOT_NETS[0], the empty set
    print("n_search: %s" % ("Python (MAZE_RUST=0)" if MAZE_RUST == "0" else "Python (maze_rs is not built: tools/build_maze_rs.sh)" if _RS is None
                            else "Rust and Python compared" if MAZE_RUST == "2" else "Rust"))
# the board's items in a fixed order, not the order KiCad saved them in (that order changes from save to save and decided
# equal-cost choices: two from-scratch builds gave different copper)
FPS = sorted(b.GetFootprints(), key=lambda f_: f_.GetReference())
TRKS = sorted(b.GetTracks(), key=lambda t_: (t_.GetNetname(), t_.GetLayer(), t_.GetClass(), t_.GetStart().x, t_.GetStart().y,
                                             t_.GetEnd().x, t_.GetEnd().y, t_.GetWidth() if t_.GetClass() != "PCB_VIA" else t_.GetDrill()))
ZNS = sorted(b.Zones(), key=lambda z_: (z_.GetZoneName(), z_.GetNetname(), z_.GetLayer(), z_.GetBoundingBox().GetLeft(), z_.GetBoundingBox().GetTop(),
                                        z_.GetBoundingBox().GetWidth(), z_.GetBoundingBox().GetHeight()))
mm, MM = pcbnew.ToMM, pcbnew.FromMM
bb = b.GetBoardEdgesBoundingBox()
X0, Y0 = mm(bb.GetLeft()) - 1, mm(bb.GetTop()) - 1
NX, NY = int((mm(bb.GetWidth()) + 2) / R) + 1, int((mm(bb.GetHeight()) + 2) / R) + 1
N = NX * NY
code, name_of = {}, {}


def ncode(n):
    if n not in code:
        code[n] = len(code) + 1
        name_of[code[n]] = n
    return code[n]


# The escape class (the mcu_escape rule area on the courtyard of buses.FAN, FC_V3.2_Hub_Core.kicad_dru): in a stage of
# N_ESC a track that lies wholly inside the area is 0.15 mm wide and keeps 0.15 mm from copper that lies wholly inside
# it too, and the area's 0.5 mm vias are taken at their own size, with the 0.15 mm antipad the planes give them there.
# The map stays the map of a 0.2 mm centreline: inside ESC_CELL an enclosed obstacle is grown by ESC_INF, the inflation
# of the 0.15 mm class, and n_commit lays what runs inside ESC_SPLIT at ESC_W. The 0.2 mm band between the two boxes is
# full clearance on a 0.15 mm track, so a split may move by up to ESC_MIN to keep both pieces that long. The stage sets
# no 0.5 mm via of its own: every pin has its via from the drawn fan-out (recipes.MCU_FAN).
N_ESC = ("mcubus",)
ESC_W = 0.15
ESC_INF = 0.15 + ESC_W / 2 + R / 2
ESC_MIN = 0.2
ESC_AREA = ESC_SPLIT = ESC_CELL = None
if STAGE in N_ESC:
    _bb = next(f_ for f_ in FPS if f_.GetReference() == FAN).GetCourtyard(pcbnew.F_CrtYd).BBox()
    ESC_AREA = (mm(_bb.GetLeft()), mm(_bb.GetTop()), mm(_bb.GetRight()), mm(_bb.GetBottom()))
    ESC_SPLIT = (ESC_AREA[0] + 0.3, ESC_AREA[1] + 0.3, ESC_AREA[2] - 0.3, ESC_AREA[3] - 0.3)
    ESC_CELL = (ESC_SPLIT[0] + ESC_MIN + R, ESC_SPLIT[1] + ESC_MIN + R, ESC_SPLIT[2] - ESC_MIN - R, ESC_SPLIT[3] - ESC_MIN - R)


def esc_in(x, y, r=0.0):
    """Is a round of radius r at (x, y) wholly inside the escape area?"""
    return ESC_AREA is not None and ESC_AREA[0] + r <= x <= ESC_AREA[2] - r and ESC_AREA[1] + r <= y <= ESC_AREA[3] - r


def esc_split(a, e, w):
    """A planned segment as the pieces [(a, e, width)] it is laid in: ESC_W where it runs inside ESC_SPLIT."""
    if ESC_SPLIT is None or w > 0.2 + 1e-9:
        return [(a, e, w)]
    L = math.dist(a, e)
    t0, t1 = 0.0, 1.0
    for p0, d, lo, hi in ((a[0], e[0] - a[0], ESC_SPLIT[0], ESC_SPLIT[2]), (a[1], e[1] - a[1], ESC_SPLIT[1], ESC_SPLIT[3])):
        if abs(d) < 1e-9:
            if not lo <= p0 <= hi:
                return [(a, e, w)]
            continue
        u0, u1 = sorted(((lo - p0) / d, (hi - p0) / d))
        t0, t1 = max(t0, u0), min(t1, u1)
    if t1 - t0 <= 1e-9 or (t1 - t0) * L < ESC_MIN:
        return [(a, e, w)]                    # outside, or so little inside that it stays in the full-clearance band
    if t0 * L < ESC_MIN:
        t0 = 0.0                              # a short piece outside stays on the narrow track, inside the area still
    if (1.0 - t1) * L < ESC_MIN:
        t1 = 1.0

    def at(t):
        return (round(a[0] + (e[0] - a[0]) * t, 4), round(a[1] + (e[1] - a[1]) * t, 4))
    return [(at(u), at(v), x) for u, v, x in ((0.0, t0, w), (t0, t1, ESC_W), (t1, 1.0, w)) if v - u > 1e-9]


cl = [array("i", [0]) * N for _ in LAYERS]     # centreline map: 0 free, net code, -1 blocked
cu = [array("i", [0]) * N for _ in LAYERS]     # exact copper owner
tk = [array("i", [0]) * N for _ in LAYERS]     # tracks only, grown 0.25 mm: a new track of the same net pays to run in here
padf = [bytearray(N) for _ in LAYERS]          # non-thermal SMD pad copper: no via here
ovr = [bytearray(N) for _ in LAYERS]           # pad centreline cells forced over a neighbour's inflation: 0.2 mm only
# paint() runs in Rust when tools/paint_rs is built (build_maze_rs.sh): the same maps, cell for cell. MAZE_PAINT=0 keeps
# the Python paint. A library of its own, so the locked stages load nothing of the net stages' search (maze_rs).
PAINT_LIB = rs_lib.path("paint_rs")


class _Grid(ctypes.Structure):
    _fields_ = [("x0", ctypes.c_double), ("y0", ctypes.c_double), ("r", ctypes.c_double), ("nx", ctypes.c_int), ("ny", ctypes.c_int)]


_PT = None
if os.environ.get("MAZE_PAINT", "") != "0" and os.path.exists(PAINT_LIB):
    _PT = rs_lib.load("paint_rs")
    if getattr(_PT, "pt_abi_size", lambda: 0)() != ctypes.sizeof(_Grid):
        sys.exit("%s does not fit maze_route.py: its Grid is %d bytes, _Grid is %d. Make paint_rs/src/lib.rs and _Grid agree, then run tools/build_maze_rs.sh"
                 % (PAINT_LIB, getattr(_PT, "pt_abi_size", lambda: 0)(), ctypes.sizeof(_Grid)))
    _PT = _PT.pt_paint
    _loaded(PAINT_LIB)
    _PT.argtypes = [ctypes.POINTER(_Grid), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                    ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_double), ctypes.c_double]
    _PT.restype = None
    _PT_GRID = _Grid(X0, Y0, R, NX, NY)
    _PT_CL, _PT_CU, _PT_TK = ([a_.buffer_info()[0] for a_ in m_] for m_ in (cl, cu, tk))      # the arrays are never resized
    _D4, _DN = ctypes.c_double * 4, {n_: ctypes.c_double * n_ for n_ in (3, 4, 5)}
holes = {}
BAR = []                                       # barrels: (x, y, land radius, net code)
BARG = {}                                      # the same by 2 mm square, for slot_near
HELD = set()                                   # (net code, x, y) of via spots held for a pad
SLOTS = []           # per track layer: cell -> index into SLOT_NETS (0: no slot); empty outside the net stages
SLOT_NETS = [frozenset()]
_slot_id = {}


def K(x, y):
    i, j = int(round((x - X0) / R)), int(round((y - Y0) / R))
    return j * NX + i if 0 <= i < NX and 0 <= j < NY else -1


def cells(box, infl):
    i0, j0 = max(0, int((box[0] - infl - X0) / R)), max(0, int((box[1] - infl - Y0) / R))
    i1, j1 = min(NX - 1, int((box[2] + infl - X0) / R) + 1), min(NY - 1, int((box[3] + infl - Y0) / R) + 1)
    for j in range(j0, j1 + 1):
        y = Y0 + j * R
        row = j * NX
        for i in range(i0, i1 + 1):
            yield row + i, X0 + i * R, y


def paint(li, c, dist, box, copper=True, extra=0.0, enc=False):
    """dist: a function made by rect_dist, seg_dist or disc_dist (the Rust paint reads its kind and numbers).
    enc: the obstacle lies wholly inside the escape area (inside ESC_CELL it is grown by ESC_INF); the Rust paint knows
    one inflation only, so an enclosed obstacle of an escape-class stage is painted here."""
    if _PT is not None and not (enc and ESC_CELL is not None):
        _PT(_PT_GRID, _PT_CL[li], _PT_CU[li] if copper else None, c, dist.kind, _DN[len(dist.p)](*dist.p), _D4(*box), INF + extra)
        return
    o = cl[li]
    for k, x, y in cells(box, INF + extra):
        d = dist(x, y)
        if d <= (ESC_INF if enc and ESC_CELL[0] < x < ESC_CELL[2] and ESC_CELL[1] < y < ESC_CELL[3] else INF) + extra:
            v = o[k]
            if v == 0:
                o[k] = c
            elif v != c:
                o[k] = -1
            if copper and d <= 0:
                cu[li][k] = c


def rect_dist(cx, cy, hw, hh):
    def f(x, y):
        return math.hypot(max(abs(x - cx) - hw, 0), max(abs(y - cy) - hh, 0))
    f.kind, f.p = 0, (cx, cy, hw, hh)
    return f


def disc_dist(cx, cy, r):
    def f(x, y):
        return math.hypot(x - cx, y - cy) - r
    f.kind, f.p = 2, (cx, cy, r)
    return f


def seg_dist(a, e, r):
    ax, ay = a
    dx, dy = e[0] - ax, e[1] - ay
    L = dx * dx + dy * dy

    def f(x, y):
        u = 0.0 if L == 0 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / L))
        return math.hypot(x - ax - u * dx, y - ay - u * dy) - r
    f.kind, f.p = 1, (ax, ay, e[0], e[1], r)
    return f


def add_hole(x, y, r, c=0):
    holes.setdefault((int(x // 2), int(y // 2)), []).append((x, y, r, c))


SLOT_STEP = 0.1      # mm between the round holes a slot is entered as
slot_holes = {}      # 2 mm square -> [(x, y, r, net code, pad, wide)]


def add_slot(p, c):
    """An oval drill (a milled slot) as via_ok can read it: round holes SLOT_STEP apart along the slot's own line (KiCad's
    reading of it, GetEffectiveHoleShape), each of the radius that makes the row cover the slot (0.004 mm more than the
    slot's at 0.6 mm wide). The one round hole at the pad's centre that add_hole enters for a slot stands for neither
    end of it, and via_ok looks one 2 mm square round a via: a BM via was drilled into BT13.2's 8.6 mm slot and two GND
    drops stood 0.024 and 0.145 mm from J12.S1's (found 2026-12-10; hole_gap_check.py is the gate). That centre hole
    stays as well: today's copper is laid against it. These are kept apart from holes: they hold a via off by the hole
    spacing alone (VIA_SEP is the barrels' rule, BAR), and their own net's by slot_land's rule.
    wide: the pad is plated and its land covers every place a via would stand under the hole spacing from the slot
    (a cell tab's 10.6 x 2.6 mm land round its 8.6 x 0.6 mm slot; not J12's shield pads, 0.2 mm of land round the slot)."""
    hole = p.GetEffectiveHoleShape()
    g = hole.GetSeg()
    a, e = (mm(g.A.x), mm(g.A.y)), (mm(g.B.x), mm(g.B.y))
    n = max(1, math.ceil(math.dist(a, e) / SLOT_STEP))
    r = math.hypot(mm(hole.GetWidth()) / 2, math.dist(a, e) / n / 2)
    pts = [(a[0] + (e[0] - a[0]) * k / n, a[1] + (e[1] - a[1]) * k / n) for k in range(n + 1)]
    reach = r + VIA_DR / 2 + HOLE_CLR
    wide = p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and all(
        p.HitTest(pcbnew.VECTOR2I(MM(x + reach * math.cos(t * math.pi / 8)), MM(y + reach * math.sin(t * math.pi / 8)))) for x, y in pts for t in range(16))
    for x, y in pts:
        slot_holes.setdefault((int(x // 2), int(y // 2)), []).append((x, y, r, c, p, wide))


def slot_near_hole(x, y):
    """The slots a via at (x, y) would stand under the hole spacing from: [(net code, pad, wide)]."""
    gx, gy = int(x // 2), int(y // 2)
    return [(hc, p, wide) for ax in (gx - 1, gx, gx + 1) for ay in (gy - 1, gy, gy + 1) for hx, hy, hr, hc, p, wide in slot_holes.get((ax, ay), ())
            if math.hypot(hx - x, hy - y) < hr + VIA_DR / 2 + HOLE_CLR]


def slot_land(x, y, c):
    """Net c changes layers at (x, y) through a slot of its own, with no via: the spot is under the hole spacing from
    wide slots of net c alone, so it lies on their land (a through pad, copper on every layer: the tracks that end
    here are joined by the slot's plated wall). A via there would be drilled beside or into the slot. The pad when
    so, else None. Any other spot under the hole spacing from a slot takes no via of any net (via_ok)."""
    near = slot_near_hole(x, y)
    if near and all(hc == c and wide for hc, p, wide in near):
        return near[0][1]
    return None


# --- outside the outline and within 0.5 mm of Edge.Cuts: blocked ---
outl = pcbnew.SHAPE_POLY_SET()
b.GetBoardPolygonOutlines(outl, True)
edges = []
for n in range(outl.OutlineCount()):
    ch = outl.Outline(n)
    pts = [(mm(ch.CPoint(q).x), mm(ch.CPoint(q).y)) for q in range(ch.PointCount())]
    edges += list(zip(pts, pts[1:] + pts[:1]))
for j in range(NY):
    y = Y0 + j * R
    xs = sorted(a[0] + (y - a[1]) * (e[0] - a[0]) / (e[1] - a[1]) for a, e in edges if (a[1] <= y < e[1]) or (e[1] <= y < a[1]))
    ins = bytearray(NX)
    for x0, x1 in zip(xs[0::2], xs[1::2]):
        ins[max(0, int((x0 - X0) / R) + 1):min(NX, int((x1 - X0) / R) + 1)] = b"\x01" * max(0, min(NX, int((x1 - X0) / R) + 1) - max(0, int((x0 - X0) / R) + 1))
    row = j * NX
    for i in range(NX):
        if not ins[i]:
            for o in cl:
                o[row + i] = -1
for a, e in edges:
    f = seg_dist(a, e, 0)
    for k, x, y in cells((min(a[0], e[0]), min(a[1], e[1]), max(a[0], e[0]), max(a[1], e[1])), EDGE):
        if f(x, y) <= EDGE:
            for o in cl:
                o[k] = -1

# --- pads ---
pads_by_net = {}
allpads = []
for f in FPS:
    for p in f.Pads():
        n = p.GetNetname()
        c = ncode(n) if n else -1
        pb = p.GetBoundingBox()
        cx, cy = mm(pb.GetCenter().x), mm(pb.GetCenter().y)      # custom pads: the anchor is not the centre
        hw, hh = mm(pb.GetWidth()) / 2, mm(pb.GetHeight()) / 2
        allpads.append((f.GetReference(), p, c, cx, cy, hw, hh))
        if p.GetDrillSize().x > 0:
            add_hole(mm(p.GetPosition().x), mm(p.GetPosition().y), mm(p.GetDrillSize().x) / 2, c)
            if p.GetDrillSize().x != p.GetDrillSize().y:
                add_slot(p, c)
            BAR.append((mm(p.GetPosition().x), mm(p.GetPosition().y), min(hw, hh), c))
            BARG.setdefault((int(BAR[-1][0] // 2), int(BAR[-1][1] // 2)), []).append(BAR[-1])
        # a pad with a clearance of its own (the fiducials: 0.6 mm, the bare ring the camera needs inside the 2 mm mask
        # opening) keeps it; at the board's 0.2 mm DEPLOY1 ran 0.40 mm from FID1, inside the opening
        lc = p.GetLocalClearance()
        lc = mm(lc if isinstance(lc, int) else lc.value() if lc is not None and lc.has_value() else 0)
        for li, L in enumerate(LAYERS):
            if p.IsOnLayer(L):
                paint(li, c, rect_dist(cx, cy, hw, hh), (cx - hw, cy - hh, cx + hw, cy + hh),
                      extra=max(0.0, lc - 0.2, N_HIZ_CLR - 0.2 if STAGE in N_LOCKED and n.split("/")[-1] in N_HIZ and f.GetReference() in N_HIZ_PARTS else 0.0,
                                N_PAD_KEEP.get(f"{f.GetReference()}.{p.GetNumber()}", 0.2) - 0.2 if STAGE in N_LOCKED else 0.0,
                                N_GUARD_CLR - 0.2 if N_SIG and n.split("/")[-1] in N_GUARD_NETS else 0.0),
                      enc=ESC_AREA is not None and f.GetReference() == FAN)
        if n:
            pads_by_net.setdefault(n, []).append((f.GetReference(), p))
GUARDC = {ncode(n_): N_GUARD_CLR - 0.2 for n_ in pads_by_net      # net code -> extra clearance round its tracks and vias
          if (N_SIG and n_.split("/")[-1] in N_GUARD_NETS) or (STAGE in STAGE_NETS and n_.split("/")[-1] in N_HIZ)}
# pads in a fixed order (reference, pad number, side, position), not the order KiCad happened to save the footprints
# in: which of two capacitors got its plane via first, and so whether the second shared it, changed from build to build
for _pl in pads_by_net.values():
    _pl.sort(key=lambda rp: (rp[0].rstrip("0123456789"), int("0" + rp[0][len(rp[0].rstrip("0123456789")):]), rp[1].GetNumber(),
                             not rp[1].IsOnLayer(pcbnew.F_Cu), rp[1].GetPosition().x, rp[1].GetPosition().y))
# a pad's own centreline region (pad shrunk by half a track; along its long axis it reaches 0.1 mm past the end)
# overrides its neighbours' inflation, so a track can always leave a fine-pitch pad along its centreline
for ref, p, c, cx, cy, hw, hh in allpads:
    if c <= 0:
        continue
    ep = p.GetDrillSize().x == 0 and 4 * hw * hh >= 1.0 and ref[:1] in "UQI"
    smd = p.GetDrillSize().x == 0 and not ep
    sw, sh = max(hw - 0.1, 0.0), max(hh - 0.1, 0.0)
    if hw >= hh:
        sw += 0.1
    else:
        sh += 0.1
    for li, L in enumerate(LAYERS):
        if not p.IsOnLayer(L):
            continue
        for k, x, y in cells((cx - hw, cy - hh, cx + hw, cy + hh), 0.1):
            if abs(x - cx) <= sw + R / 2 and abs(y - cy) <= sh + R / 2:
                if cl[li][k] not in (0, c):
                    ovr[li][k] = 1
                cl[li][k] = c
            if smd and abs(x - cx) <= hw and abs(y - cy) <= hh:
                padf[li][k] = 1


def paint_track(li, c, a, e, w, extra=0.0):
    r = w / 2
    rs = r + 0.25
    f = seg_dist(a, e, rs)
    box = (min(a[0], e[0]) - rs, min(a[1], e[1]) - rs, max(a[0], e[0]) + rs, max(a[1], e[1]) + rs)
    if _PT is not None:
        _PT(_PT_GRID, None, _PT_TK[li], c, f.kind, _DN[len(f.p)](*f.p), _D4(*box), 0.0)
    else:
        for k, x, y in cells(box, 0.0):
            if f(x, y) <= 0:
                tk[li][k] = c
    paint(li, c, seg_dist(a, e, r), (min(a[0], e[0]) - r, min(a[1], e[1]) - r, max(a[0], e[0]) + r, max(a[1], e[1]) + r), extra=extra,
          enc=esc_in(a[0], a[1], r) and esc_in(e[0], e[1], r))


def paint_via(c, x, y, held=False, d=VIA_D):
    """d: the via's own diameter; it counts only inside the escape area of an N_ESC stage, where a small via stands."""
    r = d / 2 if esc_in(x, y, d / 2) else VIA_D / 2
    for li in range(len(LAYERS)):
        paint(li, c, disc_dist(x, y, r), (x - r, y - r, x + r, y + r), copper=not held, extra=GUARDC.get(c, 0.0), enc=esc_in(x, y, r))
    add_hole(x, y, VIA_DR / 2, c)
    if held:              # a held via (n_reserve_escapes) is room kept, not a barrel: its own net may set its via there
        HELD.add((c, round(x, 3), round(y, 3)))
    else:
        # in the escape area the planes stand 0.15 mm off a via, not SLOT_CLR: the barrel is entered that much smaller
        BAR.append((x, y, r - (SLOT_CLR - 0.15) if esc_in(x, y, r) else VIA_D / 2, c))
        BARG.setdefault((int(x // 2), int(y // 2)), []).append(BAR[-1])
        if SLOTS:
            slot_barrel(len(BAR) - 1)


items = {}       # net code -> [("pad", ref, pad) | ("trk", li, a, e, w) | ("via", x, y) | ("zone", li, fill)]
for ref, p, c, *_ in allpads:
    if c > 0:
        items.setdefault(c, []).append(("pad", ref, p))
for t in TRKS:
    n = t.GetNetname()
    c = ncode(n) if n else -1
    if t.GetClass() == "PCB_VIA":
        x, y = mm(t.GetPosition().x), mm(t.GetPosition().y)
        paint_via(c, x, y, d=mm(t.GetWidth(pcbnew.F_Cu)))
        items.setdefault(c, []).append(("via", x, y))
        continue
    if t.GetLayer() not in LAYERS:
        continue
    li = LAYERS.index(t.GetLayer())
    a, e = (mm(t.GetStart().x), mm(t.GetStart().y)), (mm(t.GetEnd().x), mm(t.GetEnd().y))
    paint_track(li, c, a, e, mm(t.GetWidth()), RF_EXTRA if "_ANT" in n and li == 0 else GUARDC.get(c, 0.0))
    if N_SIG and "_ANT" in n and li == 0:      # nothing on L3 under a feed, and so no via beside it either
        r_ = mm(t.GetWidth()) / 2
        paint(1, c, seg_dist(a, e, r_), (min(a[0], e[0]) - r_, min(a[1], e[1]) - r_, max(a[0], e[0]) + r_, max(a[1], e[1]) + r_), copper=False, extra=RF_EXTRA)
    items.setdefault(c, []).append(("trk", li, a, e, mm(t.GetWidth())))

# --- reference pours (route_recipes.py zones): copper of their net, and one item that joins what stands in them ---
zone_cells = {}      # item id -> {(li, cell)} cells well inside the fill, where a track may end


def raster(ps):
    """Cell indices inside a polygon set (even-odd scanline at the map pitch)."""
    rings = []
    for i in range(ps.OutlineCount()):
        for ring in [ps.Outline(i)] + [ps.Hole(i, k) for k in range(ps.HoleCount(i))]:
            rings.append([(mm(ring.CPoint(q).x), mm(ring.CPoint(q).y)) for q in range(ring.PointCount())])
    if not rings:
        return
    y0 = min(y for r_ in rings for _, y in r_)
    y1 = max(y for r_ in rings for _, y in r_)
    for j in range(max(0, int((y0 - Y0) / R)), min(NY - 1, int((y1 - Y0) / R) + 1) + 1):
        y = Y0 + j * R
        xs = sorted(a[0] + (y - a[1]) * (e[0] - a[0]) / (e[1] - a[1]) for r_ in rings for a, e in zip(r_, r_[1:] + r_[:1])
                    if (a[1] <= y < e[1]) or (e[1] <= y < a[1]))
        for xa, xb in zip(xs[0::2], xs[1::2]):
            for i in range(max(0, int((xa - X0) / R) + 1), min(NX - 1, int((xb - X0) / R)) + 1):
                yield j * NX + i


for z in ZNS:
    if not z.GetZoneName().startswith("recipe:") or z.GetLayer() not in LAYERS or not z.IsFilled():
        continue
    li = LAYERS.index(z.GetLayer())
    c = ncode(z.GetNetname())
    ps = z.GetFilledPolysList(z.GetLayer())
    big, small = pcbnew.SHAPE_POLY_SET(ps), pcbnew.SHAPE_POLY_SET(ps)
    big.Inflate(MM(INF), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01))
    small.Deflate(MM(0.15), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01))
    for k in raster(big):
        v = cl[li][k]
        cl[li][k] = c if v in (0, c) else -1
    for k in raster(ps):
        cu[li][k] = c
    items.setdefault(c, []).append(("zone", li, ps))
    zone_cells[id(ps)] = {(li, k) for k in raster(small)}

# --- L5 pours for plane drops: a via reaches its net's pour where the fill, pulled back 0.25 mm, covers it ---
L5, L5_WIDE = {}, {}
for z in ZNS:
    if z.GetLayer() == pcbnew.In4_Cu and z.GetZoneName().startswith("plan:") and z.IsFilled():
        for store, pull in ((L5, 0.1), (L5_WIDE, 0.6)):
            ps = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(pcbnew.In4_Cu))
            ps.Unfracture()      # a filled polygon carries zero-width slits to its holes; deflating one cuts false gaps through vias in a row
            ps.Deflate(MM(pull), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01))
            store.setdefault(z.GetNetname(), []).append(ps)
PLANES = {"GND"} | set(L5)
_on = {}


def on_plane(n, x, y, new=False):
    """An existing via is on its pour where the fill covers it. A new via is only dropped where 0.6 mm of pour
    surrounds it, so it never lands on a sliver between other nets' antipads."""
    if n == "GND":
        return True
    k = (n, round(x, 3), round(y, 3), new)
    if k not in _on:
        q = pcbnew.VECTOR2I(MM(x), MM(y))
        _on[k] = any(ps.Contains(q) for ps in (L5_WIDE if new else L5).get(n, ()))
    return _on[k]


def ring(r, k=16):
    return [(r * math.cos(2 * math.pi * q / k), r * math.sin(2 * math.pi * q / k)) for q in range(k)]


RINGS = {}


def ok_at(li, x, y, c, w):
    o = cl[li]
    k = K(x, y)
    if k < 0:
        return False
    if o[k] not in (0, c):
        # its own copper is always walkable at 0.2 mm: reference lanes run 0.2 mm apart, inside each other's margin
        return cu[li][k] == c and w <= 0.2 + 1e-9
    if w > 0.2 + 1e-9:
        r = (w - 0.2) / 2
        if ovr[li][k]:
            return False
        for dx, dy in RINGS.setdefault(w, ring(r) + ring(r / 2, 8)):
            kk = K(x + dx, y + dy)
            if kk < 0 or o[kk] not in (0, c) or ovr[li][kk]:
                return False
    return True


VRING = [(0, 0)] + ring(0.1, 8) + ring(0.2, 16)
PRING = [(0, 0)] + ring(0.15, 8) + ring(0.3, 16)


GNDC = None


def slot_planes(q):
    """The plane groups a barrel has an antipad in: 0 the ground planes L2 / L4 (any net but GND), 1 the L5 pours (any
    barrel that does not stand in its own net's pour)."""
    n = name_of.get(q[3], "")
    return (q[3] != GNDC, not (n in L5 and on_plane(n, q[0], q[1])))


def slot_barrel(i):
    """Take barrel BAR[i] into the slot maps: with every barrel whose antipad merges with its own, the strip between
    the two is a slot of their nets. Ground-plane slots count on every track layer, L5 slots under B.Cu only."""
    q = BAR[i]
    pq = slot_planes(q)
    for j, o in enumerate(BAR):
        if j == i or abs(o[0] - q[0]) > 3.0 or abs(o[1] - q[1]) > 3.0:
            continue
        d = math.hypot(o[0] - q[0], o[1] - q[1])
        if d < 1e-6 or d >= q[2] + o[2] + 2 * SLOT_CLR + SLOT_WEB:
            continue
        po = slot_planes(o)
        nets = frozenset((q[3], o[3]))
        r = max(q[2], o[2]) + SLOT_CLR
        f = seg_dist(q[:2], o[:2], r)
        for g, lis in ((0, (0, 1, 2)), (1, (2,))):
            if not (pq[g] and po[g]):
                continue
            for k, x, y in cells((min(q[0], o[0]) - r, min(q[1], o[1]) - r, max(q[0], o[0]) + r, max(q[1], o[1]) + r), 0.0):
                if f(x, y) <= 0:
                    for li in lis:
                        cur = SLOTS[li][k]
                        ns = nets | SLOT_NETS[cur]
                        if ns not in _slot_id:
                            _slot_id[ns] = len(SLOT_NETS)
                            SLOT_NETS.append(ns)
                            if _RS is not None:
                                _nets = array("i", sorted(ns))
                                assert _RS.mz_slot_nets(len(SLOT_NETS) - 1, _nets.buffer_info()[0], len(_nets)) == 0
                        SLOTS[li][k] = _slot_id[ns]


def slot_near(x, y, c, skip=()):
    """Would a via of net c here merge antipads with a barrel that stands (the points in skip left out)?"""
    gx, gy = int(x // 2), int(y // 2)
    for ax in (gx - 1, gx, gx + 1):
        for ay in (gy - 1, gy, gy + 1):
            for o in BARG.get((ax, ay), ()):
                if o[3] != GNDC:
                    d = math.hypot(o[0] - x, o[1] - y)
                    if 1e-6 < d < VIA_D / 2 + o[2] + 2 * SLOT_CLR + SLOT_WEB and not any(math.hypot(o[0] - u[0], o[1] - u[1]) < 1e-6 for u in skip):
                        return True
    return False


def via_ok(x, y, c):
    if (c, round(x, 3), round(y, 3)) in HELD:      # the spot held for this net: tracks laid since stand a clearance from its land, inside this test's margin
        return True
    for li in range(len(LAYERS)):
        for dx, dy in VRING:
            kk = K(x + dx, y + dy)
            if kk < 0 or cl[li][kk] not in (0, c) or ovr[li][kk]:
                return False
        for dx, dy in PRING:
            kk = K(x + dx, y + dy)
            if kk < 0 or padf[li][kk]:
                return False
    gx, gy = int(x // 2), int(y // 2)
    for ax in (gx - 1, gx, gx + 1):
        for ay in (gy - 1, gy, gy + 1):
            for hx, hy, hr, hc in holes.get((ax, ay), ()):
                dd = math.hypot(hx - x, hy - y)
                if dd < 0.01 and hc == c and (c, round(hx, 3), round(hy, 3)) in HELD:
                    continue
                if dd < hr + VIA_DR / 2 + HOLE_CLR:
                    return False
                if hc != c and hc > 0 and c != GNDC and hc != GNDC and dd < VIA_SEP:
                    return False
    return not slot_near_hole(x, y) or slot_land(x, y, c) is not None


def search(c, ox, oy, starts, goal, h, w, box, layers=(0, 1, 2), max_nodes=1500000, want_via=False, d0=8):
    """A* on the lattice (ox + i*G, oy + j*G). starts: [li]. goal(li, x, y). Returns [(li, x, y)] or None."""
    def P(i, j):
        return ox + i * G, oy + j * G
    i0, j0, i1, j1 = box
    best, prev, q = {}, {}, []
    for li in starts:
        if w > 0.2 + 1e-9 and not ok_at(li, ox, oy, c, w):
            continue              # a wide track cannot start on this pad: the caller retries at 0.2 mm
        s = (li, 0, 0, d0)      # d0: the direction the copper being continued arrives in (8 = free)
        best[s] = 0.0
        heapq.heappush(q, (h(ox, oy), 0.0, s, None))
    n = 0
    while q:
        f, g, s, p = heapq.heappop(q)
        if g > best.get(s, 1e18) + 1e-9 or s in prev:
            continue
        prev[s] = p
        li, i, j, d = s
        x, y = P(i, j)
        if goal(li, x, y):
            path, t = [], s
            while t is not None:
                path.append((t[0],) + P(t[1], t[2]))
                t = prev[t]
            return path[::-1]
        n += 1
        if n > max_nodes:
            if os.environ.get("MAZE_ONLY"):
                print("  search gave up at", n, "nodes")
            return None
        for k in (range(8) if d == 8 else ((d + 7) % 8, d, (d + 1) % 8)):
            di, dj = DIRS[k]
            ii, jj = i + di, j + dj
            if not (i0 <= ii <= i1 and j0 <= jj <= j1):
                continue
            nx_, ny_ = P(ii, jj)
            if not ok_at(li, nx_, ny_, c, w):
                continue
            ng = g + (1.41421 if k % 2 else 1.0) * G * LCOST[li] + (TURN if d not in (8, k) else 0.0)
            # beside or on a track of its own net: join it at an end, do not shadow it (not counted in the first 0.8 mm,
            # where two tracks leave one via or pad side by side and the cost would only buy a dogleg)
            if tk[li][K(nx_, ny_)] == c and (nx_ - ox) ** 2 + (ny_ - oy) ** 2 > 0.64:
                ng += SHADOW
            t = (li, ii, jj, k)
            if ng < best.get(t, 1e18):
                best[t] = ng
                heapq.heappush(q, (ng + h(nx_, ny_), ng, t, s))
        if len(layers) > 1 and via_ok(x, y, c):
            for lj in layers:
                if lj != li:
                    t = (lj, i, j, 8)
                    ng = g + VIA_COST
                    if ng < best.get(t, 1e18):
                        best[t] = ng
                        heapq.heappush(q, (ng + h(x, y), ng, t, s))
    return None


search = _timed("search", search)
new_items = []


def add_via(c, x, y):
    pad = slot_land(x, y, c)
    if pad is not None:      # the spot stays a via to the net's own tree (a three-via group counts it, a branch may leave from it): the slot is the barrel
        print(f"no via drilled at ({x:.3f}, {y:.3f}) for {name_of[c]}: on the land of {pad.GetParentFootprint().GetReference()}.{pad.GetNumber()}, whose plated slot joins the layers")
        items[c].append(("via", x, y))
        return
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    v.SetWidth(MM(VIA_D))
    v.SetDrill(MM(VIA_DR))
    v.SetNet(b.FindNet(name_of[c]))
    new_items.append(v)
    paint_via(c, x, y)
    items[c].append(("via", x, y))


def lay(c, path, w):
    k = 0
    while k < len(path) - 1:
        li, x, y = path[k]
        if path[k + 1][0] != li:
            add_via(c, x, y)
            k += 1
            continue
        m = k + 1
        d = (round((path[m][1] - x) / G), round((path[m][2] - y) / G))
        while m + 1 < len(path) and path[m + 1][0] == li and (round((path[m + 1][1] - path[m][1]) / G), round((path[m + 1][2] - path[m][2]) / G)) == d:
            m += 1
        a, e = (x, y), (path[m][1], path[m][2])
        qa, qe = pcbnew.VECTOR2I(MM(a[0]), MM(a[1])), pcbnew.VECTOR2I(MM(e[0]), MM(e[1]))
        if any(it[0] == "pad" and it[2].IsOnLayer(LAYERS[li]) and it[2].HitTest(qa) and it[2].HitTest(qe) for it in items[c]):
            k = m           # both ends in one pad: the segment adds nothing but a stub that can stick out of the pad
            continue
        tr = pcbnew.PCB_TRACK(b)
        tr.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1])))
        tr.SetEnd(pcbnew.VECTOR2I(MM(e[0]), MM(e[1])))
        tr.SetWidth(MM(w))
        tr.SetLayer(LAYERS[li])
        tr.SetNet(b.FindNet(name_of[c]))
        new_items.append(tr)
        paint_track(li, c, a, e, w)
        items[c].append(("trk", li, a, e, w))
        k = m


def touch(a, bb_):
    """Do two items of one net touch?"""
    def pt_in(it, x, y, li=None):
        if it[0] == "pad":
            p = it[2]
            return (li is None or p.IsOnLayer(LAYERS[li])) and p.HitTest(pcbnew.VECTOR2I(MM(x), MM(y)))
        if it[0] == "via":
            return math.hypot(it[1] - x, it[2] - y) <= VIA_D / 2
        return (li is None or li == it[1]) and seg_dist(it[2], it[3], it[4] / 2)(x, y) <= 1e-6
    if a[0] == "zone" or bb_[0] == "zone":
        if a[0] != "zone":
            a, bb_ = bb_, a
        if bb_[0] == "zone":
            return False

        def in_zone(x, y):
            return a[2].Contains(pcbnew.VECTOR2I(MM(x), MM(y)), -1, MM(0.02))
        if bb_[0] == "pad":       # a pad the pour only overlaps is joined too: test the pad's middle and its four sides
            pb_ = bb_[2].GetBoundingBox()
            cx_, cy_, hw_, hh_ = mm(pb_.GetCenter().x), mm(pb_.GetCenter().y), mm(pb_.GetWidth()) / 2 - 0.08, mm(pb_.GetHeight()) / 2 - 0.08
            return bb_[2].IsOnLayer(LAYERS[a[1]]) and any(in_zone(cx_ + dx * hw_, cy_ + dy * hh_)
                                                           for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)))
        if bb_[0] == "via":
            return in_zone(bb_[1], bb_[2])
        return bb_[1] == a[1] and (in_zone(*bb_[2]) or in_zone(*bb_[3]))
    if a[0] == "pad" and bb_[0] == "pad":
        return False
    if a[0] == "pad" or (a[0] == "via" and bb_[0] == "trk"):
        a, bb_ = bb_, a
    if a[0] == "trk":
        return pt_in(bb_, *a[2], a[1]) or pt_in(bb_, *a[3], a[1]) or (bb_[0] == "trk" and bb_[1] == a[1] and (pt_in(a, *bb_[2], a[1]) or pt_in(a, *bb_[3], a[1])))
    return pt_in(bb_, a[1], a[2])          # via against via or pad


_BOX = {}            # id of a pad, via or track item -> (the item, its box grown 0.01 mm); the item is kept so the id stays its own
TREE_CHECK = bool(os.environ.get("MAZE_TREE_CHECK"))      # debug: run touch() on every pair and stop if a box test hid a touch


def item_box(it):
    """Box outside which nothing touches the item (touch() tests points of one item against the copper of the other)."""
    if it[0] == "zone":      # not kept: a pour's fill can change
        zb = it[2].BBox()
        return mm(zb.GetLeft()) - 0.03, mm(zb.GetTop()) - 0.03, mm(zb.GetRight()) + 0.03, mm(zb.GetBottom()) + 0.03
    got = _BOX.get(id(it))
    if got is None:
        if it[0] == "pad":
            pb = it[2].GetBoundingBox()
            box = mm(pb.GetLeft()) - 0.01, mm(pb.GetTop()) - 0.01, mm(pb.GetRight()) + 0.01, mm(pb.GetBottom()) + 0.01
        elif it[0] == "via":
            r = VIA_D / 2 + 0.01
            box = it[1] - r, it[2] - r, it[1] + r, it[2] + r
        else:
            r = it[4] / 2 + 0.01
            box = min(it[2][0], it[3][0]) - r, min(it[2][1], it[3][1]) - r, max(it[2][0], it[3][0]) + r, max(it[2][1], it[3][1]) + r
        got = _BOX[id(it)] = (it, box)
    return got[1]


def tree_of(c, root):
    """Items joined to root (an item index), through copper and, for plane nets, through plane vias."""
    its = items[c]
    n = name_of[c]
    plane = n in PLANES
    # two items whose boxes are apart cannot touch: the box test spares the pcbnew calls of touch() for all but
    # neighbours (the power stage spent 87 of 114 s here). The order items are found in is unchanged.
    bx = [item_box(it) for it in its]
    seen, todo = {root}, [root]
    while todo:
        u = todo.pop()
        x0, y0, x1, y1 = bx[u]
        for v in range(len(its)):
            if v in seen:
                continue
            q = bx[v]
            near = q[0] <= x1 and x0 <= q[2] and q[1] <= y1 and y0 <= q[3]
            if TREE_CHECK and not near:
                assert not touch(its[u], its[v]), ("box test hid a touch", its[u], its[v])
            if (near and touch(its[u], its[v])) or (plane and its[u][0] == "via" and its[v][0] == "via" and on_plane(n, its[u][1], its[u][2])
                                                    and on_plane(n, its[v][1], its[v][2])):
                seen.add(v)
                todo.append(v)
    return seen


def goal_cells(c, tree):
    out = set()
    for v in tree:
        it = items[c][v]
        if it[0] == "pad":
            p = it[2]
            pb = p.GetBoundingBox()
            box = (mm(pb.GetLeft()), mm(pb.GetTop()), mm(pb.GetRight()), mm(pb.GetBottom()))
            for li, L in enumerate(LAYERS):
                if p.IsOnLayer(L):
                    out |= {(li, k) for k, x, y in cells(box, 0) if p.HitTest(pcbnew.VECTOR2I(MM(x), MM(y)))}
        elif it[0] == "zone":
            out |= zone_cells[id(it[2])]
        elif it[0] == "via":
            out |= {(li, k) for li in range(len(LAYERS)) for k, x, y in cells((it[1], it[2], it[1], it[2]), VIA_D / 2)
                    if math.hypot(x - it[1], y - it[2]) <= VIA_D / 2}
        # a track is never a target itself: a search ends on a pad, a via or a pour, and a track is lengthened from
        # its own free end (connect), so no joint lands partway along a track or a grid step beside its end
    return out


def pad_layers(p):
    return [li for li, L in enumerate(LAYERS) if p.IsOnLayer(L)]


def drop(c, p, w, start=None):
    """Shortest legal stub from pad p (on F.Cu) to a via that lands on this net's plane."""
    ox, oy = start or (mm(p.GetPosition().x), mm(p.GetPosition().y))
    n = name_of[c]
    S = int(3.0 / G)
    path = search(c, ox, oy, [0], lambda li, x, y: via_ok(x, y, c) and on_plane(n, x, y, new=True), lambda x, y: 0.0, w,
                  (-S, -S, S, S), layers=(0,), max_nodes=40000)
    if path is None:
        return False
    lay(c, path, w)
    add_via(c, path[-1][1], path[-1][2])
    return True


# --- neck-down escape (fine-pitch parts, DRU rule "fine-pitch escape"): 0.127 mm track at 0.1 mm clearance inside
# the courtyard, straight out of the pad along its long axis, used only where a 0.2 mm route cannot get out
NECK_W, NECK_CLR = 0.127, 0.1 + 0.005


def fine_parts():
    out = {}
    for f in FPS:
        ps = [(mm(q.GetPosition().x), mm(q.GetPosition().y)) for q in f.Pads() if q.GetDrillSize().x == 0]
        if len(ps) >= 6 and min(math.dist(a, e) for i, a in enumerate(ps) for e in ps[i + 1:] if math.dist(a, e) > 0.01) <= 0.51:
            out[f.GetReference()] = f
    return out


FINE = fine_parts()
OTHER = [(c, cx, cy, hw, hh, p) for ref, p, c, cx, cy, hw, hh in allpads]


def neck_clear(c, a, e, li):
    """Exact clearance of a NECK_W segment a-e on layer li to every other net's pad, track and via."""
    f = seg_dist(a, e, NECK_W / 2)
    lo, hi = (min(a[0], e[0]) - 1, min(a[1], e[1]) - 1), (max(a[0], e[0]) + 1, max(a[1], e[1]) + 1)
    for oc, cx, cy, hw, hh, p in OTHER:
        if oc == c or not p.IsOnLayer(LAYERS[li]) or not (lo[0] < cx < hi[0] and lo[1] < cy < hi[1]):
            continue
        # distance from the segment to the pad rectangle: sample the segment finely
        for s_ in range(41):
            x, y = a[0] + (e[0] - a[0]) * s_ / 40, a[1] + (e[1] - a[1]) * s_ / 40
            if rect_dist(cx, cy, hw, hh)(x, y) - NECK_W / 2 < NECK_CLR:
                return False
    for oc, its in items.items():
        if oc == c:
            continue
        for it in its:
            if it[0] == "trk" and it[1] == li:
                for s_ in range(41):
                    x, y = a[0] + (e[0] - a[0]) * s_ / 40, a[1] + (e[1] - a[1]) * s_ / 40
                    if seg_dist(it[2], it[3], it[4] / 2)(x, y) - NECK_W / 2 < NECK_CLR:
                        return False
            elif it[0] == "via" and f(it[1], it[2]) - VIA_D / 2 < NECK_CLR:
                return False
    return True


necks = []


def escape(c, ref, p):
    """Lay a neck-down from pad p out past its footprint's courtyard; return the end point or None."""
    f = FINE.get(ref)
    if f is None or not p.IsOnLayer(pcbnew.F_Cu):
        return None
    cx, cy = mm(p.GetPosition().x), mm(p.GetPosition().y)
    fx, fy = mm(f.GetPosition().x), mm(f.GetPosition().y)
    pb = p.GetBoundingBox()
    if pb.GetWidth() >= pb.GetHeight():
        d = (1.0 if cx >= fx else -1.0, 0.0)
    else:
        d = (0.0, 1.0 if cy >= fy else -1.0)
    cy_ = f.GetCourtyard(pcbnew.F_CrtYd).BBox() if f.GetCourtyard(pcbnew.F_CrtYd).OutlineCount() else f.GetBoundingBox(False)
    edge = (mm(cy_.GetRight()) - cx if d[0] > 0 else cx - mm(cy_.GetLeft())) if d[0] else \
           (mm(cy_.GetBottom()) - cy if d[1] > 0 else cy - mm(cy_.GetTop()))
    for extra in (0.15, 0.3, 0.5, 0.8, 1.2):
        e = (cx + d[0] * (edge + extra), cy + d[1] * (edge + extra))
        if os.environ.get("MAZE_DEBUG"):
            print("escape", ref, p.GetNumber(), d, round(edge, 2), extra, ok_at(0, e[0], e[1], c, 0.2), neck_clear(c, (cx, cy), e, 0))
        if ok_at(0, e[0], e[1], c, 0.2) and neck_clear(c, (cx, cy), e, 0):
            tr = pcbnew.PCB_TRACK(b)
            tr.SetStart(pcbnew.VECTOR2I(MM(cx), MM(cy)))
            tr.SetEnd(pcbnew.VECTOR2I(MM(e[0]), MM(e[1])))
            tr.SetWidth(MM(NECK_W))
            tr.SetLayer(pcbnew.F_Cu)
            tr.SetNet(b.FindNet(name_of[c]))
            new_items.append(tr)
            paint_track(0, c, (cx, cy), e, NECK_W)
            items[c].append(("trk", 0, (cx, cy), e, NECK_W))
            necks.append(f"{name_of[c].split('/')[-1]} {ref}.{p.GetNumber()}")
            return e
    return None


def neck_out(c, ref, p):
    """A 0.2 mm stub straight out of pad p along its long axis to NECK_OUT past its end; returns the end or None."""
    f = b.FindFootprintByReference(ref)
    cx, cy = mm(p.GetPosition().x), mm(p.GetPosition().y)
    pb = p.GetBoundingBox()
    hw, hh = mm(pb.GetWidth()) / 2, mm(pb.GetHeight()) / 2
    fx, fy = mm(f.GetPosition().x), mm(f.GetPosition().y)
    if hw >= hh:
        d, L = ((1.0 if cx >= fx else -1.0), 0.0), hw + NECK_OUT
    else:
        d, L = (0.0, (1.0 if cy >= fy else -1.0)), hh + NECK_OUT
    e = (cx + d[0] * L, cy + d[1] * L)
    for li in pad_layers(p)[:1]:
        n = int(L / R) + 1
        if all(ok_at(li, cx + (e[0] - cx) * q / n, cy + (e[1] - cy) * q / n, c, 0.2) for q in range(n + 1)):
            tr = pcbnew.PCB_TRACK(b)
            tr.SetStart(pcbnew.VECTOR2I(MM(cx), MM(cy)))
            tr.SetEnd(pcbnew.VECTOR2I(MM(e[0]), MM(e[1])))
            tr.SetWidth(MM(0.2))
            tr.SetLayer(LAYERS[li])
            tr.SetNet(b.FindNet(name_of[c]))
            new_items.append(tr)
            paint_track(li, c, (cx, cy), e, 0.2)
            items[c].append(("trk", li, (cx, cy), e, 0.2))
            return e
    return None


def connect(c, idx, tree, w, start=None):
    p = items[c][idx][2]
    ox, oy = start or (mm(p.GetPosition().x), mm(p.GetPosition().y))
    gc = goal_cells(c, tree)
    if os.environ.get("MAZE_ONLY"):
        print(f"  connect {items[c][idx][1]}.{p.GetNumber()} at ({ox:.2f},{oy:.2f}) to {len(tree)} items, {len(gc)} goal cells: "
              + " ".join(f"{items[c][v][0]}" + (f":{items[c][v][1]}" if items[c][v][0] == "pad" else "") for v in sorted(tree)[:8]))
    if not gc:
        return False
    pts = []
    for li, k in list(gc)[:: max(1, len(gc) // 16)]:
        pts.append((X0 + (k % NX) * R, Y0 + (k // NX) * R))
    xs, ys = [x for x, _ in pts] + [ox], [y for _, y in pts] + [oy]
    if start is None:        # the search may start from the pad's own copper (a lane end, a via): the window holds those too
        for it in (items[c][v] for v in tree_of(c, idx)):
            for q in ([(it[1], it[2])] if it[0] == "via" else [it[2], it[3]] if it[0] == "trk" else []):
                xs.append(q[0])
                ys.append(q[1])
    m = 4.0
    box = (int((min(xs) - m - ox) / G), int((min(ys) - m - oy) / G), int((max(xs) + m - ox) / G) + 1, int((max(ys) + m - oy) / G) + 1)

    def h(x, y):
        return min(max(abs(x - a), abs(y - q)) + 0.41421 * min(abs(x - a), abs(y - q)) for a, q in pts)

    if start is None and len(tree_of(c, idx)) == 1:
        # a bare pad: the tree is continued toward it from the tree's own free track ends and vias, so the joint lands
        # exactly on an end (a search arriving from the pad stops a grid step short of it)
        pad_cells = goal_cells(c, {idx})
        px_, py_ = mm(p.GetPosition().x), mm(p.GetPosition().y)
        outs_t = []
        for v in tree:
            it = items[c][v]
            if it[0] == "via":
                outs_t.append((it[1], it[2], (1, 2, 0), 8))
            elif it[0] == "trk":
                for q, o_ in ((it[2], it[3]), (it[3], it[2])):
                    if not any((o2[0] == "via" and math.hypot(o2[1] - q[0], o2[2] - q[1]) < 0.31) or
                               (o2[0] == "trk" and o2 is not it and o2[1] == it[1] and min(math.dist(q, o2[2]), math.dist(q, o2[3])) < 0.02) or
                               (o2[0] == "pad" and o2[2].HitTest(pcbnew.VECTOR2I(MM(q[0]), MM(q[1]))))
                               for o2 in (items[c][v2] for v2 in tree)):
                        outs_t.append((q[0], q[1], (it[1],), round(math.atan2(q[1] - o_[1], q[0] - o_[0]) / (math.pi / 4)) % 8))
        for sx, sy, sl, d_ in sorted(set(outs_t), key=lambda o_: math.hypot(o_[0] - px_, o_[1] - py_))[:4]:
            if math.hypot(sx - px_, sy - py_) > 12.0:
                break
            vb = (int((min(sx, px_) - 3.0 - sx) / G), int((min(sy, py_) - 3.0 - sy) / G), int((max(sx, px_) + 3.0 - sx) / G) + 1, int((max(sy, py_) + 3.0 - sy) / G) + 1)
            path = search(c, sx, sy, list(sl), lambda li, x, y: (li, K(x, y)) in pad_cells,
                          lambda x, y: max(abs(x - px_), abs(y - py_)) + 0.41421 * min(abs(x - px_), abs(y - py_)), 0.2, vb, d0=d_, max_nodes=200000)
            if path:
                lay(c, path, 0.2)
                return True
    if start is None:
        # a pad that already carries copper (reference lanes, vias) is continued from that copper's ends and vias,
        # never from the pad: leaving a lane partway along would make a mid-span joint
        outs = []
        comp = tree_of(c, idx)
        for v in comp:
            it = items[c][v]
            if it[0] == "via":
                outs.append((it[1], it[2], (1, 2, 0), 8))
            elif it[0] == "trk":
                for q, o_ in ((it[2], it[3]), (it[3], it[2])):
                    free_end = not any(
                        (o2[0] == "via" and math.hypot(o2[1] - q[0], o2[2] - q[1]) < 0.31) or
                        (o2[0] == "trk" and o2 is not it and o2[1] == it[1] and min(math.dist(q, o2[2]), math.dist(q, o2[3])) < 0.02) or
                        (o2[0] == "pad" and o2[2].HitTest(pcbnew.VECTOR2I(MM(q[0]), MM(q[1]))))
                        for o2 in (items[c][v2] for v2 in comp))
                    if free_end:
                        # leave a track end within 45 degrees of the way the track runs into it
                        ang = round(math.atan2(q[1] - o_[1], q[0] - o_[0]) / (math.pi / 4)) % 8
                        outs.append((q[0], q[1], (it[1],), ang))
            elif it[0] == "pad" and len(comp) > 1 and not any(
                    o2[0] == "trk" and any(it[2].HitTest(pcbnew.VECTOR2I(MM(q[0]), MM(q[1]))) for q in (o2[2], o2[3]))
                    for o2 in (items[c][v2] for v2 in comp)):
                pc_ = it[2].GetPosition()      # a pad on a pour, with no lane of its own, is a fair place to leave from
                outs.append((mm(pc_.x), mm(pc_.y), tuple(pad_layers(it[2])), 8))
        if outs:
            for sx, sy, sl, d_ in sorted(set(outs), key=lambda o_: h(o_[0], o_[1])):
                vb = (int((min(xs) - m - sx) / G), int((min(ys) - m - sy) / G), int((max(xs) + m - sx) / G) + 1, int((max(ys) + m - sy) / G) + 1)
                for ww in ([w, 0.2] if w > 0.2 else [w]):
                    path = search(c, sx, sy, list(sl), lambda li, x, y: (li, K(x, y)) in gc, h, ww, vb, d0=d_)
                    if path:
                        lay(c, path, ww)
                        return True
            if len(comp) > 1 and any(items[c][v][0] != "pad" for v in comp):
                return False
    for ww in ([w, 0.2] if w > 0.2 else [w]):
        path = search(c, ox, oy, [0] if start else pad_layers(p), lambda li, x, y: (li, K(x, y)) in gc, h, ww, box)
        if path:
            lay(c, path, ww)
            return True
        if ww > 0.2 and start is None and not ok_at(pad_layers(p)[0], ox, oy, c, ww):
            mark = (len(new_items), len(items[c]), len(necks))
            e = neck_out(c, items[c][idx][1], p)          # neck only at the pad, then the full width
            if e:
                path = search(c, e[0], e[1], pad_layers(p)[:1], lambda li, x, y: (li, K(x, y)) in gc, h, ww,
                              (int((min(xs) - m - e[0]) / G), int((min(ys) - m - e[1]) / G), int((max(xs) + m - e[0]) / G) + 1, int((max(ys) + m - e[1]) / G) + 1))
                if path:
                    lay(c, path, ww)
                    return True
                rollback(c, mark)
    if start is None:
        mark = (len(new_items), len(items[c]), len(necks))
        e = escape(c, items[c][idx][1], p)
        if e:
            if connect(c, idx, tree_of(c, next(iter(tree))), w, start=e):
                return True
            rollback(c, mark)
    return False


def rollback(c, mark):
    """Drop items laid since mark (the obstacle map keeps them: conservative)."""
    del new_items[mark[0]:]
    del items[c][mark[1]:]
    del necks[mark[2]:]


# --- net stages (STAGE in STAGE_NETS): maze_net.py, run here in this namespace ------------------------------------
# A tile stage never reads that file: what it lists at the end is empty for it.
pour_bad, early, on_board, thin_changes, narrows = [], [], [], [], []
if STAGE in STAGE_NETS:
    _net = os.path.join(_HERE, "maze_net.py")
    with open(_net, "rb") as _f:
        _src = _f.read()
    _loaded(_net, _src)
    exec(compile(_src, _net, "exec"))
# what this run loaded, for the stage cache to hold against the key it took before the run, and which engine ran: a
# library that is not built leaves the Python paint or search, and the stage log says so
print("inputs " + hashlib.sha256("\n".join(_input_rows(STAGE)).encode()).hexdigest()[:16])
print("board " + stage_cache.rows_hash(_BOARD_ROWS))
print("engine: paint %s%s" % ("rust (paint_rs %s)" % rs_lib.LOADED["paint_rs"] if _PT is not None else "python",
                              "" if STAGE not in STAGE_NETS else ", n_search %s" % (
                                  "python" if _RS is None else "rust%s (maze_rs %s)" % (" and python compared" if MAZE_RUST == "2" else "", rs_lib.LOADED["maze_rs"]))))
if os.environ.get("MAZE_MAP"):           # debug: ASCII centreline map around REF.PAD on F.Cu
    ref, num = os.environ["MAZE_MAP"].split(".")
    p = next(q for q in b.FindFootprintByReference(ref).Pads() if q.GetNumber() == num)
    c = ncode(p.GetNetname())
    px, py = mm(p.GetPosition().x), mm(p.GetPosition().y)
    for j in range(-40, 41, 2):
        print("".join("@" if (i, j) == (0, 0) else "." if cl[0][K(px + i * R, py + j * R)] == 0 else "o" if cl[0][K(px + i * R, py + j * R)] == c
                      else "#" for i in range(-60, 61, 2)))
    sys.exit(0)
# --- the stage ---
GNDC = ncode("GND")
STEPS = [(ref, target, opt) for t in T.TILES if t["name"] in STAGES.get(STAGE, ()) for ref, target, opt in t["steps"]]
HOT = ("input", "vin", "regn", "vbus", "pmid", "sys", "bat ", "bulk", "output capacitor", "bypass", "1 uf", "0.1 uf")


def pad_of(ref, num):
    return next(q for q in b.FindFootprintByReference(ref).Pads() if q.GetNumber() == num)


def strap(ref, gnd_pin):
    """F.Cu strap from a part's pad to the IC pin its rule names, on that pin's net: the GND return of a capacitor
    (TPS2595 p34, LT8610 Fig 4) and, for a decoupling capacitor, its supply pad to the supply pin, so pin and
    capacitor are joined by copper and share one plane via instead of meeting only through the planes."""
    pr, pn = gnd_pin.split(".")
    gp = pad_of(pr, pn)
    c = ncode(gp.GetNetname())
    tgt = next((i for i, it in enumerate(items.get(c, ())) if it[0] == "pad" and it[1] == pr and it[2].GetNumber() == pn), None)
    src = [i for i, it in enumerate(items[c]) if it[0] == "pad" and it[1] == ref]
    gp = items[c][tgt][2] if tgt is not None else gp
    if tgt is None or not src:
        return False
    tree = tree_of(c, tgt)
    if src[0] in tree:
        return True
    p = items[c][src[0]][2]
    gc = goal_cells(c, {tgt})
    ox, oy = mm(p.GetPosition().x), mm(p.GetPosition().y)
    gx, gy = mm(gp.GetPosition().x), mm(gp.GetPosition().y)
    if math.dist((ox, oy), (gx, gy)) > 4.0:
        if os.environ.get("MAZE_STRAP"):
            print(f"  strap {ref} to {gnd_pin}: {math.dist((ox, oy), (gx, gy)):.2f} mm apart, over the 4 mm limit")
        return False
    m = 1.5
    box = (int((min(ox, gx) - m - ox) / G), int((min(oy, gy) - m - oy) / G), int((max(ox, gx) + m - ox) / G) + 1, int((max(oy, gy) + m - oy) / G) + 1)
    for ww in (0.3, 0.2):
        path = search(c, ox, oy, [0], lambda li, x, y: (li, K(x, y)) in gc, lambda x, y: math.hypot(x - gx, y - gy), ww, box, layers=(0,), max_nodes=20000)
        if path:
            lay(c, path, ww)
            return True
    if os.environ.get("MAZE_STRAP"):
        print(f"  strap {ref} to {gnd_pin}: no F.Cu path ({math.dist((ox, oy), (gx, gy)):.2f} mm apart)")
    return False


if STAGE in STAGE_NETS:      # a net stage: every part that carries one of its nets, wherever it stands
    nets = sorted({p.GetNetname() for f in FPS for p in f.Pads() if p.GetNetname().split("/")[-1] in STAGE_NETS[STAGE]})
    members = {f.GetReference() for f in FPS for p in f.Pads() if p.GetNetname() in nets}
    WIDE.update(STAGE_NETS[STAGE])
else:
    members = {r for t in T.TILES if t["name"] in STAGES[STAGE] for r in T.members(t)}
    nets = sorted({p.GetNetname() for r in members for p in b.FindFootprintByReference(r).Pads() if p.GetNetname()})
done, failed = 0, []
straps = 0
RECIPE = {r for t in T.TILES if t.get("copper") and not t.get("straps") for r in T.members(t)}
for ref, target, opt in STEPS:           # GND straps first, where no reference layout (recipes.py) already drew them
    if ref not in RECIPE and opt.get("gnd") and any(q.GetNetname() == "GND" for q in b.FindFootprintByReference(ref).Pads()):
        straps += strap(ref, opt["gnd"])
    if ref not in RECIPE and ref[0] == "C" and opt.get("gnd") and target and "." in target:     # decoupling: supply pad to the supply pin
        straps += strap(ref, target)
hot = {ref for ref, target, opt in STEPS if opt.get("gnd") and any(k in opt.get("rule", "").lower() for k in HOT)}
for n in nets:
    if n.startswith("unconnected") or n not in PLANES or STAGE in STAGE_NETS:
        continue                            # a net stage drops a plane net's pads to the pour in n_connect, from an exact anchor
    c = ncode(n)
    w = 0.4 if n == "GND" else WIDE.get(n, 0.3)
    for ref, p in sorted(pads_by_net.get(n, []), key=lambda rp: rp[0][0] != "C"):     # capacitors first: the shared plane via lands at the capacitor
        if ref not in members or p.GetDrillSize().x > 0 or not p.IsOnLayer(pcbnew.F_Cu):
            continue
        if not on_plane(n, mm(p.GetPosition().x), mm(p.GetPosition().y), new=True):
            continue
        if any(q.GetDrillSize().x > 0 and q.GetNetname() == n and p.HitTest(q.GetPosition()) for q in p.GetParentFootprint().Pads()):
            continue                        # the footprint's own via-in-pad holes already tie this pad to the plane
        idx = next(i for i, it in enumerate(items[c]) if it[0] == "pad" and it[2] is p)
        nv = sum(1 for v in tree_of(c, idx) if items[c][v][0] == "via")
        want = 2 if (n == "GND" and (ref in hot or ref.startswith("U"))) else 1
        if nv >= want:
            continue
        if nv == 1:                         # a second via for a hot-loop capacitor or IC ground (review B #4)
            if drop(c, p, 0.3):
                done += 1
            continue
        if drop(c, p, w) or (w > 0.2 and drop(c, p, 0.2)):
            done += 1
            continue
        mark = (len(new_items), len(items[c]), len(necks))
        if (e := escape(c, ref, p)) and drop(c, p, 0.2, start=e):
            done += 1
            continue
        rollback(c, mark)
        vias = [i for i, it in enumerate(items[c]) if it[0] == "via" and on_plane(n, it[1], it[2])]
        if vias and connect(c, idx, tree_of(c, vias[0]), 0.2):     # join copper that already reaches the plane
            done += 1
        else:
            failed.append(f"{n} {ref}.{p.GetNumber()} (plane drop)")
OWNER = {r: t["name"] for t in T.TILES for r in T.members(t)}


def route_group(n, c, w, idxs):
    global done
    if len(idxs) < 2 and n not in PLANES:
        return
    # the root is the biggest pad (a passive), so fine-pitch pads are always the search start
    idxs = sorted(idxs, key=lambda i: -items[c][i][2].GetBoundingBox().GetArea())
    root = idxs[0]
    if n in PLANES:
        vias = [i for i, it in enumerate(items[c]) if it[0] == "via" and on_plane(n, it[1], it[2])]
        root = vias[0] if vias else root
    for i in sorted(idxs, key=lambda i: math.dist((mm(items[c][i][2].GetPosition().x), mm(items[c][i][2].GetPosition().y)),
                                                   (mm(items[c][idxs[0]][2].GetPosition().x), mm(items[c][idxs[0]][2].GetPosition().y)))):
        tree = tree_of(c, root)
        if i in tree:
            continue
        if connect(c, i, tree, w):
            done += 1
        else:
            failed.append(f"{n.split('/')[-1]} {items[c][i][1]}.{items[c][i][2].GetNumber()}")


ONLY = os.environ.get("MAZE_ONLY")        # debug: route only the nets whose name holds this text


def n_river(n):
    """Where a bus net leaves the fan-out part (buses.FAN, the MCU): (side of the package, which way along its pin row
    the net's other pads lie, how far along the row its pin stands, counted against that way). Pins side by side that
    turn the same way leave their row like a river: the pin furthest toward the bend is routed first and takes the
    inside, each next one runs outside it. Routed in any other order a later pin is closed in between its neighbours'
    tracks (SPI0_SCK at pin 30 and OSPI_CLK at pin 41 were, both ways round by length)."""
    mine = [(r_, p_) for r_, p_ in pads_by_net[n] if r_ == FAN]
    rest = [(mm(p_.GetPosition().x), mm(p_.GetPosition().y)) for r_, p_ in pads_by_net[n] if r_ != FAN]
    if not mine or not rest:
        return (9, 0, 0.0)
    f_ = b.FindFootprintByReference(FAN)
    r = n_rect(mine[0][1])
    dx, dy = r[0] - mm(f_.GetPosition().x), r[1] - mm(f_.GetPosition().y)
    side = (0 if dy < 0 else 2) if r[3] > r[2] else (1 if dx > 0 else 3)      # north, east, south, west
    along = 0 if r[3] > r[2] else 1                                          # the row runs along x (north, south) or y
    t = sum(q[along] for q in rest) / len(rest) - r[along]
    way = 1 if t >= 0 else -1
    return (side, way, -way * round(r[along], 3))


def n_sig_key(n):
    """A signal stage's order: plane nets and the rest in table order; then the bus nets, side by side of the fan-out
    part in river order (n_river)."""
    s_ = n.split("/")[-1]
    if s_ in BUS_OF:
        return (len(STAGE_NETS[STAGE]),) + n_river(n) + (n,)
    return (list(STAGE_NETS[STAGE]).index(s_), 0, 0, 0.0, n)


_T["setup"] = time.perf_counter()
if os.environ.get("MAZE_GRIDS"):         # debug: a hash of the obstacle maps after set-up and at the end, to compare two runs
    import hashlib  # noqa: E402

    def grids(when):
        h_ = hashlib.sha256()
        for m_ in (cl, cu, tk, padf, ovr):
            for a_ in m_:
                h_.update(bytes(a_))
        print("grids %s %s" % (when, h_.hexdigest()[:16]))
    grids("set-up")
if N_SIG and "GND" in STAGE_NETS[STAGE] and not (ONLY and ONLY not in "GND"):
    n_gnd_drops()
# signals first, on 0.2 mm; the wide joins of plane-net pads that stand off their pour go last, around them
# a net stage joins the load pieces of all its nets first, in table order, then the taps: a thin tap laid early would
# stand in the one way a later net's wide track has out of its pad
for phase, n in ([("tap", n_) for n_ in sorted(nets, key=n_sig_key)] if N_SIG else
                 [(ph, n_) for ph in ("load", "tap") for n_ in sorted(nets, key=lambda n_: (n_ in PLANES, list(STAGE_NETS[STAGE]).index(n_.split("/")[-1]), n_))]
                 if STAGE in STAGE_NETS else [(None, n_) for n_ in sorted(nets, key=lambda n_: (n_ in PLANES, n_.split("/")[-1] in WIDE, n_))]):
    if n == "GND" or n.startswith("unconnected") or (ONLY and ONLY not in n):
        continue
    # a net that leaves the stage is joined among its in-stage pads here and finished with its own stage
    c = ncode(n)
    w = WIDE.get(n.split("/")[-1], 0.2)
    allidx = [i for i, it in enumerate(items[c]) if it[0] == "pad" and it[1] in members]
    leaves = any(r not in members for r, _ in pads_by_net.get(n, []))
    if n not in PLANES and n.split("/")[-1] not in WIDE:
        # a signal is only joined among pads that share a tile (EN pull-down, RILM, pull-ups, crystal and its
        # capacitors); what runs from tile to tile is bulk routing. A bus that visits four tiles or more (the shared
        # fault line, I2C) is left whole for the bulk-signal stage.
        if len({OWNER.get(r) for r, _ in pads_by_net.get(n, [])}) >= 4:
            continue
        groups = {}
        for i in allidx:
            groups.setdefault(OWNER.get(items[c][i][1]), []).append(i)
        groups = [g for g in groups.values() if len(g) >= 2]
    else:
        groups = [allidx]
    for idxs in groups:
        if STAGE in STAGE_NETS:
            n_route_group(n, c, w, idxs, phase)
        else:
            route_group(n, c, w, idxs)


bus_lines = []
if N_SIG:
    if "GND" in STAGE_NETS[STAGE]:
        bus_lines.append(f"GND drops: {gnd_drops[0]} pads, {gnd_drops[1]} second vias, {sum(gnd_open.values())} left open; stubs at " + ", ".join(f"{w_:.2f} mm: {k_}" for w_, k_ in sorted(gnd_drops[2].items(), reverse=True)))
    for bus, v_ in BUSES.items():      # per bus: each net's vias (all on the net, against the bus's limit) and routed length per layer
        rows = []
        for s_ in v_["nets"]:
            c_ = next((code[n_] for n_ in nets if n_.split("/")[-1] == s_), None)
            if c_ is None or s_ not in STAGE_NETS[STAGE]:
                continue
            nv_ = sum(1 for it in items[c_] if it[0] == "via")
            ln_ = [sum(math.dist(it[2], it[3]) for it in items[c_] if it[0] == "trk" and it[1] == li) for li in range(len(LAYERS))]
            rows.append(f"{s_} {sum(ln_):.1f} mm (F {ln_[0]:.1f} L3 {ln_[1]:.1f} B {ln_[2]:.1f}) {nv_} via")
            if nv_ > v_["vias"] + n_had(s_):
                failed.append(f"{s_} holds {nv_} vias, over the {v_['vias']} of bus {bus} and the {n_had(s_)} it had")
        if rows:
            bus_lines.append(f"bus {bus}: " + "; ".join(rows))
failed += pour_bad
done += len(early)
_T["routed"] = time.perf_counter()
print(f"stage {STAGE}: {done} connections routed, {straps} GND straps, {len(failed)} failed, {len(necks)} neck-downs: {' '.join(necks)}")
if STAGE in STAGE_NETS:
    if early:
        print(f"dropped to their plane before the pours: {' '.join(early)}")
    print(f"pad endings: {exact[0]} on the pad's lattice, {exact[1]} on a line of it (a neck, or a pad's axis), {exact[2]} off it")
    print(f"escapes held for {escapes[2]} bare pads of this stage's nets at their own width, and for {escapes[0]} bare pads at 0.2 mm; "
          f"{len(escapes[1])} had none before the stage: {' '.join(escapes[1])}")
for f_ in bus_lines + (gnd_notes if N_SIG else []):
    print(f_)
for f_ in failed:
    print("FAIL", f_)
for f_ in thin_changes:
    print("THIN", f_)
for f_ in narrows:
    print("NARROW", f_)
if os.environ.get("MAZE_GRIDS"):
    grids("end")
# a tools/ module imported where --inputs does not import it is in no key: the stage stops before it writes a board
_late = sorted(os.path.relpath(f_, _HERE) for f_ in _tools_modules() - _KEYED)
if _late:
    sys.exit("stage %s: %s imported where `maze_route.py --inputs` does not see it, so the stage cache's key does not hold it: "
             "import it at the top of maze_route.py or of maze_net.py" % (STAGE, ", ".join(_late)))
if not DRY:
    for it in new_items:
        if not any(it is o_ for o_ in on_board):
            b.Add(it)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(PCB)
print(f"{'would add' if DRY else 'added'} {sum(1 for it in new_items if it.GetClass() != 'PCB_VIA')} segments, "
      f"{sum(1 for it in new_items if it.GetClass() == 'PCB_VIA')} vias")
if MAZE_RUST == "2" and _RS is not None:
    print("MAZE_RUST compare: %d searches, %d differ" % tuple(_rs_diff))
    if _rs_diff[1]:      # a gate: the stage fails, and route.sh with it
        sys.exit("stage %s: MAZE_RUST compare: %d of %d searches differ between Rust and Python" % ((STAGE,) + tuple(_rs_diff[::-1])))
if _TIMING:
    _end = time.perf_counter()
    print("timing: total %.1f s; load %.1f, set-up %.1f, routing loop %.1f, fill and save %.1f; search %.1f s in %d calls, n_search %.1f s in %d calls"
          % (_end - _T["start"], _T["loaded"] - _T["start"], _T["setup"] - _T["loaded"], _T["routed"] - _T["setup"], _end - _T["routed"],
             _T.get("search", 0.0), _CALLS.get("search", 0), _T.get("n_search", 0.0), _CALLS.get("n_search", 0)))
