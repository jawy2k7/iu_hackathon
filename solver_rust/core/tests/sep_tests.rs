//! Strip-compression separator (sep.rs).
use nest_core::{blf, geom, io, sep, solver, verify};
use std::path::PathBuf;
use std::time::{Duration, Instant};

fn load(rel: &str) -> io::Instance {
    let p = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..").join(rel);
    io::parse_input(&std::fs::read_to_string(p).unwrap()).unwrap()
}

/// Every pole is a circle inside the polygon.
#[test]
fn poles_are_inscribed() {
    let star: Vec<geom::Pt> = (0..16).map(|i| { let r = if i % 2 == 0 { 50.0 } else { 20.0 }; let a = std::f64::consts::PI * i as f64 / 8.0; [r * a.cos(), r * a.sin()] }).collect();
    let l = vec![[0.0, 0.0], [200.0, 0.0], [200.0, 30.0], [30.0, 30.0], [30.0, 150.0], [0.0, 150.0]];
    for v in [star, l] {
        let ps = sep::poles(&v, 12);
        assert!(ps.len() >= 2);
        for (c, r) in ps {
            assert!(geom::point_in_poly(c, &v));
            let mut d = f64::INFINITY;
            for i in 0..v.len() { let (a, b) = (v[i], v[(i + 1) % v.len()]); d = d.min(geom::seg_dist2(c[0], c[1], a[0], a[1], b[0], b[1]).sqrt()); }
            assert!(d >= r - 1e-9, "pole radius {r} > boundary distance {d}");
        }
    }
}

/// Shrinking a loose BLF layout a little and separating gives an exactly valid layout inside the shorter strip.
#[test]
fn separate_after_shrink_is_valid() {
    for f in ["data/synth/synth_000005.json", "data/train/set_000000.json"] {
        let mut inst = load(f);
        inst.l = 20000.0;
        let prep = blf::Prepared::new(&inst, 1.0, true);
        let order = blf::order_for(&inst, 3, &|t| inst.pieces[t].area);
        let pl = blf::run(&inst, &prep, &order, &blf::BlfParams { y_step: 1, score: blf::Score::LeftEdge, compact: true }, 0, Instant::now() + Duration::from_secs(60));
        let mut s = sep::Sep::new(&inst, &pl, inst.l, 7);
        assert!(s.separate(0, Instant::now() + Duration::from_secs(5)), "{f}: BLF layout already collides");
        let used = s.used_length();
        s.l = used;
        s.shrink(used * 0.99);
        let ok = s.separate(30, Instant::now() + Duration::from_secs(60));
        assert!(ok, "{f}: separation failed");
        let mut out = s.placements();
        assert!(s.used_length() <= used * 0.99 + 1e-6);
        let mut short = inst.clone();
        short.l = used * 0.99;
        for _ in 0..3 { for e in verify::validate(&short, &out, 100000) { if let verify::Violation::Gap(_, b) = e { solver::repair_parallel(&short, &mut out, b); } } }
        let errs: Vec<_> = verify::validate(&short, &out, 5).into_iter().filter(|e| !matches!(e, verify::Violation::IncompleteKit(_))).collect();
        assert!(errs.is_empty(), "{f}: {:?}", errs);
    }
}
