//! Objects, the piece graph per net (via counts between parts) and the negotiation loop.
use crate::grid::{Grid, NetPath, DX, DY};
use crate::search::{pair_paths, search, single_path, Found, Goal, Params, Reach, Req, St, Start};
use std::collections::HashMap;

#[derive(Clone, Debug)]
pub struct Anchor {
    pub node: usize,
    pub lmask: u8,
    pub i: i32,
    pub j: i32,
    pub extra: u8,
}

#[derive(Clone, Debug)]
pub struct Laid {
    pub path: NetPath,
    pub a: usize,
    pub b: usize,
    pub es: u8,
    pub w: u8,
}

#[derive(Clone)]
pub struct Net {
    pub name: String,
    pub bit: u32,
    pub maxv: u8,
    pub base_maxv: u8,
    pub has_pad: Vec<bool>,
    pub base_nodes: usize,
    pub edges: Vec<(usize, usize, u8)>,
    pub uf: Vec<usize>,
    pub pad_node: HashMap<String, usize>,
    pub pad_xy: HashMap<String, (i32, i32)>,
    pub anchors: Vec<Anchor>,
    pub base_anchors: usize,
    pub laid: Vec<Laid>,
}

impl Net {
    fn find(&self, mut a: usize) -> usize {
        while self.uf[a] != a {
            a = self.uf[a];
        }
        a
    }
    fn reset(&mut self) {
        self.has_pad.truncate(self.base_nodes);
        self.edges.clear();
        self.uf = (0..self.base_nodes).collect();
        self.anchors.truncate(self.base_anchors);
        self.laid.clear();
        self.maxv = self.base_maxv;
    }
    fn add_node(&mut self) -> usize {
        self.has_pad.push(false);
        self.uf.push(self.uf.len());
        self.uf.len() - 1
    }
    fn link(&mut self, a: usize, b: usize, w: u8) {
        self.edges.push((a, b, w));
        let (ra, rb) = (self.find(a), self.find(b));
        if ra != rb {
            self.uf[ra.max(rb)] = ra.min(rb);
        }
    }
    /// Most vias from this node to a pad of its piece.
    pub fn ecc(&self, n: usize) -> u8 {
        let mut d = vec![u8::MAX; self.has_pad.len()];
        d[n] = 0;
        let mut todo = vec![n];
        while let Some(a) = todo.pop() {
            for &(x, y, w) in &self.edges {
                for (p, q) in [(x, y), (y, x)] {
                    if p == a && d[a].saturating_add(w) < d[q] {
                        d[q] = d[a] + w;
                        todo.push(q);
                    }
                }
            }
        }
        (0..d.len()).filter(|&k| self.has_pad[k] && d[k] != u8::MAX).map(|k| d[k]).max().unwrap_or(0)
    }
}

#[derive(Clone, Debug)]
pub enum Leg {
    Single { net: usize, a: String, b: String, margin: i32 },
    Pair { na: usize, a1: String, b1: String, nb: usize, a2: String, b2: String, margin: i32 },
}

#[derive(Clone, Debug, Default)]
pub struct LegOut {
    pub ok: bool,
    pub why: String,
    pub vias: [u8; 2],
    pub len: [f32; 2],
    pub side: f32,
    pub alone: [f32; 2],
    pub class5: bool,
    pub paths: Vec<(usize, NetPath)>,
}

pub struct Object {
    pub name: String,
    pub nets: Vec<usize>,
    pub legs: Vec<Leg>,
    pub out: Vec<LegOut>,
    pub fixed: bool,
    pub via_cost: f32,
}

#[derive(Clone, Debug)]
pub struct Rules {
    pub pen0: f32,
    pub grow: f32,
    pub h_inc: f32,
    pub max_pass: usize,
    pub alone_max: f32,
    pub merge_r: i32,
    pub end_w: f32,
    pub via5_per_group: usize,
    pub via5: u8,
    pub drop_vias: u8,
}

impl Default for Rules {
    fn default() -> Self {
        Rules { pen0: 0.5, grow: 1.5, h_inc: 0.3, max_pass: 20, alone_max: 5.0, merge_r: 50, end_w: 2.0, via5_per_group: 2, via5: 5, drop_vias: 1 }
    }
}

pub struct Router {
    pub g: Grid,
    pub p: Params,
    pub rules: Rules,
    pub nets: Vec<Net>,
    pub objs: Vec<Object>,
    pub log: Vec<String>,
    pub pops: u64,
    pub secs: f32,
    pub verbose: bool,
    pub t0: std::time::Instant,
}

struct GoalMaps {
    win: (i32, i32, i32, i32),
    gdir: Vec<u16>,
    gv: Vec<u8>,
    hbox: (i32, i32, i32, i32),
    any: bool,
}

impl Router {
    fn obj_mask(&self, o: usize) -> u32 {
        self.objs[o].nets.iter().map(|&n| self.nets[n].bit).fold(0, |a, b| a | b)
    }

