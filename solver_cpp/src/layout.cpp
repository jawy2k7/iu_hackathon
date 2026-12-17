#include "layout.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace {

Box edge_box(Vec p, Vec q) {
  return {std::min(p.x, q.x), std::min(p.y, q.y), std::max(p.x, q.x), std::max(p.y, q.y)};
}

bool poly_poly(const Placed& a, const Placed& b, double g) {
  const double g2 = g * g;
  const Box qa = inflate(a.box, g);
  const size_t na = a.pts.size(), nb = b.pts.size();
  // Edges of b near a (only they can come within g of a), with their boxes computed once.
  // No thread_local buffer: MinGW static builds crash destroying it at thread exit.
  struct Near {
    Box box;
    size_t j;
  };
  Near stack_buf[512];
  std::vector<Near> heap_buf;
  Near* near_b = stack_buf;
  if (nb > 512) {
    heap_buf.resize(nb);
    near_b = heap_buf.data();
  }
  size_t n_near = 0;
  constexpr double inf = std::numeric_limits<double>::infinity();
  Box span{inf, inf, -inf, -inf};  // union of the near edges' boxes
  for (size_t j = 0; j < nb; ++j) {
    const Box e = edge_box(b.pts[j], b.pts[j + 1 == nb ? 0 : j + 1]);
    if (!boxes_overlap(e, qa)) continue;
    near_b[n_near++] = {e, j};
    span = {std::min(span.x0, e.x0), std::min(span.y0, e.y0), std::max(span.x1, e.x1), std::max(span.y1, e.y1)};
  }
  if (n_near > 0) {
    const Box qs = inflate(span, g);  // an edge of a within g of a near edge meets this box
    for (size_t i = 0; i < na; ++i) {
      const Vec p = a.pts[i], q = a.pts[i + 1 == na ? 0 : i + 1];
      const Box e = edge_box(p, q);
      if (!boxes_overlap(e, qs)) continue;
      const Box ei = inflate(e, g);
      for (size_t k = 0; k < n_near; ++k) {
        if (!boxes_overlap(near_b[k].box, ei)) continue;
        const size_t j = near_b[k].j;
        if (seg_seg_dist2(p, q, b.pts[j], b.pts[j + 1 == nb ? 0 : j + 1]) < g2) return true;
      }
    }
  }
  if (box_inside(a.box, b.box) && point_in_poly(a.pts[0], b.pts)) return true;
  if (box_inside(b.box, a.box) && point_in_poly(b.pts[0], a.pts)) return true;
  return false;
}

bool circle_poly(const Placed& c, const Placed& p, double g) {
  const Vec o = c.poles[0].c;
  if (point_in_poly(o, p.pts)) return true;
  const double rr = (c.r + g) * (c.r + g);
  for (size_t k = 0, n = p.pts.size(); k < n; ++k)
    if (point_seg_dist2(o, p.pts[k], p.pts[k + 1 == n ? 0 : k + 1]) < rr) return true;
  return false;
}

// Two poles closer than g imply the outlines are closer than g (poles lie inside the outlines).
// Only the largest 3x3 poles are tried: they catch deep overlaps in 9 ops without slowing down misses.
bool poles_touch(const Placed& a, const Placed& b, double g) {
  if (!a.poles_inside || !b.poles_inside) return false;
  const size_t na = std::min<size_t>(a.poles.size(), 3), nb = std::min<size_t>(b.poles.size(), 3);
  for (size_t i = 0; i < na; ++i) {
    for (size_t j = 0; j < nb; ++j) {
      const double r = a.poles[i].r + b.poles[j].r + g;
      if (norm2(a.poles[i].c - b.poles[j].c) < r * r) return true;
    }
  }
  return false;
}

}  // namespace

