// Lõi giác sơ đồ: tối thiểu chiều dài với khổ vải cố định, mỗi chi tiết chỉ ở 0° hoặc 180°.
//
// Cách làm (tìm kiếm cục bộ có dẫn hướng, cùng họ với bài báo sparrow, arXiv 2509.13329):
//   1. Xếp ban đầu từng chi tiết từ lớn tới nhỏ.
//   2. Rút ngắn tấm vải một chút, làm vài chi tiết chồng nhau, rồi gỡ: dời từng chi tiết tới chỗ ít chồng nhất.
//      Cặp nào chồng dai thì tăng trọng số, nên lời giải thoát được khỏi chỗ kẹt.
//   3. Gỡ được thì rút tiếp. Không gỡ được thì tráo hai chi tiết lớn rồi thử lại.
//   4. Phần thời gian cuối ép bản tốt nhất bằng các bước rút nhỏ dần.
//
// Vào: tệp văn bản (xem read_problem). Ra: mỗi bản tốt hơn là một dòng "B dài x y r x y r ...", x y là vectơ dời T của đề.
#include <immintrin.h>

#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <memory>
#include <numeric>
#include <random>
#include <string>

#include "geometry.hpp"

using namespace geo;
using Clock = std::chrono::steady_clock;

namespace {

constexpr double kGuard = 0.002;  // mm, nới NFP để nghiệm "hết chồng" thật sự không chạm lấn
constexpr float kEps = 0.0015f;   // mm, độ lún coi như bằng 0 (nhỏ hơn kGuard)

struct Rng {
  uint64_t s;
  explicit Rng(uint64_t seed) : s(seed * 0x9E3779B97F4A7C15ULL + 0x1234567) {}
  uint64_t next() {
    s ^= s << 13, s ^= s >> 7, s ^= s << 17;
    return s;
  }
  double uni() { return (next() >> 11) * (1.0 / 9007199254740992.0); }
  double uni(double a, double b) { return a + (b - a) * uni(); }
  int below(int n) { return (int)(next() % (uint64_t)n); }
};

enum Mode { kOneWay = 0, kSetWay = 1, kFree = 2 };

struct Type {
  Ring ring;                // đã làm sạch, tâm hộp bao ở gốc
  Vec center;               // tâm hộp bao trong tọa độ rập
  std::vector<Ring> parts;  // các phần lồi của hình đúng
  std::vector<Ring> rough;  // các phần lồi của hình đã lấp chỗ lõm nông, dùng khi khám phá cho nhanh
  double hw, hh, area;
  bool symmetric = false;   // xoay 180° ra chính nó
};

struct ItemSpec {
  int type, set, size;
  bool locked;
  int pin;    // -1: tự chọn, 0 hoặc 1: ghim góc
  bool has0;  // có vị trí ban đầu
  double x, y;
  int r;
};

struct Problem {
  double W, margin, gap, time, start_len;
  int mode;
  uint64_t seed;
  std::vector<Type> types;
  std::vector<ItemSpec> items;
  int nsets = 0;
};

// NFP của một cặp loại chi tiết: danh sách đa giác lồi, mỗi cạnh là một nửa mặt phẳng, xếp theo khối 8 để dùng AVX2.
struct PairNfp {
  struct Poly {
    float x0, y0, x1, y1;
    int first, blocks;
  };
  float x0 = 1e9f, y0 = 1e9f, x1 = -1e9f, y1 = -1e9f;
  std::vector<Poly> polys;
  std::vector<float> data;  // mỗi khối: 8 nx, 8 ny, 8 c

  void build(const std::vector<Ring>& A, const std::vector<Ring>& B, double gap) {
    for (const Ring& a : A)
      for (const Ring& b : B) {
        const auto h = nfp_convex(a, b, gap);
        const Box ba = box_of(a), bb = box_of(b);
        Poly p;
        p.x0 = float(ba.x0 - bb.x1 - gap), p.x1 = float(ba.x1 - bb.x0 + gap);
        p.y0 = float(ba.y0 - bb.y1 - gap), p.y1 = float(ba.y1 - bb.y0 + gap);
        p.first = (int)data.size();
        p.blocks = ((int)h.size() + 7) / 8;
        data.resize(data.size() + 24 * p.blocks);
        for (int i = 0; i < 8 * p.blocks; ++i) {
          const Half& e = h[std::min(i, (int)h.size() - 1)];
          float* d = &data[p.first + 24 * (i / 8)];
          d[i % 8] = (float)e.nx, d[8 + i % 8] = (float)e.ny, d[16 + i % 8] = (float)e.c;
        }
        x0 = std::min(x0, p.x0), y0 = std::min(y0, p.y0), x1 = std::max(x1, p.x1), y1 = std::max(y1, p.y1);
        polys.push_back(p);
      }
  }

