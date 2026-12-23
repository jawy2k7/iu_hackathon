import sys
p=sys.argv[1]+'/so_do.cpp'
s=open(p,encoding='utf-8',newline='').read().replace('\r\n','\n')
a=s.index('void write_order(')
new='''// Đấu loại khối: mỗi luồng dựng nhanh `per_thread` khối, chỉ giữ `keep` khối hứa hẹn nhất rồi dồn mọi luồng ép tiếp,
// giữa chừng bỏ nửa kém. Kết quả của một khởi đầu phụ thuộc nhiều vào may rủi, nên thử nhiều và bỏ sớm.
template <class Par>
std::vector<Start> race_starts(const Order& o, const Pairing& pr, const SearchParams& P, uint64_t seed,
                               const std::vector<const Plan*>& jobs, int per_thread, int keep, double first, Deadline dl,
                               Par&& parallel) {
  const Instance& inst = o.inst;
  const int T = static_cast<int>(jobs.size());
  struct Block {
    const Plan* pl = nullptr;
    std::vector<Item> items;
    double per = std::numeric_limits<double>::infinity(), est = std::numeric_limits<double>::infinity();
  };
  std::vector<Block> bl;
  std::mutex m;
  const double span = left_s(dl);
  auto score = [&](Block& b) { b.est = b.pl->copies * b.per + area_of(o, b.pl->rest) / (0.77 * inst.W); };
  auto rank = [&](int n) {
    std::stable_sort(bl.begin(), bl.end(), [](const Block& x, const Block& y) { return x.est < y.est; });
    if (static_cast<int>(bl.size()) > n) bl.resize(static_cast<size_t>(n));
  };
  parallel([&](int k) {
    for (int r = 0; r < per_thread; ++r) {
      Block b;
      b.pl = jobs[(k + r) % T];
      Plan only = *b.pl;  // chỉ dựng khối, phần dư để sau
      only.rest.assign(only.rest.size(), 0);
      const int j = k + T * r;
      const bool use_pairs = j % 4 != 3 && !pr.parts.empty();
      Parts q = build_parts(o, use_pairs ? &pr : nullptr, P, seed * 1000003ULL + 17ULL * j, only,
                            after(first * span / per_thread));
      if (q.block.empty()) continue;
      b.items = std::move(q.block);
      b.per = q.per;
      score(b);
      std::lock_guard<std::mutex> lk(m);
      bl.push_back(std::move(b));
    }
  });
  const double t1 = first + 0.5 * (0.88 - first);
  int round = 0;
  for (const double end : {t1, 0.88}) {
    rank(round == 0 ? keep : std::max(1, keep / 2));
    if (bl.empty()) return {};
    const int G = static_cast<int>(bl.size());
    std::vector<TileShared> sh(bl.size());
    const Deadline db = after(end * span - (span - left_s(dl)));
    parallel([&](int k) {
      const Block& b = bl[k % G];
      Layout Q(inst, inst.L);
      Q.periodic = b.pl->copies > 1;
      Q.rebuild(b.items, b.per);
      SearchParams R = P;
      R.ruin_lns = (k / G) % 2 == 1;
      Searcher S(inst, R, seed * 7919ULL + 104729ULL * (round + 1) + k, db);
      S.continue_strip(Q, &sh[k % G]);
    });
    for (int g = 0; g < G; ++g) {
      if (sh[g].best_items.empty()) continue;
      bl[g].items = sh[g].best_items;
      bl[g].per = sh[g].best_strip;
      score(bl[g]);
    }
    ++round;
  }
  rank(keep);
  const int G = static_cast<int>(bl.size());
  std::vector<std::vector<Item>> rest(bl.size());
  std::vector<double> rl(bl.size(), std::numeric_limits<double>::infinity());
  parallel([&](int k) {
    const int g = k % G;
    if (area_of(o, bl[g].pl->rest) <= 0) return;
    double len = 0;
    std::vector<Item> r = pack_straight(inst, k / G % 2 == 0 && !pr.parts.empty() ? &pr : nullptr, P, seed + 31 * k,
                                        counts_of(o, bl[g].pl->rest, true), dl, k % 3, &len);
    std::lock_guard<std::mutex> lk(m);
    if (len < rl[g]) {
      rl[g] = len;
      rest[g] = std::move(r);
    }
  });
  std::vector<Start> out;
  for (int g = 0; g < G; ++g) out.push_back(assemble(inst, bl[g].items, bl[g].per, bl[g].pl->copies, rest[g], rl[g]));
  return out;
}

'''
s=s[:a]+new+s[a:]
x='  } else if (a.coop) {\n'; assert s.count(x)==1
s=s.replace(x,'''  } else if (const char* e = std::getenv("X_RACE"); e && std::atoi(e) > 0) {
    const char* g = std::getenv("X_KEEP");
    const char* f = std::getenv("X_FIRST");
    starts = race_starts(o, pr, P, a.seed, jobs, std::atoi(e), g ? std::atoi(g) : 4, f ? std::atof(f) : 0.45, dl1, parallel);
'''+x)
open(p,'w',encoding='utf-8',newline='\n').write(s)
