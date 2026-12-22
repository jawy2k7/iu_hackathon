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
// true nếu mọi mảnh (hình gốc) nằm trong [0, L] x [0, W] và cách nhau đủ khe.
bool layout_ok(const Instance& inst, const std::vector<Item>& items);
// Hình gốc của mảnh ở tọa độ tấm vải.
void world_original(const PieceType& t, const Pose& p, Placed& g);
void append_num(std::string& s, double v);
void write_solution(const std::string& path, const Instance& inst, const std::vector<Placement>& pl);
