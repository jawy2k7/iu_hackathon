// Trang xưởng: đặt bảng vải và giá, xem đơn của khách, báo giá trọn gói theo giá gợi ý, nhận liên hệ khi được chọn và báo tiến độ.
'use strict';
const daBao = () => nho.doc('xuong-da-bao', {}); // mã đơn -> khóa báo giá của xưởng này
const daNhap = () => nho.doc('xuong-don-nhap', {}); // mã đơn xưởng tự nhập -> khóa để xem, sửa, xóa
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
  const vua = DS.find((y) => location.hash === `#don-${y.ma}`); // vừa nhập hay sửa xong thì mở đúng đơn đó
  if (vua) { loc = nhom(vua); hien(); $(location.hash)?.scrollIntoView(); }
  doiMet();
  moBangGia().catch((e) => loi($('#gia-vai-form > .loi'), e));
}
$('#vao-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const o = $('.loi', e.target), nut = $('button', e.target);
  loi(o);
  try { await cho(nut, 'Đang kiểm…', () => goi('/api/xuong/vao', { ma: e.target.ma.value })); $('#vao').hidden = true; await mo(); } catch (x) { loi(o, x); }
});

// ---------- Hai phần của trang ----------
function moPhan(k) {
  for (const p of ['don', 'vai']) {
    const t = $(`#tab-${p}`);
    t.setAttribute('aria-selected', String(p === k)); t.tabIndex = p === k ? 0 : -1;
    $(`#phan-${p}`).hidden = p !== k;
  }
}
for (const k of ['don', 'vai']) {
  $(`#tab-${k}`).addEventListener('click', () => moPhan(k));
  $(`#tab-${k}`).addEventListener('keydown', (e) => { if (/^Arrow(Left|Right)$/.test(e.key)) { const m = k === 'don' ? 'vai' : 'don'; moPhan(m); $(`#tab-${m}`).focus(); } });
}

// ---------- Vải và giá ----------
let RAP = [], VAI = [], DU = 0, mauXem = null, soMoi = 0; // mauXem: mẫu rập đang dùng để xem thử giá
const tron = (x) => (x < 1e6 ? Math.round(x / 1000) * 1000 : Math.round(x / 10000) * 10000);
const TEN_MOT = { quan: 'chiếc quần', ao_khoac: 'chiếc áo', tui: 'chiếc túi' };

async function moBangGia() {
  const d = await goi('/api/xuong/bang-gia');
  RAP = d.rap; DU = d.du_pct;
  mauXem = RAP.find((r) => r.ma === mauXem?.ma) || RAP[0];
  VAI = d.vai;
  $('#chon-mau').replaceChildren(...RAP.map((r) => tao('label', { class: 'mau' }, tao('input', { type: 'radio', name: 'mau', class: 'an', checked: r === mauXem, onchange: () => { mauXem = r; tinhThe(); } }), ve(r.hinh.khung, r.hinh.d.map((x) => [x]), '', 20), r.ten)));
  $('#gia-vai').replaceChildren(...VAI.map(theVai), tao('button', { type: 'button', class: 'them-vai', id: 'them-vai', onclick: themVai }, tao('b', {}, 'Thêm loại vải'), tao('span', { class: 'nho' }, 'Vải bạn có mà chưa nằm trong danh sách')));
  veRieng(); tinhThe(); hien();
}

// Ảnh chụp từ điện thoại thường rất nặng: thu nhỏ rồi mới gửi.
async function nenAnh(tep) {
  const a = await createImageBitmap(tep), k = Math.min(1, 720 / Math.max(a.width, a.height)), c = document.createElement('canvas');
  c.width = Math.round(a.width * k); c.height = Math.round(a.height * k);
  c.getContext('2d').drawImage(a, 0, 0, c.width, c.height);
  return c.toDataURL('image/jpeg', 0.82);
}

