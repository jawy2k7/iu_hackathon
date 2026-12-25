#include "layout.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace {

uint64_t pair_key(int i, int j) {
  if (i > j) std::swap(i, j);
  return (static_cast<uint64_t>(static_cast<uint32_t>(i)) << 32) | static_cast<uint32_t>(j);
}

// Weight key of (item, defect). Item indices never reach 2^31, so the top bit keeps it apart from pair_key.
uint64_t defect_key(int i, int d) {
  return (1ULL << 63) | (static_cast<uint64_t>(static_cast<uint32_t>(i)) << 32) | static_cast<uint32_t>(d);
}

struct NearEdge {
  double rx, ry, sx, sy;
  double cdx, cdy, inv_cd2;
  double x0, y0, x1, y1;
};

inline double pt_seg_d2_pre(double px, double py, double ax, double ay, double abx, double aby, double inv_ab2) {
  const double apx = px - ax, apy = py - ay;
  const double t = std::clamp((apx * abx + apy * aby) * inv_ab2, 0.0, 1.0);
  const double ex = apx - abx * t, ey = apy - aby * t;
  return ex * ex + ey * ey;
}

bool poly_poly(const Placed& a, const Placed& b, double g) {
  const double g2 = g * g;
  const Box qa = inflate(a.box, g), qb = inflate(b.box, g);
  const size_t na = a.pts.size(), nb = b.pts.size();
  // Precompute edges of b near a (endpoints, bbox, direction, inv_len2) to avoid
  // repeated gathers, divisions, and cross-TU calls in the O(na * n_near) inner loop.
  NearEdge stack_buf[512];
  std::vector<NearEdge> heap_buf;
  NearEdge* near_b = stack_buf;
  if (nb > 512) {
    heap_buf.resize(nb);
    near_b = heap_buf.data();
  }
  size_t n_near = 0;
  for (size_t j = 0; j < nb; ++j) {
    const Vec r = b.pts[j], s = b.pts[j + 1 == nb ? 0 : j + 1];
    const double x0 = std::min(r.x, s.x), x1 = std::max(r.x, s.x);
    if (x1 < qa.x0 || x0 > qa.x1) continue;
    const double y0 = std::min(r.y, s.y), y1 = std::max(r.y, s.y);
    if (y1 < qa.y0 || y0 > qa.y1) continue;
    const double cdx = s.x - r.x, cdy = s.y - r.y;
    const double cd2 = cdx * cdx + cdy * cdy;
    near_b[n_near++] = {r.x, r.y, s.x, s.y, cdx, cdy, cd2 > 0.0 ? 1.0 / cd2 : 0.0, x0, y0, x1, y1};
  }
  if (n_near > 0) {
    for (size_t i = 0; i < na; ++i) {
      const Vec p = a.pts[i], q = a.pts[i + 1 == na ? 0 : i + 1];
      const double ex0 = std::min(p.x, q.x), ex1 = std::max(p.x, q.x);
      if (ex1 < qb.x0 || ex0 > qb.x1) continue;
      const double ey0 = std::min(p.y, q.y), ey1 = std::max(p.y, q.y);
      if (ey1 < qb.y0 || ey0 > qb.y1) continue;
      const double eix0 = ex0 - g, eix1 = ex1 + g, eiy0 = ey0 - g, eiy1 = ey1 + g;
      const double abx = q.x - p.x, aby = q.y - p.y;
      const double ab2 = abx * abx + aby * aby;
      const double inv_ab2 = ab2 > 0.0 ? 1.0 / ab2 : 0.0;
      for (size_t k = 0; k < n_near; ++k) {
        const NearEdge& e = near_b[k];
        if (e.x1 < eix0 || e.x0 > eix1 || e.y1 < eiy0 || e.y0 > eiy1) continue;
        if (pt_seg_d2_pre(p.x, p.y, e.rx, e.ry, e.cdx, e.cdy, e.inv_cd2) < g2) return true;
        if (pt_seg_d2_pre(q.x, q.y, e.rx, e.ry, e.cdx, e.cdy, e.inv_cd2) < g2) return true;
        if (pt_seg_d2_pre(e.rx, e.ry, p.x, p.y, abx, aby, inv_ab2) < g2) return true;
        if (pt_seg_d2_pre(e.sx, e.sy, p.x, p.y, abx, aby, inv_ab2) < g2) return true;
        // All 4 endpoints are >= g away, so touching/collinear cases are already handled when g > 0;
        // only strict interior crossing remains (plus fallback when g == 0).
        const double o1 = abx * (e.ry - p.y) - aby * (e.rx - p.x);
        const double o2 = abx * (e.sy - p.y) - aby * (e.sx - p.x);
        if ((o1 > 0.0 && o2 < 0.0) || (o1 < 0.0 && o2 > 0.0)) {
          const double o3 = e.cdx * (p.y - e.ry) - e.cdy * (p.x - e.rx);
          const double o4 = e.cdx * (q.y - e.ry) - e.cdy * (q.x - e.rx);
          if ((o3 > 0.0 && o4 < 0.0) || (o3 < 0.0 && o4 > 0.0)) return true;
        }
        if (g2 == 0.0 && segs_intersect(p, q, {e.rx, e.ry}, {e.sx, e.sy})) return true;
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

}  // namespace

void transform_shape(const PieceType& t, const Pose& p, Placed& out) {
  const double c = std::cos(p.th), s = std::sin(p.th);
  const Vec off{p.x, p.y};
  out.circle = t.circle;
  out.poles_inside = t.poles_inside;
  out.r = t.radius;
  out.o = off;
  out.bound_r = 0.5 * t.size;  // size = 2 * (largest distance from the local origin to the outline)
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
  g.o = g.o + d;
  g.box = {g.box.x0 + dx, g.box.y0 + dy, g.box.x1 + dx, g.box.y1 + dy};
}

void translated(const Placed& src, double dx, double dy, Placed& out) {
  const Vec d{dx, dy};
  out.circle = src.circle;
  out.poles_inside = src.poles_inside;
  out.r = src.r;
  out.o = src.o + d;
  out.bound_r = src.bound_r;
  out.pts.resize(src.pts.size());
  for (size_t k = 0; k < src.pts.size(); ++k) out.pts[k] = src.pts[k] + d;
  out.poles.resize(src.poles.size());
  for (size_t k = 0; k < src.poles.size(); ++k) out.poles[k] = {src.poles[k].c + d, src.poles[k].r};
  out.box = {src.box.x0 + dx, src.box.y0 + dy, src.box.x1 + dx, src.box.y1 + dy};
}

namespace {
// Two poles closer than g imply the outlines are closer than g (poles lie inside the outlines).
// Only the largest poles are tried: they catch most deep overlaps at a fraction of the exact test.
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

bool conflict(const Placed& a, const Placed& b, double g) {
  if (!boxes_overlap(inflate(a.box, g), b.box)) return false;
  const double reach = a.bound_r + b.bound_r + g + 1e-6;  // 1e-6: rounding of the rotated vertices
  if (norm2(a.o - b.o) > reach * reach) return false;
  if (a.circle && b.circle) {
    const double r = a.r + b.r + g;
    return norm2(a.poles[0].c - b.poles[0].c) < r * r;
  }
  if (a.circle) return circle_poly(a, b, g);
  if (b.circle) return circle_poly(b, a, g);
  return poles_touch(a, b, g) || poly_poly(a, b, g);
}

// Smooth penetration measure between the pole covers (sparrow-style decay keeps it positive).
// Single precision relative to a's first pole, laid out so the inner loop vectorises.
double overlap_proxy(const Placed& a, const Placed& b, double g, double limit) {
  constexpr size_t kMax = kMaxPoles;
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
  float total = 0;
  for (size_t i = 0; i < na; ++i) {
    const float ax = static_cast<float>(a.poles[i].c.x - o.x), ay = static_cast<float>(a.poles[i].c.y - o.y);
    const float ar0 = static_cast<float>(a.poles[i].r);
    const float ar = ar0 + gf;
    float sum = 0;
    for (size_t j = 0; j < nb; ++j) {
      const float dx = ax - bx[j], dy = ay - by[j];
      const float pd = ar + br[j] - std::sqrt(dx * dx + dy * dy);
      const float m = std::min(ar0, br[j]);
      const float eps = std::max(0.5f, 0.05f * m);
      const float v = pd >= eps ? pd : eps * eps / (2 * eps - pd);
      sum += v * m;
    }
    total += sum;
    if (total > limit) break;  // largest poles first: the bound is usually crossed after a few rows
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

Layout::Layout(const Instance& inst, double strip_len)
    : strip(strip_len), inst_(&inst), defect_gap_(inst.search_defect_gap()) {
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

double Layout::weight_map(int i, int j) const {
  if (w_.empty()) return 1.0;
  auto it = w_.find(pair_key(i, j));
  return it == w_.end() ? 1.0 : it->second;
}

void Layout::set_flat_weight(int i, int j, double v) {
  const size_t a = static_cast<size_t>(i), b = static_cast<size_t>(j);
  wm_[a * w_items_ + b] = v;
  wm_[b * w_items_ + a] = v;
}

void Layout::fit_weights() {
  if (w_items_ == items.size()) return;
  w_items_ = items.size();
  wm_.clear();
  heavy_.clear();
  w_.clear();
}

void Layout::reset_weights() {
  for (const auto& p : heavy_) set_flat_weight(p.first, p.second, 1.0);
  heavy_.clear();
  w_.clear();
}

double Layout::weight_def(int i, int d) const {
  if (w_.empty()) return 1.0;
  auto it = w_.find(defect_key(i, d));
  return it == w_.end() ? 1.0 : it->second;
}

int Layout::hit_defect(const Placed& cand) const {
  const std::vector<Placed>& defs = inst_->defects;
  for (size_t d = 0; d < defs.size(); ++d)
    if (conflict(cand, defs[d], defect_gap_)) return static_cast<int>(d);
  return -1;
}

void Layout::link(int i) {
  for (size_t d = 0; d < inst_->defects.size(); ++d) {
    const Placed& def = inst_->defects[d];
    if (!conflict(geo[i], def, defect_gap_)) continue;
    const double o = overlap_proxy(geo[i], def, defect_gap_);
    def_coll_[i].push_back({static_cast<int>(d), o});
    total_ov_ += o;
    ++npairs_;
  }
  images(geo[i], [&](const Placed& a) {  // a pair touching through two images is recorded twice
    const uint32_t s = next_stamp();
    grid_.query(inflate(a.box, kGap), [&](int j) {
      if (j == i || stamp_[j] == s) return false;
      stamp_[j] = s;
      if (!conflict(a, geo[j], kGap)) return false;
      const double o = overlap_proxy(a, geo[j], kGap);
      coll_[i].push_back({j, o});
      coll_[j].push_back({i, o});
      total_ov_ += o;
      ++npairs_;
      return false;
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
  for (const auto& [d, o] : def_coll_[i]) {
    (void)d;
    total_ov_ -= o;
    --npairs_;
  }
  def_coll_[i].clear();
  if (npairs_ == 0) total_ov_ = 0;
}

void Layout::rebuild(const std::vector<Item>& its, double new_strip) {
  strip = new_strip;
  grid_.clear();
  items = its;
  fit_weights();
  geo.resize(items.size());
  coll_.assign(items.size(), {});
  def_coll_.assign(items.size(), {});
  stamp_.assign(items.size(), 0u);
  total_ov_ = 0;
  npairs_ = 0;
  overhang_ = 0;
  for (size_t i = 0; i < items.size(); ++i) transform_shape(inst_->types[items[i].type], items[i].pose, geo[i]);
  for (const Placed& g : geo) overhang_ = std::max(overhang_, g.box.x1 - strip);
  for (size_t i = 0; i < items.size(); ++i) {
    grid_.insert(static_cast<int>(i), geo[i].box);
    link(static_cast<int>(i));
  }
}

int Layout::add(int type, const Pose& p, const Placed& g) {
  const int i = static_cast<int>(items.size());
  items.push_back({type, p});
  fit_weights();
  geo.push_back(g);
  overhang_ = std::max(overhang_, g.box.x1 - strip);
  coll_.emplace_back();
  def_coll_.emplace_back();
  stamp_.push_back(0u);
  grid_.insert(i, g.box);
  link(i);
  return i;
}

void Layout::set_pose(int i, const Pose& p, const Placed& g) {
  unlink(i);
  grid_.erase(i, geo[i].box);
  items[i].pose = p;
  geo[i] = g;
  overhang_ = std::max(overhang_, g.box.x1 - strip);
  grid_.insert(i, g.box);
  link(i);
}

double Layout::eval(int i, const Placed& cand, double upper) const {
  double cost = 0;
  for (size_t d = 0; d < inst_->defects.size(); ++d) {
    const Placed& def = inst_->defects[d];
    if (!conflict(cand, def, defect_gap_)) continue;
    const double w = weight_def(i, static_cast<int>(d));
    cost += w * overlap_proxy(cand, def, defect_gap_, (upper - cost) / w);
    if (cost > upper) return cost;
  }
  images(cand, [&](const Placed& c) {
    const uint32_t s = next_stamp();
    auto visit = [&](int j) {
      if (j == i || stamp_[j] == s) return false;
      stamp_[j] = s;
      if (!conflict(c, geo[j], kGap)) return false;
      const double w = i >= 0 ? weight(i, j) : 1.0;
      cost += w * overlap_proxy(c, geo[j], kGap, (upper - cost) / w);
      return cost > upper;
    };
    // The items i collides with now are the likeliest to be hit again, and carry the largest weights:
    // trying them first crosses `upper` sooner. The set of terms summed does not change.
    if (i >= 0)  // i = -1: a candidate that is not in the layout has no collisions nor weights yet
      for (const auto& hit : coll_[i])
        if (visit(hit.first)) return true;
    return grid_.query(inflate(c.box, kGap), visit);
  });
  return cost;
}

bool Layout::is_free(int i, const Placed& cand) const {
  if (hit_defect(cand) >= 0) return false;
  return !images(cand, [&](const Placed& c) {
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
  fit_weights();
  const bool flat = w_items_ <= kFlatWeights;
  if (flat && wm_.empty()) wm_.assign(w_items_ * w_items_, 1.0);
  double maxo = 0;
  for (size_t i = 0; i < coll_.size(); ++i)
    for (const auto& [j, o] : coll_[i])
      if (static_cast<int>(i) < j) maxo = std::max(maxo, o);
  for (const auto& dc : def_coll_)
    for (const auto& hit : dc) maxo = std::max(maxo, hit.second);
  std::vector<std::pair<uint64_t, double>> hot;
  for (size_t i = 0; i < def_coll_.size(); ++i)
    for (const auto& [d, o] : def_coll_[i])
      hot.push_back({defect_key(static_cast<int>(i), d),
                     weight_def(static_cast<int>(i), d) * (ml + (mu - ml) * (maxo > 0 ? o / maxo : 1.0))});
  for (size_t i = 0; i < coll_.size(); ++i)
    for (const auto& [j, o] : coll_[i])
      if (static_cast<int>(i) < j)
        hot.push_back({pair_key(static_cast<int>(i), j),
                       weight(static_cast<int>(i), j) * (ml + (mu - ml) * (maxo > 0 ? o / maxo : 1.0))});
  for (auto it = w_.begin(); it != w_.end();) {
    it->second = std::max(1.0, it->second * decay);
    if (it->second <= 1.0) it = w_.erase(it);
    else ++it;
  }
  size_t kept = 0;
  for (size_t k = 0; k < heavy_.size(); ++k) {
    const std::pair<int, int> p = heavy_[k];
    const double v = std::max(1.0, weight(p.first, p.second) * decay);
    set_flat_weight(p.first, p.second, v);
    if (v > 1.0) heavy_[kept++] = p;
  }
  heavy_.resize(kept);
  for (const auto& [k, v] : hot) {
    const bool defect = (k >> 63) != 0;
    if (!flat || defect) {
      w_[k] = v;
      continue;
    }
    const int i = static_cast<int>(k >> 32), j = static_cast<int>(k & 0xffffffffu);
    if (weight(i, j) <= 1.0) heavy_.push_back({i, j});
    set_flat_weight(i, j, v);
  }
}
