#include "hang.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <mutex>
#include <thread>

namespace {

constexpr double kStep = 2.0;   // bước lưới ngang của bảng độ cao (mm); chỉ dùng để dựng, va chạm vẫn thử bằng vector
constexpr int kSamples = 48;    // số cột đo độ cao trên cùng
constexpr float kNone = -1e9f;
constexpr double kFloatEdge = 0.002;  // tọa độ ở đây là float: chừa một chút ở hai mép khổ, không thì bản vẽ thò ra ngoài

double env(const char* n, double d) { return std::getenv(n) ? std::atof(std::getenv(n)) : d; }
const double kPad = env("SA_PAD", 0.5);
const bool kNest = env("SA_KE", 0) > 0;       // mảnh kề nhau trong hàng được lồng vào chỗ lõm của nhau
const double kNestPen = env("SA_KE_PHAT", 0.3), kNestOk = env("SA_KE_OK", 2.0);  // điểm phạt mỗi mm lồng quá; tổng mm lồng quá chấp nhận được
constexpr double kDy = 4.0;                  // bước độ lệch cao của bảng lồng (mm)
const double kHigh = env("SA_HIGH", 6.0), kMax = env("SA_MAX", 0.3);

double left_s(const Deadline& dl) {
  return std::chrono::duration<double>(dl.t - std::chrono::steady_clock::now()).count();
}

// Bảng độ cao thả giữa các loại mảnh lớn.
struct Table {
  int n = 0, half = 0;                 // half > 0: khuôn i xoay 180 độ là khuôn i + half
  std::vector<int> type, axis;         // loại mảnh và góc của khuôn
  std::vector<Box> box;                // khung bao theo gốc mảnh
  std::vector<float> w, y0, y1;        // bề rộng kể cả khe, đáy và đỉnh khung
  std::vector<int16_t> flat;           // độ cao tính bằng 1/16 mm, các cặp nối tiếp nhau
  std::vector<const int16_t*> mid;     // ô giữa của cặp (a, b)
  std::vector<float> most;             // độ cao lớn nhất của cặp (a, b)
  std::vector<float> unlike;           // độ khác hình của cặp (a, b): 0 nếu trùng nhau

  // Độ cao của b khi thả lên a, pair = a * n + b. dc: tâm khung b trừ tâm khung a; |dc| phải nhỏ hơn tổng hai nửa bề rộng.
  float height(size_t pair, float dc) const {
    return 0.0625f * static_cast<float>(mid[pair][static_cast<int>(dc * static_cast<float>(1.0 / kStep) + 4096.5f) - 4096]);
  }
  std::vector<std::vector<float>> nest;  // nest[a * n + b][k]: khung b (bên phải) lồng được vào khung a chừng nào khi tâm b lệch cao k * kDy

  // Chừng lồng được (mm) của b vào bên phải a, dy: độ cao tâm khung b trừ tâm khung a.
  float lap(int a, int b, float dy) const {
    const std::vector<float>& v = nest[static_cast<size_t>(a) * n + b];
    const int m = static_cast<int>(v.size() / 2), k = static_cast<int>(std::floor(dy * static_cast<float>(1.0 / kDy))) + m;
    return k < 0 ? v.front() : k + 1 >= static_cast<int>(v.size()) ? v.back() : std::min(v[k], v[k + 1]);
  }
  float mid_y(int i) const { return 0.5f * (y0[i] + y1[i]); }
  double centre(int i) const { return 0.5 * (box[i].x0 + box[i].x1); }
  int reach(int a, int b) const { return static_cast<int>(0.5 * (w[a] + w[b]) / kStep) + 1; }

