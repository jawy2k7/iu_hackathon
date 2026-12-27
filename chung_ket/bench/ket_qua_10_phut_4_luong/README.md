# Kết quả 10 phút, 4 luồng: lõi ép mới so với lõi cũ

11 đơn của ban tổ chức, khổ vải gốc trong file, khe 0, ba chế độ xoay, 10 phút mỗi đơn, seed 903, một lượt mỗi ô.

- Lõi mới: `fc3baf8`, nhánh `tuki/loi-ep-moi`. Lõi cũ: `0a29384`.
- Cả 66 kế hoạch (33 của mỗi lõi) đạt bộ kiểm độc lập viết theo mục 6 của đề.

![Từng đơn, lõi cũ và lõi mới](so_sanh.png)

## Theo chế độ (%)

"Gộp" là tổng diện tích chi tiết chia tổng diện tích vải của 11 đơn, đúng cách xếp hạng ở mục 7 của đề. Đừng trộn với cột trung bình.

| Chế độ | Gộp, lõi cũ | Gộp, lõi mới | Chênh gộp | Trung bình, lõi cũ | Trung bình, lõi mới | Vải lõi cũ (m) | Vải lõi mới (m) | Đơn đạt |
|---|---|---|---|---|---|---|---|---|
| Tự do | 89,38 | **89,53** | +0,14 ± 0,16 | 89,94 | 90,07 | 6820,4 | 6809,6 | 11/11 |
| Mỗi bộ 1 chiều | 88,67 | **88,90** | +0,23 ± 0,10 | 89,30 | 89,52 | 6875,6 | 6857,6 | 11/11 |
| Tất cả 1 chiều | 86,39 | **86,77** | +0,39 ± 0,14 | 87,35 | 87,69 | 7057,2 | 7025,5 | 11/11 |

Chênh chung trên 33 ô: +0,23 ± 0,08 điểm, lõi mới hơn ở 22/33 ô. Sau dấu ± là sai số chuẩn.

## Từng đơn, hiệu suất lõi mới (trong ngoặc: chênh so với lõi cũ)

| Đơn | Tự do | Mỗi bộ 1 chiều | Tất cả 1 chiều |
|---|---|---|---|
| dev3-105-pcs | 95,15 (−0,10) | 95,30 (+0,07) | 95,22 (−0,13) |
| Z80252 | 92,32 (+0,66) | 91,33 (+0,35) | 90,85 (+0,45) |
| 44720 | 91,89 (+0,91) | 91,31 (+0,48) | 90,39 (+0,40) |
| IN51 | 91,16 (−0,39) | 91,04 (+0,18) | 87,85 (+0,55) |
| 282626 | 90,94 (−0,24) | 91,27 (+0,41) | 89,78 (+0,27) |
| 54304 | 90,05 (−0,51) | 88,96 (−0,36) | 89,34 (+0,59) |
| PPJ-QJM-002-100CT | 89,56 (+0,41) | 89,26 (+0,66) | 87,86 (+0,99) |
| 232161 | 89,04 (+0,60) | 88,16 (+0,13) | 86,61 (+0,44) |
| 228 | 87,68 (+0,65) | 86,37 (+0,09) | 82,24 (−0,12) |
| V3207-BLUE | 86,68 (−0,36) | 85,72 (−0,23) | 84,60 (−0,56) |
| 9968 | 86,34 (−0,23) | 85,97 (+0,61) | 79,83 (+0,89) |

Số mét vải và thời gian: [ket_qua.csv](ket_qua.csv).

## Điều kiện đo

- Máy GitHub Actions 4 luồng, lượt 52025689271. Hai lõi của cùng một ô chạy trên cùng một máy.
- Lượt 5 phút với seed 902 (52020655645) cho chênh chung +0,23 ± 0,07, khớp với lượt này.

## Giới hạn

- Riêng chế độ tự do, mức tăng nhỏ hơn sai số nên chưa kết luận được.
- Mỗi ô chỉ chạy một lượt, đừng kết luận từ từng ô riêng lẻ.
- Lượt đo chỉ giữ số, không giữ bản xếp, nên không có hình sơ đồ.
- Đây là số nhóm tự đo, không phải điểm ban tổ chức chấm.
