//! The job folder: job.txt (nets, pieces, anchors, objects, settings) and the raw maps; result.txt back.
use crate::grid::{Grid, NetPath};
use crate::route::{Anchor, Leg, LegOut, Net, Object, Router, Rules};
use crate::search::Params;
use std::collections::HashMap;
use std::fmt::Write as _;
use std::fs;

pub fn new_net(name: &str, bit: u32, maxv: u8) -> Net {
    Net { name: name.into(), bit, maxv, base_maxv: maxv, has_pad: vec![], base_nodes: 0, edges: vec![], uf: vec![], pad_node: HashMap::new(), pad_xy: HashMap::new(), anchors: vec![], base_anchors: 0, laid: vec![] }
}

impl Net {
    pub fn base_node(&mut self, has_pad: bool) -> usize {
        self.has_pad.push(has_pad);
        self.uf.push(self.uf.len());
        self.base_nodes = self.uf.len();
        self.base_nodes - 1
    }
    pub fn base_anchor(&mut self, node: usize, lmask: u8, i: i32, j: i32, extra: u8) {
        self.anchors.push(Anchor { node, lmask, i, j, extra });
        self.base_anchors = self.anchors.len();
    }
    pub fn pad(&mut self, name: &str, node: usize, i: i32, j: i32) {
        self.pad_node.insert(name.into(), node);
        self.pad_xy.insert(name.into(), (i, j));
    }
}

fn raw<T: Copy + Default>(path: &str, n: usize) -> Vec<T> {
    let b = fs::read(path).unwrap_or_else(|e| panic!("{}: {}", path, e));
    assert_eq!(b.len(), n * std::mem::size_of::<T>(), "{}: size", path);
    let mut v = vec![T::default(); n];
    unsafe { std::ptr::copy_nonoverlapping(b.as_ptr(), v.as_mut_ptr() as *mut u8, b.len()) };
    v
}

pub fn load(dir: &str) -> (Router, Vec<String>) {
    let job = fs::read_to_string(format!("{}/job.txt", dir)).expect("job.txt");
    let mut lines = job.lines();
    let head: Vec<&str> = lines.next().unwrap().split_whitespace().collect();
    assert_eq!(head[0], "grid");
    let (nx, ny): (i32, i32) = (head[1].parse().unwrap(), head[2].parse().unwrap());
    let n = (nx * ny) as usize;
    let mut g = Grid::new(nx, ny);
    for l in 0..3 {
        g.sb[l] = raw(&format!("{}/sb{}.bin", dir, l), n);
        g.mult[l] = raw(&format!("{}/mult{}.bin", dir, l), n);
    }
    g.sv = raw(&format!("{}/sv.bin", dir), n);
    g.viac = raw(&format!("{}/viac.bin", dir), n);
    let mut r = Router { g, p: Params::default(), rules: Rules::default(), nets: vec![], objs: vec![], log: vec![], pops: 0, secs: 0.0, verbose: false, t0: std::time::Instant::now() };
    let mut settings = Vec::new();
    for line in lines {
        let t: Vec<&str> = line.split_whitespace().collect();
        if t.is_empty() {
            continue;
        }
        let u = |k: usize| -> usize { t[k].parse().unwrap_or_else(|_| panic!("job.txt: {}", line)) };
        let f = |k: usize| -> f32 { t[k].parse().unwrap_or_else(|_| panic!("job.txt: {}", line)) };
        match t[0] {
            "set" => {
                settings.push(format!("{} {}", t[1], t[2]));
                match t[1] {
                    "turn" => r.p.turn = f(2),
                    "minrun" => r.p.minrun = u(2) as i32,
                    "fat_minrun" => r.p.fat_minrun = u(2) as i32,
                    "via_cost" => r.p.via_cost = f(2),
                    "lc_f" => r.p.lc[0] = f(2),
                    "lc_l3" => r.p.lc[1] = f(2),
                    "lc_b" => r.p.lc[2] = f(2),
                    "max_pops" => r.p.max_pops = u(2) as u64,
                    "hw" => r.p.hw = f(2),
                    "vbound" => r.p.vbound = u(2) != 0,
                    "own_near" => r.p.own_near = f(2),
                    "pen0" => r.rules.pen0 = f(2),
                    "grow" => r.rules.grow = f(2),
                    "h_inc" => r.rules.h_inc = f(2),
                    "max_pass" => r.rules.max_pass = u(2),
                    "alone_max" => r.rules.alone_max = f(2),
                    "merge_r" => r.rules.merge_r = u(2) as i32,
                    "end_w" => r.rules.end_w = f(2),
                    "via5_per_group" => r.rules.via5_per_group = u(2),
                    "via5" => r.rules.via5 = u(2) as u8,
                    "drop_vias" => r.rules.drop_vias = u(2) as u8,
                    k => panic!("job.txt: unknown setting {}", k),
                }
            }
            "net" => {
                assert_eq!(u(1), r.nets.len());
                r.nets.push(new_net(t[2], 1 << r.nets.len(), u(3) as u8));
            }
            "node" => {
                let k = r.nets[u(1)].base_node(u(3) != 0);
                assert_eq!(k, u(2));
            }
            "pad" => r.nets[u(1)].pad(t[3], u(2), u(4) as i32, u(5) as i32),
            "anchor" => r.nets[u(1)].base_anchor(u(2), u(3) as u8, u(4) as i32, u(5) as i32, u(6) as u8),
            "obj" => r.objs.push(Object { name: t[1].into(), nets: vec![], legs: vec![], out: vec![], fixed: false, via_cost: 0.0 }),
            "objvia" => r.objs.last_mut().unwrap().via_cost = f(1),
            "single" => {
                let o = r.objs.last_mut().unwrap();
                if !o.nets.contains(&u(1)) {
                    o.nets.push(u(1));
                }
                o.legs.push(Leg::Single { net: u(1), a: t[2].into(), b: t[3].into(), margin: u(4) as i32 });
            }
            "pair" => {
                let o = r.objs.last_mut().unwrap();
                for n in [u(1), u(4)] {
                    if !o.nets.contains(&n) {
                        o.nets.push(n);
                    }
                }
                o.legs.push(Leg::Pair { na: u(1), a1: t[2].into(), b1: t[3].into(), nb: u(4), a2: t[5].into(), b2: t[6].into(), margin: u(7) as i32 });
            }
            k => panic!("job.txt: unknown line {}", k),
        }
    }
    (r, settings)
}

