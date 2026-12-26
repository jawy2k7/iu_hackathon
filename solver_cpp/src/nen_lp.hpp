// Nén cả bản vẽ: mọi mảnh cùng dời (và xoay nhẹ) một lúc để bản vẽ ngắn nhất, giữ nguyên thế đứng cạnh nhau.
// Mỗi vòng thay các cặp mảnh gần nhau bằng đường thẳng ngăn giữa chúng, được một bài quy hoạch tuyến tính, và giải đúng tối ưu
// bằng phương pháp điểm trong. Mảnh chỉ chạm mảnh ở gần nên ma trận có dạng dải khi sắp mảnh theo chiều dài: vài chục mili giây một bài.
// nen_xoay.hpp giải cùng bài đó bằng quét lặp, nhanh với vài mảnh nhưng chưa tới tối ưu khi mảnh kê nhau thành chuỗi dài.
#pragma once
#include "layout.hpp"
#include "search.hpp"  // Deadline

struct NenLpParams {
  bool rotate = false;    // cho xoay nhẹ
  double cap_deg = 8.0;   // độ lệch canh sợi tối đa so với 0/90/180/270 (>= 45: không giới hạn)
  int max_it = 60;        // số vòng tuyến tính hóa
  double tr = 2.0;        // mỗi vòng một mảnh dời tối đa chừng này theo mỗi trục (mm); chỉ dời, không xoay: gấp đôi
  double enough = 0.02;   // ba vòng liền rút được ít hơn chừng này (mm) thì dừng
  double goal = 0;        // > 0: đủ ngắn tới mức này (mm) thì dừng ngay
  double limit = 0;       // > 0: T được phép còn chồng nhẹ; gỡ chồng trước, chỉ nhận bản sạch ngắn hơn mức này
};

// true: T sạch va chạm và ngắn hơn trước (T còn chồng: ngắn hơn limit). false: T giữ nguyên. Không nhận bản vẽ tuần hoàn.
bool nen_lp(Layout& T, const NenLpParams& np, Deadline dl);
