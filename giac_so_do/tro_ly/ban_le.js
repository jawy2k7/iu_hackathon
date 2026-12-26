// Trang báo giá cho người bán hàng nhỏ. Mọi con số đều do máy chủ tính; trang chỉ nhập và hiện.
'use strict';
const HE_SO = { gia_vai: 1, tien_cong: 1, phu_lieu: 1, gia_ban: 1, loi_pct: 1, du_pct: 1, so_lop: 1, so_ngay: 1, kho_vai_mm: 10, dai_ban_mm: 1000 }; // ô trên trang -> đơn vị của máy chủ
const O_XEP = ['kho_vai_mm', 'so_lop', 'dai_ban_mm']; // đổi các ô này thì phải xếp lại
let D = { rap: [], vai: [], ai: false };
let S = { rap: null, so_luong: {}, vai: null, co_chieu: false, loi_pct: 30, du_pct: 3 };
let kq = null, tien = null, dangTinh = false, luot = [], lanTien = 0, donSau = []; // donSau: câu cho các mẫu để làm báo giá sau

const rap = () => D.rap.find((r) => r.ma === S.rap);
const vai = () => D.vai.find((v) => v.ma === S.vai);
const cacCo = () => (rap() ? rap().co : ['S', 'M', 'L', 'XL']);
const tongCai = () => cacCo().reduce((t, c) => t + (S.so_luong[c] || 0), 0);
const docSo = (chu) => { const s = chu.trim().replace(/\./g, '').replace(',', '.'); return s === '' ? null : /^\d+(\.\d+)?$/.test(s) ? Number(s) : NaN; };
const don = () => ({ ...S, so_luong: Object.fromEntries(cacCo().map((c) => [c, S.so_luong[c] || 0])), ten_rap: rap()?.ten, ten_vai: vai()?.ten || 'Vải của khách' });
const khoaXep = (d = don()) => JSON.stringify([d.rap, d.so_luong, d.co_chieu, ...O_XEP.map((k) => d[k] ?? null)]);

function doi(moi) { // nơi duy nhất đổi dữ liệu biểu mẫu
  Object.assign(S, moi);
  loi($('#kq-loi'));
  try { sessionStorage.setItem('bao-gia', JSON.stringify(S)); } catch { /* bỏ qua */ }
  hien();
  if (kq && kq.khoa === khoaXep()) tinhTien();
}

// ---------- Hiện biểu mẫu ----------
function hienRap() {
  const g = $('#rap');
  g.replaceChildren(...D.rap.map((r) => tao('button', { type: 'button', class: 'o-rap', role: 'radio', 'aria-checked': String(r.ma === S.rap), onclick: () => doi({ rap: r.ma }) },
    ve(r.hinh.khung, r.hinh.d.map((d) => [d]), `Các miếng rập của ${r.ten}`, 20), tao('b', {}, r.ten), tao('span', { class: 'nho' }, `${r.so_chi_tiet} miếng, cỡ ${r.co.join(' ')}`))),
  tao('label', { class: 'o-rap tai' }, tao('input', { type: 'file', id: 'tep', accept: '.json,.dxf', onchange: taiRap }), tao('b', {}, 'Tải rập của bạn'), tao('span', { class: 'nho' }, 'File .dxf xuất từ phần mềm rập, hoặc .json')));
}

function hienCo() {
  const g = $('#co'), co = cacCo();
  if (g.dataset.co !== co.join()) {
    g.dataset.co = co.join();
    g.replaceChildren(...co.map((c) => tao('label', {}, `Cỡ ${c} `, tao('input', { id: `co-${c}`, inputmode: 'numeric', autocomplete: 'off', placeholder: '0',
      oninput: (e) => { const n = docSo(e.target.value); e.target.setCustomValidity(Number.isInteger(n ?? 0) ? '' : 'Nhập số nguyên'); doi({ so_luong: { ...S.so_luong, [c]: Number.isInteger(n) ? n : 0 } }); } }))));
  }
  for (const c of co) { const o = $(`#co-${CSS.escape(c)}`); if (o !== document.activeElement) o.value = S.so_luong[c] ? vn(S.so_luong[c]) : ''; }
  $('#co-tong').textContent = tongCai() ? `Tổng ${vn(tongCai())} cái` : '';
}

