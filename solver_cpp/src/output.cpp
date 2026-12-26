#include "output.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <limits>
#include <stdexcept>

#include "json.hpp"

// World-frame original piece (exact input vertices, or the true circle).
void world_original(const PieceType& t, const Pose& p, Placed& g) {
  g.tmpl = nullptr;
  g.ox = 0.0;
  g.oy = 0.0;
  g.circle = t.circle;
  g.r = t.radius;
  g.poles_inside = false;  // exact test only: no pole shortcut in the final check
  if (t.circle) {
    g.pts.clear();
    g.edge_boxes.clear();
    g.poles = {{{p.x, p.y}, t.radius}};
    g.box = {p.x - t.radius, p.y - t.radius, p.x + t.radius, p.y + t.radius};
    return;
  }
  const double phi = p.th + t.theta0;
  double c = std::cos(phi), s = std::sin(phi);
  if (t.rots > 0) {
    const long long half = std::llround(phi / kPi);
    if (std::fabs(phi - half * kPi) < 1e-9) {
      c = (half & 1) ? -1.0 : 1.0;
      s = 0.0;
    }
  }
  const size_t nv = t.orig.size();
  g.pts.resize(nv);
  for (size_t k = 0; k < nv; ++k) g.pts[k] = rotate(t.orig[k] - t.centroid, c, s) + Vec{p.x, p.y};
  g.edge_boxes.resize(nv);
  for (size_t k = 0; k < nv; ++k) {
    const Vec& a = g.pts[k];
    const Vec& b = g.pts[k + 1 == nv ? 0 : k + 1];
    g.edge_boxes[k] = {std::min(a.x, b.x), std::min(a.y, b.y), std::max(a.x, b.x), std::max(a.y, b.y)};
  }
  g.poles.clear();
  g.box = bounds(g.pts);
}

void append_num(std::string& s, double v) {
  char buf[48];
  std::snprintf(buf, sizeof buf, "%.10f", v);
  s += buf;
}

namespace {

constexpr double kVerifySlack = 4.9e-5;  // final check uses kGap - kVerifySlack: 1.000101 at the default 1 mm kerf
constexpr double kVerifyEdge = 5e-7;  // search outlines may overhang by 1e-7; checker allows 1e-6

struct Assigned {
  Placement pl;
  int item;
};

std::vector<Assigned> assign_sets(const Instance& inst, const std::vector<Item>& items, int* n_sets) {
  std::vector<std::vector<int>> by_type(inst.types.size());
  for (size_t i = 0; i < items.size(); ++i) by_type[items[i].type].push_back(static_cast<int>(i));
  int n = inst.types.empty() ? 0 : std::numeric_limits<int>::max();
  for (size_t t = 0; t < inst.types.size(); ++t)
    n = std::min(n, static_cast<int>(by_type[t].size()) / inst.types[t].qty);
  std::vector<Assigned> out;
  for (size_t t = 0; t < inst.types.size(); ++t)
    for (int k = 0; k < n * inst.types[t].qty; ++k) {
      const int i = by_type[t][k];
      out.push_back({{k / inst.types[t].qty + 1, static_cast<int>(t), items[i].pose}, i});
    }
  *n_sets = n;
  return out;
}

// Returns indices (into `as`) of placements that must be dropped.
std::vector<int> violations(const Instance& inst, const std::vector<Assigned>& as) {
  std::vector<Placed> g(as.size());
  std::vector<int> bad;
  std::vector<char> is_bad(as.size(), 0);
  double size_sum = 0;
  int size_cnt = 0;
  for (const PieceType& t : inst.types) {
    size_sum += t.qty * t.size;
    size_cnt += t.qty;
  }
  Grid grid;
  grid.init(inst.L, inst.W, std::clamp(size_cnt ? size_sum / size_cnt : 100.0, 5.0, 400.0));
  const double verify_gap = kGap - kVerifySlack;
  const Box sheet{-kVerifyEdge, -kVerifyEdge, inst.L + kVerifyEdge, inst.W + kVerifyEdge};
  for (size_t i = 0; i < as.size(); ++i) {
    const PieceType& pt = inst.types[as[i].pl.type];
    if (!pt.circle && pt.rots > 0) {
      const double phi = as[i].pl.pose.th + pt.theta0;
      const long long half = std::llround(phi / kPi);
      if (std::fabs(phi - half * kPi) > 1e-9 || (pt.rots == 1 && (half & 1) != 0)) {
        is_bad[i] = 1;
        continue;
      }
    }
    world_original(pt, as[i].pl.pose, g[i]);
    bool finite = std::isfinite(as[i].pl.pose.x) && std::isfinite(as[i].pl.pose.y);
    for (const Vec& v : g[i].pts) finite = finite && std::isfinite(v.x) && std::isfinite(v.y);
    if (!finite || !box_inside(g[i].box, sheet)) {
      is_bad[i] = 1;
      continue;
    }
    grid.query(inflate(g[i].box, verify_gap), [&](int j) {
      if (!is_bad[i] && !is_bad[j] && conflict(g[i], g[j], verify_gap)) is_bad[i] = 1;
      return is_bad[i] != 0;
    });
    if (!is_bad[i]) grid.insert(static_cast<int>(i), g[i].box);
  }
  for (size_t i = 0; i < as.size(); ++i)
    if (is_bad[i]) bad.push_back(static_cast<int>(i));
  return bad;
}

}  // namespace

