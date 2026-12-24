#include "pairs.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <limits>
#include <unordered_set>

#include "search.hpp"

namespace {

constexpr int kMaxTypes = 8;     // largest piece types paired with each other
constexpr int kDirections = 16;  // approach directions per relative rotation
constexpr int kRefined = 4;      // best contacts refined by coordinate descent

Box merge(const Box& a, const Box& b) {
  return {std::min(a.x0, b.x0), std::min(a.y0, b.y0), std::max(a.x1, b.x1), std::max(a.y1, b.y1)};
}
double box_area(const Box& b) { return (b.x1 - b.x0) * (b.y1 - b.y0); }

// Exact rotated minimum bounding rectangle area of the union of two placed polygons (Inf if min_dim > W).
double union_mbr_area(const Placed& a, const Placed& b, double W) {
  const Poly& pa = a.tmpl ? a.tmpl->pts : a.pts;
  const Poly& pb = b.tmpl ? b.tmpl->pts : b.pts;
  Poly pts;
  pts.reserve(pa.size() + pb.size());
  for (const Vec& v : pa) pts.push_back({v.x + a.ox, v.y + a.oy});
  for (const Vec& v : pb) pts.push_back({v.x + b.ox, v.y + b.oy});
  if (pts.size() < 3) return std::numeric_limits<double>::infinity();
  std::sort(pts.begin(), pts.end(), [](Vec u, Vec v) { return u.x < v.x || (u.x == v.x && u.y < v.y); });
  Poly h(2 * pts.size());
  size_t k = 0;
  for (size_t i = 0; i < pts.size(); ++i) {
    while (k >= 2 && cross(h[k - 1] - h[k - 2], pts[i] - h[k - 2]) <= 0) --k;
    h[k++] = pts[i];
  }
  for (size_t i = pts.size() - 1, lo = k + 1; i-- > 0;) {
    while (k >= lo && cross(h[k - 1] - h[k - 2], pts[i] - h[k - 2]) <= 0) --k;
    h[k++] = pts[i];
  }
  h.resize(k - 1);
  double best = std::numeric_limits<double>::infinity();
  const size_t nh = h.size();
  for (size_t i = 0; i < nh; ++i) {
    const Vec e = h[(i + 1) % nh] - h[i];
    const double l = norm(e);
    if (l < 1e-9) continue;
    const double c = e.x / l, s = -e.y / l;
    double x0 = 1e30, x1 = -1e30, y0 = 1e30, y1 = -1e30;
    for (const Vec& v : h) {
      const double rx = c * v.x - s * v.y;
      const double ry = s * v.x + c * v.y;
      if (rx < x0) x0 = rx;
      if (rx > x1) x1 = rx;
      if (ry < y0) y0 = ry;
      if (ry > y1) y1 = ry;
    }
    const double w = x1 - x0, ht = y1 - y0;
    if (std::min(w, ht) <= W && w * ht < best) best = w * ht;
  }
  return best;
}

struct Contact {
  double da_rel = 0;    // relative rotation applied to the first piece in its own local frame
  Pose pose;            // pose of the second piece in the merge frame
  double area = std::numeric_limits<double>::infinity();  // bounding-box (or MBR) area of the pair
};

void refine_contact(const PieceType& u, const Placed& ga, double W, Contact& c, bool allow_rot = false) {
  Placed gu;
  auto free_at = [&](const Pose& p) {
    transform_shape(u, p, gu);
    return !conflict(ga, gu, kGap + 1e-6);
  };
  auto area_at = [&](const Pose& p) {
    transform_shape(u, p, gu);
    const Box b = merge(ga.box, gu.box);
    return b.y1 - b.y0 > W ? std::numeric_limits<double>::infinity() : box_area(b);
  };
  static const double dirs[8][2] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}, {1, 1}, {1, -1}, {-1, 1}, {-1, -1}};
  double astep = allow_rot ? 0.04 : 0.0;
  for (double step = 0.05 * u.size; step > 0.05; step *= 0.5, astep *= 0.5) {
    for (bool moved = true; moved;) {
      moved = false;
      for (const auto& d : dirs) {
        const Pose q{c.pose.th, c.pose.x + d[0] * step, c.pose.y + d[1] * step};
        const double a = area_at(q);
        if (a < c.area - 1e-9 && free_at(q)) {
          c.pose = q;
          c.area = a;
          moved = true;
        }
      }
      if (allow_rot && astep > 1e-3) {
        for (double sg : {1.0, -1.0}) {
          const Pose q{c.pose.th + sg * astep, c.pose.x, c.pose.y};
          const double a = area_at(q);
          if (a < c.area - 1e-9 && free_at(q)) {
            c.pose = q;
            c.area = a;
            moved = true;
          }
        }
      }
    }
  }
}

// Second piece u around the first piece t at fixed relative angle da_rel/db_offset: touching poses + refine.
Contact ray_contact(const PieceType& t, const PieceType& u, double da_rel, double db_offset,
                    const int* rots, int n_rots, int n_dirs, double W, bool allow_rot = false) {
  Placed ga, gu;
  transform_shape(t, {da_rel, 0, 0}, ga);
  if (ga.box.y1 - ga.box.y0 > W) return {};
  auto free_at = [&](const Pose& p) {
    transform_shape(u, p, gu);
    return !conflict(ga, gu, kGap + 1e-6);  // margin: frame changes must not push parts below kGap
  };
  auto area_at = [&](const Pose& p) {
    transform_shape(u, p, gu);
    const Box b = merge(ga.box, gu.box);
    return b.y1 - b.y0 > W ? std::numeric_limits<double>::infinity() : box_area(b);
  };
  std::vector<Contact> cs;
  const double far = t.size + u.size + 2 * kGap;
  for (int ri = 0; ri < n_rots; ++ri) {
    const double th_u = rots[ri] * (kPi / 2.0) + db_offset;
    for (int d = 0; d < n_dirs; ++d) {
      const double phi = 2 * kPi * d / n_dirs;
      const double cx = std::cos(phi), cy = std::sin(phi);
      double lo = 0, hi = far;  // conflict at lo (centres coincide), free at hi
      for (int it = 0; it < 26; ++it) {
        const double mid = 0.5 * (lo + hi);
        (free_at({th_u, mid * cx, mid * cy}) ? hi : lo) = mid;
      }
      const Pose p{th_u, hi * cx, hi * cy};
      cs.push_back({da_rel, p, area_at(p)});
    }
  }
  if (cs.empty()) return {};
  std::sort(cs.begin(), cs.end(), [](const Contact& a, const Contact& b) { return a.area < b.area; });
  cs.resize(std::min<size_t>(cs.size(), allow_rot ? 2u : static_cast<size_t>(kRefined)));
  for (Contact& c : cs) refine_contact(u, ga, W, c, allow_rot);
  Contact best = *std::min_element(cs.begin(), cs.end(), [](const Contact& a, const Contact& b) { return a.area < b.area; });
  if (allow_rot && std::isfinite(best.area)) {
    transform_shape(u, best.pose, gu);
    best.area = std::min(best.area, union_mbr_area(ga, gu, W));
  }
  return best;
}

