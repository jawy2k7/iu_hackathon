// Một bản vẽ cho đơn hàng nhiều cỡ (số bộ mỗi cỡ cho sẵn), chiều dài ngắn nhất.
//
// Chế độ hướng ("huong"):
//   mot_chieu : mọi mảnh giữ nguyên hướng đầu vào (0 độ)
//   moi_bo    : mọi mảnh của một bộ cùng 0 độ hoặc cùng 180 độ
//   manh_180  : từng mảnh tự chọn 0 hoặc 180 độ
//   tu_do     : góc bất kỳ (khởi đầu theo cạnh hộp bao nhỏ nhất, xoay nhẹ khi nén)
//
// Với moi_bo, mỗi mảnh thành hai loại (xuôi, và ngược = tọa độ đổi dấu) rồi cấm xoay. Hai bộ cùng cỡ,
// cùng chiều đổi mảnh cho nhau được, nên chỉ cần đủ SỐ LƯỢNG từng loại; xếp xong mới chia mảnh về bộ.
//
// Cách tìm: (1) xếp khối tuần hoàn gồm một phần đơn hàng, nhiều cách chia trên các luồng;
// (2) lặp khối thành bản vẽ đủ đơn, rồi mọi luồng cùng ép ngắn cả bản vẽ.
#include "so_do.hpp"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <limits>
#include <map>
#include <mutex>
#include <numeric>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

#include "ep_tam.hpp"
#include "hang.hpp"
#include "json.hpp"
#include "learned.hpp"
#include "nen_lp.hpp"
#include "nen_xoay.hpp"
#include "output.hpp"
#include "pairs.hpp"
#include "search.hpp"
#include "shape.hpp"
#include "tiling.hpp"
#include "win_qos.hpp"

namespace {

using Clock = std::chrono::steady_clock;

enum class Dir { MotChieu, MoiBo, Manh180, TuDo };

struct TypeInfo {
  int size = 0;       // chỉ số cỡ
  int per_set = 0;    // số mảnh loại này trong một bộ
  bool down = false;  // loại "ngược" (đã đổi dấu tọa độ, tức xoay 180 độ)
};

struct Order {
  Dir dir = Dir::MoiBo;
  double max_L = 0;                // 0: không giới hạn
  std::vector<std::string> names;  // tên cỡ
  std::vector<int> sets;           // số bộ mỗi cỡ
  std::vector<double> set_area;    // diện tích một bộ mỗi cỡ
  std::vector<TypeInfo> info;      // song song với inst.types
  Instance inst;
};

double num(const JVal* v, const std::string& what) {
  if (!v || v->kind != JVal::Num || !std::isfinite(v->num)) throw std::runtime_error("thiếu hoặc sai số: " + what);
  return v->num;
}

PieceType read_piece(const JVal& pv) {
  PieceType t;
  const JVal* id = pv.get("id");
  if (!id || id->kind != JVal::Str) throw std::runtime_error("mảnh thiếu id");
  t.id = id->str;
  const double q = num(pv.get("quantity"), "quantity của " + t.id);
  if (q < 1 || q > 1e4 || q != std::floor(q)) throw std::runtime_error("quantity sai: " + t.id);
  t.qty = static_cast<int>(q);
  if (const JVal* r = pv.get("radius")) {
    t.circle = true;
    t.radius = num(r, "radius của " + t.id);
    if (t.radius <= 0) throw std::runtime_error("radius sai: " + t.id);
    return t;
  }
  const JVal* vs = pv.get("vertices");
  if (!vs || vs->kind != JVal::Arr || vs->arr.size() < 3) throw std::runtime_error("vertices sai: " + t.id);
  for (const JVal& v : vs->arr) {
    if (v.kind != JVal::Arr || v.arr.size() < 2) throw std::runtime_error("đỉnh sai: " + t.id);
    t.orig.push_back({num(&v.arr[0], "x"), num(&v.arr[1], "y")});
  }
  return t;
}

Order load_order(const std::string& path) {
  std::ifstream f(path, std::ios::binary);
  if (!f) throw std::runtime_error("không đọc được " + path);
  std::stringstream ss;
  ss << f.rdbuf();
  const std::string text = ss.str();
  const JVal root = JsonParser(text).parse();
  Order o;
  o.inst.W = num(root.get("W"), "W");
  if (o.inst.W <= 0) throw std::runtime_error("W phải dương");
  if (root.get("max_L")) o.max_L = num(root.get("max_L"), "max_L");
  const JVal* h = root.get("huong");
  const std::string dir = h && h->kind == JVal::Str ? h->str : "moi_bo";
  if (dir == "mot_chieu") o.dir = Dir::MotChieu;
  else if (dir == "moi_bo") o.dir = Dir::MoiBo;
  else if (dir == "manh_180") o.dir = Dir::Manh180;
  else if (dir == "tu_do") o.dir = Dir::TuDo;
  else throw std::runtime_error("huong không hợp lệ: " + dir);
  const JVal* sizes = root.get("sizes");
  if (!sizes || sizes->kind != JVal::Arr || sizes->arr.empty()) throw std::runtime_error("thiếu sizes");
  for (const JVal& sv : sizes->arr) {
    const JVal* nm = sv.get("size");
    const double n = num(sv.get("sets"), "sets");
    if (!nm || nm->kind != JVal::Str) throw std::runtime_error("cỡ thiếu tên");
    if (n < 0 || n > 1e4 || n != std::floor(n)) throw std::runtime_error("số bộ sai ở cỡ " + nm->str);
    if (n == 0) continue;
    const JVal* ps = sv.get("pieces");
    if (!ps || ps->kind != JVal::Arr || ps->arr.empty()) throw std::runtime_error("cỡ " + nm->str + " thiếu pieces");
    const int z = static_cast<int>(o.names.size());
    o.names.push_back(nm->str);
    o.sets.push_back(static_cast<int>(n));
    for (const JVal& pv : ps->arr) {
      PieceType t = read_piece(pv);
      t.rots = o.dir == Dir::TuDo ? 0 : (o.dir == Dir::Manh180 ? 2 : 1);
      const int q = t.qty;
      if (o.dir == Dir::MoiBo && !t.circle) {
        PieceType d = t;
        for (Vec& v : d.orig) v = {-v.x, -v.y};
        o.inst.types.push_back(t);
        o.info.push_back({z, q, false});
        o.inst.types.push_back(d);
        o.info.push_back({z, q, true});
      } else {
        o.inst.types.push_back(t);
        o.info.push_back({z, q, false});
      }
    }
  }
  if (o.names.empty()) throw std::runtime_error("đơn hàng rỗng");
  return o;
}

// Số mảnh từng loại khi khối có n[z] bộ cỡ z; bộ lẻ chia xen kẽ xuôi/ngược giữa các cỡ. `flip` đảo lượt đầu.
std::vector<int> counts_of(const Order& o, const std::vector<int>& n, bool flip = false) {
  std::vector<int> up(n.size());
  bool extra_up = !flip;
  for (size_t z = 0; z < n.size(); ++z) {
    up[z] = n[z] / 2;
    if (n[z] % 2) {
      up[z] += extra_up ? 1 : 0;
      extra_up = !extra_up;
    }
  }
  std::vector<int> c(o.info.size());
  for (size_t t = 0; t < c.size(); ++t) {
    const TypeInfo& i = o.info[t];
    const bool split = o.dir == Dir::MoiBo && !o.inst.types[t].circle;
    const int s = !split ? n[i.size] : (i.down ? n[i.size] - up[i.size] : up[i.size]);
    c[t] = s * i.per_set;
  }
  return c;
}

double area_of(const Order& o, const std::vector<int>& n) {
  double a = 0;
  for (size_t z = 0; z < n.size(); ++z) a += n[z] * o.set_area[z];
  return a;
}

struct Plan {              // bản vẽ = `copies` lần khối + phần dư
  int copies = 1;
  std::vector<int> block;  // số bộ mỗi cỡ trong khối
  std::vector<int> rest;   // số bộ mỗi cỡ còn thiếu
  double score = 0;
};

// Các cách chia đơn: ưu tiên khối dài gần target mm và phần dư nhỏ. Luôn có cách "không lặp" (copies = 1).
std::vector<Plan> make_plans(const Order& o, double target) {
  const int max_n = *std::max_element(o.sets.begin(), o.sets.end());
  const double total = area_of(o, o.sets);
  std::vector<Plan> out;
  for (int m = 2; m <= max_n; ++m) {
    Plan p;
    p.copies = m;
    for (int n : o.sets) {
      p.block.push_back(n / m);
      p.rest.push_back(n % m);
    }
    const double b = area_of(o, p.block), r = area_of(o, p.rest) / total;
    if (b <= 0 || r > 0.35) continue;
    p.score = std::fabs(std::log(b / (0.8 * o.inst.W) / target)) + 3.0 * r;
    out.push_back(p);
  }
  std::stable_sort(out.begin(), out.end(), [](const Plan& a, const Plan& b) { return a.score < b.score; });
  return out;
}

Deadline after(double s) {
  return {Clock::now() + std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(std::max(0.0, s)))};
}
double left_s(const Deadline& d) {
  return d.stop && d.stop->load(std::memory_order_relaxed) ? 0.0 : std::chrono::duration<double>(d.t - Clock::now()).count();
}
Deadline within(const Deadline& d, double s) {  // hạn ngắn hơn nằm trong hạn d
  Deadline r = after(s);
  r.stop = d.stop;
  return r;
}

std::vector<int> singles(const std::vector<int>& cnt) {
  std::vector<int> pool;
  for (size_t t = 0; t < cnt.size(); ++t) pool.insert(pool.end(), cnt[t], static_cast<int>(t));
  return pool;
}

// Pool có mảnh ghép cho số lượng cnt (pair_pool đọc qty của từng loại).
std::vector<int> paired(const Pairing& pr, const std::vector<int>& cnt, uint64_t variant) {
  Pairing q;
  q.n_orig = pr.n_orig;
  q.parts = pr.parts;
  q.gain = pr.gain;
  q.has_spoon = pr.has_spoon;
  q.inst.types.resize(static_cast<size_t>(pr.n_orig));
  for (int t = 0; t < pr.n_orig; ++t) q.inst.types[t].qty = cnt[t];
  return pair_pool(q, 1, variant);
}

// Các mảnh đưa vào luyện kim hàng (loại của pr.inst). Mảnh cong, nẹp dài nhỏ thì gộp thành chồng lồng khít cao cỡ một mảnh lớn: chèn sau thì chúng
// dồn hết xuống đuôi, chỗ đó phủ kém. Rỗng nếu đơn không có mảnh nào gộp được.
std::vector<int> row_pool(const Instance& inst, Pairing& pr, const std::vector<int>& cnt, double big, const PrepParams& pp) {
  double amax = 0, area = 0, high = 0;
  for (size_t t = 0; t < cnt.size(); ++t)
    if (cnt[t] > 0) amax = std::max(amax, inst.types[t].area);
  for (size_t t = 0; t < cnt.size(); ++t) {
    const PieceType& p = inst.types[t];
    if (!cnt[t] || p.circle || p.area < big * amax) continue;
    const Box& b = p.axis[0].box;
    area += cnt[t] * p.area;
    high += cnt[t] * p.area * std::min(b.x1 - b.x0, b.y1 - b.y0);
  }
  std::vector<int> left = cnt, out;
  if (area > 0) out = add_row_stacks(inst, pr, left, big * amax, high / area, pp);
  if (out.empty()) return {};
  for (size_t t = 0; t < left.size(); ++t) out.insert(out.end(), left[t], static_cast<int>(t));
  return out;
}

double extent(const Instance& inst, const std::vector<Item>& items, double* x0 = nullptr) {
  double lo = std::numeric_limits<double>::infinity(), hi = -lo;
  Placed g;
  for (const Item& it : items) {
    transform_shape(inst.types[it.type], it.pose, g);
    lo = std::min(lo, g.box.x0);
    hi = std::max(hi, g.box.x1);
  }
  if (x0) *x0 = lo;
  return hi - lo;
}

// Xếp thẳng (giữa hai mép) số mảnh cnt; dùng mảnh ghép 3/4 thời gian đầu nếu có.
std::vector<Item> pack_straight(const Instance& inst, const Pairing* pr, const SearchParams& P, uint64_t seed,
                                const std::vector<int>& cnt, Deadline dl, uint64_t variant, double* len) {
  Layout L(inst, inst.L);
  if (pr && !pr->parts.empty()) {
    SearchParams Pg = P;
    Pg.nen = 0;
    Searcher S(pr->inst, Pg, seed, within(dl, 0.75 * left_s(dl)));
    Layout LP(pr->inst, inst.L);
    S.minimize_pool(LP, paired(*pr, cnt, variant));
    L.rebuild(expand_pairs(*pr, LP.items), LP.strip);
    Searcher S2(inst, P, seed + 7919, dl);
    S2.continue_strip(L);
  } else {
    Searcher S(inst, P, seed, dl);
    S.minimize_pool(L, singles(cnt));
  }
  *len = L.max_x() + kEdge;
  return L.items;
}

