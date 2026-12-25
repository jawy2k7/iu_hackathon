// nest: fabric marker solver for IT Hackathon 2026.
// Usage: nest <input.json> [output.json|-] [--time SEC] [--threads N] [--seed S] [--quiet]
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <functional>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include "ep_tam.hpp"
#include "learned.hpp"
#include "output.hpp"
#include "pairs.hpp"
#include "search.hpp"
#include "shape.hpp"
#include "so_do.hpp"
#include "chia.hpp"
#include "tiling.hpp"

namespace {

using Clock = std::chrono::steady_clock;

struct Args {
  std::string in, out = "-";
  double time = 100.0;
  int threads = 0;
  uint64_t seed = 1;
  bool quiet = false;
  bool stats = false;
  double tile_frac = 0.97;  // max tile budget when tail is far; adaptive trigger yields 8% at 92% when tail >= 72%
  double tile_mm = 800;     // tile length the preferred tile sizes aim at (proven on 1,000 files)
  double stage_a = 0.50;    // share of the tile phase for stage A (leaves 50% for periodic Stage B)
  double paired_share = 0.50;  // share of stage A threads packing pairs (auto 0.75 when SPOON activates)
  bool paired_share_set = false;  // true if user explicitly passed --paired-share
  int wrap_threads = 0;     // 0 = auto (half periodic, half straight); >0 = exact periodic Stage B threads
  bool dir_per_slot = false;  // true: assign 1 periodic Stage B thread to direct-periodic from scratch
  bool dbl_stage_a = true;    // on >= 6 threads: concentrate Stage A multi-seed on top-3 tile sizes (proven +0.33 pp, +3 sets on EVAL-20)
  bool halving = true;     // reserved flag
  bool tail_window = true;  // freeze left ~70% of pieces and compact only the rightmost tail window
  bool adaptive_tail = true;  // stop Stage B early at 92% only when tail slack >= 72% of one set
  bool ml = true;          // learned rotation prior + configuration choice
  bool khoi_moi = true;    // dựng khối bằng lõi so-do (pack_block); --khoi cu: cách dựng cũ
  double khoi_cu = 0.0;    // phần thời gian đầu vẫn chạy cách cũ, hai bên chung kho khối
  double khoi_a = 0.40;    // phần thời gian (còn lại) cho lượt dựng đầu
  double khoi_c = 0.20;    // phần thời gian (còn lại) cuối để làm khối tuần hoàn
  double khoi_mm = 1000;   // chiều dài khối nhắm tới
  int khoi_so = 3;         // số giá trị k được dựng
  int khoi_vong = 4;       // số lượt dồn cho n+1
  double sat = 0.0;        // --khoi moi: phần thời gian cuối mỗi khối dựng mới để ép theo đúng hình gốc (0: tắt)
  double ca_tam = 0.0;     // --khoi moi: phần thời gian cuối để lõi so-do xếp thẳng cả tấm n+1 bộ (0: tắt)
  double ca_tam_phu = 0.885;  // chỉ thử khi n+1 bộ cần phủ không quá mức này
  double ca_tam_khoi = 0.0;   // xếp cả tấm: luồng không xếp theo hàng thì dựng khối dài chừng này (mm) rồi lặp (0: xếp thẳng cả tấm)
  int ca_tam_lan = 0;         // xếp cả tấm: số luồng trong mỗi 4 luồng dựng bản đầu theo làn dọc vải (lan.hpp; 0: không)
  bool ca_tam_lp = false;     // xếp cả tấm: nén cả bản vẽ bằng quy hoạch tuyến tính (nen_lp.hpp)
  bool ca_tam_nhieu = false;  // xếp cả tấm, có lan và lp: dựng nhiều bản ngắn rồi dồn giờ cho các bản đứng đầu (DraftPool trong so_do.cpp)
  double ca_tam_gan = 0.0;    // khối ghép n+1 bộ chỉ còn dài hơn tấm chừng này % thì dồn hết giờ cho khối (0: tắt)
  double ca_tam_ep = 0.0;     // phần giờ của bước cả tấm chừa lại để ép tiếp, khi bản cả tấm còn dài hơn tấm
  bool sat_ep = false;     // --khoi moi: lượt ép tiếp một khối đã có thì ép hẳn trên hình gốc
  bool khoi_ep = true;     // lượt dồn đầu của mỗi khối ép tiếp bản cũ (false: luôn dựng mới)
  bool noi = false;        // --noi 1: ghép khối kiểu mới (assemble_noi) và chọn k theo ước lượng
  std::string luu_khoi, doc_khoi;  // ghi / đọc kho khối, để đo riêng bước ghép
  bool periodic = true;    // periodic tiles (blocks that interlock when repeated)
  bool pairs = true;       // tile stage packs nesting pairs / spoon stacks as rigid items
  bool spoon = true;       // parallel spoon-stacking for deeply concave strips (SPOON v2)
  int group = 2;           // largest number of pieces merged into one rigid item (2: pairs only)
  double max_tilt_deg = 90.0;  // MBR grainline tilt limit in degrees (>= 45 = unrestricted)
  bool strict_tilt = false;    // true: tilt < max_tilt_deg; false: tilt <= max_tilt_deg
  int n_ub_cap = -1;       // optional tighter proven upper bound from caller
  std::string floor_file;  // optional two-way set-count sync file with external solver
  PrepParams prep;         // preprocessing actually used (pairs are built from the same outlines)
  int config = -1;         // forced configuration index (-1: learned choice)
  SearchParams params;
  bool ep_tam = true;       // thêm bộ n+1 bằng cách ép cả tấm (ep_tam.hpp) thay cho pha toàn cục
  double ep_phan = 0.15;    // phần thời gian tìm kiếm dành cho ép tấm
  double ep_max = 5.0;      // chỉ ép khi bản n+1 bộ dài hơn tấm không quá chừng này %
  std::string ep_luu, ep_doc;  // ghi / đọc bản n+1 bộ trước khi ép, để đo riêng bước ép
  EpOpts ep;
};

struct Shared {
  std::mutex m;
  int best_n = -1;
  std::vector<Item> best;
  std::string floor_file;
  int ext_n = 0;
  Clock::time_point last_poll{};

  int read_floor_unlocked() const {
    if (floor_file.empty()) return 0;
    std::ifstream ifs(floor_file);
    int v = 0;
    return (ifs >> v) ? v : 0;
  }

  void write_floor_unlocked(int n) const {
    if (floor_file.empty() || n <= 0) return;
    const std::string tmp = floor_file + ".cpptmp";
    {
      std::ofstream ofs(tmp, std::ios::trunc);
      if (!ofs) return;
      ofs << n << '\n';
    }
    std::rename(tmp.c_str(), floor_file.c_str());
  }

  int poll_floor(bool force = false) {
    if (floor_file.empty()) return 0;
    std::lock_guard<std::mutex> lk(m);
    const Clock::time_point now = Clock::now();
    if (force || last_poll == Clock::time_point{} ||
        now - last_poll >= std::chrono::milliseconds(50)) {
      last_poll = now;
      ext_n = std::max(ext_n, read_floor_unlocked());
    }
    return ext_n;
  }

