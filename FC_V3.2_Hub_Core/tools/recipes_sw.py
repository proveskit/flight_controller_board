"""The switch control and fault lines as drawn copper (stage 6 step 5), laid by `route_recipes.py --sw` after the I2C
pass (route.sh runs it by itself), so no earlier copper moves.

The groups are lists in the frame of U18 at rotation 0, laid in the order of GROUPS. Laid so far (stage 6 steps 5a and 5b):
FIRE, the three burn-wire control lines FIRE_DEPLOY1_A / 1_B / 2_B from the MCU to their drivers, through the reserved north
pocket and the L3 lanes under the radio module (SDA0 was moved off the pocket's west apex for them: recipes_i2c.py,
buses.I2C_VIA_WAIVER), and PAYBATT, PAYLOAD_BATT_ENABLE and ILM_PAYBATT of the payload battery switch U49. The two groups are
ONE plan (stage 6 review C-1: the first FIRE plan took U49's short ways through the MCU's west door, so the five nets were
planned together; plan file routing/stage6/fire/plans/door_d13.json). ILM_ARM is NOT laid (buses.SW_OPEN names its open pad
and why). Still to come: the other enables and INH_EN1 to 3, ~{EFUSE_FLT} and the other ILM current-monitor lines. Generated: every item is a line of a plan
made on the routed board by a grid search (0.05 mm grid, 45-degree turns only, 0.2 mm lines with 0.2 mm as a hard
limit, the nets of a group planned together with rip-up, each group on the board with the groups before it), kept
here as it was laid; the net is taken from the pad named. The plan holds for one placement only, so PLACED names every
part with a pad on these nets and where it stood (x, y, rotation): the pass fails when one of them stands elsewhere.
To change a line, plan its group again and write this file again; never edit the copper on the board. buses.py holds
the rules these lines are measured against (bus_report.py --check, buses.SW).
Inside the mcu_escape area a line is 0.15 mm wide, like the drawn escapes it starts from, and a via that stands wholly
inside the MCU's courtyard is 0.5 / 0.2 mm (the only place the rules allow one); every other via is 0.6 / 0.3 mm.
"""
PLACED = {
    'R173': (151.55, 149.51, 270.0),
    'R181': (104.57, 127.35, 180.0),
    'R182': (102.32, 120.0, 180.0),
    'R183': (108.57, 120.0, 180.0),
    'R185': (147.45, 149.31, 270.0),
    'U18': (162.25, 160.75, 0.0),
    'U45': (105.5, 125.25, 90.0),
    'U46': (103.25, 117.9, 90.0),
    'U47': (109.5, 117.9, 90.0),
    'U49': (149.5, 149.5, 0.0),
}
FIRE = [
    # FIRE_DEPLOY1_A
    ('trk', 'U18.3@U18', [(-5.35, -5.0), (-5.05, -5.3), (-5.05, -6.4), (-6.75, -8.1)], 0.15, 'B'),
    ('trk', 'U18.3@U18', [(-6.75, -8.1), (-7.2, -8.55)], 0.15, 'F'),
    ('trk', 'U18.3@U18', [(-7.2, -8.55), (-7.6, -8.95), (-7.6, -12.4), (-6.25, -13.75), (-6.25, -14.05), (-7.6, -15.4), (-8.35, -15.4), (-9.3, -16.35)], 0.2, 'F'),
    ('trk', 'U18.3@U18', [(-9.3, -16.35), (-9.75, -15.9), (-17.25, -15.9), (-31.7, -30.35), (-31.7, -32.4)], 0.2, 'L3'),
    ('trk', 'U18.3@U18', [(-31.7, -32.4), (-32.15, -32.4), (-32.7, -31.85), (-57.3, -31.85), (-57.9, -32.45)], 0.2, 'B'),
    ('trk', 'U18.3@U18', [(-57.9, -32.45), (-57.15, -33.2)], 0.2, 'F'),
    ('trk', 'U18.3@U18', [(-5.375, -5.0), (-5.35, -5.0)], 0.15, 'B'),
    ('via', 'U18.3@U18', (-6.75, -8.1)),
    ('via', 'U18.3@U18', (-9.3, -16.35)),
    ('via', 'U18.3@U18', (-31.7, -32.4)),
    ('via', 'U18.3@U18', (-57.9, -32.45)),
    # FIRE_DEPLOY1_B
    ('trk', 'U18.4@U18', [(-3.35, -4.5), (-2.0, -4.5), (-0.1, -2.6)], 0.15, 'B'),
    ('trk', 'U18.4@U18', [(-0.1, -2.6), (1.1, -2.6), (4.0, -5.5), (4.0, -7.25), (2.95, -8.3), (2.25, -8.3), (2.0, -8.55)], 0.15, 'L3'),
    ('trk', 'U18.4@U18', [(2.0, -8.55), (-0.05, -10.6), (-0.05, -15.1)], 0.2, 'L3'),
    ('trk', 'U18.4@U18', [(-0.05, -15.1), (-1.3, -16.35), (-6.85, -16.35), (-8.2, -17.7)], 0.2, 'B'),
    ('trk', 'U18.4@U18', [(-8.2, -17.7), (-17.45, -17.7), (-29.2, -29.45), (-29.2, -32.8)], 0.2, 'L3'),
    ('trk', 'U18.4@U18', [(-29.2, -32.8), (-30.15, -31.85), (-30.75, -31.85), (-31.05, -32.15), (-31.05, -32.65), (-32.75, -34.35), (-53.7, -34.35), (-59.4, -40.05)], 0.2, 'B'),
    ('trk', 'U18.4@U18', [(-3.375, -4.5), (-3.35, -4.5)], 0.15, 'B'),
    ('trk', 'U18.4@U18', [(-59.42, -40.05), (-59.4, -40.05)], 0.2, 'B'),
    ('via', 'U18.4@U18', (-0.1, -2.6), 0.5, 0.2),
    ('via', 'U18.4@U18', (-0.05, -15.1)),
    ('via', 'U18.4@U18', (-8.2, -17.7)),
    ('via', 'U18.4@U18', (-29.2, -32.8)),
    # FIRE_DEPLOY2_B
    ('trk', 'U18.5@U18', [(-4.35, -4.0), (-4.25, -3.9), (-3.15, -3.9), (-2.8, -4.25), (-2.8, -5.9), (-5.45, -8.55)], 0.15, 'L3'),
    ('trk', 'U18.5@U18', [(-5.45, -8.55), (-6.35, -9.45), (-6.35, -11.85), (-6.05, -12.15), (-6.05, -12.65), (-6.7, -13.3), (-6.7, -15.0), (-7.75, -16.05)], 0.2, 'L3'),
    ('trk', 'U18.5@U18', [(-7.75, -16.05), (-8.75, -17.05), (-15.65, -17.05)], 0.2, 'B'),
    ('trk', 'U18.5@U18', [(-15.65, -17.05), (-17.6, -17.05), (-30.5, -29.95), (-30.5, -32.9)], 0.2, 'L3'),
    ('trk', 'U18.5@U18', [(-30.5, -32.9), (-32.55, -34.95), (-47.05, -34.95), (-52.15, -40.05), (-53.15, -40.05)], 0.2, 'B'),
    ('trk', 'U18.5@U18', [(-4.375, -4.0), (-4.35, -4.0)], 0.15, 'L3'),
    ('trk', 'U18.5@U18', [(-53.17, -40.05), (-53.15, -40.05)], 0.2, 'B'),
    ('via', 'U18.5@U18', (-7.75, -16.05)),
    ('via', 'U18.5@U18', (-15.65, -17.05)),
    ('via', 'U18.5@U18', (-30.5, -32.9)),
]
PAYBATT = [
    # ILM_PAYBATT
    ('trk', 'U18.18@U18', [(-6.35, 2.5), (-6.35, 2.3), (-5.75, 1.7), (-5.75, 1.4), (-6.05, 1.1), (-6.05, 0.8), (-2.6, -2.65), (-0.95, -2.65), (0.5, -4.1)], 0.15, 'L3'),
    ('trk', 'U18.18@U18', [(0.5, -4.1), (-3.95, -8.55)], 0.15, 'B'),
    ('trk', 'U18.18@U18', [(-3.95, -8.55), (-4.15, -8.75), (-7.0, -8.75), (-7.2, -8.55)], 0.2, 'B'),
    ('trk', 'U18.18@U18', [(-7.2, -8.55), (-7.4, -8.35), (-7.4, -7.45), (-6.75, -6.8)], 0.15, 'B'),
    ('trk', 'U18.18@U18', [(-6.75, -6.8), (-8.5, -8.55)], 0.15, 'F'),
    ('trk', 'U18.18@U18', [(-8.5, -8.55), (-9.15, -9.2), (-9.15, -10.95), (-9.55, -11.35), (-10.25, -11.35), (-10.5, -11.6)], 0.2, 'F'),
    ('trk', 'U18.18@U18', [(-6.375, 2.5), (-6.35, 2.5)], 0.15, 'L3'),
    ('via', 'U18.18@U18', (0.5, -4.1), 0.5, 0.2),
    ('via', 'U18.18@U18', (-6.75, -6.8), 0.5, 0.2),
    # PAYLOAD_BATT_ENABLE
    ('trk', 'U18.64@U18', [(5.35, -0.5), (5.35, -0.75), (6.9, -2.3), (6.9, -7.15), (5.5, -8.55)], 0.15, 'B'),
    ('trk', 'U18.64@U18', [(5.5, -8.55), (3.6, -10.45), (3.6, -11.25)], 0.2, 'B'),
    ('trk', 'U18.64@U18', [(3.6, -11.25), (1.7, -13.15)], 0.2, 'L3'),
    ('trk', 'U18.64@U18', [(1.7, -13.15), (-6.85, -13.15), (-7.15, -12.85), (-8.95, -12.85), (-10.6, -14.5), (-11.25, -14.5)], 0.2, 'B'),
    ('trk', 'U18.64@U18', [(-11.25, -14.5), (-11.6, -14.85), (-15.1, -14.85), (-16.2, -13.75), (-16.2, -12.8), (-15.5, -12.1), (-15.0, -12.1)], 0.2, 'F'),
    ('trk', 'U18.64@U18', [(5.375, -0.5), (5.35, -0.5)], 0.15, 'B'),
    ('via', 'U18.64@U18', (3.6, -11.25)),
    ('via', 'U18.64@U18', (1.7, -13.15)),
    ('via', 'U18.64@U18', (-11.25, -14.5)),
]
GROUPS = [('fire', FIRE), ('paybatt', PAYBATT)]
