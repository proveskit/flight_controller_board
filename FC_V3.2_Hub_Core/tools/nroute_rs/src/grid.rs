//! The rule maps on the 0.05 mm lattice and the claims routed copper makes on them. One u32 per cell, one bit per net.

pub const DX: [i32; 8] = [1, 1, 0, -1, -1, -1, 0, 1];
pub const DY: [i32; 8] = [0, 1, 1, 1, 0, -1, -1, -1];
/// Cells: a 0.2 mm track keeps 0.2 mm to another (centres under 0.4 mm apart clash), a track and a via land under
/// 0.603 mm, two barrels under 1.3 mm (plane web). Squared, in cells of 0.05 mm.
pub const R2_TT: i32 = 63;
pub const R2_TV: i32 = 145;
pub const R2_VV: i32 = 675;

pub fn disc(r2: i32) -> Vec<(i32, i32)> {
    let r = (r2 as f64).sqrt() as i32 + 1;
    let mut v = Vec::new();
    for dj in -r..=r {
        for di in -r..=r {
            if di * di + dj * dj <= r2 {
                v.push((di, dj));
            }
        }
    }
    v
}

/// One net's copper of one leg: polylines joined end to end by vias (segs.len() == vias.len() + 1).
#[derive(Clone, Debug, Default, PartialEq)]
pub struct NetPath {
    pub segs: Vec<(u8, Vec<(i32, i32)>)>,
    pub vias: Vec<(i32, i32)>,
}

impl NetPath {
    /// A joint on one layer that turns more than 45 degrees (H / V / 45 lines may only bend by 45 at a time).
    pub fn sharp(&self) -> bool {
        self.segs.iter().any(|(_, pl)| {
            pl.windows(3).any(|w| {
                let (a, b) = ((w[1].0 - w[0].0, w[1].1 - w[0].1), (w[2].0 - w[1].0, w[2].1 - w[1].1));
                let n = ((a.0 * a.0 + a.1 * a.1) as f64).sqrt() * ((b.0 * b.0 + b.1 * b.1) as f64).sqrt();
                n > 0.0 && ((a.0 * b.0 + a.1 * b.1) as f64) / n < 0.7
            })
        })
    }
    pub fn reversed(&self) -> NetPath {
        let mut segs: Vec<_> = self.segs.iter().rev().cloned().collect();
        for s in &mut segs {
            s.1.reverse();
        }
        NetPath { segs, vias: self.vias.iter().rev().cloned().collect() }
    }
    /// self then o: the last point of self is the first of o, on the same layer.
    pub fn join(mut self, o: NetPath) -> NetPath {
        let mut it = o.segs.into_iter();
        let first = it.next().unwrap();
        let last = self.segs.last_mut().unwrap();
        assert!(last.0 == first.0 && last.1.last() == first.1.first(), "join: ends differ");
        last.1.extend(first.1.into_iter().skip(1));
        last.1 = simplify(&last.1);
        self.segs.extend(it);
        self.vias.extend(o.vias);
        self
    }
    pub fn len_mm(&self) -> f32 {
        let mut s = 0.0f64;
        for (_, pl) in &self.segs {
            for w in pl.windows(2) {
                let (dx, dy) = ((w[1].0 - w[0].0) as f64, (w[1].1 - w[0].1) as f64);
                s += (dx * dx + dy * dy).sqrt() * 0.05;
            }
        }
        s as f32
    }
    /// Every lattice cell of the tracks: (layer, i, j).
    pub fn cells(&self) -> Vec<(u8, i32, i32)> {
        let mut out = Vec::new();
        for (l, pl) in &self.segs {
            if pl.len() == 1 {
                out.push((*l, pl[0].0, pl[0].1));
            }
            for w in pl.windows(2) {
                let (sx, sy) = ((w[1].0 - w[0].0).signum(), (w[1].1 - w[0].1).signum());
                let n = (w[1].0 - w[0].0).abs().max((w[1].1 - w[0].1).abs());
                for q in 0..=n {
                    out.push((*l, w[0].0 + q * sx, w[0].1 + q * sy));
                }
            }
        }
        out
    }
    /// H / V / 45 only, and no turn sharper than 45 degrees inside a polyline.
    pub fn angles_ok(&self) -> bool {
        for (_, pl) in &self.segs {
            let mut last: Option<i32> = None;
            for w in pl.windows(2) {
                let (dx, dy) = (w[1].0 - w[0].0, w[1].1 - w[0].1);
                if !(dx == 0 || dy == 0 || dx.abs() == dy.abs()) || (dx == 0 && dy == 0) {
                    return false;
                }
                let k = (0..8).find(|&k| DX[k] == dx.signum() && DY[k] == dy.signum()).unwrap() as i32;
                if let Some(p) = last {
                    let df = (k - p).rem_euclid(8);
                    if !(df == 0 || df == 1 || df == 7) {
                        return false;
                    }
                }
                last = Some(k);
            }
        }
        true
    }
}

