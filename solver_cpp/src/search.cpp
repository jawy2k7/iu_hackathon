#include "search.hpp"
#include "nen_xoay.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <limits>

namespace {
constexpr double kInf = std::numeric_limits<double>::infinity();

std::vector<int> one_set_by_area(const Instance& inst, int n_sets) {
  std::vector<int> order;
  for (size_t t = 0; t < inst.types.size(); ++t)
    for (int k = 0; k < inst.types[t].qty * n_sets; ++k) order.push_back(static_cast<int>(t));
  std::stable_sort(order.begin(), order.end(),
                   [&](int a, int b) { return inst.types[a].area > inst.types[b].area; });
  return order;
}

// A periodic layout cannot be shorter than its widest item plus the gap: an item would then overlap
// its own image, which the collision graph does not see (a one-item tile would shrink to nothing).
double strip_floor(const Layout& T) {
  if (!T.periodic) return 0.0;
  double w = 0;
  for (const Placed& g : T.geo) w = std::max(w, g.box.x1 - g.box.x0);
  return w + kGap;
}
}  // namespace

double Rng::normal() {
  const double u = std::max(uni(), 1e-300), v = uni();
  return std::sqrt(-2.0 * std::log(u)) * std::cos(2 * kPi * v);
}

int count_sets(const Instance& inst, const std::vector<Item>& items) {
  if (inst.types.empty()) return 0;
  std::vector<int> cnt(inst.types.size(), 0);
  for (const Item& it : items) ++cnt[it.type];
  int n = std::numeric_limits<int>::max();
  for (size_t t = 0; t < inst.types.size(); ++t) n = std::min(n, cnt[t] / inst.types[t].qty);
  return n;
}

Searcher::Searcher(const Instance& inst, const SearchParams& p, uint64_t seed, Deadline dl)
    : inst_(inst), P_(p), rng_(seed), dl_(dl) {}

// Picks an angle and (when it hits a precomputed template) returns its Zero-Copy AxisTemplate*.
const AxisTemplate* Searcher::choose_angle_tmpl(const PieceType& t, double& th) {
  if (t.circle || P_.one_way) {
    th = 0.0;
    return &t.axis[0];
  }
  const bool any_axis = t.fit_axis[0] || t.fit_axis[1] || t.fit_axis[2] || t.fit_axis[3];
  auto pick_axis = [&]() -> const AxisTemplate* {
    const double* weight = t.rot_w;
    double total = 0;
    int last_k = 0;
    for (int k = 0; k < 4; ++k) {
      if (t.fit_axis[k]) {
        total += weight[k];
        last_k = k;
      }
    }
    double u = rng_.uni() * total;
    for (int k = 0; k < 4; ++k) {
      if (!t.fit_axis[k]) continue;
      if (u < weight[k]) {
        th = k * (0.5 * kPi);
        return &t.axis[k];
      }
      u -= weight[k];
    }
    th = last_k * (0.5 * kPi);
    return &t.axis[last_k];
  };
  // Always prefer cardinal MBR lanes when available; continuous free-rotation angles come from
  // edge-to-edge composites, focused micro-tilt, 3D refine(), and joint nen_xoay QP compaction
  // (sampling diagonal hull templates inside container_samples caused -0.59 pp logjams).
  if (any_axis) return pick_axis();
  if (P_.free_rotation && t.n_hull_tmpl > 0) {
    const size_t idx = rng_.below(static_cast<size_t>(t.n_hull_tmpl));
    th = t.fast_angles[idx];
    return &t.fast_tmpl[idx];
  }
  th = t.fit_angles[rng_.below(t.fit_angles.size())];
  return nullptr;
}

double Searcher::choose_angle(const PieceType& t) {
  double th = 0.0;
  choose_angle_tmpl(t, th);
  return th;
}

namespace {
// Adjusts (dx, dy) so that box moved by it lies inside [0, strip] x [0, W]; false if it cannot fit.
// Periodic layouts have no x walls: the left edge is wrapped into [0, strip) instead.
bool clamp_shift(const Box& b, const Layout& L, double W, double& dx, double& dy) {
  const double strip = L.strip;
  if (b.y1 - b.y0 > W - 2 * kEdge) return false;
  if (L.periodic) {
    if (b.x1 - b.x0 > strip - kGap) return false;  // would touch its own image
    dx -= strip * std::floor((b.x0 + dx) / strip);
  } else if (b.x1 - b.x0 > strip - 2 * kEdge) {
    return false;
  } else if (b.x0 + dx < kEdge) {
    dx = kEdge - b.x0;
  } else if (b.x1 + dx > strip - kEdge) {
    dx = strip - kEdge - b.x1;
  }
  if (b.y0 + dy < kEdge) dy = kEdge - b.y0;
  else if (b.y1 + dy > W - kEdge) dy = W - kEdge - b.y1;
  return true;
}
}  // namespace

bool Searcher::fit_container(const PieceType& t, const Layout& L, Pose& p, Placed& g) {
  transform_shape(t, p, g);
  double dx = 0, dy = 0;
  if (!clamp_shift(g.box, L, inst_.W, dx, dy)) return false;
  if (dx != 0 || dy != 0) {
    translate(g, dx, dy);
    p.x += dx;
    p.y += dy;
  }
  return true;
}

bool Searcher::fit_container_lazy(const PieceType& t, const Layout& L, Pose& p, double& c_rot, double& s_rot,
                                  Placed& g) {
  const double q = p.th * (2.0 / kPi);
  const double rq = std::round(q);
  if (std::fabs(q - rq) < 1e-12) {
    transform_axis(t, static_cast<int>(rq) & 3, p.x, p.y, g);
    double dx = 0, dy = 0;
    if (!clamp_shift(g.box, L, inst_.W, dx, dy)) return false;
    if (dx != 0 || dy != 0) {
      translate(g, dx, dy);
      p.x += dx;
      p.y += dy;
    }
    return true;
  }
  c_rot = std::cos(p.th);
  s_rot = std::sin(p.th);
  AxisTemplate& ct = tmpl_buf_[cand_slot_];
  fill_template_poles_box(t, c_rot, s_rot, ct);
  transform_tmpl(t, ct, p.x, p.y, g);
  double dx = 0, dy = 0;
  if (!clamp_shift(g.box, L, inst_.W, dx, dy)) return false;
  if (dx != 0 || dy != 0) {
    translate(g, dx, dy);
    p.x += dx;
    p.y += dy;
  }
  return true;
}

// g = src moved by (dx, dy), pushed back inside the container: no re-rotation needed.
bool Searcher::shift_container(const Placed& src, const Layout& L, double dx, double dy, Pose& p, Placed& g) {
  if (!clamp_shift(src.box, L, inst_.W, dx, dy)) return false;
  translated(src, dx, dy, g);
  p.x += dx;
  p.y += dy;
  return true;
}