const chonVai = (v) => doi({ vai: v.ma, gia_vai: v.gia_vai, kho_vai_mm: v.kho_vai_mm, co_chieu: v.co_chieu });
function hienVai() {
  const loai = rap()?.loai, hop = (v) => v.hop_voi.includes(loai);
  const ds = [...D.vai].sort((a, b) => hop(b) - hop(a));
  $('#vai').replaceChildren(...ds.map((v) => tao('button', { type: 'button', class: 'o-vai', role: 'radio', 'aria-checked': String(v.ma === S.vai),
    onclick: () => chonVai(v) },
  tao('b', {}, v.ten), hop(v) ? tao('span', { class: 'hop' }, 'Hợp mẫu này') : null, tao('span', { class: 'nho' }, v.mo_ta), tao('span', {}, `khoảng ${vn(v.gia_vai)} đ/m`), tao('span', { class: 'nho' }, `khổ ${vn(v.kho_vai_mm / 10)} cm`))));
}

function hien() {
  hienGoiY();
  hienRap(); hienCo(); hienVai();
  for (const [k, h] of Object.entries(HE_SO)) { const o = $('#' + k); if (o !== document.activeElement) o.value = S[k] == null ? '' : vn(S[k] / h, 2); }
  $('#co_chieu').checked = S.co_chieu;
  hienKq();
}

// ---------- Báo giá ----------
function dong(nhan, gia, ghi) { return tao('div', { class: 'dong' }, tao('dt', {}, nhan, ghi ? tao('span', { class: 'nho' }, ghi) : null), tao('dd', {}, gia)); }

function hienKq() {
  hienGoiY();
  const g = $('#kq-than'), cu = kq && kq.khoa !== khoaXep(), nut = $('#tinh'), thieu = [!S.rap && 'chọn mẫu', !tongCai() && 'nhập số lượng', !S.gia_vai && 'chọn vải hoặc nhập giá vải'].filter(Boolean);
  $('#day-gia').textContent = tien && !cu ? `Bán ${vn(tien.gia_ban)} đ/cái` : thieu.length ? `Còn thiếu: ${thieu[0]}` : 'Sẵn sàng tính';
  if (!dangTinh) { nut.textContent = kq ? 'Tính lại' : 'Tính báo giá'; $('#day-nut').textContent = tien && !cu ? 'Xem báo giá' : nut.textContent; }
  nut.hidden = Boolean(kq && !cu && tien);
  $('#gui').hidden = !kq || cu || !tien;
  if (!kq || !tien) {
    g.replaceChildren(tao('p', { class: 'trong' }, thieu.length ? `Bạn còn cần ${thieu.join(', ')}.` : 'Đủ thông tin rồi, bấm nút bên dưới. Thường mất 5 đến 15 giây.'));
    return;
  }
  const v = vai(), mau = v && v.gia_vai === S.gia_vai, s = kq.so_do;
  g.replaceChildren(...[
    cu ? tao('p', { class: 'nhac' }, 'Bạn đã đổi mẫu, số lượng hoặc vải. Bấm Tính lại để có số mới.') : null,
    tao('div', { class: 'gia-ban' + (cu ? ' cu' : '') }, tao('span', {}, S.gia_ban ? 'Giá bạn định bán' : 'Nên bán'), tao('b', {}, `${vn(tien.gia_ban)} đ`), tao('span', {}, tien.loi_pct < 0 ? 'mỗi cái' : `mỗi cái, lời ${vn(S.gia_ban ? tien.loi_pct : S.loi_pct || 0, 1)}%`)),
    tien.loi_pct < 0 ? tao('p', { class: 'loi' }, `Bán giá này lỗ ${vn(tien.gia_von - tien.gia_ban)} đ mỗi cái.`) : null,
    tao('dl', { class: cu ? 'cu' : '' },
      dong('Vốn mỗi cái', `${vn(tien.gia_von)} đ`, S.tien_cong || S.phu_lieu ? `gồm ${vn(tien.vai_moi_cai)} đ tiền vải` : 'mới có tiền vải, chưa có công may'),
      dong('Vải cần mua', `${vn(tien.met_mua, 1)} m`, S.du_pct ? `xếp hết ${vn(kq.met, 1)} m, mua dư ${vn(S.du_pct, 1)}%` : null),
      dong('Tiền vải', `${vn(tien.tien_vai)} đ`, `${vn(S.gia_vai)} đ/m, ${mau ? 'giá mẫu' : 'giá bạn nhập'}`),
      dong('Vốn cả đợt', `${vn(tien.von_ca_don)} đ`, `${vn(kq.so_cai)} cái`),
      dong(tien.loi_ca_don < 0 ? 'Lỗ nếu bán hết' : 'Lời nếu bán hết', `${vn(Math.abs(tien.loi_ca_don))} đ`)),
    tao('figure', {}, veSoDo(s[0]), tao('figcaption', { class: 'nho' }, `Cách xếp rập trên vải: dài ${vn(s[0].dai_mm / 1000, 1)} m, ${tenBo(s[0])}. Rập che ${vn(kq.hieu_suat_pct, 0)}% mặt vải.`)),
    s.length > 1 ? tao('details', {}, tao('summary', {}, `Xem ${s.length - 1} cách xếp còn lại`), ...s.slice(1).map((x) => tao('figure', {}, veSoDo(x), tao('figcaption', { class: 'nho' }, `Dài ${vn(x.dai_mm / 1000, 1)} m, ${tenBo(x)}`)))) : null,
    cu ? null : tao('details', { id: 'so-vai' }, tao('summary', {}, 'So với loại vải khác'), tao('div', {}))].filter(Boolean));
  const sv = $('#so-vai', g);
  if (sv) sv.addEventListener('toggle', () => { if (sv.open) soVai($('div', sv)); }, { once: true });
}
const tenBo = (s) => `trải ${s.lop} lớp${s.ban > 1 ? ` chia ${s.ban} lần cắt` : ''}, mỗi lớp ra ${Object.entries(s.bo).map(([c, n]) => `${n} cái ${c}`).join(', ')}`;
const veSoDo = (s) => ve([s.dai_mm, s.kho_mm], s.hinh.map(([c, d]) => [d, MAU_CO[Math.max(0, cacCo().indexOf(c)) % MAU_CO.length]]), 'Cách xếp rập trên vải');