  // Bảng của mọi cặp (a, b) với a cho trước.
  void build(const Instance& inst, int a) {
    std::vector<float> u;
    for (int b = 0; b < n; ++b) {
      const int R = reach(a, b);
      u.assign(2 * R + 1, kNone);
      const double shift = centre(b) - centre(a), pad = kGap + kPad * kStep;
      for (const auto& [p, q] : contact_curve(inst.types[type[a]].axis[axis[a]].pts, inst.types[type[b]].axis[axis[b]].pts)) {
        const Vec l = p.x <= q.x ? p : q, r = p.x <= q.x ? q : p;
        const double d = r.x - l.x;
        const int c0 = std::max(0, static_cast<int>(std::ceil((l.x + shift - pad) / kStep)) + R);
        const int c1 = std::min(2 * R, static_cast<int>(std::floor((r.x + shift + pad) / kStep)) + R);
        for (int c = c0; c <= c1; ++c) {
          const double x = (c - R) * kStep - shift;
          auto at = [&](double s) {
            s = std::clamp(s, l.x, r.x);
            return d < 1e-9 ? std::max(l.y, r.y) : l.y + (r.y - l.y) * (s - l.x) / d;
          };
          u[c] = std::max(u[c], static_cast<float>(std::max(at(x - pad), at(x + pad)) + kGap));
        }
      }
      int16_t* to = const_cast<int16_t*>(mid[static_cast<size_t>(a) * n + b]) - R;
      most[static_cast<size_t>(a) * n + b] = *std::max_element(u.begin(), u.end()) + 0.0625f;
      for (size_t c = 0; c < u.size(); ++c) to[c] = static_cast<int16_t>(std::ceil(std::clamp(u[c] * 16.0f, -32000.0f, 32000.0f)));
    }
  }
};

using Cells = std::array<uint64_t, 2>;  // tập ô, bản vẽ chia ngang thành 128 ô
Cells operator|(const Cells& a, const Cells& b) { return {a[0] | b[0], a[1] | b[1]}; }
bool meet(const Cells& a, const Cells& b) { return ((a[0] & b[0]) | (a[1] & b[1])) != 0; }

struct Piece {
  int t = 0;
  float g = 0;         // chỗ hở ngay trước mảnh
  float x = 0, y = 0;  // tâm ngang của khung, gốc dọc
  float h = 0;         // nửa bề rộng khung (kể cả khe)
  uint8_t c0 = 0, c1 = 0;  // các ô bị che, bản vẽ chia ngang thành 128 ô
};

constexpr int kMaxRow = 96;
constexpr int kMaxLook = 16;  // số hàng xét nhiều nhất khi gặp hàng thưa

struct Row {  // cỡ cố định để chép nhanh, không cấp phát
  int n = 0;
  double w = 0, s = 0;  // tổng bề rộng các mảnh, tổng chỗ hở trước các mảnh (phần dư còn lại nằm cuối hàng)
  double bad = 0;       // tổng mm các mảnh kề nhau lồng quá chỗ lõm
  Piece p[kMaxRow];
  Row() = default;
  Row(const Row& o) { *this = o; }
  Row& operator=(const Row& o) {
    n = o.n;
    w = o.w;
    s = o.s;
    bad = o.bad;
    std::copy(o.p, o.p + o.n, p);
    return *this;
  }
};

struct Stack {
  std::vector<Row> rows;
  double cost = 1e18, over = 1e18;
  double bad = 0, sky = 1e18;  // cost = sky + kNestPen * bad
};


}  // namespace

struct RowShared {
  std::once_flag once;
  Table T;
  std::vector<int> pool, rest;  // khuôn của từng mảnh vào luyện kim; loại của từng mảnh để lại
  double total = 0, widest = 0;
  std::atomic<int> next{0}, done{0};
  std::mutex m;
  std::atomic<double> len{1e300};
  Stack best;
};

std::shared_ptr<RowShared> share_rows() { return std::make_shared<RowShared>(); }

double row_share(const Instance& inst, const std::vector<int>& types) {
  double amax = 0, all = 0, flat = 0;
  for (int t : types) amax = std::max(amax, inst.types[t].area);
  for (int t : types) {
    const PieceType& p = inst.types[t];
    const Box b = p.axis[static_cast<int>(std::lround(p.fit_angles[0] * 2.0 / kPi)) & 3].box;
    all += p.area;
    if (!p.circle && p.area > 0.25 * amax && b.x1 - b.x0 >= 1.8 * (b.y1 - b.y0)) flat += p.area;
  }
  return all > 0 ? flat / all : 0.0;
}

