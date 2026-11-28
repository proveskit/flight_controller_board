//! A* over (layer, cell, direction, vias used). The via budget is a state dimension, never a cost. A pair is searched
//! as its centre line: every move tests the two track cells beside it, and a layer change is one macro move.
use crate::grid::{simplify, Grid, NetPath, DX, DY};
use std::cmp::Ordering;
use std::collections::BinaryHeap;

#[derive(Clone, Debug)]
pub struct Params {
    pub turn: f32,
    pub minrun: i32,
    pub fat_minrun: i32,
    pub via_cost: f32,
    pub lc: [f32; 3],
    pub pen: f32,
    pub hard: bool,
    pub max_pops: u64,
}

impl Default for Params {
    fn default() -> Self {
        Params { turn: 0.3, minrun: 6, fat_minrun: 10, via_cost: 7.0, lc: [1.12, 1.0, 1.3], pen: 0.5, hard: false, max_pops: 40_000_000 }
    }
}

#[derive(Clone, Copy, Debug)]
pub struct Start {
    pub l: u8,
    pub i: i32,
    pub j: i32,
    pub d: u8,
    pub v: u8,
    pub cost: f32,
}

pub enum Goal<'a> {
    /// Window-dense: gdir bit d = an arrival in direction d ends the search (bit 8: no direction), gv = most vias used.
    Cells { gdir: &'a [u16], gv: &'a [u8] },
    /// Pair: the centre line may end anywhere within r cells of (ci, cj), at w per mm of distance left.
    Disc { ci: i32, cj: i32, r: i32, w: f32, lmask: u8, lbias: [f32; 3] },
}

pub struct Req<'a> {
    pub bit: u32,
    pub bit_b: u32,
    pub obj: u32,
    pub starts: &'a [Start],
    pub goal: Goal<'a>,
    pub win: (i32, i32, i32, i32),
    pub hbox: (i32, i32, i32, i32),
    pub maxv: u8,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct St {
    pub l: u8,
    pub i: i32,
    pub j: i32,
    pub d: u8,
    pub v: u8,
}

pub struct Found {
    pub cost: f32,
    pub states: Vec<St>,
    pub pops: u64,
}

/// The offset of the left track of a pair heading k (the right one is its negative).
#[inline]
pub fn off(k: usize) -> (i32, i32) {
    let s = if k % 2 == 0 { 4 } else { 3 };
    (-DY[k] * s, DX[k] * s)
}

/// A pair's layer change heading k, relative to the centre cell: both lines splay to vias 1.4 mm apart, run straight
/// through them and close again; the centre line advances `adv` cells. Polylines per side: in (old layer), out (new).
pub struct Macro {
    pub adv: i32,
    pub pin: [Vec<(i32, i32)>; 2],
    pub pout: [Vec<(i32, i32)>; 2],
    pub via: [(i32, i32); 2],
    pub cin: [Vec<(i32, i32)>; 2],
    pub cout: [Vec<(i32, i32)>; 2],
}

fn walk(pl: &[(i32, i32)]) -> Vec<(i32, i32)> {
    NetPath { segs: vec![(0, pl.to_vec())], vias: vec![] }.cells().into_iter().map(|c| (c.1, c.2)).collect()
}

pub fn macro_geom(k: usize) -> Macro {
    let u = (DX[k], DY[k]);
    let p = (-u.1, u.0);
    let at = |a: i32, b: i32| (a * u.0 + b * p.0, a * u.1 + b * p.1);
    let mk = |s: i32| -> (Vec<(i32, i32)>, Vec<(i32, i32)>, (i32, i32)) {
        if k % 2 == 0 {
            (vec![at(0, 4 * s), at(10, 14 * s), at(14, 14 * s)], vec![at(14, 14 * s), at(18, 14 * s), at(28, 4 * s), at(32, 4 * s)], at(14, 14 * s))
        } else {
            (vec![at(0, 3 * s), at(7, 10 * s), at(11, 10 * s)], vec![at(11, 10 * s), at(15, 10 * s), at(22, 3 * s), at(26, 3 * s)], at(11, 10 * s))
        }
    };
    let (ai, ao, va) = mk(1);
    let (bi, bo, vb) = mk(-1);
    Macro { adv: if k % 2 == 0 { 32 } else { 26 }, cin: [walk(&ai), walk(&bi)], cout: [walk(&ao), walk(&bo)], pin: [ai, bi], pout: [ao, bo], via: [va, vb] }
}

