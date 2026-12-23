#include "pairs.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <limits>

#include "search.hpp"

namespace {

constexpr int kMaxTypes = 12;    // largest piece types considered for pairing (still bounded by budget_s)
constexpr int kMaxCavityPartners = 32;  // smaller piece types tried inside deep concave hosts
constexpr int kDirections = 16;  // approach directions per relative rotation
constexpr int kRefined = 4;      // best contacts refined by coordinate descent
constexpr double kAngleTolDeg = 1e-6;

double fill(const PieceType& t);

double norm_deg(double d) {
  d = std::fmod(d, 360.0);
  if (d < 0.0) d += 360.0;
  if (d >= 360.0 - kAngleTolDeg) d = 0.0;
  return d;
}

bool angle_in_set(double deg, const std::vector<double>& allowed) {
  for (double a : allowed)
    if (std::fabs(std::remainder(deg - a, 360.0)) <= kAngleTolDeg) return true;
  return false;
}

std::vector<double> global_angles_deg(bool one_way, double tilt) {
  std::vector<double> deg = {0.0};
  const double td = tilt * 180.0 / kPi;
  if (tilt > 0.0) {
    deg.push_back(-td);
    deg.push_back(td);
  }
  if (!one_way) {
    deg.push_back(180.0);
    if (tilt > 0.0) {
      deg.push_back(180.0 - td);
      deg.push_back(180.0 + td);
    }
  }
  return normalize_angles(std::move(deg));
}

std::vector<double> allowed_set_deg(const PieceType& t, bool one_way, double tilt) {
  if (!t.allowed_angles.empty()) return t.allowed_angles;
  return global_angles_deg(one_way, tilt);
}

std::vector<double> construction_angles_deg(const PieceType& t, bool one_way) {
  if (!t.allowed_angles.empty()) return t.allowed_angles;
  return one_way ? std::vector<double>{0.0} : std::vector<double>{0.0, 180.0};
}

std::vector<double> subsample_angles(const std::vector<double>& ang, size_t cap) {
  if (ang.size() <= cap) return ang;
  std::vector<double> out;
  out.reserve(cap);
  for (size_t k = 0; k < cap; ++k) out.push_back(ang[(k * ang.size()) / cap]);
  return out;
}

bool shift_invariant_180(const std::vector<double>& ang) {
  for (double d : ang)
    if (!angle_in_set(norm_deg(d + 180.0), ang)) return false;
  return true;
}

Box merge(const Box& a, const Box& b) {
  return {std::min(a.x0, b.x0), std::min(a.y0, b.y0), std::max(a.x1, b.x1), std::max(a.y1, b.y1)};
}
double box_area(const Box& b) { return (b.x1 - b.x0) * (b.y1 - b.y0); }

struct Contact {
  Pose pose;            // pose of the second piece in the frame of the first
  double area = std::numeric_limits<double>::infinity();  // bounding-box area of the pair
};

// Second piece u around the first piece (fixed at ga): touching poses, then the tightest one.
Contact best_contact(const PieceType& t, const PieceType& u, const Placed& ga, double W, bool grain,
                     const std::vector<double>& angles) {
  if (angles.empty()) return {};
  Placed gu, gu_base;
  const double max_h = grain ? (W - 2 * kEdge) : W;
  auto free_shift = [&](double x, double y) {
    translated(gu_base, x, y, gu);
    return !conflict(ga, gu, kGap + 1e-6);  // margin: frame changes must not push parts below kGap
  };
  auto area_shift = [&](double x, double y) {
    const Box ub{gu_base.box.x0 + x, gu_base.box.y0 + y, gu_base.box.x1 + x, gu_base.box.y1 + y};
    const Box b = merge(ga.box, ub);
    return b.y1 - b.y0 > max_h ? std::numeric_limits<double>::infinity() : box_area(b);
  };
  const double t_box_a = box_area(ga.box);
  const double t_fill = grain && t_box_a > 0.0 ? (t.area / t_box_a) : fill(t);
  const int grid_n = grain ? (t_fill < 0.68 ? 9 : 7) : 5;
  std::vector<Contact> cs;
  const double far = t.size + u.size + 2 * kGap;
  for (double th : angles) {
    transform_shape(u, {th, 0.0, 0.0}, gu_base);
    if (gu_base.box.y1 - gu_base.box.y0 > max_h) continue;
    for (int d = 0; d < kDirections; ++d) {
      const double phi = 2 * kPi * d / kDirections;
      const double cx = std::cos(phi), cy = std::sin(phi);
      double lo = 0, hi = far;  // conflict at lo (centres coincide), free at hi
      for (int it = 0; it < 30; ++it) {
        const double mid = 0.5 * (lo + hi);
        (free_shift(mid * cx, mid * cy) ? hi : lo) = mid;
      }
      const Pose p{th, hi * cx, hi * cy};
      cs.push_back({p, area_shift(p.x, p.y)});
    }
    // Concave cavity search: ray binary search assumes monotonicity from the origin, which misses
    // interior pockets (L/T/U/C/crotch cutouts). When piece t is deeply concave, probe a grid
    // inside its bounding box to catch interlocking and cavity-nested poses before refinement.
    if (t_fill < 0.72 && u.area <= t.area * 1.05) {
      const double w = ga.box.x1 - ga.box.x0, h = ga.box.y1 - ga.box.y0;
      for (int gx = 0; gx < grid_n; ++gx) {
        for (int gy = 0; gy < grid_n; ++gy) {
          const double px = ga.box.x0 + (gx + 0.5) * w / grid_n;
          const double py = ga.box.y0 + (gy + 0.5) * h / grid_n;
          if (free_shift(px, py)) cs.push_back({{th, px, py}, area_shift(px, py)});
        }
      }
    }
  }
  if (cs.empty()) return {};
  std::sort(cs.begin(), cs.end(), [](const Contact& a, const Contact& b) { return a.area < b.area; });
  cs.resize(std::min<size_t>(cs.size(), kRefined));
  static const double dirs[8][2] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}, {1, 1}, {1, -1}, {-1, 1}, {-1, -1}};
  for (Contact& c : cs) {
    if (!std::isfinite(c.area)) continue;
    transform_shape(u, {c.pose.th, 0.0, 0.0}, gu_base);
    for (double step = 0.05 * u.size; step > 0.05; step *= 0.5) {
      for (bool moved = true; moved;) {
        moved = false;
        for (const auto& d : dirs) {
          const double nx = c.pose.x + d[0] * step, ny = c.pose.y + d[1] * step;
          const double a = area_shift(nx, ny);
          if (a < c.area - 1e-9 && free_shift(nx, ny)) {
            c = {{c.pose.th, nx, ny}, a};
            moved = true;
          }
        }
      }
    }
  }
  return *std::min_element(cs.begin(), cs.end(), [](const Contact& a, const Contact& b) { return a.area < b.area; });
}

