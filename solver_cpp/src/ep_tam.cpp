// Ép cả tấm: mỗi luồng ép một đoạn của cùng một bản vẽ.
#include "ep_tam.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <thread>

void window_worker(const Instance& inst, const SearchParams& P, uint64_t seed, Deadline dl, double w_lo, double w_hi,
                   double min_step, double p_end, Marker& M) {
  Rng rng(seed * 0x9E3779B97F4A7C15ULL + 11);
  const SearchParams& Q = P;
  Placed g;
  uint64_t round = 0;
  while (!dl.expired()) {
    {
      std::lock_guard<std::mutex> lk(M.m);
      if (M.goal > 0 && M.strip <= M.goal) return;
    }
    std::vector<int> id;    // mảnh của bản vẽ con
    std::vector<char> fix, side(1);
    std::vector<Item> sub, snap;
    std::vector<int> ver;
    double x_lo = 0, x_hi = 0, need = 1e300;  // need: số mm còn thiếu để vừa đích
    {  // chọn đoạn, tránh đoạn luồng khác đang giữ nếu được
      std::lock_guard<std::mutex> lk(M.m);
      const size_t n = M.items.size();
      std::vector<Box> box(n);
      for (size_t i = 0; i < n; ++i) {
        transform_shape(inst.types[M.items[i].type], M.items[i].pose, g);
        box[i] = g.box;
      }
      for (int t = 0; t < 30; ++t) {
        const double w = std::min(M.strip, w_lo + rng.uni() * (w_hi - w_lo));
        double a = std::clamp(rng.uni() * (M.strip + w) - w, 0.0, M.strip - w);
        if (M.p_thua > 0 && rng.uni() < M.p_thua) {  // đoạn thưa nhất trong 4 đoạn: thường là chỗ nối khối
          double thin = 1e300;
          for (int c = 0; c < 4; ++c) {
            const double at = rng.uni() * std::max(0.0, M.strip - w);
            double area = 0;
            for (size_t i = 0; i < n; ++i) {
              const double ov = std::min(box[i].x1, at + w) - std::max(box[i].x0, at);
              if (ov > 0) area += inst.types[M.items[i].type].area * ov / (box[i].x1 - box[i].x0);
            }
            if (area < thin) {
              thin = area;
              a = at;
            }
          }
        }
        if (rng.uni() < p_end) a = rng.uni() < 0.5 ? 0.0 : M.strip - w;  // hai đầu bản vẽ thường thưa nhất
        const double b = a + w;
        side.assign(n, 0);
        double w0 = 1e300, w1 = -1e300;
        for (size_t i = 0; i < n; ++i) {
          const double c = 0.5 * (box[i].x0 + box[i].x1);
          // sát mép bản vẽ thì lấy hết tới mép, để đoạn chạm được vào mép vải
          side[i] = c < a && a > 1.0 ? 1 : (c > b && b < M.strip - 1.0 ? 2 : 0);
          if (side[i] == 0) {
            w0 = std::min(w0, box[i].x0);
            w1 = std::max(w1, box[i].x1);
          }
        }
        if (w1 <= w0) continue;
        const double pad = 0.15 * w_lo;
        x_lo = a > 1.0 ? std::max(0.0, w0 - pad) : 0.0;
        x_hi = b < M.strip - 1.0 ? std::min(M.strip, w1 + pad) : M.strip;
        double r0 = 1e300, l1 = -1e300;  // mảnh trái/phải có thể chạm nhau trực tiếp cũng phải có mặt
        for (size_t i = 0; i < n; ++i) {
          if (side[i] == 2) r0 = std::min(r0, box[i].x0);
          if (side[i] == 1) l1 = std::max(l1, box[i].x1);
        }
        const double slack = 0.1 * w_lo;
        id.clear();
        bool taken = false;
        for (size_t i = 0; i < n; ++i) {
          const bool in = side[i] == 0 || (side[i] == 1 && box[i].x1 > std::min(x_lo, r0 - slack)) ||
                          (side[i] == 2 && box[i].x0 < std::max(x_hi, l1 + slack));
          if (!in) continue;
          id.push_back(static_cast<int>(i));
          taken = taken || M.busy[i];
        }
        if (!taken) break;
      }
      if (id.empty()) continue;
      for (int i : id) {
        Item it = M.items[i];
        snap.push_back(it);
        it.pose.x -= x_lo;
        sub.push_back(it);
        fix.push_back(side[i]);
        ver.push_back(M.ver[i]);
        ++M.busy[i];
      }
      ++M.tries;
      if (M.goal > 0) need = M.strip - M.goal;
    }
    Searcher S(inst, Q, seed + 7919ULL * ++round, dl);
    Layout T(inst, x_hi - x_lo);
    T.rebuild(sub, x_hi - x_lo);
    const double gain = T.n_pairs() == 0 ? S.shrink_window(T, fix, 4.0 * min_step, min_step, 1, need) : 0.0;
    {
      std::lock_guard<std::mutex> lk(M.m);
      for (int i : id) --M.busy[i];
      if (gain <= 0) continue;
      // các mảnh liên quan phải còn nguyên bố cục, chỉ được dồn cùng một đoạn dx
      const double dx = M.items[id[0]].pose.x - snap[0].pose.x;
      bool fresh = true;
      for (size_t k = 0; k < id.size() && fresh; ++k)
        fresh = M.ver[id[k]] == ver[k] && std::fabs(M.items[id[k]].pose.x - snap[k].pose.x - dx) < 1e-9;
      if (!fresh) {
        ++M.stale;
        continue;
      }
      std::vector<Item> next = M.items;
      for (size_t i = 0; i < next.size(); ++i)
        if (side[i] == 2) next[i].pose.x -= gain;
      for (size_t k = 0; k < id.size(); ++k)
        if (fix[k] == 0) {
          next[id[k]].pose = T.items[k].pose;
          next[id[k]].pose.x += x_lo + dx;
        }
      Layout C(inst, M.strip - gain);
      C.rebuild(next, M.strip - gain);
      // Đoạn chỉ có vài mảnh cuối thì "rút" được nhiều hơn mảnh bên trái cho phép: lấy chiều dài thật.
      double xa = 0;
      for (const Placed& q : C.geo) xa = std::max(xa, q.box.x1);
      const double that = std::max(M.strip - gain, xa + 1e-6);
      if (C.n_pairs() > 0 || that >= M.strip - 1e-6) {
        ++M.stale;
        continue;
      }
      M.items = std::move(next);
      M.gain += M.strip - that;
      M.strip = that;
      ++M.wins;
      M.vet.push_back({std::chrono::duration<double>(std::chrono::steady_clock::now() - M.t0).count(), M.strip});
      for (size_t k = 0; k < id.size(); ++k)
        if (fix[k] == 0) ++M.ver[id[k]];
    }
  }
}

