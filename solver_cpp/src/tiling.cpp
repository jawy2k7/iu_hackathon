#include "tiling.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace {

constexpr double kRes = 100.0;  // knapsack resolution: 0.01 mm, weights rounded up

// Unbounded knapsack over straight tiles: best[c] sets within capacity c (units of 1/kRes mm), where
// a tile of length len costs len + kGap (the gap to whatever follows it).
struct Knapsack {
  std::vector<int> best, pick, w;

  Knapsack(const std::vector<Tile>& tiles, int cap) : best(cap + 1, 0), pick(cap + 1, -1), w(tiles.size(), 0) {
    for (size_t t = 0; t < tiles.size(); ++t) w[t] = static_cast<int>(std::ceil((tiles[t].len + kGap) * kRes));
    for (int c = 1; c <= cap; ++c) {
      best[c] = best[c - 1];
      for (size_t t = 0; t < tiles.size(); ++t) {
        if (tiles[t].periodic || tiles[t].k <= 0 || w[t] > c) continue;
        const int v = best[c - w[t]] + tiles[t].k;
        if (v > best[c]) {
          best[c] = v;
          pick[c] = static_cast<int>(t);
        }
      }
    }
  }
  std::vector<int> chosen(int c) const {
    std::vector<int> out;
    while (c > 0) {
      if (pick[c] < 0) {
        --c;
        continue;
      }
      out.push_back(pick[c]);
      c -= w[pick[c]];
    }
    return out;
  }
};

int capacity(double len) { return std::max(0, static_cast<int>(std::floor(len * kRes))); }

struct Span {
  double x0 = std::numeric_limits<double>::infinity(), x1 = -std::numeric_limits<double>::infinity();
};

Span span_of(const std::vector<Placed>& geo) {
  Span s;
  for (const Placed& g : geo) {
    s.x0 = std::min(s.x0, g.box.x0);
    s.x1 = std::max(s.x1, g.box.x1);
  }
  return s;
}

std::vector<Placed> build_geo(const Instance& inst, const std::vector<Item>& items) {
  std::vector<Placed> geo(items.size());
  for (size_t i = 0; i < items.size(); ++i) transform_shape(inst.types[items[i].type], items[i].pose, geo[i]);
  return geo;
}

// Exact 180-degree rigid rotation of an entire tile inside [x0, x1] x [0, W].
// Preserves all pairwise gaps and axial tilt deviation (adds pi to every piece rotation).
std::vector<Item> flip_tile_180(const Instance& inst, const std::vector<Item>& items, const Span& s) {
  std::vector<Item> out = items;
  const double sum_x = s.x0 + s.x1;
  for (Item& it : out) {
    it.pose.th += kPi;
    it.pose.x = sum_x - it.pose.x;
    it.pose.y = inst.W - it.pose.y;
  }
  return out;
}

// Minimum horizontal shift `dx` applied to `right_geo` so it stays >= kGap + 1e-5 from `left_geo`
// and every item in `right_geo` satisfies box.x0 + dx >= kEdge.
double abut_offset(const std::vector<Placed>& left_geo, double left_x1,
                   const std::vector<Placed>& right_geo, const Span& rs) {
  const double safe_hi = left_x1 + kGap + 1e-5 - rs.x0;
  if (left_geo.empty() || right_geo.empty()) return std::max(kEdge - rs.x0, safe_hi);
  const double min_dx = kEdge - rs.x0;
  // Quick scan downward from safe_hi in 8 mm steps to bracket the outermost contact cleanly,
  // then refine by binary search to < 0.001 mm.
  Placed shifted;
  auto clear_at = [&](double dx) {
    if (dx < min_dx) return false;
    const double r_min_x = rs.x0 + dx - kGap - 1e-4;
    for (const Placed& rg : right_geo) {
      if (rg.box.x0 + dx > left_x1 + kGap + 1e-4) continue;
      translated(rg, dx, 0.0, shifted);
      for (const Placed& lg : left_geo) {
        if (lg.box.x1 < r_min_x) continue;
        if (conflict(shifted, lg, kGap + 1e-5)) return false;
      }
    }
    return true;
  };
  double hi = safe_hi;
  double step = 8.0;
  double lo = hi;
  while (lo > min_dx) {
    const double cand = std::max(min_dx, lo - step);
    if (clear_at(cand)) {
      hi = cand;
      lo = cand;
      step = std::min(64.0, step * 1.5);
    } else {
      lo = cand;
      break;
    }
  }
  if (hi <= min_dx) return min_dx;
  for (int it = 0; it < 18; ++it) {
    const double mid = 0.5 * (lo + hi);
    (clear_at(mid) ? hi : lo) = mid;
  }
  return hi;
}

