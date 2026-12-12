# Quy trình đo và ngưỡng quyết định

Team thống nhất ngày 11/12/2026. Mọi thay đổi thuật toán đều đi qua 3 bước dưới đây trước khi được đổi thành mặc định.

**Vì sao phải có quy trình này.** Danh mục cấu hình BLF (portfolio) hơn 10 bộ trên 40 file `eval_files.txt` khi chạy trên cloud.
Nhưng trên Kaggle 1000 file, nó chỉ ngang với bản tắt GLS (17,96 so với 17,97 bộ/file).
Lý do: các cấu hình được chọn bằng chính 40 file đó, nên mức lợi đo trên 40 file này bị thổi phồng.

## Ba bộ file, ba vai trò

| Bộ file | Dùng để | Không dùng để |
|---|---|---|
| `results/eval_files.txt` (40 file) + bộ stress (`scripts/gen_stress.py`) | dò lỗi, tinh chỉnh tham số, chọn cấu hình | báo cáo mức lợi |
| `results/val100_files.txt` (100 file, không trùng 40 file trên) | lọc nhanh trên cloud, xem có đáng đẩy lên Kaggle không | tinh chỉnh tham số |
| Kaggle 1000 file | quyết định đổi mặc định | — |

`val100` được lấy ngẫu nhiên theo tầng n_ub, với tỉ lệ đúng như trong 1000 file.
Đo bằng bản nogls trên Kaggle, `val100` cho n/ub 0,807 và tỉ lệ dùng vải 0,773, bằng đúng giá trị trên cả 1000 file.

## Mức nhiễu (đo từ các lần chạy Kaggle 1000 file)

- Hai thuật toán khác nhau nhưng có số bộ trung bình ngang nhau (`iu-pf-g0` và nogls) lệch nhau trung bình 0,41 bộ ở mỗi file (độ lệch chuẩn).
  - Trên 1000 file, sai số chuẩn của Δ trung bình là **0,013 bộ/file**.
  - Trên 100 file, độ lệch chuẩn của tổng Δ là **~4 bộ**. Trên 40 file là ~2,6 bộ.
- Hai bản gần như giống hệt nhau (lgbm và cloud-wip) chỉ lệch 0,19 bộ/file.
- Hệ quả: lợi +7 bộ trên 40 file chưa chứng minh được gì. Chỉ số liệu 1000 file mới đủ để quyết định.

## Bước 1: lọc nhanh trên cloud (`val100`)

```bash
# chạy mốc (mặc định hiện tại) và bản thử trên CÙNG máy, trong CÙNG phiên (~55 phút mỗi lần với --jobs 3)
uv run python scripts/benchmark.py --list results/val100_files.txt --time 105 --jobs 3 \
    --solver-args="<tham số mốc>" --out results/val100_<moc>.csv
uv run python scripts/benchmark.py --list results/val100_files.txt --time 105 --jobs 3 \
    --solver-args="<tham số thử>" --out results/val100_<ten>.csv
uv run python scripts/portfolio_compare.py results/val100_<moc>.csv results/val100_<ten>.csv
```

Không so với CSV cũ chạy trên máy khác. Tốc độ máy làm số bộ lệch đến 0,2–0,4 bộ/file.

| Kết quả trên `val100` | Làm gì |
|---|---|
| Δ ≥ **+4 bộ**, 0 lỗi, max < 100 s, stress 0 lỗi | đẩy lên Kaggle |
| 0 < Δ < +4 | chỉ đẩy khi Kaggle còn chỗ trống (tối đa 5 kernel, mỗi lần ~7 giờ) |
| Δ ≤ 0 | bỏ, trừ khi có lý do rõ ràng (ghi lý do vào báo cáo) |

## Bước 2: quyết định trên Kaggle 1000 file

- Đẩy kernel bằng cách thêm một dòng vào `scripts/kaggle/queue.txt`; GitHub Actions sẽ tự đẩy (xem `scripts/kaggle/README.md`, mục 1b).
- Mốc hiện tại là kernel `iu-port-nogls`, đạt **17,967 bộ/file**, 0 lỗi, max 98,9 s. Kết quả từng file của mốc nằm ở `results/kaggle_nogls_1000.csv`.
  - Kernel này chạy cloud-wip với cờ `--no-gls` (lấy từ nhánh thử cờ port).
  - Trên nhánh này, cấu hình tương đương là `--portfolio off --no-gls` (một cấu hình `goc`, BLF chạy tới hạn, không GLS; kiểm chứng ở `results/val_report.md`).
    Lưu ý: `--gls-share 0` **không** tắt GLS (cấu hình đầu vẫn chỉ được 60 % giờ, phần còn lại chạy GLS).
