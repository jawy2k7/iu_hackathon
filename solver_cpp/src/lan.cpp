#include "lan.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>

namespace {

constexpr double kUnit = 0.25;     // bước chia khổ vải của bài toán cái túi (mm); làn được làm tròn lên nên bước thô làm hụt khổ
constexpr double kSpread = 60.0;   // hai khuôn của một làn lệch nhau làm làn rộng thêm tối đa chừng này (mm)
constexpr float kApart = 0.01f;    // hai làn kề nhau cách thêm chừng này, để sai số số thực không làm mảnh hai bên thành che nhau
constexpr double kBetter = 0.997;  // làn rộng hơn phải có chu kỳ ngắn hơn ít nhất chừng này lần thì mới giữ
constexpr int kMaxLanes = 128;     // số làn tối đa của một khối
constexpr int kMaxStrips = 32;     // số bó làn tối đa của một khối
constexpr int kSky = 128;          // số cột của đường chân trời

// Làn xen kẽ khuôn a và b (có thể là một khuôn lặp lại); tâm b lệch ngang dc so với tâm a; cứ `period` mm vải thì xếp được một a và một b.
struct Lane {
  int a, b;
  float dc, wide, period;
  int units;
};

// Các làn đáng giữ của từng cặp loại: cùng bề rộng thì chu kỳ ngắn nhất, rộng hơn thì chu kỳ phải ngắn hơn.
std::vector<Lane> make_lanes(const LaneInput& I) {
  const int kinds = static_cast<int>(I.need.size()), room = static_cast<int>(I.width / kUnit + 1e-6);
  std::vector<std::vector<int>> of(static_cast<size_t>(kinds));
  for (int i = 0; i < I.n; ++i) of[I.kind[i]].push_back(i);
  std::vector<Lane> out, best;
  for (int s = 0; s < kinds; ++s)
    for (int t = s; t < kinds; ++t) {
      best.assign(static_cast<size_t>(room) + 1, Lane{0, 0, 0, 0, std::numeric_limits<float>::infinity(), 0});
      for (int a : of[s]) {
        if (I.flip[a] >= 0 && I.flip[a] < a) continue;  // cả làn xoay 180 độ thì vẫn là làn đó
        for (int b : of[t]) {
          const float ha = 0.5f * I.w[a], hb = 0.5f * I.w[b];
          const float alone = std::max(I.height(a, a, 0), I.height(b, b, 0));  // cách một mảnh thì vẫn không được chạm nhau
          const float far = static_cast<float>(kSpread) + std::fabs(ha - hb);
          for (float dc = -std::floor(far / 2) * 2; dc <= far; dc += 2) {
            const float wide = std::max(ha, dc + hb) - std::min(-ha, dc - hb) + kApart;
            if (wide > 2 * std::max(ha, hb) + kSpread || wide > I.width || std::fabs(dc) > ha + hb - 4) continue;
            const float period = std::max(I.height(a, b, dc) + I.height(b, a, -dc), alone);
            const int units = std::max(1, static_cast<int>(std::ceil(wide / kUnit - 1e-3)));
            if (units <= room && period < best[units].period) best[units] = {a, b, dc, wide, period, units};
          }
        }
      }
      float low = std::numeric_limits<float>::infinity();
      for (const Lane& l : best)
        if (l.period < low * kBetter) {
          low = l.period;
          out.push_back(l);
        }
    }
  return out;
}

struct Strip {  // bó `many` làn giống nhau nằm cạnh nhau
  int16_t lane = 0, many = 1;
  uint8_t turn = 0;   // 1: cả bó xoay 180 độ
  uint8_t phase = 0;  // 1: bắt đầu bằng khuôn b
};

struct Block {  // một đoạn vải chia làn như nhau
  float len = 0;
  int n = 0, slack_at = 0;  // phần khổ còn thừa nằm trước bó thứ slack_at
  Strip s[kMaxStrips];
  Block() = default;
  Block(const Block& o) { *this = o; }
  Block& operator=(const Block& o) {
    len = o.len;
    n = o.n;
    slack_at = o.slack_at;
    std::copy(o.s, o.s + o.n, s);
    return *this;
  }
};

float wide_of(const Block& b, const std::vector<Lane>& L) {
  float w = 0;
  for (int i = 0; i < b.n; ++i) w += b.s[i].many * L[b.s[i].lane].wide;
  return w;
}

struct Plan {
  std::vector<Block> blocks;
  std::vector<double> price;  // giá đối ngẫu: mỗi mảnh của loại này tốn ít nhất chừng này mm vải
  double bound = 0;
};

Block to_block(std::vector<int> lanes, double len) {
  Block b;
  b.len = static_cast<float>(len);
  std::sort(lanes.begin(), lanes.end());
  for (int k : lanes) {
    if (b.n && b.s[b.n - 1].lane == k) {
      ++b.s[b.n - 1].many;
    } else if (b.n < kMaxStrips) {
      b.s[b.n] = Strip{};
      b.s[b.n++].lane = static_cast<int16_t>(k);
    }
  }
  b.slack_at = b.n;
  return b;
}

// Ít vải nhất để đủ số mảnh mỗi loại: biến là bề dài của từng cách chia làn. Đơn hình với cột sinh dần bằng bài toán cái túi.
// noise: xê dịch ngẫu nhiên năng suất của các làn để mỗi luồng được một nghiệm khác nhau. false: có loại không vừa khổ.
bool plan_blocks(const LaneInput& I, const std::vector<Lane>& L, Rng& rng, double noise, Deadline dl, Plan& out) {
  const int K = static_cast<int>(I.need.size()), room = static_cast<int>(I.width / kUnit + 1e-6);
  std::vector<double> rate(L.size());
  for (size_t k = 0; k < L.size(); ++k) rate[k] = (1 + noise * (rng.uni() - 0.5)) / L[k].period;
  std::vector<std::vector<int>> col(static_cast<size_t>(K));  // các làn của cột cơ sở (rỗng: cột bù, thừa mảnh)
  std::vector<double> inv(static_cast<size_t>(K) * K, 0.0), x(K), pi(K), a(K), u(K);
  for (int t = 0; t < K; ++t) {
    double most = 0;
    for (size_t k = 0; k < L.size(); ++k) {
      if (I.kind[L[k].a] != t || I.kind[L[k].b] != t) continue;
      const int fit = std::min(kMaxLanes, room / L[k].units);
      if (2 * fit * rate[k] > most) {
        most = 2 * fit * rate[k];
        col[t].assign(static_cast<size_t>(fit), static_cast<int>(k));
      }
    }
    if (most <= 0) return false;
    inv[t * K + t] = 1 / most;
    x[t] = I.need[t] / most;
  }
  std::vector<float> f(static_cast<size_t>(room) + 1);
  std::vector<int> pick(static_cast<size_t>(room) + 1);
  for (int it = 0; it < 1000 && !dl.expired(); ++it) {
    std::fill(pi.begin(), pi.end(), 0.0);
    for (int r = 0; r < K; ++r)
      if (!col[r].empty())
        for (int t = 0; t < K; ++t) pi[t] += inv[r * K + t];
    std::vector<int> lanes;
    std::fill(a.begin(), a.end(), 0.0);
    const int spare = static_cast<int>(std::min_element(pi.begin(), pi.end()) - pi.begin());
    if (pi[spare] < -1e-9) {
      a[spare] = -1;  // loại này đang bị ép vừa đúng số mảnh: cho thừa ra
    } else {
      std::fill(f.begin(), f.end(), 0.0f);
      std::fill(pick.begin(), pick.end(), -1);
      for (size_t k = 0; k < L.size(); ++k) {
        const float v = static_cast<float>((pi[I.kind[L[k].a]] + pi[I.kind[L[k].b]]) * rate[k]);
        const int h = L[k].units;
        if (v <= 1e-9f) continue;
        for (int w = h; w <= room; w += h) {  // từng đoạn không dài quá h nên chỗ đọc và chỗ ghi không đè nhau
          const int m = std::min(h, room + 1 - w), id = static_cast<int>(k);
          const float* __restrict from = f.data() + w - h;
          float* __restrict to = f.data() + w;
          int* __restrict who = pick.data() + w;
          for (int i = 0; i < m; ++i) {
            const float c = from[i] + v;
            const bool up = c > to[i] + 1e-7f;
            to[i] = up ? c : to[i];
            who[i] = up ? id : who[i];
          }
        }
      }
      for (int w = room; w > 0 && static_cast<int>(lanes.size()) < kMaxLanes;) {
        if (pick[w] < 0) break;
        lanes.push_back(pick[w]);
        w -= L[pick[w]].units;
      }
      double value = 0;
      for (int k : lanes) {
        a[I.kind[L[k].a]] += rate[k];
        a[I.kind[L[k].b]] += rate[k];
      }
      for (int t = 0; t < K; ++t) value += pi[t] * a[t];
      if (value <= 1 + 1e-6) break;
    }
    int out_row = -1;
    double step = std::numeric_limits<double>::infinity();
    for (int r = 0; r < K; ++r) {
      u[r] = 0;
      for (int t = 0; t < K; ++t) u[r] += inv[r * K + t] * a[t];
      if (u[r] > 1e-9 && x[r] / u[r] < step) {
        step = x[r] / u[r];
        out_row = r;
      }
    }
    if (out_row < 0) break;
    for (int t = 0; t < K; ++t) inv[out_row * K + t] /= u[out_row];
    for (int r = 0; r < K; ++r)
      if (r != out_row && u[r] != 0) {
        for (int t = 0; t < K; ++t) inv[r * K + t] -= u[r] * inv[out_row * K + t];
        x[r] = std::max(0.0, x[r] - u[r] * step);
      }
    x[out_row] = step;
    col[out_row] = std::move(lanes);
  }
  for (int r = 0; r < K; ++r) {
    if (col[r].empty() || x[r] < 1e-6) continue;
    out.bound += x[r];
    out.blocks.push_back(to_block(col[r], x[r]));
  }
  out.price.assign(pi.begin(), pi.end());
  for (double& v : out.price) v = std::max(0.0, v);
  return !out.blocks.empty();
}

// Dựng sơ đồ thật từ dãy khối: trong mỗi khối luôn thêm mảnh vào làn đang thấp nhất, thả xuống tới khi chạm.
class Builder {
 public:
  Builder(const LaneInput& in, const std::vector<Lane>& lanes, const std::vector<double>& price)
      : I(in), L(lanes), price_(price), K(static_cast<int>(in.need.size())), last_(in.need.size()), left_(in.need.size()), col_(static_cast<float>(kSky / in.width)) {}
  std::vector<LanePiece> p;  // kết quả của lần dựng gần nhất
  double len = 0;            // đỉnh cao nhất