// Các luồng cùng một nhóm xếp hàng: chung bản chèn mảnh nhỏ tốt nhất, rồi chung bản ép tốt nhất (còn mảnh ghép, đã tách).
struct RowTeam {
  FillShared fill;
  TileShared grouped, single;
};

// Đặt các mảnh `rest` vào chỗ trống của bản mảnh lớn L (đã hết chồng, xếp trên đơn có mảnh ghép nếu with_stacks) rồi ép ngắn tới hết giờ.
// Trả bản đủ mảnh lẻ, rỗng nếu không gỡ hết chồng. S: bộ tìm kiếm trên L.inst.
std::vector<Item> fill_rest(const Instance& inst, const Pairing* pr, bool with_stacks, Searcher& S, const SearchParams& P, uint64_t seed, Layout& L,
                            const std::vector<int>& rest, Deadline dl, bool flip, double* len, RowTeam* team = nullptr) {
  const double fill = (flip ? 0.84 : 0.80) + 0.001 * static_cast<double>(seed % 13);  // mỗi luồng thử độ phủ hơi khác nhau
  if (pr && (with_stacks || pr->has_spoon)) {  // mảnh cong (đáp túi, moi quần...) chèn theo từng chồng lồng khít, rồi tách ra ép tiếp
    std::vector<int> left(static_cast<size_t>(pr->n_orig), 0), pool;
    for (int t : rest)
      if (t < pr->n_orig) ++left[t];
      else pool.push_back(t);
    for (int t : paired(*pr, left, 0)) pool.push_back(t);
    SearchParams Pg = P;
    Pg.nen = 0;
    static const double kGroup = std::getenv("GLS_FG") ? std::atof(std::getenv("GLS_FG")) : 0.45;  // THU NGHIEM
    Searcher G(pr->inst, Pg, seed + 13, within(dl, kGroup * left_s(dl)));
    Layout LP(pr->inst, L.strip);
    LP.rebuild(L.items, L.strip);
    G.complete_strip(LP, pool, fill, team ? &team->fill : nullptr, team ? &team->grouped : nullptr);
    Layout D(inst, LP.strip);
    D.rebuild(expand_pairs(*pr, LP.items), LP.strip);
    Searcher E(inst, P, seed + 17, dl);
    if (E.separate(D)) E.continue_strip(D, team ? &team->single : nullptr);
    if (D.n_pairs() > 0) return {};
    *len = D.max_x() + kEdge;
    return D.items;
  }
  S.complete_strip(L, rest, fill, team ? &team->fill : nullptr, team ? &team->single : nullptr);
  if (L.n_pairs() > 0) return {};
  *len = L.max_x() + kEdge;
  return L.items;
}

// Xếp thẳng số mảnh cnt theo hàng: mảnh lớn xếp hàng bằng luyện kim (hang.hpp), rồi đặt mảnh nhỏ vào chỗ trống và
// ép ngắn. Rỗng nếu đơn không có mảnh nằm ngang.
std::vector<Item> pack_rows(const Instance& inst, const Pairing* pr, const SearchParams& P0, uint64_t seed, const std::vector<int>& cnt,
                            Deadline dl, double part, const RowOpts& ro, RowShared* sh, double* len, RowTeam* team = nullptr, const std::vector<int>* with_stacks = nullptr) {
  const Instance& J = with_stacks ? pr->inst : inst;  // chồng mảnh cong cũng vào hàng thì xếp trên đơn có mảnh ghép
  const RowStack R = stack_rows(J, with_stacks ? *with_stacks : singles(cnt), seed, within(dl, part * left_s(dl)), ro, sh);
  Layout L(J, 2 * inst.L);
  if (R.items.empty()) return {};
  SearchParams P = P0;
  P.dich = ro.goal;
  // Bảng độ cao của luyện kim đã chừa khe nên thường không còn gì chồng nhau; có thì gỡ ngay ở chiều dài đó, không được thì giãn dần.
  Searcher S(J, P, seed + 11, dl);
  bool ok = false;
  for (double g : {1.0, 1.001, 1.004, 1.01, 1.03}) {
    std::vector<Item> its = R.items;
    for (Item& it : its) it.pose.x *= g;
    L.rebuild(its, R.len * g);
    if ((ok = S.separate(L))) break;
  }
  if (!ok) return {};
  std::vector<Item> out = fill_rest(inst, pr, with_stacks != nullptr, S, P, seed, L, R.rest, dl, ro.flip, len, team);
  if (std::getenv("SASTAT") && !out.empty()) std::fprintf(stderr, "hàng %.1f, thêm %zu mảnh nhỏ: %.1f\n", R.len, R.rest.size(), *len);
  return out;
}

struct Start {
  std::vector<Item> items;
  double len = std::numeric_limits<double>::infinity();
  int copies = 0;
};

// Một bản xếp các mảnh lớn (theo làn hoặc theo hàng), đã nén LP; các mảnh `rest` chèn sau.
struct Draft {
  std::shared_ptr<RowShared> rows;
  const RowOpts* ro = nullptr;
  std::vector<Item> items;
  std::vector<int> rest;
  double len = std::numeric_limits<double>::infinity();   // chỉ mảnh lớn
  double full = std::numeric_limits<double>::infinity();  // đủ mảnh, đã nén LP
  double small = 0;           // diện tích các mảnh `rest` chia khổ vải (mm)
  int style = -1;             // kiểu quy hoạch làn (-1: bản hàng)
  uint64_t family = 0;        // bản dựng mới mở ra một họ, bản sửa cùng họ với bản nó sửa từ đó
  int rounds = 0, fills = 0;  // số lượt luyện thêm, số lần đã chèn mảnh nhỏ bằng gỡ chồng
  bool busy = false;          // có luồng đang làm
};

// Dựng nhiều bản cả tấm rồi dồn giờ cho các bản đứng đầu. Chiều dài cuối chủ yếu do cách chia làn quyết định (12 đề: 8 bản làn tản 0,42 %,
// luyện lại 4 lần trên cùng bản làn chỉ tản 0,12 %), mà luyện 0,4 giây rồi nén LP đã đoán được kết quả cuối (tương quan 0,82). Nên mỗi luồng
// lần lượt chọn một việc ngắn: dựng bản làn mới, sửa một bản đứng đầu, luyện thêm, hoặc co bản đủ mảnh ngắn nhất. Bản nào cũng được chèn mảnh
// nhỏ ngay (fill_rows, dưới nửa giây) nên xếp hạng theo chiều dài thật. Làn thẳng hay so le, có cài vào nhau hay không thì tùy đề mới biết kiểu
// nào ngắn hơn, nên các kiểu quy hoạch làn (kLaneStyle trong hang.cpp) và bản xếp theo hàng (nằm dọc vải, dựng đứng) cùng dự thi.
class DraftPool {
 public:
  struct Setup {
    RowOpts lanes, rows[2];
    uint64_t seed = 1;
    double lane_s = 1;    // giây dựng một bản làn
    double drop_s = 0.3;  // giây chèn mảnh nhỏ bằng cách quét mọi chỗ (chen.hpp)
    double fill_s = 1.5;  // giây chèn mảnh nhỏ bằng gỡ chồng khi không quét được, giây co
    double child = 0.85;  // sau đoạn đầu, chừng này phần số bản mới được sửa từ các bản đứng đầu
    double dich = 0, cap_deg = 8;
    size_t keep = 4;
  };
  DraftPool(const Instance& inst, std::vector<int> types, const Setup& s) : inst_(inst), types_(std::move(types)), s_(s) {
    s_.lanes.lane_part = 1;
    for (auto& t : tables_) t = share_rows();
  }

  // Một luồng làm tới hết giờ dl. fill(bản, hạt giống, hạn, &dài): bản đủ mảnh; shrink(bản đủ mảnh, hạt giống, hạn): true nếu ngắn hơn.
  // false: đơn không dựng theo làn hay theo hàng được.
  template <class Fill, class Shrink>
  bool work(Deadline dl, Fill&& fill, Shrink&& shrink) {
    const double span = left_s(dl);
    for (int k; (k = plans_++) < kLaneStyles;)  // mỗi luồng lập một kiểu quy hoạch làn rồi mới dựng
      plan_rows(inst_, types_, s_.lanes, k, within(dl, s_.lanes.plan_s), tables_[0].get());
    while (left_s(dl) > 0 && !(best_turned_.load() <= s_.dich)) {
      std::shared_ptr<Draft> d, parent;
      Start whole;
      uint64_t salt;
      int act = kMake, kind = 0, style = 0;
      const auto t0 = Clock::now();
      {
        std::lock_guard<std::mutex> lk(m_);
        salt = ++count_;
        const double part = 1 - left_s(dl) / span, all = std::accumulate(spent_, spent_ + kActs, 1e-9);
        const bool first = part < kFirst, last = part > 1 - kLast;  // lúc đầu chỉ dựng bản mới; sắp hết giờ thì thôi dựng
        if (salt == 2 || salt == 3) kind = static_cast<int>(salt) - 1;
        if (!first && (last || spent_[kInsert] < kMostInsert * all / (1 + dry_ / kDry))) {
          d = pick([&](const Draft& x) { return loose(x) && x.fills < kFills && model(x, true) < best_.load() - 0.5 ? model(x) * (1 + kAgain * x.fills) : kNone; });
          if (d) act = kInsert;
        }
        if (!first && !d && shrink_ && !shrinking_ && (hot_ || spent_[kShrink] < kMostShrink * all)) {
          act = kShrink;
          whole = best_plain_;
          shrinking_ = true;
        }
        if (!first && act == kMake && (last || spent_[kPolish] < kMostPolish * all)) {  // bản càng ít lượt luyện thì càng còn hy vọng rút ngắn
          d = pick([&](const Draft& x) { return x.rounds < kRounds ? guess(x) * (1 - kHope / (1 + x.rounds)) : kNone; });
          if (d) act = kPolish;
        }
        if (d) d->busy = true;
        Rng rng(s_.seed ^ salt * 0x9e3779b97f4a7c15ULL);
        if (act == kMake && !first && all_.size() > 3 && rng.uni() < s_.child) parent = elite(rng.uni());
        if (act == kMake && !parent && kind == 0 && !first && !all_.empty() && rng.uni() < kRowsAgain) kind = kind_of(*elite(rng.uni()));
        if (act == kMake && !parent && kind == 0) style = new_style(rng);
      }
      const uint64_t seed = s_.seed + 7919ULL * salt;
      if (act == kMake) {
        d = make(kind, style, parent.get(), seed, dl);
        if (d->full == kNone && d->len < s_.dich) {  // có thể đã đủ ngắn: chèn ngay, được thì khỏi dựng tiếp
          complete(*d, seed, dl, fill);
          ++d->fills;
        }
      } else if (act == kInsert) {
        const double low = best_.load();
        const bool ok = complete(*d, seed, dl, fill) < low - 0.05;
        std::lock_guard<std::mutex> lk(m_);
        dry_ = ok ? 0 : dry_ + 1;
      } else if (act == kPolish) {
        polish(*d, seed, kLong * s_.lane_s, dl);
      } else {
        const double was = whole.len;
        const bool ok = shrink(whole, seed, within(dl, s_.fill_s));
        const double got = ok ? offer(std::move(whole), dl) : was;
        std::lock_guard<std::mutex> lk(m_);
        shrinking_ = false;
        hot_ = got < (1 - kHot) * was;
        if (!ok && best_plain_.len >= was) shrink_ = false;  // đợi tới khi có bản ngắn hơn
      }
      std::lock_guard<std::mutex> lk(m_);
      spent_[act] += std::chrono::duration<double>(Clock::now() - t0).count();
      if (!d) continue;
      d->busy = false;
      if (act == kInsert) ++d->fills;
      if (act == kPolish) ++d->rounds;
      if (act != kMake) continue;
      if (!d->items.empty()) {
        d->family = parent ? parent->family : salt;
        all_.push_back(d);
        made[parent != nullptr].push_back(d->full);
      } else if (all_.empty() && lane_length(*d->rows) == 0 && ++failed_ >= 6) {  // không kể bản bị bỏ vì làn dài
        return false;
      }
    }
    return true;
  }

  std::vector<Start> full;      // các bản đủ mảnh ngắn nhất, đã nén LP có xoay, ngắn trước
  std::vector<double> made[2];  // chiều dài các bản dựng mới / sửa từ bản đứng đầu
  size_t size() {
    std::lock_guard<std::mutex> lk(m_);
    return all_.size();
  }
  const double* spent() const { return spent_; }