namespace {

// Mép dưới và mép trên của đa giác ở các cột cách nhau `step`, tính từ tâm khung.
std::vector<std::pair<float, float>> outline_cols(const Poly& pts, const Box& b, double step) {
  const int n = static_cast<int>(0.5 * (b.x1 - b.x0) / step);
  std::vector<std::pair<float, float>> out(2 * n + 1, {1e9f, -1e9f});
  const double x0 = 0.5 * (b.x0 + b.x1) - n * step;
  for (size_t k = 0; k < pts.size(); ++k) {
    Vec p = pts[k], q = pts[(k + 1) % pts.size()];
    if (p.x > q.x) std::swap(p, q);
    for (int c = std::max(0, static_cast<int>(std::ceil((p.x - x0) / step))); c <= 2 * n && x0 + c * step <= q.x; ++c) {
      const float y = static_cast<float>(q.x - p.x < 1e-9 ? p.y : p.y + (q.y - p.y) * (x0 + c * step - p.x) / (q.x - p.x)) - static_cast<float>(b.y0);
      out[c].first = std::min(out[c].first, y);
      out[c].second = std::max(out[c].second, y);
    }
  }
  return out;
}

// Chỗ lõm ở mép phải (right) hoặc mép trái của đa giác: khoảng cách từ cạnh khung tới mép theo từng độ cao cách nhau kDy / 2.
// Đã nới thêm khe 1 mm và một bước lưới theo chiều dọc nên không hứa nhiều hơn chỗ có thật.
std::vector<float> dents(const Poly& pts, const Box& b, bool right) {
  constexpr double h = 0.5 * kDy;
  const int n = static_cast<int>((b.y1 - b.y0) / h) + 2;
  std::vector<float> d(n, 1e9f);
  for (size_t k = 0; k < pts.size(); ++k) {
    Vec p = pts[k], q = pts[(k + 1) % pts.size()];
    if (p.y > q.y) std::swap(p, q);
    for (int c = std::max(0, static_cast<int>((p.y - b.y0) / h)); c < n && b.y0 + c * h <= q.y; ++c) {
      const double lo = std::max(p.y, b.y0 + c * h), hi = std::min(q.y, b.y0 + (c + 1) * h);  // phần cạnh nằm trong ô c
      if (lo > hi) continue;
      for (double y : {lo, hi}) {
        const double x = q.y - p.y < 1e-9 ? (right ? std::max(p.x, q.x) : std::min(p.x, q.x)) : p.x + (q.x - p.x) * (y - p.y) / (q.y - p.y);
        d[c] = std::min(d[c], static_cast<float>(right ? b.x1 - x : x - b.x0));
      }
    }
  }
  std::vector<float> e(n);
  for (int c = 0; c < n; ++c) e[c] = std::min({d[std::max(0, c - 1)], d[c], d[std::min(n - 1, c + 1)]});
  return e;
}

void build_nest(const Instance& inst, Table& T) {
  std::vector<std::vector<float>> R, L;
  for (int i = 0; i < T.n; ++i) {
    const Poly& p = inst.types[T.type[i]].axis[T.axis[i]].pts;
    R.push_back(dents(p, T.box[i], true));
    L.push_back(dents(p, T.box[i], false));
  }
  T.nest.resize(static_cast<size_t>(T.n) * T.n);
  for (int a = 0; a < T.n; ++a)
    for (int b = 0; b < T.n; ++b) {
      const double ha = T.y1[a] - T.y0[a], hb = T.y1[b] - T.y0[b];
      const int m = static_cast<int>(0.5 * (ha + hb) / kDy) + 2;
      const float cap = 0.3f * std::min(T.w[a], T.w[b]);  // lồng sâu hơn thì thứ tự trái phải trong hàng không còn đúng
      std::vector<float>& v = T.nest[static_cast<size_t>(a) * T.n + b];
      v.assign(2 * m + 1, cap);
      for (int k = -m; k <= m; ++k) {
        const double off = (k * kDy + 0.5 * (ha - hb)) / (0.5 * kDy);  // đáy khung b so với đáy khung a, tính bằng ô
        for (int s : {static_cast<int>(std::floor(off)), static_cast<int>(std::ceil(off))})
          for (int c = std::max(0, s); c < static_cast<int>(R[a].size()) && c - s < static_cast<int>(L[b].size()); ++c)
            v[k + m] = std::min(v[k + m], R[a][c] + L[b][c - s]);
      }
    }
}

// Chọn mảnh vào luyện kim và chia chỗ cho bảng độ cao.
void prepare(const Instance& inst, const std::vector<int>& types, const RowOpts& ro, RowShared& S) {
  Table& T = S.T;
  double amax = 0;
  for (int t : types) amax = std::max(amax, inst.types[t].area);
  std::vector<int> id(inst.types.size(), -1);
  for (int t : types) {
    const PieceType& p = inst.types[t];
    const int r = static_cast<int>(std::lround(p.fit_angles[0] * 2.0 / kPi)) & 3;
    const Box b = p.axis[r].box;
    if (p.circle || p.area < ro.big * amax || b.y1 - b.y0 > ro.tall * (b.x1 - b.x0)) {
      S.rest.push_back(t);
      continue;
    }
    if (id[t] < 0) {
      id[t] = static_cast<int>(T.type.size());
      T.type.push_back(t);
      T.axis.push_back(r);
    }
    S.pool.push_back(id[t]);
    S.total += p.area;
  }
  T.half = ro.flip ? static_cast<int>(T.type.size()) : 0;
  for (int i = 0; i < T.half; ++i) {
    T.type.push_back(T.type[i]);
    T.axis.push_back(T.axis[i] ^ 2);
  }
  T.n = static_cast<int>(T.type.size());
  for (int i = 0; i < T.n; ++i) {
    const Box b = inst.types[T.type[i]].axis[T.axis[i]].box;
    T.box.push_back(b);
    T.w.push_back(static_cast<float>(b.x1 - b.x0 + kGap + 0.05));
    T.y0.push_back(static_cast<float>(b.y0));
    T.y1.push_back(static_cast<float>(b.y1));
    S.widest = std::max(S.widest, static_cast<double>(T.w[i]));
  }
  if (kNest) build_nest(inst, T);
  std::vector<size_t> at;
  size_t cells = 0;
  for (int a = 0; a < T.n; ++a)
    for (int b = 0; b < T.n; ++b) {
      at.push_back(cells + T.reach(a, b));
      cells += 2 * T.reach(a, b) + 1;
    }
  T.flat.resize(cells);
  T.most.resize(at.size());
  for (size_t k : at) T.mid.push_back(T.flat.data() + k);
  constexpr double kDx = 10.0;
  std::vector<std::vector<std::pair<float, float>>> side;
  for (int i = 0; i < T.n; ++i) side.push_back(outline_cols(inst.types[T.type[i]].axis[T.axis[i]].pts, T.box[i], kDx));
  for (int a = 0; a < T.n; ++a)
    for (int b = 0; b < T.n; ++b) {
      const auto &p = side[a].size() < side[b].size() ? side[a] : side[b], &q = side[a].size() < side[b].size() ? side[b] : side[a];
      const size_t off = (q.size() - p.size()) / 2;
      double d = 0;
      for (size_t c = 0; c < q.size(); ++c) {
        const bool in = c >= off && c < off + p.size();
        d += in ? std::fabs(q[c].first - p[c - off].first) + std::fabs(q[c].second - p[c - off].second) : q[c].second - q[c].first;
      }
      T.unlike.push_back(static_cast<float>(d * kDx));
    }
}

class Annealer {
 public:
  Annealer(const Instance& inst, const RowOpts& ro, uint64_t seed, RowShared& sh)
      : W_(inst.W - 2 * kFloatEdge), look_(ro.look), rng_(seed), sh_(sh), T_(sh.T) {}

