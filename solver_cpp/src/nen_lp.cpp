#include "nen_lp.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>

namespace {

constexpr double kSlack = 3e-4;  // dư khe khi giải, để sai số không làm hỏng phép thử chính xác

double dot(const double* a, const double* b, int n) {  // cộng theo 8 cột một để trình biên dịch gộp lệnh
  double s[8] = {};
  int k = 0;
  for (; k + 8 <= n; k += 8)
    for (int q = 0; q < 8; ++q) s[q] += a[k + q] * b[k + q];
  double all = 0;
  for (; k < n; ++k) all += a[k] * b[k];
  for (double v : s) all += v;
  return all;
}

// Tích vô hướng của R hàng a với C hàng b cùng lúc: hàng ma trận dải rất ngắn (vài chục số) nên tính từng cặp một thì phần lớn thời gian mất vào đầu đuôi vòng lặp.
template <int R, int C>
void dots(const double* const* a, const double* const* b, int n, double (*out)[3]) {
  typedef double Four __attribute__((vector_size(32)));
  Four s[R][C] = {};
  int k = 0;
  for (; k + 4 <= n; k += 4) {
    Four x[R], y[C];
    for (int r = 0; r < R; ++r) std::memcpy(&x[r], a[r] + k, sizeof(Four));
    for (int c = 0; c < C; ++c) std::memcpy(&y[c], b[c] + k, sizeof(Four));
    for (int r = 0; r < R; ++r)
      for (int c = 0; c < C; ++c) s[r][c] += x[r] * y[c];
  }
  for (int r = 0; r < R; ++r)
    for (int c = 0; c < C; ++c) {
      double v = (s[r][c][0] + s[r][c][1]) + (s[r][c][2] + s[r][c][3]);
      for (int q = k; q < n; ++q) v += a[r][q] * b[c][q];
      out[r][c] = v;
    }
}

using Dots = void (*)(const double* const*, const double* const*, int, double (*)[3]);
constexpr Dots kDots[3][3] = {{dots<1, 1>, dots<1, 2>, dots<1, 3>}, {dots<2, 1>, dots<2, 2>, dots<2, 3>}, {dots<3, 1>, dots<3, 2>, dots<3, 3>}};

constexpr double kSpare = 0.05;  // gỡ chồng: cố tách các mảnh ra thêm tới chừng này (mm)

// Quy hoạch tuyến tính nhỏ: tìm x nhỏ nhất theo cost, với các hàng a.x >= b (mỗi hàng vài hệ số) và lo <= x <= hi (lo <= 0 <= hi).
// Điểm trong kiểu Mehrotra. Ma trận A'DA được phân rã Cholesky theo đường bao: mỗi dòng chỉ giữ từ phần tử khác 0 đầu tiên.
// Biến đi theo khối `block` biến liền nhau (các biến của một mảnh), `single` biến cuối cùng đứng riêng; phân rã làm từng khối một.
class SmallLp {
 public:
  struct Row {
    int k = 0;
    int at[8];
    double c[8], b;
    void add(int v, double w) {
      if (w == 0) return;
      at[k] = v;
      c[k++] = w;
    }
  };
  std::vector<Row> rows;
  std::vector<double> lo, hi, cost, x;
  int block = 1, single = 0;  // block <= 3

