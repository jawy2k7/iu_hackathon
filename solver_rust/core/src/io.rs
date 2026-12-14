//! Input parsing (same defaults and cleaning as the web) and output writing.
use crate::geom::{self, Pt};
use serde_json::{json, Value};

#[derive(Clone, Debug)]
pub struct PieceType {
    pub id: String,
    pub qty: usize,
    /// cleaned vertices as given (web order), empty for circles
    pub verts: Vec<Pt>,
    pub circle: Option<f64>,
    pub centroid: Pt,
    pub radius: f64,
    pub area: f64,
    pub perimeter: f64,
    /// Phase 7 extension: allowed rotations (degrees in [0,360)); None = free rotation
    pub allowed_rot: Option<Vec<f64>>,
}

#[derive(Clone, Debug)]
pub struct Instance {
    pub l: f64,
    pub w: f64,
    pub g: f64,
    pub pieces: Vec<PieceType>,
    /// Phase 7 extensions (all optional in the input; defaults = qualification-round problem)
    pub ext: Extensions,
}

/// Optional input fields for the final round (docs/FINAL_PLAYBOOK.md):
/// `allowed_rotations` (global or per piece), `obstacles` (fabric defects, keep ≥ g away),
/// `demands` (`{"sets": k}` or a number: at most k sets are wanted), `objective` (`"max_sets"` | `"min_length"`).
#[derive(Clone, Debug, Default)]
pub struct Extensions {
    pub obstacles: Vec<Vec<Pt>>,
    pub max_sets: Option<usize>,
    pub objective: Objective,
}

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub enum Objective {
    #[default]
    MaxSets,
    /// place `max_sets` (or as many as possible) sets using the shortest fabric length
    MinLength,
}

