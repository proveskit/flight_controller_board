//! The net stages' A* (maze_route.py n_search) and the per-cell checks under it, for ctypes.
//!
//! The acceptance bar is the same board as the Python search, bit for bit: every float expression below keeps the
//! Python operand order, `**` goes through the C library's pow (it is not x*x in the last bit), math.hypot is
//! CPython 3.9's own vector_norm, round() is round-half-even, and the heap pops in heapq's tuple order
//! (f, counter, state). Whatever needs pcbnew or a Python cache stays in Python and is reached by callback.
#![allow(clippy::too_many_arguments, clippy::missing_safety_doc, static_mut_refs)]

use std::cmp::Ordering;
use std::collections::{BinaryHeap, HashMap, HashSet};
use std::hash::{BuildHasherDefault, Hasher};

const DIRS: [(i32, i32); 8] = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)];
const NONE: u64 = u64::MAX;

#[derive(Default)]
pub struct Mix(u64);
impl Hasher for Mix {
    fn finish(&self) -> u64 {
        self.0
    }
    fn write(&mut self, bytes: &[u8]) {
        for b in bytes {
            self.0 = (self.0 ^ *b as u64).wrapping_mul(0x100000001b3);
        }
    }
    fn write_u64(&mut self, v: u64) {
        let x = (v ^ (v >> 29)).wrapping_mul(0x9E3779B97F4A7C15);
        self.0 = x ^ (x >> 32);
    }
}
type Fast = BuildHasherDefault<Mix>;

type PowFn = unsafe extern "C" fn(f64, f64) -> f64;

/// The obstacle maps of maze_route.py, by address: the arrays stay Python's and are read in place.
#[repr(C)]
#[derive(Clone, Copy)]
pub struct Maps {
    x0: f64,
    y0: f64,
    r: f64,
    g: f64,
    nx: i32,
    ny: i32,
    cl: [*const i32; 3],
    cu: [*const i32; 3],
    tk: [*const i32; 3],
    padf: [*const u8; 3],
    ovr: [*const u8; 3],
    slots: [*const i32; 3],
    nogo: [*const u8; 3],
    l5keep: *const i32,
    pow: PowFn,
}

static mut MAPS: Option<Maps> = None;
static mut SLOT_NETS: Vec<Vec<i32>> = Vec::new();

/// The layout of Maps, Search, Tee and Land and the meaning of their fields: maze_rs_glue.ABI must equal it.
/// Raise both when a field is added, moved or given another meaning (2: Search.maxvia).
#[no_mangle]
pub extern "C" fn mz_abi() -> i32 {
    2
}

#[no_mangle]
pub unsafe extern "C" fn mz_set_maps(m: *const Maps) {
    MAPS = Some(*m);
}

/// SLOT_NETS[idx] = nets; called where Python appends to its list (index 0 is the empty set).
#[no_mangle]
pub unsafe extern "C" fn mz_slot_nets(idx: i32, nets: *const i32, n: i32) -> i32 {
    if idx as usize != SLOT_NETS.len() {
        return -1;
    }
    SLOT_NETS.push(sl(nets, n as usize).to_vec());
    0
}

struct Fault;

/// A Python array as a slice (an empty array may come as a null address).
#[inline]
unsafe fn sl<'a, T>(p: *const T, n: usize) -> &'a [T] {
    if n == 0 || p.is_null() {
        &[]
    } else {
        std::slice::from_raw_parts(p, n)
    }
}

impl Maps {
    #[inline]
    fn n(&self) -> i64 {
        self.nx as i64 * self.ny as i64
    }
    /// maze_route.K
    #[inline]
    fn k(&self, x: f64, y: f64) -> i32 {
        let i = ((x - self.x0) / self.r).round_ties_even();
        let j = ((y - self.y0) / self.r).round_ties_even();
        if i >= 0.0 && i < self.nx as f64 && j >= 0.0 && j < self.ny as f64 {
            (j as i64 * self.nx as i64 + i as i64) as i32
        } else {
            -1
        }
    }
    /// A Python sequence index: negative counts from the end, out of range is an IndexError.
    #[inline]
    fn at(&self, k: i64) -> Result<usize, Fault> {
        let n = self.n();
        let k = if k < 0 { k + n } else { k };
        if k < 0 || k >= n {
            Err(Fault)
        } else {
            Ok(k as usize)
        }
    }
    /// Python's v ** 2: float_pow hands the C library |v| and 2.0.
    #[inline]
    unsafe fn sq(&self, v: f64) -> f64 {
        (self.pow)(v.abs(), 2.0)
    }
}