function theVai(v) {
  const moi = v.ma.startsWith('moi'), o = (nhan, ten, gt, dv) => tao('label', {}, nhan, tao('span', { class: 'don-vi' }, tao('input', { name: ten, inputmode: 'decimal', autocomplete: 'off', value: gt == null ? '' : vn(gt, 1) }), dv));
  const hinh = tao('div', { class: 'hinh-vai' }, anhVai(v)), ghi = tao('span', { class: 'nho' }, v.anh ? 'Ảnh của xưởng' : 'Hình vẽ minh họa');
  const the = tao('fieldset', { class: 'the-vai', 'data-ma': v.ma }, tao('legend', { class: 'an' }, v.ten || 'Loại vải mới'), hinh,
    tao('div', { class: 'hang ghi-anh' }, ghi, tao('label', { class: 'doi-anh' }, v.anh ? 'Đổi ảnh' : 'Dùng ảnh thật', tao('input', { type: 'file', class: 'an', accept: 'image/*', onchange: async (e) => {
      try { the.anh = await nenAnh(e.target.files[0]); $('img', hinh).src = the.anh; ghi.textContent = 'Ảnh mới, chưa lưu'; doiVai(); } catch { loi($('#gia-vai-form > .loi'), 'Không đọc được ảnh này, bạn chọn ảnh khác'); }
    } }))),
    moi ? tao('div', { class: 'moi' }, tao('label', {}, 'Tên vải ', tao('input', { name: 'ten', maxlength: 40, autocomplete: 'off' })),
      tao('label', {}, 'Gần giống loại nào ', tao('select', { name: 'kieu', onchange: (e) => { v.kieu = e.target.value; v.hop_voi = VAI.find((x) => x.ma === v.kieu).hop_voi; if (!the.anh) $('img', hinh).src = hinhVai(v.kieu); tinhThe(); } }, ...VAI.filter((x) => !x.rieng).map((x) => tao('option', { value: x.ma, selected: x.ma === v.kieu }, x.ten)))),
      tao('label', {}, 'Mô tả ngắn ', tao('input', { name: 'mo_ta', maxlength: 80, autocomplete: 'off', placeholder: 'mềm, thoáng, ít nhăn' })))
      : tao('div', {}, tao('h3', {}, v.ten, v.gia_mau ? tao('span', { class: 'nho' }, ' giá mẫu') : null), tao('p', { class: 'nho' }, noiChu(v.do_day, v.co_gian) || v.mo_ta), v.chat ? tao('p', { class: 'nho' }, v.chat) : null),
    tao('div', { class: 'hang' }, o('Giá ', 'gia', v.gia_vai, 'đ/m'), o('Khổ ', 'kho', v.kho_vai_mm / 10, 'cm')),
    tao('p', { class: 'khach-thay' }),
    tao('div', { class: 'hang cuoi' }, tao('label', { class: 'tich' }, tao('input', { type: 'checkbox', name: 'ban', checked: v.ban }), 'Cho khách chọn'),
      moi || v.rieng ? tao('button', { type: 'button', class: 'nut', onclick: () => xoaVai(v, the) }, moi ? 'Bỏ' : 'Xóa') : null));
  the.v = v;
  return the;
}

function themVai() {
  const the = theVai({ ma: `moi${++soMoi}`, ten: '', kieu: 'kate', hop_voi: VAI.find((x) => x.ma === 'kate').hop_voi, gia_vai: null, kho_vai_mm: 1500, ban: true, anh: null });
  $('#them-vai').before(the); tinhThe(); doiVai(); $('[name=ten]', the).focus();
}

async function xoaVai(v, the) {
  if (v.ma.startsWith('moi')) { the.remove(); doiVai(); return; }
  if (!confirm(`Xóa ${v.ten} khỏi bảng vải?`)) return;
  const o = $('#gia-vai-form > .loi');
  try { await goi('/api/xuong/bang-gia', { vai: { [v.ma]: null } }); the.remove(); VAI = VAI.filter((x) => x !== v); viDu(); loi(o); } catch (x) { loi(o, x); }
}