void transform_axis(const PieceType& t, int k, double dx, double dy, Placed& out) {
  const AxisPose& ap = t.axis[k];
  const Vec off{dx, dy};
  out.circle = t.circle;
  out.poles_inside = t.poles_inside;
  out.r = t.radius;
  const size_t np = ap.poles.size();
  out.poles.resize(np);
  for (size_t i = 0; i < np; ++i) out.poles[i] = {ap.poles[i].c + off, ap.poles[i].r};
  const size_t nv = ap.pts.size();
  out.pts.resize(nv);
  for (size_t i = 0; i < nv; ++i) out.pts[i] = ap.pts[i] + off;
  out.box = {ap.box.x0 + dx, ap.box.y0 + dy, ap.box.x1 + dx, ap.box.y1 + dy};
}

void transform_shape(const PieceType& t, const Pose& p, Placed& out) {
  const int ak = t.circle ? 0 : axis_index(p.th);
  if (ak >= 0 && !t.axis[ak].poles.empty()) {
    transform_axis(t, ak, p.x, p.y, out);
    return;
  }
  const double c = std::cos(p.th), s = std::sin(p.th);
  const Vec off{p.x, p.y};
  out.circle = t.circle;
  out.poles_inside = t.poles_inside;
  out.r = t.radius;
  out.poles.resize(t.poles.size());
  for (size_t k = 0; k < t.poles.size(); ++k) out.poles[k] = {rotate(t.poles[k].c, c, s) + off, t.poles[k].r};
  if (t.circle) {
    out.pts.clear();
    out.box = {p.x - t.radius, p.y - t.radius, p.x + t.radius, p.y + t.radius};
    return;
  }
  out.pts.resize(t.search.size());
  constexpr double inf = std::numeric_limits<double>::infinity();
  Box b{inf, inf, -inf, -inf};
  for (size_t k = 0; k < t.search.size(); ++k) {
    const Vec v = rotate(t.search[k], c, s) + off;
    out.pts[k] = v;
    b.x0 = std::min(b.x0, v.x);
    b.y0 = std::min(b.y0, v.y);
    b.x1 = std::max(b.x1, v.x);
    b.y1 = std::max(b.y1, v.y);
  }
  out.box = b;
}

void translate(Placed& g, double dx, double dy) {
  const Vec d{dx, dy};
  for (Vec& v : g.pts) v = v + d;
  for (Pole& p : g.poles) p.c = p.c + d;
  g.box = {g.box.x0 + dx, g.box.y0 + dy, g.box.x1 + dx, g.box.y1 + dy};
}

void translated(const Placed& src, double dx, double dy, Placed& out) {
  const Vec d{dx, dy};
  out.circle = src.circle;
  out.poles_inside = src.poles_inside;
  out.r = src.r;
  out.pts.resize(src.pts.size());
  for (size_t k = 0; k < src.pts.size(); ++k) out.pts[k] = src.pts[k] + d;
  out.poles.resize(src.poles.size());
  for (size_t k = 0; k < src.poles.size(); ++k) out.poles[k] = {src.poles[k].c + d, src.poles[k].r};
  out.box = {src.box.x0 + dx, src.box.y0 + dy, src.box.x1 + dx, src.box.y1 + dy};
}

bool conflict(const Placed& a, const Placed& b, double g) {
  if (!boxes_overlap(inflate(a.box, g), b.box)) return false;
  if (a.circle && b.circle) {
    const double r = a.r + b.r + g;
    return norm2(a.poles[0].c - b.poles[0].c) < r * r;
  }
  if (a.circle) return circle_poly(a, b, g);
  if (b.circle) return circle_poly(b, a, g);
  return poles_touch(a, b, g) || poly_poly(a, b, g);
}

