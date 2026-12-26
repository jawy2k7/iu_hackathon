# `giac_so_do` — Hệ thống chia đơn hàng & giác sơ đồ tự động (IT Hackathon 2026)

Hệ thống end-to-end cho ngành may mặc công nghiệp: đọc rập CAD chuẩn **AAMA/ASTM DXF**, tối ưu kế hoạch cắt đa size bằng **OR-Tools CP-SAT + Column Generation**, giác sơ đồ đa giác bất kỳ bằng lõi **C++ `nest`** của đội (hình học vector chính xác, khe tối thiểu $\ge 1{,}0005\text{ mm}$), kiểm chứng độc lập bằng `src/verifier.py`, và xuất thẳng ra **DXF (AAMA layer 4/8/13/14), SVG, HPGL/PLT** cùng bản ghi lưu vết phiên bản.

> Toàn bộ phụ thuộc chạy chính thức đều dùng giấy phép **MIT / BSD / Apache-2.0 / PSF-2.0** (không GPL/LGPL/AGPL), chạy hoàn toàn **offline**. Xem chi tiết tại [GIAY_PHEP.md](GIAY_PHEP.md).

---

## 1. Cài đặt & chạy nhanh (CLI)

### Yêu cầu môi trường
- Python 3.13 (`uv` quản lý `.venv` sẵn với chỉ 2 phụ thuộc trực tiếp: `ezdxf`, `ortools`).
- Trình biên dịch C++ (`g++` hoặc `clang++`) để dựng lõi `../solver_cpp/bin/nest`.

### Dựng lõi C++ & kiểm tra môi trường
```bash
# 1. Dựng lõi giác C++ (từ thư mục gốc repo giac-so-do/)
sh solver_cpp/build.sh

# 2. Cài môi trường Python & kiểm tra giấy phép (trong giac_so_do/)
cd giac_so_do
uv sync
.venv/bin/python scripts/kiem_giay_phep.py
```

### Chạy quy trình chia đơn + giác sơ đồ qua CLI
```bash
# Chạy nhanh với rập áo thun mẫu (tự sinh rap_mau.dxf nếu không truyền file rập)
.venv/bin/python -m giac --ra ket_qua/rap_mau

# Chạy với rập AAMA thật, bật tối ưu Bước 10 (Ridge + 2 pha + song song + cache)
.venv/bin/python -m giac ket_qua/gd3/dxf/set_000000_4size.dxf \
  --ra ket_qua/thu_quan \
  --uu-tien re_nhat \
  --giay 2.0 --giay-nhanh 1.0 --song-song 2 \
  --uoc-tinh-thong-minh --cache ket_qua/cache_quan

# Chạy có quy tắc vải Bước 9 (nghiêng canh sợi ±2°, bù co 2%, gom khối ép keo, chống lệch màu)
.venv/bin/python -m giac rap_xuong.dxf \
  --ra ket_qua/vai_dac_biet \
  --canh-soi nghieng_nhe --nghieng 2.0 \
  --do-co-x 0.02 --do-co-y 0.02 \
  --ep-keo TAY,TAY_LAT,VIEN_CO \
  --chong-lech-mau --ao-moi-doan 2

# Ghi đè nhiều tham số CauHinh từ JSON (don_hang, kho_vai, dai_toi_da, khe_rieng...)
.venv/bin/python -m giac rap_xuong.dxf --cau-hinh cau_hinh_don.json --ra ket_qua/don_01
```

**Các cờ CLI chính:**
- `rap` *(tùy chọn)*: đường dẫn file rập DXF AAMA; bỏ trống sẽ sinh rập áo thun mẫu.
- `--ra`: thư mục ghi đầu ra (`so_do_*.dxf`, `so_do_*.svg`, `so_do_*.plt`, `ke_hoach.json`).
- `--uu-tien {re_nhat, it_vai, it_ban}`: hàm mục tiêu chọn kế hoạch cắt.
- `--ti-le`: hệ số quy đổi đơn vị (`25.4` nếu file DXF dùng inch).
- `--cau-hinh`: file JSON ghi đè bất kỳ trường nào của `CauHinh`.
- `--giay`, `--so-lan-giac`, `--luong`: ngân sách thời gian/lượt giác/CPU cho `nest`.
- `--canh-soi`, `--nghieng`, `--do-co-x`, `--do-co-y`, `--ep-keo`, `--chong-lech-mau`, `--ao-moi-doan`: quy tắc vải Bước 9.
- `--cache`, `--song-song`, `--giay-nhanh`, `--uoc-tinh-thong-minh`: cơ chế tăng tốc Bước 10.

