//! Core 2D geometry. Conventions follow the web checker exactly (see docs/01):
//! G = area centroid (shoelace, vertex order as given), R = max |v - G|,
//! placed vertex = (x + R, y + R) + Rot(θ)(v - G), θ in degrees, counter-clockwise.

pub type Pt = [f64; 2];

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct BBox {
    pub min_x: f64,
    pub min_y: f64,
    pub max_x: f64,
    pub max_y: f64,
}

impl BBox {
    pub fn of(pts: &[Pt]) -> BBox {
        let mut b = BBox { min_x: f64::INFINITY, min_y: f64::INFINITY, max_x: f64::NEG_INFINITY, max_y: f64::NEG_INFINITY };
        for p in pts {
            b.min_x = b.min_x.min(p[0]);
            b.min_y = b.min_y.min(p[1]);
            b.max_x = b.max_x.max(p[0]);
            b.max_y = b.max_y.max(p[1]);
        }
        b
    }
    pub fn width(&self) -> f64 { self.max_x - self.min_x }
    pub fn height(&self) -> f64 { self.max_y - self.min_y }
    /// true if the boxes are further apart than `d` along some axis (then shapes are ≥ d apart).
    pub fn separated(&self, o: &BBox, d: f64) -> bool {
        self.max_x + d <= o.min_x || o.max_x + d <= self.min_x || self.max_y + d <= o.min_y || o.max_y + d <= self.min_y
    }
}

/// Signed shoelace double-area (positive = counter-clockwise).
pub fn signed_area2(v: &[Pt]) -> f64 {
    let n = v.len();
    let mut s = 0.0;
    for i in 0..n {
        let a = v[i];
        let b = v[(i + 1) % n];
        s += a[0] * b[1] - b[0] * a[1];
    }
    s
}

pub fn area(v: &[Pt]) -> f64 { signed_area2(v).abs() * 0.5 }

pub fn perimeter(v: &[Pt]) -> f64 {
    let n = v.len();
    (0..n).map(|i| dist(v[i], v[(i + 1) % n])).sum()
}

/// Port of web `Xt`: area centroid.
pub fn area_centroid(e: &[Pt]) -> Pt {
    let (mut t, mut n, mut i) = (0.0, 0.0, 0.0);
    let len = e.len();
    for s in 0..len {
        let [r, o] = e[s];
        let [a, c] = e[(s + 1) % len];
        let m = r * c - a * o;
        t += m;
        n += (r + a) * m;
        i += (o + c) * m;
    }
    if t == 0.0 { [0.0, 0.0] } else { [n / (3.0 * t), i / (3.0 * t)] }
}

/// Port of web `gt`: max distance from centroid to a vertex.
pub fn max_radius(e: &[Pt], g: Pt) -> f64 {
    let mut n: f64 = 0.0;
    for p in e {
        let s = (p[0] - g[0]).hypot(p[1] - g[1]);
        if s > n { n = s; }
    }
    n
}

#[inline]
pub fn dist(a: Pt, b: Pt) -> f64 { (a[0] - b[0]).hypot(a[1] - b[1]) }

/// Rotation (degrees, CCW) of (v - g), no translation.
pub fn rotate_about(v: &[Pt], g: Pt, deg: f64) -> Vec<Pt> {
    let a = deg * std::f64::consts::PI / 180.0;
    let (c, m) = (a.cos(), a.sin());
    v.iter().map(|p| {
        let s = p[0] - g[0];
        let t = p[1] - g[1];
        [s * c - t * m, s * m + t * c]
    }).collect()
}

/// Port of web `re`: world vertices for pose (rot, x, y).
pub fn transform(e: &[Pt], g: Pt, radius: f64, rot: f64, x: f64, y: f64) -> Vec<Pt> {
    let a = rot * std::f64::consts::PI / 180.0;
    let (c, m) = (a.cos(), a.sin());
    let h = x + radius;
    let f = y + radius;
    e.iter().map(|p| {
        let s = p[0] - g[0];
        let t = p[1] - g[1];
        [h + s * c - t * m, f + s * m + t * c]
    }).collect()
}

