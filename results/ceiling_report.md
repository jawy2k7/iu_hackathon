TRẠNG THÁI: ĐANG LÀM

# Đo trần thuật toán hiện tại theo thời gian — nhánh `cloud-ceiling`

Máy cloud 4 CPU (nproc = 4), mọi mức chạy `--jobs 3`, Python 3.13.14, numba 0.68.1. Code solver = `cloud-wip` (không sửa `src/`, `solve.py`).

## 1. Kiểm tra điều kiện dừng (đọc code)

- `solve.py --time T`: hạn nội bộ `T − 10` s tính từ lúc process bắt đầu. Không có trần cứng nào khác.
- `scripts/benchmark.py`: `subprocess.run` không có timeout → chạy bao lâu cũng được.
- Pha BLF (`solve_layout`): hạn riêng = **60 %** thời gian còn lại (`blf_share = 0.6`). Dừng sớm khi:
  (1) **2 lần hỏng ở mục tiêu best+1** (`fails >= 2`, chỉ khi GLS chạy được); (2) tìm nhị phân hội tụ; (3) đạt cận trên.
  → Nếu dừng vì (1), phần còn lại của 60 % chuyển sang GLS (không bị bỏ phí).
- Pha GLS (`_strip_phase`): mỗi lượt đặt thêm 1 bộ trên dải 2L rồi `_compress` co dải về L.
  `_compress` lặp tới khi đạt L **hoặc hết giờ** (khi `resolve` hết tiến triển `patience` thì quay lại trạng thái cũ, giảm bước, rồi thử tiếp) → luôn dùng hết giờ nếu co chưa xong.
  Lượt GLS hỏng thì dừng hẳn (không thử bộ khác) — nhưng lượt hỏng chỉ xảy ra khi đã hết giờ.
  Dừng khác: số mảnh > `GLS_MAX_PIECES = 2500` (không áp dụng cho 40 file, tối đa ~1000 mảnh), BLF không đặt nổi 1 bộ trên dải 2L.
- Kết luận: thời gian thêm **được dùng thật** — trừ khi BLF hội tụ sớm (khi đó thời gian dư chuyển sang GLS, không mất).
  Điều kiện có thể làm thời gian thêm kém hiệu quả: BLF chỉ có 60 % và dừng sau 2 lần hỏng ở best+1; GLS không bao giờ quay lại BLF.
- Chạy thử `set_000547 --time 300 --verbose`: tổng 290,4 s (dùng hết giờ), n = 26. BLF hội tụ sau ~38 s (2 lần hỏng ở 27 bộ),
  rồi **một lượt GLS duy nhất dùng ~250 s** để co 27 bộ và vẫn hỏng (dải còn 6067 mm).

## 2. Số đo theo mức thời gian (cập nhật dần)

### Mức 105 s (`results/ceiling_105.csv`, log ở `results/ceiling_logs/105/`)

| Nhóm | n tb | cận trên tb | n/cận trên (tb file) | Σn/Σcận trên | Tỉ lệ vải | Lỗi | t max (s) |
|---|---|---|---|---|---|---|---|
| (a) | 18,50 | 22,95 | 80,2 % | 80,6 % | 0,7673 | 0 | 95,5 |
| (b) | 26,60 | 33,95 | 78,1 % | 78,4 % | 0,7592 | 0 | 95,6 |
| tất cả | 22,55 | 28,45 | 79,1 % | 79,3 % | 0,7633 | 0 | 95,6 |

Log: BLF xen kẽ tb 21,23 bộ; BLF tìm mục tiêu thêm 38 bộ (tổng 40 file); GLS thêm 15 bộ (13 file).
**Cả 40 file: BLF dừng vì hội tụ** (2 lần hỏng ở best+1) sau tb 19 s; **cả 40 file: GLS dừng vì hết giờ** khi đang co dải
(dải còn: trung vị 6182 mm, 3/40 file ≤ 6060 mm).

### Mức 300 s (`results/ceiling_300.csv`, log ở `results/ceiling_logs/300/`)

| Nhóm | n tb | n/cận trên (tb file) | Σn/Σcận trên | Tỉ lệ vải | Lỗi | t max (s) |
|---|---|---|---|---|---|---|
| (a) | 18,55 | 80,3 % | 80,8 % | 0,7687 | 0 | 290,4 |
| (b) | 26,85 | 78,9 % | 79,1 % | 0,7670 | 0 | 290,5 |
| tất cả | 22,70 | 79,6 % | 79,8 % | 0,7679 | 0 | 290,5 |

105 → 300 s: **Δn tb +0,15**; 6/40 file +1 bộ, 0 file +2, 0 file giảm.
Log: BLF **y hệt** mức 105 (xen kẽ 21,23; +38 bộ; hội tụ ở cả 40 file sau tb 18,6 s — BLF tất định, không dùng thêm giờ).
GLS thêm 21 bộ (18 file) so với 15 bộ (13 file) ở 105 s; vẫn dừng vì hết giờ ở cả 40 file, dải khi hỏng: trung vị 6152 mm (105 s: 6182).