/// CPython 3.9 math.hypot of two values (mathmodule.c vector_norm).
fn hypot(a: f64, b: f64) -> f64 {
    let (x, y) = (a.abs(), b.abs());
    let mut max = 0.0;
    if x > max {
        max = x;
    }
    if y > max {
        max = y;
    }
    if max.is_infinite() {
        return max;
    }
    if x.is_nan() || y.is_nan() {
        return f64::NAN;
    }
    if max == 0.0 {
        return max;
    }
    let (mut csum, mut frac) = (1.0f64, 0.0f64);
    for v in [x, y] {
        let q = v / max;
        let q = q * q;
        let old = csum;
        csum += q;
        frac += (old - csum) + q;
    }
    max * (csum - 1.0 + frac).sqrt()
}

#[no_mangle]
pub extern "C" fn mz_test_hypot(a: f64, b: f64) -> f64 {
    hypot(a, b)
}

#[no_mangle]
pub unsafe extern "C" fn mz_test_k(x: f64, y: f64) -> i32 {
    MAPS.as_ref().unwrap().k(x, y)
}

#[no_mangle]
pub unsafe extern "C" fn mz_test_sq(x: f64) -> f64 {
    MAPS.as_ref().unwrap().sq(x)
}

/// n_okmap: 0 blocked, 1 free, 2 free but on or beside a track of its own net; cached per cell for the object's life.
pub struct OkMap {
    c: i32,
    offs: Vec<i32>,
    ex: u64,
    cache: [Vec<u8>; 3],
    odd: HashMap<(i32, i32), u8>,
}

impl OkMap {
    unsafe fn eval(&self, m: &Maps, li: usize, k: i32) -> Result<u8, Fault> {
        let c = self.c;
        let (o, t, ov, cu, g) = (m.cl[li], m.tk[li], m.ovr[li], m.cu[li], m.nogo[li]);
        let k0 = m.at(k as i64)?;
        let shut = |kk: usize| -> bool {
            if g.is_null() {
                return false;
            }
            let v = *g.add(kk);
            v != 0 && (v >= 64 || self.ex & (1u64 << v) == 0)
        };
        let ok = *o.add(k0);
        if ok != 0 && ok != c {
            return Ok(if *cu.add(k0) == c && self.offs.is_empty() { 1 } else { 0 });
        }
        let s = *m.slots[li].add(k0);
        if s != 0 && !SLOT_NETS[s as usize].contains(&c) && *cu.add(k0) != c {
            return Ok(0);
        }
        if !self.offs.is_empty() && *ov.add(k0) != 0 {
            return Ok(0);
        }
        if shut(k0) {
            return Ok(0);
        }
        let mut v = if *t.add(k0) == c { 2 } else { 1 };
        for d in &self.offs {
            let kk = m.at(k as i64 + *d as i64)?;
            let okk = *o.add(kk);
            if (okk != 0 && okk != c) || *ov.add(kk) != 0 || shut(kk) {
                v = 0;
                break;
            }
            if *t.add(kk) == c {
                v = 2;
            }
        }
        Ok(v)
    }

    #[inline]
    unsafe fn get(&mut self, m: &Maps, li: usize, k: i32) -> Result<u8, Fault> {
        if k >= 0 {
            let v = *self.cache[li].get_unchecked(k as usize);
            if v != 0 {
                return Ok(v - 1);
            }
            let v = self.eval(m, li, k)?;
            *self.cache[li].get_unchecked_mut(k as usize) = v + 1;
            Ok(v)
        } else {
            if let Some(v) = self.odd.get(&(li as i32, k)) {
                return Ok(*v);
            }
            let v = self.eval(m, li, k)?;
            self.odd.insert((li as i32, k), v);
            Ok(v)
        }
    }
}

#[no_mangle]
pub unsafe extern "C" fn mz_okmap_new(c: i32, offs: *const i32, n_offs: i32, ex: u64) -> *mut OkMap {
    let n = MAPS.as_ref().unwrap().n() as usize;
    Box::into_raw(Box::new(OkMap {
        c,
        offs: sl(offs, n_offs as usize).to_vec(),
        ex,
        cache: [vec![0u8; n], vec![0u8; n], vec![0u8; n]],
        odd: HashMap::new(),
    }))
}

#[no_mangle]
pub unsafe extern "C" fn mz_okmap_free(h: *mut OkMap) {
    drop(Box::from_raw(h));
}

/// ok(li, k); -1 where Python would raise IndexError.
#[no_mangle]
pub unsafe extern "C" fn mz_ok(h: *mut OkMap, li: i32, k: i32) -> i32 {
    let m = MAPS.as_ref().unwrap();
    if !(0..3).contains(&li) || (k as i64) >= m.n() {
        return -1;
    }
    match (*h).get(m, li as usize, k) {
        Ok(v) => v as i32,
        Err(Fault) => -1,
    }
}