/// Squared distance point→segment (port of web `st`).
#[inline]
pub fn seg_dist2(e: f64, t: f64, n: f64, i: f64, s: f64, r: f64) -> f64 {
    let o = s - n;
    let a = r - i;
    let c = o * o + a * a;
    if c == 0.0 { return (e - n) * (e - n) + (t - i) * (t - i); }
    let m = (((e - n) * o + (t - i) * a) / c).clamp(0.0, 1.0);
    let dx = e - (n + m * o);
    let dy = t - (i + m * a);
    dx * dx + dy * dy
}

/// Segment intersection with tolerances (port of web `un`, float path).
pub fn segs_intersect(e: Pt, t: Pt, n: Pt, i: Pt) -> bool { segs_intersect_tol(e, t, n, i, 1e-12) }

/// Conservative variant used by our own validator: segments with |cross| ≤ `par` are treated like the
/// web's parallel branch (bbox-only test). The web uses 1e-12, where the outcome for nearly parallel
/// edges depends on last-bit rounding (hypot/cos differ by 1 ulp between JS and Rust); using 1e-8
/// flags every such borderline pair so it gets repaired by a tiny rotation.
pub fn segs_intersect_tol(e: Pt, t: Pt, n: Pt, i: Pt, par: f64) -> bool {
    if e[0].max(t[0]) < n[0].min(i[0]) - 1e-5
        || n[0].max(i[0]) < e[0].min(t[0]) - 1e-5
        || e[1].max(t[1]) < n[1].min(i[1]) - 1e-5
        || n[1].max(i[1]) < e[1].min(t[1]) - 1e-5
    {
        return false;
    }
    let r = t[0] - e[0];
    let o = t[1] - e[1];
    let a = i[0] - n[0];
    let c = i[1] - n[1];
    let m = r * c - o * a;
    if m.abs() > par {
        let h = ((n[0] - e[0]) * o - (n[1] - e[1]) * r) / m;
        let f = ((n[0] - e[0]) * c - (n[1] - e[1]) * a) / m;
        return f >= -1e-9 && f <= 1.0 + 1e-9 && h >= -1e-9 && h <= 1.0 + 1e-9;
    }
    let on = |p: Pt, a: Pt, b: Pt, c: Pt, d: Pt| {
        p[0] >= a[0].min(b[0]) - 1e-9 && p[0] <= a[0].max(b[0]) + 1e-9 && p[1] >= a[1].min(b[1]) - 1e-9 && p[1] <= a[1].max(b[1]) + 1e-9
            && p[0] >= c[0].min(d[0]) - 1e-9 && p[0] <= c[0].max(d[0]) + 1e-9 && p[1] >= c[1].min(d[1]) - 1e-9 && p[1] <= c[1].max(d[1]) + 1e-9
    };
    on(e, e, t, n, i) || on(t, e, t, n, i) || on(n, e, t, n, i) || on(i, e, t, n, i)
}

/// Point in polygon incl. boundary (port of web `mt`).
pub fn point_in_poly(e: Pt, t: &[Pt]) -> bool {
    if t.len() < 3 { return false; }
    let mut n = false;
    let len = t.len();
    let mut s = len - 1;
    for i in 0..len {
        let r = t[s];
        let o = t[i];
        if seg_dist2(e[0], e[1], r[0], r[1], o[0], o[1]) < 1e-16 { return true; }
        if (r[1] > e[1]) != (o[1] > e[1]) {
            let c = (o[0] - r[0]) * (e[1] - r[1]) / (o[1] - r[1]) + r[0];
            if e[0] < c { n = !n; }
        }
        s = i;
    }
    n
}

/// Port of web `cn`: polygons intersect (edges cross or containment).
pub fn polys_intersect(e: &[Pt], t: &[Pt]) -> bool { polys_intersect_tol(e, t, 1e-12) }

