// Chia đơn theo véc-tơ số lớp.
//
// Mô hình dài(v) = a + Σ b[s]·v[s]: cắt đúng số thì phần vải Σ b[s]·Q[s] là hằng số, tiền chỉ còn phụ thuộc tổng số lớp
// và số lần cắt. Cần tìm: số lớp p_j của từng sơ đồ (p_j quá max_lop thì sơ đồ đó cắt nhiều lần). Cách tìm: duyệt các
// mức (L lần cắt, T lớp) theo tiền tăng dần; ở mỗi mức thử các véc-tơ p
// (vét cạn nếu ít, không thì tìm kiếm cục bộ); với mỗi p, quay lui theo cỡ để chia số bộ cho vừa bàn.
#include "chia.hpp"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <map>
#include <mutex>
#include <numeric>
#include <random>
#include <set>
#include <sstream>
#include <thread>

#include "json.hpp"

namespace {

using Vec = std::vector<int>;
using KeHoach = std::vector<std::pair<Vec, int>>;  // (số bộ từng cỡ, số lớp)
using Rng = std::mt19937;
using Clock = std::chrono::steady_clock;

constexpr int BAN_NHIEU = 9;  // số sơ đồ khác nhau nhiều nhất: nhiều hơn thì mỗi sơ đồ được ít giờ xếp

struct De {
  int S = 0, max_bo = 0, K = 0, it = 1, mlc = 1, b2 = 1;  // it, mlc: số bước lớp ít/nhiều nhất một lần cắt
  std::vector<int> lo, hi;                                // số bước lớp × số bộ phải cắt của từng cỡ
  std::vector<double> b;
  double a = 0, e = 0, D = 0, cap = 0, gia = 0;           // cap: chỗ cho các bộ trên một sơ đồ chưa xếp
  double can = 0;                                         // Σ b·lo
  std::set<Vec> cam;
  std::map<Vec, double> that;
};

// Các kế hoạch rẻ nhất tìm được, dùng chung giữa các luồng.
struct Kho {
  size_t n = 20;
  std::mutex m;
  std::multimap<double, KeHoach> ds;
  std::set<KeHoach> co;
  std::atomic<double> re{1e300};  // tiền rẻ nhất
  std::atomic<int> lan{0}, lop{0};  // số lần cắt và số bước lớp của kế hoạch rẻ nhất

  void them(double tien, KeHoach kh, int so_lan, int so_lop) {
    std::sort(kh.begin(), kh.end(), [](const auto& x, const auto& y) { return x.second != y.second ? x.second > y.second : x.first < y.first; });
    std::lock_guard<std::mutex> khoa(m);
    if (ds.size() >= n && tien >= ds.rbegin()->first) return;
    if (!co.insert(kh).second) return;
    if (tien < re) lan = so_lan, lop = so_lop;
    ds.emplace(tien, std::move(kh));
    if (ds.size() > n) {
      auto cuoi = std::prev(ds.end());
      co.erase(cuoi->second);
      ds.erase(cuoi);
    }
    re = ds.begin()->first;
  }
};

// Với véc-tơ số lớp p (giảm dần), tìm số bộ từng cỡ cho mỗi lần cắt.
class Chia {
 public:
  Chia(const De& d, Rng& rng) : d_(d), rng_(rng) {}

  // Trả về 2 nếu chia được (kế hoạch ghi vào kho), không thì phần đơn xếp được (0..1) để tìm kiếm cục bộ bám theo.
  double thu(const Vec& p, Kho& kho, int gioi_han) {
    J_ = (int)p.size();
    p_ = &p;
    cho_.assign(J_, d_.cap);
    bo_.assign(J_, d_.max_bo);
    n_.assign(J_, Vec(d_.S, 0));
    thu_tu_.resize(d_.S);
    std::iota(thu_tu_.begin(), thu_tu_.end(), 0);
    std::vector<double> khoa(d_.S);  // cỡ to và nhiều chia trước, xáo nhẹ
    std::uniform_real_distribution<double> xao(0.7, 1.3);
    for (int s = 0; s < d_.S; ++s) khoa[s] = d_.b[s] * std::sqrt((double)d_.lo[s]) * xao(rng_);
    std::sort(thu_tu_.begin(), thu_tu_.end(), [&](int x, int y) { return khoa[x] > khoa[y]; });
    ung_.resize(d_.S);
    ucln_.assign(J_ + 1, 0);
    for (int j = J_ - 1; j >= 0; --j) ucln_[j] = std::gcd(ucln_[j + 1], p[j]);
    nut_ = gioi_han;
    xa_ = 0;
    if (quay(0, 0.0, kho)) return 2.0;
    return xa_;
  }

