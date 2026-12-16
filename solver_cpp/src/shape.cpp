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

double axis_long_angle(const Poly& p) {
  double w, h;
  rotated_box_area(p, 0.0, &w, &h);
  return h > w ? kPi / 2 : 0.0;
}

// Exact convex-hull MBR angle in [0, pi/2), matching Python's src.geometry.mbr_angle.
double exact_mbr_angle(Poly p) {
  if (p.size() < 3) return 0.0;
  std::sort(p.begin(), p.end(), [](Vec a, Vec b) { return a.x < b.x || (a.x == b.x && a.y < b.y); });
  p.erase(std::unique(p.begin(), p.end(), [](Vec a, Vec b) { return a.x == b.x && a.y == b.y; }), p.end());
  if (p.size() < 3) return 0.0;
  Poly h(2 * p.size());
  size_t k = 0;
  for (size_t i = 0; i < p.size(); ++i) {
    while (k >= 2 && cross(h[k - 1] - h[k - 2], p[i] - h[k - 2]) <= 0) --k;
    h[k++] = p[i];
  }
  for (size_t i = p.size() - 1, lo = k + 1; i-- > 0;) {
    while (k >= lo && cross(h[k - 1] - h[k - 2], p[i] - h[k - 2]) <= 0) --k;
    h[k++] = p[i];
  }
  h.resize(k - 1);
  double best = kInf, best_a = 0.0, w, hh;
  for (size_t i = 0; i < h.size(); ++i) {
    Vec e = h[(i + 1) % h.size()] - h[i];
    double a = -std::atan2(e.y, e.x);
    double area = rotated_box_area(h, a, &w, &hh);
    if (area < best - 1e-9) {
      best = area;
      best_a = a;
    }
  }
  double m = std::fmod(best_a, kPi / 2);
  if (m < 0) m += kPi / 2;
  return m;
}

