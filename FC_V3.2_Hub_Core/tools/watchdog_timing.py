"""Timing model of the external watchdog (TLV1704 quad comparator, watchdog.kicad_sch), built from the exported netlist.

python3 watchdog_timing.py <netlist.net> <jlcpcb/project.db> <watchdog_parts.json> [--swap REF=LCSC ...] [--corners] [--json out]\n                           ... --check-pins <watchdog_pins.json>     (the build gate)

The circuit is not hand-reduced to a formula: every resistor, capacitor, diode and comparator of the watchdog sheet is
taken from the netlist with the nets it sits on, each part's behaviour comes from parts.json (datasheet figures keyed by
LCSC number, with their sources), and a small transient solver (backward Euler, Newton on the diodes, comparators as
switched open-collector outputs) runs these scenarios:
  timeout     kicks on WDT_WDI stop: time until ~{3v3_RESET} goes low (the 3V3 buck is switched off)
  reset       how long ~{3v3_RESET} then stays low
  period      with no kicks at all: time from one reset to the next
  power-up    VBUSP applied, no kick ever: time to the first reset
  kick        one WDT_WDI edge: how long the timer capacitor is held discharged, and how low it goes
Part behaviour modelled: resistor tolerance and temperature coefficient; capacitor tolerance, capacitance against DC
bias (the manufacturer's curve for the exact part) and against temperature, insulation resistance; diode forward drop
and reverse leakage against temperature; comparator offset, input bias current, output saturation and off leakage.
--corners evaluates -40, +25 and +85 C at the lowest, nominal and highest VBUSP with every tolerance pushed the way
that shortens, then lengthens, each timing (direction found by one-at-a-time sensitivity at 85 C, nominal VBUSP).
--swap replaces a part's LCSC number for a what-if run (a resistor size change, a leakier diode).
--check-pins fails when any watchdog part's LCSC number, value or nets differ from the pin file written by --json
(--swap applies first, so a what-if run can be shown to fail the gate).
Not modelled (no published figure): capacitor aging, the spread of the DC-bias curve, the comparator's output leakage
maximum, and the direction of its input bias current (taken as zero nominally, either direction at the limit).
Not modelled at all: the comparator input clamp diodes (WDT_WDI's falling edge drives U1A- about 3 V below ground
through R28; this changes no timing but means the model shows R28 carrying no current), and anything plugged into
J4 or J16 pin 9, which also sit on WDT_DISABLE.
Calibration: hardware with the V5d / V5e Rev1 part set measured 40 s and 48.4 s from STOP_WATCHDOG to reboot, where
this model gives 80 to 104 s; see hub-core-evidence routing/watchdog/RESULTS.md. Use it for differences between part
sets, not for absolute times."""
import json
import math
import re
import sqlite3
import sys

WD_REFS = ["C20", "C21", "C22", "C23", "C24", "D6", "D7", "R16", "R17", "R18", "R19", "R20", "R21", "R22", "R28", "R29", "R30",
           "R31", "R32", "R33", "R34", "R35", "R36", "R124", "U1"]
# TLV1704 in TSSOP-14: (output, IN-, IN+) per comparator; V+ pin 3, GND pin 12 (checked against the netlist's pin names)
COMPS = {"A": ("2", "4", "5"), "B": ("1", "6", "7"), "C": ("14", "8", "9"), "D": ("13", "10", "11")}
VBUS = (6.0, 7.4, 8.4)          # 2S Li-ion: empty, nominal, full
TEMPS = (-40.0, 25.0, 85.0)
K_B, Q_E = 1.380649e-23, 1.602176634e-19


def read_netlist(path):
    s = open(path).read()
    ni = s.index("(nets")
    val = {m.group(1): m.group(2) for m in re.finditer(r'\(comp\s*\(ref "([^"]+)"\)\s*\(value "([^"]*)"\)', s[:ni])}
    pins = {}
    for blk in re.split(r"\n\s*\(net\b", s[ni:]):
        m = re.search(r'\(name "([^"]*)"\)', blk)
        if not m:
            continue
        net = m.group(1).split("/")[-1]
        for ref, pin in re.findall(r'\(node\s*\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)', blk):
            pins[(ref, pin)] = net
    return val, pins


def ohms(text):
    m = re.match(r"\s*([\d.]+)\s*([kKMmR]?)", text)
    return float(m.group(1)) * {"k": 1e3, "K": 1e3, "M": 1e6, "m": 1e-3, "R": 1.0, "": 1.0}[m.group(2)]


