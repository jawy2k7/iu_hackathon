#include "nfp.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <random>
#include <stdexcept>

#include "layout.hpp"

namespace {

struct Seg {  // cạnh có hướng của đường tích chập, đếm `sign` lần
  Vec a, b;
  int sign;
};

// Đường tích chập của hai đa giác đơn cùng chiều. Số vòng quấn quanh t bằng số phần giao rời nhau của A và B + t
// (mỗi phần không có lỗ), nên t nằm trong vùng va chạm đúng khi số vòng quấn > 0.
std::vector<Seg> convolution(const Poly& p, const Poly& q) {
  const Poly* poly[2] = {&p, &q};
  struct Dir {
    double ang;
    int who, idx;
  };
  std::vector<Dir> dirs;
  for (int w = 0; w < 2; ++w) {
    const Poly& s = *poly[w];
    for (size_t i = 0; i < s.size(); ++i) {
      const Vec d = s[(i + 1) % s.size()] - s[i];
      dirs.push_back({std::atan2(d.y, d.x), w, static_cast<int>(i)});
    }
  }
  // Thứ tự toàn phần của các hướng: cạnh song song vẫn được xếp trước sau nhất quán nên đường luôn khép kín.
  std::sort(dirs.begin(), dirs.end(), [](const Dir& a, const Dir& b) {
    return a.ang != b.ang ? a.ang < b.ang : (a.who != b.who ? a.who < b.who : a.idx < b.idx);
  });
  const int n = static_cast<int>(dirs.size());
  std::vector<int> rank[2] = {std::vector<int>(p.size()), std::vector<int>(q.size())};
  for (int k = 0; k < n; ++k) rank[dirs[k].who][dirs[k].idx] = k;
  std::vector<Seg> out;
  for (int w = 0; w < 2; ++w) {
    const Poly &s = *poly[w], &o = *poly[1 - w];
    const int m = static_cast<int>(s.size());
    for (int i = 0; i < m; ++i) {
      const int r1 = rank[w][(i + m - 1) % m], r2 = rank[w][i];
      double turn = dirs[r2].ang - dirs[r1].ang;
      if (turn > kPi) turn -= 2 * kPi;
      if (turn < -kPi) turn += 2 * kPi;
      const bool left = turn > 0 || (turn == 0 && r2 > r1);
      for (int k = left ? (r1 + 1) % n : (r1 + n - 1) % n; k != r2; k = left ? (k + 1) % n : (k + n - 1) % n) {
        if (dirs[k].who == w) continue;
        const Vec a = o[dirs[k].idx], b = o[(dirs[k].idx + 1) % o.size()];
        out.push_back({s[i] + a, s[i] + b, left ? 1 : -1});
      }
    }
  }
  return out;
}

Vec snap(Vec v) {  // đầu mút chung của hai cạnh kề phải trùng nhau tới từng bit
  constexpr double k = 1073741824.0;  // 2^30
  return {std::round(v.x * k) / k, std::round(v.y * k) / k};
}

// Các đoạn thật sự ngăn trong và ngoài vùng va chạm (đường tích chập còn nhiều đoạn nằm khuất bên trong).
// Chia các đoạn theo dải vuông góc với một trục, để chỉ xét những đoạn có thể gặp nhau.
struct Slabs {
  double lo = 0, inv = 0;
  int n = 1;
  std::vector<int> start, item;
  int at(double v) const { return std::clamp(static_cast<int>((v - lo) * inv), 0, n - 1); }
  template <class Lo, class Hi>
  void build(int count, Lo&& a, Hi&& b) {  // đoạn k phủ từ a(k) tới b(k)
    double top = -1e300;
    lo = 1e300;
    for (int k = 0; k < count; ++k) {
      lo = std::min(lo, a(k));
      top = std::max(top, b(k));
    }
    n = std::clamp(count / 4, 1, 64);
    inv = n / std::max(1e-9, top - lo);
    start.assign(static_cast<size_t>(n) + 1, 0);
    for (int k = 0; k < count; ++k)
      for (int s = at(a(k)); s <= at(b(k)); ++s) ++start[static_cast<size_t>(s) + 1];
    for (int s = 0; s < n; ++s) start[static_cast<size_t>(s) + 1] += start[static_cast<size_t>(s)];
    item.resize(static_cast<size_t>(start[static_cast<size_t>(n)]));
    std::vector<int> put(start.begin(), start.end() - 1);
    for (int k = 0; k < count; ++k)
      for (int s = at(a(k)); s <= at(b(k)); ++s) item[static_cast<size_t>(put[static_cast<size_t>(s)]++)] = k;
  }
};

std::vector<std::pair<Vec, Vec>> border_of(const std::vector<Seg>& segs) {
  constexpr double kSame = 1e-7;
  const size_t n = segs.size();
  std::vector<Box> box(n);
  for (size_t i = 0; i < n; ++i) {
    const Vec a = segs[i].a, b = segs[i].b;
    box[i] = {std::min(a.x, b.x), std::min(a.y, b.y), std::max(a.x, b.x), std::max(a.y, b.y)};
  }
  Slabs by_x, by_y;  // nới 2 * kSame để đoạn sát mép dải không bị sót
  by_x.build(static_cast<int>(n), [&](int k) { return box[static_cast<size_t>(k)].x0 - 2 * kSame; }, [&](int k) { return box[static_cast<size_t>(k)].x1 + 2 * kSame; });
  by_y.build(static_cast<int>(n), [&](int k) { return box[static_cast<size_t>(k)].y0 - 2 * kSame; }, [&](int k) { return box[static_cast<size_t>(k)].y1 + 2 * kSame; });
  std::vector<std::pair<Vec, Vec>> out;
  std::vector<double> cut;
  for (size_t i = 0; i < n; ++i) {
    const Vec a = segs[i].a, d = segs[i].b - a;
    const double l2 = norm2(d), len = std::sqrt(l2);
    if (len < 1e-9) continue;
    cut.assign({0.0, 1.0});
    const bool steep = std::fabs(d.y) >= std::fabs(d.x);  // bắn tia vuông góc với chiều chính của cạnh
    const Box near = inflate(box[i], kSame);
    const Slabs& across = steep ? by_x : by_y;  // đoạn i phủ ít dải theo chiều này
    const int s0 = across.at(steep ? near.x0 : near.y0), s1 = across.at(steep ? near.x1 : near.y1);
    for (int q = across.start[static_cast<size_t>(s0)]; q < across.start[static_cast<size_t>(s1) + 1]; ++q) {  // có thể gặp lại một đoạn: chỉ thừa vết cắt
      const size_t j = static_cast<size_t>(across.item[static_cast<size_t>(q)]);
      if (j == i || !boxes_overlap(near, box[j])) continue;
      const Vec c = segs[j].a, e = segs[j].b - c;
      const double c0 = cross(d, c - a) / len, c1 = cross(d, segs[j].b - a) / len;  // khoảng cách có dấu tới đường i
      if (std::fabs(c0) <= kSame) cut.push_back(dot(c - a, d) / l2);
      if (std::fabs(c1) <= kSame) cut.push_back(dot(segs[j].b - a, d) / l2);
      if ((c0 > 0) != (c1 > 0)) {
        const double den = cross(d, e);
        if (den != 0) cut.push_back(cross(c - a, e) / den);
      }
    }
    std::sort(cut.begin(), cut.end());
    bool open = false;
    double from = 0, last = 0;
    auto close = [&] {
      if (open) out.push_back({snap(from == 0.0 ? a : a + d * from), snap(last == 1.0 ? segs[i].b : a + d * last)});
      open = false;
    };
    for (double c : cut) {
      c = std::clamp(c, 0.0, 1.0);
      if (c <= last) continue;
      const Vec m = a + d * (0.5 * (last + c));
      int beyond = 0, here = 0;  // số vòng quấn phía bên kia, và thay đổi khi bước qua chính đoạn này
      bool first = true;         // đoạn trùng nhau chỉ giữ một bản
      const Slabs& along = steep ? by_y : by_x;
      const int sm = along.at(steep ? m.y : m.x);
      for (int q = along.start[static_cast<size_t>(sm)]; q < along.start[static_cast<size_t>(sm) + 1]; ++q) {
        const size_t j = static_cast<size_t>(along.item[static_cast<size_t>(q)]);
        double p0 = segs[j].a.y - m.y, p1 = segs[j].b.y - m.y, q0 = segs[j].a.x - m.x, q1 = segs[j].b.x - m.x;
        int up = 1;
        if (!steep) {
          std::swap(p0, q0);
          std::swap(p1, q1);
          up = -1;  // đổi vai x, y thì đổi chiều quay
        }
        if ((p0 > 0) == (p1 > 0)) continue;
        const double x = j == i ? 0.0 : q0 - p0 * (q1 - q0) / (p1 - p0);
        const int w = (p1 > p0 ? up : -up) * segs[j].sign;
        if (std::fabs(x) <= kSame) {
          here += w;
          if (j < i) first = false;
        } else if (x > 0) {
          beyond += w;
        }
      }
      if (first && (beyond > 0) != (beyond + here > 0)) {
        if (!open) from = last;
        open = true;
        last = c;
      } else {
        close();
        last = c;
      }
    }
    close();
  }
  return out;
}

}  // namespace

