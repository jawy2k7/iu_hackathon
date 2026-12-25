// Chèn mảnh nhỏ vào một bản chỉ có mảnh lớn (đã nén). Các mảnh được sắp từ đầu vải tới cuối vải, mảnh nhỏ chen vào chỗ bất kỳ của thứ tự đó
// rồi đẩy các mảnh đứng sau nếu vướng. Với mỗi khuôn, quét hết mọi chỗ chen và mọi vị trí ngang (lưới 2 mm) thì biết ngay bản vẽ dài thêm bao
// nhiêu, nên lần chèn nào cũng chọn được chỗ tốt nhất của cả bản vẽ (khoảng 0,1 mili giây một khuôn).
#pragma once
#include <cstdint>
#include <vector>

#include "bang_cao.hpp"

struct DropPiece {
  int shape;
  float x, y;  // tâm khung theo khổ vải, gốc mảnh theo chiều dài
};

// small: khuôn của từng mảnh phải chèn. Chèn hết một lượt rồi tháo ra chèn lại từng nhóm tới hạn dl, dừng ngay khi bản vẽ không dài hơn `big`.
// Trả bản ngắn nhất, *len là chiều dài; hai mảnh lớn móc vào nhau có thể chồng nhẹ. Rỗng nếu có mảnh không đặt được.
std::vector<DropPiece> drop_small(const Table& T, double width, const std::vector<DropPiece>& big, const std::vector<int>& small, uint64_t seed,
                                  Deadline dl, double* len, long long* tries);
