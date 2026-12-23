/* Khung xem một sơ đồ: vẽ canvas, phóng to, kéo, rê chuột, bấm chọn bộ. */
const SoDo = (() => {
  let khung, cv, ctx, nhan, duLieu = null, hinh = [], cacCo = [];
  let ti = 1, ox = 0, oy = 0, tiNho = 1, tiCao = 1, toTheo = 'co', boChon = null;
  let rong = 0, cao = 0, khiChon = () => {};
  let khoaXem = null, daChinh = false;
  const ngon = new Map();
  let keo = null;
  let sua = null;          // đang sửa tay: {doi: Map(số thứ tự -> [dx, dy, quay]), lich, chon, xau, khiDoi}

  const chiSoCo = (co) => Math.max(0, cacCo.indexOf(co)) % MAU_CO.length;
  const khoa = (m) => m.co + '|' + m.bo;

  function taoDuong(m) {
    const p = new Path2D(), W = duLieu.W;
    let hop;
    if (m.tam) {
      p.arc(m.tam[0], W - m.tam[1], m.r, 0, 7);
      hop = [m.tam[0] - m.r, W - m.tam[1] - m.r, m.tam[0] + m.r, W - m.tam[1] + m.r];
    } else {
      hop = [1e9, 1e9, -1e9, -1e9];
      m.dinh.forEach(([x, y], i) => {
        const yy = W - y;
        if (i) p.lineTo(x, yy); else p.moveTo(x, yy);
        hop = [Math.min(hop[0], x), Math.min(hop[1], yy), Math.max(hop[2], x), Math.max(hop[3], yy)];
      });
      p.closePath();
    }
    return { m, p, hop };
  }

  /* ---------- Sửa bằng tay ---------- */
  const KHE = 1;
  const xoayDuoc = (h) => !h.m.tam;
  function vien(h) {
    if (h.v) return h.v;
    if (h.m.tam) {
      const n = 48, r = h.m.r / Math.cos(Math.PI / n);
      return h.v = Array.from({ length: n }, (_, i) => [h.m.tam[0] + r * Math.cos(2 * Math.PI * i / n), h.m.tam[1] + r * Math.sin(2 * Math.PI * i / n)]);
    }
    return h.v = h.m.dinh;
  }

  function trongDaGiac([x, y], v) {
    let t = false;
    for (let i = 0, j = v.length - 1; i < v.length; j = i++)
      if ((v[i][1] > y) !== (v[j][1] > y) && x < (v[j][0] - v[i][0]) * (y - v[i][1]) / (v[j][1] - v[i][1]) + v[i][0]) t = !t;
    return t;
  }

  function diemDoan2(p, a, b) {
    const dx = b[0] - a[0], dy = b[1] - a[1], l = dx * dx + dy * dy;
    const t = l ? Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l)) : 0;
    return (a[0] + t * dx - p[0]) ** 2 + (a[1] + t * dy - p[1]) ** 2;
  }

  const huong3 = (a, b, c) => Math.sign((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]));

  /* Hai viền gần nhau dưới 1 mm, cắt nhau hoặc nằm trong nhau. dx, dy: dời viền a */
  function chamNhau(a, b, dx, dy) {
    const k = KHE + 1e-7, k2 = KHE * KHE - 1e-7;
    const xa = a.map((p) => [p[0] + dx, p[1] + dy]);
    const hb = b.reduce((h, p) => [Math.min(h[0], p[0]), Math.min(h[1], p[1]), Math.max(h[2], p[0]), Math.max(h[3], p[1])], [1e9, 1e9, -1e9, -1e9]);
    for (let i = 0, j = xa.length - 1; i < xa.length; j = i++) {
      const p = xa[j], q = xa[i];
      const x0 = Math.min(p[0], q[0]) - k, x1 = Math.max(p[0], q[0]) + k, y0 = Math.min(p[1], q[1]) - k, y1 = Math.max(p[1], q[1]) + k;
      if (x0 > hb[2] || x1 < hb[0] || y0 > hb[3] || y1 < hb[1]) continue;
      for (let c = 0, d = b.length - 1; c < b.length; d = c++) {
        const r = b[d], s = b[c];
        if (Math.min(r[0], s[0]) > x1 || Math.max(r[0], s[0]) < x0 || Math.min(r[1], s[1]) > y1 || Math.max(r[1], s[1]) < y0) continue;
        if (huong3(p, q, r) !== huong3(p, q, s) && huong3(r, s, p) !== huong3(r, s, q)) return true;
        if (Math.min(diemDoan2(p, r, s), diemDoan2(q, r, s), diemDoan2(r, p, q), diemDoan2(s, p, q)) < k2) return true;
      }
    }
    return trongDaGiac(xa[0], b) || trongDaGiac(b[0], xa);
  }

  /* Các mảnh (hoặc 'mep') mà mảnh i phạm phải nếu dời thêm (dx, dy) */
  function phamVoi(i, dx = 0, dy = 0, dungSom = false) {
    const h = hinh[i], v = vien(h), W = duLieu.W, ra = [];
    const [x0, y0, x1, y1] = [h.hop[0] + dx, W - h.hop[3] + dy, h.hop[2] + dx, W - h.hop[1] + dy];
    if (x0 < -1e-6 || y0 < -1e-6 || y1 > W + 1e-6) { ra.push('mep'); if (dungSom) return ra; }
    for (const g of hinh) {
      if (g.i === i) continue;
      if (g.hop[0] > x1 + KHE || g.hop[2] < x0 - KHE || W - g.hop[3] > y1 + KHE || W - g.hop[1] < y0 - KHE) continue;
      if (chamNhau(v, vien(g), dx, dy)) { ra.push(g.i); if (dungSom) return ra; }
    }
    return ra;
  }

  /* Đi được bao nhiêu phần đường (dx, dy) thì chạm. den = true: từ chỗ thả lùi lại; false: từ chỗ đứng tiến dần */
  function diToiDa(i, dx, dy, den) {
    const duoc = (t) => !phamVoi(i, dx * t, dy * t, true).length;
    if (den && duoc(1)) return 1;
    const n = Math.max(20, Math.min(400, Math.ceil(Math.hypot(dx, dy) / 3)));
    let a = 0, b = 1;
    if (den) { let k = n; while (k > 0 && !duoc(k / n)) k--; a = k / n; b = Math.min(1, (k + 1) / n); }
    else { let k = 0; while (k < n && duoc((k + 1) / n)) k++; if (k === n) return 1; a = k / n; b = (k + 1) / n; }
    for (let l = 0; l < 14; l++) { const g = (a + b) / 2; if (duoc(g)) a = g; else b = g; }
    return a;
  }

  function datManh(i, dx, dy, quay) {
    const h = hinh[i], m = { ...h.m };
    if (m.tam) m.tam = [m.tam[0] + dx, m.tam[1] + dy];
    else {
      const cx = h.hop[0] + h.hop[2], cy = 2 * duLieu.W - h.hop[1] - h.hop[3];
      m.dinh = m.dinh.map(([x, y]) => quay ? [cx - x + dx, cy - y + dy] : [x + dx, y + dy]);
      if (quay) m.nguoc = !m.nguoc;
    }
    hinh[i] = Object.assign(taoDuong(m), { i });
  }

  function capNhatXau() {
    sua.xau = new Set();
    for (const i of sua.doi.keys()) { const p = phamVoi(i); if (p.length) { sua.xau.add(i); p.forEach((k) => k !== 'mep' && sua.xau.add(k)); } }
    sua.dai = Math.max(...hinh.map((h) => h.hop[2]));
    ve();
    sua.khiDoi(trangThaiSua());
  }

  function doi(i, dx, dy, quay = false) {
    if (!dx && !dy && !quay) return;
    sua.lich.push([i, hinh[i], sua.doi.get(i)]);
    const c = sua.doi.get(i) || [0, 0, false];
    datManh(i, dx, dy, quay);
    sua.doi.set(i, [c[0] + dx, c[1] + dy, c[2] !== quay]);
    capNhatXau();
  }

  const trangThaiSua = () => ({ dai: sua.dai, xau: sua.xau.size, soDoi: sua.doi.size, chon: sua.chon === null ? null : hinh[sua.chon].m, quayDuoc: sua.chon !== null && xoayDuoc(hinh[sua.chon]), hoanTac: sua.lich.length > 0 });

  function batSua(khiDoi) {
    if (!duLieu) return;
    sua = { doi: new Map(), lich: [], chon: null, xau: new Set(), khiDoi, dai: duLieu.dai_mm };
    hinh.forEach((h, i) => { h.i = i; });
    boChon = null; khiChon(null);
    khung.classList.add('dang-sua');
    ve(); khiDoi(trangThaiSua());
  }
  function tatSua() {
    if (!sua) return;
    sua = null;
    khung.classList.remove('dang-sua');
    if (duLieu) { hinh = duLieu.manh.map(taoDuong); ve(); }
  }
  function hoanTac() {
    const x = sua && sua.lich.pop();
    if (!x) return;
    hinh[x[0]] = x[1];
    if (x[2]) sua.doi.set(x[0], x[2]); else sua.doi.delete(x[0]);
    sua.chon = x[0];
    capNhatXau();
  }
  function daySat(hx, hy) {
    if (!sua || sua.chon === null) return;
    const xa = hx ? duLieu.dai_mm : duLieu.W, t = diToiDa(sua.chon, hx * xa, hy * xa, false);
    if (t < 1 || hx <= 0) doi(sua.chon, hx * xa * t, hy * xa * t);
  }
  function quay() { if (sua && sua.chon !== null && xoayDuoc(hinh[sua.chon])) doi(sua.chon, 0, 0, true); }
  const layDoi = () => Object.fromEntries(sua ? sua.doi : []);

  function mauCua(m) {
    const i = toTheo === 'co' ? chiSoCo(m.co) : (m.nguoc ? 1 : 0);
    return [MAU_CO[i], CHU_TREN_MAU[i]];
  }

  function ve() {
    if (!duLieu || !rong) return;
    const css = getComputedStyle(khung);
    const dpr = window.devicePixelRatio || 1;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, rong, cao);
    ctx.save();
    ctx.translate(ox, oy);
    ctx.scale(ti, ti);
    ctx.fillStyle = css.getPropertyValue('--vai').trim();
    ctx.fillRect(0, 0, duLieu.dai_mm, duLieu.W);
    ctx.lineJoin = 'round';
    for (const h of hinh) {
      const chon = boChon && khoa(h.m) === boChon;
      ctx.globalAlpha = boChon && !chon ? 0.22 : 1;
      const xau = sua && sua.xau.has(h.i), dangCam = sua && sua.chon === h.i;
      ctx.fillStyle = xau ? '#e5484d' : mauCua(h.m)[0];
      ctx.fill(h.p);
      ctx.strokeStyle = chon || dangCam ? css.getPropertyValue('--chu').trim() : 'rgba(0,0,0,.55)';
      ctx.lineWidth = (chon || dangCam ? 2.5 : 1) / ti;
      ctx.stroke(h.p);
    }
    ctx.globalAlpha = 1;
    ctx.strokeStyle = css.getPropertyValue('--vien-dam').trim();
    ctx.lineWidth = 1 / ti;
    ctx.strokeRect(0, 0, duLieu.dai_mm, duLieu.W);
    ctx.restore();
    /* Chữ cỡ (hoặc mũi tên hướng) trên mảnh đủ lớn, để không chỉ dựa vào màu */
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.font = `600 ${parseFloat(getComputedStyle(document.documentElement).fontSize) * 0.7}px system-ui, sans-serif`;
    for (const h of hinh) {
      const w = (h.hop[2] - h.hop[0]) * ti, c = (h.hop[3] - h.hop[1]) * ti;
      const chu = toTheo === 'co' ? String(h.m.co).slice(0, 6) : (h.m.nguoc ? '←' : '→');
      if (c < 16 || w < ctx.measureText(chu).width + 10) continue;
      const cx = ox + (h.hop[0] + h.hop[2]) / 2 * ti, cy = oy + (h.hop[1] + h.hop[3]) / 2 * ti;
      if (cx < -20 || cx > rong + 20 || cy < -20 || cy > cao + 20) continue;
      ctx.globalAlpha = boChon && khoa(h.m) !== boChon ? 0.3 : 1;
      ctx.fillStyle = mauCua(h.m)[1];
      ctx.fillText(chu, cx, cy);
    }
    ctx.globalAlpha = 1;
  }

  function ghim() {
    const w = duLieu.dai_mm * ti, h = duLieu.W * ti, le = 8;
    ox = w <= rong - 2 * le ? (rong - w) / 2 : Math.min(le, Math.max(rong - w - le, ox));
    oy = h <= cao - 2 * le ? (cao - h) / 2 : Math.min(le, Math.max(cao - h - le, oy));
    khung.style.touchAction = ti > Math.max(tiCao, tiNho) * 1.02 ? 'none' : 'pan-y';
  }

  function doKhung(datLai) {
    if (!duLieu || !khung.clientWidth) return;
    const rongMoi = khung.clientWidth;
    if (!datLai && rongMoi === rong) return;
    rong = rongMoi;
    const tiVua = (rong - 16) / duLieu.dai_mm;
    const hep = rong < 640;
    cao = hep ? 250 : Math.round(Math.min(460, Math.max(180, duLieu.W * tiVua + 40)));
    tiNho = Math.min(tiVua, (cao - 16) / duLieu.W);
    tiCao = (cao - 16) / duLieu.W;
    const dpr = window.devicePixelRatio || 1;
    cv.width = Math.round(rong * dpr);
    cv.height = Math.round(cao * dpr);
    cv.style.height = cao + 'px';
    /* Màn hẹp: mở ở mức vừa chiều cao để nhìn rõ mảnh, kéo ngang để xem tiếp */
    ti = hep ? tiCao : tiNho;
    ox = 8; oy = 8;
    ghim(); ve();
  }

  function phong(he, x = rong / 2, y = cao / 2) {
    if (!duLieu) return;
    const moi = Math.min(Math.max(ti * he, tiNho), tiNho * 60);
    daChinh = true;
    ox = x - (x - ox) * moi / ti;
    oy = y - (y - oy) * moi / ti;
    ti = moi;
    ghim(); ve(); anNhan();
  }

  function manhTai(x, y, chiSo) {
    const px = (x - ox) / ti, py = (y - oy) / ti;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    for (let i = hinh.length - 1; i >= 0; i--) if (ctx.isPointInPath(hinh[i].p, px, py)) return chiSo ? i : hinh[i].m;
    return null;
  }

  const moTa = (m) => `${m.id} · cỡ ${m.co} · bộ số ${m.bo}${m.nguoc ? ' · quay ngược' : ''}`;
  const anNhan = () => { nhan.hidden = true; };
  const toaDo = (e) => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };

  function khoiTao(oKhung, baoChon) {
    khung = oKhung; khiChon = baoChon;
    cv = khung.querySelector('canvas');
    nhan = khung.querySelector('.nhan-manh');
    ctx = cv.getContext('2d');

    khung.addEventListener('wheel', (e) => {
      if (!duLieu) return;
      /* Đã thu hết cỡ thì để trang cuộn bình thường */
      if (e.deltaY > 0 && ti <= tiNho * 1.001) return;
      e.preventDefault();
      if (e.shiftKey) { daChinh = true; ox -= e.deltaY || e.deltaX; ghim(); ve(); return; }
      const [x, y] = toaDo(e);
      phong(Math.exp(-e.deltaY * (e.deltaMode ? 0.05 : 0.0016)), x, y);
    }, { passive: false });

    cv.addEventListener('mousedown', (e) => { if (e.button === 1) e.preventDefault(); });
    cv.addEventListener('pointerdown', (e) => {
      if (e.button > 1) return;
      try { cv.setPointerCapture(e.pointerId); } catch (err) { /* bỏ qua */ }
      ngon.set(e.pointerId, toaDo(e));
      keo = ngon.size === 1 ? { dau: toaDo(e), xa: false, nut: e.button } : { xa: true };
      if (sua && ngon.size === 1 && e.button === 0) {
        const i = manhTai(...toaDo(e), true);
        sua.chon = i;
        if (i !== null) keo.manh = { i, goc: hinh[i], dx: 0, dy: 0 };
        ve(); sua.khiDoi(trangThaiSua());
      }
    });
    cv.addEventListener('pointermove', (e) => {
      const p = toaDo(e);
      const cu = ngon.get(e.pointerId);
      if (!cu) {
        const m = duLieu && manhTai(p[0], p[1]);
        if (!m) return anNhan();
        nhan.textContent = moTa(m);
        nhan.hidden = false;
        nhan.style.left = Math.max(4, Math.min(p[0] + 14, rong - nhan.offsetWidth - 4)) + 'px';
        nhan.style.top = (p[1] + 40 > cao ? p[1] - 34 : p[1] + 16) + 'px';
        return;
      }
      if (sua && keo && keo.manh) {
        const k = keo.manh;
        k.dx = (p[0] - keo.dau[0]) / ti; k.dy = -(p[1] - keo.dau[1]) / ti;
        if (ngon.size === 1 && (keo.xa || Math.hypot(p[0] - keo.dau[0], p[1] - keo.dau[1]) > 3)) {
          keo.xa = true;
          hinh[k.i] = k.goc;
          datManh(k.i, k.dx, k.dy, false);
          const x = phamVoi(k.i);
          sua.xau = new Set(x.length ? [k.i, ...x.filter((z) => z !== 'mep')] : []);
          ve();
        }
        ngon.set(e.pointerId, p);
        return;
      }
      if (ngon.size === 2) {
        const khac = [...ngon].find(([id]) => id !== e.pointerId)[1];
        const truoc = Math.hypot(cu[0] - khac[0], cu[1] - khac[1]);
        const sau = Math.hypot(p[0] - khac[0], p[1] - khac[1]);
        ox += (p[0] - cu[0]) / 2; oy += (p[1] - cu[1]) / 2;
        if (truoc > 0) phong(sau / truoc, (p[0] + khac[0]) / 2, (p[1] + khac[1]) / 2);
      } else {
        daChinh = true;
        ox += p[0] - cu[0]; oy += p[1] - cu[1];
        if (keo && keo.dau && Math.hypot(p[0] - keo.dau[0], p[1] - keo.dau[1]) > 6) keo.xa = true;
        ghim(); ve(); anNhan();
      }
      ngon.set(e.pointerId, p);
    });
    const tha = (e) => {
      if (!ngon.delete(e.pointerId)) return;
      if (sua) {
        const k = keo && keo.manh;
        if (k && keo.xa) {
          hinh[k.i] = k.goc;
          /* thả đè lên mảnh khác thì lùi lại tới chỗ vừa chạm */
          const t = e.type === 'pointerup' ? diToiDa(k.i, k.dx, k.dy, true) : 0;
          if (t) doi(k.i, k.dx * t, k.dy * t); else capNhatXau();
        }
        keo = null;
        return;
      }
      if (e.type === 'pointerup' && keo && !keo.xa && keo.nut === 0 && duLieu) {
        const m = manhTai(...toaDo(e));
        boChon = m && khoa(m) !== boChon ? khoa(m) : null;
        ve();
        khiChon(boChon ? m : null);
      }
    };
    cv.addEventListener('pointerup', tha);
    cv.addEventListener('pointercancel', tha);
    cv.addEventListener('pointerleave', anNhan);
    cv.addEventListener('keydown', (e) => {
      if (sua && sua.chon !== null) {
        const b = e.shiftKey ? 10 : 1, d = { ArrowLeft: [-b, 0], ArrowRight: [b, 0], ArrowUp: [0, b], ArrowDown: [0, -b] }[e.key];
        if (d) { const t = diToiDa(sua.chon, d[0], d[1], true); doi(sua.chon, d[0] * t, d[1] * t); e.preventDefault(); return; }
      }
      if (sua && (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') { hoanTac(); e.preventDefault(); return; }
      const buoc = { ArrowLeft: [80, 0], ArrowRight: [-80, 0], ArrowUp: [0, 80], ArrowDown: [0, -80] }[e.key];
      if (buoc) { daChinh = true; ox += buoc[0]; oy += buoc[1]; ghim(); ve(); }
      else if (e.key === '+' || e.key === '=') phong(1.3);
      else if (e.key === '-') phong(1 / 1.3);
      else if (e.key === '0') vuaKhung();
      else return;
      e.preventDefault();
    });
    new ResizeObserver(() => doKhung(false)).observe(khung);
    matchMedia('(prefers-color-scheme: dark)').addEventListener('change', ve);
  }

  /* khoa: cùng một sơ đồ (kết quả tạm vừa tốt lên) thì giữ mức phóng, vị trí và bộ đang chọn */
  function hien(dl, thuTuCo, khoaMoi) {
    sua = null;
    khung.classList.remove('dang-sua');
    const cungCho = dl && duLieu && khoaMoi !== undefined && khoaMoi === khoaXem;
    const cu = cungCho && daChinh && rong ? { he: ti / tiNho, x: (rong / 2 - ox) / ti, y: (cao / 2 - oy) / ti } : null;
    if (!cungCho) { boChon = null; daChinh = false; khiChon(null); }
    duLieu = dl; cacCo = thuTuCo; khoaXem = dl ? khoaMoi : null;
    hinh = dl ? dl.manh.map(taoDuong) : [];
    if (boChon && !hinh.some((h) => khoa(h.m) === boChon)) { boChon = null; khiChon(null); }
    anNhan();
    if (!dl) { ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, cv.width, cv.height); return; }
    doKhung(true);
    if (cu) {
      ti = Math.min(Math.max(cu.he * tiNho, tiNho), tiNho * 60);
      ox = rong / 2 - cu.x * ti; oy = cao / 2 - cu.y * ti;
      ghim(); ve();
    }
  }

  function vuaKhung() { if (!duLieu) return; ti = tiNho; daChinh = false; ghim(); ve(); anNhan(); }
  function doiToMau(kieu) { toTheo = kieu; ve(); }
  const xemHienTai = () => ({ ti, ox, oy });

  return { khoiTao, hien, vuaKhung, phong, doiToMau, xemHienTai, batSua, tatSua, hoanTac, daySat, quay, layDoi };
})();
