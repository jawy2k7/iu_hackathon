// Ép cả tấm: rút bản vẽ n+1 bộ dài hơn tấm vải cho tới khi vừa, mỗi luồng ép một đoạn.
#pragma once
#include <cstdint>
#include <mutex>
#include <utility>
#include <vector>

#include "layout.hpp"
#include "search.hpp"

// Bản vẽ chung cho bước "mỗi luồng ép một đoạn". Các đoạn ở xa nhau không ảnh hưởng nhau, nên phần rút được
// của các luồng cộng dồn. Khi ghi kết quả: nếu mảnh liên quan đã bị luồng khác đổi thì bỏ kết quả đó.
struct Marker {
  std::mutex m;
  std::vector<Item> items;
  std::vector<int> ver;        // tăng khi mảnh bị xếp lại (không tính dồn nguyên khối)
  std::vector<char> busy;      // mảnh đang được một luồng dùng
  double strip = 0;
  int tries = 0, wins = 0, stale = 0;
  double gain = 0;
  double goal = 0;             // > 0: dừng ngay khi strip <= goal
  double p_thua = 0;           // xác suất chọn đoạn thưa nhất trong 4 đoạn ngẫu nhiên
  std::vector<std::pair<double, double>> vet;  // (giây kể từ t0, chiều dài) sau mỗi lần rút được
  std::chrono::steady_clock::time_point t0 = std::chrono::steady_clock::now();
};

void window_worker(const Instance& inst, const SearchParams& P, uint64_t seed, Deadline dl, double w_lo, double w_hi,
                   double min_step, double p_end, Marker& M);

struct EpOpts {
  double win_lo = 0.8, win_hi = 2.0;  // bề rộng đoạn, tính theo mảnh dài nhất
  double p_end = 0.3;                 // xác suất chọn đoạn ở một trong hai đầu bản vẽ
  double p_thua = 0.5;                // xác suất chọn đoạn thưa (hay là chỗ nối khối)
  double step_mm = 1.0;               // bước ép nhỏ nhất
  int ni = 30, strikes = 1, pool = 3;
  int nen = 3;                        // luồng lẻ: nén QP có xoay (nen_xoay.hpp) sau mỗi lần ép được
  bool log = false;
};

// items: bản vẽ không chồng, dài hơn L. Trả true khi đã rút còn <= L. items luôn là bản ngắn nhất đạt được,
// *len là chiều dài của nó.
bool press_sheet(const Instance& inst, const SearchParams& P, const EpOpts& o, uint64_t seed, int threads, Deadline dl,
                 double L, std::vector<Item>& items, double* len);
