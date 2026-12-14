//! Strategies and the anytime portfolio driver.
use crate::blf;
use crate::bounds;
use crate::io::{Instance, Placement};
use crate::verify;
use std::time::Instant;

#[derive(Clone, Debug)]
pub struct Params {
    pub time_soft: f64,
    pub time_hard: f64,
    pub seed: u64,
    pub strategy: String,
    pub verbose: bool,
    /// raster cell size (mm); 0 = auto
    pub res: f64,
    /// worker threads (0 = all cores, max 8)
    pub threads: usize,
    /// number of extra rotation steps (0 = axis + min-width/longest-edge angles only)
    pub rot_steps: usize,
    /// use the embedded AI models (start point of the climb + job order)
    pub ai: bool,
    /// start of the main climb as a fraction of n_UB (ignored when `ai`)
    pub start_frac: f64,
    /// put a lattice job before the main climb (ignored when `ai`)
    pub lattice_first: bool,
    /// pre-pair concave pieces into rigid two-piece clusters as extra portfolio members (see pair.rs)
    pub pair: bool,
    /// strip-compression separator job (sep.rs)
    pub sep: bool,
    /// coarse-to-fine BLF (y step 2 + refinement) on the secondary climbs and LeftEdge moved forward.
    /// Off by default: Kaggle A/B on 365 files gave 6.774 -> 6.756 (one time-starved file 31 -> 12), local 130 files +3
    pub fast_blf: bool,
    /// after the first climb fails, jump to the area estimate (see `next_after_fail`)
    pub area_est: bool,
    /// after a successful first climb with an empty tail, jump to the length estimate (see `next_after_success`)
    pub jump_up: bool,
    /// replace the RightEdge climb on the extended rotation set by `Score::Contact` (snug placement)
    pub contact: bool,
    /// after a climb attempt falls short, try the missing pieces again with 5° rotation steps (`finish`)
    pub finish: bool,
    /// ruin-and-recreate job (lns.rs) in place of every other random restart once the job list is done
    pub lns: bool,
}

impl Default for Params {
    fn default() -> Self { Params { time_soft: 100.0, time_hard: 108.0, seed: 1, strategy: "auto".into(), verbose: false, res: 0.0, rot_steps: 0, threads: 0, ai: false, start_frac: 0.75, lattice_first: false, pair: true, sep: true, fast_blf: false, area_est: true, jump_up: true, contact: true, finish: false, lns: true } }
}

#[derive(Clone, Debug)]
pub struct Solution {
    pub n: usize,
    pub placements: Vec<Placement>,
    pub strategy: String,
}

impl Solution {
    pub fn empty() -> Self { Solution { n: 0, placements: vec![], strategy: "none".into() } }
}

/// Trivial strategy: each piece occupies its own 2R×2R square (R = circumradius about the centroid,
/// so any rotation fits), squares on a row-major grid with spacing g + margin. Always valid.
pub fn grid_strategy(inst: &Instance, n_max: usize) -> Solution {
    let gap = inst.g + 1e-3;
    let mut pl = Vec::new();
    let (mut cx, mut cy, mut row_h) = (0.0f64, 0.0f64, 0.0f64);
    let mut n = 0;
    'sets: for k in 0..n_max {
        let mut this = Vec::new();
        let (sx, sy, sr) = (cx, cy, row_h);
        for (ti, t) in inst.pieces.iter().enumerate() {
            for _ in 0..t.qty {
                let d = 2.0 * t.radius;
                if cx + d > inst.l { cx = 0.0; cy += row_h + gap; row_h = 0.0; }
                if cy + d > inst.w || d > inst.l {
                    // undo this set
                    cx = sx; cy = sy; row_h = sr;
                    break 'sets;
                }
                let rot = t.allowed_rot.as_ref().map(|a| a[0]).unwrap_or(0.0);
                this.push(Placement { ty: ti, set_id: k, rot, x: cx, y: cy });
                cx += d + gap;
                row_h = row_h.max(d);
            }
        }
        pl.extend(this);
        n = k + 1;
    }
    let _ = (cx, cy, row_h);
    Solution { n, placements: pl, strategy: "grid".into() }
}

/// Assign set ids: keep the first n·q_i placed pieces of each type, set_id = rank / q_i.
pub fn assign_sets(inst: &Instance, placed: &[Placement]) -> (usize, Vec<Placement>) {
    let mut cnt = vec![0usize; inst.pieces.len()];
    for p in placed { cnt[p.ty] += 1; }
    let n = inst.pieces.iter().enumerate().map(|(i, t)| cnt[i] / t.qty).min().unwrap_or(0);
    let mut used = vec![0usize; inst.pieces.len()];
    let mut out = Vec::new();
    for p in placed {
        let q = inst.pieces[p.ty].qty;
        if used[p.ty] < n * q {
            out.push(Placement { set_id: used[p.ty] / q, ..*p });
            used[p.ty] += 1;
        }
    }
    (n, out)
}

