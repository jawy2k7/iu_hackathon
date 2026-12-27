# Trợ lý AI, trang đặt may và trang xưởng

Gói này bọc ngoài `web/app.py`, không sửa file nào của `web/` hay `giac/`.

| Đường dẫn | Dành cho | Nội dung |
|---|---|---|
| `/` | Mọi người | Hỏi "Bạn là ai?" rồi mở đúng một trong ba trang dưới |
| `/ke-hoach` | Người làm rập, làm sơ đồ | Trang xếp chi tiết như cũ, thêm khung chat hỏi đáp |
| `/bao-gia` | Khách đặt may | Chọn mẫu, số lượng, vải; ra số mét và tiền vải; gửi yêu cầu, chọn xưởng, xem tiến độ. Không sửa được giá. AI điền hộ, người dùng bấm Đồng ý mới đổi |
| `/xuong` | Xưởng may, cần mã xưởng | Đặt giá và khổ vải, xem đơn, báo giá trọn gói theo giá gợi ý, sửa báo giá, nhận liên hệ khi được chọn, báo tiến độ |

## Cài đặt

### Yêu cầu máy

| Phần | Cần có |
|---|---|
| Web, xếp vải, báo giá | Linux hoặc macOS, `g++` hoặc `clang++`, Python 3.13 (`uv` tự tải), CPU x86 có AVX2 để dùng đủ các lõi. Không cần card đồ họa |
| Trợ lý AI | Thêm một card NVIDIA từ 24 GB, driver hỗ trợ CUDA 12.9, trống khoảng 20 GB đĩa. Đã thử trên RTX 4090, Ubuntu 24.04 |

Thư viện Python: `ezdxf`, `ortools` (bản cụ thể ở `requirements.txt` cạnh tệp này). Phần trợ lý không dùng thêm thư viện nào khác.

### Bước 1. Cài thư viện và dựng lõi

Đứng ở thư mục gốc của repo. Lần đầu cần mạng.

```bash
sh solver_cpp/build.sh
sh chung_ket/build.sh
cd giac_so_do && uv sync
```

`solver_cpp/bin/` phải có `nest` và `nest_giac`; thiếu `nest_giac` thì chạy thêm `sh solver_cpp_giac/build.sh`. Lấy mã mới về thì dựng lại lõi.

Không dùng `uv` thì tự tạo môi trường Python 3.13:

```bash
python3.13 -m venv .venv && .venv/bin/pip install -r tro_ly/requirements.txt
```

Muốn có sẵn mẫu để chọn thì chép các file đề `.json` của BTC vào `giac_so_do/du_lieu_de/`; không có thì trang chỉ còn ô tải rập.

### Bước 2. Mở web kèm trợ lý

Trong `giac_so_do/`, dùng lệnh này thay cho lệnh mở web cũ, rồi mở http://127.0.0.1:8765:

```bash
uv run python -m tro_ly.may_chu --port 8765
```

Chưa có mô hình AI thì mọi trang vẫn chạy; riêng khung chat báo trợ lý chưa sẵn sàng và ô nhờ AI điền ở trang đặt may tự tắt.

### Bước 3. Cài mô hình AI (tùy chọn)

Mô hình là Muse Glimmer 1.5 30B, giấy phép Apache 2.0, bản nén 4 bit, tệp 15,7 GB. Chạy bằng llama.cpp trên máy của mình, câu hỏi không gửi ra ngoài.

```bash
curl -L -o muse.gguf https://huggingface.co/unsloth/Muse-Glimmer-1.5-30B-GGUF/resolve/main/Muse-Glimmer-1.5-30B-UD-Q4_K_XL.gguf
conda create -y -n lc -c conda-forge --override-channels "llama.cpp=13636=cuda129*"
conda run -n lc llama-server -m muse.gguf --host 127.0.0.1 --port 8200 -ngl 99 -c 32768 -np 2 --jinja --reasoning-budget 0
```

Để cửa sổ đó mở và chạy bước 2 ở cửa sổ khác. Tải xong một lần thì không cần mạng nữa.

`may_gpu.sh` làm trọn cả ba bước trên một máy thuê trống rồi mở đường dẫn tạm có mật khẩu.

### Biến môi trường

| Biến | Ý nghĩa | Mặc định |
|---|---|---|
| `TRO_LY_URL` | Địa chỉ máy chủ mô hình | `http://127.0.0.1:8200` |
| `MAT_KHAU_DEMO` | Mật khẩu vào web, bắt buộc khi mở ra ngoài bằng `--host` | không có |
| `MA_XUONG` | Mã vào trang xưởng | tự sinh khi có mật khẩu, chạy trên máy mình thì không hỏi |
| `BAN_LE_KHO`, `BAN_LE_GIA` | Tệp lưu yêu cầu của khách và bảng giá vải. Nên đặt khi dùng thật, vì mặc định ở thư mục tạm, có thể mất khi khởi động lại máy | thư mục tạm |

## Ghép vào nhánh web

Chỉ thêm tệp, không sửa tệp nào của web. Chạy ở thư mục gốc của repo cần ghép, repo khác cũng được:

```bash
git fetch https://github.com/jawy2k7/iu_hackathon ck/ghep-web-loi-ai
git checkout FETCH_HEAD -- giac_so_do/tro_ly giac_so_do/tests/test_ban_le.py giac_so_do/tests/test_tro_ly.py giac_so_do/tests/test_ke_hoach_don.py
```

Chạy được với cả web cũ và web từ sáng 27/12 (có khu Chi phí & báo giá). Sau khi ghép, cần sửa hai chỗ ngoài thư mục này: README của repo đang ghi "Sản phẩm không gọi dịch vụ AI nào", và `AI_USAGE.md` phải khai thêm mô hình ở bước 3.

## Bộ lập kế hoạch cả đơn

Web từ sáng 27/12 đã tự nối bộ lập kế hoạch `chung_ket/app`, phần dưới không áp dụng. Với web cũ hơn, `ke_hoach_don.py` nối giúp cho lượt "Chạy chia đơn & giác" của cả đơn từ file đề:

- Giữ đúng ba giới hạn người dùng nhập. Tổng thời gian tính bằng 0,8 x (giây mỗi sơ đồ) x (số sơ đồ thử).
- Kết quả đổi về dạng của web, nên bộ kiểm, các phương án, chỉnh tay và xuất file dùng như cũ.
- Báo giá nhanh, chỉ xếp một sơ đồ, so 3 mục tiêu và rập DXF vẫn tính theo cách cũ của web.
- Chưa dựng lõi hoặc bộ này lỗi thì tự quay về cách cũ. Tắt hẳn: đặt `BO_KE_HOACH=cu`.
- Nhiều đơn chạy cùng lúc thì chia nhau số nhân của máy, mỗi đơn từ 2 đến 8 luồng.

## Test

```bash
uv run python -m unittest tests.test_ban_le tests.test_tro_ly tests.test_ke_hoach_don   # khoảng 3 phút, cần dựng lõi trước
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
