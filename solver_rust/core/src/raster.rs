//! Conservative raster occupancy for fast placement search.
//!
//! Each placed piece marks every grid cell that intersects its polygon inflated by r = (g + margin)/2.
//! If two pieces' marked cell sets are disjoint then their distance is ≥ 2r: the midpoint of a
//! closest pair (distance < 2r) would lie in a cell intersecting both inflations.
//! Result is always re-verified exactly (verify.rs + Node checker) before output.
use crate::geom::{self, Pt};
use crate::io::PieceType;

pub struct Grid {
    pub h: f64,
    pub pad: i64,
    pub nx: usize,
    pub ny: usize,
    wpr: usize,
    bits: Vec<u64>,
    /// leftmost free column per row (lazy lower bound)
    first_free: Vec<usize>,
}

#[derive(Clone)]
pub struct PieceRaster {
    pub rot: f64,
    /// local offset added to rotated-about-centroid coords
    pub off: Pt,
    pub cw: usize,
    pub ch: usize,
    /// per row: list of [a, b] inclusive column intervals
    pub rows: Vec<Vec<(u32, u32)>>,
    /// per row: first interval start (for first_free bound), u32::MAX if empty
    pub row_min: Vec<u32>,
    /// a few non-empty rows (k, row_min[k]) used for a cheap lower bound on X before the full check
    pub probe: Vec<(u32, u32)>,
    /// polygon bbox in local (offset) coords
    pub bx0: f64,
    pub by0: f64,
    pub bx1: f64,
    pub by1: f64,
    pub cells: usize,
}

fn point_square_d2(p: Pt, x0: f64, y0: f64, x1: f64, y1: f64) -> f64 {
    let dx = (x0 - p[0]).max(0.0).max(p[0] - x1);
    let dy = (y0 - p[1]).max(0.0).max(p[1] - y1);
    dx * dx + dy * dy
}

fn seg_square_d2(a: Pt, b: Pt, x0: f64, y0: f64, x1: f64, y1: f64) -> f64 {
    // intersects?
    let inside = |p: Pt| p[0] >= x0 && p[0] <= x1 && p[1] >= y0 && p[1] <= y1;
    if inside(a) || inside(b) { return 0.0; }
    let c = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]];
    for k in 0..4 {
        if geom::segs_intersect(a, b, c[k], c[(k + 1) % 4]) { return 0.0; }
    }
    let mut d = point_square_d2(a, x0, y0, x1, y1).min(point_square_d2(b, x0, y0, x1, y1));
    for q in c {
        d = d.min(geom::seg_dist2(q[0], q[1], a[0], a[1], b[0], b[1]));
    }
    d
}

impl PieceRaster {
    /// Rasterise piece type at rotation `rot` with inflation `r` on cell size `h`.
    pub fn new(p: &PieceType, rot: f64, r: f64, h: f64) -> PieceRaster {
        let rm = r + 1e-9;
        if let Some(rc) = p.circle {
            let off = [rc + r, rc + r];
            let cw = ((2.0 * (rc + r)) / h).ceil() as usize + 1;
            let ch = cw;
            let mut rows = vec![Vec::new(); ch];
            let c = off;
            let lim = (rc + rm) * (rc + rm);
            for j in 0..ch {
                let (y0, y1) = (j as f64 * h, (j + 1) as f64 * h);
                let mut a: Option<u32> = None;
                let mut b = 0u32;
                for i in 0..cw {
                    let (x0, x1) = (i as f64 * h, (i + 1) as f64 * h);
                    if point_square_d2(c, x0, y0, x1, y1) <= lim {
                        if a.is_none() { a = Some(i as u32); }
                        b = i as u32;
                    }
                }
                if let Some(a) = a { rows[j].push((a, b)); }
            }
            return Self::finish(rot, off, cw, ch, rows, [r, r, r + 2.0 * rc, r + 2.0 * rc]);
        }
        let u = geom::rotate_about(&p.verts, p.centroid, rot);
        Self::from_polys(rot, &[u], r, h)
    }

