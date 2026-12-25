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