// Keyhole outline: a from its vertex closest to b (preferring a non-crossing bridge for concave
// pockets), bridge, all of b, bridge back.
Poly keyhole(const Poly& a, const Poly& b) {
  auto bridge_clear = [&](size_t ia, size_t ib) {
    const Vec p = a[ia], q = b[ib];
    const size_t na = a.size(), nb = b.size();
    for (size_t k = 0; k < na; ++k) {
      const size_t kn = (k + 1) % na;
      if (k == ia || kn == ia) continue;
      if (segs_intersect(p, q, a[k], a[kn])) return false;
    }
    for (size_t k = 0; k < nb; ++k) {
      const size_t kn = (k + 1) % nb;
      if (k == ib || kn == ib) continue;
      if (segs_intersect(p, q, b[k], b[kn])) return false;
    }
    return true;
  };
  size_t ia = 0, ib = 0, ia_any = 0, ib_any = 0;
  double best_clear = std::numeric_limits<double>::infinity();
  double best_any = std::numeric_limits<double>::infinity();
  for (size_t i = 0; i < a.size(); ++i)
    for (size_t j = 0; j < b.size(); ++j) {
      const double d2 = norm2(a[i] - b[j]);
      if (d2 < best_any) {
        best_any = d2;
        ia_any = i;
        ib_any = j;
      }
      if (d2 < best_clear && bridge_clear(i, j)) {
        best_clear = d2;
        ia = i;
        ib = j;
      }
    }
  if (!std::isfinite(best_clear)) {
    ia = ia_any;
    ib = ib_any;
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
int try_merge(Pairing& pr, int a, int b, const PrepParams& pp, double min_gain, bool grain, bool one_way,
              double tilt) {
  const PieceType t = pr.inst.types[a], u = pr.inst.types[b];  // copies: types grows below
  const std::vector<Part> mem_a = members(pr, a), mem_b = members(pr, b);
  bool any_piece_angles = false;
  for (const Part& p : mem_a) any_piece_angles = any_piece_angles || !pr.inst.types[p.type].allowed_angles.empty();
  for (const Part& p : mem_b) any_piece_angles = any_piece_angles || !pr.inst.types[p.type].allowed_angles.empty();
  const bool use_grain = grain || any_piece_angles;

  std::vector<double> cand_a_rad, cand_b_rad;
  if (!use_grain) {
    cand_a_rad.push_back(0.0);
    for (int r = 0; r < 4; ++r) cand_b_rad.push_back(r * kPi / 2);
  } else if (!any_piece_angles) {
    cand_a_rad.push_back(-t.theta0);
    cand_b_rad.push_back(-u.theta0);
    if (!one_way) cand_b_rad.push_back(kPi - u.theta0);
  } else {
    std::vector<double> ang_a = construction_angles_deg(t, one_way);
    std::vector<double> ang_b = construction_angles_deg(u, one_way);
    if (ang_a.empty() || ang_b.empty()) return -1;
    std::vector<double> fit_a;
    Placed gt;
    for (double deg : ang_a) {
      transform_shape(t, {deg * kPi / 180.0 - t.theta0, 0.0, 0.0}, gt);
      if (gt.box.y1 - gt.box.y0 <= pr.inst.W - 2 * kEdge) fit_a.push_back(deg);
    }
    if (fit_a.empty()) return -1;
    if (fit_a.size() == 2 && shift_invariant_180(fit_a) && shift_invariant_180(ang_b)) fit_a.resize(1);
    fit_a = subsample_angles(fit_a, 4);
    ang_b = subsample_angles(ang_b, 8);
    for (double deg : fit_a) cand_a_rad.push_back(deg * kPi / 180.0 - t.theta0);
    for (double deg : ang_b) cand_b_rad.push_back(deg * kPi / 180.0 - u.theta0);
  }

  Pose pose_a{0, 0, 0};
  Placed ga, gu;
  Contact c;
  for (double th_a : cand_a_rad) {
    const Pose pa{th_a, 0.0, 0.0};
    Placed ga_cand;
    transform_shape(t, pa, ga_cand);
    if (use_grain && ga_cand.box.y1 - ga_cand.box.y0 > pr.inst.W - 2 * kEdge) continue;
    const Contact cc = best_contact(t, u, ga_cand, pr.inst.W, use_grain, cand_b_rad);
    if (cc.area < c.area) {
      c = cc;
      pose_a = pa;
      ga = std::move(ga_cand);
    }
  }
  if (!std::isfinite(c.area)) return -1;
  // Two pieces: the pair must fill its box better than separate boxes. Groups (a member is already a
  // composite): the merged box must save min_gain of the two separate boxes, i.e. less waste.
  const bool group = a >= pr.n_orig || b >= pr.n_orig;
  double fill_a, fill_b, boxes;
  if (use_grain) {
    Placed gu0;
    transform_shape(u, {c.pose.th, 0.0, 0.0}, gu0);
    const double box_a = box_area(ga.box), box_b = box_area(gu0.box);
    if (!(box_a > 0 && box_b > 0)) return -1;
    fill_a = t.area / box_a;
    fill_b = u.area / box_b;
    boxes = box_a + box_b;
  } else {
    fill_a = fill(t);
    fill_b = fill(u);
    boxes = t.area / fill_a + u.area / fill_b;
  }
  const double gain = group ? 1.0 - c.area / boxes
                            : use_grain ? (t.area + u.area) / c.area - (t.area + u.area) / boxes
                                        : (t.area + u.area) / c.area - std::max(fill_a, fill_b);
  if (!(gain >= min_gain)) return -1;

  PieceType comp;
  comp.id = t.id + "+" + u.id;
  if (any_piece_angles) {
    // World angle of each original part at composite world angle 0 deg (construction frame).
    struct PartAngle {
      double delta_deg;
      std::vector<double> allowed;
    };
    std::vector<PartAngle> req;
    req.reserve(mem_a.size() + mem_b.size());
    for (const Part& p : mem_a) {
      const PieceType& pt = pr.inst.types[p.type];
      req.push_back({norm_deg((pose_a.th + p.rel.th + pt.theta0) * 180.0 / kPi), allowed_set_deg(pt, one_way, tilt)});
    }
    for (const Part& p : mem_b) {
      const PieceType& pt = pr.inst.types[p.type];
      req.push_back({norm_deg((c.pose.th + p.rel.th + pt.theta0) * 180.0 / kPi), allowed_set_deg(pt, one_way, tilt)});
    }
    std::vector<double> inter;
    for (double a0 : req[0].allowed) {
      const double phi_c = norm_deg(a0 - req[0].delta_deg);
      bool ok = true;
      for (size_t k = 1; k < req.size() && ok; ++k)
        ok = angle_in_set(norm_deg(phi_c + req[k].delta_deg), req[k].allowed);
      if (ok) inter.push_back(phi_c);
    }
    comp.allowed_angles = normalize_angles(std::move(inter));
    if (comp.allowed_angles.empty()) return -1;
  }

  transform_shape(u, c.pose, gu);
  prep_outline(comp, keyhole(ga.pts, gu.pts), pr.inst, pp);
  if (any_piece_angles) {
    if (comp.fit_angles.empty()) return -1;
    std::vector<double> fit_deg;
    for (double th : comp.fit_angles) fit_deg.push_back(norm_deg((th + comp.theta0) * 180.0 / kPi));
    comp.allowed_angles = normalize_angles(std::move(fit_deg));
    if (comp.allowed_angles.empty()) return -1;
  } else if (grain) {
    Placed gc;
    transform_shape(comp, {-comp.theta0, 0, 0}, gc);
    if (gc.box.y1 - gc.box.y0 > pr.inst.W - 2 * kEdge || gc.box.x1 - gc.box.x0 > pr.inst.L - 2 * kEdge) return -1;
  } else if (comp.fit_angles.empty()) {
    return -1;
  }
  comp.rot_w[0] = comp.rot_w[2] = 0.15;  // long side across the sheet preferred (see ml/report.json)
  comp.rot_w[1] = comp.rot_w[3] = 0.35;
  // Frame change of the composite: local = Rot(theta0) * (p - centroid), p in the frame of ga/gu.
  const double c0 = std::cos(comp.theta0), s0 = std::sin(comp.theta0);
  const Vec off = rotate(Vec{0, 0} - comp.centroid, c0, s0);
  const Vec pu = rotate(Vec{c.pose.x, c.pose.y} - comp.centroid, c0, s0);
  const Pose to_a{comp.theta0 + pose_a.th, off.x, off.y}, to_b{comp.theta0 + c.pose.th, pu.x, pu.y};
  std::vector<Part> parts;
  for (const Part& p : mem_a) parts.push_back({p.type, compose(to_a, p.rel)});
  for (const Part& p : mem_b) parts.push_back({p.type, compose(to_b, p.rel)});
  pr.parts.push_back(std::move(parts));
  pr.gain.push_back(gain);
  pr.inst.types.push_back(std::move(comp));
  return static_cast<int>(pr.inst.types.size()) - 1;
}

double snap_grain_angle(const PieceType& t, double th, bool one_way, double tilt) {
  if (t.circle) return 0.0;
  const double phi = th + t.theta0;
  double best_phi = 0.0, best_err = std::numeric_limits<double>::infinity();
  auto consider = [&](double target_phi) {
    const double err = std::fabs(std::remainder(phi - target_phi, 2.0 * kPi));
    if (err < best_err) {
      best_err = err;
      best_phi = target_phi;
    }
  };
  if (!t.allowed_angles.empty()) {
    for (double deg : t.allowed_angles) consider(deg * kPi / 180.0);
    return best_err < 1e-4 ? (best_phi - t.theta0) : th;
  }
  consider(0.0);
  if (tilt > 0.0) {
    consider(-tilt);
    consider(tilt);
  }
  if (!one_way) {
    consider(kPi);
    if (tilt > 0.0) {
      consider(kPi - tilt);
      consider(kPi + tilt);
    }
  }
  return best_err < 1e-4 ? (best_phi - t.theta0) : th;
}

}  // namespace

Pairing make_pairs(const Instance& inst, const PrepParams& pp, double min_gain, int max_parts, double budget_s,
                   bool grain, bool one_way, double tilt) {
  constexpr size_t kSeeds = 8;  // best new composites carried into the next merging round
  using Clock = std::chrono::steady_clock;
  const Deadline dl{Clock::now() + std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(budget_s))};
  Pairing pr;
  pr.inst = inst;
  pr.n_orig = static_cast<int>(inst.types.size());
  std::vector<int> all_cand;
  for (int t = 0; t < pr.n_orig; ++t)
    // pieces locked to the fabric repeat stay single: a rigid composite would fix their relative phase
    if (!inst.types[t].circle && inst.types[t].qty > 0 && inst.types[t].match_group < 0) all_cand.push_back(t);
  std::sort(all_cand.begin(), all_cand.end(), [&](int a, int b) { return inst.types[a].area > inst.types[b].area; });
  std::vector<int> cand = all_cand;
  if (cand.size() > kMaxTypes) cand.resize(kMaxTypes);

  std::vector<int> fresh;  // composites created in the last round
  for (size_t i = 0; i < cand.size() && !dl.expired(); ++i)
    for (size_t j = i; j < cand.size() && !dl.expired(); ++j)
      if (const int c = try_merge(pr, cand[i], cand[j], pp, min_gain, grain, one_way, tilt); c >= 0)
        fresh.push_back(c);

  // Concave cavity extension: nest smaller pieces (beyond kMaxTypes) into deeply concave large hosts.
  if ((grain || inst.has_piece_angles) && all_cand.size() > kMaxTypes && !dl.expired()) {
    struct Host {
      int type;
      double void_area;
    };
    std::vector<Host> hosts;
    Placed gh;
    for (int h : cand) {
      const PieceType& ht = inst.types[h];
      const auto ang = construction_angles_deg(ht, one_way);
      if (ang.empty()) continue;
      transform_shape(ht, {ang[0] * kPi / 180.0 - ht.theta0, 0.0, 0.0}, gh);
      const double ba = box_area(gh.box);
      const double hf = ba > 0.0 ? ht.area / ba : 1.0;
      if (hf < 0.72) hosts.push_back({h, ba - ht.area});
    }
    std::sort(hosts.begin(), hosts.end(), [](const Host& x, const Host& y) { return x.void_area > y.void_area; });
    const size_t lim = std::min<size_t>(all_cand.size(), kMaxCavityPartners);
    for (const Host& h : hosts) {
      for (size_t j = kMaxTypes; j < lim && !dl.expired(); ++j) {
        const int s = all_cand[j];
        if (inst.types[s].area > 0.65 * inst.types[h.type].area) continue;
        if (const int c = try_merge(pr, h.type, s, pp, min_gain, grain, one_way, tilt); c >= 0) fresh.push_back(c);
      }
    }
  }

  auto size_of = [&](int x) { return x < pr.n_orig ? 1 : static_cast<int>(pr.parts[x - pr.n_orig].size()); };
  auto gain_of = [&](int x) { return pr.gain[x - pr.n_orig]; };
  std::vector<int> partners = cand;  // pieces and the composites kept as seeds so far
  while (max_parts > 2 && !fresh.empty() && !dl.expired()) {
    std::sort(fresh.begin(), fresh.end(), [&](int a, int b) { return gain_of(a) > gain_of(b); });
    if (fresh.size() > kSeeds) fresh.resize(kSeeds);
    partners.insert(partners.end(), fresh.begin(), fresh.end());
    std::vector<int> next;
    for (size_t i = 0; i < fresh.size() && !dl.expired(); ++i) {
      for (int x : partners) {
        if (dl.expired()) break;
        // each unordered pair of seeds once
        const auto pos = std::find(fresh.begin(), fresh.end(), x);
        if (pos != fresh.end() && pos - fresh.begin() < static_cast<long>(i)) continue;
        if (size_of(fresh[i]) + size_of(x) > max_parts) continue;
        if (const int c = try_merge(pr, fresh[i], x, pp, min_gain, grain, one_way, tilt); c >= 0) next.push_back(c);
      }
    }
    fresh = std::move(next);
  }
  return pr;
}