// Left-bottom fill by sampling: best collision-free pose by (right edge, then low y), then slide.
void Searcher::place_lbf(Layout& L, int type, double& front) {
  const PieceType& t = inst_.types[type];
  double best_obj = kInf;
  Pose best;
  int n_samps = P_.lbf_samples;
  if (P_.one_way && front > 100.0) {
    const Box& ab0 = t.axis[0].box;
    const double w0 = std::max(25.0, ab0.x1 - ab0.x0);
    // Dense interior void scan for small/medium pieces so they tuck into crotch/saddle pockets instead of tail.
    if (w0 < 0.28 * inst_.W) n_samps = std::clamp(static_cast<int>(front / w0) * 14, P_.lbf_samples, 700);
  }
  for (int k = 0; k < n_samps; ++k) {
    double th = 0.0;
    const AxisTemplate* tmpl = choose_angle_tmpl(t, th);
    if (tmpl) {
      const Box& ab = tmpl->box;
      const double w = ab.x1 - ab.x0, h = ab.y1 - ab.y0;
      if (h > inst_.W - 2 * kEdge) continue;
      const double hi = std::min(front + kGap, best_obj < kInf ? std::max(0.0, best_obj - w) : front + kGap);
      const double lo = (P_.one_way || rng_.uni() < 0.5) ? 0.0 : std::max(0.0, front - 3 * w);
      const double x0 = kEdge + lo + rng_.uni() * std::max(0.0, hi - lo);
      const double y0 = kEdge + rng_.uni() * (inst_.W - 2 * kEdge - h);
      const double dx = x0 - ab.x0, dy = y0 - ab.y0;
      const double obj = ab.x1 + dx + 0.01 * y0;
      if (obj >= best_obj) continue;
      transform_tmpl(t, *tmpl, dx, dy, cand_);
      if (!L.is_free(-1, cand_)) continue;
      best_obj = obj;
      best = {th, dx, dy};
      best_g_ = cand_;
      continue;
    }
    Pose p{th, 0, 0};
    transform_shape(t, p, cand_);
    const double w = cand_.box.x1 - cand_.box.x0, h = cand_.box.y1 - cand_.box.y0;
    if (h > inst_.W - 2 * kEdge) continue;
    const double hi = front + kGap;
    const double lo = rng_.uni() < 0.5 ? 0.0 : std::max(0.0, front - 3 * w);
    const double x0 = kEdge + lo + rng_.uni() * (hi - lo);
    const double y0 = kEdge + rng_.uni() * (inst_.W - 2 * kEdge - h);
    const double dx = x0 - cand_.box.x0, dy = y0 - cand_.box.y0;
    const double obj = cand_.box.x1 + dx + 0.01 * y0;
    if (obj >= best_obj) continue;
    translate(cand_, dx, dy);
    p.x += dx;
    p.y += dy;
    if (!L.is_free(-1, cand_)) continue;
    best_obj = obj;
    best = p;
    best_g_ = cand_;
  }
  if (best_obj == kInf) {  // right of everything is always free
    Pose p{choose_angle(t), 0, 0};
    transform_shape(t, p, best_g_);
    const double dx = front + kGap + 1e-6 - best_g_.box.x0, dy = kEdge - best_g_.box.y0;
    translate(best_g_, dx, dy);
    p.x += dx;
    p.y += dy;
    best = p;
    best_obj = best_g_.box.x1 + 0.01 * best_g_.box.y0;
  }
  slide(L, -1, t, best, best_g_, best_obj);
  front = std::max(front, best_g_.box.x1);
  L.add(type, best, best_g_);
}

// Left-bottom gravity: slides every item (left to right) as far left/down as it stays collision-free.
void Searcher::compact(Layout& L) {
  std::vector<int> order(L.items.size());
  for (size_t i = 0; i < order.size(); ++i) order[i] = static_cast<int>(i);
  std::sort(order.begin(), order.end(), [&](int a, int b) { return L.geo[a].box.x0 < L.geo[b].box.x0; });
  Placed g;
  for (int i : order) {
    if (dl_.expired()) return;
    if (is_fixed(i)) continue;
    Pose p = L.items[i].pose;
    g = L.geo[i];
    double obj = g.box.x1 + 0.01 * g.box.y0;
    const double before = obj;
    slide(L, i, inst_.types[L.items[i].type], p, g, obj);
    if (obj < before) L.set_pose(i, p, g);
  }
}

// Exact topological Left-Shift DAG compaction: processes items left-to-right and computes the exact
// maximum collision-free leftward shift against y-overlapping leftward neighbors (zero ||dx||^2 drag).
void Searcher::dag_compact_left(Layout& L) {
  if (L.periodic || L.items.size() < 2) return;
  const int n = static_cast<int>(L.items.size());
  std::vector<int> order(static_cast<size_t>(n));
  for (int i = 0; i < n; ++i) order[static_cast<size_t>(i)] = i;
  std::sort(order.begin(), order.end(), [&](int a, int b) { return L.geo[a].box.x0 < L.geo[b].box.x0; });
  std::vector<int> nbrs;
  nbrs.reserve(24);
  for (int i : order) {
    if (dl_.expired()) return;
    if (is_fixed(i)) continue;
    const Placed& gi = L.geo[i];
    const double max_dx = gi.box.x0 - kEdge;
    if (max_dx < 0.05) continue;
    const double y_lo = gi.box.y0 - kGap, y_hi = gi.box.y1 + kGap;
    const double x_hi = gi.box.x1 + kGap;
    nbrs.clear();
    for (int j = 0; j < n; ++j) {
      if (j == i) continue;
      const Box& bj = L.geo[j].box;
      if (bj.x0 > x_hi || bj.y1 < y_lo || bj.y0 > y_hi) continue;
      nbrs.push_back(j);
    }
    auto clear_left = [&](double dx) {
      translated(gi, -dx, 0.0, tmp_);
      for (int j : nbrs)
        if (conflict(tmp_, L.geo[j], kGap)) return false;
      return true;
    };
    double lo = 0.0, hi = max_dx;
    if (clear_left(hi)) {
      lo = hi;
    } else {
      for (int it = 0; it < 14 && hi - lo > 0.02; ++it) {
        const double mid = 0.5 * (lo + hi);
        if (clear_left(mid)) lo = mid;
        else hi = mid;
      }
    }
    if (lo > 0.05) {
      Pose p = L.items[i].pose;
      p.x -= lo;
      translated(gi, -lo, 0.0, tmp_);
      L.set_pose(i, p, tmp_);
    }
  }
}

// One-shot tail evacuation: tries relocating rightmost tail items strictly left into interior voids
// (called after initial LBF and on disruption, NOT on every shrink step so hot-loop throughput stays high).
void Searcher::evacuate_tail(Layout& L) {
  if (L.periodic || !fixed_.empty() || L.items.size() < 12) return;
  std::vector<int> order(L.items.size());
  for (size_t i = 0; i < order.size(); ++i) order[i] = static_cast<int>(i);
  std::sort(order.begin(), order.end(), [&](int a, int b) { return L.geo[a].box.x1 > L.geo[b].box.x1; });
  const size_t n_try = std::min<size_t>(order.size(), 18);
  const int probes = P_.one_way ? 260 : 120;
  for (size_t k = 0; k < n_try && !dl_.expired(); ++k) {
    const int i = order[k];
    const PieceType& t = inst_.types[L.items[i].type];
    double best_obj = L.geo[i].box.x1 - 2.0;
    Pose best_p = L.items[i].pose;
    bool found = false;
    for (int s = 0; s < probes; ++s) {
      double th = 0.0;
      const AxisTemplate* tmpl = choose_angle_tmpl(t, th);
      if (!tmpl) continue;
      const Box& ab = tmpl->box;
      const double w = ab.x1 - ab.x0, h = ab.y1 - ab.y0;
      if (h > inst_.W - 2 * kEdge || best_obj - w <= kEdge) continue;
      double x0 = 0.0, y0 = 0.0;
      // In one_way, spend 30% of tail-evacuation probes snapping directly behind interior neighbors (1D contact slot).
      if (P_.one_way && s < probes / 3) {
        const int j = static_cast<int>(rng_.below(L.items.size()));
        const Box& bj = L.geo[j].box;
        if (j == i || bj.x1 + kGap + w >= best_obj) continue;
        x0 = bj.x1 + kGap;
        y0 = (s & 1) ? std::clamp(bj.y0, kEdge, inst_.W - kEdge - h)
                     : std::clamp(bj.y1 - h, kEdge, inst_.W - kEdge - h);
      } else {
        x0 = kEdge + rng_.uni() * (best_obj - w - kEdge);
        y0 = kEdge + rng_.uni() * (inst_.W - 2 * kEdge - h);
      }
      const double dx = x0 - ab.x0, dy = y0 - ab.y0;
      const double obj = ab.x1 + dx + 0.01 * y0;
      if (obj >= best_obj) continue;
      transform_tmpl(t, *tmpl, dx, dy, cand_);
      if (!L.is_free(i, cand_)) continue;
      best_obj = obj;
      best_p = {th, dx, dy};
      best_g_ = cand_;
      found = true;
    }
    if (found) {
      slide(L, i, t, best_p, best_g_, best_obj);
      L.set_pose(i, best_p, best_g_);
    }
  }
}

void Searcher::slide(Layout& L, int self, const PieceType& t, Pose& p, Placed& g, double& obj) {
  static const double dirs[6][3] = {{-1, 0, 0}, {0, -1, 0}, {-1, -1, 0}, {-1, 1, 0}, {0, 0, 1}, {0, 0, -1}};
  double step = std::max(0.5, 0.25 * t.size), astep = 0.0;
  for (int it = 0; it < 200 && step > 0.01; ++it) {
    bool moved = false;
    for (const auto& d : dirs) {
      if (d[2] != 0 && astep < 1e-4) continue;
      Pose q{p.th + d[2] * astep, p.x + d[0] * step, p.y + d[1] * step};
      if (d[2] == 0) {
        translated(g, d[0] * step, d[1] * step, tmp_);
      } else {
        transform_shape(t, q, tmp_);
      }
      if (tmp_.box.x0 < kEdge || tmp_.box.x1 > L.strip - kEdge || tmp_.box.y0 < kEdge || tmp_.box.y1 > inst_.W - kEdge) continue;
      const double o = tmp_.box.x1 + 0.01 * tmp_.box.y0;
      if (o >= obj - 1e-9 || !L.is_free(self, tmp_)) continue;
      p = q;
      g = tmp_;
      obj = o;
      moved = true;
      break;
    }
    if (!moved) {
      step *= 0.5;
      astep *= 0.5;
    }
  }
}

