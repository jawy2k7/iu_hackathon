# Chung kết: kế hoạch cắt và giác sơ đồ

Đọc một file đề, tự lập kế hoạch cắt, giác sơ đồ, kiểm hợp lệ rồi xuất file JSON kết quả. Phần này chỉ có lõi, chưa có giao diện.

## Chạy

Cần Python 3.13, `g++` và CPU có AVX2.

```bash
git clone --single-branch --branch chung-ket-nang-cap https://github.com/jawy2k7/iu_hackathon chung-ket
cd chung-ket/chung_ket
pip install -r requirements.txt
sh build.sh                                                  # khoảng 2 phút; chạy lại mỗi khi lấy mã mới về
python tools/solve.py data/228.json --time 60 --out ket_qua  # ghi ket_qua/228.json và báo cáo ket_qua/228.html
python -m pytest -q -n 4 tests
```

Tùy chọn của `tools/solve.py`:

| Tùy chọn | Ý nghĩa |
|---|---|
| `--mode one_way\|set_way\|free` | Chiều hướng giác: tất cả 1 chiều, mỗi bộ 1 chiều (mặc định), tự do |
| `--pin R1=180 --pin 'R2\|XL=0'` | Ở chế độ tự do: góc riêng của từng chi tiết, cho mọi cỡ hoặc một cỡ. Chi tiết không ghi thì phần mềm tự chọn góc |
| `--plies`, `--sets`, `--table` | Số lớp tối đa, số bộ tối đa, chiều dài bàn cắt (mm). Để trống thì phần mềm tự đề xuất |
| `--width 1450` | Chỉ để đo thử với khổ nhỏ hơn khổ trong file. Chạy thật thì bỏ, lõi đọc `W` từ file |
| `--gap 1` | Khe tối thiểu giữa các chi tiết (mm), mặc định 0 |
| `--margin 10` | Chừa biên như khung tranh (mm), mặc định 0: hai mép khổ vải và hai đầu sơ đồ |
| `--cores team\|both\|so_do\|nester`, `--no-ml` | Để đo riêng từng cách; bình thường không cần |

Ví dụ bàn 8 m, tối đa 80 lớp, khe 1 mm, chừa biên 10 mm:

```bash
python tools/solve.py data/228.json --time 60 --table 8000 --plies 80 --gap 1 --margin 10 --out ket_qua
```

Khổ vải là `W` trong file dữ liệu, cố định theo đề. Web không được tự đổi `W`: file ghi 1500 thì giác khổ 1500, file ghi 1450 thì giác khổ 1450.

## Size và khổ vải nào cũng nhận

- **Size:** phần mềm không quy đổi size. Rập của từng size lấy đúng từ `pieces`, số lượng lấy từ `order`, nên nhãn nào cũng chạy: `XXS` đến `10XL`, `28`, `34`, `W32L30`, `2T`, `6-7Y`, `110cm`, `Size A`... Đã thử tới 30 size một đơn.
- **Thứ tự:** nhãn cùng một hệ thì xếp theo hệ đó (XS trước S, 34 trước 100). Nhãn lạ hoặc lẫn hệ thì xếp theo diện tích một bộ rập và có một dòng lưu ý. Thứ tự này nằm ở `problem.sizes`, web nên dùng luôn. Lưu ý nằm ở `problem.warnings`.
- **Nhãn viết khác nhau** giữa `order` và `pieces` (`2XL` và `XXL`, `34` và `"34"`) được nối lại, file kết quả ghi theo nhãn trong `order`.
- **Màu:** `app.drawing.palette(problem)` trả màu cho từng size. Đơn chỉ có S đến XL giữ 4 màu cũ.
- **Khổ vải:** đọc `W` từ file, số lẻ cũng được. Chi tiết cao hơn khổ thì báo lỗi rõ, vì rập không được xoay 90 độ.
- Đơn trên 6 size dùng cách chọn sơ đồ khác (`MANY` trong `app/plan.py`), đơn S đến XL chạy như cũ.
- Tạo đơn thử nhiều size (dữ liệu tự tạo): `python bench/nhieu_co.py 228 --nhan XS,S,M,L,XL,XXL --kho 1422.4 --ra don.json`

