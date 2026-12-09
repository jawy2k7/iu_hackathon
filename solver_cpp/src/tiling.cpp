#include "tiling.hpp"

#include <cmath>

std::vector<int> choose_tiles(const Instance& inst, const std::vector<Tile>& tiles) {
  constexpr double kRes = 100.0;  // knapsack resolution: 0.01 mm, weights rounded up
  const int cap = static_cast<int>(std::floor((inst.L + kGap) * kRes));
  std::vector<int> w(tiles.size());
  for (size_t t = 0; t < tiles.size(); ++t) w[t] = static_cast<int>(std::ceil((tiles[t].len + kGap) * kRes));

  std::vector<int> best(cap + 1, 0), pick(cap + 1, -1);  // pick -1: inherit from c - 1
  for (int c = 1; c <= cap; ++c) {
    best[c] = best[c - 1];
    for (size_t t = 0; t < tiles.size(); ++t) {
      if (w[t] > c || tiles[t].k <= 0) continue;
      const int v = best[c - w[t]] + tiles[t].k;
      if (v > best[c]) {
        best[c] = v;
        pick[c] = static_cast<int>(t);
      }
    }
  }
  std::vector<int> chosen;
  for (int c = cap; c > 0;) {
    if (pick[c] < 0) {
      --c;
      continue;
    }
    chosen.push_back(pick[c]);
    c -= w[pick[c]];
  }
  return chosen;
}

std::vector<Item> assemble_tiles(const Instance& inst, const std::vector<Tile>& tiles) {
  std::vector<Item> out;
  double offset = 0;
  for (int t : choose_tiles(inst, tiles)) {
    for (Item it : tiles[t].items) {
      it.pose.x += offset;
      out.push_back(it);
    }
    offset += tiles[t].len + kGap;
  }
  return out;
}
