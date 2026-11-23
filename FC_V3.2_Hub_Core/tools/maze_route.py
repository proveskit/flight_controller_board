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
import heapq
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
# whole (recipes.psram_landing, recipes.spi0_bus) and the stage finds them joined. The radio control lines are left open
# (buses.LEFT_OPEN, with the trial results).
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
if PCB == "--inputs":
    # maze_route.py --inputs <stage>: everything but the board and its rule files that decides this stage's result, for
    # the stage cache (stage_cache.py). A file this stage reads belongs in this list: a missing one makes a stale hit.
    _here = os.path.dirname(os.path.abspath(__file__))
    _files = [os.path.abspath(__file__), T.__file__, T.R.__file__]
    _plib = os.path.join(_here, "paint_rs", "target", "release", "libpaint_rs.dylib")
    if os.environ.get("MAZE_PAINT", "") != "0" and os.path.exists(_plib):
        _files.append(_plib)
    if STAGE in STAGE_NETS and os.environ.get("MAZE_RUST", "") != "0":
        import maze_rs_glue as RS  # noqa: E402
        _files += [RS.__file__] + ([RS.LIB] if os.path.exists(RS.LIB) else [])
    for f_ in _files:
        print("file", os.path.relpath(f_, _here))
    print("kicad", pcbnew.GetBuildVersion())
    print("python", sys.version.split()[0])
    for k_ in sorted(os.environ):
        if k_.startswith("MAZE_") or k_ in ("PYTHONHASHSEED", "TILE_ORDER"):
            print("env", k_, os.environ[k_])
    sys.exit(0)
b = pcbnew.LoadBoard(PCB)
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
PAINT_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "paint_rs", "target", "release", "libpaint_rs.dylib")


class _Grid(ctypes.Structure):
    _fields_ = [("x0", ctypes.c_double), ("y0", ctypes.c_double), ("r", ctypes.c_double), ("nx", ctypes.c_int), ("ny", ctypes.c_int)]


_PT = None
if os.environ.get("MAZE_PAINT", "") != "0" and os.path.exists(PAINT_LIB):
    _PT = ctypes.CDLL(PAINT_LIB).pt_paint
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
            if p.GetDrillSize().x == 0 and not ep and abs(x - cx) <= hw and abs(y - cy) <= hh:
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
        paint(li, c, disc_dist(x, y, r), (x - r, y - r, x + r, y + r), extra=GUARDC.get(c, 0.0), enc=esc_in(x, y, r))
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
    return True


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


# --- net stages (STAGE in STAGE_NETS): anchor-to-pad joins -------------------------------------------------------
# Two pieces of a net are joined by a search that STARTS on an exact point of one piece (an anchor: a via centre, a
# pad centre, a free track end, or a T point on a track's centreline) and ENDS inside a pad of the other piece. The
# lattice origin is the anchor, so the joint at the start is exact, and the far end lies in pad copper, where there
# is no corner to get wrong. A path never runs on or beside a track of its own net (no shadowing, no duplicate
# segments), except where it leaves its anchor and where it enters its goal pad. A turn is one move of MINRUN steps,
# so no bend follows another within 0.3 mm and the straight-run count is not part of the search state. Before any
# copper is laid the planned segments are held against the angle gate's own rules (n_check).
# Width model: a net has load pads (n_is_load) and tap pads. The load pieces are joined first, at the net's table
# width for the whole length (n_connect_load): a pad narrower than that is left on a straight neck at its own width
# along its long axis, 2.0 mm at most, or joined to a neighbouring load pad by a short strap; a trunk is met at a T.
# A 2 A net (MULTI_VIA) changes layer on three vias. What cannot be made that way is laid narrower and printed as
# NARROW with the reason. Taps follow at their pad's width (n_connect).
if STAGE in STAGE_NETS:
    # A pad that joins its pour through thermal spokes (the card-edge GND fingers on the L6 pour) keeps the lane out of
    # each end of its long axis: a track across it starves the relief (DRC starved_thermal). The lane is held as copper
    # of the pour's net, spoke wide, as long as the relief gap plus 0.5 mm of pour to land on.
    for z in ZNS:
        if z.GetLayer() not in LAYERS or not z.IsFilled() or z.GetPadConnection() != pcbnew.ZONE_CONNECTION_THERMAL or not z.GetNetname():
            continue
        li, zc = LAYERS.index(z.GetLayer()), ncode(z.GetNetname())
        sw, sl = mm(z.GetThermalReliefSpokeWidth()), mm(z.GetThermalReliefGap()) + 0.5
        zb = z.GetBoundingBox()
        for ref, p, c, cx, cy, hw, hh in allpads:
            if c != zc or p.GetDrillSize().x > 0 or not p.IsOnLayer(z.GetLayer()) or not zb.Contains(p.GetPosition()):
                continue
            for sg in (1, -1):
                a = (cx, cy + sg * hh) if hh >= hw else (cx + sg * hw, cy)
                e = (cx, cy + sg * (hh + sl)) if hh >= hw else (cx + sg * (hw + sl), cy)
                if cu[li][K(*e)] in (0, zc) and cu[li][K((a[0] + e[0]) / 2, (a[1] + e[1]) / 2)] in (0, zc):      # not into a facing pad
                    paint(li, zc, seg_dist(a, e, sw / 2), (min(a[0], e[0]) - sw / 2, min(a[1], e[1]) - sw / 2, max(a[0], e[0]) + sw / 2, max(a[1], e[1]) + sw / 2), copper=False)
nogo = [None] * len(LAYERS)       # per layer: cell -> 1 + index into N_NOGO, where a net stage lays nothing
N_EXEMPT = {}                     # net code -> the N_NOGO indices it may enter (it has a pad on the part)
l5keep = None                     # cell -> net code of the L5 pour (L5_KEEP) no other net's via may stand in
L5_EDGE = {}                      # 2 mm square -> [(x, y, net code)]: points 0.1 mm apart on the edges of the L5_KEEP pours (the leg rule)
L5_LIVEC = {}                     # net code -> {(i, j)}: L5_CELL cells of that pour that carry source-to-load current


def l5_live_cells(c, name, fill):
    """The cells of pour c (L5_CELL squares, by index from the map's origin) that carry current from the pour's source
    to its loads. fill: {(i, j)} cells the fill covers. Conjugate gradients on the sheet, the source held at zero."""
    source, loads, info = T.L5_FEED[name]
    own = [(o[0], o[1]) for o in BAR if o[3] == c]

    def at(ref):
        f_ = b.FindFootprintByReference(ref)
        mine = [(mm(p_.GetPosition().x), mm(p_.GetPosition().y)) for p_ in f_.Pads() if p_.GetNetname().split("/")[-1] == name] if f_ else []
        near = sorted((min(math.dist(q, p_) for p_ in mine), q) for q in own) if mine else []
        pts = [q for n_, (d_, q) in enumerate(near) if n_ < 2 or d_ <= 4.0]
        return {(i, j) for x, y in pts for i in range(int((x - X0 - 0.6) / L5_CELL), int((x - X0 + 0.6) / L5_CELL) + 1)
                for j in range(int((y - Y0 - 0.6) / L5_CELL), int((y - Y0 + 0.6) / L5_CELL) + 1) if (i, j) in fill}
    src = at(source)
    seen, todo = set(src), list(src)
    while todo:          # the piece of the pour the source stands in (at this cell size a neck may read as a gap)
        i, j = todo.pop()
        for r_ in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
            if r_ in fill and r_ not in seen:
                seen.add(r_)
                todo.append(r_)
    sinks = [s_ for s_ in (at(r_) - src for r_ in loads + info) if s_]
    if not src or not sinks or any(not s_ <= seen for s_ in sinks):
        return set(fill)          # nothing to tell a dead end by: the rule holds everywhere
    rest, fill = fill - seen, seen
    idx = {q: n_ for n_, q in enumerate(sorted(fill - src))}
    nb = [[idx[r_] for r_ in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)) if r_ in idx] for (i, j) in sorted(idx, key=idx.get)]
    deg = [sum(1 for r_ in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)) if r_ in fill) for (i, j) in sorted(idx, key=idx.get)]
    rhs = [0.0] * len(idx)
    for s_ in sinks:
        for q in s_:
            rhs[idx[q]] -= 1.0 / (len(sinks) * len(s_))
    v = [0.0] * len(idx)
    r = list(rhs)
    p = list(r)
    rr = sum(x * x for x in r)
    r0 = rr
    for _ in range(4000):
        if rr <= 1e-14 * r0:
            break
        ap = [deg[n_] * p[n_] - sum(p[m_] for m_ in nb[n_]) for n_ in range(len(p))]
        al = rr / sum(x * y for x, y in zip(p, ap))
        v = [x + al * y for x, y in zip(v, p)]
        r = [x - al * y for x, y in zip(r, ap)]
        rn = sum(x * x for x in r)
        p = [x + rn / rr * y for x, y in zip(r, p)]
        rr = rn
    lim = L5_LIVE / len(sinks)
    live = set(src) | rest
    for q, n_ in idx.items():
        i, j = q
        if any(abs(v[n_] - (v[idx[r_]] if r_ in idx else 0.0)) > lim for r_ in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)) if r_ in fill):
            live.add(q)
    return live


def l5_live(x, y, pc):
    """Does the pour pc carry current within a via's antipad and one cell of (x, y)?"""
    cells_ = L5_LIVEC.get(pc)
    if cells_ is None:
        return True
    r = VIA_D / 2 + SLOT_CLR + L5_CELL
    return any((i, j) in cells_ for i in range(int((x - X0 - r) / L5_CELL), int((x - X0 + r) / L5_CELL) + 1)
               for j in range(int((y - Y0 - r) / L5_CELL), int((y - Y0 + r) / L5_CELL) + 1))