  bool offer(int n, const std::vector<Item>& items) {
    std::lock_guard<std::mutex> lk(m);
    if (n <= best_n) return false;
    best_n = n;
    best = items;
    if (!floor_file.empty()) {
      const int disk_n = read_floor_unlocked();
      ext_n = std::max(ext_n, disk_n);
      if (best_n > disk_n) write_floor_unlocked(best_n);
    }
    return true;
  }
  bool newer(int mine, int& n, std::vector<Item>& items) {
    std::lock_guard<std::mutex> lk(m);
    if (best_n <= mine) return false;
    n = best_n;
    items = best;
    return true;
  }
};

double seconds_since(Clock::time_point t0) {
  return std::chrono::duration<double>(Clock::now() - t0).count();
}

// Các mốc của một lượt chạy, in thành một dòng ngay trước dòng cuối (để đo và chỉnh ngưỡng).
std::string moc;
void ghi_moc(const char* ten, Clock::time_point t0, int n, double vuot) {
  char b[64];
  std::snprintf(b, sizeof b, " %s@%.0f:%d:%+.2f", ten, seconds_since(t0), n, vuot);
  moc += b;
}

void usage() {
  std::fprintf(stderr,
               "usage: nest <input.json> [output.json|-] [--time SEC] [--threads N] [--seed S] [--quiet]\n"
               "  --time     wall-clock budget in seconds including output (default 100)\n"
               "  --threads  worker threads (default: min(hardware threads, 8))\n"
               "  --nen N    joint translate+tilt compaction of tiles: 0 off (default), 1 final only, 2 interleaved\n"
               "  --khoi moi|cu  dựng khối bằng lõi so-do (moi) hay cách cũ (cu, mặc định)\n"
               "  --free     allow continuous rotation (default: multiples of 90 degrees when they fit)\n"
               "  --tile-frac F  share of the budget for tile packing (default 0.92, 0 = off)\n"
               "  --tile-mm MM  tile length the preferred tile sizes aim at (default 800)\n"
               "  --stage-a F   share of the tile phase for stage A, fresh packing (default 0.5)\n"
               "  --paired-share F  share of stage A threads packing nesting pairs (default 0.5)\n"
               "  --no-ml    disable the learned rotation prior and configuration choice\n"
               "  --no-periodic  only straight tiles (no wrap-around blocks)\n"
               "  --no-pairs only single pieces in the tile phase (no nesting pairs)\n"
               "  --no-spoon disable spoon-stacking of curved concave strips\n"
               "  --no-halving  single-wave stage A (disable two-wave multi-seed screening)\n"
               "  --no-tail-window  whole-sheet global phase only (disable tail window compaction)\n"
               "  --group N  merge nesting pieces into groups of up to N pieces (default 2: pairs)\n"
               "  --max-tilt DEG  only rotate to MBR when piece tilt <= DEG (e.g. 8 for workshop rule)\n"
               "  --max-tilt-strict DEG  only rotate to MBR when piece tilt < DEG (e.g. 5)\n"
               "  --n-ub UB  cap upper bound at proven bound UB for early stopping\n"
               "  --floor-file F sync best set count with an external solver via file F\n"
               "  --ep-tam 1  add one more set by pressing an over-long n+1 marker (--ep-phan 0.15 share of time, --ep-max 5 %%)\n"
               "  --config C force a configuration: base, fine, coarse, local, patient\n"
               "  --stats    print per-worker search statistics\n");
}

bool parse_args(int argc, char** argv, Args& a) {
  std::vector<std::string> pos;
  for (int i = 1; i < argc; ++i) {
    std::string s = argv[i];
    auto next = [&]() -> const char* { return i + 1 < argc ? argv[++i] : nullptr; };
    if (s == "-h" || s == "--help") return false;
    if (s == "--quiet") a.quiet = true;
    else if (s == "--stats") a.stats = true;
    else if (s == "--free") a.params.free_rotation = true;
    else if (s == "--nen") { const char* v = next(); if (!v) return false; a.params.nen = std::atoi(v); }
    else if (s == "--trace") a.params.trace = true;
    else if (s == "--khoi") { const char* v = next(); if (!v || (std::strcmp(v, "moi") && std::strcmp(v, "cu"))) return false; a.khoi_moi = !std::strcmp(v, "moi"); }
    else if (s == "--khoi-cu") { const char* v = next(); if (!v) return false; a.khoi_cu = std::clamp(std::atof(v), 0.0, 0.8); }
    else if (s == "--khoi-a") { const char* v = next(); if (!v) return false; a.khoi_a = std::clamp(std::atof(v), 0.1, 1.0); }
    else if (s == "--khoi-c") { const char* v = next(); if (!v) return false; a.khoi_c = std::clamp(std::atof(v), 0.0, 0.6); }
    else if (s == "--khoi-mm") { const char* v = next(); if (!v) return false; a.khoi_mm = std::max(100.0, std::atof(v)); }
    else if (s == "--khoi-so") { const char* v = next(); if (!v) return false; a.khoi_so = std::clamp(std::atoi(v), 1, 5); }
    else if (s == "--noi") { const char* v = next(); if (!v) return false; a.noi = std::atoi(v) > 0; }
    else if (s == "--luu-khoi") { const char* v = next(); if (!v) return false; a.luu_khoi = v; }
    else if (s == "--doc-khoi") { const char* v = next(); if (!v) return false; a.doc_khoi = v; }
    else if (s == "--sat") { const char* v = next(); if (!v) return false; a.sat = std::clamp(std::atof(v), 0.0, 0.9); }
    else if (s == "--ca-tam") { const char* v = next(); if (!v) return false; a.ca_tam = std::clamp(std::atof(v), 0.0, 0.9); }
    else if (s == "--ca-tam-phu") { const char* v = next(); if (!v) return false; a.ca_tam_phu = std::atof(v); }
    else if (s == "--ca-tam-gan") { const char* v = next(); if (!v) return false; a.ca_tam_gan = std::clamp(std::atof(v), 0.0, 20.0); }
    else if (s == "--ca-tam-khoi") { const char* v = next(); if (!v) return false; a.ca_tam_khoi = std::clamp(std::atof(v), 0.0, 1e5); }
    else if (s == "--ca-tam-lan") { const char* v = next(); if (!v) return false; a.ca_tam_lan = std::clamp(std::atoi(v), 0, 4); }
    else if (s == "--ca-tam-lp") { const char* v = next(); if (!v) return false; a.ca_tam_lp = std::atoi(v) != 0; }
    else if (s == "--ca-tam-nhieu") { const char* v = next(); if (!v) return false; a.ca_tam_nhieu = std::atoi(v) != 0; }
    else if (s == "--ca-tam-ep") { const char* v = next(); if (!v) return false; a.ca_tam_ep = std::clamp(std::atof(v), 0.0, 0.5); }
    else if (s == "--sat-ep") { const char* v = next(); if (!v) return false; a.sat_ep = std::atoi(v) > 0; }
    else if (s == "--khoi-ep") { const char* v = next(); if (!v) return false; a.khoi_ep = std::atoi(v) > 0; }
    else if (s == "--khoi-vong") { const char* v = next(); if (!v) return false; a.khoi_vong = std::clamp(std::atoi(v), 0, 20); }
    else if (s == "--no-ml") a.ml = false;
    else if (s == "--no-periodic") a.periodic = false;
    else if (s == "--no-pairs") a.pairs = false;
    else if (s == "--no-spoon") a.spoon = false;
    else if (s == "--no-halving") a.halving = false;
    else if (s == "--no-tail-window") a.tail_window = false;
    else if (s == "--group") { const char* v = next(); if (!v) return false; a.group = std::clamp(std::atoi(v), 2, 8); }
    else if (s == "--max-tilt") { const char* v = next(); if (!v) return false; a.max_tilt_deg = std::atof(v); a.strict_tilt = false; }
    else if (s == "--max-tilt-strict") { const char* v = next(); if (!v) return false; a.max_tilt_deg = std::atof(v); a.strict_tilt = true; }
    else if (s == "--n-ub") { const char* v = next(); if (!v) return false; a.n_ub_cap = std::atoi(v); }
    else if (s == "--floor-file") { const char* v = next(); if (!v) return false; a.floor_file = v; }
    else if (s == "--config") {
      const char* v = next();
      if (!v) return false;
      a.config = config_index(v);
      if (a.config < 0) return false;
    }
    else if (s == "--stage-a") { const char* v = next(); if (!v) return false; a.stage_a = std::clamp(std::atof(v), 0.1, 0.95); }
    else if (s == "--wrap-threads") { const char* v = next(); if (!v) return false; a.wrap_threads = std::max(0, std::atoi(v)); }
    else if (s == "--dir-per") a.dir_per_slot = true;
    else if (s == "--dbl-stage-a") a.dbl_stage_a = true;
    else if (s == "--no-dbl-stage-a") a.dbl_stage_a = false;
    else if (s == "--paired-share") { const char* v = next(); if (!v) return false; a.paired_share = std::clamp(std::atof(v), 0.0, 1.0); a.paired_share_set = true; }
    else if (s == "--tile-mm") { const char* v = next(); if (!v) return false; a.tile_mm = std::max(50.0, std::atof(v)); }
    else if (s == "--tile-frac") { const char* v = next(); if (!v) return false; a.tile_frac = std::clamp(std::atof(v), 0.0, 1.0); }
    else if (s == "--time") { const char* v = next(); if (!v) return false; a.time = std::atof(v); }
    else if (s == "--ep-tam") { const char* v = next(); if (!v) return false; a.ep_tam = std::atoi(v) > 0; }
    else if (s == "--ep-phan") { const char* v = next(); if (!v) return false; a.ep_phan = std::clamp(std::atof(v), 0.0, 0.9); }
    else if (s == "--ep-max") { const char* v = next(); if (!v) return false; a.ep_max = std::atof(v); }
    else if (s == "--ep-luu") { const char* v = next(); if (!v) return false; a.ep_luu = v; }
    else if (s == "--ep-doc") { const char* v = next(); if (!v) return false; a.ep_doc = v; a.ep_tam = true; }
    else if (s == "--threads") { const char* v = next(); if (!v) return false; a.threads = std::atoi(v); }
    else if (s == "--seed") { const char* v = next(); if (!v) return false; a.seed = std::strtoull(v, nullptr, 10); }
    else pos.push_back(s);
  }
  if (pos.empty() || pos.size() > 2 || a.time <= 0) return false;
  a.in = pos[0];
  if (pos.size() == 2) a.out = pos[1];
  return true;
}

void wrap_items_in_period(const Instance& inst, std::vector<Item>& items, double period) {
  if (!(period > 0.0)) return;
  Placed g;
  for (Item& it : items) {
    transform_shape(inst.types[it.type], it.pose, g);
    it.pose.x -= period * std::floor(g.box.x0 / period);
  }
}

// Phase 1: strip-pack a block of tile.k sets (from scratch, or continuing tile.items) until the deadline.
// A periodic tile keeps shrinking its period; supports both direct-periodic-from-scratch and cooperative Stage B.
void tile_worker(const Instance& inst, const Pairing* pr, SearchParams P, uint64_t seed, Deadline dl, Tile& tile,
                 TileShared* coop = nullptr) {
  SearchParams Pg = P;  // mảnh ghép cứng: không nén (góc bên trong khối ghép không kiểm được ở đây)
  Pg.nen = 0;
  try {
    if (tile.items.empty() && tile.paired && pr && !pr->parts.empty()) {
      const std::vector<int> pool = pair_pool(*pr, tile.k, tile.pair_var, tile.max_stack_sz);
      if (tile.periodic) {
        // Direct periodic packing of composites (60% of wave), then expand and keep shrinking periodic (40%).
        const auto now = Clock::now();
        const Deadline dl_p{now + std::chrono::duration_cast<Clock::duration>((dl.t - now) * 0.60)};
        Searcher Sp(pr->inst, Pg, seed, dl_p);
        Layout LP(pr->inst, inst.L);
        Sp.minimize_periodic_pool(LP, pool);
        std::vector<Item> exp = expand_pairs(*pr, LP.items);
        double per = LP.strip;
        wrap_items_in_period(inst, exp, per);
        Searcher S2(inst, P, seed + 17ULL, dl);
        Layout L(inst, inst.L);
        L.periodic = true;
        L.rebuild(exp, per);
        if (L.n_pairs() > 0) {
          per += 0.05;
          wrap_items_in_period(inst, exp, per);
          L.rebuild(exp, per);
          if (L.n_pairs() > 0) S2.separate(L);
        }
        if (L.n_pairs() == 0) {
          S2.continue_strip(L, coop);
          tile = {tile.k, L.strip, L.items, true, true, tile.pool_mode, tile.pair_var, tile.max_stack_sz};
        }
        return;
      }
      // Pack composites / spoon stacks (75% of Stage A budget), then expand and polish singles (25%).
      const auto now = Clock::now();
      const Deadline dl_pair{now + std::chrono::duration_cast<Clock::duration>((dl.t - now) * 0.75)};
      Searcher S(pr->inst, Pg, seed, dl_pair);
      Layout L(pr->inst, inst.L);
      S.minimize_pool(L, pool);
      std::vector<Item> expanded = expand_pairs(*pr, L.items);
      const double pair_len = L.max_x() + kEdge;
      if (!dl.expired()) {
        Searcher S2(inst, P, seed + 1315423911ULL, dl);
        Layout L2(inst, inst.L);
        L2.rebuild(expanded, pair_len);
        if (L2.n_pairs() == 0) {
          S2.continue_strip(L2, coop);
          tile = {tile.k, L2.max_x() + kEdge, L2.items, false, true, tile.pool_mode, tile.pair_var, tile.max_stack_sz};
          return;
        }
      }
      tile = {tile.k, pair_len, std::move(expanded), false, true, tile.pool_mode, tile.pair_var, tile.max_stack_sz};
      return;
    }
    Searcher S(inst, P, seed, dl);
    Layout L(inst, inst.L);
    if (tile.items.empty()) {
      if (tile.periodic) {
        S.minimize_periodic_strip(L, tile.k);
      } else {
        L.periodic = false;
        S.minimize_strip(L, tile.k);
      }
    } else {
      L.periodic = tile.periodic;
      L.rebuild(tile.items, tile.len);
      S.continue_strip(L, coop);
      if (coop) {
        double ns = 0;
        std::vector<Item> nits;
        if (coop->pull(L.strip + 0.2, ns, nits) && ns < L.strip) {
          L.strip = ns;
          L.items = std::move(nits);
        }
      }
    }
    tile = {tile.k, tile.periodic ? L.strip : L.max_x() + kEdge, L.items, tile.periodic, tile.paired, tile.pool_mode,
            tile.pair_var, tile.max_stack_sz};
  } catch (const std::exception& e) {
    std::fprintf(stderr, "tile k=%d stopped: %s\n", tile.k, e.what());
  }
}

// Joins its threads when it goes out of scope, also when an exception unwinds past them.
struct Joiner {
  std::vector<std::thread> pool;
  ~Joiner() {
    for (auto& th : pool)
      if (th.joinable()) th.join();
  }
};

void run_tiles(const Instance& inst, const Pairing* pr, const SearchParams& P, uint64_t seed, Deadline dl,
               std::vector<Tile>& jobs, const std::vector<TileShared*>* coops = nullptr,
               const std::vector<char>* ruin_flags = nullptr) {
  Joiner j;
  for (size_t i = 0; i < jobs.size(); ++i) {
    TileShared* c = (coops && i < coops->size()) ? (*coops)[i] : nullptr;
    SearchParams Pi = P;
    if (ruin_flags && i < ruin_flags->size()) Pi.ruin_lns = (*ruin_flags)[i] != 0;
    j.pool.emplace_back(tile_worker, std::cref(inst), pr, Pi, seed + i, dl, std::ref(jobs[i]), c);
  }
}

void keep_shortest(std::vector<Tile>& best, const std::vector<Tile>& res) {
  for (const Tile& t : res) {
    if (t.items.empty()) continue;
    bool merged = false;
    for (Tile& b : best)
      if (b.k == t.k && b.periodic == t.periodic) {
        if (t.len < b.len) b = t;
        merged = true;
      }
    if (!merged) best.push_back(t);
  }
}

// Tile sizes worth trying: estimated tile length (at ~80% density, floored by the widest piece's
// minimum horizontal span so long thin bars like s06_diagonal_only start at k=1) closest to tile_mm.
std::vector<int> tile_sizes(const Instance& inst, int n_ub, double tile_mm) {
  constexpr int kMaxTileItems = 400;
  const int k_max = std::max(1, std::min(n_ub, kMaxTileItems / std::max(1, inst.pieces_per_set)));
  double min_single_len = 0;
  Placed g;
  for (const PieceType& t : inst.types) {
    double best_w = std::numeric_limits<double>::infinity();
    bool any_axis = t.fit_axis[0] || t.fit_axis[1] || t.fit_axis[2] || t.fit_axis[3];
    if (any_axis) {
      for (int k = 0; k < 4; ++k) {
        if (!t.fit_axis[k]) continue;
        transform_shape(t, {k * kPi / 2.0, 0, 0}, g);
        best_w = std::min(best_w, g.box.x1 - g.box.x0);
      }
    } else if (!t.fit_angles.empty()) {
      const size_t step = std::max<size_t>(1, t.fit_angles.size() / 36);
      for (size_t i = 0; i < t.fit_angles.size(); i += step) {
        transform_shape(t, {t.fit_angles[i], 0, 0}, g);
        best_w = std::min(best_w, g.box.x1 - g.box.x0);
      }
    }
    if (std::isfinite(best_w)) min_single_len = std::max(min_single_len, best_w);
  }
  std::vector<int> ks;
  for (int k = 1; k <= std::min(k_max, 12); ++k) ks.push_back(k);
  for (int m : {4, 5, 6, 8, 10, 12, 16}) ks.push_back(std::clamp(n_ub / m, 1, k_max));
  ks.push_back(k_max);
  std::sort(ks.begin(), ks.end());
  ks.erase(std::unique(ks.begin(), ks.end()), ks.end());
  auto est_len = [&](int k) { return std::max(min_single_len, k * inst.set_area / (inst.W * 0.8)); };
  auto score = [&](int k) { return std::fabs(std::log(est_len(k) / tile_mm)); };
  std::stable_sort(ks.begin(), ks.end(), [&](int a, int b) {
    const double sa = score(a), sb = score(b);
    return std::fabs(sa - sb) > 1e-9 ? sa < sb : a < b;
  });
  return ks;
}

// Periodic conversions of the tiles in the n+1 target combination, current best combination, and densest tile.
std::vector<Tile> periodic_jobs(const std::vector<Tile>& best, const std::vector<int>& focus, int n) {
  std::vector<int> wrap = focus;
  int densest = -1;
  for (size_t t = 0; t < best.size(); ++t)
    if (!best[t].periodic && best[t].len >= 1.0 &&
        (densest < 0 || best[t].k / best[t].len > best[densest].k / best[densest].len))
      densest = static_cast<int>(t);
  if (densest >= 0 && std::find(wrap.begin(), wrap.end(), densest) == wrap.end()) wrap.push_back(densest);
  std::vector<Tile> jobs;
  for (int j = 0; j < n && !wrap.empty(); ++j) {
    const Tile& s = best[static_cast<size_t>(wrap[static_cast<size_t>(j) % wrap.size()])];
    jobs.push_back({s.k, s.len + kGap + 1e-6, s.items, true, s.paired, s.pool_mode, s.pair_var, s.max_stack_sz});
  }
  return jobs;
}

// Stage A:
// - On >= 6 threads: concentrates multi-seed onto top-3 tile sizes; when SPOON v2 activates on curved-strip
//   instances, shifts to 75% paired/spoon threads (6+2 on 8t: 3 full-stack + 3 nimble-stack <=6 + 2 single)
//   while preserving the proven 5+3 split on non-curved instances.
// - On <= 5 threads: 75% paired/spoon when SPOON activates (3+1 on 4t), else balanced paired_share.
// Stage B:
// - Prioritizes tile sizes needed to unlock (n_cur + 1) sets via target_tiles(), plus current knapsack pick.
std::vector<Tile> two_stages(const Instance& inst, const Args& a, const Pairing& pr, const std::vector<int>& ks,
                             int n_ub, int threads, Deadline dl) {
  const auto now = Clock::now();
  const auto stage_a_dur = std::chrono::duration_cast<Clock::duration>((dl.t - now) * a.stage_a);
  const Deadline mid{now + stage_a_dur};
  const bool has_pairs = !pr.parts.empty();

  std::vector<Tile> best;  // shortest tile per (k, periodic)
  std::vector<Tile> jobs(static_cast<size_t>(threads));
  std::vector<char> ruin_a(static_cast<size_t>(threads), 0);
  if (a.dbl_stage_a && threads >= 6) {
    if (has_pairs && pr.has_spoon && !a.paired_share_set) {
      // Curved-strip SPOON v2 8-thread schedule: 2 single safety net + (threads - 2) paired/spoon
      // split evenly between full stacks (<=16) and nimble medium stacks (<=6) across top-3 tile sizes.
      const int n_s = 2;
      const int n_p = threads - n_s;          // 6 on 8t, 5 on 7t, 4 on 6t
      const int n_full = (n_p + 1) / 2;       // 3 on 8t, 3 on 7t, 2 on 6t
      const int n_nimble = n_p - n_full;      // 3 on 8t, 2 on 7t, 2 on 6t
      static constexpr int kFullSlot[4] = {0, 0, 1, 2};
      static constexpr uint64_t kFullVar[4] = {0, 1, 0, 1};
      for (int j = 0; j < n_s; ++j) {
        jobs[j].paired = false;
        jobs[j].k = ks[static_cast<size_t>(j) % ks.size()];
      }
      for (int j = 0; j < n_full; ++j) {
        Tile& tj = jobs[n_s + j];
        tj.paired = true;
        tj.k = ks[static_cast<size_t>(kFullSlot[j % 4]) % ks.size()];
        tj.pair_var = kFullVar[j % 4];
        tj.max_stack_sz = 1000;
      }
      const size_t n_ks_nimble = std::min<size_t>(ks.size(), 3);
      for (int j = 0; j < n_nimble; ++j) {
        Tile& tj = jobs[n_s + n_full + j];
        tj.paired = true;
        tj.k = ks[static_cast<size_t>(j) % n_ks_nimble];
        tj.pair_var = static_cast<uint64_t>(2 + j);
        tj.max_stack_sz = 6;
      }
    } else if (has_pairs) {
      static constexpr int kPairSlot[5] = {0, 0, 1, 1, 2};
      static constexpr uint64_t kPairVar[5] = {0, 1, 0, 1, 0};
      static constexpr int kSingSlot[3] = {0, 1, 2};
      const int n_p = std::min(threads, std::max(1, (threads * 5 + 4) / 8));  // 5 paired + 3 single on 8t (4+3 on 7t)
      const int n_s = threads - n_p;
      for (int j = 0; j < n_s; ++j) {
        jobs[j].paired = false;
        jobs[j].k = ks[static_cast<size_t>(kSingSlot[j % 3]) % ks.size()];
      }
      for (int j = 0; j < n_p; ++j) {
        Tile& tj = jobs[n_s + j];
        tj.paired = true;
        tj.k = ks[static_cast<size_t>(kPairSlot[j % 5]) % ks.size()];
        tj.pair_var = kPairVar[j % 5];
        tj.max_stack_sz = 1000;
      }
    } else {
      static constexpr int kSlot[8] = {0, 0, 0, 1, 1, 1, 2, 2};
      for (int j = 0; j < threads; ++j) {
        jobs[j].paired = false;
        jobs[j].k = ks[static_cast<size_t>(kSlot[j % 8]) % ks.size()];
      }
    }
  } else {
    const double pshare = (!a.paired_share_set && pr.has_spoon && threads >= 4) ? 0.75 : a.paired_share;
    const int n_paired = !has_pairs ? 0
                         : (threads == 1 ? (pshare >= 0.5 ? 1 : 0)
                                         : (threads == 3 && pshare >= 0.5 && pr.parts.size() >= 4 ? 2
                                            : std::clamp(static_cast<int>(std::round(threads * pshare)), 0, threads)));
    const int n_single = threads - n_paired;
    const size_t n_ks_pair = std::min<size_t>(ks.size(), 2);
    for (int j = 0; j < threads; ++j) {
      jobs[j].paired = j >= n_single;
      if (jobs[j].paired) {
        const int pi = j - n_single;
        jobs[j].k = ks[(pr.has_spoon && pi >= 2) ? (static_cast<size_t>(pi - 2) % n_ks_pair)
                                                 : (static_cast<size_t>(pi) % ks.size())];
        jobs[j].pair_var = static_cast<uint64_t>(pi);
        jobs[j].max_stack_sz = 0;  // auto: pi 0,1 full-stack; pi >= 2 nimble <=6 when has_spoon
      } else {
        jobs[j].k = ks[static_cast<size_t>(j) % ks.size()];
      }
    }
  }
  run_tiles(inst, &pr, a.params, a.seed * 7919ULL, mid, jobs, nullptr, &ruin_a);
  keep_shortest(best, jobs);
  if (!a.quiet)
    for (const Tile& t : best)
      std::fprintf(stderr, "stage A: tile k=%d%s%s: length %.1f\n", t.k, t.periodic ? " periodic" : "",
                   t.paired ? " (pairs)" : "", t.len);
  if (count_sets(inst, assemble_tiles(inst, best)) >= n_ub) return best;

  // Stage B: prioritize tile sizes needed to reach (n_cur + 1) sets in shortest total length,
  // plus current knapsack combination (with densest tile fallback).
  const std::vector<int> cur_pick = choose_tiles(inst, best);
  int n_cur = 0;
  for (int t : cur_pick) n_cur += best[static_cast<size_t>(t)].k;
  std::vector<int> focus = target_tiles(best, n_cur + 1);
  for (int t : cur_pick)
    if (!best[static_cast<size_t>(t)].periodic && std::find(focus.begin(), focus.end(), t) == focus.end())
      focus.push_back(t);
  if (focus.empty()) {
    int densest = -1;
    for (size_t i = 0; i < best.size(); ++i)
      if (!best[i].periodic && best[i].len >= 1.0 &&
          (densest < 0 || best[i].k / best[i].len > best[densest].k / best[densest].len))
        densest = static_cast<int>(i);
    if (densest >= 0) focus.push_back(densest);
  }
  if (focus.empty() && !a.periodic) return best;
  const int n_wrap = !a.periodic ? 0
                     : (a.wrap_threads > 0 ? std::min(threads, a.wrap_threads)
                                           : (threads == 3 ? 2 : std::max(1, threads / 2)));
  std::vector<Tile> bjobs = periodic_jobs(best, focus, n_wrap);
  if (a.dir_per_slot && bjobs.size() >= 3) {
    Tile& last = bjobs.back();
    last.items.clear();
    last.len = 0.0;
    last.periodic = true;
    last.paired = has_pairs;
  }
  for (int j = 0; static_cast<int>(bjobs.size()) < threads && !focus.empty(); ++j)
    bjobs.push_back(best[focus[static_cast<size_t>(j) % focus.size()]]);
  if (bjobs.empty()) return best;
  run_tiles(inst, &pr, a.params, a.seed * 7919ULL + 104729ULL, dl, bjobs);
  keep_shortest(best, bjobs);
  return best;
}

void save_tiles(const std::string& path, const std::vector<Tile>& tiles) {
  std::ofstream f(path);
  f.precision(17);
  for (const Tile& t : tiles) {
    f << t.k << ' ' << t.len << ' ' << t.periodic << ' ' << t.items.size() << '\n';
    for (const Item& it : t.items) f << it.type << ' ' << it.pose.th << ' ' << it.pose.x << ' ' << it.pose.y << '\n';
  }
}
std::vector<Tile> load_tiles(const Instance& inst, const std::string& path) {
  std::ifstream f(path);
  std::vector<Tile> out;
  Tile t;
  size_t m = 0;
  while (f >> t.k >> t.len >> t.periodic >> m) {
    t.items.clear();
    Item it;
    for (size_t i = 0; i < m && (f >> it.type >> it.pose.th >> it.pose.x >> it.pose.y); ++i)
      if (it.type >= 0 && it.type < static_cast<int>(inst.types.size())) t.items.push_back(it);
    out.push_back(t);
  }
  return out;
}

// Chiều dài tấm ngắn nhất để các khối ghép được >= muc bộ (0: không tới được trong 1,3 L). Chỉ để in log so A/B.
double len_for(Instance inst, const std::vector<Tile>& tiles, int muc) {
  double lo = 0, hi = 1.3 * inst.L;
  inst.L = hi;
  if (count_sets(inst, assemble_tiles(inst, tiles)) < muc) return 0;
  while (hi - lo > 0.5) {
    inst.L = 0.5 * (lo + hi);
    (count_sets(inst, assemble_tiles(inst, tiles)) >= muc ? hi : lo) = inst.L;
  }
  return hi;
}

void log_len_for(const Instance& inst, const std::vector<Tile>& tiles, int n, bool noi = false) {
  for (int m = std::max(1, n - 1); m <= n + 2; ++m) {
    double len = len_for(inst, tiles, m);
    if (noi) {
      double l = 0;
      if (!assemble_target(inst, tiles, m, &l, 2.0).empty() && (len <= 0 || l < len)) len = l;
    }
    std::fprintf(stderr, "dai-cho %d %.1f\n", m, len);
  }
}

std::vector<Item> tile_phase(const Instance& inst, const Args& a, int n_ub, int threads, Deadline dl,
                             Clock::time_point t0, std::vector<Tile>* tiles_out = nullptr) {
  const std::vector<int> ks = tile_sizes(inst, n_ub, a.tile_mm);
  Pairing pr;
  if (a.pairs && threads >= 1) {  // capped: it runs before any tile is packed
    pr = make_pairs(inst, a.prep, 0.05, a.group, std::min(2.0, 0.02 * a.time), a.spoon);
    if (!a.quiet) {
      size_t groups = 0;
      for (const auto& p : pr.parts) groups += p.size() > 2;
      std::fprintf(stderr, "[%6.2fs] %zu nesting composite(s), %zu with >2 pieces%s\n", seconds_since(t0),
                   pr.parts.size(), groups, pr.has_spoon ? " [SPOON v2]" : "");
    }
  }
  const std::vector<Tile> best = two_stages(inst, a, pr, ks, n_ub, threads, dl);
  if (!a.quiet)
    for (const Tile& t : best)
      std::fprintf(stderr, "[%6.2fs] tile k=%d%s%s: length %.1f, density %.4f\n", seconds_since(t0), t.k,
                   t.periodic ? " periodic" : "", t.paired ? " (pairs)" : "", t.len,
                   t.k * inst.set_area / (inst.W * t.len));
  if (tiles_out) *tiles_out = best;
  int copies = 0;
  std::vector<Item> out = assemble_tiles(inst, best, &copies);
  if (!a.quiet) std::fprintf(stderr, "[%6.2fs] assembled %d periodic cop%s\n", seconds_since(t0), copies, copies == 1 ? "y" : "ies");
  if (a.stats) log_len_for(inst, best, count_sets(inst, out));
  return out;
}

// Khối tuần hoàn dựng từ bản thẳng có thể chạm rất nhẹ theo hình tìm kiếm của đề thi: nới chu kỳ tới khi hết chạm.
bool loosen_periodic(const Instance& inst, Tile& t) {
  const double base = t.len;
  for (double them : {0.0, 0.05, 0.2, 0.6, 1.5, 4.0}) {
    std::vector<Item> items = t.items;
    wrap_items_in_period(inst, items, base + them);
    Layout L(inst, inst.L);
    L.periodic = true;
    L.rebuild(items, base + them);
    if (L.n_pairs() == 0) {
      t.len = base + them;
      t.items = std::move(items);
      return true;
    }
  }
  return false;
}

// --noi 1: k chưa dựng nào đáng dựng cho `target` bộ? Ước lượng chiều dài theo độ đặc đo trên 200 đề (khối ngắn kém
// hơn), chỉnh theo các khối đã đo của đề này. Trả 0 nếu các khối đã có là đủ tốt.
int k_nen_dung(const Instance& inst, const std::vector<Tile>& best, int target, int k_max) {
  auto do_dac = [](double mm) {  // phần trăm, trung bình theo dải chiều dài khối
    static constexpr double x[] = {200, 300, 500, 700, 1200, 2200, 3200};
    static constexpr double y[] = {80.0, 82.7, 84.8, 85.2, 85.3, 85.65, 85.7};
    if (mm <= x[0]) return y[0];
    for (int i = 1; i < 7; ++i)
      if (mm <= x[i]) return y[i - 1] + (y[i] - y[i - 1]) * (mm - x[i - 1]) / (x[i] - x[i - 1]);
    return y[6];
  };
  const double mot = inst.set_area / inst.W;  // chiều dài một bộ ở độ đặc 100%
  std::vector<double> co(static_cast<size_t>(k_max) + 1, 0.0), ti;
  for (const Tile& t : best)
    if (!t.periodic && !t.items.empty() && t.k >= 1 && t.k <= k_max) {
      co[static_cast<size_t>(t.k)] = t.len;
      ti.push_back(100.0 * t.k * mot / t.len / do_dac(t.len));
    }
  if (ti.empty()) return 0;
  std::sort(ti.begin(), ti.end());
  const double he = ti[ti.size() / 2];
  std::vector<double> du(co);
  for (int k = 1; k <= k_max; ++k)
    if (du[static_cast<size_t>(k)] <= 0) {
      const double l = 100.0 * k * mot / (85.0 * he);
      const double len = 100.0 * k * mot / (do_dac(l) * he);
      du[static_cast<size_t>(k)] = len <= std::min(inst.L, 3200.0) ? len : 0.0;
    }
  auto giai = [&](const std::vector<double>& len, std::vector<int>* chon) {
    const int lim = target + k_max;
    std::vector<double> dp(static_cast<size_t>(lim) + 1, 1e300);
    std::vector<int> pick(static_cast<size_t>(lim) + 1, 0);
    dp[0] = 0;
    for (int v = 1; v <= lim; ++v)
      for (int k = 1; k <= std::min(k_max, v); ++k)
        if (len[static_cast<size_t>(k)] > 0 && dp[static_cast<size_t>(v - k)] + len[static_cast<size_t>(k)] < dp[static_cast<size_t>(v)]) {
          dp[static_cast<size_t>(v)] = dp[static_cast<size_t>(v - k)] + len[static_cast<size_t>(k)];
          pick[static_cast<size_t>(v)] = k;
        }
    double tot = 1e300;
    int bv = -1;
    for (int v = target; v <= lim; ++v)
      if (dp[static_cast<size_t>(v)] * target / v < tot) {
        tot = dp[static_cast<size_t>(v)] * target / v;
        bv = v;
      }
    if (chon)
      for (int v = bv; v > 0; v -= pick[static_cast<size_t>(v)]) chon->push_back(pick[static_cast<size_t>(v)]);
    return tot;
  };
  std::vector<int> chon;
  const double moi = giai(du, &chon), cu = giai(co, nullptr);
  if (moi > 0.996 * cu) return 0;
  int k_chon = 0;  // k chưa dựng, góp nhiều bộ nhất trong tổ hợp
  std::vector<int> gop(static_cast<size_t>(k_max) + 1, 0);
  for (int k : chon)
    if (co[static_cast<size_t>(k)] <= 0 && (gop[static_cast<size_t>(k)] += k) > (k_chon ? gop[static_cast<size_t>(k_chon)] : 0)) k_chon = k;
  return k_chon;
}

// Có nên để dành giờ xếp thẳng cả tấm n bộ không: phải còn chỗ rộng rãi và không quá nhiều mảnh.
bool nen_xep_ca_tam(const Instance& inst, const Args& a, int n, int n_ub) {
  return a.ca_tam > 0 && n <= n_ub && n * inst.set_area <= a.ca_tam_phu * inst.L * inst.W && n * inst.pieces_per_set <= 1000;
}

// --khoi moi: (a) dựng vài giá trị k bằng lõi so-do, mọi luồng cho một khối; (b) dồn thời gian vào khối cần cho
// n+1 bộ (lần lượt ép tiếp và dựng lại, giữ bản ngắn nhất); (c) làm khối tuần hoàn như giai đoạn B cũ.
std::vector<Item> tile_phase_moi(const Instance& inst, const Args& a, int n_ub, int threads, Deadline dl,
                                 Clock::time_point t0, std::vector<Tile>* tiles_out = nullptr) {
  auto con_lai = [&] { return std::chrono::duration<double>(dl.t - Clock::now()).count(); };
  auto sau = [](double s) {
    return Deadline{Clock::now() + std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(std::max(0.0, s)))};
  };
  const int k_max = std::max(1, std::min(n_ub, 400 / std::max(1, inst.pieces_per_set)));
  auto est = [&](int k) { return k * inst.set_area / (inst.W * 0.8); };
  int k0 = 1;
  for (int k = 2; k <= k_max; ++k)
    if (std::fabs(std::log(est(k) / a.khoi_mm)) < std::fabs(std::log(est(k0) / a.khoi_mm))) k0 = k;
  std::vector<int> ks;
  for (int d : {0, 1, -1, 2, -2}) {
    const int k = k0 + d;
    if (k >= 1 && k <= k_max && est(k) <= inst.L && static_cast<int>(ks.size()) < a.khoi_so) ks.push_back(k);
  }
  if (!a.doc_khoi.empty()) {  // đo riêng bước ghép: nạp kho khối đã ghi
    const std::vector<Tile> kho = load_tiles(inst, a.doc_khoi);
    std::vector<Item> out = a.noi ? assemble_noi(inst, kho) : assemble_tiles(inst, kho);
    if (tiles_out) *tiles_out = kho;
    if (a.stats) log_len_for(inst, kho, count_sets(inst, out), a.noi);
    return out;
  }
  if (a.noi) dl.t -= std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(std::min(1.2, 0.02 * a.time)));
  // Ít thời gian quá thì so-do không kịp dựng. Mảnh nhỏ li ti thì giới hạn 400 mảnh cho ra khối quá ngắn, lặp khối cách cũ hơn.
  const bool vun = k_max < n_ub && est(k_max) < 0.4 * a.khoi_mm;
  if (ks.empty() || con_lai() < 12.0 || vun) return tile_phase(inst, a, n_ub, threads, dl, t0, tiles_out);

  std::vector<Tile> best;
  if (a.khoi_cu > 0) {
    const std::vector<int> cu = tile_sizes(inst, n_ub, a.tile_mm);
    Pairing pr;
    if (a.pairs) pr = make_pairs(inst, a.prep, 0.05, a.group, std::min(2.0, 0.02 * a.time), a.spoon);
    keep_shortest(best, two_stages(inst, a, pr, cu, n_ub, threads, sau(a.khoi_cu * con_lai())));
  }
  auto so_bo = [&] { return count_sets(inst, a.noi ? assemble_noi(inst, best, 0.25) : assemble_tiles(inst, best)); };
  uint64_t lan = 0;
  int hong = 0;
  auto dung = [&](int k, double giay, const Tile* cu) {
    const uint64_t seed = a.seed * 65537ULL + 977ULL * ++lan;
    std::vector<Item> ra;
    double dai = 0;
    bool ok = false;
    const auto bat_dau = Clock::now();
    try {
      ok = pack_block(inst, k, giay, threads, seed, a.max_tilt_deg - (a.strict_tilt ? 0.01 : 0.0),
                      cu ? &cu->items : nullptr, ra, dai, cu && a.sat_ep ? 1.0 : a.sat);
    } catch (const std::exception& e) {
      std::fprintf(stderr, "so-do k=%d stopped: %s\n", k, e.what());
    }
    if (!a.quiet)
      std::fprintf(stderr, "[%6.2fs] so-do k=%d %s %.1fs: %.1f\n", seconds_since(t0), k, cu ? "ep tiep" : "dung moi", giay,
                   ok ? dai : -1.0);
    if (seconds_since(bat_dau) > 1.5 * giay + 3.0) hong = 3;  // lố giờ nhiều: không gọi so-do nữa
    if (!ok) {
      ++hong;
      return;
    }
    Tile t;
    t.k = k;
    t.len = dai;
    t.items = std::move(ra);
    keep_shortest(best, {t});
  };

  const double chung = con_lai();
  const double t_c = a.periodic ? a.khoi_c * chung : 0.0;
  const double t_a = a.khoi_a * (chung - t_c) / static_cast<double>(ks.size());
  for (int k : ks) {
    if (con_lai() - t_c < 2.0 || hong >= 2) break;
    dung(k, std::min(std::max(3.0, t_a), con_lai() - t_c), nullptr);
  }
  bool co = false;
  for (const Tile& t : best) co = co || !t.items.empty();
  if (!co) return tile_phase(inst, a, n_ub, threads, dl, t0, tiles_out);

  // Đề còn cơ hội xếp thẳng cả tấm n+1 bộ thì dừng bước khối sớm, để giờ lại cho xep_ca_tam. Trừ khi khối ghép n+1 bộ
  // đã gần vừa tấm: lúc đó dồn khối tiếp chắc ăn hơn.
  const Deadline het = dl;
  auto chia_gio = [&](int n) {
    dl = het;
    double dai = 0, vuot = 1e9;
    if ((a.ca_tam_gan > 0 || !a.quiet) && n < n_ub && !assemble_over(inst, best, n + 1, &dai).empty()) {
      vuot = 100 * (dai / inst.L - 1);
      ghi_moc("khoi", t0, n + 1, vuot);
    }
    if (nen_xep_ca_tam(inst, a, n + 1, n_ub) && (a.ca_tam_gan <= 0 || vuot > a.ca_tam_gan)) dl.t = std::min(het.t, t0 + std::chrono::duration_cast<Clock::duration>((het.t - t0) * (1.0 - a.ca_tam)));
  };
  std::vector<int> da_ep(static_cast<size_t>(k_max) + 1, 0);
  for (int v = 0; v < a.khoi_vong && hong < 3; ++v) {
    const int n = so_bo();
    chia_gio(n);
    const double du = con_lai() - t_c;
    if (n >= n_ub || du < 3.0) break;
    if (a.noi) {  // k chưa dựng hứa hẹn hơn các khối đang có thì dựng nó trước
      const int k = k_nen_dung(inst, best, n + 1, k_max);
      if (k > 0) {
        dung(k, std::min(std::max(3.0, du / static_cast<double>(a.khoi_vong - v)), du), nullptr);
        continue;
      }
    }
    // khối thẳng cần cho n+1 bộ, khối được ép ít lần nhất làm trước
    int chon = -1;
    for (int t : target_tiles(best, n + 1))
      if (chon < 0 || da_ep[std::min(best[t].k, k_max)] < da_ep[std::min(best[chon].k, k_max)]) chon = t;
    if (chon < 0)
      for (size_t i = 0; i < best.size(); ++i)
        if (!best[i].periodic && best[i].len >= 1.0 &&
            (chon < 0 || best[i].k / best[i].len > best[chon].k / best[chon].len))
          chon = static_cast<int>(i);
    if (chon < 0) break;
    const Tile cu = best[static_cast<size_t>(chon)];
    const int lan_k = da_ep[std::min(cu.k, k_max)]++;
    const double giay = std::max(3.0, du / static_cast<double>(a.khoi_vong - v));
    dung(cu.k, std::min(giay, du), a.khoi_ep && lan_k % 2 == 0 ? &cu : nullptr);
  }

  chia_gio(so_bo());
  if (a.periodic && so_bo() < n_ub && con_lai() > 1.0) {
    const int n = so_bo();
    std::vector<Tile> jobs;
    for (Tile& j : periodic_jobs(best, target_tiles(best, n + 1), threads))
      if (loosen_periodic(inst, j)) jobs.push_back(std::move(j));
    if (!jobs.empty()) {
      run_tiles(inst, nullptr, a.params, a.seed * 7919ULL + 104729ULL, dl, jobs);
      keep_shortest(best, jobs);
    }
  }
  if (!a.quiet)
    for (const Tile& t : best)
      std::fprintf(stderr, "[%6.2fs] tile k=%d%s: length %.1f, density %.4f\n", seconds_since(t0), t.k,
                   t.periodic ? " periodic" : "", t.len, t.k * inst.set_area / (inst.W * t.len));
  if (!a.luu_khoi.empty()) save_tiles(a.luu_khoi, best);
  int copies = 0;
  std::vector<Item> out = a.noi ? assemble_noi(inst, best) : assemble_tiles(inst, best, &copies);
  if (!a.quiet) std::fprintf(stderr, "[%6.2fs] assembled %d periodic cop%s\n", seconds_since(t0), copies, copies == 1 ? "y" : "ies");
  if (tiles_out) *tiles_out = best;
  if (a.stats) log_len_for(inst, best, count_sets(inst, out), a.noi);
  return out;
}