#[repr(C)]
pub struct Tee {
    li: i32,
    perp: i32,
    a: [f64; 2],
    e: [f64; 2],
    u: [f64; 2],
    reach: f64,
    m: f64,
    len: f64,
}

#[repr(C)]
pub struct Land {
    li: i32,
    d: i32,
    x0: f64,
    x1: f64,
    y0: f64,
    y1: f64,
}

/// A hole or a barrel as seven doubles: x, y, radius or threshold, net code, flag, and its 2 mm square.
#[repr(C)]
pub struct Spot {
    x: f64,
    y: f64,
    r: f64,
    c: f64,
    flag: f64,
    gx: f64,
    gy: f64,
}

#[repr(C)]
pub struct Search {
    ok: *mut OkMap,
    c: i32,
    gndc: i32,
    ex: u64,
    ax: f64,
    ay: f64,
    layers0: *const i32,
    n_layers0: i32,
    d0: i32,
    force: i32,
    mv: i32,
    exr: f64,
    bx: [i32; 4],
    max_nodes: i64,
    gc: *const i32,
    n_gc: i32,
    gz: *const i32,
    n_gz: i32,
    rects: *const [f64; 4],
    n_rects: i32,
    ex_rects: *const [f64; 4],
    n_ex_rects: i32,
    ban: *const [f64; 2],
    n_ban: i32,
    lay: *const i32,
    n_lay: i32,
    lcost: [f64; 3],
    tees: *const Tee,
    n_tees: i32,
    lands: *const Land,
    n_lands: i32,
    holes: *const Spot,
    n_holes: i32,
    bars: *const Spot,
    n_bars: i32,
    held: *const i32,
    n_held: i32,
    vring: *const [f64; 2],
    n_vring: i32,
    pring: *const [f64; 2],
    n_pring: i32,
    has_plane: i32,
    has_stop: i32,
    vias: i32,
    novia: i32,
    minrun: i32,
    maxvia: i32,
    pitch: [i32; 4],
    turn: f64,
    stub: f64,
    via_cost: f64,
    l5_cost: f64,
    near_own: f64,
    slot_own: f64,
    row_narrow: f64,
    hw: f64,
    via_sep: f64,
    via_dr2: f64,
    hole_clr: f64,
    cb_stop: Option<unsafe extern "C" fn(i32, f64, f64, i32) -> i32>,
    cb_leg1: Option<unsafe extern "C" fn(f64, f64) -> i32>,
    cb_leg3: Option<unsafe extern "C" fn(f64, f64, f64, f64, f64, f64) -> i32>,
    cb_plane: Option<unsafe extern "C" fn(f64, f64) -> i32>,
    cb_tee: Option<unsafe extern "C" fn(i32, f64, f64) -> i32>,
    cb_neck: Option<unsafe extern "C" fn(i32, f64, f64, *mut f64) -> i32>,
    // results
    nodes: i64,
    closest_set: i32,
    closest_li: i32,
    closest_h: f64,
    closest_x: f64,
    closest_y: f64,
    fin_kind: i32,
    fin_ref: i32,
    chain_len: i32,
}

static mut CHAIN: Vec<[i32; 5]> = Vec::new();

#[no_mangle]
pub unsafe extern "C" fn mz_chain(out: *mut i32) {
    std::ptr::copy_nonoverlapping(CHAIN.as_ptr() as *const i32, out, CHAIN.len() * 5);
}

#[inline]
fn pack(li: i32, i: i32, j: i32, d: i32, term: i32) -> u64 {
    ((li as u64) << 54) | (((i + (1 << 20)) as u64) << 33) | (((j + (1 << 20)) as u64) << 12) | ((d as u64) << 8) | term as u64
}

#[inline]
fn unpack(s: u64) -> (i32, i32, i32, i32, i32) {
    (
        (s >> 54) as i32,
        ((s >> 33) & 0x1FFFFF) as i32 - (1 << 20),
        ((s >> 12) & 0x1FFFFF) as i32 - (1 << 20),
        ((s >> 8) & 0xF) as i32,
        (s & 0xFF) as i32,
    )
}

/// A heap entry of heapq's (f, counter, state, parent): the packed state orders as the tuple (li, i, j, d, term) does.
struct Item {
    f: f64,
    cnt: u64,
    s: u64,
    p: u64,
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
        o.f.partial_cmp(&self.f).unwrap().then(o.cnt.cmp(&self.cnt)).then(o.s.cmp(&self.s))
    }
}

const ABORT: i32 = -2;