L5_NOVIA = set()                  # net codes of L5_SHUT
if STAGE in STAGE_NETS:
    for q_, (ref_, lis_, grow_, own_, also_, *opt_) in enumerate(N_NOGO):
        opt_ = opt_[0] if opt_ else {}
        f_ = b.FindFootprintByReference(ref_)
        if f_ is None:
            continue
        cb_ = f_.GetCourtyard(pcbnew.B_CrtYd if f_.GetLayer() == pcbnew.B_Cu else pcbnew.F_CrtYd).BBox()
        if lis_ is None:      # the part's own layer
            lis_ = (2,) if f_.GetLayer() == pcbnew.B_Cu else (0,)
        if opt_.get("pads"):
            cb_ = pcbnew.BOX2I()
            for p_ in f_.Pads():
                cb_.Merge(p_.GetBoundingBox())
        gb_ = (mm(cb_.GetLeft()) - grow_[0], mm(cb_.GetTop()) - grow_[1], mm(cb_.GetRight()) + grow_[2], mm(cb_.GetBottom()) + grow_[3])
        if opt_.get("strip"):
            gb_ = (mm(cb_.GetRight()),) + gb_[1:]
        for n_ in pads_by_net:
            if n_.split("/")[-1] in also_:
                N_EXEMPT.setdefault(ncode(n_), set()).add(q_ + 1)
            elif "wide" in opt_ and (STAGE_NETS[STAGE].get(n_.split("/")[-1], 0.0) < opt_["wide"] - 1e-9 or
                                     any(gb_[0] <= mm(p_.GetPosition().x) <= gb_[2] and gb_[1] <= mm(p_.GetPosition().y) <= gb_[3] for _, p_ in pads_by_net[n_])):
                N_EXEMPT.setdefault(ncode(n_), set()).add(q_ + 1)
        for p_ in f_.Pads():
            if p_.GetNetname() and own_:
                N_EXEMPT.setdefault(ncode(p_.GetNetname()), set()).add(q_ + 1)
        for r_ in opt_.get("members", ()):      # the nets of a whole tile may enter (its own links and exits)
            for p_ in (b.FindFootprintByReference(r_).Pads() if b.FindFootprintByReference(r_) else ()):
                if p_.GetNetname():
                    N_EXEMPT.setdefault(ncode(p_.GetNetname()), set()).add(q_ + 1)
        for li_ in lis_:
            if nogo[li_] is None:
                nogo[li_] = bytearray(N)
            for k_, _, _ in cells(gb_, 0.0):
                if not nogo[li_][k_]:          # an earlier entry (the courtyard itself) keeps its cells
                    nogo[li_][k_] = q_ + 1
    GNDC = ncode("GND")
    l5keep = array("i", [0]) * N
    for z in ZNS:
        if z.GetLayer() == pcbnew.In4_Cu and z.GetZoneName().startswith("plan:") and z.IsFilled() and z.GetNetname().split("/")[-1] in L5_KEEP:
            ps_ = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(pcbnew.In4_Cu))
            ps_.Unfracture()
            for q_ in range(ps_.OutlineCount()):      # the pour's edge; a hole as small as an antipad is counted with its barrel
                for r_ in [ps_.Outline(q_)] + [ps_.Hole(q_, h_) for h_ in range(ps_.HoleCount(q_))
                                               if min(mm(ps_.Hole(q_, h_).BBox().GetWidth()), mm(ps_.Hole(q_, h_).BBox().GetHeight())) >= 2.5]:
                    pts_ = [(mm(r_.CPoint(k_).x), mm(r_.CPoint(k_).y)) for k_ in range(r_.PointCount())]
                    for a_, e_ in zip(pts_, pts_[1:] + pts_[:1]):
                        for k_ in range(max(1, math.ceil(math.dist(a_, e_) / 0.1))):
                            t_ = k_ / max(1, math.ceil(math.dist(a_, e_) / 0.1))
                            x_, y_ = a_[0] + (e_[0] - a_[0]) * t_, a_[1] + (e_[1] - a_[1]) * t_
                            L5_EDGE.setdefault((int(x_ // 2), int(y_ // 2)), []).append((x_, y_, ncode(z.GetNetname())))
            got_ = {}      # L5_CELL cell -> map cells of the fill in it
            st_ = int(round(L5_CELL / R))
            for k_ in raster(ps_):
                q_ = ((k_ % NX) // st_, (k_ // NX) // st_)
                got_[q_] = got_.get(q_, 0) + 1
            if z.GetNetname().split("/")[-1] in T.L5_FEED:
                L5_LIVEC.setdefault(ncode(z.GetNetname()), set()).update(q_ for q_, n_ in got_.items() if 2 * n_ >= st_ * st_)
            ps_.Inflate(MM(VIA_D / 2 + SLOT_CLR), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01))
            for k_ in raster(ps_):
                l5keep[k_] = ncode(z.GetNetname())
    for c_ in list(L5_LIVEC):
        L5_LIVEC[c_] = l5_live_cells(c_, name_of[c_].split("/")[-1], L5_LIVEC[c_])
    L5_NOVIA.update(ncode(n_) for n_ in pads_by_net if n_.split("/")[-1] in L5_SHUT)
    SLOTS.extend(array("i", [0]) * N for _ in LAYERS)
    for q_ in range(len(BAR)):
        slot_barrel(q_)


def n_nogo(c, li, k):
    g = nogo[li]
    return g is not None and g[k] and g[k] not in N_EXEMPT.get(c, ())


def l5_leg(pts, c):
    """The leg rule (L5_LEG_MIN): would vias of net c at pts neck another net's kept L5 pour? The fault as text, or None."""
    ap = VIA_D / 2 + SLOT_CLR
    reach = L5_LEG_MIN + ap
    for x, y in pts:
        pc = l5keep[K(x, y)]
        if pc in (0, c) or not l5_live(x, y, pc):
            continue
        gx, gy = int(x // 2), int(y // 2)
        # the nearest edge point of that pour in each of 32 directions
        near = {}
        for ax in range(gx - 2, gx + 3):
            for ay in range(gy - 2, gy + 3):
                for ex, ey, ec in L5_EDGE.get((ax, ay), ()):
                    if ec == pc:
                        d = math.hypot(ex - x, ey - y)
                        if d < reach:
                            k = int((math.atan2(ey - y, ex - x) + math.pi) / (math.pi / 16)) % 32
                            if k not in near or d < near[k][0]:
                                near[k] = (d, ex, ey)
        # an edge the antipad itself reaches is one way out, toward its nearest point: a via that stands on a straight
        # edge sees that edge on both sides of it
        touch_ = [k for k, v_ in near.items() if v_[0] <= ap]
        for k in sorted(touch_, key=lambda k_: near[k_][0])[1:]:
            del near[k]
        if len(near) < 2:
            continue
        holes_ = [(q[0], q[1], ap) for q in pts] + [(o[0], o[1], o[2] + SLOT_CLR) for ax in range(gx - 3, gx + 4) for ay in range(gy - 3, gy + 4)
                                                     for o in BARG.get((ax, ay), ()) if o[3] != pc]
        ways = []
        for d, ex, ey in near.values():
            ux, uy = ((ex - x) / d, (ey - y) / d) if d > 1e-9 else (1.0, 0.0)
            iv = []
            for hx, hy, hr in holes_:      # the part of the way that lies in an antipad
                t = (hx - x) * ux + (hy - y) * uy
                h2 = hr * hr - ((hx - x) ** 2 + (hy - y) ** 2 - t * t)
                if h2 > 0:
                    iv.append((max(0.0, t - math.sqrt(h2)), min(d, t + math.sqrt(h2))))
            cu_, end = d, 0.0
            for a_, e_ in sorted(iv):
                if e_ > max(a_, end):
                    cu_ -= e_ - max(a_, end)
                    end = e_
            ways.append((cu_, ux, uy))
        ways.sort()
        lim = math.cos(math.radians(L5_LEG_TURN))
        for i_, (ca, ux, uy) in enumerate(ways):
            if 2 * ca >= L5_LEG_MIN:
                break
            for cb, vx, vy in ways[i_ + 1:]:
                if ca + cb >= L5_LEG_MIN - 1e-6:
                    break
                if ux * vx + uy * vy <= lim:
                    return f"{name_of[pc].split('/')[-1]} L5 leg left {ca + cb:.1f} mm at ({x:.2f},{y:.2f})"
    return None


def n_via_ok(x, y, c):
    k = K(x, y)
    if c in L5_NOVIA and l5keep[k] not in (0, c):
        return False          # L5_SHUT: this net changes layer beside a kept pour, not in it
    if l5keep[k] not in (0, c) and l5_leg(((x, y),), c):
        return False          # the leg rule: this via alone would neck a leg of that pour
    return via_ok(x, y, c) and not any(n_nogo(c, li, k) for li in range(len(LAYERS)))


def n_lcost(x):
    """Cost per mm on F.Cu, L3, B.Cu for a net-stage track of width x. Up to INNER_MAX the tile stages' costs. A wider
    net (1 A and up) belongs on outer copper: B.Cu costs it little more than F.Cu, and inner copper (0.5 oz, 2.3
    times the resistance) INNER_COST times as much, so it takes L3 only for a hop under something it cannot pass on
    an outer layer, never for a run."""
    return (N_SIG_LCOST if N_SIG else LCOST) if x <= INNER_MAX + 1e-9 else (1.0, INNER_COST, 1.2)


pour_bad = []


def n_pour_box(names, grow):
    """A pour rectangle: the box of the pads named, grown by (west, north, east, south) mm; and the pads."""
    pr = [next(q for q in b.FindFootprintByReference(nm.split(".")[0]).Pads() if q.GetNumber() == nm.split(".")[1]) for nm in names.split()]
    bx = [pp.GetBoundingBox() for pp in pr]
    return (min(mm(q.GetLeft()) for q in bx) - grow[0], min(mm(q.GetTop()) for q in bx) - grow[1],
            max(mm(q.GetRight()) for q in bx) + grow[2], max(mm(q.GetBottom()) for q in bx) + grow[3]), pr


def n_drops_under_pours():
    """A pad of a plane net (VBUSP, +3V3, RF_VCC) that stands over or under a pour this stage is about to draw on another
    layer drops to its plane now, before the pour is filled: KiCad's fill then keeps clear of the via. Filled first,
    the pour took every via spot within reach of the pad, and the stage that routes the plane net (feeds, the last
    one) found the pad walled: U1.3 and R30.1 of the watchdog over the BM pour between the cell tabs on B.Cu."""
    boxes = [(("F", "B").index(layer) * 2, n_pour_box(names, grow)[0]) for _, layer, rects in N_POURS.get(STAGE, ()) for names, grow, *_ in rects]
    table = {k_: w_ for t_ in n_tables() for k_, w_ in t_.items()}
    S = int(3.0 / G)
    for ref, p, c, cx, cy, hw, hh in allpads:
        n = name_of.get(c, "")
        if n not in L5 or p.GetDrillSize().x > 0 or len(pad_layers(p)) != 1:
            continue
        m = VIA_D / 2 + 0.2      # a via beside the pad is still against the pour
        if not any(li != pad_layers(p)[0] and cx - hw - m < x1 and cx + hw + m > x0 and cy - hh - m < y1 and cy + hh + m > y0 for li, (x0, y0, x1, y1) in boxes):
            continue
        idx = next(i for i, it in enumerate(items[c]) if it[0] == "pad" and it[2] is p)
        piece = tree_of(c, idx)
        if any(items[c][v][0] == "via" and on_plane(n, items[c][v][1], items[c][v][2]) for v in piece):
            continue
        w = table.get(n.split("/")[-1], WIDE.get(n.split("/")[-1], 0.3))
        got = False
        if N_LOG:
            print(f"  drop {ref}.{p.GetNumber()} to its plane before the pours")
        # only the plain drop: at the pad's width or TAP_W, DROP_LEN at most. A pad with no such drop (R30.1: the way to
        # a via spot led round R29.2 on 0.2 mm and walled it) is left to its own stage, which joins it to a pad that has one
        for a in [a_ for a_ in n_anchors(c, piece, w) if a_["kind"] != "tee"][:NCAND]:
            for x in sorted({min(w, a["top"]), TAP_W}, reverse=True):
                st = n_starts(c, [a], x, [(a["x"], a["y"], 0.0, 0.0)])
                if x <= min(w, a["top"]) + 1e-9 and st and n_attempt(c, st[0], set(), set(), [], n_okmap(c, x), x, (-S, -S, S, S), 40000, [], False, plane=n, maxlen=DROP_LEN):
                    got = True
                    break
            if got:
                break
        if got:
            early.append(f"{n.split('/')[-1]} {ref}.{p.GetNumber()}")
    for it in new_items:      # on the board before the pours are filled
        b.Add(it)
    on_board.extend(new_items)


early, on_board = [], []
DROP_LEN = 3.0


def n_pours():
    """Draw and fill this stage's pours (N_POURS) and take them into the map as copper of their nets."""
    made = []
    for net, layer, rects in N_POURS.get(STAGE, ()):
        full = next((k for k in pads_by_net if k.split("/")[-1] == net), None)
        if full is None:
            pour_bad.append(f"pour {net}: no such net")
            continue
        outline, pl = pcbnew.SHAPE_POLY_SET(), []
        lands = []
        for names, grow, *flag in rects:
            (x0, y0, x1, y1), pr = n_pour_box(names, grow)
            one = pcbnew.SHAPE_POLY_SET()
            one.NewOutline()
            for q in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
                one.Append(MM(q[0]), MM(q[1]))
            outline.BooleanAdd(one)
            if flag:
                lands.append((x0, y0, x1, y1))
            pl += pr
        if outline.OutlineCount() != 1:
            pour_bad.append(f"pour {net}: its rectangles make {outline.OutlineCount()} pieces")
            continue
        z = pcbnew.ZONE(b)
        z.SetZoneName(f"recipe:net:{STAGE}")
        z.SetLayer({"F": pcbnew.F_Cu, "B": pcbnew.B_Cu}[layer])
        z.SetNet(b.FindNet(full))
        z.SetAssignedPriority(10 + sum(1 for q in ZNS if q.GetZoneName().startswith("recipe:")) + len(made))      # unique: see route_recipes.py
        z.SetLocalClearance(MM(0.2))
        z.SetMinThickness(MM(0.2))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        o = z.Outline()
        o.NewOutline()
        ring_ = outline.Outline(0)
        for q in range(ring_.PointCount()):
            o.Append(ring_.CPoint(q).x, ring_.CPoint(q).y)
        b.Add(z)
        made.append((z, net, " + ".join(r_[0] for r_ in rects), pl, lands))
    if not made:
        return
    pcbnew.ZONE_FILLER(b).Fill([m_[0] for m_ in made])
    for z, net, names, pl, lands in made:
        li = LAYERS.index(z.GetLayer())
        c = ncode(z.GetNetname())
        ps = z.GetFilledPolysList(z.GetLayer())
        for pp in pl:      # every pad of the net that a rectangle names lies in the fill, centre and all
            if pp.GetNetname() == z.GetNetname() and not ps.Contains(pp.GetBoundingBox().GetCenter()):
                pour_bad.append(f"pour {net} ({names}) does not reach {pp.GetParentFootprint().GetReference()}.{pp.GetNumber()}")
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
        zone_land[id(ps)] = lands


zone_land = {}       # pour -> the rectangles a track may leave it from (all of it when none is named)
MINRUN = 3           # lattice steps in the run that follows a turn
NCAND = 4            # anchors tried per piece and width
N_NODES = 120000     # search budget: this many nodes, plus as many again per 5 mm to go
STUB = 0.3           # cost of ending in a pad on a run cut short (a bend 0.1 or 0.2 mm before the end)
N_HW = 1.1           # weight on the distance still to go: keeps a long search on its line
N_PITCH = ((13, 9), (10, 7))      # lattice steps between the vias of a three-via change, orthogonal and diagonal runs: wide first
N_LOG = bool(os.environ.get("MAZE_ONLY") or os.environ.get("MAZE_LOG"))
ALLEX = frozenset(range(1, len(N_NOGO) + 1))
thin_changes = []    # layer changes of a 2 A net that got fewer than three vias
_ncells = {}


def widths(p, w):
    """Track widths to try at pad p for a net routed at w. There is no 0.2 mm fallback: full width at a pad that takes
    it, and at a small pad (a sense tap, a pull resistor, a gate, a card-edge finger) the pad's own width, which is that
    connection's bottleneck anyway, then 0.4 and 0.3 mm where a fine-pitch pad does not clear its neighbours."""
    bb_ = p.GetBoundingBox()
    d = min(mm(bb_.GetWidth()), mm(bb_.GetHeight()))
    if d >= w - 1e-9 or w <= 0.2:
        return [w]
    if d >= 0.9:      # a fuse or shunt pad a little narrower than the net: full width, or its own where a neighbour stands close
        return [w, math.floor(d * 10 + 1e-6) / 10]
    top = max(0.2, min(w, math.floor(d * 10 + 1e-6) / 10))
    return [x for x in (top, 0.4, 0.3) if x <= top] or [top]


def n_rect(p):
    pb = p.GetBoundingBox()
    return (mm(pb.GetCenter().x), mm(pb.GetCenter().y), mm(pb.GetWidth()) / 2, mm(pb.GetHeight()) / 2)


def n_rdist(r, x, y):
    return math.hypot(max(abs(x - r[0]) - r[2], 0.0), max(abs(y - r[1]) - r[3], 0.0))


def _rs_maps():
    """Hand maze_rs the obstacle maps as they stand (addresses only: the arrays stay here)."""
    m = RS.Maps(X0, Y0, R, G, NX, NY)
    for li in range(len(LAYERS)):
        m.cl[li], m.cu[li], m.tk[li] = RS.addr(cl[li]), RS.addr(cu[li]), RS.addr(tk[li])
        m.padf[li], m.ovr[li] = RS.addr(padf[li]), RS.addr(ovr[li])
        m.slots[li] = RS.addr(SLOTS[li]) if SLOTS else None
        m.nogo[li] = RS.addr(nogo[li]) if nogo[li] is not None else None
    m.l5keep = RS.addr(l5keep) if l5keep is not None else None
    m.pow = RS.LIBM_POW
    _RS.mz_set_maps(ctypes.byref(m))


def n_okmap(c, w):
    """ok(li, cell) for a track of width w centred on a map cell: 0 blocked, 1 free, 2 free but on or beside a track
    of its own net. Cached per cell (the map does not change while one connection is searched); the edge samples sit
    R/2 further out than ok_at's because the centre is snapped to its cell."""
    r = (w - 0.2) / 2
    offs = []
    if w > 0.2 + 1e-9:
        for dx, dy in ring(r + R / 2, max(16, math.ceil(2 * math.pi * r / 0.12))) + ring(r / 2, max(8, math.ceil(math.pi * r / 0.12))):
            o = int(round(dy / R)) * NX + int(round(dx / R))
            if o not in offs:
                offs.append(o)
    cache = [{} for _ in LAYERS]
    ex = N_EXEMPT.get(c, ())

    def ok(li, k):
        v = cache[li].get(k)
        if v is None:
            o, t, ov = cl[li], tk[li], ovr[li]
            g = nogo[li] if (nogo[li] is not None and ex != ALLEX) else None
            if o[k] not in (0, c):
                v = 1 if (cu[li][k] == c and not offs) else 0
            elif SLOTS[li][k] and c not in SLOT_NETS[SLOTS[li][k]] and cu[li][k] != c:
                v = 0          # over a plane slot of other nets
            elif offs and ov[k]:
                v = 0
            elif g is not None and g[k] and g[k] not in ex:
                v = 0
            else:
                v = 2 if t[k] == c else 1
                for d in offs:
                    kk = k + d
                    if o[kk] not in (0, c) or ov[kk] or (g is not None and g[kk] and g[kk] not in ex):
                        v = 0
                        break
                    if t[kk] == c:
                        v = 2
            cache[li][k] = v
        return v
    if _RS is None or not SLOTS:
        return ok
    _rs_maps()
    _offs = array("i", offs)
    h = _RS.mz_okmap_new(c, _offs.buffer_info()[0], len(_offs), sum(1 << e for e in ex))
    if MAZE_RUST == "2":
        ok._rs = h
        weakref.finalize(ok, _RS.mz_okmap_free, h)
        return ok
    mz_ok = _RS.mz_ok

    def ok_rs(li, k):
        v = mz_ok(h, li, k)
        if v < 0:
            raise IndexError("ok(%d, %d) off the map" % (li, k))
        return v
    ok_rs._rs = h
    weakref.finalize(ok_rs, _RS.mz_okmap_free, h)
    return ok_rs


def n_attached(c, x, y, pad=None):
    """Widest track of the net with an end on this via (or in this pad); 0 when there is none."""
    wmax = 0.0
    for it in items[c]:
        if it[0] == "trk":
            for e in (it[2], it[3]):
                if (pad.IsOnLayer(LAYERS[it[1]]) and pad.HitTest(pcbnew.VECTOR2I(MM(e[0]), MM(e[1])))) if pad is not None \
                        else math.hypot(e[0] - x, e[1] - y) <= VIA_D / 2:
                    wmax = max(wmax, it[4])
    return wmax


def n_anchors(c, side, w):
    """The exact points a search may start from on one piece (a set of item indices) of net c."""
    its = [items[c][v] for v in side]
    out = []
    # a pin of the fan-out part that has its escape via is continued from the via, not from the pad or the stub again
    fan = ESC_AREA is not None and any(it[0] == "pad" and it[1] == FAN for it in its) and any(it[0] == "via" for it in its)
    for it in its:
        if fan and it[0] != "via":
            continue
        if it[0] == "via":
            # the layers this net's tracks already reach the via on: a 2 A net leaves it on those only, since one via
            # alone is no layer change for it
            on = tuple(sorted({o2[1] for o2 in its if o2[0] == "trk" and min(math.hypot(o2[2][0] - it[1], o2[2][1] - it[2]),
                                                                              math.hypot(o2[3][0] - it[1], o2[3][1] - it[2])) <= VIA_D / 2}))
            out.append(dict(kind="via", x=it[1], y=it[2], layers=(0, 1, 2), on=on, d0=8, top=w, wt=n_attached(c, it[1], it[2]),
                            grp=n_group(c, it[1], it[2]) >= 3))
        elif it[0] == "pad":
            pos = it[2].GetPosition()
            out.append(dict(kind="pad", x=mm(pos.x), y=mm(pos.y), layers=tuple(pad_layers(it[2])), d0=8, top=widths(it[2], w)[0],
                            wt=n_attached(c, 0, 0, it[2]), pad=it[2]))
        elif it[0] == "trk":
            li, a, e, wt = it[1], it[2], it[3], it[4]
            L = math.dist(a, e)
            if L < 1e-6:
                continue
            top = w if wt >= 0.4 - 1e-9 else max(0.2, math.floor(wt * 10 + 1e-6) / 10)     # a thin lane is not widened
            ang = math.atan2(e[1] - a[1], e[0] - a[0]) / (math.pi / 4)
            if abs(ang - round(ang)) > 0.01:
                continue
            for q, o_ in ((a, e), (e, a)):
                if not any((o2[0] == "via" and math.hypot(o2[1] - q[0], o2[2] - q[1]) < 0.31) or
                           (o2[0] == "trk" and o2 is not it and o2[1] == li and seg_dist(o2[2], o2[3], o2[4] / 2)(q[0], q[1]) <= 0.02) or
                           (o2[0] == "pad" and o2[2].HitTest(pcbnew.VECTOR2I(MM(q[0]), MM(q[1]))))
                           for o2 in its):
                    out.append(dict(kind="end", x=q[0], y=q[1], layers=(li,), top=top, wt=wt,
                                    d0=round(math.atan2(q[1] - o_[1], q[0] - o_[0]) / (math.pi / 4)) % 8))
            out.append(dict(kind="tee", a=a, e=e, L=L, layers=(li,), d0=round(ang) % 8, top=top, wt=wt))
    return out


def n_starts(c, raw, x, rects, mv=False):
    """Anchors that take width x, as search starts (dist, rank, x, y, layers, d0, forced steps, exempt radius, kind),
    the nearest to the goal pads first. A via or pad is left in any direction, a track end within 45 degrees of
    straight on, a T point square to its track and at least a track width from the track's ends."""
    out, seen = [], set()
    late = False

    def add(kind, px, py, layers, d0, force, exr):
        key = (round(px, 3), round(py, 3), layers, d0)
        if key not in seen:
            seen.add(key)
            out.append((min(n_rdist(r, px, py) for r in rects) + (100.0 if late else 0.0), ("via", "pad", "end", "tee").index(kind), px, py, layers, d0, force, exr, kind))
    for a in raw:
        late = a.get("late")      # tried after the others: the near end of a three-via row
        if a["top"] < x - 1e-9:
            continue
        wt = a["wt"]
        if a["kind"] in ("via", "pad"):
            # two tracks leave one via or pad side by side until they are clear of each other
            # a three-via group is a layer change to any layer; a single via is none for a 2 A net, which leaves it on
            # the layers its tracks already reach it on
            add(a["kind"], a["x"], a["y"], (mv and not a.get("grp") and a.get("on")) or a["layers"], 8, 0, max(0.8, 1.45 * (wt / 2 + x / 2 + 0.15) + 0.1) if wt else 0.8)
        elif a["kind"] == "end":
            add("end", a["x"], a["y"], a["layers"], a["d0"], 0, wt / 2 + x / 2 + 0.3)
        else:
            m = max(wt, x / 2) + 0.1
            if a["L"] < 2 * m:
                continue
            ux, uy = DIRS[a["d0"]]
            un = math.hypot(ux, uy)
            for r in sorted(rects, key=lambda r_: seg_dist(a["a"], a["e"], 0)(r_[0], r_[1]))[:3]:
                t = max(m, min(a["L"] - m, ((r[0] - a["a"][0]) * ux + (r[1] - a["a"][1]) * uy) / un))
                s_ = round(t / un, 3)
                px, py = a["a"][0] + ux * s_, a["a"][1] + uy * s_
                q = pcbnew.VECTOR2I(MM(px), MM(py))
                if any((o2[0] == "via" and math.hypot(o2[1] - px, o2[2] - py) < 0.3 + x / 2) or
                       (o2[0] == "pad" and o2[2].IsOnLayer(LAYERS[a["layers"][0]]) and o2[2].HitTest(q)) or
                       (o2[0] == "trk" and o2[1] == a["layers"][0] and min(math.dist((px, py), o2[2]), math.dist((px, py), o2[3])) < max(o2[4], x) / 2 + 0.1)
                       for o2 in items[c]):
                    continue          # a T is not stacked on a via, a pad, or another track's end
                for pd in ((a["d0"] + 2) % 8, (a["d0"] + 6) % 8):
                    if DIRS[pd][0] * (r[0] - px) + DIRS[pd][1] * (r[1] - py) > 1e-6:
                        step = G * (1.41421 if pd % 2 else 1.0)
                        force = max(MINRUN, math.ceil((wt / 2 + x / 2 + 0.15) / step) + 1)
                        add("tee", px, py, a["layers"], pd, force, force * step + 0.01)
    return sorted(out)


def n_path(chain, ax, ay):
    """The lattice points [(li, x, y)] a chain of search states (li, i, j, d, term) runs through."""
    pts = [(chain[0][0], ax + chain[0][1] * G, ay + chain[0][2] * G)]
    for a, e in zip(chain, chain[1:]):
        if e[4] & 3 == 3:
            continue
        if (a[1], a[2]) == (e[1], e[2]):
            pts.append((e[0], ax + e[1] * G, ay + e[2] * G))
            continue
        m = max(abs(e[1] - a[1]), abs(e[2] - a[2]))
        di, dj = (e[1] - a[1]) // m, (e[2] - a[2]) // m
        if a[0] != e[0]:          # a three-via change: the new layer starts at the first via
            pts.append((e[0], ax + a[1] * G, ay + a[2] * G))
        pts += [(e[0], ax + (a[1] + s_ * di) * G, ay + (a[2] + s_ * dj) * G) for s_ in range(1, m + 1)]
    return pts


def n_search_py(c, st, gc, gz, rects, ok, box, max_nodes, ex_rects, mv, plane=None, tees=(), lands=(), stop=None, vias=True, ban=(), lay=(0, 1, 2), lcost=LCOST,
                maxvia=None):
    """A* from an anchor on the lattice (ax + i*G, ay + j*G) to a pad cell of gc, a pour cell of gz or, plane given, a
    spot where a via reaches that pour. Only inside a pad may a path end short of a complete run: anywhere else a
    segment under 0.15 mm is the near-end joint the angle gate rejects. Returns (path [(li, x, y)], nodes, closest):
    path None when there is none, nodes negative when the budget ran out, closest the point reached nearest the goal.
    Load connections add two goals. tees: trunk tracks, met square on and ended exactly on the centreline (the last
    run is stretched to it). lands: strips on the long axis of a narrow pad, entered heading for the pad, from where a
    straight neck at the pad's width finishes the path. The fourth value is None, ("tee", point) or ("land", neck
    segment, text). stop(li, x, y, cell): a goal by predicate, searched without a heuristic (an escape).
    maxvia: the most layer changes the path may make (a signal net's via limit); the count is part of the state."""
    ax, ay, layers0, d0, force, exr = st
    ex2 = exr * exr
    i0, j0, i1, j1 = box
    vcache = {}

    square = [-1]

    def free(li, px, py):
        square[0] = -1
        k = K(px, py)
        if k < 0 or any((px - q[0]) ** 2 + (py - q[1]) ** 2 < 0.2 for q in ban):      # around a joint n_check turned down
            return -1
        v = ok(li, k)
        if v == 1:
            return k
        if v == 0:
            return -1
        if (px - ax) ** 2 + (py - ay) ** 2 <= ex2 or (li, k) in gc:
            return k
        for r in ex_rects:
            if abs(px - r[0]) <= r[2] and abs(py - r[1]) <= r[3]:
                return k
        for t in tees:          # the margin of a goal trunk is crossed square to it only
            if t["li"] == li and seg_dist(t["a"], t["e"], 0)(px, py) <= t["reach"]:
                square[0] = t["perp"]
                return k
        return -1

    def h(px, py):
        if plane or stop:
            return 0.0
        best = 1e9
        for r in rects:
            dx, dy = abs(px - r[0]) - r[2], abs(py - r[1]) - r[3]
            if dx < 0:
                dx = 0.0
            if dy < 0:
                dy = 0.0
            v = dx + 0.41421 * dy if dx > dy else dy + 0.41421 * dx
            if v < best:
                best = v
        return best * N_HW

    def viaok(i, j):
        v = vcache.get((i, j))
        if v is None:
            v = vcache[(i, j)] = n_via_ok(ax + i * G, ay + j * G, c)
        return v
    ncache = {}

    def vnear(pts):
        """What the vias at these lattice points cost beyond VIA_COST: L5_COST for each that stands in or against another
        net's L5 pour (L5_KEEP), NEAR_OWN once when one would merge antipads with a barrel that stands."""
        cost, near = 0.0, False
        for i, j in pts:
            v = ncache.get((i, j))
            if v is None:
                v = ncache[(i, j)] = (c != GNDC and slot_near(ax + i * G, ay + j * G, c), l5keep[K(ax + i * G, ay + j * G)] not in (0, c))
            near = near or v[0]
            cost += L5_COST if v[1] else 0.0
        return cost + (NEAR_OWN if near else 0.0)
    best, prev, q, cnt = {}, {}, [], 0
    landed = {}
    closest = (1e9, 0, 0.0, 0.0)
    for li in layers0:
        if li not in lay or ok(li, K(ax, ay)) == 0:
            continue
        s = (li, 0, 0, d0, 0 if d0 == 8 or force else 2)      # 2: a track end, where even straight on starts with a complete run
        if force:
            di, dj = DIRS[d0]
            if all(free(li, ax + s_ * di * G, ay + s_ * dj * G) >= 0 for s_ in range(1, force + 1)):
                prev[s] = None
                t = (li, force * di, force * dj, d0, 0)
                best[t] = force * G * (1.41421 if d0 % 2 else 1.0) * lcost[li]
                heapq.heappush(q, (best[t] + h(ax + t[1] * G, ay + t[2] * G), 0, t, s))
            continue
        best[s] = 0.0
        heapq.heappush(q, (h(ax, ay), 0, s, None))
    n = 0
    while q:
        f, _, s, p = heapq.heappop(q)
        if s in prev:
            continue
        prev[s] = p
        li, i, j, d, term = s
        nv, term = term >> 2, term & 3
        x, y = ax + i * G, ay + j * G
        g = best[s]
        fin = landed.get(s)
        if p is not None and not term and d != 8:
            for t in tees:
                if t["li"] != li or d % 4 != t["perp"]:
                    continue
                u = (x - t["a"][0]) * t["u"][0] + (y - t["a"][1]) * t["u"][1]
                off = (x - t["a"][0]) * t["u"][1] - (y - t["a"][1]) * t["u"][0]
                if abs(off) <= G * (0.70711 if d % 2 else 0.5) + 1e-6 and t["m"] <= u <= t["L"] - t["m"]:
                    foot = (round(t["a"][0] + u * t["u"][0], 6), round(t["a"][1] + u * t["u"][1], 6))
                    if t["clear"](foot):
                        fin = ("tee", foot)
                        break
            if fin is None:
                for ld in lands:
                    if ld["li"] == li and ld["d"] == d and ld["x0"] <= x <= ld["x1"] and ld["y0"] <= y <= ld["y1"]:
                        neck = ld["neck"](x, y)
                        t = (li, i, j, d, 3 | nv << 2)
                        if neck and g + 3 * neck[2] < best.get(t, 1e18):
                            best[t] = g + 3 * neck[2]      # the shortest neck that clears wins
                            landed[t] = ("land", neck[0], neck[1])
                            cnt += 1
                            heapq.heappush(q, (best[t] + h(x, y), cnt, t, s))
        if p is not None and (fin or (stop and not term and d != 8 and stop(li, x, y, K(x, y))) or (li, K(x, y)) in gc or (not term and (li, K(x, y)) in gz) or (plane and d != 8 and viaok(i, j) and on_plane(plane, x, y, new=True))):
            chain = []
            while s is not None:
                chain.append(s)
                s = prev[s]
            chain.reverse()
            return n_path(chain, ax, ay), n, closest, fin
        if term in (1, 3):
            continue
        if f - g < closest[0]:
            closest = (f - g, li, x, y)
        n += 1
        if n > max_nodes:
            return None, -n, closest, None
        for k, steps in ([(k_, MINRUN) for k_ in range(8)] if d == 8 else ((d, MINRUN if term else 1), ((d + 1) % 8, MINRUN), ((d + 7) % 8, MINRUN))):
            di, dj = DIRS[k]
            sc = G * (1.41421 if k % 2 else 1.0) * lcost[li]
            so = G * (1.41421 if k % 2 else 1.0) * SLOT_OWN
            sl = SLOTS[li]
            ng = g + (TURN if d not in (8, k) else 0.0)
            ii, jj = i, j
            for s_ in range(1, steps + 1):
                ii += di
                jj += dj
                if not (i0 <= ii <= i1 and j0 <= jj <= j1):
                    break
                nx_, ny_ = ax + ii * G, ay + jj * G
                kk = free(li, nx_, ny_)
                if kk < 0 or (square[0] >= 0 and k % 4 != square[0]):
                    break
                ng += sc + (so if sl[kk] else 0.0)      # inside a slot of its own net (one of another net is shut)
                last = s_ == steps
                if last or (li, kk) in gc:      # a path may end inside its pad before the run is complete, at a price
                    t = (li, ii, jj, k, (0 if last else 1) | nv << 2)
                    tg = ng if last else ng + STUB
                    if tg < best.get(t, 1e18):
                        best[t] = tg
                        cnt += 1
                        heapq.heappush(q, (tg + h(nx_, ny_), cnt, t, s))
        if vias and (maxvia is None or nv < maxvia) and viaok(i, j):
            nv1 = 0 if maxvia is None else (nv + 1) << 2
            for lj in lay:
                if lj == li:
                    continue
                if not mv:
                    # a wide track's round end at the via reaches past the via's land: it must be clear on the new layer too
                    if free(lj, x, y) >= 0:
                        t = (lj, i, j, 8, nv1)
                        ng = g + VIA_COST + vnear(((i, j),))
                        if ng < best.get(t, 1e18):
                            best[t] = ng
                            cnt += 1
                            heapq.heappush(q, (ng + h(x, y), cnt, t, s))
                elif d != 8 and not term:
                    # a 2 A net changes layer on three vias along a straight run that both layers carry: VIA_SEP apart
                    # where there is room (their plane antipads then leave a web between them), 0.9 mm apart where not
                    di, dj = DIRS[d]
                    for P in N_PITCH[d % 2]:
                        if not (i0 <= i + 2 * P * di <= i1 and j0 <= j + 2 * P * dj <= j1) or not (viaok(i + P * di, j + P * dj) and viaok(i + 2 * P * di, j + 2 * P * dj)):
                            continue
                        row = tuple((ax + (i + s_ * P * di) * G, ay + (j + s_ * P * dj) * G) for s_ in range(3))
                        if any(l5keep[K(*q_)] not in (0, c) for q_ in row) and l5_leg(row, c):
                            continue      # the three together would neck a leg that each alone leaves whole
                        if all(free(li, ax + (i + s_ * di) * G, ay + (j + s_ * dj) * G) >= 0 and free(lj, ax + (i + s_ * di) * G, ay + (j + s_ * dj) * G) >= 0
                               for s_ in range(0, 2 * P + 1)):
                            t = (lj, i + 2 * P * di, j + 2 * P * dj, d, 0)
                            ng = g + 2 * VIA_COST + 2 * P * G * (1.41421 if d % 2 else 1.0) * lcost[lj] + (ROW_NARROW if P != N_PITCH[d % 2][0] else 0.0) \
                                + vnear(((i, j), (i + P * di, j + P * dj), (i + 2 * P * di, j + 2 * P * dj)))
                            if ng < best.get(t, 1e18):
                                best[t] = ng
                                cnt += 1
                                heapq.heappush(q, (ng + h(ax + t[1] * G, ay + t[2] * G), cnt, t, s))
                            break
    return None, n, closest, None


def n_search_rs(c, st, gc, gz, rects, ok, box, max_nodes, ex_rects, mv, plane=None, tees=(), lands=(), stop=None, vias=True, ban=(), lay=(0, 1, 2), lcost=LCOST,
                maxvia=None):
    """n_search in Rust (maze_rs): the same arguments, the same result. The maps are read in place; what needs pcbnew
    or Python's own caches (the stop predicate, the L5 leg rule, a pour's fill, a tee's clearance, a land's neck) is
    called back. A via spot held for the net is told by lattice index, so Python's round() decides it."""
    ax, ay, layers0, d0, force, exr = st
    _rs_maps()
    q = RS.Search()
    q.ok, q.c, q.gndc, q.ex = ok._rs, c, GNDC, sum(1 << e for e in N_EXEMPT.get(c, ()))
    q.ax, q.ay, q.d0, q.force, q.mv, q.exr = ax, ay, d0, int(force), bool(mv), exr
    q.bx[:] = box
    q.max_nodes = max_nodes
    q.maxvia = -1 if maxvia is None else maxvia
    keep = []

    def ints(vals):
        a = array("i", vals)
        keep.append(a)
        return a.buffer_info()[0], len(a)

    def doubles(rows, width):
        a = array("d", itertools.chain.from_iterable(r[:width] for r in rows))
        keep.append(a)
        return a.buffer_info()[0], len(a) // width
    q.layers0, q.n_layers0 = ints(layers0)
    q.lay, q.n_lay = ints(lay)
    q.gc, n_ = ints(itertools.chain.from_iterable(gc))
    q.n_gc = n_ // 2
    q.gz, n_ = ints(itertools.chain.from_iterable(gz))
    q.n_gz = n_ // 2
    q.rects, q.n_rects = doubles(rects, 4)
    q.ex_rects, q.n_ex_rects = doubles(ex_rects, 4)
    q.ban, q.n_ban = doubles(ban, 2)
    q.lcost[:] = lcost
    tt = (RS.Tee * len(tees))()
    for o, t in zip(tt, tees):
        o.li, o.perp, o.reach, o.m, o.len = t["li"], t["perp"], t["reach"], t["m"], t["L"]
        o.a[:], o.e[:], o.u[:] = t["a"], t["e"], t["u"]
    ll = (RS.Land * len(lands))()
    for o, ld in zip(ll, lands):
        o.li, o.d, o.x0, o.x1, o.y0, o.y1 = ld["li"], ld["d"], ld["x0"], ld["x1"], ld["y0"], ld["y1"]
    q.tees, q.n_tees, q.lands, q.n_lands = ctypes.addressof(tt), len(tees), ctypes.addressof(ll), len(lands)
    q.holes, q.n_holes = doubles(((hx, hy, hr, hc, hc == c and (c, round(hx, 3), round(hy, 3)) in HELD, gx, gy)
                                  for (gx, gy), lst in holes.items() for hx, hy, hr, hc in lst), 7)
    q.bars, q.n_bars = doubles(((o[0], o[1], VIA_D / 2 + o[2] + 2 * SLOT_CLR + SLOT_WEB, o[3], 0, gx, gy)
                                for (gx, gy), lst in BARG.items() for o in lst), 7)
    held = []
    for hc, hx, hy in HELD:
        if hc == c:
            bi, bj = int(round((hx - ax) / G)), int(round((hy - ay) / G))
            held += [v for i in range(bi - 2, bi + 3) if round(ax + i * G, 3) == hx
                     for j in range(bj - 2, bj + 3) if round(ay + j * G, 3) == hy for v in (i, j)]
    q.held, n_ = ints(held)
    q.n_held = n_ // 2
    q.vring, q.n_vring = doubles(VRING, 2)
    q.pring, q.n_pring = doubles(PRING, 2)
    q.has_plane, q.has_stop, q.vias, q.novia, q.minrun = bool(plane), bool(stop), bool(vias), c in L5_NOVIA, MINRUN
    q.pitch[:] = N_PITCH[0] + N_PITCH[1]
    q.turn, q.stub, q.via_cost, q.l5_cost, q.near_own, q.slot_own, q.row_narrow = TURN, STUB, VIA_COST, L5_COST, NEAR_OWN, SLOT_OWN, ROW_NARROW
    q.hw, q.via_sep, q.via_dr2, q.hole_clr = N_HW, VIA_SEP, VIA_DR / 2, HOLE_CLR
    err, feet, necks_ = [], {}, []

    def guard(fn):
        def run(*a):
            try:
                return fn(*a)
            except BaseException as e_:      # an exception cannot cross the C frames: stop the search, raise it after
                err.append(e_)
                return -2
        return run

    def tee_clear(ti, x, y):
        t = tees[ti]
        u = (x - t["a"][0]) * t["u"][0] + (y - t["a"][1]) * t["u"][1]
        foot = (round(t["a"][0] + u * t["u"][0], 6), round(t["a"][1] + u * t["u"][1], 6))
        if t["clear"](foot):
            feet[(ti, x, y)] = foot
            return 1
        return 0

    def land_neck(li_, x, y, out):
        neck = lands[li_]["neck"](x, y)
        if not neck:
            return -1
        out[0] = neck[2]
        necks_.append(("land", neck[0], neck[1]))
        return len(necks_) - 1
    q.cb_stop = RS.CB_STOP(guard(lambda li, x, y, k: 1 if stop(li, x, y, k) else 0))
    q.cb_leg1 = RS.CB_LEG1(guard(lambda x, y: 1 if l5_leg(((x, y),), c) else 0))
    q.cb_leg3 = RS.CB_LEG3(guard(lambda x0, y0, x1, y1, x2, y2: 1 if l5_leg(((x0, y0), (x1, y1), (x2, y2)), c) else 0))
    q.cb_plane = RS.CB_PLANE(guard(lambda x, y: 1 if on_plane(plane, x, y, new=True) else 0))
    q.cb_tee = RS.CB_TEE(guard(tee_clear))
    q.cb_neck = RS.CB_NECK(guard(land_neck))
    status = _RS.mz_n_search(ctypes.byref(q))
    if err:
        raise err[0]
    if status == -3:
        raise RuntimeError("maze_rs: a fault the Python search would have raised on (an index off the map, or no L5 keep map)")
    closest = (q.closest_h, q.closest_li, q.closest_x, q.closest_y) if q.closest_set else (1e9, 0, 0.0, 0.0)
    if status != 1:
        return None, q.nodes, closest, None
    flat = (ctypes.c_int * (5 * q.chain_len))()
    _RS.mz_chain(flat)
    chain = [tuple(flat[5 * v:5 * v + 5]) for v in range(q.chain_len)]
    end = chain[-1]
    fin = None if q.fin_kind == 0 else ("tee", feet[(q.fin_ref, ax + end[1] * G, ay + end[2] * G)]) if q.fin_kind == 1 else necks_[q.fin_ref]
    return n_path(chain, ax, ay), q.nodes, closest, fin


_rs_diff = [0, 0]


def n_search(c, st, gc, gz, rects, ok, *a, **k):
    if _RS is None or not hasattr(ok, "_rs"):
        return n_search_py(c, st, gc, gz, rects, ok, *a, **k)
    if MAZE_RUST != "2":
        return n_search_rs(c, st, gc, gz, rects, ok, *a, **k)
    want, got = n_search_py(c, st, gc, gz, rects, ok, *a, **k), n_search_rs(c, st, gc, gz, rects, ok, *a, **k)
    _rs_diff[0] += 1
    if want != got:
        _rs_diff[1] += 1
        print("MAZE_RUST DIFF search %d of net %s from (%r, %r): python %r nodes, closest %r, fin %r, path %r; rust %r nodes, closest %r, fin %r, path %r"
              % (_rs_diff[0], name_of[c], st[0], st[1], want[1], want[2], want[3], want[0] and (len(want[0]), want[0][-1]),
                 got[1], got[2], got[3], got[0] and (len(got[0]), got[0][-1])))
    return want


n_search = _timed("n_search", n_search)


def n_plan(c, path, w, mv, ok, head=None, fin=None):
    """The segments [(li, a, e, w)] and vias [(x, y)] a path stands for, laid by n_commit once n_check passes them."""
    segs, vias, thin = [], [], []
    pads = [it[2] for it in items[c] if it[0] == "pad"]
    stops = [("pad", p, n_rect(p)) for p in pads] + [("via", None, (it[1], it[2], 0.2, 0.2)) for it in items[c] if it[0] == "via"]

    def run(pts, li):
        k = 0
        while k < len(pts) - 1:
            d = (round((pts[k + 1][0] - pts[k][0]) / G), round((pts[k + 1][1] - pts[k][1]) / G))
            m = k + 1
            while m + 1 < len(pts) and (round((pts[m + 1][0] - pts[m][0]) / G), round((pts[m + 1][1] - pts[m][1]) / G)) == d:
                m += 1
            # a straight run is cut where it passes through a pad or a via of its net, so that copper is joined by an
            # end point there (tree_of and the whole-net check go by end points); no piece under 0.2 mm
            cut = {k, m}
            for kind, o, r in stops:
                if kind == "pad" and not o.IsOnLayer(LAYERS[li]):
                    continue
                inside = [t for t in range(k, m + 1) if abs(pts[t][0] - r[0]) <= r[2] and abs(pts[t][1] - r[1]) <= r[3]
                          and (kind == "via" or o.HitTest(pcbnew.VECTOR2I(MM(pts[t][0]), MM(pts[t][1]))))]
                if inside and k not in inside and m not in inside:
                    t = min(inside, key=lambda t_: math.dist(pts[t_], r[:2]))
                    if all(abs(t - u) >= 2 for u in cut):
                        cut.add(t)
            cut = sorted(cut)
            for u, v in zip(cut, cut[1:]):
                qa, qe = pcbnew.VECTOR2I(MM(pts[u][0]), MM(pts[u][1])), pcbnew.VECTOR2I(MM(pts[v][0]), MM(pts[v][1]))
                if not any(p.IsOnLayer(LAYERS[li]) and p.HitTest(qa) and p.HitTest(qe) for p in pads):      # both ends in one pad: nothing to add
                    segs.append((li, pts[u], pts[v], w))
            k = m
    cuts = [k for k in range(len(path) - 1) if path[k + 1][0] != path[k][0]]
    lo = 0
    for k in cuts + [len(path) - 1]:
        run([(q[1], q[2]) for q in path[lo:k + 1]], path[lo][0])
        lo = k + 1
    if fin and fin[0] == "tee":
        segs[-1] = (segs[-1][0], segs[-1][1], fin[1], w)
    elif fin:
        segs.append(fin[1])
    if head:
        segs.insert(0, head)
    for k in cuts:
        li, lj = path[k][0], path[k + 1][0]
        vias.append((path[k][1], path[k][2]))
        if not mv:
            continue
        diag = k + 2 < len(path) and abs(path[k + 2][1] - path[k + 1][1]) > 1e-6 and abs(path[k + 2][2] - path[k + 1][2]) > 1e-6
        for P in N_PITCH[1 if diag else 0]:
            fwd, back = [], []
            for step in (P, 2 * P):
                m2, m3 = k + 1 + step, k - step
                if (m2 < len(path) and all(q[0] == lj for q in path[k + 1:m2 + 1]) and n_via_ok(path[m2][1], path[m2][2], c)
                        and all(ok(li, K(q[1], q[2])) for q in path[k + 1:m2 + 1])):
                    fwd.append(m2)
                if (m3 >= 0 and all(q[0] == li for q in path[m3:k + 1]) and n_via_ok(path[m3][1], path[m3][2], c)
                        and all(ok(lj, K(q[1], q[2])) for q in path[m3:k + 1])):
                    back.append(m3)
            if len(fwd) == 2 or len(back) == 2:
                break
        if len(fwd) == 2 or len(fwd) >= len(back):
            vias += [(path[m2][1], path[m2][2]) for m2 in fwd]
            if fwd:
                run([(q[1], q[2]) for q in path[k + 1:fwd[-1] + 1]], li)
            got = 1 + len(fwd)
        else:
            vias += [(path[m3][1], path[m3][2]) for m3 in back]
            run([(q[1], q[2]) for q in path[back[-1]:k + 1]], lj)
            got = 1 + len(back)
        if got < 3:
            thin.append(f"{name_of[c].split('/')[-1]} changes layer on {got} via(s) at ({path[k][1]:.2f},{path[k][2]:.2f})")
    # two rows end to end (F.Cu to L3, then L3 to B.Cu) share the via they meet on: one via, not two in one hole
    vias = [v for n_, v in enumerate(vias) if not any(math.dist(v, u) < 1e-6 for u in vias[:n_])]
    return segs, vias, thin


def n_exact(c, path, segs, vias, w, ok, fin, mv):
    """A planned path's end at a pad made exact: independent of the phase of the search lattice (anchored on the path's
    start) against the pad. Returns (segs, vias), changed or as they came.
    The end is moved onto the lattice anchored on the pad's own centre, and onto the centre itself when the last run
    then lies on a centre line (within 0.5 mm: a big pad is not run through to its middle); a landing before a narrow
    pad is moved onto the pad's axis, and its neck with it. No segment is added. Two runs that meet at a corner take
    the move up: the first is lengthened by a, the second by b, and everything after them (runs, vias, the end) shifts
    by a u1 + b u2, 0.07 mm at most. The last corner is tried first, then the corners before it (a path that comes
    into the pad straight from a via has its last corner before that via, which moves too). A path with no corner is
    one run straight from its anchor: only its length is set, the end is the foot of the pad's centre on it.
    What moves is tested like what was searched (obstacle map along the runs, n_via_ok at the vias); a move that does
    not clear, leaves a run under 0.2 mm, or would take a joint off a pad or via that stands, is not made."""
    if not path or not segs or (fin and fin[0] != "land"):
        return segs, vias
    li, end = path[-1][0], (path[-1][1], path[-1][2])
    j = next((k for k in range(len(segs) - 1, -1, -1) if segs[k][0] == li and math.dist(segs[k][2], end) < 1e-6 and abs(segs[k][3] - w) < 1e-9), None)
    if j is None:
        return segs, vias
    neck = fin[1] if fin else None
    tip = neck[2] if fin else end          # the point that lies in the pad
    pad = next((it[2] for it in items[c] if it[0] == "pad" and it[2].IsOnLayer(LAYERS[li]) and it[2].HitTest(pcbnew.VECTOR2I(MM(tip[0]), MM(tip[1])))), None)
    if pad is None:
        return segs, vias
    cx, cy = mm(pad.GetPosition().x), mm(pad.GetPosition().y)
    A, P = segs[j][1], segs[j][2]
    Lj = math.dist(A, P)
    uj = ((P[0] - A[0]) / Lj, (P[1] - A[1]) / Lj)
    ex, ey = cx - P[0], cy - P[1]
    if fin:      # the landing goes onto the pad's long axis: only the offset across the axis is taken out
        t = ex * -uj[1] + ey * uj[0]
        ex, ey = t * -uj[1], t * uj[0]
    else:
        ex, ey = ex - G * round(ex / G), ey - G * round(ey / G)
    okn = n_okmap(c, neck[3]) if fin else None
    stands = [(it[1], it[2]) for it in items[c] if it[0] == "via"]
    ownpads = [it[2] for it in items[c] if it[0] == "pad"]

    def clear(sg, f_):
        l_, a_, e_ = sg[0], sg[1], sg[2]
        n_ = max(1, math.ceil(math.dist(a_, e_) / (G / 2)))      # the search tests a run every lattice step
        return all(K(a_[0] + (e_[0] - a_[0]) * t / n_, a_[1] + (e_[1] - a_[1]) * t / n_) >= 0 and
                   f_(l_, K(a_[0] + (e_[0] - a_[0]) * t / n_, a_[1] + (e_[1] - a_[1]) * t / n_)) for t in range(n_ + 1))

    def joint(q, l_):
        """q is a joint with copper that stands: on a via of the net, or in one of its pads other than the goal."""
        return any(math.dist(q, v) < 0.31 for v in stands) or \
            any(o is not pad and o.IsOnLayer(LAYERS[l_]) and o.HitTest(pcbnew.VECTOR2I(MM(q[0]), MM(q[1]))) for o in ownpads)

    def moved(k):
        """segs and vias with the corner between segs[k] and segs[k + 1] taking the move up, or None."""
        s1, s2 = segs[k], segs[k + 1]
        if s1[0] != s2[0] or abs(s1[3] - w) > 1e-9 or abs(s2[3] - w) > 1e-9 or math.dist(s1[2], s2[1]) > 1e-6:
            return None
        V = s1[2]
        L1, L2 = math.dist(s1[1], V), math.dist(V, s2[2])
        u1, u2 = ((V[0] - s1[1][0]) / L1, (V[1] - s1[1][1]) / L1), ((s2[2][0] - V[0]) / L2, (s2[2][1] - V[1]) / L2)
        den = u1[0] * u2[1] - u1[1] * u2[0]
        if abs(den) < 0.5 or any(math.dist(v, V) < 0.31 for v in list(vias) + stands) or joint(V, s1[0]):
            return None
        a, b_ = (ex * u2[1] - ey * u2[0]) / den, (u1[0] * ey - u1[1] * ex) / den
        if L1 + a < 0.2 - 1e-9 or L2 + b_ < 0.2 - 1e-9:
            return None
        V2 = (V[0] + a * u1[0], V[1] + a * u1[1])

        def sh(q):
            return (q[0] + ex, q[1] + ey)
        new = list(segs)
        new[k] = (s1[0], s1[1], V2, w)
        new[k + 1] = (s2[0], V2, sh(s2[2]), w)
        tail = list(range(k + 2, j + 1)) + ([segs.index(neck)] if fin else [])
        for t in tail:
            if t <= j and (joint(segs[t][1], segs[t][0]) or abs(segs[t][3] - w) > 1e-9):
                return None
            new[t] = (segs[t][0], sh(segs[t][1]), sh(segs[t][2]), segs[t][3])
        if k + 1 < j and joint(s2[2], s2[0]):
            return None
        pts = [s2[2]] + [q for t in tail for q in (segs[t][1], segs[t][2])]
        nv = [sh(v) if any(math.dist(v, q) < 1e-6 for q in pts) else v for v in vias]
        if any(v2 is not v and not n_via_ok(v2[0], v2[1], c) for v, v2 in zip(vias, nv)):
            return None
        if not all(clear(new[t], okn if (fin and segs[t] is neck) else ok) for t in [k, k + 1] + tail):
            return None
        return new, nv
    out = None
    if math.hypot(ex, ey) > 1e-6:
        # a 2 A net's three-via rows are laid along the path's points: only its last corner, clear of them, may slide
        lo = j - 1 if mv else 0
        for k in range(j - 1, max(lo, j - 6) - 1, -1):
            if k < 0 or (mv and any(seg_dist(segs[t][1], segs[t][2], 0)(v[0], v[1]) < 0.31 for t in (k, k + 1) for v in vias)):
                continue
            out = moved(k)
            if out:
                break
    if out is None:      # no corner takes it: the end keeps its line
        t = ex * uj[0] + ey * uj[1]
        if fin or Lj + t < 0.2 - 1e-9:
            return segs, vias
        new = list(segs)
        new[j] = (li, A, (P[0] + t * uj[0], P[1] + t * uj[1]), w)
        out = (new, list(vias)) if clear(new[j], ok) else (list(segs), list(vias))
    new, nv = out
    if not fin:
        A2, T = new[j][1], new[j][2]
        if 1e-6 < math.hypot(cx - T[0], cy - T[1]) <= 0.5 and abs((cx - T[0]) * uj[1] - (cy - T[1]) * uj[0]) < 1e-6 \
                and (cx - A2[0]) * uj[0] + (cy - A2[1]) * uj[1] >= 0.2 and clear((li, A2, (cx, cy)), ok):
            new[j] = (li, A2, (cx, cy), w)
    tip = new[segs.index(neck)][2] if fin else new[j][2]
    if not pad.HitTest(pcbnew.VECTOR2I(MM(tip[0]), MM(tip[1]))):
        return segs, vias
    return new, nv


def n_end_phase(c, segs):
    """Offset of a planned path's last end from the lattice of the pad it lies in, mm, across and along its last
    segment, and the pad (None: it ends in no pad)."""
    for li, a, e, w in reversed(segs):
        for it in items[c]:
            if it[0] == "pad" and it[2].IsOnLayer(LAYERS[li]) and it[2].HitTest(pcbnew.VECTOR2I(MM(e[0]), MM(e[1]))):
                dx, dy = mm(it[2].GetPosition().x) - e[0], mm(it[2].GetPosition().y) - e[1]
                dx, dy = dx - G * round(dx / G), dy - G * round(dy / G)
                L = math.dist(a, e)
                return abs(dx * (e[1] - a[1]) - dy * (e[0] - a[0])) / L, abs(dx * (e[0] - a[0]) + dy * (e[1] - a[1])) / L, f"{it[1]}.{it[2].GetNumber()}"
    return None


COS135, COS90 = math.cos(math.radians(134.5)), math.cos(math.radians(89.5))


def n_check(c, segs, vias):
    """The angle gate's rules (routing_debt.py) and the no-duplicate rule, applied to planned segments against the
    net's laid tracks. Returns the first fault as text, or None."""
    vv = [(it[1], it[2]) for it in items[c] if it[0] == "via"] + list(vias)
    pads = [it[2] for it in items[c] if it[0] == "pad"]
    old = [(it[1], it[2], it[3], it[4]) for it in items[c] if it[0] == "trk"]

    def covered(p, li):
        return any(math.hypot(p[0] - vx, p[1] - vy) <= VIA_D / 2 - 0.1 for vx, vy in vv) or \
            any(pd.IsOnLayer(LAYERS[li]) and pd.HitTest(pcbnew.VECTOR2I(MM(p[0]), MM(p[1]))) for pd in pads)

    def cos(u, v):
        return (u[0] * v[0] + u[1] * v[1]) / (math.hypot(*u) * math.hypot(*v) + 1e-12)

    def same(p, q):
        return abs(p[0] - q[0]) < 0.0015 and abs(p[1] - q[1]) < 0.0015

    def end_rule(p, q, li, others):
        """End p of a segment p-q against the other segments of its layer."""
        for l2, c_, d_, w_ in others:
            if l2 != li:
                continue
            near = min(math.dist(p, c_), math.dist(p, d_))
            if near < w_ / 2 + 0.02:
                if 0.005 < near <= 0.15:
                    h0, h1 = (c_, d_) if math.dist(p, c_) < math.dist(p, d_) else (d_, c_)
                    if cos((q[0] - p[0], q[1] - p[1]), (h1[0] - h0[0], h1[1] - h0[1])) > COS90:
                        return f"near ends at ({p[0]:.2f},{p[1]:.2f})"
                continue
            L = math.dist(c_, d_)
            if L < 1e-4:
                continue
            u = ((p[0] - c_[0]) * (d_[0] - c_[0]) + (p[1] - c_[1]) * (d_[1] - c_[1])) / (L * L)
            off = abs((p[0] - c_[0]) * (d_[1] - c_[1]) - (p[1] - c_[1]) * (d_[0] - c_[0])) / L
            if 0 < u < 1 and off < 0.02 and COS90 < abs(cos((q[0] - p[0], q[1] - p[1]), (d_[0] - c_[0], d_[1] - c_[1]))) < 0.999:
                return f"mid-span join at ({p[0]:.2f},{p[1]:.2f})"
        return None
    for i_, p in enumerate(vias):      # two vias of one path a short hop apart: their holes would stand closer than the hole spacing
        for q in list(vias[i_ + 1:]) + vv[:len(vv) - len(vias)]:
            if 1e-6 < math.dist(p, q) < VIA_DR + HOLE_CLR + 0.01:
                return f"vias too close at ({(p[0] + q[0]) / 2:.2f},{(p[1] + q[1]) / 2:.2f})"
    why = l5_leg(vias, c) if l5keep is not None else None      # the path's vias together (a three-via row across a leg)
    if why:
        return why
    if c != GNDC:       # a new via whose antipad merges with a neighbour's: no other net's copper may lie over the slot they make
        for i_, p in enumerate(vias):
            for o in [(q[0], q[1], VIA_D / 2, c) for q in vias[i_ + 1:]] + [o_ for o_ in BAR if o_[3] != GNDC and abs(o_[0] - p[0]) < 3.0 and abs(o_[1] - p[1]) < 3.0]:
                L = math.dist(p, o[:2])
                if not (1e-6 < L < VIA_D / 2 + o[2] + 2 * SLOT_CLR + SLOT_WEB):
                    continue
                ux, uy = (o[0] - p[0]) / L, (o[1] - p[1]) / L
                for t_ in range(int(L / 0.1) + 1):
                    for off in (-0.45, -0.3, -0.15, 0.0, 0.15, 0.3, 0.45):
                        x_, y_ = p[0] + ux * t_ * 0.1 - uy * off, p[1] + uy * t_ * 0.1 + ux * off
                        k_ = K(x_, y_)
                        for li in range(len(LAYERS)):
                            if k_ >= 0 and cu[li][k_] not in (0, c, o[3]) and not padf[li][k_]:
                                return f"slot over {name_of.get(cu[li][k_], '?').split('/')[-1]} at ({x_:.2f},{y_:.2f})"
    every = old + list(segs)
    for n_, (li, a, e, w) in enumerate(segs):
        if any(l2 == li and ((same(a, c_) and same(e, d_)) or (same(a, d_) and same(e, c_))) for l2, c_, d_, _ in old + list(segs[:n_])):
            return f"duplicate segment at ({a[0]:.2f},{a[1]:.2f})"
        for l2, c_, d_, w_ in old:
            # lying along a laid track outside a pad or via: an overlay
            if l2 == li and abs(cos((e[0] - a[0], e[1] - a[1]), (d_[0] - c_[0], d_[1] - c_[1]))) > 0.99:
                for t in (0.25, 0.5, 0.75):
                    m = (a[0] + (e[0] - a[0]) * t, a[1] + (e[1] - a[1]) * t)
                    if seg_dist(c_, d_, 0)(m[0], m[1]) < 0.05 and not covered(m, li):
                        return f"overlay at ({m[0]:.2f},{m[1]:.2f})"
        for l2, c_, d_, w_ in old + list(segs[:n_]):
            if l2 == li:
                d1 = (e[0] - a[0], e[1] - a[1])
                d2 = (d_[0] - c_[0], d_[1] - c_[1])
                den = d1[0] * d2[1] - d1[1] * d2[0]
                if abs(den) > 1e-9:
                    t1 = ((c_[0] - a[0]) * d2[1] - (c_[1] - a[1]) * d2[0]) / den
                    t2 = ((c_[0] - a[0]) * d1[1] - (c_[1] - a[1]) * d1[0]) / den
                    x_ = (a[0] + t1 * d1[0], a[1] + t1 * d1[1])
                    if 0.02 < t1 < 0.98 and 0.02 < t2 < 0.98 and not covered(x_, li) and \
                            not any(pd.IsOnLayer(LAYERS[li]) and n_rdist(n_rect(pd), x_[0], x_[1]) <= 0.15 for pd in pads):
                        return f"crossing at ({x_[0]:.2f},{x_[1]:.2f})"
        for p, q in ((a, e), (e, a)):
            if covered(p, li):
                continue
            vs = [(d_[0] - c_[0], d_[1] - c_[1]) if same(p, c_) else (c_[0] - d_[0], c_[1] - d_[1])
                  for l2, c_, d_, _ in every if l2 == li and (same(p, c_) or same(p, d_)) and math.dist(c_, d_) > 1e-4]
            lim = COS135 if len(vs) == 2 else COS90
            if any(cos(vs[i_], vs[j_]) > lim for i_ in range(len(vs)) for j_ in range(i_ + 1, len(vs))):
                return f"corner at ({p[0]:.2f},{p[1]:.2f})"
            bad = end_rule(p, q, li, [s_ for s_ in every if not (s_[0] == li and s_[1] is a and s_[2] is e)])
            if bad:
                return bad
    for li, a, e, w in old:
        for p, q in ((a, e), (e, a)):
            if not covered(p, li):
                bad = end_rule(p, q, li, segs)
                if bad:
                    return bad
    return None


def n_commit(c, segs, vias, thin):
    for x, y in vias:
        add_via(c, x, y)
    for li, a, e, w in [(li_, a_, e_, w_) for li_, p_, q_, x_ in segs for a_, e_, w_ in esc_split(p_, q_, x_)]:
        tr = pcbnew.PCB_TRACK(b)
        tr.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1])))
        tr.SetEnd(pcbnew.VECTOR2I(MM(e[0]), MM(e[1])))
        tr.SetWidth(MM(w))
        tr.SetLayer(LAYERS[li])
        tr.SetNet(b.FindNet(name_of[c]))
        new_items.append(tr)
        paint_track(li, c, a, e, w, GUARDC.get(c, 0.0))
        items[c].append(("trk", li, a, e, w))
    thin_changes.extend(thin)


