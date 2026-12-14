use nest_core::{blf, io, solver};
use std::time::{Duration, Instant};
fn main() {
    let a: Vec<String> = std::env::args().collect();
    let inst = io::parse_input(&std::fs::read_to_string(&a[1]).unwrap()).unwrap();
    let n: usize = a[2].parse().unwrap();
    for extra in [false, true] {
        let prep = blf::Prepared::new_with(&inst, 1.0, extra, 0);
        for score in [blf::Score::RightEdge, blf::Score::LeftEdge, blf::Score::Contact] {
            let t = Instant::now();
            let order = blf::order_for(&inst, n, &|t| inst.pieces[t].area);
            let pl = blf::run(&inst, &prep, &order, &blf::BlfParams { y_step: 1, score, compact: true }, 0, Instant::now() + Duration::from_secs(120));
            let frac = pl.iter().map(|p| inst.pieces[p.ty].area).sum::<f64>() / (n as f64 * inst.set_area());
            let (got, pl2) = solver::assign_sets(&inst, &pl);
            println!("{} rot{} {:?} n{} -> {} placed {:.2}% len {:.0} {:.1}s", a[1].rsplit('/').next().unwrap(), extra as u8, score, n, got, 100.0 * frac, solver::used_length(&inst, &pl2), t.elapsed().as_secs_f64());
        }
    }
}
