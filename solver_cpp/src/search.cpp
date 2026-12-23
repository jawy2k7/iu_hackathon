#include "search.hpp"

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
    : inst_(inst), P_(p), rng_(seed), dl_(dl), y_dir_(p.grain ? p.y_dir : 1) {
  if (P_.grain) {
    grain_cache_.resize(inst_.types.size());
    for (size_t ti = 0; ti < inst_.types.size(); ++ti) {
      const PieceType& t = inst_.types[ti];
      auto add_world = [&](double phi) {
        GrainPose gp;
        gp.th = t.circle ? 0.0 : (phi - t.theta0);
        transform_shape(t, {gp.th, 0.0, 0.0}, gp.base);
        gp.w = gp.base.box.x1 - gp.base.box.x0;
        gp.h = gp.base.box.y1 - gp.base.box.y0;
        gp.fits_w = gp.h <= inst_.W - 2 * kEdge;
        grain_cache_[ti].push_back(std::move(gp));
      };
      if (t.circle) {
        add_world(0.0);
      } else if (!t.allowed_angles.empty()) {  // the piece's own list replaces the global angles
        for (double deg : t.allowed_angles) add_world(deg * kPi / 180.0);
        auto& gc = grain_cache_[ti];
        const bool any_fit = std::any_of(gc.begin(), gc.end(), [](const GrainPose& g) { return g.fits_w; });
        if (any_fit)
          gc.erase(std::remove_if(gc.begin(), gc.end(), [](const GrainPose& g) { return !g.fits_w; }), gc.end());
      } else if (P_.one_way) {
        add_world(0.0);
        if (P_.tilt > 0.0) {
          add_world(-P_.tilt);
          add_world(P_.tilt);
        }
      } else {
        add_world(0.0);
        add_world(kPi);
        if (P_.tilt > 0.0) {
          add_world(-P_.tilt);
          add_world(P_.tilt);
          add_world(kPi - P_.tilt);
          add_world(kPi + P_.tilt);
        }
      }
      const double bw = grain_cache_[ti][0].w, bh = grain_cache_[ti][0].h;
      fill_.push_back(t.circle ? 1.0 : t.area / std::max(1e-9, bw * bh));
    }
  }
}

int Searcher::choose_grain_idx(int type) {
  const auto& gc = grain_cache_[type];
  if (gc.size() <= 1) return 0;
  if (own_angles(type)) return static_cast<int>(rng_.below(gc.size()));
  if (P_.one_way) {
    // [0]: 0, [1]: -tilt, [2]: +tilt
    const double u = rng_.uni();
    if (u < 0.10) return 1;
    if (u < 0.20) return 2;
    return 0;
  }
  const bool flip = rng_.uni() >= 0.5;
  if (P_.tilt <= 0.0) return flip ? 1 : 0;
  // [0]: 0, [1]: pi, [2]: -tilt, [3]: +tilt, [4]: pi-tilt, [5]: pi+tilt
  const double u = rng_.uni();
  if (u < 0.10) return flip ? 4 : 2;
  if (u < 0.20) return flip ? 5 : 3;
  return flip ? 1 : 0;
}

int Searcher::find_grain_idx(int type, double th) const {
  const auto& gc = grain_cache_[type];
  int best = 0;
  double best_err = kInf;
  for (size_t ai = 0; ai < gc.size(); ++ai) {
    const double err = std::fabs(std::remainder(th - gc[ai].th, 2.0 * kPi));
    if (err < best_err) {
      best_err = err;
      best = static_cast<int>(ai);
    }
  }
  return best;
}

int Searcher::other_angle_idx(int type, int ai) {
  const size_t n = grain_cache_[type].size();
  if (n <= 1) return ai;
  const int k = static_cast<int>(rng_.below(n - 1));
  return k < ai ? k : k + 1;
}

int Searcher::flip_180_idx(int type, int ai) {
  if (own_angles(type)) return other_angle_idx(type, ai);
  if (P_.tilt <= 0.0) return ai ^ 1;
  static constexpr int kFlip[6] = {1, 0, 4, 5, 2, 3};
  return kFlip[ai];
}

int Searcher::change_tilt_idx(int type, int ai) {
  if (own_angles(type)) return other_angle_idx(type, ai);
  if (P_.one_way) {
    if (ai == 0) return rng_.uni() < 0.5 ? 1 : 2;
    if (ai == 1) return rng_.uni() < 0.65 ? 0 : 2;
    return rng_.uni() < 0.65 ? 0 : 1;
  }
  const bool pi_side = (ai == 1 || ai == 4 || ai == 5);
  const int s0 = pi_side ? 1 : 0, sm = pi_side ? 4 : 2, sp = pi_side ? 5 : 3;
  if (ai == s0) return rng_.uni() < 0.5 ? sm : sp;
  if (ai == sm) return rng_.uni() < 0.65 ? s0 : sp;
  return rng_.uni() < 0.65 ? s0 : sm;
}

