//! Upper bounds on the number of complete sets.
use crate::geom;
use crate::io::{Instance, PieceType};

#[derive(Debug, Clone)]
pub struct Bound {
    pub n_ub: usize,
    pub n_ub_area: usize,
    pub n_ub_kerf: usize,
    pub reason: String,
}

/// Lower bound on the area of the piece inflated by r (Minkowski sum with a disc), assuming the
/// offset band has no non-local self-overlap (no slits narrower than 2r):
/// A + rP + r²(π + Σ_reflex(|φ|/2 − tan(|φ|/2))). Exact for convex polygons and circles.
pub fn inflated_area(p: &PieceType, r: f64) -> f64 {
    if let Some(rc) = p.circle {
        return std::f64::consts::PI * (rc + r) * (rc + r);
    }
    let mut v = p.verts.clone();
    if geom::signed_area2(&v) < 0.0 { v.reverse(); }
    let n = v.len();
    let mut corr = 0.0;
    for i in 0..n {
        let a = v[(i + n - 1) % n];
        let b = v[i];
        let c = v[(i + 1) % n];
        let e1 = [b[0] - a[0], b[1] - a[1]];
        let e2 = [c[0] - b[0], c[1] - b[1]];
        let cr = e1[0] * e2[1] - e1[1] * e2[0];
        let dt = e1[0] * e2[0] + e1[1] * e2[1];
        let phi = cr.atan2(dt); // signed exterior angle
        if phi < 0.0 {
            let h = (-phi) / 2.0;
            // tan(h) blows up near π/2 (needle spikes); cap: overlap can't exceed the 2 edge rectangles
            let t = if h < 1.5 { h.tan() } else { 1e9 };
            corr += h - t;
        }
    }
    (p.area + r * p.perimeter + r * r * (std::f64::consts::PI + corr)).max(p.area)
}

pub fn bound(inst: &Instance) -> Bound {
    let (l, w, g) = (inst.l, inst.w, inst.g);
    let a_set = inst.set_area();
    let n_area = if a_set > 0.0 { (l * w / a_set + 1e-9).floor() as usize } else { 0 };
    let r = g / 2.0;
    let a_kerf: f64 = inst.pieces.iter().map(|p| p.qty as f64 * inflated_area(p, r)).sum();
    let n_kerf = if a_kerf > 0.0 { ((l + g) * (w + g) / a_kerf + 1e-9).floor() as usize } else { 0 };
    let mut n_ub = n_area.min(n_kerf);
    let mut reason = if n_kerf <= n_area { "kerf_area".to_string() } else { "area".to_string() };
    // geometric: a piece that fits in no orientation ⇒ 0
    for p in &inst.pieces {
        let mw = if let Some(rc) = p.circle { 2.0 * rc } else { geom::min_width(&p.verts).0 };
        let too_long = if let Some(rc) = p.circle { 2.0 * rc > l } else { false };
        if mw > w.min(l) + 1e-9 || too_long {
            n_ub = 0;
            reason = format!("piece {} min-width {:.3} > sheet", p.id, mw);
        }
    }
    Bound { n_ub, n_ub_area: n_area, n_ub_kerf: n_kerf, reason }
}
