#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <limits>
#include <string>
#include <utility>
#include <vector>

#include "third_party/earcut.hpp"

namespace nest {

constexpr double G_KERF = 1.0;
constexpr double G_SAFE = 1.0005;

struct Vec2 {
    double x = 0.0;
    double y = 0.0;

    constexpr Vec2 operator+(const Vec2& o) const noexcept { return {x + o.x, y + o.y}; }
    constexpr Vec2 operator-(const Vec2& o) const noexcept { return {x - o.x, y - o.y}; }
    constexpr Vec2 operator*(double s) const noexcept { return {x * s, y * s}; }
    constexpr Vec2 operator/(double s) const noexcept { return {x / s, y / s}; }
};

constexpr double dot(const Vec2& a, const Vec2& b) noexcept { return a.x * b.x + a.y * b.y; }
constexpr double cross(const Vec2& a, const Vec2& b) noexcept { return a.x * b.y - a.y * b.x; }
constexpr double norm2(const Vec2& a) noexcept { return dot(a, a); }
inline double norm(const Vec2& a) noexcept { return std::sqrt(norm2(a)); }

inline Vec2 rotate_vec(const Vec2& v, double cos_t, double sin_t) noexcept {
    return {cos_t * v.x - sin_t * v.y, sin_t * v.x + cos_t * v.y};
}

inline Vec2 rotate_translate(const Vec2& p, double cos_t, double sin_t, double tx, double ty) noexcept {
    return {tx + cos_t * p.x - sin_t * p.y, ty + sin_t * p.x + cos_t * p.y};
}

struct AABB {
    double min_x = std::numeric_limits<double>::infinity();
    double min_y = std::numeric_limits<double>::infinity();
    double max_x = -std::numeric_limits<double>::infinity();
    double max_y = -std::numeric_limits<double>::infinity();

    void expand_pt(const Vec2& p) noexcept {
        if (p.x < min_x) min_x = p.x;
        if (p.y < min_y) min_y = p.y;
        if (p.x > max_x) max_x = p.x;
        if (p.y > max_y) max_y = p.y;
    }

    AABB padded(double pad) const noexcept {
        return {min_x - pad, min_y - pad, max_x + pad, max_y + pad};
    }

    bool overlaps(const AABB& o) const noexcept {
        return !(max_x < o.min_x || o.max_x < min_x || max_y < o.min_y || o.max_y < min_y);
    }

    double sep_dist2(const AABB& o) const noexcept {
        double dx = 0.0;
        if (o.min_x > max_x) dx = o.min_x - max_x;
        else if (min_x > o.max_x) dx = min_x - o.max_x;
        double dy = 0.0;
        if (o.min_y > max_y) dy = o.min_y - max_y;
        else if (min_y > o.max_y) dy = min_y - o.max_y;
        return dx * dx + dy * dy;
    }

