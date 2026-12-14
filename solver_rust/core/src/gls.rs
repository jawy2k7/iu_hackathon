//! "n → n+1" improvement by overlap minimisation on the raster (a light-weight guided local search
//! in the spirit of GLS / sparrow, re-implemented from the idea only): insert the pieces of one more
//! set, allowing overlap, then repeatedly relocate overlapping pieces (exact free spot if one exists,
//! otherwise the sampled position/rotation with the smallest weighted overlap). Piece weights grow
//! while a piece keeps overlapping (guided penalties), steering moves towards other pieces.
//! Success = zero overlapping cells ⇒ all rasters disjoint ⇒ gap-safe layout with n+1 sets.
use crate::blf::{self, Prepared};
use crate::io::{Instance, Placement};
use crate::raster::Grid;
use std::time::Instant;

#[derive(Clone, Copy, Debug)]
pub struct Item { pub ty: usize, pub ri: usize, pub gx: i64, pub gy: i64 }

struct Rng(u64);
impl Rng {
    fn f(&mut self) -> f64 { self.0 ^= self.0 << 13; self.0 ^= self.0 >> 7; self.0 ^= self.0 << 17; (self.0 >> 11) as f64 / (1u64 << 53) as f64 }
    fn below(&mut self, n: usize) -> usize { ((self.f() * n as f64) as usize).min(n.saturating_sub(1)) }
}

/// Recover raster coordinates of placements produced by blf/lattice (pose → cell).
pub fn items_from(inst: &Instance, prep: &Prepared, grid: &Grid, pl: &[Placement]) -> Option<Vec<Item>> {
    pl.iter().map(|p| {
        let t = &inst.pieces[p.ty];
        let ri = prep.rasters[p.ty].iter().position(|r| { let d = (r.rot - p.rot).abs(); d.min(360.0 - d) < 1e-3 })?;
        let r = &prep.rasters[p.ty][ri];
        let rad = if let Some(rc) = t.circle { rc } else { t.radius };
        let gx = ((p.x + rad - r.off[0]) / prep.h).round() as i64 + grid.pad;
        let gy = ((p.y + rad - r.off[1]) / prep.h).round() as i64 + grid.pad;
        Some(Item { ty: p.ty, ri, gx, gy })
    }).collect()
}

/// Try to add one complete set to `base` (an n-set layout). Returns placements on success.
pub fn add_one_set(inst: &Instance, prep: &Prepared, base: &[Placement], seed: u64, deadline: Instant) -> Option<Vec<Placement>> {
    let mut grid = Grid::for_inst(inst, prep.r, prep.h);
    let mut counts = vec![0u16; grid.nx * grid.ny];
    let mut items = items_from(inst, prep, &grid, base)?;
    for it in &items { grid.add_counted(&mut counts, &prep.rasters[it.ty][it.ri], it.gx, it.gy); }
    let mut rng = Rng(seed | 1);
    // pieces of the extra set (big first)
    let mut need: Vec<usize> = (0..inst.pieces.len()).flat_map(|t| {
        let have = items.iter().filter(|i| i.ty == t).count();
        let n = base.iter().map(|p| p.set_id + 1).max().unwrap_or(0);
        std::iter::repeat_n(t, ((n + 1) * inst.pieces[t].qty).saturating_sub(have))
    }).collect();
    need.sort_by(|&a, &b| inst.pieces[b].area.partial_cmp(&inst.pieces[a].area).unwrap());
    for t in need {
        let it = best_spot(inst, prep, &grid, t, None, &mut rng, 400)?;
        grid.add_counted(&mut counts, &prep.rasters[t][it.ri], it.gx, it.gy);
        items.push(it);
    }
    let mut w = vec![1.0f64; items.len()];
    let mut ov: Vec<u32> = (0..items.len()).map(|i| own_overlap(&mut grid, &mut counts, prep, &items[i])).collect();
    let mut iters = 0u64;
    let verbose = std::env::var("GLS_DEBUG").is_ok();
    while Instant::now() < deadline {
        let bad: Vec<usize> = (0..items.len()).filter(|&i| ov[i] > 0).collect();
        if verbose && iters % 2000 == 0 { eprintln!("gls it={iters} bad={} total_ov={}", bad.len(), ov.iter().sum::<u32>()); }
        if bad.is_empty() {
            let pls = items.iter().map(|it| blf::pose(inst, &grid, &prep.rasters[it.ty][it.ri], it.ty, it.gx, it.gy)).collect();
            return Some(pls);
        }
        // pick an overlapping piece, proportional to weight·overlap
        let tot: f64 = bad.iter().map(|&i| w[i] * ov[i] as f64).sum();
        let mut r = rng.f() * tot;
        let mut i = bad[0];
        for &j in &bad { r -= w[j] * ov[j] as f64; if r <= 0.0 { i = j; break; } }
        let old = items[i];
        grid.remove_counted(&mut counts, &prep.rasters[old.ty][old.ri], old.gx, old.gy);
        let cur = grid.overlap(&prep.rasters[old.ty][old.ri], old.gx, old.gy);
        iters += 1;
        let exact = rng.f() < 0.05;
        let cand = if exact { best_spot(inst, prep, &grid, old.ty, Some(old), &mut rng, 200) } else { sample_spot(inst, prep, &grid, old.ty, Some(old), &mut rng, 200) }.unwrap_or(old);
        let cov = grid.overlap(&prep.rasters[cand.ty][cand.ri], cand.gx, cand.gy);
        let new = if cov < cur || (cov == cur && rng.f() < 0.5) || rng.f() < 0.02 { cand } else { old };
        grid.add_counted(&mut counts, &prep.rasters[new.ty][new.ri], new.gx, new.gy);
        items[i] = new;
        // guided penalty: pieces that keep overlapping get heavier
        if cov > 0 && new.gx == cand.gx && new.gy == cand.gy { w[i] += 0.3; }
        // refresh overlaps of items near old/new positions
        let touch = |it: &Item| -> (i64, i64, i64, i64) { let r = &prep.rasters[it.ty][it.ri]; (it.gx, it.gy, it.gx + r.cw as i64, it.gy + r.ch as i64) };
        let (a, b) = (touch(&old), touch(&new));
        for j in 0..items.len() {
            let c = touch(&items[j]);
            let hit = |q: (i64, i64, i64, i64)| !(c.2 < q.0 || q.2 < c.0 || c.3 < q.1 || q.3 < c.1);
            if j == i || hit(a) || hit(b) { ov[j] = own_overlap(&mut grid, &mut counts, prep, &items[j]); }
        }
    }
    None
}