    /// Goal cells of the piece that holds `node`: its anchors, and a square tee onto its routed lines.
    fn goals(&self, n: usize, node: usize, win: (i32, i32, i32, i32), maxv: u8) -> GoalMaps {
        let net = &self.nets[n];
        let (ww, wh) = (win.2 - win.0 + 1, win.3 - win.1 + 1);
        let mut gm = GoalMaps { win, gdir: vec![0; (3 * ww * wh) as usize], gv: vec![0; (3 * ww * wh) as usize], hbox: (i32::MAX, i32::MAX, i32::MIN, i32::MIN), any: false };
        let root = net.find(node);
        let put = |gm: &mut GoalMaps, l: usize, i: i32, j: i32, dirs: u16, e: u8| {
            if i < win.0 || j < win.1 || i > win.2 || j > win.3 || e > maxv {
                return;
            }
            let k = (l as i32 * ww * wh + (j - win.1) * ww + (i - win.0)) as usize;
            if gm.gdir[k] == 0 || maxv - e > gm.gv[k] {
                gm.gv[k] = maxv - e;
            }
            gm.gdir[k] |= dirs;
            gm.hbox = (gm.hbox.0.min(i), gm.hbox.1.min(j), gm.hbox.2.max(i), gm.hbox.3.max(j));
            gm.any = true;
        };
        let mut ecc: HashMap<usize, u8> = HashMap::new();
        for a in &net.anchors {
            if net.find(a.node) != root {
                continue;
            }
            let e = *ecc.entry(a.node).or_insert_with(|| net.ecc(a.node)) + a.extra;
            for l in 0..3 {
                if a.lmask & (1 << l) != 0 {
                    put(&mut gm, l, a.i, a.j, 0x1FF, e);
                }
            }
        }
        for ld in &net.laid {
            if net.find(ld.a) != root {
                continue;
            }
            let (ea, eb) = (*ecc.entry(ld.a).or_insert_with(|| net.ecc(ld.a)), *ecc.entry(ld.b).or_insert_with(|| net.ecc(ld.b)));
            for (t, (l, pl)) in ld.path.segs.iter().enumerate() {
                let e = (ld.es + t as u8 + ea).max(ld.w - ld.es - t as u8 + eb);
                for w in pl.windows(2) {
                    let (sx, sy) = ((w[1].0 - w[0].0).signum(), (w[1].1 - w[0].1).signum());
                    let len = (w[1].0 - w[0].0).abs().max((w[1].1 - w[0].1).abs());
                    let k = (0..8).find(|&k| DX[k] == sx && DY[k] == sy).unwrap();
                    for q in 9..=(len - 9) {
                        put(&mut gm, *l as usize, w[0].0 + q * sx, w[0].1 + q * sy, (1 << ((k + 2) % 8)) | (1 << ((k + 6) % 8)), e);
                    }
                }
            }
        }
        gm
    }

    /// Where a found single path ended: the node it joins (a tee makes one), and the vias between that node and the path.
    fn land(&mut self, n: usize, end: St) -> (usize, u8) {
        let net = &mut self.nets[n];
        for a in &net.anchors {
            if a.i == end.i && a.j == end.j && a.lmask & (1 << end.l) != 0 {
                return (a.node, a.extra);
            }
        }
        for x in 0..net.laid.len() {
            let ld = net.laid[x].clone();
            for (t, (l, pl)) in ld.path.segs.iter().enumerate() {
                if *l != end.l {
                    continue;
                }
                for w in pl.windows(2) {
                    let (ax, ay, bx, by) = (w[0].0, w[0].1, w[1].0, w[1].1);
                    let on = (bx - ax) * (end.j - ay) == (by - ay) * (end.i - ax) && end.i >= ax.min(bx) && end.i <= ax.max(bx) && end.j >= ay.min(by) && end.j <= ay.max(by);
                    if on {
                        let m = net.add_node();
                        let da = ld.es + t as u8;
                        net.edges.retain(|e| !(e.0 == ld.a && e.1 == ld.b && e.2 == ld.w));
                        net.link(ld.a, m, da);
                        net.link(m, ld.b, ld.w - da);
                        net.anchors.push(Anchor { node: m, lmask: 1 << end.l, i: end.i, j: end.j, extra: 0 });
                        return (m, 0);
                    }
                }
            }
        }
        panic!("{}: path end ({}, {}) is on no goal", net.name, end.i, end.j);
    }

    fn win_of(&self, pts: &[(i32, i32)], margin: i32) -> (i32, i32, i32, i32) {
        let i0 = pts.iter().map(|p| p.0).min().unwrap() - margin;
        let j0 = pts.iter().map(|p| p.1).min().unwrap() - margin;
        let i1 = pts.iter().map(|p| p.0).max().unwrap() + margin;
        let j1 = pts.iter().map(|p| p.1).max().unwrap() + margin;
        (i0.max(0), j0.max(0), i1.min(self.g.nx - 1), j1.min(self.g.ny - 1))
    }

    fn piece_pts(&self, n: usize, node: usize) -> Vec<(i32, i32)> {
        let net = &self.nets[n];
        let root = net.find(node);
        net.anchors.iter().filter(|a| net.find(a.node) == root).map(|a| (a.i, a.j)).collect()
    }

    /// Search from explicit starts to the piece of `to`; lays nothing.
    fn find_single(&mut self, o: usize, n: usize, starts: &[Start], to: usize, win: (i32, i32, i32, i32), maxv: u8) -> Option<Found> {
        let gm = self.goals(n, to, win, maxv);
        if !gm.any || starts.is_empty() {
            return None;
        }
        let req = Req { bit: self.nets[n].bit, bit_b: 0, obj: self.obj_mask(o), starts, goal: Goal::Cells { gdir: &gm.gdir, gv: &gm.gv }, win: gm.win, hbox: gm.hbox, maxv };
        let f = search(&self.g, &self.p, &req);
        if let Some(f) = &f {
            self.pops += f.pops;
        }
        f
    }

