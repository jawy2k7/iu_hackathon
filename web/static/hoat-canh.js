// Hoạt cảnh SVG cho tab "Thuật toán": vẽ lại từng bước của thuật toán từ dữ liệu thật của lần chạy lõi C++
// (/static/thuat-toan/hoat-canh.json, xuất bằng 1_ho-so-nop/thuat-toan-chinh/tao-hinh/xuat_hoat_canh.py).
// Mỗi hoạt cảnh là một danh sách cảnh {chu, ms, ve(p)}: ve(p) vẽ trạng thái ở tiến độ p ∈ [0, 1] của cảnh.
// Mảnh lưu dạng [loại, góc, x, y] (mm): đỉnh = Rot(góc) * đỉnh_riêng(loại) + (x, y), trục y hướng lên.
"use strict";

const HC_MAU = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"];
const HC_MUC = "#191919", HC_MUC2 = "#666666", HC_XAM = "#d9d9d9", HC_DO = "#dc3c3d", HC_NHAN = "#0f6e66";
const HC_SVG = "http://www.w3.org/2000/svg";
const HC = { data: null, dangTai: null };

function hcTaiDuLieu() {
  if (!HC.dangTai) {
    HC.dangTai = fetch("/static/thuat-toan/hoat-canh.json")
      .then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
      .then((d) => (HC.data = d));
  }
  return HC.dangTai;
}

// ---------------------------------------------------------------- tiện ích
function sv(tag, attrs = {}, cha = null) {
  const e = document.createElementNS(HC_SVG, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined) e.setAttribute(k, v);
  if (cha) cha.append(e);
  return e;
}
const duong = (pts) => "M" + pts.map((p) => `${p[0]} ${p[1]}`).join("L") + "Z";
const kep = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const noi = (a, b, p) => a + (b - a) * p;
const em = (p) => (p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2);   // chậm – nhanh – chậm
/** Tiến độ con trong đoạn [a, b] của p: dùng cho hiệu ứng lần lượt từng mảnh. */
const doan = (p, a, b) => kep((p - a) / (b - a));
const so = (x, nd = 1) => x.toLocaleString("vi-VN", { minimumFractionDigits: nd, maximumFractionDigits: nd });
const DO = 180 / Math.PI;

function noiGoc(a, b, p) {
  let d = b - a;
  while (d > Math.PI) d -= 2 * Math.PI;
  while (d < -Math.PI) d += 2 * Math.PI;
  return a + d * p;
}
function bienDoi(pts, th, x, y) {
  const c = Math.cos(th), s = Math.sin(th);
  return pts.map(([px, py]) => [c * px - s * py + x, s * px + c * py + y]);
}
function hopBao(dsDiem) {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const pts of dsDiem) for (const [x, y] of pts) {
    if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
  }
  return { x0, y0, x1, y1, w: x1 - x0, h: y1 - y0 };
}
function datTuThe(e, th, x, y) {
  e.setAttribute("transform", `translate(${x.toFixed(2)} ${y.toFixed(2)}) rotate(${(th * DO).toFixed(3)})`);
}
function datHop(e, b) {
  e.setAttribute("x", b.x0); e.setAttribute("y", b.y0); e.setAttribute("width", b.w); e.setAttribute("height", b.h);
}
const nhin = (e, a) => e.setAttribute("opacity", kep(a).toFixed(3));

/** Một mảnh: path vẽ theo đỉnh riêng, vị trí đặt bằng transform. */
function taoManh(cha, pts, ty, { xam = false, nen = 0.55 } = {}) {
  const mau = xam ? HC_XAM : HC_MAU[ty % 8];
  return sv("path", {
    d: duong(pts), fill: mau, "fill-opacity": xam ? 1 : nen, stroke: xam ? "#bdbdbd" : mau,
    "stroke-width": 1.1, "stroke-linejoin": "round", "vector-effect": "non-scaling-stroke",
  }, cha);
}
function taoKhung(cha, attrs = {}) {
  return sv("rect", { fill: "none", stroke: HC_MUC2, "stroke-width": 1.4, "vector-effect": "non-scaling-stroke", ...attrs }, cha);
}
/** Nhóm "thế giới": trục y hướng lên như hình vẽ kỹ thuật. Chữ đặt ngoài nhóm này, ở tọa độ (x, -y). */
const theGioi = (svg) => sv("g", { transform: "scale(1 -1)" }, svg);
function chu(cha, x, y, noiDung, { co = 40, dam = false, mau = HC_MUC, neo = "start" } = {}) {
  const t = sv("text", { x, y, "font-size": co, fill: mau, "text-anchor": neo, "font-weight": dam ? 700 : 400 }, cha);
  t.textContent = noiDung;
  return t;
}

