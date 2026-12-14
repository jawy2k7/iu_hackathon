//! Lattice (wallpaper groups p1 / p2) packing of identical pieces, used for the big piece types;
//! the remaining (small) types are filled in by BLF. Only translations (p1) and 180° rotations (p2)
//! are used because mirroring is forbidden.
//!
//! Everything is computed on the conservative raster, so any accepted position is gap-safe; the
//! final solution is still verified exactly.
use crate::blf::{self, BlfParams, Prepared};
use crate::geom;
use crate::io::{Instance, Placement};
use crate::raster::{union_raster, Grid, PieceRaster};
use std::time::Instant;

/// A motif element: raster index (into prep.rasters[ty]) and its cell offset inside the motif.
#[derive(Clone, Debug)]
pub struct Motif {
    pub ty: usize,
    pub elems: Vec<(usize, i64, i64)>,
    /// lattice vectors in cells: t1 = (dx1, 0), t2 = (sx, dy)
    pub dx1: i64,
    pub sx: i64,
    pub dy: i64,
    /// motif union size (cells)
    pub cw: usize,
    pub ch: usize,
    pub density: f64,
    pub kind: &'static str,
}

fn scratch(prep: &Prepared, size_cells: usize) -> Grid {
    let mm = size_cells as f64 * prep.h;
    Grid::new(mm, mm, prep.r, prep.h)
}

/// Best relative position of `b` next to `a` (a at origin) minimising the union bbox area.
fn best_pair(prep: &Prepared, a: &PieceRaster, b: &PieceRaster) -> (i64, i64) {
    let size = 3 * (a.cw.max(a.ch) + b.cw.max(b.ch)) + 8;
    let mut g = scratch(prep, size);
    let (x0, y0) = ((b.cw + 2) as i64, (b.ch + 2) as i64);
    g.place(a, x0, y0);
    let mut best = (i64::MAX, 0i64, 0i64);
    for dy in -(b.ch as i64) + 1..(a.ch as i64) {
        let y = y0 + dy;
        if let Some(x) = g.find_x(b, y, x0 - b.cw as i64, x0 + a.cw as i64) {
            let dx = x - x0;
            let w = (a.cw as i64).max(dx + b.cw as i64) - 0.min(dx);
            let h = (a.ch as i64).max(dy + b.ch as i64) - 0.min(dy);
            if w * h < best.0 { best = (w * h, dx, dy); }
        }
    }
    (best.1, best.2)
}

/// Lattice for a motif raster: t1 horizontal minimal, then minimal dy with a feasible shear sx.
fn lattice_vectors(prep: &Prepared, u: &PieceRaster) -> Option<(i64, i64, i64)> {
    let size = 7 * u.cw.max(u.ch) + 16;
    let mut g = scratch(prep, size);
    let (x0, y0) = ((3 * u.cw + 4) as i64, (2 * u.ch + 4) as i64);
    g.place(u, x0, y0);
    let x1 = g.find_x(u, y0, x0 + 1, x0 + u.cw as i64 + 1)?;
    let dx1 = x1 - x0;
    // build the full row ±3
    let mut row = scratch(prep, size);
    for k in -3..=3 { row.place(u, x0 + k * dx1, y0); }
    for dy in 1..=(u.ch as i64 + 1) {
        let mut from = x0;
        while let Some(x) = row.find_x(u, y0 + dy, from, x0 + dx1 - 1) {
            let sx = x - x0;
            // rows 2 apart must also be clear
            let x2 = x0 + 2 * sx;
            let ok2 = (y0 + 2 * dy + u.ch as i64) as usize >= row.ny || row.fits(u, x2 - dx1 * ((2 * sx) / dx1), y0 + 2 * dy);
            if ok2 { return Some((dx1, sx, dy)); }
            from = x + 1;
        }
    }
    None
}

pub fn motifs_for(inst: &Instance, prep: &Prepared, ty: usize) -> Vec<Motif> {
    let rs = &prep.rasters[ty];
    let area = inst.pieces[ty].area;
    let mut out = Vec::new();
    // p1 for every rotation
    for (ri, r) in rs.iter().enumerate() {
        let u = union_raster(&[(r, 0, 0)]);
        if let Some((dx1, sx, dy)) = lattice_vectors(prep, &u) {
            let d = area / ((dx1 * dy) as f64 * prep.h * prep.h);
            out.push(Motif { ty, elems: vec![(ri, 0, 0)], dx1, sx, dy, cw: u.cw, ch: u.ch, density: d, kind: "p1" });
        }
    }
    // p2: pair raster with its 180° partner (if present in the candidate set)
    for (ri, r) in rs.iter().enumerate() {
        let partner = rs.iter().position(|q| { let d = (q.rot - geom::norm_deg(r.rot + 180.0)).abs(); d.min(360.0 - d) < 1e-6 });
        let Some(pj) = partner else { continue };
        if pj < ri { continue; }
        let (dx, dy) = best_pair(prep, r, &rs[pj]);
        let (ox, oy) = ((-dx).max(0), (-dy).max(0));
        let parts = [(r, ox, oy), (&rs[pj], ox + dx, oy + dy)];
        let u = union_raster(&parts);
        if let Some((dx1, sx, ddy)) = lattice_vectors(prep, &u) {
            let d = 2.0 * area / ((dx1 * ddy) as f64 * prep.h * prep.h);
            out.push(Motif { ty, elems: vec![(ri, ox, oy), (pj, ox + dx, oy + dy)], dx1, sx, dy: ddy, cw: u.cw, ch: u.ch, density: d, kind: "p2" });
        }
    }
    out.sort_by(|a, b| b.density.partial_cmp(&a.density).unwrap());
    out
}