    fn commit(&mut self, n: usize, path: NetPath, a: usize, es: u8, end: St) {
        let (b, eg) = self.land(n, end);
        let w = es + path.vias.len() as u8 + eg;
        let net = &mut self.nets[n];
        net.link(a, b, w);
        net.laid.push(Laid { path: path.clone(), a, b, es, w });
        self.g.stamp(net.bit, &path);
    }

    /// The cells of the piece's laid lines that a path may tee onto (as `goals` offers them).
    fn tee_cells(&self, n: usize, node: usize) -> Vec<(u8, i32, i32)> {
        let net = &self.nets[n];
        let root = net.find(node);
        let mut out = Vec::new();
        for ld in net.laid.iter().filter(|ld| net.find(ld.a) == root) {
            for (l, pl) in &ld.path.segs {
                for w in pl.windows(2) {
                    let (sx, sy) = ((w[1].0 - w[0].0).signum(), (w[1].1 - w[0].1).signum());
                    let len = (w[1].0 - w[0].0).abs().max((w[1].1 - w[0].1).abs());
                    for q in 9..=(len - 9) {
                        out.push((*l, w[0].0 + q * sx, w[0].1 + q * sy));
                    }
                }
            }
        }
        out
    }

    fn starts_of(&self, n: usize, node: usize) -> Vec<(Start, usize, u8)> {
        let net = &self.nets[n];
        let root = net.find(node);
        let mut ecc: HashMap<usize, u8> = HashMap::new();
        let mut out = Vec::new();
        for a in net.anchors.iter().filter(|a| net.find(a.node) == root) {
            let e = *ecc.entry(a.node).or_insert_with(|| net.ecc(a.node)) + a.extra;
            for l in 0..3u8 {
                if a.lmask & (1 << l) != 0 {
                    out.push((Start { l, i: a.i, j: a.j, d: 8, v: e, cost: 0.0 }, a.node, a.extra));
                }
            }
        }
        out
    }

    fn route_single(&mut self, o: usize, n: usize, a: &str, b: &str, margin: i32) -> LegOut {
        let mut out = LegOut::default();
        let (na, nb) = match (self.nets[n].pad_node.get(a), self.nets[n].pad_node.get(b)) {
            (Some(x), Some(y)) => (*x, *y),
            _ => {
                out.why = "pad not on the net".into();
                return out;
            }
        };
        if self.nets[n].find(na) == self.nets[n].find(nb) {
            out.ok = true;
            out.why = "already joined".into();
            return out;
        }
        let st = self.starts_of(n, na);
        let mut pts = self.piece_pts(n, na);
        pts.extend(self.piece_pts(n, nb));
        let win = self.win_of(&pts, margin);
        let starts: Vec<Start> = st.iter().map(|s| s.0).collect();
        let maxv = self.nets[n].maxv;
        // a drop (one part joining a piece of several) is first tried with `drop_vias` vias of its own: what it saves
        // is the budget of the parts that join after it
        let parts = |s: &Self, node: usize| (0..s.nets[n].has_pad.len()).filter(|&k| s.nets[n].has_pad[k] && s.nets[n].find(k) == s.nets[n].find(node)).count();
        let mut found = None;
        if parts(self, na) == 1 && parts(self, nb) >= 2 {
            let v0 = starts.iter().map(|s| s.v).min().unwrap_or(0);
            if v0 + self.rules.drop_vias < maxv {
                found = self.find_single(o, n, &starts, nb, win, v0 + self.rules.drop_vias);
            }
        }
        if found.is_none() {
            found = self.find_single(o, n, &starts, nb, win, maxv);
        }
        match found {
            Some(f) => {
                let s0 = f.states[0];
                let (node, es) = st.iter().find(|s| s.0.i == s0.i && s.0.j == s0.j && s.0.l == s0.l).map(|s| (s.1, s.2)).unwrap();
                let path = single_path(&f.states);
                out.ok = true;
                out.vias[0] = path.vias.len() as u8;
                out.len[0] = path.len_mm();
                out.paths.push((n, path.clone()));
                self.commit(n, path, node, es, *f.states.last().unwrap());
            }
            None => out.why = format!("no way within {} vias: {}", maxv, crate::search::last_why()),
        }
        out
    }

    fn restamp(&mut self, o: usize) {
        let bits = self.obj_mask(o);
        let all: Vec<(u32, NetPath)> = self.objs[o].nets.iter().flat_map(|&n| self.nets[n].laid.iter().map(move |l| (n, l.path.clone()))).map(|(n, p)| (self.nets[n].bit, p)).collect();
        let mut refs: Vec<&NetPath> = all.iter().map(|x| &x.1).collect();
        let extra: Vec<NetPath> = self.objs[o].out.iter().flat_map(|l| l.paths.iter().map(|p| p.1.clone())).collect();
        refs.extend(extra.iter());
        self.g.clear(bits, &refs);
        for (bit, p) in &all {
            self.g.stamp(*bit, p);
        }
    }

    /// A pair leg, searched from its first end and, when that finds no way, from its other end: the end where the pair
    /// has little room is threaded best while the search is still small (run x1: from the mux, F3 came within 0.6 mm
    /// of the finger pocket after 4 M states and never got in; run p8: from the tighter end only, two I2C0 legs failed
    /// that the first order lays).
    fn route_pair(&mut self, o: usize, na: usize, a1: &str, b1: &str, nb: usize, a2: &str, b2: &str, margin: i32) -> LegOut {
        let first = self.route_pair_dir(o, na, a1, b1, nb, a2, b2, margin);
        if first.ok || first.why.starts_with("pad") || first.why.starts_with("one line") {
            return first;
        }
        let back = self.route_pair_dir(o, na, b1, a1, nb, b2, a2, margin);
        if back.ok { back } else { first }
    }