Mã thoát: `0` (kế hoạch hợp lệ, 0 lỗi verifier), `1` (verifier phát hiện lỗi), `2` (không có kế hoạch thỏa ràng buộc).

---

## 2. Bảy quy tắc vải công nghiệp (Bước 9 — `giac/quy_tac.py`)

Bảy quy tắc được bọc theo thứ tự bất biến trên lõi `nest`:
**bù độ co → nới khe riêng → gom khối ép keo → chia đoạn chống lệch màu → giác theo chiều vải → bung khối → tính lại chiều dài từ hình thật**.

| # | Quy tắc vải | Tham số `CauHinh` / cờ CLI | Cơ chế thực thi & đảm bảo hình học |
|---|---|---|---|
| 1 | **Vải một chiều** (nhung, tuyết, in chiều cố định) | `che_do_canh_soi="mot_chieu"` / `--canh-soi mot_chieu` | Gọi `nest --one-way`, chỉ cho góc `0°`, verifier khóa tập góc `(0.0,)`. |
| 2 | **Nghiêng canh sợi nhẹ** | `che_do_canh_soi="nghieng_nhe"`, `nghieng_toi_da` (`0–15°`) / `--nghieng` | Gọi `nest --grain --tilt t`, mở tập góc `{0, ±t, 180, 180±t}`, kiểm tra góc chính xác tới `1e-4°`. |
| 3 | **Bù độ co vải** (wash/nhiệt theo 2 chiều X/Y) | `do_co_x`, `do_co_y` (`0 ≤ c < 0,5`) / `--do-co-x`, `--do-co-y` | Phóng `kx = 1/(1-do_co_x)`, `ky = 1/(1-do_co_y)` đúng **1 lần** lên cả đường cắt và metadata AAMA (layer 4/8/13/14) trước vòng lặp, kiểm tra và xuất file. |
| 4 | **Khe riêng từng chi tiết** (chi tiết dễ tưa/vải nhạy cảm) | `khe_rieng: dict[str, float]` (qua `--cau-hinh`) | Nới đa giác ra ngoài bằng `noi_da_giac(hinh, extra/2)` (hình học vector thuần, bao trọn hình gốc), đặt lại bằng hình thật để đảm bảo khe thực $\ge \text{bien\_khe} + \text{extra}/2$ (hoặc $+\text{extra}$ giữa hai mảnh cùng nới). |
| 5 | **Cùng chiều theo từng áo** (vải hơi lệch ánh sáng giữa hai chiều) | `che_do_canh_soi="cung_chieu_ao"` / `--canh-soi cung_chieu_ao` | Gom toàn bộ chi tiết của một áo về cùng `0°` hoặc cùng `180°` bằng size tạm quay sẵn `~180` rồi giác một chiều; tự chọn phương án ngắn hơn (tất cả `0°` vs xen kẽ). |
| 6 | **Gom khối ép keo** (cổ, măng-sét, nẹp, tay...) | `nhom_ep_keo: tuple[str, ...]` / `--ep-keo A,B` | Đóng gói các chi tiết cần ép keo của mỗi áo thành khối chữ nhật nhỏ nhất (khe nội khối $\ge \text{bien\_khe}$), giác cùng sơ đồ rồi bung chính xác từng chi tiết con. |
| 7 | **Chống lệch màu theo đoạn (shading / zoning)** | `chong_lech_mau=True`, `ao_moi_doan` / `--chong-lech-mau --ao-moi-doan` | Chia sơ đồ thành các đoạn nối tiếp theo chiều dài (mỗi đoạn tối đa `ao_moi_doan` áo, khe liên đoạn $\text{bien\_khe} + 0{,}5\text{ mm}$), tái sử dụng kết quả cho các đoạn cùng tỷ lệ. |

---

## 3. Bốn cơ chế tăng tốc & chia đơn lớn (Bước 10)

