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

namespace {

Span span(const Instance& inst, const std::vector<Item>& items) {
  Span s;
  Placed g;
  for (const Item& it : items) {
    transform_shape(inst.types[it.type], it.pose, g);
    s.x0 = std::min(s.x0, g.box.x0);
    s.x1 = std::max(s.x1, g.box.x1);
  }
  return s;
}

void append(std::vector<Item>& out, const std::vector<Item>& items, double dx) {
  for (Item it : items) {
    it.pose.x += dx;
    out.push_back(it);
  }
}

}  // namespace

std::vector<int> choose_tiles(const Instance& inst, const std::vector<Tile>& tiles) {
  const int cap = capacity(inst.L + kGap);
  return Knapsack(tiles, cap).chosen(cap);
}

std::vector<Item> assemble_tiles(const Instance& inst, const std::vector<Tile>& tiles, int* periodic_copies) {
  const int cap = capacity(inst.L + kGap);
  // Every rewrapped periodic tile is also a valid straight tile of length (s.x1 - s.x0):
  // include them in the straight Knapsack pool so Stage B periodic improvements also help tail-filling.
  std::vector<Tile> pool = tiles;
  struct PerCand {
    size_t orig_idx;
    int k;
    double period;
    Span sp;
    std::vector<Item> wrapped;
  };
  std::vector<PerCand> pcands;
  for (size_t p = 0; p < tiles.size(); ++p) {
    const Tile& t = tiles[p];
    if (!t.periodic || t.k <= 0 || t.items.empty() || !(t.len >= 1.0)) continue;
    std::vector<Item> w = t.items;
    rewrap_min_extent(inst, w, t.len);
    const Span s = span(inst, w);
    const double ext = s.x1 - s.x0;
    if (ext > 0.0 && ext <= inst.L) {
      Tile st;
      st.k = t.k;
      st.len = ext;
      st.periodic = false;
      st.paired = t.paired;
      st.items = w;
      for (Item& it : st.items) it.pose.x -= s.x0;
      pool.push_back(std::move(st));
    }
    pcands.push_back({p, t.k, t.len, s, std::move(w)});
  }

  const Knapsack ks(pool, cap);
  auto straight_len = [&](int c) {  // length taken by the straight tiles the knapsack picks for capacity c
    double len = 0;
    for (int t : ks.chosen(c)) len += pool[t].len + kGap;
    return std::max(0.0, len - kGap);
  };

  // Plan: m1 copies of periodic tile p1, optionally m2 copies of periodic tile p2, then straight tiles.
  // Most sets first; on a tie the shortest plan, leaving maximum room for tail window compaction.
  int best_p1 = -1, best_m1 = 0, best_p2 = -1, best_m2 = 0;
  int best_v = ks.best[cap];
  double best_total = straight_len(cap);

  auto consider = [&](int p1, int m1, int p2, int m2, double used_per, int per_sets) {
    const int c = std::min(cap, capacity(inst.L - used_per));
    const int v = per_sets + ks.best[c];
    const double rest = straight_len(c);
    const double total = used_per + (rest > 0 ? kGap + rest : 0.0);
    if (v > best_v || (v == best_v && total < best_total - 1e-6)) {
      best_p1 = p1;
      best_m1 = m1;
      best_p2 = p2;
      best_m2 = m2;
      best_v = v;
      best_total = total;
    }
  };

  // 1) Single periodic tile + straight Knapsack
  for (size_t i = 0; i < pcands.size(); ++i) {
    const PerCand& a = pcands[i];
    const double ext_a = a.sp.x1 - a.sp.x0;
    const int m_max = static_cast<int>(std::min(1e6, inst.L / a.period)) + 1;
    for (int m1 = 1; m1 <= m_max; ++m1) {
      const double u1 = (m1 - 1) * a.period + ext_a;
      if (u1 > inst.L) break;
      consider(static_cast<int>(i), m1, -1, 0, u1, m1 * a.k);
    }
  }

  // 2) Dual periodic tiles (m1 >= 2 copies of a, m2 >= 2 copies of b) + straight Knapsack
  // (m == 1 is already covered as a straight tile in `pool`).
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
          consider(static_cast<int>(i), m1, static_cast<int>(j), m2, u1 + kGap + u2, m1 * a.k + m2 * b.k);
        }
      }
    }
  }

  std::vector<Item> out;
  double offset = 0.0;
  int straight_cap = cap;
  if (best_p1 >= 0) {
    const PerCand& a = pcands[static_cast<size_t>(best_p1)];
    for (int c = 0; c < best_m1; ++c) append(out, a.wrapped, offset + c * a.period - a.sp.x0);
    offset += (best_m1 - 1) * a.period + (a.sp.x1 - a.sp.x0) + kGap;
    if (best_p2 >= 0) {
      const PerCand& b = pcands[static_cast<size_t>(best_p2)];
      for (int c = 0; c < best_m2; ++c) append(out, b.wrapped, offset + c * b.period - b.sp.x0);
      offset += (best_m2 - 1) * b.period + (b.sp.x1 - b.sp.x0) + kGap;
    }
    straight_cap = std::min(cap, capacity(inst.L - (offset - kGap)));
  }
  for (int t : ks.chosen(straight_cap)) {
    append(out, pool[t].items, offset);
    offset += pool[t].len + kGap;
  }
  if (periodic_copies) *periodic_copies = best_m1 + best_m2;
  return out;
}
