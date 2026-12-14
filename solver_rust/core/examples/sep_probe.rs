// Strip compression capability: BLF k sets on a long strip, then shrink as far as possible in T seconds.
use nest_core::{blf, io, sep};
use std::time::{Duration, Instant};
fn main() {
    let a: Vec<String> = std::env::args().collect();
    let k: usize = a[2].parse().unwrap();
    let secs: f64 = a[3].parse().unwrap();
    let ratio: f64 = a.get(4).map(|s| s.parse().unwrap()).unwrap_or(0.01);
    let mut inst = io::parse_input(&std::fs::read_to_string(&a[1]).unwrap()).unwrap();
    inst.l = 100000.0;
    let prep = blf::Prepared::new(&inst, 1.0, true);
    let order = blf::order_for(&inst, k, &|t| inst.pieces[t].area);
    let pl = blf::run(&inst, &prep, &order, &blf::BlfParams { y_step: 1, score: blf::Score::LeftEdge, compact: true }, 0, Instant::now() + Duration::from_secs(60));
    let area = inst.set_area() * k as f64;
    let mut s = sep::Sep::new(&inst, &pl, inst.l, 3);
    let l0 = s.used_length();
    s.l = l0;
    println!("BLF: l={l0:.1} density={:.4}", area / (l0 * inst.w));
    let t0 = Instant::now();
    let dl = t0 + Duration::from_secs_f64(secs);
    let mut best = l0;
    let mut r = ratio;
    while Instant::now() < dl {
        let snap_l = s.l;
        let st = s.items_snapshot();
        s.shrink(snap_l * (1.0 - r));
        if s.separate_s(20, 3, dl) {
            best = s.used_length().min(s.l); s.l = best;
            println!("  {:.1}s l={best:.1} density={:.4} (r={r:.4})", t0.elapsed().as_secs_f64(), area / (best * inst.w));
        } else { s.items_restore(st); s.l = snap_l; r = (r * 0.5).max(0.001); }
    }
    println!("final density {:.4} (BLF {:.4})", area / (best * inst.w), area / (l0 * inst.w));
}