std::vector<std::pair<Vec, Vec>> contact_curve(const Poly& a, const Poly& b) {
  Poly nb(b);
  for (Vec& v : nb) v = {-v.x, -v.y};
  std::vector<std::pair<Vec, Vec>> out;
  for (const Seg& s : convolution(a, nb)) out.push_back({s.a, s.b});
  return out;
}

Nfp::Nfp(const Poly& a, const Poly& b, const Cost& cost, bool root) : root_(root) {
  Poly nb(b);
  for (Vec& v : nb) v = {-v.x, -v.y};
  for (const auto& [p, q] : border_of(convolution(a, nb))) {
    const double l2 = norm2(q - p);
    if (l2 > 0) edges_.push_back({p.x, p.y, q.x, q.y, 1.0 / l2});
  }
  if (edges_.size() > 65000) throw std::runtime_error("NFP quá nhiều cạnh");
  const Box ba = bounds(a), bb = bounds(b);
  const double pad = kMaxGap + 0.01;
  x0_ = ba.x0 - bb.x1 - pad;
  y0_ = ba.y0 - bb.y1 - pad;
  const double w = ba.x1 - bb.x0 + pad - x0_, h = ba.y1 - bb.y0 + pad - y0_;
  const double cell = std::max({std::sqrt(w * h / kCells), w / 250.0, h / 250.0});
  inv_ = 1.0 / cell;
  size_ = cell;
  nx_ = static_cast<int>(w * inv_) + 1;
  ny_ = static_cast<int>(h * inv_) + 1;
  cells_.resize(static_cast<size_t>(nx_) * ny_);
  // Cạnh thuộc mọi ô mà nó tới gần hơn pad. Đi hai lượt: đếm rồi mới ghi, khỏi cấp phát cho từng ô.
  auto each_cell = [&](auto&& f) {
    for (size_t k = 0; k < edges_.size(); ++k) {
      const Edge& e = edges_[k];
      const double lo = std::min(e.ay, e.by), hi = std::max(e.ay, e.by);
      const int j0 = std::max(0, static_cast<int>((lo - pad - y0_) * inv_)), j1 = std::min(ny_ - 1, static_cast<int>((hi + pad - y0_) * inv_));
      for (int j = j0; j <= j1; ++j) {
        double u0 = 0, u1 = 1;  // phần cạnh nằm trong hàng ô đã nới pad
        if (hi - lo > 1e-9) {
          const double a0 = (y0_ + j * cell - pad - 1e-6 - e.ay) / (e.by - e.ay), a1 = (y0_ + (j + 1) * cell + pad + 1e-6 - e.ay) / (e.by - e.ay);
          u0 = std::clamp(std::min(a0, a1), 0.0, 1.0);
          u1 = std::clamp(std::max(a0, a1), 0.0, 1.0);
        }
        const double xa = e.ax + u0 * (e.bx - e.ax), xb = e.ax + u1 * (e.bx - e.ax);
        const int i0 = std::max(0, static_cast<int>((std::min(xa, xb) - pad - x0_) * inv_));
        const int i1 = std::min(nx_ - 1, static_cast<int>((std::max(xa, xb) + pad - x0_) * inv_));
        for (int i = i0; i <= i1; ++i) f(cells_[static_cast<size_t>(j) * nx_ + i], static_cast<uint16_t>(k));
      }
    }
  };
  each_cell([](Cell& c, uint16_t) { ++c.n; });
  int total = 0;
  for (Cell& c : cells_) {
    c.first = total;
    total += c.n;
    c.n = 0;
  }
  idx_.resize(static_cast<size_t>(total));
  each_cell([&](Cell& c, uint16_t k) { idx_[static_cast<size_t>(c.first) + c.n++] = k; });
  auto inside = [&](Vec t) {
    bool in = false;
    for (const Edge& e : edges_)
      if ((e.ay > t.y) != (e.by > t.y) && t.x < e.ax + (t.y - e.ay) * (e.bx - e.ax) / (e.by - e.ay)) in = !in;
    return in;
  };
  for (int j = 0; j < ny_; ++j)
    for (int i = 0; i < nx_; ++i) {
      Cell& c = cells_[static_cast<size_t>(j) * nx_ + i];
      if (c.n == 0 && i > 0 && (&c)[-1].n == 0) {  // không có biên nào ở gần cả hai ô: cùng trong hoặc cùng ngoài
        c.in = (&c)[-1].in;
        continue;
      }
      Vec best;
      double far = -1;
      for (int r = 0; r < 5; ++r) {  // điểm mốc phải cách xa mọi cạnh để phép đếm cắt chắc chắn
        const Vec t{x0_ + (i + kRef[r][0]) * cell, y0_ + (j + kRef[r][1]) * cell};
        double d2 = 1e300;
        for (int k = c.first; k < c.first + c.n; ++k) {
          const Edge& e = edges_[idx_[static_cast<size_t>(k)]];
          d2 = std::min(d2, point_seg_dist2(t, {e.ax, e.ay}, {e.bx, e.by}));
        }
        if (d2 > far) {
          far = d2;
          best = t;
          c.ref = static_cast<uint8_t>(r);
        }
        if (c.n == 0 || far > 1.0) break;
      }
      c.in = inside(best);
    }
  // Độ chồng ở góc các ô có dùng tới, tính theo từng hàng nút.
  auto used = [&](int i, int j) {
    if (i < 0 || i >= nx_ || j < 0 || j >= ny_) return false;
    const Cell& c = cells_[static_cast<size_t>(j) * nx_ + i];
    return c.n > 0 || c.in;
  };
  std::vector<float> row(static_cast<size_t>(nx_) + 16);
  for (int j = 0; j <= ny_; ++j) {
    int lo = 0, hi = nx_ - 1;  // các ô chạm hàng nút này
    while (lo <= hi && !used(lo, j) && !used(lo, j - 1)) ++lo;
    while (hi >= lo && !used(hi, j) && !used(hi, j - 1)) --hi;
    if (lo > hi) continue;
    cost(x0_ + lo * cell, y0_ + j * cell, cell, hi - lo + 2, row.data());
    for (int i = lo; i <= hi; ++i) {
      const float a0 = row[static_cast<size_t>(i - lo)], a1 = row[static_cast<size_t>(i - lo) + 1];
      if (used(i, j)) {
        Cell& c = cells_[static_cast<size_t>(j) * nx_ + i];
        c.c00 = a0;
        c.c10 = a1;
      }
      if (used(i, j - 1)) {
        Cell& c = cells_[static_cast<size_t>(j - 1) * nx_ + i];
        c.c01 = a0;
        c.c11 = a1;
      }
    }
  }
  make_slices();
}

