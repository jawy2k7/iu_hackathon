// Lập một bản vẽ cho đơn hàng nhiều cỡ: số bộ mỗi cỡ cho sẵn, tìm chiều dài ngắn nhất.
#pragma once
#include <cstdint>
#include <vector>

#include "layout.hpp"

// nest so-do <don.json> <ra.json> [--time S] [--threads N] [--seed K] [--quiet]
int so_do_main(int argc, char** argv);

// Xếp khối k bộ của đề `thi` (góc tự do, lệch canh sợi tối đa max_tilt độ) trong `giay` giây với `luong` luồng.
// tu_ban_cu != nullptr: ép tiếp bản đó. ra: mảnh theo khung của `thi`, hình gốc nằm trong [0, dai].
// dich > 0: dừng ngay khi bản vẽ ngắn tới mức này. lan: số luồng trong mỗi 4 luồng dựng bản đầu theo làn (lan.hpp).
// lp: nén cả bản vẽ bằng quy hoạch tuyến tính (nen_lp.hpp) xen giữa các lượt ép. nhieu (cần lan và lp): mọi luồng dựng liên tiếp nhiều
// bản ngắn, dồn giờ cho các bản đứng đầu.
// Trả false nếu không có bản qua kiểm tra chính xác; có thể ném lỗi.
bool pack_block(const Instance& thi, int k, double giay, int luong, uint64_t seed, double max_tilt,
                const std::vector<Item>* tu_ban_cu, std::vector<Item>& ra, double& dai, double sat = 0.0, double dai_khoi = 0.0,
                double dich = 0.0, int lan = 0, bool lp = false, bool nhieu = false);
