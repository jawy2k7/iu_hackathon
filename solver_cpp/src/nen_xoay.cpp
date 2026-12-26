#include "nen_xoay.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <limits>

namespace {

constexpr double kSlack = 1e-3;  // dư khe khi giải, để sai số QP không làm hỏng phép thử chính xác

struct Row {  // a.x >= b; tối đa 7 hệ số: (dx, dy, R*dtheta) của i, của j, và dP
  int i, j;   // -1 = không có
  double ai[3], aj[3], ap;
  double b, inv, lam;
};

struct Body {
  Poly pts;  // hình tròn: đúng 1 điểm (tâm)
  std::vector<Box> eb;
  Box box;
  Vec c;
  double r = 0, R = 1;
  Placed g;
};

Box seg_box(Vec p, Vec q) { return {std::min(p.x, q.x), std::min(p.y, q.y), std::max(p.x, q.x), std::max(p.y, q.y)}; }

Body make_body(const Layout& T, const Item& it) {
  const PieceType& t = T.inst().types[it.type];
  Body b;
  Placed& g = b.g;
  transform_shape(t, it.pose, g);
  b.box = g.box;
  b.c = {it.pose.x, it.pose.y};
  if (t.circle) {
    b.pts = {b.c};
    b.r = t.radius;
  } else {
    b.pts = placed_pts(g);
  }
  const size_t n = b.pts.size();
  b.eb.resize(n);
  double m = 0;
  for (size_t k = 0; k < n; ++k) {
    b.eb[k] = seg_box(b.pts[k], b.pts[k + 1 == n ? 0 : k + 1]);
    m += norm(b.pts[k] - b.c);
  }
  b.R = std::max(1.0, m / static_cast<double>(n));
  return b;
}

Vec to_seg(Vec p, Vec a, Vec b) {  // vector từ p tới điểm gần nhất trên đoạn ab
  const Vec d = b - a;
  const double l = norm2(d);
  const double t = l > 0 ? std::clamp(dot(p - a, d) / l, 0.0, 1.0) : 0.0;
  return a + d * t - p;
}

struct Problem {
  std::vector<Body> body;
  std::vector<Row> rows;
  std::vector<double> x;  // 3n + 1
  int n = 0;
  std::vector<size_t> nearb;  // đệm của pair_rows (tránh cấp phát lại)
  const std::vector<char>* fix = nullptr;

  int side(int i) const { return fix && i >= 0 ? (*fix)[i] : 0; }

  void push(Row r) {
    if (const int s = side(r.i)) {  // mảnh cố định không có biến; mảnh bên phải dời đúng bằng dP
      if (s == 2) r.ap += r.ai[0];
      r.i = -1;
    }
    if (const int s = side(r.j)) {
      if (s == 2) r.ap += r.aj[0];
      r.j = -1;
    }
    double s = r.ap * r.ap * inv_mp;
    for (int k = 0; k < 3; ++k) s += (r.i >= 0 ? r.ai[k] * r.ai[k] : 0.0) + (r.j >= 0 ? r.aj[k] * r.aj[k] : 0.0);
    if (s < 1e-12) return;
    r.inv = 1.0 / s;
    r.lam = 0;
    rows.push_back(r);
  }
  double inv_mp = 1.0;
  std::vector<Vec> nrms;  // hướng của các ràng buộc đã có giữa cặp đang xét

  // Độ dời ngắn nhất (dò 16 hướng) đưa B + o ra khỏi A; {0, 0} nếu không chồng.
  Vec escape(const Placed& a, const Placed& b, Vec o, double max_d) const {
    Placed t;
    auto hit = [&](Vec e) {
      translated(b, o.x + e.x, o.y + e.y, t);
      return conflict(a, t, 0.3 * kGap);
    };
    if (!hit({0, 0})) return {0, 0};
    double best = max_d;
    Vec out{0, 0};
    for (int k = 0; k < 16; ++k) {
      const Vec d{std::cos(k * kPi / 8), std::sin(k * kPi / 8)};
      if (hit(d * best)) continue;
      double lo = 0, hi = best;
      while (hi - lo > 0.05) {
        const double m = 0.5 * (lo + hi);
        (hit(d * m) ? lo : hi) = m;
      }
      best = hi;
      out = d * hi;
    }
    return out;
  }

