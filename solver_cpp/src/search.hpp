// Constructive placement, overlap-minimisation (guided local search) and the strip-shrinking
// loop that turns a feasible n-set layout into an (n+1)-set layout.
#pragma once
#include <chrono>
#include <cstdint>
#include <limits>
#include <atomic>
#include <mutex>
#include <vector>

#include "layout.hpp"

// Lock-protected best feasible strip shared across cooperative sibling threads working on the same tile.
struct TileShared {
  std::mutex m;
  double best_strip = std::numeric_limits<double>::infinity();
  std::vector<Item> best_items;

  bool offer(double strip, const std::vector<Item>& items) {
    std::lock_guard<std::mutex> lk(m);
    if (strip >= best_strip - 1e-4) return false;
    best_strip = strip;
    best_items = items;
    return true;
  }

  bool pull(double my_strip, double& strip, std::vector<Item>& items) {
    std::lock_guard<std::mutex> lk(m);
    if (best_strip >= my_strip - 0.1 || best_items.empty()) return false;
    strip = best_strip;
    items = best_items;
    return true;
  }
};

// Các luồng cùng chèn mảnh nhỏ vào một bộ hàng: mỗi luồng thử một độ phủ, bản phủ cao nhất dùng chung.
struct FillShared {
  std::mutex m;
  std::atomic<double> good{0};
  double strip = 0;
  std::vector<Item> items;

  void offer(double fill, double s, const std::vector<Item>& v) {
    std::lock_guard<std::mutex> lk(m);
    if (fill <= good.load()) return;
    items = v;
    strip = s;
    good.store(fill);
  }
};

class Rng {
 public:
  explicit Rng(uint64_t seed) : s_(seed) {}
  uint64_t next() {
    uint64_t z = (s_ += 0x9E3779B97F4A7C15ULL);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31);
  }
  double uni() { return static_cast<double>(next() >> 11) * 0x1.0p-53; }
  size_t below(size_t n) { return static_cast<size_t>((static_cast<unsigned __int128>(next()) * n) >> 64); }  // nhân rồi dịch, nhanh hơn chia lấy dư
  double normal();

 private:
  uint64_t s_;
};

struct Deadline {
  std::chrono::steady_clock::time_point t;
  const std::atomic<bool>* stop = nullptr;  // luồng khác đã xong việc: coi như hết giờ
  bool expired() const { return (stop && stop->load(std::memory_order_relaxed)) || std::chrono::steady_clock::now() >= t; }
};

struct SearchParams {
  int lbf_samples = 120;
  int container_samples = 50;
  int focused_samples = 25;
  // pool_tries 20 + sep_no_improve 100 (was 0 + 40): +0.61 +- 0.14 pp block density, 40 holdout files x 2 seeds x 40 s
  int sep_no_improve = 100;  // iterations without improvement before a strike
  int sep_strikes = 3;
  double refine_min = 0.05;  // smallest coordinate-descent step (mm)
  double refine_init = 0.05, refine_cut = 0.5, refine_grow = 1.5;  // bước đầu (phần cỡ mảnh), hệ số khi trượt / trúng
  double refine_coarse = 0;  // > 0: bỏ các bước nhỏ hơn mức này (mm) khi mảnh còn chồng sâu (xem refine)
  double w_low = 1.2, w_high = 2.0, w_decay = 0.95;  // GLS weight update
  double shrink_init = 0.01;   // largest strip shrink step, fraction of the current strip
  double shrink_min = 0.001;   // smallest shrink step, fraction of the current strip
  int max_fails = 12;          // failed shrinks at minimum step before an attempt is abandoned
  int disrupt_every = 3;       // failures at minimum step between two disruptions
  int pool_tries = 20;         // >0: a failed separation at minimum step keeps working at that length (persist)
  bool ruin_lns = false;       // true: alternate vertical-band ruin-and-recreate inside persist() (enabled on portfolio slots)
  int scan_lines = 0;          // > 0: tìm chỗ bằng cách quét chừng này đường thẳng trên NFP, thay các mẫu ngẫu nhiên
  int scan_top = 2;            // số vị trí thử thật trên mỗi đường
  int scan_focused = 0;        // số mẫu ngẫu nhiên quanh vị trí tốt nhất, thử thêm sau khi quét
  bool swap_trapped = false;   // swap_large: mảnh nhỏ bị mảnh lớn đè thì dời sang chỗ trống vừa để lại
  bool free_rotation = false;  // true: continuous tilt too (axis-aligned packs denser on garment data)
  double don = 0;              // xác suất co bằng cách đặt lại các mảnh ở đuôi (refill_tail) thay vì đẩy cả nửa phải
  int don_samples = 300;       // số vị trí thử cho mỗi mảnh đặt lại
  bool trace = false;          // print strip-shrinking progress to stderr
  int nen = 0;                 // nén khối có xoay nhẹ (nen_xoay.hpp): 0 tắt, 1 chỉ cuối khối, 2 thêm gỡ chồng các lần co thất bại
  bool nen_lp = false;         // bản vẽ không tuần hoàn: nén và gỡ chồng bằng quy hoạch tuyến tính (nen_lp.hpp) thay cho nen_xoay.hpp
  int nen_wait = 40;           // số vòng GLS không cải thiện trước khi thử gỡ chồng
  int nen_pairs = 12;          // chỉ gỡ chồng khi còn tối đa bấy nhiêu cặp
  double nen_cap_deg = 90.0;   // độ lệch canh sợi tối đa khi nén (>= 45: không giới hạn)
  double dich = 0;             // > 0: continue_strip dừng ngay khi dải ngắn tới mức này (mm)
  bool compaction = true;      // left-bottom gravity pass after every successful separation
};