pub fn polys_intersect_tol(e: &[Pt], t: &[Pt], par: f64) -> bool {
    if e.len() < 3 || t.len() < 3 { return false; }
    let (n, m) = (e.len(), t.len());
    for s in 0..n {
        let (r, o) = (e[s], e[(s + 1) % n]);
        for a in 0..m {
            if segs_intersect_tol(r, o, t[a], t[(a + 1) % m], par) { return true; }
        }
    }
    point_in_poly(e[0], t) || point_in_poly(t[0], e)
}

/// Min vertex–edge distance between two polygons (both directions). Not 0 on intersection —
/// call [`polys_intersect`] first.
pub fn min_vertex_edge_dist(e: &[Pt], t: &[Pt]) -> f64 {
    let (i, s) = (e.len(), t.len());
    let mut best = f64::INFINITY;
    for r in 0..i {
        let [o, a] = e[r];
        let [c, m] = e[(r + 1) % i];
        for h in 0..s {
            let [f, g] = t[h];
            let [u, sv] = t[(h + 1) % s];
            best = best.min(seg_dist2(o, a, f, g, u, sv)).min(seg_dist2(f, g, o, a, c, m));
        }
    }
    best.sqrt()
}

/// Port of web `ln` (float path of `Yt`): true if polygons are at least `n` apart.
pub fn gap_ok(e: &[Pt], t: &[Pt], n: f64) -> bool { gap_ok_tol(e, t, n, 1e-12) }

/// Conservative `gap_ok` (see [`segs_intersect_tol`]).
pub fn gap_ok_strict(e: &[Pt], t: &[Pt], n: f64) -> bool { gap_ok_tol(e, t, n, 1e-8) }

pub fn gap_ok_tol(e: &[Pt], t: &[Pt], n: f64, par: f64) -> bool {
    if n < 0.0 { return true; }
    if polys_intersect_tol(e, t, par) { return false; }
    if n == 0.0 { return true; }
    let (i, s) = (e.len(), t.len());
    for r in 0..i {
        let [o, a] = e[r];
        let [c, m] = e[(r + 1) % i];
        for h in 0..s {
            let [f, g] = t[h];
            let [u, sv] = t[(h + 1) % s];
            if seg_dist2(o, a, f, g, u, sv).sqrt() + 1e-10 < n || seg_dist2(f, g, o, a, c, m).sqrt() + 1e-10 < n {
                return false;
            }
        }
    }
    true
}

/// Distance from a point to a polygon (0 if inside) — port of web `Et`.
pub fn point_poly_dist(e: Pt, t: &[Pt]) -> f64 {
    if point_in_poly(e, t) { return 0.0; }
    let mut n = f64::INFINITY;
    for i in 0..t.len() {
        let s = t[i];
        let r = t[(i + 1) % t.len()];
        n = n.min(seg_dist2(e[0], e[1], s[0], s[1], r[0], r[1]));
    }
    n.sqrt()
}

/// Andrew monotone chain convex hull (CCW, no collinear points).
pub fn convex_hull(pts: &[Pt]) -> Vec<Pt> {
    let mut p: Vec<Pt> = pts.to_vec();
    p.sort_by(|a, b| a[0].partial_cmp(&b[0]).unwrap().then(a[1].partial_cmp(&b[1]).unwrap()));
    p.dedup();
    if p.len() < 3 { return p; }
    let cross = |o: Pt, a: Pt, b: Pt| (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
    let mut h: Vec<Pt> = Vec::with_capacity(2 * p.len());
    for &q in &p {
        while h.len() >= 2 && cross(h[h.len() - 2], h[h.len() - 1], q) <= 0.0 { h.pop(); }
        h.push(q);
    }
    let lo = h.len() + 1;
    for &q in p.iter().rev().skip(1) {
        while h.len() >= lo && cross(h[h.len() - 2], h[h.len() - 1], q) <= 0.0 { h.pop(); }
        h.push(q);
    }
    h.pop();
    h
}

/// Minimum width of a point set over all directions (rotating calipers over hull edges).
/// Returns (width, angle_deg) where rotating the shape by angle_deg makes that edge horizontal.
pub fn min_width(pts: &[Pt]) -> (f64, f64) {
    let h = convex_hull(pts);
    let n = h.len();
    if n < 3 { return (0.0, 0.0); }
    let mut best = (f64::INFINITY, 0.0);
    for i in 0..n {
        let a = h[i];
        let b = h[(i + 1) % n];
        let len = dist(a, b);
        if len == 0.0 { continue; }
        let mut w: f64 = 0.0;
        for &p in &h {
            let d = ((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])).abs() / len;
            w = w.max(d);
        }
        if w < best.0 {
            let ang = -(b[1] - a[1]).atan2(b[0] - a[0]).to_degrees();
            best = (w, ang);
        }
    }
    best
}

