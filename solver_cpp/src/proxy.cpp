// Fast SIMD-friendly smooth pole overlap proxy (compiled with -ffast-math in build.sh).
// Used ONLY as a smooth heuristic penalty in GLS; exact conflict() and finalize() stay strict IEEE-754.
#include "layout.hpp"

#include <algorithm>
#include <cmath>

double overlap_proxy(const Placed& a, const Placed& b, double g, double limit) {
  if (a.tmpl && b.tmpl && a.tmpl->n_poles > 0 && b.tmpl->n_poles > 0) {
    const int na = a.tmpl->n_poles, nb = b.tmpl->n_poles;
    const float gf = static_cast<float>(g);
    const float lim = static_cast<float>(std::min(limit, 1e30));
    const float dox = static_cast<float>(a.ox - b.ox);
    const float doy = static_cast<float>(a.oy - b.oy);
    const float* __restrict axp = a.tmpl->px;
    const float* __restrict ayp = a.tmpl->py;
    const float* __restrict arp = a.tmpl->pr;
    const float* __restrict bxp = b.tmpl->px;
    const float* __restrict byp = b.tmpl->py;
    const float* __restrict brp = b.tmpl->pr;
    float total = 0.0f;
    for (int i = 0; i < na; ++i) {
      const float ax = axp[i] + dox, ay = ayp[i] + doy, ar0 = arp[i];
      const float arg = ar0 + gf;
      float sum = 0.0f;
      for (int j = 0; j < nb; ++j) {
        const float dx = ax - bxp[j];
        const float dy = ay - byp[j];
        const float br = brp[j];
        const float pd = arg + br - std::sqrt(dx * dx + dy * dy);
        const float m = ar0 < br ? ar0 : br;
        const float eps = 0.05f * m > 0.5f ? 0.05f * m : 0.5f;
        const float v = pd >= eps ? pd : (eps * eps) / (2.0f * eps - pd);
        sum += v * m;
      }
      total += sum;
      if (total > lim) return static_cast<double>(total);
    }
    return static_cast<double>(total);
  }
  const auto& ap = a.tmpl ? a.tmpl->poles : a.poles;
  const auto& bp = b.tmpl ? b.tmpl->poles : b.poles;
  if (ap.empty() || bp.empty()) return 0.0;
  const double dox = a.ox - b.ox, doy = a.oy - b.oy;
  double total = 0.0;
  for (const Pole& pa : ap) {
    const Vec ac{pa.c.x + dox, pa.c.y + doy};
    for (const Pole& pb : bp) {
      const double pd = pa.r + pb.r + g - norm(ac - pb.c);
      const double m = std::min(pa.r, pb.r);
      const double eps = std::max(0.5, 0.05 * m);
      total += m * (pd >= eps ? pd : eps * eps / (2.0 * eps - pd));
    }
    if (total > limit) return total;
  }
  return total;
}

// Như overlap_proxy(a, b) không giới hạn, cho n vị trí của b cách đều trên một hàng ngang: (tx + k * step, ty), a ở gốc.
// Vòng trong chạy theo vị trí nên véc-tơ hóa trọn vẹn. out phải chứa được n làm tròn lên bội số 8.
void overlap_proxy_row(const AxisTemplate& a, const AxisTemplate& b, double g, double tx, double ty, double step, int n, float* out) {
  if (a.n_poles <= 0 || b.n_poles <= 0) {
    Placed pa, pb;
    pa.tmpl = &a;
    pb.tmpl = &b;
    pb.oy = ty;
    for (int k = 0; k < n; ++k) {
      pb.ox = tx + k * step;
      out[k] = static_cast<float>(overlap_proxy(pa, pb, g));
    }
    return;
  }
  constexpr int kMax = 264;
  const int m = std::min(kMax, (n + 7) / 8 * 8);
  alignas(32) float at[kMax], sum[kMax];
  for (int k = 0; k < m; ++k) {
    at[k] = static_cast<float>(k * step);
    sum[k] = 0.0f;
  }
  const float ftx = static_cast<float>(tx), fty = static_cast<float>(ty), gf = static_cast<float>(g);
  for (int i = 0; i < a.n_poles; ++i)
    for (int j = 0; j < b.n_poles; ++j) {
      const float x = a.px[i] - ftx - b.px[j], y = a.py[i] - fty - b.py[j], y2 = y * y;
      const float reach = a.pr[i] + b.pr[j] + gf, r = std::min(a.pr[i], b.pr[j]);
      const float eps = std::max(0.05f * r, 0.5f), e2 = eps * eps, twice = 2.0f * eps;
      for (int k = 0; k < m; ++k) {
        const float dx = x - at[k], pd = reach - std::sqrt(dx * dx + y2);
        sum[k] += r * (pd >= eps ? pd : e2 / (twice - pd));
      }
    }
  for (int k = 0; k < n; ++k) out[k] = sum[k];
}
