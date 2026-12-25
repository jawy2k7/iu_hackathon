/* Hàm dùng chung. Chữ do người dùng nhập chỉ đi qua textContent / setAttribute. */
const $ = (id) => document.getElementById(id);

function el(the, thuocTinh, ...con) {
  const svg = the.startsWith('svg:');
  const nut = svg
    ? document.createElementNS('http://www.w3.org/2000/svg', the.slice(4))
    : document.createElement(the);
  for (const [k, v] of Object.entries(thuocTinh || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'chu') nut.textContent = v;
    else if (k.startsWith('on')) nut.addEventListener(k.slice(2), v);
    else nut.setAttribute(k, v === true ? '' : v);
  }
  for (const c of con.flat()) if (c !== null && c !== undefined && c !== false) nut.append(c);
  return nut;
}

const soVN = (x, le = 0) => Number(x).toLocaleString('vi-VN', { minimumFractionDigits: le, maximumFractionDigits: le });
const met = (x) => soVN(x, 1) + ' m';
const phanTram = (x) => soVN(x * 100, 1) + '%';

/* "1.200" -> 1200 với số nguyên; "1,5" hay "1.5" -> 1.5 với số lẻ */
function docSo(chu, nguyen) {
  let s = String(chu).trim().replace(/\s/g, '');
  if (s === '') return null;
  if (nguyen) {
    if (/^\d{1,3}(\.\d{3})+$/.test(s)) s = s.replace(/\./g, '');
    return /^\d+$/.test(s) ? Number(s) : NaN;
  }
  s = s.replace(',', '.');
  return /^-?(\d+\.?\d*|\.\d+)$/.test(s) ? Number(s) : NaN;
}

/* Giá vải: 85.000 · 85,000 · 85000 · 85k. null = để trống, NaN = không hiểu */
function docGia(chu) {
  let s = String(chu).toLowerCase().replace(/\s/g, '').replace(/(đồng|vnđ|vnd|đ)?(\/m(ét)?)?$/, '');
  if (s === '') return String(chu).trim() ? NaN : null;
  const k = s.match(/^(\d+(?:[.,]\d{1,2})?)(k|nghìn|ngàn)$/);
  if (k) return Math.round(Number(k[1].replace(',', '.')) * 1000);
  if (/^\d{1,3}([.,])\d{3}(\1\d{3})*$/.test(s)) s = s.replace(/[.,]/g, '');
  return /^\d+$/.test(s) ? Number(s) : NaN;
}

/* Màu cỡ: bảng Okabe–Ito, phân biệt được với người mù màu */
const MAU_CO = ['#56b4e9', '#e69f00', '#009e73', '#f0e442', '#cc79a7', '#0072b2', '#d55e00', '#999999', '#b2df8a', '#fb9a99', '#cab2d6', '#8c6d31'];
const CHU_TREN_MAU = ['#111', '#111', '#111', '#111', '#111', '#fff', '#111', '#111', '#111', '#111', '#111', '#fff'];

const TEN_HUONG = { mot_chieu: 'Tất cả một chiều', moi_bo: 'Mỗi bộ một chiều', manh_180: 'Xoay mảnh 180°', tu_do: 'Xoay tự do' };

/* Danh sách cuộn: mỗi dòng "tên; mét; khổ cm", cột cách nhau bằng tab, ; hoặc từ hai dấu cách. Cũng nhận "A1 98,5" và "A1 98,5 150cm" */
function docDsCuon(chu) {
  const so = (x) => /^\d/.test(x) ? docSo(x.replace(/\s*(m|cm)$/i, '')) : NaN;
  const ra = [];
  chu.split(/\r?\n/).forEach((h, i) => {
    if (!h.trim() || (!ra.length && !/\d/.test(h))) return;   // dòng trống, hoặc dòng tiêu đề của Excel
    let cot = h.replace(/^ +/, '').replace(/[\s;]+$/, '').split(/\t|;|\s{2,}/).map((c) => c.trim());
    if (cot.length === 1) {
      const m = cot[0].match(/^(.*?)\s*(\d+(?:[.,]\d+)?)\s*m?(?:\s+(\d+(?:[.,]\d+)?)\s*cm)?$/i);
      if (!m) throw new Error(`Dòng ${i + 1} không có số mét.`);
      cot = [m[1], m[2], m[3] || ''];
    }
    const met = so(cot[1] || ''), kho = cot[2] ? so(cot[2]) : null;
    if (/^\d{1,3}\.\d{3}$/.test(cot[1])) throw new Error(`Dòng ${i + 1}: “${cot[1]}” là ${cot[1].replace('.', '')} hay ${cot[1].replace('.', ',')} mét? Hãy dùng dấu phẩy cho phần lẻ.`);
    if (!(met > 0)) throw new Error(`Dòng ${i + 1}: số mét “${cot[1] || ''}” không hợp lệ.`);
    if (kho !== null && !(kho >= 30 && kho <= 400)) throw new Error(`Dòng ${i + 1}: khổ “${cot[2]}” phải từ 30 đến 400 cm.`);
    ra.push({ ten: cot[0] || `Cuộn ${ra.length + 1}`, met, ...(kho === null ? {} : { kho_mm: Math.round(kho * 100) / 10 }) });
  });
  return ra;
}
const chuDsCuon = (ds) => ds.map((c) => [c.ten, String(c.met).replace('.', ','), ...(c.kho_mm ? [String(c.kho_mm / 10).replace('.', ',')] : [])].join('; ')).join('\n');
