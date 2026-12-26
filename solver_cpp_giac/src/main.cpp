// nest: fabric marker solver for IT Hackathon 2026.
// Usage: nest <input.json> [output.json|-] [--time SEC] [--threads N] [--seed S] [--quiet]
#include <algorithm>
#include <chrono>
#include <fstream>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <functional>
#include <mutex>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

#include "json.hpp"
#include "learned.hpp"
#include "output.hpp"
#include "pairs.hpp"
#include "search.hpp"
#include "shape.hpp"
#include "tiling.hpp"

namespace {

using Clock = std::chrono::steady_clock;

struct Args {
  std::string in, out = "-", report, piece_rules, defects;
  std::string init;  // MR2 with one set: valid layout to re-compact instead of packing from scratch
  double repeat_x = -1, repeat_y = -1, repeat_tol = -1;  // >= 0: overrides pattern_repeat of the input
  double time = 100.0;
  int threads = 0;
  uint64_t seed = 1;
  bool quiet = false;
  bool stats = false;
  double tile_frac = 0.92;  // share of the search budget spent on tiles (0 disables tiling)
  double tile_mm = 800;     // tile length the preferred tile sizes aim at
  bool ml = true;          // learned rotation prior + configuration choice
  bool periodic = true;    // periodic tiles (blocks that interlock when repeated)
  bool pairs = true;       // half of the first tile stage packs nesting pairs as rigid items
  int group = 2;           // largest number of pieces merged into one rigid item (2: pairs only)
  PrepParams prep;         // preprocessing actually used (pairs are built from the same outlines)
  int config = -1;         // forced configuration index (-1: learned choice)
  int block = 0;           // MR2: >0 and sets > block: pack blocks of <= block sets and concatenate them (L(a+b) <= L(a)+L(b)+gap)
  int sets = 0;            // >0: MR2 mode, strip-pack exactly this many sets as short as possible
  double stage1_frac = 0.40;  // MR2: fraction of budget for Stage 1 (diverse single+pairs) before Stage 2 focus
  double focus_tol = 1.02;    // MR2 Stage 2: keep Stage 1 candidates within focus_tol * best_len
  bool custom_shrink_init = false;
  bool custom_shrink_min = false;
  SearchParams params;
};

struct Shared {
  std::mutex m;
  int best_n = -1;
  std::vector<Item> best;

  bool offer(int n, const std::vector<Item>& items) {
    std::lock_guard<std::mutex> lk(m);
    if (n <= best_n) return false;
    best_n = n;
    best = items;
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
               "  --no-ml    disable the learned rotation prior and configuration choice\n"
               "  --no-periodic  only straight tiles (no wrap-around blocks)\n"
               "  --no-pairs only single pieces in the tile phase (no nesting pairs)\n"
               "  --group N  merge nesting pieces into groups of up to N pieces (default 2: pairs)\n"
               "  --config C force a configuration: base, fine, coarse, local, patient\n"
               "  --grain    fabric grain: pieces keep their original orientation or turn 180 degrees (MR2 mode)\n"
               "  --one-way  napped fabric: like --grain, but pieces keep their original orientation only (no 180)\n"
               "  --tilt DEG with --grain or --one-way: pieces may also turn by exactly -DEG or +DEG (0 < DEG <= 15)\n"
               "  --piece-rules PATH  JSON file overriding per-piece allowed_angles (degrees CCW)\n"
               "  --defects PATH  JSON file with the forbidden zones: [[x0,y0,x1,y1], ...] or {\"defects\":[...],\"defect_gap\":G}\n"
               "  --repeat-x P, --repeat-y P, --repeat-tol T  fabric pattern repeat and tolerance in mm (0 = free axis);\n"
               "             pieces with the same match_group are kept in phase, override pattern_repeat of the input\n"
               "  --gap G    gap in mm kept between any two written pieces (1.0001 <= G <= 100, up to 1e-7 rounding)\n"
               "  --allow-touch  finals rule (pieces may touch): --gap placed after it may be as small as 0.0005\n"
               "  --block B  MR2: with --sets N > B, pack blocks of <= B sets and concatenate\n"
               "  --sets N   MR2 mode: pack exactly N sets in the shortest strip; prints length and leftover to stderr\n"
               "  --init PATH  with --sets 1: re-compact the valid layout {\"placements\":[{\"piece_id\",\"vertices\"},...]}\n"
               "             of exactly one set; the result is never longer than that layout\n"
               "  --stats    print per-worker search statistics\n");
}

// Whole argument as a finite number; false for a missing argument, "abc", "1.0x", "nan" or "inf".
bool parse_number(const char* v, double& x) {
  if (!v) return false;
  char* end = nullptr;
  x = std::strtod(v, &end);
  return end != v && *end == '\0' && std::isfinite(x);
}

bool parse_args(int argc, char** argv, Args& a) {
  std::vector<std::string> pos;
  double min_gap = 1.0001;  // default safety margin of the 1 mm rule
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
    else if (s == "--group") { const char* v = next(); if (!v) return false; a.group = std::clamp(std::atoi(v), 2, 8); }
    else if (s == "--config") {
      const char* v = next();
      if (!v) return false;
      a.config = config_index(v);
      if (a.config < 0) return false;
    }
    else if (s == "--report") { const char* v = next(); if (!v) return false; a.report = v; }
    else if (s == "--piece-rules") { const char* v = next(); if (!v) return false; a.piece_rules = v; }
    else if (s == "--defects") { const char* v = next(); if (!v) return false; a.defects = v; }
    else if (s == "--repeat-x") { if (!parse_number(next(), a.repeat_x) || a.repeat_x < 0) return false; }
    else if (s == "--repeat-y") { if (!parse_number(next(), a.repeat_y) || a.repeat_y < 0) return false; }
    else if (s == "--repeat-tol") { if (!parse_number(next(), a.repeat_tol) || a.repeat_tol < 0) return false; }
    else if (s == "--grain") { a.params.grain = true; }
    else if (s == "--one-way") { a.params.grain = a.params.one_way = true; }
    else if (s == "--tilt") {
      double deg = 0;
      if (!parse_number(next(), deg) || !(deg > 0.0 && deg <= 15.0)) return false;
      a.params.tilt = deg * kPi / 180.0;
    }
    else if (s == "--allow-touch") min_gap = 0.0005;
    else if (s == "--gap") {
      double g = 0;
      // never below the default safety margin, unless --allow-touch was given
      if (!parse_number(next(), g) || !(g >= min_gap - 1e-12 && g <= 100.0)) return false;
      kGap = g;
      kVerifyGap = g - 1e-7;
    }
    else if (s == "--block") { const char* v = next(); if (!v) return false; a.block = std::max(0, std::atoi(v)); }
    else if (s == "--sets") { const char* v = next(); if (!v) return false; a.sets = std::max(1, std::atoi(v)); }
    else if (s == "--init") { const char* v = next(); if (!v || !*v) return false; a.init = v; }
    else if (s == "--stage1") { const char* v = next(); if (!v) return false; a.stage1_frac = std::clamp(std::atof(v), 0.1, 1.0); }
    else if (s == "--focus-tol") { const char* v = next(); if (!v) return false; a.focus_tol = std::clamp(std::atof(v), 1.0, 2.0); }
    else if (s == "--noimp") { const char* v = next(); if (!v) return false; a.params.sep_no_improve = std::max(10, std::atoi(v)); }
    else if (s == "--pool") { const char* v = next(); if (!v) return false; a.params.pool_tries = std::max(0, std::atoi(v)); }
    else if (s == "--shrink-init") { const char* v = next(); if (!v) return false; a.params.shrink_init = std::clamp(std::atof(v), 0.0005, 0.1); a.custom_shrink_init = true; }
    else if (s == "--shrink-min") { const char* v = next(); if (!v) return false; a.params.shrink_min = std::clamp(std::atof(v), 0.0001, 0.02); a.custom_shrink_min = true; }
    else if (s == "--disrupt") { const char* v = next(); if (!v) return false; a.params.disrupt_every = std::max(1, std::atoi(v)); }
    else if (s == "--max-fails") { const char* v = next(); if (!v) return false; a.params.max_fails = std::max(1, std::atoi(v)); }
    else if (s == "--strikes") { const char* v = next(); if (!v) return false; a.params.sep_strikes = std::max(1, std::atoi(v)); }
    else if (s == "--tile-mm") { const char* v = next(); if (!v) return false; a.tile_mm = std::max(50.0, std::atof(v)); }
    else if (s == "--tile-frac") { const char* v = next(); if (!v) return false; a.tile_frac = std::clamp(std::atof(v), 0.0, 1.0); }
    else if (s == "--time") { const char* v = next(); if (!v) return false; a.time = std::atof(v); }
    else if (s == "--threads") { const char* v = next(); if (!v) return false; a.threads = std::atoi(v); }
    else if (s == "--seed") { const char* v = next(); if (!v) return false; a.seed = std::strtoull(v, nullptr, 10); }
    else pos.push_back(s);
  }
  if (pos.empty() || pos.size() > 2 || a.time <= 0) return false;
  if (a.params.tilt > 0 && !a.params.grain) return false;  // --tilt needs --grain or --one-way
  if (a.params.grain) a.params.free_rotation = false;      // --free would break the grain
  a.in = pos[0];
  if (pos.size() == 2) a.out = pos[1];
  return true;
}

