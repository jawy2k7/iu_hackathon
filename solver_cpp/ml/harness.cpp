// Training-data harness: strip-packs exactly n_sets sets for a fixed time and prints one JSON line
// with the instance/type features (src/features.cpp), the used-length density and, per piece
// type, how many items ended at 0/90/180/270 degrees.
// Usage: harness <input.json> <n_sets> <seconds> <seed> [key=value ...]
//   keys: cfg=NAME (configuration from src/learned.cpp), ml=1 (learned rotation prior),
//         periodic=F (straight strip packing for a fraction F of the time, then periodic),
//         pairs=G (pack nesting pairs whose box-fill gain is >= G as rigid items, then split them),
//         group=N (with pairs: merge into groups of up to N pieces),
//         split=F (with pairs: rigid pairs for a fraction F of the time, then the single pieces),
//         ph (P(horizontal) for every type, replaces the prior), simp, poles, cs, fs, noimp, strikes,
//         shrink, shrinkmin, rmin, pool (SearchParams::pool_tries), wlo, whi, wdec (GLS weights)
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

#include "features.hpp"
#include "learned.hpp"
#include "pairs.hpp"
#include "tiling.hpp"
#include "search.hpp"

namespace {

void print_array(const double* v, int n) {
  std::printf("[");
  for (int i = 0; i < n; ++i) std::printf("%s%.17g", i ? "," : "", v[i]);
  std::printf("]");
}

}  // namespace