// Bản n bộ trở lên, dạng thô "số mảnh", rồi "loại góc x y" mỗi dòng.
void save_raw(const std::string& path, const std::vector<Item>& items) {
  std::ofstream f(path);
  f.precision(17);
  for (const Item& it : items) f << it.type << ' ' << it.pose.th << ' ' << it.pose.x << ' ' << it.pose.y << '\n';
}
std::vector<Item> load_raw(const Instance& inst, const std::string& path) {
  std::ifstream f(path);
  std::vector<Item> out;
  Item it;
  while (f >> it.type >> it.pose.th >> it.pose.x >> it.pose.y)
    if (it.type >= 0 && it.type < static_cast<int>(inst.types.size())) out.push_back(it);
  return out;
}

// Lõi so-do xếp thẳng cả tấm n+1 bộ, không lặp khối: chậm hơn nhưng không mất vải ở chỗ nối khối. Vừa tấm thì dừng ngay
// và thử tiếp n+2. Trả về bản còn dài hơn tấm một ít để press_phase ép tiếp (rỗng nếu không có).
std::vector<Item> xep_ca_tam(const Instance& inst, const Args& a, int n_ub, int threads, Deadline dl, Shared& sh, Clock::time_point t0) {
  try {
    for (uint64_t lan = 0;; ++lan) {
      const int n = std::max(0, sh.best_n) + 1;
      const double giay = std::chrono::duration<double>(dl.t - Clock::now()).count();
      // Còn ít giờ (khối vừa dùng gần hết) thì để dành cho press_phase.
      if (!nen_xep_ca_tam(inst, a, n, n_ub) || giay < std::max(15.0, 0.25 * a.time)) return {};
      std::vector<Item> ra;
      double dai = 0;
      const bool ok = pack_block(inst, n, (1.0 - a.ca_tam_ep) * giay, threads, a.seed * 65537ULL + 7ULL + 31ULL * lan,
                                 a.max_tilt_deg - (a.strict_tilt ? 0.01 : 0.0), nullptr, ra, dai, 0.0, a.ca_tam_khoi > 0 ? a.ca_tam_khoi : inst.L, inst.L,
                                 a.ca_tam_lan, a.ca_tam_lp, a.ca_tam_nhieu);
      if (!a.quiet) std::fprintf(stderr, "[%6.2fs] xếp cả tấm n=%d: %.1f\n", seconds_since(t0), n, ok ? dai : -1.0);
      ghi_moc("tam", t0, n, ok ? 100 * (dai / inst.L - 1) : 99.0);
      if (!ok) return {};
      if (dai > inst.L) return ra;
      if (!layout_ok(inst, ra) || !sh.offer(n, ra)) return {};
    }
  } catch (const std::exception& e) {
    std::fprintf(stderr, "xếp cả tấm dừng: %s\n", e.what());
    return {};
  }
}

