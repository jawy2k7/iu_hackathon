// Placed items, exact collision tests with the 1 mm kerf, overlap proxy, spatial grid and the
// incremental collision graph used by the local search.
#pragma once
#include <array>
#include <cstdint>
#include <limits>
#include <memory>
#include <utility>
#include <vector>

#include "shape.hpp"

// Khe dùng khi tìm: khe của đề (1 mm) + 1,5e-4 dự phòng. Chỉ `nest so-do` đổi giá trị này, một lần, trước khi tạo luồng.
inline double kGap = 1.0 + 1.5e-4;
constexpr size_t kFlatScanLimit = 600;  // nhiều mảnh hơn thì tra lưới ô

struct Pose {
  double th = 0, x = 0, y = 0;  // world = Rot(th) * local + (x, y)
};

struct Item {
  int type;
  Pose pose;
};

struct Placed {  // world-frame geometry of one item; hot fields fit in the first 64-byte cache line
  Box box{};
  const AxisTemplate* tmpl = nullptr;  // non-null => zero-copy (*tmpl) shifted by (ox, oy)
  double ox = 0.0, oy = 0.0;
  double r = 0.0;
  bool circle = false;
  bool poles_inside = false;
  std::shared_ptr<const AxisTemplate> own;  // giữ sống *tmpl khi khuôn là của một góc nghiêng (pin_template)
  // Fallback storage used ONLY when tmpl == nullptr (non-90° free rotation or world_original):
  Poly pts;
  std::vector<Box> edge_boxes;
  std::vector<Pole> poles;

  Placed() = default;
  Placed(const Placed& o)
      : box(o.box), tmpl(o.tmpl), ox(o.ox), oy(o.oy), r(o.r), circle(o.circle), poles_inside(o.poles_inside), own(o.own) {
    if (!tmpl) {
      pts = o.pts;
      edge_boxes = o.edge_boxes;
      poles = o.poles;
    }
  }
  Placed& operator=(const Placed& o) {
    if (this == &o) return *this;
    box = o.box;
    tmpl = o.tmpl;
    ox = o.ox;
    oy = o.oy;
    r = o.r;
    circle = o.circle;
    poles_inside = o.poles_inside;
    own = o.own;
    if (!tmpl) {
      pts = o.pts;
      edge_boxes = o.edge_boxes;
      poles = o.poles;
    }
    return *this;
  }
  Placed(Placed&& o) noexcept
      : box(o.box), tmpl(o.tmpl), ox(o.ox), oy(o.oy), r(o.r), circle(o.circle), poles_inside(o.poles_inside), own(std::move(o.own)) {
    if (!tmpl) {
      pts = std::move(o.pts);
      edge_boxes = std::move(o.edge_boxes);
      poles = std::move(o.poles);
    }
  }
  Placed& operator=(Placed&& o) noexcept {
    if (this == &o) return *this;
    box = o.box;
    tmpl = o.tmpl;
    ox = o.ox;
    oy = o.oy;
    r = o.r;
    circle = o.circle;
    poles_inside = o.poles_inside;
    own = std::move(o.own);
    if (!tmpl) {
      pts = std::move(o.pts);
      edge_boxes = std::move(o.edge_boxes);
      poles = std::move(o.poles);
    }
    return *this;
  }
};

Poly placed_pts(const Placed& g);

void transform_shape(const PieceType& t, const Pose& p, Placed& out);
// Như transform_shape, nhưng góc nghiêng cũng được dựng thành khuôn dùng chung: dời/so va chạm nhanh như góc trục.
void pin_template(const PieceType& t, const Pose& p, Placed& out);
void transform_axis(const PieceType& t, int rot, double dx, double dy, Placed& out);
void translate(Placed& g, double dx, double dy);
void translated(const Placed& src, double dx, double dy, Placed& out);  // out = src moved by (dx, dy)
bool conflict(const Placed& a, const Placed& b, double g);  // true if distance < g
// Stops early (with a value above `limit`) once the sum exceeds limit: every term is positive.
void overlap_proxy_row(const AxisTemplate& a, const AxisTemplate& b, double g, double tx, double ty, double step, int n, float* out);
double overlap_proxy(const Placed& a, const Placed& b, double g,
                     double limit = std::numeric_limits<double>::infinity());