async function tinhTien() {
  const lan = ++lanTien;
  try { const t = await goi('/api/ban-le/tinh-tien', { ...S, met: kq.met, so_cai: kq.so_cai }); if (lan === lanTien) { tien = t; loi($('#kq-loi')); hienKq(); } }
  catch (e) { if (lan === lanTien) { tien = null; loi($('#kq-loi'), e); hienKq(); } }
}

async function tinh() {
  if (dangTinh) return;
  loi($('#kq-loi'));
  const d = don(), hong = document.querySelector('.bl-trai input:invalid');
  if (hong) { hong.reportValidity(); return; }
  if (!S.rap || !tongCai() || !S.gia_vai) { loi($('#kq-loi'), !S.rap ? 'Bạn chọn một mẫu ở bước 1' : !tongCai() ? 'Bạn nhập số lượng ở bước 2' : 'Bạn chọn vải hoặc nhập giá vải ở bước 3'); return; }
  dangTinh = true;
  const khoa = khoaXep(d);
  try {
    await cho($('#day-nut'), 'Đang tính…', () => cho($('#tinh'), 'Đang xếp rập lên vải…', async () => { kq = { ...await goi('/api/ban-le/tinh-vai', d), khoa }; }));
    await tinhTien();
  } catch (e) { loi($('#kq-loi'), e); } finally { dangTinh = false; hienKq(); }
  if (kq && innerWidth < 960) $('#kq').scrollIntoView({ behavior: 'smooth' });
}

