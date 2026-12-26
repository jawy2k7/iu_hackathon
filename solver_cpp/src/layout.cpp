#include "layout.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>

#include "simd.hpp"

namespace {

Box edge_box(Vec p, Vec q) {
  return {std::min(p.x, q.x), std::min(p.y, q.y), std::max(p.x, q.x), std::max(p.y, q.y)};
}

bool poly_poly(const Placed& a, const Placed& b, double g) {
  const double g2 = g * g;
  const Poly& a_pts = a.tmpl ? a.tmpl->pts : a.pts;
  const Poly& b_pts = b.tmpl ? b.tmpl->pts : b.pts;
  const std::vector<Box>& a_eb = a.tmpl ? a.tmpl->edge_boxes : a.edge_boxes;
  const std::vector<Box>& b_eb = b.tmpl ? b.tmpl->edge_boxes : b.edge_boxes;
  const size_t na = a_pts.size(), nb = b_pts.size();
  const bool has_eb_a = a_eb.size() == na;
  const bool has_eb_b = b_eb.size() == nb;
  // Express geometry in b's local frame so b's cached vertices and edge_boxes require zero translation.
  const double dox = a.ox - b.ox, doy = a.oy - b.oy;
  const Box qa_b{a.box.x0 - g - b.ox, a.box.y0 - g - b.oy, a.box.x1 + g - b.ox, a.box.y1 + g - b.oy};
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
  Box span_b{inf, inf, -inf, -inf};  // union of near edges' boxes in b's local frame
  for (size_t j = 0; j < nb; ++j) {
    const Box e = has_eb_b ? b_eb[j] : edge_box(b_pts[j], b_pts[j + 1 == nb ? 0 : j + 1]);
    if (!boxes_overlap(e, qa_b)) continue;
    near_b[n_near++] = {e, j};
    span_b = {std::min(span_b.x0, e.x0), std::min(span_b.y0, e.y0), std::max(span_b.x1, e.x1), std::max(span_b.y1, e.y1)};
  }
  if (n_near > 0) {
    // Shift inflated span_b into a's local frame once so non-matching edges of a need zero additions.
    const Box qs_a{span_b.x0 - g - dox, span_b.y0 - g - doy, span_b.x1 + g - dox, span_b.y1 + g - doy};
    for (size_t i = 0; i < na; ++i) {
      const Box e = has_eb_a ? a_eb[i] : edge_box(a_pts[i], a_pts[i + 1 == na ? 0 : i + 1]);
      if (!boxes_overlap(e, qs_a)) continue;
      const Vec p{a_pts[i].x + dox, a_pts[i].y + doy};
      const Vec& q0 = a_pts[i + 1 == na ? 0 : i + 1];
      const Vec q{q0.x + dox, q0.y + doy};
      const Box ei_b{e.x0 + dox - g, e.y0 + doy - g, e.x1 + dox + g, e.y1 + doy + g};
      for (size_t k = 0; k < n_near; ++k) {
        if (!boxes_overlap(near_b[k].box, ei_b)) continue;
        const size_t j = near_b[k].j;
        if (seg_seg_dist2_lt(p, q, b_pts[j], b_pts[j + 1 == nb ? 0 : j + 1], g2)) return true;
      }
    }
  }
  if (box_inside(a.box, b.box) && point_in_poly({a_pts[0].x + dox, a_pts[0].y + doy}, b_pts)) return true;
  if (box_inside(b.box, a.box) && point_in_poly({b_pts[0].x - dox, b_pts[0].y - doy}, a_pts)) return true;
  return false;
}

bool circle_poly(const Placed& c, const Placed& p, double g) {
  const auto& cp = c.tmpl ? c.tmpl->poles : c.poles;
  const Poly& p_pts = p.tmpl ? p.tmpl->pts : p.pts;
  const Vec o{cp[0].c.x + c.ox - p.ox, cp[0].c.y + c.oy - p.oy};
  if (point_in_poly(o, p_pts)) return true;
  const double rr = (c.r + g) * (c.r + g);
  for (size_t k = 0, n = p_pts.size(); k < n; ++k)
    if (point_seg_dist2(o, p_pts[k], p_pts[k + 1 == n ? 0 : k + 1]) < rr) return true;
  return false;
}

}  // namespace

Poly placed_pts(const Placed& g) {
  if (!g.tmpl) return g.pts;
  Poly out;
  out.reserve(g.tmpl->pts.size());
  const Vec d{g.ox, g.oy};
  for (const Vec& v : g.tmpl->pts) out.push_back(v + d);
  return out;
}

void fill_edge_boxes(Placed& g) {
  const size_t nv = g.pts.size();
  g.edge_boxes.resize(nv);
  for (size_t k = 0; k < nv; ++k) g.edge_boxes[k] = edge_box(g.pts[k], g.pts[k + 1 == nv ? 0 : k + 1]);
}

void transform_axis(const PieceType& t, int rot, double dx, double dy, Placed& out) {
  const AxisTemplate& a = t.axis[rot & 3];
  out.box = {a.box.x0 + dx, a.box.y0 + dy, a.box.x1 + dx, a.box.y1 + dy};
  out.tmpl = &a;
  out.ox = dx;
  out.oy = dy;
  out.r = t.radius;
  out.circle = t.circle;
  out.poles_inside = t.poles_inside;
  out.own.reset();
}

