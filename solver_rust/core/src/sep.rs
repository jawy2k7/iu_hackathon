//! Strip-compression separator ("n → n+1" by overlap minimisation in continuous coordinates).
//!
//! Ideas taken from the paper only (Gardeyn & Wauters, "An open-source heuristic to reboot 2D nesting research",
//! arXiv:2509.13329, the `sparrow` heuristic); no code or crate of jagua-rs/sparrow is used (MPL-2.0 is outside
//! this project's licence rule). Written from scratch for this repo:
//! * start from a feasible layout of n sets on the sheet, put the pieces of set n+1 to the right of it (the strip
//!   becomes longer than L), then shrink the strip length step by step back to L;
//! * after each shrink the pieces right of a random cut move left, which creates overlaps; the separator removes
//!   them by moving one colliding piece at a time to the sampled pose (global + local samples, then a
//!   coordinate-descent refinement) with the smallest *weighted* overlap;
//! * overlap proxy between two colliding pieces = penetration of their inscribed "pole" circles (greedy poles of
//!   inaccessibility) plus a floor, so every exact collision costs something;
//! * guided local search: the weight of a pair grows every iteration it still collides, so persistent conflicts
//!   get resolved by moving other pieces out of the way.
//!
//! Collisions are decided exactly (polygon distance ≥ g + 1e-4 mm, the internal safety gap); the final layout is
//! still validated by `solver::make_valid` and the Node checker.
use crate::blf;
use crate::geom::{self, BBox, Pt};
use crate::io::{Instance, Placement};
use std::collections::HashMap;
use std::time::Instant;

struct Rng(u64);
impl Rng {
    fn f(&mut self) -> f64 { self.0 ^= self.0 << 13; self.0 ^= self.0 >> 7; self.0 ^= self.0 << 17; (self.0 >> 11) as f64 / (1u64 << 53) as f64 }
    fn below(&mut self, n: usize) -> usize { ((self.f() * n as f64) as usize).min(n.saturating_sub(1)) }
    fn normal(&mut self) -> f64 { let (a, b) = (self.f().max(1e-12), self.f()); (-2.0 * a.ln()).sqrt() * (std::f64::consts::TAU * b).cos() }
}

/// One rotation of a piece type: vertices relative to the centroid, their bbox and inscribed poles.
#[derive(Clone)]
pub struct Form {
    pub rot: f64,
    pub u: Vec<Pt>,
    pub bb: BBox,
    pub poles: Vec<(Pt, f64)>,
    pub circle: Option<f64>,
}

/// Greedy poles of inaccessibility: repeatedly the largest circle inside the polygon and outside the previous
/// poles (sampled on a grid of ~1/30 of √area), until `max` poles or the next radius is tiny.
pub fn poles(v: &[Pt], max: usize) -> Vec<(Pt, f64)> {
    let bb = BBox::of(v);
    let a = geom::area(v);
    let s = (a.sqrt() / 30.0).max(1e-6);
    let mut pts: Vec<(Pt, f64)> = Vec::new();
    let mut y = bb.min_y + 0.5 * s;
    while y < bb.max_y {
        let mut x = bb.min_x + 0.5 * s;
        while x < bb.max_x {
            let p = [x, y];
            if geom::point_in_poly(p, v) {
                let mut d = f64::INFINITY;
                for i in 0..v.len() {
                    let (q, r) = (v[i], v[(i + 1) % v.len()]);
                    d = d.min(geom::seg_dist2(p[0], p[1], q[0], q[1], r[0], r[1]));
                }
                pts.push((p, d.sqrt()));
            }
            x += s;
        }
        y += s;
    }
    let mut out: Vec<(Pt, f64)> = Vec::new();
    let mut avail: Vec<f64> = pts.iter().map(|p| p.1).collect();
    let rmax = avail.iter().cloned().fold(0.0, f64::max);
    while out.len() < max {
        let Some((k, &r)) = avail.iter().enumerate().max_by(|a, b| a.1.partial_cmp(b.1).unwrap()) else { break };
        if r <= 0.0 || (out.len() > 0 && r < 0.12 * rmax) { break; }
        let c = pts[k].0;
        out.push((c, r));
        for (i, p) in pts.iter().enumerate() { avail[i] = avail[i].min(geom::dist(p.0, c) - r); }
    }
    if out.is_empty() { out.push((geom::area_centroid(v), 0.0)); }
    out
}

