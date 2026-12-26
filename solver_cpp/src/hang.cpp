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

#include "bang_cao.hpp"
#include "chen.hpp"
#include "lan.hpp"

namespace {

constexpr int kSamples = 48;    // số cột đo độ cao trên cùng
constexpr double kMargin = 0.002;  // chừa ở hai mép khổ vì tọa độ ở đây là float, không thì bản vẽ thò ra ngoài

double env(const char* n, double d) { return std::getenv(n) ? std::atof(std::getenv(n)) : d; }
const double kSwap = env("SA_SWAP", 0.60), kMove = env("SA_MOVE", 0.02), kGapMove = env("SA_SLACK", 0.27), kIn = env("SA_IN", 0.09);
const double kT0 = env("SA_T0", 8.0), kT1 = env("SA_T1", 0.25), kHot = env("SA_HOT", 0.4), kShrink = env("SA_SHRINK", 0.005);
const double kLevel = env("SA_LEVEL", 0.12), kOver = env("SA_OVER", 0.0), kL0 = env("SA_L0", 0.70), kCoop = env("SA_COOP", 1), kTight = env("SA_TIGHT", 1);
const double kEarly = env("SA_EARLY", 1.0), kEarly0 = env("SA_EARLY0", 1.0);
const double kSegment = env("SA_SEG", 0.1);
const double kFlip = env("SA_FLIP", 0.20);
const double kSync = env("SA_SYNC", 0.0);  // các luồng ủ riêng tới chừng này phần thời gian rồi mới theo bản tốt nhất
const double kSlide = env("SA_SLIDE", 0.5), kPart = env("SA_PART", 0.5);
const double kQuarter = env("SA_QUARTER", 0.4), kQuarterArea = env("SA_QAREA", 0.3), kQuarterLong = env("SA_QLONG", 1.6), kQuarterMost = env("SA_QMOST", 2.0);
const double kDown = env("SA_DOWN", 0.5), kCutMin = env("SA_CUTMIN", 0.0008), kHotFail = env("SA_HOTF", 0.15);
const double kHigh = env("SA_HIGH", 6.0), kMax = env("SA_MAX", 0.3);

double left_s(const Deadline& dl) {
  if (dl.stop && dl.stop->load(std::memory_order_relaxed)) return 0;
  return std::chrono::duration<double>(dl.t - std::chrono::steady_clock::now()).count();
}
Deadline after(double s) {
  return {std::chrono::steady_clock::now() + std::chrono::duration_cast<std::chrono::steady_clock::duration>(std::chrono::duration<double>(s))};
}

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
  // Đổi theo khối 32 byte: nhanh hơn đổi từng số của từng mảnh.
  static_assert(sizeof(a.p) % 32 == 0 && std::is_trivially_copyable<Piece>::value);
  char *x = reinterpret_cast<char*>(a.p), *y = reinterpret_cast<char*>(b.p);
  for (size_t k = 0, e = static_cast<size_t>(n) * sizeof(Piece); k < e; k += 32) {
    char u[32], v[32];
    std::memcpy(u, x + k, 32);
    std::memcpy(v, y + k, 32);
    std::memcpy(x + k, v, 32);
    std::memcpy(y + k, u, 32);
  }
}

struct Stack {
  std::vector<Row> rows;
  double cost = 1e18, over = 1e18;
  float low = 0;  // chỗ thấp nhất của đường chân trời: hàng nào không cao hơn mức này thì khuất hẳn
};

}  // namespace

struct RowTables {  // hình các mảnh, lấy một lần cho mọi lượt luyện kim của một đơn
  std::once_flag once;
  Table T;
  std::vector<int> pool, rest;  // khuôn của từng mảnh vào luyện kim; loại của từng mảnh để lại
  double total = 0, widest = 0;
  double goal = 0;              // xem RowOpts::goal, tính riêng cho các mảnh vào luyện kim
  std::atomic<int> next{0}, done{0};
  std::atomic<bool> late{false};  // lấy hình quá lâu (nhiều loại mảnh nhiều đỉnh)
  std::atomic<bool> first{true};  // luồng đầu tiên dựng theo làn
  std::once_flag lane_once;
  LaneInput lane_in;
  std::shared_ptr<const LanePlan> plan[kLaneStyles];  // quy hoạch làn theo từng kiểu
  std::atomic<bool> planning[kLaneStyles]{}, planned[kLaneStyles]{};  // đã có luồng lập / đã lập xong
};

