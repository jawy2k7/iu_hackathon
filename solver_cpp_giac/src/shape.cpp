#include "shape.hpp"

#include <algorithm>
#include <cmath>
#include <fstream>
#include <initializer_list>
#include <limits>
#include <sstream>
#include <stdexcept>

#include "json.hpp"

namespace {

constexpr double kInf = std::numeric_limits<double>::infinity();

std::string read_file(const std::string& path) {
  std::ifstream f(path, std::ios::binary);
  if (!f) throw std::runtime_error("cannot open " + path);
  std::ostringstream ss;
  ss << f.rdbuf();
  return ss.str();
}

double get_num(const JVal* v, const std::string& what) {
  if (!v || v->kind != JVal::Num) throw std::runtime_error("missing or non-numeric " + what);
  return v->num;
}

// Removes vertices lying strictly inside a straight run; the outline does not change.
Poly drop_straight(const Poly& p) {
  Poly out;
  const size_t n = p.size();
  for (size_t i = 0; i < n; ++i) {
    Vec u = p[i] - p[(i + n - 1) % n], v = p[(i + 1) % n] - p[i];
    bool straight = std::fabs(cross(u, v)) <= 1e-12 * norm(u) * norm(v) && dot(u, v) > 0;
    if (!straight) out.push_back(p[i]);
  }
  return out.size() >= 3 ? out : p;
}

bool segment_clear(const Poly& p, Vec s0, Vec s1, std::initializer_list<size_t> skip_edges) {
  const size_t n = p.size();
  for (size_t k = 0; k < n; ++k) {
    if (std::find(skip_edges.begin(), skip_edges.end(), k) != skip_edges.end()) continue;
    if (segs_intersect(s0, s1, p[k], p[(k + 1) % n])) return false;
  }
  return true;
}

bool triangle_empty(const Poly& p, Vec a, Vec b, Vec c, std::initializer_list<size_t> skip_vertices) {
  for (size_t k = 0; k < p.size(); ++k) {
    if (std::find(skip_vertices.begin(), skip_vertices.end(), k) != skip_vertices.end()) continue;
    if (point_in_triangle(p[k], a, b, c)) return false;
  }
  return true;
}

double rotated_box_area(const Poly& p, double th, double* w, double* h) {
  double c = std::cos(th), s = std::sin(th);
  Box b{kInf, kInf, -kInf, -kInf};
  for (const Vec& v : p) {
    Vec r = rotate(v, c, s);
    b.x0 = std::min(b.x0, r.x);
    b.x1 = std::max(b.x1, r.x);
    b.y0 = std::min(b.y0, r.y);
    b.y1 = std::max(b.y1, r.y);
  }
  *w = b.x1 - b.x0;
  *h = b.y1 - b.y0;
  return *w * *h;
}

// Orientation that minimises the bounding box, long side along x.
double normal_angle(const Poly& p) {
  double best = kInf, best_th = 0, w, h;
  for (int k = 0; k < 360; ++k) {
    double th = k * kPi / 360.0;
    double a = rotated_box_area(p, th, &w, &h);
    if (a < best - 1e-9) {
      best = a;
      best_th = th;
    }
  }
  rotated_box_area(p, best_th, &w, &h);
  return h > w ? best_th + kPi / 2 : best_th;
}

// Greedy cover of the outline by inscribed circles (largest first), used only to quantify overlap.
// Then up to `tip_poles` circles are added for thin tips the greedy cover leaves out: each one is the
// largest inscribed circle that contains the point farthest from every pole. They come last, so the
// first poles are still the largest ones.
std::vector<Pole> compute_poles(const Poly& p, int max_poles, double stop_frac, int tip_poles, bool& inside) {
  inside = false;
  const Box b = bounds(p);
  const double area = std::fabs(signed_area(p));
  const double step = std::max(std::sqrt(area / 2500.0), std::sqrt((b.x1 - b.x0) * (b.y1 - b.y0) / 2e5));
  struct Cand {
    Vec q;
    double d;
  };
  std::vector<Cand> cs;
  for (double y = b.y0 + step * 0.5; y < b.y1; y += step) {
    for (double x = b.x0 + step * 0.5; x < b.x1; x += step) {
      Vec q{x, y};
      if (!point_in_poly(q, p)) continue;
      double d2 = kInf;
      for (size_t k = 0, n = p.size(); k < n; ++k) d2 = std::min(d2, point_seg_dist2(q, p[k], p[(k + 1) % n]));
      cs.push_back({q, std::sqrt(d2)});
    }
  }
  std::vector<Pole> poles;
  const Pole fallback{area_centroid(p), std::max(0.05, 0.5 * std::min(b.x1 - b.x0, b.y1 - b.y0))};
  if (cs.empty()) return {fallback};
  std::vector<char> covered(cs.size(), 0);
  size_t n_cov = 0;
  while (static_cast<int>(poles.size()) < max_poles) {
    double best = -kInf;
    size_t bi = 0;
    for (size_t k = 0; k < cs.size(); ++k) {
      if (covered[k]) continue;
      double sc = cs[k].d;
      for (const Pole& o : poles) sc = std::min(sc, norm(cs[k].q - o.c) - 0.5 * o.r);
      if (sc > best) {
        best = sc;
        bi = k;
      }
    }
    if (best <= 0 || (!poles.empty() && best < stop_frac * poles[0].r)) break;
    poles.push_back({cs[bi].q, best});
    for (size_t k = 0; k < cs.size(); ++k) {
      if (!covered[k] && norm(cs[k].q - cs[bi].q) <= best) {
        covered[k] = 1;
        ++n_cov;
      }
    }
    if (n_cov >= 0.9 * cs.size()) break;
  }
  if (poles.empty()) return {fallback};
  inside = true;
  const double min_far = 0.10 * poles[0].r;  // closer uncovered points are not worth a pole
  for (int extra = 0; extra < tip_poles && static_cast<int>(poles.size()) < kMaxPoles; ++extra) {
    double far = min_far;
    size_t tip = cs.size();
    for (size_t k = 0; k < cs.size(); ++k) {
      if (covered[k]) continue;
      double gap = kInf;
      for (const Pole& o : poles) gap = std::min(gap, norm(cs[k].q - o.c) - o.r);
      if (gap > far) {
        far = gap;
        tip = k;
      }
    }
    if (tip == cs.size()) break;
    size_t bi = tip;
    for (size_t k = 0; k < cs.size(); ++k)
      if (cs[k].d > cs[bi].d && norm(cs[k].q - cs[tip].q) <= cs[k].d) bi = k;
    poles.push_back({cs[bi].q, cs[bi].d});
    for (size_t k = 0; k < cs.size(); ++k)
      if (norm(cs[k].q - cs[bi].q) <= cs[bi].d) covered[k] = 1;
    covered[tip] = 1;
  }
  return poles;
}

// Keeps only the allowed world rotations whose bounding box fits the sheet (empty: the piece cannot
// be placed). choose_angle() then samples nothing but these.
void restrict_angles(PieceType& t, const Instance& inst) {
  if (t.circle || t.allowed_angles.empty()) return;
  t.fit_angles.clear();
  for (double deg : t.allowed_angles) {
    const double th = deg * kPi / 180.0 - t.theta0;
    double w, h;
    rotated_box_area(t.search, th, &w, &h);
    if (w <= inst.L - 2 * kEdge && h <= inst.W - 2 * kEdge) t.fit_angles.push_back(th);
  }
  for (bool& a : t.fit_axis) a = false;
}

std::vector<double> parse_angles(const JVal& v, const std::string& id) {
  if (v.kind == JVal::Null) return {};
  if (v.kind != JVal::Arr) throw std::runtime_error("allowed_angles of " + id + " must be an array");
  std::vector<double> deg;
  for (const JVal& a : v.arr) {
    if (a.kind != JVal::Num || !std::isfinite(a.num))
      throw std::runtime_error("allowed_angles of " + id + " must contain finite numbers");
    deg.push_back(a.num);
  }
  return normalize_angles(std::move(deg));
}

void update_has_piece_angles(Instance& inst) {
  inst.has_piece_angles = false;
  for (const PieceType& t : inst.types) inst.has_piece_angles = inst.has_piece_angles || !t.allowed_angles.empty();
}

double finite_num(const JVal& v, const std::string& what) {
  if (v.kind != JVal::Num || !std::isfinite(v.num)) throw std::runtime_error(what + " must be a finite number");
  return v.num;
}

double non_negative(const JVal& v, const std::string& what) {
  const double x = finite_num(v, what);
  if (x < 0) throw std::runtime_error(what + " must be >= 0");
  return x;
}

// One forbidden zone: [x0, y0, x1, y1], {"box": [x0, y0, x1, y1]} or {"vertices": [[x, y], ...]}.
Placed parse_defect(const JVal& v, size_t index) {
  const std::string name = "defect " + std::to_string(index);
  Placed d;
  const JVal* vs = v.kind == JVal::Obj ? v.get("vertices") : nullptr;
  if (vs) {
    if (vs->kind != JVal::Arr || vs->arr.size() < 3) throw std::runtime_error(name + ": bad vertices");
    for (const JVal& p : vs->arr) {
      if (p.kind != JVal::Arr || p.arr.size() < 2) throw std::runtime_error(name + ": bad vertex");
      d.pts.push_back({finite_num(p.arr[0], name + " x"), finite_num(p.arr[1], name + " y")});
    }
    const double a = signed_area(d.pts);
    if (std::fabs(a) <= 0) throw std::runtime_error(name + ": the polygon has no area");
    if (a < 0) std::reverse(d.pts.begin(), d.pts.end());
  } else {
    const JVal* b = v.kind == JVal::Obj ? v.get("box") : &v;
    if (!b || b->kind != JVal::Arr || b->arr.size() != 4)
      throw std::runtime_error(name + " must be [x0,y0,x1,y1], {\"box\":[...]} or {\"vertices\":[...]}");
    double c[4];
    for (size_t k = 0; k < 4; ++k) c[k] = finite_num(b->arr[k], name);
    if (c[2] <= c[0] || c[3] <= c[1]) throw std::runtime_error(name + ": needs x1 > x0 and y1 > y0");
    d.pts = {{c[0], c[1]}, {c[2], c[1]}, {c[2], c[3]}, {c[0], c[3]}};
  }
  d.box = bounds(d.pts);
  return d;
}

void parse_defects(Instance& inst, const JVal& list) {
  inst.defects.clear();
  if (list.kind == JVal::Null) return;
  if (list.kind != JVal::Arr) throw std::runtime_error("defects must be an array");
  for (size_t k = 0; k < list.arr.size(); ++k) inst.defects.push_back(parse_defect(list.arr[k], k));
}

void parse_pattern_repeat(Instance& inst, const JVal& v) {
  if (v.kind == JVal::Null) return;
  if (v.kind != JVal::Obj) throw std::runtime_error("pattern_repeat must be an object");
  if (const JVal* x = v.get("x")) inst.repeat_x = non_negative(*x, "pattern_repeat.x");
  if (const JVal* y = v.get("y")) inst.repeat_y = non_negative(*y, "pattern_repeat.y");
  if (const JVal* t = v.get("tol")) inst.repeat_tol = non_negative(*t, "pattern_repeat.tol");
}

// Poles of a zone for overlap_proxy(): a chain of inscribed circles along a rectangle, the greedy cover
// otherwise. Without them the proxy would not push pieces out of the zone.
void prep_defect(Placed& d) {
  constexpr int kDefectPoles = 16;
  d.poles.clear();
  const Box& b = d.box;
  const double w = b.x1 - b.x0, h = b.y1 - b.y0;
  if (d.pts.size() == 4 && signed_area(d.pts) >= (1 - 1e-9) * w * h) {
    const double r = 0.5 * std::min(w, h), len = std::max(w, h) - 2 * r;
    const int n = 1 + static_cast<int>(std::ceil(std::min(len / (2 * r), kDefectPoles - 1.0)));
    for (int k = 0; k < n; ++k) {
      const double s = r + (n > 1 ? len * k / (n - 1) : 0.0);
      d.poles.push_back({w >= h ? Vec{b.x0 + s, b.y0 + r} : Vec{b.x0 + r, b.y0 + s}, r});
    }
    d.poles_inside = true;
    return;
  }
  d.poles = compute_poles(d.pts, kDefectPoles, 0.1, 0, d.poles_inside);
}

// Rotations at which the outline's bounding box fits the sheet (same tolerance as the search
// container): 0.5 degree grid, refined to 0.01 degree when the coarse grid finds nothing.
std::vector<double> fit_angles(const Poly& outline, double L, double W, bool axis[4]) {
  auto fits = [&](double th) {
    double w, h;
    rotated_box_area(outline, th, &w, &h);
    return w <= L - 2 * kEdge && h <= W - 2 * kEdge;
  };
  std::vector<double> out;
  for (int k = 0; k < 720; ++k) {
    const bool f = fits(k * kPi / 360.0);
    if (f) out.push_back(k * kPi / 360.0);
    if (k % 180 == 0) axis[k / 180] = f;
  }
  if (out.empty())
    for (int k = 0; k < 36000; ++k)
      if (fits(k * kPi / 18000.0)) out.push_back(k * kPi / 18000.0);
  return out;
}

void prep_circle(PieceType& t, const Instance& inst) {
  t.area = kPi * t.radius * t.radius;
  t.perim = 2 * kPi * t.radius;
  t.size = 2 * t.radius;
  t.max_radius = t.radius;
  t.poles = {{{0, 0}, t.radius}};
  t.poles_inside = true;
  const bool fits = 2 * t.radius <= std::min(inst.L, inst.W) - 2 * kEdge;
  t.fit_angles.clear();
  if (fits) t.fit_angles.push_back(0.0);
  for (bool& a : t.fit_axis) a = fits;
}

void prep_polygon(PieceType& t, const Instance& inst, const PrepParams& pp) {
  Poly p = t.orig;
  double a = signed_area(p);
  if (a < 0) std::reverse(p.begin(), p.end());
  t.area = std::fabs(a);
  t.perim = perimeter(p);
  t.centroid = area_centroid(p);
  double mr = 0;
  for (const Vec& v : t.orig) mr = std::max(mr, norm(v - t.centroid));
  t.max_radius = mr;
  for (Vec& v : p) v = v - t.centroid;
  Poly exact = drop_straight(p);
  Poly s = simplify_outer(exact, pp.simplify_frac * t.area);
  t.theta0 = normal_angle(s);
  const double c = std::cos(t.theta0), sn = std::sin(t.theta0);
  for (Vec& v : s) v = rotate(v, c, sn);
  for (Vec& v : exact) v = rotate(v, c, sn);
  // The simplified outline is slightly larger; keep the exact one when that costs feasible rotations.
  bool axis_exact[4];
  std::vector<double> fa_exact = fit_angles(exact, inst.L, inst.W, axis_exact);
  t.fit_angles = fit_angles(s, inst.L, inst.W, t.fit_axis);
  if (t.fit_angles.size() < fa_exact.size()) {
    s = exact;
    t.fit_angles = fa_exact;
    std::copy(axis_exact, axis_exact + 4, t.fit_axis);
  }
  double rmax = 0;
  for (const Vec& v : s) rmax = std::max(rmax, norm(v));
  t.search = s;
  t.size = 2 * rmax;
  // A simplified outline may only just miss the sheet at an allowed rotation where the exact one fits.
  if (!t.allowed_angles.empty()) {
    restrict_angles(t, inst);
    const size_t n_simple = t.fit_angles.size();
    if (n_simple < t.allowed_angles.size()) {
      t.search = exact;
      restrict_angles(t, inst);
      if (t.fit_angles.size() <= n_simple) {
        t.search = s;
        restrict_angles(t, inst);
      }
    }
  }
  t.poles = compute_poles(t.search, pp.max_poles, pp.pole_stop_frac, pp.tip_poles, t.poles_inside);
}

}  // namespace

