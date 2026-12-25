// Set assignment, exact verification on the original pieces, and JSON output.
#pragma once
#include <string>
#include <vector>

#include "layout.hpp"

struct Placement {
  int set_id;
  int type;
  Pose pose;
};

// Assigns items to complete sets, verifies the exact geometry and drops offenders until valid.
// When allow_angle_nudge is true, applies a tiny rotation nudge only if a pair would trigger
// the web checker's parallel-edge false intersection bug.
std::vector<Placement> finalize(const Instance& inst, std::vector<Item> items, int* n_sets,
                                bool allow_angle_nudge = true);
void write_solution(const std::string& path, const Instance& inst, const std::vector<Placement>& pl);