- So từng file với mốc:

  ```bash
  uv run python scripts/portfolio_compare.py results/kaggle_nogls_1000.csv <result.csv> \
      --bo results/eval_files.txt --bo results/val100_files.txt
  ```

- **Chỉ đổi mặc định khi đạt cả bốn điều kiện:**
  1. Δ ≥ **+0,03 bộ/file** trên 1000 file. Mức này bằng ~2,3 lần sai số chuẩn.
  2. Dòng "sạch" (860 file, đã bỏ các file dùng để tinh chỉnh và lọc) vẫn có Δ dương.
  3. 0 lỗi verifier.
  4. max ≤ 105 s.
- Kaggle chạy 4 tiến trình trên máy 4 CPU, có thể chậm hơn máy chấm.
  Ta quyết định theo số Kaggle, tức là theo máy chậm. Ngoài ra, thay đổi không được kém đi trên `val100` khi chạy trên cloud (máy nhanh).

## Ghi kết quả

**Bắt buộc có hình** (team thống nhất ngày 11/12/2026). Mọi báo cáo hiệu quả của mô hình hay cấu hình phải nhúng ít nhất bộ hình chuẩn:

```bash
uv run --with matplotlib python scripts/plot_compare.py <mốc.csv> <bản thử 1.csv> [<bản thử 2.csv> ...] \
    --labels "mốc,thử 1,thử 2" --out results/fig/<tên>.png [--bo results/eval_files.txt] [--nguong 0.03]
```

Ảnh gồm 3 ô:
1. Δ bộ/đề so với mốc, có khoảng tin cậy 95 % và vạch ngưỡng (`--nguong`; với val100 dùng 0.04 = +4 bộ/100 đề).
2. Số đề hơn / kém so với mốc.
3. Thời gian chạy: trung vị, P99, lớn nhất, có vạch 100 s.

Đánh giá thành phần AI thì thêm hình dự đoán so với thực tế và phân bố sai số.

**Hình sơ đồ xếp thật** (bắt buộc, thêm 11/12/2026): ngoài hình số liệu, báo cáo phải có ảnh xếp thật trên tấm vải,
mốc và bản thử cạnh nhau trên cùng đề, để thấy bản thử xếp khác ở đâu:

```bash
uv run --with matplotlib python scripts/plot_layouts.py <mốc.csv> <bản thử.csv> --labels "mốc,thử" \
    --out results/fig/<tên>_xep.png [--files set_000502,set_000285]
```

- Không có `--files` thì tự chọn tối đa 3 đề: bản thử hơn mốc nhiều nhất, kém nhiều nhất, và một đề bằng mốc.
- Cần file kết quả `results/outputs/<tên CSV>/<đề>.out.json` do `benchmark.py` ghi (thư mục này không commit).
  Kaggle không trả file này: chạy lại 2–3 đề đó bằng `benchmark.py --list` ở máy hoặc cloud rồi vẽ.
- Một đề lẻ, cần phóng to hay xem nhãn bộ: `scripts/draw_svg.py input.json output.json --labels`.
- Ví dụ: `results/fig/val100_R2_mbr_nogls_xep.png` (nogls và góc MBR tắt GLS trên set_000502, set_000285).
Nhúng ảnh vào báo cáo bằng `![mô tả](fig/<tên>.png)`. Ví dụ: `results/fig/kaggle_1000_so_nogls.png`.

Mỗi lần đo cần ghi:
- commit và lệnh chạy;
- máy chạy (cloud hay Kaggle) và số `--jobs`;
- Δ tổng, Δ/file, số file hơn / kém;
- max thời gian và số lỗi.

Kết quả của bước 2 ghi vào bảng "Kết quả benchmark" trong `PROGRESS.md`. Theo quy tắc trong `CLAUDE.md`, Claude chỉ được gợi ý nội dung ghi; người trong team tự dán vào.
