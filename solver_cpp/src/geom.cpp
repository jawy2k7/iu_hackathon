#include "geom.hpp"

#include <limits>

Box bounds(const Poly& p) {
  constexpr double inf = std::numeric_limits<double>::infinity();
  Box b{inf, inf, -inf, -inf};
  for (const Vec& v : p) {
    b.x0 = std::min(b.x0, v.x);
    b.y0 = std::min(b.y0, v.y);
    b.x1 = std::max(b.x1, v.x);
    b.y1 = std::max(b.y1, v.y);
  }
  return b;
}

double signed_area(const Poly& p) {
  double a = 0;
  for (size_t i = 0, n = p.size(); i < n; ++i) a += cross(p[i], p[(i + 1) % n]);
  return 0.5 * a;
}

double perimeter(const Poly& p) {
  double s = 0;
  for (size_t i = 0, n = p.size(); i < n; ++i) s += norm(p[(i + 1) % n] - p[i]);
  return s;
}

Vec area_centroid(const Poly& p) {
  const Vec o = p[0];
  double a = 0, cx = 0, cy = 0;
  for (size_t i = 0, n = p.size(); i < n; ++i) {
    Vec u = p[i] - o, v = p[(i + 1) % n] - o;
    double c = cross(u, v);
    a += c;
    cx += (u.x + v.x) * c;
    cy += (u.y + v.y) * c;
  }
  return {o.x + cx / (3 * a), o.y + cy / (3 * a)};
}

double point_seg_dist2(Vec p, Vec a, Vec b) {
  Vec ab = b - a, ap = p - a;
  double l2 = norm2(ab);
  double t = l2 > 0 ? std::clamp(dot(ap, ab) / l2, 0.0, 1.0) : 0.0;
  return norm2(ap - ab * t);
}

static int orient(Vec a, Vec b, Vec c) {
  double v = cross(b - a, c - a);
  return (v > 0) - (v < 0);
}

static bool on_segment(Vec a, Vec b, Vec p) {
  return std::min(a.x, b.x) <= p.x && p.x <= std::max(a.x, b.x) && std::min(a.y, b.y) <= p.y &&
         p.y <= std::max(a.y, b.y);
}

bool segs_intersect(Vec a, Vec b, Vec c, Vec d) {
  int o1 = orient(a, b, c), o2 = orient(a, b, d), o3 = orient(c, d, a), o4 = orient(c, d, b);
  if (o1 != o2 && o3 != o4) return true;
  if (o1 == 0 && on_segment(a, b, c)) return true;
  if (o2 == 0 && on_segment(a, b, d)) return true;
  if (o3 == 0 && on_segment(c, d, a)) return true;
  if (o4 == 0 && on_segment(c, d, b)) return true;
  return false;
}

double seg_seg_dist2(Vec a, Vec b, Vec c, Vec d) {
  if (segs_intersect(a, b, c, d)) return 0.0;
  return std::min(std::min(point_seg_dist2(a, c, d), point_seg_dist2(b, c, d)),
                  std::min(point_seg_dist2(c, a, b), point_seg_dist2(d, a, b)));
}

bool point_in_poly(Vec p, const Poly& poly) {
  bool in = false;
  for (size_t i = 0, n = poly.size(), j = n - 1; i < n; j = i++) {
    const Vec& a = poly[i];
    const Vec& b = poly[j];
    if ((a.y > p.y) != (b.y > p.y)) {
      double x = b.x + (p.y - b.y) * (a.x - b.x) / (a.y - b.y);
      if (p.x < x) in = !in;
    }
  }
  return in;
}

bool point_in_triangle(Vec p, Vec a, Vec b, Vec c) {
  double d1 = cross(b - a, p - a), d2 = cross(c - b, p - b), d3 = cross(a - c, p - c);
  bool neg = d1 < 0 || d2 < 0 || d3 < 0;
  bool pos = d1 > 0 || d2 > 0 || d3 > 0;
  return !(neg && pos);
}
