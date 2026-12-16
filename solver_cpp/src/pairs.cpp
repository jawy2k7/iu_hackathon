#include "pairs.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <limits>

#include "search.hpp"

namespace {

constexpr int kMaxTypes = 8;     // only the largest piece types are paired
constexpr int kDirections = 16;  // approach directions per relative rotation
constexpr int kRefined = 4;      // best contacts refined by coordinate descent

Box merge(const Box& a, const Box& b) {
  return {std::min(a.x0, b.x0), std::min(a.y0, b.y0), std::max(a.x1, b.x1), std::max(a.y1, b.y1)};
}
double box_area(const Box& b) { return (b.x1 - b.x0) * (b.y1 - b.y0); }

Poly convex_hull(std::vector<Vec> pts) {
  const size_t n = pts.size();
  if (n <= 3) return pts;
  std::sort(pts.begin(), pts.end(), [](Vec a, Vec b) { return a.x != b.x ? a.x < b.x : a.y < b.y; });
  Poly h;
  h.reserve(2 * n);
  for (Vec p : pts) {
    while (h.size() >= 2 && cross(h.back() - h[h.size() - 2], p - h[h.size() - 2]) <= 0) h.pop_back();
    h.push_back(p);
  }
  const size_t lo = h.size() + 1;
  for (size_t i = n; i-- > 0;) {
    Vec p = pts[i];
    while (h.size() >= lo && cross(h.back() - h[h.size() - 2], p - h[h.size() - 2]) <= 0) h.pop_back();
    h.push_back(p);
  }
  if (!h.empty()) h.pop_back();
  return h;
}

// Minimum bounding rectangle area of the union of two polygons (exact over hull edge orientations).
double merged_mbr_area(const Poly& a, const Poly& b, double W) {
  std::vector<Vec> all;
  all.reserve(a.size() + b.size());
  all.insert(all.end(), a.begin(), a.end());
  all.insert(all.end(), b.begin(), b.end());
  const Poly h = convex_hull(std::move(all));
  if (h.size() < 3) return std::numeric_limits<double>::infinity();
  double best = std::numeric_limits<double>::infinity();
  for (size_t i = 0; i < h.size(); ++i) {
    const Vec e = h[(i + 1) % h.size()] - h[i];
    const double len = norm(e);
    if (len < 1e-9) continue;
    const double c = e.x / len, s = -e.y / len;  // rotate edge onto +x
    double x0 = std::numeric_limits<double>::infinity(), x1 = -x0, y0 = x0, y1 = -x0;
    for (Vec v : h) {
      const double rx = c * v.x - s * v.y, ry = s * v.x + c * v.y;
      x0 = std::min(x0, rx);
      x1 = std::max(x1, rx);
      y0 = std::min(y0, ry);
      y1 = std::max(y1, ry);
    }
    const double w = x1 - x0, ht = y1 - y0;
    if (std::min(w, ht) > W - 2 * kEdge) continue;
    best = std::min(best, w * ht);
  }
  return best;
}

// Up to 2 longest hull edges tilted more than 3 deg from the axes (for slanted wedge mating).
std::vector<double> slanted_edge_angles(const PieceType& t) {
  const Poly h = convex_hull(t.search);
  struct Edge {
    double len, ang;
  };
  std::vector<Edge> es;
  const double min_len = 0.18 * t.size;
  for (size_t i = 0; i < h.size(); ++i) {
    const Vec e = h[(i + 1) % h.size()] - h[i];
    const double len = norm(e);
    if (len < min_len) continue;
    const double ang = std::atan2(e.y, e.x);
    double rem = std::fmod(ang, kPi / 2);
    if (rem < 0) rem += kPi / 2;
    if (std::min(rem, kPi / 2 - rem) > 3.0 * kPi / 180.0) es.push_back({len, ang});
  }
  std::sort(es.begin(), es.end(), [](const Edge& a, const Edge& b) { return a.len > b.len; });
  std::vector<double> out;
  for (const Edge& e : es) {
    bool dup = false;
    for (double a : out) {
      double d = std::fmod(std::fabs(e.ang - a), kPi);
      if (std::min(d, kPi - d) < 0.05) dup = true;
    }
    if (!dup) out.push_back(e.ang);
    if (out.size() >= 2) break;
  }
  return out;
}

double wrap_2pi(double a) {
  a = std::fmod(a, 2 * kPi);
  return a < 0 ? a + 2 * kPi : a;
}

double tilt_deg_rad(double th) {
  double d = std::fmod(th * 180.0 / kPi, 90.0);
  if (d < 0) d += 90.0;
  return std::min(d, 90.0 - d);
}

bool within_tilt(double th, const PrepParams& pp) {
  if (pp.max_tilt_deg >= 45.0) return true;
  const double deg = tilt_deg_rad(th);
  return pp.strict_tilt ? (deg < pp.max_tilt_deg - 0.02) : (deg <= pp.max_tilt_deg - 0.02);
}

struct Contact {
  Pose pose;            // pose of the second piece in the frame of the first
  double area = 0;      // bounding-box (or MBR) area of the pair
  bool slanted = false;
};

// Second piece u around the first piece (fixed at the origin): touching poses, then the tightest one.
Contact best_contact(const PieceType& t, const PieceType& u, const Placed& ga, double W,
                     const PrepParams& pp, bool allow_slanted_u, bool filler_mode) {
  Placed gu;
  auto free_at = [&](const Pose& p) {
    transform_shape(u, p, gu);
    return !conflict(ga, gu, kGap + 1e-6);  // margin: frame changes must not push parts below kGap
  };
  auto area_at = [&](const Pose& p, bool use_mbr) {
    transform_shape(u, p, gu);
    if (use_mbr) return merged_mbr_area(ga.pts, gu.pts, W);
    const Box b = merge(ga.box, gu.box);
    return b.y1 - b.y0 > W ? std::numeric_limits<double>::infinity() : box_area(b);
  };

  // Build candidate relative orientations: always 4 cardinal; optionally tilt-safe slanted mating / fillers.
  const bool unrestricted = pp.max_tilt_deg >= 45.0;
  std::vector<std::pair<double, bool>> angles;
  for (int r = 0; r < 4; ++r) angles.push_back({r * kPi / 2, false});
  if (allow_slanted_u) {
    auto add_ang = [&](double th) {
      th = wrap_2pi(th);
      if (!unrestricted && !within_tilt(th + u.theta0, pp)) return;
      for (const auto& [a, _] : angles) {
        const double d = std::fabs(th - a);
        if (std::min(d, 2 * kPi - d) < 0.03) return;
      }
      angles.push_back({th, true});
    };
    if (filler_mode) {
      if (unrestricted) {
        for (int r = 0; r < 4; ++r) add_ang((r + 0.5) * kPi / 2);
      } else {
        for (double off_deg : {-6.0, 6.0}) {
          const double off = off_deg * kPi / 180.0;
          for (int r = 0; r < 4 && angles.size() < 8; ++r) add_ang(r * kPi / 2 + off);
        }
      }
    } else {
      const auto at = slanted_edge_angles(t);
      const auto au = slanted_edge_angles(u);
      for (double a : at) {
        for (double b : au) {
          add_ang(a - b + kPi);  // anti-parallel mating to cancel slanted wedges
          add_ang(a - b);
          if (angles.size() >= 8) break;
        }
        if (angles.size() >= 8) break;
      }
    }
  }

  std::vector<Contact> cs;
  const double far = t.size + u.size + 2 * kGap;
  for (const auto& [th, is_slanted] : angles) {
    const int ndir = is_slanted ? 12 : kDirections;
    for (int d = 0; d < ndir; ++d) {
      const double phi = 2 * kPi * d / ndir;
      const double cx = std::cos(phi), cy = std::sin(phi);
      double lo = 0, hi = far;  // conflict at lo (centres coincide), free at hi
      for (int it = 0; it < 26; ++it) {
        const double mid = 0.5 * (lo + hi);
        (free_at({th, mid * cx, mid * cy}) ? hi : lo) = mid;
      }
      const Pose p{th, hi * cx, hi * cy};
      cs.push_back({p, area_at(p, is_slanted), is_slanted});
    }
  }
  std::sort(cs.begin(), cs.end(), [](const Contact& a, const Contact& b) { return a.area < b.area; });
  cs.resize(std::min<size_t>(cs.size(), kRefined));
  static const double dirs[8][2] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}, {1, 1}, {1, -1}, {-1, 1}, {-1, -1}};
  for (Contact& c : cs) {
    for (double step = 0.05 * u.size; step > 0.05; step *= 0.5) {
      for (bool moved = true; moved;) {
        moved = false;
        for (const auto& d : dirs) {
          const Pose q{c.pose.th, c.pose.x + d[0] * step, c.pose.y + d[1] * step};
          const double a = area_at(q, c.slanted);
          if (a < c.area - 1e-9 && free_at(q)) {
            c = {q, a, c.slanted};
            moved = true;
          }
        }
      }
    }
  }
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
int try_merge(Pairing& pr, int a, int b, const PrepParams& pp, double min_gain, bool filler_mode = false) {
  const PieceType t = pr.inst.types[a], u = pr.inst.types[b];  // copies: types grows below
  Placed ga, gu;
  transform_shape(t, {0, 0, 0}, ga);
  // Allow slanted relative angles when unrestricted, OR for unlocked single pieces within max_tilt_deg.
  const bool allow_slanted_u = (pp.max_tilt_deg >= 45.0) || (b < pr.n_orig && !u.locked_tilt);
  const Contact c = best_contact(t, u, ga, pr.inst.W, pp, allow_slanted_u, filler_mode);
  // Two pieces: the pair must fill its box better than either piece. Groups (or small concave-fillers):
  // the merged box must save min_gain of the two separate boxes, i.e. less waste.
  const bool group = filler_mode || a >= pr.n_orig || b >= pr.n_orig;
  const double boxes = t.area / fill(t) + u.area / fill(u);
  const double gain = group ? 1.0 - c.area / boxes : (t.area + u.area) / c.area - std::max(fill(t), fill(u));
  if (!(gain >= min_gain)) return -1;
  transform_shape(u, c.pose, gu);
  Poly kh = keyhole(ga.pts, gu.pts);
  // Under grainline cap (e.g. 8°), allow composite MBR orientation iff EVERY original sub-piece is
  // unlocked and stays strictly within max_tilt_deg after rotating the composite; else keep 0/90°.
  double forced_th = 1e30;
  if (pp.max_tilt_deg < 45.0) {
    const auto ma = members(pr, a);
    const auto mb = members(pr, b);
    bool all_unlocked = true;
    for (const Part& p : ma)
      if (pr.inst.types[p.type].locked_tilt) all_unlocked = false;
    for (const Part& p : mb)
      if (pr.inst.types[p.type].locked_tilt) all_unlocked = false;
    if (all_unlocked) {
      const double mbr_th = outline_mbr_angle(kh);
      bool mbr_safe = true;
      for (const Part& p : ma)
        if (!within_tilt(mbr_th + p.rel.th + pr.inst.types[p.type].theta0, pp)) mbr_safe = false;
      for (const Part& p : mb)
        if (!within_tilt(mbr_th + c.pose.th + p.rel.th + pr.inst.types[p.type].theta0, pp)) mbr_safe = false;
      if (mbr_safe) forced_th = mbr_th;
    }
  }
  PieceType comp;
  comp.id = t.id + "+" + u.id;
  prep_outline(comp, std::move(kh), pr.inst, pp, forced_th);
  if (comp.fit_angles.empty()) return -1;
  if (pp.max_tilt_deg < 45.0 && !(comp.fit_axis[0] || comp.fit_axis[1] || comp.fit_axis[2] || comp.fit_axis[3]))
    return -1;
  // Re-verify gain on the final oriented composite bounding box when slanted mating was used.
  const double final_box = box_area(bounds(comp.search));
  const double final_gain = group ? 1.0 - final_box / boxes : (t.area + u.area) / final_box - std::max(fill(t), fill(u));
  if (!(final_gain >= min_gain)) return -1;
  comp.rot_w[0] = comp.rot_w[2] = 0.15;  // long side across the sheet preferred (see ml/report.json)
  comp.rot_w[1] = comp.rot_w[3] = 0.35;
  // Frame change of the composite: local = Rot(theta0) * (p - centroid), p in the frame of a.
  const double c0 = std::cos(comp.theta0), s0 = std::sin(comp.theta0);
  const Vec off = rotate(Vec{0, 0} - comp.centroid, c0, s0);
  const Vec pu = rotate(Vec{c.pose.x, c.pose.y} - comp.centroid, c0, s0);
  const Pose to_a{comp.theta0, off.x, off.y}, to_b{comp.theta0 + c.pose.th, pu.x, pu.y};
  std::vector<Part> parts;
  for (const Part& p : members(pr, a)) parts.push_back({p.type, compose(to_a, p.rel)});
  for (const Part& p : members(pr, b)) parts.push_back({p.type, compose(to_b, p.rel)});
  pr.parts.push_back(std::move(parts));
  pr.gain.push_back(final_gain);
  pr.inst.types.push_back(std::move(comp));
  return static_cast<int>(pr.inst.types.size()) - 1;
}

}  // namespace