// Interior cavity search: samples a grid inside ga.box so small pieces can nest inside deep concavities
// (crotch notches, curved waistbands, L/U/T/star) that outward ray binary search skips over.
Contact cavity_contact(const PieceType& t, const PieceType& u, double W, bool one_way = false) {
  Placed ga, gu;
  transform_shape(t, {0, 0, 0}, ga);
  if (ga.box.y1 - ga.box.y0 > W) return {};
  auto free_at = [&](const Pose& p) {
    transform_shape(u, p, gu);
    return !conflict(ga, gu, kGap + 1e-6);
  };
  auto area_at = [&](const Pose& p) {
    transform_shape(u, p, gu);
    const Box b = merge(ga.box, gu.box);
    return b.y1 - b.y0 > W ? std::numeric_limits<double>::infinity() : box_area(b);
  };
  const int kGrid = one_way ? 13 : 7;
  const double gw = ga.box.x1 - ga.box.x0, gh = ga.box.y1 - ga.box.y0;
  std::vector<Contact> cs;
  const int n_r = one_way ? 1 : 4;
  for (int r = 0; r < n_r; ++r) {
    const double th = r * (kPi / 2.0);
    for (int gx = 0; gx < kGrid; ++gx) {
      const double x = ga.box.x0 + (gx + 0.5) * gw / kGrid;
      for (int gy = 0; gy < kGrid; ++gy) {
        const double y = ga.box.y0 + (gy + 0.5) * gh / kGrid;
        const Pose p{th, x, y};
        if (!free_at(p)) continue;
        cs.push_back({0.0, p, area_at(p)});
      }
    }
  }
  if (cs.empty()) return {};
  std::sort(cs.begin(), cs.end(), [](const Contact& a, const Contact& b) { return a.area < b.area; });
  cs.resize(std::min<size_t>(cs.size(), kRefined));
  for (Contact& c : cs) refine_contact(u, ga, W, c);
  return *std::min_element(cs.begin(), cs.end(), [](const Contact& a, const Contact& b) { return a.area < b.area; });
}

// Keyhole outline: a from its vertex closest to b, bridge, all of b, bridge back.
Poly keyhole(const Poly& a, const Poly& b) {
  size_t ia = 0, ib = 0;
  double best = std::numeric_limits<double>::infinity();
  for (size_t i = 0; i < a.size(); ++i)
    for (size_t j = 0; j < b.size(); ++j)
      if (norm2(a[i] - b[j]) < best) {
        best = norm2(a[i] - b[j]);
        ia = i;
        ib = j;
      }
  Poly k;
  for (size_t i = 0; i <= a.size(); ++i) k.push_back(a[(ia + i) % a.size()]);
  for (size_t j = 0; j <= b.size(); ++j) k.push_back(b[(ib + j) % b.size()]);
  return k;
}

double fill(const PieceType& t) {
  const Box b = bounds(t.search);
  return t.area / box_area(b);
}

Pose compose(const Pose& outer, const Pose& inner) {  // inner frame -> outer frame
  const Vec v = rotate(Vec{inner.x, inner.y}, std::cos(outer.th), std::sin(outer.th));
  return {outer.th + inner.th, outer.x + v.x, outer.y + v.y};
}

std::vector<Part> members(const Pairing& pr, int x) {
  if (x < pr.n_orig) return {{x, {0, 0, 0}}};
  return pr.parts[x - pr.n_orig];
}

