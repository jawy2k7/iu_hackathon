//! Pre-paired clusters for concave pieces: a piece and a copy rotated by 180° or another angle (+ a tiny δ) are slid into
//! each other on the conservative raster, keeping the relative position whose convex hull is smallest.
//! BLF then places the pair as one rigid item (rotated as a whole), which lets arms of L/T/U shapes and
//! star points interlock — something a greedy one-piece-at-a-time BLF rarely finds.
//!
//! Idea: classic "pairwise clustering" pre-processing of irregular strip packing (e.g. Dowsland et al.,
//! Bennell & Oliveira's 2008 tutorial on nesting: building clusters of two pieces before the constructive
//! heuristic). Written from scratch on this repo's raster; no external code.
use crate::geom::{self, Pt};
use crate::io::Instance;
use crate::raster::{Grid, PieceRaster};

/// Extra rotation of the second member so that no edge pair is exactly parallel (web false positive,
/// see `solver::repair_parallel`). The raster is computed from the true rotated geometry, so δ costs nothing.
pub const DELTA_DEG: f64 = 0.002;

#[derive(Clone, Debug)]
pub struct PairSpec {
    pub ty: usize,
    /// rotation of the second member relative to the first (degrees)
    pub rel: f64,
    /// centroid of the second member relative to the first's, with the first at rotation 0 (mm)
    pub s: Pt,
    /// 2·area / area of the pair's minimum enclosing rectangle
    pub density: f64,
}

/// Polygons (relative to the first member's centroid) of the pair rotated as a whole by `phi`.
pub fn pair_polys(inst: &Instance, spec: &PairSpec, phi: f64) -> (Vec<Pt>, Vec<Pt>, Pt) {
    let p = &inst.pieces[spec.ty];
    let a = geom::rotate_about(&p.verts, p.centroid, phi);
    let s = geom::rotate_about(&[spec.s], [0.0, 0.0], phi)[0];
    let b: Vec<Pt> = geom::rotate_about(&p.verts, p.centroid, phi + spec.rel).into_iter().map(|q| [q[0] + s[0], q[1] + s[1]]).collect();
    (a, b, s)
}

/// Area of the minimum-area enclosing rectangle (one side along a convex hull edge) and of the hull.
pub fn min_rect_area(pts: &[Pt]) -> (f64, f64) {
    let hull = geom::convex_hull(pts);
    let n = hull.len();
    let mut best = f64::INFINITY;
    for i in 0..n {
        let (u, v) = (hull[i], hull[(i + 1) % n]);
        let len = geom::dist(u, v);
        if len < 1e-12 { continue; }
        let (ex, ey) = ((v[0] - u[0]) / len, (v[1] - u[1]) / len);
        let (mut a0, mut a1, mut b0, mut b1) = (f64::INFINITY, f64::NEG_INFINITY, f64::INFINITY, f64::NEG_INFINITY);
        for q in &hull {
            let a = q[0] * ex + q[1] * ey;
            let b = -q[0] * ey + q[1] * ex;
            a0 = a0.min(a); a1 = a1.max(a); b0 = b0.min(b); b1 = b1.max(b);
        }
        best = best.min((a1 - a0) * (b1 - b0));
    }
    if !best.is_finite() { best = 0.0; }
    (best, geom::area(&hull))
}

