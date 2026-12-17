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
// When 0 <= max_tilt_deg < 45, restricts the tilt from cardinal axes (0/90/180/270 deg) to
// [-max_tilt_deg, +max_tilt_deg] so every axis-aligned placement obeys the fabric grainline cap.
double normal_angle(const Poly& p, double max_tilt_deg) {
  double best = kInf, best_th = 0, w, h;
  auto consider = [&](double th) {
    double a = rotated_box_area(p, th, &w, &h);
    if (a < best - 1e-9) {
      best = a;
      best_th = th;
    }
  };
  if (max_tilt_deg < 0.0 || max_tilt_deg >= 45.0) {
    for (int k = 0; k < 360; ++k) consider(k * kPi / 360.0);
  } else if (max_tilt_deg <= 1e-9) {
    consider(0.0);
  } else {
    const double max_rad = max_tilt_deg * kPi / 180.0;
    const int steps = static_cast<int>(std::floor(max_tilt_deg * 2.0 + 1e-9));  // 0.5 deg grid
    consider(0.0);
    consider(-max_rad);
    consider(max_rad);
    for (int k = -steps; k <= steps; ++k) {
      const double th = k * kPi / 360.0;
      if (std::fabs(th) <= max_rad + 1e-12) consider(th);
    }
  }
  rotated_box_area(p, best_th, &w, &h);
  return h > w ? best_th + kPi / 2.0 : best_th;
}

// Greedy cover of the outline by inscribed circles (largest first), used only to quantify overlap.
std::vector<Pole> compute_poles(const Poly& p, int max_poles, bool& inside) {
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
    if (best <= 0 || (!poles.empty() && best < 0.2 * poles[0].r)) break;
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
  return poles;
}

// Rotations at which the outline's bounding box fits the sheet (same tolerance as the search
// container): 0.5 degree grid, refined to 0.01 degree when the coarse grid finds nothing.
// When max_tilt_deg < 45, keeps only rotations whose total angle (th + theta0) stays within
// max_tilt_deg of a cardinal axis, falling back to diagonal angles only if nothing fits.
std::vector<double> fit_angles(const Poly& outline, double theta0, double L, double W, double max_tilt_deg,
                               bool axis[4]) {
  auto fits = [&](double th) {
    double w, h;
    rotated_box_area(outline, th, &w, &h);
    return w <= L - 2 * kEdge && h <= W - 2 * kEdge;
  };
  const bool capped = max_tilt_deg >= 0.0 && max_tilt_deg < 45.0;
  const double max_rad = capped ? max_tilt_deg * kPi / 180.0 + 1e-9 : kPi;
  std::vector<double> out, fallback;
  for (int k = 0; k < 720; ++k) {
    const double th = k * kPi / 360.0;
    const bool f = fits(th);
    if (k % 180 == 0) axis[k / 180] = f;
    if (f) {
      if (!capped || axis_deviation(th + theta0) <= max_rad) out.push_back(th);
      else fallback.push_back(th);
    }
  }
  if (out.empty() && !fallback.empty()) return fallback;
  if (out.empty()) {
    for (int k = 0; k < 36000; ++k) {
      const double th = k * kPi / 18000.0;
      if (!fits(th)) continue;
      if (!capped || axis_deviation(th + theta0) <= max_rad) out.push_back(th);
      else fallback.push_back(th);
    }
    if (out.empty()) return fallback;
  }
  return out;
}

void build_axis_cache(PieceType& t) {
  static constexpr double kCos[4] = {1.0, 0.0, -1.0, 0.0};
  static constexpr double kSin[4] = {0.0, 1.0, 0.0, -1.0};
  for (int k = 0; k < 4; ++k) {
    AxisPose& ap = t.axis[k];
    ap.poles.resize(t.poles.size());
    for (size_t i = 0; i < t.poles.size(); ++i)
      ap.poles[i] = {rotate(t.poles[i].c, kCos[k], kSin[k]), t.poles[i].r};
    if (t.circle) {
      ap.pts.clear();
      ap.box = {-t.radius, -t.radius, t.radius, t.radius};
      continue;
    }
    ap.pts.resize(t.search.size());
    constexpr double inf = std::numeric_limits<double>::infinity();
    Box b{inf, inf, -inf, -inf};
    for (size_t i = 0; i < t.search.size(); ++i) {
      const Vec v = rotate(t.search[i], kCos[k], kSin[k]);
      ap.pts[i] = v;
      b.x0 = std::min(b.x0, v.x);
      b.y0 = std::min(b.y0, v.y);
      b.x1 = std::max(b.x1, v.x);
      b.y1 = std::max(b.y1, v.y);
    }
    ap.box = b;
  }
}

void prep_circle(PieceType& t, const Instance& inst) {
  t.area = kPi * t.radius * t.radius;
  t.kerf_area = kPi * (t.radius + 0.5) * (t.radius + 0.5);
  t.perim = 2 * kPi * t.radius;
  t.size = 2 * t.radius;
  t.poles = {{{0, 0}, t.radius}};
  t.poles_inside = true;
  const bool fits = 2 * t.radius <= std::min(inst.L, inst.W) - 2 * kEdge;
  t.fit_angles.clear();
  if (fits) t.fit_angles.push_back(0.0);
  for (bool& a : t.fit_axis) a = fits;
  build_axis_cache(t);
}

