import sys
d=sys.argv[1]
def sub(f,a,b):
    p=f'{d}/{f}'; s=open(p,encoding='utf-8',newline='').read().replace('\r\n','\n'); assert s.count(a)==1,(f,a[:70],s.count(a))
    open(p,'w',encoding='utf-8',newline='\n').write(s.replace(a,b))
sub('search.hpp','  bool shrink_to(Layout& T, double goal','  bool press(Layout& L) { return nen(L, dl_); }  // nén đồng loạt cả bản vẽ (đang sạch va chạm) bằng QP\n  bool shrink_to(Layout& T, double goal')
sub('so_do.cpp','''    parallel([&](int k) {
      window_worker(inst, Q, a.seed * 6151ULL + 97ULL * k, dw, O, M);
    });
''','''    const char* xr = std::getenv("X_ROUNDS");
    const int rounds = xr ? std::max(1, std::atoi(xr)) : 1;
    auto press = [&](const char* luc) {
      const auto t1 = Clock::now();
      Layout L(inst, M.strip);
      L.rebuild(M.items, M.strip);
      Searcher S(inst, P, a.seed, dl);
      if (L.n_pairs() == 0 && S.press(L)) {
        log("nén %s: rút %.2f mm trong %.2f s", luc, M.strip - L.strip, std::chrono::duration<double>(Clock::now() - t1).count());
        M.items = L.items;
        M.strip = L.strip;
        for (int& v : M.ver) ++v;
      } else {
        log("nén %s: không được, %.2f s", luc, std::chrono::duration<double>(Clock::now() - t1).count());
      }
    };
    if (xr) press("đầu");
    for (int r = 0; r < rounds; ++r) {
      const Deadline dr = after(left_s(dw) / (rounds - r));
      parallel([&](int k) { window_worker(inst, Q, a.seed * 6151ULL + 97ULL * k + 1000003ULL * r, dr, O, M); });
      if (xr) press("giữa");
    }
''')