/// Bounding box of `v` rotated by `deg` about origin.
pub fn rotated_bbox(v: &[Pt], deg: f64) -> BBox { BBox::of(&rotate_about(v, [0.0, 0.0], deg)) }

/// Normalise angle into [0, 360).
pub fn norm_deg(a: f64) -> f64 {
    let mut r = a % 360.0;
    if r < 0.0 { r += 360.0; }
    if r >= 360.0 { r -= 360.0; }
    r
}

/// Outward simplification: returns a polygon that contains `v` and deviates at most `tol`
/// (Hausdorff, outward only). Greedy: repeatedly remove a vertex whose removal only adds area
/// (the vertex is reflex w.r.t. the new edge, i.e. the new edge lies outside) and whose
/// distance to the new edge ≤ tol. Removing reflex-side vertices can only grow the polygon.
pub fn simplify_outward(v: &[Pt], tol: f64) -> Vec<Pt> {
    let mut orig: Vec<Pt> = v.to_vec();
    if signed_area2(&orig) < 0.0 { orig.reverse(); }
    let on = orig.len();
    // current polygon as indices into `orig`
    let mut p: Vec<usize> = (0..on).collect();
    let mut changed = true;
    while changed && p.len() > 3 {
        changed = false;
        let mut i = 0;
        while i < p.len() && p.len() > 3 {
            let n = p.len();
            let (ia, ib, ic) = (p[(i + n - 1) % n], p[i], p[(i + 1) % n]);
            let (a, b, c) = (orig[ia], orig[ib], orig[ic]);
            // orient <= 0: b is right of a→c (CCW polygon) ⇒ reflex/straight vertex; dropping it
            // replaces a-b-c by a-c, which only adds the triangle abc (polygon grows).
            if orient(a, b, c) <= 0.0 {
                // all original vertices strictly between a and c must lie within tol of segment ac
                let mut ok = true;
                let mut k = (ia + 1) % on;
                while k != ic {
                    let q = orig[k];
                    if seg_dist2(q[0], q[1], a[0], a[1], c[0], c[1]).sqrt() > tol { ok = false; break; }
                    k = (k + 1) % on;
                }
                if ok {
                    let mut q = p.clone();
                    q.remove(i);
                    let qp: Vec<Pt> = q.iter().map(|&j| orig[j]).collect();
                    if is_simple(&qp) && signed_area2(&qp) > 0.0 {
                        p = q;
                        changed = true;
                        continue;
                    }
                }
            }
            i += 1;
        }
    }
    p.into_iter().map(|j| orig[j]).collect()
}

/// Simple polygon check (float, O(n²)).
pub fn is_simple(v: &[Pt]) -> bool {
    let n = v.len();
    if n < 3 { return false; }
    for i in 0..n {
        let a = v[i];
        let b = v[(i + 1) % n];
        for j in i + 2..n {
            if i == 0 && j == n - 1 { continue; }
            let c = v[j];
            let d = v[(j + 1) % n];
            if proper_or_touch(a, b, c, d) { return false; }
        }
    }
    true
}

fn orient(a: Pt, b: Pt, c: Pt) -> f64 { (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) }

