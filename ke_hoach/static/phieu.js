/* Phiếu cắt để in: bảng từng lần cắt, tổng từng cỡ, hình từng sơ đồ (A4 ngang). */
const Phieu = (() => {
  const vung = () => $('phieu');

  function xoa() {
    vung().textContent = '';
    document.body.classList.remove('co-phieu');
  }

  function loi(chu) {
    xoa();
    vung().append(el('p', { chu }));
  }

  /* Trọng tâm diện tích, để chữ nằm trong mảnh */
  function tam(ds) {
    let a = 0, x = 0, y = 0;
    ds.forEach(([x1, y1], i) => {
      const [x2, y2] = ds[(i + 1) % ds.length], c = x1 * y2 - x2 * y1;
      a += c; x += (x1 + x2) * c; y += (y1 + y2) * c;
    });
    return a ? [x / (3 * a), y / (3 * a)] : ds[0];
  }

  /* Hình một sơ đồ; chữ cao chừng 2,6 mm trên giấy bất kể sơ đồ dài ngắn */
  function hinh(dl, co) {
    const svg = el('svg:svg', { viewBox: `-10 -10 ${dl.dai_mm + 20} ${dl.W + 20}`, class: 'so-do-in', role: 'img', 'aria-label': 'Hình sơ đồ' });
    const tiLe = Math.min(277 / (dl.dai_mm + 20), 165 / (dl.W + 20));   // mm trên giấy cho 1 mm vải
    const fs = 2.6 / tiLe;
    svg.append(el('svg:rect', { x: 0, y: 0, width: dl.dai_mm, height: dl.W, fill: '#fff', stroke: '#000', 'stroke-width': 0.4 / tiLe }));
    const chu = [];
    for (const m of dl.manh) {
      const i = Math.max(0, co.indexOf(m.co)) % MAU_CO.length;
      const chung = { fill: MAU_CO[i], stroke: '#000', 'stroke-width': 0.15 / tiLe };
      let cx, cy, w, h;
      if (m.tam) {
        cx = m.tam[0]; cy = dl.W - m.tam[1]; w = h = 2 * m.r;
        svg.append(el('svg:circle', { ...chung, cx, cy, r: m.r }));
      } else {
        const ds = m.dinh.map(([x, y]) => [x, dl.W - y]);
        const xs = ds.map((d) => d[0]), ys = ds.map((d) => d[1]);
        w = Math.max(...xs) - Math.min(...xs); h = Math.max(...ys) - Math.min(...ys);
        [cx, cy] = tam(ds);
        svg.append(el('svg:polygon', { ...chung, points: ds.map((d) => d.join(',')).join(' ') }));
      }
      const ten = String(m.co).slice(0, 6);
      const rong = (t) => t.length * fs * 0.6;
      /* đủ chỗ thì ghi cỡ và số bộ, chật hơn thì chỉ ghi cỡ, chật nữa thì thôi */
      const day = `${ten}·${m.bo}`;
      const ghi = w > rong(day) * 1.25 && h > fs * 1.3 ? day : w > rong(ten) * 1.2 && h > fs * 1.2 ? ten : null;
      if (ghi) chu.push(el('svg:text', { x: cx, y: cy, 'font-size': fs, fill: CHU_TREN_MAU[i], 'text-anchor': 'middle', 'dominant-baseline': 'central', chu: ghi }));
    }
    svg.append(...chu);
    return svg;
  }

  const o = (the, chu, lop) => el(the, { class: lop, chu });

  /* hinh: dữ liệu so-do/<id>.json theo đúng thứ tự p.so_do */
  function ve({ viec, p, hinh: ds, tam: banTam, ketLuan }) {
    const goc = vung(), don = viec.don || {}, cd = don.cai_dat || {}, co = (don.co || []).map((c) => c.ten);
    const dau = cd.dau_ban_mm || 0;
    const gio = (t) => new Date(t).toLocaleString('vi-VN', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
    goc.textContent = '';
    document.body.classList.add('co-phieu');

    goc.append(el('h1', { chu: `Phiếu cắt: ${viec.ten}` }));
    goc.append(el('p', { chu: `Lập đơn ${gio(viec.tao_luc)} · in ${gio(Date.now())}` }));
    const vai = [];
    if (p.kho_cuon) vai.push('Khổ vải theo từng cuộn');
    else if (cd.kho_mm) vai.push(`Khổ vải ${soVN(cd.kho_mm / 10)} cm`);
    if (cd.dai_ban_mm) vai.push(`bàn dài ${soVN(cd.dai_ban_mm / 1000, cd.dai_ban_mm % 1000 ? 1 : 0)} m`);
    vai.push(`thừa hai đầu ${soVN(dau / 10, dau % 10 ? 1 : 0)} cm mỗi lớp`);
    if (cd.huong) vai.push((TEN_HUONG[cd.huong] || cd.huong).toLowerCase());
    if (cd.co_doc || cd.co_ngang) vai.push(`bù co dọc ${soVN(cd.co_doc || 0, cd.co_doc % 1 ? 1 : 0)}%, ngang ${soVN(cd.co_ngang || 0, cd.co_ngang % 1 ? 1 : 0)}%`);
    goc.append(el('p', { chu: vai.join(' · ') }));
    if (banTam) goc.append(el('p', { class: 'tam-in', chu: 'BẢN TẠM: máy chưa tính xong hoặc chưa tính hết. In lại khi có kết quả cuối.' }));
    goc.append(el('p', { class: 'ket-luan-in', chu: ketLuan }));

    const dauBang = [o('th', 'Lần cắt'), o('th', 'Sơ đồ'), o('th', 'Số lớp'), ...co.map((c) => o('th', `${c} mỗi lớp`)),
      o('th', 'Số bộ ra'), o('th', 'Dài trải (gồm thừa đầu)'), o('th', 'Đã cắt')];
    const than = el('tbody');
    let lan = 0, tongBo = 0, tongLop = 0;
    p.so_do.forEach((s, i) => {
      const moiLop = Object.values(s.bo).reduce((a, b) => a + b, 0);
      (s.lop_tung_lan || [s.tong_lop]).forEach((lop) => {
        lan++; tongBo += moiLop * lop; tongLop += lop;
        than.append(el('tr', {}, o('th', `Lần ${lan}`), o('td', `Sơ đồ ${s.stt ?? i + 1}`), o('td', soVN(lop)),
          ...co.map((c) => o('td', s.bo[c] ? soVN(s.bo[c]) : '–')),
          o('td', soVN(moiLop * lop)), o('td', soVN((s.dai_mm + dau) / 1000, 2) + ' m'),
          el('td', { class: 'o-danh-dau' }, el('span'))));
      });
    });
    goc.append(el('table', {}, el('thead', {}, el('tr', {}, dauBang)), than));
    goc.append(el('p', { chu: `Tổng: ${lan} lần cắt · ${soVN(tongLop)} lớp · ${soVN(tongBo)} bộ · ${met(p.tong_vai_m)} vải` }));

    const k = p.kho_cuon;
    if (k) {
      const kho = (mm) => soVN(mm / 10, mm % 10 ? 1 : 0) + ' cm', lop = (c) => k.cuon.find((x) => x.ten === c);
      goc.append(el('h2', { chu: 'Phiếu trải: lần nào lấy cuộn nào' }), el('table', {},
        el('thead', {}, el('tr', {}, ['Lần cắt', 'Sơ đồ', 'Khổ sơ đồ', 'Cuộn', 'Khổ cuộn', 'Số lớp', 'Đã trải'].map((c) => o('th', c)))),
        el('tbody', {}, k.phieu.flatMap((x, i) => x.cuon.map((c) => el('tr', {}, o('th', `Lần ${i + 1}`), o('td', `Sơ đồ ${x.so_do}`),
          o('td', kho(p.so_do.find((s) => s.stt === x.so_do).kho_mm)), o('td', c.cuon + (c.mo_do ? '*' : '')), o('td', kho(lop(c.cuon).kho_mm)), o('td', soVN(c.lop)), el('td', { class: 'o-danh-dau' }, el('span'))))))));
      if (k.phieu.some((x) => x.cuon.some((c) => c.mo_do))) goc.append(el('p', { chu: '* Phần còn lại của cuộn đã trải ở lần cắt trước: ghi tên cuộn lên đầu vải và giữ lại, đừng bỏ.' }));
      const cat = k.cuon.filter((c) => c.viec === 'tra_kho');
      if (cat.length) goc.append(el('p', { chu: `Cất lại kho: ${cat.map((c) => `${c.ten} còn ${met(c.con_m)}`).join(' · ')}` }));
    }

    const cat = (c) => p.so_do.reduce((a, s) => a + (s.bo[c] || 0) * s.tong_lop, 0) + (p.da_cat?.[c] || 0);
    const hang = (ten, f) => el('tr', {}, o('th', ten), ...(don.co || []).map((c) => o('td', f(c))));
    goc.append(el('h2', { chu: 'Tổng từng cỡ' }), el('table', { class: 'bang-tong' },
      el('thead', {}, el('tr', {}, o('th', 'Cỡ'), ...co.map((c) => o('th', c)))),
      el('tbody', {},
        hang('Đặt', (c) => soVN(c.so_luong)),
        hang(p.da_cat ? 'Đã cắt và sẽ cắt' : 'Cắt ra', (c) => soVN(cat(c.ten))),
        hang('Chênh', (c) => { const d = cat(c.ten) - c.so_luong; return d > 0 ? `dư ${soVN(d)}` : d < 0 ? `thiếu ${soVN(-d)}` : 'đủ'; }))));

    goc.append(el('h2', { chu: 'Hình sơ đồ (chữ trên mảnh: cỡ · số bộ)' }));
    ds.forEach((dl, i) => {
      const s = p.so_do[i];
      goc.append(el('figure', {},
        el('figcaption', { chu: `Sơ đồ ${s.stt ?? i + 1}: mỗi lớp ${co.filter((c) => s.bo[c]).map((c) => `${s.bo[c]} bộ ${c}`).join(', ')} · tổng ${soVN(s.tong_lop)} lớp · sơ đồ dài ${soVN(s.dai_mm / 1000, 2)} m` }),
        hinh(dl, co)));
    });
  }

  return { ve, xoa, loi };
})();
