#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <mutex>
#include <numeric>
#include <random>
#include <string>
#include <vector>

#ifdef _OPENMP
#include <omp.h>
#endif

#include "src/geom_kernel.hpp"
#include "third_party/json.hpp"

using json = nlohmann::json;
using namespace nest;

constexpr double PI = 3.14159265358979323846;
constexpr double SKY_RES = 1.0;

struct FastWeightMap {
    std::vector<uint64_t> keys;
    std::vector<double> vals;
    size_t mask = 0;
    size_t used = 0;

    explicit FastWeightMap(size_t init_cap = 512) {
        size_t cap = 64;
        while (cap < init_cap) cap <<= 1;
        keys.assign(cap, 0ULL);
        vals.assign(cap, 1.0);
        mask = cap - 1;
    }

    static inline uint64_t mix64(uint64_t x) noexcept {
        x ^= x >> 30;
        x *= 0xbf58476d1ce4e5b9ULL;
        x ^= x >> 27;
        x *= 0x94d049bb133111ebULL;
        x ^= x >> 31;
        return x;
    }

    void clear() noexcept {
        std::fill(keys.begin(), keys.end(), 0ULL);
        std::fill(vals.begin(), vals.end(), 1.0);
        used = 0;
    }

    void rehash(size_t new_cap) {
        std::vector<uint64_t> old_k = std::move(keys);
        std::vector<double> old_v = std::move(vals);
        keys.assign(new_cap, 0ULL);
        vals.assign(new_cap, 1.0);
        mask = new_cap - 1;
        used = 0;
        for (size_t i = 0; i < old_k.size(); ++i) {
            if (old_k[i] != 0ULL) {
                size_t idx = static_cast<size_t>(mix64(old_k[i])) & mask;
                while (keys[idx] != 0ULL) idx = (idx + 1) & mask;
                keys[idx] = old_k[i];
                vals[idx] = old_v[i];
                ++used;
            }
        }
    }

    inline double get(uint64_t raw_key) const noexcept {
        uint64_t k = raw_key + 1ULL;
        size_t idx = static_cast<size_t>(mix64(k)) & mask;
        while (true) {
            uint64_t cur = keys[idx];
            if (cur == k) return vals[idx];
            if (cur == 0ULL) return 1.0;
            idx = (idx + 1) & mask;
        }
    }

    inline double& ref(uint64_t raw_key) {
        if ((used + 1) * 10 >= keys.size() * 7) rehash(keys.size() * 2);
        uint64_t k = raw_key + 1ULL;
        size_t idx = static_cast<size_t>(mix64(k)) & mask;
        while (true) {
            uint64_t cur = keys[idx];
            if (cur == k) return vals[idx];
            if (cur == 0ULL) {
                keys[idx] = k;
                vals[idx] = 1.0;
                ++used;
                return vals[idx];
            }
            idx = (idx + 1) & mask;
        }
    }

    void decay(double factor) noexcept {
        for (size_t i = 0; i < keys.size(); ++i) {
            if (keys[i] != 0ULL) vals[i] = 1.0 + factor * (vals[i] - 1.0);
        }
    }
};

struct RawPieceSpec {
    std::string id;
    int quantity = 1;
    bool is_circle = false;
    double radius = 0.0;
    std::vector<Vec2> raw_verts;
    PieceTemplate tmpl;
    double perimeter = 0.0;
    double obbox_angle = 0.0;
    double obbox_w = 0.0;
    double obbox_h = 0.0;
    double obbox_eff = 1.0;
    double difficulty = 0.0;
};

struct RotatedTemplate {
    double theta = 0.0;
    double cos_t = 1.0;
    double sin_t = 0.0;
    AABB local_aabb;
    Vec2 shift{0.0, 0.0};
    std::vector<Vec2> verts;
    std::vector<Vec2> normals;
    std::vector<AABB> part_aabbs;
};

struct PairVariant {
    int typeA = 0;
    int typeB = 0;
    int rotA = 0;
    int rotB = 0;
    Vec2 offA{0.0, 0.0};
    Vec2 offB{0.0, 0.0};
    double w = 0.0;
    double h = 0.0;
    double eff = 0.0;
};

struct PlacedItem {
    int type_idx = 0;
    int rot_idx = 0;
    double tx = 0.0;
    double ty = 0.0;
    PlacedPiece geom;
};

static inline bool pair_violates_kerf(
    const PlacedPiece& A, const PieceTemplate& tA, const Vec2* normA,
    const PlacedPiece& B, const PieceTemplate& tB, const Vec2* normB,
    double g_safe = G_SAFE
) noexcept {
    if (tA.kind == ShapeKind::Circle && tB.kind == ShapeKind::Circle) {
        auto r = circle_circle_proximity(A.world_center, tA.radius, B.world_center, tB.radius, g_safe);
        return r.intersecting || r.phi > 0.0;
    }
    if (tA.kind == ShapeKind::Circle && tB.kind == ShapeKind::Polygon) {
        AABB boxA_pad = A.aabb.padded(g_safe);
        for (uint32_t b = 0; b < tB.num_parts; ++b) {
            if (!boxA_pad.overlaps(B.part_aabbs[b])) continue;
            uint32_t begB = tB.part_offsets[b];
            uint32_t nB = tB.part_offsets[b + 1] - begB;
            auto r = circle_convex_proximity_fast(
                A.world_center, tA.radius,
                B.world_orig_verts.data(), tB.part_vidx.data() + begB, nB, g_safe
            );
            if (r.intersecting || r.phi > 0.0) return true;
        }
        return false;
    }
    if (tA.kind == ShapeKind::Polygon && tB.kind == ShapeKind::Circle) {
        AABB boxB_pad = B.aabb.padded(g_safe);
        for (uint32_t a = 0; a < tA.num_parts; ++a) {
            if (!boxB_pad.overlaps(A.part_aabbs[a])) continue;
            uint32_t begA = tA.part_offsets[a];
            uint32_t nA = tA.part_offsets[a + 1] - begA;
            auto r = circle_convex_proximity_fast(
                B.world_center, tB.radius,
                A.world_orig_verts.data(), tA.part_vidx.data() + begA, nA, g_safe
            );
            if (r.intersecting || r.phi > 0.0) return true;
        }
        return false;
    }

    uint32_t actA[256], actB[256];
    uint32_t cntA = 0, cntB = 0;
    AABB boxB_pad = B.aabb.padded(g_safe);
    for (uint32_t a = 0; a < tA.num_parts && cntA < 256; ++a) {
        if (A.part_aabbs[a].overlaps(boxB_pad)) actA[cntA++] = a;
    }
    if (cntA == 0) return false;

    AABB boxA_pad = A.aabb.padded(g_safe);
    for (uint32_t b = 0; b < tB.num_parts && cntB < 256; ++b) {
        if (B.part_aabbs[b].overlaps(boxA_pad)) actB[cntB++] = b;
    }
    if (cntB == 0) return false;

    for (uint32_t ia = 0; ia < cntA; ++ia) {
        uint32_t a = actA[ia];
        AABB pad_a = A.part_aabbs[a].padded(g_safe);
        uint32_t begA = tA.part_offsets[a];
        uint32_t nA = tA.part_offsets[a + 1] - begA;
        for (uint32_t ib = 0; ib < cntB; ++ib) {
            uint32_t b = actB[ib];
            if (!pad_a.overlaps(B.part_aabbs[b])) continue;
            uint32_t begB = tB.part_offsets[b];
            uint32_t nB = tB.part_offsets[b + 1] - begB;
            auto r = convex_convex_proximity_fast(
                A.world_orig_verts.data(), tA.part_vidx.data() + begA, normA + begA, nA,
                B.world_orig_verts.data(), tB.part_vidx.data() + begB, normB + begB, nB,
                g_safe, false
            );
            if (r.intersecting || r.phi > 0.0) return true;
        }
    }
    return false;
}

static inline void translate_placed_piece(PlacedPiece& p, const PieceTemplate& tmpl, double dx, double dy) noexcept {
    p.tx += dx;
    p.ty += dy;
    p.aabb.min_x += dx;
    p.aabb.max_x += dx;
    p.aabb.min_y += dy;
    p.aabb.max_y += dy;
    if (tmpl.kind == ShapeKind::Circle) {
        p.world_center.x += dx;
        p.world_center.y += dy;
        return;
    }
    for (auto& v : p.world_orig_verts) {
        v.x += dx;
        v.y += dy;
    }
    for (auto& pa : p.part_aabbs) {
        pa.min_x += dx;
        pa.max_x += dx;
        pa.min_y += dy;
        pa.max_y += dy;
    }
}

static inline void set_translated_from(
    PlacedPiece& dst, const PlacedPiece& src, const PieceTemplate& tmpl, double dx, double dy
) noexcept {
    dst.tx = src.tx + dx;
    dst.ty = src.ty + dy;
    dst.aabb = {src.aabb.min_x + dx, src.aabb.min_y + dy, src.aabb.max_x + dx, src.aabb.max_y + dy};
    if (tmpl.kind == ShapeKind::Circle) {
        dst.world_center = {src.world_center.x + dx, src.world_center.y + dy};
        return;
    }
    const size_t nv = src.world_orig_verts.size();
    for (size_t i = 0; i < nv; ++i) {
        dst.world_orig_verts[i] = {src.world_orig_verts[i].x + dx, src.world_orig_verts[i].y + dy};
    }
    const size_t np = src.part_aabbs.size();
    for (size_t k = 0; k < np; ++k) {
        const auto& pa = src.part_aabbs[k];
        dst.part_aabbs[k] = {pa.min_x + dx, pa.min_y + dy, pa.max_x + dx, pa.max_y + dy};
    }
}

static inline bool clamp_piece_to_strip(
    PlacedPiece& p, const PieceTemplate& tmpl, double L_curr, double W
) noexcept {
    const double pw = p.aabb.max_x - p.aabb.min_x;
    const double ph = p.aabb.max_y - p.aabb.min_y;
    if (pw > L_curr + 1e-7 || ph > W + 1e-7) return false;

    double dx = 0.0, dy = 0.0;
    const double eps = 1e-4;
    const double lo_x = (L_curr - pw > 2.0 * eps) ? eps : 0.0;
    const double hi_x = L_curr - lo_x;
    const double lo_y = (W - ph > 2.0 * eps) ? eps : 0.0;
    const double hi_y = W - lo_y;

    if (p.aabb.min_x < lo_x) dx = lo_x - p.aabb.min_x;
    else if (p.aabb.max_x > hi_x) dx = hi_x - p.aabb.max_x;

    if (p.aabb.min_y < lo_y) dy = lo_y - p.aabb.min_y;
    else if (p.aabb.max_y > hi_y) dy = hi_y - p.aabb.max_y;

    if (dx != 0.0 || dy != 0.0) translate_placed_piece(p, tmpl, dx, dy);
    return true;
}

static inline double compute_perimeter(const std::vector<Vec2>& pts) noexcept {
    const size_t n = pts.size();
    if (n < 2) return 0.0;
    double p = 0.0;
    for (size_t i = 0; i < n; ++i) p += norm(pts[(i + 1) % n] - pts[i]);
    return p;
}

static double compute_obbox_metrics(const std::vector<Vec2>& pts, double& out_w, double& out_h, double& out_area) {
    auto hull = convex_hull_indices_ccw(pts);
    const size_t m = hull.size();
    if (m < 2) {
        out_w = out_h = out_area = 1.0;
        return 0.0;
    }
    double best_area = std::numeric_limits<double>::infinity();
    double best_ang = 0.0;
    double bw = 1.0, bh = 1.0;

    for (size_t i = 0; i < m; ++i) {
        Vec2 e = pts[hull[(i + 1) % m]] - pts[hull[i]];
        double len = norm(e);
        if (len < 1e-12) continue;
        double ang = -std::atan2(e.y, e.x);
        double c = std::cos(ang), s = std::sin(ang);
        double minx = 1e30, maxx = -1e30, miny = 1e30, maxy = -1e30;
        for (uint16_t id : hull) {
            Vec2 r = rotate_vec(pts[id], c, s);
            if (r.x < minx) minx = r.x;
            if (r.x > maxx) maxx = r.x;
            if (r.y < miny) miny = r.y;
            if (r.y > maxy) maxy = r.y;
        }
        double w = maxx - minx, h = maxy - miny;
        double area = w * h;
        if (area < best_area - 1e-9) {
            best_area = area;
            best_ang = ang;
            bw = std::max(w, h);
            bh = std::min(w, h);
        }
    }
    while (best_ang < 0.0) best_ang += 0.5 * PI;
    while (best_ang >= 0.5 * PI) best_ang -= 0.5 * PI;
    if (best_ang < 1e-6 || std::abs(best_ang - 0.5 * PI) < 1e-6) best_ang = 0.0;
    out_w = bw;
    out_h = bh;
    out_area = std::max(1e-9, best_area);
    return best_ang;
}

static RotatedTemplate build_rotated_template(const PieceTemplate& tmpl, double theta) {
    RotatedTemplate rt;
    rt.theta = theta;
    rt.cos_t = std::cos(theta);
    rt.sin_t = std::sin(theta);

    if (tmpl.kind == ShapeKind::Circle) {
        rt.shift = {tmpl.radius, tmpl.radius};
        rt.local_aabb = {0.0, 0.0, 2.0 * tmpl.radius, 2.0 * tmpl.radius};
        return rt;
    }

    AABB raw_box;
    rt.verts.resize(tmpl.orig_verts.size());
    for (size_t i = 0; i < tmpl.orig_verts.size(); ++i) {
        rt.verts[i] = rotate_vec(tmpl.orig_verts[i], rt.cos_t, rt.sin_t);
        raw_box.expand_pt(rt.verts[i]);
    }
    rt.shift = {-raw_box.min_x, -raw_box.min_y};
    for (auto& v : rt.verts) v = v + rt.shift;
    rt.local_aabb = {0.0, 0.0, raw_box.max_x - raw_box.min_x, raw_box.max_y - raw_box.min_y};

    rt.normals.resize(tmpl.part_local_normals.size());
    for (size_t i = 0; i < tmpl.part_local_normals.size(); ++i) {
        rt.normals[i] = rotate_vec(tmpl.part_local_normals[i], rt.cos_t, rt.sin_t);
    }

    rt.part_aabbs.resize(tmpl.num_parts);
    for (uint32_t k = 0; k < tmpl.num_parts; ++k) {
        AABB pa;
        for (uint32_t idx = tmpl.part_offsets[k]; idx < tmpl.part_offsets[k + 1]; ++idx) {
            pa.expand_pt(rt.verts[tmpl.part_vidx[idx]]);
        }
        rt.part_aabbs[k] = pa;
    }
    return rt;
}

static inline void materialize_fast(
    PlacedPiece& dst, int type_idx, const PieceTemplate& tmpl,
    const RotatedTemplate& rt, double bx, double by
) {
    dst.type_idx = type_idx;
    dst.theta = rt.theta;
    dst.tx = bx + rt.shift.x;
    dst.ty = by + rt.shift.y;
    dst.aabb = {bx, by, bx + rt.local_aabb.max_x, by + rt.local_aabb.max_y};

    if (tmpl.kind == ShapeKind::Circle) {
        dst.world_center = {dst.tx, dst.ty};
        return;
    }
    const size_t nv = rt.verts.size();
    dst.world_orig_verts.resize(nv);
    for (size_t i = 0; i < nv; ++i) {
        dst.world_orig_verts[i] = {rt.verts[i].x + bx, rt.verts[i].y + by};
    }
    const size_t np = rt.part_aabbs.size();
    dst.part_aabbs.resize(np);
    for (uint32_t k = 0; k < np; ++k) {
        const auto& pa = rt.part_aabbs[k];
        dst.part_aabbs[k] = {pa.min_x + bx, pa.min_y + by, pa.max_x + bx, pa.max_y + by};
    }
}

class Grid2D {
public:
    void init(double L, double W, double cell_size = 150.0) {
        cell_ = cell_size;
        nx_ = std::max(1, static_cast<int>(std::ceil(L / cell_)) + 1);
        ny_ = std::max(1, static_cast<int>(std::ceil(W / cell_)) + 1);
        cells_.assign(static_cast<size_t>(nx_ * ny_), {});
    }

    void clear() {
        for (auto& c : cells_) c.clear();
    }

    void insert(int idx, const AABB& box) {
        int x0 = std::clamp(static_cast<int>(std::floor(box.min_x / cell_)), 0, nx_ - 1);
        int x1 = std::clamp(static_cast<int>(std::floor(box.max_x / cell_)), 0, nx_ - 1);
        int y0 = std::clamp(static_cast<int>(std::floor(box.min_y / cell_)), 0, ny_ - 1);
        int y1 = std::clamp(static_cast<int>(std::floor(box.max_y / cell_)), 0, ny_ - 1);
        for (int y = y0; y <= y1; ++y) {
            for (int x = x0; x <= x1; ++x) {
                cells_[static_cast<size_t>(y * nx_ + x)].push_back(idx);
            }
        }
    }

    void query_box(const AABB& box, std::vector<int>& out, std::vector<uint32_t>& stamp, uint32_t& cur_stamp) const {
        out.clear();
        ++cur_stamp;
        int x0 = std::clamp(static_cast<int>(std::floor(box.min_x / cell_)), 0, nx_ - 1);
        int x1 = std::clamp(static_cast<int>(std::floor(box.max_x / cell_)), 0, nx_ - 1);
        int y0 = std::clamp(static_cast<int>(std::floor(box.min_y / cell_)), 0, ny_ - 1);
        int y1 = std::clamp(static_cast<int>(std::floor(box.max_y / cell_)), 0, ny_ - 1);
        for (int y = y0; y <= y1; ++y) {
            for (int x = x0; x <= x1; ++x) {
                for (int id : cells_[static_cast<size_t>(y * nx_ + x)]) {
                    if (stamp[static_cast<size_t>(id)] != cur_stamp) {
                        stamp[static_cast<size_t>(id)] = cur_stamp;
                        out.push_back(id);
                    }
                }
            }
        }
    }

private:
    double cell_ = 150.0;
    int nx_ = 1, ny_ = 1;
    std::vector<std::vector<int>> cells_;
};

class OccupancyGrid {
public:
    double cell = 30.0;
    int nx = 1, ny = 1;
    std::vector<uint16_t> occ;

    void init(double L, double W, double c = 30.0) {
        cell = c;
        nx = std::max(1, static_cast<int>(std::ceil(L / cell)));
        ny = std::max(1, static_cast<int>(std::ceil(W / cell)));
        occ.assign(static_cast<size_t>(nx * ny), 0);
    }

    void clear() {
        std::fill(occ.begin(), occ.end(), 0);
    }

    void mark_box(const AABB& box) {
        double x0f = box.min_x + 2.0, x1f = box.max_x - 2.0;
        double y0f = box.min_y + 2.0, y1f = box.max_y - 2.0;
        if (x1f < x0f) x0f = x1f = 0.5 * (box.min_x + box.max_x);
        if (y1f < y0f) y0f = y1f = 0.5 * (box.min_y + box.max_y);
        int x0 = std::clamp(static_cast<int>(std::floor(x0f / cell)), 0, nx - 1);
        int x1 = std::clamp(static_cast<int>(std::floor(x1f / cell)), 0, nx - 1);
        int y0 = std::clamp(static_cast<int>(std::floor(y0f / cell)), 0, ny - 1);
        int y1 = std::clamp(static_cast<int>(std::floor(y1f / cell)), 0, ny - 1);
        for (int y = y0; y <= y1; ++y) {
            for (int x = x0; x <= x1; ++x) {
                auto& v = occ[static_cast<size_t>(y * nx + x)];
                if (v < 65000) ++v;
            }
        }
    }

    void mark_piece(const PlacedPiece& geom, bool is_circle) {
        if (is_circle || geom.part_aabbs.empty()) {
            mark_box(geom.aabb);
            return;
        }
        for (const auto& pa : geom.part_aabbs) mark_box(pa);
    }

    inline uint16_t at_pt(double x, double y) const noexcept {
        int gx = std::clamp(static_cast<int>(std::floor(x / cell)), 0, nx - 1);
        int gy = std::clamp(static_cast<int>(std::floor(y / cell)), 0, ny - 1);
        return occ[static_cast<size_t>(gy * nx + gx)];
    }
};

struct SeederModel {
    double L = 6000.0;
    double W = 1500.0;
    double max_type_area = 1.0;
    std::vector<RawPieceSpec> specs;
    std::vector<std::vector<RotatedTemplate>> rot_bank;
    std::vector<std::vector<PairVariant>> pair_bank;
    std::vector<std::vector<PairVariant>> cross_pairs; // Disjoint cross-type interlocking pairs (tA != tB)