fn proper_or_touch(a: Pt, b: Pt, c: Pt, d: Pt) -> bool {
    let d1 = orient(c, d, a);
    let d2 = orient(c, d, b);
    let d3 = orient(a, b, c);
    let d4 = orient(a, b, d);
    if ((d1 > 0.0 && d2 < 0.0) || (d1 < 0.0 && d2 > 0.0)) && ((d3 > 0.0 && d4 < 0.0) || (d3 < 0.0 && d4 > 0.0)) {
        return true;
    }
    let on = |p: Pt, q: Pt, r: Pt| r[0] >= p[0].min(q[0]) && r[0] <= p[0].max(q[0]) && r[1] >= p[1].min(q[1]) && r[1] <= p[1].max(q[1]);
    (d1 == 0.0 && on(c, d, a)) || (d2 == 0.0 && on(c, d, b)) || (d3 == 0.0 && on(a, b, c)) || (d4 == 0.0 && on(a, b, d))
}

/// Convex decomposition by ear-clipping triangulation followed by Hertel–Mehlhorn merging.
/// Returns convex polygons (CCW) whose union is the input polygon.
pub fn convex_decompose(v: &[Pt]) -> Vec<Vec<Pt>> {
    let mut p: Vec<Pt> = v.to_vec();
    if signed_area2(&p) < 0.0 { p.reverse(); }
    let tris = triangulate(&p);
    // Hertel–Mehlhorn: start from triangles (as index lists), merge across diagonals while convex.
    let mut polys: Vec<Vec<usize>> = tris.iter().map(|t| t.to_vec()).collect();
    let is_convex_idx = |poly: &[usize]| -> bool {
        let n = poly.len();
        (0..n).all(|i| orient(p[poly[i]], p[poly[(i + 1) % n]], p[poly[(i + 2) % n]]) >= -1e-12)
    };
    let mut merged = true;
    while merged {
        merged = false;
        'outer: for a in 0..polys.len() {
            for b in a + 1..polys.len() {
                if let Some(m) = merge_shared_edge(&polys[a], &polys[b]) {
                    if is_convex_idx(&m) {
                        polys[a] = m;
                        polys.remove(b);
                        merged = true;
                        break 'outer;
                    }
                }
            }
        }
    }
    polys.into_iter().map(|ix| ix.into_iter().map(|i| p[i]).collect()).collect()
}

fn merge_shared_edge(a: &[usize], b: &[usize]) -> Option<Vec<usize>> {
    let (na, nb) = (a.len(), b.len());
    for i in 0..na {
        let (u, w) = (a[i], a[(i + 1) % na]);
        for j in 0..nb {
            if b[j] == w && b[(j + 1) % nb] == u {
                // a: ... u w ... ; b: ... w u ... → merge: a up to u, then b's vertices after u until w (exclusive), then w...
                let mut out = Vec::with_capacity(na + nb - 2);
                for k in 0..na {
                    let idx = (i + 1 + k) % na; // starts at w
                    out.push(a[idx]);
                    if idx == i { break; } // reached u
                }
                // now append b's vertices strictly between u and w going forward from u
                let mut k = (j + 2) % nb;
                while b[k] != w {
                    out.push(b[k]);
                    k = (k + 1) % nb;
                }
                return Some(out);
            }
        }
    }
    None
}