 private:
  enum { kMake, kInsert, kPolish, kShrink, kActs };
  static constexpr double kNone = std::numeric_limits<double>::infinity();
  static constexpr double kFirst = 0.2, kLast = 0.08;  // phần giờ đầu chỉ dựng bản mới, phần cuối thôi dựng
  static constexpr double kMostInsert = 0.5, kMostPolish = 0.2, kMostShrink = 0.1;  // phần giờ nhiều nhất cho từng việc
  static constexpr double kShort = 0.27, kLong = 2.7;  // luyện để chấm, luyện thêm: chừng này lần thời gian dựng bản làn
  static constexpr double kRowsFirst = 12;  // bản hàng đầu tiên: luyện lâu hơn vì bắt đầu từ bản xếp ngẫu nhiên
  static constexpr double kDry = 3;        // chèn bằng gỡ chồng chừng này lượt liền không cho bản ngắn hơn thì phần giờ của nó còn một nửa
  static constexpr double kFollow = 0.6;   // chừng này phần số bản làn mới dùng kiểu quy hoạch của một bản đứng đầu
  static constexpr double kRowsAgain = 0.5;  // bản mới: chừng này phần số lần theo loại của một bản đứng đầu, nên bản hàng đang dẫn thì có thêm bản hàng
  static constexpr double kChild = 0.5;    // sửa từ bản đứng đầu: chừng này lần thời gian dựng một bản làn
  static constexpr double kHope = 0.003;   // bản mới luyện một lượt còn rút được chừng này phần
  static constexpr double kHot = 0.0007;   // co rút được hơn chừng này phần thì co tiếp ngay, không tính vào kMostShrink
  static constexpr double kAgain = 0.003;  // chèn lại vào bản cũ kém hứa hẹn hơn bản chưa chèn dài hơn chừng này phần
  static constexpr double kDrop = 0.007;   // làn dài hơn bản làn ngắn nhất quá chừng này phần thì bỏ, khỏi luyện: 1/3 số bản, chưa thấy bản nào trong đó thành bản ngắn nhất
  static constexpr double kCoarse = 0.5;   // nén LP: ba vòng liền rút được ít hơn chừng này (mm) thì dừng; bớt nửa số vòng, bản nén ra dài thêm 0,01 tới 0,05 %
  static constexpr double kFine = 0.001;   // bản dài hơn bản ngắn nhất chưa tới chừng này phần thì nén tiếp cho kỹ
  static constexpr double kTurn = 0.005;   // bản đủ mảnh dài hơn bản ngắn nhất chừng này phần thì khỏi thử nén có xoay
  static constexpr int kRounds = 3, kFills = 3, kElite = 6;
  const Instance& inst_;
  const std::vector<int> types_;
  Setup s_;
  std::shared_ptr<RowShared> tables_[3];  // hình các mảnh: làn, hàng nằm dọc, hàng dựng đứng
  std::shared_ptr<RowShared> whole_ = share_rows();  // hình mọi loại mảnh cho bước chèn
  std::mutex m_;
  std::vector<std::shared_ptr<Draft>> all_;
  std::atomic<double> best_{kNone}, best_turned_{kNone};  // chiều dài bản đủ mảnh ngắn nhất trước / sau khi nén có xoay
  Start best_plain_;                                      // bản của best_
  bool shrink_ = false, shrinking_ = false;               // nên / đang co best_plain_
  bool hot_ = false;                                      // lượt co vừa rồi còn rút được nhiều
  double spent_[kActs] = {};                              // giây đã dùng cho mỗi việc
  double lane_best_ = kNone;                              // bản làn ngắn nhất, chưa luyện
  uint64_t count_ = 0;
  int failed_ = 0, dry_ = 0;     // số lần dựng hỏng; số lượt chèn bằng gỡ chồng liền nhau không cho bản ngắn hơn
  std::atomic<int> plans_{0};    // số kiểu quy hoạch làn đã có luồng nhận
  struct Cost {  // chèn mảnh nhỏ vào loại bản này làm bản vẽ dài thêm bao nhiêu lần Draft::small
    double sum = 0.4, least = 0;
    int n = 0;
  } cost_[3];

  static int kind_of(const Draft& d) { return d.ro->lanes ? 0 : d.ro->upright ? 2 : 1; }

  // Đáng chèn bằng gỡ chồng: bản chưa quét được, và bản hàng (chúng để lại cả mảnh cỡ vừa, muốn chèn thì phải dời mảnh lớn).
  static bool loose(const Draft& d) { return d.full == kNone || kind_of(d) != 0; }

  // Đoán chiều dài khi chèn bằng gỡ chồng, để so bản làn với bản hàng (chúng để lại số mảnh nhỏ khác nhau). least: mức thấp nhất có thể mong.
  double model(const Draft& d, bool least = false) const {
    const Cost& c = cost_[kind_of(d)];
    return d.len + d.small * (least ? 0.8 * c.least : c.sum / std::max(1, c.n));
  }
  double guess(const Draft& d) const { return loose(d) ? std::min(d.full, model(d)) : d.full; }

  // Bản tốt nhất của một trong các họ đứng đầu: u trong [0, 1), càng nhỏ càng đứng đầu. Mỗi họ chỉ góp một bản, không thì các bản gần giống
  // nhau của họ dẫn đầu chiếm hết chỗ, họ kém vài mm không được sửa lần nào.
  std::shared_ptr<Draft> elite(double u) const {
    std::vector<std::shared_ptr<Draft>> v = all_, lead;
    std::sort(v.begin(), v.end(), [&](const auto& a, const auto& b) { return guess(*a) < guess(*b); });
    const size_t k = static_cast<size_t>(u * u * kElite);
    for (size_t i = 0; i < v.size() && lead.size() <= k; ++i)
      if (std::none_of(lead.begin(), lead.end(), [&](const auto& x) { return x->family == v[i]->family; })) lead.push_back(v[i]);
    return lead.back();
  }

  // Kiểu quy hoạch cho một bản làn mới: chia đều các kiểu đã lập xong, về sau nghiêng về kiểu của các bản đứng đầu.
  int new_style(Rng& rng) const {
    std::vector<int> can;
    for (int k = 0; k < kLaneStyles; ++k)
      if (has_plan(*tables_[0], k)) can.push_back(k);
    if (can.empty()) return 0;
    if (all_.size() > 2 * can.size() && rng.uni() < kFollow)
      if (const int k = elite(rng.uni())->style; k >= 0) return k;
    return can[count_ % can.size()];
  }

  template <class Score>
  std::shared_ptr<Draft> pick(Score&& score) const {
    std::shared_ptr<Draft> d;
    double low = kNone;
    for (const auto& x : all_)
      if (const double v = x->busy ? kNone : score(*x); v < low) {
        low = v;
        d = x;
      }
    return d;
  }

  // kind: 0 dựng theo làn (style: kiểu quy hoạch), 1 xếp hàng nằm dọc vải, 2 xếp hàng dựng đứng. parent: sửa từ bản này.
  std::shared_ptr<Draft> make(int kind, int style, const Draft* parent, uint64_t seed, Deadline dl) {
    auto d = std::make_shared<Draft>();
    if (kind == 0 && (!parent || parent->ro->lanes)) {
      RowOpts ro = s_.lanes;
      ro.lane_style = d->style = parent ? parent->style : style;
      d->ro = &s_.lanes;
      d->rows = share_rows(tables_[0].get(), parent ? parent->rows.get() : nullptr);
      stack_rows(inst_, types_, seed, within(dl, (parent ? kChild : 1.0) * s_.lane_s), ro, d->rows.get());
      if (const double len = lane_length(*d->rows); len > 0) {
        std::lock_guard<std::mutex> lk(m_);
        lane_best_ = std::min(lane_best_, len);
        if (len > (1 + kDrop) * lane_best_) return d;
      }
      polish(*d, seed + 1, kShort * s_.lane_s, dl);
    } else {  // bản hàng: luyện từ đầu, hoặc luyện tiếp một bản sao của bản đứng đầu
      d->ro = parent ? parent->ro : &s_.rows[kind - 1];
      d->rows = parent ? copy_rows(*parent->rows) : share_rows(tables_[kind].get());
      polish(*d, seed, (parent ? kLong : kRowsFirst) * s_.lane_s, dl);
    }
    return d;
  }

  // Luyện tiếp d.rows rồi nén LP (chỉ dời: góc còn khóa thì bước chèn mảnh nhỏ mới dùng được bảng); ngắn hơn bản đang giữ thì thay
  // và chèn mảnh nhỏ.
  void polish(Draft& d, uint64_t seed, double secs, Deadline dl) {
    const RowStack R = stack_rows(inst_, types_, seed, within(dl, secs), *d.ro, d.rows.get());
    if (R.items.empty()) return;
    Layout L(inst_, R.len + 1e-6);
    L.rebuild(R.items, R.len + 1e-6);
    NenLpParams q;
    q.enough = kCoarse;
    if (L.n_pairs() > 0) q.limit = 1.02 * R.len;
    nen_lp(L, q, dl);
    if (L.n_pairs() > 0 || L.strip >= d.len) return;
    double small = 0;
    for (int t : R.rest) small += inst_.types[t].area;
    {
      std::lock_guard<std::mutex> lk(m_);
      d.items = L.items;
      d.rest = R.rest;
      d.len = L.strip;
      d.small = small / inst_.W;
      d.fills = 0;
    }
    Start s;
    s.copies = 1;
    if (d.rest.empty()) {
      s.items = d.items;
      s.len = d.len;
    } else {
      RowStack F = fill_rows(inst_, types_, d.items, d.rest, seed + 3, within(dl, s_.drop_s), s_.lanes.max_table, whole_.get());
      s.items = std::move(F.items);
      s.len = F.len;
    }
    if (s.items.empty()) return;
    const double got = offer(std::move(s), dl);
    std::lock_guard<std::mutex> lk(m_);
    d.full = std::min(d.full, got);
  }

  // Chèn mảnh nhỏ bằng gỡ chồng. Trả chiều dài bản đủ mảnh (vô cùng: hỏng).
  template <class Fill>
  double complete(Draft& d, uint64_t seed, Deadline dl, Fill&& fill) {
    Start s;
    s.copies = 1;
    s.len = d.len;
    s.items = d.rest.empty() ? d.items : fill(d, seed, within(dl, s_.fill_s), &s.len);
    if (s.items.empty()) return kNone;
    if (d.small > 0) {
      std::lock_guard<std::mutex> lk(m_);
      Cost& c = cost_[kind_of(d)];
      const double v = std::max(0.0, s.len - d.len) / d.small;
      c.least = c.n ? std::min(c.least, v) : v;
      c.sum = c.n++ ? c.sum + v : v;
    }
    const double got = offer(std::move(s), dl);
    std::lock_guard<std::mutex> lk(m_);
    d.full = std::min(d.full, got);
    return got;
  }

  // Nén LP bản đủ mảnh (có thể còn chồng nhẹ): chỉ dời, rồi có xoay nếu còn gần bản ngắn nhất (xoay rút thêm 0,05 tới 0,46 % tùy bản).
  // Trả chiều dài sau khi dời.
  double offer(Start s, Deadline dl) {
    Layout L(inst_, s.len + 1e-6);
    L.rebuild(s.items, s.len + 1e-6);
    NenLpParams q;
    q.goal = s_.dich;
    q.enough = kCoarse;
    if (L.n_pairs() > 0) q.limit = 1.02 * s.len;
    nen_lp(L, q, dl);
    if (L.n_pairs() > 0) return kNone;
    s.items = L.items;
    const double moved = s.len = L.strip;
    q.limit = NenLpParams().limit;
    {
      std::lock_guard<std::mutex> lk(m_);
      if (s.len < best_.load() - 0.05) {
        best_ = s.len;
        best_plain_ = s;
        shrink_ = true;
      }
    }
    if (s.len > (1 + kTurn) * best_.load()) return moved;
    q.rotate = true;
    q.cap_deg = s_.cap_deg;
    nen_lp(L, q, dl);
    if (L.strip < (1 + kFine) * best_turned_.load()) {
      q.enough = NenLpParams().enough;
      nen_lp(L, q, dl);
    }
    s.items = L.items;
    s.len = L.strip;
    std::lock_guard<std::mutex> lk(m_);
    full.insert(std::upper_bound(full.begin(), full.end(), s, [](const Start& x, const Start& y) { return x.len < y.len; }), s);
    if (full.size() > s_.keep) full.pop_back();
    best_turned_ = full[0].len;
    return moved;
  }
};