/// Touching positions (along x) of the copy rotated by `rel` next to the first piece, scored by
/// (min enclosing rectangle area, hull area); returns the `keep` best as (rect, hull, centroid offset s).
fn scan(p: &crate::io::PieceType, rel: f64, r: f64, h: f64, window: Option<(Pt, i64)>, keep: usize) -> Vec<(f64, f64, Pt)> {
    let ra = PieceRaster::new(p, 0.0, r, h);
    let rb = PieceRaster::new(p, rel, r, h);
    let ua = geom::rotate_about(&p.verts, p.centroid, 0.0);
    let ub = geom::rotate_about(&p.verts, p.centroid, rel);
    let size = 3 * (ra.cw.max(ra.ch) + rb.cw.max(rb.ch)) + 8;
    let mm = size as f64 * h;
    let mut g = Grid::new(mm, mm, r, h);
    let (x0, y0) = ((rb.cw + 2) as i64, (rb.ch + 2) as i64);
    g.place(&ra, x0, y0);
    // cell of B for a centroid offset s: s = rb.off - ra.off + (x - x0, y - y0)·h
    let (mut ylo, mut yhi, mut xlo, mut xhi) = (y0 - rb.ch as i64 + 1, y0 + ra.ch as i64 - 1, x0 - rb.cw as i64, x0 + ra.cw as i64);
    if let Some((s, w)) = window {
        let cx = x0 + ((s[0] - rb.off[0] + ra.off[0]) / h).round() as i64;
        let cy = y0 + ((s[1] - rb.off[1] + ra.off[1]) / h).round() as i64;
        xlo = xlo.max(cx - w); xhi = xhi.min(cx + w); ylo = ylo.max(cy - w); yhi = yhi.min(cy + w);
    }
    let mut out: Vec<(f64, f64, Pt)> = Vec::new();
    if xlo > xhi { return out; }
    for y in ylo..=yhi {
        let fits: Vec<bool> = (xlo - 1..=xhi + 1).map(|x| g.fits(&rb, x, y)).collect();
        for (k, x) in (xlo..=xhi).enumerate() {
            let (prev, here, next) = (fits[k], fits[k + 1], fits[k + 2]);
            if !(here && (!prev || !next)) { continue; }
            let s = [rb.off[0] - ra.off[0] + (x - x0) as f64 * h, rb.off[1] - ra.off[1] + (y - y0) as f64 * h];
            let mut all = ua.clone();
            all.extend(ub.iter().map(|q| [q[0] + s[0], q[1] + s[1]]));
            let (rect, hull) = min_rect_area(&all);
            out.push((rect, hull, s));
        }
    }
    out.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap().then(a.1.partial_cmp(&b.1).unwrap()));
    out.truncate(keep);
    out
}

/// Best interlocking position of a piece and a rotated copy: smallest minimum-area enclosing rectangle (any
/// orientation), then smallest convex hull. The rectangle is what a row/column packing really pays for; a hollow
/// "frame" pair (two thin L) is fine because BLF fills the hole with small pieces.
/// Relative rotations: 180° (p2 pair) and every 15° (a star with an even number of points interlocks with a
/// copy turned by half a point, not by 180°). Coarse scan (piece ≈ 40 cells), then a fine scan around the
/// best coarse positions at cell size `h`.
pub fn find_pair(inst: &Instance, ty: usize, r: f64, h: f64) -> Option<PairSpec> {
    let p = &inst.pieces[ty];
    if p.circle.is_some() || p.allowed_rot.is_some() || p.verts.len() < 4 { return None; }
    let bb = geom::BBox::of(&p.verts);
    let hc = (bb.width().max(bb.height()) / 40.0).max(h);
    let mut coarse: Vec<(f64, f64, Pt, f64)> = Vec::new();
    for k in 0..24 {
        let rel = if k == 0 { 180.0 + DELTA_DEG } else { 180.0 + 15.0 * k as f64 + DELTA_DEG };
        for (a, b, s) in scan(p, rel, r, hc, None, 2) { coarse.push((a, b, s, rel)); }
    }
    coarse.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap());
    // always refine the best 180° candidate too (the p2 pair is the robust default)
    let mut picks: Vec<(Pt, f64)> = coarse.iter().take(4).map(|c| (c.2, c.3)).collect();
    if let Some(c) = coarse.iter().find(|c| (c.3 - 180.0 - DELTA_DEG).abs() < 1e-9) { picks.push((c.2, c.3)); }
    let w = (hc / h).ceil() as i64 + 2;
    let mut best: Option<(f64, f64, Pt, f64)> = None;
    for (s, rel) in picks {
        for (a, b, s2) in scan(p, rel, r, h, Some((s, w)), 1) {
            if best.map(|bb| a < bb.0 - 1e-9 || (a < bb.0 + 1e-9 && b < bb.1)).unwrap_or(true) { best = Some((a, b, s2, rel)); }
        }
    }
    let (rect, _, s, rel) = best?;
    Some(PairSpec { ty, rel, s, density: 2.0 * p.area / rect })
}

/// Density of one piece in its minimum enclosing rectangle.
pub fn single_density(inst: &Instance, ty: usize) -> f64 {
    let p = &inst.pieces[ty];
    p.area / min_rect_area(&p.verts).0
}

/// Pair a type when the pair fills its enclosing rectangle clearly better than one piece does.
pub fn worth_pairing(inst: &Instance, ty: usize, spec: &PairSpec) -> bool {
    spec.density > single_density(inst, ty) + 0.03
}