struct Run<'a> {
    q: &'a Search,
    m: Maps,
    ok: &'a mut OkMap,
    gc: HashSet<u64, Fast>,
    gz: HashSet<u64, Fast>,
    held: HashSet<(i32, i32), Fast>,
    holes: HashMap<(i32, i32), Vec<usize>, Fast>,
    bars: HashMap<(i32, i32), Vec<usize>, Fast>,
    vcache: HashMap<(i32, i32), bool, Fast>,
    ncache: HashMap<(i32, i32), (bool, bool), Fast>,
    square: i32,
    ex2: f64,
}

#[inline]
fn cellkey(li: i32, k: i32) -> u64 {
    ((li as u64) << 32) | (k as u32 as u64)
}

impl<'a> Run<'a> {
    #[inline]
    fn px(&self, i: i32) -> f64 {
        self.q.ax + i as f64 * self.m.g
    }
    #[inline]
    fn py(&self, j: i32) -> f64 {
        self.q.ay + j as f64 * self.m.g
    }

    unsafe fn seg_dist0(&self, t: &Tee, x: f64, y: f64) -> f64 {
        let (ax, ay) = (t.a[0], t.a[1]);
        let (dx, dy) = (t.e[0] - ax, t.e[1] - ay);
        let l = dx * dx + dy * dy;
        let u = if l == 0.0 {
            0.0
        } else {
            let v = ((x - ax) * dx + (y - ay) * dy) / l;
            let v = if v < 1.0 { v } else { 1.0 };
            if v > 0.0 {
                v
            } else {
                0.0
            }
        };
        hypot(x - ax - u * dx, y - ay - u * dy) - 0.0
    }

    /// n_search.free: the cell, or -1; sets self.square.
    unsafe fn free(&mut self, li: i32, px: f64, py: f64) -> Result<i32, Fault> {
        self.square = -1;
        let q = self.q;
        let k = self.m.k(px, py);
        if k < 0 {
            return Ok(-1);
        }
        for b in sl(q.ban, q.n_ban as usize) {
            if self.m.sq(px - b[0]) + self.m.sq(py - b[1]) < 0.2 {
                return Ok(-1);
            }
        }
        let v = self.ok.get(&self.m, li as usize, k)?;
        if v == 1 {
            return Ok(k);
        }
        if v == 0 {
            return Ok(-1);
        }
        if self.m.sq(px - q.ax) + self.m.sq(py - q.ay) <= self.ex2 || self.gc.contains(&cellkey(li, k)) {
            return Ok(k);
        }
        for r in sl(q.ex_rects, q.n_ex_rects as usize) {
            if (px - r[0]).abs() <= r[2] && (py - r[1]).abs() <= r[3] {
                return Ok(k);
            }
        }
        for t in sl(q.tees, q.n_tees as usize) {
            if t.li == li && self.seg_dist0(t, px, py) <= t.reach {
                self.square = t.perp;
                return Ok(k);
            }
        }
        Ok(-1)
    }

    unsafe fn h(&self, px: f64, py: f64) -> f64 {
        let q = self.q;
        if q.has_plane != 0 || q.has_stop != 0 {
            return 0.0;
        }
        let mut best = 1e9;
        for r in sl(q.rects, q.n_rects as usize) {
            let mut dx = (px - r[0]).abs() - r[2];
            let mut dy = (py - r[1]).abs() - r[3];
            if dx < 0.0 {
                dx = 0.0;
            }
            if dy < 0.0 {
                dy = 0.0;
            }
            let v = if dx > dy { dx + 0.41421 * dy } else { dy + 0.41421 * dx };
            if v < best {
                best = v;
            }
        }
        best * q.hw
    }

    unsafe fn other_keep(&self, x: f64, y: f64) -> Result<bool, Fault> {
        if self.m.l5keep.is_null() {
            return Err(Fault);
        }
        let v = *self.m.l5keep.add(self.m.at(self.m.k(x, y) as i64)?);
        Ok(v != 0 && v != self.q.c)
    }