  // Như depth(), kèm pháp tuyến (nx, ny) của cạnh gần nhất: dời B thêm depth theo hướng đó là hết chồng ở phần lồi ấy.
  float push(float dx, float dy, float& nx, float& ny) const {
    if (dx <= x0 || dx >= x1 || dy <= y0 || dy >= y1) return 0;
    float best = 0;
    for (const Poly& p : polys) {
      if (dx <= p.x0 || dx >= p.x1 || dy <= p.y0 || dy >= p.y1) continue;
      float lo = 1e9f, ax = 0, ay = 0;
      for (int b = 0; b < p.blocks && lo > best; ++b) {
        const float* d = &data[p.first + 24 * b];
        for (int k = 0; k < 8; ++k) {
          const float t = d[16 + k] - d[k] * dx - d[8 + k] * dy;
          if (t < lo) lo = t, ax = d[k], ay = d[8 + k];
        }
      }
      if (lo > best) best = lo, nx = ax, ny = ay;
    }
    return best;
  }

  // Độ lún lớn nhất trên mọi cặp phần lồi khi B lệch (dx, dy) so với A; 0 nếu không chồng.
  float depth(float dx, float dy) const {
    if (dx <= x0 || dx >= x1 || dy <= y0 || dy >= y1) return 0;
    float best = 0;
    const __m256 X = _mm256_set1_ps(dx), Y = _mm256_set1_ps(dy);
    for (const Poly& p : polys) {
      if (dx <= p.x0 || dx >= p.x1 || dy <= p.y0 || dy >= p.y1) continue;
      __m256 lo = _mm256_set1_ps(1e9f);
      const float* d = &data[p.first];
      bool dead = false;
      for (int b = 0; b < p.blocks; ++b, d += 24) {
        const __m256 t = _mm256_fnmadd_ps(_mm256_loadu_ps(d), X, _mm256_fnmadd_ps(_mm256_loadu_ps(d + 8), Y, _mm256_loadu_ps(d + 16)));
        lo = _mm256_min_ps(lo, t);
        if (_mm256_movemask_ps(_mm256_cmp_ps(t, _mm256_set1_ps(best), _CMP_LE_OQ))) {
          dead = true;
          break;
        }
      }
      if (dead) continue;
      const __m128 q = _mm_min_ps(_mm256_castps256_ps128(lo), _mm256_extractf128_ps(lo, 1));
      const __m128 s = _mm_min_ps(q, _mm_movehl_ps(q, q));
      best = std::max(best, _mm_cvtss_f32(_mm_min_ss(s, _mm_shuffle_ps(s, s, 1))));
    }
    return best;
  }
};

class NfpTable {
 public:
  NfpTable(const Problem& pb, bool rough) : n_((int)pb.types.size()), t_(n_ * n_ * 2) {
    const double gap = pb.gap + kGuard;
    for (int a = 0; a < n_; ++a)
      for (int b = a; b < n_; ++b)
        for (int rel = 0; rel < 2; ++rel) {
          std::vector<Ring> B = rough ? pb.types[b].rough : pb.types[b].parts;
          if (rel)
            for (Ring& r : B)
              for (Vec& p : r) p = {-p.x, -p.y};
          t_[(a * n_ + b) * 2 + rel].build(rough ? pb.types[a].rough : pb.types[a].parts, B, gap);
        }
  }
  float depth(int a, int ra, int b, int rb, float dx, float dy) const {
    if (a > b) std::swap(a, b), std::swap(ra, rb), dx = -dx, dy = -dy;
    if (ra) dx = -dx, dy = -dy;
    return t_[(a * n_ + b) * 2 + (ra ^ rb)].depth(dx, dy);
  }

  float push(int a, int ra, int b, int rb, float dx, float dy, float& nx, float& ny) const {
    float sg = 1;
    if (a > b) std::swap(a, b), std::swap(ra, rb), sg = -sg;
    if (ra) sg = -sg;
    const float d = t_[(a * n_ + b) * 2 + (ra ^ rb)].push(sg * dx, sg * dy, nx, ny);
    nx *= sg, ny *= sg;
    return d;
  }

 private:
  int n_;
  std::vector<PairNfp> t_;
};

struct Pose {
  float x, y;
  int r;
};
using Poses = std::vector<Pose>;

class Solver {
 public:
  Solver(const Problem& pb, const NfpTable& exact, const NfpTable& rough, Clock::time_point t0)
      : pb_(pb), exact_(exact), rough_(rough), nfp_(&exact), n_((int)pb.items.size()), rng_(pb.seed), t0_(t0), stride_((n_ + 15) / 16 * 16) {
    W_ = (float)(pb.W - 2 * pb.margin);
    px_.assign(stride_, 1e9f), py_.assign(stride_, 1e9f), hw_.assign(stride_, 0), hh_.assign(stride_, 0);
    rot_.assign(n_, 0);
    w_.assign((size_t)n_ * n_, 1.f);
    for (int i = 0; i < n_; ++i) {
      const Type& t = pb.types[pb.items[i].type];
      hw_[i] = (float)t.hw, hh_[i] = (float)t.hh;
      area_ += t.area;
      if (pb.items[i].locked) lock_len_ = std::max(lock_len_, float(pb.items[i].x + t.hw));
      else free_.push_back(i), max_hw_ = std::max(max_hw_, hw_[i]);
    }
    rescale(0.6f);
    floor_ = std::max({lock_len_, 2 * max_hw_, float(area_ / W_)});
    big_ = free_;
    std::sort(big_.begin(), big_.end(), [&](int a, int b) { return tarea(a) > tarea(b); });
    double acc = 0, all = 0;
    for (int i : big_) all += tarea(i);
    size_t k = 0;
    while (k < big_.size() && acc < 0.8 * all) acc += tarea(big_[k++]);
    big_.resize(std::max<size_t>(k, std::min<size_t>(2, big_.size())));
  }