// Merges types a and b (pieces or composites) into a new composite if that pays off; returns its index.
int try_merge(Pairing& pr, int a, int b, const PrepParams& pp, double min_gain, bool cavity_mode,
              const Deadline& dl) {
  if (dl.expired()) return -1;
  const PieceType t = pr.inst.types[a], u = pr.inst.types[b];  // copies: types grows below
  const bool group = a >= pr.n_orig || b >= pr.n_orig;
  const bool capped = pp.max_tilt_deg >= 0.0 && pp.max_tilt_deg < 45.0;
  const double safe_deg = capped ? std::max(0.0, pp.max_tilt_deg - 0.01) : 0.0;
  const double max_rad = safe_deg * kPi / 180.0;

  static const int all_rots[4] = {0, 1, 2, 3};
  static const int only_zero[1] = {0};
  Contact c;
  if (cavity_mode) {
    c = cavity_contact(t, u, pr.inst.W, pp.one_way);
    if (!std::isfinite(c.area)) return -1;
  } else {
    const bool free_unres = !group && !capped && !pp.one_way;
    c = ray_contact(t, u, 0.0, 0.0, pp.one_way ? only_zero : all_rots, pp.one_way ? 1 : 4,
                    free_unres ? 12 : kDirections, pr.inst.W, free_unres);
    // Fast Edge-to-Edge Free-Angle Matching: align dominant convex-hull edges flush along x
    // (top 3 hull edges, up to 3 distinct non-cardinal relative angles, exact MBR score).
    if (free_unres && !t.hull_edges.empty() && !u.hull_edges.empty() && !dl.expired()) {
      struct EP {
        double da, db;
      };
      std::vector<EP> eps;
      const size_t na = std::min<size_t>(t.hull_edges.size(), 3);
      const size_t nb = std::min<size_t>(u.hull_edges.size(), 3);
      for (size_t ia = 0; ia < na; ++ia) {
        for (size_t ib = 0; ib < nb; ++ib) {
          double rel = std::fmod(t.hull_edges[ia] - u.hull_edges[ib], kPi);
          if (rel < 0) rel += kPi;
          if (axis_deviation(rel) < 2.5 * kPi / 180.0) continue;
          bool dup = false;
          for (const EP& e : eps) {
            const double r0 = std::fmod(e.db - e.da + 2.0 * kPi, kPi);
            const double d = std::fabs(rel - r0);
            if (std::min(d, kPi - d) < 3.0 * kPi / 180.0) {
              dup = true;
              break;
            }
          }
          if (!dup && eps.size() < 3) eps.push_back({-t.hull_edges[ia], -u.hull_edges[ib]});
        }
      }
      static const int flip_rots[2] = {0, 2};
      for (const EP& e : eps) {
        if (dl.expired()) break;
        const Contact cand_c = ray_contact(t, u, e.da, e.db, flip_rots, 2, 8, pr.inst.W, true);
        if (cand_c.area < c.area - 1e-6) c = cand_c;
      }
    }
    // Micro-tilt search strictly within [-safe_deg, +safe_deg] for single-piece pairs:
    // allows up to +-2*max_tilt relative tilt between tapered edges (closes wedge gaps) while
    // keeping every constituent piece strictly within max_tilt_deg of 0/90/180/270 deg.
    if (!group && capped && !pp.one_way && !pp.strict_tilt && safe_deg > 0.5 && !dl.expired()) {
      const double off_a = signed_axis_offset(t.theta0);
      const double off_b = signed_axis_offset(u.theta0);
      const double half = 0.5 * max_rad;
      static const int pair_rots[2] = {0, 2};  // head-to-head and head-to-toe (180 deg)
      const double tilt_pairs[][2] = {
          {max_rad, -max_rad},  {-max_rad, max_rad},  {half, -half},      {-half, half},
          {max_rad, max_rad},   {-max_rad, -max_rad}, {max_rad, 0.0},     {-max_rad, 0.0},
          {0.0, max_rad},       {0.0, -max_rad},
      };
      for (const auto& tp : tilt_pairs) {
        if (dl.expired()) break;
        const double da_rel = tp[0] - off_a;
        const double db_off = tp[1] - off_b;
        if (std::fabs(da_rel) < 1e-4 && std::fabs(db_off) < 1e-4) continue;
        const Contact cand_c = ray_contact(t, u, da_rel, db_off, pair_rots, 2, 8, pr.inst.W);
        if (cand_c.area < c.area - 1e-6) c = cand_c;
      }
    }
  }
  if (!std::isfinite(c.area) || !(c.area > 0)) return -1;

  const double box_a = t.area / fill(t), box_b = u.area / fill(u);
  const double boxes = box_a + box_b;
  const double fill_gain = (t.area + u.area) / c.area - std::max(fill(t), fill(u));
  const double group_gain = 1.0 - c.area / boxes;
  double gain = group ? group_gain : fill_gain;

  // Cavity-swallow criterion: a small piece tucked into a concave piece's box saves >= 55% of the
  // small piece's box without bloating the large box (> 5%), even if fill(small) > fill(large).
  bool ok = gain >= min_gain;
  if (!ok && !group) {
    const double saved = boxes - c.area;
    const double swallow = saved / std::min(box_a, box_b);
    const double weighted_before = (t.area + u.area) / boxes;
    const double weighted_after = (t.area + u.area) / c.area;
    const double min_swallow = pp.one_way ? 0.45 : 0.55;
    const double max_bloat = pp.one_way ? 1.12 : 1.05;
    if (swallow >= min_swallow && c.area <= std::max(box_a, box_b) * max_bloat && weighted_after >= weighted_before + 0.025) {
      ok = true;
      gain = std::max(gain, weighted_after - weighted_before);
    }
  }
  if (!ok) return -1;

  Placed ga, gu;
  transform_shape(t, {c.da_rel, 0, 0}, ga);
  transform_shape(u, c.pose, gu);
  PieceType comp;
  comp.id = t.id + "+" + u.id;
  // Use placed_pts() so Zero-Copy AxisTemplate Placed objects produce valid world-space polygons.
  prep_outline(comp, keyhole(placed_pts(ga), placed_pts(gu)), pr.inst, pp, pp.one_way ? 0.0 : 1e30,
               /*keep_orientation=*/capped || pp.one_way);
  if (comp.fit_angles.empty()) return -1;
  if ((capped || pp.one_way) && !(comp.fit_axis[0] || comp.fit_axis[1] || comp.fit_axis[2] || comp.fit_axis[3]))
    return -1;
  if (!pp.one_way) {
    comp.rot_w[0] = comp.rot_w[2] = 0.15;  // long side across the sheet preferred (see ml/report.json)
    comp.rot_w[1] = comp.rot_w[3] = 0.35;
  }

  // Frame change of the composite: local = Rot(theta0) * (p - centroid), p in the merge frame.
  const double c0 = std::cos(comp.theta0), s0 = std::sin(comp.theta0);
  const Vec off = rotate(Vec{0, 0} - comp.centroid, c0, s0);
  const Vec pu = rotate(Vec{c.pose.x, c.pose.y} - comp.centroid, c0, s0);
  const Pose to_a{comp.theta0 + c.da_rel, off.x, off.y};
  const Pose to_b{comp.theta0 + c.pose.th, pu.x, pu.y};
  std::vector<Part> parts;
  for (const Part& p : members(pr, a)) parts.push_back({p.type, compose(to_a, p.rel)});
  for (const Part& p : members(pr, b)) parts.push_back({p.type, compose(to_b, p.rel)});

  // Airtight safety guard: reject if any constituent piece would violate one_way or max_tilt_deg.
  if (pp.one_way) {
    for (const Part& p : parts)
      if (std::fabs(std::remainder(p.rel.th + pr.inst.types[p.type].theta0, 2.0 * kPi)) > 1e-9) return -1;
  } else if (capped) {
    for (const Part& p : parts) {
      const double dev = axis_deviation(p.rel.th + pr.inst.types[p.type].theta0);
      if (dev > max_rad + 1e-6) return -1;
    }
  }

  pr.parts.push_back(std::move(parts));
  pr.gain.push_back(gain);
  pr.is_filler.push_back(cavity_mode ? 1 : 0);
  pr.inst.types.push_back(std::move(comp));
  return static_cast<int>(pr.inst.types.size()) - 1;
}

// Removes consecutive near-duplicates and collinear vertices from a polygon.
Poly clean_poly(const Poly& in) {
  Poly pts;
  pts.reserve(in.size());
  for (const Vec& p : in) {
    if (pts.empty() || norm2(p - pts.back()) > 1e-12) pts.push_back(p);
  }
  while (pts.size() > 1 && norm2(pts.front() - pts.back()) <= 1e-12) pts.pop_back();
  if (pts.size() < 3) return {};
  Poly out;
  out.reserve(pts.size());
  const size_t n = pts.size();
  for (size_t i = 0; i < n; ++i) {
    const Vec u = pts[i] - pts[(i + n - 1) % n];
    const Vec v = pts[(i + 1) % n] - pts[i];
    const double nu = norm(u), nv = norm(v);
    if (nu <= 1e-10 || nv <= 1e-10) continue;
    if (std::fabs(cross(u, v)) <= 1e-10 * nu * nv && dot(u, v) > 0) continue;
    out.push_back(pts[i]);
  }
  return out.size() >= 3 ? out : pts;
}

