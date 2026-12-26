#include "nen_xoay.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <limits>

#if defined(__AVX2__)
#include <immintrin.h>
#endif

namespace {

constexpr double kSlack = 1e-3;  // dư khe khi giải, để sai số QP không làm hỏng phép thử chính xác

struct Row {  // a.x >= b; tối đa 7 hệ số: (dx, dy, R*dtheta) của i, của j, và dP
  int i, j;   // -1 = không có
  double ai[3], aj[3], ap;
  double b, inv, lam;
};

// Ràng buộc khi mọi mảnh chỉ dời: n.(xj - xi) + ap * dP >= b. Mảnh không có biến thì trỏ vào ô 0 ở cuối mảng tọa độ.
struct Flat {
  int i, j;
  double nx, ny, ap, b, k, lam;  // k: hệ số bước chia bình phương độ dài hàng
  double* from;  // nhân tử gốc của ràng buộc này
};

// Bốn ràng buộc không chung mảnh nào và không đụng dP: chiếu cùng một lúc được.
struct alignas(32) Four {
  double nx[4], ny[4], b[4], k[4], lam[4];
  double* from[4];
  int i[4], j[4];
};

struct Body {
  Poly pts;  // hình tròn: đúng 1 điểm (tâm)
  std::vector<Box> eb;
  Box box;
  Vec c;
  double r = 0, R = 1;
  Placed g;
};

Box seg_box(Vec p, Vec q) { return {std::min(p.x, q.x), std::min(p.y, q.y), std::max(p.x, q.x), std::max(p.y, q.y)}; }

Body make_body(const Layout& T, const Item& it) {
  const PieceType& t = T.inst().types[it.type];
  Body b;
  Placed& g = b.g;
  transform_shape(t, it.pose, g);
  b.box = g.box;
  b.c = {it.pose.x, it.pose.y};
  if (t.circle) {
    b.pts = {b.c};
    b.r = t.radius;
  } else {
    b.pts = placed_pts(g);
  }
  const size_t n = b.pts.size();
  b.eb.resize(n);
  double m = 0;
  for (size_t k = 0; k < n; ++k) {
    b.eb[k] = seg_box(b.pts[k], b.pts[k + 1 == n ? 0 : k + 1]);
    m += norm(b.pts[k] - b.c);
  }
  b.R = std::max(1.0, m / static_cast<double>(n));
  return b;
}

Vec to_seg(Vec p, Vec a, Vec b) {  // vector từ p tới điểm gần nhất trên đoạn ab
  const Vec d = b - a;
  const double l = norm2(d);
  const double t = l > 0 ? std::clamp(dot(p - a, d) / l, 0.0, 1.0) : 0.0;
  return a + d * t - p;
}

struct Problem {
  std::vector<Body> body;
  std::vector<Row> rows;
  std::vector<double> x;  // 3n + 1
  int n = 0;
  std::vector<size_t> nearb;  // đệm của pair_rows (tránh cấp phát lại)
  const std::vector<char>* fix = nullptr;

  int side(int i) const { return fix && i >= 0 ? (*fix)[i] : 0; }

  void push(Row r) {
    if (const int s = side(r.i)) {  // mảnh cố định không có biến; mảnh bên phải dời đúng bằng dP
      if (s == 2) r.ap += r.ai[0];
      r.i = -1;
    }
    if (const int s = side(r.j)) {
      if (s == 2) r.ap += r.aj[0];
      r.j = -1;
    }
    double s = r.ap * r.ap * inv_mp;
    for (int k = 0; k < 3; ++k) s += (r.i >= 0 ? r.ai[k] * r.ai[k] : 0.0) + (r.j >= 0 ? r.aj[k] * r.aj[k] : 0.0);
    if (s < 1e-12) return;
    r.inv = 1.0 / s;
    r.lam = 0;
    rows.push_back(r);
  }
  double inv_mp = 1.0;
  std::vector<Vec> nrms;  // hướng của các ràng buộc đã có giữa cặp đang xét