void Nfp::make_slices() {
  const double g = std::max(kGap, 0.002);
  double lo[2] = {1e300, 1e300}, hi[2] = {-1e300, -1e300};
  for (const Edge& e : edges_) {
    lo[0] = std::min({lo[0], e.ax, e.bx});
    hi[0] = std::max({hi[0], e.ax, e.bx});
    lo[1] = std::min({lo[1], e.ay, e.by});
    hi[1] = std::max({hi[1], e.ay, e.by});
  }
  double deepest = 1.0;
  std::vector<double> cross_at;
  std::vector<std::array<double, 2>> iv;
  for (int axis = 0; axis < 2; ++axis) {
    const int o = 1 - axis;
    s0_[axis] = lo[o] - g;
    sinv_[axis] = (kSlices - 1) / (hi[o] - lo[o] + 2 * g);
    for (int k = 0; k < kSlices; ++k) {
      start_.push_back(static_cast<uint16_t>(span_.size()));
      const double at = s0_[axis] + k / sinv_[axis];
      cross_at.clear();
      iv.clear();
      for (const Edge& e : edges_) {
        const double pa = axis == 0 ? e.ax : e.ay, pb = axis == 0 ? e.bx : e.by;    // dọc đường cắt
        const double qa = (axis == 0 ? e.ay : e.ax) - at, qb = (axis == 0 ? e.by : e.bx) - at;
        if ((qa > 0) != (qb > 0)) cross_at.push_back(pa - qa * (pb - pa) / (qb - qa));
        if (std::min(qa, qb) >= g || std::max(qa, qb) <= -g) continue;
        // giao của đường cắt với dải rộng g quanh cạnh: hai hình tròn đầu mút và hình chữ nhật ở giữa
        double a = 1e300, b = -1e300;
        for (const auto& [p, q] : {std::pair{pa, qa}, std::pair{pb, qb}})
          if (std::fabs(q) < g) {
            const double r = std::sqrt(g * g - q * q);
            a = std::min(a, p - r);
            b = std::max(b, p + r);
          }
        const double dp = pb - pa, dq = qb - qa, len = std::sqrt(dp * dp + dq * dq);
        for (double sg : {-1.0, 1.0}) {  // hai cạnh dài của hình chữ nhật
          const double op = -sg * g * dq / len, oq = sg * g * dp / len;
          const double ra = qa + oq, rb = qb + oq;
          if ((ra > 0) != (rb > 0)) {
            const double x = pa + op - ra * dp / dq;
            a = std::min(a, x);
            b = std::max(b, x);
          }
        }
        if (a <= b) iv.push_back({a, b});
      }
      std::sort(cross_at.begin(), cross_at.end());
      for (size_t c = 0; c + 1 < cross_at.size(); c += 2) iv.push_back({cross_at[c], cross_at[c + 1]});
      std::sort(iv.begin(), iv.end());
      const double edge = std::min(k, kSlices - 1 - k) / sinv_[axis];
      for (size_t c = 0; c < iv.size();) {
        double a = iv[c][0], b = iv[c][1];
        for (++c; c < iv.size() && iv[c][0] <= b; ++c) b = std::max(b, iv[c][1]);
        span_.push_back({static_cast<float>(a), static_cast<float>(b)});
        deepest = std::max(deepest, std::min(edge, 0.5 * (b - a)));
      }
    }
    start_.push_back(static_cast<uint16_t>(span_.size()));
    for (int k = 0; k < kSlices; ++k) {
      const uint16_t* st = &start_[static_cast<size_t>(axis * (kSlices + 1) + k)];
      one_[axis][k] = st[1] - st[0] == 1 ? span_[st[0]] : std::array<float, 2>{1.0f, 0.0f};
    }
  }
  float top = 0;
  for (const Cell& c : cells_) top = std::max(top, c.c00);
  scale_ = static_cast<float>((root_ ? std::sqrt(top) : top) / deepest);
}