  // false: ma trận hỏng, chưa hội tụ hoặc hết giờ, khi đó x không dùng được.
  bool solve(double tol, Deadline dl) {
    const int n = static_cast<int>(lo.size()), m = static_cast<int>(rows.size());
    head_.clear();  // biến đầu của từng khối
    for (int v = 0; v < n; v += v < n - single ? block : 1) head_.push_back(v);
    first_.resize(n);
    for (size_t g = 0; g < head_.size(); ++g)
      for (int v = head_[g]; v < end(g); ++v) first_[v] = head_[g];
    for (Row& r : rows) {
      for (int q = 1; q < r.k; ++q)  // sắp theo biến
        for (int t = q; t > 0 && r.at[t] < r.at[t - 1]; --t) std::swap(r.at[t], r.at[t - 1]), std::swap(r.c[t], r.c[t - 1]);
      const int least = r.k ? first_of(r.at[0]) : 0;
      for (int q = 0; q < r.k; ++q) first_[r.at[q]] = std::min(first_[r.at[q]], least);
    }
    for (size_t g = 0; g < head_.size(); ++g) {  // các dòng của một khối bắt đầu ở cùng một cột
      const int f = *std::min_element(first_.begin() + head_[g], first_.begin() + end(g));
      std::fill(first_.begin() + head_[g], first_.begin() + end(g), f);
    }
    start_.resize(static_cast<size_t>(n) + 1);
    start_[0] = 0;
    for (int v = 0; v < n; ++v) start_[v + 1] = start_[v] + (v - first_[v] + 1);
    M_.resize(start_[n]);
    x.assign(n, 0.0);
    for (auto* v : {&s_, &z_, &ds_, &dz_, &miss_}) v->resize(m);
    for (auto* v : {&sl_, &su_, &zl_, &zu_, &dx_, &g_}) v->resize(n);
    double mu = 0, worst = 0;
    const double z0 = 0.01;
    for (int r = 0; r < m; ++r) {
      s_[r] = std::max(-rows[r].b, 0.05);
      z_[r] = z0 / s_[r];
    }
    for (int v = 0; v < n; ++v) {
      sl_[v] = std::max(-lo[v], 1e-3);
      su_[v] = std::max(hi[v], 1e-3);
      zl_[v] = z0 / sl_[v];
      zu_[v] = z0 / su_[v];
    }
    const double all = m + 2.0 * n;
    for (int it = 0; it < 60; ++it) {
      if (dl.expired()) return false;
      mu = worst = 0;
      for (int r = 0; r < m; ++r) {
        mu += s_[r] * z_[r];
        miss_[r] = along(rows[r], x) - s_[r] - rows[r].b;
        worst = std::max(worst, std::fabs(miss_[r]));
      }
      for (int v = 0; v < n; ++v) mu += sl_[v] * zl_[v] + su_[v] * zu_[v];
      mu /= all;
      if (mu * all < tol && worst < 1e-5) return true;
      if (!factor()) return false;
      step(0.0, false);  // bước dự đoán
      double ap, ad;
      reach(ap, ad, 1.0);
      double after = 0;
      for (int r = 0; r < m; ++r) after += (s_[r] + ap * ds_[r]) * (z_[r] + ad * dz_[r]);
      for (int v = 0; v < n; ++v) after += (sl_[v] + ap * dsl(v)) * (zl_[v] + ad * dzl_[v]) + (su_[v] + ap * dsu(v)) * (zu_[v] + ad * dzu_[v]);
      after /= all;
      const double sigma = std::pow(after / mu, 3);
      step(sigma * mu, true);
      reach(ap, ad, 0.995);
      for (int v = 0; v < n; ++v) {
        const double a = dsl(v), b = dsu(v);
        sl_[v] += ap * a;
        su_[v] += ap * b;
        zl_[v] += ad * dzl_[v];
        zu_[v] += ad * dzu_[v];
      }
      for (int v = 0; v < n; ++v) x[v] += ap * dx_[v];
      for (int r = 0; r < m; ++r) {
        s_[r] += ap * ds_[r];
        z_[r] += ad * dz_[r];
      }
    }
    return worst < 1e-4 && mu * all < 0.1;
  }

 private:
  std::vector<int> first_, head_;
  std::vector<size_t> start_;
  std::vector<double> M_, s_, z_, ds_, dz_, miss_, sl_, su_, zl_, zu_, dzl_, dzu_, dx_, g_, sa_, za_, sla_, sua_, zla_, zua_;

  static double along(const Row& r, const std::vector<double>& y) {
    double v = 0;
    for (int q = 0; q < r.k; ++q) v += r.c[q] * y[r.at[q]];
    return v;
  }
  double dsl(int v) const { return dx_[v] + (x[v] - lo[v] - sl_[v]); }
  double dsu(int v) const { return -dx_[v] + (hi[v] - x[v] - su_[v]); }

  int end(size_t g) const { return g + 1 < head_.size() ? head_[g + 1] : static_cast<int>(lo.size()); }
  int first_of(int v) const { return v < static_cast<int>(lo.size()) - single ? v / block * block : v; }