// Phase 1: strip-pack a block of tile.k sets (from scratch, or continuing tile.items) until the deadline.
// A periodic tile keeps shrinking its period; its items must start feasible for that period.
void tile_worker(const Instance& inst, const Pairing* pr, SearchParams P, uint64_t seed, Deadline dl, Tile& tile) {
  try {
    if (tile.items.empty() && tile.paired && pr) {  // composites, then split into their pieces
      Searcher S(pr->inst, P, seed, dl);
      Layout L(pr->inst, inst.L);
      S.minimize_pool(L, pair_pool(*pr, tile.k));
      tile = {tile.k, L.max_x() + kEdge, expand_pairs(*pr, L.items, P.grain, P.one_way, P.tilt), false, true};
      return;
    }
    Searcher S(inst, P, seed, dl);
    Layout L(inst, inst.L);
    L.periodic = tile.periodic;
    if (tile.items.empty()) {
      S.minimize_strip(L, tile.k);
    } else {
      L.rebuild(tile.items, tile.len);
      S.continue_strip(L);
    }
    tile = {tile.k, tile.periodic ? L.strip : L.max_x() + kEdge, L.items, tile.periodic, tile.paired};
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
               std::vector<Tile>& jobs) {
  Joiner j;
  for (size_t i = 0; i < jobs.size(); ++i)
    j.pool.emplace_back(tile_worker, std::cref(inst), pr, P, seed + i, dl, std::ref(jobs[i]));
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
std::vector<Tile> periodic_jobs(const Instance& inst, const std::vector<Tile>& best, int n) {
  std::vector<int> wrap;
  for (int t : choose_tiles(inst, best))
    if (std::find(wrap.begin(), wrap.end(), t) == wrap.end()) wrap.push_back(t);
  int densest = -1;
  for (size_t t = 0; t < best.size(); ++t)
    if (!best[t].periodic && (densest < 0 || best[t].k / best[t].len > best[densest].k / best[densest].len))
      densest = static_cast<int>(t);
  if (densest >= 0 && std::find(wrap.begin(), wrap.end(), densest) == wrap.end()) wrap.push_back(densest);
  std::vector<Tile> jobs;
  for (int j = 0; j < n && !wrap.empty(); ++j) {
    const Tile& s = best[wrap[j % wrap.size()]];
    jobs.push_back({s.k, s.len + kGap + 1e-6, s.items, true, s.paired});
  }
  return jobs;
}

// Stage A: every thread packs one tile size from scratch. Stage B: half of the threads continue the
// straight tiles used by the best knapsack combination (different seeds); the other half turn those
// tiles (and the densest one) into periodic tiles and shrink their period.
std::vector<Tile> two_stages(const Instance& inst, const Args& a, const Pairing& pr, const std::vector<int>& ks,
                             int threads, Deadline dl) {
  const Deadline mid{Clock::now() + (dl.t - Clock::now()) / 2};
  const int n_paired = pr.parts.empty() ? 0 : threads / 2, n_single = threads - n_paired;
  std::vector<Tile> jobs(static_cast<size_t>(threads));
  for (int j = 0; j < threads; ++j) {  // both kinds cover the most promising tile sizes first
    jobs[j].paired = j >= n_single;
    jobs[j].k = ks[(jobs[j].paired ? j - n_single : j) % ks.size()];
  }
  run_tiles(inst, &pr, a.params, a.seed * 7919ULL, mid, jobs);
  std::vector<Tile> best;  // shortest tile per (k, periodic)
  keep_shortest(best, jobs);
  std::vector<int> focus;
  for (int t : choose_tiles(inst, best))
    if (std::find(focus.begin(), focus.end(), t) == focus.end()) focus.push_back(t);
  if (focus.empty()) return best;
  const int n_wrap = a.periodic ? std::max(1, threads / 2) : 0;
  jobs = periodic_jobs(inst, best, n_wrap);
  for (int j = 0; static_cast<int>(jobs.size()) < threads; ++j) jobs.push_back(best[focus[j % focus.size()]]);
  run_tiles(inst, &pr, a.params, a.seed * 7919ULL + 104729ULL, dl, jobs);
  keep_shortest(best, jobs);
  return best;
}

std::vector<Item> tile_phase(const Instance& inst, const Args& a, int n_ub, int threads, Deadline dl,
                             Clock::time_point t0) {
  const std::vector<int> ks = tile_sizes(inst, n_ub, a.tile_mm);
  Pairing pr;
  if (a.pairs && threads >= 2) {  // capped: it runs before any tile is packed
    pr = make_pairs(inst, a.prep, 0.05, a.group, std::min(2.0, 0.02 * a.time), a.params.grain, a.params.one_way,
                    a.params.tilt);
    if (!a.quiet) {
      size_t groups = 0;
      for (const auto& p : pr.parts) groups += p.size() > 2;
      std::fprintf(stderr, "[%6.2fs] %zu nesting composite(s), %zu with more than 2 pieces\n", seconds_since(t0),
                   pr.parts.size(), groups);
    }
  }
  const std::vector<Tile> best = two_stages(inst, a, pr, ks, threads, dl);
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
                 int id, bool log, bool stats, Clock::time_point t0) {
  P.pattern_variant = id;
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
  while (!dl.expired() && n < n_ub) {
    int gn;
    std::vector<Item> gi;
    if (sh.newer(n, gn, gi)) {
      L.rebuild(gi, inst.L);
      n = gn;
    }
    if (S.try_next_set(L)) {
      n = count_sets(inst, L.items);
      if (sh.offer(n, L.items) && log) std::fprintf(stderr, "[%6.2fs] n=%d (worker %d)\n", seconds_since(t0), n, id);
    }
  }
  if (stats) {
    const SearchStats& s = S.stats();
    std::fprintf(stderr, "worker %d: n=%d evals=%lld moves=%lld separations=%lld ok=%lld attempts=%lld ok=%lld\n", id,
                 n, s.evals, s.moves, s.seps, s.sep_ok, s.attempts, s.attempt_ok);
  }
}

// The shared best is always a valid layout, so a failing worker just stops contributing.
void worker(const Instance& inst, SearchParams P, uint64_t seed, Deadline dl, int n_ub, Shared& sh, int id, bool log,
            bool stats, Clock::time_point t0) {
  try {
    worker_body(inst, P, seed, dl, n_ub, sh, id, log, stats, t0);
  } catch (const std::exception& e) {
    std::fprintf(stderr, "worker %d stopped: %s\n", id, e.what());
  }
}

struct SetCand {
  std::vector<Item> items;
  double len = 1e18;
  bool paired = false;
  bool used_tilt = false;
};

// MR2 Stage 1: pack exactly `n` sets into the shortest strip (any length).
// Launches single-piece workers immediately while building grain-aware pairs concurrently on the
// main thread so no cores sit idle; diversifies BLF order and preserves the tilt=0 subspace.
std::vector<SetCand> sets_stage1(const Instance& inst, const Args& a, int n, int threads, Deadline dl,
                                 Clock::time_point t0) {
  struct WorkerSpec {
    bool want_pairs = false;
    bool zero_tilt = false;
    int order_mode = 0;
  };
  const bool try_pairs = a.pairs && threads >= 2;
  std::vector<WorkerSpec> specs(static_cast<size_t>(threads));
  const bool split_tilt = a.params.tilt > 0.0 && threads >= 2;
  auto assign_group = [&](int start, int cnt, bool zero_tilt) {
    // In one-way mode, 0-deg-only pairs are rarer/less flexible than 0/180 interlocking pairs:
    // dedicate at most 1/4 of group workers to pairs so 3/4 explore single-piece layouts.
    const int n_pairs = !try_pairs || cnt < 2 ? 0 : (a.params.one_way ? std::max(1, cnt / 4) : cnt / 2);
    const int n_single = cnt - n_pairs;
    int s_idx = 0, p_idx = 0;
    // Order modes for single workers: prioritize baseline area (0) + perim/fill (3), then height/width/noisy.
    static constexpr int kSingleOrds[8] = {0, 3, 1, 2, 0, 4, 5, 6};
    for (int j = 0; j < cnt; ++j) {
      const int k = start + j;
      specs[k].zero_tilt = zero_tilt;
      if (j < n_single) {
        specs[k].want_pairs = false;
        specs[k].order_mode = s_idx < 8 ? kSingleOrds[s_idx] : (4 + s_idx);
        ++s_idx;
      } else {
        specs[k].want_pairs = true;
        specs[k].order_mode = p_idx;
        ++p_idx;
      }
    }
  };
  if (split_tilt) {
    const int n_zero = threads / 2;
    assign_group(0, n_zero, true);
    assign_group(n_zero, threads - n_zero, false);
  } else {
    assign_group(0, threads, false);
  }

  std::vector<SetCand> res(threads);
  std::vector<std::thread> pool;
  pool.reserve(static_cast<size_t>(threads));
  Pairing pr;
  auto launch_worker = [&](int k, bool use_pairs, int ord) {
    pool.emplace_back([&, k, use_pairs, ord]() {
      try {
        const WorkerSpec& sp = specs[k];
        SearchParams P = a.params;
        if (sp.zero_tilt) P.tilt = 0.0;
        P.order_mode = ord;
        P.pattern_variant = k;
        if (P.grain) P.y_dir = (k & 1) ? -1 : 1;
        const uint64_t seed = a.seed * 1000003ULL + k;
        Layout L(inst, inst.L);
        res[k].used_tilt = P.tilt > 0.0;
        if (use_pairs) {
          Searcher S(pr.inst, P, seed, dl);
          Layout LP(pr.inst, inst.L);
          S.minimize_pool(LP, pair_pool(pr, n));
          L.rebuild(expand_pairs(pr, LP.items, P.grain, P.one_way, P.tilt), inst.L);
          L.strip = L.max_x() + kEdge;
          if (L.n_pairs() > 0) {
            Searcher Sfix(inst, P, seed + 7, Deadline{Clock::now() + std::chrono::milliseconds(300)});
            Sfix.separate(L);
          }
          res[k].paired = true;
        } else {
          Searcher S(inst, P, seed, dl);
          S.minimize_strip(L, n);
        }
        if (L.n_pairs() == 0 && !L.items.empty()) {
          res[k].items = std::move(L.items);
          res[k].len = L.max_x() + kEdge;
        }
      } catch (const std::exception& e) {
        std::fprintf(stderr, "worker %d stopped: %s\n", k, e.what());
      }
    });
  };

  // Start single-piece workers immediately while building pairs concurrently on the main thread.
  for (int k = 0; k < threads; ++k)
    if (!specs[k].want_pairs) launch_worker(k, false, specs[k].order_mode);

  if (try_pairs) {
    pr = make_pairs(inst, a.prep, 0.05, a.group, std::min(0.45, 0.08 * a.time), a.params.grain, a.params.one_way,
                    a.params.tilt);
  }
  const bool have_pairs = !pr.parts.empty();

  // Launch paired workers (or fallback single workers with distinct order modes if no pairs formed).
  int fallback_ord = 4;
  for (int k = 0; k < threads; ++k) {
    if (!specs[k].want_pairs) continue;
    const int ord = have_pairs ? specs[k].order_mode : (fallback_ord++);
    specs[k].order_mode = ord;
    launch_worker(k, have_pairs, ord);
  }
  for (auto& th : pool) th.join();
  for (int k = 0; k < threads; ++k) {
    if (!a.quiet)
      std::fprintf(stderr, "[%6.2fs] stage1 worker %d (%s%s, ord=%d): length %.1f\n", seconds_since(t0), k,
                   res[k].paired ? "pairs" : "single", res[k].used_tilt ? ",tilt" : "", specs[k].order_mode,
                   res[k].len);
  }
  std::sort(res.begin(), res.end(), [](const SetCand& u, const SetCand& v) { return u.len < v.len; });
  return res;
}

// MR2 Stage 2: continue shrinking the best feasible Stage 1 candidate(s) on individual pieces until dl.
// Keeps at least 1 worker on the best paired candidate (within 1.05 * best) when threads >= 4 without
// starving the main focus_tol basin, and when --tilt > 0 runs a tilt=0 / tilt>0 portfolio.
std::vector<Item> sets_stage2(const Instance& inst, const Args& a, const std::vector<SetCand>& cands,
                              int threads, Deadline dl, Clock::time_point t0, double share_margin = 0.002) {
  const size_t max_close = static_cast<size_t>(std::max(2, threads / 2));
  std::vector<const SetCand*> close;
  for (const SetCand& c : cands) {
    if (c.items.empty()) continue;
    if (close.empty() || (close.size() < max_close && c.len <= close[0]->len * a.focus_tol)) close.push_back(&c);
  }
  if (close.empty()) return {};
  const double best_s1 = close[0]->len;
  const SetCand* extra_paired = nullptr;
  if (threads >= 4) {
    bool has_paired = false;
    for (const SetCand* c : close)
      if (c->paired) has_paired = true;
    if (!has_paired) {
      for (const SetCand& c : cands) {
        if (!c.items.empty() && c.paired) {
          if (c.len <= best_s1 * 1.05) extra_paired = &c;
          break;
        }
      }
    }
  }
  if (dl.expired()) return close[0]->items;

  const bool split_tilt = a.params.tilt > 0.0 && threads >= 2;
  const int n_zero = split_tilt ? std::max(1, threads / 2) : 0;
  const size_t max_close_zero = static_cast<size_t>(std::max(2, n_zero / 2));
  std::vector<const SetCand*> close_zero, tilt_seeds;
  const SetCand* extra_paired_zero = nullptr;
  if (split_tilt) {
    for (const SetCand& c : cands) {
      if (c.items.empty() || c.used_tilt) continue;
      if (close_zero.empty() || (close_zero.size() < max_close_zero && c.len <= close_zero[0]->len * a.focus_tol))
        close_zero.push_back(&c);
    }
    if (threads >= 4 && !close_zero.empty()) {
      bool has_paired = false;
      for (const SetCand* c : close_zero)
        if (c->paired) has_paired = true;
      if (!has_paired) {
        for (const SetCand& c : cands) {
          if (!c.items.empty() && !c.used_tilt && c.paired) {
            if (c.len <= close_zero[0]->len * 1.05) extra_paired_zero = &c;
            break;
          }
        }
      }
    }
    tilt_seeds = close;
    if (!close_zero.empty() && close_zero[0]->len <= best_s1 * 1.05 &&
        std::find(tilt_seeds.begin(), tilt_seeds.end(), close_zero[0]) == tilt_seeds.end()) {
      tilt_seeds.insert(tilt_seeds.begin() + std::min<size_t>(1, tilt_seeds.size()), close_zero[0]);
    }
  }

  SharedStrip shared[2];
  std::vector<SetCand> res(threads);
  std::vector<std::thread> pool;
  for (int k = 0; k < threads; ++k)
    pool.emplace_back([&, k]() {
      try {
        SearchParams P = a.params;
        P.order_mode = 0;
        P.pattern_variant = k;
        if (P.grain) P.y_dir = (k & 1) ? -1 : 1;
        const SetCand* src_ptr = nullptr;
        if (split_tilt) {
          if (k < n_zero) {
            const auto& zpool = (!close_zero.empty() && close_zero[0]->len <= best_s1 * 1.05) ? close_zero : close;
            if (extra_paired_zero && k == n_zero - 1 && n_zero >= 2) src_ptr = extra_paired_zero;
            else src_ptr = zpool[static_cast<size_t>(k) % zpool.size()];
            P.tilt = src_ptr->used_tilt ? a.params.tilt : 0.0;
          } else {
            if (extra_paired && k == threads - 1 && threads - n_zero >= 2) src_ptr = extra_paired;
            else src_ptr = tilt_seeds[static_cast<size_t>(k - n_zero) % tilt_seeds.size()];
          }
        } else {
          const int n_ep = (!a.params.one_way && threads >= 6) ? 2 : 1;
          if (extra_paired && k >= threads - n_ep) src_ptr = extra_paired;
          else src_ptr = close[static_cast<size_t>(k) % close.size()];
        }
        const SetCand& src = *src_ptr;
        const uint64_t seed = a.seed * 1000003ULL + 104729ULL + k;
        Layout L(inst, src.len);
        L.rebuild(src.items, src.len);
        Searcher S(inst, P, seed, dl);
        // Paired layouts were just expanded into individual pieces and may still have quick gains
        // from slightly larger steps; already-converged single layouts resume near shrink_min.
        const double s0 = src.paired ? std::min(P.shrink_init, 4.0 * P.shrink_min)
                                     : std::min(P.shrink_init, 2.0 * P.shrink_min);
        S.share(&shared[P.tilt > 0.0], (k % 2) == 1, share_margin);
        S.continue_strip(L, s0);
        if (L.n_pairs() == 0 && !L.items.empty()) {
          res[k].items = std::move(L.items);
          res[k].len = L.max_x() + kEdge;
          res[k].paired = src.paired;
          res[k].used_tilt = src.used_tilt || P.tilt > 0.0;
        }
      } catch (const std::exception& e) {
        std::fprintf(stderr, "stage2 worker %d stopped: %s\n", k, e.what());
      }
    });
  for (auto& th : pool) th.join();
  const std::vector<Item>* best_items = &close[0]->items;
  double best_len = close[0]->len;
  for (int k = 0; k < threads; ++k) {
    if (!a.quiet)
      std::fprintf(stderr, "[%6.2fs] stage2 worker %d (from %s%s): length %.1f\n", seconds_since(t0), k,
                   res[k].paired ? "pairs" : "single", res[k].used_tilt ? ",tilt" : "", res[k].len);
    if (!res[k].items.empty() && res[k].len < best_len) {
      best_len = res[k].len;
      best_items = &res[k].items;
    }
  }
  return *best_items;
}

std::vector<Item> sets_mode(const Instance& inst, const Args& a, int n, int threads, Deadline dl, Clock::time_point t0) {
  const auto rem = std::chrono::duration<double>(dl.t - Clock::now());
  const Deadline dl1{Clock::now() + std::chrono::duration_cast<Clock::duration>(rem * a.stage1_frac)};
  std::vector<SetCand> cands = sets_stage1(inst, a, n, threads, dl1, t0);
  return sets_stage2(inst, a, cands, threads, dl, t0);
}

// MR2 for large N: solve ceil(n/block) independent blocks, then place them end to end (theory T3).
std::vector<Item> sets_tiled(const Instance& inst, const Args& a, int n, int threads, Deadline dl, Clock::time_point t0) {
  if (a.block <= 0 || n <= a.block) return sets_mode(inst, a, n, threads, dl, t0);
  const int nb = (n + a.block - 1) / a.block;
  std::vector<Item> all;
  double edge = 0;  // right end of what is already placed
  int left_sets = n;
  for (int b = 0; b < nb; ++b) {
    const int k = left_sets / (nb - b);
    left_sets -= k;
    const auto left = std::chrono::duration<double>(dl.t - Clock::now());
    const Deadline d{Clock::now() + std::chrono::duration_cast<Clock::duration>(left / (nb - b))};
    std::vector<Item> blk = sets_mode(inst, a, k, threads, d, t0);
    double x0 = 1e18;
    Placed g;
    for (const Item& it : blk) { transform_shape(inst.types[it.type], it.pose, g); x0 = std::min(x0, g.box.x0); }
    const double shift = b == 0 ? 0.0 : edge + kGap + 1e-3 - x0;
    for (Item& it : blk) { it.pose.x += shift; transform_shape(inst.types[it.type], it.pose, g); edge = std::max(edge, g.box.x1); all.push_back(it); }
  }
  return all;
}

// Right end of a layout measured on the input outlines (the search outlines may stick out a little further).
double exact_length(const Instance& inst, const std::vector<Item>& items) {
  double x1 = 0;
  for (const Item& it : items) {
    const PieceType& t = inst.types[it.type];
    if (t.circle) {
      x1 = std::max(x1, it.pose.x + t.radius);
      continue;
    }
    const double phi = it.pose.th + t.theta0, c = std::cos(phi), s = std::sin(phi);
    for (const Vec& v : t.orig) x1 = std::max(x1, rotate(v - t.centroid, c, s).x + it.pose.x);
  }
  return x1;
}

// World rotations (radians) the current mode allows for t; empty = any rotation.
std::vector<double> mode_angles(const PieceType& t, const SearchParams& P) {
  std::vector<double> r;
  if (!t.allowed_angles.empty()) {
    for (double deg : t.allowed_angles) r.push_back(deg * kPi / 180.0);
    return r;
  }
  if (!P.grain) return r;
  for (double base : {0.0, kPi}) {
    if (base > 0 && P.one_way) break;
    r.push_back(base);
    if (P.tilt > 0) {
      r.push_back(base - P.tilt);
      r.push_back(base + P.tilt);
    }
  }
  return r;
}

constexpr double kInitTol = 1e-4;  // mm

// Rigid pose (rotation + shift, no mirroring) that takes t.orig onto the world vertices w. False if there is
// none within kInitTol, or if its rotation is not one of `angles` (when that list is not empty).
bool rigid_pose(const PieceType& t, const Poly& w, const std::vector<double>& angles, Pose& out) {
  const size_t n = t.orig.size();
  if (n == 0 || w.size() != n) return false;
  Vec mo{0, 0}, mw{0, 0};
  for (size_t k = 0; k < n; ++k) {
    mo = mo + t.orig[k];
    mw = mw + w[k];
  }
  mo = mo * (1.0 / static_cast<double>(n));
  mw = mw * (1.0 / static_cast<double>(n));
  double sc = 0, sd = 0;
  for (size_t k = 0; k < n; ++k) {
    sc += cross(t.orig[k] - mo, w[k] - mw);
    sd += dot(t.orig[k] - mo, w[k] - mw);
  }
  auto fits = [&](double phi) {
    const double c = std::cos(phi), s = std::sin(phi);
    for (size_t k = 0; k < n; ++k)
      if (!(norm(rotate(t.orig[k] - mo, c, s) + mw - w[k]) <= kInitTol)) return false;
    const Vec o = mw - rotate(mo - t.centroid, c, s);
    out.th = phi - t.theta0;
    out.x = o.x;
    out.y = o.y;
    return true;
  };
  const double phi = std::atan2(sc, sd);
  if (angles.empty()) {
    // rounded coordinates leave a tiny noise in phi: prefer the exact multiple of 90 degrees
    return fits(0.5 * kPi * std::round(phi / (0.5 * kPi))) || fits(phi);
  }
  double best = angles[0];
  for (double g : angles)
    if (std::fabs(std::remainder(g - phi, 2.0 * kPi)) < std::fabs(std::remainder(best - phi, 2.0 * kPi))) best = g;
  return fits(best);
}

// Reads the --init layout: exactly one set, each piece a rigid motion of its type in the current rotation mode.
std::vector<Item> load_init(const Instance& inst, const SearchParams& P, const std::string& path) {
  std::ifstream f(path, std::ios::binary);
  if (!f) throw std::runtime_error("cannot open init layout " + path);
  std::ostringstream ss;
  ss << f.rdbuf();
  const std::string text = ss.str();  // the parser keeps a reference to it
  const JVal root = JsonParser(text).parse();
  const JVal* pl = root.get("placements");
  if (!pl || pl->kind != JVal::Arr) throw std::runtime_error("init layout: missing array \"placements\"");
  auto point = [](const JVal& v, const std::string& id) {
    if (v.kind != JVal::Arr || v.arr.size() != 2 || v.arr[0].kind != JVal::Num || v.arr[1].kind != JVal::Num ||
        !std::isfinite(v.arr[0].num) || !std::isfinite(v.arr[1].num))
      throw std::runtime_error("init layout: bad point in piece " + id);
    return Vec{v.arr[0].num, v.arr[1].num};
  };
  std::vector<int> left;
  for (const PieceType& t : inst.types) left.push_back(t.qty);
  std::vector<Item> items;
  for (const JVal& p : pl->arr) {
    const JVal* id = p.get("piece_id");
    if (!id || id->kind != JVal::Str) throw std::runtime_error("init layout: placement without \"piece_id\"");
    const JVal *vs = p.get("vertices"), *ce = p.get("center");
    Poly w;
    if (vs && vs->kind == JVal::Arr)
      for (const JVal& v : vs->arr) w.push_back(point(v, id->str));
    bool known = false, free_slot = false, done = false;
    for (size_t k = 0; k < inst.types.size() && !done; ++k) {  // several types may share one id
      const PieceType& t = inst.types[k];
      if (t.id != id->str) continue;
      known = true;
      if (left[k] <= 0) continue;
      free_slot = true;
      Item it;
      it.type = static_cast<int>(k);
      if (t.circle) {
        if (!ce) continue;
        const Vec c = point(*ce, t.id);
        it.pose.th = 0;
        it.pose.x = c.x;
        it.pose.y = c.y;
      } else if (!rigid_pose(t, w, mode_angles(t, P), it.pose)) {
        continue;
      }
      items.push_back(it);
      --left[k];
      done = true;
    }
    if (done) continue;
    if (!known) throw std::runtime_error("init layout: unknown piece " + id->str);
    if (!free_slot) throw std::runtime_error("init layout: too many pieces " + id->str);
    throw std::runtime_error("init layout: piece " + id->str +
                             " is not a rotated and shifted copy of the input outline at an allowed angle");
  }
  for (size_t k = 0; k < left.size(); ++k)
    if (left[k] > 0) throw std::runtime_error("init layout: missing piece " + inst.types[k].id);
  return items;
}

// Shortens the valid layout `init` (exact length init_len) until the deadline. inst.L must already be relaxed.
std::vector<Item> recompact(const Instance& inst, const Args& a, const std::vector<Item>& init, double init_len,
                            int threads, Deadline dl, Clock::time_point t0, double share_margin = 0.002) {
  bool tilted = false;
  for (const Item& it : init) {
    const double phi = it.pose.th + inst.types[it.type].theta0;
    tilted = tilted || std::fabs(std::remainder(phi, kPi)) > 1e-9;
  }
  // The search keeps slightly wider gaps than the final check, so a layout packed to the limit can start with
  // a few marginal conflicts: resolve them first, in a strip that is a little longer if need be.
  const auto rem = std::chrono::duration<double>(dl.t - Clock::now());
  const Deadline fix{Clock::now() + std::chrono::duration_cast<Clock::duration>(rem * 0.25)};
  for (const double grow : {1.0, 1.0005, 1.003, 1.01}) {
    const double len = init_len * grow + kEdge;
    Layout L(inst, len);
    L.rebuild(init, len);
    if (L.n_pairs() > 0) {
      Searcher S(inst, a.params, a.seed, fix);
      if (!S.separate(L)) continue;
    }
    const std::vector<SetCand> cands{{L.items, len, false, tilted && a.params.tilt > 0}};
    return sets_stage2(inst, a, cands, threads, dl, t0, share_margin);
  }
  return init;
}

// MR2 Stage 3 (long runs): the search outlines of Stages 1-2 are grown by simplify_frac, which leaves slack
// between neighbours. Continues from `best` on the exact outlines; returns `best` unless the result is strictly
// shorter and passes the final check with every piece in place.
std::vector<Item> exact_compress(const Instance& inst, double Lorig, const Args& a, const std::vector<Item>& best,
                                 int threads, Deadline dl, Clock::time_point t0) {
  if (best.empty() || dl.expired()) return best;
  Instance exact = inst;
  PrepParams pp = a.prep;
  pp.simplify_frac = 0.0;
  pp.max_poles = 24;
  pp.pole_stop_frac = 0.17;
  exact.L = Lorig;
  preprocess(exact, pp);
  exact.L = inst.L;
  // theta0 is taken from the search outline, so the same world pose has another th in each instance
  auto move_to = [](const Instance& from, const Instance& to, std::vector<Item> items) {
    for (Item& it : items)
      if (!from.types[it.type].circle) it.pose.th += from.types[it.type].theta0 - to.types[it.type].theta0;
    return items;
  };
  Args a3 = a;
  a3.prep = pp;
  a3.params.shrink_min = std::min(a.params.shrink_min, 0.00015);
  a3.params.refine_min = 0.02;
  const double len = exact_length(inst, best);
  const std::vector<Item> res = move_to(
      exact, inst, recompact(exact, a3, move_to(inst, exact, best), len, threads, dl, t0, 0.0005));
  Instance chk = inst;
  chk.L = Lorig;
  int ok = 0;
  const double len3 = exact_length(inst, res);
  const bool valid = res.size() == best.size() && len3 <= Lorig + 5e-7 &&
                     finalize(chk, res, &ok, false).size() == best.size() && ok == a.sets;
  if (!a.quiet)
    std::fprintf(stderr, "[%6.2fs] stage3 exact outlines: %.3f -> %.3f (%s)\n", seconds_since(t0), len, len3,
                 valid ? "valid" : "invalid");
  return valid && len3 < len - 1e-9 ? res : best;
}

// Original problem: maximise the number of sets in the fixed sheet (tiles, then global workers).
std::vector<Item> original_pipeline(const Instance& inst, const Args& a, int n_ub, Clock::time_point t0) {
    const double reserve = 1.5 + 0.02 * a.time;
    const Deadline dl{t0 + std::chrono::duration_cast<Clock::duration>(
                               std::chrono::duration<double>(std::max(0.5, a.time - reserve)))};
    int threads = a.threads > 0 ? a.threads : static_cast<int>(std::min(8u, std::max(1u, std::thread::hardware_concurrency())));
    Shared sh;
    if (a.tile_frac > 0 && n_ub >= 2) {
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
    std::vector<std::thread> pool;
    for (int k = 0; k < threads; ++k)
      pool.emplace_back(worker, std::cref(inst), a.params, a.seed * 1000003ULL + k, dl, n_ub, std::ref(sh), k,
                        !a.quiet, a.stats, t0);
    for (auto& th : pool) th.join();
    return sh.best;
}

}  // namespace

int main(int argc, char** argv) {
  const auto t0 = Clock::now();
  Args a;
  if (!parse_args(argc, argv, a)) {
    usage();
    return 2;
  }
  Instance inst;
  std::vector<Item> init;  // --init: the layout to re-compact
  double init_len = 0;
  try {
    inst = load_instance(a.in);
    if (!a.piece_rules.empty()) {
      const std::vector<std::string> unknown = load_piece_rules(inst, a.piece_rules);
      if (!a.quiet && !unknown.empty())
        std::fprintf(stderr, "warning: %zu unknown piece id(s) in %s\n", unknown.size(), a.piece_rules.c_str());
    }
    if (!a.defects.empty()) load_defects(inst, a.defects);
    if (a.repeat_x >= 0) inst.repeat_x = a.repeat_x;
    if (a.repeat_y >= 0) inst.repeat_y = a.repeat_y;
    if (a.repeat_tol >= 0) inst.repeat_tol = a.repeat_tol;
    if (inst.has_piece_angles || inst.has_pattern_repeat()) {
      a.params.grain = true;
      a.params.free_rotation = false;
    }
    if (inst.has_pattern_repeat() || !inst.defects.empty()) {
      // copied or shifted blocks would land on the defects and leave the phase of the pattern
      a.periodic = false;
      a.tile_frac = 0.0;
      a.block = 0;
    }
    if (a.sets == 0 && inst.min_length && inst.demand_sets > 0) a.sets = inst.demand_sets;
    auto apply_mr2_prep = [&](PrepParams& pp) {
      if (!a.custom_shrink_init) a.params.shrink_init = 0.007;
      if (!a.custom_shrink_min) a.params.shrink_min = 0.0005;
      pp.pole_stop_frac = 0.17;
    };
    if (!a.init.empty() && a.sets != 1) throw std::runtime_error("--init needs --sets 1");
    // the grown search outlines of a tight input layout would overlap: search on the exact ones
    auto apply_init_prep = [&](PrepParams& pp) {
      if (!a.init.empty()) pp.simplify_frac = 0.0;
    };
    PrepParams pp;
    const bool direct_mr2_grain = (a.sets > 0 && a.params.grain && (a.ml || a.config >= 0));
    if (direct_mr2_grain) {
      // Grain mode does not use learned rotation priors and MR2 chooses `fine` directly: preprocess once.
      const int c = a.config >= 0 ? a.config : config_index("fine");
      apply_config(c, pp, a.params);
      if (a.config < 0) apply_mr2_prep(pp);
      apply_init_prep(pp);
      preprocess(inst, pp);
      a.prep = pp;
      if (!a.quiet) std::fprintf(stderr, "config %s (predicted gain +0.0000)\n", config_name(c));
    } else {
      apply_init_prep(pp);
      preprocess(inst, pp);
      // Both models were trained on features of the default preprocessing; rot_w survives a re-run.
      if (a.ml) apply_rotation_prior(inst);
      if (a.ml || a.config >= 0) {
        double gain = 0;
        const int c = a.config >= 0 ? a.config : (a.sets > 0 ? config_index("fine") : choose_config(inst, &gain));
        apply_config(c, pp, a.params);
        if (a.sets > 0 && a.config < 0) apply_mr2_prep(pp);
        apply_init_prep(pp);
        if (c != 0) preprocess(inst, pp);
        a.prep = pp;
        if (!a.quiet) std::fprintf(stderr, "config %s (predicted gain %+.4f)\n", config_name(c), gain);
      }
    }
    if (!a.init.empty()) {
      init = load_init(inst, a.params, a.init);
      init_len = exact_length(inst, init);
      int ok = 0;
      if (finalize(inst, init, &ok, false).size() != init.size() || ok != 1)
        throw std::runtime_error("init layout is not valid (outside the fabric, on a defect, gap too small or out of phase)");
    }
  } catch (const std::exception& e) {
    std::fprintf(stderr, "error: %s\n", e.what());
    try {
      write_solution(a.out, Instance{}, {});  // an empty layout is always valid (n = 0)
    } catch (const std::exception&) {
    }
    if (a.sets > 0 && !a.report.empty()) {
      std::ofstream rf(a.report);
      rf << "{\"mr2\":true,\"status\":\"error\",\"sets\":0,\"requested\":" << a.sets
         << ",\"length\":0.0000,\"length_needed\":0.0000,\"density\":0.0000,\"lower_bound\":0.0000,"
            "\"leftover\":{\"x0\":0.0000,\"length\":0.0000,\"width\":0.0000},\"time_s\":"
         << seconds_since(t0) << "}\n";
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
  const int n_ub = impossible ? 0 : static_cast<int>(std::min(1e7, std::floor(inst.L * inst.W / inst.set_area)));

  std::vector<Item> best;
  const bool allow_nudge = !a.params.grain && !inst.has_piece_angles && !inst.has_pattern_repeat();
  if (a.sets > 0) {
    if (impossible) {
      write_solution(a.out, inst, {});
      char b0[600];
      const double lb = inst.W > 0 ? a.sets * inst.set_area / inst.W : 0.0;
      std::snprintf(b0, sizeof b0,
        "{\"mr2\":true,\"status\":\"infeasible\",\"sets\":0,\"requested\":%d,\"length\":0.0000,\"length_needed\":0.0000,"
        "\"density\":0.0000,\"lower_bound\":%.4f,\"leftover\":{\"x0\":0.0000,\"length\":%.4f,\"width\":%.4f},\"time_s\":%.2f}",
        a.sets, lb, inst.L, inst.W, seconds_since(t0));
      std::fprintf(stderr, "%s\n", b0);
      if (!a.report.empty()) { std::ofstream rf(a.report); rf << b0 << "\n"; }
      return 3;
    }
    const double Lorig = inst.L;
    const double reserve = std::min(1.5, 0.08 * a.time + 0.15) + 0.02 * a.time;
    const auto budget = std::chrono::duration<double>(std::max(0.3, a.time - reserve));
    const Deadline dl{t0 + std::chrono::duration_cast<Clock::duration>(budget)};
    const int threads = a.threads > 0 ? a.threads : static_cast<int>(std::min(8u, std::max(1u, std::thread::hardware_concurrency())));
    int req = a.sets;

    auto run_original_fallback = [&](double need_est) -> int {
      inst.L = Lorig;
      Args a2 = a;
      const double rem_s = std::max(0.5, std::chrono::duration<double>(dl.t - Clock::now()).count());
      a2.time = seconds_since(t0) + rem_s + reserve;
      std::vector<Item> orig = original_pipeline(inst, a2, n_ub, t0);
      // keep, per piece type, the N*qty pieces that end furthest left: N complete sets with the shortest strip
      std::vector<std::vector<std::pair<double, size_t>>> by_type(inst.types.size());
      for (size_t i = 0; i < orig.size(); ++i) { Placed h; transform_shape(inst.types[orig[i].type], orig[i].pose, h); by_type[orig[i].type].push_back({h.box.x1, i}); }
      std::vector<Item> sel;
      for (size_t t = 0; t < inst.types.size(); ++t) {
        std::sort(by_type[t].begin(), by_type[t].end());
        const size_t want = static_cast<size_t>(req) * inst.types[t].qty;
        for (size_t k = 0; k < std::min(want, by_type[t].size()); ++k) sel.push_back(orig[by_type[t][k].second]);
      }
      int keep = 0;
      std::vector<Placement> pl = finalize(inst, sel, &keep, allow_nudge);
      double used = 0;
      for (const Placement& p : pl) { Placed h; transform_shape(inst.types[p.type], p.pose, h); used = std::max(used, h.box.x1); }
      write_solution(a.out, inst, pl);
      char b2[600];
      std::snprintf(b2, sizeof b2,
        "{\"mr2\":true,\"status\":\"%s\",\"sets\":%d,\"requested\":%d,\"length\":%.4f,\"length_needed\":%.4f,\"density\":%.4f,"
        "\"lower_bound\":%.4f,\"leftover\":{\"x0\":%.4f,\"length\":%.4f,\"width\":%.4f},\"source\":\"original\",\"time_s\":%.2f}",
        keep == req ? "ok" : "infeasible", keep, req, used, need_est, used > 0 ? keep * inst.set_area / (inst.W * used) : 0.0,
        req * inst.set_area / inst.W, used, std::max(0.0, Lorig - used), inst.W, seconds_since(t0));
      std::fprintf(stderr, "%s\n", b2);
      if (!a.report.empty()) { std::ofstream rf(a.report); rf << b2 << "\n"; }
      return keep == req ? 0 : 3;
    };

    // If mathematically impossible to fit req sets in Lorig (even at 100% density),
    // dedicate 100% of budget directly to the original-problem solver for maximum feasible sets.
    if (req > n_ub) {
      return run_original_fallback(req * inst.set_area / inst.W);
    }

    inst.L = std::max(inst.L, 3.0 * a.sets * inst.set_area / inst.W + 3000.0);  // MR2: length is free
    auto need_of = [&](const std::vector<Item>& its) {
      double nd = 0;
      Placed q;
      for (const Item& it : its) { transform_shape(inst.types[it.type], it.pose, q); nd = std::max(nd, q.box.x1); }
      return nd;
    };

    bool used_stage3 = false;
    if (!init.empty()) {
      best = recompact(inst, a, init, init_len, threads, dl, t0);
    } else if (a.block > 0 && req > a.block) {
      const auto dl_first = Deadline{t0 + std::chrono::duration_cast<Clock::duration>(budget * a.stage1_frac)};
      best = sets_tiled(inst, a, req, threads, dl_first, t0);
      const double first_need = need_of(best);
      if (first_need > Lorig) return run_original_fallback(first_need);
      if (!best.empty() && !dl.expired()) {
        std::vector<SetCand> cands{{best, first_need + kEdge, false}};
        best = sets_stage2(inst, a, cands, threads, dl, t0);
      }
    } else {
      // Stage 1: diverse single + paired strip packing; check if req sets fit in Lorig.
      const auto dl1 = Deadline{t0 + std::chrono::duration_cast<Clock::duration>(budget * a.stage1_frac)};
      std::vector<SetCand> cands = sets_stage1(inst, a, req, threads, dl1, t0);
      const double first_need = cands.empty() || cands[0].items.empty() ? 1e18 : need_of(cands[0].items);
      if (first_need > Lorig) {
        return run_original_fallback(first_need);
      }
      // Stage 2: req sets fit in Lorig -> use remaining budget to refine the best candidate(s)
      // on individual pieces (this also refines expanded paired layouts).
      // Long runs keep the last third of the post-Stage-1 budget for Stage 3 (exact outlines).
      const bool stage3 = a.time >= 10.0 && a.stage1_frac < 0.95;
      const double s2_frac = a.stage1_frac + (1.0 - a.stage1_frac) * (2.0 / 3.0);
      const Deadline dl2 = stage3 ? Deadline{t0 + std::chrono::duration_cast<Clock::duration>(budget * s2_frac)} : dl;
      best = sets_stage2(inst, a, cands, threads, dl2, t0);
      if (stage3) {
        std::vector<Item> exact = exact_compress(inst, Lorig, a, best, threads, dl, t0);
        // exact_compress already verified len3 <= Lorig + 5e-7 and finalize() on Lorig.
        if (exact.size() == best.size() && exact_length(inst, exact) < exact_length(inst, best) - 1e-9) {
          best = std::move(exact);
          used_stage3 = true;
        }
      }
    }
    inst.L = Lorig;
    if (!init.empty()) {
      int ok = 0;  // never return anything worse than the (valid) input layout
      if (exact_length(inst, best) > init_len || finalize(inst, best, &ok, false).size() != init.size() || ok != 1)
        best = init;
    }
    // Keep only pieces inside the real sheet; incomplete sets are dropped by finalize (removing a set keeps validity).
    std::vector<Item> kept;
    Placed g;
    for (const Item& it : best) { transform_shape(inst.types[it.type], it.pose, g); if (g.box.x1 <= Lorig + 1e-9) kept.push_back(it); }
    const bool fits = !init.empty() || used_stage3 || kept.size() == best.size();
    double need = 0;
    if (used_stage3) {
      need = exact_length(inst, best);
    } else {
      for (const Item& it : best) { transform_shape(inst.types[it.type], it.pose, g); need = std::max(need, g.box.x1); }
    }
    int ns = 0;
    std::vector<Placement> pl = finalize(inst, fits ? best : kept, &ns, allow_nudge && init.empty());
    write_solution(a.out, inst, pl);
    double used = 0;
    if (used_stage3) {
      std::vector<Item> pl_items;
      pl_items.reserve(pl.size());
      for (const Placement& p : pl) pl_items.push_back({p.type, p.pose});
      used = exact_length(inst, pl_items);
    } else {
      for (const Placement& p : pl) { Placed h; Item tmp; tmp.type = p.type; tmp.pose = p.pose; transform_shape(inst.types[tmp.type], tmp.pose, h); used = std::max(used, h.box.x1); }
    }
    char buf[600];
    std::snprintf(buf, sizeof buf,
      "{\"mr2\":true,\"status\":\"%s\",\"sets\":%d,\"requested\":%d,\"length\":%.4f,\"length_needed\":%.4f,\"density\":%.4f,"
      "\"lower_bound\":%.4f,\"leftover\":{\"x0\":%.4f,\"length\":%.4f,\"width\":%.4f},\"time_s\":%.2f}",
      ns == a.sets ? "ok" : "infeasible", ns, a.sets, used, need, used > 0 ? ns * inst.set_area / (inst.W * used) : 0.0,
      a.sets * inst.set_area / inst.W, used, std::max(0.0, Lorig - used), inst.W, seconds_since(t0));
    std::fprintf(stderr, "%s\n", buf);
    if (!a.report.empty()) { std::ofstream rf(a.report); rf << buf << "\n"; }
    return ns == a.sets ? 0 : 3;
  }
  if (n_ub > 0) best = original_pipeline(inst, a, n_ub, t0);

  int n = 0;
  try {
    write_solution(a.out, inst, finalize(inst, best, &n, allow_nudge));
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