void append(std::vector<Item>& out, const std::vector<Item>& items, double dx) {
  for (Item it : items) {
    it.pose.x += dx;
    out.push_back(it);
  }
}

}  // namespace

double rewrap_min_extent(const Instance& inst, std::vector<Item>& items, double period) {
  std::vector<Box> box(items.size());
  Placed g;
  for (size_t i = 0; i < items.size(); ++i) {
    transform_shape(inst.types[items[i].type], items[i].pose, g);
    box[i] = g.box;
  }
  // Cut candidates: every left edge. Each item is wrapped so that its left edge lies in [cut, cut + period).
  auto shift = [&](size_t i, double cut) { return -period * std::floor((box[i].x0 - cut) / period); };
  double best = std::numeric_limits<double>::infinity(), best_cut = 0;
  for (const Box& c : box) {
    double x0 = std::numeric_limits<double>::infinity(), x1 = -x0;
    for (size_t i = 0; i < box.size(); ++i) {
      const double s = shift(i, c.x0);
      x0 = std::min(x0, box[i].x0 + s);
      x1 = std::max(x1, box[i].x1 + s);
    }
    if (x1 - x0 < best) {
      best = x1 - x0;
      best_cut = c.x0;
    }
  }
  for (size_t i = 0; i < items.size(); ++i) items[i].pose.x += shift(i, best_cut);
  return best;
}

std::vector<int> choose_tiles(const Instance& inst, const std::vector<Tile>& tiles) {
  const int cap = capacity(inst.L + kGap);
  return Knapsack(tiles, cap).chosen(cap);
}

std::vector<int> target_tiles(const std::vector<Tile>& tiles, int target_sets) {
  if (target_sets <= 0) return {};
  int max_k = 0;
  for (const Tile& t : tiles)
    if (!t.periodic && t.k > 0) max_k = std::max(max_k, t.k);
  if (max_k == 0) return {};
  const int lim = target_sets + max_k;
  const double inf = std::numeric_limits<double>::infinity();
  std::vector<double> dp(lim + 1, inf);
  std::vector<int> pick(lim + 1, -1);
  dp[0] = -kGap;  // first tile has no preceding gap
  for (int v = 1; v <= lim; ++v) {
    for (size_t t = 0; t < tiles.size(); ++t) {
      if (tiles[t].periodic || tiles[t].k <= 0 || tiles[t].k > v) continue;
      const double cand = dp[v - tiles[t].k] + kGap + tiles[t].len;
      if (cand < dp[v]) {
        dp[v] = cand;
        pick[v] = static_cast<int>(t);
      }
    }
  }
  int best_v = -1;
  double best_len = inf;
  for (int v = target_sets; v <= lim; ++v) {
    if (dp[v] < best_len) {
      best_len = dp[v];
      best_v = v;
    }
  }
  std::vector<int> out;
  if (best_v < 0) return out;
  for (int v = best_v; v > 0 && pick[v] >= 0; v -= tiles[pick[v]].k) {
    if (std::find(out.begin(), out.end(), pick[v]) == out.end()) out.push_back(pick[v]);
  }
  return out;
}

