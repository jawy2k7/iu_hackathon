// Trang xưởng: xem yêu cầu của khách, mở bằng công cụ xếp chính, báo giá, và nhận liên hệ khi được chọn.
'use strict';
const daBao = () => nho.doc('xuong-da-bao', {});

async function xem() {
  const g = $('#ds');
  let ds;
  try { ds = (await goi('/api/xuong/danh-sach')).yeu_cau; loi($('#loi')); } catch (e) { loi($('#loi'), e); return; }
  if (!ds.length) { g.replaceChildren(tao('p', { class: 'trong' }, 'Chưa có yêu cầu nào.')); return; }
  g.replaceChildren(...await Promise.all(ds.map(the)));
}

async function the(y) {
  const khoa = daBao()[y.ma];
  let tt = null;
  if (khoa) { try { tt = await goi('/api/xuong/lien-he', { ma: y.ma, khoa_xuong: khoa }); } catch { tt = null; } }
  return tao('article', { class: 'the yc-xuong' },
    ve(y.hinh.khung, y.hinh.d.map((d) => [d]), `Các miếng rập của ${y.ten_rap}`, 20),
    tao('div', {}, tao('h2', {}, `${y.ten_rap}, ${vn(y.so_cai)} cái`), tao('p', { class: 'nho' }, `Mã ${y.ma}, gửi lúc ${new Date(y.luc * 1000).toLocaleString('vi-VN', { dateStyle: 'short', timeStyle: 'short' })}`),
      tao('p', {}, Object.entries(y.so_luong).map(([c, n]) => `cỡ ${c} ${vn(n)} cái`).join(', ')),
      tao('p', {}, `${y.ten_vai}, khổ ${vn(y.kho_vai_mm / 10)} cm${y.co_chieu ? ', xếp một chiều' : ''}. Xếp hết ${vn(y.met, 1)} m, khách dự tính mua ${vn(y.met_mua, 1)} m.`),
      y.can_trong_ngay ? tao('p', {}, `Khách cần xong trong ${vn(y.can_trong_ngay)} ngày.`) : null,
      y.ghi_chu ? tao('p', { class: 'ghi-chu' }, `Khách ghi: ${y.ghi_chu}`) : null,
      tao('a', { class: 'nut', href: `/ke-hoach?don=${encodeURIComponent(y.ma)}${y.co_chieu ? '&mot-chieu' : ''}` }, 'Mở bằng công cụ xếp')),
    tao('div', {}, tt?.trang_thai === 'duoc_chon' ? tao('div', { class: 'duoc-chon' }, tao('b', {}, 'Khách đã chọn xưởng của bạn'), tao('p', {}, `${tt.ten}: ${tt.lien_he}`))
      : tt?.trang_thai === 'khong_chon' ? tao('p', {}, 'Khách đã chọn xưởng khác.')
        : tt ? tao('p', {}, 'Đã gửi báo giá, đang chờ khách chọn.')
          : y.da_chon ? tao('p', {}, 'Khách đã chọn xưởng.') : bieuMau(y)));
}

function bieuMau(y) {
  const o = tao('p', { class: 'loi', role: 'alert', hidden: true });
  return tao('form', { onsubmit: async (e) => {
    e.preventDefault(); loi(o);
    const d = Object.fromEntries(new FormData(e.target)), so = (x) => Number(String(x).replace(/\./g, ''));
    try {
      const k = await cho($('button', e.target), 'Đang gửi…', () => goi('/api/xuong/tra-loi', { ma: y.ma, ten_xuong: d.ten_xuong, gia_moi_cai: so(d.gia), so_ngay: so(d.ngay), loi_nhan: d.loi_nhan }));
      nho.ghi('xuong-da-bao', { ...daBao(), [y.ma]: k.khoa_xuong }); nho.ghi('ten-xuong', d.ten_xuong);
      await xem();
    } catch (x) { loi(o, x); }
  } },
  tao('label', {}, 'Tên xưởng ', tao('input', { name: 'ten_xuong', maxlength: 60, required: true, value: nho.doc('ten-xuong', '') })),
  tao('label', {}, 'Giá trọn gói mỗi cái (đ) ', tao('input', { name: 'gia', inputmode: 'numeric', required: true })),
  tao('label', {}, 'Xong trong mấy ngày ', tao('input', { name: 'ngay', inputmode: 'numeric', required: true })),
  tao('label', {}, 'Lời nhắn ', tao('input', { name: 'loi_nhan', maxlength: 300 })),
  tao('button', { class: 'nut chinh' }, 'Gửi báo giá'), o);
}
$('#lam-moi').addEventListener('click', (e) => cho(e.currentTarget, 'Đang tải…', xem));
xem();
