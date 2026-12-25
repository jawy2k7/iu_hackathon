#include "output.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <limits>
#include <stdexcept>

#include "json.hpp"

namespace {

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

// World-frame original piece (exact input vertices, or the true circle).
void world_original(const PieceType& t, const Pose& p, Placed& g) {
  g.circle = t.circle;
  g.r = t.radius;
  g.poles_inside = false;  // exact test only: no pole shortcut in the final check
  g.bound_r = 1e100;       // exact test only: no bounding-circle shortcut if g is reused
  if (t.circle) {
    g.pts.clear();
    g.poles = {{{p.x, p.y}, t.radius}};
    g.box = {p.x - t.radius, p.y - t.radius, p.x + t.radius, p.y + t.radius};
    return;
  }
  const double phi = p.th + t.theta0, c = std::cos(phi), s = std::sin(phi);
  g.pts.resize(t.orig.size());
  for (size_t k = 0; k < t.orig.size(); ++k) g.pts[k] = rotate(t.orig[k] - t.centroid, c, s) + Vec{p.x, p.y};
  g.poles.clear();
  g.box = bounds(g.pts);
}

bool hits_defect(const Instance& inst, const Placed& g) {
  for (const Placed& d : inst.defects)
    if (conflict(g, d, inst.verify_defect_gap())) return true;
  return false;
}

// World position of the input origin (0,0) of the piece: the (tx,ty) of world(v) = Rot(phi)*v + (tx,ty).
Vec input_origin(const PieceType& t, const Pose& p) {
  const double phi = p.th + t.theta0;
  return Vec{p.x, p.y} - rotate(t.centroid, std::cos(phi), std::sin(phi));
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
  const Box sheet{-kVerifyEdge, -kVerifyEdge, inst.L + kVerifyEdge, inst.W + kVerifyEdge};
  for (size_t i = 0; i < as.size(); ++i) {
    world_original(inst.types[as[i].pl.type], as[i].pl.pose, g[i]);
    bool finite = std::isfinite(as[i].pl.pose.x) && std::isfinite(as[i].pl.pose.y);
    for (const Vec& v : g[i].pts) finite = finite && std::isfinite(v.x) && std::isfinite(v.y);
    if (!finite || !box_inside(g[i].box, sheet)) {
      is_bad[i] = 1;
      continue;
    }
    if (hits_defect(inst, g[i])) {
      is_bad[i] = 1;
      continue;
    }
    grid.query(inflate(g[i].box, kVerifyGap), [&](int j) {
      if (!is_bad[i] && !is_bad[j] && conflict(g[i], g[j], kVerifyGap)) is_bad[i] = 1;
      return is_bad[i] != 0;
    });
    if (!is_bad[i]) grid.insert(static_cast<int>(i), g[i].box);
  }
  if (inst.has_pattern_repeat()) {
    // pieces of one set that share a match_group must sit at the same phase of the fabric repeat
    std::vector<Vec> t0(as.size());
    for (size_t i = 0; i < as.size(); ++i) t0[i] = input_origin(inst.types[as[i].pl.type], as[i].pl.pose);
    auto same_phase = [&](double a, double b, double period) {
      return period <= 0.0 || std::fabs(std::remainder(a - b, period)) <= inst.repeat_tol + 1e-9;
    };
    for (size_t i = 0; i < as.size(); ++i) {
      const int group = inst.types[as[i].pl.type].match_group;
      if (group < 0) continue;
      for (size_t j = 0; j < i && !is_bad[i]; ++j) {
        if (is_bad[j] || as[j].pl.set_id != as[i].pl.set_id || inst.types[as[j].pl.type].match_group != group) continue;
        if (!same_phase(t0[i].x, t0[j].x, inst.repeat_x) || !same_phase(t0[i].y, t0[j].y, inst.repeat_y)) is_bad[i] = 1;
      }
    }
  }
  for (size_t i = 0; i < as.size(); ++i)
    if (is_bad[i]) bad.push_back(static_cast<int>(i));
  return bad;
}

void append_num(std::string& s, double v) {
  if (v == 0.0) v = 0.0;  // avoid -0.0000000000
  char buf[48];
  std::snprintf(buf, sizeof buf, "%.10f", v);
  s += buf;
}

std::string display_code(int idx) {
  int t = idx + 1;
  std::string s;
  while (t > 0) {
    --t;
    s.push_back(static_cast<char>('A' + (t % 26)));
    t /= 26;
  }
  std::reverse(s.begin(), s.end());
  return s;
}

bool web_et(Vec e, Vec a, Vec b, Vec c, Vec d) {
  auto in_box = [](Vec p, Vec u, Vec v) {
    return p.x >= std::min(u.x, v.x) - 1e-9 && p.x <= std::max(u.x, v.x) + 1e-9 &&
           p.y >= std::min(u.y, v.y) - 1e-9 && p.y <= std::max(u.y, v.y) + 1e-9;
  };
  return in_box(e, a, b) && in_box(e, c, d);
}

// Mirrors web_checker.mjs `un()` parallel-edge false intersection check (with 10x cross margin).
bool web_seg_parallel_hit(Vec e, Vec t, Vec n, Vec i) {
  if (std::max(e.x, t.x) < std::min(n.x, i.x) - 1e-5 ||
      std::max(n.x, i.x) < std::min(e.x, t.x) - 1e-5 ||
      std::max(e.y, t.y) < std::min(n.y, i.y) - 1e-5 ||
      std::max(n.y, i.y) < std::min(e.y, t.y) - 1e-5)
    return false;
  const double rx = t.x - e.x, ry = t.y - e.y;
  const double ax = i.x - n.x, ay = i.y - n.y;
  if (std::fabs(rx * ay - ry * ax) > 1e-11) return false;
  return web_et(e, e, t, n, i) || web_et(t, e, t, n, i) ||
         web_et(n, e, t, n, i) || web_et(i, e, t, n, i);
}

inline Vec round10(Vec v) {
  return {std::round(v.x * 1e10) * 1e-10, std::round(v.y * 1e10) * 1e-10};
}

bool web_poly_parallel_hit(const Placed& a, const Placed& b) {
  if (a.circle || b.circle) return false;
  if (!boxes_overlap(inflate(a.box, 1e-4), b.box)) return false;
  const size_t na = a.pts.size(), nb = b.pts.size();
  for (size_t i = 0; i < na; ++i) {
    const Vec e = round10(a.pts[i]), t = round10(a.pts[i + 1 == na ? 0 : i + 1]);
    for (size_t j = 0; j < nb; ++j) {
      const Vec n = round10(b.pts[j]), q = round10(b.pts[j + 1 == nb ? 0 : j + 1]);
      if (web_seg_parallel_hit(e, t, n, q)) return true;
    }
  }
  return false;
}

// Nudges rotation by a tiny delta ONLY for placements that would trigger the web checker's
// parallel-edge false intersection bug, preserving sheet bounds and exact 1 mm gap.
void fix_web_parallel_edges(const Instance& inst, std::vector<Assigned>& as) {
  if (as.size() < 2) return;
  std::vector<Placed> g(as.size());
  double size_sum = 0;
  int size_cnt = 0;
  for (const PieceType& t : inst.types) {
    size_sum += t.qty * t.size;
    size_cnt += t.qty;
  }
  Grid grid;
  grid.init(inst.L, inst.W, std::clamp(size_cnt ? size_sum / size_cnt : 100.0, 5.0, 400.0));
  const Box sheet{-kVerifyEdge, -kVerifyEdge, inst.L + kVerifyEdge, inst.W + kVerifyEdge};
  for (size_t i = 0; i < as.size(); ++i) {
    world_original(inst.types[as[i].pl.type], as[i].pl.pose, g[i]);
    grid.insert(static_cast<int>(i), g[i].box);
  }
  static const double kDeltas[] = {
      1e-9, -1e-9, 5e-9, -5e-9, 2e-8, -2e-8, 8e-8, -8e-8,
      3e-7, -3e-7, 1e-6, -1e-6, 5e-6, -5e-6, 2e-5, -2e-5, 1e-4, -1e-4};
  for (size_t i = 0; i < as.size(); ++i) {
    if (g[i].circle) continue;
    bool hit = false;
    grid.query(inflate(g[i].box, 1e-4), [&](int j) {
      if (j != static_cast<int>(i) && web_poly_parallel_hit(g[i], g[j])) {
        hit = true;
        return true;
      }
      return false;
    });
    if (!hit) continue;
    const PieceType& t = inst.types[as[i].pl.type];
    const double orig_x1 = g[i].box.x1;
    const double orig_phi = as[i].pl.pose.th + t.theta0;
    const bool near_axis = std::fabs(std::remainder(orig_phi, 0.5 * kPi)) < 1e-3;
    // Pass 0: if near 0/90/180/270 deg, prefer a delta whose vertex shift exceeds web's 1e-5 snap;
    // Pass 1: fallback to any smaller valid delta (e.g. tight 1.0001 mm gap on very long bars).
    bool fixed = false;
    for (int pass = 0; pass < (near_axis ? 2 : 1) && !fixed; ++pass) {
      for (double d : kDeltas) {
        if (pass == 0 && near_axis && std::fabs(d) * std::max(1.0, t.max_radius) < 2e-5) continue;
        Pose cand_p = as[i].pl.pose;
        cand_p.th += d;
        Placed cand_g;
        world_original(t, cand_p, cand_g);
        // Clamp tiny border overhang introduced by rotation back into the sheet.
        double dx = 0.0, dy = 0.0;
        if (cand_g.box.x0 < sheet.x0) dx = sheet.x0 - cand_g.box.x0;
        else if (cand_g.box.x1 > sheet.x1) dx = sheet.x1 - cand_g.box.x1;
        if (cand_g.box.y0 < sheet.y0) dy = sheet.y0 - cand_g.box.y0;
        else if (cand_g.box.y1 > sheet.y1) dy = sheet.y1 - cand_g.box.y1;
        if (dx != 0.0 || dy != 0.0) {
          cand_p.x += dx;
          cand_p.y += dy;
          world_original(t, cand_p, cand_g);
        }
        if (!box_inside(cand_g.box, sheet) || cand_g.box.x1 > orig_x1 + 1e-2) continue;
        if (hits_defect(inst, cand_g)) continue;
        bool bad = false;
        grid.query(inflate(cand_g.box, kVerifyGap), [&](int j) {
          if (j == static_cast<int>(i)) return false;
          if (conflict(cand_g, g[j], kVerifyGap) || web_poly_parallel_hit(cand_g, g[j])) {
            bad = true;
            return true;
          }
          return false;
        });
        if (!bad) {
          grid.erase(static_cast<int>(i), g[i].box);
          as[i].pl.pose = cand_p;
          g[i] = std::move(cand_g);
          grid.insert(static_cast<int>(i), g[i].box);
          fixed = true;
          break;
        }
      }
    }
  }
}

}  // namespace

std::vector<Placement> finalize(const Instance& inst, std::vector<Item> items, int* n_sets,
                                bool allow_angle_nudge) {
  while (true) {
    std::vector<Assigned> as = assign_sets(inst, items, n_sets);
    const std::vector<int> bad = violations(inst, as);
    if (bad.empty()) {
      if (allow_angle_nudge && !inst.has_piece_angles && !inst.has_pattern_repeat()) fix_web_parallel_edges(inst, as);
      std::vector<Placement> out;
      out.reserve(as.size());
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
    if (!inst.source_name.empty()) {
      s += "\"piece_ref\":\"" + json_escape(inst.source_name + "::" + display_code(t.orig_index)) + "\",";
    }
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
    double deg = std::fmod(phi * 180.0 / kPi, 360.0);
    if (deg < 0.0) deg += 360.0;
    if (deg >= 360.0 - 1e-11 || deg < 1e-11) deg = 0.0;
    s += "\"rotation\":";
    append_num(s, deg);
    s += ",\"x\":";
    append_num(s, p.x - t.max_radius);
    s += ",\"y\":";
    append_num(s, p.y - t.max_radius);
    s += ",\"vertices\":[";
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
