// web_checker.mjs — port of the IT Hackathon 2026 web checker.
// Source: site/assets/index-DDIBCydP.js (prettified with prettier 3). Functions below are copied VERBATIM
// (same minified names, same arithmetic, same tolerances). Only the input parser `dt` was adapted
// (no React/i18n deps) and wrapper/exports were added at the bottom.
// Name map: Yn=validate, re=transform, rs=parse output placement, is=match piece_id, Yt/ln=gap check,
// kt=rotation check, Wn/rn=simplicity, qt=area, Xt=area centroid, gt=radius, sn=centroid cache.
/* eslint-disable */
function Re(e) {
  for (let t = 0; t < e.length; t++) {
    const n = e[t];
    if (
      !Array.isArray(n) ||
      n.length < 2 ||
      !Number.isInteger(n[0]) ||
      !Number.isInteger(n[1])
    )
      return !1;
  }
  return !0;
}
function Wt(e) {
  const t = e.length;
  if (t < 3) return 0n;
  let n = 0n;
  for (let i = 0; i < t; i++) {
    const [s, r] = e[i],
      [o, a] = e[(i + 1) % t];
    n += BigInt(s) * BigInt(a) - BigInt(o) * BigInt(r);
  }
  return n;
}
function qt(e) {
  const t = e.length;
  if (t < 3) return 0;
  if (Re(e)) {
    const i = Wt(e),
      s = i < 0n ? -i : i,
      r = s / 2n,
      o = s % 2n;
    return Number(r) + (o === 1n ? 0.5 : 0);
  }
  let n = 0;
  for (let i = 0; i < t; i++) {
    const [s, r] = e[i],
      [o, a] = e[(i + 1) % t];
    n += s * a - o * r;
  }
  return Math.abs(n) * 0.5;
}
const Nt = new WeakMap();
function sn(e) {
  let t = Nt.get(e);
  if (!t) {
    const [n, i] = Xt(e);
    ((t = { gx: n, gy: i, radius: gt(e, [n, i]) }), Nt.set(e, t));
  }
  return t;
}
function re(e, t, n, i) {
  const { gx: s, gy: r, radius: o } = sn(e),
    a = (t * Math.PI) / 180,
    c = Math.cos(a),
    m = Math.sin(a),
    h = n + o,
    f = i + o,
    g = new Array(e.length);
  for (let u = 0; u < e.length; u++) {
    const S = e[u][0] - s,
      A = e[u][1] - r;
    g[u] = [h + S * c - A * m, f + S * m + A * c];
  }
  return g;
}
function gt(e, t = Xt(e)) {
  let n = 0;
  for (let i = 0; i < e.length; i++) {
    const s = Math.hypot(e[i][0] - t[0], e[i][1] - t[1]);
    s > n && (n = s);
  }
  return n;
}
function Xt(e) {
  let t = 0,
    n = 0,
    i = 0;
  for (let s = 0; s < e.length; s++) {
    const [r, o] = e[s],
      [a, c] = e[(s + 1) % e.length],
      m = r * c - a * o;
    ((t += m), (n += (r + a) * m), (i += (o + c) * m));
  }
  return t === 0 ? [0, 0] : [n / (3 * t), i / (3 * t)];
}
function Ve(e) {
  if (e.length === 0) return { minX: 0, minY: 0, maxX: 0, maxY: 0 };
  let t = e[0][0],
    n = e[0][1],
    i = e[0][0],
    s = e[0][1];
  for (let r = 1; r < e.length; r++) {
    const [o, a] = e[r];
    (o < t && (t = o), a < n && (n = a), o > i && (i = o), a > s && (s = a));
  }
  return { minX: t, minY: n, maxX: i, maxY: s };
}
function He(e, t, n) {
  return (
    (BigInt(t[0]) - BigInt(e[0])) * (BigInt(n[1]) - BigInt(e[1])) -
    (BigInt(t[1]) - BigInt(e[1])) * (BigInt(n[0]) - BigInt(e[0]))
  );
}
function Ge(e, t, n) {
  if (He(t, n, e) !== 0n) return !1;
  const i = BigInt(e[0]),
    s = BigInt(e[1]),
    r = BigInt(t[0]),
    o = BigInt(t[1]),
    a = BigInt(n[0]),
    c = BigInt(n[1]),
    m = r < a ? r : a,
    h = r > a ? r : a,
    f = o < c ? o : c,
    g = o > c ? o : c;
  return i >= m && i <= h && s >= f && s <= g;
}
function rt(e, t, n, i) {
  const s = e[0] > t[0] ? e[0] : t[0],
    r = e[0] < t[0] ? e[0] : t[0],
    o = n[0] > i[0] ? n[0] : i[0],
    a = n[0] < i[0] ? n[0] : i[0];
  if (s < a || o < r) return !1;
  const c = e[1] > t[1] ? e[1] : t[1],
    m = e[1] < t[1] ? e[1] : t[1],
    h = n[1] > i[1] ? n[1] : i[1],
    f = n[1] < i[1] ? n[1] : i[1];
  if (c < f || h < m) return !1;
  const g = He(n, i, e),
    u = He(n, i, t),
    S = He(e, t, n),
    A = He(e, t, i);
  return !!(
    (((g > 0n && u < 0n) || (g < 0n && u > 0n)) &&
      ((S > 0n && A < 0n) || (S < 0n && A > 0n))) ||
    (g === 0n && Ge(e, n, i)) ||
    (u === 0n && Ge(t, n, i)) ||
    (S === 0n && Ge(n, e, t)) ||
    (A === 0n && Ge(i, e, t))
  );
}
function rn(e) {
  const t = e.length;
  if (t < 3) return !1;
  if (!Re(e)) return on(e);
  if (Wt(e) === 0n) return !1;
  const n = new Set();
  for (let i = 0; i < t; i++) {
    const s = `${e[i][0]},${e[i][1]}`;
    if (n.has(s)) return !1;
    n.add(s);
  }
  for (let i = 0; i < t; i++) {
    const s = e[(i + t - 1) % t],
      r = e[i],
      o = e[(i + 1) % t],
      a = BigInt(s[0]) - BigInt(r[0]),
      c = BigInt(s[1]) - BigInt(r[1]),
      m = BigInt(o[0]) - BigInt(r[0]),
      h = BigInt(o[1]) - BigInt(r[1]);
    if (a * h - c * m === 0n && a * m + c * h > 0n) return !1;
  }
  for (let i = 0; i < t; i++) {
    const s = e[i],
      r = e[(i + 1) % t];
    for (let o = i + 2; o < t; o++) {
      if (i === 0 && o === t - 1) continue;
      const a = e[o],
        c = e[(o + 1) % t];
      if (rt(s, r, a, c)) return !1;
    }
  }
  return !0;
}
function on(e) {
  const t = e.length;
  if (e.some(([s, r]) => !Number.isFinite(s) || !Number.isFinite(r))) return !1;
  const n = new Set();
  let i = 0;
  for (let s = 0; s < t; s++) {
    const [r, o] = e[s],
      [a, c] = e[(s + 1) % t];
    if (r === a && o === c) return !1;
    const m = `${r},${o}`;
    if (n.has(m)) return !1;
    (n.add(m), (i += r * c - a * o));
    const [h, f] = e[(s + t - 1) % t],
      g = h - r,
      u = f - o,
      S = a - r,
      A = c - o;
    if (Math.abs(g * A - u * S) <= 1e-12 && g * S + u * A > 0) return !1;
  }
  if (Math.abs(i) <= 1e-12) return !1;
  for (let s = 0; s < t; s++) {
    const r = e[s],
      o = e[(s + 1) % t];
    for (let a = s + 2; a < t; a++)
      if (!(s === 0 && a === t - 1) && dn(r, o, e[a], e[(a + 1) % t]))
        return !1;
  }
  return !0;
}
function At(e, t) {
  const n = t.length;
  if (n < 3 || !Number.isInteger(e[0]) || !Number.isInteger(e[1]) || !Re(t))
    return !1;
  const i = BigInt(e[0]),
    s = BigInt(e[1]);
  let r = !1;
  for (let o = 0; o < n; o++) {
    const a = t[o],
      c = t[(o + 1) % n];
    if (Ge(e, a, c)) return !0;
    const m = BigInt(a[0]),
      h = BigInt(a[1]),
      f = BigInt(c[0]),
      g = BigInt(c[1]);
    if (h > s != g > s) {
      const u = g - h,
        S = (i - m) * u,
        A = (s - h) * (f - m);
      (u > 0n ? S < A : S > A) && (r = !r);
    }
  }
  return r;
}
function Tt(e, t) {
  if (e.length < 3 || t.length < 3 || !Re(e) || !Re(t)) return !1;
  const n = e.length,
    i = t.length;
  for (let s = 0; s < n; s++) {
    const r = e[s],
      o = e[(s + 1) % n];
    for (let a = 0; a < i; a++) if (rt(r, o, t[a], t[(a + 1) % i])) return !0;
  }
  return !!(At(e[0], t) || At(t[0], e));
}
function an(e) {
  if (Number.isInteger(e)) return { num: BigInt(e), den: 1n };
  const t = e.toString(),
    n = /^(-?\d+)(?:\.(\d+))?(?:[eE]([+-]?\d+))?$/.exec(t);
  if (!n) throw new Error(`Cannot convert non-finite number ${e} to rational`);
  const i = n[1],
    s = n[2] ?? "",
    r = n[3] ? parseInt(n[3], 10) : 0,
    o = i.startsWith("-") ? -1n : 1n,
    a = (i.startsWith("-") ? i.slice(1) : i) + s,
    c = r - s.length;
  let m = BigInt(a) * o,
    h = 1n;
  return (
    c >= 0 ? (m *= 10n ** BigInt(c)) : (h = 10n ** BigInt(-c)),
    { num: m, den: h }
  );
}
function Mt(e, t, n) {
  const i = BigInt(e[0]),
    s = BigInt(e[1]),
    r = BigInt(t[0]),
    o = BigInt(t[1]),
    a = BigInt(n[0]),
    c = BigInt(n[1]),
    m = a - r,
    h = c - o,
    f = i - r,
    g = s - o,
    u = m * m + h * h;
  if (u === 0n) return { num: f * f + g * g, den: 1n };
  const S = f * m + g * h;
  if (S <= 0n) return { num: f * f + g * g, den: 1n };
  if (S >= u) {
    const C = i - a,
      D = s - c;
    return { num: C * C + D * D, den: 1n };
  }
  const A = m * g - h * f;
  return { num: A * A, den: u };
}
function Yt(e, t, n, i = 1e-6) {
  const s = Math.max(0, n - i);
  if (!Re(e) || !Re(t)) return ln(e, t, s);
  if (s === 0) return !Tt(e, t);
  if (Tt(e, t)) return !1;
  const { num: r, den: o } = an(s),
    a = r * r,
    c = o * o,
    m = e.length,
    h = t.length;
  for (let f = 0; f < m; f++) {
    const g = e[f];
    for (let u = 0; u < h; u++) {
      const { num: S, den: A } = Mt(g, t[u], t[(u + 1) % h]);
      if (S * c < a * A) return !1;
    }
  }
  for (let f = 0; f < h; f++) {
    const g = t[f];
    for (let u = 0; u < m; u++) {
      const { num: S, den: A } = Mt(g, e[u], e[(u + 1) % m]);
      if (S * c < a * A) return !1;
    }
  }
  return !0;
}
function Et(e, t) {
  if (mt(e, t)) return 0;
  let n = 1 / 0;
  for (let i = 0; i < t.length; i++) {
    const s = t[i],
      r = t[(i + 1) % t.length],
      o = st(e[0], e[1], s[0], s[1], r[0], r[1]);
    o < n && (n = o);
  }
  return Math.sqrt(n);
}
function mt(e, t) {
  if (t.length < 3) return !1;
  let n = !1;
  for (let i = 0, s = t.length - 1; i < t.length; s = i++) {
    const r = t[s],
      o = t[i];
    if (st(e[0], e[1], r[0], r[1], o[0], o[1]) < 1e-16) return !0;
    if (r[1] > e[1] != o[1] > e[1]) {
      const c = ((o[0] - r[0]) * (e[1] - r[1])) / (o[1] - r[1]) + r[0];
      e[0] < c && (n = !n);
    }
  }
  return n;
}
function cn(e, t) {
  if (e.length < 3 || t.length < 3) return !1;
  const n = e.length,
    i = t.length;
  for (let s = 0; s < n; s++) {
    const r = e[s],
      o = e[(s + 1) % n];
    for (let a = 0; a < i; a++) if (un(r, o, t[a], t[(a + 1) % i])) return !0;
  }
  return mt(e[0], t) || mt(t[0], e);
}
function st(e, t, n, i, s, r) {
  const o = s - n,
    a = r - i,
    c = o * o + a * a;
  if (c === 0) return (e - n) ** 2 + (t - i) ** 2;
  const m = Math.max(0, Math.min(1, ((e - n) * o + (t - i) * a) / c));
  return (e - (n + m * o)) ** 2 + (t - (i + m * a)) ** 2;
}
function ln(e, t, n) {
  if (n < 0) return !0;
  if (cn(e, t)) return !1;
  if (n === 0) return !0;
  const i = e.length,
    s = t.length;
  for (let r = 0; r < i; r++) {
    const [o, a] = e[r],
      [c, m] = e[(r + 1) % i];
    for (let h = 0; h < s; h++) {
      const [f, g] = t[h],
        [u, S] = t[(h + 1) % s];
      if (
        Math.sqrt(st(o, a, f, g, u, S)) + 1e-10 < n ||
        Math.sqrt(st(f, g, o, a, c, m)) + 1e-10 < n
      )
        return !1;
    }
  }
  return !0;
}
function ve(e) {
  return Number.isInteger(e[0]) && Number.isInteger(e[1]);
}
function un(e, t, n, i) {
  if (
    Math.max(e[0], t[0]) < Math.min(n[0], i[0]) - 1e-5 ||
    Math.max(n[0], i[0]) < Math.min(e[0], t[0]) - 1e-5 ||
    Math.max(e[1], t[1]) < Math.min(n[1], i[1]) - 1e-5 ||
    Math.max(n[1], i[1]) < Math.min(e[1], t[1]) - 1e-5 ||
    (ve(e) && ve(t) && ve(n) && ve(i) && !rt(e, t, n, i))
  )
    return !1;
  const r = t[0] - e[0],
    o = t[1] - e[1],
    a = i[0] - n[0],
    c = i[1] - n[1],
    m = r * c - o * a;
  if (Math.abs(m) > 1e-12) {
    const h = ((n[0] - e[0]) * o - (n[1] - e[1]) * r) / m,
      f = ((n[0] - e[0]) * c - (n[1] - e[1]) * a) / m;
    return f >= -1e-9 && f <= 1 + 1e-9 && h >= -1e-9 && h <= 1 + 1e-9;
  }
  return (
    et(e, e, t, n, i) ||
    et(t, e, t, n, i) ||
    et(n, e, t, n, i) ||
    et(i, e, t, n, i)
  );
}
function et(e, t, n, i, s) {
  return e[0] >= Math.min(t[0], n[0]) - 1e-9 &&
    e[0] <= Math.max(t[0], n[0]) + 1e-9 &&
    e[1] >= Math.min(t[1], n[1]) - 1e-9 &&
    e[1] <= Math.max(t[1], n[1]) + 1e-9
    ? e[0] >= Math.min(i[0], s[0]) - 1e-9 &&
        e[0] <= Math.max(i[0], s[0]) + 1e-9 &&
        e[1] >= Math.min(i[1], s[1]) - 1e-9 &&
        e[1] <= Math.max(i[1], s[1]) + 1e-9
    : !1;
}
function dn(e, t, n, i) {
  if (ve(e) && ve(t) && ve(n) && ve(i) && !rt(e, t, n, i)) return null;
  const s = t[0] - e[0],
    r = t[1] - e[1],
    o = i[0] - n[0],
    a = i[1] - n[1],
    c = s * a - r * o;
  if (Math.abs(c) > 1e-12) {
    const h = ((n[0] - e[0]) * r - (n[1] - e[1]) * s) / c,
      f = ((n[0] - e[0]) * a - (n[1] - e[1]) * o) / c;
    return f >= -1e-9 && f <= 1 + 1e-9 && h >= -1e-9 && h <= 1 + 1e-9
      ? [e[0] + f * s, e[1] + f * r]
      : null;
  }
  const m = [e, t, n, i];
  for (const h of m) {
    const f =
        h[0] >= Math.min(e[0], t[0]) - 1e-9 &&
        h[0] <= Math.max(e[0], t[0]) + 1e-9 &&
        h[1] >= Math.min(e[1], t[1]) - 1e-9 &&
        h[1] <= Math.max(e[1], t[1]) + 1e-9,
      g =
        h[0] >= Math.min(n[0], i[0]) - 1e-9 &&
        h[0] <= Math.max(n[0], i[0]) + 1e-9 &&
        h[1] >= Math.min(n[1], i[1]) - 1e-9 &&
        h[1] <= Math.max(n[1], i[1]) + 1e-9;
    if (f && g) return h;
  }
  return null;
}
function kt(e) {
  return Number.isFinite(e) && e >= 0 && e < 360;
}
const Fn = 12e4,
  Lt = 67108864,
  Pt = new WeakMap(),
  Ot = new WeakMap();
