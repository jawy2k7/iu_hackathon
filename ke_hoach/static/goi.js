/* Cửa duy nhất để nói chuyện với máy chủ.
   Bản xem thử thay file này: đặt window.XEM_THU = true và định nghĩa lại goi() bằng dữ liệu nhúng. */
async function goi(duongDan, tuyChon) {
  let tra;
  try {
    tra = await fetch(duongDan, Object.assign({ cache: 'no-store' }, tuyChon));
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
