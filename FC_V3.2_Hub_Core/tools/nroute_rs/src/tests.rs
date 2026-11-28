use crate::grid::Grid;
use crate::io::new_net;
use crate::route::{Leg, Object, Router, Rules};
use crate::search::Params;

fn router(nx: i32, ny: i32, nets: usize, maxv: u8) -> Router {
    let mut r = Router { g: Grid::new(nx, ny), p: Params::default(), rules: Rules::default(), nets: vec![], objs: vec![], log: vec![], pops: 0, secs: 0.0, verbose: false, t0: std::time::Instant::now() };
    for k in 0..nets {
        r.nets.push(new_net(&format!("N{}", k), 1 << k, maxv));
    }
    r
}

fn pad(r: &mut Router, n: usize, name: &str, i: i32, j: i32, lmask: u8) {
    let k = r.nets[n].base_node(true);
    r.nets[n].base_anchor(k, lmask, i, j, 0);
    r.nets[n].pad(name, k, i, j);
}

fn wall(r: &mut Router, i: i32, gaps: &[(i32, i32)]) {
    for j in 0..r.g.ny {
        if !gaps.iter().any(|g| j >= g.0 && j <= g.1) {
            let k = r.g.ix(i, j);
            for l in 0..3 {
                r.g.sb[l][k] = u32::MAX;
            }
        }
    }
}

fn crossing_j(r: &Router, o: usize, n: usize, i: i32) -> Vec<i32> {
    r.objs[o].out.iter().flat_map(|l| l.paths.iter().filter(|p| p.0 == n).flat_map(|p| p.1.cells())).filter(|c| c.1 == i).map(|c| c.2).collect()
}

/// A wall with a one-cell gap on the straight way and a wide gap far off: a single line takes the one-cell gap, the
/// pair cannot stay side by side through it and takes the wide one, 0.4 mm apart, never closer.
#[test]
fn pair_stays_side_by_side() {
    let mut r = router(400, 300, 3, 4);
    r.g.sv.iter_mut().for_each(|v| *v = u32::MAX);
    wall(&mut r, 200, &[(150, 150), (240, 290)]);
    for (n, dj) in [(0usize, -4), (1, 4)] {
        pad(&mut r, n, "A", 40, 150 + dj, 1);
        pad(&mut r, n, "B", 360, 150 + dj, 1);
    }
    pad(&mut r, 2, "A", 40, 100, 1);
    pad(&mut r, 2, "B", 360, 100, 1);
    r.objs.push(Object { name: "pair".into(), nets: vec![0, 1], legs: vec![Leg::Pair { na: 0, a1: "A".into(), b1: "B".into(), nb: 1, a2: "A".into(), b2: "B".into(), margin: 200 }], out: vec![], fixed: false, via_cost: 0.0 });
    r.objs.push(Object { name: "one".into(), nets: vec![2], legs: vec![Leg::Single { net: 2, a: "A".into(), b: "B".into(), margin: 200 }], out: vec![], fixed: false, via_cost: 0.0 });
    r.negotiate(&[0, 1]);
    let (p, s) = (&r.objs[0].out[0], &r.objs[1].out[0]);
    assert!(p.ok && s.ok, "{} / {}", p.why, s.why);
    assert_eq!(crossing_j(&r, 1, 2, 200), vec![150], "the single line takes the one-cell gap");
    let (ja, jb) = (crossing_j(&r, 0, 0, 200), crossing_j(&r, 0, 1, 200));
    assert!(ja.len() == 1 && jb.len() == 1 && ja[0] >= 240 && jb[0] >= 240, "the pair takes the wide gap: {:?} {:?}", ja, jb);
    assert_eq!((ja[0] - jb[0]).abs(), 8, "0.4 mm apart in the gap");
    assert!(p.side > 10.0, "side by side for {} mm", p.side);
    let cells = |n: usize| -> Vec<(u8, i32, i32)> { p.paths.iter().filter(|x| x.0 == n).flat_map(|x| x.1.cells()).collect() };
    let (a, b) = (cells(0), cells(1));
    let closest = a.iter().flat_map(|x| b.iter().filter(move |y| y.0 == x.0).map(move |y| (x.1 - y.1).pow(2) + (x.2 - y.2).pow(2))).min().unwrap();
    assert!(closest >= 64, "the two lines never come closer than 0.4 mm centre to centre: {}", closest);
    assert!(p.paths.iter().all(|x| x.1.angles_ok()), "H / V / 45, no sharp turn");
    assert!(r.conflicts(0).is_empty() && r.conflicts(1).is_empty());
}

/// Six stretches that alternate between two layers: the only way holds five vias.
fn five_via_board(maxv: u8, class5: usize) -> Router {
    let mut r = router(300, 41, 1, maxv);
    r.rules.via5_per_group = class5;
    for j in 0..41 {
        for i in 0..300 {
            let k = r.g.ix(i, j);
            r.g.sb[2][k] = u32::MAX;
            let seg = ((i - 20).max(0) / 40).min(5);
            let overlap = i >= 20 && (i - 20) % 40 < 6 && seg > 0;
            for l in 0..2 {
                if j != 20 || (seg as usize % 2 != l && !overlap) {
                    r.g.sb[l][k] = u32::MAX;
                }
            }
        }
    }
    pad(&mut r, 0, "A", 25, 20, 1);
    pad(&mut r, 0, "B", 250, 20, 2);
    r.objs.push(Object { name: "n".into(), nets: vec![0], legs: vec![Leg::Single { net: 0, a: "A".into(), b: "B".into(), margin: 50 }], out: vec![], fixed: false, via_cost: 0.0 });
    r
}