// Độ chồng của một cặp: 0 nếu cách nhau ít nhất g = kGap, ngược lại > 0. Cặp có NFP thì tra một lần được cả hai.
// root: phạt bằng sqrt(độ chồng * pair_size) như sparrow, thay cho độ chồng.
constexpr double kNoLimit = std::numeric_limits<double>::infinity();
double pair_cost(const Placed& a, const Placed& b, double limit = kNoLimit, bool root = false);
double pair_size(const Placed& a, const Placed& b);  // trung bình nhân diện tích bao lồi, đơn vị 100 cm2

class Grid {
 public:
  void init(double max_x, double max_y, double cell);
  void clear();
  void insert(int id, const Box& b);
  void erase(int id, const Box& b);
  template <class F>
  bool query(const Box& b, F&& f) const {  // f(id) returns true to stop; ids may repeat
    int i0, i1, j0, j1;
    range(b, i0, i1, j0, j1);
    for (int j = j0; j <= j1; ++j)
      for (int i = i0; i <= i1; ++i)
        for (int id : cells_[static_cast<size_t>(j) * nx_ + i])
          if (f(id)) return true;
    return false;
  }

 private:
  double cell_ = 1;
  int nx_ = 1, ny_ = 1;
  std::vector<std::vector<int>> cells_;
  void range(const Box& b, int& i0, int& i1, int& j0, int& j1) const;
};

class Layout {
 public:
  Layout(const Instance& inst, double strip);

  const Instance& inst() const { return *inst_; }
  double strip;  // container is [0, strip] x [0, W]; when periodic, strip is the period along x
  // Periodic along x: an item's left edge stays in [0, strip) and it also collides with every
  // other item shifted by +-strip, so copies of the layout laid every `strip` mm never overlap.
  bool periodic = false;
  bool pin_tilt = false;  // dựng khuôn cho cả góc nghiêng (bật cùng --nen)
  std::vector<Item> items;
  std::vector<Placed> geo;

  void rebuild(const std::vector<Item>& its, double new_strip);
  int add(int type, const Pose& p, const Placed& g);
  void set_pose(int i, const Pose& p, const Placed& g);
  double eval(int i, const Placed& cand, double upper) const;  // weighted overlap with all others
  // Các vị trí ít chồng nhất khi trượt mảnh i (khuôn tm) dọc trục `axis` trong [lo, hi], trục kia giữ ở `at`.
  // Ước lượng bằng lát cắt NFP; trả về số vị trí (tối đa k), tốt nhất đứng đầu.
  int line_minima(int i, const AxisTemplate& tm, int axis, double at, double lo, double hi, double* out, int k, bool first = false) const;
  double current_cost(int i) const;                            // O(deg) exact weighted overlap at current pose
  // Gom các mảnh mà mảnh i (khuôn tm, hộp bao b khi đặt ở (x, y)) còn có thể chạm khi dời không quá `reach` mm mỗi trục, xếp mảnh
  // đang chồng nhiều lên trước. false: có mảnh không tra được bằng NFP hoặc quá đông, phải dùng eval().
  bool focus(int i, const AxisTemplate& tm, const Box& b, double x, double y, double reach) const;
  // Như eval() cho khuôn vừa gom đặt ở (x, y): cùng kết quả tới từng bit nếu không quá `upper`, quá thì trả một số lớn hơn `upper`.
  double focus_eval(double x, double y, double upper) const;
  bool is_free(int i, const Placed& cand) const;               // i = -1 for an item not in the layout
  bool colliding(int i) const { return !coll_[i].empty(); }
  int coll_degree(int i) const { return static_cast<int>(coll_[i].size()); }
  const std::vector<std::pair<int, double>>& coll_neighbors(int i) const { return coll_[i]; }
  int n_pairs() const { return npairs_; }
  double total_overlap() const { return npairs_ ? total_ov_ : 0.0; }
  bool rooted() const { return root_; }
  // Cận trên của giá phạt khi mảnh i chỉ chồng một mảnh cỡ nó, sâu `depth` mm, với trọng số lớn nhất đang có của nó.
  double shallow_cost(int i, double depth) const;
  double max_x() const;
  double pair_weight(int i, int j) const { return weight(i, j); }

  void reset_weights();
  void update_weights(double ml, double mu, double decay);

