//! maze_route.py paint(): one obstacle painted into the 0.025 mm maps, for ctypes.
//!
//! Every stage paints, so this is a library of its own: a change to the net stages' search (maze_rs) does not touch
//! what the locked stages load, and their stage cache entries stay good. The bar is the same maps as the Python
//! paint, cell for cell: each float expression keeps the Python operand order and math.hypot is CPython 3.9's
//! vector_norm (as in maze_rs).
#![allow(clippy::too_many_arguments, clippy::missing_safety_doc)]

/// The map grid: maze_route.py X0, Y0, R, NX, NY.
#[repr(C)]
pub struct Grid {
    x0: f64,
    y0: f64,
    r: f64,
    nx: i32,
    ny: i32,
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

/// Python's max(v, 0): v unless 0 is greater.
#[inline]
fn pos(v: f64) -> f64 {
    if 0.0 > v {
        0.0
    } else {
        v
    }
}

/// The distance functions of maze_route.py. p holds, by kind:
/// 0 rect_dist: cx, cy, hw, hh; 1 seg_dist: ax, ay, ex, ey, r; 2 disc_dist: x, y, r.
#[inline]
unsafe fn dist(kind: i32, p: *const f64, x: f64, y: f64) -> f64 {
    match kind {
        0 => hypot(pos((x - *p).abs() - *p.add(2)), pos((y - *p.add(1)).abs() - *p.add(3))),
        1 => {
            let (ax, ay) = (*p, *p.add(1));
            let (dx, dy) = (*p.add(2) - ax, *p.add(3) - ay);
            let l = dx * dx + dy * dy;
            let u = if l == 0.0 {
                0.0
            } else {
                // max(0.0, min(1.0, v)): min keeps 1.0 unless v is smaller, max keeps 0.0 unless that is greater
                let v = ((x - ax) * dx + (y - ay) * dy) / l;
                let v = if v < 1.0 { v } else { 1.0 };
                if v > 0.0 {
                    v
                } else {
                    0.0
                }
            };
            hypot(x - ax - u * dx, y - ay - u * dy) - *p.add(4)
        }
        _ => hypot(x - *p, y - *p.add(1)) - *p.add(2),
    }
}

/// paint(): every cell of the box grown by lim whose distance is lim or less takes net c on the centreline map cl
/// (-1 where another net already holds it); with cu, a cell on the copper itself takes c there.
/// With cl null it is the first half of paint_track: cells on the copper (lim 0) take c on tk, passed as cu.
#[no_mangle]
pub unsafe extern "C" fn pt_paint(g: *const Grid, cl: *mut i32, cu: *mut i32, c: i32, kind: i32, p: *const f64, bx: *const f64, lim: f64) {
    let g = &*g;
    // cells(): int() cuts toward zero, as the cast does
    let i0 = (((*bx - lim - g.x0) / g.r) as i64).max(0);
    let j0 = (((*bx.add(1) - lim - g.y0) / g.r) as i64).max(0);
    let i1 = (((*bx.add(2) + lim - g.x0) / g.r) as i64 + 1).min(g.nx as i64 - 1);
    let j1 = (((*bx.add(3) + lim - g.y0) / g.r) as i64 + 1).min(g.ny as i64 - 1);
    for j in j0..=j1 {
        let y = g.y0 + j as f64 * g.r;
        let row = j * g.nx as i64;
        for i in i0..=i1 {
            let k = (row + i) as usize;
            let d = dist(kind, p, g.x0 + i as f64 * g.r, y);
            if cl.is_null() {
                if d <= 0.0 {
                    *cu.add(k) = c;
                }
                continue;
            }
            if d <= lim {
                let v = *cl.add(k);
                if v == 0 {
                    *cl.add(k) = c;
                } else if v != c {
                    *cl.add(k) = -1;
                }
                if !cu.is_null() && d <= 0.0 {
                    *cu.add(k) = c;
                }
            }
        }
    }
}

/// The hash of the source this library was built from (build.rs), for rs_lib.py to hold against the source as it stands.
/// The size in bytes of Grid: maze_route.py holds its ctypes mirror (_Grid) against it.
#[no_mangle]
pub extern "C" fn pt_abi_size() -> i32 {
    std::mem::size_of::<Grid>() as i32
}

#[no_mangle]
pub extern "C" fn pt_src_hash() -> *const std::os::raw::c_char {
    concat!(env!("SRC_HASH"), "\0").as_ptr() as *const std::os::raw::c_char
}
