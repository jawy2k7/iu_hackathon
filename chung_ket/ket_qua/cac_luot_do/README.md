# Mọi lượt đo ngày 26/12

Trang này ghi đủ các lượt đo của lõi giác, **kể cả những cách không ghép**. Số lấy thẳng từ log của máy GitHub (4 nhân), khe 0, biên 0. Số để đưa lên slide nằm ở [SO_LIEU_SLIDE.md](../SO_LIEU_SLIDE.md).

**Cách đọc.** Trong một lượt, các cách cùng file, cùng seed, cùng chế độ chạy trên cùng một máy rồi trừ nhau, nên cột "Chênh" đáng tin hơn cột hiệu suất. Dấu ± là sai số chuẩn của trung bình các chênh lệch. Cột "Hiệu suất TB" là trung bình đơn giản các lượt chạy, **không phải** hiệu suất gộp theo đề, và mỗi lượt dùng bộ file khác nhau nên không so được giữa các lượt.

| File | Nội dung | Số lượt chạy |
|---|---|---|
| [../so_lieu.csv](../so_lieu.csv) | Cả 11 file BTC, từng lượt chạy | 495 |
| [sang_btc.csv](sang_btc.csv) | Sàng ý trên 4 hoặc 10 file BTC | 814 |
| [file_luyen.csv](file_luyen.csv) | 14 file luyện trong `train/` | 1204 |
| [nhieu_size.csv](nhieu_size.csv) | 18 đơn nhiều size, nhiều khổ (dữ liệu tự tạo) | 108 |
| [kiet_ghep_cap.csv](kiet_ghep_cap.csv) | Hai lượt đo của Kiệt (tuki2k7) | 281 |

Cả 2902 lượt chạy đều đạt bộ kiểm của đội. Cột `ma` là commit của mã được đo, `tham_so` là tham số thêm vào `tools/solve.py`.

## 1. Bản viết lại, thời gian chạy, chiều dài bàn

