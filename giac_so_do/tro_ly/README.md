# Trợ lý AI, trang đặt may và trang xưởng

Gói này bọc ngoài `web/app.py`, không sửa file nào của `web/` hay `giac/`.

| Đường dẫn | Dành cho | Nội dung |
|---|---|---|
| `/` | Mọi người | Hỏi "Bạn là ai?" rồi mở đúng một trong ba trang dưới |
| `/ke-hoach` | Người làm rập, làm sơ đồ | Trang xếp chi tiết như cũ, thêm khung chat hỏi đáp |
| `/bao-gia` | Khách đặt may | Chọn mẫu, số lượng, vải; ra số mét và tiền vải; gửi yêu cầu, chọn xưởng, xem tiến độ. Không sửa được giá. AI điền hộ, người dùng bấm Đồng ý mới đổi |
| `/xuong` | Xưởng may, cần mã xưởng | Đặt giá và khổ vải, xem đơn, báo giá trọn gói theo giá gợi ý, sửa báo giá, nhận liên hệ khi được chọn, báo tiến độ |
| `/ket-qua` | Ai muốn xem số đo | Hiệu suất từng đơn của Ban Tổ chức theo ba chế độ hướng, đọc từ `so_do_thu.csv` |

## Cài đặt

### Yêu cầu máy

| Phần | Cần có |
|---|---|
| Web, xếp vải, báo giá | Linux hoặc macOS, `g++` hoặc `clang++`, Python 3.13 (`uv` tự tải), CPU x86 có AVX2 để dùng đủ các lõi. Không cần card đồ họa |
| Trợ lý AI | Thêm một card NVIDIA từ 16 GB, driver hỗ trợ CUDA 12.9, trống khoảng 20 GB đĩa. Đã thử trên RTX 5070 Ti 16 GB và RTX 4090, Ubuntu 24.04 |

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

`may_gpu.sh` làm trọn cả ba bước trên một máy Ubuntu 24.04 trống có card đồ họa, rồi mở đường dẫn HTTPS tạm. Chạy bằng root, ở thư mục gốc của repo: `bash giac_so_do/tro_ly/may_gpu.sh`.

### Biến môi trường

| Biến | Ý nghĩa | Mặc định |
|---|---|---|
| `TRO_LY_URL` | Địa chỉ máy chủ mô hình | `http://127.0.0.1:8200` |
| `MAT_KHAU_DEMO` | Mật khẩu vào web, bắt buộc khi mở ra ngoài bằng `--host`; dùng `may_gpu.sh` thì không bắt buộc | không có |
| `MA_XUONG` | Mã vào trang xưởng | tự sinh khi có mật khẩu, chạy trên máy mình thì không hỏi |
| `SO_LUOT_CHAY` | Số lượt lập kế hoạch chạy cùng lúc; lượt sau chờ tới phiên, vì mỗi lượt dùng hết luồng của máy | 2 |
| `SO_LUONG` | Số luồng mỗi lượt lập kế hoạch, tối đa 64 | theo web: số luồng của máy, tối đa 8 |
| `GIU_PHIEN` | Tệp cất các kết quả đang mở khi tắt máy chủ, để mở lại không mất | không đặt |
| `BAN_LE_KHO`, `BAN_LE_GIA` | Tệp lưu yêu cầu của khách và bảng giá vải (ảnh vải nằm ở thư mục cùng tên, đuôi `.anh`). Nên đặt khi dùng thật, vì mặc định ở thư mục tạm, có thể mất khi khởi động lại máy | thư mục tạm |

## Test

```bash
uv run python -m unittest tests.test_ban_le tests.test_tro_ly  # khoảng 3 phút, cần dựng lõi trước
```

`test_tro_ly` đọc ghi chú `data-chu-thich` trong `web/static/index.html`; đổi tên hay bỏ ô "Điểm nối vải" thì sửa test theo.

## Chỗ sửa dữ liệu

- `loai_vai.csv`: loại vải, khổ, giá mẫu mỗi mét. Ở trang `/xuong`, mục Vải và giá, xưởng sửa giá, tắt loại không bán, thêm loại mới và thay hình minh họa bằng ảnh thật.
- `hinh_vai.js`: vẽ vân vải minh họa bằng công thức, dùng khi xưởng chưa có ảnh thật.
- `rap_co_san.csv`: mã file đề và tên mẫu hiện trên trang. Cột `che_pct` là phần trăm mặt vải mẫu đó thường che được, lấy trung bình từ các đơn xếp thật, dùng để tạm tính số mét ngay trên trang.
- `so_do_thu.csv`: số đo cho trang `/ket-qua` và cho trợ lý, mỗi dòng một lượt chạy bộ lập kế hoạch cả đơn.

Khách gọi điện, nhắn tin hay tới tận xưởng: xưởng bấm Nhập đơn (`/xuong/nhap-don`, cùng biểu mẫu với trang đặt may), dán tin nhắn cho AI điền hoặc tự chọn. Trang cắt số điện thoại khỏi tin nhắn trước khi gửi cho AI. Đơn này chỉ trình duyệt đã nhập xem được. Báo giá xong, xưởng gửi khách link để xem và đồng ý, hoặc tự ghi câu trả lời của khách. Đổi mẫu, số cái hay vải thì khách phải đồng ý lại.

Trang xưởng có nút Thêm đơn mẫu để thử: tạo 3 đơn giả có nhãn Đơn mẫu để tập báo giá, xóa được cả ba một lần.

## Khi nhiều người dùng cùng lúc

- Tiền vải tạm tính ngay trong trình duyệt, không gọi máy chủ. Chỉ nút "Xếp thử lên vải" và yêu cầu gửi xưởng mới xếp thật.
- Các đơn giống nhau chỉ xếp một lần. `bao_gia.giam_tai` đặt trần số luồng của bộ giải và cho dừng sớm lúc báo giá; trang `/ke-hoach` vẫn ghép đủ phương án.
- Mô hình trả lời 2 câu một lúc, quá 8 câu chờ thì trang báo bận ngay.