struct NfpTable::Shapes {
  std::vector<AxisTemplate> t;
};

namespace {
bool turned_copy(const AxisTemplate& a, const AxisTemplate& b) {  // b là a xoay 180 độ quanh gốc
  auto opposite = [](double u, double v) { return std::fabs(u + v) < 1e-9; };
  if (a.pts.size() != b.pts.size() || a.poles.size() != b.poles.size() || a.n_poles != b.n_poles) return false;
  for (size_t k = 0; k < a.pts.size(); ++k)
    if (!opposite(a.pts[k].x, b.pts[k].x) || !opposite(a.pts[k].y, b.pts[k].y)) return false;
  for (size_t k = 0; k < a.poles.size(); ++k)
    if (!opposite(a.poles[k].c.x, b.poles[k].c.x) || !opposite(a.poles[k].c.y, b.poles[k].c.y) || std::fabs(a.poles[k].r - b.poles[k].r) > 1e-9)
      return false;
  return true;
}
}  // namespace

// Hàm chồng f(a, b)(t) = độ chồng của a và b + t. f(b, a)(t) = f(a, b)(-t); xoay cả hai mảnh 180 độ cũng chỉ đổi dấu t.
// Vậy bốn cặp (a, b), (b, a), (a', b'), (b', a') dùng chung một NFP, a' là a xoay 180 độ.
NfpTable::NfpTable(std::unique_ptr<Shapes> shapes, bool root)
    : n_(shapes->t.size()), root_(root), shapes_(std::move(shapes)), view_(n_ * n_), twin_(n_, -1), same_(n_ * n_) {
  for (size_t a = 0; a < n_; ++a)
    for (size_t b = a + 1; b < n_ && twin_[a] < 0; ++b)
      if (twin_[b] < 0 && turned_copy(shapes_->t[a], shapes_->t[b])) {
        twin_[a] = static_cast<int>(b);
        twin_[b] = static_cast<int>(a);
      }
  for (size_t a = 0; a < n_; ++a)
    for (size_t b = 0; b < n_; ++b) {
      size_t best = a * n_ + b;
      double sign = 1;
      auto offer = [&](size_t k, double s) {
        if (k >= best) return;
        best = k;
        sign = s;
      };
      offer(b * n_ + a, -1);
      if (twin_[a] >= 0 && twin_[b] >= 0) {
        offer(static_cast<size_t>(twin_[a]) * n_ + twin_[b], -1);
        offer(static_cast<size_t>(twin_[b]) * n_ + twin_[a], 1);
      }
      same_[a * n_ + b] = static_cast<uint32_t>(best);
      view_[a * n_ + b].sign = sign;
    }
}