    PairVariant find_best_pair_for_rots(int tA, int rA, int tB, int rB, int x_steps, int y_steps) const {
        const auto& rtA = rot_bank[tA][rA];
        const auto& rtB = rot_bank[tB][rB];
        double wA = rtA.local_aabb.max_x, hA = rtA.local_aabb.max_y;
        double wB = rtB.local_aabb.max_x, hB = rtB.local_aabb.max_y;
        PlacedPiece pA, pB;
        materialize_fast(pA, tA, specs[tA].tmpl, rtA, 0.0, 0.0);

        auto ok_offset = [&](double dx, double dy) -> bool {
            materialize_fast(pB, tB, specs[tB].tmpl, rtB, dx, dy);
            if (!pA.aabb.padded(G_SAFE).overlaps(pB.aabb)) return true;
            return !pair_violates_kerf(
                pA, specs[tA].tmpl, rtA.normals.data(),
                pB, specs[tB].tmpl, rtB.normals.data(), G_SAFE
            );
        };

        PairVariant best;
        best.typeA = tA;
        best.typeB = tB;
        best.eff = 0.0;
        const double area_sum = specs[tA].tmpl.area + specs[tB].tmpl.area;
        auto eval_cand = [&](double dx, double dy) {
            double minx = std::min(0.0, dx), maxx = std::max(wA, dx + wB);
            double miny = std::min(0.0, dy), maxy = std::max(hA, dy + hB);
            double cw = maxx - minx, ch = maxy - miny;
            if (cw > L + 1e-6 || ch > W + 1e-6) return;
            double eff = area_sum / std::max(1.0, cw * ch);
            if (eff > best.eff) {
                best.rotA = rA;
                best.rotB = rB;
                best.offA = {-minx, -miny};
                best.offB = {dx - minx, dy - miny};
                best.w = cw;
                best.h = ch;
                best.eff = eff;
            }
        };

        for (int k = -x_steps; k <= x_steps; ++k) {
            double dy = (k / static_cast<double>(x_steps)) * std::max(hA, hB) * 0.92;
            double hi = wA + G_SAFE + 1.0;
            double lo = -wB * 0.88;
            double step = std::max(3.0, wA * 0.09);
            double cur = hi, ok_x = hi, fail_x = lo - 1.0;
            while (cur > lo) {
                double nxt = std::max(lo, cur - step);
                if (ok_offset(nxt, dy)) {
                    ok_x = nxt;
                    cur = nxt;
                } else {
                    fail_x = nxt;
                    break;
                }
            }
            if (fail_x >= lo) {
                double a = fail_x, b = ok_x;
                for (int it = 0; it < 10; ++it) {
                    double mid = 0.5 * (a + b);
                    if (ok_offset(mid, dy)) b = mid;
                    else a = mid;
                }
                ok_x = b;
            }
            eval_cand(ok_x, dy);
        }

        for (int k = -y_steps; k <= y_steps; ++k) {
            double dx = (k / static_cast<double>(y_steps)) * std::max(wA, wB) * 0.92;
            double hi = hA + G_SAFE + 1.0;
            double lo = -hB * 0.88;
            double step = std::max(3.0, hA * 0.09);
            double cur = hi, ok_y = hi, fail_y = lo - 1.0;
            while (cur > lo) {
                double nxt = std::max(lo, cur - step);
                if (ok_offset(dx, nxt)) {
                    ok_y = nxt;
                    cur = nxt;
                } else {
                    fail_y = nxt;
                    break;
                }
            }
            if (fail_y >= lo) {
                double a = fail_y, b = ok_y;
                for (int it = 0; it < 10; ++it) {
                    double mid = 0.5 * (a + b);
                    if (ok_offset(dx, mid)) b = mid;
                    else a = mid;
                }
                ok_y = b;
            }
            eval_cand(dx, ok_y);
        }
        return best;
    }

    void precompute_pairs() {
        pair_bank.assign(specs.size(), {});
        cross_pairs.clear();

        // 1. Same-type pairs: both 180-deg interlocking AND 0-deg spoon-nesting for curved pieces.
        for (size_t t = 0; t < specs.size(); ++t) {
            if (specs[t].is_circle) continue;
            int nr = static_cast<int>(rot_bank[t].size());
            if (nr < 4) continue;
            int pairs_to_try[4][2] = {{0, 2}, {1, 3}, {0, 0}, {1, 1}};
            PairVariant best_hor, best_ver;
            for (int pi = 0; pi < 4; ++pi) {
                auto cand = find_best_pair_for_rots(static_cast<int>(t), pairs_to_try[pi][0],
                                                    static_cast<int>(t), pairs_to_try[pi][1], 8, 6);
                if (cand.eff <= specs[t].obbox_eff + 0.015) continue;
                if (cand.w >= cand.h) {
                    if (cand.eff > best_hor.eff) best_hor = cand;
                } else {
                    if (cand.eff > best_ver.eff) best_ver = cand;
                }
            }
            if (best_hor.eff > 0.0) pair_bank[t].push_back(best_hor);
            if (best_ver.eff > 0.0) pair_bank[t].push_back(best_ver);
        }

        // 2. Cross-type interlocking pairs among top-6 largest non-circle types (e.g., front + back trouser panels).
        std::vector<int> big_types;
        for (size_t t = 0; t < specs.size(); ++t) {
            if (!specs[t].is_circle && rot_bank[t].size() >= 4 && specs[t].tmpl.num_parts <= 40) {
                big_types.push_back(static_cast<int>(t));
            }
        }
        std::sort(big_types.begin(), big_types.end(), [&](int a, int b) {
            return specs[a].tmpl.area > specs[b].tmpl.area;
        });
        if (big_types.size() > 6) big_types.resize(6);

        struct XCand {
            double gain = 0.0;
            int tA = 0, tB = 0;
            std::vector<PairVariant> vars;
        };
        std::vector<XCand> xcands;
        for (size_t ia = 0; ia < big_types.size(); ++ia) {
            for (size_t ib = ia + 1; ib < big_types.size(); ++ib) {
                int tA = big_types[ia], tB = big_types[ib];
                double aA = specs[tA].tmpl.area, aB = specs[tB].tmpl.area;
                if (std::min(aA, aB) < 0.40 * std::max(aA, aB)) continue;
                double base_eff = (aA + aB) / (aA / std::max(0.05, specs[tA].obbox_eff) +
                                               aB / std::max(0.05, specs[tB].obbox_eff));
                int rpairs[6][2] = {{0, 0}, {0, 2}, {1, 1}, {1, 3}, {0, 1}, {1, 0}};
                PairVariant best_hor, best_ver;
                for (int pi = 0; pi < 6; ++pi) {
                    auto cand = find_best_pair_for_rots(tA, rpairs[pi][0], tB, rpairs[pi][1], 5, 5);
                    if (cand.eff <= base_eff + 0.03) continue;
                    if (cand.w >= cand.h) {
                        if (cand.eff > best_hor.eff) best_hor = cand;
                    } else {
                        if (cand.eff > best_ver.eff) best_ver = cand;
                    }
                }
                std::vector<PairVariant> vs;
                if (best_hor.eff > 0.0) vs.push_back(best_hor);
                if (best_ver.eff > 0.0) vs.push_back(best_ver);
                if (!vs.empty()) {
                    double best_e = std::max(best_hor.eff, best_ver.eff);
                    xcands.push_back({best_e - base_eff, tA, tB, std::move(vs)});
                }
            }
        }
        std::sort(xcands.begin(), xcands.end(), [&](const XCand& a, const XCand& b) {
            double wa = a.gain * (specs[a.tA].tmpl.area + specs[a.tB].tmpl.area);
            double wb = b.gain * (specs[b.tA].tmpl.area + specs[b.tB].tmpl.area);
            return wa > wb;
        });
        std::vector<uint8_t> used(specs.size(), 0);
        for (auto& xc : xcands) {
            if (used[xc.tA] || used[xc.tB]) continue;
            used[xc.tA] = used[xc.tB] = 1;
            cross_pairs.push_back(std::move(xc.vars));
        }
    }
};

struct SeederWorkspace {
    const SeederModel& model;
    double cur_L = 6000.0;
    std::vector<PlacedItem> placed;
    Grid2D grid;
    OccupancyGrid occ_grid;
    int sky_bins = 1;
    std::vector<double> skyline;
    std::vector<int> q_buf;
    std::vector<uint32_t> q_stamp;
    uint32_t cur_stamp = 1;
    PlacedPiece scratch;

    explicit SeederWorkspace(const SeederModel& m, double max_L_virt) : model(m) {
        grid.init(max_L_virt, model.W, 150.0);
        occ_grid.init(max_L_virt, model.W, 30.0);
        sky_bins = std::max(1, static_cast<int>(std::ceil(model.W / SKY_RES)));
        skyline.assign(static_cast<size_t>(sky_bins), 0.0);
        q_stamp.assign(4096, 0);
    }

    void reset_board(double strip_L) {
        cur_L = strip_L;
        placed.clear();
        grid.clear();
        occ_grid.clear();
        std::fill(skyline.begin(), skyline.end(), 0.0);
    }

    inline double query_sky_x(double by, double h) const noexcept {
        int b0 = std::clamp(static_cast<int>(std::floor((by - G_SAFE) / SKY_RES)), 0, sky_bins - 1);
        int b1 = std::clamp(static_cast<int>(std::floor((by + h + G_SAFE) / SKY_RES)), 0, sky_bins - 1);
        double sx = 0.0;
        for (int b = b0; b <= b1; ++b) {
            if (skyline[static_cast<size_t>(b)] > sx) sx = skyline[static_cast<size_t>(b)];
        }
        return sx;
    }

    // Tight interior skyline estimate for candidate ranking without boundary-bin bleed.
    inline double query_sky_x_est(double by, double h) const noexcept {
        double pad = (h > 4.0) ? 1.0 : 0.0;
        int b0 = std::clamp(static_cast<int>(std::floor((by + pad) / SKY_RES)), 0, sky_bins - 1);
        int b1 = std::clamp(static_cast<int>(std::floor((by + h - pad) / SKY_RES)), 0, sky_bins - 1);
        if (b1 < b0) b1 = b0;
        double sx = 0.0;
        for (int b = b0; b <= b1; ++b) {
            if (skyline[static_cast<size_t>(b)] > sx) sx = skyline[static_cast<size_t>(b)];
        }
        return sx;
    }

    void commit_piece(int type_idx, int rot_idx, double bx, double by) {
        PlacedItem item;
        item.type_idx = type_idx;
        item.rot_idx = rot_idx;
        item.tx = bx;
        item.ty = by;
        materialize_fast(item.geom, type_idx, model.specs[type_idx].tmpl, model.rot_bank[type_idx][rot_idx], bx, by);
        int new_id = static_cast<int>(placed.size());
        const AABB& box = item.geom.aabb;
        int b0 = std::clamp(static_cast<int>(std::floor(box.min_y / SKY_RES)), 0, sky_bins - 1);
        int b1 = std::clamp(static_cast<int>(std::floor(box.max_y / SKY_RES)), 0, sky_bins - 1);
        for (int b = b0; b <= b1; ++b) {
            if (box.max_x > skyline[static_cast<size_t>(b)]) skyline[static_cast<size_t>(b)] = box.max_x;
        }
        occ_grid.mark_piece(item.geom, model.specs[type_idx].is_circle);
        placed.push_back(std::move(item));
        grid.insert(new_id, placed.back().geom.aabb);
    }

    bool is_feasible_at(int type_idx, int rot_idx, double bx, double by) {
        const auto& rt = model.rot_bank[type_idx][rot_idx];
        if (bx < -1e-7 || by < -1e-7 ||
            bx + rt.local_aabb.max_x > cur_L + 1e-7 ||
            by + rt.local_aabb.max_y > model.W + 1e-7) {
            return false;
        }
        AABB cand_box{bx, by, bx + rt.local_aabb.max_x, by + rt.local_aabb.max_y};
        AABB qbox = cand_box.padded(G_SAFE);
        if (q_stamp.size() < placed.size() + 16) q_stamp.resize(placed.size() + 1024, 0);
        grid.query_box(qbox, q_buf, q_stamp, cur_stamp);
        if (q_buf.empty()) return true;

        bool any_aabb_hit = false;
        for (int j : q_buf) {
            if (qbox.overlaps(placed[static_cast<size_t>(j)].geom.aabb)) {
                any_aabb_hit = true;
                break;
            }
        }
        if (!any_aabb_hit) return true;

        const auto& tmpl = model.specs[type_idx].tmpl;
        materialize_fast(scratch, type_idx, tmpl, rt, bx, by);
        const Vec2* normA = rt.normals.data();

        for (int j : q_buf) {
            const auto& other = placed[static_cast<size_t>(j)];
            if (!qbox.overlaps(other.geom.aabb)) continue;
            const Vec2* normB = model.rot_bank[other.type_idx][other.rot_idx].normals.data();
            if (pair_violates_kerf(scratch, tmpl, normA, other.geom, model.specs[other.type_idx].tmpl, normB, G_SAFE)) {
                return false;
            }
        }
        return true;
    }

    inline bool is_pair_feasible_at(const PairVariant& pv, double px, double py) {
        return is_feasible_at(pv.typeA, pv.rotA, px + pv.offA.x, py + pv.offA.y) &&
               is_feasible_at(pv.typeB, pv.rotB, px + pv.offB.x, py + pv.offB.y);
    }

    double slide_left_single(int type_idx, int r, double x_ok, double by, double w, int bsearch_iters) {
        double step = std::max(8.0, w * 0.16);
        double cur = x_ok;
        double x_fail = -1.0;
        while (cur > 0.0) {
            double nxt = std::max(0.0, cur - step);
            if (is_feasible_at(type_idx, r, nxt, by)) {
                x_ok = nxt;
                cur = nxt;
                if (nxt == 0.0) return 0.0;
            } else {
                x_fail = nxt;
                break;
            }
        }
        if (x_fail >= 0.0) {
            double lo = x_fail, hi = x_ok;
            for (int it = 0; it < bsearch_iters; ++it) {
                double mid = 0.5 * (lo + hi);
                if (is_feasible_at(type_idx, r, mid, by)) hi = mid;
                else lo = mid;
            }
            return hi;
        }
        return x_ok;
    }

    double slide_down_single(int type_idx, int r, double bx, double y_ok, double h, int bsearch_iters) {
        double step = std::max(6.0, h * 0.16);
        double cur = y_ok;
        double y_fail = -1.0;
        while (cur > 0.0) {
            double nxt = std::max(0.0, cur - step);
            if (is_feasible_at(type_idx, r, bx, nxt)) {
                y_ok = nxt;
                cur = nxt;
                if (nxt == 0.0) return 0.0;
            } else {
                y_fail = nxt;
                break;
            }
        }
        if (y_fail >= 0.0) {
            double lo = y_fail, hi = y_ok;
            for (int it = 0; it < bsearch_iters; ++it) {
                double mid = 0.5 * (lo + hi);
                if (is_feasible_at(type_idx, r, bx, mid)) hi = mid;
                else lo = mid;
            }
            return hi;
        }
        return y_ok;
    }

    double slide_up_single(int type_idx, int r, double bx, double y_ok, double h, int bsearch_iters) {
        double max_y = std::max(0.0, model.W - h);
        double step = std::max(6.0, h * 0.16);
        double cur = y_ok;
        double y_fail = max_y + 1.0;
        while (cur < max_y) {
            double nxt = std::min(max_y, cur + step);
            if (is_feasible_at(type_idx, r, bx, nxt)) {
                y_ok = nxt;
                cur = nxt;
                if (nxt >= max_y - 1e-9) return max_y;
            } else {
                y_fail = nxt;
                break;
            }
        }
        if (y_fail <= max_y) {
            double lo = y_ok, hi = y_fail;
            for (int it = 0; it < bsearch_iters; ++it) {
                double mid = 0.5 * (lo + hi);
                if (is_feasible_at(type_idx, r, bx, mid)) lo = mid;
                else hi = mid;
            }
            return lo;
        }
        return y_ok;
    }

    double slide_left_pair(const PairVariant& pv, double x_ok, double by, int bsearch_iters) {
        double step = std::max(10.0, pv.w * 0.16);
        double cur = x_ok;
        double x_fail = -1.0;
        while (cur > 0.0) {
            double nxt = std::max(0.0, cur - step);
            if (is_pair_feasible_at(pv, nxt, by)) {
                x_ok = nxt;
                cur = nxt;
                if (nxt == 0.0) return 0.0;
            } else {
                x_fail = nxt;
                break;
            }
        }
        if (x_fail >= 0.0) {
            double lo = x_fail, hi = x_ok;
            for (int it = 0; it < bsearch_iters; ++it) {
                double mid = 0.5 * (lo + hi);
                if (is_pair_feasible_at(pv, mid, by)) hi = mid;
                else lo = mid;
            }
            return hi;
        }
        return x_ok;
    }

    double slide_down_pair(const PairVariant& pv, double bx, double y_ok, int bsearch_iters) {
        double step = std::max(8.0, pv.h * 0.16);
        double cur = y_ok;
        double y_fail = -1.0;
        while (cur > 0.0) {
            double nxt = std::max(0.0, cur - step);
            if (is_pair_feasible_at(pv, bx, nxt)) {
                y_ok = nxt;
                cur = nxt;
                if (nxt == 0.0) return 0.0;
            } else {
                y_fail = nxt;
                break;
            }
        }
        if (y_fail >= 0.0) {
            double lo = y_fail, hi = y_ok;
            for (int it = 0; it < bsearch_iters; ++it) {
                double mid = 0.5 * (lo + hi);
                if (is_pair_feasible_at(pv, bx, mid)) hi = mid;
                else lo = mid;
            }
            return hi;
        }
        return y_ok;
    }

    bool rot_allowed(int type_idx, int r, int orient_mode) const noexcept {
        if (orient_mode == 0 || model.specs[type_idx].is_circle) return true;
        if (model.specs[type_idx].tmpl.area <= 0.22 * model.max_type_area) return true;
        const auto& bank = model.rot_bank[type_idx];
        if (bank.size() < 4 || r >= 4) return (orient_mode == 0);
        const auto& rt = bank[static_cast<size_t>(r)];
        double w = rt.local_aabb.max_x;
        double h = rt.local_aabb.max_y;
        if (std::abs(w - h) <= 0.12 * std::max(w, h)) return true;
        if (orient_mode == 1) {
            return w >= h; // Horizontal-aligned along strip length X
        }
        // orient_mode == 2: choose orientation maximizing W=1500 vertical quantization fill
        double h_hor = std::min(w, h), h_ver = std::max(w, h);
        double fill_hor = std::floor(model.W / (h_hor + G_SAFE)) * h_hor;
        double fill_ver = std::floor(model.W / (h_ver + G_SAFE)) * h_ver;
        bool want_hor = (fill_hor >= fill_ver - 1e-6);
        return want_hor ? (w >= h) : (h >= w);
    }

    bool try_void_fill(
        int type_idx, int max_rots, bool min_right_edge, int bsearch_iters, int max_probes,
        double& best_score, double& best_x, double& best_y, int& best_rot
    ) {
        if (placed.empty()) return false;
        const int n_rots = std::min(max_rots, static_cast<int>(model.rot_bank[type_idx].size()));
        const double cell = occ_grid.cell;

        double x_scan_max = cur_L;
        if (best_score < std::numeric_limits<double>::infinity()) {
            x_scan_max = std::min(cur_L, best_score - 15.0);
        }
        int gx_lim = std::min(occ_grid.nx - 1, static_cast<int>(std::floor(x_scan_max / cell)));
        if (gx_lim < 0) return false;

        int probes = 0;
        for (int gx = 0; gx <= gx_lim && probes < max_probes; ++gx) {
            double bx_cell = gx * cell;
            if (best_score < std::numeric_limits<double>::infinity() && bx_cell > best_score - 5.0) break;

            for (int gy = 0; gy < occ_grid.ny && probes < max_probes; ++gy) {
                if (occ_grid.occ[static_cast<size_t>(gy * occ_grid.nx + gx)] != 0) continue;
                double by_cell = gy * cell;

                for (int r = 0; r < n_rots && probes < max_probes; ++r) {
                    const auto& rt = model.rot_bank[type_idx][r];
                    double w = rt.local_aabb.max_x;
                    double h = rt.local_aabb.max_y;
                    double bx = std::min(bx_cell, cur_L - w);
                    double by = std::min(by_cell, model.W - h);
                    if (bx < 0.0 || by < 0.0) continue;

                    double cur_lim = min_right_edge ? (bx + w) : bx;
                    if (cur_lim >= best_score - 1.0) continue;

                    if (occ_grid.at_pt(bx + 0.5 * w, by + 0.5 * h) != 0) continue;
                    if (w > cell && occ_grid.at_pt(bx + 0.8 * w, by + 0.5 * h) != 0) continue;
                    if (h > cell && occ_grid.at_pt(bx + 0.5 * w, by + 0.8 * h) != 0) continue;

                    ++probes;
                    if (is_feasible_at(type_idx, r, bx, by)) {
                        double fx = slide_left_single(type_idx, r, bx, by, w, bsearch_iters);
                        double fy = slide_down_single(type_idx, r, fx, by, h, 4);
                        fx = slide_left_single(type_idx, r, fx, fy, w, 4);
                        double sc = min_right_edge ? (fx + w) : fx;
                        if (sc < best_score - 0.05) {
                            best_score = sc;
                            best_x = fx;
                            best_y = fy;
                            best_rot = r;
                            return true;
                        }
                    }
                }
            }
        }
        return false;
    }