struct Item {
    f: f32,
    cnt: u64,
    s: u64,
    g: f32,
}
impl PartialEq for Item {
    fn eq(&self, o: &Self) -> bool {
        self.cmp(o) == Ordering::Equal
    }
}
impl Eq for Item {}
impl PartialOrd for Item {
    fn partial_cmp(&self, o: &Self) -> Option<Ordering> {
        Some(self.cmp(o))
    }
}
impl Ord for Item {
    fn cmp(&self, o: &Self) -> Ordering {
        o.f.partial_cmp(&self.f).unwrap().then(o.cnt.cmp(&self.cnt))
    }
}

#[inline]
fn pack(s: St, i0: i32, j0: i32) -> u64 {
    ((s.l as u64) << 32) | (((s.i - i0) as u64) << 20) | (((s.j - j0) as u64) << 8) | ((s.d as u64) << 4) | s.v as u64
}
#[inline]
fn unpack(s: u64, i0: i32, j0: i32) -> St {
    St { l: (s >> 32) as u8, i: ((s >> 20) & 0xFFF) as i32 + i0, j: ((s >> 8) & 0xFFF) as i32 + j0, d: ((s >> 4) & 0xF) as u8, v: (s & 0xF) as u8 }
}

const K_START: u16 = 7;
const K_STEP: u16 = 1;
const K_JUMP: u16 = 2;
const K_VIA: u16 = 3;
const K_MACRO: u16 = 4;

/// Costs and parents per state in 64 x 64 cell tiles, allocated when first touched.
struct Store {
    tw: i32,
    nv: usize,
    slot: Vec<u32>,
    g: Vec<Vec<f32>>,
    par: Vec<Vec<u16>>,
    i0: i32,
    j0: i32,
}
impl Store {
    fn new(win: (i32, i32, i32, i32), nv: usize) -> Store {
        let (tw, th) = ((win.2 - win.0) / 64 + 1, (win.3 - win.1) / 64 + 1);
        Store { tw, nv, slot: vec![0; (3 * tw * th) as usize], g: Vec::new(), par: Vec::new(), i0: win.0, j0: win.1 }
    }
    #[inline]
    fn at(&mut self, s: St) -> (usize, usize) {
        let (x, y) = (s.i - self.i0, s.j - self.j0);
        let t = (s.l as i32 * (self.slot.len() as i32 / 3) + (y >> 6) * self.tw + (x >> 6)) as usize;
        if self.slot[t] == 0 {
            let n = 4096 * 9 * self.nv;
            self.g.push(vec![f32::INFINITY; n]);
            self.par.push(vec![0u16; n]);
            self.slot[t] = self.g.len() as u32;
        }
        ((self.slot[t] - 1) as usize, ((((y & 63) * 64 + (x & 63)) as usize) * 9 + s.d as usize) * self.nv + s.v as usize)
    }
}

