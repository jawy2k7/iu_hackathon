//! Multiset bottom-left-fill on the conservative raster ("đá tảng/cát": big pieces first, small
//! pieces naturally fall into the remaining holes because every search starts from the left).
use crate::geom;
use crate::io::{Instance, Placement};
use crate::raster::{Grid, PieceRaster};
use std::time::Instant;

pub struct Prepared {
    pub h: f64,
    pub extra: bool,
    pub r: f64,
    /// per type: rasters for each candidate rotation
    pub rasters: Vec<Vec<PieceRaster>>,
    /// pre-paired clusters (item index = number of types + cluster index); empty unless `new_paired`
    pub clusters: Vec<Cluster>,
    /// per type: index into `clusters`
    pub cluster_of: Vec<Option<usize>>,
}

/// Two copies of one type placed as a rigid item (see `pair.rs`).
pub struct Cluster {
    pub ty: usize,
    pub spec: crate::pair::PairSpec,
    /// one raster per candidate rotation of the whole pair
    pub rasters: Vec<PieceRaster>,
    /// per raster: (rotation, centroid in raster-local coords) of both members
    pub members: Vec<[(f64, geom::Pt); 2]>,
}

/// Candidate rotations of a rigid point set (axis angles + min-width / longest hull edge when `extra`).
fn rotations_of(pts: &[geom::Pt], extra: bool) -> Vec<f64> {
    let mut base = vec![0.0];
    if extra {
        let (_, a) = geom::min_width(pts);
        base.push(a);
        let hull = geom::convex_hull(pts);
        let mut best = (0.0, 0.0);
        for i in 0..hull.len() {
            let (u, v) = (hull[i], hull[(i + 1) % hull.len()]);
            let len = geom::dist(u, v);
            if len > best.0 { best = (len, -(v[1] - u[1]).atan2(v[0] - u[0]).to_degrees()); }
        }
        base.push(best.1);
    }
    let mut out: Vec<f64> = Vec::new();
    for b in base {
        for k in 0..4 {
            let a = geom::norm_deg(b + 90.0 * k as f64);
            let a = (a * 1e6).round() / 1e6;
            let a = if a >= 360.0 { 0.0 } else { a };
            if !out.iter().any(|&o| { let d = (o - a).abs(); d.min(360.0 - d) < 0.5 }) { out.push(a); }
        }
    }
    out
}

/// World placements of both members of cluster raster `ri` whose raster-local origin is at world `o`.
pub fn cluster_poses(inst: &Instance, cl: &Cluster, ri: usize, o: geom::Pt) -> Vec<Placement> {
    let p = &inst.pieces[cl.ty];
    cl.members[ri].iter().map(|&(rot, c)| Placement { ty: cl.ty, set_id: 0, rot: geom::norm_deg(rot), x: c[0] + o[0] - p.radius, y: c[1] + o[1] - p.radius }).collect()
}

/// Candidate rotations: axis angles + angles that make the min-width direction / longest hull edge
/// axis-aligned.
pub fn candidate_rotations(inst: &Instance, ty: usize, extra: bool, steps: usize) -> Vec<f64> {
    let p = &inst.pieces[ty];
    if p.circle.is_some() { return vec![0.0]; }
    if let Some(al) = &p.allowed_rot { return al.clone(); }
    let mut base = vec![0.0];
    if extra {
        let (_, a) = geom::min_width(&p.verts);
        base.push(a);
        // longest hull edge
        let hull = geom::convex_hull(&p.verts);
        let mut best = (0.0, 0.0);
        for i in 0..hull.len() {
            let (u, v) = (hull[i], hull[(i + 1) % hull.len()]);
            let len = geom::dist(u, v);
            if len > best.0 { best = (len, -(v[1] - u[1]).atan2(v[0] - u[0]).to_degrees()); }
        }
        base.push(best.1);
    }
    for k in 1..steps { base.push(90.0 * k as f64 / steps as f64); }
    // Tilt for oversize pieces: when no candidate angle keeps the rotated box inside the fabric (a bar longer
    // than L fits only diagonally), scan 0.25° steps and add the middle of each of the first two runs of fitting angles.
    let fits = |a: f64| -> bool {
        let (sn, cs) = a.to_radians().sin_cos();
        let g = p.centroid;
        let (mut x0, mut x1, mut y0, mut y1) = (f64::MAX, f64::MIN, f64::MAX, f64::MIN);
        for v in &p.verts {
            let (dx, dy) = (v[0] - g[0], v[1] - g[1]);
            let (x, y) = (cs * dx - sn * dy, sn * dx + cs * dy);
            x0 = x0.min(x); x1 = x1.max(x); y0 = y0.min(y); y1 = y1.max(y);
        }
        x1 - x0 <= inst.l && y1 - y0 <= inst.w
    };
    let mut tilt: Vec<f64> = Vec::new();
    if !base.iter().any(|&b| fits(b) || fits(b + 90.0)) {
        let mut run: Option<(f64, f64)> = None;
        for k in 0..=720 {
            let a = k as f64 * 0.25;
            if fits(a) { run = Some(match run { Some((lo, _)) => (lo, a), None => (a, a) }); }
            else if let Some((lo, hi)) = run.take() { tilt.push(0.5 * (lo + hi)); if tilt.len() >= 2 { break; } }
        }
        if let Some((lo, hi)) = run { if tilt.len() < 2 { tilt.push(0.5 * (lo + hi)); } }
    }
    let base: Vec<f64> = base.into_iter().chain(tilt).collect();
    let mut out: Vec<f64> = Vec::new();
    for b in base {
        for k in 0..4 {
            let a = geom::norm_deg(b + 90.0 * k as f64);
            let a = (a * 1e6).round() / 1e6;
            let a = if a >= 360.0 { 0.0 } else { a };
            if !out.iter().any(|&o| { let d = (o - a).abs(); d.min(360.0 - d) < 0.5 }) { out.push(a); }
        }
    }
    out
}