    bool place_single_piece(
        int type_idx, int max_rots, bool use_void_fill, bool min_right_edge,
        int N_total, bool prefer_right_y, bool use_ldl, int orient_mode,
        std::chrono::steady_clock::time_point deadline, bool& timed_out
    ) {
        const bool is_circ = model.specs[type_idx].is_circle;
        const bool low_n_mode = (placed.size() <= 40);
        const int n_grid = is_circ ? 32 : (low_n_mode ? 20 : (N_total <= 300 ? 18 : 14));
        const int bsearch_iters = (N_total <= 300) ? 7 : 6;
        const double y_dedup = low_n_mode ? 0.5 : (is_circ ? 2.0 : (N_total <= 300 ? 4.0 : 7.0));

        double best_score = std::numeric_limits<double>::infinity();
        double best_x = std::numeric_limits<double>::infinity();
        double best_y = std::numeric_limits<double>::infinity();
        int best_rot = -1;

        if (use_void_fill && model.specs[type_idx].tmpl.num_parts <= 36 &&
            (low_n_mode || model.specs[type_idx].tmpl.area <= 0.55 * model.max_type_area)) {
            int max_p = (N_total > 900) ? 32 : 48;
            if (try_void_fill(type_idx, max_rots, min_right_edge, bsearch_iters, max_p, best_score, best_x, best_y, best_rot)) {
                commit_piece(type_idx, best_rot, best_x, best_y);
                return true;
            }
        }

        struct CandRY {
            double est;
            double sky;
            int r;
            double by;
        };
        std::vector<CandRY> cands;
        cands.reserve(256);

        const int n_rots = std::min(max_rots, static_cast<int>(model.rot_bank[type_idx].size()));
        for (int r = 0; r < n_rots; ++r) {
            if (!rot_allowed(type_idx, r, orient_mode)) continue;
            const auto& rt = model.rot_bank[type_idx][r];
            double w = rt.local_aabb.max_x;
            double h = rt.local_aabb.max_y;
            if (w > cur_L + 1e-6 || h > model.W + 1e-6) continue;
            double max_y = std::max(0.0, model.W - h);

            std::vector<double> ys;
            ys.reserve(80);
            ys.push_back(0.0);
            ys.push_back(max_y);
            if (max_y > 1e-4) {
                double step = max_y / static_cast<double>(n_grid);
                for (int k = 1; k < n_grid; ++k) ys.push_back(k * step);
            }
            if (!placed.empty()) {
                size_t start_i = (placed.size() > 28) ? (placed.size() - 28) : 0;
                for (size_t i = start_i; i < placed.size(); ++i) {
                    double y1 = placed[i].geom.aabb.max_y + G_SAFE + 1e-4;
                    double y2 = placed[i].geom.aabb.min_y - h - G_SAFE - 1e-4;
                    if (y1 >= 0.0 && y1 <= max_y) ys.push_back(y1);
                    if (y2 >= 0.0 && y2 <= max_y) ys.push_back(y2);
                }
            }

            std::sort(ys.begin(), ys.end());
            double last_y = -1e9;
            for (double by : ys) {
                if (by - last_y < y_dedup) continue;
                last_y = by;
                double sx = query_sky_x(by, h);
                double sx_est = query_sky_x_est(by, h);
                double est = min_right_edge ? (sx_est + w) : sx_est;
                cands.push_back({est, sx, r, by});
            }
        }

        std::sort(cands.begin(), cands.end(), [&](const CandRY& a, const CandRY& b) {
            if (std::abs(a.est - b.est) > 1.0) return a.est < b.est;
            return prefer_right_y ? (a.by > b.by) : (a.by < b.by);
        });

        int frontier_after_found = 0;
        int check_cnt = 0;

        for (const auto& c : cands) {
            if ((++check_cnt & 15) == 0 && std::chrono::steady_clock::now() >= deadline) {
                timed_out = true;
                return false;
            }
            const auto& rt = model.rot_bank[type_idx][c.r];
            double w = rt.local_aabb.max_x;
            double max_x_fit = std::max(0.0, cur_L - w);

            if (best_rot < 0) {
                double x_start = std::min(max_x_fit, c.sky + G_SAFE + 1e-4);
                if (is_feasible_at(type_idx, c.r, x_start, c.by)) {
                    double fx = slide_left_single(type_idx, c.r, x_start, c.by, w, bsearch_iters);
                    best_x = fx;
                    best_y = c.by;
                    best_rot = c.r;
                    best_score = min_right_edge ? (fx + w) : fx;
                }
            } else {
                if (frontier_after_found >= 44 && c.est > best_score + w) break;
                double max_x_for_better = min_right_edge ? (best_score - w - 0.5) : (best_score - 0.5);
                double x_probe = std::min(std::min(max_x_fit, c.sky + G_SAFE + 1e-4), max_x_for_better);
                if (x_probe >= 0.0 && is_feasible_at(type_idx, c.r, x_probe, c.by)) {
                    double fx = slide_left_single(type_idx, c.r, x_probe, c.by, w, bsearch_iters);
                    double sc = min_right_edge ? (fx + w) : fx;
                    bool tie_y = prefer_right_y ? (c.by > best_y) : (c.by < best_y);
                    if (sc < best_score - 0.05 || (std::abs(sc - best_score) <= 0.05 && tie_y)) {
                        best_score = sc;
                        best_x = fx;
                        best_y = c.by;
                        best_rot = c.r;
                    }
                }
                ++frontier_after_found;
            }
        }

        if (best_rot < 0) return false;

        if (use_ldl && model.specs[type_idx].tmpl.num_parts <= 40) {
            const auto& rt_win = model.rot_bank[type_idx][best_rot];
            double w = rt_win.local_aabb.max_x;
            double h = rt_win.local_aabb.max_y;
            double fy = prefer_right_y
                ? slide_up_single(type_idx, best_rot, best_x, best_y, h, 4)
                : slide_down_single(type_idx, best_rot, best_x, best_y, h, 4);
            if (std::abs(fy - best_y) > 0.05) {
                best_y = fy;
                best_x = slide_left_single(type_idx, best_rot, best_x, best_y, w, 4);
            }
        }

        commit_piece(type_idx, best_rot, best_x, best_y);
        return true;
    }

    bool place_pair_list(
        const std::vector<PairVariant>& pvs, bool min_right_edge, int N_total, bool use_ldl, int orient_mode,
        std::chrono::steady_clock::time_point deadline, bool& timed_out
    ) {
        if (pvs.empty()) return false;
        const int n_grid = (N_total <= 300) ? 18 : 14;
        const int bsearch_iters = (N_total <= 300) ? 7 : 6;

        struct CandPY {
            double est;
            double sky;
            int pi;
            double by;
        };
        std::vector<CandPY> cands;
        cands.reserve(160);

        for (int pi = 0; pi < static_cast<int>(pvs.size()); ++pi) {
            const auto& pv = pvs[static_cast<size_t>(pi)];
            if (pvs.size() > 1 && orient_mode != 0) {
                if (orient_mode == 1 && pv.w < pv.h) continue;
                if (orient_mode == 2) {
                    double h_hor = std::min(pv.w, pv.h), h_ver = std::max(pv.w, pv.h);
                    double fill_hor = std::floor(model.W / (h_hor + G_SAFE)) * h_hor;
                    double fill_ver = std::floor(model.W / (h_ver + G_SAFE)) * h_ver;
                    bool want_hor = (fill_hor >= fill_ver - 1e-6);
                    if (want_hor ? (pv.w < pv.h) : (pv.h < pv.w)) continue;
                }
            }
            if (pv.w > cur_L + 1e-6 || pv.h > model.W + 1e-6) continue;
            double max_y = std::max(0.0, model.W - pv.h);

            std::vector<double> ys;
            ys.push_back(0.0);
            ys.push_back(max_y);
            if (max_y > 1e-4) {
                double step = max_y / static_cast<double>(n_grid);
                for (int k = 1; k < n_grid; ++k) ys.push_back(k * step);
            }
            size_t start_i = (placed.size() > 24) ? (placed.size() - 24) : 0;
            for (size_t i = start_i; i < placed.size(); ++i) {
                double y1 = placed[i].geom.aabb.max_y + G_SAFE + 1e-4;
                double y2 = placed[i].geom.aabb.min_y - pv.h - G_SAFE - 1e-4;
                if (y1 >= 0.0 && y1 <= max_y) ys.push_back(y1);
                if (y2 >= 0.0 && y2 <= max_y) ys.push_back(y2);
            }
            std::sort(ys.begin(), ys.end());
            double last_y = -1e9;
            for (double by : ys) {
                if (by - last_y < 4.0) continue;
                last_y = by;
                double sx = query_sky_x(by, pv.h);
                double sx_est = query_sky_x_est(by, pv.h);
                cands.push_back({min_right_edge ? (sx_est + pv.w) : sx_est, sx, pi, by});
            }
        }

        std::sort(cands.begin(), cands.end(), [](const CandPY& a, const CandPY& b) {
            if (std::abs(a.est - b.est) > 1.0) return a.est < b.est;
            return a.by < b.by;
        });

        double best_score = std::numeric_limits<double>::infinity();
        double best_x = std::numeric_limits<double>::infinity();
        double best_y = std::numeric_limits<double>::infinity();
        int best_pi = -1;
        int after_found = 0;
        int check_cnt = 0;

        for (const auto& c : cands) {
            if ((++check_cnt & 15) == 0 && std::chrono::steady_clock::now() >= deadline) {
                timed_out = true;
                return false;
            }
            const auto& pv = pvs[static_cast<size_t>(c.pi)];
            double max_x_fit = std::max(0.0, cur_L - pv.w);
            if (best_pi < 0) {
                double x_start = std::min(max_x_fit, c.sky + G_SAFE + 1e-4);
                if (is_pair_feasible_at(pv, x_start, c.by)) {
                    double fx = slide_left_pair(pv, x_start, c.by, bsearch_iters);
                    best_x = fx;
                    best_y = c.by;
                    best_pi = c.pi;
                    best_score = min_right_edge ? (fx + pv.w) : fx;
                }
            } else {
                if (after_found >= 32 && c.est > best_score + pv.w) break;
                double max_x_for_better = min_right_edge ? (best_score - pv.w - 0.5) : (best_score - 0.5);
                double x_probe = std::min(std::min(max_x_fit, c.sky + G_SAFE + 1e-4), max_x_for_better);
                if (x_probe >= 0.0 && is_pair_feasible_at(pv, x_probe, c.by)) {
                    double fx = slide_left_pair(pv, x_probe, c.by, bsearch_iters);
                    double sc = min_right_edge ? (fx + pv.w) : fx;
                    if (sc < best_score - 0.05 || (std::abs(sc - best_score) <= 0.05 && c.by < best_y)) {
                        best_score = sc;
                        best_x = fx;
                        best_y = c.by;
                        best_pi = c.pi;
                    }
                }
                ++after_found;
            }
        }

        if (best_pi < 0) return false;
        const auto& pv = pvs[static_cast<size_t>(best_pi)];
        if (use_ldl || (model.specs[pv.typeA].tmpl.num_parts <= 40 && model.specs[pv.typeB].tmpl.num_parts <= 40)) {
            double fy = slide_down_pair(pv, best_x, best_y, 5);
            if (std::abs(fy - best_y) > 0.05) {
                best_y = fy;
                best_x = slide_left_pair(pv, best_x, best_y, 5);
            }
        }
        commit_piece(pv.typeA, pv.rotA, best_x + pv.offA.x, best_y + pv.offA.y);
        commit_piece(pv.typeB, pv.rotB, best_x + pv.offB.x, best_y + pv.offB.y);
        return true;
    }

    bool try_pack_n(
        int n_sets,
        double strip_L,
        const std::vector<int>& type_order,
        int max_rots,
        int pair_mode,
        bool use_void_fill,
        bool min_right_edge,
        bool prefer_right_y,
        bool use_ldl,
        int batch_sets,
        int orient_mode,
        std::chrono::steady_clock::time_point deadline,
        bool& timed_out
    ) {
        reset_board(strip_L);
        int N_total = 0;
        for (const auto& sp : model.specs) N_total += sp.quantity * n_sets;

        int step_sets = (batch_sets <= 0) ? n_sets : std::min(n_sets, batch_sets);
        int rem_sets = n_sets;
        std::vector<int> rem_cnt(model.specs.size(), 0);

        while (rem_sets > 0) {
            int cur_batch = std::min(rem_sets, step_sets);
            for (size_t t = 0; t < model.specs.size(); ++t) {
                rem_cnt[t] = model.specs[t].quantity * cur_batch;
            }
            if (pair_mode >= 2 && !model.cross_pairs.empty()) {
                for (const auto& xvars : model.cross_pairs) {
                    int tA = xvars.front().typeA, tB = xvars.front().typeB;
                    while (rem_cnt[tA] >= 1 && rem_cnt[tB] >= 1) {
                        if (std::chrono::steady_clock::now() >= deadline) { timed_out = true; return false; }
                        if (place_pair_list(xvars, min_right_edge, N_total, use_ldl, orient_mode, deadline, timed_out)) {
                            --rem_cnt[tA];
                            --rem_cnt[tB];
                        } else {
                            if (timed_out) return false;
                            break;
                        }
                    }
                }
            }
            for (int ti : type_order) {
                int& rem = rem_cnt[static_cast<size_t>(ti)];
                if (pair_mode >= 1 && !model.pair_bank[ti].empty()) {
                    while (rem >= 2) {
                        if (std::chrono::steady_clock::now() >= deadline) { timed_out = true; return false; }
                        if (place_pair_list(model.pair_bank[ti], min_right_edge, N_total, use_ldl, orient_mode, deadline, timed_out)) {
                            rem -= 2;
                        } else {
                            if (timed_out) return false;
                            break;
                        }
                    }
                }
                while (rem > 0) {
                    if (std::chrono::steady_clock::now() >= deadline) { timed_out = true; return false; }
                    if (!place_single_piece(ti, max_rots, use_void_fill, min_right_edge, N_total, prefer_right_y, use_ldl, orient_mode, deadline, timed_out)) {
                        return false;
                    }
                    --rem;
                }
            }
            rem_sets -= cur_batch;
        }
        return true;
    }

    double current_L_used() const noexcept {
        double mx = 0.0;
        for (const auto& it : placed) {
            if (it.geom.aabb.max_x > mx) mx = it.geom.aabb.max_x;
        }
        return mx;
    }

    std::vector<PlacedPiece> export_placed_pieces() const {
        std::vector<PlacedPiece> out;
        out.reserve(placed.size());
        for (const auto& it : placed) {
            PlacedPiece p;
            p.type_idx = it.type_idx;
            p.theta = it.geom.theta;
            p.tx = it.geom.tx;
            p.ty = it.geom.ty;
            update_placed_piece(p, model.specs[it.type_idx].tmpl);
            out.push_back(std::move(p));
        }
        return out;
    }
};

static double layout_L_used(const std::vector<PlacedPiece>& pieces) noexcept {
    double mx = 0.0;
    for (const auto& p : pieces) {
        if (p.aabb.max_x > mx) mx = p.aabb.max_x;
    }
    return mx;
}

static bool verify_layout_exact(
    std::vector<PlacedPiece>& pieces,
    const std::vector<RawPieceSpec>& specs,
    double L, double W,
    double g_check = G_SAFE,
    int expected_sets = -1
) {
    const int N = static_cast<int>(pieces.size());
    if (expected_sets >= 0) {
        std::vector<int> counts(specs.size(), 0);
        for (const auto& p : pieces) {
            if (p.type_idx < 0 || static_cast<size_t>(p.type_idx) >= specs.size()) return false;
            ++counts[static_cast<size_t>(p.type_idx)];
        }
        for (size_t t = 0; t < specs.size(); ++t) {
            if (counts[t] != specs[t].quantity * expected_sets) return false;
        }
    }
    if (N == 0) return true;

    constexpr double BOUND_TOL = 1e-8;
    std::vector<AABB> boxes(static_cast<size_t>(N));
    for (int i = 0; i < N; ++i) {
        auto& p = pieces[static_cast<size_t>(i)];
        const auto& sp = specs[static_cast<size_t>(p.type_idx)];
        update_placed_piece(p, sp.tmpl);
        if (compute_oob(p, L, W) > BOUND_TOL) return false;
        if (sp.is_circle) {
            if (p.world_center.x - sp.radius < -BOUND_TOL ||
                p.world_center.x + sp.radius > L + BOUND_TOL ||
                p.world_center.y - sp.radius < -BOUND_TOL ||
                p.world_center.y + sp.radius > W + BOUND_TOL) {
                return false;
            }
        } else {
            double c = std::cos(p.theta), s = std::sin(p.theta);
            for (const auto& v : sp.raw_verts) {
                Vec2 w = rotate_translate(v, c, s, p.tx, p.ty);
                if (w.x < -BOUND_TOL || w.x > L + BOUND_TOL ||
                    w.y < -BOUND_TOL || w.y > W + BOUND_TOL) {
                    return false;
                }
            }
        }
        boxes[static_cast<size_t>(i)] = p.aabb;
    }

    DynamicBVH bvh;
    bvh.build(boxes);

    for (int i = 0; i < N; ++i) {
        bool bad = false;
        AABB qbox = pieces[static_cast<size_t>(i)].aabb.padded(g_check);
        bvh.query(qbox, [&](int j) {
            if (bad || j <= i) return;
            if (!qbox.overlaps(pieces[static_cast<size_t>(j)].aabb)) return;
            const auto& pi = pieces[static_cast<size_t>(i)];
            const auto& pj = pieces[static_cast<size_t>(j)];
            auto r = eval_piece_pair(
                pi, specs[static_cast<size_t>(pi.type_idx)].tmpl,
                pj, specs[static_cast<size_t>(pj.type_idx)].tmpl,
                g_check, false
            );
            if (r.intersecting || r.max_phi > 0.0) bad = true;
        });
        if (bad) return false;
    }
    return true;
}

