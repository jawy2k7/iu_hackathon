/* Cột "Nhập đơn": rập, cỡ, vải, độ co, tùy chọn. */
const Nhap = (() => {
  let cauHinh = null;
  let rap = null;          // {kieu:'mau'|'pieces'|'sizes', mau, pieces, sizes}
  let dong = [];           // {ten, sl, dai, ngang, suaTiLe}
  let luotRap = 0;
  let fileDxf = null;     // file DXF đang chọn, để đọc lại khi đổi đơn vị
  let dangGui = false;
  let docDan = null, daoDan = false;
  let khiGui = () => {};

  /* ô: khóa cài đặt, hệ số đổi từ đơn vị trên trang sang đơn vị máy chủ, số nguyên */
  const CO2 = ['co_doc', 'co_ngang'];
  const haiWash = () => $('o-hai-wash').checked;
  const DUOI_2 = ' W2';     // tên dòng cỡ của mức wash thứ hai: "M W2"

  const O = {
    kho_mm: ['o-kho', 10, false, 'cm'], dai_ban_mm: ['o-ban', 1000, false, 'm'], max_lop: ['o-max-lop', 1, true, 'lớp'],
    co_doc: ['o-co-doc', 1, false, '%'], co_ngang: ['o-co-ngang', 1, false, '%'],
    max_lan_cat: ['o-max-lan', 1, true, 'lần'], max_bo: ['o-max-bo', 1, true, 'bộ'], min_lop: ['o-min-lop', 1, true, 'lớp'],
    cat_du: ['o-cat-du', 1, false, '%'], dau_ban_mm: ['o-dau-ban', 10, false, 'cm'],
    gia_cat_m: ['o-gia-cat-m', 1, false, 'm'], giu_m: ['o-giu', 1, false, 'm'],
  };

  const MO_TA_HUONG = {
    mot_chieu: 'Mọi mảnh quay cùng chiều. Cho vải tuyết, vải hoa một chiều.',
    moi_bo: 'Các mảnh của một bộ cùng chiều, bộ khác được quay ngược.',
    manh_180: 'Mảnh nào cũng được quay ngược. Cho vải trơn.',
    tu_do: 'Xoay mọi góc. Chỉ cho vải không có canh.',
  };

  function hinhHuong(id) {
    const svg = el('svg:svg', { viewBox: '0 0 64 32', width: 64, height: 32, 'aria-hidden': 'true', class: 'mui-ten' });
    const ten = (x, y, goc) => svg.append(el('svg:path', { d: 'M0-11 L6-2 H2 V11 H-2 V-2 H-6 Z', transform: `translate(${x} ${y}) rotate(${goc}) scale(.9)` }));
    if (id === 'mot_chieu') [12, 32, 52].forEach((x) => ten(x, 16, 0));
    else if (id === 'moi_bo') {
      ten(10, 16, 0); ten(22, 16, 0); ten(42, 16, 180); ten(54, 16, 180);
      svg.append(el('svg:path', { d: 'M32 3 V29', class: 'vach' }));
    } else if (id === 'manh_180') [[10, 0], [24, 180], [40, 0], [54, 180]].forEach(([x, g]) => ten(x, 16, g));
    else [[10, 20], [25, 115], [41, 235], [55, 310]].forEach(([x, g]) => ten(x, 16, g));
    return svg;
  }

  const huongChon = () => (document.querySelector('input[name="huong"]:checked') || {}).value;

  function datLoi(o, chu) {
    const cho = o.closest('[data-truong]');
    let p = cho.querySelector(':scope > .loi-o');
    if (!chu) {
      o.removeAttribute('aria-invalid');
      o.removeAttribute('aria-describedby');
      if (p) p.remove();
      return;
    }
    if (!p) { p = el('p', { class: 'loi-o', id: 'loi-' + Math.random().toString(36).slice(2, 8) }); cho.append(p); }
    p.textContent = chu;
    o.setAttribute('aria-invalid', 'true');
    o.setAttribute('aria-describedby', p.id);
  }

  function xoaHetLoi() {
    $('bieu-mau').querySelectorAll('[aria-invalid]').forEach((o) => datLoi(o, null));
    $('loi-gui').textContent = '';
  }

  /* ---------- Rập ---------- */
  function kiemManh(ds) {
    if (!Array.isArray(ds) || !ds.length) throw new Error('Không thấy mảnh rập nào trong file.');
    if (ds.length > 500) throw new Error('File có quá nhiều mảnh (hơn 500).');
    for (const p of ds) {
      const tron = typeof p?.radius === 'number' && p.radius > 0;
      const daGiac = Array.isArray(p?.vertices) && p.vertices.length >= 3 &&
        p.vertices.every((v) => Array.isArray(v) && Number.isFinite(v[0]) && Number.isFinite(v[1]));
      if (p?.id === undefined || !(Number.isInteger(p.quantity) && p.quantity > 0) || !(tron || daGiac))
        throw new Error('Có mảnh thiếu tên, số lượng hoặc hình. Kiểm tra lại file.');
    }
    return ds;
  }

  const cm = (mm) => soVN(mm / 10, mm < 100 ? 1 : 0);

  function hinhManh(p) {
    let hinh, hop, kt;
    if (p.radius) {
      hop = [-p.radius, -p.radius, 2 * p.radius, 2 * p.radius];
      hinh = el('svg:circle', { cx: 0, cy: 0, r: p.radius });
      kt = `ø ${cm(2 * p.radius)} cm`;
    } else {
      const xs = p.vertices.map((v) => v[0]), ys = p.vertices.map((v) => -v[1]);
      hop = [Math.min(...xs), Math.min(...ys), Math.max(...xs) - Math.min(...xs) || 1, Math.max(...ys) - Math.min(...ys) || 1];
      hinh = el('svg:polygon', { points: p.vertices.map((v) => v[0] + ',' + (-v[1])).join(' ') });
      kt = `${cm(hop[2])} × ${cm(hop[3])} cm`;
    }
    /* Chừa lề chừng 2 điểm ảnh quanh hình để nét vẽ không bị cắt */
    const le = 2 / Math.min(70 / hop[2], 40 / hop[3]);
    return el('figure', { title: `${p.id}: ${kt}` },
      el('svg:svg', { viewBox: [hop[0] - le, hop[1] - le, hop[2] + 2 * le, hop[3] + 2 * le].join(' '), 'aria-hidden': 'true' }, hinh),
      el('figcaption', { chu: `${p.id}${p.quantity > 1 ? ' ×' + p.quantity : ''}` }),
      el('small', { chu: kt }));
  }

  function hienManh() {
    const vung = $('hinh-rap');
    vung.textContent = '';
    $('tom-rap').textContent = '';
    if (!rap) return;
    const ds = rap.kieu === 'sizes' ? rap.sizes[0].pieces : rap.pieces;
    ds.slice(0, 60).forEach((p) => vung.append(hinhManh(p)));
    const tong = ds.reduce((a, p) => a + p.quantity, 0);
    let chu = `Một bộ có ${soVN(tong)} mảnh.`;
    if (rap.kieu === 'sizes') chu = `File có rập riêng cho ${rap.sizes.length} cỡ. Hình dưới là cỡ ${rap.sizes[0].size}. ` + chu;
    if (ds.length > 60) chu += ` Chỉ hiện 60 hình đầu.`;
    $('tom-rap').textContent = chu;
  }

  function hienNhacDxf(ds) {
    const o = $('nhac-dxf');
    o.textContent = '';
    o.hidden = !ds?.length;
    (ds || []).forEach((c) => o.append(el('li', { chu: c })));
  }

  function datRap(moi) {
    const truoc = rap && rap.kieu;
    rap = moi;
    if (moi && moi.kieu === 'sizes') {
      const cu = new Map(dong.map((d) => [d.ten, d.sl]));
      dong = moi.sizes.map((s) => ({ ten: s.size, sl: cu.get(s.size) || '', dai: '100', ngang: '100' }));
    } else if (truoc === 'sizes') {
      const cu = new Map(dong.map((d) => [d.ten, d.sl]));
      dong = ['S', 'M', 'L'].map((t) => dongMoi(t, cu.get(t) || ''));
    }
    hienNhacDxf(moi && moi.nhac);
    hienManh();
    veBang();
    capNhatNut();
    henHoiGoiY();
  }

  /* DXF do máy chủ đọc; trả về cùng dạng với file JSON nhiều cỡ */
  async function docDxf(f) {
    const byte = new Uint8Array(await f.arrayBuffer());
    let chu = '';
    for (let i = 0; i < byte.length; i += 32768) chu += String.fromCharCode(...byte.subarray(i, i + 32768));
    return goi('/api/doc-dxf', { method: 'POST', body: JSON.stringify({ b64: btoa(chu), don_vi: $('o-don-vi').value }) });
  }

  function capNhatNut() {
    $('nut-tinh').disabled = !!window.XEM_THU || dangGui || !rap;
    $('ghi-thieu-rap').hidden = !!rap || !!window.XEM_THU;
  }

  async function chonMau(id) {
    const luot = ++luotRap;
    rap = null;
    fileDxf = null;
    $('khung-don-vi').hidden = true;
    hienNhacDxf(null);
    hienManh();
    capNhatNut();
    $('tom-rap').textContent = 'Đang tải rập…';
    try {
      const dl = await goi('/api/mau/' + encodeURIComponent(id));
      if (luot !== luotRap) return;
      datRap({ kieu: 'mau', mau: id, pieces: dl.pieces });
      datLoi($('o-mau'), null);
    } catch (e) {
      if (luot === luotRap) { $('tom-rap').textContent = ''; datLoi($('o-mau'), e.message); }
    }
  }

  async function docFile(f) {
    const o = $('o-file');
    datLoi(o, null);
    if (!f) return;
    const luot = ++luotRap;
    const laDxf = /\.dxf$/i.test(f.name);
    if (f !== fileDxf) $('o-don-vi').value = 'tu_dong';
    fileDxf = laDxf ? f : null;
    $('khung-don-vi').hidden = !laDxf;
    try {
      if (f.size > 5e6) throw new Error('File lớn quá (hơn 5 MB).');
      let dl;
      if (laDxf) dl = await docDxf(f);
      else {
        try { dl = JSON.parse((await f.text()).replace(/^\uFEFF/, '')); }
        catch (e) { throw new Error('File này không đọc được. Cần file DXF hoặc JSON.'); }
      }
      if (luot !== luotRap) return;
      let moi;
      if (Array.isArray(dl?.sizes)) {
        const toiDa = laDxf ? 50 : cauHinh.gioi_han.so_co[1];  // file DXF thường có cả dải cỡ, đơn chỉ dùng những cỡ có số lượng
        if (!dl.sizes.length || dl.sizes.length > toiDa) throw new Error(`File cần có từ 1 đến ${toiDa} cỡ.`);
        const ten = new Set();
        const sizes = dl.sizes.map((s) => {
          const size = String(s?.size ?? '').trim();
          if (!size || ten.has(size)) throw new Error('Tên cỡ trong file bị trống hoặc trùng.');
          ten.add(size);
          return { size, pieces: kiemManh(s.pieces) };
        });
        moi = { kieu: 'sizes', sizes };
      } else moi = { kieu: 'pieces', pieces: kiemManh(dl?.pieces) };
      $('o-mau').value = '';
      moi.tenRap = f.name.slice(0, 80);
      if (laDxf) moi.nhac = dl.canh_bao;
      datRap(moi);
      datLoi($('o-mau'), null);
    } catch (e) {
      if (luot !== luotRap) return;
      /* File hỏng: bỏ luôn rập đang chọn để không tính nhầm rập cũ */
      $('o-mau').value = '';
      datRap(null);
      datLoi(o, e.message);
      o.value = '';
    }
  }

  /* ---------- Cỡ và số lượng ---------- */
  function tiLeSan(ten) {
    const t = (cauHinh?.ti_le_co || {})[String(ten).trim().toUpperCase()] || [1, 1];
    return t.map((x) => String(Math.round(x * 1000) / 10).replace('.', ','));
  }

  function dongMoi(ten, sl = '') {
    const [dai, ngang] = tiLeSan(ten);
    return { ten, sl: String(sl), dai, ngang };
  }

  const khoaCo = () => rap && rap.kieu === 'sizes';
  const coLa = (ten) => !!ten.trim() && !(cauHinh?.ti_le_co || {})[ten.trim().toUpperCase()];

  /* Cỡ không có tỉ lệ sẵn mà file chỉ có một rập: mở phần tỉ lệ và nhắc nhập */
  function nhacTiLe() {
    const la = khoaCo() ? [] : dong.filter((d) => coLa(d.ten) && !d.suaTiLe).map((d) => d.ten.trim());
    const p = $('nhac-ti-le');
    p.hidden = !la.length;
    p.textContent = la.length ? `Cỡ ${la.join(', ')} chưa có tỉ lệ sẵn, đang để 100% (bằng cỡ M). Nhập tỉ lệ dài, ngang ở phần dưới.` : '';
    if (la.length) $('nang-cao').open = true;
  }

  function veBang() {
    const bang = $('bang-co'), tl = $('bang-ti-le');
    bang.textContent = ''; tl.textContent = '';
    const khoa = khoaCo();
    dong.forEach((d, i) => {
      const ten = el('input', { type: 'text', value: d.ten, maxlength: 40, readonly: khoa, 'aria-label': `Tên cỡ, dòng ${i + 1}`, class: 'o-ten', autocomplete: 'off' });
      const sl = el('input', { type: 'text', inputmode: 'numeric', value: d.sl, 'aria-label': `Số lượng cỡ ${d.ten || i + 1}`, class: 'o-sl', autocomplete: 'off', placeholder: khoa ? 'Bỏ qua' : 'Số bộ' });
      const sl2 = el('input', { type: 'text', inputmode: 'numeric', value: d.sl2 || '', 'aria-label': `Số lượng wash thứ hai cỡ ${d.ten || i + 1}`, class: 'o-sl2', autocomplete: 'off', placeholder: 'Số bộ', hidden: !haiWash() });
      sl2.addEventListener('input', () => { d.sl2 = sl2.value; datLoi(sl2, null); tinhTong(); });
      const nhanTl = el('span', { class: 'ten-co', chu: d.ten || `Dòng ${i + 1}` });
      const oDai = el('input', { type: 'text', inputmode: 'decimal', value: d.dai, disabled: khoa, 'aria-label': `Phóng chiều dài (%) cỡ ${d.ten}` });
      const oNgang = el('input', { type: 'text', inputmode: 'decimal', value: d.ngang, disabled: khoa, 'aria-label': `Phóng chiều ngang (%) cỡ ${d.ten}` });
      ten.addEventListener('input', () => {
        d.ten = ten.value;
        if (!d.suaTiLe) { [d.dai, d.ngang] = tiLeSan(d.ten); oDai.value = d.dai; oNgang.value = d.ngang; }
        nhanTl.textContent = d.ten || `Dòng ${i + 1}`;
        sl.setAttribute('aria-label', `Số lượng cỡ ${d.ten || i + 1}`);
        datLoi(ten, null);
      });
      ten.addEventListener('change', nhacTiLe);
      sl.addEventListener('input', () => { d.sl = sl.value; datLoi(sl, null); tinhTong(); });
      oDai.addEventListener('input', () => { d.dai = oDai.value; d.suaTiLe = true; datLoi(oDai, null); });
      oNgang.addEventListener('input', () => { d.ngang = oNgang.value; d.suaTiLe = true; datLoi(oNgang, null); });
      oDai.addEventListener('change', nhacTiLe);
      oNgang.addEventListener('change', nhacTiLe);
      const xoa = el('button', {
        type: 'button', class: 'nut-xoa', 'aria-label': `Xóa cỡ ${d.ten || i + 1}`, chu: '×', hidden: khoa,
        onclick: () => { dong.splice(i, 1); veBang(); $('them-co').focus(); },
      });
      bang.append(el('div', { class: 'dong-co', 'data-truong': true },
        el('span', { class: 'o-mau-co', style: `background:${MAU_CO[i % MAU_CO.length]}`, 'aria-hidden': 'true' }), ten, sl, sl2, xoa));
      tl.append(el('div', { class: 'dong-ti-le', 'data-truong': true }, nhanTl, oDai, oNgang));
    });
    const day = dong.length >= (cauHinh?.gioi_han?.so_co?.[1] || 12);
    $('them-co').disabled = day;
    $('nut-nhanh').hidden = khoa;
    $('them-co').hidden = khoa;
    $('ghi-ti-le').textContent = khoa
      ? 'File có rập thật cho từng cỡ nên không cần phóng.'
      : 'Chỉ là ước lượng khi không có rập từng cỡ. Cỡ M là 100%.';
    tinhTong();
    nhacTiLe();
  }

  function tinhTong() {
    const tong = dong.reduce((a, d) => a + (docSo(d.sl, true) || 0) + (haiWash() ? docSo(d.sl2 || '', true) || 0 : 0), 0);
    $('tong-bo').textContent = soVN(tong);
  }

  function themCo(ten) {
    if (khoaCo()) return;
    if (ten && dong.some((d) => d.ten.trim().toUpperCase() === ten)) {
      const i = dong.findIndex((d) => d.ten.trim().toUpperCase() === ten);
      $('bang-co').children[i].querySelector('.o-sl').focus();
      return;
    }
    if (dong.length >= cauHinh.gioi_han.so_co[1]) return;
    dong.push(dongMoi(ten || ''));
    veBang();
    $('bang-co').lastElementChild.querySelector(ten ? '.o-sl' : '.o-ten').focus();
  }

  /* ---------- Hướng và độ co ---------- */
  function dongBoCo() {
    const td = huongChon() === 'tu_do';
    const ngang = $('o-co-ngang');
    ngang.readOnly = td;
    if (td) { ngang.value = $('o-co-doc').value; datLoi(ngang, null); }
    const ngang2 = $('o-co-ngang2');
    ngang2.readOnly = td;
    if (td) { ngang2.value = $('o-co-doc2').value; datLoi(ngang2, null); }
    $('ghi-co-tu-do').hidden = !td;
  }

  const chuSo = (x) => String(Math.round(x * 1000) / 1000).replace('.', ',');

  /* ---------- Gửi ---------- */
  /* im = true: chỉ đọc để hỏi gợi ý, không đánh dấu lỗi, không đụng tới trang */
  function docDon(im = false) {
    if (!im) xoaHetLoi();
    let dau = null;
    const loi = (o, chu) => { if (!im) datLoi(o, chu); dau = dau || o; };
    const gh = cauHinh.gioi_han;

    if (!rap) loi($('o-mau'), 'Chọn một mẫu rập hoặc tải file lên.');

    if (!rap) { if (!im) dau.focus(); return null; }

    const co = [], tenDaCo = new Set(), co2 = {};
    if (haiWash()) CO2.forEach((k) => {
      const o = $(O[k][0] + '2'), v = docSo(o.value), [a, b] = gh[k];
      if (v === null || !(v >= a && v <= b)) loi(o, `Nhập số từ ${chuSo(a)} đến ${chuSo(b)} %.`);
      else co2[k] = v;
    });
    const cacDong = $('bang-co').children, cacTl = $('bang-ti-le').children;
    dong.forEach((d, i) => {
      const oTen = cacDong[i].querySelector('.o-ten'), oSl = cacDong[i].querySelector('.o-sl');
      const oSl2 = cacDong[i].querySelector('.o-sl2');
      const ten = d.ten.trim(), sl = docSo(d.sl, true), sl2 = haiWash() ? docSo(d.sl2 || '', true) : null;
      if ((sl === null || sl === 0) && (sl2 === null || sl2 === 0)) return;
      if (!ten) return loi(oTen, 'Nhập tên cỡ, hoặc xóa số lượng.');
      if (tenDaCo.has(ten)) return loi(oTen, 'Cỡ này đã có ở dòng trên.');
      tenDaCo.add(ten);
      const hopLe = (x) => x === null || x === 0 || (x >= gh.so_luong[0] && x <= gh.so_luong[1]);
      if (!hopLe(sl2)) return loi(oSl2, `Số lượng là số nguyên từ ${soVN(gh.so_luong[0])} đến ${soVN(gh.so_luong[1])}.`);
      if (!hopLe(sl)) return loi(oSl, `Số lượng là số nguyên từ ${soVN(gh.so_luong[0])} đến ${soVN(gh.so_luong[1])}.`);
      const muc = {};
      if (!khoaCo()) {
        const tl = [...cacTl[i].querySelectorAll('input')].map((o) => {
          const v = docSo(o.value);
          if (!(v >= 50 && v <= 200)) { loi(o, 'Tỉ lệ từ 50 đến 200%.'); if (!im) $('nang-cao').open = true; }
          return Math.round(v * 100) / 10000;
        });
        muc.ti_le = tl;
      }
      if (sl) co.push({ ten, so_luong: sl, ...muc });
      if (sl2) co.push({ ten: ten.slice(0, 17) + DUOI_2, rap_co: ten, so_luong: sl2, ...muc, ...co2 });
    });
    if (!co.length && !dau) {
      const o = cacDong[0]?.querySelector('.o-sl');
      if (o) loi(o, 'Nhập số lượng cho ít nhất một cỡ.');
      else { if (!im) $('loi-gui').textContent = 'Thêm ít nhất một cỡ.'; dau = $('them-co'); }
    }

    const caiDat = { ...cauHinh.mac_dinh };
    for (const [khoa, [id, he, nguyen, donVi]] of Object.entries(O)) {
      const o = $(id), v = docSo(o.value, nguyen);
      const [a, b] = gh[khoa];
      if (khoa === 'max_lan_cat' && !o.value.trim()) { delete caiDat[khoa]; continue; }  // để trống: máy chủ tự tính
      if (v === null || !(v * he >= a - 1e-9 && v * he <= b + 1e-9)) {
        loi(o, `Nhập số từ ${chuSo(a / he)} đến ${chuSo(b / he)} ${donVi}${nguyen ? ' (số nguyên)' : ''}.`);
        const d = o.closest('details'); if (d && !im) d.open = true;
      } else caiDat[khoa] = Math.round(v * he * 1000) / 1000;
    }
    if (caiDat.min_lop > caiDat.max_lop) { loi($('o-min-lop'), 'Số lớp tối thiểu phải nhỏ hơn số lớp tối đa.'); if (!im) $('tuy-chon').open = true; }
    caiDat.huong = huongChon();
    caiDat.lop_chan = $('o-lop-chan').checked;
    caiDat.giay = Number($('o-giay').value);

    let cuon = [];
    try {
      cuon = docDsCuon($('o-kho-cuon').value);
      if (!im) $('loi-kho').textContent = '';
    } catch (e) {
      if (!im) { $('loi-kho').textContent = e.message; $('nhap-kho').open = true; }
      dau = dau || $('o-kho-cuon');
    }

    if (!dau && co.length > gh.so_co[1]) {
      if (!im) $('loi-gui').textContent = `Tính cả hai mức wash thì đơn có ${co.length} dòng cỡ, tối đa ${gh.so_co[1]}.`;
      dau = $('o-hai-wash');
    }
    if (dau) { if (!im) dau.focus(); return null; }
    const thanRap = rap.kieu === 'mau' ? { mau: rap.mau }
      : rap.kieu === 'pieces' ? { pieces: rap.pieces }
      : { sizes: rap.sizes.filter((s) => tenDaCo.has(s.size)) };
    const ngay = new Date().toLocaleString('vi-VN', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
    const don = { ten: $('o-ten-don').value.trim() || 'Đơn ' + ngay, rap: thanRap, co, cai_dat: caiDat };
    if (rap.kieu !== 'mau' && rap.tenRap) don.ten_rap = rap.tenRap;
    if (cuon.length) don.cuon = cuon;
    return don;
  }

  /* Đọc lại danh sách cuộn khi gõ: tổng số mét và các khổ */
  function xemKho() {
    let chu = '';
    try {
      const ds = docDsCuon($('o-kho-cuon').value), kho = ds.map((c) => (c.kho_mm || (docSo($('o-kho').value) || 0) * 10) / 10);
      if (ds.length) {
        const a = Math.min(...kho), b = Math.max(...kho), le = (x) => x % 1 ? 1 : 0;
        chu = `${ds.length} cuộn, ${met(ds.reduce((t, c) => t + c.met, 0))}, khổ ${soVN(a, le(a))}${b > a ? ` đến ${soVN(b, le(b))}` : ''} cm.` +
          (b > a ? ' Máy lập sơ đồ cho tối đa 3 khổ, nên thời gian mỗi khổ ít đi. Nên để 5 phút.' : '');
      }
    } catch { /* đang gõ dở: để yên, lúc gửi mới báo */ }
    $('xem-kho').textContent = chu;
  }

  /* Gợi ý số lần cắt tối đa theo đơn đang nhập: máy chủ tính, ô để trống thì máy chủ dùng đúng số này */
  let henGoiY = 0, luotGoiY = 0;
  function henHoiGoiY() {
    clearTimeout(henGoiY);
    henGoiY = setTimeout(hoiGoiY, 400);
  }
  async function hoiGoiY() {
    const luot = ++luotGoiY, o = $('o-max-lan'), p = $('goi-y-lan');
    const don = !window.XEM_THU && cauHinh ? docDon(true) : null;
    let chu = '', nen = null;
    if (don) {
      try {
        const g = await goi('/api/goi-y', { method: 'POST', body: JSON.stringify(don) });
        nen = g.goi_y;
        const tu = don.cai_dat.max_lan_cat;
        chu = `Đơn này cần ít nhất ${g.it_nhat} lần cắt. ` + (tu === undefined ? `Để trống thì tính tối đa ${g.goi_y} lần.`
          : tu < g.goi_y ? `Nên để ${g.goi_y}, hoặc để trống.` : '');
      } catch (e) { chu = e.message; }
    }
    if (luot !== luotGoiY) return;
    p.textContent = chu;
    o.placeholder = nen === null ? 'Tự tính' : `Tự tính: ${nen}`;
  }

  async function gui(e) {
    e.preventDefault();
    if (window.XEM_THU || dangGui || !cauHinh) return;
    const don = docDon();
    if (!don) return;
    dangGui = true;
    $('ghi-nap').hidden = true;
    capNhatNut();
    $('nut-tinh').textContent = 'Đang gửi…';
    try {
      await khiGui(don);
    } catch (err) {
      $('loi-gui').textContent = err.message;
    } finally {
      dangGui = false;
      capNhatNut();
      $('nut-tinh').textContent = 'Lập kế hoạch cắt';
    }
  }

  function donMau() {
    xoaHetLoi();
    const ganSl = { S: '37', M: '83', L: '61' };
    if (khoaCo() || !rap) {
      const id = cauHinh.mau[0]?.id;
      rap = null;
      dong = Object.entries(ganSl).map(([t, s]) => dongMoi(t, s));
      if (id) { $('o-mau').value = id; chonMau(id); }
    } else dong = Object.entries(ganSl).map(([t, s]) => dongMoi(t, s));
    veBang();
    $('o-ten-don').value = 'Đơn mẫu';
    if (window.XEM_THU) return;
    $('nut-tinh').disabled = !rap || dangGui;
    $('nut-tinh').scrollIntoView({ block: 'center', behavior: 'smooth' });
    $('nut-tinh').focus({ preventScroll: true });
  }

  /* ---------- Dán từ Excel ---------- */
  const soDan = (s) => {
    const t = String(s).trim();
    return /^\d{1,3}(,\d{3})+$/.test(t) ? Number(t.replace(/,/g, '')) : docSo(t, true);
  };
  const laSo = (s) => Number.isInteger(soDan(s));
  const boChuCo = (s) => String(s).trim().replace(/^(cỡ|size)[\s:]+/i, '').replace(/[:=]$/, '').trim();

  /* Trả {cach: [các cách đọc được, mỗi cách là danh sách [cỡ, số]]} */
  function phanTichDan(chu) {
    const hang = chu.split(/\r?\n/).filter((h) => h.trim()).map((h) => {
      const o = h.includes('\t') ? h.split('\t') : h.trim().split(/[\s;]+/);
      return o.map((x) => x.trim());
    });
    const dong2 = (ds) => ds.filter((c) => c[0] && !/^(tổng|tong|total|cỡ|size)$/i.test(c[0]) && c[1] !== null && c[1] !== 0);
    const cach = [];
    /* hai hàng ngang: hàng tên cỡ, hàng số lượng */
    if (hang.length === 2 && hang[0].length >= 2) {
      let [ten, sl] = hang;
      if (/^(cỡ|co|size)$/i.test(ten[0])) {
        ten = ten.slice(1);
        /* "Số lượng" không có tab bị tách thành hai chữ */
        let bo = 0;
        while (bo < sl.length && sl[bo] !== '' && !laSo(sl[bo])) bo++;
        sl = sl.slice(bo);
      }
      if (ten.length === sl.length && sl.every((x) => x === '' || laSo(x)) && sl.some(laSo))
        cach.push(dong2(ten.map((t, i) => [boChuCo(t), soDan(sl[i])])));
    }
    /* mỗi dòng: cỡ rồi số lượng */
    let doc = [], hong = null;
    hang.forEach((h, i) => {
      const o = h.filter((x) => x !== '');
      const cuoi = o[o.length - 1];
      if (o.length >= 2 && laSo(cuoi)) doc.push([boChuCo(o.slice(0, -1).join(' ')), soDan(cuoi)]);
      else if ((i > 0 || hang.length === 1) && !hong) hong = h.join(' ');   /* dòng đầu có thể là tiêu đề */
    });
    if (!hong && doc.length) {
      /* "S M L" + "37 83 61" đã rõ là hàng ngang */
      if (!cach.length) cach.push(dong2(doc));
      /* bảng 2 × 2 toàn số đọc được cả hai cách: ưu tiên mỗi dòng một cỡ */
      else if (hang[0].length === 2 && doc.length === hang.length) cach.unshift(dong2(doc));
    }
    return { cach: cach.filter((c) => c.length), hong };
  }

  function xemDan() {
    const chu = $('o-dan').value, p = $('xem-dan');
    const { cach, hong } = phanTichDan(chu);
    if (daoDan && cach.length < 2) daoDan = false;
    let ds = cach[daoDan ? 1 : 0] || null, loi = '';
    if (ds) {
      const ten = ds.map((d) => d[0].toUpperCase());
      if (ds.length > cauHinh.gioi_han.so_co[1]) loi = `Mỗi đơn chỉ tính được tối đa ${cauHinh.gioi_han.so_co[1]} cỡ.`;
      else if (new Set(ten).size < ten.length) loi = 'Có cỡ bị lặp lại.';
      else if (ds.some((d) => d[0].length > 20)) loi = 'Tên cỡ dài quá 20 ký tự.';
      else if (khoaCo()) {
        const la = ds.filter((d) => !rap.sizes.some((s) => s.size.toUpperCase() === d[0].toUpperCase()));
        if (la.length) loi = `File rập không có cỡ ${la.map((d) => d[0]).join(', ')}.`;
      }
    } else if (chu.trim()) loi = hong ? `Không hiểu dòng “${hong.slice(0, 40)}”.` : 'Chưa đọc được cỡ và số lượng nào.';
    if (loi) ds = null;
    docDan = ds;
    p.className = loi ? 'loi-o' : 'mo-ta';
    p.textContent = loi || (ds ? `Sẽ điền: ${ds.map(([t, s]) => `cỡ ${t}: ${soVN(s)}`).join(' · ')} (tổng ${soVN(ds.reduce((a, d) => a + d[1], 0))} bộ)` : '');
    $('dien-dan').disabled = !ds;
    $('dao-dan').hidden = cach.length < 2;
  }

  function dienDan() {
    if (!docDan) return;
    if (khoaCo()) {
      dong.forEach((d) => {
        const m = docDan.find((x) => x[0].toUpperCase() === d.ten.toUpperCase());
        d.sl = m ? String(m[1]) : '';
      });
    } else {
      const cu = new Map(dong.map((d) => [d.ten.trim().toUpperCase(), d]));
      dong = docDan.map(([t, s]) => {
        const d = cu.get(t.toUpperCase());
        return d ? { ...d, ten: t, sl: String(s) } : dongMoi(t, s);
      });
    }
    $('o-dan').value = '';
    xemDan();
    $('dan-excel').open = false;
    veBang();
  }

  /* ---------- Mở lại đơn cũ (don.json) ---------- */
  async function nap(don) {
    xoaHetLoi();
    const r = don.rap || {}, md = cauHinh.mac_dinh, cd = { ...md, ...(don.cai_dat || {}) };
    const caCo = don.co || [], hai = caCo.filter((c) => c.rap_co), co = caCo.filter((c) => !c.rap_co);
    hai.forEach((h) => { if (!co.some((c) => String(c.ten) === String(h.rap_co))) co.push({ ...h, ten: h.rap_co, so_luong: '' }); });
    datHaiWash(hai.length > 0);
    if (hai.length) CO2.forEach((k) => { $(O[k][0] + '2').value = chuSo(hai[0][k] ?? cd[k]); });
    $('o-wash2').value = '';
    const du = (ds) => ds.map((p) => ({ ...p, quantity: p.quantity ?? 1 }));
    $('o-file').value = '';
    fileDxf = null;
    $('khung-don-vi').hidden = true;
    if (r.mau) {
      $('o-mau').value = r.mau;
      await chonMau(r.mau);
    } else {
      luotRap++;
      $('o-mau').value = '';
      if (r.sizes) datRap({ kieu: 'sizes', sizes: r.sizes.map((s) => ({ size: String(s.size), pieces: du(s.pieces) })), tenRap: don.ten_rap });
      else datRap(r.pieces ? { kieu: 'pieces', pieces: du(r.pieces), tenRap: don.ten_rap } : null);
    }
    const phanTramChu = (x) => chuSo(x * 100);
    let tiLeRieng = false;
    if (khoaCo()) {
      /* File gửi đi chỉ kèm các cỡ đã đặt */
      dong.forEach((d) => { const c = co.find((x) => String(x.ten) === d.ten); d.sl = c ? String(c.so_luong) : ''; });
    } else {
      dong = co.map((c) => {
        const d = dongMoi(String(c.ten), c.so_luong);
        if (c.ti_le) {
          const [dai, ngang] = c.ti_le.map(phanTramChu);
          if (dai !== d.dai || ngang !== d.ngang) { Object.assign(d, { dai, ngang, suaTiLe: true }); tiLeRieng = true; }
        }
        return d;
      });
    }
    dong.forEach((d) => { const h = hai.find((x) => String(x.rap_co) === d.ten); d.sl2 = h ? String(h.so_luong) : ''; });
    for (const [khoa, [id, he]] of Object.entries(O)) $(id).value = chuSo(cd[khoa] / he);
    if (don.cai_dat?.max_lan_cat == null) $('o-max-lan').value = '';
    const huong = document.querySelector(`input[name="huong"][value="${CSS.escape(cd.huong)}"]`);
    if (huong) huong.checked = true;
    $('o-lop-chan').checked = !!cd.lop_chan;
    const giay = $('o-giay');
    if (![...giay.options].some((o) => Number(o.value) === cd.giay)) giay.append(el('option', { value: cd.giay, chu: phutChu(cd.giay) }));
    giay.value = String(cd.giay);
    const khop = cauHinh.wash.find((w) => w.co_doc === cd.co_doc && w.co_ngang === cd.co_ngang);
    $('o-wash').value = khop ? khop.id : '';
    $('o-ten-don').value = don.ten || '';
    $('o-kho-cuon').value = chuDsCuon(don.cuon || []);
    $('nhap-kho').open = !!don.cuon?.length;
    $('loi-kho').textContent = '';
    xemKho();
    veBang();
    dongBoCo();
    if (tiLeRieng) $('nang-cao').open = true;
    if (['max_lan_cat', 'min_lop', 'cat_du', 'dau_ban_mm', 'lop_chan', 'gia_cat_m'].some((k) => k === 'max_lan_cat' ? don.cai_dat?.[k] != null : cd[k] !== md[k])) $('tuy-chon').open = true;
    henHoiGoiY();
  }

  function datHaiWash(co) {
    $('o-hai-wash').checked = co;
    $('khung-wash2').hidden = !co;
    $('dau-sl2').hidden = !co;
    $('dau-sl').textContent = co ? 'Wash chính' : 'Số bộ cần';
    document.body.classList.toggle('hai-wash', co);
  }

  /* Độ co đo từ mẫu giặt thử: 1 − sau / trước */
  function tinhCo() {
    const so = (id) => docSo($(id).value), ra = {};
    for (const [k, t] of [['co_doc', 'doc'], ['co_ngang', 'ngang']]) {
      const truoc = so('o-truoc-' + t), sau = so('o-sau-' + t);
      if (truoc > 0 && sau > 0) ra[k] = Math.round((1 - sau / truoc) * 1000) / 10;
    }
    const du = 'co_doc' in ra && 'co_ngang' in ra;
    const hong = Object.values(ra).some((x) => x < 0 || x > 20);
    $('xem-co').textContent = hong ? 'Số đo cho độ co dưới 0 hoặc trên 20%. Kiểm lại số đo.'
      : du ? `Co dọc ${chuSo(ra.co_doc)}%, co ngang ${chuSo(ra.co_ngang)}%.` : 'Kẻ một ô 50 × 50 cm trên vải, giặt đúng quy trình, rồi đo lại.';
    $('dien-co').disabled = !du || hong;
    return ra;
  }

  const phutChu = (g) => g % 60 ? `${g} giây` : `${g / 60} phút`;

  function khoiTao(ch, baoGui) {
    cauHinh = ch; khiGui = baoGui;
    const md = ch.mac_dinh;

    const chon = $('o-mau');
    chon.textContent = '';
    chon.append(el('option', { value: '', chu: 'Dùng file tải lên / chưa chọn' }));
    ch.mau.forEach((m) => chon.append(el('option', { value: m.id, chu: `${m.ten} (${m.so_manh} mảnh)` })));
    chon.addEventListener('change', () => {
      $('o-file').value = '';
      datLoi($('o-file'), null);
      if (chon.value) chonMau(chon.value);
      else { luotRap++; fileDxf = null; $('khung-don-vi').hidden = true; datRap(null); }
    });
    $('o-file').addEventListener('change', (e) => docFile(e.target.files[0]));
    $('o-don-vi').addEventListener('change', () => { if (fileDxf) docFile(fileDxf); });

    const vung = $('cac-huong');
    ch.huong.forEach((h) => {
      vung.append(el('label', { class: 'the-huong' },
        el('input', { type: 'radio', name: 'huong', value: h.id, checked: h.id === md.huong, onchange: dongBoCo }),
        hinhHuong(h.id),
        el('span', { class: 'ten-huong', chu: h.ten || TEN_HUONG[h.id] || h.id }),
        el('span', { class: 'mo-ta', chu: h.mo_ta && h.mo_ta !== '...' ? h.mo_ta : MO_TA_HUONG[h.id] || '' })));
    });

    const wash = $('o-wash');
    ch.wash.forEach((w) => wash.append(el('option', { value: w.id, chu: w.ten })));
    wash.append(el('option', { value: '', chu: 'Tự nhập' }));
    wash.addEventListener('change', () => {
      const w = ch.wash.find((x) => x.id === wash.value);
      if (!w) return;
      $('o-co-doc').value = chuSo(w.co_doc);
      $('o-co-ngang').value = chuSo(w.co_ngang);
      datLoi($('o-co-doc'), null); datLoi($('o-co-ngang'), null);
      dongBoCo();
    });

    for (const [khoa, [id, he]] of Object.entries(O)) {
      $(id).value = khoa === 'max_lan_cat' ? '' : chuSo(md[khoa] / he);  // trống = tự tính theo đơn
      $(id).addEventListener('input', () => datLoi($(id), null));
    }
    const khopWash = ch.wash.find((w) => w.co_doc === md.co_doc && w.co_ngang === md.co_ngang);
    wash.value = khopWash ? khopWash.id : '';
    $('o-co-doc').addEventListener('input', () => { wash.value = ''; dongBoCo(); });
    $('o-co-ngang').addEventListener('input', () => { wash.value = ''; });
    $('o-lop-chan').checked = md.lop_chan;

    const wash2 = $('o-wash2');
    ch.wash.forEach((w) => wash2.append(el('option', { value: w.id, chu: w.ten })));
    wash2.append(el('option', { value: '', chu: 'Tự nhập' }));
    const dienWash2 = () => {
      const w = ch.wash.find((x) => x.id === wash2.value);
      if (w) CO2.forEach((k) => { $(O[k][0] + '2').value = chuSo(w[k]); datLoi($(O[k][0] + '2'), null); });
      dongBoCo();
    };
    wash2.value = (ch.wash.find((w) => w.id === 'manh') || ch.wash[0]).id;
    dienWash2();
    wash2.addEventListener('change', dienWash2);
    CO2.forEach((k) => $(O[k][0] + '2').addEventListener('input', () => { wash2.value = ''; datLoi($(O[k][0] + '2'), null); dongBoCo(); }));
    $('o-hai-wash').addEventListener('change', () => { datHaiWash(haiWash()); veBang(); });
    ['o-truoc-doc', 'o-sau-doc', 'o-truoc-ngang', 'o-sau-ngang'].forEach((id) => $(id).addEventListener('input', tinhCo));
    $('dien-co').addEventListener('click', () => {
      const c = tinhCo();
      CO2.forEach((k) => { $(O[k][0]).value = chuSo(c[k]); datLoi($(O[k][0]), null); });
      wash.value = '';
      dongBoCo();
      $('do-co').open = false;
    });

    const giay = $('o-giay');
    const [g0, g1] = ch.gioi_han.giay;
    [60, 120, 300].filter((g) => g >= g0 && g <= g1).forEach((g) => giay.append(el('option', { value: g, chu: phutChu(g) })));
    giay.value = String(md.giay);
    if (!giay.value) giay.selectedIndex = giay.options.length - 1;

    dong = [dongMoi('S'), dongMoi('M'), dongMoi('L')];
    veBang();
    dongBoCo();
    $('them-co').addEventListener('click', () => themCo(''));
    $('nut-nhanh').querySelectorAll('button').forEach((b) => b.addEventListener('click', () => themCo(b.textContent)));
    $('bieu-mau').addEventListener('submit', gui);
    $('o-kho-cuon').addEventListener('input', () => { $('loi-kho').textContent = ''; xemKho(); });
    $('o-kho').addEventListener('input', xemKho);
    $('o-dan').addEventListener('input', () => { daoDan = false; xemDan(); });
    $('dao-dan').addEventListener('click', () => { daoDan = !daoDan; xemDan(); });
    $('dien-dan').addEventListener('click', dienDan);
    ['input', 'change', 'click'].forEach((k) => $('bieu-mau').addEventListener(k, henHoiGoiY));
    $('o-max-lan').placeholder = 'Tự tính';
    capNhatNut();
    $('ghi-xem-thu').hidden = !window.XEM_THU;
    if (ch.mau[0]) { chon.value = ch.mau[0].id; chonMau(chon.value); }
  }

  return { khoiTao, donMau, nap };
})();