  // Chồng lên chi tiết lớn bị phạt nặng hơn, để chi tiết nhỏ nhường chỗ cho chi tiết lớn.
  void rescale(float e) {
    scale_.resize(n_);
    for (int i = 0; i < n_; ++i) scale_[i] = (float)std::pow(tarea(i) / (area_ / n_), e);
  }

  double elapsed() const { return std::chrono::duration<double>(Clock::now() - t0_).count(); }
  bool late(double t) const { return elapsed() >= t; }

  void run() {
    const double T = pb_.time;
    bool warm = pb_.start_len > 0;
    for (const ItemSpec& s : pb_.items) warm = warm && s.has0;
    if (warm) {
      choose_rotations(0, true);
      const float at = std::max(floor_, extent());
      for (float slack : {1.f, 1.0003f, 1.0015f, 1.006f}) {  // bản của lõi so-do chạm khít hơn mức nới ở đây, cho thêm chút chỗ để gỡ
        if (best_len_ < 1e8f) break;
        for (int i = 0; i < n_; ++i) set_pose(i, {(float)pb_.items[i].x, (float)pb_.items[i].y, pb_.items[i].r});
        L_ = at * slack;
        nfp_ = &exact_;
        if (separate(60, 3, T)) accept();
      }
      if (best_len_ < 1e8f) {
        // Ép tiếp bản có sẵn; xen kẽ vài lượt khám phá quanh nó.
        while (!late(T)) {
          const double now = elapsed();
          compress(std::min(T, now + 0.5 * (T - now) + 1.0));
          if (late(T)) break;
          explore(std::min(T, now + 0.8 * (T - now) + 1.0));
          if (T - elapsed() < 0.1 * T) compress(T);
        }
        return;
      }
    }
    // Vài cách chia chiều cho các bộ, mỗi cách chạy ngắn, rồi dồn giờ cho cách tốt nhất.
    const int tries = pb_.mode == kSetWay && pb_.nsets > 1 ? std::min(4, 1 << (pb_.nsets - 1)) : 2;
    Poses bp;
    float bl = 1e9f;
    const double probe = 0.30 * T;
    for (int k = 0; k < tries && (k == 0 || !late(probe)); ++k) {
      choose_rotations(k, false);
      construct();
      cur_best_ = 1e9f;
      explore(probe * (k + 1) / tries);
      if (cur_best_ < bl) bl = cur_best_, bp = cur_poses_;
    }
    cur_best_ = bl, cur_poses_ = bp;
    load(bp), L_ = bl;
    explore(0.75 * T);
    compress(T);
  }

  float best_len() const { return best_len_; }
  double density() const { return area_ / (pb_.W * best_len_); }
  long evals = 0, seps = 0, wins = 0;
  void flush() {
    if (dirty_) print();
  }

 private:
  double tarea(int i) const { return pb_.types[pb_.items[i].type].area; }
  void set_pose(int i, Pose p) { px_[i] = p.x, py_[i] = p.y, rot_[i] = p.r; }
  Pose pose(int i) const { return {px_[i], py_[i], rot_[i]}; }
  Poses save() const {
    Poses p(n_);
    for (int i = 0; i < n_; ++i) p[i] = pose(i);
    return p;
  }
  void load(const Poses& p) {
    for (int i = 0; i < n_; ++i) set_pose(i, p[i]);
  }
  float extent() const {
    float e = 0;
    for (int i = 0; i < n_; ++i) e = std::max(e, px_[i] + hw_[i]);
    return e;
  }
  float& w(int i, int j) { return w_[(size_t)i * n_ + j]; }
  void clamp(int i, float& x, float& y) const {
    x = std::min(std::max(x, hw_[i]), std::max(hw_[i], L_ - hw_[i]));
    y = std::min(std::max(y, hh_[i]), std::max(hh_[i], W_ - hh_[i]));
  }
  float pair_depth(int i, int j) const {
    if (std::fabs(px_[i] - px_[j]) >= hw_[i] + hw_[j] + pb_.gap + 0.01 || std::fabs(py_[i] - py_[j]) >= hh_[i] + hh_[j] + pb_.gap + 0.01) return 0;
    return nfp_->depth(pb_.items[i].type, rot_[i], pb_.items[j].type, rot_[j], px_[j] - px_[i], py_[j] - py_[i]);
  }

