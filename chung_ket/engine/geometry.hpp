// Hình học cho lõi giác: làm sạch đa giác, chia thành các phần lồi, và NFP của hai phần lồi.
//
// Mỗi chi tiết được tách thành các phần lồi. Hai chi tiết chồng nhau khi và chỉ khi có một cặp phần lồi chồng nhau.
// Với hai phần lồi A (đứng yên) và B (đặt lệch d so với A), tập các d làm chúng chồng nhau là một đa giác lồi (NFP).
// Đa giác đó được lưu thành các nửa mặt phẳng n·d < c, nên "lún sâu bao nhiêu" chỉ là min(c - n·d).
#pragma once
#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <vector>

namespace geo {

struct Vec {
  double x = 0, y = 0;
};
inline Vec operator+(Vec a, Vec b) { return {a.x + b.x, a.y + b.y}; }
inline Vec operator-(Vec a, Vec b) { return {a.x - b.x, a.y - b.y}; }
inline double cross(Vec a, Vec b) { return a.x * b.y - a.y * b.x; }
inline double dot(Vec a, Vec b) { return a.x * b.x + a.y * b.y; }
inline double cross3(Vec o, Vec a, Vec b) { return cross(a - o, b - o); }

using Ring = std::vector<Vec>;

inline double signed_area(const Ring& r) {
  double s = 0;
  for (size_t i = 0, n = r.size(); i < n; ++i) s += cross(r[i], r[(i + 1) % n]);
  return s / 2;
}

struct Box {
  double x0 = 1e18, y0 = 1e18, x1 = -1e18, y1 = -1e18;
  void add(Vec p) {
    x0 = std::min(x0, p.x), y0 = std::min(y0, p.y);
    x1 = std::max(x1, p.x), y1 = std::max(y1, p.y);
  }
};
inline Box box_of(const Ring& r) {
  Box b;
  for (Vec p : r) b.add(p);
  return b;
}

// Bỏ đỉnh trùng và đỉnh nằm giữa đoạn thẳng, đưa về ngược chiều kim đồng hồ.
inline Ring clean(Ring r) {
  bool changed = true;
  while (changed && r.size() > 3) {
    changed = false;
    for (size_t i = 0; i < r.size() && r.size() > 3; ++i) {
      const size_t n = r.size();
      const Vec a = r[(i + n - 1) % n], b = r[i], c = r[(i + 1) % n];
      const Vec ab = b - a, bc = c - b;
      const double lab = std::hypot(ab.x, ab.y), lbc = std::hypot(bc.x, bc.y);
      const bool same = lab < 1e-7;
      const bool straight = std::fabs(cross(ab, bc)) <= 1e-9 * lab * lbc && dot(ab, bc) > 0;
      if (same || straight) {
        r.erase(r.begin() + i);
        --i;
        changed = true;
      }
    }
  }
  if (signed_area(r) < 0) std::reverse(r.begin(), r.end());
  return r;
}

// Lấp các chỗ lõm nông hơn `tol` để còn ít phần lồi. Kết quả luôn bao trùm đa giác gốc, nên hết chồng trên bản
// rút gọn thì cũng hết chồng trên bản gốc.
inline Ring fill_shallow(const Ring& src, double tol) {
  const int n = (int)src.size();
  std::vector<int> idx(n);
  for (int i = 0; i < n; ++i) idx[i] = i;
  while (idx.size() > 3) {
    const int m = (int)idx.size();
    int best = -1;
    double best_d = tol;
    for (int i = 0; i < m; ++i) {
      const int ia = idx[(i + m - 1) % m], ib = idx[i], ic = idx[(i + 1) % m];
      const Vec a = src[ia], b = src[ib], c = src[ic];
      if (cross3(a, b, c) >= 0) continue;  // chỉ bỏ đỉnh lõm
      const Vec e = c - a;
      const double len = std::hypot(e.x, e.y);
      if (len < 1e-9) continue;
      double dev = 0;
      for (int k = (ia + 1) % n; k != ic; k = (k + 1) % n) dev = std::max(dev, std::fabs(cross(e, src[k] - a)) / len);
      if (dev >= best_d) continue;
      bool clear = true;
      for (int k = 0; k < m && clear; ++k) {
        const int q = idx[k];
        if (q == ia || q == ib || q == ic) continue;
        const Vec v = src[q];
        if (cross3(a, c, v) >= -1e-9 && cross3(c, b, v) >= -1e-9 && cross3(b, a, v) >= -1e-9) clear = false;
      }
      if (clear) best_d = dev, best = i;
    }
    if (best < 0) break;
    idx.erase(idx.begin() + best);
  }
  Ring r;
  for (int i : idx) r.push_back(src[i]);
  return clean(r);
}

// Cắt tai thành tam giác rồi gộp lại (Hertel - Mehlhorn). Đa giác phải đơn và ngược chiều kim đồng hồ.
inline std::vector<Ring> convex_parts(const Ring& poly) {
  const int n = (int)poly.size();
  std::vector<std::vector<int>> parts;
  std::vector<int> idx(n);
  for (int i = 0; i < n; ++i) idx[i] = i;
  while (idx.size() > 3) {
    const int m = (int)idx.size();
    int best = -1;
    double best_q = -1;
    for (int i = 0; i < m; ++i) {
      const Vec a = poly[idx[(i + m - 1) % m]], b = poly[idx[i]], c = poly[idx[(i + 1) % m]];
      const double ar = cross3(a, b, c);
      if (ar <= 1e-12) continue;
      bool ear = true;
      for (int k = 0; k < m && ear; ++k) {
        if (k == i || k == (i + 1) % m || k == (i + m - 1) % m) continue;
        const Vec p = poly[idx[k]];
        if (cross3(a, b, p) >= 0 && cross3(b, c, p) >= 0 && cross3(c, a, p) >= 0) ear = false;
      }
      if (!ear) continue;
      const Vec d = c - a;
      const double q = ar / (dot(b - a, b - a) + dot(c - b, c - b) + dot(d, d));  // tránh tam giác dẹt
      if (q > best_q) best_q = q, best = i;
    }
    if (best < 0) {
      // Chỉ còn các đỉnh gần thẳng hàng: bỏ đỉnh ít diện tích nhất.
      double lo = 1e18;
      for (int i = 0; i < m; ++i) {
        const double ar = std::fabs(cross3(poly[idx[(i + m - 1) % m]], poly[idx[i]], poly[idx[(i + 1) % m]]));
        if (ar < lo) lo = ar, best = i;
      }
      if (lo > 1e-3) throw std::runtime_error("đa giác tự cắt, không chia được thành phần lồi");
      idx.erase(idx.begin() + best);
      continue;
    }
    parts.push_back({idx[(best + m - 1) % m], idx[best], idx[(best + 1) % m]});
    idx.erase(idx.begin() + best);
  }
  parts.push_back(idx);

  auto convex_at = [&](const std::vector<int>& p, int i) {
    const int m = (int)p.size();
    return cross3(poly[p[(i + m - 1) % m]], poly[p[i]], poly[p[(i + 1) % m]]) >= -1e-10;
  };
  bool merged = true;
  while (merged) {
    merged = false;
    int ba = -1, bb = -1;
    double longest = -1;
    std::vector<int> bm;
    for (size_t a = 0; a < parts.size(); ++a)
      for (size_t b = a + 1; b < parts.size(); ++b) {
        const auto &A = parts[a], &B = parts[b];
        for (size_t i = 0; i < A.size(); ++i)
          for (size_t j = 0; j < B.size(); ++j) {
            const int u = A[i], v = A[(i + 1) % A.size()];
            if (B[j] != v || B[(j + 1) % B.size()] != u) continue;
            std::vector<int> M;
            for (size_t k = 0; k < A.size(); ++k) M.push_back(A[(i + 1 + k) % A.size()]);          // v ... u
            for (size_t k = 2; k < B.size(); ++k) M.push_back(B[(j + k) % B.size()]);               // sau u, trước v
            const int m = (int)M.size();
            if (!convex_at(M, 0) || !convex_at(M, (int)A.size() - 1)) continue;
            (void)m;
            const Vec e = poly[v] - poly[u];
            const double len = dot(e, e);
            if (len > longest) longest = len, ba = (int)a, bb = (int)b, bm = M;
          }
      }
    if (ba >= 0) {
      parts[ba] = bm;
      parts.erase(parts.begin() + bb);
      merged = true;
    }
  }
  std::vector<Ring> out;
  for (auto& p : parts) {
    Ring r;
    for (int i : p) r.push_back(poly[i]);
    if (signed_area(r) > 1e-6) out.push_back(clean(r));
  }
  return out;
}

struct Half {
  double nx, ny, c;
};

// Các nửa mặt phẳng của tập d = (gốc B - gốc A) làm A và B+d chồng nhau, nới thêm `gap`.
inline std::vector<Half> nfp_convex(const Ring& A, const Ring& B, double gap) {
  std::vector<Half> h;
  auto support = [](const Ring& r, double nx, double ny) {
    double m = -1e18;
    for (Vec p : r) m = std::max(m, nx * p.x + ny * p.y);
    return m;
  };
  auto add = [&](double nx, double ny) {
    for (const Half& e : h)
      if (e.nx * nx + e.ny * ny > 1 - 1e-13) return;
    h.push_back({nx, ny, support(A, nx, ny) + support(B, -nx, -ny) + gap});
  };
  for (size_t i = 0; i < A.size(); ++i) {
    const Vec e = A[(i + 1) % A.size()] - A[i];
    const double l = std::hypot(e.x, e.y);
    add(e.y / l, -e.x / l);
  }
  for (size_t i = 0; i < B.size(); ++i) {
    const Vec e = B[(i + 1) % B.size()] - B[i];
    const double l = std::hypot(e.x, e.y);
    add(-e.y / l, e.x / l);
  }
  return h;
}

}  // namespace geo
