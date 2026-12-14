use nest_core::{blf, io, solver, verify};
use std::path::PathBuf;
use std::time::{Duration, Instant};

fn train(i: usize) -> io::Instance {
    let p = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join(format!("../data/train/set_{:06}.json", i));
    io::parse_input(&std::fs::read_to_string(p).unwrap()).unwrap()
}

/// Every piece the BLF places must be exactly valid (raster is conservative).
#[test]
fn blf_raw_placements_are_valid() {
    for i in [0usize, 1, 7] {
        let inst = train(i);
        let prep = blf::Prepared::new(&inst, 1.0, true);
        let order = blf::order_for(&inst, 10, &|t| inst.pieces[t].area);
        let placed = blf::run(&inst, &prep, &order, &blf::BlfParams { y_step: 1, score: blf::Score::RightEdge, compact: true }, 0, Instant::now() + Duration::from_secs(60));
        assert!(!placed.is_empty());
        let mut placed = placed;
        // web false positives (exactly parallel edges) are repaired by a tiny rotation; anything else is a bug
        for _ in 0..3 {
            let errs = verify::validate(&inst, &placed, 100000);
            for e in errs { if let verify::Violation::Gap(_, b) = e { solver::repair_parallel(&inst, &mut placed, b); } }
        }
        let errs: Vec<_> = verify::validate(&inst, &placed, 5).into_iter().filter(|e| !matches!(e, verify::Violation::IncompleteKit(_))).collect();
        if !errs.is_empty() { eprintln!("{:?}\n{:?}", placed[0], placed[1]); }
        assert!(errs.is_empty(), "file {i}: {:?}", errs);
    }
}

/// BLF must beat the trivial grid strategy.
#[test]
fn blf_beats_grid() {
    let inst = train(0);
    let g = solver::grid_strategy(&inst, 100);
    let p = solver::Params { time_soft: 10.0, time_hard: 12.0, ..Default::default() };
    let s = solver::solve(&inst, &p);
    assert!(verify::validate(&inst, &s.placements, 5).is_empty());
    assert!(s.n > g.n, "blf {} vs grid {}", s.n, g.n);
}

/// Lattice blocks: placements valid (after the parallel-edge repair) and density of p2 ≥ p1 for a pair-friendly shape.
#[test]
fn lattice_raw_placements_are_valid() {
    use nest_core::lattice;
    for i in [0usize, 902] {
        let inst = train(i);
        let prep = blf::Prepared::new(&inst, 1.0, false);
        let motifs: Vec<Vec<lattice::Motif>> = (0..inst.pieces.len()).map(|t| lattice::motifs_for(&inst, &prep, t)).collect();
        assert!(motifs.iter().all(|m| !m.is_empty()));
        for m in &motifs { assert!(m[0].density > 0.3 && m[0].density <= 1.0, "density {}", m[0].density); }
        let mut placed = lattice::run(&inst, &prep, &motifs, 8, 0.7, 0, 0, Instant::now() + Duration::from_secs(60));
        assert!(placed.len() > 50);
        for _ in 0..3 {
            for e in verify::validate(&inst, &placed, 100000) { if let verify::Violation::Gap(_, b) = e { solver::repair_parallel(&inst, &mut placed, b); } }
        }
        let errs: Vec<_> = verify::validate(&inst, &placed, 5).into_iter().filter(|e| !matches!(e, verify::Violation::IncompleteKit(_))).collect();
        assert!(errs.is_empty(), "file {i}: {:?}", errs);
    }
}