 private:
  const Instance* inst_;
  Grid grid_;
  bool use_grid_ = false;
  // Cho phép tra NFP theo lô: chỉ số khuôn (-1: thử trực tiếp) và độ dời của từng mảnh, để liền nhau.
  const NfpTable* tab_ = nullptr;
  bool root_ = false;  // hàm phạt kiểu căn bậc hai (NfpTable::root)
  std::vector<int> nid_;
  std::vector<double> ox_, oy_;
  // Hộp bao xếp phẳng để quét thẳng khi N <= kFlatScanLimit; đệm cho tròn 8 bằng hộp rỗng không chạm gì.
  std::vector<float> bx0_, by0_, bx1_, by1_;
  void pad_boxes(size_t n);
  // Gọi f(j) với mọi mảnh j < n có hộp bao (thêm khe) chạm hộp b; f trả về true để dừng.
  template <class F>
  bool scan_boxes(const Box& b, int n, F&& f) const;
  std::vector<std::vector<std::pair<int, double>>> coll_;
  double total_ov_ = 0;
  int npairs_ = 0;
  std::vector<std::vector<std::pair<int, double>>> w_adj_;  // sparse GLS weights (> 1.0)
  mutable std::vector<double> row_w_;                       // L1-cache flat weights for active_row_
  mutable int active_row_ = -1;
  mutable std::vector<uint32_t> stamp_;
  mutable uint32_t cur_stamp_ = 0;
  mutable Placed img_;    // periodic image of a candidate
  // Các mảnh quanh mảnh đang dời, mỗi số một mảng để tính 4 mảnh một lúc; đệm cho tròn 4 bằng ô không chạm gì.
  static constexpr int kAround = 60;
  struct Around {
    int n = 0;
    const AxisTemplate* tm = nullptr;
    alignas(32) double sign[kAround + 4], ox[kAround + 4], oy[kAround + 4], shift[kAround + 4];
    alignas(32) double x0[kAround + 4], y0[kAround + 4], inv[kAround + 4], nx[kAround + 4], ny[kAround + 4];
    alignas(32) double w[kAround + 4];
    const Nfp::Cell* cells[kAround + 4];
    const Nfp* f[kAround + 4];
    alignas(16) int row[kAround + 4];
    int j[kAround + 4], at[kAround + 4];  // at: thứ tự cộng của eval()
  };
  mutable Around ar_;
  double overhang_ = 0;   // how far items reach past x = strip (never underestimated; reset by rebuild)

  struct Near {
    const Nfp* f;
    double k, sinv;  // chỉ số lát, số lát mỗi mm
    double w, base;  // hệ số phạt, tọa độ của mảnh dọc đường quét
    bool ahead;      // cặp tra đúng chiều dấu
  };
  struct Spans {  // các khoảng chồng trên đường quét, mỗi số một mảng
    std::vector<float> a, b;
    std::vector<double> k, sinv, w, base;
    void resize(size_t n) {
      n += 4;
      a.resize(n), b.resize(n), k.resize(n), sinv.resize(n), w.resize(n), base.resize(n);
    }
  };
  mutable std::vector<Near> near_;                 // bộ nhớ tạm của line_minima
  mutable Spans spans_;
  mutable std::vector<std::array<double, 2>> bin_;  // tổng hệ số (dốc, chặn) của các đoạn thẳng bắt đầu trong ô
  mutable std::vector<uint8_t> mark_;               // các ô của bin_ đang khác 0
  mutable std::vector<double> cand_x_;
  mutable std::vector<int> cand_b_, order_;         // ô của từng ứng viên; các ô khác 0 theo thứ tự
  void invalidate_row_w() const;
  void prepare_row_w(int i) const;
  void set_box(int i, const Placed& g);
  struct Hit {  // một mảnh có hộp bao chạm ứng viên, và ô NFP phải đọc
    int j;
    float u, v;
    const Nfp* nfp;  // nullptr: thử trực tiếp
    const Nfp::Cell* cell;
  };
  template <class F>
  bool hits(int i, const Placed& c, F&& f) const;
  double hit_cost(const Placed& c, const Hit& h, double limit) const;
  void enable_grid();

  // Calls f(c) and, when periodic, f on the images of c at -strip / +strip that can touch an item.
  // f must not call images() again (img_ is shared), and a Layout is used by one thread only.
  template <class F>
  bool images(const Placed& c, F&& f) const {
    if (f(c)) return true;
    if (!periodic) return false;
    if (c.box.x1 > strip - kGap) {
      translated(c, -strip, 0, img_);
      if (f(img_)) return true;
    }
    if (c.box.x0 < overhang_ + kGap) {
      translated(c, strip, 0, img_);
      if (f(img_)) return true;
    }
    return false;
  }

  uint32_t next_stamp() const;
  double weight(int i, int j) const;
  void link(int i);
  void unlink(int i);
};