/// Place `count` copies of motif's piece type on the grid following the lattice, starting at the
/// current left frontier. Tries a few lattice phase offsets and keeps the one with the smallest
/// right extent. Returns placements (set_id unset) or None if fewer than `count` fit.
pub fn place_block(inst: &Instance, prep: &Prepared, grid: &mut Grid, m: &Motif, count: usize) -> Option<Vec<Placement>> {
    let rs = &prep.rasters[m.ty];
    let mut best: Option<(i64, Grid, Vec<Placement>)> = None;
    let phases = [0.0, 0.25, 0.5, 0.75];
    for &py in &phases {
        for &px in &phases {
            let mut g = grid.clone_grid();
            let mut out = Vec::with_capacity(count);
            let ox = (px * m.dx1 as f64) as i64;
            let oy = (py * m.dy as f64) as i64;
            // candidate element positions sorted by x then y
            let mut cands: Vec<(i64, i64, usize)> = Vec::new();
            let rows = (g.ny as i64) / m.dy + 2;
            for j in -1..rows {
                let y = oy + j * m.dy;
                let shift = (j * m.sx).rem_euclid(m.dx1);
                let mut x = ox + shift - m.dx1;
                while x < g.nx as i64 {
                    for (ei, &(ri, ex, ey)) in m.elems.iter().enumerate() {
                        cands.push((x + ex, y + ey, ei * 1_000_000 + ri));
                    }
                    x += m.dx1;
                }
            }
            cands.sort_by_key(|&(x, y, _)| (x, y));
            let mut maxx = 0i64;
            for (x, y, code) in cands {
                if out.len() >= count { break; }
                let ri = code % 1_000_000;
                let r = &rs[ri];
                let Some((xlo, xhi)) = g.x_range(r, inst.l) else { continue };
                let Some((ylo, yhi)) = g.y_range(r, inst.w) else { continue };
                if x < xlo || x > xhi || y < ylo || y > yhi { continue; }
                if g.fits(r, x, y) {
                    g.place(r, x, y);
                    out.push(blf::pose(inst, &g, r, m.ty, x, y));
                    maxx = maxx.max(x + r.cw as i64);
                }
            }
            if out.len() >= count && best.as_ref().map(|b| maxx < b.0).unwrap_or(true) {
                best = Some((maxx, g, out));
            }
        }
    }
    let (_, g, out) = best?;
    *grid = g;
    Some(out)
}

/// Lattice blocks for the biggest types (covering `frac` of the set area), BLF for the rest.
#[allow(clippy::too_many_arguments)]
pub fn run(inst: &Instance, prep: &Prepared, motifs: &[Vec<Motif>], n_t: usize, frac: f64, motif_choice: usize, abort_below: usize, deadline: Instant) -> Vec<Placement> {
    let mut grid = Grid::for_inst(inst, prep.r, prep.h);
    let mut types: Vec<usize> = (0..inst.pieces.len()).collect();
    let tot = |t: usize| inst.pieces[t].area * inst.pieces[t].qty as f64;
    types.sort_by(|&a, &b| tot(b).partial_cmp(&tot(a)).unwrap());
    let total: f64 = types.iter().map(|&t| tot(t)).sum();
    let mut acc = 0.0;
    let mut placed: Vec<Placement> = Vec::new();
    let mut rest: Vec<usize> = Vec::new();
    for &t in &types {
        let use_lattice = acc < frac * total && !motifs[t].is_empty();
        acc += tot(t);
        if !use_lattice { rest.push(t); continue; }
        let m = &motifs[t][motif_choice.min(motifs[t].len() - 1)];
        let need = n_t * inst.pieces[t].qty;
        match place_block(inst, prep, &mut grid, m, need) {
            Some(p) => placed.extend(p),
            None => return placed, // type cannot reach n_t copies
        }
        if Instant::now() > deadline { return placed; }
    }
    let order: Vec<usize> = rest.iter().flat_map(|&t| std::iter::repeat_n(t, n_t * inst.pieces[t].qty)).collect();
    let bp = BlfParams { y_step: 1, score: blf::Score::RightEdge, compact: true };
    let more = blf::run_on(inst, prep, &mut grid, &placed, &order, &bp, abort_below, deadline);
    placed.extend(more);
    crate::solver::augment(inst, prep, &mut grid, &mut placed, &|t| inst.pieces[t].area, &bp, deadline);
    placed
}