// Greedy outward simplification: every step only adds area (removes a reflex vertex, or replaces a
// convex edge by the apex of its extended neighbours), so the result always contains the input.
Poly simplify_outer(const Poly& ccw, double area_budget) {
  struct Op {
    double area;
    int kind;  // 0: drop reflex vertex i, 1: replace edge (i, i+1) by apex x
    size_t i;
    Vec x;
  };
  Poly p = ccw;
  double used = 0;
  std::vector<Op> ops;
  while (p.size() > 4) {
    const size_t n = p.size();
    ops.clear();
    for (size_t i = 0; i < n; ++i) {
      Vec a = p[(i + n - 1) % n], b = p[i], c = p[(i + 1) % n], d = p[(i + 2) % n];
      double turn_b = cross(b - a, c - b), turn_c = cross(c - b, d - c);
      if (turn_b < 0) ops.push_back({-0.5 * turn_b, 0, i, {}});
      if (turn_b > 0 && turn_c > 0) {
        Vec d1 = b - a, d2 = c - d;
        double den = cross(d1, d2);
        if (std::fabs(den) > 1e-12) {
          double s = cross(c - b, d2) / den, t = cross(c - b, d1) / den;
          if (s > 0 && t > 0) {
            Vec x = b + d1 * s;
            ops.push_back({0.5 * std::fabs(cross(x - b, c - b)), 1, i, x});
          }
        }
      }
    }
    std::sort(ops.begin(), ops.end(), [](const Op& u, const Op& v) { return u.area < v.area; });
    bool applied = false;
    for (const Op& op : ops) {
      if (used + op.area > area_budget) break;
      const size_t i = op.i, im1 = (i + n - 1) % n, im2 = (i + n - 2) % n, ip1 = (i + 1) % n;
      bool ok;
      if (op.kind == 0) {
        ok = segment_clear(p, p[im1], p[ip1], {im2, im1, i, ip1}) &&
             triangle_empty(p, p[im1], p[i], p[ip1], {im1, i, ip1});
      } else {
        ok = segment_clear(p, p[i], op.x, {im1, i}) && segment_clear(p, op.x, p[ip1], {i, ip1}) &&
             triangle_empty(p, p[i], op.x, p[ip1], {i, ip1});
      }
      if (!ok) continue;
      if (op.kind == 0) {
        p.erase(p.begin() + static_cast<long>(i));
      } else {
        p[i] = op.x;
        p.erase(p.begin() + static_cast<long>(ip1));
      }
      used += op.area;
      applied = true;
      break;
    }
    if (!applied) break;
  }
  return p;
}