// Exact vertical-slab outer envelope of pairwise-disjoint polygons stacked along unit direction
// (ux, uy). Produces a simple CCW polygon strictly containing every member polygon with constant
// vertex complexity (independent of stack size k), avoiding O(k*m) interior keyhole edges.
Poly slab_envelope(const std::vector<Poly>& polys, double ux, double uy) {
  struct Edge {
    double v0, u0, v1, u1;
  };
  std::vector<Edge> edges;
  std::vector<double> vs;
  std::vector<Poly> rpolys;
  rpolys.reserve(polys.size());
  for (const Poly& poly : polys) {
    Poly rp;
    rp.reserve(poly.size());
    for (const Vec& p : poly) {
      const double v = uy * p.x - ux * p.y;
      const double u = ux * p.x + uy * p.y;
      rp.push_back({v, u});
      vs.push_back(v);
    }
    const size_t n = rp.size();
    for (size_t i = 0; i < n; ++i) {
      const Vec& a = rp[i];
      const Vec& b = rp[(i + 1) % n];
      if (std::fabs(a.x - b.x) > 1e-7) {
        if (a.x < b.x) edges.push_back({a.x, a.y, b.x, b.y});
        else edges.push_back({b.x, b.y, a.x, a.y});
      }
    }
    rpolys.push_back(std::move(rp));
  }
  if (vs.size() < 3 || edges.empty()) return {};
  std::sort(vs.begin(), vs.end());
  std::vector<double> uniq;
  uniq.reserve(vs.size());
  uniq.push_back(vs[0]);
  for (size_t i = 1; i < vs.size(); ++i)
    if (vs[i] - uniq.back() > 1e-5) uniq.push_back(vs[i]);
  if (uniq.size() < 2) return {};

  struct Slab {
    double v0, v1, lo0, lo1, hi0, hi1;
  };
  constexpr double kPad = 1e-4;
  std::vector<Slab> slabs;
  slabs.reserve(uniq.size() - 1);
  auto eval_edge = [](const Edge& e, double v) {
    const double t = std::clamp((v - e.v0) / (e.v1 - e.v0), 0.0, 1.0);
    return e.u0 + t * (e.u1 - e.u0);
  };
  for (size_t r = 0; r + 1 < uniq.size(); ++r) {
    const double v0 = uniq[r], v1 = uniq[r + 1];
    const double vm = 0.5 * (v0 + v1);
    double lo_m = std::numeric_limits<double>::infinity();
    double hi_m = -std::numeric_limits<double>::infinity();
    int ilo = -1, ihi = -1;
    for (size_t ei = 0; ei < edges.size(); ++ei) {
      const Edge& e = edges[ei];
      if (e.v0 <= vm && vm <= e.v1) {
        const double u = eval_edge(e, vm);
        if (u < lo_m) {
          lo_m = u;
          ilo = static_cast<int>(ei);
        }
        if (u > hi_m) {
          hi_m = u;
          ihi = static_cast<int>(ei);
        }
      }
    }
    if (ilo < 0 || ihi < 0) return {};
    const double lo0 = eval_edge(edges[ilo], v0) - kPad;
    const double lo1 = eval_edge(edges[ilo], v1) - kPad;
    const double hi0 = eval_edge(edges[ihi], v0) + kPad;
    const double hi1 = eval_edge(edges[ihi], v1) + kPad;
    if (lo0 >= hi0 - 1e-6 || lo1 >= hi1 - 1e-6) return {};
    slabs.push_back({v0, v1, lo0, lo1, hi0, hi1});
  }
  if (slabs.empty()) return {};
  slabs.front().v0 -= kPad;
  slabs.back().v1 += kPad;
  for (size_t r = 0; r + 1 < slabs.size(); ++r) {
    if (std::max(slabs[r].lo1, slabs[r + 1].lo0) >= std::min(slabs[r].hi1, slabs[r + 1].hi0) - 1e-4)
      return {};
  }

  Poly vu;
  vu.reserve(4 * slabs.size());
  auto push_vu = [&](double v, double u) {
    if (vu.empty() || std::fabs(vu.back().x - v) > 1e-8 || std::fabs(vu.back().y - u) > 1e-8)
      vu.push_back({v, u});
  };
  for (const Slab& s : slabs) {
    push_vu(s.v0, s.lo0);
    push_vu(s.v1, s.lo1);
  }
  for (size_t r = slabs.size(); r-- > 0;) {
    const Slab& s = slabs[r];
    push_vu(s.v1, s.hi1);
    push_vu(s.v0, s.hi0);
  }
  vu = clean_poly(vu);
  if (vu.size() < 3 || signed_area(vu) <= 0) return {};

  // Verify every vertex of every member polygon lies strictly inside the envelope.
  for (const Poly& rp : rpolys)
    for (const Vec& q : rp)
      if (!point_in_poly(q, vu)) return {};

  Poly env;
  env.reserve(vu.size());
  for (const Vec& q : vu) env.push_back({uy * q.x + ux * q.y, -ux * q.x + uy * q.y});
  return env;
}

double min_linear_shift(const Placed& ga, const PieceType& u, double th_u, double base_x, double base_y,
                        double ux, double uy, double max_hi) {
  Placed gu;
  double lo = 0.0, hi = max_hi;
  transform_shape(u, {th_u, base_x + hi * ux, base_y + hi * uy}, gu);
  if (conflict(ga, gu, kGap + 2e-5)) return std::numeric_limits<double>::infinity();
  for (int it = 0; it < 22; ++it) {
    const double mid = 0.5 * (lo + hi);
    transform_shape(u, {th_u, base_x + mid * ux, base_y + mid * uy}, gu);
    (conflict(ga, gu, kGap + 2e-5) ? lo : hi) = mid;
  }
  return hi;
}

int register_spoon_composite(Pairing& pr, const std::vector<int>& types, const std::vector<Pose>& poses,
                             const std::vector<Placed>& geos, double ux, double uy, double gain,
                             const PrepParams& pp) {
  const size_t k = types.size();
  if (k < 2) return -1;
  // Airtight pairwise kerf check across all members in the stack.
  for (size_t i = 0; i < k; ++i)
    for (size_t j = i + 1; j < k; ++j)
      if (conflict(geos[i], geos[j], kGap + 1e-5)) return -1;

  Box b = geos[0].box;
  std::vector<Poly> polys;
  polys.reserve(k);
  for (size_t i = 0; i < k; ++i) {
    b = merge(b, geos[i].box);
    // CRITICAL: use placed_pts() for Zero-Copy AxisTemplate Placed objects.
    polys.push_back(placed_pts(geos[i]));
  }
  const double bw = b.x1 - b.x0, bh = b.y1 - b.y0;
  if (pp.one_way) {
    if (bh > pr.inst.W - 2 * kEdge || bw > pr.inst.L - 2 * kEdge) return -1;
  } else if (std::min(bw, bh) > pr.inst.W - 2 * kEdge || std::max(bw, bh) > pr.inst.L - 2 * kEdge) {
    return -1;
  }

  Poly env = slab_envelope(polys, ux, uy);
  if (env.size() < 3) return -1;
  const double env_area = std::fabs(signed_area(env));
  if (pp.one_way && env_area > 0.0) {
    double sum_a = 0.0;
    for (int ti : types) sum_a += pr.inst.types[ti].area;
    const double env_fill = sum_a / env_area;
    // Use true tight envelope fill gain (accounts for oblique shingle parallelism without bbox bloat).
    double avg_f1 = 0.0;
    for (int ti : types) avg_f1 += fill(pr.inst.types[ti]);
    avg_f1 /= static_cast<double>(k);
    gain = std::max(gain, env_fill - avg_f1);
    if (gain < 0.03) return -1;
  }
  const double simp_frac = std::max(pp.simplify_frac, 0.002);
  Poly simp = simplify_outer(env, simp_frac * env_area);
  if (simp.size() < 3 || signed_area(simp) <= 0) simp = env;

  const bool capped = pp.max_tilt_deg >= 0.0 && pp.max_tilt_deg < 45.0;
  const double max_rad = capped ? std::max(0.0, pp.max_tilt_deg - 0.01) * kPi / 180.0 : 0.0;

  PieceType comp;
  comp.id = pr.inst.types[types[0]].id + "*stack" + std::to_string(k);
  prep_outline(comp, std::move(simp), pr.inst, pp, pp.one_way ? 0.0 : 1e30, /*keep_orientation=*/capped || pp.one_way);
  if (comp.fit_angles.empty()) return -1;
  if ((capped || pp.one_way) && !(comp.fit_axis[0] || comp.fit_axis[1] || comp.fit_axis[2] || comp.fit_axis[3]))
    return -1;
  const double aspect = std::max(bw, bh) / std::max(1.0, std::min(bw, bh));
  if (!pp.one_way) {
    if (aspect <= 1.35) {
      comp.rot_w[0] = comp.rot_w[1] = comp.rot_w[2] = comp.rot_w[3] = 0.25;
    } else {
      comp.rot_w[0] = comp.rot_w[2] = 0.15;
      comp.rot_w[1] = comp.rot_w[3] = 0.35;
    }
  }

  const double c0 = std::cos(comp.theta0), s0 = std::sin(comp.theta0);
  std::vector<Part> parts;
  parts.reserve(k);
  for (size_t i = 0; i < k; ++i) {
    const Vec p = rotate(Vec{poses[i].x, poses[i].y} - comp.centroid, c0, s0);
    const Pose rel{comp.theta0 + poses[i].th, p.x, p.y};
    if (pp.one_way && std::fabs(std::remainder(rel.th + pr.inst.types[types[i]].theta0, 2.0 * kPi)) > 1e-9) return -1;
    if (!pp.one_way && capped && axis_deviation(rel.th + pr.inst.types[types[i]].theta0) > max_rad + 1e-6) return -1;
    parts.push_back({types[i], rel});
  }

  pr.parts.push_back(std::move(parts));
  pr.gain.push_back(gain);
  pr.is_filler.push_back(0);
  pr.inst.types.push_back(std::move(comp));
  return static_cast<int>(pr.inst.types.size()) - 1;
}