void Searcher::build_initial(Layout& L, int n_sets) {
  L.rebuild({}, 2 * inst_.L);
  double front = 0;
  for (int t : one_set_by_area(inst_, n_sets)) {
    if (dl_.expired()) break;
    place_lbf(L, t, front);
  }
  std::vector<std::vector<int>> inside(inst_.types.size());
  for (size_t i = 0; i < L.items.size(); ++i)
    if (L.geo[i].box.x1 <= inst_.L - kEdge) inside[L.items[i].type].push_back(static_cast<int>(i));
  int n = std::numeric_limits<int>::max();
  for (size_t t = 0; t < inst_.types.size(); ++t)
    n = std::min(n, static_cast<int>(inside[t].size()) / inst_.types[t].qty);
  std::vector<Item> kept;
  for (size_t t = 0; t < inst_.types.size(); ++t) {
    auto& v = inside[t];
    std::sort(v.begin(), v.end(), [&](int a, int b) { return L.geo[a].box.x1 < L.geo[b].box.x1; });
    for (int k = 0; k < n * inst_.types[t].qty; ++k) kept.push_back(L.items[v[k]]);
  }
  L.rebuild(kept, inst_.L);
}

void Searcher::move_item(Layout& L, int i) {
  const PieceType& t = inst_.types[L.items[i].type];
  Pose best = L.items[i].pose;
  best_g_ = L.geo[i];
  double best_c = L.current_cost(i);
  ++st_.moves;
  for (int k = 0; k < P_.container_samples && best_c > 0; ++k) {
    ++st_.evals;
    double th = 0.0;
    const AxisTemplate* tmpl = choose_angle_tmpl(t, th);
    Pose p{th, 0, 0};
    if (tmpl) {
      const Box& ab = tmpl->box;
      const double w = ab.x1 - ab.x0, h = ab.y1 - ab.y0;
      if (h > inst_.W - 2 * kEdge || w > (L.periodic ? L.strip - kGap : L.strip - 2 * kEdge)) continue;
      double dx = 0.0;
      if (L.periodic) {
        dx = rng_.uni() * L.strip - ab.x0;
      } else {
        const double max_x0 = L.strip - kEdge - w;
        const double lo_x0 = win_x0_ > 0.0 ? std::clamp(win_x0_, kEdge, max_x0) : kEdge;
        dx = lo_x0 + rng_.uni() * std::max(0.0, max_x0 - lo_x0) - ab.x0;
      }
      const double dy = kEdge + rng_.uni() * (inst_.W - 2 * kEdge - h) - ab.y0;
      transform_tmpl(t, *tmpl, dx, dy, cand_);
      p.x = dx;
      p.y = dy;
    } else {
      transform_shape(t, p, cand_);
      const double w = cand_.box.x1 - cand_.box.x0, h = cand_.box.y1 - cand_.box.y0;
      if (h > inst_.W - 2 * kEdge || w > (L.periodic ? L.strip - kGap : L.strip - 2 * kEdge)) continue;
      double dx = 0.0;
      if (L.periodic) {
        dx = rng_.uni() * L.strip - cand_.box.x0;
      } else {
        const double max_x0 = L.strip - kEdge - w;
        const double lo_x0 = win_x0_ > 0.0 ? std::clamp(win_x0_, kEdge, max_x0) : kEdge;
        dx = lo_x0 + rng_.uni() * std::max(0.0, max_x0 - lo_x0) - cand_.box.x0;
      }
      const double dy = kEdge + rng_.uni() * (inst_.W - 2 * kEdge - h) - cand_.box.y0;
      translate(cand_, dx, dy);
      p.x += dx;
      p.y += dy;
    }
    const double c = L.eval(i, cand_, best_c);
    if (c < best_c) {
      best_c = c;
      best = p;
      best_g_ = cand_;
    }
  }
  const int half_f = P_.focused_samples / 2;
  for (int k = 0; k < P_.focused_samples && best_c > 0; ++k) {
    ++st_.evals;
    const double sigma = (k < half_f ? 0.25 : 0.04) * t.size;
    Pose p = best;
    const double dx = rng_.normal() * sigma, dy = rng_.normal() * sigma;
    const double r = rng_.uni();
    bool rotated = true;
    if (P_.one_way) {
      rotated = false;
    } else if (!t.circle && (P_.free_rotation || P_.nen == 3) && r < 0.25) {
      const double cap = (!P_.free_rotation && P_.nen_cap_deg < 45.0)
                             ? std::max(0.0, P_.nen_cap_deg - 0.01) * kPi / 180.0
                             : kPi;
      const double dev = signed_axis_offset(p.th + t.theta0);
      const double dth = rng_.normal() * (k < half_f ? 0.05 : 0.015);
      p.th += (cap < 1.0) ? (std::clamp(dev + dth, -cap, cap) - dev) : dth;
    } else if (!t.circle && r < 0.35) {
      p.th += kPi;
    } else {
      rotated = false;
    }
    double c = 0.0;
    double cr = 1.0, sr = 0.0;
    bool used_lazy = false;
    if (rotated) {
      p.x += dx;
      p.y += dy;
      if (!t.circle) {
        if (!fit_container_lazy(t, L, p, cr, sr, cand_)) continue;
        if (cand_.tmpl == &tmpl_buf_[cand_slot_]) {
          used_lazy = true;
          c = L.eval_lazy(i, t, cr, sr, tmpl_buf_[cand_slot_], cand_, best_c);
        } else {
          c = L.eval(i, cand_, best_c);
        }
      } else {
        if (!fit_container(t, L, p, cand_)) continue;
        c = L.eval(i, cand_, best_c);
      }
    } else if (!shift_container(best_g_, L, dx, dy, p, cand_)) {
      continue;
    } else {
      c = L.eval(i, cand_, best_c);
    }
    if (c < best_c) {
      best_c = c;
      best = p;
      if (used_lazy) {
        if (tmpl_buf_[cand_slot_].edge_boxes.empty()) fill_template_pts(t, cr, sr, tmpl_buf_[cand_slot_]);
        best_g_ = cand_;
        cand_slot_ ^= 1;  // O(1) zero-copy swap: best_g_.tmpl stays pinned to old slot!
      } else {
        best_g_ = cand_;
      }
    }
  }
  refine(L, i, best, best_g_, best_c);
  if (best_g_.tmpl == &tmpl_buf_[0] || best_g_.tmpl == &tmpl_buf_[1]) {
    if (L.geo[i].own && L.geo[i].own.use_count() == 1) {
      // Reuse L.geo[i]'s existing owned AxisTemplate directly in set_pose (zero heap allocation!).
      L.set_pose(i, best, best_g_);
      return;
    }
    best_g_.own = std::make_shared<AxisTemplate>(*best_g_.tmpl);
    best_g_.tmpl = best_g_.own.get();
  }
  L.set_pose(i, best, best_g_);
}

// Coordinate descent on (x, y[, theta]) with adaptive steps.
void Searcher::refine(Layout& L, int i, Pose& p, Placed& g, double& cost) {
  const PieceType& t = inst_.types[L.items[i].type];
  const bool use_rot = !t.circle && !P_.one_way && (P_.free_rotation || P_.nen == 3);
  const int ndims = use_rot ? 3 : 2;
  double step[3] = {0.05 * t.size, 0.05 * t.size, use_rot ? 0.03 : 0.0};
  const double min_step[3] = {P_.refine_min, P_.refine_min, 2e-4};
  const int max_it = use_rot ? 100 : 80;
  for (int it = 0; it < max_it && cost > 0; ++it) {
    const int d = it % ndims;
    if (step[0] < min_step[0] && step[1] < min_step[1] && (!use_rot || step[2] < min_step[2])) break;
    if (step[d] < min_step[d]) continue;
    ++st_.evals;
    bool improved = false;
    for (double sg : {1.0, -1.0}) {
      Pose q = p;
      double c = 0.0;
      double cr = 1.0, sr = 0.0;
      bool used_lazy = false;
      if (d == 2) {
        q.th += sg * step[d];
        if (!fit_container_lazy(t, L, q, cr, sr, cand_)) continue;
        if (cand_.tmpl == &tmpl_buf_[cand_slot_]) {
          used_lazy = true;
          c = L.eval_lazy(i, t, cr, sr, tmpl_buf_[cand_slot_], cand_, cost);
        } else {
          c = L.eval(i, cand_, cost);
        }
      } else if (!shift_container(g, L, d == 0 ? sg * step[d] : 0.0, d == 1 ? sg * step[d] : 0.0, q, cand_)) {
        continue;
      } else {
        c = L.eval(i, cand_, cost);
      }
      if (c < cost) {
        cost = c;
        p = q;
        if (used_lazy) {
          if (tmpl_buf_[cand_slot_].edge_boxes.empty()) fill_template_pts(t, cr, sr, tmpl_buf_[cand_slot_]);
          g = cand_;
          cand_slot_ ^= 1;  // O(1) zero-copy swap!
        } else {
          g = cand_;
        }
        improved = true;
        break;
      }
    }
    step[d] *= improved ? 1.5 : 0.5;
  }
}

