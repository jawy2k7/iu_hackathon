// Vùng va chạm (NFP) tính sẵn cho từng cặp khuôn mảnh có góc cố định.
// Với A đứng yên và B dời một đoạn t, hai mảnh chồng nhau đúng khi t nằm trong A ⊕ (−B), và khoảng cách giữa
// chúng bằng khoảng cách từ t tới vùng đó. Vì vậy thử va chạm chỉ còn là thử một điểm với một đa giác.
#pragma once
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <functional>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

#include "geom.hpp"

// Khe lớn nhất mà bảng trả lời đúng; phải đặt trước khi dựng bảng (so_do.cpp nới ra khi đơn cần khe lớn hơn 1 mm).
inline double kMaxGap = 1.05;

struct AxisTemplate;
struct Instance;

class Nfp {
 public:
  Nfp() = default;  // không dùng được: mọi truy vấn phải thử trực tiếp
  bool ok() const { return !cells_.empty(); }
  using Cost = std::function<double(double, double)>;  // độ chồng (điểm số dẫn đường) khi B dời (tx, ty)
  // root: hàm phạt là căn bậc hai của `cost`
  // thua: chỉ tính độ chồng ở nút chẵn của lưới ô, nút lẻ nội suy (dựng nhanh hơn, điểm dẫn đường thô hơn)
  Nfp(const Poly& a, const Poly& b, const Cost& cost, bool root = false, bool thua = false);  // a, b: đa giác đơn, ngược chiều kim đồng hồ
  // Ghi / đọc file để tiến trình sau khỏi dựng lại. Đọc trả về false nếu không có file hoặc file hỏng.
  void save(const std::string& path) const;
  bool load(const std::string& path);

  // 1: gần hơn g, 0: cách ít nhất g, -1: sát ngưỡng quá, phải thử lại bằng phép thử chính xác.
  int query(double tx, double ty, double g) const {
    if (g > kMaxGap || !ok()) return -1;
    const double u = (tx - x0_) * inv_, v = (ty - y0_) * inv_;
    if (!(u >= 0 && v >= 0 && u < nx_ && v < ny_)) return 0;  // ngoài hộp bao đã nới hơn kMaxGap
    const Cell& c = cells_[static_cast<size_t>(static_cast<int>(v)) * nx_ + static_cast<int>(u)];
    // không có biên nào ở gần ô: cả ô cùng trong hoặc cùng ngoài
    return c.n == 0 ? c.in : near_edge(c, tx, ty, u - std::floor(u), v - std::floor(v), g);
  }

  // Ô chứa vị trí (tx, ty); nullptr nếu ở ngoài hộp bao (không va chạm).
  struct Cell;
  const Cell* locate(double tx, double ty, float& fu, float& fv) const {
    const double u = (tx - x0_) * inv_, v = (ty - y0_) * inv_;
    if (!(u >= 0 && v >= 0 && u < nx_ && v < ny_)) return nullptr;
    const int i = static_cast<int>(u), j = static_cast<int>(v);
    fu = static_cast<float>(u - i);
    fv = static_cast<float>(v - j);
    return &cells_[static_cast<size_t>(j) * nx_ + i];
  }
  struct alignas(32) Cell {
    int first = 0;
    uint16_t n = 0;   // số cạnh ở gần ô
    bool in = false;  // điểm mốc (hoặc cả ô, nếu n = 0) nằm trong vùng va chạm
    uint8_t ref = 0;  // điểm mốc: kRef[ref]
    float c00 = 0, c10 = 0, c01 = 0, c11 = 0;  // độ chồng ở bốn góc ô
    double raw(float u, float v) const { return (1 - v) * ((1 - u) * c00 + u * c10) + v * ((1 - u) * c01 + u * c11); }
  };

  double cost(const Cell& c, float u, float v) const { return root_ ? std::sqrt(c.raw(u, v)) : c.raw(u, v); }

