use nest_core::{blf, io, solver, verify};
use std::time::{Duration, Instant};
fn main() {
    let a: Vec<String> = std::env::args().collect();
    let inst = io::parse_input(&std::fs::read_to_string(&a[1]).unwrap()).unwrap();
    let prep = blf::Prepared::new_with(&inst, 1.0, false, 0);
    let order = blf::order_for(&inst, 9, &|t| inst.pieces[t].area);
    let pl = blf::run(&inst, &prep, &order, &blf::BlfParams { y_step: 1, score: blf::Score::RightEdge, compact: true }, 0, Instant::now() + Duration::from_secs(30));
    let (n, pl2) = solver::assign_sets(&inst, &pl);
    let bad = verify::validate(&inst, &pl2, 5);
    eprintln!("blf n={n} violations {:?}", bad);
}