| # | Cơ chế | Module | Tham số / cờ CLI | Tác dụng chính |
|---|---|---|---|---|
| 1 | **Ước tính hiệu suất thông minh (Ridge + LOO)** | `giac/uoc_tinh.py` | `dung_uoc_tinh_thong_minh=True` / `--uoc-tinh-thong-minh` | Thay hằng số lạc quan `+1%` bằng hồi quy Ridge 7 đặc trưng (số áo, $\log(1+\text{áo})$, số size, tỷ trọng size lớn nhất, số chi tiết, diện tích TB, tỷ lệ diện tích khung) + biên lạc quan co theo sai số bỏ-một-mẫu (LOO) → vòng lặp **dừng tự nhiên sớm**. |
| 2 | **Cache sơ đồ bền vững trên đĩa (SQLite WAL)** | `giac/cache.py` | `thu_muc_cache` / `--cache <dir>` | Khóa SHA-256 trên toàn bộ dữ liệu rập, tỷ lệ, khổ vải, quy tắc vải, `giay`, `seed` — **không phụ thuộc số lượng đơn hàng**. Đổi đơn hàng trên cùng mã rập tái sử dụng trực tiếp sơ đồ đã giác, an toàn đa luồng/đa tiến trình. |
| 3 | **Giác 2 pha + giác nhiều sơ đồ song song** | `giac/vong_lap.py` | `giay_nhanh`, `song_song_so_do` / `--giay-nhanh`, `--song-song` | Pha 1 lọc ứng viên với thời gian ngắn `giay_nhanh` và chạy song song `song_song_so_do` sơ đồ cùng lúc (chia đều luồng CPU); Pha 2 chỉ tinh chỉnh kỹ (`giay_moi_so_do`) các sơ đồ thực sự được chọn vào kế hoạch. |
| 4 | **Sinh cột cho đơn nhiều size (Column Generation)** | `giac/ke_hoach.py` | `dung_column_generation=True` (tự bật khi $\ge 6$ size hoặc $> 2000$ tổ hợp) | Thay vì liệt kê toàn bộ tỷ lệ (`7^10 = 282` triệu bộ cho 10 size), giải LP nới lỏng (GLOP) + bài toán cái túi quy hoạch động tìm cột chi phí rút gọn âm + CP-SAT ghép bàn nguyên. |

---

## 4. Xuất file CAD/Máy cắt & Lưu vết phiên bản (`giac/xuat.py`)

Mỗi sơ đồ trong kế hoạch được xuất đồng thời 3 định dạng từ tọa độ gốc (`float64`, áp đúng phép biến đổi cứng `(vt.goc, vt.tx, vt.ty)`):

1. **DXF (`so_do_i.dxf`, AutoCAD R2000, đơn vị mm)**:
   - Giữ tương thích 100% với `scripts/ve_ke_hoach.py`: khung vải trên layer `KHO_VAI`, mỗi `LWPOLYLINE` đường cắt trên layer `CAT` đi liền trước `TEXT` nhãn trên layer `CHU`.
   - Xuất đủ metadata **AAMA/ASTM** đã xoay/dời đồng bộ:
     - Layer `4`: dấu bấm (`POINT`, `dau_bam`).
     - Layer `8`: đường nội bộ (`LWPOLYLINE` hở/kín, `duong_noi_bo`).
     - Layer `13`: dấu dùi (`CIRCLE` bán kính `1,5 mm`, `dau_dui`).
     - Layer `14`: đường may (`LWPOLYLINE` hở/kín, `duong_may`).
2. **SVG (`so_do_i.svg`)**: hiển thị màu phân loại theo size, kèm nét đứt mỏng cho đường may/nội bộ và ký hiệu chấm/vòng tròn cho dấu bấm và dấu dùi (`data-layer="4|8|13|14"`).
3. **HPGL/PLT (`so_do_i.plt`, hàm `xuat_plt`)**: định dạng chuẩn máy in/máy cắt công nghiệp, tỷ lệ chính xác **`40` đơn vị HPGL = `1 mm`** (`0,025 mm/đơn vị`):
   - `IN;SP1;`: bút 1 vẽ khung khổ vải và toàn bộ đường cắt kín (`PUx,y;PD...;PU;`).
   - `SP2;`: bút 2 vẽ đường nội bộ, đường may, dấu chữ thập cho dấu bấm, hình thoi cho dấu dùi và nhãn `LB<tên size>\x03;`.
   - `SP0;PG;`: nhả bút và kết thúc trang.
4. **Lưu vết phiên bản (`luu_vet_ke_hoach` trong `ke_hoach.json`)**: ghi tự động mã băm **SHA-256** của file rập DXF, **SHA-256** của binary `solver_cpp/bin/nest`, commit `git_head`, dấu thời gian `thoi_gian_utc` (ISO-8601), `phien_ban` và danh sách `quy_tac` / `quy_tac_bat` để đảm bảo truy xuất nguồn gốc đầy đủ tại xưởng.

---

## 5. Kết quả thực đo Giai đoạn 1–3

