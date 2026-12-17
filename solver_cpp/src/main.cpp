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
  double tile_frac = 0.97;  // share of the search budget spent on tiles (0 disables tiling)
  double tile_mm = 800;     // tile length the preferred tile sizes aim at
  double stage_a = 0.5;     // share of the tile phase for stage A (fresh packing)
  double paired_share = 0.5;  // share of the stage A threads that pack nesting pairs
  bool paired_share_set = false;  // true if user explicitly passed --paired-share
  double max_tilt = 8.0;    // max rotation deviation from 0/90/180/270 deg (<0 or >=45: unrestricted)
  bool ml = true;          // learned rotation prior + configuration choice
  bool periodic = true;    // periodic tiles (blocks that interlock when repeated)
  bool pairs = true;       // half of the first tile stage packs nesting pairs as rigid items
  bool spoon = true;       // parallel spoon-stacking for deeply concave strips
  int group = 2;           // largest number of pieces merged into one rigid item (2: pairs only)
  PrepParams prep;         // preprocessing actually used (pairs are built from the same outlines)
  int config = -1;         // forced configuration index (-1: learned choice)
  std::string viz_dump;    // optional path to export stage-by-stage telemetry JSON for demo UI
  SearchParams params;
};

struct VizCapture {
  std::string config_name_s = "base";
  double config_gain = 0.0;
  Pairing pr;
  bool has_pr = false;
  std::vector<int> ks;
  std::vector<Tile> stage_a;
  std::vector<Tile> stage_b;
  std::vector<Item> assembled;
  int assembled_n = 0;
  int periodic_copies = 0;
  double tile_end_s = 0.0;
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
               "  --tile-frac F  share of the budget for tile packing (default 0.97, 0 = off)\n"
               "  --tile-mm MM  tile length the preferred tile sizes aim at (default 800)\n"
               "  --stage-a F   share of the tile phase for stage A, fresh packing (default 0.5)\n"
               "  --paired-share F  share of stage A threads packing nesting pairs (default 0.5)\n"
               "  --max-tilt DEG  max tilt from 0/90/180/270 deg (default 8; <0 or >=45 = unrestricted)\n"
               "  --no-ml    disable the learned rotation prior and configuration choice\n"
               "  --no-periodic  only straight tiles (no wrap-around blocks)\n"
               "  --no-pairs only single pieces in the tile phase (no nesting pairs)\n"
               "  --no-spoon disable spoon-stacking of curved concave strips\n"
               "  --group N  merge nesting pieces into groups of up to N pieces (default 2: pairs)\n"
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
    else if (s == "--viz-dump") { const char* v = next(); if (!v) return false; a.viz_dump = v; }
    else if (s == "--free") a.params.free_rotation = true;
    else if (s == "--trace") a.params.trace = true;
    else if (s == "--no-ml") a.ml = false;
    else if (s == "--no-periodic") a.periodic = false;
    else if (s == "--no-pairs") a.pairs = false;
    else if (s == "--no-spoon") a.spoon = false;
    else if (s == "--group") { const char* v = next(); if (!v) return false; a.group = std::clamp(std::atoi(v), 2, 8); }
    else if (s == "--config") {
      const char* v = next();
      if (!v) return false;
      a.config = config_index(v);
      if (a.config < 0) return false;
    }
    else if (s == "--stage-a") { const char* v = next(); if (!v) return false; a.stage_a = std::clamp(std::atof(v), 0.1, 0.95); }
    else if (s == "--paired-share") { const char* v = next(); if (!v) return false; a.paired_share = std::clamp(std::atof(v), 0.0, 1.0); a.paired_share_set = true; }
    else if (s == "--max-tilt") { const char* v = next(); if (!v) return false; a.max_tilt = std::atof(v); }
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

// Phase 1: strip-pack a block of tile.k sets (from scratch, or continuing tile.items) until the deadline.
// A periodic tile keeps shrinking its period; its items must start feasible for that period.
void tile_worker(const Instance& inst, const Pairing* pr, SearchParams P, uint64_t seed, uint64_t pair_var,
                 Deadline dl, Tile& tile) {
  try {
    if (tile.items.empty() && tile.paired && pr) {  // composites (75% of budget), then split and polish singles (25%)
      const auto now = Clock::now();
      const Deadline dl_pair{now + std::chrono::duration_cast<Clock::duration>((dl.t - now) * 0.75)};
      Searcher S(pr->inst, P, seed, dl_pair);
      Layout L(pr->inst, inst.L);
      S.minimize_pool(L, pair_pool(*pr, tile.k, pair_var));
      std::vector<Item> expanded = expand_pairs(*pr, L.items);
      if (!dl.expired()) {
        Searcher S2(inst, P, seed + 1315423911ULL, dl);
        Layout L2(inst, inst.L);
        L2.rebuild(expanded, L.max_x() + kEdge);
        S2.continue_strip(L2);
        tile = {tile.k, L2.max_x() + kEdge, L2.items, false, true};
      } else {
        tile = {tile.k, L.max_x() + kEdge, std::move(expanded), false, true};
      }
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
  uint64_t paired_idx = 0;
  for (size_t i = 0; i < jobs.size(); ++i) {
    const uint64_t pvar = jobs[i].paired ? paired_idx++ : 0;
    j.pool.emplace_back(tile_worker, std::cref(inst), pr, P, seed + i, pvar, dl, std::ref(jobs[i]));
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

// Stage A: every thread packs one tile size from scratch. Stage B: prioritizes the tile sizes needed
// to reach (n_cur + 1) sets in the shortest total length, plus the current knapsack combination;
// half of the threads continue straight tiles and the other half shrink periodic versions.
std::vector<Tile> two_stages(const Instance& inst, const Args& a, const Pairing& pr, const std::vector<int>& ks,
                             int threads, Deadline dl, VizCapture* viz = nullptr) {
  const auto now = Clock::now();
  const Deadline mid{now + std::chrono::duration_cast<Clock::duration>((dl.t - now) * a.stage_a)};
  // On curved-strip instances with spoon-stacks, paired threads dominate single threads in Stage A:
  // allocate 75% of Stage A threads to paired/spoon (keeping >=1 single thread as safety net),
  // letting extra threads explore both full stacks (pvar 0,1) and medium nimble stacks (pvar >=2).
  const double pshare = (!a.paired_share_set && pr.has_spoon && threads >= 4) ? 0.75 : a.paired_share;
  const int n_paired = pr.parts.empty() ? 0 : static_cast<int>(threads * pshare + 1e-9);
  const int n_single = threads - n_paired;
  std::vector<Tile> jobs(static_cast<size_t>(threads));
  const size_t n_ks_pair = std::min<size_t>(ks.size(), 2);  // focus paired threads on top-2 tile sizes first
  for (int j = 0; j < threads; ++j) {  // both kinds cover the most promising tile sizes first
    jobs[j].paired = j >= n_single;
    if (jobs[j].paired) {
      const int pi = j - n_single;
      jobs[j].k = ks[(pr.has_spoon && pi >= 2) ? ((pi - 2) % n_ks_pair) : (pi % ks.size())];
    } else {
      jobs[j].k = ks[j % ks.size()];
    }
  }
  run_tiles(inst, &pr, a.params, a.seed * 7919ULL, mid, jobs);
  std::vector<Tile> best;  // shortest tile per (k, periodic)
  keep_shortest(best, jobs);
  if (viz) viz->stage_a = best;
  if (!a.quiet)
    for (const Tile& t : best)
      std::fprintf(stderr, "stage A: tile k=%d%s: length %.1f\n", t.k, t.paired ? " (pairs)" : "", t.len);
  const std::vector<int> cur_pick = choose_tiles(inst, best);
  int n_cur = 0;
  for (int t : cur_pick) n_cur += best[t].k;
  std::vector<int> focus = target_tiles(best, n_cur + 1);
  for (int t : cur_pick)
    if (std::find(focus.begin(), focus.end(), t) == focus.end()) focus.push_back(t);
  if (focus.empty()) {
    if (viz) viz->stage_b = best;
    return best;
  }
  const int n_wrap = a.periodic ? std::max(1, threads / 2) : 0;
  jobs = periodic_jobs(best, focus, n_wrap);
  for (int j = 0; static_cast<int>(jobs.size()) < threads; ++j) jobs.push_back(best[focus[j % focus.size()]]);
  run_tiles(inst, &pr, a.params, a.seed * 7919ULL + 104729ULL, dl, jobs);
  keep_shortest(best, jobs);
  if (viz) viz->stage_b = best;
  return best;
}

std::vector<Item> tile_phase(const Instance& inst, const Args& a, int n_ub, int threads, Deadline dl,
                             Clock::time_point t0, VizCapture* viz = nullptr) {
  const std::vector<int> ks = tile_sizes(inst, n_ub, a.tile_mm);
  if (viz) viz->ks = ks;
  Pairing pr;
  if (a.pairs && threads >= 2) {  // capped: it runs before any tile is packed
    pr = make_pairs(inst, a.prep, 0.05, a.group, std::min(2.0, 0.02 * a.time), a.spoon);
    if (viz) {
      viz->pr = pr;
      viz->has_pr = true;
    }
    if (!a.quiet) {
      size_t groups = 0;
      for (const auto& p : pr.parts) groups += p.size() > 2;
      std::fprintf(stderr, "[%6.2fs] %zu nesting composite(s), %zu with more than 2 pieces\n", seconds_since(t0),
                   pr.parts.size(), groups);
    }
  }
  const std::vector<Tile> best = two_stages(inst, a, pr, ks, threads, dl, viz);
  if (!a.quiet)
    for (const Tile& t : best)
      std::fprintf(stderr, "[%6.2fs] tile k=%d%s%s: length %.1f, density %.4f\n", seconds_since(t0), t.k,
                   t.periodic ? " periodic" : "", t.paired ? " (pairs)" : "", t.len,
                   t.k * inst.set_area / (inst.W * t.len));
  int copies = 0;
  std::vector<Item> out = assemble_tiles(inst, best, &copies);
  if (viz) {
    viz->assembled = out;
    viz->periodic_copies = copies;
    viz->tile_end_s = seconds_since(t0);
  }
  if (!a.quiet) std::fprintf(stderr, "[%6.2fs] assembled %d periodic cop%s\n", seconds_since(t0), copies, copies == 1 ? "y" : "ies");
  return out;
}

void viz_escape(std::string& s, const std::string& v) {
  s.push_back('"');
  for (char c : v) {
    if (c == '"' || c == '\\') s.push_back('\\');
    if (static_cast<unsigned char>(c) >= 0x20) s.push_back(c);
  }
  s.push_back('"');
}

void viz_num(std::string& s, double v, const char* fmt = "%.4f") {
  char buf[48];
  std::snprintf(buf, sizeof(buf), fmt, std::isfinite(v) ? v : 0.0);
  s += buf;
}

void viz_poly(std::string& s, const Poly& p) {
  s.push_back('[');
  for (size_t i = 0; i < p.size(); ++i) {
    if (i) s.push_back(',');
    s.push_back('[');
    viz_num(s, p[i].x, "%.3f");
    s.push_back(',');
    viz_num(s, p[i].y, "%.3f");
    s.push_back(']');
  }
  s.push_back(']');
}

void viz_poles(std::string& s, const std::vector<Pole>& poles) {
  s.push_back('[');
  for (size_t i = 0; i < poles.size(); ++i) {
    if (i) s.push_back(',');
    s.push_back('[');
    viz_num(s, poles[i].c.x, "%.3f");
    s.push_back(',');
    viz_num(s, poles[i].c.y, "%.3f");
    s.push_back(',');
    viz_num(s, poles[i].r, "%.3f");
    s.push_back(']');
  }
  s.push_back(']');
}

void viz_items(std::string& s, const Instance& inst, const std::vector<Item>& items) {
  s.push_back('[');
  for (size_t i = 0; i < items.size(); ++i) {
    if (i) s.push_back(',');
    const Item& it = items[i];
    const PieceType& pt = inst.types[it.type];
    const double tilt = pt.circle ? 0.0 : axis_deviation(it.pose.th + pt.theta0) * 180.0 / kPi;
    s.push_back('[');
    s += std::to_string(it.type);
    s.push_back(',');
    viz_num(s, it.pose.x, "%.3f");
    s.push_back(',');
    viz_num(s, it.pose.y, "%.3f");
    s.push_back(',');
    viz_num(s, it.pose.th, "%.6f");
    s.push_back(',');
    viz_num(s, tilt, "%.2f");
    s.push_back(']');
  }
  s.push_back(']');
}

void viz_tiles(std::string& s, const Instance& inst, const std::vector<Tile>& tiles) {
  s.push_back('[');
  for (size_t i = 0; i < tiles.size(); ++i) {
    if (i) s.push_back(',');
    const Tile& t = tiles[i];
    const double dens = t.len > 0 ? t.k * inst.set_area / (inst.W * t.len) : 0.0;
    s += "{\"k\":" + std::to_string(t.k) + ",\"len\":";
    viz_num(s, t.len, "%.2f");
    s += ",\"periodic\":";
    s += t.periodic ? "true" : "false";
    s += ",\"paired\":";
    s += t.paired ? "true" : "false";
    s += ",\"density\":";
    viz_num(s, dens, "%.4f");
    s += ",\"items\":";
    viz_items(s, inst, t.items);
    s.push_back('}');
  }
  s.push_back(']');
}

void write_viz_dump(const std::string& path, const Instance& inst, const Args& a, const VizCapture& v,
                    const std::vector<Placement>& final_pl, int n_final, int n_ub_area, int n_ub_kerf, int n_ub,
                    double used_len, double max_tilt_deg, double elapsed_s) {
  std::string s;
  s.reserve(1 << 18);
  s += "{\"meta\":{\"L\":";
  viz_num(s, inst.L, "%.2f");
  s += ",\"W\":";
  viz_num(s, inst.W, "%.2f");
  s += ",\"set_area\":";
  viz_num(s, inst.set_area, "%.2f");
  s += ",\"set_kerf_area\":";
  viz_num(s, inst.set_kerf_area, "%.2f");
  s += ",\"pieces_per_set\":" + std::to_string(inst.pieces_per_set);
  s += ",\"n_ub_area\":" + std::to_string(n_ub_area) + ",\"n_ub_kerf\":" + std::to_string(n_ub_kerf);
  s += ",\"n_ub\":" + std::to_string(n_ub) + ",\"n_assembled\":" + std::to_string(v.assembled_n);
  s += ",\"n_final\":" + std::to_string(n_final) + ",\"periodic_copies\":" + std::to_string(v.periodic_copies);
  s += ",\"config\":";
  viz_escape(s, v.config_name_s);
  s += ",\"config_gain\":";
  viz_num(s, v.config_gain, "%.5f");
  s += ",\"ml\":" + std::string(a.ml ? "true" : "false");
  s += ",\"pairs\":" + std::string(a.pairs ? "true" : "false");
  s += ",\"spoon\":" + std::string(a.spoon ? "true" : "false");
  s += ",\"periodic\":" + std::string(a.periodic ? "true" : "false");
  s += ",\"has_spoon\":" + std::string((v.has_pr && v.pr.has_spoon) ? "true" : "false");
  s += ",\"max_tilt_cap\":";
  viz_num(s, a.max_tilt, "%.2f");
  s += ",\"max_tilt_deg\":";
  viz_num(s, max_tilt_deg, "%.3f");
  s += ",\"used_length\":";
  viz_num(s, used_len, "%.2f");
  s += ",\"tile_end_s\":";
  viz_num(s, v.tile_end_s, "%.3f");
  s += ",\"time_s\":";
  viz_num(s, elapsed_s, "%.3f");
  s += ",\"ks\":[";
  for (size_t i = 0; i < v.ks.size(); ++i) {
    if (i) s.push_back(',');
    s += std::to_string(v.ks[i]);
  }
  s += "]},\"types\":[";
  for (size_t i = 0; i < inst.types.size(); ++i) {
    if (i) s.push_back(',');
    const PieceType& t = inst.types[i];
    Poly orig_local;
    if (!t.circle) {
      const double c = std::cos(t.theta0), sn = std::sin(t.theta0);
      orig_local.resize(t.orig.size());
      for (size_t k = 0; k < t.orig.size(); ++k) orig_local[k] = rotate(t.orig[k] - t.centroid, c, sn);
    }
    const double s_area = t.circle ? t.area : std::fabs(signed_area(t.search));
    s += "{\"idx\":" + std::to_string(i) + ",\"id\":";
    viz_escape(s, t.id);
    s += ",\"qty\":" + std::to_string(t.qty) + ",\"circle\":" + std::string(t.circle ? "true" : "false");
    s += ",\"radius\":";
    viz_num(s, t.radius, "%.3f");
    s += ",\"area\":";
    viz_num(s, t.area, "%.2f");
    s += ",\"kerf_area\":";
    viz_num(s, t.kerf_area, "%.2f");
    s += ",\"search_area\":";
    viz_num(s, s_area, "%.2f");
    s += ",\"perim\":";
    viz_num(s, t.perim, "%.2f");
    s += ",\"size\":";
    viz_num(s, t.size, "%.2f");
    s += ",\"theta0_deg\":";
    viz_num(s, t.theta0 * 180.0 / kPi, "%.2f");
    s += ",\"rot_w\":[";
    for (int r = 0; r < 4; ++r) {
      if (r) s.push_back(',');
      viz_num(s, t.rot_w[r], "%.3f");
    }
    s += "],\"orig_local\":";
    viz_poly(s, orig_local);
    s += ",\"search\":";
    viz_poly(s, t.search);
    s += ",\"poles\":";
    viz_poles(s, t.poles);
    s.push_back('}');
  }
  s += "],\"composites\":[";
  if (v.has_pr) {
    for (size_t c = 0; c < v.pr.parts.size(); ++c) {
      if (c) s.push_back(',');
      const PieceType& ct = v.pr.inst.types[v.pr.n_orig + c];
      const Box cb = bounds(ct.search);
      const double cb_area = std::max(1e-9, (cb.x1 - cb.x0) * (cb.y1 - cb.y0));
      double sum_part_area = 0.0, sum_single_box = 0.0;
      for (const Part& p : v.pr.parts[c]) {
        const PieceType& pt = inst.types[p.type];
        sum_part_area += pt.area;
        if (pt.circle) {
          sum_single_box += 4.0 * pt.radius * pt.radius;
        } else {
          const Box pb = bounds(pt.search);
          sum_single_box += (pb.x1 - pb.x0) * (pb.y1 - pb.y0);
        }
      }
      const double before_fill = sum_single_box > 0 ? sum_part_area / sum_single_box : 0.0;
      const double after_fill = sum_part_area / cb_area;
      s += "{\"idx\":" + std::to_string(c) + ",\"n_parts\":" + std::to_string(v.pr.parts[c].size());
      s += ",\"is_spoon\":" + std::string((v.pr.has_spoon && v.pr.parts[c].size() > 2) ? "true" : "false");
      s += ",\"gain\":";
      viz_num(s, c < v.pr.gain.size() ? v.pr.gain[c] : 0.0, "%.4f");
      s += ",\"box_fill_before\":";
      viz_num(s, before_fill, "%.4f");
      s += ",\"box_fill_after\":";
      viz_num(s, after_fill, "%.4f");
      s += ",\"outline\":";
      viz_poly(s, ct.search);
      s += ",\"poles\":";
      viz_poles(s, ct.poles);
      s += ",\"parts\":[";
      for (size_t k = 0; k < v.pr.parts[c].size(); ++k) {
        if (k) s.push_back(',');
        const Part& p = v.pr.parts[c][k];
        const PieceType& pt = inst.types[p.type];
        const double tilt = pt.circle ? 0.0 : axis_deviation(p.rel.th + pt.theta0) * 180.0 / kPi;
        s.push_back('[');
        s += std::to_string(p.type);
        s.push_back(',');
        viz_num(s, p.rel.x, "%.3f");
        s.push_back(',');
        viz_num(s, p.rel.y, "%.3f");
        s.push_back(',');
        viz_num(s, p.rel.th, "%.6f");
        s.push_back(',');
        viz_num(s, tilt, "%.2f");
        s.push_back(']');
      }
      s += "]}";
    }
  }
  s += "],\"stage_a_tiles\":";
  viz_tiles(s, inst, v.stage_a);
  s += ",\"stage_b_tiles\":";
  viz_tiles(s, inst, v.stage_b);
  s += ",\"assembled\":";
  viz_items(s, inst, v.assembled);
  s += ",\"final\":[";
  for (size_t i = 0; i < final_pl.size(); ++i) {
    if (i) s.push_back(',');
    const Placement& pl = final_pl[i];
    const PieceType& pt = inst.types[pl.type];
    const double tilt = pt.circle ? 0.0 : axis_deviation(pl.pose.th + pt.theta0) * 180.0 / kPi;
    s.push_back('[');
    s += std::to_string(pl.set_id);
    s.push_back(',');
    s += std::to_string(pl.type);
    s.push_back(',');
    viz_num(s, pl.pose.x, "%.3f");
    s.push_back(',');
    viz_num(s, pl.pose.y, "%.3f");
    s.push_back(',');
    viz_num(s, pl.pose.th, "%.6f");
    s.push_back(',');
    viz_num(s, tilt, "%.2f");
    s.push_back(']');
  }
  s += "]}\n";
  std::ofstream out(path, std::ios::binary);
  if (out) out.write(s.data(), static_cast<std::streamsize>(s.size()));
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
    if (n > 0 && sh.offer(n, L.items) && log) std::fprintf(stderr, "[%6.2fs] n=%d (initial, worker %d)\n", seconds_since(t0), n, id);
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
  VizCapture viz;
  VizCapture* viz_ptr = a.viz_dump.empty() ? nullptr : &viz;
  try {
    inst = load_instance(a.in);
    PrepParams pp;
    pp.max_tilt_deg = a.max_tilt;
    preprocess(inst, pp);
    // Both models were trained on features of the default preprocessing; rot_w survives a re-run.
    if (a.ml) apply_rotation_prior(inst);
    if (a.ml || a.config >= 0) {
      double gain = 0;
      const int c = a.config >= 0 ? a.config : choose_config(inst, &gain);
      apply_config(c, pp, a.params);
      if (c != 0) preprocess(inst, pp);
      if (viz_ptr) {
        viz_ptr->config_name_s = config_name(c);
        viz_ptr->config_gain = gain;
      }
      if (!a.quiet) std::fprintf(stderr, "config %s (predicted gain %+.4f)\n", config_name(c), gain);
    }
    a.prep = pp;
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
  const int n_ub = std::min(n_ub_area, n_ub_kerf);

  std::vector<Item> best;
  if (n_ub > 0) {
    const double reserve = std::min(1.5 + 0.02 * a.time, 0.25 * a.time);
    const double search_budget = std::max(0.5, a.time - reserve);
    const Deadline dl{t0 + std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(search_budget))};
    int threads = a.threads > 0 ? a.threads : static_cast<int>(std::min(8u, std::max(1u, std::thread::hardware_concurrency())));
    Shared sh;
    if (a.tile_frac > 0 && n_ub >= 2) {
      // Leave at least min(2.5s, 25% of budget) for global fallback if tiling yields n=0 on short runs.
      const double tile_s = std::min(a.tile_frac * search_budget, search_budget - std::min(2.5, 0.25 * search_budget));
      const Deadline dl1{t0 + std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(std::max(0.1, tile_s)))};
      std::vector<Item> tiled;
      try {
        tiled = tile_phase(inst, a, n_ub, threads, dl1, t0, viz_ptr);
      } catch (const std::exception& e) {  // the global phase below still produces a layout
        std::fprintf(stderr, "tile phase stopped: %s\n", e.what());
      }
      const int nt = count_sets(inst, tiled);
      if (viz_ptr) viz_ptr->assembled_n = nt;
      if (nt > 0 && sh.offer(nt, tiled) && !a.quiet)
        std::fprintf(stderr, "[%6.2fs] n=%d (tiles)\n", seconds_since(t0), nt);
    }
    if (sh.best_n < n_ub && !dl.expired()) {
      std::vector<std::thread> pool;
      for (int k = 0; k < threads; ++k)
        pool.emplace_back(worker, std::cref(inst), a.params, a.seed * 1000003ULL + k, dl, n_ub, std::ref(sh), k,
                          !a.quiet, a.stats, t0);
      for (auto& th : pool) th.join();
    }
    best = sh.best;
  }

  int n = 0;
  std::vector<Placement> final_pl;
  try {
    final_pl = finalize(inst, best, &n);
    write_solution(a.out, inst, final_pl);
  } catch (const std::exception& e) {
    std::fprintf(stderr, "error: %s\n", e.what());
    n = 0;
    final_pl.clear();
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
  const double elapsed_s = seconds_since(t0);
  if (viz_ptr) {
    write_viz_dump(a.viz_dump, inst, a, *viz_ptr, final_pl, n, n_ub_area, n_ub_kerf, n_ub, used, max_tilt_deg,
                   elapsed_s);
  }
  if (!a.quiet)
    std::fprintf(stderr, "done: n=%d (upper bound %d), utilization=%.4f, used length %.1f (density %.4f), max_tilt=%.2fdeg, WA=%.2f, time=%.2fs\n",
                 n, n_ub, util, used, used > 0 ? n * inst.set_area / (inst.W * used) : 0.0, max_tilt_deg,
                 inst.L * inst.W - n * inst.set_area, elapsed_s);
  return 0;
}
