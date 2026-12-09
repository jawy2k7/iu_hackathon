// Tiles: strip-packed blocks of k complete sets (full sheet width). A knapsack over the measured
// tile lengths picks the combination that fits the most sets along L; copies are laid side by side.
#pragma once
#include <vector>

#include "layout.hpp"

struct Tile {
  int k = 0;          // sets in the tile
  double len = 0;     // used length (items lie in [0, len])
  std::vector<Item> items;
};

// Indices into `tiles` (with repetition) of the best combination along the sheet.
std::vector<int> choose_tiles(const Instance& inst, const std::vector<Tile>& tiles);
// Lays the chosen tiles side by side; empty if no tile fits.
std::vector<Item> assemble_tiles(const Instance& inst, const std::vector<Tile>& tiles);
