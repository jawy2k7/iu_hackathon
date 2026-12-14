//! Phase 7.1: optional input extensions (allowed_rotations, obstacles, demands, objective).
use nest_core::{io, solver, verify};
use serde_json::{json, Value};

fn base() -> Value {
    serde_json::from_str(&std::fs::read_to_string(format!("{}/../data/train/set_000000.json", env!("CARGO_MANIFEST_DIR"))).unwrap()).unwrap()
}

fn quick() -> solver::Params { solver::Params { time_soft: 3.0, time_hard: 3.3, threads: 2, ..Default::default() } }

#[test]
fn parse_extensions() {
    let mut v = base();
    v["allowed_rotations"] = json!([0, 180, 540]);
    v["obstacles"] = json!([[[10, 10], [20, 10], [20, 20]], {"vertices": [[100, 100], [200, 100], [200, 200]]}]);
    v["demands"] = json!({"sets": 4});
    v["objective"] = json!("min_length");
    let i = io::parse_input(&v.to_string()).unwrap();
    assert_eq!(i.pieces[0].allowed_rot.as_deref(), Some(&[0.0, 180.0][..]));
    assert_eq!(i.ext.obstacles.len(), 2);
    assert_eq!(i.ext.max_sets, Some(4));
    assert_eq!(i.ext.objective, io::Objective::MinLength);
    v["objective"] = json!("fastest");
    assert!(io::parse_input(&v.to_string()).is_err());
    // absent fields = qualification problem
    let j = io::parse_input(&base().to_string()).unwrap();
    assert!(j.pieces.iter().all(|p| p.allowed_rot.is_none()) && j.ext.obstacles.is_empty() && j.ext.max_sets.is_none());
}

#[test]
fn allowed_rotations_respected() {
    let mut v = base();
    v["allowed_rotations"] = json!([0, 180]);
    let i = io::parse_input(&v.to_string()).unwrap();
    let s = solver::solve(&i, &quick());
    assert!(s.n > 0);
    assert!(s.placements.iter().all(|p| p.rot == 0.0 || p.rot == 180.0), "rotations {:?}", s.placements.iter().map(|p| p.rot).collect::<Vec<_>>());
    assert!(verify::validate(&i, &s.placements, 10).is_empty());
    // a placement at 90° is reported
    let mut bad = s.placements.clone();
    bad[0].rot = 90.0;
    assert!(verify::validate(&i, &bad, 100).iter().any(|e| matches!(e, verify::Violation::RotationNotAllowed(0))));
}

#[test]
fn obstacles_avoided() {
    let mut v = base();
    v["obstacles"] = json!([[[1000, 200], [2500, 200], [2500, 1300], [1000, 1300]], [[4000, 0], [4300, 0], [4150, 900]]]);
    let i = io::parse_input(&v.to_string()).unwrap();
    let s = solver::solve(&i, &quick());
    assert!(s.n > 0);
    assert!(verify::validate(&i, &s.placements, 10).is_empty());
    // independent check: every vertex keeps ≥ g from the rectangle obstacle (axis-aligned distance)
    for p in &s.placements {
        for q in p.vertices(&i) {
            let dx = (1000.0 - q[0]).max(q[0] - 2500.0).max(0.0);
            let dy = (200.0 - q[1]).max(q[1] - 1300.0).max(0.0);
            assert!(dx.hypot(dy) >= 1.0 - 1e-9, "vertex {q:?} closer than g to the obstacle");
        }
    }
    // without obstacles the same layout would collide: the validator must flag a piece moved into it
    let mut bad = s.placements.clone();
    bad[0].x = 1500.0;
    bad[0].y = 500.0;
    assert!(verify::validate(&i, &bad, 100).iter().any(|e| matches!(e, verify::Violation::Obstacle(0))));
}

#[test]
fn demands_cap_sets() {
    let mut v = base();
    v["demands"] = json!({"sets": 3});
    let i = io::parse_input(&v.to_string()).unwrap();
    let s = solver::solve(&i, &quick());
    assert_eq!(s.n, 3);
    assert!(verify::validate(&i, &s.placements, 10).is_empty());
}

#[test]
fn min_length_shrinks_fabric() {
    let mut v = base();
    v["demands"] = json!(5);
    v["objective"] = json!("min_length");
    let i = io::parse_input(&v.to_string()).unwrap();
    let p = solver::Params { time_soft: 6.0, time_hard: 6.5, threads: 2, ..Default::default() };
    let (s, len) = solver::solve_min_length(&i, &p);
    assert_eq!(s.n, 5);
    assert!(verify::validate(&i, &s.placements, 10).is_empty());
    let area_lb = i.set_area() * 5.0 / i.w;
    assert!(len >= area_lb - 1e-6 && len < 0.6 * i.l, "length {len:.1} (area bound {area_lb:.1})");
    eprintln!("min_length: 5 sets in {len:.1} mm (area bound {area_lb:.1} mm)");
}

#[test]
fn output_has_piece_ref_for_web_upload() {
    let i = io::parse_input(&base().to_string()).unwrap();
    let s = solver::solve(&i, &quick());
    let js: Value = serde_json::from_str(&io::output_json(&i, &s.placements, io::IdStyle::Original, "set_000000.json")).unwrap();
    for (p, q) in js["placements"].as_array().unwrap().iter().zip(&s.placements) {
        assert_eq!(p["piece_id"], json!(i.pieces[q.ty].id));
        assert_eq!(p["piece_ref"], json!(format!("set_000000.json::{}", io::display_code(q.ty))));
    }
}

#[test]
fn slow_box_reserves_more_check_time() {
    // calibration speed ⇒ factor 1; 2× slower ⇒ 2; faster or degenerate ⇒ never below 1; absurd ⇒ capped at 10
    assert!((solver::slow_factor(2.187, 2.7e8) - 1.0).abs() < 0.01);
    assert!((solver::slow_factor(4.374, 2.7e8) - 2.0).abs() < 0.01);
    assert_eq!(solver::slow_factor(0.5, 2.7e8), 1.0);
    assert_eq!(solver::slow_factor(1.0, 0.0), 1.0);
    assert_eq!(solver::slow_factor(1e6, 1.0), 10.0);
    // a 2× slower box must push the search deadline earlier, but never below half the soft limit
    let est = 6.9;
    let d1 = solver::search_deadline(100.0, 108.0, est);
    let d2 = solver::search_deadline(100.0, 108.0, est * solver::slow_factor(4.374, 2.7e8));
    assert!(d2 < d1 - 8.0, "{d1} {d2}");
    assert!(d2 >= 50.0);
}