#[test]
fn five_vias_refused_at_limit_four() {
    let mut r = five_via_board(4, 0);
    r.negotiate(&[0]);
    assert!(!r.objs[0].out[0].ok, "a way with 5 vias is no way at limit 4");
    assert!(r.objs[0].out[0].paths.is_empty(), "nothing is laid for it");
    let mut rows = Vec::new();
    r.near_miss(&[0], |x| rows.push(x.to_string()));
    assert!(rows[0].contains("\"via_limit\": 5, \"found\": true, \"vias_laid\": [5]"), "the near miss names the fifth via: {}", rows[0]);
    assert!(r.objs[0].out[0].paths.is_empty(), "the near miss lays nothing");
}

#[test]
fn five_vias_found_at_limit_five() {
    let mut r = five_via_board(5, 0);
    r.negotiate(&[0]);
    assert!(r.objs[0].out[0].ok && r.objs[0].out[0].vias[0] == 5 && !r.objs[0].out[0].class5);
}

#[test]
fn pre_approved_class_takes_the_fifth_via_and_says_so() {
    let mut r = five_via_board(4, 1);
    r.negotiate(&[0]);
    assert!(r.objs[0].out[0].ok && r.objs[0].out[0].vias[0] == 5 && r.objs[0].out[0].class5);
}

/// Two lines that must cross: the first pass lays both on the cheap layer through each other, the negotiation ends
/// with no clash, and a second run gives the same copper.
#[test]
fn crossing_lines_negotiate_apart_and_repeat() {
    let run = || {
        let mut r = router(200, 200, 2, 4);
        pad(&mut r, 0, "A", 20, 100, 2);
        pad(&mut r, 0, "B", 180, 100, 2);
        pad(&mut r, 1, "A", 100, 20, 2);
        pad(&mut r, 1, "B", 100, 180, 2);
        for n in 0..2 {
            r.objs.push(Object { name: format!("o{}", n), nets: vec![n], legs: vec![Leg::Single { net: n, a: "A".into(), b: "B".into(), margin: 60 }], out: vec![], fixed: false, via_cost: 0.0 });
        }
        r.negotiate(&[0, 1]);
        r
    };
    let r = run();
    assert!(r.objs[0].out[0].ok && r.objs[1].out[0].ok);
    assert!(r.conflicts(0).is_empty() && r.conflicts(1).is_empty());
    assert!(r.log[0].contains("2 objects in conflict"), "the first pass clashes: {}", r.log[0]);
    assert_eq!(r.objs[0].out[0].vias[0] + r.objs[1].out[0].vias[0], 2, "one of them changes layer and comes back");
    let r2 = run();
    assert_eq!(crate::io::result(&r, &[]), crate::io::result(&r2, &[]));
}

/// A wall on the pads' layer only: the pair changes layer together, two vias 1.4 mm apart, and comes back.
#[test]
fn pair_changes_layer_together() {
    let mut r = router(400, 200, 2, 4);
    for j in 0..200 {
        let k = r.g.ix(200, j);
        r.g.sb[0][k] = u32::MAX;
        r.g.sb[2][k] = u32::MAX;
    }
    for (n, dj) in [(0usize, -4), (1, 4)] {
        pad(&mut r, n, "A", 40, 100 + dj, 1);
        pad(&mut r, n, "B", 360, 100 + dj, 1);
    }
    r.objs.push(Object { name: "pair".into(), nets: vec![0, 1], legs: vec![Leg::Pair { na: 0, a1: "A".into(), b1: "B".into(), nb: 1, a2: "A".into(), b2: "B".into(), margin: 80 }], out: vec![], fixed: false, via_cost: 0.0 });
    r.negotiate(&[0]);
    let p = &r.objs[0].out[0];
    assert!(p.ok, "{}", p.why);
    assert_eq!(p.vias, [2, 2], "down and back up, each line");
    let vias = |n: usize| -> Vec<(i32, i32)> { p.paths.iter().filter(|x| x.0 == n).flat_map(|x| x.1.vias.clone()).collect() };
    for a in vias(0) {
        for b in vias(1) {
            assert!((a.0 - b.0).pow(2) + (a.1 - b.1).pow(2) > 675, "plane web between the two barrels");
        }
    }
    let cells = |n: usize| -> Vec<(u8, i32, i32)> { p.paths.iter().filter(|x| x.0 == n).flat_map(|x| x.1.cells()).collect() };
    let (a, b) = (cells(0), cells(1));
    let closest = a.iter().flat_map(|x| b.iter().filter(move |y| y.0 == x.0).map(move |y| (x.1 - y.1).pow(2) + (x.2 - y.2).pow(2))).min().unwrap();
    assert!(closest >= 64, "{}", closest);
    for n in 0..2 {
        for v in vias(n) {
            let other = cells(1 - n).iter().map(|c| (c.1 - v.0).pow(2) + (c.2 - v.1).pow(2)).min().unwrap();
            assert!(other > 145, "a via land keeps 0.2 mm to the other line: {}", other);
        }
    }
    assert!(p.paths.iter().all(|x| x.1.angles_ok()));
}

/// A line may bend by 45 degrees at a joint, never more (f1: a pair line left a pad 0.1 mm east, then turned south).
#[test]
fn sharp_joint_is_refused() {
    use crate::grid::NetPath;
    let right = NetPath { segs: vec![(0, vec![(1085, 1585), (1087, 1585), (1087, 1599)])], vias: vec![] };
    let chamfered = NetPath { segs: vec![(0, vec![(1085, 1585), (1087, 1585), (1089, 1587), (1089, 1599)])], vias: vec![] };
    let across_layers = NetPath { segs: vec![(0, vec![(0, 0), (5, 0)]), (2, vec![(5, 0), (5, 9)])], vias: vec![(5, 0)] };
    assert!(right.sharp());
    assert!(!chamfered.sharp());
    assert!(!across_layers.sharp());
}
