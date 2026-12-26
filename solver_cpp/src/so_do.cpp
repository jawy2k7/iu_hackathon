// Một bản vẽ cho đơn hàng nhiều cỡ (số bộ mỗi cỡ cho sẵn), chiều dài ngắn nhất.
//
// Chế độ hướng ("huong") — chuẩn Chung kết {0°, 180°}:
//   mot_chieu : mọi mảnh giữ nguyên hướng đầu vào (0 độ)
//   moi_bo    : mọi mảnh của một bộ cùng 0 độ hoặc cùng 180 độ
//   tu_do / manh_180 : từng mảnh tự chọn 0 hoặc 180 độ (hỗ trợ khóa góc riêng qua "khoa_goc" hoặc "goc")
//
// Tùy chọn: "khe" (mm, mặc định 0); "locked" (khóa tọa độ các mảnh cố định để giác lại phần còn lại).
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
#include <set>
#include <sstream>
#include <string>
#include <thread>
#include <unordered_map>
#include <vector>

#include "hang.hpp"
#include "json.hpp"
#include "learned.hpp"
#include "nen_xoay.hpp"
#include "nfp.hpp"
#include "output.hpp"
#include "pairs.hpp"
#include "search.hpp"
#include "shape.hpp"
#include "tiling.hpp"
#include "win_qos.hpp"

