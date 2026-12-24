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

#include "hang.hpp"
#include "json.hpp"
#include "learned.hpp"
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

// Xoay tự do: góc gốc của mảnh là góc mà lưới hàng xuôi xen hàng ngược của chính nó phủ dày nhất (khung bao nhỏ nhất hụt 1,4 điểm).
// Các cỡ của cùng một mảnh dùng chung một góc để còn lồng được vào nhau. Mảnh nhỏ hơn `least` lần mảnh lớn nhất giữ góc khung bao.
void set_nest_angles(Instance& inst, double least) {
  double amax = 0;
  std::map<std::string, std::vector<size_t>> groups;
  for (size_t t = 0; t < inst.types.size(); ++t) {
    const PieceType& p = inst.types[t];
    if (p.circle) continue;
    amax = std::max(amax, std::fabs(signed_area(p.orig)));
    groups[p.id].push_back(t);
  }
  for (const auto& [id, ts] : groups) {
    double big = 0;
    for (size_t t : ts) big = std::max(big, std::fabs(signed_area(inst.types[t].orig)));
    if (big < least * amax) continue;
    const double mid = outline_mbr_angle(inst.types[ts[0]].orig);
    auto cost = [&](double th) {  // nghiêng khỏi khung bao thì khó xếp cạnh loại khác và sát mép: mỗi độ tính thêm 0,1%
      double s = 0;
      for (size_t t : ts) s += row_cell(inst.types[t].orig, th);
      return s * (1.0 + 0.001 * axis_deviation(th - mid) * 180.0 / kPi);
    };
    constexpr double deg = kPi / 180.0;
    double best = mid, least_cost = cost(mid);
    auto see = [&](double th) {
      const double c = cost(th);
      if (c < least_cost) {
        least_cost = c;
        best = th;
      }
    };
    double w, h;
    outline_box(inst.types[ts[0]].orig, mid, w, h);
    const bool round = w < 1.8 * h;  // mảnh gần vuông thì thử mọi góc
    for (int k = round ? -45 : -14; k <= (round ? 134 : 14); ++k)
      if (k) see(mid + k * deg);
    const double at = best;
    for (double d : {-0.5, 0.5}) see(at + d * deg);
    const double from = cost(mid);
    if (least_cost < 0.997 * from)
      for (size_t t : ts) inst.types[t].base_angle = best;
    if (std::getenv("GOC")) std::fprintf(stderr, "góc %s: khung bao %.1f độ, lệch %+.1f độ, ô %.1f%% -> %.1f%%\n", id.c_str(), mid / deg, (best - mid) / deg, 100 * [&] { double z = 0; for (size_t t : ts) z += std::fabs(signed_area(inst.types[t].orig)); return z; }() / from, 100 * [&] { double z = 0; for (size_t t : ts) z += std::fabs(signed_area(inst.types[t].orig)); return z; }() / least_cost);
  }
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
double left_s(const Deadline& d) { return std::chrono::duration<double>(d.t - Clock::now()).count(); }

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
    Searcher S(pr->inst, Pg, seed, after(0.75 * left_s(dl)));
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

// Xếp thẳng số mảnh cnt theo hàng: mảnh lớn xếp hàng bằng luyện kim (hang.hpp), rồi đặt mảnh nhỏ vào chỗ trống và
// ép ngắn. Rỗng nếu đơn không có mảnh nằm ngang.
std::vector<Item> pack_rows(const Instance& inst, const Pairing* pr, const SearchParams& P, uint64_t seed, const std::vector<int>& cnt,
                            Deadline dl, double part, const RowOpts& ro, RowShared* sh, double* len) {
  const RowStack R = stack_rows(inst, singles(cnt), seed, after(part * left_s(dl)), ro, sh);
  Layout L(inst, 2 * inst.L);
  if (R.items.empty()) return {};
  // Bảng độ cao của luyện kim đã chừa khe nên thường không còn gì chồng nhau; có thì gỡ ngay ở chiều dài đó, không được thì giãn dần.
  Searcher S(inst, P, seed + 11, dl);
  bool ok = false;
  for (double g : {1.0, 1.001, 1.004, 1.01, 1.03}) {
    std::vector<Item> its = R.items;
    for (Item& it : its) it.pose.x *= g;
    L.rebuild(its, R.len * g);
    if ((ok = S.separate(L))) break;
  }
  if (!ok) return {};
  const double fill = (ro.flip ? 0.84 : 0.80) + 0.001 * static_cast<double>(seed % 13);  // mỗi luồng thử độ phủ hơi khác nhau
  if (pr && pr->has_spoon) {  // mảnh cong (đáp túi, moi quần...) chèn theo từng chồng lồng khít, rồi tách ra ép tiếp
    std::vector<int> left(static_cast<size_t>(pr->n_orig), 0);
    for (int t : R.rest) ++left[t];
    SearchParams Pg = P;
    Pg.nen = 0;
    Searcher G(pr->inst, Pg, seed + 13, after(0.45 * left_s(dl)));
    Layout LP(pr->inst, L.strip);
    LP.rebuild(L.items, L.strip);
    G.complete_strip(LP, paired(*pr, left, 0), fill);
    L.rebuild(expand_pairs(*pr, LP.items), LP.strip);
    if (S.separate(L)) S.continue_strip(L);
  } else {
    S.complete_strip(L, R.rest, fill);
  }
  if (L.n_pairs() > 0) return {};
  *len = L.max_x() + kEdge;
  if (std::getenv("SASTAT")) std::fprintf(stderr, "hàng %.1f, thêm %zu mảnh nhỏ: %.1f\n", R.len, R.rest.size(), *len);
  return L.items;
}

struct Start {
  std::vector<Item> items;
  double len = std::numeric_limits<double>::infinity();
  int copies = 0;
};

// Khối tuần hoàn của plan rồi lặp lại và nối phần dư thành bản vẽ đầy đủ.
Start build_start(const Order& o, const Pairing* pr, const SearchParams& P, uint64_t seed, const Plan& pl, Deadline dl,
                  double rows = 0.0, const RowOpts& ro = {}, RowShared* sh = nullptr) {  // rows > 0: xếp theo hàng, luyện kim dùng phần thời gian này
  const Instance& inst = o.inst;
  Start st;
  st.copies = pl.copies;
  const uint64_t variant = seed % 3;
  if (pl.copies <= 1) {
    if (rows > 0) st.items = pack_rows(inst, pr, P, seed, counts_of(o, pl.block), dl, rows, ro, sh, &st.len);
    if (st.items.empty()) st.items = pack_straight(inst, pr, P, seed, counts_of(o, pl.block), dl, variant, &st.len);
    return st;
  }
  const double rest_area = area_of(o, pl.rest);
  const double t_rest = rest_area > 0 ? 0.2 * left_s(dl) : 0.0;
  const Deadline dl_block = after(left_s(dl) - t_rest);
  double len = 0;
  std::vector<Item> b;
  const Deadline dl_b = after(0.5 * left_s(dl_block));
  if (rows > 0) b = pack_rows(inst, pr, P, seed, counts_of(o, pl.block), dl_b, rows, ro, sh, &len);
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

void write_order(const std::string& path, const Order& o, const std::vector<Item>& items, double len, double area,
                 double secs) {
  // Chia mảnh về bộ: loại xuôi cho các bộ 1..u, loại ngược cho các bộ còn lại của cỡ đó.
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

// Bản vẽ chung cho bước "mỗi luồng ép một đoạn". Các đoạn ở xa nhau không ảnh hưởng nhau, nên phần rút được
// của các luồng cộng dồn. Khi ghi kết quả: nếu mảnh liên quan đã bị luồng khác đổi thì bỏ kết quả đó.
struct Marker {
  std::mutex m;
  std::vector<Item> items;
  std::vector<int> ver;        // tăng khi mảnh bị xếp lại (không tính dồn nguyên khối)
  std::vector<char> busy;      // mảnh đang được một luồng dùng
  double strip = 0;
  int tries = 0, wins = 0, stale = 0;
  double gain = 0;
};

void window_worker(const Instance& inst, const SearchParams& P, uint64_t seed, Deadline dl, double w_lo, double w_hi,
                   double min_step, double p_end, Marker& M) {
  Rng rng(seed * 0x9E3779B97F4A7C15ULL + 11);
  const SearchParams& Q = P;
  Placed g;
  uint64_t round = 0;
  while (!dl.expired()) {
    std::vector<int> id;    // mảnh của bản vẽ con
    std::vector<char> fix, side(1);
    std::vector<Item> sub, snap;
    std::vector<int> ver;
    double x_lo = 0, x_hi = 0;
    {  // chọn đoạn, tránh đoạn luồng khác đang giữ nếu được
      std::lock_guard<std::mutex> lk(M.m);
      const size_t n = M.items.size();
      std::vector<Box> box(n);
      for (size_t i = 0; i < n; ++i) {
        transform_shape(inst.types[M.items[i].type], M.items[i].pose, g);
        box[i] = g.box;
      }
      for (int t = 0; t < 30; ++t) {
        const double w = std::min(M.strip, w_lo + rng.uni() * (w_hi - w_lo));
        double a = std::clamp(rng.uni() * (M.strip + w) - w, 0.0, M.strip - w);
        if (rng.uni() < p_end) a = rng.uni() < 0.5 ? 0.0 : M.strip - w;  // hai đầu bản vẽ thường thưa nhất
        const double b = a + w;
        side.assign(n, 0);
        double w0 = 1e300, w1 = -1e300;
        for (size_t i = 0; i < n; ++i) {
          const double c = 0.5 * (box[i].x0 + box[i].x1);
          // sát mép bản vẽ thì lấy hết tới mép, để đoạn chạm được vào mép vải
          side[i] = c < a && a > 1.0 ? 1 : (c > b && b < M.strip - 1.0 ? 2 : 0);
          if (side[i] == 0) {
            w0 = std::min(w0, box[i].x0);
            w1 = std::max(w1, box[i].x1);
          }
        }
        if (w1 <= w0) continue;
        const double pad = 0.15 * w_lo;
        x_lo = a > 1.0 ? std::max(0.0, w0 - pad) : 0.0;
        x_hi = b < M.strip - 1.0 ? std::min(M.strip, w1 + pad) : M.strip;
        double r0 = 1e300, l1 = -1e300;  // mảnh trái/phải có thể chạm nhau trực tiếp cũng phải có mặt
        for (size_t i = 0; i < n; ++i) {
          if (side[i] == 2) r0 = std::min(r0, box[i].x0);
          if (side[i] == 1) l1 = std::max(l1, box[i].x1);
        }
        const double slack = 0.1 * w_lo;
        id.clear();
        bool taken = false;
        for (size_t i = 0; i < n; ++i) {
          const bool in = side[i] == 0 || (side[i] == 1 && box[i].x1 > std::min(x_lo, r0 - slack)) ||
                          (side[i] == 2 && box[i].x0 < std::max(x_hi, l1 + slack));
          if (!in) continue;
          id.push_back(static_cast<int>(i));
          taken = taken || M.busy[i];
        }
        if (!taken) break;
      }
      for (int i : id) {
        Item it = M.items[i];
        snap.push_back(it);
        it.pose.x -= x_lo;
        sub.push_back(it);
        fix.push_back(side[i]);
        ver.push_back(M.ver[i]);
        ++M.busy[i];
      }
      ++M.tries;
    }
    Searcher S(inst, Q, seed + 7919ULL * ++round, dl);
    Layout T(inst, x_hi - x_lo);
    T.rebuild(sub, x_hi - x_lo);
    const double gain = T.n_pairs() == 0 ? S.shrink_window(T, fix, 4.0 * min_step, min_step, 1) : 0.0;
    {
      std::lock_guard<std::mutex> lk(M.m);
      for (int i : id) --M.busy[i];
      if (gain <= 0) continue;
      // các mảnh liên quan phải còn nguyên bố cục, chỉ được dồn cùng một đoạn dx
      const double dx = M.items[id[0]].pose.x - snap[0].pose.x;
      bool fresh = true;
      for (size_t k = 0; k < id.size() && fresh; ++k)
        fresh = M.ver[id[k]] == ver[k] && std::fabs(M.items[id[k]].pose.x - snap[k].pose.x - dx) < 1e-9;
      if (!fresh) {
        ++M.stale;
        continue;
      }
      std::vector<Item> next = M.items;
      for (size_t i = 0; i < next.size(); ++i)
        if (side[i] == 2) next[i].pose.x -= gain;
      for (size_t k = 0; k < id.size(); ++k)
        if (fix[k] == 0) {
          next[id[k]].pose = T.items[k].pose;
          next[id[k]].pose.x += x_lo + dx;
        }
      Layout C(inst, M.strip - gain);
      C.rebuild(next, M.strip - gain);
      if (C.n_pairs() > 0) {
        ++M.stale;
        continue;
      }
      M.items = std::move(next);
      M.strip -= gain;
      M.gain += gain;
      ++M.wins;
      for (size_t k = 0; k < id.size(); ++k)
        if (fix[k] == 0) ++M.ver[id[k]];
    }
  }
}

struct TuckStats {
  std::atomic<long long> tries{0}, near{0}, qp{0}, ok{0}, stale{0};
  std::atomic<long long> us{0}, area{0};
};

// Nhét: nhấc một mảnh nhỏ ở phía đuôi, tìm chỗ "gần vừa" ở phía trong, rồi dời đồng loạt các mảnh quanh đó (QP) để lấy đủ chỗ.
// Gỡ chồng từng mảnh không làm được việc này vì phải đẩy cả chuỗi mảnh lớn cùng lúc. Chiều dài bản vẽ giữ nguyên.
void tuck_worker(const Instance& inst, uint64_t seed, Deadline dl, double small_area, double reach, double depth, double tail, Marker& M, TuckStats& st) {
  Rng rng(seed * 0x9E3779B97F4A7C15ULL + 77);
  Placed g, cand;
  std::vector<Item> items, rest;
  std::vector<int> ver, pick;
  std::vector<Box> box;
  while (!dl.expired()) {
    double strip;
    {
      std::lock_guard<std::mutex> lk(M.m);
      items = M.items;
      ver = M.ver;
      strip = M.strip;
    }
    const int n = static_cast<int>(items.size());
    box.resize(items.size());
    pick.clear();
    for (int i = 0; i < n; ++i) {
      const PieceType& t = inst.types[items[i].type];
      transform_shape(t, items[i].pose, g);
      box[i] = g.box;
      if (t.area < small_area && !t.circle && box[i].x1 > strip - tail) pick.push_back(i);
    }
    if (pick.empty()) return;
    const int who = pick[rng.below(pick.size())];
    const PieceType& t = inst.types[items[who].type];
    rest.clear();
    for (int i = 0; i < n; ++i)
      if (i != who) rest.push_back(items[i]);
    Layout B(inst, strip);
    B.rebuild(rest, strip);
    st.tries++;
    struct Spot {
      double c;
      Pose p;
    };
    std::vector<Spot> spots;
    const double x_end = std::min(box[who].x0 - 20.0, strip - 0.8 * tail);  // chỗ mới phải ra khỏi đuôi
    double at[8];
    for (int k = 0; k < 10 && !dl.expired(); ++k) {
      double u = rng.uni() * (t.rot_w[0] * t.fit_axis[0] + t.rot_w[1] * t.fit_axis[1] + t.rot_w[2] * t.fit_axis[2] + t.rot_w[3] * t.fit_axis[3]);
      int rot = -1;
      for (int r = 0; r < 4; ++r) {
        if (!t.fit_axis[r]) continue;
        rot = r;
        if ((u -= t.rot_w[r]) < 0) break;
      }
      if (rot < 0 || !t.axis[rot].nfp) return;
      const AxisTemplate& tm = t.axis[rot];
      const double x0 = kEdge - tm.box.x0, x1 = x_end - tm.box.x1, y0 = kEdge - tm.box.y0, y1 = inst.W - kEdge - tm.box.y1;
      if (x1 <= x0 || y1 <= y0) break;
      const int axis = k & 1;
      const double fixed = axis == 0 ? y0 + rng.uni() * (y1 - y0) : x0 + rng.uni() * (x1 - x0);
      const int got = B.line_minima(-1, tm, axis, fixed, axis == 0 ? x0 : y0, axis == 0 ? x1 : y1, at, 3);
      for (int m = 0; m < got; ++m) {
        Spot s{0, {rot * kPi / 2, axis == 0 ? at[m] : fixed, axis == 0 ? fixed : at[m]}};
        transform_axis(t, rot, s.p.x, s.p.y, cand);
        s.c = B.eval(-1, cand, 1e300);
        spots.push_back(s);
      }
    }
    if (spots.empty()) continue;
    std::sort(spots.begin(), spots.end(), [](const Spot& a, const Spot& b) { return a.c < b.c; });
    if (spots.size() > 3) spots.resize(3);
    for (Spot& s : spots) {  // tinh chỉnh từng trục
      const int rot = static_cast<int>(std::lround(s.p.th / (kPi / 2))) & 3;
      for (double d = 16; d > 0.4 && s.c > 0; d *= 0.5)
        for (int q = 0; q < 4; ++q) {
          const Pose p{s.p.th, s.p.x + (q == 0 ? d : q == 1 ? -d : 0), s.p.y + (q == 2 ? d : q == 3 ? -d : 0)};
          transform_axis(t, rot, p.x, p.y, cand);
          if (cand.box.x0 < kEdge || cand.box.x1 > x_end || cand.box.y0 < kEdge || cand.box.y1 > inst.W - kEdge) continue;
          const double c = B.eval(-1, cand, s.c);
          if (c < s.c) s = {c, p};
        }
    }
    std::sort(spots.begin(), spots.end(), [](const Spot& a, const Spot& b) { return a.c < b.c; });
    const Spot& s = spots[0];
    transform_axis(t, static_cast<int>(std::lround(s.p.th / (kPi / 2))) & 3, s.p.x, s.p.y, cand);
    // trần: chồng hai phía, mỗi phía sâu `depth`, với mảnh to gấp chừng 8 lần
    if (s.c > 2.0 * std::sqrt(depth * 3.0 * pair_size(cand, cand))) continue;
    st.near++;
    // Bản vẽ con: mọi mảnh trong dải quanh chỗ mới được dời, các mảnh sát dải đứng yên.
    const double cx = 0.5 * (cand.box.x0 + cand.box.x1);
    std::vector<int> id;
    std::vector<char> fix;
    std::vector<Item> sub;
    for (int i = 0; i < n; ++i) {
      if (i == who) continue;
      const double c = 0.5 * (box[i].x0 + box[i].x1);
      const bool in = std::fabs(c - cx) <= reach;
      if (!in && (box[i].x1 < cx - 2.5 * reach || box[i].x0 > cx + 2.5 * reach)) continue;
      id.push_back(i);
      fix.push_back(in ? 0 : 1);
      sub.push_back(items[i]);
    }
    id.push_back(who);
    fix.push_back(0);
    sub.push_back({items[who].type, s.p});
    Layout T(inst, strip);
    T.rebuild(sub, strip);
    bool ok = T.n_pairs() == 0;
    if (!ok) {
      NenParams np;
      np.rotate = false;
      np.limit = strip + 0.05;
      np.max_it = 0;
      const auto t0 = Clock::now();
      ok = nen_xoay(T, np, dl, &fix) && T.strip <= strip + 1e-9;
      st.qp++;
      st.us += std::chrono::duration_cast<std::chrono::microseconds>(Clock::now() - t0).count();
    }
    if (!ok) continue;
    std::lock_guard<std::mutex> lk(M.m);
    bool fresh = true;
    for (int i : id) fresh = fresh && M.ver[i] == ver[i];
    std::vector<Item> next = M.items;
    for (size_t k = 0; k < id.size(); ++k)
      if (!fix[k]) next[id[k]].pose = T.items[k].pose;
    Layout C(inst, M.strip);
    if (fresh) C.rebuild(next, M.strip);
    if (!fresh || C.n_pairs() > 0) {
      st.stale++;
      continue;
    }
    M.items = std::move(next);
    for (size_t k = 0; k < id.size(); ++k)
      if (!fix[k]) ++M.ver[id[k]];
    st.ok++;
    st.area += static_cast<long long>(t.area);
  }
}

struct Opts {
  double time = 290;
  int threads = 0;
  uint64_t seed = 1;
  bool quiet = false;
  double build = -1;      // phần thời gian dựng bản vẽ ban đầu; còn lại ép cả bản vẽ (< 0: tự chọn)
  double target = 1200;   // chiều dài khối nhắm tới (mm)
  double step_mm = 1.0;   // bước ép nhỏ nhất của cả bản vẽ (mm)
  int nen = 2;            // nén đồng loạt bằng QP (nen_xoay.hpp)
  std::string save_start, load_start;  // ghi / đọc bản vẽ ban đầu, để so các cách ép trên cùng một xuất phát
  double win = -1.0;      // phần thời gian của bước ép dành cho "mỗi luồng ép một đoạn" (0: tắt; < 0: tự chọn)
  double win_lo = 1.2, win_hi = 3.0;  // bề rộng đoạn, tính theo mảnh dài nhất
  double win_end = 0.7;   // xác suất chọn đoạn ở một trong hai đầu bản vẽ
  int win_ni = 30;        // số vòng GLS không cải thiện trước khi bỏ một lần ép trong đoạn
  int win_strikes = 1;
  int win_rot = 0;        // tu_do: 1 = cho xoay liên tục khi ép từng đoạn
  int win_nen = 0;        // ép từng đoạn: 2 = gỡ chồng bằng QP khi GLS chưa gỡ hết, 3 = thêm nén QP sau mỗi lần thành công
  double win2 = 0;        // tu_do: phần thời gian (sau lượt ép đoạn đầu) để nén có xoay rồi ép từng đoạn có xoay
  double tuck = 0;        // phần thời gian còn lại dành cho mỗi vòng nhét mảnh nhỏ (0: tắt)
  int tuck_rounds = 1;
  double tuck_small = 0.12, tuck_reach = 450, tuck_depth = 20, tuck_tail = 0.15;
  int pairs = 3;          // dựng theo khối: cứ 4 luồng thì chừng này luồng bắt đầu bằng mảnh ghép (cặp, chồng)
  double don = 0.0;       // xác suất co bằng cách đặt lại các mảnh ở đuôi thay vì đẩy cả nửa phải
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
  RowOpts ro;             // xem hang.hpp (ro.flip tự đặt theo chế độ xoay)
  int upright = -1;       // tu_do: 1 dựng đứng mọi mảnh lớn khi xếp hàng, 0 không, < 0 luyện thử cả hai
  double try_part = 0.04; // phần thời gian luyện thử mỗi cách
  double probe_rows = 0;  // > 0: chỉ chạy luyện kim xếp hàng chừng này giây mỗi luồng rồi in kết quả
  double nest_angle = 0;  // tu_do: mảnh từ chừng này lần mảnh lớn nhất trở lên lấy góc gốc theo mật độ xếp lồng (0: tắt)
  int free_nfp = -1;      // tu_do: dựng và ép từng đoạn với góc khóa 0/180 theo hộp nhỏ nhất (dùng NFP), chỉ xoay nhẹ ở bước ép cuối
  double rot_min = 0.25;  // tu_do + free_nfp: chỉ giữ hai góc 90/270 khi mô hình gợi ý xoay cho chúng ít nhất chừng này
  int swap_trapped = 0;   // 1: đổi chỗ hai mảnh lớn thì dời theo các mảnh nhỏ bị đè
  int coop = 0;           // 1: thử nhanh nhiều khối rồi dồn luồng vào vài khối tốt nhất
  int plans = 2;          // số cách chia đơn được thử ở bước dựng khối
};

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
  const double total = area_of(o, o.sets);
  inst.L = 2.0 * total / inst.W + 4.0 * widest;  // tấm "đủ dài" cho lúc tìm kiếm

  PrepParams pp;
  SearchParams P;
  apply_config(config_index("fine"), pp, P);
  P.nen = a.nen;
  P.sep_no_improve = a.ni;
  P.don = a.don;
  {  // THU NGHIEM: núm GLS qua biến môi trường, sẽ xóa
    auto env = [](const char* k, double d) { const char* v = std::getenv(k); return v && *v ? std::atof(v) : d; };
    P.sep_no_improve = static_cast<int>(env("GLS_NI", P.sep_no_improve));
    P.sep_strikes = static_cast<int>(env("GLS_STRIKES", P.sep_strikes));
    P.pool_tries = static_cast<int>(env("GLS_POOL", P.pool_tries));
    P.shrink_init = env("GLS_SHI", P.shrink_init);
    P.shrink_min = env("GLS_SHM", P.shrink_min);
    P.max_fails = static_cast<int>(env("GLS_FAILS", P.max_fails));
    P.w_low = env("GLS_WL", P.w_low);
    P.refine_coarse = env("GLS_RC", P.refine_coarse);
    P.refine_min = env("GLS_RM", P.refine_min);
    P.refine_init = env("GLS_RI", P.refine_init);
    P.refine_cut = env("GLS_RK", P.refine_cut);
    P.refine_grow = env("GLS_RG", P.refine_grow);
    P.disrupt_every = static_cast<int>(env("GLS_DE", P.disrupt_every));
    P.nen_wait = static_cast<int>(env("GLS_NW", P.nen_wait));
    P.w_high = env("GLS_WH", P.w_high);
    P.w_decay = env("GLS_WD", P.w_decay);
    P.trace = env("GLS_TRACE", 0) > 0;
    std::fprintf(stderr, "GLS ni %d strikes %d pool %d shi %g shm %g fails %d w %g %g %g box %d foc %d\n", P.sep_no_improve, P.sep_strikes, P.pool_tries, P.shrink_init, P.shrink_min, P.max_fails, P.w_low, P.w_high, P.w_decay, P.container_samples, P.focused_samples);
  }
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
  if (o.dir == Dir::TuDo && a.nest_angle > 0) set_nest_angles(inst, a.nest_angle);
  preprocess(inst, pp);
  for (const PieceType& t : inst.types)
    if (t.fit_angles.empty()) throw std::runtime_error("mảnh " + t.id + " không vừa khổ vải ở hướng cho phép");
  if (o.dir == Dir::TuDo) apply_rotation_prior(inst);
  RowOpts ro = a.ro;
  ro.flip = o.dir == Dir::TuDo || o.dir == Dir::Manh180;
  // Xếp theo hàng cần hàng dài nhiều mảnh: xếp thẳng cả đơn, chỉ lặp khối (dài gấp đôi) khi đơn rất dài.
  const double est_len = total / (0.8 * inst.W);
  std::vector<Plan> row_plans;
  if (est_len > a.hang_len) row_plans = make_plans(o, 0.5 * a.hang_len);
  if (row_plans.size() > 1) row_plans.resize(1);
  // Khóa hướng thì dựng theo hàng với mọi loại đồ (50 đơn theo cơ cấu sản phẩm, 60 giây: mot_chieu +0,3..0,5 điểm so với lặp khối).
  // Xoay tự do thì mọi luồng xếp hàng khi mảnh lớn nằm dài chiếm đa số (quần), không thì một nửa xếp hàng, một nửa lặp khối
  // (+0,13 +- 0,04 điểm so với chỉ lặp khối, 3 lượt đo trên đơn theo cơ cấu sản phẩm).
  const bool lock = o.dir == Dir::MotChieu || o.dir == Dir::MoiBo;
  const PieceMix mix = piece_mix(inst, singles(counts_of(o, o.sets)), ro.big, o.dir == Dir::TuDo);
  const bool hang = a.hang > 0 || (a.hang < 0 && (lock || free_nfp));
  // tu_do: luyện thử ngắn cả hai cách đặt mảnh lớn (nằm dọc vải, dựng đứng), giữ cách ngắn hơn và lát nữa đi tiếp từ bản đó.
  std::shared_ptr<RowShared> head;
  if (hang && free_nfp && a.upright != 0 && a.probe_rows <= 0) {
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
          const RowStack R = stack_rows(inst, singles(counts_of(o, row_plans.empty() ? o.sets : row_plans[0].block)), a.seed * 1000003ULL + 17ULL * k + u, end, mine, sh[u].get());
          std::lock_guard<std::mutex> lk(mx);
          if (!R.items.empty()) len[u] = std::min(len[u], R.len);
        });
      for (auto& th : pool) th.join();
    }
    ro.upright = len[1] < len[0];
    head = sh[ro.upright];
    log("luyện thử: nằm dọc vải %.1f, dựng đứng %.1f", len[0], len[1]);
  }
  if (free_nfp && !ro.upright)  // ít khuôn góc hơn thì bảng NFP nhỏ và dựng nhanh
    for (PieceType& t : inst.types)
      if (!t.circle && t.fit_axis[0] && t.fit_axis[2] && t.rot_w[1] + t.rot_w[3] < a.rot_min) t.fit_axis[1] = t.fit_axis[3] = false;

  if (a.probe_rows > 0) {  // in: luồng, chiều dài, độ phủ nếu mọi mảnh còn lại lọt vào chỗ trống, độ phủ của các mảnh đã xếp, số phép thử
    std::mutex mx;
    std::vector<std::thread> pool;
    const auto shared = share_rows();
    for (int k = 0; k < threads; ++k)
      pool.emplace_back([&, k] {
        const RowStack R = stack_rows(inst, singles(counts_of(o, o.sets)), a.seed * 1000003ULL + 17ULL * k + 7, after(a.probe_rows), ro, shared.get());
        double big = 0;
        for (const Item& it : R.items) big += inst.types[it.type].area;
        std::lock_guard<std::mutex> lk(mx);
        std::printf("%d %.1f %.3f %.3f %lld\n", k, R.len, 100 * total / inst.W / R.len, 100 * big / inst.W / R.len, R.evals);
      });
    for (auto& th : pool) th.join();
    return 0;
  }

  // Mảnh ghép: có nhiều cỡ và hai chiều nên xét nhiều loại lớn hơn mức mặc định.
  Pairing pr = make_pairs(inst, pp, 0.05, 2, std::min(5.0, 0.03 * a.time), o.dir == Dir::TuDo || (hang && a.stack > 0),
                                std::min(24, 8 * static_cast<int>(o.sets.size()) * (o.dir == Dir::MoiBo ? 2 : 1)));
  log("%zu loại mảnh, %zu mảnh ghép, %d luồng", inst.types.size(), pr.parts.size(), threads);

  if (a.nfp && (o.dir != Dir::TuDo || free_nfp)) {
    const bool root = a.root >= 0 ? a.root > 0 : (o.dir == Dir::MotChieu || o.dir == Dir::MoiBo || free_nfp);
    attach_nfp(inst, root);
    attach_nfp(pr.inst, root);
  }
  if (a.check_nfp > 0) return check_nfp(inst, a.check_nfp, a.seed) + check_nfp(pr.inst, a.check_nfp, a.seed + 1) ? 1 : 0;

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
  const double build = a.build >= 0 ? a.build : !hang ? 0.5 : few_small ? 0.8 : 0.65;
  const double row_part = a.hang_part >= 0 ? a.hang_part : few_small ? 0.8 : 0.6;
  const Deadline dl1 = after(build * left_s(dl));
  std::vector<Start> starts(jobs.size());
  // Các luồng xếp hàng chia thành vài nhóm, mỗi nhóm hợp tác trong một bản và để lại phần mảnh nhỏ khác nhau.
  const int groups = std::max(1, std::min(a.row_groups, threads));
  std::vector<std::shared_ptr<RowShared>> shared;
  std::vector<RowOpts> row_opts(static_cast<size_t>(groups), ro);
  for (int g = 0; g < groups; ++g) {
    shared.push_back(g == 0 && head ? head : share_rows());
    if (g % 2) row_opts[g].rest *= 0.4;
  }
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
  if (!a.load_start.empty()) {
    std::ifstream fi(a.load_start);
    Start s;
    Item it;
    fi >> s.copies >> s.len;
    while (fi >> it.type >> it.pose.th >> it.pose.x >> it.pose.y) s.items.push_back(it);
    starts.assign(1, s);
  } else if (a.coop) starts = coop_starts(o, pr, P, a.seed, jobs, dl1, parallel);
  else parallel([&](int k) {
    const uint64_t seed = a.seed * 1000003ULL + 17ULL * k;
    auto by_rows = [&](Deadline d) {
      return build_start(o, a.stack > 0 && (a.stack > 1 || k % 2 == 0) ? &pr : nullptr, P, seed + 7, row_plans.empty() ? whole : row_plans[0], d, row_part, row_opts[k % groups], shared[k % groups].get());
    };
    auto by_blocks = [&](Deadline d) {
      return build_start(o, k % 4 < a.pairs && !pr.parts.empty() ? &pr : nullptr, P, seed, jobs[k], d);
    };
    const bool rows = row_threads == 1 || (row_threads == 3 ? k % 2 == 0 : k % 4 != 3);
    starts[k] = hang && rows ? by_rows(dl1) : by_blocks(dl1);
  });
  std::sort(starts.begin(), starts.end(), [](const Start& x, const Start& y) { return x.len < y.len; });
  for (const Start& s : starts) log("khối x%d: dài %.1f, độ phủ %.2f%%", s.copies, s.len, 100 * total / inst.W / s.len);
  if (!a.save_start.empty() && !starts.empty()) {
    std::ofstream fo(a.save_start);
    fo.precision(17);
    fo << starts[0].copies << ' ' << starts[0].len << '\n';
    for (const Item& it : starts[0].items) fo << it.type << ' ' << it.pose.th << ' ' << it.pose.x << ' ' << it.pose.y << '\n';
  }
  if (starts.empty() || starts[0].items.empty()) throw std::runtime_error("không dựng được bản vẽ");

  // Bước 2: mọi luồng cùng ép ngắn cả bản vẽ, luôn chia sẻ bản tốt nhất.
  // Ép 20 giây từ cùng xuất phát: +0,18 +- 0,08 điểm; chạy cả lượt 75 giây, 8 luồng: 0,00 +- 0,06 (không thấy lợi).
  const double win = a.win >= 0 ? a.win : (free_nfp ? 0.7 : lock ? 0.5 : 0.0);
  // Mỗi luồng ép một đoạn của cùng một bản vẽ trong `secs` giây; kết quả đứng đầu danh sách `starts`.
  auto press_windows = [&](const SearchParams& Q, double secs, uint64_t salt) {
    Marker M;
    M.items = starts[0].items;
    M.strip = starts[0].len + 1e-6;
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
  auto tuck = [&](double secs, uint64_t salt) {
    Marker M;
    M.items = starts[0].items;
    M.strip = starts[0].len + 1e-6;
    M.ver.assign(M.items.size(), 0);
    M.busy.assign(M.items.size(), 0);
    double biggest = 0;
    for (const PieceType& t : inst.types) biggest = std::max(biggest, t.area);
    TuckStats st;
    const Deadline dt = after(secs);
    parallel([&](int k) { tuck_worker(inst, a.seed * salt + 131ULL * k, dt, a.tuck_small * biggest, a.tuck_reach, a.tuck_depth, a.tuck_tail * M.strip, M, st); });
    log("nhét mảnh nhỏ: %lld lượt, %lld gần vừa, %lld QP (tb %.1f ms), %lld được (%.2f%% diện tích), %lld trùng", st.tries.load(), st.near.load(), st.qp.load(),
        st.qp ? 1e-3 * static_cast<double>(st.us) / static_cast<double>(st.qp) : 0.0, st.ok.load(), 100.0 * static_cast<double>(st.area) / total, st.stale.load());
    starts[0].items = M.items;
  };
  for (int r = 0; r < a.tuck_rounds && a.tuck > 0; ++r) {
    tuck(a.tuck * left_s(dl), 9001ULL + r);
    press_windows(Qw, 0.5 * a.tuck * left_s(dl), 7001ULL + r);
  }
  if (win > 0) press_windows(Qw, win * left_s(dl), 6151ULL);
  if (a.win2 > 0) {  // nén cả bản vẽ có xoay nhẹ, rồi ép tiếp từng đoạn có xoay
    const double secs = a.win2 * left_s(dl);
    const Deadline d2 = after(secs);
    Layout L(inst, starts[0].len + 1e-6);
    L.rebuild(starts[0].items, starts[0].len + 1e-6);
    NenParams np;
    np.rotate = o.dir == Dir::TuDo;
    if (L.n_pairs() == 0 && nen_xoay(L, np, after(0.3 * secs))) {
      Start s;
      s.items = L.items;
      s.len = L.strip;
      starts.insert(starts.begin(), std::move(s));
    }
    log("nén cả bản vẽ: còn %.1f (%.2f%%)", starts[0].len, 100 * total / inst.W / starts[0].len);
    SearchParams Q = Qw;
    if (o.dir == Dir::TuDo) Q.nen_cap_deg = 90.0;
    Q.nen = std::max(Q.nen, 3);
    press_windows(Q, left_s(d2), 7877ULL);
  }
  TileShared sh;
  parallel([&](int k) {
    const Start& s = starts[0];
    SearchParams Q = P;
    Q.shrink_min = a.step_mm / s.len;
    Q.shrink_init = std::max(8.0 * a.step_mm, 0.002 * s.len) / s.len;
    Q.ruin_lns = k % 2 == 1;
    if (free_nfp) Q.nen_cap_deg = 90.0;  // bước cuối mới cho nén có xoay
    Layout L(inst, s.len);
    L.rebuild(s.items, s.len);
    Searcher S(inst, Q, a.seed * 7919ULL + 31ULL * k + 5, dl);
    if (L.n_pairs() > 0 && !S.separate(L)) return;
    S.continue_strip(L, &sh);
    log("luồng %d: %lld phép thử, %lld lần gỡ chồng (%lld được)", k, S.stats().evals, S.stats().seps, S.stats().sep_ok);
  });

  std::vector<std::vector<Item>> cands;
  if (!sh.best_items.empty()) cands.push_back(sh.best_items);
  for (const Start& s : starts) cands.push_back(s.items);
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
    else if (k == "--build") a.build = std::atof(val());
    else if (k == "--target") a.target = std::atof(val());
    else if (k == "--step") a.step_mm = std::atof(val());
    else if (k == "--nen") a.nen = std::atoi(val());
    else if (k == "--save-start") a.save_start = val();
    else if (k == "--load-start") a.load_start = val();
    else if (k == "--win") a.win = std::atof(val());
    else if (k == "--win-lo") a.win_lo = std::atof(val());
    else if (k == "--win-hi") a.win_hi = std::atof(val());
    else if (k == "--win-dau") a.win_end = std::atof(val());
    else if (k == "--win-ni") a.win_ni = std::atoi(val());
    else if (k == "--win-strikes") a.win_strikes = std::atoi(val());
    else if (k == "--chong") a.stack = std::atoi(val());
    else if (k == "--don") a.don = std::atof(val());
    else if (k == "--nhet") a.tuck = std::atof(val());
    else if (k == "--nhet-vong") a.tuck_rounds = std::atoi(val());
    else if (k == "--nhet-nho") a.tuck_small = std::atof(val());
    else if (k == "--nhet-rong") a.tuck_reach = std::atof(val());
    else if (k == "--nhet-sau") a.tuck_depth = std::atof(val());
    else if (k == "--nhet-duoi") a.tuck_tail = std::atof(val());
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
    else if (k == "--hang-lon") a.ro.big = std::atof(val());
    else if (k == "--hang-dung") a.upright = std::atoi(val()), a.ro.upright = a.upright > 0;
    else if (k == "--hang-thu") a.try_part = std::atof(val());
    else if (k == "--hang-cao") a.ro.tall = std::atof(val());
    else if (k == "--hang-du") a.ro.rest = std::atof(val());
    else if (k == "--hang-manh") a.ro.slim = std::atof(val());
    else if (k == "--hang-nhin") a.ro.look = std::atoi(val());
    else if (k == "--chi-hang") a.probe_rows = std::atof(val());
    else if (k == "--td-nfp") a.free_nfp = std::atoi(val());
    else if (k == "--goc-long") a.nest_angle = std::atof(val());
    else if (k == "--td-90") a.rot_min = std::atof(val());
    else if (k == "--win-xoay") a.win_rot = std::atoi(val());
    else if (k == "--win-nen") a.win_nen = std::atoi(val());
    else if (k == "--win2") a.win2 = std::atof(val());
    else if (k == "--doi-kep") a.swap_trapped = std::atoi(val());
    else if (k == "--quet-top") a.scan_top = std::atoi(val());
    else if (k == "--quet-gan") a.scan_near = std::atoi(val());
    else if (k == "--it-manh") a.few = std::atoi(val());
    else if (k == "--plans") a.plans = std::atoi(val());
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
