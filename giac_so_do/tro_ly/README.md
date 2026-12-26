# Trợ lý AI, trang đặt may và trang xưởng

Gói này bọc ngoài `web/app.py`, không sửa file nào của `web/` hay `giac/`.

| Đường dẫn | Dành cho | Nội dung |
|---|---|---|
| `/` | Mọi người | Hỏi "Bạn là ai?" rồi mở đúng một trong ba trang dưới |
| `/ke-hoach` | Người làm rập, làm sơ đồ | Trang xếp chi tiết như cũ, thêm khung chat hỏi đáp |
| `/bao-gia` | Khách đặt may | Chọn mẫu, số lượng, vải; ra số mét và tiền vải; gửi yêu cầu, chọn xưởng, xem tiến độ. Không sửa được giá. AI điền hộ, người dùng bấm Đồng ý mới đổi |
| `/xuong` | Xưởng may, cần mã xưởng | Đặt giá và khổ vải, xem đơn, báo giá trọn gói theo giá gợi ý, sửa báo giá, nhận liên hệ khi được chọn, báo tiến độ |

## Ghép vào nhánh web

```bash
git fetch origin
git checkout origin/ck/ghep-web-loi-ai -- giac_so_do/tro_ly giac_so_do/tests/test_ban_le.py giac_so_do/tests/test_tro_ly.py giac_so_do/tests/test_ke_hoach_don.py
```

Không cần thêm thư viện. Muốn có sẵn mẫu để chọn thì chép các file đề `.json` của BTC vào `giac_so_do/du_lieu_de/`; không có thì trang chỉ còn ô tải rập.

## Chạy

Trong `giac_so_do/`, dùng lệnh này thay cho lệnh mở web cũ:

```bash
uv run python -m tro_ly.may_chu --port 8765
```

AI cần một máy chủ mô hình (llama.cpp) ở địa chỉ đặt trong biến `TRO_LY_URL`, mặc định `http://127.0.0.1:8200`. Không có thì phần AI tự tắt, báo giá và xếp vải vẫn chạy. `may_gpu.sh` dựng cả hai trên một máy có GPU 24 GB.

## Bộ lập kế hoạch cả đơn

Lượt "Chạy chia đơn & giác" cho cả đơn từ file đề được tính bằng bộ lập kế hoạch ở `chung_ket/app`, nối qua `ke_hoach_don.py`. Cần dựng lõi một lần, khoảng 2 phút:

```bash
sh ../chung_ket/build.sh
```

- Giữ đúng ba giới hạn người dùng nhập. Tổng thời gian tính bằng 0,8 x (giây mỗi sơ đồ) x (số sơ đồ thử).
- Kết quả đổi về dạng của web, nên bộ kiểm, các phương án, chỉnh tay và xuất file dùng như cũ.
- Báo giá nhanh, chỉ xếp một sơ đồ, so 3 mục tiêu và rập DXF vẫn tính theo cách cũ của web.
- Chưa dựng lõi hoặc bộ này lỗi thì tự quay về cách cũ. Tắt hẳn: đặt `BO_KE_HOACH=cu`.
- Nhiều đơn chạy cùng lúc thì chia nhau số nhân của máy, mỗi đơn từ 2 đến 8 luồng.

## Test

```bash
uv run python -m unittest tests.test_ban_le tests.test_tro_ly tests.test_ke_hoach_don
```

`test_tro_ly` đọc ghi chú `data-chu-thich` trong `web/static/index.html`; đổi tên hay bỏ ô "Điểm nối vải" thì sửa test theo.

## Chỗ sửa dữ liệu

- `loai_vai.csv`: loại vải, khổ, giá mẫu mỗi mét. Ở trang `/xuong`, mục Vải và giá, xưởng sửa giá, tắt loại không bán, thêm loại mới và thay hình minh họa bằng ảnh thật.
- `hinh_vai.js`: vẽ vân vải minh họa bằng công thức, dùng khi xưởng chưa có ảnh thật.
- `rap_co_san.csv`: mã file đề và tên mẫu hiện trên trang. Cột `che_pct` là phần trăm mặt vải mẫu đó thường che được, lấy trung bình từ các đơn xếp thật, dùng để tạm tính số mét ngay trên trang.
- `BAN_LE_KHO`: biến môi trường chỉ chỗ lưu yêu cầu gửi xưởng, mặc định là một tệp trong thư mục tạm.
- `BAN_LE_GIA`: chỗ lưu bảng giá vải của xưởng, mặc định cũng trong thư mục tạm. Ảnh vải nằm ở thư mục cùng tên, đuôi `.anh`.

Khách gọi điện, nhắn tin hay tới tận xưởng: xưởng bấm Nhập đơn (`/xuong/nhap-don`, cùng biểu mẫu với trang đặt may), dán tin nhắn cho AI điền hoặc tự chọn. Trang cắt số điện thoại khỏi tin nhắn trước khi gửi cho AI. Đơn này chỉ trình duyệt đã nhập xem được. Báo giá xong, xưởng gửi khách link để xem và đồng ý, hoặc tự ghi câu trả lời của khách. Đổi mẫu, số cái hay vải thì khách phải đồng ý lại.

Trang xưởng có nút Thêm đơn mẫu để thử: tạo 3 đơn giả có nhãn Đơn mẫu để tập báo giá, xóa được cả ba một lần.
- `MA_XUONG`: mã vào trang xưởng. Không đặt thì máy chủ có mật khẩu tự sinh mã và in ra lúc mở; máy chủ không mật khẩu (chạy trên máy mình) thì không hỏi mã.

## Khi nhiều người dùng cùng lúc

- Tiền vải tạm tính ngay trong trình duyệt, không gọi máy chủ. Chỉ nút "Xếp thử lên vải" và yêu cầu gửi xưởng mới xếp thật.
- Các đơn giống nhau chỉ xếp một lần. `bao_gia.giam_tai` đặt trần số luồng của bộ giải và cho dừng sớm lúc báo giá; trang `/ke-hoach` vẫn ghép đủ phương án.
- Mô hình trả lời 2 câu một lúc, quá 8 câu chờ thì trang báo bận ngay.
