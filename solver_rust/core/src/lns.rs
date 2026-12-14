//! Ruin & recreate (large neighbourhood search) on the raster grid, to fit one more complete set.
//!
//! State: a feasible raster layout (every piece on the conservative grid of `raster.rs`) plus the list of
//! pieces still missing for the target number of sets. One move removes every piece whose box meets a
//! random window ("ruin"), then puts the removed and the missing pieces back with BLF in a slightly
//! shuffled big-first order ("recreate"). The move is kept when the missing area does not grow. When
//! nothing is missing the layout holds the target; it is offered and the next set's pieces become missing.
//!
//! Idea sources (no code taken): G. Schrimpf, J. Schneider, H. Stamm-Wilbrandt, G. Dueck, "Record breaking
//! optimization results using the ruin and recreate principle", J. Comput. Phys. 159 (2000); the
//! ruin-and-recreate / LNS family used for irregular knapsack nesting, e.g. T. Imamichi, M. Yagiura,
//! H. Nagamochi, "An iterated local search algorithm based on nonlinear programming for the irregular
//! strip packing problem", Discrete Optimization 6 (2009).
//! Every layout this module returns is re-verified exactly (verify.rs + Node checker) before output.
use crate::blf::{self, BlfParams, Prepared, Score};
use crate::io::{Instance, Placement};
use crate::raster::Grid;
use std::time::Instant;

#[derive(Clone, Copy, Debug)]
struct Item { ty: usize, ri: usize, gx: i64, gy: i64 }

struct Rng(u64);
impl Rng {
    fn f(&mut self) -> f64 { self.0 ^= self.0 << 13; self.0 ^= self.0 >> 7; self.0 ^= self.0 << 17; (self.0 >> 11) as f64 / (1u64 << 53) as f64 }
}

/// Counters of one run (for logs and tests).
#[derive(Default, Debug, Clone, Copy)]
pub struct Stats { pub moves: usize, pub accepted: usize, pub sets_found: usize }

pub struct Lns<'a> {
    inst: &'a Instance,
    prep: &'a Prepared,
    items: Vec<Item>,
    /// types of the pieces still missing for `target` sets (one entry per piece)
    missing: Vec<usize>,
    pub target: usize,
    rng: Rng,
    /// typical piece size (mm): sets the ruin window
    unit: f64,
    pub stats: Stats,
    grav: f64,
    /// annealing temperature on the missing area (mm²); 0 = accept only non-worsening moves
    pub temp: f64,
    pub anneal: bool,
    best: Option<(Vec<Item>, Vec<usize>, f64)>,
}

