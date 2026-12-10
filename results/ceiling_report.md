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
