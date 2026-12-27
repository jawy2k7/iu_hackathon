# Bàn giao: lõi giác sơ đồ

Cập nhật 26/12, nhánh `ck/loi-giac-tu-do`.

## Đã chốt
- Ba cách mới, bật sẵn, không cần tham số nào:
  - **Đổi cỡ rồi ép tiếp** (`app/breed.py`): đổi cỡ vài bộ trong sơ đồ khít nhất rồi ép, thay vì giác lại từ đầu.
  - **Ép sơ đồ ngắn bằng lõi so-do lúc CPU rảnh** (`_fill` trong `app/team.py`, `press` trong `app/plan.py`).
  - **Bốn bản xếp hàng đầu** rồi dồn giờ cho bản tốt nhất (`SA_DAU` trong `solver_cpp/src/hang.cpp`).
- Tắt từng cách để đo: `python tools/solve.py data/228.json --off breed,press,fill`, và biến môi trường `SA_DAU=1`.

- **Kế hoạch tập trung vào một hoặc hai sơ đồ dài** và **bảng va chạm sắp lại** từ `ck/loi-tuki-hop-nhat` (`9c3ab93`): xem `LOI_HOP_NHAT.md`.

- **Bảng va chạm dùng chung giữa các lần giác** (`33f423c`): +0,02 ± 0,09 điểm qua 48 cặp, giữ vì đỡ tính lặp.
- **Chế độ tự do: xoay riêng từ lúc dựng và phá quanh hốc lớn** (`4bd738b`): bật cả hai +0,29 ± 0,19 điểm qua 16 cặp với giới hạn khổ 1450, bàn 8 m, 80 lớp. Từng ý riêng lẻ chỉ +0,07 ± 0,16 và +0,03 ± 0,15.
- Sau khi lấy mã mới phải chạy lại `sh build.sh`, nếu không lõi cũ làm hiệu suất tụt 5 đến 8 điểm.

## Biên như khung tranh
`Settings.margin` (`--margin`) chừa đủ bốn cạnh: hai mép khổ vải và hai đầu sơ đồ. Trước đó chỉ chừa hai mép khổ vải.
- Tọa độ trong file kết quả và `Marker.length` đã gồm biên đầu. Chiều dài và hiệu suất tính theo mục 6 của đề (từ x = 0 đến điểm xa nhất của các chi tiết), nên không gồm biên cuối; báo cáo HTML ghi riêng số vải cho biên cuối.
- Bàn cắt phải chứa cả biên cuối: chiều dài sơ đồ + biên không quá chiều dài bàn.
- Web vẽ sơ đồ thì gọi `marker_svg(problem, marker, margin=st.margin)` để có khung; `proposed(plan, limits, st.margin)` trả chiều dài bàn đã gồm biên cuối.
- `check(..., margin=, gap=)` và `check_marker` báo lỗi `margin` khi chi tiết lấn biên, `gap` khi hai chi tiết sát quá khe.
- Đã thử 11 file BTC x 3 chế độ, 10 giây, biên 10 mm, khe 1 mm, bàn 8 m, 80 lớp: 33/33 hợp lệ, đo lại từ tọa độ thì cạnh nào cũng cách ít nhất 10 mm. Biên 0 thì kết quả không đổi.

## Số đo bản hiện tại (`4bd738b`)
Bản `0e13e58` ghép thêm phần nhiều size và khổ vải; đơn từ 6 size trở xuống vẫn chạy cách chọn sơ đồ cũ. Trên bản đó: 113 test đạt, 11 file x 3 chế độ, 10 giây, hợp lệ 33/33. Hiệu suất 1 và 5 phút chưa đo lại trên bản ghép.

Hiệu suất gộp theo mục 7 của đề (%), 11 file BTC, khe 0, biên 0, mọi lượt hợp lệ. Dùng số gộp này để chọn ý.

| Chế độ | Khổ gốc, 1 phút | Khổ gốc, 5 phút | Kiểu test ẩn, 1 phút | 2 phút | 5 phút | 10 phút |
|---|---|---|---|---|---|---|
| `free` | 88,08 | 88,97 | 88,12 | 88,46 | 88,93 | 89,06 |
| `set_way` | 87,69 | 88,47 | 87,58 | 87,84 | 88,15 | 88,74 |
| `one_way` | 85,56 | 86,11 | 85,53 | 85,69 | 86,22 | 86,42 |