impl<'a> Lns<'a> {
    /// Start from a BLF layout aiming at `target` sets (big pieces first).
    pub fn new(inst: &'a Instance, prep: &'a Prepared, target: usize, score: Score, seed: u64, deadline: Instant) -> Lns<'a> {
        assert!(prep.clusters.is_empty(), "lns works on single-piece preparations");
        let order = blf::order_for(inst, target, &|t| inst.pieces[t].area);
        let mut s = Lns { inst, prep, items: vec![], missing: vec![], target, rng: Rng(seed | 1),
            unit: (inst.set_area() / inst.pieces_per_set().max(1) as f64).sqrt(), stats: Stats::default(), grav: 0.0, temp: 0.0, anneal: true, best: None };
        let mut grid = Grid::for_inst(inst, prep.r, prep.h);
        let (placed, fails) = s.insert(&mut grid, &order, score, None, deadline);
        s.items = placed;
        s.missing = fails;
        s.grav = s.gravity(&s.items);
        s
    }

    fn area(&self, tys: &[usize]) -> f64 { tys.iter().map(|&t| self.inst.pieces[t].area).sum() }

    /// Missing area (mm²) for the current target.
    pub fn missing_area(&self) -> f64 { self.area(&self.missing) }

    /// BLF-insert `order` into `grid`; returns the placed items and the types that did not fit.
    fn insert(&self, grid: &mut Grid, order: &[usize], score: Score, xwin: Option<(f64, f64)>, deadline: Instant) -> (Vec<Item>, Vec<usize>) {
        let bp = BlfParams { y_step: if xwin.is_some() { 2 } else { 1 }, score, compact: true };
        let mut dead = vec![false; self.inst.pieces.len()];
        let (mut placed, mut fails) = (Vec::with_capacity(order.len()), Vec::new());
        for &t in order {
            if dead[t] || Instant::now() > deadline { fails.push(t); continue; }
            match blf::find_best_in(self.inst, self.prep, grid, &self.prep.rasters[t], &bp, xwin) {
                Some((ri, gx, gy)) => { grid.place(&self.prep.rasters[t][ri], gx, gy); placed.push(Item { ty: t, ri, gx, gy }); }
                // the grid only fills up: the same type will not fit later in this pass either
                None => { dead[t] = true; fails.push(t); }
            }
        }
        (placed, fails)
    }

    fn grid_of(&self, items: &[Item]) -> Grid {
        let mut g = Grid::for_inst(self.inst, self.prep.r, self.prep.h);
        for it in items { g.place(&self.prep.rasters[it.ty][it.ri], it.gx, it.gy); }
        g
    }

    /// World box of an item: [x0, y0, x1, y1].
    fn bbox(&self, g: &Grid, it: &Item) -> [f64; 4] {
        let pr = &self.prep.rasters[it.ty][it.ri];
        let o = g.cell_origin(it.gx, it.gy);
        [o[0] + pr.bx0, o[1] + pr.by0, o[0] + pr.bx1, o[1] + pr.by1]
    }

    /// Web poses of the current layout (set ids unassigned).
    pub fn placements(&self) -> Vec<Placement> {
        let g = Grid::new(self.inst.l, self.inst.w, self.prep.r, self.prep.h);
        self.items.iter().map(|it| blf::pose(self.inst, &g, &self.prep.rasters[it.ty][it.ri], it.ty, it.gx, it.gy)).collect()
    }

    /// Raise the target to `n` sets: the extra pieces become missing.
    pub fn raise_target(&mut self, n: usize) {
        while self.target < n {
            self.target += 1;
            for (t, p) in self.inst.pieces.iter().enumerate() { for _ in 0..p.qty { self.missing.push(t); } }
        }
    }

    /// One ruin-and-recreate move. Returns true when it was accepted.
    pub fn step(&mut self, deadline: Instant) -> bool {
        self.stats.moves += 1;
        let inst = self.inst;
        let g0 = Grid::new(inst.l, inst.w, self.prep.r, self.prep.h);
        let used = self.items.iter().map(|it| self.bbox(&g0, it)[2]).fold(0.0, f64::max).max(self.unit);
        // window: 1.5–4 typical pieces wide, 30–100 % of the fabric width, anywhere along the used length
        let ww = self.unit * (1.0 + 1.5 * self.rng.f());
        let wh = (self.unit * (1.0 + 2.0 * self.rng.f())).min(inst.w);
        let x0 = self.rng.f() * (used - 0.5 * ww).max(0.0);
        let y0 = self.rng.f() * (inst.w - wh).max(0.0);
        let win = [x0, y0, x0 + ww, y0 + wh];
        let (mut kept, mut removed) = (Vec::with_capacity(self.items.len()), Vec::new());
        // x-span of the removed pieces: every one of them can go back where it was
        let (mut rx0, mut rx1) = (win[0], win[2]);
        for it in &self.items {
            let b = self.bbox(&g0, it);
            if b[0] < win[2] && b[2] > win[0] && b[1] < win[3] && b[3] > win[1] { removed.push(it.ty); rx0 = rx0.min(b[0]); rx1 = rx1.max(b[2]); } else { kept.push(*it); }
        }
        if removed.is_empty() && self.missing.is_empty() { return false; }
        // recreate: removed + missing, big first with ±30 % noise on the key
        // half of the moves put the missing pieces first: a big missing piece may take the window and push
        // out smaller ones, which fit into holes elsewhere more easily (`try_missing`)
        // refill only around the removed pieces (left edges within half a typical piece): keeps a move cheap.
        // Three refills with different orders / scores; the one leaving the least missing area is kept.
        let xw = Some((rx0 - 0.5 * self.unit, rx1 + 0.5 * self.unit));
        let base = self.grid_of(&kept);
        let mut trial: Option<(f64, Vec<Item>, Vec<usize>)> = None;
        for _ in 0..3 {
            let boost = if self.rng.f() < 0.5 { 1e12 } else { 0.0 };
            let mut order: Vec<(f64, usize)> = removed.iter().map(|&t| (0.0, t)).chain(self.missing.iter().map(|&t| (boost, t)))
                .map(|(b, t)| (b + inst.pieces[t].area * (0.6 * self.rng.f() - 0.3).exp(), t)).collect();
            order.sort_by(|a, b| b.0.partial_cmp(&a.0).unwrap());
            let order: Vec<usize> = order.into_iter().map(|(_, t)| t).collect();
            let score = if self.rng.f() < 0.5 { Score::RightEdge } else { Score::LeftEdge };
            let mut grid = base.clone_grid();
            let (p, f) = self.insert(&mut grid, &order, score, xw, deadline);
            let m = self.area(&f);
            if trial.as_ref().map(|t| m < t.0).unwrap_or(true) { trial = Some((m, p, f)); }
            if m <= self.missing_area() + 1e-6 { break; }
        }
        let (_, placed, fails) = trial.unwrap();
        if Instant::now() > deadline { return false; }
        // accept: less missing area, or the same missing area with the pieces no further right on average
        // (area-weighted centre x, "gravity"): pushes free space to the tail where a big missing piece fits
        let (m_new, m_old) = (self.area(&fails), self.missing_area());
        kept.extend(placed);
        let g_new = self.gravity(&kept);
        // a tie on missing area may move the gravity right by up to 2 % of a piece (random threshold),
        // so the search can leave a plateau instead of rejecting almost every move
        let tol = 0.02 * self.unit * self.rng.f();
        // simulated annealing on the missing area (Kirkpatrick et al. 1983): a worse move is kept with
        // probability exp(-Δ/T), so the layout can be rearranged through slightly worse states
        let worse_ok = self.temp > 0.0 && m_new > m_old + 1e-6 && self.rng.f() < (-(m_new - m_old) / self.temp).exp();
        if m_new < m_old - 1e-6 || (m_new <= m_old + 1e-6 && g_new <= self.grav + tol) || worse_ok {
            self.grav = g_new;
            self.items = kept;
            self.missing = fails;
            self.stats.accepted += 1;
            if self.best.as_ref().map(|b| m_new < b.2 - 1e-6).unwrap_or(true) { self.best = Some((self.items.clone(), self.missing.clone(), m_new)); }
            true
        } else { false }
    }

    /// Go back to the best state seen at the current target (least missing area).
    pub fn restore_best(&mut self) {
        if let Some((it, mi, _)) = self.best.clone() { self.items = it; self.missing = mi; self.grav = self.gravity(&self.items); }
    }

    /// Try the missing pieces anywhere on the current layout (no ruin). Returns true if any got placed.
    pub fn try_missing(&mut self, deadline: Instant) -> bool {
        if self.missing.is_empty() { return false; }
        let mut order = self.missing.clone();
        order.sort_by(|&a, &b| self.inst.pieces[b].area.partial_cmp(&self.inst.pieces[a].area).unwrap());
        let mut grid = self.grid_of(&self.items);
        let (placed, fails) = self.insert(&mut grid, &order, Score::LeftEdge, None, deadline);
        if placed.is_empty() { return false; }
        self.items.extend(placed);
        self.missing = fails;
        self.grav = self.gravity(&self.items);
        true
    }

    /// Area-weighted mean of the item box centres along x (mm).
    fn gravity(&self, items: &[Item]) -> f64 {
        let g0 = Grid::new(self.inst.l, self.inst.w, self.prep.r, self.prep.h);
        let (mut s, mut a) = (0.0, 0.0);
        for it in items { let b = self.bbox(&g0, it); let ar = self.inst.pieces[it.ty].area; s += ar * 0.5 * (b[0] + b[2]); a += ar; }
        if a > 0.0 { s / a } else { 0.0 }
    }

    /// Search until `deadline`. `best_n()` = best number of sets known (from any job); every layout that
    /// reaches the target is passed to `found` and the target moves one set up.
    pub fn run(&mut self, deadline: Instant, best_n: &dyn Fn() -> usize, found: &mut dyn FnMut(Vec<Placement>)) {
        // temperature: from 30 % of a mean piece area down to 0.3 % over each segment of 200 moves without a
        // new best, then back to the best state and reheat
        let t0 = 0.3 * self.unit * self.unit;
        let mut since_best = 0usize;
        let mut best_m = self.missing_area();
        loop {
            if Instant::now() >= deadline { return; }
            let b = best_n();
            if b >= self.target { self.raise_target(b + 1); self.best = None; best_m = self.missing_area(); }
            if self.missing.is_empty() {
                self.stats.sets_found += 1;
                found(self.placements());
                self.raise_target(self.target + 1);
                self.best = None;
                best_m = self.missing_area();
                continue;
            }
            since_best += 1;
            if since_best >= 200 { self.restore_best(); since_best = 0; }
            self.temp = if self.anneal { t0 * 0.01f64.powf(since_best as f64 / 200.0) } else { 0.0 };
            if self.missing_area() < best_m - 1e-6 { best_m = self.missing_area(); since_best = 0; }
            self.step(deadline);
            if self.stats.moves % 10 == 0 { self.try_missing(deadline); }
        }
    }
}
