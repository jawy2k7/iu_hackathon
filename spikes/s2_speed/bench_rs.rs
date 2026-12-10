//! Thử nghiệm S2, bản Rust: cùng thuật toán và cùng dữ liệu với bench_py.py.
//!
//! Chỉ dùng thư viện chuẩn (không cần cargo, không tải crate):
//!     rustc -O -C target-cpu=native bench_rs.rs -o bench_rs
//!     ./bench_rs [scene.txt] [số_luồng]

use std::env;
use std::fs;
use std::thread;
use std::time::Instant;

/// Bình phương khoảng cách giữa hai đoạn thẳng AB và CD (0 nếu cắt nhau).
#[inline(always)]
fn seg_seg_d2(ax: f64, ay: f64, bx: f64, by: f64, cx: f64, cy: f64, dx: f64, dy: f64) -> f64 {
    let d1 = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax);
    let d2 = (bx - ax) * (dy - ay) - (by - ay) * (dx - ax);
    let d3 = (dx - cx) * (ay - cy) - (dy - cy) * (ax - cx);
    let d4 = (dx - cx) * (by - cy) - (dy - cy) * (bx - cx);
    if ((d1 > 0.0 && d2 < 0.0) || (d1 < 0.0 && d2 > 0.0))
        && ((d3 > 0.0 && d4 < 0.0) || (d3 < 0.0 && d4 > 0.0))
    {
        return 0.0;
    }
    let mut best = 1e300;
    for &(px, py, sx, sy, ex, ey) in &[
        (ax, ay, cx, cy, dx, dy),
        (bx, by, cx, cy, dx, dy),
        (cx, cy, ax, ay, bx, by),
        (dx, dy, ax, ay, bx, by),
    ] {
        let ux = ex - sx;
        let uy = ey - sy;
        let l2 = ux * ux + uy * uy;
        let mut t = 0.0;
        if l2 > 0.0 {
            t = ((px - sx) * ux + (py - sy) * uy) / l2;
            t = t.clamp(0.0, 1.0);
        }
        let qx = px - (sx + t * ux);
        let qy = py - (sy + t * uy);
        let d = qx * qx + qy * qy;
        if d < best {
            best = d;
        }
    }
    best
}

/// Điểm có nằm trong đa giác (mảng phẳng x0 y0 x1 y1 ...) không.
fn point_in_poly(px: f64, py: f64, p: &[f64]) -> bool {
    let v = p.len() / 2;
    let mut inside = false;
    let mut j = v - 1;
    for i in 0..v {
        let (xi, yi, xj, yj) = (p[2 * i], p[2 * i + 1], p[2 * j], p[2 * j + 1]);
        if (yi > py) != (yj > py) && px < xi + (py - yi) * (xj - xi) / (yj - yi) {
            inside = !inside;
        }
        j = i;
    }
    inside
}

/// Hai đa giác cách nhau dưới sqrt(g2), chồng lấn hoặc nằm trong nhau.
fn too_close(a: &[f64], b: &[f64], g2: f64) -> bool {
    let v = a.len() / 2;
    for k in 0..v {
        let k2 = (k + 1) % v;
        let (ax, ay, bx, by) = (a[2 * k], a[2 * k + 1], a[2 * k2], a[2 * k2 + 1]);
        for m in 0..v {
            let m2 = (m + 1) % v;
            if seg_seg_d2(ax, ay, bx, by, b[2 * m], b[2 * m + 1], b[2 * m2], b[2 * m2 + 1]) < g2 {
                return true;
            }
        }
    }
    point_in_poly(a[0], a[1], b) || point_in_poly(b[0], b[1], a)
}

#[derive(Clone)]
struct Scene {
    n: usize,
    v: usize,
    l: f64,
    w: f64,
    gap: f64,
    local: Vec<f64>,
    pose: Vec<f64>,
    world: Vec<f64>,
    bbox: Vec<f64>,
    mi: Vec<usize>,
    mf: Vec<f64>,
}

