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
    /// Weight of the distance left in the search order: over 1 it finds a way sooner and may miss the cheapest.
    pub hw: f32,
    /// Prune states that cannot end within the via limit (the via lower bound map).
    pub vbound: bool,
    /// Price every free cell by its layer's length cost only (no history, claims or switching nearby): the reach
    /// floods bound a way by its length, and a price would shrink them where the board is busy.
    pub plain: bool,
    /// Price of a cell beside the net's own copper (see `cell`).
    pub own_near: f32,
}

impl Default for Params {
    fn default() -> Self {
        Params { turn: 0.3, minrun: 6, fat_minrun: 10, via_cost: 7.0, lc: [1.12, 1.0, 1.3], pen: 0.5, hard: false, max_pops: 40_000_000, hw: 1.0, vbound: true, plain: false, own_near: 0.0 }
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
    /// Pair: the centre line may end wherever both lines have a way on to their pads: its cost and vias come from the
    /// two reach maps (left line, right line), and the vias count against vmax.
    Ends { ra: &'a Reach, rb: &'a Reach, lmask: u8, w: f32 },
    /// No goal: every state cheaper than the bound is settled (the reach map of an end).
    Flood { max: f32 },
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

/// What it costs, and how many vias, to go on from a cell to the pads of one end: dense over a window.
pub struct Reach {
    pub win: (i32, i32, i32, i32),
    pub cost: Vec<f32>,
    pub v: Vec<u8>,
}
impl Reach {
    #[inline]
    pub fn at(&self, l: usize, i: i32, j: i32) -> Option<(f32, u8)> {
        if i < self.win.0 || j < self.win.1 || i > self.win.2 || j > self.win.3 {
            return None;
        }
        let w = self.win.2 - self.win.0 + 1;
        let k = (l as i32 * w * (self.win.3 - self.win.1 + 1) + (j - self.win.1) * w + (i - self.win.0)) as usize;
        if self.cost[k].is_finite() {
            Some((self.cost[k], self.v[k]))
        } else {
            None
        }
    }
}

pub struct Found {
    pub reach: Option<Reach>,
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

/// Costs and parents per state in 32 x 32 cell tiles, allocated when first touched.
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
        let (tw, th) = ((win.2 - win.0) / 32 + 1, (win.3 - win.1) / 32 + 1);
        Store { tw, nv, slot: vec![0; (3 * tw * th) as usize], g: Vec::new(), par: Vec::new(), i0: win.0, j0: win.1 }
    }
    #[inline]
    fn at(&mut self, s: St) -> (usize, usize) {
        let (x, y) = (s.i - self.i0, s.j - self.j0);
        let t = (s.l as i32 * (self.slot.len() as i32 / 3) + (y >> 5) * self.tw + (x >> 5)) as usize;
        if self.slot[t] == 0 {
            let n = 1024 * 9 * self.nv;
            self.g.push(vec![f32::INFINITY; n]);
            self.par.push(vec![0u16; n]);
            self.slot[t] = self.g.len() as u32;
        }
        ((self.slot[t] - 1) as usize, ((((y & 31) * 32 + (x & 31)) as usize) * 9 + s.d as usize) * self.nv + s.v as usize)
    }
}

struct Ctx<'a> {
    /// Per layer and window cell: the cost left to a goal in the relaxed problem (single steps, any turn, no via limit).
    hmap: Vec<f32>,
    hcap: f32,
    /// Per layer and window cell: the fewest vias any way from it to a goal still needs (the goal's own share
    /// included). A state whose vias plus this exceed the limit can never end: it is not searched.
    vlb: Vec<u8>,
    macros: Vec<Macro>,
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
        if self.p.plain {
            return Some((self.p.lc[l], 0.0));
        }
        // beside its own net's copper (inside that copper's clearance disc, not on its centre line): electrically one
        // net, but a second line run there doubles the copper and leaves ends a grid step apart (f1: 23 joints the
        // angle gate refuses). A tee crosses a few such cells; a run alongside pays for every one.
        let near_own = if o & bit != 0 && self.g.own[l][k] & bit == 0 { self.p.own_near } else { 0.0 };
        Some((self.p.lc[l] * self.g.mult[l][k] * (1.0 + self.g.hist[l][k]), self.p.pen * f as f32 + near_own))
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
        if self.p.plain {
            return Some(self.p.via_cost);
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
    #[inline]
    fn wk(&self, l: usize, i: i32, j: i32) -> usize {
        (l as i32 * self.ww * self.wh + (j - self.r.win.1) * self.ww + (i - self.r.win.0)) as usize
    }
    #[inline]
    fn h(&self, l: usize, i: i32, j: i32) -> f32 {
        if self.hmap.is_empty() {
            return 0.0;
        }
        let v = self.hmap[self.wk(l, i, j)].min(self.hcap);
        v * self.p.hw
    }
    /// A goal cell: the vias its end still adds (the most a state there may have used is `maxv` less this).
    fn seed(&self, l: usize, i: i32, j: i32) -> Option<u8> {
        match &self.r.goal {
            Goal::Cells { .. } => {
                let (gd, gv) = self.gdir(l, i, j);
                if gd != 0 { Some(self.r.maxv.saturating_sub(gv)) } else { None }
            }
            Goal::Ends { ra, rb, lmask, .. } => {
                if lmask & (1 << l) == 0 {
                    return None;
                }
                (0..8).filter_map(|d| {
                    let o = off(d);
                    match (ra.at(l, i + o.0, j + o.1), rb.at(l, i - o.0, j - o.1)) {
                        (Some((_, va)), Some((_, vb))) => Some(va.max(vb)),
                        _ => None,
                    }
                }).min()
            }
            Goal::Flood { .. } => None,
        }
    }
    /// The price of entering a cell in the relaxed problem: a single line's cell, or for a pair the cheapest heading
    /// whose two track cells are both free (each part priced at its own cheapest heading).
    #[inline]
    fn price(&self, l: usize, i: i32, j: i32) -> Option<(f32, f32)> {
        if self.r.bit_b == 0 {
            return self.cell(l, i, j, self.r.bit);
        }
        let mut best: Option<(f32, f32)> = None;
        for k in 0..8 {
            let o = off(k);
            if let (Some(a), Some(b)) = (self.cell(l, i + o.0, j + o.1, self.r.bit), self.cell(l, i - o.0, j - o.1, self.r.bit_b)) {
                best = Some(match best {
                    None => (a.0 + b.0, a.1 + b.1),
                    Some(x) => (x.0.min(a.0 + b.0), x.1.min(a.1 + b.1)),
                });
            }
        }
        best
    }
    /// The via lower bound: a 0-1 sweep backward from the goal cells over every cell a move can enter, a via (or a
    /// pair's macro, landing anywhere it can) adding one.
    fn via_bound(&mut self) {
        let per = (self.ww * self.wh) as usize;
        let n = 3 * per;
        let mut d = vec![u8::MAX; n];
        let mut free = vec![0u8; n]; // 0 unknown, 1 free, 2 blocked
        let mut dq: std::collections::VecDeque<u32> = std::collections::VecDeque::new();
        let w = self.r.win;
        // a start may stand on the object's own copper (a pair's line end): the search leaves it whatever it holds
        for s in self.r.starts {
            if self.inwin(s.i, s.j) {
                free[self.wk(s.l as usize, s.i, s.j)] = 1;
            }
        }
        for l in 0..3usize {
            for j in w.1..=w.3 {
                for i in w.0..=w.2 {
                    if let Some(e) = self.seed(l, i, j) {
                        let k = self.wk(l, i, j);
                        d[k] = e;
                        dq.push_back(k as u32);
                    }
                }
            }
        }
        let fat = self.r.bit_b != 0;
        while let Some(k) = dq.pop_front() {
            let k = k as usize;
            let x = d[k];
            let (l, rest) = (k / per, (k % per) as i32);
            let (i, j) = (rest % self.ww + w.0, rest / self.ww + w.1);
            let mut free_at = |s: &Self, l: usize, a: i32, e: i32| -> bool {
                let ku = s.wk(l, a, e);
                if free[ku] == 0 {
                    free[ku] = if s.price(l, a, e).is_some() { 1 } else { 2 };
                }
                free[ku] == 1
            };
            for q in 0..8 {
                let (a, e) = (i - DX[q], j - DY[q]);
                if !self.inwin(a, e) {
                    continue;
                }
                let ku = self.wk(l, a, e);
                if d[ku] > x && free_at(self, l, a, e) {
                    d[ku] = x;
                    dq.push_front(ku as u32);
                }
            }
            if x == u8::MAX - 1 {
                continue;
            }
            if !fat {
                if self.via(i, j, self.r.bit).is_some() {
                    for l2 in 0..3 {
                        let ku = self.wk(l2, i, j);
                        if l2 != l && d[ku] > x + 1 && free_at(self, l2, i, j) {
                            d[ku] = x + 1;
                            dq.push_back(ku as u32);
                        }
                    }
                }
            } else {
                for dd in 0..8 {
                    let m = &self.macros[dd];
                    let (a, e) = (i - m.adv * DX[dd], j - m.adv * DY[dd]);
                    if !self.inwin(a, e) {
                        continue;
                    }
                    if self.via(a + m.via[0].0, e + m.via[0].1, self.r.bit).is_none() || self.via(a + m.via[1].0, e + m.via[1].1, self.r.bit_b).is_none() {
                        continue;
                    }
                    for l2 in 0..3 {
                        let ku = self.wk(l2, a, e);
                        if l2 != l && d[ku] > x + 1 && free_at(self, l2, a, e) {
                            d[ku] = x + 1;
                            dq.push_back(ku as u32);
                        }
                    }
                }
            }
        }
        self.vlb = d;
    }
    #[inline]
    fn can_end(&self, s: &St) -> bool {
        if self.vlb.is_empty() || !self.inwin(s.i, s.j) {
            return true;
        }
        let b = self.vlb[self.wk(s.l as usize, s.i, s.j)];
        b != u8::MAX && s.v as u32 + b as u32 <= self.r.maxv as u32
    }
    /// The relaxed distance map, backward from the goal cells: Dijkstra over (layer, cell) with this search's own cell
    /// and via prices. It stops a little past the first start it settles; what it did not reach keeps that bound.
    /// False when no start is reached at all.
    fn relaxed(&mut self) -> bool {
        let n = (3 * self.ww * self.wh) as usize;
        let mut d = vec![f32::INFINITY; n];
        let mut heap: BinaryHeap<(std::cmp::Reverse<u64>, u32)> = BinaryHeap::new();
        let key = |v: f32| std::cmp::Reverse((v as f64 * 1e4) as u64);
        let w = self.r.win;
        let mut is_start = vec![false; n];
        let mut sb = (i32::MAX, i32::MAX, i32::MIN, i32::MIN);
        for s in self.r.starts {
            if self.inwin(s.i, s.j) {
                let k = self.wk(s.l as usize, s.i, s.j);
                is_start[k] = true;
                sb = (sb.0.min(s.i), sb.1.min(s.j), sb.2.max(s.i), sb.3.max(s.j));
            }
        }
        // the sweep is aimed at the starts: a cell is settled in the order of its distance plus what is left to them
        let lcmin = 0.05 * self.p.lc.iter().cloned().fold(f32::INFINITY, f32::min);
        let hs = |i: i32, j: i32| -> f32 {
            let dx = if i < sb.0 { sb.0 - i } else if i > sb.2 { i - sb.2 } else { 0 };
            let dy = if j < sb.1 { sb.1 - j } else if j > sb.3 { j - sb.3 } else { 0 };
            (dx.max(dy) as f32 + 0.41421356 * dx.min(dy) as f32) * lcmin
        };
        for l in 0..3usize {
            for j in w.1..=w.3 {
                for i in w.0..=w.2 {
                    if self.seed(l, i, j).is_some() {
                        let k = self.wk(l, i, j);
                        d[k] = 0.0;
                        heap.push((key(hs(i, j)), k as u32));
                    }
                }
            }
        }
        let mut bound = f32::INFINITY;
        let per = (self.ww * self.wh) as usize;
        while let Some((std::cmp::Reverse(kd), k)) = heap.pop() {
            let k = k as usize;
            let dv = d[k];
            let (l, rest) = (k / per, (k % per) as i32);
            let (i, j) = (rest % self.ww + w.0, rest / self.ww + w.1);
            if kd > key(dv + hs(i, j)).0 {
                continue;
            }
            if dv + hs(i, j) > bound {
                break;
            }
            if is_start[k] && bound.is_infinite() {
                bound = dv * 1.15 + 2.0;
            }
            // the price of entering this cell, paid by whoever steps onto it
            let (m, pn) = match self.price(l, i, j) {
                Some(x) => x,
                None => {
                    if dv > 0.0 {
                        continue;
                    }
                    (self.p.lc[l], 0.0)
                }
            };
            for q in 0..8 {
                let (a, e) = (i - DX[q], j - DY[q]);
                if !self.inwin(a, e) {
                    continue;
                }
                let sl = 0.05 * if q % 2 == 1 { 1.41421356 } else { 1.0 };
                // a pair steps in heading q only where its two lines beside that heading are free
                let nd = if self.r.bit_b == 0 || dv == 0.0 {
                    dv + sl * m + pn
                } else {
                    match self.fat(l, i, j, q, sl) {
                        Some(x) => dv + x,
                        None => continue,
                    }
                };
                let ku = self.wk(l, a, e);
                if nd < d[ku] {
                    d[ku] = nd;
                    heap.push((key(nd + hs(a, e)), ku as u32));
                }
            }
            if self.r.bit_b == 0 {
                if let Some(vc) = self.via(i, j, self.r.bit) {
                    for l2 in 0..3 {
                        if l2 != l {
                            let ku = self.wk(l2, i, j);
                            if dv + vc < d[ku] {
                                d[ku] = dv + vc;
                                heap.push((key(dv + vc + hs(i, j)), ku as u32));
                            }
                        }
                    }
                }
            } else {
                // a pair changes layer by its macro: it lands `adv` cells on, so the way back starts that far behind
                for dd in 0..8 {
                    let m = &self.macros[dd];
                    let (a, e) = (i - m.adv * DX[dd], j - m.adv * DY[dd]);
                    if !self.inwin(a, e) {
                        continue;
                    }
                    if let (Some(va), Some(vb)) = (self.via(a + m.via[0].0, e + m.via[0].1, self.r.bit), self.via(a + m.via[1].0, e + m.via[1].1, self.r.bit_b)) {
                        let nd = dv + va + vb;
                        for l2 in 0..3 {
                            let ku = self.wk(l2, a, e);
                            if l2 != l && nd < d[ku] {
                                d[ku] = nd;
                                heap.push((key(nd + hs(a, e)), ku as u32));
                            }
                        }
                    }
                }
            }
        }
        self.hcap = bound;
        self.hmap = d;
        bound.is_finite()
    }
}

thread_local! {
    /// Why the last search on this thread found no way.
    pub static WHY: std::cell::RefCell<String> = std::cell::RefCell::new(String::new());
}

fn why(s: String) {
    if std::env::var("NROUTE_DEBUG").is_ok() {
        eprintln!("    no way: {}", s);
    }
    WHY.with(|w| *w.borrow_mut() = s);
}

pub fn last_why() -> String {
    WHY.with(|w| w.borrow().clone())
}

pub fn search(g: &Grid, p: &Params, r: &Req) -> Option<Found> {
    let fat = r.bit_b != 0;
    let (ww, wh) = (r.win.2 - r.win.0 + 1, r.win.3 - r.win.1 + 1);
    let mut c = Ctx { hmap: Vec::new(), hcap: 0.0, vlb: Vec::new(), macros: (0..8).map(macro_geom).collect(), g, p, r, ww, wh };
    if !matches!(r.goal, Goal::Flood { .. }) {
        if !c.relaxed() {
            why("walled: no start reaches the goal even without the turn rule and the via limit".into());
            return None;
        }
        if p.vbound {
            c.via_bound();
            if !r.starts.iter().any(|s| c.can_end(&St { l: s.l, i: s.i, j: s.j, d: s.d, v: s.v })) {
                why("no start can reach the goal within the via limit, whatever the way".into());
                return None;
            }
        }
    }
    assert!(c.ww <= 4096 && c.wh <= 4096 && r.maxv < 16);
    let nv = r.maxv as usize + 1;
    let mut st = Store::new(r.win, nv);
    let mut heap: BinaryHeap<Item> = BinaryHeap::new();
    let mut cnt = 0u64;
    let (i0, j0) = (r.win.0, r.win.1);
    let macros: Vec<Macro> = if fat { (0..8).map(macro_geom).collect() } else { Vec::new() };
    for s in r.starts {
        if !c.inwin(s.i, s.j) || s.v > r.maxv || !c.can_end(&St { l: s.l, i: s.i, j: s.j, d: s.d, v: s.v }) {
            continue;
        }
        let s_ = St { l: s.l, i: s.i, j: s.j, d: s.d, v: s.v };
        let (t, o) = st.at(s_);
        if s.cost < st.g[t][o] {
            st.g[t][o] = s.cost;
            st.par[t][o] = K_START;
            heap.push(Item { f: s.cost + c.h(s.l as usize, s.i, s.j), cnt, s: pack(s_, i0, j0), g: s.cost });
            cnt += 1;
        }
    }
    let mut pops = 0u64;
    let (mut ends_refused, mut ends_heading) = (0u64, 0u64);
    let mut best: Option<(f32, St)> = None;
    let mut closest = (f32::INFINITY, St { l: 0, i: 0, j: 0, d: 0, v: 0 });
    macro_rules! relax {
        ($ns:expr, $cost:expr, $code:expr) => {{
            let ns: St = $ns;
            let (t, o) = st.at(ns);
            // a state reached as cheaply with fewer vias makes this one useless
            let lo = o - ns.v as usize;
            if $cost < st.g[t][o] && !(lo..o).any(|q| st.g[t][q] <= $cost) && c.can_end(&ns) {
                st.g[t][o] = $cost;
                st.par[t][o] = $code;
                heap.push(Item { f: $cost + c.h(ns.l as usize, ns.i, ns.j), cnt, s: pack(ns, i0, j0), g: $cost });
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
        let (t, o_ix) = st.at(s);
        if it.g > st.g[t][o_ix] {
            continue;
        }
        let o = o_ix;
        let (l, d) = (s.l as usize, s.d as usize);
        match &r.goal {
            Goal::Cells { .. } => {
                let (gd, gv) = c.gdir(l, s.i, s.j);
                if (gd & (1 << d) != 0 || (gd != 0 && st.par[t][o] == K_START)) && s.v <= gv {
                    best = Some((it.g, s));
                    break;
                }
            }
            Goal::Ends { ra, rb, lmask, w } => {
                if d < 8 && lmask & (1 << l) != 0 {
                    let o = off(d);
                    if let (Some((ca, va)), Some((cb, vb))) = (ra.at(l, s.i + o.0, s.j + o.1), rb.at(l, s.i - o.0, s.j - o.1)) {
                        let fin = it.g + w * (ca + cb);
                        if s.v + va.max(vb) <= r.maxv && st.par[t][o_ix] != K_START && best.map_or(true, |b| fin < b.0) {
                            best = Some((fin, s));
                        } else {
                            ends_refused += 1;
                        }
                    } else if c.seed(l, s.i, s.j).is_some() {
                        ends_heading += 1;
                    }
                }
            }
            Goal::Flood { max } => {
                // the bound is on the way's length: a via's price does not shorten it
                if it.g - s.v as f32 * p.via_cost > *max {
                    continue;
                }
            }
        }
        pops += 1;
        let hh = it.f - it.g;
        if hh < closest.0 {
            closest = (hh, s);
        }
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
    if let Goal::Flood { .. } = r.goal {
        // the cheapest state per cell and layer
        let n = (3 * c.ww * c.wh) as usize;
        let mut reach = Reach { win: r.win, cost: vec![f32::INFINITY; n], v: vec![0; n] };
        let per = (st.slot.len() / 3) as i32;
        for (t, &sl) in st.slot.iter().enumerate() {
            if sl == 0 {
                continue;
            }
            let (l, rest) = (t as i32 / per, t as i32 % per);
            let (ty, tx) = (rest / st.tw, rest % st.tw);
            let g = &st.g[(sl - 1) as usize];
            for cy in 0..32 {
                for cx in 0..32 {
                    let (x, y) = (tx * 32 + cx, ty * 32 + cy);
                    if x >= c.ww || y >= c.wh {
                        continue;
                    }
                    let b0 = ((cy * 32 + cx) as usize) * 9 * nv;
                    let k = (l * c.ww * c.wh + y * c.ww + x) as usize;
                    for q in 0..9 * nv {
                        if g[b0 + q] < reach.cost[k] {
                            reach.cost[k] = g[b0 + q];
                            reach.v[k] = (q % nv) as u8;
                        }
                    }
                }
            }
        }
        return Some(Found { reach: Some(reach), cost: 0.0, states: vec![], pops });
    }
    if best.is_none() && std::env::var("NROUTE_DEBUG").is_ok() && fat {
        eprintln!("    pair end: {} states on an end refused (vias or the first move), {} on an end cell with the wrong heading", ends_refused, ends_heading);
        if let Goal::Ends { ra, rb, lmask, .. } = &r.goal {
            let (mut n_end, mut n_enter, mut n_v) = (0, 0, 0);
            for l in 0..3usize {
                if lmask & (1 << l) == 0 { continue; }
                for j in r.win.1..=r.win.3 {
                    for i in r.win.0..=r.win.2 {
                        for d in 0..8 {
                            let o = off(d);
                            if let (Some((_, va)), Some((_, vb))) = (ra.at(l, i + o.0, j + o.1), rb.at(l, i - o.0, j - o.1)) {
                                n_end += 1;
                                if c.fat(l, i, j, d, 0.0).is_some() {
                                    n_enter += 1;
                                    if va.max(vb) <= r.maxv { n_v += 1; }
                                }
                            }
                        }
                    }
                }
            }
            eprintln!("    pair end cells (cell, heading): {} with both ways out, {} of them enterable, {} within the via limit", n_end, n_enter, n_v);
            let s = closest.1;
            let l = s.l as usize;
            eprintln!("    closest state heading {} vias {}", s.d, s.v);
            for k in 0..8usize {
                let (a, e) = (s.i + DX[k], s.j + DY[k]);
                let o = off(k);
                eprintln!("      step {}: fat {:?} left {:?} right {:?} seed {:?} ra {:?} rb {:?} h {:.2}", k, c.fat(l, a, e, k, 0.05).is_some(), c.cell(l, a + o.0, e + o.1, r.bit).is_some(), c.cell(l, a - o.0, e - o.1, r.bit_b).is_some(), c.seed(l, a, e), ra.at(l, a + o.0, e + o.1).map(|x| x.1), rb.at(l, a - o.0, e - o.1).map(|x| x.1), c.h(l, a, e));
            }
        }
    }
    if best.is_none() {
        let at = format!("layer {} ({:.2}, {:.2}) with {} vias used", closest.1.l, 99.0 + closest.1.i as f32 * 0.05, 96.0 + closest.1.j as f32 * 0.05, closest.1.v);
        why(if pops > p.max_pops {
            format!("search effort ran out ({} states); closest at {}, {:.1} left", p.max_pops, at, closest.0)
        } else if closest.0 < 0.5 {
            format!("the goal copper is reached, but only with more vias than the limit leaves there; at {}", at)
        } else {
            format!("every way inside the window and the via limit ends short of the goal; closest at {}, {:.1} left", at, closest.0)
        });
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
    Some(Found { reach: None, cost, states, pops })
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
