# Lõi hợp nhất: bộ lập kế hoạch của `ck/loi-giac-tu-do` + lõi giác của `ck/loi-tuki`

Cập nhật 26/12, nhánh `ck/loi-tuki-hop-nhat`, đã gộp `ck/loi-giac-tu-do` tới `dea3593`.

## Khác gì so với `ck/loi-giac-tu-do`
- `solver_cpp/`: lấy lõi giác của `ck/loi-tuki` (`0e19ffb`), giữ đủ các thay đổi của `42be98d` (bốn bản xếp hàng đầu, ép tiếp dùng hết giờ dư, gỡ chồng trước khi ép).
- `app/team.py`: thêm kế hoạch tập trung vào một hoặc hai sơ đồ dài. Đã **bật mặc định** (4 sơ đồ thử) sau lượt đo 60 giây; tắt bằng `--off focus`. Số đo ở mục "Kế hoạch tập trung".
- `solver_cpp/src/nfp.*`, `layout.*`: sắp lại bảng va chạm để mỗi phép thử đọc ít chỗ nhớ hơn. Kết quả giống hệt từng bit, nhanh hơn khoảng 9% (xem "Tốc độ lõi").
- `solver_cpp/README_SO_DO.md`: cách biên dịch và định dạng vào, ra của `nest so-do`.
- Không đổi mặc định nào khác. Kết quả trong `ket_qua/` là của `9c3ab93`.

## Cách chạy
Từ thư mục `chung_ket/`, sau `pip install -r requirements.txt` và `sh build.sh`:

    python tools/solve.py data/228.json --time 300 --mode set_way --out ra
    python tools/solve.py data/228.json --time 300 --mode free --out ra
    python tools/solve.py data/228.json --time 60 --off focus

## Số đo
11 file BTC, 300 giây, 4 luồng, 2 seed, cùng một máy, 278 lượt, 0 lượt không đạt. Hiệu suất gộp theo vải của 10 file (không tính `dev3-105-pcs`):

| Chế độ | `47ffd03` | `42be98d` | Hợp nhất | Hợp nhất `--loose-build` | Hợp nhất `TAP=4` |
|---|---|---|---|---|---|
| `free` | 87,97% | 88,51% | 88,56% | 88,80% | 88,80% |
| `set_way` | 87,73% | 88,21% | 88,18% | | 88,17% |
| `one_way` | 85,49% | 85,64% | 85,82% | | 85,84% |

Chênh ghép cặp theo file so với `42be98d` (điểm phần trăm ± sai số chuẩn):
- `free`: hợp nhất +0,04 ± 0,07; thêm `--loose-build` +0,28 ± 0,11; thêm `TAP=4` +0,28 ± 0,10.
- `set_way`: hợp nhất -0,03 ± 0,13.
- `one_way`: hợp nhất +0,16 ± 0,13.

Lõi giác riêng, cùng thời gian: ba lõi gần như ngang nhau.

### Xoay riêng từ lúc dựng (`--loose-build`, chỉ chế độ `free`)
Lượt đo thứ hai trên máy khác (300 giây, 4 luồng, 10 file, 115 lượt, 0 lượt không đạt), so với `42be98d`:
- `42be98d` thêm `--loose-build`: +0,22 ± 0,10.
- Hợp nhất thêm `--loose-build`: +0,24 ± 0,12.
- Hợp nhất thêm cả `--loose-build` và `TAP=4`: +0,12 ± 0,18.

Hai lượt đo cùng cho khoảng +0,24, vì vậy đề xuất dùng `--loose-build` ở `free`. 

Lượt `Do sang`, 4 file, 4 seed, 60 giây, ghép cặp cùng máy, so với bản nền cùng lượt, thêm cả cờ `--pha-hoc 2` của lõi (bản A ở `tuki/do-ba-huong`: khi kẹt thì kéo chi tiết khác vào quanh hốc trống lớn rồi gỡ lại):

| Lượt | Xoay riêng | Phá quanh hốc | Cả hai |
|---|---|---|---|
| 51946265309, không giới hạn | +0,25 ± 0,17 | +0,17 ± 0,19 | +0,15 ± 0,22; thêm bảng dùng chung +0,38 ± 0,19 |
| 51950999833, khổ 1450 mm, bàn 8 m, 80 lớp | +0,07 ± 0,16 | +0,03 ± 0,15 | +0,29 ± 0,19 |

Vì vậy cả hai **bật mặc định** ở `free` khi không ghim góc. Tắt xoay riêng để đo: `--off loose_build`. Hai chế độ còn lại không dùng: phá quanh hốc cộng bảng dùng chung ở `set_way` 0,00 ± 0,15 và ở `one_way` +0,08 ± 0,10.

### Kế hoạch tập trung (`focus`, trước là `TAP=4`)
| Thời gian | `free` | `set_way` | `one_way` |
|---|---|---|---|
| 60 giây, 4 file, 2 seed (GitHub Actions, lượt `Do sang` của `ccb86ff`) | +0,27 ± 0,25 | +0,37 ± 0,18 | +0,19 ± 0,26 |
| 300 giây, lượt đo 1, so với hợp nhất | +0,23 ± 0,07 | 0,00 ± 0,11 | +0,01 ± 0,17 |
| 300 giây, lượt đo 2, so với `42be98d` | -0,03 ± 0,16 | | |

Có xu hướng lợi khi ít thời gian (chưa vượt hai lần sai số ở `free` và `one_way`); ở 300 giây mức lợi của `free` không lặp lại. Không thấy hại rõ nên giữ bật.

### Tốc độ lõi
Cùng seed và cùng khối lượng việc, ba sơ đồ (`9968` `free` và `one_way`, `228` `set_way`), 4 luồng, chạy xen kẽ 3 lượt: thời gian CPU mỗi phép thử giảm, nhanh hơn 1,089 ± 0,025 lần, chiều dài và số phép thử giống hệt bản trước. Chưa đo mức lợi hiệu suất vải trên cả đơn. Trang nhớ lớn (huge page) không có lợi (0,967 ± 0,011).

### Dùng chung bảng va chạm giữa các lần giác (`7a96e4f`, nhánh `ck/loi-giac-bang-chung`)
- Phần giờ CPU của lõi dành cho dựng hoặc đọc bảng, cả đơn 60 giây, 4 luồng, mỗi đơn một lượt: `228` `free` 11,9% → 2,7%; `9968` `one_way` 11,7% → 2,7%; `44720` `set_way` 14,9% → 3,5%.
- Cùng khối lượng việc: kết quả giống hệt từng bit khi không dùng bảng, bảng trống và bảng có sẵn; cả khi 6 tiến trình ghi cùng lúc, tệp bị cụt, tệp rỗng, thư mục không có.
- Hiệu suất vải, lượt `Do sang` 51941137708 (4 file, 4 seed, 60 giây, ghép cặp, 96/96 đạt): `free` -0,22 ± 0,21, `set_way` +0,08 ± 0,09, `one_way` +0,19 ± 0,17, gộp +0,02 ± 0,09. Chưa thấy lợi rõ về vải.

## Chưa làm
1. Khi chỉ có một luồng và đặt 6 giây, ca kiểm `test_long_marker_loop_cannot_break_the_result[kẹt]` không kịp ra kế hoạch. `42be98d` cũng vậy; có 4 luồng thì đạt.
