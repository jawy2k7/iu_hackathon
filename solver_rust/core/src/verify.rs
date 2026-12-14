//! Internal validator mirroring the web checker (float path). Used as a fast pre-check; the Node
//! port (`checker/web_checker.mjs`) remains the final gate.
use crate::geom::{self, BBox, Bvh, Pt};
use crate::io::{Instance, Placement};

#[derive(Debug, Clone, PartialEq)]
pub enum Violation {
    OutOfSheet(usize),
    Gap(usize, usize),
    BadRotation(usize),
    IncompleteKit(usize),
    /// Phase 7: rotation outside `allowed_rotations`
    RotationNotAllowed(usize),
    /// Phase 7: piece closer than g to an obstacle
    Obstacle(usize),
    /// Phase 7: more sets than `demands`
    TooManySets,
}

pub struct Shape {
    pub verts: Vec<Pt>,
    pub bb: BBox,
    pub center: Option<(Pt, f64)>,
}

/// Shape as the web checker will see it after importing our JSON (see `io::web_effective_pose`).
pub fn shape_of(inst: &Instance, p: &Placement) -> Shape {
    let p = &crate::io::web_effective_pose(inst, p);
    let t = &inst.pieces[p.ty];
    if let Some(r) = t.circle {
        let c = [p.x + r, p.y + r];
        Shape { verts: vec![], bb: BBox { min_x: c[0] - r, min_y: c[1] - r, max_x: c[0] + r, max_y: c[1] + r }, center: Some((c, r)) }
    } else {
        let v = p.vertices(inst);
        let bb = BBox::of(&v);
        Shape { verts: v, bb, center: None }
    }
}

/// Gap test between two shapes with the web semantics (d = g - 1e-6).
pub fn pair_ok(a: &Shape, b: &Shape, g: f64) -> bool {
    let d = (g - 1e-6).max(0.0);
    if a.bb.separated(&b.bb, d) { return true; }
    match (a.center, b.center) {
        (Some((ca, ra)), Some((cb, rb))) => geom::dist(ca, cb) + 1e-10 >= ra + rb + d,
        (Some((ca, ra)), None) => geom::point_poly_dist(ca, &b.verts) + 1e-10 >= ra + d,
        (None, Some((cb, rb))) => geom::point_poly_dist(cb, &a.verts) + 1e-10 >= rb + d,
        (None, None) => geom::gap_ok_strict(&a.verts, &b.verts, d),
    }
}

/// Full validation. `max_errors` stops early.
pub fn validate(inst: &Instance, pl: &[Placement], max_errors: usize) -> Vec<Violation> {
    let mut errs = Vec::new();
    let shapes: Vec<Shape> = pl.iter().map(|p| shape_of(inst, p)).collect();
    for (i, p) in pl.iter().enumerate() {
        if !(p.rot >= 0.0 && p.rot < 360.0 && p.rot.is_finite()) { errs.push(Violation::BadRotation(i)); }
        let b = shapes[i].bb;
        if b.min_x < -1e-6 || b.min_y < -1e-6 || b.max_x > inst.l + 1e-6 || b.max_y > inst.w + 1e-6 {
            errs.push(Violation::OutOfSheet(i));
        }
    }
    // Phase 7 extensions: allowed rotations, obstacles (not known to the web checker)
    for (i, p) in pl.iter().enumerate() {
        if let Some(al) = &inst.pieces[p.ty].allowed_rot {
            if inst.pieces[p.ty].circle.is_none() && !al.iter().any(|&a| { let d = (a - p.rot).abs(); d.min(360.0 - d) < 1e-9 }) {
                errs.push(Violation::RotationNotAllowed(i));
            }
        }
    }
    let obs: Vec<Shape> = inst.ext.obstacles.iter().map(|v| Shape { verts: v.clone(), bb: BBox::of(v), center: None }).collect();
    for (i, s) in shapes.iter().enumerate() {
        if obs.iter().any(|o| !pair_ok(s, o, inst.g)) { errs.push(Violation::Obstacle(i)); }
    }
    if let Some(k) = inst.ext.max_sets {
        if pl.iter().any(|p| p.set_id >= k) { errs.push(Violation::TooManySets); }
    }
    let boxes: Vec<BBox> = shapes.iter().map(|s| s.bb).collect();
    let bvh = Bvh::build(&boxes);
    'outer: for i in 0..shapes.len() {
        let mut bad = Vec::new();
        bvh.query(&boxes[i], inst.g, |j| {
            if j > i && !pair_ok(&shapes[i], &shapes[j], inst.g) { bad.push(j); }
        });
        for j in bad {
            errs.push(Violation::Gap(i, j));
            if errs.len() >= max_errors { break 'outer; }
        }
    }
    // kits
    let mut kits: std::collections::BTreeMap<usize, Vec<usize>> = Default::default();
    for p in pl {
        kits.entry(p.set_id).or_insert_with(|| vec![0; inst.pieces.len()])[p.ty] += 1;
    }
    for (k, c) in kits {
        if c.iter().zip(&inst.pieces).any(|(n, t)| *n != t.qty) { errs.push(Violation::IncompleteKit(k)); }
    }
    errs
}

/// Work estimate for the Node (web) checker on this layout: Σ over bbox-close pairs of nv_i·nv_j plus Σ nv_i
/// (the web compares every segment pair of two pieces whose boxes are within g). Circles count as 128-gons.
/// Used by the solver to reserve time for the final check (see `solver::Shared::deadline`).
pub fn check_cost(inst: &Instance, pl: &[Placement]) -> f64 {
    let nv: Vec<f64> = pl.iter().map(|p| { let t = &inst.pieces[p.ty]; if t.circle.is_some() { 128.0 } else { t.verts.len() as f64 } }).collect();
    let boxes: Vec<BBox> = pl.iter().map(|p| shape_of(inst, p).bb).collect();
    let bvh = Bvh::build(&boxes);
    let mut c: f64 = nv.iter().sum();
    for i in 0..boxes.len() {
        bvh.query(&boxes[i], inst.g, |j| { if j > i { c += nv[i] * nv[j]; } });
    }
    c
}