struct SearchStats {
  long long nen_try = 0, nen_ok = 0;  // số lần gỡ chồng bố cục co thất bại
  long long evals = 0, moves = 0, seps = 0, sep_ok = 0, attempts = 0, attempt_ok = 0;
};

int count_sets(const Instance& inst, const std::vector<Item>& items);

class Searcher {
 public:
  Searcher(const Instance& inst, const SearchParams& p, uint64_t seed, Deadline dl);

  // Packs n_sets sets left-to-right, then keeps the complete sets that fit in [0, L].
  void build_initial(Layout& L, int n_sets);
  // Adds one set and shrinks the strip back to L. On success L holds the new layout.
  bool try_next_set(Layout& L);
  // Tail Window Compaction: freezes left ~65-75% of pieces, adds one set, shrinks only the rightmost window.
  bool try_tail_window(Layout& L, int target_free = 140);
  // Strip packing of exactly n_sets sets until the deadline; L ends feasible with minimal strip.
  void minimize_strip(Layout& L, int n_sets);
  void minimize_pool(Layout& L, std::vector<int> pool);  // same for an explicit list of item types
  // Đặt thêm các mảnh `pool` (lớn trước) vào chỗ trống của bản vẽ L hợp lệ, cố giữ nguyên chiều dài, rồi ép ngắn.
  // fill: độ phủ thử đầu tiên. team, coop: các luồng khác đang chèn cùng những mảnh này.
  void complete_strip(Layout& L, std::vector<int> pool, double fill, FillShared* team = nullptr, TileShared* coop = nullptr);
  void minimize_periodic_strip(Layout& L, int n_sets);   // periodic wrap-around shrinking from scratch
  void minimize_periodic_pool(Layout& L, std::vector<int> pool);
  void continue_strip(Layout& L, TileShared* coop = nullptr);  // keeps shrinking a feasible strip layout
  bool shrink_to(Layout& T, double goal, TileShared* coop = nullptr);
  bool separate(Layout& L);
  // Ép một đoạn của bản vẽ thẳng: `fix[i]` = 0 mảnh trong đoạn (được dời), 1 mảnh cố định bên trái, 2 mảnh bên
  // phải (dồn sang trái nguyên khối). T là bản vẽ con hợp lệ; trả về số mm rút được, T giữ bố cục mới.
  double shrink_window(Layout& T, const std::vector<char>& fix, double step, double min_step, int max_fails, double need = 1e300);
  const SearchStats& stats() const { return st_; }

 private:
  SearchStats st_;
  const Instance& inst_;
  SearchParams P_;
  Rng rng_;
  Deadline dl_;
  Placed tmp_, best_g_, cand_;
  bool window_ = false;      // đang ép một đoạn: fixed_ theo nghĩa của shrink_window, nén được
  std::vector<char> fixed_;  // non-empty in tail-window mode: 1 = frozen obstacle, 0 = movable
  double nen_limit_ = 0.0;   // > 0: separate() được gỡ chồng bằng QP, nhận chiều dài < nen_limit_
  double win_x0_ = 0.0;      // left x bound for sampling/squeezing in tail-window mode
  const std::atomic<double>* beaten_ = nullptr;  // separate(): bỏ dở khi giá trị này đạt beaten_at_ (luồng khác đã có bản không kém)
  double beaten_at_ = 0;

  bool is_fixed(int i) const { return i >= 0 && static_cast<size_t>(i) < fixed_.size() && fixed_[i] != 0; }

  double choose_angle(const PieceType& t);
  bool fit_container(const PieceType& t, const Layout& L, Pose& p, Placed& g);
  bool shift_container(const Placed& src, const Layout& L, double dx, double dy, Pose& p, Placed& g);
  void place_lbf(Layout& L, int type, double& front);
  void insert_least(Layout& L, int type);
  void insert_scan(Layout& L, int type, int lines);
  void slide(Layout& L, int self, const PieceType& t, Pose& p, Placed& g, double& obj);
  void compact(Layout& L);
  void disrupt(Layout& T);
  bool swap_large(Layout& T);
  bool disrupt_hotspot(Layout& T);
  bool ruin_band(Layout& T);
  bool persist(Layout& T);
  bool nen(Layout& T, Deadline dl, double limit = 0);
  void move_item(Layout& L, int i);
  bool scan_move(Layout& L, int i, Pose& best, double& best_c);
  void refine(Layout& L, int i, Pose& p, Placed& g, double& cost);
  void squeeze(Layout& L, double new_strip);
  bool refill_tail(Layout& L, double new_strip);
};