struct RowShared {
  std::shared_ptr<RowTables> tables = std::make_shared<RowTables>();
  std::mutex m;
  std::atomic<double> len{1e300};
  Stack best;
  std::shared_ptr<const LaneState> parent, state;  // bản làn để sửa tiếp; bản làn vừa dựng
  double lane_len = 0;                             // chiều dài của `state`
};

std::shared_ptr<RowShared> share_rows(const RowShared* like, const RowShared* parent) {
  auto s = std::make_shared<RowShared>();
  if (like) s->tables = like->tables;
  if (parent) s->parent = parent->state;
  return s;
}

std::shared_ptr<RowShared> copy_rows(RowShared& x) {
  auto s = std::make_shared<RowShared>();
  s->tables = x.tables;
  std::lock_guard<std::mutex> lk(x.m);
  s->best = x.best;
  s->len = x.len.load();
  return s;
}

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
void prepare(const Instance& inst, const std::vector<int>& types, const RowOpts& ro, RowTables& S) {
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
  auto slim = [&](int t) {
    const PieceType& p = inst.types[t];
    if (p.circle) return false;
    if (side(t) >= ro.slim * longest) return true;
    if (!ro.lanes) return false;
    const Box& b = p.axis[static_cast<int>(std::lround(p.fit_angles[0] * 2.0 / kPi)) & 3].box;
    const double w = b.x1 - b.x0, h = b.y1 - b.y0;
    return std::max(w, h) >= ro.lane_slim * std::min(w, h) || p.area < 0.45 * w * h;  // nẹp dài, đáp cong
  };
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
    if (!ro.all && (p.circle || (p.area < least - 1e-9 && !slim(t)) || b.y1 - b.y0 > ro.tall * (b.x1 - b.x0))) {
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
    if (p.circle) {
      T.flip[i] = i;
      continue;
    }
    T.flip[i] = more(i, 2);
    T.flip[T.flip[i]] = i;
    const Box& b = p.axis[T.axis[i]].box;
    const double w = b.x1 - b.x0, h = b.y1 - b.y0;
    if (p.rots != 0 || !may(p, (T.axis[i] + 1) & 3)) continue;
    if (!ro.lanes && !ro.all && (w > kQuarterMost * h || (p.area > kQuarterArea * amax && w > kQuarterLong * h))) continue;
    const int q = more(i, 1), r = more(i, 3);
    T.quarter[i] = q;
    T.quarter[q] = i;
    T.quarter[T.flip[i]] = r;
    T.quarter[r] = T.flip[i];
    T.flip[q] = r;
    T.flip[r] = q;
  }
  if (ro.goal > 0) {  // chèn mảnh nhỏ làm bản vẽ dài thêm nhiều nhất 1,38 lần diện tích của chúng chia khổ vải (62 đề, 122 lượt)
    double small = 0;
    for (int t : S.rest) small += inst.types[t].area;
    S.goal = ro.goal - 1.4 * small / inst.W;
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
  T.find_halves(inst);
  for (int a = 0; a < T.n; ++a)
    for (int b = 0; b < T.n; ++b) {
      if (const size_t other = T.twin(a, b); other < at.size()) {
        at.push_back(at[other]);
        continue;
      }
      at.push_back(cells + T.reach(a, b));
      cells += 2 * T.reach(a, b) + 1;
    }
  T.flat.resize(cells);
  for (size_t k : at) T.mid.push_back(T.flat.data() + k);
}

class Annealer {
 public:
  Annealer(const Instance& inst, const RowOpts& ro, uint64_t seed, RowShared& sh)
      : up_(ro.upright), W_(inst.W - 2 * kMargin), look_(ro.look), rng_(seed), sh_(sh), H_(*sh.tables), T_(H_.T) {
    if (!up_) return;
    set_row(W_);
  }

  long long evals = 0;
  Stack good;
  double good_len = 0;

  void run(Deadline dl);
  void adopt(const std::vector<LanePiece>& pieces);

 private:
  const bool up_;      // hàng chạy theo khổ vải: bề dài hàng cố định, chiều dài bản vẽ là chiều cao của chồng hàng
  double W_;           // chồng hàng được cao tới đây
  double size_ = 0;    // chiều dài bản vẽ đang nhắm tới
  const int look_;
  Rng rng_;
  RowShared& sh_;
  const RowTables& H_;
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
    const bool still = old && !moved;  // hàng đứng yên: chỉ xét các mảnh nằm trong khoảng ô bị ảnh hưởng
    const int lo_cell = !still ? 0 : near[0] ? __builtin_ctzll(near[0]) : 64 + __builtin_ctzll(near[1]);
    const int hi_cell = !still ? 127 : near[1] ? 127 - __builtin_clzll(near[1]) : 63 - __builtin_clzll(near[0]);
    std::memset(from_.data(), 0, sizeof(int) * static_cast<size_t>(r));  // mảnh đầu tiên của mỗi hàng dưới còn có thể giao với mảnh đang xét
    for (int k = 0; k < row.n; ++k) {
      Piece& p = row.p[k];
      if (p.c1 < lo_cell) continue;
      if (p.c0 > hi_cell) break;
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
          y = std::max(y, s.y + T_.height(static_cast<size_t>(s.t) * T_.n + p.t, p.x - s.x));
        }
      }
      if (kept && y == p.y) continue;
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
  double sum = 0, high = 0;
  for (float s : sky) {
    const double v = s / W_, v2 = v * v, v4 = v2 * v2;
    sum += v4 * v4;
    high += std::max(0.0, s - W_);
  }
  S.low = low;
  S.over = over;
  const double mean = W_ * std::sqrt(std::sqrt(std::sqrt(sum / kSamples)));  // trung bình bậc 8: chỗ cao nặng hơn chỗ thấp
  S.cost = mean + kHigh * high / kSamples + kMax * std::max(0.0, over);
  return true;
}