double tilt_deg_of(double th) {
  double d = std::fmod(th * 180.0 / kPi, 90.0);
  if (d < 0) d += 90.0;
  return std::min(d, 90.0 - d);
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

void build_axis_templates(PieceType& t) {
  static constexpr double kCos[4] = {1.0, 0.0, -1.0, 0.0};
  static constexpr double kSin[4] = {0.0, 1.0, 0.0, -1.0};
  for (int r = 0; r < 4; ++r) {
    AxisTemplate& a = t.axis[r];
    const double c = kCos[r], s = kSin[r];
    a.poles.resize(t.poles.size());
    a.n_poles = t.poles.size() <= AxisTemplate::kFastPoles ? static_cast<int>(t.poles.size()) : 0;
    for (size_t k = 0; k < t.poles.size(); ++k) {
      const Vec pc = rotate(t.poles[k].c, c, s);
      a.poles[k] = {pc, t.poles[k].r};
      if (a.n_poles > 0) {
        a.px[k] = static_cast<float>(pc.x);
        a.py[k] = static_cast<float>(pc.y);
        a.pr[k] = static_cast<float>(t.poles[k].r);
      }
    }
    if (t.circle) {
      a.pts.clear();
      a.edge_boxes.clear();
      a.box = {-t.radius, -t.radius, t.radius, t.radius};
      continue;
    }
    const size_t nv = t.search.size();
    a.pts.resize(nv);
    Box b{kInf, kInf, -kInf, -kInf};
    for (size_t k = 0; k < nv; ++k) {
      const Vec v = rotate(t.search[k], c, s);
      a.pts[k] = v;
      b.x0 = std::min(b.x0, v.x);
      b.y0 = std::min(b.y0, v.y);
      b.x1 = std::max(b.x1, v.x);
      b.y1 = std::max(b.y1, v.y);
    }
    a.edge_boxes.resize(nv);
    for (size_t k = 0; k < nv; ++k) {
      const Vec& p0 = a.pts[k];
      const Vec& p1 = a.pts[k + 1 == nv ? 0 : k + 1];
      a.edge_boxes[k] = {std::min(p0.x, p1.x), std::min(p0.y, p1.y), std::max(p0.x, p1.x), std::max(p0.y, p1.y)};
    }
    a.box = b;
  }
}

void prep_circle(PieceType& t, const Instance& inst) {
  t.area = kPi * t.radius * t.radius;
  t.perim = 2 * kPi * t.radius;
  t.size = 2 * t.radius;
  t.poles = {{{0, 0}, t.radius}};
  t.poles_inside = true;
  const bool fits = 2 * t.radius <= std::min(inst.L, inst.W) - 2 * kEdge;
  t.fit_angles.clear();
  if (fits) t.fit_angles.push_back(0.0);
  for (bool& a : t.fit_axis) a = fits;
  build_axis_templates(t);
}

void prep_polygon(PieceType& t, const Instance& inst, const PrepParams& pp) {
  Poly p = t.orig;
  double a = signed_area(p);
  if (a < 0) std::reverse(p.begin(), p.end());
  t.area = std::fabs(a);
  t.perim = perimeter(p);
  t.centroid = area_centroid(p);
  for (Vec& v : p) v = v - t.centroid;
  Poly exact = drop_straight(p);
  Poly s = simplify_outer(exact, pp.simplify_frac * t.area);
  if (pp.max_tilt_deg >= 45.0) {
    t.locked_tilt = false;
    t.theta0 = normal_angle(s);
  } else {
    const double mbr_th = exact_mbr_angle(t.orig);
    const double d_deg = mbr_th * 180.0 / kPi;
    const double tilt = tilt_deg_of(mbr_th);
    const bool allow = pp.strict_tilt ? (tilt < pp.max_tilt_deg) : (tilt <= pp.max_tilt_deg);
    const bool can_clamp = !allow && !pp.strict_tilt && pp.clamp_tilt_deg > pp.max_tilt_deg && tilt <= pp.clamp_tilt_deg;
    if (allow) {
      t.locked_tilt = false;
      double w, h;
      rotated_box_area(s, mbr_th, &w, &h);
      t.theta0 = h > w ? mbr_th + kPi / 2 : mbr_th;
    } else if (can_clamp) {
      // Piece tilt is moderately over max_tilt_deg (e.g. 8..16 deg): rotate toward MBR capped at max_tilt_deg.
      const double cap_rad = (pp.max_tilt_deg - 0.01) * kPi / 180.0;
      const double clamped_th = d_deg <= 45.0 ? cap_rad : (kPi / 2 - cap_rad);
      double w0, h0, wc, hc;
      const double a0 = rotated_box_area(s, 0.0, &w0, &h0);
      const double ac = rotated_box_area(s, clamped_th, &wc, &hc);
      if (ac < a0 - 1e-6) {
        t.locked_tilt = false;
        t.theta0 = hc > wc ? clamped_th + kPi / 2 : clamped_th;
      } else {
        t.locked_tilt = true;
        t.theta0 = axis_long_angle(s);
      }
    } else {
      t.locked_tilt = true;
      t.theta0 = axis_long_angle(s);
    }
  }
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
  t.poles = compute_poles(s, pp.max_poles, t.poles_inside);
  build_axis_templates(t);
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

double outline_mbr_angle(const Poly& outline) {
  Poly p = outline;
  if (signed_area(p) < 0) std::reverse(p.begin(), p.end());
  const Vec c = area_centroid(p);
  for (Vec& v : p) v = v - c;
  return normal_angle(p);
}

void prep_outline(PieceType& t, Poly p, const Instance& inst, const PrepParams& pp, double forced_theta0) {
  if (signed_area(p) < 0) std::reverse(p.begin(), p.end());
  t.circle = false;
  t.qty = 0;
  t.area = std::fabs(signed_area(p));
  t.perim = perimeter(p);
  t.centroid = area_centroid(p);
  for (Vec& v : p) v = v - t.centroid;
  if (std::fabs(forced_theta0) < 1e20) {
    t.theta0 = forced_theta0;
  } else {
    t.theta0 = pp.max_tilt_deg < 45.0 ? axis_long_angle(p) : normal_angle(p);
  }
  const double c = std::cos(t.theta0), sn = std::sin(t.theta0);
  double rmax = 0;
  for (Vec& v : p) {
    v = rotate(v, c, sn);
    rmax = std::max(rmax, norm(v));
  }
  t.fit_angles = fit_angles(p, inst.L, inst.W, t.fit_axis);
  t.search = p;
  t.size = 2 * rmax;
  t.poles = compute_poles(p, pp.max_poles, t.poles_inside);
  build_axis_templates(t);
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
}