  // Tổng độ lún có trọng số của chi tiết i nếu đặt ở (x, y, r); dừng sớm khi vượt `limit`.
  float eval(int i, float x, float y, int r, float limit) {
    ++evals;
    const float hx = hw_[i] + (float)pb_.gap + 0.01f, hy = hh_[i] + (float)pb_.gap + 0.01f;
    const __m256 X = _mm256_set1_ps(x), Y = _mm256_set1_ps(y), HX = _mm256_set1_ps(hx), HY = _mm256_set1_ps(hy);
    const __m256 absm = _mm256_castsi256_ps(_mm256_set1_epi32(0x7fffffff));
    const int ti = pb_.items[i].type;
    const float* wi = &w_[(size_t)i * n_];
    float sum = 0;
    for (int b = 0; b < n_; b += 8) {
      const __m256 dx = _mm256_and_ps(absm, _mm256_sub_ps(_mm256_loadu_ps(&px_[b]), X));
      const __m256 dy = _mm256_and_ps(absm, _mm256_sub_ps(_mm256_loadu_ps(&py_[b]), Y));
      int m = _mm256_movemask_ps(_mm256_and_ps(_mm256_cmp_ps(dx, _mm256_add_ps(HX, _mm256_loadu_ps(&hw_[b])), _CMP_LT_OQ),
                                               _mm256_cmp_ps(dy, _mm256_add_ps(HY, _mm256_loadu_ps(&hh_[b])), _CMP_LT_OQ)));
      while (m) {
        const int j = b + __builtin_ctz(m);
        m &= m - 1;
        if (j == i || j >= n_) continue;
        const float d = nfp_->depth(ti, r, pb_.items[j].type, rot_[j], px_[j] - x, py_[j] - y);
        if (d > kEps) {
          sum += d * wi[j] * scale_[i] * scale_[j];
          if (sum >= limit) return sum;
        }
      }
    }
    return sum;
  }

  struct Cand {
    float x, y, v;
    int r;
  };

  void descend(int i, Cand& c, float step, float stop) {
    float sx = step, sy = step;
    while (c.v > 0 && std::max(sx, sy) > stop) {
      const int axis = rng_.below(4);
      float ux = 0, uy = 0;
      if (axis == 0) ux = sx;
      else if (axis == 1) uy = sy;
      else if (axis == 2) ux = 0.7f * sx, uy = 0.7f * sy;
      else ux = 0.7f * sx, uy = -0.7f * sy;
      bool ok = false;
      for (int s = 0; s < 2 && !ok; ++s) {
        float x = s ? c.x - ux : c.x + ux, y = s ? c.y - uy : c.y + uy;
        clamp(i, x, y);
        if (x == c.x && y == c.y) continue;
        const float v = eval(i, x, y, c.r, c.v);
        if (v < c.v) c.x = x, c.y = y, c.v = v, ok = true;
      }
      const float f = ok ? 1.1f : 0.5f;
      if (axis != 1) sx *= f;
      if (axis != 0) sy *= f;
    }
  }

  // Đưa i về đúng chỗ tiếp xúc: đẩy ra theo pháp tuyến của một hoặc hai cặp đang chồng, thay cho dò từng bước nhỏ.
  void snap(int i, Cand& c) {
    struct Con {
      float nx, ny, d;
    };
    for (int it = 0; it < snaps_ && c.v > 0; ++it) {
      Con con[8];
      int m = 0;
      const int ti = pb_.items[i].type;
      for (int j = 0; j < n_ && m < 8; ++j) {
        if (j == i || std::fabs(px_[j] - c.x) >= hw_[i] + hw_[j] + pb_.gap + 0.01 || std::fabs(py_[j] - c.y) >= hh_[i] + hh_[j] + pb_.gap + 0.01) continue;
        float nx = 0, ny = 0;
        const float d = nfp_->push(ti, c.r, pb_.items[j].type, rot_[j], px_[j] - c.x, py_[j] - c.y, nx, ny);
        if (d > kEps) con[m++] = {-nx, -ny, d};  // j lùi theo n tức là i tiến theo -n
      }
      Cand b = c;
      auto attempt = [&](float ux, float uy) {
        float x = c.x + ux, y = c.y + uy;
        clamp(i, x, y);
        const float v = eval(i, x, y, c.r, b.v);
        if (v < b.v) b.x = x, b.y = y, b.v = v;
      };
      for (int k = 0; k < m; ++k) {
        const Con& e = con[k];
        attempt(e.nx * e.d, e.ny * e.d);
        if (std::fabs(e.nx) > 0.05f) attempt(e.d / e.nx, 0);  // trượt dọc hoặc ngang tới khi hết chạm
        if (std::fabs(e.ny) > 0.05f) attempt(0, e.d / e.ny);
        for (int q = 0; q < k; ++q) {
          const Con& f = con[q];
          const float det = e.nx * f.ny - e.ny * f.nx;
          if (std::fabs(det) < 0.02f) continue;
          attempt((e.d * f.ny - f.d * e.ny) / det, (e.nx * f.d - f.nx * e.d) / det);
        }
      }
      if (b.v >= c.v) break;
      c = b;
    }
  }

