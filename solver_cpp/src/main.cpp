// nest: fabric marker solver for IT Hackathon 2026.
// Usage: nest <input.json> [output.json|-] [--time SEC] [--threads N] [--seed S] [--quiet]
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <functional>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include "output.hpp"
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
  double tile_frac = 0.8;  // share of the search budget spent on tiles (0 disables tiling)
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
               "  --tile-frac F  share of the budget for tile packing (default 0.8, 0 = off)\n"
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

// Phase 1: strip-pack a block of tile.k sets (from scratch, or continuing tile.items) until the deadline.
void tile_worker(const Instance& inst, SearchParams P, uint64_t seed, Deadline dl, Tile& tile) {
  try {
    Searcher S(inst, P, seed, dl);
    Layout L(inst, inst.L);
    if (tile.items.empty()) {
      S.minimize_strip(L, tile.k);
    } else {
      L.rebuild(tile.items, tile.len);
      S.continue_strip(L);
    }
    tile = {tile.k, L.max_x() + kEdge, L.items};
  } catch (const std::exception& e) {
    std::fprintf(stderr, "tile k=%d stopped: %s\n", tile.k, e.what());
  }
}

void run_tiles(const Instance& inst, const SearchParams& P, uint64_t seed, Deadline dl, std::vector<Tile>& jobs) {
  std::vector<std::thread> pool;
  for (size_t j = 0; j < jobs.size(); ++j)
    pool.emplace_back(tile_worker, std::cref(inst), P, seed + j, dl, std::ref(jobs[j]));
  for (auto& th : pool) th.join();
}

void keep_shortest(std::vector<Tile>& best, const std::vector<Tile>& res) {
  for (const Tile& t : res) {
    if (t.items.empty()) continue;
    bool merged = false;
    for (Tile& b : best)
      if (b.k == t.k) {
        if (t.len < b.len) b = t;
        merged = true;
      }
    if (!merged) best.push_back(t);
  }
}

// Tile sizes worth trying: estimated tile length (at ~80% density) closest to ~800 mm first,
// at most kMaxTileItems pieces per tile so that strip packing still converges.
std::vector<int> tile_sizes(const Instance& inst, int n_ub) {
  constexpr int kMaxTileItems = 400;
  const int k_max = std::max(1, std::min(n_ub, kMaxTileItems / std::max(1, inst.pieces_per_set)));
  std::vector<int> ks;
  for (int k = 1; k <= std::min(k_max, 12); ++k) ks.push_back(k);
  for (int m : {4, 5, 6, 8, 10, 12, 16}) ks.push_back(std::clamp(n_ub / m, 1, k_max));
  ks.push_back(k_max);
  std::sort(ks.begin(), ks.end());
  ks.erase(std::unique(ks.begin(), ks.end()), ks.end());
  auto score = [&](int k) { return std::fabs(std::log(k * inst.set_area / (inst.W * 0.8) / 800.0)); };
  std::stable_sort(ks.begin(), ks.end(), [&](int a, int b) { return score(a) < score(b); });
  return ks;
}

// Stage A: every thread packs one tile size from scratch. Stage B: all threads continue the tile
// sizes used by the best knapsack combination (different seeds), keeping the shortest per size.
std::vector<Item> tile_phase(const Instance& inst, const Args& a, int n_ub, int threads, Deadline dl,
                             Clock::time_point t0) {
  const std::vector<int> ks = tile_sizes(inst, n_ub);
  const Deadline mid{Clock::now() + (dl.t - Clock::now()) / 2};
  std::vector<Tile> jobs(static_cast<size_t>(threads));
  for (int j = 0; j < threads; ++j) jobs[j].k = ks[j % ks.size()];
  run_tiles(inst, a.params, a.seed * 7919ULL, mid, jobs);
  std::vector<Tile> best;  // shortest tile per k
  keep_shortest(best, jobs);

  std::vector<int> focus;
  for (int t : choose_tiles(inst, best))
    if (std::find(focus.begin(), focus.end(), t) == focus.end()) focus.push_back(t);
  if (!focus.empty()) {
    for (int j = 0; j < threads; ++j) jobs[j] = best[focus[j % focus.size()]];
    run_tiles(inst, a.params, a.seed * 7919ULL + 104729ULL, dl, jobs);
    keep_shortest(best, jobs);
  }
  if (!a.quiet)
    for (const Tile& t : best)
      std::fprintf(stderr, "[%6.2fs] tile k=%d: length %.1f, density %.4f\n", seconds_since(t0), t.k, t.len,
                   t.k * inst.set_area / (inst.W * t.len));
  return assemble_tiles(inst, best);
}

void worker_body(const Instance& inst, SearchParams P, uint64_t seed, Deadline dl, int n_ub, Shared& sh,
                 int id, bool log, bool stats, Clock::time_point t0) {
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

}  // namespace

int main(int argc, char** argv) {
  const auto t0 = Clock::now();
  Args a;
  if (!parse_args(argc, argv, a)) {
    usage();
    return 2;
  }
  Instance inst;
  try {
    inst = load_instance(a.in);
    preprocess(inst, PrepParams{});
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
      std::fprintf(stderr, "type %s x%d: %zu -> %zu vertices, %zu poles, size %.1f, area +%.2f%%\n", t.id.c_str(), t.qty,
                   t.orig.size(), t.search.size(), t.poles.size(), t.size,
                   t.circle ? 0.0 : 100.0 * (std::fabs(signed_area(t.search)) / t.area - 1.0));
  bool impossible = inst.types.empty() || inst.set_area <= 0;
  for (const PieceType& t : inst.types) impossible = impossible || t.fit_angles.empty();
  const int n_ub = impossible ? 0 : static_cast<int>(std::min(1e7, std::floor(inst.L * inst.W / inst.set_area)));

  std::vector<Item> best;
  if (n_ub > 0) {
    const double reserve = 1.5 + 0.02 * a.time;
    const Deadline dl{t0 + std::chrono::duration_cast<Clock::duration>(
                               std::chrono::duration<double>(std::max(0.5, a.time - reserve)))};
    int threads = a.threads > 0 ? a.threads : static_cast<int>(std::min(8u, std::max(1u, std::thread::hardware_concurrency())));
    Shared sh;
    if (a.tile_frac > 0 && n_ub >= 2) {
      const Deadline dl1{t0 + std::chrono::duration_cast<Clock::duration>(
                                  std::chrono::duration<double>(a.tile_frac * std::max(0.5, a.time - reserve)))};
      const std::vector<Item> tiled = tile_phase(inst, a, n_ub, threads, dl1, t0);
      const int nt = count_sets(inst, tiled);
      if (nt > 0 && sh.offer(nt, tiled) && !a.quiet)
        std::fprintf(stderr, "[%6.2fs] n=%d (tiles)\n", seconds_since(t0), nt);
    }
    std::vector<std::thread> pool;
    for (int k = 0; k < threads; ++k)
      pool.emplace_back(worker, std::cref(inst), a.params, a.seed * 1000003ULL + k, dl, n_ub, std::ref(sh), k,
                        !a.quiet, a.stats, t0);
    for (auto& th : pool) th.join();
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
