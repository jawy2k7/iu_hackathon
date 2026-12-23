// Placed items, exact collision tests with the 1 mm kerf, overlap proxy, spatial grid and the
// incremental collision graph used by the local search.
#pragma once
#include <cstdint>
#include <limits>
#include <unordered_map>
#include <utility>
#include <vector>

#include "shape.hpp"

// Kerf used during search (checker needs >= 1.0 - 1e-6). A variable, not constexpr: `--gap G` sets it
// in parse_args(), before any instance is loaded or worker started; the defaults keep the old results.
inline double kGap = 1.0 + 1e-4;
// Gap of the final self-check on the original outlines, before the output is written. By default the
// checker's 1 mm plus rounding; `--gap G` sets it to G - 1e-7, so the written layout really keeps G.
inline double kVerifyGap = 1.0 + 1e-7;

struct Pose {
  double th = 0, x = 0, y = 0;  // world = Rot(th) * local + (x, y)
};

struct Item {
  int type;
  Pose pose;
};

void transform_shape(const PieceType& t, const Pose& p, Placed& out);
void translate(Placed& g, double dx, double dy);
void translated(const Placed& src, double dx, double dy, Placed& out);  // out = src moved by (dx, dy)
bool conflict(const Placed& a, const Placed& b, double g);  // true if distance < g
// Stops early (with a value above `limit`) once the sum exceeds limit: every term is positive.
double overlap_proxy(const Placed& a, const Placed& b, double g,
                     double limit = std::numeric_limits<double>::infinity());

class Grid {
 public:
  void init(double max_x, double max_y, double cell);
  void clear();
  void insert(int id, const Box& b);
  void erase(int id, const Box& b);
  template <class F>
  bool query(const Box& b, F&& f) const {  // f(id) returns true to stop; ids may repeat
    int i0, i1, j0, j1;
    range(b, i0, i1, j0, j1);
    for (int j = j0; j <= j1; ++j)
      for (int i = i0; i <= i1; ++i)
        for (int id : cells_[static_cast<size_t>(j) * nx_ + i])
          if (f(id)) return true;
    return false;
  }

 private:
  double cell_ = 1;
  int nx_ = 1, ny_ = 1;
  std::vector<std::vector<int>> cells_;
  void range(const Box& b, int& i0, int& i1, int& j0, int& j1) const;
};

class Layout {
 public:
  Layout(const Instance& inst, double strip);

  const Instance& inst() const { return *inst_; }
  double strip;  // container is [0, strip] x [0, W]; when periodic, strip is the period along x
  // Periodic along x: an item's left edge stays in [0, strip) and it also collides with every
  // other item shifted by +-strip, so copies of the layout laid every `strip` mm never overlap.
  bool periodic = false;
  std::vector<Item> items;
  std::vector<Placed> geo;

  void rebuild(const std::vector<Item>& its, double new_strip);
  int add(int type, const Pose& p, const Placed& g);
  void set_pose(int i, const Pose& p, const Placed& g);
  double eval(int i, const Placed& cand, double upper) const;  // weighted overlap with all others
  bool is_free(int i, const Placed& cand) const;               // i = -1 for an item not in the layout
  int hit_defect(const Placed& cand) const;  // first defect closer than the defect gap, -1 if none
  bool colliding(int i) const { return !coll_[i].empty() || !def_coll_[i].empty(); }
  int n_pairs() const { return npairs_; }  // colliding (item, item) and (item, defect) pairs
  double total_overlap() const { return npairs_ ? total_ov_ : 0.0; }
  double max_x() const;

  // Weights belong to the current item numbering: they are dropped when the number of items changes.
  void reset_weights();
  void update_weights(double ml, double mu, double decay);

 private:
  const Instance* inst_;
  Grid grid_;
  double defect_gap_;  // search distance to the defects
  std::vector<std::vector<std::pair<int, double>>> coll_;
  std::vector<std::vector<std::pair<int, double>>> def_coll_;  // per item: (defect, overlap)
  double total_ov_ = 0;
  int npairs_ = 0;
  // Weights that differ from 1. Item pairs use the n x n matrix wm_ (symmetric, allocated by the first
  // update) while n <= kFlatWeights; larger layouts, and (item, defect) pairs always, use the map w_.
  static constexpr size_t kFlatWeights = 512;  // 2 MB per layout at most
  size_t w_items_ = 0;                         // number of items the weights belong to
  std::vector<double> wm_;
  std::vector<std::pair<int, int>> heavy_;     // pairs (i < j) with an entry > 1 in wm_
  std::unordered_map<uint64_t, double> w_;
  mutable std::vector<uint32_t> stamp_;
  mutable uint32_t cur_stamp_ = 0;
  mutable Placed img_;    // periodic image of a candidate
  double overhang_ = 0;   // how far items reach past x = strip (never underestimated; reset by rebuild)

  // Calls f(c) and, when periodic, f on the images of c at -strip / +strip that can touch an item.
  // f must not call images() again (img_ is shared), and a Layout is used by one thread only.
  template <class F>
  bool images(const Placed& c, F&& f) const {
    if (f(c)) return true;
    if (!periodic) return false;
    if (c.box.x1 > strip - kGap) {
      translated(c, -strip, 0, img_);
      if (f(img_)) return true;
    }
    if (c.box.x0 < overhang_ + kGap) {
      translated(c, strip, 0, img_);
      if (f(img_)) return true;
    }
    return false;
  }

  uint32_t next_stamp() const;
  double weight(int i, int j) const {
    return wm_.empty() ? weight_map(i, j) : wm_[static_cast<size_t>(i) * w_items_ + static_cast<size_t>(j)];
  }
  double weight_map(int i, int j) const;
  double weight_def(int i, int d) const;
  void set_flat_weight(int i, int j, double v);
  void fit_weights();  // drops the weights if the number of items changed
  void link(int i);
  void unlink(int i);
};