  bool factor() {
    const int n = static_cast<int>(lo.size());
    std::fill(M_.begin(), M_.end(), 0.0);
    double* const M = M_.data();
    auto row = [&](int i) { return M + start_[i] - first_[i]; };  // row(i)[j]: dòng i cột j
    for (size_t r = 0; r < rows.size(); ++r) {
      const Row& R = rows[r];
      const double d = z_[r] / s_[r];
      for (int q = 0; q < R.k; ++q) {
        double* const to = row(R.at[q]);
        const double w = d * R.c[q];
        for (int t = 0; t <= q; ++t) to[R.at[t]] += w * R.c[t];
      }
    }
    for (int i = 0; i < n; ++i) row(i)[i] += zl_[i] / sl_[i] + zu_[i] / su_[i] + 1e-12;
    double D[3][3];
    for (size_t g = 0; g < head_.size(); ++g) {
      const int i0 = head_[g], ni = end(g) - i0, fi = first_[i0];
      double *L[3], *K[3];
      const double *a[3], *b[3];
      for (int r = 0; r < ni; ++r) L[r] = row(i0 + r);
      size_t h = static_cast<size_t>(std::lower_bound(head_.begin(), head_.end(), fi) - head_.begin());
      for (; h <= g; ++h) {  // khối h của các dòng này, từ trái sang; cuối cùng là khối trên đường chéo
        const int j0 = head_[h], nj = end(h) - j0, f = std::max(fi, first_[j0]);
        for (int c = 0; c < nj; ++c) K[c] = row(j0 + c), b[c] = K[c] + f;
        for (int r = 0; r < ni; ++r) a[r] = L[r] + f;
        kDots[ni - 1][nj - 1](a, b, j0 - f, D);
        for (int r = 0; r < ni; ++r)
          for (int c = 0; c < (h == g ? r + 1 : nj); ++c) {
            double v = L[r][j0 + c] - D[r][c];
            for (int t = 0; t < c; ++t) v -= L[r][j0 + t] * K[c][j0 + t];
            if (h == g && c == r) {
              if (!(v > 0)) return false;
              v = 1.0 / std::sqrt(v);  // đường chéo giữ sẵn nghịch đảo
            } else {
              v *= K[c][j0 + c];
            }
            L[r][j0 + c] = v;
          }
      }
    }
    return true;
  }

  // Giải một hướng đi; fix: thêm phần sửa bậc hai từ bước dự đoán trước đó.
  void step(double target, bool fix) {
    const int n = static_cast<int>(lo.size()), m = static_cast<int>(rows.size());
    if (fix) {
      sa_ = ds_, za_ = dz_, zla_ = dzl_, zua_ = dzu_;
      sla_.resize(n), sua_.resize(n);
      for (int v = 0; v < n; ++v) sla_[v] = dsl(v), sua_[v] = dsu(v);
    }
    dzl_.resize(n), dzu_.resize(n);
    // A'z + zl - zu = c; đặt g = A'[(rc - z*rp)/s] - rd
    for (int v = 0; v < n; ++v) g_[v] = -cost[v];
    for (int r = 0; r < m; ++r) {
      const double rc = target - s_[r] * z_[r] - (fix ? sa_[r] * za_[r] : 0.0);
      const double w = z_[r] + (rc - z_[r] * miss_[r]) / s_[r];
      for (int q = 0; q < rows[r].k; ++q) g_[rows[r].at[q]] += rows[r].c[q] * w;
    }
    for (int v = 0; v < n; ++v) {
      const double pl = x[v] - lo[v] - sl_[v], pu = hi[v] - x[v] - su_[v];
      const double cl = target - sl_[v] * zl_[v] - (fix ? sla_[v] * zla_[v] : 0.0), cu = target - su_[v] * zu_[v] - (fix ? sua_[v] * zua_[v] : 0.0);
      g_[v] += zl_[v] + (cl - zl_[v] * pl) / sl_[v] - zu_[v] - (cu - zu_[v] * pu) / su_[v];
    }
    const double* const M = M_.data();
    for (int i = 0; i < n; ++i) {
      const int f = first_[i];
      dx_[i] = (g_[i] - dot(M + start_[i], dx_.data() + f, i - f)) * M[start_[i] + (i - f)];
    }
    for (int i = n - 1; i >= 0; --i) {
      const int f = first_[i];
      const double v = dx_[i] *= M[start_[i] + (i - f)];
      const double* const Li = M + start_[i];
      for (int j = f; j < i; ++j) dx_[j] -= v * Li[j - f];
    }
    for (int r = 0; r < m; ++r) {
      const double rc = target - s_[r] * z_[r] - (fix ? sa_[r] * za_[r] : 0.0);
      ds_[r] = along(rows[r], dx_) + miss_[r];
      dz_[r] = (rc - z_[r] * ds_[r]) / s_[r];
    }
    for (int v = 0; v < n; ++v) {
      const double cl = target - sl_[v] * zl_[v] - (fix ? sla_[v] * zla_[v] : 0.0), cu = target - su_[v] * zu_[v] - (fix ? sua_[v] * zua_[v] : 0.0);
      dzl_[v] = (cl - zl_[v] * dsl(v)) / sl_[v];
      dzu_[v] = (cu - zu_[v] * dsu(v)) / su_[v];
    }
  }