impl Prepared {
    pub fn new(inst: &Instance, h: f64, extra_rot: bool) -> Prepared { Self::new_with(inst, h, extra_rot, 0) }
    pub fn new_with(inst: &Instance, h: f64, extra_rot: bool, steps: usize) -> Prepared {
        let r = (inst.g + 1e-4) / 2.0;
        let rasters = (0..inst.pieces.len())
            .map(|t| candidate_rotations(inst, t, extra_rot, steps).into_iter().map(|a| PieceRaster::new(&inst.pieces[t], a, r, h)).collect())
            .collect();
        let nt = inst.pieces.len();
        Prepared { h, extra: extra_rot, r, rasters, clusters: vec![], cluster_of: vec![None; nt] }
    }

    /// Like `new_with`, plus 180° pair clusters for every concave type that gains convexity by pairing.
    pub fn new_paired(inst: &Instance, h: f64, extra_rot: bool, steps: usize) -> Prepared {
        let mut prep = Self::new_with(inst, h, extra_rot, steps);
        for t in 0..inst.pieces.len() {
            let Some(spec) = crate::pair::find_pair(inst, t, prep.r, h) else { continue };
            if !crate::pair::worth_pairing(inst, t, &spec) { continue; }
            let (a0, b0, _) = crate::pair::pair_polys(inst, &spec, 0.0);
            let all: Vec<geom::Pt> = a0.iter().chain(b0.iter()).copied().collect();
            let mut rasters = Vec::new();
            let mut members = Vec::new();
            for phi in rotations_of(&all, extra_rot) {
                let (a, b, s) = crate::pair::pair_polys(inst, &spec, phi);
                let pr = PieceRaster::from_polys(phi, &[a, b], prep.r, h);
                members.push([(phi, pr.off), (phi + spec.rel, [pr.off[0] + s[0], pr.off[1] + s[1]])]);
                rasters.push(pr);
            }
            prep.cluster_of[t] = Some(prep.clusters.len());
            prep.clusters.push(Cluster { ty: t, spec, rasters, members });
        }
        prep
    }

