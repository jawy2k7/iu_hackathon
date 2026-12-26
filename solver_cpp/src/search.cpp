#include "search.hpp"
#include "nen_xoay.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <functional>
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

}  // namespace

double Searcher::strip_floor(const Layout& T) const {
  double fl = pin_floor_;
  if (!T.periodic) return fl;
  double w = 0;
  for (const Placed& g : T.geo) w = std::max(w, g.box.x1 - g.box.x0);
  return std::max(fl, w + kGap);
}

void Searcher::set_pinned(size_t n_locked, double pin_floor) {
  pinned_ = n_locked > 0;
  n_pinned_ = n_locked;
  pin_floor_ = pin_floor;
  fixed_.assign(n_locked, 1);
}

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

// Mostly axis-aligned (long side along the sheet), sometimes any feasible rotation.
double Searcher::choose_angle(const PieceType& t) {
  if (t.circle) return 0;
  const bool any_axis = t.fit_axis[0] || t.fit_axis[1] || t.fit_axis[2] || t.fit_axis[3];
  if (any_axis && (rng_.uni() < 0.85 || !P_.free_rotation)) {
    const double* weight = t.rot_w;  // long side along the sheet preferred by default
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
      if (u < weight[k]) return k * kPi / 2;
      u -= weight[k];
    }
    return last_k * kPi / 2;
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

// Left-bottom fill by sampling: best collision-free pose by (right edge, then low y), then slide.
void Searcher::place_lbf(Layout& L, int type, double& front) {
  const PieceType& t = inst_.types[type];
  double best_obj = kInf;
  Pose best;
  for (int k = 0; k < P_.lbf_samples; ++k) {
    const double th = choose_angle(t);
    const double q = th * (2.0 / kPi);
    const double rq = std::round(q);
    if (std::fabs(q - rq) < 1e-12) {
      const int rot = static_cast<int>(rq) & 3;
      const Box& ab = t.axis[rot].box;
      const double w = ab.x1 - ab.x0, h = ab.y1 - ab.y0;
      if (h > inst_.W - 2 * kEdge) continue;
      const double hi = front + kGap;
      const double lo = rng_.uni() < 0.5 ? 0.0 : std::max(0.0, front - 3 * w);
      const double x0 = kEdge + lo + rng_.uni() * (hi - lo);
      const double y0 = kEdge + rng_.uni() * (inst_.W - 2 * kEdge - h);
      const double dx = x0 - ab.x0, dy = y0 - ab.y0;
      const double obj = ab.x1 + dx + 0.01 * y0;
      if (obj >= best_obj) continue;
      transform_axis(t, rot, dx, dy, cand_);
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

void Searcher::slide(Layout& L, int self, const PieceType& t, Pose& p, Placed& g, double& obj) {
  static const double dirs[6][3] = {{-1, 0, 0}, {0, -1, 0}, {-1, -1, 0}, {-1, 1, 0}, {0, 0, 1}, {0, 0, -1}};
  double step = std::max(0.5, 0.25 * t.size), astep = (t.circle || !P_.free_rotation) ? 0.0 : 0.05;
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

// Tìm chỗ cho mảnh i bằng các đường quét: đường ngang/dọc ngẫu nhiên, rồi đường đi qua vị trí tốt nhất đang có.
bool Searcher::scan_move(Layout& L, int i, Pose& best, double& best_c) {
  const PieceType& t = inst_.types[L.items[i].type];
  if (P_.scan_lines <= 0 || win_x0_ > 0.0 || !best_g_.tmpl || !best_g_.tmpl->nfp) return false;
  double at[8];
  for (int k = 0; k < P_.scan_lines && best_c > 0; ++k) {
    const double th = choose_angle(t);
    const int rot = static_cast<int>(std::round(th * (2.0 / kPi))) & 3;
    const AxisTemplate& tm = t.axis[rot];
    const Box& b = tm.box;
    const double x0 = L.periodic ? -b.x0 : kEdge - b.x0, x1 = L.periodic ? L.strip - b.x0 - 1e-9 : L.strip - kEdge - b.x1;
    const double y0 = kEdge - b.y0, y1 = inst_.W - kEdge - b.y1;
    if (x1 < x0 || y1 < y0) continue;
    const int axis = k % 3 == 1 ? 1 : 0;
    const bool local = k >= (2 * P_.scan_lines + 2) / 3;  // một phần ba cuối: đi qua vị trí tốt nhất
    const int ax = local ? k & 1 : axis;
    const double fixed = ax == 0 ? (local ? std::clamp(best.y, y0, y1) : y0 + rng_.uni() * (y1 - y0))
                                 : (local ? std::clamp(best.x, x0, x1) : x0 + rng_.uni() * (x1 - x0));
    const int got = L.line_minima(i, tm, ax, fixed, ax == 0 ? x0 : y0, ax == 0 ? x1 : y1, at, P_.scan_top);
    for (int m = 0; m < got && best_c > 0; ++m) {
      ++st_.evals;
      Pose p{th, ax == 0 ? at[m] : fixed, ax == 0 ? fixed : at[m]};
      transform_axis(t, rot, p.x, p.y, cand_);
      const double c = L.eval(i, cand_, best_c);
      if (c < best_c) {
        best_c = c;
        best = p;
        best_g_ = cand_;
      }
    }
  }
  return true;
}

void Searcher::move_item(Layout& L, int i) {
  const PieceType& t = inst_.types[L.items[i].type];
  Pose best = L.items[i].pose;
  best_g_ = L.geo[i];
  double best_c = L.current_cost(i);
  ++st_.moves;
  const bool scanned = scan_move(L, i, best, best_c);
  const int n_box = scanned ? 0 : P_.container_samples, n_near = scanned ? P_.scan_focused : P_.focused_samples;
  for (int k = 0; k < n_box && best_c > 0; ++k) {
    ++st_.evals;
    const double th = choose_angle(t);
    const double q = th * (2.0 / kPi);
    const double rq = std::round(q);
    Pose p{th, 0, 0};
    if (std::fabs(q - rq) < 1e-12) {
      const int rot = static_cast<int>(rq) & 3;
      const Box& ab = t.axis[rot].box;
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
      transform_axis(t, rot, dx, dy, cand_);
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
  const int half_f = n_near / 2;
  for (int k = 0; k < n_near && best_c > 0; ++k) {
    ++st_.evals;
    const double sigma = (k < half_f ? 0.25 : 0.04) * t.size;
    Pose p = best;
    const double dx = rng_.normal() * sigma, dy = rng_.normal() * sigma;
    const double r = rng_.uni();
    bool rotated = true;
    if (!t.circle && P_.free_rotation && r < 0.3) p.th += rng_.normal() * 0.05;
    else if (!t.circle && P_.nen == 3 && r < 0.2) {  // nghiêng nhẹ, vẫn trong giới hạn canh sợi
      const double cap = P_.nen_cap_deg < 45.0 ? std::max(0.0, P_.nen_cap_deg - 0.01) * kPi / 180.0 : kPi / 4;
      const double dev = signed_axis_offset(p.th + t.theta0);
      p.th += std::clamp(dev + rng_.normal() * 0.03, -cap, cap) - dev;
    }
    else if (!t.circle && t.rots != 1 && r < 0.35) p.th += kPi;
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

// Coordinate descent on (x, y[, theta]) with adaptive steps.
void Searcher::refine(Layout& L, int i, Pose& p, Placed& g, double& cost) {
  const PieceType& t = inst_.types[L.items[i].type];
  const bool use_rot = !t.circle && P_.free_rotation;
  const int ndims = use_rot ? 3 : 2;
  double step[3] = {P_.refine_init * t.size, P_.refine_init * t.size, use_rot ? 0.02 : 0.0};
  const double min_step[3] = {P_.refine_min, P_.refine_min, 2e-4};
  const int max_it = use_rot ? 120 : 80;
  // Còn chồng sâu hơn vài mm thì bước nhỏ không đưa về 0 được, và mảnh này sẽ còn được dời lại: dừng ở bước refine_coarse.
  const double deep = P_.refine_coarse > 0 && !use_rot && L.rooted() ? L.shallow_cost(i, 2.0 * P_.refine_coarse) : kInf;
  // Chỉ dời: chỉ các mảnh quanh đây mới có thể chạm, gom chúng một lần (gom lại khi đi quá xa) rồi tính theo lô.
  Vec mid{g.ox, g.oy};
  double reach = 3.0 * step[0];
  bool near = !use_rot && g.tmpl && !g.circle && cost > 0 && L.focus(i, *g.tmpl, g.box, mid.x, mid.y, reach);
  for (int it = 0; it < max_it && cost > 0; ++it) {
    const int d = it % ndims;
    if (cost > deep && step[0] < P_.refine_coarse && step[1] < P_.refine_coarse) break;
    if (step[0] < min_step[0] && step[1] < min_step[1] && (!use_rot || step[2] < min_step[2])) break;
    if (step[d] < min_step[d]) continue;
    ++st_.evals;
    bool improved = false;
    for (double sg : {1.0, -1.0}) {
      if (near) {
        double dx = d == 0 ? sg * step[d] : 0.0, dy = d == 1 ? sg * step[d] : 0.0;
        if (!clamp_shift(g.box, L, inst_.W, dx, dy)) continue;
        const double x = g.ox + dx, y = g.oy + dy;
        if (std::fabs(x - mid.x) > reach || std::fabs(y - mid.y) > reach) {
          mid = {g.ox, g.oy};
          reach = std::max({std::fabs(dx), std::fabs(dy), 2.0 * step[0], 2.0 * step[1]}) + 1e-6;
          near = L.focus(i, *g.tmpl, g.box, mid.x, mid.y, reach);
        }
        if (near) {
          const double c = L.focus_eval(x, y, cost);
          if (c >= cost) continue;
          cost = c;
          p.x += dx;
          p.y += dy;
          g.box = {g.box.x0 + dx, g.box.y0 + dy, g.box.x1 + dx, g.box.y1 + dy};
          g.ox = x;
          g.oy = y;
          improved = true;
          break;
        }
      }
      Pose q = p;
      if (d == 2) {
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
    step[d] *= improved ? P_.refine_grow : P_.refine_cut;
  }
}

bool Searcher::separate(Layout& L) {
  if (L.n_pairs() == 0) return true;
  ++st_.seps;
  L.reset_weights();
  std::vector<Item> best_items = L.items;
  double best_ov = L.total_overlap();
  std::vector<int> order;
  double tried_ov = -1;  // bố cục đã thử gỡ chồng bằng QP
  auto repair = [&]() {  // thử gỡ chồng bố cục tốt nhất hiện có; thành công thì L ngắn hơn nen_limit_
    if (nen_limit_ <= 0 || best_ov == tried_ov) return false;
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

// Co bằng cách khác: nhấc các mảnh thò quá chiều dài mới, đặt lại (to trước) vào chỗ chồng ít nhất trên toàn bản vẽ,
// thay cho đẩy cả nửa bên phải. Ý của nhánh gop-tat-ca. Trả về false nếu quá nhiều mảnh thò ra.
bool Searcher::refill_tail(Layout& L, double new_strip) {
  std::vector<Item> base;
  std::vector<int> out;
  for (size_t i = 0; i < L.items.size(); ++i) {
    if (L.geo[i].box.x1 > new_strip - kEdge) out.push_back(L.items[i].type);
    else base.push_back(L.items[i]);
  }
  if (out.empty() || out.size() > 8) return false;
  std::sort(out.begin(), out.end(), [&](int a, int b) { return inst_.types[a].area > inst_.types[b].area; });
  Layout R(inst_, new_strip);
  R.rebuild(base, new_strip);
  for (int type : out) {
    const PieceType& t = inst_.types[type];
    double best_c = kInf;
    Pose best_p{0, 0, 0};
    Placed best_g;
    for (int s = 0; s < P_.don_samples && best_c > 0; ++s) {
      Pose p{choose_angle(t), 0, 0};
      transform_shape(t, p, cand_);
      const double w = cand_.box.x1 - cand_.box.x0, h = cand_.box.y1 - cand_.box.y0;
      if (h > inst_.W - 2 * kEdge || w > new_strip - 2 * kEdge) continue;
      const double dx = kEdge + rng_.uni() * (new_strip - 2 * kEdge - w) - cand_.box.x0;
      const double dy = kEdge + rng_.uni() * (inst_.W - 2 * kEdge - h) - cand_.box.y0;
      translate(cand_, dx, dy);
      p.x += dx;
      p.y += dy;
      const double c = R.eval(-1, cand_, best_c);
      if (c < best_c) {
        best_c = c;
        best_p = p;
        best_g = cand_;
      }
    }
    if (best_c == kInf) return false;
    R.add(type, best_p, best_g);
  }
  L.rebuild(R.items, new_strip);
  return true;
}

// Removes `old - new` mm of strip, either as a vertical slice biased toward sparse columns or proportionally.
void Searcher::squeeze(Layout& L, double new_strip) {
  if (P_.don > 0 && !L.periodic && fixed_.empty() && rng_.uni() < P_.don && refill_tail(L, new_strip)) return;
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
    double hole[3];
    if ((P_.void_ops & 8) && rng_.uni() < 0.5 && find_void(L, hole)) xs = hole[0];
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

// Nén cả khối bằng dịch + xoay nhẹ; không làm gì khi cờ tắt hoặc đang có mảnh bị khóa.
// limit > 0: T là lần co thất bại còn chồng nhẹ, gỡ chồng rồi nhận nếu ngắn hơn limit.
bool Searcher::nen(Layout& T, Deadline dl, double limit, int max_it) {
  if (P_.nen == 0 || (!fixed_.empty() && !window_ && !pinned_)) return false;
  const std::vector<char>* fix = (window_ || pinned_) ? &fixed_ : nullptr;
  NenParams np;
  np.cap_deg = P_.nen_cap_deg;
  np.rotate = np.rotate && P_.nen_cap_deg > 0.0;  // hướng khóa cứng: khỏi tính biến xoay
  np.limit = limit;
  np.min_strip = pin_floor_;
  if (max_it > 0) np.max_it = max_it;
  if (in_anneal_) np.tr = P_.luyen_tr, np.sweeps = P_.luyen_quet;
  if (limit <= 0) return nen_xoay(T, np, dl, fix);
  if (T.n_pairs() > P_.nen_pairs) return false;
  ++st_.nen_try;
  static const bool vet = std::getenv("GLS_QP") != nullptr;
  const int np0 = T.n_pairs();
  const double ov0 = T.total_overlap(), len0 = T.strip;
  const auto t0 = std::chrono::steady_clock::now();
  const bool ok = nen_xoay(T, np, dl, fix);
  if (vet) std::fprintf(stderr, "QP %d %.5f %.2f %.2f %d %.4f %.2f\n", np0, ov0, len0, limit, ok, std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count(), T.strip);
  st_.nen_ok += ok;
  return ok;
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
    nen_limit_ = P_.nen >= 2 && (fixed_.empty() || pinned_) && goal <= 0 ? saved_strip - 0.02 : 0.0;
    bool ok = separate(T);
    if (!ok && P_.pool_tries > 0 && step <= min_step) ok = persist(T);
    nen_limit_ = 0;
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
    if (++fails > P_.max_fails) return false;
    if (fails % P_.disrupt_every == 0) disrupt(T);
  }
  return T.strip <= goal && T.n_pairs() == 0;
}

double Searcher::shrink_window(Layout& T, const std::vector<char>& fix, double step, double min_step, int max_fails) {
  double gained = 0;
  int fails = 0;
  const double max_step = 2.0 * step;
  fixed_.assign(fix.begin(), fix.end());
  window_ = true;
  Placed g;
  auto blocked = [&](double d) {  // mảnh trái và mảnh phải sẽ chạm nhau nếu dồn thêm d
    for (size_t r = 0; r < fix.size(); ++r) {
      if (fix[r] != 2) continue;
      translated(T.geo[r], -d, 0.0, g);
      for (size_t l = 0; l < fix.size(); ++l)
        if (fix[l] == 1 && conflict(T.geo[l], g, kGap)) return true;
    }
    return false;
  };
  while (!dl_.expired() && fails < max_fails) {
    const std::vector<Item> saved = T.items;
    const double strip = T.strip;
    if (blocked(step)) {
      if (step <= min_step) break;
      step = std::max(0.5 * step, min_step);
      continue;
    }
    double lo = kEdge, hi = strip;  // cắt ở x ngẫu nhiên: mảnh trong đoạn bên phải vết cắt cũng dồn sang trái
    double xs = lo + rng_.uni() * (hi - lo), hole[3];
    if ((P_.void_ops & 8) && rng_.uni() < 0.5 && find_void(T, hole)) xs = hole[0];
    std::vector<Item> its = saved;
    for (size_t i = 0; i < its.size(); ++i) {
      const Box& b = T.geo[i].box;
      if (fix[i] == 2) {
        its[i].pose.x -= step;
      } else if (fix[i] == 0) {
        double dx = 0.5 * (b.x0 + b.x1) > xs ? -step : 0.0;
        if (b.x1 + dx > strip - step - kEdge) dx = strip - step - kEdge - b.x1;
        if (b.x0 + dx < kEdge) dx = kEdge - b.x0;
        its[i].pose.x += dx;
      }
    }
    T.rebuild(its, strip - step);
    nen_limit_ = P_.nen >= 2 ? strip - 0.02 : 0.0;
    bool ok = separate(T);
    if (!ok && step <= min_step && P_.pool_tries > 0) ok = persist(T);
    nen_limit_ = 0;
    if (ok) {
      if (P_.nen >= 3) nen(T, dl_);  // rút tiếp phần còn hở trong đoạn
      gained += strip - T.strip;
      step = std::min(max_step, 1.5 * step);
      fails = 0;
      continue;
    }
    T.rebuild(saved, strip);
    if (step <= min_step) ++fails;
    step = std::max(0.5 * step, min_step);
  }
  fixed_.clear();
  window_ = false;
  return gained;
}

// Escapes a stuck feasible layout: swaps two large items (or perturbs a hotspot) and re-separates;
// keeps the old layout if that fails.
void Searcher::disrupt(Layout& T) {
  const std::vector<Item> saved = T.items;
  const bool moved = void_move(T) || swap_large(T) || disrupt_hotspot(T);
  if (moved && !separate(T)) T.rebuild(saved, T.strip);
}

// Localized Ruin-and-Recreate (LNS) inside a vertical band: escapes macro-topology traps that
// single-pair swaps cannot break, while preserving strict grainline angles via choose_angle().
bool Searcher::ruin_band(Layout& T) {
  if ((!fixed_.empty() && !pinned_) || T.items.size() < 12) return false;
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
  R.rebuild(base, T.strip);
  for (int type : rm_types) {
    const PieceType& t = inst_.types[type];
    double best_c = kInf;
    Pose best_p{choose_angle(t), 0, 0};
    Placed best_g;
    for (int s = 0; s < 10 && best_c > 0; ++s) {
      Pose p{choose_angle(t), 0, 0};
      transform_shape(t, p, cand_);
      const double w = cand_.box.x1 - cand_.box.x0, h = cand_.box.y1 - cand_.box.y0;
      if (h > inst_.W - 2 * kEdge || w > (R.periodic ? R.strip - kGap : R.strip - 2 * kEdge)) continue;
      double x0 = xc + (rng_.uni() * 2.0 - 1.0) * (1.25 * hw) - 0.5 * w;
      if (R.periodic) {
        x0 -= R.strip * std::floor(x0 / R.strip);
      } else {
        x0 = std::clamp(x0, kEdge, R.strip - kEdge - w);
      }
      const double y0 = kEdge + rng_.uni() * (inst_.W - 2 * kEdge - h);
      const double dx = x0 - cand_.box.x0, dy = y0 - cand_.box.y0;
      translate(cand_, dx, dy);
      p.x += dx;
      p.y += dy;
      const double c = R.eval(-1, cand_, best_c);
      if (c < best_c) {
        best_c = c;
        best_p = p;
        best_g = cand_;
      }
    }
    if (best_c == kInf) {
      transform_shape(t, best_p, best_g);
      if (!fit_container(t, R, best_p, best_g)) return false;
    }
    R.add(type, best_p, best_g);
  }
  T.rebuild(R.items, T.strip);
  return true;
}

// Hốc trống lớn: gieo điểm ngẫu nhiên, giữ các điểm xa mảnh nhất rồi leo dốc; chọn ngẫu nhiên, thiên về hốc to.
// out = tâm x, y và bán kính đường tròn trống.
bool Searcher::find_void(const Layout& T, double out[3]) {
  auto gap = [&](Vec c, double enough) {  // khoảng cách tới mảnh hoặc mép gần nhất; dừng sớm khi không hơn `enough`
    double d = std::min(c.y, inst_.W - c.y);
    if (!T.periodic) d = std::min({d, c.x, T.strip - c.x});
    for (size_t i = 0; i < T.geo.size() && d > enough; ++i) {
      const Placed& g = T.geo[i];
      for (int side = T.periodic ? -1 : 0; side <= (T.periodic ? 1 : 0); ++side) {
        const Vec q{c.x - side * T.strip, c.y};
        if (q.x < g.box.x0 - d || q.x > g.box.x1 + d || q.y < g.box.y0 - d || q.y > g.box.y1 + d) continue;
        if (g.circle) {
          d = std::min(d, norm(q - Vec{0.5 * (g.box.x0 + g.box.x1), 0.5 * (g.box.y0 + g.box.y1)}) - g.r);
          continue;
        }
        const Poly& pts = g.tmpl ? g.tmpl->pts : g.pts;
        const Vec v = g.tmpl ? q - Vec{g.ox, g.oy} : q;
        if (point_in_poly(v, pts)) return -1.0;
        double d2 = d * d;
        for (size_t a = 0, b = pts.size() - 1; a < pts.size(); b = a++) d2 = std::min(d2, point_seg_dist2(v, pts[b], pts[a]));
        d = std::sqrt(d2);
      }
    }
    return d;
  };
  constexpr size_t kKeep = 10;
  std::vector<std::array<double, 3>> top;  // bán kính, x, y
  for (int k = 0; k < 250; ++k) {
    const Vec c{rng_.uni() * T.strip, rng_.uni() * inst_.W};
    const double d = gap(c, top.size() < kKeep ? 0.0 : top.back()[0]);
    if (d <= 0 || (top.size() >= kKeep && d <= top.back()[0])) continue;
    if (top.size() >= kKeep) top.pop_back();
    top.push_back({d, c.x, c.y});
    std::sort(top.begin(), top.end(), std::greater<>());
  }
  if (top.empty()) return false;
  for (auto& [r, x, y] : top)
    for (double step = r; step > 0.1 * r;) {
      const Vec c{x + step * rng_.normal(), y + step * rng_.normal()};
      const double d = gap(c, r);
      if (d > r) r = d, x = c.x, y = c.y;
      else step *= 0.8;
    }
  std::sort(top.begin(), top.end(), std::greater<>());
  const auto& [r, x, y] = top[std::min(top.size() - 1, static_cast<size_t>(1.5 * std::fabs(rng_.normal())))];
  out[0] = T.periodic ? x - T.strip * std::floor(x / T.strip) : x;
  out[1] = y;
  out[2] = r;
  return true;
}

// Thoát kẹt quanh một hốc lớn (không đụng mảnh khóa, giữ nguyên thứ tự mảnh): xem SearchParams::void_ops.
bool Searcher::void_move(Layout& T) {
  int ops[3], n_ops = 0;
  for (int b : {1, 2, 4})
    if (P_.void_ops & b) ops[n_ops++] = b;
  double hole[3];
  if (!n_ops || !find_void(T, hole)) return false;
  const int op = ops[rng_.below(n_ops)];
  const Vec c{hole[0], hole[1]};
  std::vector<std::pair<double, int>> near;  // mảnh được dời, gần hốc trước (theo hộp bao, rồi tâm hộp)
  for (int i = 0; i < static_cast<int>(T.items.size()); ++i) {
    if (is_fixed(i)) continue;
    const Box& b = T.geo[i].box;
    double dx = c.x - 0.5 * (b.x0 + b.x1);
    if (T.periodic) dx -= T.strip * std::round(dx / T.strip);
    const double dy = c.y - 0.5 * (b.y0 + b.y1);
    const double ex = std::max(0.0, std::fabs(dx) - 0.5 * (b.x1 - b.x0)), ey = std::max(0.0, std::fabs(dy) - 0.5 * (b.y1 - b.y0));
    near.push_back({std::hypot(ex, ey) + 0.05 * std::hypot(dx, dy), i});
  }
  if (near.size() < 4) return false;
  std::sort(near.begin(), near.end());
  if (near[0].first > 3 * hole[2]) return false;  // hốc nằm giữa các mảnh khóa
  std::vector<Item> its = T.items;
  // Đặt mảnh i vào chỗ ít chồng nhất trong các vị trí có tâm hộp rơi vào `in`; R là bản vẽ để tính chồng.
  auto put = [&](Layout& R, int self, int i, const Box& in, int tries) {
    const PieceType& t = inst_.types[its[i].type];
    double best_c = kInf;
    for (int k = 0; k < tries && best_c > 0; ++k) {
      Pose p{choose_angle(t), 0, 0};
      transform_shape(t, p, cand_);
      p.x = in.x0 + rng_.uni() * (in.x1 - in.x0) - 0.5 * (cand_.box.x0 + cand_.box.x1);
      p.y = in.y0 + rng_.uni() * (in.y1 - in.y0) - 0.5 * (cand_.box.y0 + cand_.box.y1);
      if (!fit_container(t, R, p, cand_)) continue;
      ++st_.evals;
      const double o = R.eval(self, cand_, best_c);
      if (o < best_c) best_c = o, its[i].pose = p, best_g_ = cand_;
    }
    return best_c < kInf;
  };
  if (op == 1) {
    std::vector<int> rm;
    Box in{c.x, c.y, c.x, c.y};
    const size_t want = std::min(near.size() - 1, 3 + rng_.below(5));
    for (size_t k = 0; k < want; ++k) {
      const int i = near[k].second;
      const Box& b = T.geo[i].box;
      rm.push_back(i);
      const double cx = 0.5 * (b.x0 + b.x1), cy = 0.5 * (b.y0 + b.y1);
      in = {std::min(in.x0, cx), std::min(in.y0, cy), std::max(in.x1, cx), std::max(in.y1, cy)};
    }
    std::sort(rm.begin(), rm.end(), [&](int a, int b) { return inst_.types[its[a].type].area > inst_.types[its[b].type].area; });
    for (size_t k = 0; k + 1 < rm.size(); ++k)
      if (rng_.uni() < 0.25) std::swap(rm[k], rm[k + 1]);
    std::vector<Item> base;
    for (int i = 0; i < static_cast<int>(its.size()); ++i)
      if (std::find(rm.begin(), rm.end(), i) == rm.end()) base.push_back(its[i]);
    Layout R(inst_, T.strip);
    R.periodic = T.periodic;
    R.rebuild(base, T.strip);
    in = inflate(in, hole[2]);
    for (int i : rm) {
      if (!put(R, -1, i, in, 60)) return false;
      R.add(its[i].type, its[i].pose, best_g_);
    }
  } else if (op == 2) {
    int pick = -1;
    double score = -1;
    for (int k = 0; k < 8; ++k) {  // mảnh ở xa, bề hẹp vừa tầm hốc, ưu tiên mảnh đang chồng
      const auto& [d, i] = near[near.size() / 4 + rng_.below(near.size() - near.size() / 4)];
      const Box& b = T.geo[i].box;
      const double thin = std::min(b.x1 - b.x0, b.y1 - b.y0);
      if (thin > 6 * hole[2]) continue;
      const double s = inst_.types[its[i].type].area * (T.colliding(i) ? 3.0 : 1.0);
      if (s > score) score = s, pick = i;
    }
    if (pick < 0 || !put(T, pick, pick, inflate(Box{c.x, c.y, c.x, c.y}, hole[2]), 40)) return false;
  } else {
    int a = -1, b = -1;
    for (int k = 0; k < 30 && b < 0; ++k) {
      a = near[rng_.below(std::min<size_t>(5, near.size()))].second;
      const int j = near[rng_.below(near.size())].second;
      const double q = inst_.types[its[j].type].area / inst_.types[its[a].type].area;
      if (q > 1.02 && q < 2.0) b = j;
    }
    if (b < 0) return false;
    auto mid = [&](int i) {
      const Box& x = T.geo[i].box;
      return Vec{0.5 * (x.x0 + x.x1), 0.5 * (x.y0 + x.y1)};
    };
    const Vec ca = mid(a), cb = mid(b);
    // mảnh lớn hơn lệch về phía hốc
    if (!put(T, b, b, Box{std::min(ca.x, c.x), std::min(ca.y, c.y), std::max(ca.x, c.x), std::max(ca.y, c.y)}, 20) ||
        !put(T, a, a, inflate(Box{cb.x, cb.y, cb.x, cb.y}, 10.0), 10))
      return false;
  }
  T.rebuild(its, T.strip);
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
    if (r % 2 == 1) moved = void_move(T);
    if (!moved && P_.ruin_lns && (r % 3 == 2)) moved = ruin_band(T);
    if (!moved) {
      moved = (r % 3 == 2 || (P_.void_ops & 16)) ? (disrupt_hotspot(T) || swap_large(T)) : (swap_large(T) || disrupt_hotspot(T));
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
    if (P_.free_rotation) {
      std::swap(its[i].pose, its[j].pose);
    } else {
      // Swap (x, y) AND cardinal 90-deg orientation (snapping any slanted composite angle to nearest 90 deg):
      // preserves 100% strict grainline compliance (bad8 = 0) while keeping full horizontal<->vertical swap power.
      const double qi = std::round(its[i].pose.th * (2.0 / kPi)) * (kPi / 2.0);
      const double qj = std::round(its[j].pose.th * (2.0 / kPi)) * (kPi / 2.0);
      std::swap(its[i].pose.x, its[j].pose.x);
      std::swap(its[i].pose.y, its[j].pose.y);
      // Mảnh khóa hướng chỉ nhận góc của mảnh kia khi góc đó được phép; không thì giữ góc đang có.
      const auto may_take = [](const PieceType& t, double q) {
        return t.rots == 0 || t.fit_axis[static_cast<int>(std::lround(q * (2.0 / kPi))) & 3];
      };
      if (may_take(inst_.types[its[i].type], qj)) its[i].pose.th = qj;
      if (may_take(inst_.types[its[j].type], qi)) its[j].pose.th = qi;
    }
    if (!fit_container(inst_.types[its[i].type], T, its[i].pose, cand_) ||
        !fit_container(inst_.types[its[j].type], T, its[j].pose, cand_))
      continue;
    if (P_.swap_trapped) {  // ý tưởng của sparrow (MIT): mảnh nhỏ có tâm nằm trong mảnh lớn vừa đến thì đi theo chỗ trống
      const int pair[2] = {i, j};
      for (int q = 0; q < 2; ++q) {
        const Pose &to = its[pair[q]].pose, &from = T.items[pair[q]].pose;
        transform_shape(inst_.types[its[pair[q]].type], to, best_g_);
        if (best_g_.circle) continue;
        const Poly& pts = best_g_.tmpl ? best_g_.tmpl->pts : best_g_.pts;
        for (size_t k = 0; k < its.size(); ++k) {
          if (static_cast<int>(k) == i || static_cast<int>(k) == j || is_fixed(static_cast<int>(k))) continue;
          const Vec c{T.items[k].pose.x - best_g_.ox, T.items[k].pose.y - best_g_.oy};
          bool in = false;
          for (size_t a = 0, b = pts.size() - 1; a < pts.size(); b = a++)
            if ((pts[a].y > c.y) != (pts[b].y > c.y) &&
                c.x < (pts[b].x - pts[a].x) * (c.y - pts[a].y) / (pts[b].y - pts[a].y) + pts[a].x)
              in = !in;
          if (!in) continue;
          Pose p = T.items[k].pose;
          p.x += from.x - to.x;
          p.y += from.y - to.y;
          if (fit_container(inst_.types[its[k].type], T, p, cand_)) its[k].pose = p;
        }
      }
    }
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
  std::stable_sort(pool.begin(), pool.end(), [&](int a, int b) { return inst_.types[a].area > inst_.types[b].area; });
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

// Đặt thêm một mảnh vào chỗ ít chồng nhất trong vài vị trí ngẫu nhiên, không kéo dài dải.
void Searcher::insert_least(Layout& L, int type) {
  const PieceType& t = inst_.types[type];
  double best_c = kInf;
  Pose best{choose_angle(t), 0, 0};
  for (int s = 0; s < P_.lbf_samples && best_c > 0; ++s) {
    Pose p{choose_angle(t), rng_.uni() * L.strip, rng_.uni() * inst_.W};
    if (!fit_container(t, L, p, cand_)) continue;
    const double c = L.eval(-1, cand_, best_c);
    if (c < best_c) {
      best_c = c;
      best = p;
      best_g_ = cand_;
    }
  }
  if (best_c == kInf) transform_shape(t, best, best_g_);
  L.add(type, best, best_g_);
}

// Đặt mảnh mới bằng đường quét trên bảng NFP: chỗ trống sẵn có gần đầu bản vẽ nhất (hốc giữa các mảnh lớn trước, đuôi sau);
// không còn chỗ trống thì chỗ chồng ít nhất.
void Searcher::insert_scan(Layout& L, int type, int lines) {
  const PieceType& t = inst_.types[type];
  double best_c = kInf, best_x = kInf, at[4];
  Pose best;
  for (int k = 0; k < lines; ++k) {
    const double th = choose_angle(t);
    const int rot = static_cast<int>(std::round(th * (2.0 / kPi))) & 3;
    const AxisTemplate& tm = t.axis[rot];
    if (t.circle || !tm.nfp) break;
    const Box& b = tm.box;
    const double x0 = kEdge - b.x0, x1 = L.strip - kEdge - b.x1, y0 = kEdge - b.y0, y1 = inst_.W - kEdge - b.y1;
    if (x1 < x0 || y1 < y0) continue;
    const double y = y0 + rng_.uni() * (y1 - y0);
    const int got = L.line_minima(-1, tm, 0, y, x0, x1, at, 2, true);
    for (int m = 0; m < got; ++m) {
      ++st_.evals;
      const double x = at[m];
      if (best_c <= 0 && x + b.x1 >= best_x) continue;
      transform_axis(t, rot, x, y, cand_);
      const double c = L.eval(-1, cand_, best_c);
      if (c < best_c || (c <= 0 && x + b.x1 < best_x)) {
        best_c = c;
        best_x = x + b.x1;
        best = {rot * kPi / 2, x, y};
        best_g_ = cand_;
      }
    }
  }
  if (best_c == kInf) return insert_least(L, type);
  L.add(type, best, best_g_);
}

// Các mảnh lớn trong L đã xếp sát nhau: giữ nguyên chúng, nới dải tới một độ phủ định trước, đặt các mảnh `pool` vào chỗ
// chồng ít nhất (khe giữa các hàng hoặc phần nới ở cuối) rồi gỡ chồng. Được thì làm lại từ đầu với độ phủ cao hơn, hỏng thì
// thấp hơn; bản ngắn nhất được ép tiếp. Không lần nào được thì đặt từng mảnh vào chỗ trống trái nhất.
void Searcher::complete_strip(Layout& L, std::vector<int> pool, double fill, TileShared* coop) {
  using Clock = std::chrono::steady_clock;
  std::stable_sort(pool.begin(), pool.end(), [&](int a, int b) { return inst_.types[a].area > inst_.types[b].area; });
  const std::vector<Item> base = L.items;
  const double len = L.max_x() + kEdge;
  double area = 0;
  for (const Item& it : base) area += inst_.types[it.type].area;
  for (int t : pool) area += inst_.types[t].area;
  const Deadline full = dl_;
  const Clock::time_point start = Clock::now();
  const Clock::duration span = full.t - start;
  std::vector<Item> best;
  double best_strip = kInf, step = 0.015, good = 0;  // good: độ phủ cao nhất đã xếp được
  fill = std::min(fill, 0.99 * area / (len * inst_.W));
  // Đo trên 108 đơn train x 2 hạt giống (so với 0,4 / 0,083 và đặt ngẫu nhiên): quần tu_do +0,33 +- 0,10 (4 giây), +0,27 +- 0,10 (12 giây);
  // quần mot_chieu +0,20 +- 0,08 (4 giây); còn lại ngang nhau.
  constexpr double kPart = 0.8, kTry = 0.2;  // phần thời gian cho cả vòng thử và cho mỗi lần gỡ chồng
  constexpr int kLines = 8;                  // số đường quét khi đặt một mảnh
  auto share = [&](double q) { return std::chrono::duration_cast<Clock::duration>(span * q); };
  auto sync_pinned = [&] {
    if (!pinned_) return;
    fixed_.assign(L.items.size(), 0);
    for (size_t i = 0; i < std::min(n_pinned_, fixed_.size()); ++i) fixed_[i] = 1;
  };
  while (!pool.empty() && step > 0.003 && Clock::now() < start + share(kPart)) {
    const double strip = std::max(len, area / (fill * inst_.W));
    L.rebuild(base, strip);
    for (int t : pool) insert_scan(L, t, kLines);
    sync_pinned();
    dl_.t = std::min(full.t, Clock::now() + share(kTry));  // không tính lúc đặt mảnh: lần đầu còn phải dựng bảng NFP
    if (separate(L)) {
      best = L.items;
      best_strip = L.strip;
      good = fill;
      if (strip <= len) break;
      fill += step;
    } else if (!best.empty()) {
      step *= 0.5;
      fill = good + step;
    } else {
      fill -= step;
    }
  }
  dl_ = full;
  if (!best.empty()) {
    L.rebuild(best, best_strip);
  } else {
    L.rebuild(base, pool.empty() ? len : 2 * inst_.L);
    double front = L.max_x();
    for (int t : pool) place_lbf(L, t, front);
    L.strip = std::max({front, L.max_x(), pin_floor_}) + kEdge;
  }
  sync_pinned();
  continue_strip(L, coop);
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
  // Lượt nén chốt thường xong trong vài phần trăm giây, nên phần giờ chừa mà nó không dùng tới thì đem ép tiếp.
  for (int round = 0; round < 6; ++round) {
    if (P_.nen) {
      L.pin_tilt = true;
      // chừa tối đa 0,6 s cuối cho lượt nén chốt; còn quá ít giờ thì chia đôi
      const auto left = dl_.t - std::chrono::steady_clock::now();
      if (round > 0 && left < std::chrono::milliseconds(60)) break;
      dl_.t -= std::min<std::chrono::steady_clock::duration>(std::chrono::milliseconds(600),
                                                             left / (left < std::chrono::milliseconds(1500) ? 2 : 10));
    }
    while (!dl_.expired() && L.strip > strip_floor(L) + 1e-6) shrink_to(L, 0.0, coop);
    dl_ = full;
    if (nen(L, dl_) && coop) coop->offer(L.strip, L.items);
    if (!P_.nen || L.strip <= strip_floor(L) + 1e-6) break;
  }
}

// Đổi chỗ hai mảnh khác loại nhưng cỡ gần nhau (cùng một chi tiết ở hai cỡ, hay hai chi tiết giống nhau): chồng ít nên dễ gỡ.
bool Searcher::swap_near(Layout& T) {
  const int n = static_cast<int>(T.items.size());
  if (n < 2) return false;
  int bi = -1, bj = -1;
  double best = 0.35;
  const int i = static_cast<int>(rng_.below(n));
  const Box& a = T.geo[i].box;
  const double aw = a.x1 - a.x0, ah = a.y1 - a.y0;
  for (int k = 0; k < 12; ++k) {
    const int j = static_cast<int>(rng_.below(n));
    if (T.items[i].type == T.items[j].type) continue;
    const Box& b = T.geo[j].box;
    const double d = (std::fabs(aw - (b.x1 - b.x0)) + std::fabs(ah - (b.y1 - b.y0))) / (aw + ah);
    if (d < best) best = d, bi = i, bj = j;
  }
  if (bi < 0) return false;
  std::vector<Item> its = T.items;
  // Đặt tâm hộp của mảnh này vào tâm hộp của mảnh kia, giữ góc riêng của từng mảnh.
  auto center = [&](int k) {
    const Box& b = T.geo[k].box;
    return Vec{0.5 * (b.x0 + b.x1), 0.5 * (b.y0 + b.y1)};
  };
  const Vec d = center(bj) - center(bi);
  its[bi].pose.x += d.x, its[bi].pose.y += d.y;
  its[bj].pose.x -= d.x, its[bj].pose.y -= d.y;
  if (!fit_container(inst_.types[its[bi].type], T, its[bi].pose, cand_) ||
      !fit_container(inst_.types[its[bj].type], T, its[bj].pose, cand_))
    return false;
  T.rebuild(its, T.strip);
  return true;
}

// Gỡ chồng / nén bằng QP, chỉ cho các mảnh quanh chỗ vừa đổi so với `before` được tự do; bên trái đứng yên, bên phải dồn nguyên khối.
bool Searcher::local_qp(Layout& L, const std::vector<Item>& before, double len, double limit, int max_it) {
  const size_t n = L.items.size();
  const double dS = L.strip - len;
  double lo = kInf, hi = -kInf, left_max = -kInf, right_min = kInf, size = 0;
  std::vector<double> cx(n);
  for (size_t i = 0; i < n; ++i) {
    const Box& b = L.geo[i].box;
    cx[i] = 0.5 * (b.x0 + b.x1);
    const double dx = L.items[i].pose.x - before[i].pose.x, dy = L.items[i].pose.y - before[i].pose.y;
    const bool turned = L.items[i].pose.th != before[i].pose.th || std::fabs(dy) > 1e-9;
    const bool still = !turned && std::fabs(dx) < 1e-9, slid = !turned && std::fabs(dx - dS) < 1e-9;
    if ((!still && !slid) || L.colliding(static_cast<int>(i))) {
      lo = std::min(lo, std::min(b.x0, b.x0 - dx));
      hi = std::max(hi, std::max(b.x1, b.x1 - dx));
      size = std::max(size, b.x1 - b.x0);
    } else if (still) {
      left_max = std::max(left_max, cx[i]);
    } else {
      right_min = std::min(right_min, cx[i]);
    }
  }
  if (std::fabs(dS) > 1e-9 && right_min < kInf && left_max > -kInf) {
    lo = std::min({lo, left_max, right_min});
    hi = std::max({hi, left_max, right_min});
  }
  if (lo > hi) return L.n_pairs() == 0 && L.strip < limit;
  const double m = std::max(150.0, 0.6 * size);
  lo -= m;
  hi += m;
  fixed_.assign(n, 0);
  size_t free = 0;
  for (size_t i = 0; i < n; ++i) {
    if (cx[i] < lo) fixed_[i] = 1;
    else if (cx[i] > hi) fixed_[i] = 2;
    else ++free;
  }
  const bool part = free < n;
  if (!part) fixed_.clear();
  window_ = part;
  bool ok;
  if (L.n_pairs() > 0) ok = nen(L, dl_, limit, max_it);
  else nen(L, dl_, 0, max_it), ok = L.strip < limit;
  window_ = false;
  fixed_.clear();
  return ok && L.n_pairs() == 0;
}

void Searcher::anneal_strip(Layout& L, TileShared* coop) {
  using Clock = std::chrono::steady_clock;
  const auto start = Clock::now();
  const double span = std::max(1e-3, std::chrono::duration<double>(dl_.t - start).count());
  const double T0 = P_.luyen;  // mm
  L.pin_tilt = true;
  std::vector<Item> best = L.items;
  double best_len = L.strip;
  if (coop) coop->offer(L.strip, L.items);
  const SearchParams keep = P_;
  constexpr int kOps = 6;
  long long tried[kOps] = {}, took[kOps] = {}, better[kOps] = {};
  double cost[kOps] = {}, part[4] = {};
  long long np_cnt[2][16] = {};
  P_.nen = std::max(P_.nen, 2);
  P_.sep_no_improve = keep.luyen_ni;
  P_.sep_strikes = 1;
  P_.nen_wait = 1 << 30;
  in_anneal_ = true;
  auto last = start;
  while (!dl_.expired()) {
    const double done = std::chrono::duration<double>(last - start).count() / span;
    const double temp = T0 * std::pow(keep.luyen_cuoi, std::min(1.0, done));
    const std::vector<Item> saved = L.items;
    const double len = L.strip;
    const int op = static_cast<int>(rng_.below(kOps));
    bool moved = false;
    if (op == 0) {
      squeeze(L, std::max(strip_floor(L), len - (0.5 + 3.5 * rng_.uni())));
      moved = true;
    } else if (op == 1) {
      moved = swap_near(L);
    } else if (op == 2) {
      moved = swap_large(L);
    } else {
      P_.void_ops = op == 3 ? 1 : op == 4 ? 2 : 4;
      moved = void_move(L);
      P_.void_ops = keep.void_ops;
    }
    const double limit = std::min(len - temp * std::log(std::max(1e-12, rng_.uni())), best_len + 6 * temp);
    bool ok = false;
    if (moved) {
      if (P_.luyen_qp) {
        const auto t1 = Clock::now();
        separate(L);
        const auto t2 = Clock::now();
        const int np = L.n_pairs();
        if (np > 0) ok = local_qp(L, saved, len, limit, P_.luyen_it);
        else ok = P_.luyen_it0 <= 0 ? L.strip < limit : local_qp(L, saved, len, limit, P_.luyen_it0);
        const auto t3 = Clock::now();
        part[0] += std::chrono::duration<double>(t1 - last).count();
        part[1] += std::chrono::duration<double>(t2 - t1).count();
        part[ok ? 2 : 3] += std::chrono::duration<double>(t3 - t2).count();
        ++np_cnt[ok][std::min(np, 15)];
      } else {
        nen_limit_ = limit;
        ok = separate(L);
        nen_limit_ = 0;
        if (ok && L.strip >= len - 1e-9) nen(L, dl_);
      }
      ok = ok && L.strip < limit;
      if (ok && P_.luyen_qp && L.strip < best_len - 1e-3) nen(L, dl_, 0, P_.luyen_kl);
    }
    const auto now = Clock::now();
    cost[op] += std::chrono::duration<double>(now - last).count();
    last = now;
    ++tried[op];
    if (!ok) {
      L.rebuild(saved, len);
      continue;
    }
    ++took[op];
    if (L.strip < best_len - 1e-3) {
      best_len = L.strip;
      best = L.items;
      ++better[op];
      if (coop) coop->offer(best_len, best);
    }
  }
  P_ = keep;
  in_anneal_ = false;
  if (P_.trace) {
    std::fprintf(stderr, "  luyen: xao %.2f, go %.2f, qp duoc %.2f, qp hong %.2f\n", part[0], part[1], part[2], part[3]);
    for (int o = 0; o < 2; ++o) {
      std::fprintf(stderr, "  so cap chong %s:", o ? "duoc" : "hong");
      for (long long v : np_cnt[o]) std::fprintf(stderr, " %lld", v);
      std::fprintf(stderr, "\n");
    }
  }
  if (P_.trace)
    for (int k = 0; k < kOps; ++k)
      std::fprintf(stderr, "  luyen %d: thu %lld, nhan %lld, ky luc %lld, %.2fs\n", k, tried[k], took[k], better[k], cost[k]);
  L.rebuild(best, best_len);
}
