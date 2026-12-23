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
};

// Composites: first pairs among the largest piece types, then (max_parts > 2) merges of the best new
// composites with pieces or composites, while the result fills its bounding box better than both
// members by at least min_gain. Stops creating composites after budget_s seconds. `inst` must be
// preprocessed. When `grain` is true, composites are formed strictly in the world grain frame
// (0/180 deg, or 0 deg only when `one_way` is true).
Pairing make_pairs(const Instance& inst, const PrepParams& pp, double min_gain = 0.05, int max_parts = 2,
                   double budget_s = 2.0, bool grain = false, bool one_way = false, double tilt = 0.0);
// Item types for n_sets sets: as many composites as the counts allow (largest groups first, then best
// gain), then single pieces.
std::vector<int> pair_pool(const Pairing& pr, int n_sets);
// Replaces composite items by their parts (original types, exact relative poses).
// When `grain` is true, snaps expanded world angles to the nearest valid discrete grain angle
// to prevent ~1e-15 rad floating-point drift (especially when max_parts > 2).
std::vector<Item> expand_pairs(const Pairing& pr, const std::vector<Item>& items, bool grain = false,
                               bool one_way = false, double tilt = 0.0);