  void reach(double& ap, double& ad, double part) const {
    double p = 1e30, d = 1e30;
    auto cut = [](double v, double dv, double& a) {
      if (dv < 0) a = std::min(a, -v / dv);
    };
    for (size_t r = 0; r < rows.size(); ++r) cut(s_[r], ds_[r], p), cut(z_[r], dz_[r], d);
    for (int v = 0; v < static_cast<int>(lo.size()); ++v) cut(sl_[v], dsl(v), p), cut(su_[v], dsu(v), p), cut(zl_[v], dzl_[v], d), cut(zu_[v], dzu_[v], d);
    ap = std::min(1.0, part * p);
    ad = std::min(1.0, part * d);
  }
};

struct Body {
  Placed g;
  Poly pts;  // hình tròn: đúng 1 điểm (tâm)
  std::vector<Box> eb;
  Box box;
  Vec c;
  double r = 0, R = 1;
};

Box seg_box(Vec p, Vec q) { return {std::min(p.x, q.x), std::min(p.y, q.y), std::max(p.x, q.x), std::max(p.y, q.y)}; }

void make_body(const Instance& inst, const Item& it, Body& b) {
  const PieceType& t = inst.types[it.type];
  transform_shape(t, it.pose, b.g);
  b.box = b.g.box;
  b.c = {it.pose.x, it.pose.y};
  b.r = t.circle ? t.radius : 0;
  if (t.circle) b.pts = {b.c};
  else b.pts = placed_pts(b.g);
  const size_t n = b.pts.size();
  b.eb.resize(n);
  b.R = 1;  // biến xoay tính bằng mm ở đỉnh xa tâm nhất, nên không đỉnh nào đi quá bước cho phép
  for (size_t k = 0; k < n; ++k) {
    b.eb[k] = seg_box(b.pts[k], b.pts[k + 1 == n ? 0 : k + 1]);
    b.R = std::max(b.R, norm(b.pts[k] - b.c));
  }
}

Vec to_seg(Vec p, Vec a, Vec b) {  // vector từ p tới điểm gần nhất trên đoạn ab
  const Vec d = b - a;
  const double l = norm2(d);
  const double t = l > 0 ? std::clamp(dot(p - a, d) / l, 0.0, 1.0) : 0.0;
  return a + d * t - p;
}

// Độ dời ngắn nhất (dò 16 hướng, tối đa most) đưa b ra khỏi a; {0, 0} nếu hai hình không cắt nhau.
Vec escape(const Placed& a, const Placed& b, double most) {
  Placed t;
  auto hit = [&](Vec e) {
    translated(b, e.x, e.y, t);
    return conflict(a, t, 0.3 * kGap);
  };
  if (!hit({0, 0})) return {0, 0};
  Vec out{0, 0};
  for (int k = 0; k < 16; ++k) {
    const Vec d{std::cos(k * kPi / 8), std::sin(k * kPi / 8)};
    if (hit(d * most)) continue;
    double lo = 0, hi = most;
    while (hi - lo > 0.05) {
      const double m = 0.5 * (lo + hi);
      (hit(d * m) ? lo : hi) = m;
    }
    most = hi;
    out = d * hi;
  }
  return out;
}

struct Near {  // hai cạnh gần nhau
  double d;
  size_t u, v;
  Vec n;  // hướng từ cạnh của A tới cạnh của B
};

struct Wall {  // đường ngăn hướng n giữa hai mảnh
  struct Touch { size_t a, b; double s, ta, tb; };  // đỉnh a của mảnh này, đỉnh b của mảnh kia, còn cách nhau thừa s theo hướng ngăn; tay đòn
  Vec n;
  double least;
  std::vector<Touch> at;  // chỉ dùng khi có xoay
};

// Bài toán tuyến tính quanh bản vẽ `cur`, dài P: biến là độ dời (và xoay) của các mảnh sắp theo chiều dài, rồi P.
// Khi gỡ chồng có thêm biến cuối là độ nới chung của mọi khe, và bài toán tìm độ nới nhỏ nhất thay cho P.
class Step {
 public:
  Step(const Instance& inst, const NenLpParams& np)
      : inst_(inst), rotate_(np.rotate), dof_(np.rotate ? 3 : 2),
        cap_(np.cap_deg < 45.0 ? std::max(0.0, np.cap_deg - 0.01) * kPi / 180.0 : 1e9) {}

