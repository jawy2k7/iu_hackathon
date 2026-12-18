# Web demo solver xếp mảnh rập

Chạy solver trên trình duyệt: chọn phiên bản, chọn hoặc tải đề, chỉnh tham số, xem hình xếp thực tế,
tải hình (PNG/SVG) và bố trí JSON theo định dạng đề, xem bảng số liệu và lịch sử các lần chạy.

## Chạy

```bash
cd thang-mihu-8luong          # thư mục repo (có solve.py)
uv run python web/server.py   # rồi mở http://127.0.0.1:8765
```

Chỉ dùng thư viện chuẩn của Python, không cài thêm gói. Cần `solver_cpp/bin/nest` (tự biên dịch nếu thiếu)
và dataset ở `../ITHackathon/train/` cho các đề mẫu train (thiếu thì chỉ hiện ca stress và file tải lên).
Các lần chạy được xếp hàng và chạy lần lượt, để các phiên bản không tranh CPU với nhau.

## Chia sẻ cho người khác thử (qua Internet)

```bash
brew install cloudflared       # một lần
sh web/chia_se.sh              # in ra link https://….trycloudflare.com và mật khẩu
MAT_KHAU_DEMO='...' sh web/chia_se.sh   # tự đặt mật khẩu
```

Script bật server (chỉ nghe trên 127.0.0.1), mở đường hầm Cloudflare và giữ máy không ngủ. Solver vẫn chạy trên máy
này nên phải để máy bật; Ctrl+C là tắt cả link lẫn server. Mỗi lần chạy script ra một link mới.
Người nhận mở link, nhập mật khẩu (tên đăng nhập gõ gì cũng được).

Bảo vệ khi chia sẻ:
- Mật khẩu (HTTP Basic Auth) cho mọi trang và API, lấy từ biến môi trường `MAT_KHAU_DEMO` hoặc cờ `--mat-khau`.
- Hàng đợi tối đa 3 lần chạy cùng lúc (`--hang-doi`, biến `HANG_DOI` của script; 0 = không giới hạn).
- Log và thông báo lỗi gửi cho trình duyệt đã ẩn đường dẫn trên máy (`~`, `<repo>`, `<runs>`, `<tmp>`).
- Mọi người dùng chung lịch sử và danh sách file tải lên; chỉ gửi link cho người cần thử và tắt sau buổi demo.

Cùng mạng Wi-Fi thì không cần đường hầm: `MAT_KHAU_DEMO='...' uv run python web/server.py --host 0.0.0.0`,
người khác mở `http://<IP máy>:8765`.

## Các file

| File | Vai trò |
|---|---|
| `config.py` | **Điểm mở rộng**: phiên bản, tham số, đề mẫu, cổng |
| `server.py` | Máy chủ HTTP + API JSON |
| `jobs.py` | Hàng đợi, gọi `solve.py`, lưu `runs/<id>/` |
| `khe.py` | Khe tùy chỉnh: phình mảnh trước khi giải, đổi ngược sau khi giải |
| `analyze.py` | Bảng số liệu phân tích + cột bảng lịch sử |
| `inputs.py` | Danh sách đề mẫu, nhận file tải lên |
| `chia_se.sh` | Chia sẻ qua Internet: server + đường hầm Cloudflare + mật khẩu |
| `static/` | Giao diện (HTML/CSS/JS thuần, sinh từ `/api/config`) |

Mỗi lần chạy có một thư mục `runs/<id>/`: `input.json`, `output.json` (bố trí cuối), `layout.svg`, `log.txt`,
`job.json` (tham số + số liệu). Xóa `runs/` để xóa lịch sử. `runs/` và `uploads/` không đưa vào git.

## Mở rộng

**Thêm phiên bản**: thêm một `Version` vào `VERSIONS` trong `config.py`, khởi động lại server.

```python
Version(
    id="kb3-4luong",
    ten="Kịch bản 3, 4 luồng, góc ≤ 8°",
    mo_ta="Bản đo Kaggle 1000 đề 18,785 bộ/đề",
    args=("--cpp", "ghep", "--luong", "4", "--goc-mbr", "duoi8"),
    luong=4,
    gioi_han_goc=8.0,
    repo=ROOT.parent / "kich-ban-3",   # chạy solve.py của nhánh khác
),
```

**Thêm tham số là cờ của solve.py**: thêm một `Param` có `cli`. Giao diện tự hiện ô nhập.

```python
Param("py_min_ub", "Ngưỡng chạy thêm Python", 28, 0, 60, 1, "bộ",
      "Chế độ ghép: đề có cận ≥ ngưỡng mới tách 1 nhân cho Python", cli=lambda v: ["--py-min-ub", f"{v:.0f}"]),
```

**Tham số cần xử lý trước/sau khi giải**: khai báo `Param` không có `cli`, rồi xử lý trong `JobManager._chay`
(`jobs.py`), giống cách làm với `khe`.

**Thêm chỉ số vào bảng phân tích**: tính trong `phan_tich` (`analyze.py`) và thêm một dòng `row(...)`; muốn hiện ở
bảng lịch sử thì thêm vào `LICH_SU_COT` và `tom_tat`.

## Khe tùy chỉnh hoạt động thế nào

Solver luôn giữ khe 1 mm. Với khe g > 1 mm, web phình mỗi mảnh ra ngoài d = (g − 1)/2 (giữ nguyên số đỉnh và thứ tự
đỉnh), nới tấm vải thêm 2d mỗi chiều, cho solver giải, rồi áp phép xoay + dời của từng mảnh phình lên đỉnh gốc và
dời (−d, −d). Hai mảnh gốc vì thế cách nhau ≥ g. Kết quả cuối luôn được `src/verifier.py` kiểm lại ở khe g.
Cách này hơi thừa ở đỉnh nhọn (phần phình nhọn dài hơn d) và ở mép tấm vải (mảnh cách mép ≥ d dù đề cho chạm mép).
Khi solver có cờ khe riêng thì đổi `khe` thành một `Param` có `cli`.
