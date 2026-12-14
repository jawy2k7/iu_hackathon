use nest_core::{blf, io, lns, solver, verify};
use std::time::{Duration, Instant};
fn main() {
    let a: Vec<String> = std::env::args().collect();
    let inst = io::parse_input(&std::fs::read_to_string(&a[1]).unwrap()).unwrap();
    let target: usize = a[2].parse().unwrap();
    let secs: f64 = a[3].parse().unwrap();
    let extra = a.get(4).map(|s| s == "1").unwrap_or(false);
    let prep = blf::Prepared::new_with(&inst, 1.0, extra, 0);
    let t0 = Instant::now();
    let dl = t0 + Duration::from_secs_f64(secs);
    let mut s = lns::Lns::new(&inst, &prep, target, blf::Score::RightEdge, 12345, dl);
    eprintln!("start target {target} missing {} pieces, {:.0} mm2, {:.2}s", 0, s.missing_area(), t0.elapsed().as_secs_f64());
    let best = std::cell::Cell::new(target - 1);
    s.run(dl, &|| best.get(), &mut |pl| {
        let (n, pl) = solver::assign_sets(&inst, &pl);
        let bad = verify::validate(&inst, &pl, 5);
        eprintln!("FOUND n={n} at {:.2}s violations={} {:?}", t0.elapsed().as_secs_f64(), bad.len(), &bad[..bad.len().min(3)]);
        best.set(n);
    });
    eprintln!("end target {} missing {:.0} mm2 stats {:?}", s.target, s.missing_area(), s.stats);
}