Instance load_instance(const std::string& path) {
  const std::string text = read_file(path);
  const JVal root = JsonParser(text).parse();
  Instance inst;
  const size_t slash = path.find_last_of("/\\");
  inst.source_name = (slash == std::string::npos) ? path : path.substr(slash + 1);
  inst.L = get_num(root.get("L"), "L");
  inst.W = get_num(root.get("W"), "W");
  if (inst.L <= 0 || inst.W <= 0) throw std::runtime_error("L and W must be positive");
  if (const JVal* d = root.get("demands")) {
    const JVal* v = d->kind == JVal::Obj ? d->get("sets") : d;
    if (v && v->kind == JVal::Num && v->num >= 1 && v->num <= 1e6) inst.demand_sets = static_cast<int>(v->num);
  }
  if (const JVal* o = root.get("objective"))
    if (o->kind == JVal::Str && o->str == "min_length") inst.min_length = true;
  const JVal* pieces = root.get("pieces");
  if (!pieces || pieces->kind != JVal::Arr) throw std::runtime_error("missing pieces array");
  std::vector<std::string> groups;  // match_group names in order of appearance
  for (size_t idx = 0; idx < pieces->arr.size(); ++idx) {
    const JVal& pv = pieces->arr[idx];
    PieceType t;
    t.orig_index = static_cast<int>(idx);
    const JVal* id = pv.get("id");
    if (!id || id->kind != JVal::Str) throw std::runtime_error("piece without string id");
    t.id = id->str;
    const double q = get_num(pv.get("quantity"), "quantity of " + t.id);
    if (!(q >= 0 && q <= 1e6) || q != std::floor(q)) throw std::runtime_error("bad quantity for " + t.id);
    t.qty = static_cast<int>(q);
    if (const JVal* r = pv.get("radius")) {
      t.circle = true;
      t.radius = get_num(r, "radius of " + t.id);
      if (t.radius <= 0) throw std::runtime_error("non-positive radius for " + t.id);
    } else {
      const JVal* vs = pv.get("vertices");
      if (!vs || vs->kind != JVal::Arr || vs->arr.size() < 3) throw std::runtime_error("bad vertices for " + t.id);
      for (const JVal& v : vs->arr) {
        if (v.kind != JVal::Arr || v.arr.size() < 2) throw std::runtime_error("bad vertex in " + t.id);
        t.orig.push_back({get_num(&v.arr[0], "x"), get_num(&v.arr[1], "y")});
      }
    }
    if (const JVal* aa = pv.get("allowed_angles"))
      if (!t.circle) t.allowed_angles = parse_angles(*aa, t.id);
    const JVal* mg = pv.get("match_group");
    if (mg && mg->kind != JVal::Null && mg->kind != JVal::Str)
      throw std::runtime_error("match_group of " + t.id + " must be a string or null");
    if (mg && mg->kind == JVal::Str && t.qty > 0) {
      const auto it = std::find(groups.begin(), groups.end(), mg->str);
      t.match_group = static_cast<int>(it - groups.begin());
      if (it == groups.end()) groups.push_back(mg->str);
    }
    if (t.qty > 0) inst.types.push_back(std::move(t));
  }
  update_has_piece_angles(inst);
  inst.num_match_groups = static_cast<int>(groups.size());
  if (const JVal* d = root.get("defects")) parse_defects(inst, *d);
  if (const JVal* g = root.get("defect_gap"))
    if (g->kind != JVal::Null) inst.defect_gap = non_negative(*g, "defect_gap");
  if (const JVal* p = root.get("pattern_repeat")) parse_pattern_repeat(inst, *p);
  return inst;
}

