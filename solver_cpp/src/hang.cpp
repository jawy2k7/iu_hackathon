#include "hang.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <functional>
#include <mutex>
#include <thread>

namespace {

constexpr double kStep = 2.0;   // bước lưới ngang của bảng độ cao (mm); chỉ dùng để dựng, va chạm vẫn thử bằng vector
constexpr int kSamples = 48;    // số cột đo độ cao trên cùng
constexpr float kNone = -1e9f;
constexpr double kMargin = 0.002;  // chừa ở hai mép khổ vì tọa độ ở đây là float, không thì bản vẽ thò ra ngoài

double env(const char* n, double d) { return std::getenv(n) ? std::atof(std::getenv(n)) : d; }
const double kPad = env("SA_PAD", 0.5), kLine = env("SA_LINE", 1);
const double kSwap = env("SA_SWAP", 0.60), kMove = env("SA_MOVE", 0.02), kGapMove = env("SA_SLACK", 0.27), kIn = env("SA_IN", 0.09);
const double kT0 = env("SA_T0", 8.0), kT1 = env("SA_T1", 0.25), kHot = env("SA_HOT", 0.4), kShrink = env("SA_SHRINK", 0.005);
const double kLevel = env("SA_LEVEL", 0.12), kOver = env("SA_OVER", 0.0), kL0 = env("SA_L0", 0.70), kCoop = env("SA_COOP", 1), kTight = env("SA_TIGHT", 1);
const double kEarly = env("SA_EARLY", 1.0), kEarly0 = env("SA_EARLY0", 1.0);
const double kKeep = env("SA_KEEP", 0), kInsert = env("SA_INS", 0), kSegment = env("SA_SEG", 0), kTail = env("SA_TAIL", 0);
const double kPeek = env("SA_PEEK", 1);
const double kFlip = env("SA_FLIP", 0.20);
const double kSlide = env("SA_SLIDE", 0.5), kPart = env("SA_PART", 0.5);
const double kQuarter = env("SA_QUARTER", 0.4), kQuarterArea = env("SA_QAREA", 0.3), kQuarterLong = env("SA_QLONG", 1.6), kQuarterMost = env("SA_QMOST", 2.0);
const double kDown = env("SA_DOWN", 0.5), kCutMin = env("SA_CUTMIN", 0.0008), kHotFail = env("SA_HOTF", 0.15);
const double kLap = env("SA_LAP", 60.0), kLapPart = env("SA_LAPPART", 0.3), kSnug = env("SA_SNUG", 0.5);
const double kTemper = env("SA_PT", 0), kCut = env("SA_CUT", 0.002), kCold = env("SA_COLD", 0.3), kWarm = env("SA_WARM", 4.0);
const int kRungs = static_cast<int>(env("SA_K", 10)), kSlice = static_cast<int>(env("SA_SLICE", 5000));
const double kHigh = env("SA_HIGH", 6.0), kMax = env("SA_MAX", 0.3);

const int kNorm = static_cast<int>(env("SA_NORM", 0));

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
  std::vector<int> base, pose;         // khuôn gốc và cách xoay so với nó (0: như gốc, 1: ngược, 2, 3: đứng); rỗng nếu không xoay
  std::vector<std::array<int, 4>> turn;  // khuôn của từng cách xoay (-1: không có), theo khuôn gốc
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
          if (kLine > 0 && d >= 1e-9) y = std::min(y, l.y + m * (x - l.x) + off);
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
  float low = 0;  // chỗ thấp nhất của đường chân trời: hàng nào không cao hơn mức này thì khuất hẳn
};