/// The web checker treats two exactly parallel edges whose bounding boxes overlap as intersecting
/// (`un`: |cross| <= 1e-12 → bbox test only). This happens for a piece and a 180°-rotated copy.
/// Repair: rotate one piece by a tiny δ (vertex displacement 1.5e-5…9e-5 mm < the 1e-4 mm margin) so the
/// edges are no longer parallel, then re-check that piece against all neighbours.
pub fn repair_parallel(inst: &Instance, pl: &mut [Placement], i: usize) -> bool {
    let mut shapes: Vec<verify::Shape> = pl.iter().map(|p| verify::shape_of(inst, p)).collect();
    repair_parallel_with(inst, pl, &mut shapes, i)
}

/// `repair_parallel` with the shapes of `pl` already built (kept in step: `shapes[i]` is replaced on success).
/// `make_valid` repairs hundreds of pairs on layouts with thousands of pieces; rebuilding every shape per
/// repair took > 70 s on 7,700 tiny triangles (s13 of the jawy2k7/iu_hackathon stress set).
pub fn repair_parallel_with(inst: &Instance, pl: &mut [Placement], shapes: &mut [verify::Shape], i: usize) -> bool {
    let base = pl[i];
    // with restricted rotations (Phase 7 grain line) the tiny rotation is not allowed: drop the set instead
    if inst.pieces[base.ty].allowed_rot.is_some() { return false; }
    // δ must move the farthest vertex by > 1e-5 mm, otherwise the web importer (`rs`) snaps the
    // vertices back to 0/90/180/270° (tolerance 1e-5) and the edges are parallel again.
    let rad = inst.pieces[base.ty].radius.max(1.0);
    let unit = (1.5e-5 / rad).to_degrees();
    for k in 1..=6 {
        for sgn in [1.0, -1.0] {
            let mut rot = base.rot + sgn * k as f64 * unit;
            if rot < 0.0 { rot += 360.0; }
            if rot >= 360.0 { rot -= 360.0; }
            let cand = Placement { rot, ..base };
            let sh = verify::shape_of(inst, &cand);
            let b = sh.bb;
            if b.min_x < -1e-6 || b.min_y < -1e-6 || b.max_x > inst.l + 1e-6 || b.max_y > inst.w + 1e-6 { continue; }
            if (0..shapes.len()).all(|j| j == i || verify::pair_ok(&sh, &shapes[j], inst.g)) {
                pl[i] = cand;
                shapes[i] = sh;
                return true;
            }
        }
    }
    false
}

/// Repair web false-positives, then drop sets until the internal validator is happy (n−1 fallback).
pub fn make_valid(inst: &Instance, mut sol: Solution) -> Solution {
    let mut repaired = std::collections::HashSet::new();
    loop {
        let errs = verify::validate(inst, &sol.placements, 1000);
        if errs.is_empty() { return sol; }
        let mut progress = false;
        let mut shapes: Vec<verify::Shape> = sol.placements.iter().map(|p| verify::shape_of(inst, p)).collect();
        for e in &errs {
            if let verify::Violation::Gap(a, b) = *e {
                if repaired.insert((a, b)) && (repair_parallel_with(inst, &mut sol.placements, &mut shapes, b) || repair_parallel_with(inst, &mut sol.placements, &mut shapes, a)) {
                    progress = true;
                }
            }
        }
        if progress { continue; }
        // collect offending sets, drop the highest-numbered one
        let mut bad = std::collections::BTreeSet::new();
        for e in &errs {
            match *e {
                verify::Violation::Gap(a, b) => { bad.insert(sol.placements[a].set_id); bad.insert(sol.placements[b].set_id); }
                verify::Violation::OutOfSheet(a) | verify::Violation::BadRotation(a)
                | verify::Violation::RotationNotAllowed(a) | verify::Violation::Obstacle(a) => { bad.insert(sol.placements[a].set_id); }
                verify::Violation::TooManySets => { if let Some(m) = sol.placements.iter().map(|p| p.set_id).max() { bad.insert(m); } }
                verify::Violation::IncompleteKit(k) => { bad.insert(k); }
            }
        }
        let drop = *bad.iter().next_back().unwrap();
        sol = drop_set(sol, drop);
        repaired.clear();
    }
}

/// Remove a set and renumber remaining sets 0..n-2.
pub fn drop_set(sol: Solution, k: usize) -> Solution {
    let placements: Vec<Placement> = sol.placements.into_iter().filter(|p| p.set_id != k)
        .map(|p| Placement { set_id: if p.set_id > k { p.set_id - 1 } else { p.set_id }, ..p }).collect();
    Solution { n: sol.n.saturating_sub(1), placements, strategy: sol.strategy }
}

