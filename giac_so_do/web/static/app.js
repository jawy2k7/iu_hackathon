/* Giao diện tương tác Chia đơn & Giác sơ đồ (Bước 12) — 100% Vanilla JS + SVG */
(() => {
  "use strict";

  const PALETTE = [
    "#257de0", "#f47230", "#00b894", "#f2a600",
    "#ee7fac", "#008a17", "#6a4ce2", "#ec4647",
    "#0ea5e9", "#d97706", "#14b8a6", "#9333ea",
  ];
  const SVG_NS = "http://www.w3.org/2000/svg";

  const state = {
    sessionId: null,
    sizes: [],
    tenChiTiet: [],
    gocChoPhep: [0, 180],
    erp: null,
    soDoList: [],
    activeIndex: 0,
    selectedPieceIdx: null,
    zoom: 1.0,
    baseView: null, // khung fit 100%: {x, y, w, h, doc, tyLe, maxX, kho, vpW, vpH}
    view: null, // khung nhìn hiện tại theo tọa độ SVG: {x, y, w, h}
    pan: null,
    spacePan: false,
    touchPts: new Map(),
    pinchDist: 0,
    lastWindowScrollAt: 0,
    fullscreen: false,
    canvasLight: false,
    highlightSize: null,
    camRaf: 0,
    nguon: "de", // "de": file đề chung kết; "dxf": rập DXF của xưởng
    de: null, // nội dung file đề đã đọc
    deTen: null,
    donGoc: null, // {cỡ: số bộ cần cắt} đúng như trong file, để so khi người dùng sửa
    deSeq: 0,
    viec: "ca_don", // "ca_don": kế hoạch cả đơn; "ty_le": giác một sơ đồ theo số bộ người dùng chọn
    khungHinh: null,
    hinhVao: null, // hình các chi tiết đọc từ file đầu vào, cho khung xem hình
    phuongAn: null, // {ds: số liệu các phương án, dang: phương án đang xem, goc: phiên gốc, kq: {số thứ tự: kết quả đã mở}}
    tyLeGoiY: null, // số bộ từng cỡ phần mềm gợi ý cho đề đang mở
    kqDe: false, // kết quả đang hiện có phải của file đề không
    giayTinh: null, // từ lúc bấm Chạy đến khi có kết quả
    dxfText: null,
    dxfFileName: null,
    rulText: null,
    rulFileName: null,
    shadowDxfText: null,
    shadowDxfName: null,
    preCosting: null,
    multiRoll: null,
    multiFabric: null,
    // Kết quả gần nhất để đính kèm báo cáo sản xuất
    chuKyDon: null,
    lastShadow: null, // {sessionId, data}
    lastPareto: null, // {chuKy, data}
    lastMultiRoll: null, // {chuKy, data}
    drag: null,
    dangKiem: null, // Promise của lần kiểm đang chờ máy chủ; trong lúc đó chưa nhận thao tác sửa tiếp
    henRecheck: null, // hẹn kiểm sau khi ngừng bấm phím mũi tên
    henAnBao: null,
    cnc: null,
    cncSeq: 0,
    busy: false,
    markerBusy: false, // đang giác lại / nén: tạm chặn sửa tay
  };

  const $ = (id) => document.getElementById(id);

  // --- Định dạng số ---
  function fmtMoney(v) {
    if (v === null || v === undefined || Number.isNaN(v)) return "—";
    return Math.round(v).toLocaleString("vi-VN") + " đ";
  }

  function fmtNum(v, digits = 2) {
    if (v === null || v === undefined || Number.isNaN(v)) return "—";
    const tron = Number(Number(v).toFixed(digits)) || 0; // không để lọt "-0,00"
    return tron.toLocaleString("vi-VN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  }

  function sizeColor(size) {
    const idx = state.sizes.indexOf(size);
    return PALETTE[(idx >= 0 ? idx : 0) % PALETTE.length];
  }

  // --- Hình học client (đồng bộ 100% với giac/hinh_hoc.py khi kéo mượt trên SVG) ---
  function cosSin(deg) {
    const g = ((deg % 360) + 360) % 360;
    if (g === 0) return [1, 0];
    if (g === 90) return [0, 1];
    if (g === 180) return [-1, 0];
    if (g === 270) return [0, -1];
    const r = (g * Math.PI) / 180;
    return [Math.cos(r), Math.sin(r)];
  }

  function dinhDat(hinhGoc, goc, tx, ty) {
    const [c, s] = cosSin(goc);
    return hinhGoc.map(([x, y]) => [c * x - s * y + tx, s * x + c * y + ty]);
  }

  function hopBao(pts) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const [x, y] of pts) {
      if (x < x0) x0 = x;
      if (y < y0) y0 = y;
      if (x > x1) x1 = x;
      if (y > y1) y1 = y;
    }
    return [x0, y0, x1, y1];
  }

  function tamHopBao(pts) {
    const [x0, y0, x1, y1] = hopBao(pts);
    return [(x0 + x1) / 2, (y0 + y1) / 2];
  }

  // --- Quản lý bảng size động (1..12 size) ---
  function setSizeRows(donHang) {
    const box = $("size-rows");
    box.innerHTML = "";
    for (const [size, qty] of Object.entries(donHang)) {
      addSizeRow(size, qty);
    }
    updateTotalOrder();
  }

  function addSizeRow(size = "", qty = 50) {
    const box = $("size-rows");
    if (box.children.length >= 12) return;
    const row = document.createElement("div");
    row.className = "size-row";
    row.innerHTML = `
      <input type="text" class="sz-name" aria-label="Tên size" placeholder="Tên size" value="${escapeAttr(size)}" required />
      <input type="number" class="sz-qty" aria-label="Số áo" placeholder="Số áo" min="1" step="1" value="${Number(qty) || 1}" required />
      <button type="button" class="btn-remove-size" aria-label="Xóa size" data-chu-thich="Bỏ cỡ này khỏi đơn hàng.">&times;</button>
    `;
    row.querySelector(".sz-qty").addEventListener("input", updateTotalOrder);
    row.querySelector(".btn-remove-size").addEventListener("click", () => {
      if (box.children.length > 1) {
        row.remove();
        updateTotalOrder();
      }
    });
    box.appendChild(row);
    updateTotalOrder();
  }

  function readSizeRows() {
    const don = {};
    for (const row of $("size-rows").querySelectorAll(".size-row")) {
      const name = row.querySelector(".sz-name").value.trim();
      const qty = parseInt(row.querySelector(".sz-qty").value, 10);
      if (!name) throw new Error("Tên size không được để trống.");
      if (!Number.isInteger(qty) || qty < 1) throw new Error(`Số lượng size '${name}' phải là số nguyên >= 1.`);
      if (Object.prototype.hasOwnProperty.call(don, name)) throw new Error(`Size '${name}' bị trùng.`);
      don[name] = qty;
    }
    if (!Object.keys(don).length) throw new Error("Cần ít nhất 1 size trong đơn hàng.");
    return don;
  }

  function updateTotalOrder() {
    let total = 0;
    for (const inp of $("size-rows").querySelectorAll(".sz-qty")) {
      const v = parseInt(inp.value, 10);
      if (Number.isFinite(v) && v > 0) total += v;
    }
    $("total-order-badge").textContent = `Tổng: ${total.toLocaleString("vi-VN")} áo`;
  }

  function escapeAttr(s) {
    return String(s).replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
  }

  function escapeHtml(s) {
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  // --- Đọc form -> JSON payload ---
  function parseKheRieng(text) {
    const s = text.trim();
    if (!s) return {};
    if (s.startsWith("{")) {
      const obj = JSON.parse(s);
      const out = {};
      for (const [k, v] of Object.entries(obj)) out[k.trim()] = Number(v);
      return out;
    }
    const out = {};
    for (const part of s.split(",")) {
      const p = part.trim();
      if (!p) continue;
      const idx = p.indexOf(":");
      if (idx <= 0) throw new Error(`Định dạng khe riêng sai ở '${p}'. Dùng dạng TEN:mm`);
      const ten = p.slice(0, idx).trim();
      const val = Number(p.slice(idx + 1).trim());
      if (!Number.isFinite(val) || val < 0) throw new Error(`Giá trị khe riêng '${p}' phải >= 0`);
      out[ten] = val;
    }
    return out;
  }

  function parseGocChiTiet(text) {
    const s = (text || "").trim();
    if (!s) return null;
    if (s.startsWith("{")) {
      const obj = JSON.parse(s);
      const out = {};
      for (const [k, v] of Object.entries(obj)) {
        const arr = Array.isArray(v) ? v.map(Number) : [Number(v)];
        if (!arr.length || arr.some((x) => !Number.isFinite(x))) {
          throw new Error(`Góc riêng '${k}' không hợp lệ.`);
        }
        out[k.trim()] = arr;
      }
      return Object.keys(out).length ? out : null;
    }
    const out = {};
    for (const part of s.split(/[;\n]+/)) {
      const p = part.trim();
      if (!p) continue;
      const idx = p.indexOf(":");
      if (idx <= 0) throw new Error(`Định dạng góc riêng sai ở '${p}'. Dùng TEN:0,90,180`);
      const ten = p.slice(0, idx).trim();
      const arr = p.slice(idx + 1).split(",").map((x) => Number(x.trim())).filter((x) => Number.isFinite(x));
      if (!arr.length) throw new Error(`Chi tiết '${ten}' phải có ít nhất một góc hợp lệ.`);
      out[ten] = arr;
    }
    return Object.keys(out).length ? out : null;
  }

  function parseNhomCanhSoc(text) {
    const s = (text || "").trim();
    if (!s) return null;
    if (s.startsWith("[")) {
      const arr = JSON.parse(s);
      return Array.isArray(arr) && arr.length ? arr : null;
    }
    const groups = [];
    for (const part of s.split(/[;\n]+/)) {
      const items = part.split(",").map((x) => x.trim()).filter(Boolean);
      if (items.length === 1) throw new Error(`Mỗi nhóm canh sọc phải có >= 2 chi tiết ('${part.trim()}').`);
      if (items.length >= 2) groups.push(items);
    }
    return groups.length ? groups : null;
  }

  function parseVungLoiVai(text) {
    const s = (text || "").trim();
    if (!s) return null;
    if (s.startsWith("[")) {
      const arr = JSON.parse(s);
      return Array.isArray(arr) && arr.length ? arr : null;
    }
    const zones = [];
    for (const line of s.split(/[;\n]+/)) {
      const p = line.trim();
      if (!p) continue;
      const nums = p.split(/[,\s]+/).filter(Boolean).map(Number);
      if (nums.length !== 4 || nums.some((x) => !Number.isFinite(x))) {
        throw new Error(`Vùng lỗi vải '${p}' phải gồm đúng 4 số: x0, y0, x1, y1.`);
      }
      if (nums[2] <= nums[0] || nums[3] <= nums[1]) {
        throw new Error(`Vùng lỗi vải '${p}' cần x1 > x0 và y1 > y0.`);
      }
      zones.push(nums);
    }
    return zones.length ? zones : null;
  }

  function parseKhoSoSanh(text) {
    const s = (text || "").trim();
    if (!s) return null;
    const arr = s.split(/[,\s;]+/).filter(Boolean).map(Number);
    if (!arr.length) return null;
    if (arr.some((x) => !Number.isFinite(x) || x <= 0)) {
      throw new Error("Danh sách khổ vải so sánh phải là các số dương (mm), vd: 1650, 1750, 1850.");
    }
    return arr;
  }

  // --- Đầu vào theo đề chung kết (mục 3.1) ---
  const HUONG_MO_TA = {
    mot_chieu: "Mọi chi tiết giữ nguyên chiều như trong file rập.",
    moi_bo: "Các chi tiết của một bộ cùng chiều; mỗi bộ giữ nguyên hoặc xoay 180°.",
    tu_do: "Từng chi tiết giữ nguyên hoặc xoay 180°. Có thể đặt góc riêng bên dưới.",
  };
  const O_GIOI_HAN = { lop_toi_da: ["de-lop", "lớp"], ao_toi_da: ["de-bo", "bộ"], dai_toi_da: ["de-dai", "mm"] };

  function chonNguon(nguon) {
    state.nguon = nguon;
    for (const el of document.querySelectorAll("[data-nguon]")) el.classList.toggle("hidden", el.dataset.nguon !== nguon);
    for (const btn of document.querySelectorAll(".nguon-btn")) {
      const chon = btn.dataset.nguonChon === nguon;
      btn.classList.toggle("active", chon);
      btn.setAttribute("aria-pressed", String(chon));
    }
    // Ô bắt buộc của nguồn đang ẩn không được chặn nút Chạy; máy chủ vẫn kiểm mọi giá trị
    $("plan-form").noValidate = nguon === "de";
    for (const o of document.querySelectorAll('[data-nguon="de"] input')) o.disabled = nguon !== "de";
    setFormError("");
    capNhatPhanTheoLoai();
    kiemKetQuaCu();
    capNhatTrangThaiWelcome();
  }

  function capNhatTrangThaiWelcome() {
    const nut = $("btn-welcome-run");
    if (nut) nut.disabled = !(state.nguon === "de" && state.de && !state.busy);
  }

  // "Kế hoạch cả đơn" hoặc "Một sơ đồ theo tỷ lệ" (mục 1.2 và 1.3 của đề)
  function chonViec(viec) {
    state.viec = viec;
    for (const el of document.querySelectorAll("[data-viec]")) el.classList.toggle("hidden", el.dataset.viec !== viec);
    for (const btn of document.querySelectorAll(".viec-btn")) {
      const chon = btn.dataset.viecChon === viec;
      btn.classList.toggle("active", chon);
      btn.setAttribute("aria-pressed", String(chon));
    }
    capNhatPhanTheoLoai();
    kiemKetQuaCu();
    capNhatDe();
  }

  // Phần chỉ dành cho đề (.chi-de) hoặc chỉ cho đơn của xưởng (.an-khi-de) đi theo kết quả đang hiện;
  // chưa có kết quả thì theo nguồn đang chọn
  function capNhatPhanTheoLoai() {
    const de = state.soDoList.length ? state.kqDe : state.nguon === "de";
    $("khung-ket-qua").classList.toggle("kq-de", de);
    $("btn-pareto").classList.toggle("hidden", state.nguon === "de" && state.viec === "ty_le");
    if (!state.busy) $("btn-run").textContent = nhanNutChay();
  }

  function nhanNutChay() {
    return state.nguon === "de" && state.viec === "ty_le" ? "Giác sơ đồ này" : "Chạy chia đơn & giác";
  }

  function veBangTyLe() {
    const bang = $("de-ty-le");
    bang.innerHTML = "";
    for (const [co, n] of Object.entries(state.tyLeGoiY || {})) {
      const nhan = document.createElement("label");
      nhan.append(co);
      const o = document.createElement("input");
      Object.assign(o, { type: "number", min: "0", max: "50", step: "1", value: String(n) });
      o.dataset.co = co;
      nhan.append(o);
      bang.append(nhan);
    }
    capNhatTongTyLe();
  }

  function docTyLe() {
    const tyLe = {};
    for (const o of $("de-ty-le").querySelectorAll("input")) {
      const n = Number(o.value || 0);
      if (o.validity.badInput || !Number.isInteger(n) || n < 0) throw new Error(`Số bộ cỡ ${o.dataset.co} phải là số nguyên từ 0 trở lên.`);
      tyLe[o.dataset.co] = n;
    }
    return tyLe;
  }

  function capNhatTongTyLe() {
    let chu;
    try {
      chu = `Tổng ${Object.values(docTyLe()).reduce((a, n) => a + n, 0)} bộ trên sơ đồ`;
    } catch (err) {
      chu = err.message;
    }
    $("de-ty-le-tong").textContent = chu;
  }

  // Ô do phần mềm điền thì gửi null để máy chủ tính lại theo các ô khác; ô người dùng gõ vào (kể cả gõ đúng số
  // đề xuất) là giới hạn cứng, máy chủ không được đổi
  function laDeXuat(o) {
    return o.value.trim() === "" || !o.dataset.tuNhap;
  }

  function dienGioiHan(gioiHan) {
    for (const [khoa, [id, donVi]] of Object.entries(O_GIOI_HAN)) {
      const { gia_tri: v, de_xuat: tu } = gioiHan[khoa];
      const o = $(id);
      if (khoa === "dai_toi_da" && tu && state.viec === "ty_le" && laDeXuat(o)) {
        o.value = "";
        $(`${id}-dx`).textContent = "Để trống thì tự lấy vừa đủ cho số bộ đã chọn.";
        continue;
      }
      if (tu && !laDeXuat(o)) continue; // người dùng vừa gõ trong lúc chờ: giữ số của họ
      if (tu) {
        o.value = String(v);
        delete o.dataset.tuNhap;
      }
      $(`${id}-dx`).textContent = tu ? `Phần mềm đề xuất: ${v.toLocaleString("vi-VN")} ${donVi}` : "Dùng giá trị bạn nhập.";
    }
  }

  // Số bộ cần cắt của từng cỡ đang ghi trong bảng; ô để trống lấy lại số trong file
  function docDon() {
    const don = {};
    for (const o of $("de-tom-tat").querySelectorAll("input")) {
      const n = o.value.trim() === "" ? state.donGoc[o.dataset.co] : Number(o.value);
      if (o.validity.badInput || !Number.isInteger(n) || n < 0) {
        throw new Error(`Số bộ cần cắt của cỡ ${o.dataset.co} phải là số nguyên từ 0 trở lên.`);
      }
      don[o.dataset.co] = n;
    }
    return don;
  }

  function donDaSua() {
    if (!state.de || !state.donGoc) return [];
    return Object.entries(state.donGoc).filter(([co, n]) => state.de.order[co] !== n)
      .map(([co, n]) => `${co} ${n.toLocaleString("vi-VN")} → ${state.de.order[co].toLocaleString("vi-VN")}`);
  }

  // Thay đơn hàng của đề đang mở. File kết quả tính theo số mới nên phải nói rõ là khác đề gốc
  function doiDon(don) {
    state.de = { ...state.de, order: don };
    const sua = donDaSua();
    $("de-don-da-sua").classList.toggle("hidden", !sua.length);
    $("de-don-da-sua-chu").textContent = sua.length
      ? `Đã đổi so với file: ${sua.join(", ")}. File kết quả sẽ theo số mới, không khớp đơn hàng của đề gốc.` : "";
  }

  function payloadTuDe() {
    if (!state.de) throw new Error("Hãy chọn file đề .json trước.");
    docDon(); // có ô sai thì báo, không lặng lẽ chạy bằng số cũ
    const ten = donDaSua().length ? `${state.deTen.replace(/\.json$/i, "")} (đã sửa số bộ).json` : state.deTen;
    const khe = $("de-khe");
    if (!khe.validity.valid) throw new Error("Khe giữa các chi tiết phải từ 0 đến 20 mm.");
    const payload = { de: state.de, ten_file: ten, huong: $("de-huong").value, khe: Number(khe.value) };
    for (const [khoa, [id]] of Object.entries(O_GIOI_HAN)) {
      const o = $(id);
      if (o.validity.badInput) throw new Error(`${o.labels[0].textContent}: hãy nhập số hoặc để trống.`);
      payload[khoa] = laDeXuat(o) ? null : Number(o.value);
    }
    if (payload.huong === "tu_do") {
      const goc = {};
      for (const s of $("de-goc-bang").querySelectorAll("select")) if (s.value !== "") goc[s.dataset.ten] = [Number(s.value)];
      if (Object.keys(goc).length) payload.goc_chi_tiet = goc;
    }
    if (state.viec === "ty_le") {
      payload.ty_le = docTyLe();
      payload.lop_toi_da = payload.ao_toi_da = null; // hai ô này đang ẩn, số bộ do bảng tỷ lệ quyết định
    }
    payload.giay_moi_so_do = Number($("de-giay").value) || 6;
    payload.so_lan_giac = parseInt($("de-lan").value, 10) || 8;
    payload.song_song_so_do = 2;
    payload.dung_uoc_tinh_thong_minh = true;
    return payload;
  }

  // Bảng đơn hàng chỉ dựng khi mở file; dựng lại lúc đang sửa sẽ làm mất con trỏ trong ô người dùng vừa bấm sang
  function veBangDon(tt) {
    const trongFile = Object.fromEntries(Object.entries(state.de.order).map(([co, n]) => [co.trim(), n]));
    state.donGoc = { ...tt.don_hang, ...trongFile }; // máy chủ xếp thứ tự cỡ và bỏ cỡ đặt 0, cỡ đó vẫn cần một dòng
    const don = Object.entries(state.donGoc);
    const hang = don.map(([co, n]) => `<tr><td>${escapeHtml(co)}</td>` +
      `<td><input type="number" min="0" step="1" value="${n}" /></td><td></td><td></td></tr>`).join("");
    $("de-tom-tat").innerHTML = `<table class="data-table"><thead><tr><th>Cỡ</th><th>Số bộ cần cắt</th><th>Chi tiết/bộ</th><th>m²/bộ</th></tr></thead>` +
      `<tbody>${hang}</tbody></table>`;
    $("de-tom-tat").querySelectorAll("input").forEach((o, i) => {
      [o.dataset.co] = don[i];
      o.setAttribute("aria-label", `Số bộ cần cắt cỡ ${don[i][0]}`);
    });
    $("de-tom-tat").classList.remove("hidden");
    doiDon({ ...state.donGoc });
  }

  function veTomTatDe(tt) {
    for (const o of $("de-tom-tat").querySelectorAll("input")) {
      const [, , manh, m2] = o.closest("tr").cells;
      const co = o.dataset.co;
      manh.textContent = tt.so_manh_mot_bo[co] ?? "—"; // cỡ không cắt thì máy chủ không tính
      m2.textContent = co in tt.m2_mot_bo ? fmtNum(tt.m2_mot_bo[co], 2) : "—";
    }
    $("de-file-status").textContent = `${state.deTen}: khổ vải ${tt.W.toLocaleString("vi-VN")} mm (cố định), ` +
      `${tt.tong_san_pham.toLocaleString("vi-VN")} sản phẩm, cần ít nhất ${fmtNum(tt.met_vai_toi_thieu, 1)} m vải.`;
    dienGioiHan(tt.gioi_han);
    const bao = [
      ...Object.entries(tt.thieu_chi_tiet).map(([co, ds]) => `Cỡ ${co} thiếu chi tiết ${ds.join(", ")}`),
      ...tt.canh_bao,
    ];
    $("de-thieu").classList.toggle("hidden", !bao.length);
    $("de-thieu").innerHTML = bao.length
      ? `<strong>Nên xem lại file đề.</strong> Phần mềm vẫn cắt theo đúng nội dung file.` +
        `<ul>${bao.map((x) => `<li>${escapeHtml(x)}</li>`).join("")}</ul>` : "";
  }

  function veBangGoc(ten) {
    const bang = $("de-goc-bang");
    bang.innerHTML = "";
    for (const t of ten) {
      const nhan = document.createElement("label");
      nhan.append(t);
      const s = document.createElement("select");
      s.dataset.ten = t;
      for (const [v, chu] of [["", "Tự động"], ["0", "0°"], ["180", "180°"]]) s.add(new Option(chu, v));
      nhan.append(s);
      bang.append(nhan);
    }
  }

  // Hỏi máy chủ tóm tắt đề và giới hạn đề xuất; gọi lại mỗi khi đổi giới hạn
  async function capNhatDe(fileMoi = false) {
    if (!state.de) return;
    const seq = ++state.deSeq;
    try {
      // File mới thì đọc riêng file trước, để giới hạn nhập từ đơn cũ không bị báo thành lỗi của file
      const yeuCau = fileMoi ? { de: state.de } : { ...payloadTuDe(), ty_le: null };
      const res = await fetch("/api/de", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(yeuCau),
      });
      const tt = await res.json();
      if (seq !== state.deSeq) return;
      if (!res.ok) throw new Error(tt.loi || `Lỗi máy chủ (${res.status})`);
      const doiGoiY = JSON.stringify(state.tyLeGoiY) !== JSON.stringify(tt.ty_le_goi_y);
      const doiCo = Object.keys(state.tyLeGoiY || {}).join() !== Object.keys(tt.ty_le_goi_y).join();
      const doiChiTiet = [...$("de-goc-bang").querySelectorAll("select")].map((s) => s.dataset.ten).join() !== tt.ten_chi_tiet.join();
      state.tyLeGoiY = tt.ty_le_goi_y;
      if (fileMoi) veBangDon(tt);
      if (fileMoi || doiChiTiet) veBangGoc(tt.ten_chi_tiet);
      if (fileMoi || doiCo || (doiGoiY && state.viec !== "ty_le")) veBangTyLe();
      veTomTatDe(tt);
      setFormError("");
    } catch (err) {
      if (seq !== state.deSeq) return;
      if (fileMoi) boFileDe(`Không đọc được ${state.deTen}.`);
      for (const [id] of Object.values(O_GIOI_HAN)) $(`${id}-dx`).textContent = "";
      setFormError(err.message || String(err));
    }
  }

  function boFileDe(trangThai) {
    state.de = null;
    state.deTen = null;
    state.donGoc = null;
    state.deSeq++;
    $("de-file-status").textContent = trangThai;
    $("de-tom-tat").innerHTML = "";
    $("de-tom-tat").classList.add("hidden");
    $("de-don-da-sua").classList.add("hidden");
    $("de-thieu").classList.add("hidden");
    $("de-goc-bang").innerHTML = "";
    for (const [id] of Object.values(O_GIOI_HAN)) {
      $(`${id}-dx`).textContent = "";
      if (laDeXuat($(id))) $(id).value = "";
    }
    capNhatTrangThaiWelcome();
  }

  async function napFileDe(file) {
    boFileDe("Chưa chọn file.");
    setFormError("");
    if (!file) return;
    try {
      const de = JSON.parse(await file.text());
      state.de = de;
      state.deTen = file.name;
      capNhatTrangThaiWelcome();
    } catch (_) {
      boFileDe(`Không đọc được ${file.name}.`);
      setFormError(`${file.name} không phải file JSON hợp lệ.`);
      return;
    }
    await capNhatDe(true);
    // Khe và giới hạn tự nhập giữ nguyên khi đổi file, nên phải tính lại đề xuất (và báo lỗi nếu có) theo chúng
    const khe = $("de-khe");
    if (state.de && (Object.values(O_GIOI_HAN).some(([id]) => !laDeXuat($(id))) || !khe.validity.valid || Number(khe.value))) {
      await capNhatDe();
    }
  }

  async function napDeCoSan(ten) {
    $("de-file").value = "";
    if (!ten) {
      boFileDe("Chưa chọn file.");
      return;
    }
    const seq = ++state.deSeq;
    try {
      const res = await fetch(`/api/de-co-san/${encodeURIComponent(ten)}`);
      if (!res.ok) throw new Error(`Không tải được ${ten} (${res.status}).`);
      const noiDung = await res.blob();
      if (seq === state.deSeq) await napFileDe(new File([noiDung], ten));
    } catch (err) {
      if (seq !== state.deSeq) return;
      boFileDe("Chưa chọn file.");
      setFormError(err.message || String(err));
    }
  }

  // Mở sẵn đề đầu tiên trong thư mục du_lieu_de/ để vào trang là bấm Chạy được ngay
  async function moDeCoSan() {
    const { ten } = await (await fetch("/api/de-co-san")).json();
    if (!ten.length) return;
    const chon = $("de-co-san");
    chon.add(new Option("File tự chọn bên dưới", ""));
    for (const t of ten) chon.add(new Option(t.replace(/\.json$/i, ""), t));
    chon.addEventListener("change", () => napDeCoSan(chon.value));
    $("de-co-san-o").classList.remove("hidden");
    if (state.deSeq) return; // người dùng đã kịp chọn file riêng
    chon.value = ten[0];
    await napDeCoSan(ten[0]);
  }

  // --- Xem hình các chi tiết đầu vào, chưa giác. Lấy từ máy chủ để thấy đúng hình mà phần mềm sẽ cắt ---
  async function xemHinhDauVao(nut) {
    const de = state.nguon === "de";
    setFormError("");
    nut.disabled = true;
    try {
      if (de && !state.de) throw new Error("Hãy chọn file đề .json trước.");
      const deLucGui = state.de;
      let yeuCau = { de: state.de, ten_file: state.deTen };
      if (!de) {
        // Ô bàn cắt, chi phí đang nhập dở không được chặn việc xem hình rập
        const form = buildPayloadFromForm();
        yeuCau = Object.fromEntries(["preset", "ti_le", "don_hang", "kho_vai", "ma_vai", "tu_sua_tu_cat", "dxf_text", "ten_file", "rul_text"]
          .filter((k) => k in form).map((k) => [k, form[k]]));
      }
      const res = await fetch("/api/hinh-dau-vao", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(yeuCau),
      });
      const kq = await res.json();
      if (!res.ok) throw new Error(kq.loi || `Lỗi máy chủ (${res.status})`);
      if (coKhungMo() || de !== (state.nguon === "de") || deLucGui !== state.de) return; // đã sang việc khác trong lúc chờ
      state.hinhVao = kq;
      $("hinh-co").replaceChildren(...kq.co.map((c, i) => new Option(c.ten, i)));
      if (kq.co.length > 1) $("hinh-co").add(new Option("Chồng mọi cỡ", ""));
      veHinhDauVao();
      nut.disabled = false; // mở khung sau khi bật lại nút, để lúc đóng còn trả được tiêu điểm về nút
      state.khungHinh.mo(nut, $("hinh-co"));
    } catch (err) {
      setFormError(err.message || String(err));
    } finally {
      nut.disabled = false;
    }
  }

  // "967" khi mọi cỡ bằng nhau, "967–1.020" khi khác
  function khoang(ds, le = 0) {
    const [a, b] = [fmtNum(Math.min(...ds), le), fmtNum(Math.max(...ds), le)];
    return a === b ? a : `${a}–${b}`;
  }

  function veHinhDauVao() {
    const { co: dsCo, ten_rap: tenRap, kho_vai: kho } = state.hinhVao;
    const chon = $("hinh-co").value; // rỗng là chồng mọi cỡ
    const tatCa = dsCo.map((c, i) => ({ ...c, mau: PALETTE[i % PALETTE.length] }));
    const xem = chon === "" ? tatCa : [tatCa[Number(chon)]];
    const dsTen = [...new Set(dsCo.flatMap((c) => c.chi_tiet.map((ct) => ct.ten)))];

    let tomTat = `${tenRap}: khổ vải ${fmtNum(kho, 0)} mm, ${dsCo.length} cỡ, ${dsTen.length} loại chi tiết.`;
    if (xem.length === 1) {
      const [c] = xem;
      const tong = (f) => c.chi_tiet.reduce((t, ct) => t + f(ct) * ct.so_luong, 0);
      tomTat += ` Cỡ ${c.ten}: cần cắt ${fmtNum(c.dat, 0)} bộ, mỗi bộ ${tong(() => 1)} mảnh, ${fmtNum(tong((ct) => ct.m2), 3)} m² vải.`;
    }
    $("hinh-tom-tat").textContent = `${tomTat} Chiều ngang của hình là chiều dài vải.`;
    $("hinh-mau").innerHTML = xem.length < 2 ? "" : xem.map((c) => `<span class="legend-item">` +
      `<span class="legend-swatch" style="background:${c.mau}"></span><span>${escapeHtml(c.ten)}</span></span>`).join("");

    const o = dsTen.map((ten) => {
      const ds = xem.flatMap((c) => c.chi_tiet.filter((ct) => ct.ten === ten).map((ct) => ({ ...ct, mau: c.mau, hop: hopBao(ct.dinh) })));
      const thieu = xem.filter((c) => !c.chi_tiet.some((ct) => ct.ten === ten)).map((c) => c.ten);
      return { ten, ds, thieu, dai: ds.map(({ hop }) => hop[2] - hop[0]), rong: ds.map(({ hop }) => hop[3] - hop[1]) };
    });
    const chung = $("hinh-cung-ty-le").checked && [Math.max(...o.flatMap((x) => x.dai)), Math.max(...o.flatMap((x) => x.rong))];
    $("hinh-luoi").innerHTML = o.map(({ ten, ds, thieu, dai, rong }) => {
      const loi = thieu.length ? `<span class="hinh-thieu">Cỡ ${escapeHtml(thieu.join(", "))} không có chi tiết này</span>` : "";
      if (!ds.length) return `<figure><div class="hinh-trong"></div><figcaption><strong>${escapeHtml(ten)}</strong>${loi}</figcaption></figure>`;
      const [w, h] = [Math.max(...dai), Math.max(...rong)];
      const [kw, kh] = chung || [w, h];
      const le = Math.max(kw, kh) * 0.03;
      // Trục y của rập hướng lên, của SVG hướng xuống
      const ve = ds.map((ct) => {
        const diem = (pts) => pts.map(([x, y]) => `${(x - ct.hop[0]).toFixed(1)},${(h - y + ct.hop[1]).toFixed(1)}`).join(" ");
        return `<g style="color:${ct.mau}"><polygon points="${diem(ct.dinh)}" />` +
          ct.net.map((d) => `<polyline points="${diem(d)}" />`).join("") +
          // Đoạn dài 0 với đầu tròn là một chấm, cỡ chấm không đổi theo độ phóng
          ct.dau.map((d) => `<polyline class="dau" points="${diem([d, d])}" />`).join("") + `</g>`;
      }).join("");
      return `<figure><svg viewBox="${(w - kw) / 2 - le} ${(h - kh) / 2 - le} ${kw + 2 * le} ${kh + 2 * le}" role="img" ` +
        `class="${ds.length > 1 ? "chong" : ""}" aria-label="Hình chi tiết ${escapeAttr(ten)}">${ve}</svg>` +
        `<figcaption><strong>${escapeHtml(ten)}</strong><span>${khoang(dai)} × ${khoang(rong)} mm</span>` +
        `<span>${khoang(ds.map((ct) => ct.so_luong))} mảnh mỗi bộ, ${khoang(ds.map((ct) => ct.m2), 4)} m²/mảnh</span>${loi}</figcaption></figure>`;
    }).join("");
  }

  function doiHuongDe() {
    const huong = $("de-huong").value;
    $("de-huong-mo-ta").textContent = HUONG_MO_TA[huong];
    $("de-goc").classList.toggle("hidden", huong !== "tu_do");
  }

  function initDe() {
    for (const btn of document.querySelectorAll(".nguon-btn")) btn.addEventListener("click", () => chonNguon(btn.dataset.nguonChon));
    $("de-file").addEventListener("change", (ev) => {
      $("de-co-san").value = "";
      napFileDe(ev.target.files && ev.target.files[0]);
    });
    for (const o of document.querySelectorAll(".de-gioi-han")) {
      o.addEventListener("input", () => {
        o.dataset.tuNhap = "1";
        // Đổi chú thích ngay: gõ lại đúng số cũ thì trình duyệt không phát sự kiện change
        $(`${o.id}-dx`).textContent = laDeXuat(o) ? "" : "Dùng giá trị bạn nhập.";
      });
      o.addEventListener("change", () => capNhatDe());
    }
    $("de-tom-tat").addEventListener("input", () => {
      try {
        doiDon(docDon());
      } catch (_) {
        // đang gõ dở; rời ô hoặc bấm Chạy sẽ báo lỗi
      }
    });
    $("de-tom-tat").addEventListener("change", (ev) => {
      if (ev.target.value.trim() === "" && !ev.target.validity.badInput) ev.target.value = state.donGoc[ev.target.dataset.co];
      capNhatDe();
    });
    $("btn-don-goc").addEventListener("click", () => {
      for (const o of $("de-tom-tat").querySelectorAll("input")) o.value = state.donGoc[o.dataset.co];
      doiDon({ ...state.donGoc });
      capNhatDe();
      kiemKetQuaCu();
    });
    $("de-huong").addEventListener("change", doiHuongDe);
    $("de-khe").addEventListener("input", (ev) => {
      if (Number(ev.target.value)) ev.target.dataset.tuNhap = "1";
      else delete ev.target.dataset.tuNhap;
    });
    $("de-khe").addEventListener("change", (ev) => {
      const o = ev.target;
      if (o.value.trim() === "" && !o.validity.badInput) o.value = "0";
      capNhatDe(); // báo ngay nếu ngoài khoảng cho phép, và tính lại giới hạn đề xuất
    });
    for (const btn of document.querySelectorAll(".viec-btn")) btn.addEventListener("click", () => chonViec(btn.dataset.viecChon));
    $("de-ty-le").addEventListener("input", capNhatTongTyLe);
    $("btn-goi-y-ty-le").addEventListener("click", () => {
      veBangTyLe();
      kiemKetQuaCu();
    });
    doiHuongDe();
    chonNguon("de");
    moDeCoSan().catch((err) => console.error("Không mở được đề có sẵn:", err));
  }

  function buildPayloadFromForm() {
    if (state.nguon === "de") return payloadTuDe();
    const don_hang = readSizeRows();
    const nhom_ep_keo = $("nhom-ep-keo").value
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const giayNhanhRaw = $("giay-nhanh").value.trim();
    const cacheRaw = $("thu-muc-cache").value.trim();

    const payload = {
      preset: $("preset-select").value || "rap_mau",
      ti_le: Number($("ti-le").value) || 1.0,
      don_hang,
      kho_vai: Number($("kho-vai").value),
      dai_toi_da: Number($("dai-toi-da").value),
      lop_toi_da: parseInt($("lop-toi-da").value, 10),
      buoc_lop: parseInt($("buoc-lop").value, 10),
      ban_toi_da: parseInt($("ban-toi-da").value, 10),
      ao_toi_da: parseInt($("ao-toi-da").value, 10),
      cat_du: Number($("cat-du-pct").value) / 100,
      dau_ban: Number($("dau-ban").value),
      bien_khe: Number($("bien-khe").value),
      gia_vai: parseInt($("gia-vai").value, 10),
      chi_phi_ban: parseInt($("chi-phi-ban").value, 10),
      uu_tien: $("uu-tien").value,
      // Bước 9
      che_do_canh_soi: $("che-do-canh-soi").value,
      nghieng_toi_da: Number($("nghieng-toi-da").value) || 0,
      do_co_x: (Number($("do-co-x-pct").value) || 0) / 100,
      do_co_y: (Number($("do-co-y-pct").value) || 0) / 100,
      khe_rieng: parseKheRieng($("khe-rieng").value),
      nhom_ep_keo,
      chong_lech_mau: $("chong-lech-mau").checked,
      ao_moi_doan: parseInt($("ao-moi-doan").value, 10) || 2,
      // Bước 10
      giay_moi_so_do: Number($("giay-moi-so-do").value) || 2.0,
      so_lan_giac: parseInt($("so-lan-giac").value, 10) || 10,
      song_song_so_do: parseInt($("song-song-so-do").value, 10) || 1,
      giay_nhanh: giayNhanhRaw ? Number(giayNhanhRaw) : null,
      dung_uoc_tinh_thong_minh: $("dung-uoc-tinh").checked,
      dung_column_generation: $("dung-colgen").checked,
      thu_muc_cache: cacheRaw || null,
      // Wave 1 CAD & quy tắc nâng cao
      tu_sua_tu_cat: $("tu-sua-tu-cat").checked,
    };
    const maVai = $("ma-vai").value.trim();
    if (maVai) payload.ma_vai = maVai;
    const gocChiTiet = parseGocChiTiet($("goc-chi-tiet").value);
    if (gocChiTiet) payload.goc_chi_tiet = gocChiTiet;
    const socX = Number($("chu-ky-soc-x").value) || 0;
    const socY = Number($("chu-ky-soc-y").value) || 0;
    const dsSoc = Number($("dung-sai-soc").value);
    if (socX > 0) payload.chu_ky_soc_x = socX;
    if (socY > 0) payload.chu_ky_soc_y = socY;
    if ((socX > 0 || socY > 0) && Number.isFinite(dsSoc) && dsSoc >= 0) payload.dung_sai_soc = dsSoc;
    const nhomSoc = parseNhomCanhSoc($("nhom-canh-soc").value);
    if (nhomSoc) payload.nhom_canh_soc = nhomSoc;
    const vungLoi = parseVungLoiVai($("vung-loi-vai").value);
    if (vungLoi) payload.vung_loi_vai = vungLoi;

    if (state.dxfText) {
      payload.dxf_text = state.dxfText;
      payload.ten_file = state.dxfFileName || "upload.dxf";
    }
    if (state.rulText) {
      payload.rul_text = state.rulText;
    }
    return payload;
  }

  function applyPayloadToForm(data) {
    if (data.don_hang && typeof data.don_hang === "object") setSizeRows(data.don_hang);
    const numMap = {
      kho_vai: "kho-vai",
      dai_toi_da: "dai-toi-da",
      lop_toi_da: "lop-toi-da",
      buoc_lop: "buoc-lop",
      ban_toi_da: "ban-toi-da",
      ao_toi_da: "ao-toi-da",
      dau_ban: "dau-ban",
      bien_khe: "bien-khe",
      gia_vai: "gia-vai",
      chi_phi_ban: "chi-phi-ban",
      nghieng_toi_da: "nghieng-toi-da",
      ao_moi_doan: "ao-moi-doan",
      giay_moi_so_do: "giay-moi-so-do",
      so_lan_giac: "so-lan-giac",
      song_song_so_do: "song-song-so-do",
    };
    for (const [k, id] of Object.entries(numMap)) {
      if (data[k] !== undefined && data[k] !== null) $(id).value = data[k];
    }
    if (data.cat_du !== undefined) $("cat-du-pct").value = Number((data.cat_du * 100).toFixed(2));
    if (data.do_co_x !== undefined) $("do-co-x-pct").value = Number((data.do_co_x * 100).toFixed(2));
    if (data.do_co_y !== undefined) $("do-co-y-pct").value = Number((data.do_co_y * 100).toFixed(2));
    if (data.uu_tien) $("uu-tien").value = data.uu_tien;
    if (data.che_do_canh_soi) $("che-do-canh-soi").value = data.che_do_canh_soi;
    if (data.khe_rieng && typeof data.khe_rieng === "object") {
      $("khe-rieng").value = Object.entries(data.khe_rieng).map(([k, v]) => `${k}:${v}`).join(", ");
    }
    if (Array.isArray(data.nhom_ep_keo)) $("nhom-ep-keo").value = data.nhom_ep_keo.join(", ");
    if (typeof data.chong_lech_mau === "boolean") $("chong-lech-mau").checked = data.chong_lech_mau;
    if (typeof data.dung_uoc_tinh_thong_minh === "boolean") $("dung-uoc-tinh").checked = data.dung_uoc_tinh_thong_minh;
    if (typeof data.dung_column_generation === "boolean") $("dung-colgen").checked = data.dung_column_generation;
    if (data.giay_nhanh !== undefined) $("giay-nhanh").value = data.giay_nhanh ?? "";
    if (data.thu_muc_cache !== undefined) $("thu-muc-cache").value = data.thu_muc_cache ?? "";
    if (data.preset && $("preset-select").querySelector(`option[value="${CSS.escape(data.preset)}"]`)) {
      $("preset-select").value = data.preset;
    }
    if (typeof data.tu_sua_tu_cat === "boolean") $("tu-sua-tu-cat").checked = data.tu_sua_tu_cat;
    if (data.ma_vai !== undefined) $("ma-vai").value = data.ma_vai || "";
    if (data.goc_chi_tiet && typeof data.goc_chi_tiet === "object") {
      $("goc-chi-tiet").value = Object.entries(data.goc_chi_tiet)
        .map(([k, v]) => `${k}:${Array.isArray(v) ? v.join(",") : v}`)
        .join("; ");
    }
    if (data.chu_ky_soc_x !== undefined) $("chu-ky-soc-x").value = data.chu_ky_soc_x;
    if (data.chu_ky_soc_y !== undefined) $("chu-ky-soc-y").value = data.chu_ky_soc_y;
    if (data.dung_sai_soc !== undefined) $("dung-sai-soc").value = data.dung_sai_soc;
    if (Array.isArray(data.nhom_canh_soc)) {
      $("nhom-canh-soc").value = data.nhom_canh_soc.map((g) => (Array.isArray(g) ? g.join(",") : g)).join("; ");
    }
    if (Array.isArray(data.vung_loi_vai)) {
      $("vung-loi-vai").value = data.vung_loi_vai.map((z) => z.join(", ")).join("\n");
    }
  }

  // --- API calls ---
  async function loadPresets() {
    try {
      const res = await fetch("/api/presets");
      const data = await res.json();
      const sel = $("preset-select");
      sel.innerHTML = "";
      for (const p of data.presets || []) {
        const opt = document.createElement("option");
        opt.value = p.id;
        opt.textContent = p.ten;
        opt.dataset.sizes = JSON.stringify(p.sizes_goi_y || []);
        sel.appendChild(opt);
      }
      capNhatNhacDaMaVai();
    } catch (err) {
      console.error("Không tải được presets:", err);
    }
  }

  // Chữ ký đơn hàng: bỏ các khóa chỉ đổi cách giải, để báo cáo không ghép nhầm kết quả của đơn khác
  const KHOA_NGOAI_DON = new Set([
    "uu_tien", "giay_moi_so_do", "so_lan_giac", "song_song_so_do", "giay_nhanh",
    "dung_uoc_tinh_thong_minh", "dung_column_generation", "thu_muc_cache", "cuon_vai", "nguong_gom_co",
  ]);
  function chuKyDon(payload) {
    const khoa = Object.keys(payload).filter((k) => !KHOA_NGOAI_DON.has(k)).sort();
    return JSON.stringify(khoa.map((k) => [k, payload[k]]));
  }

  // Đồng hồ khi đang tính: một lần chạy mất vài chục giây nên phải cho thấy máy vẫn đang làm
  function batTienDo(viec) {
    $("tien-do-viec").textContent = viec;
    const dau = performance.now();
    const giay = () => (performance.now() - dau) / 1000;
    const ve = () => { $("tien-do-giay").textContent = `${Math.floor(giay())} giây`; };
    ve();
    $("tien-do").classList.remove("hidden");
    const hen = setInterval(ve, 1000);
    return () => {
      clearInterval(hen);
      $("tien-do").classList.add("hidden");
      return giay();
    };
  }

  // Báo khi form đã khác đơn của kết quả đang hiện
  function kiemKetQuaCu() {
    let khac = false;
    if (state.chuKyForm && !state.busy) {
      try {
        khac = chuKyDon(buildPayloadFromForm()) !== state.chuKyForm;
      } catch (_) {
        khac = true; // form đang nhập dở
      }
    }
    $("ket-qua-cu").classList.toggle("hidden", !khac);
  }

  // Mỗi lúc một lượt tính: lượt sau chồng lên thì kết quả và trạng thái nút của hai lượt lẫn vào nhau
  function dangTinh() {
    if (state.busy) setFormError("Đang tính, hãy đợi lượt này xong.");
    return state.busy;
  }

  // Đưa một phiên (kết quả vừa chạy, hoặc phương án khác của nó) lên màn hình
  function hienKetQua(kq) {
    state.sessionId = kq.session_id;
    state.erp = kq.erp;
    state.soDoList = kq.so_do;
    state.soDoList.forEach(lichSuCua); // bản đầu của mỗi sơ đồ là bố cục vừa giác
    clearTimeout(state.henRecheck); // thao tác dở dang trên kết quả cũ
    state.henRecheck = null;
    state.drag = null;
    state.activeIndex = 0;
    state.selectedPieceIdx = null;
    state.zoom = 1.0;
    state.baseView = null;
    state.view = null;
    state.pan = null;
    state.highlightSize = null;
    $("cnc-status").classList.add("hidden");
    baoSuaTay();
    $("snap-soc").checked = coLuoiSoc(activeSoDo());
    capNhatPhanTheoLoai();
    renderAll();
    loadCncPath();
  }

  // --- Các phương án của file đề: máy chủ tính sẵn số liệu, bấm vào mới lấy hình ---
  function renderPhuongAn() {
    const pa = state.phuongAn;
    $("phuong-an-card").classList.toggle("hidden", !pa);
    if (!pa) return;
    // Phương án đã mở thì lấy số đang có trên màn hình, vì người dùng có thể đã chỉnh tay
    const soDo = pa.ds.map((_, i) => (i === pa.dang ? state.soDoList : (pa.kq[i] || {}).so_do));
    const so = pa.ds.map((p, i) => (soDo[i] ? tinhChiTieu(soDo[i]) : p));
    const tron = (x) => Number(x.toFixed(2));
    const hsNhat = Math.max(...so.map((p) => tron(p.hieu_suat_pct)));
    const banNhat = Math.min(...so.map((p) => p.so_ban));
    const vaiNhat = Math.min(...so.map((p) => tron(p.tong_vai_m)));
    $("phuong-an-ghi-chu").textContent = pa.ds.length < 3
      ? `Với giới hạn đang đặt, đơn này chỉ ghép được ${pa.ds.length} cách cắt.`
      : "Mặc định chọn hiệu suất cao nhất. Bấm để xem, chỉnh và tải.";
    $("phuong-an-ds").innerHTML = so.map((p, i) => {
      const them = tron(p.tong_vai_m) - vaiNhat;
      const dangDung = i === pa.dang ? '<span class="badge badge-info">Đang dùng</span>' : "";
      const nhan = [
        (soDo[i] || []).some((sd) => !sd.hop_le) && ["danger", "Có lỗi"],
        tron(p.hieu_suat_pct) === hsNhat && ["ok", "Hiệu suất cao nhất"],
        p.so_ban === banNhat && ["muted", "Ít bàn nhất"],
      ].filter(Boolean).map(([kieu, chu]) => `<span class="badge badge-${kieu}">${chu}</span>`).join("");
      return `<button type="button" class="phuong-an${i === pa.dang ? " active" : ""}" data-so="${i}" aria-pressed="${i === pa.dang}" ` +
        `data-chu-thich="Chọn phương án (PA) này. Số mét vải thêm được so với cách dùng ít vải nhất.">` +
        `<span class="pa-dau"><span class="pa-ten">PA ${i + 1}</span>${dangDung}<span class="pa-hs">${fmtNum(p.hieu_suat_pct, 2)}%</span></span>` +
        `<span class="pa-phu"><strong>${fmtNum(p.tong_vai_m, 2)} m</strong> ` +
        `<span>${p.so_so_do} sơ đồ, ${p.so_ban} bàn</span></span>` +
        `<span class="pa-nhan">${them > 0 ? `<span>thêm ${fmtNum(them, 2)} m</span>` : ""}${nhan}</span></button>`;
    }).join("");
  }

  async function chonPhuongAn(i) {
    const pa = state.phuongAn;
    if (!pa || i === pa.dang || dangTinh()) return;
    if (state.markerBusy) {
      baoTrangThai("info", "Đang sửa sơ đồ, hãy đợi xong rồi đổi phương án.");
      return;
    }
    state.busy = true;
    $("phuong-an-ds").children[i].setAttribute("aria-busy", "true");
    try {
      if (!pa.kq[i]) {
        const res = await fetch("/api/phuong-an", {
          method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ session_id: pa.goc, so: i }),
        });
        const kq = await res.json();
        if (!res.ok) throw new Error(kq.loi || `Lỗi máy chủ (${res.status})`);
        pa.kq[i] = kq;
      }
      await choKiemXong(); // lưu nốt chỉnh tay của phương án đang xem
      pa.kq[pa.dang] = { session_id: state.sessionId, erp: state.erp, so_do: state.soDoList };
      pa.dang = i;
      hienKetQua(pa.kq[i]);
    } catch (err) {
      baoTrangThai("danger", err.message || String(err));
    } finally {
      state.busy = false;
      renderPhuongAn();
      $("phuong-an-ds").children[i].focus();
    }
  }

  async function runPlan(payload, tuForm = false) {
    if (dangTinh()) return;
    setFormError("");
    $("ket-qua-cu").classList.add("hidden");
    const dungDongHo = batTienDo("Đang giác sơ đồ");
    state.busy = true;
    capNhatDem(); // nút Demo và JSON ERP điền thẳng vào ô nên không phát sự kiện change
    const btn = $("btn-run");
    const btnPc = $("btn-precosting");
    btn.disabled = true;
    btn.setAttribute("aria-busy", "true");
    if (btnPc) btnPc.disabled = true;
    $("btn-pareto").disabled = true;
    btn.textContent = "Đang chia đơn & giác sơ đồ...";
    try {
      const res = await fetch("/api/plan", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.loi || `Lỗi máy chủ (${res.status})`);
      }
      state.chuKyDon = chuKyDon(payload);
      state.chuKyForm = tuForm ? state.chuKyDon : null;
      state.kqDe = Boolean(data.de);
      state.giayTinh = dungDongHo();
      if (data.de && !data.de.ty_le && payload.de === state.de) dienGioiHan(data.de.gioi_han); // có thể đã tự bớt số bộ cho vừa bàn
      state.sizes = data.sizes || [];
      state.tenChiTiet = data.ten_chi_tiet || [];
      state.gocChoPhep = data.goc_cho_phep || [0, 180];
      state.phuongAn = (data.phuong_an || []).length ? { ds: data.phuong_an, dang: 0, goc: data.session_id, kq: {} } : null;

      // Ghi rõ sơ đồ đang hiện thuộc đề nào, vì ô chọn bên trái có thể đã đổi sang đề khác
      const phien = data.de ? `Kết quả: ${payload.ten_file}` : `Phiên: ${data.session_id.slice(0, 8)}`;
      $("session-badge").textContent = `${phien} · ${fmtNum(data.thoi_gian_s, 1)} giây`;
      $("session-badge").className = "pill pill-info";
      if (state.tenChiTiet.length) {
        $("piece-names-hint").textContent = "Chi tiết trong rập: " + state.tenChiTiet.join(", ");
      }
      $("kpi-solver").textContent = `Giác thử ${data.so_lan_giac} sơ đồ trong ${fmtNum(data.thoi_gian_s, 1)} giây`;
      $("btn-xuat-de").disabled = !data.de || Boolean(data.de.ty_le);
      hienKetQua(data);
      // Màn hình hẹp xếp kết quả bên dưới form: cuộn tới để thấy ngay
      if (window.innerWidth <= 1200) $("khung-ket-qua").scrollIntoView({ block: "start" });
    } catch (err) {
      setFormError(err.message || String(err));
    } finally {
      dungDongHo();
      state.busy = false;
      kiemKetQuaCu();
      btn.disabled = false;
      btn.removeAttribute("aria-busy");
      if (btnPc) btnPc.disabled = false;
      $("btn-pareto").disabled = false;
      btn.textContent = nhanNutChay();
    }
  }

  async function runPreCosting() {
    if (dangTinh()) return;
    setFormError("");
    let payload;
    try {
      payload = buildPayloadFromForm();
      const khoSoSanh = parseKhoSoSanh($("kho-vai-so-sanh").value);
      if (khoSoSanh) payload.kho_vai_so_sanh = khoSoSanh;
    } catch (err) {
      setFormError(err.message || String(err));
      return;
    }
    const btnPc = $("btn-precosting");
    const btnRun = $("btn-run");
    state.busy = true;
    btnPc.disabled = true;
    btnPc.setAttribute("aria-busy", "true");
    btnRun.disabled = true;
    $("btn-pareto").disabled = true;
    btnPc.textContent = "Đang báo giá (<60s)...";
    try {
      const res = await fetch("/api/precosting", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.loi || `Lỗi Pre-Costing (${res.status})`);
      state.preCosting = data;
      // Đang xem kết quả của đề thì giữ nguyên số liệu của nó; báo giá đã có thẻ riêng
      if (data.erp && !(state.kqDe && state.soDoList.length)) {
        state.erp = data.erp;
        renderKPI();
        renderErpPanel();
      }
      renderPreCosting(data);
      $("btn-shadow-compare").disabled = !(state.sessionId || state.erp);
    } catch (err) {
      setFormError(err.message || String(err));
    } finally {
      state.busy = false;
      kiemKetQuaCu();
      btnPc.disabled = false;
      btnPc.removeAttribute("aria-busy");
      btnRun.disabled = false;
      $("btn-pareto").disabled = false;
      btnPc.textContent = "Báo giá nhanh (<60s)";
    }
  }

  // --- So 3 mục tiêu (Pareto) ---
  async function runPareto() {
    if (dangTinh()) return;
    setFormError("");
    let payload;
    try {
      payload = buildPayloadFromForm();
    } catch (err) {
      setFormError(err.message || String(err));
      return;
    }
    const btn = $("btn-pareto");
    const nutKhac = [$("btn-run"), $("btn-precosting")];
    state.busy = true;
    btn.disabled = true;
    btn.setAttribute("aria-busy", "true");
    btn.textContent = "Đang so 3 mục tiêu...";
    for (const b of nutKhac) b.disabled = true;
    const dungDongHo = batTienDo("Đang giác 3 phương án, có thể mất vài phút");
    try {
      const res = await fetch("/api/pareto", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.loi || `Lỗi so 3 mục tiêu (${res.status})`);
      state.lastPareto = { chuKy: chuKyDon(payload), data };
      renderPareto(data);
    } catch (err) {
      setFormError(err.message || String(err));
    } finally {
      dungDongHo();
      state.busy = false;
      kiemKetQuaCu();
      capNhatPhanTheoLoai(); // người dùng có thể đã đổi tab trong lúc chờ
      btn.disabled = false;
      btn.removeAttribute("aria-busy");
      btn.textContent = "So 3 mục tiêu (Pareto)";
      for (const b of nutKhac) b.disabled = false;
    }
  }

  function renderPareto(data) {
    const NHAN = { it_vai: "Ít vải nhất", re_nhat: "Rẻ nhất", it_ban: "Ít bàn cắt nhất" };
    const ds = data.phuong_an || [];
    // Tô theo số liệu thật, chỉ xét phương án hợp lệ
    const nhoNhat = (khoa) => Math.min(...ds.filter((p) => p.hop_le && Number.isFinite(p[khoa])).map((p) => p[khoa]));
    const vaiMin = nhoNhat("tong_vai_m");
    const cpMin = nhoNhat("tong_chi_phi_dong");
    const dau = (v) => (v > 0 ? "+" : "");
    $("pareto-body").innerHTML = ds.map((p) => {
      const itVai = p.hop_le && p.tong_vai_m === vaiMin;
      const reNhat = p.hop_le && p.tong_chi_phi_dong === cpMin;
      const o = (txt, tot, lop = "") => `<td class="num${tot ? " pareto-best" : ""}${lop}">${escapeHtml(txt)}</td>`;
      const loi = p.hop_le ? "" : ` <span class="badge badge-danger">Không hợp lệ</span>`;
      return `<tr${itVai || reNhat ? ' class="highlight-row"' : ""}>` +
        `<td>${escapeHtml(NHAN[p.uu_tien] || p.nhan || p.uu_tien)}${loi}</td>` +
        o(`${fmtNum(p.tong_vai_m, 2)} m`, itVai) +
        o(`${fmtNum(p.dinh_muc_moi_ao_m, 3)} m/áo`) +
        o(String(p.so_ban ?? "—")) +
        o(`${fmtNum(p.hieu_suat_tb_pct, 2)}%`) +
        o(fmtMoney(p.tong_chi_phi_dong), reNhat, " an-khi-de") +
        o(fmtMoney(p.chi_phi_moi_ao_dong), false, " an-khi-de") +
        o(`${dau(p.chenh_vai_m)}${fmtNum(p.chenh_vai_m, 2)} m`) +
        o(`${dau(p.chenh_chi_phi_dong)}${fmtMoney(p.chenh_chi_phi_dong)}`, false, " an-khi-de") +
        "</tr>";
    }).join("");
    $("pareto-time").textContent = `${fmtNum(data.thoi_gian_giay, 1)} s`;
    const card = $("pareto-card");
    card.classList.remove("hidden");
    card.scrollIntoView({ block: "nearest" });
  }

  function renderPreCosting(pc) {
    const card = $("precosting-card");
    card.classList.remove("hidden");
    card.scrollIntoView({ block: "nearest" });
    const badge = $("precosting-badge");
    badge.className = pc.hop_le ? "badge badge-ok" : "badge badge-danger";
    badge.textContent = pc.hop_le
      ? `HỢP LỆ · ${fmtNum(pc.thoi_gian_giay, 2)}s`
      : `LỖI (${(pc.loi || []).length}) · ${fmtNum(pc.thoi_gian_giay, 2)}s`;

    const chips = [
      ["Khổ gốc", `${fmtNum(pc.kho_vai_mm, 0)} mm`],
      ["Định mức", `${fmtNum(pc.dinh_muc_m_moi_ao, 3)} m/áo`],
      ["Tổng vải", `${fmtNum(pc.tong_vai_m, 2)} m`],
      ["Hiệu suất TB", `${fmtNum(pc.hieu_suat_tb_pct, 2)}%`],
      ["Tổng chi phí", fmtMoney(pc.tong_chi_phi_dong)],
      ["Chi phí / áo", fmtMoney(pc.chi_phi_moi_ao_dong)],
    ];
    $("precosting-summary").innerHTML = chips
      .map(([lbl, val]) => `<div class="metric-chip"><div class="metric-chip-label">${escapeHtml(lbl)}</div><div class="metric-chip-val">${escapeHtml(val)}</div></div>`)
      .join("");

    const sBody = $("precosting-sensitivity-body");
    sBody.innerHTML = (pc.do_nhay_hieu_suat || []).length
      ? pc.do_nhay_hieu_suat.map((r) => {
          const sign = r.chenh_hieu_suat_pp > 0 ? "+" : "";
          const cpSign = r.chenh_chi_phi_dong > 0 ? "+" : "";
          return `<tr>
            <td><strong>${sign}${fmtNum(r.chenh_hieu_suat_pp, 1)} đ%</strong></td>
            <td class="num">${fmtNum(r.hieu_suat_pct, 2)}%</td>
            <td class="num">${fmtNum(r.tong_vai_m, 2)} m</td>
            <td class="num">${fmtNum(r.dinh_muc_m_moi_ao, 3)}</td>
            <td class="num">${cpSign}${fmtMoney(r.chenh_chi_phi_dong)}</td>
          </tr>`;
        }).join("")
      : `<tr><td colspan="5" class="muted center">Chưa có bảng độ nhạy</td></tr>`;

    const wNote = $("precosting-width-note");
    const wBody = $("precosting-widths-body");
    const listW = pc.so_sanh_kho_vai || [];
    if (!listW.length) {
      wNote.textContent = "Nhập nhiều khổ (vd: 1650, 1750, 1850) để so sánh khổ rẻ nhất.";
      wBody.innerHTML = `<tr><td colspan="5" class="muted center">Chỉ chạy 1 khổ (${fmtNum(pc.kho_vai_mm, 0)} mm)</td></tr>`;
    } else {
      const saveTxt = pc.tiet_kiem_so_voi_kho_goc_dong > 0
        ? ` — tiết kiệm ${fmtMoney(pc.tiet_kiem_so_voi_kho_goc_dong)} so với khổ gốc`
        : "";
      wNote.textContent = pc.kho_khuyen_nghi_mm
        ? `Khổ khuyến nghị: ${fmtNum(pc.kho_khuyen_nghi_mm, 0)} mm${saveTxt}.`
        : "Không có khổ hợp lệ.";
      wBody.innerHTML = listW.map((w) => {
        const isBest = pc.kho_khuyen_nghi_mm && Math.abs(w.kho_vai_mm - pc.kho_khuyen_nghi_mm) < 1e-3;
        const diff = w.chenh_chi_phi_so_voi_goc_dong;
        const diffTxt = diff === null || diff === undefined ? "—" : (diff > 0 ? "+" : "") + fmtMoney(diff);
        return `<tr class="${isBest ? "highlight-row" : ""}">
          <td>${fmtNum(w.kho_vai_mm, 0)}${isBest ? " ★" : ""}${w.hop_le ? "" : " (Lỗi)"}</td>
          <td class="num">${fmtNum(w.hieu_suat_tb_pct, 2)}%</td>
          <td class="num">${fmtNum(w.tong_vai_m, 2)} m</td>
          <td class="num">${fmtMoney(w.tong_chi_phi_dong)}</td>
          <td class="num">${diffTxt}</td>
        </tr>`;
      }).join("");
    }
  }

  async function runMultiRoll() {
    if (dangTinh()) return;
    setFormError("");
    let payload;
    try {
      payload = buildPayloadFromForm();
      const rawRolls = $("cuon-vai-json").value.trim();
      if (!rawRolls) throw new Error("Hãy nhập danh sách cuộn vải JSON (hoặc bấm 'Dùng mẫu').");
      payload.cuon_vai = JSON.parse(rawRolls);
      const rawNguong = $("nguong-gom-co").value.trim();
      payload.nguong_gom_co = rawNguong === "" ? 0.005 : Number(rawNguong);
      if (!Number.isFinite(payload.nguong_gom_co) || payload.nguong_gom_co < 0) {
        throw new Error("Ngưỡng gom độ co phải là số >= 0.");
      }
    } catch (err) {
      setFormError(err.message || String(err));
      return;
    }
    const btn = $("btn-multi-roll");
    state.busy = true;
    btn.disabled = true;
    btn.setAttribute("aria-busy", "true");
    btn.textContent = "Đang tối ưu đa khổ cuộn...";
    try {
      const res = await fetch("/api/plan/multi-roll", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.loi || `Lỗi đa khổ cuộn (${res.status})`);
      state.multiRoll = data;
      state.lastMultiRoll = { chuKy: chuKyDon(payload), data };
      renderMultiRoll(data);
    } catch (err) {
      setFormError(err.message || String(err));
    } finally {
      state.busy = false;
      btn.disabled = false;
      btn.removeAttribute("aria-busy");
      btn.textContent = "Chạy chia đơn đa khổ cuộn";
    }
  }

  function renderMultiRoll(mr) {
    const card = $("multi-roll-card");
    card.classList.remove("hidden");
    const badge = $("multi-roll-badge");
    badge.className = mr.hop_le ? "badge badge-ok" : "badge badge-danger";
    badge.textContent = mr.hop_le ? `HỢP LỆ (${(mr.nhom || []).length} nhóm)` : `LỖI (${(mr.loi || []).length})`;

    const chips = [
      ["Tổng vải dùng", `${fmtNum(mr.tong_vai_m, 2)} m`],
      ["Đầu cây dư", `${fmtNum(mr.tong_dau_cay_du_m, 2)} m`],
      ["Tổng số bàn", `${mr.tong_so_ban} bàn`],
      ["Cắt / Đặt", `${mr.tong_ao_cat} / ${mr.tong_ao_dat} áo`],
      ["Tổng chi phí", fmtMoney(mr.tong_chi_phi_dong)],
    ];
    $("multi-roll-summary").innerHTML = chips
      .map(([lbl, val]) => `<div class="metric-chip"><div class="metric-chip-label">${escapeHtml(lbl)}</div><div class="metric-chip-val">${escapeHtml(val)}</div></div>`)
      .join("");

    const errBox = $("multi-roll-errors");
    if (mr.loi && mr.loi.length) {
      errBox.classList.remove("hidden");
      errBox.innerHTML = `<strong>Cảnh báo/Lỗi đa cuộn:</strong><ul>${mr.loi.map((e) => `<li>${escapeHtml(e)}</li>`).join("")}</ul>`;
    } else {
      errBox.classList.add("hidden");
      errBox.innerHTML = "";
    }

    $("multi-roll-body").innerHTML = (mr.nhom || []).map((n) => `<tr>
      <td><strong>${escapeHtml(n.nhom_id)}</strong></td>
      <td>${escapeHtml(n.lo_mau)}</td>
      <td class="num">${fmtNum(n.kho_vai, 0)}</td>
      <td class="num">${fmtNum((n.do_co_x || 0) * 100, 1)}% / ${fmtNum((n.do_co_y || 0) * 100, 1)}%</td>
      <td class="num">${fmtNum(n.ton_kho_m, 1)}</td>
      <td class="num">${fmtNum(n.vai_dung_m, 2)}</td>
      <td class="num">${fmtNum(n.dau_cay_du_m, 2)}</td>
      <td class="num">${n.so_ban}</td>
      <td class="num">${fmtMoney(n.chi_phi_dong)}</td>
    </tr>`).join("");
  }

  // Rập có đủ CHINH/LOT/KEO; các preset còn lại chỉ có một mã vải
  const PRESET_DA_MA_VAI = "rap_mau_sx";
  const MAU_LOT_KEO = {
    LOT: { kho_vai: 1480, gia_vai: 25000 },
    KEO: { kho_vai: 1120, gia_vai: 18000 },
  };
  // Tên chi tiết phải có trong rập sản xuất (giac/rap_mau.py), tên lạ bị máy chủ từ chối
  const DEMO_SOC_LOI = {
    preset: PRESET_DA_MA_VAI,
    ma_vai: "CHINH",
    chu_ky_soc_x: 40,
    chu_ky_soc_y: 30,
    dung_sai_soc: 1.0,
    nhom_canh_soc: [["THAN_TRUOC", "THAN_SAU"]],
    vung_loi_vai: [[0, 0, 120, 160], [900, 700, 1050, 820]],
    khe_rieng: {},
    nhom_ep_keo: [],
    goc_chi_tiet: {},
  };

  function boFileDxf() {
    state.dxfText = null;
    state.dxfFileName = null;
    $("dxf-file").value = "";
    $("dxf-file-status").textContent = `Đang dùng preset: ${$("preset-select").value}`;
  }

  function capNhatNhacDaMaVai() {
    const donMaVai = !state.dxfText && $("preset-select").value !== PRESET_DA_MA_VAI;
    const hint = $("multi-fabric-hint");
    hint.classList.toggle("hint-warn", donMaVai);
    hint.textContent = donMaVai
      ? "Rập đang chọn chỉ có một mã vải. Hãy chọn rập sản xuất (rap_mau_sx) để có đủ CHINH/LOT/KEO."
      : "Lót và keo được cắt theo số áo vải chính thực cắt.";
    return donMaVai;
  }

  function chayDemoSocLoi() {
    if (state.busy) return;
    applyPayloadToForm(DEMO_SOC_LOI);
    boFileDxf();
    // File .rul của rập khác sẽ làm hỏng rập demo
    state.rulText = null;
    state.rulFileName = null;
    $("rul-file").value = "";
    $("rul-file-status").textContent = "Không dùng .rul (đọc đủ size từ DXF).";
    capNhatNhacDaMaVai();
    $("cnc-mode").value = "sau";
    try {
      runPlan(buildPayloadFromForm(), true);
    } catch (err) {
      setFormError(err.message || String(err));
    }
  }

  async function runMultiFabric() {
    if (dangTinh()) return;
    setFormError("");
    if (capNhatNhacDaMaVai()) {
      const dongY = window.confirm("Rập đang chọn chỉ có một mã vải. Chuyển sang rập sản xuất (rap_mau_sx) có đủ CHINH/LOT/KEO?");
      if (!dongY) return;
      $("preset-select").value = PRESET_DA_MA_VAI;
      boFileDxf();
      capNhatNhacDaMaVai();
    }
    let payload;
    try {
      payload = buildPayloadFromForm();
      const raw = $("cau-hinh-theo-vai").value.trim();
      if (raw) {
        try {
          payload.cau_hinh_theo_vai = JSON.parse(raw);
        } catch (err) {
          throw new Error(`Cấu hình riêng từng mã vải không phải JSON hợp lệ: ${err.message}`);
        }
      }
    } catch (err) {
      setFormError(err.message || String(err));
      return;
    }
    const btn = $("btn-multi-fabric");
    state.busy = true;
    btn.disabled = true;
    btn.setAttribute("aria-busy", "true");
    btn.textContent = "Đang đồng bộ các mã vải...";
    try {
      const res = await fetch("/api/plan/multi-fabric", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.loi || `Lỗi đa mã vải (${res.status})`);
      state.multiFabric = data;
      renderMultiFabric(data);
      $("multi-fabric-card").scrollIntoView({ behavior: "smooth", block: "nearest" });
    } catch (err) {
      setFormError(err.message || String(err));
    } finally {
      state.busy = false;
      btn.disabled = false;
      btn.removeAttribute("aria-busy");
      btn.textContent = "Đồng bộ đa mã vải (CHINH/LOT/KEO)";
    }
  }

  function renderMultiFabric(mf) {
    $("multi-fabric-card").classList.remove("hidden");
    const cacVai = Object.entries(mf.theo_ma_vai || {});
    const loi = mf.loi || [];
    const tongAo = (bang) => Object.values(bang || {}).reduce((a, b) => a + b, 0);
    const badge = $("multi-fabric-badge");
    badge.className = mf.hop_le ? "badge badge-ok" : "badge badge-danger";
    badge.textContent = mf.hop_le ? `PASS (${cacVai.length} mã vải)` : `LỖI (${loi.length})`;

    const chips = [
      ["Thực cắt / Đặt", `${tongAo(mf.don_thuc_cat)} / ${tongAo(mf.don_hang_goc)} áo`],
      ["Tổng vải", `${fmtNum(mf.tong_vai_m, 2)} m`],
      ["Tổng số bàn", `${mf.tong_so_ban} bàn`],
      ["Tổng chi phí", fmtMoney(mf.tong_chi_phi_dong)],
    ];
    $("multi-fabric-summary").innerHTML = chips
      .map(([lbl, val]) => `<div class="metric-chip"><div class="metric-chip-label">${escapeHtml(lbl)}</div><div class="metric-chip-val">${escapeHtml(val)}</div></div>`)
      .join("");

    const errBox = $("multi-fabric-errors");
    errBox.classList.toggle("hidden", !loi.length);
    errBox.innerHTML = loi.length
      ? `<strong>Lỗi đồng bộ mã vải:</strong><ul>${loi.map((e) => `<li>${escapeHtml(e)}</li>`).join("")}</ul>`
      : "";

    $("multi-fabric-body").innerHTML = cacVai.map(([ma, v]) => {
      const theoSize = Object.entries(v.ao_cat || {}).map(([s, n]) => `${s}: ${n}`).join(" · ");
      const laChinh = ma === mf.ma_vai_chinh;
      return `<tr class="${laChinh ? "highlight-row" : ""}">
        <td><strong>${escapeHtml(ma)}</strong>${laChinh ? ' <span class="ghi-chu-vai">vải chính</span>' : ""}</td>
        <td><span class="badge ${v.hop_le ? "badge-ok" : "badge-danger"}">${v.hop_le ? "PASS" : "LỖI"}</span></td>
        <td class="num">${fmtNum(v.cau_hinh.kho_vai, 0)}</td>
        <td class="num">${tongAo(v.ao_cat)}<div class="ghi-chu-vai">${escapeHtml(theoSize)}</div></td>
        <td class="num">${v.hieu_suat_tb_pct == null ? "—" : `${fmtNum(v.hieu_suat_tb_pct, 2)}%`}</td>
        <td class="num">${fmtNum(v.vai_m, 2)}</td>
        <td class="num">${v.so_ban}</td>
        <td class="num">${fmtMoney(v.chi_phi_dong)}</td>
      </tr>`;
    }).join("");
    $("multi-fabric-foot").innerHTML = `<tr>
      <td colspan="5">Tổng cộng toàn đơn</td>
      <td class="num">${fmtNum(mf.tong_vai_m, 2)}</td>
      <td class="num">${mf.tong_so_ban}</td>
      <td class="num">${fmtMoney(mf.tong_chi_phi_dong)}</td>
    </tr>`;
  }

  async function runShadowCompare() {
    const errBox = $("shadow-error");
    errBox.classList.add("hidden");
    if (!state.sessionId && !state.erp) {
      errBox.textContent = "Hãy chạy chia đơn hoặc Báo giá nhanh trước khi đối chứng với xưởng.";
      errBox.classList.remove("hidden");
      return;
    }
    const body = {
      san_luong_nam: parseInt($("shadow-san-luong").value, 10) || 100000,
    };
    if (state.sessionId) body.session_id = state.sessionId;
    else body.erp_ai = state.erp;

    const vaiRaw = $("shadow-vai-m").value.trim();
    const daiRaw = $("shadow-dai-mm").value.trim();
    const hsRaw = $("shadow-hs-pct").value.trim();
    if (vaiRaw) body.tong_vai_xuong_m = Number(vaiRaw);
    if (daiRaw) body.dai_xuong_mm = Number(daiRaw);
    if (hsRaw) body.hieu_suat_xuong_pct = Number(hsRaw);
    if (state.shadowDxfText) body.dxf_xuong_text = state.shadowDxfText;

    const btn = $("btn-shadow-compare");
    btn.disabled = true;
    btn.textContent = "Đang đối chứng...";
    try {
      await choKiemXong();
      const res = await fetch("/api/shadow-compare", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.loi || `Lỗi Shadow Mode (${res.status})`);
      state.lastShadow = { sessionId: body.session_id || null, data };
      $("shadow-result").classList.remove("hidden");
      const chips = [
        ["Vải hệ thống / Xưởng", `${fmtNum(data.vai_ai_m, 2)} / ${fmtNum(data.vai_xuong_m, 2)} m`],
        ["Hiệu suất hệ thống / Xưởng", `${fmtNum(data.hieu_suat_ai_pct, 2)}% / ${data.hieu_suat_xuong_pct != null ? fmtNum(data.hieu_suat_xuong_pct, 2) + "%" : "—"}`],
        ["Tiết kiệm vải", `${fmtNum(data.tiet_kiem_vai_m, 2)} m (${fmtNum(data.tiet_kiem_pct, 2)}%)`],
        ["Tiết kiệm đơn này", fmtMoney(data.tiet_kiem_dong)],
        ["Ước tính / năm", fmtMoney(data.tiet_kiem_nam_uoc_tinh_dong)],
      ];
      $("shadow-metrics").innerHTML = chips
        .map(([lbl, val]) => `<div class="metric-chip"><div class="metric-chip-label">${escapeHtml(lbl)}</div><div class="metric-chip-val">${escapeHtml(val)}</div></div>`)
        .join("");
      renderShadowBars(data);
      const concl = $("shadow-conclusion");
      concl.className = data.tiet_kiem_vai_m >= 0 ? "alert alert-ok" : "alert alert-danger";
      concl.textContent = data.ket_luan;
    } catch (err) {
      errBox.textContent = err.message || String(err);
      errBox.classList.remove("hidden");
    } finally {
      btn.disabled = !(state.sessionId || state.erp);
      btn.textContent = "Đối chứng với xưởng";
    }
  }

  // Hai thanh đúng tỷ lệ, gốc 0. Trả [{nhan, pct, chu}] hoặc [] khi không đủ số liệu
  function tinhThanhDoiChung(data) {
    const duong = (...ds) => ds.find((v) => Number.isFinite(v) && v > 0);
    const xuong = duong(data.tong_vai_xuong_m, data.vai_xuong_m);
    const minh = duong(data.tong_vai_he_thong_m, data.vai_ai_m);
    const hsXuong = duong(data.hieu_suat_xuong_pct);
    const hsMinh = duong(data.hieu_suat_ai_pct);
    let cap;
    if (xuong && minh) {
      cap = [["Vải xưởng", xuong, `${fmtNum(xuong, 2)} m`], ["Hệ thống mình", minh, `${fmtNum(minh, 2)} m`]];
    } else if (hsXuong && hsMinh) {
      // Cùng diện tích rập: lượng vải tỷ lệ nghịch với hiệu suất
      cap = [["Vải xưởng", 1 / hsXuong, `HS ${fmtNum(hsXuong, 2)}%`], ["Hệ thống mình", 1 / hsMinh, `HS ${fmtNum(hsMinh, 2)}%`]];
    } else {
      return [];
    }
    const lon = Math.max(cap[0][1], cap[1][1]);
    return cap.map(([nhan, v, chu]) => ({ nhan, pct: +((v / lon) * 100).toFixed(2), chu }));
  }

  function renderShadowBars(data) {
    const thanh = tinhThanhDoiChung(data);
    const box = $("shadow-bars");
    box.classList.toggle("hidden", !thanh.length);
    box.innerHTML = thanh.map((t, i) =>
      `<div class="shadow-bar-row"><span class="shadow-bar-label">${escapeHtml(t.nhan)}</span>` +
      `<span class="shadow-bar-track"><span class="shadow-bar-fill ${i ? "bar-minh" : "bar-xuong"}" style="width:${t.pct}%"></span></span>` +
      `<span class="shadow-bar-val">${escapeHtml(t.chu)}</span></div>`).join("");
  }

  // --- Khóa mảnh, giác phần còn lại, nén chặt ---
  function daKhoa(sd, idx) {
    return Boolean(sd && sd.khoa && sd.khoa.has(idx));
  }

  function duocSuaTay(sd, idx) {
    return !state.markerBusy && !state.dangKiem && !daKhoa(sd, idx);
  }

  function togglePinSelected() {
    const sd = activeSoDo();
    const idx = state.selectedPieceIdx;
    if (!sd || idx === null || state.markerBusy) return;
    sd.khoa = sd.khoa || new Set();
    if (!sd.khoa.delete(idx)) sd.khoa.add(idx);
    renderSVG();
    updateToolbarButtons();
  }

  // Lịch sử sửa tay của từng sơ đồ: sd.lichSu là các bản đã kiểm hợp lệ, sd.buoc là bản đang dùng
  const SO_BAN_LICH_SU = 50;
  const SO_LIEU_SO_DO = ["dai_mm", "hieu_suat", "hieu_suat_pct", "hop_le", "min_gap_mm", "loi", "bad_placements", "phan_tich"];

  function chupBan(nguon) {
    return {
      so_lieu: Object.fromEntries(SO_LIEU_SO_DO.map((k) => [k, nguon[k]])),
      chi_tiet: nguon.chi_tiet.map((ct) => ({ ...ct })),
      khoa: new Set(nguon.khoa),
    };
  }

  function lichSuCua(sd) {
    if (!sd.lichSu) {
      sd.lichSu = [chupBan(sd)];
      sd.buoc = 0;
    }
    return sd.lichSu;
  }

  function cungViTri(a, b) {
    const lechGoc = ((a.goc - b.goc + 540) % 360) - 180; // máy chủ trả góc trong [0, 360)
    return a.ma === b.ma && [lechGoc, a.tx - b.tx, a.ty - b.ty].every((d) => Math.abs(d) < 1e-6);
  }

  function cungBoCuc(ds1, ds2) {
    return ds1.length === ds2.length && ds1.every((ct, i) => cungViTri(ct, ds2[i]));
  }

  // Bố cục đang hiện khác bản hợp lệ gần nhất: đang chờ kiểm, hoặc mảnh vừa xoay còn chạm mảnh khác
  function chuaLuu(sd) {
    return !cungBoCuc(sd.chi_tiet, lichSuCua(sd)[sd.buoc].chi_tiet);
  }

  // `suaTay`: thứ tự mảnh không đổi nên khi hoàn tác vẫn giữ các mảnh đang khóa
  function themBan(sd, ban, suaTay) {
    const ls = lichSuCua(sd);
    if (cungBoCuc(ls[sd.buoc].chi_tiet, ban.chi_tiet)) return;
    ls[sd.buoc].khoa = new Set(sd.khoa);
    ls.splice(sd.buoc + 1, ls.length, { ...ban, suaTay });
    if (ls.length > SO_BAN_LICH_SU) ls.shift();
    sd.buoc = ls.length - 1;
  }

  function napBan(sd, ban) {
    Object.assign(sd, ban.so_lieu);
    sd.chi_tiet = ban.chi_tiet.map((ct) => ({ ...ct }));
  }

  function buocLichSu(huong) {
    if (state.drag) return;
    return choKiemXong(() => {
      const sd = activeSoDo();
      if (!sd || state.markerBusy || state.drag) return;
      const ls = lichSuCua(sd);
      const dangDo = chuaLuu(sd);
      if (dangDo && huong > 0) return;
      const buoc = dangDo ? sd.buoc : sd.buoc + huong; // còn dở dang thì bỏ phần dở dang trước
      if (!ls[buoc]) return;
      if (buoc !== sd.buoc) {
        ls[sd.buoc].khoa = new Set(sd.khoa);
        if (!ls[Math.max(buoc, sd.buoc)].suaTay) {
          sd.khoa = new Set(ls[buoc].khoa);
          state.selectedPieceIdx = null;
        }
        sd.buoc = buoc;
      }
      napBan(sd, ls[buoc]);
      renderMarkerMeta();
      renderSVG();
      updateToolbarButtons();
      triggerRecheck(); // lưu bản này vào phiên trên máy chủ
    });
  }

  // Chờ lần kiểm đang dở, để thao tác sau và file xuất ra luôn dựa trên bố cục đã kiểm.
  // `viec` chạy ngay khi hết chờ, nên nhiều thao tác bấm dồn vẫn lần lượt từng cái
  async function choKiemXong(viec = () => {}) {
    while (state.dangKiem || state.henRecheck) {
      if (!state.dangKiem) triggerRecheck();
      await state.dangKiem;
    }
    return viec();
  }

  function baoTrangThai(kieu, noiDung) {
    const box = $("cnc-status");
    box.className = `alert alert-${kieu}`;
    box.textContent = noiDung;
    if (kieu === "danger") box.scrollIntoView({ block: "nearest" }); // nằm dưới hình nên có thể ngoài màn
  }

  // Báo nổi trên sơ đồ, không đẩy sơ đồ lên xuống giữa hai lần kéo. Không có nội dung thì ẩn
  function baoSuaTay(kieu, noiDung) {
    const box = $("bao-sua-tay");
    clearTimeout(state.henAnBao);
    box.className = noiDung ? `alert alert-${kieu}` : "hidden";
    box.textContent = noiDung || "";
    if (noiDung) state.henAnBao = setTimeout(baoSuaTay, 7000);
  }

  function lyDoNgan(loi) {
    const ten = (ma) => ma.replace("|", " cỡ ");
    const cham = loi.match(/\(\d+\/(.+) - \d+\/(.+)\): /);
    if (cham) return `${ten(cham[1])} chồng hoặc quá sát ${ten(cham[2])}.`;
    const ngoai = loi.match(/\(set \d+, (.+)\): ra ngoài/);
    if (ngoai) return `${ten(ngoai[1])} ra ngoài tấm vải.`;
    const chieu = loi.match(/size (.+) vi phạm quy tắc cung_chieu_ao/);
    if (chieu) return `cỡ ${chieu[1]} có bộ bị quay trái chiều, phải xoay đủ các chi tiết của bộ đó.`;
    return loi.replace(/^\([\d, ]*\): /, "");
  }

  // Gửi sơ đồ đang xem lên bộ giác rồi thay bằng sơ đồ trả về
  async function suaSoDoTrenServer(btn, url, them, dangLam, bao) {
    const sd = activeSoDo();
    if (!sd || !state.sessionId || state.markerBusy) return;
    const idx = state.activeIndex;
    const sessionId = state.sessionId;
    state.markerBusy = true;
    btn.setAttribute("aria-busy", "true");
    updateToolbarButtons();
    baoTrangThai("info", dangLam);
    try {
      const res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          session_id: sessionId,
          so_do_index: idx,
          vi_tri: sd.chi_tiet.map((ct) => ({ ma: ct.ma, goc: ct.goc, tx: ct.tx, ty: ct.ty })),
          ...them,
        }),
      });
      const data = await res.json();
      if (sessionId !== state.sessionId) return; // đã chạy đơn khác trong lúc chờ
      if (!res.ok) throw new Error(data.loi || `Lỗi máy chủ (${res.status})`);
      data.so_do.khoa = new Set(data.chi_so_khoa || []);
      themBan(sd, chupBan(data.so_do), false);
      data.so_do.lichSu = sd.lichSu;
      data.so_do.buoc = sd.buoc;
      state.soDoList[idx] = data.so_do;
      state.erp = data.erp;
      if (idx === state.activeIndex) state.selectedPieceIdx = null;
      renderAll();
      loadCncPath();
      baoTrangThai("ok", bao(data));
    } catch (err) {
      if (sessionId === state.sessionId) baoTrangThai("danger", err.message || String(err));
    } finally {
      state.markerBusy = false;
      btn.removeAttribute("aria-busy");
      updateToolbarButtons();
    }
  }

  function runPinRenest() {
    return choKiemXong(() => {
      const sd = activeSoDo();
      if (!sd || !sd.khoa || !sd.khoa.size) return;
      const daiCu = sd.dai_mm;
      suaSoDoTrenServer($("btn-pin-renest"), "/api/pin-renest", { chi_so_khoa: [...sd.khoa] },
        `Đang giác phần còn lại, giữ ${sd.khoa.size} mảnh khóa...`,
        (d) => `Đã giác phần còn lại, giữ nguyên ${d.so_manh_khoa} mảnh khóa. ` +
          `Dài ${fmtNum(daiCu, 1)} → ${fmtNum(d.so_do.dai_mm, 1)} mm (${fmtNum(d.thoi_gian_giay, 1)} s).`);
    });
  }

  function runOptimizeMarker() {
    return choKiemXong(() => {
      const sd = activeSoDo();
      if (!sd) return;
      const soKhoa = sd.khoa ? sd.khoa.size : 0;
      suaSoDoTrenServer($("btn-optimize-marker"), "/api/optimize-marker", {}, "Đang nén chặt sơ đồ...", (d) => {
        const ketQua = d.rut_ngan_mm > 0.05 ? `rút ngắn ${fmtNum(d.rut_ngan_mm, 1)} mm`
          : d.rut_ngan_mm < -0.05 ? `dài thêm ${fmtNum(-d.rut_ngan_mm, 1)} mm để hết lỗi khe`
            : "sơ đồ đã chặt, không rút ngắn thêm được";
        return `Nén chặt: ${ketQua}. Dài ${fmtNum(d.dai_truoc_mm, 1)} → ${fmtNum(d.dai_sau_mm, 1)} mm ` +
          `(${fmtNum(d.thoi_gian_giay, 1)} s).` + (soKhoa ? ` Đã mở khóa ${soKhoa} mảnh vì nén dời mọi mảnh.` : "");
      });
    });
  }

  // --- Phân tích sơ đồ: điểm nối vải và lệch màu theo khổ ---
  function goiYNoiVai(sd) {
    return (sd && sd.phan_tich && sd.phan_tich.noi_vai && sd.phan_tich.noi_vai.goi_y) || [];
  }

  function renderSplice() {
    const svg = $("marker-svg");
    for (const cu of svg.querySelectorAll(".splice-overlay")) cu.remove();
    const sd = activeSoDo();
    if (!sd || !$("show-splice").checked) return;
    const target = svg.querySelector(".layer-overlays") || svg;
    const lop = createSvgEl("g", { class: "splice-overlay", "pointer-events": "none" });
    for (const g of goiYNoiVai(sd)) {
      lop.appendChild(createSvgEl("rect", {
        x: g.x_trai_mm, y: 0, width: Math.max(g.x_phai_mm - g.x_trai_mm, 0), height: sd.kho_vai, class: "splice-band",
      }));
      lop.appendChild(createSvgEl("line", {
        x1: g.x_noi_mm, y1: -30, x2: g.x_noi_mm, y2: sd.kho_vai + 30, class: "splice-line",
      }));
      const chu = createSvgEl("text", { x: g.x_noi_mm, y: sd.kho_vai - 16, class: "splice-label", "font-size": "var(--chu-thuoc)" });
      chu.textContent = `SPLICE #${g.thu_tu}` + (g.sach_hoan_toan ? "" : ` (qua ${g.so_manh_cat_qua} mảnh)`);
      lop.appendChild(chu);
    }
    target.appendChild(lop);
  }

  function renderYBand(sd) {
    const badge = $("meta-yband");
    const lm = sd.phan_tich && sd.phan_tich.lech_mau_y;
    badge.classList.toggle("hidden", !lm);
    if (!lm) return;
    const [lop, chu] = {
      TOT: ["badge-ok", "TỐT"],
      TRUNG_BINH: ["badge-warn", "TB"],
      CANH_BAO: ["badge-danger", "CẢNH BÁO"],
    }[lm.muc_do_tong] || ["badge-muted", "—"];
    badge.className = `badge ${lop} an-khi-de`;
    badge.textContent = `Lệch Y: ${chu}`;
    // Giữ câu giải thích trong trang, thêm số liệu của sơ đồ đang xem bên dưới
    badge.dataset.moTa ||= badge.dataset.chuThich;
    badge.dataset.chuThich = badge.dataset.moTa + "\n" + (lm.theo_size || []).map((s) =>
      `${s.size}: ${s.so_manh} mảnh, chênh Y ${fmtNum(s.chenh_lech_y_mm, 0)} mm, ` +
      `lệch biên–giữa ${fmtNum(s.lech_bien_giua_pct, 1)}%${s.ghi_chu ? ` (${s.ghi_chu})` : ""}`).join("\n");
  }

  // Kiểm sơ đồ đang xem trên máy chủ rồi giữ lại, hoặc trả về bản hợp lệ gần nhất
  function triggerRecheck(options = {}) {
    clearTimeout(state.henRecheck);
    state.henRecheck = null;
    const sd = activeSoDo();
    if (!state.sessionId || !sd) return;
    boDuongCnc(); // mảnh đã dời: đường cắt cũ không còn đúng
    $("cnc-status").classList.add("hidden"); // thông báo trước đó nói về sơ đồ chưa sửa
    baoSuaTay();
    const lan = guiKiem({ ...options, sd, idx: state.activeIndex, sessionId: state.sessionId }).finally(() => {
      if (state.dangKiem === lan) state.dangKiem = null;
    });
    state.dangKiem = lan;
  }

  async function guiKiem({ sd, idx, sessionId, datLaiGoc, xoay }) {
    const truoc = lichSuCua(sd)[sd.buoc];
    const body = { session_id: sessionId, so_do_index: idx, luu_vao_phien: true };
    if (datLaiGoc) {
      body.dat_lai_goc = true;
    } else {
      body.vi_tri = sd.chi_tiet.map((ct) => ({ ma: ct.ma, goc: ct.goc, tx: ct.tx, ty: ct.ty }));
      body.chi_luu_khi_hop_le = truoc.so_lieu.hop_le;
    }
    let bao = null;
    try {
      const res = await fetch("/api/recheck", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.loi || `Lỗi recheck (${res.status})`);
      if (sessionId !== state.sessionId) return; // đã chạy đơn khác trong lúc chờ
      const ban = chupBan(data);
      const lyDo = lyDoNgan((data.loi || [])[0] || "vị trí mới không hợp lệ.");
      if (datLaiGoc) {
        // Bộ giác lại có thể đã đổi thứ tự mảnh: thay cả danh sách và bỏ khóa
        themBan(sd, ban, false);
        napBan(sd, ban);
        sd.khoa = new Set();
        if (idx === state.activeIndex) state.selectedPieceIdx = null;
      } else if (data.hop_le || !truoc.so_lieu.hop_le) {
        // Bản trước đã lỗi sẵn thì không có gì để trả về: giữ để sửa dần
        themBan(sd, ban, true);
        napBan(sd, ban);
      } else if (xoay) {
        napBan(sd, ban);
        bao = ["info", `Mảnh vừa xoay chưa hợp lệ nên chưa lưu: ${lyDo} Kéo tới chỗ đủ trống, xoay cho đủ bộ, hoặc bấm Hoàn tác.`];
      } else {
        napBan(sd, truoc);
        bao = ["danger", `Đã trả về bản hợp lệ gần nhất: ${lyDo}`];
      }
      if (data.da_luu && data.erp) state.erp = data.erp;
    } catch (err) {
      if (sessionId !== state.sessionId) return;
      if (!datLaiGoc) napBan(sd, truoc);
      bao = ["danger", `Không kiểm được trên máy chủ (${err.message || err}). Sơ đồ đang ở bản hợp lệ gần nhất.`];
    }
    renderKPI();
    renderMarkerTabs();
    renderMarkerMeta();
    renderSVG();
    renderErpPanel();
    updateToolbarButtons();
    loadCncPath();
    if (bao) baoSuaTay(bao[0], (idx === state.activeIndex ? "" : `Sơ đồ ${idx + 1}: `) + bao[1]);
  }

  // --- Đường cắt CNC trước/sau tối ưu ---
  function boDuongCnc() {
    state.cncSeq++;
    state.cnc = null;
    renderCnc();
  }

  async function loadCncPath() {
    boDuongCnc();
    const seq = state.cncSeq;
    const sd = activeSoDo();
    if ($("cnc-mode").value === "tat" || !state.sessionId || !sd) return;
    try {
      const res = await fetch("/api/cnc-path", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          session_id: state.sessionId,
          so_do_index: state.activeIndex,
          vi_tri: sd.chi_tiet.map((ct) => ({ ma: ct.ma, goc: ct.goc, tx: ct.tx, ty: ct.ty })),
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.loi || `Lỗi đường CNC (${res.status})`);
      if (seq !== state.cncSeq) return; // bỏ qua phản hồi cũ
      state.cnc = data;
      renderCnc();
    } catch (err) {
      if (seq !== state.cncSeq) return;
      $("cnc-compare").textContent = err.message || String(err);
      $("cnc-compare").classList.remove("hidden");
    }
  }

  function renderCnc() {
    const svg = $("marker-svg");
    for (const cu of svg.querySelectorAll(".cnc-overlay")) cu.remove();
    const mode = $("cnc-mode").value;
    const sd = activeSoDo();
    const strip = $("cnc-compare");
    strip.classList.toggle("hidden", !state.cnc || mode === "tat");
    if (!state.cnc || mode === "tat" || !sd) return;

    const tk = state.cnc.thong_ke;
    const mm = (v) => Math.round(v).toLocaleString("vi-VN");
    strip.textContent =
      `Dao chạy không: ${mm(tk.air_travel_truoc_mm)} → ${mm(tk.air_travel_sau_mm)} mm (-${fmtNum(tk.giam_air_travel_pct, 1)}%)`;

    const kho = sd.kho_vai;
    const overlay = createSvgEl("g", { class: `cnc-overlay cnc-${mode}`, "pointer-events": "none" });
    for (const [[x0, y0], [x1, y1]] of state.cnc[`${mode}_duong_bay`]) {
      const line = createSvgEl("line", { x1: x0, y1: kho - y0, x2: x1, y2: kho - y1, class: "cnc-bay" });
      if (Math.hypot(x1 - x0, y1 - y0) > 60) line.setAttribute("marker-end", `url(#cnc-mui-ten-${mode})`);
      overlay.appendChild(line);
    }
    for (const c of state.cnc[`${mode}_thu_tu`]) {
      const [x, y] = c.diem_vao;
      overlay.appendChild(createSvgEl("circle", { cx: x, cy: kho - y, r: 10, class: "cnc-vao" }));
      const so = createSvgEl("text", { x: x + 14, y: kho - y - 12, class: "cnc-so", "font-size": "var(--chu-thuoc)" });
      so.textContent = `#${c.thu_tu}`;
      overlay.appendChild(so);
    }
    (svg.querySelector(".layer-overlays") || svg).appendChild(overlay);
  }

  // --- Snap lưới sọc khi sửa tay (server vẫn kiểm lại bằng /api/recheck) ---
  function coLuoiSoc(sd) {
    return Boolean(sd) && (sd.chu_ky_soc_x > 0 || sd.chu_ky_soc_y > 0);
  }

  // Các tên phải cùng pha sọc với `ten`: gộp những nhóm có chi tiết chung, như gop_nhom_canh_soc ở server
  function nhomCungPha(sd, ten) {
    const nhom = new Set([ten]);
    let truoc = 0;
    while (nhom.size !== truoc) {
      truoc = nhom.size;
      for (const g of sd.nhom_canh_soc || []) {
        if (g.some((t) => nhom.has(t))) g.forEach((t) => nhom.add(t));
      }
    }
    return nhom;
  }

  // Vị trí gần (tx, ty) nhất nằm trên lưới sọc; lưới lấy pha của mảnh cùng nhóm, cùng size nếu có
  function hutLuoiSoc(sd, idx, tx, ty) {
    const ct = sd.chi_tiet[idx];
    const nhom = nhomCungPha(sd, ct.ten);
    const coNhom = (sd.nhom_canh_soc || []).some((g) => g.includes(ct.ten));
    const moc = coNhom && sd.chi_tiet.find((k, i) => i !== idx && k.size === ct.size && nhom.has(k.ten));
    const hut = (v, chuKy, pha) => (chuKy > 0 ? pha + Math.round((v - pha) / chuKy) * chuKy : v);
    return [hut(tx, sd.chu_ky_soc_x, moc ? moc.tx : 0), hut(ty, sd.chu_ky_soc_y, moc ? moc.ty : 0)];
  }

  function dangSnap(sd, ev) {
    return $("snap-soc").checked && !ev.altKey && coLuoiSoc(sd);
  }

  async function exportMarker(fmt) {
    await choKiemXong();
    const sd = activeSoDo();
    if (!state.sessionId || !sd) return;
    if (chuaLuu(sd)) {
      baoSuaTay("danger", "Chưa xuất: mảnh vừa xoay chưa hợp lệ. Sửa tiếp hoặc bấm Hoàn tác rồi xuất lại.");
      return;
    }
    try {
      const res = await fetch("/api/export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          session_id: state.sessionId,
          so_do_index: state.activeIndex,
          dinh_dang: fmt,
          vi_tri: sd.chi_tiet.map((ct) => ({
            ma: ct.ma,
            goc: ct.goc,
            tx: ct.tx,
            ty: ct.ty,
          })),
        }),
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.loi || `Lỗi xuất file (${res.status})`);
      }
      const blob = await res.blob();
      if (fmt === "cut") {
        const savedPct = res.headers.get("X-CNC-Air-Travel-Saved-Pct");
        const beforeMm = res.headers.get("X-CNC-Air-Travel-Before-Mm");
        const afterMm = res.headers.get("X-CNC-Air-Travel-After-Mm");
        if (savedPct !== null) {
          baoTrangThai("ok", `Đã xuất ISO .cut. Tối ưu CNC giảm ${savedPct}% chạy không tải (${beforeMm || "—"} mm → ${afterMm || "—"} mm).`);
        }
      }
      const disp = res.headers.get("Content-Disposition") || "";
      const match = disp.match(/filename="([^"]+)"/);
      const filename = match ? match[1] : `so_do_${state.activeIndex + 1}.${fmt}`;
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      showRecheckErrors([err.message || String(err)]);
    }
  }

  // --- Báo cáo sản xuất 1-click ---
  // Chỉ gửi kết quả thuộc đúng phiên / đúng đơn đang xem
  function goiBaoCao() {
    const cungDon = (kq) => (kq && kq.chuKy === state.chuKyDon ? kq.data : null);
    const shadow = state.lastShadow;
    return {
      session_id: state.sessionId,
      shadow: shadow && shadow.sessionId === state.sessionId ? shadow.data : null,
      pareto: cungDon(state.lastPareto),
      multi_roll: cungDon(state.lastMultiRoll),
    };
  }

  function taiTuUrl(url, tenFile) {
    const a = document.createElement("a");
    a.href = url;
    a.download = tenFile;
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  async function exportReport() {
    if (!state.sessionId || !state.soDoList.length) return;
    const btn = $("btn-export-report");
    // Mở tab ngay trong cú bấm để không bị chặn popup; null nghĩa là trình duyệt đã chặn
    let tab = null;
    try {
      tab = window.open("", "_blank");
    } catch {
      tab = null;
    }
    btn.disabled = true;
    btn.setAttribute("aria-busy", "true");
    baoTrangThai("info", "Đang dựng báo cáo sản xuất...");
    try {
      await choKiemXong();
      if (state.soDoList.some(chuaLuu)) {
        throw new Error("Có mảnh vừa xoay chưa hợp lệ nên chưa xuất báo cáo. Hãy kéo mảnh tới chỗ đủ trống hoặc bấm Hoàn tác.");
      }
      const body = goiBaoCao();
      const res = await fetch("/api/export-report", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.loi || `Lỗi xuất báo cáo (${res.status})`);
      const url = URL.createObjectURL(new Blob([data.html], { type: "text/html;charset=utf-8" }));
      taiTuUrl(url, data.ten_file);
      const daMoTab = Boolean(tab && !tab.closed);
      if (daMoTab) {
        tab.opener = null;
        tab.location.replace(url);
      }
      setTimeout(() => URL.revokeObjectURL(url), 60000);
      const kem = [["Shadow", body.shadow], ["Pareto", body.pareto], ["Đa cuộn", body.multi_roll]]
        .filter(([, v]) => v)
        .map(([ten]) => ten);
      baoTrangThai("ok",
        `Đã tải ${data.ten_file} (${data.so_so_do} sơ đồ${kem.length ? ", kèm " + kem.join(", ") : ""}). ` +
        (daMoTab ? "Bản in đã mở ở tab mới." : "Trình duyệt chặn tab mới: hãy mở file vừa tải để in."));
    } catch (err) {
      if (tab && !tab.closed) tab.close();
      baoTrangThai("danger", err.message || String(err));
    } finally {
      btn.disabled = !state.sessionId || !state.soDoList.length;
      btn.removeAttribute("aria-busy");
    }
  }

  // --- Render tổng thể ---
  function activeSoDo() {
    return state.soDoList[state.activeIndex] || null;
  }

  function renderAll() {
    renderKPI();
    renderMarkerTabs();
    renderMarkerMeta();
    renderSVG();
    renderLegend();
    renderErpPanel();
    updateToolbarButtons();
    for (const btn of document.querySelectorAll(".export-btn")) {
      btn.disabled = !state.sessionId || !state.soDoList.length;
    }
    $("btn-export-report").disabled = !state.sessionId || !state.soDoList.length;
    $("btn-copy-erp").disabled = !state.erp;
    $("btn-shadow-compare").disabled = !(state.sessionId || state.erp);
  }

  function renderKPI() {
    const erp = state.erp;
    if (!erp) return;
    // Báo giá nhanh không giác sơ đồ nào: không ghép số sơ đồ và vải thừa của kết quả cũ vào
    const coSoDo = state.soDoList.length && erp !== (state.preCosting || {}).erp;
    $("kpi-vai").textContent = `${fmtNum(erp.tong_vai_m, 2)} m`;
    $("kpi-dinh-muc").textContent = `Định mức: ${fmtNum(erp.dinh_muc_moi_ao_m, 3)} m/sản phẩm` +
      (coSoDo && state.kqDe ? `, thừa ${fmtNum(tinhChiTieu(state.soDoList).vai_thua_m, 1)} m` : "");
    $("kpi-ban").textContent = `${coSoDo ? `${state.soDoList.length} sơ đồ, ` : ""}${erp.so_ban} bàn`;
    $("kpi-ao").textContent = `Cắt ${erp.tong_ao_cat}/${erp.tong_ao_dat} sản phẩm (dư ${fmtNum(erp.ty_le_cat_du_pct, 2)}%)`;
    $("kpi-chi-phi").textContent = fmtMoney(erp.tong_chi_phi_dong);
    $("kpi-cp-ao").textContent = `Chi phí/áo: ${fmtMoney(erp.chi_phi_moi_ao_dong)}`;
    const solver = $("kpi-solver");
    if (coSoDo && state.kqDe) {
      // runPlan đã ghi thời gian máy chủ ở thanh trên cùng. Chỉ tiêu 8 tính cả thời gian chờ.
      solver.textContent = solver.textContent.split(" trong ")[0];
      solver.setAttribute("data-chu-thich", "Số sơ đồ phần mềm đã thử để tìm cách cắt.");
    } else {
      solver.removeAttribute("data-chu-thich");
      if (!coSoDo && state.preCosting) solver.textContent = `Báo giá nhanh trong ${fmtNum(state.preCosting.thoi_gian_giay, 1)} giây`;
    }
    $("kpi-hieu-suat").textContent = `${fmtNum(erp.hieu_suat_tb_pct, 2)}%`;

    const statusEl = $("kpi-status");
    if (erp.hop_le) {
      statusEl.innerHTML = `<span class="badge badge-ok">HỢP LỆ</span>`;
    } else {
      statusEl.innerHTML = `<span class="badge badge-danger">LỖI (${erp.so_loi})</span>`;
    }
    $("kpi-gap").textContent =
      erp.min_gap_mm !== null && erp.min_gap_mm !== undefined
        ? `Khe nhỏ nhất: ${fmtNum(erp.min_gap_mm, 4)} mm`
        : "Khe nhỏ nhất: —";
  }

  function chonSoDo(idx) {
    if (state.henRecheck) triggerRecheck(); // kiểm nốt sơ đồ đang sửa trước khi chuyển
    baoSuaTay();
    state.activeIndex = idx;
    state.selectedPieceIdx = null;
    state.zoom = 1.0;
    state.baseView = null;
    state.view = null;
    state.pan = null;
    state.highlightSize = null;
    boDuongCnc();
    renderMarkerTabs();
    renderMarkerMeta();
    renderSVG();
    renderLegend();
    renderKeHoach();
    updateToolbarButtons();
    loadCncPath();
  }

  // --- Kế hoạch cắt & 8 chỉ tiêu của đề (mục 3.2), tính từ các sơ đồ đang hiện nên theo kịp chỉnh tay ---
  function dienTichDaGiac(dinh) {
    let s = 0;
    dinh.forEach(([x, y], i) => {
      const [x2, y2] = dinh[(i + 1) % dinh.length];
      s += x * y2 - x2 * y;
    });
    return Math.abs(s) / 2;
  }

  // Lớp chia đều cho các bàn, giống file kết quả
  function lopTungBan(lop, ban) {
    return Array.from({ length: ban }, (_, i) => Math.floor(lop / ban) + (i < lop % ban ? 1 : 0));
  }

  function tinhChiTieu(dsSoDo) {
    const vaiCo = {}, spCo = {};
    let vai = 0, vaiChiTiet = 0, sp = 0, ban = 0;
    for (const sd of dsSoDo) {
      const dt = {};
      for (const ct of sd.chi_tiet) dt[ct.size] = (dt[ct.size] || 0) + dienTichDaGiac(ct.hinh_goc);
      const tong = Object.values(dt).reduce((a, v) => a + v, 0);
      vai += sd.dai_mm * sd.lop;
      vaiChiTiet += (tong / sd.kho_vai) * sd.lop;
      ban += sd.ban;
      for (const [co, n] of Object.entries(sd.ty_le)) {
        if (!n) continue;
        // Vải của một sơ đồ chia cho các cỡ theo diện tích chi tiết
        vaiCo[co] = (vaiCo[co] || 0) + (sd.dai_mm * sd.lop * dt[co]) / tong;
        spCo[co] = (spCo[co] || 0) + n * sd.lop;
        sp += n * sd.lop;
      }
    }
    return {
      so_so_do: dsSoDo.length, so_ban: ban, tong_vai_m: vai / 1000, vai_thua_m: (vai - vaiChiTiet) / 1000,
      hieu_suat_pct: (100 * vaiChiTiet) / vai, dinh_muc_m: vai / 1000 / sp,
      dinh_muc_co_m: Object.fromEntries(Object.keys(spCo).map((co) => [co, vaiCo[co] / 1000 / spCo[co]])),
    };
  }

  function renderKeHoach() {
    const ds = state.soDoList;
    $("ke-hoach-card").classList.toggle("hidden", !ds.length);
    if (!ds.length) {
      $("chi-tieu-than").replaceChildren();
      $("phuong-an-card").classList.add("hidden");
      return;
    }
    $("ke-hoach-dau").innerHTML = `<th>Sơ đồ</th>` + state.sizes.map((s) => `<th class="num">${escapeHtml(s)}</th>`).join("") +
      `<th class="num">Tổng bộ</th><th class="num">Số bàn</th><th>Lớp từng bàn</th><th class="num">Dài (m)</th>` +
      `<th class="num">Hiệu suất</th><th class="num">Vải (m)</th>`;
    $("ke-hoach-than").innerHTML = ds.map((sd, i) => {
      const bo = state.sizes.map((s) => sd.ty_le[s] || 0);
      const dang = i === state.activeIndex;
      return `<tr data-idx="${i}"${dang ? ' class="active"' : ""}>` +
        `<td><button type="button" class="nut-dong" data-chu-thich="Xem vị trí các mảnh trên sơ đồ này."${dang ? ' aria-current="true"' : ""}>Sơ đồ ${i + 1}</button>` +
        `${sd.hop_le ? "" : ' <span class="badge badge-danger">Lỗi</span>'}</td>` +
        bo.map((n) => `<td class="num${n ? "" : " muted"}">${n}</td>`).join("") +
        `<td class="num">${bo.reduce((a, n) => a + n, 0)}</td><td class="num">${sd.ban}</td>` +
        `<td class="mono">${lopTungBan(sd.lop, sd.ban).join(" + ")}</td>` +
        `<td class="num">${fmtNum(sd.dai_mm / 1000, 3)}</td><td class="num">${fmtNum(sd.hieu_suat_pct, 2)}%</td>` +
        `<td class="num">${fmtNum((sd.dai_mm * sd.lop) / 1000, 2)}</td></tr>`;
    }).join("");

    renderPhuongAn();
    if (!state.kqDe) return;

    const c = tinhChiTieu(ds);
    const hsMin = Math.min(...ds.map((sd) => sd.hieu_suat_pct));
    const hsMax = Math.max(...ds.map((sd) => sd.hieu_suat_pct));
    const hsDai = ds.length > 1 ? ` · SĐ ${fmtNum(hsMin, 1)}–${fmtNum(hsMax, 1)}%` : "";
    const tyLeThua = c.tong_vai_m > 0 ? (100 * c.vai_thua_m) / c.tong_vai_m : 0;
    const chipSd = ds.map((sd, i) =>
      `<button type="button" class="ct-chip${i === state.activeIndex ? " is-active" : ""}" data-sodo-idx="${i}" ` +
      `aria-pressed="${i === state.activeIndex}" data-chu-thich="Nhảy sang xem sơ đồ ${i + 1} (${fmtNum(sd.dai_mm / 1000, 3)} m, hiệu suất ${fmtNum(sd.hieu_suat_pct, 2)}%).">` +
      `<span class="ct-chip-k">SĐ ${i + 1}</span><strong>${fmtNum(sd.dai_mm / 1000, 3)} m</strong>` +
      `<span class="ct-chip-pct">${fmtNum(sd.hieu_suat_pct, 1)}%</span></button>`
    ).join("");
    const chipCo = state.sizes.filter((co) => co in c.dinh_muc_co_m).map((co) =>
      `<span class="ct-chip"><i class="ct-dot" style="background:${sizeColor(co)}" aria-hidden="true"></i>` +
      `<span class="ct-chip-k">${escapeHtml(co)}</span><strong>${fmtNum(c.dinh_muc_co_m[co], 4)}</strong></span>`
    ).join("");
    const muc = [
      `<li data-ct="1" data-chu-thich="Số cách xếp mảnh khác nhau cần dùng."><div class="ct-head"><span class="ct-num">1</span><h3>Số sơ đồ</h3></div>` +
        `<div class="ct-val"><strong>${c.so_so_do}</strong><span class="ct-unit">sơ đồ</span></div></li>`,
      `<li data-ct="2" data-chu-thich="Số lần trải vải để cắt đủ đơn."><div class="ct-head"><span class="ct-num">2</span><h3>Số bàn trải</h3></div>` +
        `<div class="ct-val"><strong>${c.so_ban}</strong><span class="ct-unit">bàn</span></div></li>`,
      `<li data-ct="3" class="ct-detail" data-chu-thich="Số mét vải cho một lớp và hiệu suất của từng sơ đồ. Bấm vào chip để chuyển nhanh sang sơ đồ đó.">` +
        `<div class="ct-head"><span class="ct-num">3</span><h3>Chiều dài từng sơ đồ</h3><span class="ct-meta">m/lớp · hiệu suất</span></div>` +
        `<div class="ct-chips">${chipSd}</div></li>`,
      `<li data-ct="4" class="ct-hero" data-chu-thich="Tỷ lệ diện tích vải nằm trong các mảnh cần cắt (cả đơn)."><div class="ct-head"><span class="ct-num">4</span><h3>Hiệu suất giác</h3></div>` +
        `<div class="ct-val"><strong>${fmtNum(c.hieu_suat_pct, 2)}%</strong></div>` +
        `<div class="ct-sub">Cả đơn${hsDai}</div></li>`,
      `<li data-ct="5" class="ct-hero" data-chu-thich="Tổng số mét vải cho tất cả các lớp của cả đơn."><div class="ct-head"><span class="ct-num">5</span><h3>Tổng lượng vải</h3></div>` +
        `<div class="ct-val"><strong>${fmtNum(c.tong_vai_m, 2)}</strong><span class="ct-unit">m</span></div>` +
        `<div class="ct-sub">Tất cả lớp cắt</div></li>`,
      `<li data-ct="6" class="ct-detail" data-chu-thich="Số mét vải trung bình cho một sản phẩm, tính chung và theo từng cỡ (m/sp).">` +
        `<div class="ct-head"><span class="ct-num">6</span><h3>Định mức</h3><span class="ct-avg">Bình quân <strong>${fmtNum(c.dinh_muc_m, 4)}</strong> m/sp</span></div>` +
        `<div class="ct-chips">${chipCo}</div></li>`,
      `<li data-ct="7" data-chu-thich="Phần vải ngoài các mảnh cần cắt, quy ra mét."><div class="ct-head"><span class="ct-num">7</span><h3>Lượng vải thừa</h3></div>` +
        `<div class="ct-val"><strong>${fmtNum(c.vai_thua_m, 2)}</strong><span class="ct-unit">m</span></div>` +
        `<div class="ct-sub">${fmtNum(tyLeThua, 2)}% tổng vải</div></li>`,
      `<li data-ct="8" data-chu-thich="Thời gian từ lúc bấm chạy đến khi có kết quả."><div class="ct-head"><span class="ct-num">8</span><h3>Thời gian xử lý</h3></div>` +
        `<div class="ct-val"><strong>${fmtNum(state.giayTinh / 60, 2)}</strong><span class="ct-unit">phút</span></div>` +
        `<div class="ct-sub">${fmtNum(state.giayTinh, 0)} giây</div></li>`,
    ];
    $("chi-tieu-than").innerHTML = muc.join("");
    for (const o of document.querySelectorAll("#size-summary-body [data-dinh-muc]")) {
      const v = c.dinh_muc_co_m[o.dataset.dinhMuc];
      o.textContent = v === undefined ? "—" : `${fmtNum(v, 3)} m`;
    }
  }

  // Tải file kết quả JSON của đề; máy chủ kiểm lại cả kế hoạch, còn lỗi thì từ chối
  async function xuatKetQuaDe() {
    const btn = $("btn-xuat-de");
    btn.disabled = true;
    try {
      await choKiemXong();
      const res = await fetch("/api/export-de", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          session_id: state.sessionId,
          vi_tri: state.soDoList.map((sd) => sd.chi_tiet.map(({ ma, goc, tx, ty }) => ({ ma, goc, tx, ty }))),
        }),
      });
      if (!res.ok) throw new Error((await res.json()).loi || `Lỗi xuất file (${res.status})`);
      const ten = decodeURIComponent((res.headers.get("Content-Disposition") || "").split("filename*=UTF-8''")[1] || "ket_qua.json");
      const url = URL.createObjectURL(await res.blob());
      taiTuUrl(url, ten);
      setTimeout(() => URL.revokeObjectURL(url), 60000);
      baoTrangThai("ok", `Đã tải ${ten}. Kết quả đã được kiểm lại và hợp lệ.`);
    } catch (err) {
      baoTrangThai("danger", err.message || String(err));
    } finally {
      btn.disabled = false;
    }
  }

  function renderMarkerTabs() {
    const box = $("marker-tabs");
    box.innerHTML = "";
    if (!state.soDoList.length) {
      box.innerHTML = `<span class="muted">Chạy chia đơn để hiển thị các sơ đồ cắt.</span>`;
      return;
    }
    state.soDoList.forEach((sd, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "marker-tab" + (idx === state.activeIndex ? " active" : "");
      btn.setAttribute("aria-pressed", String(idx === state.activeIndex));
      const ratioStr = Object.entries(sd.ty_le)
        .filter(([, n]) => n > 0)
        .map(([s, n]) => `${n}${s}`)
        .join(" ");
      if (ratioStr.length > 18) btn.classList.add("nhieu-co");
      const canhBao = sd.hop_le ? "" : " (lỗi)";
      const hs = `<span class="tab-sub">${fmtNum(sd.hieu_suat_pct, 1)}%</span>`;
      btn.dataset.chuThich = "Chọn sơ đồ để xem và sửa. Số trước mỗi cỡ là số bộ trên một lớp vải.";
      btn.innerHTML = state.kqDe
        ? `<span>SĐ ${idx + 1}${canhBao}${hs}</span> <span class="ty-le-so-do">${escapeHtml(ratioStr)}</span>`
        : `SĐ ${idx + 1}: ${escapeHtml(ratioStr)}${canhBao}${hs}`;
      btn.addEventListener("click", () => {
        const dangTapTrung = btn === document.activeElement;
        chonSoDo(idx);
        if (dangTapTrung) box.children[idx].focus({ preventScroll: true });
      });
      box.appendChild(btn);
    });
  }

  function renderMarkerMeta() {
    renderKeHoach();
    const sd = activeSoDo();
    const meta = $("marker-meta");
    if (!sd) {
      meta.classList.add("hidden");
      showRecheckErrors([]);
      return;
    }
    // Đề dùng hàng thu phóng để tải từng sơ đồ. DXF giữ hàng tải cạnh số liệu.
    const bang = $("khung-ket-qua");
    const noiTai = bang.querySelector(state.kqDe ? ".toolbar" : ".hang-so-do");
    const tai = bang.querySelector(".export-group");
    if (tai.parentElement !== noiTai) noiTai.appendChild(tai);
    meta.classList.remove("hidden");
    $("meta-dai").textContent = `${fmtNum(sd.dai_mm, 1)} mm`;
    $("meta-hs").textContent = `${fmtNum(sd.hieu_suat_pct, 2)}%`;
    $("meta-kho").textContent = `${fmtNum(sd.kho_vai, 0)} mm`;
    const yeuCau = sd.bien_khe <= 0.001 ? "cho phép chạm nhau"
      : `yêu cầu ≥ ${sd.bien_khe.toLocaleString("vi-VN", { maximumFractionDigits: 4 })} mm`;
    $("meta-gap").textContent =
      sd.min_gap_mm !== null && sd.min_gap_mm !== undefined ? `${fmtNum(sd.min_gap_mm, 4)} mm (${yeuCau})` : `— (${yeuCau})`;

    const badge = $("meta-badge");
    if (sd.hop_le) {
      badge.className = "badge badge-ok";
      badge.textContent = "HỢP LỆ";
    } else {
      badge.className = "badge badge-danger";
      badge.textContent = `KHÔNG HỢP LỆ (${(sd.loi || []).length} lỗi)`;
    }
    renderYBand(sd);
    showRecheckErrors(sd.loi || []);
  }

  function showRecheckErrors(errors) {
    const box = $("recheck-errors");
    if (!errors || !errors.length) {
      box.classList.add("hidden");
      box.innerHTML = "";
      return;
    }
    box.classList.remove("hidden");
    box.innerHTML =
      `<strong>Phát hiện ${errors.length} vi phạm kiểm định hình học:</strong><ul>` +
      errors.slice(0, 12).map((e) => `<li>${escapeHtml(e)}</li>`).join("") +
      `</ul>`;
  }

  function apDungLocCo() {
    const svg = $("marker-svg");
    const loc = state.highlightSize;
    if (svg) {
      for (const g of svg.querySelectorAll(".piece-group")) {
        g.classList.toggle("dimmed", Boolean(loc) && g.dataset.size !== loc);
      }
    }
    const box = $("size-legend");
    if (box) {
      for (const el of box.querySelectorAll(".legend-item")) {
        const s = el.dataset.size;
        const dang = Boolean(loc) && s === loc;
        el.classList.toggle("active", dang);
        el.classList.toggle("muted-item", Boolean(loc) && s !== loc);
        el.setAttribute("aria-pressed", String(dang));
      }
    }
  }

  function renderLegend() {
    const box = $("size-legend");
    box.innerHTML = "";
    for (const s of state.sizes) {
      const el = document.createElement("span");
      const dang = state.highlightSize === s;
      el.className = "legend-item" + (dang ? " active" : state.highlightSize ? " muted-item" : "");
      el.setAttribute("role", "button");
      el.setAttribute("tabindex", "0");
      el.setAttribute("aria-pressed", String(dang));
      el.dataset.size = s;
      el.title = `Nhấp để tô sáng riêng ${state.kqDe ? "cỡ" : "size"} ${s} trên sơ đồ`;
      el.innerHTML = `<span class="legend-swatch" style="background:${sizeColor(s)}"></span><span>${state.kqDe ? "Cỡ" : "Size"} ${escapeHtml(s)}</span>`;
      const bat = () => {
        state.highlightSize = state.highlightSize === s ? null : s;
        apDungLocCo();
      };
      el.addEventListener("click", bat);
      el.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          bat();
        }
      });
      box.appendChild(el);
    }
  }

  function renderErpPanel() {
    const erp = state.erp;
    if (!erp) return;
    const tbody = $("size-summary-body");
    tbody.innerHTML = "";
    for (const [s, info] of Object.entries(erp.chi_tiet_size || {})) {
      const tr = document.createElement("tr");
      const diffTxt = info.du > 0 ? `+${info.du}` : String(info.du);
      tr.innerHTML = `
        <td><span class="legend-swatch" style="display:inline-block;vertical-align:middle;margin-right:6px;background:${sizeColor(s)}"></span><strong>${escapeHtml(s)}</strong></td>
        <td class="num">${info.dat}</td>
        <td class="num">${info.cat}</td>
        <td class="num">${diffTxt}</td>
        <td class="num chi-de" data-dinh-muc="${escapeHtml(s)}">—</td>
      `;
      tbody.appendChild(tr);
    }
    $("erp-json-view").textContent = JSON.stringify(erp, null, 2);
    renderKeHoach(); // điền cột định mức từng cỡ vừa vẽ
  }

  // --- Camera thu phóng & kéo nền CAD ---
  const ZOOM_MIN = 0.5;
  const ZOOM_MAX = 12.0;

  function tinhKhungVua(maxX, kho, vpW, vpH) {
    const rong = Math.max(vpW || 800, 120);
    const cao = Math.max(vpH || 400, 120);
    const mX = Math.max(maxX || 1000, 200);
    const k = Math.max(kho || 1000, 100);
    const leNgang = 80;
    const doc = (rong - leNgang) * 500 < mX * 36;
    const tren = 18;
    const duoi = doc ? 48 : 18;
    const tyLe = Math.max(0.001, Math.min((rong - leNgang) / mX, (cao - tren - duoi) / k));
    const padX = leNgang / tyLe;
    const fitW = mX + padX;
    const fitH = k + (tren + duoi) / tyLe;
    // Mở rộng đúng tỷ lệ viewport quanh tâm để preserveAspectRatio khớp 1:1
    const vpRatio = rong / cao;
    let w = fitW;
    let h = fitH;
    if (w / h < vpRatio) w = h * vpRatio;
    else h = w / vpRatio;
    const cx = -padX / 2 + fitW / 2;
    const cy = -tren / tyLe + fitH / 2;
    return { x: cx - w / 2, y: cy - h / 2, w, h, doc, tyLe, maxX: mX, kho: k, vpW: rong, vpH: cao };
  }

  function kepKhungNhin(view, baseView, maxX, kho) {
    const mX = Math.max(maxX || baseView.maxX || 1000, 200);
    const k = Math.max(kho || baseView.kho || 1000, 100);
    const minW = baseView.w / ZOOM_MAX;
    const maxW = baseView.w / ZOOM_MIN;
    const w = Math.min(maxW, Math.max(minW, view.w));
    const h = w * (baseView.h / baseView.w);
    const zoom = baseView.w / w;
    if (zoom <= 1.001) {
      const bcx = baseView.x + baseView.w / 2;
      const bcy = baseView.y + baseView.h / 2;
      return { x: bcx - w / 2, y: bcy - h / 2, w, h };
    }
    let cx = view.x + w / 2;
    let cy = view.y + h / 2;
    cx = Math.min(mX * 1.15, Math.max(-mX * 0.15, cx));
    cy = Math.min(k * 1.25, Math.max(-k * 0.25, cy));
    return { x: cx - w / 2, y: cy - h / 2, w, h };
  }

  function thuPhongTaiDiem(view, baseView, newZoom, anchorX, anchorY, maxX, kho) {
    const z = Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, newZoom));
    const newW = baseView.w / z;
    const newH = baseView.h / z;
    const newX = anchorX - (anchorX - view.x) * (newW / view.w);
    const newY = anchorY - (anchorY - view.y) * (newH / view.h);
    return {
      zoom: z,
      view: kepKhungNhin({ x: newX, y: newY, w: newW, h: newH }, baseView, maxX, kho),
    };
  }

  function khungSoiManh(vertices, kho, baseView, maxX) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const [x, y] of vertices) {
      if (x < x0) x0 = x;
      if (x > x1) x1 = x;
      const sy = kho - y;
      if (sy < y0) y0 = sy;
      if (sy > y1) y1 = sy;
    }
    const pw = Math.max(x1 - x0, 10);
    const ph = Math.max(y1 - y0, 10);
    const padW = pw * 1.5;
    const padH = ph * 1.5;
    const targetZ = Math.min(ZOOM_MAX, Math.max(1.5, Math.min(baseView.w / padW, baseView.h / padH)));
    const w = baseView.w / targetZ;
    const h = baseView.h / targetZ;
    const cx = (x0 + x1) / 2;
    const cy = (y0 + y1) / 2;
    return {
      zoom: targetZ,
      view: kepKhungNhin({ x: cx - w / 2, y: cy - h / 2, w, h }, baseView, maxX, kho),
    };
  }

  function coChuManh(vertices, nhan) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const [x, y] of vertices) {
      if (x < x0) x0 = x;
      if (x > x1) x1 = x;
      if (y < y0) y0 = y;
      if (y > y1) y1 = y;
    }
    const w = Math.max(0, x1 - x0);
    const h = Math.max(0, y1 - y0);
    const len = Math.max(String(nhan || "").length, 1);
    const fs = Math.max(8, Math.min(44, h * 0.42, (w * 0.72) / (len * 0.62)));
    return { w, h, fs, an: Math.min(w, h) < 22 };
  }

  function capNhatKhungNhin() {
    const svg = $("marker-svg");
    const b = state.baseView;
    const v = state.view;
    if (!svg || !b || !v) return;
    svg.setAttribute("viewBox", `${v.x.toFixed(2)} ${v.y.toFixed(2)} ${v.w.toFixed(2)} ${v.h.toFixed(2)}`);
    const pxPerMm = Math.max(1e-4, Math.min(b.vpW / v.w, b.vpH / v.h));
    svg.style.setProperty("--chu-thuoc", `${(13 / pxPerMm).toFixed(3)}px`);
    svg.classList.toggle("zoom-detail", state.zoom >= 2.0 || pxPerMm >= 0.45);
    const lbl = $("zoom-label");
    if (lbl) lbl.textContent = `${Math.round(state.zoom * 100)}%`;
    const btnOut = $("btn-zoom-out");
    const btnIn = $("btn-zoom-in");
    if (btnOut) btnOut.disabled = state.zoom <= ZOOM_MIN + 1e-3;
    if (btnIn) btnIn.disabled = state.zoom >= ZOOM_MAX - 1e-3;
    renderRotateHandle();
  }

  function lenLichKhungNhin() {
    if (state.camRaf) return;
    state.camRaf = requestAnimationFrame(() => {
      state.camRaf = 0;
      capNhatKhungNhin();
    });
  }

  function datLaiKhungNhin() {
    if (!state.baseView) return;
    state.zoom = 1.0;
    state.view = { x: state.baseView.x, y: state.baseView.y, w: state.baseView.w, h: state.baseView.h };
    capNhatKhungNhin();
  }

  function batTatToanManHinh(ep) {
    const card = document.querySelector(".workspace-card");
    const nut = $("btn-fullscreen");
    if (!card || !nut) return;
    state.fullscreen = typeof ep === "boolean" ? ep : !state.fullscreen;
    card.classList.toggle("is-fullscreen", state.fullscreen);
    nut.setAttribute("aria-pressed", String(state.fullscreen));
    nut.textContent = state.fullscreen ? "Thu gọn" : "Toàn màn hình";
    requestAnimationFrame(() => {
      const khung = $("svg-viewport");
      if (state.baseView && khung && activeSoDo()) {
        const bMoi = tinhKhungVua(state.baseView.maxX, state.baseView.kho, khung.clientWidth, khung.clientHeight);
        state.baseView = bMoi;
        if (state.zoom <= 1.001) {
          state.view = { x: bMoi.x, y: bMoi.y, w: bMoi.w, h: bMoi.h };
        } else if (state.view) {
          const cx = state.view.x + state.view.w / 2;
          const cy = state.view.y + state.view.h / 2;
          const w = bMoi.w / state.zoom;
          const h = bMoi.h / state.zoom;
          state.view = kepKhungNhin({ x: cx - w / 2, y: cy - h / 2, w, h }, bMoi, bMoi.maxX, bMoi.kho);
        }
        const svg = $("marker-svg");
        if (svg) svg.classList.toggle("thuoc-doc", bMoi.doc);
        capNhatKhungNhin();
      }
    });
  }

  // --- Vẽ & Tương tác kéo thả SVG ---
  function renderSVG() {
    const sd = activeSoDo();
    const svg = $("marker-svg");
    const empty = $("svg-empty");
    if (!sd) {
      svg.classList.add("hidden");
      empty.classList.remove("hidden");
      return;
    }
    empty.classList.add("hidden");
    svg.classList.remove("hidden");

    const kho = sd.kho_vai;
    const dai = Math.max(sd.dai_mm || 1000, 200);
    // Mở rộng chiều ngang viewBox thêm khoảng trống bên phải để người dùng dễ kéo giãn mảnh
    let maxPieceX = dai;
    for (const ct of sd.chi_tiet) {
      for (const [x] of ct.vertices) {
        if (x > maxPieceX) maxPieceX = x;
      }
    }
    // Thước dừng ở vạch 500 mm cuối trong khổ, không tính phần trống để kéo mảnh.
    const khung = $("svg-viewport");
    const bMoi = tinhKhungVua(maxPieceX, kho, khung.clientWidth, khung.clientHeight);
    state.baseView = bMoi;
    if (!state.view || state.zoom <= 1.001) {
      state.view = { x: bMoi.x, y: bMoi.y, w: bMoi.w, h: bMoi.h };
    } else {
      state.view = kepKhungNhin(state.view, bMoi, maxPieceX, kho);
    }
    svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
    svg.classList.toggle("thuoc-doc", bMoi.doc);

    svg.innerHTML = "";

    // 0. Mẫu gạch chéo đỏ cho vùng lỗi vải (SVG pattern)
    const defs = createSvgEl("defs", {});
    const hatch = createSvgEl("pattern", {
      id: "defect-hatch",
      width: 24,
      height: 24,
      patternUnits: "userSpaceOnUse",
      patternTransform: "rotate(45)",
    });
    hatch.appendChild(createSvgEl("rect", { width: 24, height: 24, fill: "rgba(220, 38, 38, 0.16)" }));
    hatch.appendChild(createSvgEl("line", { x1: 0, y1: 0, x2: 0, y2: 24, stroke: "#dc2626", "stroke-width": 4 }));
    defs.appendChild(hatch);
    for (const mode of ["truoc", "sau"]) {
      const muiTen = createSvgEl("marker", {
        id: `cnc-mui-ten-${mode}`, class: `cnc-${mode}`, viewBox: "0 0 10 10", refX: 10, refY: 5,
        markerWidth: 40, markerHeight: 40, markerUnits: "userSpaceOnUse", orient: "auto",
      });
      muiTen.appendChild(createSvgEl("path", { d: "M0 0 L10 5 L0 10 z", class: "cnc-mui-ten" }));
      defs.appendChild(muiTen);
    }
    svg.appendChild(defs);

    // 6 tầng <g> cố định z-order để mảnh đang chọn không bao giờ đè đường CNC / điểm nối vải
    const fabricLayer = createSvgEl("g", { class: "layer-fabric" });
    const gridGroup = createSvgEl("g", { class: "layer-grid", "pointer-events": "none" });
    const stripeLayer = createSvgEl("g", { class: "layer-stripes", "pointer-events": "none" });
    const defectLayer = createSvgEl("g", { class: "layer-defects", "pointer-events": "none" });
    const piecesLayer = createSvgEl("g", { class: "layer-pieces" });
    const overlaysLayer = createSvgEl("g", { class: "layer-overlays", "pointer-events": "none" });
    const handlesLayer = createSvgEl("g", { class: "layer-handles" });
    svg.appendChild(fabricLayer);
    svg.appendChild(gridGroup);
    svg.appendChild(stripeLayer);
    svg.appendChild(defectLayer);
    svg.appendChild(piecesLayer);
    svg.appendChild(overlaysLayer);
    svg.appendChild(handlesLayer);

    // 1. Nền tấm vải [0, dai] x [0, kho]
    const fabricRect = createSvgEl("rect", {
      x: 0,
      y: 0,
      width: Math.max(dai, 1),
      height: kho,
      fill: "#ffffff",
      stroke: "#334155",
      "stroke-width": 1.8,
      "vector-effect": "non-scaling-stroke",
    });
    fabricLayer.appendChild(fabricRect);

    // 2. Lưới thước mỗi 500 mm
    const step = 500;
    for (let x = 0; x <= maxPieceX; x += step) {
      gridGroup.appendChild(createSvgEl("line", {
        x1: x, y1: 0, x2: x, y2: kho,
        stroke: "#cbd5e1", "stroke-width": 1, "stroke-dasharray": "6 6",
        "vector-effect": "non-scaling-stroke",
      }));
      const lbl = createSvgEl("text", {
        x: x, y: kho + 48, fill: "#475569", "font-size": 36,
        "text-anchor": "middle", "font-family": "monospace", "data-axis": "x",
      });
      lbl.textContent = `${fmtNum(x / 1000, 1)} m`;
      gridGroup.appendChild(lbl);
    }
    for (let y = 0; y <= kho; y += step) {
      const sy = kho - y;
      gridGroup.appendChild(createSvgEl("line", {
        x1: 0, y1: sy, x2: Math.max(dai, maxPieceX), y2: sy,
        stroke: "#cbd5e1", "stroke-width": 1, "stroke-dasharray": "6 6",
        "vector-effect": "non-scaling-stroke",
      }));
      const lbl = createSvgEl("text", {
        x: -16, y: sy, fill: "#475569", "font-size": 34,
        "text-anchor": "end", "dominant-baseline": "central", "font-family": "monospace",
        "data-axis": "y",
      });
      lbl.textContent = `${y}`;
      gridGroup.appendChild(lbl);
    }

    // 2b. Lưới sọc/caro theo chu_ky_soc_x / chu_ky_soc_y
    const socX = Number(sd.chu_ky_soc_x) || 0;
    const socY = Number(sd.chu_ky_soc_y) || 0;
    if (socX > 0 || socY > 0) {
      const stripeGroup = createSvgEl("g", { class: "stripe-grid", opacity: "0.42", "pointer-events": "none" });
      const spanX = Math.max(dai, maxPieceX);
      if (socX > 0) {
        const buocX = Math.max(socX, spanX / 250);
        for (let x = buocX; x < spanX; x += buocX) {
          stripeGroup.appendChild(createSvgEl("line", {
            x1: x, y1: 0, x2: x, y2: kho,
            stroke: "#0284c7", "stroke-width": 1, "stroke-dasharray": "5 5",
            "vector-effect": "non-scaling-stroke",
          }));
        }
      }
      if (socY > 0) {
        const buocY = Math.max(socY, kho / 150);
        for (let y = buocY; y < kho; y += buocY) {
          const sy = kho - y;
          stripeGroup.appendChild(createSvgEl("line", {
            x1: 0, y1: sy, x2: spanX, y2: sy,
            stroke: "#7c3aed", "stroke-width": 1, "stroke-dasharray": "5 5",
            "vector-effect": "non-scaling-stroke",
          }));
        }
      }
      stripeLayer.appendChild(stripeGroup);
    }

    // 2c. Vùng lỗi vải (hình chữ nhật đỏ gạch chéo)
    const vungLoiList = Array.isArray(sd.vung_loi_vai) ? sd.vung_loi_vai : [];
    if (vungLoiList.length) {
      const defectGroup = createSvgEl("g", { class: "defect-zones", "pointer-events": "none" });
      vungLoiList.forEach(([x0, y0, x1, y1], idx) => {
        const w = Math.max(0, x1 - x0);
        const h = Math.max(0, y1 - y0);
        defectGroup.appendChild(createSvgEl("rect", {
          x: x0,
          y: kho - y1,
          width: w,
          height: h,
          fill: "url(#defect-hatch)",
          stroke: "#dc2626",
          "stroke-width": 1.6,
          "stroke-dasharray": "8 5",
          "vector-effect": "non-scaling-stroke",
        }));
        const lbl = createSvgEl("text", {
          x: x0 + w / 2,
          y: kho - (y0 + h / 2),
          fill: "#b91c1c",
          "font-size": "var(--chu-thuoc)",
          "font-weight": "700",
          "text-anchor": "middle",
          "dominant-baseline": "central",
          "font-family": "monospace",
        });
        lbl.textContent = `LỖI #${idx + 1}`;
        defectGroup.appendChild(lbl);
      });
      defectLayer.appendChild(defectGroup);
    }

    // 3. Đường ranh dài sơ đồ hiện tại
    const cutLine = createSvgEl("line", {
      x1: dai, y1: -30, x2: dai, y2: kho + 20,
      stroke: sd.hop_le ? "#0d9468" : "#d93025",
      "stroke-width": 2.2, "stroke-dasharray": "10 6", "pointer-events": "none",
      "vector-effect": "non-scaling-stroke",
    });
    overlaysLayer.appendChild(cutLine);
    const daiTxt = createSvgEl("text", {
      x: dai, y: -44, class: "cut-length-label", fill: sd.hop_le ? "#0d9468" : "#d93025",
      "font-size": 40, "font-weight": "700", "text-anchor": "end", "font-family": "monospace",
      "pointer-events": "none",
    });
    daiTxt.textContent = `L = ${fmtNum(dai / 1000, 3)} m`;
    overlaysLayer.appendChild(daiTxt);

    // 4. Vẽ từng chi tiết rập
    const badSet = new Set(sd.bad_placements || []);
    sd.chi_tiet.forEach((ct, idx) => {
      const khoa = daKhoa(sd, idx);
      const dimmed = Boolean(state.highlightSize) && ct.size !== state.highlightSize;
      const g = createSvgEl("g", {
        class: "piece-group" +
          (idx === state.selectedPieceIdx ? " selected" : "") +
          (khoa ? " pinned" : "") +
          (badSet.has(idx) ? " invalid" : "") +
          (dimmed ? " dimmed" : ""),
        "data-idx": String(idx),
        "data-size": ct.size,
      });
      const pointsAttr = ct.vertices.map(([x, y]) => `${x.toFixed(2)},${(kho - y).toFixed(2)}`).join(" ");
      const poly = createSvgEl("polygon", {
        class: "piece-poly",
        points: pointsAttr,
        fill: sizeColor(ct.size),
      });
      const nhan = `${khoa ? "🔒 " : ""}${ct.size}`;
      const { w: pw, h: ph, fs, an } = coChuManh(ct.vertices, nhan);
      const [cx, cy] = tamHopBao(ct.vertices);
      const title = createSvgEl("title", {});
      title.textContent = `${khoa ? "🔒 Đã khóa | " : ""}${ct.ma} | góc ${ct.goc}° | tx=${ct.tx.toFixed(1)}, ty=${ct.ty.toFixed(1)}`;
      g.appendChild(title);
      g.appendChild(poly);
      if (!an) {
        const text = createSvgEl("text", {
          class: "piece-label",
          x: cx.toFixed(1),
          y: (kho - cy).toFixed(1),
          "font-size": fs.toFixed(1),
        });
        const dong1 = createSvgEl("tspan", { x: cx.toFixed(1) });
        dong1.textContent = nhan;
        text.appendChild(dong1);
        if (pw >= 55 && ph >= 42 && ct.ten) {
          const tenNgan = ct.ten.length > 14 ? ct.ten.slice(0, 13) + "…" : ct.ten;
          const dong2 = createSvgEl("tspan", { class: "piece-label-sub", x: cx.toFixed(1), dy: "1.15em" });
          dong2.textContent = tenNgan;
          text.appendChild(dong2);
        }
        g.appendChild(text);
      }

      g.addEventListener("pointerdown", (ev) => onPiecePointerDown(ev, idx));
      piecesLayer.appendChild(g);
    });
    renderSplice();
    renderCnc();
    capNhatKhungNhin();
  }

  function createSvgEl(tag, attrs) {
    const el = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
    return el;
  }

  function clientToSvgPoint(svg, clientX, clientY) {
    const pt = svg.createSVGPoint();
    pt.x = clientX;
    pt.y = clientY;
    const ctm = svg.getScreenCTM();
    if (!ctm) return { x: 0, y: 0 };
    const p = pt.matrixTransform(ctm.inverse());
    return { x: p.x, y: p.y };
  }

  function onPiecePointerDown(ev, idx) {
    if (ev.button !== 0 || state.spacePan) return;
    ev.preventDefault();
    ev.stopPropagation(); // mảnh khóa / đang kiểm không được kích hoạt pan nền
    const sd = activeSoDo();
    const svg = $("marker-svg");
    if (!sd || !svg) return;
    if (state.henRecheck) triggerRecheck(); // mảnh vừa dời bằng phím phải được kiểm trước khi kéo mảnh khác

    document.activeElement.blur(); // rời ô đang nhập để mũi tên và Ctrl+Z tác động vào mảnh
    state.selectedPieceIdx = idx;
    const ct = sd.chi_tiet[idx];
    const startSvg = clientToSvgPoint(svg, ev.clientX, ev.clientY);
    const keoDuoc = duocSuaTay(sd, idx); // mảnh khóa vẫn chọn được nhưng không kéo được

    state.drag = !keoDuoc ? null : {
      idx,
      startSvg,
      startClientX: ev.clientX,
      startClientY: ev.clientY,
      origTx: ct.tx,
      origTy: ct.ty,
      moved: false,
      pointerId: ev.pointerId,
    };

    // Nổi mảnh đang chọn lên trên cùng trong .layer-pieces (không che đường CNC / nối vải)
    const piecesLayer = svg.querySelector(".layer-pieces") || svg;
    for (const g of svg.querySelectorAll(".piece-group")) {
      const gi = Number(g.dataset.idx);
      g.classList.toggle("selected", gi === idx);
      g.classList.toggle("dragging", gi === idx && keoDuoc);
    }
    const targetGroup = svg.querySelector(`.piece-group[data-idx="${idx}"]`);
    if (targetGroup) piecesLayer.appendChild(targetGroup);
    if (keoDuoc) svg.setPointerCapture(ev.pointerId);
    updateToolbarButtons();
    renderRotateHandle();
  }

  function onSvgPointerMove(ev) {
    if (!state.drag) return;
    const sd = activeSoDo();
    const svg = $("marker-svg");
    if (!sd || !svg) return;

    if (state.drag.mode === "rotate") {
      const cur = clientToSvgPoint(svg, ev.clientX, ev.clientY);
      const ct = sd.chi_tiet[state.drag.idx];
      const kho = sd.kho_vai;
      const curSvgAngle = Math.atan2(-(cur.y - state.drag.svgCy), cur.x - state.drag.svgCx) * (180 / Math.PI);
      const deltaDeg = curSvgAngle - state.drag.startAngle;
      const rawDeg = state.drag.origGoc + deltaDeg;
      const snapped = snapGocHandle(sd, ct, rawDeg, ev.shiftKey);
      if (Math.abs(snapped - state.drag.curDeg) < 1e-4) return;
      state.drag.curDeg = snapped;
      state.drag.moved = Math.abs((((snapped - state.drag.origGoc + 540) % 360) - 180)) > 1e-4;
      const rotPts = dinhDat(ct.hinh_goc, snapped, 0, 0);
      const [cxRot, cyRot] = tamHopBao(rotPts);
      ct.goc = snapped;
      ct.tx = state.drag.origCx - cxRot;
      ct.ty = state.drag.origCy - cyRot;
      ct.vertices = dinhDat(ct.hinh_goc, ct.goc, ct.tx, ct.ty);
      const g = svg.querySelector(`.piece-group[data-idx="${state.drag.idx}"]`);
      if (g) {
        const poly = g.querySelector(".piece-poly");
        const text = g.querySelector(".piece-label");
        if (poly) poly.setAttribute("points", ct.vertices.map(([x, y]) => `${x.toFixed(2)},${(kho - y).toFixed(2)}`).join(" "));
        if (text) {
          const [cx, cy] = tamHopBao(ct.vertices);
          const cxStr = cx.toFixed(1);
          text.setAttribute("x", cxStr);
          text.setAttribute("y", (kho - cy).toFixed(1));
          for (const sp of text.querySelectorAll("tspan")) sp.setAttribute("x", cxStr);
        }
      }
      renderRotateHandle(`${Number(snapped.toFixed(1))}°`);
      updateToolbarButtons();
      return;
    }

    const cur = clientToSvgPoint(svg, ev.clientX, ev.clientY);
    const dx = cur.x - state.drag.startSvg.x;
    const dy = -(cur.y - state.drag.startSvg.y); // SVG Y hướng xuống -> CAD Y hướng lên
    if (Math.hypot(ev.clientX - state.drag.startClientX, ev.clientY - state.drag.startClientY) > 3) {
      state.drag.moved = true;
    }
    if (!state.drag.moved) return; // rung tay khi nhấp chọn: không dời mảnh

    const ct = sd.chi_tiet[state.drag.idx];
    ct.tx = state.drag.origTx + dx;
    ct.ty = state.drag.origTy + dy;
    const snap = dangSnap(sd, ev);
    if (snap) [ct.tx, ct.ty] = hutLuoiSoc(sd, state.drag.idx, ct.tx, ct.ty);
    // Chặn ở mép vải (bên phải để tự do): tay lệch vài px không làm mảnh ra ngoài khổ. Đang hút sọc thì lùi vào cả chu kỳ
    const [x0, y0, , y1] = hopBao(dinhDat(ct.hinh_goc, ct.goc, ct.tx, ct.ty));
    const lui = (thua, chuKy) => (thua < 1e-6 ? 0 : snap && chuKy > 0 ? Math.ceil(thua / chuKy) * chuKy : thua);
    ct.tx += lui(-x0, sd.chu_ky_soc_x);
    ct.ty += lui(-y0, sd.chu_ky_soc_y) - lui(y1 - sd.kho_vai, sd.chu_ky_soc_y);
    ct.vertices = dinhDat(ct.hinh_goc, ct.goc, ct.tx, ct.ty);

    const kho = sd.kho_vai;
    const g = svg.querySelector(`.piece-group[data-idx="${state.drag.idx}"]`);
    if (g) {
      const poly = g.querySelector(".piece-poly");
      const text = g.querySelector(".piece-label");
      if (poly) {
        poly.setAttribute("points", ct.vertices.map(([x, y]) => `${x.toFixed(2)},${(kho - y).toFixed(2)}`).join(" "));
      }
      if (text) {
        const [cx, cy] = tamHopBao(ct.vertices);
        const cxStr = cx.toFixed(1);
        text.setAttribute("x", cxStr);
        text.setAttribute("y", (kho - cy).toFixed(1));
        for (const sp of text.querySelectorAll("tspan")) sp.setAttribute("x", cxStr);
      }
    }
    updateToolbarButtons();
  }

  function onSvgPointerUp(ev) {
    if (!state.drag) return;
    const svg = $("marker-svg");
    const drag = state.drag;
    try {
      svg.releasePointerCapture(drag.pointerId);
    } catch (_) {
      // ignore
    }
    for (const g of svg.querySelectorAll(".piece-group.dragging")) {
      g.classList.remove("dragging");
    }
    state.drag = null;
    if (drag.mode === "rotate") {
      const sd = activeSoDo();
      if (sd && drag.moved && sd.chi_tiet[drag.idx]) {
        kepBienKhiXoay(sd, sd.chi_tiet[drag.idx]);
        renderSVG();
        updateToolbarButtons();
        triggerRecheck({ xoay: true });
      } else {
        renderRotateHandle();
      }
      return;
    }
    if (drag.moved) {
      triggerRecheck();
    } else {
      renderRotateHandle();
    }
  }

  // --- Xoay mảnh tại chỗ theo quy tắc canh sợi ---
  // --- Logic xoay mảnh & xoay bộ ---
  function chuanHoaGoc(deg) {
    const n = Number(deg);
    if (!Number.isFinite(n)) return 0;
    return ((n % 360) + 360) % 360;
  }

  function khoangCachGoc(a, b) {
    return Math.abs((((chuanHoaGoc(a) - chuanHoaGoc(b) + 180) % 360) + 360) % 360 - 180);
  }

  function gocChoPhepManh(sd, ct) {
    const ds = (ct && Array.isArray(ct.goc_cho_phep) && ct.goc_cho_phep.length)
      ? ct.goc_cho_phep
      : (sd && Array.isArray(sd.goc_cho_phep) && sd.goc_cho_phep.length)
        ? sd.goc_cho_phep
        : [0, 180];
    return [...new Set(ds.map((g) => chuanHoaGoc(g)))].sort((a, b) => a - b);
  }

  function laXoayTuDoManh(sd, ct) {
    if (!sd || !ct) return false;
    if (typeof ct.xoay_tu_do === "boolean") return ct.xoay_tu_do;
    if (sd.che_do_canh_soi !== "tu_do") return false;
    const rieng = sd.goc_chi_tiet;
    return !(rieng && Object.prototype.hasOwnProperty.call(rieng, ct.ten));
  }

  function laCungChieuAo(sd) {
    return Boolean(sd && sd.che_do_canh_soi === "cung_chieu_ao");
  }

  function gocHopLeManh(sd, ct, gocDich) {
    if (!Number.isFinite(Number(gocDich))) return false;
    if (laXoayTuDoManh(sd, ct)) return true;
    const allowed = gocChoPhepManh(sd, ct);
    return allowed.some((g) => khoangCachGoc(gocDich, g) <= 1e-4);
  }

  function chieuCuaGoc(deg) {
    const g = chuanHoaGoc(deg);
    return (g < 90 || g >= 270) ? 0 : 1;
  }

  function gocNghiengKeTiep(sd, ct, huong, tinhChinh = false) {
    if (laXoayTuDoManh(sd, ct)) {
      const buoc = tinhChinh ? 1 : 15;
      return chuanHoaGoc(ct.goc + huong * buoc);
    }
    const allowed = gocChoPhepManh(sd, ct);
    if (allowed.length <= 1) return null;
    // Nếu có cả nhánh 0° và nhánh 180° (nhưng không phải 4 chiều 90/270), chỉ xoay trong cùng chiều hiện tại
    const coVuong = allowed.some((g) => khoangCachGoc(g, 90) < 1e-3 || khoangCachGoc(g, 270) < 1e-3);
    const nhanh0 = allowed.filter((g) => chieuCuaGoc(g) === 0);
    const nhanh1 = allowed.filter((g) => chieuCuaGoc(g) === 1);
    let tap = allowed;
    if (!coVuong && nhanh0.length > 1 && nhanh1.length > 1) {
      const curDir = chieuCuaGoc(ct.goc);
      tap = curDir === 0 ? nhanh0 : nhanh1;
    }
    // Sắp xếp theo góc lệch có dấu quanh 0° (nhánh 0) hoặc 180° (nhánh 1) để +/− đi đúng thứ tự
    const chuan = tap === nhanh0
      ? [...tap].sort((a, b) => (((a + 180) % 360) - 180) - (((b + 180) % 360) - 180))
      : [...tap].sort((a, b) => a - b);
    let bestIdx = 0;
    let bestDiff = Infinity;
    chuan.forEach((g, i) => {
      const d = khoangCachGoc(ct.goc, g);
      if (d < bestDiff) { bestDiff = d; bestIdx = i; }
    });
    const nextIdx = (bestIdx + huong + chuan.length) % chuan.length;
    return chuan[nextIdx];
  }

  function snapGocHandle(sd, ct, rawDeg, shiftKey) {
    const r = chuanHoaGoc(rawDeg);
    if (laXoayTuDoManh(sd, ct)) {
      if (shiftKey) return chuanHoaGoc(Math.round(r / 15) * 15);
      for (const m of [0, 90, 180, 270]) {
        if (khoangCachGoc(r, m) <= 3) return m;
      }
      return chuanHoaGoc(Math.round(r));
    }
    const allowed = gocChoPhepManh(sd, ct);
    let best = allowed[0];
    let bestDiff = Infinity;
    for (const g of allowed) {
      const d = khoangCachGoc(r, g);
      if (d < bestDiff) { bestDiff = d; best = g; }
    }
    return best;
  }

  function timBoDeXoay180(sd, idx) {
    const ct0 = sd && sd.chi_tiet && sd.chi_tiet[idx];
    if (!ct0) return { ok: false, lyDo: "Chưa chọn chi tiết nào." };
    const khoa = sd.khoa || new Set();
    if (khoa.has(idx)) return { ok: false, lyDo: "Chi tiết đang chọn đã bị khóa." };
    const co = ct0.size;
    const chieu = chieuCuaGoc(ct0.goc);
    const demTong = {};
    for (const m of sd.chi_tiet) {
      if (m.size !== co) continue;
      demTong[m.ten] = (demTong[m.ten] || 0) + 1;
    }
    const nBo = Math.max(1, Number((sd.ty_le && sd.ty_le[co]) || 1));
    const qMap = {};
    for (const m of sd.chi_tiet) {
      if (m.size !== co || m.ten in qMap) continue;
      qMap[m.ten] = m.so_luong_moi_bo ? Number(m.so_luong_moi_bo) : Math.max(1, Math.round(demTong[m.ten] / nBo));
    }
    const c0 = tamHopBao(ct0.vertices);
    const idxs = [];
    for (const [ten, can] of Object.entries(qMap)) {
      const ungVien = [];
      sd.chi_tiet.forEach((m, i) => {
        if (m.size !== co || m.ten !== ten) return;
        if (chieuCuaGoc(m.goc) !== chieu) return;
        if (khoa.has(i)) return;
        if (!gocHopLeManh(sd, m, m.goc + 180)) return;
        const ci = tamHopBao(m.vertices);
        ungVien.push({ i, dist: i === idx ? -1 : Math.hypot(ci[0] - c0[0], ci[1] - c0[1]) });
      });
      ungVien.sort((a, b) => a.dist - b.dist || a.i - b.i);
      if (ungVien.length < can) {
        return {
          ok: false,
          lyDo: `Không đủ mảnh "${ten}" cỡ ${co} cùng chiều (chưa khóa, cho phép xoay 180°) để xoay trọn 1 bộ.`,
        };
      }
      for (let k = 0; k < can; k++) idxs.push(ungVien[k].i);
    }
    return { ok: true, idxs, size: co, soManh: idxs.length };
  }

  function kepBienKhiXoay(sd, ct) {
    const pts = dinhDat(ct.hinh_goc, ct.goc, ct.tx, ct.ty);
    const [x0, y0, , y1] = hopBao(pts);
    if (x0 < 0) ct.tx += -x0;
    if (y1 - y0 <= sd.kho_vai) {
      if (y0 < 0) ct.ty += -y0;
      else if (y1 > sd.kho_vai) ct.ty -= (y1 - sd.kho_vai);
    }
    ct.vertices = dinhDat(ct.hinh_goc, ct.goc, ct.tx, ct.ty);
  }
  // --- Hết logic xoay mảnh ---

  function lyDoKhoaGoc(sd, ct) {
    if (!sd || !ct || laXoayTuDoManh(sd, ct)) return "";
    const allowed = gocChoPhepManh(sd, ct);
    if (allowed.length > 1) return "";
    const rieng = sd.goc_chi_tiet;
    if (rieng && Object.prototype.hasOwnProperty.call(rieng, ct.ten)) {
      return `khóa góc riêng ${ct.goc}°`;
    }
    return `chế độ 1 chiều (${ct.goc}°)`;
  }

  function renderRotateHandle(nhanLive) {
    const svg = $("marker-svg");
    if (!svg) return;
    const layer = svg.querySelector(".layer-handles");
    if (!layer) return;
    layer.innerHTML = "";
    const sd = activeSoDo();
    const b = state.baseView;
    const v = state.view;
    if (!sd || !b || !v || state.selectedPieceIdx === null) return;
    const idx = state.selectedPieceIdx;
    const ct = sd.chi_tiet[idx];
    if (!ct || daKhoa(sd, idx) || state.markerBusy || state.dangKiem) return;
    if (laCungChieuAo(sd)) return;
    const tuDo = laXoayTuDoManh(sd, ct);
    const allowed = gocChoPhepManh(sd, ct);
    if (!tuDo && allowed.length <= 1) return;

    const kho = sd.kho_vai;
    const pxPerMm = Math.max(1e-4, Math.min(b.vpW / v.w, b.vpH / v.h));
    const [x0, y0, x1, y1] = hopBao(ct.vertices);
    const cx = (x0 + x1) / 2;
    const svgTop = kho - y1;
    const svgBot = kho - y0;
    const dist = 26 / pxPerMm;
    const putBelow = svgTop < 42 / pxPerMm;
    const hx = cx;
    const hy = putBelow ? svgBot + dist : svgTop - dist;
    const anchorY = putBelow ? svgBot : svgTop;
    const knobR = 6.5 / pxPerMm;

    const grp = createSvgEl("g", { class: "rot-handle-group" });
    grp.appendChild(createSvgEl("line", {
      x1: cx, y1: anchorY, x2: hx, y2: hy, class: "rot-handle-line",
    }));
    if (!tuDo) {
      const rTick = Math.max(dist, Math.min(x1 - x0, y1 - y0) * 0.35 + 14 / pxPerMm);
      const cySvg = kho - (y0 + y1) / 2;
      for (const g of allowed) {
        const rad = (g * Math.PI) / 180;
        const tx = cx + Math.cos(rad) * rTick;
        const ty = cySvg - Math.sin(rad) * rTick;
        grp.appendChild(createSvgEl("circle", { cx: tx, cy: ty, r: 3 / pxPerMm, class: "rot-handle-tick" }));
      }
    }
    const knob = createSvgEl("circle", { cx: hx, cy: hy, r: knobR, class: "rot-handle-knob" });
    const title = createSvgEl("title", {});
    title.textContent = tuDo
      ? "Kéo để xoay tự do 360° (giữ Shift bước 15°)"
      : `Kéo để xoay qua các góc hợp lệ (${allowed.map((g) => g + "°").join(", ")})`;
    knob.appendChild(title);
    knob.addEventListener("pointerdown", (ev) => {
      if (ev.button !== 0 || state.spacePan) return;
      ev.preventDefault();
      ev.stopPropagation();
      const [origCx, origCy] = tamHopBao(ct.vertices);
      const svgCx = origCx;
      const svgCy = kho - origCy;
      const p = clientToSvgPoint(svg, ev.clientX, ev.clientY);
      state.drag = {
        mode: "rotate",
        idx,
        origCx,
        origCy,
        svgCx,
        svgCy,
        startAngle: Math.atan2(-(p.y - svgCy), p.x - svgCx) * (180 / Math.PI),
        origGoc: ct.goc,
        curDeg: ct.goc,
        moved: false,
        pointerId: ev.pointerId,
      };
      try { svg.setPointerCapture(ev.pointerId); } catch (_) { /* ignore */ }
    });
    grp.appendChild(knob);

    if (nhanLive) {
      const hud = createSvgEl("text", {
        x: hx,
        y: putBelow ? hy + 18 / pxPerMm : hy - 14 / pxPerMm,
        class: "rot-angle-hud",
        "font-size": `${(12.5 / pxPerMm).toFixed(2)}px`,
      });
      hud.textContent = nhanLive;
      grp.appendChild(hud);
    }
    layer.appendChild(grp);
  }

  function rotateSelectedTo(newDeg) {
    const sd = activeSoDo();
    if (!sd || state.selectedPieceIdx === null || !duocSuaTay(sd, state.selectedPieceIdx)) return;
    const ct = sd.chi_tiet[state.selectedPieceIdx];
    const gocMoi = chuanHoaGoc(newDeg);
    if (!gocHopLeManh(sd, ct, gocMoi)) {
      const lyDo = lyDoKhoaGoc(sd, ct);
      baoSuaTay("danger", lyDo
        ? `Không xoay được ${ct.ma}: ${lyDo}.`
        : `Góc ${Number(gocMoi.toFixed(1))}° không nằm trong góc cho phép (${gocChoPhepManh(sd, ct).map((g) => g + "°").join(", ")}).`);
      return;
    }
    const [cxOld, cyOld] = tamHopBao(ct.vertices);
    const rotPts = dinhDat(ct.hinh_goc, gocMoi, 0, 0);
    const [cxRot, cyRot] = tamHopBao(rotPts);
    ct.goc = gocMoi;
    ct.tx = cxOld - cxRot;
    ct.ty = cyOld - cyRot;
    kepBienKhiXoay(sd, ct);
    renderSVG();
    updateToolbarButtons();
    triggerRecheck({ xoay: true });
  }

  function xoayCaBo180() {
    return choKiemXong(() => {
      const sd = activeSoDo();
      if (!sd || state.selectedPieceIdx === null || state.markerBusy) return;
      const kq = timBoDeXoay180(sd, state.selectedPieceIdx);
      if (!kq.ok) {
        baoSuaTay("danger", kq.lyDo);
        return;
      }
      for (const i of kq.idxs) {
        const ct = sd.chi_tiet[i];
        const [cxOld, cyOld] = tamHopBao(ct.vertices);
        const gocMoi = chuanHoaGoc(ct.goc + 180);
        const rotPts = dinhDat(ct.hinh_goc, gocMoi, 0, 0);
        const [cxRot, cyRot] = tamHopBao(rotPts);
        ct.goc = gocMoi;
        ct.tx = cxOld - cxRot;
        ct.ty = cyOld - cyRot;
        kepBienKhiXoay(sd, ct);
      }
      renderSVG();
      updateToolbarButtons();
      baoSuaTay("info", `Đã xoay trọn 1 bộ cỡ ${kq.size} (${kq.soManh} mảnh) 180°.`);
      triggerRecheck({ xoay: true });
    });
  }

  function cycleAllowedAngle(direction, tinhChinh = false) {
    return choKiemXong(() => {
      const sd = activeSoDo();
      if (!sd || state.selectedPieceIdx === null) return;
      const ct = sd.chi_tiet[state.selectedPieceIdx];
      const nextDeg = gocNghiengKeTiep(sd, ct, direction, tinhChinh);
      if (nextDeg === null) {
        const lyDo = lyDoKhoaGoc(sd, ct);
        if (lyDo) baoSuaTay("danger", `Không xoay được ${ct.ma}: ${lyDo}.`);
        return;
      }
      rotateSelectedTo(nextDeg);
    });
  }

  function updateToolbarButtons() {
    const sd = activeSoDo();
    const hasMarker = Boolean(sd);
    const hasPiece = hasMarker && state.selectedPieceIdx !== null && Boolean(sd.chi_tiet[state.selectedPieceIdx]);
    const ct = hasPiece ? sd.chi_tiet[state.selectedPieceIdx] : null;
    const allowed = hasPiece ? gocChoPhepManh(sd, ct) : ((sd && sd.goc_cho_phep) || state.gocChoPhep || [0, 180]);
    const tuDo = hasPiece && laXoayTuDoManh(sd, ct);
    const cungChieu = hasMarker && laCungChieuAo(sd);
    const allow180 = hasPiece && gocHopLeManh(sd, ct, ct.goc + 180);
    const allowStep = hasPiece && (tuDo || allowed.length > 1);

    const khoa = hasPiece && daKhoa(sd, state.selectedPieceIdx);
    const suaDuoc = hasPiece && !khoa && !state.markerBusy;
    $("rot-control").classList.toggle("is-active", suaDuoc && (allow180 || allowStep || cungChieu));
    $("btn-rot-180").disabled = !(suaDuoc && allow180);
    $("btn-rot-minus").disabled = !(suaDuoc && allowStep);
    $("btn-rot-plus").disabled = !(suaDuoc && allowStep);
    const btnSet = $("btn-rot-set-180");
    btnSet.classList.toggle("hidden", !cungChieu);
    btnSet.disabled = !(suaDuoc && cungChieu);
    const wrapInput = $("rot-input-wrap");
    const inpDeg = $("input-rot-deg");
    wrapInput.classList.toggle("hidden", !tuDo);
    inpDeg.disabled = !(suaDuoc && tuDo);
    if (tuDo && document.activeElement !== inpDeg) {
      inpDeg.value = String(Number(ct.goc.toFixed(1)));
    }
    $("btn-reset-marker").disabled = !hasMarker || state.markerBusy;
    const soBan = hasMarker ? lichSuCua(sd).length : 0;
    const dangDo = hasMarker && chuaLuu(sd);
    $("btn-undo").disabled = !hasMarker || state.markerBusy || !(sd.buoc > 0 || dangDo);
    $("btn-redo").disabled = !hasMarker || state.markerBusy || dangDo || sd.buoc >= soBan - 1;
    $("lich-su-nhan").textContent = hasMarker ? `Bản ${sd.buoc + 1}/${soBan}` : "Bản —";
    $("snap-soc").disabled = !coLuoiSoc(sd);
    $("cnc-mode").disabled = !hasMarker;
    $("btn-pin-piece").disabled = !hasPiece || state.markerBusy;
    $("btn-pin-piece").textContent = khoa ? "Mở khóa mảnh" : "Khóa mảnh";
    $("btn-pin-renest").disabled = !(hasMarker && sd.khoa && sd.khoa.size) || state.markerBusy;
    $("btn-optimize-marker").disabled = !hasMarker || state.markerBusy;
    $("show-splice").disabled = !goiYNoiVai(sd).length;

    if (hasPiece) {
      const khoaGoc = lyDoKhoaGoc(sd, ct);
      const nhanCheDo = tuDo ? " · xoay tự do" : (khoaGoc ? ` · ${khoaGoc}` : (cungChieu ? " · Mỗi bộ 1 chiều (R: xoay cả bộ)" : ""));
      $("selected-info").textContent =
        `${khoa ? "Đang chọn (đã khóa)" : "Đang chọn"}: ${ct.ma} · góc=${Number(ct.goc.toFixed(1))}°${nhanCheDo} · tx=${ct.tx.toFixed(1)} mm · ty=${ct.ty.toFixed(1)} mm`;
    } else if (hasMarker) {
      const dsGoc = allowed.length > 0 && allowed.length <= 12 ? allowed.map((g) => g + "°").join(", ") : "góc tự do";
      $("selected-info").textContent =
        `Sơ đồ có ${sd.chi_tiet.length} mảnh. Nhấp chọn 1 mảnh để kéo hoặc xoay (${dsGoc}).`;
    } else {
      $("selected-info").textContent =
        "Lăn chuột để thu phóng · Kéo nền trống (hoặc giữ Space/chuột giữa) để di chuyển · Nhấp đúp mảnh để soi cận, nhấp đúp nền về vừa khung · Phím F toàn màn hình.";
    }
  }

  function setFormError(msg) {
    const box = $("form-error");
    if (!msg) {
      box.classList.add("hidden");
      box.textContent = "";
    } else {
      box.classList.remove("hidden");
      box.textContent = msg;
      box.focus({ preventScroll: false });
    }
  }

  // --- Khởi tạo sự kiện ---
  // Hiện số mục đã đổi trên tiêu đề phần thu gọn, để không quên cấu hình đang ẩn
  function capNhatDem() {
    for (const d of document.querySelectorAll("details[data-dem]")) {
      let n = 0;
      for (const o of d.querySelectorAll("input, select, textarea")) {
        const macDinh = o.type === "checkbox" ? o.checked === o.defaultChecked
          : o.tagName === "SELECT" ? o.selectedIndex === Math.max(0, [...o.options].findIndex((x) => x.defaultSelected))
          : o.value === o.defaultValue;
        if (!macDinh) n++;
      }
      const dem = d.querySelector(".dem-doi");
      dem.textContent = n ? `${n} mục đã đổi` : "";
      dem.classList.toggle("co", n > 0);
    }
  }

  // Ghi chú khi di chuột hoặc Tab tới: lấy phần tử gần nhất có data-chu-thich
  function initChuThich() {
    const hop = document.createElement("div");
    hop.id = "chu-thich";
    hop.className = "chu-thich hidden";
    hop.setAttribute("role", "tooltip");
    document.body.append(hop);
    let dang = null, hen = 0, bangPhim = false, oMoTa = null;

    function an() {
      clearTimeout(hen);
      hop.classList.add("hidden");
      if (oMoTa) oMoTa.removeAttribute("aria-describedby");
      oMoTa = null;
    }

    function hien(el, yChuot) {
      if (!el.isConnected) return;
      hop.textContent = el.dataset.chuThich;
      hop.classList.remove("hidden");
      const o = el.getBoundingClientRect();
      const { width: w, height: h } = hop.getBoundingClientRect();
      const le = 8;
      const cot = el.closest(".panel-left");
      let x, y;
      if (cot && cot.getBoundingClientRect().right + le + w <= window.innerWidth) {
        // Cột trái: hiện bên phải cột để không che ô đang nhập
        x = cot.getBoundingClientRect().right + le;
        y = yChuot !== undefined && o.height > 120 ? yChuot - 16 : o.top;
      } else {
        x = o.left;
        y = o.bottom + le + h <= window.innerHeight ? o.bottom + le : o.top - le - h;
      }
      hop.style.left = `${Math.max(le, Math.min(x, window.innerWidth - w - le))}px`;
      hop.style.top = `${Math.max(le, Math.min(y, window.innerHeight - h - le))}px`;
    }

    document.addEventListener("mouseover", (ev) => {
      const el = ev.target.closest("[data-chu-thich]");
      if (el === dang) return;
      dang = el;
      const dangMo = !hop.classList.contains("hidden");
      an();
      // Lần đầu chờ một nhịp cho khỏi nhấp nháy; đang đọc ghi chú khác thì đổi ngay
      if (el) hen = setTimeout(hien, dangMo ? 60 : 350, el, ev.clientY);
    });
    document.documentElement.addEventListener("mouseleave", () => { dang = null; an(); });
    document.addEventListener("scroll", () => { dang = null; an(); }, true);
    document.addEventListener("wheel", () => { dang = null; an(); }, { passive: true, capture: true });
    document.addEventListener("pointerdown", () => { bangPhim = false; an(); });
    document.addEventListener("keydown", (ev) => {
      bangPhim = ev.key === "Tab";
      if (!bangPhim) an(); // gõ phím hoặc Esc thì cất đi
    });
    document.addEventListener("focusin", (ev) => {
      const el = bangPhim && ev.target.closest("[data-chu-thich]");
      if (!el) return;
      an();
      // Trình duyệt có thể cuộn ô vào tầm nhìn ngay sau khi nhận tiêu điểm: chờ cuộn xong rồi mới đặt vị trí
      hen = setTimeout(() => {
        hien(el);
        if (!ev.target.hasAttribute("aria-describedby")) {
          oMoTa = ev.target;
          oMoTa.setAttribute("aria-describedby", hop.id);
        }
      }, 120);
    });
    document.addEventListener("focusout", an);
  }

  // Khung nổi: Esc, nút Đóng hoặc bấm ra ngoài thì đóng; Tab không ra khỏi khung; đóng xong trả tiêu điểm về nút đã mở
  function taoKhungNoi(khung) {
    let nutMo = null;
    const dangDong = () => khung.classList.contains("hidden");
    const dong = () => {
      if (dangDong()) return;
      khung.classList.add("hidden");
      nutMo.focus();
    };
    khung.querySelector(".modal-backdrop").addEventListener("click", dong);
    khung.querySelector(".modal-head button").addEventListener("click", dong);
    window.addEventListener("keydown", (ev) => {
      if (dangDong()) return;
      if (ev.key === "Escape") {
        ev.preventDefault();
        dong();
      } else if (ev.key === "Tab") {
        const ds = khung.querySelectorAll('button:not(:disabled), textarea:not(:disabled), input:not(:disabled), select:not(:disabled), [tabindex]:not([tabindex="-1"])');
        const [dau, cuoi] = [ds[0], ds[ds.length - 1]];
        if (!khung.contains(document.activeElement) || document.activeElement === (ev.shiftKey ? dau : cuoi)) {
          ev.preventDefault();
          (ev.shiftKey ? cuoi : dau).focus();
        }
      }
    });
    return { dong, mo(nut, tieuDiem) { nutMo = nut; khung.classList.remove("hidden"); tieuDiem.focus(); } };
  }

  const coKhungMo = () => Boolean(document.querySelector(".modal:not(.hidden)")); // phím tắt của sơ đồ phải im

  function initEvents() {
    // Ô sai nằm trong phần thu gọn hoặc tab ẩn thì phải mở ra, nếu không trình duyệt chặn nút Chạy mà không báo gì
    $("plan-form").addEventListener("invalid", (ev) => {
      for (let d = ev.target.closest("details"); d; d = d.parentElement.closest("details")) d.open = true;
      const tab = ev.target.closest(".tab-pane");
      if (tab && !tab.classList.contains("active")) $(tab.getAttribute("aria-labelledby")).click();
    }, true);
    for (const loai of ["input", "change"]) {
      $("plan-form").addEventListener(loai, () => {
        capNhatDem();
        clearTimeout(state.henKiem);
        state.henKiem = setTimeout(kiemKetQuaCu, 300);
      });
    }
    $("btn-xuat-de").addEventListener("click", xuatKetQuaDe);
    $("chi-tieu-than").addEventListener("click", (ev) => {
      const nut = ev.target.closest("button.ct-chip[data-sodo-idx]");
      if (nut) chonSoDo(Number(nut.dataset.sodoIdx));
    });
    $("ke-hoach-than").addEventListener("click", (ev) => {
      const dong = ev.target.closest("tr[data-idx]");
      if (!dong) return;
      chonSoDo(Number(dong.dataset.idx));
      const nut = $("ke-hoach-than").querySelector('[aria-current="true"]');
      if (ev.target.closest("button")) nut.focus(); // bảng vừa vẽ lại: trả tiêu điểm về đúng dòng
    });
    // Tabs Bước 9 / Bước 10
    for (const tabBtn of document.querySelectorAll(".tab[data-tab]")) {
      tabBtn.addEventListener("click", () => {
        for (const t of document.querySelectorAll(".tab[data-tab]")) {
          t.classList.remove("active");
          t.setAttribute("aria-selected", "false");
        }
        for (const p of document.querySelectorAll(".tab-pane")) p.classList.remove("active");
        tabBtn.classList.add("active");
        tabBtn.setAttribute("aria-selected", "true");
        $(tabBtn.dataset.tab).classList.add("active");
      });
    }

    // Nút thêm/mẫu size
    $("btn-add-size").addEventListener("click", () => addSizeRow(`SZ${$("size-rows").children.length + 1}`, 50));
    $("btn-preset-4").addEventListener("click", () => setSizeRows({ S: 100, M: 250, L: 200, XL: 50 }));
    $("btn-preset-6").addEventListener("click", () => setSizeRows({ XS: 40, S: 80, M: 140, L: 120, XL: 60, "2XL": 40 }));

    // Upload file DXF
    $("dxf-file").addEventListener("change", (ev) => {
      const file = ev.target.files && ev.target.files[0];
      if (!file) {
        state.dxfText = null;
        state.dxfFileName = null;
        $("dxf-file-status").textContent = "Đang dùng rập preset đã chọn.";
        capNhatNhacDaMaVai();
        return;
      }
      const reader = new FileReader();
      reader.onload = () => {
        state.dxfText = String(reader.result || "");
        state.dxfFileName = file.name;
        $("dxf-file-status").textContent = `Đã nạp file: ${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
        capNhatNhacDaMaVai();
      };
      reader.readAsText(file);
    });

    // Upload file .rul (nhảy size)
    $("rul-file").addEventListener("change", (ev) => {
      const file = ev.target.files && ev.target.files[0];
      if (!file) {
        state.rulText = null;
        state.rulFileName = null;
        $("rul-file-status").textContent = "Không dùng .rul (đọc đủ size từ DXF).";
        return;
      }
      const reader = new FileReader();
      reader.onload = () => {
        state.rulText = String(reader.result || "");
        state.rulFileName = file.name;
        $("rul-file-status").textContent = `Đã nạp .rul: ${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
      };
      reader.readAsText(file);
    });

    // Upload file DXF xưởng (Shadow Mode)
    $("shadow-dxf-file").addEventListener("change", (ev) => {
      const file = ev.target.files && ev.target.files[0];
      if (!file) {
        state.shadowDxfText = null;
        state.shadowDxfName = null;
        $("shadow-dxf-status").textContent = "Chưa chọn file DXF xưởng.";
        return;
      }
      const reader = new FileReader();
      reader.onload = () => {
        state.shadowDxfText = String(reader.result || "");
        state.shadowDxfName = file.name;
        $("shadow-dxf-status").textContent = `Đã nạp DXF xưởng: ${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
      };
      reader.readAsText(file);
    });

    // Nút Báo giá nhanh (<60s), Đa khổ cuộn & Shadow Mode
    $("btn-precosting").addEventListener("click", runPreCosting);
    $("btn-multi-roll").addEventListener("click", runMultiRoll);
    $("btn-multi-roll-sample").addEventListener("click", () => {
      const sampleRolls = [
        { ma_cuon: "DENIM-L1-01", kho_vai: 1750, dai_m: 180, lo_mau: "L1", do_co_x: 0.02, do_co_y: 0.01 },
        { ma_cuon: "DENIM-L1-02", kho_vai: 1750, dai_m: 160, lo_mau: "L1", do_co_x: 0.022, do_co_y: 0.012 },
        { ma_cuon: "DENIM-L2-01", kho_vai: 1800, dai_m: 220, lo_mau: "L2", do_co_x: 0.01, do_co_y: 0.005 },
      ];
      $("cuon-vai-json").value = JSON.stringify(sampleRolls, null, 2);
    });
    $("btn-multi-fabric").addEventListener("click", runMultiFabric);
    $("btn-multi-fabric-sample").addEventListener("click", () => {
      $("cau-hinh-theo-vai").value = JSON.stringify(MAU_LOT_KEO, null, 2);
    });
    $("btn-demo-soc-loi").addEventListener("click", chayDemoSocLoi);
    $("btn-shadow-compare").addEventListener("click", runShadowCompare);

    // Vùng lỗi mẫu: một vết sát đầu bàn (x = 0) và một vết giữa khổ
    $("btn-vung-loi-sample").addEventListener("click", () => {
      $("vung-loi-vai").value = "0, 0, 120, 160\n900, 700, 1050, 820";
    });

    // Snap lưới sọc & đường cắt CNC; bỏ focus để phím mũi tên lại dời được mảnh
    $("snap-soc").addEventListener("change", (ev) => ev.target.blur());
    $("cnc-mode").addEventListener("change", (ev) => {
      ev.target.blur();
      if (state.cnc) renderCnc();
      else loadCncPath();
    });

    // Đổi preset thì xóa file upload tạm để tránh nhầm lẫn
    $("preset-select").addEventListener("change", () => {
      boFileDxf();
      capNhatNhacDaMaVai();
    });

    // Submit chạy chia đơn & giác
    $("plan-form").addEventListener("submit", (ev) => {
      ev.preventDefault();
      try {
        const payload = buildPayloadFromForm();
        runPlan(payload, true);
      } catch (err) {
        setFormError(err.message || String(err));
      }
    });

    // Kéo thả trên SVG
    const svg = $("marker-svg");
    svg.addEventListener("pointermove", onSvgPointerMove);
    svg.addEventListener("pointerup", onSvgPointerUp);
    svg.addEventListener("pointercancel", onSvgPointerUp);

    // Xoay & đặt lại
    $("btn-rot-180").addEventListener("click", () => choKiemXong(() => {
      const sd = activeSoDo();
      if (!sd || state.selectedPieceIdx === null) return;
      const cur = sd.chi_tiet[state.selectedPieceIdx].goc;
      rotateSelectedTo(cur + 180);
    }));
    $("btn-rot-set-180").addEventListener("click", xoayCaBo180);
    $("btn-rot-minus").addEventListener("click", (ev) => cycleAllowedAngle(-1, ev.shiftKey));
    $("btn-rot-plus").addEventListener("click", (ev) => cycleAllowedAngle(1, ev.shiftKey));
    const apDungGocNhap = () => {
      const inp = $("input-rot-deg");
      if (!inp || inp.value === "") return;
      const v = Number(inp.value);
      if (!Number.isFinite(v)) return;
      choKiemXong(() => rotateSelectedTo(v));
    };
    $("input-rot-deg").addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        apDungGocNhap();
        ev.target.blur();
      }
    });
    $("input-rot-deg").addEventListener("change", apDungGocNhap);
    $("btn-reset-marker").addEventListener("click", () => choKiemXong(() => triggerRecheck({ datLaiGoc: true })));

    // Modal Giới thiệu & hook mở Trợ lý Chatbot AI
    const khungIntro = taoKhungNoi($("intro-modal"));
    const moIntro = (ev) => {
      $("welcome-chat-status").textContent = "";
      $("intro-chat-status").textContent = "";
      khungIntro.mo(ev.currentTarget, $("btn-close-intro"));
    };
    $("btn-open-intro").addEventListener("click", moIntro);
    $("btn-welcome-guide").addEventListener("click", moIntro);
    $("btn-welcome-run").addEventListener("click", () => {
      if (state.nguon === "de" && state.de && !state.busy) $("plan-form").requestSubmit();
    });
    const moChatbot = (nguon, statusId) => {
      const ev = new CustomEvent("giac:open-chat", { cancelable: true, detail: { source: nguon } });
      window.dispatchEvent(ev);
      const st = $(statusId);
      if (!st) return;
      if (ev.defaultPrevented) {
        st.textContent = "";
      } else {
        st.textContent = "Trợ lý Chatbot AI đang chờ gắn mô-đun chat. Mọi tính năng chia đơn, giác sơ đồ & kiểm định offline đều dùng được ngay.";
      }
    };
    $("btn-welcome-chat").addEventListener("click", () => moChatbot("welcome", "welcome-chat-status"));
    $("btn-intro-chat").addEventListener("click", () => moChatbot("intro", "intro-chat-status"));
    $("btn-undo").addEventListener("click", () => buocLichSu(-1));
    $("btn-redo").addEventListener("click", () => buocLichSu(1));
    window.addEventListener("keydown", (ev) => {
      if (!(ev.ctrlKey || ev.metaKey) || ev.altKey || !state.soDoList.length || coKhungMo()) return;
      if (ev.target.closest && ev.target.closest("input:not([type=checkbox]), textarea, select")) return; // để ô nhập tự hoàn tác
      const phim = ev.key.toLowerCase();
      if (phim !== "z" && phim !== "y") return;
      ev.preventDefault();
      buocLichSu(phim === "y" || ev.shiftKey ? 1 : -1);
    });

    // Khóa mảnh, giác phần còn lại, nén chặt, điểm nối vải, Pareto
    $("btn-pin-piece").addEventListener("click", togglePinSelected);
    $("btn-pin-renest").addEventListener("click", runPinRenest);
    $("btn-optimize-marker").addEventListener("click", runOptimizeMarker);
    $("show-splice").addEventListener("change", renderSplice);
    $("btn-pareto").addEventListener("click", runPareto);
    $("phuong-an-ds").addEventListener("click", (ev) => {
      const nut = ev.target.closest(".phuong-an");
      if (nut) chonPhuongAn(Number(nut.dataset.so));
    });

    // Thu phóng & kéo nền CAD (zoom trực tiếp bằng chuột + chạm 2 ngón + phím tắt)
    const viewport = $("svg-viewport");
    const zoomQuanhTam = (factor) => {
      if (!state.baseView || !state.view) return;
      const cx = state.view.x + state.view.w / 2;
      const cy = state.view.y + state.view.h / 2;
      const kq = thuPhongTaiDiem(state.view, state.baseView, state.zoom * factor, cx, cy, state.baseView.maxX, state.baseView.kho);
      state.zoom = kq.zoom;
      state.view = kq.view;
      capNhatKhungNhin();
    };
    const soiManhDangChon = (idx = state.selectedPieceIdx) => {
      const sd = activeSoDo();
      if (!sd || idx === null || idx === undefined || !sd.chi_tiet[idx] || !state.baseView) return;
      const kq = khungSoiManh(sd.chi_tiet[idx].vertices, sd.kho_vai, state.baseView, state.baseView.maxX);
      state.zoom = kq.zoom;
      state.view = kq.view;
      capNhatKhungNhin();
    };
    $("btn-zoom-in").addEventListener("click", () => zoomQuanhTam(1.25));
    $("btn-zoom-out").addEventListener("click", () => zoomQuanhTam(1 / 1.25));
    $("btn-zoom-fit").addEventListener("click", datLaiKhungNhin);
    $("btn-fullscreen").addEventListener("click", () => batTatToanManHinh());
    $("btn-canvas-theme").addEventListener("click", () => {
      state.canvasLight = !state.canvasLight;
      viewport.classList.toggle("canvas-light", state.canvasLight);
      const nut = $("btn-canvas-theme");
      nut.setAttribute("aria-pressed", String(!state.canvasLight));
      nut.textContent = state.canvasLight ? "Bàn tối" : "Bàn sáng";
    });

    window.addEventListener("scroll", () => { state.lastWindowScrollAt = performance.now(); }, { passive: true });

    // Lăn chuột trực tiếp trên vùng sơ đồ là zoom ngay quanh con trỏ
    viewport.addEventListener("wheel", (ev) => {
      const sd = activeSoDo();
      if (!sd || !state.baseView || !state.view || coKhungMo() || state.drag || ev.altKey) return;
      // Tránh bắt nhầm quán tính cuộn trang web khi người dùng đang cuộn qua khung sơ đồ
      if (!ev.ctrlKey && performance.now() - state.lastWindowScrollAt < 280) return;
      ev.preventDefault();
      let dx = ev.deltaX;
      let dy = ev.deltaY;
      if (ev.deltaMode === 1) { dx *= 16; dy *= 16; }
      else if (ev.deltaMode === 2) { dx *= 400; dy *= 400; }

      if (!ev.ctrlKey && state.zoom > 1.001 && Math.abs(dx) > Math.abs(dy) * 1.2) {
        const pxPerMm = Math.max(1e-4, Math.min(state.baseView.vpW / state.view.w, state.baseView.vpH / state.view.h));
        state.view = kepKhungNhin(
          { ...state.view, x: state.view.x + dx / pxPerMm },
          state.baseView,
          state.baseView.maxX,
          state.baseView.kho
        );
        lenLichKhungNhin();
        return;
      }

      const clamped = Math.max(-120, Math.min(120, dy));
      const sens = ev.ctrlKey ? 0.008 : 0.0022;
      const factor = Math.exp(-clamped * sens);
      const svg = $("marker-svg");
      const anchor = clientToSvgPoint(svg, ev.clientX, ev.clientY);
      const kq = thuPhongTaiDiem(state.view, state.baseView, state.zoom * factor, anchor.x, anchor.y, state.baseView.maxX, state.baseView.kho);
      state.zoom = kq.zoom;
      state.view = kq.view;
      lenLichKhungNhin();
    }, { passive: false });

    // Kéo nền trống, chuột giữa, Space+kéo để di chuyển (pan); hỗ trợ pinch 2 ngón trên trackpad/màn cảm ứng
    viewport.addEventListener("pointerdown", (ev) => {
      if (!activeSoDo() || !state.baseView || !state.view || state.drag) return;
      if (ev.pointerType === "touch") {
        state.touchPts.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
        if (state.touchPts.size === 2) {
          state.pan = null;
          const [a, b] = Array.from(state.touchPts.values());
          state.pinchDist = Math.max(1, Math.hypot(b.x - a.x, b.y - a.y));
          ev.preventDefault();
          return;
        }
      }
      const onPiece = Boolean(ev.target.closest(".piece-group, .rot-handle-group"));
      const shouldPan = ev.button === 1 || (ev.button === 0 && (state.spacePan || !onPiece));
      if (!shouldPan) return;
      ev.preventDefault();
      try { viewport.setPointerCapture(ev.pointerId); } catch (_) { /* ignore */ }
      state.pan = {
        pointerId: ev.pointerId,
        button: ev.button,
        onPiece,
        startX: ev.clientX,
        startY: ev.clientY,
        origView: { ...state.view },
        moved: false,
      };
    });

    viewport.addEventListener("pointermove", (ev) => {
      if (ev.pointerType === "touch" && state.touchPts.has(ev.pointerId)) {
        state.touchPts.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
        if (state.touchPts.size === 2 && state.baseView && state.view) {
          const [a, b] = Array.from(state.touchPts.values());
          const dist = Math.max(1, Math.hypot(b.x - a.x, b.y - a.y));
          const ratio = dist / (state.pinchDist || dist);
          state.pinchDist = dist;
          const anchor = clientToSvgPoint($("marker-svg"), (a.x + b.x) / 2, (a.y + b.y) / 2);
          const kq = thuPhongTaiDiem(state.view, state.baseView, state.zoom * ratio, anchor.x, anchor.y, state.baseView.maxX, state.baseView.kho);
          state.zoom = kq.zoom;
          state.view = kq.view;
          lenLichKhungNhin();
          return;
        }
      }
      if (!state.pan || ev.pointerId !== state.pan.pointerId || !state.baseView) return;
      const dxPx = ev.clientX - state.pan.startX;
      const dyPx = ev.clientY - state.pan.startY;
      if (!state.pan.moved && Math.hypot(dxPx, dyPx) > 3) {
        state.pan.moved = true;
        viewport.classList.add("panning");
      }
      if (!state.pan.moved) return;
      const pxPerMm = Math.max(1e-4, Math.min(state.baseView.vpW / state.pan.origView.w, state.baseView.vpH / state.pan.origView.h));
      state.view = kepKhungNhin(
        { ...state.pan.origView, x: state.pan.origView.x - dxPx / pxPerMm, y: state.pan.origView.y - dyPx / pxPerMm },
        state.baseView,
        state.baseView.maxX,
        state.baseView.kho
      );
      lenLichKhungNhin();
    });

    const ketThucPan = (ev) => {
      if (ev.pointerType === "touch") {
        state.touchPts.delete(ev.pointerId);
        if (state.touchPts.size < 2) state.pinchDist = 0;
      }
      if (!state.pan || ev.pointerId !== state.pan.pointerId) return;
      const { moved, button, onPiece } = state.pan;
      try { viewport.releasePointerCapture(ev.pointerId); } catch (_) { /* ignore */ }
      viewport.classList.remove("panning");
      state.pan = null;
      if (ev.type === "pointerup" && !moved && button === 0 && !onPiece && state.selectedPieceIdx !== null) {
        state.selectedPieceIdx = null;
        renderSVG();
        updateToolbarButtons();
      }
    };
    viewport.addEventListener("pointerup", ketThucPan);
    viewport.addEventListener("pointercancel", ketThucPan);
    viewport.addEventListener("lostpointercapture", ketThucPan);

    // Chặn autoscroll mặc định của chuột giữa trên vùng sơ đồ
    viewport.addEventListener("auxclick", (ev) => {
      if (ev.button === 1) ev.preventDefault();
    });

    // Nhấp đúp mảnh để soi cận, nhấp đúp vùng trống để về vừa khung
    viewport.addEventListener("dblclick", (ev) => {
      if (!activeSoDo() || !state.baseView) return;
      const pg = ev.target.closest(".piece-group");
      if (pg) {
        const idx = Number(pg.dataset.idx);
        state.selectedPieceIdx = idx;
        soiManhDangChon(idx);
        renderSVG();
        updateToolbarButtons();
      } else {
        datLaiKhungNhin();
      }
    });

    // Cập nhật khung nhìn nhẹ (không rebuild DOM) ở mọi mức zoom
    new ResizeObserver(() => {
      if (!state.soDoList.length || state.drag || state.pan || !activeSoDo()) return;
      const bMoi = tinhKhungVua(state.baseView ? state.baseView.maxX : Math.max(activeSoDo().dai_mm || 1000, 200), activeSoDo().kho_vai, viewport.clientWidth, viewport.clientHeight);
      state.baseView = bMoi;
      if (!state.view || state.zoom <= 1.001) {
        state.view = { x: bMoi.x, y: bMoi.y, w: bMoi.w, h: bMoi.h };
      } else {
        const cx = state.view.x + state.view.w / 2;
        const cy = state.view.y + state.view.h / 2;
        const w = bMoi.w / state.zoom;
        const h = bMoi.h / state.zoom;
        state.view = kepKhungNhin({ x: cx - w / 2, y: cy - h / 2, w, h }, bMoi, bMoi.maxX, bMoi.kho);
      }
      const svg = $("marker-svg");
      if (svg) svg.classList.toggle("thuoc-doc", bMoi.doc);
      capNhatKhungNhin();
    }).observe(viewport);

    // Phím tắt CAD: Space (giữ để pan), +/-/0, Z (soi mảnh), F (toàn màn hình), Esc
    window.addEventListener("keydown", (ev) => {
      if (coKhungMo()) return;
      const tag = (ev.target && ev.target.tagName || "").toLowerCase();
      const dangNhap = tag === "input" || tag === "textarea" || tag === "select" || Boolean(ev.target && ev.target.isContentEditable);
      if (ev.key === "Escape") {
        if (state.fullscreen) {
          ev.preventDefault();
          batTatToanManHinh(false);
        } else if (state.highlightSize) {
          state.highlightSize = null;
          apDungLocCo();
        }
        return;
      }
      if (dangNhap || !activeSoDo()) return;
      if (ev.code === "Space" && !ev.ctrlKey && !ev.metaKey && !ev.altKey && tag !== "button") {
        if (!state.spacePan) {
          state.spacePan = true;
          viewport.classList.add("pan-ready");
        }
        ev.preventDefault();
        return;
      }
      if (ev.ctrlKey || ev.metaKey || ev.altKey) return;
      if (ev.key === "+" || ev.key === "=") {
        ev.preventDefault();
        zoomQuanhTam(1.25);
      } else if (ev.key === "-" || ev.key === "_") {
        ev.preventDefault();
        zoomQuanhTam(1 / 1.25);
      } else if (ev.key === "0") {
        ev.preventDefault();
        datLaiKhungNhin();
      } else if (ev.key === "z" || ev.key === "Z") {
        if (state.selectedPieceIdx !== null) {
          ev.preventDefault();
          soiManhDangChon();
        }
      } else if (ev.key === "f" || ev.key === "F") {
        ev.preventDefault();
        batTatToanManHinh();
      } else if ((ev.key === "r" || ev.key === "R") && state.selectedPieceIdx !== null && !state.drag) {
        ev.preventDefault();
        const sd = activeSoDo();
        const ct = sd && sd.chi_tiet[state.selectedPieceIdx];
        if (!sd || !ct || daKhoa(sd, state.selectedPieceIdx) || state.markerBusy) return;
        if (laCungChieuAo(sd)) {
          xoayCaBo180();
        } else if (gocHopLeManh(sd, ct, ct.goc + 180)) {
          choKiemXong(() => rotateSelectedTo(ct.goc + 180));
        } else {
          cycleAllowedAngle(1, false);
        }
      } else if ((ev.key === "q" || ev.key === "Q") && state.selectedPieceIdx !== null && !state.drag) {
        ev.preventDefault();
        cycleAllowedAngle(-1, ev.shiftKey);
      } else if ((ev.key === "e" || ev.key === "E") && state.selectedPieceIdx !== null && !state.drag) {
        ev.preventDefault();
        cycleAllowedAngle(1, ev.shiftKey);
      }
    });
    window.addEventListener("keyup", (ev) => {
      if (ev.code === "Space" && state.spacePan) {
        state.spacePan = false;
        viewport.classList.remove("pan-ready");
      }
    });
    window.addEventListener("blur", () => {
      state.spacePan = false;
      state.touchPts.clear();
      viewport.classList.remove("pan-ready");
    });

    // Phím mũi tên dời mảnh đang chọn (1 mm hoặc 10 mm khi giữ Shift)
    window.addEventListener("keydown", async (ev) => {
      if (state.selectedPieceIdx === null || state.drag || coKhungMo()) return;
      const tag = (ev.target && ev.target.tagName || "").toLowerCase();
      if (tag === "input" || tag === "textarea" || tag === "select" || Boolean(ev.target && ev.target.isContentEditable)) return;
      const step = ev.shiftKey ? 10 : 1;
      let dx = 0, dy = 0;
      if (ev.key === "ArrowLeft") dx = -step;
      else if (ev.key === "ArrowRight") dx = step;
      else if (ev.key === "ArrowUp") dy = step;
      else if (ev.key === "ArrowDown") dy = -step;
      else return;

      ev.preventDefault();
      while (state.dangKiem) await state.dangKiem;
      const sd = activeSoDo();
      if (!sd || state.selectedPieceIdx === null || !duocSuaTay(sd, state.selectedPieceIdx)) return;
      const ct = sd.chi_tiet[state.selectedPieceIdx];
      if (dangSnap(sd, ev)) {
        // Trục có sọc: mỗi lần bấm dời đúng một chu kỳ; trục không sọc vẫn đi 1/10 mm
        const [cx, cy] = [sd.chu_ky_soc_x, sd.chu_ky_soc_y];
        const [hx, hy] = hutLuoiSoc(sd, state.selectedPieceIdx,
          ct.tx + (cx > 0 ? Math.sign(dx) * cx : dx), ct.ty + (cy > 0 ? Math.sign(dy) * cy : dy));
        if (dx) ct.tx = hx;
        if (dy) ct.ty = hy;
      } else {
        ct.tx += dx;
        ct.ty += dy;
      }
      ct.vertices = dinhDat(ct.hinh_goc, ct.goc, ct.tx, ct.ty);
      renderSVG();
      updateToolbarButtons();
      clearTimeout(state.henRecheck);
      state.henRecheck = setTimeout(() => triggerRecheck(), 500); // bấm liên tiếp tính là một lần dời
    });

    // Xuất file
    for (const btn of document.querySelectorAll(".export-btn")) {
      btn.addEventListener("click", () => exportMarker(btn.dataset.fmt));
    }
    $("btn-export-report").addEventListener("click", exportReport);

    // Sao chép JSON ERP
    $("btn-copy-erp").addEventListener("click", async () => {
      if (!state.erp) return;
      try {
        await navigator.clipboard.writeText(JSON.stringify(state.erp, null, 2));
        $("btn-copy-erp").textContent = "Đã sao chép!";
        setTimeout(() => { $("btn-copy-erp").textContent = "Sao chép JSON"; }, 1400);
      } catch (_) {
        // fallback im lặng
      }
    });

    const khungErp = taoKhungNoi($("erp-modal"));
    $("btn-open-erp").addEventListener("click", (ev) => {
      $("erp-modal-error").classList.add("hidden");
      if (!$("erp-input-text").value.trim()) {
        try {
          $("erp-input-text").value = JSON.stringify(buildPayloadFromForm(), null, 2);
        } catch (_) {
          $("erp-input-text").value = "{}";
        }
      }
      khungErp.mo(ev.currentTarget, $("erp-input-text"));
    });

    state.khungHinh = taoKhungNoi($("hinh-modal"));
    for (const id of ["btn-xem-hinh-de", "btn-xem-hinh-dxf"]) {
      $(id).addEventListener("click", (ev) => xemHinhDauVao(ev.currentTarget));
    }
    for (const id of ["hinh-co", "hinh-cung-ty-le"]) $(id).addEventListener("change", veHinhDauVao);
    $("btn-erp-sample").addEventListener("click", () => {
      const sample = {
        ma_don: "PO-2026-001",
        khach_hang: "Xưởng May ABC",
        preset: "rap_mau",
        don_hang: { S: 100, M: 250, L: 200, XL: 50 },
        kho_vai: 1750,
        dai_toi_da: 8000,
        lop_toi_da: 100,
        buoc_lop: 10,
        ban_toi_da: 3,
        ao_toi_da: 6,
        cat_du: 0.0,
        dau_ban: 40,
        bien_khe: 1.0005,
        gia_vai: 60000,
        chi_phi_ban: 500000,
        uu_tien: "re_nhat",
        che_do_canh_soi: "hai_chieu",
        giay_moi_so_do: 2.0,
        so_lan_giac: 10,
        dung_uoc_tinh_thong_minh: true,
      };
      $("erp-input-text").value = JSON.stringify(sample, null, 2);
    });
    $("btn-erp-fill").addEventListener("click", () => {
      try {
        const parsed = JSON.parse($("erp-input-text").value);
        applyPayloadToForm(parsed);
        khungErp.dong();
      } catch (err) {
        $("erp-modal-error").textContent = "JSON không hợp lệ: " + err.message;
        $("erp-modal-error").classList.remove("hidden");
      }
    });
    $("btn-erp-run").addEventListener("click", () => {
      try {
        const parsed = JSON.parse($("erp-input-text").value);
        applyPayloadToForm(parsed);
        khungErp.dong();
        runPlan(parsed);
      } catch (err) {
        $("erp-modal-error").textContent = "JSON không hợp lệ: " + err.message;
        $("erp-modal-error").classList.remove("hidden");
      }
    });
  }

  // Boot
  setSizeRows({ S: 100, M: 250, L: 200, XL: 50 });
  initEvents();
  initChuThich();
  initDe();
  loadPresets();
})();