void pin_template(const PieceType& t, const Pose& p, Placed& out) {
  const double q = p.th * (2.0 / kPi);
  if (t.circle || std::fabs(q - std::round(q)) < 1e-12) {
    transform_shape(t, p, out);
    return;
  }
  auto a = std::make_shared<AxisTemplate>();
  fill_template(t, std::cos(p.th), std::sin(p.th), *a);
  out.box = {a->box.x0 + p.x, a->box.y0 + p.y, a->box.x1 + p.x, a->box.y1 + p.y};
  out.tmpl = a.get();
  out.ox = p.x;
  out.oy = p.y;
  out.r = t.radius;
  out.circle = false;
  out.poles_inside = t.poles_inside;
  out.own = std::move(a);
}

void transform_shape(const PieceType& t, const Pose& p, Placed& out) {
  // Fast path for exact multiples of 90 deg (axis-aligned search): zero trig, zero copies, O(1).
  const double q = p.th * (2.0 / kPi);
  const double rq = std::round(q);
  if (std::fabs(q - rq) < 1e-12) {
    transform_axis(t, static_cast<int>(rq) & 3, p.x, p.y, out);
    return;
  }
  const double c = std::cos(p.th), s = std::sin(p.th);
  const Vec off{p.x, p.y};
  out.tmpl = nullptr;
  out.own.reset();
  out.ox = 0.0;
  out.oy = 0.0;
  out.circle = t.circle;
  out.poles_inside = t.poles_inside;
  out.r = t.radius;
  const size_t np = t.poles.size();
  out.poles.resize(np);
  for (size_t k = 0; k < np; ++k) out.poles[k] = {rotate(t.poles[k].c, c, s) + off, t.poles[k].r};
  if (t.circle) {
    out.pts.clear();
    out.edge_boxes.clear();
    out.box = {p.x - t.radius, p.y - t.radius, p.x + t.radius, p.y + t.radius};
    return;
  }
  const size_t nv = t.search.size();
  out.pts.resize(nv);
  constexpr double inf = std::numeric_limits<double>::infinity();
  Box b{inf, inf, -inf, -inf};
  for (size_t k = 0; k < nv; ++k) {
    const Vec v = rotate(t.search[k], c, s) + off;
    out.pts[k] = v;
    b.x0 = std::min(b.x0, v.x);
    b.y0 = std::min(b.y0, v.y);
    b.x1 = std::max(b.x1, v.x);
    b.y1 = std::max(b.y1, v.y);
  }
  out.edge_boxes.resize(nv);
  for (size_t k = 0; k < nv; ++k) out.edge_boxes[k] = edge_box(out.pts[k], out.pts[k + 1 == nv ? 0 : k + 1]);
  out.box = b;
}

void translate(Placed& g, double dx, double dy) {
  g.box = {g.box.x0 + dx, g.box.y0 + dy, g.box.x1 + dx, g.box.y1 + dy};
  if (g.tmpl) {
    g.ox += dx;
    g.oy += dy;
    return;
  }
  const Vec d{dx, dy};
  for (Vec& v : g.pts) v = v + d;
  for (Box& eb : g.edge_boxes) eb = {eb.x0 + dx, eb.y0 + dy, eb.x1 + dx, eb.y1 + dy};
  for (Pole& p : g.poles) p.c = p.c + d;
}

void translated(const Placed& src, double dx, double dy, Placed& out) {
  out.box = {src.box.x0 + dx, src.box.y0 + dy, src.box.x1 + dx, src.box.y1 + dy};
  out.tmpl = src.tmpl;
  out.r = src.r;
  out.circle = src.circle;
  out.poles_inside = src.poles_inside;
  out.own = src.own;
  if (src.tmpl) {
    out.ox = src.ox + dx;
    out.oy = src.oy + dy;
    return;
  }
  out.ox = 0.0;
  out.oy = 0.0;
  const Vec d{dx, dy};
  const size_t nv = src.pts.size();
  out.pts.resize(nv);
  for (size_t k = 0; k < nv; ++k) out.pts[k] = src.pts[k] + d;
  out.edge_boxes.resize(src.edge_boxes.size());
  for (size_t k = 0; k < src.edge_boxes.size(); ++k) {
    const Box& eb = src.edge_boxes[k];
    out.edge_boxes[k] = {eb.x0 + dx, eb.y0 + dy, eb.x1 + dx, eb.y1 + dy};
  }
  const size_t np = src.poles.size();
  out.poles.resize(np);
  for (size_t k = 0; k < np; ++k) out.poles[k] = {src.poles[k].c + d, src.poles[k].r};
}

namespace {
// Two poles closer than g imply the outlines are closer than g (poles lie inside the outlines).
// Check up to the 6 largest poles: catches deep overlaps along long garment panels before exact poly_poly.
bool poles_touch(const Placed& a, const Placed& b, double g) {
  if (!a.poles_inside || !b.poles_inside) return false;
  const auto& ap = a.tmpl ? a.tmpl->poles : a.poles;
  const auto& bp = b.tmpl ? b.tmpl->poles : b.poles;
  const double dox = a.ox - b.ox, doy = a.oy - b.oy;
  const size_t na = std::min<size_t>(ap.size(), 6), nb = std::min<size_t>(bp.size(), 6);
  for (size_t i = 0; i < na; ++i) {
    const Vec ac{ap[i].c.x + dox, ap[i].c.y + doy};
    const double arg = ap[i].r + g;
    for (size_t j = 0; j < nb; ++j) {
      const double r = arg + bp[j].r;
      if (norm2(ac - bp[j].c) < r * r) return true;
    }
  }
  return false;
}
}  // namespace