/// After a layout reached its target, try to squeeze in extra complete sets one at a time into the
/// remaining free space (big pieces of the new set first), without moving anything already placed.
pub fn augment(inst: &Instance, prep: &blf::Prepared, grid: &mut crate::raster::Grid, placed: &mut Vec<Placement>, key: &dyn Fn(usize) -> f64, bp: &blf::BlfParams, deadline: Instant) {
    loop {
        let (n, _) = assign_sets(inst, placed);
        let have: Vec<usize> = (0..inst.pieces.len()).map(|t| placed.iter().filter(|p| p.ty == t).count()).collect();
        // order: pieces still missing for set n+1, big first
        let mut order = Vec::new();
        let mut types: Vec<usize> = (0..inst.pieces.len()).collect();
        types.sort_by(|&a, &b| key(b).partial_cmp(&key(a)).unwrap());
        for t in types {
            let need = (n + 1) * inst.pieces[t].qty;
            for _ in have[t]..need { order.push(t); }
        }
        if order.is_empty() || Instant::now() > deadline { return; }
        let more = blf::run_on(inst, prep, grid, placed, &order, bp, n + 1, deadline);
        let before = placed.len();
        placed.extend(more);
        let (n2, _) = assign_sets(inst, placed);
        if n2 <= n || placed.len() == before { return; }
    }
}

/// Fine rotation step (degrees) of the finisher: 90 / FINISH_STEPS.
pub const FINISH_STEPS: usize = 18;

/// Put the pieces still missing for `n_t` sets onto `grid` (biggest type first), trying every rotation of
/// `fine` (5° steps plus the hull angles). BLF works with 4–12 angles per piece; small pieces left over at
/// the end often fit a sliver between placed pieces only at some other angle. Stops at the deadline.
pub fn finish(inst: &Instance, fine: &blf::Prepared, grid: &mut crate::raster::Grid, placed: &mut Vec<Placement>, n_t: usize, deadline: Instant) -> usize {
    let bp = blf::BlfParams { y_step: 1, score: blf::Score::RightEdge, compact: true };
    let mut types: Vec<usize> = (0..inst.pieces.len()).collect();
    types.sort_by(|&a, &b| inst.pieces[b].area.partial_cmp(&inst.pieces[a].area).unwrap());
    let mut got = 0;
    for t in types {
        let have = placed.iter().filter(|p| p.ty == t).count();
        for _ in have..n_t * inst.pieces[t].qty {
            if Instant::now() > deadline { return got; }
            match blf::find_best(inst, fine, grid, &fine.rasters[t], &bp) {
                Some((ri, gx, gy)) => {
                    let pr = &fine.rasters[t][ri];
                    grid.place(pr, gx, gy);
                    placed.push(blf::pose(inst, grid, pr, t, gx, gy));
                    got += 1;
                }
                None => break,
            }
        }
    }
    got
}

/// Run one BLF attempt targeting `n_t` sets; returns the assigned solution.
/// Returns the layout of complete sets and the fraction of the target area (n_t sets) that BLF placed.
#[allow(clippy::too_many_arguments)]
fn blf_attempt(inst: &Instance, prep: &blf::Prepared, fine: Option<&blf::Prepared>, n_t: usize, key: usize, score: blf::Score, y_step: i64, abort_below: usize, deadline: Instant) -> (Solution, f64) {
    let k: Box<dyn Fn(usize) -> f64> = match key {
        0 => Box::new(|t| inst.pieces[t].area),
        1 => Box::new(|t| inst.pieces[t].radius),
        _ => Box::new(|t| { let p = &inst.pieces[t]; p.area * (1.0 + 0.5 * p.radius / (p.area.sqrt() + 1e-9)) }),
    };
    let order = blf::order_for_prep(inst, prep, n_t, &*k);
    let bp = blf::BlfParams { y_step, score, compact: true };
    let mut grid = crate::raster::Grid::for_inst(inst, prep.r, prep.h);
    let mut placed = blf::run_on(inst, prep, &mut grid, &[], &order, &bp, abort_below, deadline);
    augment(inst, prep, &mut grid, &mut placed, &*k, &bp, deadline);
    let area = |pl: &[Placement]| pl.iter().map(|p| inst.pieces[p.ty].area).sum::<f64>() / (n_t as f64 * inst.set_area()).max(1e-9);
    // finisher only when the attempt came close (≥ 95 % of the target area placed): a few small pieces short;
    // at most 5 s, since 76 rotations per piece scan slowly on dense layouts
    if let Some(fine) = fine {
        if area(&placed) >= 0.95 && assign_sets(inst, &placed).0 < n_t { finish(inst, fine, &mut grid, &mut placed, n_t, deadline.min(Instant::now() + std::time::Duration::from_secs(5))); }
    }
    let frac = placed.iter().map(|p| inst.pieces[p.ty].area).sum::<f64>() / (n_t as f64 * inst.set_area()).max(1e-9);
    let (n, pl) = assign_sets(inst, &placed);
    (Solution { n, placements: pl, strategy: format!("blf(k{key},{:?},h{},rot{}{},n{n_t})", score, prep.h, prep.extra as u8, if prep.clusters.is_empty() { "" } else { ",pair" }) }, frac)
}

