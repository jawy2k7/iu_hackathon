use nest_core::geom::{self, Pt};
use nest_core::io;
use nest_core::raster::{Grid, PieceRaster};
use serde_json::Value;
use std::path::PathBuf;

fn root() -> PathBuf { PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..") }

fn train(i: usize) -> io::Instance {
    let p = root().join(format!("data/train/set_{:06}.json", i));
    io::parse_input(&std::fs::read_to_string(p).unwrap()).unwrap()
}

fn pts(v: &Value) -> Vec<Pt> { v.as_array().unwrap().iter().map(|q| [q[0].as_f64().unwrap(), q[1].as_f64().unwrap()]).collect() }

/// 10.000 random pairs: Rust geometry must agree with the Node port of the web checker.
#[test]
fn pairs_match_node_checker() {
    let fx = root().join("target/pairs_fixture.json");
    if !fx.exists() {
        let st = std::process::Command::new("node").arg(root().join("checker/gen_pair_fixture.mjs")).arg(&fx).arg("10000").arg("7")
            .status().expect("node required to generate fixture");
        assert!(st.success());
    }
    let cases: Value = serde_json::from_str(&std::fs::read_to_string(&fx).unwrap()).unwrap();
    let cases = cases.as_array().unwrap();
    assert_eq!(cases.len(), 10000);
    let mut bad = 0;
    for (i, c) in cases.iter().enumerate() {
        let a = pts(&c["a"]);
        let b = pts(&c["b"]);
        let inter = geom::polys_intersect(&a, &b);
        let ok = geom::gap_ok(&a, &b, 1.0 - 1e-6);
        let mut fail = inter != c["inter"].as_bool().unwrap() || ok != c["gap1"].as_bool().unwrap();
        if !inter {
            let d = geom::min_vertex_edge_dist(&a, &b);
            if (d - c["dmin"].as_f64().unwrap()).abs() > 1e-9 { fail = true; }
        }
        if fail {
            bad += 1;
            if bad < 5 { eprintln!("mismatch case {i}"); }
        }
    }
    assert_eq!(bad, 0, "{bad} mismatches");
}

#[test]
fn transform_matches_web_samples() {
    // checker/samples were produced by the Node port's transform
    let inst = train(0);
    let s: Value = serde_json::from_str(&std::fs::read_to_string(root().join("checker/samples/set_000000_original_id.json")).unwrap()).unwrap();
    for p in s["placements"].as_array().unwrap() {
        let ti = inst.pieces.iter().position(|t| t.id == p["piece_id"].as_str().unwrap()).unwrap();
        let t = &inst.pieces[ti];
        let v = geom::transform(&t.verts, t.centroid, t.radius, p["rotation"].as_f64().unwrap(), p["x"].as_f64().unwrap(), p["y"].as_f64().unwrap());
        for (a, b) in v.iter().zip(pts(&p["vertices"])) {
            assert!((a[0] - b[0]).abs() < 1e-9 && (a[1] - b[1]).abs() < 1e-9);
        }
    }
}

#[test]
fn centroid_and_radius() {
    let sq = vec![[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0]];
    assert_eq!(geom::area_centroid(&sq), [5.0, 5.0]);
    assert!((geom::max_radius(&sq, [5.0, 5.0]) - 50f64.sqrt()).abs() < 1e-12);
    // L-shape: area centroid ≠ vertex mean
    let l = vec![[0.0, 0.0], [20.0, 0.0], [20.0, 10.0], [10.0, 10.0], [10.0, 30.0], [0.0, 30.0]];
    let g = geom::area_centroid(&l);
    // pieces: [0,20]x[0,10] area 200 c(10,5); [0,10]x[10,30] area 200 c(5,20)
    assert!((g[0] - 7.5).abs() < 1e-12 && (g[1] - 12.5).abs() < 1e-12);
}

fn contains(outer: &[Pt], inner: &[Pt]) -> bool {
    inner.iter().all(|p| geom::point_in_poly(*p, outer) || geom::point_poly_dist(*p, outer) < 1e-9)
        && geom::area(outer) + 1e-9 >= geom::area(inner)
}

#[test]
fn simplify_outward_contains_original() {
    let mut total_before = 0;
    let mut total_after = 0;
    for i in 0..200 {
        for t in train(i).pieces {
            let s = geom::simplify_outward(&t.verts, 0.25);
            assert!(geom::is_simple(&s));
            assert!(contains(&s, &t.verts), "simplified polygon must contain original");
            // every simplified edge within 0.25 of the original boundary: check midpoints and ends
            for k in 0..s.len() {
                let a = s[k];
                let b = s[(k + 1) % s.len()];
                for f in [0.0, 0.25, 0.5, 0.75, 1.0] {
                    let q = [a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])];
                    let d = {
                        let n = t.verts.len();
                        (0..n).map(|j| { let u = t.verts[j]; let w = t.verts[(j + 1) % n]; geom::seg_dist2(q[0], q[1], u[0], u[1], w[0], w[1]) })
                            .fold(f64::INFINITY, f64::min).sqrt()
                    };
                    assert!(d <= 0.25 + 1e-9, "deviation {d}");
                }
            }
            total_before += t.verts.len();
            total_after += s.len();
        }
    }
    eprintln!("simplify: {total_before} -> {total_after} vertices");
    assert!(total_after < total_before);
}