bool conflict(const Placed& a, const Placed& b, double g) {
  if (!boxes_overlap(inflate(a.box, g), b.box)) return false;
  if (a.circle && b.circle) {
    const auto& ap = a.tmpl ? a.tmpl->poles : a.poles;
    const auto& bp = b.tmpl ? b.tmpl->poles : b.poles;
    const Vec d{(ap[0].c.x + a.ox) - (bp[0].c.x + b.ox), (ap[0].c.y + a.oy) - (bp[0].c.y + b.oy)};
    const double r = a.r + b.r + g;
    return norm2(d) < r * r;
  }
  if (a.circle) return circle_poly(a, b, g);
  if (b.circle) return circle_poly(b, a, g);
  if (a.tmpl && b.tmpl && a.tmpl->nfp && a.tmpl->nfp == b.tmpl->nfp) {
    const int r = a.tmpl->nfp->query(a.tmpl->nfp_id, b.tmpl->nfp_id, b.ox - a.ox, b.oy - a.oy, g);
    if (r >= 0) return r == 1;
  }
  return poles_touch(a, b, g) || poly_poly(a, b, g);
}

double pair_size(const Placed& a, const Placed& b) {
  auto size = [](const Placed& p) {
    if (p.circle) return kPi * p.r * p.r;
    return p.tmpl && p.tmpl->hull > 0 ? p.tmpl->hull : 0.7 * (p.box.x1 - p.box.x0) * (p.box.y1 - p.box.y0);
  };
  return 1e-4 * std::sqrt(size(a) * size(b));
}

namespace {
// Cặp không có NFP: thử trực tiếp, cùng thang đo với các cặp có NFP.
double direct_cost(const Placed& a, const Placed& b, double limit, bool root) {
  if (!conflict(a, b, kGap)) return 0.0;
  if (!root) return overlap_proxy(a, b, kGap, limit);
  const double k = pair_size(a, b);
  return std::sqrt(k * overlap_proxy(a, b, kGap, limit * limit / k));
}
}  // namespace