// Đọc một thẻ thành các ô đã đổi so với bản đang lưu
function docThe(the) {
  const v = the.v, moi = v.ma.startsWith('moi'), q = (t) => $(`[name=${t}]`, the), gia = docSo(q('gia').value), kho = docSo(q('kho').value), x = {};
  if (moi) Object.assign(x, { ten: q('ten').value, kieu: q('kieu').value, mo_ta: q('mo_ta').value, gia_vai: gia, kho_vai_mm: kho && kho * 10 });
  else {
    if (gia !== v.gia_vai) x.gia_vai = gia;
    if (kho === null || Math.abs(kho * 10 - v.kho_vai_mm) > 0.5) x.kho_vai_mm = kho && kho * 10;
  }
  if (q('ban').checked !== v.ban) x.ban = q('ban').checked;
  if (the.anh) x.anh = the.anh.split(',')[1];
  return x;
}
const cacThe = () => [...document.querySelectorAll('.the-vai')];
const daDoi = () => cacThe().some((t) => Object.keys(docThe(t)).length);
function doiVai() { $('#gia-vai-xong').textContent = daDoi() ? 'Có thay đổi chưa lưu. Khách vẫn đang thấy bảng cũ.' : ''; }

// Tiền vải của một cái cỡ giữa, tính như trang của khách
function motCai(gia, kho) {
  const r = mauXem, c = r.co[Math.min(1, r.co.length - 1)], met = r.mot_cai_mm2[c] / (r.che_pct / 100) / (kho * 10) / 1000 * (100 + DU) / 100;
  return { co: c, met, tien: met * gia };
}
function tinhThe() {
  if (!mauXem) return;
  $('#gia-ghi').textContent = `Dòng “Khách thấy” ở mỗi loại vải là tiền vải của một ${TEN_MOT[mauXem.loai] || 'cái'} cỡ ${motCai(1, 150).co}, mẫu ${mauXem.ten}.`;
  for (const t of cacThe()) {
    const g = docSo($('[name=gia]', t).value), k = docSo($('[name=kho]', t).value), p = $('.khach-thay', t), bat = $('[name=ban]', t).checked, m = g && k ? motCai(g, k) : null;
    t.classList.toggle('tat', !bat);
    p.replaceChildren(...(!bat ? ['Đang tắt, khách không thấy loại này.'] : !m ? ['Nhập giá và khổ để xem thử.'] : ['Khách thấy khoảng ', tao('b', {}, `${vn(tron(m.tien))} đ`), ` một cái, cần ${vn(m.met, 2)} m${t.v.hop_voi.includes(mauXem.loai) ? '' : '. Vải này ít hợp mẫu đang xem.'}`]));
  }
  viDu();
}
$('#gia-vai-form').addEventListener('input', () => { tinhThe(); doiVai(); });
$('#gia-vai-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const o = $('#gia-vai-form > .loi'), vai = {};
  loi(o);
  for (const t of cacThe()) {
    const x = docThe(t);
    if ([x.gia_vai, x.kho_vai_mm].some((n) => n !== undefined && !n)) { loi(o, `${t.v.ten || 'Loại vải mới'}: giá và khổ vải phải là số`); return; }
    if (Object.keys(x).length) vai[t.v.ma] = x;
  }
  if (!Object.keys(vai).length) { $('#gia-vai-xong').textContent = 'Chưa có gì thay đổi.'; return; }
  try { await cho($('.luu button', e.target), 'Đang lưu…', () => goi('/api/xuong/bang-gia', { vai })); await moBangGia(); $('#gia-vai-xong').textContent = 'Đã lưu. Khách mở trang sẽ thấy bảng mới.'; } catch (x) { loi(o, x); }
});
window.addEventListener('beforeunload', (e) => { if (daDoi()) e.preventDefault(); });