// So vài loại vải hợp với mẫu: vải nào cùng khổ và cùng chiều thì máy chủ trả lại kết quả đã tính, không phải xếp lại.
async function soVai(g) {
  const loai = rap()?.loai, khoa = khoaXep(), d = don();
  const ds = D.vai.filter((v) => v.hop_voi.includes(loai) || loai === 'rieng').filter((v) => v.ma !== S.vai).slice(0, 5);
  const than = tao('tbody', {});
  const hang = (ten, met, von, chon) => tao('tr', chon ? { class: 'dang' } : {}, tao('th', { scope: 'row' }, ten), tao('td', {}, met), tao('td', {}, von));
  than.append(hang(`${vai()?.ten || 'Vải của bạn'} (đang chọn)`, `${vn(tien.met_mua, 1)} m`, `${vn(tien.gia_von)} đ`, true));
  g.replaceChildren(tao('table', {}, tao('thead', {}, tao('tr', {}, tao('th', { scope: 'col' }, 'Vải'), tao('th', { scope: 'col' }, 'Cần mua'), tao('th', { scope: 'col' }, 'Vốn mỗi cái'))), than), tao('p', { class: 'nho' }, 'Các loại vải khác tính theo giá mẫu.'));
  for (const v of ds) {
    const h = hang(v.ten, 'đang tính…', ''); than.append(h);
    try {
      const x = { ...d, vai: v.ma, gia_vai: v.gia_vai, kho_vai_mm: v.kho_vai_mm, co_chieu: v.co_chieu };
      const k = await goi('/api/ban-le/tinh-vai', x), t = await goi('/api/ban-le/tinh-tien', { ...x, met: k.met, so_cai: k.so_cai });
      h.replaceWith(hang(v.ten, `${vn(t.met_mua, 1)} m`, `${vn(t.gia_von)} đ`));
    } catch { h.replaceWith(hang(v.ten, 'chưa tính được', '')); }
    if (khoa !== khoaXep()) return;
  }
}

// ---------- Tải rập ----------
async function taiRap(e) {
  const f = e.target.files[0], o = $('#rap-loi');
  if (!f) return;
  loi(o);
  try {
    if (f.size > 15e6) throw new Error('File lớn hơn 15 MB, bạn xuất lại chỉ một mẫu giúp');
    let than;
    if (/\.json$/i.test(f.name)) { try { than = { de: JSON.parse(await f.text()) }; } catch { throw new Error('File .json bị hỏng, không đọc được'); } }
    else if (/\.dxf$/i.test(f.name)) than = { dxf_base64: await new Promise((ok, hong) => { const r = new FileReader(); r.onload = () => ok(r.result.split(',')[1] || ''); r.onerror = () => hong(new Error('Không đọc được file')); r.readAsDataURL(f); }) };
    else throw new Error('Chỉ nhận file .dxf hoặc .json');
    const r = await goi('/api/ban-le/nhan-rap', { ...than, ten_file: f.name });
    D.rap = [...D.rap.filter((x) => x.ma !== r.ma), r];
    try { sessionStorage.setItem('rap-rieng', JSON.stringify(D.rap.filter((x) => x.loai === 'rieng'))); } catch { /* bỏ qua */ }
    doi({ rap: r.ma });
    if (r.luu_y.length) loi(o, `Rập này có chỗ cần xem lại: ${r.luu_y.join('; ')}`);
  } catch (x) { loi(o, x); e.target.value = ''; }
}

// ---------- Trợ lý điền hộ ----------
function apDung(ds) {
  const moi = { so_luong: { ...S.so_luong } };
  for (const { khoa, gia_tri } of ds) { if (khoa.startsWith('so_luong.')) moi.so_luong[khoa.slice(9)] = gia_tri; else moi[khoa] = gia_tri; }
  doi(moi);
}

function hienGoiY() { // câu mẫu theo bước người dùng đang làm; bấm là hỏi luôn
  const ds = kq && tien && kq.khoa === khoaXep()
    ? ['Mỗi cái mình muốn lời 20 ngàn', 'Làm gấp đôi thì vốn mỗi cái còn bao nhiêu?', 'Có vải nào rẻ hơn không?', 'Số mét vải này tính sao ra vậy?']
    : !S.rap ? ['Mình có rập riêng thì bỏ vào đâu?', 'May 60 quần ngắn, chia đều các cỡ', 'Mình muốn may áo khoác']
      : ['Tổng 100 cái, chia đều các cỡ', 'Vải nào mỏng mát mặc mùa hè?', 'Công may 25 ngàn, phụ liệu 5 ngàn'];
  $('#ai-goi-y').replaceChildren(...(D.ai ? [...donSau, ...ds] : []).map((c) => tao('button', { type: 'button', class: donSau.includes(c) ? 'nut-goi-y sau' : 'nut-goi-y', onclick: () => { if ($('#ai-gui').disabled) return; donSau = donSau.filter((x) => x !== c); hienGoiY(); $('#ai-cau').value = c; $('#ai-form').requestSubmit(); } }, c)));
}