    /// Rasterise a union of polygons given in a common frame (already rotated); `off` maps the frame
    /// origin to the raster's local coordinates. Every cell within r of any polygon (or inside it) is marked.
    pub fn from_polys(rot: f64, polys: &[Vec<Pt>], r: f64, h: f64) -> PieceRaster {
        let rm = r + 1e-9;
        let all: Vec<Pt> = polys.iter().flatten().copied().collect();
        let bb = geom::BBox::of(&all);
        let off = [r - bb.min_x, r - bb.min_y];
        let cw = ((bb.width() + 2.0 * r) / h).ceil() as usize + 1;
        let ch = ((bb.height() + 2.0 * r) / h).ceil() as usize + 1;
        let mut mark = vec![false; cw * ch];
        for poly in polys {
        let v: Vec<Pt> = poly.iter().map(|q| [q[0] + off[0], q[1] + off[1]]).collect();
        // interior: cell centres inside polygon (scanline at row centre)
        let n = v.len();
        for j in 0..ch {
            let yc = (j as f64 + 0.5) * h;
            let mut xs: Vec<f64> = Vec::new();
            for k in 0..n {
                let a = v[k];
                let b = v[(k + 1) % n];
                if (a[1] > yc) != (b[1] > yc) {
                    xs.push(a[0] + (yc - a[1]) * (b[0] - a[0]) / (b[1] - a[1]));
                }
            }
            xs.sort_by(|a, b| a.partial_cmp(b).unwrap());
            for pair in xs.chunks(2) {
                if pair.len() < 2 { break; }
                // cells whose centre x in [pair0, pair1]
                let i0 = ((pair[0] / h) - 0.5).ceil().max(0.0) as usize;
                let i1f = (pair[1] / h) - 0.5;
                if i1f < 0.0 { continue; }
                let i1 = (i1f.floor() as usize).min(cw - 1);
                for i in i0..=i1 { mark[j * cw + i] = true; }
            }
        }
        // boundary band: cells within rm of an edge
        let lim = rm * rm;
        for k in 0..n {
            let a = v[k];
            let b = v[(k + 1) % n];
            let j0 = (((a[1].min(b[1]) - rm) / h).floor().max(0.0)) as usize;
            let j1 = ((((a[1].max(b[1]) + rm) / h).floor()) as usize).min(ch - 1);
            for j in j0..=j1 {
                // x-extent of the part of the edge inside the row's band [y0 - rm, y1 + rm]: a cell within rm
                // of the edge has its nearest edge point there, so only cells near that span are tested
                // (a long diagonal edge no longer scans its whole bounding box)
                let (ylo, yhi) = (j as f64 * h - rm, (j + 1) as f64 * h + rm);
                let (xa, xb) = if (b[1] - a[1]).abs() < 1e-12 { (a[0].min(b[0]), a[0].max(b[0])) } else {
                    let (t0, t1) = ((ylo - a[1]) / (b[1] - a[1]), (yhi - a[1]) / (b[1] - a[1]));
                    let (tl, th) = (t0.min(t1).max(0.0), t0.max(t1).min(1.0));
                    if tl > th { continue; }
                    let (x0, x1) = (a[0] + tl * (b[0] - a[0]), a[0] + th * (b[0] - a[0]));
                    (x0.min(x1), x0.max(x1))
                };
                let i0 = (((xa - rm) / h).floor().max(0.0)) as usize;
                let i1 = ((((xb + rm) / h).floor()) as usize).min(cw - 1);
                for i in i0..=i1 {
                    let idx = j * cw + i;
                    if mark[idx] { continue; }
                    let (x0, y0) = (i as f64 * h, j as f64 * h);
                    if seg_square_d2(a, b, x0, y0, x0 + h, y0 + h) <= lim { mark[idx] = true; }
                }
            }
        }
        }
        let mut rows = vec![Vec::new(); ch];
        for j in 0..ch {
            let mut i = 0;
            while i < cw {
                if mark[j * cw + i] {
                    let s = i;
                    while i + 1 < cw && mark[j * cw + i + 1] { i += 1; }
                    rows[j].push((s as u32, i as u32));
                }
                i += 1;
            }
        }
        Self::finish(rot, off, cw, ch, rows, [r, r, r + bb.width(), r + bb.height()])
    }