    /// A pair leg: the centre line between the two ends' merge discs, then each line's way to its pads at both ends.
    fn route_pair_dir(&mut self, o: usize, na: usize, a1: &str, b1: &str, nb: usize, a2: &str, b2: &str, margin: i32) -> LegOut {
        let mut out = LegOut::default();
        let nn = [na, nb];
        let pads = [[a1, b1], [a2, b2]];
        let mut node = [[0usize; 2]; 2];
        let mut xy = [[(0i32, 0i32); 2]; 2];
        for q in 0..2 {
            for e in 0..2 {
                match (self.nets[nn[q]].pad_node.get(pads[q][e]), self.nets[nn[q]].pad_xy.get(pads[q][e])) {
                    (Some(x), Some(y)) => {
                        node[q][e] = *x;
                        xy[q][e] = *y;
                    }
                    _ => {
                        out.why = "pad not on the net".into();
                        return out;
                    }
                }
            }
        }
        let joined = |s: &Self, q: usize| s.nets[nn[q]].find(node[q][0]) == s.nets[nn[q]].find(node[q][1]);
        if joined(self, 0) && joined(self, 1) {
            out.ok = true;
            out.why = "already joined".into();
            return out;
        }
        if joined(self, 0) || joined(self, 1) {
            out.why = "one line of the pair is joined already".into();
            return out;
        }
        let mid = |e: usize| ((xy[0][e].0 + xy[1][e].0) / 2, (xy[0][e].1 + xy[1][e].1) / 2);
        let (ma, mb) = (mid(0), mid(1));
        let win = self.win_of(&[ma, mb], margin);
        let r = self.rules.merge_r;
        let ecc = |s: &Self, e: usize| (0..2).map(|q| s.nets[nn[q]].ecc(node[q][e])).max().unwrap();
        let maxv = self.nets[na].maxv.min(self.nets[nb].maxv);
        let fixed = ecc(self, 0) + ecc(self, 1);
        if fixed > maxv {
            out.why = format!("no pair way within {} vias", maxv);
            return out;
        }
        // reach[q][e]: from where line q can go on to its pads of end e, at what cost and with how many vias
        let am = (self.rules.alone_max / 0.05) as i32;
        let flood_max = self.rules.alone_max * self.p.lc.iter().cloned().fold(f32::INFINITY, f32::min);
        let ew = self.rules.end_w;
        let mut reach: Vec<Vec<Reach>> = Vec::new();
        for q in 0..2 {
            let mut row = Vec::new();
            for e in 0..2 {
                let mut st: Vec<Start> = self.starts_of(nn[q], node[q][e]).into_iter().map(|s| Start { v: 0, ..s.0 }).collect();
                st.retain(|s| (s.i - xy[q][e].0).abs() <= am && (s.j - xy[q][e].1).abs() <= am);
                // the end's piece may hold lines laid already (the bus this part joins): the pair may end beside them
                // anywhere inside its window and tee on, as a drop joins a bus (the vias of the tee are checked when
                // the way out is searched), so the reach floods from them too
                st.extend(self.tee_cells(nn[q], node[q][e]).into_iter().filter(|c| c.1 >= win.0 && c.2 >= win.1 && c.1 <= win.2 && c.2 <= win.3).map(|(l, i, j)| Start { l, i, j, d: 8, v: 0, cost: 0.0 }));
                let mut pts: Vec<(i32, i32)> = st.iter().map(|s| (s.i, s.j)).collect();
                pts.push(xy[q][e]);
                let w = self.win_of(&pts, am + 10);
                let req = Req { bit: self.nets[nn[q]].bit, bit_b: 0, obj: self.obj_mask(o), starts: &st, goal: Goal::Flood { max: flood_max }, win: w, hbox: w, maxv: 2 };
                let mut pp = self.p.clone();
                pp.plain = true;
                let f = search(&self.g, &pp, &req).unwrap();
                self.pops += f.pops;
                row.push(f.reach.unwrap());
            }
            reach.push(row);
        }
        struct Line {
            n: usize,
            whole: NetPath,
            enda: St,
            endb: St,
        }
        let mut best: Option<(f32, LegOut, Vec<Line>)> = None;
        let mut pair_why = String::new();
        // tries: every layer; then without the end layer a way out failed on
        let mut tries: Vec<(u8, u8, u8)> = vec![(0, 7, 7)];
        let mut x = 0;
        while x < tries.len() && x < 3 {
            let (reserve, sl, gl) = tries[x];
            x += 1;
            let mut fail: (u8, u8) = (0, 0);
            for side in 0..2usize {
                // side 0: line a on the left of the direction of travel
                let (bl, br) = (self.nets[nn[side]].bit, self.nets[nn[1 - side]].bit);
                let (ra, rb) = (&reach[side][0], &reach[1 - side][0]);
                let mut starts = Vec::new();
                for j in (ma.1 - am)..=(ma.1 + am) {
                    for i in (ma.0 - am)..=(ma.0 + am) {
                        for l in 0..3usize {
                            if sl & (1 << l) == 0 {
                                continue;
                            }
                            for k in 0..8usize {
                                let of = crate::search::off(k);
                                // the pair leaves heading k: its lines' ends are the cells beside the centre
                                if let (Some((ca, va)), Some((cb, vb))) = (ra.at(l, i + of.0, j + of.1), rb.at(l, i - of.0, j - of.1)) {
                                    starts.push(Start { l: l as u8, i, j, d: k as u8, v: va.max(vb), cost: ew * (ca + cb) });
                                }
                            }
                        }
                    }
                }
                if std::env::var("NROUTE_DEBUG").is_ok() {
                    let cnt = |r: &Reach| -> Vec<usize> { (0..3).map(|l| { let n = r.cost.len() / 3; r.cost[l * n..(l + 1) * n].iter().filter(|c| c.is_finite()).count() }).collect() };
                    eprintln!("pair {} {} side {}: mids {:?} {:?} starts {} reach a {:?} {:?} b {:?} {:?} maxv {} fixed {}", a1, a2, side, ma, mb, starts.len(), cnt(&reach[0][0]), cnt(&reach[1][0]), cnt(&reach[0][1]), cnt(&reach[1][1]), maxv, fixed);
                }
                if starts.is_empty() {
                    pair_why = "no cell from which both lines reach their pads of the first end within alone_max".into();
                    continue;
                }
                let req = Req { bit: bl, bit_b: br, obj: self.obj_mask(o), starts: &starts, goal: Goal::Ends { ra: &reach[side][1], rb: &reach[1 - side][1], lmask: gl, w: ew }, win, hbox: win, maxv: maxv - fixed - reserve };
                let f = match search(&self.g, &self.p, &req) {
                    Some(f) => f,
                    None => {
                        pair_why = format!("the pair's centre line: {}", crate::search::last_why());
                        continue;
                    }
                };
                self.pops += f.pops;
                let pp = pair_paths(&f.states);
                let vp = pp[0].vias.len() as u8;
                let (h0, hn) = (f.states[1].d, f.states.last().unwrap().d);
                // lay the pair for the trial, then the four ways out; the trial copper comes off again below
                let lines = [(nn[side], pp[0].clone()), (nn[1 - side], pp[1].clone())];
                let mut temp: Vec<NetPath> = Vec::new();
                let mut done: Vec<Line> = Vec::new();
                let mut cost = f.cost;
                let mut lo = LegOut::default();
                // the ways out are laid one line after the other: the first may take the second's way, so a failure
                // is tried once more with the other line first
                for order in 0..2usize {
                if order == 1 {
                    if done.len() == 2 {
                        break;
                    }
                    let refs: Vec<&NetPath> = temp.iter().collect();
                    self.g.clear(self.obj_mask(o), &refs);
                    self.restamp(o);
                }
                temp.clear();
                for (n, p) in &lines {
                    let bit = self.nets[*n].bit;
                    self.g.stamp(bit, p);
                    temp.push(p.clone());
                }
                done.clear();
                cost = f.cost;
                lo = LegOut { ok: true, side: pp[0].len_mm().min(pp[1].len_mm()), ..Default::default() };
                for (n, p) in [&lines[order], &lines[1 - order]] {
                    let (n, q) = (*n, if *n == na { 0 } else { 1 });
                    let bit = self.nets[n].bit;
                    let (l0, p0) = (p.segs[0].0, p.segs[0].1[0]);
                    let (ln, pn) = (p.segs.last().unwrap().0, *p.segs.last().unwrap().1.last().unwrap());
                    // a way out leaves the line's end along the line's own end segment (not the centre's heading:
                    // after a turn the two differ, and the joint bent by 90 degrees, run f1)
                    let heading = |a: (i32, i32), b: (i32, i32), dflt: u8| -> u8 {
                        let (sx, sy) = ((b.0 - a.0).signum(), (b.1 - a.1).signum());
                        (0..8).find(|&k| DX[k] == sx && DY[k] == sy).map_or(dflt, |k| k as u8)
                    };
                    let first = &p.segs[0].1;
                    let last = &p.segs.last().unwrap().1;
                    let h_in = if first.len() > 1 { heading(first[0], first[1], h0) } else { h0 };
                    let h_out = if last.len() > 1 { heading(last[last.len() - 2], last[last.len() - 1], hn) } else { hn };
                    let ea = self.nets[n].ecc(node[q][0]);
                    let bw = |s: &Self, c: (i32, i32), e: usize| {
                        let mut pts = s.piece_pts(n, node[q][e]);
                        pts.retain(|x| (x.0 - c.0).abs() <= 2 * r + 40 && (x.1 - c.1).abs() <= 2 * r + 40);
                        pts.push(c);
                        s.win_of(&pts, am + 10)
                    };
                    let nmax = self.nets[n].maxv;
                    let wb = bw(self, pn, 1);
                    let fb = match self.find_single(o, n, &[Start { l: ln, i: pn.0, j: pn.1, d: h_out, v: ea + vp, cost: 0.0 }], node[q][1], wb, nmax) {
                        Some(x) => x,
                        None => {
                            fail.1 |= 1 << ln;
                            pair_why = format!("the way out of {} at the far end: {}", self.nets[n].name, crate::search::last_why());
                            break;
                        }
                    };
                    let pb = single_path(&fb.states);
                    let endb = *fb.states.last().unwrap();
                    self.g.stamp(bit, &pb);
                    temp.push(pb.clone());
                    // the far end as it really is: its vias count against the near end's way out
                    let gb = self.goals(n, node[q][1], (endb.i, endb.j, endb.i, endb.j), nmax);
                    let eb_real = nmax - gb.gv[endb.l as usize];
                    let wa = bw(self, p0, 0);
                    let fa = match self.find_single(o, n, &[Start { l: l0, i: p0.0, j: p0.1, d: (h_in + 4) % 8, v: eb_real + pb.vias.len() as u8 + vp, cost: 0.0 }], node[q][0], wa, nmax) {
                        Some(x) => x,
                        None => {
                            fail.0 |= 1 << l0;
                            pair_why = format!("the way out of {} at the near end: {}", self.nets[n].name, crate::search::last_why());
                            break;
                        }
                    };
                    let pa = single_path(&fa.states);
                    self.g.stamp(bit, &pa);
                    temp.push(pa.clone());
                    lo.alone[q] = pa.len_mm().max(pb.len_mm());
                    if lo.alone[q] > self.rules.alone_max {
                        pair_why = format!("{} would run {:.1} mm alone at an end (limit {})", self.nets[n].name, lo.alone[q], self.rules.alone_max);
                        if pa.len_mm() > self.rules.alone_max {
                            fail.0 |= 1 << l0;
                        } else {
                            fail.1 |= 1 << ln;
                        }
                        break;
                    }
                    cost += fa.cost + fb.cost;
                    let whole = pa.reversed().join(p.clone()).join(pb);
                    if whole.sharp() {
                        // a line that bends by more than 45 degrees (where a way out meets the pair, or at the pair's
                        // first turn) breaks the H / V / 45 rule: this try has no legal way
                        pair_why = format!("{} would bend by more than 45 degrees", self.nets[n].name);
                        fail.0 |= 1 << l0;
                        break;
                    }
                    lo.vias[q] = whole.vias.len() as u8;
                    lo.len[q] = whole.len_mm();
                    done.push(Line { n, whole, enda: *fa.states.last().unwrap(), endb });
                }
                }
                let refs: Vec<&NetPath> = temp.iter().collect();
                self.g.clear(self.obj_mask(o), &refs);
                self.restamp(o);
                if std::env::var("NROUTE_DEBUG").is_ok() {
                    eprintln!("pair try reserve {} sl {} gl {} side {}: vp {} ends {:?} {:?} done {} fail {:?} cost {:.1} alone {:?}", reserve, sl, gl, side, vp, f.states[0], f.states.last().unwrap(), done.len(), fail, cost, lo.alone);
                }
                if done.len() == 2 && best.as_ref().map_or(true, |b| cost < b.0) {
                    best = Some((cost, lo, done));
                }
            }
            if best.is_some() {
                break;
            }
            for t in [(reserve, sl & !fail.0, gl & !fail.1)] {
                if t.1 != 0 && t.2 != 0 && !tries.contains(&t) && fail != (0, 0) {
                    tries.push(t);
                }
            }
        }
        match best {
            Some((_, mut lo, done)) => {
                for ln in done {
                    // the path starts on the a end's goal: that is its start node; its far end lands like any path
                    let (a_node, es) = self.land(ln.n, ln.enda);
                    lo.paths.push((ln.n, ln.whole.clone()));
                    self.commit(ln.n, ln.whole, a_node, es, ln.endb);
                }
                lo
            }
            None => {
                out.why = format!("no pair way within {} vias: {}", maxv, pair_why);
                out
            }
        }
    }