double pair_cost(const Placed& a, const Placed& b, double limit, bool root) {
  if (a.tmpl && b.tmpl && a.tmpl->nfp && a.tmpl->nfp == b.tmpl->nfp) {
    const int ia = a.tmpl->nfp_id, ib = b.tmpl->nfp_id;
    const double s = a.tmpl->nfp->row(ia)[ib].sign, tx = s * (b.ox - a.ox), ty = s * (b.oy - a.oy);
    const Nfp& f = a.tmpl->nfp->get(ia, ib);
    if (!f.ok()) return direct_cost(a, b, limit, root);
    float u, v;
    const Nfp::Cell* c = f.locate(tx, ty, u, v);
    if (!c) return 0.0;
    if (c->n == 0) return c->in ? f.cost(*c, u, v) : 0.0;
    const int r = f.near_edge(*c, tx, ty, u, v, kGap);
    return r == 0 || (r < 0 && !poly_poly(a, b, kGap)) ? 0.0 : f.cost(*c, u, v);
  }
  return direct_cost(a, b, limit, root);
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
  for (const PieceType& t : inst.types)
    for (const AxisTemplate& x : t.axis) root_ = root_ || (x.nfp && x.nfp->root());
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

void Layout::set_box(int i, const Placed& g) {
  const Box& b = g.box;
  const NfpTable* t = g.tmpl ? g.tmpl->nfp.get() : nullptr;
  if (!tab_) tab_ = t;
  nid_[i] = t && t == tab_ ? g.tmpl->nfp_id : -1;
  ox_[i] = g.ox;
  oy_[i] = g.oy;
  bx0_[i] = static_cast<float>(b.x0);
  by0_[i] = static_cast<float>(b.y0);
  bx1_[i] = static_cast<float>(b.x1);
  by1_[i] = static_cast<float>(b.y1);
}

void Layout::pad_boxes(size_t n) {
  const size_t full = (n + kLane - 1) / kLane * kLane;
  for (std::vector<float>* v : {&bx0_, &by0_}) {
    v->resize(full);
    std::fill(v->begin() + static_cast<long>(n), v->end(), std::numeric_limits<float>::infinity());
  }
  for (std::vector<float>* v : {&bx1_, &by1_}) {
    v->resize(full);
    std::fill(v->begin() + static_cast<long>(n), v->end(), -std::numeric_limits<float>::infinity());
  }
}

template <class F>
bool Layout::scan_boxes(const Box& b, int n, F&& f) const {
  const FlatQuery q{static_cast<float>(b.x0 - kGap) - 1e-3f, static_cast<float>(b.y0 - kGap) - 1e-3f,
                    static_cast<float>(b.x1 + kGap) + 1e-3f, static_cast<float>(b.y1 + kGap) + 1e-3f};
  const float *x0 = bx0_.data(), *y0 = by0_.data(), *x1 = bx1_.data(), *y1 = by1_.data();
  for (int s = 0; s < n; s += kLane) {
    unsigned m = touch_mask(q, x0 + s, y0 + s, x1 + s, y1 + s);
    if (n - s < kLane) m &= (1u << (n - s)) - 1u;
    for (; m; m &= m - 1)
      if (f(s + __builtin_ctz(m))) return true;
  }
  return false;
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
      const double o = pair_cost(a, geo[j], kNoLimit, root_);
      if (o <= 0) return false;
      coll_[i].push_back({j, o});
      coll_[j].push_back({i, o});
      total_ov_ += o;
      ++npairs_;
      return false;
    };
    if (!use_grid_) return scan_boxes(a.box, n, [&](int j) { return j != i && visit(j); });
    const uint32_t s = next_stamp();
    const Box qa = inflate(a.box, kGap);
    grid_.query(qa, [&](int j) {
      if (j == i || stamp_[j] == s) return false;
      stamp_[j] = s;
      if (!boxes_overlap(qa, geo[j].box)) return false;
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
  std::vector<Item> old = items;
  old.resize(n, Item{-1, {}});
  items = its;
  geo.resize(n);
  pad_boxes(n);
  nid_.resize(n);
  ox_.resize(n);
  oy_.resize(n);
  coll_.assign(n, {});
  stamp_.assign(n, 0u);
  total_ov_ = 0;
  npairs_ = 0;
  overhang_ = 0;
  for (size_t i = 0; i < n; ++i) {
    if (pin_tilt && geo[i].own && old[i].type == items[i].type && old[i].pose.th == items[i].pose.th) {
      const Pose& p = items[i].pose;  // cùng góc nghiêng: dùng lại khuôn, chỉ dời
      const Box& b = geo[i].tmpl->box;
      geo[i].ox = p.x;
      geo[i].oy = p.y;
      geo[i].box = {b.x0 + p.x, b.y0 + p.y, b.x1 + p.x, b.y1 + p.y};
    } else if (!pin_tilt) {
      transform_shape(inst_->types[items[i].type], items[i].pose, geo[i]);
    } else {
      pin_template(inst_->types[items[i].type], items[i].pose, geo[i]);
    }
    set_box(static_cast<int>(i), geo[i]);
    overhang_ = std::max(overhang_, geo[i].box.x1 - strip);
  }
  use_grid_ = n > kFlatScanLimit;
  if (!use_grid_) {
    for (int i = 0; i < static_cast<int>(n); ++i) {
      auto with = [&](const Placed& a) {
        return scan_boxes(a.box, i, [&](int j) {
          const double o = pair_cost(a, geo[j], kNoLimit, root_);
          if (o <= 0) return false;
          coll_[i].push_back({j, o});
          coll_[j].push_back({i, o});
          total_ov_ += o;
          ++npairs_;
          return false;
        });
      };
      if (periodic) images(geo[i], with);
      else with(geo[i]);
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
  if (!geo.back().tmpl && geo.back().edge_boxes.size() != geo.back().pts.size()) fill_edge_boxes(geo.back());
  if (static_cast<size_t>(i) >= bx0_.size()) pad_boxes(static_cast<size_t>(i) + 1);  // hết chỗ đệm
  nid_.push_back(-1);
  ox_.push_back(0);
  oy_.push_back(0);
  set_box(i, geo.back());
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
  if (!geo[i].tmpl && geo[i].edge_boxes.size() != geo[i].pts.size()) fill_edge_boxes(geo[i]);
  set_box(i, geo[i]);
  overhang_ = std::max(overhang_, g.box.x1 - strip);
  if (use_grid_) grid_.insert(i, g.box);
  link(i);
}

double Layout::shallow_cost(int i, double depth) const {
  double w = 1.0;
  if (static_cast<size_t>(i) < w_adj_.size())
    for (const auto& e : w_adj_[i]) w = std::max(w, static_cast<double>(e.second));
  return w * std::sqrt(depth * pair_size(geo[i], geo[i]));
}

double Layout::current_cost(int i) const {
  if (coll_[i].empty()) return 0.0;
  prepare_row_w(i);
  double cost = 0.0;
  for (const auto& [j, o] : coll_[i]) cost += ((i == active_row_) ? row_w_[j] : 1.0) * o;
  return cost;
}

// Tìm các mảnh có hộp bao chạm ứng viên rồi gọi f(hit); f trả về true để dừng. Trong mỗi nhóm nhỏ, nạp trước
// (prefetch) các ô NFP cần đọc rồi mới xét: phần lớn thời gian là chờ bộ nhớ, chờ song song nhanh hơn chờ lần lượt.
template <class F>
bool Layout::hits(int i, const Placed& c, F&& f) const {
  constexpr int kGroup = 4;
  Hit buf[kGroup];
  int n_buf = 0;
  const NfpTable::View* row = c.tmpl && tab_ && c.tmpl->nfp.get() == tab_ ? tab_->row(c.tmpl->nfp_id) : nullptr;
  auto flush = [&] {
    for (int k = 0; k < n_buf; ++k)
      if (f(buf[k])) return true;
    n_buf = 0;
    return false;
  };
  auto take = [&](int j) {
    Hit h{j, 0, 0, nullptr, nullptr};
    const int id = nid_[j];
    if (row && id >= 0) {
      const NfpTable::View& v = row[id];
      h.nfp = v.get();
      if (!h.nfp) h.nfp = &tab_->get(c.tmpl->nfp_id, id);
      if (!v.cells) return f(Hit{j, 0, 0, nullptr, nullptr});
      const double s = v.sign;
      h.cell = v.locate(s * (ox_[j] - c.ox), s * (oy_[j] - c.oy), h.u, h.v);
      if (!h.cell) return false;
      __builtin_prefetch(h.cell);
    } else {
      return f(h);
    }
    buf[n_buf++] = h;
    return n_buf == kGroup && flush();
  };
  if (!use_grid_) return scan_boxes(c.box, static_cast<int>(items.size()), [&](int j) { return j != i && take(j); }) || flush();
  const uint32_t s = next_stamp();
  const Box qc = inflate(c.box, kGap);
  return grid_.query(qc, [&](int j) {
           if (j == i || stamp_[j] == s) return false;
           stamp_[j] = s;
           return boxes_overlap(qc, geo[j].box) && take(j);
         }) || flush();
}

// Độ chồng của ứng viên với mảnh h.j; 0 nếu không va chạm.
double Layout::hit_cost(const Placed& c, const Hit& h, double limit) const {
  if (!h.nfp) return pair_cost(c, geo[h.j], limit, root_);
  if (h.cell->n == 0) {
    if (!h.cell->in) return 0.0;
    const double raw = h.cell->raw(h.u, h.v);
    return root_ ? std::sqrt(raw) : raw;
  }
  const double s = tab_->row(c.tmpl->nfp_id)[nid_[h.j]].sign;
  const int r = h.nfp->near_edge(*h.cell, s * (ox_[h.j] - c.ox), s * (oy_[h.j] - c.oy), h.u, h.v, kGap);
  if (r == 0 || (r < 0 && !poly_poly(c, geo[h.j], kGap))) return 0.0;
  const double raw = h.cell->raw(h.u, h.v);
  return root_ ? std::sqrt(raw) : raw;
}

bool Layout::focus(int i, const AxisTemplate& tm, const Box& b, double x, double y, double reach) const {
  if (use_grid_ || !tab_ || tm.nfp.get() != tab_) return false;
  prepare_row_w(i);
  Around& a = ar_;
  a.tm = &tm;
  a.n = 0;
  const NfpTable::View* row = tab_->row(tm.nfp_id);
  struct Seen {
    double key;
    int j, m;
  } seen[kAround];
  auto gather = [&](int m) {  // m: ảnh của mảnh i dời m chu kỳ
    const double dx = m * strip;
    return !scan_boxes(Box{b.x0 + dx - reach, b.y0 - reach, b.x1 + dx + reach, b.y1 + reach}, static_cast<int>(items.size()), [&](int j) {
      if (j == i) return false;
      const int id = nid_[j];
      if (id < 0 || a.n == kAround) return true;
      const NfpTable::View& v = row[id];
      if (!v.get()) tab_->get(tm.nfp_id, id);
      if (!v.cells) return true;
      float fu, fv;
      const Nfp::Cell* c = v.locate(v.sign * (ox_[j] - (x + dx)), v.sign * (oy_[j] - y), fu, fv);
      seen[a.n++] = {c && (c->n || c->in) ? -row_w_[j] * v.get()->cost(*c, fu, fv) : 1.0, j, m};
      return false;
    });
  };
  if (!gather(0) || (periodic && (!gather(-1) || !gather(1)))) return false;
  int ord[kAround];
  for (int k = 0; k < a.n; ++k) {  // chèn: chừng 10 phần tử
    int p = k;
    for (; p > 0 && seen[ord[p - 1]].key > seen[k].key; --p) ord[p] = ord[p - 1];
    ord[p] = k;
  }
  for (int e = 0; e < a.n; ++e) {
    const auto& [key, j, m] = seen[ord[e]];
    const NfpTable::View& v = row[nid_[j]];
    a.sign[e] = v.sign;
    a.ox[e] = ox_[j];
    a.oy[e] = oy_[j];
    a.shift[e] = m * strip;
    a.x0[e] = v.x0;
    a.y0[e] = v.y0;
    a.inv[e] = v.inv;
    a.nx[e] = v.nx;
    a.ny[e] = v.ny;
    a.row[e] = v.nx;
    a.w[e] = (i == active_row_) ? row_w_[j] : 1.0;
    a.cells[e] = v.cells;
    a.f[e] = v.get();
    a.j[e] = j;
    a.at[e] = ord[e];
  }
  for (int e = a.n; e % 4; ++e) {
    a.sign[e] = a.ox[e] = a.oy[e] = a.shift[e] = a.x0[e] = a.y0[e] = a.inv[e] = a.w[e] = 0;
    a.nx[e] = a.ny[e] = 0;  // 0 < 0 sai: luôn ở ngoài
    a.row[e] = 0;
  }
  return true;
}

double Layout::focus_eval(double x, double y, double upper) const {
  static const Nfp::Cell outside;
  const Around& a = ar_;
  // Ô nằm hẳn bên trong thì chỉ cần nội suy: cộng trước, quá `upper` thì khỏi thử các ô sát biên. Cộng khác thứ tự eval() nên chừa sai số.
  const double limit = upper * (1 + 1e-12);
  alignas(32) double part[kAround + 4];
  alignas(16) float u[kAround + 4], v[kAround + 4];
  const Nfp::Cell* cell[kAround + 4];
  uint64_t in = 0, border = 0;  // các mảnh chồng chắc chắn, và các mảnh phải thử
  double sum = 0;
  for (int e = 0; e < a.n; e += 4) {
#if defined(__AVX2__)
    const __m256d s = _mm256_load_pd(a.sign + e), inv = _mm256_load_pd(a.inv + e), zero = _mm256_setzero_pd();
    const __m256d tx = _mm256_mul_pd(s, _mm256_sub_pd(_mm256_load_pd(a.ox + e), _mm256_add_pd(_mm256_set1_pd(x), _mm256_load_pd(a.shift + e))));
    const __m256d ty = _mm256_mul_pd(s, _mm256_sub_pd(_mm256_load_pd(a.oy + e), _mm256_set1_pd(y)));
    const __m256d p = _mm256_mul_pd(_mm256_sub_pd(tx, _mm256_load_pd(a.x0 + e)), inv), q = _mm256_mul_pd(_mm256_sub_pd(ty, _mm256_load_pd(a.y0 + e)), inv);
    const int ok = _mm256_movemask_pd(_mm256_and_pd(_mm256_and_pd(_mm256_cmp_pd(p, zero, _CMP_GE_OQ), _mm256_cmp_pd(q, zero, _CMP_GE_OQ)),
                                                    _mm256_and_pd(_mm256_cmp_pd(p, _mm256_load_pd(a.nx + e), _CMP_LT_OQ), _mm256_cmp_pd(q, _mm256_load_pd(a.ny + e), _CMP_LT_OQ))));
    if (!ok) continue;
    const __m128i i = _mm256_cvttpd_epi32(p), j = _mm256_cvttpd_epi32(q);
    const __m128 fu = _mm256_cvtpd_ps(_mm256_sub_pd(p, _mm256_cvtepi32_pd(i))), fv = _mm256_cvtpd_ps(_mm256_sub_pd(q, _mm256_cvtepi32_pd(j)));
    alignas(16) int at[4];
    _mm_store_si128(reinterpret_cast<__m128i*>(at), _mm_add_epi32(_mm_mullo_epi32(j, _mm_load_si128(reinterpret_cast<const __m128i*>(a.row + e))), i));
    __m128 lo[4], hi[4];
    for (int k = 0; k < 4; ++k) {
      const Nfp::Cell* c = cell[e + k] = ok >> k & 1 ? a.cells[e + k] + at[k] : &outside;
      lo[k] = _mm_load_ps(reinterpret_cast<const float*>(c));  // first; n, in, ref; c00; c10
      hi[k] = _mm_load_ps(&c->c01);                            // c01; c11
    }
    _MM_TRANSPOSE4_PS(lo[0], lo[1], lo[2], lo[3]);
    const __m128 h0 = _mm_unpacklo_ps(hi[0], hi[1]), h1 = _mm_unpacklo_ps(hi[2], hi[3]), c01 = _mm_movelh_ps(h0, h1), c11 = _mm_movehl_ps(h1, h0);
    const __m128 gu = _mm_sub_ps(_mm_set1_ps(1), fu), gv = _mm_sub_ps(_mm_set1_ps(1), fv);
    const __m128 raw = _mm_add_ps(_mm_mul_ps(gv, _mm_add_ps(_mm_mul_ps(gu, lo[2]), _mm_mul_ps(fu, lo[3]))),
                                  _mm_mul_ps(fv, _mm_add_ps(_mm_mul_ps(gu, c01), _mm_mul_ps(fu, c11))));
    const __m256d o = _mm256_cvtps_pd(raw), val = _mm256_mul_pd(_mm256_load_pd(a.w + e), root_ ? _mm256_sqrt_pd(o) : o);
    const __m128i meta = _mm_castps_si128(lo[1]), far = _mm_cmpeq_epi32(_mm_and_si128(meta, _mm_set1_epi32(0xffff)), _mm_setzero_si128());
    const __m128i deep = _mm_and_si128(far, _mm_cmpgt_epi32(_mm_and_si128(meta, _mm_set1_epi32(0xff0000)), _mm_setzero_si128()));
    _mm256_store_pd(part + e, val);
    _mm_store_ps(u + e, fu);
    _mm_store_ps(v + e, fv);
    const __m256d t = _mm256_and_pd(val, _mm256_castsi256_pd(_mm256_cvtepi32_epi64(deep)));
    const __m128d t2 = _mm_add_pd(_mm256_castpd256_pd128(t), _mm256_extractf128_pd(t, 1));
    sum += _mm_cvtsd_f64(_mm_add_sd(t2, _mm_unpackhi_pd(t2, t2)));
    in |= static_cast<uint64_t>(_mm_movemask_ps(_mm_castsi128_ps(deep))) << e;
    border |= static_cast<uint64_t>(~_mm_movemask_ps(_mm_castsi128_ps(far)) & 15) << e;
#else
    for (int k = e; k < std::min(a.n, e + 4); ++k) {
      const double p = (a.sign[k] * (a.ox[k] - (x + a.shift[k])) - a.x0[k]) * a.inv[k], q = (a.sign[k] * (a.oy[k] - y) - a.y0[k]) * a.inv[k];
      if (!(p >= 0 && q >= 0 && p < a.nx[k] && q < a.ny[k])) continue;
      const int i = static_cast<int>(p), j = static_cast<int>(q);
      const Nfp::Cell& c = *(cell[k] = &a.cells[k][j * a.row[k] + i]);
      u[k] = static_cast<float>(p - i);
      v[k] = static_cast<float>(q - j);
      part[k] = a.w[k] * a.f[k]->cost(c, u[k], v[k]);
      if (c.n) border |= 1ULL << k;
      else if (c.in) in |= 1ULL << k, sum += part[k];
    }
#endif
    if (sum > limit) return sum;
  }
  for (uint64_t m = border; m; m &= m - 1) {
    const int e = __builtin_ctzll(m);
    if (part[e] <= 0) continue;
    const double cx = x + a.shift[e];
    const int r = a.f[e]->near_edge(*cell[e], a.sign[e] * (a.ox[e] - cx), a.sign[e] * (a.oy[e] - y), u[e], v[e], kGap);
    if (r == 0) continue;
    if (r < 0) {
      Placed g;
      g.tmpl = a.tm;
      g.ox = cx;
      g.oy = y;
      const Box& b = a.tm->box;
      g.box = {b.x0 + cx, b.y0 + y, b.x1 + cx, b.y1 + y};
      if (!poly_poly(g, geo[a.j[e]], kGap)) continue;
    }
    in |= 1ULL << e;
    sum += part[e];
    if (sum > limit) return sum;
  }
  double by[kAround];  // cộng lại đúng thứ tự của eval()
  uint64_t got = 0;
  for (; in; in &= in - 1) {
    const int e = __builtin_ctzll(in);
    by[a.at[e]] = part[e];
    got |= 1ULL << a.at[e];
  }
  sum = 0;
  for (; got; got &= got - 1) sum += by[__builtin_ctzll(got)];
  return sum;
}

int Layout::line_minima(int i, const AxisTemplate& tm, int axis, double at, double lo, double hi, double* out, int k, bool first) const {
  prepare_row_w(i);
  const NfpTable::View* row = tab_->row(tm.nfp_id);
  const float* b0 = axis == 0 ? by0_.data() : bx0_.data();
  const float* b1 = axis == 0 ? by1_.data() : bx1_.data();
  const double *op = (axis == 0 ? oy_ : ox_).data(), *ol = (axis == 0 ? ox_ : oy_).data();
  const double t0 = axis == 0 ? tm.box.y0 : tm.box.x0, t1 = axis == 0 ? tm.box.y1 : tm.box.x1;
  const int n = static_cast<int>(items.size());
  if (near_.size() < 3 * items.size()) near_.resize(3 * items.size());
  Near* const near = near_.data();
  int n_near = 0;
  // Bản vẽ tuần hoàn: cộng cả ảnh dời ± chu kỳ. Trục x thì dời khoảng cắt, trục y thì dời vị trí đường cắt.
  auto collect = [&](double cut) {
    const float c0 = static_cast<float>(cut + t0 - kGap), c1 = static_cast<float>(cut + t1 + kGap);
    for (int s = 0; s < n; s += kLane)
      for (unsigned m = touch_mask(c0, c1, b0 + s, b1 + s); m; m &= m - 1) {
        const int j = s + __builtin_ctz(m);
        if (j == i || nid_[j] < 0) continue;
        const NfpTable::View& v = row[nid_[j]];
        const Nfp* f = v.cut.load(std::memory_order_acquire);
        if (!f && !(f = &tab_->get(tm.nfp_id, nid_[j]))->ok()) continue;
        const double at_k = (v.turn * (op[j] - cut) - v.s0[axis]) * v.sinv[axis];
        if (!(at_k >= 0 && at_k < Nfp::kSlices - 1)) continue;
        __builtin_prefetch(f->slice_address(axis, at_k));
        near[n_near++] = {f, at_k, v.sinv[axis], v.scale * row_w_[j], ol[j], v.turn > 0};
      }
  };
  if (periodic && axis == 1) {
    for (int m = -1; m <= 1; ++m) collect(at + m * strip);
  } else {
    collect(at);
  }
  // Mỗi lát cắt cho vài khoảng chồng [base + a, base + b].
  const int shifts = periodic && axis == 0 ? 1 : 0;
  Spans& sp = spans_;
  size_t ns = 0;
  for (int q = 0; q < n_near; ++q) {
    const Near& c = near[q];
    c.f->slice_at(axis, c.k, [&](float a, float b) {
      if (sp.a.size() < ns + 8) sp.resize(2 * ns + 64);
      for (int m = -shifts; m <= shifts; ++m, ++ns) {
        sp.a[ns] = c.ahead ? -b : a;
        sp.b[ns] = c.ahead ? -a : b;
        sp.k[ns] = c.k;
        sp.sinv[ns] = c.sinv;
        sp.w[ns] = c.w;
        sp.base[ns] = c.base + m * strip;
      }
    });
  }
  // Hàm chồng dọc đường quét là tổng các hình thang; mỗi chỗ gãy cộng (dốc, chặn) vào ô chứa nó rồi cộng dồn.
  // Chỉ các ô có chỗ gãy (đánh dấu ở mark_) mới được cộng dồn; ngoài hàm này mọi ô đều bằng 0. Ô cuối hứng các chỗ gãy quá hi.
  constexpr double kBin = 8.0;
  const int nb = static_cast<int>((hi - lo) / kBin) + 2;
  if (bin_.size() < static_cast<size_t>(nb) + 1) {
    bin_.assign(static_cast<size_t>(nb) + 1, {0.0, 0.0});
    mark_.assign(static_cast<size_t>(nb) + 64, 0);
    order_.resize(static_cast<size_t>(nb) + 16);
  }
  if (cand_x_.size() < 2 * ns + 4) {
    cand_x_.resize(4 * ns + 64);
    cand_b_.resize(4 * ns + 64);
  }
  std::array<double, 2>* const bin = bin_.data();
  uint8_t* const mark = mark_.data();
  double* const cand = cand_x_.data();
  int* const cand_b = cand_b_.data();
  const double off = 1.0 - lo / kBin;
  size_t nc = 0;
  for (size_t q = 0; q < ns; q += 4) {
    alignas(32) double l[4], r[4], val[4][4][2];  // [chỗ gãy][khoảng]: dốc, chặn
    alignas(16) int bi[4][4];
#if defined(__AVX2__)
    const __m256d a = _mm256_cvtps_pd(_mm_loadu_ps(&sp.a[q])), b = _mm256_cvtps_pd(_mm_loadu_ps(&sp.b[q])), kk = _mm256_loadu_pd(&sp.k[q]);
    const __m256d edge = _mm256_div_pd(_mm256_min_pd(kk, _mm256_sub_pd(_mm256_set1_pd(Nfp::kSlices - 1), kk)), _mm256_loadu_pd(&sp.sinv[q]));
    const __m256d d = _mm256_min_pd(_mm256_cvtps_pd(_mm256_cvtpd_ps(edge)), _mm256_mul_pd(_mm256_set1_pd(0.5), _mm256_sub_pd(b, a)));  // sườn lên, đỉnh phẳng, sườn xuống
    const __m256d base = _mm256_loadu_pd(&sp.base[q]), x0 = _mm256_add_pd(base, a), x3 = _mm256_add_pd(base, b);
    const __m256d w = _mm256_loadu_pd(&sp.w[q]), mw = _mm256_sub_pd(_mm256_setzero_pd(), w);
    _mm256_store_pd(l, x0);
    _mm256_store_pd(r, x3);
    const __m256d xs[4] = {x0, _mm256_add_pd(x0, d), _mm256_sub_pd(x3, d), x3};
    for (int c = 0; c < 4; ++c) {
      const bool up = c == 0 || c == 3;
      const __m256d s = up ? w : mw, t = _mm256_mul_pd(up ? mw : w, xs[c]), u = _mm256_unpacklo_pd(s, t), v = _mm256_unpackhi_pd(s, t);
      _mm256_store_pd(val[c][0], _mm256_permute2f128_pd(u, v, 0x20));
      _mm256_store_pd(val[c][2], _mm256_permute2f128_pd(u, v, 0x31));
      const __m128i g = _mm256_cvttpd_epi32(_mm256_add_pd(_mm256_mul_pd(xs[c], _mm256_set1_pd(1.0 / kBin)), _mm256_set1_pd(off)));
      _mm_store_si128(reinterpret_cast<__m128i*>(bi[c]), _mm_min_epi32(_mm_max_epi32(g, _mm_setzero_si128()), _mm_set1_epi32(nb)));
    }
#else
    for (int e = 0; e < 4; ++e) {
      const double a = sp.a[q + e], b = sp.b[q + e], kk = sp.k[q + e], w = sp.w[q + e];
      const double d = std::min<double>(static_cast<float>(std::min(kk, Nfp::kSlices - 1 - kk) / sp.sinv[q + e]), 0.5 * (b - a));
      l[e] = sp.base[q + e] + a;
      r[e] = sp.base[q + e] + b;
      const double xs[4] = {l[e], l[e] + d, r[e] - d, r[e]};
      for (int c = 0; c < 4; ++c) {
        val[c][e][0] = c == 0 || c == 3 ? w : -w;
        val[c][e][1] = -val[c][e][0] * xs[c];
        bi[c][e] = std::min(std::max(0, static_cast<int>(xs[c] * (1.0 / kBin) + off)), nb);
      }
    }
#endif
    for (int e = 0, m = static_cast<int>(std::min<size_t>(4, ns - q)); e < m; ++e) {
      if (r[e] < lo || l[e] > hi) continue;
      for (int c = 0; c < 4; ++c) {
        std::array<double, 2>& to = bin[bi[c][e]];
#if defined(__SSE2__)
        _mm_storeu_pd(to.data(), _mm_add_pd(_mm_loadu_pd(to.data()), _mm_load_pd(val[c][e])));
#else
        to[0] += val[c][e][0];
        to[1] += val[c][e][1];
#endif
        mark[bi[c][e]] = 0xff;
      }
      cand[nc] = l[e];
      cand_b[nc] = bi[0][e];
      nc += l[e] >= lo;
      cand[nc] = r[e];
      cand_b[nc] = bi[3][e];
      nc += r[e] <= hi;
    }
  }
  for (double x : {lo, hi}) {
    cand[nc] = x;
    cand_b[nc] = std::clamp(static_cast<int>(x * (1.0 / kBin) + off), 0, nb - 1);
    mark[cand_b[nc++]] = 0xff;
  }
  // Ghi ra số của các ô đã đánh dấu, 32 ô một lần, mỗi lần luôn ghi 8 số để khỏi rẽ nhánh.
  int* const order = order_.data();
  size_t no = 0;
#if defined(__AVX2__)
  for (int q = 0; q <= nb; q += 32) {
    const __m256i v = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(mark + q));
    unsigned m = static_cast<unsigned>(_mm256_movemask_epi8(v));
    _mm256_storeu_si256(reinterpret_cast<__m256i*>(mark + q), _mm256_setzero_si256());
    const int c = __builtin_popcount(m);
    for (int e = 0; e < 8; ++e, m &= m - 1) order[no + e] = q + __builtin_ctz(m | 0x80000000u);
    for (int e = 8; e < c; ++e, m &= m - 1) order[no + e] = q + __builtin_ctz(m);
    no += static_cast<size_t>(c);
  }
#else
  for (int q = 0; q <= nb; ++q)
    if (mark[q]) order[no++] = q, mark[q] = 0;
#endif
  double sl = 0, ic = 0;
  for (size_t q = 0; q < no; ++q) {
    auto& b = bin[order[q]];
    b[0] = sl += b[0];
    b[1] = ic += b[1];
  }
  double best[8];
  int got = 0;
  k = std::min(k, 8);
  for (size_t q = 0; q < nc; ++q) {
    const double x = cand[q];
    const auto& b = bin[cand_b[q]];
    double val = b[0] * x + b[1];
    if (first && val < 1e-3) val = (x - hi) * 1e-6;  // các chỗ trống: chỗ nhỏ tọa độ nhất trước
    if (got == k && val >= best[k - 1]) continue;
    int p = got < k ? got++ : k - 1;
    for (; p > 0 && best[p - 1] > val; --p) {
      best[p] = best[p - 1];
      out[p] = out[p - 1];
    }
    best[p] = val;
    out[p] = x;
  }
  for (size_t q = 0; q < no; ++q) bin[order[q]] = {0.0, 0.0};
  return got;
}

double Layout::eval(int i, const Placed& cand, double upper) const {
  prepare_row_w(i);
  double cost = 0;
  images(cand, [&](const Placed& c) {
    return hits(i, c, [&](const Hit& h) {
      const double w = (i == active_row_) ? row_w_[h.j] : 1.0;
      cost += w * hit_cost(c, h, (upper - cost) / w);
      return cost > upper;
    });
  });
  return cost;
}

bool Layout::is_free(int i, const Placed& cand) const {
  return !images(cand, [&](const Placed& c) {
    return hits(i, c, [&](const Hit& h) { return h.nfp ? hit_cost(c, h, 0.0) > 0 : conflict(c, geo[h.j], kGap); });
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
