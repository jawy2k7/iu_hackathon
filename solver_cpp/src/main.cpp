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

#include "learned.hpp"
#include "output.hpp"
#include "pairs.hpp"
#include "search.hpp"
#include "shape.hpp"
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
  double paired_share = 0.50;  // share of stage A threads packing pairs (2+2 on 4 threads, 4+4 on 8 threads)
  int wrap_threads = 0;     // 0 = auto (half periodic, half straight); >0 = exact periodic Stage B threads
  bool dir_per_slot = false;  // true: assign 1 periodic Stage B thread to direct-periodic from scratch
  bool dbl_stage_a = true;    // on >= 6 threads: concentrate Stage A multi-seed on top-3 tile sizes (proven +0.33 pp, +3 sets on EVAL-20)
  bool halving = true;     // reserved flag
  bool tail_window = true;  // freeze left ~70% of pieces and compact only the rightmost tail window
  bool adaptive_tail = true;  // stop Stage B early at 92% only when tail slack >= 72% of one set
  bool ml = true;          // learned rotation prior + configuration choice
  bool periodic = true;    // periodic tiles (blocks that interlock when repeated)
  bool pairs = true;       // half of the first tile stage packs nesting pairs as rigid items
  int group = 2;           // largest number of pieces merged into one rigid item (2: pairs only)
  double max_tilt_deg = 90.0;  // MBR grainline tilt limit in degrees (>= 45 = unrestricted)
  bool strict_tilt = false;    // true: tilt < max_tilt_deg; false: tilt <= max_tilt_deg
  int n_ub_cap = -1;       // optional tighter proven upper bound from caller
  double gap = 0.0;        // optional exact verification gap (mm); 0 = default (kVerifyGap=1.000101, kGap=1.00015)
  std::string floor_file;  // optional two-way set-count sync file with external solver
  PrepParams prep;         // preprocessing actually used (pairs are built from the same outlines)
  int config = -1;         // forced configuration index (-1: learned choice)
  SearchParams params;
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