  // Điểm của dãy khối. from: các khối trước đó giống hệt bản đã keep(), khỏi dựng lại. most: chắc chắn tệ hơn mức này thì bỏ dở (trả vô cùng).
  double cost(const std::vector<Block>& B, int from = 0, double most = 1e300) {
    const int Q = static_cast<int>(B.size());
    std::fill(last_.begin(), last_.end(), -1);
    for (int q = 0; q < Q; ++q)
      for (int i = 0; i < B[q].n; ++i) last_[I.kind[L[B[q].s[i].lane].a]] = last_[I.kind[L[B[q].s[i].lane].b]] = q;
    // Loại nào đổi khối cuối cùng thì các khối từ mốc sớm hơn cũng có thể đổi theo.
    for (int t = 0; t < K; ++t) {
      if (last_[t] < 0) return 1e300;
      if (from > 0 && last_[t] != kept_last_[t]) from = std::min({from, last_[t], kept_last_[t]});
    }
    marks_.resize(static_cast<size_t>(Q) + 1);
    if (from > 0) {
      std::copy(kept_marks_.begin(), kept_marks_.begin() + from, marks_.begin());
      const Mark& m = kept_marks_[from];
      p.assign(kept_.begin(), kept_.begin() + m.at);
      crest_.assign(kept_crest_.begin(), kept_crest_.begin() + m.at);
      std::copy(m.left.begin(), m.left.end(), left_.begin());
      sky_ = m.sky;
    } else {
      p.clear();
      crest_.clear();
      left_ = I.need;
      sky_.fill(0);
    }
    double end = 0;
    for (int q = 0; q < Q; ++q) {
      end += B[q].len;
      if (q < from) continue;
      Mark& m = marks_[q];
      m.at = p.size();
      m.left = left_;
      m.sky = sky_;
      block(B[q], q, static_cast<float>(end));
      double mean = 0;  // vải đã dùng trung bình, cộng phần ít nhất còn cần cho các mảnh chưa xếp
      for (float v : sky_) mean += v;
      mean /= kSky;
      for (int t = 0; t < K; ++t) mean += price_[t] * left_[t];
      if (mean > most) return 1e300;
    }
    for (int c : left_)  // khối quá nhiều làn mỏng thì có làn không được dựng
      if (c > 0) return 1e300;
    len = crest_.empty() ? 0 : crest_.back();
    double sum = 0;
    for (float v : sky_) {
      const double r = v / len, r2 = r * r, r4 = r2 * r2;
      sum += r4 * r4;
    }
    return 0.5 * len * (1 + std::sqrt(std::sqrt(std::sqrt(sum / kSky))));  // nửa kia: trung bình bậc 8 của đường chân trời, như luyện kim hàng
  }
  void keep() {  // ghi lại bản vừa dựng để lần sau chỉ dựng tiếp từ khối thay đổi
    std::swap(kept_, p);
    std::swap(kept_crest_, crest_);
    std::swap(kept_marks_, marks_);
    kept_last_ = last_;
  }
  const std::vector<LanePiece>& kept() const { return kept_; }

