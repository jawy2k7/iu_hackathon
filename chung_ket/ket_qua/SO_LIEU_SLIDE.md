# Số liệu để làm slide

Mỗi bảng ghi sẵn mã, khổ vải, thời gian chạy và số lần chạy. Khi chép lên slide thì chép luôn dòng đó để không lẫn số. Máy đo: GitHub 4 nhân, khe 0, biên 0. Mọi kết quả đạt bộ kiểm của đội.

**Số chính là hiệu suất gộp theo mục 7 của đề**: cộng diện tích chi tiết của 11 file, chia cho tổng diện tích vải của 11 file. Đừng trộn với "trung bình 11 file" (lấy trung bình các phần trăm).

## Bảng 1. Kết quả chính, 11 file BTC, khổ gốc

Mã `4bd738b`, khổ vải đúng như trong file, 5 phút, 1 lần chạy.

| Chế độ | Gộp theo đề (%) | Trung bình 11 file (%) | Tổng vải (m) |
|---|---|---|---|
| Tự do | **88,97** | 89,54 | 6854,6 |
| Mỗi bộ một chiều | **88,47** | 89,10 | 6893,9 |
| Một chiều | **86,11** | 87,04 | 7085,1 |

Từng file: [README.md](README.md).

## Bảng 2. Kiểu test ẩn, 11 file BTC

Khổ 1450 mm (9968 giữ 1390 mm), bàn tối đa 8 m, tối đa 80 lớp, 5 phút, 1 lần chạy. Mã `4bd738b` cho tự do, `cc644f4` cho hai chế độ một chiều (hai mã này chỉ khác nhau ở tự do).

| Chế độ | Gộp theo đề (%) | Trung bình 11 file (%) | Tổng vải (m) |
|---|---|---|---|
| Tự do | **88,93** | 88,56 | 7067,4 |
| Mỗi bộ một chiều | **88,15** | 87,87 | 7129,9 |
| Một chiều | **86,22** | 86,14 | 7291,6 |

Từng file: [gioi_han_1450_8m_80lop/README.md](gioi_han_1450_8m_80lop/README.md).

## Bảng 3. Chạy lâu hơn thì tốn ít vải hơn

Kiểu test ẩn, 11 file BTC, hiệu suất gộp theo đề (%), cùng mã như bảng 2. Mức 1 phút chạy 2 lần, các mức khác 1 lần.

| Chế độ | 1 phút | 2 phút | 5 phút | 10 phút |
|---|---|---|---|---|
| Tự do | 88,12 | 88,46 | 88,93 | 89,06 |
| Mỗi bộ một chiều | 87,58 | 87,84 | 88,15 | 88,74 |
| Một chiều | 85,53 | 85,69 | 86,22 | 86,42 |

## Bảng 4. Ý nào giúp tăng

Chênh lệch hiệu suất (điểm phần trăm), 60 giây, so từng cặp trên cùng một máy. ± là sai số chuẩn. **Không cộng các dòng lại với nhau**, vì mỗi dòng đo trên bộ file và bản nền khác nhau.

| Ý | Đo trên | Tự do | Mỗi bộ một chiều | Một chiều |
|---|---|---|---|---|
| Đổi cỡ rồi ép, ép lúc máy rảnh, dựng bốn bản đầu | 14 file luyện, 3 seed | +0,77 ± 0,11 | +0,36 ± 0,11 | +0,63 ± 0,16 |
| Ghép với bản của Kiệt và dồn giờ vào sơ đồ dài | 4 file BTC, 2 seed | +0,62 ± 0,20 | +0,30 ± 0,29 | +0,70 ± 0,36 |
| Phá quanh hốc lớn và xoay riêng từng chi tiết | 4 file BTC, 4 seed, kiểu test ẩn | +0,29 ± 0,19 | không bật | không bật |

Dòng thứ hai ở mỗi bộ một chiều có sai số gần bằng mức tăng, nên chỉ nói "có dấu hiệu tăng".

## Bảng 5. Đơn nhiều size, nhiều khổ vải

18 đơn từ 7 đến 16 size, khổ 1390 đến 2200 mm, 60 giây, 1 lần chạy, so `0e13e58` với `2fa4b4d`. **Phải ghi trên slide là dữ liệu tự tạo** bằng cách co giãn rập của file BTC.

| Chế độ | Hợp lệ | Hiệu suất trung bình 18 đơn (%) | Chênh so với bản trước (điểm) | Số đơn tốt hơn |
|---|---|---|---|---|
| Tự do | 18/18 | 87,61 | +0,39 ± 0,20 | 10/18 |
| Mỗi bộ một chiều | 18/18 | 87,35 | +0,35 ± 0,16 | 12/18 |
| Một chiều | 18/18 | 85,54 | +0,43 ± 0,16 | 13/18 |

## Lưu ý khi nói với giám khảo

- Hiệu suất 1 và 5 phút đo ở `4bd738b`. Bản mới nhất ghép thêm phần nhiều size; trên bản đó 11 file x 3 chế độ đều hợp lệ (33/33, chạy 10 giây) nhưng hiệu suất 5 phút chưa đo lại.
- Khổ gốc và kiểu test ẩn là hai bài khác nhau, không lấy số bên này so với bên kia để nói tăng hay giảm.
- Mỗi lần chạy có thể lệch khoảng nửa điểm một file. Khi mức chênh không lớn hơn hẳn số sau dấu ± thì chưa nên nói là hơn.
- Chưa có căn cứ để nói đây là mức tối đa.
- Các cách đã thử mà không ghép, kèm số: [cac_luot_do/README.md](cac_luot_do/README.md).