  // Ràng buộc giữa thân i và thân j dịch thêm s*P theo x.
  void pair_rows(int i, int j, int s, double P, double reach, bool rot, bool repair = false) {
    const Body &A = body[i], &B = body[j];
    const double sh = s * P;
    const double G = kGap + kSlack + A.r + B.r;
    const Box bb{B.box.x0 + sh, B.box.y0, B.box.x1 + sh, B.box.y1};
    if (!boxes_overlap(inflate(A.box, kGap + reach), bb)) return;
    // Gỡ chồng: hướng gần nhất lấy ở vị trí ảo đã dời B thêm `e` cho hết chồng, còn b tính theo vị trí thật.
    const Vec e_v = repair ? escape(A.g, B.g, {sh, 0}, reach) : Vec{0, 0};
    const size_t first = rows.size();
    const size_t na = A.pts.size(), nb = B.pts.size();
    const double gr = G + reach;
    nrms.clear();
    nearb.clear();
    for (size_t v = 0; v < nb; ++v) {
      const Box e{B.eb[v].x0 + sh, B.eb[v].y0, B.eb[v].x1 + sh, B.eb[v].y1};
      if (boxes_overlap(inflate(A.box, gr), e)) nearb.push_back(v);
    }
    for (size_t u = 0; u < na; ++u) {
      const Box ea = inflate(A.eb[u], gr);
      if (!boxes_overlap(ea, bb)) continue;
      const Vec p0 = A.pts[u], p1 = A.pts[u + 1 == na ? 0 : u + 1];
      for (size_t v : nearb) {
        if (!boxes_overlap(ea, {B.eb[v].x0 + sh, B.eb[v].y0, B.eb[v].x1 + sh, B.eb[v].y1})) continue;
        const Vec o = Vec{sh, 0} + e_v;
        const Vec q0 = B.pts[v] + o, q1 = B.pts[v + 1 == nb ? 0 : v + 1] + o;
        Vec w = to_seg(p0, q0, q1);
        double d2 = norm2(w);
        auto take = [&](Vec c) {
          const double m = norm2(c);
          if (m < d2) {
            d2 = m;
            w = c;
          }
        };
        take(to_seg(p1, q0, q1));
        take(to_seg(q0, p0, p1) * -1.0);
        take(to_seg(q1, p0, p1) * -1.0);
        if (d2 >= gr * gr || d2 < 1e-12) continue;
        const Vec nrm = w * (1.0 / std::sqrt(d2));
        if (!rot) {  // chỉ dời: mọi điểm của một mảnh dời như nhau, nên mỗi hướng chỉ cần ràng buộc chặt nhất
          double sl = std::numeric_limits<double>::infinity();
          for (int a = 0; a < (na > 1 ? 2 : 1); ++a)
            for (int c = 0; c < (nb > 1 ? 2 : 1); ++c) sl = std::min(sl, dot(nrm, (c ? q1 : q0) - e_v - (a ? p1 : p0)) - G);
          if (sl > reach) continue;
          size_t k = first;
          while (k < rows.size() && dot(nrms[k - first], nrm) < 1.0 - 1e-9) ++k;
          if (k < rows.size()) {
            rows[k].b = std::max(rows[k].b, -sl);
            continue;
          }
          Row r{};
          r.i = i;
          r.j = j;
          r.ai[0] = -nrm.x;
          r.ai[1] = -nrm.y;
          r.aj[0] = nrm.x;
          r.aj[1] = nrm.y;
          r.ap = s * nrm.x;
          r.b = -sl;
          push(r);
          if (rows.size() - first > nrms.size()) nrms.push_back(nrm);
          continue;
        }
        for (int a = 0; a < (na > 1 ? 2 : 1); ++a)
          for (int c = 0; c < (nb > 1 ? 2 : 1); ++c) {
            const Vec p = a ? p1 : p0, q = c ? q1 : q0;
            const double sl = dot(nrm, q - e_v - p) - G;
            if (sl > reach) continue;
            const Vec rp = p - A.c, rq = q - o - B.c;
            Row r;
            r.i = i;
            r.j = j;
            r.ai[0] = -nrm.x;
            r.ai[1] = -nrm.y;
            r.ai[2] = rot ? -cross(rp, nrm) / A.R : 0.0;
            r.aj[0] = nrm.x;
            r.aj[1] = nrm.y;
            r.aj[2] = rot ? cross(rq, nrm) / B.R : 0.0;
            r.ap = s * nrm.x;
            r.b = -sl;
            push(r);
          }
      }
    }
  }

  // sgn * tọa độ(ax) + ap*dP >= -slack cho các đỉnh sát vách.
  void wall_rows(int i, int ax, double sgn, double lim, double ap, double reach, bool rot) {
    if (side(i)) return;
    const Body& A = body[i];
    for (const Vec& v : A.pts) {
      const double sl = sgn * ((ax ? v.y : v.x) - lim) - A.r;
      if (sl > reach) continue;
      const Vec rel = v - A.c;
      Row r{};
      r.i = i;
      r.j = -1;
      r.ai[ax] = sgn;
      r.ai[2] = rot ? sgn * (ax ? rel.x : -rel.y) / A.R : 0.0;
      r.ap = ap;
      r.b = -sl;
      push(r);
    }
  }