pub fn result(r: &Router, settings: &[String]) -> String {
    let mut s = String::new();
    for x in settings {
        writeln!(s, "set {}", x).unwrap();
    }
    for x in &r.log {
        writeln!(s, "log {}", x).unwrap();
    }
    for o in &r.objs {
        for (x, lo) in o.out.iter().enumerate() {
            let kind = match &o.legs[x] {
                Leg::Single { net, a, b, .. } => format!("single {} {} {}", r.nets[*net].name, a, b),
                Leg::Pair { na, a1, b1, nb, a2, b2, .. } => format!("pair {} {} {} {} {} {}", r.nets[*na].name, a1, b1, r.nets[*nb].name, a2, b2),
            };
            writeln!(s, "leg {} {} {} | {} {} {} {:.3} {:.3} {:.3} {:.3} {:.3} {} | {}", o.name, x, kind, lo.ok as u8, lo.vias[0], lo.vias[1], lo.len[0], lo.len[1], lo.side, lo.alone[0], lo.alone[1], lo.class5 as u8, lo.why).unwrap();
            for (n, p) in &lo.paths {
                for (l, pl) in &p.segs {
                    let pts: Vec<String> = pl.iter().map(|q| format!("{} {}", q.0, q.1)).collect();
                    writeln!(s, "trk {} {} {} {} {}", o.name, x, r.nets[*n].name, l, pts.join(" ")).unwrap();
                }
                for v in &p.vias {
                    writeln!(s, "via {} {} {} {} {}", o.name, x, r.nets[*n].name, v.0, v.1).unwrap();
                }
            }
        }
    }
    s
}

/// The copper of the objects NOT named in `only`, from an earlier result: laid again as it was and kept.
pub fn keep(r: &mut Router, prev: &str, only: &[usize]) {
    let name_of: HashMap<String, usize> = r.nets.iter().enumerate().map(|(k, n)| (n.name.clone(), k)).collect();
    let obj_of: HashMap<String, usize> = r.objs.iter().enumerate().map(|(k, o)| (o.name.clone(), k)).collect();
    for line in prev.lines() {
        let t: Vec<&str> = line.split_whitespace().collect();
        if t.is_empty() || !["leg", "trk", "via"].contains(&t[0]) {
            continue;
        }
        let o = obj_of[t[1]];
        if only.contains(&o) {
            continue;
        }
        let x: usize = t[2].parse().unwrap();
        r.objs[o].fixed = true;
        match t[0] {
            "leg" => {
                let bar: Vec<&str> = line.split(" | ").collect();
                let v: Vec<&str> = bar[1].split_whitespace().collect();
                let fl = |k: usize| v[k].parse::<f32>().unwrap();
                r.objs[o].out.push(LegOut { ok: v[0] == "1", vias: [v[1].parse().unwrap(), v[2].parse().unwrap()], len: [fl(3), fl(4)], side: fl(5), alone: [fl(6), fl(7)], class5: v[8] == "1", why: bar.get(2).unwrap_or(&"").to_string(), paths: vec![] });
            }
            "trk" => {
                let n = name_of[t[3]];
                let pts: Vec<(i32, i32)> = t[5..].chunks(2).map(|c| (c[0].parse().unwrap(), c[1].parse().unwrap())).collect();
                r.objs[o].out[x].paths.push((n, NetPath { segs: vec![(t[4].parse().unwrap(), pts)], vias: vec![] }));
            }
            _ => {
                let n = name_of[t[3]];
                r.objs[o].out[x].paths.push((n, NetPath { segs: vec![], vias: vec![(t[4].parse().unwrap(), t[5].parse().unwrap())] }));
            }
        }
    }
    for o in 0..r.objs.len() {
        if r.objs[o].fixed {
            for lo in r.objs[o].out.clone() {
                for (n, p) in &lo.paths {
                    let bit = r.nets[*n].bit;
                    r.g.stamp(bit, p);
                }
            }
        }
    }
}