### 5.1. Bộ dữ liệu kiểm chuẩn 10 đề thật phóng 4 size (`scripts/tao_bo_da_size.py`)
Chuyển 10 đề quần thực tế `set_000000, set_000100, ..., set_000900` từ `ITHackathon/train/` thành 10 file DXF chuẩn AAMA 4 size (`S: 0,92`, `M: 1,00`, `L: 1,08`, `XL: 1,16` tuyến tính; tỷ lệ diện tích = bình phương hệ số: `0,8464 / 1,0000 / 1,1664 / 1,3456`; hỗ trợ xấp xỉ hình tròn bằng đa giác ngoại tiếp 32 cạnh) lưu tại `ket_qua/gd3/dxf/`.
- Kết quả đọc ngược lại bằng `doc_rap(...)`: **10/10 file ĐẠT**, khớp 100% số loại mảnh, tổng số mảnh/bộ và diện tích từng chi tiết với **sai số tương đối lớn nhất $\le 2{,}46 \times 10^{-15}$** (`2,455e-15`, chi tiết tại `ket_qua/gd3/dxf/kiem_chung_da_size.csv`).

### 5.2. Số liệu thực nghiệm tổng hợp GĐ 1–3 (`scripts/do_gd3.py` → `ket_qua/gd3/so_sanh_gd3.csv`)

Tất cả các cấu hình đều được kiểm chứng bằng `src/verifier.py` với biên khe an toàn $\ge 1{,}0005\text{ mm}$ (**0 lỗi**).

| Giai đoạn / Nhóm | Kịch bản đo | Thời gian | Số lượt giác | Dừng tự nhiên | Vải / Chiều dài | Bàn | Hiệu suất | Verifier |
|---|---|---:|---:|:---:|---:|---:|---:|:---:|
| **GĐ 1 (chuẩn 8s)** | `rap_mau.dxf`, đơn 600 áo (`giay=8s, max=30`) | 206,8 s | 29 | Không | 351,59 m | 2 | 85,7% | **0 lỗi** |
| **GĐ 3 — Bước 10** | Cơ sở GĐ 1 (`+1%`, 1 pha, `giay=2s`, 600 áo) | 32,67 s | 19 | Không | 353,86 m | 2 | 85,16% | **0 lỗi** |
| **GĐ 3 — Bước 10** | **Tối ưu Bước 10 (lạnh)**: Ridge + 2 pha (1s/2s) + 2 luồng | **6,67 s** (**4,9×**) | **11** | **Có** | **353,77 m** | 2 | **85,18%** | **0 lỗi** |
| **GĐ 3 — Bước 10** | **Tối ưu Bước 10 (ấm — đổi đơn 660 áo)**, `hit=5, miss=0` | **0,75 s** (**43,6×**) | **3** | **Có** | 387,87 m *(0,588 m/áo)* | 2 | 85,03% | **0 lỗi** |
| **GĐ 3 — Đề thật** | `set_000000_4size.dxf` (6 loại, 12 mảnh/bộ, khổ 1,5 m) | 8,66 s | 15 | Có | 132,47 m | 2 | **82,71%** | **0 lỗi** |
| **GĐ 3 — Đề thật** | `set_000100_4size.dxf` (13 loại, 28 mảnh/bộ, khổ 1,5 m) | 7,01 s | 11 | Có | 240,68 m | 2 | **77,22%** | **0 lỗi** |
| **GĐ 3 — Đề thật** | `set_000200_4size.dxf` (7 loại, 17 mảnh/bộ, khổ 1,5 m) | 6,08 s | 9 | Có | 206,74 m | 2 | **75,20%** | **0 lỗi** |
| **GĐ 3 — Bước 9** | Vải trơn 2 chiều (`0°/180°`, sơ đồ `1S 1M 1L 1XL`) | 1,66 s | 1 | Có | 2,320 m | 1 | **86,91%** | **0 lỗi** |
| **GĐ 3 — Bước 9** | Vải 1 chiều (`0°`, sơ đồ `1S 1M 1L 1XL`) | 1,66 s | 1 | Có | 2,383 m | 1 | 84,59% | **0 lỗi** |
| **GĐ 3 — Bước 9** | Nghiêng canh sợi `±2°` (sơ đồ `1S 1M 1L 1XL`) | 1,66 s | 1 | Có | 2,337 m | 1 | 86,25% | **0 lỗi** |
| **GĐ 3 — Bước 9** | Độ co `2%` + ép keo (`TAY,TAY_LAT,VIEN_CO`) + chống lệch màu | 1,52 s | 1 | Có | 2,819 m | 1 | 74,46% | **0 lỗi** |