// ---------------------------------------------------------------- các kịch bản
const HC_KICH_BAN = {
  /** Ý tưởng cốt lõi: xếp chặt một khối 3 bộ rồi nhân bản dọc tấm vải. */
  "tong-quan"(d, svg) {
    const { L, W } = d.tam, lg = d.lap_ghep, P = d.khoi.k3_tuan_hoan.len;
    const loc = d.loai.map((t) => t.goc);
    const hieuSuat = 100 * lg.n_bo * d.set_area / (L * W);
    svg.setAttribute("viewBox", `-60 ${-W - 300} ${L + 120} ${W + 390}`);
    const g = theGioi(svg);
    const tam = taoKhung(g, { x: 0, y: 0, width: L, height: W, fill: "#fbfaf6", "stroke-width": 1.6 });
    const thua = sv("rect", { x: lg.dai_dung, y: 0, width: L - lg.dai_dung, height: W, fill: "#e4e4e4" }, g);
    const manh = lg.khoi.map((c) => c.map((it) => ({ e: taoManh(g, loc[it[0]], it[0]), it })));
    const vien = taoKhung(g, { x: 0, y: 0, width: P, height: W, stroke: HC_NHAN, "stroke-width": 3.5, "stroke-dasharray": "9 6" });
    const tieuDe = chu(svg, 0, -W - 140, "", { co: 120, dam: true });
    const dem = chu(svg, L, -W - 140, "", { co: 120, dam: true, neo: "end", mau: HC_NHAN });
    const datDem = (n) => { dem.textContent = n ? `${n} bộ` : ""; };
    return {
      dau() {
        nhin(tam, 0); nhin(thua, 0); nhin(vien, 0); tieuDe.textContent = ""; datDem(0);
        manh.flat().forEach(({ e }) => nhin(e, 0));
      },
      canh: [
        { chu: "Tấm vải 6000 × 1500 mm. Mỗi bộ có 10 mảnh; cần xếp được nhiều bộ đủ nhất.", ms: 1800,
          ve(p) { nhin(tam, em(p)); tieuDe.textContent = "Tấm vải 6000 × 1500 mm"; } },
        { chu: "Không xếp 240 mảnh cùng lúc: chỉ xếp thật chặt một khối 3 bộ (30 mảnh).", ms: 3600,
          ve(p) {
            manh[0].forEach(({ e, it }, i) => {
              const q = em(doan(p, (i / 30) * 0.6, (i / 30) * 0.6 + 0.4));
              datTuThe(e, it[1] + (1 - q) * 0.8, it[2] + (1 - q) * 2600, it[3] + (1 - q) * 500);
              nhin(e, q);
            });
            nhin(vien, doan(p, 0.85, 1));
            tieuDe.textContent = "Khối 3 bộ"; datDem(p >= 1 ? 3 : 0);
          } },
        { chu: "Rồi nhân bản khối đó dọc tấm vải: mỗi bản sao thêm 3 bộ.", ms: 3800,
          ve(p) {
            let xong = 1;
            for (let c = 1; c < manh.length; c++) {
              const q = em(doan(p, ((c - 1) / (manh.length - 1)) * 0.82, ((c - 1) / (manh.length - 1)) * 0.82 + 0.18));
              for (const { e, it } of manh[c]) { datTuThe(e, it[1], it[2] - (1 - q) * P, it[3]); nhin(e, q); }
              if (q > 0.5) xong++;
            }
            nhin(vien, 1 - doan(p, 0, 0.15));
            tieuDe.textContent = "Nhân bản khối"; datDem(3 * xong);
          } },
        { chu: `Kết quả: ${lg.n_bo} bộ, dùng ${so(lg.dai_dung, 0)} / 6.000 mm, hiệu suất vải ${so(hieuSuat)} %. ` +
               `Cận trên đã chứng minh của đề là ${lg.can_tren} bộ.`, ms: 2200,
          ve(p) { nhin(thua, em(p)); tieuDe.textContent = `Hiệu suất vải ${so(hieuSuat)} %`; datDem(lg.n_bo); } },
      ],
    };
  },

  /** Bước 1: ba lớp hình của một mảnh và luật canh sợi ≤ 8°. */
  "tien-xu-ly"(d, svg) {
    const tx = d.tien_xu_ly, goc = tx.goc_de, th0 = tx.theta0, dt = d.loai[0].dien_tich;
    const b0 = hopBao([goc, bienDoi(goc, th0, 0, 0), tx.bao]);
    const m = 0.1 * b0.w;
    svg.setAttribute("viewBox", `${b0.x0 - m} ${-b0.y1 - 0.8 * m} ${b0.w + 2 * m} ${b0.h + 2.2 * m}`);
    const co = b0.w / 26;
    const g = theGioi(svg);
    const hop = sv("rect", { fill: "none", stroke: HC_MUC2, "stroke-width": 1.4, "vector-effect": "non-scaling-stroke" }, g);
    const xoay = sv("g", {}, g);
    const manh = sv("path", { d: duong(goc), fill: HC_MAU[0], "fill-opacity": 0.25, stroke: HC_MAU[0], "stroke-width": co / 9,
                              "stroke-linejoin": "round", pathLength: 1, "stroke-dasharray": "1 1" }, xoay);
    const bao = sv("path", { d: duong(tx.bao), fill: "none", stroke: HC_MUC, "stroke-width": 1.6, "stroke-dasharray": "7 5",
                             "vector-effect": "non-scaling-stroke" }, g);
    const dia = tx.dia.map(([cx, cy]) => sv("circle", { cx, cy, r: 0, fill: "none", stroke: HC_MAU[1], "stroke-width": 1.4,
                                                       "vector-effect": "non-scaling-stroke" }, g));
    const nhanHop = chu(svg, 0, -b0.y0 + m * 0.75, "", { co, neo: "middle", mau: HC_MUC2 });
    const nhanTren = chu(svg, b0.x0 - m * 0.6, -b0.y1 - m * 0.3, "", { co: co * 1.05, dam: true });
    let phi = 0;
    const capNhatHop = () => {
      const b = hopBao([bienDoi(goc, phi, 0, 0)]);
      datHop(hop, b);
      nhanHop.setAttribute("x", (b.x0 + b.x1) / 2);
      nhanHop.textContent = `hộp bao ${so(b.w, 0)} × ${so(b.h, 0)} mm = ${so((b.w * b.h) / 100, 0)} cm²`;
    };
    const dat = (goc_) => { phi = goc_; xoay.setAttribute("transform", `rotate(${(phi * DO).toFixed(3)})`); capNhatHop(); };
    const doLech = Math.abs(th0 * DO);
    return {
      dau() {
        dat(0); manh.setAttribute("stroke-dashoffset", 1); manh.setAttribute("fill-opacity", 0);
        nhin(hop, 0); nhin(nhanHop, 0); nhin(bao, 0); dia.forEach((c) => c.setAttribute("r", 0));
        nhanTren.textContent = "";
      },
      canh: [
        { chu: `Mảnh ${d.loai[0].id} như đề cho: đa giác ${tx.n_goc} đỉnh.`, ms: 2000,
          ve(p) {
            manh.setAttribute("stroke-dashoffset", (1 - em(p)).toFixed(3));
            manh.setAttribute("fill-opacity", (0.25 * doan(p, 0.5, 1)).toFixed(3));
            nhanTren.textContent = `${d.loai[0].id}: ${tx.n_goc} đỉnh`;
          } },
        { chu: "Hộp bao chữ nhật quanh mảnh theo trục tấm vải.", ms: 1400,
          ve(p) { nhin(hop, em(p)); nhin(nhanHop, em(p)); } },
        { chu: `Mảnh lệch trục ${so(doLech)}° (không quá 8°), nên được xoay theo hộp bao nhỏ nhất: hộp bao nhỏ lại.`, ms: 2800,
          ve(p) { dat(th0 * em(p)); nhanTren.textContent = `xoay ${so(doLech * em(p))}°`; } },
        { chu: `Đường bao rút gọn (nét đứt) chỉ ${tx.n_bao} đỉnh, diện tích tăng ${so(tx.tang_dien_tich, 2)} %, ` +
               "luôn chứa trọn mảnh gốc.", ms: 2400,
          ve(p) {
            nhin(bao, em(p)); nhin(hop, 1 - 0.75 * em(p)); nhin(nhanHop, 1 - 0.75 * em(p));
            nhanTren.textContent = `bao ngoài: ${tx.n_bao} đỉnh`;
          } },
        { chu: `${tx.dia.length} đĩa nội tiếp dùng để đo nhanh hai mảnh chồng nhau sâu bao nhiêu.`, ms: 2600,
          ve(p) {
            dia.forEach((c, i) => {
              const q = em(doan(p, (i / dia.length) * 0.7, (i / dia.length) * 0.7 + 0.3));
              c.setAttribute("r", (tx.dia[i][2] * q).toFixed(2));
            });
            nhanTren.textContent = `${tx.dia.length} đĩa nội tiếp`;
          } },
      ],
    };
  },

  /** Bước 2: hai mảnh cùng loại, xoay 180° rồi trượt vào nhau thành một cặp lồng khít. */
  "ghep-cap"(d, svg) {
    const cap = d.cap, [A, B] = cap.parts, loc = d.loai[A[0]].goc, dt = d.loai[A[0]].dien_tich;
    const bLe = hopBao([bienDoi(loc, A[1], 0, 0)]);
    const fillLe = dt / (bLe.w * bLe.h);
    const B0 = [B[0], A[1], A[2] + bLe.w + 0.25 * bLe.w, A[3]];   // vị trí xuất phát: đặt bên phải, cùng hướng
    const dsDiem = (ts) => ts.map((t) => bienDoi(loc, t[1], t[2], t[3]));
    // Đường đi của mảnh thứ hai: nhấc lên cho đáy cao hơn đỉnh mảnh đầu, trượt ngang, rồi hạ thẳng xuống.
    // Hai mảnh lồng nhau theo chiều đứng nên hạ thẳng xuống thì không lúc nào chồng lên nhau.
    const bA = hopBao(dsDiem([A])), bBf = hopBao(dsDiem([B]));
    const yNhac = B[3] + Math.max(0, bA.y1 - bBf.y0) + 0.12 * bA.h;
    const bv = hopBao(dsDiem([A, B, B0, [B[0], B[1], B0[2], B0[3]], [B[0], B[1], B0[2], yNhac], [B[0], B[1], B[2], yNhac]]));
    const m = 0.08 * bv.w;
    const co = bv.w / 30;
    // Cảnh cuối lia khung sang cho cặp mảnh nằm giữa (chỗ trống bên phải chỉ dùng lúc mảnh thứ hai bay vào).
    const bCap = hopBao(dsDiem([A, B]));
    const vbX0 = bv.x0 - m, vbX1 = (bCap.x0 + bCap.x1) / 2 - (bv.w + 2 * m) / 2;
    const datKhung = (q) => {
      const x = noi(vbX0, vbX1, q);
      svg.setAttribute("viewBox", `${x.toFixed(2)} ${-bv.y1 - m - co * 2.2} ${bv.w + 2 * m} ${bv.h + 2 * m + co * 3.6}`);
      nhan.setAttribute("x", (x + m * 0.5).toFixed(2));
    };
    const g = theGioi(svg);
    const hopA = taoKhung(g, { "stroke-dasharray": "6 4", stroke: "#9aa3ad" });
    const hopB = taoKhung(g, { "stroke-dasharray": "6 4", stroke: "#9aa3ad" });
    const hopCap = taoKhung(g, { "stroke-width": 2 });
    const eA = taoManh(g, loc, A[0]), eB = taoManh(g, loc, B[0]);
    datTuThe(eA, A[1], A[2], A[3]);
    const nhan = chu(svg, bv.x0 - m * 0.5, -bv.y1 - m - co * 0.6, "", { co, dam: true });
    datKhung(0);
    const tuThe = { th: B0[1], x: B0[2], y: B0[3] };
    const capNhat = (hienCap) => {
      datTuThe(eB, tuThe.th, tuThe.x, tuThe.y);
      datHop(hopA, hopBao([bienDoi(loc, A[1], A[2], A[3])]));
      datHop(hopB, hopBao([bienDoi(loc, tuThe.th, tuThe.x, tuThe.y)]));
      const b = hopBao([bienDoi(loc, A[1], A[2], A[3]), bienDoi(loc, tuThe.th, tuThe.x, tuThe.y)]);
      datHop(hopCap, b);
      if (hienCap) nhan.textContent = `cả cặp lấp ${so((100 * 2 * dt) / (b.w * b.h))} % hộp bao`;
    };
    return {
      dau() {
        Object.assign(tuThe, { th: B0[1], x: B0[2], y: B0[3] });
        datKhung(0); capNhat(false); [eA, eB, hopA, hopB, hopCap].forEach((e) => nhin(e, 0));
        hopCap.setAttribute("stroke", HC_MUC2); nhan.textContent = "";
      },
      canh: [
        { chu: `Hai mảnh ${d.loai[A[0]].id} đặt riêng: mỗi mảnh chỉ lấp ${so(100 * fillLe)} % hộp bao của nó.`, ms: 2200,
          ve(p) {
            [eA, eB].forEach((e) => nhin(e, em(p))); [hopA, hopB].forEach((e) => nhin(e, doan(p, 0.4, 1)));
            nhan.textContent = `mỗi mảnh lấp ${so(100 * fillLe)} % hộp bao`;
          } },
        { chu: "Xoay mảnh thứ hai 180°.", ms: 1800,
          ve(p) { tuThe.th = noi(B0[1], B[1], em(p)); capNhat(false); } },
        { chu: "Đưa mảnh thứ hai vào sát mảnh đầu, vẫn cách ít nhất 1 mm: hai mảnh cài vào nhau, hộp bao chung nhỏ lại.", ms: 3600,
          ve(p) {
            const len = em(doan(p, 0, 0.28)), sang = em(doan(p, 0.28, 0.66)), xuong = em(doan(p, 0.66, 1));
            Object.assign(tuThe, { th: B[1], x: noi(B0[2], B[2], sang), y: noi(noi(B0[3], yNhac, len), B[3], xuong) });
            [hopA, hopB].forEach((e) => nhin(e, 1 - doan(p, 0.6, 0.8))); nhin(hopCap, doan(p, 0.66, 0.9));
            capNhat(p >= 0.66);
          } },
        { chu: `Cặp thành một mảnh cứng: lấp ${so(100 * cap.fill_cap)} % hộp bao, hơn mảnh lẻ ${so(100 * cap.gain)} điểm. ` +
               `Đề này có ${cap.n_cap} cặp như vậy.`, ms: 2000,
          ve(p) { datKhung(em(doan(p, 0, 0.6))); hopCap.setAttribute("stroke", p > 0.2 ? HC_NHAN : HC_MUC2); nhin(hopCap, 1); } },
      ],
    };
  },

  /** Bước 2: SPOON v2, các dải cong lồng vào nhau như một chồng thìa. */
  "spoon"(d, svg) {
    const s = d.spoon, ch = s.chong[s.chong.length - 1], loc = s.loai.goc, ty = s.loai.idx;
    const parts = ch.parts;
    const buoc = [parts[1][2] - parts[0][2], parts[1][3] - parts[0][3]];
    const dai = Math.hypot(...buoc);
    const huong = [buoc[0] / dai, buoc[1] / dai];
    const bLe = hopBao([bienDoi(loc, parts[0][1], parts[0][2], parts[0][3])]);
    const lech = 1.3 * bLe.h;                            // mỗi dải rơi vào từ ngay phía trên chồng
    const bChong = hopBao([...parts.map((t) => bienDoi(loc, t[1], t[2], t[3])), ch.bao]);
    const tatCa = hopBao([...parts.map((t) => bienDoi(loc, t[1], t[2], t[3])), ch.bao,
      bienDoi(loc, parts.at(-1)[1], parts.at(-1)[2] + huong[0] * lech, parts.at(-1)[3] + huong[1] * lech)]);
    // Bên trái: một dải lẻ đứng yên để so sánh, đặt giữa theo chiều cao của chồng.
    const dx = -1.45 * bChong.w, dy = (bChong.y0 + bChong.y1) / 2 - (bLe.y0 + bLe.y1) / 2;
    const le = [parts[0][1], parts[0][2] + dx, parts[0][3] + dy];
    const bLeTrai = hopBao([bienDoi(loc, ...le)]);
    const x0 = bLeTrai.x0, x1 = tatCa.x1, w = x1 - x0;
    const m = 0.06 * w, co = w / 34;
    svg.setAttribute("viewBox", `${x0 - m} ${-tatCa.y1 - co * 2.2} ${w + 2 * m} ${tatCa.h + co * 2.2 + m}`);
    const g = theGioi(svg);
    const hopLe = taoKhung(g, { "stroke-width": 1.8 });
    const manhLe = taoManh(g, loc, ty, { nen: 0.65 });
    datTuThe(manhLe, ...le); datHop(hopLe, bLeTrai);
    const hop = taoKhung(g, { "stroke-width": 1.8 });
    const bao = sv("path", { d: duong(ch.bao), fill: "none", stroke: HC_MUC, "stroke-width": 2, "stroke-dasharray": "8 5",
                             "vector-effect": "non-scaling-stroke" }, g);
    const manh = parts.map(() => taoManh(g, loc, ty, { nen: 0.65 }));
    const yNhan = -tatCa.y1 - co * 0.8;
    const nhanLe = chu(svg, (bLeTrai.x0 + bLeTrai.x1) / 2, yNhan, `1 dải: lấp ${so(100 * s.fill_le)} % hộp bao`,
                       { co, dam: true, neo: "middle" });
    const nhan = chu(svg, (bChong.x0 + bChong.x1) / 2, yNhan, "", { co, dam: true, neo: "middle" });
    const daDen = new Array(parts.length).fill(0);
    const capNhatHop = () => {
      const den = parts.filter((_, i) => daDen[i] >= 1);
      if (!den.length) { nhin(hop, 0); nhan.textContent = ""; return; }
      const b = hopBao(den.map((t) => bienDoi(loc, t[1], t[2], t[3])));
      datHop(hop, b); nhin(hop, 1);
      nhan.textContent = `${den.length} dải: lấp ${so((100 * den.length * s.loai.dien_tich) / (b.w * b.h))} % hộp bao`;
    };
    const datDai = (i, q) => {
      const t = parts[i];
      datTuThe(manh[i], t[1], t[2] + huong[0] * lech * (1 - q), t[3] + huong[1] * lech * (1 - q));
      nhin(manh[i], Math.min(1, 2 * q)); daDen[i] = q;
    };
    return {
      dau() {
        parts.forEach((_, i) => datDai(i, 0)); capNhatHop(); nhin(bao, 0);
        [manhLe, hopLe, nhanLe].forEach((e) => nhin(e, 0));
        hop.setAttribute("stroke", HC_MUC2); hopLe.setAttribute("stroke", HC_MUC2);
      },
      canh: [
        { chu: `Dải cạp cong hình chữ C (${s.loai.id}, đề ${d.de_spoon}): đặt riêng chỉ lấp ${so(100 * s.fill_le)} % hộp bao.`,
          ms: 2400, ve(p) { nhin(manhLe, em(doan(p, 0, 0.5))); nhin(hopLe, doan(p, 0.4, 0.8)); nhin(nhanLe, doan(p, 0.5, 1)); } },
        { chu: "Các dải cùng loại lồng sát vào nhau như một chồng thìa, vẫn đủ khe 1 mm giữa hai dải.", ms: 5200,
          ve(p) {
            for (let i = 0; i < parts.length; i++) {
              const a = (i / parts.length) * 0.88;
              datDai(i, em(doan(p, a, a + 0.12)));
            }
            capNhatHop();
          } },
        { chu: `Đường bao chung (nét đứt) chỉ ${ch.bao.length} đỉnh thay cho ${so(ch.n_dinh_goc, 0)} đỉnh gốc, nên tìm kiếm vẫn nhanh.`,
          ms: 2400, ve(p) { nhin(bao, em(p)); nhin(hop, 1 - 0.7 * em(p)); } },
        { chu: `Cả chồng ${ch.n} dải là một khối cứng: lấp hộp bao tốt hơn dải lẻ ${so(100 * ch.gain)} điểm %.`, ms: 2200,
          ve(p) { nhin(hop, 1); hop.setAttribute("stroke", p > 0.2 ? HC_NHAN : HC_MUC2); } },
      ],
    };
  },

  /** Bước 3: ép khối ngắn lại, rồi GLS dời mảnh tới khi hết chồng lấn. Vẽ xoay ngang cho dễ nhìn. */
  "ep-tach"(d, svg) {
    const et = d.ep_tach, W = d.tam.W, loc = d.loai.map((t) => t.goc);
    const [s0, s1, s2] = et.items, [l0, l1, l2] = et.len;
    const co = 46;
    // Xoay 90°: chiều dài khối theo chiều dọc màn hình, bề rộng tấm 1500 mm theo chiều ngang.
    svg.setAttribute("viewBox", `-40 -150 ${W + 520} ${l0 + 260}`);
    const g = sv("g", { transform: "matrix(0 1 1 0 0 0)" }, svg);
    const khung = taoKhung(g, { x: 0, y: 0, height: W, "stroke-width": 2 });
    const manh = s0.map((it) => taoManh(g, loc[it[0]], it[0]));
    const vp = new Set(et.vi_pham);
    const vien = s0.map((it, i) => (vp.has(i) ? sv("path", { d: duong(loc[it[0]]), fill: "none", stroke: HC_DO, "stroke-width": 2.6,
                                                                "vector-effect": "non-scaling-stroke" }, g) : null));
    const thuoc = sv("path", { fill: "none", stroke: HC_MUC, "stroke-width": 1.4, "vector-effect": "non-scaling-stroke" }, svg);
    const nhanDai = chu(svg, W + 50, 0, "", { co, dam: true });
    const nhanVp = chu(svg, W + 50, 0, "", { co: co * 0.85, mau: HC_DO });
    const tieuDe = chu(svg, 0, -70, "", { co, dam: true });
    const dat = (i, it) => { datTuThe(manh[i], it[1], it[2], it[3]); if (vien[i]) datTuThe(vien[i], it[1], it[2], it[3]); };
    const datDai = (len) => {
      khung.setAttribute("width", len);
      thuoc.setAttribute("d", `M${W + 12} 0H${W + 40}M${W + 26} 0V${len}M${W + 12} ${len}H${W + 40}`);
      nhanDai.setAttribute("y", len); nhanDai.textContent = `dài ${so(len)} mm`;
      nhanVp.setAttribute("y", len + co * 1.2);
    };
    const tron = (a, b, q) => [a[0], noiGoc(a[1], b[1], q), noi(a[2], b[2], q), noi(a[3], b[3], q)];
    return {
      dau() {
        s0.forEach((it, i) => dat(i, it)); manh.forEach((e) => nhin(e, 0)); vien.forEach((e) => e && nhin(e, 0));
        datDai(l0); nhin(khung, 0); khung.setAttribute("stroke", HC_MUC2); nhanVp.textContent = ""; tieuDe.textContent = "";
        nhanVp.setAttribute("fill", HC_DO);
      },
      canh: [
        { chu: `Khối 3 bộ hợp lệ, dài ${so(l0)} mm (vẽ xoay ngang: chiều dài khối theo chiều dọc).`, ms: 1800,
          ve(p) { manh.forEach((e) => nhin(e, em(p))); nhin(khung, em(p)); tieuDe.textContent = "1. Khối hợp lệ"; } },
        { chu: `Ép: rút ngắn khối 1 %, còn ${so(l1)} mm. Các mảnh bị dồn lại; viền đỏ là mảnh chồng lên mảnh khác hoặc cách dưới 1 mm.`, ms: 2600,
          ve(p) {
            const q = em(doan(p, 0, 0.75));
            s0.forEach((it, i) => dat(i, tron(it, s1[i], q))); datDai(noi(l0, l1, q));
            vien.forEach((e) => e && nhin(e, doan(p, 0.75, 1)));
            nhanVp.textContent = p > 0.75 ? `${et.vi_pham.length} mảnh vi phạm khe` : "";
            tieuDe.textContent = "2. Ép ngắn lại";
          } },
        { chu: "Tách bằng GLS: lần lượt dời từng mảnh tới vị trí ít chồng lấn nhất; cặp nào chồng lâu thì bị phạt nặng dần.",
          ms: 4800,
          ve(p) {
            const n = s1.length;
            let con = 0;
            s1.forEach((it, i) => {
              const a = (i / n) * 0.75, q = em(doan(p, a, a + 0.25));
              dat(i, tron(it, s2[i], q));
              if (vien[i]) { nhin(vien[i], 1 - q); if (q < 1) con++; }
            });
            nhanVp.textContent = con ? `còn ${con} mảnh vi phạm` : "0 mảnh vi phạm";
            tieuDe.textContent = "3. GLS tách chồng lấn";
          } },
        { chu: `Hết chồng lấn: giữ chiều dài mới ${so(l2)} mm. Vòng ép – tách lặp lại tới hết giờ.`, ms: 2000,
          ve(p) {
            khung.setAttribute("stroke", HC_NHAN); nhanVp.setAttribute("fill", HC_NHAN);
            nhanVp.textContent = "0 mảnh vi phạm"; tieuDe.textContent = "Khối hợp lệ, ngắn hơn";
          } },
      ],
    };
  },

  /** Bước 3–4: khối thẳng và khối tuần hoàn cài răng lược với bản sao của chính nó. */
  "tuan-hoan"(d, svg) {
    const { W } = d.tam, st = d.khoi.k3, ph = d.khoi.k3_tuan_hoan, P = ph.len, loc = d.loai.map((t) => t.goc);
    const matDo = (100 * ph.k * d.set_area) / (W * P);
    const co = 78;
    const bTH = hopBao(ph.items.map((it) => bienDoi(loc[it[0]], it[1], it[2], it[3])));
    const x0 = Math.min(bTH.x0, 0) - P - 40, x1 = Math.max(bTH.x1, P) + P + 40;
    svg.setAttribute("viewBox", `${x0} ${-W - co * 2.3} ${x1 - x0} ${W + co * 3.9}`);
    const g = sv("g", { transform: "scale(1 -1)" }, svg);
    const veKhoi = (cha, xam) => ph.items.map((it) => {
      const e = taoManh(cha, loc[it[0]], it[0], { xam }); datTuThe(e, it[1], it[2], it[3]); return e; });
    const traiG = sv("g", {}, g), phaiG = sv("g", {}, g);
    veKhoi(traiG, true); veKhoi(phaiG, true);
    const traiMau = sv("g", { transform: `translate(${-P} 0)` }, g), phaiMau = sv("g", { transform: `translate(${P} 0)` }, g);
    veKhoi(traiMau, false); veKhoi(phaiMau, false);
    const thang = st.items.map((it) => { const e = taoManh(g, loc[it[0]], it[0]); datTuThe(e, it[1], it[2], it[3]); return e; });
    const tuan = veKhoi(g, false);
    const vach = taoKhung(g, { x: 0, y: 0, width: st.len, height: W, stroke: HC_MUC, "stroke-width": 3 });
    const duongNet = (x) => sv("line", { x1: x, x2: x, y1: -20, y2: W + 20, stroke: HC_MUC, "stroke-width": 2.4,
                                         "stroke-dasharray": "10 7", "vector-effect": "non-scaling-stroke" }, g);
    const net = [0, P].map(duongNet), netNgoai = [-P, 2 * P].map(duongNet);
    // Phần thò ra ngoài hai đầu dải bản sao: chỉ mất một lần cho cả tấm.
    const thoTrai = sv("rect", { x: bTH.x0 - P, y: 0, width: Math.max(0, -P - (bTH.x0 - P)), height: W, fill: HC_DO, "fill-opacity": 0.12 }, g);
    const thoPhai = sv("rect", { x: 2 * P, y: 0, width: Math.max(0, bTH.x1 + P - 2 * P), height: W, fill: HC_DO, "fill-opacity": 0.12 }, g);
    const tieuDe = chu(svg, P / 2, -W - co * 0.9, "", { co, dam: true, neo: "middle" });
    const nhanP = chu(svg, P / 2, co * 1.2, "", { co: co * 0.85, neo: "middle", mau: HC_MUC2 });
    const nhanNgoai = [-P / 2, 1.5 * P].map((x) => chu(svg, x, co * 1.2, "", { co: co * 0.85, neo: "middle", mau: HC_MUC2 }));
    const datBanSao = (q) => {
      const xa = (1 - q) * 0.5 * P;
      traiG.setAttribute("transform", `translate(${-P - xa} 0)`); phaiG.setAttribute("transform", `translate(${P + xa} 0)`);
      nhin(traiG, q); nhin(phaiG, q);
    };
    const datMau = (q) => {
      [traiMau, phaiMau].forEach((e) => nhin(e, q)); netNgoai.forEach((e) => nhin(e, q));
      if (q > 0) [traiG, phaiG].forEach((e) => nhin(e, 1 - q));     // bản xám nhường chỗ cho bản màu
      [thoTrai, thoPhai].forEach((e) => nhin(e, doan(q, 0.5, 1)));
      nhanNgoai.forEach((e) => { e.textContent = q > 0.5 ? `P = ${so(P)} mm` : ""; });
    };
    return {
      dau() {
        thang.forEach((e) => nhin(e, 0)); tuan.forEach((e) => nhin(e, 0)); nhin(vach, 0); net.forEach((e) => nhin(e, 0));
        datBanSao(0); datMau(0); tieuDe.textContent = ""; nhanP.textContent = "";
      },
      canh: [
        { chu: `Khối thẳng 3 bộ dài ${so(st.len)} mm: hai vách đứng chặn hai đầu, mảnh không được thò qua vách.`, ms: 2300,
          ve(p) { thang.forEach((e) => nhin(e, em(p))); nhin(vach, em(p)); tieuDe.textContent = "Khối thẳng"; } },
        { chu: "Khối tuần hoàn bỏ hai vách: mảnh được thò qua biên. Nét đứt là ranh giới một chu kỳ P.", ms: 2500,
          ve(p) {
            const q = em(p);
            thang.forEach((e) => nhin(e, 1 - q)); tuan.forEach((e) => nhin(e, q));
            nhin(vach, 1 - q); net.forEach((e) => nhin(e, q));
            tieuDe.textContent = "Khối tuần hoàn"; nhanP.textContent = p > 0.5 ? `P = ${so(P)} mm` : "";
          } },
        { chu: "Đổi lại, mảnh phải tránh cả bản sao của chính khối dịch đi ±P (màu xám): phần thò ra phải lọt vào chỗ trống của bản bên cạnh.",
          ms: 3400, ve(p) { datBanSao(em(p)); } },
        { chu: `Nhân bản thì các bản sao cài răng lược vào nhau, mật độ mỗi chu kỳ ${so(matDo)} %. ` +
               "Phần thò ra (tô đỏ) chỉ mất một lần ở hai đầu cả dải.", ms: 2600,
          ve(p) { datBanSao(1); datMau(em(p)); tieuDe.textContent = "3 bản sao liền nhau"; } },
      ],
    };
  },

  /** Bước 5: bài toán cái túi chọn tổ hợp khối, và vì sao chưa lên được 25 bộ. */
  "lap-ghep"(d, svg) {
    const { L, W } = d.tam, lg = d.lap_ghep, k2 = d.khoi.k2, k3 = d.khoi.k3, k4 = d.khoi.k4;
    const loc = d.loai.map((t) => t.goc);
    const Y = W + 520;                     // mép trên của tấm vải (tọa độ màn hình)
    const co = 120, n3 = lg.khoi.length;
    const dai25 = (n3 - 1) * k3.len + k4.len;
    const hieuSuat = (100 * lg.n_bo * d.set_area) / (L * W);
    // Khung nhìn: lúc đầu thấy cả hàng ứng viên lẫn tấm vải; khi các khối đã xuống tấm thì phóng to vào tấm vải.
    const datKhung = (q) => svg.setAttribute("viewBox",
      `-80 ${noi(-260, Y - 260, q).toFixed(1)} ${L + 320} ${noi(Y + W + 480, W + 480, q).toFixed(1)}`);
    datKhung(0);
    const ungVien = [[k2, 0], [k3, k2.len + 260], [k4, k2.len + k3.len + 520]];
    const hopUV = ungVien.map(([k, x]) => {
      const r = sv("rect", { x, y: 0, width: k.len, height: W, fill: "#e3f2ef", stroke: HC_NHAN, "stroke-width": 2, rx: 14,
                             "vector-effect": "non-scaling-stroke" }, svg);
      const t1 = chu(svg, x + k.len / 2, W / 2 - 20, `${k.k} bộ`, { co: co * 1.7, dam: true, neo: "middle", mau: HC_NHAN });
      const t2 = chu(svg, x + k.len / 2, W / 2 + co * 1.5, `${so(k.len, 0)} mm`, { co: co * 1.2, neo: "middle", mau: HC_MUC2 });
      return [r, t1, t2];
    });
    const tieuDeUV = chu(svg, 0, -90, "Ba khối tốt nhất sau giai đoạn B", { co: co * 1.4, dam: true });
    const tam = taoKhung(svg, { x: 0, y: Y, width: L, height: W, fill: "#fbfaf6", "stroke-width": 2 });
    const thuoc = [0, 1000, 2000, 3000, 4000, 5000, 6000].map((x) =>
      chu(svg, x, Y + W + co * 1.25, `${so(x, 0)}`, { co: co * 0.8, neo: "middle", mau: HC_MUC2 }));
    const g = sv("g", { transform: `translate(0 ${Y + W}) scale(1 -1)` }, svg);
    const manh = lg.khoi.flat().map((it) => { const e = taoManh(g, loc[it[0]], it[0]); datTuThe(e, it[1], it[2], it[3]); return e; });
    const khoi = Array.from({ length: n3 }, () => {
      const r = sv("rect", { y: Y, height: W, width: k3.len, fill: "#e3f2ef", stroke: HC_NHAN, "stroke-width": 2, rx: 10,
                             "vector-effect": "non-scaling-stroke" }, svg);
      const t = chu(svg, 0, Y + W / 2 + co * 0.45, "3 bộ", { co: co * 1.1, dam: true, neo: "middle", mau: HC_NHAN });
      return [r, t];
    });
    const tran = sv("rect", { x: L, y: Y - 30, width: 0, height: W + 60, fill: HC_DO, "fill-opacity": 0.25, stroke: HC_DO,
                              "stroke-width": 2.5, "vector-effect": "non-scaling-stroke" }, svg);
    const mepPhai = sv("line", { x1: L, x2: L, y1: Y - 90, y2: Y + W + 40, stroke: HC_MUC, "stroke-width": 3, "vector-effect": "non-scaling-stroke" }, svg);
    const nhan = chu(svg, L, Y - 110, "", { co, dam: true, neo: "end" });
    const datKhoi = (i, x, rong, a, mau = HC_NHAN) => {
      const [r, t] = khoi[i];
      r.setAttribute("x", x); r.setAttribute("width", rong); t.setAttribute("x", x + rong / 2);
      r.setAttribute("stroke", mau); t.setAttribute("fill", mau);
      nhin(r, a); nhin(t, a);
    };
    const xUV3 = ungVien[1][1];
    return {
      dau() {
        datKhung(0);
        hopUV.flat().forEach((e) => nhin(e, 0)); nhin(tieuDeUV, 0); nhin(tam, 0); thuoc.forEach((e) => nhin(e, 0));
        manh.forEach((e) => nhin(e, 0)); khoi.forEach((_, i) => datKhoi(i, 0, k3.len, 0));
        khoi.forEach(([r, t]) => { r.setAttribute("fill-opacity", 1); t.textContent = "3 bộ"; });
        nhan.setAttribute("fill", HC_MUC);
        tran.setAttribute("width", 0); nhin(tran, 0); nhin(mepPhai, 0); nhan.textContent = "";
      },
      canh: [
        { chu: `Sau giai đoạn B có ba khối tốt nhất: 2 bộ dài ${so(k2.len, 0)} mm, 3 bộ ${so(k3.len, 0)} mm, 4 bộ ${so(k4.len, 0)} mm.`,
          ms: 2400,
          ve(p) {
            nhin(tieuDeUV, em(p));
            hopUV.forEach((ds, i) => ds.forEach((e) => nhin(e, em(doan(p, i * 0.25, i * 0.25 + 0.5)))));
            nhin(tam, doan(p, 0.6, 1)); thuoc.forEach((e) => nhin(e, doan(p, 0.6, 1))); nhin(mepPhai, doan(p, 0.6, 1));
          } },
        { chu: `Bài toán cái túi chọn tổ hợp dài không quá 6000 mm mà được nhiều bộ nhất: ${n3} khối 3 bộ = ${lg.n_bo} bộ.`, ms: 5200,
          ve(p) {
            let xong = 0;
            datKhung(em(doan(p, 0.74, 1)));
            for (let i = 0; i < n3; i++) {
              const a = (i / n3) * 0.6, q = em(doan(p, a, a + 0.14));
              const x0 = xUV3, y0 = 0, x1 = i * k3.len;
              const r = khoi[i][0], t = khoi[i][1];
              datKhoi(i, noi(x0, x1, q), k3.len, q > 0 ? 1 : 0);
              r.setAttribute("y", noi(y0, Y, q)); t.setAttribute("y", noi(y0, Y, q) + W / 2 + co * 0.45);
              if (q >= 1) xong++;
            }
            nhan.textContent = xong ? `${3 * xong} bộ · dài ${so(xong * k3.len, 0)} mm` : "";
          } },
        { chu: `Thử 25 bộ: đổi khối cuối thành khối 4 bộ thì dài ${so(dai25, 0)} mm, vượt tấm vải ${so(dai25 - L, 0)} mm.`, ms: 3000,
          ve(p) {
            const q = em(p), rong = noi(k3.len, k4.len, q), x = (n3 - 1) * k3.len;
            datKhoi(n3 - 1, x, rong, 1, q > 0.5 ? HC_DO : HC_NHAN);
            khoi[n3 - 1][1].textContent = q > 0.5 ? "4 bộ" : "3 bộ";
            const du = Math.max(0, x + rong - L);
            tran.setAttribute("width", du); nhin(tran, du > 0 ? 1 : 0);
            nhan.textContent = `${q > 0.5 ? 25 : 24} bộ · dài ${so(x + rong, 0)} mm`;
            nhan.setAttribute("fill", x + rong > L ? HC_DO : HC_MUC);
          } },
        { chu: `Vậy giữ ${lg.n_bo} bộ. Lời giải thật: ${lg.ban_sao_tuan_hoan} bản sao khối tuần hoàn + 1 khối thẳng, ` +
               `hiệu suất vải ${so(hieuSuat)} %. Muốn lên 25 bộ, các khối phải ngắn thêm khoảng 3 %.`, ms: 2800,
          ve(p) {
            const q = em(p), x = (n3 - 1) * k3.len;
            datKhoi(n3 - 1, x, k3.len, 1);
            khoi[n3 - 1][1].textContent = "3 bộ";
            nhin(tran, 0); nhan.setAttribute("fill", HC_MUC);
            nhan.textContent = `${lg.n_bo} bộ · dài ${so(lg.dai_dung, 0)} mm`;
            khoi.forEach(([r, t]) => { r.setAttribute("fill-opacity", (1 - 0.85 * q).toFixed(3)); nhin(t, 1 - q); });
            manh.forEach((e) => nhin(e, q));
          } },
      ],
    };
  },

  /** 8 luồng theo thời gian: thanh việc của từng luồng và mật độ khối, vẽ dần theo đồng hồ. */
  "dong-thoi-gian"(d, svg) {
    const dtg = d.dong_thoi_gian, moc = dtg.moc, T = Math.ceil(moc.global_end);
    const MAU = { don: HC_MAU[0], cap: HC_MAU[1], tuan: HC_MAU[2], tc: HC_MAU[3] };
    const TEN = { don: "mảnh đơn", cap: "mảnh ghép cặp", tuan: "khối tuần hoàn (ghép cặp)", tc: "pha toàn cục: thêm 1 bộ vào cả tấm" };
    const x0 = 92, x1 = 985, X = (t) => x0 + ((x1 - x0) * t) / T;
    const yMin = 75, yMax = 84.6, c0 = 262, c1 = 520, Yd = (v) => c1 - ((c1 - c0) * (kep(v, yMin, yMax) - yMin)) / (yMax - yMin);
    svg.setAttribute("viewBox", "0 0 1000 612");
    const cat = sv("clipPath", { id: "hcCatTG" }, sv("defs", {}, svg));
    const catR = sv("rect", { x: x0, y: 0, width: 0, height: 560 }, cat);
    // trục, lưới
    for (const v of [76, 78, 80, 82, 84]) {
      sv("line", { x1: x0, x2: x1, y1: Yd(v), y2: Yd(v), stroke: "#e6e6e6", "stroke-width": 1 }, svg);
      chu(svg, x0 - 8, Yd(v) + 4, `${v} %`, { co: 11, neo: "end", mau: HC_MUC2 });
    }
    for (let t = 0; t <= T; t += 20) chu(svg, X(t), c1 + 20, `${t} s`, { co: 11, neo: "middle", mau: HC_MUC2 });
    sv("line", { x1: x0, x2: x1, y1: c1, y2: c1, stroke: "#bdbdbd", "stroke-width": 1 }, svg);
    chu(svg, x0 - 70, c0 - 14, "Mật độ khối từng luồng (mỗi bậc là một lần co dải thành công)", { co: 12.5, dam: true });
    chu(svg, x0 - 70, 16, "Việc của từng luồng", { co: 12.5, dam: true });
    const ve = sv("g", { "clip-path": "url(#hcCatTG)" }, svg);
    for (const l of dtg.luong) {
      const y = 30 + l.hang * 25;
      sv("rect", { x: X(l.t0), y, width: Math.max(1, X(l.t1) - X(l.t0) - 1.5), height: 18, fill: MAU[l.loai], rx: 2 }, ve);
      if (l.k && l.t1 - l.t0 > 10) chu(ve, (X(l.t0) + X(l.t1)) / 2, y + 13.5, `k = ${l.k}`, { co: 11, neo: "middle", mau: "#ffffff" });
    }
    for (let h = 0; h < 8; h++) chu(svg, x0 - 8, 30 + h * 25 + 13.5, `luồng ${h + 1}`, { co: 11, neo: "end", mau: HC_MUC2 });
    let nhay = null, bNhay = 0;
    for (const l of dtg.luong) {
      if (!l.diem.length) continue;
      let dd = `M${X(l.diem[0][0])} ${Yd(l.diem[0][1])}`;
      for (let i = 1; i < l.diem.length; i++) dd += `H${X(l.diem[i][0])}V${Yd(l.diem[i][1])}`;
      dd += `H${X(l.t1)}`;
      const e = sv("path", { d: dd, fill: "none", stroke: MAU[l.loai], "stroke-width": 2, "stroke-linejoin": "round" }, ve);
      // Lần tăng mạnh nhất trong 2 s cuối giai đoạn A (lúc luồng ghép cặp tách khối ghép về mảnh đơn).
      // Lần tăng đó gồm nhiều bậc nhỏ liền nhau, nên đo theo cửa sổ 2 s chứ không theo từng bậc.
      for (let i = 1; i < l.diem.length; i++) {
        const t = l.diem[i][0];
        if (t <= 30 || t >= moc.stageA_end) continue;
        let j = i;
        while (j + 1 < l.diem.length && l.diem[j + 1][0] <= t + 2) j++;
        const tang = l.diem[j][1] - l.diem[i - 1][1];
        if (tang > bNhay) { bNhay = tang; nhay = { e, t, tu: l.diem[i - 1][1], den: l.diem[j][1], k: l.k }; }
      }
    }
    const vach = [[moc.stageA_end, "hết giai đoạn A"], [moc.stageB_end, "hết giai đoạn B"]].map(([t, ten]) => {
      const gr = sv("g", {}, svg);
      sv("line", { x1: X(t), x2: X(t), y1: 26, y2: c1, stroke: HC_MUC2, "stroke-width": 1.3, "stroke-dasharray": "6 4" }, gr);
      chu(gr, X(t), c0 - 30, `${ten} · ${so(t)} s`, { co: 11, neo: t > T * 0.8 ? "end" : "middle", mau: HC_MUC2 });
      return [t, gr];
    });
    const conTro = sv("line", { y1: 24, y2: c1, stroke: HC_MUC, "stroke-width": 1.6 }, svg);
    const dongHo = chu(svg, 0, c1 + 40, "", { co: 13, dam: true, neo: "middle" });
    Object.entries(TEN).forEach(([k, ten], i) => {
      const x = 92 + i * 225;
      sv("rect", { x, y: 586, width: 14, height: 10, fill: MAU[k], rx: 2 }, svg);
      chu(svg, x + 20, 595, ten, { co: 11.5, mau: HC_MUC });
    });
    const datGio = (t) => {
      catR.setAttribute("width", X(t) - x0);
      conTro.setAttribute("x1", X(t)); conTro.setAttribute("x2", X(t));
      dongHo.setAttribute("x", X(t)); dongHo.textContent = `${so(t)} s`;
      vach.forEach(([tm, gr]) => nhin(gr, t >= tm ? 1 : 0));
    };
    const doan_ = (a, b) => (p) => datGio(noi(a, b, p));
    const tNhay = nhay ? nhay.t : 40;
    const vongNhay = sv("ellipse", { cx: X(tNhay), cy: nhay ? (Yd(nhay.tu) + Yd(nhay.den)) / 2 : 0,
                                     rx: 16, ry: nhay ? Math.abs(Yd(nhay.tu) - Yd(nhay.den)) / 2 + 12 : 0,
                                     fill: "none", stroke: HC_DO, "stroke-width": 2.2 }, svg);
    return {
      dau() { datGio(0); if (nhay) nhay.e.setAttribute("stroke-width", 2); nhin(vongNhay, 0); },
      canh: [
        { chu: "Giai đoạn A: 3 luồng mảnh đơn (xanh dương) và 5 luồng ghép cặp (cam) cùng co khối, mỗi luồng một hạt giống riêng.",
          ms: 4200, ve: doan_(0, tNhay - 1) },
        { chu: nhay ? `Giây ${so(tNhay, 0)}: luồng ghép cặp k = ${nhay.k} tách khối ghép về mảnh đơn để tinh chỉnh, mật độ nhảy từ ` +
                      `${so(nhay.tu)} % lên ${so(nhay.den)} % (vòng đỏ).` : "Cuối giai đoạn A: giữ khối ngắn nhất của từng cỡ k.",
          ms: 2800, ve(p) {
            doan_(tNhay - 1, moc.stageA_end)(p);
            if (nhay) { nhay.e.setAttribute("stroke-width", 4); nhin(vongNhay, em(doan(p, 0, 0.3))); }
          } },
        { chu: "Giai đoạn B: cả 8 luồng dồn vào k = 3 và k = 4, hai cỡ có thể đưa lời giải lên 25 bộ; một nửa co khối tuần hoàn (xanh lục).",
          ms: 3400, ve(p) {
            if (nhay) { nhay.e.setAttribute("stroke-width", 2); nhin(vongNhay, 1 - doan(p, 0, 0.3)); }
            doan_(moc.stageA_end, moc.stageB_end)(p);
          } },
        { chu: "Pha toàn cục: những giây cuối, 8 luồng thử nhét thêm 1 bộ vào cả tấm.", ms: 1500, ve: doan_(moc.stageB_end, T) },
        { chu: `Lõi C++ xong ở giây ${so(moc.global_end, 0)}. Cộng thêm đọc đề, kiểm chứng và ghi file, cả chương trình ` +
               "vẫn dưới giới hạn 120 s của đề.", ms: 1600, ve() { datGio(T); } },
      ],
    };
  },

  // Tiến hóa số bộ trên 1000 đề. Biểu đồ chấm (trục không bắt đầu từ 0 nên không dùng cột): mỗi mốc trượt từ giá trị
  // mốc trước sang giá trị của nó. M1–M14 chép từ ho-so-vong-loai/ve_hinh_png.py (make_hinh_evolution), cùng nguồn với
  // hình tĩnh tien_hoa_1000_de.png; hai mốc GitHub tính từ results/cai_tien_main/kq_1000_de.csv. Thêm mốc thì thêm dòng vào MOC.
  "tien-hoa"(d, svg) {
    const NHOM = {
      py: ["Python", "#8c96a3"], ghep: ["Ghép C++ + Python", HC_MAU[0]], cpp: ["Chỉ C++, 4 CPU", HC_MAU[6]],
      pc8: ["8 luồng", HC_MAU[1]], gh: ["main cũ, máy GitHub", HC_MAU[3]], chot: ["main hiện tại", HC_NHAN],
    };
    const MOC = [   // [mốc, tên ngắn, số bộ/đề, % cận trên có tính khe, nhóm]
      ["M1", "v1: BLF + ghép cặp + GLS", 17.530, 79.15, "py"],
      ["M2", "v2: rút gọn hình bao ngoài", 17.829, 80.50, "py"],
      ["M3", "8 cấu hình BLF + MBR", 18.157, 81.98, "py"],
      ["M4", "Khóa góc ≤ 8° + GLS 25 s", 18.250, 82.40, "py"],
      ["M5", "Khóa góc + kiểm giờ GLS", 18.232, 82.32, "py"],
      ["M6", "3 tiến trình Python", 18.345, 82.83, "py"],
      ["M7", "Ghép 1 C++ + 1 Python", 18.533, 83.68, "ghep"],
      ["M8", "Ghép 3 C++ + 1 Python", 18.743, 84.63, "ghep"],
      ["M9", "Ghép + cặp keyhole", 18.753, 84.68, "ghep"],
      ["M10", "Chia CPU động, góc ≤ 8°", 18.785, 84.82, "cpp"],
      ["M11", "Lõi C++ cơ sở (mihu)", 18.823, 84.99, "cpp"],
      ["M12", "SPOON v2 (mihu)", 18.893, 85.31, "cpp"],
      ["M13", "8 luồng, chưa có SPOON", 18.953, 85.58, "pc8"],
      ["M14", "SPOON v2 + 8 luồng (main cũ)", 19.087, 86.18, "pc8"],
      ["M14", "main cũ, đo lại", 19.026, 85.91, "gh"],
      ["M15", "Khối dựng bằng lõi so-do", 19.320, 87.24, "chot"],
    ];
    const x0 = 330, x1 = 860, v0 = 17.4, v1 = 19.4, X = (v) => x0 + ((x1 - x0) * (v - v0)) / (v1 - v0);
    const yDau = 62, buoc = 30, chia = 12;                       // chia: chỗ trống cho vạch Kaggle | PC | GitHub
    const Y = (i) => yDau + i * buoc + (i >= 12 ? chia : 0) + (i >= 14 ? chia : 0);   // tâm hàng thứ i
    const yCuoi = Y(MOC.length - 1) + 16, H = yCuoi + 46;
    svg.setAttribute("viewBox", `0 0 1000 ${H}`);

    // chú giải
    let lx = 4;
    for (const [ten, mau] of Object.values(NHOM)) {
      sv("circle", { cx: lx + 7, cy: 21, r: 6.5, fill: mau }, svg);
      chu(svg, lx + 19, 26, ten, { co: 14, mau: HC_MUC });
      lx += 19 + ten.length * 7.6 + 24;
    }
    // lưới, trục
    for (const v of [17.5, 18, 18.5, 19]) {
      sv("line", { x1: X(v), x2: X(v), y1: yDau - 18, y2: yCuoi, stroke: "#e6e6e6", "stroke-width": 1 }, svg);
      chu(svg, X(v), yCuoi + 20, so(v, 1), { co: 13, neo: "middle", mau: HC_MUC2 });
    }
    chu(svg, (x0 + x1) / 2, H - 4, "Số bộ trung bình mỗi đề trên 1000 đề", { co: 13, neo: "middle", mau: HC_MUC2 });
    for (const [i, tren, duoi] of [[12, "▲ Kaggle 4 CPU", "▼ PC 8 luồng"], [14, "", "▼ GitHub 4 CPU"]]) {   // đổi máy đo
      const yChia = (Y(i - 1) + Y(i)) / 2;
      sv("line", { x1: 0, x2: x1, y1: yChia, y2: yChia, stroke: HC_MUC2, "stroke-width": 1, "stroke-dasharray": "5 4" }, svg);
      if (tren) chu(svg, 4, yChia - 6, tren, { co: 12, mau: HC_MUC2 });
      chu(svg, 4, yChia + 16, duoi, { co: 12, mau: HC_MUC2 });
    }

    // từng mốc: nhãn trái, đoạn tăng từ mốc trước, chấm, số
    const hang = MOC.map(([m, ten, v, ub, nh], i) => {
      const y = Y(i), chot = nh === "chot", mau = NHOM[nh][1], truoc = i && nh !== "gh" ? MOC[i - 1][2] : v;   // gh: mốc so lại trên máy khác, không phải bước tiến
      chu(svg, x0 - 14, y + 5, `${m} · ${ten}`, { co: 14, neo: "end", dam: chot, mau: chot ? HC_NHAN : HC_MUC });
      const doanTang = sv("line", { y1: y, y2: y, stroke: mau, "stroke-width": 4, "stroke-linecap": "round", "stroke-opacity": 0.35 }, svg);
      const vong = chot ? sv("circle", { cy: y, r: 13, fill: "none", stroke: HC_NHAN, "stroke-width": 2 }, svg) : null;
      const cham = sv("circle", { cy: y, r: chot ? 8.5 : 7, fill: mau, stroke: "#fff", "stroke-width": 2 }, svg);
      const so_ = chu(svg, 0, y + 5, `${so(v, 3)} · ${so(ub, 2)} %`, { co: 14, dam: chot, mau: chot ? HC_NHAN : HC_MUC });
      return { v, truoc, doanTang, cham, vong, so_ };
    });
    const datHang = (h, q) => {                 // q: 0 = chưa hiện, 1 = đã tới giá trị của mốc
      const x = X(noi(h.truoc, h.v, em(kep(q))));
      h.doanTang.setAttribute("x1", X(h.truoc)); h.doanTang.setAttribute("x2", x);
      h.cham.setAttribute("cx", x);
      nhin(h.cham, doan(q, 0, 0.15)); nhin(h.doanTang, doan(q, 0, 0.15));
      h.so_.setAttribute("x", X(h.v) + (h.vong ? 22 : 16)); nhin(h.so_, doan(q, 0.7, 1));
      if (h.vong) { h.vong.setAttribute("cx", X(h.v)); nhin(h.vong, doan(q, 0.85, 1)); }
    };
    const nhom = (a, b) => (p) => {             // các mốc a..b lần lượt trượt vào
      const n = b - a + 1;
      for (let i = a; i <= b; i++) { const s = ((i - a) / n) * 0.6; datHang(hang[i], doan(p, s, s + 0.4)); }
    };
    return {
      dau() { hang.forEach((h) => datHang(h, 0)); },
      canh: [
        { chu: "Bản Python (Kaggle 4 CPU): 6 lần cải tiến đưa số bộ từ 17,530 lên 18,345 bộ/đề.", ms: 4200, ve: nhom(0, 5) },
        { chu: "Ghép lõi C++ với Python: lên 18,753 bộ/đề.", ms: 2600, ve: nhom(6, 8) },
        { chu: "Chỉ chạy lõi C++, giữ góc ≤ 8°: SPOON v2 của mihu đạt 18,893 bộ/đề trên 4 CPU.", ms: 2800, ve: nhom(9, 11) },
        { chu: "Máy 8 luồng, 115 s: 18,953 khi chưa có SPOON. Gộp SPOON v2 vào: 19,087 bộ/đề, " +
               "hơn 134 bộ trên 1000 đề.", ms: 3600, ve: nhom(12, 13) },
        { chu: "Máy GitHub 4 CPU, 110 s: main cũ đạt 19,026. Dựng khối bằng lõi so-do: 19,320 bộ/đề, hơn 294 bộ trên 1000 đề.",
          ms: 3600, ve: nhom(14, 15) },
        { chu: "Bản hiện tại đạt 87,24 % cận trên có tính khe. Mọi mốc đều 0 lỗi verifier.", ms: 1800, ve() {} },
      ],
    };
  },
};