// ---------- Công, phụ liệu, lời: chỉ nằm trên trình duyệt này ----------
const SO_MAU = { cong: { quan: 45000, ao_khoac: 95000, tui: 25000, rieng: 60000 }, phu_lieu: 8000, loi_pct: 20 };
function veRieng() {
  const r = rieng(), o = (nhan, gt, dat) => tao('label', {}, nhan, tao('input', { inputmode: 'numeric', autocomplete: 'off', placeholder: 'chưa có', value: gt == null ? '' : vn(gt, 1), oninput: (e) => {
    const n = docSo(e.target.value);
    e.target.setCustomValidity(Number.isNaN(n) ? 'Chỉ nhập số' : '');
    if (!Number.isNaN(n)) { const m = rieng(); dat(m, n); nho.ghi('xuong-gia-rieng', m); viDu(); hien(); }
  } }));
  $('#gia-rieng').replaceChildren(...Object.entries(LOAI).map(([k, ten]) => o(`${ten} (đ/cái) `, r.cong[k], (m, n) => { m.cong = { ...m.cong, [k]: n }; })),
    o('Phụ liệu (đ/cái) ', r.phu_lieu, (m, n) => { m.phu_lieu = n; }), o('Muốn lời (%) ', r.loi_pct, (m, n) => { m.loi_pct = n; }));
}
$('#so-mau').addEventListener('click', () => { nho.ghi('xuong-gia-rieng', SO_MAU); veRieng(); viDu(); hien(); });
$('#gia-rieng-form').addEventListener('submit', (e) => e.preventDefault());

function viDu() {
  const t = cacThe().find((x) => $('[name=ban]', x).checked && x.v.hop_voi.includes(mauXem.loai) && docSo($('[name=gia]', x).value) && docSo($('[name=kho]', x).value));
  if (!t) { $('#vi-du').textContent = 'Bật ít nhất một loại vải hợp mẫu đang xem để thấy ví dụ.'; return; }
  const y = { loai: mauXem.loai, vai_moi_cai: tron(motCai(docSo($('[name=gia]', t).value), docSo($('[name=kho]', t).value)).tien) }, g = goiY(y), dau = `Ví dụ ${mauXem.ten}, vải ${t.v.ten || 'mới'}: `;
  $('#vi-du').textContent = g ? `${dau}vải ${vn(y.vai_moi_cai)} + công ${vn(g.cong)} + phụ liệu ${vn(g.phu)} = vốn ${vn(g.von)} đ. Lời ${vn(g.loi_pct, 1)}% nên gợi ý báo ${vn(g.gia)} đ một cái.`
    : `${dau}tiền vải khoảng ${vn(y.vai_moi_cai)} đ. Điền “${LOAI[y.loai]}” để có giá gợi ý.`;
}

// ---------- Danh sách đơn ----------
const nhom = (y) => (y.tt?.trang_thai === 'duoc_chon' ? 'duoc' : y.tt?.trang_thai === 'khong_chon' || (y.da_chon && !y.tt) ? 'xong' : y.tt ? 'cho' : 'moi');
const TEN_NHOM = { moi: 'Chưa báo giá', cho: 'Chờ khách chọn', duoc: 'Đơn của bạn', xong: 'Khách không chọn' };

async function xem() {
  const da = daBao(), khoa = daNhap(), coNhap = Object.keys(khoa).length;
  const [chung, tuNhap] = await Promise.all([goi('/api/xuong/danh-sach'), coNhap ? goi('/api/xuong/don-nhap', { don: Object.entries(khoa).map(([ma, khoa_nhap]) => ({ ma, khoa_nhap })) }) : { yeu_cau: [] }]);
  const ds = [...tuNhap.yeu_cau.map((y) => ({ ...y, nhap: true })), ...chung.yeu_cau];
  DS = await Promise.all(ds.map(async (y) => ({ ...y, tt: da[y.ma] ? await goi('/api/xuong/lien-he', { ma: y.ma, khoa_xuong: da[y.ma] }).catch(() => null) : null, han: y.can_trong_ngay ? (y.luc + y.can_trong_ngay * 86400) * 1000 : null })));
  loi($('#loi'));
  hien();
  $('#tab-don').textContent = `Đơn của khách (${DS.filter((y) => nhom(y) === 'moi').length} chưa báo giá)`;
}