void load_defects(Instance& inst, const std::string& path) {
  const std::string text = read_file(path);
  const JVal root = JsonParser(text).parse();
  if (root.kind == JVal::Arr) {
    parse_defects(inst, root);
    return;
  }
  const JVal* list = root.kind == JVal::Obj ? root.get("defects") : nullptr;
  if (!list) throw std::runtime_error("defects file must be an array or an object with \"defects\"");
  parse_defects(inst, *list);
  if (const JVal* g = root.get("defect_gap"))
    if (g->kind != JVal::Null) inst.defect_gap = non_negative(*g, "defect_gap");
}

std::vector<double> normalize_angles(std::vector<double> deg) {
  constexpr double kSame = 1e-6;
  for (double& a : deg) {
    a = std::fmod(a, 360.0);
    if (a < 0) a += 360.0;
    if (a >= 360.0 - kSame) a = 0.0;  // same rotation as 0
  }
  std::sort(deg.begin(), deg.end());
  std::vector<double> out;
  for (double a : deg)
    if (out.empty() || a - out.back() > kSame) out.push_back(a);
  return out;
}

std::vector<std::string> load_piece_rules(Instance& inst, const std::string& path) {
  const std::string text = read_file(path);
  const JVal root = JsonParser(text).parse();
  if (root.kind != JVal::Obj) throw std::runtime_error("piece rules must be a JSON object");
  // Nested form only when "pieces" is an object; a flat file may name a piece "pieces".
  const JVal* nested = root.get("pieces");
  if (nested && nested->kind != JVal::Obj) nested = nullptr;
  const JVal& rules = nested ? *nested : root;
  for (PieceType& t : inst.types) {
    const JVal* v = rules.get(t.id);
    if (v && v->kind == JVal::Obj) v = v->get("allowed_angles");
    if (v && !t.circle) t.allowed_angles = parse_angles(*v, t.id);
  }
  update_has_piece_angles(inst);
  std::vector<std::string> unknown;
  for (const auto& kv : rules.obj) {
    bool found = false;
    for (const PieceType& t : inst.types) found = found || t.id == kv.first;
    if (!found) unknown.push_back(kv.first);
  }
  return unknown;
}