    /// maze_route.via_ok
    unsafe fn via_ok(&self, i: i32, j: i32, x: f64, y: f64) -> bool {
        let q = self.q;
        let m = &self.m;
        if self.held.contains(&(i, j)) {
            return true;
        }
        let vring = sl(q.vring, q.n_vring as usize);
        let pring = sl(q.pring, q.n_pring as usize);
        for li in 0..3 {
            for d in vring {
                let kk = m.k(x + d[0], y + d[1]);
                if kk < 0 {
                    return false;
                }
                let v = *m.cl[li].add(kk as usize);
                if (v != 0 && v != q.c) || *m.ovr[li].add(kk as usize) != 0 {
                    return false;
                }
            }
            for d in pring {
                let kk = m.k(x + d[0], y + d[1]);
                if kk < 0 || *m.padf[li].add(kk as usize) != 0 {
                    return false;
                }
            }
        }
        let (gx, gy) = ((x / 2.0).floor() as i32, (y / 2.0).floor() as i32);
        let holes = sl(q.holes, q.n_holes as usize);
        for ax in gx - 1..=gx + 1 {
            for ay in gy - 1..=gy + 1 {
                if let Some(v) = self.holes.get(&(ax, ay)) {
                    for &ix in v {
                        let o = &holes[ix];
                        let dd = hypot(o.x - x, o.y - y);
                        if dd < 0.01 && o.flag != 0.0 {
                            continue;
                        }
                        if dd < o.r + q.via_dr2 + q.hole_clr {
                            return false;
                        }
                        let oc = o.c as i32;
                        if oc != q.c && oc > 0 && q.c != q.gndc && oc != q.gndc && dd < q.via_sep {
                            return false;
                        }
                    }
                }
            }
        }
        true
    }

    /// n_search.viaok over n_via_ok
    unsafe fn viaok(&mut self, i: i32, j: i32) -> Result<bool, Fault> {
        if let Some(v) = self.vcache.get(&(i, j)) {
            return Ok(*v);
        }
        let v = self.n_via_ok(i, j)?;
        self.vcache.insert((i, j), v);
        Ok(v)
    }

    unsafe fn n_via_ok(&mut self, i: i32, j: i32) -> Result<bool, Fault> {
        let q = self.q;
        let (x, y) = (self.px(i), self.py(j));
        let k = self.m.k(x, y);
        let other = self.other_keep(x, y)?;
        if q.novia != 0 && other {
            return Ok(false);
        }
        if other {
            let r = (q.cb_leg1.ok_or(Fault)?)(x, y);
            if r == ABORT {
                return Err(Fault);
            }
            if r != 0 {
                return Ok(false);
            }
        }
        if !self.via_ok(i, j, x, y) {
            return Ok(false);
        }
        let k0 = self.m.at(k as i64)?;
        for li in 0..3 {
            let g = self.m.nogo[li];
            if !g.is_null() {
                let v = *g.add(k0);
                if v != 0 && (v >= 64 || q.ex & (1u64 << v) == 0) {
                    return Ok(false);
                }
            }
        }
        Ok(true)
    }

    /// maze_route.slot_near with no skip
    unsafe fn slot_near(&self, x: f64, y: f64) -> bool {
        let q = self.q;
        let (gx, gy) = ((x / 2.0).floor() as i32, (y / 2.0).floor() as i32);
        let bars = sl(q.bars, q.n_bars as usize);
        for ax in gx - 1..=gx + 1 {
            for ay in gy - 1..=gy + 1 {
                if let Some(v) = self.bars.get(&(ax, ay)) {
                    for &ix in v {
                        let o = &bars[ix];
                        if o.c as i32 != q.gndc {
                            let d = hypot(o.x - x, o.y - y);
                            if 1e-6 < d && d < o.r {
                                return true;
                            }
                        }
                    }
                }
            }
        }
        false
    }

    unsafe fn vnear(&mut self, pts: &[(i32, i32)]) -> Result<f64, Fault> {
        let q = self.q;
        let (mut cost, mut near) = (0.0f64, false);
        for &(i, j) in pts {
            let v = match self.ncache.get(&(i, j)) {
                Some(v) => *v,
                None => {
                    let (x, y) = (self.px(i), self.py(j));
                    let v = (q.c != q.gndc && self.slot_near(x, y), self.other_keep(x, y)?);
                    self.ncache.insert((i, j), v);
                    v
                }
            };
            near = near || v.0;
            cost += if v.1 { q.l5_cost } else { 0.0 };
        }
        Ok(cost + if near { q.near_own } else { 0.0 })
    }
}

/// n_search. Returns 1 path found (chain kept for mz_chain), 0 none, -1 over budget, -3 a fault Python must raise.
#[no_mangle]
pub unsafe extern "C" fn mz_n_search(qp: *mut Search) -> i32 {
    let r = run(&*qp);
    let q = &mut *qp;
    match r {
        Ok(o) => {
            q.nodes = o.nodes;
            q.closest_set = o.closest.is_some() as i32;
            if let Some((h, li, x, y)) = o.closest {
                q.closest_h = h;
                q.closest_li = li;
                q.closest_x = x;
                q.closest_y = y;
            }
            q.fin_kind = o.fin.0;
            q.fin_ref = o.fin.1;
            q.chain_len = CHAIN.len() as i32;
            o.status
        }
        Err(Fault) => -3,
    }
}

