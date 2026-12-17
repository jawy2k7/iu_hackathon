/* NestFlow Studio — Interactive 5-Stage Solver & MR1 Visualizer (Vanilla JS, Zero Deps) */
(function () {
  "use strict";

  // ---------------------------------------------------------------- State
  const state = {
    staticMode: false,    // Auto-enabled on GitHub Pages (loads ./presets_cache/*.json without backend)
    activeTab: "main",
    activeStage: 1,
    presetsMain: [],
    presetsMr1: [],
    currentPresetId: "set_000339",
    customInstance: null,
    data: null,           // Current Main solver payload {viz, audit, trace, solution, opts, wall_s}
    abData: null,         // Latest A/B comparison payload
    s1SelectedType: 0,
    s2SelectedComp: 0,
    s3SelectedTileKey: null,
    s4PhaseView: "final", // "assembled" | "final"
    s4ColorMode: "piece", // "piece" | "set" | "tilt"
    s4Cam: { zoom: 1, panX: 0, panY: 0, dragging: false, lastX: 0, lastY: 0 },
    s4HitItems: [],
    s5SelectedGap: 0,
    walkTimer: null,
    // Interactive stage animations (0..1 progress, null = static final state)
    anim2Progress: null,
    anim2Raf: null,
    anim3Progress: null,
    anim3Raf: null,
    anim4LimitSet: null,
    anim4Raf: null,
    // MR1 state
    mr1PresetId: "mr1_s3_082",
    mr1CustomInstance: null,
    mr1Sheets: [],
    mr1Data: null,
    mr1ViewMode: "split", // "nosplit" | "split"
    mr1SpotlightSet: null,
  };

  // Distinct high-contrast color palette for garment pieces
  const PALETTE = [
    "#2563eb", "#059669", "#d97706", "#7c3aed", "#dc2626", "#0891b2",
    "#c026d3", "#65a30d", "#ea580c", "#4f46e5", "#0d9488", "#db2777",
    "#0284c7", "#ca8a04", "#9333ea", "#16a34a", "#e11d48", "#2dd4bf",
  ];
  const colorFor = (idx) => PALETTE[Math.abs(idx) % PALETTE.length];
  const hexAlpha = (hex, a) => {
    const n = parseInt(hex.slice(1), 16);
    return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
  };
  const $ = (id) => document.getElementById(id);

  // ---------------------------------------------------------------- Geometry & Canvas Helpers
  function setupCanvas(canvas) {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const rect = canvas.getBoundingClientRect();
    const w = Math.max(10, Math.round(rect.width));
    const h = Math.max(10, Math.round(rect.height));
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    return { ctx, w, h };
  }

  function makeViewport(cw, ch, x0, y0, x1, y1, pad = 22) {
    const spanX = Math.max(1e-6, x1 - x0);
    const spanY = Math.max(1e-6, y1 - y0);
    const scale = Math.min((cw - 2 * pad) / spanX, (ch - 2 * pad) / spanY);
    const ox = (cw - spanX * scale) * 0.5;
    const oy = (ch - spanY * scale) * 0.5;
    return {
      scale, ox, oy, x0, y0, x1, y1,
      toX: (wx) => ox + (wx - x0) * scale,
      toY: (wy) => oy + (y1 - wy) * scale,
      fromX: (sx) => x0 + (sx - ox) / scale,
      fromY: (sy) => y1 - (sy - oy) / scale,
    };
  }

  function polyBounds(pts) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (let i = 0; i < pts.length; i++) {
      const [x, y] = pts[i];
      if (x < x0) x0 = x;
      if (x > x1) x1 = x;
      if (y < y0) y0 = y;
      if (y > y1) y1 = y;
    }
    return [x0, y0, x1, y1];
  }

  function transformPoly(localPts, x, y, th) {
    const c = Math.cos(th), s = Math.sin(th);
    const out = new Array(localPts.length);
    for (let i = 0; i < localPts.length; i++) {
      const lx = localPts[i][0], ly = localPts[i][1];
      out[i] = [x + c * lx - s * ly, y + s * lx + c * ly];
    }
    return out;
  }

  function drawPoly(ctx, vp, pts, fill, stroke, lw = 1, dash = null) {
    if (!pts || pts.length < 3) return;
    ctx.beginPath();
    ctx.moveTo(vp.toX(pts[0][0]), vp.toY(pts[0][1]));
    for (let i = 1; i < pts.length; i++) ctx.lineTo(vp.toX(pts[i][0]), vp.toY(pts[i][1]));
    ctx.closePath();
    if (dash) ctx.setLineDash(dash);
    if (fill) { ctx.fillStyle = fill; ctx.fill(); }
    if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = lw; ctx.stroke(); }
    if (dash) ctx.setLineDash([]);
  }

  function drawCircleWorld(ctx, vp, cx, cy, r, fill, stroke, lw = 1, dash = null) {
    ctx.beginPath();
    ctx.arc(vp.toX(cx), vp.toY(cy), Math.max(0.8, r * vp.scale), 0, Math.PI * 2);
    if (dash) ctx.setLineDash(dash);
    if (fill) { ctx.fillStyle = fill; ctx.fill(); }
    if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = lw; ctx.stroke(); }
    if (dash) ctx.setLineDash([]);
  }

  function drawPolesWorld(ctx, vp, poles, x, y, th) {
    if (!poles || !poles.length) return;
    const c = Math.cos(th), s = Math.sin(th);
    for (let i = 0; i < poles.length; i++) {
      const [px, py, r] = poles[i];
      const wx = x + c * px - s * py;
      const wy = y + s * px + c * py;
      drawCircleWorld(ctx, vp, wx, wy, r, "rgba(14,165,233,0.18)", "rgba(2,132,199,0.75)", 0.9);
    }
  }

  function drawSheetFrame(ctx, vp, L, W) {
    const x0 = vp.toX(0), y0 = vp.toY(W), rw = L * vp.scale, rh = W * vp.scale;
    ctx.fillStyle = "#fbf8f1";
    ctx.fillRect(x0, y0, rw, rh);
    // Subtle 500mm vertical ruler lines
    ctx.strokeStyle = "rgba(148,132,108,0.22)";
    ctx.lineWidth = 1;
    const step = L >= 3000 ? 500 : 250;
    ctx.font = "10px Consolas, monospace";
    ctx.fillStyle = "#64748b";
    for (let x = step; x < L; x += step) {
      const sx = vp.toX(x);
      ctx.beginPath(); ctx.moveTo(sx, y0); ctx.lineTo(sx, y0 + rh); ctx.stroke();
      ctx.fillText(`${x}`, sx - 12, y0 + rh + 12);
    }
    ctx.strokeStyle = "#334155";
    ctx.lineWidth = 1.6;
    ctx.strokeRect(x0, y0, rw, rh);
    ctx.fillText(`0`, x0, y0 + rh + 12);
    ctx.fillText(`${Math.round(L)} mm`, x0 + rw - 38, y0 + rh + 12);
    ctx.fillText(`${Math.round(W)} mm`, Math.max(4, x0 - 44), y0 + 10);
  }

  function tiltColor(deg) {
    if (deg <= 0.15) return "#10b981"; // pure 0/90/180/270
    if (deg <= 4.0) return "#38bdf8";  // gentle micro-tilt
    if (deg <= 8.05) return "#f59e0b"; // near 8deg cap
    return "#f43f5e";                  // > 8deg (diagonal fallback)
  }

  function pointInPoly(px, py, pts) {
    let inside = false;
    for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
      const xi = pts[i][0], yi = pts[i][1], xj = pts[j][0], yj = pts[j][1];
      if (((yi > py) !== (yj > py)) && px < ((xj - xi) * (py - yi)) / (yj - yi + 1e-12) + xi) inside = !inside;
    }
    return inside;
  }

  // ---------------------------------------------------------------- Stage Callouts (Plain Vietnamese)
  const STAGE_CALLOUTS = {
    1: {
      badge: "BƯỚC 1 / 5 · ĐO & BỌC KHUNG TỪNG MẢNH",
      render: (d) => {
        const m = d.viz.meta;
        const nCurved = d.viz.types.filter((t) => !t.circle && t.convexity < 0.60).length;
        return `<strong>Chuẩn bị hình dáng để máy xếp siêu nhanh mà không cắt lẹm:</strong> Máy tự bọc gọn viền ngoài của từng mảnh vải và xếp các <strong>vòng tròn đo va chạm</strong> vào bên trong (chỉ cần 2 vòng tròn chạm nhau là phát hiện ngay). AI gợi ý sẵn chiều xoay tiết kiệm nhất và phát hiện bộ rập này có <strong>${nCurved} loại dải cong sâu</strong> cần gom cụm ở Bước 2.`;
      },
    },
    2: {
      badge: "BƯỚC 2 / 5 · XẾP CHỒNG KIỂU 'THÌA' & GHÉP CẶP",
      render: (d) => {
        const m = d.viz.meta;
        const comps = d.viz.composites || [];
        const spoons = comps.filter((c) => c.is_spoon);
        const maxJump = comps.reduce((best, c) => Math.max(best, (c.box_fill_after - c.box_fill_before) * 100), 0);
        return `<strong>Gom những mảnh cong tốn chỗ thành cụm gọn đặc:</strong> Máy tự tạo ra <strong>${comps.length} cụm ghép sẵn</strong> (gồm <strong>${spoons.length} chồng dải cong kiểu "xếp thìa"</strong>) giúp độ đầy khung tăng thêm tới <strong>+${maxJump.toFixed(1)}%</strong> mà vẫn giữ thẳng thớ vải ≤ ${m.max_tilt_cap || 8}°. Hãy bấm <strong>▶ Xem Hoạt Ảnh Xếp Thìa</strong> để thấy các mảnh tự trượt khít vào nhau!`;
      },
    },
    3: {
      badge: "BƯỚC 3 / 5 · ĐÓNG KHỐI ĐAN RĂNG LƯỢC LIÊN TIẾP",
      render: (d) => {
        const sb = d.viz.stage_b_tiles || [];
        const pTiles = sb.filter((t) => t.periodic);
        const bestP = pTiles.slice().sort((a, b) => b.density - a.density)[0];
        const extra = bestP ? ` Khối đẹp nhất chứa <strong>${bestP.k} bộ chỉ dài ${bestP.len.toFixed(0)} mm (kín ${(bestP.density * 100).toFixed(1)}% vải)</strong>.` : "";
        return `<strong>Xếp sao cho đuôi khối trước ăn khớp vào đầu khối sau:</strong> Những mảnh tô <strong>màu vàng</strong> nhô qua vạch đỏ bên phải sẽ chui gọn vào khoảng trống của khối kế tiếp (màu xanh mờ). Bấm <strong>▶ Xem Hoạt Ảnh Khớp Nối</strong> để thấy hai khối tự trượt vào khớp răng lược!${extra}`;
      },
    },
    4: {
      badge: "BƯỚC 4 / 5 · TRẢI LÊN CUỘN VẢI 6 MÉT & SO SÁNH",
      render: (d) => {
        const m = d.viz.meta;
        const ev = d.trace.total_evals || 0;
        return `<strong>Xếp kín cuộn vải 6m × 1.5m và đẩy-nén từng milimét:</strong> Máy lặp <strong>${m.periodic_copies} khối đan răng lược</strong> được <strong>${m.n_assembled} bộ</strong>, rồi cho 4 luồng tiếp tục dịch chỉnh toàn tấm${ev > 0 ? ` (thử <strong>${(ev / 1e6).toFixed(1)} triệu</strong> vị trí)` : ""} để chốt <strong>${m.n_final} bộ hoàn chỉnh</strong>. Bấm <strong>▶ Xem Máy Xếp Từng Bộ</strong> hoặc xem ảnh đối chứng ngay bên dưới!`;
      },
    },
    5: {
      badge: "BƯỚC 5 / 5 · KÍNH LÚP SOI KHE CẮT 1 MM",
      render: (d) => {
        const a = d.audit;
        return `<strong>Kiểm chứng bằng mắt thường ở độ phóng đại tới 120 lần:</strong> Chọn bất kỳ vị trí sát nhau nào bên trái để phóng đại ngay tại mép 2 mảnh vải. Kết quả kiểm tra độc lập: <strong>${a.valid ? "ĐẠT 100% — 0 LỖI" : "CÓ LỖI"}</strong>, khe hẹp nhất <strong>${a.min_gap_mm != null ? a.min_gap_mm.toFixed(4) : "—"} mm ≥ 1.0000 mm</strong>, độ lệch thớ vải tối đa <strong>${a.max_tilt_deg.toFixed(2)}°</strong>.`;
      },
    },
  };

  // ---------------------------------------------------------------- Render All Main Views
  function renderMainAll() {
    const d = state.data;
    if (!d) return;
    const m = d.viz.meta;
    const a = d.audit;

    // Hero KPIs (plain Vietnamese)
    $("kpiN").textContent = a.n;
    $("kpiUb").textContent = `/ ${m.n_ub} tối đa`;
    const ubPct = m.n_ub > 0 ? (100 * a.n / m.n_ub).toFixed(1) : "0.0";
    $("kpiUbPct").textContent = `Đạt ${ubPct}% giới hạn lý thuyết (có tính khe 1 mm)`;

    $("kpiUtil").textContent = `${(a.utilization * 100).toFixed(2)}%`;
    $("kpiWa").textContent = `Vải dùng ${a.used_m2.toFixed(2)}/${a.sheet_m2.toFixed(1)} m² · Vải thừa ${a.wa_m2.toFixed(2)} m²`;

    $("kpiGap").textContent = a.min_gap_mm != null ? `${a.min_gap_mm.toFixed(4)} mm` : "—";
    $("kpiTilt").textContent = `Độ lệch thớ vải max: ${a.max_tilt_deg.toFixed(2)}° (${m.max_tilt_cap >= 45 ? "xoay tự do" : "chuẩn ≤ " + m.max_tilt_cap + "°"})`;

    $("kpiConfig").textContent = `${d.wall_s.toFixed(1)} giây`;
    const spoonsCnt = (d.viz.composites || []).filter((c) => c.is_spoon).length;
    $("kpiArch").textContent = `${m.has_spoon ? spoonsCnt + " chồng thìa · " : ""}${m.periodic_copies} khối đan răng lược`;

    const vCard = $("kpiVerifyCard");
    if (a.valid) {
      vCard.classList.add("pass-ok");
      $("kpiVerify").textContent = "✓ ĐẠT CHUẨN";
      $("kpiVerify").style.color = "#34d399";
    } else {
      vCard.classList.remove("pass-ok");
      $("kpiVerify").textContent = `✗ CÓ ${a.errors.length} LỖI`;
      $("kpiVerify").style.color = "#fb7185";
    }
    $("kpiProcrustes").textContent = `Sai lệch hình dáng: ${a.max_procrustes_err.toExponential(1)} mm (≈ 0)`;

    // Pipeline badges
    $("pipeMeta1").textContent = `${d.viz.types.length} loại mảnh · Giới hạn ${m.n_ub} bộ`;
    $("pipeMeta2").textContent = `${d.viz.composites.length} cụm (${spoonsCnt} chồng thìa)`;
    const pCount = (d.viz.stage_b_tiles || []).filter((t) => t.periodic).length;
    $("pipeMeta3").textContent = `${pCount} khối đan răng lược`;
    $("pipeMeta4").textContent = `Chốt ${m.n_final} bộ trên cuộn 6m`;
    $("pipeMeta5").textContent = a.min_gap_mm != null ? `Khe ${a.min_gap_mm.toFixed(4)} mm · ${a.valid ? "ĐẠT" : "LỖI"}` : "Kiểm tra";

    // Default smart selections when new dataset loads
    if (state.s1SelectedType >= d.viz.types.length) state.s1SelectedType = 0;
    if (state.s2SelectedComp >= d.viz.composites.length) state.s2SelectedComp = 0;

    updateCallout();
    renderStage1();
    renderStage2();
    renderStage3();
    renderStage4();
    renderStage5();
  }

  function updateCallout() {
    if (!state.data) return;
    const cfg = STAGE_CALLOUTS[state.activeStage];
    $("calloutBadge").textContent = cfg.badge;
    $("calloutText").innerHTML = cfg.render(state.data);
  }

  function setStage(stageNum) {
    state.activeStage = Math.max(1, Math.min(5, stageNum));
    document.querySelectorAll(".pipe-node").forEach((el) => {
      el.classList.toggle("active", Number(el.dataset.stage) === state.activeStage);
    });
    document.querySelectorAll(".stage-panel").forEach((el) => {
      el.classList.toggle("active", el.id === `stagePanel${state.activeStage}`);
    });
    updateCallout();
    // Redraw active canvas cleanly after display:flex takes effect
    requestAnimationFrame(() => {
      if (state.activeStage === 1) drawStage1Canvas();
      else if (state.activeStage === 2) drawStage2Canvas();
      else if (state.activeStage === 3) drawStage3Canvas();
      else if (state.activeStage === 4) {
        drawStage4Canvas();
        drawConvergenceChart();
        if (state.abData) {
          drawMiniLayout($("abCanvasA"), state.abData.a);
          drawMiniLayout($("abCanvasB"), state.abData.b);
        }
      }
      else if (state.activeStage === 5) { drawLoupeCanvas(); drawMinimapCanvas(); }
    });
  }

  // ---------------------------------------------------------------- STAGE 1: GEOMETRY & LIGHTGBM
  function renderStage1() {
    const d = state.data;
    const types = d.viz.types;
    $("s1TypeCount").textContent = types.length;

    // Auto-pick most interesting concave piece on first render
    const list = $("s1PieceList");
    list.innerHTML = "";
    types.forEach((t, idx) => {
      const isCurved = !t.circle && t.convexity < 0.60;
      const item = document.createElement("div");
      item.className = `list-item ${idx === state.s1SelectedType ? "active" : ""}`;
      const pAlong = ((t.rot_w[0] + t.rot_w[2]) * 100).toFixed(0);
      item.innerHTML = `
        <div class="list-item-top">
          <span><span class="swatch" style="background:${colorFor(idx)};margin-right:6px"></span>${t.id} <span class="muted">×${t.qty}</span></span>
          ${isCurved ? '<span class="mini-badge curved">Dải cong</span>' : (t.circle ? '<span class="mini-badge periodic">Tròn</span>' : `<span class="mini-badge ok">conv ${(t.convexity*100).toFixed(0)}%</span>`)}
        </div>
        <div class="list-item-sub mono">
          <span>${t.circle ? `R=${t.radius.toFixed(1)}mm` : `${t.orig_local.length}→${t.search.length} đỉnh`}</span>
          <span>${t.poles.length} cực · P(0/180)=${pAlong}%</span>
        </div>
      `;
      item.onclick = () => {
        state.s1SelectedType = idx;
        renderStage1();
      };
      list.appendChild(item);
    });

    const t = types[state.s1SelectedType] || types[0];
    const m = d.viz.meta;
    const areaOverhead = t.area > 0 ? ((t.search_area / t.area - 1) * 100) : 0;
    const p0 = (t.rot_w[0] * 100).toFixed(1);
    const p90 = (t.rot_w[1] * 100).toFixed(1);
    const p180 = (t.rot_w[2] * 100).toFixed(1);
    const p270 = (t.rot_w[3] * 100).toFixed(1);

    $("s1MlBox").innerHTML = `
      <div class="metric-box">
        <h4>Hồ sơ mảnh: ${t.id}</h4>
        <div class="kv-row"><span>Số mảnh trong 1 bộ</span><strong class="mono">${t.qty} mảnh</strong></div>
        <div class="kv-row"><span>Diện tích vải thật</span><strong class="mono">${(t.area/100).toFixed(1)} cm²</strong></div>
        <div class="kv-row"><span>Làm gọn viền ngoài</span><strong class="mono">${t.circle ? "Hình tròn nguyên bản" : `${t.orig_local.length} → ${t.search.length} điểm (+${areaOverhead.toFixed(2)}% bọc an toàn)`}</strong></div>
        <div class="kv-row"><span>Số vòng tròn đo va chạm</span><strong class="mono">${t.poles.length} vòng tròn</strong></div>
        <div class="kv-row"><span>Độ đầy khung chữ nhật</span><strong class="mono">${(t.box_fill*100).toFixed(1)}% ${t.convexity < 0.60 && !t.circle ? "(Rất cong — cần xếp thìa!)" : ""}</strong></div>
      </div>

      <div class="metric-box">
        <h4>AI gợi ý chiều xoay mảnh này (${m.ml ? "ĐANG BẬT" : "ĐANG TẮT"})</h4>
        <div class="bar-row"><div class="bar-row-head"><span>Xoay dọc 0°</span><span class="mono">${p0}%</span></div><div class="bar-track"><div class="bar-fill" style="width:${p0}%"></div></div></div>
        <div class="bar-row"><div class="bar-row-head"><span>Xoay ngang 90°</span><span class="mono">${p90}%</span></div><div class="bar-track"><div class="bar-fill amber" style="width:${p90}%"></div></div></div>
        <div class="bar-row"><div class="bar-row-head"><span>Đảo dọc 180°</span><span class="mono">${p180}%</span></div><div class="bar-track"><div class="bar-fill" style="width:${p180}%"></div></div></div>
        <div class="bar-row"><div class="bar-row-head"><span>Đảo ngang 270°</span><span class="mono">${p270}%</span></div><div class="bar-track"><div class="bar-fill amber" style="width:${p270}%"></div></div></div>
      </div>

      <div class="metric-box">
        <h4>Giới hạn diện tích vật lý của cuộn vải</h4>
        <div class="kv-row"><span>Chế độ tìm kiếm AI chọn</span><strong class="mono" style="color:#34d399">${m.config.toUpperCase()}</strong></div>
        <div class="kv-row"><span>Tối đa nếu không tính khe 1 mm</span><strong class="mono">${m.n_ub_area} bộ</strong></div>
        <div class="kv-row"><span>Tối đa có tính khe cắt 1 mm</span><strong class="mono">${m.n_ub} bộ</strong></div>
      </div>
    `;
    drawStage1Canvas();
  }

  function drawStage1Canvas() {
    if (!state.data) return;
    const t = state.data.viz.types[state.s1SelectedType];
    if (!t) return;
    $("s1CanvasTitle").textContent = `Soi mảnh ${t.id} (${t.circle ? "Hình tròn" : `${t.orig_local.length} → ${t.search.length} đỉnh, ${t.poles.length} cực`})`;
    const { ctx, w, h } = setupCanvas($("canvasStage1"));
    const pts = t.circle ? [[-t.radius, -t.radius], [t.radius, t.radius]] : (t.search.length ? t.search : t.orig_local);
    const [x0, y0, x1, y1] = polyBounds(pts);
    const padX = Math.max(10, (x1 - x0) * 0.14);
    const padY = Math.max(10, (y1 - y0) * 0.14);
    const vp = makeViewport(w, h, x0 - padX, y0 - padY, x1 + padX, y1 + padY, 26);

    // Axis crosshairs at centroid (0,0)
    ctx.strokeStyle = "rgba(100,116,139,0.28)";
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(vp.toX(x0 - padX), vp.toY(0)); ctx.lineTo(vp.toX(x1 + padX), vp.toY(0)); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(vp.toX(0), vp.toY(y0 - padY)); ctx.lineTo(vp.toX(0), vp.toY(y1 + padY)); ctx.stroke();

    if ($("s1ShowBox").checked) {
      ctx.strokeStyle = "#64748b"; ctx.lineWidth = 1.2; ctx.setLineDash([4, 4]);
      ctx.strokeRect(vp.toX(x0), vp.toY(y1), (x1 - x0) * vp.scale, (y1 - y0) * vp.scale);
      ctx.setLineDash([]);
      ctx.fillStyle = "#475569"; ctx.font = "11px Consolas, monospace";
      ctx.fillText(`${(x1 - x0).toFixed(1)} × ${(y1 - y0).toFixed(1)} mm`, vp.toX(x0), vp.toY(y1) - 6);
    }

    if ($("s1ShowOrig").checked) {
      const col = colorFor(state.s1SelectedType);
      if (t.circle) drawCircleWorld(ctx, vp, 0, 0, t.radius, hexAlpha(col, 0.28), col, 2);
      else drawPoly(ctx, vp, t.orig_local, hexAlpha(col, 0.28), col, 2);
    }

    if ($("s1ShowSearch").checked && !t.circle && t.search.length) {
      drawPoly(ctx, vp, t.search, null, "#d97706", 2.2, [6, 4]);
      // Draw search vertices dots
      ctx.fillStyle = "#d97706";
      for (const [vx, vy] of t.search) {
        ctx.beginPath(); ctx.arc(vp.toX(vx), vp.toY(vy), 2.8, 0, Math.PI * 2); ctx.fill();
      }
    }

    if ($("s1ShowPoles").checked) {
      drawPolesWorld(ctx, vp, t.poles, 0, 0, 0);
    }
  }

  // ---------------------------------------------------------------- STAGE 2: KEYHOLE & SPOON V2
  function renderStage2() {
    const d = state.data;
    const comps = d.viz.composites || [];
    $("s2CompCount").textContent = comps.length;
    const spoonCnt = comps.filter((c) => c.is_spoon).length;
    $("s2SpoonBadge").textContent = spoonCnt > 0 ? `${spoonCnt} Spoon v2` : (comps.length ? "Keyhole ±8°" : "Không ghép");

    const list = $("s2CompList");
    list.innerHTML = "";
    if (!comps.length) {
      list.innerHTML = `<div class="empty-hint">Bài toán này không sinh khối ghép (hoặc mô-đun Keyhole/Spoon đang tắt).</div>`;
      $("s2InsightBox").innerHTML = `<div class="empty-hint">Không có khối ghép để phân tích.</div>`;
      drawStage2Canvas();
      return;
    }

    // Sort display order: spoons with highest gain first
    const indexed = comps.map((c, i) => ({ c, i })).sort((a, b) => (b.c.is_spoon - a.c.is_spoon) || (b.c.box_fill_after - b.c.box_fill_before) - (a.c.box_fill_after - a.c.box_fill_before));
    if (!indexed.some((x) => x.i === state.s2SelectedComp)) state.s2SelectedComp = indexed[0].i;

    indexed.forEach(({ c, i }) => {
      const jump = (c.box_fill_after - c.box_fill_before) * 100;
      const el = document.createElement("div");
      el.className = `list-item ${i === state.s2SelectedComp ? "active" : ""}`;
      el.innerHTML = `
        <div class="list-item-top">
          <span>Khối #${i + 1} (${c.n_parts} mảnh)</span>
          ${c.is_spoon ? '<span class="mini-badge spoon">SPOON v2</span>' : '<span class="mini-badge pair">KEYHOLE ±8°</span>'}
        </div>
        <div class="list-item-sub mono">
          <span>fill ${(c.box_fill_before*100).toFixed(1)}% → <strong>${(c.box_fill_after*100).toFixed(1)}%</strong></span>
          <span style="color:#34d399">+${jump.toFixed(1)} pp</span>
        </div>
      `;
      el.onclick = () => { state.s2SelectedComp = i; renderStage2(); };
      list.appendChild(el);
    });

    const c = comps[state.s2SelectedComp];
    const bf0 = (c.box_fill_before * 100).toFixed(1);
    const bf1 = (c.box_fill_after * 100).toFixed(1);
    const jump = ((c.box_fill_after - c.box_fill_before) * 100).toFixed(1);
    const partCounts = {};
    c.parts.forEach((p) => {
      const id = d.viz.types[p[0]].id;
      partCounts[id] = (partCounts[id] || 0) + 1;
    });
    const partSummary = Object.entries(partCounts).map(([k, v]) => `${k}×${v}`).join(", ");
    const maxPartTilt = Math.max(...c.parts.map((p) => p[4]));
    const naiveVerts = c.parts.reduce((s, p) => s + (d.viz.types[p[0]].orig_local.length || 16), 0);

    $("s2InsightBox").innerHTML = `
      <div class="metric-box">
        <h4>So sánh độ gọn trước &amp; sau khi ghép cụm</h4>
        <div class="bar-row"><div class="bar-row-head"><span>Để rời từng mảnh</span><span class="mono">${bf0}% diện tích khung</span></div><div class="bar-track"><div class="bar-fill amber" style="width:${bf0}%"></div></div></div>
        <div class="bar-row"><div class="bar-row-head"><span>Sau khi xếp chồng vào nhau</span><span class="mono" style="color:#34d399">${bf1}% (+${jump}%)</span></div><div class="bar-track"><div class="bar-fill emerald" style="width:${bf1}%"></div></div></div>
      </div>

      <div class="metric-box">
        <h4>Chi tiết cụm ghép #${state.s2SelectedComp + 1}</h4>
        <div class="kv-row"><span>Kiểu ghép</span><strong style="color:${c.is_spoon ? '#fbbf24' : '#818cf8'}">${c.is_spoon ? "Xếp chồng kiểu 'Thìa' song song" : "Ghép cặp khít (nghiêng nhẹ ≤ 8°)"}</strong></div>
        <div class="kv-row"><span>Gồm các mảnh</span><strong class="mono">${partSummary}</strong></div>
        <div class="kv-row"><span>Làm gọn viền ngoài cụm</span><strong class="mono">${naiveVerts} điểm → chỉ còn ${c.outline.length} điểm</strong></div>
        <div class="kv-row"><span>Độ lệch thớ vải lớn nhất</span><strong class="mono">${maxPartTilt.toFixed(2)}° (an toàn ≤ ${d.viz.meta.max_tilt_cap}°)</strong></div>
      </div>

      <div class="metric-box">
        <h4>Cách máy dùng cụm ghép này</h4>
        <div style="font-size:12px;color:#cbd5e1">
          ${d.viz.meta.has_spoon
            ? "Khi thấy bộ rập có dải cong, máy dành <strong>3 trong 4 luồng</strong> để xếp ngay bằng các chồng 'thìa' này cho nhanh gọn, sau đó tự <strong>tháo rời về từng mảnh lẻ</strong> ở cuối bước để tinh chỉnh khe hở chặt hơn nữa."
            : "Máy chạy song song nửa số luồng xếp bằng cụm ghép sẵn và nửa số luồng xếp từng mảnh lẻ, rồi tự chọn phương án tiết kiệm vải nhất."}
        </div>
      </div>
    `;
    drawStage2Canvas();
  }

  function animateStage2() {
    if (state.anim2Raf) cancelAnimationFrame(state.anim2Raf);
    const t0 = performance.now();
    const dur = 1600;
    const step = (now) => {
      const u = Math.min(1, (now - t0) / dur);
      // Smooth easeOutCubic
      state.anim2Progress = 1 - Math.pow(1 - u, 3);
      drawStage2Canvas();
      if (u < 1) state.anim2Raf = requestAnimationFrame(step);
      else { state.anim2Progress = null; state.anim2Raf = null; drawStage2Canvas(); }
    };
    state.anim2Raf = requestAnimationFrame(step);
  }

  function drawStage2Canvas() {
    const { ctx, w, h } = setupCanvas($("canvasStage2"));
    if (!state.data || !state.data.viz.composites.length) return;
    const c = state.data.viz.composites[state.s2SelectedComp];
    if (!c) return;
    const prog = state.anim2Progress == null ? 1.0 : state.anim2Progress;
    const spread = 1.0 - prog;
    $("s2CanvasTitle").textContent = `${c.is_spoon ? "Chồng 'Xếp Thìa'" : "Cặp Ghép Khít"} #${state.s2SelectedComp + 1} · ${c.n_parts} mảnh · Độ đầy ${(c.box_fill_after*100).toFixed(1)}%`;

    const [x0, y0, x1, y1] = polyBounds(c.outline);
    const spanX = Math.max(20, x1 - x0), spanY = Math.max(20, y1 - y0);
    const padX = Math.max(16, spanX * (0.18 + 0.35 * spread));
    const padY = Math.max(16, spanY * (0.18 + 0.45 * spread));
    const vp = makeViewport(w, h, x0 - padX, y0 - padY, x1 + padX, y1 + padY, 26);

    const cxMid = (x0 + x1) * 0.5, cyMid = (y0 + y1) * 0.5;

    if ($("s2ShowBox").checked && prog > 0.7) {
      ctx.save();
      ctx.globalAlpha = (prog - 0.7) / 0.3;
      ctx.strokeStyle = "#64748b"; ctx.lineWidth = 1.3; ctx.setLineDash([4, 4]);
      ctx.strokeRect(vp.toX(x0), vp.toY(y1), (x1 - x0) * vp.scale, (y1 - y0) * vp.scale);
      ctx.setLineDash([]);
      ctx.fillStyle = "#475569"; ctx.font = "11px Consolas, monospace";
      ctx.fillText(`Khung gọn: ${(x1 - x0).toFixed(0)} × ${(y1 - y0).toFixed(0)} mm (đầy ${(c.box_fill_after*100).toFixed(1)}%)`, vp.toX(x0), vp.toY(y1) - 6);
      ctx.restore();
    }

    if ($("s2ShowParts").checked) {
      const n = c.parts.length;
      c.parts.forEach((p, idx) => {
        const [tidx, px, py, th, tilt] = p;
        const pt = state.data.viz.types[tidx];
        const col = colorFor(idx);
        // During animation, spread pieces outward radially/vertically from center and slide them smoothly in!
        const offsetFrac = (idx - (n - 1) * 0.5) / Math.max(1, n - 1);
        const dxAnim = spread * ((px - cxMid) * 0.9 + offsetFrac * spanX * 0.35);
        const dyAnim = spread * ((py - cyMid) * 1.1 + offsetFrac * spanY * 0.65);
        const curX = px + dxAnim, curY = py + dyAnim;
        if (pt.circle) {
          drawCircleWorld(ctx, vp, curX, curY, pt.radius, hexAlpha(col, 0.48), col, 1.8);
        } else {
          const wpts = transformPoly(pt.orig_local, curX, curY, th);
          drawPoly(ctx, vp, wpts, hexAlpha(col, 0.45), col, 1.7);
        }
        ctx.fillStyle = "#0f172a"; ctx.font = "bold 10.5px Consolas, monospace";
        ctx.fillText(`#${idx + 1} (${tilt.toFixed(1)}°)`, vp.toX(curX) - 22, vp.toY(curY) + 4);
      });
    }

    if ($("s2ShowEnv").checked && c.outline.length && prog > 0.65) {
      ctx.save();
      ctx.globalAlpha = (prog - 0.65) / 0.35;
      drawPoly(ctx, vp, c.outline, null, "#e11d48", 2.3, [7, 4]);
      ctx.restore();
    }
    if ($("s2ShowPoles").checked && prog > 0.9) {
      drawPolesWorld(ctx, vp, c.poles, 0, 0, 0);
    }
  }

  // ---------------------------------------------------------------- STAGE 3: PERIODIC ±P TILING
  function getAllTiles() {
    const d = state.data;
    if (!d) return [];
    const out = [];
    (d.viz.stage_b_tiles || []).forEach((t, i) => out.push({ ...t, stage: "B", key: `B_${i}` }));
    (d.viz.stage_a_tiles || []).forEach((t, i) => out.push({ ...t, stage: "A", key: `A_${i}` }));
    return out;
  }

  function renderStage3() {
    const tiles = getAllTiles();
    const list = $("s3TileList");
    list.innerHTML = "";
    if (!tiles.length) {
      list.innerHTML = `<div class="empty-hint">Không có khối Tile nào (tile_frac=0 hoặc n_ub &lt; 2).</div>`;
      drawStage3Canvas();
      return;
    }

    // Default to densest periodic Stage B tile
    if (!tiles.some((t) => t.key === state.s3SelectedTileKey)) {
      const best = tiles.slice().sort((a, b) => (b.periodic - a.periodic) || (b.stage === "B") - (a.stage === "B") || (b.density - a.density))[0];
      state.s3SelectedTileKey = best.key;
    }

    tiles.forEach((t) => {
      const el = document.createElement("div");
      el.className = `list-item ${t.key === state.s3SelectedTileKey ? "active" : ""}`;
      el.innerHTML = `
        <div class="list-item-top">
          <span>Khối ${t.k} bộ (${t.stage === "B" ? "Đã tinh chỉnh" : "Bản nháp"})</span>
          <div>
            ${t.periodic ? '<span class="mini-badge periodic">ĐAN RĂNG LƯỢC</span>' : '<span class="mini-badge ok">VÁCH THẲNG</span>'}
            ${t.paired ? '<span class="mini-badge spoon">XẾP THÌA</span>' : ''}
          </div>
        </div>
        <div class="list-item-sub mono">
          <span>Dài <strong>${t.len.toFixed(0)} mm</strong></span>
          <span>Kín <strong>${(t.density * 100).toFixed(1)}% vải</strong></span>
        </div>
      `;
      el.onclick = () => { state.s3SelectedTileKey = t.key; renderStage3(); };
      list.appendChild(el);
    });
    drawStage3Canvas();
  }

  function animateStage3() {
    if (state.anim3Raf) cancelAnimationFrame(state.anim3Raf);
    $("s3ShowGhost").checked = true;
    const t0 = performance.now();
    const dur = 1600;
    const step = (now) => {
      const u = Math.min(1, (now - t0) / dur);
      state.anim3Progress = 1 - Math.pow(1 - u, 3);
      drawStage3Canvas();
      if (u < 1) state.anim3Raf = requestAnimationFrame(step);
      else { state.anim3Progress = null; state.anim3Raf = null; drawStage3Canvas(); }
    };
    state.anim3Raf = requestAnimationFrame(step);
  }

  function drawStage3Canvas() {
    const { ctx, w, h } = setupCanvas($("canvasStage3"));
    if (!state.data) return;
    const tiles = getAllTiles();
    const tile = tiles.find((t) => t.key === state.s3SelectedTileKey) || tiles[0];
    if (!tile) return;

    const L = state.data.viz.meta.L, W = state.data.viz.meta.W;
    const P = tile.len;
    const prog = state.anim3Progress == null ? 1.0 : state.anim3Progress;
    const extraSlide = (1.0 - prog) * P * 0.28;
    const showGhost = $("s3ShowGhost").checked && tile.periodic;
    const xMin = showGhost ? -0.38 * P - extraSlide : -20;
    const xMax = showGhost ? 1.40 * P + extraSlide : P + 20;
    const vp = makeViewport(w, h, xMin, -25, xMax, W + 25, 22);

    $("s3CanvasTitle").textContent = `Khối ${tile.k} bộ (${tile.periodic ? "Đan răng lược liên tiếp" : "Vách thẳng"}) · Dài ${P.toFixed(0)} mm · Kín ${(tile.density*100).toFixed(1)}%`;
    const estCopies = Math.floor(L / P);
    $("s3TileFormula").textContent = `Lặp trên cuộn 6m: ${estCopies} khối × ${tile.k} bộ = ${estCopies * tile.k} bộ`;

    // Sheet horizontal rails [y=0..W]
    ctx.fillStyle = "#fbf8f1";
    ctx.fillRect(vp.toX(xMin), vp.toY(W), (xMax - xMin) * vp.scale, W * vp.scale);
    ctx.fillStyle = "rgba(16, 185, 129, 0.05)";
    ctx.fillRect(vp.toX(0), vp.toY(W), P * vp.scale, W * vp.scale);
    ctx.strokeStyle = "#334155"; ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(vp.toX(xMin), vp.toY(0)); ctx.lineTo(vp.toX(xMax), vp.toY(0));
    ctx.moveTo(vp.toX(xMin), vp.toY(W)); ctx.lineTo(vp.toX(xMax), vp.toY(W));
    ctx.stroke();

    const drawTileCopy = (dx, isGhost) => {
      tile.items.forEach((it) => {
        const [tidx, ix, iy, th, tilt] = it;
        const pt = state.data.viz.types[tidx];
        const col = colorFor(tidx);
        const cx = ix + dx;
        if (pt.circle) {
          drawCircleWorld(ctx, vp, cx, iy, pt.radius, isGhost ? "rgba(14,165,233,0.16)" : hexAlpha(col, 0.55), isGhost ? "#0284c7" : "#1e293b", isGhost ? 1.1 : 1.1, isGhost ? [4, 3] : null);
        } else {
          const pts = transformPoly(pt.orig_local, cx, iy, th);
          const bb = polyBounds(pts);
          const crosses = !isGhost && tile.periodic && (bb[2] > P - 0.5);
          drawPoly(
            ctx, vp, pts,
            isGhost ? "rgba(14,165,233,0.18)" : (crosses ? hexAlpha("#f59e0b", 0.68) : hexAlpha(col, 0.56)),
            isGhost ? "#0284c7" : (crosses ? "#b91c1c" : "#1e293b"),
            crosses ? 2.1 : 1.0,
            isGhost ? [4, 3] : null
          );
        }
        if (!isGhost && $("s3ShowPoles").checked) drawPolesWorld(ctx, vp, pt.poles, cx, iy, th);
        if (!isGhost && $("s3ShowTilt").checked && !pt.circle) {
          ctx.fillStyle = "#0f172a"; ctx.font = "9.5px Consolas, monospace";
          ctx.fillText(`${tilt.toFixed(1)}°`, vp.toX(cx) - 10, vp.toY(iy) + 3);
        }
      });
    };

    if (showGhost) {
      drawTileCopy(-P - extraSlide, true);
      drawTileCopy(+P + extraSlide, true);
    }
    drawTileCopy(0, false);

    // Period seam walls x=0 and x=P
    [0, P].forEach((sxVal, idx) => {
      const sx = vp.toX(sxVal);
      ctx.strokeStyle = "#e11d48"; ctx.lineWidth = 2.2; ctx.setLineDash([7, 4]);
      ctx.beginPath(); ctx.moveTo(sx, vp.toY(W) - 14); ctx.lineTo(sx, vp.toY(0) + 14); ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = "#e11d48"; ctx.font = "bold 11px Consolas, monospace";
      ctx.fillText(idx === 0 ? "Đầu khối (0)" : `Vạch khớp (${P.toFixed(0)} mm)`, sx - (idx === 0 ? 28 : 48), vp.toY(W) - 18);
    });
  }

  // ---------------------------------------------------------------- STAGE 4: FULL SHEET + CONVERGENCE + A/B
  function renderStage4() {
    const d = state.data;
    if (!d) return;
    const ev = d.trace.total_evals || 0;
    const mv = d.trace.total_moves || 0;
    $("s4EvalsBadge").textContent = ev > 0 ? `Đã thử ${(ev / 1e6).toFixed(2)} triệu vị trí · ${d.trace.shrink_total} lần nén` : `${d.trace.shrink_total} lần nén ngắn khối`;

    // Friendly summary instead of raw worker counters
    const wEl = $("s4WorkerTable");
    const workers = d.trace.workers || [];
    if (workers.length) {
      const okShrinks = (d.trace.shrink || []).filter((e) => e.ok).length;
      wEl.innerHTML = `
        <div class="metric-box" style="margin:0">
          <div class="kv-row"><span>Số luồng CPU cùng tìm song song</span><strong class="mono">${workers.length} luồng</strong></div>
          <div class="kv-row"><span>Tổng số vị trí đặt mảnh đã kiểm tra</span><strong class="mono" style="color:#38bdf8">${ev.toLocaleString()} lần</strong></div>
          <div class="kv-row"><span>Số lần đẩy mảnh thành công</span><strong class="mono">${mv.toLocaleString()} bước (nén ngắn ${okShrinks} lần)</strong></div>
        </div>
      `;
    } else {
      wEl.innerHTML = `<div class="muted" style="font-size:12px;padding:6px">Đã xếp hoàn chỉnh <strong>${d.viz.meta.n_final}/${d.viz.meta.n_ub} bộ</strong> từ ${d.viz.meta.periodic_copies} khối đan răng lược!</div>`;
    }
    drawStage4Canvas();
    drawConvergenceChart();
  }

  function animateStage4Replay() {
    if (!state.data) return;
    if (state.anim4Raf) cancelAnimationFrame(state.anim4Raf);
    state.s4PhaseView = "final";
    $("s4PhaseSeg").querySelectorAll(".seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.view === "final"));
    const maxSet = Math.max(1, state.data.audit.n || 1);
    const t0 = performance.now();
    const dur = Math.min(3500, Math.max(1500, maxSet * 130));
    const step = (now) => {
      const u = Math.min(1, (now - t0) / dur);
      state.anim4LimitSet = Math.max(1, Math.ceil(u * maxSet));
      drawStage4Canvas();
      if (u < 1) state.anim4Raf = requestAnimationFrame(step);
      else { state.anim4LimitSet = null; state.anim4Raf = null; drawStage4Canvas(); }
    };
    state.anim4Raf = requestAnimationFrame(step);
  }

  function getStage4Viewport(w, h) {
    const m = state.data.viz.meta;
    const base = makeViewport(w, h, 0, 0, m.L, m.W, 24);
    const scale = base.scale * state.s4Cam.zoom;
    const ox = base.ox + state.s4Cam.panX;
    const oy = base.oy + state.s4Cam.panY;
    return {
      scale, ox, oy, x0: 0, y0: 0, x1: m.L, y1: m.W,
      toX: (wx) => ox + wx * scale,
      toY: (wy) => oy + (m.W - wy) * scale,
      fromX: (sx) => (sx - ox) / scale,
      fromY: (sy) => m.W - (sy - oy) / scale,
    };
  }

  function drawStage4Canvas() {
    if (!state.data) return;
    const { ctx, w, h } = setupCanvas($("canvasStage4"));
    const m = state.data.viz.meta;
    const types = state.data.viz.types;
    const vp = getStage4Viewport(w, h);
    drawSheetFrame(ctx, vp, m.L, m.W);

    const isFinal = state.s4PhaseView === "final";
    const items = isFinal ? state.data.viz.final : state.data.viz.assembled;
    const showPoles = $("s4ShowPoles").checked;
    const showPer = $("s4ShowPeriodic").checked;
    state.s4HitItems = [];

    items.forEach((row) => {
      const setId = isFinal ? row[0] : 0;
      if (isFinal && state.anim4LimitSet != null && setId > state.anim4LimitSet) return;
      const tidx = isFinal ? row[1] : row[0];
      const ix = isFinal ? row[2] : row[1];
      const iy = isFinal ? row[3] : row[2];
      const th = isFinal ? row[4] : row[3];
      const tilt = isFinal ? row[5] : row[4];
      const pt = types[tidx];
      if (!pt) return;

      let col = colorFor(tidx);
      if (state.s4ColorMode === "set") col = colorFor(setId || tidx);
      else if (state.s4ColorMode === "tilt") col = tiltColor(tilt);

      if (pt.circle) {
        drawCircleWorld(ctx, vp, ix, iy, pt.radius, hexAlpha(col, 0.58), "#1e293b", 0.9);
        state.s4HitItems.push({ circle: true, cx: ix, cy: iy, r: pt.radius, setId, pt, tilt });
      } else {
        const pts = transformPoly(pt.orig_local, ix, iy, th);
        drawPoly(ctx, vp, pts, hexAlpha(col, 0.58), "#1e293b", 0.85);
        state.s4HitItems.push({ circle: false, pts, bb: polyBounds(pts), setId, pt, tilt });
      }
      if (showPoles) drawPolesWorld(ctx, vp, pt.poles, ix, iy, th);
    });

    // Draw periodic copy guides if periodic_copies > 0
    if (showPer && m.periodic_copies > 0) {
      const pTile = (state.data.viz.stage_b_tiles || []).filter((t) => t.periodic).sort((a, b) => b.density - a.density)[0];
      if (pTile) {
        ctx.strokeStyle = "rgba(225, 29, 72, 0.72)";
        ctx.lineWidth = 1.5;
        ctx.setLineDash([6, 4]);
        for (let c = 1; c <= m.periodic_copies; c++) {
          const xPos = c * pTile.len;
          if (xPos > m.L) break;
          const sx = vp.toX(xPos);
          ctx.beginPath(); ctx.moveTo(sx, vp.toY(m.W)); ctx.lineTo(sx, vp.toY(0)); ctx.stroke();
          ctx.fillStyle = "#e11d48"; ctx.font = "bold 10px Consolas, monospace";
          ctx.fillText(`±P #${c}`, sx - 16, vp.toY(m.W) - 5);
        }
        ctx.setLineDash([]);
      }
    }

    // Used length indicator
    if (m.used_length > 0 && m.used_length < m.L) {
      const sx = vp.toX(m.used_length);
      ctx.strokeStyle = "#059669"; ctx.lineWidth = 1.6;
      ctx.beginPath(); ctx.moveTo(sx, vp.toY(m.W)); ctx.lineTo(sx, vp.toY(0)); ctx.stroke();
      ctx.fillStyle = "#047857"; ctx.font = "bold 10px Consolas, monospace";
      ctx.fillText(`Dài dùng: ${m.used_length.toFixed(0)} mm`, sx + 4, vp.toY(m.W) + 13);
    }

    $("s4StatusRight").textContent = state.anim4LimitSet != null
      ? `Đang xếp: Bộ #${state.anim4LimitSet} / ${state.data.audit.n}`
      : `${isFinal ? "Bản hoàn chỉnh" : "Vừa ghép khối"} · ${items.length} mảnh · Phóng đại ${(state.s4Cam.zoom * 100).toFixed(0)}%`;
  }

  function drawConvergenceChart() {
    if (!state.data) return;
    const { ctx, w, h } = setupCanvas($("canvasConvergence"));
    const shrinks = state.data.trace.shrink || [];
    const pad = { l: 50, r: 16, t: 16, b: 26 };
    const gw = w - pad.l - pad.r, gh = h - pad.t - pad.b;

    ctx.strokeStyle = "#26354f"; ctx.lineWidth = 1;
    ctx.strokeRect(pad.l, pad.t, gw, gh);

    if (!shrinks.length) {
      ctx.fillStyle = "#94a3b8"; ctx.font = "12px Segoe UI";
      ctx.fillText("Không có sự kiện co dải (--trace) trong lượt chạy này.", pad.l + 12, pad.t + gh / 2);
      return;
    }

    const maxT = Math.max(0.1, shrinks[shrinks.length - 1].t, state.data.wall_s);
    let minL = Infinity, maxL = -Infinity;
    shrinks.forEach((e) => {
      if (e.now < minL) minL = e.now;
      if (e.from > maxL) maxL = e.from;
    });
    const spanL = Math.max(10, maxL - minL);
    const tx = (t) => pad.l + (t / maxT) * gw;
    const ty = (v) => pad.t + gh - ((v - minL) / spanL) * gh;

    // Grid & Y labels
    ctx.fillStyle = "#94a3b8"; ctx.font = "10px Consolas, monospace";
    for (let i = 0; i <= 4; i++) {
      const val = minL + (spanL * i) / 4;
      const y = ty(val);
      ctx.strokeStyle = "rgba(148,163,184,0.12)";
      ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(pad.l + gw, y); ctx.stroke();
      ctx.fillText(`${val.toFixed(0)}`, 6, y + 3);
    }

    // Tile phase end vertical marker
    const tileEnd = state.data.viz.meta.tile_end_s;
    if (tileEnd > 0 && tileEnd < maxT) {
      const sx = tx(tileEnd);
      ctx.strokeStyle = "rgba(56,189,248,0.6)"; ctx.setLineDash([4, 3]);
      ctx.beginPath(); ctx.moveTo(sx, pad.t); ctx.lineTo(sx, pad.t + gh); ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = "#38bdf8"; ctx.fillText("End Tile", sx + 3, pad.t + 11);
    }

    // Group dots/lines by item count (different tile k threads)
    const itemGroups = [...new Set(shrinks.map((e) => e.items))];
    shrinks.forEach((e) => {
      const gIdx = itemGroups.indexOf(e.items);
      const x = tx(e.t), y = ty(e.now);
      ctx.fillStyle = e.ok ? colorFor(gIdx) : "rgba(244,63,94,0.55)";
      ctx.beginPath(); ctx.arc(x, y, e.ok ? 2.6 : 1.9, 0, Math.PI * 2); ctx.fill();
    });

    // X axis labels
    ctx.fillStyle = "#94a3b8";
    ctx.fillText("0.0s", pad.l, h - 7);
    ctx.fillText(`${(maxT / 2).toFixed(1)}s`, pad.l + gw * 0.48, h - 7);
    ctx.fillText(`${maxT.toFixed(1)}s`, pad.l + gw - 28, h - 7);
    ctx.fillText("Chiều dài khối Tile (mm) giảm dần theo thời gian (xanh=co OK, đỏ=thử giới hạn)", pad.l + 6, pad.t - 4);
  }

  // ---------------------------------------------------------------- STAGE 5: VERIFIER MAGNIFYING LOUPE
  function renderStage5() {
    const d = state.data;
    if (!d) return;
    const a = d.audit;
    const m = d.viz.meta;

    $("s5Scorecard").innerHTML = `
      <div class="audit-pill ${a.valid ? "ok" : "fail"}"><span class="audit-pill-k">Kết quả kiểm tra</span><span class="audit-pill-v mono" style="color:${a.valid ? '#34d399' : '#fb7185'}">${a.valid ? "✓ ĐẠT 100%" : "✗ CÓ LỖI"}</span></div>
      <div class="audit-pill ok"><span class="audit-pill-k">Khe lưỡi dao hẹp nhất</span><span class="audit-pill-v mono">${a.min_gap_mm != null ? a.min_gap_mm.toFixed(4) + " mm" : "—"}</span></div>
      <div class="audit-pill ok"><span class="audit-pill-k">Độ sai lệch hình dáng</span><span class="audit-pill-v mono">${a.max_procrustes_err.toExponential(1)} mm</span></div>
      <div class="audit-pill ok"><span class="audit-pill-k">Độ nghiêng thớ vải max</span><span class="mono audit-pill-v">${a.max_tilt_deg.toFixed(2)}°</span></div>
      <div class="audit-pill ok"><span class="audit-pill-k">Cách mép cuộn vải</span><span class="audit-pill-v mono">${a.min_wall_gap_mm != null ? a.min_wall_gap_mm.toFixed(2) + " mm" : "—"}</span></div>
      <div class="audit-pill ok"><span class="audit-pill-k">Số bộ / Vải thừa</span><span class="audit-pill-v mono">${a.n} bộ / ${a.wa_m2.toFixed(2)} m²</span></div>
    `;

    const gaps = a.top_gaps || [];
    if (state.s5SelectedGap >= gaps.length) state.s5SelectedGap = 0;
    const list = $("s5GapList");
    list.innerHTML = "";
    if (!gaps.length) {
      list.innerHTML = `<div class="empty-hint">Không có cặp mảnh nào đủ gần để soi.</div>`;
    } else {
      gaps.forEach((g, idx) => {
        const ok = g.gap_mm >= 1.0 - 1e-6;
        const el = document.createElement("div");
        el.className = `list-item ${idx === state.s5SelectedGap ? "active" : ""}`;
        el.innerHTML = `
          <div class="list-item-top">
            <span>#${idx + 1} · ${g.piece_a} ↔ ${g.piece_b}</span>
            <span class="mini-badge ${ok ? "ok" : "curved"} mono">${g.gap_mm.toFixed(5)} mm</span>
          </div>
          <div class="list-item-sub mono">
            <span>Bộ #${g.set_a} ↔ Bộ #${g.set_b}</span>
            <span>(${g.p1[0].toFixed(0)}, ${g.p1[1].toFixed(0)})</span>
          </div>
        `;
        el.onclick = () => { state.s5SelectedGap = idx; renderStage5(); };
        list.appendChild(el);
      });
    }

    const g = gaps[state.s5SelectedGap];
    $("s5DetailBox").innerHTML = g ? `
      <div class="metric-box">
        <h4>Cặp nhân chứng #${state.s5SelectedGap + 1}</h4>
        <div class="kv-row"><span>Mảnh A</span><strong class="mono">${g.piece_a} (Bộ #${g.set_a})</strong></div>
        <div class="kv-row"><span>Mảnh B</span><strong class="mono">${g.piece_b} (Bộ #${g.set_b})</strong></div>
        <div class="kv-row"><span>Khoảng cách đo chính xác</span><strong class="mono" style="color:${g.gap_mm >= 1.0 - 1e-6 ? '#34d399' : '#fb7185'}">${g.gap_mm.toFixed(5)} mm</strong></div>
        <div class="kv-row"><span>Biên dư so với 1.0000 mm</span><strong class="mono">+${((g.gap_mm - 1.0) * 1000).toFixed(2)} μm</strong></div>
        <div class="kv-row"><span>Điểm p₁</span><span class="mono">(${g.p1[0].toFixed(2)}, ${g.p1[1].toFixed(2)})</span></div>
        <div class="kv-row"><span>Điểm p₂</span><span class="mono">(${g.p2[0].toFixed(2)}, ${g.p2[1].toFixed(2)})</span></div>
      </div>
    ` : "";

    drawLoupeCanvas();
    drawMinimapCanvas();
  }

  function drawLoupeCanvas() {
    const { ctx, w, h } = setupCanvas($("canvasLoupe"));
    if (!state.data) return;
    const gaps = state.data.audit.top_gaps || [];
    const g = gaps[state.s5SelectedGap];
    if (!g) return;

    const zoom = Number($("s5ZoomSlider").value);
    $("s5ZoomVal").textContent = `${zoom}×`;
    $("s5LoupeTitle").textContent = `Kính lúp ${zoom}× · ${g.piece_a} ↔ ${g.piece_b} (${g.gap_mm.toFixed(5)} mm)`;

    const mx = (g.p1[0] + g.p2[0]) * 0.5;
    const my = (g.p1[1] + g.p2[1]) * 0.5;
    const halfSpan = 600 / zoom; // zoom=45 -> ±13.3mm -> 1mm = ~16px; zoom=120 -> ±5mm -> 1mm = ~44px!
    const aspect = w / h;
    const vp = makeViewport(w, h, mx - halfSpan * aspect, my - halfSpan, mx + halfSpan * aspect, my + halfSpan, 8);

    // Millimeter precision grid
    const gridStep = zoom >= 60 ? 1 : 5;
    ctx.strokeStyle = "rgba(148,132,108,0.22)"; ctx.lineWidth = 1;
    const gx0 = Math.floor((mx - halfSpan * aspect) / gridStep) * gridStep;
    const gx1 = Math.ceil((mx + halfSpan * aspect) / gridStep) * gridStep;
    const gy0 = Math.floor((my - halfSpan) / gridStep) * gridStep;
    const gy1 = Math.ceil((my + halfSpan) / gridStep) * gridStep;
    for (let x = gx0; x <= gx1; x += gridStep) { ctx.beginPath(); ctx.moveTo(vp.toX(x), 0); ctx.lineTo(vp.toX(x), h); ctx.stroke(); }
    for (let y = gy0; y <= gy1; y += gridStep) { ctx.beginPath(); ctx.moveTo(0, vp.toY(y)); ctx.lineTo(w, vp.toY(y)); ctx.stroke(); }

    const pls = state.data.solution.placements || [];
    const typeMap = {};
    state.data.viz.types.forEach((t, i) => { typeMap[t.id] = { t, i }; });
    const showKerf = $("s5ShowKerf").checked;

    // Pass 1: 0.5mm Kerf buffer halo around visible pieces (exact 1.0mm lineWidth stroke = 0.5mm outward!)
    const visible = [];
    pls.forEach((pl, idx) => {
      const info = typeMap[pl.piece_id];
      if (!info) return;
      if ("center" in pl) {
        const [cx, cy] = pl.center;
        const r = info.t.radius;
        if (Math.abs(cx - mx) > halfSpan * aspect + r + 5 || Math.abs(cy - my) > halfSpan + r + 5) return;
        visible.push({ pl, idx, info, circle: true });
      } else {
        const bb = polyBounds(pl.vertices);
        if (bb[2] < mx - halfSpan * aspect - 5 || bb[0] > mx + halfSpan * aspect + 5 || bb[3] < my - halfSpan - 5 || bb[1] > my + halfSpan + 5) return;
        visible.push({ pl, idx, info, circle: false });
      }
    });

    if (showKerf) {
      ctx.save();
      ctx.lineJoin = "round";
      ctx.lineCap = "round";
      visible.forEach(({ pl, idx, info, circle }) => {
        const isPair = idx === g.idx_a || idx === g.idx_b;
        const kStroke = isPair ? "rgba(245, 158, 11, 0.36)" : "rgba(148, 163, 184, 0.18)";
        if (circle) drawCircleWorld(ctx, vp, pl.center[0], pl.center[1], info.t.radius + 0.5, kStroke, "rgba(217,119,6,0.5)", 1, [3, 3]);
        else drawPoly(ctx, vp, pl.vertices, null, kStroke, 1.0 * vp.scale);
      });
      ctx.restore();
    }

    // Pass 2: Exact original polygon bodies
    visible.forEach(({ pl, idx, info, circle }) => {
      const isA = idx === g.idx_a, isB = idx === g.idx_b;
      const col = isA ? "#2563eb" : (isB ? "#059669" : "#94a3b8");
      const alpha = (isA || isB) ? 0.58 : 0.25;
      const lw = (isA || isB) ? 2.2 : 1.0;
      if (circle) drawCircleWorld(ctx, vp, pl.center[0], pl.center[1], info.t.radius, hexAlpha(col, alpha), col, lw);
      else drawPoly(ctx, vp, pl.vertices, hexAlpha(col, alpha), col, lw);
    });

    // Pass 3: Exact caliper vector p1 <-> p2
    const x1 = vp.toX(g.p1[0]), y1 = vp.toY(g.p1[1]);
    const x2 = vp.toX(g.p2[0]), y2 = vp.toY(g.p2[1]);
    ctx.strokeStyle = "#dc2626"; ctx.lineWidth = 2.6;
    ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
    [[x1, y1], [x2, y2]].forEach(([px, py]) => {
      ctx.fillStyle = "#dc2626"; ctx.beginPath(); ctx.arc(px, py, 4.5, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = "#fff"; ctx.lineWidth = 1.4; ctx.stroke();
    });

    // Floating caliper readout pill
    const label = `${g.gap_mm.toFixed(5)} mm ${g.gap_mm >= 1.0 - 1e-6 ? "≥ 1.0000 ✓" : "< 1.0 ✗"}`;
    ctx.font = "bold 12.5px Consolas, monospace";
    const tw = ctx.measureText(label).width + 16;
    const lx = Math.min(w - tw - 10, Math.max(10, (x1 + x2) * 0.5 - tw * 0.5));
    const ly = Math.max(26, Math.min(y1, y2) - 18);
    ctx.fillStyle = "rgba(15, 23, 42, 0.92)";
    ctx.fillRect(lx, ly - 17, tw, 24);
    ctx.strokeStyle = g.gap_mm >= 1.0 - 1e-6 ? "#10b981" : "#f43f5e";
    ctx.lineWidth = 1.5;
    ctx.strokeRect(lx, ly - 17, tw, 24);
    ctx.fillStyle = "#fff";
    ctx.fillText(label, lx + 8, ly);

    // Scale bar bottom-left (1 mm reference!)
    const barPx = 1.0 * vp.scale;
    ctx.fillStyle = "rgba(15,23,42,0.85)";
    ctx.fillRect(12, h - 34, Math.max(92, barPx + 24), 24);
    ctx.strokeStyle = "#38bdf8"; ctx.lineWidth = 3;
    ctx.beginPath(); ctx.moveTo(22, h - 22); ctx.lineTo(22 + barPx, h - 22); ctx.stroke();
    ctx.fillStyle = "#e2e8f0"; ctx.font = "bold 11px Consolas, monospace";
    ctx.fillText(`1.0 mm`, 28 + barPx, h - 18);
  }

  function drawMinimapCanvas() {
    const { ctx, w, h } = setupCanvas($("canvasMinimap"));
    if (!state.data) return;
    const m = state.data.viz.meta;
    const types = state.data.viz.types;
    const vp = makeViewport(w, h, 0, 0, m.L, m.W, 10);
    ctx.fillStyle = "#fbf8f1"; ctx.fillRect(vp.toX(0), vp.toY(m.W), m.L * vp.scale, m.W * vp.scale);
    ctx.strokeStyle = "#475569"; ctx.lineWidth = 1; ctx.strokeRect(vp.toX(0), vp.toY(m.W), m.L * vp.scale, m.W * vp.scale);

    state.data.viz.final.forEach((row) => {
      const pt = types[row[1]];
      if (!pt) return;
      if (pt.circle) drawCircleWorld(ctx, vp, row[2], row[3], pt.radius, "rgba(100,116,139,0.45)", null);
      else drawPoly(ctx, vp, transformPoly(pt.orig_local, row[2], row[3], row[4]), "rgba(100,116,139,0.45)", null);
    });

    const g = (state.data.audit.top_gaps || [])[state.s5SelectedGap];
    if (g) {
      const cx = vp.toX((g.p1[0] + g.p2[0]) * 0.5), cy = vp.toY((g.p1[1] + g.p2[1]) * 0.5);
      ctx.strokeStyle = "#dc2626"; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(cx, cy, 9, 0, Math.PI * 2); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(cx - 14, cy); ctx.lineTo(cx + 14, cy); ctx.moveTo(cx, cy - 14); ctx.lineTo(cx, cy + 14); ctx.stroke();
    }
  }

  // ---------------------------------------------------------------- Live Streaming Solve & A/B
  async function loadPresetMain(presetId) {
    state.currentPresetId = presetId;
    state.customInstance = null;
    const presetMeta = state.presetsMain.find((p) => p.id === presetId);
    if (presetMeta) {
      $("timeSlider").value = Math.round(presetMeta.default_time);
      $("timeVal").textContent = Math.round(presetMeta.default_time);
      if (presetMeta.recommended_ab) $("abModeSelect").value = presetMeta.recommended_ab;
    }
    showLiveBanner(true, `Đang tải cấu hình ${presetId}...`, "", 35);
    try {
      const url = state.staticMode
        ? `./presets_cache/main_${encodeURIComponent(presetId)}.json`
        : `/api/preset/${encodeURIComponent(presetId)}`;
      const resp = await fetch(url);
      if (!resp.ok) throw new Error(await resp.text());
      state.data = await resp.json();
      state.s4Cam = { zoom: 1, panX: 0, panY: 0, dragging: false, lastX: 0, lastY: 0 };
      // Smart default selections: pick curved piece in Stage 1, top spoon in Stage 2
      const curvedIdx = state.data.viz.types.findIndex((t) => !t.circle && t.convexity < 0.60);
      state.s1SelectedType = curvedIdx >= 0 ? curvedIdx : 0;
      const spoonIdx = state.data.viz.composites.findIndex((c) => c.is_spoon);
      state.s2SelectedComp = spoonIdx >= 0 ? spoonIdx : 0;
      state.s3SelectedTileKey = null;
      state.s5SelectedGap = 0;
      renderMainAll();
      // Auto-load instant cached A/B visual comparison for hero set_000339
      if (presetId === "set_000339") {
        $("abModeSelect").value = "no_spoon";
        runAbCompare();
      } else {
        $("abResultArea").innerHTML = `<div class="empty-hint">Bấm <strong>⚖ So Sánh Ngay</strong> để xem 2 sơ đồ cắt đặt cạnh nhau (Khi tắt vs Khi bật kỹ thuật tối ưu).</div>`;
      }
    } catch (e) {
      alert("Lỗi tải preset: " + e.message);
    } finally {
      showLiveBanner(false);
    }
  }

  function showLiveBanner(visible, title = "", log = "", pct = 0, timerStr = "") {
    const el = $("liveBanner");
    el.classList.toggle("hidden", !visible);
    if (!visible) return;
    $("livePhaseText").textContent = title;
    $("liveLogLine").textContent = log;
    $("liveProgressBar").style.width = `${Math.min(100, Math.max(0, pct))}%`;
    if (timerStr) $("liveTimer").textContent = timerStr;
  }

  async function runLiveSolve() {
    if (state.staticMode) {
      alert("Đang ở chế độ xem Online (GitHub Pages — hiển thị kết quả thật đã tính sẵn từ C++17).\nĐể chạy xếp trực tiếp bằng CPU hoặc tải file JSON riêng, hãy clone repo và chạy: python web_demo/server.py");
      return;
    }
    const timeLimit = Number($("timeSlider").value);
    const opts = {
      time: timeLimit,
      threads: 4,
      seed: 2026,
      max_tilt: Number($("tiltSelect").value),
      ml: $("optMl").checked,
      pairs: $("optPairs").checked,
      spoon: $("optSpoon").checked,
      periodic: $("optPeriodic").checked,
    };
    const body = state.customInstance ? { instance: state.customInstance, opts } : { preset_id: state.currentPresetId, opts };
    const btn = $("btnRunLive");
    btn.disabled = true;
    const tStart = performance.now();
    showLiveBanner(true, "Đang chạy trực tiếp solver C++17 (--stats --trace --viz-dump)...", "Khởi tạo luồng tính toán...", 5, "0.0s");

    const phaseMap = {
      prep: "Giai đoạn 01 · Tiền xử lý bao ngoài & LightGBM",
      composites: "Giai đoạn 02 · Tạo khối ghép Keyhole ±8° & Spoon v2",
      tiling: "Giai đoạn 03 · Co dải song song Stage A → Stage B (±P)",
      assemble: "Giai đoạn 04 · Lắp ghép Knapsack tuần hoàn",
      global: "Giai đoạn 04 · GLS Toàn cục đa luồng",
      audit: "Giai đoạn 05 · Kiểm định độc lập & đo khe cắt 1 mm",
    };

    try {
      const resp = await fetch("/api/solve_stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!resp.ok || !resp.body) throw new Error(`HTTP ${resp.status}`);
      const reader = resp.body.getReader();
      const dec = new TextDecoder();
      let buf = "";
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        let nl;
        while ((nl = buf.indexOf("\n")) >= 0) {
          const line = buf.slice(0, nl).trim();
          buf = buf.slice(nl + 1);
          if (!line) continue;
          const msg = JSON.parse(line);
          const elap = (performance.now() - tStart) / 1000;
          const pct = Math.min(96, (elap / timeLimit) * 100);
          if (msg.event === "log" || msg.event === "trace") {
            const ev = msg.data;
            showLiveBanner(true, phaseMap[ev.phase] || "Đang giải...", ev.text, pct, `${elap.toFixed(1)}s`);
          } else if (msg.event === "result") {
            state.data = msg.data;
            state.s3SelectedTileKey = null;
            state.s5SelectedGap = 0;
            renderMainAll();
          } else if (msg.event === "error") {
            throw new Error(msg.error);
          }
        }
      }
    } catch (e) {
      alert("Lỗi chạy live solver: " + e.message);
    } finally {
      btn.disabled = false;
      showLiveBanner(false);
    }
  }

  async function runAbCompare() {
    const mode = $("abModeSelect").value;
    const btn = $("btnRunAb");
    btn.disabled = true;
    $("abResultArea").innerHTML = `<div class="empty-hint">⏳ Đang chạy đối chứng song song A vs B trên C++17...</div>`;
    try {
      let ab;
      if (state.staticMode) {
        if (state.currentPresetId === "set_000339" && mode === "no_spoon") {
          const [ra, rb] = await Promise.all([
            fetch("./presets_cache/ab_set_000339_no_spoon.json"),
            fetch("./presets_cache/main_set_000339.json"),
          ]);
          if (!ra.ok || !rb.ok) throw new Error("Không tìm thấy dữ liệu đối chứng tĩnh.");
          ab = {
            mode,
            label_a: "Khi TẮT xếp chồng 'thìa' (--no-spoon)",
            label_b: "Khi BẬT đầy đủ (mihu + Xếp Thìa v2)",
            a: await ra.json(),
            b: await rb.json(),
          };
        } else {
          $("abResultArea").innerHTML = `<div class="empty-hint">Trên bản Online (GitHub Pages), so sánh A/B có sẵn cho bộ <strong>set_000339 (Không xếp thìa vs Có xếp thìa)</strong>. Chạy <code>python web_demo/server.py</code> tại máy để thử mọi chế độ A/B trực tiếp!</div>`;
          return;
        }
      } else {
        const body = {
          preset_id: state.currentPresetId,
          instance: state.customInstance,
          mode,
          time: Math.min(10, Number($("timeSlider").value)),
          use_cache: !state.customInstance,
        };
        const resp = await fetch("/api/ab_compare", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
        if (!resp.ok) throw new Error(await resp.text());
        ab = await resp.json();
      }
      state.abData = ab;
      const dn = ab.b.audit.n - ab.a.audit.n;
      const dutil = (ab.b.audit.utilization - ab.a.audit.utilization) * 100;
      const dWa = ab.a.audit.wa_m2 - ab.b.audit.wa_m2;
      $("abResultArea").innerHTML = `
        <div class="ab-delta-banner mono">
          Đóng góp mô-đun: Δn = ${dn >= 0 ? "+" : ""}${dn} bộ · ΔUtil = ${dutil >= 0 ? "+" : ""}${dutil.toFixed(2)} pp · Tiết kiệm ${dWa >= 0 ? "+" : ""}${dWa.toFixed(3)} m² vải
        </div>
        <div class="ab-cards">
          <div class="ab-card">
            <div style="font-weight:700;font-size:12px">${ab.label_a}</div>
            <div class="mono" style="font-size:17px;margin-top:3px">${ab.a.audit.n} bộ <span class="muted" style="font-size:12px">(${(ab.a.audit.utilization*100).toFixed(2)}%)</span></div>
            <div class="muted mono" style="font-size:11px">WA ${ab.a.audit.wa_m2.toFixed(3)} m² · ${ab.a.audit.valid ? "PASS" : "FAIL"}</div>
            <canvas id="abCanvasA" class="ab-mini-canvas"></canvas>
          </div>
          <div class="ab-card ${dn >= 0 && dutil >= 0 ? "winner" : ""}">
            <div style="font-weight:700;font-size:12px;color:#34d399">${ab.label_b}</div>
            <div class="mono" style="font-size:17px;margin-top:3px">${ab.b.audit.n} bộ <span class="muted" style="font-size:12px">(${(ab.b.audit.utilization*100).toFixed(2)}%)</span></div>
            <div class="muted mono" style="font-size:11px">WA ${ab.b.audit.wa_m2.toFixed(3)} m² · ${ab.b.audit.valid ? "PASS" : "FAIL"}</div>
            <canvas id="abCanvasB" class="ab-mini-canvas"></canvas>
          </div>
        </div>
      `;
      requestAnimationFrame(() => {
        drawMiniLayout($("abCanvasA"), ab.a);
        drawMiniLayout($("abCanvasB"), ab.b);
      });
    } catch (e) {
      $("abResultArea").innerHTML = `<div class="empty-hint" style="color:#fb7185">Lỗi A/B: ${e.message}</div>`;
    } finally {
      btn.disabled = false;
    }
  }

  function drawMiniLayout(canvas, payload) {
    if (!canvas || !payload) return;
    const { ctx, w, h } = setupCanvas(canvas);
    const m = payload.viz.meta, types = payload.viz.types;
    const vp = makeViewport(w, h, 0, 0, m.L, m.W, 6);
    ctx.fillStyle = "#fbf8f1"; ctx.fillRect(vp.toX(0), vp.toY(m.W), m.L * vp.scale, m.W * vp.scale);
    ctx.strokeStyle = "#475569"; ctx.strokeRect(vp.toX(0), vp.toY(m.W), m.L * vp.scale, m.W * vp.scale);
    payload.viz.final.forEach((row) => {
      const pt = types[row[1]];
      if (!pt) return;
      const col = colorFor(row[1]);
      if (pt.circle) drawCircleWorld(ctx, vp, row[2], row[3], pt.radius, hexAlpha(col, 0.65), null);
      else drawPoly(ctx, vp, transformPoly(pt.orig_local, row[2], row[3], row[4]), hexAlpha(col, 0.65), null);
    });
  }

  // ---------------------------------------------------------------- WORKSPACE 2: MR1 MULTI-SHEET
  function renderMr1SheetEditor() {
    $("mr1SheetCount").textContent = state.mr1Sheets.length;
    const box = $("mr1SheetEditor");
    box.innerHTML = "";
    state.mr1Sheets.forEach((s, idx) => {
      const row = document.createElement("div");
      row.className = "sheet-row";
      row.innerHTML = `
        <input type="text" value="${s.id}" data-f="id" />
        <input type="number" value="${s.L}" min="100" max="12000" data-f="L" title="Chiều dài L (mm)" />
        <input type="number" value="${s.W}" min="100" max="5000" data-f="W" title="Chiều rộng W (mm)" />
        <button class="sheet-del-btn" title="Xóa tấm">×</button>
      `;
      row.querySelectorAll("input").forEach((inp) => {
        inp.onchange = () => {
          const f = inp.dataset.f;
          state.mr1Sheets[idx][f] = f === "id" ? inp.value : Math.max(100, Number(inp.value));
        };
      });
      row.querySelector(".sheet-del-btn").onclick = () => {
        if (state.mr1Sheets.length <= 1) return;
        state.mr1Sheets.splice(idx, 1);
        renderMr1SheetEditor();
      };
      box.appendChild(row);
    });
  }

  async function loadMr1Preset(mpid) {
    state.mr1PresetId = mpid;
    state.mr1CustomInstance = null;
    const meta = state.presetsMr1.find((p) => p.id === mpid);
    if (meta) {
      state.mr1Sheets = meta.sheets.map((s) => ({ ...s }));
      $("mr1TimeSlider").value = Math.round(meta.default_time);
      $("mr1TimeVal").textContent = Math.round(meta.default_time);
      $("mr1OrderSets").value = "";
      renderMr1SheetEditor();
    }
    const mUrl = state.staticMode
      ? `./presets_cache/mr1_${encodeURIComponent(mpid)}.json`
      : `/api/mr1/preset/${encodeURIComponent(mpid)}`;
    const resp = await fetch(mUrl);
    if (!resp.ok) { alert("Lỗi tải MR1 preset"); return; }
    state.mr1Data = await resp.json();
    state.mr1SpotlightSet = null;
    renderMr1All();
  }

  async function runMr1Live() {
    if (state.staticMode) {
      alert("Đang ở chế độ xem Online (GitHub Pages — hiển thị kết quả MR1 thật đã tính sẵn).\nĐể tùy chỉnh kích thước tấm vải hoặc chạy Q3 trực tiếp, hãy chạy: python web_demo/server.py");
      return;
    }
    const btn = $("btnRunMr1");
    btn.disabled = true;
    btn.textContent = "⏳ Đang giải MR1...";
    try {
      const orderVal = $("mr1OrderSets").value.trim();
      const body = {
        preset_id: state.mr1PresetId,
        instance: state.mr1CustomInstance ? { ...state.mr1CustomInstance, sheets: state.mr1Sheets } : null,
        sheets: state.mr1Sheets,
        opts: {
          time: Number($("mr1TimeSlider").value),
          threads: 4,
          seed: 2026,
          split_sets: $("mr1SplitToggle").checked,
          order_sets: orderVal ? Number(orderVal) : null,
        },
      };
      const resp = await fetch("/api/mr1/solve", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!resp.ok) throw new Error(await resp.text());
      state.mr1Data = await resp.json();
      state.mr1SpotlightSet = null;
      renderMr1All();
    } catch (e) {
      alert("Lỗi chạy MR1: " + e.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "🧩 Giải MR1 Live";
    }
  }

  function renderMr1All() {
    const d = state.mr1Data;
    if (!d) return;

    // Pipeline active highlight
    $("mr1StepB").classList.toggle("active", d.split_sets_enabled);
    $("mr1StepD").classList.toggle("active", Boolean(d.step_d_used));
    $("mr1StepQ3").classList.toggle("active", d.order_sets != null);

    // KPIs
    $("mr1KpiNoSplit").textContent = `${d.n_nosplit} bộ`;
    $("mr1KpiNoSplitUtil").textContent = `Hiệu suất: ${(d.verify_nosplit.utilization * 100).toFixed(2)}%`;

    $("mr1KpiSplit").textContent = `${d.n_split} bộ`;
    const dUtil = (d.verify_split.utilization - d.verify_nosplit.utilization) * 100;
    $("mr1KpiDelta").textContent = `Δ = +${d.delta} bộ (${dUtil >= 0 ? "+" : ""}${dUtil.toFixed(2)} pp) · ${d.time_s.toFixed(1)}s`;

    $("mr1KpiUtil").textContent = `${(d.verify_split.utilization * 100).toFixed(2)}%`;
    $("mr1KpiUb").textContent = `UB tách N4: ${d.ub.ub_split} (Không tách: ${d.ub.ub_nosplit})`;

    const splitLayout = d.layout_split;
    $("mr1KpiSplitSets").textContent = `${splitLayout.n_split_sets} bộ tách`;
    $("mr1KpiSaved").textContent = d.saved_area_m2 != null && d.order_sets != null
      ? `Q3 đơn ${d.order_sets} bộ: tiết kiệm ${d.saved_area_m2.toFixed(2)} m²`
      : `Tối ưu s = ${splitLayout.n_split_sets} (Δ=${d.delta})`;

    $("mr1KpiVerify").textContent = d.verify_split.valid ? "✓ PASS (0 LỖI)" : "✗ FAIL";
    $("mr1KpiVerify").style.color = d.verify_split.valid ? "#34d399" : "#fb7185";
    $("mr1KpiGap").textContent = `Min gap: ${d.verify_split.min_gap_mm != null ? d.verify_split.min_gap_mm.toFixed(4) + " mm" : "—"}`;

    // Split set spotlight chips
    const chipsBox = $("mr1SplitChips");
    chipsBox.innerHTML = "";
    const curLayout = state.mr1ViewMode === "nosplit" ? d.layout_nosplit : d.layout_split;
    if (!curLayout.split_sets.length) {
      chipsBox.innerHTML = `<span class="muted" style="font-size:12px">Không có bộ nào bị tách trong chế độ đang xem.</span>`;
    } else {
      curLayout.split_sets.forEach((ss) => {
        const chip = document.createElement("button");
        chip.className = `split-chip mono ${state.mr1SpotlightSet === ss.set_id ? "active" : ""}`;
        chip.textContent = `Bộ #${ss.set_id}: ${ss.sheets.join(" + ")}`;
        chip.onclick = () => {
          state.mr1SpotlightSet = state.mr1SpotlightSet === ss.set_id ? null : ss.set_id;
          renderMr1All();
        };
        chipsBox.appendChild(chip);
      });
    }

    // Multi-sheet canvas grid
    const grid = $("mr1SheetsGrid");
    grid.innerHTML = "";
    const pieceMap = {};
    d.pieces.forEach((p, idx) => { pieceMap[p.id] = { p, idx }; });
    const splitSetIds = new Set(curLayout.split_sets.map((x) => x.set_id));

    const bySheet = {};
    curLayout.placements.forEach((pl) => {
      const sh = pl.sheet || d.sheets[0].id;
      (bySheet[sh] = bySheet[sh] || []).push(pl);
    });

    curLayout.sheet_stats.forEach((st) => {
      const isSaved = d.order_sets != null && !st.used;
      const box = document.createElement("div");
      box.className = `mr1-sheet-box ${isSaved ? "saved-sheet" : ""}`;
      box.innerHTML = `
        <div class="mr1-sheet-head">
          <strong>${st.id} <span class="muted mono">(${st.L} × ${st.W} mm · ${st.area_m2.toFixed(2)} m²)</span></strong>
          <span class="mono" style="color:${st.used ? '#34d399' : '#94a3b8'}">${st.used ? `${(st.util * 100).toFixed(1)}% · ${st.n_placements} mảnh` : "KHÔNG CẮT"}</span>
        </div>
        <div class="mr1-sheet-canvas-wrap fabric-bg">
          <canvas></canvas>
          ${isSaved ? `<div class="saved-stamp"><span>BẢO TOÀN NGUYÊN TẤM · TIẾT KIỆM ${st.area_m2.toFixed(2)} m²</span></div>` : ""}
        </div>
      `;
      grid.appendChild(box);
      const canvas = box.querySelector("canvas");
      requestAnimationFrame(() => {
        const { ctx, w, h } = setupCanvas(canvas);
        const vp = makeViewport(w, h, 0, 0, st.L, st.W, 18);
        drawSheetFrame(ctx, vp, st.L, st.W);
        (bySheet[st.id] || []).forEach((pl) => {
          const info = pieceMap[pl.piece_id] || { p: {}, idx: 0 };
          const sid = Number(pl.set_id);
          const isSplit = splitSetIds.has(sid);
          const isSpot = state.mr1SpotlightSet === sid;
          const dim = state.mr1SpotlightSet != null && !isSpot;

          let fill, stroke, lw = 0.9;
          if (isSpot) {
            fill = "rgba(245, 158, 11, 0.85)"; stroke = "#b91c1c"; lw = 2.0;
          } else if (dim) {
            fill = "rgba(148, 163, 184, 0.25)"; stroke = "rgba(100,116,139,0.4)";
          } else if (isSplit) {
            fill = "rgba(245, 158, 11, 0.65)"; stroke = "#92400e"; lw = 1.4;
          } else {
            const col = colorFor(info.idx);
            fill = hexAlpha(col, 0.55); stroke = "#1e293b";
          }
          if ("center" in pl) drawCircleWorld(ctx, vp, pl.center[0], pl.center[1], info.p.radius || 10, fill, stroke, lw);
          else drawPoly(ctx, vp, pl.vertices, fill, stroke, lw);
        });
      });
    });
  }

  // ---------------------------------------------------------------- Walkthrough & Events
  function toggleWalkthrough() {
    const btn = $("btnWalkthrough");
    if (state.walkTimer) {
      clearInterval(state.walkTimer);
      state.walkTimer = null;
      btn.classList.remove("walking");
      btn.textContent = "▶ Trình Chiếu 5 Bước";
      return;
    }
    if (state.activeTab !== "main") switchTab("main");
    setStage(1);
    btn.classList.add("walking");
    btn.textContent = "⏸ Dừng Trình Chiếu";
    state.walkTimer = setInterval(() => {
      if (state.activeStage >= 5) {
        toggleWalkthrough();
      } else {
        setStage(state.activeStage + 1);
      }
    }, 6500);
  }

  function switchTab(tab) {
    state.activeTab = tab;
    $("tabBtnMain").classList.toggle("active", tab === "main");
    $("tabBtnMr1").classList.toggle("active", tab === "mr1");
    $("viewMain").classList.toggle("hidden", tab !== "main");
    $("viewMr1").classList.toggle("hidden", tab !== "mr1");
    if (tab === "mr1" && !state.mr1Data) {
      loadMr1Preset(state.mr1PresetId);
    } else if (tab === "mr1") {
      requestAnimationFrame(() => renderMr1All());
    } else {
      setStage(state.activeStage);
    }
  }

  function bindStage4Interactions() {
    const canvas = $("canvasStage4");
    const tip = $("s4Tooltip");

    canvas.addEventListener("wheel", (e) => {
      e.preventDefault();
      if (!state.data) return;
      const factor = e.deltaY < 0 ? 1.18 : 1 / 1.18;
      state.s4Cam.zoom = Math.max(0.8, Math.min(18, state.s4Cam.zoom * factor));
      drawStage4Canvas();
    }, { passive: false });

    canvas.addEventListener("mousedown", (e) => {
      state.s4Cam.dragging = true;
      state.s4Cam.lastX = e.clientX;
      state.s4Cam.lastY = e.clientY;
    });

    window.addEventListener("mouseup", () => { state.s4Cam.dragging = false; });

    canvas.addEventListener("mousemove", (e) => {
      if (!state.data) return;
      if (state.s4Cam.dragging) {
        state.s4Cam.panX += e.clientX - state.s4Cam.lastX;
        state.s4Cam.panY += e.clientY - state.s4Cam.lastY;
        state.s4Cam.lastX = e.clientX;
        state.s4Cam.lastY = e.clientY;
        drawStage4Canvas();
        tip.classList.add("hidden");
        return;
      }
      const rect = canvas.getBoundingClientRect();
      const sx = e.clientX - rect.left, sy = e.clientY - rect.top;
      const vp = getStage4Viewport(rect.width, rect.height);
      const wx = vp.fromX(sx), wy = vp.fromY(sy);
      let hit = null;
      for (let i = state.s4HitItems.length - 1; i >= 0; i--) {
        const it = state.s4HitItems[i];
        if (it.circle) {
          if (Math.hypot(wx - it.cx, wy - it.cy) <= it.r) { hit = it; break; }
        } else if (wx >= it.bb[0] && wx <= it.bb[2] && wy >= it.bb[1] && wy <= it.bb[3] && pointInPoly(wx, wy, it.pts)) {
          hit = it; break;
        }
      }
      if (hit) {
        tip.classList.remove("hidden");
        tip.style.left = `${Math.min(rect.width - 190, sx + 14)}px`;
        tip.style.top = `${Math.max(8, sy - 60)}px`;
        tip.innerHTML = `
          <div><strong>${hit.pt.id}</strong> ${hit.setId ? `· Bộ #${hit.setId}` : ""}</div>
          <div class="mono" style="color:#94a3b8">Góc lệch: <span style="color:${tiltColor(hit.tilt)}">${hit.tilt.toFixed(2)}°</span></div>
          <div class="mono" style="color:#94a3b8">Diện tích: ${(hit.pt.area/100).toFixed(1)} cm²</div>
          <div class="mono" style="color:#94a3b8">Tọa độ: (${wx.toFixed(0)}, ${wy.toFixed(0)}) mm</div>
        `;
      } else {
        tip.classList.add("hidden");
      }
    });
    canvas.addEventListener("mouseleave", () => tip.classList.add("hidden"));
  }

  function handleJsonUpload(e) {
    const file = e.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      try {
        const obj = JSON.parse(reader.result);
        if (Array.isArray(obj.sheets)) {
          state.mr1CustomInstance = obj;
          state.mr1Sheets = obj.sheets.map((s, i) => ({ id: s.id || `tam_${i+1}`, L: s.L, W: s.W }));
          switchTab("mr1");
          renderMr1SheetEditor();
          runMr1Live();
        } else if (Array.isArray(obj.pieces) && obj.L && obj.W) {
          state.customInstance = obj;
          switchTab("main");
          runLiveSolve();
        } else {
          alert("File JSON không đúng định dạng (cần L, W, pieces hoặc sheets, pieces).");
        }
      } catch (err) {
        alert("Không đọc được file JSON: " + err.message);
      }
    };
    reader.readAsText(file);
    e.target.value = "";
  }

  async function init() {
    // Auto-detect local Python live server vs GitHub Pages static showcase
    let plist = null;
    try {
      const hr = await fetch("./api/health", { cache: "no-store" });
      if (hr.ok && (hr.headers.get("content-type") || "").includes("json")) {
        const h = await hr.json();
        if (h && h.ok) {
          const resp = await fetch("./api/presets");
          plist = await resp.json();
        }
      }
    } catch (_) { /* static host */ }

    if (!plist) {
      state.staticMode = true;
      const resp = await fetch("./presets_cache/index.json");
      plist = await resp.json();
      const pill = document.querySelector(".ver-pill");
      if (pill) pill.textContent = "🌐 Bản Trình Diễn Online · GitHub Pages";
      const liveBtn = $("btnRunLive");
      if (liveBtn) liveBtn.textContent = "💻 Chạy Live (Cần Server)";
      const mr1Btn = $("btnRunMr1");
      if (mr1Btn) mr1Btn.textContent = "💻 Chạy Live (Cần Server)";
    }
    state.presetsMain = plist.main || [];
    state.presetsMr1 = plist.mr1 || [];

    const sel = $("presetSelect");
    state.presetsMain.forEach((p) => {
      const opt = document.createElement("option");
      opt.value = p.id;
      opt.textContent = `[${p.badge}] ${p.name}${p.cached ? " ⚡" : ""}`;
      sel.appendChild(opt);
    });
    sel.onchange = () => loadPresetMain(sel.value);

    const msel = $("mr1PresetSelect");
    state.presetsMr1.forEach((p) => {
      const opt = document.createElement("option");
      opt.value = p.id;
      opt.textContent = `[${p.badge}] ${p.name}${p.cached ? " ⚡" : ""}`;
      msel.appendChild(opt);
    });
    msel.onchange = () => loadMr1Preset(msel.value);

    // Tabs
    $("tabBtnMain").onclick = () => switchTab("main");
    $("tabBtnMr1").onclick = () => switchTab("mr1");

    // Stage buttons
    document.querySelectorAll(".pipe-node").forEach((el) => {
      el.onclick = () => {
        if (state.walkTimer) toggleWalkthrough();
        setStage(Number(el.dataset.stage));
      };
    });
    $("btnPrevStage").onclick = () => setStage(state.activeStage - 1);
    $("btnNextStage").onclick = () => setStage(state.activeStage + 1);
    $("btnWalkthrough").onclick = toggleWalkthrough;
    $("fileInputJson").onchange = handleJsonUpload;

    // Sliders & controls
    $("timeSlider").oninput = () => { $("timeVal").textContent = $("timeSlider").value; };
    $("mr1TimeSlider").oninput = () => { $("mr1TimeVal").textContent = $("mr1TimeSlider").value; };
    $("btnRunLive").onclick = runLiveSolve;
    $("btnRunAb").onclick = runAbCompare;
    $("btnRunMr1").onclick = runMr1Live;
    $("btnAnimStage2").onclick = animateStage2;
    $("btnAnimStage3").onclick = animateStage3;
    $("btnAnimStage4").onclick = animateStage4Replay;

    // Stage 1/2/3/5 layer checkboxes
    ["s1ShowOrig", "s1ShowSearch", "s1ShowPoles", "s1ShowBox"].forEach((id) => { $(id).onchange = drawStage1Canvas; });
    ["s2ShowParts", "s2ShowEnv", "s2ShowPoles", "s2ShowBox"].forEach((id) => { $(id).onchange = drawStage2Canvas; });
    ["s3ShowGhost", "s3ShowPoles", "s3ShowTilt"].forEach((id) => { $(id).onchange = drawStage3Canvas; });
    $("s5ShowKerf").onchange = drawLoupeCanvas;
    $("s5ZoomSlider").oninput = drawLoupeCanvas;

    // Stage 4 controls
    $("s4PhaseSeg").querySelectorAll(".seg-btn").forEach((btn) => {
      btn.onclick = () => {
        $("s4PhaseSeg").querySelectorAll(".seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.s4PhaseView = btn.dataset.view;
        drawStage4Canvas();
      };
    });
    $("s4ColorMode").onchange = () => { state.s4ColorMode = $("s4ColorMode").value; drawStage4Canvas(); };
    $("s4ShowPoles").onchange = drawStage4Canvas;
    $("s4ShowPeriodic").onchange = drawStage4Canvas;
    $("btnResetZoom").onclick = () => { state.s4Cam = { zoom: 1, panX: 0, panY: 0, dragging: false, lastX: 0, lastY: 0 }; drawStage4Canvas(); };
    $("btnDownloadJson").onclick = () => {
      if (!state.data || !state.data.solution) return;
      const blob = new Blob([JSON.stringify(state.data.solution, null, 2)], { type: "application/json" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `${state.currentPresetId}_output.json`;
      a.click();
    };

    // MR1 controls
    $("btnAddSheet").onclick = () => {
      state.mr1Sheets.push({ id: `tam_${state.mr1Sheets.length + 1}`, L: 2000, W: 1500 });
      renderMr1SheetEditor();
    };
    $("mr1ModeSeg").querySelectorAll(".seg-btn").forEach((btn) => {
      btn.onclick = () => {
        $("mr1ModeSeg").querySelectorAll(".seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.mr1ViewMode = btn.dataset.mview;
        state.mr1SpotlightSet = null;
        renderMr1All();
      };
    });

    bindStage4Interactions();
    window.addEventListener("resize", () => {
      if (state.activeTab === "main") setStage(state.activeStage);
      else renderMr1All();
    });

    // Boot hero preset instantly
    await loadPresetMain(state.presetsMain[0]?.id || "set_000339");
  }

  init();
})();