    pub fn finish(rot: f64, off: Pt, cw: usize, ch: usize, rows: Vec<Vec<(u32, u32)>>, b: [f64; 4]) -> PieceRaster {
        let row_min = rows.iter().map(|r| r.first().map(|x| x.0).unwrap_or(u32::MAX)).collect();
        let cells = rows.iter().flatten().map(|(a, b)| (b - a + 1) as usize).sum();
        let ne: Vec<usize> = (0..rows.len()).filter(|&k| !rows[k].is_empty()).collect();
        let mut probe: Vec<(u32, u32)> = Vec::new();
        if !ne.is_empty() {
            let m = 8.min(ne.len());
            for i in 0..m { let k = ne[i * (ne.len() - 1) / (m.max(2) - 1).max(1)]; probe.push((k as u32, rows[k][0].0)); }
            probe.sort_unstable();
            probe.dedup();
        }
        PieceRaster { rot, off, cw, ch, rows, row_min, probe, bx0: b[0], by0: b[1], bx1: b[2], by1: b[3], cells }
    }
}

/// Union of several rasters at cell offsets (dx, dy) ≥ 0 — used as a lattice motif.
pub fn union_raster(parts: &[(&PieceRaster, i64, i64)]) -> PieceRaster {
    let cw = parts.iter().map(|(p, dx, _)| *dx as usize + p.cw).max().unwrap();
    let ch = parts.iter().map(|(p, _, dy)| *dy as usize + p.ch).max().unwrap();
    let mut mark = vec![false; cw * ch];
    for (p, dx, dy) in parts {
        for (k, iv) in p.rows.iter().enumerate() {
            for &(a, b) in iv {
                for c in a..=b { mark[(k + *dy as usize) * cw + c as usize + *dx as usize] = true; }
            }
        }
    }
    let mut rows = vec![Vec::new(); ch];
    for j in 0..ch {
        let mut i = 0;
        while i < cw {
            if mark[j * cw + i] {
                let s0 = i;
                while i + 1 < cw && mark[j * cw + i + 1] { i += 1; }
                rows[j].push((s0 as u32, i as u32));
            }
            i += 1;
        }
    }
    PieceRaster::finish(0.0, [0.0, 0.0], cw, ch, rows, [0.0, 0.0, 0.0, 0.0])
}

impl Grid {
    pub fn new(l: f64, w: f64, r: f64, h: f64) -> Grid {
        let pad = (r / h).ceil() as i64 + 1;
        let nx = (l / h).ceil() as usize + 2 * pad as usize + 2;
        let ny = (w / h).ceil() as usize + 2 * pad as usize + 2;
        let wpr = nx / 64 + 2;
        Grid { h, pad, nx, ny, wpr, bits: vec![0; wpr * ny], first_free: vec![0; ny] }
    }

    /// Sheet grid for an instance, with obstacle cells (Phase 7) already occupied. Obstacles are
    /// rasterised with inflation r + 1.5 h and snapped down to the cell lattice, so the snapped raster
    /// covers the true obstacle inflated by r: a piece whose cells avoid them keeps ≥ 2r from it.
    pub fn for_inst(inst: &crate::io::Instance, r: f64, h: f64) -> Grid {
        let mut g = Grid::new(inst.l, inst.w, r, h);
        for o in &inst.ext.obstacles {
            let c = geom::area_centroid(o);
            let pt = crate::io::PieceType { id: String::new(), qty: 1, verts: o.clone(), circle: None, centroid: c, radius: geom::max_radius(o, c),
                area: geom::area(o), perimeter: geom::perimeter(o), allowed_rot: None };
            let pr = PieceRaster::new(&pt, 0.0, r + 1.5 * h, h);
            // world = local + cell_origin(X, Y); local = (v − c) + off  ⇒  cell_origin = c − off
            let gx = ((c[0] - pr.off[0]) / h).floor() as i64 + g.pad;
            let gy = ((c[1] - pr.off[1]) / h).floor() as i64 + g.pad;
            for (k, iv) in pr.rows.iter().enumerate() {
                let yy = gy + k as i64;
                if yy < 0 || yy >= g.ny as i64 { continue; }
                for &(a, b) in iv {
                    let x0 = (gx + a as i64).max(0);
                    let x1 = (gx + b as i64).min(g.nx as i64 - 1);
                    if x0 <= x1 { g.set_range(yy as usize, x0 as usize, x1 as usize); }
                }
                let mut f = g.first_free[yy as usize];
                while f < g.nx && g.is_set(yy as usize, f) { f += 1; }
                g.first_free[yy as usize] = f;
            }
        }
        g
    }

    /// World origin (lower-left) of grid cell (X, Y).
    #[inline]
    pub fn cell_origin(&self, x: i64, y: i64) -> Pt { [(x - self.pad) as f64 * self.h, (y - self.pad) as f64 * self.h] }

