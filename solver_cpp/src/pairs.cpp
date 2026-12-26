#include "pairs.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <limits>
#include <map>
#include <unordered_set>

#include "search.hpp"

namespace {

constexpr int kDirections = 16;  // approach directions per relative rotation
constexpr int kRefined = 4;      // best contacts refined by coordinate descent

Box merge(const Box& a, const Box& b) {
  return {std::min(a.x0, b.x0), std::min(a.y0, b.y0), std::max(a.x1, b.x1), std::max(a.y1, b.y1)};
}
double box_area(const Box& b) { return (b.x1 - b.x0) * (b.y1 - b.y0); }

struct Contact {
  double da_rel = 0;    // relative rotation applied to the first piece in its own local frame
  Pose pose;            // pose of the second piece in the merge frame
  double area = std::numeric_limits<double>::infinity();  // bounding-box area of the pair
};

void refine_contact(const PieceType& u, const Placed& ga, double W, Contact& c) {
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
  for (double step = 0.05 * u.size; step > 0.05; step *= 0.5) {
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
    }
  }
}

// Second piece u around the first piece t at fixed relative angle da_rel/db_offset: touching poses + refine.
Contact ray_contact(const PieceType& t, const PieceType& u, double da_rel, double db_offset,
                    const int* rots, int n_rots, int n_dirs, double W) {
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
  cs.resize(std::min<size_t>(cs.size(), kRefined));
  for (Contact& c : cs) refine_contact(u, ga, W, c);
  return *std::min_element(cs.begin(), cs.end(), [](const Contact& a, const Contact& b) { return a.area < b.area; });
}