/// Coarse-to-fine BLF (y step 2 + refinement around the best rows): exactly valid, and on a garment file it
/// places at least 95 % as many pieces as the full scan.
#[test]
fn coarse_y_blf_is_valid_and_close() {
    for i in [0usize, 7, 902] {
        let inst = train(i);
        let prep = blf::Prepared::new(&inst, 1.0, true);
        let order = blf::order_for(&inst, 12, &|t| inst.pieces[t].area);
        let run = |ys| blf::run(&inst, &prep, &order, &blf::BlfParams { y_step: ys, score: blf::Score::LeftEdge, compact: true }, 0, Instant::now() + Duration::from_secs(60));
        let (fine, mut coarse) = (run(1), run(2));
        assert!(coarse.len() * 100 >= fine.len() * 95, "file {i}: coarse {} vs fine {}", coarse.len(), fine.len());
        for _ in 0..3 { for e in verify::validate(&inst, &coarse, 100000) { if let verify::Violation::Gap(_, b) = e { solver::repair_parallel(&inst, &mut coarse, b); } } }
        let errs: Vec<_> = verify::validate(&inst, &coarse, 5).into_iter().filter(|e| !matches!(e, verify::Violation::IncompleteKit(_))).collect();
        assert!(errs.is_empty(), "file {i}: {:?}", errs);
    }
}

#[test]
fn failed_climb_jumps_to_area_estimate() {
    use nest_core::solver::next_after_fail;
    // 38 sets tried, 82 % of their area placed: next try is 31, not 37
    assert_eq!(next_after_fail(38, 0.82, 1, 12, true), 31);
    // never below best + 1
    assert_eq!(next_after_fail(38, 0.10, 1, 20, true), 21);
    // without the estimate: plain galloping step
    assert_eq!(next_after_fail(38, 0.82, 4, 12, false), 34);
    // estimate never moves up
    assert_eq!(next_after_fail(38, 0.99, 2, 12, true), 36);
}

#[test]
fn successful_climb_jumps_by_used_length() {
    use nest_core::solver::next_after_success;
    // 16 sets in 4800 of 6000 mm: next try is 20, not 17
    assert_eq!(next_after_success(16, 4800.0, 6000.0, true), 20);
    // nearly full: plain +1
    assert_eq!(next_after_success(17, 5950.0, 6000.0, true), 18);
    // switched off
    assert_eq!(next_after_success(16, 4800.0, 6000.0, false), 17);
}

/// `Score::Contact` and the x-window of `find_best_in` keep the raster conservative: after the same
/// parallel-edge repair as plain BLF, every piece is exactly valid.
#[test]
fn contact_score_placements_are_valid() {
    for i in [0usize, 7] {
        let inst = train(i);
        let prep = blf::Prepared::new(&inst, 1.0, true);
        let order = blf::order_for(&inst, 8, &|t| inst.pieces[t].area);
        let mut placed = blf::run(&inst, &prep, &order, &blf::BlfParams { y_step: 1, score: blf::Score::Contact, compact: true }, 0, Instant::now() + Duration::from_secs(60));
        assert!(placed.len() >= order.len() / 2, "file {i}: contact placed only {} of {}", placed.len(), order.len());
        for _ in 0..3 {
            for e in verify::validate(&inst, &placed, 100000) { if let verify::Violation::Gap(_, b) = e { solver::repair_parallel(&inst, &mut placed, b); } }
        }
        let errs: Vec<_> = verify::validate(&inst, &placed, 5).into_iter().filter(|e| !matches!(e, verify::Violation::IncompleteKit(_))).collect();
        assert!(errs.is_empty(), "file {i}: {:?}", errs);
    }
}

/// `--contact on` still returns an exactly valid layout with at least the grid's sets.
#[test]
fn solve_with_contact_is_valid() {
    let inst = train(7);
    let g = solver::grid_strategy(&inst, 100);
    let p = solver::Params { time_soft: 8.0, time_hard: 9.0, threads: 1, contact: true, ..Default::default() };
    let s = solver::solve(&inst, &p);
    assert!(verify::validate(&inst, &s.placements, 5).is_empty());
    assert!(s.n >= g.n);
}

/// Ruin and recreate never increases the missing area, and a found layout is repairable to exact validity.
#[test]
fn lns_moves_never_increase_missing_area() {
    let inst = train(7);
    let prep = blf::Prepared::new(&inst, 1.0, false);
    let dl = Instant::now() + Duration::from_secs(20);
    let mut s = nest_core::lns::Lns::new(&inst, &prep, 30, blf::Score::RightEdge, 9, dl);
    let mut last = s.missing_area();
    for _ in 0..40 {
        s.step(dl);
        assert!(s.missing_area() <= last + 1e-6);
        last = s.missing_area();
    }
    let mut pl = s.placements();
    for _ in 0..3 {
        for e in verify::validate(&inst, &pl, 100000) { if let verify::Violation::Gap(_, b) = e { solver::repair_parallel(&inst, &mut pl, b); } }
    }
    let errs: Vec<_> = verify::validate(&inst, &pl, 5).into_iter().filter(|e| !matches!(e, verify::Violation::IncompleteKit(_))).collect();
    assert!(errs.is_empty(), "{:?}", errs);
}