async function donMau(nut) {
  const xoa = DS.some((y) => y.mau);
  try { await cho(nut, xoa ? 'Đang xóa…' : 'Đang thêm…', () => goi(xoa ? '/api/xuong/xoa-mau' : '/api/xuong/don-mau', {})); loc = 'moi'; await xem(); doiMet(); } catch (x) { loi($('#loi'), x); }
}
$('#mau').addEventListener('click', (e) => donMau(e.currentTarget));

// Đơn mới được xếp thử ở máy chủ, mất vài giây: tự tải lại tới khi có số mét. Đang gõ dở báo giá thì để yên.
let henMet = 0;
function doiMet(lan = 20) {
  clearTimeout(henMet);
  if (lan > 0 && DS.some((y) => y.met == null && (y.nhap ? nhom(y) !== 'xong' : !y.da_chon))) henMet = setTimeout(async () => { if (!$('#ds').contains(document.activeElement)) await xem().catch(() => {}); doiMet(lan - 1); }, 3000);
}

// Đơn mẫu không có khách thật, nên xưởng tự đóng vai khách để xem bước tiếp theo.
function vaiKhach(y) {
  const lam = (chon_ban) => async (e) => { try { await cho(e.currentTarget, 'Đang chọn…', () => goi('/api/xuong/khach-mau', { ma: y.ma, khoa_xuong: daBao()[y.ma], chon_ban })); loc = chon_ban ? 'duoc' : 'xong'; await xem(); } catch (x) { loi($('#loi'), x); } };
  return tao('div', { class: 'nhac' }, tao('p', {}, 'Đây là đơn mẫu nên không có khách thật. Bạn thử đóng vai khách:'),
    tao('div', { class: 'hang' }, tao('button', { type: 'button', class: 'nut', onclick: lam(true) }, 'Khách chọn bạn'), tao('button', { type: 'button', class: 'nut', onclick: lam(false) }, 'Khách chọn xưởng khác')));
}

// Đơn xưởng tự nhập: khách trả lời qua điện thoại hay tin nhắn, xưởng ghi lại. Khách cũng tự xem và đồng ý được nếu có link.
const khoaNhap = (y) => ({ ma: y.ma, khoa_nhap: daNhap()[y.ma] });
const linkKhach = (y) => `${location.origin}/bao-gia#yc=${y.ma}.${y.khoa}`;
const tinBaoGia = (y) => `Chào ${y.ten}, ${y.tt.bao.ten_xuong} báo giá đơn ${y.ten_rap}, ${vn(y.so_cai)} cái (${Object.entries(y.so_luong).map(([c, n]) => `${c} ${vn(n)}`).join(', ')}), vải ${y.ten_vai}:
${vn(y.tt.bao.gia_moi_cai)} đ/cái, cả đơn ${vn(y.tt.bao.gia_moi_cai * y.so_cai)} đ, gồm công may${y.tt.bao.gom.map((g) => `, ${GOM[g]}`).join('')}. Xong trong ${y.tt.bao.so_ngay} ngày.${y.tt.bao.loi_nhan ? `\n${y.tt.bao.loi_nhan}` : ''}
Xem và đồng ý tại: ${linkKhach(y)}`;

