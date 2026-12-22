/* Khung xem một sơ đồ: vẽ canvas, phóng to, kéo, rê chuột, bấm chọn bộ. */
const SoDo = (() => {
  let khung, cv, ctx, nhan, duLieu = null, hinh = [], cacCo = [];
  let ti = 1, ox = 0, oy = 0, tiNho = 1, tiCao = 1, toTheo = 'co', boChon = null;
  let rong = 0, cao = 0, khiChon = () => {};
  const ngon = new Map();
  let keo = null;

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
      ctx.fillStyle = mauCua(h.m)[0];
      ctx.fill(h.p);
      ctx.strokeStyle = chon ? css.getPropertyValue('--chu').trim() : 'rgba(0,0,0,.55)';
      ctx.lineWidth = (chon ? 2.5 : 1) / ti;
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
    ctx.font = '600 11px system-ui, sans-serif';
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
    ox = x - (x - ox) * moi / ti;
    oy = y - (y - oy) * moi / ti;
    ti = moi;
    ghim(); ve(); anNhan();
  }

  function manhTai(x, y) {
    const px = (x - ox) / ti, py = (y - oy) / ti;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    for (let i = hinh.length - 1; i >= 0; i--) if (ctx.isPointInPath(hinh[i].p, px, py)) return hinh[i].m;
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
      if (e.shiftKey) { ox -= e.deltaY || e.deltaX; ghim(); ve(); return; }
      const [x, y] = toaDo(e);
      phong(Math.exp(-e.deltaY * (e.deltaMode ? 0.05 : 0.0016)), x, y);
    }, { passive: false });

    cv.addEventListener('mousedown', (e) => { if (e.button === 1) e.preventDefault(); });
    cv.addEventListener('pointerdown', (e) => {
      if (e.button > 1) return;
      try { cv.setPointerCapture(e.pointerId); } catch (err) { /* bỏ qua */ }
      ngon.set(e.pointerId, toaDo(e));
      keo = ngon.size === 1 ? { dau: toaDo(e), xa: false, nut: e.button } : { xa: true };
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
      if (ngon.size === 2) {
        const khac = [...ngon].find(([id]) => id !== e.pointerId)[1];
        const truoc = Math.hypot(cu[0] - khac[0], cu[1] - khac[1]);
        const sau = Math.hypot(p[0] - khac[0], p[1] - khac[1]);
        ox += (p[0] - cu[0]) / 2; oy += (p[1] - cu[1]) / 2;
        if (truoc > 0) phong(sau / truoc, (p[0] + khac[0]) / 2, (p[1] + khac[1]) / 2);
      } else {
        ox += p[0] - cu[0]; oy += p[1] - cu[1];
        if (keo && keo.dau && Math.hypot(p[0] - keo.dau[0], p[1] - keo.dau[1]) > 6) keo.xa = true;
        ghim(); ve(); anNhan();
      }
      ngon.set(e.pointerId, p);
    });
    const tha = (e) => {
      if (!ngon.delete(e.pointerId)) return;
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
      const buoc = { ArrowLeft: [80, 0], ArrowRight: [-80, 0], ArrowUp: [0, 80], ArrowDown: [0, -80] }[e.key];
      if (buoc) { ox += buoc[0]; oy += buoc[1]; ghim(); ve(); }
      else if (e.key === '+' || e.key === '=') phong(1.3);
      else if (e.key === '-') phong(1 / 1.3);
      else if (e.key === '0') vuaKhung();
      else return;
      e.preventDefault();
    });
    new ResizeObserver(() => doKhung(false)).observe(khung);
    matchMedia('(prefers-color-scheme: dark)').addEventListener('change', ve);
  }

  function hien(dl, thuTuCo) {
    duLieu = dl; cacCo = thuTuCo; boChon = null;
    hinh = dl ? dl.manh.map(taoDuong) : [];
    anNhan();
    khiChon(null);
    if (!dl) { ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, cv.width, cv.height); return; }
    doKhung(true);
  }

  function vuaKhung() { if (!duLieu) return; ti = tiNho; ghim(); ve(); anNhan(); }
  function doiToMau(kieu) { toTheo = kieu; ve(); }

  /* Hình tĩnh để in */
  function hinhIn(dl, thuTuCo) {
    const svg = el('svg:svg', { viewBox: `-10 -10 ${dl.dai_mm + 20} ${dl.W + 20}`, class: 'so-do-in', role: 'img', 'aria-label': 'Hình sơ đồ' });
    const co = Math.max(40, dl.W / 28);
    svg.append(el('svg:rect', { x: 0, y: 0, width: dl.dai_mm, height: dl.W, fill: '#fff', stroke: '#000', 'stroke-width': 6 }));
    for (const m of dl.manh) {
      const i = Math.max(0, thuTuCo.indexOf(m.co)) % MAU_CO.length;
      const chung = { fill: MAU_CO[i], stroke: '#000', 'stroke-width': 3 };
      let cx, cy;
      if (m.tam) {
        cx = m.tam[0]; cy = dl.W - m.tam[1];
        svg.append(el('svg:circle', { ...chung, cx, cy, r: m.r }));
      } else {
        const xs = m.dinh.map((d) => d[0]), ys = m.dinh.map((d) => dl.W - d[1]);
        cx = (Math.min(...xs) + Math.max(...xs)) / 2; cy = (Math.min(...ys) + Math.max(...ys)) / 2;
        svg.append(el('svg:polygon', { ...chung, points: m.dinh.map(([x, y]) => x + ',' + (dl.W - y)).join(' ') }));
        if (Math.max(...xs) - Math.min(...xs) < co * 2 || Math.max(...ys) - Math.min(...ys) < co) continue;
      }
      svg.append(el('svg:text', { x: cx, y: cy, 'font-size': co, fill: CHU_TREN_MAU[i], 'text-anchor': 'middle', 'dominant-baseline': 'central', chu: String(m.co).slice(0, 6) }));
    }
    return svg;
  }

  return { khoiTao, hien, vuaKhung, phong, doiToMau, hinhIn };
})();