// Khối tuần hoàn của plan rồi lặp lại và nối phần dư thành bản vẽ đầy đủ.
Start build_start(const Order& o, const Pairing* pr, const SearchParams& P, uint64_t seed, const Plan& pl, Deadline dl,
                  double rows = 0.0, const RowOpts& ro = {}, RowShared* sh = nullptr, RowTeam* team = nullptr, const std::vector<int>* with_stacks = nullptr) {  // rows > 0: xếp theo hàng, luyện kim dùng phần thời gian này
  const Instance& inst = o.inst;
  Start st;
  st.copies = pl.copies;
  const uint64_t variant = seed % 3;
  if (pl.copies <= 1) {
    if (rows > 0) st.items = pack_rows(inst, pr, P, seed, counts_of(o, pl.block), dl, rows, ro, sh, &st.len, team, with_stacks);
    if (st.items.empty()) st.items = pack_straight(inst, pr, P, seed, counts_of(o, pl.block), dl, variant, &st.len);
    return st;
  }
  const double rest_area = area_of(o, pl.rest);
  const double t_rest = rest_area > 0 ? 0.2 * left_s(dl) : 0.0;
  const Deadline dl_block = within(dl, left_s(dl) - t_rest);
  double len = 0;
  std::vector<Item> b;
  const Deadline dl_b = within(dl, 0.5 * left_s(dl_block));
  if (rows > 0) b = pack_rows(inst, pr, P, seed, counts_of(o, pl.block), dl_b, rows, ro, sh, &len, nullptr, with_stacks);
  if (b.empty()) b = pack_straight(inst, pr, P, seed, counts_of(o, pl.block), dl_b, variant, &len);
  Layout Q(inst, inst.L);
  Q.periodic = true;
  Q.rebuild(b, len + kGap + 1e-6);
  Searcher S(inst, P, seed + 104729, dl_block);
  S.continue_strip(Q);
  std::vector<Item> w = Q.items;
  const double ext = rewrap_min_extent(inst, w, Q.strip);
  double x0 = 0;
  extent(inst, w, &x0);
  for (int k = 0; k < pl.copies; ++k)
    for (Item it : w) {
      it.pose.x += k * Q.strip - x0;
      st.items.push_back(it);
    }
  st.len = ext + (pl.copies - 1) * Q.strip;
  if (rest_area > 0) {
    double rl = 0;
    // khối có thể đã nhận phần lẻ xuôi nhiều hơn, nên phần dư đảo lượt
    std::vector<Item> r = pack_straight(inst, pr, P, seed + 31, counts_of(o, pl.rest, true), dl, variant, &rl);
    for (Item it : r) {
      it.pose.x += st.len + kGap + 1e-6;
      st.items.push_back(it);
    }
    st.len += kGap + 1e-6 + rl;
  }
  return st;
}

// Lặp khối `b` (chu kỳ per; straight: xếp thẳng dài per) `copies` lần, nối phần dư r dài rl.
Start assemble(const Instance& inst, const std::vector<Item>& b, double per, int copies, const std::vector<Item>& r,
               double rl) {
  Start st;
  st.copies = copies;
  std::vector<Item> w = b;
  double x0 = 0;
  const double ext = copies > 1 ? rewrap_min_extent(inst, w, per) : per;
  if (copies > 1) extent(inst, w, &x0);
  for (int k = 0; k < copies; ++k)
    for (Item it : w) {
      it.pose.x += k * per - x0;
      st.items.push_back(it);
    }
  st.len = ext + (copies - 1) * per;
  if (!r.empty()) {
    for (Item it : r) {
      it.pose.x += st.len + kGap + 1e-6;
      st.items.push_back(it);
    }
    st.len += kGap + 1e-6 + rl;
  }
  return st;
}

// Dựng bản vẽ ban đầu, các luồng hợp tác: (a) mỗi luồng xếp thẳng một khối; (b) vài khối hứa hẹn nhất được
// nhiều luồng cùng ép tuần hoàn; (c) nhiều luồng xếp phần dư, giữ bản ngắn nhất.
template <class Par>
std::vector<Start> coop_starts(const Order& o, const Pairing& pr, const SearchParams& P, uint64_t seed,
                               const std::vector<Plan>& jobs, Deadline dl, Par&& parallel) {
  const Instance& inst = o.inst;
  const int T = static_cast<int>(jobs.size());
  struct Block {
    const Plan* pl = nullptr;
    std::vector<Item> items;
    double len = std::numeric_limits<double>::infinity(), est = std::numeric_limits<double>::infinity();
  };
  std::vector<Block> bl(jobs.size());
  const double span = left_s(dl);
  const Deadline da = after(0.45 * span), db = after(0.88 * span);
  parallel([&](int k) {
    const bool use_pairs = k % 4 != 3 && !pr.parts.empty();
    Block b;
    b.pl = &jobs[k];
    b.items = pack_straight(inst, use_pairs ? &pr : nullptr, P, seed * 1000003ULL + 17ULL * k,
                            counts_of(o, jobs[k].block), da, (seed + k) % 3, &b.len);
    b.est = b.pl->copies * (b.len + kGap) + area_of(o, b.pl->rest) / (0.77 * inst.W);
    bl[k] = std::move(b);
  });
  std::sort(bl.begin(), bl.end(), [](const Block& x, const Block& y) { return x.est < y.est; });
  while (!bl.empty() && bl.back().items.empty()) bl.pop_back();
  const int G = std::min(static_cast<int>(bl.size()), std::max(1, (T + 2) / 4 + (T >= 4 ? 1 : 0)));
  if (G == 0) return {};
  std::vector<TileShared> sh(static_cast<size_t>(G));
  parallel([&](int k) {
    const Block& b = bl[k % G];
    Layout Q(inst, inst.L);
    Q.periodic = b.pl->copies > 1;
    Q.rebuild(b.items, Q.periodic ? b.len + kGap + 1e-6 : b.len);
    SearchParams R = P;
    R.ruin_lns = (k / G) % 2 == 1;
    Searcher S(inst, R, seed * 7919ULL + 104729ULL + k, db);
    S.continue_strip(Q, &sh[k % G]);
  });
  std::vector<std::vector<Item>> rest(static_cast<size_t>(G));
  std::vector<double> rl(static_cast<size_t>(G), std::numeric_limits<double>::infinity());
  std::mutex m;
  parallel([&](int k) {
    const int g = k % G;
    if (area_of(o, bl[g].pl->rest) <= 0) return;
    double len = 0;
    std::vector<Item> r = pack_straight(inst, k / G % 2 == 0 && !pr.parts.empty() ? &pr : nullptr, P, seed + 31 * k,
                                        counts_of(o, bl[g].pl->rest, true), dl, k % 3, &len);
    std::lock_guard<std::mutex> lk(m);
    if (len < rl[g]) {
      rl[g] = len;
      rest[g] = std::move(r);
    }
  });
  std::vector<Start> out;
  for (int g = 0; g < G; ++g)
    out.push_back(assemble(inst, sh[g].best_items, sh[g].best_strip, bl[g].pl->copies, rest[g], rl[g]));
  return out;
}

void write_order(const std::string& path, const Order& o, std::vector<Item> items, double len, double area, double secs) {
  // Chia mảnh về bộ: loại xuôi cho các bộ 1..u, loại ngược cho các bộ còn lại của cỡ đó. Chia theo thứ tự trái sang
  // phải, nên các mảnh của một bộ nằm gần nhau trên vải: ít lệch màu và dễ gom sau khi cắt.
  std::vector<std::pair<double, size_t>> key;
  for (size_t i = 0; i < items.size(); ++i) {
    Placed q;
    transform_shape(o.inst.types[items[i].type], items[i].pose, q);
    key.push_back({q.box.x0 + q.box.x1, i});
  }
  std::sort(key.begin(), key.end());
  std::vector<Item> sorted;
  for (const auto& k : key) sorted.push_back(items[k.second]);
  items.swap(sorted);
  std::vector<int> up_sets(o.sets.size(), 0);
  std::vector<int> cnt(o.info.size(), 0), seen(o.info.size(), 0);
  for (const Item& it : items) ++cnt[it.type];
  for (size_t t = 0; t < o.info.size(); ++t)
    if (!o.info[t].down && !o.inst.types[t].circle) up_sets[o.info[t].size] = cnt[t] / o.info[t].per_set;
  std::string s = "{\"length\":";
  append_num(s, len);
  s += ",\"W\":";
  append_num(s, o.inst.W);
  s += ",\"density\":";
  append_num(s, area / (len * o.inst.W));
  s += std::string(",\"fits_max_L\":") + (o.max_L <= 0 || len <= o.max_L ? "true" : "false") + ",\"time\":";
  append_num(s, secs);
  s += ",\"placements\":[";
  Placed g;
  bool first = true;
  for (const Item& it : items) {
    const PieceType& t = o.inst.types[it.type];
    const TypeInfo& f = o.info[it.type];
    const int id = seen[it.type]++ / f.per_set + (f.down ? up_sets[f.size] : 0) + 1;
    s += first ? "\n" : ",\n";
    first = false;
    s += "{\"size\":\"" + json_escape(o.names[f.size]) + "\",\"set_id\":" + std::to_string(id) + ",\"piece_id\":\"" +
         json_escape(t.id) + "\",";
    world_original(t, it.pose, g);
    if (t.circle) {
      s += "\"center\":[";
      append_num(s, it.pose.x);
      s += ',';
      append_num(s, it.pose.y);
      s += "]}";
      continue;
    }
    s += "\"vertices\":[";
    for (size_t v = 0; v < g.pts.size(); ++v) {
      s += v ? ",[" : "[";
      append_num(s, g.pts[v].x);
      s += ',';
      append_num(s, g.pts[v].y);
      s += ']';
    }
    s += "]}";
  }
  s += "\n]}\n";
  std::ofstream f(path, std::ios::binary);
  if (!f) throw std::runtime_error("không ghi được " + path);
  f << s;
}

// Dời bản vẽ về x = 0 theo hình gốc, trả về chiều dài thật; < 0 nếu không qua kiểm tra chính xác.
double settle(Instance& inst, std::vector<Item>& items) {
  double lo = std::numeric_limits<double>::infinity(), hi = -lo;
  Placed g;
  for (const Item& it : items) {
    world_original(inst.types[it.type], it.pose, g);
    lo = std::min(lo, g.box.x0);
    hi = std::max(hi, g.box.x1);
  }
  for (Item& it : items) it.pose.x -= lo;
  inst.L = hi - lo;
  return layout_ok(inst, items) ? hi - lo : -1.0;
}

// Bản vẽ dạng thô cho --load-start: "số lần lặp, chiều dài", rồi mỗi mảnh một dòng "loại góc x y".
// Loại đánh số theo đơn gốc, góc tính so với rập gốc (mảnh ngược là 180 độ), nên hướng này đọc được bản vẽ của hướng kia.
void save_items(const Order& o, const std::string& path, int copies, double len, const std::vector<Item>& items) {
  std::vector<int> base(o.info.size());
  for (size_t t = 0, n = 0; t < base.size(); ++t) base[t] = static_cast<int>(o.info[t].down ? n - 1 : n++);
  std::ofstream fo(path);
  fo.precision(17);
  fo << copies << ' ' << len << '\n';
  for (const Item& it : items)
    fo << base[it.type] << ' ' << it.pose.th + o.inst.types[it.type].theta0 + (o.info[it.type].down ? kPi : 0.0) << ' ' << it.pose.x << ' ' << it.pose.y << '\n';
}

// Đọc bản vẽ của save_items. Bản vẽ không đủ mảnh hoặc không hợp với đơn thì ném lỗi.
void load_items(const Order& o, const std::string& path, int& copies, double& len, std::vector<Item>& items) {
  std::vector<int> first;  // số của loại xuôi theo thứ tự đơn gốc
  for (size_t t = 0; t < o.info.size(); ++t)
    if (!o.info[t].down) first.push_back(static_cast<int>(t));
  std::ifstream fi(path);
  Item it;
  fi >> copies >> len;
  std::vector<int> got(first.size());
  for (int b; fi >> b >> it.pose.th >> it.pose.x >> it.pose.y; items.push_back(it)) {
    if (b < 0 || b >= static_cast<int>(first.size())) throw std::runtime_error("bản vẽ ban đầu không khớp đơn: " + path);
    ++got[b];
    it.type = first[b];
    if (it.type + 1 < static_cast<int>(o.info.size()) && o.info[it.type + 1].down && std::cos(it.pose.th) < 0) {
      ++it.type;
      it.pose.th -= kPi;
    }
    it.pose.th = std::remainder(it.pose.th - o.inst.types[it.type].theta0, 2 * kPi);
    if (std::fabs(it.pose.th) < 1e-12) it.pose.th = 0;
  }
  for (size_t b = 0; b < first.size(); ++b)
    if (got[b] != o.info[first[b]].per_set * o.sets[o.info[first[b]].size]) throw std::runtime_error("bản vẽ ban đầu thiếu hoặc thừa mảnh: " + path);
}

