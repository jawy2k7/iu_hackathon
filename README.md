# Bộ dữ liệu chung kết IT Hackathon 2026, dựng sát 11 file của BTC

Mọi file đề đúng định dạng của đề: `W` (khổ vải, mm), `order` (số lượng từng cỡ), `pieces` (bộ rập).

| Thư mục | Số file | Nội dung | Dùng để |
|---|---:|---|---|
| `btc/` | 11 | File gốc của BTC, không sửa ([nguồn](https://github.com/miqua2308/dataset-FinalHackathon)) | **Số liệu chính để báo cáo** |
| `train/` | 126 | Tạo từ 7 mã: 228, 232161, 282626, 44720, 9968, IN51, Z80252 | Chỉnh tham số, huấn luyện |
| `test/` | 36 | Tạo từ 3 mã khác: 54304, PPJ-QJM-002-100CT, V3207-BLUE | Kiểm lại sau khi chỉnh, không chỉnh theo |
| `kho/` | 10 | Ca lạ, cố ý khác BTC | Chỉ kiểm kết quả có hợp lệ, không tính hiệu suất |

`danh_sach.csv` ghi cách tạo, mã gốc, khổ vải, số lượng và diện tích rập của từng file.

## Lấy về

```bash
git clone --single-branch --branch dataset-chung-ket https://github.com/jawy2k7/iu_hackathon dataset-chung-ket
```

## Dữ liệu BTC có quy luật gì

Đo trên 10 file đủ bốn cỡ (`dev3-105-pcs` chỉ có cỡ M và 4 chi tiết, nên để riêng):

- **Mỗi đơn có tổng diện tích rập gần 900 m²** (897 đến 908). Mã nhỏ thì đặt nhiều sản phẩm, mã to thì đặt ít. Khi BTC cộng gộp
  hiệu suất, mỗi mã vì thế nặng gần như nhau.
- Số lượng đặt chia hết cho 5, tổng 530 đến 1330 sản phẩm.
- Năm mã (228, 282626, 44720, IN51, Z80252) có cùng tỷ lệ cỡ S/M/L/XL, khoảng 30/30/24/16%.
- Khổ vải 1500 mm, riêng 9968 là 1390 mm.
- Mỗi bộ có 14 đến 23 miếng, thuộc 12 đến 23 loại chi tiết. Một chi tiết có trung bình 22 đến 43 đỉnh.
- Một bộ cỡ XL có diện tích lớn hơn cỡ S từ 15 đến 32%.

## File mới được tạo thế nào

- `don_*` (47 file): giữ nguyên rập BTC, đổi đơn hàng. Tỷ lệ cỡ lấy từ một mã BTC, lệch thêm tối đa 4%, rồi nhân lên cho đủ 900 m².
- `bien_*` (115 file): đổi dài và rộng của thân tối đa 8%, đổi bước nhảy cỡ. Một phần file còn thay bộ phụ kiện bằng của mã khác cùng loại.

Mỗi file phải có 15 đặc trưng nằm trong khoảng của BTC (nới mỗi đầu 10%), nếu không thì bị bỏ và tạo lại.

## So với BTC

![So bộ cũ, bộ mới và BTC](so_sanh.png)

| | Bộ cũ (đã bỏ) | Bộ mới | BTC |
|---|---:|---:|---:|
| Số file | 947 | 162 | 10 |
| Diện tích rập mỗi đơn: nhỏ nhất / giữa / lớn nhất (m²) | 0,1 / 96 / 4287 | 896 / 901 / 908 | 897 / 901 / 908 |
| File có diện tích đơn trong khoảng BTC (nới 10%) | 0,4% | 100% | |
| File có cả 6 đặc trưng không dùng để lọc nằm trong khoảng BTC | 2% | 95% | |
| Hiệu suất giác thử: trung bình ± độ lệch chuẩn (%) | 77,8 ± 19,6 (10 file) | 83,4 ± 3,9 (40 file) | 84,2 ± 3,3 (10 file) |

Giác thử: một bộ M và một bộ L trên một sơ đồ, 12 giây, 1 luồng, lõi cũ ở nhánh `claude/kho-cuon`. Con số này chỉ để so độ khó giữa các
bộ, không phải hiệu suất của sản phẩm. 33 trong 40 file mới nằm trong khoảng 80,2 đến 89,0% của BTC; thấp nhất là 71,6%, từ mã PPJ-QJM-002-100CT.

6 đặc trưng không dùng để lọc: số sản phẩm, cạnh trung vị, số đỉnh lớn nhất, độ thon, bề ngang lớn nhất, tỷ lệ miếng nằm dọc.

## Giới hạn

- Chỉ có 10 mã thật, nên `train` và `test` không cho biết phần mềm chạy ra sao trên kiểu sản phẩm BTC chưa từng đưa, ví dụ áo khoác hay đầm.
- 15 đặc trưng trên được dùng để lọc, nên việc chúng khớp BTC là đương nhiên. Bằng chứng độc lập là hiệu suất khi giác thử và
  6 đặc trưng không dùng để lọc.
- 11 file `btc/` đã được dùng khi phát triển lõi. Muốn biết có chỉnh quá khớp hay không thì nhìn `test/`.
- Không có đáp án đi kèm, vì bài này không biết trước chiều dài tốt nhất.

Tạo lại toàn bộ: `python cong_cu/tao_du_lieu.py` (khoảng 20 giây, chỉ cần Python 3.8 trở lên, ra đúng từng byte).

Dữ liệu và script do Claude Code (Claude Opus 5.6) tạo theo yêu cầu của đội ngày 26/12/2026.