async function hoiAi(e) {
  e.preventDefault();
  const o = $('#ai-cau'), cau = o.value.trim(), ra = $('#ai-ra');
  if (!cau) { o.focus(); return; }
  ra.replaceChildren(tao('p', { class: 'nho' }, 'Đang đọc câu của bạn, thường mất dưới 10 giây.'));
  try {
    const tt = kq && tien && kq.khoa === khoaXep() ? { 'vải cần mua (m)': tien.met_mua, 'tiền vải (đ)': tien.tien_vai, 'vốn mỗi cái (đ)': tien.gia_von, [S.gia_ban ? 'giá người bán định (đ)' : 'giá bán gợi ý (đ)']: tien.gia_ban, 'lời (%)': tien.loi_pct, 'lời cả đợt (đ)': tien.loi_ca_don, 'số cái': kq.so_cai, 'rập che mặt vải (%)': Math.round(kq.hieu_suat_pct) } : null;
    let truoc = JSON.stringify(S);
    const k = await cho($('#ai-gui'), 'Đang đọc…', () => goi('/api/ban-le/dien-ho', { cau, dang_co: don(), luot, ket_qua: tt, cua_so: cuaSo }));
    const tomTat = k.thay_doi.map((t) => `${t.nhan}: ${t.moi}`).join(', ');
    luot = [...luot, [cau, k.hoi || k.tra_loi || (k.lua_chon.length ? `Đưa các lựa chọn: ${k.lua_chon.map((l) => l.ten).join(', ')}` : `Đề nghị: ${tomTat || 'tính báo giá'}`)]].slice(-3);
    o.value = '';
    const the = tao('div', { class: 'de-nghi' }, tao('p', { class: 'nho' }, `Bạn nói: “${cau}”`));
    const xong = (chu) => the.replaceChildren(tao('p', {}, chu));
    if (k.thay_doi.length) {
      the.append(tao('p', {}, tao('b', {}, 'Mình đề nghị điền như sau:')),
        tao('ul', { class: 'doi' }, ...k.thay_doi.map((t) => tao('li', {}, tao('span', {}, t.nhan), tao('span', { class: 'cu-moi' }, tao('s', {}, t.cu), tao('span', { class: 'an' }, ' đổi thành '), tao('b', {}, t.moi))))));
      const sau = Object.fromEntries(k.thay_doi.map((t) => [t.khoa, t.gia_tri])), mau = D.rap.find((x) => x.ma === (sau.rap || S.rap));
      const sl = (mau ? mau.co : Object.keys(S.so_luong)).map((c) => [c, +(sau[`so_luong.${c}`] ?? S.so_luong[c] ?? 0)]).filter(([, n]) => n > 0);
      if (sl.length) the.append(tao('p', { class: 'tong-don' }, 'Cả đơn sẽ là ', tao('b', {}, `${vn(sl.reduce((a, [, n]) => a + n, 0))} cái`), `: ${sl.map(([c, n]) => `${c} ${vn(n)}`).join(', ')}. Dư cỡ nào thì bạn sửa ở bước 2.`));
      the.append(tao('div', { class: 'hang' },
        tao('button', { type: 'button', class: 'nut chinh', onclick: () => { if (truoc !== JSON.stringify(S)) { xong('Bạn đã sửa biểu mẫu sau khi hỏi, nên đề nghị này không còn đúng. Bạn hỏi lại giúp.'); return; } apDung(k.thay_doi); xong(`Đã điền: ${tomTat}.`); if (k.xem_gia) tinh(); } }, k.xem_gia ? 'Đồng ý và tính giá' : 'Đồng ý'),
        tao('button', { type: 'button', class: 'nut', onclick: () => xong('Đã bỏ qua, các ô giữ nguyên.') }, 'Bỏ qua')));
    } else if (k.xem_gia && !k.lua_chon.length) { the.append(tao('p', {}, 'Mình tính báo giá với các ô đang điền nhé?'), tao('div', { class: 'hang' }, tao('button', { type: 'button', class: 'nut chinh', onclick: () => { xong('Đang tính, xem ở phần Báo giá.'); tinh(); } }, 'Tính giá'))); }
    if (k.hoi) the.append(tao('p', {}, tao('b', {}, k.hoi)));
    if (k.lua_chon.length) {
      const khung = tao('div', {}, tao('p', {}, tao('b', {}, 'Bạn bấm chọn một loại:')), tao('div', { class: 'lua' }, ...k.lua_chon.map((l) => tao('button', { type: 'button', class: 'o-vai', onclick: () => {
        const v = D.vai.find((x) => x.ma === l.gia_tri), chuaSua = truoc === JSON.stringify(S);
        if (l.khoa === 'rap') doi({ rap: l.gia_tri }); else if (v) chonVai(v);
        if (k.thay_doi.length) {  // các ô khác vẫn chờ người dùng bấm Đồng ý
          if (chuaSua) truoc = JSON.stringify(S);
          khung.replaceChildren(tao('p', {}, `Đã chọn ${l.ten}. Bạn bấm Đồng ý ở trên để điền các ô còn lại.`));
        } else { xong(`Đã chọn ${l.ten}.`); if (k.xem_gia) tinh(); }
      } }, tao('b', {}, l.ten), tao('span', { class: 'nho' }, l.mo_ta)))));
      the.append(khung);
    }
    if (k.don_sau.length) {
      donSau = [...new Set([...donSau, ...k.don_sau])].slice(-3);
      hienGoiY();
      the.append(tao('p', { class: 'don-sau' }, tao('b', {}, 'Mỗi báo giá tính cho một mẫu,'), ' nên mình điền mẫu đầu trước. Xong mẫu này thì bấm nút “', k.don_sau.join('”, “'), '” ở trên để làm tiếp.'));
    }
    if (k.tra_loi) the.append(...doanVan(k.tra_loi));
    ra.replaceChildren(the);
    if (k.hoi) o.focus();
  } catch (x) { ra.replaceChildren(tao('p', { class: 'loi' }, x.message)); }
}