function nutChep(ten, chu) {
  return tao('button', { type: 'button', class: 'nut', onclick: async (e) => {
    const nut = e.currentTarget;
    try { await navigator.clipboard.writeText(chu()); nut.textContent = 'Đã chép'; setTimeout(() => { nut.textContent = ten; }, 2000); } catch { prompt('Bạn chép dòng này gửi khách:', chu()); }
  } }, ten);
}
function khachQuyet(y) {
  const lam = (dong_y) => async (e) => { try { await cho(e.currentTarget, 'Đang ghi…', () => goi('/api/xuong/khach-quyet', { ...khoaNhap(y), dong_y })); loc = dong_y ? 'duoc' : 'xong'; await xem(); } catch (x) { loi($('#loi'), x); } };
  return tao('div', { class: 'nhac' }, tao('p', {}, 'Gửi báo giá cho khách. Khách bấm đồng ý trong link, hoặc trả lời miệng thì bạn ghi ở đây:'),
    tao('div', { class: 'hang' }, nutChep('Chép tin báo giá', () => tinBaoGia(y)), tao('button', { type: 'button', class: 'nut', onclick: lam(true) }, 'Khách đồng ý'), nhom(y) === 'xong' ? null : tao('button', { type: 'button', class: 'nut', onclick: lam(false) }, 'Khách không đặt')));
}
async function xoaDon(y) {
  if (!confirm(`Xóa hẳn đơn ${y.ma} của ${y.ten}? Không lấy lại được.`)) return;
  try { await goi('/api/xuong/xoa-nhap', khoaNhap(y)); const k = daNhap(); delete k[y.ma]; nho.ghi('xuong-don-nhap', k); await xem(); } catch (x) { loi($('#loi'), x); }
}

function hien() {
  $('#loc').replaceChildren(...Object.entries(TEN_NHOM).map(([k, ten]) => tao('button', { type: 'button', class: 'nut-goi-y', 'aria-pressed': String(k === loc), onclick: () => { loc = k; hien(); } }, `${ten} (${DS.filter((y) => nhom(y) === k).length})`)));
  const ds = DS.filter((y) => nhom(y) === loc).sort((a, b) => (a.han ?? Infinity) - (b.han ?? Infinity) || b.luc - a.luc); // đơn gấp lên đầu
  $('#ds').replaceChildren(...(ds.length ? ds.map(the) : DS.length ? [tao('p', { class: 'trong' }, `Không có đơn nào ở mục “${TEN_NHOM[loc]}”.`)] : [tao('div', { class: 'the trong-don' }, tao('h2', {}, 'Chưa có đơn nào'), tao('p', {}, 'Bạn có thể thêm 3 đơn mẫu để tập báo giá: một đơn quần, một đơn áo khoác, một đơn túi. Chỉ trang xưởng thấy, xóa lúc nào cũng được.'), tao('button', { type: 'button', class: 'nut', onclick: (e) => donMau(e.currentTarget) }, 'Thêm đơn mẫu để thử'))]));
  const mau = DS.some((y) => y.mau);
  $('#mau').textContent = mau ? 'Xóa đơn mẫu' : 'Thêm đơn mẫu để thử';
  $('#mau').hidden = !DS.length;
}

// Giá gợi ý: tiền vải + công + phụ liệu, cộng phần lời rồi làm tròn lên 1.000 đ. Thiếu công may hay số mét thì chưa gợi ý.
function goiY(y) {
  const r = rieng(), cong = r.cong[y.loai];
  if (y.vai_moi_cai == null || cong == null) return null;
  const von = y.vai_moi_cai + cong + (r.phu_lieu || 0);
  return { cong, phu: r.phu_lieu || 0, von, gia: Math.ceil(von * (1 + (r.loi_pct || 0) / 100) / 1000 - 1e-9) * 1000, loi_pct: r.loi_pct || 0 };
}