function Wn(e) {
  let t = Ot.get(e);
  return (t === void 0 && ((t = rn(e)), Ot.set(e, t)), t);
}
function qn(e) {
  let t = Pt.get(e);
  return (
    (!t || t.signatureIds.size > Fn) &&
      ((t = { signatureIds: new Map(), results: new Map() }), Pt.set(e, t)),
    t
  );
}
function Xn(e, t) {
  const n = `${t.piece}|${t.rot}|${t.x}|${t.y}`;
  let i = e.signatureIds.get(n);
  return (
    i === void 0 && ((i = e.signatureIds.size), e.signatureIds.set(n, i)),
    i
  );
}
function Yn(e, t) {
  const n = [],
    i = e.g ?? 1,
    s = e.L,
    r = e.W,
    o =
      Number.isInteger(s) &&
      s > 0 &&
      Number.isInteger(r) &&
      r > 0 &&
      Number.isInteger(i) &&
      i >= 0;
  o ||
    n.push({
      code: "NON_INTEGER",
      message: `Kích thước tấm vải hoặc khe dao không hợp lệ (L=${s}, W=${r}, g=${i}).`,
      placements: [],
    });
  const a = new Map();
  for (let d = 0; d < t.placements.length; d++) {
    const v = t.placements[d].piece;
    let I = a.get(v);
    (I || ((I = []), a.set(v, I)), I.push(d));
  }
  const c = new Map(),
    m = new Set();
  let h = 0;
  for (const d of e.pieces) {
    c.has(d.id) || c.set(d.id, d);
    const v =
      d.circleRadius === void 0
        ? qt(d.polygon)
        : Math.PI * d.circleRadius * d.circleRadius;
    Number.isInteger(d.count) && d.count > 0 && (h += d.count * v);
    const I = a.get(d.id) ?? [],
      L =
        d.circleRadius === void 0 ||
        (Number.isFinite(d.circleRadius) && d.circleRadius > 0),
      T = Number.isInteger(d.count) && d.count > 0;
    if (!L || !T) {
      n.push({
        code: "NON_INTEGER",
        message: `Định nghĩa mảnh "${d.id}" có hình dạng hoặc số lượng không hợp lệ.`,
        placements: I,
      });
      continue;
    }
    if (!Wn(d.polygon)) {
      n.push({
        code: "NOT_SIMPLE",
        message: `Đa giác của mảnh "${d.id}" không phải đa giác đơn (tự cắt hoặc suy biến).`,
        placements: I,
      });
      continue;
    }
    m.add(d.id);
  }
  const f = [],
    g = qn(e.pieces);
  for (let d = 0; d < t.placements.length; d++) {
    const v = t.placements[d],
      I = c.get(v.piece);
    if (!I) {
      n.push({
        code: "UNKNOWN_PIECE",
        message: `Placement #${d} tham chiếu loại mảnh không tồn tại: "${v.piece}".`,
        placements: [d],
      });
      continue;
    }
    kt(v.rot) ||
      n.push({
        code: "BAD_ROTATION",
        message: `Placement #${d} (${v.piece}, bộ ${v.kit}) có góc xoay không hợp lệ: ${v.rot}°.`,
        placements: [d],
      });
    const T =
      Number.isFinite(v.x) &&
      Number.isFinite(v.y) &&
      Number.isInteger(v.kit) &&
      v.kit >= 0;
    if (
      (T ||
        n.push({
          code: "NON_INTEGER",
          message: `Placement #${d} (${v.piece}) có tọa độ hoặc chỉ số bộ không hợp lệ (x=${v.x}, y=${v.y}, kit=${v.kit}).`,
          placements: [d],
        }),
      !kt(v.rot) || !T || !m.has(v.piece))
    )
      continue;
    const oe = re(I.polygon, v.rot, v.x, v.y),
      W = Ve(oe),
      K =
        I.circleRadius === void 0
          ? void 0
          : [v.x + I.circleRadius, v.y + I.circleRadius],
      H =
        K && I.circleRadius !== void 0
          ? {
              minX: K[0] - I.circleRadius,
              minY: K[1] - I.circleRadius,
              maxX: K[0] + I.circleRadius,
              maxY: K[1] + I.circleRadius,
            }
          : W;
    (o &&
      (H.minX < -1e-6 ||
        H.minY < -1e-6 ||
        H.maxX > s + 1e-6 ||
        H.maxY > r + 1e-6) &&
      n.push({
        code: "OUT_OF_SHEET",
        message: `Placement #${d} (${v.piece}, bộ ${v.kit}) vượt ra ngoài tấm vải [0, ${s}] × [0, ${r}] (bbox [${W.minX}, ${W.maxX}] × [${W.minY}, ${W.maxY}]).`,
        placements: [d],
      }),
      f.push({
        idx: d,
        sigId: Xn(g, v),
        poly: oe,
        bbox: H,
        circleCenter: K,
        circleRadius: I.circleRadius,
      }));
  }
  if (Number.isInteger(i) && i >= 0) {
    const d = Math.max(0, i - 1e-6);
    for (let v = 0; v < f.length; v++) {
      const I = f[v];
      for (let L = v + 1; L < f.length; L++) {
        const T = f[L];
        if (
          i > 0
            ? I.bbox.maxX + d <= T.bbox.minX ||
              T.bbox.maxX + d <= I.bbox.minX ||
              I.bbox.maxY + d <= T.bbox.minY ||
              T.bbox.maxY + d <= I.bbox.minY
            : I.bbox.maxX < T.bbox.minX ||
              T.bbox.maxX < I.bbox.minX ||
              I.bbox.maxY < T.bbox.minY ||
              T.bbox.maxY < I.bbox.minY
        )
          continue;
        const W =
          I.sigId < T.sigId ? I.sigId * Lt + T.sigId : T.sigId * Lt + I.sigId;
        let K = g.results.get(W);
        if (
          (K === void 0 &&
            ((K =
              I.circleCenter && T.circleCenter
                ? Math.hypot(
                    I.circleCenter[0] - T.circleCenter[0],
                    I.circleCenter[1] - T.circleCenter[1],
                  ) +
                    1e-10 >=
                  (I.circleRadius ?? 0) + (T.circleRadius ?? 0) + d
                : I.circleCenter
                  ? Et(I.circleCenter, T.poly) + 1e-10 >=
                    (I.circleRadius ?? 0) + d
                  : T.circleCenter
                    ? Et(T.circleCenter, I.poly) + 1e-10 >=
                      (T.circleRadius ?? 0) + d
                    : Yt(I.poly, T.poly, i, 1e-6)),
            g.results.set(W, K)),
          !K)
        ) {
          const H = t.placements[I.idx],
            J = t.placements[T.idx];
          n.push({
            code: "GAP_VIOLATION",
            message: `Placement #${I.idx} (${H.piece}, bộ ${H.kit}) và #${T.idx} (${J.piece}, bộ ${J.kit}) vi phạm khe cách tối thiểu g=${i} mm.`,
            placements: [I.idx, T.idx],
          });
        }
      }
    }
  }
  const u = new Map();
  for (let d = 0; d < t.placements.length; d++) {
    const v = t.placements[d];
    if (!Number.isInteger(v.kit)) continue;
    let I = u.get(v.kit);
    (I || ((I = { indices: [], counts: new Map() }), u.set(v.kit, I)),
      I.indices.push(d),
      I.counts.set(v.piece, (I.counts.get(v.piece) ?? 0) + 1));
  }
  const S = [...u.keys()].sort((d, v) => d - v);
  for (const d of S) {
    const v = u.get(d);
    if (d < 0) {
      n.push({
        code: "INCOMPLETE_KIT",
        message: `Bộ ${d} có chỉ số bộ âm không hợp lệ.`,
        placements: v.indices,
      });
      continue;
    }
    const I = [];
    for (const L of e.pieces) {
      const T = v.counts.get(L.id) ?? 0;
      T !== L.count && I.push(`${L.id}: ${T}/${L.count}`);
    }
    for (const [L, T] of v.counts) c.has(L) || I.push(`${L}: ${T}/0`);
    I.length > 0 &&
      n.push({
        code: "INCOMPLETE_KIT",
        message: `Bộ ${d} không đủ/sai số lượng mảnh (${I.join(", ")}).`,
        placements: v.indices,
      });
  }
  const A = s * r;
  if (!(n.length === 0))
    return { valid: !1, n: 0, A: h, WA: A, util: 0, errors: n };
  const D = u.size,
    w = D * h,
    O = A - w,
    $ = A > 0 ? w / A : 0;
  return { valid: !0, n: D, A: h, WA: O, util: $, errors: n };
}
function Se(e) {
  const t = Number(e.toFixed(6));
  return Object.is(t, -0) ? 0 : t;
}
function Ft(e, t) {
  return {
    ...e,
    pieces: e.pieces.map((n, i) => ({
      ...n,
      id: `${t}::${n.id}`,
      label: n.label,
      shortLabel: n.shortLabel,
      displayCode: Jt(i),
    })),
  };
}
function is(e, t, n) {
  if (typeof t == "string") {
    const r = e.pieces.find((o) => o.id === t);
    if (r) return r;
  }
  if (typeof n != "string") return null;
  const i = e.pieces.filter((r) => r.id === n || r.label === n);
  if (i.length === 1) return i[0];
  if (i.length > 1) return null;
  const s = e.pieces.filter((r) =>
    !r.displayCode || !n.startsWith(r.displayCode)
      ? !1
      : /^\d+$/.test(n.slice(r.displayCode.length)),
  );
  return s.length === 1 ? s[0] : null;
}
function rs(e, t) {
  if (
    e.circleRadius !== void 0 &&
    Array.isArray(t.center) &&
    t.center.length === 2 &&
    t.center.every((n) => typeof n == "number" && Number.isFinite(n))
  )
    return {
      rotation: 0,
      x: Se(t.center[0] - e.circleRadius),
      y: Se(t.center[1] - e.circleRadius),
    };
  if (
    e.circleRadius === void 0 &&
    Array.isArray(t.vertices) &&
    t.vertices.length === e.polygon.length &&
    t.vertices.every(
      (n) =>
        Array.isArray(n) &&
        n.length === 2 &&
        n.every((i) => typeof i == "number" && Number.isFinite(i)),
    )
  ) {
    const n = t.vertices;
    for (const i of [0, 90, 180, 270]) {
      const s = re(e.polygon, i, 0, 0),
        r = Se(n[0][0] - s[0][0]),
        o = Se(n[0][1] - s[0][1]);
      if (
        re(e.polygon, i, r, o).every(
          ([c, m], h) =>
            Math.abs(c - n[h][0]) < 1e-5 && Math.abs(m - n[h][1]) < 1e-5,
        )
      )
        return { rotation: i, x: r, y: o };
    }
  }
  return typeof t.rotation == "number" &&
    Number.isFinite(t.rotation) &&
    typeof t.x == "number" &&
    Number.isFinite(t.x) &&
    typeof t.y == "number" &&
    Number.isFinite(t.y)
    ? { rotation: t.rotation, x: t.x, y: t.y }
    : null;
}
function Jt(e) {
  let t = e + 1,
    n = "";
  for (; t > 0;)
    (t--,
      (n = String.fromCharCode(65 + (t % 26)) + n),
      (t = Math.floor(t / 26)));
  return n;
}