Kiểu test ẩn: khổ 1450 mm, bàn 8 m, 80 lớp. Mức 1 phút chạy 2 lần, các mức khác 1 lần. Từng file: `ket_qua/README.md` và `ket_qua/gioi_han_1450_8m_80lop/README.md`.

Khổ vải lấy đúng từ `W` trong file. Web không được tự hạ khổ xuống 1450.

`dev3-105-pcs` tụt từ khoảng 95 xuống 84: chi tiết THANL cao 485,8 mm, ba hàng cần 1457,4 mm nên không vừa khổ 1450. Bỏ file này ra, trung bình 10 file còn lại gần như bằng lượt không giới hạn (tự do 88,99 so với 88,70, mỗi bộ một chiều 88,22 so với 88,48, một chiều 86,38 so với 86,10; mã lõi hai lượt khác nhau, 1 lần chạy).

## Số đo không giới hạn, mã `9c3ab93`
Lượt 51939855047, mã lõi `9c3ab93`: 11 file BTC, ba chế độ, 60 giây (2 seed) và 300 giây (1 seed), 99/99 hợp lệ. Trung bình 11 file:

| Chế độ | `42be98d`, 60 giây | `9c3ab93`, 60 giây | `9c3ab93`, 300 giây |
|---|---|---|---|
| `free` | 88,54 | 88,58 | 89,38 |
| `set_way` | 87,91 | 88,29 | 89,09 |
| `one_way` | 85,91 | 86,52 | 86,92 |

Từng file ở `ket_qua/README.md`. Hai cột đầu đo ở hai lượt khác nhau, chưa ghép cặp trên cùng máy.

## Số đo của `42be98d`
Lượt 51920483750 trên GitHub: 14 file `train/`, 3 seed, đặt 60 giây, so với `47ffd03`, 0 lỗi.

| Chế độ | Bản cũ | Bản mới | Chênh (điểm) | File tốt hơn |
|---|---|---|---|---|
| `set_way` | 87,164% | 87,527% | +0,361 | 11/14 |
| `free` | 87,470% | 88,257% | +0,767 | 14/14 |
| `one_way` | 84,813% | 85,437% | +0,632 | 13/14 |

Tắt từng cách ở `set_way`: bỏ đổi cỡ còn +0,232; bỏ ép ranh còn +0,300; bỏ bốn bản đầu là +0,477. Chênh giữa các dòng này nhỏ, chưa đủ để nói cách nào có hại.

Lượt 51921890146: 11 file BTC, mỗi file một máy GitHub, 0 lỗi. Hiệu suất (%), chế độ `set_way` trừ hai cột cuối. Cột 60 giây là trung bình 2 seed, các cột khác 1 seed.

| File | Cũ 60 s | Mới 60 s | Mới 300 s | Mét vải 300 s | Sơ đồ | Bàn trải | `free` 60 s | `one_way` 60 s |
|---|---|---|---|---|---|---|---|---|
| 228 | 83,89 | 84,08 | 85,54 | 701,0 | 4 | 5 | 85,27 | 77,27 |
| 232161 | 86,07 | 86,79 | 87,38 | 685,5 | 6 | 7 | 87,46 | 84,80 |
| 282626 | 89,61 | 89,90 | 90,55 | 664,1 | 4 | 4 | 90,26 | 89,07 |
| 44720 | 88,06 | 88,59 | 89,59 | 672,7 | 5 | 6 | 89,49 | 89,19 |
| 54304 | 87,66 | 87,98 | 89,12 | 670,8 | 4 | 5 | 88,56 | 87,18 |
| 9968 | 81,61 | 82,47 | 85,24 | 766,7 | 4 | 4 | 83,74 | 76,70 |
| IN51 | 88,59 | 89,69 | 90,18 | 670,0 | 5 | 6 | 89,83 | 87,38 |
| PPJ-QJM-002-100CT | 87,15 | 87,20 | 88,59 | 675,5 | 6 | 7 | 88,00 | 84,96 |
| V3207-BLUE | 84,63 | 85,11 | 85,24 | 704,5 | 4 | 7 | 85,44 | 83,67 |
| Z80252 | 89,92 | 90,10 | 90,61 | 664,1 | 5 | 8 | 90,74 | 89,62 |
| dev3-105-pcs | 95,15 | 95,15 | 95,21 | 39,4 | 3 | 3 | 95,15 | 95,15 |
| **Gộp theo mục 7 của đề** | 86,69 | 87,16 | 88,20 | 6914,3 | | | 87,86 | 84,80 |