// Một bản sao trong luyện kim song song: luôn chạy ở nhiệt độ của bậc `rung`, bản cạnh nhau đổi bậc cho nhau.
struct Replica {
  Stack s;
  double len = 0;
  int rung = 0;
  bool busy = false;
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
  std::mutex mr;
  std::vector<Replica> reps;
  std::vector<int> who;  // bản sao đang ở từng bậc
  double goal = 0;       // chiều dài các bản sao đang phải đạt
  size_t turn = 0;
  long long tried = 0, swapped = 0;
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
  std::vector<int> id(inst.types.size(), -1);
  for (int t : types) {
    const PieceType& p = inst.types[t];
    int r = static_cast<int>(std::lround(p.fit_angles[0] * 2.0 / kPi)) & 3;
    if (ro.flip && p.rots == 0)  // xoay tự do: đặt nằm dài
      for (int q = 0; q < 2; ++q)
        if (p.fit_axis[q] && p.axis[q].box.x1 - p.axis[q].box.x0 > p.axis[r].box.x1 - p.axis[r].box.x0) r = q;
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
  if (ro.flip)
    for (int i = 0; i < base; ++i) {
      T.base.push_back(i);
      T.pose.push_back(0);
      T.turn.push_back({i, -1, -1, -1});
    }
  T.flip.assign(base, -1);
  T.quarter.assign(base, -1);
  auto more = [&](int i, int turn) {
    T.base.push_back(i);
    T.pose.push_back(turn == 2 ? 1 : turn == 1 ? 2 : 3);
    T.turn[i][T.pose.back()] = static_cast<int>(T.type.size());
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
    if (p.rots != 0 || !p.fit_axis[(T.axis[i] + 1) & 3] || w > kQuarterMost * h || (p.area > kQuarterArea * amax && w > kQuarterLong * h)) continue;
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
      : W_(inst.W - 2 * kMargin), look_(ro.look), press_(ro.press), rng_(seed), sh_(sh), T_(sh.T) {}

  long long evals = 0;
  Stack good;
  double good_len = 0;

  void run(Deadline dl);

 private:
  const double W_;
  const int look_;
  const bool press_;  // luồng này có thử lồng hai mảnh liền nhau không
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
  void set_length(double L) {
    L_ = L;
    cell_k_ = 128.0 / (L + 1.0);
  }

  // Khung bao của hai mảnh liền nhau trong hàng được lấn nhau theo x tối đa chừng này (mm).
  float lap(int t, int u) const { return static_cast<float>(std::min<double>(kLap, kLapPart * std::min(T_.w[t], T_.w[u]))); }
  // Mảnh p nằm ngay bên phải mảnh q cùng hàng, muốn đặt ở độ cao y: độ cao nhỏ nhất >= y mà không chạm q.
  float beside(const Piece& q, const Piece& p, float y) const {
    const float dc = p.x - q.x;
    if (dc >= p.h + q.h) return y;
    const float over = q.y + T_.height(static_cast<size_t>(q.t) * T_.n + p.t, dc);
    if (y >= over || y <= q.y - T_.height(static_cast<size_t>(p.t) * T_.n + q.t, -dc)) return y;
    return over;
  }

  // false: có hai mảnh liền nhau lấn nhau quá mức cho phép. old: hàng trước khi đổi (r chép từ đó), các mảnh đầu hàng chưa đổi thì giữ nguyên.
  bool lay_x(Row& r, const Row* old = nullptr) const {
    double x = 0;
    bool ok = true;
    int k = 0;
    if (old)
      for (const int n = std::min(r.n, old->n); k < n && r.p[k].t == old->p[k].t && r.p[k].g == old->p[k].g; ++k) {
        r.p[k] = old->p[k];  // mảnh cùng loại dời từ chỗ khác tới thì vẫn mang tọa độ cũ
        x += r.p[k].g + T_.w[r.p[k].t];
      }
    for (; k < r.n; ++k) {
      Piece& p = r.p[k];
      const float w = T_.w[p.t];
      if (p.g < -0.01f) ok = ok && k && p.g >= -lap(r.p[k - 1].t, p.t) - 0.01f;
      x += p.g;
      p.h = 0.5f * w;
      p.x = static_cast<float>(x + 0.5 * (w - kGap));
      set_cells(p);
      x += w;
    }
    return ok;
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

  // Thôi lồng mảnh i với hai mảnh bên cạnh; trả về số mm hàng dài thêm.
  static double loosen(Row& r, int i) {
    double more = 0;
    for (int k = i; k <= i + 1 && k < r.n; ++k)
      if (r.p[k].g < 0) {
        more -= r.p[k].g;
        r.p[k].g = 0;
      }
    r.s += more;
    return more;
  }

  // Mảnh i của hàng r vừa đổi, rộng hơn mảnh cũ dw: thôi lồng với hai mảnh bên cạnh, giữ chỗ các mảnh khác.
  void absorb(Row& r, int i, double dw) {
    r.w += dw;
    dw += loosen(r, i);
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
  bool step(Stack& cur, double temp);
  bool judge(Stack& cur, int a, int b, double temp, int i = -1, int j = -1);
  bool hopeless(const Stack& cur, int r, const Row& row, int k, double room) const;
  void add_up(Row& r) const;
  bool reorder(const Row& A, int i);
  bool swap_segments(const Row& A, const Row& B, int i);
  bool swap_tails(const Row& A, const Row& B, int i);
  void undo(Stack& cur, int a, int b);
  void tighten(Stack& cur);
  bool squeezable(const Stack& S, double cut) const {  // mọi hàng rút được `cut` mm mà không đổi mảnh
    for (const Row& r : S.rows) {
      double g = tail(r) - cut;
      for (int k = 0; k < r.n && g < 0; ++k) g += std::max(0.0f, r.p[k].g);
      if (g < 0) return false;
    }
    return true;
  }
  void offer(const Stack& cur);
  void temper(Deadline dl);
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
    bool left = false;  // mảnh ngay bên trái vừa đổi chỗ
    for (int k = 0; k < row.n; ++k) {
      Piece& p = row.p[k];
      const Piece* beside_ = k && row.p[k - 1].x + row.p[k - 1].h > p.x - p.h + 0.06f ? &row.p[k - 1] : nullptr;  // hai mảnh kề nhau: sai số float không tính là lấn
      const bool push = left && beside_;
      left = false;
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
        if (!push && !meet(c, near)) continue;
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
      if (beside_) y = beside(*beside_, p, y);
      if (kept && y == p.y) continue;
      left = true;
      if (!moved) {
        log_.push_back({r, k, p.y});
        rise += (y - p.y) * p.h;
        p.y = y;
        if (rise > most) return false;
      }
      p.y = y;
      d = d | c;
    }
    if (moved && old)
      for (int k = row.n; k < old->n; ++k) d = d | cells(old->p[k]);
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
  if (!top) return true;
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
  double mean = 0, high = 0;
  for (float s : sky) {
    mean += s;
    high += std::max(0.0, s - W_);
  }
  S.low = low;
  S.over = over;
  if (kNorm > 0) {  // chuẩn bậc 2^kNorm của đường chân trời: chỗ cao nặng hơn chỗ thấp
    double sum = 0;
    for (float s : sky) {
      double v = s / W_;
      for (int q = 0; q < kNorm; ++q) v *= v;
      sum += v;
    }
    sum /= kSamples;
    for (int q = 0; q < kNorm; ++q) sum = std::sqrt(sum);
    S.cost = W_ * sum + kHigh * high / kSamples + kMax * std::max(0.0, over);
    return true;
  }
  S.cost = (mean + kHigh * high) / kSamples + kMax * std::max(0.0, over);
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
  auto room = [&](const Row& r) {  // chỗ hở có thể rút ở hàng r (âm: hàng đang quá dài)
    double g = tail(r);
    for (int k = 0; k < r.n; ++k) g += std::max(0.0f, r.p[k].g);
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
    for (int k = 1; k < r.n; ++k) {
      const float most = -lap(r.p[k - 1].t, r.p[k].t);
      if (r.p[k].g >= most) continue;
      r.s += most - r.p[k].g;
      r.p[k].g = most;
    }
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
  const double cost = cur.cost, over = cur.over;
  const float low = cur.low;
  if (!lay_x(ra, &cur.rows[a]) || (a != b && !lay_x(rb, &cur.rows[b]))) return false;
  const double worse = temp * minus_log(rng_);  // chấp nhận tăng tới chừng này
  const double room = 0.5 * L_ * (kEarly * worse + kEarly0);
  if (kPeek > 0 && i >= 0 && (hopeless(cur, a, ra, i, room) || (j >= 0 && hopeless(cur, b, rb, j, room)))) {
    ++evals;
    return false;
  }
  exchange(cur.rows[a], ra);
  if (a != b) exchange(cur.rows[b], rb);
  if (drop(cur, a, b, &ra, a != b ? &rb : &ra, room) && cur.cost <= cost + worse) return true;
  undo(cur, a, b);
  cur.cost = cost;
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

// ra_ = hàng A với mảnh i dời sang chỗ khác trong hàng.
bool Annealer::reorder(const Row& A, int i) {
  const int j = static_cast<int>(rng_.below(A.n));
  if (i == j) return false;
  ra_ = A;
  if (i < j) std::rotate(ra_.p + i, ra_.p + i + 1, ra_.p + j + 1);
  else std::rotate(ra_.p + j, ra_.p + i, ra_.p + i + 1);
  return true;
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

// ra_, rb_ = hàng A, B đổi phần đuôi cho nhau, cắt ở gần cùng một vị trí ngang.
bool Annealer::swap_tails(const Row& A, const Row& B, int i) {
  auto start = [&](const Piece& p) { return p.x - 0.5 * (T_.w[p.t] - kGap); };
  const double at = start(A.p[i]);
  int j = 0;
  while (j < B.n && start(B.p[j]) < at) ++j;
  if (j > 0 && (j == B.n || at - start(B.p[j - 1]) < start(B.p[j]) - at)) --j;
  if ((i == 0 && j == 0) || i + B.n - j >= kMaxRow || j + A.n - i >= kMaxRow) return false;
  auto make = [&](Row& r, const Row& M, int m, const Row& N, int n) {
    r = M;
    std::copy(N.p + n, N.p + N.n, r.p + m);
    r.n = m + N.n - n;
    const double end = m ? start(M.p[m - 1]) + T_.w[M.p[m - 1].t] : 0;
    double over = 0;
    if (n < N.n) {
      const double g = start(N.p[n]) - end;
      r.p[m].g = static_cast<float>(std::max(0.0, g));
      over = std::max(0.0, -g);
    }
    add_up(r);
    if (r.w > L_ + kGap) return false;
    if (over > 0 && m < r.n) take(r, m, over);
    return tail(r) >= -0.01;
  };
  return make(ra_, A, i, B, j) && make(rb_, B, j, A, i);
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
  if (u <= 1.0 && kInsert + kSegment + kTail > 0) {
    const double v = rng_.uni();
    if (v < kInsert + kSegment + kTail) {
      if (v < kInsert) {
        if (!reorder(A, i)) return false;
        return judge(cur, static_cast<int>(a), static_cast<int>(a), temp);
      }
      b = rng_.below(R);
      const Row& B = cur.rows[b];
      if (a == b || !B.n) return false;
      if (v < kInsert + kSegment ? !swap_segments(A, B, i) : !swap_tails(A, B, i)) return false;
      return judge(cur, static_cast<int>(a), static_cast<int>(b), temp);
    }
  }
  if (u > 1.0) {
  } else if (u < kSwap) {  // tráo hai mảnh khác loại ở hai hàng
    b = rng_.below(R);
    const Row& B = cur.rows[b];
    if (a == b || !B.n) return false;
    const int j = static_cast<int>(rng_.below(B.n));
    const int ti = A.p[i].t, tj = B.p[j].t;
    if (ti == tj) return false;
    int ni = tj, nj = ti;
    if (kKeep > 0 && T_.flip[0] >= 0 && T_.pose[ti] != T_.pose[tj] && rng_.uni() < kKeep) {  // giữ chiều xoay của chỗ, chỉ đổi loại mảnh
      ni = T_.turn[T_.base[tj]][T_.pose[ti]];
      nj = T_.turn[T_.base[ti]][T_.pose[tj]];
      if (ni < 0 || nj < 0) return false;
    }
    const double da = T_.w[ni] - T_.w[ti], db = T_.w[nj] - T_.w[tj];
    if (std::max(A.w + da, B.w + db) > L_ + kGap + (press_ ? 1e3 : 0.01)) return false;  // hàng không đủ chỗ hở, khỏi chép
    ra = A;
    rb = B;
    ra.p[i].t = ni;
    rb.p[j].t = nj;
    absorb(ra, i, da);
    absorb(rb, j, db);
    if (a + 1 != b && b + 1 != a) {
      at = i;
      to = j;
    }
  } else if (u < kSwap + kIn) {  // tráo hai mảnh khác loại trong hàng
    const int j = static_cast<int>(rng_.below(A.n));
    if (A.p[i].t == A.p[j].t) return false;
    ra = A;
    std::swap(ra.p[i].t, ra.p[j].t);
    double more = loosen(ra, i);
    more += loosen(ra, j);
    if (more > 0) take(ra, i, more);
  } else if (u < kSwap + kIn + kGapMove) {  // chuyển chỗ hở: dời một mảnh, hoặc dời cả đoạn giữa hai chỗ hở
    ra = A;
    const int c = static_cast<int>(rng_.below(ra.n + 1));
    const int e = rng_.uni() < kSlide ? (rng_.uni() < 0.5 ? c - 1 : c + 1) : static_cast<int>(rng_.below(ra.n + 1));
    if (c == e || e < 0 || e > ra.n) return false;
    double d = c == ra.n ? tail(ra) : ra.p[c].g;
    const bool press = press_ && c > 0 && c < ra.n;  // hai mảnh liền nhau có thể lồng vào nhau theo x
    if (press && rng_.uni() < kSnug) {  // ép hai mảnh c - 1, c lại gần tới khi chạm nhau ở độ cao đang có
      const Piece& q = ra.p[c - 1];
      Piece p = ra.p[c];
      const double most = d + lap(q.t, p.t);
      double free = 0;
      while (free + kStep <= most) {
        p.x -= static_cast<float>(kStep);
        if (beside(q, p, p.y) != p.y) break;
        free += kStep;
      }
      d = free;
    } else {
      if (press) d += lap(ra.p[c - 1].t, ra.p[c].t);
      if (rng_.uni() < kPart) d *= rng_.uni();
    }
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
  for (double d = kTight > 0 ? 0.004 : 0.0; d > 0.0004; d *= 0.5)
    while (true) {
      Stack t = cur;
      const double L = L_;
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
  if (L_ < sh_.len.load()) {
    sh_.best = cur;
    sh_.len.store(L_);
  }
}

// Luyện kim song song: các bản sao ở nhiều nhiệt độ cùng tìm bản vừa khổ ở chiều dài `goal`; bản nào vừa thì rút goal.
void Annealer::temper(Deadline dl) {
  RowShared& S = sh_;
  const int K = kRungs;
  {
    std::lock_guard<std::mutex> lk(S.mr);
    if (S.reps.empty()) {
      std::lock_guard<std::mutex> lk2(S.m);
      S.goal = S.len.load() * (1 - kCut);
      S.reps.resize(static_cast<size_t>(K));
      for (int k = 0; k < K; ++k) {
        S.reps[k].s = S.best;
        S.reps[k].rung = k;
        S.who.push_back(k);
      }
    }
  }
  auto temp_of = [&](int k) { return kCold * std::pow(kWarm / kCold, static_cast<double>(k) / std::max(1, K - 1)); };
  while (left_s(dl) > 0) {
    Replica* r = nullptr;
    double goal = 0;
    {
      std::lock_guard<std::mutex> lk(S.mr);
      for (int t = 0; t < K && !r; ++t) {
        Replica& q = S.reps[S.turn++ % K];
        if (!q.busy) r = &q;
      }
      if (r) r->busy = true;
      goal = S.goal;
    }
    if (!r) {
      std::this_thread::yield();
      continue;
    }
    bool ok = true;
    if (r->len != goal) {
      ok = resize(r->s, goal);
      if (!ok) {
        {
          std::lock_guard<std::mutex> lk(S.m);
          r->s = S.best;
        }
        if (!resize(r->s, goal)) r->s = fill(goal);
      }
    } else {
      set_length(goal);
    }
    const double temp = temp_of(r->rung);
    bool fit = r->s.over <= kOver;
    for (int it = 0; it < kSlice && !fit; ++it)
      if (step(r->s, temp)) fit = r->s.over <= kOver;
    if (fit) {
      tighten(r->s);
      offer(r->s);
      good = r->s;
      good_len = L_;
    }
    std::lock_guard<std::mutex> lk(S.mr);
    r->len = L_;
    r->busy = false;
    if (fit) S.goal = std::min(S.goal, L_ * (1 - kCut));
    const int k = r->rung, n = k + (rng_.uni() < 0.5 ? 1 : -1);
    if (n < 0 || n >= K) continue;
    Replica& q = S.reps[S.who[n]];
    if (q.busy || q.len != r->len) continue;
    ++S.tried;
    if (std::log(rng_.uni() + 1e-300) < (1 / temp - 1 / temp_of(n)) * (r->s.cost - q.s.cost)) {
      ++S.swapped;
      std::swap(r->rung, q.rung);
      std::swap(S.who[k], S.who[n]);
    }
  }
}

void Annealer::run(Deadline end) {
  const double all = left_s(end);
  const Deadline dl = kTemper > 0 ? Deadline{end.t - std::chrono::duration_cast<std::chrono::steady_clock::duration>(std::chrono::duration<double>(all * kTemper))} : end;
  Stack cur = fill(std::max(sh_.widest + 1.0, sh_.total / (kL0 * W_)));
  const double span = left_s(dl);
  double hot = 1.0;
  int n_fill = 0, n_keep = 0, n_adopt = 0;
  double cut = kShrink;  // phần rút ngắn của lượt tới: hỏng thì nhắm gần hơn, được thì nới lại
  int fails = 0;
  while (left_s(dl) > 0) {
    // Một lượt luyện kim ở chiều dài L; đạt "vừa khổ" thì dừng sớm và rút ngắn.
    Stack best = cur;
    const double secs = std::max(0.15, kLevel * span), t_end = left_s(dl) - secs;
    double temp = kT0 * hot;
    bool fit = cur.over <= kOver, other = false;
    for (long long it = 0; !fit; ++it) {
      if ((it & 255) == 0) {
        const double left = left_s(dl);
        if (left <= std::max(0.0, t_end)) break;
        if (kCoop > 0 && sh_.len.load(std::memory_order_relaxed) <= L_ * (1 + 1e-9)) {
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
    if (!fit && !other) {
      cur = best;
      if (kDown >= 1 && good_len > 0) {
        hot = hot < 0.7 ? 1.0 : 0.5;
        continue;
      }
      ++fails;
      const double from = kCoop > 0 ? std::min(good_len > 0 ? good_len : 1e300, sh_.len.load()) : good_len;
      if (!good_len) {  // chưa có bản nào vừa khổ: nới dài ra
        resize(cur, L_ * 1.03);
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
      good_len = L_;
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
  if (kTemper > 0 && sh_.len.load() < 1e300) {
    temper(end);
    std::lock_guard<std::mutex> lk(sh_.m);
    good = sh_.best;
    good_len = sh_.len.load();
    if (std::getenv("SASTAT")) std::fprintf(stderr, "PT: swaps %lld / %lld\n", sh_.swapped, sh_.tried);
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
      out.items.push_back({t, {ro.flip ? S.T.axis[p.t] * 0.5 * kPi : inst.types[t].fit_angles[0], p.x - S.T.centre(p.t), p.y + kMargin}});
    }
  return out;
}