NfpTable::~NfpTable() {
  for (size_t k = 0; k < view_.size(); ++k)
    if (same_[k] == k) delete view_[k].get();
}

// Bảng dùng chung giữa các lần giác của cùng một đơn: mỗi cặp một file trong gNfpDir, tên là mã băm của mọi thứ quyết định nội dung.
namespace {
struct Hash {
  uint64_t a = 14695981039346656037ULL, b = 0x9E3779B97F4A7C15ULL;
  void add(const void* p, size_t n) {
    const auto* c = static_cast<const unsigned char*>(p);
    for (uint64_t w; n > 0; c += std::min<size_t>(n, 8), n -= std::min<size_t>(n, 8)) {
      w = 0;
      std::memcpy(&w, c, std::min<size_t>(n, 8));
      a = (a ^ w) * 1099511628211ULL;
      a ^= a >> 32;
      b = (b + w) * 0xFF51AFD7ED558CCDULL;
      b ^= b >> 29;
    }
  }
  template <class T>
  void add(const T& v) { add(&v, sizeof v); }
  void add(const AxisTemplate& t) {
    add(t.pts.size());
    add(t.pts.data(), t.pts.size() * sizeof(Vec));
    add(t.poles.size());
    add(t.poles.data(), t.poles.size() * sizeof(Pole));
    add(t.n_poles);
    add(t.px, sizeof t.px);
    add(t.py, sizeof t.py);
    add(t.pr, sizeof t.pr);
    add(t.box);
  }
};
}  // namespace

