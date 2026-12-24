#include "hang.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <functional>
#include <map>
#include <mutex>
#include <string>
#include <thread>

namespace {

constexpr double kStep = 2.0;   // bước lưới ngang của bảng độ cao (mm); chỉ dùng để dựng, va chạm vẫn thử bằng vector
constexpr int kSamples = 48;    // số cột đo độ cao trên cùng
constexpr float kNone = -1e9f;
constexpr double kMargin = 0.002;  // chừa ở hai mép khổ vì tọa độ ở đây là float, không thì bản vẽ thò ra ngoài

double env(const char* n, double d) { return std::getenv(n) ? std::atof(std::getenv(n)) : d; }
const double kPad = env("SA_PAD", 0.5);
const double kSwap = env("SA_SWAP", 0.60), kMove = env("SA_MOVE", 0.02), kGapMove = env("SA_SLACK", 0.27), kIn = env("SA_IN", 0.09);
const double kT0 = env("SA_T0", 8.0), kT1 = env("SA_T1", 0.25), kHot = env("SA_HOT", 0.4), kShrink = env("SA_SHRINK", 0.005);
const double kLevel = env("SA_LEVEL", 0.12), kOver = env("SA_OVER", 0.0), kL0 = env("SA_L0", 0.70), kCoop = env("SA_COOP", 1), kTight = env("SA_TIGHT", 1);
const double kEarly = env("SA_EARLY", 1.0), kEarly0 = env("SA_EARLY0", 1.0);
const double kSegment = env("SA_SEG", 0.1);
const double kFlip = env("SA_FLIP", 0.20);
const double kMean = env("SA_MEAN", 0.0);
const double kCol = env("SA_COL", 0), kOne = env("SA_ONE", 0), kPre = env("SA_PRE", 0.1), kGoal = env("SA_GOAL", 0.02), kOneHot = env("SA_OHOT", 0.6);
const double kOrder = env("SA_ORDER", 0), kBand = env("SA_BAND", 2), kHot0 = env("SA_HOT0", 1.0);
const double kSlide = env("SA_SLIDE", 0.5), kPart = env("SA_PART", 0.5);
const double kQuarter = env("SA_QUARTER", 0.4), kQuarterArea = env("SA_QAREA", 0.3), kQuarterLong = env("SA_QLONG", 1.6), kQuarterMost = env("SA_QMOST", 2.0);
const double kDown = env("SA_DOWN", 0.5), kCutMin = env("SA_CUTMIN", 0.0008), kHotFail = env("SA_HOTF", 0.15);
const double kHigh = env("SA_HIGH", 6.0), kMax = env("SA_MAX", 0.3);

double left_s(const Deadline& dl) {
  return std::chrono::duration<double>(dl.t - std::chrono::steady_clock::now()).count();
}

// -ln(u) với u ngẫu nhiên trong (0, 1), tra bảng.
double minus_log(Rng& rng) {
  struct Values {
    float v[4096];
    Values() {
      for (int k = 0; k < 4096; ++k) v[k] = static_cast<float>(-std::log((k + 0.5) / 4096));
    }
  };
  static const Values t;
  return t.v[rng.next() >> 52];
}

// Bảng độ cao thả giữa các loại mảnh lớn.
struct Table {
  int n = 0;
  std::vector<int> flip, quarter;      // khuôn i xoay thêm 180, 90 độ là khuôn nào (-1: không được phép)
  std::vector<int> type, axis;         // loại mảnh và góc của khuôn
  std::vector<Box> box;                // khung bao theo gốc mảnh
  std::vector<float> w, y0, y1;        // bề rộng kể cả khe, đáy và đỉnh khung
  std::vector<int16_t> flat;           // độ cao tính bằng 1/16 mm, các cặp nối tiếp nhau
  std::vector<const int16_t*> mid;     // ô giữa của cặp (a, b)
  std::vector<float> most;             // độ cao lớn nhất của cặp (a, b)