  // Độ dời ngắn nhất (dò 16 hướng) đưa B + o ra khỏi A; {0, 0} nếu không chồng.
  Vec escape(const Placed& a, const Placed& b, Vec o, double max_d) const {
    Placed t;
    auto hit = [&](Vec e) {
      translated(b, o.x + e.x, o.y + e.y, t);
      return conflict(a, t, 0.3 * kGap);
    };
    if (!hit({0, 0})) return {0, 0};
    double best = max_d;
    Vec out{0, 0};
    for (int k = 0; k < 16; ++k) {
      const Vec d{std::cos(k * kPi / 8), std::sin(k * kPi / 8)};
      if (hit(d * best)) continue;
      double lo = 0, hi = best;
      while (hi - lo > 0.05) {
        const double m = 0.5 * (lo + hi);
        (hit(d * m) ? lo : hi) = m;
      }
      best = hi;
      out = d * hi;
    }
    return out;
  }

  // Ràng buộc giữa thân i và thân j dịch thêm s*P theo x.
  void pair_rows(int i, int j, int s, double P, double reach, bool rot, bool repair = false) {
    const Body &A = body[i], &B = body[j];
    const double sh = s * P;
    const double G = kGap + kSlack + A.r + B.r;
    const Box bb{B.box.x0 + sh, B.box.y0, B.box.x1 + sh, B.box.y1};
    if (!boxes_overlap(inflate(A.box, kGap + reach), bb)) return;
    // Gỡ chồng: hướng gần nhất lấy ở vị trí ảo đã dời B thêm `e` cho hết chồng, còn b tính theo vị trí thật.
    const Vec e_v = repair ? escape(A.g, B.g, {sh, 0}, reach) : Vec{0, 0};
    const size_t first = rows.size();
    const size_t na = A.pts.size(), nb = B.pts.size();
    const double gr = G + reach;
    nrms.clear();
    nearb.clear();
    for (size_t v = 0; v < nb; ++v) {
      const Box e{B.eb[v].x0 + sh, B.eb[v].y0, B.eb[v].x1 + sh, B.eb[v].y1};
      if (boxes_overlap(inflate(A.box, gr), e)) nearb.push_back(v);
    }
    for (size_t u = 0; u < na; ++u) {
      const Box ea = inflate(A.eb[u], gr);
      if (!boxes_overlap(ea, bb)) continue;
      const Vec p0 = A.pts[u], p1 = A.pts[u + 1 == na ? 0 : u + 1];
      for (size_t v : nearb) {
        if (!boxes_overlap(ea, {B.eb[v].x0 + sh, B.eb[v].y0, B.eb[v].x1 + sh, B.eb[v].y1})) continue;
        const Vec o = Vec{sh, 0} + e_v;
        const Vec q0 = B.pts[v] + o, q1 = B.pts[v + 1 == nb ? 0 : v + 1] + o;
        Vec w = to_seg(p0, q0, q1);
        double d2 = norm2(w);
        auto take = [&](Vec c) {
          const double m = norm2(c);
          if (m < d2) {
            d2 = m;
            w = c;
          }
        };
        take(to_seg(p1, q0, q1));
        take(to_seg(q0, p0, p1) * -1.0);
        take(to_seg(q1, p0, p1) * -1.0);
        if (d2 >= gr * gr || d2 < 1e-12) continue;
        const Vec nrm = w * (1.0 / std::sqrt(d2));
        if (!rot) {  // chỉ dời: mọi điểm của một mảnh dời như nhau, nên mỗi hướng chỉ cần ràng buộc chặt nhất
          double sl = std::numeric_limits<double>::infinity();
          for (int a = 0; a < (na > 1 ? 2 : 1); ++a)
            for (int c = 0; c < (nb > 1 ? 2 : 1); ++c) sl = std::min(sl, dot(nrm, (c ? q1 : q0) - e_v - (a ? p1 : p0)) - G);
          if (sl > reach) continue;
          size_t k = first;
          while (k < rows.size() && dot(nrms[k - first], nrm) < 1.0 - 1e-9) ++k;
          if (k < rows.size()) {
            rows[k].b = std::max(rows[k].b, -sl);
            continue;
          }
          Row r{};
          r.i = i;
          r.j = j;
          r.ai[0] = -nrm.x;
          r.ai[1] = -nrm.y;
          r.aj[0] = nrm.x;
          r.aj[1] = nrm.y;
          r.ap = s * nrm.x;
          r.b = -sl;
          push(r);
          if (rows.size() - first > nrms.size()) nrms.push_back(nrm);
          continue;
        }
        for (int a = 0; a < (na > 1 ? 2 : 1); ++a)
          for (int c = 0; c < (nb > 1 ? 2 : 1); ++c) {
            const Vec p = a ? p1 : p0, q = c ? q1 : q0;
            const double sl = dot(nrm, q - e_v - p) - G;
            if (sl > reach) continue;
            const Vec rp = p - A.c, rq = q - o - B.c;
            Row r;
            r.i = i;
            r.j = j;
            r.ai[0] = -nrm.x;
            r.ai[1] = -nrm.y;
            r.ai[2] = rot ? -cross(rp, nrm) / A.R : 0.0;
            r.aj[0] = nrm.x;
            r.aj[1] = nrm.y;
            r.aj[2] = rot ? cross(rq, nrm) / B.R : 0.0;
            r.ap = s * nrm.x;
            r.b = -sl;
            push(r);
          }
      }
    }
  }