## Các file

| File | Việc |
|---|---|
| `app/model.py` | Đọc và kiểm file đề, báo lỗi bằng tiếng Việt |
| `app/nest.py` | Gọi hai lõi giác: `so-do` (lõi cũ của đội, `../solver_cpp`) và `nester` (lõi mới, `engine/nester.cpp`) |
| `app/plan.py` | Chọn sơ đồ nào, trải mấy lớp để đúng đơn và ít vải nhất, luôn kèm ít nhất hai phương án khác |
| `app/team.py` | Chia giờ giữa sơ đồ ngắn và sơ đồ dài; phần sơ đồ dài kế thừa `../ke_hoach` và mô hình học máy đoán chiều dài |
| `app/check.py` | Bộ kiểm độc lập theo mục 6 của đề, sai số 0,01 mm |
| `app/report.py` | File JSON kết quả, 8 chỉ tiêu, ba giá trị đề xuất |
| `app/drawing.py` | Hình vẽ sơ đồ (SVG, có mũi tên chỉ chiều) và báo cáo Cutting Plan (một file HTML, in ra PDF được) |
| `app/edit.py` | Gợi ý số bộ, khóa chi tiết rồi giác lại, báo thiếu bộ |
| `tools/solve.py` | Chạy từ dòng lệnh |
| `tools/old_plan.py` | Chạy nguyên bộ lập kế hoạch cũ (`../ke_hoach`) theo luật chung kết, để làm mốc |
| `tools/duel.py` | So hai lõi trên cùng một sơ đồ, cùng thời gian |
| `bench/` | Đo nhiều cách chạy trên bộ train bằng 20 máy GitHub Actions; sửa `bench/jobs.json` rồi push là chạy. `bench/tong_hop.py` lưu vết số liệu 11 file BTC: từng file, trung bình, tổng vải, chiều dài trung bình một sơ đồ |

## Gọi từ code khác

```python
from app.check import check
from app.drawing import marker_svg
from app.model import parse
from app.nest import Settings
from app.plan import Limits, Planner
from app.report import export, metrics, proposed

problem = parse(du_lieu_json, "228")
st = Settings("set_way")
planner = Planner(problem, st, Limits(max_plies=None, max_sets=None, table_mm=None), seconds=60)
plans = planner.run()                 # từ 3 phương án, phương án đầu ít vải nhất; planner.stop() để dừng sớm
ket_qua = export(problem, plans[0])   # file JSON theo mục 3.2
loi = check(problem, ket_qua, "set_way")["errors"]             # rỗng là hợp lệ
hinh = marker_svg(problem, plans[0].rows[0].marker)            # hình một sơ đồ
```

Các việc trên một sơ đồ (mục 1.2 và 1.3 của đề):

```python
from app.edit import check_marker, missing_pieces, nest_marker, suggest_ratio

ty_le = suggest_ratio(problem)["ratio"]                        # phần mềm gợi ý, hoặc người dùng tự nhập {"S": 2, "M": 1}
so_do = nest_marker(problem, st, 20, ratio=ty_le)              # giác khi đã biết số bộ
so_do.items[0].locked = True                                   # khóa một chi tiết (đổi x, y, rot trước nếu người dùng kéo nó)
missing_pieces(problem, so_do.items)                           # bộ nào thiếu chi tiết gì, rỗng là đủ bộ
check_marker(problem, so_do.items, st)                         # chồng nhau, ra ngoài vải, sai chiều
so_do = nest_marker(problem, st, 20, items=so_do.items)        # giác lại phần còn lại quanh các chi tiết đã khóa
```