  long long evals = 0;
  Stack good;
  double good_len = 0;

  void run(Deadline dl);

 private:
  const double W_;
  const int look_;
  Rng rng_;
  RowShared& sh_;
  const Table& T_;
  double L_ = 0, cell_k_ = 0;
  struct Old {
    int r, k;
    float y;
  };
  std::vector<Old> log_;
  std::vector<std::pair<int, double>> bad_log_;

  // Chừng mảnh k của hàng còn lấn được vào mảnh trước nó, theo độ cao hiện tại.
  double lap(const Row& r, int k) const {
    if (!kNest || k == 0 || k >= r.n) return 0.0;
    const Piece &a = r.p[k - 1], &b = r.p[k];
    return T_.lap(a.t, b.t, b.y + T_.mid_y(b.t) - a.y - T_.mid_y(a.t));
  }
  double too_deep(const Row& r) const {
    double v = 0;
    for (int k = 1; k < r.n; ++k)
      if (r.p[k].g < 0) v += std::max(0.0, -r.p[k].g - lap(r, k));
    return v;
  }
  // Chỗ còn nhét thêm được trong hàng nếu dồn hết chỗ hở và lồng hết mức.
  double loose(const Row& r) const {
    double v = tail(r);
    for (int k = 0; k < r.n; ++k) v += std::max(0.0, r.p[k].g + lap(r, k));
    return v;
  }
  bool fits(const Stack& S, double over) const { return S.over <= over && S.bad <= kNestOk; }
  std::vector<Cells> dirty_;

  int turned(int i) const { return i < T_.half ? i + T_.half : i - T_.half; }
  double tail(const Row& r) const { return L_ + kGap - r.w - r.s; }  // chỗ hở cuối hàng
  // Hàng thấp nhất cần xét khi đi từ hàng r trở xuống mà muốn gặp đủ `want` hàng dày. Hàng thưa hoặc rỗng không tính,
  // vì mảnh có thể lọt qua chúng; mọi hàng đều dày thì đúng bằng r - want + 1.
  int below(const Stack& S, int r, int want) const {
    int q = r;
    for (; q > 0 && r - q < kMaxLook - 1; --q)
      if (S.rows[q].w > 0.5 * L_ && --want <= 0) break;
    return std::max(0, q);
  }
  void set_length(double L) {
    L_ = L;
    cell_k_ = 128.0 / (L + 1.0);
  }

  void lay_x(Row& r) const {
    double x = 0;
    for (int k = 0; k < r.n; ++k) {
      Piece& p = r.p[k];
      const float w = T_.w[p.t];
      x += p.g;
      p.h = 0.5f * w;
      p.x = static_cast<float>(x + 0.5 * (w - kGap));
      set_cells(p);
      x += w;
    }
  }
  void set_cells(Piece& p) const {
    const float h = p.h + static_cast<float>(kStep), k = static_cast<float>(cell_k_);
    p.c0 = static_cast<uint8_t>(std::clamp(static_cast<int>((p.x - h) * k), 0, 127));
    p.c1 = static_cast<uint8_t>(std::clamp(static_cast<int>((p.x + h) * k), 0, 127));
  }

  static Cells cells(const Piece& p) {
    struct Ends {
      Cells from[128], to[128];
      Ends() {
        for (int c = 0; c < 128; ++c) {
          from[c] = c < 64 ? Cells{~0ULL << c, ~0ULL} : Cells{0, ~0ULL << (c - 64)};
          to[c] = c < 63 ? Cells{(2ULL << c) - 1, 0} : c < 127 ? Cells{~0ULL, c < 64 ? 0 : (2ULL << (c - 64)) - 1} : Cells{~0ULL, ~0ULL};
        }
      }
    };
    static const Ends e;
    return {e.from[p.c0][0] & e.to[p.c1][0], e.from[p.c0][1] & e.to[p.c1][1]};
  }

  // Bớt `need` mm chỗ hở của hàng r, lấy ở gần mảnh i trước để các mảnh khác đứng yên. Chỗ hở cuối hàng tự co theo.
  void take(Row& r, int i, double need) {
    int lo = i, hi = i + 1;
    const double end = tail(r) + need;  // chỗ hở cuối hàng trước khi thiếu
    while (need > 0 && (lo >= 0 || hi <= r.n)) {
      const bool left = hi > r.n || (lo >= 0 && rng_.uni() < 0.5);
      const int k = left ? lo-- : hi++;
      if (k == r.n) {
        need -= std::max(0.0, end);
        continue;
      }
      const double d = std::min<double>(need, std::max(0.0, r.p[k].g + lap(r, k)));
      r.p[k].g -= static_cast<float>(d);
      r.s -= d;
      need -= d;
    }
  }