// ---------------------------------------------------------------- bộ chạy hoạt cảnh
class HoatCanh {
  /** Dựng khung (hình + lời thuyết minh + nút điều khiển) trong `cha` và chạy kịch bản `ten`. */
  constructor(cha, ten, d) {
    this.svg = sv("svg", { class: "hc-svg", preserveAspectRatio: "xMidYMid meet", role: "img" });
    this.chu = el("p", { class: "hc-chu", "aria-live": "polite" });
    this.nutChay = el("button", { class: "btn btn-small", onclick: () => this.batTat() });
    this.nutLai = el("button", { class: "btn btn-small", onclick: () => this.tuaDen(0) }, "↺ Xem lại");
    this.nutToc = el("button", { class: "btn btn-small btn-ghost", title: "Đổi tốc độ", onclick: () => this.doiToc() });
    const kb = HC_KICH_BAN[ten](d, this.svg);
    this.dau = kb.dau;
    this.canh = kb.canh;
    this.cham = this.canh.map((c, i) => el("button", { class: "hc-cham", title: `Cảnh ${i + 1}`, "aria-label": `Cảnh ${i + 1}`,
                                                        onclick: () => this.tuaDen(i) }));
    this.batDau = [];
    let t = 0;
    for (const c of this.canh) { this.batDau.push(t); t += c.ms; }
    this.tong = t;
    this.tocDo = 1;
    cha.replaceChildren(
      el("div", { class: "hc-ve" }, this.svg), this.chu,
      el("div", { class: "hc-nut" }, this.nutChay, this.nutLai, el("div", { class: "hc-ds-cham" }, this.cham), this.nutToc));
    this.daVe = [];
    this.giam = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.tuaDen(0);
    if (this.giam) { this.t = this.tong; this.chay = false; this.capNhat(); }
    this.vong = this.vong.bind(this);
    this.raf = requestAnimationFrame(this.vong);
  }