struct Ctx<'a> {
    g: &'a Grid,
    p: &'a Params,
    r: &'a Req<'a>,
    ww: i32,
    wh: i32,
}
impl<'a> Ctx<'a> {
    #[inline]
    fn inwin(&self, i: i32, j: i32) -> bool {
        i >= self.r.win.0 && j >= self.r.win.1 && i <= self.r.win.2 && j <= self.r.win.3
    }
    #[inline]
    fn gdir(&self, l: usize, i: i32, j: i32) -> (u16, u8) {
        match &self.r.goal {
            Goal::Cells { gdir, gv } => {
                if !self.inwin(i, j) {
                    return (0, 0);
                }
                let k = (l as i32 * self.ww * self.wh + (j - self.r.win.1) * self.ww + (i - self.r.win.0)) as usize;
                (gdir[k], gv[k])
            }
            _ => (0, 0),
        }
    }
    /// A track centre of the net `bit` on this cell: the cost it adds (length cost of one mm included as factor), or none.
    #[inline]
    fn cell(&self, l: usize, i: i32, j: i32, bit: u32) -> Option<(f32, f32)> {
        if !self.g.inside(i, j) {
            return None;
        }
        let k = self.g.ix(i, j);
        if self.g.sb[l][k] & bit != 0 {
            return None;
        }
        let o = self.g.oc[l][k];
        if o & (self.r.obj & !bit) != 0 {
            return None;
        }
        if self.g.own[l][k] & bit != 0 && self.gdir(l, i, j).0 == 0 {
            return None;
        }
        let f = (o & !self.r.obj).count_ones();
        if f > 0 && self.p.hard {
            return None;
        }
        Some((self.p.lc[l] * self.g.mult[l][k] * (1.0 + self.g.hist[l][k]), self.p.pen * f as f32))
    }
    #[inline]
    fn via(&self, i: i32, j: i32, bit: u32) -> Option<f32> {
        if !self.g.inside(i, j) {
            return None;
        }
        let k = self.g.ix(i, j);
        if self.g.sv[k] & bit != 0 || self.g.vd[k] & self.r.obj != 0 || self.g.ov[k] & (self.r.obj & !bit) != 0 {
            return None;
        }
        let f = ((self.g.ov[k] | self.g.vd[k]) & !self.r.obj).count_ones();
        if f > 0 && self.p.hard {
            return None;
        }
        Some(self.p.via_cost * (1.0 + self.g.histv[k]) + self.g.viac[k] + self.p.pen * 6.0 * f as f32)
    }
    /// Both lines of a pair whose centre is on (i, j) heading k: summed cost of one step of length sl.
    #[inline]
    fn fat(&self, l: usize, i: i32, j: i32, k: usize, sl: f32) -> Option<f32> {
        let o = off(k);
        let a = self.cell(l, i + o.0, j + o.1, self.r.bit)?;
        let b = self.cell(l, i - o.0, j - o.1, self.r.bit_b)?;
        Some(sl * (a.0 + b.0) + a.1 + b.1)
    }
    fn h(&self, i: i32, j: i32, hmin: f32) -> f32 {
        match &self.r.goal {
            Goal::Cells { .. } => {
                let b = self.r.hbox;
                let dx = if i < b.0 { b.0 - i } else if i > b.2 { i - b.2 } else { 0 };
                let dy = if j < b.1 { b.1 - j } else if j > b.3 { j - b.3 } else { 0 };
                (dx.max(dy) as f32 + 0.41421356 * dx.min(dy) as f32) * hmin
            }
            Goal::Disc { ci, cj, r, .. } => {
                let (dx, dy) = ((i - ci).abs(), (j - cj).abs());
                ((dx.max(dy) as f32 + 0.41421356 * dx.min(dy) as f32) - 1.09 * *r as f32).max(0.0) * hmin * 2.0
            }
        }
    }
}

