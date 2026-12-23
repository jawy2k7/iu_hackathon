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

// Tỷ lệ diện tích của các mảnh lớn nằm dài (rộng >= 1,8 lần cao): càng cao thì xếp theo hàng càng lợi.
double row_share(const Instance& inst, const std::vector<int>& types);

struct RowOpts {
  bool flip = false;  // mảnh nào cũng được xoay 180 độ riêng (tu_do, manh_180), luyện kim tự chọn chiều từng mảnh
  double big = 0.25;  // mảnh có diện tích từ chừng này lần mảnh lớn nhất thì vào luyện kim, nhỏ hơn thì chèn sau
  int look = 3;       // mỗi mảnh xét chừng này hàng phía dưới
  double rest = 1.0;  // các mảnh để chèn sau chiếm tối đa chừng này phần diện tích; nhiều hơn thì cho cả mảnh nhỏ hơn vào
  double slim = 9.0;  // mảnh có cạnh dài từ chừng này lần cạnh dài nhất cũng vào luyện kim, dù diện tích nhỏ
  double tall = 2.0;  // mảnh cao hơn chừng này lần rộng cũng để chèn sau
};

// Hình các mảnh và bản xếp ngắn nhất, dùng chung cho các luồng cùng luyện kim một đơn.
struct RowShared;
std::shared_ptr<RowShared> share_rows();

// Các luồng gọi với cùng `sh` thì hợp tác: luồng nào xếp vừa ở chiều dài ngắn hơn thì các luồng kia đi tiếp từ bản đó.
RowStack stack_rows(const Instance& inst, const std::vector<int>& types, uint64_t seed, Deadline dl, const RowOpts& ro = {},
                    RowShared* sh = nullptr);