/// Ear clipping triangulation for a CCW simple polygon. Returns index triples.
pub fn triangulate(p: &[Pt]) -> Vec<[usize; 3]> {
    let n = p.len();
    let mut idx: Vec<usize> = (0..n).collect();
    let mut out = Vec::with_capacity(n.saturating_sub(2));
    let mut guard = 0;
    while idx.len() > 3 && guard < 10 * n * n {
        guard += 1;
        let m = idx.len();
        let mut clipped = false;
        for k in 0..m {
            let (ia, ib, ic) = (idx[(k + m - 1) % m], idx[k], idx[(k + 1) % m]);
            let (a, b, c) = (p[ia], p[ib], p[ic]);
            if orient(a, b, c) <= 0.0 { continue; }
            let mut inside = false;
            for &j in &idx {
                if j == ia || j == ib || j == ic { continue; }
                let q = p[j];
                if orient(a, b, q) >= 0.0 && orient(b, c, q) >= 0.0 && orient(c, a, q) >= 0.0 { inside = true; break; }
            }
            if !inside {
                out.push([ia, ib, ic]);
                idx.remove(k);
                clipped = true;
                break;
            }
        }
        if !clipped {
            // degenerate (collinear) vertex: drop the flattest one
            let m = idx.len();
            let k = (0..m).min_by(|&x, &y| {
                let fx = orient(p[idx[(x + m - 1) % m]], p[idx[x]], p[idx[(x + 1) % m]]).abs();
                let fy = orient(p[idx[(y + m - 1) % m]], p[idx[y]], p[idx[(y + 1) % m]]).abs();
                fx.partial_cmp(&fy).unwrap()
            }).unwrap();
            let (ia, ib, ic) = (idx[(k + m - 1) % m], idx[k], idx[(k + 1) % m]);
            if orient(p[ia], p[ib], p[ic]).abs() > 0.0 { out.push([ia, ib, ic]); }
            idx.remove(k);
        }
    }
    if idx.len() == 3 { out.push([idx[0], idx[1], idx[2]]); }
    out
}

/// Axis-aligned bounding volume hierarchy over boxes (static, median split).
pub struct Bvh {
    nodes: Vec<BvhNode>,
    boxes: Vec<BBox>,
    pub items: Vec<usize>,
}
struct BvhNode {
    bb: BBox,
    left: usize,
    right: usize,
    start: usize,
    count: usize,
}

impl Bvh {
    pub fn build(boxes: &[BBox]) -> Bvh {
        let mut items: Vec<usize> = (0..boxes.len()).collect();
        let mut nodes = Vec::new();
        if !boxes.is_empty() {
            Self::rec(boxes, &mut items, 0, boxes.len(), &mut nodes);
        }
        Bvh { nodes, items, boxes: boxes.to_vec() }
    }
    fn rec(boxes: &[BBox], items: &mut [usize], s: usize, e: usize, nodes: &mut Vec<BvhNode>) -> usize {
        let mut bb = boxes[items[s]];
        for &i in &items[s..e] {
            let b = boxes[i];
            bb.min_x = bb.min_x.min(b.min_x);
            bb.min_y = bb.min_y.min(b.min_y);
            bb.max_x = bb.max_x.max(b.max_x);
            bb.max_y = bb.max_y.max(b.max_y);
        }
        let id = nodes.len();
        nodes.push(BvhNode { bb, left: usize::MAX, right: usize::MAX, start: s, count: e - s });
        if e - s > 4 {
            let xaxis = bb.width() >= bb.height();
            let key = |i: &usize| {
                let b = boxes[*i];
                if xaxis { b.min_x + b.max_x } else { b.min_y + b.max_y }
            };
            items[s..e].sort_by(|a, b| key(a).partial_cmp(&key(b)).unwrap());
            let mid = (s + e) / 2;
            let l = Self::rec(boxes, items, s, mid, nodes);
            let r = Self::rec(boxes, items, mid, e, nodes);
            nodes[id].left = l;
            nodes[id].right = r;
        }
        id
    }
    /// Calls f(item) for every item whose box is not separated from `q` by more than `d`.
    pub fn query(&self, q: &BBox, d: f64, mut f: impl FnMut(usize)) {
        if self.nodes.is_empty() { return; }
        let mut stack = vec![0usize];
        while let Some(n) = stack.pop() {
            let node = &self.nodes[n];
            if node.bb.separated(q, d) { continue; }
            if node.left == usize::MAX {
                for &i in &self.items[node.start..node.start + node.count] {
                    if !self.boxes[i].separated(q, d) { f(i); }
                }
            } else {
                stack.push(node.left);
                stack.push(node.right);
            }
        }
    }
}
