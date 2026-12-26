// Trang xưởng: đặt bảng giá, xem đơn của khách, báo giá trọn gói theo giá gợi ý, nhận liên hệ khi được chọn và báo tiến độ.
'use strict';
const daBao = () => nho.doc('xuong-da-bao', {}); // mã đơn -> khóa báo giá của xưởng này
const LOAI = { quan: 'Công may quần', ao_khoac: 'Công may áo khoác', tui: 'Công may túi', rieng: 'Công may rập của khách' };
const rieng = () => ({ cong: {}, phu_lieu: null, loi_pct: 20, ...nho.doc('xuong-gia-rieng', {}) });
const docSo = (chu) => { const s = String(chu ?? '').trim().replace(/\./g, '').replace(',', '.'); return s === '' ? null : /^\d+(\.\d+)?$/.test(s) ? Number(s) : NaN; };
const ngayThang = (ms) => new Date(ms).toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit', year: 'numeric' });
let DS = [], loc = 'moi';

// ---------- Vào trang ----------
async function mo() {
  try { await xem(); } catch (e) {
    if (e.canMa) { $('#vao').hidden = false; $('#vao input').focus(); return; }
    loi($('#loi'), e);
  }
  $('#trong').hidden = false;
  moBangGia();
}
$('#vao-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const o = $('.loi', e.target), nut = $('button', e.target);
  loi(o);
  try { await cho(nut, 'Đang kiểm…', () => goi('/api/xuong/vao', { ma: e.target.ma.value })); $('#vao').hidden = true; await mo(); } catch (x) { loi(o, x); }
});

// ---------- Bảng giá ----------
async function moBangGia() {
  const { vai } = await goi('/api/ban-le/danh-muc'), mau = vai.filter((v) => v.gia_mau).length;
  $('#bang-gia-ghi').textContent = mau ? `${mau} loại vải còn để giá mẫu` : '';
  $('#gia-vai').replaceChildren(...vai.map((v) => tao('tr', { 'data-ma': v.ma }, tao('th', { scope: 'row' }, v.ten, v.gia_mau ? tao('span', { class: 'nho' }, ' giá mẫu') : null),
    tao('td', {}, tao('input', { name: 'gia', inputmode: 'numeric', autocomplete: 'off', 'aria-label': `Giá ${v.ten}`, value: vn(v.gia_vai) })), tao('td', {}, tao('input', { name: 'kho', inputmode: 'decimal', autocomplete: 'off', 'aria-label': `Khổ ${v.ten}`, value: vn(v.kho_vai_mm / 10, 1) })))));
  const r = rieng(), o = (nhan, gt, dat) => tao('label', {}, nhan, tao('input', { inputmode: 'numeric', autocomplete: 'off', placeholder: 'chưa có', value: gt == null ? '' : vn(gt, 1), oninput: (e) => {
    const n = docSo(e.target.value);
    e.target.setCustomValidity(Number.isNaN(n) ? 'Chỉ nhập số' : '');
    if (!Number.isNaN(n)) { const m = rieng(); dat(m, n); nho.ghi('xuong-gia-rieng', m); hien(); }
  } }));
  $('#gia-rieng').replaceChildren(...Object.entries(LOAI).map(([k, ten]) => o(`${ten} (đ/cái) `, r.cong[k], (m, n) => { m.cong = { ...m.cong, [k]: n }; })),
    o('Phụ liệu (đ/cái) ', r.phu_lieu, (m, n) => { m.phu_lieu = n; }), o('Muốn lời (%) ', r.loi_pct, (m, n) => { m.loi_pct = n; }));
}
$('#gia-rieng-form').addEventListener('submit', (e) => e.preventDefault());
$('#gia-vai-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const o = $('.loi', e.target), vai = {};
  loi(o); $('#gia-vai-xong').textContent = '';
  for (const h of e.target.querySelectorAll('tr[data-ma]')) {
    const [g, k] = ['gia', 'kho'].map((t) => $(`[name=${t}]`, h)), moi = { gia_vai: docSo(g.value), kho_vai_mm: docSo(k.value) * 10 };
    if ([moi.gia_vai, moi.kho_vai_mm].some((x) => !x)) { loi(o, 'Giá và khổ vải phải là số'); return; }
    if (g.value !== g.defaultValue || k.value !== k.defaultValue) vai[h.dataset.ma] = moi;
  }
  if (!Object.keys(vai).length) { $('#gia-vai-xong').textContent = 'Chưa có ô nào đổi.'; return; }
  try { await cho($('button', e.target), 'Đang lưu…', () => goi('/api/xuong/bang-gia', { vai })); await moBangGia(); $('#gia-vai-xong').textContent = 'Đã lưu. Khách mở trang sẽ thấy giá mới.'; } catch (x) { loi(o, x); }
});