function the(y) {
  return tao('article', { class: 'the yc-xuong', id: `don-${y.ma}` },
    ve(y.hinh.khung, y.hinh.d.map((d) => [d]), `Các miếng rập của ${y.ten_rap}`, 20),
    tao('div', {}, tao('h2', {}, `${y.ten_rap}, ${vn(y.so_cai)} cái`, y.mau ? tao('span', { class: 'nhan-mau' }, 'Đơn mẫu') : y.nhap ? tao('span', { class: 'nhan-mau nhap' }, 'Xưởng nhập') : null),
      tao('p', { class: 'nho' }, y.nhap ? `Mã ${y.ma}, nhập ${ngayThang(y.luc * 1000)}, khách ${y.kenh.toLowerCase()}` : `Mã ${y.ma}, gửi ${ngayThang(y.luc * 1000)}, ${y.so_tra_loi ? `${y.so_tra_loi} xưởng đã báo giá` : 'chưa xưởng nào báo giá'}`),
      y.nhap ? tao('p', { class: 'ghi-chu' }, tao('b', {}, 'Khách: '), noiKhach(y)) : null,
      y.han ? tao('p', { class: 'nhac' }, `Cần xong trước ${ngayThang(y.han)} (${vn(y.can_trong_ngay)} ngày từ lúc ${y.nhap ? 'nhập' : 'gửi'})`) : null,
      tao('p', {}, Object.entries(y.so_luong).map(([c, n]) => `cỡ ${c} ${vn(n)} cái`).join(', ')),
      tao('div', { class: 'mau-vai' }, VAI.some((v) => v.ma === y.vai) ? anhVai(VAI.find((v) => v.ma === y.vai)) : null, tao('p', {}, `${y.ten_vai}, khổ ${vn(y.kho_vai_mm / 10)} cm, ${vn(y.gia_vai)} đ/m${y.co_chieu ? ', xếp một chiều' : ''}`)),
      tao('p', {}, y.met == null ? 'Số mét vải: đang xếp thử, thường dưới một phút là có.' : `Xếp hết ${vn(y.met, 1)} m, nên mua ${vn(y.met_mua, 1)} m, tiền vải ${vn(y.tien_vai)} đ`),
      y.ghi_chu ? tao('p', { class: 'ghi-chu' }, tao('b', {}, 'Khách dặn: '), y.ghi_chu) : null,
      tao('div', { class: 'hang' }, tao('a', { class: 'nut', href: `/ke-hoach?don=${encodeURIComponent(y.ma)}${y.co_chieu ? '&mot-chieu' : ''}` }, 'Mở bằng công cụ xếp'), tao('a', { class: 'nut', href: `/api/xuong/de/${encodeURIComponent(y.ma)}`, download: `don_${y.ma}.json` }, 'Tải file đơn'),
        y.nhap && !(y.tt?.tien_do && y.tt.tien_do !== y.tt.cac_buoc[0]) ? tao('a', { class: 'nut', href: `/xuong/nhap-don?sua=${encodeURIComponent(y.ma)}` }, 'Sửa đơn') : null, y.nhap ? tao('button', { type: 'button', class: 'nut', onclick: () => xoaDon(y) }, 'Xóa đơn') : null)),
    tao('div', {}, ...ketQua(y)));
}

