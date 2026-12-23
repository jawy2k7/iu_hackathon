#include "hang.hpp"

#include <algorithm>
#include <array>
#include <cmath>

namespace {

constexpr double kStep = 2.0;   // bước lưới ngang của bảng độ cao (mm); chỉ dùng để dựng, va chạm vẫn thử bằng vector
constexpr int kMaxLook = 8;
constexpr int kSamples = 48;    // số cột đo độ cao trên cùng
constexpr float kNone = -1e9f;

// Bảng độ cao thả giữa các loại mảnh lớn.
struct Table {
  int n = 0;
  std::vector<float> w, y0, y1, area;  // khung bao theo gốc mảnh
  std::vector<int> reach;              // số ô mỗi bên của cặp (a, b)
  std::vector<std::vector<float>> up;  // up[a * n + b][ô] = độ cao b trên a

  float height(int a, int b, float dc) const {  // dc: tâm khung b trừ tâm khung a
    const size_t k = static_cast<size_t>(a) * n + b;
    const float u = dc * static_cast<float>(1.0 / kStep) + static_cast<float>(reach[k]) + 0.5f;
    return u < 0.0f || u >= static_cast<float>(2 * reach[k] + 1) ? kNone : up[k][static_cast<int>(u)];
  }
};

double left_s(const Deadline& dl) {
  return std::chrono::duration<double>(dl.t - std::chrono::steady_clock::now()).count();
}

struct Piece {
  int t;
  float x = 0, y = 0;   // tâm ngang của khung, gốc dọc
  float l = 0, r = 0;   // hai mép ngang, đã nới một chút
  uint64_t c0 = 0, c1 = 0;  // các ô ngang (trong 128 ô) mà mảnh phủ
};

struct Row {
  std::vector<Piece> p;
  int split = 0;  // khoảng thừa của hàng nằm trước mảnh thứ `split`
};

struct Stack {
  std::vector<Row> rows;
  double cost = 1e18, over = 1e18;
};

}  // namespace

double row_share(const Instance& inst, const std::vector<int>& types) {
  double amax = 0, all = 0, flat = 0;
  for (int t : types) amax = std::max(amax, inst.types[t].area);
  for (int t : types) {
    const PieceType& p = inst.types[t];
    const Box b = p.axis[static_cast<int>(std::lround(p.fit_angles[0] * 2.0 / kPi)) & 3].box;
    all += p.area;
    if (!p.circle && p.area > 0.25 * amax && b.x1 - b.x0 >= 1.8 * (b.y1 - b.y0)) flat += p.area;
  }
  return all > 0 ? flat / all : 0.0;
}

