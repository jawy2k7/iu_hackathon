TRẠNG THÁI: ĐANG LÀM

# Báo cáo A4: góc xoay lẻ làm cấu hình mới của portfolio (nhánh `cloud-angles`)

Nhánh `cloud-angles` tạo từ `origin/cloud-portfolio` (c28f031). Máy cloud 4 CPU, Python 3.13.
Mọi lần đo: 40 file `results/eval_files.txt`, `--time 105 --jobs 3 --ml-oof`, chạy lần lượt trên cùng máy.

## Tóm tắt

- **Góc MBR là thay đổi đáng giá nhất:** chỉ một cấu hình duy nhất `xk_mbr` (pha BLF cũ, mỗi loại mảnh xoay theo góc hình chữ nhật bao
  nhỏ nhất + k·90°, không portfolio) đã đạt **22,82 bộ/file**, hơn cả portfolio 8 cấu hình mặc định hiện tại (22,68 trên máy này).
  So với `--portfolio off` (22,48) là +14 bộ (hơn 16 file, kém 4).
- **Portfolio mới `pf_M`** (cả 8 cấu hình cũ chuyển sang góc MBR, thêm `g4` = góc 0/90 làm cấu hình phụ): **22,82, +6 bộ so với gốc
  (hơn 11 / kém 5), 0 lỗi verifier, max 95,8 s.** Với `--gls-share 0`: cũng 22,82, max 96,6 s.
- Thêm góc lẻ vào *cạnh* góc 0/90 (`goc+mbr`, `a8`) thì đắt gấp ~2 lần mỗi lượt BLF và không lợi: `goc+mbr` một mình 22,45;
  portfolio cũ thêm `gocmbr` (`pf_A`) chỉ +2.

(Phần dưới đang cập nhật.)