    static AABB merge(const AABB& a, const AABB& b) noexcept {
        return {
            std::min(a.min_x, b.min_x),
            std::min(a.min_y, b.min_y),
            std::max(a.max_x, b.max_x),
            std::max(a.max_y, b.max_y)
        };
    }
};

inline double signed_area(const std::vector<Vec2>& poly) noexcept {
    const size_t n = poly.size();
    if (n < 3) return 0.0;
    double s = 0.0;
    for (size_t i = 0; i < n; ++i) {
        s += cross(poly[i], poly[(i + 1) % n]);
    }
    return 0.5 * s;
}

inline double point_segment_dist2(const Vec2& p, const Vec2& a, const Vec2& b) noexcept {
    Vec2 ab = b - a;
    double len2 = norm2(ab);
    double t = 0.0;
    if (len2 > 1e-24) {
        t = dot(p - a, ab) / len2;
        if (t < 0.0) t = 0.0;
        else if (t > 1.0) t = 1.0;
    }
    double dx = p.x - (a.x + ab.x * t);
    double dy = p.y - (a.y + ab.y * t);
    return dx * dx + dy * dy;
}

inline double point_segment_dist(const Vec2& p, const Vec2& a, const Vec2& b) noexcept {
    return std::sqrt(point_segment_dist2(p, a, b));
}

inline std::vector<Vec2> prune_collinear_ccw(std::vector<Vec2> pts) {
    if (pts.size() < 3) return pts;
    if (signed_area(pts) < 0.0) std::reverse(pts.begin(), pts.end());

    bool changed = true;
    while (changed && pts.size() > 3) {
        changed = false;
        std::vector<Vec2> next;
        next.reserve(pts.size());
        const size_t n = pts.size();
        for (size_t i = 0; i < n; ++i) {
            const Vec2& prev = pts[(i + n - 1) % n];
            const Vec2& curr = pts[i];
            const Vec2& nxt = pts[(i + 1) % n];
            Vec2 v1 = curr - prev;
            Vec2 v2 = nxt - curr;
            double l1 = norm(v1);
            double l2 = norm(v2);
            if (l1 < 1e-12) {
                changed = true;
                continue;
            }
            if (l2 < 1e-12) {
                next.push_back(curr);
                continue;
            }
            if (std::abs(cross(v1, v2)) <= 1e-11 * l1 * l2 && dot(v1, v2) > 0.0) {
                changed = true;
                continue;
            }
            next.push_back(curr);
        }
        pts = std::move(next);
    }
    return pts;
}

// Returns CCW convex hull indices referencing `pts`
inline std::vector<uint16_t> convex_hull_indices_ccw(const std::vector<Vec2>& pts) {
    const size_t n = pts.size();
    std::vector<uint16_t> order(n);
    for (size_t i = 0; i < n; ++i) order[i] = static_cast<uint16_t>(i);
    if (n <= 3) return order;

    std::sort(order.begin(), order.end(), [&](uint16_t ia, uint16_t ib) {
        const auto& a = pts[ia];
        const auto& b = pts[ib];
        return (a.x < b.x) || (a.x == b.x && a.y < b.y);
    });

    std::vector<uint16_t> h;
    h.reserve(2 * n);
    for (uint16_t idx : order) {
        const Vec2& p = pts[idx];
        while (h.size() >= 2 &&
               cross(pts[h[h.size() - 1]] - pts[h[h.size() - 2]], p - pts[h[h.size() - 1]]) <= 1e-12) {
            h.pop_back();
        }
        h.push_back(idx);
    }
    const size_t lower_sz = h.size();
    for (size_t i = n; i-- > 0;) {
        uint16_t idx = order[i];
        const Vec2& p = pts[idx];
        while (h.size() > lower_sz &&
               cross(pts[h[h.size() - 1]] - pts[h[h.size() - 2]], p - pts[h[h.size() - 1]]) <= 1e-12) {
            h.pop_back();
        }
        h.push_back(idx);
    }
    if (!h.empty()) h.pop_back();
    return h;
}

inline double compute_max_notch_depth(const std::vector<Vec2>& poly, const std::vector<uint16_t>& hull_idx) {
    const size_t n = poly.size();
    const size_t m = hull_idx.size();
    if (n <= 3 || m < 3) return 0.0;
    double max_depth = 0.0;
    for (size_t j = 0; j < m; ++j) {
        size_t start = hull_idx[j];
        size_t end = hull_idx[(j + 1) % m];
        const Vec2& a = poly[start];
        const Vec2& b = poly[end];
        size_t cur = (start + 1) % n;
        size_t guard = 0;
        while (cur != end && guard < n) {
            double d = point_segment_dist(poly[cur], a, b);
            if (d > max_depth) max_depth = d;
            cur = (cur + 1) % n;
            ++guard;
        }
    }
    return max_depth;
}

inline bool point_in_ccw_triangle_inclusive(const Vec2& p, const Vec2& a, const Vec2& b, const Vec2& c) noexcept {
    return cross(b - a, p - a) >= -1e-11 &&
           cross(c - b, p - b) >= -1e-11 &&
           cross(a - c, p - c) >= -1e-11;
}

inline bool on_segment(const Vec2& p, const Vec2& a, const Vec2& b) noexcept {
    return p.x >= std::min(a.x, b.x) - 1e-11 && p.x <= std::max(a.x, b.x) + 1e-11 &&
           p.y >= std::min(a.y, b.y) - 1e-11 && p.y <= std::max(a.y, b.y) + 1e-11;
}

inline bool segments_intersect(const Vec2& a, const Vec2& b, const Vec2& c, const Vec2& d) noexcept {
    if (std::max(a.x, b.x) < std::min(c.x, d.x) - 1e-11 ||
        std::max(c.x, d.x) < std::min(a.x, b.x) - 1e-11 ||
        std::max(a.y, b.y) < std::min(c.y, d.y) - 1e-11 ||
        std::max(c.y, d.y) < std::min(a.y, b.y) - 1e-11) {
        return false;
    }
    double o1 = cross(b - a, c - a);
    double o2 = cross(b - a, d - a);
    double o3 = cross(d - c, a - c);
    double o4 = cross(d - c, b - c);
    if (((o1 > 1e-11 && o2 < -1e-11) || (o1 < -1e-11 && o2 > 1e-11)) &&
        ((o3 > 1e-11 && o4 < -1e-11) || (o3 < -1e-11 && o4 > 1e-11))) {
        return true;
    }
    if (std::abs(o1) <= 1e-11 && on_segment(c, a, b)) return true;
    if (std::abs(o2) <= 1e-11 && on_segment(d, a, b)) return true;
    if (std::abs(o3) <= 1e-11 && on_segment(a, c, d)) return true;
    if (std::abs(o4) <= 1e-11 && on_segment(b, c, d)) return true;
    return false;
}

// Provably conservative outer simplification: removes ONLY reflex vertices whose
// replacement chord expands P strictly outward (P_orig subset P_outer), never shrinks P,
// keeps all spanned original vertices within `delta_proxy`, and preserves simplicity.
inline std::vector<uint16_t> simplify_outer_reflex_indices(
    const std::vector<Vec2>& orig,
    double delta_proxy
) {
    const size_t n0 = orig.size();
    std::vector<uint16_t> active(n0);
    for (size_t i = 0; i < n0; ++i) active[i] = static_cast<uint16_t>(i);
    if (delta_proxy <= 0.0 || n0 <= 3) return active;

    while (active.size() > 3) {
        const size_t m = active.size();
        double best_dev = delta_proxy + 1.0;
        size_t best_pos = m;

        for (size_t i = 0; i < m; ++i) {
            size_t ip = (i + m - 1) % m;
            size_t in = (i + 1) % m;
            uint16_t ia = active[ip];
            uint16_t ib = active[i];
            uint16_t ic = active[in];
            const Vec2& a = orig[ia];
            const Vec2& b = orig[ib];
            const Vec2& c = orig[ic];

            // Must be a reflex vertex (CCW turn < 0 => exterior triangle (a, c, b) is CCW)
            if (cross(b - a, c - b) >= -1e-11) continue;

            // Check max deviation of ALL original vertices between ia and ic against chord (a, c)
            double max_dev = 0.0;
            size_t cur = (ia + 1) % n0;
            size_t guard = 0;
            bool within = true;
            while (cur != ic && guard < n0) {
                double d = point_segment_dist(orig[cur], a, c);
                if (d > delta_proxy) {
                    within = false;
                    break;
                }
                if (d > max_dev) max_dev = d;
                cur = (cur + 1) % n0;
                ++guard;
            }
            if (!within || max_dev >= best_dev) continue;

            // Safety check 1: No other active vertex lies inside or on exterior triangle (a, c, b)
            bool safe = true;
            for (size_t k = 0; k < m; ++k) {
                if (k == ip || k == i || k == in) continue;
                if (point_in_ccw_triangle_inclusive(orig[active[k]], a, c, b)) {
                    safe = false;
                    break;
                }
            }
            if (!safe) continue;

            // Safety check 2: Chord (a, c) does not intersect any non-adjacent edge of active polygon
            for (size_t e = 0; e < m; ++e) {
                size_t en = (e + 1) % m;
                if (e == ip || e == i || e == in || en == ip) continue;
                if (segments_intersect(a, c, orig[active[e]], orig[active[en]])) {
                    safe = false;
                    break;
                }
            }
            if (!safe) continue;

            best_dev = max_dev;
            best_pos = i;
        }

        if (best_pos == m) break;
        active.erase(active.begin() + static_cast<std::ptrdiff_t>(best_pos));
    }
    return active;
}

// Earcut + Hertel-Mehlhorn returning convex sub-polygons as index lists into `orig`
inline std::vector<std::vector<uint16_t>> decompose_convex_indices(
    const std::vector<Vec2>& orig,
    const std::vector<uint16_t>& poly_idx,
    double shortcut_thresh
) {
    if (poly_idx.size() <= 3) return {poly_idx};

    std::vector<Vec2> sub_poly;
    sub_poly.reserve(poly_idx.size());
    for (uint16_t id : poly_idx) sub_poly.push_back(orig[id]);

    std::vector<uint16_t> local_hull = convex_hull_indices_ccw(sub_poly);
    double depth = compute_max_notch_depth(sub_poly, local_hull);
    if (depth <= shortcut_thresh) {
        std::vector<uint16_t> hull_orig;
        hull_orig.reserve(local_hull.size());
        for (uint16_t lid : local_hull) hull_orig.push_back(poly_idx[lid]);
        return {hull_orig};
    }

    using EarPoint = std::array<double, 2>;
    std::vector<std::vector<EarPoint>> input(1);
    input[0].reserve(sub_poly.size());
    for (const auto& p : sub_poly) input[0].push_back({p.x, p.y});

    std::vector<uint32_t> tri_indices = mapbox::earcut<uint32_t>(input);
    std::vector<std::vector<uint16_t>> parts;
    parts.reserve(tri_indices.size() / 3);
    for (size_t k = 0; k + 2 < tri_indices.size(); k += 3) {
        uint16_t i0 = poly_idx[tri_indices[k]];
        uint16_t i1 = poly_idx[tri_indices[k + 1]];
        uint16_t i2 = poly_idx[tri_indices[k + 2]];
        double cr = cross(orig[i1] - orig[i0], orig[i2] - orig[i0]);
        if (std::abs(cr) < 1e-14) continue;
        if (cr < 0.0) std::swap(i1, i2);
        parts.push_back({i0, i1, i2});
    }
    if (parts.empty()) {
        std::vector<uint16_t> hull_orig;
        for (uint16_t lid : local_hull) hull_orig.push_back(poly_idx[lid]);
        return {hull_orig};
    }

    bool merged_any = true;
    while (merged_any) {
        merged_any = false;
        double best_diag_len2 = -1.0;
        size_t best_a = 0, best_b = 0, best_ia = 0, best_ib = 0;

        for (size_t a = 0; a < parts.size(); ++a) {
            const auto& pa = parts[a];
            const size_t ma = pa.size();
            for (size_t ia = 0; ia < ma; ++ia) {
                uint16_t u = pa[ia];
                uint16_t v = pa[(ia + 1) % ma];
                for (size_t b = a + 1; b < parts.size(); ++b) {
                    const auto& pb = parts[b];
                    const size_t mb = pb.size();
                    for (size_t ib = 0; ib < mb; ++ib) {
                        if (pb[ib] == v && pb[(ib + 1) % mb] == u) {
                            uint16_t prevA = pa[(ia + ma - 1) % ma];
                            uint16_t nextA = pa[(ia + 2) % ma];
                            uint16_t prevB = pb[(ib + mb - 1) % mb];
                            uint16_t nextB = pb[(ib + 2) % mb];

                            bool ok_u = cross(orig[u] - orig[prevA], orig[nextB] - orig[u]) >= -1e-11;
                            bool ok_v = cross(orig[v] - orig[prevB], orig[nextA] - orig[v]) >= -1e-11;
                            if (ok_u && ok_v) {
                                double d2 = norm2(orig[v] - orig[u]);
                                if (d2 > best_diag_len2) {
                                    best_diag_len2 = d2;
                                    best_a = a;
                                    best_b = b;
                                    best_ia = ia;
                                    best_ib = ib;
                                    merged_any = true;
                                }
                            }
                        }
                    }
                }
            }
        }

        if (merged_any) {
            const auto& pa = parts[best_a];
            const auto& pb = parts[best_b];
            const size_t ma = pa.size();
            const size_t mb = pb.size();
            std::vector<uint16_t> merged;
            merged.reserve(ma + mb - 2);
            for (size_t step = 0; step < ma; ++step) merged.push_back(pa[(best_ia + 1 + step) % ma]);
            for (size_t step = 2; step < mb; ++step) merged.push_back(pb[(best_ib + step) % mb]);
            parts[best_a] = std::move(merged);
            parts.erase(parts.begin() + static_cast<std::ptrdiff_t>(best_b));
        }
    }

    // Prune collinear vertices within each convex part (retaining orig indices)
    for (auto& part : parts) {
        bool changed = true;
        while (changed && part.size() > 3) {
            changed = false;
            std::vector<uint16_t> cleaned;
            cleaned.reserve(part.size());
            const size_t m = part.size();
            for (size_t i = 0; i < m; ++i) {
                const Vec2& p0 = orig[part[(i + m - 1) % m]];
                const Vec2& p1 = orig[part[i]];
                const Vec2& p2 = orig[part[(i + 1) % m]];
                Vec2 v1 = p1 - p0;
                Vec2 v2 = p2 - p1;
                double l1 = norm(v1), l2 = norm(v2);
                if (l1 > 1e-12 && l2 > 1e-12 && std::abs(cross(v1, v2)) <= 1e-11 * l1 * l2 && dot(v1, v2) > 0.0) {
                    changed = true;
                    continue;
                }
                cleaned.push_back(part[i]);
            }
            part = std::move(cleaned);
        }
    }
    return parts;
}

enum class ShapeKind { Polygon, Circle };

struct PieceTemplate {
    std::string id;
    int quantity = 1;
    ShapeKind kind = ShapeKind::Polygon;
    double radius = 0.0;
    double area = 0.0;
    double proxy_area = 0.0;
    std::vector<Vec2> orig_verts;
    // Flattened convex sub-polygons referencing `orig_verts`
    uint32_t num_parts = 0;
    std::vector<uint32_t> part_offsets;      // size = num_parts + 1
    std::vector<uint16_t> part_vidx;         // indices into orig_verts
    std::vector<Vec2> part_local_normals;    // outward unit normal per edge
};

inline PieceTemplate build_piece_template(
    const std::string& id,
    int quantity,
    bool is_circle,
    double radius,
    const std::vector<Vec2>& raw_verts,
    double shortcut_thresh = 0.1,
    double delta_proxy = 0.0
) {
    PieceTemplate tmpl;
    tmpl.id = id;
    tmpl.quantity = quantity;
    if (is_circle) {
        tmpl.kind = ShapeKind::Circle;
        tmpl.radius = radius;
        tmpl.area = 3.14159265358979323846 * radius * radius;
        tmpl.proxy_area = tmpl.area;
        tmpl.num_parts = 1;
        return tmpl;
    }

    tmpl.kind = ShapeKind::Polygon;
    tmpl.orig_verts = prune_collinear_ccw(raw_verts);
    tmpl.area = signed_area(tmpl.orig_verts);

    std::vector<uint16_t> outer_idx = simplify_outer_reflex_indices(tmpl.orig_verts, delta_proxy);
    auto parts = decompose_convex_indices(tmpl.orig_verts, outer_idx, shortcut_thresh);

    tmpl.num_parts = static_cast<uint32_t>(parts.size());
    tmpl.part_offsets.reserve(parts.size() + 1);
    tmpl.part_offsets.push_back(0);
    tmpl.proxy_area = 0.0;

    for (const auto& part : parts) {
        const size_t m = part.size();
        double pa = 0.0;
        for (size_t i = 0; i < m; ++i) {
            uint16_t u = part[i];
            uint16_t v = part[(i + 1) % m];
            pa += cross(tmpl.orig_verts[u], tmpl.orig_verts[v]);
            Vec2 edge = tmpl.orig_verts[v] - tmpl.orig_verts[u];
            double len = norm(edge);
            Vec2 nrm = (len > 1e-14) ? Vec2{edge.y / len, -edge.x / len} : Vec2{0.0, 0.0};
            tmpl.part_vidx.push_back(u);
            tmpl.part_local_normals.push_back(nrm);
        }
        tmpl.proxy_area += 0.5 * pa;
        tmpl.part_offsets.push_back(static_cast<uint32_t>(tmpl.part_vidx.size()));
    }
    return tmpl;
}

struct ProximityResult {
    bool intersecting = false;
    double dist = 0.0;
    double pen_depth = 0.0;
    double phi = 0.0;
};

// Fast exact 2D convex-convex proximity using precomputed world normals + SAT early exit
inline ProximityResult convex_convex_proximity_fast(
    const Vec2* vertsA, const uint16_t* idxA, const Vec2* normA, uint32_t nA,
    const Vec2* vertsB, const uint16_t* idxB, const Vec2* normB, uint32_t nB,
    double g_safe,
    bool exact_far_dist
) noexcept {
    ProximityResult res;
    double min_overlap = std::numeric_limits<double>::infinity();
    bool separated = false;

    auto test_axes = [&](const Vec2* norms, uint32_t n_axes) -> bool {
        for (uint32_t i = 0; i < n_axes; ++i) {
            const Vec2& axis = norms[i];
            if (axis.x == 0.0 && axis.y == 0.0) continue;

            double p0A = dot(vertsA[idxA[0]], axis);
            double minA = p0A, maxA = p0A;
            for (uint32_t k = 1; k < nA; ++k) {
                double proj = dot(vertsA[idxA[k]], axis);
                if (proj < minA) minA = proj;
                else if (proj > maxA) maxA = proj;
            }

            double p0B = dot(vertsB[idxB[0]], axis);
            double minB = p0B, maxB = p0B;
            for (uint32_t k = 1; k < nB; ++k) {
                double proj = dot(vertsB[idxB[k]], axis);
                if (proj < minB) minB = proj;
                else if (proj > maxB) maxB = proj;
            }

            double ov = std::min(maxA, maxB) - std::max(minA, minB);
            if (ov <= 0.0) {
                separated = true;
                double gap = -ov;
                if (!exact_far_dist && gap >= g_safe) {
                    res.intersecting = false;
                    res.dist = gap;
                    res.pen_depth = 0.0;
                    res.phi = 0.0;
                    return true; // Early exit: guaranteed phi == 0
                }
                if (exact_far_dist) return false;
            } else if (!separated && ov < min_overlap) {
                min_overlap = ov;
            }
        }
        return false;
    };

    if (test_axes(normA, nA)) return res;
    if (!(exact_far_dist && separated)) {
        if (test_axes(normB, nB)) return res;
    }

    if (!separated) {
        res.intersecting = true;
        res.dist = 0.0;
        res.pen_depth = min_overlap;
        res.phi = g_safe + min_overlap;
        return res;
    }

    // Disjoint close convex polygons: squared distance loop (zero sqrt in inner loop)
    double best_d2 = std::numeric_limits<double>::infinity();
    for (uint32_t i = 0; i < nA; ++i) {
        const Vec2& p = vertsA[idxA[i]];
        for (uint32_t j = 0; j < nB; ++j) {
            const Vec2& b0 = vertsB[idxB[j]];
            const Vec2& b1 = vertsB[idxB[(j + 1 == nB) ? 0 : (j + 1)]];
            double d2 = point_segment_dist2(p, b0, b1);
            if (d2 < best_d2) best_d2 = d2;
        }
    }
    for (uint32_t j = 0; j < nB; ++j) {
        const Vec2& p = vertsB[idxB[j]];
        for (uint32_t i = 0; i < nA; ++i) {
            const Vec2& a0 = vertsA[idxA[i]];
            const Vec2& a1 = vertsA[idxA[(i + 1 == nA) ? 0 : (i + 1)]];
            double d2 = point_segment_dist2(p, a0, a1);
            if (d2 < best_d2) best_d2 = d2;
        }
    }

    double best_d = std::sqrt(best_d2);
    res.intersecting = false;
    res.dist = best_d;
    res.pen_depth = 0.0;
    res.phi = (best_d < g_safe) ? (g_safe - best_d) : 0.0;
    return res;
}

inline ProximityResult circle_convex_proximity_fast(
    const Vec2& cA, double rA,
    const Vec2* vertsB, const uint16_t* idxB, uint32_t nB,
    double g_safe
) noexcept {
    ProximityResult res;
    bool inside = true;
    double min_edge_d2 = std::numeric_limits<double>::infinity();

    for (uint32_t j = 0; j < nB; ++j) {
        const Vec2& p0 = vertsB[idxB[j]];
        const Vec2& p1 = vertsB[idxB[(j + 1 == nB) ? 0 : (j + 1)]];
        if (cross(p1 - p0, cA - p0) < 0.0) inside = false;
        double d2 = point_segment_dist2(cA, p0, p1);
        if (d2 < min_edge_d2) min_edge_d2 = d2;
    }

    double min_edge_d = std::sqrt(min_edge_d2);
    if (inside) {
        res.intersecting = true;
        res.dist = 0.0;
        res.pen_depth = rA + min_edge_d;
        res.phi = g_safe + res.pen_depth;
        return res;
    }
    if (min_edge_d < rA) {
        res.intersecting = true;
        res.dist = 0.0;
        res.pen_depth = rA - min_edge_d;
        res.phi = g_safe + res.pen_depth;
    } else {
        res.intersecting = false;
        res.dist = min_edge_d - rA;
        res.pen_depth = 0.0;
        res.phi = (res.dist < g_safe) ? (g_safe - res.dist) : 0.0;
    }
    return res;
}

inline ProximityResult circle_circle_proximity(
    const Vec2& cA, double rA, const Vec2& cB, double rB, double g_safe
) noexcept {
    ProximityResult res;
    double dc = norm(cA - cB);
    double rsum = rA + rB;
    if (dc < rsum) {
        res.intersecting = true;
        res.dist = 0.0;
        res.pen_depth = rsum - dc;
        res.phi = g_safe + res.pen_depth;
    } else {
        res.intersecting = false;
        res.dist = dc - rsum;
        res.pen_depth = 0.0;
        res.phi = (res.dist < g_safe) ? (g_safe - res.dist) : 0.0;
    }
    return res;
}

struct PlacedPiece {
    int type_idx = 0;
    double theta = 0.0;
    double tx = 0.0;
    double ty = 0.0;
    AABB aabb;
    Vec2 world_center{0.0, 0.0};
    std::vector<Vec2> world_orig_verts;
    std::vector<Vec2> world_normals;
    std::vector<AABB> part_aabbs;
};

inline void update_placed_piece(PlacedPiece& p, const PieceTemplate& tmpl) {
    p.aabb = AABB{};
    if (tmpl.kind == ShapeKind::Circle) {
        p.world_center = {p.tx, p.ty};
        p.aabb = {p.tx - tmpl.radius, p.ty - tmpl.radius, p.tx + tmpl.radius, p.ty + tmpl.radius};
        return;
    }

    const double c = std::cos(p.theta);
    const double s = std::sin(p.theta);

    // Transform original vertices ONCE
    const size_t nv = tmpl.orig_verts.size();
    p.world_orig_verts.resize(nv);
    for (size_t i = 0; i < nv; ++i) {
        Vec2 w = rotate_translate(tmpl.orig_verts[i], c, s, p.tx, p.ty);
        p.world_orig_verts[i] = w;
        p.aabb.expand_pt(w);
    }

    // Rotate precomputed unit outward normals ONCE
    const size_t nn = tmpl.part_local_normals.size();
    p.world_normals.resize(nn);
    for (size_t i = 0; i < nn; ++i) {
        p.world_normals[i] = rotate_vec(tmpl.part_local_normals[i], c, s);
    }

    // Recompute convex sub-part AABBs via indexed lookup
    const uint32_t np = tmpl.num_parts;
    p.part_aabbs.resize(np);
    for (uint32_t k = 0; k < np; ++k) {
        uint32_t beg = tmpl.part_offsets[k];
        uint32_t end = tmpl.part_offsets[k + 1];
        AABB pa;
        for (uint32_t idx = beg; idx < end; ++idx) {
            pa.expand_pt(p.world_orig_verts[tmpl.part_vidx[idx]]);
        }
        p.part_aabbs[k] = pa;
    }
}

inline double compute_oob(const PlacedPiece& p, double L, double W) noexcept {
    double oob_x = std::max(0.0, -p.aabb.min_x) + std::max(0.0, p.aabb.max_x - L);
    double oob_y = std::max(0.0, -p.aabb.min_y) + std::max(0.0, p.aabb.max_y - W);
    return oob_x + oob_y;
}

struct PiecePairEval {
    bool intersecting = false;
    double min_dist = std::numeric_limits<double>::infinity();
    double phi_sq_sum = 0.0;
    double max_phi = 0.0;
};

inline PiecePairEval eval_piece_pair(
    const PlacedPiece& A, const PieceTemplate& tA,
    const PlacedPiece& B, const PieceTemplate& tB,
    double g_safe = G_SAFE,
    bool exact_far_dist = false
) noexcept {
    PiecePairEval out;

    if (tA.kind == ShapeKind::Circle && tB.kind == ShapeKind::Circle) {
        auto r = circle_circle_proximity(A.world_center, tA.radius, B.world_center, tB.radius, g_safe);
        out.intersecting = r.intersecting;
        out.min_dist = r.dist;
        out.phi_sq_sum = r.phi * r.phi;
        out.max_phi = r.phi;
        return out;
    }

    if (tA.kind == ShapeKind::Circle && tB.kind == ShapeKind::Polygon) {
        AABB boxA_pad = A.aabb.padded(g_safe);
        for (uint32_t b = 0; b < tB.num_parts; ++b) {
            if (!exact_far_dist && !boxA_pad.overlaps(B.part_aabbs[b])) continue;
            uint32_t begB = tB.part_offsets[b];
            uint32_t nB = tB.part_offsets[b + 1] - begB;
            auto r = circle_convex_proximity_fast(
                A.world_center, tA.radius,
                B.world_orig_verts.data(), tB.part_vidx.data() + begB, nB, g_safe
            );
            if (r.intersecting) out.intersecting = true;
            if (r.dist < out.min_dist) out.min_dist = r.dist;
            out.phi_sq_sum += r.phi * r.phi;
            if (r.phi > out.max_phi) out.max_phi = r.phi;
        }
        return out;
    }

    if (tA.kind == ShapeKind::Polygon && tB.kind == ShapeKind::Circle) {
        AABB boxB_pad = B.aabb.padded(g_safe);
        for (uint32_t a = 0; a < tA.num_parts; ++a) {
            if (!exact_far_dist && !boxB_pad.overlaps(A.part_aabbs[a])) continue;
            uint32_t begA = tA.part_offsets[a];
            uint32_t nA = tA.part_offsets[a + 1] - begA;
            auto r = circle_convex_proximity_fast(
                B.world_center, tB.radius,
                A.world_orig_verts.data(), tA.part_vidx.data() + begA, nA, g_safe
            );
            if (r.intersecting) out.intersecting = true;
            if (r.dist < out.min_dist) out.min_dist = r.dist;
            out.phi_sq_sum += r.phi * r.phi;
            if (r.phi > out.max_phi) out.max_phi = r.phi;
        }
        return out;
    }

    // Polygon vs Polygon
    if (!exact_far_dist) {
        // Fast solver mode: filter sub-parts against opposing piece's AABB first (O(M_A + M_B))
        uint32_t actA[256], actB[256];
        uint32_t cntA = 0, cntB = 0;
        AABB boxB_pad = B.aabb.padded(g_safe);
        for (uint32_t a = 0; a < tA.num_parts && cntA < 256; ++a) {
            if (A.part_aabbs[a].overlaps(boxB_pad)) actA[cntA++] = a;
        }
        if (cntA == 0) return out;

        AABB boxA_pad = A.aabb.padded(g_safe);
        for (uint32_t b = 0; b < tB.num_parts && cntB < 256; ++b) {
            if (B.part_aabbs[b].overlaps(boxA_pad)) actB[cntB++] = b;
        }
        if (cntB == 0) return out;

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
                    A.world_orig_verts.data(), tA.part_vidx.data() + begA, A.world_normals.data() + begA, nA,
                    B.world_orig_verts.data(), tB.part_vidx.data() + begB, B.world_normals.data() + begB, nB,
                    g_safe, false
                );
                if (r.intersecting) out.intersecting = true;
                if (r.dist < out.min_dist) out.min_dist = r.dist;
                if (r.phi > 0.0) {
                    out.phi_sq_sum += r.phi * r.phi;
                    if (r.phi > out.max_phi) out.max_phi = r.phi;
                }
            }
        }
        return out;
    }

    // Exact distance mode (parity check / Stage 3 verifier): safe branch-and-bound pruning
    for (uint32_t a = 0; a < tA.num_parts; ++a) {
        uint32_t begA = tA.part_offsets[a];
        uint32_t nA = tA.part_offsets[a + 1] - begA;
        for (uint32_t b = 0; b < tB.num_parts; ++b) {
            double lb2 = A.part_aabbs[a].sep_dist2(B.part_aabbs[b]);
            if (out.min_dist < std::numeric_limits<double>::infinity() &&
                lb2 >= out.min_dist * out.min_dist && lb2 >= g_safe * g_safe) {
                continue;
            }
            uint32_t begB = tB.part_offsets[b];
            uint32_t nB = tB.part_offsets[b + 1] - begB;
            auto r = convex_convex_proximity_fast(
                A.world_orig_verts.data(), tA.part_vidx.data() + begA, A.world_normals.data() + begA, nA,
                B.world_orig_verts.data(), tB.part_vidx.data() + begB, B.world_normals.data() + begB, nB,
                g_safe, true
            );
            if (r.intersecting) out.intersecting = true;
            if (r.dist < out.min_dist) out.min_dist = r.dist;
            if (r.phi > 0.0) {
                out.phi_sq_sum += r.phi * r.phi;
                if (r.phi > out.max_phi) out.max_phi = r.phi;
            }
        }
    }
    return out;
}