const noiKhach = (y) => [y.ten, y.lien_he].filter(Boolean).join(', ');
function ketQua(y) {
  const t = y.tt, bao = t && tao('p', {}, `Bạn báo ${vn(t.bao.gia_moi_cai)}\u00a0đ/cái, cả đơn ${vn(t.bao.gia_moi_cai * y.so_cai)}\u00a0đ, xong trong ${t.bao.so_ngay} ngày.`);
  if (nhom(y) === 'duoc') return [tao('div', { class: 'duoc-chon' }, tao('b', {}, y.nhap ? 'Khách đã đồng ý' : 'Khách đã chọn xưởng của bạn'), tao('p', {}, noiKhach(t))), bao,
    tao('label', {}, 'Đơn đang tới bước ', tao('select', { onchange: async (e) => { try { y.tt = await goi('/api/xuong/tien-do', { ma: y.ma, khoa_xuong: daBao()[y.ma], tien_do: e.target.value }); loi($('#loi')); } catch (x) { loi($('#loi'), x); } } }, ...t.cac_buoc.map((b) => tao('option', { selected: b === t.tien_do }, b)))), ...(y.nhap ? [nutChep('Chép link theo dõi', () => linkKhach(y)), tao('p', { class: 'nho' }, 'Gửi link này thì khách tự xem đơn đang tới bước nào.')] : [tao('p', { class: 'nho' }, 'Khách thấy bước này ở trang của họ.')])];
  if (nhom(y) === 'xong' && y.nhap) return [tao('p', {}, 'Khách không đặt.'), bao, tao('details', {}, tao('summary', {}, 'Báo giá lại'), bieuMau(y)), khachQuyet(y)];
  if (nhom(y) === 'xong') return [tao('p', {}, 'Khách đã chọn xưởng khác.'), bao];
  if (t) return [bao, y.mau ? vaiKhach(y) : y.nhap ? khachQuyet(y) : tao('p', { class: 'nho' }, 'Đang chờ khách chọn.'), tao('details', {}, tao('summary', {}, 'Sửa báo giá'), bieuMau(y))];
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
      const k = await cho($('button', e.target), 'Đang gửi…', () => goi('/api/xuong/tra-loi', { ma: y.ma, khoa_xuong: khoa, khoa_nhap: daNhap()[y.ma], ten_xuong: d.get('ten_xuong'), gia_moi_cai: docSo(d.get('gia')), so_ngay: docSo(d.get('ngay')), gom: d.getAll('gom'), loi_nhan: d.get('loi_nhan') }));
      nho.ghi('xuong-da-bao', { ...daBao(), [y.ma]: k.khoa_xuong }); nho.ghi('ten-xuong', d.get('ten_xuong'));
      if (y.nhap) loc = 'cho'; // đơn tự nhập thì đi theo đơn để gửi giá cho khách ngay
      await xem();
    } catch (x) { loi(o, x); }
  } },
  g ? tao('p', { class: 'nho' }, `Gợi ý ${vn(g.gia)} đ: vải ${vn(y.vai_moi_cai)} + công ${vn(g.cong)} + phụ liệu ${vn(g.phu)} = vốn ${vn(g.von)} đ, lời ${vn(g.loi_pct, 1)}%.`)
    : tao('p', { class: 'nho' }, y.vai_moi_cai == null ? 'Chờ xếp thử xong sẽ có giá gợi ý.' : `Điền “${LOAI[y.loai]}” ở phần Vải và giá để có giá gợi ý. Riêng tiền vải đã ${vn(y.vai_moi_cai)} đ mỗi cái.`),
  tao('label', {}, 'Giá trọn gói mỗi cái (đ) ', oGia), lai,
  tao('fieldset', {}, tao('legend', {}, 'Giá này gồm công may và'), ...Object.entries(GOM).map(([k, ten]) => tao('label', { class: 'tich' }, tao('input', { type: 'checkbox', name: 'gom', value: k, checked: gom.includes(k) }), ten))),
  tao('label', {}, 'Xong trong mấy ngày ', tao('input', { name: 'ngay', inputmode: 'numeric', autocomplete: 'off', required: true, value: cu ? cu.so_ngay : '' })),
  tao('label', {}, 'Tên xưởng ', tao('input', { name: 'ten_xuong', maxlength: 60, required: true, value: cu?.ten_xuong || nho.doc('ten-xuong', '') })),
  tao('label', {}, 'Lời nhắn ', tao('input', { name: 'loi_nhan', maxlength: 300, value: cu?.loi_nhan || '' })),
  tao('button', { class: 'nut chinh' }, y.nhap ? 'Lưu báo giá' : cu ? 'Gửi giá mới' : 'Gửi báo giá'), o);
}
$('#lam-moi').addEventListener('click', (e) => cho(e.currentTarget, 'Đang tải…', () => xem().catch((x) => loi($('#loi'), x))));
mo();