impl Instance {
    pub fn set_area(&self) -> f64 { self.pieces.iter().map(|p| p.qty as f64 * p.area).sum() }
    pub fn pieces_per_set(&self) -> usize { self.pieces.iter().map(|p| p.qty).sum() }
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Placement {
    pub ty: usize,
    pub set_id: usize,
    pub rot: f64,
    pub x: f64,
    pub y: f64,
}

impl Placement {
    /// World vertices with the web convention (empty for circles).
    pub fn vertices(&self, inst: &Instance) -> Vec<Pt> {
        let p = &inst.pieces[self.ty];
        if p.circle.is_some() { return vec![]; }
        geom::transform(&p.verts, p.centroid, p.radius, self.rot, self.x, self.y)
    }
}

pub fn parse_input(text: &str) -> Result<Instance, String> {
    let v: Value = serde_json::from_str(text).map_err(|e| format!("bad json: {e}"))?;
    let l = v.get("L").and_then(|x| x.as_f64()).unwrap_or(6000.0);
    let w = v.get("W").and_then(|x| x.as_f64()).unwrap_or(1500.0);
    let g = v.get("g").and_then(|x| x.as_f64()).unwrap_or(1.0);
    let arr = v.get("pieces").and_then(|x| x.as_array()).ok_or("pieces missing")?;
    let rot_list = |x: Option<&Value>| -> Result<Option<Vec<f64>>, String> {
        let Some(x) = x else { return Ok(None) };
        if x.is_null() { return Ok(None); }
        let a = x.as_array().ok_or("allowed_rotations must be an array")?;
        let mut out: Vec<f64> = Vec::new();
        for r in a {
            let d = geom::norm_deg(r.as_f64().ok_or("bad rotation")?);
            if !out.iter().any(|&o| (o - d).abs() < 1e-9) { out.push(d); }
        }
        if out.is_empty() { return Err("allowed_rotations is empty".into()); }
        Ok(Some(out))
    };
    let global_rot = rot_list(v.get("allowed_rotations"))?;
    if arr.is_empty() { return Err("no pieces".into()); }
    let mut pieces = Vec::new();
    for p in arr {
        let id = match p.get("id") {
            Some(Value::String(s)) => s.clone(),
            Some(x) => x.to_string(),
            None => return Err("piece id missing".into()),
        };
        let qty = p.get("quantity").or_else(|| p.get("count")).and_then(|x| x.as_u64()).unwrap_or(1) as usize;
        let is_circle = p.get("radius").map(|r| !r.is_null()).unwrap_or(false) || p.get("shape").and_then(|s| s.as_str()) == Some("circle");
        if is_circle {
            let r = p.get("radius").and_then(|x| x.as_f64()).ok_or("radius missing")?;
            let x0 = p.get("x0").and_then(|x| x.as_f64()).unwrap_or(0.0);
            let y0 = p.get("y0").and_then(|x| x.as_f64()).unwrap_or(0.0);
            pieces.push(PieceType {
                id, qty, verts: vec![], circle: Some(r), centroid: [x0 + r, y0 + r], radius: r,
                area: std::f64::consts::PI * r * r, perimeter: 2.0 * std::f64::consts::PI * r, allowed_rot: None,
            });
            continue;
        }
        let raw = p.get("vertices").and_then(|x| x.as_array()).ok_or("vertices missing")?;
        let mut verts: Vec<Pt> = Vec::with_capacity(raw.len());
        for q in raw {
            let a = q.as_array().ok_or("bad vertex")?;
            let x = a.first().and_then(|x| x.as_f64()).ok_or("bad vertex")?;
            let y = a.get(1).and_then(|x| x.as_f64()).ok_or("bad vertex")?;
            if verts.last().map(|l: &Pt| l[0] == x && l[1] == y).unwrap_or(false) { continue; }
            verts.push([x, y]);
        }
        if verts.len() > 1 && verts[0] == verts[verts.len() - 1] { verts.pop(); }
        if verts.len() < 3 { return Err(format!("piece {id}: <3 vertices")); }
        let centroid = geom::area_centroid(&verts);
        let radius = geom::max_radius(&verts, centroid);
        let area = geom::area(&verts);
        let perimeter = geom::perimeter(&verts);
        let allowed_rot = rot_list(p.get("allowed_rotations"))?.or_else(|| global_rot.clone());
        pieces.push(PieceType { id, qty, verts, circle: None, centroid, radius, area, perimeter, allowed_rot });
    }
    let mut ext = Extensions::default();
    if let Some(obs) = v.get("obstacles").and_then(|x| x.as_array()) {
        for o in obs {
            let raw = o.get("vertices").unwrap_or(o).as_array().ok_or("bad obstacle")?;
            let mut poly: Vec<Pt> = Vec::new();
            for q in raw {
                let a = q.as_array().ok_or("bad obstacle vertex")?;
                poly.push([a.first().and_then(|x| x.as_f64()).ok_or("bad obstacle vertex")?, a.get(1).and_then(|x| x.as_f64()).ok_or("bad obstacle vertex")?]);
            }
            if poly.len() < 3 { return Err("obstacle needs ≥ 3 vertices".into()); }
            ext.obstacles.push(poly);
        }
    }
    ext.max_sets = match v.get("demands") {
        Some(Value::Number(n)) => n.as_u64().map(|k| k as usize),
        Some(Value::Object(o)) => o.get("sets").and_then(|x| x.as_u64()).map(|k| k as usize),
        _ => None,
    };
    ext.objective = match v.get("objective").and_then(|x| x.as_str()) {
        None | Some("max_sets") => Objective::MaxSets,
        Some("min_length") => Objective::MinLength,
        Some(o) => return Err(format!("unknown objective {o}")),
    };
    Ok(Instance { l, w, g, pieces, ext })
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum IdStyle { Original, Indexed }

/// Web display code: A, B, …, Z, AA, AB… by position (port of `Jt`).
pub fn display_code(i: usize) -> String {
    let mut t = i + 1;
    let mut s = Vec::new();
    while t > 0 {
        t -= 1;
        s.push((b'A' + (t % 26) as u8) as char);
        t /= 26;
    }
    s.iter().rev().collect()
}

/// Port of web `Se`: Number(e.toFixed(6)), -0 → 0.
pub fn se(e: f64) -> f64 {
    let t: f64 = format!("{:.6}", e).parse().unwrap();
    if t == 0.0 { 0.0 } else { t }
}

/// The pose the web importer (`rs`) will actually use for our output of `p`: if the written
/// vertices match a 0/90/180/270° pose within 1e-5 the web snaps to it and rounds x, y to 6 decimals.
pub fn web_effective_pose(inst: &Instance, p: &Placement) -> Placement {
    let t = &inst.pieces[p.ty];
    if let Some(r) = t.circle {
        return Placement { rot: 0.0, x: se(p.x + r - r), y: se(p.y + r - r), ..*p };
    }
    let n: Vec<Pt> = p.vertices(inst).iter().map(|q| [r12(q[0]), r12(q[1])]).collect();
    for i in [0.0, 90.0, 180.0, 270.0] {
        let s = geom::transform(&t.verts, t.centroid, t.radius, i, 0.0, 0.0);
        let r = se(n[0][0] - s[0][0]);
        let o = se(n[0][1] - s[0][1]);
        let v = geom::transform(&t.verts, t.centroid, t.radius, i, r, o);
        if v.iter().zip(&n).all(|(a, b)| (a[0] - b[0]).abs() < 1e-5 && (a[1] - b[1]).abs() < 1e-5) {
            return Placement { rot: i, x: r, y: o, ..*p };
        }
    }
    *p
}

pub fn r12(x: f64) -> f64 {
    let v = (x * 1e12).round() / 1e12;
    if v == 0.0 { 0.0 } else { v }
}

/// `source` = file name of the input as uploaded to the web (basename). The web renames input pieces to
/// A, B, C… by position on upload and preloads 5 sample sets, so a bare piece_id is ambiguous there; it
/// resolves `piece_ref` = "<file>::<letter>" first (bundle `is`, tested on the live site 10/12/2026).
pub fn output_json(inst: &Instance, pl: &[Placement], style: IdStyle, source: &str) -> String {
    let mut counter = std::collections::HashMap::new();
    let mut out = Vec::with_capacity(pl.len());
    for p in pl {
        let ty = &inst.pieces[p.ty];
        let c = counter.entry((p.set_id, p.ty)).or_insert(0usize);
        *c += 1;
        let pid = match style { IdStyle::Original => ty.id.clone(), IdStyle::Indexed => format!("{}{}", display_code(p.ty), c) };
        if let Some(r) = ty.circle {
            out.push(json!({"set_id": p.set_id, "piece_id": pid, "piece_ref": format!("{source}::{}", display_code(p.ty)), "center": [p.x + r, p.y + r]}));
        } else {
            let vs: Vec<Value> = p.vertices(inst).iter().map(|q| json!([r12(q[0]), r12(q[1])])).collect();
            out.push(json!({"set_id": p.set_id, "piece_id": pid, "piece_ref": format!("{source}::{}", display_code(p.ty)), "rotation": p.rot, "x": p.x, "y": p.y, "vertices": vs}));
        }
    }
    serde_json::to_string(&json!({ "placements": out })).unwrap()
}
