# Trợ lý AI và trang báo giá nhanh

Gói này bọc ngoài `web/app.py`, không sửa file nào của `web/` hay `giac/`.

| Đường dẫn | Dành cho | Nội dung |
|---|---|---|
| `/` | Mọi người | Hỏi "Bạn là ai?" rồi mở đúng một trong ba trang dưới |
| `/ke-hoach` | Người làm rập, làm sơ đồ | Trang xếp chi tiết như cũ, thêm khung chat hỏi đáp |
| `/bao-gia` | Người bán hàng nhỏ | Chọn mẫu, số lượng, vải; ra số mét vải, giá vốn, giá bán; AI điền hộ, người dùng bấm Đồng ý mới đổi |
| `/xuong` | Xưởng may | Xem yêu cầu của khách, mở bằng công cụ xếp, báo giá |

## Ghép vào nhánh web

```bash
git fetch origin
git checkout origin/claude/admiring-ptolemy-usnm4e -- giac_so_do/tro_ly giac_so_do/tests/test_ban_le.py giac_so_do/tests/test_tro_ly.py
```

Không cần thêm thư viện. Muốn có sẵn mẫu để chọn thì chép các file đề `.json` của BTC vào `giac_so_do/du_lieu_de/`; không có thì trang chỉ còn ô tải rập.

## Chạy

Trong `giac_so_do/`, dùng lệnh này thay cho lệnh mở web cũ:

```bash
uv run python -m tro_ly.may_chu --port 8765
```

AI cần một máy chủ mô hình (llama.cpp) ở địa chỉ đặt trong biến `TRO_LY_URL`, mặc định `http://127.0.0.1:8200`. Không có thì phần AI tự tắt, báo giá và xếp vải vẫn chạy. `may_gpu.sh` dựng cả hai trên một máy có GPU 24 GB.

## Test

```bash
uv run python -m unittest tests.test_ban_le tests.test_tro_ly
```

`test_tro_ly` đọc ghi chú `data-chu-thich` trong `web/static/index.html`; đổi tên hay bỏ ô "Điểm nối vải" thì sửa test theo.

## Chỗ sửa dữ liệu

- `loai_vai.csv`: loại vải, khổ, giá mẫu mỗi mét.
- `rap_co_san.csv`: mã file đề và tên mẫu hiện trên trang.
- `BAN_LE_KHO`: biến môi trường chỉ chỗ lưu yêu cầu gửi xưởng, mặc định là một tệp trong thư mục tạm.