// Smooth penetration measure between the pole covers (sparrow-style decay keeps it positive and
// differentiable everywhere). Single precision relative to a's first pole, branchless inner loop for SIMD.
double overlap_proxy(const Placed& a, const Placed& b, double g, double limit) {
  constexpr size_t kMax = 32;
  const size_t na = a.poles.size(), nb = b.poles.size();
  if (na == 0 || nb == 0) return 0.0;
  if (nb > kMax) {
    double total = 0;
    for (const Pole& pa : a.poles) {
      for (const Pole& pb : b.poles) {
        const double pd = pa.r + pb.r + g - norm(pa.c - pb.c);
        const double m = std::min(pa.r, pb.r);
        const double eps = std::max(0.5, 0.05 * m);
        total += m * (pd >= eps ? pd : eps * eps / (2 * eps - pd));
      }
      if (total > limit) return total;
    }
    return total;
  }
  const Vec o = a.poles[0].c;
  alignas(32) float bx[kMax], by[kMax], br[kMax];
  for (size_t j = 0; j < nb; ++j) {
    bx[j] = static_cast<float>(b.poles[j].c.x - o.x);
    by[j] = static_cast<float>(b.poles[j].c.y - o.y);
    br[j] = static_cast<float>(b.poles[j].r);
  }
  const float gf = static_cast<float>(g);
  const float flimit = static_cast<float>(std::min(limit, 1e30));
  float total = 0;
  for (size_t i = 0; i < na; ++i) {
    const float ax = static_cast<float>(a.poles[i].c.x - o.x);
    const float ay = static_cast<float>(a.poles[i].c.y - o.y);
    const float ar0 = static_cast<float>(a.poles[i].r);
    const float ar = ar0 + gf;
    float sum = 0;
    for (size_t j = 0; j < nb; ++j) {
      const float dx = ax - bx[j], dy = ay - by[j];
      const float pd = ar + br[j] - std::sqrt(dx * dx + dy * dy);
      const float m = std::min(ar0, br[j]);
      const float eps = std::max(0.5f, 0.05f * m);
      const float v = pd >= eps ? pd : eps * eps / (2.0f * eps - pd);
      sum += v * m;
    }
    total += sum;
    if (total > flimit) break;  // largest poles first: the bound is usually crossed after a few rows
  }
  return total;
}

void Grid::init(double max_x, double max_y, double cell) {
  cell_ = cell;
  nx_ = std::max(1, static_cast<int>(std::ceil(max_x / cell)));
  ny_ = std::max(1, static_cast<int>(std::ceil(max_y / cell)));
  cells_.assign(static_cast<size_t>(nx_) * ny_, {});
}

void Grid::clear() {
  for (auto& c : cells_) c.clear();
}

void Grid::range(const Box& b, int& i0, int& i1, int& j0, int& j1) const {
  auto cl = [](double v, int hi) { return std::clamp(static_cast<int>(std::floor(v)), 0, hi); };
  i0 = cl(b.x0 / cell_, nx_ - 1);
  i1 = cl(b.x1 / cell_, nx_ - 1);
  j0 = cl(b.y0 / cell_, ny_ - 1);
  j1 = cl(b.y1 / cell_, ny_ - 1);
}

void Grid::insert(int id, const Box& b) {
  int i0, i1, j0, j1;
  range(b, i0, i1, j0, j1);
  for (int j = j0; j <= j1; ++j)
    for (int i = i0; i <= i1; ++i) cells_[static_cast<size_t>(j) * nx_ + i].push_back(id);
}

void Grid::erase(int id, const Box& b) {
  int i0, i1, j0, j1;
  range(b, i0, i1, j0, j1);
  for (int j = j0; j <= j1; ++j) {
    for (int i = i0; i <= i1; ++i) {
      auto& c = cells_[static_cast<size_t>(j) * nx_ + i];
      auto it = std::find(c.begin(), c.end(), id);
      if (it != c.end()) {
        *it = c.back();
        c.pop_back();
      }
    }
  }
}

Layout::Layout(const Instance& inst, double strip_len) : strip(strip_len), inst_(&inst) {
  double sum = 0;
  int cnt = 0;
  for (const PieceType& t : inst.types) {
    sum += t.qty * t.size;
    cnt += t.qty;
  }
  const double cell = std::clamp(cnt ? sum / cnt : 100.0, 5.0, 500.0);
  grid_.init(2.0 * inst.L, inst.W, cell);
}

uint32_t Layout::next_stamp() const {
  if (++cur_stamp_ == 0) {
    std::fill(stamp_.begin(), stamp_.end(), 0u);
    cur_stamp_ = 1;
  }
  return cur_stamp_;
}

void Layout::set_box(int i, const Box& b) {
  bx0_[i] = static_cast<float>(b.x0);
  by0_[i] = static_cast<float>(b.y0);
  bx1_[i] = static_cast<float>(b.x1);
  by1_[i] = static_cast<float>(b.y1);
}

