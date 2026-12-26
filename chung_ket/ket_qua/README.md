# Kết quả 11 file BTC

Làm slide thì lấy số ở [SO_LIEU_SLIDE.md](SO_LIEU_SLIDE.md). Mọi lượt đo, kể cả cách không ghép: [cac_luot_do](cac_luot_do/README.md).

Hai bộ số cùng một lõi (`4bd738b`): khổ gốc ở trang này, và kiểu test ẩn (khổ 1450 mm, bàn 8 m, 80 lớp) ở [gioi_han_1450_8m_80lop](gioi_han_1450_8m_80lop/README.md). Máy GitHub 4 nhân, khe 0, biên 0. Mọi kết quả đạt `app/check.py`.

**Hiệu suất gộp theo đề** (mục 7) là số xếp hạng: cộng diện tích chi tiết của cả 11 file, chia cho tổng diện tích vải của cả 11 file. Dài trung bình một sơ đồ: trung bình chiều dài các sơ đồ khác nhau trong kế hoạch của một file, rồi lấy trung bình các file.

## Khổ gốc trong file, không nhập giới hạn

| Chế độ | Thời gian | Số lần chạy | Hiệu suất gộp theo đề (%) | Trung bình 11 file (%) | Tổng vải 11 file (m) | Dài trung bình một sơ đồ (m) | Dài nhất (m) |
|---|---|---|---|---|---|---|---|
| Tự do | 1 phút | 2 | **88,08** | 88,74 | 6922,8 | 3,15 | 9,15 |
| Tự do | 5 phút | 1 | **88,97** | 89,54 | 6854,6 | 3,89 | 9,73 |
| Mỗi bộ một chiều | 1 phút | 2 | **87,69** | 88,39 | 6954,4 | 3,39 | 9,74 |
| Mỗi bộ một chiều | 5 phút | 1 | **88,47** | 89,10 | 6893,9 | 3,50 | 9,11 |
| Một chiều | 1 phút | 2 | **85,56** | 86,52 | 7129,8 | 3,62 | 9,96 |
| Một chiều | 5 phút | 1 | **86,11** | 87,04 | 7085,1 | 4,30 | 10,00 |

### Từng file, 5 phút, 1 lần chạy

Mỗi ô: hiệu suất (%) / tổng vải của đơn (m) / dài trung bình một sơ đồ (m).

| File | Tự do | Mỗi bộ một chiều | Một chiều |
|---|---|---|---|
| 228 | 87,16 / 688,0 / 3,91 | 85,98 / 697,4 / 3,31 | 82,12 / 730,2 / 4,48 |
| 232161 | 88,45 / 677,3 / 1,71 | 87,09 / 687,9 / 1,68 | 85,84 / 697,9 / 1,37 |
| 282626 | 91,07 / 660,3 / 4,27 | 91,25 / 659,0 / 3,40 | 89,44 / 672,3 / 5,72 |
| 44720 | 90,94 / 662,7 / 7,06 | 90,50 / 665,9 / 6,87 | 89,79 / 671,2 / 8,01 |
| 54304 | 89,70 / 666,5 / 2,14 | 88,89 / 672,6 / 2,08 | 88,52 / 675,4 / 2,02 |
| 9968 | 85,57 / 763,7 / 8,89 | 84,25 / 775,6 / 7,23 | 78,69 / 830,5 / 5,67 |
| IN51 | 90,36 / 668,6 / 3,66 | 90,32 / 669,0 / 2,32 | 87,61 / 689,6 / 2,96 |
| PPJ-QJM-002-100CT | 89,03 / 672,2 / 2,35 | 88,96 / 672,7 / 3,15 | 85,56 / 699,4 / 3,93 |
| V3207-BLUE | 86,00 / 698,2 / 2,57 | 86,59 / 693,4 / 2,14 | 84,19 / 713,3 / 3,49 |
| Z80252 | 91,49 / 657,7 / 1,51 | 91,03 / 661,0 / 1,62 | 90,36 / 666,0 / 3,08 |
| dev3-105-pcs | 95,18 / 39,4 / 4,71 | 95,18 / 39,4 / 4,71 | 95,38 / 39,3 / 6,55 |

## Các file

- `tu_do_300s/`, `moi_bo_300s/`, `mot_chieu_300s/`: file kết quả theo định dạng của đề, khổ gốc, 5 phút.
- `so_lieu.csv`: từng lượt chạy của mọi lần đo, kể cả bản cũ.
- `11-bo-btc-cho-trong.html`: mở bằng trình duyệt, vẽ từng sơ đồ của bản mỗi bộ một chiều, tô chỗ trống và nêu nguyên nhân.

Tự chạy lại: `python tools/solve.py data/228.json --time 300 --mode set_way --out ket_qua`. Mỗi lần chạy có thể lệch khoảng nửa điểm một file.