    /// Feasible range of X (inclusive) so that the polygon bbox stays within [0, L] (exact float check).
    pub fn x_range(&self, pr: &PieceRaster, l: f64) -> Option<(i64, i64)> { self.range(pr.bx0, pr.bx1, l, pr.cw, self.nx) }
    pub fn y_range(&self, pr: &PieceRaster, w: f64) -> Option<(i64, i64)> { self.range(pr.by0, pr.by1, w, pr.ch, self.ny) }

    fn range(&self, b0: f64, b1: f64, lim: f64, cells: usize, n: usize) -> Option<(i64, i64)> {
        // world min = (X - pad) h + b0 >= 0 ; world max = (X - pad) h + b1 <= lim
        let h = self.h;
        let mut lo = (((-b0) / h).ceil() as i64) + self.pad;
        while ((lo - self.pad) as f64) * h + b0 < 0.0 { lo += 1; }
        let mut hi = (((lim - b1) / h).floor() as i64) + self.pad;
        while ((hi - self.pad) as f64) * h + b1 > lim { hi -= 1; }
        let lo = lo.max(0);
        let hi = hi.min(n as i64 - cells as i64);
        if hi < lo { None } else { Some((lo, hi)) }
    }

    #[inline]
    fn row(&self, y: usize) -> &[u64] { &self.bits[y * self.wpr..(y + 1) * self.wpr] }

    /// last set bit in [a, b] of row y
    #[inline]
    fn last_set(&self, y: usize, a: usize, b: usize) -> Option<usize> {
        let row = self.row(y);
        let (wa, wb) = (a >> 6, b >> 6);
        let mut w = wb;
        loop {
            let mut word = row[w];
            if w == wb {
                let sh = 63 - (b & 63);
                word = (word << sh) >> sh;
            }
            if w == wa { word &= !0u64 << (a & 63); }
            if word != 0 { return Some(w * 64 + 63 - word.leading_zeros() as usize); }
            if w == wa { return None; }
            w -= 1;
        }
    }

    fn set_range(&mut self, y: usize, a: usize, b: usize) {
        let base = y * self.wpr;
        for c in a..=b {
            self.bits[base + (c >> 6)] |= 1u64 << (c & 63);
        }
    }

    fn is_set(&self, y: usize, c: usize) -> bool { self.bits[y * self.wpr + (c >> 6)] >> (c & 63) & 1 == 1 }

    /// Occupied, or outside the sheet [0, l] × [0, w] (a wall).
    fn occ(&self, x: i64, y: i64, l: f64, w: f64) -> bool {
        if x < 0 || y < 0 || x >= self.nx as i64 || y >= self.ny as i64 { return true; }
        let o = self.cell_origin(x, y);
        if o[0] + self.h <= 0.0 || o[1] + self.h <= 0.0 || o[0] >= l || o[1] >= w { return true; }
        self.is_set(y as usize, x as usize)
    }

    /// Number of cells next to the piece at (x, y) that are occupied or outside the sheet: left/right of
    /// every row interval, and below the first / above the last row.
    pub fn contact(&self, pr: &PieceRaster, x: i64, y: i64, l: f64, w: f64) -> u32 {
        let mut c = 0;
        let last = pr.rows.len().saturating_sub(1);
        for (k, iv) in pr.rows.iter().enumerate() {
            let yy = y + k as i64;
            for &(a, b) in iv {
                let (xa, xb) = (x + a as i64, x + b as i64);
                c += self.occ(xa - 1, yy, l, w) as u32 + self.occ(xb + 1, yy, l, w) as u32;
                if k == 0 { for xx in xa..=xb { c += self.occ(xx, yy - 1, l, w) as u32; } }
                if k == last { for xx in xa..=xb { c += self.occ(xx, yy + 1, l, w) as u32; } }
            }
        }
        c
    }

    pub fn fits(&self, pr: &PieceRaster, x: i64, y: i64) -> bool {
        for (k, iv) in pr.rows.iter().enumerate() {
            for &(a, b) in iv {
                if self.last_set(y as usize + k, x as usize + a as usize, x as usize + b as usize).is_some() { return false; }
            }
        }
        true
    }

