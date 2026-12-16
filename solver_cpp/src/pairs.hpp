// Pairing / grouping: pieces that nest tightly (e.g. two trouser parts at 180 degrees) are packed as
// one rigid item. Its outline is a "keyhole" polygon: the search outlines joined by zero-width bridges
// across the gaps, so the existing collision tests and poles work unchanged. Groups grow by merging
// pairs with further pieces or pairs (as in MergeDJD, Zhou et al. 2026) up to a number of parts.
#pragma once
#include <vector>

#include "layout.hpp"

struct Part {
  int type;  // original piece type
  Pose rel;  // part local frame -> composite local frame
};

struct Pairing {
  Instance inst;                          // original types first, then composite types (qty 0)
  int n_orig = 0;
  std::vector<std::vector<Part>> parts;   // parts[c - n_orig]: original pieces of composite type c
  std::vector<double> gain;               // bounding-box efficiency gain of each composite
  std::vector<char> is_filler;            // 1 if composite was built by concave-notch filler pairing
};

// Composites: first pairs among the largest piece types, then (max_parts > 2) merges of the best new
// composites with pieces or composites, while the result fills its bounding box better than both
// members by at least min_gain. Stops creating composites after budget_s seconds. `inst` must be
// preprocessed.
Pairing make_pairs(const Instance& inst, const PrepParams& pp, double min_gain = 0.05, int max_parts = 2,
                   double budget_s = 2.0);
// Item types for n_sets sets: mode 0 = greedy gain, 1 = randomized top-K gain, 2 = high-gain selective (>=0.11),
// 3 = concave-filler priority first.
std::vector<int> pair_pool_mode(const Pairing& pr, int n_sets, int mode, uint64_t seed = 1);
// Classic mode 0 wrapper (compatibility).
std::vector<int> pair_pool(const Pairing& pr, int n_sets);
// Replaces composite items by their parts (original types, exact relative poses).
std::vector<Item> expand_pairs(const Pairing& pr, const std::vector<Item>& items);