/// Right end (mm) of the pieces of a layout: max x over all vertices (circles: centre x + radius).
pub fn used_length(inst: &Instance, pl: &[Placement]) -> f64 {
    pl.iter().map(|p| {
        let t = &inst.pieces[p.ty];
        if let Some(rc) = t.circle { p.x + 2.0 * rc } else { p.vertices(inst).iter().map(|v| v[0]).fold(f64::MIN, f64::max) }
    }).fold(0.0, f64::max)
}

/// Next target after a successful first climb that got `got` sets using length `used` of `l`:
/// when the layout leaves a long empty tail, jump to the length estimate floor(got * l / used)
/// instead of +1 (each attempt is a full BLF run). Never below got + 1.
pub fn next_after_success(got: usize, used: f64, l: f64, jump: bool) -> usize {
    if !jump || used <= 0.0 { return got + 1; }
    (((got as f64) * l / used).floor() as usize).max(got + 1)
}

/// Next target after a failed first climb at `n_t` (`frac` = placed share of the n_t-set area, see
/// `blf_attempt`). `area_est`: jump straight to floor(n_t * frac), which is roughly what fits, instead of
/// stepping down 1, 2, 4, … sets, each step costing a full BLF run on large inputs.
pub fn next_after_fail(n_t: usize, frac: f64, down: usize, best: usize, area_est: bool) -> usize {
    let gallop = n_t.saturating_sub(down);
    let t = if area_est && frac > 0.0 { gallop.min((n_t as f64 * frac).floor() as usize) } else { gallop };
    t.max(best + 1)
}

/// Maximum number of placed pieces in an output (see solve()).
pub const MAX_PIECES: usize = 5000;

#[derive(Clone, Copy, Debug)]
enum Job { Climb(usize), Lattice(f64, usize), Gls, Grow, Random, Lns }

struct Shared {
    best: std::sync::Mutex<Solution>,
    t0: Instant,
    t_best: std::sync::Mutex<f64>,
    /// search deadline (ns after t0): soft limit, pulled earlier when the best layout will take long to
    /// check in Node (see `node_check_estimate`), so that search + final check stays within `time_hard`
    deadline_ns: std::sync::atomic::AtomicU64,
    soft_s: f64,
    hard_s: f64,
    /// ≥ 1: how much slower than the calibration box this run validates (see `offer`)
    slow: std::sync::Mutex<f64>,
    /// expected final check at n_UB on the calibration box (s)
    dense_check_s: f64,
    best_n: std::sync::atomic::AtomicUsize,
    tried: std::sync::Mutex<std::collections::HashSet<(usize, usize)>>,
    next_job: std::sync::atomic::AtomicUsize,
    rnd: std::sync::atomic::AtomicU64,
}

impl Shared {
    fn n(&self) -> usize { self.best_n.load(std::sync::atomic::Ordering::SeqCst) }
    fn deadline(&self) -> Instant { self.t0 + std::time::Duration::from_nanos(self.deadline_ns.load(std::sync::atomic::Ordering::SeqCst)) }
    fn reserve_check_time(&self, inst: &Instance, sol: &Solution) {
        let slow = *self.slow.lock().unwrap();
        let lim = search_deadline(self.soft_s, self.hard_s, node_check_estimate(inst, sol).max(self.dense_check_s) * slow);
        self.deadline_ns.fetch_min((lim * 1e9) as u64, std::sync::atomic::Ordering::SeqCst);
    }
    /// Offer a raw solution; validated (with repair / n−1 fallback) outside the lock.
    fn offer(&self, inst: &Instance, sol: Solution) {
        if sol.n <= self.n() { return; }
        let tv = Instant::now();
        let v = make_valid(inst, sol);
        // machine-speed factor from the Rust validation we just ran (it does the same pairwise work as the
        // Node checker): slower box or CPU contention ⇒ reserve proportionally more time for the final check
        let cost = verify::check_cost(inst, &v.placements);
        if cost > 2e7 {
            let s = slow_factor(tv.elapsed().as_secs_f64(), cost);
            let mut sl = self.slow.lock().unwrap();
            if s > *sl { *sl = s; }
        }
        let mut b = self.best.lock().unwrap();
        if v.n > b.n {
            self.best_n.store(v.n, std::sync::atomic::Ordering::SeqCst);
            *self.t_best.lock().unwrap() = self.t0.elapsed().as_secs_f64();
            self.reserve_check_time(inst, &v);
            *b = v;
        }
    }
}

/// Seconds the Node checker is expected to need for `sol` (calibrated on this repo's cloud box at ~25 ns per
/// unit of `verify::check_cost` under load, plus start-up; we use 40 ns to stay conservative).
pub fn node_check_estimate(inst: &Instance, sol: &Solution) -> f64 {
    0.15 + NODE_NS * 1e-9 * crate::verify::check_cost(inst, &sol.placements)
}