impl Form {
    pub fn new(inst: &Instance, ty: usize, rot: f64, base_poles: &[(Pt, f64)]) -> Form {
        let p = &inst.pieces[ty];
        if let Some(rc) = p.circle {
            return Form { rot: 0.0, u: vec![], bb: BBox { min_x: -rc, min_y: -rc, max_x: rc, max_y: rc }, poles: vec![([0.0, 0.0], rc)], circle: Some(rc) };
        }
        let u = geom::rotate_about(&p.verts, p.centroid, rot);
        let bb = BBox::of(&u);
        let a = rot.to_radians();
        let (c, s) = (a.cos(), a.sin());
        let poles = base_poles.iter().map(|&(q, r)| ([q[0] * c - q[1] * s, q[0] * s + q[1] * c], r)).collect();
        Form { rot, u, bb, poles, circle: None }
    }
}

/// Geometric clearance test (no web "parallel edge" shortcut): every edge pair at distance ≥ d and no containment.
/// The web's false positives for exactly parallel edges are repaired later by `solver::make_valid`.
pub fn true_gap_ok(a: &[Pt], b: &[Pt], d: f64) -> bool {
    let d2 = d * d;
    let (n, m) = (a.len(), b.len());
    for i in 0..n {
        let (p, q) = (a[i], a[(i + 1) % n]);
        let (ex0, ex1, ey0, ey1) = (p[0].min(q[0]) - d, p[0].max(q[0]) + d, p[1].min(q[1]) - d, p[1].max(q[1]) + d);
        for j in 0..m {
            let (r, s) = (b[j], b[(j + 1) % m]);
            if r[0].max(s[0]) < ex0 || r[0].min(s[0]) > ex1 || r[1].max(s[1]) < ey0 || r[1].min(s[1]) > ey1 { continue; }
            let o = |a: Pt, b: Pt, c: Pt| (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
            let (o1, o2, o3, o4) = (o(p, q, r), o(p, q, s), o(r, s, p), o(r, s, q));
            if ((o1 > 0.0 && o2 < 0.0) || (o1 < 0.0 && o2 > 0.0)) && ((o3 > 0.0 && o4 < 0.0) || (o3 < 0.0 && o4 > 0.0)) { return false; }
            if geom::seg_dist2(p[0], p[1], r[0], r[1], s[0], s[1]) < d2 || geom::seg_dist2(q[0], q[1], r[0], r[1], s[0], s[1]) < d2
                || geom::seg_dist2(r[0], r[1], p[0], p[1], q[0], q[1]) < d2 || geom::seg_dist2(s[0], s[1], p[0], p[1], q[0], q[1]) < d2 { return false; }
        }
    }
    !(geom::point_in_poly(a[0], b) || geom::point_in_poly(b[0], a))
}

pub struct Snapshot(Vec<It>);

#[derive(Clone, Copy)]
struct It { ty: usize, fi: usize, c: Pt }

/// Uniform bucket grid over item bboxes (inflated by the gap) for neighbour queries.
struct Hash { cell: f64, nx: usize, ny: usize, b: Vec<Vec<u32>> }
impl Hash {
    fn new(l: f64, w: f64, cell: f64) -> Hash {
        let nx = (l / cell).ceil() as usize + 2;
        let ny = (w / cell).ceil() as usize + 2;
        Hash { cell, nx, ny, b: vec![Vec::new(); nx * ny] }
    }
    fn span(&self, bb: &BBox) -> (usize, usize, usize, usize) {
        let f = |v: f64, n: usize| ((v / self.cell).floor().max(0.0) as usize).min(n - 1);
        (f(bb.min_x, self.nx), f(bb.max_x, self.nx), f(bb.min_y, self.ny), f(bb.max_y, self.ny))
    }
    fn insert(&mut self, i: u32, bb: &BBox) {
        let (x0, x1, y0, y1) = self.span(bb);
        for y in y0..=y1 { for x in x0..=x1 { self.b[y * self.nx + x].push(i); } }
    }
    fn remove(&mut self, i: u32, bb: &BBox) {
        let (x0, x1, y0, y1) = self.span(bb);
        for y in y0..=y1 { for x in x0..=x1 { let v = &mut self.b[y * self.nx + x]; if let Some(k) = v.iter().position(|&j| j == i) { v.swap_remove(k); } } }
    }
    fn query(&self, bb: &BBox, out: &mut Vec<u32>) {
        out.clear();
        let (x0, x1, y0, y1) = self.span(bb);
        for y in y0..=y1 { for x in x0..=x1 { out.extend_from_slice(&self.b[y * self.nx + x]); } }
        out.sort_unstable();
        out.dedup();
    }
}

pub struct Sep<'a> {
    inst: &'a Instance,
    /// required clearance (g + internal margin)
    d: f64,
    /// current strip length
    pub l: f64,
    forms: Vec<Vec<Form>>,
    items: Vec<It>,
    hash: Hash,
    w: HashMap<(u32, u32), f64>,
    rng: Rng,
    nb: Vec<u32>,
    pub evals: u64,
}