  // sgn * tọa độ(ax) + ap*dP >= -slack cho các đỉnh sát vách.
  void wall_rows(int i, int ax, double sgn, double lim, double ap, double reach, bool rot) {
    if (side(i)) return;
    const Body& A = body[i];
    for (const Vec& v : A.pts) {
      const double sl = sgn * ((ax ? v.y : v.x) - lim) - A.r;
      if (sl > reach) continue;
      const Vec rel = v - A.c;
      Row r{};
      r.i = i;
      r.j = -1;
      r.ai[ax] = sgn;
      r.ai[2] = rot ? sgn * (ax ? rel.x : -rel.y) / A.R : 0.0;
      r.ap = ap;
      r.b = -sl;
      push(r);
    }
  }

  // Có ràng buộc nào không thể đạt dù mỗi biến đã dời hết `lim`: thường do các mảnh đã đè qua nhau nên hướng tách bị sai.
  bool impossible(double lim) const {
    for (const Row& r : rows) {
      double most = 1e-9;
      for (int k = 0; k < 3; ++k) most += lim * ((r.i >= 0 ? std::fabs(r.ai[k]) : 0.0) + (r.j >= 0 ? std::fabs(r.aj[k]) : 0.0));
      if (r.ap == 0 && r.b > most) return true;
    }
    return false;
  }

  // Hildreth: chiếu lần lượt, nhân tử >= 0; trả về vi phạm lớn nhất. Dừng sớm khi dP vượt `stop`.
  double solve(int sweeps, double stop) {
    double worst = 0;
    const int ip = 3 * n;
    std::vector<int> act;
    for (int k = 0; k < sweeps; ++k) {
      const bool full = k % 8 == 0;
      worst = 0;
      if (full) act.clear();
      const size_t m = full ? rows.size() : act.size();
      for (size_t z = 0; z < m; ++z) {
        const int id = full ? static_cast<int>(z) : act[z];
        Row& r = rows[id];
        double* xi = r.i >= 0 ? &x[3 * r.i] : nullptr;
        double* xj = r.j >= 0 ? &x[3 * r.j] : nullptr;
        double v = r.b - r.ap * x[ip];
        if (xi) v -= r.ai[0] * xi[0] + r.ai[1] * xi[1] + r.ai[2] * xi[2];
        if (xj) v -= r.aj[0] * xj[0] + r.aj[1] * xj[1] + r.aj[2] * xj[2];
        worst = std::max(worst, v);
        const double d = std::max(-r.lam, 1.3 * v * r.inv);
        if (full && (r.lam > 0 || v > -0.3)) act.push_back(id);
        if (d == 0.0) continue;
        r.lam += d;
        if (xi) for (int q = 0; q < 3; ++q) xi[q] += d * r.ai[q];
        if (xj) for (int q = 0; q < 3; ++q) xj[q] += d * r.aj[q];
        x[ip] += d * r.ap * inv_mp;
      }
      if (full && ((k > 8 && worst < 2e-4) || x[ip] > stop)) break;
    }
    return worst;
  }

