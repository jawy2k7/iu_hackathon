// Dựng bản vẽ theo hàng: mảnh lớn xếp thành hàng ngang, mỗi mảnh thả xuống tới khi chạm,
// rồi tráo mảnh giữa các hàng bằng luyện kim. Dùng khi mọi mảnh chỉ được dời (tọa độ khuôn axis[] đã có sẵn).
#pragma once
#include <cstdint>
#include <memory>
#include <vector>

#include "search.hpp"

struct RowStack {
  std::vector<Item> items;  // chỉ các mảnh lớn
  std::vector<int> rest;    // loại của từng mảnh còn lại (nhỏ hoặc dựng đứng)
  double len = 0;           // chiều dài đang xếp vừa khổ
  long long evals = 0;
  double table_s = 0;       // giây lấy hình các mảnh
};

// Phần diện tích của các mảnh lớn nằm dài (rộng >= 1,8 lần cao; càng nhiều thì xếp theo hàng càng lợi) và của các mảnh
// nhỏ hơn `big` lần mảnh lớn nhất (càng nhiều thì càng khó chèn vào chỗ trống giữa các hàng). turn: được đặt mảnh nằm lại.
struct PieceMix {
  double flat = 0, small = 0;
};
PieceMix piece_mix(const Instance& inst, const std::vector<int>& types, double big, bool turn);

struct RowOpts {
  bool flip = false;  // mảnh nào cũng được xoay 180 độ riêng (tu_do, manh_180), luyện kim tự chọn chiều từng mảnh
  bool upright = false;  // xoay tự do: mảnh lớn dựng đứng, hàng chạy theo khổ vải
  double big = 0.12;  // mảnh có diện tích từ chừng này lần mảnh lớn nhất thì vào luyện kim, nhỏ hơn thì chèn sau
  int look = 3;       // mỗi mảnh xét chừng này hàng phía dưới
  double rest = 1.0;  // các mảnh để chèn sau chiếm tối đa chừng này phần diện tích; nhiều hơn thì cho cả mảnh nhỏ hơn vào
  double slim = 9.0;  // mảnh có cạnh dài từ chừng này lần cạnh dài nhất cũng vào luyện kim, dù diện tích nhỏ
  double max_table = 1e18;  // giây tối đa để lấy hình các mảnh; quá mức này thì bỏ cách xếp theo hàng
  double tall = 2.0;  // mảnh cao hơn chừng này lần rộng cũng để chèn sau
  bool lanes = false;       // bản đầu dựng theo làn (lan.hpp); nẹp dài, mảnh cong cũng vào hàng và mảnh nào cũng được quay 90 độ
  double lane_part = 0.5;   // phần thời gian dành cho bước dựng theo làn, còn lại luyện kim đi tiếp từ bản đó
  double lane_noise = 0.01; // xê dịch năng suất các làn để mỗi luồng ra một nghiệm khác nhau (luồng đầu không xê dịch)
  bool lane_mix = false;    // cho cài các làn vào nhau (bó)
  double lane_slim = 6.0;   // dài hơn chừng này lần rộng là nẹp
  double goal = 0;          // > 0: cả bản vẽ chỉ cần ngắn tới mức này (mm); mảnh lớn đủ ngắn để chèn nốt mảnh nhỏ thì dừng ngay
};

// Hình các mảnh và bản xếp ngắn nhất, dùng chung cho các luồng cùng luyện kim một đơn.
struct RowShared;
std::shared_ptr<RowShared> share_rows();

// Các luồng gọi với cùng `sh` thì hợp tác: luồng nào xếp vừa ở chiều dài ngắn hơn thì các luồng kia đi tiếp từ bản đó.
RowStack stack_rows(const Instance& inst, const std::vector<int>& types, uint64_t seed, Deadline dl, const RowOpts& ro = {},
                    RowShared* sh = nullptr);