RowStack stack_rows(const Instance& inst, const std::vector<int>& types, uint64_t seed, Deadline dl, const RowOpts& ro,
                    RowShare* share) {
  const bool flip = ro.flip;
  const int kLook = std::clamp(ro.look, 1, kMaxLook);
  RowStack out;
  Rng rng(seed);
  double amax = 0;
  for (int t : types) amax = std::max(amax, inst.types[t].area);
  std::vector<int> id(inst.types.size(), -1), big, axis;
  std::vector<Box> box;
  std::vector<int> pool;
  for (int t : types) {
    const PieceType& p = inst.types[t];
    const int r = static_cast<int>(std::lround(p.fit_angles[0] * 2.0 / kPi)) & 3;
    const Box b = p.axis[r].box;
    if (p.circle || p.area < ro.big * amax || b.y1 - b.y0 > ro.tall * (b.x1 - b.x0)) {
      out.rest.push_back(t);
      continue;
    }
    if (id[t] < 0) {
      id[t] = static_cast<int>(big.size());
      big.push_back(t);
      axis.push_back(r);
      box.push_back(b);
    }
    pool.push_back(id[t]);
  }
  if (pool.size() < 4) return {};
  // flip: khuôn i xoay 180 độ là khuôn i + half
  const int half = flip ? static_cast<int>(big.size()) : 0;
  for (int i = 0; i < half; ++i) {
    big.push_back(big[i]);
    axis.push_back(axis[i] ^ 2);
    box.push_back(inst.types[big[i]].axis[axis[i] ^ 2].box);
  }
  auto turned = [&](int i) { return i < half ? i + half : i - half; };
  const double t_begin = left_s(dl);

  // Tọa độ ở đây là float (sai tới khoảng 0,0002 mm): chừa một chút ở mép khổ và ở khe giữa hai mảnh chồng lên nhau,
  // không thì bản vẽ thò ra ngoài khổ hoặc chạm nhau và bị bộ kiểm loại.
  constexpr double kFloatEdge = 0.002;
  Table T;
  T.n = static_cast<int>(big.size());
  double total = 0, widest = 0;
  for (int i = 0; i < T.n; ++i) {
    T.w.push_back(static_cast<float>(box[i].x1 - box[i].x0 + kGap + 0.05));
    T.y0.push_back(static_cast<float>(box[i].y0));
    T.y1.push_back(static_cast<float>(box[i].y1));
    T.area.push_back(static_cast<float>(inst.types[big[i]].area));
    widest = std::max(widest, static_cast<double>(T.w[i]));
  }
  auto mid = [&](int i) { return 0.5 * (box[i].x0 + box[i].x1); };
  T.reach.resize(static_cast<size_t>(T.n) * T.n);
  T.up.resize(static_cast<size_t>(T.n) * T.n);
  for (int a = 0; a < T.n; ++a)
    for (int b = 0; b < T.n; ++b) {
      const size_t k = static_cast<size_t>(a) * T.n + b;
      const int R = static_cast<int>(0.5 * (T.w[a] + T.w[b]) / kStep) + 1;
      T.reach[k] = R;
      std::vector<float>& u = T.up[k];
      u.assign(2 * R + 1, kNone);
      const double shift = mid(b) - mid(a), pad = kGap + 0.5 * kStep;
      for (const auto& [p, q] : contact_curve(inst.types[big[a]].axis[axis[a]].pts, inst.types[big[b]].axis[axis[b]].pts)) {
        const Vec l = p.x <= q.x ? p : q, r = p.x <= q.x ? q : p;
        const double d = r.x - l.x;
        const int c0 = std::max(0, static_cast<int>(std::ceil((l.x + shift - pad) / kStep)) + R);
        const int c1 = std::min(2 * R, static_cast<int>(std::floor((r.x + shift + pad) / kStep)) + R);
        for (int c = c0; c <= c1; ++c) {
          const double x = (c - R) * kStep - shift;
          auto at = [&](double s) {
            s = std::clamp(s, l.x, r.x);
            return d < 1e-9 ? std::max(l.y, r.y) : l.y + (r.y - l.y) * (s - l.x) / d;
          };
          u[c] = std::max(u[c], static_cast<float>(std::max(at(x - pad), at(x + pad)) + kGap + kFloatEdge));
        }
      }
    }
  for (int t : pool) total += T.area[t];
  out.table_s = t_begin - left_s(dl);

  double L = 0;
  const double W = inst.W - 2 * kFloatEdge;
  auto width = [&](const Row& r) {
    double s = 0;
    for (const Piece& p : r.p) s += T.w[p.t];
    return s;
  };
  using Cells = std::array<uint64_t, 2>;
  auto set_cells = [&](Piece& p) {
    const double k = 128.0 / (L + 1.0), h = 0.5 * T.w[p.t] + kStep;
    p.l = static_cast<float>(p.x - h);
    p.r = static_cast<float>(p.x + h);
    const int a = std::clamp(static_cast<int>(p.l * k), 0, 127), b = std::clamp(static_cast<int>(p.r * k), 0, 127);
    auto below = [](int c) { return c >= 64 ? ~0ULL : (1ULL << c) - 1; };  // các bit < c
    p.c0 = below(b + 1) & ~below(a);
    p.c1 = below(std::max(0, b - 63)) & ~below(std::max(0, a - 64));
  };
  // Đặt lại x của hàng r theo chiều dài L.
  auto lay_x = [&](Row& r) {
    double x = 0;
    const double slack = L + kGap - width(r);
    for (size_t k = 0; k <= r.p.size(); ++k) {
      if (static_cast<int>(k) == r.split) x += slack;
      if (k == r.p.size()) break;
      r.p[k].x = static_cast<float>(x + 0.5 * (T.w[r.p[k].t] - kGap));
      set_cells(r.p[k]);
      x += T.w[r.p[k].t];
    }
  };
  struct Old {
    int r, k;
    float y;
  };
  std::vector<Old> log;
  std::vector<Cells> dirty;
  auto same = [](const Piece& p, const Piece& q) { return p.t == q.t && p.x == q.x; };
  // Thả lại các mảnh chịu ảnh hưởng khi hàng a, b (trước đó là oa, ob) vừa đổi, rồi tính điểm. a < 0: thả tất cả.
  auto drop = [&](Stack& S, int a, int b, const Row* oa, const Row* ob) {
    ++out.evals;
    log.clear();
    const int R = static_cast<int>(S.rows.size());
    dirty.assign(R, Cells{0, 0});
    bool top = a < 0;
    for (int r = a < 0 ? 0 : std::min(a, b); r < R; ++r) {
      Cells near{0, 0};
      for (int q = std::max(0, r - kLook); q < r; ++q) near = {near[0] | dirty[q][0], near[1] | dirty[q][1]};
      const Row* old = a < 0 ? nullptr : r == a ? oa : r == b ? ob : &S.rows[r];
      const bool moved = r == a || r == b;
      if (a >= 0 && !moved && !(near[0] | near[1])) continue;
      Cells& d = dirty[r];
      auto mark = [&](const Piece& p) {
        d = {d[0] | p.c0, d[1] | p.c1};
      };
      std::vector<Piece>& row = S.rows[r].p;
      size_t from[kMaxLook] = {};
      for (size_t k = 0; k < row.size(); ++k) {
        Piece& p = row[k];
        const bool kept = old && k < old->p.size() && (!moved || same(p, old->p[k]));
        if (kept) {
          p.y = old->p[k].y;
          if (!((p.c0 & near[0]) | (p.c1 & near[1]))) continue;
        }
        float y = -T.y0[p.t];
        for (int q = r - 1; q >= 0 && q >= r - kLook; --q) {  // các hàng đều xếp theo x tăng dần
          const std::vector<Piece>& low = S.rows[q].p;
          size_t& j = from[r - 1 - q];
          while (j < low.size() && low[j].r < p.l) ++j;
          for (size_t i = j; i < low.size() && low[i].l <= p.r; ++i)
            y = std::max(y, low[i].y + T.height(low[i].t, p.t, p.x - low[i].x));
        }
        if (kept && y == p.y) continue;
        if (!moved) log.push_back({r, static_cast<int>(k), p.y});
        p.y = y;
        mark(p);
      }
      if (moved && old)
        for (size_t k = 0; k < old->p.size(); ++k)
          if (k >= row.size() || !same(row[k], old->p[k])) mark(old->p[k]);
      if (r >= R - 4 && (d[0] | d[1])) top = true;
    }
    if (!top) return;
    float sky[kSamples] = {};
    const float cell = static_cast<float>(L / kSamples);
    double over = 0;
    for (int r = std::max(0, R - 4); r < R; ++r)
      for (const Piece& p : S.rows[r].p) {
        const float hi = p.y + T.y1[p.t], h = 0.5f * T.w[p.t];
        const int c0 = std::max(0, static_cast<int>((p.x - h) / cell + 0.5f));
        const int c1 = std::min(kSamples - 1, static_cast<int>((p.x + h) / cell - 0.5f));
        for (int c = c0; c <= c1; ++c) sky[c] = std::max(sky[c], hi);
        over = std::max(over, hi - W);
      }
    double mean = 0, high = 0;
    for (float s : sky) {
      mean += s;
      high += std::max(0.0, s - W);
    }
    S.over = over;
    S.cost = (mean + 6 * high) / kSamples + 0.3 * std::max(0.0, over);
  };

  // Khởi đầu: xếp lần lượt theo loại vào các hàng đủ chỗ.
  auto fill = [&](double len) {
    L = len;
    Stack S;
    std::vector<int> order = pool;
    std::vector<double> key(T.n);
    for (double& k : key) k = rng.uni();
    std::sort(order.begin(), order.end(), [&](int a, int b) { return key[a] < key[b]; });
    for (int t : order) {
      Row* to = nullptr;
      for (Row& r : S.rows)
        if (width(r) + T.w[t] <= L + kGap) {
          to = &r;
          break;
        }
      if (!to) {
        S.rows.push_back({});
        to = &S.rows.back();
      }
      to->p.push_back({t});
    }
    for (size_t k = 0; k < S.rows.size(); ++k) {
      Row& r = S.rows[k];
      r.split = static_cast<int>(r.p.size());
      if (flip && k % 2)  // hàng xuôi xen hàng ngược
        for (Piece& p : r.p) p.t = turned(p.t);
      lay_x(r);
    }
    drop(S, -1, -1, nullptr, nullptr);
    return S;
  };

  // Di truyền: con lấy một dải hàng liền nhau của bố, các hàng còn lại theo mẹ (bỏ mảnh trùng), mảnh thiếu đặt vào hàng
  // còn chỗ. Trả về false nếu quần thể chưa đủ để lai.
  auto keep_gene = [&](const Stack& S) {
    RowShare::Gene g;
    g.area = S.cost * L;
    for (const Row& r : S.rows) {
      g.rows.push_back({});
      for (const Piece& p : r.p) g.rows.back().push_back(p.t);
      g.split.push_back(r.split);
    }
    std::lock_guard<std::mutex> lk(share->m);
    std::vector<RowShare::Gene>& P = share->pop;
    for (const RowShare::Gene& q : P)
      if (std::fabs(q.area - g.area) < 1e-6 * g.area) return;
    if (static_cast<int>(P.size()) < ro.pop) {
      P.push_back(std::move(g));
      return;
    }
    auto worst = std::max_element(P.begin(), P.end(), [](const auto& x, const auto& y) { return x.area < y.area; });
    if (g.area < worst->area) *worst = std::move(g);
  };
  auto breed = [&](Stack& out_s) {
    RowShare::Gene A, B;
    {
      std::lock_guard<std::mutex> lk(share->m);
      const size_t n = share->pop.size();
      if (n < 2 || static_cast<int>(n) < ro.pop) return false;
      const size_t i = std::min(rng.below(n), rng.below(n));
      size_t j = rng.below(n - 1);
      j += j >= i;
      A = share->pop[i];
      B = share->pop[j];
    }
    std::vector<int> need(T.n, 0);
    const int folds = half > 0 ? half : T.n;  // có lật: hai chiều của một mảnh chung số lượng
    for (int t : pool) ++need[t % folds];
    const size_t R = std::max(A.rows.size(), B.rows.size());
    const size_t len = 1 + rng.below(std::max<size_t>(1, R - 1)), from = rng.below(R);
    Stack S;
    S.rows.resize(R);
    auto take = [&](const RowShare::Gene& g, size_t r) {
      if (r >= g.rows.size()) return;
      Row& row = S.rows[r];
      double w = 0;
      for (int t : g.rows[r])
        if (need[t % folds] > 0 && w + T.w[t] <= L + kGap) {
          --need[t % folds];
          w += T.w[t];
          row.p.push_back({t});
        }
      row.split = std::min(g.split[r], static_cast<int>(row.p.size()));
    };
    std::vector<char> mine(R, 0);
    for (size_t k = 0; k < len; ++k) mine[(from + k) % R] = 1;
    for (size_t r = 0; r < R; ++r)
      if (mine[r]) take(A, r);
    for (size_t r = 0; r < R; ++r)
      if (!mine[r]) take(B, r);
    for (int t = 0; t < folds; ++t)
      while (need[t] > 0) {
        --need[t];
        Row* to = nullptr;
        for (Row& r : S.rows)
          if (width(r) + T.w[t] <= L + kGap) {
            to = &r;
            break;
          }
        if (!to) {
          S.rows.push_back({});
          to = &S.rows.back();
        }
        to->p.push_back({t});
      }
    S.rows.erase(std::remove_if(S.rows.begin(), S.rows.end(), [](const Row& r) { return r.p.empty(); }), S.rows.end());
    for (Row& r : S.rows) lay_x(r);
    drop(S, -1, -1, nullptr, nullptr);
    out_s = std::move(S);
    return true;
  };
  const bool ga = share && ro.pop > 1;
  bool child = false;

  Stack cur = fill(std::max(widest + 1.0, total / (0.70 * W)));
  Stack good;
  double good_len = 0;
  const double span = left_s(dl);
  double hot = 1.0;
  while (left_s(dl) > 0) {
    // Một lượt luyện kim ở chiều dài L; đạt "vừa khổ" thì dừng sớm và rút ngắn.
    Stack best = cur;
    const double secs = std::max(0.15, (child ? ro.child : 0.12) * span), t_end = left_s(dl) - secs;
    double temp = 8.0 * hot;
    bool fit = cur.over <= 0, taken = false;
    Row ra, rb;
    for (long long it = 0; !fit; ++it) {
      if ((it & 255) == 0) {
        const double left = left_s(dl);
        if (share && share->len.load(std::memory_order_relaxed) <= L + 1e-9) {
          taken = true;
          break;
        }
        if (left <= std::max(0.0, t_end)) break;
        temp = 0.25 + 8.0 * hot * std::pow((left - t_end) / secs, 2.0);
      }
      const size_t R = cur.rows.size(), a = rng.below(R);
      size_t b = a;
      ra = cur.rows[a];
      double u = rng.uni();
      if (ra.p.empty()) continue;
      const size_t i = rng.below(ra.p.size());
      if (flip) {
        const double v = rng.uni();
        if (v < 0.20) {  // xoay một mảnh, hoặc cả hàng, 180 độ
          if (v < 0.17) {
            ra.p[i].t = turned(ra.p[i].t);
          } else {
            std::reverse(ra.p.begin(), ra.p.end());
            for (Piece& p : ra.p) p.t = turned(p.t);
            ra.split = static_cast<int>(ra.p.size()) - ra.split;
          }
          u = 2.0;
        }
      }
      if (u > 1.0) {
      } else if (u < 0.45) {  // tráo hai mảnh khác loại
        b = rng.below(R);
        rb = cur.rows[b];
        if (rb.p.empty()) continue;
        const size_t j = rng.below(rb.p.size());
        if (a == b) {
          if (ra.p[i].t == ra.p[j].t) continue;
          std::swap(ra.p[i], ra.p[j]);
        } else {
          if (ra.p[i].t == rb.p[j].t) continue;
          std::swap(ra.p[i], rb.p[j]);
        }
      } else if (u < 0.60) {  // chuyển một mảnh sang hàng khác
        b = rng.below(R);
        if (a == b) continue;
        rb = cur.rows[b];
        rb.p.insert(rb.p.begin() + static_cast<long>(rng.below(rb.p.size() + 1)), ra.p[i]);
        ra.p.erase(ra.p.begin() + static_cast<long>(i));
        rb.split = std::min(rb.split, static_cast<int>(rb.p.size()));
      } else if (u < 0.85) {  // dời chỗ hở của hàng
        const int s = static_cast<int>(rng.below(ra.p.size() + 1));
        if (s == ra.split) continue;
        ra.split = s;
      } else {  // tráo hai hàng
        b = rng.below(R);
        if (a == b) continue;
        rb = ra;
        ra = cur.rows[b];
      }
      ra.split = std::min(ra.split, static_cast<int>(ra.p.size()));
      if (width(ra) > L + kGap || (a != b && width(rb) > L + kGap)) continue;
      const int ia = static_cast<int>(a), ib = static_cast<int>(b);
      const double cost = cur.cost, over = cur.over;
      lay_x(ra);
      std::swap(cur.rows[a], ra);
      if (a != b) {
        lay_x(rb);
        std::swap(cur.rows[b], rb);
      }
      drop(cur, ia, ib, &ra, a != b ? &rb : &ra);
      if (cur.cost <= cost || rng.uni() < std::exp((cost - cur.cost) / temp)) {
        if (cur.cost < best.cost) best = cur;
        fit = cur.over <= 0;
      } else {
        for (const Old& o : log) cur.rows[o.r].p[o.k].y = o.y;
        std::swap(cur.rows[a], ra);
        if (a != b) std::swap(cur.rows[b], rb);
        cur.cost = cost;
        cur.over = over;
      }
    }
    if (taken) {  // luồng khác đã xếp vừa: làm tiếp từ bản đó
      std::lock_guard<std::mutex> lk(share->m);
      L = share->len;
      cur = Stack();
      for (size_t r = 0; r < share->rows.size(); ++r) {
        Row row;
        for (int t : share->rows[r]) row.p.push_back({t});
        row.split = share->split[r];
        cur.rows.push_back(std::move(row));
        lay_x(cur.rows.back());
      }
      drop(cur, -1, -1, nullptr, nullptr);
      fit = true;
    }
    if (fit) {
      good = cur;
      good_len = L;
      if (share && !taken && L < share->len) {
        std::lock_guard<std::mutex> lk(share->m);
        if (L < share->len) {
          share->rows.clear();
          share->split.clear();
          for (const Row& r : cur.rows) {
            share->rows.push_back({});
            for (const Piece& p : r.p) share->rows.back().push_back(p.t);
            share->split.push_back(r.split);
          }
          share->len = L;
        }
      }
      L *= 0.995;
      hot = 0.4;
      bool wide = false;
      for (Row& r : cur.rows) {
        wide = wide || width(r) > L + kGap;
        lay_x(r);
      }
      if (wide) {
        cur = fill(L);
        hot = 1.0;
      } else {
        drop(cur, -1, -1, nullptr, nullptr);
      }
    } else {
      cur = best;
      hot = hot < 0.7 ? 1.0 : 0.5;
      if (ga) {
        keep_gene(best);
        child = breed(cur);
        if (!child) cur = fill(L);  // chưa đủ quần thể: luyện kim từ một cách xếp ngẫu nhiên mới
        hot = child ? 0.35 : 1.0;
      }
    }
  }
  if (good.rows.empty()) return out;
  out.len = good_len;
  for (const Row& r : good.rows)
    for (const Piece& p : r.p) {
      const PieceType& t = inst.types[big[p.t]];
      out.items.push_back({big[p.t], {flip ? axis[p.t] * 0.5 * kPi : t.fit_angles[0], p.x - mid(p.t), p.y + kFloatEdge}});
    }
  return out;
}