bool Nfp::save(const std::string& path) const {
  const std::string tmp = path + "." + std::to_string(reinterpret_cast<uintptr_t>(this)) + "." + std::to_string(std::random_device{}());
  {
    std::ofstream f(tmp, std::ios::binary);
    const uint32_t n[5] = {static_cast<uint32_t>(cells_.size()), static_cast<uint32_t>(idx_.size()), static_cast<uint32_t>(edges_.size()),
                           static_cast<uint32_t>(start_.size()), static_cast<uint32_t>(span_.size())};
    auto put = [&](const void* p, size_t k) { f.write(static_cast<const char*>(p), static_cast<std::streamsize>(k)); };
    put(n, sizeof n);
    put(&x0_, sizeof x0_), put(&y0_, sizeof y0_), put(&inv_, sizeof inv_), put(&size_, sizeof size_), put(&nx_, sizeof nx_), put(&ny_, sizeof ny_);
    put(s0_, sizeof s0_), put(sinv_, sizeof sinv_), put(&scale_, sizeof scale_), put(one_, sizeof one_);
    put(cells_.data(), cells_.size() * sizeof(Cell)), put(idx_.data(), idx_.size() * sizeof idx_[0]), put(edges_.data(), edges_.size() * sizeof(Edge));
    put(start_.data(), start_.size() * sizeof start_[0]), put(span_.data(), span_.size() * sizeof span_[0]);
    f.close();
    if (!f) {
      std::remove(tmp.c_str());
      return false;
    }
  }
  if (std::rename(tmp.c_str(), path.c_str()) == 0) return true;
  std::remove(tmp.c_str());  // Windows: tiến trình khác vừa ghi xong cùng cặp
  return false;
}