// ---------- Hỏi giá xưởng ----------
async function guiXuong(e) {
  e.preventDefault();
  const f = e.target, o = $('.loi', f);
  loi(o);
  try {
    const d = Object.fromEntries(new FormData(f));
    const k = await cho($('button', f), 'Đang gửi…', () => goi('/api/ban-le/gui', { ...d, dong_y: d.dong_y === 'on', don: don() }));
    nho.ghi('yeu-cau', [...nho.doc('yeu-cau', []), k]);
    f.reset();
    await xemNhan();
    $('#nhan').scrollIntoView({ behavior: 'smooth' });
  } catch (x) { loi(o, x); }
}

async function xemNhan() {
  const ds = nho.doc('yeu-cau', []), g = $('#nhan-than'), con = [];
  for (const y of ds) {
    try { con.push([y, await goi('/api/ban-le/cua-toi', y)]); } catch (e) { if (!/Không tìm thấy/.test(e.message)) con.push([y, null]); }
  }
  nho.ghi('yeu-cau', con.map(([y]) => y));
  $('#nhan').hidden = !con.length;
  g.replaceChildren(...con.reverse().map(([y, k]) => {
    if (!k) return tao('p', { class: 'loi' }, `Chưa tải được yêu cầu ${y.ma}.`);
    const lam = (duong, them) => async (e) => { try { await cho(e.currentTarget, 'Đang gửi…', () => goi(duong, { ...y, ...them })); await xemNhan(); } catch (x) { g.append(tao('p', { class: 'loi', role: 'alert' }, x.message)); } };
    return tao('article', { class: 'yc' }, tao('h3', {}, `${k.ten_rap}, ${vn(k.so_cai)} cái`), tao('p', { class: 'nho' }, `Mã ${k.ma}`),
      k.tra_loi.length ? tao('ul', { class: 'gia-xuong' }, ...k.tra_loi.map((t) => tao('li', {}, tao('div', {}, tao('b', {}, t.ten_xuong), t.loi_nhan ? tao('p', { class: 'nho' }, t.loi_nhan) : null), tao('div', {}, tao('b', {}, `${vn(t.gia_moi_cai)} đ/cái`), tao('p', { class: 'nho' }, `${t.so_ngay} ngày`)),
        t.duoc_chon ? tao('span', { class: 'hop' }, 'Đã chọn') : k.da_chon ? null : tao('button', { type: 'button', class: 'nut', onclick: lam('/api/ban-le/chon', { stt: t.stt }) }, 'Chọn xưởng này')))) : tao('p', {}, 'Chưa có xưởng nào báo giá.'),
      k.da_chon ? tao('p', { class: 'nho' }, 'Xưởng bạn chọn giờ đã xem được tên và liên hệ của bạn.') : null,
      tao('div', { class: 'hang' }, tao('button', { type: 'button', class: 'nut', onclick: (e) => cho(e.currentTarget, 'Đang tải…', xemNhan) }, 'Xem báo giá mới'),
        tao('button', { type: 'button', class: 'nut', onclick: (e) => { if (confirm('Xóa hẳn yêu cầu này cùng tên và liên hệ của bạn?')) lam('/api/ban-le/xoa')(e); } }, 'Xóa yêu cầu')));
  }));
}

