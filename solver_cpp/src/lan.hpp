// Dựng bản đầu theo LÀN: tấm vải chia thành vài làn chạy dọc chiều dài, mỗi làn là một chuỗi mảnh đứng sát nhau, xen kẽ hai khuôn.
// Quy hoạch tuyến tính (sinh cột bằng bài toán cái túi trên khổ vải) chọn bộ làn vừa khít khổ, rồi tìm kiếm cục bộ thứ tự khối và làn.
// Luyện kim hàng (hang.cpp) khó tự tìm ra các bộ khít này vì phải đổi nhiều mảnh cùng lúc; nó đi tiếp từ bản dựng ở đây.
#pragma once
#include <cstdint>
#include <vector>

#include "search.hpp"

// Các khuôn mảnh trong hệ trục của luyện kim hàng: trục ngang là khổ vải, trục đứng là chiều dài vải (mảnh thả dọc theo trục đứng).
struct LaneInput {
  int n = 0;                       // số khuôn
  const int16_t* const* mid = nullptr;  // mid[a * n + b]: ô giữa của bảng độ cao b thả lên a, tính bằng 1/16 mm
  double cell = 2.0;               // bước ngang của bảng (mm)
  double width = 0;                // khổ vải, kể cả một khe
  std::vector<int> kind, flip;     // loại của khuôn; khuôn xoay thêm 180 độ
  std::vector<float> w, y0, y1;    // bề rộng kể cả khe; đáy và đỉnh theo trục đứng
  std::vector<int> need;           // số mảnh phải xếp của mỗi loại
  double goal = 0;                 // > 0: dừng ngay khi dựng được bản ngắn tới mức này (mm)

  float height(int a, int b, float dc) const {  // b cao hơn a ít nhất chừng này khi tâm khung lệch ngang dc
    return 0.0625f * static_cast<float>(mid[static_cast<size_t>(a) * n + b][static_cast<int>(dc / static_cast<float>(cell) + 4096.5f) - 4096]);
  }
};

struct LanePiece {
  int shape;
  float x, y;  // tâm khung theo trục ngang, gốc mảnh theo trục đứng
  float front = 0;  // làn đang cao tới đâu lúc thả mảnh này
};

struct LaneLayout {
  std::vector<LanePiece> items;  // theo thứ tự thả; rỗng nếu không dựng được
  double len = 1e300;            // chiều dài vải đã dùng
  double bound = 0;              // chiều dài theo quy hoạch tuyến tính
  long long tries = 0;
};

// mixed: ghép thêm các bó gồm nhiều làn cùng chu kỳ lấn vào nhau.
LaneLayout build_lanes(const LaneInput& in, uint64_t seed, double noise, Deadline dl, bool mixed = false);