static void gravity_slide_zero_overlap(
    std::vector<PlacedPiece>& pieces,
    const std::vector<RawPieceSpec>& specs,
    double L_lim, double W,
    int passes,
    std::chrono::steady_clock::time_point deadline
) {
    const int N = static_cast<int>(pieces.size());
    if (N == 0) return;

    std::vector<AABB> boxes(static_cast<size_t>(N));
    for (int i = 0; i < N; ++i) boxes[static_cast<size_t>(i)] = pieces[static_cast<size_t>(i)].aabb;
    DynamicBVH bvh;
    bvh.build(boxes);

    auto collides_any = [&](int idx, const PlacedPiece& cand) -> bool {
        if (cand.aabb.min_x < -1e-7 || cand.aabb.max_x > L_lim + 1e-7 ||
            cand.aabb.min_y < -1e-7 || cand.aabb.max_y > W + 1e-7) return true;
        bool hit = false;
        AABB qbox = cand.aabb.padded(G_SAFE);
        const auto& tA = specs[static_cast<size_t>(cand.type_idx)].tmpl;
        bvh.query(qbox, [&](int j) {
            if (hit || j == idx) return;
            const auto& pj = pieces[static_cast<size_t>(j)];
            if (!qbox.overlaps(pj.aabb)) return;
            const auto& tB = specs[static_cast<size_t>(pj.type_idx)].tmpl;
            if (pair_violates_kerf(cand, tA, cand.world_normals.data(), pj, tB, pj.world_normals.data(), G_SAFE)) {
                hit = true;
            }
        });
        return hit;
    };

    std::vector<int> order(static_cast<size_t>(N));
    std::iota(order.begin(), order.end(), 0);
    PlacedPiece cand;

    for (int pass = 0; pass < passes; ++pass) {
        if (std::chrono::steady_clock::now() >= deadline) break;
        bool moved_any = false;
        int dir_mode = (pass % 2 == 0) ? 0 : (((pass / 2) % 2 == 0) ? 1 : 2);

        std::sort(order.begin(), order.end(), [&](int a, int b) {
            if (dir_mode == 0) return pieces[static_cast<size_t>(a)].aabb.min_x < pieces[static_cast<size_t>(b)].aabb.min_x;
            if (dir_mode == 1) return pieces[static_cast<size_t>(a)].aabb.min_y < pieces[static_cast<size_t>(b)].aabb.min_y;
            return pieces[static_cast<size_t>(a)].aabb.max_y > pieces[static_cast<size_t>(b)].aabb.max_y;
        });

        for (int idx : order) {
            if (std::chrono::steady_clock::now() >= deadline) break;
            auto& cur = pieces[static_cast<size_t>(idx)];
            const auto& tmpl = specs[static_cast<size_t>(cur.type_idx)].tmpl;
            double max_shift = 0.0;
            if (dir_mode == 0) max_shift = cur.aabb.min_x;
            else if (dir_mode == 1) max_shift = cur.aabb.min_y;
            else max_shift = std::max(0.0, W - cur.aabb.max_y);
            if (max_shift <= 0.15) continue;

            cand = cur;
            double ok = 0.0;
            double step = std::min(max_shift, (dir_mode == 0) ? 16.0 : 10.0);
            double fail = max_shift + 1.0;

            auto shift_dx = [&](double d) { return (dir_mode == 0) ? -d : 0.0; };
            auto shift_dy = [&](double d) { return (dir_mode == 1) ? -d : ((dir_mode == 2) ? d : 0.0); };

            while (ok < max_shift) {
                double try_d = std::min(max_shift, ok + step);
                set_translated_from(cand, cur, tmpl, shift_dx(try_d), shift_dy(try_d));
                if (!collides_any(idx, cand)) {
                    ok = try_d;
                    step *= 2.0;
                } else {
                    fail = try_d;
                    break;
                }
            }
            if (fail <= max_shift) {
                double lo = ok, hi = fail;
                for (int it = 0; it < 6; ++it) {
                    double mid = 0.5 * (lo + hi);
                    set_translated_from(cand, cur, tmpl, shift_dx(mid), shift_dy(mid));
                    if (!collides_any(idx, cand)) lo = mid;
                    else hi = mid;
                }
                ok = lo;
            }
            if (ok > 0.05) {
                translate_placed_piece(cur, tmpl, shift_dx(ok), shift_dy(ok));
                bvh.refit_leaf(idx, cur.aabb);
                moved_any = true;
            }
        }
        if (!moved_any && pass >= 1) break;
    }
}

static inline uint64_t pair_key(int a, int b) noexcept {
    uint32_t lo = static_cast<uint32_t>(std::min(a, b));
    uint32_t hi = static_cast<uint32_t>(std::max(a, b));
    return (static_cast<uint64_t>(lo) << 32) | static_cast<uint64_t>(hi);
}

static inline double pair_pen_metric(const PiecePairEval& r) noexcept {
    if (!r.intersecting && r.phi_sq_sum <= 0.0) return 0.0;
    return std::max(std::sqrt(std::max(0.0, r.phi_sq_sum)), 1e-9);
}

struct GLSCompactor {
    const std::vector<RawPieceSpec>& specs;
    std::string angle_mode;
    double W = 1500.0;
    double max_type_area = 1.0;
    std::mt19937_64 rng;
    const std::atomic<bool>* ext_stop = nullptr;

    std::vector<PlacedPiece> pieces;
    DynamicBVH bvh;
    std::vector<std::vector<std::pair<int, double>>> adj;
    std::vector<double> piece_raw;
    int num_conflict_edges = 0;
    double total_raw_pen = 0.0;
    FastWeightMap weights;

    uint64_t total_evals = 0;
    uint64_t total_sweeps = 0;
    uint64_t total_evacs = 0;
    double final_L_achieved = 0.0;
    int final_edges = 0;
    std::vector<PlacedPiece> best_feasible_layout;

    struct CellCand {
        uint16_t occ = 0;
        int gx = 0;
        int gy = 0;
    };

    PlacedPiece work_p;
    PlacedPiece base_p;
    PlacedPiece best_p;
    PlacedPiece rot_p;
    OccupancyGrid occ_grid;
    std::vector<CellCand> cell_cands;
    std::vector<PlacedPiece> checkpoint_buf;
    std::vector<int> scratch_ids_a;
    std::vector<int> scratch_ids_b;
    std::vector<int> scratch_ids_c;
    std::vector<int> local_nbrs;
    std::vector<uint32_t> nbr_stamp;
    uint32_t cur_nbr_stamp = 1;

    GLSCompactor(
        const std::vector<RawPieceSpec>& sp, const std::string& am,
        double w, double max_area, uint64_t rng_seed,
        const std::atomic<bool>* stop_ptr = nullptr
    ) : specs(sp), angle_mode(am), W(w), max_type_area(max_area), rng(rng_seed), ext_stop(stop_ptr), weights(512) {}

    inline bool is_stopped() const noexcept {
        return ext_stop != nullptr && ext_stop->load(std::memory_order_relaxed);
    }

    inline double get_weight(int a, int b) const noexcept {
        return weights.get(pair_key(a, b));
    }

    void rebuild_state() {
        const int N = static_cast<int>(pieces.size());
        if (nbr_stamp.size() < static_cast<size_t>(N)) nbr_stamp.assign(static_cast<size_t>(N), 0);
        std::vector<AABB> boxes(static_cast<size_t>(N));
        for (int i = 0; i < N; ++i) {
            update_placed_piece(pieces[static_cast<size_t>(i)], specs[static_cast<size_t>(pieces[static_cast<size_t>(i)].type_idx)].tmpl);
            boxes[static_cast<size_t>(i)] = pieces[static_cast<size_t>(i)].aabb;
        }
        bvh.build(boxes);

        adj.assign(static_cast<size_t>(N), {});
        piece_raw.assign(static_cast<size_t>(N), 0.0);
        num_conflict_edges = 0;
        total_raw_pen = 0.0;

        for (int i = 0; i < N; ++i) {
            const auto& pi = pieces[static_cast<size_t>(i)];
            const auto& ti = specs[static_cast<size_t>(pi.type_idx)].tmpl;
            AABB qbox = pi.aabb.padded(G_SAFE);
            bvh.query(qbox, [&](int j) {
                if (j <= i) return;
                const auto& pj = pieces[static_cast<size_t>(j)];
                if (!qbox.overlaps(pj.aabb)) return;
                const auto& tj = specs[static_cast<size_t>(pj.type_idx)].tmpl;
                ++total_evals;
                auto r = eval_piece_pair(pi, ti, pj, tj, G_SAFE, false);
                double pen = pair_pen_metric(r);
                if (pen > 0.0) {
                    adj[static_cast<size_t>(i)].push_back({j, pen});
                    adj[static_cast<size_t>(j)].push_back({i, pen});
                    piece_raw[static_cast<size_t>(i)] += pen;
                    piece_raw[static_cast<size_t>(j)] += pen;
                    total_raw_pen += pen;
                    ++num_conflict_edges;
                }
            });
        }
    }

    struct EvalCost {
        double wcost = 0.0;
        double rcost = 0.0;
        bool aborted = false;
    };

    EvalCost eval_candidate_bvh(int idx, const PlacedPiece& cand, double cutoff_wcost) {
        EvalCost ec;
        const auto& tA = specs[static_cast<size_t>(cand.type_idx)].tmpl;
        AABB qbox = cand.aabb.padded(G_SAFE);

        bvh.query(qbox, [&](int j) {
            if (ec.aborted || j == idx) return;
            const auto& pj = pieces[static_cast<size_t>(j)];
            if (!qbox.overlaps(pj.aabb)) return;
            const auto& tB = specs[static_cast<size_t>(pj.type_idx)].tmpl;
            ++total_evals;
            auto r = eval_piece_pair(cand, tA, pj, tB, G_SAFE, false);
            double pen = pair_pen_metric(r);
            if (pen > 0.0) {
                ec.rcost += pen;
                ec.wcost += get_weight(idx, j) * pen;
                if (ec.wcost > cutoff_wcost) ec.aborted = true;
            }
        });
        return ec;
    }

    EvalCost eval_candidate_cached(
        int idx, const PlacedPiece& cand, double cutoff_wcost, const AABB& cache_domain
    ) {
        if (cand.aabb.min_x < cache_domain.min_x || cand.aabb.max_x > cache_domain.max_x ||
            cand.aabb.min_y < cache_domain.min_y || cand.aabb.max_y > cache_domain.max_y) {
            return eval_candidate_bvh(idx, cand, cutoff_wcost);
        }
        EvalCost ec;
        const auto& tA = specs[static_cast<size_t>(cand.type_idx)].tmpl;
        AABB qbox = cand.aabb.padded(G_SAFE);

        for (int j : local_nbrs) {
            const auto& pj = pieces[static_cast<size_t>(j)];
            if (!qbox.overlaps(pj.aabb)) continue;
            const auto& tB = specs[static_cast<size_t>(pj.type_idx)].tmpl;
            ++total_evals;
            auto r = eval_piece_pair(cand, tA, pj, tB, G_SAFE, false);
            double pen = pair_pen_metric(r);
            if (pen > 0.0) {
                ec.rcost += pen;
                ec.wcost += get_weight(idx, j) * pen;
                if (ec.wcost > cutoff_wcost) {
                    ec.aborted = true;
                    return ec;
                }
            }
        }
        return ec;
    }

    void commit_move(int idx, const PlacedPiece& accepted) {
        for (const auto& [j, old_pen] : adj[static_cast<size_t>(idx)]) {
            total_raw_pen -= old_pen;
            --num_conflict_edges;
            auto& aj = adj[static_cast<size_t>(j)];
            for (size_t k = 0; k < aj.size(); ++k) {
                if (aj[k].first == idx) {
                    aj[k] = aj.back();
                    aj.pop_back();
                    break;
                }
            }
            if (aj.empty()) piece_raw[static_cast<size_t>(j)] = 0.0;
            else piece_raw[static_cast<size_t>(j)] = std::max(0.0, piece_raw[static_cast<size_t>(j)] - old_pen);
        }
        adj[static_cast<size_t>(idx)].clear();
        piece_raw[static_cast<size_t>(idx)] = 0.0;

        pieces[static_cast<size_t>(idx)] = accepted;
        bvh.refit_leaf(idx, accepted.aabb);

        const auto& tA = specs[static_cast<size_t>(accepted.type_idx)].tmpl;
        AABB qbox = accepted.aabb.padded(G_SAFE);
        bvh.query(qbox, [&](int j) {
            if (j == idx) return;
            const auto& pj = pieces[static_cast<size_t>(j)];
            if (!qbox.overlaps(pj.aabb)) return;
            const auto& tB = specs[static_cast<size_t>(pj.type_idx)].tmpl;
            ++total_evals;
            auto r = eval_piece_pair(accepted, tA, pj, tB, G_SAFE, false);
            double pen = pair_pen_metric(r);
            if (pen > 0.0) {
                adj[static_cast<size_t>(idx)].push_back({j, pen});
                adj[static_cast<size_t>(j)].push_back({idx, pen});
                piece_raw[static_cast<size_t>(idx)] += pen;
                piece_raw[static_cast<size_t>(j)] += pen;
                total_raw_pen += pen;
                ++num_conflict_edges;
            }
        });
        if (num_conflict_edges == 0) total_raw_pen = 0.0;
    }

    bool optimize_piece_local(int idx, double L_curr, bool try_rotations, bool try_large_rot) {
        const PlacedPiece& orig = pieces[static_cast<size_t>(idx)];
        const auto& sp = specs[static_cast<size_t>(orig.type_idx)];
        const auto& tmpl = sp.tmpl;

        double cur_wcost = 0.0;
        double cur_rcost = 0.0;
        Vec2 rep{0.0, 0.0};
        Vec2 ci{0.5 * (orig.aabb.min_x + orig.aabb.max_x), 0.5 * (orig.aabb.min_y + orig.aabb.max_y)};

        local_nbrs.clear();
        ++cur_nbr_stamp;
        for (const auto& [j, pen] : adj[static_cast<size_t>(idx)]) {
            double w = get_weight(idx, j);
            cur_wcost += w * pen;
            cur_rcost += pen;
            if (nbr_stamp[static_cast<size_t>(j)] != cur_nbr_stamp) {
                nbr_stamp[static_cast<size_t>(j)] = cur_nbr_stamp;
                local_nbrs.push_back(j);
            }
            const auto& ob = pieces[static_cast<size_t>(j)].aabb;
            Vec2 cj{0.5 * (ob.min_x + ob.max_x), 0.5 * (ob.min_y + ob.max_y)};
            Vec2 diff = ci - cj;
            double d = norm(diff);
            if (d > 1e-6) rep = rep + (diff / d) * (w * pen);
        }

        if (orig.aabb.max_x > L_curr - 250.0) {
            rep.x -= 0.12 * std::max(1.0, cur_wcost);
        }
        double rep_len = norm(rep);
        if (rep_len > 1e-9) rep = rep / rep_len;

        double s0 = std::clamp(cur_rcost * 2.5, 4.5, 48.0);
        double steps[4] = {
            s0,
            std::max(1.4, s0 * 0.36),
            std::max(0.45, s0 * 0.12),
            0.12
        };
        double cache_margin = s0 * 2.4 + 14.0;
        AABB cache_domain = orig.aabb.padded(cache_margin);
        AABB cache_qbox = cache_domain.padded(G_SAFE);
        bvh.query(cache_qbox, [&](int j) {
            if (j == idx) return;
            if (nbr_stamp[static_cast<size_t>(j)] != cur_nbr_stamp) {
                nbr_stamp[static_cast<size_t>(j)] = cur_nbr_stamp;
                local_nbrs.push_back(j);
            }
        });

        best_p = orig;
        work_p = orig;
        double best_w = cur_wcost;
        double best_r = cur_rcost;
        bool improved = false;

        auto eval_work_and_accept = [&]() -> bool {
            auto ec = eval_candidate_cached(idx, work_p, best_w + 1e-9, cache_domain);
            if (ec.aborted) return false;
            if (ec.wcost < best_w - 1e-9 ||
                (std::abs(ec.wcost - best_w) <= 1e-9 && ec.rcost < best_r - 1e-9)) {
                best_w = ec.wcost;
                best_r = ec.rcost;
                best_p = work_p;
                improved = true;
                return true;
            }
            return false;
        };

        static constexpr double DIRS[8][2] = {
            {-1.0, 0.0}, {0.0, -1.0}, {0.0, 1.0}, {1.0, 0.0},
            {-0.70710678, -0.70710678}, {-0.70710678, 0.70710678},
            {0.70710678, -0.70710678}, {0.70710678, 0.70710678}
        };

        for (int si = 0; si < 4; ++si) {
            double st = steps[si];
            if (si > 0 && st >= steps[si - 1] * 0.85) continue;
            if (best_w <= 1e-12) break;

            base_p = best_p;
            double best_dx = 0.0, best_dy = 0.0;
            bool step_hit = false;

            if (rep_len > 1e-9) {
                set_translated_from(work_p, base_p, tmpl, rep.x * st, rep.y * st);
                if (clamp_piece_to_strip(work_p, tmpl, L_curr, W)) {
                    if (eval_work_and_accept()) {
                        best_dx = rep.x * st;
                        best_dy = rep.y * st;
                        step_hit = true;
                        if (best_w <= 1e-12) break;
                    }
                }
            }
            int n_dirs = (si == 0 && st >= 3.0) ? 8 : 4;
            for (int d = 0; d < n_dirs; ++d) {
                double dx = DIRS[d][0] * st;
                double dy = DIRS[d][1] * st;
                set_translated_from(work_p, base_p, tmpl, dx, dy);
                if (clamp_piece_to_strip(work_p, tmpl, L_curr, W)) {
                    if (eval_work_and_accept()) {
                        best_dx = dx;
                        best_dy = dy;
                        step_hit = true;
                        if (best_w <= 1e-12) break;
                    }
                }
            }
            if (step_hit && best_w > 1e-12) {
                base_p = best_p;
                set_translated_from(work_p, base_p, tmpl, best_dx, best_dy);
                if (clamp_piece_to_strip(work_p, tmpl, L_curr, W)) {
                    eval_work_and_accept();
                }
            }
        }

        if (try_rotations && best_w > 1e-12 && !sp.is_circle) {
            double d_angs_buf[12];
            int n_angs = 0;
            if (angle_mode == "free") {
                d_angs_buf[n_angs++] = 0.045;
                d_angs_buf[n_angs++] = -0.045;
                d_angs_buf[n_angs++] = 0.14;
                d_angs_buf[n_angs++] = -0.14;
                d_angs_buf[n_angs++] = 0.014;
                d_angs_buf[n_angs++] = -0.014;
                if (try_large_rot) {
                    d_angs_buf[n_angs++] = 0.32;
                    d_angs_buf[n_angs++] = -0.32;
                    d_angs_buf[n_angs++] = PI;
                    d_angs_buf[n_angs++] = 0.5 * PI;
                    d_angs_buf[n_angs++] = -0.5 * PI;
                }
            } else if (angle_mode == "90") {
                d_angs_buf[n_angs++] = 0.5 * PI;
                d_angs_buf[n_angs++] = PI;
                d_angs_buf[n_angs++] = -0.5 * PI;
            } else if (angle_mode == "180") {
                d_angs_buf[n_angs++] = PI;
            }

            base_p = best_p;
            Vec2 base_c{0.5 * (base_p.aabb.min_x + base_p.aabb.max_x), 0.5 * (base_p.aabb.min_y + base_p.aabb.max_y)};
            double rot_push = std::clamp(best_r * 1.4, 2.5, 11.0);

            for (int ai = 0; ai < n_angs; ++ai) {
                if (best_w <= 1e-12) break;
                rot_p.type_idx = base_p.type_idx;
                rot_p.theta = base_p.theta + d_angs_buf[ai];
                rot_p.tx = base_p.tx;
                rot_p.ty = base_p.ty;
                update_placed_piece(rot_p, tmpl);
                Vec2 new_c{0.5 * (rot_p.aabb.min_x + rot_p.aabb.max_x), 0.5 * (rot_p.aabb.min_y + rot_p.aabb.max_y)};
                translate_placed_piece(rot_p, tmpl, base_c.x - new_c.x, base_c.y - new_c.y);
                if (!clamp_piece_to_strip(rot_p, tmpl, L_curr, W)) continue;

                work_p = rot_p;
                eval_work_and_accept();
                if (rep_len > 1e-9 && best_w > 1e-12) {
                    set_translated_from(work_p, rot_p, tmpl, rep.x * rot_push, rep.y * rot_push);
                    if (clamp_piece_to_strip(work_p, tmpl, L_curr, W)) {
                        eval_work_and_accept();
                    }
                }
            }
        }

        if (improved) {
            commit_move(idx, best_p);
            return true;
        }
        return false;
    }

    void nudge_left_blocking_neighbors(const std::vector<int>& colliding, double L_curr) {
        if (colliding.empty()) return;
        scratch_ids_a.clear();
        auto& candidates = scratch_ids_a;
        ++cur_nbr_stamp;
        for (int cid : colliding) {
            nbr_stamp[static_cast<size_t>(cid)] = cur_nbr_stamp;
        }

        int checked = 0;
        for (int cid : colliding) {
            if (checked >= 4 || candidates.size() >= 8) break;
            ++checked;
            const AABB& rb = pieces[static_cast<size_t>(cid)].aabb;
            AABB left_zone{
                std::max(0.0, rb.min_x - 140.0), std::max(0.0, rb.min_y - 40.0),
                rb.min_x + 20.0, std::min(W, rb.max_y + 40.0)
            };
            bvh.query(left_zone, [&](int j) {
                if (candidates.size() >= 8) return;
                if (nbr_stamp[static_cast<size_t>(j)] == cur_nbr_stamp) return;
                if (!adj[static_cast<size_t>(j)].empty()) return;
                if (left_zone.overlaps(pieces[static_cast<size_t>(j)].aabb)) {
                    nbr_stamp[static_cast<size_t>(j)] = cur_nbr_stamp;
                    candidates.push_back(j);
                }
            });
        }

        for (int idx : candidates) {
            const PlacedPiece& cur = pieces[static_cast<size_t>(idx)];
            const auto& tmpl = specs[static_cast<size_t>(cur.type_idx)].tmpl;
            if (cur.aabb.min_x <= 0.5) continue;
            work_p = cur;
            double ok = 0.0;
            for (double d : {12.0, 5.0, 2.0}) {
                if (cur.aabb.min_x < d) continue;
                set_translated_from(work_p, cur, tmpl, -d, 0.0);
                if (!clamp_piece_to_strip(work_p, tmpl, L_curr, W)) continue;
                auto ec = eval_candidate_bvh(idx, work_p, 1e-12);
                if (!ec.aborted && ec.rcost <= 1e-12) {
                    ok = d;
                    break;
                }
            }
            if (ok > 0.0) {
                commit_move(idx, work_p);
            }
        }
    }

