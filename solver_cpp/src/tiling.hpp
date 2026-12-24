// Tiles: blocks of k complete sets (full sheet width). Straight tiles are strip-packed between two
// walls; periodic tiles are packed with wrap-around along x, so copies laid every `len` mm interlock.
// A knapsack over the measured lengths picks the combination that fits the most sets along L.
#pragma once
#include <vector>

#include "layout.hpp"

struct Tile {
  int k = 0;                // sets in the tile
  double len = 0;           // straight: items lie in [0, len]; periodic: the period
  std::vector<Item> items;
  bool periodic = false;    // left edges in [0, len); items may reach past len into the next copy
  bool paired = false;      // built from nesting pairs / spoon stacks (see pairs.hpp) before splitting
  int pool_mode = 0;        // legacy selector
  uint64_t pair_var = 0;    // composite matching priority variant (0 = deterministic greedy)
  size_t max_stack_sz = 0;  // 0 = auto, >0 = explicit max pieces per spoon/composite stack (e.g. 6 nimble, 16 full)
};

// Indices into `tiles` (straight tiles only, with repetition) of the best combination along the sheet.
std::vector<int> choose_tiles(const Instance& inst, const std::vector<Tile>& tiles);
// Unique straight tile indices whose shortest combination reaches at least `target_sets` sets.
std::vector<int> target_tiles(const std::vector<Tile>& tiles, int target_sets);
// Best layout from straight tiles, optionally after m copies of one periodic tile; empty if none fits.
// periodic_copies (optional) receives m (0: straight tiles only).
std::vector<Item> assemble_tiles(const Instance& inst, const std::vector<Tile>& tiles, int* periodic_copies = nullptr);
// Re-wraps a periodic layout (items shifted by multiples of `period`, which keeps it feasible) so that
// it starts where the fewest items stick out; returns the resulting extent max x1 - min x0.
double rewrap_min_extent(const Instance& inst, std::vector<Item>& items, double period);
// Bản vẽ đủ (ít nhất) target_sets bộ ghép từ các khối, ngắn nhất có thể, được phép dài hơn inst.L (để ép tấm).
// *len = chiều dài; rỗng nếu không ghép được.
std::vector<Item> assemble_over(const Instance& inst, const std::vector<Tile>& tiles, int target_sets, double* len);
// --noi 1: ghép khối tốt hơn. Thử nhiều tổ hợp và thứ tự khối cho target_sets bộ (được dư bộ, mảnh dư ở đuôi bị bỏ),
// rồi dồn từng mảnh sang trái để khít chỗ nối. Trả bản ngắn nhất, *len = chiều dài (có thể > inst.L); rỗng nếu không có.
std::vector<Item> assemble_target(const Instance& inst, const std::vector<Tile>& tiles, int target_sets, double* len,
                                  double giay = 1.0, double stop_len = 0.0);
// assemble_tiles rồi thử thêm từng bộ bằng assemble_target: không bao giờ ít bộ hơn assemble_tiles hay assemble_over.
std::vector<Item> assemble_noi(const Instance& inst, const std::vector<Tile>& tiles, double giay = 1.0);