// Mostly axis-aligned (long side along the sheet), sometimes any feasible rotation.
double Searcher::choose_angle(const PieceType& t) {
  if (t.circle) return 0;
  if (!t.allowed_angles.empty()) return t.fit_angles[rng_.below(t.fit_angles.size())];
  if (P_.grain) {  // world angle th + theta0 is 0 or 180 (one_way: 0 only), 80% straight + 10% -tilt + 10% +tilt
    double a = P_.one_way ? 0.0 : (rng_.uni() < 0.5 ? 0.0 : kPi);
    if (P_.tilt > 0) {
      const double u = rng_.uni();
      if (u < 0.10) a -= P_.tilt;
      else if (u < 0.20) a += P_.tilt;
    }
    return a - t.theta0;
  }
  const bool any_axis = t.fit_axis[0] || t.fit_axis[1] || t.fit_axis[2] || t.fit_axis[3];
  if (any_axis && (rng_.uni() < 0.85 || !P_.free_rotation)) {
    const double* weight = t.rot_w;  // long side along the sheet preferred by default
    double total = 0;
    for (int k = 0; k < 4; ++k) total += t.fit_axis[k] ? weight[k] : 0.0;
    double u = rng_.uni() * total;
    for (int k = 0; k < 4; ++k) {
      if (!t.fit_axis[k]) continue;
      if (u < weight[k]) return k * kPi / 2;
      u -= weight[k];
    }
  }
  return t.fit_angles[rng_.below(t.fit_angles.size())];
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

// g = src moved by (dx, dy), pushed back inside the container: no re-rotation needed.
bool Searcher::shift_container(const Placed& src, const Layout& L, double dx, double dy, Pose& p, Placed& g) {
  if (!clamp_shift(src.box, L, inst_.W, dx, dy)) return false;
  translated(src, dx, dy, g);
  p.x += dx;
  p.y += dy;
  return true;
}

// Structured poses for place_lbf (grain mode), kept only when better than best_obj:
//  - y against the sheet edges or against the top/bottom of a placed piece near the front, then pushed
//    left by bisection from the best x known so far (one test rejects a hopeless y);
//  - small pieces: points inside the bounding boxes of much larger pieces that leave holes in them.
void Searcher::contact_candidates(const Layout& L, int type, double front, Pose& best, double& best_obj) {
  constexpr int kNeighbours = 14, kHosts = 5, kPoints = 6;
  constexpr double kTouch = 1e-6;  // clears the strict gap test
  const auto& gc = grain_cache_[type];
  auto test = [&](const GrainPose& gp, double x0, double y0) {
    const double obj = x0 + gp.w + y_cost(y0, y0 + gp.h);
    if (obj >= best_obj) return false;
    const double dx = x0 - gp.base.box.x0, dy = y0 - gp.base.box.y0;
    translated(gp.base, dx, dy, cand_);
    if (!L.is_free(-1, cand_)) return false;
    best_obj = obj;
    best = {gp.th, dx, dy};
    best_g_ = cand_;
    return true;
  };
  auto push_left = [&](const GrainPose& gp, double y0) {
    if (y0 < kEdge || y0 + gp.h > inst_.W - kEdge) return;
    double hi = std::min(front + kGap + kTouch, best_obj - gp.w - y_cost(y0, y0 + gp.h) - 1e-3);
    if (hi < kEdge || !test(gp, hi, y0)) return;
    double lo = kEdge;
    if (test(gp, lo, y0)) return;
    while (hi - lo > 0.5) {
      const double mid = 0.5 * (lo + hi);
      if (test(gp, mid, y0)) hi = mid;
      else lo = mid;
    }
  };
  const size_t n_wall = std::min<size_t>(2, gc.size());
  for (size_t k = 0; k < n_wall; ++k) {
    const GrainPose& gp = gc.size() <= 2 ? gc[k] : gc[choose_grain_idx(type)];
    if (!gp.fits_w) continue;
    const double y_lo = kEdge, y_hi = inst_.W - kEdge - gp.h, pad = std::min(1e-6, 0.25 * (y_hi - y_lo));
    push_left(gp, y_dir_ > 0 ? y_lo + pad : y_hi - pad);
    push_left(gp, y_dir_ > 0 ? y_hi - pad : y_lo + pad);
  }
  const size_t n = L.geo.size();
  if (n == 0) return;
  for (int k = 0, tries = 0; k < kNeighbours && tries < 4 * kNeighbours; ++tries) {
    const Box& b = L.geo[rng_.below(n)].box;
    const GrainPose& gp = gc[choose_grain_idx(type)];
    if (!gp.fits_w || b.x1 < front - 2.0 * gp.w) continue;  // behind the front: rarely free
    ++k;
    push_left(gp, b.y1 + kGap + kTouch);
    push_left(gp, b.y0 - gp.h - kGap - kTouch);
  }
  const double area = inst_.types[type].area;
  for (int k = 0, tries = 0; k < kHosts && tries < 4 * kHosts; ++tries) {
    const size_t j = rng_.below(n);
    const int host = L.items[j].type;
    if (fill_[host] >= 0.72 || area > 0.45 * inst_.types[host].area) continue;
    ++k;
    const Box& b = L.geo[j].box;
    for (int q = 0; q < kPoints; ++q) {
      const GrainPose& gp = gc[choose_grain_idx(type)];
      const double rx = b.x1 - b.x0 - gp.w, ry = b.y1 - b.y0 - gp.h;
      if (!gp.fits_w || rx <= 0 || ry <= 0) continue;
      const double x0 = std::max(kEdge, b.x0 + rng_.uni() * rx);
      test(gp, x0, std::clamp(b.y0 + rng_.uni() * ry, kEdge, inst_.W - kEdge - gp.h));
    }
  }
}

// Left-bottom fill by sampling: best collision-free pose by (right edge, then low y), then slide.
void Searcher::place_lbf(Layout& L, int type, double& front) {
  const PieceType& t = inst_.types[type];
  double best_obj = kInf;
  Pose best;
  if (P_.grain) {
    const auto& gc = grain_cache_[type];
    contact_candidates(L, type, front, best, best_obj);
    for (int k = 0; k < P_.lbf_samples; ++k) {
      const GrainPose& gp = gc[choose_grain_idx(type)];
      if (!gp.fits_w) continue;
      const double w = gp.w, h = gp.h;
      const double hi = front + kGap;
      const double lo = rng_.uni() < 0.5 ? 0.0 : std::max(0.0, front - 3 * w);
      const double x0 = kEdge + lo + rng_.uni() * (hi - lo);
      const double y_lo = kEdge, y_hi = inst_.W - kEdge - h;
      double y0;
      if (rng_.uni() < 0.20) {
        const double pad = std::min(1e-6, 0.25 * (y_hi - y_lo));
        y0 = rng_.uni() < 0.5 ? (y_lo + pad) : (y_hi - pad);
      } else {
        y0 = y_lo + rng_.uni() * (y_hi - y_lo);
      }
      const double dx = x0 - gp.base.box.x0, dy = y0 - gp.base.box.y0;
      const double obj = gp.base.box.x1 + dx + y_cost(y0, y0 + h);
      if (obj >= best_obj) continue;
      translated(gp.base, dx, dy, cand_);
      if (!L.is_free(-1, cand_)) continue;
      best_obj = obj;
      best = {gp.th, dx, dy};
      best_g_ = cand_;
    }
    if (best_obj == kInf) {  // right of everything is always free
      int ai = choose_grain_idx(type);
      if (!gc[ai].fits_w) {
        for (size_t j = 0; j < gc.size(); ++j)
          if (gc[j].fits_w) {
            ai = static_cast<int>(j);
            break;
          }
      }
      const GrainPose& gp = gc[ai];
      const double y_lo = kEdge, y_hi = std::max(kEdge, inst_.W - kEdge - gp.h);
      const double pad = std::min(1e-6, 0.25 * (y_hi - y_lo));
      const double y0 = y_dir_ > 0 ? y_lo + pad : y_hi - pad;
      const double dx = front + kGap + 1e-6 - gp.base.box.x0, dy = y0 - gp.base.box.y0;
      translated(gp.base, dx, dy, best_g_);
      best = {gp.th, dx, dy};
      best_obj = best_g_.box.x1 + y_cost(best_g_.box.y0, best_g_.box.y1);
    }
  } else {
    for (int k = 0; k < P_.lbf_samples; ++k) {
      Pose p{choose_angle(t), 0, 0};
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
  if (P_.grain) y_dir_ = -y_dir_;  // alternate the side the pieces lean on
  for (int i : order) {
    if (dl_.expired()) return;
    Pose p = L.items[i].pose;
    g = L.geo[i];
    double obj = g.box.x1 + y_cost(g.box.y0, g.box.y1);
    const double before = obj;
    slide(L, i, inst_.types[L.items[i].type], p, g, obj);
    if (obj < before) L.set_pose(i, p, g);
  }
}

void Searcher::slide(Layout& L, int self, const PieceType& t, Pose& p, Placed& g, double& obj) {
  static const double dirs_std[6][3] = {{-1, 0, 0}, {0, -1, 0}, {-1, -1, 0}, {-1, 1, 0}, {0, 0, 1}, {0, 0, -1}};
  static const double dirs_grain[8][3] = {
      {-1, 0, 0}, {0, -1, 0}, {-1, -1, 0}, {-1, 1, 0}, {-1, 0.5, 0}, {-1, -0.5, 0}, {-0.5, 1, 0}, {-0.5, -1, 0}};
  const double (*dirs)[3] = P_.grain ? dirs_grain : dirs_std;
  const int ndirs = P_.grain ? 8 : 6;
  double step = std::max(0.5, 0.25 * t.size), astep = can_rotate(t) ? 0.05 : 0.0;
  for (int it = 0; it < 200 && step > 0.01; ++it) {
    bool moved = false;
    for (int di = 0; di < ndirs; ++di) {
      const auto& d = dirs[di];
      if (d[2] != 0 && astep < 1e-4) continue;
      const double sx = d[0] * step, sy = d[1] * y_dir_ * step;
      Pose q{p.th + d[2] * astep, p.x + sx, p.y + sy};
      if (d[2] == 0) {
        translated(g, sx, sy, tmp_);
      } else {
        transform_shape(t, q, tmp_);
      }
      if (tmp_.box.x0 < kEdge || tmp_.box.x1 > L.strip - kEdge || tmp_.box.y0 < kEdge || tmp_.box.y1 > inst_.W - kEdge) continue;
      const double o = tmp_.box.x1 + y_cost(tmp_.box.y0, tmp_.box.y1);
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
  const int type = L.items[i].type;
  const PieceType& t = inst_.types[type];
  Pose best = L.items[i].pose;
  best_g_ = L.geo[i];
  double best_c = L.eval(i, best_g_, kInf);
  ++st_.moves;
  if (P_.grain) {
    const auto& gc = grain_cache_[type];
    int best_ai = find_grain_idx(type, best.th);
    const double max_w = L.periodic ? L.strip - kGap : L.strip - 2 * kEdge;
    for (int k = 0; k < P_.container_samples && best_c > 0; ++k) {
      ++st_.evals;
      const int ai = choose_grain_idx(type);
      const GrainPose& gp = gc[ai];
      if (!gp.fits_w || gp.w > max_w) continue;
      const double dx = L.periodic ? rng_.uni() * L.strip - gp.base.box.x0
                                   : kEdge + rng_.uni() * (L.strip - 2 * kEdge - gp.w) - gp.base.box.x0;
      const double dy = kEdge + rng_.uni() * (inst_.W - 2 * kEdge - gp.h) - gp.base.box.y0;
      translated(gp.base, dx, dy, cand_);
      const double c = L.eval(i, cand_, best_c);
      if (c < best_c) {
        best_c = c;
        best = {gp.th, dx, dy};
        best_g_ = cand_;
        best_ai = ai;
      }
    }
    const double sigma = 0.25 * t.size;
    const bool own = own_angles(type);
    const double p_flip = own ? (gc.size() > 1 ? 0.35 : 0.0) : P_.one_way ? 0.0 : (P_.tilt > 0.0 ? 0.25 : 0.35);
    const double p_tilt = !own && P_.tilt > 0.0 ? 0.15 : 0.0;
    const bool scan = own ? gc.size() > 2 : P_.tilt > 0.0 && !t.circle;  // more angles than the 180 degree turn
    for (int k = 0; k < P_.focused_samples && best_c > 0; ++k) {
      ++st_.evals;
      const double dx = rng_.normal() * sigma, dy = rng_.normal() * sigma;
      const double r = rng_.uni();
      int cand_ai = best_ai;
      if (!t.circle) {
        if (r < p_flip) cand_ai = flip_180_idx(type, best_ai);
        else if (r < p_flip + p_tilt) cand_ai = change_tilt_idx(type, best_ai);
      }
      Pose p;
      if (cand_ai != best_ai) {
        const GrainPose& gp = gc[cand_ai];
        if (!gp.fits_w) continue;
        p = {gp.th, 0.0, 0.0};
        if (!shift_container(gp.base, L, best.x + dx, best.y + dy, p, cand_)) continue;
      } else {
        p = best;
        if (!shift_container(best_g_, L, dx, dy, p, cand_)) continue;
      }
      const double c = L.eval(i, cand_, best_c);
      if (c < best_c) {
        best_c = c;
        best = p;
        best_g_ = cand_;
        best_ai = cand_ai;
      }
    }
    auto scan_discrete_angles = [&]() {
      for (size_t ai = 0; ai < gc.size() && best_c > 0; ++ai) {
        if (static_cast<int>(ai) == best_ai || !gc[ai].fits_w) continue;
        ++st_.evals;
        Pose q{gc[ai].th, 0.0, 0.0};
        if (!shift_container(gc[ai].base, L, best.x, best.y, q, cand_)) continue;
        const double c = L.eval(i, cand_, best_c);
        if (c < best_c) {
          best_c = c;
          best = q;
          best_g_ = cand_;
          best_ai = static_cast<int>(ai);
        }
      }
    };
    if (best_c > 0 && scan) scan_discrete_angles();
    const Pose before_ref = best;
    refine(L, i, best, best_g_, best_c);
    if (best_c > 0 && scan && (best.x != before_ref.x || best.y != before_ref.y)) scan_discrete_angles();
    L.set_pose(i, best, best_g_);
    return;
  }
  for (int k = 0; k < P_.container_samples && best_c > 0; ++k) {
    ++st_.evals;
    Pose p{choose_angle(t), 0, 0};
    transform_shape(t, p, cand_);
    const double w = cand_.box.x1 - cand_.box.x0, h = cand_.box.y1 - cand_.box.y0;
    if (h > inst_.W - 2 * kEdge || w > (L.periodic ? L.strip - kGap : L.strip - 2 * kEdge)) continue;
    const double dx = L.periodic ? rng_.uni() * L.strip - cand_.box.x0
                                 : kEdge + rng_.uni() * (L.strip - 2 * kEdge - w) - cand_.box.x0;
    const double dy = kEdge + rng_.uni() * (inst_.W - 2 * kEdge - h) - cand_.box.y0;
    translate(cand_, dx, dy);
    p.x += dx;
    p.y += dy;
    const double c = L.eval(i, cand_, best_c);
    if (c < best_c) {
      best_c = c;
      best = p;
      best_g_ = cand_;
    }
  }
  const double sigma = 0.25 * t.size;
  for (int k = 0; k < P_.focused_samples && best_c > 0; ++k) {
    ++st_.evals;
    Pose p = best;
    const double dx = rng_.normal() * sigma, dy = rng_.normal() * sigma;
    const double r = rng_.uni();
    bool rotated = true;
    if (own_angles(type)) {
      if (r < 0.35) p.th = choose_angle(t);
      else rotated = false;
    } else if (!t.circle && P_.free_rotation && r < 0.3) p.th += rng_.normal() * 0.05;
    else if (!t.circle && r < 0.35 && !P_.one_way) p.th += kPi;
    else rotated = false;
    if (rotated) {
      p.x += dx;
      p.y += dy;
      if (!fit_container(t, L, p, cand_)) continue;
    } else if (!shift_container(best_g_, L, dx, dy, p, cand_)) {
      continue;
    }
    const double c = L.eval(i, cand_, best_c);
    if (c < best_c) {
      best_c = c;
      best = p;
      best_g_ = cand_;
    }
  }
  refine(L, i, best, best_g_, best_c);
  L.set_pose(i, best, best_g_);
}

// Coordinate descent on (x, y, theta) with adaptive steps.
void Searcher::refine(Layout& L, int i, Pose& p, Placed& g, double& cost) {
  const PieceType& t = inst_.types[L.items[i].type];
  double step[3] = {0.05 * t.size, 0.05 * t.size, can_rotate(t) ? 0.02 : 0.0};
  const double min_step[3] = {P_.refine_min, P_.refine_min, 2e-4};
  for (int it = 0; it < 120 && cost > 0; ++it) {
    ++st_.evals;
    const int d = it % 3;
    if (step[0] < min_step[0] && step[1] < min_step[1] && step[2] < min_step[2]) break;
    if (step[d] < min_step[d]) continue;
    bool improved = false;
    for (double sg : {1.0, -1.0}) {
      Pose q = p;
      if (d == 2) {
        if (P_.grain) continue;
        q.th += sg * step[d];
        if (!fit_container(t, L, q, cand_)) continue;
      } else if (!shift_container(g, L, d == 0 ? sg * step[d] : 0.0, d == 1 ? sg * step[d] : 0.0, q, cand_)) {
        continue;
      }
      const double c = L.eval(i, cand_, cost);
      if (c < cost) {
        cost = c;
        p = q;
        g = cand_;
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
  for (int strike = 0; strike < P_.sep_strikes && !dl_.expired(); ++strike) {
    int no_imp = 0;
    while (no_imp < P_.sep_no_improve && !dl_.expired()) {
      order.clear();
      for (int i = 0; i < static_cast<int>(L.items.size()); ++i)
        if (L.colliding(i)) order.push_back(i);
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
      }
      L.update_weights(P_.w_low, P_.w_high, P_.w_decay);
    }
    L.rebuild(best_items, L.strip);
  }
  return L.n_pairs() == 0;
}

// Removes `old - new` mm of strip, either as a vertical slice or proportionally. In grain mode most slices
// go where the strip is emptiest: the least dense of three random bins of the piece area along x.
void Searcher::squeeze(Layout& L, double new_strip) {
  const double old = L.strip, delta = old - new_strip;
  const bool slice = rng_.uni() < 0.7;
  double xs = rng_.uni() * new_strip;
  if (slice && P_.grain && !L.periodic && rng_.uni() < 0.7) {
    constexpr int kBins = 32;
    double dens[kBins] = {};
    const double bw = new_strip / kBins;
    for (size_t i = 0; i < L.items.size(); ++i) {
      const Box& b = L.geo[i].box;
      if (b.x0 >= new_strip) continue;
      const double per_mm = inst_.types[L.items[i].type].area / std::max(1e-9, b.x1 - b.x0);
      const int k0 = std::clamp(static_cast<int>(b.x0 / bw), 0, kBins - 1);
      const int k1 = std::clamp(static_cast<int>(std::min(b.x1, new_strip) / bw), 0, kBins - 1);
      for (int k = k0; k <= k1; ++k) dens[k] += per_mm * std::max(0.0, std::min(b.x1, (k + 1) * bw) - std::max(b.x0, k * bw));
    }
    size_t pick = rng_.below(kBins);
    for (int k = 0; k < 2; ++k)
      if (const size_t o = rng_.below(kBins); dens[o] < dens[pick]) pick = o;
    xs = (static_cast<double>(pick) + rng_.uni()) * bw;
  }
  std::vector<Item> its = L.items;
  for (size_t i = 0; i < its.size(); ++i) {
    const Box& b = L.geo[i].box;
    const double c = 0.5 * (b.x0 + b.x1);
    double dx = slice ? (c > xs ? -delta : 0.0) : c * (new_strip / old) - c;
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
bool Searcher::shrink_to(Layout& T, double goal, double start_shrink) {
  double step = (start_shrink > 0 ? start_shrink : P_.shrink_init) * T.strip;
  int fails = 0;
  while (T.strip > goal && !dl_.expired()) {
    const double max_step = P_.shrink_init * T.strip, min_step = P_.shrink_min * T.strip;
    step = std::clamp(step, min_step, max_step);
    const double target = std::max({goal, T.strip - step, strip_floor(T)});
    if (target >= T.strip) break;
    const std::vector<Item> saved = T.items;
    const double saved_strip = T.strip;
    squeeze(T, target);
    const auto t_sep = std::chrono::steady_clock::now();
    bool ok = separate(T);
    if (!ok && P_.pool_tries > 0 && step <= min_step) ok = persist(T);
    if (ok && P_.compaction && !T.periodic) {
      compact(T);
      T.strip = std::max(goal, std::min(T.strip, T.max_x() + kEdge));
    }
    if (P_.trace)
      std::fprintf(stderr, "  shrink: strip %.1f -> %.1f %s, now %.1f (%.2fs, %zu items)\n", saved_strip, target,
                   ok ? "ok" : "FAIL", T.strip,
                   std::chrono::duration<double>(std::chrono::steady_clock::now() - t_sep).count(), T.items.size());
    if (ok) {
      step = std::min(max_step, 1.5 * step);
      fails = 0;
      continue;
    }
    T.rebuild(saved, saved_strip);
    step = std::max(0.5 * step, min_step);
    if (step > min_step) continue;
    if (++fails > P_.max_fails) return false;
    if (fails % P_.disrupt_every == 0) disrupt(T);
  }
  return T.strip <= goal && T.n_pairs() == 0;
}

// Escapes a stuck feasible layout: swaps two items (or runs local ruin-and-recreate in one-way mode)
// and re-separates at the same strip length; keeps the old layout if that fails.
void Searcher::disrupt(Layout& T) {
  const std::vector<Item> saved = T.items;
  const double saved_strip = T.strip;
  if (P_.one_way && !T.periodic && T.items.size() >= 6 && rng_.uni() < 0.5) {
    if (ruin_recreate(T)) {
      if (T.n_pairs() == 0 || separate(T)) {
        if (P_.compaction) compact(T);
        T.strip = std::min(saved_strip, T.max_x() + kEdge);
        return;
      }
    }
    T.rebuild(saved, saved_strip);
    return;
  }
  if (swap_large(T) && !separate(T)) T.rebuild(saved, saved_strip);
}

// sparrow's exploration: instead of going back to the last feasible length, stays at the length the
// separation failed at. Keeps the near-feasible layouts the separations ended in and restarts from
// one of the least overlapping (index |N(0,1)| in overlap order) after swapping two large items.
bool Searcher::persist(Layout& T) {
  std::vector<std::pair<double, std::vector<Item>>> pool{{T.total_overlap(), T.items}};
  for (int r = 0; r < P_.pool_tries && !dl_.expired(); ++r) {
    std::sort(pool.begin(), pool.end(), [](const auto& a, const auto& b) { return a.first < b.first; });
    const size_t k = std::min(pool.size() - 1, static_cast<size_t>(std::fabs(rng_.normal())));
    T.rebuild(pool[k].second, T.strip);
    swap_large(T);
    if (separate(T)) return true;
    pool.emplace_back(T.total_overlap(), T.items);
  }
  return false;
}

// Local ruin-and-recreate: lifts 4-6 colliding or rightmost items and re-inserts them with place_lbf.
bool Searcher::ruin_recreate(Layout& T) {
  const size_t n = T.items.size();
  if (T.periodic || n < 6) return false;
  const size_t k = std::min<size_t>(n, 4 + rng_.below(3));
  std::vector<char> drop(n, 0);
  std::vector<int> coll, by_right(n);
  for (size_t i = 0; i < n; ++i) {
    by_right[i] = static_cast<int>(i);
    if (T.colliding(static_cast<int>(i))) coll.push_back(static_cast<int>(i));
  }
  for (size_t j = coll.size(); j > 1; --j) std::swap(coll[j - 1], coll[rng_.below(j)]);
  size_t picked = 0;
  for (int i : coll) {
    if (picked >= k) break;
    drop[i] = 1;
    ++picked;
  }
  if (picked < k) {
    std::sort(by_right.begin(), by_right.end(), [&](int a, int b) { return T.geo[a].box.x1 > T.geo[b].box.x1; });
    const size_t window = std::min(n, std::max<size_t>(2 * k + 4, n / 3));
    std::vector<int> cand;
    cand.reserve(window);
    for (size_t r = 0; r < window; ++r)
      if (!drop[by_right[r]]) cand.push_back(by_right[r]);
    const size_t must = std::min<size_t>(cand.size(), std::min<size_t>(2, k - picked));
    for (size_t r = 0; r < must; ++r) {
      drop[cand[r]] = 1;
      ++picked;
    }
    for (size_t j = cand.size(); j > must + 1; --j)
      std::swap(cand[j - 1], cand[must + rng_.below(j - must)]);
    for (size_t r = must; r < cand.size() && picked < k; ++r) {
      drop[cand[r]] = 1;
      ++picked;
    }
  }
  std::vector<Item> kept;
  std::vector<int> lifted;
  kept.reserve(n - picked);
  lifted.reserve(picked);
  for (size_t i = 0; i < n; ++i) {
    if (drop[i]) lifted.push_back(T.items[i].type);
    else kept.push_back(T.items[i]);
  }
  const double orig_strip = T.strip, wide = std::max(2.0 * orig_strip, orig_strip + 1000.0);
  // Re-insertion is cheap next to the separation that follows: keep the shortest of a few random orders.
  constexpr int rounds = 4;
  std::vector<Item> best_items;
  double used = kInf;
  for (int r = 0; r < rounds && used > orig_strip; ++r) {
    for (size_t j = lifted.size(); j > 1; --j) std::swap(lifted[j - 1], lifted[rng_.below(j)]);
    T.rebuild(kept, wide);
    double front = T.max_x();
    for (int t : lifted) place_lbf(T, t, front);
    if (const double u = T.max_x() + kEdge; u < used) {
      used = u;
      best_items = T.items;
    }
  }
  if (rounds > 1) T.rebuild(best_items, wide);
  if (used > orig_strip) {
    T.strip = used;
    squeeze(T, orig_strip);
  } else {
    T.strip = orig_strip;
  }
  return true;
}

// Swaps the poses of two items (rebuilds T); false if no swap fits.
// In grain mode, swaps by bounding-box center, prioritizes colliding items, and pairs comparable sizes.
bool Searcher::swap_large(Layout& T) {
  if (T.items.size() < 2) return false;
  std::vector<int> idx(T.items.size());
  for (size_t i = 0; i < idx.size(); ++i) idx[i] = static_cast<int>(i);
  std::sort(idx.begin(), idx.end(), [&](int a, int b) {
    return inst_.types[T.items[a].type].area > inst_.types[T.items[b].type].area;
  });
  if (P_.grain) {
    std::vector<int> coll;
    for (size_t i = 0; i < T.items.size(); ++i)
      if (T.colliding(static_cast<int>(i))) coll.push_back(static_cast<int>(i));
    const size_t pool = std::min(idx.size(), std::max<size_t>(2, idx.size() / 3));
    for (int tries = 0; tries < 30; ++tries) {
      const int i = (!coll.empty() && tries < 22) ? coll[rng_.below(coll.size())] : idx[rng_.below(pool)];
      const int j = (!coll.empty() && tries < 22) ? idx[rng_.below(idx.size())] : idx[rng_.below(pool)];
      if (i == j) continue;
      if (T.items[i].type == T.items[j].type &&
          std::fabs(std::remainder(T.items[i].pose.th - T.items[j].pose.th, 2.0 * kPi)) < 1e-6)
        continue;
      const double ai = inst_.types[T.items[i].type].area, aj = inst_.types[T.items[j].type].area;
      // napped fabric has no 180 degree turn to fall back on: let less similar sizes trade places too
      const double ratio = P_.one_way ? 4.0 : 2.2;
      if (tries < 20 && (aj * ratio < ai || aj > ratio * ai)) continue;
      const Box& bi = T.geo[i].box;
      const Box& bj = T.geo[j].box;
      const double dx = 0.5 * (bj.x0 + bj.x1) - 0.5 * (bi.x0 + bi.x1);
      const double dy = 0.5 * (bj.y0 + bj.y1) - 0.5 * (bi.y0 + bi.y1);
      std::vector<Item> its = T.items;
      its[i].pose.x += dx;
      its[i].pose.y += dy;
      its[j].pose.x -= dx;
      its[j].pose.y -= dy;
      if (!fit_container(inst_.types[its[i].type], T, its[i].pose, cand_) ||
          !fit_container(inst_.types[its[j].type], T, its[j].pose, cand_))
        continue;
      T.rebuild(its, T.strip);
      return true;
    }
    return false;
  }
  const size_t pool = std::max<size_t>(2, idx.size() / 4);
  for (int tries = 0; tries < 20; ++tries) {
    const int i = idx[rng_.below(std::min(pool, idx.size()))], j = idx[rng_.below(std::min(pool, idx.size()))];
    if (T.items[i].type == T.items[j].type) continue;
    std::vector<Item> its = T.items;
    std::swap(its[i].pose, its[j].pose);
    if (!fit_container(inst_.types[its[i].type], T, its[i].pose, cand_) ||
        !fit_container(inst_.types[its[j].type], T, its[j].pose, cand_))
      continue;
    T.rebuild(its, T.strip);
    return true;
  }
  return false;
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

// Strip packing of exactly n_sets sets: minimise the used length (no upper bound on the sheet).
void Searcher::minimize_strip(Layout& L, int n_sets) { minimize_pool(L, one_set_by_area(inst_, n_sets)); }

void Searcher::minimize_pool(Layout& L, std::vector<int> pool) {
  if (P_.order_mode == 0) {
    std::stable_sort(pool.begin(), pool.end(), [&](int a, int b) { return inst_.types[a].area > inst_.types[b].area; });
  } else if (P_.order_mode >= 4) {
    std::vector<std::pair<double, int>> keyed;
    keyed.reserve(pool.size());
    for (int t : pool) keyed.push_back({inst_.types[t].area * (1.0 + 0.35 * (2.0 * rng_.uni() - 1.0)), t});
    std::stable_sort(keyed.begin(), keyed.end(), [](const auto& a, const auto& b) { return a.first > b.first; });
    for (size_t i = 0; i < pool.size(); ++i) pool[i] = keyed[i].second;
  } else {
    const size_t nt = inst_.types.size();
    std::vector<double> key(nt, 0.0);
    Placed g;
    for (size_t ti = 0; ti < nt; ++ti) {
      const PieceType& t = inst_.types[ti];
      double w0 = 0.0, h0 = 0.0;
      if (P_.grain && !grain_cache_.empty()) {
        w0 = grain_cache_[ti][0].w;
        h0 = grain_cache_[ti][0].h;
      } else {
        transform_shape(t, {t.circle ? 0.0 : -t.theta0, 0.0, 0.0}, g);
        w0 = g.box.x1 - g.box.x0;
        h0 = g.box.y1 - g.box.y0;
      }
      if (P_.order_mode == 1) {
        key[ti] = h0;
      } else if (P_.order_mode == 2) {
        key[ti] = w0;
      } else {
        const double box_a = w0 * h0;
        const double fill0 = box_a > 0.0 ? t.area / box_a : 1.0;
        key[ti] = t.perim / std::max(0.25, fill0);
      }
    }
    std::stable_sort(pool.begin(), pool.end(), [&](int a, int b) {
      if (std::fabs(key[a] - key[b]) > 1e-9) return key[a] > key[b];
      return inst_.types[a].area > inst_.types[b].area;
    });
  }
  L.rebuild({}, 2 * inst_.L);
  double front = 0;
  for (int t : pool) place_lbf(L, t, front);
  L.strip = front + kEdge;
  if (P_.compaction) {
    compact(L);
    L.strip = L.max_x() + kEdge;
  }
  continue_strip(L);
}

void Searcher::continue_strip(Layout& L, double start_shrink) {
  double s = start_shrink > 0 ? start_shrink : P_.shrink_init;
  while (!dl_.expired() && L.strip > strip_floor(L) + 1e-6) {
    shrink_to(L, 0.0, s);
    // After failing max_fails times at shrink_min, perturb and resume near shrink_min
    // instead of wasting 4 doomed large-step separations from shrink_init.
    if (!dl_.expired()) {
      disrupt(L);
      s = std::min(P_.shrink_init, 2.0 * P_.shrink_min);
    }
  }
}