bool Searcher::separate(Layout& L) {
  if (L.n_pairs() == 0) return true;
  ++st_.seps;
  L.reset_weights();
  std::vector<Item> best_items = L.items;
  double best_ov = L.total_overlap();
  std::vector<int> order;
  double tried_ov = -1.0;
  auto repair = [&]() {
    if (nen_limit_ <= 0.0 || best_ov == tried_ov) return false;
    tried_ov = best_ov;
    Layout R = L;
    R.rebuild(best_items, L.strip);
    if (!nen(R, dl_, nen_limit_)) return false;
    L.rebuild(R.items, R.strip);
    return L.n_pairs() == 0;
  };
  for (int strike = 0; strike < P_.sep_strikes && !dl_.expired(); ++strike) {
    int no_imp = 0;
    while (no_imp < P_.sep_no_improve && !dl_.expired()) {
      order.clear();
      for (int i = 0; i < static_cast<int>(L.items.size()); ++i)
        if (L.colliding(i) && !is_fixed(i)) order.push_back(i);
      for (size_t k = order.size(); k > 1; --k) std::swap(order[k - 1], order[rng_.below(k)]);
      for (size_t k = 0; k < order.size(); ++k) {
        if ((k & 15) == 15 && dl_.expired()) break;
        if (L.colliding(order[k])) move_item(L, order[k]);
      }
      if (L.n_pairs() == 0) {
        ++st_.sep_ok;
        return true;
      }
      const double ov = L.total_overlap();
      if (ov < best_ov) {
        best_ov = ov;
        best_items = L.items;
        no_imp = 0;
      } else {
        ++no_imp;
        if (no_imp == P_.nen_wait && repair()) return true;
      }
      L.update_weights(P_.w_low, P_.w_high, P_.w_decay);
    }
    L.rebuild(best_items, L.strip);
  }
  return L.n_pairs() == 0 || repair();
}

bool Searcher::nen(Layout& T, Deadline dl, double limit) {
  if (P_.nen == 0 || !fixed_.empty()) return false;
  NenParams np;
  np.cap_deg = P_.nen_cap_deg;
  np.rotate = !P_.one_way;
  np.limit = limit;
  if (limit <= 0.0) return nen_xoay(T, np, dl);
  if (T.n_pairs() > P_.nen_pairs) return false;
  ++st_.nen_try;
  const bool ok = nen_xoay(T, np, dl);
  st_.nen_ok += ok;
  return ok;
}

// Removes `old - new` mm of strip, either as a vertical slice biased toward sparse columns or proportionally.
void Searcher::squeeze(Layout& L, double new_strip) {
  const double old = L.strip, delta = old - new_strip;
  const bool slice = rng_.uni() < 0.7;
  const double base_x = (!L.periodic && win_x0_ > 0.0 && win_x0_ < new_strip - 1.0) ? win_x0_ : 0.0;
  const double span_old = std::max(1.0, old - base_x);
  const double span_new = std::max(0.0, new_strip - base_x);
  double xs = base_x + rng_.uni() * span_new;
  if (slice && !L.items.empty() && span_old > 1.0) {
    constexpr int kBins = 32;
    double dens[kBins] = {};
    for (size_t i = 0; i < L.items.size(); ++i) {
      if (is_fixed(static_cast<int>(i))) continue;
      const Box& b = L.geo[i].box;
      double c = 0.5 * (b.x0 + b.x1);
      if (L.periodic) c -= old * std::floor(c / old);
      else c -= base_x;
      const int bin = std::clamp(static_cast<int>(c / span_old * kBins), 0, kBins - 1);
      dens[bin] += inst_.types[L.items[i].type].area;
    }
    // Tournament of 4 random bins: pick the sparsest vertical slice so compression targets empty space.
    int best_bin = static_cast<int>(rng_.below(kBins));
    for (int t = 1; t < 4; ++t) {
      const int b = static_cast<int>(rng_.below(kBins));
      if (dens[b] < dens[best_bin]) best_bin = b;
    }
    xs = base_x + (best_bin + rng_.uni()) * (span_new / kBins);
  }
  std::vector<Item> its = L.items;
  for (size_t i = 0; i < its.size(); ++i) {
    if (is_fixed(static_cast<int>(i))) continue;
    const Box& b = L.geo[i].box;
    const double c = 0.5 * (b.x0 + b.x1);
    double dx = slice ? (c > xs ? -delta : 0.0)
                      : (base_x + (c - base_x) * ((new_strip - base_x) / std::max(1.0, old - base_x))) - c;
    if (L.periodic) {
      dx -= new_strip * std::floor((b.x0 + dx) / new_strip);
    } else {
      if (b.x1 + dx > new_strip - kEdge) dx = new_strip - kEdge - b.x1;
      if (b.x0 + dx < kEdge) dx = kEdge - b.x0;
    }
    its[i].pose.x += dx;
  }
  L.rebuild(its, new_strip);
}

// Shrinks the (feasible) strip of T toward `goal` by squeeze + separate (+ compaction).
// Returns true when T.strip <= goal; T is always left feasible.
bool Searcher::shrink_to(Layout& T, double goal, TileShared* coop) {
  double step = P_.shrink_init * T.strip;
  int fails = 0;
  if (coop) coop->offer(T.strip, T.items);
  while (T.strip > goal && !dl_.expired()) {
    if (coop) {
      double ns = 0;
      std::vector<Item> nits;
      if (coop->pull(T.strip, ns, nits)) {
        T.rebuild(nits, ns);
        step = std::min(P_.shrink_init * T.strip, std::max(step, P_.shrink_min * T.strip));
        fails = 0;
        if (T.strip <= goal) break;
      }
    }
    const double max_step = P_.shrink_init * T.strip, min_step = P_.shrink_min * T.strip;
    step = std::clamp(step, min_step, max_step);
    const double target = std::max({goal, T.strip - step, strip_floor(T)});
    if (target >= T.strip) break;
    const std::vector<Item> saved = T.items;
    const double saved_strip = T.strip;
    squeeze(T, target);
    const auto t_sep = std::chrono::steady_clock::now();
    nen_limit_ = P_.nen >= 2 && fixed_.empty() && goal <= 0.0 ? saved_strip - 0.02 : 0.0;
    bool ok = separate(T);
    if (!ok && P_.pool_tries > 0 && step <= min_step) ok = persist(T);
    nen_limit_ = 0.0;
    if (ok && P_.compaction && !T.periodic) {
      compact(T);
      T.strip = std::max(goal, std::min(T.strip, T.max_x() + kEdge));
    }
    if (P_.trace)
      std::fprintf(stderr, "  shrink: strip %.1f -> %.1f %s, now %.1f (%.2fs, %zu items)\n", saved_strip, target,
                   ok ? "ok" : "FAIL", T.strip,
                   std::chrono::duration<double>(std::chrono::steady_clock::now() - t_sep).count(), T.items.size());
    if (ok) {
      if (coop) coop->offer(T.strip, T.items);
      step = std::min(max_step, 1.5 * step);
      fails = 0;
      continue;
    }
    T.rebuild(saved, saved_strip);
    step = std::max(0.5 * step, min_step);
    if (step > min_step) continue;
    if ((fails == 0 || (P_.one_way && fails % P_.disrupt_every == 0)) &&
        P_.nen >= 2 && fixed_.empty() && goal <= 0.0 && !dl_.expired()) {
      const double before_p = T.strip;
      if (!T.periodic && P_.one_way) {
        dag_compact_left(T);
        T.strip = std::min(T.strip, T.max_x() + kEdge);
      }
      const bool nen_ok = nen(T, dl_, 0.0);
      if ((nen_ok || T.strip < before_p - 0.5) && T.strip < before_p - 0.5) {
        if (coop) coop->offer(T.strip, T.items);
        step = std::min(max_step, 2.0 * min_step);
        fails = 0;
        continue;
      }
    }
    if (++fails > P_.max_fails) return false;
    if (fails % P_.disrupt_every == 0) disrupt(T);
  }
  return T.strip <= goal && T.n_pairs() == 0;
}