 private:
  const LaneInput& I;
  const std::vector<Lane>& L;
  const std::vector<double>& price_;
  const int K;
  std::vector<int> last_, left_, kept_last_;  // khối cuối cùng có loại này; số mảnh còn phải xếp
  const float col_;                           // số cột chân trời trên mỗi mm khổ
  std::array<float, kSky> sky_{};
  struct Mark {  // trạng thái khi bắt đầu một khối
    size_t at = 0;
    std::vector<int> left;
    std::array<float, kSky> sky;
  };
  std::vector<Mark> marks_, kept_marks_;
  std::vector<LanePiece> kept_;
  std::vector<float> crest_, kept_crest_;  // đỉnh cao nhất của các mảnh từ đầu tới mảnh này
  struct Run {  // một làn đang dựng
    int shape[2];
    float x[2], half;
    int next, prev, own[3], u0, u1;  // ba mảnh gần nhất của làn; đoạn under_ là các mảnh của khối trước nằm dưới làn
    float under;                     // đỉnh cao nhất của các mảnh đó
  };
  Run run_[kMaxLanes];
  float front_[kMaxLanes];  // vô cùng: làn đã dừng
  std::vector<int> under_;

  float touch(int k, int s, float x, float half, float y) const {
    const LanePiece& o = p[k];
    const float dx = x - o.x;
    return std::fabs(dx) < half + 0.5f * I.w[o.shape] ? std::max(y, o.y + I.height(o.shape, s, dx)) : y;
  }

