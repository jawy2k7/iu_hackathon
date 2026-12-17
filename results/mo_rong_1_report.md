# Mở rộng 1 (MR1): Báo cáo Thực nghiệm & Kiểm chứng (Mức 2)

> **Ngày lập:** 16/12/2026  
> **Phạm vi:** Cài đặt đầy đủ `src/ext/multi_sheet.py`, `scripts/ext/make_multi.py`, `scripts/ext/solve_multi.py`, `scripts/ext/plot_mr1.py`; kiểm chứng độc lập trên **Bước 0 (`20` đề chỉnh)** và **`50` đề kiểm chứng độc lập (`val50`) × `3` kịch bản (`S1`, `S2`, `S3`) = `170` bài toán đa tấm**, **0 lỗi verifier** ở biên an toàn `gap = 1,0005 mm`.  
> **Quy tắc tách dữ liệu:** Tinh chỉnh & Bước 0 chạy riêng trên `20` đề đầu của `Dev-30` (`eval20`). Toàn bộ số liệu báo cáo bên dưới đo trên **`50` đề đầu của `Holdout-100` (`val50`)** — hoàn toàn không trùng lặp.

---

## 1. Kết quả Bước 0 (`20` đề `eval20`, `K = 3` tấm `6000 × 1500` giống nhau)

Đúng theo quy trình kiểm chứng sớm ở mục 2.4 của đề bài giao việc (đo trước khi đầu tư sâu cho kịch bản tấm lớn giống nhau):

| Chỉ số (`step0`, `20` đề `eval20`) | Không tách (Bước A) | Cho tách (Bước A + B + C) | Chênh lệch (`Δ`) |
| :--- | :---: | :---: | :---: |
| Số lượt hợp lệ (`gap = 1,0005 mm`) | `20 / 20` | `20 / 20` | **0 lỗi** |
| Tổng số bộ (`Σn`) / Cận trên N4 (`1.032`) | `783` | `783` | **`+0` (`0/20` đề)** |
| Hiệu suất vải trung bình (`util`) | `74,03%` | `74,03%` | `+0,00 pp` |

**Chẩn đoán hình học định lượng (giải thích sự khác biệt so với dự đoán N6 cũ):**
- Dự đoán N6 trước đây dựa trên bố cục yếu đời đầu (`v1`) có đuôi trống phải trung bình `95 mm`. Khi thay bằng lõi C++20 GLS nén sát biên (`set_000742`: `max_x = 6000,0 mm`, đuôi `0,0 mm`; `set_000793`: đuôi `5,7 mm`; `set_000157`: đuôi `34,9 mm`), khoảng trống còn lại bị phân mảnh nhỏ hơn nhiều so với bề rộng tối thiểu của mảnh thân quần lớn nhất (`187–242 mm`), nên không thể đặt thêm trọn vẹn 1 mảnh thân quần vào bất kỳ tấm nào trong 3 tấm giống nhau.
- **Kết luận Bước 0:** Chuyển trọng tâm sang các kịch bản có **khúc vải tồn khác cỡ (`S2`, `S3`)** — đồng thời phát hiện thêm 1 cải tiến quan trọng cho Bước B khi có mặt tấm lớn `6000 × 1500` bên cạnh khúc tồn (`S2`): phải sắp xếp ưu tiên tấm theo **tỉ lệ diện tích trống (`free_ratio = free_area / (L·W)`)** thay vì diện tích trống tuyệt đối `free_area` (tránh để tấm `6000 × 1500` đã bão hòa `74%` nhưng còn `2,34 m²` khe vụn bị quét trước các khúc tồn đang trống rỗng `1,5 m²`), kết hợp cache cặp `(sheet, piece)` đã thử không lọt và vector hóa `preload` bằng `shapely.contains_xy`.

---

## 2. Kết quả kiểm chứng chính thức trên `50` đề độc lập (`val50` × `S1`, `S2`, `S3`)

**Cấu hình đo:** `seed = 2026`, `4` luồng, backend Bước A dùng lõi C++ (`G_SAFE = 1,0005 mm`), Bước B dùng `ResidualPacker` hình học vector chính xác (`Shapely 2.1.2`, biên nội bộ `1,00065 mm`), kiểm định 100% qua hàm bọc `verify_multi(..., gap=1.0005)` (không sửa `src/verifier.py`).