int main(int argc, char** argv) {
  if (argc < 5) {
    std::fprintf(stderr, "usage: harness <input.json> <n_sets> <seconds> <seed> [key=value ...]\n");
    return 2;
  }
  SearchParams P;
  PrepParams pp;
  double ph = -1, periodic = 0, pairs = 0, split = 0;
  int group = 2;
  bool ml = false;
  for (int i = 5; i < argc; ++i) {
    const std::string s = argv[i];
    const size_t eq = s.find('=');
    if (eq == std::string::npos) {
      std::fprintf(stderr, "bad argument %s\n", s.c_str());
      return 2;
    }
    const std::string k = s.substr(0, eq);
    const double v = std::atof(s.c_str() + eq + 1);
    if (k == "cfg") {
      const int c = config_index(s.substr(eq + 1));
      if (c < 0) {
        std::fprintf(stderr, "unknown config %s\n", s.c_str() + eq + 1);
        return 2;
      }
      apply_config(c, pp, P);
    } else if (k == "ph") ph = v;
    else if (k == "periodic") periodic = v;
    else if (k == "pairs") pairs = v;
    else if (k == "split") split = v;
    else if (k == "group") group = static_cast<int>(v);
    else if (k == "ml") ml = v != 0;
    else if (k == "simp") pp.simplify_frac = v;
    else if (k == "poles") pp.max_poles = static_cast<int>(v);
    else if (k == "cs") P.container_samples = static_cast<int>(v);
    else if (k == "fs") P.focused_samples = static_cast<int>(v);
    else if (k == "noimp") P.sep_no_improve = static_cast<int>(v);
    else if (k == "strikes") P.sep_strikes = static_cast<int>(v);
    else if (k == "shrink") P.shrink_init = v;
    else if (k == "shrinkmin") P.shrink_min = v;
    else if (k == "rmin") P.refine_min = v;
    else if (k == "pool") P.pool_tries = static_cast<int>(v);
    else if (k == "ruin") P.ruin_lns = v != 0;
    else if (k == "wlo") P.w_low = v;
    else if (k == "whi") P.w_high = v;
    else if (k == "wdec") P.w_decay = v;
    else {
      std::fprintf(stderr, "unknown key %s\n", k.c_str());
      return 2;
    }
  }
  Instance inst = load_instance(argv[1]);
  preprocess(inst, pp);
  if (ml) apply_rotation_prior(inst);
  if (ph >= 0)
    for (PieceType& t : inst.types) {
      t.rot_w[0] = t.rot_w[2] = 0.5 * ph;
      t.rot_w[1] = t.rot_w[3] = 0.5 * (1 - ph);
    }
  const int n = std::atoi(argv[2]);
  const double secs = std::atof(argv[3]);
  using C = std::chrono::steady_clock;
  auto after = [&](double s) {
    return Deadline{C::now() + std::chrono::duration_cast<C::duration>(std::chrono::duration<double>(s))};
  };
  const uint64_t seed = std::strtoull(argv[4], nullptr, 10);
  const Deadline dl = after(secs);
  const bool direct_per = periodic < 0;
  const Deadline dl1 = periodic > 0 ? after(periodic * secs) : dl;
  Layout L(inst, inst.L);
  long long moves = 0;
  int n_comp = 0;
  if (pairs > 0) {
    const Pairing pr = make_pairs(inst, pp, pairs, group, std::min(2.0, 0.05 * secs));
    for (const auto& prt : pr.parts) n_comp += prt.size() > 2 ? 100 : 1;  // groups counted in hundreds
    if (direct_per) {
      const Deadline dlp = after(0.60 * secs);
      Searcher S(pr.inst, P, seed, dlp);
      Layout LP(pr.inst, inst.L);
      S.minimize_periodic_pool(LP, pair_pool(pr, n));
      std::vector<Item> exp = expand_pairs(pr, LP.items);
      Placed g;
      for (Item& it : exp) {
        transform_shape(inst.types[it.type], it.pose, g);
        it.pose.x -= LP.strip * std::floor(g.box.x0 / LP.strip);
      }
      L.periodic = true;
      L.rebuild(exp, LP.strip);
      moves = S.stats().moves;
      Searcher S2(inst, P, seed + 1, dl);
      S2.continue_strip(L);
      moves += S2.stats().moves;
    } else {
      const Deadline dlp = split > 0 ? Deadline{C::now() + std::chrono::duration_cast<C::duration>((dl1.t - C::now()) * split)} : dl1;
      Searcher S(pr.inst, P, seed, dlp);
      Layout LP(pr.inst, inst.L);
      S.minimize_pool(LP, pair_pool(pr, n));
      L.rebuild(expand_pairs(pr, LP.items), LP.strip);
      moves = S.stats().moves;
      if (split > 0) {
        Searcher S3(inst, P, seed + 2, dl1);
        S3.continue_strip(L);
        moves += S3.stats().moves;
      }
    }
  } else if (direct_per) {
    Searcher S(inst, P, seed, dl);
    S.minimize_periodic_strip(L, n);
    moves = S.stats().moves;
  } else {
    Searcher S(inst, P, seed, dl1);
    S.minimize_strip(L, n);
    moves = S.stats().moves;
  }
  // Effective length of one block when blocks are repeated: straight blocks need the 1 mm gap.
  double eff = direct_per ? L.strip : (L.max_x() + kEdge + kGap);
  if (periodic > 0) {
    Layout Q(inst, inst.L);
    Q.periodic = true;
    Q.rebuild(L.items, L.max_x() + kEdge + kGap + 1e-6);
    Searcher S2(inst, P, seed + 1, dl);
    S2.continue_strip(Q);
    moves += S2.stats().moves;
    eff = Q.strip;
    double x0 = 1e18, x1 = -1e18;
    for (const Placed& g : Q.geo) {
      x0 = std::min(x0, g.box.x0);
      x1 = std::max(x1, g.box.x1);
    }
    std::vector<Item> cut = Q.items;
    const double ext = rewrap_min_extent(inst, cut, Q.strip);
    std::fprintf(stderr, "period %.1f, extent %.1f, overhang %.1f -> best cut: overhang %.1f\n", Q.strip, x1 - x0,
                 x1 - x0 - Q.strip, ext - Q.strip);
    L = Q;
  }

  std::vector<std::array<int, 4>> cnt(inst.types.size(), {0, 0, 0, 0});
  for (const Item& it : L.items) {
    const double q = std::fmod(it.pose.th, 2 * kPi) / (kPi / 2);
    cnt[it.type][((std::lround(q) % 4) + 4) % 4] += 1;
  }
  const double used = L.max_x() + kEdge;
  std::printf("{\"n\":%d,\"density\":%.6f,\"used\":%.4f,\"eff\":%.6f,\"pairs\":%d,\"composites\":%d,\"moves\":%lld,\"inst\":", n,
              n * inst.set_area / (inst.W * used), used, n * inst.set_area / (inst.W * eff), L.n_pairs(), n_comp, moves);
  const InstFeatures fi = instance_features(inst);
  print_array(fi.data(), kInstFeatures);
  std::printf(",\"types\":[");
  for (size_t t = 0; t < inst.types.size(); ++t) {
    const PieceType& pt = inst.types[t];
    const TypeFeatures ft = type_features(inst, pt);
    std::printf("%s{\"f\":", t ? "," : "");
    print_array(ft.data(), kTypeFeatures);
    std::printf(",\"fit\":[%d,%d,%d,%d],\"cnt\":[%d,%d,%d,%d],\"ph\":%.6f}", pt.fit_axis[0], pt.fit_axis[1],
                pt.fit_axis[2], pt.fit_axis[3], cnt[t][0], cnt[t][1], cnt[t][2], cnt[t][3], pt.rot_w[0] + pt.rot_w[2]);
  }
  std::printf("]}\n");
}
