# Trần của lõi khi có 42 luồng

Lõi `0a29384`, 11 đơn của ban tổ chức, khổ vải gốc trong file, 5 phút mỗi đơn, seed 1. 33/33 kế hoạch đạt bộ kiểm `app/check.py` ngay trên máy đo.

**Đây là mức trần khi có nhiều luồng, không phải điểm dự kiến khi thi.** Với 4 luồng, dùng cột 4 luồng.

![So sánh 4 luồng và 42 luồng](so_sanh.png)

## Theo chế độ (%, 11 đơn)

| Chế độ | 4 luồng, trung bình | 42 luồng, trung bình | Chênh | 4 luồng, gộp | 42 luồng, gộp |
|---|---|---|---|---|---|
| Tự do | 89,54 | 89,95 | +0,41 ± 0,12 | 88,94 | 89,36 |
| Mỗi bộ 1 chiều | 89,10 | 89,59 | +0,50 ± 0,19 | 88,43 | 88,90 |
| Tất cả 1 chiều | 87,04 | 87,53 | +0,49 ± 0,10 | 86,05 | 86,51 |

Chênh chung trên 33 ô: +0,47 ± 0,08 điểm. Sau dấu ± là sai số chuẩn. "Gộp" là tổng diện tích chi tiết chia tổng diện tích vải của 11 đơn.

## Từng đơn ở 42 luồng (trong ngoặc: chênh so với 4 luồng)

| Đơn | Tự do | Mỗi bộ 1 chiều | Tất cả 1 chiều |
|---|---|---|---|
| dev3-105-pcs | 95,59 (+0,41) | 96,00 (+0,82) | 96,07 (+0,70) |
| Z80252 | 91,75 (+0,27) | 91,27 (+0,23) | 90,70 (+0,35) |
| 282626 | 91,34 (+0,27) | 91,30 (+0,06) | 89,96 (+0,52) |
| IN51 | 91,31 (+0,95) | 91,28 (+0,96) | 87,98 (+0,37) |
| 44720 | 90,75 (−0,19) | 90,96 (+0,47) | 90,05 (+0,26) |
| 54304 | 90,06 (+0,36) | 90,09 (+1,20) | 88,83 (+0,32) |
| PPJ-QJM-002-100CT | 89,44 (+0,40) | 88,72 (−0,24) | 86,37 (+0,81) |
| 232161 | 88,66 (+0,21) | 88,57 (+1,48) | 87,04 (+1,20) |
| V3207-BLUE | 87,26 (+1,26) | 86,04 (−0,55) | 84,51 (+0,32) |
| 228 | 87,13 (−0,03) | 86,03 (+0,05) | 82,10 (−0,02) |
| 9968 | 86,20 (+0,63) | 85,25 (+1,00) | 79,24 (+0,55) |

Số mét vải, số sơ đồ, số bàn trải và thời gian: [ket_qua.csv](ket_qua.csv).

## Điều kiện đo

- 42 luồng: AMD EPYC 7C13, ba chế độ chạy cùng lúc, mỗi lượt giữ riêng 21 nhân (42 luồng). Xung đo được trung bình khoảng 2,1 GHz, thấp hơn mức quảng cáo.
- 4 luồng: máy GitHub Actions, lượt 51957652906, cùng lõi, cùng thời gian, cùng seed.

## Giới hạn

- Mỗi ô chỉ chạy một lượt, trên hai loại máy khác nhau, nên đừng kết luận từ từng ô riêng lẻ.
- Nhật ký máy đo cắt ngắn dòng dài nên không giữ được bản xếp. Kết quả 42 luồng vì vậy chưa kiểm lại bằng bộ kiểm thứ hai và không có hình sơ đồ.
- Máy xung cao hơn có thể cho trần khác.
