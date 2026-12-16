// Tiles: blocks of k complete sets (full sheet width). Straight tiles are strip-packed between two
// walls; periodic tiles are packed with wrap-around along x, so copies laid every `len` mm interlock.
// A knapsack over the measured lengths picks the combination that fits the most sets along L.
#pragma once
#include <vector>

#include "layout.hpp"

struct Tile {
  int k = 0;              // sets in the tile
  double len = 0;         // straight: items lie in [0, len]; periodic: the period
  std::vector<Item> items;
  bool periodic = false;  // left edges in [0, len); items may reach past len into the next copy
  bool paired = false;    // built from nesting pairs (see pairs.hpp) before being split into pieces
};

// Indices into `tiles` (straight tiles only, with repetition) of the best combination along the sheet.
std::vector<int> choose_tiles(const Instance& inst, const std::vector<Tile>& tiles);
// Indices into `tiles` (straight tiles only, deduplicated) that participate in the shortest
// combination reaching at least `target_sets` sets (used by Stage B to target n+1).
std::vector<int> target_tiles(const std::vector<Tile>& tiles, int target_sets);
// Best layout from straight tiles, optionally after m copies of one periodic tile; empty if none fits.
// periodic_copies (optional) receives m (0: straight tiles only).
std::vector<Item> assemble_tiles(const Instance& inst, const std::vector<Tile>& tiles, int* periodic_copies = nullptr);
// Re-wraps a periodic layout (items shifted by multiples of `period`, which keeps it feasible) so that
// it starts where the fewest items stick out; returns the resulting extent max x1 - min x0.
double rewrap_min_extent(const Instance& inst, std::vector<Item>& items, double period);