std::vector<Item> assemble_tiles(const Instance& inst, const std::vector<Tile>& tiles, int* periodic_copies) {
  // 1) Collect periodic candidates and add their rewrapped single copies as straight candidates in `ext`.
  std::vector<Tile> ext = tiles;
  struct PerCand {
    int k;
    double period;
    Span sp;
    std::vector<Item> wrapped;
    std::vector<Placed> wgeo;
  };
  std::vector<PerCand> pcands;
  for (size_t p = 0; p < tiles.size(); ++p) {
    const Tile& t = tiles[p];
    if (!t.periodic || t.k <= 0 || t.items.empty() || !(t.len >= 1.0)) continue;
    std::vector<Item> w = t.items;
    rewrap_min_extent(inst, w, t.len);
    std::vector<Placed> wgeo = build_geo(inst, w);
    const Span s = span_of(wgeo);
    const double extent = s.x1 - s.x0;
    if (extent > 0.0 && extent <= inst.L) {
      Tile st;
      st.k = t.k;
      st.len = extent;
      st.periodic = false;
      st.paired = t.paired;
      st.items = w;
      for (Item& it : st.items) it.pose.x -= s.x0;
      ext.push_back(std::move(st));
    }
    pcands.push_back({t.k, t.len, s, std::move(w), std::move(wgeo)});
  }

  // 2) Expand straight tiles with interlocked T + rot180(T) super-tiles when they save length.
  const size_t n_straight_base = ext.size();
  for (size_t i = 0; i < n_straight_base; ++i) {
    const Tile& t = ext[i];
    if (t.periodic || t.k <= 0 || t.items.empty() || t.items.size() > 400) continue;
    const std::vector<Placed> g0 = build_geo(inst, t.items);
    const Span s0 = span_of(g0);
    const std::vector<Item> flipped = flip_tile_180(inst, t.items, s0);
    const std::vector<Placed> g1 = build_geo(inst, flipped);
    const double dx = abut_offset(g0, s0.x1, g1, s0);
    const double len2 = std::max(s0.x1, s0.x1 + dx) - s0.x0;
    if (len2 < 2.0 * t.len + kGap - 0.5 && len2 <= inst.L) {
      Tile pair_tile;
      pair_tile.k = 2 * t.k;
      pair_tile.len = len2;
      pair_tile.periodic = false;
      pair_tile.paired = t.paired;
      append(pair_tile.items, t.items, -s0.x0);
      append(pair_tile.items, flipped, dx - s0.x0);
      ext.push_back(std::move(pair_tile));
    }
  }

  const int cap = capacity(inst.L + kGap);
  const Knapsack ks(ext, cap);
  auto straight_len = [&](int c) {  // length taken by the straight tiles the knapsack picks for capacity c
    double len = 0;
    for (int t : ks.chosen(c)) len += ext[t].len + kGap;
    return std::max(0.0, len - kGap);
  };

  // Precompute geometry of straight candidate tiles (both 0 deg and 180 deg) for exact tail interlocking.
  struct StraightCache {
    int idx = -1;
    Span s;
    std::vector<Placed> g0, g1;
    std::vector<Item> flip;
  };
  std::vector<StraightCache> scache;
  for (size_t i = 0; i < ext.size(); ++i) {
    if (ext[i].periodic || ext[i].k <= 0 || ext[i].items.empty() || ext[i].items.size() > 600) continue;
    StraightCache sc;
    sc.idx = static_cast<int>(i);
    sc.g0 = build_geo(inst, ext[i].items);
    sc.s = span_of(sc.g0);
    sc.flip = flip_tile_180(inst, ext[i].items, sc.s);
    sc.g1 = build_geo(inst, sc.flip);
    scache.push_back(std::move(sc));
  }

  // Best plan across: pure straight, single periodic (+ optional exact-interlocked tail), and dual periodic.
  int best_p1 = -1, best_m1 = 0, best_p2 = -1, best_m2 = 0;
  int best_tail_sc = -1;
  bool best_tail_flip = false;
  double best_tail_dx = 0.0;
  int best_v = ks.best[cap];
  double best_used = 0.0, best_total = straight_len(cap);

  // A + B) Single periodic tile + optional exact-interlocked tail tile + straight Knapsack
  for (size_t i = 0; i < pcands.size(); ++i) {
    const PerCand& a = pcands[i];
    const double last_w = a.sp.x1 - a.sp.x0;
    const int m_max = static_cast<int>(std::min(1e6, inst.L / a.period)) + 1;

    // Precompute exact abutment of each straight tile against the right end of one wrapped periodic copy
    // (shifted so its span starts at x = 0), plus overhanging items from the preceding copy (-period).
    std::vector<Placed> last_copy = a.wgeo;
    for (Placed& g : last_copy) translate(g, -a.sp.x0, 0.0);
    const size_t n_one = last_copy.size();
    for (size_t k = 0; k < n_one; ++k) {
      if (last_copy[k].box.x1 - a.period > -kGap - 1e-3) {
        Placed prev = last_copy[k];
        translate(prev, -a.period, 0.0);
        last_copy.push_back(std::move(prev));
      }
    }
    struct TailFit {
      int sc_i;
      bool flipped;
      double dx;     // shift relative to start of the last periodic copy
      double extra;  // total extent of (last copy + tail) minus last_w
    };
    std::vector<TailFit> tail_fits;
    for (size_t si = 0; si < scache.size(); ++si) {
      const StraightCache& sc = scache[si];
      const double dx0 = abut_offset(last_copy, last_w, sc.g0, sc.s);
      const double dx1 = abut_offset(last_copy, last_w, sc.g1, sc.s);
      const double ext0 = std::max(last_w, sc.s.x1 + dx0) - last_w;
      const double ext1 = std::max(last_w, sc.s.x1 + dx1) - last_w;
      if (ext1 < ext0) tail_fits.push_back({static_cast<int>(si), true, dx1, ext1});
      else tail_fits.push_back({static_cast<int>(si), false, dx0, ext0});
    }

    for (int m1 = 1; m1 <= m_max; ++m1) {
      const double used = (m1 - 1) * a.period + last_w;
      if (used > inst.L) break;
      // Option A: periodic copies + non-interlocked knapsack remainder
      {
        const int c = std::min(cap, capacity(inst.L - used));
        const int v = m1 * a.k + ks.best[c];
        const double rest = straight_len(c), total = used + (rest > 0 ? kGap + rest : 0.0);
        if (v > best_v || (v == best_v && total < best_total - 1e-6)) {
          best_p1 = static_cast<int>(i);
          best_m1 = m1;
          best_p2 = -1;
          best_m2 = 0;
          best_tail_sc = -1;
          best_v = v;
          best_used = used;
          best_total = total;
        }
      }
      // Option B: periodic copies + exact-interlocked tail tile + knapsack remainder
      for (const TailFit& tf : tail_fits) {
        const double used_t = used + tf.extra;
        if (used_t > inst.L) continue;
        const int c = std::min(cap, capacity(inst.L - used_t));
        const int v = m1 * a.k + ext[scache[tf.sc_i].idx].k + ks.best[c];
        const double rest = straight_len(c), total = used_t + (rest > 0 ? kGap + rest : 0.0);
        if (v > best_v || (v == best_v && total < best_total - 1e-6)) {
          best_p1 = static_cast<int>(i);
          best_m1 = m1;
          best_p2 = -1;
          best_m2 = 0;
          best_tail_sc = tf.sc_i;
          best_tail_flip = tf.flipped;
          best_tail_dx = (m1 - 1) * a.period + tf.dx;
          best_v = v;
          best_used = used_t;
          best_total = total;
        }
      }
    }
  }

  // C) Dual periodic tiles (m1 >= 2 copies of a, m2 >= 2 copies of b) + straight Knapsack
  for (size_t i = 0; i < pcands.size(); ++i) {
    const PerCand& a = pcands[i];
    const double ext_a = a.sp.x1 - a.sp.x0;
    const int m1_max = static_cast<int>(std::min(200.0, inst.L / a.period)) + 1;
    for (size_t j = i + 1; j < pcands.size(); ++j) {
      const PerCand& b = pcands[j];
      const double ext_b = b.sp.x1 - b.sp.x0;
      for (int m1 = 2; m1 <= m1_max; ++m1) {
        const double u1 = (m1 - 1) * a.period + ext_a;
        if (u1 + kGap + ext_b > inst.L) break;
        const double rem = inst.L - u1 - kGap;
        const int m2_max = static_cast<int>(std::min(200.0, rem / b.period)) + 1;
        for (int m2 = 2; m2 <= m2_max; ++m2) {
          const double u2 = (m2 - 1) * b.period + ext_b;
          if (u2 > rem) break;
          const double used = u1 + kGap + u2;
          const int c = std::min(cap, capacity(inst.L - used));
          const int v = m1 * a.k + m2 * b.k + ks.best[c];
          const double rest = straight_len(c), total = used + (rest > 0 ? kGap + rest : 0.0);
          if (v > best_v || (v == best_v && total < best_total - 1e-6)) {
            best_p1 = static_cast<int>(i);
            best_m1 = m1;
            best_p2 = static_cast<int>(j);
            best_m2 = m2;
            best_tail_sc = -1;
            best_v = v;
            best_used = used;
            best_total = total;
          }
        }
      }
    }
  }

  std::vector<Item> out;
  std::vector<Placed> frontier_geo;
  double frontier_x1 = -kGap;
  int straight_cap = cap;

  auto append_per = [&](const PerCand& pc, int m, double base_off) {
    frontier_geo.reserve(frontier_geo.size() + static_cast<size_t>(m) * pc.wgeo.size());
    for (int c = 0; c < m; ++c) {
      const double sh = base_off + c * pc.period - pc.sp.x0;
      append(out, pc.wrapped, sh);
      for (const Placed& g : pc.wgeo) {
        Placed q = g;
        translate(q, sh, 0.0);
        frontier_x1 = std::max(frontier_x1, q.box.x1);
        frontier_geo.push_back(std::move(q));
      }
    }
  };

  if (best_p1 >= 0) {
    const PerCand& a = pcands[static_cast<size_t>(best_p1)];
    append_per(a, best_m1, 0.0);
    if (best_p2 >= 0) {
      const PerCand& b = pcands[static_cast<size_t>(best_p2)];
      const double off2 = (best_m1 - 1) * a.period + (a.sp.x1 - a.sp.x0) + kGap;
      append_per(b, best_m2, off2);
    } else if (best_tail_sc >= 0) {
      const StraightCache& sc = scache[best_tail_sc];
      const std::vector<Item>& src = best_tail_flip ? sc.flip : ext[sc.idx].items;
      append(out, src, best_tail_dx);
      const std::vector<Placed>& gsrc = best_tail_flip ? sc.g1 : sc.g0;
      frontier_geo.reserve(frontier_geo.size() + gsrc.size());
      for (const Placed& g : gsrc) {
        Placed q = g;
        translate(q, best_tail_dx, 0.0);
        frontier_x1 = std::max(frontier_x1, q.box.x1);
        frontier_geo.push_back(std::move(q));
      }
    }
    straight_cap = std::min(cap, capacity(inst.L - best_used));
  }

  // Lay down remaining straight tiles, sliding each rigidly against the previous frontier (0 or 180 deg).
  for (int ti : ks.chosen(straight_cap)) {
    const Tile& t = ext[ti];
    const std::vector<Placed> g0 = build_geo(inst, t.items);
    const Span s = span_of(g0);
    if (frontier_geo.empty()) {
      append(out, t.items, -s.x0);
      frontier_geo = g0;
      for (Placed& g : frontier_geo) translate(g, -s.x0, 0.0);
      frontier_x1 = s.x1 - s.x0;
      continue;
    }
    const std::vector<Item> flip = flip_tile_180(inst, t.items, s);
    const std::vector<Placed> g1 = build_geo(inst, flip);
    const double dx0 = abut_offset(frontier_geo, frontier_x1, g0, s);
    const double dx1 = abut_offset(frontier_geo, frontier_x1, g1, s);
    const bool use_flip = dx1 < dx0;
    const double dx = use_flip ? dx1 : dx0;
    append(out, use_flip ? flip : t.items, dx);
    const std::vector<Placed>& chosen_g = use_flip ? g1 : g0;
    for (const Placed& g : chosen_g) {
      Placed q = g;
      translate(q, dx, 0.0);
      frontier_x1 = std::max(frontier_x1, q.box.x1);
      frontier_geo.push_back(std::move(q));
    }
  }

  if (periodic_copies) *periodic_copies = best_m1 + best_m2;
  return out;
}