  // Hildreth: chiếu lần lượt, nhân tử >= 0; trả về vi phạm lớn nhất. Dừng sớm khi dP vượt `stop`.
  double solve(int sweeps, double stop) {
    double worst = 0;
    const int ip = 3 * n;
    std::vector<int> act;
    for (int k = 0; k < sweeps; ++k) {
      const bool full = k % 8 == 0;
      worst = 0;
      if (full) act.clear();
      const size_t m = full ? rows.size() : act.size();
      for (size_t z = 0; z < m; ++z) {
        const int id = full ? static_cast<int>(z) : act[z];
        Row& r = rows[id];
        double* xi = r.i >= 0 ? &x[3 * r.i] : nullptr;
        double* xj = r.j >= 0 ? &x[3 * r.j] : nullptr;
        double v = r.b - r.ap * x[ip];
        if (xi) v -= r.ai[0] * xi[0] + r.ai[1] * xi[1] + r.ai[2] * xi[2];
        if (xj) v -= r.aj[0] * xj[0] + r.aj[1] * xj[1] + r.aj[2] * xj[2];
        worst = std::max(worst, v);
        const double d = std::max(-r.lam, 1.3 * v * r.inv);
        if (full && (r.lam > 0 || v > -0.3)) act.push_back(id);
        if (d == 0.0) continue;
        r.lam += d;
        if (xi) for (int q = 0; q < 3; ++q) xi[q] += d * r.ai[q];
        if (xj) for (int q = 0; q < 3; ++q) xj[q] += d * r.aj[q];
        x[ip] += d * r.ap * inv_mp;
      }
      if (full && ((k > 8 && worst < 2e-4) || x[ip] > stop)) break;
    }
    return worst;
  }
};

}  // namespace