// ---------------------------------------------------------------------------
// Adapted input parser (port of `dt` from the bundle, minus React presets / i18n).
// Web behaviour kept: L ?? 6000, W ?? 1500, count = quantity ?? count ?? 1, circle → 128-gon polygon
// (only used for centroid/radius; gap checks on circles are analytic), consecutive duplicate vertices
// removed, closing duplicate vertex removed. Deviation: web always uses g = 1 (GAP_MM constant) and
// ignores input `g`; we read input `g` when present (default 1). See docs/DECISIONS.md.
export class InputError extends Error {}
export function parseInput(text, sourceName = "input") {
  const i = typeof text === "string" ? JSON.parse(text) : text,
    s = i.L ?? 6e3,
    r = i.W ?? 1500;
  if (
    !Number.isFinite(s) ||
    !Number.isFinite(r) ||
    s <= 0 ||
    r <= 0 ||
    !Array.isArray(i.pieces) ||
    !i.pieces.length
  )
    throw new InputError("Input needs sheet size and non-empty pieces.");
  const a = i.pieces.map((c, m) => {
    if (!c.id) throw new InputError("Piece id missing.");
    let h;
    const f = c.radius !== void 0 || c.shape === "circle";
    if (f) {
      if (
        !Number.isInteger(c.radius) ||
        c.radius < 1 ||
        (c.x0 !== void 0 && !Number.isFinite(c.x0)) ||
        (c.y0 !== void 0 && !Number.isFinite(c.y0))
      )
        throw new InputError(`Invalid radius for piece ${c.id}`);
      const g = (c.x0 ?? 0) + c.radius,
        u = (c.y0 ?? 0) + c.radius;
      h = Array.from({ length: 128 }, (S, A) => [
        g + c.radius * Math.cos((A * Math.PI) / 64),
        u + c.radius * Math.sin((A * Math.PI) / 64),
      ]);
    } else {
      if (!Array.isArray(c.vertices) || c.vertices.length < 3)
        throw new InputError(`Invalid vertices for piece ${c.id}`);
      if (
        c.vertices.some(
          (g) =>
            !Array.isArray(g) ||
            g.length < 2 ||
            !Number.isFinite(g[0]) ||
            !Number.isFinite(g[1]),
        )
      )
        throw new InputError(`Invalid vertices for piece ${c.id}`);
      ((h = c.vertices.filter(
        (g, u, S) => u === 0 || g[0] !== S[u - 1][0] || g[1] !== S[u - 1][1],
      )),
        h.length > 1 &&
          h[0][0] === h[h.length - 1][0] &&
          h[0][1] === h[h.length - 1][1] &&
          h.pop());
    }
    return {
      id: c.id,
      label: c.id,
      shortLabel: c.id,
      count: c.quantity ?? c.count ?? 1,
      polygon: h,
      circleRadius: f ? c.radius : void 0,
    };
  });
  const preset = { sheetL: s, sheetW: r, gapMm: i.g ?? 1, pieces: a };
  // Web: Ft(dt(json), fileName) → ids become `${fileName}::${id}`, displayCode = A, B, C… by position.
  return Ft(preset, sourceName);
}