    void relieve_right_arch(double L_next) {
        occ_grid.init(L_next, W, 35.0);
        for (const auto& p : pieces) {
            occ_grid.mark_piece(p, specs[static_cast<size_t>(p.type_idx)].is_circle);
        }

        cell_cands.clear();
        auto& left_cells = cell_cands;
        double left_limit_x = std::max(0.0, L_next - 480.0);
        for (int gy = 0; gy < occ_grid.ny; ++gy) {
            for (int gx = 0; gx < occ_grid.nx; ++gx) {
                double cx = (gx + 0.5) * occ_grid.cell;
                if (cx <= left_limit_x) {
                    left_cells.push_back({occ_grid.occ[static_cast<size_t>(gy * occ_grid.nx + gx)], gx, gy});
                }
            }
        }
        if (left_cells.empty()) return;
        size_t pool_sz = std::min<size_t>(left_cells.size(), 120);
        std::partial_sort(left_cells.begin(), left_cells.begin() + static_cast<std::ptrdiff_t>(pool_sz), left_cells.end(),
            [](const CellCand& a, const CellCand& b) { return a.occ < b.occ; });

        scratch_ids_a.clear();
        auto& right_cands = scratch_ids_a;
        double right_zone_x = std::max(0.0, L_next - 650.0);
        for (int i = 0; i < static_cast<int>(pieces.size()); ++i) {
            const auto& p = pieces[static_cast<size_t>(i)];
            const auto& tmpl = specs[static_cast<size_t>(p.type_idx)].tmpl;
            if (p.aabb.max_x >= right_zone_x && tmpl.area <= 0.45 * max_type_area) {
                right_cands.push_back(i);
            }
        }
        std::sort(right_cands.begin(), right_cands.end(), [&](int a, int b) {
            double sa = piece_raw[static_cast<size_t>(a)] * 40.0 + pieces[static_cast<size_t>(a)].aabb.max_x;
            double sb = piece_raw[static_cast<size_t>(b)] * 40.0 + pieces[static_cast<size_t>(b)].aabb.max_x;
            return sa > sb;
        });

        int moved = 0;
        for (int idx : right_cands) {
            if (moved >= 4 || is_stopped()) break;
            const PlacedPiece& orig = pieces[static_cast<size_t>(idx)];
            const auto& sp = specs[static_cast<size_t>(orig.type_idx)];
            const auto& tmpl = sp.tmpl;
            double cur_r = piece_raw[static_cast<size_t>(idx)];

            std::shuffle(left_cells.begin(), left_cells.begin() + static_cast<std::ptrdiff_t>(pool_sz), rng);
            int probes = 0;
            bool ok_move = false;

            for (size_t ci = 0; ci < pool_sz && probes < 30; ++ci) {
                double cx = (left_cells[ci].gx + 0.5) * occ_grid.cell;
                double cy = (left_cells[ci].gy + 0.5) * occ_grid.cell;

                double angs[2] = {orig.theta, orig.theta};
                int n_ang = sp.is_circle ? 1 : 2;
                if (!sp.is_circle) {
                    angs[1] = orig.theta + ((angle_mode == "180" || (ci & 1)) ? PI : 0.5 * PI);
                }

                for (int ai = 0; ai < n_ang && probes < 30; ++ai) {
                    ++probes;
                    rot_p.type_idx = orig.type_idx;
                    rot_p.theta = angs[ai];
                    rot_p.tx = 0.0;
                    rot_p.ty = 0.0;
                    update_placed_piece(rot_p, tmpl);
                    double pw = rot_p.aabb.max_x - rot_p.aabb.min_x;
                    double ph = rot_p.aabb.max_y - rot_p.aabb.min_y;
                    if (pw > L_next + 1e-7 || ph > W + 1e-7) continue;

                    translate_placed_piece(rot_p, tmpl, (cx - 0.5 * pw) - rot_p.aabb.min_x, (cy - 0.5 * ph) - rot_p.aabb.min_y);
                    if (!clamp_piece_to_strip(rot_p, tmpl, L_next, W)) continue;

                    double cap = (cur_r > 1e-9) ? (cur_r * 0.45) : 1e-12;
                    auto ec = eval_candidate_bvh(idx, rot_p, cap);
                    if (!ec.aborted && ec.rcost <= cap) {
                        commit_move(idx, rot_p);
                        ++total_evacs;
                        ++moved;
                        ok_move = true;
                        break;
                    }
                }
                if (ok_move) break;
            }
        }
    }

    void guided_relocate_and_evacuate(const std::vector<int>& colliding, double L_curr, bool deep_escape) {
        if (colliding.empty()) return;

        occ_grid.init(L_curr, W, 35.0);
        for (const auto& p : pieces) {
            occ_grid.mark_piece(p, specs[static_cast<size_t>(p.type_idx)].is_circle);
        }

        cell_cands.clear();
        auto& cells = cell_cands;
        for (int gy = 0; gy < occ_grid.ny; ++gy) {
            for (int gx = 0; gx < occ_grid.nx; ++gx) {
                cells.push_back({occ_grid.occ[static_cast<size_t>(gy * occ_grid.nx + gx)], gx, gy});
            }
        }
        size_t pool_sz = std::min<size_t>(cells.size(), 108);
        std::partial_sort(cells.begin(), cells.begin() + static_cast<std::ptrdiff_t>(pool_sz), cells.end(),
            [](const CellCand& a, const CellCand& b) { return a.occ < b.occ; });

        scratch_ids_a = colliding;
        auto& bad_ids = scratch_ids_a;
        std::sort(bad_ids.begin(), bad_ids.end(), [&](int a, int b) {
            double sa = piece_raw[static_cast<size_t>(a)] / std::sqrt(std::max(1.0, specs[static_cast<size_t>(pieces[static_cast<size_t>(a)].type_idx)].tmpl.area));
            double sb = piece_raw[static_cast<size_t>(b)] / std::sqrt(std::max(1.0, specs[static_cast<size_t>(pieces[static_cast<size_t>(b)].type_idx)].tmpl.area));
            return sa > sb;
        });
        if (bad_ids.size() > 6) bad_ids.resize(6);

        for (int idx : bad_ids) {
            if (is_stopped()) return;
            if (adj[static_cast<size_t>(idx)].empty()) continue;
            std::shuffle(cells.begin(), cells.begin() + static_cast<std::ptrdiff_t>(pool_sz), rng);

            const PlacedPiece& orig = pieces[static_cast<size_t>(idx)];
            const auto& sp = specs[static_cast<size_t>(orig.type_idx)];
            const auto& tmpl = sp.tmpl;

            double cur_w = 0.0;
            for (const auto& [j, pen] : adj[static_cast<size_t>(idx)]) cur_w += get_weight(idx, j) * pen;

            best_p = orig;
            double best_w = cur_w;
            bool found = false;

            int probes = 0;
            int max_probes = deep_escape ? 36 : 24;
            for (size_t ci = 0; ci < pool_sz && probes < max_probes; ++ci) {
                double cx = (cells[ci].gx + 0.5) * occ_grid.cell;
                double cy = (cells[ci].gy + 0.5) * occ_grid.cell;

                double angs[4];
                int n_ang = 1;
                angs[0] = orig.theta;
                if (!sp.is_circle) {
                    if (angle_mode == "180") {
                        angs[1] = orig.theta + PI;
                        n_ang = 2;
                    } else if (deep_escape) {
                        angs[1] = orig.theta + 0.5 * PI;
                        angs[2] = orig.theta + PI;
                        angs[3] = orig.theta + 1.5 * PI;
                        n_ang = 4;
                    } else {
                        angs[1] = orig.theta + ((ci & 1) ? PI : 0.5 * PI);
                        n_ang = 2;
                    }
                }

                for (int ai = 0; ai < n_ang && probes < max_probes; ++ai) {
                    ++probes;
                    rot_p.type_idx = orig.type_idx;
                    rot_p.theta = angs[ai];
                    rot_p.tx = 0.0;
                    rot_p.ty = 0.0;
                    update_placed_piece(rot_p, tmpl);
                    double pw = rot_p.aabb.max_x - rot_p.aabb.min_x;
                    double ph = rot_p.aabb.max_y - rot_p.aabb.min_y;
                    if (pw > L_curr + 1e-7 || ph > W + 1e-7) continue;

                    translate_placed_piece(rot_p, tmpl, (cx - 0.5 * pw) - rot_p.aabb.min_x, (cy - 0.5 * ph) - rot_p.aabb.min_y);
                    if (!clamp_piece_to_strip(rot_p, tmpl, L_curr, W)) continue;

                    auto ec = eval_candidate_bvh(idx, rot_p, best_w - 1e-9);
                    if (!ec.aborted && ec.wcost < best_w - 1e-9) {
                        best_w = ec.wcost;
                        best_p = rot_p;
                        found = true;
                        if (best_w <= 1e-12) break;
                    }
                }
                if (found && best_w <= 1e-12) break;
            }

            if (found) {
                commit_move(idx, best_p);
                if (!adj[static_cast<size_t>(idx)].empty()) {
                    optimize_piece_local(idx, L_curr, true, true);
                }
                if (num_conflict_edges == 0) return;
            }
        }

        scratch_ids_b = colliding;
        auto& heavy_rocks = scratch_ids_b;
        std::sort(heavy_rocks.begin(), heavy_rocks.end(), [&](int a, int b) {
            return piece_raw[static_cast<size_t>(a)] > piece_raw[static_cast<size_t>(b)];
        });
        if (heavy_rocks.size() > 2) heavy_rocks.resize(2);

        int moved_sand = 0;
        for (int rock_id : heavy_rocks) {
            if (moved_sand >= 3 || is_stopped()) break;
            const AABB& rb = pieces[static_cast<size_t>(rock_id)].aabb;
            Vec2 rock_c{0.5 * (rb.min_x + rb.max_x), 0.5 * (rb.min_y + rb.max_y)};
            AABB block_zone{
                std::max(0.0, rb.min_x - 160.0), std::max(0.0, rb.min_y - 90.0),
                std::min(L_curr, rb.max_x + 30.0), std::min(W, rb.max_y + 90.0)
            };

            scratch_ids_c.clear();
            auto& blocking_sand = scratch_ids_c;
            bvh.query(block_zone, [&](int j) {
                if (blocking_sand.size() >= 6 || j == rock_id) return;
                if (!adj[static_cast<size_t>(j)].empty()) return;
                const auto& pj = pieces[static_cast<size_t>(j)];
                if (specs[static_cast<size_t>(pj.type_idx)].tmpl.area > 0.28 * max_type_area) return;
                if (block_zone.overlaps(pj.aabb)) blocking_sand.push_back(j);
            });

            for (int sid : blocking_sand) {
                if (moved_sand >= 3) break;
                const PlacedPiece& orig = pieces[static_cast<size_t>(sid)];
                const auto& sp = specs[static_cast<size_t>(orig.type_idx)];
                const auto& tmpl = sp.tmpl;

                std::shuffle(cells.begin(), cells.begin() + static_cast<std::ptrdiff_t>(pool_sz), rng);
                int probes = 0;
                bool evac_ok = false;

                for (size_t ci = 0; ci < pool_sz && probes < 20; ++ci) {
                    double cx = (cells[ci].gx + 0.5) * occ_grid.cell;
                    double cy = (cells[ci].gy + 0.5) * occ_grid.cell;
                    if (cx > L_curr - 120.0) continue;
                    double dx = cx - rock_c.x, dy = cy - rock_c.y;
                    if (dx * dx + dy * dy < 170.0 * 170.0) continue;

                    double angs[2] = {orig.theta, orig.theta};
                    int n_ang = sp.is_circle ? 1 : 2;
                    if (!sp.is_circle) {
                        angs[1] = orig.theta + ((angle_mode == "180" || (ci & 1)) ? PI : 0.5 * PI);
                    }

                    for (int ai = 0; ai < n_ang && probes < 20; ++ai) {
                        ++probes;
                        rot_p.type_idx = orig.type_idx;
                        rot_p.theta = angs[ai];
                        rot_p.tx = 0.0;
                        rot_p.ty = 0.0;
                        update_placed_piece(rot_p, tmpl);
                        double pw = rot_p.aabb.max_x - rot_p.aabb.min_x;
                        double ph = rot_p.aabb.max_y - rot_p.aabb.min_y;
                        if (pw > L_curr + 1e-7 || ph > W + 1e-7) continue;

                        translate_placed_piece(rot_p, tmpl, (cx - 0.5 * pw) - rot_p.aabb.min_x, (cy - 0.5 * ph) - rot_p.aabb.min_y);
                        if (!clamp_piece_to_strip(rot_p, tmpl, L_curr, W)) continue;

                        auto ec = eval_candidate_bvh(sid, rot_p, 1e-12);
                        if (!ec.aborted && ec.rcost <= 1e-12) {
                            commit_move(sid, rot_p);
                            ++total_evacs;
                            ++moved_sand;
                            evac_ok = true;
                            break;
                        }
                    }
                    if (evac_ok) break;
                }
            }
        }

        if (deep_escape && !heavy_rocks.empty() && num_conflict_edges > 0) {
            int rock_id = heavy_rocks.front();
            std::uniform_real_distribution<double> u_xy(-18.0, 18.0);
            scratch_ids_c.clear();
            auto& cluster = scratch_ids_c;
            cluster.push_back(rock_id);
            for (const auto& [j, pen] : adj[static_cast<size_t>(rock_id)]) {
                if (cluster.size() < 4) cluster.push_back(j);
            }
            for (int id : cluster) {
                work_p = pieces[static_cast<size_t>(id)];
                const auto& tmpl = specs[static_cast<size_t>(work_p.type_idx)].tmpl;
                translate_placed_piece(work_p, tmpl, u_xy(rng) - 6.0, u_xy(rng));
                if (clamp_piece_to_strip(work_p, tmpl, L_curr, W)) {
                    commit_move(id, work_p);
                }
            }
            weights.decay(0.55);
        }
    }

    bool resolve_overlaps(double L_curr, std::chrono::steady_clock::time_point deadline) {
        weights.clear();
        rebuild_state();
        if (num_conflict_edges == 0) return true;

        int gls_steps = 0;
        int stagnation = 0;
        int escape_count = 0;
        double best_raw = total_raw_pen;
        std::vector<int> colliding;
        colliding.reserve(pieces.size());

        while (num_conflict_edges > 0 && std::chrono::steady_clock::now() < deadline && !is_stopped()) {
            ++total_sweeps;
            colliding.clear();
            for (int i = 0; i < static_cast<int>(pieces.size()); ++i) {
                if (!adj[static_cast<size_t>(i)].empty()) colliding.push_back(i);
            }
            if (colliding.empty()) break;

            if ((total_sweeps & 1) == 0) {
                std::shuffle(colliding.begin(), colliding.end(), rng);
            } else {
                std::sort(colliding.begin(), colliding.end(), [&](int a, int b) {
                    return piece_raw[static_cast<size_t>(a)] > piece_raw[static_cast<size_t>(b)];
                });
            }

            bool do_rot = (stagnation >= 1) || (colliding.size() <= 16);
            bool large_rot = (stagnation >= 2);
            bool any_moved = false;
            int cnt = 0;
            for (int idx : colliding) {
                if ((++cnt & 7) == 0 && (std::chrono::steady_clock::now() >= deadline || is_stopped())) break;
                if (adj[static_cast<size_t>(idx)].empty()) continue;
                if (optimize_piece_local(idx, L_curr, do_rot, large_rot)) any_moved = true;
                if (num_conflict_edges == 0) return true;
            }
            if (is_stopped()) return false;

            if (total_raw_pen < best_raw - 1e-5) {
                best_raw = total_raw_pen;
                stagnation = 0;
            } else {
                ++stagnation;
            }

            if (!any_moved || stagnation >= 1) {
                double max_pen = 1e-12;
                for (int i = 0; i < static_cast<int>(pieces.size()); ++i) {
                    for (const auto& [j, pen] : adj[static_cast<size_t>(i)]) {
                        if (j > i && pen > max_pen) max_pen = pen;
                    }
                }
                for (int i = 0; i < static_cast<int>(pieces.size()); ++i) {
                    for (const auto& [j, pen] : adj[static_cast<size_t>(i)]) {
                        if (j <= i) continue;
                        double& w = weights.ref(pair_key(i, j));
                        double ratio = pen / max_pen;
                        w = std::min(800.0, w * (1.14 + 0.28 * ratio) + 0.45 * ratio);
                    }
                }
                ++gls_steps;

                if (gls_steps % 20 == 0) {
                    weights.decay(0.75);
                    rebuild_state();
                    if (num_conflict_edges == 0) return true;
                }

                if (stagnation == 2 && colliding.size() <= 14) {
                    nudge_left_blocking_neighbors(colliding, L_curr);
                }

                if (stagnation >= 4 && !colliding.empty()) {
                    ++escape_count;
                    bool deep = (escape_count % 3 == 0);
                    guided_relocate_and_evacuate(colliding, L_curr, deep);
                    if (num_conflict_edges == 0) return true;
                    stagnation = 0;
                }
            }
        }
        return (num_conflict_edges == 0);
    }

    bool apply_strip_shrink(double L_curr, double L_next, int push_mode) {
        const double delta = std::max(0.0, L_curr - L_next);
        const double zone_w = std::clamp(16.0 * delta, 420.0, 1100.0);
        const double anchor_x = std::max(0.0, L_curr - zone_w);

        for (auto& p : pieces) {
            const auto& tmpl = specs[static_cast<size_t>(p.type_idx)].tmpl;
            double pw = p.aabb.max_x - p.aabb.min_x;
            if (pw > L_next + 1e-7) return false;

            if (push_mode == 2) {
                if (p.aabb.min_x > anchor_x) {
                    double frac = std::clamp((p.aabb.min_x - anchor_x) / std::max(1.0, L_curr - anchor_x), 0.0, 1.0);
                    double dx = -frac * delta;
                    if (p.aabb.max_x + dx > L_next - 1e-4) {
                        dx = (L_next - 1e-4) - p.aabb.max_x;
                    }
                    if (dx < -1e-9) translate_placed_piece(p, tmpl, dx, 0.0);
                } else if (p.aabb.max_x > L_next - 1e-4) {
                    translate_placed_piece(p, tmpl, (L_next - 1e-4) - p.aabb.max_x, 0.0);
                }
            } else {
                if (p.aabb.max_x > L_next - 1e-4) {
                    translate_placed_piece(p, tmpl, (L_next - 1e-4) - p.aabb.max_x, 0.0);
                }
            }
            if (!clamp_piece_to_strip(p, tmpl, L_next, W)) return false;
        }
        return true;
    }