    fn rip(&mut self, o: usize) {
        let bits = self.obj_mask(o);
        let paths: Vec<NetPath> = self.objs[o].out.iter().flat_map(|l| l.paths.iter().map(|p| p.1.clone())).collect();
        let refs: Vec<&NetPath> = paths.iter().collect();
        self.g.clear(bits, &refs);
        for n in self.objs[o].nets.clone() {
            self.nets[n].reset();
        }
        self.objs[o].out.clear();
    }

    fn route_leg(&mut self, o: usize, leg: &Leg) -> LegOut {
        // a group may price its vias itself (a bus of many parts keeps them for the parts still to join)
        let keep = self.p.via_cost;
        if self.objs[o].via_cost > 0.0 {
            self.p.via_cost = self.objs[o].via_cost;
        }
        let r = match leg {
            Leg::Single { net, a, b, margin } => self.route_single(o, *net, a, b, *margin),
            Leg::Pair { na, a1, b1, nb, a2, b2, margin } => self.route_pair(o, *na, a1, b1, *nb, a2, b2, *margin),
        };
        self.p.via_cost = keep;
        r
    }

    /// Lay every leg of the object in order. A leg with no way inside the via limit is tried once more in the
    /// pre-approved class (one via more) while the group has fewer than `via5_per_group` nets in it.
    pub fn route_object(&mut self, o: usize) {
        self.rip(o);
        let legs = self.objs[o].legs.clone();
        for leg in &legs {
            let mut r = self.route_leg(o, leg);
            if !r.ok {
                let nets: Vec<usize> = match leg {
                    Leg::Single { net, .. } => vec![*net],
                    Leg::Pair { na, nb, .. } => vec![*na, *nb],
                };
                let raised = self.objs[o].nets.iter().filter(|&&n| self.nets[n].maxv > self.nets[n].base_maxv).count();
                let need = nets.iter().filter(|&&n| self.nets[n].maxv == self.nets[n].base_maxv).count();
                if need > 0 && raised + need <= self.rules.via5_per_group && nets.iter().all(|&n| self.nets[n].base_maxv < self.rules.via5) {
                    let old: Vec<u8> = nets.iter().map(|&n| self.nets[n].maxv).collect();
                    for &n in &nets {
                        self.nets[n].maxv = self.rules.via5;
                    }
                    r = self.route_leg(o, leg);
                    r.class5 = r.ok;
                    if !r.ok {
                        for (x, &n) in nets.iter().enumerate() {
                            self.nets[n].maxv = old[x];
                        }
                    }
                }
            }
            if self.verbose {
                eprintln!("  {} leg {}: {} vias {:?} len {:.1} / {:.1} side {:.1} alone {:.1} / {:.1} {} [{} pops, {:.1} s]", self.objs[o].name, self.objs[o].out.len(), if r.ok { "ok" } else { "OPEN" }, r.vias, r.len[0], r.len[1], r.side, r.alone[0], r.alone[1], r.why, self.pops, self.t0.elapsed().as_secs_f32());
            }
            self.objs[o].out.push(r);
        }
    }