Lượt [51903273120](https://github.com/jawy2k7/iu_hackathon/actions/runs/51903273120). Mã `fa14822`, 14 file luyện, 60 giây trừ dòng ghi khác.

| Chế độ | Cách | Hiệu suất TB (%) | Chênh so với gốc (điểm) | Số cặp | Kết luận |
|---|---|---|---|---|---|
| Mỗi bộ, bản viết lại | bản cũ `8378b90`, 66 giây | 87,23 | gốc | 42 |  |
| Mỗi bộ, bản viết lại | bản viết lại | 87,37 | +0,14 ± 0,09 | 42 |  |
| Mỗi bộ, bản viết lại | bản viết lại, không dùng học máy | 87,29 | +0,06 ± 0,10 | 42 |  |
| Tự do | giác kiểu mỗi bộ một chiều | 87,28 | gốc | 28 |  |
| Tự do | bản trước `08ef4cf` | 87,35 | +0,07 ± 0,09 | 28 |  |
| Tự do | bản mới | 87,50 | +0,22 ± 0,12 | 28 |  |
| Tự do | bản mới, thêm giờ cho lõi nester | 87,38 | +0,10 ± 0,11 | 28 |  |
| Mỗi bộ, thời gian | 1 phút | 87,36 | gốc | 14 |  |
| Mỗi bộ, thời gian | 2 phút | 87,76 | +0,40 ± 0,15 | 14 | Chạy lâu hơn thì khít hơn |
| Mỗi bộ, thời gian | 5 phút | 88,28 | +0,92 ± 0,12 | 14 | Chạy lâu hơn thì khít hơn |
| Một chiều, chiều dài bàn | bàn 10 m | 84,99 | gốc | 14 |  |
| Một chiều, chiều dài bàn | bàn 15 m | 85,04 | +0,06 ± 0,16 | 14 |  |
| Một chiều, chiều dài bàn | bàn 20 m | 85,30 | +0,31 ± 0,30 | 14 | Chưa rõ, đo lại ở lượt 2 |

## 2. Chín cách chỉnh tham số

Lượt [51908121944](https://github.com/jawy2k7/iu_hackathon/actions/runs/51908121944). Mã `47ffd03`, 14 file luyện, 3 seed, 60 giây. **Không ghép cách nào.**

| Chế độ | Cách | Hiệu suất TB (%) | Chênh so với gốc (điểm) | Số cặp | Kết luận |
|---|---|---|---|---|---|
| Tự do | bản nền | 87,64 | gốc | 42 |  |
| Tự do | thêm bước xoay riêng từng chi tiết | 87,73 | +0,09 ± 0,08 | 42 |  |
| Tự do | mở đầu bằng sơ đồ ngắn trộn | 87,55 | -0,09 ± 0,10 | 42 |  |
| Tự do | cả hai cách của chế độ đó | 87,58 | -0,05 ± 0,09 | 42 |  |
| Mỗi bộ một chiều | bản nền | 87,36 | gốc | 42 |  |
| Mỗi bộ một chiều | bàn 20 m | 87,18 | -0,18 ± 0,12 | 42 |  |
| Mỗi bộ một chiều | bớt giờ cho sơ đồ ngắn | 87,42 | +0,06 ± 0,10 | 42 |  |
| Mỗi bộ một chiều | dựng hai lần rồi ép | 87,47 | +0,11 ± 0,10 | 42 |  |
| Một chiều | bản nền | 85,20 | gốc | 42 |  |
| Một chiều | cho hai lõi thi đấu | 85,02 | -0,19 ± 0,13 | 42 |  |
| Một chiều | bàn 20 m | 85,12 | -0,08 ± 0,13 | 42 |  |
| Một chiều | cả hai cách của chế độ đó | 85,15 | -0,06 ± 0,11 | 42 |  |

## 3. Ba cách mới của lõi giác

Lượt [51920483750](https://github.com/jawy2k7/iu_hackathon/actions/runs/51920483750). Mã `32a8db1` so với `47ffd03`, 14 file luyện, 3 seed, 60 giây. Các dòng "bỏ" chênh nhau ít, chưa đủ để nói cách nào trong ba cách có hại hay có lợi riêng.

| Chế độ | Cách | Hiệu suất TB (%) | Chênh so với gốc (điểm) | Số cặp | Kết luận |
|---|---|---|---|---|---|
| Tự do | bản cũ `47ffd03` | 87,55 | gốc | 42 |  |
| Tự do | bật cả ba | 88,32 | +0,77 ± 0,11 | 42 | **Đã ghép** |
| Mỗi bộ một chiều | bản cũ `47ffd03` | 87,25 | gốc | 42 |  |
| Mỗi bộ một chiều | bật cả ba | 87,61 | +0,36 ± 0,11 | 42 | **Đã ghép** |
| Mỗi bộ một chiều | bỏ đổi cỡ rồi ép | 87,48 | +0,23 ± 0,10 | 42 | Tắt thử một cách |
| Mỗi bộ một chiều | bỏ ép lúc máy rảnh | 87,55 | +0,30 ± 0,08 | 42 | Tắt thử một cách |
| Mỗi bộ một chiều | bỏ dựng bốn bản đầu | 87,72 | +0,48 ± 0,09 | 42 | Tắt thử một cách |
| Một chiều | bản cũ `47ffd03` | 85,05 | gốc | 42 |  |
| Một chiều | bật cả ba | 85,68 | +0,63 ± 0,16 | 42 | **Đã ghép** |

## 4. Bản ghép với Kiệt và dồn giờ vào sơ đồ dài

Lượt [51930211187](https://github.com/jawy2k7/iu_hackathon/actions/runs/51930211187). Mã `ccb86ff`, gốc là `9182c2d`, 4 file BTC (228, 9968, 44720, IN51), 2 seed, 60 giây, khổ gốc.

| Chế độ | Cách | Hiệu suất TB (%) | Chênh so với gốc (điểm) | Số cặp | Kết luận |
|---|---|---|---|---|---|
| Tự do | bản trước khi ghép | 86,95 | gốc | 8 |  |
| Tự do | bản ghép, chưa dồn giờ | 87,30 | +0,35 ± 0,24 | 8 |  |
| Tự do | thêm xoay riêng từ lúc dựng | 87,39 | +0,44 ± 0,29 | 8 |  |
| Tự do | dồn giờ vào sơ đồ dài | 87,57 | +0,62 ± 0,20 | 8 | **Đã ghép** |
| Tự do | dồn giờ và xoay riêng | 87,55 | +0,60 ± 0,26 | 8 |  |
| Tự do | dồn giờ lâu hơn và xoay riêng | 87,51 | +0,56 ± 0,30 | 8 |  |
| Mỗi bộ một chiều | bản trước khi ghép | 86,79 | gốc | 8 |  |
| Mỗi bộ một chiều | bản ghép, chưa dồn giờ | 86,72 | -0,08 ± 0,31 | 8 |  |
| Mỗi bộ một chiều | dồn giờ vào sơ đồ dài | 87,09 | +0,30 ± 0,29 | 8 | **Đã ghép** |
| Mỗi bộ một chiều | dồn giờ lâu hơn | 86,69 | -0,10 ± 0,28 | 8 |  |
| Một chiều | bản trước khi ghép | 83,26 | gốc | 8 |  |
| Một chiều | bản ghép, chưa dồn giờ | 83,77 | +0,52 ± 0,38 | 8 |  |
| Một chiều | dồn giờ vào sơ đồ dài | 83,96 | +0,70 ± 0,36 | 8 | **Đã ghép** |
| Một chiều | dồn giờ lâu hơn | 83,80 | +0,54 ± 0,41 | 8 |  |

## 5. Bỏ lặp khối ở sơ đồ dài

Lượt [51938303040](https://github.com/jawy2k7/iu_hackathon/actions/runs/51938303040). Mã `55204a9`, 4 file BTC (228, 9968, 44720, IN51), 3 seed, 60 giây, khổ gốc. **Không ghép.**

| Chế độ | Cách | Hiệu suất TB (%) | Chênh so với gốc (điểm) | Số cặp | Kết luận |
|---|---|---|---|---|---|
| Tự do | bản nền | 87,62 | gốc | 12 |  |
| Tự do | không lặp khối | 87,48 | -0,14 ± 0,22 | 12 |  |
| Tự do | xoay riêng từ lúc dựng | 87,83 | +0,20 ± 0,16 | 12 |  |
| Mỗi bộ một chiều | bản nền | 87,04 | gốc | 12 |  |
| Mỗi bộ một chiều | không lặp khối | 87,05 | +0,02 ± 0,13 | 12 |  |
| Mỗi bộ một chiều | không lặp khối, xếp hàng phần dư | 87,11 | +0,07 ± 0,13 | 12 |  |
| Một chiều | bản nền | 84,04 | gốc | 12 |  |
| Một chiều | không lặp khối | 83,95 | -0,09 ± 0,12 | 12 |  |
| Một chiều | không lặp khối, xếp hàng phần dư | 83,86 | -0,18 ± 0,12 | 12 |  |

## 6. Bảng va chạm dùng chung

Lượt [51941137708](https://github.com/jawy2k7/iu_hackathon/actions/runs/51941137708). Mã `7a96e4f`, gốc là `e326a56`, 4 file BTC (228, 9968, 44720, IN51), 4 seed, 60 giây, khổ gốc.

| Chế độ | Cách | Hiệu suất TB (%) | Chênh so với gốc (điểm) | Số cặp | Kết luận |
|---|---|---|---|---|---|
| Tự do | bản nền | 87,80 | gốc | 16 |  |
| Tự do | bảng dùng chung | 87,58 | -0,22 ± 0,21 | 16 | Hiệu suất không đổi rõ; ghép bản của Kiệt vì đỡ tính lặp |
| Mỗi bộ một chiều | bản nền | 86,98 | gốc | 16 |  |
| Mỗi bộ một chiều | bảng dùng chung | 87,06 | +0,08 ± 0,09 | 16 | Hiệu suất không đổi rõ; ghép bản của Kiệt vì đỡ tính lặp |
| Một chiều | bản nền | 83,75 | gốc | 16 |  |
| Một chiều | bảng dùng chung | 83,94 | +0,19 ± 0,17 | 16 | Hiệu suất không đổi rõ; ghép bản của Kiệt vì đỡ tính lặp |

## 7. Cộng dồn các ý nhỏ, khổ gốc

Lượt [51946265309](https://github.com/jawy2k7/iu_hackathon/actions/runs/51946265309). Mã `748a916`, 4 file BTC (228, 9968, 44720, IN51), 4 seed, 60 giây.

| Chế độ | Cách | Hiệu suất TB (%) | Chênh so với gốc (điểm) | Số cặp | Kết luận |
|---|---|---|---|---|---|
| Tự do | bản nền | 87,59 | gốc | 16 |  |
| Tự do | phá quanh hốc lớn | 87,76 | +0,17 ± 0,19 | 16 |  |
| Tự do | xoay riêng từ lúc dựng | 87,84 | +0,25 ± 0,17 | 16 |  |
| Tự do | phá quanh hốc và xoay riêng | 87,74 | +0,15 ± 0,22 | 16 |  |
| Tự do | cả ba | 87,97 | +0,38 ± 0,19 | 16 | **Đã ghép ở tự do**, sau lượt 8 |
| Mỗi bộ một chiều | bản nền | 87,01 | gốc | 16 |  |
| Mỗi bộ một chiều | phá quanh hốc, bảng dùng chung | 87,01 | +0,00 ± 0,15 | 16 |  |
| Một chiều | bản nền | 83,88 | gốc | 16 |  |
| Một chiều | phá quanh hốc lớn | 83,90 | +0,02 ± 0,10 | 16 |  |
| Một chiều | bảng dùng chung | 83,93 | +0,06 ± 0,11 | 16 |  |
| Một chiều | phá quanh hốc, bảng dùng chung | 83,96 | +0,08 ± 0,10 | 16 |  |

## 8. Cộng dồn các ý nhỏ, kiểu test ẩn

Lượt [51950999833](https://github.com/jawy2k7/iu_hackathon/actions/runs/51950999833). Mã `e1da77a`, 4 file BTC (228, 9968, 44720, IN51), 4 seed, 60 giây, khổ 1450 mm, bàn 8 m, 80 lớp.

| Chế độ | Cách | Hiệu suất TB (%) | Chênh so với gốc (điểm) | Số cặp | Kết luận |
|---|---|---|---|---|---|
| Tự do | bản nền | 87,63 | gốc | 16 |  |
| Tự do | phá quanh hốc lớn | 87,66 | +0,03 ± 0,15 | 16 |  |
| Tự do | xoay riêng từ lúc dựng | 87,70 | +0,07 ± 0,16 | 16 |  |
| Tự do | phá quanh hốc và xoay riêng | 87,93 | +0,29 ± 0,19 | 16 | **Đã ghép ở tự do** |

## 9. Ba cách chia giờ, lượt đầu

Lượt [51959869346](https://github.com/jawy2k7/iu_hackathon/actions/runs/51959869346). Mã `5817529`, 4 file BTC (228, 9968, 44720, IN51), 2 seed, 5 phút, khổ gốc.

| Chế độ | Cách | Hiệu suất TB (%) | Chênh so với gốc (điểm) | Số cặp | Kết luận |
|---|---|---|---|---|---|
| Tự do | bản nền | 88,36 | gốc | 8 |  |
| Tự do | thử 8 sơ đồ dài ở đầu thay vì 4 | 88,48 | +0,12 ± 0,12 | 8 | Đo xác nhận ở lượt 11 |
| Tự do | thay lượt giác lại bằng sơ đồ mới | 88,46 | +0,10 ± 0,15 | 8 |  |
| Tự do | chỉ ép tiếp, không giác lại | 88,60 | +0,23 ± 0,21 | 8 | Đo xác nhận ở lượt 11, gộp với cách trên |
| Mỗi bộ một chiều | bản nền | 87,60 | gốc | 8 |  |
| Mỗi bộ một chiều | thử 8 sơ đồ dài ở đầu thay vì 4 | 87,98 | +0,38 ± 0,18 | 8 | Đo xác nhận ở lượt 11 |
| Mỗi bộ một chiều | thay lượt giác lại bằng sơ đồ mới | 87,76 | +0,16 ± 0,24 | 8 |  |
| Mỗi bộ một chiều | chỉ ép tiếp, không giác lại | 87,81 | +0,21 ± 0,25 | 8 | Đo xác nhận ở lượt 11, gộp với cách trên |
| Một chiều | bản nền | 84,30 | gốc | 8 |  |
| Một chiều | thử 8 sơ đồ dài ở đầu thay vì 4 | 84,50 | +0,20 ± 0,15 | 8 | Đo xác nhận ở lượt 11 |
| Một chiều | thay lượt giác lại bằng sơ đồ mới | 84,37 | +0,07 ± 0,08 | 8 |  |
| Một chiều | chỉ ép tiếp, không giác lại | 84,39 | +0,09 ± 0,09 | 8 | Đo xác nhận ở lượt 11, gộp với cách trên |

## 10. Chiều dài bàn tự chọn

Lượt [51963523011](https://github.com/jawy2k7/iu_hackathon/actions/runs/51963523011). Mã `e1676d6`, 4 file BTC (228, 9968, 44720, IN51), 2 seed, 5 phút, khổ gốc. **Giữ 10 m.**

| Chế độ | Cách | Hiệu suất TB (%) | Chênh so với gốc (điểm) | Số cặp | Kết luận |
|---|---|---|---|---|---|
| Tự do | tối đa 10 m | 88,84 | gốc | 8 |  |
| Tự do | tối đa 8 m | 88,68 | -0,16 ± 0,14 | 8 |  |
| Tự do | tối đa 6 m | 88,66 | -0,18 ± 0,22 | 8 |  |
| Mỗi bộ một chiều | tối đa 10 m | 87,69 | gốc | 8 |  |
| Mỗi bộ một chiều | tối đa 8 m | 87,99 | +0,30 ± 0,23 | 8 |  |
| Mỗi bộ một chiều | tối đa 6 m | 87,76 | +0,07 ± 0,19 | 8 |  |
| Một chiều | tối đa 10 m | 84,24 | gốc | 8 |  |
| Một chiều | tối đa 8 m | 84,30 | +0,06 ± 0,16 | 8 |  |
| Một chiều | tối đa 6 m | 84,30 | +0,05 ± 0,26 | 8 |  |

## 11. Ba cách chia giờ, lượt xác nhận

Lượt [51967298813](https://github.com/jawy2k7/iu_hackathon/actions/runs/51967298813). Mã `a32e29f`, 10 file BTC (không có dev3-105-pcs), 1 seed mới, 5 phút, khổ 1450 mm, bàn 8 m, 80 lớp. Phần lợi ở lượt 9 không lặp lại rõ. **Không ghép.**

| Chế độ | Cách | Hiệu suất TB (%) | Chênh so với gốc (điểm) | Số cặp | Kết luận |
|---|---|---|---|---|---|
| Tự do | bản nền | 88,97 | gốc | 10 |  |
| Tự do | thử 8 sơ đồ dài ở đầu thay vì 4 | 89,12 | +0,15 ± 0,11 | 10 |  |
| Tự do | thử 8 sơ đồ dài, sau đó chỉ ép tiếp | 89,17 | +0,20 ± 0,17 | 10 |  |
| Mỗi bộ một chiều | bản nền | 88,46 | gốc | 10 |  |
| Mỗi bộ một chiều | thử 8 sơ đồ dài ở đầu thay vì 4 | 88,39 | -0,07 ± 0,16 | 10 |  |
| Mỗi bộ một chiều | thử 8 sơ đồ dài, sau đó chỉ ép tiếp | 88,51 | +0,05 ± 0,11 | 10 |  |
| Một chiều | bản nền | 86,31 | gốc | 10 |  |
| Một chiều | thử 8 sơ đồ dài ở đầu thay vì 4 | 86,28 | -0,03 ± 0,10 | 10 |  |
| Một chiều | thử 8 sơ đồ dài, sau đó chỉ ép tiếp | 86,28 | -0,04 ± 0,14 | 10 |  |

## 12. Ba hướng của Kiệt

Lượt [51940278407](https://github.com/jawy2k7/iu_hackathon/actions/runs/51940278407). Mã `2fde5af`, 10 file BTC, tối đa 2 seed, 2 phút, khổ gốc. Kiệt dừng lượt này giữa chừng nên một số cặp thiếu.

| Chế độ | Cách | Hiệu suất TB (%) | Chênh so với gốc (điểm) | Số cặp | Kết luận |
|---|---|---|---|---|---|
| Tự do | bản nền | 88,51 | gốc | 20 |  |
| Tự do | phá quanh hốc lớn | 88,72 | +0,21 ± 0,09 | 20 | **Đã ghép ở tự do**, sau lượt 8 |
| Tự do | dồn giờ từ khám phá sang ép kỹ kế hoạch tốt nhất | 88,42 | -0,09 ± 0,08 | 20 |  |
| Tự do | nhấc chi tiết nhỏ, gỡ khung chi tiết lớn rồi thả lại | 88,52 | +0,01 ± 0,11 | 20 |  |
| Mỗi bộ một chiều | bản nền | 87,67 | gốc | 16 |  |
| Mỗi bộ một chiều | phá quanh hốc lớn | 87,62 | -0,15 ± 0,15 | 14 |  |
| Mỗi bộ một chiều | dồn giờ từ khám phá sang ép kỹ kế hoạch tốt nhất | 87,77 | +0,05 ± 0,19 | 15 |  |
| Mỗi bộ một chiều | nhấc chi tiết nhỏ, gỡ khung chi tiết lớn rồi thả lại | 87,43 | -0,07 ± 0,11 | 14 |  |

## 13. Đua loại dần nhiều sơ đồ dài, của Kiệt

Lượt [51961940771](https://github.com/jawy2k7/iu_hackathon/actions/runs/51961940771). Mã `9643de8`, 10 file BTC, tối đa 2 seed, 2 phút, khổ gốc. Kiệt dừng lượt này giữa chừng, chế độ một chiều mới có 5 cặp. **Không ghép.**

| Chế độ | Cách | Hiệu suất TB (%) | Chênh so với gốc (điểm) | Số cặp | Kết luận |
|---|---|---|---|---|---|
| Tự do | bản nền | 88,73 | gốc | 20 |  |
| Tự do | bớt giờ sơ đồ ngắn (`--share 0.10,0.25`) | 88,48 | -0,25 ± 0,12 | 20 |  |
| Tự do | đua loại dần (`--race`) | 88,53 | -0,20 ± 0,12 | 20 |  |
| Mỗi bộ một chiều | bản nền | 88,15 | gốc | 20 |  |
| Mỗi bộ một chiều | bớt giờ sơ đồ ngắn (`--share 0.10,0.25`) | 87,91 | -0,24 ± 0,09 | 20 |  |
| Mỗi bộ một chiều | đua loại dần (`--race`) | 88,10 | -0,05 ± 0,13 | 20 |  |
| Một chiều | bản nền | 82,61 | gốc | 6 |  |
| Một chiều | bớt giờ sơ đồ ngắn (`--share 0.10,0.25`) | 82,65 | +0,00 ± 0,17 | 5 |  |
| Một chiều | đua loại dần (`--race`) | 81,34 | +0,15 ± 0,31 | 5 |  |

## 14. Đơn nhiều size, nhiều khổ vải

Lượt [51970563285](https://github.com/jawy2k7/iu_hackathon/actions/runs/51970563285). Mã `0e13e58` so với `2fa4b4d`, 18 đơn, 3 chế độ, 1 lần chạy, 60 giây. **Dữ liệu tự tạo**: co giãn rập của file BTC bằng `bench/nhieu_co.py`, không phải đơn thật của xưởng. Bản mới **đã ghép**.

Mỗi ô: hiệu suất bản mới (%) và chênh so với bản cũ (điểm).

| Rập gốc | Size | Khổ (mm) | Tự do | Mỗi bộ một chiều | Một chiều |
|---|---|---|---|---|---|
| 228 | 12 size | 1650 | 85,75 (+0,75) | 84,73 (+0,35) | 81,00 (+0,49) |
| 228 | 16 size | 1450 | 85,48 (+1,95) | 84,84 (+1,42) | 81,28 (+1,88) |
| 228 | XS, S, M, L, XL, XXL, 3XL | 1500 | 85,41 (+0,12) | 84,94 (+0,45) | 81,53 (-0,14) |
| 228 | XXS, XS, S, M, L, XL, XXL, 3XL, 4XL, 5XL | 1422,4 | 84,64 (-0,77) | 85,27 (+0,32) | 81,62 (+1,51) |
| 282626 | 12 size | 1390 | 89,90 (+0,00) | 90,10 (-0,29) | 88,35 (-0,23) |
| 44720 | 12 size | 1500 | 89,30 (+0,30) | 89,65 (+0,15) | 89,40 (+0,38) |
| 44720 | 16 size | 1422,4 | 88,28 (+2,13) | 88,72 (+1,68) | 88,65 (+1,53) |
| 44720 | XS, S, M, L, XL, 2XL, 3XL | 1450 | 89,71 (+0,42) | 89,11 (-0,47) | 88,99 (+0,34) |
| 44720 | XXS, XS, S, M, L, XL, XXL, 3XL, 4XL, 5XL | 1830 | 89,68 (+0,59) | 89,08 (+0,16) | 88,80 (-0,41) |
| 54304 | 10 size | 1900 | 88,39 (-0,20) | 87,81 (+0,08) | 86,77 (+0,07) |
| IN51 | 11 size | 1700 | 89,33 (+0,10) | 89,33 (+0,74) | 86,91 (+0,06) |
| IN51 | 2T, 3T, 4T, 5T, 6Y, 7Y, 8Y, 10Y | 1500 | 89,65 (-0,55) | 90,72 (+0,83) | 86,73 (-0,12) |
| V3207-BLUE | 0, 2, 4, 6, 8, 10, 12 | 1650 | 86,08 (-0,39) | 85,30 (-0,16) | 83,77 (+0,61) |
| V3207-BLUE | 00, 0, 2, 4, 6, 8, 10, 12, 14, 16 | 1500 | 86,07 (-0,05) | 85,68 (-0,69) | 83,06 (-0,55) |
| V3207-BLUE | 12 size | 1450 | 84,94 (-0,02) | 84,89 (-0,40) | 83,42 (+0,28) |
| V3207-BLUE | 16 size | 2200 | 84,43 (+2,17) | 83,45 (+1,42) | 81,75 (+1,28) |
| Z80252 | 14 size | 1600 | 89,62 (+0,54) | 89,15 (+0,80) | 88,31 (+0,28) |
| Z80252 | 9 size | 1450 | 90,22 (+0,00) | 89,45 (-0,07) | 89,46 (+0,49) |
| **Trung bình 18 đơn** | | | 87,61 (+0,39 ± 0,20) | 87,35 (+0,35 ± 0,16) | 85,54 (+0,43 ± 0,16) |

## Các lượt đo cả 11 file BTC

Hiệu suất gộp theo đề (%). Các dòng khác lượt chạy trên máy khác nhau. Từng file có trong `so_lieu.csv`.

| Lượt | Mã | Cách chạy | Khổ | Thời gian | Số lần chạy | Gộp theo đề | Trung bình 11 file | Tổng vải (m) |
|---|---|---|---|---|---|---|---|---|
| [51921890146](https://github.com/jawy2k7/iu_hackathon/actions/runs/51921890146) | `47ffd03` | Mỗi bộ một chiều, bản cũ | gốc | 1 phút | 2 | 86,69 | 87,48 | 7035,9 |
| [51921890146](https://github.com/jawy2k7/iu_hackathon/actions/runs/51921890146) | `42be98d` | Mỗi bộ một chiều | gốc | 1 phút | 2 | 87,16 | 87,91 | 6997,4 |
| [51921890146](https://github.com/jawy2k7/iu_hackathon/actions/runs/51921890146) | `42be98d` | Mỗi bộ một chiều | gốc | 5 phút | 1 | 88,20 | 88,84 | 6914,3 |
| [51921890146](https://github.com/jawy2k7/iu_hackathon/actions/runs/51921890146) | `42be98d` | Tự do | gốc | 1 phút | 1 | 87,86 | 88,54 | 6941,2 |
| [51921890146](https://github.com/jawy2k7/iu_hackathon/actions/runs/51921890146) | `42be98d` | Một chiều | gốc | 1 phút | 1 | 84,80 | 85,91 | 7195,4 |
| [51939855047](https://github.com/jawy2k7/iu_hackathon/actions/runs/51939855047) | `9c3ab93` | Tự do | gốc | 1 phút | 2 | 87,90 | 88,57 | 6938,3 |
| [51939855047](https://github.com/jawy2k7/iu_hackathon/actions/runs/51939855047) | `9c3ab93` | Mỗi bộ một chiều | gốc | 1 phút | 2 | 87,58 | 88,29 | 6963,1 |
| [51939855047](https://github.com/jawy2k7/iu_hackathon/actions/runs/51939855047) | `9c3ab93` | Một chiều | gốc | 1 phút | 2 | 85,56 | 86,52 | 7130,9 |
| [51939855047](https://github.com/jawy2k7/iu_hackathon/actions/runs/51939855047) | `9c3ab93` | Tự do | gốc | 5 phút | 1 | 88,69 | 89,38 | 6875,9 |
| [51939855047](https://github.com/jawy2k7/iu_hackathon/actions/runs/51939855047) | `9c3ab93` | Mỗi bộ một chiều | gốc | 5 phút | 1 | 88,46 | 89,09 | 6893,7 |
| [51939855047](https://github.com/jawy2k7/iu_hackathon/actions/runs/51939855047) | `9c3ab93` | Một chiều | gốc | 5 phút | 1 | 85,98 | 86,92 | 7096,2 |
| [51950707563](https://github.com/jawy2k7/iu_hackathon/actions/runs/51950707563) | `cc644f4` | Tự do | kiểu test ẩn | 1 phút | 2 | 87,95 | 87,68 | 7146,5 |
| [51950707563](https://github.com/jawy2k7/iu_hackathon/actions/runs/51950707563) | `cc644f4` | Tự do, bật xoay riêng và phá quanh hốc | kiểu test ẩn | 1 phút | 2 | 88,29 | 87,99 | 7118,2 |
| [51950707563](https://github.com/jawy2k7/iu_hackathon/actions/runs/51950707563) | `cc644f4` | Mỗi bộ một chiều | kiểu test ẩn | 1 phút | 2 | 87,58 | 87,35 | 7176,2 |
| [51950707563](https://github.com/jawy2k7/iu_hackathon/actions/runs/51950707563) | `cc644f4` | Một chiều | kiểu test ẩn | 1 phút | 2 | 85,53 | 85,51 | 7350,4 |
| [51950707563](https://github.com/jawy2k7/iu_hackathon/actions/runs/51950707563) | `cc644f4` | Tự do | kiểu test ẩn | 5 phút | 1 | 88,62 | 88,29 | 7092,4 |
| [51950707563](https://github.com/jawy2k7/iu_hackathon/actions/runs/51950707563) | `cc644f4` | Mỗi bộ một chiều | kiểu test ẩn | 5 phút | 1 | 88,15 | 87,87 | 7129,9 |
| [51950707563](https://github.com/jawy2k7/iu_hackathon/actions/runs/51950707563) | `cc644f4` | Một chiều | kiểu test ẩn | 5 phút | 1 | 86,22 | 86,14 | 7291,6 |
| [51954318221](https://github.com/jawy2k7/iu_hackathon/actions/runs/51954318221) | `4bd738b` | Tự do | kiểu test ẩn | 1 phút | 2 | 88,12 | 87,83 | 7132,0 |
| [51954318221](https://github.com/jawy2k7/iu_hackathon/actions/runs/51954318221) | `4bd738b` | Tự do | kiểu test ẩn | 5 phút | 1 | 88,93 | 88,56 | 7067,4 |
| [51956963454](https://github.com/jawy2k7/iu_hackathon/actions/runs/51956963454) | `4bd738b` | Tự do | kiểu test ẩn | 10 phút | 1 | 89,06 | 88,70 | 7056,9 |
| [51956963454](https://github.com/jawy2k7/iu_hackathon/actions/runs/51956963454) | `4bd738b` | Mỗi bộ một chiều | kiểu test ẩn | 10 phút | 1 | 88,74 | 88,41 | 7083,0 |
| [51956963454](https://github.com/jawy2k7/iu_hackathon/actions/runs/51956963454) | `4bd738b` | Một chiều | kiểu test ẩn | 10 phút | 1 | 86,42 | 86,31 | 7274,6 |
| [51956963454](https://github.com/jawy2k7/iu_hackathon/actions/runs/51956963454) | `4bd738b` | Tự do | kiểu test ẩn | 2 phút | 1 | 88,46 | 88,15 | 7105,2 |
| [51956963454](https://github.com/jawy2k7/iu_hackathon/actions/runs/51956963454) | `4bd738b` | Mỗi bộ một chiều | kiểu test ẩn | 2 phút | 1 | 87,84 | 87,59 | 7155,6 |
| [51956963454](https://github.com/jawy2k7/iu_hackathon/actions/runs/51956963454) | `4bd738b` | Một chiều | kiểu test ẩn | 2 phút | 1 | 85,69 | 85,65 | 7336,4 |
| [51957652906](https://github.com/jawy2k7/iu_hackathon/actions/runs/51957652906) | `4bd738b` | Tự do | gốc | 1 phút | 2 | 88,08 | 88,74 | 6922,8 |
| [51957652906](https://github.com/jawy2k7/iu_hackathon/actions/runs/51957652906) | `4bd738b` | Mỗi bộ một chiều | gốc | 1 phút | 2 | 87,69 | 88,39 | 6954,4 |
| [51957652906](https://github.com/jawy2k7/iu_hackathon/actions/runs/51957652906) | `4bd738b` | Một chiều | gốc | 1 phút | 2 | 85,56 | 86,52 | 7129,8 |
| [51957652906](https://github.com/jawy2k7/iu_hackathon/actions/runs/51957652906) | `4bd738b` | Tự do | gốc | 5 phút | 1 | 88,97 | 89,54 | 6854,6 |
| [51957652906](https://github.com/jawy2k7/iu_hackathon/actions/runs/51957652906) | `4bd738b` | Mỗi bộ một chiều | gốc | 5 phút | 1 | 88,47 | 89,10 | 6893,9 |
| [51957652906](https://github.com/jawy2k7/iu_hackathon/actions/runs/51957652906) | `4bd738b` | Một chiều | gốc | 5 phút | 1 | 86,11 | 87,04 | 7085,1 |