    bool compact_to_target(
        std::vector<PlacedPiece>& layout,
        double target_L,
        int expected_sets,
        std::chrono::steady_clock::time_point soft_deadline,
        std::chrono::steady_clock::time_point hard_deadline
    ) {
        pieces = layout;
        double L_curr = layout_L_used(pieces);
        final_L_achieved = L_curr;
        final_edges = 0;
        best_feasible_layout = pieces;

        if (L_curr <= target_L + 1e-7) {
            if (verify_layout_exact(pieces, specs, target_L, W, G_SAFE, expected_sets)) {
                layout = std::move(pieces);
                final_L_achieved = layout_L_used(layout);
                return true;
            }
        }

        double max_step = std::max(24.0, 0.006 * target_L);
        int push_mode = 0;
        int consec_fails = 0;
        auto active_deadline = soft_deadline;
        auto last_progress_tp = std::chrono::steady_clock::now();

        while (L_curr > target_L + 1e-7 && !is_stopped()) {
            auto now = std::chrono::steady_clock::now();
            double excess = L_curr - target_L;

            if (now + std::chrono::milliseconds(350) >= active_deadline && active_deadline < hard_deadline) {
                double since_prog = std::chrono::duration<double>(now - last_progress_tp).count();
                if (excess <= 60.0 || since_prog <= 1.8) {
                    double extra = std::min(
                        std::chrono::duration<double>(hard_deadline - active_deadline).count(),
                        (excess <= 35.0) ? 3.0 : 1.8
                    );
                    active_deadline += std::chrono::duration_cast<std::chrono::steady_clock::duration>(
                        std::chrono::duration<double>(extra)
                    );
                }
            }

            if (now >= active_deadline) break;
            double rem = std::chrono::duration<double>(active_deadline - now).count();
            if (rem <= 0.08) break;

            double min_step_eff = (excess <= 24.0) ? 1.5 : 3.5;
            double step_cap = (excess <= 120.0)
                ? std::min(max_step, std::max(min_step_eff, excess * 0.45))
                : max_step;
            double step = (excess <= min_step_eff) ? excess : std::min(excess, step_cap);
            double L_next = std::max(target_L, L_curr - step);

            checkpoint_buf = pieces;
            if (push_mode == 1) {
                rebuild_state();
                relieve_right_arch(L_curr);
                auto slide_dl = std::min(active_deadline, std::chrono::steady_clock::now() + std::chrono::milliseconds(90));
                gravity_slide_zero_overlap(pieces, specs, L_curr, W, 1, slide_dl);
            }

            if (!apply_strip_shrink(L_curr, L_next, push_mode)) {
                pieces.swap(checkpoint_buf);
                return false;
            }

            double est_stages = std::max(1.0, std::ceil(excess / std::max(1.0, step)));
            double stage_budget = std::min(rem * 0.55, std::max(0.75, (rem / est_stages) * 1.85));
            if (L_next <= target_L + 1e-7 && push_mode >= 1) {
                stage_budget = std::min(rem, std::max(stage_budget, rem * 0.75));
            }
            auto stage_deadline = std::min(active_deadline, now +
                std::chrono::duration_cast<std::chrono::steady_clock::duration>(
                    std::chrono::duration<double>(stage_budget)
                ));

            if (resolve_overlaps(L_next, stage_deadline)) {
                for (auto& p : pieces) {
                    update_placed_piece(p, specs[static_cast<size_t>(p.type_idx)].tmpl);
                }
                auto slide_dl = std::min(hard_deadline, std::chrono::steady_clock::now() + std::chrono::milliseconds(110));
                gravity_slide_zero_overlap(pieces, specs, L_next, W, 2, slide_dl);

                L_curr = std::min(L_next, layout_L_used(pieces));
                final_L_achieved = L_curr;
                final_edges = 0;
                best_feasible_layout = pieces;
                consec_fails = 0;
                push_mode = 0;
                last_progress_tp = std::chrono::steady_clock::now();
                max_step = std::min(std::max(48.0, 0.011 * target_L), max_step * 1.28);

                if (L_curr <= target_L + 1e-7) {
                    if (verify_layout_exact(pieces, specs, target_L, W, G_SAFE, expected_sets)) {
                        layout = std::move(pieces);
                        final_L_achieved = layout_L_used(layout);
                        return true;
                    }
                }
            } else {
                final_edges = num_conflict_edges;
                pieces.swap(checkpoint_buf);
                if (is_stopped()) return false;

                if (push_mode == 0) {
                    push_mode = 1;
                } else if (push_mode == 1) {
                    push_mode = 2;
                } else {
                    push_mode = 0;
                    ++consec_fails;
                    if (max_step > min_step_eff + 1e-6) {
                        max_step = std::max(min_step_eff, std::min(max_step, step) * 0.5);
                    } else if (consec_fails >= 2) {
                        return false;
                    }
                }
            }
        }
        return false;
    }
};

static std::vector<double> build_angle_list(
    const std::string& angle_mode, bool is_circle, double obbox_ang
) {
    if (is_circle) return {0.0};
    if (angle_mode == "180") return {0.0, PI};
    if (angle_mode == "90") return {0.0, 0.5 * PI, PI, 1.5 * PI};
    return {
        obbox_ang, obbox_ang + 0.5 * PI, obbox_ang + PI, obbox_ang + 1.5 * PI,
        obbox_ang + 0.25 * PI, obbox_ang + 0.75 * PI, obbox_ang + 1.25 * PI, obbox_ang + 1.75 * PI
    };
}

struct PortfolioOrder {
    std::string name;
    std::vector<int> order;
    int max_rots = 4;
    int pair_mode = 0; // 0=none, 1=same-type pairs, 2=cross-type + same-type pairs
    bool use_void_fill = true;
    bool min_right_edge = true;
    bool prefer_right_y = false;
    bool use_ldl = false;
    int batch_sets = 0;
    int orient_mode = 0; // 0=all, 1=horizontal-large, 2=best-W-quantization-large
};

static std::vector<PortfolioOrder> build_portfolio_orders(const std::vector<RawPieceSpec>& specs, std::mt19937_64& rng) {
    const int T = static_cast<int>(specs.size());
    std::vector<int> base(static_cast<size_t>(T));
    std::iota(base.begin(), base.end(), 0);

    std::vector<PortfolioOrder> res;

    auto add_ord = [&](const std::string& name, auto cmp, int rots, int pairs, bool void_f, bool min_re, bool right_y, bool ldl, int batch, int orient = 0) {
        PortfolioOrder po;
        po.name = name;
        po.order = base;
        std::sort(po.order.begin(), po.order.end(), cmp);
        po.max_rots = rots;
        po.pair_mode = pairs;
        po.use_void_fill = void_f;
        po.min_right_edge = min_re;
        po.prefer_right_y = right_y;
        po.use_ldl = ldl;
        po.batch_sets = batch;
        po.orient_mode = orient;
        res.push_back(std::move(po));
    };

    auto cmp_diff = [&](int a, int b) { return specs[a].difficulty > specs[b].difficulty; };
    auto cmp_area = [&](int a, int b) { return specs[a].tmpl.area  > specs[b].tmpl.area;  };
    auto cmp_wmax = [&](int a, int b) { return specs[a].obbox_w    > specs[b].obbox_w;    };
    auto cmp_hmax = [&](int a, int b) { return specs[a].obbox_h    > specs[b].obbox_h;    };
    auto cmp_peri = [&](int a, int b) { return specs[a].perimeter  > specs[b].perimeter;  };

    add_ord("diff_void_re",     cmp_diff, 4, 0, true, true,  false, false, 0, 0);
    add_ord("pair_void_re",     cmp_diff, 4, 1, true, true,  false, false, 0, 0);
    add_ord("diff_void_re_ldl", cmp_diff, 4, 0, true, true,  false, true,  0, 0);
    add_ord("pair_void_re_ldl", cmp_diff, 4, 1, true, true,  false, true,  0, 0);
    add_ord("xpair_void_ldl",   cmp_diff, 4, 2, true, true,  false, true,  0, 0);
    add_ord("xpair_wfit_ldl",   cmp_diff, 4, 2, true, true,  false, true,  0, 2);
    add_ord("wfit_void_ldl",    cmp_diff, 4, 0, true, true,  false, true,  0, 2);
    add_ord("wfit_pair_ldl",    cmp_diff, 4, 1, true, true,  false, true,  0, 2);
    add_ord("horiz_void_re",    cmp_diff, 4, 0, true, true,  false, true,  0, 1);
    add_ord("horiz_void_ldl",   cmp_diff, 4, 0, true, false, false, true,  0, 1);
    add_ord("horiz_pair_ldl",   cmp_diff, 4, 1, true, false, false, true,  0, 1);
    add_ord("wfit_void_noldl",  cmp_diff, 4, 0, true, true,  false, false, 0, 2);
    add_ord("horiz_void_noldl", cmp_diff, 4, 0, true, false, false, false, 0, 1);
    add_ord("diff_void_lx",     cmp_diff, 4, 0, true, false, false, false, 0, 0);
    add_ord("area_void_re",     cmp_area, 4, 0, true, true,  false, false, 0, 0);
    add_ord("area_void_re_ldl", cmp_area, 4, 0, true, true,  false, true,  0, 0);
    add_ord("maxdim_void",      cmp_wmax, 4, 0, true, true,  false, false, 0, 0);
    add_ord("width_void_ldl",   cmp_hmax, 4, 0, true, true,  false, true,  0, 0);
    add_ord("perim_void",       cmp_peri, 4, 0, true, true,  false, false, 0, 0);
    add_ord("batch2_diff_ldl",  cmp_diff, 4, 0, true, true,  false, true,  2, 0);
    add_ord("batch1_area",      cmp_area, 4, 0, true, true,  false, false, 1, 0);
    add_ord("diff_8rot_re",     cmp_diff, 8, 0, true, true,  false, false, 0, 0);
    add_ord("diff_topdown_ldl", cmp_diff, 4, 0, true, true,  true,  true,  0, 0);

    std::vector<int> diff_base = base;
    std::sort(diff_base.begin(), diff_base.end(), cmp_diff);
    for (int k = 0; k < 6 && T >= 3; ++k) {
        PortfolioOrder po;
        po.name = "perturb_" + std::to_string(k);
        po.order = diff_base;
        int swaps = std::min(T - 1, 3);
        for (int s = 0; s < swaps; ++s) {
            int i = static_cast<int>(rng() % static_cast<uint64_t>(std::min(T - 1, 6)));
            std::swap(po.order[static_cast<size_t>(i)], po.order[static_cast<size_t>(i + 1)]);
        }
        po.max_rots = 4;
        po.pair_mode = (k % 3 == 2) ? 2 : ((k % 3 == 1) ? 1 : 0);
        po.use_void_fill = true;
        po.min_right_edge = (k % 2 == 0);
        po.prefer_right_y = (k == 5);
        po.use_ldl = (k % 2 == 1);
        po.batch_sets = (k == 4) ? 3 : 0;
        po.orient_mode = (k == 3) ? 2 : 0;
        res.push_back(std::move(po));
    }

    return res;
}

static int portfolio_family_key(const PortfolioOrder& po) noexcept {
    return (po.orient_mode * 3 + po.pair_mode) * 4 + (po.use_ldl ? 2 : 0) + (po.batch_sets > 0 ? 1 : 0);
}

struct SeedCandidate {
    double L_used = std::numeric_limits<double>::infinity();
    std::string name;
    bool used_ldl = false;
    int family = 0;
    std::vector<PlacedPiece> layout;
};

struct CompactTile {
    int k_sets = 0;
    bool used_ldl = false;
    double tile_L = 0.0;
    std::string name;
    std::vector<PlacedPiece> base; // normalized to min_x = 0
    std::vector<PlacedPiece> rot180; // exact 180-deg rotation around (0.5*tile_L, 0.5*W), normalized to min_x = 0
};

static bool normalize_and_flip_tile(
    std::vector<PlacedPiece>& base_tile,
    const std::vector<RawPieceSpec>& specs,
    double W,
    int k_sets,
    double& out_tile_L,
    std::vector<PlacedPiece>& out_rot180
) {
    if (base_tile.empty()) return false;
    double min_x = std::numeric_limits<double>::infinity();
    double max_x = -std::numeric_limits<double>::infinity();
    for (const auto& p : base_tile) {
        if (p.aabb.min_x < min_x) min_x = p.aabb.min_x;
        if (p.aabb.max_x > max_x) max_x = p.aabb.max_x;
    }
    if (!std::isfinite(min_x) || max_x <= min_x) return false;
    if (std::abs(min_x) > 1e-12) {
        for (auto& p : base_tile) {
            translate_placed_piece(p, specs[static_cast<size_t>(p.type_idx)].tmpl, -min_x, 0.0);
        }
    }
    out_tile_L = max_x - min_x;
    if (!verify_layout_exact(base_tile, specs, out_tile_L + 1e-3, W, G_SAFE, k_sets)) return false;

    out_rot180.clear();
    out_rot180.reserve(base_tile.size());
    const double cx = 0.5 * out_tile_L;
    const double cy = 0.5 * W;
    double r_min_x = std::numeric_limits<double>::infinity();
    double r_min_y = std::numeric_limits<double>::infinity();
    double r_max_y = -std::numeric_limits<double>::infinity();
    for (const auto& p : base_tile) {
        const auto& sp = specs[static_cast<size_t>(p.type_idx)];
        PlacedPiece q;
        q.type_idx = p.type_idx;
        q.theta = sp.is_circle ? 0.0 : (p.theta + PI);
        q.tx = 2.0 * cx - p.tx;
        q.ty = 2.0 * cy - p.ty;
        update_placed_piece(q, sp.tmpl);
        if (q.aabb.min_x < r_min_x) r_min_x = q.aabb.min_x;
        if (q.aabb.min_y < r_min_y) r_min_y = q.aabb.min_y;
        if (q.aabb.max_y > r_max_y) r_max_y = q.aabb.max_y;
        out_rot180.push_back(std::move(q));
    }
    double dy_fix = 0.0;
    if (r_min_y < 0.0) dy_fix = -r_min_y + 1e-9;
    else if (r_max_y > W) dy_fix = W - r_max_y - 1e-9;
    if (std::abs(r_min_x) > 1e-12 || std::abs(dy_fix) > 0.0) {
        for (auto& q : out_rot180) {
            translate_placed_piece(q, specs[static_cast<size_t>(q.type_idx)].tmpl, -r_min_x, dy_fix);
        }
    }
    if (!verify_layout_exact(out_rot180, specs, out_tile_L + 1e-3, W, G_SAFE, k_sets)) {
        out_rot180.clear();
    }
    return true;
}

static bool assemble_periodic_tiling(
    const CompactTile& main_tile,
    const CompactTile* rem1_tile,
    int target_n,
    bool alternate_180,
    const std::vector<RawPieceSpec>& specs,
    double L_virt,
    std::vector<PlacedPiece>& out_layout
) {
    if (main_tile.k_sets <= 0 || main_tile.base.empty()) return false;
    if (alternate_180 && main_tile.rot180.empty()) return false;
    int q_tiles = target_n / main_tile.k_sets;
    int rem_sets = target_n % main_tile.k_sets;
    if (q_tiles <= 0) return false;
    if (rem_sets > 0 && (!rem1_tile || rem1_tile->k_sets != 1 || rem1_tile->base.empty())) return false;

    out_layout.clear();
    out_layout.reserve(main_tile.base.size() * static_cast<size_t>(q_tiles) +
                       (rem_sets > 0 ? rem1_tile->base.size() * static_cast<size_t>(rem_sets) : 0));

    double cur_max_x = 0.0;
    double prev_dx = 0.0;

    auto append_tile = [&](const std::vector<PlacedPiece>& tpl, double tpl_L) -> bool {
        if (out_layout.empty()) {
            for (const auto& p : tpl) {
                out_layout.push_back(p);
                if (p.aabb.max_x > cur_max_x) cur_max_x = p.aabb.max_x;
            }
            prev_dx = 0.0;
            return cur_max_x <= L_virt + 1e-6;
        }

        std::vector<PlacedPiece> trial = tpl;
        double trial_dx = 0.0;
        auto collides_at = [&](double dx) -> bool {
            double shift = dx - trial_dx;
            if (std::abs(shift) > 1e-13) {
                for (auto& q : trial) {
                    translate_placed_piece(q, specs[static_cast<size_t>(q.type_idx)].tmpl, shift, 0.0);
                }
                trial_dx = dx;
            }
            for (const auto& q : trial) {
                if (q.aabb.max_x > L_virt + 1e-6) return true;
                AABB qpad = q.aabb.padded(G_SAFE);
                const auto& tQ = specs[static_cast<size_t>(q.type_idx)].tmpl;
                for (size_t i = out_layout.size(); i-- > 0;) {
                    const auto& p = out_layout[i];
                    if (!qpad.overlaps(p.aabb)) continue;
                    const auto& tP = specs[static_cast<size_t>(p.type_idx)].tmpl;
                    auto r = eval_piece_pair(q, tQ, p, tP, G_SAFE, false);
                    if (r.intersecting || r.max_phi > 0.0) return true;
                }
            }
            return false;
        };

        double hi = cur_max_x + G_SAFE + 1e-4;
        if (hi + tpl_L > L_virt + 1e-6) {
            double max_dx = L_virt - tpl_L;
            if (max_dx < prev_dx || collides_at(max_dx)) return false;
            hi = max_dx;
        }
        double lo = prev_dx;
        for (int it = 0; it < 12; ++it) {
            double mid = 0.5 * (lo + hi);
            if (collides_at(mid)) lo = mid;
            else hi = mid;
        }
        if (collides_at(hi)) return false;
        for (auto& q : trial) {
            if (q.aabb.max_x > cur_max_x) cur_max_x = q.aabb.max_x;
            out_layout.push_back(std::move(q));
        }
        prev_dx = hi;
        return cur_max_x <= L_virt + 1e-6;
    };

    for (int m = 0; m < q_tiles; ++m) {
        const auto& tpl = (alternate_180 && (m & 1)) ? main_tile.rot180 : main_tile.base;
        if (!append_tile(tpl, main_tile.tile_L)) return false;
    }
    for (int r = 0; r < rem_sets; ++r) {
        bool use_flip = alternate_180 && !rem1_tile->rot180.empty() && ((q_tiles + r) & 1);
        const auto& tpl = use_flip ? rem1_tile->rot180 : rem1_tile->base;
        if (!append_tile(tpl, rem1_tile->tile_L)) return false;
    }
    return true;
}

static void perturb_layout_for_restart(
    std::vector<PlacedPiece>& layout,
    const std::vector<RawPieceSpec>& specs,
    const std::string& angle_mode,
    double L_lim,
    double W,
    std::mt19937_64& rng,
    double intensity
) {
    const int N = static_cast<int>(layout.size());
    if (N == 0) return;
    int k_pick = std::clamp(N / 5, 4, std::min(N, 24));
    std::uniform_int_distribution<int> pick_dist(0, N - 1);
    std::uniform_real_distribution<double> xy_dist(-intensity, intensity);
    std::uniform_real_distribution<double> rot_prob(0.0, 1.0);
    std::uniform_real_distribution<double> rot_small(-0.08, 0.08);

    for (int k = 0; k < k_pick; ++k) {
        int idx = pick_dist(rng);
        PlacedPiece& p = layout[static_cast<size_t>(idx)];
        const auto& sp = specs[static_cast<size_t>(p.type_idx)];
        const auto& tmpl = sp.tmpl;

        if (!sp.is_circle && rot_prob(rng) < 0.25) {
            double dth = 0.0;
            if (angle_mode == "free") dth = rot_small(rng);
            else if (angle_mode == "90") dth = ((rng() & 1ULL) ? 0.5 * PI : -0.5 * PI);
            else if (angle_mode == "180") dth = PI;
            if (std::abs(dth) > 1e-9) {
                Vec2 old_c{0.5 * (p.aabb.min_x + p.aabb.max_x), 0.5 * (p.aabb.min_y + p.aabb.max_y)};
                p.theta += dth;
                update_placed_piece(p, tmpl);
                Vec2 new_c{0.5 * (p.aabb.min_x + p.aabb.max_x), 0.5 * (p.aabb.min_y + p.aabb.max_y)};
                translate_placed_piece(p, tmpl, old_c.x - new_c.x, old_c.y - new_c.y);
            }
        }
        translate_placed_piece(p, tmpl, xy_dist(rng) - 0.25 * intensity, xy_dist(rng));
        clamp_piece_to_strip(p, tmpl, L_lim, W);
    }
}