  static constexpr double kOmega = 1.3, kNear = -0.3;  // hệ số bước; ràng buộc nào còn hở quá mức này thì tạm bỏ qua
  std::vector<double> xy_;    // 2 số mỗi mảnh, thêm một mảnh giả luôn bằng 0
  std::vector<double> edge_;  // nhân tử của vùng tin cậy: x >= -lim, x <= lim, y >= -lim, y <= lim của từng mảnh
  std::vector<Four> full4_, act4_;
  std::vector<Flat> full1_, act1_, pick_;  // chiếu từng cái: các ràng buộc có dP
  std::vector<uint64_t> used_;
  std::vector<int> color_;
  double none_ = 0;

  // Tô màu tham lam: hai ràng buộc chung mảnh thì khác màu. Cùng màu thì ghép bốn cái một; quá 64 màu thì để lại cho `one`.
  void group(const std::vector<Flat>& rows4, std::vector<Four>& out, std::vector<Flat>& one) {
    used_.assign(static_cast<size_t>(n) + 1, 0);
    color_.resize(rows4.size());
    size_t start[65] = {};
    for (size_t z = 0; z < rows4.size(); ++z) {
      const Flat& r = rows4[z];
      const uint64_t m = used_[static_cast<size_t>(r.i)] | used_[static_cast<size_t>(r.j)];
      if (m == ~0ULL) {
        color_[z] = -1;
        one.push_back(r);
        continue;
      }
      const int c = __builtin_ctzll(~m);
      used_[static_cast<size_t>(r.i)] |= 1ULL << c;
      used_[static_cast<size_t>(r.j)] |= 1ULL << c;
      used_[static_cast<size_t>(n)] = 0;
      color_[z] = c;
      ++start[c + 1];
    }
    for (int c = 0; c < 64; ++c) start[c + 1] = start[c] + (start[c + 1] + 3) / 4;
    Four pad{};
    for (int q = 0; q < 4; ++q) pad.b[q] = -1.0, pad.i[q] = pad.j[q] = n, pad.from[q] = &none_;
    out.assign(start[64], pad);
    size_t put[64];
    for (int c = 0; c < 64; ++c) put[c] = 4 * start[c];
    for (size_t z = 0; z < rows4.size(); ++z) {
      if (color_[z] < 0) continue;
      const Flat& r = rows4[z];
      const size_t at = put[color_[z]]++;
      Four& f = out[at / 4];
      const size_t q = at % 4;
      f.nx[q] = r.nx, f.ny[q] = r.ny, f.b[q] = r.b, f.k[q] = r.k, f.lam[q] = r.lam;
      f.from[q] = r.from, f.i[q] = r.i, f.j[q] = r.j;
    }
  }

