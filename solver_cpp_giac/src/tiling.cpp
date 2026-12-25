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
  const Knapsack ks(tiles, cap);
  std::vector<std::vector<Item>> wrapped(tiles.size());  // periodic tiles cut where they stick out least
  auto straight_len = [&](int c) {  // length taken by the straight tiles the knapsack picks for capacity c
    double len = 0;
    for (int t : ks.chosen(c)) len += tiles[t].len + kGap;
    return std::max(0.0, len - kGap);
  };
  // Plan: m copies of periodic tile p (p < 0: none) occupying `used` mm, then straight tiles. Most sets
  // first; on a tie the shortest plan, which leaves the most room for the global phase's extra set.
  int best_p = -1, best_m = 0, best_v = ks.best[cap];
  double best_used = 0, best_total = straight_len(cap);
  Span best_span;
  for (size_t p = 0; p < tiles.size(); ++p) {
    const Tile& t = tiles[p];
    if (!t.periodic || t.k <= 0 || t.items.empty() || !(t.len >= 1.0)) continue;
    wrapped[p] = t.items;
    rewrap_min_extent(inst, wrapped[p], t.len);
    const Span s = span(inst, wrapped[p]);
    const int m_max = static_cast<int>(std::min(1e6, inst.L / t.len)) + 1;
    for (int m = 1; m <= m_max; ++m) {
      const double used = (m - 1) * t.len + (s.x1 - s.x0);
      if (used > inst.L) break;
      const int c = std::min(cap, capacity(inst.L - used));
      const int v = m * t.k + ks.best[c];
      const double rest = straight_len(c), total = used + (rest > 0 ? kGap + rest : 0.0);
      if (v > best_v || (v == best_v && total < best_total - 1e-6)) {
        best_p = static_cast<int>(p);
        best_m = m;
        best_v = v;
        best_used = used;
        best_total = total;
        best_span = s;
      }
    }
  }
  std::vector<Item> out;
  double offset = 0;
  int straight_cap = cap;
  if (best_p >= 0) {
    const Tile& t = tiles[best_p];
    for (int c = 0; c < best_m; ++c) append(out, wrapped[best_p], c * t.len - best_span.x0);
    offset = best_used + kGap;
    straight_cap = std::min(cap, capacity(inst.L - best_used));
  }
  for (int t : ks.chosen(straight_cap)) {
    append(out, tiles[t].items, offset);
    offset += tiles[t].len + kGap;
  }
  if (periodic_copies) *periodic_copies = best_m;
  return out;
}
