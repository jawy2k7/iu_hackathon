#include "features.hpp"

#include <algorithm>
#include <cmath>

namespace {

double hull_area(Poly p) {  // monotone chain
  if (p.size() < 3) return 0;
  std::sort(p.begin(), p.end(), [](Vec a, Vec b) { return a.x < b.x || (a.x == b.x && a.y < b.y); });
  Poly h(2 * p.size());
  size_t k = 0;
  for (size_t i = 0; i < p.size(); ++i) {
    while (k >= 2 && cross(h[k - 1] - h[k - 2], p[i] - h[k - 2]) <= 0) --k;
    h[k++] = p[i];
  }
  for (size_t i = p.size() - 1, lo = k + 1; i-- > 0;) {
    while (k >= lo && cross(h[k - 1] - h[k - 2], p[i] - h[k - 2]) <= 0) --k;
    h[k++] = p[i];
  }
  h.resize(k - 1);
  return std::fabs(signed_area(h));
}

struct Extent {
  double w, h;  // local-frame bounding box (w along the sheet length)
};

Extent extent(const PieceType& t) {
  if (t.circle) return {2 * t.radius, 2 * t.radius};
  const Box b = bounds(t.search);
  return {b.x1 - b.x0, b.y1 - b.y0};
}

double safe_div(double a, double b) { return b > 0 ? a / b : 0.0; }

}  // namespace

TypeFeatures type_features(const Instance& inst, const PieceType& t) {
  const Extent e = extent(t);
  double max_h = 0;
  for (const PieceType& o : inst.types) max_h = std::max(max_h, extent(o).h);
  const double hull = t.circle ? t.area : hull_area(t.search);
  return {
      safe_div(e.w, inst.W),
      safe_div(e.h, inst.W),
      safe_div(e.h, e.w),
      safe_div(t.area, e.w * e.h),
      safe_div(4 * kPi * t.area, t.perim * t.perim),
      safe_div(t.area, hull),
      safe_div(t.area, inst.set_area),
      static_cast<double>(t.qty),
      safe_div(t.qty * t.area, inst.set_area),
      safe_div(e.w, safe_div(inst.set_area, inst.W)),
      safe_div(e.h, max_h),
      static_cast<double>(inst.types.size()),
      static_cast<double>(inst.pieces_per_set),
      t.circle ? 1.0 : 0.0,
  };
}

InstFeatures instance_features(const Instance& inst) {
  double cnt = 0, area_w = 0, rect = 0, conv = 0, aspect = 0, max_w = 0, max_h = 0, circles = 0, verts = 0;
  double max_area = 0, sum_a = 0, sum_a2 = 0;
  for (const PieceType& t : inst.types) {
    const Extent e = extent(t);
    const double q = t.qty, a = t.area;
    cnt += q;
    area_w += q * a;
    rect += q * a * safe_div(a, e.w * e.h);
    conv += q * a * safe_div(a, t.circle ? a : hull_area(t.search));
    aspect += q * a * safe_div(e.h, e.w);
    max_w = std::max(max_w, e.w);
    max_h = std::max(max_h, e.h);
    circles += t.circle ? q : 0;
    verts += q * (t.circle ? 0.0 : static_cast<double>(t.search.size()));
    max_area = std::max(max_area, a);
    sum_a += q * a;
    sum_a2 += q * a * a;
  }
  const double mean_a = safe_div(sum_a, cnt);
  const double var_a = std::max(0.0, safe_div(sum_a2, cnt) - mean_a * mean_a);
  return {
      static_cast<double>(inst.types.size()),
      static_cast<double>(inst.pieces_per_set),
      safe_div(inst.set_area, inst.L * inst.W),
      std::floor(safe_div(inst.L * inst.W, inst.set_area)),
      safe_div(mean_a, inst.W * inst.W),
      safe_div(max_area, inst.set_area),
      safe_div(rect, area_w),
      safe_div(conv, area_w),
      safe_div(aspect, area_w),
      safe_div(max_w, inst.W),
      safe_div(max_h, inst.W),
      safe_div(circles, cnt),
      safe_div(verts, cnt),
      safe_div(std::sqrt(var_a), mean_a),
  };
}