void Layout::enable_grid() {
  use_grid_ = true;
  grid_.clear();
  for (size_t k = 0; k < geo.size(); ++k) grid_.insert(static_cast<int>(k), geo[k].box);
}

void Layout::invalidate_row_w() const {
  if (active_row_ >= 0 && static_cast<size_t>(active_row_) < w_adj_.size()) {
    for (const auto& [j, _] : w_adj_[active_row_])
      if (static_cast<size_t>(j) < row_w_.size()) row_w_[j] = 1.0;
  }
  active_row_ = -1;
}

void Layout::prepare_row_w(int i) const {
  if (i == active_row_) return;
  invalidate_row_w();
  if (row_w_.size() < items.size()) row_w_.resize(items.size(), 1.0);
  if (i >= 0 && static_cast<size_t>(i) < w_adj_.size()) {
    for (const auto& [j, w] : w_adj_[i])
      if (static_cast<size_t>(j) < row_w_.size()) row_w_[j] = w;
    active_row_ = i;
  }
}

void Layout::reset_weights() {
  invalidate_row_w();
  for (auto& adj : w_adj_) adj.clear();
}

double Layout::weight(int i, int j) const {
  if (i < 0 || static_cast<size_t>(i) >= w_adj_.size()) return 1.0;
  if (i == active_row_ && static_cast<size_t>(j) < row_w_.size()) return row_w_[j];
  for (const auto& [k, w] : w_adj_[i])
    if (k == j) return w;
  return 1.0;
}

void Layout::link(int i) {
  const int n = static_cast<int>(items.size());
  images(geo[i], [&](const Placed& a) {  // a pair touching through two images is recorded twice
    auto visit = [&](int j) {
      if (!conflict(a, geo[j], kGap)) return false;
      const double o = overlap_proxy(a, geo[j], kGap);
      coll_[i].push_back({j, o});
      coll_[j].push_back({i, o});
      total_ov_ += o;
      ++npairs_;
      return false;
    };
    if (!use_grid_) {
      const float cx0 = static_cast<float>(a.box.x0 - kGap) - 1e-3f;
      const float cy0 = static_cast<float>(a.box.y0 - kGap) - 1e-3f;
      const float cx1 = static_cast<float>(a.box.x1 + kGap) + 1e-3f;
      const float cy1 = static_cast<float>(a.box.y1 + kGap) + 1e-3f;
      for (int j = 0; j < n; ++j) {
        if (j == i || bx1_[j] < cx0 || bx0_[j] > cx1 || by1_[j] < cy0 || by0_[j] > cy1) continue;
        visit(j);
      }
      return false;
    }
    const uint32_t s = next_stamp();
    grid_.query(inflate(a.box, kGap), [&](int j) {
      if (j == i || stamp_[j] == s) return false;
      stamp_[j] = s;
      return visit(j);
    });
    return false;
  });
}

void Layout::unlink(int i) {
  for (const auto& [j, o] : coll_[i]) {
    auto& cj = coll_[j];
    for (size_t k = 0; k < cj.size(); ++k) {
      if (cj[k].first == i) {
        cj[k] = cj.back();
        cj.pop_back();
        break;
      }
    }
    total_ov_ -= o;
    --npairs_;
  }
  coll_[i].clear();
  if (npairs_ == 0) total_ov_ = 0;
}