// Escapes a stuck feasible layout: swaps two large items (or perturbs a hotspot) and re-separates;
// keeps the old layout if that fails.
void Searcher::disrupt(Layout& T) {
  const std::vector<Item> saved = T.items;
  bool moved = false;
  if (P_.one_way && P_.ruin_lns) {
    const double u = rng_.uni();
    if (u < 0.35) moved = ruin_void(T);
    else if (u < 0.60) moved = ruin_heavy(T);
  }
  if (!moved) moved = swap_large(T) || disrupt_hotspot(T);
  if (moved && !separate(T)) {
    T.rebuild(saved, T.strip);
  } else if (moved && !T.periodic && P_.one_way) {
    dag_compact_left(T);
  }
}

// True 2D Occupancy Grid (25 mm scanline) Void-Targeted Ruin & Bubble-Collapse:
// rasterizes exact placed polygons/circles, locates the sparsest interior 300x300 mm window via 2D prefix sums,
// removes pieces around that air bubble + 5 rightmost tail pieces, and re-packs directly into the pocket.
bool Searcher::ruin_void(Layout& T) {
  if (T.periodic || !fixed_.empty() || T.items.size() < 20) return false;
  constexpr double kCell = 25.0;
  const int nx = std::clamp(static_cast<int>(std::ceil(T.strip / kCell)), 4, 800);
  const int ny = std::clamp(static_cast<int>(std::ceil(inst_.W / kCell)), 4, 200);
  std::vector<uint8_t> occ(static_cast<size_t>(nx) * ny, 0);
  std::vector<double> xs;
  xs.reserve(32);
  for (size_t idx = 0; idx < T.items.size(); ++idx) {
    const Placed& g = T.geo[idx];
    const int j0 = std::clamp(static_cast<int>(std::floor(g.box.y0 / kCell)), 0, ny - 1);
    const int j1 = std::clamp(static_cast<int>(std::ceil(g.box.y1 / kCell)), 0, ny - 1);
    if (g.circle) {
      const auto& cp = g.tmpl ? g.tmpl->poles : g.poles;
      const double cx = cp[0].c.x + g.ox, cy = cp[0].c.y + g.oy, r2 = g.r * g.r;
      const int i0 = std::clamp(static_cast<int>(std::floor(g.box.x0 / kCell)), 0, nx - 1);
      const int i1 = std::clamp(static_cast<int>(std::ceil(g.box.x1 / kCell)), 0, nx - 1);
      for (int j = j0; j <= j1; ++j) {
        const double py = (j + 0.5) * kCell - cy;
        for (int i = i0; i <= i1; ++i) {
          const double px = (i + 0.5) * kCell - cx;
          if (px * px + py * py <= r2) occ[static_cast<size_t>(j) * nx + i] = 1;
        }
      }
      continue;
    }
    const Poly& pts = g.tmpl ? g.tmpl->pts : g.pts;
    const size_t nv = pts.size();
    if (nv < 3) continue;
    for (int j = j0; j <= j1; ++j) {
      const double cy = (j + 0.5) * kCell - g.oy;
      xs.clear();
      for (size_t k = 0; k < nv; ++k) {
        const Vec& a = pts[k];
        const Vec& b = pts[k + 1 == nv ? 0 : k + 1];
        if ((a.y <= cy && cy < b.y) || (b.y <= cy && cy < a.y))
          xs.push_back(a.x + (cy - a.y) * (b.x - a.x) / (b.y - a.y) + g.ox);
      }
      if (xs.size() < 2) continue;
      std::sort(xs.begin(), xs.end());
      uint8_t* row = &occ[static_cast<size_t>(j) * nx];
      for (size_t m = 0; m + 1 < xs.size(); m += 2) {
        const int i0 = std::clamp(static_cast<int>(std::ceil(xs[m] / kCell - 0.5)), 0, nx - 1);
        const int i1 = std::clamp(static_cast<int>(std::floor(xs[m + 1] / kCell - 0.5)), 0, nx - 1);
        for (int i = i0; i <= i1; ++i) row[i] = 1;
      }
    }
  }
  const int stride = nx + 1;
  std::vector<int> ps(static_cast<size_t>(ny + 1) * stride, 0);
  for (int j = 0; j < ny; ++j) {
    int acc = 0;
    const uint8_t* row = &occ[static_cast<size_t>(j) * nx];
    int* cur = &ps[static_cast<size_t>(j + 1) * stride];
    const int* prev = &ps[static_cast<size_t>(j) * stride];
    for (int i = 0; i < nx; ++i) {
      acc += row[i];
      cur[i + 1] = prev[i + 1] + acc;
    }
  }
  const int win = std::min({12, nx, ny});
  const int max_i = std::max(0, static_cast<int>(0.88 * nx) - win);
  const int max_j = std::max(0, ny - win);
  struct Pocket {
    int sum;
    int i, j;
  };
  Pocket best[3] = {{1 << 30, 0, 0}, {1 << 30, 0, 0}, {1 << 30, 0, 0}};
  for (int j = 0; j <= max_j; j += 2) {
    for (int i = 0; i <= max_i; i += 2) {
      const int s = ps[static_cast<size_t>(j + win) * stride + i + win] -
                    ps[static_cast<size_t>(j) * stride + i + win] -
                    ps[static_cast<size_t>(j + win) * stride + i] +
                    ps[static_cast<size_t>(j) * stride + i];
      if (s < best[2].sum) {
        bool near_dup = false;
        for (int k = 0; k < 3; ++k)
          if (best[k].sum < (1 << 29) && std::abs(best[k].i - i) < win && std::abs(best[k].j - j) < win) {
            if (s < best[k].sum) best[k] = {s, i, j};
            near_dup = true;
            break;
          }
        if (!near_dup) best[2] = {s, i, j};
        std::sort(best, best + 3, [](const Pocket& a, const Pocket& b) { return a.sum < b.sum; });
      }
    }
  }
  int pick = 0;
  if (best[1].sum < (1 << 29) && rng_.uni() < 0.35) pick = 1;
  else if (best[2].sum < (1 << 29) && rng_.uni() < 0.20) pick = 2;
  const double vx = (best[pick].i + 0.5 * win) * kCell;
  const double vy = (best[pick].j + 0.5 * win) * kCell;
  const double rad = 260.0;
  const double zx0 = std::max(kEdge, vx - rad), zx1 = std::min(T.strip - kEdge, vx + rad);
  const double zy0 = std::max(kEdge, vy - rad), zy1 = std::min(inst_.W - kEdge, vy + rad);

  const size_t n = T.items.size();
  std::vector<std::pair<double, int>> near_void;
  std::vector<std::pair<double, int>> by_x1;
  near_void.reserve(n);
  by_x1.reserve(n);
  for (size_t i = 0; i < n; ++i) {
    const Box& b = T.geo[i].box;
    const double cx = 0.5 * (b.x0 + b.x1), cy = 0.5 * (b.y0 + b.y1);
    near_void.push_back({std::hypot(cx - vx, cy - vy), static_cast<int>(i)});
    by_x1.push_back({b.x1, static_cast<int>(i)});
  }
  std::sort(near_void.begin(), near_void.end());
  std::sort(by_x1.begin(), by_x1.end(), [](const auto& a, const auto& b) { return a.first > b.first; });

  std::vector<char> is_rm(n, 0);
  std::vector<int> rm;
  const size_t pocket_cap = std::clamp<size_t>(n / 7, 8, 20);
  for (const auto& [d, idx] : near_void) {
    if (rm.size() >= pocket_cap) break;
    if (d <= rad * 1.15 || rm.size() < 6) {
      is_rm[static_cast<size_t>(idx)] = 1;
      rm.push_back(idx);
    }
  }
  size_t tail_added = 0;
  for (const auto& [_, idx] : by_x1) {
    if (tail_added >= 5) break;
    if (!is_rm[static_cast<size_t>(idx)]) {
      is_rm[static_cast<size_t>(idx)] = 1;
      rm.push_back(idx);
      ++tail_added;
    }
  }
  if (rm.size() < 6) return false;

  std::vector<Item> base;
  base.reserve(n - rm.size());
  for (size_t i = 0; i < n; ++i)
    if (!is_rm[i]) base.push_back(T.items[i]);
  std::vector<int> rm_types;
  rm_types.reserve(rm.size());
  for (int idx : rm) rm_types.push_back(T.items[static_cast<size_t>(idx)].type);
  std::sort(rm_types.begin(), rm_types.end(), [&](int a, int b) {
    return inst_.types[a].area > inst_.types[b].area;
  });
  for (size_t k = 0; k + 1 < rm_types.size(); ++k)
    if (rng_.uni() < 0.25) std::swap(rm_types[k], rm_types[k + 1]);

  Layout R(inst_, T.strip);
  R.periodic = false;
  R.pin_tilt = T.pin_tilt;
  R.rebuild(base, T.strip);
  const int n_samp = P_.one_way ? 28 : 22;
  for (int type : rm_types) {
    if (dl_.expired()) return false;
    const PieceType& t = inst_.types[type];
    double best_c = kInf;
    Pose best_p{0.0, 0.0, 0.0};
    Placed best_g;
    for (int s = 0; s < n_samp && best_c > 0; ++s) {
      double th = 0.0;
      const AxisTemplate* tmpl = choose_angle_tmpl(t, th);
      const Box& ab = tmpl ? tmpl->box : (transform_shape(t, {th, 0, 0}, cand_), cand_.box);
      const double w = ab.x1 - ab.x0, h = ab.y1 - ab.y0;
      if (h > inst_.W - 2 * kEdge || w > R.strip - 2 * kEdge) continue;
      const double max_x0 = R.strip - kEdge - w;
      const double max_y0 = inst_.W - kEdge - h;
      const bool local_void = (s % 3 != 0);
      const double lx0 = local_void ? std::clamp(zx0, kEdge, max_x0) : kEdge;
      const double lx1 = local_void ? std::clamp(zx1 - w, lx0, max_x0) : max_x0;
      const double ly0 = local_void ? std::clamp(zy0, kEdge, max_y0) : kEdge;
      const double ly1 = local_void ? std::clamp(zy1 - h, ly0, max_y0) : max_y0;
      const double x0 = lx0 + rng_.uni() * std::max(0.0, lx1 - lx0);
      const double y0 = ly0 + rng_.uni() * std::max(0.0, ly1 - ly0);
      const double dx = x0 - ab.x0, dy = y0 - ab.y0;
      if (tmpl) transform_tmpl(t, *tmpl, dx, dy, cand_);
      else translate(cand_, dx, dy);
      const double c = R.eval(-1, cand_, best_c);
      if (c < best_c) {
        best_c = c;
        best_p = {th, dx, dy};
        best_g = cand_;
      }
    }
    if (best_c == kInf) {
      best_p = {choose_angle(t), 0, 0};
      transform_shape(t, best_p, best_g);
      if (!fit_container(t, R, best_p, best_g)) return false;
    }
    R.add(type, best_p, best_g);
  }
  T.rebuild(R.items, T.strip);
  return true;
}

