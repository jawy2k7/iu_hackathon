// Dựng bản vẽ theo hàng: mảnh lớn xếp thành hàng ngang, mỗi mảnh thả xuống tới khi chạm (NFP vector),
// rồi tráo mảnh giữa các hàng bằng luyện kim. Dùng khi mọi mảnh chỉ được dời (tọa độ khuôn axis[] đã có sẵn).
#pragma once
#include <atomic>
#include <cstdint>
#include <mutex>
#include <vector>

#include "search.hpp"

struct RowStack {
  std::vector<Item> items;  // chỉ các mảnh lớn
  std::vector<int> rest;    // loại của từng mảnh còn lại (nhỏ hoặc dựng đứng)
  double len = 0;           // chiều dài đang xếp vừa khổ
  long long evals = 0;
  double table_s = 0;       // giây dựng bảng độ cao
};

// Tỷ lệ diện tích của các mảnh lớn nằm dài (rộng >= 1,8 lần cao): càng cao thì xếp theo hàng càng lợi.
double row_share(const Instance& inst, const std::vector<int>& types);

// Bản xếp hàng ngắn nhất mà các luồng cùng tìm được (cùng một danh sách mảnh).
struct RowShare {
  struct Gene {  // một cách xếp trong quần thể của thuật toán di truyền
    std::vector<std::vector<int>> rows;
    std::vector<int> split;
    double area = 0;  // điểm cao × chiều dài: nhỏ hơn thì khít hơn, so được giữa các chiều dài
  };
  std::vector<Gene> pop;
  std::mutex m;
  std::atomic<double> len{1e18};
  std::vector<std::vector<int>> rows;  // loại của từng mảnh, theo hàng
  std::vector<int> split;
};

struct RowOpts {
  bool flip = false;  // mảnh nào cũng được xoay 180 độ riêng (tu_do, manh_180), luyện kim tự chọn chiều từng mảnh
  double big = 0.25;  // mảnh có diện tích từ chừng này lần mảnh lớn nhất thì vào luyện kim, nhỏ hơn thì chèn sau
  double tall = 2.0;  // mảnh cao hơn chừng này lần rộng cũng để chèn sau
  int pop = 0;        // > 0: di truyền, quần thể chừng này cách xếp chung cho các luồng (cần RowShare)
  double child = 0.04;  // di truyền: phần thời gian luyện kim cho mỗi con lai
  int look = 3;       // mỗi mảnh xét chừng này hàng phía dưới (tối đa 8)
};

RowStack stack_rows(const Instance& inst, const std::vector<int>& types, uint64_t seed, Deadline dl, const RowOpts& ro = {},
                    RowShare* share = nullptr);
