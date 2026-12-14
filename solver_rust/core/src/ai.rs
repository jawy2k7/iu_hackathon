//! Phase 5 AI helpers: cheap per-instance features (a Rust port of a subset of `ai/features.py`)
//! and a tiny evaluator for gradient-boosted trees exported from LightGBM by `ai/train.py`.
//! Models are embedded at compile time (`ai/models/*.json`), so nothing is read at run time.
//!
//! M1 predicts a low quantile of n_best / n_UB → start point of the main climb.
//! M2 predicts P(lattice-first ordering beats the default ordering) → job order.
use crate::geom::{self, Pt};
use crate::io::Instance;
use serde_json::Value;

pub const FEATURE_NAMES: [&str; 26] = [
    "n_types", "pieces_per_set", "n_ub", "log_n_ub", "util_needed_ub", "top1_share", "top4_share",
    "small_frac", "area_cv", "convexity_wmean", "convexity_min", "minwidth_max_over_W", "len_max_over_L",
    "elong_wmean", "elong_max", "verts_mean", "rect_frac", "qty_max", "qty_mean", "perim_area_ratio",
    "kerf_overhead", "bbox_fill_wmean", "types_qty1_frac", "circle_area_frac", "pieces_ub", "sheet_aspect",
];

/// Minimum width over hull-edge directions and the extent along that edge (same as features.py).
fn width_len(h: &[Pt]) -> (f64, f64) {
    let mut best = (f64::INFINITY, 0.0);
    for i in 0..h.len() {
        let (a, b) = (h[i], h[(i + 1) % h.len()]);
        let l = geom::dist(a, b);
        if l == 0.0 { continue; }
        let (ux, uy) = ((b[0] - a[0]) / l, (b[1] - a[1]) / l);
        let (mut w, mut lo, mut hi) = (0.0f64, f64::INFINITY, f64::NEG_INFINITY);
        for p in h {
            w = w.max(((p[0] - a[0]) * uy - (p[1] - a[1]) * ux).abs());
            let s = (p[0] - a[0]) * ux + (p[1] - a[1]) * uy;
            lo = lo.min(s);
            hi = hi.max(s);
        }
        if w < best.0 { best = (w, hi - lo); }
    }
    if best.0.is_finite() { best } else { (0.0, 0.0) }
}

/// Feature vector in `FEATURE_NAMES` order. `n_ub` is the (capped) bound the solver uses.
pub fn features(inst: &Instance, n_ub: usize) -> Vec<f64> {
    struct R { q: f64, a: f64, p: f64, conv: f64, mw: f64, ml: f64, nv: f64, circ: bool, rect: bool }
    let rows: Vec<R> = inst.pieces.iter().map(|t| {
        let q = t.qty as f64;
        if let Some(r) = t.circle {
            return R { q, a: t.area, p: t.perimeter, conv: 1.0, mw: 2.0 * r, ml: 2.0 * r, nv: 0.0, circ: true, rect: false };
        }
        let h = geom::convex_hull(&t.verts);
        let ha = geom::area(&h);
        let (mw, ml) = width_len(&h);
        let bb = geom::BBox::of(&t.verts);
        let rect = (t.area - (bb.max_x - bb.min_x) * (bb.max_y - bb.min_y)).abs() < 1e-6 * t.area;
        R { q, a: t.area, p: t.perimeter, conv: if ha > 0.0 { t.area / ha } else { 1.0 }, mw, ml, nv: t.verts.len() as f64, circ: false, rect }
    }).collect();
    let nt = rows.len().max(1) as f64;
    let g = inst.g;
    let a_set: f64 = rows.iter().map(|r| r.q * r.a).sum::<f64>().max(1e-12);
    let a_k: f64 = rows.iter().map(|r| r.q * (r.a + 0.5 * g * r.p + std::f64::consts::PI * (g / 2.0).powi(2))).sum();
    let npcs: f64 = rows.iter().map(|r| r.q).sum::<f64>().max(1.0);
    let mut areas: Vec<f64> = rows.iter().flat_map(|r| std::iter::repeat(r.a).take(r.q as usize)).collect();
    areas.sort_by(|a, b| b.partial_cmp(a).unwrap());
    let amax = areas.first().copied().unwrap_or(0.0);
    let amean = a_set / npcs;
    let var = areas.iter().map(|x| (x - amean).powi(2)).sum::<f64>() / areas.len().max(1) as f64;
    let wsum = |f: &dyn Fn(&R) -> f64| rows.iter().map(|r| r.q * r.a * f(r)).sum::<f64>() / a_set;
    let fmax = |f: &dyn Fn(&R) -> f64| rows.iter().map(f).fold(0.0f64, f64::max);
    let nub = n_ub as f64;
    vec![
        nt,
        npcs,
        nub,
        (nub + 1.0).ln(),
        nub * a_set / (inst.l * inst.w),
        amax / a_set,
        areas.iter().take(4).sum::<f64>() / a_set,
        areas.iter().filter(|&&x| x < 0.1 * amax).count() as f64 / areas.len().max(1) as f64,
        var.sqrt() / amean,
        wsum(&|r| r.conv),
        rows.iter().map(|r| r.conv).fold(f64::INFINITY, f64::min).min(1.0),
        fmax(&|r| r.mw) / inst.w,
        fmax(&|r| r.ml) / inst.l,
        wsum(&|r| r.ml / r.mw.max(1e-9)),
        fmax(&|r| r.ml / r.mw.max(1e-9)),
        rows.iter().map(|r| r.nv).sum::<f64>() / nt,
        wsum(&|r| if r.rect { 1.0 } else { 0.0 }),
        fmax(&|r| r.q),
        npcs / nt,
        rows.iter().map(|r| r.q * r.p).sum::<f64>() / a_set.sqrt() / npcs,
        a_k / a_set - 1.0,
        wsum(&|r| (r.a / (r.mw * r.ml).max(1e-9)).min(1.0)),
        rows.iter().filter(|r| r.q == 1.0).count() as f64 / nt,
        wsum(&|r| if r.circ { 1.0 } else { 0.0 }),
        nub * npcs,
        inst.l / inst.w,
    ]
}