    /// Cells and vias of the object that lie in another object's claim: (layer or 3 for a via, cell index).
    pub fn conflicts(&self, o: usize) -> Vec<(u8, usize)> {
        let obj = self.obj_mask(o);
        let mut bad = Vec::new();
        for lo in &self.objs[o].out {
            for (_, p) in &lo.paths {
                for (l, i, j) in p.cells() {
                    let k = self.g.ix(i, j);
                    if self.g.oc[l as usize][k] & !obj != 0 {
                        bad.push((l, k));
                    }
                }
                for &(i, j) in &p.vias {
                    let k = self.g.ix(i, j);
                    if (self.g.ov[k] | self.g.vd[k]) & !obj != 0 {
                        bad.push((3, k));
                    }
                }
            }
        }
        bad
    }

    /// Links the object holds closed: a pair leg counts two, a single one.
    fn closed(&self, o: usize) -> usize {
        self.objs[o].out.iter().zip(self.objs[o].legs.iter()).filter(|(l, _)| l.ok).map(|(_, g)| if matches!(g, Leg::Pair { .. }) { 2 } else { 1 }).sum()
    }

    /// The other objects whose claims an object's copper lies in.
    fn clash_owners(&self, o: usize) -> Vec<usize> {
        let mut bits = 0u32;
        let obj = self.obj_mask(o);
        for (l, k) in self.conflicts(o) {
            bits |= if l == 3 { self.g.ov[k] | self.g.vd[k] } else { self.g.oc[l as usize][k] };
        }
        bits &= !obj;
        (0..self.objs.len()).filter(|&x| x != o && self.obj_mask(x) & bits != 0).collect()
    }