int main(int argc, char** argv) {
    std::string input_path, output_path;
    std::string mode = "gls";
    std::string angle_mode = "free";
    std::string out_format = "internal";
    double time_limit = 15.0;
    double delta_proxy = 0.25;
    uint64_t seed = 2026;
    int threads = 1;
    int ub_exact = -1;

    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--input" && i + 1 < argc) input_path = argv[++i];
        else if (a == "--output" && i + 1 < argc) output_path = argv[++i];
        else if (a == "--mode" && i + 1 < argc) mode = argv[++i];
        else if (a == "--angle-mode" && i + 1 < argc) angle_mode = argv[++i];
        else if (a == "--out-format" && i + 1 < argc) out_format = argv[++i];
        else if (a == "--time-limit" && i + 1 < argc) time_limit = std::stod(argv[++i]);
        else if (a == "--delta-proxy" && i + 1 < argc) delta_proxy = std::stod(argv[++i]);
        else if (a == "--seed" && i + 1 < argc) seed = std::stoull(argv[++i]);
        else if (a == "--threads" && i + 1 < argc) threads = std::stoi(argv[++i]);
        else if (a == "--ub-exact" && i + 1 < argc) ub_exact = std::stoi(argv[++i]);
    }
    if (threads <= 0) {
        #ifdef _OPENMP
        threads = std::max(1, omp_get_max_threads());
        #else
        threads = 1;
        #endif
    }
    if (input_path.empty() || output_path.empty()) {
        std::cerr << "Usage: gate3_compactor --input <in.json> --output <out.json> "
                     "[--mode portfolio|gls] [--angle-mode free|90|180] "
                     "[--out-format internal|official] [--time-limit 15.0] [--threads 1] [--ub-exact -1]\n";
        return 1;
    }

    auto t0 = std::chrono::steady_clock::now();
    // Reserve ample margin for final exact verification and JSON serialization on large 256-vert layouts.
    double end_margin = (time_limit >= 30.0) ? 0.85 : ((time_limit >= 10.0) ? 0.35 : 0.18);
    auto global_deadline = t0 + std::chrono::duration_cast<std::chrono::steady_clock::duration>(
        std::chrono::duration<double>(std::max(0.4, time_limit - end_margin))
    );

    std::ifstream in(input_path);
    if (!in) {
        std::cerr << "Cannot open input: " << input_path << "\n";
        return 1;
    }
    json jin;
    in >> jin;

    SeederModel model;
    model.L = jin.value("L", 6000.0);
    model.W = jin.value("W", 1500.0);

    double total_set_area = 0.0;
    double total_set_kerf_est = 0.0;
    uint32_t max_parts_any = 1;

    for (const auto& jp : jin.at("pieces")) {
        RawPieceSpec sp;
        sp.id = jp.at("id").get<std::string>();
        sp.quantity = jp.value("quantity", 1);
        if (jp.contains("radius")) {
            sp.is_circle = true;
            sp.radius = jp.at("radius").get<double>();
            sp.tmpl = build_piece_template(sp.id, sp.quantity, true, sp.radius, {}, 0.1, delta_proxy);
            sp.perimeter = 2.0 * PI * sp.radius;
            sp.obbox_angle = 0.0;
            sp.obbox_w = 2.0 * sp.radius;
            sp.obbox_h = 2.0 * sp.radius;
            sp.obbox_eff = PI / 4.0;
        } else {
            sp.is_circle = false;
            for (const auto& v : jp.at("vertices")) {
                sp.raw_verts.push_back({v[0].get<double>(), v[1].get<double>()});
            }
            double eff_delta = (sp.raw_verts.size() >= 120) ? std::max(delta_proxy, 0.6) : delta_proxy;
            sp.tmpl = build_piece_template(sp.id, sp.quantity, false, 0.0, sp.raw_verts, 0.1, eff_delta);
            sp.perimeter = compute_perimeter(sp.tmpl.orig_verts);
            double ob_area = 1.0;
            sp.obbox_angle = compute_obbox_metrics(sp.tmpl.orig_verts, sp.obbox_w, sp.obbox_h, ob_area);
            sp.obbox_eff = sp.tmpl.area / ob_area;
        }
        if (sp.tmpl.num_parts > max_parts_any) max_parts_any = sp.tmpl.num_parts;
        sp.difficulty = sp.tmpl.area * (1.0 + 0.10 * static_cast<double>(sp.tmpl.num_parts));
        if (sp.tmpl.area > model.max_type_area) model.max_type_area = sp.tmpl.area;
        total_set_area += sp.tmpl.area * sp.quantity;
        total_set_kerf_est += (sp.tmpl.area + 0.5 * sp.perimeter + 0.25 * PI) * sp.quantity;
        model.specs.push_back(std::move(sp));
    }

    const int n_ub = static_cast<int>(std::floor((model.L * model.W) / std::max(1.0, total_set_area)));
    const int n_ub_kerf = static_cast<int>(std::floor(((model.L + 1.0) * (model.W + 1.0)) / std::max(1.0, total_set_kerf_est)));
    const int n_ub_stop = (ub_exact > 0) ? ub_exact : n_ub;

    model.rot_bank.resize(model.specs.size());
    for (size_t i = 0; i < model.specs.size(); ++i) {
        auto angs = build_angle_list(angle_mode, model.specs[i].is_circle, model.specs[i].obbox_angle);
        for (double th : angs) {
            model.rot_bank[i].push_back(build_rotated_template(model.specs[i].tmpl, th));
        }
    }

    std::mt19937_64 rng(seed);
    const double L_virt = 1.55 * model.L;
    model.precompute_pairs();
    auto portfolio = build_portfolio_orders(model.specs, rng);
    SeederWorkspace main_ws(model, L_virt);

    int best_n = 0;
    std::vector<PlacedPiece> best_layout;
    int n_after_portfolio = 0;
    int gls_gains = 0;
    bool timed_out = false;

    double last_L_used_seed = 0.0;
    double last_gls_final_L = 0.0;
    uint64_t total_gls_evals = 0;
    uint64_t total_gls_sweeps = 0;
    uint64_t total_gls_evacs = 0;
    uint64_t total_gls_restarts = 0;
    int last_gls_edges = 0;
    int total_seeds_tried = 0;
    double seed_time_spent = 0.0;
    double unb_time_spent = 0.0;
    double gls_time_spent = 0.0;
    std::string best_port_order;
    std::string best_unb_order;

    double seed_cap = (max_parts_any >= 20) ? 5.5 : 3.6;
    double seed_frac = (max_parts_any >= 20) ? 0.52 : 0.36;
    double seed_budget = (mode == "portfolio") ? std::max(0.6, time_limit - end_margin) : std::min(seed_cap, time_limit * seed_frac);
    auto seed_deadline = t0 + std::chrono::duration_cast<std::chrono::steady_clock::duration>(
        std::chrono::duration<double>(std::max(0.6, seed_budget))
    );

    auto t_seed0 = std::chrono::steady_clock::now();
    if (n_ub_stop > 0) {
        for (size_t bi = 0; bi < std::min<size_t>(2, portfolio.size()); ++bi) {
            if (best_n >= n_ub_stop || std::chrono::steady_clock::now() >= seed_deadline) break;
            const auto& pb = portfolio[bi];
            int lo = best_n, hi = n_ub_stop;
            bool first_probe = (bi == 0);
            while (lo < hi && std::chrono::steady_clock::now() < seed_deadline) {
                int mid = (first_probe && n_ub_stop >= 4)
                    ? std::clamp(static_cast<int>(std::round(0.70 * n_ub_stop)), lo + 1, n_ub_stop)
                    : (lo + hi + 1) / 2;
                first_probe = false;
                bool p_to = false;
                if (main_ws.try_pack_n(mid, model.L, pb.order, pb.max_rots, pb.pair_mode, pb.use_void_fill, pb.min_right_edge, pb.prefer_right_y, pb.use_ldl, pb.batch_sets, pb.orient_mode, seed_deadline, p_to)) {
                    auto cand = main_ws.export_placed_pieces();
                    if (verify_layout_exact(cand, model.specs, model.L, model.W, G_SAFE, mid)) {
                        best_n = mid;
                        best_layout = std::move(cand);
                        best_port_order = pb.name;
                        lo = mid;
                    } else {
                        hi = mid - 1;
                    }
                } else {
                    if (p_to) break;
                    hi = mid - 1;
                }
            }
        }

        if (threads <= 1) {
            for (size_t oi = 2; oi < portfolio.size(); ++oi) {
                if (best_n >= n_ub_stop || std::chrono::steady_clock::now() >= seed_deadline) break;
                const auto& po = portfolio[oi];
                while (best_n < n_ub_stop && std::chrono::steady_clock::now() < seed_deadline) {
                    bool p_to = false;
                    if (main_ws.try_pack_n(best_n + 1, model.L, po.order, po.max_rots, po.pair_mode, po.use_void_fill, po.min_right_edge, po.prefer_right_y, po.use_ldl, po.batch_sets, po.orient_mode, seed_deadline, p_to)) {
                        auto cand = main_ws.export_placed_pieces();
                        if (verify_layout_exact(cand, model.specs, model.L, model.W, G_SAFE, best_n + 1)) {
                            best_n += 1;
                            best_layout = std::move(cand);
                            best_port_order = po.name;
                        } else {
                            break;
                        }
                    } else {
                        break;
                    }
                }
            }
        } else {
            std::atomic<size_t> next_port_oi{2};
            std::atomic<int> shared_best_n{best_n};
            std::mutex port_mu;
            int p_threads = std::min<int>(threads, std::max(1, static_cast<int>(portfolio.size()) - 2));
            #ifdef _OPENMP
            #pragma omp parallel num_threads(p_threads)
            #endif
            {
                SeederWorkspace local_ws(model, L_virt);
                while (shared_best_n.load(std::memory_order_relaxed) < n_ub_stop &&
                       std::chrono::steady_clock::now() < seed_deadline) {
                    size_t oi = next_port_oi.fetch_add(1, std::memory_order_relaxed);
                    if (oi >= portfolio.size()) break;
                    const auto& po = portfolio[oi];
                    while (std::chrono::steady_clock::now() < seed_deadline) {
                        int try_n = shared_best_n.load(std::memory_order_relaxed) + 1;
                        if (try_n > n_ub_stop) break;
                        bool p_to = false;
                        if (local_ws.try_pack_n(try_n, model.L, po.order, po.max_rots, po.pair_mode, po.use_void_fill, po.min_right_edge, po.prefer_right_y, po.use_ldl, po.batch_sets, po.orient_mode, seed_deadline, p_to)) {
                            auto cand = local_ws.export_placed_pieces();
                            if (verify_layout_exact(cand, model.specs, model.L, model.W, G_SAFE, try_n)) {
                                std::lock_guard<std::mutex> lk(port_mu);
                                if (try_n > best_n) {
                                    best_n = try_n;
                                    best_layout = std::move(cand);
                                    best_port_order = po.name;
                                    shared_best_n.store(best_n, std::memory_order_relaxed);
                                }
                            } else {
                                break;
                            }
                        } else {
                            break;
                        }
                    }
                }
            }
        }
    }
    seed_time_spent = std::chrono::duration<double>(std::chrono::steady_clock::now() - t_seed0).count();
    n_after_portfolio = best_n;

    if (mode == "gls" && best_n < n_ub_stop) {
        const size_t max_seed_pool = static_cast<size_t>(std::clamp(std::max(8, threads * 2), 8, 12));

        // Precompute orthogonal mini-GLS compacted tiles (k=1..4) once per file in parallel (~0.3s@15s, ~1.0s@90s+).
        std::vector<CompactTile> base_tiles;
        if (n_ub_stop >= 4 && time_limit >= 10.0) {
            struct TileTask {
                int k;
                bool ldl;
                double ms;
                std::string tag;
            };
            double scale_ms = (time_limit >= 30.0) ? 1.0 : 0.28;
            std::vector<TileTask> ttasks;
            ttasks.push_back({1, true,  350.0 * scale_ms, "t1_ldl"});
            ttasks.push_back({2, true,  650.0 * scale_ms, "t2_ldl"});
            if (n_ub_stop >= 6) ttasks.push_back({3, true, 850.0 * scale_ms, "t3_ldl"});
            else ttasks.push_back({1, false, 300.0 * scale_ms, "t1_noldl"});
            if (n_ub_stop >= 12) ttasks.push_back({4, true, 950.0 * scale_ms, "t4_ldl"});
            else ttasks.push_back({2, false, 550.0 * scale_ms, "t2_noldl"});

            std::vector<CompactTile> built_tiles(ttasks.size());
            int tile_threads = std::min<int>(std::max(1, threads), static_cast<int>(ttasks.size()));
            #ifdef _OPENMP
            #pragma omp parallel num_threads(tile_threads) if(tile_threads > 1)
            #endif
            {
                SeederWorkspace local_ws(model, L_virt);
                std::atomic<bool> local_stop{false};
                GLSCompactor mini_comp(model.specs, angle_mode, model.W, model.max_type_area, seed ^ 0xA5A5A5A5ULL, &local_stop);
                #ifdef _OPENMP
                #pragma omp for schedule(dynamic, 1)
                #endif
                for (int ti = 0; ti < static_cast<int>(ttasks.size()); ++ti) {
                    const auto& tt = ttasks[static_cast<size_t>(ti)];
                    if (std::chrono::steady_clock::now() >= global_deadline) continue;
                    double best_kL = std::numeric_limits<double>::infinity();
                    std::vector<PlacedPiece> best_klay;
                    auto pack_dl = std::min(global_deadline,
                        std::chrono::steady_clock::now() + std::chrono::milliseconds((time_limit >= 30.0) ? 300 : 140));
                    int tried = 0;
                    for (size_t oi = 0; oi < portfolio.size() && tried < 10; ++oi) {
                        const auto& po = portfolio[oi];
                        if (po.use_ldl != tt.ldl || po.batch_sets > 0) continue;
                        ++tried;
                        bool p_to = false;
                        if (local_ws.try_pack_n(tt.k, L_virt, po.order, po.max_rots, po.pair_mode, po.use_void_fill, po.min_right_edge, po.prefer_right_y, po.use_ldl, 0, po.orient_mode, pack_dl, p_to)) {
                            auto cand = local_ws.export_placed_pieces();
                            gravity_slide_zero_overlap(cand, model.specs, L_virt, model.W, 2, pack_dl);
                            double lu = layout_L_used(cand);
                            if (lu < best_kL) {
                                best_kL = lu;
                                best_klay = std::move(cand);
                            }
                        }
                    }
                    if (!best_klay.empty()) {
                        double ideal_L = std::max(1.0, (total_set_kerf_est * static_cast<double>(tt.k)) / model.W);
                        auto gls_dl = std::min(global_deadline,
                            std::chrono::steady_clock::now() + std::chrono::milliseconds(static_cast<int>(tt.ms)));
                        mini_comp.rng.seed(seed ^ (0x9e3779b97f4a7c15ULL * static_cast<uint64_t>(ti + 11)));
                        mini_comp.compact_to_target(best_klay, ideal_L, tt.k, gls_dl, gls_dl);
                        auto compacted = !mini_comp.best_feasible_layout.empty() ? mini_comp.best_feasible_layout : best_klay;
                        CompactTile ct;
                        ct.k_sets = tt.k;
                        ct.used_ldl = tt.ldl;
                        ct.name = tt.tag;
                        ct.base = std::move(compacted);
                        if (normalize_and_flip_tile(ct.base, model.specs, model.W, tt.k, ct.tile_L, ct.rot180)) {
                            built_tiles[static_cast<size_t>(ti)] = std::move(ct);
                        }
                    }
                }
            }
            for (auto& ct : built_tiles) {
                if (ct.k_sets > 0 && !ct.base.empty()) base_tiles.push_back(std::move(ct));
            }
        }
        const CompactTile* best_rem1 = nullptr;
        for (const auto& ct : base_tiles) {
            if (ct.k_sets == 1 && (!best_rem1 || ct.tile_L < best_rem1->tile_L)) best_rem1 = &ct;
        }

        while (best_n < n_ub_stop && std::chrono::steady_clock::now() < global_deadline) {
            int target_n = best_n + 1;
            double rem = std::chrono::duration<double>(global_deadline - std::chrono::steady_clock::now()).count();
            if (rem <= 0.25) {
                timed_out = true;
                break;
            }

            auto tu0 = std::chrono::steady_clock::now();
            double unb_cap = (time_limit >= 30.0) ? 6.0 : ((threads > 1) ? 2.4 : 2.5);
            double unb_budget = std::min(unb_cap, std::max(std::min(rem * 0.45, 1.2), rem * ((time_limit >= 30.0) ? 0.14 : 0.20)));
            auto unb_deadline = tu0 +
                std::chrono::duration_cast<std::chrono::steady_clock::duration>(
                    std::chrono::duration<double>(unb_budget)
                );

            std::vector<SeedCandidate> raw_cands(portfolio.size());
            std::atomic<bool> immediate_found{false};
            int immediate_idx = -1;

            if (threads <= 1) {
                for (size_t oi = 0; oi < portfolio.size(); ++oi) {
                    if (std::chrono::steady_clock::now() >= unb_deadline) break;
                    const auto& po = portfolio[oi];
                    bool p_to = false;
                    if (main_ws.try_pack_n(target_n, L_virt, po.order, po.max_rots, po.pair_mode, po.use_void_fill, po.min_right_edge, po.prefer_right_y, po.use_ldl, po.batch_sets, po.orient_mode, unb_deadline, p_to)) {
                        auto cand = main_ws.export_placed_pieces();
                        gravity_slide_zero_overlap(cand, model.specs, L_virt, model.W, 2, unb_deadline);
                        double lu = layout_L_used(cand);
                        raw_cands[oi] = {lu, po.name, po.use_ldl, portfolio_family_key(po), std::move(cand)};
                        if (lu <= model.L + 1e-7 &&
                            verify_layout_exact(raw_cands[oi].layout, model.specs, model.L, model.W, G_SAFE, target_n)) {
                            immediate_found.store(true, std::memory_order_relaxed);
                            immediate_idx = static_cast<int>(oi);
                            break;
                        }
                    }
                }
            } else {
                std::atomic<size_t> next_oi{0};
                int seed_threads = std::min<int>(threads, static_cast<int>(portfolio.size()));
                #ifdef _OPENMP
                #pragma omp parallel num_threads(seed_threads)
                #endif
                {
                    SeederWorkspace local_ws(model, L_virt);
                    while (!immediate_found.load(std::memory_order_relaxed) &&
                           std::chrono::steady_clock::now() < unb_deadline) {
                        size_t oi = next_oi.fetch_add(1, std::memory_order_relaxed);
                        if (oi >= portfolio.size()) break;
                        const auto& po = portfolio[oi];
                        bool p_to = false;
                        if (local_ws.try_pack_n(target_n, L_virt, po.order, po.max_rots, po.pair_mode, po.use_void_fill, po.min_right_edge, po.prefer_right_y, po.use_ldl, po.batch_sets, po.orient_mode, unb_deadline, p_to)) {
                            auto cand = local_ws.export_placed_pieces();
                            gravity_slide_zero_overlap(cand, model.specs, L_virt, model.W, 2, unb_deadline);
                            double lu = layout_L_used(cand);
                            raw_cands[oi] = {lu, po.name, po.use_ldl, portfolio_family_key(po), std::move(cand)};
                            if (lu <= model.L + 1e-7 &&
                                verify_layout_exact(raw_cands[oi].layout, model.specs, model.L, model.W, G_SAFE, target_n)) {
                                bool expected = false;
                                if (immediate_found.compare_exchange_strong(expected, true)) {
                                    immediate_idx = static_cast<int>(oi);
                                }
                                break;
                            }
                        }
                    }
                }
            }

            // Evo-Portfolio: mutate up to 4 structurally distinct top families (avoid single-family Evo clones).
            if (immediate_idx < 0 && model.specs.size() >= 3 &&
                std::chrono::steady_clock::now() + std::chrono::milliseconds(250) < unb_deadline) {
                std::vector<std::pair<double, size_t>> base_ranked;
                base_ranked.reserve(portfolio.size());
                for (size_t oi = 0; oi < portfolio.size(); ++oi) {
                    if (std::isfinite(raw_cands[oi].L_used) && !raw_cands[oi].layout.empty()) {
                        base_ranked.push_back({raw_cands[oi].L_used, oi});
                    }
                }
                std::sort(base_ranked.begin(), base_ranked.end());

                std::vector<size_t> parent_ois;
                std::vector<int> seen_fams;
                for (const auto& pr : base_ranked) {
                    int fam = raw_cands[pr.second].family;
                    if (std::find(seen_fams.begin(), seen_fams.end(), fam) == seen_fams.end()) {
                        parent_ois.push_back(pr.second);
                        seen_fams.push_back(fam);
                        if (parent_ois.size() >= 4) break;
                    }
                }
                for (const auto& pr : base_ranked) {
                    if (parent_ois.size() >= 4) break;
                    if (std::find(parent_ois.begin(), parent_ois.end(), pr.second) == parent_ois.end()) {
                        parent_ois.push_back(pr.second);
                    }
                }

                size_t n_parents = parent_ois.size();
                size_t n_evo = (time_limit >= 30.0) ? 48 : 12;
                if (n_parents > 0) {
                    std::vector<PortfolioOrder> evo_orders;
                    evo_orders.reserve(n_evo);
                    std::mt19937_64 evo_rng(seed ^ (0x517cc1b727220a95ULL * static_cast<uint64_t>(target_n + 17)));
                    const int T_sp = static_cast<int>(model.specs.size());
                    for (size_t ei = 0; ei < n_evo; ++ei) {
                        PortfolioOrder child = portfolio[parent_ois[ei % n_parents]];
                        child.name = "evo_" + std::to_string(ei);
                        int n_swaps = 1 + static_cast<int>(evo_rng() % 3);
                        for (int sw = 0; sw < n_swaps; ++sw) {
                            int span = std::min(T_sp - 1, std::max(2, T_sp / 2 + 2));
                            int a = static_cast<int>(evo_rng() % static_cast<uint64_t>(span));
                            int b = std::min(T_sp - 1, a + 1 + static_cast<int>(evo_rng() % 2));
                            std::swap(child.order[static_cast<size_t>(a)], child.order[static_cast<size_t>(b)]);
                        }
                        uint64_t fl = evo_rng() % 10;
                        if (fl == 0) child.use_ldl = !child.use_ldl;
                        else if (fl == 1) child.min_right_edge = !child.min_right_edge;
                        else if (fl == 2) child.orient_mode = static_cast<int>(evo_rng() % 3);
                        else if (fl == 3) child.pair_mode = static_cast<int>(evo_rng() % 3);
                        else if (fl == 4) child.prefer_right_y = !child.prefer_right_y;
                        evo_orders.push_back(std::move(child));
                    }

                    const size_t base_sz = raw_cands.size();
                    raw_cands.resize(base_sz + n_evo);
                    std::atomic<size_t> next_ei{0};
                    int evo_threads = std::min<int>(threads, static_cast<int>(n_evo));
                    #ifdef _OPENMP
                    #pragma omp parallel num_threads(evo_threads) if(evo_threads > 1)
                    #endif
                    {
                        SeederWorkspace local_ws(model, L_virt);
                        while (!immediate_found.load(std::memory_order_relaxed) &&
                               std::chrono::steady_clock::now() < unb_deadline) {
                            size_t ei = next_ei.fetch_add(1, std::memory_order_relaxed);
                            if (ei >= n_evo) break;
                            const auto& po = evo_orders[ei];
                            bool p_to = false;
                            if (local_ws.try_pack_n(target_n, L_virt, po.order, po.max_rots, po.pair_mode, po.use_void_fill, po.min_right_edge, po.prefer_right_y, po.use_ldl, po.batch_sets, po.orient_mode, unb_deadline, p_to)) {
                                auto cand = local_ws.export_placed_pieces();
                                gravity_slide_zero_overlap(cand, model.specs, L_virt, model.W, 2, unb_deadline);
                                double lu = layout_L_used(cand);
                                raw_cands[base_sz + ei] = {lu, po.name, po.use_ldl, portfolio_family_key(po), std::move(cand)};
                                if (lu <= model.L + 1e-7 &&
                                    verify_layout_exact(raw_cands[base_sz + ei].layout, model.specs, model.L, model.W, G_SAFE, target_n)) {
                                    bool expected = false;
                                    if (immediate_found.compare_exchange_strong(expected, true)) {
                                        immediate_idx = static_cast<int>(base_sz + ei);
                                    }
                                    break;
                                }
                            }
                        }
                    }
                }
            }

            // Orthogonal Periodic k-Set Tiling candidates (pure translation & 180-deg alternating)
            if (immediate_idx < 0 && !base_tiles.empty() && target_n >= 4 &&
                std::chrono::steady_clock::now() < global_deadline) {
                auto tile_dl = std::min(global_deadline,
                    std::chrono::steady_clock::now() + std::chrono::milliseconds(350));
                for (const auto& ct : base_tiles) {
                    if (immediate_idx >= 0 || std::chrono::steady_clock::now() >= tile_dl) break;
                    if (ct.k_sets > target_n) continue;
                    for (int alt = 0; alt < 2; ++alt) {
                        std::vector<PlacedPiece> tiled;
                        if (!assemble_periodic_tiling(ct, best_rem1, target_n, alt == 1, model.specs, L_virt, tiled)) continue;
                        gravity_slide_zero_overlap(tiled, model.specs, L_virt, model.W, 2, tile_dl);
                        double lu = layout_L_used(tiled);
                        std::string tname = (alt ? "tile_alt_" : "tile_") + ct.name;
                        int tfam = alt ? 100 : 99;
                        raw_cands.push_back({lu, tname, ct.used_ldl, tfam, std::move(tiled)});
                        if (lu <= model.L + 1e-7 &&
                            verify_layout_exact(raw_cands.back().layout, model.specs, model.L, model.W, G_SAFE, target_n)) {
                            immediate_idx = static_cast<int>(raw_cands.size() - 1);
                            break;
                        }
                    }
                }
            }

            unb_time_spent += std::chrono::duration<double>(std::chrono::steady_clock::now() - tu0).count();

            if (immediate_idx >= 0) {
                best_n = target_n;
                best_unb_order = raw_cands[static_cast<size_t>(immediate_idx)].name;
                best_layout = std::move(raw_cands[static_cast<size_t>(immediate_idx)].layout);
                ++gls_gains;
                continue;
            }

            std::vector<SeedCandidate> sorted_cands;
            sorted_cands.reserve(raw_cands.size());
            for (auto& sc : raw_cands) {
                if (std::isfinite(sc.L_used) && !sc.layout.empty()) {
                    sorted_cands.push_back(std::move(sc));
                }
            }
            if (sorted_cands.empty()) break;

            std::sort(sorted_cands.begin(), sorted_cands.end(), [](const SeedCandidate& a, const SeedCandidate& b) {
                return a.L_used < b.L_used;
            });

            const double best_L_any = sorted_cands.front().L_used;
            last_L_used_seed = best_L_any;
            best_unb_order = sorted_cands.front().name;

            // Family-diverse seed pool: pick best representative per structural family first,
            // then backfill (max 2 per family), guaranteeing non-LDL representation with generous slack (+450 mm).
            std::vector<SeedCandidate> active_seeds;
            active_seeds.reserve(max_seed_pool);
            std::vector<uint8_t> sc_used(sorted_cands.size(), 0);
            std::unordered_map<int, int> fam_cnt;
            bool have_ldl = false, have_noldl = false;

            for (size_t i = 0; i < sorted_cands.size() && active_seeds.size() < max_seed_pool; ++i) {
                auto& sc = sorted_cands[i];
                double slack_cap = sc.used_ldl ? 320.0 : 450.0;
                if (sc.L_used > 1.25 * model.L || sc.L_used > best_L_any + slack_cap) continue;
                if (fam_cnt[sc.family] >= 1) continue;
                fam_cnt[sc.family] += 1;
                if (sc.used_ldl) have_ldl = true;
                else have_noldl = true;
                sc_used[i] = 1;
                active_seeds.push_back(std::move(sc));
            }
            for (size_t i = 0; i < sorted_cands.size() && active_seeds.size() < max_seed_pool; ++i) {
                if (sc_used[i]) continue;
                auto& sc = sorted_cands[i];
                if (sc.L_used > 1.25 * model.L || sc.L_used > best_L_any + 300.0) continue;
                if (fam_cnt[sc.family] >= 2) continue;
                bool dup = false;
                for (const auto& ex : active_seeds) {
                    if (std::abs(ex.L_used - sc.L_used) < 3.0 && ex.family == sc.family) {
                        dup = true;
                        break;
                    }
                }
                if (dup) continue;
                fam_cnt[sc.family] += 1;
                if (sc.used_ldl) have_ldl = true;
                else have_noldl = true;
                sc_used[i] = 1;
                active_seeds.push_back(std::move(sc));
            }
            if (!active_seeds.empty() && (!have_ldl || !have_noldl)) {
                for (size_t i = 0; i < sorted_cands.size(); ++i) {
                    if (sc_used[i]) continue;
                    auto& sc = sorted_cands[i];
                    if (sc.L_used > 1.25 * model.L || sc.L_used > best_L_any + 450.0) continue;
                    if ((!have_ldl && sc.used_ldl) || (!have_noldl && !sc.used_ldl)) {
                        if (active_seeds.size() < max_seed_pool) active_seeds.push_back(std::move(sc));
                        else active_seeds.back() = std::move(sc);
                        break;
                    }
                }
            }

            if (active_seeds.empty()) {
                last_gls_final_L = best_L_any;
                break;
            }

            // Reorder so initial worker threads get maximally diverse structural families (incl. both LDL and non-LDL).
            std::vector<SeedCandidate> ordered_seeds;
            ordered_seeds.reserve(active_seeds.size());
            std::vector<uint8_t> taken(active_seeds.size(), 0);
            std::vector<int> picked_fams;
            ordered_seeds.push_back(std::move(active_seeds[0]));
            taken[0] = 1;
            picked_fams.push_back(ordered_seeds[0].family);

            if (threads > 1) {
                // Slot 1: opposite LDL polarity (prefers distinct family too)
                for (size_t i = 1; i < active_seeds.size(); ++i) {
                    if (active_seeds[i].used_ldl != ordered_seeds[0].used_ldl) {
                        picked_fams.push_back(active_seeds[i].family);
                        ordered_seeds.push_back(std::move(active_seeds[i]));
                        taken[i] = 1;
                        break;
                    }
                }
                // Remaining initial worker slots: pick distinct structural families before duplicates
                for (int slot = static_cast<int>(ordered_seeds.size()); slot < threads; ++slot) {
                    for (size_t i = 1; i < active_seeds.size(); ++i) {
                        if (taken[i]) continue;
                        if (std::find(picked_fams.begin(), picked_fams.end(), active_seeds[i].family) == picked_fams.end()) {
                            picked_fams.push_back(active_seeds[i].family);
                            ordered_seeds.push_back(std::move(active_seeds[i]));
                            taken[i] = 1;
                            break;
                        }
                    }
                }
            }
            for (size_t i = 0; i < active_seeds.size(); ++i) {
                if (!taken[i]) ordered_seeds.push_back(std::move(active_seeds[i]));
            }

            const int num_workers = std::max(1, threads);
            struct WorkerOutcome {
                bool ok = false;
                double best_L = std::numeric_limits<double>::infinity();
                int best_edges = 0;
                uint64_t evals = 0;
                uint64_t sweeps = 0;
                uint64_t evacs = 0;
                uint64_t attempts = 0;
                uint64_t restarts = 0;
                std::vector<PlacedPiece> layout;
                std::vector<PlacedPiece> best_partial;
            };
            std::vector<WorkerOutcome> outcomes(static_cast<size_t>(num_workers));
            std::atomic<bool> solved{false};
            std::atomic<size_t> next_untried{std::min<size_t>(ordered_seeds.size(), static_cast<size_t>(num_workers))};
            struct SharedElite {
                std::mutex mu;
                double best_L = std::numeric_limits<double>::infinity();
                std::vector<PlacedPiece> layout;
            } shared_elite;

            auto tg0 = std::chrono::steady_clock::now();

            #ifdef _OPENMP
            #pragma omp parallel num_threads(num_workers) if(num_workers > 1)
            #endif
            {
                #ifdef _OPENMP
                int tid = omp_get_thread_num();
                #else
                int tid = 0;
                #endif

                GLSCompactor compactor(model.specs, angle_mode, model.W, model.max_type_area, seed, &solved);
                double local_best_L = std::numeric_limits<double>::infinity();
                int local_best_edges = 0;
                std::vector<PlacedPiece> local_best_partial;
                uint64_t local_attempts = 0;
                uint64_t local_restarts = 0;

                while (!solved.load(std::memory_order_relaxed)) {
                    auto now = std::chrono::steady_clock::now();
                    if (now >= global_deadline) break;
                    double rem_now = std::chrono::duration<double>(global_deadline - now).count();
                    if (rem_now <= 0.12) break;

                    uint64_t job_rng = seed ^ (0x9e3779b97f4a7c15ULL *
                        static_cast<uint64_t>(target_n * 131 + tid * 977 + static_cast<int>(local_attempts) * 37 + 1));
                    compactor.rng.seed(job_rng);

                    std::vector<PlacedPiece> cand_layout;
                    bool is_untried_seed = false;
                    if (local_attempts == 0) {
                        cand_layout = ordered_seeds[static_cast<size_t>(tid) % ordered_seeds.size()].layout;
                        is_untried_seed = true;
                    } else {
                        ++local_restarts;
                        size_t sidx = next_untried.fetch_add(1, std::memory_order_relaxed);
                        if (sidx < ordered_seeds.size()) {
                            cand_layout = ordered_seeds[sidx].layout;
                            is_untried_seed = true;
                        } else {
                            bool pulled_shared = false;
                            if ((local_restarts % 3) != 0) {
                                std::lock_guard<std::mutex> lk(shared_elite.mu);
                                if (!shared_elite.layout.empty() &&
                                    (local_best_partial.empty() || shared_elite.best_L < local_best_L - 2.0)) {
                                    cand_layout = shared_elite.layout;
                                    pulled_shared = true;
                                }
                            }
                            if (!pulled_shared) {
                                bool use_partial = !local_best_partial.empty() && ((local_restarts % 4) != 0);
                                cand_layout = use_partial
                                    ? local_best_partial
                                    : ordered_seeds[(static_cast<size_t>(tid) + local_restarts) % ordered_seeds.size()].layout;
                            }
                            double cand_L = layout_L_used(cand_layout);
                            double shake = (cand_L - model.L <= 45.0)
                                ? (8.0 + 5.0 * static_cast<double>(local_restarts % 3))
                                : (18.0 + 8.0 * static_cast<double>(local_restarts % 3));
                            double shake_L = std::max(model.L + 24.0, cand_L);
                            perturb_layout_for_restart(cand_layout, model.specs, angle_mode, shake_L, model.W, compactor.rng, shake);
                        }
                    }

                    // Give untried seeds a soft slice when backup seeds still wait, extending automatically if progressing.
                    bool has_waiting_seeds = (local_attempts == 0 && ordered_seeds.size() > static_cast<size_t>(num_workers));
                    double slice_sec = has_waiting_seeds ? std::max(4.5, rem_now * 0.55) : rem_now;
                    auto soft_dl = std::min(global_deadline, now +
                        std::chrono::duration_cast<std::chrono::steady_clock::duration>(std::chrono::duration<double>(slice_sec)));

                    bool ok = compactor.compact_to_target(cand_layout, model.L, target_n, soft_dl, global_deadline);
                    ++local_attempts;

                    if (ok) {
                        bool expected = false;
                        if (solved.compare_exchange_strong(expected, true)) {
                            outcomes[static_cast<size_t>(tid)].ok = true;
                            outcomes[static_cast<size_t>(tid)].layout = std::move(cand_layout);
                        }
                        break;
                    }

                    if (compactor.final_L_achieved < local_best_L) {
                        local_best_L = compactor.final_L_achieved;
                        local_best_edges = compactor.final_edges;
                        if (!compactor.best_feasible_layout.empty()) {
                            local_best_partial = compactor.best_feasible_layout;
                            std::lock_guard<std::mutex> lk(shared_elite.mu);
                            if (local_best_L < shared_elite.best_L - 0.5) {
                                shared_elite.best_L = local_best_L;
                                shared_elite.layout = local_best_partial;
                            }
                        }
                    }
                    if (!is_untried_seed && rem_now <= 0.35) break;
                }

                auto& oc = outcomes[static_cast<size_t>(tid)];
                oc.best_L = local_best_L;
                oc.best_edges = local_best_edges;
                oc.evals = compactor.total_evals;
                oc.sweeps = compactor.total_sweeps;
                oc.evacs = compactor.total_evacs;
                oc.attempts = local_attempts;
                oc.restarts = local_restarts;
                oc.best_partial = std::move(local_best_partial);
            }

            gls_time_spent += std::chrono::duration<double>(std::chrono::steady_clock::now() - tg0).count();

            int winning_worker = -1;
            double best_round_L = std::numeric_limits<double>::infinity();
            int best_round_edges = 0;

            for (size_t wi = 0; wi < outcomes.size(); ++wi) {
                const auto& oc = outcomes[wi];
                total_seeds_tried += static_cast<int>(oc.attempts);
                total_gls_evals += oc.evals;
                total_gls_sweeps += oc.sweeps;
                total_gls_evacs += oc.evacs;
                total_gls_restarts += oc.restarts;
                if (oc.ok && winning_worker < 0) {
                    winning_worker = static_cast<int>(wi);
                }
                if (oc.best_L < best_round_L) {
                    best_round_L = oc.best_L;
                    best_round_edges = oc.best_edges;
                }
            }
            if (best_round_L < std::numeric_limits<double>::infinity()) {
                if (last_gls_final_L <= 0.0 || best_round_L < last_gls_final_L) {
                    last_gls_final_L = best_round_L;
                    last_gls_edges = best_round_edges;
                }
            }

            if (winning_worker >= 0) {
                best_n = target_n;
                best_layout = std::move(outcomes[static_cast<size_t>(winning_worker)].layout);
                ++gls_gains;
                last_gls_final_L = 0.0;
            } else {
                if (std::chrono::steady_clock::now() >= global_deadline) timed_out = true;
                break;
            }
        }
    }

    if (!best_layout.empty() && !verify_layout_exact(best_layout, model.specs, model.L, model.W, G_SAFE, best_n)) {
        std::cerr << "[CRITICAL] Final verification failed! Falling back to empty.\n";
        best_n = 0;
        best_layout.clear();
    }

    double solver_time = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();

    json jout;
    if (out_format == "official") {
        jout["placements"] = json::array();
        std::vector<int> type_cnt(model.specs.size(), 0);
        for (const auto& p : best_layout) {
            const auto& sp = model.specs[static_cast<size_t>(p.type_idx)];
            int sid = (type_cnt[static_cast<size_t>(p.type_idx)]++ / sp.quantity) + 1;
            json jp;
            jp["set_id"] = sid;
            jp["piece_id"] = sp.id;
            if (sp.is_circle) {
                jp["center"] = {p.world_center.x, p.world_center.y};
            } else {
                double c = std::cos(p.theta), s = std::sin(p.theta);
                json jv = json::array();
                for (const auto& v : sp.raw_verts) {
                    Vec2 w = rotate_translate(v, c, s, p.tx, p.ty);
                    jv.push_back({w.x, w.y});
                }
                jp["vertices"] = jv;
            }
            jout["placements"].push_back(jp);
        }
    } else {
        jout["pieces"] = json::array();
        for (const auto& p : best_layout) {
            const auto& sp = model.specs[static_cast<size_t>(p.type_idx)];
            json jp;
            jp["id"] = sp.id;
            if (sp.is_circle) {
                jp["center"] = {p.world_center.x, p.world_center.y};
                jp["radius"] = sp.radius;
            } else {
                double c = std::cos(p.theta), s = std::sin(p.theta);
                json jv = json::array();
                for (const auto& v : sp.raw_verts) {
                    Vec2 w = rotate_translate(v, c, s, p.tx, p.ty);
                    jv.push_back({w.x, w.y});
                }
                jp["vertices"] = jv;
            }
            jout["pieces"].push_back(jp);
        }
    }

    std::ofstream out(output_path);
    out << jout.dump();

    json summary;
    summary["mode"] = mode;
    summary["threads"] = threads;
    summary["n_sets"] = best_n;
    summary["n_portfolio"] = n_after_portfolio;
    summary["gls_gains"] = gls_gains;
    summary["n_ub"] = n_ub;
    summary["n_ub_exact"] = n_ub_stop;
    summary["n_ub_kerf_est"] = n_ub_kerf;
    summary["placed_pieces"] = best_layout.size();
    summary["solver_time_s"] = solver_time;
    summary["seed_time_s"] = seed_time_spent;
    summary["unb_seed_time_s"] = unb_time_spent;
    summary["gls_time_s"] = gls_time_spent;
    summary["best_port_order"] = best_port_order;
    summary["best_unb_order"] = best_unb_order;
    summary["L_used_seed"] = last_L_used_seed;
    summary["gls_final_L"] = last_gls_final_L;
    summary["gls_evals"] = total_gls_evals;
    summary["gls_sweeps"] = total_gls_sweeps;
    summary["gls_evacs"] = total_gls_evacs;
    summary["gls_restarts"] = total_gls_restarts;
    summary["gls_final_edges"] = last_gls_edges;
    summary["seeds_tried"] = total_seeds_tried;
    summary["gls_evals_per_s"] = (gls_time_spent > 1e-6) ? (static_cast<double>(total_gls_evals) / gls_time_spent) : 0.0;
    summary["timed_out"] = timed_out;
    std::cout << summary.dump() << "\n";
    return 0;
}