/** problem object as passed to Yn by the web (`_n`). */
export function toProblem(preset) {
  return {
    L: preset.sheetL,
    W: preset.sheetW,
    g: preset.gapMm,
    pieces: preset.pieces.map((t) => ({
      id: t.id,
      count: t.count,
      polygon: t.polygon,
      circleRadius: t.circleRadius,
    })),
  };
}

/** Port of the output-import step (`ct` in the bundle), without the 400-piece UI limit. */
export function parseOutput(preset, out) {
  if (!out || typeof out != "object" || !Array.isArray(out.placements))
    throw new InputError("Output must be an object with placements[].");
  return out.placements.map((P, te) => {
    if (!P || typeof P != "object") throw new InputError(`placement #${te} invalid`);
    const F = P,
      ie = is(preset, F.piece_ref, F.piece_id);
    if (!ie) throw new InputError(`Unknown piece_id "${String(F.piece_id ?? "")}" (placement #${te})`);
    const se = rs(ie, F);
    if (!Number.isInteger(F.set_id) || F.set_id < 0 || !se)
      throw new InputError(`placement #${te}: set_id must be integer >= 0 and pose must be parseable`);
    return { piece: ie.id, kit: F.set_id, rot: se.rotation, x: se.x, y: se.y };
  });
}

