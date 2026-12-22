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
    dxfText: null,
    dxfFileName: null,
    drag: null,
    recheckSeq: 0,
    busy: false,
  };

  const $ = (id) => document.getElementById(id);

  // --- Định dạng số ---
  function fmtMoney(v) {
    if (v === null || v === undefined || Number.isNaN(v)) return "—";
    return Math.round(v).toLocaleString("vi-VN") + " đ";
  }

  function fmtNum(v, digits = 2) {
    if (v === null || v === undefined || Number.isNaN(v)) return "—";
    return Number(v).toFixed(digits);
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

  function tamHopBao(pts) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const [x, y] of pts) {
      if (x < x0) x0 = x;
      if (y < y0) y0 = y;
      if (x > x1) x1 = x;
      if (y > y1) y1 = y;
    }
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
      <input type="text" class="sz-name" placeholder="Tên size" value="${escapeAttr(size)}" required />
      <input type="number" class="sz-qty" placeholder="Số áo" min="1" step="1" value="${Number(qty) || 1}" required />
      <button type="button" class="btn-remove-size" title="Xóa size">&times;</button>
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
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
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

  function buildPayloadFromForm() {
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
    };
    if (state.dxfText) {
      payload.dxf_text = state.dxfText;
      payload.ten_file = state.dxfFileName || "upload.dxf";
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
    } catch (err) {
      console.error("Không tải được presets:", err);
    }
  }

  async function runPlan(payload) {
    setFormError("");
    state.busy = true;
    const btn = $("btn-run");
    btn.disabled = true;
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
      state.sessionId = data.session_id;
      state.sizes = data.sizes || [];
      state.tenChiTiet = data.ten_chi_tiet || [];
      state.gocChoPhep = data.goc_cho_phep || [0, 180];
      state.erp = data.erp;
      state.soDoList = data.so_do || [];
      state.activeIndex = 0;
      state.selectedPieceIdx = null;
      state.zoom = 1.0;

      $("session-badge").textContent = `Phiên: ${state.sessionId.slice(0, 8)} · ${data.thoi_gian_s}s`;
      $("session-badge").className = "pill pill-info";
      if (state.tenChiTiet.length) {
        $("piece-names-hint").textContent = "Chi tiết trong rập: " + state.tenChiTiet.join(", ");
      }
      $("kpi-solver").textContent = `Giác ${data.so_lan_giac} sơ đồ · ${data.thoi_gian_s}s (${data.dung_tu_nhien ? "dừng tự nhiên" : "hết lượt"})`;
      renderAll();
    } catch (err) {
      setFormError(err.message || String(err));
    } finally {
      state.busy = false;
      btn.disabled = false;
      btn.textContent = "Chạy chia đơn & giác sơ đồ";
    }
  }

  async function triggerRecheck(options = {}) {
    const sd = activeSoDo();
    if (!state.sessionId || !sd) return;
    const seq = ++state.recheckSeq;
    const body = {
      session_id: state.sessionId,
      so_do_index: state.activeIndex,
      luu_vao_phien: true,
    };
    if (options.datLaiGoc) {
      body.dat_lai_goc = true;
    } else {
      body.vi_tri = sd.chi_tiet.map((ct) => ({
        ma: ct.ma,
        goc: ct.goc,
        tx: ct.tx,
        ty: ct.ty,
      }));
    }
    try {
      const res = await fetch("/api/recheck", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.loi || `Lỗi recheck (${res.status})`);
      if (seq !== state.recheckSeq) return; // bỏ qua phản hồi cũ

      sd.dai_mm = data.dai_mm;
      sd.hieu_suat = data.hieu_suat;
      sd.hieu_suat_pct = data.hieu_suat_pct;
      sd.hop_le = data.hop_le;
      sd.min_gap_mm = data.min_gap_mm;
      sd.loi = data.loi || [];
      sd.bad_placements = data.bad_placements || [];
      if (Array.isArray(data.chi_tiet)) {
        // Giữ lại hinh_goc và cập nhật goc, tx, ty, vertices chính xác float64 từ server
        for (let i = 0; i < data.chi_tiet.length; i++) {
          const updated = data.chi_tiet[i];
          if (sd.chi_tiet[i]) {
            sd.chi_tiet[i].goc = updated.goc;
            sd.chi_tiet[i].tx = updated.tx;
            sd.chi_tiet[i].ty = updated.ty;
            sd.chi_tiet[i].vertices = updated.vertices;
          }
        }
      }
      if (data.erp) state.erp = data.erp;
      renderKPI();
      renderMarkerTabs();
      renderMarkerMeta();
      renderSVG();
      renderErpPanel();
      updateToolbarButtons();
    } catch (err) {
      showRecheckErrors([err.message || String(err)]);
    }
  }

  async function exportMarker(fmt) {
    const sd = activeSoDo();
    if (!state.sessionId || !sd) return;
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
    $("btn-copy-erp").disabled = !state.erp;
  }

  function renderKPI() {
    const erp = state.erp;
    if (!erp) return;
    $("kpi-vai").textContent = `${fmtNum(erp.tong_vai_m, 2)} m`;
    $("kpi-dinh-muc").textContent = `Định mức: ${fmtNum(erp.dinh_muc_moi_ao_m, 3)} m/áo`;
    $("kpi-ban").textContent = `${erp.so_ban} bàn`;
    $("kpi-ao").textContent = `Cắt ${erp.tong_ao_cat}/${erp.tong_ao_dat} áo (dư ${fmtNum(erp.ty_le_cat_du_pct, 2)}%)`;
    $("kpi-chi-phi").textContent = fmtMoney(erp.tong_chi_phi_dong);
    $("kpi-cp-ao").textContent = `Chi phí/áo: ${fmtMoney(erp.chi_phi_moi_ao_dong)}`;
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
      const ratioStr = Object.entries(sd.ty_le)
        .filter(([, n]) => n > 0)
        .map(([s, n]) => `${n}${s}`)
        .join(" ");
      const icon = sd.hop_le ? "" : " ⚠";
      btn.innerHTML = `SĐ ${idx + 1}: ${escapeHtml(ratioStr)}${icon}<span class="tab-sub">${sd.lop} lớp · ${fmtNum((sd.dai_mm || 0) / 1000, 2)}m · ${fmtNum(sd.hieu_suat_pct, 1)}%</span>`;
      btn.addEventListener("click", () => {
        state.activeIndex = idx;
        state.selectedPieceIdx = null;
        renderMarkerTabs();
        renderMarkerMeta();
        renderSVG();
        updateToolbarButtons();
      });
      box.appendChild(btn);
    });
  }

  function renderMarkerMeta() {
    const sd = activeSoDo();
    const meta = $("marker-meta");
    if (!sd) {
      meta.classList.add("hidden");
      showRecheckErrors([]);
      return;
    }
    meta.classList.remove("hidden");
    $("meta-dai").textContent = `${fmtNum(sd.dai_mm, 1)} mm (${fmtNum((sd.dai_mm || 0) / 1000, 3)} m)`;
    $("meta-hs").textContent = `${fmtNum(sd.hieu_suat_pct, 2)}%`;
    $("meta-kho").textContent = `${fmtNum(sd.kho_vai, 0)} mm`;
    $("meta-gap").textContent =
      sd.min_gap_mm !== null && sd.min_gap_mm !== undefined
        ? `${fmtNum(sd.min_gap_mm, 4)} mm (yêu cầu ≥ ${sd.bien_khe} mm)`
        : `— (≥ ${sd.bien_khe} mm)`;

    const badge = $("meta-badge");
    if (sd.hop_le) {
      badge.className = "badge badge-ok";
      const gTxt = sd.min_gap_mm !== null && sd.min_gap_mm !== undefined ? `khe ${fmtNum(sd.min_gap_mm, 4)} mm` : `khe ≥ ${sd.bien_khe} mm`;
      badge.textContent = `HỢP LỆ (${gTxt})`;
    } else {
      badge.className = "badge badge-danger";
      badge.textContent = `KHÔNG HỢP LỆ (${(sd.loi || []).length} lỗi)`;
    }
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

  function renderLegend() {
    const box = $("size-legend");
    box.innerHTML = "";
    for (const s of state.sizes) {
      const el = document.createElement("span");
      el.className = "legend-item";
      el.innerHTML = `<span class="legend-swatch" style="background:${sizeColor(s)}"></span><span>Size ${escapeHtml(s)}</span>`;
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
      `;
      tbody.appendChild(tr);
    }
    $("erp-json-view").textContent = JSON.stringify(erp, null, 2);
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
    const padX = 120;
    const padY = 120;
    const viewW = Math.max(maxPieceX + 260, dai + 200) + padX * 2;
    const viewH = kho + padY * 2;

    svg.setAttribute("viewBox", `${-padX} ${-padY} ${viewW} ${viewH}`);
    const viewportW = Math.max(($("svg-viewport").clientWidth || 900) - 18, 420);
    const baseWidth = viewportW;
    svg.style.width = `${Math.round(baseWidth * state.zoom)}px`;
    svg.style.height = `${Math.round((baseWidth * (viewH / viewW)) * state.zoom)}px`;
    $("zoom-label").textContent = `${Math.round(state.zoom * 100)}%`;

    svg.innerHTML = "";

    // 1. Nền tấm vải [0, maxPieceX] x [0, kho]
    const fabricRect = createSvgEl("rect", {
      x: 0,
      y: 0,
      width: Math.max(dai, 1),
      height: kho,
      fill: "#ffffff",
      stroke: "#334155",
      "stroke-width": 4,
    });
    svg.appendChild(fabricRect);

    // 2. Lưới thước mỗi 500 mm
    const gridGroup = createSvgEl("g", { opacity: "0.45", "pointer-events": "none" });
    const step = 500;
    for (let x = 0; x <= viewW - padX; x += step) {
      gridGroup.appendChild(createSvgEl("line", {
        x1: x, y1: 0, x2: x, y2: kho,
        stroke: "#cbd5e1", "stroke-width": 2, "stroke-dasharray": "8 8",
      }));
      const lbl = createSvgEl("text", {
        x: x, y: kho + 48, fill: "#475569", "font-size": 36,
        "text-anchor": "middle", "font-family": "monospace",
      });
      lbl.textContent = `${(x / 1000).toFixed(1)}m`;
      gridGroup.appendChild(lbl);
    }
    for (let y = 0; y <= kho; y += step) {
      const sy = kho - y;
      gridGroup.appendChild(createSvgEl("line", {
        x1: 0, y1: sy, x2: Math.max(dai, maxPieceX), y2: sy,
        stroke: "#cbd5e1", "stroke-width": 2, "stroke-dasharray": "8 8",
      }));
      const lbl = createSvgEl("text", {
        x: -16, y: sy + 12, fill: "#475569", "font-size": 34,
        "text-anchor": "end", "font-family": "monospace",
      });
      lbl.textContent = `${y}`;
      gridGroup.appendChild(lbl);
    }
    svg.appendChild(gridGroup);

    // 3. Đường ranh dài sơ đồ hiện tại
    const cutLine = createSvgEl("line", {
      x1: dai, y1: -30, x2: dai, y2: kho + 20,
      stroke: sd.hop_le ? "#0d9468" : "#d93025",
      "stroke-width": 5, "stroke-dasharray": "14 8", "pointer-events": "none",
    });
    svg.appendChild(cutLine);
    const daiTxt = createSvgEl("text", {
      x: dai, y: -44, fill: sd.hop_le ? "#0d9468" : "#d93025",
      "font-size": 40, "font-weight": "700", "text-anchor": "middle", "font-family": "monospace",
      "pointer-events": "none",
    });
    daiTxt.textContent = `L = ${(dai / 1000).toFixed(3)} m`;
    svg.appendChild(daiTxt);

    // 4. Vẽ từng chi tiết rập
    const badSet = new Set(sd.bad_placements || []);
    sd.chi_tiet.forEach((ct, idx) => {
      const g = createSvgEl("g", {
        class: "piece-group" +
          (idx === state.selectedPieceIdx ? " selected" : "") +
          (badSet.has(idx) ? " invalid" : ""),
        "data-idx": String(idx),
      });
      const pointsAttr = ct.vertices.map(([x, y]) => `${x.toFixed(2)},${(kho - y).toFixed(2)}`).join(" ");
      const poly = createSvgEl("polygon", {
        class: "piece-poly",
        points: pointsAttr,
        fill: sizeColor(ct.size),
      });
      const [cx, cy] = tamHopBao(ct.vertices);
      const text = createSvgEl("text", {
        class: "piece-label",
        x: cx.toFixed(1),
        y: (kho - cy).toFixed(1),
        "font-size": 46,
      });
      text.textContent = `${ct.size}`;
      const title = createSvgEl("title", {});
      title.textContent = `${ct.ma} | góc ${ct.goc}° | tx=${ct.tx.toFixed(1)}, ty=${ct.ty.toFixed(1)}`;
      g.appendChild(title);
      g.appendChild(poly);
      g.appendChild(text);

      g.addEventListener("pointerdown", (ev) => onPiecePointerDown(ev, idx));
      svg.appendChild(g);
    });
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
    if (ev.button !== 0) return;
    ev.preventDefault();
    const sd = activeSoDo();
    const svg = $("marker-svg");
    if (!sd || !svg) return;

    state.selectedPieceIdx = idx;
    const ct = sd.chi_tiet[idx];
    const startSvg = clientToSvgPoint(svg, ev.clientX, ev.clientY);

    state.drag = {
      idx,
      startSvg,
      origTx: ct.tx,
      origTy: ct.ty,
      moved: false,
      pointerId: ev.pointerId,
    };

    // Nổi mảnh đang chọn lên trên và cập nhật class selected
    for (const g of svg.querySelectorAll(".piece-group")) {
      const gi = Number(g.dataset.idx);
      g.classList.toggle("selected", gi === idx);
      g.classList.toggle("dragging", gi === idx);
    }
    const targetGroup = svg.querySelector(`.piece-group[data-idx="${idx}"]`);
    if (targetGroup) svg.appendChild(targetGroup);
    svg.setPointerCapture(ev.pointerId);
    updateToolbarButtons();
  }

  function onSvgPointerMove(ev) {
    if (!state.drag) return;
    const sd = activeSoDo();
    const svg = $("marker-svg");
    if (!sd || !svg) return;

    const cur = clientToSvgPoint(svg, ev.clientX, ev.clientY);
    const dx = cur.x - state.drag.startSvg.x;
    const dy = -(cur.y - state.drag.startSvg.y); // SVG Y hướng xuống -> CAD Y hướng lên
    if (Math.hypot(dx, dy) > 0.2) state.drag.moved = true;

    const ct = sd.chi_tiet[state.drag.idx];
    ct.tx = state.drag.origTx + dx;
    ct.ty = state.drag.origTy + dy;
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
        text.setAttribute("x", cx.toFixed(1));
        text.setAttribute("y", (kho - cy).toFixed(1));
      }
    }
    updateToolbarButtons();
  }

  function onSvgPointerUp(ev) {
    if (!state.drag) return;
    const svg = $("marker-svg");
    const moved = state.drag.moved;
    try {
      svg.releasePointerCapture(state.drag.pointerId);
    } catch (_) {
      // ignore
    }
    for (const g of svg.querySelectorAll(".piece-group.dragging")) {
      g.classList.remove("dragging");
    }
    state.drag = null;
    if (moved) {
      triggerRecheck();
    }
  }

  // --- Xoay mảnh tại chỗ theo quy tắc canh sợi ---
  function rotateSelectedTo(newDeg) {
    const sd = activeSoDo();
    if (!sd || state.selectedPieceIdx === null) return;
    const ct = sd.chi_tiet[state.selectedPieceIdx];
    const [cxOld, cyOld] = tamHopBao(ct.vertices);
    const gocMoi = ((newDeg % 360) + 360) % 360;
    const rotPts = dinhDat(ct.hinh_goc, gocMoi, 0, 0);
    const [cxRot, cyRot] = tamHopBao(rotPts);
    ct.goc = gocMoi;
    ct.tx = cxOld - cxRot;
    ct.ty = cyOld - cyRot;
    ct.vertices = dinhDat(ct.hinh_goc, ct.goc, ct.tx, ct.ty);
    renderSVG();
    updateToolbarButtons();
    triggerRecheck();
  }

  function cycleAllowedAngle(direction) {
    const sd = activeSoDo();
    if (!sd || state.selectedPieceIdx === null) return;
    const allowed = (sd.goc_cho_phep && sd.goc_cho_phep.length) ? sd.goc_cho_phep : state.gocChoPhep;
    if (allowed.length <= 1) return;
    const ct = sd.chi_tiet[state.selectedPieceIdx];
    let bestIdx = 0;
    let bestDiff = Infinity;
    allowed.forEach((g, i) => {
      const d = Math.abs((((ct.goc - g + 180) % 360) + 360) % 360 - 180);
      if (d < bestDiff) {
        bestDiff = d;
        bestIdx = i;
      }
    });
    const nextIdx = (bestIdx + direction + allowed.length) % allowed.length;
    rotateSelectedTo(allowed[nextIdx]);
  }

  function updateToolbarButtons() {
    const sd = activeSoDo();
    const hasMarker = Boolean(sd);
    const hasPiece = hasMarker && state.selectedPieceIdx !== null && Boolean(sd.chi_tiet[state.selectedPieceIdx]);
    const allowed = (sd && sd.goc_cho_phep) || state.gocChoPhep || [0, 180];
    const allow180 = allowed.some((g) => Math.abs(g - 180) < 1e-3);
    const allowTilt = allowed.length > 2;

    $("btn-rot-180").disabled = !(hasPiece && allow180);
    $("btn-rot-minus").disabled = !(hasPiece && allowTilt);
    $("btn-rot-plus").disabled = !(hasPiece && allowTilt);
    $("btn-reset-marker").disabled = !hasMarker;

    if (hasPiece) {
      const ct = sd.chi_tiet[state.selectedPieceIdx];
      $("selected-info").textContent =
        `Đang chọn: ${ct.ma} · góc=${ct.goc}° · tx=${ct.tx.toFixed(1)} mm · ty=${ct.ty.toFixed(1)} mm`;
    } else if (hasMarker) {
      $("selected-info").textContent =
        `Sơ đồ có ${sd.chi_tiet.length} mảnh. Nhấp chọn 1 mảnh để kéo hoặc xoay (${allowed.map((g) => g + "°").join(", ")}).`;
    } else {
      $("selected-info").textContent =
        "Nhấp chọn mảnh trên sơ đồ rồi kéo chuột để dời (mũi tên: 1 mm, Shift+mũi tên: 10 mm).";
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
    }
  }

  // --- Khởi tạo sự kiện ---
  function initEvents() {
    // Tabs Bước 9 / Bước 10
    for (const tabBtn of document.querySelectorAll(".tab")) {
      tabBtn.addEventListener("click", () => {
        for (const t of document.querySelectorAll(".tab")) t.classList.remove("active");
        for (const p of document.querySelectorAll(".tab-pane")) p.classList.remove("active");
        tabBtn.classList.add("active");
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
        return;
      }
      const reader = new FileReader();
      reader.onload = () => {
        state.dxfText = String(reader.result || "");
        state.dxfFileName = file.name;
        $("dxf-file-status").textContent = `Đã nạp file: ${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
      };
      reader.readAsText(file);
    });

    // Đổi preset thì xóa file upload tạm để tránh nhầm lẫn
    $("preset-select").addEventListener("change", () => {
      state.dxfText = null;
      state.dxfFileName = null;
      $("dxf-file").value = "";
      $("dxf-file-status").textContent = `Đang dùng preset: ${$("preset-select").value}`;
    });

    // Submit chạy chia đơn & giác
    $("plan-form").addEventListener("submit", (ev) => {
      ev.preventDefault();
      try {
        const payload = buildPayloadFromForm();
        runPlan(payload);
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
    $("btn-rot-180").addEventListener("click", () => {
      const sd = activeSoDo();
      if (!sd || state.selectedPieceIdx === null) return;
      const cur = sd.chi_tiet[state.selectedPieceIdx].goc;
      rotateSelectedTo(cur + 180);
    });
    $("btn-rot-minus").addEventListener("click", () => cycleAllowedAngle(-1));
    $("btn-rot-plus").addEventListener("click", () => cycleAllowedAngle(1));
    $("btn-reset-marker").addEventListener("click", () => triggerRecheck({ datLaiGoc: true }));

    // Thu phóng SVG
    $("btn-zoom-in").addEventListener("click", () => {
      state.zoom = Math.min(4.0, +(state.zoom + 0.25).toFixed(2));
      renderSVG();
    });
    $("btn-zoom-out").addEventListener("click", () => {
      state.zoom = Math.max(0.5, +(state.zoom - 0.25).toFixed(2));
      renderSVG();
    });
    $("btn-zoom-fit").addEventListener("click", () => {
      state.zoom = 1.0;
      renderSVG();
    });

    // Phím mũi tên dời mảnh đang chọn (1 mm hoặc 10 mm khi giữ Shift)
    window.addEventListener("keydown", (ev) => {
      if (state.selectedPieceIdx === null) return;
      const tag = (ev.target && ev.target.tagName || "").toLowerCase();
      if (tag === "input" || tag === "textarea" || tag === "select") return;
      const step = ev.shiftKey ? 10 : 1;
      let dx = 0, dy = 0;
      if (ev.key === "ArrowLeft") dx = -step;
      else if (ev.key === "ArrowRight") dx = step;
      else if (ev.key === "ArrowUp") dy = step;
      else if (ev.key === "ArrowDown") dy = -step;
      else return;

      ev.preventDefault();
      const sd = activeSoDo();
      if (!sd) return;
      const ct = sd.chi_tiet[state.selectedPieceIdx];
      ct.tx += dx;
      ct.ty += dy;
      ct.vertices = dinhDat(ct.hinh_goc, ct.goc, ct.tx, ct.ty);
      renderSVG();
      updateToolbarButtons();
      triggerRecheck();
    });

    // Xuất file
    for (const btn of document.querySelectorAll(".export-btn")) {
      btn.addEventListener("click", () => exportMarker(btn.dataset.fmt));
    }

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

    // Modal nhập ERP JSON
    const closeModal = () => $("erp-modal").classList.add("hidden");
    $("btn-open-erp").addEventListener("click", () => {
      $("erp-modal-error").classList.add("hidden");
      if (!$("erp-input-text").value.trim()) {
        try {
          $("erp-input-text").value = JSON.stringify(buildPayloadFromForm(), null, 2);
        } catch (_) {
          $("erp-input-text").value = "{}";
        }
      }
      $("erp-modal").classList.remove("hidden");
    });
    $("btn-close-erp").addEventListener("click", closeModal);
    $("erp-modal-backdrop").addEventListener("click", closeModal);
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
        closeModal();
      } catch (err) {
        $("erp-modal-error").textContent = "JSON không hợp lệ: " + err.message;
        $("erp-modal-error").classList.remove("hidden");
      }
    });
    $("btn-erp-run").addEventListener("click", () => {
      try {
        const parsed = JSON.parse($("erp-input-text").value);
        applyPayloadToForm(parsed);
        closeModal();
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
  loadPresets();
})();
