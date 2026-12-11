TRẠNG THÁI: ĐANG LÀM

# Báo cáo kiểm định val100 + cờ --no-gls + profile BLF (nhánh `cloud-val`)

Nhánh `cloud-val` tạo từ `origin/cloud-angles` (b71e082). Máy cloud 4 CPU, Python 3.13 (uv).
Các lần đo val100 chạy từ bản code đóng băng (`git worktree` ở commit `c9010ae`), lần lượt, `--jobs 3`.

## Việc 1: cờ `--no-gls`

- `solve.py --no-gls` truyền `use_gls=False` vào `solve_layout` (cả `--portfolio on` và `off`).
- **Nhận định về GLS là ĐÚNG** (đọc `solve_layout` trong `src/placer.py`):
  - `use_gls` mặc định True; trước commit này CLI không có cờ tắt.
  - Cấu hình đầu (`k == 0`): `blf_deadline = Deadline(deadline.left() * blf_share) if use_gls else deadline`, tức 60 % giờ còn lại,
    bất kể `--gls-share`. `--gls-share` chỉ là `reserve` cho các cấu hình SAU.
  - Sau vòng lặp, `_strip_phase` (GLS) chạy với phần giờ còn lại nếu `use_gls`.
  - Hệ quả: `--portfolio-set =xk_mbr --gls-share 0` = BLF 60 % + GLS 40 % (như cloud-wip), không phải tắt GLS.
    `=goc --gls-share 0` cũng không tương đương nogls.
  - Thêm: khi `use_gls=False`, `gls_can_run()` luôn False nên vòng BLF tìm mục tiêu không dừng sau 2 lần thất bại, chạy tới hạn.
- **Kiểm chứng `--portfolio off --no-gls`:**
  - Log `--verbose` (`--time 30 --ml-oof`) trên set_000000, set_000644, set_000998: chỉ có cấu hình `[goc]`,
    BLF xen kẽ → các lượt BLF tìm mục tiêu tới `còn -0.0s`, không có dòng GLS / co dải.
  - So mã băm bố cục với cloud-wip f909181 gọi `solve_layout(use_gls=False)` (script ngoài repo), cùng `--time 40`:
    **giống hệt cả 3 file** (set_000000 28 bộ, set_000644 33, set_000998 20).
    Lưu ý: f909181 **chưa có** mô hình ML và dừng theo cận, nên phải so với `--ml off --bound-stop off`.
    Mốc Kaggle nogls 17,967 vì vậy tương đương `--portfolio off --no-gls --ml off --bound-stop off`; R1 dưới đây có `--ml-oof`.
- Đã sửa `scripts/QUY_TRINH_DO.md` (dùng `--portfolio off --no-gls`) và chú thích `iu-mbr-g0` trong `scripts/kaggle/queue.txt`
  (không đổi tham số, không xóa dòng).
- Test mới `tests/test_no_gls.py`: nghiệm hợp lệ ở khe 1,0005 với `use_gls=False` (portfolio off và `=xk_mbr`, có hình tròn),
  GLS không bị gọi (mock `_strip_phase`), và CLI truyền đúng cờ.
  `uv run --with pytest python -m pytest -q`: **68 passed, 1 skipped**.
  (`uv run pytest` gọi pytest hệ thống, ngoài venv nên lỗi `No module named 'src'`; pytest không nằm trong dependency.)

## Việc 2: val100

Đang chạy.

## Việc 3: profile BLF

Đang chạy.
