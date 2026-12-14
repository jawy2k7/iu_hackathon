//! CLI: `nest <input.json> -o out.json [--time 100] [--piece-id-style original|indexed] [--no-node-check]`
//!      `nest bound <input.json>... [--csv out.csv]`
use nest_core::{bounds, io, solver};
use std::path::{Path, PathBuf};
use std::process::Command;

fn usage() -> ! {
    eprintln!("usage: nest <input.json> -o out.json [--time 100] [--piece-id-style original|indexed] [--strategy auto|blf|grid|gls] [--threads N] [--ai on|off] [--pair on|off] [--sep on|off] [--fast-blf on|off] [--area-est on|off] [--jump-up on|off] [--contact on|off] [--finish on|off] [--lns on|off] [--no-node-check] [-v]\n       nest bound <input.json>... [--csv out.csv]\n       nest features <input.json>...");
    std::process::exit(2)
}

fn find_checker() -> Option<PathBuf> {
    if let Ok(p) = std::env::var("NEST_CHECKER") { return Some(PathBuf::from(p)); }
    let mut cands = vec![PathBuf::from("checker/check.mjs")];
    if let Ok(exe) = std::env::current_exe() {
        for anc in exe.ancestors().skip(1).take(4) { cands.push(anc.join("checker/check.mjs")); }
    }
    cands.into_iter().find(|p| p.exists())
}

/// Run the Node port of the web checker. Some(true/false) = verdict, None = could not run.
fn node_check(checker: &Path, input: &str, out_json: &str) -> Option<(bool, String)> {
    let tmp = std::env::temp_dir().join(format!("nest_{}_{}.json", std::process::id(), rand_suffix()));
    std::fs::write(&tmp, out_json).ok()?;
    let res = Command::new("node").arg(checker).arg(input).arg(&tmp).output().ok();
    let _ = std::fs::remove_file(&tmp);
    let res = res?;
    let s = String::from_utf8_lossy(&res.stdout).to_string();
    let v: serde_json::Value = serde_json::from_str(s.trim()).ok()?;
    Some((v.get("valid")?.as_bool()?, s))
}