/// ns of Node checker time per unit of `verify::check_cost` (measured ≈ 25 ns on the 4-core cloud box under load).
const NODE_NS: f64 = 30.0;
/// s of Rust `make_valid` per unit of `verify::check_cost` on the same box (2.19 s for 2.7e8, poly256 layout).
/// GitHub runners (2 vCPU, 2 jobs) ran the Node check ~2× slower: the ratio measured at run time scales NODE_NS.
const RUST_NS_PER_UNIT: f64 = 8.1e-9;

/// Machine slowdown vs the calibration box, from one timed Rust validation of `cost` units; clamped to [1, 10]
/// so a fast box never shrinks the reserve and a hiccup never wipes out the search.
pub fn slow_factor(elapsed_s: f64, cost: f64) -> f64 {
    if !(cost > 0.0) || !elapsed_s.is_finite() { return 1.0; }
    (elapsed_s / cost / RUST_NS_PER_UNIT).clamp(1.0, 10.0)
}

/// Upfront estimate of the final check for a dense layout of `n` sets: each piece is bbox-close to ~2 others
/// (measured ≈ 1.55 on poly256 synth layouts), so cost ≈ 2 · n · Σ q·nv · nv̄ with nv̄ the q·nv-weighted mean.
pub fn node_check_estimate_dense(inst: &Instance, n: usize) -> f64 {
    let nv = |t: &crate::io::PieceType| if t.circle.is_some() { 128.0 } else { t.verts.len() as f64 };
    let s1: f64 = inst.pieces.iter().map(|t| t.qty as f64 * nv(t)).sum();
    let s2: f64 = inst.pieces.iter().map(|t| t.qty as f64 * nv(t) * nv(t)).sum();
    let nvbar = if s1 > 0.0 { s2 / s1 } else { 0.0 };
    0.15 + NODE_NS * 1e-9 * 2.0 * n as f64 * s1 * nvbar
}

/// Search deadline (s after start) so that search + 1.25 × the expected final check ≤ hard limit − 0.5 s,
/// never later than the soft limit and never earlier than half of it.
pub fn search_deadline(soft: f64, hard: f64, check_s: f64) -> f64 {
    (hard - 1.25 * check_s - 0.5).min(soft).max(0.5 * soft)
}

/// n_UB with the output-size safety cap: real inputs have ≤ ~1.400 pieces; a degenerate input (e.g.
/// one 1 mm triangle, n_UB ≈ 10⁶) would otherwise produce millions of pieces and an O(n²) final check.
pub fn capped_n_ub(inst: &Instance) -> usize {
    let n = bounds::bound(inst).n_ub;
    if n == 0 { return 0; }
    n.min((MAX_PIECES / inst.pieces_per_set().max(1)).max(1)).min(inst.ext.max_sets.unwrap_or(usize::MAX))
}

/// Phase 7 objective `min_length`: place k sets (k = `demands`, else the most found in a first pass) and
/// shrink the used fabric length by bisection on L (each probe is a short max-sets solve on the shorter sheet).
/// Returns the solution (valid on the original sheet, since it fits a shorter one) and the length used.
pub fn solve_min_length(inst: &Instance, params: &Params) -> (Solution, f64) {
    let t0 = Instant::now();
    let first = Params { time_soft: params.time_soft * 0.3, time_hard: params.time_soft * 0.35, ..params.clone() };
    let base = solve(inst, &first);
    let k = base.n;
    let used = |s: &Solution| s.placements.iter().map(|p| verify::shape_of(inst, p).bb.max_x).fold(0.0f64, f64::max);
    let mut best = (base.clone(), used(&base));
    if k == 0 { return best; }
    let lo_bound = (inst.set_area() * k as f64 / inst.w).max(0.0);
    let (mut lo, mut hi) = (lo_bound, best.1);
    while hi - lo > 1.0 {
        let left = params.time_soft - t0.elapsed().as_secs_f64();
        if left < 1.0 { break; }
        let mid = 0.5 * (lo + hi);
        let mut sub = inst.clone();
        sub.l = mid;
        sub.ext.max_sets = Some(k);
        let pp = Params { time_soft: left.min(params.time_soft * 0.1), time_hard: left.min(params.time_soft * 0.1) * 1.05, ..params.clone() };
        let s = solve(&sub, &pp);
        if s.n >= k {
            let s = make_valid(inst, s);
            if s.n >= k { let u = used(&s); if u < best.1 { best = (s, u); } hi = best.1.min(mid); continue; }
        }
        lo = mid;
    }
    best
}

pub fn solve(inst: &Instance, params: &Params) -> Solution { solve_timed(inst, params).0 }