  // Mảnh i của hàng r vừa đổi, rộng hơn mảnh cũ dw: giữ chỗ các mảnh khác.
  void absorb(Row& r, int i, double dw) {
    r.w += dw;
    if (dw > 0) {
      take(r, i, dw);
    } else {
      const int k = rng_.uni() < 0.5 ? i : i + 1;
      if (k < r.n) {
        r.p[k].g += static_cast<float>(-dw);
        r.s -= dw;
      }
    }
  }

  // false: các mảnh phía trên bị đội lên quá nhiều, bỏ dở (cost, over chưa tính)
  bool drop(Stack& S, int a, int b, const Row* oa, const Row* ob, double room = 1e18);
  Stack fill(double len);
  bool resize(Stack& S, double L);
};

// Thả lại các mảnh chịu ảnh hưởng khi hàng a, b (trước đó là oa, ob) vừa đổi, rồi tính điểm. a < 0: thả tất cả.
bool Annealer::drop(Stack& S, int a, int b, const Row* oa, const Row* ob, double room) {
  ++evals;
  log_.clear();
  bad_log_.clear();
  const int R = static_cast<int>(S.rows.size());
  dirty_.assign(R, Cells{0, 0});
  bool top = a < 0;
  const int r_top = below(S, R - 1, 4);
  const float roof = static_cast<float>(W_);
  for (int r = a < 0 ? 0 : std::min(a, b); r < R; ++r) {
    const int q0 = r > 0 ? below(S, r - 1, look_) : 0;
    Cells near{0, 0};
    for (int q = q0; q < r; ++q) near = near | dirty_[q];
    const Row* old = a < 0 ? nullptr : r == a ? oa : r == b ? ob : &S.rows[r];
    const bool moved = r == a || r == b;
    if (a >= 0 && !moved && !(near[0] | near[1])) continue;
    Cells d{0, 0};
    double rise = 0;
    Row& row = S.rows[r];
    int from[kMaxLook] = {};  // mảnh đầu tiên của mỗi hàng dưới còn có thể giao với mảnh đang xét
    for (int k = 0; k < row.n; ++k) {
      Piece& p = row.p[k];
      bool kept = old && k < old->n;
      if (kept && moved) {
        const Piece& q = old->p[k];
        kept = q.t == p.t && std::fabs(q.x - p.x) < 0.02f;
        if (kept) p.x = q.x;  // sai số cộng dồn, coi như đứng yên
        else d = d | cells(q);
        top = top || q.y + T_.y1[q.t] > roof;  // mảnh đang thò ra ngoài khổ (dù ở hàng nào) thì phải tính lại điểm
      }
      const Cells c = cells(p);
      if (kept) {
        p.y = old->p[k].y;
        if (!meet(c, near)) continue;
      }
      float y = -T_.y0[p.t];
      const float x0 = p.x - p.h, x1 = p.x + p.h;
      for (int q = r - 1; q >= q0; --q) {  // hàng sát dưới trước: các hàng xa hơn thường quá thấp, khỏi tra bảng
        const Row& below = S.rows[q];
        int j = from[q - q0];
        while (j < below.n && below.p[j].x + below.p[j].h <= x0) ++j;
        from[q - q0] = j;
        for (; j < below.n; ++j) {
          const Piece& s = below.p[j];
          if (s.x - s.h >= x1) break;
          const size_t pair = static_cast<size_t>(s.t) * T_.n + p.t;
          if (s.y + T_.most[pair] > y) y = std::max(y, s.y + T_.height(pair, p.x - s.x));
        }
      }
      if (kept && y == p.y) continue;
      if (!moved) {
        log_.push_back({r, k, p.y});
        rise += (y - p.y) * p.h;
      }
      top = top || std::max(y, moved ? y : p.y) + T_.y1[p.t] > roof;
      p.y = y;
      d = d | c;
    }
    if (moved && old)
      for (int k = row.n; k < old->n; ++k) {
        d = d | cells(old->p[k]);
        top = top || old->p[k].y + T_.y1[old->p[k].t] > roof;
      }
    dirty_[r] = d;
    if (kNest && (moved || a < 0 || (d[0] | d[1]))) {
      const double v = too_deep(row);
      if (!moved && a >= 0) bad_log_.push_back({r, row.bad});
      row.bad = v;
    }
    if (rise > (r > a && r > b ? room : 3 * room)) return false;
    if (r >= r_top && (d[0] | d[1])) top = true;
  }
  if (kNest) {
    S.bad = 0;
    for (const Row& r : S.rows) S.bad += r.bad;
  }
  if (!top) {
    S.cost = S.sky + kNestPen * S.bad;
    return true;
  }
  float sky[kSamples] = {};
  const float cell = static_cast<float>(L_ / kSamples);
  double over = 0;
  for (int r = 0; r < R; ++r)
    for (int k = 0; k < S.rows[r].n; ++k) {
      const Piece& p = S.rows[r].p[k];
      const float hi = p.y + T_.y1[p.t];
      if (r < r_top && hi <= roof) continue;
      const int c0 = std::max(0, static_cast<int>((p.x - p.h) / cell + 0.5f));
      const int c1 = std::min(kSamples - 1, static_cast<int>((p.x + p.h) / cell - 0.5f));
      for (int c = c0; c <= c1; ++c) sky[c] = std::max(sky[c], hi);
      over = std::max(over, hi - W_);
    }
  double mean = 0, high = 0;
  for (float s : sky) {
    mean += s;
    high += std::max(0.0, s - W_);
  }
  S.over = over;
  S.sky = (mean + kHigh * high) / kSamples + kMax * std::max(0.0, over);
  S.cost = S.sky + kNestPen * S.bad;
  return true;
}

// Khởi đầu: xếp lần lượt theo loại vào các hàng đủ chỗ.
Stack Annealer::fill(double len) {
  set_length(len);
  Stack S;
  std::vector<int> order = sh_.pool;
  std::vector<double> key(T_.n);
  for (double& k : key) k = rng_.uni();
  std::sort(order.begin(), order.end(), [&](int a, int b) { return key[a] < key[b]; });
  for (int t : order) {
    Row* to = nullptr;
    for (Row& r : S.rows)
      if (r.w + T_.w[t] <= L_ + kGap && r.n < kMaxRow - 1) {
        to = &r;
        break;
      }
    if (!to) {
      S.rows.emplace_back();
      to = &S.rows.back();
    }
    to->p[to->n].t = t;
    ++to->n;
    to->w += T_.w[t];
  }
  for (size_t k = 0; k < S.rows.size(); ++k) {
    Row& r = S.rows[k];
    if (T_.half && k % 2)  // hàng xuôi xen hàng ngược
      for (int q = 0; q < r.n; ++q) r.p[q].t = turned(r.p[q].t);
    lay_x(r);
  }
  drop(S, -1, -1, nullptr, nullptr);
  return S;
}

// Đổi chiều dài thành L. Hàng nào dài quá thì đổi một mảnh lấy mảnh hẹp hơn ở hàng còn chỗ; false: không xong.
bool Annealer::resize(Stack& S, double L) {
  set_length(L);
  for (Row& r : S.rows) {
    if (kNest && r.n && tail(r) < 0) take(r, r.n - 1, -tail(r));
    for (int t = 0; t < 400 && (kNest ? tail(r) < -0.01 : r.w > L + kGap); ++t) {
      Row& o = S.rows[rng_.below(S.rows.size())];
      if (&o == &r || !o.n || !r.n) continue;
      const int i = static_cast<int>(rng_.below(r.n)), j = static_cast<int>(rng_.below(o.n));
      const double dw = T_.w[r.p[i].t] - T_.w[o.p[j].t];
      if (dw <= 0 || (kNest ? loose(o) < dw : o.w + dw > L + kGap)) continue;
      std::swap(r.p[i].t, o.p[j].t);
      r.w -= dw;
      absorb(o, j, dw);
    }
    if (kNest ? tail(r) < -0.01 : r.w > L + kGap) return false;
  }
  for (Row& r : S.rows) {
    if (tail(r) < 0) take(r, r.n - 1, -tail(r));
    if (kNest && tail(r) < -0.01) return false;
    lay_x(r);
  }
  drop(S, -1, -1, nullptr, nullptr);
  return true;
}

void Annealer::run(Deadline dl) {
  static const double kSwap = env("SA_SWAP", 0.60), kMove = env("SA_MOVE", 0.02), kGapMove = env("SA_SLACK", 0.27), kIn = env("SA_IN", 0.09);
  static const double kT0 = env("SA_T0", 8.0), kT1 = env("SA_T1", 0.25), kHot = env("SA_HOT", 0.4), kShrink = env("SA_SHRINK", 0.005);
  static const double kLevel = env("SA_LEVEL", 0.12), kOver = env("SA_OVER", 0.0), kL0 = env("SA_L0", 0.70), kCoop = env("SA_COOP", 1), kTight = env("SA_TIGHT", 1);
  static const double kEarly = env("SA_EARLY", 1.0), kEarly0 = env("SA_EARLY0", 1.0), kPick = env("SA_PICK", 1), kPickEnd = env("SA_PICK1", 1);
  static const double kFlip = env("SA_FLIP", 0.20);
  static const double kSlide = env("SA_SLIDE", 0.5), kPart = env("SA_PART", 0.5);
  Stack cur = fill(std::max(sh_.widest + 1.0, sh_.total / (kL0 * W_)));
  const double span = left_s(dl);
  double hot = 1.0;
  Row ra, rb;
  int n_fill = 0, n_keep = 0, n_adopt = 0;
  const float most = static_cast<float>(1.0);
  (void)most;
  while (left_s(dl) > 0) {
    // Một lượt luyện kim ở chiều dài L; đạt "vừa khổ" thì dừng sớm và rút ngắn.
    Stack best = cur;
    const double secs = std::max(0.15, kLevel * span), t_end = left_s(dl) - secs;
    double temp = kT0 * hot;
    int picks = 1;
    bool fit = fits(cur, kOver), other = false;
    for (long long it = 0; !fit; ++it) {
      if ((it & 255) == 0) {
        const double left = left_s(dl);
        if (left <= std::max(0.0, t_end)) break;
        if (kCoop > 0 && sh_.len.load(std::memory_order_relaxed) <= L_ * (1 + 1e-9)) {
          other = true;
          break;
        }
        const double part = (left - t_end) / secs;
        temp = kT1 + kT0 * hot * part * part;
        picks = static_cast<int>(kPickEnd + (kPick - kPickEnd) * part + 0.5);
      }
      const size_t R = cur.rows.size(), a = rng_.below(R);
      size_t b = a;
      ra = cur.rows[a];
      if (!ra.n) continue;
      double u = rng_.uni();
      const int i = static_cast<int>(rng_.below(ra.n));
      if (T_.half) {
        const double v = rng_.uni();
        if (v < kFlip) {  // xoay một mảnh, hoặc cả hàng, 180 độ
          if (v < 0.85 * kFlip) {
            ra.p[i].t = turned(ra.p[i].t);
          } else {
            const double end = std::max(0.0, tail(ra));
            float before = static_cast<float>(end);  // chỗ hở cuối hàng thành chỗ hở đầu hàng
            std::reverse(ra.p, ra.p + ra.n);
            double s = 0;
            for (int q = 0; q < ra.n; ++q) {
              ra.p[q].t = turned(ra.p[q].t);
              std::swap(ra.p[q].g, before);
              s += ra.p[q].g;
            }
            ra.s = s;
          }
          u = 2.0;
        }
      }
      if (u > 1.0) {
      } else if (u < kSwap) {  // tráo hai mảnh khác loại ở hai hàng
        b = rng_.below(R);
        if (a == b) continue;
        if (!cur.rows[b].n) continue;
        int j = static_cast<int>(rng_.below(cur.rows[b].n));
        if (picks > 1) {  // thử vài mảnh, lấy mảnh giống hình nhất: càng nguội càng chỉ tráo mảnh gần giống
          const float* un = T_.unlike.data() + static_cast<size_t>(ra.p[i].t) * T_.n;
          float d = un[cur.rows[b].p[j].t] > 0 ? un[cur.rows[b].p[j].t] : 1e30f;
          for (int q = 1; q < picks; ++q) {
            const size_t b2 = rng_.below(R);
            if (b2 == a || !cur.rows[b2].n) continue;
            const int j2 = static_cast<int>(rng_.below(cur.rows[b2].n));
            const float d2 = un[cur.rows[b2].p[j2].t];
            if (d2 > 0 && d2 < d) {
              d = d2;
              b = b2;
              j = j2;
            }
          }
        }
        if (ra.p[i].t == cur.rows[b].p[j].t) continue;
        rb = cur.rows[b];
        const double dw = T_.w[rb.p[j].t] - T_.w[ra.p[i].t];
        if (kNest ? (loose(ra) < dw || loose(rb) < -dw) : (ra.w + dw > L_ + kGap || rb.w - dw > L_ + kGap)) continue;
        std::swap(ra.p[i].t, rb.p[j].t);
        absorb(ra, i, dw);
        absorb(rb, j, -dw);
      } else if (u < kSwap + kIn) {  // tráo hai mảnh khác loại trong hàng
        const int j = static_cast<int>(rng_.below(ra.n));
        if (ra.p[i].t == ra.p[j].t) continue;
        std::swap(ra.p[i].t, ra.p[j].t);
      } else if (u < kSwap + kIn + kGapMove) {  // chuyển chỗ hở: dời một mảnh, hoặc dời cả đoạn giữa hai chỗ hở
        const int c = static_cast<int>(rng_.below(ra.n + 1));
        const int e = rng_.uni() < kSlide ? (rng_.uni() < 0.5 ? c - 1 : c + 1) : static_cast<int>(rng_.below(ra.n + 1));
        if (c == e || e < 0 || e > ra.n) continue;
        double d = c == ra.n ? tail(ra) : ra.p[c].g + lap(ra, c);
        if (d < 0.5) continue;
        if (rng_.uni() < kPart) d *= rng_.uni();
        if (c < ra.n) {
          ra.p[c].g -= static_cast<float>(d);
          ra.s -= d;
        }
        if (e < ra.n) {
          ra.p[e].g += static_cast<float>(d);
          ra.s += d;
        }
      } else if (u < kSwap + kIn + kGapMove + kMove) {  // chuyển một mảnh sang hàng khác còn chỗ
        b = rng_.below(R);
        const float w = T_.w[ra.p[i].t];
        if (a == b || (kNest ? loose(cur.rows[b]) < w : cur.rows[b].w + w > L_ + kGap) || cur.rows[b].n >= kMaxRow - 1) continue;
        rb = cur.rows[b];
        const int j = static_cast<int>(rng_.below(rb.n + 1));
        for (int q = rb.n; q > j; --q) rb.p[q] = rb.p[q - 1];
        rb.p[j].t = ra.p[i].t;
        rb.p[j].g = 0;
        ++rb.n;
        rb.w += w;
        take(rb, j, w);
        ra.s -= ra.p[i].g;
        if (i + 1 < ra.n) {
          const float room = ra.p[i].g + w;
          ra.p[i + 1].g += room;
          ra.s += room;
        }
        for (int q = i; q + 1 < ra.n; ++q) ra.p[q] = ra.p[q + 1];
        --ra.n;
        ra.w -= w;
      } else {  // tráo hai hàng
        b = rng_.below(R);
        if (a == b) continue;
        rb = ra;
        ra = cur.rows[b];
      }
      if (tail(ra) < -0.01 || (a != b && tail(rb) < -0.01)) continue;
      const int ia = static_cast<int>(a), ib = static_cast<int>(b);
      const double cost = cur.cost, over = cur.over, bad = cur.bad, sky = cur.sky;
      lay_x(ra);
      std::swap(cur.rows[a], ra);
      if (a != b) {
        lay_x(rb);
        std::swap(cur.rows[b], rb);
      }
      const double worse = -temp * std::log(rng_.uni() + 1e-300);  // chấp nhận tăng tới chừng này
      if (drop(cur, ia, ib, &ra, a != b ? &rb : &ra, 0.5 * L_ * (kEarly * worse + kEarly0)) && cur.cost <= cost + worse) {
        if (cur.cost < best.cost) best = cur;
        if (fits(cur, kOver)) {  // thả lại tất cả cho chắc: hàng vừa thưa đi làm đổi các hàng phải xét
          drop(cur, -1, -1, nullptr, nullptr);
          fit = fits(cur, kOver);
        }
      } else {
        for (const Old& o : log_) cur.rows[o.r].p[o.k].y = o.y;
        for (const auto& [q, v] : bad_log_) cur.rows[q].bad = v;
        std::swap(cur.rows[a], ra);
        if (a != b) std::swap(cur.rows[b], rb);
        cur.cost = cost;
        cur.over = over;
        cur.bad = bad;
        cur.sky = sky;
      }
    }
    if (!fit && !other) {
      cur = best;
      hot = hot < 0.7 ? 1.0 : 0.5;
      continue;
    }
    if (fit) {
      // Còn vừa khi rút thêm một chút mà không đổi thứ tự thì rút luôn.
      for (double d = kTight > 0 ? 0.004 : 0.0; d > 0.0004; d *= 0.5)
        while (true) {
          Stack t = cur;
          const double L = L_;
          bool wide = false;
          for (const Row& r : t.rows) wide = wide || (!kNest && r.w > L * (1 - d) + kGap);
          if (!wide && resize(t, L * (1 - d)) && fits(t, kOver)) {
            cur = std::move(t);
            continue;
          }
          set_length(L);
          break;
        }
      good = cur;
      good_len = L_;
      if (kCoop > 0) {
        std::lock_guard<std::mutex> lk(sh_.m);
        if (L_ < sh_.len.load()) {
          sh_.best = cur;
          sh_.len.store(L_);
        }
      }
    }
    if (kCoop > 0 && sh_.len.load() < (good_len > 0 ? good_len : 1e300)) {
      std::lock_guard<std::mutex> lk(sh_.m);
      cur = good = sh_.best;
      good_len = sh_.len.load();
      ++n_adopt;
    }
    const double L = good_len * (1.0 - kShrink * (kCoop > 0 ? 0.6 + 0.8 * rng_.uni() : 1.0));
    hot = kHot;
    if (resize(cur, L)) {
      ++n_keep;
    } else {
      cur = fill(L);
      hot = 1.0;
      ++n_fill;
    }
  }
  if (std::getenv("SASTAT")) std::fprintf(stderr, "levels %d, refills %d, adopted %d, rows %zu, %lld evals, bad %.1f\n", n_keep, n_fill, n_adopt, good.rows.size(), evals, good.bad);
}

}  // namespace

RowStack stack_rows(const Instance& inst, const std::vector<int>& types, uint64_t seed, Deadline dl, const RowOpts& ro, RowShared* sh) {
  RowShared own;
  RowShared& S = sh ? *sh : own;
  RowStack out;
  const double t0 = left_s(dl);
  std::call_once(S.once, [&] { prepare(inst, types, ro, S); });
  out.rest = S.rest;
  if (S.pool.size() < 4) return {};
  for (int a; (a = S.next.fetch_add(1)) < S.T.n; ++S.done) S.T.build(inst, a);
  while (S.done.load() < S.T.n) std::this_thread::yield();
  out.table_s = t0 - left_s(dl);
  Annealer A(inst, ro, seed, S);
  A.run(dl);
  out.evals = A.evals;
  if (A.good.rows.empty()) return out;
  out.len = A.good_len;
  for (const Row& r : A.good.rows)
    for (int k = 0; k < r.n; ++k) {
      const Piece& p = r.p[k];
      const int t = S.T.type[p.t];
      out.items.push_back({t, {ro.flip ? S.T.axis[p.t] * 0.5 * kPi : inst.types[t].fit_angles[0], p.x - S.T.centre(p.t), p.y + kFloatEdge}});
    }
  return out;
}