  void block(const Block& b, int q, float end) {
    float at = 0;
    const float slack = std::max(0.0f, static_cast<float>(I.width) - wide_of(b, L));
    int n = 0;
    under_.clear();
    for (int i = 0; i < b.n; ++i) {
      const Lane& l = L[b.s[i].lane];
      const bool turn = b.s[i].turn && I.flip[l.a] >= 0 && I.flip[l.b] >= 0;
      const float dc = turn ? -l.dc : l.dc;
      if (i == b.slack_at) at += slack;
      for (int m = 0; m < b.s[i].many && n < kMaxLanes; ++m, ++n, at += l.wide) {
        Run& r = run_[n];
        r.shape[0] = turn ? I.flip[l.a] : l.a;
        r.shape[1] = turn ? I.flip[l.b] : l.b;
        r.x[0] = at - std::min(-0.5f * I.w[l.a], dc - 0.5f * I.w[l.b]);
        r.x[1] = r.x[0] + dc;
        r.half = 0.5f * l.period;
        r.next = b.s[i].phase;
        r.prev = r.own[0] = r.own[1] = r.own[2] = -1;
        const int c0 = std::clamp(static_cast<int>((at + 2) * col_), 0, kSky - 1), c1 = std::clamp(static_cast<int>((at + l.wide - 2) * col_), c0, kSky - 1);
        float hi = 0, lo = 1e30f;
        for (int c = c0; c <= c1; ++c) {
          hi = std::max(hi, sky_[c]);
          lo = std::min(lo, sky_[c]);
        }
        front_[n] = r.under = hi;
        r.u0 = static_cast<int>(under_.size());
        for (size_t k = p.size(); k-- > 0 && crest_[k] > lo - 60;) {
          const float h = 0.5f * I.w[p[k].shape];
          const float top = p[k].y + I.y1[p[k].shape];
          if (p[k].x + h > at && p[k].x - h < at + l.wide && top > lo - 60) {
            under_.push_back(static_cast<int>(k));
            r.under = std::max(r.under, top);
          }
        }
        r.u1 = static_cast<int>(under_.size());
      }
    }
    while (n > 0) {
      const int i = static_cast<int>(std::min_element(front_, front_ + n) - front_);
      if (front_[i] > 1e29f) break;
      Run& r = run_[i];
      auto may = [&](int side) {  // loại không còn ở khối nào sau thì phải xếp hết ở đây
        const int t = I.kind[r.shape[side]];
        return left_[t] > 0 && (last_[t] == q || front_[i] + r.half <= end);
      };
      int side = r.next;
      if (!may(side)) side ^= 1;
      if (!may(side)) {
        front_[i] = 1e30f;
        continue;
      }
      int s = r.shape[side];
      if (s == r.prev && r.shape[0] != r.shape[1] && I.flip[s] >= 0) s = I.flip[s];  // hết loại kia: một loại tự xen kẽ xuôi ngược
      const float x = r.x[side], half = 0.5f * I.w[s];
      float y = -I.y0[s];
      for (int k : r.own)
        if (k >= 0) y = touch(k, s, x, half, y);
      if (r.under + 1 > y + I.y0[s])
        for (int k = r.u0; k < r.u1; ++k) y = touch(under_[k], s, x, half, y);
      const float top = y + I.y1[s];
      r.own[2] = r.own[1];
      r.own[1] = r.own[0];
      r.own[0] = static_cast<int>(p.size());
      p.push_back({s, x, y});
      crest_.push_back(crest_.empty() ? top : std::max(crest_.back(), top));
      const int c0 = std::clamp(static_cast<int>((x - half) * col_ + 0.5f), 0, kSky - 1), c1 = std::clamp(static_cast<int>((x + half) * col_ - 0.5f), c0, kSky - 1);
      for (int c = c0; c <= c1; ++c) sky_[c] = std::max(sky_[c], top);
      --left_[I.kind[s]];
      front_[i] = top;
      r.prev = s;
      r.next = side ^ 1;
    }
  }
};

// Sắp lại các bó làn của b theo độ cao của bó cùng kiểu (hoặc cùng bề rộng) ở khối o; bó không có bạn thì giữ độ cao cũ.
void align(Block& b, const Block& o, const std::vector<Lane>& L, Rng& rng) {
  std::array<float, kMaxStrips> aim, there;
  std::array<bool, kMaxStrips> used{};
  float at = 0;
  for (int k = 0; k < o.n; ++k) {
    const float w = o.s[k].many * L[o.s[k].lane].wide;
    there[k] = at + 0.5f * w;
    at += w;
  }
  at = 0;
  const bool turn = rng.uni() < 0.5;
  for (int i = 0; i < b.n; ++i) {
    const float w = b.s[i].many * L[b.s[i].lane].wide;
    aim[i] = at + 0.5f * w;
    at += w;
    for (int pass = 0, found = 0; pass < 2 && !found; ++pass)
      for (int k = 0; k < o.n && !found; ++k) {
        if (used[k] || (pass == 0 ? b.s[i].lane != o.s[k].lane : std::fabs(o.s[k].many * L[o.s[k].lane].wide - w) > 25)) continue;
        used[k] = true;
        aim[i] = there[k];
        if (pass == 0 && turn) b.s[i].turn = o.s[k].turn;
        found = 1;
      }
  }
  std::array<int, kMaxStrips> order;
  for (int i = 0; i < b.n; ++i) order[i] = i;
  std::stable_sort(order.begin(), order.begin() + b.n, [&](int x, int y) { return aim[x] < aim[y]; });
  const Block was = b;
  for (int i = 0; i < b.n; ++i) b.s[i] = was.s[order[i]];
}

// Tỉ lệ các bước của tìm kiếm cục bộ, cộng dồn tới 1 (đo số mm vải rút được trên mỗi giây của từng bước, 24 đề).
enum Move { kOrder, kAlign, kSwap, kTurn, kLength, kSlack, kDrop, kExtend, kChange, kMoves };
constexpr double kShare[kMoves] = {20, 10, 15, 15, 12, 2, 4, 8, 5};

}  // namespace