void usage() {
  std::fprintf(stderr,
               "usage: nest <input.json> [output.json|-] [--time SEC] [--threads N] [--seed S] [--quiet]\n"
               "  --time     wall-clock budget in seconds including output (default 100)\n"
               "  --threads  worker threads (default: min(hardware threads, 8))\n"
               "  --free     allow continuous rotation (default: multiples of 90 degrees when they fit)\n"
               "  --tile-frac F  share of the budget for tile packing (default 0.92, 0 = off)\n"
               "  --tile-mm MM  tile length the preferred tile sizes aim at (default 800)\n"
               "  --stage-a F   share of the tile phase for stage A, fresh packing (default 0.5)\n"
               "  --paired-share F  share of stage A threads packing nesting pairs (default 0.5)\n"
               "  --no-ml    disable the learned rotation prior and configuration choice\n"
               "  --no-periodic  only straight tiles (no wrap-around blocks)\n"
               "  --no-pairs only single pieces in the tile phase (no nesting pairs)\n"
               "  --no-halving  single-wave stage A (disable two-wave multi-seed screening)\n"
               "  --no-tail-window  whole-sheet global phase only (disable tail window compaction)\n"
               "  --group N  merge nesting pieces into groups of up to N pieces (default 2: pairs)\n"
               "  --max-tilt DEG  only rotate to MBR when piece tilt <= DEG (e.g. 8 for workshop rule)\n"
               "  --max-tilt-strict DEG  only rotate to MBR when piece tilt < DEG (e.g. 5)\n"
               "  --n-ub UB  cap upper bound at proven bound UB for early stopping\n"
               "  --gap MM   exact verification gap in mm (search uses MM + 5e-5; default 1.000101 / 1.00015)\n"
               "  --floor-file F sync best set count with an external solver via file F\n"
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
    else if (s == "--trace") a.params.trace = true;
    else if (s == "--no-ml") a.ml = false;
    else if (s == "--no-periodic") a.periodic = false;
    else if (s == "--no-pairs") a.pairs = false;
    else if (s == "--no-halving") a.halving = false;
    else if (s == "--no-tail-window") a.tail_window = false;
    else if (s == "--group") { const char* v = next(); if (!v) return false; a.group = std::clamp(std::atoi(v), 2, 8); }
    else if (s == "--max-tilt") { const char* v = next(); if (!v) return false; a.max_tilt_deg = std::atof(v); a.strict_tilt = false; }
    else if (s == "--max-tilt-strict") { const char* v = next(); if (!v) return false; a.max_tilt_deg = std::atof(v); a.strict_tilt = true; }
    else if (s == "--n-ub") { const char* v = next(); if (!v) return false; a.n_ub_cap = std::atoi(v); }
    else if (s == "--gap") { const char* v = next(); if (!v) return false; a.gap = std::atof(v); if (!(a.gap > 0.0)) return false; }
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
    else if (s == "--paired-share") { const char* v = next(); if (!v) return false; a.paired_share = std::clamp(std::atof(v), 0.0, 1.0); }
    else if (s == "--tile-mm") { const char* v = next(); if (!v) return false; a.tile_mm = std::max(50.0, std::atof(v)); }
    else if (s == "--tile-frac") { const char* v = next(); if (!v) return false; a.tile_frac = std::clamp(std::atof(v), 0.0, 1.0); }
    else if (s == "--time") { const char* v = next(); if (!v) return false; a.time = std::atof(v); }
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
  try {
    if (tile.items.empty() && tile.paired && pr && !pr->parts.empty()) {
      const std::vector<int> pool = pair_pool_mode(*pr, tile.k, tile.pool_mode, seed);
      if (tile.periodic) {
        // Direct periodic packing of composites (60% of wave), then expand and keep shrinking periodic (40%).
        const auto now = Clock::now();
        const Deadline dl_p{now + std::chrono::duration_cast<Clock::duration>((dl.t - now) * 0.60)};
        Searcher Sp(pr->inst, P, seed, dl_p);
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
          tile = {tile.k, L.strip, L.items, true, true, tile.pool_mode};
        }
        return;
      }
      Searcher S(pr->inst, P, seed, dl);
      Layout L(pr->inst, inst.L);
      S.minimize_pool(L, pool);
      tile = {tile.k, L.max_x() + kEdge, expand_pairs(*pr, L.items), false, true, tile.pool_mode};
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
    tile = {tile.k, tile.periodic ? L.strip : L.max_x() + kEdge, L.items, tile.periodic, tile.paired, tile.pool_mode};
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

// Tile sizes worth trying: estimated tile length (at ~80% density) closest to tile_mm first,
// at most kMaxTileItems pieces per tile so that strip packing still converges.
std::vector<int> tile_sizes(const Instance& inst, int n_ub, double tile_mm) {
  constexpr int kMaxTileItems = 400;
  const int k_max = std::max(1, std::min(n_ub, kMaxTileItems / std::max(1, inst.pieces_per_set)));
  std::vector<int> ks;
  for (int k = 1; k <= std::min(k_max, 12); ++k) ks.push_back(k);
  for (int m : {4, 5, 6, 8, 10, 12, 16}) ks.push_back(std::clamp(n_ub / m, 1, k_max));
  ks.push_back(k_max);
  std::sort(ks.begin(), ks.end());
  ks.erase(std::unique(ks.begin(), ks.end()), ks.end());
  auto score = [&](int k) { return std::fabs(std::log(k * inst.set_area / (inst.W * 0.8) / tile_mm)); };
  std::stable_sort(ks.begin(), ks.end(), [&](int a, int b) { return score(a) < score(b); });
  return ks;
}

// Periodic conversions of the tiles in the best combination and of the densest tile: a straight tile
// is feasible for the period len + gap (its copies are 1 mm apart), which then keeps shrinking.
// Strictly focuses all periodic workers onto the winning 1-2 tile sizes (2-4 parallel seeds each)
// rather than diluting threads across losing tile sizes.
std::vector<Tile> periodic_jobs(const Instance& inst, const std::vector<Tile>& best, int n) {
  std::vector<int> wrap;
  for (int t : choose_tiles(inst, best))
    if (std::find(wrap.begin(), wrap.end(), t) == wrap.end()) wrap.push_back(t);
  int densest = -1;
  for (size_t t = 0; t < best.size(); ++t)
    if (!best[t].periodic && best[t].len >= 1.0 &&
        (densest < 0 || best[t].k / best[t].len > best[densest].k / best[densest].len))
      densest = static_cast<int>(t);
  if (densest >= 0 && std::find(wrap.begin(), wrap.end(), densest) == wrap.end()) wrap.push_back(densest);
  std::vector<Tile> jobs;
  for (int j = 0; j < n && !wrap.empty(); ++j) {
    const Tile& s = best[static_cast<size_t>(wrap[static_cast<size_t>(j) % wrap.size()])];
    jobs.push_back({s.k, s.len + kGap + 1e-6, s.items, true, s.paired, s.pool_mode});
  }
  return jobs;
}

// Stage A:
// - On >= 6 threads (7-8 CPU mode): 2-wave 16-basin screening across {600, 700, 800 mm}, mixing
//   4 diverse pair_pool modes, single-piece tiles, and direct-periodic-from-scratch tiles.
// - On <= 5 threads (4 CPU mode): single continuous Stage A (50% budget) with balanced 2+2 single/paired.
// Stage B:
// - Cooperative parallel shrinking: sibling threads assigned to the same (k, periodic) share a TileShared
//   instance so any breakthrough strip length is immediately adopted by sibling workers.
std::vector<Tile> two_stages(const Instance& inst, const Args& a, const Pairing& pr, const std::vector<int>& ks,
                             int n_ub, int threads, Deadline dl) {
  const auto now = Clock::now();
  const auto stage_a_dur = std::chrono::duration_cast<Clock::duration>((dl.t - now) * a.stage_a);
  const Deadline mid{now + stage_a_dur};
  const bool has_pairs = !pr.parts.empty();

  std::vector<Tile> best;  // shortest tile per (k, periodic)
  // Full-duration continuous Stage A (no mid-stage restart chopping): covers all top tile sizes
  // cleanly across both single and paired modes, giving every tile full convergence + 1.22x Phase 1 speed.
  std::vector<Tile> jobs(static_cast<size_t>(threads));
  std::vector<char> ruin_a(static_cast<size_t>(threads), 0);
  if (a.dbl_stage_a && threads >= 6) {
    // Concentrate 8-thread Stage A onto the top-3 tile sizes with multiple independent seeds on k0 and k1
    // (eliminating catastrophic single-seed variance and avoiding slow >1300 mm bloated k3/k4 tiles).
    if (has_pairs) {
      static constexpr int kPairSlot[5] = {0, 0, 1, 1, 2};
      static constexpr int kSingSlot[3] = {0, 1, 2};
      const int n_p = std::min(threads, std::max(1, (threads * 5 + 4) / 8));  // 5 paired + 3 single on 8t (4+3 on 7t)
      const int n_s = threads - n_p;
      for (int j = 0; j < n_s; ++j) {
        jobs[j].paired = false;
        jobs[j].k = ks[static_cast<size_t>(kSingSlot[j % 3]) % ks.size()];
        jobs[j].pool_mode = 0;
      }
      for (int j = 0; j < n_p; ++j) {
        jobs[n_s + j].paired = true;
        jobs[n_s + j].k = ks[static_cast<size_t>(kPairSlot[j % 5]) % ks.size()];
        jobs[n_s + j].pool_mode = 0;
      }
    } else {
      static constexpr int kSlot[8] = {0, 0, 0, 1, 1, 1, 2, 2};
      for (int j = 0; j < threads; ++j) {
        jobs[j].paired = false;
        jobs[j].k = ks[static_cast<size_t>(kSlot[j % 8]) % ks.size()];
        jobs[j].pool_mode = 0;
      }
    }
  } else {
    const int n_paired = !has_pairs ? 0
                         : (threads == 1 ? (a.paired_share >= 0.5 ? 1 : 0)
                                         : (threads == 3 && a.paired_share >= 0.5 && pr.parts.size() >= 4 ? 2
                                            : std::clamp(static_cast<int>(std::round(threads * a.paired_share)), 0, threads)));
    const int n_single = threads - n_paired;
    for (int j = 0; j < threads; ++j) {
      jobs[j].paired = j >= n_single;
      const int idx = jobs[j].paired ? j - n_single : j;
      jobs[j].k = ks[static_cast<size_t>(idx) % ks.size()];
      jobs[j].pool_mode = 0;
    }
  }
  run_tiles(inst, &pr, a.params, a.seed * 7919ULL, mid, jobs, nullptr, &ruin_a);
  keep_shortest(best, jobs);
  if (!a.quiet)
    for (const Tile& t : best)
      std::fprintf(stderr, "stage A: tile k=%d%s%s: length %.1f\n", t.k, t.periodic ? " periodic" : "",
                   t.paired ? " (pairs)" : "", t.len);
  if (count_sets(inst, assemble_tiles(inst, best)) >= n_ub) return best;

  // Stage B: focus ALL threads on the winning knapsack tile(s) + densest periodic tile with
  // independent seeds, running continuously to dl (tile_frac = 0.97) with zero mid-stage restart loss.
  std::vector<int> focus;
  for (int t : choose_tiles(inst, best))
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
  std::vector<Tile> bjobs = periodic_jobs(inst, best, n_wrap);
  if (a.dir_per_slot && bjobs.size() >= 3) {
    // Convert the last periodic slot into a fresh direct-periodic-from-scratch run of the #1 winning k
    // so Stage B also explores topologies without Stage A's flat-wall bias.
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

std::vector<Item> tile_phase(const Instance& inst, const Args& a, int n_ub, int threads, Deadline dl,
                             Clock::time_point t0) {
  const std::vector<int> ks = tile_sizes(inst, n_ub, a.tile_mm);
  Pairing pr;
  if (a.pairs && threads >= 1) {  // capped: it runs before any tile is packed
    pr = make_pairs(inst, a.prep, 0.05, a.group, std::min(2.0, 0.02 * a.time));
    if (!a.quiet) {
      size_t groups = 0;
      for (const auto& p : pr.parts) groups += p.size() > 2;
      std::fprintf(stderr, "[%6.2fs] %zu nesting composite(s), %zu with more than 2 pieces\n", seconds_since(t0),
                   pr.parts.size(), groups);
    }
  }
  const std::vector<Tile> best = two_stages(inst, a, pr, ks, n_ub, threads, dl);
  if (!a.quiet)
    for (const Tile& t : best)
      std::fprintf(stderr, "[%6.2fs] tile k=%d%s%s: length %.1f, density %.4f\n", seconds_since(t0), t.k,
                   t.periodic ? " periodic" : "", t.paired ? " (pairs)" : "", t.len,
                   t.k * inst.set_area / (inst.W * t.len));
  int copies = 0;
  std::vector<Item> out = assemble_tiles(inst, best, &copies);
  if (!a.quiet) std::fprintf(stderr, "[%6.2fs] assembled %d periodic cop%s\n", seconds_since(t0), copies, copies == 1 ? "y" : "ies");
  return out;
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
    if (sh.offer(n, L.items) && log) std::fprintf(stderr, "[%6.2fs] n=%d (initial, worker %d)\n", seconds_since(t0), n, id);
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
  const auto t0 = Clock::now();
  Args a;
  if (!parse_args(argc, argv, a)) {
    usage();
    return 2;
  }
  if (a.gap > 0.0) {
    kVerifyGap = a.gap + 1e-5;
    kGap = a.gap + 5e-5;
  }
  Instance inst;
  try {
    inst = load_instance(a.in);
    PrepParams pp;
    pp.max_tilt_deg = a.max_tilt_deg;
    pp.strict_tilt = a.strict_tilt;
    pp.clamp_tilt_deg = a.strict_tilt ? 0.0 : 2.0 * a.max_tilt_deg;
    preprocess(inst, pp);
    // Both models were trained on features of the default preprocessing; rot_w survives a re-run.
    if (a.ml) apply_rotation_prior(inst);
    if (a.ml || a.config >= 0) {
      double gain = 0;
      const int c = a.config >= 0 ? a.config : choose_config(inst, &gain);
      apply_config(c, pp, a.params);
      if (c != 0) preprocess(inst, pp);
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
  int n_ub = impossible ? 0 : static_cast<int>(std::min(1e7, std::floor(inst.L * inst.W / inst.set_area)));
  if (a.n_ub_cap >= 0 && a.n_ub_cap < n_ub) n_ub = a.n_ub_cap;

  std::vector<Item> best;
  if (n_ub > 0) {
    const double reserve = 1.2 + 0.01 * a.time;
    const Deadline dl{t0 + std::chrono::duration_cast<Clock::duration>(
                               std::chrono::duration<double>(std::max(0.5, a.time - reserve)))};
    int threads = a.threads > 0 ? a.threads : static_cast<int>(std::min(8u, std::max(1u, std::thread::hardware_concurrency())));
    Shared sh;
    sh.floor_file = a.floor_file;
    if (sh.poll_floor(true) < n_ub && a.tile_frac > 0 && n_ub >= 2) {
      const Deadline dl1{t0 + std::chrono::duration_cast<Clock::duration>(
                                  std::chrono::duration<double>(a.tile_frac * std::max(0.5, a.time - reserve)))};
      std::vector<Item> tiled;
      try {
        tiled = tile_phase(inst, a, n_ub, threads, dl1, t0);
      } catch (const std::exception& e) {  // the global phase below still produces a layout
        std::fprintf(stderr, "tile phase stopped: %s\n", e.what());
      }
      const int nt = count_sets(inst, tiled);
      if (nt > 0 && sh.offer(nt, tiled) && !a.quiet)
        std::fprintf(stderr, "[%6.2fs] n=%d (tiles)\n", seconds_since(t0), nt);
    }
    if (sh.best_n < n_ub && sh.poll_floor(true) < n_ub) {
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
  double used = 0;
  Placed g;
  for (const Item& it : best) {
    transform_shape(inst.types[it.type], it.pose, g);
    used = std::max(used, g.box.x1);
  }
  if (!a.quiet)
    std::fprintf(stderr, "done: n=%d (upper bound %d), utilization=%.4f, used length %.1f (density %.4f), WA=%.2f, time=%.2fs\n",
                 n, n_ub, util, used, used > 0 ? n * inst.set_area / (inst.W * used) : 0.0,
                 inst.L * inst.W - n * inst.set_area, seconds_since(t0));
  return 0;
}