    fn open(&self, o: usize) -> usize {
        self.objs[o].out.iter().filter(|l| !l.ok).count()
    }

    /// PathFinder: lay everything with foreign claims as a growing price, re-lay what clashes or is open, then make the
    /// rest legal with foreign claims as blocks. `only`: the objects to route; the others keep their copper.
    pub fn negotiate(&mut self, only: &[usize]) {
        let t0 = std::time::Instant::now();
        let mut todo: Vec<usize> = only.to_vec();
        self.p.hard = false;
        self.p.pen = self.rules.pen0;
        let mut prev_open = usize::MAX;
        for pass in 0..self.rules.max_pass {
            for &o in &todo {
                self.route_object(o);
            }
            let mut next = Vec::new();
            let mut nbad = 0;
            for &o in only {
                let bad = self.conflicts(o);
                if !bad.is_empty() {
                    nbad += 1;
                    if std::env::var("NROUTE_DEBUG").is_ok() {
                        let owners: Vec<String> = self.clash_owners(o).iter().map(|&x| self.objs[x].name.clone()).collect();
                        let (l, k) = bad[0];
                        eprintln!("  clash {} ({} cells) with {:?}, first at layer {} ({:.2}, {:.2})", self.objs[o].name, bad.len(), owners, l, 99.0 + (k as i32 % self.g.nx) as f32 * 0.05, 96.0 + (k as i32 / self.g.nx) as f32 * 0.05);
                    }
                    for (l, k) in &bad {
                        if *l == 3 {
                            self.g.histv[*k] += self.rules.h_inc;
                        } else {
                            self.g.hist[*l as usize][*k] += self.rules.h_inc;
                        }
                    }
                    next.push(o);
                }
            }
            let open: usize = only.iter().map(|&o| self.open(o)).sum();
            self.log.push(format!("pass {} pen {:.2}: {} objects in conflict, {} legs open, {} pops", pass, self.p.pen, nbad, open, self.pops));
            self.secs = t0.elapsed().as_secs_f32();
            if self.verbose {
                eprintln!("{} [{:.1} s]", self.log.last().unwrap(), self.secs);
            }
            if next.is_empty() {
                break;
            }
            // an object that is open while others clash is laid again too: the prices have moved
            for &o in only {
                if self.open(o) > 0 && !next.contains(&o) && open != prev_open {
                    next.push(o);
                }
            }
            next.sort();
            prev_open = open;
            todo = next;
            self.p.pen *= self.rules.grow;
        }
        self.p.hard = true;
        // legalise: an object still in conflict is laid again with foreign claims as blocks; when that costs it links,
        // the objects it clashes with are laid again instead, and the cheaper of the two is kept. Either way the
        // clash is gone (who was laid again holds no foreign claim), so the loop ends.
        loop {
            let bad: Vec<usize> = only.iter().cloned().filter(|&o| !self.conflicts(o).is_empty()).collect();
            let o = match bad.last() {
                Some(o) => *o,
                None => break,
            };
            let mut others = self.clash_owners(o);
            others.retain(|x| only.contains(x));
            let before_o = self.closed(o);
            let snap_o = self.snapshot(o);
            self.route_object(o);
            let loss_a = before_o.saturating_sub(self.closed(o));
            if loss_a == 0 || others.is_empty() {
                self.log.push(format!("legalise {}: {} legs open", self.objs[o].name, self.open(o)));
                continue;
            }
            let state_a = self.snapshot(o);
            self.restore(o, snap_o);
            let mut snaps = Vec::new();
            let mut loss_b = 0;
            for &x in &others {
                let before = self.closed(x);
                snaps.push((x, self.snapshot(x)));
                self.route_object(x);
                loss_b += before.saturating_sub(self.closed(x));
            }
            if loss_b < loss_a && self.conflicts(o).is_empty() {
                let names: Vec<String> = others.iter().map(|&x| self.objs[x].name.clone()).collect();
                self.log.push(format!("legalise {}: kept; laid again instead: {} ({} links lost against {})", self.objs[o].name, names.join(" "), loss_b, loss_a));
            } else {
                for (x, sn) in snaps.into_iter().rev() {
                    self.restore(x, sn);
                }
                self.restore(o, state_a);
                self.log.push(format!("legalise {}: {} legs open", self.objs[o].name, self.open(o)));
            }
        }
        // one more try, as blocks, for what stayed open: the others' copper is final now. Kept only when it closes more.
        for &o in only {
            if self.open(o) > 0 {
                let before = self.open(o);
                let snap = self.snapshot(o);
                self.route_object(o);
                let after = self.open(o);
                if after >= before {
                    self.restore(o, snap);
                }
                self.log.push(format!("retry {}: {} -> {} legs open{}", self.objs[o].name, before, after, if after >= before { " (not kept)" } else { "" }));
            }
        }
        self.log.push(format!("done: {} pops", self.pops));
        self.secs = t0.elapsed().as_secs_f32();
    }