void prep_polygon(PieceType& t, const Instance& inst, const PrepParams& pp) {
  Poly p = t.orig;
  double a = signed_area(p);
  if (a < 0) std::reverse(p.begin(), p.end());
  t.area = std::fabs(a);
  t.perim = perimeter(p);
  // Proven lower bound on |P (+) D_{0.5}|: Brunn-Minkowski for any simple polygon,
  // and exact Steiner formula when convex.
  const double r_kerf = 0.5;
  const double bm = t.area + 2.0 * r_kerf * std::sqrt(kPi * t.area) + kPi * r_kerf * r_kerf;
  bool is_convex = true;
  for (size_t i = 0, n = p.size(); i < n; ++i) {
    if (cross(p[(i + 1) % n] - p[i], p[(i + 2) % n] - p[(i + 1) % n]) < -1e-9) {
      is_convex = false;
      break;
    }
  }
  t.kerf_area = is_convex ? (t.area + r_kerf * t.perim + kPi * r_kerf * r_kerf) : bm;
  t.centroid = area_centroid(p);
  for (Vec& v : p) v = v - t.centroid;
  Poly exact = drop_straight(p);
  Poly s = simplify_outer(exact, pp.simplify_frac * t.area);
  t.theta0 = normal_angle(s, pp.max_tilt_deg);
  const double c = std::cos(t.theta0), sn = std::sin(t.theta0);
  for (Vec& v : s) v = rotate(v, c, sn);
  for (Vec& v : exact) v = rotate(v, c, sn);
  // The simplified outline is slightly larger; keep the exact one when that costs feasible rotations.
  bool axis_exact[4];
  std::vector<double> fa_exact = fit_angles(exact, t.theta0, inst.L, inst.W, pp.max_tilt_deg, axis_exact);
  t.fit_angles = fit_angles(s, t.theta0, inst.L, inst.W, pp.max_tilt_deg, t.fit_axis);
  if (t.fit_angles.size() < fa_exact.size()) {
    s = exact;
    t.fit_angles = fa_exact;
    std::copy(axis_exact, axis_exact + 4, t.fit_axis);
  }
  double rmax = 0;
  for (const Vec& v : s) rmax = std::max(rmax, norm(v));
  t.search = s;
  t.size = 2 * rmax;
  t.poles = compute_poles(s, pp.max_poles, t.poles_inside);
  build_axis_cache(t);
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
  inst.L = get_num(root.get("L"), "L");
  inst.W = get_num(root.get("W"), "W");
  if (inst.L <= 0 || inst.W <= 0) throw std::runtime_error("L and W must be positive");
  const JVal* pieces = root.get("pieces");
  if (!pieces || pieces->kind != JVal::Arr) throw std::runtime_error("missing pieces array");
  for (const JVal& pv : pieces->arr) {
    PieceType t;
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
    if (t.qty > 0) inst.types.push_back(std::move(t));
  }
  return inst;
}

double signed_axis_offset(double phi) {
  const double q = kPi / 2.0;
  double r = std::fmod(phi, q);
  if (r < 0) r += q;
  return r > 0.5 * q ? r - q : r;
}

double axis_deviation(double phi) { return std::fabs(signed_axis_offset(phi)); }

void prep_outline(PieceType& t, Poly p, const Instance& inst, const PrepParams& pp, bool keep_orientation) {
  if (signed_area(p) < 0) std::reverse(p.begin(), p.end());
  t.circle = false;
  t.qty = 0;
  t.area = std::fabs(signed_area(p));
  t.perim = perimeter(p);
  t.centroid = area_centroid(p);
  for (Vec& v : p) v = v - t.centroid;
  t.theta0 = normal_angle(p, keep_orientation ? 0.0 : pp.max_tilt_deg);
  const double c = std::cos(t.theta0), sn = std::sin(t.theta0);
  double rmax = 0;
  for (Vec& v : p) {
    v = rotate(v, c, sn);
    rmax = std::max(rmax, norm(v));
  }
  t.fit_angles = fit_angles(p, t.theta0, inst.L, inst.W, keep_orientation ? 0.0 : pp.max_tilt_deg, t.fit_axis);
  t.search = p;
  t.size = 2 * rmax;
  t.poles = compute_poles(p, pp.max_poles, t.poles_inside);
  build_axis_cache(t);
}

void preprocess(Instance& inst, const PrepParams& pp) {
  inst.set_area = 0;
  inst.set_kerf_area = 0;
  inst.pieces_per_set = 0;
  for (PieceType& t : inst.types) {
    if (t.circle) prep_circle(t, inst);
    else prep_polygon(t, inst, pp);
    inst.set_area += t.qty * t.area;
    inst.set_kerf_area += t.qty * t.kerf_area;
    inst.pieces_per_set += t.qty;
  }
}