// Detects curved / crescent strips that nest tightly in parallel ("spoon-stacking") and builds
// compact multi-piece stacks (both same-type and co-aligned cross-type families) with simplified
// outer slab envelopes, keeping all constituent pieces strictly within max_tilt_deg.
void add_spoon_stacks(const Instance& orig, Pairing& pr, const std::vector<int>& all_polys, const PrepParams& pp,
                      std::unordered_set<int>& spoon_set, const Deadline& dl) {
  struct SpoonInfo {
    int type;
    double ux, uy;    // unit stacking direction in type's local frame
    double step;      // minimum gap-respecting shift along (ux, uy)
    double dim_u;     // bounding span along stacking axis
    double dim_v;     // bounding span perpendicular to stacking axis
    double f1;        // single-piece bounding-box fill
  };
  const double max_stack_span = pp.one_way
      ? std::min(0.92 * orig.W, 0.55 * orig.L)
      : std::min({0.45 * orig.W, 0.45 * orig.L, 450.0});
  std::vector<SpoonInfo> spoons;

  for (int ti : all_polys) {
    if (dl.expired()) break;
    const PieceType& t = orig.types[ti];
    if (t.area <= 0) continue;
    Placed ga;
    transform_shape(t, {0, 0, 0}, ga);
    const double w = ga.box.x1 - ga.box.x0, h = ga.box.y1 - ga.box.y0;
    if (w <= 0 || h <= 0) continue;
    const double f1 = t.area / (w * h);
    if (f1 >= (pp.one_way ? 0.84 : 0.78)) continue;

    const double max_step_r = pp.one_way ? 0.86 : 0.78;
    const double min_marg = pp.one_way ? 0.68 : 0.75;
    const double min_f4_gain = pp.one_way ? 0.05 : 0.12;
    double ux = 1.0, uy = 0.0, step = std::numeric_limits<double>::infinity();
    double dim_u = w, dim_v = h, f4 = 0.0;
    if (pp.one_way) {
      // Oblique-shift 0.0-deg shingle search: enforce interlocking step & marginal fill INSIDE eval_dir
      // so non-interlocking end-to-end shifts never shadow true side-by-side stacks (e.g. f04 trouser legs).
      auto eval_dir = [&](double rad, double& out_step, double& out_du, double& out_dv, double& out_f4) {
        const double dux = std::cos(rad), duy = std::sin(rad);
        double u0 = 1e30, u1 = -1e30, v0 = 1e30, v1 = -1e30;
        for (const Vec& p : t.search) {
          const double u = dux * p.x + duy * p.y;
          const double v = duy * p.x - dux * p.y;
          if (u < u0) u0 = u;
          if (u > u1) u1 = u;
          if (v < v0) v0 = v;
          if (v > v1) v1 = v;
        }
        out_du = u1 - u0;
        out_dv = v1 - v0;
        if (out_du <= 0 || out_dv <= 0) {
          out_step = std::numeric_limits<double>::infinity();
          out_f4 = 0.0;
          return -1.0;
        }
        out_step = min_linear_shift(ga, t, 0.0, 0.0, 0.0, dux, duy, out_du + kGap + 2.0);
        if (!std::isfinite(out_step) || out_step <= 0 || out_step > max_step_r * out_du) {
          out_f4 = 0.0;
          return -1.0;
        }
        const double marg_d = t.area / (out_step * out_dv);
        out_f4 = (4.0 * t.area) / ((out_du + 3.0 * out_step) * out_dv);
        if (marg_d < min_marg || out_f4 - f1 < min_f4_gain) return -1.0;
        // Prefer tight vertical/near-vertical columns that tile cleanly inside [0, W].
        const double diag_pen = 0.08 * std::fabs(2.0 * dux * duy);
        return out_f4 - diag_pen;
      };
      double best_sc = -1.0, best_deg = 0.0;
      for (int deg = 0; deg < 180; deg += 10) {
        if (dl.expired()) break;
        double ts, tdu, tdv, tf4;
        const double sc = eval_dir(deg * kPi / 180.0, ts, tdu, tdv, tf4);
        if (sc > best_sc) {
          best_sc = sc;
          best_deg = deg;
          ux = std::cos(deg * kPi / 180.0);
          uy = std::sin(deg * kPi / 180.0);
          step = ts;
          dim_u = tdu;
          dim_v = tdv;
          f4 = tf4;
        }
      }
      if (best_sc > 0.0) {
        for (double off : {-5.0, 5.0}) {
          if (dl.expired()) break;
          const double rad = (best_deg + off) * kPi / 180.0;
          double ts, tdu, tdv, tf4;
          const double sc = eval_dir(rad, ts, tdu, tdv, tf4);
          if (sc > best_sc) {
            best_sc = sc;
            ux = std::cos(rad);
            uy = std::sin(rad);
            step = ts;
            dim_u = tdu;
            dim_v = tdv;
            f4 = tf4;
          }
        }
      }
    } else {
      const double sx = min_linear_shift(ga, t, 0.0, 0.0, 0.0, 1.0, 0.0, w + kGap + 2.0);
      const double sy = min_linear_shift(ga, t, 0.0, 0.0, 0.0, 0.0, 1.0, h + kGap + 2.0);
      const double f4_x = std::isfinite(sx) ? (4.0 * t.area) / ((w + 3.0 * sx) * h) : 0.0;
      const double f4_y = std::isfinite(sy) ? (4.0 * t.area) / (w * (h + 3.0 * sy)) : 0.0;
      const bool use_x = f4_x >= f4_y;
      ux = use_x ? 1.0 : 0.0;
      uy = use_x ? 0.0 : 1.0;
      step = use_x ? sx : sy;
      dim_u = use_x ? w : h;
      dim_v = use_x ? h : w;
      f4 = use_x ? f4_x : f4_y;
    }
    if (!std::isfinite(step) || step <= 0) continue;
    const double marg = t.area / (step * dim_v);
    if (step > max_step_r * dim_u || marg < min_marg || f4 - f1 < min_f4_gain) continue;

    spoons.push_back({ti, ux, uy, step, dim_u, dim_v, f1});
    spoon_set.insert(ti);

    static const int kSizes[] = {2, 3, 4, 5, 6, 8, 10, 12};
    for (int k : kSizes) {
      if (dl.expired()) break;
      if (pp.one_way && k > t.qty) break;
      const double span_u = dim_u + (k - 1) * step;
      if (span_u > max_stack_span) break;
      std::vector<int> types(static_cast<size_t>(k), ti);
      std::vector<Pose> poses;
      std::vector<Placed> geos(static_cast<size_t>(k));
      poses.reserve(static_cast<size_t>(k));
      for (int i = 0; i < k; ++i) {
        const Pose p{0.0, i * step * ux, i * step * uy};
        poses.push_back(p);
        transform_shape(t, p, geos[static_cast<size_t>(i)]);
      }
      const double fk = (k * t.area) / (span_u * dim_v);
      register_spoon_composite(pr, types, poses, geos, ux, uy, fk - f1, pp);
    }
  }

  // Cross-type co-aligned spoon families (e.g. multiple curved waistband variants of similar curvature).
  if (spoons.size() < 2 || dl.expired()) return;
  std::vector<char> used(spoons.size(), 0);
  for (size_t i = 0; i < spoons.size() && !dl.expired(); ++i) {
    if (used[i]) continue;
    used[i] = 1;
    const SpoonInfo& a = spoons[i];
    const PieceType& ta = orig.types[a.type];
    Placed ga;
    transform_shape(ta, {0, 0, 0}, ga);
    const double va_mid = a.uy * 0.5 * (ga.box.x0 + ga.box.x1) - a.ux * 0.5 * (ga.box.y0 + ga.box.y1);

    struct Member {
      size_t idx;
      double th;  // rotation in a's frame so convex/concave sides co-align
    };
    std::vector<Member> fam{{i, 0.0}};

    for (size_t j = i + 1; j < spoons.size() && !dl.expired(); ++j) {
      if (used[j]) continue;
      const SpoonInfo& b = spoons[j];
      if (std::min(a.dim_v, b.dim_v) < 0.70 * std::max(a.dim_v, b.dim_v)) continue;
      const PieceType& tb = orig.types[b.type];
      const double cos_align = std::fabs(a.ux * b.ux + a.uy * b.uy);
      const bool same_axis = pp.one_way ? (cos_align > 0.92) : (cos_align > 0.5);
      if (pp.one_way && !same_axis) continue;
      const double rots[2] = {same_axis ? 0.0 : 0.5 * kPi, same_axis ? kPi : 1.5 * kPi};
      const int n_frots = pp.one_way ? 1 : 2;
      double best_max_s = std::numeric_limits<double>::infinity();
      double best_th = 0.0;
      for (int ri = 0; ri < n_frots; ++ri) {
        const double th = rots[ri];
        Placed gb0;
        transform_shape(tb, {th, 0, 0}, gb0);
        const double vb_mid = a.uy * 0.5 * (gb0.box.x0 + gb0.box.x1) - a.ux * 0.5 * (gb0.box.y0 + gb0.box.y1);
        const double dv = va_mid - vb_mid;
        const double bx = a.uy * dv, by = -a.ux * dv;  // center b along v onto a
        const double lim = std::max(a.dim_u, b.dim_u) + kGap + 2.0;
        const double tp = min_linear_shift(ga, tb, th, bx, by, a.ux, a.uy, lim);
        const double tn = min_linear_shift(ga, tb, th, bx, by, -a.ux, -a.uy, lim);
        const double mx = std::max(tp, tn);
        if (mx < best_max_s) {
          best_max_s = mx;
          best_th = th;
        }
      }
      if (best_max_s <= (pp.one_way ? 0.85 : 0.72) * std::max(a.dim_u, b.dim_u)) {
        fam.push_back({j, best_th});
        used[j] = 1;
      }
    }
    if (fam.size() < 2) continue;

    // Sort family members shortest-to-longest along v so the combined stack tapers smoothly.
    std::sort(fam.begin(), fam.end(), [&](const Member& x, const Member& y) {
      return spoons[x.idx].dim_v < spoons[y.idx].dim_v;
    });

    int qty_sum = 0;
    for (const Member& m : fam) qty_sum += orig.types[spoons[m.idx].type].qty;
    const int max_sets = pp.one_way ? 2 : 3;
    for (int sets = 1; sets <= max_sets && !dl.expired(); ++sets) {
      // In multi-size one_way strips, qty per type can be 6-12; cap to 1-2 copies per member to form nimble S+M+L+XL stacks.
      const int total_k = pp.one_way ? static_cast<int>(fam.size()) * sets : sets * qty_sum;
      if (total_k < 3 || total_k > 16) continue;
      std::vector<int> types;
      std::vector<Pose> poses;
      std::vector<Placed> geos;
      types.reserve(static_cast<size_t>(total_k));
      poses.reserve(static_cast<size_t>(total_k));
      geos.reserve(static_cast<size_t>(total_k));

      double cur_u = 0.0;
      double area_sum = 0.0, f1_sum = 0.0;
      bool ok = true;
      for (const Member& m : fam) {
        const SpoonInfo& si = spoons[m.idx];
        const PieceType& tm = orig.types[si.type];
        const int cnt = pp.one_way ? std::min(sets, tm.qty) : sets * tm.qty;
        Placed g0;
        transform_shape(tm, {m.th, 0, 0}, g0);
        const double vm = a.uy * 0.5 * (g0.box.x0 + g0.box.x1) - a.ux * 0.5 * (g0.box.y0 + g0.box.y1);
        const double vx_off = -a.uy * vm, vy_off = a.ux * vm;  // center at v = 0

        for (int c = 0; c < cnt; ++c) {
          if (geos.empty()) {
            const Pose p{m.th, vx_off, vy_off};
            Placed g;
            transform_shape(tm, p, g);
            types.push_back(si.type);
            poses.push_back(p);
            geos.push_back(std::move(g));
          } else {
            // Slide along +u starting from cur_u to clear all previously placed items.
            const double hi_lim = si.dim_u + 200.0;
            double lo = cur_u, hi = cur_u + hi_lim;
            auto clear_u = [&](double u_pos, Placed& out_g) {
              transform_shape(tm, {m.th, vx_off + u_pos * a.ux, vy_off + u_pos * a.uy}, out_g);
              for (size_t prev = geos.size(); prev-- > 0;)
                if (conflict(geos[prev], out_g, kGap + 2e-5)) return false;
              return true;
            };
            Placed gt;
            if (!clear_u(hi, gt)) {
              ok = false;
              break;
            }
            for (int it = 0; it < 22; ++it) {
              const double mid = 0.5 * (lo + hi);
              (clear_u(mid, gt) ? hi : lo) = mid;
            }
            cur_u = hi;
            const Pose p{m.th, vx_off + cur_u * a.ux, vy_off + cur_u * a.uy};
            transform_shape(tm, p, gt);
            types.push_back(si.type);
            poses.push_back(p);
            geos.push_back(std::move(gt));
          }
          area_sum += tm.area;
          f1_sum += si.f1;
        }
        if (!ok) break;
      }
      if (!ok || geos.size() < 3) continue;
      double u_lo = 1e30, u_hi = -1e30, v_lo = 1e30, v_hi = -1e30;
      for (const Placed& g : geos) {
        for (const Vec& p : placed_pts(g)) {
          const double u = a.ux * p.x + a.uy * p.y;
          const double v = a.uy * p.x - a.ux * p.y;
          if (u < u_lo) u_lo = u;
          if (u > u_hi) u_hi = u;
          if (v < v_lo) v_lo = v;
          if (v > v_hi) v_hi = v;
        }
      }
      const double span_u = u_hi - u_lo, span_v = v_hi - v_lo;
      if (span_u > max_stack_span || span_v <= 0) break;
      const double fk = area_sum / (span_u * span_v);
      const double avg_f1 = f1_sum / static_cast<double>(geos.size());
      const double min_fg = pp.one_way ? 0.05 : 0.12;
      if (fk - avg_f1 >= min_fg) register_spoon_composite(pr, types, poses, geos, a.ux, a.uy, fk - avg_f1, pp);
    }
  }
}

