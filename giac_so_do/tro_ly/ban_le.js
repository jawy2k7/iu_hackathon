// Trang đặt may cho khách. Khách chỉ chọn mẫu, số cái, loại vải; giá vải do xưởng đặt, trang chỉ hiện.
// Xưởng mở cùng trang này ở /xuong/nhap-don để nhập đơn giùm khách gọi điện, nhắn tin hay tới tận nơi.
'use strict';
const NHAP = location.pathname === '/xuong/nhap-don', suaMa = NHAP ? new URLSearchParams(location.search).get('sua') : null;
const O_LUU = suaMa ? `sua-don-${suaMa}` : NHAP ? 'nhap-don' : 'bao-gia'; // đơn đang điền dở của khách, của xưởng và đơn đang sửa để riêng
let D = { rap: [], vai: [], ai: false, du_pct: 0 };
let S = { rap: null, so_luong: {}, vai: null, co_chieu: false, so_ngay: null, ghi_chu: '' };
let kq = null, dangTinh = false, luot = [], donSau = []; // kq: kết quả xếp thật gần nhất. donSau: câu cho các mẫu để làm yêu cầu sau

const rap = () => D.rap.find((r) => r.ma === S.rap);
const vai = () => D.vai.find((v) => v.ma === S.vai);
const cacCo = () => (rap() ? rap().co : ['S', 'M', 'L', 'XL']);
const tongCai = () => cacCo().reduce((t, c) => t + (S.so_luong[c] || 0), 0);
const docSo = (chu) => { const s = chu.trim().replace(/\./g, '').replace(',', '.'); return s === '' ? null : /^\d+(\.\d+)?$/.test(s) ? Number(s) : NaN; };
const don = () => ({ ...S, so_luong: Object.fromEntries(cacCo().map((c) => [c, S.so_luong[c] || 0])), ten_rap: rap()?.ten });
const khoaXep = (d = don()) => JSON.stringify([d.rap, d.so_luong, d.vai, d.co_chieu]);
const thieu = () => [!S.rap && 'chọn mẫu', !tongCai() && 'nhập số lượng', !S.vai && 'chọn vải'].filter(Boolean);

// Tạm tính ngay trên trang: diện tích rập chia cho phần mặt vải mà mẫu này thường dùng được. Không gọi máy chủ.
function tamTinh(v = vai()) {
  if (!rap() || !v || !tongCai()) return null;
  const dt = cacCo().reduce((t, c) => t + (S.so_luong[c] || 0) * rap().mot_cai_mm2[c], 0), met = dt / (rap().che_pct / 100) / v.kho_vai_mm / 1000;
  const mua = Math.ceil(met * (100 + D.du_pct) / 10 - 1e-6) / 10;
  return { met, met_mua: mua, tien_vai: mua * v.gia_vai, vai_moi_cai: mua * v.gia_vai / tongCai() };
}
const daXep = () => (kq && kq.khoa === khoaXep() ? kq : null);
const tron = (x) => Math.round(x / 500) * 500; // số tạm tính chỉ nên đọc tới năm trăm đồng

function doi(moi) { // nơi duy nhất đổi dữ liệu biểu mẫu
  Object.assign(S, moi);
  loi($('#kq-loi')); loi($('#gui-form .loi'));
  try { sessionStorage.setItem(O_LUU, JSON.stringify(S)); } catch { /* bỏ qua */ }
  hien();
}