fn rand_suffix() -> u128 { std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_nanos()).unwrap_or(0) }

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.is_empty() { usage(); }
    if args[0] == "features" {
        // features <files...> : CSV of the Rust AI features (training input for ai/train.py)
        println!("file,{}", nest_core::ai::FEATURE_NAMES.join(","));
        for f in &args[1..] {
            let text = std::fs::read_to_string(f).unwrap_or_else(|e| { eprintln!("{f}: {e}"); std::process::exit(2) });
            let inst = io::parse_input(&text).unwrap_or_else(|e| { eprintln!("{f}: {e}"); std::process::exit(2) });
            let x = nest_core::ai::features(&inst, solver::capped_n_ub(&inst));
            let name = Path::new(f).file_name().unwrap().to_string_lossy();
            println!("{name},{}", x.iter().map(|v| format!("{v}")).collect::<Vec<_>>().join(","));
        }
        return;
    }
    if args[0] == "bound" {
        let mut csv: Option<String> = None;
        let mut files = Vec::new();
        let mut i = 1;
        while i < args.len() {
            if args[i] == "--csv" { csv = args.get(i + 1).cloned(); i += 2; continue; }
            files.push(args[i].clone());
            i += 1;
        }
        let mut lines = vec!["file,n_ub,n_ub_area,n_ub_kerf,reason".to_string()];
        for f in &files {
            let text = std::fs::read_to_string(f).unwrap_or_else(|e| { eprintln!("{f}: {e}"); std::process::exit(2) });
            let inst = io::parse_input(&text).unwrap_or_else(|e| { eprintln!("{f}: {e}"); std::process::exit(2) });
            let b = bounds::bound(&inst);
            if csv.is_none() {
                println!("{}", serde_json::json!({"file": f, "n_ub": b.n_ub, "n_ub_area": b.n_ub_area, "n_ub_kerf": b.n_ub_kerf, "reason": b.reason}));
            }
            let name = Path::new(f).file_name().unwrap().to_string_lossy();
            lines.push(format!("{},{},{},{},{}", name, b.n_ub, b.n_ub_area, b.n_ub_kerf, b.reason));
        }
        if let Some(c) = csv { std::fs::write(&c, lines.join("\n") + "\n").expect("write csv"); }
        return;
    }
    let input = args[0].clone();
    let mut out = String::from("out.json");
    let mut params = solver::Params::default();
    let mut style = io::IdStyle::Original;
    let mut node = true;
    let mut i = 1;
    while i < args.len() {
        match args[i].as_str() {
            "-o" => { out = args[i + 1].clone(); i += 1; }
            "--time" => {
                let t: f64 = args[i + 1].parse().unwrap_or_else(|_| usage());
                params.time_soft = t;
                params.time_hard = t * 1.08;
                i += 1;
            }
            "--seed" => { params.seed = args[i + 1].parse().unwrap_or_else(|_| usage()); i += 1; }
            "--strategy" => { params.strategy = args[i + 1].clone(); i += 1; }
            s if s.starts_with("--piece-id-style") => {
                let v = if let Some(v) = s.strip_prefix("--piece-id-style=") { v.to_string() } else { i += 1; args[i].clone() };
                style = if v == "indexed" { io::IdStyle::Indexed } else { io::IdStyle::Original };
            }
            "--threads" => { params.threads = args[i + 1].parse().unwrap_or_else(|_| usage()); i += 1; }
            "--res" => { params.res = args[i + 1].parse().unwrap_or_else(|_| usage()); i += 1; }
            "--rot-steps" => { params.rot_steps = args[i + 1].parse().unwrap_or_else(|_| usage()); i += 1; }
            "--ai" => { params.ai = args[i + 1] == "on"; i += 1; }
            "--start-frac" => { params.start_frac = args[i + 1].parse().unwrap_or_else(|_| usage()); i += 1; }
            "--lattice-first" => params.lattice_first = true,
            "--jump-up" => { params.jump_up = match args[i + 1].as_str() { "on" => true, "off" => false, _ => usage() }; i += 1; }
            "--lns" => { params.lns = match args[i + 1].as_str() { "on" => true, "off" => false, _ => usage() }; i += 1; }
            "--finish" => { params.finish = match args[i + 1].as_str() { "on" => true, "off" => false, _ => usage() }; i += 1; }
            "--contact" => { params.contact = match args[i + 1].as_str() { "on" => true, "off" => false, _ => usage() }; i += 1; }
            "--area-est" => { params.area_est = match args[i + 1].as_str() { "on" => true, "off" => false, _ => usage() }; i += 1; }
            "--fast-blf" => { params.fast_blf = match args[i + 1].as_str() { "on" => true, "off" => false, _ => usage() }; i += 1; }
            "--sep" => { params.sep = match args[i + 1].as_str() { "on" => true, "off" => false, _ => usage() }; i += 1; }
            "--pair" => { params.pair = match args[i + 1].as_str() { "on" => true, "off" => false, _ => usage() }; i += 1; }
            "--no-node-check" => node = false,
            "-v" => params.verbose = true,
            _ => usage(),
        }
        i += 1;
    }
    let text = std::fs::read_to_string(&input).unwrap_or_else(|e| { eprintln!("{input}: {e}"); std::process::exit(2) });
    let inst = match io::parse_input(&text) {
        Ok(x) => x,
        Err(e) => {
            eprintln!("input error: {e}");
            std::fs::write(&out, "{\"placements\":[]}").ok();
            std::process::exit(1)
        }
    };
    let t0 = std::time::Instant::now();
    let min_length = inst.ext.objective == io::Objective::MinLength;
    let (mut sol, t_best) = if min_length {
        let (s, _) = solver::solve_min_length(&inst, &params);
        (s, 0.0)
    } else { solver::solve_timed(&inst, &params) };
    let search_s = t0.elapsed().as_secs_f64();
    let checker = if node { find_checker() } else { None };
    if node && checker.is_none() { eprintln!("warning: checker/check.mjs not found; relying on internal validator only"); }
    loop {
        let source = Path::new(&input).file_name().map(|s| s.to_string_lossy().to_string()).unwrap_or_default();
        let mut js = io::output_json(&inst, &sol.placements, style, &source);
        if min_length {
            // objective min_length: also report the fabric length used (max x over all pieces)
            let used = sol.placements.iter().map(|p| nest_core::verify::shape_of(&inst, p).bb.max_x).fold(0.0f64, f64::max);
            // insert textually so the 12-decimal vertex formatting of output_json is kept
            if let Some(rest) = js.strip_prefix('{') { js = format!("{{\"length\":{used:.6},{rest}"); }
        }
        let verdict = checker.as_ref().and_then(|c| node_check(c, &input, &js));
        match verdict {
            Some((true, _)) | None => {
                if verdict.is_none() && checker.is_some() { eprintln!("warning: node checker failed to run; relying on internal validator"); }
                std::fs::write(&out, &js).expect("write output");
                eprintln!("{}", serde_json::json!({"n": sol.n, "strategy": sol.strategy, "time_s": t0.elapsed().as_secs_f64(), "t_best": t_best, "search_s": search_s, "ai": params.ai, "check_cost": nest_core::verify::check_cost(&inst, &sol.placements), "node_checked": verdict.is_some()}));
                return;
            }
            Some((false, msg)) => {
                eprintln!("node checker rejected n={} ({}); falling back", sol.n, msg.chars().take(300).collect::<String>());
                if sol.n == 0 {
                    std::fs::write(&out, "{\"placements\":[]}").ok();
                    return;
                }
                // drop the highest set involved in a reported error (else the last set), then re-validate
                let mut k = sol.n - 1;
                if let Ok(v) = serde_json::from_str::<serde_json::Value>(msg.trim()) {
                    let mut ks: Vec<usize> = v["errors"].as_array().into_iter().flatten()
                        .flat_map(|e| e["placements"].as_array().cloned().unwrap_or_default())
                        .filter_map(|p| p.as_u64()).filter_map(|i| sol.placements.get(i as usize)).map(|p| p.set_id).collect();
                    ks.sort();
                    if let Some(&m) = ks.last() { k = m; }
                }
                sol = solver::make_valid(&inst, solver::drop_set(sol, k));
            }
        }
    }
}