| Kịch bản | Mô tả tấm vải | Hợp lệ (`gap=1,0005`) | `Σn` Không tách | `Σn` Cho tách | Tổng `Δ` (`TB/đề`) | Đề thắng | Cận N4 tách (`n / UB`) | Hiệu suất Không tách → Cho tách | Bộ tách TB | Thời gian TB (`Max`) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`S1`** | `3` tấm `6000 × 1500` | **`50/50`** | `2.457` | **`2.458`** | `+1` (`+0,02`) | `1 / 50` (`2%`) | `3.230` (`76,10%`) | `73,40% → 73,44%` (**`+0,03 pp`**) | `0,02` | `7,35 s` (`9,65 s`) |
| **`S2`** | `1` tấm `6000×1500` + `3` khúc `800–2500×1500` | **`50/50`** | `1.446` | **`1.454`** | **`+8` (`+0,16`)** | `8 / 50` (`16%`) | `1.975` (`73,62%`) | `69,77% → 70,29%` (**`+0,51 pp`**) | `0,16` | `9,65 s` (`11,18 s`) |
| **`S3`** | `5` khúc tồn nhỏ `600–1500 × 1000–1500` | **`50/50`** | `485` | **`522`** | **`+37` (`+0,74`)** | **`29 / 50` (`58%`)** | `748` (`69,79%`) | `58,69% → 65,12%` (**`+6,43 pp`**) | `0,74` | `5,29 s` (`9,37 s`) |

- **Khe nhỏ nhất thực đo trên toàn bộ `150` lượt chạy (`S1`, `S2`, `S3`):** `min_gap = 1,000500 mm` — **0 lỗi verifier ở mọi tấm**, **0 trường hợp tụt điểm** (`n_tách ≥ n_không_tách` 100% theo định lý N2).
- **Phân phối `Δ` trên `val50`:**
  - `S1`: `{+0: 49, +1: 1}` (ca thắng: `set_000119.json`, `42 → 43` bộ, `+1,7 pp`).
  - `S2`: `{+0: 42, +1: 8}` (nổi bật: `set_000086` `13 → 14` bộ `+5,1 pp`; `set_000478` `17 → 18` `+3,8 pp`; `set_000380` `17 → 18` `+3,7 pp`; `set_000275` `19 → 20` `+3,5 pp`).
  - `S3`: `{+0: 21, +1: 22, +2: 6, +3: 1}` — **gần 60% số đề thu hồi thêm từ `+1` đến `+3` bộ hoàn chỉnh** từ các khúc vải tồn mà chế độ không tách buộc phải bỏ phí!

### Biểu đồ so sánh `Δ` và mức tăng hiệu suất vải theo kịch bản

![Biểu đồ Δ và hiệu suất vải theo kịch bản S1, S2, S3](mr1_fig_delta.svg)

---

## 3. Phân tích các ca nổi bật & Sơ đồ cắt thực tế (`K` tấm đặt cạnh nhau)

### Top 5 ca thu hồi vải tồn ấn tượng nhất ở kịch bản `S3` (`5` khúc tồn nhỏ)

| File (`val50`) | Kích thước 5 khúc tồn (`L × W`, mm) | Không tách → Cho tách | `Δ` (bộ tách) | Cận N4 | Hiệu suất Không tách → Cho tách | Mức tăng |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **`set_000256.json`** | `1205×1244; 956×1452; 677×1176; 983×1490; 1361×1193` | `4 → 7` | **`+3`** (`3`) | `10` | `37,8% → 66,2%` | **`+28,4 pp`** |
| **`set_000380.json`** | `1268×1419; 977×1449; 624×1014; 959×1271; 694×1020` | `4 → 6` | **`+2`** (`2`) | `9` | `42,1% → 63,2%` | **`+21,1 pp`** |
| **`set_000082.json`** | `765×1454; 800×1343; 1085×1172; 851×1241; 698×1014` | `4 → 6` | **`+2`** (`2`) | `10` | `38,3% → 57,4%` | **`+19,1 pp`** |
| **`set_000307.json`** | `932×1056; 1168×1462; 929×1186; 1008×1206; 950×1175` | `7 → 9` | **`+2`** (`2`) | `12` | `54,9% → 70,6%` | **`+15,7 pp`** |
| **`set_000448.json`** | `1082×1001; 1436×1177; 948×1388; 891×1110; 1130×1114` | `7 → 9` | **`+2`** (`2`) | `13` | `52,1% → 67,0%` | **`+14,9 pp`** |

