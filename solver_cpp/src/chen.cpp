#include "chen.hpp"

#include <algorithm>
#include <cmath>
#include <functional>
#include <queue>

namespace {

constexpr int kSamples = 48;  // số cột đo đường chân trời

double left_s(const Deadline& dl) {
  if (dl.stop && dl.stop->load(std::memory_order_relaxed)) return 0;
  return std::chrono::duration<double>(dl.t - std::chrono::steady_clock::now()).count();
}

class Filler {
 public:
  struct Spot {
    int t;
    float x, y, h;
    float room;   // được nhích lên chừng này mà bản vẽ không dài ra
    int small;    // khuôn gốc của mảnh nhỏ, -1: mảnh lớn
    float base;   // mảnh lớn: chỗ ban đầu, không bao giờ xuống thấp hơn
  };
  std::vector<Spot> v;  // theo thứ tự thả
  float top = 0;
  long long tries = 0;
  bool stuck = false;  // có mảnh không đặt được vào đâu

  Filler(const Table& T, double width, uint64_t seed) : T_(T), L_(static_cast<float>(width)), rng_(seed) {}

  // Sắp các mảnh lớn sao cho mảnh nằm dưới đứng trước; mảnh không tựa vào nhau thì mảnh thấp hơn đứng trước, để mảnh nhỏ chen vào đâu cũng được.
  void load(const std::vector<DropPiece>& big) {
    const int n = static_cast<int>(big.size());
    std::vector<Spot> all;
    for (const DropPiece& p : big) all.push_back({p.shape, p.x, p.y, 0.5f * T_.w[p.shape], 0, -1, p.y});
    std::vector<std::vector<int>> above(all.size());
    std::vector<int> waits(all.size(), 0);
    for (int a = 0; a < n; ++a)
      for (int b = a + 1; b < n; ++b) {
        if (!meet(all[a], all[b])) continue;
        const float up = slack(all[a], all[b]), down = slack(all[b], all[a]);
        if (std::max(up, down) < -kTrap) continue;
        above[up >= down ? a : b].push_back(up >= down ? b : a);
        ++waits[up >= down ? b : a];
      }
    using Next = std::pair<float, int>;
    std::priority_queue<Next, std::vector<Next>, std::greater<>> ready;
    auto add = [&](int k) { ready.push({all[k].y + 0.5f * (T_.y0[all[k].t] + T_.y1[all[k].t]), k}); };
    for (int k = 0; k < n; ++k)
      if (!waits[k]) add(k);
    while (!ready.empty()) {
      const int k = ready.top().second;
      ready.pop();
      v.push_back(all[k]);
      for (int b : above[k])
        if (!--waits[b]) add(b);
    }
    stuck = static_cast<int>(v.size()) < n;  // các mảnh móc vòng vào nhau
    drop(0);
    rooms();
  }

  // Chèn hết các mảnh rồi tháo ra chèn lại từng nhóm tới hết giờ.
  void run(const std::vector<int>& small, Deadline dl) {
    std::vector<int> all = small;
    std::stable_sort(all.begin(), all.end(), [&](int a, int b) { return size(a) > size(b); });
    for (int t : all) insert(t);
    std::vector<Spot> best = v, cur = v;
    float best_top = top;
    double cost = score(), low = cost;
    const double span = left_s(dl);
    float bare = 0;
    for (const Spot& s : v)
      if (s.small < 0) bare = std::max(bare, s.base + T_.y1[s.t]);
    std::vector<int> out;
    while (!stuck && best_top > bare + 0.05f && left_s(dl) > 0) {
      ++tries;
      const double temp = 0.02 + 3.0 * left_s(dl) / span;
      take_out(out);
      drop(0);
      rooms();
      std::stable_sort(out.begin(), out.end(), [&](int a, int b) { return size(a) > size(b); });
      for (size_t k = 0; k + 1 < out.size(); ++k)
        if (rng_.uni() < 0.3) std::swap(out[k], out[k + 1]);
      for (int t : out) insert(t);
      const double c = score();
      if (c <= cost + temp * minus_log(rng_)) {
        cost = c;
        cur = v;
        if (c < low) {
          low = c;
          if (top < best_top) {
            best = v;
            best_top = top;
          }
        }
      } else {
        v = cur;
      }
    }
    v = best;
    top = best_top;
  }

 private:
  const Table& T_;
  const float L_;
  Rng rng_;
  std::vector<float> crest_, low_, floor_, c0_, c1_, save_;