/// Like `solve`, also returns the time (s) at which the best solution was found.
pub fn solve_timed(inst: &Instance, params: &Params) -> (Solution, f64) {
    let t0 = Instant::now();
    let mut b = bounds::bound(inst);
    if b.n_ub == 0 { return (Solution::empty(), 0.0); }
    b.n_ub = capped_n_ub(inst);
    let grid0 = make_valid(inst, grid_strategy(inst, b.n_ub));
    if params.verbose { eprintln!("grid n={} ({:.2}s)", grid0.n, t0.elapsed().as_secs_f64()); }
    if params.strategy == "grid" || grid0.n >= b.n_ub { return (grid0, t0.elapsed().as_secs_f64()); }
    let (start_frac, lattice_first) = if params.ai {
        let a = crate::ai::advise(inst, b.n_ub);
        if params.verbose { eprintln!("ai: {a:?}"); }
        (a.start_frac, a.lattice_first)
    } else { (params.start_frac, params.lattice_first) };
    let h = if params.res > 0.0 { params.res } else if inst.pieces_per_set() * b.n_ub > 2500 { 2.0 } else { 1.0 };
    // two rotation sets: axis-only (0/90/180/270) wins on garment data, the extended set helps tilted shapes
    let mut preps = vec![blf::Prepared::new_with(inst, h, false, params.rot_steps), blf::Prepared::new_with(inst, h, true, params.rot_steps)];
    let mut configs = vec![(0usize, blf::Score::RightEdge, 0usize), (0, blf::Score::RightEdge, 1), (0, blf::Score::LeftEdge, 0), (2, blf::Score::RightEdge, 0), (0, blf::Score::LeftEdge, 1), (1, blf::Score::RightEdge, 0)];
    // pre-paired concave pieces (pair.rs): two more preparations and climbs placed right after the main climb
    if params.pair && params.strategy != "blf-nopair" {
        let pp = [blf::Prepared::new_paired(inst, h, true, params.rot_steps), blf::Prepared::new_paired(inst, h, false, params.rot_steps)];
        if !pp[0].clusters.is_empty() {
            if params.verbose { eprintln!("pairs: {} type(s) paired", pp[0].clusters.len()); }
            let [a, b] = pp;
            preps.push(a);
            preps.push(b);
            configs.insert(1, (0, blf::Score::RightEdge, 2));
            configs.insert(3, (0, blf::Score::RightEdge, 3));
            configs.push((0, blf::Score::LeftEdge, 2));
        }
    }
    if params.contact {
        if let Some(k) = configs.iter().position(|c| *c == (0, blf::Score::RightEdge, 1)) { configs[k] = (0, blf::Score::Contact, 1); }
    }
    // LeftEdge on the extended rotation set is often the strongest single config on dense / concave files
    // but sat 5th–7th in line and rarely ran within 100 s on one thread: run it second (--fast-blf)
    if params.fast_blf {
        if let Some(k) = configs.iter().position(|c| *c == (0, blf::Score::LeftEdge, 1)) { let c = configs.remove(k); configs.insert(1, c); }
    }
    // finisher rotations (5° steps): built once; skipped on very large inputs (coarse 2 mm grid) and
    // when every type has fixed allowed rotations anyway
    let fine = if params.finish && h <= 1.0 && inst.pieces.iter().any(|p| p.allowed_rot.is_none() && p.circle.is_none()) {
        Some(blf::Prepared::new_with(inst, h, true, FINISH_STEPS))
    } else { None };
    let use_lattice = params.strategy != "blf";
    let motifs: Vec<Vec<crate::lattice::Motif>> = if use_lattice {
        (0..inst.pieces.len()).map(|t| crate::lattice::motifs_for(inst, &preps[0], t)).collect()
    } else { vec![] };
    let mut jobs = vec![Job::Climb(0)];
    let lcfg = [(0.7, 0usize), (0.5, 0), (0.9, 0), (0.7, 1), (0.3, 0)];
    for k in 0..configs.len().max(lcfg.len()) {
        if use_lattice && k < lcfg.len() { jobs.push(Job::Lattice(lcfg[k].0, lcfg[k].1)); }
        if k + 1 < configs.len() { jobs.push(Job::Climb(k + 1)); }
    }
    if params.strategy == "gls" { jobs.insert(1, Job::Gls); }
    // strip-compression separator (sep.rs) right after the first climbs
    if params.sep { let k = jobs.iter().take(3).count(); jobs.insert(k.min(jobs.len()), Job::Grow); }
    if lattice_first && use_lattice {
        if let Some(k) = jobs.iter().position(|j| matches!(j, Job::Lattice(..))) { let j = jobs.remove(k); jobs.insert(0, j); }
    }
    let t_grid = t0.elapsed().as_secs_f64();
    // reserve time for the final Node check up front (dense layout at n_UB), then refine on every new best
    let dl0 = search_deadline(params.time_soft, params.time_hard, node_check_estimate(inst, &grid0).max(node_check_estimate_dense(inst, b.n_ub)));
    if params.verbose { eprintln!("search deadline {dl0:.2}s (check estimate at n_UB {:.2}s)", node_check_estimate_dense(inst, b.n_ub)); }
    let sh = Shared {
        best_n: std::sync::atomic::AtomicUsize::new(grid0.n),
        best: std::sync::Mutex::new(grid0),
        t0,
        t_best: std::sync::Mutex::new(t_grid),
        deadline_ns: std::sync::atomic::AtomicU64::new((dl0 * 1e9) as u64),
        soft_s: params.time_soft,
        hard_s: params.time_hard,
        slow: std::sync::Mutex::new(1.0),
        dense_check_s: node_check_estimate_dense(inst, b.n_ub),
        tried: Default::default(),
        next_job: std::sync::atomic::AtomicUsize::new(0),
        rnd: std::sync::atomic::AtomicU64::new(params.seed),
    };
    let threads = if params.threads > 0 { params.threads } else {
        std::thread::available_parallelism().map(|n| n.get()).unwrap_or(1).min(8)
    };
    let worker = |wid: usize| {
        loop {
            if Instant::now() >= sh.deadline() || sh.n() >= b.n_ub { return; }
            let j = sh.next_job.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
            let job = if j < jobs.len() { jobs[j] } else if params.lns && (j - jobs.len()) % 2 == 0 { Job::Lns } else { Job::Random };
            match job {
                Job::Climb(ci) => {
                    let (key, score, pi) = configs[ci];
                    let mut n_t = if ci == 0 { ((b.n_ub as f64 * start_frac).floor() as usize).max(sh.n() + 1) } else { sh.n() + 1 };
                    // galloping descent when the start is too high: 1, 2, 4, … sets per consecutive failure
                    let mut down = 1usize;
                    loop {
                        n_t = n_t.min(b.n_ub);
                        if Instant::now() >= sh.deadline() || sh.n() >= b.n_ub { break; }
                        if n_t <= sh.n() { n_t = sh.n() + 1; continue; }
                        if !sh.tried.lock().unwrap().insert((n_t, ci)) { if ci == 0 { n_t += 1; continue; } break; }
                        let ta = Instant::now();
                        let ys = if params.fast_blf && ci > 0 { 2 } else { 1 };
                        let (sol, frac) = blf_attempt(inst, &preps[pi], fine.as_ref(), n_t, key, score, ys, sh.n() + 1, sh.deadline());
                        let got = sol.n;
                        let sol_pl = if got >= n_t && ci == 0 && params.jump_up { sol.placements.clone() } else { Vec::new() };
                        if params.verbose { eprintln!("  [w{wid}] {} -> n={} placed {:.1}% ({:.2}s)", sol.strategy, got, 100.0 * frac, ta.elapsed().as_secs_f64()); }
                        sh.offer(inst, sol);
                        if got >= n_t {
                            n_t = if ci == 0 { next_after_success(got, used_length(inst, &sol_pl), inst.l, params.jump_up) } else { n_t.max(got) + 1 };
                            down = 1;
                        }
                        else if ci == 0 && n_t > sh.n() + 1 { n_t = next_after_fail(n_t, frac, down, sh.n(), params.area_est); down *= 2; }
                        else { break; }
                    }
                }
                Job::Lattice(frac, mc) => {
                    let mut n_t = sh.n() + 1;
                    while Instant::now() < sh.deadline() && n_t <= b.n_ub {
                        let ta = Instant::now();
                        let placed = crate::lattice::run(inst, &preps[0], &motifs, n_t, frac, mc, sh.n() + 1, sh.deadline());
                        let (n, pl) = assign_sets(inst, &placed);
                        if params.verbose { eprintln!("  [w{wid}] lattice(f{frac},m{mc},n{n_t}) -> n={n} ({:.2}s)", ta.elapsed().as_secs_f64()); }
                        sh.offer(inst, Solution { n, placements: pl, strategy: format!("lattice(f{frac},m{mc},n{n_t})") });
                        if n >= n_t { n_t = n_t.max(sh.n()) + 1; } else { break; }
                    }
                }
                Job::Gls => {
                    let base = sh.best.lock().unwrap().clone();
                    let left = sh.deadline().saturating_duration_since(Instant::now()).as_secs_f64();
                    let dl = Instant::now() + std::time::Duration::from_secs_f64(left.min(20.0));
                    for prep in &preps {
                        let g = crate::raster::Grid::for_inst(inst, prep.r, prep.h);
                        if crate::gls::items_from(inst, prep, &g, &base.placements).is_none() { continue; }
                        if let Some(pl) = crate::gls::add_one_set(inst, prep, &base.placements, params.seed, dl) {
                            let (n, pl) = assign_sets(inst, &pl);
                            sh.offer(inst, Solution { n, placements: pl, strategy: format!("gls(+1 from {})", base.strategy) });
                        }
                        break;
                    }
                }
                Job::Grow => {
                    let mut fails = 0;
                    let mut seed = params.seed;
                    // at most 30 % of the remaining search time, so the BLF climbs are not starved
                    let left = sh.deadline().saturating_duration_since(Instant::now()).as_secs_f64();
                    let job_end = Instant::now() + std::time::Duration::from_secs_f64(0.3 * left);
                    while fails < 3 && Instant::now() < job_end && Instant::now() < sh.deadline() && sh.n() < b.n_ub {
                        let base = sh.best.lock().unwrap().clone();
                        if base.n == 0 { break; }
                        let ta = Instant::now();
                        seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
                        let r = crate::sep::grow(inst, &base.placements, base.n + 1, seed, job_end.min(sh.deadline()), params.verbose);
                        if params.verbose { eprintln!("  [w{wid}] sep grow {} -> {} {} ({:.2}s)", base.n, base.n + 1, if r.is_some() { "ok" } else { "fail" }, ta.elapsed().as_secs_f64()); }
                        match r {
                            Some(pl) => {
                                let (n, pl) = assign_sets(inst, &pl);
                                sh.offer(inst, Solution { n, placements: pl, strategy: format!("sep(+1 from {})", base.strategy) });
                                fails = 0;
                            }
                            None => fails += 1,
                        }
                    }
                }
                Job::Lns => {
                    let seed = sh.rnd.fetch_add(0x9E3779B97F4A7C15, std::sync::atomic::Ordering::SeqCst) | 1;
                    let pi = (seed >> 7) as usize % 2;
                    let left = sh.deadline().saturating_duration_since(Instant::now()).as_secs_f64();
                    let dl = Instant::now() + std::time::Duration::from_secs_f64(left.min(30.0));
                    let ta = Instant::now();
                    let mut l = crate::lns::Lns::new(inst, &preps[pi], sh.n() + 1, blf::Score::RightEdge, seed, dl.min(sh.deadline()));
                    l.run(dl.min(sh.deadline()), &|| sh.n(), &mut |pl| {
                        let (n, pl) = assign_sets(inst, &pl);
                        sh.offer(inst, Solution { n, placements: pl, strategy: format!("lns(rot{pi})") });
                    });
                    if params.verbose { eprintln!("  [w{wid}] lns rot{pi} target {} missing {:.0} {:?} ({:.2}s)", l.target, l.missing_area(), l.stats, ta.elapsed().as_secs_f64()); }
                }
                Job::Random => {
                    let seed = sh.rnd.fetch_add(0x9E3779B97F4A7C15, std::sync::atomic::Ordering::SeqCst) | 1;
                    let mut rng = seed;
                    let mut next = || { rng ^= rng << 13; rng ^= rng >> 7; rng ^= rng << 17; (rng >> 11) as f64 / (1u64 << 53) as f64 };
                    let amp = 0.1 + 0.4 * next();
                    let noise: Vec<f64> = (0..inst.pieces.len()).map(|_| ((next() * 2.0 - 1.0) * amp).exp()).collect();
                    let score = if next() < 0.5 { blf::Score::RightEdge } else { blf::Score::LeftEdge };
                    let pi = ((next() * preps.len() as f64) as usize).min(preps.len() - 1);
                    let n_t = sh.n() + 1;
                    let key = |t: usize| inst.pieces[t].area * noise[t];
                    let order = blf::order_for_prep(inst, &preps[pi], n_t, &key);
                    let bp = blf::BlfParams { y_step: 1, score, compact: true };
                    let mut grid = crate::raster::Grid::for_inst(inst, preps[pi].r, preps[pi].h);
                    let mut placed = blf::run_on(inst, &preps[pi], &mut grid, &[], &order, &bp, n_t, sh.deadline());
                    augment(inst, &preps[pi], &mut grid, &mut placed, &key, &bp, sh.deadline());
                    let (n, pl) = assign_sets(inst, &placed);
                    if params.verbose { eprintln!("  [w{wid}] rnd amp={amp:.2} {:?} rot{pi} -> n={n}", score); }
                    sh.offer(inst, Solution { n, placements: pl, strategy: format!("blf-rnd({:?},h{h},rot{pi})", score) });
                }
            }
        }
    };
    if threads <= 1 {
        worker(0);
    } else {
        std::thread::scope(|s| { for w in 0..threads { let wk = &worker; s.spawn(move || wk(w)); } });
    }
    let t_best = *sh.t_best.lock().unwrap();
    let (slow, dl) = (*sh.slow.lock().unwrap(), sh.deadline().duration_since(t0).as_secs_f64());
    let best = sh.best.into_inner().unwrap();
    if params.verbose { eprintln!("best n={} ub={} threads={threads} {:.2}s (found at {t_best:.2}s) slow={slow:.2} deadline={dl:.2}s", best.n, b.n_ub, t0.elapsed().as_secs_f64()); }
    (best, t_best)
}
