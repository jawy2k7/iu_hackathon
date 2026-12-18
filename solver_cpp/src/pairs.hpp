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

struct SpoonParams {
  bool enabled = true;
  double max_fill1 = 0.78;            // skip pieces already >= 78% rectangular
  double max_step_ratio = 0.78;       // linear stacking shift must be <= 78% of piece thickness
  double min_marginal_fill = 0.75;    // each added copy must pack at >= 75% marginal density
  double min_gain_k4 = 0.12;          // 4-piece stack must beat single-piece fill by >= 12 pp
  double max_stack_span = 450.0;      // cap stack thickness (mm) so blocks stay agile in tiles
  int max_family_parts = 16;          // max pieces in a cross-type co-aligned family stack
  size_t medium_stack_cap = 6;        // nimble stack size explored by Stage A diversity threads
  double stage_a_paired_share = 0.75; // Stage A paired thread share when spoon stacks exist
};

struct Pairing {
  Instance inst;                          // original types first, then composite types (qty 0)
  int n_orig = 0;
  bool has_spoon = false;                 // true if curved-strip spoon-stacks were created
  size_t medium_stack_cap = 6;            // max group size for Stage A diversity threads (variant >= 2)
  std::vector<std::vector<Part>> parts;   // parts[c - n_orig]: original pieces of composite type c
  std::vector<double> gain;               // bounding-box efficiency gain of each composite
};

// Composites: spoon-stacks of deeply concave strips (when sp.enabled), pairs among the largest piece
// types, cavity-filling pairs, and (max_parts > 2) further merges, while the result fills its
// bounding box better by at least min_gain. Stops creating composites after budget_s seconds.
// `inst` must be preprocessed.
Pairing make_pairs(const Instance& inst, const PrepParams& pp, double min_gain = 0.05, int max_parts = 2,
                   double budget_s = 2.0, const SpoonParams& sp = {});
// Item types for n_sets sets: as many composites as the counts allow (largest groups first, then best
// gain), then single pieces. variant == 0 uses the deterministic greedy order; variant > 0 perturbs
// composite priorities so multiple Stage A threads explore different pair matchings.
std::vector<int> pair_pool(const Pairing& pr, int n_sets, uint64_t variant = 0);
// Replaces composite items by their parts (original types, exact relative poses).
std::vector<Item> expand_pairs(const Pairing& pr, const std::vector<Item>& items);