  tuaDen(i) {
    this.dau();
    this.daVe = this.canh.map(() => false);
    this.t = this.batDau[i];
    this.iHien = -1;
    this.chay = true;
    this.capNhat();
  }

  batTat() {
    if (!this.chay && this.t >= this.tong) return this.tuaDen(0);
    this.chay = !this.chay;
    this.capNhat();
  }

  doiToc() {
    this.tocDo = this.tocDo === 1 ? 0.5 : this.tocDo === 0.5 ? 2 : 1;
    this.capNhat();
  }

  vong(now) {
    if (this.huyRoi) return;
    const dt = this.truoc === undefined ? 0 : Math.min(100, now - this.truoc);
    this.truoc = now;
    if (this.chay) {
      this.t += dt * this.tocDo;
      if (this.t >= this.tong) { this.t = this.tong; this.chay = false; }
      this.capNhat();
    }
    this.raf = requestAnimationFrame(this.vong);
  }

  capNhat() {
    let i = this.canh.length - 1;
    while (i > 0 && this.t < this.batDau[i]) i--;
    for (let j = 0; j < i; j++) if (!this.daVe[j]) { this.canh[j].ve(1); this.daVe[j] = true; }
    this.canh[i].ve(kep((this.t - this.batDau[i]) / this.canh[i].ms));
    if (i !== this.iHien) {
      this.iHien = i;
      this.chu.textContent = this.canh[i].chu;
      this.chu.classList.remove("moi"); void this.chu.offsetWidth; this.chu.classList.add("moi");
      this.cham.forEach((c, j) => c.classList.toggle("chon", j === i));
    }
    const het = !this.chay && this.t >= this.tong;
    this.nutChay.textContent = this.chay ? "❚❚ Dừng" : het ? "▶ Chạy lại" : "▶ Chạy tiếp";
    this.nutToc.textContent = `Tốc độ ${String(this.tocDo).replace(".", ",")}×`;
  }

  huy() { this.huyRoi = true; cancelAnimationFrame(this.raf); }
}

/** Gắn hoạt cảnh `ten` vào phần tử `cha`; trả về đối tượng HoatCanh (gọi .huy() khi rời trang). */
async function hcGan(cha, ten) {
  cha.replaceChildren(el("p", { class: "muted small hc-dang-tai" }, "Đang tải hoạt cảnh…"));
  const d = await hcTaiDuLieu();
  if (!cha.isConnected) return null;
  return new HoatCanh(cha, ten, d);
}