  bool free_rot(int i) const { return pb_.mode == kFree && pb_.items[i].pin < 0 && !pb_.types[pb_.items[i].type].symmetric; }

  // Tìm chỗ ít chồng nhất cho i. Trả về true nếu dời được tới chỗ không tệ hơn.
  bool relocate(int i, int n_all, int n_near) {
    Cand cur{px_[i], py_[i], 0, rot_[i]};
    cur.v = eval(i, cur.x, cur.y, cur.r, 1e18f);
    if (cur.v <= 0) return false;
    constexpr int K = 3;
    Cand top[K + 1];
    int cnt = 0;
    top[cnt++] = cur;
    auto push = [&](Cand c) {
      const float worst = cnt < K ? 1e18f : top[cnt - 1].v;
      c.v = eval(i, c.x, c.y, c.r, worst);
      if (c.v >= worst) return;
      int k = cnt < K ? cnt++ : K - 1;
      while (k > 0 && top[k - 1].v > c.v) top[k] = top[k - 1], --k;
      top[k] = c;
    };
    const bool fr = free_rot(i);
    const float m = std::min(hw_[i], hh_[i]) * 2;
    for (int s = 0; s < n_near; ++s) {
      Cand c;
      c.x = px_[i] + (float)rng_.uni(-1, 1) * 1.0f * hw_[i];
      c.y = py_[i] + (float)rng_.uni(-1, 1) * 1.0f * hh_[i];
      c.r = fr && rng_.below(2) ? 1 - rot_[i] : rot_[i];
      clamp(i, c.x, c.y);
      push(c);
    }
    for (int s = 0; s < n_all; ++s) {
      Cand c;
      c.x = (float)rng_.uni(hw_[i], std::max(hw_[i], L_ - hw_[i]));
      c.y = (float)rng_.uni(hh_[i], std::max(hh_[i], W_ - hh_[i]));
      c.r = fr ? rng_.below(2) : rot_[i];
      push(c);
    }
    for (int k = 0; k < cnt; ++k) {
      descend(i, top[k], 0.25f * m, cd_stop_ * m);
      snap(i, top[k]);
    }
    Cand* b = std::min_element(top, top + cnt, [](const Cand& a, const Cand& b) { return a.v < b.v; });
    if (b->v > 0) {
      descend(i, *b, 0.01f * m, 0.0005f * m);
      snap(i, *b);
    }
    if (b->v > cur.v) return false;
    set_pose(i, {b->x, b->y, b->r});
    return true;
  }

  // Tính lại toàn bộ cặp chồng; trả về tổng độ lún.
  float collect(std::vector<int>& bad, float& worst) {
    static thread_local std::vector<char> mark;
    mark.assign(n_, 0);
    pairs_.clear();
    float sum = 0;
    worst = 0;
    for (int i = 0; i < n_; ++i)
      for (int j = i + 1; j < n_; ++j) {
        const float d = pair_depth(i, j);
        if (d <= kEps) continue;
        pairs_.push_back({i, j, d});
        sum += d * scale_[i] * scale_[j], worst = std::max(worst, d);
        mark[i] = mark[j] = 1;
      }
    bad.clear();
    for (int i : free_)
      if (mark[i]) bad.push_back(i);
    return sum;
  }

  void reweight(float worst) {
    for (float& v : w_) v = std::max(1.f, v * 0.95f);
    for (const Pair& p : pairs_) {
      const float v = std::min(1e6f, w(p.i, p.j) / 0.95f * (1.2f + 0.8f * p.d / worst));
      w(p.i, p.j) = w(p.j, p.i) = v;
    }
  }

  // Gỡ chồng ở chiều dài L_ hiện tại. Kết thúc với bản hết chồng, hoặc bản ít chồng nhất đã gặp.
  bool separate(int patience, int strikes, double until) {
    ++seps;
    std::fill(w_.begin(), w_.end(), 1.f);
    std::vector<int> bad;
    float worst, loss = collect(bad, worst);
    if (loss == 0) return true;
    Poses low = save();
    float low_loss = loss, mark = loss;
    for (int s = 0; s < strikes; ++s) {
      const float at_start = low_loss;
      int idle = 0;
      while (idle < patience) {
        for (size_t k = bad.size(); k > 1; --k) std::swap(bad[k - 1], bad[rng_.below((int)k)]);
        for (int i : bad) relocate(i, n_all_, n_near_);
        loss = collect(bad, worst);
        if (loss == 0) return true;
        if (loss < low_loss) {
          if (loss < 0.98f * mark) idle = 0, mark = loss;
          else ++idle;
          low_loss = loss, low = save();
        } else ++idle;
        reweight(worst);
        if (late(until)) {
          load(low), last_loss_ = low_loss;
          return false;
        }
      }
      load(low);
      loss = collect(bad, worst);
      if (low_loss > 0.98f * at_start) break;
    }
    last_loss_ = low_loss;
    return false;
  }

