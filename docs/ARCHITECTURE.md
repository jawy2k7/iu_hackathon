# Cấu trúc repo và vai trò từng file

Tài liệu này đi từ tổng quát xuống chi tiết:

1. [Bức tranh lớn](#1-bức-tranh-lớn): bài toán là gì, dữ liệu chạy qua chương trình thế nào.
2. [Cây thư mục](#2-cây-thư-mục).
3. [Vai trò từng file](#3-vai-trò-từng-file): hàm chính, đầu vào, đầu ra, file nào dùng file nào.
4. [Trạng thái hiện tại](#4-trạng-thái-hiện-tại): file nào đã có code, file nào mới là khung.

Cập nhật lần cuối: 09/12/2026, theo code ở commit `a45c885`.

---

## 1. Bức tranh lớn

### Bài toán trong một câu

Cho **một bộ mảnh rập** (ví dụ các mảnh của một chiếc quần) và **một tấm vải 6000 × 1500 mm**.
Hãy xếp được **càng nhiều bộ đầy đủ càng tốt** lên tấm vải, sao cho:

- mỗi mảnh nằm trọn trong tấm vải (chạm mép được),
- hai mảnh bất kỳ cách nhau **ít nhất 1 mm** (để còn đường cắt),
- mảnh chỉ được **xoay và dời**, không được lật hay co giãn,
- mỗi bộ test chạy **không quá 2 phút**.

Điểm tính theo `n` là số bộ xếp được. Bộ nào thiếu mảnh thì không được tính.

### Dữ liệu chạy qua chương trình thế nào

```
   input.json                                                output.json
 (vải + loại mảnh)                                      (tọa độ đỉnh từng mảnh)
        │                                                        ▲
        ▼                                                        │
 ┌─────────────┐   ┌──────────────────────────────┐   ┌──────────────────┐
 │ io_json.py  │──▶│          placer.py           │──▶│   verifier.py    │
 │  đọc đề     │   │  thuật toán xếp: chọn thứ tự,│   │ kiểm tra lại toàn│
 └─────────────┘   │  góc xoay, vị trí từng mảnh  │   │ bộ, lỗi thì bỏ   │
                   │                              │   │ bớt 1 bộ (n − 1) │
                   │   dùng ▼            dùng ▼   │   └────────┬─────────┘
                   │ geometry.py       timer.py   │            │
                   │ (xoay, dời,       (dừng ở    │            ▼
                   │  va chạm)          ~105 s)   │     ┌─────────────┐
                   └──────────────────────────────┘     │ io_json.py  │
                                                        │  ghi kết quả│
 solve.py = file chạy chính, gọi lần lượt các bước trên └─────────────┘
```

Lệnh chạy cuối cùng (khi solver xong) sẽ là:

```bash
python solve.py input.json output.json
```

### Hai nhóm file

| Nhóm | Gồm | Dùng khi nào |
|---|---|---|
| **Sản phẩm nộp thi** | `solve.py`, `src/*.py` | Ban tổ chức chạy để chấm điểm |
| **Công cụ cho đội** | `scripts/*.py`, `tests/` | Chỉ dùng lúc phát triển: đo điểm, vẽ hình, sinh test khó, kiểm tra code |

Ý tưởng chính: **solver và verifier viết tách rời nhau**. Solver có thể sai ở chỗ nào đó
trong hình học, nhưng verifier tự tính lại từ đầu bằng cách khác, nên sẽ bắt được lỗi
trước khi ghi kết quả.

---

## 2. Cây thư mục

```
iu_hackathon/
├── solve.py                 # file chạy chính: python solve.py input.json output.json
├── src/                     # code của solver (sản phẩm nộp)
│   ├── __init__.py          # để Python coi src là một package (file rỗng)
│   ├── io_json.py           # đọc đề, ghi kết quả
│   ├── geometry.py          # xoay, dời, đơn giản hóa đa giác, kiểm tra va chạm
│   ├── placer.py            # thuật toán xếp
│   ├── timer.py             # ngân sách thời gian
│   └── verifier.py          # kiểm tra lời giải giống checker của BTC
├── scripts/                 # công cụ chạy tay
│   ├── benchmark.py         # chạy solver trên nhiều file, ghi CSV
│   ├── draw_svg.py          # vẽ mảnh và sơ đồ cắt ra ảnh SVG
│   └── gen_stress.py        # sinh bộ test khó (hình tròn, 256 đỉnh, ...)
├── tests/
│   ├── test_verifier.py     # 35 test cho verifier
│   └── stress/              # 14 file input khó + manifest.json mô tả từng ca
├── results/                 # CSV benchmark, ảnh SVG (sinh ra khi chạy)
├── docs/
│   └── ARCHITECTURE.md      # tài liệu này
├── document/                # đề thi, thể lệ, hồ sơ đăng ký, báo cáo EDA (.doc/.docx)
├── CLAUDE.md                # quy tắc cho trợ lý AI khi làm việc với repo
├── AI_USAGE.md              # khai báo dùng AI (bắt buộc theo thể lệ)
├── PROGRESS.md              # bảng công việc, quyết định, benchmark, nhật ký
└── .gitignore
```

Dữ liệu train (1.000 file `set_000000.json` … `set_000999.json`) nằm **ngoài repo**,
ở `../ITHackathon/train/`, và không được commit.

---

## 3. Vai trò từng file

### Ai dùng ai

Mũi tên `A ──▶ B` nghĩa là "A import B".

```
solve.py ──▶ src/io_json.py
         ──▶ src/placer.py ──▶ src/geometry.py
                           ──▶ src/timer.py
         ──▶ src/verifier.py          (verifier KHÔNG import geometry, cố ý tách rời)

scripts/draw_svg.py   ──▶ src/verifier.py   (load_problem, verify)
scripts/gen_stress.py ──▶ src/verifier.py   (check_input, signed_area)
tests/test_verifier.py──▶ src/verifier.py   (check_input, fit_rigid, load_problem, verify)
scripts/benchmark.py  ──▶ solve.py (dự kiến) + src/verifier.py
```

Hiện tại chỉ có các mũi tên tới `src/verifier.py` là đã có thật trong code.
Các mũi tên còn lại là dự kiến, vì những file đó mới là khung.

Ở các mục dưới, hàm ghi **(đã có)** là code thật, hàm ghi **(dự kiến)** là gợi ý theo
`CLAUDE.md` và `PROGRESS.md`, team có thể đổi tên hoặc đổi cách làm.

---

### 3.1. `solve.py`: file chạy chính

**Vai trò:** điểm vào duy nhất mà ban tổ chức gọi. Nối các bước lại với nhau.

**Đầu vào:** đường dẫn `input.json`. **Đầu ra:** file `output.json`.

**Luồng dự kiến:**

1. Bật đồng hồ (`timer.py`).
2. Đọc đề (`io_json.py`).
3. Gọi thuật toán xếp (`placer.py`), nhận về danh sách `(theta, tx, ty)` cho từng mảnh.
4. Chạy `verifier.py` với khe an toàn 1,0005 mm. Nếu có lỗi thì bỏ bớt 1 bộ và kiểm tra lại.
5. Ghi kết quả (`io_json.py`).

Với trường hợp không xếp được bộ nào (`n = 0`), vẫn phải ghi file hợp lệ:
`{"placements": []}`.

---

### 3.2. `src/io_json.py`: đọc đề, ghi kết quả

**Vai trò:** chuyển giữa file JSON và dữ liệu Python.

**Hàm dự kiến:**

| Hàm | Vào | Ra |
|---|---|---|
| `read_problem(path)` | đường dẫn input | `L`, `W`, danh sách loại mảnh (id, quantity, vertices hoặc radius) |
| `write_solution(path, placements)` | danh sách mảnh đã đặt | file output |

**Lưu ý quan trọng khi ghi:**

- Bên trong chương trình chỉ giữ `(theta, tx, ty)`. Lúc ghi mới tính tọa độ từ **đỉnh gốc**
  bằng float64, in ít nhất 10 chữ số thập phân (để không bị lệch quá sai số của checker).
- Giữ **đúng thứ tự đỉnh** như input.
- Hình tròn ghi `"center": [x, y]` thay cho `"vertices"`.

Định dạng output:

```json
{"placements": [
  {"set_id": 1, "piece_id": "R1", "vertices": [[180, 0], [180, 60], [100, 60], [100, 0]]},
  {"set_id": 1, "piece_id": "C1", "center": [260, 50]}
]}
```

---

### 3.3. `src/geometry.py`: hình học

**Vai trò:** mọi phép tính hình mà thuật toán xếp cần. Docstring hiện tại ghi
"Xoay, dời, chuyển sang Shapely" (Shapely là thư viện hình học, giấy phép BSD, dùng được;
hiện máy chưa cài).

**Hàm dự kiến:**

| Hàm | Làm gì |
|---|---|
| `transform(vertices, theta, tx, ty)` | Xoay đa giác góc `theta` quanh gốc rồi dời `(tx, ty)` |
| `simplify_outward(vertices, ...)` | Bớt đỉnh để tính nhanh hơn, nhưng chỉ **phình ra ngoài** (hình mới bao trọn hình gốc) |
| `circle_to_polygon(radius, k)` | Hình tròn thành đa giác **ngoại tiếp** k cạnh, dùng lúc tìm kiếm |
| `collides(a, b, gap)` | Hai mảnh có gần nhau dưới `gap` không |

**Test bắt buộc** (ví dụ trong đề): mảnh R1 `(0,0) (60,0) (60,80) (0,80)` xoay 90° quanh
`(30, 40)` rồi đặt ở `(140, 30)` phải ra `(180,0) (180,60) (100,60) (100,0)`.
Ví dụ này đã có trong `tests/test_verifier.py` (test `test_statement_rotation_example`); khi viết `geometry.py` nên thêm test tương tự.

**Quy tắc:** chỉ dùng hình học vector, không dùng bitmap/ảnh để quyết định va chạm.

---

### 3.4. `src/placer.py`: thuật toán xếp

**Vai trò:** "bộ não" của solver. Quyết định mảnh nào đặt trước, xoay góc nào, đặt ở đâu.

**Vào:** danh sách loại mảnh, kích thước vải, đồng hồ. **Ra:** danh sách
`(set_id, piece_id, theta, tx, ty)` cho mọi mảnh của các bộ đã xếp đủ.

**Hướng đang tính trong `PROGRESS.md`** (chưa chốt, xem bảng "Quyết định của team"):

- v0/v1: **Bottom-Left Fill** (đặt mỗi mảnh vào chỗ thấp nhất, trái nhất còn trống).
- Tối ưu: xếp mảnh lớn trước, mảnh nhỏ nhét vào hốc trống.
- Thành phần AI: chọn thứ tự mảnh hoặc góc xoay.

**Yêu cầu:** luôn giữ sẵn một nghiệm hợp lệ. Hết giờ thì trả nghiệm tốt nhất đang có,
không để chương trình bị cắt giữa chừng.

---

### 3.5. `src/timer.py`: ngân sách thời gian

**Vai trò:** cho thuật toán biết còn bao nhiêu thời gian. Giới hạn là 2 phút mỗi bộ test;
đội dừng sớm ở khoảng **105 giây** để còn thời gian kiểm tra và ghi file.

**Hàm dự kiến:** `Timer(limit=105)`, `elapsed()`, `remaining()`, `time_up()`.

---

### 3.6. `src/verifier.py`: kiểm tra lời giải ✅

**Vai trò:** chấm lại lời giải giống checker của ban tổ chức, viết **độc lập** với solver,
chỉ dùng thư viện chuẩn của Python.

**Các bước kiểm tra:**

1. **Đúng hình:** mỗi mảnh nộp phải là bản xoay + dời của mảnh gốc. Hàm `fit_rigid` tìm phép
   xoay + dời khớp nhất, rồi đo độ lệch từng đỉnh. Lệch quá `1e-6` mm là lỗi (bị lật, co giãn,
   sai thứ tự đỉnh).
2. **Trong vải:** mọi điểm nằm trong `[0, L] × [0, W]`.
3. **Đủ bộ:** mỗi `set_id` có đúng số lượng từng loại mảnh.
4. **Khe ≥ 1 mm:** đo khoảng cách giữa mọi cặp mảnh ở gần nhau. Hình tròn tính bằng hình tròn
   thật, không xấp xỉ.

**Hàm chính:**

| Hàm | Vào | Ra |
|---|---|---|
| `load_problem(inp)` | dict input | `(L, W, {piece_id: PieceType})` |
| `check_input(inp)` | dict input | danh sách vấn đề (rỗng = input đúng cam kết của đề) |
| `fit_rigid(ptype, Q)` | loại mảnh, đỉnh đã nộp | đỉnh khớp, độ lệch lớn nhất, góc xoay |
| `shape_distance(a, b, cap)` | 2 mảnh đã đặt | khoảng cách nhỏ nhất (0 nếu chồng lên nhau) |
| `verify(inp, out, gap, eps)` | dict input, dict output | báo cáo: `valid`, `n`, `n_strict`, `WA`, `utilization`, `min_gap`, `errors`, ... |

Báo cáo có cả `n` và `n_strict` vì đề chưa rõ một lỗi khe bị trừ riêng bộ đó (`n`)
hay cả bài thành 0 (`n_strict`).

**Chạy:**

```bash
python -m src.verifier input.json output.json                 # khe 1 mm như đề
python -m src.verifier input.json output.json --gap 1.0005    # có biên an toàn
python -m src.verifier input.json output.json --json          # báo cáo đầy đủ
python -m src.verifier input.json --check-input               # chỉ kiểm tra input
```

Mã thoát `0` nếu hợp lệ, `1` nếu có lỗi.

---

### 3.7. `scripts/benchmark.py`: đo điểm

**Vai trò:** chạy solver trên nhiều file (train hoặc `tests/stress/`), chấm bằng verifier,
ghi một file CSV vào `results/`. Số liệu này dùng cho bảng "Kết quả benchmark" trong
`PROGRESS.md` và mục B3 của Hồ sơ Vòng loại.

**Dự kiến mỗi dòng CSV:** tên file, `n`, tỉ lệ dùng vải, thời gian chạy, số lỗi verifier.

---

### 3.8. `scripts/draw_svg.py`: vẽ hình ✅

**Vai trò:** xem bằng mắt. Có hai chế độ:

| Lệnh | Vẽ gì |
|---|---|
| `python scripts/draw_svg.py input.json` | Các loại mảnh của một bộ, cùng tỉ lệ, kèm số lượng và số đỉnh |
| `python scripts/draw_svg.py input.json output.json` | Sơ đồ cắt trên tấm vải: mỗi bộ một màu, mảnh lỗi viền đỏ, mảnh vi phạm khe tô đỏ |

Thêm `--labels` để ghi `set_id` lên từng mảnh, `-o a.svg` để chọn tên file.
Mặc định ghi vào `results/`. Mở file `.svg` bằng trình duyệt.

**Hàm chính:** `render_pieces(inp)`, `render_layout(inp, out, report)`.

Lưu ý: trục y của đề hướng lên, của SVG hướng xuống, nên hình được lật lại khi vẽ.

---

### 3.9. `scripts/gen_stress.py`: sinh test khó ✅

**Vai trò:** dữ liệu train chỉ có rập quần (không có hình tròn, tối đa 16 loại mảnh, 96 đỉnh).
Đề ẩn có thể khác nhiều, nên script này sinh các ca "khó" để thử solver.

**Chạy:**

```bash
python scripts/gen_stress.py                        # ghi 14 ca cố định vào tests/stress/
python scripts/gen_stress.py --random 50 --seed 7   # thêm 50 bộ ngẫu nhiên
```

Mỗi file sinh ra đều được kiểm tra bằng `check_input` của verifier.
`tests/stress/manifest.json` ghi mô tả và kết quả mong đợi của từng ca.

**14 ca cố định:**

| File | Thử điều gì | Kỳ vọng |
|---|---|---|
| `s01_circles_only` | Chỉ có hình tròn, kể cả bán kính 1 mm | |
| `s02_circle_n0` | Hình tròn đường kính 1502 mm, lớn hơn khổ vải | n = 0 |
| `s03_rect_n0` | Chữ nhật 3000 × 1600, xoay góc nào cũng không lọt | n = 0 |
| `s04_rect_n1` | Chữ nhật 4000 × 1400 | n = 1 |
| `s05_rect_n2` | Chữ nhật 2900 × 1450 | n = 2 |
| `s06_diagonal_only` | Thanh 6150 × 20 dài hơn L, chỉ lọt khi xoay chéo | n ≥ 1 |
| `s07_exact_gap_strips` | Dải 599,1 × 1500, đủ 10 bộ chỉ khi khe đúng 1 mm | n = 10 |
| `s08_poly256` | Đa giác 256 đỉnh, sao lõm 128 cánh | |
| `s09_max_types` | Đủ giới hạn: 30 loại, 40 mảnh, có hình tròn | |
| `s10_concave_LTU_star` | Mảnh lõm L/T/U/sao và mảnh nhỏ vừa hốc | |
| `s11_mirror_pair` | Mảnh và ảnh gương của nó là hai loại riêng | |
| `s12_slivers_collinear` | Tam giác dẹt, đỉnh thẳng hàng, cạnh 0,00001 mm | |
| `s13_triangle_min` | Bộ nhỏ nhất: 1 tam giác | |
| `s14_huge_plus_sand` | 1 mảnh rất to + 39 mảnh nhỏ | n = 1 |

---

### 3.10. `tests/test_verifier.py`: test cho verifier ✅

**Vai trò:** đảm bảo verifier chấm đúng. Nếu verifier sai thì mọi số liệu benchmark đều sai,
nên phần này rất quan trọng.

**Các nhóm test:**

| Nhóm | Kiểm tra |
|---|---|
| `ExampleFromStatement` | Ví dụ trong đề (2 mảnh R1 + hình tròn C1) cho n = 1, n = 2; output rỗng vẫn hợp lệ |
| `Shape` | Ví dụ xoay R1 90° trong đề; xoay góc bất kỳ thì được; bắt được mảnh bị lật, co giãn, sai thứ tự đỉnh, thiếu đỉnh |
| `Border` | Mảnh chạm mép thì được, ra ngoài quá sai số thì lỗi, kể cả hình tròn |
| `Gap` | Khe đúng 1 mm thì được, dưới 1 mm, cắt chéo, nằm trong nhau, lọt hốc lõm thì lỗi; có cả hình tròn và mảnh cùng bộ |
| `Sets` | Bộ thiếu hoặc thừa mảnh, mảnh lạ, output sai định dạng |
| `StressSolutions` | Lời giải dựng tay cho ca xoay chéo, ca khe đúng 1 mm; mọi file stress đúng cam kết input |
| `InputCheck` | Từ chối input có đỉnh theo chiều kim đồng hồ hoặc đa giác tự cắt |

**Chạy:**

```bash
python3 -m unittest discover -s tests -v
```

Kết quả lúc viết tài liệu: **35 test qua**.

---

### 3.11. Các file tài liệu ở gốc repo

| File | Vai trò |
|---|---|
| `CLAUDE.md` | Quy tắc cho trợ lý AI: luật đề, nguyên tắc kỹ thuật, cách làm việc |
| `AI_USAGE.md` | Khai báo mọi lần dùng AI. Thể lệ phạt tới 30 điểm nếu thiếu hoặc sai |
| `PROGRESS.md` | Bảng công việc, quyết định của team, kết quả benchmark, nhật ký hằng ngày |
| `document/` | Đề thi, thể lệ, hồ sơ đăng ký, báo cáo EDA |

---

## 4. Trạng thái hiện tại

| File | Số dòng | Trạng thái | Ghi chú |
|---|---|---|---|
| `solve.py` | 1 | ⬜ Khung | Chỉ có docstring |
| `src/io_json.py` | 1 | ⬜ Khung | Chỉ có docstring |
| `src/geometry.py` | 1 | ⬜ Khung | Chỉ có docstring |
| `src/placer.py` | 1 | ⬜ Khung | Chỉ có docstring; cần team chốt thuật toán |
| `src/timer.py` | 1 | ⬜ Khung | Chỉ có docstring |
| `src/verifier.py` | 555 | ✅ Có code | Còn so sánh với web checker của BTC |
| `scripts/benchmark.py` | 1 | ⬜ Khung | Chỉ có docstring |
| `scripts/draw_svg.py` | 194 | ✅ Có code | Dùng `verifier.verify` để tô đỏ mảnh lỗi |
| `scripts/gen_stress.py` | 263 | ✅ Có code | Đã sinh 14 ca vào `tests/stress/` |
| `tests/test_verifier.py` | 306 | ✅ Có code | 35 test qua |

**Tóm lại:** phần "kiểm tra" và "công cụ" đã xong, phần "giải" (solver) chưa bắt đầu.

**Thứ tự nên làm tiếp** (theo `PROGRESS.md`):

1. `io_json.py` và `geometry.py` (việc 3, 5), có test ví dụ R1 trong đề.
2. `timer.py` (việc 8).
3. `placer.py` bản đơn giản nhất + `solve.py` nối các bước (việc 9).
4. `benchmark.py` (việc 10) để có số liệu cho Hồ sơ Vòng loại.

**Chưa có:** file `requirements.txt`. Hiện code đã có chỉ dùng thư viện chuẩn. Nếu
`geometry.py` dùng Shapely thì cần thêm file này.
