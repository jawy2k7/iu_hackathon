# Thử nghiệm ML (không đổi lõi)

Thử hai ý trên bản mới nhất của Mihu (`claude/admiring-ptolemy-usnm4e`, commit `f8b1e20`), lõi và `ke_hoach` lấy nguyên từ đó:

1. Mô hình nhẹ đoán chiều dài sơ đồ để lọc cách ghép cỡ trước khi xếp thật.
2. Mô hình nhẹ gợi ý mảnh nào nên nằm cạnh mảnh nào khi xếp hàng.

- `sinh_mau.py`: bốc cách ghép cỡ, xếp thật, ghi chiều dài (chỉ tập train để học, val để kiểm).
- `ghi_chu.py`: nén kết quả vào chú thích của lần chạy GitHub Actions.
- `viec.json`: việc cần chạy; đẩy file này lên là 20 máy chạy.