struct Out {
    status: i32,
    nodes: i64,
    closest: Option<(f64, i32, f64, f64)>,
    fin: (i32, i32),
}

unsafe fn run(q: &Search) -> Result<Out, Fault> {
    let m = MAPS.ok_or(Fault)?;
    let g = m.g;
    let cells = |p: *const i32, n: i32| -> HashSet<u64, Fast> {
        let s = sl(p, 2 * n as usize);
        let mut out = HashSet::with_capacity_and_hasher(n as usize, Fast::default());
        for c in s.chunks_exact(2) {
            out.insert(cellkey(c[0], c[1]));
        }
        out
    };
    let grid = |p: *const Spot, n: i32| -> HashMap<(i32, i32), Vec<usize>, Fast> {
        let mut out: HashMap<(i32, i32), Vec<usize>, Fast> = HashMap::default();
        for (ix, o) in sl(p, n as usize).iter().enumerate() {
            out.entry((o.gx as i32, o.gy as i32)).or_default().push(ix);
        }
        out
    };
    let mut r = Run {
        q,
        m,
        ok: &mut *q.ok,
        gc: cells(q.gc, q.n_gc),
        gz: cells(q.gz, q.n_gz),
        held: sl(q.held, 2 * q.n_held as usize).chunks_exact(2).map(|c| (c[0], c[1])).collect(),
        holes: grid(q.holes, q.n_holes),
        bars: grid(q.bars, q.n_bars),
        vcache: HashMap::default(),
        ncache: HashMap::default(),
        square: -1,
        ex2: q.exr * q.exr,
    };
    let (ax, ay) = (q.ax, q.ay);
    let (i0, j0, i1, j1) = (q.bx[0], q.bx[1], q.bx[2], q.bx[3]);
    let lay = sl(q.lay, q.n_lay as usize);
    let tees = sl(q.tees, q.n_tees as usize);
    let lands = sl(q.lands, q.n_lands as usize);
    let diag = |k: i32| if k % 2 != 0 { 1.41421 } else { 1.0 };
    let lim = (1i32 << 20) - 64;

    let mut best: HashMap<u64, f64, Fast> = HashMap::default();
    let mut prev: HashMap<u64, u64, Fast> = HashMap::default();
    let mut landed: HashMap<u64, i32, Fast> = HashMap::default();
    let mut heap: BinaryHeap<Item> = BinaryHeap::new();
    let mut cnt: u64 = 0;
    let mut closest: Option<(f64, i32, f64, f64)> = None;
    let mut closest_h = 1e9f64;

    for &li in sl(q.layers0, q.n_layers0 as usize) {
        if !lay.contains(&li) || r.ok.get(&m, li as usize, m.k(ax, ay))? == 0 {
            continue;
        }
        let s = pack(li, 0, 0, q.d0, if q.d0 == 8 || q.force != 0 { 0 } else { 2 });
        if q.force != 0 {
            let (di, dj) = DIRS[q.d0 as usize];
            let mut all = true;
            for s_ in 1..=q.force {
                if r.free(li, ax + (s_ * di) as f64 * g, ay + (s_ * dj) as f64 * g)? < 0 {
                    all = false;
                    break;
                }
            }
            if all {
                prev.insert(s, NONE);
                let (ti, tj) = (q.force * di, q.force * dj);
                let t = pack(li, ti, tj, q.d0, 0);
                let b = q.force as f64 * g * diag(q.d0) * q.lcost[li as usize];
                best.insert(t, b);
                heap.push(Item { f: b + r.h(ax + ti as f64 * g, ay + tj as f64 * g), cnt: 0, s: t, p: s });
            }
            continue;
        }
        best.insert(s, 0.0);
        heap.push(Item { f: r.h(ax, ay), cnt: 0, s, p: NONE });
    }
    let mut n: i64 = 0;
    while let Some(Item { f, s, p, .. }) = heap.pop() {
        if prev.contains_key(&s) {
            continue;
        }
        prev.insert(s, p);
        let (li, i, j, d, tv) = unpack(s);
        let (nv, term) = (tv >> 2, tv & 3);      // the vias taken so far (counted only under a via limit), the end kind
        if i.abs() > lim || j.abs() > lim {
            return Err(Fault);
        }
        let (x, y) = (ax + i as f64 * g, ay + j as f64 * g);
        let gs = best[&s];
        let mut fin: (i32, i32) = match landed.get(&s) {
            Some(seq) => (2, *seq),
            None => (0, 0),
        };
        if p != NONE && term == 0 && d != 8 {
            for (ti, t) in tees.iter().enumerate() {
                if t.li != li || d % 4 != t.perp {
                    continue;
                }
                let u = (x - t.a[0]) * t.u[0] + (y - t.a[1]) * t.u[1];
                let off = (x - t.a[0]) * t.u[1] - (y - t.a[1]) * t.u[0];
                if off.abs() <= g * (if d % 2 != 0 { 0.70711 } else { 0.5 }) + 1e-6 && t.m <= u && u <= t.len - t.m {
                    let c = (q.cb_tee.ok_or(Fault)?)(ti as i32, x, y);
                    if c == ABORT {
                        return Err(Fault);
                    }
                    if c != 0 {
                        fin = (1, ti as i32);
                        break;
                    }
                }
            }
            if fin.0 == 0 {
                for (ldi, ld) in lands.iter().enumerate() {
                    if ld.li == li && ld.d == d && ld.x0 <= x && x <= ld.x1 && ld.y0 <= y && y <= ld.y1 {
                        let mut len = 0.0f64;
                        let seq = (q.cb_neck.ok_or(Fault)?)(ldi as i32, x, y, &mut len);
                        if seq == ABORT {
                            return Err(Fault);
                        }
                        let t = pack(li, i, j, d, 3 | nv << 2);
                        if seq >= 0 && gs + 3.0 * len < *best.get(&t).unwrap_or(&1e18) {
                            let b = gs + 3.0 * len;
                            best.insert(t, b);
                            landed.insert(t, seq);
                            cnt += 1;
                            heap.push(Item { f: b + r.h(x, y), cnt, s: t, p: s });
                        }
                    }
                }
            }
        }
        if p != NONE {
            let k = m.k(x, y);
            let mut goal = fin.0 != 0;
            if !goal && q.has_stop != 0 && term == 0 && d != 8 {
                let c = (q.cb_stop.ok_or(Fault)?)(li, x, y, k);
                if c == ABORT {
                    return Err(Fault);
                }
                goal = c != 0;
            }
            goal = goal || r.gc.contains(&cellkey(li, k)) || (term == 0 && r.gz.contains(&cellkey(li, k)));
            if !goal && q.has_plane != 0 && d != 8 && r.viaok(i, j)? {
                let c = (q.cb_plane.ok_or(Fault)?)(x, y);
                if c == ABORT {
                    return Err(Fault);
                }
                goal = c != 0;
            }
            if goal {
                CHAIN.clear();
                let mut t = s;
                while t != NONE {
                    let (a, b, c, d_, e) = unpack(t);
                    CHAIN.push([a, b, c, d_, e]);
                    t = prev[&t];
                }
                CHAIN.reverse();
                return Ok(Out { status: 1, nodes: n, closest, fin });
            }
        }
        if term == 1 || term == 3 {
            continue;
        }
        if f - gs < closest_h {
            closest_h = f - gs;
            closest = Some((closest_h, li, x, y));
        }
        n += 1;
        if n > q.max_nodes {
            return Ok(Out { status: -1, nodes: -n, closest, fin: (0, 0) });
        }
        let moves: [(i32, i32); 8];
        let n_moves;
        if d == 8 {
            moves = [(0, q.minrun), (1, q.minrun), (2, q.minrun), (3, q.minrun), (4, q.minrun), (5, q.minrun), (6, q.minrun), (7, q.minrun)];
            n_moves = 8;
        } else {
            moves = [(d, if term != 0 { q.minrun } else { 1 }), ((d + 1) % 8, q.minrun), ((d + 7) % 8, q.minrun), (0, 0), (0, 0), (0, 0), (0, 0), (0, 0)];
            n_moves = 3;
        }
        for &(k, steps) in &moves[..n_moves] {
            let (di, dj) = DIRS[k as usize];
            let sc = g * diag(k) * q.lcost[li as usize];
            let so = g * diag(k) * q.slot_own;
            let sl = m.slots[li as usize];
            let mut ng = gs + if d != 8 && d != k { q.turn } else { 0.0 };
            let (mut ii, mut jj) = (i, j);
            for s_ in 1..=steps {
                ii += di;
                jj += dj;
                if !(i0 <= ii && ii <= i1 && j0 <= jj && jj <= j1) {
                    break;
                }
                let (nx_, ny_) = (ax + ii as f64 * g, ay + jj as f64 * g);
                let kk = r.free(li, nx_, ny_)?;
                if kk < 0 || (r.square >= 0 && k % 4 != r.square) {
                    break;
                }
                ng += sc + if *sl.add(kk as usize) != 0 { so } else { 0.0 };
                let last = s_ == steps;
                if last || r.gc.contains(&cellkey(li, kk)) {
                    let t = pack(li, ii, jj, k, (if last { 0 } else { 1 }) | nv << 2);
                    let tg = if last { ng } else { ng + q.stub };
                    if tg < *best.get(&t).unwrap_or(&1e18) {
                        best.insert(t, tg);
                        cnt += 1;
                        heap.push(Item { f: tg + r.h(nx_, ny_), cnt, s: t, p: s });
                    }
                }
            }
        }
        if q.vias != 0 && (q.maxvia < 0 || nv < q.maxvia) && r.viaok(i, j)? {
            if q.maxvia > 62 {
                return Err(Fault);      // the count has 6 bits of the packed state
            }
            let nv1 = if q.maxvia < 0 { 0 } else { (nv + 1) << 2 };
            for &lj in lay {
                if lj == li {
                    continue;
                }
                if q.mv == 0 {
                    if r.free(lj, x, y)? >= 0 {
                        let t = pack(lj, i, j, 8, nv1);
                        let ng = gs + q.via_cost + r.vnear(&[(i, j)])?;
                        if ng < *best.get(&t).unwrap_or(&1e18) {
                            best.insert(t, ng);
                            cnt += 1;
                            heap.push(Item { f: ng + r.h(x, y), cnt, s: t, p: s });
                        }
                    }
                } else if d != 8 && term == 0 {
                    let (di, dj) = DIRS[d as usize];
                    let par = (d % 2) as usize;
                    for pi in 0..2 {
                        let pp = q.pitch[par * 2 + pi];
                        let (i2, j2) = (i + 2 * pp * di, j + 2 * pp * dj);
                        if !(i0 <= i2 && i2 <= i1 && j0 <= j2 && j2 <= j1) || !(r.viaok(i + pp * di, j + pp * dj)? && r.viaok(i2, j2)?) {
                            continue;
                        }
                        let row = [
                            (ax + (i) as f64 * g, ay + (j) as f64 * g),
                            (ax + (i + pp * di) as f64 * g, ay + (j + pp * dj) as f64 * g),
                            (ax + (i2) as f64 * g, ay + (j2) as f64 * g),
                        ];
                        let mut any = false;
                        for p_ in &row {
                            if r.other_keep(p_.0, p_.1)? {
                                any = true;
                                break;
                            }
                        }
                        if any {
                            let c = (q.cb_leg3.ok_or(Fault)?)(row[0].0, row[0].1, row[1].0, row[1].1, row[2].0, row[2].1);
                            if c == ABORT {
                                return Err(Fault);
                            }
                            if c != 0 {
                                continue;
                            }
                        }
                        let mut all = true;
                        for s_ in 0..=2 * pp {
                            let (fx, fy) = (ax + (i + s_ * di) as f64 * g, ay + (j + s_ * dj) as f64 * g);
                            if !(r.free(li, fx, fy)? >= 0 && r.free(lj, fx, fy)? >= 0) {
                                all = false;
                                break;
                            }
                        }
                        if all {
                            let t = pack(lj, i2, j2, d, 0);
                            let ng = gs + 2.0 * q.via_cost + (2 * pp) as f64 * g * diag(d) * q.lcost[lj as usize]
                                + (if pp != q.pitch[par * 2] { q.row_narrow } else { 0.0 })
                                + r.vnear(&[(i, j), (i + pp * di, j + pp * dj), (i2, j2)])?;
                            if ng < *best.get(&t).unwrap_or(&1e18) {
                                best.insert(t, ng);
                                cnt += 1;
                                heap.push(Item { f: ng + r.h(ax + i2 as f64 * g, ay + j2 as f64 * g), cnt, s: t, p: s });
                            }
                            break;
                        }
                    }
                }
            }
        }
    }
    Ok(Out { status: 0, nodes: n, closest, fin: (0, 0) })
}

/// The hash of the source this library was built from (build.rs), for rs_lib.py to hold against the source as it stands.
/// The size in bytes of the structure maze_rs_glue.ABI_STRUCTS[i] mirrors, 0 past the last: a field added on one side
/// only changes it, whether or not mz_abi() was raised.
#[no_mangle]
pub extern "C" fn mz_abi_size(i: i32) -> i32 {
    (match i {
        0 => std::mem::size_of::<Maps>(),
        1 => std::mem::size_of::<Search>(),
        2 => std::mem::size_of::<Tee>(),
        3 => std::mem::size_of::<Land>(),
        _ => 0,
    }) as i32
}

#[no_mangle]
pub extern "C" fn mz_src_hash() -> *const std::os::raw::c_char {
    concat!(env!("SRC_HASH"), "\0").as_ptr() as *const std::os::raw::c_char
}