// Interior cavity search: samples a grid inside ga.box so small pieces can nest inside deep concavities
// (crotch notches, curved waistbands, L/U/T/star) that outward ray binary search skips over.
Contact cavity_contact(const PieceType& t, const PieceType& u, double W) {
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
  constexpr int kGrid = 7;
  const double gw = ga.box.x1 - ga.box.x0, gh = ga.box.y1 - ga.box.y0;
  std::vector<Contact> cs;
  const int rots = std::max(t.rots, u.rots) ? (t.rots == 1 || u.rots == 1 ? 1 : 2) : 0;
  for (int r = 0; r < 4; ++r) {
    if (rots && (r % 2 || (r && rots == 1))) continue;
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
  static const int dir_rots[2] = {0, 2};
  // Khóa hướng: hai mảnh trong khối ghép chỉ lệch nhau 0 (hoặc 180) độ, khối ghép chịu cùng giới hạn.
  const int rots = (t.rots || u.rots) ? (t.rots == 1 || u.rots == 1 ? 1 : 2) : 0;
  Contact c;
  if (cavity_mode) {
    c = cavity_contact(t, u, pr.inst.W);
    if (!std::isfinite(c.area)) return -1;
  } else {
    c = rots ? ray_contact(t, u, 0.0, 0.0, dir_rots, rots, kDirections, pr.inst.W)
             : ray_contact(t, u, 0.0, 0.0, all_rots, 4, kDirections, pr.inst.W);
    // Micro-tilt search strictly within [-safe_deg, +safe_deg] for single-piece pairs:
    // allows up to +-2*max_tilt relative tilt between tapered edges (closes wedge gaps) while
    // keeping every constituent piece strictly within max_tilt_deg of 0/90/180/270 deg.
    if (!rots && !group && capped && !pp.strict_tilt && safe_deg > 0.5 && !dl.expired()) {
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
    if (swallow >= 0.55 && c.area <= std::max(box_a, box_b) * 1.05 && weighted_after >= weighted_before + 0.02) {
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
  prep_outline(comp, keyhole(placed_pts(ga), placed_pts(gu)), pr.inst, pp, rots ? 0.0 : 1e30, /*keep_orientation=*/capped);
  comp.rots = rots;
  limit_rotations(comp);
  if (comp.fit_angles.empty()) return -1;
  if (capped && !(comp.fit_axis[0] || comp.fit_axis[1] || comp.fit_axis[2] || comp.fit_axis[3])) return -1;
  comp.rot_w[0] = comp.rot_w[2] = 0.15;  // long side across the sheet preferred (see ml/report.json)
  comp.rot_w[1] = comp.rot_w[3] = 0.35;

  // Frame change of the composite: local = Rot(theta0) * (p - centroid), p in the merge frame.
  const double c0 = std::cos(comp.theta0), s0 = std::sin(comp.theta0);
  const Vec off = rotate(Vec{0, 0} - comp.centroid, c0, s0);
  const Vec pu = rotate(Vec{c.pose.x, c.pose.y} - comp.centroid, c0, s0);
  const Pose to_a{comp.theta0 + c.da_rel, off.x, off.y};
  const Pose to_b{comp.theta0 + c.pose.th, pu.x, pu.y};
  std::vector<Part> parts;
  for (const Part& p : members(pr, a)) parts.push_back({p.type, compose(to_a, p.rel)});
  for (const Part& p : members(pr, b)) parts.push_back({p.type, compose(to_b, p.rel)});

  // Airtight safety guard: reject if any constituent piece would violate max_tilt_deg.
  if (capped) {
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
  // Hai lát kề nhau cao thấp khác nhau (mảnh dài ngắn khác nhau): dời bậc thang sang phía lát hẹp hơn một chút để không đỉnh nào nằm đúng trên biên.
  auto step_at = [&](size_t r, bool wider_left) {  // r: ranh giới giữa lát r và r + 1
    const Slab& s = wider_left ? slabs[r + 1] : slabs[r];
    const double d = std::min(kPad, (s.v1 - s.v0) / 3);
    return slabs[r].v1 + (wider_left ? d : -d);
  };
  const size_t ns = slabs.size();
  for (size_t r = 0; r < ns; ++r) {
    const bool l = r > 0 && std::fabs(slabs[r - 1].lo1 - slabs[r].lo0) > 1e-3, h = r + 1 < ns && std::fabs(slabs[r].lo1 - slabs[r + 1].lo0) > 1e-3;
    push_vu(l ? step_at(r - 1, slabs[r - 1].lo1 < slabs[r].lo0) : slabs[r].v0, slabs[r].lo0);
    push_vu(h ? step_at(r, slabs[r].lo1 < slabs[r + 1].lo0) : slabs[r].v1, slabs[r].lo1);
  }
  for (size_t r = ns; r-- > 0;) {
    const bool l = r > 0 && std::fabs(slabs[r - 1].hi1 - slabs[r].hi0) > 1e-3, h = r + 1 < ns && std::fabs(slabs[r].hi1 - slabs[r + 1].hi0) > 1e-3;
    push_vu(h ? step_at(r, slabs[r].hi1 > slabs[r + 1].hi0) : slabs[r].v1, slabs[r].hi1);
    push_vu(l ? step_at(r - 1, slabs[r - 1].hi1 > slabs[r].hi0) : slabs[r].v0, slabs[r].hi0);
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
  if (std::min(bw, bh) > pr.inst.W - 2 * kEdge || std::max(bw, bh) > pr.inst.L - 2 * kEdge) return -1;

  Poly env = slab_envelope(polys, ux, uy);
  if (env.size() < 3) return -1;
  const double env_area = std::fabs(signed_area(env));
  const double simp_frac = std::max(pp.simplify_frac, 0.002);
  Poly simp = simplify_outer(env, simp_frac * env_area);
  if (simp.size() < 3 || signed_area(simp) <= 0) simp = env;

  const bool capped = pp.max_tilt_deg >= 0.0 && pp.max_tilt_deg < 45.0;
  const double max_rad = capped ? std::max(0.0, pp.max_tilt_deg - 0.01) * kPi / 180.0 : 0.0;

  PieceType comp;
  comp.id = pr.inst.types[types[0]].id + "*stack" + std::to_string(k);
  int rots = 0;  // strictest rotation rule among all members in the stack
  for (int ti : types) {
    const int r = pr.inst.types[ti].rots;
    if (r == 1) {
      rots = 1;
      break;
    }
    if (r == 2) rots = 2;
  }
  prep_outline(comp, std::move(simp), pr.inst, pp, rots ? 0.0 : 1e30, /*keep_orientation=*/capped);
  comp.rots = rots;
  limit_rotations(comp);
  if (comp.fit_angles.empty()) return -1;
  if (capped && !(comp.fit_axis[0] || comp.fit_axis[1] || comp.fit_axis[2] || comp.fit_axis[3])) return -1;
  const double aspect = std::max(bw, bh) / std::max(1.0, std::min(bw, bh));
  if (aspect <= 1.35) {
    comp.rot_w[0] = comp.rot_w[1] = comp.rot_w[2] = comp.rot_w[3] = 0.25;
  } else {
    comp.rot_w[0] = comp.rot_w[2] = 0.15;
    comp.rot_w[1] = comp.rot_w[3] = 0.35;
  }

  const double c0 = std::cos(comp.theta0), s0 = std::sin(comp.theta0);
  std::vector<Part> parts;
  parts.reserve(k);
  for (size_t i = 0; i < k; ++i) {
    const Vec p = rotate(Vec{poses[i].x, poses[i].y} - comp.centroid, c0, s0);
    const Pose rel{comp.theta0 + poses[i].th, p.x, p.y};
    if (capped && axis_deviation(rel.th + pr.inst.types[types[i]].theta0) > max_rad + 1e-6) return -1;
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
  const double max_stack_span = std::min({0.45 * orig.W, 0.45 * orig.L, 450.0});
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
    if (f1 >= 0.78) continue;

    const double sx = min_linear_shift(ga, t, 0.0, 0.0, 0.0, 1.0, 0.0, w + kGap + 2.0);
    const double sy = min_linear_shift(ga, t, 0.0, 0.0, 0.0, 0.0, 1.0, h + kGap + 2.0);
    const double f4_x = std::isfinite(sx) ? (4.0 * t.area) / ((w + 3.0 * sx) * h) : 0.0;
    const double f4_y = std::isfinite(sy) ? (4.0 * t.area) / (w * (h + 3.0 * sy)) : 0.0;
    const bool use_x = f4_x >= f4_y;
    const double ux = use_x ? 1.0 : 0.0, uy = use_x ? 0.0 : 1.0;
    const double step = use_x ? sx : sy;
    const double dim_u = use_x ? w : h, dim_v = use_x ? h : w;
    const double f4 = use_x ? f4_x : f4_y;
    if (!std::isfinite(step) || step <= 0) continue;
    const double marg = t.area / (step * dim_v);
    if (step > 0.78 * dim_u || marg < 0.75 || f4 - f1 < 0.12) continue;

    spoons.push_back({ti, ux, uy, step, dim_u, dim_v, f1});
    spoon_set.insert(ti);

    static const int kSizes[] = {2, 3, 4, 6, 8, 12};
    for (int k : kSizes) {
      if (dl.expired()) break;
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

  // Cross-type co-aligned spoon families (e.g. multiple curved waistband variants of similar curvature); parts may turn 180 degrees.
  if (spoons.size() < 2 || dl.expired()) return;
  std::vector<char> used(spoons.size(), 0);
  for (size_t i = 0; i < spoons.size() && !dl.expired(); ++i) {
    if (used[i]) continue;
    const SpoonInfo& a = spoons[i];
    const PieceType& ta = orig.types[a.type];
    if (ta.rots == 1) continue;
    used[i] = 1;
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
      const bool same_axis = std::fabs(a.ux * b.ux + a.uy * b.uy) > 0.5;
      if (tb.rots == 1 || ((ta.rots || tb.rots) && !same_axis)) continue;
      const double rots[2] = {same_axis ? 0.0 : 0.5 * kPi, same_axis ? kPi : 1.5 * kPi};
      double best_max_s = std::numeric_limits<double>::infinity();
      double best_th = 0.0;
      for (double th : rots) {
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
      if (best_max_s <= 0.72 * std::max(a.dim_u, b.dim_u)) {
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
    for (int sets = 1; sets <= 3 && !dl.expired(); ++sets) {
      const int total_k = sets * qty_sum;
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
        const int cnt = sets * tm.qty;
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
      Box b = geos[0].box;
      for (size_t gi = 1; gi < geos.size(); ++gi) b = merge(b, geos[gi].box);
      const double span_u = std::fabs(a.ux) > 0.5 ? (b.x1 - b.x0) : (b.y1 - b.y0);
      if (span_u > max_stack_span) break;
      const double fk = area_sum / box_area(b);
      const double avg_f1 = f1_sum / static_cast<double>(geos.size());
      if (fk - avg_f1 >= 0.12) register_spoon_composite(pr, types, poses, geos, a.ux, a.uy, fk - avg_f1, pp);
    }
  }
}

}  // namespace

Pairing make_pairs(const Instance& inst, const PrepParams& pp, double min_gain, int max_parts, double budget_s,
                   bool spoon, int max_types, bool only_spoon) {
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
  if (only_spoon) return pr;

  std::vector<int> cand = all_polys;
  if (cand.size() > static_cast<size_t>(max_types)) cand.resize(static_cast<size_t>(max_types));

  std::vector<int> fresh;  // composites created in the last round
  for (size_t i = 0; i < cand.size() && !dl.expired(); ++i)
    for (size_t j = i; j < cand.size() && !dl.expired(); ++j) {
      if (i == j && spoon_set.count(cand[i])) continue;  // already have cleaner slab-envelope spoon stacks
      if (const int c = try_merge(pr, cand[i], cand[j], pp, min_gain, false, dl); c >= 0) fresh.push_back(c);
    }

  // Cavity-filling pairs: nest smaller pieces (including types outside top-8) into concave large pieces.
  for (int big : cand) {
    if (dl.expired()) break;
    if (fill(inst.types[big]) >= 0.88) continue;
    for (int sm : all_polys) {
      if (dl.expired()) break;
      if (sm == big || inst.types[sm].area >= 0.45 * inst.types[big].area) continue;
      if (const int c = try_merge(pr, big, sm, pp, min_gain, true, dl); c >= 0) fresh.push_back(c);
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

namespace {

// Các mảnh mỏng nối tiếp nhau theo hướng (ux, uy), mảnh sau lồng khít vào mảnh trước.
struct Chain {
  std::vector<int> types;
  std::vector<Pose> poses;
  double ux = 1, uy = 0;

  double at(size_t k) const { return ux > 0 ? poses[k].x - poses[0].x : poses[k].y - poses[0].y; }  // mảnh k cách mảnh đầu bao xa
  double length() const { return at(types.size() - 1) + at(std::min<size_t>(1, types.size() - 1)); }  // kể cả bề dày một mảnh
  size_t cut(size_t j, size_t m) const {  // chia đều theo bề dày thành m chồng: mảnh đầu của chồng thứ j
    if (j >= m) return types.size();
    const double want = j * length() / static_cast<double>(m);
    size_t k = 0;
    while (k + 1 < types.size() && std::fabs(at(k + 1) - want) <= std::fabs(at(k) - want)) ++k;
    return k;
  }
};

// Nối các mảnh mỏng (góc 0) thành chuỗi: mỗi lần chọn mảnh phí ít diện tích nhất để đứng tiếp.
class Chainer {
 public:
  Chainer(const Instance& inst, const StackOpts& so) : inst_(inst), so_(so) {}

  std::pair<double, double> dims(int t, double ux) const {  // bề dài theo hướng chồng và hướng ngang
    const Box b = bounds(inst_.types[t].search);
    const double w = b.x1 - b.x0, h = b.y1 - b.y0;
    return ux > 0 ? std::pair<double, double>{w, h} : std::pair<double, double>{h, w};
  }

  std::vector<Chain> build(std::vector<int> small, std::vector<int> left) {
    auto tall = [&](int t) { return std::max(dims(t, 1).first, dims(t, 1).second); };
    std::stable_sort(small.begin(), small.end(), [&](int a, int b) { return tall(a) > tall(b); });
    std::vector<Chain> out;
    for (int first : small)
      while (left[first] > 0) {
        Chain c;
        if (lies(first)) c.ux = 0, c.uy = 1;
        Pose at{0, 0, 0};
        for (int t = first; t >= 0;) {
          c.types.push_back(t);
          c.poses.push_back(at);
          --left[t];
          const int last = t;
          t = next(last, so_.even * dims(first, c.ux).second, c.ux, small, left);
          if (t >= 0) at.x += step(last, t).x, at.y += step(last, t).y;
        }
        out.push_back(std::move(c));
      }
    return out;
  }

 private:
  const Instance& inst_;
  const StackOpts& so_;
  std::map<std::pair<int, int>, Vec> known_;

  bool lies(int t) const { return dims(t, 1).first > dims(t, 1).second; }  // mảnh nằm dài thì chồng theo khổ vải

  // Từ mảnh loại a tới mảnh loại b đứng ngay sau trong chồng: canh giữa theo hướng ngang, trượt theo hướng chồng tới khi chạm.
  Vec step(int a, int b) {
    const auto at = known_.try_emplace({a, b});
    if (at.second) {
      const PieceType &p = inst_.types[a], &q = inst_.types[b];
      const Box bp = bounds(p.search), bq = bounds(q.search);
      const double ux = lies(a) ? 0 : 1, uy = 1 - ux;
      const Vec off{uy * 0.5 * (bp.x0 + bp.x1 - bq.x0 - bq.x1), ux * 0.5 * (bp.y0 + bp.y1 - bq.y0 - bq.y1)};
      Placed g;
      transform_shape(p, {0, 0, 0}, g);
      const double s = min_linear_shift(g, q, 0.0, off.x, off.y, ux, uy, dims(a, ux).first + dims(b, ux).first + 3.0);
      at.first->second = {off.x + (ux > 0 ? s : 0), off.y + (uy > 0 ? s : 0)};
    }
    return at.first->second;
  }

  // Diện tích phí khi hai loại đứng cạnh nhau, trung bình hai thứ tự (gốc tọa độ của mảnh là trọng tâm); vô cực nếu không đủ khít.
  double waste(int a, int b) {
    if (lies(a) != lies(b) || inst_.types[a].rots != inst_.types[b].rots) return 1e300;
    const Vec u = step(a, b), v = step(b, a);
    const double ux = lies(a) ? 0 : 1, area = 0.5 * (inst_.types[a].area + inst_.types[b].area);
    const double room = 0.5 * (lies(a) ? u.y + v.y : u.x + v.x) * std::max(dims(a, ux).second, dims(b, ux).second);
    return area >= so_.fit * room ? room - area : 1e300;
  }

  // Mảnh phí ít nhất khi đứng sau `last` (mảnh hình nêm: xuôi, ngược xen kẽ); xấp xỉ nhau thì mảnh dài trước. -1: không mảnh nào khít.
  int next(int last, double least_across, double ux, const std::vector<int>& small, const std::vector<int>& left) {
    double least = 1e300;
    int t = -1;
    for (int q : small) {
      const double w = left[q] > 0 && dims(q, ux).second >= least_across ? waste(last, q) : 1e300;
      if (w < least - 0.03 * inst_.types[q].area) least = w, t = q;
    }
    return t;
  }
};

// Mỗi chuỗi cắt thành mấy chồng. Chồng đứng xếp kín được một cột theo khổ vải thì đỡ hở, nên tổng số chồng đứng là bội của số
// chồng vừa một cột.
std::vector<size_t> count_stacks(const std::vector<Chain>& chains, const Chainer& ch, double W, const StackOpts& so) {
  std::vector<size_t> cuts, up;
  double high = 0;
  for (size_t k = 0; k < chains.size(); ++k) {
    const Chain& c = chains[k];
    cuts.push_back(static_cast<size_t>(std::ceil(std::max(1.0, c.length() / (c.ux > 0 ? so.wide : so.high)) - 1e-9)));
    if (c.ux <= 0 || c.types.size() < 4) continue;
    up.push_back(k);
    for (int t : c.types) high = std::max(high, ch.dims(t, 0).first);
  }
  const size_t slots = high > 0 ? static_cast<size_t>((W + kGap) / (high + kGap)) : 0;
  double best = 1e300;
  for (size_t want = slots; slots >= 2 && want <= 6 * slots; want += slots) {
    if (want < up.size()) continue;
    std::vector<size_t> m(chains.size(), 1);
    double wide = 0;
    for (size_t left = want - up.size() + 1; left-- > 0;) {  // chồng rộng nhất thì cắt thêm
      size_t top = up[0];
      for (size_t k : up)
        if (chains[k].length() / m[k] > chains[top].length() / m[top]) top = k;
      wide = chains[top].length() / m[top];
      if (left) ++m[top];
    }
    const double off = std::fabs(std::log(wide / so.wide));
    if (off >= best) continue;
    best = off;
    for (size_t k : up) cuts[k] = std::min(m[k], chains[k].types.size() / 2);
  }
  return cuts;
}

// Loại mảnh ghép của chồng gồm các mảnh `ty` ở `po`; chồng y hệt đã có thì dùng lại. -1: không ghép được.
int stack_type(Pairing& pr, const std::vector<int>& ty, const std::vector<Pose>& po, double ux, double uy, const PrepParams& pp) {
  if (ty.size() < 2) return -1;
  for (size_t q = 0; q < pr.parts.size(); ++q) {
    if (pr.is_filler[q] != 2 || pr.parts[q].size() != ty.size()) continue;
    bool same = true;
    for (size_t k = 0; k < ty.size(); ++k) same = same && pr.parts[q][k].type == ty[k];
    if (same) return pr.n_orig + static_cast<int>(q);
  }
  std::vector<Placed> geo(ty.size());
  for (size_t k = 0; k < ty.size(); ++k) transform_shape(pr.inst.types[ty[k]], po[k], geo[k]);
  const int id = register_spoon_composite(pr, ty, po, geo, ux, uy, 0.0, pp);
  if (id >= 0) pr.is_filler.back() = 2;
  return id;
}

}  // namespace

std::vector<int> stack_pool(Pairing& pr, const std::vector<int>& cnt, const PrepParams& pp, const StackOpts& so) {
  double amax = 0;
  for (int t = 0; t < pr.n_orig; ++t)
    if (cnt[t] > 0) amax = std::max(amax, pr.inst.types[t].area);
  std::vector<int> pool, small;
  for (int t = 0; t < pr.n_orig; ++t) {
    if (cnt[t] <= 0) continue;
    const PieceType& p = pr.inst.types[t];
    const Box b = p.circle ? Box{0, 0, 0, 0} : bounds(p.search);
    const double w = b.x1 - b.x0, h = b.y1 - b.y0, longest = std::max(w, h);
    const bool thin = longest >= so.least && longest * longest >= so.slim * p.area;
    if (!p.circle && p.rots == 1 && thin && p.area < (h >= so.post * w ? 0.5 : so.big) * amax) small.push_back(t);
    else pool.insert(pool.end(), cnt[t], t);
  }
  Chainer ch(pr.inst, so);
  const std::vector<Chain> chains = ch.build(small, cnt);
  const std::vector<size_t> cuts = count_stacks(chains, ch, pr.inst.W, so);
  for (size_t ci = 0; ci < chains.size(); ++ci) {
    const Chain& c = chains[ci];
    for (size_t j = 0; j < cuts[ci]; ++j) {
      const size_t a = c.cut(j, cuts[ci]), b = c.cut(j + 1, cuts[ci]);
      const std::vector<int> ty(c.types.begin() + a, c.types.begin() + b);
      const int id = stack_type(pr, ty, {c.poses.begin() + a, c.poses.begin() + b}, c.ux, c.uy, pp);
      if (id >= 0) pool.push_back(id);
      else pool.insert(pool.end(), ty.begin(), ty.end());
    }
  }
  return pool;
}

std::vector<int> side_pairs(Pairing& pr, const std::vector<int>& pool, const PrepParams& pp, double least, double gain, double widest) {
  std::vector<int> left(pr.n_orig, 0), out, ts;
  double amax = 0;
  for (int t : pool) {
    if (t >= pr.n_orig) {
      out.push_back(t);
      continue;
    }
    if (!left[t]++) ts.push_back(t);
    amax = std::max(amax, pr.inst.types[t].area);
  }
  std::sort(ts.begin(), ts.end());
  struct Pair {
    double gain;
    int a, b;
    Pose at;  // chỗ đứng của b khi a ở gốc
  };
  std::vector<Pair> found;
  Placed ga, gb;
  for (int a : ts) {
    const PieceType& p = pr.inst.types[a];
    if (p.circle || p.rots != 1 || p.area < least * amax) continue;
    transform_shape(p, {0, 0, 0}, ga);
    const Box A = ga.box;
    const double wa = A.x1 - A.x0, ha = A.y1 - A.y0;
    for (int b : ts) {
      const PieceType& q = pr.inst.types[b];
      if (q.circle || q.rots != 1 || q.area < least * amax || (a == b && left[a] < 2)) continue;
      const Box B = bounds(q.search);
      const double wb = B.x1 - B.x0, hb = B.y1 - B.y0, low = std::min(ha, hb);
      if (low < 0.75 * std::max(ha, hb) || wa + wb > widest) continue;
      Pair best{gain, a, b, {}};
      for (double y : {A.y0 - B.y0, 0.5 * (A.y0 + A.y1 - B.y0 - B.y1), A.y1 - B.y1}) {  // canh đáy, canh giữa, canh đỉnh
        const double high = std::max(A.y1, B.y1 + y) - std::min(A.y0, B.y0 + y), side = A.x1 - B.x0 + kGap;  // side: hai khung vừa chạm nhau
        const double need = (gain * (p.area + q.area) + (high - std::max(ha, hb)) * (wa + wb)) / low;  // phải gối lên nhau ít nhất chừng này
        transform_shape(q, {0, side - need, y}, gb);
        if (need >= std::min(wa, wb) || conflict(ga, gb, kGap + 2e-5)) continue;
        const double s = min_linear_shift(ga, q, 0.0, 0.0, y, 1.0, 0.0, side + 1.0);
        const double g = ((side - s) * low - (high - std::max(ha, hb)) * (wa + wb)) / (p.area + q.area);
        if (std::isfinite(s) && g > best.gain) best.gain = g, best.at = {0, s, y};
      }
      if (best.gain > gain) found.push_back(best);
    }
  }
  std::stable_sort(found.begin(), found.end(), [](const Pair& x, const Pair& y) { return x.gain > y.gain; });
  for (const Pair& c : found) {
    const int n = c.a == c.b ? left[c.a] / 2 : std::min(left[c.a], left[c.b]);
    if (n <= 0) continue;
    std::vector<Placed> geo(2);
    transform_shape(pr.inst.types[c.a], {0, 0, 0}, geo[0]);
    transform_shape(pr.inst.types[c.b], c.at, geo[1]);
    const int id = register_spoon_composite(pr, {c.a, c.b}, {{0, 0, 0}, c.at}, geo, 1.0, 0.0, 0.0, pp);
    if (id < 0) continue;
    left[c.a] -= n;
    left[c.b] -= n;
    out.insert(out.end(), n, id);
  }
  for (int t : ts) out.insert(out.end(), left[t], t);
  return out;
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