// Alternating 0/180-deg tapered wedge ribbons for unrestricted free rotation:
// mates 2 copies head-to-toe (with continuous relative angle refinement), then tiles 2-3 bricks
// (4-6 pieces) linearly along their tightest axis using slab_envelope to amortize slanted ends.
void add_wedge_ribbons(const Instance& orig, Pairing& pr, const std::vector<int>& all_polys, const PrepParams& pp,
                       const std::unordered_set<int>& spoon_set, const Deadline& dl) {
  if (pp.one_way || (pp.max_tilt_deg >= 0.0 && pp.max_tilt_deg < 45.0)) return;
  const double max_ribbon_span = std::min(0.85 * orig.W, 0.45 * orig.L);
  static const int rot_180[1] = {2};
  int tried = 0;
  for (int ti : all_polys) {
    if (dl.expired() || tried >= 12) break;
    if (spoon_set.count(ti)) continue;
    const PieceType& t = orig.types[ti];
    if (t.qty < 4 || t.area <= 0) continue;
    const double f1 = fill(t);
    if (f1 >= 0.85) continue;
    ++tried;
    const Contact c = ray_contact(t, t, 0.0, 0.0, rot_180, 1, 16, orig.W, true);
    if (!std::isfinite(c.area) || c.area <= 0) continue;
    const double f2 = (2.0 * t.area) / c.area;
    if (f2 - f1 < 0.04) continue;
    Placed g0, g1;
    transform_shape(t, {0.0, 0.0, 0.0}, g0);
    transform_shape(t, c.pose, g1);
    const Box bb = merge(g0.box, g1.box);
    const double bw = bb.x1 - bb.x0, bh = bb.y1 - bb.y0;
    if (bw <= 0 || bh <= 0) continue;
    auto brick_shift = [&](double ux, double uy, double max_hi) {
      double lo = 0.0, hi = max_hi;
      auto clear = [&](double s) {
        Placed h0, h1;
        translated(g0, s * ux, s * uy, h0);
        translated(g1, s * ux, s * uy, h1);
        return !conflict(g0, h0, kGap + 2e-5) && !conflict(g0, h1, kGap + 2e-5) &&
               !conflict(g1, h0, kGap + 2e-5) && !conflict(g1, h1, kGap + 2e-5);
      };
      if (!clear(hi)) return std::numeric_limits<double>::infinity();
      for (int it = 0; it < 20; ++it) {
        const double mid = 0.5 * (lo + hi);
        (clear(mid) ? hi : lo) = mid;
      }
      return hi;
    };
    const double sx = brick_shift(1.0, 0.0, bw + kGap + 2.0);
    const double sy = brick_shift(0.0, 1.0, bh + kGap + 2.0);
    const double fx = std::isfinite(sx) ? (6.0 * t.area) / ((bw + 2.0 * sx) * bh) : 0.0;
    const double fy = std::isfinite(sy) ? (6.0 * t.area) / (bw * (bh + 2.0 * sy)) : 0.0;
    const bool use_x = fx >= fy;
    const double ux = use_x ? 1.0 : 0.0, uy = use_x ? 0.0 : 1.0;
    const double step = use_x ? sx : sy;
    const double dim_u = use_x ? bw : bh, dim_v = use_x ? bh : bw;
    if (!std::isfinite(step) || step <= 0) continue;
    for (int nb : {2, 3}) {
      const int k = 2 * nb;
      if (k > t.qty || dl.expired()) break;
      const double span_u = dim_u + (nb - 1) * step;
      if (span_u > max_ribbon_span) break;
      const double fk = (k * t.area) / (span_u * dim_v);
      if (fk - f1 < 0.08) continue;
      std::vector<int> types(static_cast<size_t>(k), ti);
      std::vector<Pose> poses;
      std::vector<Placed> geos;
      poses.reserve(static_cast<size_t>(k));
      geos.reserve(static_cast<size_t>(k));
      for (int bi = 0; bi < nb; ++bi) {
        const double ox = bi * step * ux, oy = bi * step * uy;
        const Pose p0{0.0, ox, oy};
        const Pose p1{c.pose.th, c.pose.x + ox, c.pose.y + oy};
        Placed h0, h1;
        transform_shape(t, p0, h0);
        transform_shape(t, p1, h1);
        poses.push_back(p0);
        poses.push_back(p1);
        geos.push_back(std::move(h0));
        geos.push_back(std::move(h1));
      }
      register_spoon_composite(pr, types, poses, geos, ux, uy, fk - f1, pp);
    }
  }
}

}  // namespace

