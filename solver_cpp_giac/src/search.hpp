// Constructive placement, overlap-minimisation (guided local search) and the strip-shrinking
// loop that turns a feasible n-set layout into an (n+1)-set layout.
#pragma once
#include <chrono>
#include <cmath>
#include <cstdint>
#include <limits>
#include <mutex>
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
  bool grain = false;          // MR2: fabric grain, every piece keeps its original orientation or turns 180 degrees only
  bool one_way = false;        // with grain: napped fabric, the 180 degree turn is forbidden too
  double tilt = 0.0;           // with grain: > 0 also allows the grain angles turned by exactly +-tilt (radians)
  bool compaction = true;      // left-bottom gravity pass after every successful separation
  int y_dir = 1;               // with grain: +1 pieces lean on y = 0, -1 on y = W (varied between workers)
  bool deep_compact = true;    // with grain: two gravity passes, straight-left bisection, tail pieces re-seated
  bool ruin_more = true;       // with grain: ruin-and-recreate for two-way fabric and inside persist too
  int pattern_variant = 0;     // pattern repeat: 0 prefers phase (0, 0), others draw their own phases
  int order_mode = 0;          // MR2 BLF placement order: 0 area, 1 height, 2 width, 3 perim/fill, 4+ noisy area
};

struct SearchStats {
  long long evals = 0, moves = 0, seps = 0, sep_ok = 0, attempts = 0, attempt_ok = 0;
};

int count_sets(const Instance& inst, const std::vector<Item>& items);

// Shortest feasible strip found so far by a group of Stage 2 workers. Holds copies only: no pointer or
// reference to a Layout ever crosses a thread.
class SharedStrip {
 public:
  void offer(const std::vector<Item>& items, double strip) {
    std::lock_guard<std::mutex> lk(m_);
    if (strip >= strip_) return;
    strip_ = strip;
    items_ = items;
  }
  // Copies the shared strip out when it is shorter than `limit`.
  bool take(double limit, std::vector<Item>& items, double& strip) {
    std::lock_guard<std::mutex> lk(m_);
    if (strip_ >= limit) return false;
    items = items_;
    strip = strip_;
    return true;
  }

 private:
  std::mutex m_;
  double strip_ = std::numeric_limits<double>::infinity();
  std::vector<Item> items_;
};

class Searcher {
 public:
  // Publishes every shorter strip to `s`; adopt: a stuck worker jumps to it when it is shorter by `margin`.
  void share(SharedStrip* s, bool adopt, double margin) {
    shared_ = s;
    adopt_ = adopt;
    adopt_margin_ = margin;
  }

  Searcher(const Instance& inst, const SearchParams& p, uint64_t seed, Deadline dl);

  // Packs n_sets sets left-to-right, then keeps the complete sets that fit in [0, L].
  void build_initial(Layout& L, int n_sets);
  // Adds one set and shrinks the strip back to L. On success L holds the new layout.
  bool try_next_set(Layout& L);
  // Strip packing of exactly n_sets sets until the deadline; L ends feasible with minimal strip.
  void minimize_strip(Layout& L, int n_sets);
  void minimize_pool(Layout& L, std::vector<int> pool);  // same for an explicit list of item types
  void continue_strip(Layout& L, double start_shrink = -1.0);  // keeps shrinking a feasible strip layout until the deadline
  bool shrink_to(Layout& T, double goal, double start_shrink = -1.0);
  bool separate(Layout& L);
  const SearchStats& stats() const { return st_; }

 private:
  struct GrainPose {
    double th = 0;
    Placed base;
    double w = 0, h = 0;
    bool fits_w = false;
    Vec origin_off;  // image of the input origin (0, 0) relative to the pose: (tx, ty) = (x, y) - origin_off
  };

  SharedStrip* shared_ = nullptr;
  bool adopt_ = false;
  double adopt_margin_ = 0;
  SearchStats st_;
  const Instance& inst_;
  SearchParams P_;
  Rng rng_;
  Deadline dl_;
  int y_dir_;                 // side the pieces currently lean on (P_.y_dir, alternated by compact)
  std::vector<double> fill_;  // grain: area / bounding-box area per type
  bool deep_ = false;         // P_.deep_compact / P_.ruin_more in effect for the current pieces (choose_effort)
  bool ruin_ = false;
  Placed tmp_, best_g_, cand_;
  std::vector<std::vector<GrainPose>> grain_cache_;
  bool pat_ = false;        // the fabric pattern constrains the pieces with a match_group
  double half_tol_ = 0;     // allowed distance to the phase of the group (any two pieces: twice that)
  std::vector<Vec> phase_;  // per match group: phase of (tx, ty) modulo the pattern repeat

  bool own_angles(int type) const { return !inst_.types[type].allowed_angles.empty(); }
  bool can_rotate(const PieceType& t) const { return !t.circle && P_.free_rotation && t.allowed_angles.empty(); }
  double y_cost(double y0, double y1) const { return y_dir_ > 0 ? 0.01 * y0 : 0.01 * (inst_.W - y1); }
  bool locked(const PieceType& t) const { return pat_ && t.match_group >= 0; }
  static Vec origin_offset(const PieceType& t, double th) {
    const double phi = th + t.theta0;
    return rotate(t.centroid, std::cos(phi), std::sin(phi));
  }
  // Moves the shift (dx, dy) of a locked piece, now at pose p with box b, to the nearest one that is in
  // phase and keeps the piece in [0, x_hi] x [0, W]; dir +1 / -1: only shifts not below / above the given
  // one (after the container clamp). False, with (dx, dy) untouched, if there is none.
  bool snap_shift(const PieceType& t, const Vec& off, const Pose& p, const Box& b, double x_hi, double& dx,
                  double& dy, int dir_x = 0, int dir_y = 0) const;
  void choose_phases();
  void sync_phases(const Layout& L);  // takes over the phases of a layout made by another Searcher
  double choose_angle(const PieceType& t);
  int choose_grain_idx(int type);
  int find_grain_idx(int type, double th) const;
  int other_angle_idx(int type, int ai);
  int flip_180_idx(int type, int ai);
  int change_tilt_idx(int type, int ai);
  bool fit_container(const PieceType& t, const Layout& L, Pose& p, Placed& g);
  bool shift_container(const PieceType& t, const Placed& src, const Layout& L, double dx, double dy, Pose& p,
                       Placed& g);
  // self: item of L being re-seated (fewer samples, neighbours anywhere), -1 for a new item.
  void contact_candidates(const Layout& L, int type, double front, Pose& best, double& best_obj, int self = -1);
  void place_lbf(Layout& L, int type, double& front);
  void slide(Layout& L, int self, const PieceType& t, Pose& p, Placed& g, double& obj);
  void choose_effort(const std::vector<int>& types);  // sets deep_ and ruin_ for the pieces to be packed
  void compact(Layout& L, bool full = true);  // full = false: a single gravity pass
  double gravity_pass(Layout& L);  // slides every item once; returns the total distance moved
  void reseat_tail(Layout& L);
  void disrupt(Layout& T);
  bool swap_large(Layout& T);
  bool ruin_recreate(Layout& T);
  bool persist(Layout& T);
  void move_item(Layout& L, int i);
  void refine(Layout& L, int i, Pose& p, Placed& g, double& cost);
  bool squeeze(Layout& L, double new_strip);  // false (L unchanged) if a locked piece has no place left
};