pub fn search(g: &Grid, p: &Params, r: &Req) -> Option<Found> {
    let fat = r.bit_b != 0;
    let c = Ctx { g, p, r, ww: r.win.2 - r.win.0 + 1, wh: r.win.3 - r.win.1 + 1 };
    assert!(c.ww <= 4096 && c.wh <= 4096 && r.maxv < 16);
    let nv = r.maxv as usize + 1;
    let mut st = Store::new(r.win, nv);
    let hmin = 0.05 * p.lc.iter().cloned().fold(f32::INFINITY, f32::min);
    let mut heap: BinaryHeap<Item> = BinaryHeap::new();
    let mut cnt = 0u64;
    let (i0, j0) = (r.win.0, r.win.1);
    let macros: Vec<Macro> = if fat { (0..8).map(macro_geom).collect() } else { Vec::new() };
    for s in r.starts {
        if !c.inwin(s.i, s.j) || s.v > r.maxv {
            continue;
        }
        let s_ = St { l: s.l, i: s.i, j: s.j, d: s.d, v: s.v };
        let (t, o) = st.at(s_);
        if s.cost < st.g[t][o] {
            st.g[t][o] = s.cost;
            st.par[t][o] = K_START;
            heap.push(Item { f: s.cost + c.h(s.i, s.j, hmin), cnt, s: pack(s_, i0, j0), g: s.cost });
            cnt += 1;
        }
    }
    let mut pops = 0u64;
    let mut best: Option<(f32, St)> = None;
    macro_rules! relax {
        ($ns:expr, $cost:expr, $code:expr) => {{
            let ns: St = $ns;
            let (t, o) = st.at(ns);
            if $cost < st.g[t][o] {
                st.g[t][o] = $cost;
                st.par[t][o] = $code;
                heap.push(Item { f: $cost + c.h(ns.i, ns.j, hmin), cnt, s: pack(ns, i0, j0), g: $cost });
                cnt += 1;
            }
        }};
    }
    while let Some(it) = heap.pop() {
        if let Some((bf, _)) = best {
            if it.f >= bf {
                break;
            }
        }
        let s = unpack(it.s, i0, j0);
        let (t, o) = st.at(s);
        if it.g > st.g[t][o] {
            continue;
        }
        let (l, d) = (s.l as usize, s.d as usize);
        match &r.goal {
            Goal::Cells { .. } => {
                let (gd, gv) = c.gdir(l, s.i, s.j);
                if (gd & (1 << d) != 0 || (gd != 0 && st.par[t][o] == K_START)) && s.v <= gv {
                    best = Some((it.g, s));
                    break;
                }
            }
            Goal::Disc { ci, cj, r: rr, w, lmask, lbias } => {
                let d2 = (s.i - ci) * (s.i - ci) + (s.j - cj) * (s.j - cj);
                if d < 8 && d2 <= rr * rr && lmask & (1 << l) != 0 {
                    let fin = it.g + w * (d2 as f32).sqrt() * 0.05 + lbias[l];
                    if best.map_or(true, |b| fin < b.0) {
                        best = Some((fin, s));
                    }
                }
            }
        }
        pops += 1;
        if pops > p.max_pops {
            break;
        }
        let pcode = |kind: u16, pl: usize| kind | ((d as u16) << 3) | ((pl as u16) << 7);
        for k in 0..8usize {
            let (run, tc, kind) = if d == 8 {
                (if fat { p.fat_minrun } else { 1 }, 0.0, if fat { K_JUMP } else { K_STEP })
            } else {
                match (k + 8 - d) % 8 {
                    0 => (1, 0.0, K_STEP),
                    1 | 7 => (if fat { p.fat_minrun } else { p.minrun }, p.turn, K_JUMP),
                    _ => continue,
                }
            };
            let sl = 0.05 * if k % 2 == 1 { 1.41421356 } else { 1.0 };
            let mut cc = it.g + tc;
            let (mut a, mut e) = (s.i, s.j);
            let mut ok = true;
            if fat && kind == K_JUMP {
                // the corner: the centre cell with the new heading, and the outer line's run past the corner
                match c.fat(l, a, e, k, 0.0) {
                    Some(x) => cc += x,
                    None => continue,
                }
                if d < 8 {
                    let (oo, on) = (off(d), off(k));
                    for (sg, bit) in [(1, r.bit), (-1, r.bit_b)] {
                        for q in 1..=2 {
                            if c.cell(l, a + sg * oo.0 + q * DX[d], e + sg * oo.1 + q * DY[d], bit).is_none() || c.cell(l, a + sg * on.0 - q * DX[k], e + sg * on.1 - q * DY[k], bit).is_none() {
                                ok = false;
                            }
                        }
                    }
                    if !ok {
                        continue;
                    }
                }
            }
            for _ in 0..run {
                a += DX[k];
                e += DY[k];
                if !c.inwin(a, e) {
                    ok = false;
                    break;
                }
                if fat {
                    match c.fat(l, a, e, k, sl) {
                        Some(x) => cc += x,
                        None => {
                            ok = false;
                            break;
                        }
                    }
                } else {
                    match c.cell(l, a, e, r.bit) {
                        Some((m, pn)) => cc += sl * m + pn,
                        None => {
                            ok = false;
                            break;
                        }
                    }
                }
            }
            if ok {
                relax!(St { l: s.l, i: a, j: e, d: k as u8, v: s.v }, cc, pcode(kind, l));
            }
        }
        if s.v < r.maxv {
            if !fat {
                if let Some(vc) = c.via(s.i, s.j, r.bit) {
                    for l2 in 0..3usize {
                        if l2 == l {
                            continue;
                        }
                        if c.cell(l2, s.i, s.j, r.bit).is_some() {
                            relax!(St { l: l2 as u8, i: s.i, j: s.j, d: 8, v: s.v + 1 }, it.g + vc, pcode(K_VIA, l));
                        }
                    }
                }
            } else if d < 8 {
                let m = &macros[d];
                let (ti, tj) = (s.i + m.adv * DX[d], s.j + m.adv * DY[d]);
                let bits = [r.bit, r.bit_b];
                let vc: Option<f32> = (0..2).map(|q| c.via(s.i + m.via[q].0, s.j + m.via[q].1, bits[q])).sum();
                if let (true, Some(vc)) = (c.inwin(ti, tj), vc) {
                    let sl = 0.05 * 1.2;
                    for l2 in 0..3usize {
                        if l2 == l {
                            continue;
                        }
                        let mut cc = Some(it.g + vc);
                        for q in 0..2 {
                            for (cells, ll) in [(&m.cin[q], l), (&m.cout[q], l2)] {
                                for &(x, y) in cells.iter() {
                                    cc = match (cc, c.cell(ll, s.i + x, s.j + y, bits[q])) {
                                        (Some(v), Some((mm, pn))) => Some(v + sl * mm + pn),
                                        _ => None,
                                    };
                                }
                            }
                        }
                        if let Some(cc) = cc {
                            relax!(St { l: l2 as u8, i: ti, j: tj, d: s.d, v: s.v + 1 }, cc, pcode(K_MACRO, l));
                        }
                    }
                }
            }
        }
    }
    let (cost, end) = best?;
    let mut states = vec![end];
    let mut s = end;
    loop {
        let (t, o) = st.at(s);
        let code = st.par[t][o];
        let (kind, pd, pl) = (code & 7, ((code >> 3) & 15) as u8, ((code >> 7) & 3) as u8);
        let k = s.d as usize;
        s = match kind {
            K_START => break,
            K_STEP => St { l: s.l, i: s.i - DX[k], j: s.j - DY[k], d: pd, v: s.v },
            K_JUMP => {
                let n = if fat { p.fat_minrun } else { p.minrun };
                St { l: s.l, i: s.i - n * DX[k], j: s.j - n * DY[k], d: pd, v: s.v }
            }
            K_VIA => St { l: pl, i: s.i, j: s.j, d: pd, v: s.v - 1 },
            K_MACRO => {
                let n = macro_geom(k).adv;
                St { l: pl, i: s.i - n * DX[k], j: s.j - n * DY[k], d: pd, v: s.v - 1 }
            }
            _ => unreachable!("parent code"),
        };
        states.push(s);
    }
    states.reverse();
    Some(Found { cost, states, pops })
}