class DynamicBVH {
public:
    struct Node {
        AABB box;
        int parent = -1;
        int left = -1;
        int right = -1;
        int leaf_item = -1;
    };

    void build(const std::vector<AABB>& item_boxes) {
        const int n = static_cast<int>(item_boxes.size());
        nodes_.clear();
        leaf_node_idx_.assign(n, -1);
        root_ = -1;
        if (n == 0) return;
        nodes_.reserve(2 * n);
        std::vector<int> ids(n);
        for (int i = 0; i < n; ++i) ids[i] = i;
        root_ = build_rec(ids, 0, n, -1, item_boxes);
    }

    void refit_leaf(int item_idx, const AABB& new_box) noexcept {
        int node = leaf_node_idx_[item_idx];
        if (node < 0) return;
        nodes_[node].box = new_box;
        int p = nodes_[node].parent;
        while (p >= 0) {
            int l = nodes_[p].left;
            int r = nodes_[p].right;
            nodes_[p].box = AABB::merge(nodes_[l].box, nodes_[r].box);
            p = nodes_[p].parent;
        }
    }

    template <typename Fn>
    void query(const AABB& qbox, Fn&& callback) const {
        if (root_ < 0) return;
        int stack[128];
        int top = 0;
        stack[top++] = root_;
        while (top > 0) {
            int cur = stack[--top];
            const Node& nd = nodes_[cur];
            if (!nd.box.overlaps(qbox)) continue;
            if (nd.leaf_item >= 0) {
                callback(nd.leaf_item);
            } else {
                if (nd.left >= 0) stack[top++] = nd.left;
                if (nd.right >= 0) stack[top++] = nd.right;
            }
        }
    }

private:
    int build_rec(std::vector<int>& ids, int lo, int hi, int parent, const std::vector<AABB>& boxes) {
        int node_idx = static_cast<int>(nodes_.size());
        nodes_.push_back(Node{});
        nodes_[node_idx].parent = parent;

        if (hi - lo == 1) {
            int item = ids[lo];
            nodes_[node_idx].box = boxes[item];
            nodes_[node_idx].leaf_item = item;
            leaf_node_idx_[item] = node_idx;
            return node_idx;
        }

        AABB total;
        for (int i = lo; i < hi; ++i) total = AABB::merge(total, boxes[ids[i]]);
        nodes_[node_idx].box = total;

        int mid = (lo + hi) / 2;
        bool split_x = (total.max_x - total.min_x) >= (total.max_y - total.min_y);
        std::nth_element(ids.begin() + lo, ids.begin() + mid, ids.begin() + hi, [&](int a, int b) {
            if (split_x) {
                return (boxes[a].min_x + boxes[a].max_x) < (boxes[b].min_x + boxes[b].max_x);
            }
            return (boxes[a].min_y + boxes[a].max_y) < (boxes[b].min_y + boxes[b].max_y);
        });

        int l = build_rec(ids, lo, mid, node_idx, boxes);
        int r = build_rec(ids, mid, hi, node_idx, boxes);
        nodes_[node_idx].left = l;
        nodes_[node_idx].right = r;
        return node_idx;
    }

    int root_ = -1;
    std::vector<Node> nodes_;
    std::vector<int> leaf_node_idx_;
};

} // namespace nest