 private:
  const De& d_;
  Rng& rng_;
  int J_ = 0, nut_ = 0, nut_co_ = 0;
  double xa_ = 0;
  const Vec* p_ = nullptr;
  std::vector<double> cho_;
  Vec bo_, thu_tu_, mx_, tam_, ucln_;
  std::vector<long> duoi_;
  std::vector<Vec> n_;
  std::vector<std::vector<std::pair<double, Vec>>> ung_;  // các cách chia một cỡ, theo tầng quay lui

  // Mọi (tối đa 24) cách viết số bước lớp của cỡ s thành Σ p_j·n_j mà còn vừa các sơ đồ.
  void liet_ke(int s, int j, long da, std::vector<std::pair<double, Vec>>& ra) {
    if (ra.size() >= 24 || --nut_co_ < 0) return;
    const long thieu = d_.lo[s] - da, du = d_.hi[s] - da;
    if (thieu <= 0) {  // đủ rồi: các lần cắt còn lại không có cỡ này
      double diem = 0;
      for (int k = 0; k < J_; ++k) {
        const int n = k < j ? tam_[k] : 0;
        const double c = cho_[k] - n * d_.b[s];
        diem += (*p_)[k] * c * c;
      }
      diem *= std::uniform_real_distribution<double>(0.9, 1.1)(rng_);
      diem += -thieu * d_.b[s] * d_.cap * 4;  // cắt dư thì xếp sau
      ra.emplace_back(diem, Vec(tam_.begin(), tam_.begin() + j));
      ra.back().second.resize(J_, 0);
      return;
    }
    if (j >= J_ || duoi_[j] < thieu) return;
    if (d_.lo[s] == d_.hi[s] && thieu % ucln_[j]) return;
    const int q = (*p_)[j];
    const long it = std::max(0L, (thieu - duoi_[j + 1] + q - 1) / q), nhieu = std::min((long)mx_[j], du / q);
    if (it > nhieu) return;
    if (j == J_ - 1) {
      const long n = std::max(it, (thieu + q - 1) / q);
      if (n > nhieu) return;
      tam_[j] = (int)n;
      liet_ke(s, j + 1, da + n * q, ra);
      return;
    }
    // thử trước giá trị gần phần chia đều theo chỗ trống
    const double goc = (double)mx_[j] * thieu / duoi_[j] + std::uniform_real_distribution<double>(-0.7, 0.7)(rng_);
    long x = std::min(nhieu, std::max(it, (long)std::llround(goc))), y = x + 1;
    --x;
    long giua = x + 1;
    tam_[j] = (int)giua;
    liet_ke(s, j + 1, da + giua * q, ra);
    while ((x >= it || y <= nhieu) && ra.size() < 24 && nut_co_ >= 0) {
      if (y <= nhieu) {
        tam_[j] = (int)y;
        liet_ke(s, j + 1, da + y * q, ra);
        ++y;
      }
      if (x >= it) {
        tam_[j] = (int)x;
        liet_ke(s, j + 1, da + x * q, ra);
        --x;
      }
    }
  }

  bool quay(int tang, double xong, Kho& kho) {
    if (tang == d_.S) return ghi(kho);
    if (--nut_ < 0) return false;
    const int s = thu_tu_[tang];
    mx_.assign(J_, 0);
    tam_.assign(J_, 0);
    duoi_.assign(J_ + 1, 0);
    for (int j = J_ - 1; j >= 0; --j) {
      mx_[j] = std::min(bo_[j], (int)((cho_[j] + 1e-9) / d_.b[s]));
      duoi_[j] = duoi_[j + 1] + (long)mx_[j] * (*p_)[j];
    }
    auto& ra = ung_[tang];
    ra.clear();
    nut_co_ = 400;
    liet_ke(s, 0, 0, ra);
    std::sort(ra.begin(), ra.end());
    const int nhanh = tang < 3 ? 4 : 2;
    for (int i = 0; i < (int)ra.size() && i < nhanh && nut_ >= 0; ++i) {
      const Vec c = ra[i].second;
      for (int j = 0; j < J_; ++j) {
        cho_[j] -= c[j] * d_.b[s];
        bo_[j] -= c[j];
        n_[j][s] = c[j];
      }
      const double moi = xong + d_.b[s] * d_.lo[s];
      xa_ = std::max(xa_, moi / d_.can);
      const bool duoc = quay(tang + 1, moi, kho);
      for (int j = 0; j < J_; ++j) {
        cho_[j] += c[j] * d_.b[s];
        bo_[j] += c[j];
        n_[j][s] = 0;
      }
      if (duoc) return true;
    }
    return false;
  }

