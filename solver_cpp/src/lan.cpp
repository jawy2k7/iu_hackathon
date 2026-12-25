#include "lan.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <unordered_map>

namespace {

constexpr double kUnit = 0.25;     // bước chia khổ vải của bài toán cái túi (mm); làn được làm tròn lên nên bước thô làm hụt khổ
constexpr double kSpread = 60.0;   // hai khuôn của một làn lệch nhau làm làn rộng thêm tối đa chừng này (mm), xem thêm LaneStyle::stagger
constexpr float kApart = 0.01f;    // hai làn kề nhau cách thêm chừng này, để sai số số thực không làm mảnh hai bên thành che nhau
constexpr float kTouch = 0.004f;   // hai mảnh lệch nhau ngang chưa đủ chừng này thì vẫn coi là che nhau (nhỏ hơn kApart)
constexpr double kBetter = 0.997;  // làn rộng hơn phải có chu kỳ ngắn hơn ít nhất chừng này lần thì mới giữ
constexpr int kMaxLanes = 128;     // số làn tối đa của một khối
constexpr int kMaxStrips = 32;     // số bó tối đa của một khối
constexpr int kSky = 128;          // số cột của đường chân trời
constexpr int kStack = 8;          // bó có tối đa chừng này làn
constexpr float kNear = 1.03f;     // các làn có chu kỳ chênh nhau dưới chừng này lần thì được ghép thành bó
constexpr float kDeep = 0.75f;     // làn lấn vào làn bên cạnh tối đa chừng này phần bề rộng
constexpr float kLeast = 12.0f;    // lấn được ít hơn chừng này (mm) thì không đáng phải chạy cùng nhịp
constexpr float kEnds = 1200.0f;   // hai làn lệch pha d mm thì làn sau mất 2 * d / kEnds năng suất, vì hai đầu bó bị răng cưa
constexpr size_t kLooms = 24;      // số nhóm chu kỳ được dựng kỹ
constexpr size_t kNodes = 32;      // số làn tối đa của một nhóm
constexpr float kSafe = 1.5f;      // dựng khối: các bó chạy riêng tới khi còn cách chỗ hết mảnh chừng này chu kỳ (xem Builder::block)
constexpr size_t kTable = 25000;   // quy hoạch được dùng tối đa chừng này bó
constexpr double kJitter = 0.02;   // quy hoạch lại cho một lượt tìm mới: xê dịch năng suất các bó chừng này để ra nghiệm khác
constexpr size_t kExtra = 5000;    // tìm kiếm tạo thêm chừng này bó thì dọn các bó không còn dùng (số thứ tự bó phải vừa int16)

// Làn đơn: xen kẽ khuôn a và b (có thể là một khuôn lặp lại); tâm b lệch ngang dc so với tâm a; mỗi `period` mm vải có một a và một b.
struct Lane {
  int a, b;
  float dc, left, right, period;  // left, right: làn rộng ra hai bên tâm a chừng này
  bool lone = false;              // đứng một mình cũng đáng dùng (không thì chỉ để ghép bó)
  float yield = 1;                // LP chỉ tính chừng này phần năng suất, xem LaneStyle::block
};

struct Part {  // một làn nằm trong bó
  int a, b;
  float dc, x;       // x: tâm a tính từ mép trái bó
  float keep = 1;    // LP chỉ tính chừng này phần năng suất của làn: Lane::yield, và làn lệch pha với làn bên trái thì hai đầu tấm bị răng cưa
};

// Bó: một hoặc nhiều làn cùng chu kỳ lấn vào nhau.
struct Bundle {
  int n = 1, units = 0;  // số làn; bề rộng làm tròn lên theo kUnit
  float wide = 0, period = 0;
  bool turns = true;     // xoay cả bó 180 độ thì ra bó khác (mọi khuôn đều có bản xoay)
  int loom = -1;         // nhóm chu kỳ và dãy nút đã ghép thành bó (-1: làn đơn)
  std::array<uint8_t, kStack> path{};
  std::array<Part, kStack> part;
  std::array<uint8_t, 2 * kStack> seq{{0, 1}};  // thứ tự thả trong một chu kỳ: 2 * số thứ tự làn + (1: khuôn b)
};

// Các làn đáng giữ của từng cặp khuôn: cùng bề rộng thì chu kỳ ngắn nhất, rộng hơn thì chu kỳ phải ngắn hơn.
// lone: còn tốt nhất trong cả cặp loại. Làn chỉ tốt trong cặp khuôn (thí dụ một mảnh lặp cùng chiều) vẫn có thể lấn sâu vào làn bên cạnh.
std::vector<Lane> make_lanes(const LaneInput& I, const LaneStyle& style) {
  const int kinds = static_cast<int>(I.need.size()), room = static_cast<int>(I.width / kUnit + 1e-6);
  std::vector<std::vector<int>> of(static_cast<size_t>(kinds));
  for (int i = 0; i < I.n; ++i) of[I.kind[i]].push_back(i);
  std::vector<Lane> out, best;
  std::vector<float> least;  // chu kỳ ngắn nhất của cặp loại với mỗi bề rộng
  Lane none{};
  none.period = std::numeric_limits<float>::infinity();
  for (int s = 0; s < kinds; ++s)
    for (int t = s; t < kinds; ++t) {
      const size_t first = out.size();
      least.assign(static_cast<size_t>(room) + 1, none.period);
      for (int a : of[s]) {
        if (I.flip[a] >= 0 && I.flip[a] < a) continue;  // cả làn xoay 180 độ thì vẫn là làn đó
        for (int b : of[t]) {
          best.assign(static_cast<size_t>(room) + 1, none);
          const float ha = 0.5f * I.w[a], hb = 0.5f * I.w[b];
          const float alone = std::max(I.height(a, a, 0), I.height(b, b, 0));  // cách một mảnh thì vẫn không được chạm nhau
          const float spread = static_cast<float>(std::max(kSpread, style.stagger * std::max(I.y1[a] - I.y0[a], I.y1[b] - I.y0[b])));
          const float far = spread + std::fabs(ha - hb);
          for (float dc = -std::floor(far / 2) * 2; dc <= far; dc += 2) {
            const float left = std::max(ha, hb - dc), right = std::max(ha, hb + dc), wide = left + right + kApart;
            if (wide > 2 * std::max(ha, hb) + spread || wide > I.width || std::fabs(dc) > ha + hb - 4) continue;
            const float period = std::max(I.height(a, b, dc) + I.height(b, a, -dc), alone);
            const int units = std::max(1, static_cast<int>(std::ceil(wide / kUnit - 1e-3)));
            if (units <= room && period < best[units].period) best[units] = {a, b, dc, left, right, period};
          }
          float low = none.period;
          for (int w = 0; w <= room; ++w)
            if (best[w].period < low * kBetter) {
              low = best[w].period;
              least[w] = std::min(least[w], low);
              out.push_back(best[w]);
            }
        }
      }
      for (int w = 1; w <= room; ++w) least[w] = std::min(least[w], least[w - 1]);
      for (size_t k = first; k < out.size(); ++k) {
        Lane& l = out[k];
        const int units = std::max(1, static_cast<int>(std::ceil((l.left + l.right + kApart) / kUnit - 1e-3)));
        // Ở đầu khối, làn hụt trung bình nửa bước của nó; hai bên lệch nhau thì bên này còn hụt thêm nửa chu kỳ ở phần không chồng lên bên kia.
        if (style.block > 0) l.yield = static_cast<float>(std::max(0.5, 1 - l.period * (0.25 + 0.5 * std::fabs(l.dc) / (l.left + l.right)) / style.block));
        l.lone = l.period <= least[units] && (units == 0 || l.period < least[units - 1] * kBetter);
      }
    }
  return out;
}

Lane turned(const LaneInput& I, const Lane& l) { return {I.flip[l.a], I.flip[l.b], -l.dc, l.right, l.left, l.period, l.lone, l.yield}; }

// Đặt làn y bên phải làn x, cả hai kéo về chu kỳ P. Tìm khoảng cách ngang (giữa hai tâm a) ngắn nhất mà vẫn còn một độ lệch pha
// để hai chuỗi mảnh không chạm nhau. lag: làn y cao hơn làn x chừng này.
// keep: xem Part.
void weave(const LaneInput& I, const Lane& x, const Lane& y, float P, float stride, float& dist, float& lag, float& keep) {
  struct Q { int s; float x, y; };
  auto up = [&](const Lane& l) { return 0.5f * (I.height(l.a, l.b, l.dc) + P - I.height(l.b, l.a, -l.dc)); };
  const Q ps[2] = {{x.a, 0, 0}, {x.b, x.dc, up(x)}}, qs[2] = {{y.a, 0, 0}, {y.b, y.dc, up(y)}};
  const float far = x.right + y.left;
  dist = far + kApart;
  lag = 0;
  const float least = far - kDeep * std::min(x.left + x.right, y.left + y.right);
  float lo[4], hi[4];
  // Các độ lệch pha bị cấm khi hai làn cách nhau D: q phải cao hơn p ít nhất hi, hoặc thấp hơn p ít nhất -lo (lặp lại theo chu kỳ).
  // Trả số khoảng cấm; -1: cấm hết.
  auto bars = [&](float D) {
    int n = 0;
    for (const Q& p : ps)
      for (const Q& q : qs) {
        const float d = D + q.x - p.x;
        if (std::fabs(d) >= 0.5f * (I.w[p.s] + I.w[q.s]) + kTouch) continue;
        hi[n] = I.height(p.s, q.s, d) - (q.y - p.y);
        lo[n] = -I.height(q.s, p.s, -d) - (q.y - p.y);
        if (hi[n] - lo[n] > P - 0.05f) return -1;
        n += hi[n] > lo[n];
      }
    return n;
  };
  auto free = [&](float t, int n) {
    for (int j = 0; j < n; ++j) {
      const float r = t - lo[j] - P * std::floor((t - lo[j]) / P);
      if (r > 0.01f && r < hi[j] - lo[j] - 0.01f) return false;
    }
    return true;
  };
  for (float D = 2 * std::floor(0.5f * far - 1); D > least; D -= stride) {  // số chẵn: đúng giữa ô của bảng độ cao
    const int n = bars(D);
    bool ok = n == 0;
    for (int i = 0; i < n && !ok; ++i) ok = free(hi[i], n);
    if (!ok) break;
    dist = D;
  }
  keep = 1;
  if (far - dist < kLeast) {
    dist = far + kApart;
    return;
  }
  const int n = bars(dist);
  float off = P;  // hai làn có mảnh nào đáy gần ngang nhau tới chừng này; lấy độ lệch pha cho số nhỏ nhất
  auto look = [&](float t) {
    if (!free(t, n)) return;
    float gap = P;
    for (const Q& p : ps)
      for (const Q& q : qs) {
        float r = (q.y + t + I.y0[q.s]) - (p.y + I.y0[p.s]);
        r -= P * std::floor(r / P);
        gap = std::min(gap, std::min(r, P - r));
      }
    if (gap < off - 1e-3f) {
      off = gap;
      lag = t - P * std::floor(t / P);
    }
  };
  for (int i = 0; i < n; ++i) {
    look(hi[i]);
    look(lo[i]);
  }
  for (const Q& p : ps)
    for (const Q& q : qs) look((p.y + I.y0[p.s]) - (q.y + I.y0[q.s]));
  keep = std::max(0.5f, 1 - 2 * off / kEnds);
}

// Thả bó theo thứ tự seq lên sàn phẳng; trả số mm mỗi chu kỳ khi đã chạy đều.
float pace(const LaneInput& I, const Bundle& l) {
  struct { int s; float x, y; } last[kStack][3];
  int seen[kStack] = {};
  float early = 0, top = 0;
  for (int round = 0; round < 12; ++round) {
    top = -1e30f;
    for (int e = 0; e < 2 * l.n; ++e) {
      const int j = l.seq[e] >> 1, side = l.seq[e] & 1, s = side ? l.part[j].b : l.part[j].a;
      const float x = l.part[j].x + (side ? l.part[j].dc : 0);
      float y = -I.y0[s];
      for (int o = std::max(0, j - 2); o <= std::min(l.n - 1, j + 2); ++o)
        for (int k = 0; k < std::min(seen[o], 3); ++k) {
          const float d = x - last[o][k].x;
          if (std::fabs(d) < 0.5f * (I.w[s] + I.w[last[o][k].s]) + kTouch) y = std::max(y, last[o][k].y + I.height(last[o][k].s, s, d));
        }
      last[j][2] = last[j][1];
      last[j][1] = last[j][0];
      last[j][0] = {s, x, y};
      ++seen[j];
      top = std::max(top, y);
    }
    if (round == 3) early = top;
  }
  return (top - early) / 8;
}

Bundle alone(const LaneInput& I, const Lane& l) {
  Bundle b;
  b.wide = l.left + l.right + kApart;
  b.units = std::max(1, static_cast<int>(std::ceil(b.wide / kUnit - 1e-3)));
  b.period = l.period;
  b.turns = I.flip[l.a] >= 0 && I.flip[l.b] >= 0 && I.flip[l.a] != l.b;
  b.part[0] = {l.a, l.b, l.dc, l.left, l.yield};
  return b;
}

// Các làn có chu kỳ gần bằng nhau, để ghép thành bó nhiều loại.
struct Loom {
  float period;
  std::vector<Lane> node;
  std::vector<int> add;         // add[x * n + y]: bó rộng thêm chừng này đơn vị khi đặt y ngay bên phải x
  std::vector<float> dist, lag, keep;  // xem weave
  int least = 0;                // số nhỏ nhất trong add
  std::vector<int> own;         // bề rộng của từng nút khi đứng một mình (đơn vị)
};

// Ghép dãy nút thành bó. Thứ tự thả: trong mẫu lặp, mảnh nào tựa lên mảnh nào thì phải thả sau mảnh đó. Thả đúng thứ tự ấy
// thì mảnh nào cũng dừng ở chỗ không cao hơn trong mẫu, nên bó giữ được nhịp.
Bundle join(const LaneInput& I, const Loom& m, int loom, const std::vector<int>& path, bool check = true) {
  float P = 0;  // chu kỳ ngắn nhất chung cho các làn này (không dài hơn chu kỳ của nhóm)
  for (int k : path) P = std::max(P, m.node[k].period);
  Bundle b;
  b.n = static_cast<int>(std::min<size_t>(path.size(), kStack));
  b.loom = loom;
  for (int i = 0; i < b.n; ++i) b.path[i] = static_cast<uint8_t>(path[i]);
  std::array<float, 2 * kStack> y{}, at{};  // chỗ của từng mảnh trong mẫu lặp: dọc, ngang
  std::array<int, 2 * kStack> shape{};
  float x = m.node[path[0]].left, lag = 0, keep = 1;
  for (int i = 0; i < b.n; ++i) {
    const Lane& l = m.node[path[i]];
    if (i) {
      float dist, more;
      weave(I, m.node[path[i - 1]], l, P, 2, dist, more, keep);
      x += dist;
      lag += more;
    }
    b.part[i] = {l.a, l.b, l.dc, x, keep * l.yield};
    b.turns = b.turns && I.flip[l.a] >= 0 && I.flip[l.b] >= 0;
    shape[2 * i] = l.a;
    shape[2 * i + 1] = l.b;
    at[2 * i] = x;
    at[2 * i + 1] = x + l.dc;
    y[2 * i] = lag;
    y[2 * i + 1] = lag + 0.5f * (I.height(l.a, l.b, l.dc) + P - I.height(l.b, l.a, -l.dc));
    b.wide = std::max(b.wide, x + l.right + kApart);
  }
  if (b.n == 1 && I.flip[b.part[0].a] == b.part[0].b) b.turns = false;
  b.units = std::max(1, static_cast<int>(std::ceil(b.wide / kUnit - 1e-3)));
  struct Arc { int from, to; float gain; };  // y[to] phải lớn hơn y[from] ít nhất gain
  std::vector<Arc> arcs;
  const float eps = P / static_cast<float>(8 * b.n);
  for (int p = 0; p < 2 * b.n; ++p)
    for (int q = p + 1; q < std::min(2 * b.n, (p / 2 + 3) * 2); ++q) {
      const float d = at[q] - at[p];
      if (std::fabs(d) >= 0.5f * (I.w[shape[p]] + I.w[shape[q]]) + kTouch) continue;
      const float k = std::ceil((I.height(shape[p], shape[q], d) - (y[q] - y[p]) - 0.1f) / P);  // q của k chu kỳ sau là mảnh đầu tiên nằm trên p
      arcs.push_back({p, q, eps - k * P});
      arcs.push_back({q, p, eps + (k - 1) * P});
    }
  bool moved = true;
  for (int round = 0; round < 4 * b.n && moved; ++round) {
    moved = false;
    for (const Arc& c : arcs)
      if (y[c.to] < y[c.from] + c.gain - 1e-3f) {
        y[c.to] = y[c.from] + c.gain;
        moved = true;
      }
  }
  for (int e = 0; e < 2 * b.n; ++e) {
    y[e] -= P * std::floor(y[e] / P);
    b.seq[e] = static_cast<uint8_t>(e);
  }
  std::sort(b.seq.begin(), b.seq.begin() + 2 * b.n, [&](int p, int q) { return y[p] < y[q]; });
  b.period = check || moved ? pace(I, b) : P;
  return b;
}

struct Strip {  // bó `many` làn giống nhau nằm cạnh nhau
  int16_t lane = 0, many = 1;
  uint8_t turn = 0;   // 1: cả bó xoay 180 độ
  uint8_t phase = 0;  // bắt đầu từ chỗ này trong thứ tự thả của bó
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

float wide_of(const Block& b, const std::vector<Bundle>& L) {
  float w = 0;
  for (int i = 0; i < b.n; ++i) w += b.s[i].many * L[b.s[i].lane].wide;
  return w;
}

struct Plan {
  std::vector<Block> blocks;
  std::vector<double> price;  // giá đối ngẫu: mỗi mảnh của loại này tốn ít nhất chừng này mm vải
  double bound = 0;
  std::vector<std::vector<int>> col;  // cơ sở cuối cùng: các bó của từng cột (rỗng: cột bù của loại spare)
  std::vector<int> spare;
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

// Nhóm các làn có chu kỳ từ P / kNhip tới P. most: số làn tối đa; stride: bước dò độ lấn (mm); unit: bước chia khổ (mm).
Loom make_loom(const LaneInput& I, const std::vector<Lane>& lanes, const std::vector<double>& pi, float P, size_t most, float stride, double unit) {
  Loom m;
  m.period = P;
  std::vector<std::pair<double, int>> pick;
  for (size_t k = 0; k < lanes.size(); ++k) {
    const Lane& l = lanes[k];
    if (l.period <= P && l.period * kNear > P) pick.push_back({l.yield * (pi[I.kind[l.a]] + pi[I.kind[l.b]]) / (l.left + l.right), static_cast<int>(k)});
  }
  std::sort(pick.begin(), pick.end(), std::greater<>());
  // Ưu tiên làn tốt nhất của mỗi cặp khuôn, rồi tới làn thứ nhì...: làn thưa khi đứng một mình có thể lại cài sâu nhất.
  std::vector<int> seen(static_cast<size_t>(I.n) * I.n, 0);
  for (auto& [v, k] : pick) v -= 1000.0 * seen[static_cast<size_t>(lanes[k].a) * I.n + lanes[k].b]++;
  std::sort(pick.begin(), pick.end(), std::greater<>());
  if (pick.size() > most) pick.resize(most);
  for (const auto& [v, k] : pick) {
    const Lane& l = lanes[static_cast<size_t>(k)];
    m.node.push_back(l);
    if (I.flip[l.a] >= 0 && I.flip[l.b] >= 0 && I.flip[l.a] != l.b) m.node.push_back(turned(I, l));
  }
  const size_t N = m.node.size();
  m.add.resize(N * N);
  m.dist.resize(N * N);
  m.lag.resize(N * N);
  m.keep.resize(N * N);
  m.least = 1 << 30;
  for (const Lane& l : m.node) m.own.push_back(std::max(1, static_cast<int>(std::ceil((l.left + l.right + kApart) / unit - 1e-3))));
  for (size_t x = 0; x < N; ++x)
    for (size_t y = 0; y < N; ++y) {
      weave(I, m.node[x], m.node[y], P, stride, m.dist[x * N + y], m.lag[x * N + y], m.keep[x * N + y]);
      m.add[x * N + y] = std::max(1, static_cast<int>(std::ceil((m.dist[x * N + y] - m.node[x].right + m.node[y].right) / unit - 1e-3)));
      m.least = std::min(m.least, m.add[x * N + y]);
    }
  return m;
}

// Dãy nút cạnh nhau (rộng w đơn vị) và phần khổ còn lại (giá spare[room - w]) có tổng giá cao nhất.
double best_path(const LaneInput& I, const Loom& m, const std::vector<double>& pi, const std::vector<float>& spare, std::vector<int>& path) {
  const size_t N = m.node.size(), W = spare.size();
  static thread_local std::vector<float> f;
  static thread_local std::vector<int> from;
  f.assign(N * W, -1e9f);
  from.assign(N * W, -1);
  std::vector<float> v(N);
  for (size_t y = 0; y < N; ++y) {
    v[y] = m.node[y].yield * static_cast<float>((pi[I.kind[m.node[y].a]] + pi[I.kind[m.node[y].b]]) / m.period);
    std::fill(f.begin() + y * W + std::min<size_t>(W, m.own[y]), f.begin() + (y + 1) * W, v[y]);
  }
  const int most_w = static_cast<int>(W);
  for (int w0 = 0; w0 < most_w; w0 += m.least)
    for (size_t y = 0; y < N; ++y)
      for (size_t x = 0; x < N; ++x) {
        const int add = m.add[x * N + y], w1 = std::min(most_w, w0 + m.least);
        const float* __restrict src = f.data() + x * W;
        float* __restrict to = f.data() + y * W;
        int* __restrict who = from.data() + y * W;
        const int id = static_cast<int>(x);
        const float gain = v[y] * m.keep[x * N + y];
        for (int w = std::max(w0, add); w < w1; ++w) {
          const float c = src[w - add] + gain;
          const bool up = c > to[w] + 1e-7f;
          to[w] = up ? c : to[w];
          who[w] = up ? id : who[w];
        }
      }
  double most = 0;
  int y = -1, w = 0;
  for (size_t k = 0; k < N; ++k)
    for (int c = 0; c < most_w; ++c)
      if (const double t = f[k * W + c] + spare[W - 1 - c]; t > most) {
        most = t;
        y = static_cast<int>(k);
        w = c;
      }
  path.clear();
  while (y >= 0) {
    path.push_back(y);
    const int x = from[y * W + w];
    if (x >= 0) w -= m.add[x * N + y];
    y = x;
  }
  std::reverse(path.begin(), path.end());
  return most;
}

// Các nhóm chu kỳ đáng ghép bó theo giá đối ngẫu pi: chấm mọi nhóm bằng một lượt ghép thô, rồi dựng kỹ các nhóm tốt nhất.
std::vector<Loom> make_looms(const LaneInput& I, const std::vector<Lane>& lanes, const std::vector<double>& pi, Deadline dl) {
  std::vector<float> periods;
  for (const Lane& l : lanes) periods.push_back(l.period);
  std::sort(periods.begin(), periods.end(), std::greater<>());
  constexpr double kCoarse = 4;
  const std::vector<float> none(static_cast<size_t>(I.width / kCoarse) + 1, 0.0f);
  std::vector<std::pair<double, float>> lead;
  std::vector<int> path;
  float next = std::numeric_limits<float>::infinity();
  for (float P : periods) {
    if (P > next || dl.expired()) continue;
    next = P / 1.01f;
    lead.push_back({best_path(I, make_loom(I, lanes, pi, P, 12, 8, kCoarse), pi, none, path), P});
  }
  std::sort(lead.begin(), lead.end(), std::greater<>());
  std::vector<Loom> out;
  for (const auto& [score, P] : lead) {
    if (out.size() >= kLooms || dl.expired()) break;
    out.push_back(make_loom(I, lanes, pi, P, kNodes, 2, kUnit));
  }
  return out;
}

// Ít vải nhất để đủ số mảnh mỗi loại: biến là bề dài của từng cách chia làn. Đơn hình với cột sinh dần bằng bài toán cái túi;
// khi không còn cột nào từ các bó đã có thì ghép bó mới. noise: xê dịch ngẫu nhiên năng suất của các bó để mỗi luồng được một
// nghiệm khác nhau. false: có loại không vừa khổ. Các bó mới được thêm vào L.
// from: lời giải trước, đi tiếp từ cơ sở của nó thì chỉ cần vài bước. pool: chỉ dùng chừng này bó đầu của L.
bool plan_blocks(const LaneInput& I, const std::vector<Lane>& lanes, std::vector<Bundle>& L, Rng& rng, double noise, bool mixed, Deadline dl, std::vector<Loom>& looms, Plan& out, const Plan* from = nullptr, size_t pool = std::numeric_limits<size_t>::max()) {
  const int K = static_cast<int>(I.need.size()), room = static_cast<int>(I.width / kUnit + 1e-6);
  std::vector<double> rate;
  auto add_rate = [&] { rate.push_back((1 + noise * (rng.uni() - 0.5)) / L[rate.size()].period); };
  while (rate.size() < std::min(pool, L.size())) add_rate();
  std::vector<std::vector<int>> col(static_cast<size_t>(K));  // các bó của cột cơ sở (rỗng: cột bù, thừa mảnh)
  std::vector<double> inv(static_cast<size_t>(K) * K, 0.0), x(K), pi(K), a(K), u(K);
  std::vector<int> spares(static_cast<size_t>(K), -1);
  const bool warm = from && [&] {  // nghịch đảo ma trận cơ sở cũ với năng suất mới; còn nghiệm không âm thì dùng
    std::vector<double> M(static_cast<size_t>(K) * 2 * K, 0.0);  // dòng: loại; cột: cột cơ sở, rồi ma trận đơn vị
    for (int r = 0; r < K; ++r) {
      M[r * 2 * K + K + r] = 1;
      if (from->col[r].empty()) M[from->spare[r] * 2 * K + r] = -1;
      for (int k : from->col[r])
        for (int q = 0; q < L[k].n; ++q) {
          M[I.kind[L[k].part[q].a] * 2 * K + r] += rate[k] * L[k].part[q].keep;
          M[I.kind[L[k].part[q].b] * 2 * K + r] += rate[k] * L[k].part[q].keep;
        }
    }
    for (int c = 0; c < K; ++c) {
      int most = c;
      for (int r = c + 1; r < K; ++r)
        if (std::fabs(M[r * 2 * K + c]) > std::fabs(M[most * 2 * K + c])) most = r;
      if (std::fabs(M[most * 2 * K + c]) < 1e-9) return false;
      std::swap_ranges(M.begin() + c * 2 * K, M.begin() + (c + 1) * 2 * K, M.begin() + most * 2 * K);
      const double d = M[c * 2 * K + c];
      for (int j = 0; j < 2 * K; ++j) M[c * 2 * K + j] /= d;
      for (int r = 0; r < K; ++r)
        if (const double f = M[r * 2 * K + c]; r != c && f != 0)
          for (int j = 0; j < 2 * K; ++j) M[r * 2 * K + j] -= f * M[c * 2 * K + j];
    }
    for (int r = 0; r < K; ++r) {
      x[r] = 0;
      for (int t = 0; t < K; ++t) x[r] += (inv[r * K + t] = M[r * 2 * K + K + t]) * I.need[t];
      if (x[r] < -1e-9) return false;
      x[r] = std::max(0.0, x[r]);
    }
    col = from->col;
    spares = from->spare;
    return true;
  }();
  if (from && !warm) std::fill(inv.begin(), inv.end(), 0.0);
  for (int t = 0; t < K && !warm; ++t) {
    double most = 0;
    for (size_t k = 0; k < rate.size(); ++k) {
      if (I.kind[L[k].part[0].a] != t || I.kind[L[k].part[0].b] != t) continue;
      const int fit = std::min(kMaxLanes, room / L[k].units);
      if (const double got = 2 * fit * rate[k] * L[k].part[0].keep; got > most) {
        most = got;
        col[t].assign(static_cast<size_t>(fit), static_cast<int>(k));
      }
    }
    if (most <= 0) return false;
    inv[t * K + t] = 1 / most;
    x[t] = I.need[t] / most;
  }
  std::vector<float> f(static_cast<size_t>(room) + 1);
  std::vector<int> pick(static_cast<size_t>(room) + 1), lanes_now, path;
  bool made = false;
  size_t turn = 0;
  auto fill = [&](int w) {  // các bó của lời giải cái túi khi khổ còn w
    while (w > 0 && pick[w] >= 0 && static_cast<int>(lanes_now.size()) < kMaxLanes) {
      lanes_now.push_back(pick[w]);
      w -= L[pick[w]].units;
    }
  };
  auto worth = [&] {  // cột lanes_now: số mảnh mỗi mm và giá
    std::fill(a.begin(), a.end(), 0.0);
    for (int k : lanes_now)
      for (int q = 0; q < L[k].n; ++q) {
        a[I.kind[L[k].part[q].a]] += rate[k] * L[k].part[q].keep;
        a[I.kind[L[k].part[q].b]] += rate[k] * L[k].part[q].keep;
      }
    double value = 0;
    for (int t = 0; t < K; ++t) value += pi[t] * a[t];
    return value;
  };
  for (int it = 0; it < 2000 && !dl.expired(); ++it) {
    std::fill(pi.begin(), pi.end(), 0.0);
    for (int r = 0; r < K; ++r)
      if (!col[r].empty())
        for (int t = 0; t < K; ++t) pi[t] += inv[r * K + t];
    lanes_now.clear();
    int bare = -1;
    const int spare = static_cast<int>(std::min_element(pi.begin(), pi.end()) - pi.begin());
    if (pi[spare] < -1e-9) {
      std::fill(a.begin(), a.end(), 0.0);
      a[spare] = -1;  // loại này đang bị ép vừa đúng số mảnh: cho thừa ra
      bare = spare;
    } else {
      std::fill(f.begin(), f.end(), 0.0f);
      std::fill(pick.begin(), pick.end(), -1);
      for (size_t k = 0; k < rate.size(); ++k) {
        double sum = 0;
        for (int q = 0; q < L[k].n; ++q) sum += L[k].part[q].keep * (pi[I.kind[L[k].part[q].a]] + pi[I.kind[L[k].part[q].b]]);
        const float v = static_cast<float>(sum * rate[k]);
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
      fill(room);
      if (worth() <= 1 + 1e-6) {
        if (!mixed) break;
        if (!made) {
          made = true;
          looms = make_looms(I, lanes, pi, dl);
        }
        bool found = false;
        for (size_t t = 0; t < looms.size() && !found && !dl.expired(); ++t) {
          const Loom& m = looms[(turn + t) % looms.size()];
          if (best_path(I, m, pi, f, path) <= 1 + 1e-4) continue;
          const size_t before = L.size();
          int used = 0;
          lanes_now.clear();
          for (size_t i = 0, j; i < path.size() && L.size() < kTable; i = j) {  // cắt ở chỗ hai làn không cài vào nhau
            const size_t N = m.node.size();
            for (j = i + 1; j < path.size() && j - i < kStack; ++j)
              if (m.dist[path[j - 1] * N + path[j]] > m.node[path[j - 1]].right + m.node[path[j]].left) break;
            const Bundle b = join(I, m, static_cast<int>(&m - looms.data()), std::vector<int>(path.begin() + i, path.begin() + j));
            if (used + b.units > room || !(b.period < 1e30f)) continue;
            used += b.units;
            L.push_back(b);
            add_rate();
            lanes_now.push_back(static_cast<int>(L.size()) - 1);
          }
          fill(room - used);
          if (worth() > 1 + 1e-5) {
            found = true;
            turn = (turn + t) % looms.size();
          } else {
            L.resize(before);
            rate.resize(before);
          }
        }
        if (!found) break;
      }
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
    col[out_row] = lanes_now;
    spares[out_row] = bare;
  }
  for (int r = 0; r < K; ++r) {
    if (col[r].empty() || x[r] < 1e-6) continue;
    out.bound += x[r];
    out.blocks.push_back(to_block(col[r], x[r]));
  }
  out.col = std::move(col);
  out.spare = std::move(spares);
  out.price.assign(pi.begin(), pi.end());
  for (double& v : out.price) v = std::max(0.0, v);
  return !out.blocks.empty();
}

// Dựng sơ đồ thật từ dãy khối: trong mỗi khối luôn thêm mảnh vào làn đang thấp nhất, thả xuống tới khi chạm.
class Builder {
 public:
  Builder(const LaneInput& in, const std::vector<Bundle>& lanes, const std::vector<double>& price)
      : I(in), L(lanes), price_(price), K(static_cast<int>(in.need.size())), last_(in.need.size()), left_(in.need.size()), col_(static_cast<float>(kSky / in.width)) {
    size_t all = 0;
    for (int c : in.need) all += static_cast<size_t>(c);
    for (auto* v : {&p, &kept_}) v->resize(all);
    pace_.resize(in.need.size());
  }
  std::vector<LanePiece> p;  // kết quả của lần dựng gần nhất
  double len = 0;            // đỉnh cao nhất

  // Điểm của dãy khối. from: các khối trước đó giống hệt bản đã keep(), khỏi dựng lại. most: chắc chắn tệ hơn mức này thì bỏ dở (trả vô cùng).
  double cost(const std::vector<Block>& B, int from = 0, double most = 1e300) {
    const int Q = static_cast<int>(B.size());
    std::fill(last_.begin(), last_.end(), -1);
    for (int q = 0; q < Q; ++q)
      for (int i = 0; i < B[q].n; ++i) for (int j = 0; j < L[B[q].s[i].lane].n; ++j) last_[I.kind[L[B[q].s[i].lane].part[j].a]] = last_[I.kind[L[B[q].s[i].lane].part[j].b]] = q;
    // Loại nào đổi khối cuối cùng thì các khối từ mốc sớm hơn cũng có thể đổi theo.
    for (int t = 0; t < K; ++t) {
      if (last_[t] < 0) return 1e300;
      if (from > 0 && last_[t] != kept_last_[t]) from = std::min({from, last_[t], kept_last_[t]});
    }
    marks_.resize(static_cast<size_t>(Q) + 1);
    if (from > 0) {
      std::copy(kept_marks_.begin(), kept_marks_.begin() + from, marks_.begin());
      const Mark& m = kept_marks_[from];
      count_ = m.at;
      std::copy(kept_.begin(), kept_.begin() + count_, p.begin());
      face_.assign(kept_face_.begin(), kept_face_.begin() + m.faces);
      high_ = m.high;
      std::copy(m.left.begin(), m.left.end(), left_.begin());
      sky_ = m.sky;
    } else {
      count_ = 0;
      high_ = 0;
      face_.clear();
      left_ = I.need;
      sky_.fill(0);
    }
    double end = 0;
    for (int q = 0; q < Q; ++q) {
      end += B[q].len;
      if (q < from) continue;
      Mark& m = marks_[q];
      m.at = count_;
      m.faces = static_cast<int>(face_.size());
      m.high = high_;
      m.left = left_;
      m.sky = sky_;
      if (!block(B[q], q, static_cast<float>(end), false)) block(B[q], q, static_cast<float>(end), true);
      double mean = sum_sky([](float v) { return v; }) / kSky;  // vải đã dùng trung bình, cộng phần ít nhất còn cần cho các mảnh chưa xếp
      for (int t = 0; t < K; ++t) mean += price_[t] * left_[t];
      if (mean > most) return 1e300;
    }
    for (int c : left_)  // khối quá nhiều làn mỏng thì có làn không được dựng
      if (c > 0) return 1e300;
    len = high_;
    const float scale = static_cast<float>(1 / len);
    const double sum = sum_sky([scale](float v) {
      const float r = v * scale, r2 = r * r, r4 = r2 * r2;
      return r4 * r4;
    });
    return 0.5 * len * (1 + std::sqrt(std::sqrt(std::sqrt(sum / kSky))));  // nửa kia: trung bình bậc 8 của đường chân trời, như luyện kim hàng
  }
  void keep() {  // ghi lại bản vừa dựng để lần sau chỉ dựng tiếp từ khối thay đổi
    std::swap(kept_, p);
    std::swap(kept_face_, face_);
    std::swap(kept_marks_, marks_);
    kept_last_ = last_;
  }
  void forget() { fit_at_.clear(), fit_.clear(); }  // các bó trong L đã đổi số thứ tự
  // Bản vừa dựng theo thứ tự thả: luôn thêm mảnh vào bó đang thấp nhất.
  std::vector<LanePiece> ordered() const {
    std::vector<LanePiece> out = p;
    for (size_t q = 0; q + 1 < marks_.size(); ++q) {
      const auto a = out.begin() + marks_[q].at, b = q + 2 < marks_.size() ? out.begin() + marks_[q + 1].at : out.end();
      std::stable_sort(a, b, [](const LanePiece& x, const LanePiece& y) { return x.front < y.front; });
    }
    return out;
  }
  // Các khối từ khối i trở đi kết thúc xa hơn `more` mm. true: không làn nào của bản đã keep() đổi số mảnh nên bản vẽ như cũ.
  bool stretch(size_t i, float more) {
    for (size_t q = i; q + 1 < kept_marks_.size(); ++q)
      if (more >= kept_marks_[q].room || more < -kept_marks_[q].spare) return false;
    for (size_t q = i; q + 1 < kept_marks_.size(); ++q) {
      kept_marks_[q].room -= more;
      kept_marks_[q].spare += more;
    }
    return true;
  }

 private:
  const LaneInput& I;
  const std::vector<Bundle>& L;
  const std::vector<double>& price_;
  const int K;
  std::vector<int> last_, left_, kept_last_;  // khối cuối cùng có loại này; số mảnh còn phải xếp
  const float col_;                           // số cột chân trời trên mỗi mm khổ
  std::array<float, kSky> sky_{};
  struct Mark {  // trạng thái khi bắt đầu một khối
    int at = 0, faces = 0;
    float high = 0;  // đỉnh cao nhất của các khối trước
    std::vector<int> left;
    std::array<float, kSky> sky;
    float room = 0, spare = 0;  // khối kết thúc xa hơn chưa tới room, hoặc gần hơn không quá spare (mm) thì số mảnh của các làn không đổi
  };
  std::vector<Mark> marks_, kept_marks_;
  std::vector<LanePiece> kept_;
  int count_ = 0;  // số mảnh đã thả
  float high_ = 0;   // đỉnh cao nhất
  struct Face {      // mảnh cuối của mỗi bên mỗi làn trong một khối: chỉ chúng mới có thể chạm mảnh của khối sau
    float x0, x1, top;
    int at;
  };
  std::vector<Face> face_, kept_face_;
  std::vector<int> fit_at_;  // hằng số của từng bó (2 * số thứ tự + có xoay) bắt đầu ở đâu trong fit_; -1: chưa tính
  std::vector<float> fit_;   // fit_[e * 2n + f]: mảnh ở chỗ e (2 * làn + bên) phải cao hơn mảnh ở chỗ f ít nhất chừng này
  template <class F>
  double sum_sky(F f) const {  // cộng theo 8 cột một để trình biên dịch gộp lệnh
    float s[8] = {};
    for (int c = 0; c < kSky; c += 8)
      for (int k = 0; k < 8; ++k) s[k] += f(sky_[c + k]);
    double all = 0;
    for (float v : s) all += v;
    return all;
  }
  struct Run {  // một làn đang dựng
    int shape[2];
    float x[2], half;
    int prev, own[3], end[2], u0, u1;  // ba mảnh gần nhất của làn; mảnh gần nhất ở mỗi bên; đoạn under_ là các mảnh của khối trước nằm dưới làn
    float under;               // đỉnh cao nhất của các mảnh đó
    float top;                 // đỉnh mảnh mới nhất (chưa có thì là mặt trên của khối trước); vô cùng: làn đã dừng
  };
  struct Group {  // một bó cài (hoặc một làn đơn): thả theo thứ tự seq của mẫu lặp
    const Bundle* of;
    int first, at;  // số thứ tự làn đầu tiên trong run_; vị trí trong seq
    int fit;        // chỗ của các hằng số trong fit_
    bool turn;      // xoay 180 độ thì đọc seq ngược
    bool odd;       // đã có mảnh lật khác mẫu: hằng số không còn đúng, phải tra bảng
    float high;     // độ cao lớn nhất của bó ở các lượt trước
    int slot() const { return of->seq[turn ? 2 * of->n - 1 - at : at]; }
    int run() const { return first + (slot() >> 1); }
  };
  Run run_[kMaxLanes];
  Group group_[kMaxLanes];
  float front_[kMaxLanes];    // độ cao hiện tại của làn sắp thả trong từng bó; vô cùng: cả bó đã dừng
  float low_[2 * kMaxLanes];  // gốc mảnh mới nhất ở mỗi bên của từng làn
  std::vector<int> under_;
  float room_, spare_;        // xem Mark
  std::vector<std::array<float, 2>> pace_;  // các làn đang chạy cần loại này bao nhiêu mảnh mỗi mm; và tích đó với độ cao của làn

  int fit_of(int lane, bool turn, const Group& g) {
    const size_t k = 2 * static_cast<size_t>(lane) + turn;
    if (k >= fit_at_.size()) fit_at_.resize(2 * L.size(), -1);
    if (fit_at_[k] >= 0) return fit_at_[k];
    const int m = 2 * g.of->n;
    fit_at_[k] = static_cast<int>(fit_.size());
    fit_.resize(fit_.size() + static_cast<size_t>(m) * m, -1e30f);
    float* const h = &fit_[fit_at_[k]];
    for (int e = 0; e < m; ++e)
      for (int f = std::max(0, (e / 2 - 2) * 2); f < std::min(m, (e / 2 + 3) * 2); ++f) {
        const Run &r = run_[g.first + e / 2], &o = run_[g.first + f / 2];
        const int s = r.shape[e & 1], u = o.shape[f & 1];
        const float dx = r.x[e & 1] - o.x[f & 1];
        if (std::fabs(dx) < 0.5f * I.w[s] + 0.5f * I.w[u] + kTouch) h[e * m + f] = I.height(u, s, dx);
      }
    return fit_at_[k];
  }

  // Đặt các làn của khối lên mặt trên của các khối trước.
  void lay(const Block& b, int q, int& n, int& groups) {
    float at = 0;
    const float slack = std::max(0.0f, static_cast<float>(I.width) - wide_of(b, L));
    n = groups = 0;
    under_.clear();
    for (int i = 0; i < b.n; ++i) {
      const Bundle& l = L[b.s[i].lane];
      const bool turn = b.s[i].turn && l.turns;
      if (i == b.slack_at) at += slack;
      for (int m = 0; m < b.s[i].many && n + l.n <= kMaxLanes; ++m, at += l.wide) {
        Group& g = group_[groups++];
        g = {&l, n, b.s[i].phase % (2 * l.n), 0, turn, false, -1e30f};
        for (int j = 0; j < l.n; ++j, ++n) {
          const Part& u = l.part[j];
          Run& r = run_[n];
          r.shape[0] = turn ? I.flip[u.a] : u.a;
          r.shape[1] = turn ? I.flip[u.b] : u.b;
          r.x[0] = at + (turn ? l.wide - kApart - u.x : u.x);
          r.x[1] = r.x[0] + (turn ? -u.dc : u.dc);
          r.half = 0.5f * l.period;
          r.prev = r.own[0] = r.own[1] = r.own[2] = r.end[0] = r.end[1] = -1;
          low_[2 * n] = low_[2 * n + 1] = -1e30f;
          const float x0 = std::min(r.x[0] - 0.5f * I.w[u.a], r.x[1] - 0.5f * I.w[u.b]), x1 = std::max(r.x[0] + 0.5f * I.w[u.a], r.x[1] + 0.5f * I.w[u.b]);
          const int c0 = std::clamp(static_cast<int>((x0 + 2) * col_), 0, kSky - 1), c1 = std::clamp(static_cast<int>((x1 - 2) * col_), c0, kSky - 1);
          float hi = 0, lo = 1e30f;
          for (int c = c0; c <= c1; ++c) {
            hi = std::max(hi, sky_[c]);
            lo = std::min(lo, sky_[c]);
          }
          // Mảnh hẹp hơn vài cột: độ cao ở cột đó có thể là của làn bên cạnh, nên xét mọi mặt trên nằm dưới làn.
          const bool thin = std::min(I.w[u.a], I.w[u.b]) * col_ < 3;
          if (thin) hi = lo = 0;
          r.top = r.under = hi;
          r.u0 = static_cast<int>(under_.size());
          for (int v = q; v > 0 && marks_[v].high > lo - 60; --v)
            for (int k = marks_[v - 1].faces; k < marks_[v].faces; ++k) {
              const Face& f = face_[k];
              if (f.x1 > x0 - kTouch && f.x0 < x1 + kTouch && f.top > lo - 60) {
                under_.push_back(f.at);
                r.under = std::max(r.under, f.top);
              }
            }
          r.u1 = static_cast<int>(under_.size());
          if (thin) r.top = r.under;
        }
        g.fit = fit_of(b.s[i].lane, turn, g);
      }
    }
  }

  // Thả một mảnh khuôn s vào chỗ e (2 * làn + bên) của bó u.
  void drop(Group& u, int e, int s, float front) {
    const int i = u.first + (e >> 1), side = e & 1, m = 2 * u.of->n;
    Run& r = run_[i];
    const float x = r.x[side], half = 0.5f * I.w[s], y0 = I.y0[s];
    LanePiece* const all = p.data();
    float y = -y0;
    auto touch = [&](int k) {
      const LanePiece& o = all[k];
      const float dx = x - o.x;
      if (std::fabs(dx) < half + 0.5f * I.w[o.shape] + kTouch) y = std::max(y, o.y + I.height(o.shape, s, dx));
    };
    if (u.odd) {
      for (int o = std::max(u.first, i - 2); o <= std::min(u.first + u.of->n - 1, i + 2); ++o)
        for (int k : run_[o].own)
          if (k >= 0) touch(k);
    } else {
      const float *const h = &fit_[u.fit + e * m], *const low = low_ + 2 * u.first;
      for (int f = std::max(0, (e >> 1) * 2 - 4); f < std::min(m, (e >> 1) * 2 + 6); ++f) y = std::max(y, low[f] + h[f]);
    }
    if (r.under + 1 > y + y0)
      for (int k = r.u0; k < r.u1; ++k) touch(under_[k]);
    r.own[2] = r.own[1];
    r.own[1] = r.own[0];
    r.own[0] = r.end[side] = count_;
    low_[2 * i + side] = y;
    all[count_++] = {s, x, y, front};
    r.top = y + I.y1[s];
    r.prev = s;
  }

  // Một lượt của bó u: thả một mảnh vào làn tới lượt, hoặc dừng làn đó. false: loại cần tới vừa hết ngay trong khối này.
  bool turn(Group& u, int q, float end) {
    const int slot = u.slot(), around = 2 * u.of->n;
    Run& r = run_[u.first + (slot >> 1)];
    bool gone = false;
    auto may = [&](int side) {  // loại không còn ở khối nào sau thì phải xếp hết ở đây
      const int t = I.kind[r.shape[side]];
      if (left_[t] <= 0) {
        gone = gone || marks_[q].left[t] > 0;
        return false;
      }
      if (last_[t] == q) return true;
      const float over = r.top + r.half - end;
      if (over > 0) room_ = std::min(room_, over);
      else spare_ = std::min(spare_, -over);
      return over <= 0;
    };
    u.high = std::max(u.high, r.top);
    int side = slot & 1;
    if (!may(side)) side ^= 1;
    if (!may(side)) {
      r.top = 1e30f;
    } else {
      int s = r.shape[side];
      if (s == r.prev && r.shape[0] != r.shape[1] && I.flip[s] >= 0) {  // hết loại kia: một loại tự xen kẽ xuôi ngược
        s = I.flip[s];
        u.odd = true;
      }
      --left_[I.kind[s]];
      drop(u, (slot & ~1) | side, s, u.high);
    }
    int tries = around;  // tới lượt làn kế tiếp còn chạy trong bó
    do u.at = u.at + 1 < around ? u.at + 1 : 0;
    while (run_[u.run()].top > 1e29f && --tries > 0);
    return !gone;
  }

  // Dựng khối q. Luật: luôn thêm mảnh vào bó đang thấp nhất. Khi chưa loại nào hết thì các bó không ảnh hưởng nhau nên cho từng bó
  // chạy riêng tới một độ cao an toàn (nhanh hơn nhiều), rồi mới xếp xen kẽ đoạn cuối. strict: xếp xen kẽ từ đầu.
  // false: có loại hết sớm hơn dự tính, phải dựng lại với strict = true.
  bool block(const Block& b, int q, float end, bool strict) {
    int n, groups;
    lay(b, q, n, groups);
    room_ = spare_ = 1e30f;
    if (!strict) {
      std::fill(pace_.begin(), pace_.end(), std::array<float, 2>{0, 0});
      float period = 0;
      std::array<bool, kMaxLanes> tied;
      for (int g = 0; g < groups; ++g) {
        const Group& u = group_[g];
        tied[g] = false;
        for (int k = u.first; k < u.first + u.of->n; ++k)
          for (int side = 0; side < 2; ++side)
            if (const int t = I.kind[run_[k].shape[side]]; last_[t] == q) {
              tied[g] = true;
              pace_[t][0] += 1 / u.of->period;
              pace_[t][1] += run_[k].top / u.of->period;
            }
        if (tied[g]) period = std::max(period, u.of->period);
      }
      float level = 1e29f;  // tới độ cao này thì các loại phải xếp hết ở khối này vẫn còn mảnh
      for (int t = 0; t < K; ++t)
        if (pace_[t][0] > 0) level = std::min(level, (static_cast<float>(left_[t]) + pace_[t][1]) / pace_[t][0] - kSafe * period);
      for (int g = 0; g < groups; ++g)
        while (run_[group_[g].run()].top <= (tied[g] ? level : 1e29f))
          if (!turn(group_[g], q, end)) {
            left_ = marks_[q].left;
            count_ = marks_[q].at;
            return false;
          }
    }
    for (int g = 0; g < groups; ++g) front_[g] = run_[group_[g].run()].top;
    while (groups > 0) {
      int g = 0;
      float low = front_[0];
      for (int k = 1; k < groups; ++k) {
        const bool less = front_[k] < low;
        low = less ? front_[k] : low;
        g = less ? k : g;
      }
      if (low > 1e29f) break;
      turn(group_[g], q, end);
      front_[g] = run_[group_[g].run()].top;
    }
    marks_[q].room = room_;
    marks_[q].spare = spare_;
    for (int k = 0; k < n; ++k) {  // các mảnh cuối của mỗi làn là mặt trên của khối
      const Run& r = run_[k];
      const int ends[4] = {r.end[0], r.end[1], r.own[0], r.own[1]};
      for (int e = 0; e < 4; ++e) {
        if (ends[e] < 0 || (e > 1 && (ends[e] == ends[0] || ends[e] == ends[1])) ) continue;
        const LanePiece& o = p[ends[e]];
        const float half = 0.5f * I.w[o.shape], top = o.y + I.y1[o.shape];
        face_.push_back({o.x - half, o.x + half, top, ends[e]});
        high_ = std::max(high_, top);
        const int c0 = std::clamp(static_cast<int>((o.x - half) * col_ + 0.5f), 0, kSky - 1), c1 = std::clamp(static_cast<int>((o.x + half) * col_ - 0.5f), c0, kSky - 1);
        for (int c = c0; c <= c1; ++c) sky_[c] = std::max(sky_[c], top);
      }
    }
    return true;
  }
};

// Sắp lại các bó làn của b theo độ cao của bó cùng kiểu (hoặc cùng bề rộng) ở khối o; bó không có bạn thì giữ độ cao cũ.
void align(Block& b, const Block& o, const std::vector<Bundle>& L, Rng& rng) {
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

// Hai khối có các bó như nhau, nên cho cùng một bản vẽ. (Bó không xoay được thì bỏ qua cờ xoay; một khuôn lặp lại thì bỏ qua pha.)
bool same(const Block& x, const Block& y, const std::vector<Bundle>& L) {
  if (x.n != y.n || x.slack_at != y.slack_at) return false;
  for (int k = 0; k < x.n; ++k) {
    const Strip &s = x.s[k], &t = y.s[k];
    if (s.lane != t.lane || s.many != t.many) return false;
    const Bundle& l = L[s.lane];
    if (l.turns && s.turn != t.turn) return false;
    if (s.phase != t.phase && (l.n > 1 || l.part[0].a != l.part[0].b || l.part[0].dc != 0)) return false;
  }
  return true;
}

// Một lượt tìm kiếm: chạy từ phần `from` tới phần `until` của thời gian, nhiệt độ lúc đầu `heat` (mm).
// rank < 0: bắt đầu từ một nghiệm quy hoạch mới; không thì đi tiếp từ bản tốt thứ rank của vòng trước.
struct Turn { double from, until, heat; int rank; };

// Nhiều lượt ngắn từ các nghiệm quy hoạch khác nhau, nửa số lượt tốt nhất đi tiếp, rồi bản tốt nhất đi tới hết giờ. Bản dựng
// ngắn hơn một lượt dài cùng thời gian 0,35 +- 0,08 % (24 đề x 2 hạt, 8 giây): một lượt hay kẹt, chạy lâu gấp bốn cũng chỉ hơn 0,25 %.
// Lượt đầu rất ngắn cũng đủ để loại nghiệm dở: với 1,2 giây, 24 lượt cho bản ngắn hơn 2 lượt 0,51 +- 0,22 % (làn so le), 0,46 +- 0,20 %
// (làn thẳng; 12 đề x 8 hạt); với 5 giây, 16 lượt hơn 8 lượt 0,34 +- 0,17 % (làn so le, 8 đề x 6 hạt).
std::vector<Turn> make_turns(double secs) {
  const int wide = std::min(16, static_cast<int>(secs / 0.05)), mid = wide / 2;
  if (mid < 1) return {{0, 1, 10, -1}};
  std::vector<Turn> out;
  for (int k = 0; k < wide; ++k) out.push_back({0.5 * k / wide, 0.5 * (k + 1) / wide, 10, -1});
  for (int k = 0; k < mid; ++k) out.push_back({0.5 + 0.2 * k / mid, 0.5 + 0.2 * (k + 1) / mid, 5, k});
  out.push_back({out.back().until, 1, 3, 0});
  return out;
}

// Tỉ lệ các bước của tìm kiếm cục bộ, cộng dồn tới 1 (đo số mm vải rút được trên mỗi giây của từng bước, 24 đề).
enum Move { kOrder, kAlign, kSwap, kTurn, kLength, kSlack, kDrop, kExtend, kEdit, kChange, kMoves };
constexpr double kShare[kMoves] = {20, 10, 15, 15, 12, 2, 4, 8, 20, 5};

}  // namespace

struct LanePlan {
  std::vector<Lane> lanes;
  std::vector<Bundle> L;
  size_t singles = 0;  // từ đây trở đi trong L là các bó cài
  std::vector<Loom> looms;
  Plan best;
};

struct LaneState {
  std::shared_ptr<const LanePlan> plan;
  std::vector<Block> blocks;
  std::vector<Bundle> extra;  // các bó không có trong plan, số thứ tự nối tiếp plan->L
};

std::shared_ptr<const LanePlan> plan_lanes(const LaneInput& in, const LaneStyle& style, Deadline dl) {
  auto P = std::make_shared<LanePlan>();
  P->lanes = make_lanes(in, style);
  for (const Lane& l : P->lanes)
    if (l.lone) P->L.push_back(alone(in, l));
  P->singles = P->L.size();
  Rng rng(1);
  if (P->L.empty() || P->L.size() > kTable || !plan_blocks(in, P->lanes, P->L, rng, 0, style.mixed, dl, P->looms, P->best)) return nullptr;
  return P;
}

LaneLayout build_lanes(const LaneInput& in, const std::shared_ptr<const LanePlan>& given, uint64_t seed, double noise, Deadline dl, const LaneState* from) {
  const std::shared_ptr<const LanePlan>& shared = from ? from->plan : given;
  LaneLayout best;
  if (!shared) return best;
  Rng rng(seed);
  const std::vector<Lane>& lanes = shared->lanes;
  const std::vector<Loom>& looms = shared->looms;
  const Plan& plan = shared->best;
  const size_t singles = shared->singles, planned = shared->L.size();
  std::vector<Bundle> L = shared->L;
  std::vector<Loom> none;
  Plan mine;
  std::vector<Block> cur = plan.blocks, top, trial;  // top: bản tốt nhất
  if (from) {
    L.insert(L.end(), from->extra.begin(), from->extra.end());
    cur = from->blocks;
  } else if (noise > 0 && plan_blocks(in, lanes, L, rng, noise, false, dl, none, mine, &plan, planned)) {
    cur = mine.blocks;
  }
  best.bound = plan.bound;
  const float width = static_cast<float>(in.width);
  Builder B(in, L, plan.price);
  double cost = B.cost(cur);
  if (cost >= 1e300) return best;
  auto take = [&] {
    best.items = B.ordered();
    best.len = B.len;
    top = cur;
  };
  take();
  B.keep();
  using Clock = std::chrono::steady_clock;
  const auto t0 = Clock::now();
  const double span = std::max(1e-3, std::chrono::duration<double>(dl.t - t0).count());
  double temp = 0;
  struct State {
    std::vector<Block> blocks;
    double cost;
  };
  const std::vector<Turn> turns = from ? std::vector<Turn>{{0, 1, 5, 0}} : make_turns(span);
  bool away = !from;  // đã rời bản cũ đủ xa
  size_t turn = 0;
  std::vector<State> ended, ranked;  // trạng thái cuối của các lượt trong vòng này; của vòng trước, tốt nhất đứng đầu
  std::unordered_map<uint64_t, int> known;
  double shares = 0;
  for (double v : kShare) shares += v;
  for (long long it = 0;; ++it) {
    if ((it & 31) == 0) {
      double done = std::chrono::duration<double>(Clock::now() - t0).count() / span;
      if (done >= 1 || dl.expired() || best.len <= in.goal) {
        best.tries = it;
        break;
      }
      if (!away && done >= 0.3) {
        away = true;
        B.cost(cur);
        take();
        B.keep();
      }
      if (done >= turns[turn].until) {  // sang lượt mới
        ended.push_back({cur, cost});
        while (done >= turns[turn].until) ++turn;
        if (turns[turn].rank < 0) {
          Plan again;
          const Deadline stop{t0 + std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(turns[turn].until * span))};
          if (plan_blocks(in, lanes, L, rng, kJitter, false, stop, none, again, &plan, planned)) cur = again.blocks;
        } else {
          if (turns[turn].rank == 0 || ranked.empty()) {
            ranked = std::move(ended);
            ended.clear();
            std::sort(ranked.begin(), ranked.end(), [](const State& x, const State& y) { return x.cost < y.cost; });
          }
          cur = ranked[std::min(ranked.size() - 1, static_cast<size_t>(turns[turn].rank))].blocks;
        }
        cost = B.cost(cur);
        if (cost >= 1e300) {
          cur = plan.blocks;
          cost = B.cost(cur);
        }
        if (B.len < best.len) take();
        B.keep();
        done = std::chrono::duration<double>(Clock::now() - t0).count() / span;
      }
      const double left = std::clamp((turns[turn].until - done) / (turns[turn].until - turns[turn].from), 0.0, 1.0);
      temp = 0.5 + turns[turn].heat * left * left;
    }
    if (L.size() > planned + kExtra) {  // dọn các bó không còn dùng
      std::vector<Bundle> keep(L.begin(), L.begin() + static_cast<long>(planned));
      std::unordered_map<int, int> moved;
      auto carry = [&](std::vector<Block>& v) {
        for (Block& c : v)
          for (int k = 0; k < c.n; ++k)
            if (c.s[k].lane >= static_cast<int>(planned)) {
              const auto [at, fresh] = moved.try_emplace(c.s[k].lane, static_cast<int>(keep.size()));
              if (fresh) keep.push_back(L[c.s[k].lane]);
              c.s[k].lane = static_cast<int16_t>(at->second);
            }
      };
      carry(cur);
      carry(top);
      for (State& s : ended) carry(s.blocks);
      for (State& s : ranked) carry(s.blocks);
      L = std::move(keep);
      B.forget();
      known.clear();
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
      if (L[s.lane].turns && rng.uni() < 0.5) s.turn ^= 1;
      else s.phase = static_cast<uint8_t>((s.phase + 1 + rng.below(2 * L[s.lane].n - 1)) % (2 * L[s.lane].n));
    } else if (move == kLength) {  // khối dài thêm hoặc ngắn bớt
      const float to = std::max(20.0f, b.len + static_cast<float>(160 * (rng.uni() - 0.5)));
      if (B.stretch(i, to - b.len)) {
        cur[i].len = to;
        continue;
      }
      b.len = to;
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
    } else if (move == kEdit) {  // sửa một bó: thay, thêm, bớt một làn, đổi chỗ hai làn, hoặc đổi làn với một bó cùng nhóm ở khối khác
      Strip& s = b.s[rng.below(b.n)];
      const int m = L[s.lane].loom;
      if (m < 0) continue;
      const int nodes = static_cast<int>(looms[m].node.size());
      auto path_of = [&](int k) { return std::vector<int>(L[k].path.begin(), L[k].path.begin() + L[k].n); };
      auto make = [&](const std::vector<int>& path) {  // số thứ tự của bó trong L
        uint64_t key = static_cast<uint64_t>(m) * 0x9e3779b97f4a7c15ULL + path.size();
        for (int v : path) key = (key ^ static_cast<uint64_t>(v + 1)) * 0x100000001b3ULL;
        const auto [at, fresh] = known.try_emplace(key, static_cast<int>(L.size()));
        if (fresh) L.push_back(join(in, looms[m], m, path, false));
        return at->second;
      };
      std::vector<int> p = path_of(s.lane), q;
      const size_t at = rng.below(p.size());
      const double what = rng.uni();
      Strip* other = nullptr;
      size_t there = 0;
      if (what < 0.35) {
        p[at] = static_cast<int>(rng.below(nodes));
      } else if (what < 0.5) {
        if (p.size() >= kStack) continue;
        p.insert(p.begin() + at, static_cast<int>(rng.below(nodes)));
      } else if (what < 0.6) {
        if (p.size() < 2) continue;
        p.erase(p.begin() + at);
      } else if (what < 0.75) {
        const size_t to = rng.below(p.size());
        if (to == at) continue;
        std::swap(p[at], p[to]);
      } else {
        const size_t j = rng.below(n);
        if (j == i) continue;
        there = j;
        Strip& t = trial[j].s[rng.below(trial[j].n)];
        if (L[t.lane].loom != m) continue;
        q = path_of(t.lane);
        std::swap(p[at], q[rng.below(q.size())]);
        other = &t;
        from = std::min(i, j);
      }
      s.lane = static_cast<int16_t>(make(p));
      s.phase = static_cast<uint8_t>(s.phase % (2 * L[s.lane].n));
      if (wide_of(b, L) > width) continue;
      if (other) {
        other->lane = static_cast<int16_t>(make(q));
        if (wide_of(trial[there], L) > width) continue;
      }
    } else {  // đổi một bó lấy làn khác vừa chỗ
      const int x = static_cast<int>(rng.below(b.n));
      const float room = width - wide_of(b, L) + b.s[x].many * L[b.s[x].lane].wide;
      int other = -1;
      for (int t = 0; t < 40 && other < 0; ++t) {
        const int k = static_cast<int>(planned > singles && rng.uni() < 0.5 ? singles + rng.below(planned - singles) : rng.below(planned));
        if (L[k].wide <= room && std::fmod(room, L[k].wide) < 40) other = k;
      }
      if (other < 0) continue;
      b.s[x].lane = static_cast<int16_t>(other);
      b.s[x].many = static_cast<int16_t>(std::min<int>(kMaxLanes / 2, static_cast<int>(room / L[other].wide)));
    }
    if (move != kOrder && move != kLength && move != kDrop && same(b, cur[i], L) && from == i) continue;
    const double limit = cost - temp * std::log(rng.uni() + 1e-12), c = B.cost(trial, static_cast<int>(from), limit);
    if (c > limit) continue;
    std::swap(cur, trial);
    cost = c;
    if (B.len < best.len) take();
    B.keep();
  }
  auto S = std::make_shared<LaneState>();
  S->plan = shared;
  std::unordered_map<int, int> moved;
  for (Block& c : top)
    for (int k = 0; k < c.n; ++k)
      if (c.s[k].lane >= static_cast<int>(planned)) {
        const auto [at, fresh] = moved.try_emplace(c.s[k].lane, static_cast<int>(planned + S->extra.size()));
        if (fresh) S->extra.push_back(L[c.s[k].lane]);
        c.s[k].lane = static_cast<int16_t>(at->second);
      }
  S->blocks = std::move(top);
  best.state = S;
  return best;
}