  // Một lượt chiếu qua các nhóm bốn. near(f, mặt nạ): các ràng buộc sát hoặc đang đẩy, gọi trước khi cập nhật nhân tử.
  template <class Near>
  void sweep4(std::vector<Four>& fs, double& worst, Near&& near) {
    double* const X = xy_.data();
    double* const zero = X + 2 * n;
#if defined(__AVX2__)
    __m256d top = _mm256_set1_pd(worst);
    const __m256d sign = _mm256_set1_pd(-0.0), nil = _mm256_setzero_pd();
    for (Four& f : fs) {
      double *a[4], *c[4];
      for (int q = 0; q < 4; ++q) a[q] = X + 2 * f.i[q], c[q] = X + 2 * f.j[q];
      auto both = [](const double* p, const double* q) { return _mm256_insertf128_pd(_mm256_castpd128_pd256(_mm_loadu_pd(p)), _mm_loadu_pd(q), 1); };
      const __m256d a0 = both(a[0], a[2]), a1 = both(a[1], a[3]), c0 = both(c[0], c[2]), c1 = both(c[1], c[3]);
      const __m256d xi = _mm256_unpacklo_pd(a0, a1), yi = _mm256_unpackhi_pd(a0, a1), xj = _mm256_unpacklo_pd(c0, c1), yj = _mm256_unpackhi_pd(c0, c1);
      const __m256d nx = _mm256_load_pd(f.nx), ny = _mm256_load_pd(f.ny), lam = _mm256_load_pd(f.lam);
      const __m256d v = _mm256_add_pd(_mm256_load_pd(f.b), _mm256_add_pd(_mm256_mul_pd(nx, _mm256_sub_pd(xi, xj)), _mm256_mul_pd(ny, _mm256_sub_pd(yi, yj))));
      const __m256d d = _mm256_max_pd(_mm256_xor_pd(lam, sign), _mm256_mul_pd(v, _mm256_load_pd(f.k)));
      top = _mm256_max_pd(top, v);
      near(f, [&] { return _mm256_movemask_pd(_mm256_or_pd(_mm256_cmp_pd(lam, nil, _CMP_GT_OQ), _mm256_cmp_pd(v, _mm256_set1_pd(kNear), _CMP_GT_OQ))); });
      if (!_mm256_movemask_pd(_mm256_cmp_pd(d, nil, _CMP_NEQ_OQ))) continue;
      _mm256_store_pd(f.lam, _mm256_add_pd(lam, d));
      const __m256d dx = _mm256_mul_pd(d, nx), dy = _mm256_mul_pd(d, ny);
      auto put = [](double* const* p, __m256d x, __m256d y) {
        const __m256d u = _mm256_unpacklo_pd(x, y), w = _mm256_unpackhi_pd(x, y);
        _mm_storeu_pd(p[0], _mm256_castpd256_pd128(u));
        _mm_storeu_pd(p[1], _mm256_castpd256_pd128(w));
        _mm_storeu_pd(p[2], _mm256_extractf128_pd(u, 1));
        _mm_storeu_pd(p[3], _mm256_extractf128_pd(w, 1));
      };
      put(a, _mm256_sub_pd(xi, dx), _mm256_sub_pd(yi, dy));
      put(c, _mm256_add_pd(xj, dx), _mm256_add_pd(yj, dy));
      _mm_storeu_pd(zero, _mm_setzero_pd());
    }
    alignas(32) double w[4];
    _mm256_store_pd(w, top);
    worst = std::max(std::max(w[0], w[1]), std::max(w[2], w[3]));
#else
    for (Four& f : fs) {
      double v[4];
      int mask = 0;
      for (int q = 0; q < 4; ++q) {
        const double *a = X + 2 * f.i[q], *c = X + 2 * f.j[q];
        v[q] = f.b[q] + (f.nx[q] * (a[0] - c[0]) + f.ny[q] * (a[1] - c[1]));
        mask |= (f.lam[q] > 0 || v[q] > kNear) << q;
        worst = std::max(worst, v[q]);
      }
      near(f, [&] { return mask; });
      for (int q = 0; q < 4; ++q) {
        const double d = std::max(-f.lam[q], v[q] * f.k[q]);
        double *a = X + 2 * f.i[q], *c = X + 2 * f.j[q];
        f.lam[q] += d;
        a[0] -= d * f.nx[q], a[1] -= d * f.ny[q];
        c[0] += d * f.nx[q], c[1] += d * f.ny[q];
        zero[0] = zero[1] = 0;
      }
    }
#endif
  }