// Heavy Ruin-and-Recreate (20-35% of pieces): either evacuates the ragged right tail (non-periodic)
// or clears a wide vertical band, then re-inserts removed pieces largest-first using Zero-Copy SIMD
// sampling (50% full-strip to tuck small tail pieces into interior voids, 50% local zone).
bool Searcher::ruin_heavy(Layout& T) {
  if (!fixed_.empty() || T.items.size() < 20) return false;
  const size_t n = T.items.size();
  const size_t target_rm = std::clamp<size_t>(static_cast<size_t>(n * (0.20 + 0.14 * rng_.uni())), 8, 44);
  const bool right_tail = !T.periodic && rng_.uni() < 0.55;
  double zone_lo = 0.0, zone_hi = T.strip;
  std::vector<int> rm;
  rm.reserve(target_rm);
  if (right_tail) {
    std::vector<std::pair<double, int>> by_x1;
    by_x1.reserve(n);
    for (size_t i = 0; i < n; ++i) by_x1.push_back({T.geo[i].box.x1, static_cast<int>(i)});
    std::sort(by_x1.begin(), by_x1.end(), [](const auto& a, const auto& b) { return a.first > b.first; });
    zone_lo = T.strip;
    for (size_t k = 0; k < target_rm && k < by_x1.size(); ++k) {
      const int idx = by_x1[k].second;
      rm.push_back(idx);
      zone_lo = std::min(zone_lo, T.geo[static_cast<size_t>(idx)].box.x0);
    }
    zone_lo = std::max(kEdge, zone_lo - 40.0);
    zone_hi = T.strip;
  } else {
    const double xc = rng_.uni() * T.strip;
    std::vector<std::pair<double, int>> by_d;
    by_d.reserve(n);
    for (size_t i = 0; i < n; ++i) {
      const double cx = 0.5 * (T.geo[i].box.x0 + T.geo[i].box.x1);
      double d = std::fabs(cx - xc);
      if (T.periodic) d = std::min(d, T.strip - d);
      by_d.push_back({d, static_cast<int>(i)});
    }
    std::sort(by_d.begin(), by_d.end());
    zone_lo = T.strip;
    zone_hi = 0.0;
    for (size_t k = 0; k < target_rm && k < by_d.size(); ++k) {
      const int idx = by_d[k].second;
      rm.push_back(idx);
      zone_lo = std::min(zone_lo, T.geo[static_cast<size_t>(idx)].box.x0);
      zone_hi = std::max(zone_hi, T.geo[static_cast<size_t>(idx)].box.x1);
    }
    zone_lo = std::max(kEdge, zone_lo - 40.0);
    zone_hi = std::min(T.strip, zone_hi + 40.0);
  }
  if (rm.size() < 6) return false;
  std::vector<char> is_rm(n, 0);
  for (int idx : rm) is_rm[static_cast<size_t>(idx)] = 1;

  std::vector<Item> base;
  base.reserve(n - rm.size());
  for (size_t i = 0; i < n; ++i)
    if (!is_rm[i]) base.push_back(T.items[i]);

  std::vector<int> rm_types;
  rm_types.reserve(rm.size());
  for (int idx : rm) rm_types.push_back(T.items[static_cast<size_t>(idx)].type);
  std::sort(rm_types.begin(), rm_types.end(), [&](int a, int b) {
    return inst_.types[a].area > inst_.types[b].area;
  });
  for (size_t k = 0; k + 1 < rm_types.size(); ++k)
    if (rng_.uni() < 0.30) std::swap(rm_types[k], rm_types[k + 1]);

  Layout R(inst_, T.strip);
  R.periodic = T.periodic;
  R.pin_tilt = T.pin_tilt;
  R.rebuild(base, T.strip);
  const int n_samp = P_.one_way ? 28 : 20;
  for (int type : rm_types) {
    if (dl_.expired()) return false;
    const PieceType& t = inst_.types[type];
    double best_c = kInf;
    Pose best_p{0.0, 0.0, 0.0};
    Placed best_g;
    for (int s = 0; s < n_samp && best_c > 0; ++s) {
      double th = 0.0;
      const AxisTemplate* tmpl = choose_angle_tmpl(t, th);
      const Box& ab = tmpl ? tmpl->box : (transform_shape(t, {th, 0, 0}, cand_), cand_.box);
      const double w = ab.x1 - ab.x0, h = ab.y1 - ab.y0;
      if (h > inst_.W - 2 * kEdge || w > (R.periodic ? R.strip - kGap : R.strip - 2 * kEdge)) continue;
      double x0 = 0.0;
      if (R.periodic) {
        x0 = rng_.uni() * R.strip;
      } else {
        const double max_x0 = R.strip - kEdge - w;
        const bool global_probe = (s % 2 == 0);
        const double lo = global_probe ? kEdge : std::clamp(zone_lo, kEdge, max_x0);
        const double hi = global_probe ? max_x0 : std::clamp(zone_hi - w, lo, max_x0);
        x0 = lo + rng_.uni() * std::max(0.0, hi - lo);
      }
      const double y0 = kEdge + rng_.uni() * (inst_.W - 2 * kEdge - h);
      const double dx = x0 - ab.x0, dy = y0 - ab.y0;
      if (tmpl) transform_tmpl(t, *tmpl, dx, dy, cand_);
      else translate(cand_, dx, dy);
      const double c = R.eval(-1, cand_, best_c);
      if (c < best_c) {
        best_c = c;
        best_p = {th, dx, dy};
        best_g = cand_;
      }
    }
    if (best_c == kInf) {
      best_p = {choose_angle(t), 0, 0};
      transform_shape(t, best_p, best_g);
      if (!fit_container(t, R, best_p, best_g)) return false;
    }
    R.add(type, best_p, best_g);
  }
  T.rebuild(R.items, T.strip);
  return true;
}