Pairing make_pairs(const Instance& inst, const PrepParams& pp, double min_gain, int max_parts, double budget_s,
                   bool spoon) {
  constexpr size_t kSeeds = 8;  // best new composites carried into the next merging round
  using Clock = std::chrono::steady_clock;
  const Deadline dl{Clock::now() + std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(budget_s))};
  Pairing pr;
  pr.inst = inst;
  pr.n_orig = static_cast<int>(inst.types.size());
  std::vector<int> all_polys;
  for (int t = 0; t < pr.n_orig; ++t)
    if (!inst.types[t].circle && inst.types[t].qty > 0) all_polys.push_back(t);
  std::sort(all_polys.begin(), all_polys.end(),
            [&](int a, int b) { return inst.types[a].area > inst.types[b].area; });

  // Spoon-stack deeply concave strips across ALL polygon types (including outside top-8).
  std::unordered_set<int> spoon_set;
  if (spoon) add_spoon_stacks(inst, pr, all_polys, pp, spoon_set, dl);
  pr.has_spoon = !spoon_set.empty() && !pr.parts.empty();
  // Alternating 0/180-deg tapered wedge ribbons in unrestricted free rotation.
  if (spoon && !pp.one_way && (pp.max_tilt_deg < 0.0 || pp.max_tilt_deg >= 45.0))
    add_wedge_ribbons(inst, pr, all_polys, pp, spoon_set, dl);

  std::vector<int> cand = all_polys;
  const bool free_unres = !pp.one_way && (pp.max_tilt_deg < 0.0 || pp.max_tilt_deg >= 45.0);
  const size_t max_types = pp.one_way ? 24u : (free_unres ? 20u : static_cast<size_t>(kMaxTypes));
  if (cand.size() > max_types) cand.resize(max_types);

  std::vector<int> fresh;  // composites created in the last round
  const double eff_gain = pp.one_way ? std::min(min_gain, 0.03)
                                     : (free_unres ? std::min(min_gain, 0.035) : min_gain);
  for (size_t i = 0; i < cand.size() && !dl.expired(); ++i)
    for (size_t j = i; j < cand.size() && !dl.expired(); ++j) {
      if (i == j && spoon_set.count(cand[i])) continue;  // already have cleaner slab-envelope spoon stacks
      if (const int c = try_merge(pr, cand[i], cand[j], pp, eff_gain, false, dl); c >= 0) fresh.push_back(c);
    }

  // Cavity-filling pairs: nest smaller pieces (including types outside top-N) into concave large pieces.
  const double cav_fill_cap = pp.one_way ? 0.92 : 0.88;
  const double cav_area_ratio = pp.one_way ? 0.55 : 0.45;
  for (int big : cand) {
    if (dl.expired()) break;
    if (fill(inst.types[big]) >= cav_fill_cap) continue;
    for (int sm : all_polys) {
      if (dl.expired()) break;
      if (sm == big || inst.types[sm].area >= cav_area_ratio * inst.types[big].area) continue;
      if (const int c = try_merge(pr, big, sm, pp, eff_gain, true, dl); c >= 0) fresh.push_back(c);
    }
  }

  auto size_of = [&](int x) { return x < pr.n_orig ? 1 : static_cast<int>(pr.parts[x - pr.n_orig].size()); };
  auto gain_of = [&](int x) { return pr.gain[x - pr.n_orig]; };
  std::vector<int> partners = cand;
  while (max_parts > 2 && !fresh.empty() && !dl.expired()) {
    std::sort(fresh.begin(), fresh.end(), [&](int a, int b) { return gain_of(a) > gain_of(b); });
    if (fresh.size() > kSeeds) fresh.resize(kSeeds);
    partners.insert(partners.end(), fresh.begin(), fresh.end());
    std::vector<int> next;
    for (size_t i = 0; i < fresh.size() && !dl.expired(); ++i) {
      for (int x : partners) {
        if (dl.expired()) break;
        const auto pos = std::find(fresh.begin(), fresh.end(), x);
        if (pos != fresh.end() && pos - fresh.begin() < static_cast<long>(i)) continue;
        if (size_of(fresh[i]) + size_of(x) > max_parts) continue;
        if (const int c = try_merge(pr, fresh[i], x, pp, min_gain, false, dl); c >= 0) next.push_back(c);
      }
    }
    fresh = std::move(next);
  }

  return pr;
}

