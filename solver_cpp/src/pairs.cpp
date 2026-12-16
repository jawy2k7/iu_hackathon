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
  Pose pose;        // pose of the second piece in the frame of the first
  double area = 0;  // bounding-box area of the pair
};

// Second piece u around the first piece (fixed at the origin): touching poses at 4 cardinal rotations,
// then coordinate-descent refinement. Clean cardinal mating preserves axis interlocking (avoids slanted bias).
Contact best_contact(const PieceType& t, const PieceType& u, const Placed& ga, double W) {
  Placed gu;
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
  for (int r = 0; r < 4; ++r) {
    for (int d = 0; d < kDirections; ++d) {
      const double phi = 2 * kPi * d / kDirections;
      const double cx = std::cos(phi), cy = std::sin(phi);
      double lo = 0, hi = far;  // conflict at lo (centres coincide), free at hi
      for (int it = 0; it < 30; ++it) {
        const double mid = 0.5 * (lo + hi);
        (free_at({r * kPi / 2, mid * cx, mid * cy}) ? hi : lo) = mid;
      }
      const Pose p{r * kPi / 2, hi * cx, hi * cy};
      cs.push_back({p, area_at(p)});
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
          const double a = area_at(q);
          if (a < c.area - 1e-9 && free_at(q)) {
            c = {q, a};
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
  const Contact c = best_contact(t, u, ga, pr.inst.W);
  const bool group = filler_mode || a >= pr.n_orig || b >= pr.n_orig;
  const double boxes = t.area / fill(t) + u.area / fill(u);
  const double gain = group ? 1.0 - c.area / boxes : (t.area + u.area) / c.area - std::max(fill(t), fill(u));
  if (!(gain >= min_gain)) return -1;
  transform_shape(u, c.pose, gu);
  Poly kh = keyhole(placed_pts(ga), placed_pts(gu));
  // Under grainline cap (e.g. duoi8), allow composite MBR orientation iff EVERY original sub-piece is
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
      auto all_safe = [&](double th) {
        for (const Part& p : ma)
          if (!within_tilt(th + p.rel.th + pr.inst.types[p.type].theta0, pp)) return false;
        for (const Part& p : mb)
          if (!within_tilt(th + c.pose.th + p.rel.th + pr.inst.types[p.type].theta0, pp)) return false;
        return true;
      };
      const double mbr_th = outline_mbr_angle(kh);
      if (all_safe(mbr_th)) {
        forced_th = mbr_th;
      } else {
        // Clamped composite MBR: find the tightest orientation keeping EVERY sub-piece <= max_tilt_deg - 0.02.
        const Vec cen = area_centroid(kh);
        Poly centered = kh;
        for (Vec& v : centered) v = v - cen;
        double best_a = std::numeric_limits<double>::infinity(), best_th = 0.0;
        bool found = false;
        auto eval_th = [&](double th) {
          if (!all_safe(th)) return;
          const double co = std::cos(th), si = std::sin(th);
          Box bx{std::numeric_limits<double>::infinity(), std::numeric_limits<double>::infinity(),
                 -std::numeric_limits<double>::infinity(), -std::numeric_limits<double>::infinity()};
          for (const Vec& v : centered) {
            const Vec r = rotate(v, co, si);
            bx.x0 = std::min(bx.x0, r.x);
            bx.x1 = std::max(bx.x1, r.x);
            bx.y0 = std::min(bx.y0, r.y);
            bx.y1 = std::max(bx.y1, r.y);
          }
          const double w = bx.x1 - bx.x0, h = bx.y1 - bx.y0;
          const double ar = w * h;
          if (ar < best_a - 1e-9) {
            best_a = ar;
            best_th = h > w ? th + kPi / 2 : th;
            found = true;
          }
        };
        for (int k = 0; k < 180; ++k) eval_th(k * kPi / 360.0);
        if (found) forced_th = best_th;
      }
    }
  }
  PieceType comp;
  comp.id = t.id + "+" + u.id;
  prep_outline(comp, std::move(kh), pr.inst, pp, forced_th);
  if (comp.fit_angles.empty()) return -1;
  if (pp.max_tilt_deg < 45.0 && !(comp.fit_axis[0] || comp.fit_axis[1] || comp.fit_axis[2] || comp.fit_axis[3]))
    return -1;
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
  pr.gain.push_back(gain);
  pr.is_filler.push_back(filler_mode ? 1 : 0);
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
      if (const int c = try_merge(pr, cand[i], cand[j], pp, min_gain, false); c >= 0) fresh.push_back(c);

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
        if (const int c = try_merge(pr, fresh[i], x, pp, min_gain, false); c >= 0) next.push_back(c);
      }
    }
    fresh = std::move(next);
  }

  return pr;
}

std::vector<int> pair_pool_mode(const Pairing& pr, int n_sets, int mode, uint64_t seed) {
  std::vector<int> left(pr.n_orig);
  for (int t = 0; t < pr.n_orig; ++t) left[t] = pr.inst.types[t].qty * n_sets;
  std::vector<int> order;
  order.reserve(pr.parts.size());
  const bool include_filler = (mode == 3);
  const bool selective = (mode == 2);
  for (size_t c = 0; c < pr.parts.size(); ++c) {
    const bool is_f = c < pr.is_filler.size() && pr.is_filler[c] != 0;
    if (is_f && !include_filler) continue;  // never let filler pairs hijack mode 0/1/2 primary pairs!
    if (selective && pr.gain[c] < 0.11) continue;
    order.push_back(static_cast<int>(c));
  }
  if (order.empty() && !pr.parts.empty()) {
    for (size_t c = 0; c < pr.parts.size(); ++c) {
      const bool is_f = c < pr.is_filler.size() && pr.is_filler[c] != 0;
      if (!is_f || include_filler) order.push_back(static_cast<int>(c));
    }
    mode = 1;
  }
  if (mode == 1) {
    Rng rng(seed * 6364136223846793005ULL + 1442695040888963407ULL);
    std::vector<double> score(pr.parts.size(), 0.0);
    for (int c : order) score[c] = pr.gain[c] + (rng.uni() - 0.5) * 0.09;
    std::stable_sort(order.begin(), order.end(), [&](int a, int b) { return score[a] > score[b]; });
  } else if (mode == 3) {
    std::stable_sort(order.begin(), order.end(), [&](int a, int b) {
      const char fa = a < static_cast<int>(pr.is_filler.size()) ? pr.is_filler[a] : 0;
      const char fb = b < static_cast<int>(pr.is_filler.size()) ? pr.is_filler[b] : 0;
      if (fa != fb) return fa > fb;
      if (pr.parts[a].size() != pr.parts[b].size()) return pr.parts[a].size() > pr.parts[b].size();
      return pr.gain[a] > pr.gain[b];
    });
  } else {
    std::stable_sort(order.begin(), order.end(), [&](int a, int b) {
      if (pr.parts[a].size() != pr.parts[b].size()) return pr.parts[a].size() > pr.parts[b].size();
      return pr.gain[a] > pr.gain[b];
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

std::vector<int> pair_pool(const Pairing& pr, int n_sets) {
  return pair_pool_mode(pr, n_sets, 0, 1);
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