// ---------- Hiện biểu mẫu ----------
function hienRap() {
  const g = $('#rap');
  g.replaceChildren(...D.rap.map((r) => tao('button', { type: 'button', class: 'o-rap', role: 'radio', 'aria-checked': String(r.ma === S.rap), onclick: () => doi({ rap: r.ma }) },
    ve(r.hinh.khung, r.hinh.d.map((d) => [d]), `Các miếng rập của ${r.ten}`, 20), tao('b', {}, r.ten), tao('span', { class: 'nho' }, `${r.so_chi_tiet} miếng, cỡ ${r.co.join(' ')}`))),
  tao('label', { class: 'o-rap tai' }, tao('input', { type: 'file', id: 'tep', accept: '.json,.dxf', onchange: taiRap }), tao('b', {}, NHAP ? 'Tải rập của khách' : 'Tải rập của bạn'), tao('span', { class: 'nho' }, 'File .dxf xuất từ phần mềm rập, hoặc .json')));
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

const chonVai = (v) => doi({ vai: v.ma, co_chieu: v.co_chieu });
function hienVai() {
  const loai = rap()?.loai, hop = (v) => v.hop_voi.includes(loai);
  const ds = [...D.vai].sort((a, b) => hop(b) - hop(a));
  $('#vai').replaceChildren(...ds.map((v) => tao('button', { type: 'button', class: 'o-vai', role: 'radio', 'aria-checked': String(v.ma === S.vai),
    onclick: () => chonVai(v) }, anhVai(v),
  tao('b', {}, v.ten), hop(v) ? tao('span', { class: 'hop' }, 'Hợp mẫu này') : null, tao('span', { class: 'nho' }, v.mo_ta), tao('span', {}, `${v.gia_mau ? 'khoảng ' : ''}${vn(v.gia_vai)} đ/m`))));
  const mau = D.vai.filter((v) => v.gia_mau).length;
  $('#vai-ghi').textContent = `Giá vải do xưởng đặt.${mau ? ` ${mau === D.vai.length ? 'Hiện tất cả' : `${mau} loại ghi “khoảng”`} đang là giá mẫu để ước lượng.` : ''}${D.vai.some((v) => !v.anh) ? ' Hình vải là hình vẽ minh họa vân vải, màu thật tùy xưởng.' : ''}`;
  const c = vai();
  $('#chat-vai').hidden = !c;
  if (c) $('#chat-vai').replaceChildren(anhVai(c), tao('div', {}, tao('b', {}, c.ten), tao('p', {}, noiChu(c.do_day, c.co_gian, `Khổ ${vn(c.kho_vai_mm / 10)} cm`)), tao('p', { class: 'nho' }, c.chat || c.mo_ta), c.co_chieu ? tao('p', { class: 'nho' }, 'Vải có chiều nên phải xếp mọi miếng cùng hướng, thường tốn vải hơn.') : null));
}

function hien() {
  hienRap(); hienCo(); hienVai();
  for (const k of ['so_ngay', 'ghi_chu']) { const o = $('#' + k); if (o !== document.activeElement) o.value = S[k] ?? ''; }
  $('#co_chieu').checked = S.co_chieu;
  $('#co_chieu').disabled = Boolean(vai()?.co_chieu); // vải có lông, tuyết thì luôn xếp một chiều
  hienKq();
}

// ---------- Tiền vải ----------
function dong(nhan, gia, ghi) { return tao('div', { class: 'dong' }, tao('dt', {}, nhan, ghi ? tao('span', { class: 'nho' }, ghi) : null), tao('dd', {}, gia)); }

function hienKq() {
  hienGoiY();
  const g = $('#kq-than'), con = thieu(), t = tamTinh(), x = daXep(), k = x || t, nut = $('#tinh');
  $('#day-gia').textContent = k ? `Vải ${x ? '' : 'khoảng '}${vn(x ? x.vai_moi_cai : tron(k.vai_moi_cai))} đ/cái` : `Còn thiếu: ${con[0]}`;
  $('#day-nut').hidden = !k;
  $('#toi-gui').hidden = !k; $('#gui').hidden = !k && !NHAP;
  nut.hidden = !k || Boolean(x);
  if (!k) { g.replaceChildren(tao('p', { class: 'trong' }, `Bạn còn cần ${con.join(', ')}. Đủ là hiện tiền vải ngay.`)); return; }
  g.replaceChildren(...[
    tao('div', { class: 'gia-ban' }, tao('span', {}, x ? 'Đã xếp thử lên vải' : 'Tạm tính, khoảng'), tao('b', {}, `${vn(x ? k.vai_moi_cai : tron(k.vai_moi_cai))} đ`), tao('span', {}, 'tiền vải mỗi cái')),
    tao('p', { class: 'nhac' }, NHAP ? 'Chưa gồm công may và phụ liệu. Lưu đơn xong là có giá gợi ý để báo khách.' : 'Chưa gồm công may và phụ liệu. Phần này xưởng báo khi bạn gửi yêu cầu.'),
    tao('dl', {},
      dong('Vải cần dùng', `${vn(k.met_mua, 1)} m`, `đã tính dư ${vn(D.du_pct)}%${x ? '' : ', xếp thật có thể lệch vài phần trăm'}`),
      dong('Giá vải', `${vn(vai().gia_vai)} đ/m`, `${vai().ten}, ${vai().gia_mau ? 'giá mẫu' : 'giá xưởng đặt'}`),
      dong('Tiền vải cả đơn', `${vn(x ? k.tien_vai : tron(k.tien_vai))} đ`, `${vn(tongCai())} cái`)),
    x ? tao('figure', {}, veSoDo(x.so_do[0]), tao('figcaption', { class: 'nho' }, `Cách xếp rập trên vải: dài ${vn(x.so_do[0].dai_mm / 1000, 1)} m, ${tenBo(x.so_do[0])}. Rập che ${vn(x.hieu_suat_pct, 0)}% mặt vải.`)) : null,
    x && x.so_do.length > 1 ? tao('details', {}, tao('summary', {}, `Xem ${x.so_do.length - 1} cách xếp còn lại`), ...x.so_do.slice(1).map((y) => tao('figure', {}, veSoDo(y), tao('figcaption', { class: 'nho' }, `Dài ${vn(y.dai_mm / 1000, 1)} m, ${tenBo(y)}`)))) : null,
    soVai(k)].filter(Boolean));
}
const tenBo = (s) => `trải ${s.lop} lớp${s.ban > 1 ? ` chia ${s.ban} lần cắt` : ''}, mỗi lớp ra ${Object.entries(s.bo).map(([c, n]) => `${n} cái ${c}`).join(', ')}`;
const veSoDo = (s) => ve([s.dai_mm, s.kho_mm], s.hinh.map(([c, d]) => [d, MAU_CO[Math.max(0, cacCo().indexOf(c)) % MAU_CO.length]]), 'Cách xếp rập trên vải');

// So các loại vải hợp với mẫu, tính ngay trên trang.
function soVai(k) {
  const loai = rap().loai, mo = $('#so-vai')?.open, khac = D.vai.filter((v) => (v.hop_voi.includes(loai) || loai === 'rieng') && v.ma !== S.vai).map((v) => [v, tamTinh(v)]).sort((a, b) => a[1].vai_moi_cai - b[1].vai_moi_cai);
  if (!khac.length) return null;
  const hang = (v, t, chon) => tao('tr', chon ? { class: 'dang' } : {}, tao('th', { scope: 'row' }, chon ? `${v.ten} (đang chọn)` : v.ten), tao('td', {}, `${vn(t.met_mua, 1)} m`), tao('td', {}, `${vn(tron(t.vai_moi_cai))} đ`));
  return tao('details', { id: 'so-vai', open: Boolean(mo) }, tao('summary', {}, 'So với loại vải khác'), tao('table', {}, tao('thead', {}, tao('tr', {}, tao('th', { scope: 'col' }, 'Vải'), tao('th', { scope: 'col' }, 'Cần dùng'), tao('th', { scope: 'col' }, 'Tiền vải mỗi cái'))),
    tao('tbody', {}, hang(vai(), k, true), ...khac.map(([v, t]) => hang(v, t)))));
}

async function tinh() {
  if (dangTinh) return;
  loi($('#kq-loi'));
  const con = thieu();
  if (con.length) { loi($('#kq-loi'), `Bạn còn cần ${con.join(', ')}`); return; }
  dangTinh = true;
  const d = don(), khoa = khoaXep(d);
  try { await cho($('#tinh'), 'Đang xếp, thường 5 đến 15 giây, đơn khó có thể gần một phút…', async () => { kq = { ...await goi('/api/ban-le/tinh-vai', d), khoa }; }); } catch (e) { loi($('#kq-loi'), e); } finally { dangTinh = false; hienKq(); }
  if (daXep() && innerWidth < 960) $('#kq').scrollIntoView({ behavior: 'smooth' });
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

// Số điện thoại trong tin nhắn của khách: điền thẳng vào ô liên hệ, cắt khỏi câu trước khi gửi cho AI.
const SO_DT = /(?<!\d)(?:\+?84[ .-]?|0)\d{2,3}(?:[ .-]?\d{3}[ .-]?\d{3,4}|(?:[ .-]?\d{2}){3})(?!\d)/g;
function tachSoDt(cau) {
  const so = cau.match(SO_DT), o = $('#gui-form [name=lien_he]');
  if (!NHAP || !so) return [cau, ''];
  const con = cau.replace(SO_DT, '').trim();
  if (o.value.trim()) return [con, 'Số điện thoại trong tin nhắn không gửi cho AI.'];
  o.value = so[0];
  return [con, `Đã điền ${so[0]} vào ô liên hệ. Số này không gửi cho AI.`];
}

const TEN_TIN_MAU = 'Thử với một tin nhắn mẫu';
const TIN_MAU = 'Chào xưởng, mình cần 60 quần dài, S 10 M 20 L 20 XL 10, vải kaki, thêu logo túi sau, 3 tuần nữa lấy nha. Có gì gọi 0900 000 000';
function hienGoiY() { // câu mẫu theo bước người dùng đang làm; bấm là hỏi luôn
  const ds = NHAP ? (S.rap || tongCai() ? [] : [TIN_MAU]) : !thieu().length ? ['Làm gấp đôi thì mỗi cái còn bao nhiêu tiền vải?', 'Có vải nào rẻ hơn không?', 'Mình muốn thêu logo ngực trái', 'Bao giờ thì biết giá trọn gói?']
    : !S.rap ? ['Mình có rập riêng thì bỏ vào đâu?', 'May 60 quần ngắn, chia đều các cỡ', 'Mình muốn may áo khoác']
      : ['Tổng 100 cái, chia đều các cỡ', 'Vải nào mỏng mát mặc mùa hè?', 'Hai tuần nữa mình cần hàng'];
  $('#ai-goi-y').replaceChildren(...(D.ai ? [...donSau, ...ds] : []).map((c) => tao('button', { type: 'button', class: donSau.includes(c) ? 'nut-goi-y sau' : 'nut-goi-y', onclick: () => { if ($('#ai-gui').disabled) return; donSau = donSau.filter((x) => x !== c); hienGoiY(); $('#ai-cau').value = c; $('#ai-form').requestSubmit(); } }, c === TIN_MAU ? TEN_TIN_MAU : c)));
}

async function hoiAi(e) {
  e.preventDefault();
  const o = $('#ai-cau'), ra = $('#ai-ra');
  if (!o.value.trim()) { o.focus(); return; }
  const [cau, noiSo] = tachSoDt(o.value.trim());
  if (!cau) { o.value = ''; ra.replaceChildren(tao('p', { class: 'nho' }, noiSo)); return; }
  const dangCho = tao('p', { class: 'nho' }, 'Đang đọc câu của bạn, thường mất dưới 10 giây.');
  let dem = 0;
  ra.replaceChildren(dangCho);
  try {
    const x = daXep(), t = x || tamTinh();
    const tt = t ? { 'loại số': x ? 'đã xếp thật lên vải' : 'tạm tính', 'vải cần dùng (m)': Math.round(t.met_mua * 10) / 10, 'tiền vải cả đơn (đ)': x ? t.tien_vai : tron(t.tien_vai), 'tiền vải mỗi cái (đ)': x ? t.vai_moi_cai : tron(t.vai_moi_cai), 'số cái': tongCai(), ...(x && { 'rập che mặt vải (%)': Math.round(x.hieu_suat_pct) }) } : null;
    dem = setInterval(async () => { try { const h = await goi('/api/tro-ly/hang'); if (h.cho > 0 && dangCho.isConnected) dangCho.textContent = `Đang có ${h.cho} câu của người khác chờ trước, bạn đợi chút nhé.`; } catch { /* không biết thì thôi */ } }, 4000);
    let truoc = JSON.stringify(S);
    const k = await cho($('#ai-gui'), 'Đang đọc…', () => goi('/api/ban-le/dien-ho', { cau, dang_co: don(), luot, ket_qua: tt, cua_so: cuaSo, nhap_giup: NHAP }));
    const tomTat = k.thay_doi.map((t) => `${t.nhan}: ${t.moi}`).join(', ');
    luot = [...luot, [cau, k.hoi || k.tra_loi || (k.lua_chon.length ? `Đưa các lựa chọn: ${k.lua_chon.map((l) => l.ten).join(', ')}` : `Đề nghị: ${tomTat || 'xếp thử lên vải'}`)]].slice(-3);
    o.value = '';
    const the = tao('div', { class: 'de-nghi' }, tao('p', { class: 'nho' }, `${NHAP ? 'Bạn dán' : 'Bạn nói'}: “${cau}”`), noiSo ? tao('p', { class: 'nho' }, noiSo) : null);
    const xong = (chu) => the.replaceChildren(tao('p', {}, chu));
    if (k.thay_doi.length) {
      the.append(tao('p', {}, tao('b', {}, 'Mình đề nghị điền như sau:')),
        tao('ul', { class: 'doi' }, ...k.thay_doi.map((t) => tao('li', {}, tao('span', {}, t.nhan), tao('span', { class: 'cu-moi' }, tao('s', {}, t.cu), tao('span', { class: 'an' }, ' đổi thành '), tao('b', {}, t.moi))))));
      const sau = Object.fromEntries(k.thay_doi.map((t) => [t.khoa, t.gia_tri])), mau = D.rap.find((x) => x.ma === (sau.rap || S.rap));
      const sl = (mau ? mau.co : Object.keys(S.so_luong)).map((c) => [c, +(sau[`so_luong.${c}`] ?? S.so_luong[c] ?? 0)]).filter(([, n]) => n > 0);
      if (sl.length && Object.keys(sau).some((x) => x === 'rap' || x.startsWith('so_luong.'))) the.append(tao('p', { class: 'tong-don' }, 'Cả đơn sẽ là ', tao('b', {}, `${vn(sl.reduce((a, [, n]) => a + n, 0))} cái`), `: ${sl.map(([c, n]) => `${c} ${vn(n)}`).join(', ')}. Dư cỡ nào thì bạn sửa ở bước 2.`));
      the.append(tao('div', { class: 'hang' },
        tao('button', { type: 'button', class: 'nut chinh', onclick: () => { if (truoc !== JSON.stringify(S)) { xong('Bạn đã sửa biểu mẫu sau khi hỏi, nên đề nghị này không còn đúng. Bạn hỏi lại giúp.'); return; } apDung(k.thay_doi); xong(`Đã điền: ${tomTat}.`); if (k.xem_gia) tinh(); } }, k.xem_gia ? 'Đồng ý và tính giá' : 'Đồng ý'),
        tao('button', { type: 'button', class: 'nut', onclick: () => xong('Đã bỏ qua, các ô giữ nguyên.') }, 'Bỏ qua')));
    } else if (k.xem_gia && !k.lua_chon.length) { the.append(tao('p', {}, 'Mình xếp thử lên vải với các ô đang điền nhé?'), tao('div', { class: 'hang' }, tao('button', { type: 'button', class: 'nut chinh', onclick: () => { xong('Đang xếp, xem ở phần Tiền vải.'); tinh(); } }, 'Xếp thử'))); }
    if (k.hoi) the.append(tao('p', {}, tao('b', {}, k.hoi)));
    if (k.lua_chon.length) {
      const khung = tao('div', {}, tao('p', {}, tao('b', {}, 'Bạn bấm chọn một loại:')), tao('div', { class: 'lua' }, ...k.lua_chon.map((l) => tao('button', { type: 'button', class: 'o-vai', onclick: () => {
        const v = D.vai.find((x) => x.ma === l.gia_tri), chuaSua = truoc === JSON.stringify(S);
        if (l.khoa === 'rap') doi({ rap: l.gia_tri }); else if (v) chonVai(v);
        if (k.thay_doi.length) {  // các ô khác vẫn chờ người dùng bấm Đồng ý
          if (chuaSua) truoc = JSON.stringify(S);
          khung.replaceChildren(tao('p', {}, `Đã chọn ${l.ten}. Bạn bấm Đồng ý ở trên để điền các ô còn lại.`));
        } else { xong(`Đã chọn ${l.ten}.`); if (k.xem_gia) tinh(); }
      } }, l.khoa === 'vai' && D.vai.some((x) => x.ma === l.gia_tri) ? anhVai(D.vai.find((x) => x.ma === l.gia_tri)) : null, tao('b', {}, l.ten), tao('span', { class: 'nho' }, l.mo_ta)))));
      the.append(khung);
    }
    if (k.don_sau.length) {
      donSau = [...new Set([...donSau, ...k.don_sau])].slice(-3);
      hienGoiY();
      the.append(tao('p', { class: 'don-sau' }, tao('b', {}, 'Mỗi yêu cầu chỉ có một mẫu,'), ' nên mình điền mẫu đầu trước. Xong mẫu này thì bấm nút “', k.don_sau.join('”, “'), '” ở trên để làm tiếp.'));
    }
    if (k.tra_loi) the.append(...doanVan(k.tra_loi));
    ra.replaceChildren(the);
    if (k.hoi) o.focus();
  } catch (x) { ra.replaceChildren(tao('p', { class: 'loi' }, x.message)); } finally { clearInterval(dem); }
}

// ---------- Hỏi giá xưởng ----------
async function guiXuong(e) {
  e.preventDefault();
  const f = e.target, o = $('.loi', f);
  loi(o);
  if (NHAP) { await luuDon(f, o); return; }
  try {
    const d = Object.fromEntries(new FormData(f));
    const k = await cho($('button', f), 'Đang gửi…', () => goi('/api/ban-le/gui', { ...d, dong_y: d.dong_y === 'on', don: don() }));
    nho.ghi('yeu-cau', [...nho.doc('yeu-cau', []), k]);
    f.reset();
    await xemNhan();
    $('#nhan').scrollIntoView({ behavior: 'smooth' });
  } catch (x) { loi(o, x); }
}

// ---------- Xưởng nhập đơn giùm khách ----------
const khoaDon = () => nho.doc('xuong-don-nhap', {});

function doiLoiChoXuong() { // cùng biểu mẫu, đổi lời cho người của xưởng
  document.title = suaMa ? `Sửa đơn ${suaMa}` : 'Nhập đơn của khách';
  $('.bl-dau strong').textContent = 'Xưởng may';
  $('.bl-dau nav').replaceChildren(tao('a', { href: '/xuong' }, 'Về danh sách đơn'));
  $('#mo-dau').replaceChildren(tao('h1', {}, document.title), tao('p', {}, 'Dùng khi khách gọi điện, nhắn tin hay tới tận xưởng. Dán tin nhắn cho AI điền, hoặc tự chọn từng bước. Lưu xong thì báo giá như đơn thường.'));
  $('#ai-ten').textContent = 'Dán tin nhắn của khách, AI điền giúp';
  $('#ai-cau').placeholder = 'Dán nguyên tin nhắn, hoặc ghi vội lúc nghe điện thoại: 60 quần dài, S10 M20 L20 XL10, kaki, 3 tuần';
  $('#ai-cau').removeAttribute('maxlength'); $('#ai-cau').rows = 4;
  $('#ai-gui').textContent = 'Đọc tin nhắn';
  $('#ai-ghi').textContent = 'AI chỉ đề nghị, bạn xem lại và bấm Đồng ý thì các ô mới đổi. Số điện thoại trong tin nhắn không gửi cho AI.';
  $('#b1').lastChild.textContent = 'Khách muốn may gì?';
  $('#b4').lastChild.textContent = 'Khách dặn gì thêm?';
  $('#ghi_chu').placeholder = 'Không bắt buộc. Ví dụ: thêu logo ngực trái, khách đưa sẵn vải';
  $('#toi-gui').textContent = 'Điền tên khách và lưu đơn';
  $('#gui-ten').textContent = 'Khách của đơn này';
  $('#gui > .nho').textContent = 'Tên và liên hệ chỉ hiện trên trình duyệt này, xưởng khác không thấy. Đơn không gửi cho xưởng nào khác.';
  $('#gui-form').replaceChildren(
    tao('label', {}, 'Tên khách ', tao('input', { name: 'ten', maxlength: 60, autocomplete: 'off', required: true })),
    tao('label', {}, 'Số điện thoại, Zalo hoặc email (có thể để trống) ', tao('input', { name: 'lien_he', maxlength: 80, autocomplete: 'off' })),
    tao('label', {}, 'Khách tới bằng đường nào ', tao('select', { name: 'kenh' }, ...['Gọi điện', 'Nhắn tin', 'Tới xưởng'].map((k) => tao('option', {}, k)))),
    tao('button', { class: 'nut chinh' }, suaMa ? 'Lưu thay đổi' : 'Lưu đơn'), tao('p', { class: 'loi', role: 'alert', hidden: true }));
}

async function luuDon(f, o) {
  const con = thieu();
  if (con.length) { loi(o, `Đơn còn thiếu: ${con.join(', ')}`); return; }
  try {
    const cu = suaMa ? { ma: suaMa, khoa_nhap: khoaDon()[suaMa] } : {};
    const k = await cho($('button', f), 'Đang lưu…', () => goi('/api/xuong/nhap-don', { ...Object.fromEntries(new FormData(f)), don: don(), ...cu }));
    nho.ghi('xuong-don-nhap', { ...khoaDon(), [k.ma]: k.khoa_nhap });
    try { sessionStorage.removeItem(O_LUU); } catch { /* bỏ qua */ }
    location.href = `/xuong#don-${k.ma}`;
  } catch (x) { loi(o, x); }
}

async function moDonCu() { // chưa nhập mã xưởng thì về trang xưởng; sửa đơn thì điền lại các ô cũ
  try {
    const ds = (await goi('/api/xuong/don-nhap', { don: suaMa ? [{ ma: suaMa, khoa_nhap: khoaDon()[suaMa] || '' }] : [] })).yeu_cau;
    if (!suaMa) return;
    if (!ds.length) throw new Error('Không tìm thấy đơn này trên trình duyệt này');
    Object.assign(S, ds[0].don);
    if (!rap()) { S.rap = null; loi($('#rap-loi'), `Rập “${ds[0].ten_rap}” là file khách gửi và không còn trong bộ nhớ, bạn tải lại file giúp`); }
    if (!vai()) S.vai = null;
    for (const k of ['ten', 'lien_he', 'kenh']) $(`#gui-form [name=${k}]`).value = ds[0][k];
  } catch (e) { if (e.canMa) location.replace('/xuong'); else loi($('#gui-form .loi'), e); }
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
    return tao('article', { class: 'yc' }, tao('h3', {}, `${k.ten_rap}, ${vn(k.so_cai)} cái, ${k.ten_vai}`), tao('p', { class: 'nho' }, `Mã ${k.ma}${k.xuong_nhap ? ', xưởng nhập giùm bạn' : ''}`),
      k.tien_do ? tao('p', { class: 'duoc-chon' }, 'Tiến độ: ', tao('b', {}, k.tien_do)) : null,
      k.tra_loi.length ? tao('ul', { class: 'gia-xuong' }, ...k.tra_loi.map((t) => tao('li', {},
        tao('div', {}, tao('b', {}, t.ten_xuong), tao('p', { class: 'nho' }, `Giá gồm công may${(t.gom || []).map((x) => `, ${GOM[x]}`).join('')}`), t.loi_nhan ? tao('p', { class: 'nho' }, t.loi_nhan) : null),
        tao('div', {}, tao('b', {}, `${vn(t.gia_moi_cai)} đ/cái`), tao('p', { class: 'nho' }, `cả đơn ${vn(t.gia_moi_cai * k.so_cai)} đ`), tao('p', { class: 'nho' }, `xong trong ${t.so_ngay} ngày${k.can_trong_ngay && t.so_ngay > k.can_trong_ngay ? ', trễ hơn bạn cần' : ''}`)),
        t.duoc_chon ? tao('span', { class: 'hop' }, 'Đã chọn') : k.da_chon ? null : tao('button', { type: 'button', class: 'nut', onclick: lam('/api/ban-le/chon', { stt: t.stt }) }, k.xuong_nhap ? 'Đồng ý giá này' : 'Chọn xưởng này')))) : tao('p', {}, 'Chưa có xưởng nào báo giá.'),
      k.da_chon && !k.xuong_nhap ? tao('p', { class: 'nho' }, 'Xưởng bạn chọn giờ đã xem được tên và liên hệ của bạn.') : null,
      tao('div', { class: 'hang' }, tao('button', { type: 'button', class: 'nut', onclick: (e) => cho(e.currentTarget, 'Đang tải…', xemNhan) }, 'Xem báo giá mới'),
        k.xuong_nhap ? null : tao('button', { type: 'button', class: 'nut', onclick: (e) => { if (confirm('Xóa hẳn yêu cầu này cùng tên và liên hệ của bạn?')) lam('/api/ban-le/xoa')(e); } }, 'Xóa yêu cầu')));
  }));
}