  void accept() {
    const float e = std::max(extent(), lock_len_);
    L_ = e;
    if (e < cur_best_) cur_best_ = e, cur_poses_ = save();
    if (e < best_len_ - 1e-4f) {
      best_len_ = e, best_ = save(), dirty_ = true;
      ++wins;
      if (elapsed() - printed_ > 0.4) print();
    }
  }

  // Rút tấm vải còn L: mọi chi tiết bên phải một lát cắt ngẫu nhiên dời sang trái.
  void shrink_to(float L) {
    const float d = L_ - L;
    const float cut = (float)rng_.uni(0, L_);
    L_ = L;
    for (int i : free_) {
      float x = px_[i] >= cut ? px_[i] - d : px_[i], y = py_[i];
      clamp(i, x, y);
      px_[i] = x;
    }
  }

  void disrupt() {
    if (big_.size() < 2) return;
    // Tráo chỗ hai chi tiết lớn khác hình. Ở chế độ "mỗi bộ", tráo hai bản khác chiều của cùng một loại cũng có ích.
    for (int t = 0; t < 200; ++t) {
      const int a = big_[rng_.below((int)big_.size())], b = big_[rng_.below((int)big_.size())];
      if (a == b) continue;
      if (pb_.items[a].type == pb_.items[b].type && rot_[a] == rot_[b]) continue;
      // Hai chi tiết càng khác kích thước thì tráo càng khó gỡ, nên ưu tiên cặp cỡ gần nhau.
      const float diff = std::fabs(hw_[a] - hw_[b]) / std::max(hw_[a], hw_[b]) + std::fabs(hh_[a] - hh_[b]) / std::max(hh_[a], hh_[b]);
      if (rng_.uni() > std::exp(-sim_ * diff)) continue;
      float ax = px_[a], ay = py_[a], bx = px_[b], by = py_[b];
      clamp(a, bx, by), clamp(b, ax, ay);
      px_[a] = bx, py_[a] = by, px_[b] = ax, py_[b] = ay;
      if (free_rot(a) && rng_.below(2)) rot_[a] ^= 1;
      return;
    }
  }

  void explore(double until) {
    nfp_ = &rough_;
    struct Entry {
      float loss;
      Poses p;
    };
    std::vector<Entry> pool;
    float step = explore_step_;
    float target = std::max(floor_, L_ * (1 - step));
    shrink_to(target);
    while (!late(until)) {
      const double sep0 = elapsed();
      if (separate(patience_, 3, until)) {
        const double took = elapsed() - sep0;
        step = took < 0.01 * pb_.time ? std::min(0.02f, step * 1.6f) : std::max(explore_step_, step * 0.4f);
        accept();
        pool.clear();
        if (L_ <= floor_ * 1.00001f) return;
        target = std::max(floor_, L_ * (1 - step));
        shrink_to(target);
        continue;
      }
      if (late(until)) break;
      if (step > 1.5f * explore_step_ && cur_best_ < 1e8f) {  // bước rút vừa rồi quá tham: lùi lại, rút ít hơn
        step = std::max(explore_step_, step * 0.3f);
        load(cur_poses_), L_ = cur_best_;
        shrink_to(std::max(floor_, L_ * (1 - step)));
        pool.clear();
        continue;
      }
      Entry e{last_loss_, save()};
      pool.insert(std::upper_bound(pool.begin(), pool.end(), e, [](const Entry& a, const Entry& b) { return a.loss < b.loss; }), e);
      if (pool.size() > 40) pool.pop_back();
      const double u = std::fabs(std::sqrt(-2 * std::log(rng_.uni(1e-9, 1))) * std::cos(6.283185307 * rng_.uni())) * 0.25;
      const size_t k = std::min(pool.size() - 1, (size_t)(u * pool.size()));
      load(pool[k].p);
      disrupt();
    }
    if (cur_best_ < 1e8f) load(cur_poses_), L_ = cur_best_;
  }

  void compress(double until) {
    nfp_ = &exact_;
    if (best_len_ > 1e8f) return;
    const double t0 = elapsed();
    while (!late(until)) {
      load(best_), L_ = best_len_;
      if (L_ <= floor_ * 1.00001f) return;
      const double f = (elapsed() - t0) / std::max(1e-6, until - t0);
      const double rate = 0.0008 * std::pow(0.00002 / 0.0008, f);
      shrink_to(std::max(floor_, float(L_ * (1 - rate))));
      if (separate(30, 2, until)) accept();
    }
    load(best_), L_ = best_len_;
  }

