# Kết quả 11 file BTC

Mã lõi `42be98d`, lượt GitHub 51921890146, seed 1. Cả 33 file kết quả đạt `app/check.py`.

- `moi_bo_300s/`, `tu_do_60s/`, `mot_chieu_60s/`: file kết quả theo định dạng của đề.
- `bang.csv`: hiệu suất, mét vải, số sơ đồ, số bàn trải của từng file.
- `11-bo-btc-cho-trong.html`: mở bằng trình duyệt, vẽ từng sơ đồ của bản 300 giây, tô chỗ trống và nêu nguyên nhân.

| File | Mỗi bộ một chiều, 300 giây | Tự do 0/180, 60 giây | Một chiều, 60 giây |
|---|---|---|---|
| 228 | 85,54 | 85,27 | 77,27 |
| 232161 | 87,38 | 87,46 | 84,80 |
| 282626 | 90,55 | 90,26 | 89,07 |
| 44720 | 89,59 | 89,49 | 89,19 |
| 54304 | 89,12 | 88,56 | 87,18 |
| 9968 | 85,24 | 83,74 | 76,70 |
| IN51 | 90,18 | 89,83 | 87,38 |
| PPJ-QJM-002-100CT | 88,59 | 88,00 | 84,96 |
| V3207-BLUE | 85,24 | 85,44 | 83,67 |
| Z80252 | 90,61 | 90,74 | 89,62 |
| dev3-105-pcs | 95,21 | 95,15 | 95,15 |
| **Trung bình 11 file** | 88,84 | 88,54 | 85,91 |

Tự chạy lại: `python tools/solve.py data/228.json --time 300 --mode set_way --out ket_qua` (chạy lại có thể lệch vài phần mười điểm).
