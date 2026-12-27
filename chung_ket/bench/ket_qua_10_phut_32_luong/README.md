# Kết quả 10 phút trên máy 32 luồng xung cao

Lõi `fc3baf8` (nhánh `tuki/loi-ep-moi`), 11 đơn của ban tổ chức, khổ vải gốc trong file, khe 0, ba chế độ xoay, 10 phút mỗi đơn, seed 905, một lượt mỗi ô. Mỗi lượt dùng trọn một máy, chụp lại kế hoạch đang có ở phút 1 và phút 5.

Cả 132 kế hoạch (33 ô x 4 cột) đạt bộ kiểm độc lập viết theo mục 6 của đề, chấm trên máy đo rồi chấm lại lần nữa từ tọa độ gửi về.

**Đây là mức khi có máy mạnh, không phải điểm dự kiến khi thi.** Với 4 luồng, dùng cột 4 luồng.

![Hiệu suất gộp ở ba mốc](ba_moc.png)

## Gộp 11 đơn (%), cách xếp hạng ở mục 7 của đề

| Chế độ | Mốc 1 phút | Mốc 5 phút | 10 phút | Lượt 1 phút riêng | 4 luồng, 10 phút |
|---|---|---|---|---|---|
| Tự do | 87,32 | 89,58 | **90,00** | 89,28 | 89,53 |
| Mỗi bộ 1 chiều | 86,86 | 88,88 | **89,50** | 88,83 | 88,90 |
| Tất cả 1 chiều | 82,78 | 86,82 | **87,48** | 86,60 | 86,77 |

## Trung bình 11 đơn (%)

| Chế độ | Mốc 1 phút | Mốc 5 phút | 10 phút | Lượt 1 phút riêng | 4 luồng, 10 phút |
|---|---|---|---|---|---|
| Tự do | 87,85 | 90,14 | **90,56** | 89,84 | 90,07 |
| Mỗi bộ 1 chiều | 87,42 | 89,60 | **90,15** | 89,53 | 89,52 |
| Tất cả 1 chiều | 84,12 | 87,85 | **88,43** | 87,53 | 87,69 |

Ở mức 10 phút, máy 32 luồng hơn 4 luồng +0,62 ± 0,08 điểm trên 33 ô (sau dấu ± là sai số chuẩn).

## Từng đơn: mốc 1 phút / mốc 5 phút / 10 phút (%)

| Đơn | Tự do | Mỗi bộ 1 chiều | Tất cả 1 chiều |
|---|---|---|---|
| dev3-105-pcs | 91,80 / 95,36 / 95,78 | 91,80 / 96,26 / 96,26 | 91,77 / 96,22 / 96,22 |
| Z80252 | 91,13 / 91,96 / 92,60 | 90,85 / 91,04 / 92,23 | 90,56 / 91,09 / 91,50 |
| 44720 | 87,84 / 91,44 / 91,76 | 86,79 / 90,84 / 91,32 | 85,23 / 90,15 / 90,77 |
| 282626 | 91,02 / 91,58 / 91,74 | 90,77 / 91,47 / 91,60 | 89,17 / 89,84 / 90,16 |
| IN51 | 91,29 / 91,47 / 91,72 | 90,71 / 91,44 / 91,73 | 87,77 / 88,38 / 88,91 |
| 54304 | 89,63 / 90,21 / 90,86 | 88,60 / 89,78 / 90,35 | 89,06 / 89,51 / 90,14 |
| PPJ-QJM-002-100CT | 83,84 / 89,35 / 89,76 | 83,84 / 88,83 / 89,40 | 68,98 / 87,41 / 88,22 |
| 232161 | 87,39 / 88,78 / 89,14 | 87,46 / 88,39 / 88,66 | 86,05 / 86,95 / 87,24 |
| 228 | 82,75 / 87,69 / 88,19 | 82,64 / 85,79 / 86,56 | 76,49 / 81,72 / 83,08 |
| V3207-BLUE | 86,80 / 87,45 / 87,70 | 85,76 / 86,83 / 87,30 | 83,72 / 86,12 / 86,69 |
| 9968 | 82,83 / 86,21 / 86,88 | 82,36 / 84,90 / 86,20 | 76,56 / 78,93 / 79,76 |

Đủ số mét vải và số sơ đồ: [ket_qua.csv](ket_qua.csv).

## Sơ đồ thật của đơn 44720 sau 10 phút

![Sơ đồ đơn 44720 ở ba chế độ](so_do_44720.png)

## Cách đọc

- Mốc 1 phút và 5 phút là điểm chụp giữa một lượt đặt 10 phút. Lõi chia giờ theo tổng thời gian nên phút đầu còn đang dò, điểm thấp hơn một lượt chỉ đặt 1 phút (cột "Lượt 1 phút riêng"). Mốc 5 phút cũng có thể thấp hơn một lượt đặt 5 phút, chưa đo riêng.
- Mỗi ô chỉ chạy một lượt, đừng kết luận từ từng ô riêng lẻ.
- Hai cột 32 luồng và 4 luồng khác máy và khác seed (905 và 903).
- Đây là số nhóm tự đo, không phải điểm ban tổ chức chấm.

## Máy đo

Mỗi đơn chạy cả ba chế độ trên cùng một máy, 32 luồng. Xung là trung bình đo được lúc chạy.

| Đơn | CPU | Xung (GHz) |
|---|---|---|
| dev3-105-pcs | AMD Ryzen 9 7950X | 4,8 |
| Z80252 | AMD Ryzen 9 7950X | 4,5 |
| 44720 | AMD Ryzen 9 7950X | 4,4 |
| 282626 | AMD Ryzen 9 7950X3D | 4,8 |
| IN51 | AMD Ryzen Threadripper 9970X | 3,7 |
| 54304 | AMD Ryzen 9 7950X3D | 3,1 |
| PPJ-QJM-002-100CT | AMD Ryzen 9 7945HX | 3,5 |
| 232161 | AMD Ryzen 9 7950X3D | 4,5 |
| 228 | AMD Ryzen 9 9950X | 3,8 |
| V3207-BLUE | AMD Ryzen 9 9950X | 4,5 |
| 9968 | AMD Ryzen 9 9950X3D | 4,0 |

Cột 4 luồng: máy GitHub Actions, lượt 52025689271, cùng lõi, cùng thời gian.