struct Opts {
  double time = 290;
  int threads = 0;
  uint64_t seed = 1;
  bool quiet = false;
  double build = -1;      // phần thời gian dựng bản vẽ ban đầu; còn lại ép cả bản vẽ (< 0: tự chọn)
  double target = 1200;   // chiều dài khối nhắm tới (mm)
  double step_mm = 1.0;   // bước ép nhỏ nhất của cả bản vẽ (mm)
  double sat = 0.0;       // tu_do: phần thời gian cuối để ép theo đúng hình gốc (0: tắt)
  int nen = 2;            // nén đồng loạt bằng QP (nen_xoay.hpp)
  std::string save_start, load_start;  // ghi / đọc bản vẽ ban đầu, để so các cách ép trên cùng một xuất phát
  std::string save_best;  // ghi bản vẽ cuối cùng, lần chạy sau đọc bằng --load-start để ép tiếp
  double win = -1.0;      // phần thời gian của bước ép dành cho "mỗi luồng ép một đoạn" (0: tắt; < 0: tự chọn)
  double win_lo = 1.2, win_hi = 3.0;  // bề rộng đoạn, tính theo mảnh dài nhất
  double win_end = 0.7;   // xác suất chọn đoạn ở một trong hai đầu bản vẽ
  int win_ni = 30;        // số vòng GLS không cải thiện trước khi bỏ một lần ép trong đoạn
  int win_strikes = 1;
  int win_rot = 0;        // tu_do: 1 = cho xoay liên tục khi ép từng đoạn
  int win_nen = 0;        // ép từng đoạn: 2 = gỡ chồng bằng QP khi GLS chưa gỡ hết, 3 = thêm nén QP sau mỗi lần thành công
  double win2 = 0;        // tu_do: phần thời gian (sau lượt ép đoạn đầu) để nén có xoay rồi ép từng đoạn có xoay
  int pairs = 3;          // dựng theo khối: cứ 4 luồng thì chừng này luồng bắt đầu bằng mảnh ghép (cặp, chồng)
  double don = 0.5;       // xác suất co bằng cách đặt lại các mảnh ở đuôi thay vì đẩy cả nửa phải
  int stack_rows = 0;     // 1: gộp mảnh cong, nẹp dài thành chồng rồi cho vào luyện kim hàng như mảnh lớn (0: chèn sau)
  int stack = 2;          // xếp hàng: chèn các mảnh cong theo chồng lồng nhau (0: không, 1: nửa số luồng, 2: mọi luồng)
  int win_pool = 3;       // số lần thoát kẹt ở bước ép nhỏ nhất trong một đoạn
  int ni = 100;           // số vòng GLS không cải thiện trước khi bỏ một lượt gỡ chồng
  int nfp = 1;            // tính sẵn vùng va chạm từng cặp mảnh (0: thử va chạm trực tiếp như cũ)
  int check_nfp = 0;      // > 0: chỉ so phép thử NFP với phép thử trực tiếp ở chừng này vị trí ngẫu nhiên
  int scan = -1;          // số đường quét trên NFP mỗi lần tìm chỗ (0: lấy mẫu ngẫu nhiên như cũ; < 0: tự chọn)
  int scan_top = 2, scan_near = 0;  // xem SearchParams
  int few = 0;            // đơn có không quá chừng này mảnh: nửa số luồng xếp thẳng cả đơn, không lặp khối
  int root = -1;          // 1: phạt chồng bằng căn bậc hai nhân cỡ mảnh; 0: bằng độ chồng (< 0: tự chọn)
  int hang = -1;          // dựng theo hàng: 1 mọi luồng, 2 ba phần tư, 3 một nửa, 0 không luồng nào; < 0: tự chọn theo hình dạng mảnh
  double hang_len = 7000; // đơn dài hơn mức này (mm) thì xếp hàng theo khối lặp
  double hang_part = -1;  // phần thời gian dựng dành cho luyện kim hàng (< 0: tự chọn)
  double hang_small = 0.08;  // tu_do: mảnh nhỏ chiếm hơn chừng này phần diện tích thì chỉ nửa số luồng dựng theo hàng
  int row_groups = 1;     // số nhóm luồng khi dựng theo hàng
  int lanes = 0;          // tu_do: số luồng trong mỗi 4 luồng dựng theo làn (lan.hpp) rồi luyện kim tiếp (0: không)
  int lane_mix = 1;         // 0: chỉ làn đơn, 1: nửa số luồng làn cho cài các làn vào nhau (kiểu 1), từ 2 trở lên: mọi luồng làn dùng kiểu lane_mix - 1
  double lane_big = 0.06;   // dựng theo làn: mảnh nhỏ hơn chừng này lần mảnh lớn nhất (trừ nẹp) thì chèn sau
  double lane_part = 0.5;   // xem RowOpts
  int many = 0;             // có lanes và lp: 1 = mỗi luồng làn dựng liên tiếp nhiều bản ngắn (DraftPool), chèn mảnh nhỏ vào các bản ngắn nhất
  double lane_s = 0;        // many: giây dựng một bản làn (0: theo a.time)
  double many_child = 0.85;  // many: sau đoạn đầu, chừng này phần số bản mới được sửa từ các bản đứng đầu
  double fill_s = 0;        // many: giây chèn mảnh nhỏ bằng gỡ chồng, giây co (0: theo a.time)
  int team = 0;           // 1: các luồng cùng nhóm chung sức ở bước chèn mảnh nhỏ
  RowOpts ro;             // xem hang.hpp (ro.flip tự đặt theo chế độ xoay)
  int upright = -1;       // tu_do: 1 dựng đứng mọi mảnh lớn khi xếp hàng, 0 không, < 0 luyện thử cả hai
  double try_part = 0.04; // phần thời gian luyện thử mỗi cách
  double probe_rows = 0;  // > 0: chỉ chạy luyện kim xếp hàng chừng này giây mỗi luồng rồi in kết quả
  int free_nfp = -1;      // tu_do: dựng và ép từng đoạn với góc khóa 0/180 theo hộp nhỏ nhất (dùng NFP), chỉ xoay nhẹ ở bước ép cuối
  double rot_min = 0.25;  // tu_do + free_nfp: chỉ giữ hai góc 90/270 khi mô hình gợi ý xoay cho chúng ít nhất chừng này
  int swap_trapped = 0;   // 1: đổi chỗ hai mảnh lớn thì dời theo các mảnh nhỏ bị đè
  int coop = 0;           // 1: thử nhanh nhiều khối rồi dồn luồng vào vài khối tốt nhất
  int plans = 2;          // số cách chia đơn được thử ở bước dựng khối
  int max_verts = 0;      // xem PrepParams::max_verts
  double max_tilt = 90;   // tu_do: độ lệch canh sợi tối đa so với 0/90/180/270 độ (>= 45: không giới hạn)
  double dich = 0;        // > 0: bước ép dừng ngay khi bản vẽ ngắn tới mức này (mm)
  int lp = 0;             // tu_do: 1 = nén cả bản vẽ bằng quy hoạch tuyến tính (nen_lp.hpp) xen giữa các lượt ép
  int win_rounds = 4;     // có lp: chia bước ép từng đoạn thành chừng này lượt, sau mỗi lượt nén một lần
  bool only_lp = false;   // chỉ nén LP bản của --load-start rồi ghi ra
};

// Kiểu quy hoạch làn (kLaneStyle trong hang.cpp) của luồng k.
int lane_style(const Opts& a, int k) { return a.lane_mix > 1 ? std::min(a.lane_mix, kLaneStyles) - 1 : a.lane_mix > 0 && k % 2 == 1; }

// So phép thử va chạm bằng NFP với phép thử trực tiếp ở n vị trí ngẫu nhiên, một nửa sát ngưỡng khe.
int check_nfp(const Instance& inst, int n, uint64_t seed) {
  Rng rng(seed);
  std::vector<AxisTemplate> plain;
  std::vector<std::pair<const PieceType*, int>> who;  // loại và góc được phép
  for (const PieceType& t : inst.types)
    for (int r = 0; r < 4; ++r) {
      if (t.circle || !t.fit_axis[r]) continue;
      who.push_back({&t, r});
      plain.push_back(t.axis[r]);
      plain.back().nfp.reset();
    }
  int bad = 0, hits = 0;
  Placed a, b, pa, pb;
  for (int k = 0; k < n; ++k) {
    const size_t i = rng.below(plain.size()), j = rng.below(plain.size());
    const Box &x = plain[i].box, &y = plain[j].box;
    auto place = [&](double dx, double dy) {
      transform_axis(*who[i].first, who[i].second, 0.0, 0.0, a);
      transform_axis(*who[j].first, who[j].second, dx, dy, b);
      pa = a;
      pa.tmpl = &plain[i];
      pb = b;
      pb.tmpl = &plain[j];
      return conflict(pa, pb, kGap);
    };
    double dx = x.x0 - y.x1 - 2 + rng.uni() * (x.x1 - x.x0 + y.x1 - y.x0 + 4);
    double dy = x.y0 - y.y1 - 2 + rng.uni() * (x.y1 - x.y0 + y.y1 - y.y0 + 4);
    if (k & 1) {  // dò theo x tới chỗ vừa hết va chạm rồi lệch đi một chút
      double lo = dx, hi = x.x1 - y.x0 + 2;
      if (place(lo, dy)) {
        for (int it = 0; it < 40; ++it) (place(0.5 * (lo + hi), dy) ? lo : hi) = 0.5 * (lo + hi);
        dx = hi + rng.normal() * std::pow(10.0, -8.0 + 8.0 * rng.uni());
      }
    }
    const bool want = place(dx, dy), got = conflict(a, b, kGap);
    hits += want;
    if (want != got && ++bad <= 5)
      std::fprintf(stderr, "lệch: %s, %s, dời (%.9f, %.9f): trực tiếp %d, NFP %d\n", who[i].first->id.c_str(),
                   who[j].first->id.c_str(), dx, dy, want, got);
  }
  std::fprintf(stderr, "thử %d vị trí của %zu khuôn: %d va chạm, %d lệch, %d cặp không dùng được NFP\n", n, plain.size(), hits, bad,
               plain.empty() || !who[0].first->axis[who[0].second].nfp ? -1 : who[0].first->axis[who[0].second].nfp->unusable());
  return bad;
}

// Ép tiếp bản vẽ theo đúng hình gốc. Các bước trước dùng hình đã phình ra vài phần nghìn diện tích cho nhanh, nên giữa
// các mảnh còn dư một chút (ý "Stage 3" của nhánh giac-so-do). Trả về rỗng nếu không ép được thêm.
// lp: chỉ nén một lượt bằng quy hoạch tuyến tính (1 luồng), dừng khi ngắn tới goal.
std::vector<Item> press_exact(const Instance& inst, std::vector<Item> items, PrepParams pp, SearchParams P, double tilt_cap,
                              double step_mm, uint64_t seed, int threads, Deadline dl, bool lp = false, double goal = 0) {
  Instance ex = inst;
  pp.simplify_frac = 0.0;
  pp.max_verts = 0;
  preprocess(ex, pp);
  auto turn = [](const Instance& from, const Instance& to, std::vector<Item>& v) {  // giữ tư thế, đổi góc mốc
    for (Item& it : v) it.pose.th = std::remainder(it.pose.th + from.types[it.type].theta0 - to.types[it.type].theta0, 2 * kPi);
  };
  turn(inst, ex, items);
  double x0 = 0;
  const double len0 = extent(ex, items, &x0);
  for (Item& it : items) it.pose.x -= x0;
  Layout base(ex, len0 + 1e-6);
  base.rebuild(items, len0 + 1e-6);
  if (base.n_pairs() > 0) return {};
  if (lp) {
    NenLpParams q;
    q.rotate = true;
    q.cap_deg = tilt_cap;
    q.goal = goal;
    if (!nen_lp(base, q, dl)) return {};
    turn(ex, inst, base.items);
    return base.items;
  }
  NenParams np;
  np.cap_deg = tilt_cap;
  nen_xoay(base, np, after(0.4 * left_s(dl)));
  P.shrink_min = 0.25 * step_mm / base.strip;
  P.shrink_init = 4.0 * P.shrink_min;
  P.nen_cap_deg = tilt_cap;
  P.scan_lines = 0;
  TileShared sh;
  std::vector<std::thread> pool;
  for (int k = 0; k < threads; ++k)
    pool.emplace_back([&, k] {
      try {
        SearchParams Q = P;
        Q.ruin_lns = k % 2 == 1;
        Layout L(ex, base.strip);
        L.rebuild(base.items, base.strip);
        Searcher S(ex, Q, seed * 104729ULL + 31ULL * k, dl);
        S.continue_strip(L, &sh);
      } catch (const std::exception& e) {
        std::fprintf(stderr, "ép sát, luồng %d dừng: %s\n", k, e.what());
      }
    });
  for (auto& th : pool) th.join();
  std::vector<Item> best = base.items;
  if (!sh.best_items.empty() && extent(ex, sh.best_items) < extent(ex, best)) best = sh.best_items;
  if (extent(ex, best) >= len0 - 1e-6) return {};
  turn(ex, inst, best);
  return best;
}