def n_goal(c, v, ok):
    """Cells of a goal item (a pad, or a pour) and its rectangle; a small pad keeps only the cells the track fits on."""
    it = items[c][v]
    if it[0] == "via":       # the middle of the land, on every layer: any lattice has a point within 0.071 mm of it
        return {(li, k) for li in range(len(LAYERS)) for k, x, y in cells((it[1], it[2], it[1], it[2]), 0.08)
                if math.hypot(x - it[1], y - it[2]) <= 0.08}, (it[1], it[2], 0.05, 0.05)
    if (c, v) not in _ncells:
        cells_ = goal_cells(c, {v})
        if it[0] == "pad":
            # a lattice point lies up to half a cell from its cell's centre: at the pad's rim (a rounded corner) the
            # whole cell must be in the pad, or the track's end is not
            r, hit = n_rect(it[2]), it[2].HitTest
            cells_ = {(li, k) for li, k in cells_ if (lambda x, y: (abs(x - r[0]) < r[2] - 0.3 and abs(y - r[1]) < r[3] - 0.3) or all(
                hit(pcbnew.VECTOR2I(MM(x + dx), MM(y + dy))) for dx in (-R / 2, R / 2) for dy in (-R / 2, R / 2)))(X0 + (k % NX) * R, Y0 + (k // NX) * R)}
        _ncells[(c, v)] = cells_
    cells_ = _ncells[(c, v)]
    if it[0] == "zone":
        bx = it[2].BBox()
        # a track ends in a pour clear of the pour's own tracks, so its end makes no joint with theirs
        return {(li, k) for li, k in cells_ if tk[li][k] != c}, (mm(bx.GetCenter().x), mm(bx.GetCenter().y), mm(bx.GetWidth()) / 2, mm(bx.GetHeight()) / 2)
    r = n_rect(it[2])
    if 4 * r[2] * r[3] < 4.0:
        cells_ = {(li, k) for li, k in cells_ if ok(li, k)}
    return cells_, r


N_LOAD = ("J", "BT", "F", "L")      # reference prefixes whose pads always carry the net's load current
n_trace = []         # the searches of the connection in hand: (found, nodes, closest)
exact = [0, 0, 0]    # paths laid whose end in a pad is on the pad's own lattice / on a line of it / off it (n_exact)
narrows = []


N_SOURCE = {(f_[1], "5") for f_ in T._FACE} | {(u_, "5") for u_ in ("U45", "U46", "U47", "U48")}      # TPS2595 OUT is pin 5
# part values that never carry a net's load current: zener clamps (gate, supervisor supply), and the Schottky clamps on
# the e-fuse outputs (DSK24: only the turn-off pulse of the load's inductance. As load pads they drew a second
# three-via row and a 1.5 mm join each: 3 vias on DEPLOY2, a 1.5 mm loop on L3 at the heater)
N_CLAMP = ("BZT52", "DSK24")
# The output clamps are a class of their own (stage 5 review 2, N1): neither a load nor a tap. The reference layouts
# join them (recipes.efuse clamp=, recipes.efuse_rpw clamp=); a clamp pad that reference copper has not joined is
# joined right after its net's load pieces, before any tap, at CLAMP_W (CLAMP_MIN where that does not fit, never at
# TAP_W) and on a path of CLAMP_LEN at most: the diode's branch inductance adds to its forward drop in the turn-off
# pulse (2.0 to 2.5 nH and about 55 mV on D22 to D24), so a long or thin join is a failure, not a NARROW line.
N_OUT_CLAMP = ("DSK24",)
CLAMP_W, CLAMP_MIN, CLAMP_LEN = 0.6, 0.4, 5.0


def n_is_load(c, ref, p):
    """A load pad is one the net's current flows through: a connector, battery tab, fuse or inductor pad; the OUT pin
    of a load switch (N_SOURCE); a FET or diode pad whose part ties two or more pins to this net (a power package);
    any other pad 0.9 mm and wider (a FET tab, a shunt). A tap carries none: a zener clamp whatever its pad size
    (N_CLAMP: it conducts only in a fault, into a gate resistor), a SOT-23 with one pin on the net (a gate driver's
    source, a pull-down), 0402 / 0603 R and C, IC pins (review M5)."""
    r = n_rect(p)
    pre = ref.rstrip("0123456789")
    if (ref, p.GetNumber()) in N_SOURCE:      # a load switch's OUT pin is where the net's current comes from
        return True
    if p.GetParentFootprint().GetValue().startswith(N_CLAMP):
        return False
    return pre in N_LOAD or 2 * min(r[2], r[3]) >= 0.9 - 1e-9 or \
        (pre in ("Q", "D") and sum(1 for r_, _ in pads_by_net[name_of[c]] if r_ == ref) >= 2)


def n_is_clamp(p):
    return p.GetParentFootprint().GetValue().startswith(N_OUT_CLAMP)


def n_load_piece(c, side):
    """A piece carries load current if it holds a load pad, a pour, or a three-via exit group of a 2 A net."""
    its = [items[c][v] for v in side]
    return any((it[0] == "pad" and n_is_load(c, it[1], it[2])) or it[0] == "zone" for it in its) or \
        any(it[0] == "via" and n_group(c, it[1], it[2]) >= 3 for it in its)


def n_group(c, x, y):
    """Vias of the net within two via pitches of this one, itself included (a three-via group counts 3)."""
    return sum(1 for it in items[c] if it[0] == "via" and math.hypot(it[1] - x, it[2] - y) <= 2.9)


DRAWN_VIAS = {}      # short net name -> its drawn (locked) vias: the escapes of the fan-out and the far ends of the buses
for t_ in TRKS:
    if t_.GetClass() == "PCB_VIA" and t_.IsLocked():
        DRAWN_VIAS[t_.GetNetname().split("/")[-1]] = DRAWN_VIAS.get(t_.GetNetname().split("/")[-1], 0) + 1


def n_had(s_):
    """Vias a bus net held before the signal stages: the drawn ones and the tile stages' (buses.LOCKED_VIAS)."""
    return LOCKED_VIAS.get(s_, 0) + DRAWN_VIAS.get(s_, 0)


def n_viamax(c):
    """The vias a signal net may still take (buses.py; None: no limit). The limit is on the vias the signal stages
    add: the tile stages' vias on a net stand on branches (a pull-up's hop at the SD NAND, an escape pair under the
    MCU) and are counted apart (buses.LOCKED_VIAS, bus_report.py)."""
    s_ = name_of[c].split("/")[-1]
    bus = BUS_OF.get(s_) if N_SIG else None
    return None if bus is None else max(0, BUSES[bus]["vias"] + n_had(s_) - sum(1 for it in items[c] if it[0] == "via"))


def n_attempt(c, st, gc, gz, rects, ok, x, box, max_nodes, ex_rects, mv, plane=None, tees=(), lands=(), maxlen=None, note=None, near=None):
    """One search from one start; what it finds is planned, checked and laid. note(length) names a strap for necks.
    near: (pad rectangle, mm) a plane drop's via may stand from its pad."""
    ban = []
    for _ in range(3):      # a path n_check turns down is searched again with the faulty spot shut
        t0 = time.time()
        path, nodes, closest, fin = n_search(c, st[2:8], gc, gz, rects, ok, box, max_nodes, ex_rects, mv, plane, tees, lands, ban=ban, lcost=n_lcost(x),
                                             maxvia=n_viamax(c))
        why = None
        if path:
            head = st[9] if len(st) > 9 else None
            segs, vias, thin = n_plan(c, path, x, mv, ok, head, fin)
            if plane:
                vias.append((path[-1][1], path[-1][2]))
            if not plane:      # the end made exact where that passes the joint rules too; as searched where not
                s2, v2 = n_exact(c, path, segs, vias, x, ok, fin, mv)
                if n_check(c, s2, v2) is None:
                    segs, vias = s2, v2
            why = n_check(c, segs, vias)
            if why and os.environ.get("MAZE_SEGS"):
                print("      planned:", " ".join(f"L{sg[0]}({sg[1][0]:.2f},{sg[1][1]:.2f})-({sg[2][0]:.2f},{sg[2][1]:.2f})" for sg in segs), "vias", vias)
            length = sum(math.dist(sg[1], sg[2]) for sg in segs)
            if why is None and maxlen is not None and length > maxlen:
                why = f"{length:.1f} mm, over the {maxlen:.1f} mm this join may run"
            if why is None and near is not None and n_rdist(near[0], path[-1][1], path[-1][2]) > near[1] + 1e-6:
                why = f"via {n_rdist(near[0], path[-1][1], path[-1][2]):.2f} mm from its pad, over {near[1]:.1f} mm"
            if why is None:
                ph = n_end_phase(c, segs)
                if ph is not None:
                    exact[0 if max(ph[:2]) < 2e-3 else 1 if ph[0] < 2e-3 else 2] += 1
                    if N_LOG and ph[0] >= 2e-3:
                        print(f"    end at {ph[2]} {ph[0]:.3f} mm across, {ph[1]:.3f} mm along off the pad's lattice")
                n_commit(c, segs, vias, thin)
                short = name_of[c].split("/")[-1]
                necks.extend(f"{short} {t}" for t in ([st[10]] if head else []) + ([fin[2]] if fin and fin[0] == "land" else []) + ([note(length)] if note else []))
        n_trace.append((bool(path), nodes, closest, why))
        if N_LOG:
            print(f"    {st[8]} ({st[2]:.2f},{st[3]:.2f}) w{x:.1f}{' to plane' if plane else ''}: {abs(nodes)} nodes, {time.time() - t0:.1f} s, "
                  + ((("no path" if nodes >= 0 else "over budget") + ", closest L%d (%.2f,%.2f)" % (closest[1] + 1, closest[2], closest[3])) if not path else why or f"laid {len(segs)} segments, {len(vias)} vias"))
        at = re.search(r"at \(([-\d.]+),([-\d.]+)\)", why or "")
        if not at:
            break
        ban.append((float(at.group(1)), float(at.group(2))))
    return bool(path) and why is None


def n_box(st, rects, m=4.0):
    xs_ = [st[2]] + [r[0] - r[2] for r in rects] + [r[0] + r[2] for r in rects]
    ys_ = [st[3]] + [r[1] - r[3] for r in rects] + [r[1] + r[3] for r in rects]
    return (int((min(xs_) - m - st[2]) / G), int((min(ys_) - m - st[3]) / G), int((max(xs_) + m - st[2]) / G) + 1, int((max(ys_) + m - st[3]) / G) + 1)


def n_pad_margin(c, p, r, x):
    """Where a path enters a pad it may cross the margin of the tracks already on that pad: the rectangle it may do so in."""
    wt = n_attached(c, 0, 0, p)
    return [(r[0], r[1], r[2] + wt / 2 + x / 2 + 0.2, r[3] + wt / 2 + x / 2 + 0.2)] if wt else []


def n_in(rs, x, y):
    return any(abs(x - r[0]) <= r[2] and abs(y - r[1]) <= r[3] for r in rs)


def n_axis(p):
    """A pad's long axis: (the two senses as DIRS indices, half length, rect)."""
    r = n_rect(p)
    return ((0, 4), r[2], r) if r[2] >= r[3] else ((2, 6), r[3], r)


def n_neck_starts(c, ref, p, w, okw, rects):
    """Starts for a load connection at a pad narrower than the net: a straight neck at the pad's width along its long
    axis, as short as lets the full width start (never over 2.0 mm past the pad), then the full width from its end."""
    out = []
    if len(pad_layers(p)) != 1:
        return out
    li = pad_layers(p)[0]
    senses, half, r = n_axis(p)
    pos = (mm(p.GetPosition().x), mm(p.GetPosition().y))
    for nw in widths(p, w):
        okn = n_okmap(c, nw)
        mg = n_pad_margin(c, p, r, nw)
        for d in senses:
            nxt = 0.0
            for s_ in range(1, int((half + 2.0) / G) + 2):
                x, y = pos[0] + s_ * G * DIRS[d][0], pos[1] + s_ * G * DIRS[d][1]
                k = K(x, y)
                past = max(abs(x - r[0]) - r[2], abs(y - r[1]) - r[3])
                if k < 0 or past > 2.0 + 1e-9:
                    break
                v = okn(li, k)
                if v == 0 or (v == 2 and past > 0 and not n_in(mg, x, y)):
                    break
                if past >= 0.1 - 1e-9 and okw(li, k) and past >= nxt - 1e-9:      # the shortest, then 0.5 mm steps: a pocket may not let the full width out
                    out.append((min(n_rdist(g, x, y) for g in rects) + (100.0 if nxt else 0.0), 2, x, y, (li,), d, 0, w / 2 + 0.5, "neck",
                                (li, pos, (x, y), nw), f"{ref}.{p.GetNumber()} neck {past:.2f} mm at {nw:.1f}"))
                    nxt = past + 0.5
        if out:
            break
    return out


def n_load_goals(c, side, w, okw):
    """What a load connection may end on: a load pad where the full width fits, a landing before a narrower load pad,
    a pour, or a T on a trunk track of the full width."""
    out = []
    for v in side:
        it = items[c][v]
        if it[0] == "zone":
            cells_, r = n_goal(c, v, okw)
            if cells_:
                out.append(dict(kind="zone", rect=r, cells=cells_))
        elif it[0] == "pad" and n_is_load(c, it[1], it[2]):
            p = it[2]
            cells_, r = n_goal(c, v, okw)
            if cells_:
                out.append(dict(kind="pad", rect=r, cells=cells_, pad=p))
            if widths(p, w)[0] < w - 1e-9 and len(pad_layers(p)) == 1:
                li, nw = pad_layers(p)[0], widths(p, w)[0]
                okn = n_okmap(c, nw)
                senses, half, _ = n_axis(p)
                mg = n_pad_margin(c, p, r, w)
                for sense in senses:
                    d = (sense + 4) % 8          # the path arrives heading for the pad
                    ux, uy = DIRS[sense]
                    lo, hi = half + 0.1, half + 2.0
                    xa, xb = sorted((r[0] + ux * lo, r[0] + ux * hi))
                    ya, yb = sorted((r[1] + uy * lo, r[1] + uy * hi))

                    def neck(x, y, p=p, li=li, d=d, okn=okn, r=r, nw=nw, ref=it[1], mg=mg):
                        """The neck from a landing at (x, y) into the pad: (segment, text, length past the pad) or None."""
                        past = max(abs(x - r[0]) - r[2], abs(y - r[1]) - r[3])
                        q = None
                        for s_ in range(0, 26):
                            px, py = x + s_ * G * DIRS[d][0], y + s_ * G * DIRS[d][1]
                            inside = p.HitTest(pcbnew.VECTOR2I(MM(px), MM(py)))
                            v = okn(li, K(px, py))
                            if v == 0 or (v == 2 and not inside and not n_in(mg, px, py)):
                                return None
                            if inside:
                                if q is not None:
                                    return ((li, (x, y), (px, py), nw), f"{ref}.{p.GetNumber()} neck {past:.2f} mm at {nw:.1f}", past)
                                q = (px, py)
                        return None
                    out.append(dict(kind="land", rect=r, li=li, d=d, margin=mg, x0=xa - (0.05 + 1e-6) * abs(uy), x1=xb + (0.05 + 1e-6) * abs(uy),
                                    y0=ya - (0.05 + 1e-6) * abs(ux), y1=yb + (0.05 + 1e-6) * abs(ux), neck=neck))
        elif it[0] == "trk" and it[4] >= w - 1e-9:
            li, a, e, wt = it[1], it[2], it[3], it[4]
            L = math.dist(a, e)
            ang = math.atan2(e[1] - a[1], e[0] - a[0]) / (math.pi / 4) if L > 1e-6 else 0.5
            m = max(wt, w / 2) + 0.1
            if abs(ang - round(ang)) > 0.01 or L < 2 * m:
                continue

            def clear(q, li=li, it=it):
                """No T on a via, a pad, or another track's end."""
                v = pcbnew.VECTOR2I(MM(q[0]), MM(q[1]))
                return not any((o2[0] == "via" and math.hypot(o2[1] - q[0], o2[2] - q[1]) < 0.3 + w / 2) or
                               (o2[0] == "pad" and o2[2].IsOnLayer(LAYERS[li]) and o2[2].HitTest(v)) or
                               (o2[0] == "trk" and o2 is not it and o2[1] == li and min(math.dist(q, o2[2]), math.dist(q, o2[3])) < max(o2[4], w) / 2 + 0.1)
                               for o2 in items[c])
            out.append(dict(kind="tee", rect=((a[0] + e[0]) / 2, (a[1] + e[1]) / 2, abs(e[0] - a[0]) / 2, abs(e[1] - a[1]) / 2), li=li, a=a, e=e, L=L,
                            u=((e[0] - a[0]) / L, (e[1] - a[1]) / L), m=m, perp=(round(ang) + 2) % 4, reach=wt / 2 + w / 2 + 0.25, clear=clear))
    return out


def n_load_starts(c, side, w, okw, rects, mv):
    """Where a load connection may start: a load pad that takes the full width, a neck out of a narrower one, a via the
    trunk reaches or one of a three-via group, an end or a T of a full-width track."""
    its = [items[c][v] for v in side]
    pads = {id(it[2]): it[1] for it in its if it[0] == "pad"}
    raw = []
    lp = [n_rect(it[2])[:2] for it in its if it[0] == "pad" and n_is_load(c, it[1], it[2])]
    vs = [(it[1], it[2]) for it in its if it[0] == "via"]
    for a in n_anchors(c, side, w):
        if a["kind"] == "via":
            if a.get("grp") and lp:
                # a three-via row is left at the end away from where the current enters it, so the three share it (review m2)
                row = [v for v in vs if math.hypot(v[0] - a["x"], v[1] - a["y"]) <= 2.9]
                src = min(lp, key=lambda q: min(math.dist(q, v) for v in row))
                ent = min(row, key=lambda v: math.dist(v, src))
                raw.append(dict(a, late=math.dist((a["x"], a["y"]), ent) < max(math.dist(v, ent) for v in row) - 1e-6))
            elif a["wt"] >= w - 1e-9 or a.get("grp"):
                raw.append(a)
        elif a["kind"] == "pad":
            if n_is_load(c, pads[id(a["pad"])], a["pad"]) and a["top"] >= w - 1e-9:
                raw.append(a)
        elif a["wt"] >= w - 1e-9:
            raw.append(a)
    out = n_starts(c, raw, w, rects, mv)
    for it in its:
        if it[0] == "pad" and n_is_load(c, it[1], it[2]) and widths(it[2], w)[0] < w - 1e-9:
            out += n_neck_starts(c, it[1], it[2], w, okw, rects)
        elif it[0] == "zone":
            # a pour is left from a spot inside it where the full width clears the neighbours, the nearest to the goal
            lands = zone_land.get(id(it[2]), ())
            spots = [(min(n_rdist(g, X0 + (k % NX) * R, Y0 + (k // NX) * R) for g in rects), li, k) for li, k in zone_cells[id(it[2])]
                     if okw(li, k) == 1 and
                     (not lands or any(x0 <= X0 + (k % NX) * R <= x1 and y0 <= Y0 + (k // NX) * R <= y1 for x0, y0, x1, y1 in lands))]
            took = []
            for dist, li, k in sorted(spots):      # up to three: 2 mm apart, one per way out of the pour; in a named land 0.3 mm apart
                q = (X0 + (k % NX) * R, Y0 + (k // NX) * R)
                if len(took) < 3 and all(math.dist(q, t_) >= (0.3 if lands else 2.0) for t_ in took):
                    took.append(q)
                    out.append((dist, 1, q[0], q[1], (li,), 8, 0, 0.8, "pour"))
    return sorted(out, key=lambda st: st[:2])


def n_strap(c, sides, w):
    """Two load pads within 2.0 mm of each other, one of them narrower than the net (neighbouring pins of a part, the
    two faces of a card-edge finger): joined at the pad's width, each pad's share of the strap within the 2.0 mm a neck
    may run."""
    pairs = []
    for u in sides[0]:
        for v in sides[1]:
            a, e = items[c][u], items[c][v]
            if a[0] == "pad" and e[0] == "pad" and n_is_load(c, a[1], a[2]) and n_is_load(c, e[1], e[2]):
                x = min(widths(a[2], w)[0], widths(e[2], w)[0])
                dist = n_rdist(n_rect(e[2]), mm(a[2].GetPosition().x), mm(a[2].GetPosition().y))
                if x < w - 1e-9 and dist <= 2.0:
                    pairs.append((dist, u, v, x))
    for dist, u, v, x in sorted(pairs)[:NCAND]:
        a, e = items[c][u], items[c][v]
        ok = n_okmap(c, x)
        cells_, r = n_goal(c, v, ok)
        raw = [q for q in n_anchors(c, {u}, w) if q["kind"] == "pad"]
        for st in n_starts(c, raw, x, [r]):
            if cells_ and n_attempt(c, st, cells_, set(), [r], ok, x, n_box(st, [r], 2.5), 20000, n_pad_margin(c, e[2], r, x), False, maxlen=4.0,
                                    note=lambda L, a=a, e=e, x=x: f"{a[1]}.{a[2].GetNumber()}-{e[1]}.{e[2].GetNumber()} strap {L:.2f} mm at {x:.1f}"):
                return True
    return False


def n_connect_load(c, i, tree, w):
    """Join the load piece that holds pad item i to tree at the net's full width: a short strap between neighbouring
    narrow pads, else from the piece toward the tree, then the reverse."""
    short = name_of[c].split("/")[-1]
    sides = (tree_of(c, i), tree)
    del n_trace[:]
    if N_LOG:
        p = items[c][i][2]
        print(f"  load {items[c][i][1]}.{p.GetNumber()} ({len(sides[0])} items) to tree ({len(tree)} items) at {w:.1f} mm")
    if n_strap(c, sides, w) or n_strap(c, sides[::-1], w):
        return True
    del n_trace[:]
    okw = n_okmap(c, w)
    mv = short in MULTI_VIA and w >= 1.0
    for src, dst in ((0, 1), (1, 0)):
        goals = n_load_goals(c, sides[dst], w, okw)
        if not goals:
            continue
        for st in n_load_starts(c, sides[src], w, okw, [g_["rect"] for g_ in goals], mv)[:NCAND]:
            near = sorted(goals, key=lambda g_: n_rdist(g_["rect"], st[2], st[3]))[:4]
            gc = set().union(*(g_["cells"] for g_ in near if g_["kind"] == "pad"))
            gz = set().union(*(g_["cells"] for g_ in near if g_["kind"] == "zone"))
            rects = [g_["rect"] for g_ in near]
            ex = [m_ for g_ in near if g_["kind"] == "pad" for m_ in n_pad_margin(c, g_["pad"], g_["rect"], w)] + \
                 [m_ for g_ in near if g_["kind"] == "land" for m_ in g_["margin"]]
            if n_attempt(c, st, gc, gz, rects, okw, w, n_box(st, rects, N_WINDOW.get(short, 8.0)), int(N_NODES * (1 + (st[0] % 100.0) / 5.0)), ex, mv,
                         tees=[g_ for g_ in near if g_["kind"] == "tee"], lands=[g_ for g_ in near if g_["kind"] == "land"]):
                return True
            if n_trace[-1][2][0] < 0.3:
                break          # it stood at the goal and could not end there: another start changes nothing
    return n_escape(c, sides, w, okw, mv, n_reason(w))


def n_escape(c, sides, w, okw, mv, why):
    """A narrow load pad the full width cannot reach or leave along its axis (power FET pins boxed in by their own
    package): the shortest way out at the pad's width to where the full width fits, then the full width. Listed as
    NARROW with the length that stays narrow."""
    short = name_of[c].split("/")[-1]
    for src, dst in ((0, 1), (1, 0)):
        goals = n_load_goals(c, sides[dst], w, okw)
        if not goals:
            continue
        cand = [(min(n_rdist(g_["rect"], *n_rect(it[2])[:2]) for g_ in goals), v) for v in sides[src] for it in [items[c][v]]
                if it[0] == "pad" and n_is_load(c, it[1], it[2]) and [x for x in widths(it[2], w) if x < w - 1e-9] and len(pad_layers(it[2])) == 1]
        for _, v in sorted(cand)[:NCAND]:
            ref, p = items[c][v][1], items[c][v][2]
            for nw in [x for x in widths(p, w) if x < w - 1e-9]:
                okn = n_okmap(c, nw)
                st = n_starts(c, [a for a in n_anchors(c, {v}, w) if a["kind"] == "pad"], nw, [g_["rect"] for g_ in goals])[0]
                banned = []
                for _ in range(3):
                    S = int(3.0 / G)
                    out, _, _, _ = n_search(c, st[2:8], set(), set(), [], okn, (-S, -S, S, S), 40000, [], False, vias=False,
                                            stop=lambda li, x, y, k: okw(li, k) == 1 and not p.HitTest(pcbnew.VECTOR2I(MM(x), MM(y)))
                                            and all(math.hypot(x - q[0], y - q[1]) > 1.0 for q in banned))
                    if not out:
                        break
                    end = out[-1]
                    banned.append(end[1:])
                    d = DIRS.index((round((end[1] - out[-2][1]) / G), round((end[2] - out[-2][2]) / G)))
                    sa, _, _ = n_plan(c, out, nw, False, okn)
                    st2 = (0.0, 2, end[1], end[2], (end[0],), d, 0, w / 2 + 0.5, "escape")
                    near = sorted(goals, key=lambda g_: n_rdist(g_["rect"], end[1], end[2]))[:4]
                    rects = [g_["rect"] for g_ in near]
                    ex = [m_ for g_ in near if g_["kind"] == "pad" for m_ in n_pad_margin(c, g_["pad"], g_["rect"], w)] + \
                         [m_ for g_ in near if g_["kind"] == "land" for m_ in g_["margin"]]
                    path, nodes, closest, fin = n_search(c, st2[2:8], set().union(*(g_["cells"] for g_ in near if g_["kind"] == "pad")),
                                                         set().union(*(g_["cells"] for g_ in near if g_["kind"] == "zone")), rects, okw, n_box(st2, rects, 8.0),
                                                         int(N_NODES * (1 + min(n_rdist(r, end[1], end[2]) for r in rects) / 5.0)), ex, mv,
                                                         tees=[g_ for g_ in near if g_["kind"] == "tee"], lands=[g_ for g_ in near if g_["kind"] == "land"], lcost=n_lcost(w))
                    bad = "no path"
                    if path:
                        sb, vb, thin = n_plan(c, path, w, mv, okw, None, fin)
                        s2, v2 = n_exact(c, path, sb, vb, w, okw, fin, mv)
                        if n_check(c, sa + s2, v2) is None:
                            sb, vb = s2, v2
                        bad = n_check(c, sa + sb, vb)
                        if bad is None:
                            n_commit(c, sa + sb, vb, thin)
                            if fin and fin[0] == "land":
                                necks.append(f"{short} {fin[2]}")
                            narrows.append(f"{short} {ref}.{p.GetNumber()} {nw:.1f} mm for {sum(math.dist(g_[1], g_[2]) for g_ in sa):.2f} mm then {w:.1f} mm, {why}")
                    if N_LOG:
                        print(f"    escape {ref}.{p.GetNumber()} to ({end[1]:.2f},{end[2]:.2f}) at {nw:.1f}, then w{w:.1f}: {bad or 'laid'}")
                    if path and bad is None:
                        return True
    return False


def n_reason(w):
    """Why the full width did not get through, from the searches just made."""
    tried = [t for t in n_trace if not t[0] and t[2][0] < 1e8]
    if n_trace and all(not t[0] and t[2][0] >= 1e8 for t in n_trace):
        return f"a {w:.1f} mm track clears the neighbours at none of the starts"
    if not n_trace:
        return f"nothing on either piece starts or ends a {w:.1f} mm track"
    if not tried:
        return "every path found broke a joint rule: " + "; ".join(sorted({t[3] for t in n_trace if t[3]}))
    t = min(tried, key=lambda t_: t_[2][0])
    return (f"{len(tried)} searches at {w:.1f} mm, " + ("window searched out" if all(t_[1] >= 0 for t_ in tried) else "budget spent")
            + f", nearest approach L{t[2][1] + 1} ({t[2][2]:.2f},{t[2][3]:.2f}), {t[2][0] / N_HW:.1f} mm short")


def n_route_group(n, c, w, idxs, phase):
    """A net stage's order: the load pieces first, nearest first from the biggest load pad, so the trunk stands before
    any tap; then the taps. A plane net (feeds) has no trunk: its pads drop to the pour."""
    global done
    if len(idxs) < 2 and n not in PLANES:
        return
    plane = n in PLANES
    sig = N_SIG and not plane      # a signal: no load pieces, every pad a tap
    area = {i: items[c][i][2].GetBoundingBox().GetArea() for i in idxs}
    load = set() if plane or sig else {i for i in idxs if n_load_piece(c, tree_of(c, i))}
    first = sorted(idxs, key=lambda i: (i not in load or not n_is_load(c, items[c][i][1], items[c][i][2]), -area[i]))[0]
    root = first
    if plane:
        vias = [i for i, it in enumerate(items[c]) if it[0] == "via" and on_plane(n, it[1], it[2])]
        root = vias[0] if vias else root

    def far(i):
        return math.dist((mm(items[c][i][2].GetPosition().x), mm(items[c][i][2].GetPosition().y)),
                         (mm(items[c][first][2].GetPosition().x), mm(items[c][first][2].GetPosition().y)))
    hint = N_ROOT.get(n.split("/")[-1])
    if hint:
        first = root = next(i for i in idxs if f"{items[c][i][1]}.{items[c][i][2].GetNumber()}" == hint)
    if sig:      # a signal's tree grows from its middle pad (the least total distance to the others), nearest piece first
        ctr = {i: (mm(items[c][i][2].GetPosition().x), mm(items[c][i][2].GetPosition().y)) for i in idxs}
        first = root = min(idxs, key=lambda i: (round(sum(math.dist(ctr[i], q) for q in ctr.values()), 3), i))
        hint = True

    def to_tree(i, tree):
        """Distance from pad i to the nearest pad, via or track of the tree."""
        q = (mm(items[c][i][2].GetPosition().x), mm(items[c][i][2].GetPosition().y))
        return min((n_rdist(n_rect(it[2]), *q) if it[0] == "pad" else math.dist(q, (it[1], it[2])) if it[0] == "via"
                    else seg_dist(it[2], it[3], 0)(*q) if it[0] == "trk" else 1e9) for it in (items[c][v] for v in tree))
    # an output clamp that reference copper has not joined to a load piece: with the load phase, after the load pieces
    clamp = set() if plane else {i for i in idxs if i not in load and n_is_clamp(items[c][i][2])}
    order = [i for i in sorted(idxs, key=lambda i: (i not in load, far(i))) if plane or (i in load or i in clamp) == (phase == "load")]
    if plane and phase == "load":
        return
    while order:
        tree = tree_of(c, root)
        order = [i for i in order if i not in tree]
        if not order:
            break
        # a rooted net grows like a spanning tree: the load piece nearest the tree next (review M4)
        i = min(order, key=lambda i: (i not in load, to_tree(i, tree))) if hint else order[0]
        order.remove(i)
        # a load piece goes by a load pad of its own in the lists, not by a clamp or a capacitor that hangs on it
        j = i
        if i in load and not n_is_load(c, items[c][i][1], items[c][i][2]):
            pads_ = [v for v in sorted(tree_of(c, i)) if items[c][v][0] == "pad"]
            j = next((v for v in pads_ if n_is_load(c, items[c][v][1], items[c][v][2])),
                     next((v for v in pads_ if items[c][v][1][0] == "U"), i))
        name = f"{n.split('/')[-1]} {items[c][j][1]}.{items[c][j][2].GetNumber()}"
        if i in load and n_connect_load(c, i, tree, w):
            done += 1
            continue
        why = n_reason(w) if i in load else None
        if i in clamp:
            if N_LOG:
                print(f"  clamp {name}: at {CLAMP_W:.1f} mm ({CLAMP_MIN:.1f} at least), {CLAMP_LEN:.1f} mm at most")
            if n_connect(c, i, tree, CLAMP_W, floor=CLAMP_MIN, maxlen=CLAMP_LEN):
                done += 1
            else:
                failed.append(name + " (output clamp: no join of 0.4 mm or wider within 5 mm)")
            continue
        x = n_connect(c, i, tree, w if (i in load or plane) else min(w, TAP_W))
        if x:
            done += 1
            if why and x < w - 1e-9:
                narrows.append(f"{name} {x:.1f} mm, {why}")
        else:
            failed.append(name)


def n_connect(c, i, tree, w, floor=0.0, maxlen=None):
    """Join the piece that holds pad item i to tree, at the widest width the two pieces' ends take (a tap, or a load
    connection the full width could not make). Returns the width laid, or False. floor, maxlen: an output clamp's
    join, no thinner and no longer than these."""
    n = name_of[c]
    short = n.split("/")[-1]
    sides = (tree, tree_of(c, i))
    raw = [n_anchors(c, s_, w) for s_ in sides]
    # in an escape stage a via is an end as good as a pad: the buses are joined from escape via to landing via
    goals = [[v for v in s_ if items[c][v][0] in ("pad", "zone") or (ESC_AREA is not None and items[c][v][0] == "via")] for s_ in sides]

    def gtop(v):
        return widths(items[c][v][2], w)[0] if items[c][v][0] == "pad" else w

    def natural(src, dst):
        return min(max((a["top"] for a in raw[src]), default=0.0), max((gtop(v) for v in goals[dst]), default=0.0))
    wn = max(natural(0, 1), natural(1, 0))
    if N_LOG:
        p = items[c][i][2]
        print(f"  connect {items[c][i][1]}.{p.GetNumber()} ({len(sides[1])} items) to tree ({len(tree)} items) at {wn:.1f} mm")
    if wn <= 0:
        return False

    if n in PLANES:
        # a plane net's piece first tries the short drop to its pour from its own pads, vias and track ends
        for a in [a_ for a_ in raw[1] if a_["kind"] != "tee"][:NCAND]:
            x = min(w, a["top"])
            st = n_starts(c, [a], x, [(a["x"], a["y"], 0.0, 0.0)])[0]
            S = int(3.0 / G)
            if n_attempt(c, st, set(), set(), [], n_okmap(c, x), x, (-S, -S, S, S), 40000, [], False, plane=n):
                return x
    # the widest width first; then the widths the smaller pads of the two pieces take, and the fine-pitch steps
    # (widths()) below a small pad's own; never 0.2 mm unless that is all the ends take
    tops = {a["top"] for r_ in raw for a in r_} | {gtop(v) for g_ in goals for v in g_}
    for x in [wn] + sorted({t for t in tops | {0.4, 0.3} if 0.3 - 1e-9 <= t < wn - 1e-9 and (t in tops or wn < 0.9)}, reverse=True) + \
            ([0.2] if 0.2 + 1e-9 < wn <= TAP_W + 1e-9 else []) + ([x_ for x_ in (TAP_W, 0.2) if x_ < wn - 1e-9] if n in PLANES else []):
        if x < floor - 1e-9:
            continue
        ok = n_okmap(c, x)
        mv = short in MULTI_VIA and x >= 1.0
        for src, dst in ((0, 1), (1, 0)):
            gl = [(v,) + n_goal(c, v, ok) for v in goals[dst] if gtop(v) >= x - 1e-9]
            gl = [g_ for g_ in gl if g_[1]]
            if not gl:
                continue
            for st in n_starts(c, raw[src], x, [g_[2] for g_ in gl], mv)[:NCAND]:
                near = sorted(gl, key=lambda g_: n_rdist(g_[2], st[2], st[3]))[:3]
                gc = set().union(*(g_[1] for g_ in near if items[c][g_[0]][0] in ("pad", "via")))
                gz = set().union(*(g_[1] for g_ in near if items[c][g_[0]][0] == "zone"))
                rects = [g_[2] for g_ in near]
                ex = [m_ for v, _, r in near if items[c][v][0] == "pad" for m_ in n_pad_margin(c, items[c][v][2], r, x)]
                if n_attempt(c, st, gc, gz, rects, ok, x, n_box(st, rects, N_WINDOW.get(short, N_SIG_WINDOW) if N_SIG else 4.0),
                             int(N_NODES * (1 + st[0] / 5.0)), ex, mv, maxlen=maxlen):
                    return x
    return False




def n_gnd_drops():
    """The GND pads no ground copper reaches (KiCad's connectivity: a pad whose cluster holds no zone) drop to the
    planes: a stub at the table width from the pad's centre to the nearest spot a via fits, within N_DROP_NEAR of the
    pad; a second via for an IC's ground pin and for a hot-loop capacitor (the tile stages' rule), where one fits.
    Pads at one spot (the two rows of the USB-C connector) are one pad. A card-edge finger is left at its inboard end:
    the board edge shuts the other, the neighbouring fingers its sides."""
    global done
    c, x = GNDC, STAGE_NETS[STAGE]["GND"]
    conn = b.GetConnectivity()
    hot_ = {ref for t_ in T.TILES for ref, _, opt in t_["steps"] if opt.get("gnd") and any(k_ in opt.get("rule", "").lower() for k_ in HOT)}
    S = int(3.0 / G)
    seen = set()
    open_ = set()
    for ref, p in pads_by_net.get("GND", ()):
        if p.GetDrillSize().x == 0 and len(pad_layers(p)) == 1 and not any(o_.GetClass() == "ZONE" for o_ in conn.GetConnectedItems(p)):
            open_.add(id(p))
    # ground copper a pad may be joined to: every via and through-hole pad, every pad the ground copper reaches
    grounded = {i for i, it in enumerate(items[c]) if it[0] == "via" or (it[0] == "pad" and id(it[2]) not in open_)}
    late = {}         # pads with no via spot: tried again after the others, while ground copper to join keeps coming (pad -> what stood at its last try)
    todo = list(pads_by_net.get("GND", ()))
    for ref, p in todo:
        key = (tuple(pad_layers(p)), p.GetPosition().x, p.GetPosition().y)
        if p.GetDrillSize().x > 0 or len(pad_layers(p)) != 1 or (key in seen and id(p) not in late) or id(p) not in open_:
            continue
        seen.add(key)
        idx = next(i for i, it in enumerate(items[c]) if it[0] == "pad" and it[2] is p)
        r = n_rect(p)
        mark_ = len(items[c])
        got = 0
        why = ""

        def stub(xw, limit):
            st = n_starts(c, [a_ for a_ in n_anchors(c, {idx}, xw) if a_["kind"] == "pad"], xw, [(r[0], r[1], 0.0, 0.0)])
            return bool(st) and n_attempt(c, st[0], set(), set(), [], n_okmap(c, xw), xw, (-S, -S, S, S), 40000, [], False, plane="GND", near=(r, limit))

        def join(reach):
            """A track on the pad's layer to ground copper that stands within reach: the text of the JOIN line, or ''."""
            near_ = [v for v in sorted(grounded) if (n_rdist(r, *n_rect(items[c][v][2])[:2]) if items[c][v][0] == "pad" else n_rdist(r, items[c][v][1], items[c][v][2])) <= reach]
            for xw in (TAP_W, 0.2):
                ok = n_okmap(c, xw)
                gl = [(v,) + n_goal(c, v, ok) for v in near_ if items[c][v][0] == "pad" and pad_layers(items[c][v][2]) == pad_layers(p)]
                gc = set().union(*[g_[1] for g_ in gl]) | {q for v in near_ if items[c][v][0] == "via" for q in goal_cells(c, {v}) if q[0] == pad_layers(p)[0]}
                rects = [g_[2] for g_ in gl] + [(items[c][v][1], items[c][v][2], 0.0, 0.0) for v in near_ if items[c][v][0] == "via"]
                st = n_starts(c, [a_ for a_ in n_anchors(c, {idx}, xw) if a_["kind"] == "pad"], xw, rects) if rects else []
                if st and n_attempt(c, st[0], gc, set(), rects, ok, xw, n_box(st[0], rects, 2.0), 60000, [], False, maxlen=reach + 2.0):
                    return f"JOIN GND {ref}.{p.GetNumber()} to ground copper on its layer at {xw:.2f} mm, {sum(math.dist(it[2], it[3]) for it in items[c][mark_:] if it[0] == 'trk'):.2f} mm of track (no via spot within {N_DROP_NEAR:.1f} mm)"
            return ""
        for _ in range(2 if (ref in hot_ or ref.startswith("U")) else 1):
            if N_LOG:
                print(f"  drop GND {ref}.{p.GetNumber()} ({'second via' if got else 'first via'})")
            # the table width; at a fine-pitch pin or a finger the widths that clear its neighbours
            xw = next((x_ for x_ in (x, TAP_W, 0.2) if x_ <= x + 1e-9 and stub(x_, N_DROP_NEAR)), None)
            if xw is None:
                break
            got += 1
            gnd_drops[2][xw] = gnd_drops[2].get(xw, 0) + 1
        if not got and id(p) not in late:      # the others first: one of them may be ground copper to join
            late[id(p)] = -1
            todo.append((ref, p))
            continue
        if not got:
            # no via spot that near. In order: a strap to grounded copper beside the pad (a neighbouring pin that has its
            # via), listed as JOIN; the nearest via spot within DROP_LEN of the pad, listed as LONG; a longer join
            why = join(N_DROP_NEAR)
            if not why:
                xw = next((x_ for x_ in (TAP_W, 0.2) if stub(x_, DROP_LEN)), None)
                if xw is not None:
                    v_ = next(it for it in reversed(items[c]) if it[0] == "via")
                    why = f"LONG GND {ref}.{p.GetNumber()} via {n_rdist(r, v_[1], v_[2]):.2f} mm from its pad at {xw:.2f} mm (no spot within {N_DROP_NEAR:.1f} mm)"
            why = why or join(N_GND_JOIN)
            if not why and late[id(p)] != len(grounded):      # again while ground copper keeps coming
                late[id(p)] = len(grounded)
                todo.append((ref, p))
                continue
        if got or why:
            done += 1
            gnd_drops[0] += 1
            gnd_drops[1] += max(0, got - 1)
            grounded.add(idx)
            if why:
                gnd_notes.append(why)
        else:
            key = f"{ref}.{p.GetNumber()}"
            gnd_open[key] = gnd_open.get(key, 0) + 1
            if gnd_open[key] > N_GND_OPEN.get(key, 0):
                failed.append(f"GND {key} (plane drop: no via spot within {DROP_LEN:.1f} mm, no ground copper to join within {N_GND_JOIN:.1f} mm)")
            else:
                gnd_notes.append(f"OPEN GND {key} at ({r[0]:.2f},{r[1]:.2f}): no via spot within {DROP_LEN:.1f} mm, no ground copper to join (known, N_GND_OPEN)")


N_GND_JOIN = 3.0
# GND pads the pre-pass is known to leave open on this placement (pad -> how many of that name), each closed in by
# locked copper. Six F.Cu card-edge fingers: the outputs stage's VSOLAR trunk (1.5 mm, 0.45 mm from the finger's
# inboard end) or the neighbouring finger's VSOLAR / Fn_PWR track and via (0.5 mm away) stand where the finger's via
# would; the finger's B.Cu twin is on the ground pour. One more than listed fails the stage. (U1.12, the watchdog
# comparator's ground pin, was on this list until the tile was drawn: it has its via in recipes.watchdog_tlv1704.)
N_GND_OPEN = {"J40.3": 2, "J41.3": 1, "J42.3": 1, "J43.3": 2}
gnd_open = {}
gnd_notes = []
gnd_drops = [0, 0, {}]


def n_fuse_bodies():
    """Shut the strip between the two pads of every fuse, on the fuse's layer, to tracks and vias of every net."""
    for f in FPS:
        ref = f.GetReference()
        if not (ref[0] == "F" and ref[1:].isdigit()) or len(f.Pads()) != 2 or f.GetLayer() not in LAYERS:
            continue
        bx = [p.GetBoundingBox() for p in f.Pads()]
        x0, x1 = sorted((min(q.GetRight() for q in bx), max(q.GetLeft() for q in bx)))
        y0, y1 = max(q.GetTop() for q in bx), min(q.GetBottom() for q in bx)
        if min(q.GetBottom() for q in bx) < max(q.GetTop() for q in bx):          # pads one above the other
            y0, y1 = sorted((min(q.GetBottom() for q in bx), max(q.GetTop() for q in bx)))
            x0, x1 = max(q.GetLeft() for q in bx), min(q.GetRight() for q in bx)
        o = cl[LAYERS.index(f.GetLayer())]
        for k, _, _ in cells((mm(x0), mm(y0), mm(x1), mm(y1)), 0.1):
            o[k] = -1


def n_vips():
    """Set this stage's vias in pads (N_VIP) and join each row on B.Cu."""
    for name, count in N_VIP.get(STAGE, {}).items():
        ref, num = name.split(".")
        p = next(q for q in b.FindFootprintByReference(ref).Pads() if q.GetNumber() == num)
        c = ncode(p.GetNetname())
        senses, _, r = n_axis(p)
        ux, uy = DIRS[senses[0]]
        row = [(round(r[0] + ux * VIP_PITCH * (k - (count - 1) / 2), 4), round(r[1] + uy * VIP_PITCH * (k - (count - 1) / 2), 4)) for k in range(count)]
        n_commit(c, [(2, a, e, VIA_D) for a, e in zip(row, row[1:])], row, [])


def n_link_rows():
    """A three-via row that reference copper left for a 2 A net (the e-fuse exits) is joined along its length on each
    outer layer too, so a run that leaves it on B.Cu is fed by all three barrels and not by the last one alone."""
    for n in [k for k in pads_by_net if k.split("/")[-1] in STAGE_NETS[STAGE] and k.split("/")[-1] in MULTI_VIA]:
        c = ncode(n)
        vs = sorted((it[1], it[2]) for it in items[c] if it[0] == "via")
        rows = []
        for a in vs:
            for m_ in vs:
                e = (2 * m_[0] - a[0], 2 * m_[1] - a[1])
                if a < m_ and 0.8 <= math.dist(a, m_) <= 1.9 and any(math.dist(e, v) < 0.01 for v in vs):
                    rows.append((a, m_, next(v for v in vs if math.dist(e, v) < 0.01)))
        for row in rows:
            wl = max([it[4] for it in items[c] if it[0] == "trk" and any(math.dist(it[2], v) < 0.01 for v in row) and any(math.dist(it[3], v) < 0.01 for v in row)] or [0.6])
            ok = n_okmap(c, wl)
            for li in (0, 2):
                segs = [(li, a, e, wl) for a, e in zip(row, row[1:])
                        if not any(it[0] == "trk" and it[1] == li and {(round(it[2][0], 2), round(it[2][1], 2)), (round(it[3][0], 2), round(it[3][1], 2))}
                                   == {(round(a[0], 2), round(a[1], 2)), (round(e[0], 2), round(e[1], 2))} for it in items[c])]
                if segs and all(ok(li, K(a[0] + (e[0] - a[0]) * q / 20, a[1] + (e[1] - a[1]) * q / 20)) for _, a, e, _ in segs for q in range(21)):
                    n_commit(c, segs, [], [])


escapes = [0, [], 0]


def n_reserve_escapes():
    """Before this stage lays copper, every bare pad of a net it does not route (a fine-pitch pin, a pull resistor)
    keeps a way out: the shortest 0.2 mm lane on its own layer to a spot where a via fits (on its pour, for a plane
    net) is searched now and held in the obstacle map only, the lane and the via's land on that layer, so no track of
    this stage on that layer and no via of it closes the pin in (review B5). The other layers stay open under the
    via spot: a held via on every layer fenced the wide nets out of whole regions. Pads that have no such way
    before the stage are counted, not fixed."""
    # a signal stage holds a way out for the pads of every net but its own, the nets of later signal stages included
    mine = set() if N_SIG else {k_ for t_ in n_tables() for k_ in t_}
    here = STAGE_NETS[STAGE]
    todo = []
    for ref, p, c, cx, cy, hw, hh in allpads:
        n = name_of.get(c, "")
        # the stage's own pads that are held, and held first: the ones N_HOLD names, the pads of its plane nets (their
        # drops) and of its nets of the 0.5 mm class (face and payload rails, USB). A wide net laid earlier in the table
        # otherwise closes them in (VSOLAR's trunk and via row stood 0.35 mm off the face 0 fingers J40.4), and so did the
        # escapes held for other nets' pads, which used to be searched before the stage's own drops (R36.2, feeds).
        # The 1.5 mm nets hold nothing: they go first, and a held via on every layer in their way fenced whole regions.
        own = c > 0 and (f"{ref}.{p.GetNumber()}" in N_HOLD.get(STAGE, ()) or
                         (n.split("/")[-1] in here and (n in L5 or (not N_SIG and here[n.split("/")[-1]] <= INNER_MAX + 1e-9))))
        if not own and (c <= 0 or n == "GND" or n.startswith("unconnected") or (n.split("/")[-1] in mine and n not in L5) or len(pads_by_net.get(n, ())) < 2
                        or n.split("/")[-1] in STAGE_NETS[STAGE]):
            continue          # a pour net that another net stage routes (VBUSP in feeds) is held too: its pads drop to the pour beside these pins
        if p.GetDrillSize().x > 0 or len(pad_layers(p)) != 1:
            continue
        li = pad_layers(p)[0]
        if any((it[0] == "via" and p.HitTest(pcbnew.VECTOR2I(MM(it[1]), MM(it[2])))) or
               (it[0] == "trk" and it[1] == li and (p.HitTest(pcbnew.VECTOR2I(MM(it[2][0]), MM(it[2][1]))) or p.HitTest(pcbnew.VECTOR2I(MM(it[3][0]), MM(it[3][1]))))) or
               (it[0] == "zone" and it[1] == li and it[2].Contains(p.GetPosition()))
               for it in items[c]):
            continue          # it has copper of its own already
        todo.append((not own, 4 * hw * hh, ref, p.GetNumber(), p, c, li))
    S = int(4.0 / G)
    for other, _, ref, num, p, c, li in sorted(todo, key=lambda t_: t_[:4]):
        n = name_of[c]
        own = not other
        idx = next(i for i, it in enumerate(items[c]) if it[0] == "pad" and it[2] is p)
        ok = n_okmap(c, 0.2)
        got = False
        # an own pad's lane is held at the width its join will have (a tap's at TAP_W), at 0.2 mm where that finds no way
        short = n.split("/")[-1]
        lw = [0.2]
        if own and short in here:
            lw = [widths(p, here[short] if (n in L5 or n_is_load(c, ref, p)) else min(here[short], TAP_W))[0], 0.2]
        for x_ in lw:
            if x_ <= 0.2 + 1e-9 or got:
                continue
            okx = n_okmap(c, x_)
            for st in n_starts(c, [a for a in n_anchors(c, {idx}, x_) if a["kind"] == "pad"], x_, [(0.0, 0.0, 0.0, 0.0)]):
                path, _, _, _ = n_search(c, st[2:8], set(), set(), [], okx, (-S, -S, S, S), 40000, [], False, vias=False, lay=(li,),
                                         stop=lambda l_, x, y, k: n_via_ok(x, y, c) and (n not in L5 or on_plane(n, x, y, new=True)))
                if path:
                    for l_, a, e, w_ in n_plan(c, path, x_, False, okx)[0]:
                        paint(l_, c, seg_dist(a, e, w_ / 2), (min(a[0], e[0]) - w_, min(a[1], e[1]) - w_, max(a[0], e[0]) + w_, max(a[1], e[1]) + w_))
                    paint_via(c, path[-1][1], path[-1][2], held=True)
                    got = True
                    break
        if got:
            escapes[2] += 1
            continue
        # a pour net's pad: the drop to its pour first; where the pad stands off the pour, a plain via spot, which a track
        # on another layer then reaches
        for st, need in [(st_, nd_) for nd_ in ((True, False) if n in L5 else (False,))
                         for st_ in n_starts(c, [a for a in n_anchors(c, {idx}, 0.2) if a["kind"] == "pad"], 0.2, [(0.0, 0.0, 0.0, 0.0)])]:
            path, nodes_, _, _ = n_search(c, st[2:8], set(), set(), [], ok, (-S, -S, S, S), 40000 if need else 15000, [], False, vias=False, lay=(li,),
                                          stop=lambda l_, x, y, k: via_ok(x, y, c) and (not need or on_plane(n, x, y, new=True)))
            if os.environ.get("MAZE_ESC") == f"{ref}.{num}":
                print(f"  escape of {ref}.{num} from ({st[2]:.2f},{st[3]:.2f}): {nodes_} nodes, " + (f"to ({path[-1][1]:.2f},{path[-1][2]:.2f})" if path else "none"))
                for j_ in range(-60, 61, 2):
                    print("".join("@" if (i_, j_) == (0, 0) else "v" if via_ok(st[2] + i_ * R, st[3] + j_ * R, c) else "." if ok(li, K(st[2] + i_ * R, st[3] + j_ * R)) else "#" for i_ in range(-80, 81, 2)))
            if path:
                segs, _, _ = n_plan(c, path, 0.2, False, ok)
                for l_, a, e, w_ in segs:
                    if n.split("/")[-1] in STAGE_NETS[STAGE]:      # a net of this stage: its own copper to walk on, but no track its own search would shun
                        paint(l_, c, seg_dist(a, e, w_ / 2), (min(a[0], e[0]) - w_, min(a[1], e[1]) - w_, max(a[0], e[0]) + w_, max(a[1], e[1]) + w_))
                    else:
                        paint_track(l_, c, a, e, w_)
                vx, vy = path[-1][1], path[-1][2]      # the via's land on the pad's layer: no other net's via or track there
                if n in L5 or own:
                    paint_via(c, vx, vy, held=True)  # a pour net's pad needs the via itself: held on every layer, hole and all
                else:
                    paint(li, c, disc_dist(vx, vy, VIA_D / 2), (vx - VIA_D / 2, vy - VIA_D / 2, vx + VIA_D / 2, vy + VIA_D / 2))
                got = True
                break
        if got:
            escapes[0] += 1
        else:
            escapes[1].append(f"{ref}.{num}")


if STAGE in STAGE_NETS:
    GNDC = ncode("GND")
    n_fuse_bodies()
    n_vips()
    n_drops_under_pours()
    n_pours()
    n_link_rows()
    n_reserve_escapes()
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
if _TIMING:
    _end = time.perf_counter()
    print("timing: total %.1f s; load %.1f, set-up %.1f, routing loop %.1f, fill and save %.1f; search %.1f s in %d calls, n_search %.1f s in %d calls"
          % (_end - _T["start"], _T["loaded"] - _T["start"], _T["setup"] - _T["loaded"], _T["routed"] - _T["setup"], _end - _T["routed"],
             _T.get("search", 0.0), _CALLS.get("search", 0), _T.get("n_search", 0.0), _CALLS.get("n_search", 0)))
