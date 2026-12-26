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
  bool has_spoon = false;                 // true if curved-strip spoon-stacks were created
  std::vector<std::vector<Part>> parts;   // parts[c - n_orig]: original pieces of composite type c
  std::vector<double> gain;               // bounding-box efficiency gain of each composite
  std::vector<char> is_filler;            // 1 if composite was built by concave-notch filler pairing
};

// Composites: spoon-stacks of deeply concave strips (when spoon=true), pairs among the largest piece
// types, cavity-filling pairs, and (max_parts > 2) further merges, while the result fills its
// bounding box better by at least min_gain. Stops creating composites after budget_s seconds.
// `inst` must be preprocessed. max_types: number of largest types paired with each other.
Pairing make_pairs(const Instance& inst, const PrepParams& pp, double min_gain = 0.05, int max_parts = 2,
                   double budget_s = 2.0, bool spoon = true, int max_types = 8, bool only_spoon = false);
// Item types for n_sets sets: largest groups first, then best gain, then single pieces.
// variant == 0 uses deterministic greedy order; variant > 0 perturbs composite priorities.
// max_stack_sz == 0 uses auto ((pr.has_spoon && variant >= 2) ? 6 : 1000); > 0 sets explicit cap.
std::vector<int> pair_pool(const Pairing& pr, int n_sets, uint64_t variant = 0, size_t max_stack_sz = 0);
// Legacy mode wrapper (compatibility).
std::vector<int> pair_pool_mode(const Pairing& pr, int n_sets, int mode, uint64_t seed = 1);
// Replaces composite items by their parts (original types, exact relative poses).
std::vector<Item> expand_pairs(const Pairing& pr, const std::vector<Item>& items);

// Gom mảnh dài mà mỏng (cạp cong, nẹp, viền, mảnh hình nêm), kể cả khác cỡ, thành các chồng lồng khít để xếp như một mảnh lớn.
struct StackOpts {
  double big = 0.35;    // gom mảnh nhỏ hơn chừng này lần mảnh lớn nhất,
  double post = 4;      // và thanh đứng cao hơn chừng này lần rộng (không nằm vừa hàng nào)
  double slim = 5;      // chỉ gom mảnh có bình phương cạnh dài từ chừng này lần diện tích
  double least = 100;   // cạnh dài từ chừng này (mm)
  double fit = 0.75;    // hai mảnh cạnh nhau trong chồng phải lấp ít nhất chừng này phần chỗ chúng chiếm
  double even = 0.88;   // mảnh ngắn hơn chừng này lần mảnh dài nhất của chồng thì để sang chồng khác
  double wide = 250;    // chồng theo chiều dài vải rộng khoảng chừng này (mm)
  double high = 110;    // chồng theo khổ vải cao khoảng chừng này (mm), cỡ một hàng mảnh lớn
};
// Thêm các chồng vào `pr` (chỉ dùng khi mọi mảnh bị khóa góc 0) và trả về danh sách mảnh cho số lượng `cnt`.
std::vector<int> stack_pool(Pairing& pr, const std::vector<int>& cnt, const PrepParams& pp, const StackOpts& so);

// Ghép hai mảnh đứng cạnh nhau, khấc cài vào nhau nên hai khung bao gối lên nhau, thành một mảnh: luyện kim hàng chỉ nối đuôi các
// khung nên không tự làm được. Chỉ xét mảnh lẻ to từ `least` lần mảnh lớn nhất, cặp dài tối đa `widest` mm, phần gối lên nhau lợi hơn
// `gain` lần diện tích hai mảnh. Thêm các cặp vào `pr`, trả về danh sách mảnh mới (chỉ dùng khi mọi mảnh bị khóa góc 0).
std::vector<int> side_pairs(Pairing& pr, const std::vector<int>& pool, const PrepParams& pp, double least, double gain = 0.05, double widest = 600);