  double far = 0;    // mảnh dời xa nhất ở bước vừa giải (mm)
  double loose = 0;  // gỡ chồng: các khe còn thiếu nhiều nhất chừng này (mm)

  enum Mode { kClean, kNearly, kApart };  // cur đang sạch; còn chồng rất nhẹ; phải gỡ chồng

  // Giải một bước: mỗi mảnh đi tối đa tr mỗi trục, P đổi trong [lo, hi]. true: đã dời `cur` và P.
  bool solve(std::vector<Item>& cur, double& P, double tr, double lo, double hi, Mode mode, Deadline dl) {
    const int n = static_cast<int>(cur.size());
    tr_ = tr;
    apart_ = mode == kApart;
    least_ = mode == kClean ? 1e-6 : -1e30;  // bản sạch: đứng yên luôn là một lời giải, kể cả khi các mảnh kê kín khổ vải
    body_.resize(static_cast<size_t>(n));
    var_.assign(static_cast<size_t>(n), -1);
    order_.resize(static_cast<size_t>(n));
    for (int i = 0; i < n; ++i) {
      make_body(inst_, cur[i], body_[i]);
      order_[i] = i;
    }
    std::sort(order_.begin(), order_.end(), [&](int a, int b) { return body_[a].box.x0 + body_[a].box.x1 < body_[b].box.x0 + body_[b].box.x1; });
    for (size_t k = 0; k < order_.size(); ++k) var_[order_[k]] = dof_ * static_cast<int>(k);
    vP_ = dof_ * n;
    const size_t all = static_cast<size_t>(vP_) + 1 + apart_;
    lp_.rows.clear();
    lp_.block = dof_;
    lp_.single = static_cast<int>(all) - vP_;
    lp_.lo.assign(all, -tr);
    lp_.hi.assign(all, tr);
    lp_.cost.assign(all, 0.0);
    lp_.lo[vP_] = lo;
    lp_.hi[vP_] = hi;
    lp_.cost[all - 1] = 1;
    if (apart_) lp_.lo[vP_ + 1] = -kSpare, lp_.hi[vP_ + 1] = 50;
    for (int i = 0; i < n; ++i) {
      for (int j = i + 1; j < n; ++j) pair(i, j);
      walls(i, P);
      if (!rotate_) continue;
      const PieceType& t = inst_.types[cur[i].type];
      const double R = body_[i].R, dev = signed_axis_offset(cur[i].pose.th + t.theta0);
      const size_t v = static_cast<size_t>(var_[i]) + 2;
      // Mảnh đã chạm trần thì cận phải đúng bằng 0: chừa 0,001 mm mỗi vòng là mảnh nhỏ nhích dần quá 8 độ sau vài chục vòng.
      lp_.lo[v] = t.circle ? -1e-3 : std::max(-tr, std::min(0.0, (-cap_ - dev) * R));
      lp_.hi[v] = t.circle ? 1e-3 : std::min(tr, std::max(0.0, (cap_ - dev) * R));
      if (lp_.hi[v] - lp_.lo[v] < 1e-4) lp_.lo[v] = -5e-5, lp_.hi[v] = 5e-5;  // không cho xoay (trần 0 độ): bộ giải cần khoảng có ruột
    }
    if (!lp_.solve(1e-3, dl)) return false;
    const std::vector<double>& x = lp_.x;
    far = 0;
    for (int v = 0; v < vP_; ++v) {
      if (!(std::fabs(x[v]) <= tr + 1e-3)) return false;  // kể cả NaN
      far = std::max(far, std::fabs(x[v]));
    }
    if (!(x[vP_] >= lo - 1e-3 && x[vP_] <= hi + 1e-3)) return false;
    loose = apart_ ? x[vP_ + 1] : 0;
    for (int i = 0; i < n; ++i) {
      Pose& p = cur[i].pose;
      p.x += x[var_[i]];
      p.y += x[var_[i] + 1];
      if (rotate_ && !inst_.types[cur[i].type].circle) p.th += x[var_[i] + 2] / body_[i].R;
    }
    P += x[vP_];
    return true;
  }

