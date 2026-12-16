// 2D vector primitives and exact (double precision) polygon predicates.
#pragma once
#include <algorithm>
#include <cmath>
#include <vector>

constexpr double kPi = 3.14159265358979323846;

struct Vec {
  double x = 0, y = 0;
};
inline Vec operator+(Vec a, Vec b) { return {a.x + b.x, a.y + b.y}; }
inline Vec operator-(Vec a, Vec b) { return {a.x - b.x, a.y - b.y}; }
inline Vec operator*(Vec a, double k) { return {a.x * k, a.y * k}; }
inline double dot(Vec a, Vec b) { return a.x * b.x + a.y * b.y; }
inline double cross(Vec a, Vec b) { return a.x * b.y - a.y * b.x; }
inline double norm2(Vec a) { return dot(a, a); }
inline double norm(Vec a) { return std::sqrt(norm2(a)); }
inline Vec rotate(Vec p, double c, double s) { return {c * p.x - s * p.y, s * p.x + c * p.y}; }

using Poly = std::vector<Vec>;

struct Box {
  double x0, y0, x1, y1;
};
inline Box inflate(const Box& b, double m) { return {b.x0 - m, b.y0 - m, b.x1 + m, b.y1 + m}; }
inline bool boxes_overlap(const Box& a, const Box& b) {
  return a.x0 <= b.x1 && b.x0 <= a.x1 && a.y0 <= b.y1 && b.y0 <= a.y1;
}
inline bool box_inside(const Box& in, const Box& out) {
  return in.x0 >= out.x0 && in.x1 <= out.x1 && in.y0 >= out.y0 && in.y1 <= out.y1;
}

Box bounds(const Poly& p);
double signed_area(const Poly& p);
double perimeter(const Poly& p);
Vec area_centroid(const Poly& p);
double point_seg_dist2(Vec p, Vec a, Vec b);
bool segs_intersect(Vec a, Vec b, Vec c, Vec d);  // closed segments, touching counts
double seg_seg_dist2(Vec a, Vec b, Vec c, Vec d);
bool point_in_poly(Vec p, const Poly& poly);  // crossing rule; orientation-agnostic
bool point_in_triangle(Vec p, Vec a, Vec b, Vec c);  // closed triangle

// Division-free exact test: point-to-segment squared distance < g2 (requires g2 > 0).
inline bool point_seg_dist2_lt(Vec p, Vec a, Vec b, Vec ab, double l2_ab, double g2) {
  const Vec ap = p - a;
  const double proj = dot(ap, ab);
  if (proj <= 0.0) return norm2(ap) < g2;
  if (proj >= l2_ab) return norm2(p - b) < g2;
  const double cr = cross(ap, ab);
  return cr * cr < g2 * l2_ab;
}

// Fast exact early-exit test: seg_seg_dist2(a, b, c, d) < g2 (requires g2 > 0).
inline bool seg_seg_dist2_lt(Vec a, Vec b, Vec c, Vec d, double g2) {
  const Vec ab = b - a;
  const Vec cd = d - c;
  const double c1 = cross(ab, c - a), c2 = cross(ab, d - a);
  if ((c1 > 0.0 && c2 < 0.0) || (c1 < 0.0 && c2 > 0.0)) {
    const double c3 = cross(cd, a - c), c4 = cross(cd, b - c);
    if ((c3 > 0.0 && c4 < 0.0) || (c3 < 0.0 && c4 > 0.0)) return true;
  }
  const double l2_ab = norm2(ab);
  if (point_seg_dist2_lt(c, a, b, ab, l2_ab, g2)) return true;
  if (point_seg_dist2_lt(d, a, b, ab, l2_ab, g2)) return true;
  const double l2_cd = norm2(cd);
  if (point_seg_dist2_lt(a, c, d, cd, l2_cd, g2)) return true;
  return point_seg_dist2_lt(b, c, d, cd, l2_cd, g2);
}