Biểu đồ so sánh GĐ 3 được lưu tại `../results/fig/giac_so_do_gd3_so_sanh.png` (biểu đồ GĐ 1 tại `../results/fig/giac_so_do_gd1.png`).

### 5.3. Giao diện Web tương tác & API ERP (Bước 12)
Chương trình cung cấp giao diện Web thuần thư viện chuẩn (`web/app.py`, không cài thêm gói ngoài) hỗ trợ nhập đơn hàng 1–12 size, chọn preset DXF (gồm bộ 10 đề train 4 size ở `ket_qua/gd3/dxf/`), bật đủ 7 quy tắc vải Bước 9 & 4 tăng tốc Bước 10, **kéo/xoay sửa tay chi tiết trực tiếp trên SVG** với kiểm định hình học tức thì qua `/api/recheck` (`src/verifier.py`), xuất 4 định dạng `.dxf`/`.svg`/`.plt`/`.json`, và cổng tích hợp báo giá tự động `POST /api/erp/quote`:
```bash
cd giac_so_do
uv run python -m web --port 8765
# Mở trình duyệt tại http://127.0.0.1:8765
```

Tab **Đề chung kết (JSON)** mở sẵn file đầu tiên trong `du_lieu_de/` và điền sẵn các giới hạn, nên vào trang là bấm chạy được. Thư mục này không nằm trong Git, mỗi máy tải một lần (chạy trong `giac_so_do/`):
```bash
git clone https://github.com/miqua2308/dataset-FinalHackathon.git du_lieu_de
```
Chưa tải thì vẫn chọn được file `.json` từ máy.

Hai việc làm được với file đề:
- **Kế hoạch cả đơn:** chia bàn cắt và giác mọi sơ đồ, hiện bảng kế hoạch cắt cùng 8 chỉ tiêu của đề. Nút **File kết quả nộp** tải JSON `markers`/`placements`; trang kiểm lại toàn bộ trước khi xuất và từ chối nếu còn lỗi.
- **Một sơ đồ theo tỷ lệ:** nhập số bộ từng cỡ (hoặc bấm **Phần mềm gợi ý**) để giác riêng một sơ đồ.

Di chuột (hoặc nhấn Tab) tới một ô, nút hay tiêu đề để xem ghi chú ngắn về phần đó.

### Chạy lại bộ kiểm thử & benchmark
```bash
cd giac_so_do
# Bộ unit test (GĐ 1, quy tắc vải Bước 9, tối ưu Bước 10, xuất AAMA/PLT/lưu vết & GĐ 3)
.venv/bin/python -m unittest discover -s tests -v

# Sinh lại 10 file DXF 4 size từ ITHackathon/train và kiểm chứng ngược
.venv/bin/python scripts/tao_bo_da_size.py

# Chạy lại benchmark GĐ 3 và vẽ biểu đồ PNG (dùng matplotlib từ uv cache, không sửa pyproject.toml)
.venv/bin/python scripts/do_gd3.py
MPLCONFIGDIR=/tmp/mpl uv run --offline --with matplotlib python scripts/do_gd3.py --chi-ve
```

---

### 5.4. Nâng cấp doanh nghiệp PPJ — Wave 1 (`C1 + C2 + C3`) & đối chứng `PPJ-Bench v1`