    /// Smallest X in [x_from, x_to] such that piece fits at (X, y). Safe jumps only.
    pub fn find_x(&self, pr: &PieceRaster, y: i64, x_from: i64, x_to: i64) -> Option<i64> {
        let mut x = x_from;
        // cheap bound from a few rows first: most (y, raster) pairs are rejected here
        for &(k, m) in &pr.probe {
            let ff = self.first_free[y as usize + k as usize] as i64 - m as i64;
            if ff > x { x = ff; }
        }
        if x > x_to { return None; }
        // lower bound from first_free per row
        for (k, &m) in pr.row_min.iter().enumerate() {
            if m == u32::MAX { continue; }
            let ff = self.first_free[y as usize + k] as i64 - m as i64;
            if ff > x { x = ff; }
        }
        if x > x_to { return None; }
        let nrows = pr.rows.len();
        let mut ok_count = 0;
        let mut k = 0;
        while ok_count < nrows {
            let mut jumped = false;
            for &(a, b) in &pr.rows[k] {
                if let Some(p) = self.last_set(y as usize + k, (x + a as i64) as usize, (x + b as i64) as usize) {
                    x = p as i64 - a as i64 + 1;
                    jumped = true;
                    break;
                }
            }
            if jumped {
                if x > x_to { return None; }
                ok_count = 0; // re-check row k (and all others) at the new x
                continue;
            }
            ok_count += 1;
            k = (k + 1) % nrows;
        }
        Some(x)
    }

    pub fn place(&mut self, pr: &PieceRaster, x: i64, y: i64) {
        for (k, iv) in pr.rows.iter().enumerate() {
            let yy = y as usize + k;
            for &(a, b) in iv {
                self.set_range(yy, x as usize + a as usize, x as usize + b as usize);
            }
            let mut f = self.first_free[yy];
            while f < self.nx && self.is_set(yy, f) { f += 1; }
            self.first_free[yy] = f;
        }
    }

    /// Number of occupied cells under the piece at (x, y) (overlap measure, union occupancy).
    pub fn overlap(&self, pr: &PieceRaster, x: i64, y: i64) -> u32 {
        let mut tot = 0u32;
        for (k, iv) in pr.rows.iter().enumerate() {
            let row = self.row(y as usize + k);
            for &(a, b) in iv {
                let (a, b) = (x as usize + a as usize, x as usize + b as usize);
                let (wa, wb) = (a >> 6, b >> 6);
                for w in wa..=wb {
                    let mut word = row[w];
                    if w == wb { let sh = 63 - (b & 63); word = (word << sh) >> sh; }
                    if w == wa { word &= !0u64 << (a & 63); }
                    tot += word.count_ones();
                }
            }
        }
        tot
    }

    /// Counted placement (supports removal). `counts` must have nx*ny entries.
    pub fn add_counted(&mut self, counts: &mut [u16], pr: &PieceRaster, x: i64, y: i64) {
        for (k, iv) in pr.rows.iter().enumerate() {
            let yy = y as usize + k;
            for &(a, b) in iv {
                for c in x as usize + a as usize..=x as usize + b as usize {
                    let i = yy * self.nx + c;
                    counts[i] += 1;
                    if counts[i] == 1 { self.bits[yy * self.wpr + (c >> 6)] |= 1u64 << (c & 63); }
                }
            }
            let mut f = self.first_free[yy];
            while f < self.nx && self.is_set(yy, f) { f += 1; }
            self.first_free[yy] = f;
        }
    }

    pub fn remove_counted(&mut self, counts: &mut [u16], pr: &PieceRaster, x: i64, y: i64) {
        for (k, iv) in pr.rows.iter().enumerate() {
            let yy = y as usize + k;
            for &(a, b) in iv {
                for c in x as usize + a as usize..=x as usize + b as usize {
                    let i = yy * self.nx + c;
                    counts[i] -= 1;
                    if counts[i] == 0 {
                        self.bits[yy * self.wpr + (c >> 6)] &= !(1u64 << (c & 63));
                        if c < self.first_free[yy] { self.first_free[yy] = c; }
                    }
                }
            }
        }
    }

    /// Clears are only supported through the counted API; clone the grid for snapshots.
    pub fn clone_grid(&self) -> Grid {
        Grid { h: self.h, pad: self.pad, nx: self.nx, ny: self.ny, wpr: self.wpr, bits: self.bits.clone(), first_free: self.first_free.clone() }
    }
}