fn own_overlap(grid: &mut Grid, counts: &mut [u16], prep: &Prepared, it: &Item) -> u32 {
    let r = &prep.rasters[it.ty][it.ri];
    grid.remove_counted(counts, r, it.gx, it.gy);
    let o = grid.overlap(r, it.gx, it.gy);
    grid.add_counted(counts, r, it.gx, it.gy);
    o
}

/// Exact free spot (leftmost, any rotation) if one exists; otherwise the sampled spot with the
/// smallest overlap (samples near `near` when given, plus global ones).
fn best_spot(inst: &Instance, prep: &Prepared, grid: &Grid, t: usize, near: Option<Item>, rng: &mut Rng, samples: usize) -> Option<Item> {
    let mut best: Option<(f64, Item)> = None;
    for (ri, r) in prep.rasters[t].iter().enumerate() {
        let (Some((xlo, xhi)), Some((ylo, yhi))) = (grid.x_range(r, inst.l), grid.y_range(r, inst.w)) else { continue };
        for y in ylo..=yhi {
            let lim = best.map(|b| ((b.0 - r.bx1) / prep.h).floor() as i64 + grid.pad).unwrap_or(xhi).min(xhi);
            if lim < xlo { continue; }
            if let Some(x) = grid.find_x(r, y, xlo, lim) {
                let sc = (x - grid.pad) as f64 * prep.h + r.bx1;
                if best.map(|b| sc < b.0).unwrap_or(true) { best = Some((sc, Item { ty: t, ri, gx: x, gy: y })); }
            }
        }
    }
    if let Some((_, it)) = best { return Some(it); }
    sample_spot(inst, prep, grid, t, near, rng, samples)
}

fn sample_spot(inst: &Instance, prep: &Prepared, grid: &Grid, t: usize, near: Option<Item>, rng: &mut Rng, samples: usize) -> Option<Item> {
    let mut bo: Option<(u32, Item)> = None;
    for s in 0..samples {
        let ri = rng.below(prep.rasters[t].len());
        let r = &prep.rasters[t][ri];
        let (Some((xlo, xhi)), Some((ylo, yhi))) = (grid.x_range(r, inst.l), grid.y_range(r, inst.w)) else { continue };
        let (x, y) = match near {
            Some(n) if s % 4 != 0 => {
                let d = 1 + rng.below(if s % 4 == 1 { 4 } else { 30 }) as i64;
                ((n.gx + rng.below(2 * d as usize + 1) as i64 - d).clamp(xlo, xhi), (n.gy + rng.below(2 * d as usize + 1) as i64 - d).clamp(ylo, yhi))
            }
            _ => (xlo + rng.below((xhi - xlo + 1) as usize) as i64, ylo + rng.below((yhi - ylo + 1) as usize) as i64),
        };
        let o = grid.overlap(r, x, y);
        if bo.map(|b| o < b.0).unwrap_or(true) { bo = Some((o, Item { ty: t, ri, gx: x, gy: y })); }
    }
    bo.map(|b| b.1)
}