/// Đọc scene.txt (định dạng ghi trong gen_scene.py) và tính vị trí ban đầu.
fn load(path: &str) -> Scene {
    let text = fs::read_to_string(path).expect("không đọc được scene.txt, hãy chạy gen_scene.py trước");
    let mut it = text.split_whitespace();
    let mut f = || it.next().unwrap().parse::<f64>().unwrap();
    let (n, v) = (f() as usize, f() as usize);
    let (l, w, gap) = (f(), f(), f());
    let local: Vec<f64> = (0..n * v * 2).map(|_| f()).collect();
    let pose: Vec<f64> = (0..n * 3).map(|_| f()).collect();
    let m = f() as usize;
    let mut mi = Vec::with_capacity(m);
    let mut mf = Vec::with_capacity(3 * m);
    for _ in 0..m {
        mi.push(f() as usize);
        mf.push(f());
        mf.push(f());
        mf.push(f());
    }
    let mut world = vec![0.0; n * v * 2];
    let mut bbox = vec![0.0; n * 4];
    for i in 0..n {
        let (th, tx, ty) = (pose[3 * i], pose[3 * i + 1], pose[3 * i + 2]);
        let (s, c) = th.sin_cos();
        let (mut x0, mut y0, mut x1, mut y1) = (f64::MAX, f64::MAX, f64::MIN, f64::MIN);
        for k in 0..v {
            let (x, y) = (local[(i * v + k) * 2], local[(i * v + k) * 2 + 1]);
            let (wx, wy) = (tx + c * x - s * y, ty + s * x + c * y);
            world[(i * v + k) * 2] = wx;
            world[(i * v + k) * 2 + 1] = wy;
            x0 = x0.min(wx);
            y0 = y0.min(wy);
            x1 = x1.max(wx);
            y1 = y1.max(wy);
        }
        bbox[4 * i..4 * i + 4].copy_from_slice(&[x0, y0, x1, y1]);
    }
    Scene { n, v, l, w, gap, local, pose, world, bbox, mi, mf }
}

/// Chạy `steps` bước; trả về (số bước được nhận, số lần kiểm tra chi tiết).
fn run(sc: &mut Scene, steps: usize) -> (usize, usize) {
    let (n, v, gap) = (sc.n, sc.v, sc.gap);
    let g2 = gap * gap;
    let mut cand = vec![0.0; 2 * v];
    let (mut accepted, mut narrow) = (0, 0);
    for s in 0..steps {
        let i = sc.mi[s];
        let th = sc.pose[3 * i] + sc.mf[3 * s];
        let tx = sc.pose[3 * i + 1] + sc.mf[3 * s + 1];
        let ty = sc.pose[3 * i + 2] + sc.mf[3 * s + 2];
        let (c, sn) = (th.cos(), th.sin());
        let (mut x0, mut y0, mut x1, mut y1) = (1e300, 1e300, -1e300, -1e300);
        for k in 0..v {
            let (x, y) = (sc.local[(i * v + k) * 2], sc.local[(i * v + k) * 2 + 1]);
            let wx = tx + c * x - sn * y;
            let wy = ty + sn * x + c * y;
            cand[2 * k] = wx;
            cand[2 * k + 1] = wy;
            if wx < x0 { x0 = wx; }
            if wx > x1 { x1 = wx; }
            if wy < y0 { y0 = wy; }
            if wy > y1 { y1 = wy; }
        }
        if x0 < 0.0 || y0 < 0.0 || x1 > sc.l || y1 > sc.w {
            continue;
        }
        let mut ok = true;
        for j in 0..n {
            if j == i {
                continue;
            }
            let b = &sc.bbox[4 * j..4 * j + 4];
            if b[0] - x1 >= gap || x0 - b[2] >= gap || b[1] - y1 >= gap || y0 - b[3] >= gap {
                continue;
            }
            narrow += 1;
            if too_close(&cand, &sc.world[j * v * 2..(j + 1) * v * 2], g2) {
                ok = false;
                break;
            }
        }
        if ok {
            accepted += 1;
            sc.pose[3 * i] = th;
            sc.pose[3 * i + 1] = tx;
            sc.pose[3 * i + 2] = ty;
            sc.world[i * v * 2..(i + 1) * v * 2].copy_from_slice(&cand);
            sc.bbox[4 * i..4 * i + 4].copy_from_slice(&[x0, y0, x1, y1]);
        }
    }
    (accepted, narrow)
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let path = args.get(1).map(String::as_str).unwrap_or("scene.txt");
    let threads: usize = args
        .get(2)
        .and_then(|s| s.parse().ok())
        .unwrap_or_else(|| thread::available_parallelism().map(|n| n.get()).unwrap_or(1));
    let base = load(path);
    let steps = base.mi.len();

    let mut sc = base.clone();
    let t = Instant::now();
    let (acc, narrow) = run(&mut sc, steps);
    let dt = t.elapsed().as_secs_f64();
    let checksum: f64 = sc.pose.iter().sum();
    println!(
        "[Rust] 1 luồng: {} bước trong {:.3} s = {:.2} µs/bước -> quy ra {} bước: {:.3} s",
        steps, dt, dt / steps as f64 * 1e6, steps, dt
    );
    println!("  nhận {}/{} bước, {} lần kiểm tra chi tiết, checksum {:.6}", acc, steps, narrow, checksum);

    if threads > 1 {
        let t = Instant::now();
        thread::scope(|s| {
            for _ in 0..threads {
                let mut sc = base.clone();
                s.spawn(move || run(&mut sc, steps));
            }
        });
        let dt2 = t.elapsed().as_secs_f64();
        println!(
            "[Rust] {} luồng: {} x {} bước trong {:.3} s = {:.0} bước/s (1 luồng: {:.0} bước/s, tăng {:.1}x)",
            threads, threads, steps, dt2, (threads * steps) as f64 / dt2, steps as f64 / dt, dt * threads as f64 / dt2
        );
    }
}