// Localized Ruin-and-Recreate (LNS) inside a vertical band: escapes macro-topology traps that
// single-pair swaps cannot break, while preserving strict grainline angles via choose_angle().
bool Searcher::ruin_band(Layout& T) {
  if (!fixed_.empty() || T.items.size() < 12) return false;
  const double xc = rng_.uni() * T.strip;
  const double hw = (0.14 + 0.10 * rng_.uni()) * T.strip;
  std::vector<std::pair<double, int>> scored;
  scored.reserve(T.items.size());
  for (size_t i = 0; i < T.items.size(); ++i) {
    const double cx = 0.5 * (T.geo[i].box.x0 + T.geo[i].box.x1);
    double d = std::fabs(cx - xc);
    if (T.periodic) d = std::min(d, T.strip - d);
    scored.push_back({d, static_cast<int>(i)});
  }
  std::sort(scored.begin(), scored.end());
  const size_t max_rm = std::clamp<size_t>(T.items.size() / 4, 3, 12);
  std::vector<int> rm;
  for (const auto& [d, idx] : scored) {
    if (rm.size() >= max_rm) break;
    if (d <= hw || rm.size() < 4) rm.push_back(idx);
  }
  if (rm.size() < 3) return false;
  std::vector<char> is_rm(T.items.size(), 0);
  for (int idx : rm) is_rm[static_cast<size_t>(idx)] = 1;

  std::vector<Item> base;
  base.reserve(T.items.size() - rm.size());
  for (size_t i = 0; i < T.items.size(); ++i)
    if (!is_rm[i]) base.push_back(T.items[i]);
  std::vector<int> rm_types;
  rm_types.reserve(rm.size());
  for (int idx : rm) rm_types.push_back(T.items[static_cast<size_t>(idx)].type);
  // Largest ruined pieces first with light tie jitter so recreated topology genuinely diversifies.
  std::sort(rm_types.begin(), rm_types.end(), [&](int a, int b) {
    return inst_.types[a].area > inst_.types[b].area;
  });
  for (size_t k = 0; k + 1 < rm_types.size(); ++k)
    if (rng_.uni() < 0.25) std::swap(rm_types[k], rm_types[k + 1]);

  Layout R(inst_, T.strip);
  R.periodic = T.periodic;
  R.pin_tilt = T.pin_tilt;
  R.rebuild(base, T.strip);
  for (int type : rm_types) {
    const PieceType& t = inst_.types[type];
    double best_c = kInf;
    Pose best_p{0.0, 0.0, 0.0};
    Placed best_g;
    for (int s = 0; s < 10 && best_c > 0; ++s) {
      double th = 0.0;
      const AxisTemplate* tmpl = choose_angle_tmpl(t, th);
      const Box& ab = tmpl ? tmpl->box : (transform_shape(t, {th, 0, 0}, cand_), cand_.box);
      const double w = ab.x1 - ab.x0, h = ab.y1 - ab.y0;
      if (h > inst_.W - 2 * kEdge || w > (R.periodic ? R.strip - kGap : R.strip - 2 * kEdge)) continue;
      double x0 = xc + (rng_.uni() * 2.0 - 1.0) * (1.25 * hw) - 0.5 * w;
      if (R.periodic) {
        x0 -= R.strip * std::floor(x0 / R.strip);
      } else {
        x0 = std::clamp(x0, kEdge, R.strip - kEdge - w);
      }
      const double y0 = kEdge + rng_.uni() * (inst_.W - 2 * kEdge - h);
      const double dx = x0 - ab.x0, dy = y0 - ab.y0;
      if (tmpl) transform_tmpl(t, *tmpl, dx, dy, cand_);
      else translate(cand_, dx, dy);
      const double c = R.eval(-1, cand_, best_c);
      if (c < best_c) {
        best_c = c;
        best_p = {th, dx, dy};
        best_g = cand_;
      }
    }
    if (best_c == kInf) {
      best_p = {choose_angle(t), 0, 0};
      transform_shape(t, best_p, best_g);
      if (!fit_container(t, R, best_p, best_g)) return false;
    }
    R.add(type, best_p, best_g);
  }
  T.rebuild(R.items, T.strip);
  return true;
}

// sparrow's exploration: instead of going back to the last feasible length, stays at the length the
// separation failed at. Keeps a diverse pool of near-feasible layouts and restarts from one of the
// least overlapping (index |N(0,1)| in overlap order) after swapping large items or ruining a hotspot.
bool Searcher::persist(Layout& T) {
  std::vector<std::pair<double, std::vector<Item>>> pool{{T.total_overlap(), T.items}};
  for (int r = 0; r < P_.pool_tries && !dl_.expired(); ++r) {
    std::sort(pool.begin(), pool.end(), [](const auto& a, const auto& b) { return a.first < b.first; });
    const size_t k = std::min(pool.size() - 1, static_cast<size_t>(std::fabs(rng_.normal())));
    T.rebuild(pool[k].second, T.strip);
    bool moved = false;
    if (P_.one_way && P_.ruin_lns && (r % 5 == 3)) moved = ruin_void(T);
    else if ((P_.one_way || P_.free_rotation) && P_.ruin_lns && (r % 5 == 4)) moved = ruin_heavy(T);
    else if (P_.ruin_lns && (r % 3 == 2)) moved = ruin_band(T);
    if (!moved) {
      moved = (r % 3 == 2) ? (disrupt_hotspot(T) || swap_large(T)) : (swap_large(T) || disrupt_hotspot(T));
      if (!moved) disrupt_hotspot(T);
    }
    if (separate(T)) return true;
    const double ov = T.total_overlap();
    // Diversity filter: skip near-duplicate overlap values so the pool holds distinct basins.
    bool dup = false;
    for (const auto& entry : pool) {
      if (std::fabs(entry.first - ov) <= 1e-3 * std::max(1.0, ov)) {
        dup = true;
        break;
      }
    }
    if (!dup) pool.emplace_back(ov, T.items);
  }
  return false;
}

// Swaps the poses of two large items of different types (rebuilds T); false if no swap fits.
bool Searcher::swap_large(Layout& T) {
  std::vector<int> idx;
  idx.reserve(T.items.size());
  for (size_t i = 0; i < T.items.size(); ++i)
    if (!is_fixed(static_cast<int>(i))) idx.push_back(static_cast<int>(i));
  if (idx.size() < 2) return false;
  std::sort(idx.begin(), idx.end(), [&](int a, int b) {
    return inst_.types[T.items[a].type].area > inst_.types[T.items[b].type].area;
  });
  const size_t pool = std::max<size_t>(2, idx.size() / 4);
  for (int tries = 0; tries < 20; ++tries) {
    const int i = idx[rng_.below(std::min(pool, idx.size()))], j = idx[rng_.below(std::min(pool, idx.size()))];
    if (T.items[i].type == T.items[j].type) continue;
    std::vector<Item> its = T.items;
    if (P_.one_way) {
      std::swap(its[i].pose.x, its[j].pose.x);
      std::swap(its[i].pose.y, its[j].pose.y);
      its[i].pose.th = 0.0;
      its[j].pose.th = 0.0;
    } else if (P_.free_rotation || (P_.nen == 3 && P_.nen_cap_deg >= 45.0)) {
      std::swap(its[i].pose, its[j].pose);
    } else {
      // Swap (x, y) AND cardinal 90-deg orientation (snapping any slanted composite angle to nearest 90 deg):
      // preserves 100% strict grainline compliance (bad8 = 0) while keeping full horizontal<->vertical swap power.
      const double qi = std::round(its[i].pose.th * (2.0 / kPi)) * (kPi / 2.0);
      const double qj = std::round(its[j].pose.th * (2.0 / kPi)) * (kPi / 2.0);
      std::swap(its[i].pose.x, its[j].pose.x);
      std::swap(its[i].pose.y, its[j].pose.y);
      its[i].pose.th = qj;
      its[j].pose.th = qi;
    }
    if (!fit_container(inst_.types[its[i].type], T, its[i].pose, cand_) ||
        !fit_container(inst_.types[its[j].type], T, its[j].pose, cand_))
      continue;
    T.rebuild(its, T.strip);
    return true;
  }
  return false;
}

