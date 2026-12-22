/* Cửa duy nhất để nói chuyện với máy chủ.
   Bản xem thử thay file này: đặt window.XEM_THU = true và định nghĩa lại goi() bằng dữ liệu nhúng. */
async function goi(duongDan, tuyChon) {
  let tra;
  const chon = Object.assign({ cache: 'no-store' }, tuyChon);
  /* Máy chủ chỉ nhận POST kiểu JSON, kể cả khi không có gì để gửi */
  if (String(chon.method).toUpperCase() === 'POST') {
    chon.headers = Object.assign({ 'Content-Type': 'application/json' }, chon.headers);
    if (chon.body === undefined) chon.body = '{}';
  }
  try {
    tra = await fetch(duongDan, chon);
  } catch (e) {
    const loi = new Error('Không kết nối được máy chủ.');
    loi.ma = 0;
    throw loi;
  }
  let dl = null;
  try { dl = await tra.json(); } catch (e) { /* không phải JSON */ }
  if (!tra.ok || dl === null) {
    const loi = new Error((dl && dl.loi) || 'Máy chủ báo lỗi (mã ' + tra.status + ').');
    loi.ma = tra.status;
    throw loi;
  }
  return dl;
}
