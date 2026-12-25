// Bảng độ cao: mảnh b thả thẳng xuống mảnh a thì dừng ở đâu, với mọi độ lệch ngang (lưới 2 mm). Dùng chung cho luyện kim hàng (hang.cpp),
// dựng theo làn (lan.cpp) và chèn mảnh nhỏ (chen.cpp). Chỉ dùng để dựng bản vẽ, va chạm vẫn thử bằng vector.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

#include "nfp.hpp"
#include "search.hpp"

constexpr double kStep = 2.0;    // bước lưới ngang (mm)
constexpr float kNone = -1e9f;
constexpr double kTablePad = 0.5;  // tính dư chừng này ô mỗi phía vì độ lệch ngang được làm tròn

// -ln(u) với u ngẫu nhiên trong (0, 1), tra bảng.
inline double minus_log(Rng& rng) {
  struct Values {
    float v[4096];
    Values() {
      for (int k = 0; k < 4096; ++k) v[k] = static_cast<float>(-std::log((k + 0.5) / 4096));
    }
  };
  static const Values t;
  return t.v[rng.next() >> 52];
}

struct Table {
  int n = 0;
  std::vector<int> flip, quarter;      // khuôn i xoay thêm 180, 90 độ là khuôn nào (-1: không được phép)
  std::vector<int> type, axis;         // loại mảnh và góc của khuôn
  std::vector<Box> box;                // khung bao theo gốc mảnh
  std::vector<float> w, y0, y1;        // bề rộng kể cả khe, đáy và đỉnh khung
  std::vector<int16_t> flat;           // độ cao tính bằng 1/16 mm, các cặp nối tiếp nhau
  std::vector<const int16_t*> mid;     // ô giữa của cặp (a, b)
  std::vector<int> half;               // khuôn là ảnh xoay 180 độ của khuôn này (-1: không có)

  // Độ cao của b khi thả lên a, pair = a * n + b. dc: tâm khung b trừ tâm khung a; |dc| phải nhỏ hơn tổng hai nửa bề rộng.
  float height(size_t pair, float dc) const {
    return 0.0625f * static_cast<float>(mid[pair][static_cast<int>(dc * static_cast<float>(1.0 / kStep) + 4096.5f) - 4096]);
  }
  // Hình của khuôn i; hình tròn thay bằng đa giác 24 cạnh bao ngoài.
  Poly outline(const Instance& inst, int i) const {
    const PieceType& p = inst.types[type[i]];
    if (!p.circle) return p.axis[axis[i]].pts;
    Poly v;
    for (int k = 0; k < 24; ++k) {
      const double g = (k + 0.5) * kPi / 12, r = p.radius / std::cos(kPi / 24);
      v.push_back({r * std::cos(g), r * std::sin(g)});
    }
    return v;
  }
  double centre(int i) const { return 0.5 * (box[i].x0 + box[i].x1); }
  int reach(int a, int b) const { return static_cast<int>(0.5 * (w[a] + w[b]) / kStep) + 1; }

  // Xoay cả hai mảnh 180 độ thì "b nằm trên a" thành "a' nằm trên b'" với cùng độ dời, nên cặp (b', a') dùng chung bảng với (a, b):
  // bảng nhỏ một nửa, đỡ tràn bộ nhớ đệm khi có mảnh hai chiều.
  size_t twin(int a, int b) const {
    return half[a] >= 0 && half[b] >= 0 ? static_cast<size_t>(half[b]) * n + half[a] : static_cast<size_t>(a) * n + b;
  }
  void find_halves(const Instance& inst) {
    half.assign(n, -1);
    for (int a = 0; a < n; ++a)
      for (int b = a; b < n && half[a] < 0; ++b) {
        const Poly p = outline(inst, a), q = outline(inst, b);
        if (half[b] >= 0 || p.size() != q.size()) continue;
        for (size_t s = 0; s < q.size() && half[a] < 0; ++s) {
          size_t k = 0;
          while (k < p.size() && std::fabs(p[k].x + q[(k + s) % q.size()].x) < 1e-9 && std::fabs(p[k].y + q[(k + s) % q.size()].y) < 1e-9) ++k;
          if (k == p.size()) half[a] = b, half[b] = a;
        }
      }
  }

  // Bảng của mọi cặp (a, b) với a cho trước.
  void build(const Instance& inst, int a) {
    std::vector<float> u;
    const Poly from = outline(inst, a);
    for (int b = 0; b < n; ++b) {
      if (twin(a, b) < static_cast<size_t>(a) * n + b) continue;
      const int R = reach(a, b);
      u.assign(2 * R + 1, kNone);
      const double shift = centre(b) - centre(a), pad = kGap + kTablePad * kStep;
      for (const auto& [p, q] : contact_curve(from, outline(inst, b))) {
        const Vec l = p.x <= q.x ? p : q, r = p.x <= q.x ? q : p;
        const double d = r.x - l.x;
        const int c0 = std::max(0, static_cast<int>(std::ceil((l.x + shift - pad) / kStep)) + R);
        const int c1 = std::min(2 * R, static_cast<int>(std::floor((r.x + shift + pad) / kStep)) + R);
        // Hai chặn trên của chỗ chạm: khe là hình vuông quanh cạnh (sát ở hai đầu cạnh), hoặc cạnh kéo dài vô hạn (sát ở cạnh nghiêng).
        const double m = d < 1e-9 ? 0 : (r.y - l.y) / d, off = std::fabs(m) * kTablePad * kStep + kGap * std::sqrt(1 + m * m);
        for (int c = c0; c <= c1; ++c) {
          const double x = (c - R) * kStep - shift;
          auto at = [&](double s) {
            s = std::clamp(s, l.x, r.x);
            return d < 1e-9 ? std::max(l.y, r.y) : l.y + (r.y - l.y) * (s - l.x) / d;
          };
          double y = std::max(at(x - pad), at(x + pad)) + kGap;
          if (d >= 1e-9) y = std::min(y, l.y + m * (x - l.x) + off);
          u[c] = std::max(u[c], static_cast<float>(y));
        }
      }
      int16_t* to = const_cast<int16_t*>(mid[static_cast<size_t>(a) * n + b]) - R;
      for (size_t c = 0; c < u.size(); ++c) to[c] = static_cast<int16_t>(std::ceil(std::clamp(u[c] * 16.0f, -32000.0f, 32000.0f)));
    }
  }
};
