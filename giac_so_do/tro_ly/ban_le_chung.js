// Phần dùng chung của trang báo giá và trang xưởng.
'use strict';
const $ = (s, g = document) => g.querySelector(s);
const vn = (x, le = 0) => new Intl.NumberFormat('vi-VN', { maximumFractionDigits: le }).format(x);
const GOM = { vai: 'vải', phu_lieu: 'phụ liệu', giao_hang: 'giao hàng' }; // giá của xưởng đã gồm những gì
const MAU_CO = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#6a4ce2', '#008a17', '#ec4647'];

// Tạo phần tử. Chữ luôn đi qua textContent nên dữ liệu người khác nhập không thành mã.
function tao(the, thuoc = {}, ...con) {
  const e = document.createElement(the);
  for (const [k, v] of Object.entries(thuoc)) {
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (v === true) e.setAttribute(k, '');
    else if (v !== false && v != null) e.setAttribute(k, v);
  }
  e.append(...con.filter((c) => c != null));
  return e;
}

function ve(khung, duong, ten, vien = 0) {
  const NS = 'http://www.w3.org/2000/svg', s = document.createElementNS(NS, 'svg');
  s.setAttribute('viewBox', `${-vien} ${-vien} ${khung[0] + 2 * vien} ${khung[1] + 2 * vien}`);
  s.setAttribute('role', 'img');
  s.setAttribute('aria-label', ten);
  for (const [d, mau] of duong) {
    const p = document.createElementNS(NS, 'path');
    p.setAttribute('d', d);
    if (mau) { p.style.fill = mau + '59'; p.style.stroke = mau; }
    s.append(p);
  }
  return s;
}

// Chữ của trợ lý: hiểu đoạn, gạch đầu dòng, đánh số và **in đậm**, còn lại giữ nguyên là chữ.
function doanVan(chu) {
  const dam = (e, s) => { s.split(/\*\*(.+?)\*\*/).forEach((x, i) => x && e.append(i % 2 ? tao('b', {}, x) : x)); return e; }, ra = [];
  for (const d of chu.split('\n').filter((x) => x.trim())) {
    const m = d.match(/^\s*(?:[-•*]|\d+[.)])\s+(.*)$/);
    if (!m) { ra.push(dam(tao('p'), d.replace(/^#+\s*/, ''))); continue; }
    if (ra.at(-1)?.tagName !== 'UL') ra.push(tao('ul', { class: 'gach' }));
    ra.at(-1).append(dam(tao('li'), m[1]));
  }
  return ra;
}

// "Dày vừa", "Ít co giãn" -> "Dày vừa, ít co giãn"
const noiChu = (...x) => x.filter(Boolean).map((c, i) => (i ? c[0].toLowerCase() + c.slice(1) : c)).join(', ');

async function goi(duong, than) {
  let r, d;
  try {
    r = await fetch(duong, than === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(than) });
    d = await r.json();
  } catch { throw new Error('Mất kết nối tới máy chủ. Bạn kiểm tra mạng rồi thử lại.'); }
  if (!r.ok) throw Object.assign(new Error(d.loi || 'Máy chủ gặp lỗi, bạn thử lại sau.'), { canMa: Boolean(d.can_ma) });
  return d;
}

function loi(cho, e) { cho.textContent = e ? e.message || e : ''; cho.hidden = !e; }

// Khóa nút trong lúc chờ và đổi chữ để biết đang chạy.
async function cho(nut, chu, viec) {
  const cu = nut.textContent;
  nut.disabled = true; nut.textContent = chu;
  try { return await viec(); } finally { nut.disabled = false; nut.textContent = cu; }
}

const nho = {
  doc(k, mac) { try { return JSON.parse(localStorage.getItem(k)) ?? mac; } catch { return mac; } },
  ghi(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* trình duyệt chặn lưu thì thôi */ } },
};
