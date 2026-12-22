/* Cột "Kết quả": theo dõi lần chạy, phương án, bảng, sơ đồ, lịch sử. */
(() => {
  let ma = null;           // mã lần chạy đang mở
  let viec = null;         // dữ liệu GET /api/jobs/<id>
  let chuKy = '';          // để biết kết quả có đổi không
  let chonTay = null;      // phương án người dùng tự bấm
  let soDoChon = null;
  let hen = null, luot = 0, dangHoi = false;
  const nhoSoDo = new Map();

  const url = (duoi) => `/api/jobs/${encodeURIComponent(ma)}${duoi}`;
  const quyDoi = () => Number($('quy-doi').value);
  const giaVai = () => { const g = docSo($('o-gia').value, true); return g > 0 ? g : 0; };
  const tien = (m) => giaVai() ? soVN(Math.round(m * giaVai())) + ' đ' : '';
  const dsPhuongAn = () => viec?.ket_qua?.phuong_an || [];
  const dangChay = () => viec && (viec.trang_thai === 'cho' || viec.trang_thai === 'chay');

  function nenChon() {
    const ds = dsPhuongAn();
    const xet = ds.filter((p) => p.id !== 'rieng');
    return (xet.length ? xet : ds).reduce((t, p) => {
      if (!t) return p;
      const a = p.tong_vai_m + p.so_lan_cat * quyDoi(), b = t.tong_vai_m + t.so_lan_cat * quyDoi();
      return a < b - 1e-9 || (Math.abs(a - b) <= 1e-9 && p.so_lan_cat < t.so_lan_cat) ? p : t;
    }, null);
  }
  const dangXem = () => dsPhuongAn().find((p) => p.id === chonTay) || nenChon();
  const tenPhuongAn = (p) => p.id === 'rieng' ? 'Cách thường' : `${p.so_lan_cat} lần cắt`;
  const cacCo = () => (viec?.don?.co || []).map((c) => c.ten);

  function nhanCua(p) {
    const ra = [];
    if (p === nenChon()) ra.push('Nên chọn');
    if (p.nhan?.includes('it_vai')) ra.push('Ít vải nhất');
    if (p.nhan?.includes('it_lan_cat')) ra.push('Ít lần cắt nhất');
    if (p.id === 'rieng') ra.push('Cách thường');
    return ra;
  }

  /* ---------- Theo dõi ---------- */
  function moDon(id) {
    luot++;
    clearTimeout(hen);
    ma = id; viec = null; chuKy = ''; chonTay = null; soDoChon = null;
    nhoSoDo.clear();
    dangHoi = false;
    SoDo.hien(null, []);
    $('in-so-do').textContent = '';
    $('mat-mang').hidden = true;
    $('loi-don').hidden = true;
    ['dau-don', 'tien-do', 'ket-qua'].forEach((k) => { $(k).hidden = true; });
    $('trong').hidden = !!id;
    $('dang-mo').hidden = !id;
    veLichSuChon();
    if (id) hoi();
  }

  async function hoi() {
    if (!ma || dangHoi) return;
    const l = luot;
    dangHoi = true;
    clearTimeout(hen);
    let tiep = true;
    try {
      const dl = await goi(url(''));
      if (l !== luot) return;
      const truoc = viec?.trang_thai;
      viec = dl;
      $('mat-mang').hidden = true;
      veDon();
      tiep = dangChay();
      if (truoc && truoc !== dl.trang_thai) {
        if (!dangChay()) $('thong-bao').textContent = { xong: 'Đã tính xong.', huy: 'Đã dừng.', loi: 'Không tính được.' }[dl.trang_thai] || '';
        taiLichSu();
      }
    } catch (e) {
      if (l !== luot) return;
      $('dang-mo').hidden = true;
      if (e.ma >= 400 && e.ma < 500) {
        tiep = false;
        ['dau-don', 'tien-do', 'ket-qua'].forEach((k) => { $(k).hidden = true; });
        $('loi-don').textContent = e.message;
        $('loi-don').hidden = false;
        $('trong').hidden = false;
      } else {
        $('mat-mang').textContent = 'Mất kết nối với máy chủ. Trang sẽ tự thử lại.';
        $('mat-mang').hidden = false;
      }
    } finally {
      if (l === luot) {
        dangHoi = false;
        if (tiep && !window.XEM_THU) hen = setTimeout(hoi, document.hidden ? 5000 : 1500);
      }
    }
  }

  function phutGiay(g) {
    g = Math.max(0, Math.round(g));
    return g >= 60 ? `${Math.floor(g / 60)} phút ${g % 60} giây` : `${g} giây`;
  }

  function veDon() {
    const d = viec.don || {}, cd = d.cai_dat || {};
    $('dang-mo').hidden = true;
    $('trong').hidden = true;
    $('dau-don').hidden = false;
    $('ten-don').textContent = viec.ten;
    const phan = [(d.co || []).map((c) => `${c.ten}: ${soVN(c.so_luong)}`).join(', ')];
    if (cd.kho_mm) phan.push(`khổ ${soVN(cd.kho_mm / 10)} cm`);
    if (cd.dai_ban_mm) phan.push(`bàn ${soVN(cd.dai_ban_mm / 1000, cd.dai_ban_mm % 1000 ? 1 : 0)} m`);
    if (cd.huong) phan.push((TEN_HUONG[cd.huong] || cd.huong).toLowerCase());
    $('tom-don').textContent = phan.filter(Boolean).join(' · ');

    const chay = dangChay();
    $('tien-do').hidden = !chay;
    if (chay) {
      const cho = viec.trang_thai === 'cho';
      const buoc = cho
        ? (viec.vi_tri_cho > 0 ? `Đang chờ tới lượt. Còn ${viec.vi_tri_cho} đơn phía trước.` : 'Đang chờ tới lượt.')
        : (viec.buoc || 'Đang tính…');
      if ($('buoc').textContent !== buoc) $('buoc').textContent = buoc;
      const td = Math.round(Math.min(1, Math.max(0, viec.tien_do || 0)) * 100);
      $('thanh').value = cho ? 0 : td;
      $('phan-tram').textContent = cho ? '' : td + '%';
      $('con-lai').textContent = cho ? '' : `Còn tối đa khoảng ${phutGiay(viec.giay_toi_da - viec.giay_da_chay)}.`;
      $('nut-dung').hidden = !!window.XEM_THU;
    }

    const loi = $('loi-don');
    loi.hidden = true;
    if (viec.trang_thai === 'loi' || viec.loi) {
      loi.textContent = viec.loi || 'Không tính được đơn này.';
      loi.hidden = false;
    } else if (viec.trang_thai === 'huy') {
      loi.textContent = dsPhuongAn().length ? 'Bạn đã dừng giữa chừng. Dưới đây là kết quả tốt nhất tìm được tới lúc dừng.' : 'Bạn đã dừng trước khi có kết quả.';
      loi.hidden = false;
    }

    const cb = $('canh-bao');
    const chuCb = JSON.stringify(viec.canh_bao || []);
    if (cb.dataset.chu !== chuCb) {
      cb.dataset.chu = chuCb;
      cb.textContent = '';
      (viec.canh_bao || []).forEach((c) => cb.append(el('li', { chu: c })));
    }
    cb.hidden = !(viec.canh_bao || []).length;

    const co = dsPhuongAn().length > 0;
    $('ket-qua').hidden = !co;
    $('tam-thoi').hidden = !(co && (chay || viec.ket_qua.ban_tam));
    $('tam-thoi').textContent = chay ? 'Tạm thời, đang cải thiện' : 'Kết quả tạm, chưa tính hết';
    if (!co && viec.trang_thai === 'xong') { loi.textContent = 'Không tìm được phương án nào cho đơn này.'; loi.hidden = false; }
    const moi = co ? JSON.stringify(viec.ket_qua.phuong_an) : '';
    const trangThai = moi + '|' + viec.trang_thai;
    if (trangThai !== chuKy) {
      if (chuKy.split('|')[0] !== moi) nhoSoDo.clear();
      chuKy = trangThai;
      if (co) veKetQua();
    }
  }

  /* ---------- Kết quả ---------- */
  function cauSoSanh(p) {
    const r = dsPhuongAn().find((x) => x.id === 'rieng');
    if (!r) return '';
    if (p === r) return 'Đây là cách thường: mỗi cỡ một sơ đồ riêng.';
    const dm = Math.round((p.tong_vai_m - r.tong_vai_m) * 10) / 10, dl = p.so_lan_cat - r.so_lan_cat;
    let chu = `Cách thường (mỗi cỡ cắt riêng): ${r.so_lan_cat} lần cắt, ${met(r.tong_vai_m)}. So với cách đó: `;
    const lan = dl < 0 ? `bớt ${-dl} lần cắt` : dl > 0 ? `thêm ${dl} lần cắt` : 'bằng số lần cắt';
    const vai = dm < 0 ? `đỡ ${met(-dm)} vải` : dm > 0 ? `tốn thêm ${met(dm)} vải` : 'vải bằng nhau';
    chu += `${lan}, ${vai}${dm && giaVai() ? ` (khoảng ${tien(Math.abs(dm))})` : ''}.`;
    if (dl >= 0 && dm >= 0 && (dl || dm)) chu += ' Với đơn này, cách thường tốt hơn.';
    return chu;
  }

  function veKetLuan() {
    const p = dangXem(), goiY = nenChon();
    $('ket-luan').textContent = p === goiY && p.id !== 'rieng'
      ? `Nên dùng ${p.so_lan_cat} lần cắt, hết ${met(p.tong_vai_m)} vải.`
      : p.id === 'rieng'
        ? `Cách thường: ${p.so_lan_cat} lần cắt, hết ${met(p.tong_vai_m)} vải.`
        : `Đang xem: ${p.so_lan_cat} lần cắt, hết ${met(p.tong_vai_m)} vải.`;
    $('tien-vai').textContent = giaVai() ? `Tiền vải khoảng ${tien(p.tong_vai_m)}.` : '';
    $('so-sanh').textContent = cauSoSanh(p);
    $('ve-goi-y').hidden = p === goiY;
    const q = quyDoi();
    $('chu-quy-doi').textContent = met(q);
    $('tien-quy-doi').textContent = giaVai() && q ? `(khoảng ${tien(q)})` : '';
    $('quy-doi').setAttribute('aria-valuetext', met(q));
  }

  function veThe() {
    const vung = $('cac-the'), xem = dangXem();
    const dangFocus = vung.contains(document.activeElement) ? document.activeElement.dataset.ma : null;
    vung.textContent = '';
    dsPhuongAn().forEach((p) => {
      const nut = el('button', { type: 'button', class: 'the-pa', 'data-ma': p.id, 'aria-pressed': String(p === xem), onclick: () => chonPhuongAn(p.id) },
        el('span', { class: 'the-nhan' }, nhanCua(p).map((n) => el('span', { class: n === 'Nên chọn' ? 'nhan chinh' : 'nhan', chu: n }))),
        el('strong', { chu: `${p.so_lan_cat} lần cắt` }),
        el('span', { class: 'the-vai', chu: met(p.tong_vai_m) }),
        el('span', { class: 'mo-ta', chu: `Độ phủ ${phanTram(p.do_phu)}` }),
        giaVai() ? el('span', { class: 'mo-ta', chu: tien(p.tong_vai_m) }) : null);
      vung.append(nut);
      if (dangFocus === p.id) nut.focus({ preventScroll: true });
    });
    $('khoi-phuong-an').classList.toggle('mot', dsPhuongAn().length < 2);
    /* Chỉ có một phương án để chọn thì thanh kéo không có tác dụng */
    $('khoi-quy-doi').hidden = dsPhuongAn().filter((p) => p.id !== 'rieng').length < 2;
  }

  function veBieuDo() {
    const ds = dsPhuongAn(), khung = $('khung-bieu-do'), svg = $('bieu-do');
    khung.hidden = ds.length < 2;
    svg.textContent = '';
    if (ds.length < 2 || !khung.clientWidth) return;
    const W = Math.min(khung.clientWidth, 620), H = 210, l = 52, r = 20, t = 12, b = 42;
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    svg.setAttribute('width', W);
    svg.setAttribute('height', H);
    const xs = ds.map((p) => p.so_lan_cat), ys = ds.map((p) => p.tong_vai_m);
    const x0 = Math.min(...xs), x1 = Math.max(...xs);
    let y0 = Math.min(...ys), y1 = Math.max(...ys);
    const dem = Math.max((y1 - y0) * 0.15, y1 * 0.005, 0.2);
    y0 = Math.max(0, y0 - dem); y1 += dem;
    const X = (v) => x1 === x0 ? (l + W - r) / 2 : l + 16 + (v - x0) / (x1 - x0) * (W - l - r - 32);
    const Y = (v) => t + (y1 - v) / (y1 - y0) * (H - t - b);
    const le = y1 - y0 < 4 ? 1 : 0;
    for (let i = 0; i <= 3; i++) {
      const v = y0 + (y1 - y0) * i / 3;
      svg.append(el('svg:line', { x1: l, x2: W - r, y1: Y(v), y2: Y(v), class: 'luoi' }),
        el('svg:text', { x: l - 8, y: Y(v) + 4, 'text-anchor': 'end', chu: soVN(v, le) + ' m' }));
    }
    const moiX = Math.max(1, Math.ceil((x1 - x0) / 10));
    for (let v = x0; v <= x1; v += moiX) svg.append(el('svg:text', { x: X(v), y: H - b + 18, 'text-anchor': 'middle', chu: v }));
    svg.append(el('svg:text', { x: (l + W - r) / 2, y: H - 6, 'text-anchor': 'middle', chu: 'Số lần cắt' }));
    const chinh = ds.filter((p) => p.id !== 'rieng');
    svg.append(el('svg:polyline', { class: 'noi', points: chinh.map((p) => X(p.so_lan_cat) + ',' + Y(p.tong_vai_m)).join(' ') }));
    const xem = dangXem();
    ds.forEach((p) => {
      const chu = `${tenPhuongAn(p)}: ${p.so_lan_cat} lần cắt, ${met(p.tong_vai_m)}`;
      const g = el('svg:g', {
        class: 'diem' + (p.id === 'rieng' ? ' rieng' : '') + (p === xem ? ' chon' : ''),
        tabindex: 0, role: 'button', 'aria-label': chu, 'aria-pressed': String(p === xem), 'data-ma': p.id,
        onclick: () => chonPhuongAn(p.id),
        onkeydown: (e) => {
          if (e.key !== 'Enter' && e.key !== ' ') return;
          e.preventDefault();
          chonPhuongAn(p.id);
          svg.querySelector(`[data-ma="${CSS.escape(p.id)}"]`)?.focus();
        },
      }, el('svg:title', { chu }),
        el('svg:circle', { cx: X(p.so_lan_cat), cy: Y(p.tong_vai_m), r: 13, class: 'vung-bam' }),
        el('svg:circle', { cx: X(p.so_lan_cat), cy: Y(p.tong_vai_m), r: p === xem ? 8 : 6, class: 'cham' }));
      svg.append(g);
    });
    $('ghi-truc').textContent = (y0 > 0 ? 'Trục đứng là tổng vải, không bắt đầu từ 0.' : 'Trục đứng là tổng vải.') +
      (ds.some((p) => p.id === 'rieng') ? ' Chấm rỗng là cách thường.' : '');
  }

  const chamCo = (co) => el('span', { class: 'o-mau-co', style: `background:${MAU_CO[Math.max(0, cacCo().indexOf(co)) % 8]}`, 'aria-hidden': 'true' });
  const chuBo = (bo) => cacCo().filter((c) => bo[c]).concat(Object.keys(bo).filter((c) => !cacCo().includes(c) && bo[c]))
    .map((c) => el('span', { class: 'bo-co' }, chamCo(c), el('span', { chu: `${bo[c]} ${c}` })));

  function veBang() {
    const p = dangXem();
    $('ten-ke-hoach').textContent = `Kế hoạch cắt: ${tenPhuongAn(p).toLowerCase()}`;
    const than = $('than-bang');
    than.textContent = '';
    p.so_do.forEach((s, i) => {
      const lop = s.lop_tung_lan || [s.tong_lop];
      than.append(el('tr', { class: s.id === soDoChon ? 'chon' : '' },
        el('th', { scope: 'row' }, el('button', { type: 'button', class: 'nut-chu', chu: `Sơ đồ ${i + 1}`, onclick: () => { chonSoDo(s.id); $('khoi-so-do').scrollIntoView({ behavior: 'smooth', block: 'nearest' }); } })),
        el('td', { 'data-ten': 'Mỗi lớp có' }, el('span', { class: 'gia-tri' }, chuBo(s.bo))),
        el('td', { 'data-ten': 'Số lớp', class: 'so' }, el('span', { class: 'gia-tri' },
          el('span', { chu: soVN(s.tong_lop) }),
          lop.length > 1 ? el('small', { chu: ` (${lop.length} lần trải: ${lop.join(' + ')})` }) : null)),
        el('td', { 'data-ten': 'Dài sơ đồ', class: 'so', chu: soVN(s.dai_mm / 1000, 2) + ' m' }),
        el('td', { 'data-ten': 'Độ phủ', class: 'so', chu: phanTram(s.do_phu) }),
        el('td', { 'data-ten': 'Vải', class: 'so', chu: met(s.vai_m) })));
    });
    const dong = (viec.don?.co || []).map((c) => {
      const cat = p.so_do.reduce((a, s) => a + (s.bo[c.ten] || 0) * s.tong_lop, 0);
      const du = cat - c.so_luong;
      return el('li', {}, chamCo(c.ten), el('span', {
        chu: `Cỡ ${c.ten}: cắt ${soVN(cat)} / đặt ${soVN(c.so_luong)}` + (du > 0 ? `, dư ${soVN(du)}` : du < 0 ? `, thiếu ${soVN(-du)}` : ', đủ'),
      }));
    });
    const tongDat = (viec.don?.co || []).reduce((a, c) => a + c.so_luong, 0);
    const tongCat = p.so_do.reduce((a, s) => a + Object.values(s.bo).reduce((x, y) => x + y, 0) * s.tong_lop, 0);
    $('tong-ket').textContent = `Tổng: cắt ${soVN(tongCat)} bộ / đặt ${soVN(tongDat)} bộ · ${p.so_lan_cat} lần cắt · ${met(p.tong_vai_m)} vải · độ phủ ${phanTram(p.do_phu)}`;
    const ds = $('du-tung-co');
    ds.textContent = '';
    ds.append(...dong);
  }

  /* ---------- Sơ đồ ---------- */
  function taiSoDo(id) {
    const khoa = id;
    if (!nhoSoDo.has(khoa)) {
      const hua = goi(url(`/so-do/${encodeURIComponent(id)}.json`));
      nhoSoDo.set(khoa, hua);
      hua.catch(() => nhoSoDo.delete(khoa));
    }
    return nhoSoDo.get(khoa);
  }

  async function chonSoDo(id) {
    soDoChon = id;
    const p = dangXem(), l = luot, i = p.so_do.findIndex((s) => s.id === id), s = p.so_do[i];
    $('than-bang').querySelectorAll('tr').forEach((tr, k) => tr.classList.toggle('chon', k === i));
    const tabs = $('chon-so-do');
    tabs.querySelectorAll('button').forEach((b, k) => b.setAttribute('aria-pressed', String(k === i)));
    $('mo-ta-so-do').textContent = `Sơ đồ ${i + 1}: dài ${soVN(s.dai_mm / 1000, 2)} m, trải ${soVN(s.tong_lop)} lớp.`;
    const tai = $('tai-so-do');
    tai.hidden = !!window.XEM_THU;
    $('tai-svg').href = url(`/so-do/${encodeURIComponent(id)}.svg`);
    $('tai-dxf').href = url(`/so-do/${encodeURIComponent(id)}.dxf`);
    $('loi-so-do').textContent = '';
    try {
      const dl = await taiSoDo(id);
      if (l !== luot || soDoChon !== id) return;
      veChuGiai(dl);
      SoDo.hien(dl, cacCo());
    } catch (e) {
      if (l !== luot || soDoChon !== id) return;
      SoDo.hien(null, []);
      $('loi-so-do').textContent = 'Chưa mở được hình sơ đồ: ' + e.message;
    }
  }

  function veChuGiai(dl) {
    const cg = $('chu-giai');
    cg.textContent = '';
    const muc = (mau, chu) => cg.append(el('li', {}, el('span', { class: 'o-mau-co', style: `background:${mau}` }), el('span', { chu })));
    if ($('to-huong').getAttribute('aria-pressed') === 'true') {
      muc(MAU_CO[0], 'Quay xuôi (→)');
      muc(MAU_CO[1], 'Quay ngược (←)');
    } else cacCo().filter((c) => dl.manh.some((m) => m.co === c)).forEach((c) => muc(MAU_CO[cacCo().indexOf(c) % 8], 'Cỡ ' + c));
  }

  async function veHinhIn() {
    const p = dangXem(), l = luot, vung = $('in-so-do');
    try {
      const ds = await Promise.all(p.so_do.map((s) => taiSoDo(s.id)));
      if (l !== luot || dangXem() !== p) return;
      vung.textContent = '';
      ds.forEach((dl, i) => {
        const s = p.so_do[i];
        vung.append(el('figure', {},
          el('figcaption', { chu: `Sơ đồ ${i + 1}: ${cacCo().filter((c) => s.bo[c]).map((c) => `${s.bo[c]} ${c}`).join(', ')} · ${s.tong_lop} lớp · dài ${soVN(s.dai_mm / 1000, 2)} m` }),
          SoDo.hinhIn(dl, cacCo())));
      });
    } catch (e) { vung.textContent = 'Không tải được hình sơ đồ để in.'; }
  }

  function veChiTiet() {
    const p = dangXem();
    veBang();
    const tabs = $('chon-so-do');
    tabs.textContent = '';
    p.so_do.forEach((s, i) => tabs.append(el('button', { type: 'button', chu: `Sơ đồ ${i + 1}`, onclick: () => chonSoDo(s.id) })));
    tabs.hidden = p.so_do.length < 2;
    if (!p.so_do.some((s) => s.id === soDoChon)) soDoChon = p.so_do[0]?.id;
    if (soDoChon) chonSoDo(soDoChon);
    $('tai-csv').hidden = $('tai-json').hidden = !!window.XEM_THU;
    $('tai-csv').href = url(`/${encodeURIComponent(p.id)}.csv`);
    $('tai-json').href = url('/ket-qua.json');
    if (!dangChay()) veHinhIn(); else $('in-so-do').textContent = '';
    $('nut-in').disabled = dangChay();
  }

  function veKetQua() {
    veKetLuan(); veThe(); veBieuDo(); veChiTiet();
  }

  function chonPhuongAn(id) {
    chonTay = id;
    soDoChon = null;
    veKetQua();
  }

  function doiUuTien() {
    const truoc = dangXem()?.id;
    chonTay = null;
    veKetLuan(); veThe(); veBieuDo();
    if (dangXem()?.id !== truoc) { soDoChon = null; veChiTiet(); }
  }

  /* ---------- Lịch sử ---------- */
  const TRANG_THAI = { cho: 'Đang chờ', chay: 'Đang tính', xong: 'Xong', loi: 'Lỗi', huy: 'Đã dừng' };

  async function taiLichSu() {
    try {
      const ds = await goi('/api/jobs');
      const vung = $('ds-cu');
      vung.textContent = '';
      $('so-cu').textContent = `(${ds.length})`;
      if (!ds.length) vung.append(el('li', { class: 'mo-ta', chu: 'Chưa có lần chạy nào.' }));
      ds.forEach((d) => vung.append(dongLichSu(d)));
      veLichSuChon();
      return ds;
    } catch (e) {
      $('ds-cu').textContent = '';
      $('ds-cu').append(el('li', { class: 'mo-ta', chu: 'Không tải được danh sách: ' + e.message }));
      return [];
    }
  }

  function dongLichSu(d) {
    const t = d.tom_tat;
    const luc = new Date(d.tao_luc).toLocaleString('vi-VN', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
    const li = el('li', { 'data-ma': d.id });
    const nutBen = el('div', { class: 'nut-ben' });
    const thuong = () => {
      nutBen.textContent = '';
      nutBen.append(el('button', { type: 'button', class: 'nut-phu', chu: 'Mở', 'aria-label': `Mở ${d.ten}`, onclick: () => { location.hash = 'don/' + encodeURIComponent(d.id); $('vung-ket-qua').scrollIntoView({ behavior: 'smooth' }); } }));
      if (!window.XEM_THU) nutBen.append(el('button', { type: 'button', class: 'nut-phu', chu: 'Xóa', 'aria-label': `Xóa ${d.ten}`, onclick: hoiXoa }));
    };
    function hoiXoa() {
      nutBen.textContent = '';
      const khong = el('button', { type: 'button', class: 'nut-phu', chu: 'Giữ lại', onclick: () => { thuong(); nutBen.lastElementChild.focus(); } });
      const co = el('button', {
        type: 'button', class: 'nut-phu nguy', chu: 'Xóa hẳn', onclick: async () => {
          co.disabled = true;
          try {
            await goi(`/api/jobs/${encodeURIComponent(d.id)}/xoa`, { method: 'POST' });
            if (d.id === ma) location.hash = '';
            taiLichSu();
          } catch (e) { thuong(); nutBen.append(el('span', { class: 'loi-o', chu: e.message })); }
        },
      });
      nutBen.append(el('span', { chu: 'Xóa lần này?' }), co, khong);
      khong.focus();
    }
    thuong();
    li.append(el('div', { class: 'tt-cu' },
      el('strong', { chu: d.ten }),
      el('span', { class: 'mo-ta', chu: [luc, TRANG_THAI[d.trang_thai] || d.trang_thai, `${soVN(d.tong_bo)} bộ`, t ? `${t.so_lan_cat} lần cắt, ${met(t.tong_vai_m)}` : ''].filter(Boolean).join(' · ') })),
      nutBen);
    return li;
  }

  function veLichSuChon() {
    $('ds-cu').querySelectorAll('li[data-ma]').forEach((li) => li.classList.toggle('chon', li.dataset.ma === ma));
  }

  function maTrenDiaChi() {
    const m = location.hash.match(/^#don\/(.+)$/);
    return m ? decodeURIComponent(m[1]) : null;
  }

  async function batDau() {
    $('loi-khoi-dong').hidden = true;
    let ch;
    try { ch = await goi('/api/cau-hinh'); }
    catch (e) {
      $('chu-khoi-dong').textContent = e.message + ' Kiểm tra máy chủ rồi bấm thử lại.';
      $('loi-khoi-dong').hidden = false;
      return;
    }
    Nhap.khoiTao(ch, async (don) => {
      const { id } = await goi('/api/jobs', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(don) });
      location.hash = 'don/' + encodeURIComponent(id);
      taiLichSu();
      $('vung-ket-qua').scrollIntoView({ behavior: 'smooth' });
    });
    $('bieu-mau').hidden = false;
    $('don-mau').disabled = false;
    addEventListener('hashchange', () => { if (maTrenDiaChi() !== ma) moDon(maTrenDiaChi()); });
    const ds = await taiLichSu();
    if (maTrenDiaChi()) moDon(maTrenDiaChi());
    else if (window.XEM_THU && ds.length) location.hash = 'don/' + encodeURIComponent(ds[0].id);
  }

  $('xem-thu').hidden = !window.XEM_THU;
  SoDo.khoiTao($('khung-so-do'), (m) => {
    $('bo-chon').textContent = m ? `Đang làm nổi bộ số ${m.bo}, cỡ ${m.co}. Bấm lại để bỏ.` : 'Bấm vào một mảnh để làm nổi cả bộ.';
  });
  $('phong-to').addEventListener('click', () => SoDo.phong(1.5));
  $('thu-nho').addEventListener('click', () => SoDo.phong(1 / 1.5));
  $('vua-khung').addEventListener('click', SoDo.vuaKhung);
  [['to-co', 'co'], ['to-huong', 'huong']].forEach(([id, kieu]) => $(id).addEventListener('click', async () => {
    $('to-co').setAttribute('aria-pressed', String(kieu === 'co'));
    $('to-huong').setAttribute('aria-pressed', String(kieu === 'huong'));
    SoDo.doiToMau(kieu);
    if (soDoChon) taiSoDo(soDoChon).then(veChuGiai, () => {});
  }));
  $('quy-doi').addEventListener('input', () => { if (dsPhuongAn().length) doiUuTien(); });
  $('o-gia').addEventListener('input', () => { if (dsPhuongAn().length) { veKetLuan(); veThe(); } });
  $('ve-goi-y').addEventListener('click', () => { chonTay = null; soDoChon = null; veKetQua(); });
  $('nut-in').addEventListener('click', async () => { await veHinhIn(); print(); });
  $('nut-dung').addEventListener('click', async () => {
    $('nut-dung').disabled = true;
    try { await goi(url('/huy'), { method: 'POST' }); clearTimeout(hen); hoi(); }
    catch (e) { $('loi-don').textContent = e.message; $('loi-don').hidden = false; }
    finally { $('nut-dung').disabled = false; }
  });
  $('don-mau').addEventListener('click', Nhap.donMau);
  $('thu-lai').addEventListener('click', batDau);
  document.addEventListener('visibilitychange', () => { if (!document.hidden && dangChay()) hoi(); });
  addEventListener('online', () => { if (ma && (!viec || dangChay())) hoi(); });
  let rongCu = 0;
  new ResizeObserver(() => {
    const w = $('khung-bieu-do').clientWidth;
    if (w && w !== rongCu) { rongCu = w; if (dsPhuongAn().length) veBieuDo(); }
  }).observe($('khung-bieu-do'));
  batDau();
})();