// Khởi đầu: xếp lần lượt theo loại vào các hàng đủ chỗ.
Stack Annealer::fill(double len) {
  set_length(len);
  Stack S;
  std::vector<int> order = H_.pool;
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
  const double cost = cur.cost, over = cur.over;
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

// Nhận bản dựng theo làn làm bản xuất phát chung: mảnh nào tựa lên mảnh nào thì ở hàng cao hơn, mỗi hàng gồm các mảnh không che nhau.
void Annealer::adopt(const std::vector<LanePiece>& pieces) {
  std::vector<std::vector<int>> rows;
  std::vector<int> level(pieces.size(), 0);
  for (size_t k = 0; k < pieces.size(); ++k) {
    for (size_t j = 0; j < k; ++j)
      if (level[j] >= level[k] && std::fabs(pieces[k].x - pieces[j].x) < 0.5f * (T_.w[pieces[k].shape] + T_.w[pieces[j].shape]) - 1e-3f) level[k] = level[j] + 1;
    if (level[k] >= static_cast<int>(rows.size())) rows.resize(static_cast<size_t>(level[k]) + 1);
    rows[level[k]].push_back(static_cast<int>(k));
  }
  set_length(size_);
  Stack S;
  for (std::vector<int>& ids : rows) {
    std::sort(ids.begin(), ids.end(), [&](int a, int b) { return pieces[a].x < pieces[b].x; });
    for (size_t from = 0; from < ids.size(); from += kMaxRow - 1) {
      S.rows.emplace_back();
      Row& r = S.rows.back();
      double end = 0;
      for (size_t k = from; k < std::min(ids.size(), from + kMaxRow - 1); ++k) {
        const LanePiece& o = pieces[ids[k]];
        Piece& p = r.p[r.n++];
        const double w = T_.w[o.shape], left = std::max(end, o.x - 0.5 * w);
        p.t = o.shape;
        p.g = static_cast<float>(left - end);
        r.w += w;
        r.s += p.g;
        end = left + w;
      }
      lay_x(r);
    }
  }
  drop(S, -1, -1, nullptr, nullptr);
  float top = 0;
  for (const Row& r : S.rows) top = std::max(top, r.top);
  if (std::getenv("SASTAT")) std::fprintf(stderr, "nhận bản theo làn: %zu mảnh, %zu hàng, dài %.1f\n", pieces.size(), S.rows.size(), top);
  resize(S, top + 0.01);
  offer(S);
}

void Annealer::run(Deadline dl) {
  Stack cur;
  if (sh_.len.load() < 1e300) {  // đi tiếp từ bản tốt nhất của lần luyện trước
    std::lock_guard<std::mutex> lk(sh_.m);
    cur = sh_.best;
    set_length(sh_.len.load());
  } else {
    cur = fill(up_ ? H_.total / (kL0 * L_) : std::max(H_.widest + 1.0, H_.total / (kL0 * W_)));
  }
  const double span = left_s(dl);
  auto coop = [&] { return kCoop > 0 && (kSync <= 0 || left_s(dl) < span * (1 - kSync)); };
  double hot = 1.0;
  int n_fill = 0, n_keep = 0, n_adopt = 0;
  double cut = kShrink;  // phần rút ngắn của lượt tới: hỏng thì nhắm gần hơn, được thì nới lại
  int fails = 0;
  while (left_s(dl) > 0 && !(good_len > 0 && sh_.len.load() <= H_.goal)) {
    // Một lượt luyện kim ở chiều dài L; đạt "vừa khổ" thì dừng sớm và rút ngắn.
    Stack best = cur;
    const double secs = std::max(0.15, kLevel * span), t_end = left_s(dl) - secs;
    double temp = kT0 * hot;
    bool fit = cur.over <= kOver, other = false;
    for (long long it = 0; !fit; ++it) {
      if ((it & 255) == 0) {
        const double left = left_s(dl);
        if (left <= std::max(0.0, t_end)) break;
        if (coop() && sh_.len.load(std::memory_order_relaxed) <= size_ * (1 + 1e-9)) {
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
      const double from = coop() ? std::min(good_len > 0 ? good_len : 1e300, sh_.len.load()) : good_len;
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
    if (coop() && sh_.len.load() < (good_len > 0 ? good_len : 1e300)) {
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

namespace {

LaneInput lane_input(const Instance& inst, const RowTables& S) {
  LaneInput in;
  in.n = S.T.n;
  in.mid = S.T.mid.data();
  in.cell = kStep;
  in.width = inst.W - 2 * kMargin + kGap;
  in.flip = S.T.flip;
  in.w = S.T.w;
  in.y0 = S.T.y0;
  in.y1 = S.T.y1;
  std::vector<int> id(inst.types.size(), -1);
  for (int i = 0; i < S.T.n; ++i) {
    int& k = id[S.T.type[i]];
    if (k < 0) {
      k = static_cast<int>(in.need.size());
      in.need.push_back(0);
    }
    in.kind.push_back(k);
  }
  for (int i : S.pool) ++in.need[in.kind[i]];
  in.goal = S.goal;
  return in;
}

// Lấy hình các mảnh (một lần cho mọi luồng dùng chung S); false: quá ít mảnh lớn hoặc lấy lâu quá.
bool ready(const Instance& inst, const std::vector<int>& types, Deadline dl, const RowOpts& ro, RowTables& S) {
  const double t0 = left_s(dl);
  std::call_once(S.once, [&] { prepare(inst, types, ro, S); });
  if (S.pool.size() < 4) return false;
  for (int a; (a = S.next.fetch_add(1)) < S.T.n; ++S.done) {
    if (t0 - left_s(dl) > ro.max_table) S.late = true;
    if (!S.late) S.T.build(inst, a);
  }
  while (S.done.load() < S.T.n) std::this_thread::yield();
  if (S.late && std::getenv("SASTAT")) std::fprintf(stderr, "lấy hình quá %.2f s, bỏ cách xếp theo hàng\n", ro.max_table);
  return !S.late;
}

// Không kiểu nào thắng ở mọi đề nên cho cùng dự thi. Làn so le khít hơn làn thẳng 2 tới 5% với ống quần eo hẹp (lệch 0,27 tới 0,32 lần bề dài là
// khít nhất), đổi lại hai đầu răng cưa phí nhiều vải hơn.
constexpr LaneStyle kLaneStyle[kLaneStyles] = {{false, 0, 0}, {true, 0, 0}, {true, 3000, 0}, {true, 6000, 0.34}, {true, 3000, 0.34}};

void make_plan(const Instance& inst, RowTables& S, int style, Deadline dl) {
  std::call_once(S.lane_once, [&] {
    S.lane_in = lane_input(inst, S);
    S.plan[0] = plan_lanes(S.lane_in, kLaneStyle[0], dl);
    S.planning[0] = S.planned[0] = true;
  });
  if (S.planning[style].exchange(true)) return;
  S.plan[style] = plan_lanes(S.lane_in, kLaneStyle[style], dl);
  S.planned[style] = S.plan[style] != nullptr;
}

// Khuôn i có tâm ngang x, gốc ở độ cao y trong chồng hàng thì nằm ở đâu trên vải.
Item item_of(const Instance& inst, const RowOpts& ro, const Table& T, int i, double x, double y) {
  const int t = T.type[i];
  x -= T.centre(i);
  if (ro.upright) return {t, {((T.axis[i] + 3) & 3) * 0.5 * kPi, y, inst.W - kMargin - x}};
  return {t, {ro.flip ? T.axis[i] * 0.5 * kPi : inst.types[t].fit_angles[0], x, y + kMargin}};
}

}  // namespace

void plan_rows(const Instance& inst, const std::vector<int>& types, const RowOpts& ro, int style, Deadline dl, RowShared* sh) {
  if (ready(inst, types, dl, ro, *sh->tables)) make_plan(inst, *sh->tables, style, dl);
}
bool has_plan(const RowShared& sh, int style) { return sh.tables->planned[style]; }
double lane_length(const RowShared& sh) { return sh.lane_len; }

RowStack fill_rows(const Instance& inst, const std::vector<int>& types, const std::vector<Item>& items, const std::vector<int>& small, uint64_t seed,
                   Deadline dl, double max_table, RowShared* sh) {
  RowStack out;
  RowOpts ro;
  ro.flip = ro.upright = ro.all = true;
  ro.max_table = max_table;
  if (!ready(inst, types, dl, ro, *sh->tables)) return out;
  const Table& T = sh->tables->T;
  std::vector<int> put;
  for (int t : small) {
    int i = 0;
    while (i < T.n && T.type[i] != t) ++i;
    put.push_back(i);
  }
  std::vector<DropPiece> big;
  for (const Item& it : items) {  // ngược với item_of
    const double turn = it.pose.th * 2 / kPi;
    const int axis = (static_cast<int>(std::lround(turn)) + 1) & 3;
    int i = 0;
    while (i < T.n && (T.type[i] != it.type || (T.axis[i] != axis && !inst.types[it.type].circle))) ++i;
    if (i == T.n || std::fabs(turn - std::lround(turn)) > 1e-9) return out;
    big.push_back({i, static_cast<float>(inst.W - kMargin - it.pose.y + T.centre(i)), static_cast<float>(it.pose.x)});
  }
  double len = 0;
  for (const DropPiece& p : drop_small(T, inst.W - 2 * kMargin, big, put, seed, dl, &len, &out.evals)) out.items.push_back(item_of(inst, ro, T, p.shape, p.x, p.y));
  out.len = len + 0.01;
  return out;
}

RowStack stack_rows(const Instance& inst, const std::vector<int>& types, uint64_t seed, Deadline dl, const RowOpts& ro, RowShared* sh) {
  RowShared own;
  if (!sh) sh = &own;
  RowTables& S = *sh->tables;
  RowStack out;
  const double t0 = left_s(dl);
  if (!ready(inst, types, dl, ro, S)) return {};
  out.rest = S.rest;
  out.goal = S.goal;
  out.table_s = t0 - left_s(dl);
  Annealer A(inst, ro, seed, *sh);
  if (ro.lanes && ro.upright && sh->len.load() >= 1e300) {
    const double t1 = left_s(dl);
    Deadline end = after(ro.lane_part * t1);
    end.stop = dl.stop;
    const Deadline plan_end = ro.plan_s > 0 ? after(ro.plan_s) : after(0.4 * ro.lane_part * t1);
    if (!sh->parent) make_plan(inst, S, ro.lane_style, plan_end);
    const LaneLayout B = build_lanes(S.lane_in, S.plan[S.planned[ro.lane_style] ? ro.lane_style : 0], seed ^ 0x9e3779b97f4a7c15ULL, S.first.exchange(false) ? 0.0 : ro.lane_noise, end, sh->parent.get());
    sh->state = B.state;
    sh->lane_len = B.items.empty() ? 0 : B.len;
    if (!B.items.empty()) A.adopt(B.items);
    if (std::getenv("SASTAT"))
      std::fprintf(stderr, "làn: %zu mảnh, LP %.1f, dựng được %.1f (%lld lần thử, %.2f s)\n", B.items.size(), B.bound, B.len, B.tries, t1 - left_s(dl));
  }
  A.run(dl);
  out.evals = A.evals;
  if (A.good.rows.empty()) return out;
  out.len = A.good_len;
  for (const Row& r : A.good.rows)
    for (int k = 0; k < r.n; ++k) out.items.push_back(item_of(inst, ro, S.T, r.p[k].t, r.p[k].x, r.p[k].y));
  return out;
}