  bool ghi(Kho& kho) {
    std::map<Vec, int> gop;
    for (int j = 0; j < J_; ++j)
      if (std::any_of(n_[j].begin(), n_[j].end(), [](int x) { return x > 0; })) gop[n_[j]] += (*p_)[j];
    double tien = 0;
    int lan = 0, lop = 0;
    KeHoach kh;
    for (const auto& [v, q] : gop) {
      if (d_.cam.count(v)) return false;
      const int k = (q + d_.mlc - 1) / d_.mlc;
      if (q / k < d_.it) return false;
      lan += k;
      lop += q;
      const auto t = d_.that.find(v);
      double dai = d_.a;
      if (t != d_.that.end()) dai = t->second;
      else
        for (int s = 0; s < d_.S; ++s) dai += v[s] * d_.b[s];
      tien += (double)q * d_.b2 * (dai + d_.e);
      kh.emplace_back(v, q * d_.b2);
    }
    if (lan > d_.K) return false;
    kho.them(tien + d_.gia * lan, std::move(kh), lan, lop);
    return true;
  }
};

// Số lần cắt mà véc-tơ số lớp cần.
int so_lan(const De& d, const Vec& p) {
  int n = 0;
  for (int q : p) n += (q + d.mlc - 1) / d.mlc;
  return n;
}

// Số lớp cho tối đa BAN_NHIEU sơ đồ, tổng T, cần không quá L lần cắt: rải đều rồi chuyển ngẫu nhiên, hoặc dồn đầy.
Vec ngau_nhien(const De& d, int L, int T, Rng& rng) {
  const int J = std::min(L, BAN_NHIEU);
  Vec tran(J, d.mlc), p(J, d.it);
  for (int i = J; i < L; ++i) tran[rng() % J] += d.mlc;  // sơ đồ được cắt nhiều lần
  int con = T - J * d.it;
  const int kieu = rng() % 3;
  const int buoc = (rng() % 2) ? 5 : 1;
  if (kieu == 0) {  // dồn đầy
    const int day = rng() % J;
    for (int i = 0; i < day && con > 0; ++i) {
      const int x = std::min(con, tran[i] - p[i]);
      p[i] += x;
      con -= x;
    }
  }
  while (con > 0) {
    const int i = rng() % J;
    int x = kieu == 1 ? std::max(1, con / J) : 1 + rng() % std::max(1, d.mlc / 2);
    x = std::max(1, x / buoc * buoc);
    x = std::min({x, con, tran[i] - p[i]});
    p[i] += x;
    con -= x;
  }
  std::sort(p.rbegin(), p.rend());
  return p;
}

// Chuyển vài lớp từ sơ đồ này sang sơ đồ khác.
bool chuyen(const De& d, int L, Vec& p, Rng& rng) {
  const int J = (int)p.size();
  if (J < 2) return false;
  static const int BUOC[] = {1, 1, 2, 3, 5, 5, 10, 20};
  for (int lan = 0; lan < 10; ++lan) {
    const int i = rng() % J, j = rng() % J;
    const int x = std::min(BUOC[rng() % 8], p[i] - d.it);
    if (i == j || x <= 0) continue;
    p[i] -= x;
    p[j] += x;
    if (so_lan(d, p) > L) {
      p[i] += x;
      p[j] -= x;
      continue;
    }
    std::sort(p.rbegin(), p.rend());
    return true;
  }
  return false;
}

// Mọi véc-tơ giảm dần; false nếu nhiều hơn `tran`.
bool vet_can(const De& d, int L, int T, int lon, Vec& p, std::vector<Vec>& ra, size_t tran) {
  if (L == 1) {
    if (T < d.it || T > lon) return true;
    p.push_back(T);
    ra.push_back(p);
    p.pop_back();
    return ra.size() <= tran;
  }
  for (int x = std::min(lon, T - (L - 1) * d.it); x >= d.it && (long)x * L >= T; --x) {
    p.push_back(x);
    const bool duoc = vet_can(d, L - 1, T - x, x, p, ra, tran);
    p.pop_back();
    if (!duoc) return false;
  }
  return true;
}

void thu_muc(const De& d, int L, int T, int suc, Chia& chia, Kho& kho, Rng& rng, const Clock::time_point& het) {
  std::vector<Vec> ds;
  Vec p;
  if (L <= 4 && vet_can(d, L, T, d.mlc, p, ds, (size_t)suc * 3)) {
    std::shuffle(ds.begin(), ds.end(), rng);
    for (const Vec& v : ds) {
      chia.thu(v, kho, 40 + suc);
      if (Clock::now() > het) return;
    }
    return;
  }
  Vec cur;
  double diem = -1;
  int yen = 0, trung = 0;
  for (int i = 0; i < suc && trung < 6 && Clock::now() <= het; ++i) {
    Vec moi = cur;
    if (diem < 0 || yen > 15 || !chuyen(d, L, moi, rng)) {
      moi = ngau_nhien(d, L, T, rng);
      diem = -1;
      yen = 0;
    }
    const double x = chia.thu(moi, kho, 40);
    if (x >= 2) {  // được rồi: thử thêm vài hàng xóm để có nhiều kế hoạch khác nhau
      ++trung;
      cur = moi;
      diem = 0;
      continue;
    }
    if (x >= diem) {
      yen = x > diem ? 0 : yen + 1;
      cur = moi;
      diem = x;
    } else {
      ++yen;
    }
  }
}

std::vector<double> day_so(const JVal& j) {
  std::vector<double> r;
  for (const auto& x : j.arr) r.push_back(x.num);
  return r;
}

Vec vec_nguyen(const JVal& j) {
  Vec r;
  for (const auto& x : j.arr) r.push_back((int)std::llround(x.num));
  return r;
}

const JVal& lay(const JVal& j, const char* k) {
  const JVal* x = j.get(k);
  if (!x) throw std::runtime_error(std::string("thiếu khóa ") + k);
  return *x;
}

De doc(const JVal& j) {
  De d;
  d.b = day_so(lay(j, "b"));
  d.S = (int)d.b.size();
  d.b2 = lay(j, "lop_chan").num != 0 || lay(j, "lop_chan").b ? 2 : 1;
  for (double q : day_so(lay(j, "Q"))) d.lo.push_back(((int)q + d.b2 - 1) / d.b2);
  for (double q : day_so(lay(j, "tren"))) d.hi.push_back((int)q / d.b2);
  d.a = lay(j, "a").num;
  d.e = lay(j, "e").num;
  d.D = lay(j, "D").num;
  d.cap = d.D * 1.005 - d.a;  // mô hình có thể đoán thừa: cho dài hơn bàn 0,5%
  d.gia = lay(j, "gia_cat").num;
  d.max_bo = (int)lay(j, "max_bo").num;
  d.K = (int)lay(j, "max_lan_cat").num;
  d.mlc = (int)lay(j, "max_lop").num / d.b2;
  d.it = std::max(1, ((int)lay(j, "min_lop").num + d.b2 - 1) / d.b2);
  if ((int)d.lo.size() != d.S || (int)d.hi.size() != d.S) throw std::runtime_error("Q, tren, b khác độ dài");
  for (int s = 0; s < d.S; ++s) {
    if (d.b[s] <= 0) throw std::runtime_error("b phải dương");
    d.can += d.b[s] * d.lo[s];
  }
  if (const JVal* x = j.get("cam"))
    for (const auto& v : x->arr) d.cam.insert(vec_nguyen(v));
  if (const JVal* x = j.get("that"))
    for (const auto& v : x->arr)
      if ((int)v.arr.size() == 2) d.that[vec_nguyen(v.arr[0])] = v.arr[1].num;
  return d;
}

void giai(const De& d, double giay, int luong, unsigned hat, Kho& kho) {
  const auto t0 = Clock::now();
  const auto het = t0 + std::chrono::microseconds((long long)(giay * 1e6));
  if (d.mlc < d.it || d.can <= 0 || d.cap <= 0) return;
  for (int s = 0; s < d.S; ++s)
    if (d.lo[s] > d.hi[s] || d.b[s] > d.cap) return;
  const long tong_bo = std::accumulate(d.lo.begin(), d.lo.end(), 0L);
  const int Tmin = std::max((int)std::ceil(d.can / d.cap - 1e-9), (int)((tong_bo + d.max_bo - 1) / d.max_bo));
  const double c1 = d.b2 * (d.a + d.e);
  std::vector<std::pair<double, std::pair<int, int>>> muc;  // (tiền cận dưới, (L, T))
  for (int L = std::max(1, (Tmin + d.mlc - 1) / d.mlc); L <= d.K; ++L)
    for (int T = std::max(Tmin, L * d.it); T <= L * d.mlc; ++T) muc.push_back({c1 * T + d.b2 * d.can + d.gia * L, {L, T}});
  std::sort(muc.begin(), muc.end());
  if (muc.empty()) return;

  const int Lmin = muc.front().second.first;
  std::atomic<size_t> ke{0};
  auto lam = [&](int t) {
    Rng rng(hat * 7919u + t);
    Chia chia(d, rng);
    // dò trước vài mức rộng rãi, để đơn lớn có ngay một kế hoạch làm mốc
    static const double RONG[] = {0.3, 0.6, 0.9};
    for (int them : {1, 3, 6, 12})
      for (double r : RONG) {
        const int L = std::min(d.K, Lmin + them), thap = std::max(Tmin, L * d.it), cao = L * d.mlc;
        if (kho.re < 1e299 || Clock::now() > het || thap > cao) break;
        thu_muc(d, L, thap + (int)(r * (cao - thap)), 30, chia, kho, rng, het);
      }
    int vong = 0;
    for (long lan = 0; Clock::now() <= het; ++lan) {
      const double tran = kho.re + 3 * c1 + 1e-6;  // đắt hơn cái rẻ nhất quá vài lớp thì thôi
      const int suc = 12 << std::min(vong, 8);
      if ((lan & 1) && kho.re < 1e299) {  // mức ngay dưới kế hoạch rẻ nhất: bớt lớp hoặc bớt lần cắt
        const int bot = (int)(rng() % 3), L = kho.lan - bot;
        const int xa = 1 + (int)(rng() % ((rng() & 1) ? 4 : std::max(4, d.mlc)));
        const int T = bot ? std::min(kho.lop + (int)(rng() % std::max(1, d.mlc / 2)), L * d.mlc) - (int)(rng() % 4) : kho.lop - xa;
        if (L >= 1 && T >= std::max(Tmin, L * d.it) && T <= L * d.mlc && c1 * T + d.b2 * d.can + d.gia * L < kho.re - 1e-6)
          thu_muc(d, L, T, suc, chia, kho, rng, het);
        continue;
      }
      const size_t i = ke++;  // quét từ mức rẻ lên; hết thì quét lại với sức gấp đôi
      if (i >= muc.size() || muc[i].first > tran) {
        ke = 0;
        ++vong;
        continue;
      }
      thu_muc(d, muc[i].second.first, muc[i].second.second, suc, chia, kho, rng, het);
    }
  };
  std::vector<std::thread> ds;
  for (int t = 1; t < luong; ++t) ds.emplace_back(lam, t);
  lam(0);
  for (auto& t : ds) t.join();
}

}  // namespace