Nên chạy 5 phút khi ra số nộp: +1,04 điểm so với 60 giây.

## Đã thử và bỏ
Bảng đủ của mọi lượt đo, kể cả cách không ghép: `ket_qua/cac_luot_do/README.md`. Số để làm slide: `ket_qua/SO_LIEU_SLIDE.md`.

- Chia giờ khác ở 300 giây, ghép cặp cùng máy, so với `4bd738b`. Lượt 51959869346 (4 file, 2 seed, khổ gốc) thấy cả ba cách đều dương nhẹ, nhưng lượt xác nhận 51967298813 (10 file, seed mới, kiểu test ẩn) không lặp lại, nên không ghép. Mã ở nhánh `ck/loi-giac-thu-them`.

| Cách | `free` | `set_way` | `one_way` |
|---|---|---|---|
| Thử 8 sơ đồ dài ở đầu thay vì 4, lượt đầu | +0,12 ± 0,12 | +0,38 ± 0,18 | +0,20 ± 0,15 |
| Như trên, lượt xác nhận | +0,15 ± 0,11 | -0,07 ± 0,16 | -0,03 ± 0,10 |
| 8 sơ đồ và chỉ ép tiếp, lượt xác nhận | +0,20 ± 0,17 | +0,05 ± 0,11 | -0,04 ± 0,14 |
| Thay lượt giác lại bằng sơ đồ mới, lượt đầu | +0,10 ± 0,15 | +0,16 ± 0,24 | +0,07 ± 0,08 |

- Bàn tự chọn dài nhất 8 m hoặc 6 m thay vì 10 m, khổ gốc, 300 giây (lượt 51963523011, 8 cặp mỗi ô): 8 m -0,16 ± 0,14 / +0,30 ± 0,23 / +0,06 ± 0,16; 6 m -0,18 ± 0,22 / +0,07 ± 0,19 / +0,05 ± 0,26 (`free` / `set_way` / `one_way`). Giữ 10 m.
- Xáo cỡ giữa các bộ của sơ đồ đã bão hòa rồi ép lại 16 giây: -0,31 điểm (9 sơ đồ), ép tiếp thẳng thì +0,06.
- Lượt 51938303040, 4 file BTC, 3 seed, 60 giây, ghép cặp cùng máy so với `9c3ab93`, 108/108 lượt đạt: sơ đồ dài không chia hết thì luyện cả đơn thay vì lặp khối (nhánh `ck/loi-giac-lap-du`), `free` -0,14 ± 0,22, `set_way` +0,02 ± 0,13, `one_way` -0,09 ± 0,12; `--loose-build` ở `free` +0,20 ± 0,16, dưới mốc 0,3 điểm nên để tắt.
- Lập kế hoạch theo họ sơ đồ (mỗi khuôn đi kèm một bản đổi cỡ): -0,09 ± 0,16, 6 cặp.
- Lượt 51908121944: 9 cách chỉnh (`--loose-build`, `--cycle`, ngưỡng đổi lõi...), tốt nhất +0,105 điểm, trong mức nhiễu.
- Lõi `ck/loi-tuki` (`0e19ffb`), 6 mã, 3 bộ mỗi sơ đồ, 8 giây, 1 luồng, chênh so với lõi này: `one_way` -0,07 (5 seed), `set_way` +0,05 (6 seed, không xếp hàng) và -0,55 (2 seed, tự chọn), `free` -0,73 (2 seed, không xếp hàng) và +0,04 (2 seed, tự chọn). Không ghép.
- Ép từng đoạn ở chế độ tự do (`--win 0.5`): -0,55 điểm (3 seed). Không bật.

## Nhờ kiểm
1. Vòng hợp lệ trên đúng commit này: 10 ca `kho/` và 11 file BTC, ba chế độ.
2. Đơn lớn đặt `--time 60` có khi chạy tới 62 đến 63 giây. Nếu nơi chấm cắt cứng thời gian thì đặt thấp hơn vài giây.
3. Lượt có ghim góc (`--pin`) và khóa vị trí chưa được đo riêng với ba cách mới.