bool nen_xoay(Layout& T, const NenParams& np, Deadline dl, const std::vector<char>* fix) {
  if (T.items.empty() || (T.n_pairs() > 0 && np.limit <= 0)) return false;
  const Instance& inst = T.inst();
  const int n = static_cast<int>(T.items.size());
  const double cap = np.cap_deg < 45.0 ? std::max(0.0, np.cap_deg - 0.01) * kPi / 180.0 : 1e9;
  const bool rot = np.rotate && cap > 0;  // góc bị khóa: bỏ hẳn biến xoay, QP nhỏ và hội tụ nhanh hơn
  std::vector<Item> best = T.items, cur;
  const double P0 = T.strip;
  const bool dirty = T.n_pairs() > 0;
  double bestP = dirty ? np.limit : P0, tr = np.tr;
  Problem q;
  q.n = n;
  q.fix = fix;
  q.inv_mp = 1.0 / np.p_mass;
  Layout C(inst, P0);
  C.periodic = T.periodic;

  // Một QP quanh `cur`: kéo P về phía ngắn hơn `pull` mm, mỗi mảnh dịch tối đa `lim` mm.
  auto step = [&](double& P, double pull, double lim, bool repair = false) {
    const double reach = 2.0 * lim;
    q.body.clear();
    q.rows.clear();
    for (const Item& it : cur) q.body.push_back(make_body(T, it));
    for (int i = 0; i < n; ++i) {
      for (int j = i + 1; j < n; ++j)
        if (!q.side(i) || q.side(i) != q.side(j)) q.pair_rows(i, j, 0, P, reach, np.rotate, repair);
      if (T.periodic)
        for (int j = 0; j < n; ++j)
          if (j != i) {
            q.pair_rows(i, j, 1, P, reach, rot, repair);
          }
      q.wall_rows(i, 1, 1.0, 0.0, 0.0, reach, rot);
      q.wall_rows(i, 1, -1.0, inst.W, 0.0, reach, rot);
      if (!T.periodic) {
        q.wall_rows(i, 0, 1.0, 0.0, 0.0, reach, rot);
        q.wall_rows(i, 0, -1.0, P, 1.0, reach, rot);
      }
    }
    for (int i = 0; i < n; ++i) {  // vùng tin cậy và giới hạn canh sợi
      if (q.side(i)) continue;
      const PieceType& t = inst.types[cur[i].type];
      const double R = q.body[i].R;
      const double dev = signed_axis_offset(cur[i].pose.th + t.theta0);
      for (int k = 0; k < 3; ++k) {
        if (k == 2 && (!rot || t.circle)) continue;
        double lo = -lim, hi = lim;
        if (k == 2 && cap < 1.0) {
          lo = std::max(lo, std::min(0.0, (-cap - dev) * R));
          hi = std::min(hi, std::max(0.0, (cap - dev) * R));
        }
        Row r{};
        r.i = i;
        r.j = -1;
        r.ai[k] = 1.0;
        r.b = lo;
        q.push(r);
        r.ai[k] = -1.0;
        r.b = -hi;
        q.push(r);
      }
    }
    q.x.assign(3 * n + 1, 0.0);
    q.x[3 * n] = -pull;
    // Gỡ chồng: dP gần như chỉ tăng qua các lượt quét (nhánh gop-tat-ca đo 949 lượt: không ca nào vượt 0,1 mm rồi lại đạt).
    const double w = q.solve(np.sweeps, repair ? np.limit - P + 0.1 : std::numeric_limits<double>::infinity());
    for (int i = 0; i < n; ++i) {
      if (q.side(i)) {
        if (q.side(i) == 2) cur[i].pose.x += q.x[3 * n];
        continue;
      }
      cur[i].pose.x += q.x[3 * i];
      cur[i].pose.y += q.x[3 * i + 1];
      const PieceType& t = inst.types[cur[i].type];
      if (rot && !t.circle) {
        double d = q.x[3 * i + 2] / q.body[i].R;
        if (cap < 1.0) {
          const double dev = signed_axis_offset(cur[i].pose.th + t.theta0);
          d = std::clamp(d, std::min(0.0, -cap - dev), std::max(0.0, cap - dev));
        }
        cur[i].pose.th += d;
      }
    }
    P += q.x[3 * n];
    return w;
  };
  auto clean = [&](double P) {
    if (!T.periodic && np.min_strip > 0 && P < np.min_strip - 1e-9) return false;
    std::vector<Item> w = cur;
    Placed g;
    double x1 = 0;
    for (Item& it : w) {
      if (q.side(static_cast<int>(&it - w.data()))) continue;
      transform_shape(inst.types[it.type], it.pose, g);
      if (g.box.y0 < kEdge || g.box.y1 > inst.W - kEdge) return false;
      if (T.periodic) {
        if (g.box.x1 - g.box.x0 > P - kGap) return false;
        it.pose.x -= P * std::floor(g.box.x0 / P);
      } else if (g.box.x0 < kEdge) {
        return false;
      }
      x1 = std::max(x1, g.box.x1);
    }
    if (!T.periodic && x1 > P - kEdge) return false;
    C.rebuild(w, P);
    if (C.n_pairs() > 0) return false;
    best = std::move(w);
    return true;
  };

  if (dirty) {
    cur = T.items;
    double P = P0;
    bool ok = false;
    for (int k = 0; k < 20 && !ok && !dl.expired(); ++k) {
      const double w = step(P, 0.0, k < 4 ? 8.0 : 3.0, true);
      // Qua các vòng P chỉ dài thêm, nên đã vượt giới hạn là hỏng; sau 8 vòng chỉ đi tiếp nếu sắp hội tụ.
      if (P >= np.limit - 1e-3 || (k >= 7 && w > 0.1)) return false;
      ok = clean(P);
    }
    if (np.trace) std::fprintf(stderr, "  go chong: %.2f -> %.2f (limit %.2f) %s\n", P0, P, np.limit, ok ? "ok" : "hong");
    if (!ok) return false;
    bestP = P;
  }
  for (int it = 0; it < np.max_it && tr > 0.05 && !dl.expired(); ++it) {
    cur = best;
    double P = bestP;
    double w = step(P, 4.0 * tr, tr);
    bool ok = false;
    for (int k = 0; k < 4 && !ok; ++k) {
      ok = P < bestP - 1e-3 && clean(P);
      if (!ok) w = step(P, 0.0, std::min(tr, 1.0));
    }
    const double gain = ok ? bestP - P : 0.0;
    if (np.trace) std::fprintf(stderr, "  nen %d: P %.3f %s gain %.3f viol %.4f rows %zu tr %.2f\n", it, P, ok ? "ok" : "hong", gain, w, q.rows.size(), tr);
    if (ok) bestP = P;
    if (!ok) tr *= 0.4;
    else if (gain < 0.03 * tr) tr *= 0.6;
    else if (gain > 0.3 * tr) tr = std::min(tr * 1.3, 15.0);
  }
  if (!dirty && bestP >= P0 - 1e-3) return false;
  T.rebuild(best, bestP);
  return T.n_pairs() == 0;
}