 private:
  const Instance& inst_;
  const bool rotate_;
  const int dof_;
  const double cap_;
  double tr_ = 0, least_ = 0;
  bool apart_ = false;
  int vP_ = 0;
  SmallLp lp_;
  std::vector<Body> body_;
  std::vector<int> order_, var_;  // các mảnh theo chiều dài vải; biến đầu tiên của từng mảnh
  std::vector<Near> near_;
  std::vector<Wall> wall_;
  std::vector<size_t> close_;

  // Hai mảnh i, j không được lại gần nhau quá theo hướng n: còn thừa `slack`, tay đòn ta, tb.
  void push(int i, int j, Vec n, double slack, double ta, double tb) {
    SmallLp::Row r;
    r.add(var_[i], -n.x), r.add(var_[i] + 1, -n.y);
    r.add(var_[j], n.x), r.add(var_[j] + 1, n.y);
    if (rotate_) r.add(var_[i] + 2, -ta), r.add(var_[j] + 2, tb);
    if (apart_) r.add(vP_ + 1, 1);
    r.b = -std::max(slack, least_);
    lp_.rows.push_back(r);
  }

  void pair(int i, int j) {
    const Body &A = body_[i], &B = body_[j];
    // Trong một bước, hai mảnh lại gần nhau nhiều nhất chừng này: mỗi mảnh dời tr theo x, tr theo y, và đỉnh xa nhất xoay đi tr.
    const double G = kGap + kSlack + A.r + B.r, gr = G + (rotate_ ? 4.83 : 2.83) * tr_;
    Vec o{0, 0};  // B được dời thêm chừng này khi tìm hướng ngăn
    auto moved = [&](const Box& b) { return Box{b.x0 + o.x, b.y0 + o.y, b.x1 + o.x, b.y1 + o.y}; };
    if (!boxes_overlap(inflate(A.box, gr), B.box)) return;
    if (boxes_overlap(A.box, B.box)) o = escape(A.g, B.g, 2 * gr);  // đang cắt nhau: hướng ngăn lấy ở chỗ đã dời B ra ngoài
    near_.clear();
    close_.clear();
    const size_t na = A.pts.size(), nb = B.pts.size();
    const Box ia = inflate(A.box, gr), bb = moved(B.box);
    for (size_t v = 0; v < nb; ++v)
      if (boxes_overlap(ia, moved(B.eb[v]))) close_.push_back(v);
    for (size_t u = 0; u < na; ++u) {
      const Box ea = inflate(A.eb[u], gr);
      if (!boxes_overlap(ea, bb)) continue;
      const Vec p0 = A.pts[u], p1 = A.pts[u + 1 == na ? 0 : u + 1];
      for (size_t v : close_) {
        if (!boxes_overlap(ea, moved(B.eb[v]))) continue;
        const Vec q0 = B.pts[v] + o, q1 = B.pts[v + 1 == nb ? 0 : v + 1] + o;
        Vec w = to_seg(p0, q0, q1);
        double d2 = norm2(w);
        for (Vec c : {to_seg(p1, q0, q1), to_seg(q0, p0, p1) * -1.0, to_seg(q1, p0, p1) * -1.0})
          if (norm2(c) < d2) d2 = norm2(c), w = c;
        if (d2 >= gr * gr || d2 < 1e-12) continue;
        const double d = std::sqrt(d2);
        near_.push_back({d, u, v, w * (1.0 / d)});
      }
    }
    // Mỗi cặp cạnh cần một đường ngăn. Cặp gần nhất chọn trước; cặp sau dùng lại hướng đã có nếu hướng đó cũng ngăn được nó,
    // nhờ vậy mảnh vẫn trượt được qua góc của mảnh bên cạnh.
    std::sort(near_.begin(), near_.end(), [](const Near& a, const Near& b) { return a.d < b.d; });
    wall_.clear();
    for (const Near& e : near_) {
      const size_t us[2] = {e.u, e.u + 1 == na ? 0 : e.u + 1}, vs[2] = {e.v, e.v + 1 == nb ? 0 : e.v + 1};
      size_t pick = wall_.size();
      double most = -1e-9;
      for (size_t k = 0; k < wall_.size(); ++k) {
        double least = 1e30;
        for (size_t a : us)
          for (size_t b : vs) least = std::min(least, dot(wall_[k].n, B.pts[b] + o - A.pts[a]) - G);
        if (least > most) most = least, pick = k;
      }
      if (pick == wall_.size()) {
        wall_.push_back({e.n, 1e30, {}});
        most = e.d - G;
      }
      Wall& w = wall_[pick];
      w.least = std::min(w.least, most);
      if (!rotate_) continue;
      for (size_t a : us)
        for (size_t b : vs) {
          const double slack = dot(w.n, B.pts[b] + o - A.pts[a]) - G;
          const double ta = cross(A.pts[a] - A.c, w.n) / A.R, tb = cross(B.pts[b] - B.c, w.n) / B.R;
          if (slack < tr_ * (2 * (std::fabs(w.n.x) + std::fabs(w.n.y)) + std::fabs(ta) + std::fabs(tb)) &&
              std::none_of(w.at.begin(), w.at.end(), [&](const Wall::Touch& c) { return c.a == a && c.b == b; }))
            w.at.push_back({a, b, slack, ta, tb});
        }
    }
    for (Wall& w : wall_) {
      const double back = dot(w.n, o);  // khe thật tính ở chỗ chưa dời ra
      if (!rotate_) {
        if (w.least < 2 * tr_ * (std::fabs(w.n.x) + std::fabs(w.n.y))) push(i, j, w.n, w.least - back, 0, 0);
        continue;
      }
      // Mỗi mảnh xoay không quá tr_ nên cặp đỉnh nào chắc chắn còn xa hơn một cặp khác của cùng đường ngăn thì thừa: bỏ được hơn nửa số hàng.
      std::sort(w.at.begin(), w.at.end(), [](const Wall::Touch& x, const Wall::Touch& y) { return x.s < y.s; });
      size_t kept = 0;
      for (size_t q = 0; q < w.at.size(); ++q) {
        const Wall::Touch c = w.at[q];
        if (std::any_of(w.at.begin(), w.at.begin() + static_cast<long>(kept), [&](const Wall::Touch& k) {
              return c.s - k.s >= tr_ * (std::fabs(c.ta - k.ta) + std::fabs(c.tb - k.tb));
            }))
          continue;
        w.at[kept++] = c;
        push(i, j, w.n, c.s - back, c.ta, c.tb);
      }
    }
  }