std::vector<Item> assemble_over(const Instance& inst, const std::vector<Tile>& tiles, int target_sets, double* len) {
  // Ứng viên: khối thẳng; khối tuần hoàn lặp m lần (đã cuộn lại cho gọn).
  std::vector<Tile> ext;
  for (const Tile& t : tiles) {
    if (t.k <= 0 || t.items.empty()) continue;
    if (!t.periodic) {
      ext.push_back(t);
      continue;
    }
    if (!(t.len >= 1.0)) continue;
    std::vector<Item> w = t.items;
    rewrap_min_extent(inst, w, t.len);
    const Span s = span_of(build_geo(inst, w));
    for (int m = 1; m * t.k < target_sets + t.k; ++m) {
      Tile st;
      st.k = m * t.k;
      st.len = (m - 1) * t.len + (s.x1 - s.x0);
      for (int c = 0; c < m; ++c) append(st.items, w, c * t.len - s.x0);
      ext.push_back(std::move(st));
    }
  }
  int max_k = 0;
  for (const Tile& t : ext) max_k = std::max(max_k, t.k);
  if (target_sets <= 0 || max_k == 0) return {};
  const int lim = target_sets + max_k;
  std::vector<double> dp(lim + 1, std::numeric_limits<double>::infinity());
  std::vector<int> pick(lim + 1, -1);
  dp[0] = -kGap;
  for (int v = 1; v <= lim; ++v)
    for (size_t t = 0; t < ext.size(); ++t) {
      if (ext[t].k > v) continue;
      const double cand = dp[v - ext[t].k] + kGap + ext[t].len;
      if (cand < dp[v]) {
        dp[v] = cand;
        pick[v] = static_cast<int>(t);
      }
    }
  // Khối ghép được có thể dư bộ (sẽ bỏ mảnh dư ở đuôi), nên so theo chiều dài quy về đúng target_sets.
  int best_v = -1;
  for (int v = target_sets; v <= lim; ++v)
    if (pick[v] >= 0 && (best_v < 0 || dp[v] * target_sets / v < dp[best_v] * target_sets / best_v)) best_v = v;
  if (best_v < 0) return {};
  std::vector<int> chosen;
  for (int v = best_v; v > 0; v -= ext[pick[v]].k) chosen.push_back(pick[v]);
  // Ghép lần lượt, khối sau trượt sát khối trước, chọn chiều 0 hoặc 180 độ sát hơn.
  std::vector<Item> out;
  std::vector<Placed> front;
  double x1 = -kGap;
  for (int ti : chosen) {
    const Tile& t = ext[ti];
    std::vector<Placed> g = build_geo(inst, t.items);
    const Span s = span_of(g);
    std::vector<Item> items = t.items;
    double dx = -s.x0;
    if (!front.empty()) {
      const std::vector<Item> flip = flip_tile_180(inst, t.items, s);
      std::vector<Placed> g1 = build_geo(inst, flip);
      dx = abut_offset(front, x1, g, s);
      const double dx1 = abut_offset(front, x1, g1, s);
      if (dx1 < dx) {
        dx = dx1;
        items = flip;
        g = std::move(g1);
      }
    }
    append(out, items, dx);
    for (Placed& q : g) {
      translate(q, dx, 0.0);
      x1 = std::max(x1, q.box.x1);
      front.push_back(std::move(q));
    }
  }
  if (best_v > target_sets) {  // bỏ mảnh dư, lấy từ phải sang
    std::vector<int> extra(inst.types.size(), 0);
    for (size_t t = 0; t < extra.size(); ++t) extra[t] = (best_v - target_sets) * inst.types[t].qty;
    std::vector<size_t> order(out.size());
    for (size_t i = 0; i < order.size(); ++i) order[i] = i;
    std::sort(order.begin(), order.end(), [&](size_t i, size_t j) { return front[i].box.x1 > front[j].box.x1; });
    std::vector<char> drop(out.size(), 0);
    for (size_t i : order)
      if (extra[out[i].type] > 0) {
        --extra[out[i].type];
        drop[i] = 1;
      }
    std::vector<Item> kept;
    x1 = 0;
    for (size_t i = 0; i < out.size(); ++i)
      if (!drop[i]) {
        kept.push_back(out[i]);
        x1 = std::max(x1, front[i].box.x1);
      }
    out.swap(kept);
  }
  if (len) *len = x1;
  return out;
}