*Lưu ý bẫy `W > L` (mục 2.7):* Trên `set_000256.json` (kịch bản `S3`), có tới **4/5 khúc tồn mang dạng đứng `W > L`** (`1205×1244`, `956×1452`, `677×1176`, `983×1490`). Bộ xử lý tự động hoán đổi `(W, L)` khi giải đơn tấm rồi quay cứng $+90^\circ$ (`det = +1`, không lật gương) và đạt `0` lỗi Procrustes + `0` lỗi khe cắt.

### Sơ đồ thực tế Kịch bản `S3` (`set_000256.json`: `4 → 7` bộ, `Δ = +3`, `+28,4 pp` hiệu suất)
*(Các mảnh màu dịu là `4` bộ nguyên nằm trọn từng tấm; các mảnh tô đậm viền dày là `3` bộ tách liên tấm do Bước B thu hồi từ khoảng trống của cả 5 khúc tồn.)*

![Sơ đồ K tấm S3 — set_000256](mr1_fig_layout_s3.svg)

### Sơ đồ thực tế Kịch bản `S2` (`1` tấm lớn `6000×1500` + `3` khúc tồn)

![Sơ đồ K tấm S2](mr1_fig_layout_s2.svg)

---

## 4. Tệp CSV kết quả chuẩn & Cách tái lập

Toàn bộ kết quả được xuất đúng 8 cột chuẩn của `scripts/benchmark.py` (`file,n_ub,time_s,n,valid,utilization,WA,error`) kèm bảng chi tiết MR1 trong thư mục `results/`:
- `mr1_step0_s1_{detail,nosplit,split}.csv` (Bước 0 — `20` đề `eval20`)
- `mr1_val50_{s1,s2,s3}_{detail,nosplit,split}.csv` (Kiểm chứng `50` đề `val50`)
- `mr1_val50_summary.json`

### Lệnh kiểm thử & tái lập
```bash
# 1. Chạy unit test (ví dụ tay N5, bẫy W > L, verify_multi bắt lỗi, test khói S3)
python tests/test_multi_sheet.py

# 2. Sinh 1 đề đa tấm bất kỳ & giải đơn lẻ
python scripts/ext/make_multi.py dataset/train/set_000256.json --scenario S3 -o tmp_s3.json
python scripts/ext/solve_multi.py --mode single --input tmp_s3.json --output tmp_s3_out.json --time-s1 9.0

# 3. Chạy lại toàn bộ benchmark 50 đề x 3 kịch bản và xuất lại 4 hình SVG
python scripts/ext/solve_multi.py --mode bench --time-s1 5.0 --time-s2 10.0 --time-s3 9.0 --threads 4 --seed 2026
python scripts/ext/plot_mr1.py --summary results/mr1_val50_summary.json --results-dir results --tag val50
```

---

## 5. Đề xuất bước tiếp theo (Mức 3 — khi team chốt `[TEAM CHỐT]`)

1. **Bước D (xếp toàn cục không giữ bố cục Bước A):** Trong `S3`, hiệu suất đã tăng vọt `+6,43 pp` lên `65,12%` (`69,79%` cận N4), và vẫn còn dư địa `+5–10 pp` nếu chuyển sang Bước D (xếp đồng thời $N$ bộ từ đầu qua $K$ khúc tồn, tìm nhị phân $N$, cho phép nhóm các mảnh lớn cùng cỡ vào khúc to và mảnh nhỏ vào khúc nhỏ giống ví dụ N5 `A+A` / `B+B`).
2. **Tích hợp vào `solve.py` (khi team chốt lõi `mihu/solver_cpp` và biên `1,0001` vs `1,0005 mm`):** Nếu đầu vào không có khóa `"sheets"`, `solve.py` giữ nguyên 100% hành vi vòng loại; nếu có `"sheets"`, tự chuyển qua `src/ext/multi_sheet.py`.