fn wbb(f: &Form, c: Pt) -> BBox { BBox { min_x: f.bb.min_x + c[0], min_y: f.bb.min_y + c[1], max_x: f.bb.max_x + c[0], max_y: f.bb.max_y + c[1] } }

impl<'a> Sep<'a> {
    /// Build from placements (any rotations; each gets its own form if not among the candidates).
    pub fn new(inst: &'a Instance, pl: &[Placement], l: f64, seed: u64) -> Sep<'a> {
        let base_poles: Vec<Vec<(Pt, f64)>> = inst.pieces.iter().map(|p| if p.circle.is_some() { vec![] } else {
            let u = geom::rotate_about(&p.verts, p.centroid, 0.0);
            poles(&u, 12)
        }).collect();
        let mut forms: Vec<Vec<Form>> = (0..inst.pieces.len()).map(|t| {
            blf::candidate_rotations(inst, t, true, 0).into_iter().map(|a| Form::new(inst, t, a, &base_poles[t])).collect()
        }).collect();
        let mut items = Vec::with_capacity(pl.len());
        for p in pl {
            let t = &inst.pieces[p.ty];
            let fi = if t.circle.is_some() { 0 } else {
                match forms[p.ty].iter().position(|f| (f.rot - p.rot).abs() < 1e-12) {
                    Some(k) => k,
                    None => { forms[p.ty].push(Form::new(inst, p.ty, p.rot, &base_poles[p.ty])); forms[p.ty].len() - 1 }
                }
            };
            let rad = t.circle.unwrap_or(t.radius);
            items.push(It { ty: p.ty, fi, c: [p.x + rad, p.y + rad] });
        }
        let diam: f64 = inst.pieces.iter().map(|p| 2.0 * p.circle.unwrap_or(p.radius)).fold(0.0, f64::max);
        let mean: f64 = inst.pieces.iter().map(|p| 2.0 * p.circle.unwrap_or(p.radius) * p.qty as f64).sum::<f64>() / inst.pieces_per_set().max(1) as f64;
        let cell = mean.max(diam / 4.0).max(1.0);
        let lmax = items.iter().map(|it| wbb(&forms[it.ty][it.fi], it.c).max_x).fold(l, f64::max);
        let mut s = Sep { inst, d: inst.g + 1e-4, l, forms, items, hash: Hash::new(lmax * 1.05 + 10.0, inst.w + 10.0, cell), w: HashMap::new(), rng: Rng(seed | 1), nb: Vec::new(), evals: 0 };
        for i in 0..s.items.len() { let bb = s.ibb(i); s.hash.insert(i as u32, &bb); }
        s
    }

    fn ibb(&self, i: usize) -> BBox { let it = self.items[i]; wbb(&self.forms[it.ty][it.fi], it.c) }

    pub fn placements(&self) -> Vec<Placement> {
        self.items.iter().map(|it| {
            let t = &self.inst.pieces[it.ty];
            let rad = t.circle.unwrap_or(t.radius);
            Placement { ty: it.ty, set_id: 0, rot: if t.circle.is_some() { 0.0 } else { self.forms[it.ty][it.fi].rot }, x: it.c[0] - rad, y: it.c[1] - rad }
        }).collect()
    }

    /// Exact clearance test between form `fa` at `ca` and form `fb` at `cb` (true = at least d apart).
    fn clear(&self, fa: &Form, ca: Pt, fb: &Form, cb: Pt) -> bool {
        let (ba, bb) = (wbb(fa, ca), wbb(fb, cb));
        if ba.separated(&bb, self.d) { return true; }
        match (fa.circle, fb.circle) {
            (Some(ra), Some(rb)) => geom::dist(ca, cb) >= ra + rb + self.d,
            (Some(ra), None) => { let v: Vec<Pt> = fb.u.iter().map(|q| [q[0] + cb[0], q[1] + cb[1]]).collect(); geom::point_poly_dist(ca, &v) >= ra + self.d }
            (None, Some(rb)) => { let v: Vec<Pt> = fa.u.iter().map(|q| [q[0] + ca[0], q[1] + ca[1]]).collect(); geom::point_poly_dist(cb, &v) >= rb + self.d }
            (None, None) => {
                let va: Vec<Pt> = fa.u.iter().map(|q| [q[0] + ca[0], q[1] + ca[1]]).collect();
                let vb: Vec<Pt> = fb.u.iter().map(|q| [q[0] + cb[0], q[1] + cb[1]]).collect();
                true_gap_ok(&va, &vb, self.d)
            }
        }
    }

    /// Overlap proxy of two colliding forms (mm²): pole-circle penetration, plus the depth of every vertex of one
    /// polygon that lies inside the other (catches thin star points the poles miss), plus a floor.
    fn proxy(&self, fa: &Form, ca: Pt, fb: &Form, cb: Pt) -> f64 {
        let mut s = 0.0;
        for &(pa, ra) in &fa.poles {
            let a = [pa[0] + ca[0], pa[1] + ca[1]];
            for &(pb, rb) in &fb.poles {
                let pd = ra + rb + self.d - geom::dist(a, [pb[0] + cb[0], pb[1] + cb[1]]);
                if pd > 0.0 { s += pd * ra.min(rb); }
            }
        }
        let r0 = fa.poles[0].1.min(fb.poles[0].1).max(0.5);
        if fa.circle.is_none() && fb.circle.is_none() {
            let bb = wbb(fb, cb);
            let vb: Vec<Pt> = fb.u.iter().map(|q| [q[0] + cb[0], q[1] + cb[1]]).collect();
            let va: Vec<Pt> = fa.u.iter().map(|q| [q[0] + ca[0], q[1] + ca[1]]).collect();
            let ba = wbb(fa, ca);
            let depth = |p: Pt, poly: &[Pt]| -> f64 {
                let mut d2 = f64::INFINITY;
                for i in 0..poly.len() { let (q, r) = (poly[i], poly[(i + 1) % poly.len()]); d2 = d2.min(geom::seg_dist2(p[0], p[1], q[0], q[1], r[0], r[1])); }
                d2.sqrt()
            };
            for &p in &va {
                if p[0] >= bb.min_x && p[0] <= bb.max_x && p[1] >= bb.min_y && p[1] <= bb.max_y && geom::point_in_poly(p, &vb) { s += (depth(p, &vb) + self.d) * r0; }
            }
            for &p in &vb {
                if p[0] >= ba.min_x && p[0] <= ba.max_x && p[1] >= ba.min_y && p[1] <= ba.max_y && geom::point_in_poly(p, &va) { s += (depth(p, &va) + self.d) * r0; }
            }
        }
        s + 0.25 * r0 * r0
    }

    fn pair_w(&self, i: usize, j: usize) -> f64 { let k = if i < j { (i as u32, j as u32) } else { (j as u32, i as u32) }; *self.w.get(&k).unwrap_or(&1.0) }

    /// Weighted overlap of item i placed with form fi at c (other items as they are); stops above `cap`.
    fn eval(&mut self, i: usize, fi: usize, c: Pt, cap: f64) -> f64 {
        self.evals += 1;
        let ty = self.items[i].ty;
        let f = &self.forms[ty][fi];
        let mut bb = wbb(f, c);
        bb.min_x -= self.d; bb.min_y -= self.d; bb.max_x += self.d; bb.max_y += self.d;
        let mut nb = std::mem::take(&mut self.nb);
        self.hash.query(&bb, &mut nb);
        let mut tot = 0.0;
        for &j in &nb {
            let j = j as usize;
            if j == i { continue; }
            let o = self.items[j];
            let fo = &self.forms[o.ty][o.fi];
            if !self.clear(f, c, fo, o.c) {
                tot += self.pair_w(i, j) * self.proxy(f, c, fo, o.c);
                if tot > cap { break; }
            }
        }
        self.nb = nb;
        tot
    }

    /// Centroid range keeping the form inside [0, l] × [0, W].
    fn range(&self, f: &Form) -> Option<(f64, f64, f64, f64)> {
        let e = 1e-7;
        let (x0, x1) = (-f.bb.min_x + e, self.l - f.bb.max_x - e);
        let (y0, y1) = (-f.bb.min_y + e, self.inst.w - f.bb.max_y - e);
        if x1 < x0 || y1 < y0 { None } else { Some((x0, x1, y0, y1)) }
    }

    fn set(&mut self, i: usize, fi: usize, c: Pt) {
        let old = self.ibb(i);
        self.hash.remove(i as u32, &old);
        self.items[i].fi = fi;
        self.items[i].c = c;
        let nb = self.ibb(i);
        self.hash.insert(i as u32, &nb);
    }

    /// Colliding pairs (i < j).
    fn collisions(&mut self) -> Vec<(usize, usize)> {
        let mut out = Vec::new();
        let mut nb = std::mem::take(&mut self.nb);
        for i in 0..self.items.len() {
            let mut bb = self.ibb(i);
            bb.max_x += self.d; bb.max_y += self.d; bb.min_x -= self.d; bb.min_y -= self.d;
            self.hash.query(&bb, &mut nb);
            let it = self.items[i];
            for &j in &nb {
                let j = j as usize;
                if j <= i { continue; }
                let o = self.items[j];
                if !self.clear(&self.forms[it.ty][it.fi], it.c, &self.forms[o.ty][o.fi], o.c) { out.push((i, j)); }
            }
        }
        self.nb = nb;
        out
    }

    /// Move item i to the best sampled pose (never worse than where it is).
    fn move_item(&mut self, i: usize, n_glob: usize, n_loc: usize) {
        let it = self.items[i];
        let nf = self.forms[it.ty].len();
        let rad = { let t = &self.inst.pieces[it.ty]; t.circle.unwrap_or(t.radius) };
        let mut best = (self.eval(i, it.fi, it.c, f64::INFINITY), it.fi, it.c);
        if best.0 == 0.0 { return; }
        for k in 0..n_glob + n_loc {
            let fi = if k < n_glob || self.rng.f() < 0.2 { self.rng.below(nf) } else { it.fi };
            let Some((x0, x1, y0, y1)) = self.range(&self.forms[it.ty][fi]) else { continue };
            let c = if k < n_glob {
                [x0 + self.rng.f() * (x1 - x0), y0 + self.rng.f() * (y1 - y0)]
            } else {
                let s = 0.25 * rad;
                [(it.c[0] + s * self.rng.normal()).clamp(x0, x1), (it.c[1] + s * self.rng.normal()).clamp(y0, y1)]
            };
            let v = self.eval(i, fi, c, best.0);
            if v < best.0 { best = (v, fi, c); if v == 0.0 { break; } }
        }
        // coordinate descent refinement
        if best.0 > 0.0 {
            let Some((x0, x1, y0, y1)) = self.range(&self.forms[it.ty][best.1]) else { return };
            let mut step = 0.1 * rad;
            while step > 0.02 * self.d.max(0.5) && best.0 > 0.0 {
                let mut improved = false;
                for (dx, dy) in [(1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0)] {
                    let c = [(best.2[0] + dx * step).clamp(x0, x1), (best.2[1] + dy * step).clamp(y0, y1)];
                    let v = self.eval(i, best.1, c, best.0);
                    if v < best.0 { best = (v, best.1, c); improved = true; break; }
                }
                if !improved { step *= 0.5; }
            }
        }
        if best.1 != it.fi || best.2 != it.c { self.set(i, best.1, best.2); }
    }

    /// Remove all collisions (true), or give up (false) after `strikes` rounds of `patience` iterations without a
    /// new best total overlap (each strike restarts from the best state seen) or at the deadline.
    pub fn separate(&mut self, patience: usize, deadline: Instant) -> bool { self.separate_s(patience, 4, deadline) }

    pub fn separate_s(&mut self, patience: usize, strikes: usize, deadline: Instant) -> bool {
        let mut best_tot = f64::INFINITY;
        let mut best_state = self.snapshot();
        let mut stall = 0;
        let mut strike = 0;
        let debug = std::env::var("SEP_DEBUG").is_ok();
        loop {
            let col = self.collisions();
            if col.is_empty() { return true; }
            if Instant::now() > deadline { return false; }
            let ov: Vec<f64> = col.iter().map(|&(a, b)| { let (x, y) = (self.items[a], self.items[b]); self.proxy(&self.forms[x.ty][x.fi], x.c, &self.forms[y.ty][y.fi], y.c) }).collect();
            let tot: f64 = ov.iter().sum();
            if debug { eprintln!("    sep iter: {} collisions, overlap {:.1}, l={:.1} strike {strike}", col.len(), tot, self.l); }
            if tot < best_tot { best_tot = tot; best_state = self.snapshot(); stall = 0; } else {
                stall += 1;
                if stall > patience {
                    strike += 1;
                    if strike >= strikes { self.restore(best_state); return false; }
                    self.restore(best_state.clone());
                    for v in self.w.values_mut() { *v = v.sqrt(); }
                    stall = 0;
                    continue;
                }
            }
            // guided weights: colliding pairs grow (×1.2…2 by their share of the largest overlap), the rest decay to 1
            let colset: std::collections::HashSet<(u32, u32)> = col.iter().map(|&(a, b)| (a as u32, b as u32)).collect();
            self.w.retain(|k, v| { if !colset.contains(k) { *v = 1.0 + (*v - 1.0) * 0.95; } *v > 1.001 || colset.contains(k) });
            let omax = ov.iter().cloned().fold(1e-12, f64::max);
            for (k, &(a, b)) in col.iter().enumerate() {
                let e = self.w.entry((a as u32, b as u32)).or_insert(1.0);
                *e = (*e * (1.2 + 0.8 * ov[k] / omax)).min(1e4);
            }
            let mut movers: Vec<usize> = col.iter().flat_map(|&(a, b)| [a, b]).collect();
            movers.sort_unstable();
            movers.dedup();
            for k in (1..movers.len()).rev() { let j = self.rng.below(k + 1); movers.swap(k, j); }
            for i in movers {
                if Instant::now() > deadline { return false; }
                self.move_item(i, 24, 32);
            }
        }
    }

    /// Shrink the strip to `new_l`: items right of a random cut move left by the difference, then clamp all inside.
    pub fn shrink(&mut self, new_l: f64) {
        let delta = self.l - new_l;
        let cut = self.rng.f() * new_l;
        self.l = new_l;
        for i in 0..self.items.len() {
            let it = self.items[i];
            let f = &self.forms[it.ty][it.fi];
            let mut c = it.c;
            if c[0] > cut { c[0] -= delta; }
            if let Some((x0, x1, _, _)) = self.range(f) { c[0] = c[0].clamp(x0, x1); }
            if c != it.c { self.set(i, it.fi, c); }
        }
        self.w.clear();
    }

    pub fn used_length(&self) -> f64 { (0..self.items.len()).map(|i| self.ibb(i).max_x).fold(0.0, f64::max) }
    fn snapshot(&self) -> Vec<It> { self.items.clone() }
    /// Opaque copy of the item poses (for callers that explore and roll back).
    pub fn items_snapshot(&self) -> Snapshot { Snapshot(self.items.clone()) }
    pub fn items_restore(&mut self, s: Snapshot) { self.restore(s.0) }
    fn restore(&mut self, s: Vec<It>) {
        for i in 0..self.items.len() { let bb = self.ibb(i); self.hash.remove(i as u32, &bb); }
        self.items = s;
        for i in 0..self.items.len() { let bb = self.ibb(i); self.hash.insert(i as u32, &bb); }
    }
}

/// Pieces still missing for `n_target` complete sets, placed by BLF on a fresh sheet and shifted right of `x_off`.
fn extra_pieces(inst: &Instance, base: &[Placement], n_target: usize, x_off: f64, deadline: Instant) -> Option<Vec<Placement>> {
    let mut order = Vec::new();
    let mut types: Vec<usize> = (0..inst.pieces.len()).collect();
    types.sort_by(|&a, &b| inst.pieces[b].area.partial_cmp(&inst.pieces[a].area).unwrap());
    for t in types {
        let have = base.iter().filter(|p| p.ty == t).count();
        for _ in have..n_target * inst.pieces[t].qty { order.push(t); }
    }
    if order.is_empty() { return Some(vec![]); }
    let mut sheet = inst.clone();
    sheet.ext.obstacles.clear();
    sheet.l = inst.l.max(sheet.set_area() * 4.0 / inst.w + 1000.0);
    let prep = blf::Prepared::new(&sheet, if order.len() > 400 { 2.0 } else { 1.0 }, true);
    let pl = blf::run(&sheet, &prep, &order, &blf::BlfParams { y_step: 1, score: blf::Score::LeftEdge, compact: true }, 0, deadline);
    if pl.len() < order.len() { return None; }
    Some(pl.into_iter().map(|p| Placement { x: p.x + x_off, ..p }).collect())
}

/// From a valid layout `base` (n sets), try to reach `n_target` sets on the sheet by strip compression.
/// Returns all placements (set ids unassigned) on success.
pub fn grow(inst: &Instance, base: &[Placement], n_target: usize, seed: u64, deadline: Instant, verbose: bool) -> Option<Vec<Placement>> {
    if !inst.ext.obstacles.is_empty() || inst.ext.objective != crate::io::Objective::MaxSets { return None; }
    let tmp = Sep::new(inst, base, inst.l, seed);
    let used = tmp.used_length();
    let extra = extra_pieces(inst, base, n_target, used + inst.g + 1e-3, deadline)?;
    let mut all = base.to_vec();
    all.extend(extra);
    let mut sep = Sep::new(inst, &all, inst.l, seed);
    let l0 = sep.used_length();
    sep.l = l0 + 1e-6;
    let target = inst.l;
    let mut step = ((l0 - target) * 0.25).max(0.002 * target);
    let t0 = Instant::now();
    while sep.l > target {
        if Instant::now() > deadline { return None; }
        let snap = sep.snapshot();
        let l_prev = sep.l;
        let nl = (sep.l - step).max(target);
        sep.shrink(nl);
        let ok = sep.separate(40, deadline);
        if verbose { eprintln!("  sep: l {:.1} -> {:.1} {} (step {:.1}, {:.1}s, {} evals)", l_prev, nl, if ok { "ok" } else { "fail" }, step, t0.elapsed().as_secs_f64(), sep.evals); }
        if ok {
            // tighten: the separator may have freed more room than asked
            let u = sep.used_length();
            sep.l = u.max(target).min(sep.l);
        } else {
            sep.restore(snap);
            sep.l = l_prev;
            step *= 0.5;
            if step < 0.0005 * target { return None; }
        }
    }
    Some(sep.placements())
}

impl<'a> Sep<'a> {
    /// Add one item of type `ty` at the sampled pose with the least overlap (many global samples).
    fn insert(&mut self, ty: usize) {
        let i = self.items.len();
        let f0 = &self.forms[ty][0];
        let (x0, x1, y0, y1) = self.range(f0).unwrap_or((0.0, 0.0, 0.0, 0.0));
        let c = [0.5 * (x0 + x1), 0.5 * (y0 + y1)];
        self.items.push(It { ty, fi: 0, c });
        let bb = self.ibb(i);
        self.hash.insert(i as u32, &bb);
        self.move_item(i, 400, 0);
    }
}

/// Complete a partial layout (e.g. a BLF attempt at n_target sets that could not place every piece) by inserting
/// the missing pieces with overlap and separating on the real sheet.
pub fn complete(inst: &Instance, partial: &[Placement], n_target: usize, seed: u64, deadline: Instant, verbose: bool) -> Option<Vec<Placement>> {
    if !inst.ext.obstacles.is_empty() || inst.ext.objective != crate::io::Objective::MaxSets { return None; }
    let mut sep = Sep::new(inst, partial, inst.l, seed);
    let mut types: Vec<usize> = (0..inst.pieces.len()).collect();
    types.sort_by(|&a, &b| inst.pieces[b].area.partial_cmp(&inst.pieces[a].area).unwrap());
    let mut missing = 0;
    for t in types {
        let have = partial.iter().filter(|p| p.ty == t).count();
        for _ in have..n_target * inst.pieces[t].qty { sep.insert(t); missing += 1; }
    }
    let t0 = Instant::now();
    let ok = sep.separate_s(40, 6, deadline);
    if verbose { eprintln!("  sep complete: {missing} missing pieces -> {} ({:.1}s, {} evals)", if ok { "ok" } else { "fail" }, t0.elapsed().as_secs_f64(), sep.evals); }
    if ok { Some(sep.placements()) } else { None }
}