// Local ruin-and-recreate around the most heavily penalized colliding item (works even when all large
// items share the same type). Moves the hotspot item and up to 2 colliding neighbors to fresh poses.
bool Searcher::disrupt_hotspot(Layout& T) {
  if (T.items.empty()) return false;
  int hot = -1;
  double best_score = -1.0;
  for (int i = 0; i < static_cast<int>(T.items.size()); ++i) {
    if (is_fixed(i) || !T.colliding(i)) continue;
    double sc = 0;
    for (const auto& [j, o] : T.coll_neighbors(i)) sc += T.pair_weight(i, j) * o;
    if (sc > best_score) {
      best_score = sc;
      hot = i;
    }
  }
  if (hot < 0) {
    for (int tries = 0; tries < 8; ++tries) {
      const int cand = static_cast<int>(rng_.below(T.items.size()));
      if (!is_fixed(cand)) {
        hot = cand;
        break;
      }
    }
    if (hot < 0) return false;
  }
  std::vector<int> cluster{hot};
  const auto& nbrs = T.coll_neighbors(hot);
  for (const auto& [j, _] : nbrs) {
    if (cluster.size() >= 3) break;
    if (!is_fixed(j) && std::find(cluster.begin(), cluster.end(), j) == cluster.end()) cluster.push_back(j);
  }
  std::vector<Item> its = T.items;
  bool changed = false;
  const double base_x = (!T.periodic && win_x0_ > 0.0 && win_x0_ < T.strip - 1.0) ? win_x0_ : 0.0;
  for (int id : cluster) {
    const PieceType& t = inst_.types[its[id].type];
    for (int tries = 0; tries < 8; ++tries) {
      Pose p{choose_angle(t), base_x + rng_.uni() * std::max(1.0, T.strip - base_x), rng_.uni() * inst_.W};
      if (fit_container(t, T, p, cand_)) {
        its[id].pose = p;
        changed = true;
        break;
      }
    }
  }
  if (!changed) return false;
  T.rebuild(its, T.strip);
  return true;
}

bool Searcher::try_next_set(Layout& L) {
  ++st_.attempts;
  Layout T = L;
  if (P_.compaction) compact(T);
  double front = T.max_x();
  for (int t : one_set_by_area(inst_, 1)) {
    if (dl_.expired()) return false;
    place_lbf(T, t, front);
  }
  T.strip = std::max(inst_.L, front + kEdge);
  if (!shrink_to(T, inst_.L)) return false;
  L = std::move(T);
  ++st_.attempt_ok;
  return true;
}

bool Searcher::try_tail_window(Layout& L, int target_free) {
  if (static_cast<int>(L.items.size()) <= target_free + 30) return try_next_set(L);
  ++st_.attempts;
  Layout T = L;
  if (P_.compaction) compact(T);
  std::vector<double> x1s;
  x1s.reserve(T.geo.size());
  for (const Placed& g : T.geo) x1s.push_back(g.box.x1);
  std::sort(x1s.begin(), x1s.end());
  const int n_freeze = std::clamp(static_cast<int>(x1s.size()) - target_free, 0, static_cast<int>(x1s.size()) - 1);
  if (n_freeze < static_cast<int>(x1s.size()) / 4) return try_next_set(L);
  const double cut_x = x1s[static_cast<size_t>(n_freeze)];

  struct Guard {
    std::vector<char>& f;
    double& w;
    ~Guard() {
      f.clear();
      w = 0.0;
    }
  } guard{fixed_, win_x0_};

  fixed_.assign(T.items.size(), 0);
  double min_free_x0 = cut_x;
  for (size_t i = 0; i < T.items.size(); ++i) {
    if (T.geo[i].box.x1 <= cut_x) {
      fixed_[i] = 1;
    } else {
      min_free_x0 = std::min(min_free_x0, T.geo[i].box.x0);
    }
  }
  win_x0_ = std::max(0.0, min_free_x0 - 20.0);

  double front = T.max_x();
  for (int t : one_set_by_area(inst_, 1)) {
    if (dl_.expired()) return false;
    place_lbf(T, t, front);
    fixed_.push_back(0);
  }
  T.strip = std::max(inst_.L, front + kEdge);
  if (!shrink_to(T, inst_.L)) return false;
  L = std::move(T);
  ++st_.attempt_ok;
  return true;
}

// Strip packing of exactly n_sets sets: minimise the used length (no upper bound on the sheet).
void Searcher::minimize_strip(Layout& L, int n_sets) { minimize_pool(L, one_set_by_area(inst_, n_sets)); }

void Searcher::minimize_pool(Layout& L, std::vector<int> pool) {
  if (P_.order_mode == 1) {
    // Jittered area: interleaves S/M/L/XL sizes so complementary sizes co-pack into W columns.
    std::vector<std::pair<double, int>> key;
    key.reserve(pool.size());
    for (int t : pool) key.push_back({inst_.types[t].area * (0.65 + 0.70 * rng_.uni()), t});
    std::stable_sort(key.begin(), key.end(), [](const auto& a, const auto& b) { return a.first > b.first; });
    for (size_t i = 0; i < pool.size(); ++i) pool[i] = key[i].second;
  } else if (P_.order_mode == 2) {
    std::stable_sort(pool.begin(), pool.end(), [&](int a, int b) {
      const Box &ba = inst_.types[a].axis[0].box, &bb = inst_.types[b].axis[0].box;
      return (ba.x1 - ba.x0) > (bb.x1 - bb.x0);
    });
  } else if (P_.order_mode == 3) {
    std::stable_sort(pool.begin(), pool.end(), [&](int a, int b) {
      const Box &ba = inst_.types[a].axis[0].box, &bb = inst_.types[b].axis[0].box;
      return (ba.y1 - ba.y0) > (bb.y1 - bb.y0);
    });
  } else if (P_.order_mode == 4) {
    std::stable_sort(pool.begin(), pool.end(), [&](int a, int b) { return inst_.types[a].perim > inst_.types[b].perim; });
  } else {
    std::stable_sort(pool.begin(), pool.end(), [&](int a, int b) { return inst_.types[a].area > inst_.types[b].area; });
  }
  L.rebuild({}, 2 * inst_.L);
  double front = 0;
  for (int t : pool) place_lbf(L, t, front);
  L.strip = front + kEdge;
  if (P_.compaction) {
    compact(L);
    if (P_.one_way) {
      evacuate_tail(L);
      compact(L);
    }
    L.strip = L.max_x() + kEdge;
  }
  continue_strip(L);
}

void Searcher::minimize_periodic_strip(Layout& L, int n_sets) {
  minimize_periodic_pool(L, one_set_by_area(inst_, n_sets));
}

// Direct periodic strip packing from scratch: places items quickly via LBF (no wall compaction bias),
// immediately switches to wrap-around periodic geometry, and spends 100% of search time shrinking period.
void Searcher::minimize_periodic_pool(Layout& L, std::vector<int> pool) {
  std::stable_sort(pool.begin(), pool.end(), [&](int a, int b) { return inst_.types[a].area > inst_.types[b].area; });
  L.periodic = false;
  L.rebuild({}, 2 * inst_.L);
  double front = 0;
  for (int t : pool) place_lbf(L, t, front);
  const double period0 = std::max(L.max_x() + kEdge + kGap + 1e-6, 1.0);
  L.periodic = true;
  L.rebuild(L.items, period0);
  continue_strip(L);
}

void Searcher::continue_strip(Layout& L, TileShared* coop) {
  const Deadline full = dl_;
  if (P_.nen) {
    L.pin_tilt = true;
    const auto left = dl_.t - std::chrono::steady_clock::now();
    const auto res = P_.one_way ? std::min<std::chrono::steady_clock::duration>(std::chrono::milliseconds(250), left / 16)
                                : std::min<std::chrono::steady_clock::duration>(std::chrono::milliseconds(800), left / 8);
    dl_.t -= res;
  }
  if (P_.one_way && P_.compaction && !L.periodic && L.n_pairs() == 0) {
    evacuate_tail(L);
    compact(L);
    L.strip = std::min(L.strip, L.max_x() + kEdge);
  }
  while (!dl_.expired() && L.strip > strip_floor(L) + 1e-6) shrink_to(L, 0.0, coop);
  dl_ = full;
  if (nen(L, dl_) && coop) coop->offer(L.strip, L.items);
}