  // Chiều của từng bộ (chế độ "mỗi bộ") hoặc từng chi tiết (chế độ "tự do"). k = 0 là cách xen kẽ đều.
  void choose_rotations(int k, bool keep) {
    std::vector<int> dir(pb_.nsets, -1), size(pb_.nsets, 0);
    for (const ItemSpec& s : pb_.items) {
      size[s.set] = s.size;
      if (s.pin >= 0) dir[s.set] = s.pin;
    }
    std::vector<int> seen(64, 0);
    for (int s = 0; s < pb_.nsets; ++s)
      if (dir[s] < 0) {
        const int alt = seen[size[s]]++ % 2;
        if (k == 0) dir[s] = s % 2;
        else if (k == 1) dir[s] = (alt + size[s]) % 2;
        else dir[s] = rng_.below(2);
      }
    for (int i = 0; i < n_; ++i) {
      const ItemSpec& s = pb_.items[i];
      if (keep) rot_[i] = s.r;
      else if (s.pin >= 0) rot_[i] = s.pin;
      else if (pb_.mode == kOneWay) rot_[i] = 0;
      else if (pb_.mode == kSetWay) rot_[i] = dir[s.set];
      else rot_[i] = rng_.below(2);
    }
  }

  void construct() {
    nfp_ = &rough_;
    for (int i = 0; i < stride_; ++i) px_[i] = py_[i] = 1e9f;
    for (int i = 0; i < n_; ++i)
      if (pb_.items[i].locked) px_[i] = (float)pb_.items[i].x, py_[i] = (float)pb_.items[i].y;
    std::fill(w_.begin(), w_.end(), 1.f);
    std::vector<std::pair<double, int>> order;
    for (int i : free_) order.push_back({-tarea(i) * rng_.uni(0.8, 1.2), i});
    std::sort(order.begin(), order.end());
    float used = std::max(lock_len_, 2 * max_hw_);
    for (auto [key, i] : order) {
      float bx = 1e9f, by = 0;
      int br = rot_[i];
      L_ = used + 2 * hw_[i] + 1;
      for (int s = 0; s < 400; ++s) {
        float x = (float)rng_.uni(hw_[i], std::min(L_ - hw_[i], bx < 1e8f ? bx : 1e9f) + 1e-3), y = (float)rng_.uni(hh_[i], std::max(hh_[i], W_ - hh_[i]));
        const int r = free_rot(i) ? rng_.below(2) : rot_[i];
        clamp(i, x, y);
        if (x >= bx || eval(i, x, y, r, 1e-9f) > 0) continue;
        for (float st = 200; st > 0.5f; st *= 0.5f) {  // trượt sang trái, rồi xuống
          while (x - st >= hw_[i] && eval(i, x - st, y, r, 1e-9f) == 0) x -= st;
          while (y - st >= hh_[i] && eval(i, x, y - st, r, 1e-9f) == 0) y -= st;
        }
        if (x < bx) bx = x, by = y, br = r;
      }
      if (bx > 1e8f) bx = used + hw_[i] + 0.01f + (float)pb_.gap, by = hh_[i];
      set_pose(i, {bx, by, br});
      used = std::max(used, bx + hw_[i]);
    }
    L_ = used;
    accept();
  }

  void print() {
    dirty_ = false;
    printed_ = elapsed();
    std::string s;
    char b[96];
    std::snprintf(b, sizeof b, "B %.6f", best_len_);
    s = b;
    for (int i = 0; i < n_; ++i) {
      const Type& t = pb_.types[pb_.items[i].type];
      const int r = best_[i].r;
      double cx = best_[i].x, cy = best_[i].y + pb_.margin;
      if (pb_.items[i].locked) cx = pb_.items[i].x, cy = pb_.items[i].y + pb_.margin;
      const double sg = r ? -1 : 1;  // Q = T ± P, tâm hộp bao nằm ở (cx, cy)
      std::snprintf(b, sizeof b, " %.6f %.6f %d", cx - sg * t.center.x, cy - sg * t.center.y, r);
      s += b;
    }
    s += '\n';
    std::fwrite(s.data(), 1, s.size(), stdout);
    std::fflush(stdout);
  }

  struct Pair {
    int i, j;
    float d;
  };
  const Problem& pb_;
  const NfpTable &exact_, &rough_;
  const NfpTable* nfp_;
  int n_;
  Rng rng_;
  Clock::time_point t0_;
  int stride_;
  float W_, L_ = 0, lock_len_ = 0, max_hw_ = 0, floor_ = 0, last_loss_ = 0;
  double area_ = 0;
  std::vector<float> px_, py_, hw_, hh_, w_, scale_;
  std::vector<int> rot_, free_, big_;
  std::vector<Pair> pairs_;
  Poses best_, cur_poses_;
  float best_len_ = 1e9f, cur_best_ = 1e9f;
  bool dirty_ = false;
  double printed_ = -1;