  // Bề rộng khuôn đã tính dư 0,05 mm, nên hai mảnh nằm sát cạnh nhau trong một hàng (lệch do làm tròn) không tính là che nhau.
  static constexpr float kTouch = 0.02f;
  static bool meet(const Spot& a, const Spot& b) { return std::fabs(a.x - b.x) < a.h + b.h - kTouch; }
  // Mảnh lớn b cao hơn mức chạm vào mảnh lớn a chừng này. Bảng độ cao tính dư ở cạnh dốc nên hai mảnh tựa nhau có thể ra số âm nhỏ;
  // âm hơn kTrap là hai mảnh móc ngang vào nhau, đẩy mảnh này không coi như đẩy mảnh kia (bước nén sau đó gỡ nốt).
  static constexpr float kTrap = 15.0f;
  float slack(const Spot& a, const Spot& b) const { return b.base - a.base - T_.height(pair(a.t, b.t), b.x - a.x); }
  // Mảnh b phải cao hơn mảnh a (đứng trước nó) ít nhất chừng này; -1e9 nếu không tựa vào nhau.
  float step(const Spot& a, const Spot& b) const {
    const float h = T_.height(pair(a.t, b.t), b.x - a.x);
    if (a.small >= 0 || b.small >= 0) return h;
    const float d = b.base - a.base;
    return d < h - kTrap ? -1e9f : std::min(h, d);
  }
  size_t pair(int a, int b) const { return static_cast<size_t>(a) * T_.n + b; }
  float size(int t) const { return T_.w[t] * (T_.y1[t] - T_.y0[t]); }

  void drop(size_t from) {
    constexpr float gap = static_cast<float>(kGap);
    crest_.resize(v.size());
    top = from ? crest_[from - 1] : 0;
    for (size_t j = from; j < v.size(); ++j) {
      Spot& p = v[j];
      const float y0 = T_.y0[p.t];
      float y = p.small < 0 ? p.base : -y0;
      for (size_t i = j; i-- > 0;) {
        if (crest_[i] + gap <= y + y0) break;
        const Spot& s = v[i];
        if (meet(s, p)) y = std::max(y, s.y + step(s, p));
      }
      p.y = y;
      crest_[j] = top = std::max(top, y + T_.y1[p.t]);
    }
  }

  void rooms() {
    constexpr float gap = static_cast<float>(kGap);
    const size_t n = v.size();
    low_.resize(n + 1);
    low_[n] = 1e9f;
    for (size_t j = n; j-- > 0;) low_[j] = std::min(low_[j + 1], v[j].y + T_.y0[v[j].t]);
    for (size_t j = n; j-- > 0;) {
      Spot& p = v[j];
      const float hi = p.y + T_.y1[p.t];
      float room = top - hi;
      for (size_t i = j + 1; i < n && low_[i] < hi + gap + room; ++i) {
        const Spot& u = v[i];
        if (meet(u, p)) room = std::min(room, u.y + u.room - p.y - step(p, u));
      }
      p.room = std::max(0.0f, room);
    }
  }

  struct Best {
    float value = 1e9f, x = 0;
    int t = -1;
    size_t at = 0;
  };

  // Mọi chỗ của khuôn t.
  void scan(int t, Best& best) {
    const float h = 0.5f * T_.w[t], lo = h - 0.5f * static_cast<float>(kGap) + static_cast<float>(kStep * rng_.uni());
    const int n = static_cast<int>(std::floor((L_ - h + 0.5f * static_cast<float>(kGap) - lo) / static_cast<float>(kStep))) + 1;
    if (n <= 0) return;
    const size_t N = v.size();
    floor_.assign(static_cast<size_t>(n), -T_.y0[t]);
    c0_.assign(static_cast<size_t>(n), 1e6f);
    c1_.assign(static_cast<size_t>(n), top - T_.y1[t]);
    save_.clear();
    auto range = [&](const Spot& s, int& g0, int& g1) {
      const float r = s.h + h - kTouch;
      g0 = std::max(0, static_cast<int>(std::ceil((s.x - r - lo) * 0.5f)));
      g1 = std::min(n - 1, static_cast<int>(std::floor((s.x + r - lo) * 0.5f)));
    };
    for (size_t j = N; j-- > 0;) {
      const Spot& u = v[j];
      int g0, g1;
      range(u, g0, g1);
      if (g1 < g0) continue;
      const size_t at = save_.size(), m = static_cast<size_t>(g1 - g0 + 1);
      save_.resize(at + 2 * m);
      std::copy(c0_.begin() + g0, c0_.begin() + g1 + 1, save_.begin() + static_cast<long>(at));
      std::copy(c1_.begin() + g0, c1_.begin() + g1 + 1, save_.begin() + static_cast<long>(at + m));
      const int16_t* H = T_.mid[pair(t, u.t)];
      // ô của dc = u.x - (lo + 2g)
      const int off = static_cast<int>(std::floor((u.x - lo) * 0.5f + 0.5f));
      const float y = u.y, r = u.y + u.room;
      float *a = c0_.data(), *b = c1_.data();
      for (int g = g0; g <= g1; ++g) {
        const float d = 0.0625f * static_cast<float>(H[off - g]);
        a[g] = std::min(a[g], y - d);
        b[g] = std::min(b[g], r - d);
      }
    }
    auto look = [&](int g0, int g1, size_t at) {
      const float *f = floor_.data(), *a = c0_.data(), *b = c1_.data();
      float least = 1e9f;
      auto value = [&](int g) {
        return std::max(0.0f, f[g] - b[g]) + 0.25f * std::max(0.0f, f[g] - a[g]) + 0.002f * std::min(50.0f, std::max(0.0f, a[g] - f[g]));
      };
      for (int g = g0; g <= g1; ++g) least = std::min(least, value(g));
      if (least >= best.value) return;
      for (int g = g0; g <= g1; ++g)
        if (value(g) <= least) {
          best = {least, lo + static_cast<float>(kStep) * static_cast<float>(g), t, at};
          return;
        }
    };
    look(0, n - 1, 0);
    size_t end = save_.size();
    for (size_t k = 0; k < N; ++k) {
      const Spot& s = v[k];
      int g0, g1;
      range(s, g0, g1);
      if (g1 < g0) continue;
      const size_t m = static_cast<size_t>(g1 - g0 + 1), at = end - 2 * m;
      std::copy(save_.begin() + static_cast<long>(at), save_.begin() + static_cast<long>(at + m), c0_.begin() + g0);
      std::copy(save_.begin() + static_cast<long>(at + m), save_.begin() + static_cast<long>(at + 2 * m), c1_.begin() + g0);
      end = at;
      const int16_t* H = T_.mid[pair(s.t, t)];
      const int off = static_cast<int>(std::floor((lo - s.x) * 0.5f + 0.5f));
      float* f = floor_.data();
      const float y = s.y;
      for (int g = g0; g <= g1; ++g) f[g] = std::max(f[g], y + 0.0625f * static_cast<float>(H[off + g]));
      look(g0, g1, k + 1);
    }
  }