Wave 1 tích hợp đồng bộ 3 lớp (đã kiểm duyệt chéo, `205/205` unittest + E2E C1+C2+C3 + `12/12` gói sạch giấy phép):
- **Lõi C++ `solver_cpp/` (`C1`)**: hỗ trợ góc canh sợi riêng từng chi tiết (`allowed_angles` trong JSON + cờ CLI `--piece-rules`), mở rộng ghép cặp lồng hốc lõm (`fill < 0,72`, `grid_n = 9`), đặt tiếp xúc `contact_candidates()`, nén dải theo mật độ trục X 32 ô, đa dạng chiều ép `y_dir = ±1`, gỡ `swap_large()` giữa `separate()`. Ablation thực nghiệm đã loại bỏ các cơ chế gây chậm/tụt (`4-diag refine`, `kTipPenalty`, phình pole); giữ nguyên 100% tương thích ngược chế độ thi gốc (`a.sets == 0`, `set_000000` đạt **`n = 31`**).
- **Quy tắc PPJ & kế hoạch đa cuộn (`C2`)**: 6 trường mới trên `CauHinh` (`goc_chi_tiet`, `chu_ky_soc_x/y`, `dung_sai_soc`, `nhom_canh_soc`, `vung_loi_vai`), dataclass `CuonVai`/`NhomDoCo`, phân nhóm độ co Denim (`phan_nhom_do_co`, `chia_don_theo_nhom_do_co`), chia đơn đa khổ cuộn & lô màu CP-SAT (`chon_ke_hoach_da_kho`, `phan_bo_cuon_vai`, `toi_uu_da_cuon`, chia sẻ giác giữa lô màu — thực đo PO 560 quần Denim đạt `788,942 m`, đầu cây dư `0,88%`, `0` lỗi), kiểm định vector `kiem_vung_loi_vai`, `kiem_canh_soc` (wrap-around chu kỳ), `kiem_tra_da_cuon`.
- **CAD AAMA, CNC, ERP/CLI & Web UI (`C3`)**:
  - `doc_rap.py`: V/T-notch polyline layer `4`, mở đôi fold line trước khi giác, `ma_vai` (`CHINH`/`LOT`/`KEO`) + `tach_rap_theo_ma_vai`, đọc file nhảy size `.rul` (`doc_rap_kem_rul`), tự sửa đa giác tự cắt phình ra ngoài (`lam_sach_tu_cat_phinh_ngoai`, cờ `tu_sua_tu_cat`).
  - `xuat.py`: tối ưu thứ tự cắt CNC theo cửa sổ 1800 mm (`toi_uu_thu_tu_cat_cnc`, NN + 2-opt, giảm chạy không tải **`58,66–65,42%`**) & xuất ISO `.cut` (`xuat_iso_cut`).
  - `erp.py`, `__main__.py` & `web/`: báo giá nhanh `chay_pre_costing()` (`<60s`, so nhiều khổ), đối chứng `doi_chung_shadow_mode()` (nhập số liệu hoặc đọc DXF xưởng), 6 cờ CLI mới (`--piece-rules` ở `nest`; `--tu-sua-tu-cat`, `--rul`, `--ma-vai`, `--xuat-cut`, `--pre-costing`, `--goc-chi-tiet` ở `python -m giac`), và API/UI mới (`POST /api/precosting`, `POST /api/shadow-compare`, `POST /api/plan/multi-roll`, `POST /api/export` `dinh_dang="cut"`, vẽ vùng lỗi vải & lưới sọc trên SVG).

**Đối chứng `PPJ-Bench v1` Track 2 (PPJ-Core, 3 seed, 8 luồng, `285/285` PASS `verifier.py`, khe $\ge 1{,}0005\text{ mm}$):**

| Chế độ canh sợi | Trước (`sau_toi_uu`) | Sau (`wave1`) | Chênh hiệu suất | Phạt vải (vs 2c) Trước → Sau |
|---|---:|---:|---:|---:|
| 2 chiều (`0°/180°`) | 84,65% | **85,00%** | **`+0,35 đ%`** | `+0,00% → +0,00%` |
| Nghiêng `±1°` | 84,44% | **84,88%** | **`+0,44 đ%`** | `+0,25% → +0,15%` |
| Nghiêng `±2°` | 84,51% | **85,04%** | **`+0,53 đ%`** | `+0,15% → -0,06%` |
| Nghiêng `±3°` | 84,48% | **84,94%** | **`+0,46 đ%`** | `+0,18% → +0,07%` |
| Cùng chiều áo | 83,31% | **83,72%** | **`+0,41 đ%`** | `+1,70% → +1,59%` |
| 1 chiều (`0°`) | 81,52% | **82,04%** | **`+0,52 đ%`** | `+4,04% → +3,75%` |

Trên Track 1 ESICUP (23 cấu hình): **14 thắng / 0 hòa / 9 thua** — nổi bật `swim` (`hai_chieu` `+1,28 đ%`, `mot_chieu` `+1,72 đ%`, `nghieng_2` `+0,32 đ%`), `marques` (4/4 thắng: `+0,10..+0,40 đ%`), `dagli` (`hai_chieu` `+0,45 đ%`, `mot_chieu` `+0,35 đ%`).

### 5.5. Wave 2 → Wave 4, giao diện Swiss CAD & gói demo 25/12

**Chạy demo bằng 1 lệnh** (trong `giac_so_do/`, cần `uv sync` một lần trước đó):
```bash
sh scripts/chay_demo.sh            # đổi cổng: PORT=9000 sh scripts/chay_demo.sh
```
Lời thoại 3 phút và checklist 24h chung kết: [`docs/KICH_BAN_DEMO_3PHUT.md`](docs/KICH_BAN_DEMO_3PHUT.md).