void Layout::rebuild(const std::vector<Item>& its, double new_strip) {
  invalidate_row_w();
  strip = new_strip;
  const size_t n = its.size();
  if (w_adj_.size() != n) w_adj_.assign(n, {});
  if (row_w_.size() < n) row_w_.resize(n, 1.0);
  items = its;
  geo.resize(n);
  bx0_.resize(n);
  by0_.resize(n);
  bx1_.resize(n);
  by1_.resize(n);
  coll_.assign(n, {});
  stamp_.assign(n, 0u);
  total_ov_ = 0;
  npairs_ = 0;
  overhang_ = 0;
  for (size_t i = 0; i < n; ++i) {
    transform_shape(inst_->types[items[i].type], items[i].pose, geo[i]);
    set_box(static_cast<int>(i), geo[i].box);
    overhang_ = std::max(overhang_, geo[i].box.x1 - strip);
  }
  use_grid_ = n > kFlatScanLimit;
  if (!periodic && !use_grid_) {
    for (int i = 0; i < static_cast<int>(n); ++i) {
      const Placed& a = geo[i];
      const float cx0 = static_cast<float>(a.box.x0 - kGap) - 1e-3f;
      const float cy0 = static_cast<float>(a.box.y0 - kGap) - 1e-3f;
      const float cx1 = static_cast<float>(a.box.x1 + kGap) + 1e-3f;
      const float cy1 = static_cast<float>(a.box.y1 + kGap) + 1e-3f;
      for (int j = 0; j < i; ++j) {
        if (bx1_[j] < cx0 || bx0_[j] > cx1 || by1_[j] < cy0 || by0_[j] > cy1) continue;
        if (!conflict(a, geo[j], kGap)) continue;
        const double o = overlap_proxy(a, geo[j], kGap);
        coll_[i].push_back({j, o});
        coll_[j].push_back({i, o});
        total_ov_ += o;
        ++npairs_;
      }
    }
  } else if (!use_grid_) {
    for (int i = 0; i < static_cast<int>(n); ++i) {
      images(geo[i], [&](const Placed& a) {
        const float cx0 = static_cast<float>(a.box.x0 - kGap) - 1e-3f;
        const float cy0 = static_cast<float>(a.box.y0 - kGap) - 1e-3f;
        const float cx1 = static_cast<float>(a.box.x1 + kGap) + 1e-3f;
        const float cy1 = static_cast<float>(a.box.y1 + kGap) + 1e-3f;
        for (int j = 0; j < i; ++j) {
          if (bx1_[j] < cx0 || bx0_[j] > cx1 || by1_[j] < cy0 || by0_[j] > cy1) continue;
          if (!conflict(a, geo[j], kGap)) continue;
          const double o = overlap_proxy(a, geo[j], kGap);
          coll_[i].push_back({j, o});
          coll_[j].push_back({i, o});
          total_ov_ += o;
          ++npairs_;
        }
        return false;
      });
    }
  } else {
    grid_.clear();
    for (size_t i = 0; i < n; ++i) {
      grid_.insert(static_cast<int>(i), geo[i].box);
      link(static_cast<int>(i));
    }
  }
}

int Layout::add(int type, const Pose& p, const Placed& g) {
  const int i = static_cast<int>(items.size());
  items.push_back({type, p});
  geo.push_back(g);
  bx0_.push_back(static_cast<float>(g.box.x0));
  by0_.push_back(static_cast<float>(g.box.y0));
  bx1_.push_back(static_cast<float>(g.box.x1));
  by1_.push_back(static_cast<float>(g.box.y1));
  overhang_ = std::max(overhang_, g.box.x1 - strip);
  coll_.emplace_back();
  w_adj_.emplace_back();
  row_w_.push_back(1.0);
  stamp_.push_back(0u);
  if (!use_grid_ && items.size() > kFlatScanLimit) enable_grid();
  else if (use_grid_) grid_.insert(i, g.box);
  link(i);
  return i;
}

void Layout::set_pose(int i, const Pose& p, const Placed& g) {
  unlink(i);
  if (use_grid_) grid_.erase(i, geo[i].box);
  items[i].pose = p;
  geo[i] = g;
  set_box(i, g.box);
  overhang_ = std::max(overhang_, g.box.x1 - strip);
  if (use_grid_) grid_.insert(i, g.box);
  link(i);
}

double Layout::current_cost(int i) const {
  if (coll_[i].empty()) return 0.0;
  prepare_row_w(i);
  double cost = 0.0;
  for (const auto& [j, o] : coll_[i]) cost += ((i == active_row_) ? row_w_[j] : 1.0) * o;
  return cost;
}

