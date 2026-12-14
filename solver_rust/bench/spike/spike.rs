// Spike S2 (Rust): same workload as spike_numba.py. Simple xorshift RNG (different random stream, same workload size).
fn seg_d2(px: f64, py: f64, ax: f64, ay: f64, bx: f64, by: f64) -> f64 {
    let (dx, dy) = (bx - ax, by - ay);
    let c = dx * dx + dy * dy;
    let t = if c == 0.0 { 0.0 } else { (((px - ax) * dx + (py - ay) * dy) / c).clamp(0.0, 1.0) };
    let (ex, ey) = (px - (ax + t * dx), py - (ay + t * dy));
    ex * ex + ey * ey
}
fn poly_d2(p: &[[f64; 2]], q: &[[f64; 2]]) -> f64 {
    let mut best = f64::MAX;
    let (n, m) = (p.len(), q.len());
    for i in 0..n { for j in 0..m {
        let b = q[(j + 1) % m];
        best = best.min(seg_d2(p[i][0], p[i][1], q[j][0], q[j][1], b[0], b[1]));
        let a = p[(i + 1) % n];
        best = best.min(seg_d2(q[j][0], q[j][1], p[i][0], p[i][1], a[0], a[1]));
    }}
    best
}
struct Rng(u64);
impl Rng { fn next(&mut self) -> f64 { self.0 ^= self.0 << 13; self.0 ^= self.0 >> 7; self.0 ^= self.0 << 17; (self.0 >> 11) as f64 / (1u64 << 53) as f64 } }
fn main() {
    let (n, v) = (500usize, 20usize);
    let mut rng = Rng(88172645463325252);
    let mut polys: Vec<Vec<[f64; 2]>> = (0..n).map(|i| {
        let (cx, cy) = ((i % 50) as f64 * 120.0, (i / 50) as f64 * 150.0);
        (0..v).map(|k| { let a = 2.0 * std::f64::consts::PI * k as f64 / v as f64; let r = 50.0 * (0.6 + 0.4 * rng.next()); [cx + r * a.cos(), cy + r * a.sin()] }).collect()
    }).collect();
    let mut bb: Vec<[f64; 4]> = polys.iter().map(|p| bbox(p)).collect();
    let t = std::time::Instant::now();
    let mut hits = 0;
    for _ in 0..10000 {
        let k = (rng.next() * n as f64) as usize;
        let (dx, dy) = (rng.next() * 10.0 - 5.0, rng.next() * 10.0 - 5.0);
        for p in polys[k].iter_mut() { p[0] += dx; p[1] += dy; }
        bb[k] = bbox(&polys[k]);
        let b = bb[k];
        for j in 0..n { if j == k { continue; }
            let c = bb[j];
            if c[2] < b[0] - 1.0 || c[0] > b[2] + 1.0 || c[3] < b[1] - 1.0 || c[1] > b[3] + 1.0 { continue; }
            if poly_d2(&polys[k], &polys[j]) < 1.0 { hits += 1; }
        }
    }
    println!("rust: {:.1} ms hits={}", t.elapsed().as_secs_f64() * 1000.0, hits);
}
fn bbox(p: &[[f64; 2]]) -> [f64; 4] { let mut b = [f64::MAX, f64::MAX, f64::MIN, f64::MIN]; for q in p { b[0] = b[0].min(q[0]); b[1] = b[1].min(q[1]); b[2] = b[2].max(q[0]); b[3] = b[3].max(q[1]); } b }