#[derive(Debug, Clone)]
pub struct Tree {
    /// split feature per node, −1 for a leaf
    pub f: Vec<i32>,
    pub t: Vec<f64>,
    pub l: Vec<i32>,
    pub r: Vec<i32>,
    pub v: Vec<f64>,
}

#[derive(Debug, Clone)]
pub struct Model {
    pub name: String,
    /// "quantile" / "regression" (identity) or "binary" (sigmoid)
    pub objective: String,
    pub features: Vec<String>,
    pub base: f64,
    pub trees: Vec<Tree>,
}

impl Model {
    pub fn from_json(s: &str) -> Result<Model, String> {
        let v: Value = serde_json::from_str(s).map_err(|e| e.to_string())?;
        let fv = |x: &Value| -> Vec<f64> { x.as_array().map(|a| a.iter().map(|y| y.as_f64().unwrap_or(f64::NAN)).collect()).unwrap_or_default() };
        let iv = |x: &Value| -> Vec<i32> { x.as_array().map(|a| a.iter().map(|y| y.as_i64().unwrap_or(-1) as i32).collect()).unwrap_or_default() };
        let trees = v["trees"].as_array().ok_or("no trees")?.iter()
            .map(|t| Tree { f: iv(&t["f"]), t: fv(&t["t"]), l: iv(&t["l"]), r: iv(&t["r"]), v: fv(&t["v"]) }).collect::<Vec<_>>();
        for t in &trees {
            let n = t.f.len();
            if n == 0 || t.t.len() != n || t.l.len() != n || t.r.len() != n || t.v.len() != n { return Err("bad tree".into()); }
            for i in 0..n { if t.f[i] >= 0 && (t.f[i] as usize >= FEATURE_NAMES.len() || t.l[i] < 0 || t.r[i] < 0 || t.l[i] as usize >= n || t.r[i] as usize >= n) { return Err("bad node".into()); } }
        }
        let m = Model {
            name: v["name"].as_str().unwrap_or("").to_string(),
            objective: v["objective"].as_str().unwrap_or("regression").to_string(),
            features: v["features"].as_array().ok_or("no features")?.iter().map(|x| x.as_str().unwrap_or("").to_string()).collect(),
            base: v["base"].as_f64().unwrap_or(0.0),
            trees,
        };
        if m.features.iter().zip(FEATURE_NAMES.iter()).any(|(a, b)| a != b) || m.features.len() != FEATURE_NAMES.len() {
            return Err(format!("model {} feature list does not match FEATURE_NAMES", m.name));
        }
        Ok(m)
    }

    /// Raw score: base + Σ leaf values. LightGBM convention: go left iff x ≤ threshold.
    pub fn raw(&self, x: &[f64]) -> f64 {
        let mut s = self.base;
        for t in &self.trees {
            let mut i = 0usize;
            while t.f[i] >= 0 {
                let xi = x[t.f[i] as usize];
                i = if xi <= t.t[i] { t.l[i] as usize } else { t.r[i] as usize };
            }
            s += t.v[i];
        }
        s
    }

    pub fn predict(&self, x: &[f64]) -> f64 {
        let r = self.raw(x);
        if self.objective == "binary" { 1.0 / (1.0 + (-r).exp()) } else { r }
    }
}

static M1_JSON: &str = include_str!("../../ai/models/m1.json");
static M2_JSON: &str = include_str!("../../ai/models/m2.json");

pub fn m1() -> Option<Model> { Model::from_json(M1_JSON).ok() }
pub fn m2() -> Option<Model> { Model::from_json(M2_JSON).ok() }

/// What the AI changes in the portfolio.
#[derive(Debug, Clone, Copy)]
pub struct Advice {
    /// fraction of n_UB where the main climb starts (default solver: 0.75)
    pub start_frac: f64,
    /// put a lattice job before the main climb
    pub lattice_first: bool,
}

pub fn advise(inst: &Instance, n_ub: usize) -> Advice {
    let x = features(inst, n_ub);
    let start_frac = m1().map(|m| m.predict(&x)).filter(|v| v.is_finite()).unwrap_or(0.75).clamp(0.3, 1.0);
    let lattice_first = m2().map(|m| m.predict(&x) > 0.5).unwrap_or(false);
    Advice { start_frac, lattice_first }
}