  void insert(int t0) {
    Best b;
    scan(t0, b);
    if (T_.flip[t0] >= 0 && T_.flip[t0] != t0) scan(T_.flip[t0], b);
    if (const int q = T_.quarter[t0]; q >= 0) {
      scan(q, b);
      scan(T_.flip[q], b);
    }
    if (b.t < 0) {
      stuck = true;
      return;
    }
    v.insert(v.begin() + static_cast<long>(b.at), Spot{b.t, b.x, 0, 0.5f * T_.w[b.t], 0, t0, 0});
    drop(b.at);
    rooms();
  }

  // Tháo vài mảnh nhỏ: quanh một mảnh đang chặn chiều dài, hoặc quanh một mảnh bất kỳ.
  void take_out(std::vector<int>& out) {
    out.clear();
    std::vector<int> ids, tight;
    for (size_t k = 0; k < v.size(); ++k)
      if (v[k].small >= 0) {
        ids.push_back(static_cast<int>(k));
        if (v[k].room < 0.5f) tight.push_back(static_cast<int>(k));
      }
    if (ids.empty()) return;
    const std::vector<int>& from = !tight.empty() && rng_.uni() < 0.7 ? tight : ids;
    const Spot c = v[from[rng_.below(from.size())]];
    const size_t m = std::min(ids.size(), 2 + static_cast<size_t>(rng_.below(9)));
    const float wide = rng_.uni() < 0.5 ? 1.0f : 0.2f;  // cùng một làn thì gần theo chiều ngang hơn
    auto far = [&](int k) { return std::hypot(v[k].x - c.x, wide * (v[k].y - c.y)); };
    std::partial_sort(ids.begin(), ids.begin() + static_cast<long>(m), ids.end(), [&](int a, int b) { return far(a) < far(b); });
    ids.resize(m);
    std::sort(ids.begin(), ids.end(), std::greater<>());
    for (int k : ids) {
      out.push_back(v[k].small);
      v.erase(v.begin() + k);
    }
  }

  // Trung bình bậc 8 của đường chân trời, như Annealer::drop.
  double score() const {
    float sky[kSamples] = {};
    const float cell = L_ / kSamples;
    for (const Spot& p : v) {
      const float hi = p.y + T_.y1[p.t];
      const int c0 = std::max(0, static_cast<int>((p.x - p.h) / cell + 0.5f)), c1 = std::min(kSamples - 1, static_cast<int>((p.x + p.h) / cell - 0.5f));
      for (int c = c0; c <= c1; ++c) sky[c] = std::max(sky[c], hi);
    }
    double sum = 0;
    for (float s : sky) {
      const double q = s / 6000.0, q2 = q * q, q4 = q2 * q2;
      sum += q4 * q4;
    }
    return 0.7 * 6000.0 * std::pow(sum / kSamples, 0.125) + 0.3 * top;
  }
};

}  // namespace

std::vector<DropPiece> drop_small(const Table& T, double width, const std::vector<DropPiece>& big, const std::vector<int>& small, uint64_t seed,
                                  Deadline dl, double* len, long long* tries) {
  Filler F(T, width, seed);
  F.load(big);
  F.run(small, dl);
  *tries = F.tries;
  *len = F.top;
  std::vector<DropPiece> out;
  if (F.stuck) return out;
  for (const Filler::Spot& p : F.v) out.push_back({p.t, p.x, p.y});
  return out;
}
