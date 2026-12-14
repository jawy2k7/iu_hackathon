use nest_core::{blf, io, raster::Grid, solver};
use std::time::{Duration, Instant};
fn main() {
    let a: Vec<String> = std::env::args().collect();
    let inst = io::parse_input(&std::fs::read_to_string(&a[1]).unwrap()).unwrap();
    let n: usize = a[2].parse().unwrap();
    let steps: usize = a[3].parse().unwrap();
    let prep = blf::Prepared::new_with(&inst, 1.0, false, 0);
    let fine = blf::Prepared::new_with(&inst, 1.0, true, steps);
    let dl = Instant::now() + Duration::from_secs(120);
    let order = blf::order_for(&inst, n, &|t| inst.pieces[t].area);
    let bp = blf::BlfParams { y_step: 1, score: blf::Score::RightEdge, compact: true };
    let mut grid = Grid::for_inst(&inst, prep.r, prep.h);
    let t = Instant::now();
    let mut placed = blf::run_on(&inst, &prep, &mut grid, &[], &order, &bp, 0, dl);
    let need: Vec<usize> = (0..inst.pieces.len()).map(|ty| n * inst.pieces[ty].qty - placed.iter().filter(|p| p.ty == ty).count()).collect();
    let miss: f64 = need.iter().enumerate().map(|(ty, &k)| k as f64 * inst.pieces[ty].area).sum();
    println!("blf n{n}: sets {} missing pieces {} area {:.0} ({:.1}s)", solver::assign_sets(&inst, &placed).0, need.iter().sum::<usize>(), miss, t.elapsed().as_secs_f64());
    let t = Instant::now();
    let mut types: Vec<usize> = (0..inst.pieces.len()).filter(|&ty| need[ty] > 0).collect();
    types.sort_by(|&x, &y| inst.pieces[y].area.partial_cmp(&inst.pieces[x].area).unwrap());
    let mut got = 0;
    for ty in types {
        for _ in 0..need[ty] {
            match blf::find_best(&inst, &fine, &grid, &fine.rasters[ty], &bp) {
                Some((ri, gx, gy)) => { let pr = &fine.rasters[ty][ri]; grid.place(pr, gx, gy); placed.push(blf::pose(&inst, &grid, pr, ty, gx, gy)); got += 1; }
                None => break,
            }
        }
    }
    println!("finish with {} rotations/type: placed {got} more -> sets {} ({:.1}s)", fine.rasters[0].len(), solver::assign_sets(&inst, &placed).0, t.elapsed().as_secs_f64());
}