| Đợt | Nội dung chính |
|---|---|
| **Wave 2 + 2.1** | Lõi C++ xếp né vùng lỗi vải (`--defects`) và khóa pha sọc/caro (`--repeat-x/-y/-tol`, `match_group`); nén 2 pha; tách mã vải `CHINH`/`LOT`/`KEO`; snap và lớp đường dao CNC trên giao diện |
| **Swiss CAD UI + Wave 3** | `SS-Opt` nén chặt sơ đồ có sẵn (`nest --init`), 6 chế độ góc xoay, khóa mảnh và giác phần còn lại, điểm nối vải (Splice Marks), cảnh báo lệch màu ngang khổ (Y-band), Pareto 3 mục tiêu |
| **Wave 4** | Tăng tốc vòng đánh giá C++ và tổ hợp `CORE` (`FLIP3` + `SEAT` + `SHARE1`) |
| **Wave 5** | **`Xuất báo cáo SX` 1-click** (`POST /api/export-report`): một file HTML A4 offline gồm KPI, Shadow Mode, Pareto, đa cuộn, bảng sơ đồ và SVG vector, bấm **In / Lưu PDF** để in; `so_sanh.py` tự vẽ biểu đồ SVG khi không có `matplotlib` |

**`PPJ-Core`, hiệu suất trọng số (Wave 4 so với Wave 2.1):**

| Chế độ canh sợi | Wave 4 | Chênh so với Wave 2.1 |
|---|---:|---:|
| 2 chiều (`0°/180°`) | **85,18%** | — |
| Nghiêng `±1°` | **85,14%** | `+0,18 đ%` |
| Nghiêng `±2°` | **85,17%** | `+0,13 đ%` |
| Nghiêng `±3°` | **85,26%** (`-0,10%` vải so với 2 chiều) | `+0,18 đ%` |
| Cùng chiều áo | **84,01%** | `+0,23 đ%` |
| 1 chiều (`0°`) | **82,41%** | `+0,32 đ%` |

- **`ESICUP`** (chênh so với Sparrow quy đổi khe 1 mm; Sparrow là trung bình 100 lần × 20 phút theo arXiv 2509.13329 Bảng 2, `nest` chạy khoảng 4 giây): `mao/chuan_esicup` **85,04%** (`-0,40 đ%`), `trousers/nghieng_2` **89,25%** (`-1,88 đ%`), `swim/nghieng_2` **73,78%** (`-3,61 đ%`; **`+1,28 đ%` so với Wave 2.1**), `shirts/hai_chieu` **84,60%** (`-4,03 đ%`). Trung bình **`+0,133 đ%`** so với Wave 2.1.
- **12 PO doanh nghiệp** (`48/48` PASS) so với Wave 2.1: vải 1 chiều giảm **`122,8 m` / `7,14 triệu VNĐ`** (0,28% chi phí, 11/12 PO rẻ hơn). Nghiêng nhẹ giảm `6,20 triệu`, 2 chiều `1,75 triệu`, cùng chiều áo `0,20 triệu`, đều trong khoảng sai số đo. Bản trước ghi `245,5 m` / `15,29 triệu` vì cộng bốn chế độ của cùng 12 PO.
- **Tốc độ lõi**: `evals/s` **`+13,0%`** (`631k → 713k`).
- **Kiểm định Wave 4**: `333/333` PPJ-Bench v1, ASan/UBSan `6/6`, stress + train `15/15`, unittest Python `255/255`, `12/12` gói sạch giấy phép.

---

## 6. Thiết kế Giai đoạn 4–5 — Canh sọc, Caro & Hoa văn lớn trong lõi C++ GLS

### Phạm vi còn lại (~6% đơn hàng xưởng may)
Bảy quy tắc vải của Bước 9 đã xử lý trọn vẹn nhóm **vải trơn, vải có chiều tuyết/in 1 chiều, vải co rút, ép keo và chống lệch màu** (~94% đơn hàng sản xuất thực tế) bằng tiền/hậu xử lý hình học trên lõi `nest`. Wave 1 đã bổ sung **kiểm định vector (`kiem_vung_loi_vai`, `kiem_canh_soc`) và hiển thị trực quan trên Web UI**. Phần **~6% còn lại** thuộc nhóm **vải có chu kỳ họa tiết** (sọc dọc, sọc ngang, caro 2 chiều, hoa văn lớn theo khổ/panel) và **vải có vùng lỗi cục bộ**: để **tự động xếp né lỗi và khóa pha khi giác**, các ràng buộc này cần đưa trực tiếp vào vòng tìm kiếm của lõi C++ GLS (mục tiêu Wave 2).

