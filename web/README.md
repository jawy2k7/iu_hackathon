# Web demo solver xếp mảnh rập

Chạy solver trên trình duyệt: chọn phiên bản, chọn hoặc tải đề, chỉnh tham số, xem hình xếp thực tế,
tải hình (PNG/SVG) và bố trí JSON theo định dạng đề, xem bảng số liệu và lịch sử các lần chạy.

**Hướng dẫn cho người dùng web** nằm ngay trên web: tab "Hướng dẫn" (`http://127.0.0.1:8765/#huong-dan`).
File này dành cho người bật máy chủ và người sửa code.

## Chạy

```bash
cd <thư mục repo>             # thư mục có solve.py, ví dụ ../ban-chot
uv run python web/server.py   # rồi mở http://127.0.0.1:8765
```

Chỉ dùng thư viện chuẩn của Python, không cài thêm gói. Cần `solver_cpp/bin/nest` (tự biên dịch nếu thiếu)
và dataset ở `../ITHackathon/train/` cho các đề mẫu train (thiếu thì chỉ hiện ca stress và file tải lên).
Các lần chạy được xếp hàng và chạy lần lượt, để các phiên bản không tranh CPU với nhau.

## Phiên bản

| # | Phiên bản | Chạy gì |
|---|---|---|
| 1 | Bản chốt nộp (nhánh `main`) | `solve.py` của repo này, `--cpp ghep --luong 8 --goc-mbr duoi8`; số 19,320 bộ/đề đo trên máy GitHub 4 luồng, 110 s |
| 2 | 1 luồng, không giới hạn góc | `--cpp chi --luong 1 --goc-mbr tatca` |
| 3 | 1 luồng, góc ≤ 8° | `--cpp chi --luong 1 --goc-mbr duoi8` |
| 4 | SPOON v2 của mihu | `solve.py` của nhánh `mihu` (chỉ C++), `--threads 4 --max-tilt 8`, đúng cấu hình mihu đo 1000 đề |

Phiên bản 4 chạy code của nhánh khác, nên cần lấy nhánh đó về cạnh repo một lần (chạy trong thư mục repo):

```bash
git fetch origin mihu
git worktree add ../mihu-spoon-v2 origin/mihu   # hoặc đặt REPO_MIHU=/đường/dẫn trước lệnh chạy server
```

Lần chạy đầu, `solve.py` của mihu tự biên dịch `solver_cpp/bin/nest` bằng `g++`/`clang++` (khoảng 10 s). Thiếu
thư mục này thì server vẫn chạy, chỉ ẩn phiên bản 4 và in một dòng cảnh báo lúc khởi động. Lấy bản mới nhất của mihu:
`git fetch origin mihu && git -C ../mihu-spoon-v2 checkout origin/mihu`, rồi khởi động lại server.

## Tab "Thuật toán" (trình chiếu khi thuyết trình)

Mở `http://127.0.0.1:8765/#thuat-toan` hoặc bấm tab "Thuật toán" trên thanh tiêu đề. Mỗi trang là một bước của thuật toán
chính, kèm hình vẽ từ lần chạy thật lõi C++ (đề `set_000012` và `set_000450`).

- Chuyển trang: phím ← →, PageUp/PageDown (bút trình chiếu), Home/End, hoặc bấm mục lục bên trái.
- `F` hoặc nút "Toàn màn hình": chiếu toàn màn hình, chữ và hình to theo màn chiếu. `Esc` để thoát.
- Địa chỉ ghi số trang (`#thuat-toan/5`), tải lại trang vẫn ở đúng chỗ.
- Trang có nút "Chạy thử đề …" chuyển sang tab demo và chọn sẵn đúng đề đang trình bày.
- Trang 1–8 mặc định hiện **hoạt cảnh** (vẽ động bằng SVG từ dữ liệu chạy thật), chia thành nhiều cảnh nhỏ, mỗi cảnh
  một câu thuyết minh. Nút "Hình tĩnh" đổi sang hình PNG, lựa chọn giữ nguyên khi sang trang khác.
  Phím `K` dừng/chạy tiếp, `R` xem lại từ đầu; chấm tròn dưới hình nhảy tới từng cảnh; nút tốc độ đổi 1× / 0,5× / 2×.
  Máy bật "giảm chuyển động" thì hoạt cảnh hiện thẳng cảnh cuối.

Sửa chữ hoặc thêm trang: sửa `static/thuat-toan/noi-dung.json` (không cần sửa code; khóa `hoat_canh` chọn kịch bản
trong `static/hoat-canh.js`). Hình nằm trong `static/thuat-toan/`, vẽ lại bằng
`1_ho-so-nop/thuat-toan-chinh/tao-hinh/ve_hinh.py` với `DPI=330` (ngoài repo); riêng `tien_hoa_1000_de.png` chép từ
`ho-so-vong-loai/hinh/hinh_2_tien_hoa_1000_de.png`. Số liệu hoạt cảnh trang 10 nằm ở mảng `MOC` của kịch bản `tien-hoa`
trong `static/hoat-canh.js`; thêm mốc mới thì sửa cả hai chỗ (hình PNG hiện chưa có mốc 19,320 của nhánh `cai-tien-main`). Dữ liệu hoạt cảnh
`static/thuat-toan/hoat-canh.json` xuất bằng `xuat_hoat_canh.py` cùng thư mục đó (xem README ở đó).

Trước buổi thuyết trình nên bấm "Chạy xếp" một lần: lần chạy đầu tiên mất thêm khoảng 7 s để biên dịch lõi C++.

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
| `static/` | Giao diện (HTML/CSS/JS thuần, sinh từ `/api/config`); `thuat-toan.js` + `hoat-canh.js` + `thuat-toan/` là tab Thuật toán; chữ của tab Hướng dẫn nằm trong `index.html` (thẻ phiên bản tự sinh từ `config.py`, câu ngắn lấy từ trường `tom_tat`) |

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

Nhánh có `solve.py` với cờ khác: đặt `lenh` (lệnh gọi) và `co_log` (cờ in log chi tiết, mặc định `--verbose`;
để `()` nếu `solve.py` không có cờ đó), như phiên bản `mihu-spoon-v2`. Cờ `--time` của tham số "Thời gian chạy" luôn
được thêm, nên `solve.py` đó phải nhận `--time`. Khe > 1 mm do web xử lý, chạy được với mọi phiên bản.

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