/**
 * Preset as the live web builds it when a file is uploaded with "Mở tệp JSON": `zt` renames every piece id to
 * A, B, C… by position, then `Ft(dt(json), file.name)` prefixes `${file.name}::`. The web also keeps its 5 sample
 * sets loaded, so a bare piece_id ("A", "A1", original id) is ambiguous or unknown there; only `piece_ref`
 * resolves (observed on it-hackathon-2026.vercel.app, 10/12/2026). Port of `zt` (bundle) + parseInput.
 */
export function webUploadPreset(text, fileName) {
  const t = typeof text === "string" ? JSON.parse(text) : structuredClone(text);
  if (!Array.isArray(t.pieces)) throw new InputError("JSON must contain pieces.");
  t.pieces = t.pieces.map((n, i) => ({ ...n, id: Jt(i) }));
  return parseInput(t, fileName);
}

export const MAX_PLACED_PIECES = 400;
export {
  Yn as validate, re as transform, rs, is, Yt, ln, kt, Wn, rn, qt as polygonArea,
  Xt as areaCentroid, gt as maxRadius, sn, Se, Jt as displayCode, Ft, Et, cn, st,
};

/** Full pipeline: input JSON text/object + output JSON text/object → result {valid,n,A,WA,util,errors}. */
export function checkFiles(inputText, outputText, sourceName = "input") {
  const preset = parseInput(inputText, sourceName);
  let items;
  try {
    items = parseOutput(preset, typeof outputText === "string" ? JSON.parse(outputText) : outputText);
  } catch (e) {
    const L = preset.sheetL, W = preset.sheetW;
    return { valid: false, n: 0, A: 0, WA: L * W, util: 0,
      errors: [{ code: "PARSE_ERROR", message: String(e.message ?? e) }] };
  }
  // piece_ref (web upload path): when present it must resolve on the web preset, by itself, to the same piece type
  const outObj = typeof outputText === "string" ? JSON.parse(outputText) : outputText;
  if (outObj.placements.some((P) => P && P.piece_ref !== undefined)) {
    const web = webUploadPreset(inputText, sourceName);
    for (let te = 0; te < outObj.placements.length; te++) {
      const P = outObj.placements[te];
      const w = P.piece_ref === undefined ? null : is(web, P.piece_ref, undefined);
      const local = preset.pieces.findIndex((q) => q.id === items[te].piece);
      if (!w || web.pieces.indexOf(w) !== local) {
        const L = preset.sheetL, W = preset.sheetW;
        return { valid: false, n: 0, A: 0, WA: L * W, util: 0,
          errors: [{ code: "PARSE_ERROR", message: `piece_ref "${String(P.piece_ref)}" (placement #${te}) does not resolve to the same piece on the web (expected "${sourceName}::${Jt(local)}")` }] };
      }
    }
  }
  const r = Yn(toProblem(preset), { placements: items });
  return { ...r, placedPieces: items.length, overWebLimit: items.length > MAX_PLACED_PIECES };
}