// Chiều dài bản vẽ theo hình tìm kiếm, tính từ mép trái tấm.
double dai_ban(const Instance& inst, const std::vector<Item>& items) {
  double len = 0;
  Placed g;
  for (const Item& it : items) {
    transform_shape(inst.types[it.type], it.pose, g);
    len = std::max(len, g.box.x1);
  }
  return len;
}

// Thêm bộ: ghép khối thành bản n+1 bộ (dài hơn tấm) rồi ép; được thì thử tiếp n+2. Không được thì giữ nguyên n.
// ban_tam: bản cả tấm còn dài hơn tấm của xep_ca_tam (có thể rỗng); ngắn hơn bản ghép khối thì ép từ bản này.
void press_phase(const Instance& inst, const Args& a, const std::vector<Tile>& tiles, const std::vector<Item>& ban_tam,
                 int n_ub, int threads, Deadline dl, Shared& sh, Clock::time_point t0) {
  try {
    while (!dl.expired()) {
      const int target = std::max(0, sh.best_n) + 1;
      if (target > n_ub) return;
      double len = 0;
      std::vector<Item> items = !a.ep_doc.empty() ? load_raw(inst, a.ep_doc)
                                : a.noi          ? assemble_target(inst, tiles, target, &len, 0.5)
                                                 : assemble_over(inst, tiles, target, &len);
      len = dai_ban(inst, items);
      if (a.ep_doc.empty() && !ban_tam.empty() && count_sets(inst, ban_tam) == target) {
        const double l = dai_ban(inst, ban_tam);
        Layout T(inst, l + 1e-6);
        T.rebuild(ban_tam, l + 1e-6);
        // Lõi so-do rút gọn hình ít hơn, nên với cấu hình khác "fine" bản này có thể chạm nhau: khi đó không ép được.
        if (T.n_pairs() == 0 && (items.empty() || l < len)) {
          items = ban_tam;
          len = l;
        }
      }
      if (items.empty()) return;
      if (!a.ep_luu.empty()) save_raw(a.ep_luu, items);
      if (!a.quiet)
        std::fprintf(stderr, "[%6.2fs] ép tấm n=%d: dài %.1f (vượt %.2f%%)\n", seconds_since(t0), count_sets(inst, items),
                     len, 100 * (len / inst.L - 1));
      if (a.ep_doc.empty() && len > inst.L * (1 + a.ep_max / 100)) return;
      EpOpts o = a.ep;
      o.log = !a.quiet;
      ghi_moc("ep", t0, target, 100 * (len / inst.L - 1));
      const bool vua = press_sheet(inst, a.params, o, a.seed * 6151ULL + target, threads, dl, inst.L, items, &len);
      ghi_moc("xong", t0, target, 100 * (len / inst.L - 1));
      if (!vua) return;
      if (!layout_ok(inst, items)) return;
      const int n = count_sets(inst, items);
      if (n < target || !sh.offer(n, items)) return;
      if (!a.quiet) std::fprintf(stderr, "[%6.2fs] n=%d (ép tấm)\n", seconds_since(t0), n);
      if (!a.ep_doc.empty()) return;
    }
  } catch (const std::exception& e) {
    std::fprintf(stderr, "ép tấm dừng: %s\n", e.what());
  }
}