  // Độ cao của b khi thả lên a, pair = a * n + b. dc: tâm khung b trừ tâm khung a; |dc| phải nhỏ hơn tổng hai nửa bề rộng.
  float height(size_t pair, float dc) const {
    return 0.0625f * static_cast<float>(mid[pair][static_cast<int>(dc * static_cast<float>(1.0 / kStep) + 4096.5f) - 4096]);
  }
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
        // Hai chặn trên của chỗ chạm: khe là hình vuông quanh cạnh (sát ở hai đầu cạnh), hoặc cạnh kéo dài vô hạn (sát ở cạnh nghiêng).
        const double m = d < 1e-9 ? 0 : (r.y - l.y) / d, off = std::fabs(m) * kPad * kStep + kGap * std::sqrt(1 + m * m);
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

struct Row {  // cỡ cố định để chép nhanh, không cấp phát
  int n = 0;
  double w = 0, s = 0;  // tổng bề rộng các mảnh, tổng chỗ hở trước các mảnh (phần dư còn lại nằm cuối hàng)
  float top = 0, bot = 0;  // đỉnh cao nhất và đáy thấp nhất của các mảnh trong hàng
  Piece p[kMaxRow];
  Row() = default;
  Row(const Row& o) { *this = o; }
  Row& operator=(const Row& o) {
    n = o.n;
    w = o.w;
    s = o.s;
    top = o.top;
    bot = o.bot;
    std::copy(o.p, o.p + o.n, p);
    return *this;
  }
};

void exchange(Row& a, Row& b) {  // đổi chỗ nội dung hai hàng, chỉ động tới các mảnh đang có
  const int n = std::max(a.n, b.n);
  std::swap(a.n, b.n);
  std::swap(a.w, b.w);
  std::swap(a.s, b.s);
  std::swap(a.top, b.top);
  std::swap(a.bot, b.bot);
  std::swap_ranges(a.p, a.p + n, b.p);
}

struct Stack {
  std::vector<Row> rows;
  double cost = 1e18, over = 1e18;
  double sky = 1e18, sum = 0;  // cost = sky + kMean * độ cao trung bình của các mảnh; sum: tổng độ cao nhân nửa bề rộng
  float low = 0;  // chỗ thấp nhất của đường chân trời: hàng nào không cao hơn mức này thì khuất hẳn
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

PieceMix piece_mix(const Instance& inst, const std::vector<int>& types, double big, bool turn) {
  double amax = 0, all = 0, flat = 0, small = 0;
  for (int t : types) amax = std::max(amax, inst.types[t].area);
  for (int t : types) {
    const PieceType& p = inst.types[t];
    const Box b = p.axis[static_cast<int>(std::lround(p.fit_angles[0] * 2.0 / kPi)) & 3].box;
    double w = b.x1 - b.x0, h = b.y1 - b.y0;
    if (turn && h > w) std::swap(w, h);
    all += p.area;
    if (!p.circle && p.area > 0.25 * amax && w >= 1.8 * h) flat += p.area;
    if (p.circle || p.area < big * amax) small += p.area;
  }
  return all > 0 ? PieceMix{flat / all, small / all} : PieceMix{};
}

namespace {

// Chọn mảnh vào luyện kim và chia chỗ cho bảng độ cao.
void prepare(const Instance& inst, const std::vector<int>& types, const RowOpts& ro, RowShared& S) {
  Table& T = S.T;
  std::vector<double> area;
  double all = 0, longest = 0;
  auto side = [&](int t) {  // cạnh dài của khung bao
    const Box& b = inst.types[t].axis[static_cast<int>(std::lround(inst.types[t].fit_angles[0] * 2.0 / kPi)) & 3].box;
    return std::max(b.x1 - b.x0, b.y1 - b.y0);
  };
  for (int t : types) {
    all += inst.types[t].area;
    if (!inst.types[t].circle) longest = std::max(longest, side(t));
  }
  // Dải dài và mảnh (cạp, viền) khó chèn vào chỗ trống nên cũng phải xếp cùng mảnh lớn dù diện tích nhỏ.
  auto slim = [&](int t) { return !inst.types[t].circle && side(t) >= ro.slim * longest; };
  for (int t : types)
    if (!slim(t)) area.push_back(inst.types[t].area);
  std::sort(area.begin(), area.end(), std::greater<>());
  double amax = 0, out = 0;
  for (int t : types) amax = std::max(amax, inst.types[t].area);
  double least = ro.big * amax;  // mảnh nhỏ hơn `least` để lại chèn sau
  for (size_t k = area.size(); k > 0 && area[k - 1] < least; --k) {
    out += area[k - 1];
    if (out > ro.rest * all) {  // để lại nhiều quá thì chỗ trống giữa các hàng không chứa hết
      least = area[k - 1];
      break;
    }
  }
  // Dựng đứng: hàng chạy theo khổ vải, cả bản vẽ quay 90 độ; mảnh ở góc q trong hàng thì nằm ở góc q - 90 độ trên vải.
  auto may = [&](const PieceType& p, int q) { return p.fit_axis[(ro.upright ? q + 3 : q) & 3]; };
  std::vector<int> id(inst.types.size(), -1);
  for (int t : types) {
    const PieceType& p = inst.types[t];
    int r = (static_cast<int>(std::lround(p.fit_angles[0] * 2.0 / kPi)) + (ro.upright ? 1 : 0)) & 3;
    if (ro.flip && p.rots == 0)  // xoay tự do: đặt nằm dài theo hàng
      for (int q = 0; q < 2; ++q)
        if (may(p, q) && p.axis[q].box.x1 - p.axis[q].box.x0 > p.axis[r].box.x1 - p.axis[r].box.x0) r = q;
    const Box b = p.axis[r].box;
    if (p.circle || (p.area < least - 1e-9 && !slim(t)) || b.y1 - b.y0 > ro.tall * (b.x1 - b.x0)) {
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
  // Xoay tự do: thêm khuôn xoay 180 độ; mảnh không quá lớn hoặc gần vuông thì thêm cả hai khuôn đứng.
  const int base = static_cast<int>(T.type.size());
  T.flip.assign(base, -1);
  T.quarter.assign(base, -1);
  auto more = [&](int i, int turn) {
    T.type.push_back(T.type[i]);
    T.axis.push_back((T.axis[i] + turn) & 3);
    T.flip.push_back(-1);
    T.quarter.push_back(-1);
    return static_cast<int>(T.type.size()) - 1;
  };
  for (int i = 0; ro.flip && i < base; ++i) {
    const PieceType& p = inst.types[T.type[i]];
    T.flip[i] = more(i, 2);
    T.flip[T.flip[i]] = i;
    const Box& b = p.axis[T.axis[i]].box;
    const double w = b.x1 - b.x0, h = b.y1 - b.y0;
    if (p.rots != 0 || !may(p, (T.axis[i] + 1) & 3) || w > kQuarterMost * h || (p.area > kQuarterArea * amax && w > kQuarterLong * h)) continue;
    const int q = more(i, 1), r = more(i, 3);
    T.quarter[i] = q;
    T.quarter[q] = i;
    T.quarter[T.flip[i]] = r;
    T.quarter[r] = T.flip[i];
    T.flip[q] = r;
    T.flip[r] = q;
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
}

class Annealer {
 public:
  Annealer(const Instance& inst, const RowOpts& ro, uint64_t seed, RowShared& sh)
      : inst_(inst), up_(ro.upright), W_(inst.W - 2 * kMargin), look_(ro.look), rng_(seed), sh_(sh), T_(sh.T) {
    for (int t : sh.pool) half_ += 0.5 * T_.w[t];
    if (!up_) return;
    set_row(W_);
  }

  long long evals = 0;
  Stack good;
  double good_len = 0;

  void run(Deadline dl);

 private:
  const Instance& inst_;
  const bool up_;      // hàng chạy theo khổ vải: bề dài hàng cố định, chiều dài bản vẽ là chiều cao của chồng hàng
  double W_;           // chồng hàng được cao tới đây
  double size_ = 0;    // chiều dài bản vẽ đang nhắm tới
  double half_ = 0;    // tổng nửa bề rộng các mảnh
  const int look_;
  Rng rng_;
  RowShared& sh_;
  const Table& T_;
  double L_ = 0, cell_k_ = 0;
  struct Old {
    int r, k;
    float y;
  };
  std::vector<Old> log_;  // độ cao cũ của các mảnh
  struct Edge {
    int r;
    float top, bot;
  };
  std::vector<Edge> tops_;     // đỉnh và đáy cũ của các hàng
  std::vector<float> reach_;   // các mảnh của hàng (trước hoặc sau khi đổi) cao tới đâu
  std::vector<float> crest_;   // đỉnh cao nhất của các hàng từ dưới lên tới hàng này
  std::vector<int> from_;
  std::vector<int> live_;      // các hàng có mảnh vừa đổi chỗ
  Row ra_, rb_;
  std::vector<Cells> dirty_;

  int turned(int i) const { return T_.flip[i]; }
  double tail(const Row& r) const { return L_ + kGap - r.w - r.s; }  // chỗ hở cuối hàng
  void set_row(double L) {
    L_ = L;
    cell_k_ = 128.0 / (L + 1.0);
  }
  void set_length(double L) {
    size_ = L;
    if (up_) W_ = L;
    else set_row(L);
  }

  // Tọa độ ngang của các mảnh theo bề rộng và chỗ hở. old: hàng trước khi đổi (r chép từ đó), các mảnh đầu hàng chưa đổi thì giữ nguyên.
  void lay_x(Row& r, const Row* old = nullptr) const {
    double x = 0;
    int k = 0;
    if (old)
      for (const int n = std::min(r.n, old->n); k < n && r.p[k].t == old->p[k].t && r.p[k].g == old->p[k].g; ++k) {
        r.p[k] = old->p[k];  // mảnh cùng loại dời từ chỗ khác tới thì vẫn mang tọa độ cũ
        x += r.p[k].g + T_.w[r.p[k].t];
      }
    for (; k < r.n; ++k) {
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
      const double d = std::max(0.0, std::min<double>(need, r.p[k].g));
      r.p[k].g -= static_cast<float>(d);
      r.s -= d;
      need -= d;
    }
  }

  // Mảnh i của hàng r vừa đổi, rộng hơn mảnh cũ dw: giữ chỗ các mảnh khác nếu đủ chỗ hở.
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
  Stack crystal(double len);
  Stack from_items(const std::vector<Item>& items, double len);
  Stack columns(double secs);
  bool resize(Stack& S, double L);
  bool step(Stack& cur, double temp);
  bool judge(Stack& cur, int a, int b, double temp, int i = -1, int j = -1);
  bool hopeless(const Stack& cur, int r, const Row& row, int k, double room) const;
  void add_up(Row& r) const;
  bool swap_segments(const Row& A, const Row& B, int i);
  void undo(Stack& cur, int a, int b);
  void tighten(Stack& cur);
  bool squeezable(const Stack& S, double cut) const {  // mọi hàng rút được `cut` mm mà không đổi mảnh
    for (const Row& r : S.rows) {
      double g = tail(r) - cut;
      for (int k = 0; k < r.n && g < 0; ++k) g += r.p[k].g;
      if (g < 0) return false;
    }
    return true;
  }
  void offer(const Stack& cur);
};

// Thả lại các mảnh chịu ảnh hưởng khi hàng a, b (trước đó là oa, ob) vừa đổi, rồi tính điểm. a < 0: thả tất cả.
bool Annealer::drop(Stack& S, int a, int b, const Row* oa, const Row* ob, double room) {
  ++evals;
  log_.clear();
  tops_.clear();
  live_.clear();
  const int R = static_cast<int>(S.rows.size()), r0 = a < 0 ? 0 : std::min(a, b);
  constexpr float gap = static_cast<float>(kGap);
  dirty_.resize(static_cast<size_t>(R));
  reach_.resize(static_cast<size_t>(R));
  crest_.resize(static_cast<size_t>(R));
  from_.resize(static_cast<size_t>(R));
  bool top = a < 0;
  double delta = 0;  // thay đổi của S.sum
  float crest = kNone;
  for (int q = 0; q < r0; ++q) crest_[q] = crest = std::max(crest, S.rows[q].top);
  for (int r = r0; r < R; ++r) {
    Cells near{0, 0};
    for (int q : live_)  // hàng xa bên dưới vẫn chạm được nếu có mảnh cao
      if (q >= r - look_ || reach_[q] > S.rows[r].bot) near = near | dirty_[q];
    const Row* old = a < 0 ? nullptr : r == a ? oa : r == b ? ob : &S.rows[r];
    const bool moved = r == a || r == b;
    Row& row = S.rows[r];
    if (a >= 0 && !moved && !(near[0] | near[1])) {
      crest_[r] = crest = std::max(crest, row.top);
      continue;
    }
    Cells d{0, 0};
    double rise = 0;
    if (moved) {  // hai hàng giống hệt nhau đổi chỗ: không mảnh nào phải thả lại
      row.top = old->top;
      row.bot = old->bot;
    }
    const float was = row.top;
    const double most = r > a && r > b ? room : 3 * room;  // tổng độ đội lên của hàng quá mức này thì bỏ dở
    std::memset(from_.data(), 0, sizeof(int) * static_cast<size_t>(r));  // mảnh đầu tiên của mỗi hàng dưới còn có thể giao với mảnh đang xét
    for (int k = 0; k < row.n; ++k) {
      Piece& p = row.p[k];
      bool kept = old && k < old->n;
      if (kept && moved) {
        const Piece& q = old->p[k];
        kept = q.t == p.t && std::fabs(q.x - p.x) < 0.02f;
        if (kept) p.x = q.x;  // sai số cộng dồn, coi như đứng yên
        else d = d | cells(q);
      }
      const Cells c = cells(p);
      if (kept) {
        p.y = old->p[k].y;
        if (!meet(c, near)) continue;
      }
      float y = -T_.y0[p.t];
      const float x0 = p.x - p.h, x1 = p.x + p.h;
      for (int q = r - 1; q >= 0; --q) {  // hàng sát dưới trước: các hàng xa hơn thường quá thấp, khỏi tra bảng
        const Row& below = S.rows[q];
        if (crest_[q] + gap <= y + T_.y0[p.t]) break;  // từ hàng q trở xuống đều thấp hơn
        if (below.top + gap <= y + T_.y0[p.t]) continue;
        int j = from_[q];
        while (j < below.n && below.p[j].x + below.p[j].h <= x0) ++j;
        from_[q] = j;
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
        if (a >= 0) delta += (y - p.y) * p.h;
        p.y = y;
        if (rise > most) return false;
      }
      p.y = y;
      d = d | c;
    }
    if (moved && old)
      for (int k = row.n; k < old->n; ++k) d = d | cells(old->p[k]);
    if (kMean > 0 && (moved || a < 0)) {
      for (int k = 0; k < row.n; ++k) delta += row.p[k].y * row.p[k].h;
      if (moved && old)
        for (int k = 0; k < old->n; ++k) delta -= old->p[k].y * old->p[k].h;
    }
    if (!(d[0] | d[1])) {
      crest_[r] = crest = std::max(crest, row.top);
      continue;
    }
    dirty_[r] = d;
    live_.push_back(r);
    float hi = kNone, lo = -kNone;
    for (int k = 0; k < row.n; ++k) {
      hi = std::max(hi, row.p[k].y + T_.y1[row.p[k].t]);
      lo = std::min(lo, row.p[k].y + T_.y0[row.p[k].t]);
    }
    if (!moved) tops_.push_back({r, row.top, row.bot});
    top = top || r >= R - 4 || std::max(hi, row.top) > S.low;
    reach_[r] = std::max(was, hi) + gap + 0.05f;
    row.top = hi;
    row.bot = lo;
    crest_[r] = crest = std::max(crest, hi);
  }
  S.sum = a < 0 ? delta : S.sum + delta;
  if (!top) {
    S.cost = S.sky + kMean * S.sum / half_;
    return true;
  }
  float sky[kSamples] = {};
  const float cell = static_cast<float>(L_ / kSamples);
  double over = 0;
  float low = 0;
  for (int r = R - 1; r >= 0; --r) {
    const Row& row = S.rows[r];
    if (!row.n || row.top <= low) continue;
    over = std::max(over, row.top - W_);
    for (int k = 0; k < row.n; ++k) {
      const Piece& p = row.p[k];
      const float hi = p.y + T_.y1[p.t];
      const int c0 = std::max(0, static_cast<int>((p.x - p.h) / cell + 0.5f));
      const int c1 = std::min(kSamples - 1, static_cast<int>((p.x + p.h) / cell - 0.5f));
      for (int c = c0; c <= c1; ++c) sky[c] = std::max(sky[c], hi);
    }
    if (r < R - 2) {
      float part[8];
      std::copy(sky, sky + 8, part);
      for (int c = 8; c < kSamples; c += 8)
        for (int q = 0; q < 8; ++q) part[q] = sky[c + q] < part[q] ? sky[c + q] : part[q];
      low = *std::min_element(part, part + 8);
    }
  }
  double sum = 0, high = 0;
  for (float s : sky) {
    const double v = s / W_, v2 = v * v, v4 = v2 * v2;
    sum += v4 * v4;
    high += std::max(0.0, s - W_);
  }
  S.low = low;
  S.over = over;
  const double mean = W_ * std::sqrt(std::sqrt(std::sqrt(sum / kSamples)));  // trung bình bậc 8: chỗ cao nặng hơn chỗ thấp
  S.sky = mean + kHigh * high / kSamples + kMax * std::max(0.0, over);
  S.cost = S.sky + kMean * S.sum / half_;
  return true;
}

// Khởi đầu: xếp lần lượt theo loại vào các hàng đủ chỗ.
// Xuất phát có trật tự: cứ hai hàng kề nhau (một xuôi, một ngược nếu được lật) mang cùng một dãy mảnh, nên các mảnh cùng loại, cùng cỡ
// nằm chồng khít lên nhau như lưới tinh thể. Lưới hàng một loại mảnh quần phủ 90% khi xen xuôi ngược, 83-84% khi cùng chiều.
Stack Annealer::crystal(double len) {
  set_length(len);
  Stack S;
  std::map<int, int> cnt;
  for (int t : sh_.pool) ++cnt[t];
  struct Kind {
    int t, n;
    float h, w;
  };
  std::vector<Kind> kinds;
  for (const auto& [t, n] : cnt) kinds.push_back({t, n, T_.y1[t] - T_.y0[t], T_.w[t]});
  // Mảnh cao gần bằng nhau vào cùng hàng; trong một nhóm chiều cao thì theo bề rộng. Mỗi lần gọi xáo nhẹ để các luồng khác nhau.
  const float mix = static_cast<float>(0.06 * rng_.uni());
  std::vector<std::pair<float, int>> key(kinds.size());
  for (size_t k = 0; k < kinds.size(); ++k) key[k] = {kinds[k].h * (1.0f + mix * static_cast<float>(rng_.uni() - 0.5)), static_cast<int>(k)};
  std::sort(key.begin(), key.end(), [](const auto& a, const auto& b) { return a.first > b.first; });
  const int m = std::max(1, static_cast<int>(kBand));
  auto add = [&](Row& r, int t) {
    r.p[r.n].t = t;
    ++r.n;
    r.w += T_.w[t];
  };
  std::vector<int> odd;
  size_t band = 0;  // hàng đầu của dải đang xếp
  for (const auto& [h, k] : key) {
    (void)h;
    const Kind& d = kinds[static_cast<size_t>(k)];
    for (int q = 0; q < d.n / m; ++q) {
      size_t b = band;
      if (S.rows.empty() || S.rows[b].w + d.w > L_ + kGap || S.rows[b].n >= kMaxRow - 1) {
        b = S.rows.size();
        for (size_t o = 0; o + m <= S.rows.size(); o += static_cast<size_t>(m))  // dải cũ còn chỗ thì điền trước
          if (S.rows[o].w + d.w <= L_ + kGap && S.rows[o].n < kMaxRow - 1) {
            b = o;
            break;
          }
        if (b == S.rows.size()) {
          for (int r = 0; r < m; ++r) S.rows.emplace_back();
          band = b;
        }
      }
      for (int r = 0; r < m; ++r) add(S.rows[b + static_cast<size_t>(r)], d.t);
    }
    for (int q = 0; q < d.n % m; ++q) odd.push_back(d.t);
  }
  for (int t : odd) {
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
    add(*to, t);
  }
  for (size_t k = 0; k < S.rows.size(); ++k) {
    Row& r = S.rows[k];
    if (T_.flip[0] >= 0 && k % 2)
      for (int q = 0; q < r.n; ++q) r.p[q].t = turned(r.p[q].t);
    lay_x(r);
  }
  drop(S, -1, -1, nullptr, nullptr);
  return S;
}

// Hàng dựng từ một bản vẽ có sẵn: mảnh nào nằm trên mảnh khác (trùng khoảng ngang) thì ở hàng cao hơn.
Stack Annealer::from_items(const std::vector<Item>& items, double len) {
  set_length(len);
  struct One {
    int t;
    double x0, x1, y;
  };
  std::vector<One> v;
  std::map<int, int> want;
  for (int t : sh_.pool) ++want[t];
  for (const Item& it : items) {
    int base = -1;
    for (const auto& [t, n] : want)
      if (n > 0 && T_.type[t] == it.type) base = t;
    if (base < 0) continue;
    --want[base];
    int best = base;
    double off = 1e9;
    for (int i : {base, T_.flip[base], T_.quarter[base], T_.quarter[base] >= 0 ? T_.flip[T_.quarter[base]] : -1}) {
      if (i < 0) continue;
      const double d = std::fabs(std::remainder(it.pose.th - T_.axis[i] * 0.5 * kPi, 2 * kPi));
      if (d < off) {
        off = d;
        best = i;
      }
    }
    v.push_back({best, it.pose.x + T_.box[best].x0, it.pose.x + T_.box[best].x1, it.pose.y});
  }
  std::sort(v.begin(), v.end(), [](const One& a, const One& b) { return a.y < b.y; });
  std::vector<int> level(v.size(), 0);
  int top = 0;
  for (size_t b = 0; b < v.size(); ++b) {
    for (size_t a = 0; a < b; ++a)
      if (std::min(v[a].x1, v[b].x1) - std::max(v[a].x0, v[b].x0) > 0.25 * std::min(v[a].x1 - v[a].x0, v[b].x1 - v[b].x0)) level[b] = std::max(level[b], level[a] + 1);
    top = std::max(top, level[b]);
  }
  Stack S;
  S.rows.resize(static_cast<size_t>(top) + 1);
  std::vector<int> odd;
  for (int l = 0; l <= top; ++l) {
    std::vector<One> r;
    for (size_t k = 0; k < v.size(); ++k)
      if (level[k] == l) r.push_back(v[k]);
    std::sort(r.begin(), r.end(), [](const One& a, const One& b) { return a.x0 + a.x1 < b.x0 + b.x1; });
    Row& R = S.rows[static_cast<size_t>(l)];
    double w = 0;
    for (const One& o : r) w += T_.w[o.t];
    while (!r.empty() && (w > L_ + kGap || r.size() >= kMaxRow - 1)) {
      odd.push_back(r.back().t);
      w -= T_.w[r.back().t];
      r.pop_back();
    }
    double x = 0, rest = w;
    for (const One& o : r) {  // chỗ hở trước mảnh để mảnh nằm gần chỗ cũ nhất mà hàng vẫn đủ chỗ
      const double at = std::max(x, std::min(o.x0, L_ + kGap - rest));
      Piece& p = R.p[R.n++];
      p.t = o.t;
      p.g = static_cast<float>(at - x);
      R.s += p.g;
      R.w += T_.w[o.t];
      x = at + T_.w[o.t];
      rest -= T_.w[o.t];
    }
  }
  for (const auto& [t, n] : want)
    for (int q = 0; q < n; ++q) odd.push_back(t);
  for (int t : odd) {
    Row* to = nullptr;
    for (size_t k = S.rows.size(); k-- > 0;)
      if (tail(S.rows[k]) >= T_.w[t] && S.rows[k].n < kMaxRow - 1) {
        to = &S.rows[k];
        break;
      }
    if (!to) {
      S.rows.emplace_back();
      to = &S.rows.back();
    }
    to->p[to->n++].t = t;
    to->w += T_.w[t];
  }
  for (Row& r : S.rows) lay_x(r);
  drop(S, -1, -1, nullptr, nullptr);
  if (std::getenv("SASTAT")) std::fprintf(stderr, "tu ban ve: %zu manh, %zu hang, du %zu, cao %.0f / %.0f, dai %.0f\n", v.size(), S.rows.size(), odd.size(), S.over + W_, W_, len);
  return S;
}

// Luyện kim ở cấp cột: bản vẽ là các cột kề nhau, mỗi cột là một chồng mảnh gần cùng bề rộng nên mảnh cùng loại nằm chồng lên nhau, xuôi xen
// ngược. Đổi một mảnh chỉ phải tra lại bảng độ cao của một hai cột, nhanh hơn cả chục lần so với thả lại chồng hàng.
Stack Annealer::columns(double secs) {
  struct Unit {
    int t, m;  // khuôn xuôi, số mảnh nằm cạnh nhau
    float w;
  };
  struct At {
    int u;
    bool turned;
    float s;  // vị trí trong phần rộng thừa của cột, 0: sát trái, 1: sát phải
  };
  struct Col {
    std::vector<At> v;
    double w = 0, h = 0;
  };
  const double H = up_ ? 1e9 : W_;
  // Mảnh hẹp thì ghép vài mảnh cạnh nhau thành một khối rộng cỡ mảnh lớn trung bình.
  double sw = 0, sa = 0;
  for (int t : sh_.pool) {
    const double a = inst_.types[T_.type[t]].area;
    sw += a * T_.w[t];
    sa += a;
  }
  const double mean = sw / sa;
  std::map<int, int> cnt;
  for (int t : sh_.pool) ++cnt[t];
  std::vector<Unit> U;
  std::vector<int> loose;  // mảnh lẻ không đủ một khối
  for (const auto& [t, n] : cnt) {
    const int m = std::max(1, static_cast<int>(std::lround(mean / T_.w[t])));
    for (int q = 0; q < n / m; ++q) U.push_back({t, m, static_cast<float>(m * T_.w[t])});
    if (n % m) U.push_back({t, n % m, static_cast<float>((n % m) * T_.w[t])});
  }
  (void)loose;
  auto kind = [&](const At& a) { return a.turned && T_.flip[0] >= 0 ? T_.flip[U[a.u].t] : U[a.u].t; };
  auto above = [&](const At& a, const At& b, double wc) {  // gốc của b cao hơn gốc của a bao nhiêu
    const Unit &A = U[a.u], &B = U[b.u];
    const int ta = kind(a), tb = kind(b);
    const size_t pair = static_cast<size_t>(ta) * T_.n + tb;
    const float wa = T_.w[ta], wb = T_.w[tb], xa = static_cast<float>(a.s * (wc - A.w)) + 0.5f * wa, xb = static_cast<float>(b.s * (wc - B.w)) + 0.5f * wb, far = 0.5f * (wa + wb) - 0.05f;
    float h = -1e9f;
    for (int i = 0; i < A.m; ++i)
      for (int j = 0; j < B.m; ++j) {
        const float dc = xb + j * wb - xa - i * wa;
        if (std::fabs(dc) < far) h = std::max(h, T_.height(pair, dc));
      }
    return h > -1e8f ? h : T_.y1[ta] - T_.y0[tb];
  };
  auto measure = [&](Col& c) {
    c.w = 0;
    c.h = 0;
    for (const At& a : c.v) c.w = std::max<double>(c.w, U[a.u].w);
    double y = 0;
    for (size_t k = 0; k < c.v.size(); ++k) {
      const int t = kind(c.v[k]);
      y = k ? std::max<double>(y + above(c.v[k - 1], c.v[k], c.w), -T_.y0[t]) : -T_.y0[t];
      c.h = std::max(c.h, y + T_.y1[t]);
    }
  };
  std::vector<int> order(U.size());
  for (size_t k = 0; k < order.size(); ++k) order[k] = static_cast<int>(k);
  std::vector<double> key(static_cast<size_t>(T_.n));
  std::map<std::string, double> of;  // các cỡ của cùng một mảnh đứng cạnh nhau
  for (int t = 0; t < T_.n; ++t) {
    const std::string& id = inst_.types[T_.type[t]].id;
    if (!of.count(id)) of[id] = rng_.uni();
    key[t] = 1e6 * std::floor(1e3 * of[id]) + T_.w[t];
  }
  std::sort(order.begin(), order.end(), [&](int a, int b) { return key[U[a].t] < key[U[b].t]; });
  std::vector<Col> C(1);
  for (int u : order) {
    C.back().v.push_back({u, C.back().v.size() % 2 == 1, 0.0f});
    measure(C.back());
    if (C.back().h > H) {
      const At last = C.back().v.back();
      C.back().v.pop_back();
      measure(C.back());
      C.emplace_back();
      C.back().v.push_back({last.u, false, 0.0f});
      measure(C.back());
    }
  }
  C.emplace_back();
  C.emplace_back();
  double tight = 1.0;  // phạt phần cao quá khổ
  auto total = [&] {
    double s = 0, open = 0;
    for (const Col& c : C) {
      if (c.v.empty()) continue;
      s += c.w * (std::max(c.h, H) + tight * std::max(0.0, c.h - H)) / H;
      open = std::max(open, c.w * (H - c.h) / H);
    }
    return s - open;
  };
  auto widths = [&] {
    double s = 0;
    for (const Col& c : C) s += c.v.empty() ? 0 : c.w;
    return s;
  };
  double cur = total();
  const double first = cur;
  std::vector<Col> best;
  double best_cost = 1e300;
  const auto t0 = std::chrono::steady_clock::now();
  auto gone = [&] { return std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count() / secs; };
  static const double kC0 = env("SA_CT0", 12.0), kC1 = env("SA_CT1", 0.4);
  double temp = kC0, part = 0;
  long long it = 0, ok = 0;
  Col sa1, sb1;
  for (;; ++it) {
    if ((it & 255) == 0) {
      part = gone();
      if (part >= 1) break;
      temp = kC0 * std::pow(kC1 / kC0, part);
      tight = 0.5 + 4.0 * part;
      cur = total();
    }
    const size_t a = rng_.below(C.size());
    size_t b = rng_.below(C.size());
    Col &A = C[a], &B = C[b];
    if (A.v.empty()) continue;
    const size_t i = rng_.below(A.v.size());
    const double r = rng_.uni();
    sa1 = A;
    if (a != b) sb1 = B;
    bool two = false;
    if (r < 0.5) {  // tráo hai mảnh
      if (B.v.empty()) continue;
      const size_t j = rng_.below(B.v.size());
      if (a == b && i == j) continue;
      std::swap(A.v[i].u, B.v[j].u);
      if (rng_.uni() < 0.3) A.v[i].turned = !A.v[i].turned;
      two = a != b;
    } else if (r < 0.7) {  // dời một mảnh
      At x = A.v[i];
      A.v.erase(A.v.begin() + static_cast<long>(i));
      if (rng_.uni() < 0.5) x.turned = !x.turned;
      B.v.insert(B.v.begin() + static_cast<long>(rng_.below(B.v.size() + 1)), x);
      two = a != b;
    } else if (r < 0.8) {
      A.v[i].turned = !A.v[i].turned;
    } else if (r < 0.88) {
      A.v[i].s = rng_.uni() < 0.5 ? (rng_.uni() < 0.5 ? 0.0f : 1.0f) : static_cast<float>(rng_.uni());
    } else if (r < 0.94) {  // tráo phần trên của hai cột
      if (a == b) continue;
      const size_t j = rng_.below(B.v.size() + 1);
      std::vector<At> ta(A.v.begin() + static_cast<long>(i), A.v.end()), tb(B.v.begin() + static_cast<long>(j), B.v.end());
      A.v.resize(i);
      B.v.resize(j);
      A.v.insert(A.v.end(), tb.begin(), tb.end());
      B.v.insert(B.v.end(), ta.begin(), ta.end());
      two = true;
    } else {  // quay ngược một đoạn của cột
      const size_t j = rng_.below(A.v.size());
      const size_t lo = std::min(i, j), hi = std::max(i, j);
      std::reverse(A.v.begin() + static_cast<long>(lo), A.v.begin() + static_cast<long>(hi) + 1);
      for (size_t k = lo; k <= hi; ++k) A.v[k].turned = !A.v[k].turned;
    }
    measure(A);
    if (two) measure(B);
    const double now = total();
    if (now <= cur + temp * minus_log(rng_)) {
      cur = now;
      ++ok;
      if (part > 0.5) {
        bool fits = true;
        for (const Col& c : C) fits = fits && c.h <= H;
        if (fits && now < best_cost) {
          best_cost = now;
          best = C;
        }
      }
    } else {
      std::swap(A, sa1);
      if (a != b) std::swap(B, sb1);
    }
  }
  if (best_cost < 1e299) C = best;
  std::vector<Col> full;
  for (Col& c : C)
    if (!c.v.empty()) full.push_back(c);
  for (size_t k = full.size(); k-- > 1;) std::swap(full[k], full[rng_.below(k + 1)]);
  C = full;
  double len = widths();
  if (std::getenv("SASTAT")) {
    std::fprintf(stderr, "cap cot: %zu khoi, dau %.0f -> %.0f (%s), %zu cot rong %.0f, %lld phep thu, nhan %.1f%%\n", U.size(), first, best_cost < 1e299 ? best_cost : cur, best_cost < 1e299 ? "vua kho" : "QUA KHO", C.size(), len, it, 100.0 * ok / it);
    if (env("SA_CSHOW", 0) > 0)
      for (const Col& c : C) {
        std::fprintf(stderr, "   cot %.0f cao %.0f:", c.w, c.h);
        for (const At& a : c.v) std::fprintf(stderr, " %s%s%s", inst_.types[T_.type[U[a.u].t]].id.c_str() + (inst_.types[T_.type[U[a.u].t]].id.rfind("piece", 0) == 0 ? 5 : 0), U[a.u].m > 1 ? ("x" + std::to_string(U[a.u].m)).c_str() : "", a.turned ? "'" : "");
        std::fprintf(stderr, "\n");
      }
  }
  set_length(len + 1.0);
  Stack S;
  size_t rows = 0;
  for (const Col& c : C) rows = std::max(rows, c.v.size());
  S.rows.resize(rows);
  double x = 0;
  for (const Col& c : C) {
    for (size_t k = 0; k < c.v.size(); ++k) {
      const At& a = c.v[k];
      const int t = kind(a);
      Row& r = S.rows[k];
      double at = x + a.s * (c.w - U[a.u].w);
      for (int q = 0; q < U[a.u].m; ++q) {
        Piece& p = r.p[r.n++];
        p.t = t;
        p.g = static_cast<float>(std::max(0.0, at - r.w - r.s));
        r.s += p.g;
        r.w += T_.w[t];
        at += T_.w[t];
      }
    }
    x += c.w;
  }
  for (Row& r : S.rows) lay_x(r);
  drop(S, -1, -1, nullptr, nullptr);
  if (std::getenv("SASTAT")) std::fprintf(stderr, "   thanh hang: %zu hang, cao %.0f / %.0f, dai %.0f\n", S.rows.size(), S.over + W_, W_, size_);
  return S;
}

// THU NGHIEM: đọc bản vẽ xuất phát "st2 L" rồi mỗi dòng "loại góc x y".
std::vector<Item> read_start(const char* fn, double& len) {
  std::vector<Item> v;
  std::FILE* f = std::fopen(fn, "r");
  if (!f) return v;
  char tag[16];
  if (std::fscanf(f, "%15s %lf", tag, &len) == 2) {
    int t;
    double th, x, y;
    while (std::fscanf(f, "%d %lf %lf %lf", &t, &th, &x, &y) == 4) v.push_back({t, {th, x, y}});
  }
  std::fclose(f);
  return v;
}

Stack Annealer::fill(double len) {
  if (kOrder > 0 && rng_.uni() < kOrder) return crystal(len);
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
    if (T_.flip[0] >= 0 && k % 2)  // hàng xuôi xen hàng ngược
      for (int q = 0; q < r.n; ++q) r.p[q].t = turned(r.p[q].t);
    lay_x(r);
  }
  drop(S, -1, -1, nullptr, nullptr);
  return S;
}

// Đổi chiều dài thành L. Hàng nào dài quá thì đổi một mảnh lấy mảnh hẹp hơn ở hàng còn chỗ; false: không xong.
bool Annealer::resize(Stack& S, double L) {
  set_length(L);
  if (up_) {  // bề dài hàng không đổi, chỉ hạ (hoặc nâng) mức cao
    drop(S, -1, -1, nullptr, nullptr);
    return true;
  }
  auto room = [&](const Row& r) {  // chỗ hở có thể rút ở hàng r (âm: hàng đang quá dài)
    double g = tail(r);
    for (int k = 0; k < r.n; ++k) g += r.p[k].g;
    return g;
  };
  for (Row& r : S.rows) {
    double miss = -room(r);
    for (int t = 0; t < 400 && miss > 0; ++t) {
      Row& o = S.rows[rng_.below(S.rows.size())];
      if (&o == &r || !o.n || !r.n) continue;
      const int i = static_cast<int>(rng_.below(r.n)), j = static_cast<int>(rng_.below(o.n));
      const double dw = T_.w[r.p[i].t] - T_.w[o.p[j].t];
      if (dw <= 0 || room(o) < dw) continue;
      std::swap(r.p[i].t, o.p[j].t);
      r.w -= dw;
      miss -= dw;
      absorb(o, j, dw);
    }
    if (miss > 0) return false;
  }
  for (Row& r : S.rows) {
    if (tail(r) < 0) take(r, r.n - 1, -tail(r));
    if (tail(r) < -0.01) return false;
    lay_x(r);
  }
  drop(S, -1, -1, nullptr, nullptr);
  return true;
}

// Trả các hàng về như trước lần đổi hàng a, b thành ra_, rb_ (chưa trả điểm).
void Annealer::undo(Stack& cur, int a, int b) {
  for (const Old& o : log_) cur.rows[o.r].p[o.k].y = o.y;
  for (const Edge& o : tops_) {
    cur.rows[o.r].top = o.top;
    cur.rows[o.r].bot = o.bot;
  }
  exchange(cur.rows[a], ra_);
  if (a != b) exchange(cur.rows[b], rb_);
}

// Xem nhanh: chỉ riêng mảnh k mới của hàng r (hàng đó sẽ thành `row`) đã đội hàng ngay trên lên quá nhiều thì khỏi thả lại cả bản vẽ.
bool Annealer::hopeless(const Stack& cur, int r, const Row& row, int k, double room) const {
  const int R = static_cast<int>(cur.rows.size());
  if (r + 1 >= R) return false;
  const Piece& p = row.p[k];
  const float x0 = p.x - p.h, x1 = p.x + p.h;
  float y = -T_.y0[p.t];
  if (r > 0) {
    const Row& below = cur.rows[r - 1];
    int c = 0;
    while (c < below.n && below.p[c].x + below.p[c].h <= x0) ++c;
    for (; c < below.n && below.p[c].x - below.p[c].h < x1; ++c)
      y = std::max(y, below.p[c].y + T_.height(static_cast<size_t>(below.p[c].t) * T_.n + p.t, p.x - below.p[c].x));
  }
  const Row& above = cur.rows[r + 1];
  int c = 0;
  double rise = 0;
  while (c < above.n && above.p[c].x + above.p[c].h <= x0) ++c;
  for (; c < above.n && above.p[c].x - above.p[c].h < x1; ++c) {
    const Piece& u = above.p[c];
    rise += std::max(0.0f, y + T_.height(static_cast<size_t>(p.t) * T_.n + u.t, u.x - p.x) - u.y) * u.h;
  }
  return rise > room;
}

// Hàng a, b của cur được đề nghị đổi thành ra_, rb_ (a == b: chỉ một hàng): nhận thì đổi hẳn, không thì trả lại như cũ.
bool Annealer::judge(Stack& cur, int a, int b, double temp, int i, int j) {
  Row &ra = ra_, &rb = rb_;
  if (tail(ra) < -0.01 || (a != b && tail(rb) < -0.01)) return false;
  const double cost = cur.cost, over = cur.over, sky = cur.sky, sum = cur.sum;
  const float low = cur.low;
  lay_x(ra, &cur.rows[a]);
  if (a != b) lay_x(rb, &cur.rows[b]);
  const double worse = temp * minus_log(rng_);  // chấp nhận tăng tới chừng này
  const double room = 0.5 * L_ * (kEarly * worse + kEarly0);
  if (i >= 0 && (hopeless(cur, a, ra, i, room) || (j >= 0 && hopeless(cur, b, rb, j, room)))) {
    ++evals;
    return false;
  }
  exchange(cur.rows[a], ra);
  if (a != b) exchange(cur.rows[b], rb);
  if (drop(cur, a, b, &ra, a != b ? &rb : &ra, room) && cur.cost <= cost + worse) return true;
  undo(cur, a, b);
  cur.cost = cost;
  cur.sky = sky;
  cur.sum = sum;
  cur.over = over;
  cur.low = low;
  return false;
}

// Tính lại tổng bề rộng và tổng chỗ hở của hàng.
void Annealer::add_up(Row& r) const {
  r.w = r.s = 0;
  for (int k = 0; k < r.n; ++k) {
    r.w += T_.w[r.p[k].t];
    r.s += r.p[k].g;
  }
}

// ra_, rb_ = hàng A, B sau khi đổi một hoặc hai mảnh liền nhau từ mảnh i của A lấy một hoặc hai mảnh liền nhau của B.
bool Annealer::swap_segments(const Row& A, const Row& B, int i) {
  const int j = static_cast<int>(rng_.below(B.n));
  const int k = rng_.uni() < 0.5 ? 1 : 2, l = k == 1 ? 2 : static_cast<int>(1 + rng_.below(2));
  if (i + k > A.n || j + l > B.n || A.n - k + l >= kMaxRow || B.n - l + k >= kMaxRow) return false;
  double wa = 0, wb = 0;
  for (int q = 0; q < k; ++q) wa += T_.w[A.p[i + q].t];
  for (int q = 0; q < l; ++q) wb += T_.w[B.p[j + q].t];
  if (std::max(A.w - wa + wb, B.w - wb + wa) > L_ + kGap) return false;
  auto make = [&](Row& r, const Row& M, int m, int cut, const Row& N, int n, int put) {  // M bỏ `cut` mảnh từ m, thay bằng `put` mảnh từ n của N
    r = M;
    std::copy(M.p + m + cut, M.p + M.n, r.p + m + put);
    std::copy(N.p + n, N.p + n + put, r.p + m);
    r.n = M.n - cut + put;
    r.p[m].g = M.p[m].g;
    double more = 0;  // đoạn mới dài hơn đoạn cũ chừng này
    for (int q = 0; q < put; ++q) more += T_.w[r.p[m + q].t] + (q ? r.p[m + q].g : 0);
    for (int q = 0; q < cut; ++q) more -= T_.w[M.p[m + q].t] + (q ? M.p[m + q].g : 0);
    const int at = rng_.uni() < 0.5 ? m : m + put;
    if (more < 0 && at < r.n) r.p[at].g -= static_cast<float>(more);
    add_up(r);
    if (more > 0) take(r, m + put - 1, more);  // các mảnh khác đứng yên nếu đủ chỗ hở quanh đoạn mới
    return tail(r) >= -0.01;
  };
  return make(ra_, A, i, k, B, j, l) && make(rb_, B, j, l, A, i, k);
}

// Một phép thử ở nhiệt độ temp: tráo, xoay, dời chỗ hở...; true nếu bố cục đổi.
bool Annealer::step(Stack& cur, double temp) {
  Row &ra = ra_, &rb = rb_;
  const size_t R = cur.rows.size(), a = rng_.below(R);
  size_t b = a;
  const Row& A = cur.rows[a];
  if (!A.n) return false;
  double u = rng_.uni();
  const int i = static_cast<int>(rng_.below(A.n));
  int at = -1, to = -1;  // mảnh mới ở hàng a, b (để xem nhanh)
  if (T_.flip[0] >= 0) {
    const double v = rng_.uni();
    if (v < kFlip) {  // xoay một mảnh, hoặc cả hàng, 180 độ
      ra = A;
      const int q = T_.quarter[ra.p[i].t];
      if (q >= 0 && rng_.uni() < kQuarter) {
        const double dw = T_.w[q] - T_.w[ra.p[i].t];
        ra.p[i].t = q;
        absorb(ra, i, dw);
        at = i;
      } else if (v < 0.85 * kFlip) {
        ra.p[i].t = turned(ra.p[i].t);
        at = i;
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
  if (u <= 1.0 && rng_.uni() < kSegment) {
    b = rng_.below(R);
    if (a == b || !cur.rows[b].n || !swap_segments(A, cur.rows[b], i)) return false;
    return judge(cur, static_cast<int>(a), static_cast<int>(b), temp);
  }
  if (u > 1.0) {
  } else if (u < kSwap) {  // tráo hai mảnh khác loại ở hai hàng
    b = rng_.below(R);
    const Row& B = cur.rows[b];
    if (a == b || !B.n) return false;
    const int j = static_cast<int>(rng_.below(B.n));
    const int ti = A.p[i].t, tj = B.p[j].t;
    if (ti == tj) return false;
    const double dw = T_.w[tj] - T_.w[ti];
    if (std::max(A.w + dw, B.w - dw) > L_ + kGap + 0.01) return false;  // hàng không đủ chỗ hở, khỏi chép
    ra = A;
    rb = B;
    std::swap(ra.p[i].t, rb.p[j].t);
    absorb(ra, i, dw);
    absorb(rb, j, -dw);
    if (a + 1 != b && b + 1 != a) {
      at = i;
      to = j;
    }
  } else if (u < kSwap + kIn) {  // tráo hai mảnh khác loại trong hàng
    const int j = static_cast<int>(rng_.below(A.n));
    if (A.p[i].t == A.p[j].t) return false;
    ra = A;
    std::swap(ra.p[i].t, ra.p[j].t);
  } else if (u < kSwap + kIn + kGapMove) {  // chuyển chỗ hở: dời một mảnh, hoặc dời cả đoạn giữa hai chỗ hở
    ra = A;
    const int c = static_cast<int>(rng_.below(ra.n + 1));
    const int e = rng_.uni() < kSlide ? (rng_.uni() < 0.5 ? c - 1 : c + 1) : static_cast<int>(rng_.below(ra.n + 1));
    if (c == e || e < 0 || e > ra.n) return false;
    double d = c == ra.n ? tail(ra) : ra.p[c].g;
    if (rng_.uni() < kPart) d *= rng_.uni();
    if (d < 0.5) return false;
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
    const float w = T_.w[A.p[i].t];
    if (a == b || cur.rows[b].w + w > L_ + kGap || cur.rows[b].n >= kMaxRow - 1) return false;
    ra = A;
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
    if (a == b) return false;
    rb = A;
    ra = cur.rows[b];
  }
  return judge(cur, static_cast<int>(a), static_cast<int>(b), temp, at, to);
}

// Còn vừa khi rút thêm một chút mà không đổi thứ tự thì rút luôn.
void Annealer::tighten(Stack& cur) {
  if (up_) {
    float top = 0;
    for (const Row& r : cur.rows) top = std::max(top, r.top);
    resize(cur, top + 0.01);
    return;
  }
  for (double d = kTight > 0 ? 0.004 : 0.0; d > 0.0004; d *= 0.5)
    while (true) {
      Stack t = cur;
      const double L = size_;
      if (squeezable(t, L * d) && resize(t, L * (1 - d)) && t.over <= kOver) {
        cur = std::move(t);
        continue;
      }
      set_length(L);
      break;
    }
}

void Annealer::offer(const Stack& cur) {
  std::lock_guard<std::mutex> lk(sh_.m);
  if (size_ < sh_.len.load()) {
    sh_.best = cur;
    sh_.len.store(size_);
  }
}

void Annealer::run(Deadline dl) {
  Stack cur;
  if (sh_.len.load() < 1e300) {  // đi tiếp từ bản tốt nhất của lần luyện trước
    std::lock_guard<std::mutex> lk(sh_.m);
    cur = sh_.best;
    set_length(sh_.len.load());
  } else {
    double len = 0;
    std::vector<Item> from;
    if (std::getenv("SA_START")) from = read_start(std::getenv("SA_START"), len);
    for (Item& it : from) it.pose.th -= inst_.types[it.type].theta0;
    if (!from.empty()) cur = from_items(from, len * env("SA_STRETCH", 1.0));
    else if (kCol > 0 && !up_) cur = columns(kCol * left_s(dl));
    else cur = fill(up_ ? sh_.total / (kL0 * L_) : std::max(sh_.widest + 1.0, sh_.total / (kL0 * W_)));
  }
  const double span = left_s(dl);
  double hot = kHot0;
  int n_fill = 0, n_keep = 0, n_adopt = 0;
  double cut = kShrink;  // phần rút ngắn của lượt tới: hỏng thì nhắm gần hơn, được thì nới lại
  int fails = 0;
  bool waited = kOne <= 0;  // chưa chạy lượt nguội chậm
  while (left_s(dl) > 0) {
    double secs = std::max(0.15, kLevel * span);
    if (!waited && good_len > 0 && left_s(dl) < span * (1 - kPre)) {  // một lượt nguội chậm nhắm hẳn tới chiều dài ngắn hơn nhiều
      waited = true;
      const double L = std::min(good_len, sh_.len.load()) * (1.0 - kGoal * (0.6 + 0.8 * rng_.uni()));
      cur = good;
      if (!resize(cur, L)) cur = fill(L);
      hot = kOneHot;
      secs = kOne * span;
      if (std::getenv("SASTAT")) std::fprintf(stderr, "nguoi cham: tu %.0f nham %.0f, %.1f s\n", good_len, L, secs);
    }
    // Một lượt luyện kim ở chiều dài L; đạt "vừa khổ" thì dừng sớm và rút ngắn.
    Stack best = cur;
    const double t_end = left_s(dl) - secs;
    double temp = kT0 * hot;
    bool fit = cur.over <= kOver, other = false;
    for (long long it = 0; !fit; ++it) {
      if ((it & 255) == 0) {
        const double left = left_s(dl);
        if (left <= std::max(0.0, t_end)) break;
        if (kCoop > 0 && sh_.len.load(std::memory_order_relaxed) <= size_ * (1 + 1e-9)) {
          other = true;
          break;
        }
        temp = kT1 + kT0 * hot * std::pow((left - t_end) / secs, 2.0);
      }
      if (step(cur, temp)) {
        if (cur.cost < best.cost) best = cur;
        fit = cur.over <= kOver;
      }
    }
    if (std::getenv("SASTAT") && secs > kLevel * span * 1.01) std::fprintf(stderr, "   xong nguoi cham: %s, du %.1f mm, con %.1f s\n", fit ? "vua" : other ? "nguoi khac hon" : "khong vua", best.over, left_s(dl));
    if (!fit && !other) {
      cur = best;
      if (kDown >= 1 && good_len > 0) {
        hot = hot < 0.7 ? 1.0 : 0.5;
        continue;
      }
      ++fails;
      const double from = kCoop > 0 ? std::min(good_len > 0 ? good_len : 1e300, sh_.len.load()) : good_len;
      if (!good_len) {  // chưa có bản nào vừa khổ: nới dài ra
        resize(cur, size_ * 1.03);
        hot = 0.5;
        continue;
      }
      cut = std::max(kCutMin, cut * kDown);
      hot = fails % 3 == 0 ? 1.0 : kHotFail;
      if (!resize(cur, from * (1.0 - cut))) {
        cur = fill(from * (1.0 - cut));
        hot = 1.0;
      }
      continue;
    }
    if (fit) cut = std::min(kShrink, cut * 1.5);
    fails = 0;
    if (fit) {
      tighten(cur);
      good = cur;
      good_len = size_;
      if (kCoop > 0) offer(cur);
    }
    if (kCoop > 0 && sh_.len.load() < (good_len > 0 ? good_len : 1e300)) {
      std::lock_guard<std::mutex> lk(sh_.m);
      cur = good = sh_.best;
      good_len = sh_.len.load();
      ++n_adopt;
    }
    const double L = good_len * (1.0 - cut * (kCoop > 0 ? 0.6 + 0.8 * rng_.uni() : 1.0));
    hot = kHot;
    if (resize(cur, L)) {
      ++n_keep;
    } else {
      cur = fill(L);
      hot = 1.0;
      ++n_fill;
    }
  }
  if (std::getenv("SASTAT")) std::fprintf(stderr, "levels %d, refills %d, adopted %d, rows %zu, %lld evals\n", n_keep, n_fill, n_adopt, good.rows.size(), evals);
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
      const double x = p.x - S.T.centre(p.t);
      if (ro.upright) out.items.push_back({t, {((S.T.axis[p.t] + 3) & 3) * 0.5 * kPi, p.y, inst.W - kMargin - x}});
      else out.items.push_back({t, {ro.flip ? S.T.axis[p.t] * 0.5 * kPi : inst.types[t].fit_angles[0], x, p.y + kMargin}});
    }
  return out;
}