void prep_outline(PieceType& t, Poly p, const Instance& inst, const PrepParams& pp) {
  if (signed_area(p) < 0) std::reverse(p.begin(), p.end());
  t.circle = false;
  t.qty = 0;
  t.area = std::fabs(signed_area(p));
  t.perim = perimeter(p);
  t.centroid = area_centroid(p);
  for (Vec& v : p) v = v - t.centroid;
  t.theta0 = normal_angle(p);
  const double c = std::cos(t.theta0), sn = std::sin(t.theta0);
  double rmax = 0;
  for (Vec& v : p) {
    v = rotate(v, c, sn);
    rmax = std::max(rmax, norm(v));
  }
  t.fit_angles = fit_angles(p, inst.L, inst.W, t.fit_axis);
  t.search = p;
  t.size = 2 * rmax;
  restrict_angles(t, inst);
  t.poles = compute_poles(p, pp.max_poles, pp.pole_stop_frac, pp.tip_poles, t.poles_inside);
}

void preprocess(Instance& inst, const PrepParams& pp) {
  inst.set_area = 0;
  inst.pieces_per_set = 0;
  for (PieceType& t : inst.types) {
    if (t.circle) prep_circle(t, inst);
    else prep_polygon(t, inst, pp);
    inst.set_area += t.qty * t.area;
    inst.pieces_per_set += t.qty;
  }
  for (Placed& d : inst.defects) prep_defect(d);
}
