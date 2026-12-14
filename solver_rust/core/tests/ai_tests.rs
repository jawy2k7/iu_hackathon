use nest_core::{ai, io, solver};

fn inst(p: &str) -> io::Instance {
    io::parse_input(&std::fs::read_to_string(format!("{}/../{p}", env!("CARGO_MANIFEST_DIR"))).unwrap()).unwrap()
}

#[test]
fn features_finite_and_sized() {
    for f in ["data/train/set_000000.json", "data/train/set_000123.json", "data/stress/stress_circles_only.json", "data/stress/stress_mixed_circle_concave.json", "data/stress/stress_poly256.json", "data/synth/synth_000000.json"] {
        let path = format!("{}/../{f}", env!("CARGO_MANIFEST_DIR"));
        if !std::path::Path::new(&path).exists() { continue; }
        let i = inst(f);
        let x = ai::features(&i, solver::capped_n_ub(&i));
        assert_eq!(x.len(), ai::FEATURE_NAMES.len());
        assert!(x.iter().all(|v| v.is_finite()), "{f}: {x:?}");
    }
}

#[test]
fn tree_eval_matches_hand_computation() {
    let names: Vec<String> = ai::FEATURE_NAMES.iter().map(|s| format!("\"{s}\"")).collect();
    // one stump on feature 2 (n_ub) at 10: left leaf 0.1, right leaf −0.2; second tree a single leaf 0.05
    let js = format!(r#"{{"name":"t","objective":"regression","features":[{}],"base":0.5,
        "trees":[{{"f":[2,-1,-1],"t":[10,0,0],"l":[1,-1,-1],"r":[2,-1,-1],"v":[0,0.1,-0.2]}},
                 {{"f":[-1],"t":[0],"l":[-1],"r":[-1],"v":[0.05]}}]}}"#, names.join(","));
    let m = ai::Model::from_json(&js).unwrap();
    let mut x = vec![0.0; ai::FEATURE_NAMES.len()];
    x[2] = 10.0;
    assert!((m.predict(&x) - 0.65).abs() < 1e-12);
    x[2] = 10.5;
    assert!((m.predict(&x) - 0.35).abs() < 1e-12);
    // corrupt node index is rejected
    assert!(ai::Model::from_json(&js.replace("\"l\":[1,-1,-1]", "\"l\":[7,-1,-1]")).is_err());
}

#[test]
fn embedded_models_load() {
    assert!(ai::m1().is_some());
    assert!(ai::m2().is_some());
    let i = inst("data/train/set_000000.json");
    let a = ai::advise(&i, solver::capped_n_ub(&i));
    assert!(a.start_frac >= 0.3 && a.start_frac <= 1.0);
}

#[test]
fn embedded_models_match_python_predictions() {
    // ai/train.py stores LightGBM's own predictions for a few files; the Rust evaluator must agree.
    for (name, src, m) in [("m1", include_str!("../../ai/models/m1.json"), ai::m1().unwrap()), ("m2", include_str!("../../ai/models/m2.json"), ai::m2().unwrap())] {
        let v: serde_json::Value = serde_json::from_str(src).unwrap();
        for c in v["checks"].as_array().into_iter().flatten() {
            let f = c["file"].as_str().unwrap();
            let dir = if f.starts_with("synth_") { "data/synth" } else { "data/train" };
            let i = inst(&format!("{dir}/{f}"));
            let p = m.predict(&ai::features(&i, solver::capped_n_ub(&i)));
            assert!((p - c["pred"].as_f64().unwrap()).abs() < 1e-9, "{name} {f}: rust {p} vs python {}", c["pred"]);
        }
    }
}

#[test]
fn search_deadline_reserves_check_time() {
    // small layouts: soft limit unchanged
    assert_eq!(solver::search_deadline(100.0, 108.0, 0.2), 100.0);
    // 2.600 × 256-gon layouts (~7 s Node check): search stops early so search + check ≤ hard
    let d = solver::search_deadline(100.0, 108.0, 7.0);
    assert!(d + 7.0 * 1.25 <= 108.0 - 0.5 + 1e-9 && d < 100.0);
    // never below half the soft limit
    assert_eq!(solver::search_deadline(10.0, 10.8, 50.0), 5.0);
}

#[test]
fn big_poly_layout_stops_early_for_the_check() {
    // poly256 synth file: the final Node check needs seconds, so the search must stop well before the soft limit
    let i = inst("data/synth/synth_000196.json");
    assert!(solver::node_check_estimate_dense(&i, solver::capped_n_ub(&i)) > 5.0);
    let p = solver::Params { time_soft: 12.0, time_hard: 12.96, threads: 1, ..Default::default() };
    let t = std::time::Instant::now();
    let (sol, _) = solver::solve_timed(&i, &p);
    let search = t.elapsed().as_secs_f64();
    assert!(sol.n > 0);
    assert!(search < 12.0, "search {search:.2}s");
    // ordinary garment file: no reservation
    let j = inst("data/train/set_000000.json");
    assert!(solver::node_check_estimate_dense(&j, solver::capped_n_ub(&j)) < 1.0);
}