bool layout_ok(const Instance& inst, const std::vector<Item>& items) {
  std::vector<Assigned> as;
  for (size_t i = 0; i < items.size(); ++i) as.push_back({{0, items[i].type, items[i].pose}, static_cast<int>(i)});
  return violations(inst, as).empty();
}

std::vector<Placement> finalize(const Instance& inst, std::vector<Item> items, int* n_sets) {
  while (true) {
    std::vector<Assigned> as = assign_sets(inst, items, n_sets);
    const std::vector<int> bad = violations(inst, as);
    if (bad.empty()) {
      std::vector<Placement> out;
      for (const Assigned& a : as) out.push_back(a.pl);
      return out;
    }
    std::fprintf(stderr, "verify: dropping %zu conflicting piece(s)\n", bad.size());
    std::vector<char> drop(items.size(), 0);
    for (int b : bad) drop[as[b].item] = 1;
    std::vector<Item> kept;
    for (size_t i = 0; i < items.size(); ++i)
      if (!drop[i]) kept.push_back(items[i]);
    items.swap(kept);
  }
}

void write_solution(const std::string& path, const Instance& inst, const std::vector<Placement>& pl) {
  std::string s = "{\"placements\":[";
  for (size_t k = 0; k < pl.size(); ++k) {
    const PieceType& t = inst.types[pl[k].type];
    s += k ? ",\n" : "\n";
    s += "{\"set_id\":" + std::to_string(pl[k].set_id) + ",\"piece_id\":\"" + json_escape(t.id) + "\",";
    const Pose& p = pl[k].pose;
    if (t.circle) {
      s += "\"center\":[";
      append_num(s, p.x);
      s += ',';
      append_num(s, p.y);
      s += "]}";
      continue;
    }
    const double phi = p.th + t.theta0, c = std::cos(phi), sn = std::sin(phi);
    s += "\"vertices\":[";
    for (size_t v = 0; v < t.orig.size(); ++v) {
      const Vec w = rotate(t.orig[v] - t.centroid, c, sn) + Vec{p.x, p.y};
      s += v ? ",[" : "[";
      append_num(s, w.x);
      s += ',';
      append_num(s, w.y);
      s += ']';
    }
    s += "]}";
  }
  s += "\n]}\n";
  if (path == "-") {
    std::cout << s;
    return;
  }
  std::ofstream f(path, std::ios::binary);
  if (!f) throw std::runtime_error("cannot write " + path);
  f << s;
}