### Kiến trúc mở rộng lõi `solver_cpp/` (GLS + NFP)

1. **Mở rộng dữ liệu đầu vào (AAMA DXF & JSON lõi `nest`)**:
   - Đọc thêm điểm canh hoa văn (`match_points` trên layer AAMA 11/12 hoặc thuộc tính DXF) và tham số chu kỳ vải trong `CauHinh`: `chu_ky_soc_x` ($P_x$, mm), `chu_ky_soc_y` ($P_y$, mm), `pha_goc` $(\phi_x, \phi_y)$, `dung_sai_canh_soc` ($\varepsilon$, thường `0,5–1,0 mm`), cùng danh sách `vung_loi_vai` (đa giác/hình chữ nhật vùng lỗi từ máy soi vải).
   - Truyền trực tiếp vào JSON của `nest` dưới các trường tùy chọn `pattern_repeat`, `match_anchor` trên từng mảnh và `fixed_obstacles` cho vùng lỗi vải.

2. **Giai đoạn 4 — Canh sọc 1 chiều & Caro 2 chiều (cắt lưới trên vùng hợp lệ NFP)**:
   - Với một mảnh có điểm neo sau khi xoay góc $\theta$ là $(a_x, a_y)$, vị trí đặt $(t_x, t_y)$ phải thỏa điều kiện đồng pha:
     $$(t_x + a_x) \equiv \phi_x \pmod{P_x} \quad \text{(sọc ngang)}, \qquad (t_y + a_y) \equiv \phi_y \pmod{P_y} \quad \text{(sọc dọc)}.$$
   - Trong `solver_cpp`, khi GLS đánh giá các vị trí đặt ứng viên từ vùng khả thi **IFP $\setminus \bigcup \text{NFP}$**:
     - **Sọc 1 chiều ($P_x > 0$ hoặc $P_y > 0$)**: lấy giao trực tiếp giữa tập đường thẳng song song $x = \phi_x - a_x + k P_x$ (hoặc $y = \phi_y - a_y + m P_y$) với các cạnh IFP/NFP — chi phí $O(|E_{\text{NFP}}|)$ trên mỗi đường sọc, giữ nguyên **100% hình học vector chính xác**, không rời rạc hóa bằng bitmap.
     - **Caro 2 chiều ($P_x > 0, P_y > 0$)**: ứng viên rút gọn về các nút lưới $(k P_x + \phi_x - a_x,\, m P_y + \phi_y - a_y)$ nằm trong IFP (hoặc vùng nới dải $\pm \varepsilon$ quanh nút lưới), kiểm tra va chạm vector theo NFP và dùng cùng cơ chế trọng số GLS để thoát tối ưu cục bộ.
   - Mở rộng `src/verifier.py` kiểm chứng độc lập sai lệch pha $\min(|r|, P - |r|) \le \varepsilon$ song song với ràng buộc khe $\ge 1{,}0005\text{ mm}$.

3. **Giai đoạn 5 — Hoa văn lớn, khớp cặp tương đối & tránh lỗi vải**:
   - **Tránh lỗi vải cục bộ (fabric flaw avoidance)**: chèn các đa giác `fixed_obstacles` vào trạng thái khởi tạo của GLS như những mảnh cố định không được dịch chuyển; NFP đối với vùng lỗi chỉ tính một lần lúc nạp đề.
   - **Khớp cặp tương đối (relative pair matching)** cho túi áo–thân trước, tay–thân hoặc hai nửa thân đối xứng: không khóa pha tuyệt đối mà yêu cầu hiệu pha của cặp $(A, B)$ triệt tiêu theo mô-đun $P_x, P_y$. Bổ sung nước đi ghép cặp (*coupled neighborhood move*) và hệ số phạt lệch pha trong hàm năng lượng GLS, giảm dần về `0` ở pha tinh chỉnh cuối.
   - **Tích hợp toàn hệ thống**: đưa toàn bộ tham số chu kỳ hoa văn vào khóa băm của `giac/cache.py` và bản ghi `luu_vet_ke_hoach` trong `giac/xuat.py`, đồng thời vẽ lưới sọc/caro bán trong suốt lên file `.svg` để kỹ thuật viên xưởng đối chiếu trực quan trước khi cắt.
