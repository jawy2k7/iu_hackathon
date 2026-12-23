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
};

// Tỷ lệ diện tích của các mảnh lớn nằm dài (rộng >= 1,8 lần cao): càng cao thì xếp theo hàng càng lợi.
double row_share(const Instance& inst, const std::vector<int>& types);

// Bản xếp hàng ngắn nhất mà các luồng cùng tìm được (cùng một danh sách mảnh).
struct RowShare {
  std::mutex m;
  std::atomic<double> len{1e18};
  std::vector<std::vector<int>> rows;  // loại của từng mảnh, theo hàng
  std::vector<int> split;
};

RowStack stack_rows(const Instance& inst, const std::vector<int>& types, uint64_t seed, Deadline dl, RowShare* share = nullptr);