// Phần tìm kiếm: trả về các bản ứng viên, bản tốt nhất đứng đầu (chưa kiểm tra chính xác).
// rc >= 0: chế độ thử (--thu-nfp, --chi-hang), không có bản vẽ.
std::vector<std::vector<Item>> search_order(Order& o, const Opts& a, const std::vector<Item>* warm, double& total, int& rc) {
  const auto t0 = Clock::now();
  const Deadline het = after(a.time - std::min(2.0, 0.05 * a.time));
  const double sat = o.dir == Dir::TuDo ? std::clamp(a.sat, 0.0, 1.0) : 0.0;
  const Deadline dl = after((1.0 - sat) * left_s(het));
  auto log = [&](const char* fmt, auto... v) {
    if (a.quiet) return;
    std::fprintf(stderr, "[%6.1fs] ", std::chrono::duration<double>(Clock::now() - t0).count());
    std::fprintf(stderr, fmt, v...);
    std::fputc('\n', stderr);
  };
  Instance& inst = o.inst;
  o.set_area.assign(o.sets.size(), 0.0);
  double widest = 0;
  for (size_t t = 0; t < inst.types.size(); ++t) {
    const PieceType& p = inst.types[t];
    const double ar = p.circle ? kPi * p.radius * p.radius : std::fabs(signed_area(p.orig));
    if (!o.info[t].down) o.set_area[o.info[t].size] += o.info[t].per_set * ar;
    double d = 2 * p.radius;
    if (!p.circle) {
      const Box b = bounds(p.orig);
      d = std::hypot(b.x1 - b.x0, b.y1 - b.y0);
    }
    widest = std::max(widest, d);
  }
  total = area_of(o, o.sets);
  inst.L = 2.0 * total / inst.W + 4.0 * widest;  // tấm "đủ dài" cho lúc tìm kiếm

  PrepParams pp;
  SearchParams P;
  apply_config(config_index("fine"), pp, P);
  if (o.dir == Dir::TuDo && a.max_tilt < 45.0) {
    pp.max_tilt_deg = a.max_tilt;
    pp.clamp_tilt_deg = 2.0 * a.max_tilt;
  }
  const double tilt_cap = std::min(90.0, a.max_tilt);
  pp.max_verts = a.max_verts;
  P.nen = a.nen;
  P.sep_no_improve = a.ni;
  // Núm thử nghiệm: KH_VET in vết ép, KH_DON xác suất đặt lại mảnh ở đuôi.
  auto env = [](const char* k, double d) {
    const char* v = std::getenv(k);
    return v && *v ? std::atof(v) : d;
  };
  P.trace = env("KH_VET", 0) != 0;
  P.don = env("KH_DON", a.don);
  // Quét 3 đường: mot_chieu +0,75 +- 0,32, moi_bo +0,20 +- 0,21 điểm (8 đơn kiểm x 2 hạt giống, 40 giây, 4 luồng).
  P.scan_lines = a.scan >= 0 ? a.scan : (o.dir == Dir::MotChieu || o.dir == Dir::MoiBo ? 3 : 0);
  P.scan_top = a.scan_top;
  P.scan_focused = a.scan_near;
  // Xoay tự do cũng dùng bảng NFP, kể cả khi chạy rất ngắn: +1,3..1,6 điểm ở 3, 8, 20 giây x 2 luồng, +1,7 +- 0,8 ở 0,7 giây.
  const int threads = a.threads > 0 ? a.threads : static_cast<int>(std::max(1u, std::thread::hardware_concurrency()));
  const bool free_nfp = o.dir == Dir::TuDo && a.nfp && (a.free_nfp < 0 ? a.time * threads >= 1.0 : a.free_nfp > 0);
  if (free_nfp && a.scan < 0) P.scan_lines = 3;
  P.swap_trapped = a.swap_trapped > 0;
  if (o.dir != Dir::TuDo || free_nfp) P.nen_cap_deg = 0.0;  // hướng bị khóa: nén chỉ dời, không xoay
  P.nen_lp = free_nfp && a.lp > 0;
  preprocess(inst, pp);
  for (const PieceType& t : inst.types)
    if (t.fit_angles.empty()) throw std::runtime_error("mảnh " + t.id + " không vừa khổ vải ở hướng cho phép");
  if (o.dir == Dir::TuDo) apply_rotation_prior(inst);
  RowOpts ro = a.ro;
  ro.max_table = 0.15 * a.time;
  ro.flip = o.dir == Dir::TuDo || o.dir == Dir::Manh180;
  // Xếp theo hàng cần hàng dài nhiều mảnh: xếp thẳng cả đơn, chỉ lặp khối (dài gấp đôi) khi đơn rất dài.
  const double est_len = total / (0.8 * inst.W);
  std::vector<Plan> row_plans;
  if (est_len > a.hang_len) row_plans = make_plans(o, 0.5 * a.hang_len);
  if (row_plans.size() > 1) row_plans.resize(1);
  ro.goal = row_plans.empty() ? a.dich : 0;
  // Khóa hướng thì dựng theo hàng với mọi loại đồ (50 đơn theo cơ cấu sản phẩm, 60 giây: mot_chieu +0,3..0,5 điểm so với lặp khối).
  // Xoay tự do thì mọi luồng xếp hàng khi mảnh lớn nằm dài chiếm đa số (quần), không thì một nửa xếp hàng, một nửa lặp khối
  // (+0,13 +- 0,04 điểm so với chỉ lặp khối, 3 lượt đo trên đơn theo cơ cấu sản phẩm).
  const bool lock = o.dir == Dir::MotChieu || o.dir == Dir::MoiBo;
  const PieceMix mix = piece_mix(inst, singles(counts_of(o, o.sets)), ro.big, o.dir == Dir::TuDo);
  const bool hang = a.hang > 0 || (a.hang < 0 && (lock || free_nfp));
  auto pairs_now = [&] {  // mảnh ghép: có nhiều cỡ và hai chiều nên xét nhiều loại lớn hơn mức mặc định
    return make_pairs(inst, pp, 0.05, 2, std::min(5.0, 0.03 * a.time), o.dir == Dir::TuDo || (hang && a.stack > 0),
                      std::min(24, 8 * static_cast<int>(o.sets.size()) * (o.dir == Dir::MoiBo ? 2 : 1)));
  };
  Pairing pr;
  std::vector<int> pool;  // mảnh vào hàng khi có chồng mảnh cong (rỗng: từng mảnh lẻ như thường)
  const std::vector<int> row_cnt = counts_of(o, row_plans.empty() ? o.sets : row_plans[0].block);
  const bool try_stacks = hang && a.stack > 0 && a.stack_rows > 0 && mix.small > 0;
  if (try_stacks) {
    pr = pairs_now();
    pool = row_pool(inst, pr, row_cnt, ro.big, pp);
  }
  const Instance& ri = pool.empty() ? inst : pr.inst;
  const std::vector<int> row_types = pool.empty() ? singles(row_cnt) : pool;
  // tu_do: luyện thử ngắn cả hai cách đặt mảnh lớn (nằm dọc vải, dựng đứng), giữ cách ngắn hơn và lát nữa đi tiếp từ bản đó.
  std::shared_ptr<RowShared> head;
  const bool many = a.many > 0 && a.lanes > 0 && a.lp > 0 && hang && free_nfp && !warm;
  if (hang && free_nfp && a.upright != 0 && a.probe_rows <= 0 && !warm && !many) {
    double len[2] = {1e300, 1e300};
    std::shared_ptr<RowShared> sh[2];
    for (int u = a.upright > 0 ? 1 : 0; u < 2; ++u) {
      RowOpts mine = ro;
      mine.upright = u > 0;
      sh[u] = share_rows();
      const Deadline end = after(a.try_part * a.time);
      std::mutex mx;
      std::vector<std::thread> pool;
      for (int k = 0; k < threads; ++k)
        pool.emplace_back([&, k] {
          const RowStack R = stack_rows(ri, row_types, a.seed * 1000003ULL + 17ULL * k + u, end, mine, sh[u].get());
          std::lock_guard<std::mutex> lk(mx);
          if (!R.items.empty()) len[u] = std::min(len[u], R.len);
        });
      for (auto& th : pool) th.join();
    }
    ro.upright = len[1] < len[0];
    head = sh[ro.upright];
    log("luyện thử: nằm dọc vải %.1f, dựng đứng %.1f", len[0], len[1]);
  }
  const bool lanes = a.lanes > 0 && hang && free_nfp && !warm;
  if (free_nfp && !ro.upright && !lanes)  // ít khuôn góc hơn thì bảng NFP nhỏ và dựng nhanh
    for (Instance* I : {&inst, &pr.inst})
      for (PieceType& t : I->types)
        if (!t.circle && t.fit_axis[0] && t.fit_axis[2] && t.rot_w[1] + t.rot_w[3] < a.rot_min) t.fit_axis[1] = t.fit_axis[3] = false;

  if (a.probe_rows > 0) {  // in: luồng, chiều dài, độ phủ nếu mọi mảnh còn lại lọt vào chỗ trống, độ phủ của các mảnh đã xếp, số phép thử
    std::mutex mx;
    std::vector<std::thread> pool;
    const auto shared = share_rows();
    if (lanes) {
      ro.lanes = ro.upright = true;
      ro.big = a.lane_big;
      ro.lane_part = a.lane_part;
    }
    for (int k = 0; k < threads; ++k)
      pool.emplace_back([&, k] {
        RowOpts mine = ro;
        mine.lane_style = lane_style(a, k);
        const RowStack R = stack_rows(ri, row_types, a.seed * 1000003ULL + 17ULL * k + 7, after(a.probe_rows), mine, shared.get());
        double big = 0;
        for (const Item& it : R.items) {
          if (it.type < static_cast<int>(inst.types.size())) big += inst.types[it.type].area;
          else for (const Part& p : pr.parts[it.type - pr.n_orig]) big += inst.types[p.type].area;
        }
        std::lock_guard<std::mutex> lk(mx);
        std::printf("%d %.1f %.3f %.3f %lld\n", k, R.len, 100 * total / inst.W / R.len, 100 * big / inst.W / R.len, R.evals);
      });
    for (auto& th : pool) th.join();
    rc = 0;
    return {};
  }

  if (!try_stacks) pr = pairs_now();
  log("%zu loại mảnh, %zu mảnh ghép, %d luồng", inst.types.size(), pr.parts.size(), threads);

  // Rút gọn thêm rồi mà vẫn quá nhiều đỉnh thì không dựng bảng NFP, thử va chạm trực tiếp.
  bool qua_dinh = false;
  if (a.max_verts > 0)
    for (const PieceType& t : inst.types) qua_dinh = qua_dinh || (!t.circle && t.search.size() > static_cast<size_t>(a.max_verts));
  if (a.nfp && !qua_dinh && (o.dir != Dir::TuDo || free_nfp)) {
    const bool root = a.root >= 0 ? a.root > 0 : (o.dir == Dir::MotChieu || o.dir == Dir::MoiBo || free_nfp);
    const double max_s = a.check_nfp > 0 ? 1e18 : 0.15 * a.time * threads;  // nhiều loại mảnh nhiều đỉnh thì dựng đủ bảng có thể lâu hơn cả hạn giờ
    attach_nfp(inst, root, max_s);
    attach_nfp(pr.inst, root, max_s);
  }
  if (a.check_nfp > 0) {
    rc = check_nfp(inst, a.check_nfp, a.seed) + check_nfp(pr.inst, a.check_nfp, a.seed + 1) ? 1 : 0;
    return {};
  }

  // Bước 1: các luồng dựng bản vẽ ban đầu theo những cách chia đơn khác nhau.
  std::vector<Plan> plans = make_plans(o, a.target);
  if (static_cast<int>(plans.size()) > a.plans) plans.resize(static_cast<size_t>(std::max(0, a.plans)));
  Plan whole;
  whole.block = o.sets;
  whole.rest.assign(o.sets.size(), 0);
  long long n_items = 0;
  for (const TypeInfo& t : o.info) n_items += (t.down ? 0LL : 1LL) * t.per_set * o.sets[t.size];
  const bool few = n_items <= a.few;
  std::vector<Plan> jobs;
  for (int k = 0; k < threads; ++k) {
    // Đơn ngắn: xếp thẳng cả đơn cũng tốt, nên cho cách "không lặp" nhiều luồng hơn.
    const bool direct = plans.empty() || ((est_len < 2.0 * a.target || few) && k % 2 == 1);
    jobs.push_back(direct ? whole : plans[static_cast<size_t>(few ? k / 2 : k) % plans.size()]);
  }
  // tu_do mà nhiều mảnh nhỏ thì có đơn xếp hàng hơn, có đơn xếp khối hơn cả điểm, nên chia đôi số luồng rồi lấy bản ngắn nhất.
  const int row_threads = a.hang > 0 ? a.hang : !lock && (mix.flat < 0.6 || mix.small > a.hang_small) ? 3 : 1;
  if (lock || free_nfp)
    log("mảnh lớn nằm dài: %.0f%% diện tích, mảnh nhỏ: %.0f%%, %s", 100 * mix.flat, 100 * mix.small,
        !hang ? "xếp theo khối" : row_threads == 1 ? "xếp theo hàng" : "xếp cả theo hàng lẫn theo khối");
  // Xếp theo hàng thì bước dựng đáng giá hơn bước ép cuối; càng ít mảnh nhỏ thì càng nên dành thời gian cho luyện kim.
  const bool few_small = mix.small < 0.04;
  const double build = a.build >= 0 ? a.build : many ? 0.97 : !hang ? 0.5 : few_small ? 0.8 : 0.65;
  const double row_part = a.hang_part >= 0 ? a.hang_part : few_small ? 0.8 : 0.6;
  std::atomic<bool> enough{false};  // có luồng xếp cả đơn đủ ngắn (a.dich) thì các luồng khác khỏi dựng tiếp
  Deadline dl1 = after(build * left_s(dl));
  dl1.stop = &enough;
  std::vector<Start> starts(jobs.size());
  // Các luồng xếp hàng chia thành vài nhóm, mỗi nhóm hợp tác trong một bản và để lại phần mảnh nhỏ khác nhau.
  const int groups = std::max(1, std::min(a.row_groups, threads));
  std::vector<std::shared_ptr<RowShared>> shared;
  std::vector<std::shared_ptr<RowTeam>> teams;
  std::vector<RowOpts> row_opts(static_cast<size_t>(groups), ro);
  for (int g = 0; g < groups; ++g) {
    shared.push_back(g == 0 && head ? head : share_rows());
    teams.push_back(std::make_shared<RowTeam>());
    if (g % 2) row_opts[g].rest *= 0.4;
  }
  RowOpts lane_opts = ro;
  lane_opts.lanes = lane_opts.upright = true;
  lane_opts.big = a.lane_big;
  lane_opts.lane_part = a.lane_part;
  if (many) lane_opts.plan_s = 0.06 * a.time;
  const std::shared_ptr<RowShared> lane_rows = share_rows();
  auto parallel = [&](auto&& fn) {
    std::vector<std::thread> pool;
    for (int k = 0; k < threads; ++k)
      pool.emplace_back([&, k] {
        try {
          fn(k);
        } catch (const std::exception& e) {
          std::fprintf(stderr, "luồng %d dừng: %s\n", k, e.what());
        }
      });
    for (auto& th : pool) th.join();
  };
  if (warm) {  // ép tiếp một bản có sẵn: góc đưa vào là góc tuyệt đối so với rập gốc
    Start s;
    s.items = *warm;
    for (Item& it : s.items) {
      it.pose.th = std::remainder(it.pose.th - inst.types[it.type].theta0, 2 * kPi);
      if (std::fabs(it.pose.th) < 1e-12) it.pose.th = 0;
    }
    double x0 = 0;
    const double ext = extent(inst, s.items, &x0);
    for (Item& it : s.items) it.pose.x -= x0;
    s.len = ext + 1e-6;
    starts.assign(1, s);
  } else if (!a.load_start.empty()) {
    Start s;
    load_items(o, a.load_start, s.copies, s.len, s.items);
    starts.assign(1, s);
  } else if (a.coop) starts = coop_starts(o, pr, P, a.seed, jobs, dl1, parallel);
  else if (many) {
    static const bool kTell = std::getenv("SASTAT") != nullptr;
    const std::vector<int> all = singles(counts_of(o, o.sets));
    DraftPool::Setup s;
    s.lanes = lane_opts;
    s.rows[0] = s.rows[1] = ro;
    s.rows[1].upright = true;
    s.seed = a.seed * 1000003ULL;
    s.lane_s = a.lane_s > 0 ? a.lane_s : std::min(std::max(0.2, 0.005 * static_cast<double>(all.size())), 0.01 * a.time);
    s.fill_s = a.fill_s > 0 ? a.fill_s : std::min(6.0, 0.04 * a.time);
    s.child = a.many_child;
    s.dich = a.dich;
    s.cap_deg = tilt_cap;
    s.keep = static_cast<size_t>(threads);
    DraftPool drafts(inst, all, s);
    auto fill = [&](const Draft& d, uint64_t seed, Deadline end, double* len) {
      SearchParams Q = P;
      Q.dich = std::max(a.dich, d.len + 0.5);  // mảnh lớn chiếm đủ chiều dài đó rồi, khỏi ép thêm
      Layout L(inst, d.len + 1e-6);
      L.rebuild(d.items, d.len + 1e-6);
      Searcher S(inst, Q, seed + 11, end);
      std::vector<Item> v = fill_rest(inst, a.stack > 0 ? &pr : nullptr, false, S, Q, seed, L, d.rest, end, true, len);
      if (kTell) log("chèn (%s): %.1f -> %.1f (lần %d, luyện %d)", d.ro->lanes ? "làn" : d.ro->upright ? "hàng đứng" : "hàng nằm", d.len, v.empty() ? -1.0 : *len, d.fills + 1, d.rounds);
      return v;
    };
    auto shrink = [&](Start& x, uint64_t seed, Deadline end) {
      SearchParams Q = P;
      Q.dich = a.dich;
      Layout L(inst, x.len + 1e-6);
      L.rebuild(x.items, x.len + 1e-6);
      if (L.n_pairs() > 0) return false;
      Searcher(inst, Q, seed + 5, end).continue_strip(L);
      const double was = x.len;
      if (L.n_pairs() > 0 || L.strip > was - 0.5) return false;
      x.items = L.items;
      x.len = L.strip;
      if (kTell) log("co: %.1f -> %.1f", was, x.len);
      return true;
    };
    std::atomic<bool> ok{true};
    parallel([&](int k) {
      if (!drafts.work(dl1, fill, shrink)) ok = false;
      if (!ok || drafts.size() == 0) starts[k] = build_start(o, k % 4 < a.pairs && !pr.parts.empty() ? &pr : nullptr, P, a.seed * 1000003ULL + 17ULL * k, jobs[k], dl1);
    });
    log("%zu bản: dựng %.1f s, chèn %.1f s, luyện %.1f s, co %.1f s", drafts.size(), drafts.spent()[0], drafts.spent()[1], drafts.spent()[2], drafts.spent()[3]);
    if (kTell)
      for (int c = 0; c < 2; ++c) {
        std::string v;
        for (double x : drafts.made[c]) v += " " + std::to_string(x).substr(0, 6);
        log("bản %s:%s", c ? "sửa" : "mới", v.c_str());
      }
    starts.insert(starts.end(), drafts.full.begin(), drafts.full.end());
  }
  else parallel([&](int k) {
    const uint64_t seed = a.seed * 1000003ULL + 17ULL * k;
    auto by_rows = [&](Deadline d) {
      return build_start(o, a.stack > 0 && (a.stack > 1 || k % 2 == 0) ? &pr : nullptr, P, seed + 7, row_plans.empty() ? whole : row_plans[0], d, row_part, row_opts[k % groups], shared[k % groups].get(),
                         a.team && a.stack != 1 ? teams[k % groups].get() : nullptr, pool.empty() ? nullptr : &pool);
    };
    auto by_blocks = [&](Deadline d) {
      return build_start(o, k % 4 < a.pairs && !pr.parts.empty() ? &pr : nullptr, P, seed, jobs[k], d);
    };
    if (lanes && (k * 7 + 3) % 4 < a.lanes) {  // luồng 0, 1, 2, 3 vào lượt 3, 2, 1, 0
      RowOpts mine = lane_opts;
      mine.lane_style = lane_style(a, k);
      starts[k] = build_start(o, a.stack > 0 ? &pr : nullptr, P, seed + 7, whole, dl1, row_part, mine, lane_rows.get());
    } else {
      const bool rows = row_threads == 1 || (row_threads == 3 ? k % 2 == 0 : k % 4 != 3);
      starts[k] = hang && rows ? by_rows(dl1) : by_blocks(dl1);
    }
    if (!starts[k].items.empty() && starts[k].len <= a.dich) enough = true;
  });
  std::sort(starts.begin(), starts.end(), [](const Start& x, const Start& y) { return x.len < y.len; });
  for (const Start& s : starts) log("khối x%d: dài %.1f, độ phủ %.2f%%", s.copies, s.len, 100 * total / inst.W / s.len);
  if (!a.save_start.empty() && !starts.empty()) save_items(o, a.save_start, starts[0].copies, starts[0].len, starts[0].items);
  if (starts.empty() || starts[0].items.empty()) throw std::runtime_error("không dựng được bản vẽ");

  // Nén LP các bản đứng đầu, mỗi luồng một bản, rồi xếp lại theo chiều dài.
  const bool lp = free_nfp && a.lp > 0;
  double lp_secs = 0;  // lượt có xoay gần nhất mất chừng này giây
  auto press_lp = [&](bool rotate, double most) {
    const auto t1 = Clock::now();
    const Deadline end = after(std::min(most, left_s(dl)));
    const double was = starts[0].len;
    parallel([&](int k) {
      if (k >= static_cast<int>(starts.size()) || starts[k].items.empty() || starts[k].len > 1.02 * was) return;
      Layout L(inst, starts[k].len + 1e-6);
      L.rebuild(starts[k].items, starts[k].len + 1e-6);
      NenLpParams q;
      q.rotate = rotate;
      q.cap_deg = tilt_cap;
      q.goal = a.dich;
      if (L.n_pairs() > 0 || !nen_lp(L, q, end)) return;
      starts[k].items = L.items;
      starts[k].len = L.strip;
    });
    std::sort(starts.begin(), starts.end(), [](const Start& x, const Start& y) { return x.len < y.len; });
    const double secs = std::chrono::duration<double>(Clock::now() - t1).count();
    if (rotate) lp_secs = secs;
    log("nén LP %s: %.1f -> %.1f (%.2f%%), %.2f s", rotate ? "có xoay" : "chỉ dời", was, starts[0].len, 100 * (starts[0].len / was - 1), secs);
  };
  if (a.only_lp) {
    press_lp(false, left_s(dl));
    press_lp(true, left_s(dl));
    std::vector<Item> x = press_exact(inst, starts[0].items, pp, P, tilt_cap, a.step_mm, a.seed, 1, het, true, a.dich);
    if (!x.empty()) return {x, starts[0].items};
    return {starts[0].items};
  }
  if (lp) press_lp(false, 0.1 * a.time);

  // Bước 2: mọi luồng cùng ép ngắn cả bản vẽ, luôn chia sẻ bản tốt nhất.
  // Ép 20 giây từ cùng xuất phát: +0,18 +- 0,08 điểm; chạy cả lượt 75 giây, 8 luồng: 0,00 +- 0,06 (không thấy lợi).
  const double win = a.win >= 0 ? a.win : many ? 0.5 : (free_nfp ? 0.7 : lock ? 0.5 : 0.0);
  // Mỗi luồng ép một đoạn của cùng một bản vẽ trong `secs` giây; kết quả đứng đầu danh sách `starts`.
  auto press_windows = [&](const SearchParams& Q, double secs, uint64_t salt) {
    Marker M;
    M.items = starts[0].items;
    M.strip = starts[0].len + 1e-6;
    M.goal = a.dich;
    M.ver.assign(M.items.size(), 0);
    M.busy.assign(M.items.size(), 0);
    double longest = 0;
    Placed g;
    for (const Item& it : M.items) {
      transform_shape(inst.types[it.type], it.pose, g);
      longest = std::max(longest, g.box.x1 - g.box.x0);
    }
    const Deadline dw = after(secs);
    parallel([&](int k) {
      window_worker(inst, Q, a.seed * salt + 97ULL * k, dw, a.win_lo * longest, a.win_hi * longest, a.step_mm, a.win_end, M);
    });
    log("ép từng đoạn: %d lượt, %d thành công, %d bỏ vì trùng, rút %.1f mm, còn %.1f (%.2f%%)", M.tries, M.wins, M.stale,
        M.gain, M.strip, 100 * total / inst.W / M.strip);
    Start s;
    s.items = M.items;
    s.len = M.strip;
    starts.insert(starts.begin(), std::move(s));
  };
  SearchParams Qw = P;
  Qw.pool_tries = a.win_pool;
  Qw.sep_no_improve = a.win_ni;
  Qw.sep_strikes = a.win_strikes;
  Qw.nen = a.win_nen;
  if (o.dir == Dir::TuDo && a.win_rot) Qw.free_rotation = true;
  const int rounds = many ? 1 : lp ? a.win_rounds : 1;
  const double win_secs = win * left_s(dl) / rounds;
  for (int r = 0; r < rounds && win > 0; ++r) {
    press_windows(Qw, win_secs, 6151ULL + 977ULL * r);
    if (lp) press_lp(false, 0.1 * a.time);
  }
  if (lp) press_lp(true, 0.15 * a.time);
  if (a.win2 > 0) {  // nén cả bản vẽ có xoay nhẹ, rồi ép tiếp từng đoạn có xoay
    const double secs = a.win2 * left_s(dl);
    const Deadline d2 = after(secs);
    Layout L(inst, starts[0].len + 1e-6);
    L.rebuild(starts[0].items, starts[0].len + 1e-6);
    NenParams np;
    np.rotate = o.dir == Dir::TuDo;
    np.cap_deg = tilt_cap;
    if (!lp && L.n_pairs() == 0 && nen_xoay(L, np, after(0.3 * secs))) {
      Start s;
      s.items = L.items;
      s.len = L.strip;
      starts.insert(starts.begin(), std::move(s));
    }
    log("nén cả bản vẽ: còn %.1f (%.2f%%)", starts[0].len, 100 * total / inst.W / starts[0].len);
    SearchParams Q = Qw;
    if (o.dir == Dir::TuDo) Q.nen_cap_deg = tilt_cap;
    Q.nen = std::max(Q.nen, 3);
    press_windows(Q, left_s(d2), 7877ULL);
  }
  TileShared sh;
  // Chừa giờ cho lượt nén LP cuối, và nếu đã sát đích thì cho lượt nén theo hình gốc (nhiều đỉnh hơn nên lâu hơn).
  const auto close = [&] { return lp && a.dich > 0 && starts[0].len <= 1.004 * a.dich; };
  const double spare = close() ? 4 * lp_secs : 0;
  const Deadline dl2 = lp ? after(left_s(dl) - std::min(1.3 * lp_secs + spare, 0.15 * a.time)) : dl;
  parallel([&](int k) {
    const Start& s = starts[0];
    SearchParams Q = P;
    Q.shrink_min = a.step_mm / s.len;
    Q.shrink_init = std::max(8.0 * a.step_mm, 0.002 * s.len) / s.len;
    Q.ruin_lns = k % 2 == 1;
    if (free_nfp) Q.nen_cap_deg = tilt_cap;  // bước cuối mới cho nén có xoay
    Q.dich = a.dich;
    Layout L(inst, s.len);
    L.rebuild(s.items, s.len);
    Searcher S(inst, Q, a.seed * 7919ULL + 31ULL * k + 5, dl2);
    if (L.n_pairs() > 0 && !S.separate(L)) return;
    S.continue_strip(L, &sh);
    log("luồng %d: %lld phép thử, %lld lần gỡ chồng (%lld được)", k, S.stats().evals, S.stats().seps, S.stats().sep_ok);
  });

  if (!sh.best_items.empty() && (!lp || sh.best_strip < starts[0].len)) {
    Start s;
    s.items = sh.best_items;
    s.len = sh.best_strip;
    starts.insert(starts.begin(), std::move(s));
  }
  if (lp) press_lp(true, close() ? 0.4 * left_s(dl) : left_s(dl));

  std::vector<std::vector<Item>> cands;
  for (const Start& s : starts) cands.push_back(s.items);
  if (close() && starts[0].len > a.dich) {  // còn thiếu vài mm: nén tiếp theo hình gốc, vừa đích thì mới dùng
    std::vector<Item> x = press_exact(inst, starts[0].items, pp, P, tilt_cap, a.step_mm, a.seed, 1, het, true, a.dich);
    const double len = x.empty() ? starts[0].len : extent(inst, x);
    log("nén LP theo hình gốc: %.2f -> %.2f", starts[0].len, len);
    if (len <= a.dich) cands.insert(cands.begin(), std::move(x));
  }
  if (sat > 0 && !cands.empty()) {
    std::vector<Item> x = press_exact(inst, cands[0], pp, P, tilt_cap, a.step_mm, a.seed, threads, het);
    if (!x.empty()) {
      log("ép sát theo hình gốc: %.2f -> %.2f", extent(inst, cands[0]), extent(inst, x));
      cands.insert(cands.begin(), std::move(x));
    }
  }
  return cands;
}