#[test]
fn convex_decomposition_covers_polygon() {
    for i in 0..100 {
        for t in train(i).pieces {
            let parts = geom::convex_decompose(&t.verts);
            let a: f64 = parts.iter().map(|p| geom::area(p)).sum();
            assert!((a - t.area).abs() < 1e-6 * t.area.max(1.0), "area {a} vs {}", t.area);
            for p in &parts {
                let n = p.len();
                for k in 0..n {
                    let (x, y, z) = (p[k], p[(k + 1) % n], p[(k + 2) % n]);
                    let o = (y[0] - x[0]) * (z[1] - x[1]) - (y[1] - x[1]) * (z[0] - x[0]);
                    assert!(o >= -1e-9, "part not convex");
                }
            }
        }
    }
}

#[test]
fn bvh_query_matches_bruteforce() {
    let mut s = 12345u64;
    let mut r = || { s ^= s << 13; s ^= s >> 7; s ^= s << 17; (s >> 11) as f64 / (1u64 << 53) as f64 };
    let boxes: Vec<geom::BBox> = (0..500).map(|_| {
        let (x, y) = (r() * 6000.0, r() * 1500.0);
        geom::BBox { min_x: x, min_y: y, max_x: x + r() * 200.0, max_y: y + r() * 200.0 }
    }).collect();
    let bvh = geom::Bvh::build(&boxes);
    for q in &boxes[..50] {
        let mut got = Vec::new();
        bvh.query(q, 1.0, |i| got.push(i));
        got.sort();
        let want: Vec<usize> = (0..boxes.len()).filter(|&i| !boxes[i].separated(q, 1.0)).collect();
        assert_eq!(got, want);
    }
}

#[test]
fn min_width_rectangle() {
    let r = vec![[0.0, 0.0], [100.0, 0.0], [100.0, 30.0], [0.0, 30.0]];
    let (w, _) = geom::min_width(&r);
    assert!((w - 30.0).abs() < 1e-9);
}

/// Raster safety: if two rasters do not share a cell, the exact polygons are ≥ 1 mm apart.
#[test]
fn raster_disjoint_implies_gap() {
    let inst = train(3);
    let mut s = 99u64;
    let mut r = || { s ^= s << 13; s ^= s >> 7; s ^= s << 17; (s >> 11) as f64 / (1u64 << 53) as f64 };
    let h = 1.0;
    let rr = 0.5 + 0.5e-4;
    let mut tested = 0;
    for _ in 0..3000 {
        let ta = (r() * inst.pieces.len() as f64) as usize;
        let tb = (r() * inst.pieces.len() as f64) as usize;
        let (ra, rb) = (r() * 360.0, r() * 360.0);
        let pa = PieceRaster::new(&inst.pieces[ta], ra, rr, h);
        let pb = PieceRaster::new(&inst.pieces[tb], rb, rr, h);
        let mut g = Grid::new(3000.0, 1500.0, rr, h);
        let (xa, ya) = (400i64, 400i64);
        g.place(&pa, xa, ya);
        // put b somewhere near a's right/top boundary
        let xb = xa + (r() * pa.cw as f64) as i64 - (r() * pb.cw as f64 * 0.5) as i64 + 2;
        let yb = ya + (r() * pa.ch as f64) as i64 - (r() * pb.ch as f64 * 0.5) as i64;
        if !g.fits(&pb, xb, yb) { continue; }
        tested += 1;
        let world = |p: &PieceRaster, t: usize, rot: f64, x: i64, y: i64| -> Vec<Pt> {
            let pt = &inst.pieces[t];
            let o = g.cell_origin(x, y);
            geom::rotate_about(&pt.verts, pt.centroid, rot).iter().map(|q| [q[0] + p.off[0] + o[0], q[1] + p.off[1] + o[1]]).collect()
        };
        let a = world(&pa, ta, ra, xa, ya);
        let b = world(&pb, tb, rb, xb, yb);
        assert!(geom::gap_ok(&a, &b, 1.0), "raster said disjoint but polygons closer than 1mm");
    }
    eprintln!("raster pairs tested: {tested}");
    assert!(tested > 200);
}

#[test]
fn find_x_is_minimal() {
    // after placing some pieces, find_x must return the smallest feasible X (compare with brute force)
    let inst = train(5);
    let h = 1.0;
    let rr = 0.50005;
    let mut g = Grid::new(1500.0, 600.0, rr, h);
    let rs: Vec<PieceRaster> = inst.pieces.iter().map(|p| PieceRaster::new(p, 30.0, rr, h)).collect();
    let mut placed = 0;
    for (k, p) in rs.iter().enumerate().cycle().take(40) {
        let _ = k;
        let Some((ylo, yhi)) = g.y_range(p, 600.0) else { continue };
        let Some((xlo, xhi)) = g.x_range(p, 1500.0) else { continue };
        let y = ylo + ((placed * 37) as i64 % (yhi - ylo + 1));
        let fx = g.find_x(p, y, xlo, xhi);
        let brute = (xlo..=xhi).find(|&x| g.fits(p, x, y));
        assert_eq!(fx, brute);
        if let Some(x) = fx { g.place(p, x, y); placed += 1; }
    }
    assert!(placed > 5);
}

#[test]
fn bounds_sane() {
    for i in 0..50 {
        let inst = train(i);
        let b = nest_core::bounds::bound(&inst);
        assert!(b.n_ub <= b.n_ub_area);
        assert!(b.n_ub >= 1);
    }
}

#[test]
fn grid_strategy_valid_and_checker_agrees() {
    for i in [0usize, 1, 2] {
        let inst = train(i);
        let p = nest_core::solver::Params { time_soft: 3.0, time_hard: 4.0, ..Default::default() };
        let sol = nest_core::solver::solve(&inst, &p);
        assert!(sol.n >= 1);
        assert!(nest_core::verify::validate(&inst, &sol.placements, 10).is_empty());
    }
}