  void walls(int i, double P) {
    const Body& A = body_[i];
    auto one = [&](int ax, double sgn, double lim, double p, Vec v) {
      const double slack = sgn * ((ax ? v.y : v.x) - lim) - A.r - kEdge - 1e-5;
      if (slack > (rotate_ ? 2.42 : 1.42) * tr_ - 8 * tr_ * std::min(0.0, -p)) return;
      const Vec rel = v - A.c;
      SmallLp::Row r;
      r.add(var_[i] + ax, sgn);
      if (rotate_) r.add(var_[i] + 2, sgn * (ax ? rel.x : -rel.y) / A.R);
      r.add(vP_, p);
      if (apart_) r.add(vP_ + 1, 1);
      r.b = -std::max(slack, std::min(0.0, least_));
      lp_.rows.push_back(r);
    };
    auto wall = [&](int ax, double sgn, double lim, double p) {
      if (rotate_ || A.r > 0) for (const Vec& v : A.pts) one(ax, sgn, lim, p, v);
      else one(ax, sgn, lim, p, {sgn > 0 ? A.box.x0 : A.box.x1, sgn > 0 ? A.box.y0 : A.box.y1});
    };
    wall(1, 1, 0, 0);
    wall(1, -1, inst_.W, 0);
    wall(0, 1, 0, 0);
    wall(0, -1, P, 1);
  }
};

}  // namespace