 public:
  int n_all_ = 12, n_near_ = 6, patience_ = 60, snaps_ = 4;
  float cd_stop_ = 0.02f, sim_ = 4;
  float explore_step_ = 0.001f;
};

// Tệp vào:
//   W biên khe chế_độ thời_gian hạt_giống dài_ban_đầu
//   số_loại, rồi mỗi loại: số_đỉnh x y x y ...
//   số_chi_tiết, rồi mỗi chi tiết: loại bộ cỡ khóa ghim có_vị_trí x y r   (x y là vectơ dời T)
Problem read_problem(std::istream& in) {
  Problem p;
  int nt, ni;
  in >> p.W >> p.margin >> p.gap >> p.mode >> p.time >> p.seed >> p.start_len >> nt;
  for (int k = 0; k < nt; ++k) {
    int m;
    in >> m;
    Ring r(m);
    for (Vec& v : r) in >> v.x >> v.y;
    Type t;
    const Box b = box_of(r);
    t.center = {(b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2};
    t.hw = (b.x1 - b.x0) / 2, t.hh = (b.y1 - b.y0) / 2;
    for (Vec& v : r) v = v - t.center;
    t.ring = clean(r);
    t.area = signed_area(t.ring);
    t.parts = convex_parts(t.ring);
    static const double tol = std::getenv("NEST_TOL") ? std::atof(std::getenv("NEST_TOL")) : 2.5;
    t.rough = convex_parts(fill_shallow(t.ring, tol));
    double a = 0;
    for (const Ring& q : t.parts) a += signed_area(q);
    if (std::fabs(a - t.area) > 1e-3 * std::max(1.0, t.area)) throw std::runtime_error("chi tiết tự cắt hoặc sai hình");
    t.symmetric = true;
    for (const Vec& v : t.ring) {
      double lo = 1e18;
      for (const Vec& u : t.ring) lo = std::min(lo, std::hypot(u.x + v.x, u.y + v.y));
      if (lo > 1e-4) t.symmetric = false;
    }
    p.types.push_back(std::move(t));
  }
  in >> ni;
  for (int k = 0; k < ni; ++k) {
    ItemSpec s;
    int lock, has;
    in >> s.type >> s.set >> s.size >> lock >> s.pin >> has >> s.x >> s.y >> s.r;
    s.locked = lock, s.has0 = has;
    const Type& t = p.types.at(s.type);
    const double sg = s.r ? -1 : 1;
    s.x += sg * t.center.x, s.y += sg * t.center.y - p.margin;
    if (s.locked) s.pin = s.r;
    p.nsets = std::max(p.nsets, s.set + 1);
    p.items.push_back(s);
  }
  if (!in) throw std::runtime_error("tệp vào không đủ dữ liệu");
  for (const ItemSpec& s : p.items)
    if (2 * p.types[s.type].hh > p.W - 2 * p.margin + 0.001) throw std::runtime_error("có chi tiết cao hơn khổ vải");
  return p;
}

}  // namespace

int main(int argc, char** argv) {
  const auto t0 = Clock::now();
  try {
    Problem p;
    if (argc > 1 && std::strcmp(argv[1], "-")) {
      std::ifstream f(argv[1]);
      p = read_problem(f);
    } else p = read_problem(std::cin);
    const NfpTable exact(p, false), rough(p, true);
    if (std::getenv("NEST_LOG")) {
      size_t a = 0, b = 0;
      for (const Type& t : p.types) a += t.parts.size(), b += t.rough.size();
      std::fprintf(stderr, "%zu loại, %zu phần lồi, rút gọn còn %zu, chuẩn bị %.2f s\n", p.types.size(), a, b, std::chrono::duration<double>(Clock::now() - t0).count());
    }
    Solver s(p, exact, rough, t0);
    if (const char* e = std::getenv("NEST_ALL")) s.n_all_ = std::atoi(e);
    if (const char* e = std::getenv("NEST_NEAR")) s.n_near_ = std::atoi(e);
    if (const char* e = std::getenv("NEST_PAT")) s.patience_ = std::atoi(e);
    if (const char* e = std::getenv("NEST_SNAP")) s.snaps_ = std::atoi(e);
    if (const char* e = std::getenv("NEST_CD")) s.cd_stop_ = (float)std::atof(e);
    if (const char* e = std::getenv("NEST_SIM")) s.sim_ = (float)std::atof(e);
    if (const char* e = std::getenv("NEST_SC")) s.rescale((float)std::atof(e));
    if (const char* e = std::getenv("NEST_STEP")) s.explore_step_ = (float)std::atof(e);
    s.run();
    s.flush();
    std::fprintf(stderr, "dài %.3f, hiệu suất %.3f%%, %.1f s, %ld lượt tính, %ld lượt gỡ, %ld lần tốt hơn\n", s.best_len(), 100 * s.density(),
                 s.elapsed(), s.evals, s.seps, s.wins);
    std::printf("X\n");
  } catch (const std::exception& e) {
    std::printf("E %s\n", e.what());
    return 1;
  }
}