  // (u, v): vị trí của t trong ô, từ 0 tới 1.
  int near_edge(const Cell& c, double tx, double ty, double u, double v, double g) const {
    bool in = c.in;
    // Trong/ngoài của điểm mốc trong ô đã biết; mỗi lần đoạn mốc → t cắt biên thì đổi phía.
    const double sx = (u - kRef[c.ref][0]) * size_, sy = (v - kRef[c.ref][1]) * size_;
    const Vec p{tx - sx, ty - sy};
    double d2 = 1e300;
    for (int k = c.first, e = c.first + c.n; k < e; ++k) {
      const Edge& s = edges_[idx_[k]];
      const double rx = tx - s.ax, ry = ty - s.ay;
      const double side_a = sx * (s.ay - p.y) - sy * (s.ax - p.x), side_b = sx * (s.by - p.y) - sy * (s.bx - p.x);
      const double dx = s.bx - s.ax, dy = s.by - s.ay;
      const double side_t = dx * ry - dy * rx, side_p = dx * (p.y - s.ay) - dy * (p.x - s.ax);
      in ^= ((side_a > 0) != (side_b > 0)) & ((side_t > 0) != (side_p > 0));
      double w = (rx * dx + ry * dy) * s.il2;
      w = w < 0.0 ? 0.0 : (w > 1.0 ? 1.0 : w);
      const double qx = rx - w * dx, qy = ry - w * dy, q = qx * qx + qy * qy;
      d2 = q < d2 ? q : d2;
    }
    if (in || d2 < (g - kTol) * (g - kTol)) return 1;
    return d2 > (g + kTol) * (g + kTol) ? 0 : -1;
  }
  // Lát cắt của vùng va chạm (kể cả khe) trên đường thẳng song song trục `axis` (0: x, 1: y), ở tọa độ `at` của
  // trục kia. Gọi f(lo, hi, depth) cho từng khoảng; nội suy giữa hai lát gần nhất nên chỉ dùng để đề xuất vị trí.
  template <class F>
  void slice(int axis, double at, F&& f) const {
    const double k = (at - s0_[axis]) * sinv_[axis];
    if (!(k >= 0 && k < kSlices - 1)) return;
    const int a = static_cast<int>(k);
    const float w = static_cast<float>(k - a);
    const uint16_t* st = &start_[axis * (kSlices + 1) + a];
    const float edge = static_cast<float>(std::min(k, kSlices - 1 - k) / sinv_[axis]);  // độ sâu theo trục kia
    if (st[1] - st[0] == st[2] - st[1]) {
      for (int p = st[0], q = st[1]; p < st[1]; ++p, ++q)
        f((1 - w) * span_[p][0] + w * span_[q][0], (1 - w) * span_[p][1] + w * span_[q][1], edge);
    } else {
      const int r = w < 0.5f ? 0 : 1;
      for (int p = st[r]; p < st[r + 1]; ++p) f(span_[p][0], span_[p][1], edge);
    }
  }
  void prefetch_slice(int axis, double at) const {
    const double k = (at - s0_[axis]) * sinv_[axis];
    if (k >= 0 && k < kSlices - 1) __builtin_prefetch(&start_[axis * (kSlices + 1) + static_cast<int>(k)]);
  }
  float scale() const { return scale_; }  // độ chồng tương ứng 1 mm chồng sâu
  int n_edges() const { return static_cast<int>(edges_.size()); }

 private:
  static constexpr double kTol = 1e-7, kCells = 1024;
  struct Edge {
    double ax, ay, bx, by, il2;
  };
  static constexpr double kRef[5][2] = {{0.5, 0.5}, {0.31, 0.37}, {0.71, 0.29}, {0.27, 0.73}, {0.67, 0.61}};
  double x0_ = 0, y0_ = 0, inv_ = 0, size_ = 0;  // gốc và cạnh ô
  int nx_ = 1, ny_ = 1;
  std::vector<Cell> cells_;
  std::vector<uint16_t> idx_;
  std::vector<Edge> edges_;
  static constexpr int kSlices = 64;
  double s0_[2] = {0, 0}, sinv_[2] = {0, 0};
  float scale_ = 1;
  bool root_ = false;
  std::vector<uint16_t> start_;
  std::vector<std::array<float, 2>> span_;
  void make_slices();
};

// Bảng NFP của một bộ loại mảnh; mỗi cặp chỉ được tính khi cần tới lần đầu, nhiều luồng dùng chung.
class NfpTable {
 public:
  struct Shapes;
  // root: phạt mỗi cặp bằng sqrt(độ chồng * cỡ hai mảnh) (xem pair_size), thay cho độ chồng
  explicit NfpTable(std::unique_ptr<Shapes> shapes, bool root = false);
  bool root() const { return root_; }
  ~NfpTable();
  NfpTable(const NfpTable&) = delete;
  NfpTable& operator=(const NfpTable&) = delete;
  // Cặp có thứ tự (a, b), kèm sẵn vài số để tìm ô mà không phải đọc thêm bộ nhớ.
  struct View {
    std::atomic<const Nfp*> nfp{nullptr};
    double sign = 1;  // NFP chỉ tính cho a <= b; cặp ngược lại dùng chung với độ dời đổi dấu
    const Nfp* get() const { return nfp.load(std::memory_order_acquire); }
  };
  int unusable() const { return bad_; }  // số cặp phải quay về phép thử trực tiếp
  const View* row(int a) const { return &view_[static_cast<size_t>(a) * n_]; }
  const Nfp& get(int a, int b) const {  // có thể là NFP không dùng được (ok() = false)
    const Nfp* p = row(a)[b].get();
    return p ? *p : make(a, b);
  }
  int query(int a, int b, double tx, double ty, double g) const {
    const double s = a <= b ? 1.0 : -1.0;
    return get(a, b).query(s * tx, s * ty, g);
  }

 private:
  size_t n_;
  bool root_;
  bool thua_ = false;  // KH_NFP_THUA
  std::string kho_;    // KH_NFP_THU_MUC: thư mục lưu NFP giữa các lần chạy (rỗng: không lưu)
  std::unique_ptr<Shapes> shapes_;
  mutable std::vector<View> view_;
  mutable std::mutex lock_[64];
  mutable std::atomic<int> built_{0}, bad_{0};
  static constexpr int kMaxPairs = 40000;  // khoảng 2 GB; quá mức này thì các cặp mới thử trực tiếp
  const Nfp& make(int a, int b) const;
};

// Gắn bảng NFP vào khuôn các góc được phép của mọi loại mảnh đa giác trong inst.
// Đường tích chập của a và -b: bao mọi độ dời t làm b + t chồng lên a (có thể thừa đoạn nằm bên trong).
std::vector<std::pair<Vec, Vec>> contact_curve(const Poly& a, const Poly& b);
void attach_nfp(Instance& inst, bool root = false);