namespace {

using Clock = std::chrono::steady_clock;

enum class Dir { MotChieu, MoiBo, Manh180 };

struct TypeInfo {
  int size = 0;       // chỉ số cỡ
  int per_set = 0;    // số mảnh loại này trong một bộ
  bool down = false;  // loại "ngược" (đã đổi dấu tọa độ, tức xoay 180 độ)
  bool split = false; // moi_bo: loại này có cặp xuôi/ngược và phải theo chiều của bộ
};

struct LockedRaw {
  std::string size;
  int set_id = 0;
  std::string piece_id;
  Poly verts;
};

struct LockedPiece {
  int size = 0;
  int set_id = 0;
  std::string piece_id;
  int type = -1;
  bool down = false;
  Pose pose{};
  Poly verts;  // verbatim input vertices (0.000000 mm drift on export)
};

struct Order {
  Dir dir = Dir::MoiBo;
  double max_L = 0;                // 0: không giới hạn
  std::vector<std::string> names;  // tên cỡ
  std::vector<int> sets;           // số bộ mỗi cỡ
  std::vector<double> set_area;    // diện tích một bộ mỗi cỡ
  std::vector<TypeInfo> info;      // song song với inst.types
  std::vector<LockedRaw> locked_raw;
  std::vector<LockedPiece> locked;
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
  const double khe = root.get("khe") ? num(root.get("khe"), "khe") : 0.0;
  if (khe < 0 || khe > 20) throw std::runtime_error("khe phải từ 0 đến 20 mm");
  // At khe=0, use 0.002 mm internal clearance (~0.0022 pp cost) so outputs survive float32/pyclipper/Shapely checkers.
  kGap = khe + (khe == 0.0 ? 0.002 : 1.5e-4);
  kMaxGap = khe + 0.05;
  const JVal* h = root.get("huong");
  const std::string dir = h && h->kind == JVal::Str ? h->str : "moi_bo";
  if (dir == "mot_chieu") o.dir = Dir::MotChieu;
  else if (dir == "moi_bo") o.dir = Dir::MoiBo;
  else if (dir == "manh_180" || dir == "tu_do") o.dir = Dir::Manh180;
  else throw std::runtime_error("huong không hợp lệ (chỉ nhận mot_chieu, moi_bo, tu_do, manh_180): " + dir);
  std::unordered_map<std::string, int> lock_angle;
  if (const JVal* kg = root.get("khoa_goc")) {
    if (kg->kind != JVal::Obj) throw std::runtime_error("khoa_goc phải là object {piece_id: 0|180}");
    for (const auto& [pid, val] : kg->obj) {
      const double g = num(&val, "khoa_goc[" + pid + "]");
      if (g != 0.0 && g != 180.0) throw std::runtime_error("khoa_goc chỉ nhận 0 hoặc 180: " + pid);
      lock_angle[pid] = static_cast<int>(g);
    }
  }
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
      t.rots = o.dir == Dir::Manh180 ? 2 : 1;
      int goc = -1;
      if (auto it = lock_angle.find(t.id); it != lock_angle.end()) goc = it->second;
      if (const JVal* gv = pv.get("goc")) {
        const double g = num(gv, "goc của " + t.id);
        if (g != 0.0 && g != 180.0) throw std::runtime_error("goc chỉ nhận 0 hoặc 180: " + t.id);
        goc = static_cast<int>(g);
      }
      if (goc >= 0) {
        if (o.dir == Dir::MotChieu && goc != 0) throw std::runtime_error("mot_chieu không cho khóa góc 180: " + t.id);
        if (o.dir == Dir::Manh180) {
          if (goc == 180 && !t.circle)
            for (Vec& v : t.orig) v = {-v.x, -v.y};
          t.rots = 1;
        }
      }
      const int q = t.qty;
      if (o.dir == Dir::MoiBo && !t.circle) {
        PieceType d = t;
        for (Vec& v : d.orig) v = {-v.x, -v.y};
        o.inst.types.push_back(t);
        o.info.push_back({z, q, false, true});
        o.inst.types.push_back(d);
        o.info.push_back({z, q, true, true});
      } else {
        o.inst.types.push_back(t);
        o.info.push_back({z, q, false});
      }
    }
  }
  if (const JVal* lk = root.get("locked")) {
    if (lk->kind != JVal::Arr) throw std::runtime_error("locked phải là mảng");
    for (const JVal& lv : lk->arr) {
      const JVal* sz = lv.get("size");
      const JVal* pid = lv.get("piece_id");
      const JVal* vs = lv.get("vertices");
      if (!sz || sz->kind != JVal::Str || !pid || pid->kind != JVal::Str)
        throw std::runtime_error("mảnh khóa thiếu size hoặc piece_id");
      const double sid = num(lv.get("set_id"), "set_id của mảnh khóa");
      if (sid < 1 || sid > 1e7 || sid != std::floor(sid)) throw std::runtime_error("set_id mảnh khóa sai");
      if (!vs || vs->kind != JVal::Arr || vs->arr.size() < 3) throw std::runtime_error("vertices mảnh khóa sai");
      LockedRaw r;
      r.size = sz->str;
      r.set_id = static_cast<int>(sid);
      r.piece_id = pid->str;
      for (const JVal& v : vs->arr) {
        if (v.kind != JVal::Arr || v.arr.size() < 2) throw std::runtime_error("đỉnh mảnh khóa sai");
        r.verts.push_back({num(&v.arr[0], "x"), num(&v.arr[1], "y")});
      }
      o.locked_raw.push_back(std::move(r));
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
    const int s = !i.split ? n[i.size] : (i.down ? n[i.size] - up[i.size] : up[i.size]);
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

// Các mảnh đưa vào luyện kim hàng (hang.hpp), dùng chung cho mọi luồng. Loại từ n_orig trở đi là chồng hoặc cặp mảnh (pairs.hpp).
struct RowInput {
  std::vector<int> pool, rest;  // mảnh của khối, mảnh của phần dư
  RowOpts ro;
  bool stacked = false;
  double small = 0;  // phần diện tích của các mảnh để chèn sau

  RowInput(const Instance& in, std::vector<int> block, std::vector<int> left, const RowOpts& opts, int n_orig)
      : pool(std::move(block)), rest(std::move(left)), ro(opts) {
    double one = 0, most = 0, all = 0, big = 0, tall = 0;
    for (int t : pool) {
      const double area = in.types[t].area;
      all += area;
      most = std::max(most, area);
      if (t < n_orig) one = std::max(one, area);
      else stacked = true;
    }
    for (int t : pool) {
      const PieceType& p = in.types[t];
      if (t >= n_orig) continue;
      if (p.circle || p.area < ro.big * one) {
        small += p.area / all;
        continue;
      }
      const Box b = bounds(p.search);
      big += p.area;
      tall += p.area * (b.y1 - b.y0);
    }
    if (!stacked) return;
    ro.stacks = n_orig;
    if (big > 0) ro.stack_high = 1.6 * tall / big;  // chồng cao hơn hẳn các mảnh lớn thì luyện kim tiến chậm, để chèn sau
    ro.big *= one / most;  // chồng to hơn mảnh lớn nhất thì ngưỡng mảnh lớn vẫn tính theo mảnh thật
  }
};

// Xếp thẳng số mảnh cnt theo hàng: mảnh lớn xếp hàng bằng luyện kim (hang.hpp), rồi đặt mảnh nhỏ vào chỗ trống và
// ép ngắn. Rỗng nếu đơn không có mảnh nằm ngang.
std::vector<Item> pack_rows(const Instance& inst, const Pairing* pr, const SearchParams& P, uint64_t seed, const RowInput& in,
                            Deadline dl, double part, RowShared* sh, double* len) {
  const RowStack R = stack_rows(inst, in.pool, seed, after(part * left_s(dl)), in.ro, sh);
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
  const double fill = (in.ro.flip ? 0.84 : 0.80) + 0.001 * static_cast<double>(seed % 13);  // mỗi luồng thử độ phủ hơi khác nhau
  if (pr && pr->has_spoon && !in.stacked) {  // mảnh cong (đáp túi, moi quần...) chèn theo từng chồng lồng khít, rồi tách ra ép tiếp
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

// Phương án cuối, luôn hợp lệ khi mảnh nào cũng lọt khổ: xếp khung bao thành từng cột, mảnh dài trước.
std::vector<Item> pack_columns(const Instance& inst, const std::vector<int>& types) {
  std::vector<Box> box(inst.types.size());
  Placed g;
  for (size_t t = 0; t < inst.types.size(); ++t) {
    world_original(inst.types[t], {inst.types[t].fit_angles[0], 0.0, 0.0}, g);
    box[t] = g.box;
  }
  std::vector<int> order = types;
  std::stable_sort(order.begin(), order.end(), [&](int a, int b) { return box[a].x1 - box[a].x0 > box[b].x1 - box[b].x0; });
  const double kSafe = kGap + 1e-3;  // khe giữa hai khung
  std::vector<Item> out;
  double x = 0, y = 0, wide = 0;
  for (int t : order) {
    const Box& b = box[t];
    if (y > 0 && y + b.y1 - b.y0 > inst.W) {
      x += wide + kSafe;
      y = wide = 0;
    }
    out.push_back({t, {inst.types[t].fit_angles[0], x - b.x0, y - b.y0}});
    y += b.y1 - b.y0 + kSafe;
    wide = std::max(wide, b.x1 - b.x0);
  }
  return out;
}

struct Start {
  std::vector<Item> items;
  double len = std::numeric_limits<double>::infinity();
  int copies = 0;
};

// Khối tuần hoàn của plan rồi lặp lại và nối phần dư thành bản vẽ đầy đủ.
Start build_start(const Order& o, const Pairing* pr, const SearchParams& P, uint64_t seed, const Plan& pl, Deadline dl,
                  double rows = 0.0, const RowInput* in = nullptr, RowShared* sh = nullptr) {  // rows > 0: xếp theo hàng, luyện kim dùng phần thời gian này
  const Instance& inst = o.inst;
  Start st;
  st.copies = pl.copies;
  const uint64_t variant = seed % 3;
  if (pl.copies <= 1) {
    if (rows > 0) st.items = pack_rows(inst, pr, P, seed, *in, dl, rows, sh, &st.len);
    if (st.items.empty()) st.items = pack_straight(inst, pr, P, seed, counts_of(o, pl.block), dl, variant, &st.len);
    return st;
  }
  const double rest_area = area_of(o, pl.rest);
  const double t_rest = rest_area > 0 ? 0.2 * left_s(dl) : 0.0;
  const Deadline dl_block = after(left_s(dl) - t_rest);
  double len = 0;
  std::vector<Item> b;
  const Deadline dl_b = after(0.5 * left_s(dl_block));
  if (rows > 0) b = pack_rows(inst, pr, P, seed, *in, dl_b, rows, sh, &len);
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
    std::vector<Item> r;
    if (in && in->stacked) {
      Layout L(inst, inst.L);
      Searcher(inst, P, seed + 31, dl).minimize_pool(L, in->rest);
      rl = L.max_x() + kEdge;
      r = L.items;
    } else {
      r = pack_straight(inst, pr, P, seed + 31, counts_of(o, pl.rest, true), dl, variant, &rl);
    }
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

// Exact 180-degree twin preprocessing so turned_copy() deduplicates 100% of moi_bo NFPs.
void mirror_180_type(const PieceType& src, PieceType& dst) {
  dst.area = src.area;
  dst.perim = src.perim;
  dst.kerf_area = src.kerf_area;
  dst.size = src.size;
  dst.centroid = {-src.centroid.x, -src.centroid.y};
  dst.theta0 = src.theta0;
  dst.locked_tilt = src.locked_tilt;
  dst.poles_inside = src.poles_inside;
  dst.search.resize(src.search.size());
  for (size_t k = 0; k < src.search.size(); ++k) dst.search[k] = {-src.search[k].x, -src.search[k].y};
  dst.poles.resize(src.poles.size());
  for (size_t k = 0; k < src.poles.size(); ++k) dst.poles[k] = {{-src.poles[k].c.x, -src.poles[k].c.y}, src.poles[k].r};
  std::copy(src.fit_axis, src.fit_axis + 4, dst.fit_axis);
  dst.fit_angles = src.fit_angles;
  static constexpr double kCos[4] = {1.0, 0.0, -1.0, 0.0};
  static constexpr double kSin[4] = {0.0, 1.0, 0.0, -1.0};
  for (int r = 0; r < 4; ++r) fill_template(dst, kCos[r], kSin[r], dst.axis[r]);
}

bool match_locked_pose(const PieceType& t, const Poly& verts, Pose& out_pose) {
  if (t.circle || verts.size() != t.orig.size()) return false;
  constexpr double kTol = 0.02;  // 2 * SAI_SO (0.01 mm), matching chung_ket/kiem_tra.py
  const int n_cand = t.rots == 2 ? 2 : 1;
  for (int ci = 0; ci < n_cand; ++ci) {
    const double sgn = ci == 0 ? 1.0 : -1.0;
    double xlo = 1e300, xhi = -1e300, ylo = 1e300, yhi = -1e300;
    for (size_t k = 0; k < verts.size(); ++k) {
      const Vec p = t.orig[k] - t.centroid;
      const double dx = verts[k].x - sgn * p.x;
      const double dy = verts[k].y - sgn * p.y;
      xlo = std::min(xlo, dx);
      xhi = std::max(xhi, dx);
      ylo = std::min(ylo, dy);
      yhi = std::max(yhi, dy);
    }
    if (xhi - xlo <= kTol && yhi - ylo <= kTol) {
      out_pose = {ci == 0 ? 0.0 : kPi, 0.5 * (xlo + xhi), 0.5 * (ylo + yhi)};
      return true;
    }
  }
  return false;
}

// Resolves user-locked placements after preprocess(), validates mode/bounds/overlap, returns free counts + pin_floor.
void resolve_locked(Order& o, std::vector<int>& free_cnt, double& pin_floor) {
  const size_t n_sizes = o.sets.size();
  std::unordered_map<std::string, int> size_idx;
  for (size_t z = 0; z < n_sizes; ++z) size_idx[o.names[z]] = static_cast<int>(z);
  std::map<int, int> set_size_owner;
  std::map<std::pair<int, int>, bool> set_down_owner;
  std::map<std::tuple<int, int, std::string>, int> per_set_used;
  std::vector<int> locked_type_cnt(o.info.size(), 0);
  pin_floor = 0.0;
  o.locked.clear();
  for (const LockedRaw& r : o.locked_raw) {
    auto sit = size_idx.find(r.size);
    if (sit == size_idx.end()) throw std::runtime_error("mảnh khóa cỡ không có trong đơn: " + r.size);
    const int z = sit->second;
    if (auto own = set_size_owner.find(r.set_id); own != set_size_owner.end() && own->second != z)
      throw std::runtime_error("mảnh khóa set_id=" + std::to_string(r.set_id) + " lẫn nhiều cỡ");
    set_size_owner[r.set_id] = z;

    double vx0 = 1e300, vx1 = -1e300, vy0 = 1e300, vy1 = -1e300;
    for (const Vec& v : r.verts) {
      vx0 = std::min(vx0, v.x);
      vx1 = std::max(vx1, v.x);
      vy0 = std::min(vy0, v.y);
      vy1 = std::max(vy1, v.y);
    }
    if (vx0 < -0.01 || vy0 < -0.01 || vy1 > o.inst.W + 0.01)
      throw std::runtime_error("mảnh khóa " + r.piece_id + " nằm ngoài khổ vải");
    pin_floor = std::max(pin_floor, vx1);

    int matched_t = -1;
    Pose matched_p{};
    for (size_t t = 0; t < o.info.size(); ++t) {
      if (o.info[t].size != z || o.inst.types[t].id != r.piece_id) continue;
      if (match_locked_pose(o.inst.types[t], r.verts, matched_p)) {
        matched_t = static_cast<int>(t);
        break;
      }
    }
    if (matched_t < 0)
      throw std::runtime_error("mảnh khóa " + r.size + "/" + r.piece_id + " sai hình, sai thứ tự đỉnh hoặc phạm góc xoay");
    const TypeInfo& fi = o.info[matched_t];
    if (fi.split) {
      const auto key = std::make_pair(z, r.set_id);
      if (auto dit = set_down_owner.find(key); dit != set_down_owner.end() && dit->second != fi.down)
        throw std::runtime_error("mảnh khóa bộ " + std::to_string(r.set_id) + " cỡ " + r.size + " có hai chiều khác nhau");
      set_down_owner[key] = fi.down;
    }
    int& used = per_set_used[{z, r.set_id, r.piece_id}];
    if (++used > fi.per_set)
      throw std::runtime_error("mảnh khóa bộ " + std::to_string(r.set_id) + " thừa chi tiết " + r.piece_id);
    ++locked_type_cnt[matched_t];
    o.locked.push_back({z, r.set_id, r.piece_id, matched_t, fi.down, matched_p, r.verts});
  }

  std::vector<int> lk_up(n_sizes, 0), lk_dn(n_sizes, 0), lk_any(n_sizes, 0);
  for (const auto& [sid, z] : set_size_owner) {
    ++lk_any[z];
    if (auto dit = set_down_owner.find({z, sid}); dit != set_down_owner.end()) (dit->second ? lk_dn[z] : lk_up[z])++;
  }
  for (size_t z = 0; z < n_sizes; ++z)
    if (lk_any[z] > o.sets[z]) throw std::runtime_error("số bộ khóa vượt quá số bộ đơn hàng ở cỡ " + o.names[z]);

  // Compute target up/down counts compatible with locked sets.
  std::vector<int> up(n_sizes, 0);
  bool extra_up = true;
  for (size_t z = 0; z < n_sizes; ++z) {
    int def_up = o.sets[z] / 2;
    if (o.sets[z] % 2) {
      def_up += extra_up ? 1 : 0;
      extra_up = !extra_up;
    }
    up[z] = std::clamp(def_up, lk_up[z], o.sets[z] - lk_dn[z]);
  }
  free_cnt.assign(o.info.size(), 0);
  for (size_t t = 0; t < o.info.size(); ++t) {
    const TypeInfo& fi = o.info[t];
    const int s = !fi.split ? o.sets[fi.size] : (fi.down ? o.sets[fi.size] - up[fi.size] : up[fi.size]);
    const int need = s * fi.per_set;
    if (locked_type_cnt[t] > need) throw std::runtime_error("số mảnh khóa vượt quá yêu cầu đơn hàng");
    free_cnt[t] = need - locked_type_cnt[t];
  }

  // Validate locked pieces do not overlap each other (exact + search outline).
  std::vector<Item> lk_items;
  lk_items.reserve(o.locked.size());
  for (const LockedPiece& lp : o.locked) lk_items.push_back({lp.type, lp.pose});
  const double old_L = o.inst.L;
  o.inst.L = std::max(old_L, pin_floor + 10.0);
  if (!layout_ok(o.inst, lk_items)) throw std::runtime_error("các mảnh đã khóa bị chồng lên nhau hoặc vượt biên vải");
  Layout Lck(o.inst, o.inst.L);
  Lck.rebuild(lk_items, o.inst.L);
  if (Lck.n_pairs() > 0) throw std::runtime_error("các mảnh đã khóa chồng nhau trên khung tìm kiếm");
  o.inst.L = old_L;
}

void write_order(const std::string& path, const Order& o, const std::vector<Item>& items, double len, double area,
                 double secs) {
  std::vector<int> up_sets(o.sets.size(), 0), set_off(o.sets.size(), 0);
  for (size_t z = 1; z < o.sets.size(); ++z) set_off[z] = set_off[z - 1] + o.sets[z - 1];
  std::vector<int> cnt(o.info.size(), 0), seen(o.info.size(), 0);
  for (const Item& it : items) ++cnt[it.type];
  for (size_t t = 0; t < o.info.size(); ++t)
    if (o.info[t].split && !o.info[t].down) up_sets[o.info[t].size] = cnt[t] / o.info[t].per_set;

  // For Pin & Re-nest, reconcile free items into partial locked sets first, then fresh unique set_ids.
  std::vector<std::vector<int>> bucket_ids[2];
  std::map<std::tuple<int, int, std::string>, int> used_in_set;
  const size_t n_locked = o.locked.size();
  if (n_locked > 0) {
    bucket_ids[0].resize(o.sets.size());
    bucket_ids[1].resize(o.sets.size());
    std::set<int> claimed;
    std::map<std::pair<int, int>, bool> seen_lk_set;
    for (const LockedPiece& lp : o.locked) {
      claimed.insert(lp.set_id);
      ++used_in_set[{lp.size, lp.set_id, lp.piece_id}];
      if (seen_lk_set.emplace(std::make_pair(lp.size, lp.set_id), lp.down).second)
        bucket_ids[lp.down ? 1 : 0][lp.size].push_back(lp.set_id);
    }
    int next_id = 1;
    auto fresh_id = [&] {
      while (claimed.count(next_id)) ++next_id;
      claimed.insert(next_id);
      return next_id++;
    };
    for (size_t z = 0; z < o.sets.size(); ++z) {
      const int want_up = o.dir == Dir::MoiBo ? up_sets[z] : o.sets[z];
      const int want_dn = o.dir == Dir::MoiBo ? (o.sets[z] - up_sets[z]) : 0;
      while (static_cast<int>(bucket_ids[0][z].size()) < want_up) bucket_ids[0][z].push_back(fresh_id());
      while (static_cast<int>(bucket_ids[1][z].size()) < want_dn) bucket_ids[1][z].push_back(fresh_id());
    }
  }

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
  for (size_t idx = 0; idx < items.size(); ++idx) {
    const Item& it = items[idx];
    const PieceType& t = o.inst.types[it.type];
    const TypeInfo& f = o.info[it.type];
    int id = 0;
    const Poly* verbatim = nullptr;
    if (idx < n_locked) {
      id = o.locked[idx].set_id;
      verbatim = &o.locked[idx].verts;
    } else if (n_locked > 0) {
      const auto& b = bucket_ids[f.down ? 1 : 0][f.size];
      for (int cand_id : b) {
        int& u = used_in_set[{f.size, cand_id, t.id}];
        if (u < f.per_set) {
          ++u;
          id = cand_id;
          break;
        }
      }
      if (id == 0) id = b.back();
    } else {
      id = set_off[f.size] + seen[it.type]++ / f.per_set + (f.down ? up_sets[f.size] : 0) + 1;
    }
    s += first ? "\n" : ",\n";
    first = false;
    s += "{\"size\":\"" + json_escape(o.names[f.size]) + "\",\"set_id\":" + std::to_string(id) + ",\"piece_id\":\"" +
         json_escape(t.id) + "\",";
    if (t.circle) {
      s += "\"center\":[";
      append_num(s, it.pose.x);
      s += ',';
      append_num(s, it.pose.y);
      s += "]}";
      continue;
    }
    const Poly* pts_ptr = verbatim;
    if (!pts_ptr) {
      world_original(t, it.pose, g);
      pts_ptr = &g.pts;
    }
    s += "\"vertices\":[";
    for (size_t v = 0; v < pts_ptr->size(); ++v) {
      s += v ? ",[" : "[";
      append_num(s, (*pts_ptr)[v].x);
      s += ',';
      append_num(s, (*pts_ptr)[v].y);
      s += ']';
    }
    s += "]}";
  }
  s += "\n]}\n";
  std::ofstream f(path, std::ios::binary);
  if (!f) throw std::runtime_error("không ghi được " + path);
  f << s;
}

// Dời bản vẽ về x = 0 theo hình gốc (bỏ qua dời khi có mảnh khóa), trả về chiều dài thật; < 0 nếu lỗi.
double settle(Instance& inst, std::vector<Item>& items, bool keep_origin = false) {
  double lo = std::numeric_limits<double>::infinity(), hi = -lo;
  Placed g;
  for (const Item& it : items) {
    world_original(inst.types[it.type], it.pose, g);
    lo = std::min(lo, g.box.x0);
    hi = std::max(hi, g.box.x1);
  }
  if (keep_origin) {
    if (lo < -0.01) return -1.0;
    inst.L = hi;
    return layout_ok(inst, items) ? hi : -1.0;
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
        if (rng.uni() < p_end) a = rng.uni() < 0.5 ? 0.0 : M.strip - w;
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

// Bản vẽ dạng thô cho --load-start: "số lần lặp, chiều dài", rồi mỗi mảnh một dòng "loại góc x y".
void save_items(const std::string& path, int copies, double len, const std::vector<Item>& items) {
  std::ofstream fo(path);
  fo.precision(17);
  fo << copies << ' ' << len << '\n';
  for (const Item& it : items) fo << it.type << ' ' << it.pose.th << ' ' << it.pose.x << ' ' << it.pose.y << '\n';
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
  std::string save_best;  // ghi bản vẽ cuối cùng, lần chạy sau đọc bằng --load-start để ép tiếp
  std::string save_start, load_start;  // ghi / đọc bản vẽ ban đầu, để so các cách ép trên cùng một xuất phát
  int fix_ni = 25;        // như ni, cho bước gỡ chồng của bản nạp vào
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
  double hang_len = 7000; // đơn dài hơn mức này (mm) và đủ nhiều mảnh lớn (>=34 ở ro.big=0.12) thì xếp hàng theo khối lặp
  double hang_part = -1;  // phần thời gian dựng dành cho luyện kim hàng (< 0: tự chọn)
  double hang_small = 0.08;  // tu_do: mảnh nhỏ chiếm hơn chừng này phần diện tích thì chỉ nửa số luồng dựng theo hàng
  int row_groups = 1;     // số nhóm luồng khi dựng theo hàng
  RowOpts ro;             // xem hang.hpp (ro.flip tự đặt theo chế độ xoay)
  int upright = -1;       // tu_do: 1 dựng đứng mọi mảnh lớn khi xếp hàng, 0 không, < 0 luyện thử cả hai
  double try_part = 0.04; // phần thời gian luyện thử mỗi cách
  double probe_rows = 0;  // > 0: chỉ chạy luyện kim xếp hàng chừng này giây mỗi luồng rồi in kết quả
  int free_nfp = -1;      // tu_do: dựng và ép từng đoạn với góc khóa 0/180 theo hộp nhỏ nhất (dùng NFP), chỉ xoay nhẹ ở bước ép cuối
  double rot_min = 0.25;  // tu_do + free_nfp: chỉ giữ hai góc 90/270 khi mô hình gợi ý xoay cho chúng ít nhất chừng này
  int swap_trapped = 0;   // 1: đổi chỗ hai mảnh lớn thì dời theo các mảnh nhỏ bị đè
  int coop = 0;           // 1: thử nhanh nhiều khối rồi dồn luồng vào vài khối tốt nhất
  int void_ops = 0;       // phá và xếp lại quanh hốc trống lớn (SearchParams::void_ops)
  double luyen = 0, luyen_cuoi = 0.1, luyen_phan = 1;  // ép tiếp bằng luyện kim: xem SearchParams::luyen; phan: phần thời gian dành cho nó
  int luyen_ni = 12, luyen_qp = 1, luyen_it = 1, luyen_it0 = 1, luyen_quet = 150, luyen_kl = 3;
  double luyen_tr = 1.5;
  int plans = 2;          // số cách chia đơn được thử ở bước dựng khối
  double gather = 250;    // khóa hướng: gom mảnh mỏng thành chồng lồng khít rộng khoảng chừng này mm, ghép đôi mảnh có khấc; 0: tắt
  bool only_columns = false;  // chỉ để kiểm phương án cuối: bỏ mọi bản vẽ khác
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
  // Núm thử nghiệm: KH_VET in vết ép, KH_DON xác suất đặt lại mảnh ở đuôi.
  auto env = [](const char* k, double d) {
    const char* v = std::getenv(k);
    return v && *v ? std::atof(v) : d;
  };
  P.trace = env("KH_VET", 0) != 0;
  P.don = env("KH_DON", a.don);
  // Quét 3 đường bật mặc định cho cả 3 chế độ chung kết (mot_chieu, moi_bo, tu_do/manh_180).
  P.scan_lines = a.scan >= 0 ? a.scan : 3;
  P.scan_top = a.scan_top;
  P.scan_focused = a.scan_near;
  const int threads = a.threads > 0 ? a.threads : static_cast<int>(std::max(1u, std::thread::hardware_concurrency()));
  P.swap_trapped = a.swap_trapped > 0;
  P.void_ops = a.void_ops;
  P.luyen = a.luyen;
  P.luyen_cuoi = a.luyen_cuoi;
  P.luyen_ni = a.luyen_ni;
  P.luyen_qp = a.luyen_qp;
  P.luyen_it = a.luyen_it;
  P.luyen_quet = a.luyen_quet;
  P.luyen_kl = a.luyen_kl;
  P.luyen_tr = a.luyen_tr;
  P.luyen_it0 = a.luyen_it0;
  P.nen_cap_deg = 0.0;       // chung kết chỉ cho phép 0/180 độ: nén chỉ tịnh tiến, không xoay
  P.free_rotation = false;
  preprocess(inst, pp);
  // Mirror 180-deg twins in moi_bo directly from up-types so NFP turned_copy() achieves 100% dedup.
  for (size_t t = 0; t + 1 < inst.types.size(); ++t)
    if (o.info[t].split && !o.info[t].down && o.info[t + 1].split && o.info[t + 1].down)
      mirror_180_type(inst.types[t], inst.types[t + 1]);
  for (const PieceType& t : inst.types)
    if (t.fit_angles.empty()) throw std::runtime_error("mảnh " + t.id + " không vừa khổ vải ở hướng cho phép");

  // Native Pin & Re-nest path (BTC Req 1.2: user locks placements, solver nests remaining pieces around them).
  if (!o.locked_raw.empty()) {
    std::vector<int> free_cnt;
    double pin_floor = 0.0;
    resolve_locked(o, free_cnt, pin_floor);
    inst.L = std::max(inst.L, pin_floor + 2.0 * total / inst.W + 4.0 * widest);
    if (a.nfp) attach_nfp(inst, a.root != 0);
    std::vector<Item> lk_items;
    lk_items.reserve(o.locked.size());
    for (const LockedPiece& lp : o.locked) lk_items.push_back({lp.type, lp.pose});
    const std::vector<int> free_pool = singles(free_cnt);
    TileShared sh;
    if (free_pool.empty()) {
      sh.offer(pin_floor, lk_items);
    } else {
      std::vector<std::thread> pool;
      for (int k = 0; k < threads; ++k)
        pool.emplace_back([&, k] {
          try {
            SearchParams Q = P;
            Q.shrink_min = a.step_mm / std::max(1000.0, total / inst.W);
            Q.shrink_init = 0.004;
            Q.ruin_lns = k % 2 == 1;
            Layout L(inst, std::max(pin_floor + kEdge, total / (0.80 * inst.W)));
            L.rebuild(lk_items, L.strip);
            Searcher S(inst, Q, a.seed * 7919ULL + 31ULL * k + 5, dl);
            S.set_pinned(lk_items.size(), pin_floor);
            const double fill = 0.78 + 0.02 * (k % 5);
            S.complete_strip(L, free_pool, fill, &sh);
            if (L.n_pairs() == 0) sh.offer(L.max_x() + kEdge, L.items);
          } catch (const std::exception& e) {
            std::fprintf(stderr, "luồng khóa %d dừng: %s\n", k, e.what());
          }
        });
      for (auto& th : pool) th.join();
    }
    std::vector<std::vector<Item>> cands;
    if (!sh.best_items.empty()) cands.push_back(sh.best_items);
    // Guaranteed-valid fallback: locked pieces untouched + free pieces packed strictly right of pin_floor.
    std::vector<Item> fb = lk_items;
    std::vector<Item> right = pack_columns(inst, free_pool);
    const double shift_x = pin_floor + kGap + 1e-3;
    for (Item& it : right) {
      it.pose.x += shift_x;
      fb.push_back(it);
    }
    cands.push_back(std::move(fb));
    for (std::vector<Item>& c : cands) {
      if (c.empty()) continue;
      const double len = settle(inst, c, /*keep_origin=*/true);
      if (len <= 0) continue;
      const double secs = std::chrono::duration<double>(Clock::now() - t0).count();
      log("xong (khóa %zu mảnh): dài %.1f mm, độ phủ %.2f%%", o.locked.size(), len, 100 * total / inst.W / len);
      write_order(out, o, c, len, total, secs);
      return 0;
    }
    throw std::runtime_error("không có bản vẽ hợp lệ khi khóa mảnh");
  }

  RowOpts ro = a.ro;
  ro.flip = o.dir == Dir::Manh180;
  // Xếp theo hàng cần hàng dài nhiều mảnh: chỉ lặp khối khi đơn rất dài và đủ nhiều mảnh lớn.
  const double est_len = total / (0.8 * inst.W);
  const std::vector<int> full_cnt = counts_of(o, o.sets);
  const std::vector<int> full_pool = singles(full_cnt);
  double amax = 0, w_num = 0, w_den = 0;
  int n_big = 0;
  for (int t : full_pool) amax = std::max(amax, inst.types[t].area);
  for (int t : full_pool) {
    const PieceType& p = inst.types[t];
    if (p.circle || p.area < ro.big * amax) continue;
    const Box& b = p.axis[0].box;
    const double w = b.x1 - b.x0, h = b.y1 - b.y0;
    if (h > ro.tall * w) continue;
    w_num += p.area * w;
    w_den += p.area;
    ++n_big;
  }
  const double ppr = (total / (0.82 * inst.W)) / std::max(1.0, w_den > 0 ? w_num / w_den : 1.0);
  const bool want_periodic = est_len > a.hang_len && n_big >= 34;
  std::vector<Plan> row_plans;
  if (want_periodic) row_plans = make_plans(o, 0.5 * a.hang_len);
  if (row_plans.size() > 1) row_plans.resize(1);
  // Cả 3 chế độ chung kết đều là {0°, 180°}: bật đầy đủ xếp hàng, phạt căn, ép đoạn.
  const bool lock = true;
  const PieceMix mix = piece_mix(inst, full_pool, ro.big, false);
  bool hang = a.hang != 0;
  int auto_row_threads = 1;
  if (a.hang < 0 && (ppr < 5.5 || n_big < 10) && threads >= 2) auto_row_threads = 3;  // 50% hàng + 50% khối
  if (a.hang < 0 && threads == 1 && n_big < 10) hang = false;  // 1 luồng đơn rất ít mảnh lớn (<10): xếp khối trực tiếp
  std::shared_ptr<RowShared> head;

  // Mảnh mỏng (cạp, nẹp, viền) gom thành chồng lồng khít; mảnh có khấc ghép đôi cài vào nhau.
  const std::vector<int> block = counts_of(o, row_plans.empty() ? o.sets : row_plans[0].block);
  const std::vector<int> left = row_plans.empty() ? std::vector<int>{} : counts_of(o, row_plans[0].rest, true);
  std::vector<int> block_pool = singles(block), left_pool = singles(left);
  Pairing gom;
  size_t stacks = 0;
  gom.n_orig = static_cast<int>(inst.types.size());
  const bool from_start = !a.load_start.empty();
  const int row_threads = a.hang > 0 ? a.hang : auto_row_threads;
  const bool do_gom = !from_start && (o.dir == Dir::MotChieu || o.dir == Dir::MoiBo);
  if (hang && do_gom && a.gather > 0) {
    gom.inst = inst;
    StackOpts so;
    so.wide = a.gather;
    block_pool = stack_pool(gom, block, PrepParams{}, so);
    if (!left.empty()) left_pool = stack_pool(gom, left, PrepParams{}, so);
    stacks = gom.parts.size();
    block_pool = side_pairs(gom, block_pool, PrepParams{}, ro.big);
  }
  const bool tied = hang && !gom.parts.empty();
  Pairing pr;
  pr.n_orig = gom.n_orig;
  if (tied) {
    inst = gom.inst;
    log("gom %zu kiểu chồng mảnh mỏng, %zu kiểu cặp mảnh có khấc", stacks, gom.parts.size() - stacks);
  } else if (!from_start) {  // mảnh ghép để chèn hoặc dựng khối: chỉ bỏ cặp lớn khi không dùng pack_straight (không có phần dư tuần hoàn)
    const bool pure_rows = hang && row_threads == 1 && left_pool.empty();
    pr = make_pairs(inst, pp, 0.05, 2, std::min(5.0, 0.03 * a.time), a.stack > 0,
                    std::min(24, 8 * static_cast<int>(o.sets.size()) * (o.dir == Dir::MoiBo ? 2 : 1)), pure_rows);
  }
  log("%d loại mảnh, %zu mảnh ghép, %d luồng", gom.n_orig, pr.parts.size(), threads);

  if (a.probe_rows > 0) {  // in: luồng, chiều dài, độ phủ nếu mọi mảnh còn lại lọt vào chỗ trống, độ phủ của các mảnh đã xếp, số phép thử
    std::mutex mx;
    std::vector<std::thread> pool;
    const auto shared = share_rows();
    const RowInput mine(inst, block_pool, {}, ro, gom.n_orig);
    for (int k = 0; k < threads; ++k)
      pool.emplace_back([&, k] {
        const RowStack R = stack_rows(inst, mine.pool, a.seed * 1000003ULL + 17ULL * k + 7, after(a.probe_rows), mine.ro, shared.get());
        double big = 0;
        for (const Item& it : R.items) big += inst.types[it.type].area;
        std::lock_guard<std::mutex> lk(mx);
        if (k == 0 && !a.save_start.empty()) save_items(a.save_start, 1, R.len, R.items);
        std::printf("%d %.1f %.3f %.3f %lld\n", k, R.len, 100 * total / inst.W / R.len, 100 * big / inst.W / R.len, R.evals);
      });
    for (auto& th : pool) th.join();
    return 0;
  }

  if (a.nfp) {
    const bool root = a.root >= 0 ? a.root > 0 : true;
    attach_nfp(inst, root);
    if (!tied && !pr.parts.empty()) attach_nfp(pr.inst, root);
  }
  if (a.check_nfp > 0) return check_nfp(inst, a.check_nfp, a.seed) + (tied ? 0 : check_nfp(pr.inst, a.check_nfp, a.seed + 1)) ? 1 : 0;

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
    // Đơn ngắn (<= 4m) ở nhánh xếp khối: luôn xếp thẳng cả đơn (fix lỗi 1 luồng k=0 bị ép lặp khối).
    const bool direct = plans.empty() || ((!hang || auto_row_threads == 3) && est_len <= 4000.0) ||
                        ((est_len < 2.0 * a.target || few) && k % 2 == 1);
    jobs.push_back(direct ? whole : plans[static_cast<size_t>(few ? k / 2 : k) % plans.size()]);
  }
  if (lock)
    log("mảnh lớn nằm dài: %.0f%% diện tích, mảnh nhỏ: %.0f%%, %s", 100 * mix.flat, 100 * mix.small,
        !hang ? "xếp theo khối" : row_threads == 1 ? "xếp theo hàng" : "xếp cả theo hàng lẫn theo khối");
  // Các luồng xếp hàng chia thành vài nhóm, mỗi nhóm hợp tác trong một bản và để lại phần mảnh nhỏ khác nhau.
  const int groups = std::max(1, std::min(a.row_groups, threads));
  std::vector<std::shared_ptr<RowShared>> shared;
  std::vector<RowInput> row_in;
  for (int g = 0; g < groups; ++g) {
    shared.push_back(g == 0 && head ? head : share_rows());
    RowOpts mine = ro;
    if (g % 2) mine.rest *= 0.4;
    row_in.emplace_back(inst, block_pool, left_pool, mine, gom.n_orig);
  }
  // Xếp theo hàng thì bước dựng đáng giá hơn bước ép cuối; càng ít mảnh nhỏ thì càng nên dành thời gian cho luyện kim.
  const bool few_small = row_in[0].small < 0.04;
  const double build = a.build >= 0 ? a.build : !hang ? 0.5 : few_small ? 0.8 : 0.65;
  const double row_part = a.hang_part >= 0 ? a.hang_part : few_small ? 0.8 : 0.6;
  const Deadline dl1 = after(build * left_s(dl));
  std::vector<Start> starts(jobs.size());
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
    // Bản vào có thể còn chồng (đổi cỡ một bộ, hoặc của lõi khác): gỡ hết chồng trước, không thì mọi bước ép sau đều hỏng.
    const Deadline fix = after(0.6 * left_s(dl));
    std::vector<Start> fixed(threads);
    std::atomic<int> level{1 << 30};
    SearchParams F = P;  // thà nới thêm vài mm rồi ép lại còn hơn cố gỡ mãi ở một chiều dài
    F.sep_no_improve = a.fix_ni;
    F.sep_strikes = 1;
    parallel([&](int k) {
      for (int step = 0; step < 40 && step < level && !fix.expired(); ++step) {
        const double grow = 1 + 0.003 * step * (1 + 0.1 * step);
        Layout L(inst, s.len * grow + 1e-6);
        std::vector<Item> its = s.items;
        Placed g;
        for (Item& i : its) {
          const PieceType& t = inst.types[i.type];
          i.pose.x *= grow;
          transform_shape(t, i.pose, g);
          i.pose.x += std::max(0.0, 1e-3 - g.box.x0) - std::max(0.0, g.box.x1 - L.strip + 1e-3);
          i.pose.y += std::max(0.0, 1e-3 - g.box.y0) - std::max(0.0, g.box.y1 - inst.W + 1e-3);
        }
        L.rebuild(its, L.strip);
        Searcher S(inst, F, a.seed * 4099ULL + 13ULL * k + step, fix);
        if (L.n_pairs() > 0 && !S.separate(L)) continue;
        fixed[k].items = L.items;
        fixed[k].len = L.strip;
        for (int v = level; step < v && !level.compare_exchange_weak(v, step);) {}
        return;
      }
    });
    const Start& f = *std::min_element(fixed.begin(), fixed.end(), [](const Start& x, const Start& y) { return x.len < y.len; });
    log("gỡ bản vào: %.1f -> %.1f", s.len, f.len);
    if (!f.items.empty()) starts.assign(1, f);
  } else if (a.coop) starts = coop_starts(o, pr, P, a.seed, jobs, dl1, parallel);
  else parallel([&](int k) {
    const uint64_t seed = a.seed * 1000003ULL + 17ULL * k;
    auto by_rows = [&](Deadline d) {
      const int g = k % groups;
      const bool pairs = a.stack > 0 && (a.stack > 1 || k % 2 == 0) && !tied;
      return build_start(o, pairs ? &pr : nullptr, P, seed + 7, row_plans.empty() ? whole : row_plans[0], d, row_part, &row_in[g], shared[g].get());
    };
    auto by_blocks = [&](Deadline d) {
      return build_start(o, k % 4 < a.pairs && !pr.parts.empty() ? &pr : nullptr, P, seed, jobs[k], d);
    };
    const bool rows = row_threads == 1 || (row_threads == 3 ? k % 2 == 0 : k % 4 != 3);
    starts[k] = hang && rows ? by_rows(dl1) : by_blocks(dl1);
  });
  std::sort(starts.begin(), starts.end(), [](const Start& x, const Start& y) { return x.len < y.len; });
  for (const Start& s : starts) log("khối x%d: dài %.1f, độ phủ %.2f%%", s.copies, s.len, 100 * total / inst.W / s.len);
  if (!a.save_start.empty() && !starts.empty()) save_items(a.save_start, starts[0].copies, starts[0].len, expand_pairs(gom, starts[0].items));
  if (starts.empty() || starts[0].items.empty()) throw std::runtime_error("không dựng được bản vẽ");

  // Bước 2: mọi luồng cùng ép ngắn cả bản vẽ, luôn chia sẻ bản tốt nhất.
  const bool luyen = a.luyen > 0 && !a.load_start.empty();
  const double win = luyen ? 0.0 : a.win >= 0 ? a.win : 0.5;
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
  if (win > 0) press_windows(Qw, win * left_s(dl), 6151ULL);
  if (a.win2 > 0) {
    const double secs = a.win2 * left_s(dl);
    const Deadline d2 = after(secs);
    Layout L(inst, starts[0].len + 1e-6);
    L.rebuild(starts[0].items, starts[0].len + 1e-6);
    NenParams np;
    np.rotate = false;
    if (L.n_pairs() == 0 && nen_xoay(L, np, after(0.3 * secs))) {
      Start s;
      s.items = L.items;
      s.len = L.strip;
      starts.insert(starts.begin(), std::move(s));
    }
    log("nén cả bản vẽ: còn %.1f (%.2f%%)", starts[0].len, 100 * total / inst.W / starts[0].len);
    SearchParams Q = Qw;
    Q.nen = std::max(Q.nen, 3);
    press_windows(Q, left_s(d2), 7877ULL);
  }
  if (tied)  // bước ép cuối: từng mảnh trong chồng được dời riêng
    for (Start& s : starts) s.items = expand_pairs(gom, s.items);
  TileShared sh;
  parallel([&](int k) {
    const Start& s = starts[0];
    SearchParams Q = P;
    Q.shrink_min = a.step_mm / s.len;
    Q.shrink_init = std::max(8.0 * a.step_mm, 0.002 * s.len) / s.len;
    Q.ruin_lns = k % 2 == 1;
    Layout L(inst, s.len);
    L.rebuild(s.items, s.len);
    Searcher S(inst, Q, a.seed * 7919ULL + 31ULL * k + 5, dl);
    if (L.n_pairs() > 0 && !S.separate(L)) return;
    if (luyen) {
      Searcher A(inst, Q, a.seed * 7919ULL + 31ULL * k + 6, after(a.luyen_phan * left_s(dl)));
      A.anneal_strip(L, &sh);
    }
    S.continue_strip(L, &sh);
    log("luồng %d: %lld phép thử, %lld lần gỡ chồng (%lld được)", k, S.stats().evals, S.stats().seps, S.stats().sep_ok);
  });

  std::vector<std::vector<Item>> cands;
  if (!sh.best_items.empty()) cands.push_back(sh.best_items);
  for (const Start& s : starts) cands.push_back(s.items);
  if (a.only_columns) cands.clear();
  cands.push_back(pack_columns(inst, singles(counts_of(o, o.sets))));  // phương án cuối: luôn hợp lệ, không bao giờ ra tay trắng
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
      save_items(a.save_best, 1, ext + 1e-6, c);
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
    else if (k == "--build") a.build = std::atof(val());
    else if (k == "--target") a.target = std::atof(val());
    else if (k == "--step") a.step_mm = std::atof(val());
    else if (k == "--nen") a.nen = std::atoi(val());
    else if (k == "--save-start") a.save_start = val();
    else if (k == "--save-best") a.save_best = val();
    else if (k == "--load-start") a.load_start = val();
    else if (k == "--go-ni") a.fix_ni = std::atoi(val());
    else if (k == "--win") a.win = std::atof(val());
    else if (k == "--win-lo") a.win_lo = std::atof(val());
    else if (k == "--win-hi") a.win_hi = std::atof(val());
    else if (k == "--win-dau") a.win_end = std::atof(val());
    else if (k == "--win-ni") a.win_ni = std::atoi(val());
    else if (k == "--win-strikes") a.win_strikes = std::atoi(val());
    else if (k == "--chong") a.stack = std::atoi(val());
    else if (k == "--don") a.don = std::atof(val());
    else if (k == "--ghep-manh") a.pairs = std::atoi(val());
    else if (k == "--win-pool") a.win_pool = std::atoi(val());
    else if (k == "--coop") a.coop = std::atoi(val());
    else if (k == "--ni") a.ni = std::atoi(val());
    else if (k == "--nfp") a.nfp = std::atoi(val());
    else if (k == "--thu-nfp") a.check_nfp = std::atoi(val());
    else if (k == "--quet") a.scan = std::atoi(val());
    else if (k == "--phat-can") a.root = std::atoi(val());
    else if (k == "--chi-cot") a.only_columns = true;
    else if (k == "--gom") a.gather = std::atof(val());
    else if (k == "--bang") gNfpDir = val();
    else if (k == "--bang-ghi") gNfpSave = std::atoi(val()) != 0;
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
    else if (k == "--td-90") a.rot_min = std::atof(val());
    else if (k == "--win-xoay") a.win_rot = std::atoi(val());
    else if (k == "--win-nen") a.win_nen = std::atoi(val());
    else if (k == "--win2") a.win2 = std::atof(val());
    else if (k == "--doi-kep") a.swap_trapped = std::atoi(val());
    else if (k == "--quet-top") a.scan_top = std::atoi(val());
    else if (k == "--quet-gan") a.scan_near = std::atoi(val());
    else if (k == "--it-manh") a.few = std::atoi(val());
    else if (k == "--pha-hoc") a.void_ops = std::atoi(val());
    else if (k == "--luyen") a.luyen = std::atof(val());
    else if (k == "--luyen-cuoi") a.luyen_cuoi = std::atof(val());
    else if (k == "--luyen-ni") a.luyen_ni = std::atoi(val());
    else if (k == "--luyen-qp") a.luyen_qp = std::atoi(val());
    else if (k == "--luyen-it") a.luyen_it = std::atoi(val());
    else if (k == "--luyen-it0") a.luyen_it0 = std::atoi(val());
    else if (k == "--luyen-quet") a.luyen_quet = std::atoi(val());
    else if (k == "--luyen-kl") a.luyen_kl = std::atoi(val());
    else if (k == "--luyen-tr") a.luyen_tr = std::atof(val());
    else if (k == "--luyen-phan") a.luyen_phan = std::atof(val());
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