std::vector<int> pair_pool(const Pairing& pr, int n_sets) {
  std::vector<int> left(pr.n_orig);
  for (int t = 0; t < pr.n_orig; ++t) left[t] = pr.inst.types[t].qty * n_sets;
  std::vector<int> order(pr.parts.size());
  for (size_t c = 0; c < order.size(); ++c) order[c] = static_cast<int>(c);
  std::stable_sort(order.begin(), order.end(), [&](int a, int b) {
    if (pr.parts[a].size() != pr.parts[b].size()) return pr.parts[a].size() > pr.parts[b].size();
    return pr.gain[a] > pr.gain[b];
  });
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

std::vector<Item> expand_pairs(const Pairing& pr, const std::vector<Item>& items, bool grain, bool one_way,
                               double tilt) {
  std::vector<Item> out;
  for (const Item& it : items) {
    if (it.type < pr.n_orig) {
      out.push_back(it);
      continue;
    }
    const double c = std::cos(it.pose.th), s = std::sin(it.pose.th);
    for (const Part& p : pr.parts[it.type - pr.n_orig]) {
      const Vec w = rotate(Vec{p.rel.x, p.rel.y}, c, s);
      double th = it.pose.th + p.rel.th;
      if (grain || !pr.inst.types[p.type].allowed_angles.empty())
        th = snap_grain_angle(pr.inst.types[p.type], th, one_way, tilt);
      out.push_back({p.type, {th, it.pose.x + w.x, it.pose.y + w.y}});
    }
  }
  return out;
}