bool Nfp::load(const std::string& path, bool root) {
  std::FILE* f = std::fopen(path.c_str(), "rb");
  if (!f) return false;
  bool good = true;
  auto get = [&](void* p, size_t k) { good = good && (k == 0 || std::fread(p, 1, k, f) == k); };
  uint32_t n[5] = {};
  get(n, sizeof n);
  if (good) {
    cells_.resize(n[0]), idx_.resize(n[1]), edges_.resize(n[2]), start_.resize(n[3]), span_.resize(n[4]);
    get(&x0_, sizeof x0_), get(&y0_, sizeof y0_), get(&inv_, sizeof inv_), get(&size_, sizeof size_), get(&nx_, sizeof nx_), get(&ny_, sizeof ny_);
    get(s0_, sizeof s0_), get(sinv_, sizeof sinv_), get(&scale_, sizeof scale_), get(one_, sizeof one_);
    get(cells_.data(), cells_.size() * sizeof(Cell)), get(idx_.data(), idx_.size() * sizeof idx_[0]), get(edges_.data(), edges_.size() * sizeof(Edge));
    get(start_.data(), start_.size() * sizeof start_[0]), get(span_.data(), span_.size() * sizeof span_[0]);
  }
  std::fclose(f);
  root_ = root;
  return good;
}

