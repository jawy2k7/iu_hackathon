use nest_core::{blf, io, sep, solver};
use std::time::{Duration, Instant};
fn main() {
    let a: Vec<String> = std::env::args().collect();
    let inst = io::parse_input(&std::fs::read_to_string(&a[1]).unwrap()).unwrap();
    let n: usize = a[2].parse().unwrap();
    let secs: f64 = a[3].parse().unwrap();
    let prep = blf::Prepared::new(&inst, 1.0, true);
    for score in [blf::Score::LeftEdge, blf::Score::RightEdge] {
        let order = blf::order_for(&inst, n, &|t| inst.pieces[t].area);
        let pl = blf::run(&inst, &prep, &order, &blf::BlfParams { y_step: 1, score, compact: true }, 0, Instant::now() + Duration::from_secs(60));
        println!("{score:?}: BLF placed {}/{} pieces", pl.len(), order.len());
        let r = sep::complete(&inst, &pl, n, 5, Instant::now() + Duration::from_secs_f64(secs), true);
        if let Some(p) = r {
            let (got, p2) = solver::assign_sets(&inst, &p);
            let v = solver::make_valid(&inst, solver::Solution { n: got, placements: p2, strategy: "x".into() });
            println!("  -> n={} after make_valid", v.n);
        }
    }
}