// ---------- Danh sách đơn ----------
const nhom = (y) => (y.tt?.trang_thai === 'duoc_chon' ? 'duoc' : y.tt?.trang_thai === 'khong_chon' || (y.da_chon && !y.tt) ? 'xong' : y.tt ? 'cho' : 'moi');
const TEN_NHOM = { moi: 'Chưa báo giá', cho: 'Chờ khách chọn', duoc: 'Đơn của bạn', xong: 'Khách chọn xưởng khác' };

async function xem() {
  const ds = (await goi('/api/xuong/danh-sach')).yeu_cau, da = daBao();
  DS = await Promise.all(ds.map(async (y) => ({ ...y, tt: da[y.ma] ? await goi('/api/xuong/lien-he', { ma: y.ma, khoa_xuong: da[y.ma] }).catch(() => null) : null, han: y.can_trong_ngay ? (y.luc + y.can_trong_ngay * 86400) * 1000 : null })));
  loi($('#loi'));
  hien();
}

function hien() {
  $('#loc').replaceChildren(...Object.entries(TEN_NHOM).map(([k, ten]) => tao('button', { type: 'button', class: 'nut-goi-y', 'aria-pressed': String(k === loc), onclick: () => { loc = k; hien(); } }, `${ten} (${DS.filter((y) => nhom(y) === k).length})`)));
  const ds = DS.filter((y) => nhom(y) === loc).sort((a, b) => (a.han ?? Infinity) - (b.han ?? Infinity) || b.luc - a.luc); // đơn gấp lên đầu
  $('#ds').replaceChildren(...(ds.length ? ds.map(the) : [tao('p', { class: 'trong' }, `Không có đơn nào ở mục “${TEN_NHOM[loc]}”.`)]));
}

// Giá gợi ý: tiền vải + công + phụ liệu, cộng phần lời rồi làm tròn lên 1.000 đ. Thiếu công may hay số mét thì chưa gợi ý.
function goiY(y) {
  const r = rieng(), cong = r.cong[y.loai];
  if (y.vai_moi_cai == null || cong == null) return null;
  const von = y.vai_moi_cai + cong + (r.phu_lieu || 0);
  return { cong, phu: r.phu_lieu || 0, von, gia: Math.ceil(von * (1 + (r.loi_pct || 0) / 100) / 1000 - 1e-9) * 1000, loi_pct: r.loi_pct || 0 };
}

function the(y) {
  return tao('article', { class: 'the yc-xuong' },
    ve(y.hinh.khung, y.hinh.d.map((d) => [d]), `Các miếng rập của ${y.ten_rap}`, 20),
    tao('div', {}, tao('h2', {}, `${y.ten_rap}, ${vn(y.so_cai)} cái`), tao('p', { class: 'nho' }, `Mã ${y.ma}, gửi ${ngayThang(y.luc * 1000)}, ${y.so_tra_loi ? `${y.so_tra_loi} xưởng đã báo giá` : 'chưa xưởng nào báo giá'}`),
      y.han ? tao('p', { class: 'nhac' }, `Cần xong trước ${ngayThang(y.han)} (${vn(y.can_trong_ngay)} ngày từ lúc gửi)`) : null,
      tao('p', {}, Object.entries(y.so_luong).map(([c, n]) => `cỡ ${c} ${vn(n)} cái`).join(', ')),
      tao('p', {}, `${y.ten_vai}, khổ ${vn(y.kho_vai_mm / 10)} cm, ${vn(y.gia_vai)} đ/m${y.co_chieu ? ', xếp một chiều' : ''}`),
      tao('p', {}, y.met == null ? 'Số mét vải: đang xếp thử, bạn tải lại sau ít giây.' : `Xếp hết ${vn(y.met, 1)} m, nên mua ${vn(y.met_mua, 1)} m, tiền vải ${vn(y.tien_vai)} đ`),
      y.ghi_chu ? tao('p', { class: 'ghi-chu' }, tao('b', {}, 'Khách dặn: '), y.ghi_chu) : null,
      tao('div', { class: 'hang' }, tao('a', { class: 'nut', href: `/ke-hoach?don=${encodeURIComponent(y.ma)}${y.co_chieu ? '&mot-chieu' : ''}` }, 'Mở bằng công cụ xếp'), tao('a', { class: 'nut', href: `/api/xuong/de/${encodeURIComponent(y.ma)}`, download: `don_${y.ma}.json` }, 'Tải file đơn'))),
    tao('div', {}, ...ketQua(y)));
}

