# Kết quả 11 file BTC

Có hai bộ số: bộ không giới hạn ở trang này, và bộ theo ràng buộc khổ 1450 mm, bàn 8 m, 80 lớp ở [gioi_han_1450_8m_80lop](gioi_han_1450_8m_80lop/README.md). `so_lieu.csv` ghi từng lượt chạy của cả hai bộ.

Mã lõi `9c3ab93`, lượt GitHub 51939855047, seed 1, 300 giây mỗi file, máy 4 nhân. Cả 33 file kết quả đạt `app/check.py`.

- `moi_bo_300s/`, `tu_do_300s/`, `mot_chieu_300s/`: file kết quả theo định dạng của đề.
- `bang.csv`: hiệu suất, mét vải, số sơ đồ, số bàn trải của từng file.
- `11-bo-btc-cho-trong.html`: mở bằng trình duyệt, vẽ từng sơ đồ của bản mỗi bộ một chiều, tô chỗ trống và nêu nguyên nhân.

| File | Mỗi bộ một chiều | Tự do 0/180 | Một chiều |
|---|---|---|---|
| 228 | 85,50 | 86,43 | 81,45 |
| 232161 | 87,47 | 87,89 | 86,04 |
| 282626 | 90,63 | 91,07 | 89,23 |
| 44720 | 91,06 | 90,55 | 89,99 |
| 54304 | 88,42 | 88,76 | 89,33 |
| 9968 | 84,85 | 84,78 | 78,31 |
| IN51 | 90,58 | 90,22 | 86,84 |
| PPJ-QJM-002-100CT | 89,00 | 88,44 | 85,18 |
| V3207-BLUE | 86,47 | 87,68 | 84,28 |
| Z80252 | 90,83 | 91,16 | 90,32 |
| dev3-105-pcs | 95,18 | 96,18 | 95,15 |
| **Gộp theo đề (mục 7)** | 88,46 | 88,69 | 85,98 |
| **Trung bình 11 file** | 89,09 | 89,38 | 86,92 |

Ở 60 giây (trung bình 2 seed), trung bình 11 file: mỗi bộ một chiều 88,29, tự do 88,58, một chiều 86,52.

Tự chạy lại: `python tools/solve.py data/228.json --time 300 --mode set_way --out ket_qua` (chạy lại có thể lệch vài phần mười điểm).
