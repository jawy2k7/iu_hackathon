// Nén khối bằng dịch + xoay nhẹ đồng thời mọi mảnh (tuyến tính hóa tuần tự).
// Mỗi vòng: cặp cạnh gần nhau -> ràng buộc n.(q - p) >= khe với n là hướng gần nhất đang có,
// rồi giải QP nhỏ (Hildreth/PGS trên đối ngẫu) để co chiều dài P. Chỉ nhận bố cục mà phép thử
// va chạm chính xác của Layout nói là sạch, nên kết quả không bao giờ tệ hơn đầu vào.
#pragma once
#include "layout.hpp"
#include "search.hpp"  // Deadline

struct NenParams {
  double cap_deg = 90.0;  // độ lệch canh sợi tối đa so với 0/90/180/270 (>= 45: không giới hạn)
  bool rotate = true;     // false: chỉ dịch (để so sánh)
  int max_it = 60;        // số vòng tuyến tính hóa
  double tr = 12.0;       // bước dịch tối đa ban đầu (mm)
  int sweeps = 600;       // số lượt quét PGS tối đa mỗi QP
  double p_mass = 50.0;   // khối lượng của biến P trong QP (lớn: gần nghiệm LP hơn, chậm hơn)
  double limit = 0;       // > 0: T được phép còn chồng nhẹ; chỉ nhận nghiệm sạch có chiều dài < limit
  double min_strip = 0;   // > 0: không co ngắn hơn mức này (bảo vệ mảnh đã khóa)
  bool trace = false;
};

// Co T.strip (chu kỳ nếu tuần hoàn). T phải đang sạch va chạm; trả về true nếu ngắn hơn trước.
// Với np.limit > 0, T có thể còn vài cặp chồng nhẹ (bố cục co thất bại): gỡ chồng trước rồi mới nén;
// trả về false thì T giữ nguyên.
// fix (chỉ cho bản vẽ không tuần hoàn): 1 = mảnh đứng yên, 2 = mảnh dồn theo mép phải nguyên khối, 0 = mảnh tự do.
bool nen_xoay(Layout& T, const NenParams& np, Deadline dl, const std::vector<char>* fix = nullptr);