def farads(text):
    m = re.match(r"\s*([\d.]+)\s*([upn])F", text)
    return float(m.group(1)) * {"u": 1e-6, "n": 1e-9, "p": 1e-12}[m.group(2)]


def P(parts, lcsc, name):
    """One datasheet figure; a missing one stops the run (nothing is filled in from memory)."""
    v = parts.get(lcsc, {}).get(name)
    if v is None or isinstance(v, str):
        raise SystemExit(f"watchdog_parts.json has no figure '{name}' for {lcsc}: read it from the datasheet first")
    return v


def interp(table, x, log=False):
    """Piecewise-linear lookup in [[x, y], ...] (log: straight lines in log y), clamped at the ends."""
    t = sorted((float(a), math.log(c) if log else float(c)) for a, c in table)
    y = t[-1][1]
    if x <= t[0][0]:
        y = t[0][1]
    else:
        for (x0, y0), (x1, y1) in zip(t, t[1:]):
            if x <= x1:
                y = y0 + (y1 - y0) * (x - x0) / (x1 - x0)
                break
    return math.exp(y) if log else y


class Model:
    def __init__(self, val, pins, lcsc, parts, temp=25.0, vbus=7.4, push=None):
        """push: {(ref, kind): -1 | 0 | +1} moves a toleranced quantity to its low or high limit."""
        self.temp, self.vbus, self.push = temp, vbus, push or {}
        self.R, self.C, self.D, self.cmp = [], [], [], []
        self.nodes = {}
        self.knobs = []                  # (ref, kind) of every toleranced quantity, for the corner search
        dT = temp - 25.0
        for ref in WD_REFS:
            if (ref, "1") not in pins and ref != "U1":
                raise SystemExit(f"{ref} is not in the netlist")
            part = lcsc.get(ref) or ""
            if ref[0] == "R":
                tol = P(parts, part, "tolerance_pct") / 100.0
                tcr = P(parts, part, "tcr_ppm_per_K") * 1e-6
                # tcr is a +/- bound: "tcr" = +1 raises the resistance away from 25 C on both sides (abs), so the
                # direction found at 85 C also holds at -40 C
                r = ohms(val[ref]) * (1 + tol * self.k(ref, "tol")) * (1 + tcr * abs(dT) * self.k(ref, "tcr"))
                self.R.append((ref, self.n(pins[(ref, "1")]), self.n(pins[(ref, "2")]), r))
            elif ref[0] == "C":
                tol = P(parts, part, "tolerance_pct") / 100.0
                kt = self.k(ref, "temp")          # 0: the part's typical curve; -1 / +1: the X5R limit either side of 25 C
                tc = (interp(P(parts, part, "cap_change_vs_temp_pct"), temp) if kt == 0 else kt * P(parts, part, "temp_char_limit_pct")) / 100.0
                c0 = farads(val[ref]) * (1 + tol * self.k(ref, "tol")) * (1 + (tc if abs(dT) > 1 else 0.0))
                # insulation: no typical is published, so the nominal part is ideal; "ir" = +1 is the guaranteed minimum
                ir = P(parts, part, "insulation_megohm_uF_min") / (farads(val[ref]) * 1e6) * 1e6 if self.k(ref, "ir") > 0 else 1e15
                self.C.append((ref, self.n(pins[(ref, "1")]), self.n(pins[(ref, "2")]), c0, P(parts, part, "cap_change_vs_dc_bias_pct"), ir))
            elif ref[0] == "D":
                a, c = self.diode_pins(ref, pins)
                # reverse leakage: the typical curve against temperature, or the guaranteed maximum scaled onto it
                ileak = interp(P(parts, part, "leak_typ_nA_vs_temp_at_5V"), temp, log=True) * 1e-9
                if self.k(ref, "leak") > 0:
                    ileak *= P(parts, part, "leak_max_over_typ")
                vf = interp(P(parts, part, "vf_typ_V_at_1mA_vs_temp"), temp)
                nvt = vf / math.log(parts[part].get("vf_ref_mA", 1) * 1e-3 / ileak + 1.0)    # exponential through the leakage and (1 mA, Vf)
                self.D.append((ref, self.n(a), self.n(c), ileak, nvt))
            elif ref == "U1":
                vos = P(parts, part, "vos_mV_max_over_temp") * 1e-3
                ib = P(parts, part, "ibias_nA_max_over_temp") * 1e-9      # direction not stated: 0 nominal, either sign at the limit
                ioff = P(parts, part, "out_leak_nA_typ") * 1e-9           # typical only (no maximum published)
                v0t, v4t = (interp(P(parts, part, f"vol_V_at_{i}mA_typ_vs_supply"), vbus) for i in (0, 4))
                v0m, v4m = P(parts, part, "vol_V_at_0mA_max"), P(parts, part, "vol_V_at_4mA_max")
                for unit, (o, m_, p_) in COMPS.items():
                    kv = max(0, self.k("U1" + unit, "vol"))
                    v0, v4 = (v0m, v4m) if kv else (v0t, v4t)
                    self.cmp.append(dict(unit=unit, out=self.n(pins[("U1", o)]), neg=self.n(pins[("U1", m_)]), pos=self.n(pins[("U1", p_)]),
                                         vos=vos * self.k("U1" + unit, "vos"), ibn=ib * self.k("U1" + unit, "ib-"), ibp=ib * self.k("U1" + unit, "ib+"),
                                         ioff=ioff * (1 + min(0, self.k("U1" + unit, "ioff"))), vol0=v0, ron=(v4 - v0) / 4e-3, low=False))
        self.fixed = {self.n("GND"): lambda t: 0.0}
        self.unk = None

    def k(self, ref, kind):
        if (ref, kind) not in self.knobs:
            self.knobs.append((ref, kind))
        return self.push.get((ref, kind), 0)

    def n(self, net):
        return self.nodes.setdefault(net, len(self.nodes))

    @staticmethod
    def diode_pins(ref, pins):
        # KiCad diode symbols: pin 1 = K (cathode), pin 2 = A (anode)
        return pins[(ref, "2")], pins[(ref, "1")]

    def drive(self, net, fn):
        self.fixed[self.n(net)] = fn

    def solve(self, v, vprev, dt, t):
        """One backward-Euler step: returns the node voltages at t for the present comparator states."""
        idx = {nd: i for i, nd in enumerate(self.unk)}
        n = len(self.unk)
        for _ in range(60):
            A = [[0.0] * n for _ in range(n)]
            z = [0.0] * n

            def stamp_g(a, c, g):
                for x, y in ((a, c), (c, a)):
                    if x in idx:
                        A[idx[x]][idx[x]] += g
                        if y in idx:
                            A[idx[x]][idx[y]] -= g
                        else:
                            z[idx[x]] += g * self.fixed[y](t)

            def stamp_i(a, c, i):          # current i flows from a to c
                if a in idx:
                    z[idx[a]] -= i
                if c in idx:
                    z[idx[c]] += i
            for _, a, c, r in self.R:
                stamp_g(a, c, 1.0 / r)
            for _, a, c, c0, bias, ir in self.C:
                vp = vprev[a] - vprev[c]
                ce = c0 * (1 + interp(bias, abs(vp)) / 100.0)
                g = ce / dt
                stamp_g(a, c, g + 1.0 / ir)
                stamp_i(a, c, -g * vp)
            for _, a, c, isat, nvt in self.D:
                vd = max(-50.0, min(v[a] - v[c], 1.2))
                e = math.exp(vd / nvt)
                gd = isat * e / nvt + 1e-12
                stamp_g(a, c, gd)
                stamp_i(a, c, isat * (e - 1.0) - gd * vd)
            for q in self.cmp:
                stamp_i(q["neg"], self.n("GND"), q["ibn"])
                stamp_i(q["pos"], self.n("GND"), q["ibp"])
                if q["low"]:               # saturated output: its unloaded low level behind the slope of the V-I curve
                    stamp_g(q["out"], self.n("GND"), 1.0 / q["ron"])
                    stamp_i(self.n("GND"), q["out"], q["vol0"] / q["ron"])
                elif v[q["out"]] > 0.05:
                    stamp_i(q["out"], self.n("GND"), q["ioff"])
            x = gauss(A, z)
            nv = dict(v)
            worst = 0.0
            for nd, i in idx.items():
                step = x[i] - v[nd]
                if abs(step) > 0.3 and self.D:
                    step = math.copysign(0.3, step)        # damp the diode Newton steps
                nv[nd] = v[nd] + step
                worst = max(worst, abs(step))
            for nd, fn in self.fixed.items():
                nv[nd] = fn(t)
            v = nv
            if worst < 1e-7:
                break
        return v

    def run(self, t_end, watch, stop=None, v0=None, t0=0.0):
        """Simulate to t_end. watch(t, v, states) is called at every accepted step; stop(t, v, states) may end the run."""
        self.unk = [nd for nd in self.nodes.values() if nd not in self.fixed]
        v = dict(v0) if v0 else {nd: 0.0 for nd in self.nodes.values()}
        for nd, fn in self.fixed.items():
            v[nd] = fn(t0)
        t, dt = t0, 1e-5
        while t < t_end:
            dt = min(dt, t_end - t)
            nv = self.solve(v, v, dt, t + dt)
            flips = [q for q in self.cmp if ((nv[q["pos"]] + q["vos"]) < nv[q["neg"]]) != q["low"]]
            dvmax = max(abs(nv[nd] - v[nd]) for nd in self.unk)
            if (flips or dvmax > 0.02) and dt > 2e-6:
                dt /= 4.0
                continue
            for q in flips:
                q["low"] = not q["low"]
            t += dt
            v = nv
            watch(t, v, self.cmp)
            if stop and stop(t, v, self.cmp):
                break
            if not flips and dvmax < 0.004:
                dt = min(dt * 1.6, 0.25)
            if flips:
                dt = 1e-5
        return t, v


