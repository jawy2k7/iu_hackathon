import sys
d=sys.argv[1]
def sub(f,a,b,n=1):
    s=open(f'{d}/{f}',encoding='utf-8',newline='').read().replace('\r\n','\n'); assert s.count(a)==n,(f,a[:60],s.count(a))
    open(f'{d}/{f}','w',encoding='utf-8',newline='\n').write(s.replace(a,b))
sub('search.hpp','  double refine_min = 0.05;','''  int starts = 1;            // số vị trí khác nhau được tinh chỉnh khi dời một mảnh
  bool cd_diag = false;      // tinh chỉnh dò cả hai đường chéo, không chỉ ngang và dọc
  double refine_min = 0.05;''')
sub('search.hpp','  void squeeze(Layout& L, double new_strip);','''  void refine_diag(Layout& L, int i, Pose& p, Placed& g, double& cost, double from, double to);
  struct Try {
    double c;
    Pose p;
    Placed g;
  };
  std::vector<Try> tries_;  // các vị trí tốt nhất, khác nhau, của mảnh đang dời
  void squeeze(Layout& L, double new_strip);''')
f='search.cpp'
s=open(f'{d}/{f}',encoding='utf-8',newline='').read().replace('\r\n','\n')
a=s.index('void Searcher::move_item('); b=s.index('// Coordinate descent on (x, y[, theta])')
m=s[a:b]
assert m.count('const double c = L.eval(i, cand_, best_c);\n')==2
m=m.replace('const double c = L.eval(i, cand_, best_c);\n','const double c = L.eval(i, cand_, multi ? limit() : best_c);\n    if (multi) report(c, p, cand_);\n')
m=m.replace('  ++st_.moves;\n','''  ++st_.moves;
  // Giữ `starts` vị trí tốt nhất cách nhau đủ xa: vị trí tốt nhất lúc lấy mẫu chưa chắc tốt nhất sau khi tinh chỉnh.
  const bool multi = P_.starts > 1;
  const size_t K = static_cast<size_t>(P_.starts);
  const double dim = std::min(best_g_.box.x1 - best_g_.box.x0, best_g_.box.y1 - best_g_.box.y0);
  auto limit = [&]() { return tries_.size() < K ? kInf : tries_.back().c; };
  auto report = [&](double c, const Pose& p, const Placed& g) {
    if (c >= limit()) return;
    for (size_t k = 0; k < tries_.size(); ++k) {
      Try& t2 = tries_[k];
      if (t2.p.th != p.th || std::fabs(t2.g.box.x0 - g.box.x0) > 0.05 * dim || std::fabs(t2.g.box.y0 - g.box.y0) > 0.05 * dim) continue;
      if (t2.c <= c) return;
      tries_.erase(tries_.begin() + static_cast<long>(k));
      break;
    }
    if (tries_.size() == K) tries_.pop_back();
    size_t k = tries_.size();
    while (k > 0 && tries_[k - 1].c > c) --k;
    tries_.insert(tries_.begin() + static_cast<long>(k), Try{c, p, g});
  };
  if (multi) {
    tries_.clear();
    report(best_c, best, best_g_);
  }
''')
m=m.replace('  refine(L, i, best, best_g_, best_c);\n','''  const bool diag = P_.cd_diag && !P_.free_rotation;
  if (multi && best_c > 0) {
    for (Try& t2 : tries_) {
      if (diag) refine_diag(L, i, t2.p, t2.g, t2.c, 0.25 * dim, 0.02 * dim);
      else refine(L, i, t2.p, t2.g, t2.c);
      if (t2.c < best_c) {
        best_c = t2.c;
        best = t2.p;
        best_g_ = t2.g;
      }
      if (best_c <= 0) break;
    }
  }
  if (diag) refine_diag(L, i, best, best_g_, best_c, multi ? 0.02 * dim : 0.05 * t.size, P_.refine_min);
  else if (!multi) refine(L, i, best, best_g_, best_c);
''')
m+='''// Tinh chỉnh vị trí theo 4 trục (ngang, dọc, hai đường chéo): khe giữa hai cạnh xiên chỉ trượt vào được theo đường chéo.
void Searcher::refine_diag(Layout& L, int i, Pose& p, Placed& g, double& cost, double from, double to) {
  double sx = from, sy = from, sign = 1.0;
  size_t axis = rng_.below(4);
  for (int it = 0; it < 80 && cost > 0 && (sx >= to || sy >= to); ++it) {
    const double dx = axis == 1 ? 0.0 : sx, dy = axis == 0 ? 0.0 : (axis == 3 ? -sy : sy);
    ++st_.evals;
    bool improved = false;
    for (int k = 0; k < 2 && !improved; ++k, sign = improved ? sign : -sign) {
      Pose q = p;
      if (!shift_container(g, L, sign * dx, sign * dy, q, cand_)) continue;
      const double c = L.eval(i, cand_, cost);
      if (c >= cost) continue;
      cost = c;
      p = q;
      g = cand_;
      improved = true;
      break;
    }
    const double m = axis < 2 ? (improved ? 1.5 : 0.5) : (improved ? 1.2247 : 0.7071);
    if (axis != 1) sx *= m;
    if (axis != 0) sy *= m;
    if (!improved) axis = rng_.below(4);
  }
}

'''
s=s[:a]+m+s[b:]
open(f'{d}/{f}','w',encoding='utf-8',newline='\n').write(s)
if len(sys.argv)>2:  # bản thử: chọn bằng biến môi trường
    sub('so_do.cpp','  P.sep_no_improve = a.ni;\n','''  P.sep_no_improve = a.ni;
  if (const char* e = std::getenv("X_START")) P.starts = std::atoi(e);
  if (const char* e = std::getenv("X_DIAG")) P.cd_diag = std::atoi(e) != 0;
''')