void worker_body(const Instance& inst, SearchParams P, uint64_t seed, Deadline dl, int n_ub, Shared& sh,
                 int id, bool tail_window, bool log, bool stats, Clock::time_point t0) {
  Searcher S(inst, P, seed, dl);
  Layout L(inst, inst.L);
  int n = -1;
  std::vector<Item> start;
  if (sh.newer(-1, n, start)) {
    L.rebuild(start, inst.L);
  } else {
    S.build_initial(L, n_ub);
    n = count_sets(inst, L.items);
    if (n > 0 && sh.offer(n, L.items) && log)
      std::fprintf(stderr, "[%6.2fs] n=%d (initial, worker %d)\n", seconds_since(t0), n, id);
  }
  int att = 0;
  constexpr int kWindows[3] = {120, 160, 210};
  while (!dl.expired() && n < n_ub && sh.poll_floor(false) < n_ub) {
    int gn;
    std::vector<Item> gi;
    if (sh.newer(n, gn, gi)) {
      L.rebuild(gi, inst.L);
      n = gn;
    }
    const bool use_win = tail_window && (id % 4 != 3) && static_cast<int>(L.items.size()) > 150;
    const bool ok = use_win ? S.try_tail_window(L, kWindows[(id + att) % 3]) : S.try_next_set(L);
    ++att;
    if (ok) {
      n = count_sets(inst, L.items);
      if (sh.offer(n, L.items) && log)
        std::fprintf(stderr, "[%6.2fs] n=%d (%s worker %d)\n", seconds_since(t0), n,
                     use_win ? "tail" : "global", id);
    }
  }
  if (stats) {
    const SearchStats& s = S.stats();
    std::fprintf(stderr, "worker %d: n=%d evals=%lld moves=%lld separations=%lld ok=%lld attempts=%lld ok=%lld\n", id,
                 n, s.evals, s.moves, s.seps, s.sep_ok, s.attempts, s.attempt_ok);
  }
}