/// A single net's states as copper.
pub fn single_path(states: &[St]) -> NetPath {
    let mut p = NetPath { segs: vec![(states[0].l, vec![(states[0].i, states[0].j)])], vias: vec![] };
    for w in states.windows(2) {
        if w[1].l != w[0].l {
            p.vias.push((w[1].i, w[1].j));
            p.segs.push((w[1].l, vec![(w[1].i, w[1].j)]));
        } else {
            p.segs.last_mut().unwrap().1.push((w[1].i, w[1].j));
        }
    }
    for s in &mut p.segs {
        s.1 = simplify(&s.1);
    }
    p
}

fn meet(a: (i32, i32), k1: usize, b: (i32, i32), k2: usize) -> (i32, i32) {
    let (u, w) = ((DX[k1], DY[k1]), (DX[k2], DY[k2]));
    let den = u.0 * w.1 - u.1 * w.0;
    if den == 0 {
        return b;
    }
    let num = (b.0 - a.0) * w.1 - (b.1 - a.1) * w.0;
    assert!(num % den == 0, "offset corner off the lattice");
    let t = num / den;
    (a.0 + t * u.0, a.1 + t * u.1)
}

/// A pair's centre-line states as the two lines' copper: [left, right]. Each starts and ends beside the centre line's
/// ends, 0.2 mm to each side.
pub fn pair_paths(states: &[St]) -> [NetPath; 2] {
    let mut out = [NetPath::default(), NetPath::default()];
    for (q, sg) in [(0usize, 1i32), (1, -1)] {
        let o = |k: usize| (sg * off(k).0, sg * off(k).1);
        let mut pl: Vec<(i32, i32)> = Vec::new();
        let mut layer = states[0].l;
        let mut head: Option<usize> = None;
        let mut run0 = 0usize; // index in pl of the vertex the straight run in hand starts on
        for w in states.windows(2) {
            let (a, b) = (w[0], w[1]);
            let k = b.d as usize;
            if b.l != a.l {
                let m = macro_geom(k);
                pl.truncate(run0 + 1);
                pl.extend(m.pin[q].iter().map(|p| (a.i + p.0, a.j + p.1)));
                out[q].segs.push((layer, simplify(&pl)));
                out[q].vias.push((a.i + m.via[q].0, a.j + m.via[q].1));
                layer = b.l;
                pl = m.pout[q].iter().map(|p| (a.i + p.0, a.j + p.1)).collect();
                run0 = pl.len() - 2;
                head = Some(k);
                continue;
            }
            match head {
                None => pl.push((a.i + o(k).0, a.j + o(k).1)),
                Some(h) if h != k => {
                    // the corner of the offset line, in place of the point beside the centre line's corner
                    let v = meet((a.i + o(h).0, a.j + o(h).1), h, (a.i + o(k).0, a.j + o(k).1), k);
                    pl.truncate(run0 + 1);
                    pl.push(v);
                    run0 = pl.len() - 1;
                }
                _ => pl.truncate(run0 + 1),
            }
            pl.push((b.i + o(k).0, b.j + o(k).1));
            head = Some(k);
        }
        out[q].segs.push((layer, simplify(&pl)));
    }
    out
}