  // Một lượt chiếu từng ràng buộc một.
  template <class Near>
  void sweep1(std::vector<Flat>& fs, double& worst, double& p, Near&& near) {
    double* const X = xy_.data();
    for (Flat& r : fs) {
      double *a = X + 2 * r.i, *c = X + 2 * r.j;
      const double v = r.b - r.ap * p + (r.nx * (a[0] - c[0]) + r.ny * (a[1] - c[1]));
      worst = std::max(worst, v);
      if (r.lam > 0 || v > kNear) near(r);
      const double d = std::max(-r.lam, v * r.k);
      r.lam += d;
      a[0] -= d * r.nx, a[1] -= d * r.ny;
      c[0] += d * r.nx, c[1] += d * r.ny;
      X[2 * n] = X[2 * n + 1] = 0;
      p += d * r.ap * inv_mp;
    }
  }

  // Như solve() khi không có biến xoay, chỉ khác thứ tự chiếu. `rows` chưa gồm vùng tin cậy |dx|, |dy| <= lim của từng mảnh.
  double solve_flat(int sweeps, double stop, double lim) {
    xy_.assign(2 * static_cast<size_t>(n) + 2, 0.0);
    edge_.assign(4 * static_cast<size_t>(n), 0.0);
    double xp = x[3 * static_cast<size_t>(n)], worst = 0;
    pick_.clear();
    full1_.clear();
    act1_.clear();
    act4_.clear();
    for (const Row& r : rows) {
      Flat f{r.i < 0 ? n : r.i, r.j < 0 ? n : r.j, 0, 0, r.ap, r.b, kOmega * r.inv, 0, nullptr};
      if (r.j >= 0) f.nx = r.aj[0], f.ny = r.aj[1];
      else if (r.i >= 0) f.i = n, f.j = r.i, f.nx = r.ai[0], f.ny = r.ai[1];
      (r.ap == 0 ? pick_ : full1_).push_back(f);
    }
    group(pick_, full4_, full1_);
    for (Four& f : full4_)
      for (int q = 0; q < 4; ++q) f.from[q] = &f.lam[q];
    for (Flat& r : full1_) r.from = &r.lam;
    std::vector<std::pair<Four*, int>> close;
    std::vector<Flat*> close1;
    for (int k = 0; k < sweeps; ++k) {
      worst = 0;
      if (k % 8) {
        sweep4(act4_, worst, [](Four&, auto&&) {});
        sweep1(act1_, worst, xp, [](Flat&) {});
        continue;
      }
      for (const Four& f : act4_)
        for (int q = 0; q < 4; ++q) *f.from[q] = f.lam[q];
      for (const Flat& r : act1_) *r.from = r.lam;
      close.clear();
      close1.clear();
      pick_.clear();
      act1_.clear();
      sweep4(full4_, worst, [&](Four& f, auto&& mask) {
        if (const int m = mask()) close.push_back({&f, m});
      });
      sweep1(full1_, worst, xp, [&](Flat& r) { close1.push_back(&r); });
      for (int b = 0; b < n; ++b) {
        double *at = &xy_[2 * static_cast<size_t>(b)], *lam = &edge_[4 * static_cast<size_t>(b)];
        if (side(b) || (-lim + std::max(std::fabs(at[0]), std::fabs(at[1])) <= kNear && lam[0] + lam[1] + lam[2] + lam[3] == 0)) continue;
        for (int q = 0; q < 4; ++q) {
          double& t = at[q / 2];
          const double s = q % 2 ? -1.0 : 1.0, v = -lim - s * t;
          worst = std::max(worst, v);
          const bool keep = lam[q] > 0 || v > kNear;
          const double d = std::max(-lam[q], kOmega * v);
          lam[q] += d;
          t += s * d;
          if (keep) pick_.push_back({n, b, q < 2 ? s : 0.0, q < 2 ? 0.0 : s, 0, -lim, kOmega, lam[q], &lam[q]});
        }
      }
      for (const auto& [f, m] : close)
        for (int q = 0; q < 4; ++q)
          if (m >> q & 1) pick_.push_back({f->i[q], f->j[q], f->nx[q], f->ny[q], 0, f->b[q], f->k[q], f->lam[q], &f->lam[q]});
      for (Flat* r : close1) act1_.push_back(*r);
      group(pick_, act4_, act1_);
      if ((k > 8 && worst < 2e-4) || xp > stop) break;
    }
    for (int b = 0; b < n; ++b) x[3 * static_cast<size_t>(b)] = xy_[2 * static_cast<size_t>(b)], x[3 * static_cast<size_t>(b) + 1] = xy_[2 * static_cast<size_t>(b) + 1];
    x[3 * static_cast<size_t>(n)] = xp;
    return worst;
  }
};

}  // namespace