std::vector<int> pair_pool(const Pairing& pr, int n_sets, uint64_t variant, size_t max_stack_sz) {
  std::vector<int> left(pr.n_orig);
  for (int t = 0; t < pr.n_orig; ++t) left[t] = pr.inst.types[t].qty * n_sets;
  std::vector<int> order(pr.parts.size());
  for (size_t c = 0; c < order.size(); ++c) order[c] = static_cast<int>(c);
  const size_t max_sz = max_stack_sz > 0 ? max_stack_sz : ((pr.has_spoon && variant >= 2) ? 6 : 1000);
  if (max_sz < 1000) {
    order.erase(std::remove_if(order.begin(), order.end(),
                               [&](int c) { return pr.parts[c].size() > max_sz; }),
                order.end());
  }
  if (variant == 0) {
    std::stable_sort(order.begin(), order.end(), [&](int a, int b) {
      if (pr.parts[a].size() != pr.parts[b].size()) return pr.parts[a].size() > pr.parts[b].size();
      return pr.gain[a] > pr.gain[b];
    });
  } else {
    Rng rng(variant * 0x9E3779B97F4A7C15ULL + 17ULL);
    std::vector<double> score(pr.parts.size());
    for (size_t c = 0; c < pr.parts.size(); ++c) score[c] = pr.gain[c] * (0.65 + 0.7 * rng.uni());
    std::stable_sort(order.begin(), order.end(), [&](int a, int b) {
      if (pr.parts[a].size() != pr.parts[b].size()) return pr.parts[a].size() > pr.parts[b].size();
      return score[a] > score[b];
    });
  }
  std::vector<int> pool, need(pr.n_orig);
  for (int c : order) {
    std::fill(need.begin(), need.end(), 0);
    for (const Part& p : pr.parts[c]) ++need[p.type];
    int n = std::numeric_limits<int>::max();
    for (int t = 0; t < pr.n_orig; ++t)
      if (need[t] > 0) n = std::min(n, left[t] / need[t]);
    for (int t = 0; t < pr.n_orig; ++t) left[t] -= n * need[t];
    pool.insert(pool.end(), n, pr.n_orig + c);
  }
  for (int t = 0; t < pr.n_orig; ++t) pool.insert(pool.end(), left[t], t);
  return pool;
}

std::vector<int> pair_pool_mode(const Pairing& pr, int n_sets, int mode, uint64_t seed) {
  if (mode == 0) return pair_pool(pr, n_sets, 0, 1000);
  return pair_pool(pr, n_sets, seed + static_cast<uint64_t>(mode), 0);
}

std::vector<Item> expand_pairs(const Pairing& pr, const std::vector<Item>& items) {
  std::vector<Item> out;
  for (const Item& it : items) {
    if (it.type < pr.n_orig) {
      out.push_back(it);
      continue;
    }
    const double c = std::cos(it.pose.th), s = std::sin(it.pose.th);
    for (const Part& p : pr.parts[it.type - pr.n_orig]) {
      const Vec w = rotate(Vec{p.rel.x, p.rel.y}, c, s);
      out.push_back({p.type, {it.pose.th + p.rel.th, it.pose.x + w.x, it.pose.y + w.y}});
    }
  }
  return out;
}
