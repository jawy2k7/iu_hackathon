/* Cột "Kết quả": theo dõi lần chạy, phương án, bảng, sơ đồ, lịch sử. */
(() => {
  let ma = null;           // mã lần chạy đang mở
  let viec = null;         // dữ liệu GET /api/jobs/<id>
  let chuKy = '';          // để biết kết quả có đổi không
  let chonTay = null;      // phương án người dùng tự bấm
  let paDaVe = null;        // phương án đang hiện ở bảng và sơ đồ
  let soDoChon = null, khoaChon = null;   // id và thành phần bộ của sơ đồ đang xem
  let donMauSan = null;     // mã đơn mẫu đã có kết quả
  let hen = null, luot = 0, dangHoi = false;
  const nhoSoDo = new Map();

  const url = (duoi) => `/api/jobs/${encodeURIComponent(ma)}${duoi}`;
  const quyDoi = () => Number($('quy-doi').value);
  const giaVai = () => { const g = docGia($('o-gia').value); return g >= 1000 ? g : 0; };
  const tien = (m) => giaVai() ? soVN(Math.round(m * giaVai())) + ' đ' : '';
  const dsPhuongAn = () => viec?.ket_qua?.phuong_an || [];
  const dangChay = () => viec && (viec.trang_thai === 'cho' || viec.trang_thai === 'chay');
  const laTam = () => !!(dangChay() || viec?.ket_qua?.ban_tam);
  const hep = () => matchMedia('(max-width: 59.99em)').matches;
  const thuongPA = () => dsPhuongAn().find((x) => x.id === 'rieng');
  const khoPA = () => dsPhuongAn().find((x) => x.id === 'kho');
  const stt = (s, i) => s.stt ?? i + 1;
  const khoaBo = (s) => JSON.stringify(Object.entries(s.bo).filter((x) => x[1]).sort());
  const tongBoLop = (bo) => Object.values(bo).reduce((a, b) => a + b, 0);
  /* số bộ của một cỡ sau khi cắt xong phương án, gồm cả phần đã cắt trước khi tính lại theo kho */
  const catCo = (p, co) => p.so_do.reduce((a, s) => a + (s.bo[co] || 0) * s.tong_lop, p.da_cat?.[co] || 0);
  function duBo(p) {
    let du = 0, thieu = 0;
    (viec.don?.co || []).forEach((c) => { const d = catCo(p, c.ten) - c.so_luong; if (d > 0) du += d; else thieu -= d; });
    return { du, thieu };
  }
  /* Cách thường ít vải hơn mọi phương án thì "Ít vải nhất" chỉ đúng trong giới hạn số lần cắt */
  function thuongItVaiHon() {
    const r = thuongPA(), khac = dsPhuongAn().filter((p) => p.id !== 'rieng' && p.id !== 'kho');
    return !!r && khac.length > 0 && khac.every((p) => r.tong_vai_m < p.tong_vai_m - 1e-9);
  }

  function nenChon() {
    const ds = dsPhuongAn(), kho = khoPA();
    if (kho) return kho;   // đã nhập kho cuộn thật thì theo đúng kho đó
    const xet = ds.filter((p) => p.id !== 'rieng');
    return (xet.length ? xet : ds).reduce((t, p) => {
      if (!t) return p;
      const a = p.tong_vai_m + p.so_lan_cat * quyDoi(), b = t.tong_vai_m + t.so_lan_cat * quyDoi();
      return a < b - 1e-9 || (Math.abs(a - b) <= 1e-9 && p.so_lan_cat < t.so_lan_cat) ? p : t;
    }, null);
  }
  const dangXem = () => dsPhuongAn().find((p) => p.id === chonTay) || nenChon();
  const tenPhuongAn = (p) => p.id === 'rieng' ? 'Cách thường' : p.id === 'kho' ? 'Theo kho cuộn' : `${p.so_lan_cat} lần cắt`;
  const cacCo = () => (viec?.don?.co || []).map((c) => c.ten);

  function nhanCua(p) {
    const ra = [];
    if (p === nenChon()) ra.push('Nên chọn');
    if (p.nhan?.includes('it_vai')) ra.push(thuongItVaiHon() ? 'Ít vải nhất trong giới hạn' : 'Ít vải nhất');
    if (p.nhan?.includes('it_lan_cat')) ra.push('Ít lần cắt nhất');
    if (p.id === 'rieng') ra.push('Cách thường');
    if (p.id === 'kho') ra.push(p.da_cat ? 'Phần còn thiếu' : 'Theo kho cuộn');
    if (p.vuot_lan_cat) ra.push('Vượt số lần cắt tối đa');
    return ra;
  }

  /* ---------- Theo dõi ---------- */
  function moDon(id) {
    luot++;
    clearTimeout(hen);
    ma = id; viec = null; chuKy = ''; chonTay = null; soDoChon = null; khoaChon = null;
    nhoSoDo.clear();
    dangHoi = false;
    SoDo.hien(null, []);
    Phieu.xoa();
    hienBieuMau(false);
    document.body.classList.toggle('co-don', !!id);
    $('loi-sua').textContent = '';
    $('mat-mang').hidden = true;
    $('loi-don').hidden = true;
    ['dau-don', 'tien-do', 'ket-qua'].forEach((k) => { $(k).hidden = true; });
    $('trong').hidden = !!id;
    $('dang-mo').hidden = !id;
    veLichSuChon();
    if (id && hep()) scrollTo(0, 0);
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
      /* mở đơn: thanh kéo đứng đúng ở giá một lần cắt mà máy đã dùng để chọn */
      if (!viec) $('quy-doi').value = dl.don?.cai_dat?.gia_cat_m ?? 1;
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
        document.body.classList.remove('co-don');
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
  const THUONG_LA = 'Cách thường (mỗi cỡ một sơ đồ riêng, trải và cắt riêng từng cỡ)';

  function cauSoSanh(p) {
    const r = thuongPA();
    if (p.id === 'kho') return p.da_cat ? 'Chỉ tính phần chưa cắt. Số liệu từng cuộn ở mục “Theo kho cuộn vải thật”.'
      : 'Lập theo đúng chiều dài và khổ từng cuộn. So sánh trên cùng kho cuộn ở mục “Theo kho cuộn vải thật”.';
    if (!r) return (viec.don?.co || []).length === 1 ? 'Đơn chỉ có một cỡ nên không cần so với cách cắt riêng từng cỡ.' : '';
    const vuot = r.vuot_lan_cat ? `, vượt số lần cắt tối đa (${viec.don?.cai_dat?.max_lan_cat ?? '?'} lần) nên chỉ để so sánh` : '';
    if (p === r) return `Đây là cách thường: mỗi cỡ một sơ đồ riêng, trải và cắt riêng từng cỡ.${r.vuot_lan_cat ? ` Cách này vượt số lần cắt tối đa (${viec.don?.cai_dat?.max_lan_cat ?? '?'} lần).` : ''}`;
    const dm = Math.round((p.tong_vai_m - r.tong_vai_m) * 10) / 10, dl = p.so_lan_cat - r.so_lan_cat;
    let chu = `${THUONG_LA}: ${r.so_lan_cat} lần cắt, ${met(r.tong_vai_m)}${vuot}.`;
    if (dl >= 0 && dm >= 0 && (dl || dm)) chu += ' Với đơn này, cách thường tốt hơn.';
    if ((viec.don?.cai_dat?.giay || 300) < 200) chu += ' Tính nhanh thì cách thường chưa được xếp kỹ, nên mức bớt vải có thể cao hơn thực tế. Chọn 5 phút để so cho chắc.';
    return chu;
  }

  /* Ba ô so với cách thường. hon: số dương là bớt được, âm là tốn thêm */
  function veLoiIch(p) {
    const ul = $('loi-ich'), r = thuongPA();
    ul.textContent = '';
    ul.hidden = !r || p === r || p.id === 'kho';   // kho có nhiều khổ nên so mét với cách thường một khổ là không công bằng
    if (ul.hidden) return;
    const o = (ten, hon, so, phu) => ul.append(el('li', { class: hon > 0 ? 'duoc' : hon < 0 ? 'mat' : '' },
      el('span', { class: 'o-ten-loi', chu: ten }),
      el('strong', { chu: hon > 0 ? `bớt ${so}` : hon < 0 ? `tốn thêm ${so}` : 'ngang nhau' }),
      el('span', { class: 'o-phu', chu: phu })));
    const lan = r.so_lan_cat - p.so_lan_cat;
    o('Lần cắt', lan, soVN(Math.abs(lan)), `${p.so_lan_cat} so với ${r.so_lan_cat}`);
    // Chênh dưới 0,2% nhỏ hơn sai khác giữa hai lần chạy, không gọi là bớt hay tốn thêm
    const chenh = Math.round((r.tong_vai_m - p.tong_vai_m) * 10) / 10;
    const vai = Math.abs(chenh) < 0.002 * r.tong_vai_m ? 0 : chenh;
    o('Vải', vai, met(Math.abs(vai)), vai ? `${phanTram(Math.abs(vai) / r.tong_vai_m)} so với cách thường` : `${met(p.tong_vai_m)} so với ${met(r.tong_vai_m)}`);
    if (giaVai()) o('Tiền vải', vai, tien(Math.abs(vai)), `giá ${soVN(giaVai())} đ/m`);
    else ul.append(el('li', {}, el('span', { class: 'o-ten-loi', chu: 'Tiền vải' }),
      el('button', { type: 'button', class: 'nut-chu', chu: 'Nhập giá vải', onclick: () => { $('o-gia').scrollIntoView({ block: 'center' }); $('o-gia').focus({ preventScroll: true }); } })));
  }

  function veKetLuan() {
    const p = dangXem(), goiY = nenChon();
    const { du, thieu } = duBo(p);
    const them = (du ? `, cắt dư ${soVN(du)} bộ` : '') + (thieu ? `, còn thiếu ${soVN(thieu)} bộ` : '');
    const than = `${p.so_lan_cat} lần cắt, hết ${met(p.tong_vai_m)} vải${them}.`;
    $('ket-luan').textContent = (p === goiY && p.id !== 'rieng' ? 'Nên dùng ' : p.id === 'rieng' ? 'Cách thường: ' : 'Đang xem: ') + than;
    const soBo = p.so_do.reduce((a, s) => a + tongBoLop(s.bo) * s.tong_lop, 0);
    $('tien-vai').textContent = `Định mức ${soVN(p.tong_vai_m / soBo, 3)} m vải một sản phẩm` + (giaVai() ? `, tiền vải khoảng ${tien(p.tong_vai_m)} cả đơn, ${soVN(Math.round(p.tong_vai_m / soBo * giaVai()))} đ một sản phẩm.` : '.');
    veLoiIch(p);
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
        el('span', { class: 'the-nhan' }, nhanCua(p).map((n) => el('span', { class: n === 'Nên chọn' ? 'nhan chinh' : n.startsWith('Vượt') ? 'nhan canh' : 'nhan', chu: n }))),
        el('strong', { chu: `${p.so_lan_cat} lần cắt` }),
        el('span', { class: 'the-vai', chu: met(p.tong_vai_m) }),
        el('span', { class: 'mo-ta', chu: `Độ phủ ${phanTram(p.do_phu)}` }),
        giaVai() ? el('span', { class: 'mo-ta', chu: tien(p.tong_vai_m) }) : null,
        p.id === 'rieng' ? el('span', { class: 'mo-ta', chu: 'Mỗi cỡ cắt riêng' }) : null);
      vung.append(nut);
      if (dangFocus === p.id) nut.focus({ preventScroll: true });
    });
    $('khoi-phuong-an').classList.toggle('mot', dsPhuongAn().length < 2);
    /* Chỉ có một phương án để chọn, hoặc đang theo kho cuộn, thì thanh kéo không có tác dụng */
    $('khoi-quy-doi').hidden = !!khoPA() || dsPhuongAn().filter((p) => p.id !== 'rieng').length < 2;
  }

  /* Bước chia tròn: 1, 2, 5 × 10^n */
  function buocTron(khoang) {
    const tho = khoang / 4, mu = 10 ** Math.floor(Math.log10(tho)), h = tho / mu;
    return (h <= 1 ? 1 : h <= 2 ? 2 : h <= 5 ? 5 : 10) * mu;
  }

  function veBieuDo() {
    const ds = dsPhuongAn().filter((p) => p.id !== 'kho'), khung = $('khung-bieu-do'), svg = $('bieu-do');
    khung.hidden = ds.length < 2;
    svg.textContent = '';
    if (ds.length < 2 || !khung.clientWidth) return;
    const fs = parseFloat(getComputedStyle(document.documentElement).fontSize) * 0.75;
    const xs = ds.map((p) => p.so_lan_cat), ys = ds.map((p) => p.tong_vai_m);
    const x0 = Math.min(...xs), x1 = Math.max(...xs);
    const thap = Math.min(...ys), cao = Math.max(...ys);
    const dem = Math.max((cao - thap) * 0.1, cao * 0.003, 0.2);
    const buoc = buocTron(cao - thap + 2 * dem);
    const y0 = Math.max(0, Math.floor((thap - dem) / buoc) * buoc), y1 = Math.ceil((cao + dem) / buoc) * buoc;
    const le = buoc < 1 ? Math.ceil(-Math.log10(buoc) - 1e-9) : 0;
    const vach = [];
    for (let i = 0; y0 + i * buoc <= y1 + buoc / 2; i++) vach.push(y0 + i * buoc);
    const l = Math.ceil(Math.max(...vach.map((v) => (soVN(v, le) + ' m').length)) * fs * 0.6) + 12;
    const W = Math.min(khung.clientWidth, 620), H = 210 + Math.max(0, fs - 12) * 6, r = 20, t = 12, b = fs * 3.5;
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    svg.setAttribute('width', W);
    svg.setAttribute('height', H);
    const X = (v) => x1 === x0 ? (l + W - r) / 2 : l + 16 + (v - x0) / (x1 - x0) * (W - l - r - 32);
    const Y = (v) => t + (y1 - v) / (y1 - y0) * (H - t - b);
    vach.forEach((v) => svg.append(el('svg:line', { x1: l, x2: W - r, y1: Y(v), y2: Y(v), class: 'luoi' }),
      el('svg:text', { x: l - 8, y: Y(v) + 4, 'text-anchor': 'end', chu: soVN(v, le) + ' m' })));
    const moiX = Math.max(1, Math.ceil((x1 - x0) / 10));
    for (let v = x0; v <= x1; v += moiX) svg.append(el('svg:text', { x: X(v), y: H - b + fs * 1.5, 'text-anchor': 'middle', chu: v }));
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

  const chamCo = (co) => el('span', { class: 'o-mau-co', style: `background:${MAU_CO[Math.max(0, cacCo().indexOf(co)) % MAU_CO.length]}`, 'aria-hidden': 'true' });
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
        el('th', { scope: 'row' }, el('button', { type: 'button', class: 'nut-chu', chu: `Sơ đồ ${stt(s, i)}`, onclick: () => { chonSoDo(s.id); $('khoi-so-do').scrollIntoView({ behavior: 'smooth', block: 'nearest' }); } }),
          s.kho_mm ? el('small', { class: 'mo-ta', chu: ` khổ ${khoCm(s.kho_mm)}` }) : null),
        el('td', { 'data-ten': 'Mỗi lớp có' }, el('span', { class: 'gia-tri' }, chuBo(s.bo))),
        el('td', { 'data-ten': 'Số lớp', class: 'so' }, el('span', { class: 'gia-tri' },
          el('span', { chu: soVN(s.tong_lop) }),
          lop.length > 1 ? el('small', { chu: ` (${lop.join(' + ')})` }) : null)),
        el('td', { 'data-ten': 'Lần cắt', class: 'so', chu: soVN(lop.length) }),
        el('td', { 'data-ten': 'Dài sơ đồ', class: 'so', chu: soVN(s.dai_mm / 1000, 2) + ' m' }),
        el('td', { 'data-ten': 'Độ phủ', class: 'so', chu: phanTram(s.do_phu) }),
        el('td', { 'data-ten': 'Vải', class: 'so', chu: met(s.vai_m) })));
    });
    const dong = (viec.don?.co || []).map((c) => {
      const cat = catCo(p, c.ten);
      const du = cat - c.so_luong;
      return el('li', {}, chamCo(c.ten), el('span', {
        chu: `Cỡ ${c.ten}: cắt ${soVN(cat)} / đặt ${soVN(c.so_luong)}` + (du > 0 ? `, dư ${soVN(du)}` : du < 0 ? `, thiếu ${soVN(-du)}` : ', đủ'),
      }));
    });
    const tongDat = (viec.don?.co || []).reduce((a, c) => a + c.so_luong, 0);
    const tongCat = cacCo().reduce((a, c) => a + catCo(p, c), 0);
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
    if (dangSua) dongSua();
    $('khoi-sua').hidden = !!window.XEM_THU || dangChay() || !!viec.mau;
    const p = dangXem(), l = luot, i = p.so_do.findIndex((s) => s.id === id), s = p.so_do[i];
    soDoChon = id;
    khoaChon = khoaBo(s);
    const khoaXem = `${ma}|${p.id}|${khoaChon}`;
    $('than-bang').querySelectorAll('tr').forEach((tr, k) => tr.classList.toggle('chon', k === i));
    $('chon-so-do').querySelectorAll('button').forEach((b, k) => b.setAttribute('aria-pressed', String(k === i)));
    $('mo-ta-so-do').textContent = `Sơ đồ ${stt(s, i)}:${s.kho_mm ? ` khổ ${khoCm(s.kho_mm)},` : ''} dài ${soVN(s.dai_mm / 1000, 2)} m, trải ${soVN(s.tong_lop)} lớp.`;
    const goc = url(`/${encodeURIComponent(p.id)}/${stt(s, i)}`);
    $('tai-so-do').hidden = !!window.XEM_THU;
    $('tai-svg').href = goc + '.svg';
    $('tai-dxf').href = goc + '.dxf';
    $('tai-plt').href = goc + '.plt';
    $('tai-svg').textContent = `Tải sơ đồ ${stt(s, i)} (SVG${laTam() ? ', tạm' : ''})`;
    $('tai-dxf').textContent = `Tải sơ đồ ${stt(s, i)} (DXF${laTam() ? ', tạm' : ''})`;
    $('tai-plt').textContent = `Tải sơ đồ ${stt(s, i)} (PLT${laTam() ? ', tạm' : ''})`;
    $('loi-so-do').textContent = '';
    try {
      const dl = await taiSoDo(id);
      if (l !== luot || soDoChon !== id) return;
      veChuGiai(dl);
      SoDo.hien(dl, cacCo(), khoaXem);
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
    } else cacCo().filter((c) => dl.manh.some((m) => m.co === c)).forEach((c) => muc(MAU_CO[cacCo().indexOf(c) % MAU_CO.length], 'Cỡ ' + c));
  }

  async function vePhieu() {
    const p = dangXem(), l = luot, luc = chuKy;
    try {
      const hinh = await Promise.all(p.so_do.map((s) => taiSoDo(s.id)));
      /* kết quả đổi trong lúc tải thì lần vẽ sau lo */
      if (l !== luot || chuKy !== luc || dangXem()?.id !== p.id) return;
      Phieu.ve({ viec, p, hinh, tam: laTam(), ketLuan: $('ket-luan').textContent.replace(/^Đang xem: /, 'Đã chọn: ') });
    } catch (e) { if (l === luot) Phieu.loi('Không tải được hình sơ đồ để in. Thử mở lại đơn rồi in.'); }
  }

  function veChiTiet() {
    const p = dangXem();
    paDaVe = p.id;
    /* Kết quả vừa đổi: tìm lại sơ đồ đang xem theo thành phần bộ, không theo mã */
    const giu = p.so_do.find((s) => s.id === soDoChon && khoaBo(s) === khoaChon) || p.so_do.find((s) => khoaBo(s) === khoaChon) || p.so_do[0];
    soDoChon = giu?.id ?? null;
    veBang();
    const tabs = $('chon-so-do');
    tabs.textContent = '';
    p.so_do.forEach((s, i) => tabs.append(el('button', { type: 'button', chu: `Sơ đồ ${stt(s, i)}`, onclick: () => chonSoDo(s.id) })));
    tabs.hidden = p.so_do.length < 2;
    if (soDoChon) chonSoDo(soDoChon);
    const tam = laTam();
    $('tai-csv').hidden = $('tai-json').hidden = $('nut-in').hidden = !!window.XEM_THU;
    $('ghi-tai').hidden = !window.XEM_THU;
    $('tai-csv').href = url(`/${encodeURIComponent(p.id)}.csv`);
    $('tai-json').href = url('/ket-qua.json');
    $('tai-csv').textContent = tam ? 'Tải bảng tạm (CSV)' : 'Tải bảng (CSV)';
    $('tai-json').textContent = tam ? 'Tải dữ liệu tạm (JSON)' : 'Tải dữ liệu (JSON)';
    $('nut-in').textContent = tam ? 'In phiếu cắt tạm' : 'In phiếu cắt';
    vePhieu();
  }

  function veKetQua() {
    veKetLuan(); veThe(); veBieuDo(); veChiTiet(); veTietKiem();
    $('loi-cuon').textContent = '';
    $('khoi-cuon').hidden = !!window.XEM_THU || dangChay();
    veKho();
  }

  function chonPhuongAn(id) {
    chonTay = id;
    soDoChon = null; khoaChon = null;
    veKetQua();
  }

  function doiUuTien() {
    chonTay = null;
    veKetLuan(); veThe(); veBieuDo();
    /* so với phương án đang vẽ ở bảng: thanh kéo đã đổi giá trị trước khi hàm này chạy */
    if (dangXem()?.id !== paDaVe) { soDoChon = null; khoaChon = null; veChiTiet(); veTietKiem(); }
  }

  /* ---------- Giá vải ---------- */
  let henGia = null;
  function loiGia(chu) {
    $('loi-gia').textContent = chu;
    if (chu) $('o-gia').setAttribute('aria-invalid', 'true'); else $('o-gia').removeAttribute('aria-invalid');
  }
  function kiemGia() {
    clearTimeout(henGia);
    const g = docGia($('o-gia').value);
    if (g === null || g >= 1000) return loiGia('');
    loiGia(Number.isNaN(g) ? 'Không hiểu giá này. Gõ như 85.000 hoặc 85k.' : `Giá ${soVN(g)} đ/m thấp quá. Ý bạn là ${soVN(g)}k?`);
  }

  /* ---------- Sửa đơn, đơn mới ---------- */
  function hienBieuMau(mo) {
    document.body.classList.toggle('mo-form', mo);
    $('mo-bieu-mau').setAttribute('aria-expanded', String(mo));
    $('mo-bieu-mau').textContent = mo ? 'Ẩn phần nhập đơn' : 'Sửa hoặc nhập đơn';
    $('ghi-nap').hidden = true;
  }

  async function suaDon() {
    const nut = $('sua-don'), l = luot;
    nut.disabled = true;
    $('loi-sua').textContent = '';
    try {
      const don = await goi(url('/don.json'));
      if (l !== luot) return;
      if (don.ghep) { $('loi-sua').textContent = 'Đơn ghép không sửa trên biểu mẫu được. Hãy sửa đơn gốc rồi ghép lại.'; return; }
      await Nhap.nap(don);
      if (l !== luot) return;
      hienBieuMau(true);
      $('ghi-nap').textContent = `Đã nạp đơn “${don.ten || viec.ten}” vào biểu mẫu. ` +
        (window.XEM_THU ? 'Bản xem thử chỉ xem được, không tính lại được.' : 'Đổi số cần đổi rồi bấm “Lập kế hoạch cắt”.');
      $('ghi-nap').hidden = false;
      $('bieu-mau').scrollIntoView({ behavior: 'smooth' });
      $('bang-co').querySelector('.o-sl')?.focus({ preventScroll: true });
    } catch (e) {
      if (l === luot) $('loi-sua').textContent = 'Không mở lại được đơn này: ' + e.message;
    } finally { nut.disabled = false; }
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
      [...daChon].forEach((m) => { if (!ds.some((d) => d.id === m && d.tom_tat)) daChon.delete(m); });
      $('khoi-gop').hidden = !!window.XEM_THU || ds.filter((d) => d.tom_tat).length < 2;
      veNutGop();
      donMauSan = ds.find((d) => d.mau)?.id ?? null;
      $('xem-mau').hidden = !donMauSan;
      $('don-mau').classList.toggle('chinh-phu', !donMauSan);
      veLichSuChon();
      return ds;
    } catch (e) {
      $('ds-cu').textContent = '';
      $('ds-cu').append(el('li', { class: 'mo-ta', chu: 'Không tải được danh sách: ' + e.message }));
      return [];
    }
  }

  /* ---------- Ghép đơn nhỏ ---------- */
  const daChon = new Set();  // mã các đơn đang được đánh dấu để cắt chung

  function veNutGop() {
    $('nut-gop').disabled = daChon.size < 2 || daChon.size > 6;
    $('hoi-gop').hidden = true;
    $('loi-gop').textContent = daChon.size > 6 ? 'Mỗi lần chỉ ghép được tối đa 6 đơn.' : '';
  }

  async function gopDon() {
    const nut = $('dong-y-gop');
    nut.disabled = true;
    try {
      const { id } = await goi('/api/gop-don', { method: 'POST', body: JSON.stringify({ id: [...daChon].sort() })  /* mã mở đầu bằng giờ tạo: đơn cũ hơn là A */ });
      daChon.clear();
      moTrang(id);
      taiLichSu();
    } catch (e) { $('loi-gop').textContent = e.message; }
    finally { nut.disabled = false; }
  }

  function dongLichSu(d) {
    const t = d.tom_tat;
    const luc = new Date(d.tao_luc).toLocaleString('vi-VN', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
    const li = el('li', { 'data-ma': d.id });
    const nutBen = el('div', { class: 'nut-ben' });
    const thuong = () => {
      nutBen.textContent = '';
      nutBen.append(el('button', { type: 'button', class: 'nut-phu', chu: 'Mở', 'aria-label': `Mở ${d.ten}`, onclick: () => moTrang(d.id) }));
      if (!window.XEM_THU && !d.mau) nutBen.append(el('button', { type: 'button', class: 'nut-phu', chu: 'Xóa', 'aria-label': `Xóa ${d.ten}`, onclick: hoiXoa }));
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
    if (!window.XEM_THU && d.tom_tat) {
      const o = el('input', { type: 'checkbox', class: 'chon-gop', 'aria-label': `Chọn ${d.ten} để cắt chung` });
      o.checked = daChon.has(d.id);
      o.addEventListener('change', () => { if (o.checked) daChon.add(d.id); else daChon.delete(d.id); veNutGop(); });
      li.append(o);
    }
    li.append(el('div', { class: 'tt-cu' },
      el('strong', { chu: d.ten }),
      el('span', { class: 'mo-ta', chu: [d.mau ? 'Đơn mẫu có sẵn' : luc, TRANG_THAI[d.trang_thai] || d.trang_thai, `${soVN(d.tong_bo)} bộ`, t ? `${t.so_lan_cat} lần cắt, ${met(t.tong_vai_m)}` : ''].filter(Boolean).join(' · ') })),
      nutBen);
    return li;
  }

  function veLichSuChon() {
    $('ds-cu').querySelectorAll('li[data-ma]').forEach((li) => li.classList.toggle('chon', li.dataset.ma === ma));
  }

  function cuonToiKetQua() {
    if (hep()) scrollTo(0, 0);
    else $('vung-ket-qua').scrollIntoView({ behavior: 'smooth' });
  }

  function moTrang(id) {
    location.hash = 'don/' + encodeURIComponent(id);
    /* chờ trang mở đơn (hashchange) rồi mới cuộn */
    setTimeout(cuonToiKetQua, 0);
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
      const { id } = await goi('/api/jobs', { method: 'POST', body: JSON.stringify(don) });
      moTrang(id);
      taiLichSu();
    });
    $('bieu-mau').hidden = false;
    $('don-mau').disabled = false;
    addEventListener('hashchange', () => { if (maTrenDiaChi() !== ma) moDon(maTrenDiaChi()); });
    const ds = await taiLichSu();
    if (maTrenDiaChi()) moDon(maTrenDiaChi());
    else if (window.XEM_THU && ds.length) location.hash = 'don/' + encodeURIComponent(donMauSan || ds[0].id);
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
  $('o-gia').addEventListener('input', () => {
    clearTimeout(henGia);
    loiGia('');
    henGia = setTimeout(kiemGia, 900);
    if (dsPhuongAn().length) { veKetLuan(); veThe(); }
  });
  $('o-gia').addEventListener('change', kiemGia);
  $('ve-goi-y').addEventListener('click', () => { chonTay = null; soDoChon = null; khoaChon = null; veKetQua(); });
  /* ---------- Sửa sơ đồ bằng tay ---------- */
  let dangSua = false;
  function dongSua() {
    dangSua = false;
    SoDo.tatSua();
    $('thanh-sua').hidden = true;
    $('nut-sua').hidden = false;
    $('loi-sua-tay').textContent = '';
  }
  function hienSua(t) {
    const goc = dangXem().so_do.find((s) => s.id === soDoChon), chenh = Math.round((t.dai - goc.dai_mm) / 10);
    $('tt-sua').textContent = `Dài ${soVN(t.dai / 1000, 2)} m` + (chenh ? ` (${chenh > 0 ? 'thêm' : 'bớt'} ${soVN(Math.abs(chenh))} cm)` : '') +
      `, đã dời ${t.soDoi} mảnh` + (t.xau ? `, ${t.xau} mảnh đang chạm hoặc ra ngoài (tô đỏ)` : '') +
      (t.chon ? `. Đang chọn: ${t.chon.id}, cỡ ${t.chon.co}, bộ ${t.chon.bo}.` : '.');
    $('nut-quay').hidden = !['manh_180', 'tu_do'].includes(viec.don?.cai_dat?.huong);
    $('nut-quay').disabled = !t.quayDuoc;
    $('nut-hoan-tac').disabled = !t.hoanTac;
    $('luu-sua').disabled = !t.soDoi || t.xau > 0;
    $('thanh-sua').querySelectorAll('[data-day]').forEach((b) => { b.disabled = !t.chon; });
  }
  $('nut-sua').addEventListener('click', () => {
    dangSua = true;
    $('thanh-sua').hidden = false;
    $('nut-sua').hidden = true;
    SoDo.batSua(hienSua);
  });
  $('thoi-sua').addEventListener('click', dongSua);
  $('nut-quay').addEventListener('click', SoDo.quay);
  $('nut-hoan-tac').addEventListener('click', SoDo.hoanTac);
  $('thanh-sua').querySelectorAll('[data-day]').forEach((b) => b.addEventListener('click', () => SoDo.daySat(...b.dataset.day.split(',').map(Number))));
  $('luu-sua').addEventListener('click', async () => {
    const nut = $('luu-sua'), l = luot, ds = $('loi-sua-tay');
    ds.textContent = '';
    nut.disabled = true;
    try {
      const b = await goi(url(`/so-do/${encodeURIComponent(soDoChon)}/luu`), { method: 'POST', body: JSON.stringify({ doi: SoDo.layDoi() }) });
      if (l !== luot) return;
      if (b.hop_le) {
        dongSua(); $('thong-bao').textContent = 'Đã lưu sơ đồ sửa tay.';
        await hoi();   // vẽ lại xong mới báo, vì vẽ lại thì xóa ô báo lỗi của mục kho cuộn
        if (l === luot) $('loi-cuon').textContent = b.bo_kho ? 'Sơ đồ vừa sửa dài ra nên có cuộn không còn đủ vải. Bấm “Tính theo kho cuộn” để chia lại.' : '';
      }
      else { b.loi.slice(0, 5).forEach((c) => ds.append(el('li', { chu: c }))); nut.disabled = false; }
    } catch (e) { if (l === luot) { ds.append(el('li', { chu: e.message })); nut.disabled = false; } }
  });

  /* ---------- So với kế hoạch xưởng đang dùng ---------- */
  function veTietKiem() {
    const p = dangXem(), o = $('kq-tiet-kiem'), ghi = $('ghi-tiet-kiem');
    o.textContent = ghi.textContent = '';
    const vai = docSo($('o-cu-vai').value), lan = docSo($('o-cu-lan').value, true), don = docSo($('o-don-thang').value, true);
    if (!p || !(vai > 0)) return;
    const bot = vai - p.tong_vai_m, gia = giaVai(), giaCat = docGia($('o-gia-cat').value) || 0;
    const ds = [`${bot >= 0 ? 'Bớt' : 'Tốn thêm'} ${met(Math.abs(bot))} vải (${phanTram(Math.abs(bot) / vai)})`];
    if (lan > 0 && lan !== p.so_lan_cat) ds.push(`${lan > p.so_lan_cat ? 'bớt' : 'thêm'} ${Math.abs(lan - p.so_lan_cat)} lần cắt`);
    o.textContent = ds.join(', ') + '.';
    const tienBot = bot * gia + (lan > 0 ? (lan - p.so_lan_cat) * giaCat : 0);
    if (gia) o.textContent += ` ${tienBot >= 0 ? 'Tiết kiệm' : 'Tốn thêm'} khoảng ${soVN(Math.round(Math.abs(tienBot) / 1000) * 1000)} đồng cho đơn này` +
      (don > 0 ? `, ${soVN(Math.round(Math.abs(tienBot) * don / 1e6))} triệu đồng mỗi tháng với ${soVN(don)} đơn như vậy.` : '.');
    ghi.textContent = (gia ? `Tính với giá vải ${soVN(gia)} đ/m${giaCat && lan > 0 ? ` và ${soVN(giaCat)} đ mỗi lần cắt` : ''}. ` : 'Nhập giá vải ở phần “Chọn phương án” để ra số tiền. ') +
      'Chỉ đúng khi hai bên cùng khổ vải, cùng số lượng và cùng luật hướng mảnh.';
  }
  ['o-cu-vai', 'o-cu-lan', 'o-gia-cat', 'o-don-thang', 'o-gia'].forEach((id) => $(id).addEventListener('input', veTietKiem));

  /* ---------- Theo kho cuộn ---------- */
  const khoCm = (mm) => `${soVN(mm / 10, mm % 10 ? 1 : 0)} cm`;
  const o = (ten, chu, lop) => el('td', { 'data-ten': ten, class: lop, chu });
  const bang = (dau, hang) => el('table', {}, el('thead', {}, el('tr', {}, dau.map((c) => el('th', { scope: 'col', chu: c })))), el('tbody', {}, hang));
  const VIEC_CUON = { khong_dung: 'không mở', tra_kho: 'cất lại kho', bo: 'mẩu bỏ' };
  let donDaDien = null;   // đơn mà ô cuộn đã điền sẵn, để không ghi đè chữ người dùng đang sửa

  function dienKho() {
    if (donDaDien === ma) return;
    donDaDien = ma;
    const c = khoPA();
    $('o-cuon').value = c ? chuDsCuon(c.kho_cuon.cuon) : '';
    $('o-giu-2').value = String(c?.kho_cuon.giu_m ?? viec.don?.cai_dat?.giu_m ?? 10).replace('.', ',');
    $('o-da-cat').textContent = '';
    cacCo().forEach((t, i) => $('o-da-cat').append(el('div', { 'data-truong': true }, el('label', { for: `o-da-cat-${i}`, chu: `Cỡ ${t}` }),
      el('input', { id: `o-da-cat-${i}`, inputmode: 'numeric', autocomplete: 'off', value: c?.da_cat?.[t] || '' }))));
    $('cat-do').open = !!c?.da_cat;
  }

  function ketLuanKho(p) {
    const k = p.kho_cuon, thieu = Object.entries(k.thieu);
    if (thieu.length) return `Kho này không đủ vải: còn thiếu ${thieu.map(([t, n]) => `${soVN(n)} bộ ${t}`).join(', ')}. Cần mua thêm khoảng ${met(k.mua_them_m)}.`;
    const c = k.moc.chia_sau, bot = c ? c.chi_phi_m - k.chi_phi_m : 0;
    const dau = `Đủ vải: trải ${met(k.trai_m)}, mẩu bỏ ${met(k.bo_m)}, ${soVN(k.lan_cat)} lần cắt.`;
    if (c && c.thieu_bo) return `${dau} Lập theo khổ hẹp nhất rồi mới chia cuộn thì kho này không đủ vải.`;
    return bot > 0.002 * c?.chi_phi_m ? `${dau} Ít hơn ${met(bot)} so với lập theo khổ hẹp nhất rồi mới chia cuộn${giaVai() ? `, khoảng ${tien(bot)}` : ''}.` : dau;
  }

  function veKho() {
    if (dangChay()) return;   // mục này chỉ hiện khi đã tính xong
    dienKho();
    const vung = $('kq-cuon'), p = khoPA();
    vung.textContent = '';
    vung.classList.toggle('kq-kho', !!p);
    if (!p) return;
    const k = p.kho_cuon;
    vung.append(el('p', { class: 'ket-tk', chu: ketLuanKho(p) }));
    const mocs = [['Theo kho cuộn', k, true], ['Lập theo khổ hẹp nhất, rồi chia cuộn', k.moc.chia_sau], ['Lập theo khổ hẹp nhất, lấy cuộn theo danh sách', k.moc.lan_luot]].filter((x) => x[1]);
    if (mocs.length > 1) {
      vung.append(el('h4', { chu: 'So trên cùng kho cuộn' }),
        bang(['Cách làm', 'Vải trải', 'Mẩu bỏ', 'Lần cắt', 'Cộng quy ra vải'], mocs.map(([ten, t, minh]) => el('tr', { class: minh ? 'cua-minh' : null }, el('th', { scope: 'row', chu: ten }),
          o('Vải trải', met(t.trai_m)), o('Mẩu bỏ', met(t.bo_m)), o('Lần cắt', soVN(t.lan_cat)),
          o('Cộng quy ra vải', t.thieu_bo ? `thiếu vải cho ${soVN(t.thieu_bo)} bộ` : met(t.chi_phi_m))))),
        el('p', { class: 'mo-ta', chu: `Mỗi lần cắt tính bằng ${soVN(viec.don?.cai_dat?.gia_cat_m ?? 8)} m vải, mỗi cuộn cắt dở phải cất lại kho tính 3 m (đơn sau dùng sẽ lại thừa một đầu cuộn), mỗi lần đưa lại một cuộn lên bàn tính 0,2 m. Cả ba cách đều không nối vải giữa lớp; xưởng có nối vải thì mẩu bỏ của cách cuối sẽ ít hơn.` }));
    }
    vung.append(...[el('h4', { chu: 'Phiếu trải: lần nào lấy cuộn nào' }),
      bang(['Lần cắt', 'Sơ đồ', 'Khổ', 'Số lớp', 'Lấy từ cuộn'], k.phieu.map((x, i) => {
        const s = p.so_do.find((y) => y.stt === x.so_do);
        return el('tr', {}, el('th', { scope: 'row', class: 'lien', chu: `Lần ${i + 1}` }), o('Sơ đồ', `Sơ đồ ${x.so_do}`, 'lien'), o('Khổ', khoCm(s.kho_mm), 'lien'), o('Số lớp', soVN(x.lop)),
          el('td', { 'data-ten': 'Lấy từ cuộn' }, el('span', { class: 'gia-tri' }, x.cuon.map((c) => el('span', { class: 'cuon-lop', chu: `${c.cuon}${c.mo_do ? '*' : ''}: ${soVN(c.lop)} lớp` })))));
      })),
      k.phieu.some((x) => x.cuon.some((c) => c.mo_do)) ? el('p', { class: 'mo-ta', chu: 'Dấu * là phần còn lại của cuộn đã trải ở lần cắt trước: ghi tên cuộn lên đầu vải và giữ lại, đừng bỏ.' }) : null,
      el('h4', { chu: 'Sau khi cắt, mỗi cuộn còn lại' }),
      bang(['Cuộn', 'Dài', 'Khổ', 'Còn lại', 'Việc cần làm'], k.cuon.map((c) => el('tr', {}, el('th', { scope: 'row', chu: c.ten }),
        o('Dài', met(c.met)), o('Khổ', khoCm(c.kho_mm)), o('Còn lại', met(c.con_m)), o('Việc cần làm', VIEC_CUON[c.viec])))),
      el('p', { class: 'mo-ta', chu: 'Mỗi lớp lấy trọn từ một cuộn nên các mảnh của một sản phẩm luôn cùng tông màu.' }),
      dangXem() === p ? null : el('button', { type: 'button', class: 'nut-phu', chu: 'Xem sơ đồ và tải file của kế hoạch này', onclick: () => { chonPhuongAn('kho'); $('khoi-so-do').scrollIntoView({ block: 'start' }); } })].filter(Boolean));
  }

  async function guiCuon(viecLam) {
    const l = luot;
    $('loi-cuon').textContent = '';
    $('nut-kho').disabled = $('nut-cuon').disabled = true;
    try { await viecLam(l); }
    catch (e) { if (l === luot) $('loi-cuon').textContent = e.message; }
    finally { $('nut-kho').disabled = $('nut-cuon').disabled = false; $('cho-kho').textContent = ''; }
  }

  $('nut-kho').addEventListener('click', () => guiCuon(async (l) => {
    const cuon = docDsCuon($('o-cuon').value), giu = docSo($('o-giu-2').value), daCat = {};
    if (!cuon.length) throw new Error('Nhập ít nhất một cuộn vải.');
    if (!(giu >= 0 && giu <= 200)) throw new Error('Mức cất lại kho phải từ 0 đến 200 m.');
    cacCo().forEach((t, i) => {
      const n = docSo($(`o-da-cat-${i}`).value, true);
      if (Number.isNaN(n)) throw new Error(`Số đã cắt cỡ ${t} phải là số nguyên.`);
      if (n) daCat[t] = n;
    });
    $('cho-kho').textContent = 'Đang chọn sơ đồ cho từng cuộn, khoảng 10 giây…';
    const p = await goi(url('/theo-kho'), { method: 'POST', body: JSON.stringify({ cuon, giu_m: giu, da_cat: daCat }) });
    if (l !== luot) return;
    viec.ket_qua.phuong_an = [...dsPhuongAn().filter((x) => x.id !== 'kho'), p];
    chuKy = JSON.stringify(viec.ket_qua.phuong_an) + '|' + viec.trang_thai;
    chonPhuongAn('kho');
  }));

  $('nut-cuon').addEventListener('click', () => guiCuon(async (l) => {
    const p = dangXem(), kq = $('kq-cuon');
    const r = await goi(url(`/${encodeURIComponent(p.id)}/cuon`), { method: 'POST', body: JSON.stringify({ cuon: docDsCuon($('o-cuon').value) }) });
    if (l !== luot || dangXem().id !== p.id) return;
    kq.textContent = '';
    kq.append(el('p', { class: 'tong', chu: `Mở ${r.mo} cuộn, đầu cuộn thừa tổng cộng ${met(r.dau_cuon_m)}${r.toi_uu ? ' (ít nhất có thể)' : ''}.` }),
      bang(['Cuộn', 'Dài', 'Trải', 'Còn lại', 'Đầu cuộn đủ cho'], r.cuon.map((c) => el('tr', {}, el('th', { scope: 'row', chu: c.ten }),
        o('Dài', met(c.met)), o('Trải', c.dung ? Object.entries(c.lop).map(([s, n]) => `${n} lớp sơ đồ ${s}`).join(', ') : 'không dùng'),
        o('Còn lại', met(c.con_m)), o('Đầu cuộn đủ cho', c.goi_y ? `một lớp ${c.goi_y}` : '–')))),
      el('p', { class: 'mo-ta', chu: 'Cách này coi mọi cuộn đều đủ khổ của phương án đang xem. Mỗi lớp lấy trọn từ một cuộn, không nối vải.' }));
  }));

  $('nut-in').addEventListener('click', async () => { await vePhieu(); print(); });
  $('sua-don').addEventListener('click', suaDon);
  $('nut-gop').addEventListener('click', () => { $('loi-gop').textContent = ''; $('hoi-gop').hidden = false; $('dong-y-gop').focus(); });
  $('thoi-gop').addEventListener('click', () => { $('hoi-gop').hidden = true; });
  $('dong-y-gop').addEventListener('click', gopDon);
  $('don-moi').addEventListener('click', () => { location.hash = ''; scrollTo(0, 0); });
  $('mo-bieu-mau').addEventListener('click', () => hienBieuMau(!document.body.classList.contains('mo-form')));
  $('xem-mau').addEventListener('click', () => { if (donMauSan) moTrang(donMauSan); });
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
