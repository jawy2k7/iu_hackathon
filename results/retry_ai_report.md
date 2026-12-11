TRẠNG THÁI: ĐANG LÀM

# AI chọn cách thử lại khi lượt BLF tìm mục tiêu thất bại (`--retry ai`)

Nhánh `cloud-retry-ai`, máy cloud 4 CPU, `--jobs 3`, `--time 105`. Nền: góc MBR tắt GLS
(`--portfolio on --portfolio-set =xk_mbr --no-gls`, ứng viên bản nộp).

## Việc 1: nước đi M6, tập góc theo từng loại mảnh

- `State(order, flags, ang)` (`src/retry.py`): `ang[t]` = 0 dùng tập góc của cấu hình (MBR), 1 = tập còn lại (gốc 0/90/180/270).
  `ang = ()` nghĩa là tắt M6 (hành vi cũ).
- **M6:** đảo `ang[t]` của loại hỏng đầu tiên. Chỉ khả dụng cho loại có tập góc thứ hai khác tập đầu (`can_ang`; hình tròn và loại
  có góc MBR trùng 0/90/180/270 thì không). `moi` thử theo thứ tự M1 → M2 → M4 → **M6** → M3; `khampha` chọn đều trong các nước khả dụng.
  Các nước M1–M5 giữ nguyên `ang`; trạng thái đã thử tính cả `ang` (không lặp).
- `with_alt_angles` (`src/placer.py`): dựng tập góc thứ hai MỘT lần lúc đầu (gồm cặp ghép 180°), nối các hình vào sau hình của
  tập đầu trong cùng `shapes/Arrays`, nên chỉ số cũ không đổi và một lượt BLF có thể trộn hai tập góc theo loại
  (`g_run[t] = alt_groups[t] if ang[t] else groups[t]`). Cặp ghép của loại dùng tập thứ hai: bật nếu cặp ghép đang bật chung
  và cờ cặp của loại đang bật (hoặc loại đó chỉ có cặp ở tập thứ hai).
- Dựng tập thứ hai tốn > 5 % ngân sách thì tắt M6 cho đề đó (`ALT_MAX_SHARE`).
  Đo trên val100 + 14 đề stress (`results/retry_ai/build_time_m6.txt`): thời gian dựng thêm / ngân sách có **trung vị 0,58 %,
  P90 1,1 %, lớn nhất 1,8 %** (s08, 256 đỉnh); không đề nào chạm 5 %. 68 % loại mảnh có tập góc thứ hai khác tập đầu.
- **Không đổi hành vi khi tắt M6:** `--retry cu` và `--retry moi --no-m6` (nền góc MBR tắt GLS, `--time 105`) cho output giống hệt
  bản trước (md5 của 6 file output trên set_000010/058/066 trùng nhau).
- Test: `tests/test_retry.py` (M6 đúng, không sinh lại trạng thái đã thử kể cả `ang`, lượt BLF có M6 không lặp trạng thái, nghiệm
  hợp lệ ở khe 1,0005), `tests/test_retry_ai.py`. Toàn bộ test qua.

## Việc 2: dữ liệu

(đang thu)

## Việc 3: mô hình

(chưa làm)

## Việc 4: val100

(chưa chạy)
