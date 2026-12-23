#include "nfp.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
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
std::vector<std::pair<Vec, Vec>> border_of(const std::vector<Seg>& segs) {
  constexpr double kSame = 1e-7;
  const size_t n = segs.size();
  std::vector<Box> box(n);
  for (size_t i = 0; i < n; ++i) {
    const Vec a = segs[i].a, b = segs[i].b;
    box[i] = {std::min(a.x, b.x), std::min(a.y, b.y), std::max(a.x, b.x), std::max(a.y, b.y)};
  }
  std::vector<std::pair<Vec, Vec>> out;
  std::vector<double> cut;
  for (size_t i = 0; i < n; ++i) {
    const Vec a = segs[i].a, d = segs[i].b - a;
    const double l2 = norm2(d), len = std::sqrt(l2);
    if (len < 1e-9) continue;
    cut.assign({0.0, 1.0});
    for (size_t j = 0; j < n; ++j) {
      if (j == i || !boxes_overlap(inflate(box[i], kSame), box[j])) continue;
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
    const bool steep = std::fabs(d.y) >= std::fabs(d.x);  // bắn tia vuông góc với chiều chính của cạnh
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
      for (size_t j = 0; j < n; ++j) {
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

Nfp::Nfp(const Poly& a, const Poly& b, const Cost& cost, bool root, bool thua) : root_(root) {
  Poly nb(b);
  for (Vec& v : nb) v = {-v.x, -v.y};
  for (const auto& [p, q] : border_of(convolution(a, nb))) {
    const double l2 = norm2(q - p);
    if (l2 > 0) edges_.push_back({p.x, p.y, q.x, q.y, 1.0 / l2});
  }
  if (edges_.size() > 65000) throw std::runtime_error("NFP quá nhiều cạnh");
  const Box ba = bounds(a), bb = bounds(b);
  constexpr double pad = kMaxGap + 0.01;
  x0_ = ba.x0 - bb.x1 - pad;
  y0_ = ba.y0 - bb.y1 - pad;
  const double w = ba.x1 - bb.x0 + pad - x0_, h = ba.y1 - bb.y0 + pad - y0_;
  const double cell = std::max({std::sqrt(w * h / kCells), w / 250.0, h / 250.0});
  inv_ = 1.0 / cell;
  size_ = cell;
  nx_ = static_cast<int>(w * inv_) + 1;
  ny_ = static_cast<int>(h * inv_) + 1;
  cells_.resize(static_cast<size_t>(nx_) * ny_);
  std::vector<std::vector<uint16_t>> near(cells_.size());
  for (size_t k = 0; k < edges_.size(); ++k) {  // cạnh thuộc mọi ô mà nó tới gần hơn pad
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
      for (int i = i0; i <= i1; ++i) near[static_cast<size_t>(j) * nx_ + i].push_back(static_cast<uint16_t>(k));
    }
  }
  auto inside = [&](Vec t) {
    bool in = false;
    for (const Edge& e : edges_)
      if ((e.ay > t.y) != (e.by > t.y) && t.x < e.ax + (t.y - e.ay) * (e.bx - e.ax) / (e.by - e.ay)) in = !in;
    return in;
  };
  std::vector<float> corner(static_cast<size_t>(nx_ + 1) * (ny_ + 1), -1.0f);
  auto node_cost = [&](int i, int j) {
    float& c = corner[static_cast<size_t>(j) * (nx_ + 1) + i];
    if (c < 0) c = static_cast<float>(cost(x0_ + i * cell, y0_ + j * cell));
    return c;
  };
  auto corner_cost = [&](int i, int j) {
    if (!thua || !((i | j) & 1)) return node_cost(i, j);
    float& c = corner[static_cast<size_t>(j) * (nx_ + 1) + i];
    if (c >= 0) return c;
    // nút lẻ: trung bình các nút chẵn kề bên (nút ở mép không đủ hai phía thì tính thật)
    if (((i & 1) && i + 1 > nx_) || ((j & 1) && j + 1 > ny_)) return node_cost(i, j);
    const int i0 = i - (i & 1), i1 = i + (i & 1), j0 = j - (j & 1), j1 = j + (j & 1);
    c = 0.25f * (node_cost(i0, j0) + node_cost(i1, j0) + node_cost(i0, j1) + node_cost(i1, j1));
    return c;
  };
  for (int j = 0; j < ny_; ++j)
    for (int i = 0; i < nx_; ++i) {
      Cell& c = cells_[static_cast<size_t>(j) * nx_ + i];
      const auto& nb_e = near[static_cast<size_t>(j) * nx_ + i];
      Vec best;
      double far = -1;
      for (int r = 0; r < 5; ++r) {  // điểm mốc phải cách xa mọi cạnh để phép đếm cắt chắc chắn
        const Vec t{x0_ + (i + kRef[r][0]) * cell, y0_ + (j + kRef[r][1]) * cell};
        double d2 = 1e300;
        for (uint16_t k : nb_e) d2 = std::min(d2, point_seg_dist2(t, {edges_[k].ax, edges_[k].ay}, {edges_[k].bx, edges_[k].by}));
        if (d2 > far) {
          far = d2;
          best = t;
          c.ref = static_cast<uint8_t>(r);
        }
        if (nb_e.empty() || far > 1.0) break;
      }
      c.first = static_cast<int>(idx_.size());
      c.n = static_cast<uint16_t>(nb_e.size());
      c.in = inside(best);
      idx_.insert(idx_.end(), nb_e.begin(), nb_e.end());
      if (c.n || c.in) {
        c.c00 = corner_cost(i, j);
        c.c10 = corner_cost(i + 1, j);
        c.c01 = corner_cost(i, j + 1);
        c.c11 = corner_cost(i + 1, j + 1);
      }
    }
  make_slices();
}

void Nfp::make_slices() {
  constexpr double g = 1.0;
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
  }
  float top = 0;
  for (const Cell& c : cells_) top = std::max(top, c.c00);
  scale_ = static_cast<float>((root_ ? std::sqrt(top) : top) / deepest);
}

namespace {
struct Head {
  char magic[8];
  double x0, y0, inv, size, s0[2], sinv[2];
  float scale;
  int nx, ny, root;
  uint64_t n_cell, n_idx, n_edge, n_start, n_span;
};
constexpr char kMagic[8] = {'N', 'F', 'P', 'K', 'H', '0', '0', '1'};
}  // namespace

void Nfp::save(const std::string& path) const {
  Head h{};
  std::memcpy(h.magic, kMagic, 8);
  h.x0 = x0_, h.y0 = y0_, h.inv = inv_, h.size = size_, h.scale = scale_;
  for (int k = 0; k < 2; ++k) h.s0[k] = s0_[k], h.sinv[k] = sinv_[k];
  h.nx = nx_, h.ny = ny_, h.root = root_;
  h.n_cell = cells_.size(), h.n_idx = idx_.size(), h.n_edge = edges_.size(), h.n_start = start_.size(), h.n_span = span_.size();
  // ghi file tạm tên riêng rồi đổi tên: tiến trình khác không bao giờ thấy file dở dang
  static const unsigned tag = std::random_device{}();
  static std::atomic<unsigned> count{0};
  const std::string tmp = path + ".tmp" + std::to_string(tag) + "." + std::to_string(count.fetch_add(1));
  {
    std::ofstream f(tmp, std::ios::binary);
    auto put = [&](const void* p, size_t n) { f.write(static_cast<const char*>(p), static_cast<std::streamsize>(n)); };
    put(&h, sizeof h);
    put(cells_.data(), cells_.size() * sizeof(Cell));
    put(idx_.data(), idx_.size() * sizeof(uint16_t));
    put(edges_.data(), edges_.size() * sizeof(Edge));
    put(start_.data(), start_.size() * sizeof(uint16_t));
    put(span_.data(), span_.size() * sizeof span_[0]);
    f.close();
    if (!f) {
      std::remove(tmp.c_str());
      return;
    }
  }
  if (std::rename(tmp.c_str(), path.c_str()) != 0) std::remove(tmp.c_str());  // Windows: đích đã có thì bỏ
}

bool Nfp::load(const std::string& path) {
  std::ifstream f(path, std::ios::binary);
  if (!f) return false;
  Head h{};
  auto get = [&](void* p, size_t n) { return static_cast<bool>(f.read(static_cast<char*>(p), static_cast<std::streamsize>(n))); };
  if (!get(&h, sizeof h) || std::memcmp(h.magic, kMagic, 8) != 0) return false;
  if (h.nx < 1 || h.ny < 1 || h.nx > 4096 || h.ny > 4096 || h.n_cell != static_cast<uint64_t>(h.nx) * h.ny || h.n_edge > 65000 ||
      h.n_idx > (1u << 26) || h.n_start > 4 * (kSlices + 1) || h.n_span > 65535)
    return false;
  cells_.resize(h.n_cell), idx_.resize(h.n_idx), edges_.resize(h.n_edge), start_.resize(h.n_start), span_.resize(h.n_span);
  if (!get(cells_.data(), cells_.size() * sizeof(Cell)) || !get(idx_.data(), idx_.size() * sizeof(uint16_t)) ||
      !get(edges_.data(), edges_.size() * sizeof(Edge)) || !get(start_.data(), start_.size() * sizeof(uint16_t)) ||
      !get(span_.data(), span_.size() * sizeof span_[0])) {
    cells_.clear();
    return false;
  }
  x0_ = h.x0, y0_ = h.y0, inv_ = h.inv, size_ = h.size, scale_ = h.scale;
  for (int k = 0; k < 2; ++k) s0_[k] = h.s0[k], sinv_[k] = h.sinv[k];
  nx_ = h.nx, ny_ = h.ny, root_ = h.root != 0;
  return true;
}

struct NfpTable::Shapes {
  std::vector<AxisTemplate> t;
};

NfpTable::NfpTable(std::unique_ptr<Shapes> shapes, bool root) : n_(shapes->t.size()), root_(root), shapes_(std::move(shapes)), view_(n_ * n_) {
  for (size_t a = 0; a < n_; ++a)
    for (size_t b = 0; b < a; ++b) view_[a * n_ + b].sign = -1;
  const char* v = std::getenv("KH_NFP_THUA");
  thua_ = v && *v && std::atoi(v) != 0;
  if (const char* d = std::getenv("KH_NFP_THU_MUC")) kho_ = d;
}

NfpTable::~NfpTable() {
  for (size_t a = 0; a < n_; ++a)
    for (size_t b = a; b < n_; ++b) delete view_[a * n_ + b].get();
}

namespace {
// Khóa của một cặp khuôn: mọi thứ quyết định nội dung NFP (đỉnh, cực, hệ số phạt). `seed` cho hai băm độc lập.
uint64_t shape_key(const AxisTemplate& a, const AxisTemplate& b, double k_size, uint64_t seed) {
  uint64_t h = 0xcbf29ce484222325ULL ^ (seed * 0x9E3779B97F4A7C15ULL);
  auto mix = [&](double v) {
    uint64_t u;
    std::memcpy(&u, &v, sizeof u);
    h = (h ^ u) * 0x100000001b3ULL;
    h ^= h >> 29;
  };
  mix(k_size);
  mix(kGap);
  for (const AxisTemplate* t : {&a, &b}) {
    mix(static_cast<double>(t->pts.size()));
    for (const Vec& v : t->pts) mix(v.x), mix(v.y);
    mix(static_cast<double>(t->poles.size()));
    for (const Pole& p : t->poles) mix(p.c.x), mix(p.c.y), mix(p.r);
    mix(t->n_poles);
  }
  return h;
}
}  // namespace

const Nfp& NfpTable::make(int a, int b) const {
  if (a > b) std::swap(a, b);
  View &fwd = view_[static_cast<size_t>(a) * n_ + b], &rev = view_[static_cast<size_t>(b) * n_ + a];
  std::lock_guard<std::mutex> lk(lock_[(static_cast<size_t>(a) * 31 + b) % 64]);
  if (const Nfp* p = fwd.get()) return *p;  // luồng khác vừa tính xong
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
  std::string file;
  if (!kho_.empty()) {
    char name[40];
    std::snprintf(name, sizeof name, "%016llx%016llx.nfp", static_cast<unsigned long long>(shape_key(*pa.tmpl, *pb.tmpl, k_size, 1 + 4 * root_ + 8 * thua_)),
                  static_cast<unsigned long long>(shape_key(*pa.tmpl, *pb.tmpl, k_size, 2 + 4 * root_ + 8 * thua_)));
    file = kho_ + "/" + name;
  }
  auto build = [&]() -> std::unique_ptr<const Nfp> {
    if (built_.fetch_add(1) >= kMaxPairs) return std::make_unique<const Nfp>();
    if (!file.empty()) {
      auto g = std::make_unique<Nfp>();
      if (g->load(file)) return g;
    }
    auto f = std::make_unique<Nfp>(pa.tmpl->pts, pb.tmpl->pts, [&](double tx, double ty) {
      shift(tx, ty);
      return k_size * overlap_proxy(pa, pb, kGap);
    }, root_, thua_);
    pa.box = ba;
    for (int k = 1; k <= 64; ++k) {  // tự đối chiếu với phép thử trực tiếp ở các điểm rải đều
      const double u = k * 0.7548776662466927, v = k * 0.5698402909980532;
      const double tx = ba.x0 - bb.x1 + (u - std::floor(u)) * (ba.x1 - ba.x0 + bb.x1 - bb.x0);
      const double ty = ba.y0 - bb.y1 + (v - std::floor(v)) * (ba.y1 - ba.y0 + bb.y1 - bb.y0);
      shift(tx, ty);
      const int r = f->query(tx, ty, kGap);
      if (r >= 0 && (r == 1) != conflict(pa, pb, kGap)) return std::make_unique<const Nfp>();
    }
    pa.box = ba;
    if (!file.empty()) f->save(file);
    return f;
  };
  const Nfp* p = build().release();
  if (!p->ok()) ++bad_;
  fwd.nfp.store(p, std::memory_order_release);
  rev.nfp.store(p, std::memory_order_release);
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