// ---------- Mở trang ----------
let cuaSo = '';
async function mo() {
  try { cuaSo = sessionStorage.getItem('cua-so') || Array.from(crypto.getRandomValues(new Uint8Array(12)), (b) => b.toString(16).padStart(2, '0')).join(''); sessionStorage.setItem('cua-so', cuaSo); } catch { cuaSo = cuaSo || String(Math.random()).repeat(2).slice(0, 24); }
  for (const [k, h] of Object.entries(HE_SO)) {
    const o = $('#' + k);
    o.addEventListener('input', () => { const n = docSo(o.value); o.setCustomValidity(Number.isNaN(n) ? 'Chỉ nhập số' : ''); if (!Number.isNaN(n)) doi({ ...(k === 'loi_pct' && { gia_ban: null }), [k]: n === null ? null : n * h }); });
    o.addEventListener('blur', () => { if (o.validity.valid) o.value = S[k] == null ? '' : vn(S[k] / h, 2); });
  }
  $('#co_chieu').addEventListener('change', (e) => doi({ co_chieu: e.target.checked }));
  $('#chia-deu').addEventListener('click', () => {
    const n = docSo($('#tong').value), co = cacCo();
    if (!Number.isInteger(n) || n < 1) { $('#tong').focus(); return; }
    doi({ so_luong: Object.fromEntries(co.map((c, i) => [c, Math.floor(n / co.length) + (i < n % co.length ? 1 : 0)])) });
  });
  $('#tinh').addEventListener('click', tinh);
  $('#day-nut').addEventListener('click', () => (tien && kq.khoa === khoaXep() ? $('#kq').scrollIntoView({ behavior: 'smooth' }) : tinh()));
  $('#ai-form').addEventListener('submit', hoiAi);
  $('#ai-cau').addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('#ai-form').requestSubmit(); } });
  $('#gui-form').addEventListener('submit', guiXuong);
  try { D = await goi('/api/ban-le/danh-muc'); } catch (e) { loi($('#rap-loi'), e); }
  try { D.rap.push(...JSON.parse(sessionStorage.getItem('rap-rieng') || '[]')); } catch { /* bỏ qua */ }
  try { const cu = JSON.parse(sessionStorage.getItem('bao-gia')); if (cu) { S = { ...S, ...cu }; if (!rap()) S.rap = null; } } catch { /* bỏ qua */ }
  if (!D.ai) { $('#ai').classList.add('tat'); $('#ai-ghi').textContent = 'Trợ lý AI đang tắt. Bạn tự điền các bước bên dưới, báo giá vẫn chạy bình thường.'; for (const o of ['#ai-cau', '#ai-gui']) $(o).disabled = true; }
  hien();
  xemNhan();
}
mo();