// ---------- Mở trang ----------
let cuaSo = '';
function nhanLink() { // xưởng gửi khách link /bao-gia#yc=<mã>.<khóa> để xem báo giá của đơn đã nhập giùm
  const m = location.hash.match(/^#yc=([0-9A-F]{6})\.([\w-]{16,40})$/);
  if (!m) return false;
  nho.ghi('yeu-cau', [...nho.doc('yeu-cau', []).filter((y) => y.ma !== m[1]), { ma: m[1], khoa: m[2] }]);
  history.replaceState(null, '', location.pathname); // khóa không nằm lại trên thanh địa chỉ
  return true;
}
async function mo() {
  if (NHAP) doiLoiChoXuong();
  const tuLink = !NHAP && nhanLink();
  if (tuLink) { // khách mở link chỉ để xem giá: cất biểu mẫu đặt may đi
    document.body.classList.add('chi-xem'); document.title = 'Báo giá của bạn'; $('#nhan-ten').textContent = 'Báo giá của bạn';
    $('#nhan').append(tao('p', { class: 'nho' }, tao('a', { href: '/bao-gia' }, 'Đặt may đơn khác')));
  }
  try { cuaSo = sessionStorage.getItem('cua-so') || Array.from(crypto.getRandomValues(new Uint8Array(12)), (b) => b.toString(16).padStart(2, '0')).join(''); sessionStorage.setItem('cua-so', cuaSo); } catch { cuaSo = cuaSo || String(Math.random()).repeat(2).slice(0, 24); }
  $('#so_ngay').addEventListener('input', (e) => { const n = docSo(e.target.value), ok = n === null || (Number.isInteger(n) && n > 0 && n <= 365); e.target.setCustomValidity(ok ? '' : 'Nhập số ngày từ 1 đến 365'); if (ok) doi({ so_ngay: n }); });
  $('#ghi_chu').addEventListener('input', (e) => doi({ ghi_chu: e.target.value }));
  $('#co_chieu').addEventListener('change', (e) => doi({ co_chieu: e.target.checked }));
  $('#chia-deu').addEventListener('click', () => {
    const n = docSo($('#tong').value), co = cacCo();
    if (!Number.isInteger(n) || n < 1) { $('#tong').focus(); return; }
    doi({ so_luong: Object.fromEntries(co.map((c, i) => [c, Math.floor(n / co.length) + (i < n % co.length ? 1 : 0)])) });
  });
  $('#tinh').addEventListener('click', tinh);
  $('#day-nut').addEventListener('click', () => $('#kq').scrollIntoView({ behavior: 'smooth' }));
  $('#ai-form').addEventListener('submit', hoiAi);
  $('#ai-cau').addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('#ai-form').requestSubmit(); } });
  $('#gui-form').addEventListener('submit', guiXuong);
  try { D = await goi('/api/ban-le/danh-muc'); } catch (e) { loi($('#rap-loi'), e); }
  try { D.rap.push(...JSON.parse(sessionStorage.getItem('rap-rieng') || '[]')); } catch { /* bỏ qua */ }
  try { const cu = JSON.parse(sessionStorage.getItem(O_LUU)); if (cu) { for (const k of Object.keys(S)) if (k in cu) S[k] = cu[k]; if (!rap()) S.rap = null; if (!vai()) S.vai = null; } } catch { /* bỏ qua */ }
  if (!D.ai) { $('#ai').classList.add('tat'); $('#ai-ghi').textContent = 'Trợ lý AI đang tắt. Bạn tự điền các bước bên dưới, trang vẫn chạy bình thường.'; for (const o of ['#ai-cau', '#ai-gui']) $(o).disabled = true; }
  if (NHAP) await moDonCu();
  hien();
  if (NHAP) return;
  await xemNhan();
  if (tuLink) $('#nhan').hidden = false; // đơn đã bị xóa thì vẫn phải nói cho khách biết
  if (tuLink && !$('#nhan-than').children.length) $('#nhan-than').append(tao('p', {}, 'Không tìm thấy đơn này, có thể xưởng đã xóa. Bạn nhắn lại xưởng giúp.'));
}
mo();