/// The finisher (5° rotations for the pieces still missing) only adds pieces, keeps the raster
/// conservative, and on set_000926 at 33 sets places some of the small pieces BLF left out.
#[test]
fn finisher_adds_missing_pieces_validly() {
    let inst = train(926);
    let prep = blf::Prepared::new_with(&inst, 1.0, false, 0);
    let fine = blf::Prepared::new_with(&inst, 1.0, true, solver::FINISH_STEPS);
    let dl = Instant::now() + Duration::from_secs(120);
    let order = blf::order_for(&inst, 33, &|t| inst.pieces[t].area);
    let bp = blf::BlfParams { y_step: 1, score: blf::Score::RightEdge, compact: true };
    let mut grid = nest_core::raster::Grid::for_inst(&inst, prep.r, prep.h);
    let mut placed = blf::run_on(&inst, &prep, &mut grid, &[], &order, &bp, 0, dl);
    let before = placed.len();
    let got = solver::finish(&inst, &fine, &mut grid, &mut placed, 33, dl);
    assert_eq!(placed.len(), before + got);
    assert!(got > 0, "finisher placed nothing");
    for _ in 0..3 {
        for e in verify::validate(&inst, &placed, 100000) { if let verify::Violation::Gap(_, b) = e { solver::repair_parallel(&inst, &mut placed, b); } }
    }
    let errs: Vec<_> = verify::validate(&inst, &placed, 5).into_iter().filter(|e| !matches!(e, verify::Violation::IncompleteKit(_))).collect();
    assert!(errs.is_empty(), "{:?}", errs);
}

/// A bar longer than the fabric only fits tilted (6150 x 20 on 6000 x 1500: about 12.4°–14.1°). Axis angles and
/// hull-edge angles never find it, so `candidate_rotations` must add an angle where the rotated box fits.
/// (Case s06 of the team's stress set, jawy2k7/iu_hackathon.)
#[test]
fn long_bar_gets_a_fitting_tilt() {
    let inst = io::parse_input(r#"{"L":6000,"W":1500,"pieces":[{"id":"Bar","quantity":1,"vertices":[[0,0],[6150,0],[6150,20],[0,20]]}]}"#).unwrap();
    let rots = blf::candidate_rotations(&inst, 0, false, 0);
    assert!(rots.len() > 4, "no extra tilt: {rots:?}");
    let s = solver::solve(&inst, &solver::Params { time_soft: 6.0, time_hard: 7.0, threads: 1, ..Default::default() });
    assert!(verify::validate(&inst, &s.placements, 5).is_empty());
    assert!(s.n >= 1, "the tilted bar must give at least one set");
}

/// Thousands of tiny triangles: nearly every 180°-rotated copy shares a parallel edge with a neighbour, so
/// `make_valid` repairs hundreds of pairs. It must stay near the search deadline (it took 108 s on
/// `--time 30` before the shapes were built once per round).
#[test]
fn many_tiny_pieces_finish_near_the_deadline() {
    let inst = io::parse_input(r#"{"L":6000,"W":1500,"pieces":[{"id":"Tri","quantity":1,"vertices":[[0,0],[50,0],[10,30]]}]}"#).unwrap();
    let t = Instant::now();
    let s = solver::solve(&inst, &solver::Params { time_soft: 6.0, time_hard: 6.5, threads: 2, ..Default::default() });
    assert!(t.elapsed().as_secs_f64() < 12.0, "took {:.1}s", t.elapsed().as_secs_f64());
    assert!(s.n > 1000);
    assert!(verify::validate(&inst, &s.placements, 5).is_empty());
}
