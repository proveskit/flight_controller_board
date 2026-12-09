"""buses_lim.py: the via limits as the gate reads them (tools/buses.py of the board under test): I2C_VIAS 6 (SDA0 7 by I2C_VIA_WAIVER), SW_VIAS 6,
FACE4_ENABLE 8 by SW_VIA_WAIVER; a net in SW_CHAIN (~{EFUSE_FLT}) is counted per link."""
LIM = {"SDA0": 7, "FACE4_ENABLE": 8}
MOST = 8      # the most a named entry of buses.SW_VIA_WAIVER may hold (buses.SW_VIAS_MOST)


def named(text):
    """SWQ_NETLIM, "net=6:8,net=4:6": {net: the via limits tried in turn}, for a planned net in place of SWQ_LIM and SWQ_HARD (run s10a: the
    open-links study scope3 planned the enable, fault and inhibit lines at 6 then 8 beside the other open nets at 4 then 6). A limit over MOST, or
    limits that do not rise, stop the plan. A link laid over the gate's own limit still needs its named entry in tools/buses.py: the virtual
    board's via count and the bus gate judge it, this setting does not."""
    out = {}
    for x in (text or "").split(","):
        if not x: continue
        n, _, v = x.partition("="); lim = tuple(int(q) for q in v.split(":") if q)
        assert n and lim and all(1 <= q <= MOST for q in lim) and list(lim) == sorted(set(lim)), "SWQ_NETLIM %r: a net, then limits of 1 to %d that rise, as net=6:8" % (x, MOST)
        out[n] = lim
    return out