    /// Rasters of an order item (type index, or number of types + cluster index).
    pub fn item_rasters(&self, it: usize) -> &[PieceRaster] {
        let nt = self.rasters.len();
        if it < nt { &self.rasters[it] } else { &self.clusters[it - nt].rasters }
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Score {
    /// minimise right edge, then y
    RightEdge,
    /// minimise left edge (classic bottom-left), then y
    LeftEdge,
    /// among positions whose right edge is within a quarter piece of the best, take the one touching the
    /// most occupied cells / sheet edges (snug fit leaves fewer unusable slivers)
    Contact,
}

pub struct BlfParams {
    pub y_step: i64,
    pub compact: bool,
    pub score: Score,
}

/// Convert a raster placement into the web pose (rot, x, y).
pub fn pose(inst: &Instance, grid: &Grid, pr: &PieceRaster, ty: usize, gx: i64, gy: i64) -> Placement {
    let p = &inst.pieces[ty];
    let o = grid.cell_origin(gx, gy);
    // world = u + off + o, u = Rot(v - G);  web: world = (x + R, y + R) + u
    let (wx, wy) = (pr.off[0] + o[0], pr.off[1] + o[1]);
    if let Some(rc) = p.circle {
        // circle centre at off + o
        return Placement { ty, set_id: 0, rot: 0.0, x: wx - rc, y: wy - rc };
    }
    Placement { ty, set_id: 0, rot: pr.rot, x: wx - p.radius, y: wy - p.radius }
}

/// Place the instance list `order` (type indices) greedily. Returns placed pieces (set_id unset)
/// and stops early once `abort_below` sets are provably unreachable.
pub fn run(inst: &Instance, prep: &Prepared, order: &[usize], bp: &BlfParams, abort_below: usize, deadline: Instant) -> Vec<Placement> {
    let mut grid = Grid::new(inst.l, inst.w, prep.r, prep.h);
    run_on(inst, prep, &mut grid, &[], order, bp, abort_below, deadline)
}

/// Best position for one item on the grid (score order of `bp`), with the optional slide-down/left compaction.
pub fn find_best(inst: &Instance, prep: &Prepared, grid: &Grid, rasters: &[PieceRaster], bp: &BlfParams) -> Option<(usize, i64, i64)> {
    find_best_in(inst, prep, grid, rasters, bp, None)
}

/// `find_best` with the piece's left edge kept inside the world x-window `xwin` (mm), if given.
pub fn find_best_in(inst: &Instance, prep: &Prepared, grid: &Grid, rasters: &[PieceRaster], bp: &BlfParams, xwin: Option<(f64, f64)>) -> Option<(usize, i64, i64)> {
    if bp.score == Score::Contact { return find_best_contact(inst, prep, grid, rasters, bp, xwin); }
    let mut best: Option<(f64, i64, usize, i64, i64)> = None; // (score, y, raster idx, gx, gy)
    // per raster: best coarse y (when y_step > 1, refined below)
    let mut coarse: Vec<(f64, usize, i64)> = Vec::new();
    let try_y = |best: &mut Option<(f64, i64, usize, i64, i64)>, ri: usize, pr: &PieceRaster, y: i64, xlo: i64, xhi: i64, key_off: f64| -> Option<f64> {
        // bound on X to beat current best
        let mut x_to = xhi;
        if let Some(b) = *best {
            let lim = ((b.0 - key_off) / prep.h).floor() as i64 + grid.pad;
            x_to = x_to.min(lim);
        }
        if x_to < xlo { return None; }
        let x = grid.find_x(pr, y, xlo, x_to)?;
        let score = (x - grid.pad) as f64 * prep.h + key_off;
        let better = match *best { None => true, Some(b) => score < b.0 - 1e-9 || (score < b.0 + 1e-9 && y < b.1) };
        if better { *best = Some((score, y, ri, x, y)); }
        Some(score)
    };
    // cell X whose piece left edge (world) is at x mm: X = (x - bx0) / h + pad
    let clamp = |pr: &PieceRaster, xlo: i64, xhi: i64| -> Option<(i64, i64)> {
        let Some((a, b)) = xwin else { return Some((xlo, xhi)) };
        let lo = xlo.max(((a - pr.bx0) / prep.h).floor() as i64 + grid.pad);
        let hi = xhi.min(((b - pr.bx0) / prep.h).ceil() as i64 + grid.pad);
        if lo > hi { None } else { Some((lo, hi)) }
    };
    for (ri, pr) in rasters.iter().enumerate() {
        let Some((xlo, xhi)) = grid.x_range(pr, inst.l) else { continue };
        let Some((xlo, xhi)) = clamp(pr, xlo, xhi) else { continue };
        let Some((ylo, yhi)) = grid.y_range(pr, inst.w) else { continue };
        let key_off = match bp.score { Score::LeftEdge => pr.bx0, _ => pr.bx1 };
        let mut y = ylo;
        let mut cb: Option<(f64, i64)> = None;
        loop {
            if let Some(sc) = try_y(&mut best, ri, pr, y, xlo, xhi, key_off) {
                if cb.map(|c| sc < c.0).unwrap_or(true) { cb = Some((sc, y)); }
            }
            if y == yhi { break; }
            y = (y + bp.y_step).min(yhi);
        }
        if let Some((sc, y)) = cb { coarse.push((sc, ri, y)); }
    }
    // coarse-to-fine: rows skipped by the coarse scan around the 3 best (raster, y)
    if bp.y_step > 1 {
        coarse.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap());
        for &(_, ri, yc) in coarse.iter().take(3) {
            let pr = &rasters[ri];
            let (xlo, xhi) = grid.x_range(pr, inst.l).unwrap();
            let Some((xlo, xhi)) = clamp(pr, xlo, xhi) else { continue };
            let (ylo, yhi) = grid.y_range(pr, inst.w).unwrap();
            let key_off = match bp.score { Score::LeftEdge => pr.bx0, _ => pr.bx1 };
            for y in (yc - bp.y_step + 1).max(ylo)..=(yc + bp.y_step - 1).min(yhi) {
                try_y(&mut best, ri, pr, y, xlo, xhi, key_off);
            }
        }
    }
    let (_, _, ri, mut gx, mut gy) = best?;
    let pr = &rasters[ri];
    // local refinement when coarse y step: slide down then left while feasible
    if bp.compact {
        let (ylo, _) = grid.y_range(pr, inst.w).unwrap();
        let (xlo, xhi) = grid.x_range(pr, inst.l).unwrap();
        let (xlo, _) = clamp(pr, xlo, xhi).unwrap_or((xlo, xhi));
        let mut moved = true;
        while moved {
            moved = false;
            while gy > ylo && grid.fits(pr, gx, gy - 1) { gy -= 1; moved = true; }
            while gx > xlo && grid.fits(pr, gx - 1, gy) { gx -= 1; moved = true; }
        }
    }
    Some((ri, gx, gy))
}

/// `Score::Contact` placement. Candidates: for every rotation and row, the leftmost feasible x (as BLF);
/// keep those whose right edge is within `slack` of the best right edge, then take the most contact
/// (occupied or outside-sheet cells next to the piece's cells), ties to the smaller right edge.
/// Idea source: touching-perimeter / maximal-contact placement rules for packing, e.g. E.K. Burke,
/// R.S.R. Hellier, G. Kendall, G. Whitwell, "A new bottom-left-fill heuristic algorithm for the
/// two-dimensional irregular packing problem", Operations Research 54(3) (2006), and the contact
/// criteria of TOPOS, J.F. Oliveira, A.M. Gomes, J.S. Ferreira, OR Spektrum 22 (2000).
fn find_best_contact(inst: &Instance, prep: &Prepared, grid: &Grid, rasters: &[PieceRaster], bp: &BlfParams, xwin: Option<(f64, f64)>) -> Option<(usize, i64, i64)> {
    let h = prep.h;
    let slack = 0.25 * rasters.iter().map(|pr| (pr.bx1 - pr.bx0).min(pr.by1 - pr.by0)).fold(f64::INFINITY, f64::min).max(h);
    let mut best_sc = f64::INFINITY;
    let mut cands: Vec<(f64, usize, i64, i64)> = Vec::new();
    for (ri, pr) in rasters.iter().enumerate() {
        let Some((xlo, xhi)) = grid.x_range(pr, inst.l) else { continue };
        let (xlo, xhi) = match xwin {
            None => (xlo, xhi),
            Some((a, b)) => (xlo.max(((a - pr.bx0) / h).floor() as i64 + grid.pad), xhi.min(((b - pr.bx0) / h).ceil() as i64 + grid.pad)),
        };
        if xlo > xhi { continue; }
        let Some((ylo, yhi)) = grid.y_range(pr, inst.w) else { continue };
        let mut y = ylo;
        loop {
            let lim = if best_sc.is_finite() { ((best_sc + slack - pr.bx1) / h).floor() as i64 + grid.pad } else { xhi };
            let x_to = xhi.min(lim);
            if x_to >= xlo {
                if let Some(x) = grid.find_x(pr, y, xlo, x_to) {
                    let sc = (x - grid.pad) as f64 * h + pr.bx1;
                    if sc < best_sc { best_sc = sc; }
                    cands.push((sc, ri, x, y));
                }
            }
            if y == yhi { break; }
            y = (y + bp.y_step).min(yhi);
        }
    }
    let mut best: Option<(i64, f64, usize, i64, i64)> = None; // (contact, score, ri, x, y)
    for &(sc, ri, x, y) in &cands {
        if sc > best_sc + slack { continue; }
        let c = grid.contact(&rasters[ri], x, y, inst.l, inst.w) as i64;
        let better = match best { None => true, Some(b) => c > b.0 || (c == b.0 && sc < b.1) };
        if better { best = Some((c, sc, ri, x, y)); }
    }
    let (_, _, ri, mut gx, mut gy) = best?;
    let pr = &rasters[ri];
    if bp.compact {
        let (ylo, _) = grid.y_range(pr, inst.w).unwrap();
        let (xlo, _) = grid.x_range(pr, inst.l).unwrap();
        let mut moved = true;
        while moved {
            moved = false;
            while gy > ylo && grid.fits(pr, gx, gy - 1) { gy -= 1; moved = true; }
            while gx > xlo && grid.fits(pr, gx - 1, gy) { gx -= 1; moved = true; }
        }
    }
    Some((ri, gx, gy))
}

/// BLF continuing on an existing grid that already holds `pre` placements (counted for `abort_below`).
/// Order items are type indices, or (number of types + k) for pre-paired cluster k of `prep` (two pieces);
/// a cluster that no longer fits falls back to its two pieces placed one by one.
#[allow(clippy::too_many_arguments)]
pub fn run_on(inst: &Instance, prep: &Prepared, grid: &mut Grid, pre: &[Placement], order: &[usize], bp: &BlfParams, abort_below: usize, deadline: Instant) -> Vec<Placement> {
    let nt = inst.pieces.len();
    let ty_of = |it: usize| if it < nt { it } else { prep.clusters[it - nt].ty };
    let size_of = |it: usize| if it < nt { 1 } else { 2 };
    let mut remaining = vec![0usize; nt];
    for &it in order { remaining[ty_of(it)] += size_of(it); }
    let mut placed_cnt = vec![0usize; nt];
    for p in pre { placed_cnt[p.ty] += 1; }
    let mut dead = vec![false; nt + prep.clusters.len()];
    let mut out = Vec::with_capacity(order.len() * 2);
    for &it in order {
        let t = ty_of(it);
        remaining[t] -= size_of(it);
        if Instant::now() > deadline { break; }
        let mut singles = 0;
        if it >= nt && !dead[it] {
            if let Some((ri, gx, gy)) = find_best(inst, prep, grid, &prep.clusters[it - nt].rasters, bp) {
                let pr = &prep.clusters[it - nt].rasters[ri];
                grid.place(pr, gx, gy);
                out.extend(cluster_poses(inst, &prep.clusters[it - nt], ri, grid.cell_origin(gx, gy)));
                placed_cnt[t] += 2;
            } else {
                dead[it] = true;
                singles = 2;
            }
        } else if it >= nt {
            singles = 2;
        } else {
            singles = 1;
        }
        for _ in 0..singles {
            if dead[t] { break; }
            if let Some((ri, gx, gy)) = find_best(inst, prep, grid, &prep.rasters[t], bp) {
                let pr = &prep.rasters[t][ri];
                grid.place(pr, gx, gy);
                out.push(pose(inst, grid, pr, t, gx, gy));
                placed_cnt[t] += 1;
            } else {
                dead[t] = true;
            }
        }
        // reachable sets
        let reach = (0..nt).map(|i| (placed_cnt[i] + if dead[i] { 0 } else { remaining[i] }) / inst.pieces[i].qty).min().unwrap_or(0);
        if reach < abort_below { break; }
    }
    out
}

/// Multiset order for `n` sets using the clusters of `prep`: per type (key desc) ⌊n·q/2⌋ pairs then the odd piece.
pub fn order_for_prep(inst: &Instance, prep: &Prepared, n: usize, key: &dyn Fn(usize) -> f64) -> Vec<usize> {
    let nt = inst.pieces.len();
    let mut types: Vec<usize> = (0..nt).collect();
    types.sort_by(|&a, &b| key(b).partial_cmp(&key(a)).unwrap().then(a.cmp(&b)));
    let mut o = Vec::new();
    for t in types {
        let c = n * inst.pieces[t].qty;
        match prep.cluster_of[t] {
            Some(k) => {
                for _ in 0..c / 2 { o.push(nt + k); }
                if c % 2 == 1 { o.push(t); }
            }
            None => { for _ in 0..c { o.push(t); } }
        }
    }
    o
}

/// Build the multiset order for `n` sets: types sorted by a key (desc), each repeated n·q times.
pub fn order_for(inst: &Instance, n: usize, key: &dyn Fn(usize) -> f64) -> Vec<usize> {
    let mut types: Vec<usize> = (0..inst.pieces.len()).collect();
    types.sort_by(|&a, &b| key(b).partial_cmp(&key(a)).unwrap().then(a.cmp(&b)));
    let mut o = Vec::new();
    for t in types {
        for _ in 0..n * inst.pieces[t].qty { o.push(t); }
    }
    o
}