int chia_main(int argc, char** argv) {
  const char* vao = nullptr;
  const char* ra = nullptr;
  double giay = 1.0;
  int luong = 2;
  unsigned hat = 1;
  size_t so = 20;
  for (int i = 1; i < argc; ++i) {
    auto tiep = [&]() { return i + 1 < argc ? argv[++i] : "0"; };
    if (!std::strcmp(argv[i], "--time")) giay = std::atof(tiep());
    else if (!std::strcmp(argv[i], "--threads")) luong = std::max(1, std::atoi(tiep()));
    else if (!std::strcmp(argv[i], "--seed")) hat = (unsigned)std::atoi(tiep());
    else if (!std::strcmp(argv[i], "--so")) so = std::max(1, std::atoi(tiep()));
    else if (!vao) vao = argv[i];
    else ra = argv[i];
  }
  if (!vao || !ra) {
    std::fprintf(stderr, "nest chia <vao.json> <ra.json> [--time S] [--threads N] [--seed K] [--so N]\n");
    return 2;
  }
  try {
    std::ifstream f(vao, std::ios::binary);
    std::stringstream ss;
    ss << f.rdbuf();
    const std::string chu = ss.str();
    const De d = doc(JsonParser(chu).parse());
    Kho kho;
    kho.n = so;
    giai(d, giay, luong, hat, kho);
    std::ofstream o(ra, std::ios::binary);
    o << "{\"ke_hoach\":[";
    bool dau = true;
    for (const auto& [tien, kh] : kho.ds) {
      o << (dau ? "" : ",") << "[";
      dau = false;
      for (size_t j = 0; j < kh.size(); ++j) {
        o << (j ? "," : "") << "[[";
        for (int s = 0; s < d.S; ++s) o << (s ? "," : "") << kh[j].first[s];
        o << "]," << kh[j].second << "]";
      }
      o << "]";
    }
    o << "]}\n";
    return o ? 0 : 1;
  } catch (const std::exception& ex) {
    std::fprintf(stderr, "chia: %s\n", ex.what());
    return 1;
  }
}