Pairing make_pairs(const Instance& inst, const PrepParams& pp, double min_gain, int max_parts, double budget_s) {
  constexpr size_t kSeeds = 8;  // best new composites carried into the next merging round
  using Clock = std::chrono::steady_clock;
  const Deadline dl{Clock::now() + std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(budget_s))};
  Pairing pr;
  pr.inst = inst;
  pr.n_orig = static_cast<int>(inst.types.size());
  std::vector<int> all_poly;
  for (int t = 0; t < pr.n_orig; ++t)
    if (!inst.types[t].circle && inst.types[t].qty > 0) all_poly.push_back(t);
  std::sort(all_poly.begin(), all_poly.end(), [&](int a, int b) { return inst.types[a].area > inst.types[b].area; });
  std::vector<int> cand = all_poly;
  if (cand.size() > kMaxTypes) cand.resize(kMaxTypes);

  std::vector<int> fresh;  // composites created in the last round
  for (size_t i = 0; i < cand.size() && !dl.expired(); ++i)
    for (size_t j = i; j < cand.size() && !dl.expired(); ++j)
      if (const int c = try_merge(pr, cand[i], cand[j], pp, min_gain); c >= 0) fresh.push_back(c);

  // Small concave-filler keyhole pairing: nest smaller pieces inside concave notches of large pieces
  // (up to 2 small fillers inside a still-concave composite when budget allows).
  std::vector<int> fillers;
  for (size_t i = kMaxTypes; i < all_poly.size() && fillers.size() < 6; ++i) fillers.push_back(all_poly[i]);
  std::vector<int> filler_comps;
  for (int big : cand) {
    if (dl.expired()) break;
    if (fill(pr.inst.types[big]) >= 0.85) continue;
    for (int sm : cand) {
      if (dl.expired()) break;
      if (pr.inst.types[sm].area > 0.35 * pr.inst.types[big].area) continue;
      if (const int c = try_merge(pr, big, sm, pp, std::max(min_gain, 0.06), true); c >= 0) {
        fresh.push_back(c);
        filler_comps.push_back(c);
      }
    }
    for (int sm : fillers) {
      if (dl.expired()) break;
      if (const int c = try_merge(pr, big, sm, pp, std::max(min_gain, 0.06), true); c >= 0) {
        fresh.push_back(c);
        filler_comps.push_back(c);
      }
    }
  }
  // Multi-filler pass: try nesting a second small piece into the top still-concave filler composites.
  if (!filler_comps.empty() && !dl.expired()) {
    std::sort(filler_comps.begin(), filler_comps.end(),
              [&](int a, int b) { return pr.gain[a - pr.n_orig] > pr.gain[b - pr.n_orig]; });
    if (filler_comps.size() > 4) filler_comps.resize(4);
    for (int fc : filler_comps) {
      if (dl.expired() || fill(pr.inst.types[fc]) >= 0.86) continue;
      for (int sm : fillers) {
        if (dl.expired()) break;
        if (const int c = try_merge(pr, fc, sm, pp, std::max(min_gain, 0.06), true); c >= 0) fresh.push_back(c);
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
        if (const int c = try_merge(pr, fresh[i], x, pp, min_gain); c >= 0) next.push_back(c);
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