bool press_sheet(const Instance& inst, const SearchParams& P, const EpOpts& o, uint64_t seed, int threads, Deadline dl,
                 double L, std::vector<Item>& items, double* len) {
  if (items.empty()) return false;
  Marker M;
  M.items = items;
  M.goal = L;
  M.p_thua = o.p_thua;
  double longest = 0, x1 = 0;
  Placed g;
  for (const Item& it : items) {
    transform_shape(inst.types[it.type], it.pose, g);
    longest = std::max(longest, g.box.x1 - g.box.x0);
    x1 = std::max(x1, g.box.x1);
  }
  M.strip = x1 + 1e-6;
  *len = M.strip;
  Layout check(inst, M.strip);
  check.rebuild(items, M.strip);
  if (check.n_pairs() > 0) return false;
  const double start = M.strip;
  M.ver.assign(items.size(), 0);
  M.busy.assign(items.size(), 0);
  SearchParams Q = P;
  Q.pool_tries = o.pool;
  Q.sep_no_improve = o.ni;
  Q.sep_strikes = o.strikes;
  Q.nen = 0;
  std::vector<std::thread> th;
  for (int k = 0; k < threads; ++k)
    th.emplace_back([&, k] {
      try {
        SearchParams R = Q;
        if (k % 2) R.nen = o.nen;  // nửa số luồng nén thêm bằng QP sau mỗi lần ép được: hai kiểu bù nhau
        window_worker(inst, R, seed + 97ULL * k, dl, o.win_lo * longest, o.win_hi * longest, o.step_mm, o.p_end, M);
      } catch (const std::exception& e) {
        std::fprintf(stderr, "ép tấm, luồng %d dừng: %s\n", k, e.what());
      }
    });
  for (auto& t : th) t.join();
  items = M.items;
  *len = M.strip;
  if (o.log) {
    std::fprintf(stderr, "ép tấm: %.1f -> %.1f (đích %.0f), %d lượt, %d được, %d trùng\n", start, M.strip, L, M.tries, M.wins, M.stale);
    std::fprintf(stderr, "vết:");
    for (const auto& v : M.vet) std::fprintf(stderr, " %.1f:%.1f", v.first, v.second);
    std::fprintf(stderr, "\n");
  }
  return M.strip <= L;
}
