// Placed items, exact collision tests with the 1 mm kerf, overlap proxy, spatial grid and the
// incremental collision graph used by the local search.
#pragma once
#include <cstdint>
#include <unordered_map>
#include <utility>
#include <vector>

#include "shape.hpp"

constexpr double kGap = 1.0 + 1e-4;  // kerf used during search (checker needs >= 1.0 - 1e-6)

struct Pose {
  double th = 0, x = 0, y = 0;  // world = Rot(th) * local + (x, y)
};

struct Item {
  int type;
  Pose pose;
};

struct Placed {  // world-frame geometry of one item
  bool circle = false;
  double r = 0;
  Poly pts;
  std::vector<Pole> poles;
  Box box{};
};

void transform_shape(const PieceType& t, const Pose& p, Placed& out);
void translate(Placed& g, double dx, double dy);
bool conflict(const Placed& a, const Placed& b, double g);  // true if distance < g
double overlap_proxy(const Placed& a, const Placed& b, double g);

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
  double strip;  // container is [0, strip] x [0, W]
  std::vector<Item> items;
  std::vector<Placed> geo;

  void rebuild(const std::vector<Item>& its, double new_strip);
  int add(int type, const Pose& p, const Placed& g);
  void set_pose(int i, const Pose& p, const Placed& g);
  double eval(int i, const Placed& cand, double upper) const;  // weighted overlap with all others
  bool is_free(int i, const Placed& cand) const;               // i = -1 for an item not in the layout
  bool colliding(int i) const { return !coll_[i].empty(); }
  int n_pairs() const { return npairs_; }
  double total_overlap() const { return npairs_ ? total_ov_ : 0.0; }
  double max_x() const;

  void reset_weights() { w_.clear(); }
  void update_weights(double ml, double mu, double decay);

 private:
  const Instance* inst_;
  Grid grid_;
  std::vector<std::vector<std::pair<int, double>>> coll_;
  double total_ov_ = 0;
  int npairs_ = 0;
  std::unordered_map<uint64_t, double> w_;
  mutable std::vector<uint32_t> stamp_;
  mutable uint32_t cur_stamp_ = 0;

  uint32_t next_stamp() const;
  double weight(int i, int j) const;
  void link(int i);
  void unlink(int i);
};
