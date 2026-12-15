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
std::vector<Placement> finalize(const Instance& inst, std::vector<Item> items, int* n_sets);
void write_solution(const std::string& path, const Instance& inst, const std::vector<Placement>& pl);