int run(const std::string& in, const std::string& out, const Opts& a) {
  const auto t0 = Clock::now();
  const Deadline dl = after(a.time - std::min(2.0, 0.05 * a.time));
  auto log = [&](const char* fmt, auto... v) {
    if (a.quiet) return;
    std::fprintf(stderr, "[%6.1fs] ", std::chrono::duration<double>(Clock::now() - t0).count());
    std::fprintf(stderr, fmt, v...);
    std::fputc('\n', stderr);
  };
  Order o = load_order(in);
  Instance& inst = o.inst;
  double total = 0;
  int rc = -1;
  std::vector<std::vector<Item>> cands = search_order(o, a, nullptr, total, rc);
  if (rc >= 0) return rc;
  for (std::vector<Item>& c : cands) {
    if (c.empty()) continue;
    const double len = settle(inst, c);
    if (len <= 0) {
      std::fprintf(stderr, "bản vẽ không qua kiểm tra chính xác, dùng bản kế tiếp\n");
      continue;
    }
    const double secs = std::chrono::duration<double>(Clock::now() - t0).count();
    log("xong: dài %.1f mm, độ phủ %.2f%%%s", len, 100 * total / inst.W / len,
        o.max_L > 0 && len > o.max_L ? " (VƯỢT max_L)" : "");
    write_order(out, o, c, len, total, secs);
    if (!a.save_best.empty()) {  // dời theo hình dùng khi tìm kiếm, để lần sau nạp lại không chạm mép
      double x0 = 0;
      const double ext = extent(inst, c, &x0);
      for (Item& it : c) it.pose.x -= x0;
      save_items(o, a.save_best, 1, ext + 1e-6, c);
    }
    return 0;
  }
  throw std::runtime_error("không có bản vẽ hợp lệ");
}

}  // namespace