def gauss(A, z):
    n = len(z)
    M = [row[:] + [z[i]] for i, row in enumerate(A)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-18:
            raise SystemExit("singular circuit matrix: a floating node in the watchdog netlist")
        M[c], M[p] = M[p], M[c]
        for r in range(c + 1, n):
            f = M[r][c] / M[c][c]
            if f:
                for k in range(c, n + 1):
                    M[r][k] -= f * M[c][k]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (M[r][n] - sum(M[r][k] * x[k] for k in range(r + 1, n))) / M[r][r]
    return x


def kicks(t_stop, period=1.0, high=3.3):
    """WDT_WDI toggling every period / 2 until t_stop, then low (the MCU has hung or lost its supply)."""
    return lambda t: high if (t < t_stop and int(t / (period / 2)) % 2 == 1) else 0.0


def measure(val, pins, lcsc, parts, temp, vbus, push=None):
    out = {}
    reset_net, timer_net = "~{3v3_RESET}", "WDT_DISABLE"

    def fresh():
        m = Model(val, pins, lcsc, parts, temp, vbus, push)
        m.drive("VBUSP", lambda t: vbus)
        return m
    # --- kicks for 20 s, then none: timeout, reset width, free-running period -------------------------------------
    m = fresh()
    t_stop = 20.0
    m.drive("WDT_WDI", kicks(t_stop))
    rn, tn = m.n(reset_net), m.n(timer_net)
    ev = []            # (time, "fall" | "rise") of the reset line
    state = {"low": False, "tmin": 9e9}

    def watch(t, v, cmp_):
        low = v[rn] < vbus / 2
        if low != state["low"]:
            ev.append((t, "fall" if low else "rise"))
            state["low"] = low
        if t_stop - 1.5 < t < t_stop:
            state["tmin"] = min(state["tmin"], v[tn])
    m.run(t_stop + 900.0, watch, stop=lambda t, v, c: len([e for e in ev if e[0] > t_stop]) >= 3)
    after = [e for e in ev if e[0] > t_stop]
    out["reset_while_kicked"] = len([e for e in ev if e[0] <= t_stop and e[0] > 5.0])
    never = float("inf")              # no reset inside the simulated 900 s
    out["timeout_s"] = after[0][0] - t_stop if after and after[0][1] == "fall" else never
    out["reset_s"] = after[1][0] - after[0][0] if len(after) > 1 else never
    out["period_s"] = after[2][0] - after[0][0] if len(after) > 2 else never
    out["timer_floor_V"] = state["tmin"]
    # --- power applied, no kick ever --------------------------------------------------------------------------------
    m = fresh()
    m.drive("WDT_WDI", lambda t: 0.0)
    rn = m.n(reset_net)
    first = []
    st2 = {"low": False}

    def watch2(t, v, cmp_):
        low = v[rn] < vbus / 2
        if low and not st2["low"] and t > 0.05:
            first.append(t)
        st2["low"] = low
    m.run(900.0, watch2, stop=lambda t, v, c: bool(first))
    out["powerup_s"] = first[0] if first else never
    return out, m.knobs


METRICS = ("timeout_s", "reset_s", "period_s", "powerup_s")


def _job(a):
    return measure(*a)[0]


def state(val, pins, lcsc):
    """What the gate pins: every watchdog part's LCSC number, value and nets."""
    return {r: dict(lcsc=lcsc.get(r), value=val.get(r), nets={p: n for (rr, p), n in sorted(pins.items()) if rr == r}) for r in WD_REFS}


def main():
    import multiprocessing
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    val, pins = read_netlist(args[0])
    lcsc = dict(sqlite3.connect(args[1]).execute("select reference, lcsc from part_info"))
    parts = json.load(open(args[2]))
    opt = dict(zip(sys.argv, sys.argv[1:]))
    it = iter(sys.argv[1:])
    for a in it:
        if a == "--swap":
            ref, new = next(it).split("=")
            lcsc[ref] = new
    if "--check-pins" in opt:          # the build gate: nothing on the watchdog changed since the timing run that was reviewed
        pinned = json.load(open(opt["--check-pins"]))["parts"]
        now = state(val, pins, lcsc)
        bad = [f"{r}: {k} is {now[r][k]!r}, the verified circuit has {pinned.get(r, {}).get(k)!r}" for r in WD_REFS for k in ("lcsc", "value", "nets")
               if now[r][k] != pinned.get(r, {}).get(k)]
        for line in bad:
            print("FAIL watchdog", line)
        print(f"watchdog parts gate: {len(WD_REFS)} parts pinned, {len(bad)} differ" + (" (run watchdog_timing.py --corners, compare, then --json the pin file)" if bad else ""))
        sys.exit(1 if bad else 0)
    base = (val, pins, lcsc, parts)
    nominal, knobs = measure(*base, 25.0, VBUS[1])
    result = {"nominal": nominal, "parts": state(val, pins, lcsc)}
    print("nominal (25 C, VBUSP %.1f V): " % VBUS[1] + ", ".join(f"{k} {nominal[k]:.2f}" for k in METRICS)
          + f"; resets while kicked {nominal['reset_while_kicked']}; timer floor {nominal['timer_floor_V'] * 1e3:.0f} mV")
    if "--corners" in sys.argv:
        pool = multiprocessing.Pool(8)
        # capacitor insulation at its guaranteed minimum is a limit case of its own (below), not part of the corners
        knobs = [kn for kn in knobs if kn[1] != "ir"]
        runs = pool.map(_job, [base + (85.0, VBUS[1], {kn: d}) for kn in knobs for d in (-1, 1)])
        sign = {k: {} for k in METRICS}
        for i, kn in enumerate(knobs):
            lo, hi = runs[2 * i], runs[2 * i + 1]
            for k in METRICS:
                sign[k][kn] = 0 if hi[k] == lo[k] or abs(hi[k] - lo[k]) < 1e-4 * max(1.0, abs(nominal[k])) else (1 if hi[k] > lo[k] else -1)
        grid = [(k, temp, vb, d) for k in METRICS for temp in TEMPS for vb in VBUS for d in (-1, 1)]
        runs = pool.map(_job, [base + (temp, vb, {kn: d * s for kn, s in sign[k].items() if s}) for k, temp, vb, d in grid])
        typ = pool.map(_job, [base + (temp, vb) for temp in TEMPS for vb in VBUS])
        result["typical"] = {f"{temp:.0f}C {vb}V": r for (temp, vb), r in zip([(t_, v_) for t_ in TEMPS for v_ in VBUS], typ)}
        corners = {}
        for k in METRICS:
            mine = [(r[k], temp, vb) for (kk, temp, vb, d), r in zip(grid, runs) if kk == k]
            lo_, hi_ = min(mine), max(mine)
            tl, th = min(r[k] for r in typ), max(r[k] for r in typ)
            corners[k] = dict(min=lo_[0], max=hi_[0], min_at=lo_[1:], max_at=hi_[1:], typ_min=tl, typ_max=th)
            print(f"{k}: nominal {nominal[k]:.2f}; typical parts over temperature and supply {tl:.2f} to {th:.2f}; "
                  f"all limits stacked {lo_[0]:.2f} (at {lo_[1]:.0f} C, {lo_[2]} V) to {hi_[0]:.2f} (at {hi_[1]:.0f} C, {hi_[2]} V)")
        result["corners"] = corners
        ir = measure(*base, 25.0, VBUS[1], {(r, "ir"): 1 for r in WD_REFS if r[0] == "C"})[0]
        result["insulation_minimum"] = ir
        print("every capacitor at its guaranteed minimum insulation (25 C): " + ", ".join(f"{k} {ir[k]:.2f}" for k in METRICS))
    if "--json" in opt:
        json.dump(result, open(opt["--json"], "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