LaneLayout build_lanes(const LaneInput& in, uint64_t seed, double noise, Deadline dl) {
  LaneLayout best;
  Rng rng(seed);
  const std::vector<Lane> L = make_lanes(in);
  Plan plan;
  if (L.empty() || L.size() > 32000 || !plan_blocks(in, L, rng, noise, dl, plan)) return best;
  best.bound = plan.bound;
  std::vector<Block> cur = plan.blocks, trial;
  const float width = static_cast<float>(in.width);
  Builder B(in, L, plan.price);
  double cost = B.cost(cur);
  if (cost >= 1e300) return best;
  best.items = B.p;
  best.len = B.len;
  B.keep();
  using Clock = std::chrono::steady_clock;
  const auto t0 = Clock::now();
  const double span = std::max(1e-3, std::chrono::duration<double>(dl.t - t0).count());
  double temp = 0;
  double shares = 0;
  for (double v : kShare) shares += v;
  for (long long it = 0;; ++it) {
    if ((it & 31) == 0) {
      const double left = 1 - std::chrono::duration<double>(Clock::now() - t0).count() / span;
      if (left <= 0) {
        best.tries = it;
        break;
      }
      temp = 0.5 + 10 * left * left;
    }
    trial = cur;
    int move = 0;
    for (double u = shares * rng.uni(); move < kMoves - 1 && u >= kShare[move]; ++move) u -= kShare[move];
    const size_t n = trial.size(), i = rng.below(n);
    size_t from = i;  // khối đầu tiên bị đổi
    Block& b = trial[i];
    if (move == kOrder) {  // đổi thứ tự khối
      const size_t j = rng.below(n);
      if (i == j) continue;
      from = std::min(i, j);
      if (rng.uni() < 0.5) std::swap(trial[i], trial[j]);
      else if (i < j) std::rotate(trial.begin() + i, trial.begin() + i + 1, trial.begin() + j + 1);
      else std::rotate(trial.begin() + j, trial.begin() + i, trial.begin() + i + 1);
    } else if (move == kAlign) {  // xếp các bó thẳng hàng với bó giống nó ở khối bên cạnh
      if (n < 2) continue;
      align(b, trial[i == 0 ? 1 : i + 1 == n ? i - 1 : rng.uni() < 0.5 ? i - 1 : i + 1], L, rng);
    } else if (move == kSwap) {  // đổi chỗ hai bó, hoặc đưa một bó tới chỗ khác
      const size_t x = rng.below(b.n), y = rng.below(b.n);
      if (x == y) continue;
      if (rng.uni() < 0.5) std::swap(b.s[x], b.s[y]);
      else if (x < y) std::rotate(b.s + x, b.s + x + 1, b.s + y + 1);
      else std::rotate(b.s + y, b.s + x, b.s + x + 1);
    } else if (move == kTurn) {  // xoay cả bó, hoặc bắt đầu bằng khuôn kia
      Strip& s = b.s[rng.below(b.n)];
      if (rng.uni() < 0.5) s.turn ^= 1;
      else s.phase ^= 1;
    } else if (move == kLength) {  // khối dài thêm hoặc ngắn bớt
      b.len = std::max(20.0f, b.len + static_cast<float>(160 * (rng.uni() - 0.5)));
    } else if (move == kSlack) {
      b.slack_at = static_cast<int>(rng.below(b.n + 1));
    } else if (move == kDrop) {  // bỏ khối, các khối khác nhận số mảnh của nó
      if (n < 2) continue;
      const float share = b.len / static_cast<float>(n - 1);
      trial.erase(trial.begin() + i);
      for (Block& c : trial) c.len += share;
      from = 0;
    } else if (move == kExtend) {  // kéo dài một bó của khối bên cạnh sang khối này
      if (n < 2) continue;
      const Block& o = trial[i == 0 ? 1 : i + 1 == n ? i - 1 : rng.uni() < 0.5 ? i - 1 : i + 1];
      const Strip t = o.s[rng.below(o.n)];
      Strip& s = b.s[rng.below(b.n)];
      const float room = width - wide_of(b, L) + s.many * L[s.lane].wide;
      const int many = std::min<int>(t.many, static_cast<int>(room / L[t.lane].wide));
      if (many < 1 || t.lane == s.lane) continue;
      s = t;
      s.many = static_cast<int16_t>(many);
    } else {  // đổi một bó lấy làn khác vừa chỗ
      const int x = static_cast<int>(rng.below(b.n));
      const float room = width - wide_of(b, L) + b.s[x].many * L[b.s[x].lane].wide;
      int other = -1;
      for (int t = 0; t < 40 && other < 0; ++t) {
        const int k = static_cast<int>(rng.below(L.size()));
        if (L[k].wide <= room && std::fmod(room, L[k].wide) < 40) other = k;
      }
      if (other < 0) continue;
      b.s[x].lane = static_cast<int16_t>(other);
      b.s[x].many = static_cast<int16_t>(std::min<int>(kMaxLanes / 2, static_cast<int>(room / L[other].wide)));
    }
    const double limit = cost - temp * std::log(rng.uni() + 1e-12), c = B.cost(trial, static_cast<int>(from), limit);
    if (c > limit) continue;
    std::swap(cur, trial);
    cost = c;
    if (B.len < best.len) {
      best.items = B.p;
      best.len = B.len;
    }
    B.keep();
  }
  return best;
}
