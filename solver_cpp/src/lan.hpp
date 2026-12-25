// Dựng bản đầu theo LÀN: tấm vải chia thành vài làn chạy dọc chiều dài, mỗi làn là một chuỗi mảnh đứng sát nhau, xen kẽ hai khuôn.
// Quy hoạch tuyến tính (sinh cột bằng bài toán cái túi trên khổ vải) chọn bộ làn vừa khít khổ, rồi tìm kiếm cục bộ thứ tự khối và làn.
// Luyện kim hàng (hang.cpp) khó tự tìm ra các bộ khít này vì phải đổi nhiều mảnh cùng lúc; nó đi tiếp từ bản dựng ở đây.
#pragma once
#include <cstdint>
#include <memory>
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

struct LanePlan;   // phần tính một lần cho mọi lượt dựng của một đơn: các làn, các bó và lời giải quy hoạch
struct LaneState;  // cách chia làn của một bản đã dựng, để lượt sau sửa tiếp từ đó

struct LaneLayout {
  std::vector<LanePiece> items;  // theo thứ tự thả; rỗng nếu không dựng được
  double len = 1e300;            // chiều dài vải đã dùng
  double bound = 0;              // chiều dài theo quy hoạch tuyến tính
  long long tries = 0;
  std::shared_ptr<const LaneState> state;
};

struct LaneStyle {
  bool mixed = false;  // ghép thêm các bó gồm nhiều làn cùng chu kỳ lấn vào nhau (lâu gấp mười, 0,2 tới 2 giây)
  double block = 0;    // > 0: trừ vào năng suất của làn phần vải phí ở hai đầu răng cưa, coi mỗi khối dài chừng này (mm)
  double stagger = 0;  // hai khuôn của một làn được lệch nhau ngang tới chừng này lần bề dài mảnh (luôn được ít nhất 60 mm): xếp so le, đầu to lọt vào eo mảnh kề
};
// Rỗng nếu có loại mảnh không vừa khổ.
std::shared_ptr<const LanePlan> plan_lanes(const LaneInput& in, const LaneStyle& style, Deadline dl);

// noise: xê dịch năng suất các bó chừng này để mỗi lượt bắt đầu từ một lời giải khác. from: sửa tiếp bản này thay vì bắt đầu lại,
// trả bản tốt nhất gặp được sau khi đã rời bản cũ.
LaneLayout build_lanes(const LaneInput& in, const std::shared_ptr<const LanePlan>& plan, uint64_t seed, double noise, Deadline dl,
                       const LaneState* from = nullptr);