function ketQua(y) {
  const t = y.tt, bao = t && tao('p', {}, `Bạn báo ${vn(t.bao.gia_moi_cai)} đ/cái, cả đơn ${vn(t.bao.gia_moi_cai * y.so_cai)} đ, xong trong ${t.bao.so_ngay} ngày.`);
  if (nhom(y) === 'duoc') return [tao('div', { class: 'duoc-chon' }, tao('b', {}, 'Khách đã chọn xưởng của bạn'), tao('p', {}, `${t.ten}: ${t.lien_he}`)), bao,
    tao('label', {}, 'Đơn đang tới bước ', tao('select', { onchange: async (e) => { try { y.tt = await goi('/api/xuong/tien-do', { ma: y.ma, khoa_xuong: daBao()[y.ma], tien_do: e.target.value }); loi($('#loi')); } catch (x) { loi($('#loi'), x); } } }, ...t.cac_buoc.map((b) => tao('option', { selected: b === t.tien_do }, b)))), tao('p', { class: 'nho' }, 'Khách thấy bước này ở trang của họ.')];
  if (nhom(y) === 'xong') return [tao('p', {}, 'Khách đã chọn xưởng khác.'), bao];
  if (t) return [bao, tao('p', { class: 'nho' }, 'Đang chờ khách chọn.'), tao('details', {}, tao('summary', {}, 'Sửa báo giá'), bieuMau(y))];
  return [bieuMau(y)];
}

function bieuMau(y) {
  const o = tao('p', { class: 'loi', role: 'alert', hidden: true }), g = goiY(y), cu = y.tt?.bao, lai = tao('p', { class: 'nho', 'aria-live': 'polite' });
  const oGia = tao('input', { name: 'gia', inputmode: 'numeric', autocomplete: 'off', required: true, value: cu ? vn(cu.gia_moi_cai) : g ? vn(g.gia) : '' });
  const soLai = () => { // so giá đang gõ với vốn, để không báo lỗ mà không biết
    const n = docSo(oGia.value);
    lai.className = g && n && n < g.von ? 'loi' : 'nho';
    lai.textContent = !g || !n ? '' : n < g.von ? `Thấp hơn vốn ${vn(g.von - n)} đ mỗi cái` : `Lời ${vn(n - g.von)} đ mỗi cái (${vn((n - g.von) / g.von * 100, 1)}%), cả đơn ${vn((n - g.von) * y.so_cai)} đ`;
  };
  oGia.addEventListener('input', soLai); soLai();
  const gom = (cu?.gom || ['vai', 'phu_lieu']);
  return tao('form', { onsubmit: async (e) => {
    e.preventDefault(); loi(o);
    const d = new FormData(e.target), khoa = daBao()[y.ma];
    try {
      const k = await cho($('button', e.target), 'Đang gửi…', () => goi('/api/xuong/tra-loi', { ma: y.ma, khoa_xuong: khoa, ten_xuong: d.get('ten_xuong'), gia_moi_cai: docSo(d.get('gia')), so_ngay: docSo(d.get('ngay')), gom: d.getAll('gom'), loi_nhan: d.get('loi_nhan') }));
      nho.ghi('xuong-da-bao', { ...daBao(), [y.ma]: k.khoa_xuong }); nho.ghi('ten-xuong', d.get('ten_xuong'));
      await xem();
    } catch (x) { loi(o, x); }
  } },
  g ? tao('p', { class: 'nho' }, `Gợi ý ${vn(g.gia)} đ: vải ${vn(y.vai_moi_cai)} + công ${vn(g.cong)} + phụ liệu ${vn(g.phu)} = vốn ${vn(g.von)} đ, lời ${vn(g.loi_pct, 1)}%.`)
    : tao('p', { class: 'nho' }, y.vai_moi_cai == null ? 'Chờ xếp thử xong sẽ có giá gợi ý.' : `Điền “${LOAI[y.loai]}” ở Bảng giá của xưởng để có giá gợi ý. Riêng tiền vải đã ${vn(y.vai_moi_cai)} đ mỗi cái.`),
  tao('label', {}, 'Giá trọn gói mỗi cái (đ) ', oGia), lai,
  tao('fieldset', {}, tao('legend', {}, 'Giá này gồm công may và'), ...Object.entries(GOM).map(([k, ten]) => tao('label', { class: 'tich' }, tao('input', { type: 'checkbox', name: 'gom', value: k, checked: gom.includes(k) }), ten))),
  tao('label', {}, 'Xong trong mấy ngày ', tao('input', { name: 'ngay', inputmode: 'numeric', autocomplete: 'off', required: true, value: cu ? cu.so_ngay : '' })),
  tao('label', {}, 'Tên xưởng ', tao('input', { name: 'ten_xuong', maxlength: 60, required: true, value: cu?.ten_xuong || nho.doc('ten-xuong', '') })),
  tao('label', {}, 'Lời nhắn ', tao('input', { name: 'loi_nhan', maxlength: 300, value: cu?.loi_nhan || '' })),
  tao('button', { class: 'nut chinh' }, cu ? 'Gửi giá mới' : 'Gửi báo giá'), o);
}
$('#lam-moi').addEventListener('click', (e) => cho(e.currentTarget, 'Đang tải…', () => xem().catch((x) => loi($('#loi'), x))));
mo();
