"""The switch control and fault lines as drawn copper (stage 6 step 5), laid by `route_recipes.py --sw` after the I2C
pass (route.sh runs it by itself), so no earlier copper moves.

The groups are lists in the frame of U18 at rotation 0, laid in the order of GROUPS. Laid so far (stage 6 step 5a): FIRE,
the three burn-wire control lines FIRE_DEPLOY1_A / 1_B / 2_B from the MCU to their drivers, through the reserved north
pocket and the L3 lanes under the radio module (SDA0 was moved off the pocket's west apex for them: recipes_i2c.py,
buses.I2C_VIA_WAIVER). ILM_ARM is planned with them and NOT laid (buses.SW_OPEN: it would wall in U45.6 ~{EFUSE_FLT}).
Still to come: the enables and INH_EN1 to 3, ~{EFUSE_FLT} and the ILM current-monitor lines. Generated: every item is a line of a plan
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
    'R169': (104.57, 123.15, 180.0),
    'R181': (104.57, 127.35, 180.0),
    'R182': (102.32, 120.0, 180.0),
    'R183': (108.57, 120.0, 180.0),
    'U18': (162.25, 160.75, 0.0),
    'U45': (105.5, 125.25, 90.0),
    'U46': (103.25, 117.9, 90.0),
    'U47': (109.5, 117.9, 90.0),
}
FIRE = [
    # FIRE_DEPLOY1_A
    ('trk', 'U18.3@U18', [(-4.35, -5.0), (-4.35, -5.65), (-6.75, -8.05)], 0.15, 'B'),
    ('trk', 'U18.3@U18', [(-6.75, -8.05), (-7.25, -8.55)], 0.15, 'F'),
    ('trk', 'U18.3@U18', [(-7.25, -8.55), (-7.8, -9.1), (-7.8, -12.2), (-6.7, -13.3), (-6.7, -14.0), (-9.05, -16.35), (-9.35, -16.35)], 0.2, 'F'),
    ('trk', 'U18.3@U18', [(-9.35, -16.35), (-19.8, -16.35), (-31.7, -28.25), (-31.7, -32.4)], 0.2, 'L3'),
    ('trk', 'U18.3@U18', [(-31.7, -32.4), (-32.25, -31.85), (-57.55, -31.85), (-58.1, -32.4)], 0.2, 'B'),
    ('trk', 'U18.3@U18', [(-58.1, -32.4), (-57.3, -33.2)], 0.2, 'F'),
    ('trk', 'U18.3@U18', [(-4.375, -5.0), (-4.35, -5.0)], 0.15, 'B'),
    ('via', 'U18.3@U18', (-6.75, -8.05)),
    ('via', 'U18.3@U18', (-9.35, -16.35)),
    ('via', 'U18.3@U18', (-31.7, -32.4)),
    ('via', 'U18.3@U18', (-58.1, -32.4)),
    # FIRE_DEPLOY1_B
    ('trk', 'U18.4@U18', [(-6.35, -4.5), (-7.35, -5.5), (-7.35, -6.1), (-6.75, -6.7)], 0.15, 'B'),
    ('trk', 'U18.4@U18', [(-6.75, -6.7), (-6.05, -7.4), (-6.05, -8.55)], 0.15, 'L3'),
    ('trk', 'U18.4@U18', [(-6.05, -8.55), (-6.05, -9.15), (-6.35, -9.45), (-6.35, -11.85), (-6.05, -12.15), (-6.05, -12.65), (-6.7, -13.3), (-6.7, -14.9), (-7.8, -16.0)], 0.2, 'L3'),
    ('trk', 'U18.4@U18', [(-7.8, -16.0), (-8.95, -17.15), (-15.55, -17.15)], 0.2, 'B'),
    ('trk', 'U18.4@U18', [(-15.55, -17.15), (-18.45, -17.15), (-28.9, -27.6), (-28.9, -30.5), (-30.5, -32.1), (-30.5, -33.0)], 0.2, 'L3'),
    ('trk', 'U18.4@U18', [(-30.5, -33.0), (-31.85, -34.35), (-53.7, -34.35), (-59.4, -40.05)], 0.2, 'B'),
    ('trk', 'U18.4@U18', [(-6.375, -4.5), (-6.35, -4.5)], 0.15, 'B'),
    ('trk', 'U18.4@U18', [(-59.42, -40.05), (-59.4, -40.05)], 0.2, 'B'),
    ('via', 'U18.4@U18', (-6.75, -6.7), 0.5, 0.2),
    ('via', 'U18.4@U18', (-7.8, -16.0)),
    ('via', 'U18.4@U18', (-15.55, -17.15)),
    ('via', 'U18.4@U18', (-30.5, -33.0)),
    # FIRE_DEPLOY2_B
    ('trk', 'U18.5@U18', [(-4.35, -4.0), (-4.25, -3.9), (-3.15, -3.9), (-2.8, -4.25), (-2.8, -5.3), (-1.95, -6.15), (-1.95, -6.55), (-3.95, -8.55)], 0.15, 'L3'),
    ('trk', 'U18.5@U18', [(-3.95, -8.55), (-4.75, -9.35), (-4.75, -10.3), (-4.05, -11.0), (-3.75, -11.0)], 0.2, 'L3'),
    ('trk', 'U18.5@U18', [(-3.75, -11.0), (-3.75, -15.15), (-4.7, -16.1), (-5.2, -16.1), (-5.5, -15.8), (-6.55, -15.8), (-8.4, -17.65)], 0.2, 'B'),
    ('trk', 'U18.5@U18', [(-8.4, -17.65), (-14.45, -17.65), (-16.35, -19.55), (-19.25, -19.55), (-28.45, -28.75), (-28.45, -32.2), (-29.2, -32.95)], 0.2, 'L3'),
    ('trk', 'U18.5@U18', [(-29.2, -32.95), (-31.05, -34.8), (-46.9, -34.8), (-52.15, -40.05), (-53.15, -40.05)], 0.2, 'B'),
    ('trk', 'U18.5@U18', [(-4.375, -4.0), (-4.35, -4.0)], 0.15, 'L3'),
    ('trk', 'U18.5@U18', [(-53.17, -40.05), (-53.15, -40.05)], 0.2, 'B'),
    ('via', 'U18.5@U18', (-3.75, -11.0)),
    ('via', 'U18.5@U18', (-8.4, -17.65)),
    ('via', 'U18.5@U18', (-29.2, -32.95)),
]
GROUPS = [('fire', FIRE)]