bool nen_lp(Layout& T, const NenLpParams& np, Deadline dl) {
  const bool dirty = T.n_pairs() > 0;
  if (T.items.empty() || T.periodic || (dirty && np.limit <= 0)) return false;
  const Instance& inst = T.inst();
  const double P0 = T.strip;
  // best: bản sạch ngắn nhất, dài len. cur: bản đang đi, được phép còn chồng rất nhẹ (sai số bậc hai của phép xoay), vòng sau gỡ tiếp.
  std::vector<Item> best = T.items, cur = best;
  const double most = np.rotate ? np.tr : 2 * np.tr;  // chỉ dời thì đường ngăn vẫn đúng dù dời xa, nên cho bước dài hơn
  double len = dirty ? np.limit : P0, now = P0, tr = dirty ? 8.0 : most;
  bool have = !dirty;
  Step step(inst, np);
  Layout C(inst, P0);
  Placed g;
  auto clean = [&] {  // cur sạch và ngắn hơn len: ghi vào best
    if (now > len - 1e-4) return false;
    double x1 = 0;
    for (const Item& it : cur) {
      transform_shape(inst.types[it.type], it.pose, g);
      if (g.box.y0 < kEdge || g.box.y1 > inst.W - kEdge || g.box.x0 < kEdge) return false;
      x1 = std::max(x1, g.box.x1);
    }
    now = x1 + kEdge;
    if (now > len - 1e-4) return false;
    C.rebuild(cur, now);
    if (C.n_pairs() > 0) return false;
    best = cur;
    len = now;
    return true;
  };
  int weak = 0, bad = 0;  // số vòng liền nhau rút được quá ít / còn chồng
  for (int it = 0; it < np.max_it && !dl.expired() && !(have && np.goal > 0 && len <= np.goal); ++it) {
    const double was = now;
    const bool ok = have ? step.solve(cur, now, tr, -8.0 * tr, 0.5 + 2.0 * std::max(0.0, len - now), bad ? Step::kNearly : Step::kClean, dl)
                         : step.solve(cur, now, tr, 0.0, std::max(1e-3, len - now), Step::kApart, dl);
    if (!have) {  // còn gỡ chồng
      if (!ok || it >= 19 || (it >= 7 && step.loose > 0.1)) return false;
      have = clean();
      tr = have ? most : it < 3 ? 8.0 : 3.0;
      continue;
    }
    const bool good = ok && clean();
    if (!ok || (!good && ++bad >= 4)) {  // hỏng hoặc mãi không sạch: quay về bản sạch, đi bước ngắn hơn
      cur = best;
      now = len;
      bad = 0;
      tr *= 0.3;
    } else if (!good) {
      tr = std::max(0.5, 0.5 * tr);
    } else {
      bad = 0;
      tr = std::clamp(3.0 * step.far, 0.3, std::min(most, 1.5 * tr));
    }
    weak = was - now < np.enough ? weak + 1 : 0;
    if (weak >= 3 || tr < 0.1) break;
  }
  if (!have || (!dirty && len >= P0 - 1e-4)) return false;
  T.rebuild(best, len);
  return T.n_pairs() == 0;
}
