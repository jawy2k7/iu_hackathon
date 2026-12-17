// Placed items, exact collision tests with the 1 mm kerf, overlap proxy, spatial grid and the
// incremental collision graph used by the local search.
#pragma once
#include <cstdint>
#include <limits>
#include <unordered_map>
#include <utility>
#include <vector>

#include "shape.hpp"

constexpr double kGap = 1.0 + 1e-4;  // kerf used during search (checker needs >= 1.0 - 1e-6)
constexpr size_t kFlatScanLimit = 256;

struct Pose {
  double th = 0, x = 0, y = 0;  // world = Rot(th) * local + (x, y)
};

struct Item {
  int type;
  Pose pose;
};

struct Placed {  // world-frame geometry of one item; new fields: update transform_shape, translated, world_original
  bool circle = false;
  bool poles_inside = false;
  double r = 0;
  Poly pts;
  std::vector<Pole> poles;
  Box box{};
};

inline int axis_index(double th) {
  const double q = th * (2.0 / kPi);
  const int k = static_cast<int>(q >= 0.0 ? (q + 0.5) : (q - 0.5));
  if (std::fabs(q - static_cast<double>(k)) < 1e-11) return ((k % 4) + 4) & 3;
  return -1;
}

void transform_axis(const PieceType& t, int k, double dx, double dy, Placed& out);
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
  double current_cost(int i) const;                            // exact weighted overlap of item i at current pose
  bool is_free(int i, const Placed& cand) const;               // i = -1 for an item not in the layout
  bool colliding(int i) const { return !coll_[i].empty(); }
  int coll_degree(int i) const { return static_cast<int>(coll_[i].size()); }
  const std::vector<std::pair<int, double>>& coll_neighbors(int i) const { return coll_[i]; }
  int n_pairs() const { return npairs_; }
  double total_overlap() const { return npairs_ ? total_ov_ : 0.0; }
  double max_x() const;
  double pair_weight(int i, int j) const { return weight(i, j); }

  void reset_weights();
  void update_weights(double ml, double mu, double decay);

 private:
  const Instance* inst_;
  Grid grid_;
  bool use_grid_ = false;
  std::vector<float> bx0_, by0_, bx1_, by1_;  // flat AABB arrays for fast L1-cache scan when N <= kFlatScanLimit
  std::vector<std::vector<std::pair<int, double>>> coll_;
  double total_ov_ = 0;
  int npairs_ = 0;
  std::vector<std::vector<std::pair<int, double>>> w_adj_;  // sparse GLS weights (> 1.0)
  mutable std::vector<double> row_w_;                       // L1-cache flat weights for active_row_
  mutable int active_row_ = -1;
  mutable std::vector<uint32_t> stamp_;
  mutable uint32_t cur_stamp_ = 0;
  mutable Placed img_;    // periodic image of a candidate
  double overhang_ = 0;   // how far items reach past x = strip (never underestimated; reset by rebuild)

  void invalidate_row_w() const;
  void prepare_row_w(int i) const;
  void set_box(int i, const Box& b);
  void enable_grid();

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
  double weight(int i, int j) const;
  void link(int i);
  void unlink(int i);
};
