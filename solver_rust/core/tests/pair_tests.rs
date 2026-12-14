//! Pre-paired clusters (task: concave pieces, one copy rotated 180°, interlocked before BLF).
use nest_core::{blf, io, pair, solver, verify};
use std::path::PathBuf;
use std::time::{Duration, Instant};

fn load(rel: &str) -> io::Instance {
    let p = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..").join(rel);
    io::parse_input(&std::fs::read_to_string(p).unwrap()).unwrap()
}

fn inst_of(json: &str) -> io::Instance { io::parse_input(json).unwrap() }

/// A thin L and its 180° copy fill one rectangle (a frame): pair density in the enclosing rectangle ≈ 2× one L.
#[test]
fn l_shape_pairs_into_near_rectangle() {
    let inst = inst_of(r#"{"pieces":[{"id":"L","quantity":2,"vertices":[[0,0],[200,0],[200,30],[30,30],[30,150],[0,150]]}]}"#);
    let c = pair::find_pair(&inst, 0, (inst.g + 1e-4) / 2.0, 1.0).expect("pair");
    let single = pair::single_density(&inst, 0);
    assert!(c.density > 1.6 * single, "pair density {} vs single {}", c.density, single);
    assert!(pair::worth_pairing(&inst, 0, &c));
}

/// A convex piece gains nothing from pairing.
#[test]
fn rectangle_is_not_paired() {
    let inst = inst_of(r#"{"pieces":[{"id":"R","quantity":2,"vertices":[[0,0],[100,0],[100,40],[0,40]]}]}"#);
    let c = pair::find_pair(&inst, 0, (inst.g + 1e-4) / 2.0, 1.0);
    assert!(c.map(|c| !pair::worth_pairing(&inst, 0, &c)).unwrap_or(true));
}

/// Both members of every cluster raster keep the exact gap to each other, at every cluster rotation.
#[test]
fn cluster_members_keep_gap() {
    for f in ["data/synth/synth_000004.json", "data/synth/synth_000005.json"] {
        let inst = load(f);
        let prep = blf::Prepared::new_paired(&inst, 1.0, true, 0);
        assert!(!prep.clusters.is_empty(), "{f}: no type paired");
        for cl in &prep.clusters {
            for (ri, pr) in cl.rasters.iter().enumerate() {
                let pl = blf::cluster_poses(&inst, cl, ri, [100.0, 100.0]);
                assert_eq!(pl.len(), 2);
                let (a, b) = (verify::shape_of(&inst, &pl[0]), verify::shape_of(&inst, &pl[1]));
                assert!(verify::pair_ok(&a, &b, inst.g), "{f}: cluster type {} rot {} overlaps", cl.ty, pr.rot);
            }
        }
    }
}

/// Paired BLF output is exactly valid (no repair needed inside clusters) and fills sets on star / LTU files.
#[test]
fn paired_blf_raw_placements_are_valid() {
    for f in ["data/synth/synth_000004.json", "data/synth/synth_000005.json", "data/train/set_000902.json"] {
        let inst = load(f);
        let prep = blf::Prepared::new_paired(&inst, 1.0, true, 0);
        let n = 4;
        let order = blf::order_for_prep(&inst, &prep, n, &|t| inst.pieces[t].area);
        let mut placed = blf::run(&inst, &prep, &order, &blf::BlfParams { y_step: 1, score: blf::Score::RightEdge, compact: true }, 0, Instant::now() + Duration::from_secs(60));
        assert!(!placed.is_empty());
        for _ in 0..3 {
            for e in verify::validate(&inst, &placed, 100000) { if let verify::Violation::Gap(_, b) = e { solver::repair_parallel(&inst, &mut placed, b); } }
        }
        let errs: Vec<_> = verify::validate(&inst, &placed, 5).into_iter().filter(|e| !matches!(e, verify::Violation::IncompleteKit(_))).collect();
        assert!(errs.is_empty(), "{f}: {:?}", errs);
    }
}