double Layout::eval(int i, const Placed& cand, double upper) const {
  prepare_row_w(i);
  const int n = static_cast<int>(items.size());
  double cost = 0;
  images(cand, [&](const Placed& c) {
    if (!use_grid_) {
      const float cx0 = static_cast<float>(c.box.x0 - kGap) - 1e-3f;
      const float cy0 = static_cast<float>(c.box.y0 - kGap) - 1e-3f;
      const float cx1 = static_cast<float>(c.box.x1 + kGap) + 1e-3f;
      const float cy1 = static_cast<float>(c.box.y1 + kGap) + 1e-3f;
      for (int j = 0; j < n; ++j) {
        if (j == i || bx1_[j] < cx0 || bx0_[j] > cx1 || by1_[j] < cy0 || by0_[j] > cy1) continue;
        if (!conflict(c, geo[j], kGap)) continue;
        const double w = (i == active_row_) ? row_w_[j] : 1.0;
        cost += w * overlap_proxy(c, geo[j], kGap, (upper - cost) / w);
        if (cost > upper) return true;
      }
      return false;
    }
    const uint32_t s = next_stamp();
    return grid_.query(inflate(c.box, kGap), [&](int j) {
      if (j == i || stamp_[j] == s) return false;
      stamp_[j] = s;
      if (!conflict(c, geo[j], kGap)) return false;
      const double w = (i == active_row_) ? row_w_[j] : 1.0;
      cost += w * overlap_proxy(c, geo[j], kGap, (upper - cost) / w);
      return cost > upper;
    });
  });
  return cost;
}

bool Layout::is_free(int i, const Placed& cand) const {
  const int n = static_cast<int>(items.size());
  return !images(cand, [&](const Placed& c) {
    if (!use_grid_) {
      const float cx0 = static_cast<float>(c.box.x0 - kGap) - 1e-3f;
      const float cy0 = static_cast<float>(c.box.y0 - kGap) - 1e-3f;
      const float cx1 = static_cast<float>(c.box.x1 + kGap) + 1e-3f;
      const float cy1 = static_cast<float>(c.box.y1 + kGap) + 1e-3f;
      for (int j = 0; j < n; ++j) {
        if (j == i || bx1_[j] < cx0 || bx0_[j] > cx1 || by1_[j] < cy0 || by0_[j] > cy1) continue;
        if (conflict(c, geo[j], kGap)) return true;
      }
      return false;
    }
    const uint32_t s = next_stamp();
    return grid_.query(inflate(c.box, kGap), [&](int j) {
      if (j == i || stamp_[j] == s) return false;
      stamp_[j] = s;
      return conflict(c, geo[j], kGap);
    });
  });
}

double Layout::max_x() const {
  double m = 0;
  for (const Placed& g : geo) m = std::max(m, g.box.x1);
  return m;
}

void Layout::update_weights(double ml, double mu, double decay) {
  invalidate_row_w();
  double maxo = 0;
  for (size_t i = 0; i < coll_.size(); ++i)
    for (const auto& [j, o] : coll_[i])
      if (static_cast<int>(i) < j) maxo = std::max(maxo, o);
  struct Hot {
    int i, j;
    double w;
  };
  std::vector<Hot> hot;
  for (size_t i = 0; i < coll_.size(); ++i)
    for (const auto& [j, o] : coll_[i])
      if (static_cast<int>(i) < j)
        hot.push_back({static_cast<int>(i), j,
                       weight(static_cast<int>(i), j) * (ml + (mu - ml) * (maxo > 0 ? o / maxo : 1.0))});
  for (auto& adj : w_adj_) {
    for (size_t k = 0; k < adj.size();) {
      adj[k].second *= decay;
      if (adj[k].second <= 1.0) {
        adj[k] = adj.back();
        adj.pop_back();
      } else {
        ++k;
      }
    }
  }
  auto set_one = [&](int a, int b, double v) {
    for (auto& [k, w] : w_adj_[a])
      if (k == b) {
        w = v;
        return;
      }
    w_adj_[a].push_back({b, v});
  };
  for (const Hot& h : hot) {
    set_one(h.i, h.j, h.w);
    set_one(h.j, h.i, h.w);
  }
}