int so_do_main(int argc, char** argv) {
  if (!full_speed()) std::fprintf(stderr, "Lưu ý: Windows có thể đang giảm tốc độ tiến trình này\n");
  std::string in, out;
  Opts a;
  for (int i = 1; i < argc; ++i) {
    const std::string k = argv[i];
    auto val = [&] { return i + 1 < argc ? argv[++i] : "0"; };
    if (k == "--time") a.time = std::atof(val());
    else if (k == "--threads") a.threads = std::atoi(val());
    else if (k == "--seed") a.seed = std::strtoull(val(), nullptr, 10);
    else if (k == "--max-tilt") a.max_tilt = std::atof(val());
    else if (k == "--build") a.build = std::atof(val());
    else if (k == "--target") a.target = std::atof(val());
    else if (k == "--step") a.step_mm = std::atof(val());
    else if (k == "--sat") a.sat = std::atof(val());
    else if (k == "--nen") a.nen = std::atoi(val());
    else if (k == "--save-start") a.save_start = val();
    else if (k == "--load-start") a.load_start = val();
    else if (k == "--save-best") a.save_best = val();
    else if (k == "--win") a.win = std::atof(val());
    else if (k == "--win-lo") a.win_lo = std::atof(val());
    else if (k == "--win-hi") a.win_hi = std::atof(val());
    else if (k == "--win-dau") a.win_end = std::atof(val());
    else if (k == "--win-ni") a.win_ni = std::atoi(val());
    else if (k == "--win-strikes") a.win_strikes = std::atoi(val());
    else if (k == "--chong") a.stack = std::atoi(val());
    else if (k == "--chong-hang") a.stack_rows = std::atoi(val());
    else if (k == "--lan") a.lanes = std::atoi(val());
    else if (k == "--lan-bo") a.lane_mix = std::atoi(val());
    else if (k == "--lan-nho") a.lane_big = std::atof(val());
    else if (k == "--lan-phan") a.lane_part = std::atof(val());
    else if (k == "--nhieu") a.many = std::atoi(val());
    else if (k == "--nhieu-lan") a.lane_s = std::atof(val());
    else if (k == "--nhieu-chen") a.fill_s = std::atof(val());
    else if (k == "--nhieu-con") a.many_child = std::atof(val());
    else if (k == "--don") a.don = std::atof(val());
    else if (k == "--ghep-manh") a.pairs = std::atoi(val());
    else if (k == "--win-pool") a.win_pool = std::atoi(val());
    else if (k == "--coop") a.coop = std::atoi(val());
    else if (k == "--ni") a.ni = std::atoi(val());
    else if (k == "--nfp") a.nfp = std::atoi(val());
    else if (k == "--thu-nfp") a.check_nfp = std::atoi(val());
    else if (k == "--quet") a.scan = std::atoi(val());
    else if (k == "--phat-can") a.root = std::atoi(val());
    else if (k == "--hang") a.hang = std::atoi(val());
    else if (k == "--hang-dai") a.hang_len = std::atof(val());
    else if (k == "--hang-nho") a.hang_small = std::atof(val());
    else if (k == "--hang-phan") a.hang_part = std::atof(val());
    else if (k == "--hang-nhom") a.row_groups = std::atoi(val());
    else if (k == "--chen-nhom") a.team = std::atoi(val());
    else if (k == "--hang-lon") a.ro.big = std::atof(val());
    else if (k == "--hang-dung") a.upright = std::atoi(val()), a.ro.upright = a.upright > 0;
    else if (k == "--hang-thu") a.try_part = std::atof(val());
    else if (k == "--hang-cao") a.ro.tall = std::atof(val());
    else if (k == "--hang-du") a.ro.rest = std::atof(val());
    else if (k == "--hang-manh") a.ro.slim = std::atof(val());
    else if (k == "--hang-nhin") a.ro.look = std::atoi(val());
    else if (k == "--chi-hang") a.probe_rows = std::atof(val());
    else if (k == "--td-nfp") a.free_nfp = std::atoi(val());
    else if (k == "--td-90") a.rot_min = std::atof(val());
    else if (k == "--win-xoay") a.win_rot = std::atoi(val());
    else if (k == "--win-nen") a.win_nen = std::atoi(val());
    else if (k == "--win2") a.win2 = std::atof(val());
    else if (k == "--doi-kep") a.swap_trapped = std::atoi(val());
    else if (k == "--quet-top") a.scan_top = std::atoi(val());
    else if (k == "--quet-gan") a.scan_near = std::atoi(val());
    else if (k == "--it-manh") a.few = std::atoi(val());
    else if (k == "--plans") a.plans = std::atoi(val());
    else if (k == "--max-dinh") a.max_verts = std::atoi(val());
    else if (k == "--nen-lp") a.lp = std::atoi(val());
    else if (k == "--win-vong") a.win_rounds = std::max(1, std::atoi(val()));
    else if (k == "--chi-nen") a.only_lp = std::atoi(val()) != 0;
    else if (k == "--quiet") a.quiet = true;
    else if (in.empty()) in = k;
    else if (out.empty()) out = k;
    else {
      std::fprintf(stderr, "tham số lạ: %s\n", k.c_str());
      return 2;
    }
  }
  if (in.empty() || out.empty() || !(a.time > 0)) {
    std::fprintf(stderr, "Cách dùng: nest so-do <don.json> <ra.json> [--time S] [--threads N] [--seed K] [--quiet]\n");
    return 2;
  }
  try {
    return run(in, out, a);
  } catch (const std::exception& e) {
    std::fprintf(stderr, "lỗi: %s\n", e.what());
    return 1;
  }
}

bool pack_block(const Instance& thi, int k, double giay, int luong, uint64_t seed, double max_tilt,
                const std::vector<Item>* tu_ban_cu, std::vector<Item>& ra, double& dai, double sat, double dai_khoi, double dich, int lan, bool lp, bool nhieu) {
  Order o;
  o.dir = Dir::TuDo;
  o.inst.W = thi.W;
  o.names.push_back("A");
  o.sets.push_back(k);
  for (const PieceType& src : thi.types) {
    PieceType t;
    t.id = src.id;
    t.qty = src.qty;
    t.circle = src.circle;
    t.radius = src.radius;
    t.orig = src.orig;
    t.rots = 0;
    o.info.push_back({0, src.qty, false});
    o.inst.types.push_back(std::move(t));
  }
  Opts a;
  a.time = giay;
  a.threads = luong;
  a.seed = seed;
  a.quiet = true;
  a.max_tilt = max_tilt;
  a.max_verts = 96;
  a.sat = sat;
  if (dai_khoi > 0) a.target = dai_khoi;
  a.dich = dich;
  a.lanes = lan;
  a.lp = lp;
  a.many = nhieu;
  std::vector<Item> warm;
  if (tu_ban_cu) {
    warm = *tu_ban_cu;
    for (Item& it : warm) it.pose.th += thi.types[it.type].theta0;
  }
  double total = 0;
  int rc = -1;
  std::vector<std::vector<Item>> cands = search_order(o, a, tu_ban_cu ? &warm : nullptr, total, rc);
  for (std::vector<Item>& c : cands) {
    if (c.empty()) continue;
    const double len = settle(o.inst, c);
    if (len <= 0) continue;
    for (Item& it : c) it.pose.th = std::remainder(it.pose.th + o.inst.types[it.type].theta0 - thi.types[it.type].theta0, 2 * kPi);
    ra = std::move(c);
    dai = len;
    return true;
  }
  return false;
}
