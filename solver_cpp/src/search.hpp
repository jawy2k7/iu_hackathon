// Constructive placement, overlap-minimisation (guided local search) and the strip-shrinking
// loop that turns a feasible n-set layout into an (n+1)-set layout.
#pragma once
#include <chrono>
#include <cstdint>
#include <vector>

#include "layout.hpp"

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
  size_t below(size_t n) { return static_cast<size_t>(next() % n); }
  double normal();

 private:
  uint64_t s_;
};

struct Deadline {
  std::chrono::steady_clock::time_point t;
  bool expired() const { return std::chrono::steady_clock::now() >= t; }
};

struct SearchParams {
  int lbf_samples = 120;
  int container_samples = 50;
  int focused_samples = 25;
  // pool_tries 20 + sep_no_improve 100 (was 0 + 40): +0.61 +- 0.14 pp block density, 40 holdout files x 2 seeds x 40 s
  int sep_no_improve = 100;  // iterations without improvement before a strike
  int sep_strikes = 3;
  double refine_min = 0.05;  // smallest coordinate-descent step (mm)
  double w_low = 1.2, w_high = 2.0, w_decay = 0.95;  // GLS weight update
  double shrink_init = 0.01;   // largest strip shrink step, fraction of the current strip
  double shrink_min = 0.001;   // smallest shrink step, fraction of the current strip
  int max_fails = 12;          // failed shrinks at minimum step before an attempt is abandoned
  int disrupt_every = 3;       // failures at minimum step between two disruptions
  int pool_tries = 20;         // >0: a failed separation at minimum step keeps working at that length (persist)
  bool free_rotation = false;  // true: continuous tilt too (axis-aligned packs denser on garment data)
  bool trace = false;          // print strip-shrinking progress to stderr
  bool compaction = true;      // left-bottom gravity pass after every successful separation
};

struct SearchStats {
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
  void continue_strip(Layout& L);  // keeps shrinking a feasible strip layout until the deadline
  bool shrink_to(Layout& T, double goal);
  bool separate(Layout& L);
  const SearchStats& stats() const { return st_; }

 private:
  SearchStats st_;
  const Instance& inst_;
  SearchParams P_;
  Rng rng_;
  Deadline dl_;
  Placed tmp_, best_g_, cand_;
  std::vector<char> fixed_;  // non-empty in tail-window mode: 1 = frozen obstacle, 0 = movable
  double win_x0_ = 0.0;      // left x bound for sampling/squeezing in tail-window mode

  bool is_fixed(int i) const { return i >= 0 && static_cast<size_t>(i) < fixed_.size() && fixed_[i] != 0; }

  double choose_angle(const PieceType& t);
  bool fit_container(const PieceType& t, const Layout& L, Pose& p, Placed& g);
  bool shift_container(const Placed& src, const Layout& L, double dx, double dy, Pose& p, Placed& g);
  void place_lbf(Layout& L, int type, double& front);
  void slide(Layout& L, int self, const PieceType& t, Pose& p, Placed& g, double& obj);
  void compact(Layout& L);
  void disrupt(Layout& T);
  bool swap_large(Layout& T);
  bool persist(Layout& T);
  void move_item(Layout& L, int i);
  void refine(Layout& L, int i, Pose& p, Placed& g, double& cost);
  void squeeze(Layout& L, double new_strip);
};