bool nen_xoay(Layout& T, const NenParams& np, Deadline dl, const std::vector<char>* fix) {
  if (T.items.empty() || (T.n_pairs() > 0 && np.limit <= 0)) return false;
  const Instance& inst = T.inst();
  const int n = static_cast<int>(T.items.size());
  const double cap = np.cap_deg < 45.0 ? std::max(0.0, np.cap_deg - 0.01) * kPi / 180.0 : 1e9;
  const bool rot = np.rotate && cap > 0;  // góc bị khóa: bỏ hẳn biến xoay, QP nhỏ và hội tụ nhanh hơn
  std::vector<Item> best = T.items, cur;
  const double P0 = T.strip;
  const bool dirty = T.n_pairs() > 0;
  double bestP = dirty ? np.limit : P0, tr = np.tr;
  Problem q;
  q.n = n;
  q.fix = fix;
  q.inv_mp = 1.0 / np.p_mass;
  Layout C(inst, P0);
  C.periodic = T.periodic;

  // Một QP quanh `cur`: kéo P về phía ngắn hơn `pull` mm, mỗi mảnh dịch tối đa `lim` mm. Trả về vi phạm lớn nhất.
  // sure: chắc chắn vô nghiệm thì khỏi giải, trả về vô cực và giữ nguyên `cur`.
  auto step = [&](double& P, double pull, double lim, bool repair = false, bool sure = false) {
    const double reach = 2.0 * lim;
    q.body.clear();
    q.rows.clear();
    for (const Item& it : cur) q.body.push_back(make_body(T, it));
    for (int i = 0; i < n; ++i) {
      for (int j = i + 1; j < n; ++j)
        if (!q.side(i) || q.side(i) != q.side(j)) q.pair_rows(i, j, 0, P, reach, rot, repair);
      if (T.periodic)
        for (int j = 0; j < n; ++j)
          if (j != i) {
            q.pair_rows(i, j, 1, P, reach, rot, repair);
          }
      q.wall_rows(i, 1, 1.0, 0.0, 0.0, reach, rot);
      q.wall_rows(i, 1, -1.0, inst.W, 0.0, reach, rot);
      if (!T.periodic) {
        q.wall_rows(i, 0, 1.0, 0.0, 0.0, reach, rot);
        q.wall_rows(i, 0, -1.0, P, 1.0, reach, rot);
      }
    }
    const bool flat = !rot && !np.rotate;
    for (int i = 0; i < n && !flat; ++i) {  // vùng tin cậy và giới hạn canh sợi
      if (q.side(i)) continue;
      const PieceType& t = inst.types[cur[i].type];
      const double R = q.body[i].R;
      const double dev = signed_axis_offset(cur[i].pose.th + t.theta0);
      for (int k = 0; k < 3; ++k) {
        if (k == 2 && (!rot || t.circle)) continue;
        double lo = -lim, hi = lim;
        if (k == 2 && cap < 1.0) {
          lo = std::max(lo, std::min(0.0, (-cap - dev) * R));
          hi = std::min(hi, std::max(0.0, (cap - dev) * R));
        }
        Row r{};
        r.i = i;
        r.j = -1;
        r.ai[k] = 1.0;
        r.b = lo;
        q.push(r);
        r.ai[k] = -1.0;
        r.b = -hi;
        q.push(r);
      }
    }
    if (sure && q.impossible(lim)) return std::numeric_limits<double>::infinity();
    q.x.assign(3 * n + 1, 0.0);
    q.x[3 * n] = -pull;
    // Gỡ chồng: dP gần như chỉ tăng qua các lượt quét (nhánh gop-tat-ca đo 949 lượt: không ca nào vượt 0,1 mm rồi lại đạt).
    const double stop = repair ? np.limit - P + 0.1 : std::numeric_limits<double>::infinity();
    const double w = flat ? q.solve_flat(np.sweeps, stop, lim) : q.solve(np.sweeps, stop);
    for (int i = 0; i < n; ++i) {
      if (q.side(i)) {
        if (q.side(i) == 2) cur[i].pose.x += q.x[3 * n];
        continue;
      }
      cur[i].pose.x += q.x[3 * i];
      cur[i].pose.y += q.x[3 * i + 1];
      const PieceType& t = inst.types[cur[i].type];
      if (rot && !t.circle) {
        double d = q.x[3 * i + 2] / q.body[i].R;
        if (cap < 1.0) {
          const double dev = signed_axis_offset(cur[i].pose.th + t.theta0);
          d = std::clamp(d, std::min(0.0, -cap - dev), std::max(0.0, cap - dev));
        }
        cur[i].pose.th += d;
      }
    }
    P += q.x[3 * n];
    return w;
  };
  auto clean = [&](double P) {
    if (!T.periodic && np.min_strip > 0 && P < np.min_strip - 1e-9) return false;
    std::vector<Item> w = cur;
    Placed g;
    double x1 = 0;
    for (Item& it : w) {
      if (q.side(static_cast<int>(&it - w.data()))) continue;
      transform_shape(inst.types[it.type], it.pose, g);
      if (g.box.y0 < kEdge || g.box.y1 > inst.W - kEdge) return false;
      if (T.periodic) {
        if (g.box.x1 - g.box.x0 > P - kGap) return false;
        it.pose.x -= P * std::floor(g.box.x0 / P);
      } else if (g.box.x0 < kEdge) {
        return false;
      }
      x1 = std::max(x1, g.box.x1);
    }
    if (!T.periodic && x1 > P - kEdge) return false;
    C.rebuild(w, P);
    if (C.n_pairs() > 0) return false;
    best = std::move(w);
    return true;
  };

  if (dirty) {
    cur = T.items;
    double P = P0;
    bool ok = false;
    for (int k = 0; k < 20 && !ok && !dl.expired(); ++k) {
      const double w = step(P, 0.0, k < 4 ? 8.0 : 3.0, true);
      // Qua các vòng P chỉ dài thêm, nên đã vượt giới hạn là hỏng; sau 8 vòng chỉ đi tiếp nếu sắp hội tụ.
      if (P >= np.limit - 1e-3 || (k >= 7 && w > 0.1)) return false;
      ok = clean(P);
    }
    if (np.trace) std::fprintf(stderr, "  go chong: %.2f -> %.2f (limit %.2f) %s\n", P0, P, np.limit, ok ? "ok" : "hong");
    if (!ok) return false;
    bestP = P;
  }
  for (int it = 0; it < np.max_it && tr > 0.05 && !dl.expired(); ++it) {
    cur = best;
    double P = bestP;
    double w = step(P, 4.0 * tr, tr);
    bool ok = false;
    for (int k = 0; k < 4 && !ok && w < 1e300; ++k) {  // chưa sạch thì sửa thêm; vô nghiệm thì có sửa nữa cũng hỏng (0 trên 532 lần đo)
      ok = P < bestP - 1e-3 && clean(P);
      if (!ok && k < 3) w = step(P, 0.0, std::min(tr, 1.0), false, true);
    }
    const double gain = ok ? bestP - P : 0.0;
    if (np.trace) std::fprintf(stderr, "  nen %d: P %.3f %s gain %.3f viol %.4f rows %zu tr %.2f\n", it, P, ok ? "ok" : "hong", gain, w, q.rows.size(), tr);
    if (ok) bestP = P;
    if (!ok) tr *= 0.4;
    else if (gain < 0.03 * tr) tr *= 0.6;
    else if (gain > 0.3 * tr) tr = std::min(tr * 1.3, 15.0);
  }
  if (!dirty && bestP >= P0 - 1e-3) return false;
  T.rebuild(best, bestP);
  return T.n_pairs() == 0;
}