    pub fn snapshot(&self, o: usize) -> (Vec<LegOut>, Vec<(usize, Net)>) {
        (self.objs[o].out.clone(), self.objs[o].nets.iter().map(|&n| (n, self.nets[n].clone())).collect())
    }

    pub fn restore(&mut self, o: usize, snap: (Vec<LegOut>, Vec<(usize, Net)>)) {
        self.rip(o);
        for (n, net) in snap.1 {
            self.nets[n] = net;
        }
        self.objs[o].out = snap.0;
        for lo in self.objs[o].out.clone() {
            for (n, p) in &lo.paths {
                let bit = self.nets[*n].bit;
                self.g.stamp(bit, p);
            }
        }
    }

    /// For every open leg, what it would take: one via more, two more, and for a pair the two lines apart. Measured
    /// against the final copper with foreign claims as blocks; nothing is kept. One JSON object per option.
    pub fn near_miss(&mut self, only: &[usize], mut found: impl FnMut(&str)) {
        self.p.hard = true;
        for &o in only {
            for x in 0..self.objs[o].legs.len() {
                if self.objs[o].out.get(x).map_or(true, |l| l.ok) {
                    continue;
                }
                let leg = self.objs[o].legs[x].clone();
                let nets: Vec<usize> = match &leg {
                    Leg::Single { net, .. } => vec![*net],
                    Leg::Pair { na, nb, .. } => vec![*na, *nb],
                };
                let mut opts: Vec<(String, u8, Vec<Leg>)> = vec![("one via more".into(), 1, vec![leg.clone()]), ("two vias more".into(), 2, vec![leg.clone()])];
                if let Leg::Pair { na, a1, b1, nb, a2, b2, margin } = &leg {
                    opts.push(("the two lines apart (no pair) inside the via limit".into(), 0, vec![Leg::Single { net: *na, a: a1.clone(), b: b1.clone(), margin: *margin }, Leg::Single { net: *nb, a: a2.clone(), b: b2.clone(), margin: *margin }]));
                }
                for (what, more, legs) in opts {
                    let snap = self.snapshot(o);
                    let quota = self.rules.via5_per_group;
                    self.rules.via5_per_group = 0;
                    let base = self.nets[nets[0]].base_maxv;
                    for &n in &nets {
                        self.nets[n].maxv = base + more;
                    }
                    let rs: Vec<LegOut> = legs.iter().map(|l| self.route_leg(o, l)).collect();
                    self.rules.via5_per_group = quota;
                    let ok = rs.iter().all(|r| r.ok);
                    let vias: Vec<u8> = if rs.len() == 2 { vec![rs[0].vias[0], rs[1].vias[0]] } else { rs[0].vias[..nets.len()].to_vec() };
                    let len: Vec<f32> = if rs.len() == 2 { vec![rs[0].len[0], rs[1].len[0]] } else { rs[0].len[..nets.len()].to_vec() };
                    let names: Vec<String> = nets.iter().map(|&n| format!("\"{}\"", self.nets[n].name)).collect();
                    found(&format!(
                        "{{\"object\": \"{}\", \"leg\": {}, \"nets\": [{}], \"option\": \"{}\", \"via_limit\": {}, \"found\": {}, \"vias_laid\": {:?}, \"length_mm\": {:?}, \"moves\": \"none (no other copper moves)\"}}",
                        self.objs[o].name, x, names.join(", "), what, base + more, ok, vias, len
                    ));
                    self.restore(o, snap);
                }
            }
        }
    }
}