pub fn simplify(pl: &[(i32, i32)]) -> Vec<(i32, i32)> {
    let mut out: Vec<(i32, i32)> = Vec::new();
    for &q in pl {
        if out.last() == Some(&q) {
            continue;
        }
        if out.len() >= 2 {
            let (a, b) = (out[out.len() - 2], out[out.len() - 1]);
            let cross = (b.0 - a.0) * (q.1 - b.1) - (b.1 - a.1) * (q.0 - b.0);
            let dot = (b.0 - a.0) * (q.0 - b.0) + (b.1 - a.1) * (q.1 - b.1);
            if cross == 0 && dot > 0 {
                *out.last_mut().unwrap() = q;
                continue;
            }
        }
        out.push(q);
    }
    out
}

pub struct Grid {
    pub nx: i32,
    pub ny: i32,
    pub sb: [Vec<u32>; 3],
    pub sv: Vec<u32>,
    pub mult: [Vec<f32>; 3],
    pub viac: Vec<f32>,
    pub oc: [Vec<u32>; 3],
    pub ov: Vec<u32>,
    pub vd: Vec<u32>,
    pub own: [Vec<u32>; 3],
    pub hist: [Vec<f32>; 3],
    pub histv: Vec<f32>,
    d_tt: Vec<(i32, i32)>,
    d_tv: Vec<(i32, i32)>,
    d_vv: Vec<(i32, i32)>,
}

impl Grid {
    pub fn new(nx: i32, ny: i32) -> Grid {
        let n = (nx * ny) as usize;
        let z = || vec![0u32; n];
        let o = || vec![1.0f32; n];
        let f = || vec![0.0f32; n];
        Grid {
            nx,
            ny,
            sb: [z(), z(), z()],
            sv: z(),
            mult: [o(), o(), o()],
            viac: f(),
            oc: [z(), z(), z()],
            ov: z(),
            vd: z(),
            own: [z(), z(), z()],
            hist: [f(), f(), f()],
            histv: f(),
            d_tt: disc(R2_TT),
            d_tv: disc(R2_TV),
            d_vv: disc(R2_VV),
        }
    }
    #[inline]
    pub fn ix(&self, i: i32, j: i32) -> usize {
        (j * self.nx + i) as usize
    }
    #[inline]
    pub fn inside(&self, i: i32, j: i32) -> bool {
        i >= 0 && j >= 0 && i < self.nx && j < self.ny
    }
    fn or_disc(m: &mut [u32], nx: i32, ny: i32, d: &[(i32, i32)], i: i32, j: i32, bit: u32) {
        for &(di, dj) in d {
            let (a, e) = (i + di, j + dj);
            if a >= 0 && e >= 0 && a < nx && e < ny {
                m[(e * nx + a) as usize] |= bit;
            }
        }
    }
    pub fn stamp(&mut self, bit: u32, p: &NetPath) {
        let (nx, ny) = (self.nx, self.ny);
        for (l, i, j) in p.cells() {
            Self::or_disc(&mut self.oc[l as usize], nx, ny, &self.d_tt, i, j, bit);
            Self::or_disc(&mut self.ov, nx, ny, &self.d_tv, i, j, bit);
            let k = self.ix(i, j);
            self.own[l as usize][k] |= bit;
        }
        for &(i, j) in &p.vias {
            for l in 0..3 {
                Self::or_disc(&mut self.oc[l], nx, ny, &self.d_tv, i, j, bit);
                let k = self.ix(i, j);
                self.own[l][k] |= bit;
            }
            Self::or_disc(&mut self.vd, nx, ny, &self.d_vv, i, j, bit);
        }
    }
    /// Clear every claim of the nets in `bits` round the given copper (all of it: the caller re-stamps what stays).
    pub fn clear(&mut self, bits: u32, paths: &[&NetPath]) {
        let (mut i0, mut j0, mut i1, mut j1) = (i32::MAX, i32::MAX, i32::MIN, i32::MIN);
        for p in paths {
            for (_, pl) in &p.segs {
                for &(i, j) in pl {
                    i0 = i0.min(i);
                    j0 = j0.min(j);
                    i1 = i1.max(i);
                    j1 = j1.max(j);
                }
            }
            for &(i, j) in &p.vias {
                i0 = i0.min(i);
                j0 = j0.min(j);
                i1 = i1.max(i);
                j1 = j1.max(j);
            }
        }
        if i0 > i1 {
            return;
        }
        let m = 27;
        let (i0, j0, i1, j1) = ((i0 - m).max(0), (j0 - m).max(0), (i1 + m).min(self.nx - 1), (j1 + m).min(self.ny - 1));
        let nb = !bits;
        for j in j0..=j1 {
            for i in i0..=i1 {
                let k = self.ix(i, j);
                for l in 0..3 {
                    self.oc[l][k] &= nb;
                    self.own[l][k] &= nb;
                }
                self.ov[k] &= nb;
                self.vd[k] &= nb;
            }
        }
    }
}