// The shared best is always a valid layout, so a failing worker just stops contributing.
void worker(const Instance& inst, SearchParams P, uint64_t seed, Deadline dl, int n_ub, Shared& sh, int id,
            bool tail_window, bool log, bool stats, Clock::time_point t0) {
  try {
    worker_body(inst, P, seed, dl, n_ub, sh, id, tail_window, log, stats, t0);
  } catch (const std::exception& e) {
    std::fprintf(stderr, "worker %d stopped: %s\n", id, e.what());
  }
}

}  // namespace

int main(int argc, char** argv) {
  if (argc > 1 && std::strcmp(argv[1], "so-do") == 0) return so_do_main(argc - 1, argv + 1);
  if (argc > 1 && std::strcmp(argv[1], "chia") == 0) return chia_main(argc - 1, argv + 1);
  const auto t0 = Clock::now();
  Args a;
  if (!parse_args(argc, argv, a)) {
    usage();
    return 2;
  }
  Instance inst;
  try {
    inst = load_instance(a.in);
    PrepParams pp;
    pp.max_tilt_deg = a.max_tilt_deg;
    pp.strict_tilt = a.strict_tilt;
    pp.clamp_tilt_deg = a.strict_tilt ? 0.0 : 2.0 * a.max_tilt_deg;
    a.params.nen_cap_deg = a.max_tilt_deg;
    preprocess(inst, pp);
    // Both models were trained on features of the default preprocessing; rot_w survives a re-run.
    if (a.ml) apply_rotation_prior(inst);
    if (a.ml || a.config >= 0) {
      double gain = 0;
      const int c = a.config >= 0 ? a.config : choose_config(inst, &gain);
      apply_config(c, pp, a.params);
      size_t max_dinh = 0;
      for (const PieceType& t : inst.types) max_dinh = std::max(max_dinh, t.orig.size());
      if (!a.khoi_moi || max_dinh > 100) a.sat = 0, a.sat_ep = false;  // quá nhiều đỉnh: dùng hình gốc thì chậm
      if (a.sat > 0) a.sat_ep = true;                // khối đã khít theo hình gốc thì chỉ ép tiếp được trên hình gốc
      if (a.sat_ep) pp.simplify_frac = 0;           // khối khít theo hình gốc thì ghép và ép tấm cũng phải theo hình gốc
      if (c != 0 || a.sat_ep) preprocess(inst, pp);
      a.prep = pp;
      if (!a.quiet) std::fprintf(stderr, "config %s (predicted gain %+.4f)\n", config_name(c), gain);
    } else {
      a.prep = pp;
    }
  } catch (const std::exception& e) {
    std::fprintf(stderr, "error: %s\n", e.what());
    try {
      write_solution(a.out, Instance{}, {});  // an empty layout is always valid (n = 0)
    } catch (const std::exception&) {
    }
    return 1;
  }

  if (a.stats)
    for (const PieceType& t : inst.types)
      std::fprintf(stderr, "type %s x%d: %zu -> %zu vertices, %zu poles, size %.1f, area +%.2f%%, P(along) %.2f\n",
                   t.id.c_str(), t.qty, t.orig.size(), t.search.size(), t.poles.size(), t.size,
                   t.circle ? 0.0 : 100.0 * (std::fabs(signed_area(t.search)) / t.area - 1.0),
                   t.circle ? 1.0 : t.rot_w[0] + t.rot_w[2]);
  bool impossible = inst.types.empty() || inst.set_area <= 0;
  for (const PieceType& t : inst.types) impossible = impossible || t.fit_angles.empty();
  const int n_ub_area = impossible ? 0 : static_cast<int>(std::min(1e7, std::floor(inst.L * inst.W / inst.set_area)));
  const double dilated_sheet = inst.L * inst.W + inst.L + inst.W + 0.25 * kPi;
  const int n_ub_kerf = (impossible || inst.set_kerf_area <= 0)
                            ? n_ub_area
                            : static_cast<int>(std::min(1e7, std::floor(dilated_sheet * (1.0 + 1e-9) / inst.set_kerf_area)));
  int n_ub = std::min(n_ub_area, n_ub_kerf);
  if (a.n_ub_cap >= 0 && a.n_ub_cap < n_ub) n_ub = a.n_ub_cap;
  // Ghép kiểu mới thử từng cặp mảnh ở chỗ nối: quá nhiều mảnh thì tốn giờ (s13: 10 nghìn bộ), dùng cách cũ.
  if (static_cast<double>(n_ub) * inst.pieces_per_set > 1500) a.noi = false;

  std::vector<Item> best;
  if (n_ub > 0) {
    const double reserve = std::min(1.2 + 0.01 * a.time, 0.25 * a.time);
    const double search_budget = std::max(0.5, a.time - reserve);
    const Deadline dl{t0 + std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(search_budget))};
    int threads = a.threads > 0 ? a.threads : static_cast<int>(std::min(8u, std::max(1u, std::thread::hardware_concurrency())));
    Shared sh;
    sh.floor_file = a.floor_file;
    std::vector<Tile> tiles;
    if (a.ep_doc.empty() && sh.poll_floor(true) < n_ub && a.tile_frac > 0 && n_ub >= 2) {
      const double frac = a.ep_tam ? std::min(a.tile_frac, 1.0 - a.ep_phan) : a.tile_frac;
      const double tile_s = std::min(frac * search_budget, search_budget - std::min(2.5, 0.25 * search_budget));
      const Deadline dl1{t0 + std::chrono::duration_cast<Clock::duration>(
                                  std::chrono::duration<double>(std::max(0.1, tile_s)))};
      std::vector<Item> tiled;
      try {
        tiled = a.khoi_moi ? tile_phase_moi(inst, a, n_ub, threads, dl1, t0, &tiles) : tile_phase(inst, a, n_ub, threads, dl1, t0, &tiles);
      } catch (const std::exception& e) {  // the global phase below still produces a layout
        std::fprintf(stderr, "tile phase stopped: %s\n", e.what());
      }
      const int nt = count_sets(inst, tiled);
      if (nt > 0 && sh.offer(nt, tiled) && !a.quiet)
        std::fprintf(stderr, "[%6.2fs] n=%d (tiles)\n", seconds_since(t0), nt);
    }
    std::vector<Item> ban_tam;
    if (a.khoi_moi && a.ca_tam > 0 && sh.best_n > 0) ban_tam = xep_ca_tam(inst, a, n_ub, threads, dl, sh, t0);
    // Ép tấm trước; pha toàn cục cũ chỉ còn chạy khi không ép được (không có khối, bản n+1 quá dài) hoặc còn giờ.
    if (a.ep_tam && (sh.best_n >= 0 || !a.ep_doc.empty()) && sh.best_n < n_ub) press_phase(inst, a, tiles, ban_tam, n_ub, threads, dl, sh, t0);
    if (sh.best_n < n_ub && sh.poll_floor(true) < n_ub && !dl.expired()) {
      std::vector<std::thread> pool;
      for (int k = 0; k < threads; ++k)
        pool.emplace_back(worker, std::cref(inst), a.params, a.seed * 1000003ULL + k, dl, n_ub, std::ref(sh), k,
                          a.tail_window, !a.quiet, a.stats, t0);
      for (auto& th : pool) th.join();
    }
    best = sh.best;
  }

  int n = 0;
  try {
    write_solution(a.out, inst, finalize(inst, best, &n));
  } catch (const std::exception& e) {
    std::fprintf(stderr, "error: %s\n", e.what());
    n = 0;
    try {
      write_solution(a.out, inst, {});
    } catch (const std::exception&) {
      return 1;
    }
  }
  const double util = inst.L * inst.W > 0 ? n * inst.set_area / (inst.L * inst.W) : 0;
  double used = 0, max_tilt_deg = 0;
  Placed g;
  for (const Item& it : best) {
    const PieceType& pt = inst.types[it.type];
    transform_shape(pt, it.pose, g);
    used = std::max(used, g.box.x1);
    if (!pt.circle) max_tilt_deg = std::max(max_tilt_deg, axis_deviation(it.pose.th + pt.theta0) * 180.0 / kPi);
  }
  if (!a.quiet) std::fprintf(stderr, "moc:%s\n", moc.c_str());
  if (!a.quiet)
    std::fprintf(stderr, "done: n=%d (upper bound %d), utilization=%.4f, used length %.1f (density %.4f), max_tilt=%.2fdeg, WA=%.2f, time=%.2fs\n",
                 n, n_ub, util, used, used > 0 ? n * inst.set_area / (inst.W * used) : 0.0, max_tilt_deg,
                 inst.L * inst.W - n * inst.set_area, seconds_since(t0));
  return 0;
}