const Nfp& NfpTable::make(int a, int b) const {
  const size_t key = same_[static_cast<size_t>(a) * n_ + b];
  a = static_cast<int>(key / n_);
  b = static_cast<int>(key % n_);
  std::lock_guard<std::mutex> lk(lock_[(static_cast<size_t>(a) * 31 + b) % 64]);
  if (const Nfp* p = view_[key].get()) return *p;  // luồng khác vừa tính xong
  Placed pa, pb;
  pa.tmpl = &shapes_->t[a];
  pb.tmpl = &shapes_->t[b];
  const Box &ba = pa.tmpl->box, &bb = pb.tmpl->box;
  auto shift = [&](double tx, double ty) {
    pb.ox = tx;
    pb.oy = ty;
    pb.box = {bb.x0 + tx, bb.y0 + ty, bb.x1 + tx, bb.y1 + ty};
  };
  const double k_size = root_ ? pair_size(pa, pb) : 1.0;
  auto build = [&]() -> std::unique_ptr<const Nfp> {
    if (built_.fetch_add(1) >= kMaxPairs) return std::make_unique<const Nfp>();
    std::string file;
    if (!gNfpDir.empty()) {
      Hash h;
      h.add(*pa.tmpl), h.add(*pb.tmpl), h.add(kGap), h.add(kMaxGap), h.add(root_), h.add(k_size);
      char name[40];
      std::snprintf(name, sizeof name, "/%016llx%016llx", static_cast<unsigned long long>(h.a), static_cast<unsigned long long>(h.b));
      file = gNfpDir + name;
      auto old = std::make_unique<Nfp>();
      if (old->load(file, root_)) return old;
    }
    auto f = std::make_unique<const Nfp>(pa.tmpl->pts, pb.tmpl->pts, [&](double tx, double ty, double step, int n, float* out) {
      overlap_proxy_row(*pa.tmpl, *pb.tmpl, kGap, tx, ty, step, n, out);
      for (int k = 0; k < n; ++k) out[k] *= static_cast<float>(k_size);
    }, root_);
    pa.box = ba;
    for (int k = 1; k <= 64; ++k) {  // tự đối chiếu với phép thử trực tiếp ở các điểm rải đều
      const double u = k * 0.7548776662466927, v = k * 0.5698402909980532;
      const double tx = ba.x0 - bb.x1 + (u - std::floor(u)) * (ba.x1 - ba.x0 + bb.x1 - bb.x0);
      const double ty = ba.y0 - bb.y1 + (v - std::floor(v)) * (ba.y1 - ba.y0 + bb.y1 - bb.y0);
      shift(tx, ty);
      const int r = f->query(tx, ty, kGap);
      if (r >= 0 && (r == 1) != conflict(pa, pb, kGap)) return std::make_unique<const Nfp>();
    }
    if (gNfpSave && !file.empty() && f->ok()) f->save(file);
    return f;
  };
  const Nfp* p = build().release();
  if (!p->ok()) ++bad_;
  auto put = [&](int u, int v) {
    View& w = view_[static_cast<size_t>(u) * n_ + v];
    if (w.nfp.load(std::memory_order_relaxed)) return;  // cặp tự trùng với cặp đại diện: đã công bố, không ghi lại
    w.x0 = p->x0_;
    w.y0 = p->y0_;
    w.inv = p->inv_;
    w.nx = p->nx_;
    w.ny = p->ny_;
    w.cells = p->ok() ? p->cells_.data() : nullptr;
    for (int k = 0; k < 2; ++k) {
      w.s0[k] = p->s0_[k];
      w.sinv[k] = p->sinv_[k];
    }
    w.scale = p->scale_;
    w.turn = w.sign;
    w.cut.store(p->ok() ? p : nullptr, std::memory_order_release);
    w.nfp.store(p, std::memory_order_release);
  };
  put(a, b);
  put(b, a);
  if (twin_[a] >= 0 && twin_[b] >= 0) {
    put(twin_[a], twin_[b]);
    put(twin_[b], twin_[a]);
  }
  return *p;
}

namespace {
double hull_area(const Poly& p) {
  Poly q = p, h;
  std::sort(q.begin(), q.end(), [](Vec a, Vec b) { return a.x < b.x || (a.x == b.x && a.y < b.y); });
  for (int pass = 0; pass < 2; ++pass) {  // nửa dưới rồi nửa trên
    const size_t base = h.size();
    for (const Vec& v : q) {
      while (h.size() >= base + 2 && cross(h.back() - h[h.size() - 2], v - h.back()) <= 0) h.pop_back();
      h.push_back(v);
    }
    h.pop_back();
    std::reverse(q.begin(), q.end());
  }
  double s = 0;
  for (size_t k = 0; k < h.size(); ++k) s += cross(h[k], h[(k + 1) % h.size()]);
  return 0.5 * s;
}
}  // namespace

void attach_nfp(Instance& inst, bool root) {
  auto shapes = std::make_unique<NfpTable::Shapes>();
  std::vector<AxisTemplate*> owner;
  for (PieceType& t : inst.types) {
    if (t.circle) continue;
    for (int r = 0; r < 4; ++r) {
      if (!t.fit_axis[r]) continue;
      t.axis[r].nfp.reset();
      t.axis[r].hull = hull_area(t.axis[r].pts);
      owner.push_back(&t.axis[r]);
      shapes->t.push_back(t.axis[r]);
    }
  }
  const auto table = std::make_shared<const NfpTable>(std::move(shapes), root);
  for (size_t k = 0; k < owner.size(); ++k) {
    owner[k]->nfp = table;
    owner[k]->nfp_id = static_cast<int>(k);
  }
}
