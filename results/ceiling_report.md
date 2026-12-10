TRẠNG THÁI: XONG

# Đo trần thuật toán hiện tại theo thời gian — nhánh `cloud-ceiling`

Máy cloud 4 CPU (nproc = 4), mọi mức chạy `--jobs 3`, Python 3.13.14, numba 0.68.1, tập 40 file `results/eval_files.txt`.
Code solver = `cloud-wip` (**không sửa** `src/`, `solve.py`). Thêm 2 script đo: `scripts/ceiling_logs.py` (phân tích log `--verbose`),
`scripts/ceiling_summary.py` (gộp bảng các mức).

## Tóm tắt

- **n/cận trên gần như không đổi theo thời gian:** 105 s → 79,3 %, 300 s → 79,8 %, 600 s → 79,8 % (Σn/Σcận trên).
  n tb 22,55 → 22,70 → 22,70. Đường cong **đã bão hòa từ 300 s** (300 → 600: Δn = 0,00) nên không chạy mức 1200 s.
- **Kết luận: trường hợp "tăng ít" → nút thắt là CÁCH XẾP, không phải tốc độ.** Cho thời gian gấp 6 lần chỉ +0,15 bộ/file;
  tăng tốc GLS hay chạy song song (cùng thuật toán) có trần khoảng +0,2 bộ/file.
- BLF tất định và **hội tụ sau ~20 s ở cả 40 file, mọi mức** (cùng một kết quả: xen kẽ 21,23 + 38 bộ). Mọi thời gian thêm đều đổ vào
  **một lượt GLS co dải** (tb 1,5 lượt/file), và lượt đó dừng vì hết giờ ở 40/40 file khi dải vẫn còn dài ~6125 mm (trung vị, ~2 % thừa).
- 0 lỗi verifier ở cả 3 mức; thời gian thực tế = T − 9,7 s (đúng hạn nội bộ).

## 1. Kiểm tra điều kiện dừng (đọc code)

- `solve.py --time T`: hạn nội bộ `T − 10` s tính từ lúc process bắt đầu. Không có trần cứng nào khác.
- `scripts/benchmark.py`: `subprocess.run` không có timeout → chạy bao lâu cũng được.
- Pha BLF (`solve_layout`): hạn riêng = **60 %** thời gian còn lại (`blf_share = 0.6`). Dừng sớm khi:
  (1) **2 lần hỏng ở mục tiêu best+1** (`fails >= 2`, chỉ khi GLS chạy được); (2) tìm nhị phân hội tụ; (3) đạt cận trên.
  → Nếu dừng vì (1), phần còn lại của 60 % chuyển sang GLS (không bị bỏ phí).
- Pha GLS (`_strip_phase`): mỗi lượt đặt thêm 1 bộ trên dải 2L rồi `_compress` co dải về L.
  `_compress` lặp tới khi đạt L **hoặc hết giờ** (khi `resolve` hết tiến triển `patience` thì quay lại trạng thái cũ, giảm bước, rồi thử tiếp) → luôn dùng hết giờ nếu co chưa xong.
  Lượt GLS hỏng thì dừng hẳn (không thử bộ khác) — nhưng lượt hỏng chỉ xảy ra khi đã hết giờ.
  Dừng khác: số mảnh > `GLS_MAX_PIECES = 2500` (không áp dụng cho 40 file, tối đa ~1000 mảnh), BLF không đặt nổi 1 bộ trên dải 2L.
- Kết luận: thời gian thêm **được dùng thật** — trừ khi BLF hội tụ sớm (khi đó thời gian dư chuyển sang GLS, không mất).
  Điều kiện có thể làm thời gian thêm kém hiệu quả: BLF chỉ có 60 % và dừng sau 2 lần hỏng ở best+1; GLS không bao giờ quay lại BLF.
- Chạy thử `set_000547 --time 300 --verbose`: tổng 290,4 s (dùng hết giờ), n = 26. BLF hội tụ sau ~38 s (2 lần hỏng ở 27 bộ),
  rồi **một lượt GLS duy nhất dùng ~250 s** để co 27 bộ và vẫn hỏng (dải còn 6067 mm).

## 2. Số liệu

### 2.1 Theo mức thời gian (`results/ceiling_{105,300,600}.csv` + `.tsv`, log ở `results/ceiling_logs/{105,300,600}/`)

| Mức (s) | Nhóm | Số file | n tb | cận trên tb | n/cận trên (tb theo file) | Σn / Σcận trên | Tỉ lệ vải | Lỗi verifier | t tb (s) | t max (s) |
|---|---|---|---|---|---|---|---|---|---|---|
| 105 | a | 20 | 18,50 | 22,95 | 80,2 % | 80,6 % | 0,7673 | 0 | 95,3 | 95,5 |
| 105 | b | 20 | 26,60 | 33,95 | 78,1 % | 78,4 % | 0,7592 | 0 | 95,3 | 95,6 |
| 105 | tất cả | 40 | 22,55 | 28,45 | 79,1 % | 79,3 % | 0,7633 | 0 | 95,3 | 95,6 |
| 300 | a | 20 | 18,55 | 22,95 | 80,3 % | 80,8 % | 0,7687 | 0 | 290,3 | 290,4 |
| 300 | b | 20 | 26,85 | 33,95 | 78,9 % | 79,1 % | 0,7670 | 0 | 290,3 | 290,5 |
| 300 | tất cả | 40 | 22,70 | 28,45 | 79,6 % | 79,8 % | 0,7679 | 0 | 290,3 | 290,5 |
| 600 | a | 20 | 18,50 | 22,95 | 80,2 % | 80,6 % | 0,7674 | 0 | 590,3 | 590,6 |
| 600 | b | 20 | 26,90 | 33,95 | 79,0 % | 79,2 % | 0,7676 | 0 | 590,3 | 590,5 |
| 600 | tất cả | 40 | 22,70 | 28,45 | 79,6 % | 79,8 % | 0,7675 | 0 | 590,3 | 590,6 |

Ghi chú mức 600 s: lần chạy đầu bị dừng ở giới hạn 2 giờ của tác vụ nền sau 36 file; 4 file cuối (set_000329, 382, 543, 644)
chạy lại riêng (3 + 1 tiến trình song song, ít tranh CPU hơn một chút) rồi gộp vào `ceiling_600.csv`.

### 2.2 Đường cong n/cận trên theo thời gian (Σn/Σcận trên)

| Thời gian (s) | (a) | (b) | tất cả | n tb |
|---|---|---|---|---|
| 105 | 80,6 % | 78,4 % | 79,3 % | 22,55 |
| 300 | 80,8 % | 79,1 % | 79,8 % | 22,70 |
| 600 | 80,6 % | 79,2 % | 79,8 % | 22,70 |
| (tốt nhất của 3 lần chạy, mỗi file) | | | 80,0 % | 22,75 |

```
n/cận trên
80,0% |            ●---------------●
79,5% |      /
79,0% |   /
      | ●
      +----+-----------+---------------+---- giây
        105         300             600
```

### 2.3 Theo từng file

- 105 → 300 s: tăng ≥ 1 bộ: **6/40**, ≥ 2 bộ: 0, giảm: 0, Δn tb +0,15.
- 105 → 600 s: tăng ≥ 1 bộ: **7/40**, ≥ 2 bộ: 0, giảm: 1 (set_000600, 29 → 28), Δn tb +0,15.
- 300 → 600 s: tăng 2, giảm 2, Δn tb 0,00 → dao động ngẫu nhiên của GLS, không còn xu hướng.
- Mọi file tăng đều thuộc nhóm (b) trừ set_000700; nhóm (a) gần như không nhúc nhích.

| File | Nhóm | Cận trên | n 105s | n 300s | n 600s |
|---|---|---|---|---|---|
| set_000000 | a | 35 | 29 | 29 | 29 |
| set_000050 | a | 23 | 17 | 17 | 17 |
| set_000100 | a | 20 | 16 | 16 | 16 |
| set_000150 | a | 10 | 8 | 8 | 8 |
| set_000200 | a | 24 | 19 | 19 | 19 |
| set_000250 | a | 41 | 33 | 33 | 33 |
| set_000300 | a | 21 | 18 | 18 | 18 |
| set_000350 | a | 11 | 9 | 9 | 9 |
| set_000400 | a | 36 | 30 | 30 | 30 |
| set_000450 | a | 35 | 29 | 29 | 29 |
| set_000500 | a | 12 | 9 | 9 | 9 |
| set_000550 | a | 12 | 9 | 9 | 9 |
| set_000600 | a | 36 | 29 | 29 | 28 |
| set_000650 | a | 18 | 15 | 15 | 15 |
| set_000700 | a | 34 | 27 | 28 | 28 |
| set_000750 | a | 10 | 8 | 8 | 8 |
| set_000800 | a | 17 | 13 | 13 | 13 |
| set_000850 | a | 16 | 13 | 13 | 13 |
| set_000900 | a | 20 | 16 | 16 | 16 |
| set_000950 | a | 28 | 23 | 23 | 23 |
| set_000547 | b | 33 | 26 | 26 | 26 |
| set_000853 | b | 40 | 31 | 31 | 32 |
| set_000572 | b | 30 | 24 | 24 | 24 |
| set_000105 | b | 28 | 21 | 22 | 21 |
| set_000124 | b | 34 | 28 | 28 | 28 |
| set_000181 | b | 28 | 22 | 22 | 22 |
| set_000339 | b | 32 | 24 | 24 | 24 |
| set_000196 | b | 42 | 33 | 33 | 33 |
| set_000257 | b | 20 | 15 | 15 | 15 |
| set_000844 | b | 34 | 26 | 27 | 27 |
| set_000896 | b | 30 | 23 | 24 | 24 |
| set_000012 | b | 28 | 22 | 22 | 22 |
| set_000020 | b | 41 | 33 | 33 | 33 |
| set_000068 | b | 34 | 26 | 27 | 27 |
| set_000071 | b | 33 | 25 | 26 | 26 |
| set_000228 | b | 30 | 23 | 23 | 23 |
| set_000329 | b | 42 | 34 | 34 | 35 |
| set_000382 | b | 43 | 35 | 35 | 35 |
| set_000543 | b | 34 | 26 | 26 | 26 |
| set_000644 | b | 43 | 35 | 35 | 35 |

### 2.4 Từ log `--verbose`: bộ đến từ đâu, pha nào dừng vì sao (`results/ceiling_logs/T/phases.csv`)

| Mức | BLF xen kẽ (n tb) | BLF tìm mục tiêu thêm (tổng 40 file) | Pha BLF dùng (tb) | BLF dừng vì | GLS thêm (tổng) | Số file GLS thêm bộ | Lượt GLS tb | GLS dừng vì | Dải khi GLS hỏng: trung vị (≤ 6060 mm) |
|---|---|---|---|---|---|---|---|---|---|
| 105 | 21,23 | +38 | 19,0 s / 51 s cho phép | hội tụ (2 lần hỏng ở best+1): 40/40 | +15 | 13 | 1,4 | hết giờ: 40/40 | 6182 mm (3/40) |
| 300 | 21,23 | +38 | 18,6 s / 168 s | hội tụ: 40/40 | +21 | 18 | 1,5 | hết giờ: 40/40 | 6152 mm (2/40) |
| 600 | 21,23 | +38 | 19,9 s / 348 s | hội tụ: 40/40 | +21 | 20 | 1,5 | hết giờ: 40/40 | 6125 mm (11/40) |

("BLF tìm mục tiêu" = lượt nhắm ~80 % cận trên + tìm nhị phân + 2 lần thử ở best+1; thời gian còn lại khi BLF dừng: tb 76 s / 271 s / 570 s, tất cả dành cho GLS.)

Nhận xét:
1. **BLF không dùng thêm thời gian**: dừng sau ~20 s ở mọi mức (BLF tất định, lần thử lại chỉ đổi chỗ 2 loại mảnh kề nhau).
   Không phải phí thời gian theo nghĩa bỏ không — phần dư chuyển hết cho GLS.
2. **GLS dùng hết thời gian nhưng bão hòa**: thời gian ×6 chỉ thêm 6 bộ trên 40 file (15 → 21), và từ 300 → 600 s không thêm bộ nào.
   Lượt co dải cuối cùng ăn toàn bộ thời gian còn lại (vd set_000547 ở 300 s: một lượt 250 s, dải vẫn 6067 mm).
   Dải tiến dần về L (11/40 file còn thừa ≤ 1 % ở 600 s) nhưng không về tới 6000 mm.
3. Mỗi bộ thêm cần khoảng ~3,5 % chiều dài dải (1/28 bộ); GLS chỉ "lấy lại" được tối đa ~2 % → cách xếp nền BLF để lại quá ít chỗ.
4. Nút thắt vì vậy nằm ở **chất lượng cách xếp nền** (BLF) + GLS bị kẹt ở cực tiểu cục bộ, không ở tốc độ.

## 3. Kết luận

**Trường hợp "tăng ít" (79,3 % → 79,8 %, bão hòa ở 300 s) → nút thắt là CÁCH XẾP.**
Tăng tốc GLS gấp 3–6 lần (tương đương 300–600 s) chỉ đáng ~+0,15 bộ/file; chạy song song nhiều nhân với cùng thuật toán
(chọn tốt nhất nhiều lần chạy) có trần đo được ~+0,2 bộ/file (tốt nhất của 3 lần chạy: 22,75).

Điều kiện dừng gây phí thời gian: không có chỗ bỏ phí rõ ràng. BLF dừng sớm (2 lần hỏng) nhưng thời gian chuyển sang GLS. Chỗ kém hiệu quả là
GLS dồn hết thời gian vào **một** lượt co dải khi đã kẹt; ước lượng lợi ích nếu sửa (khởi động lại / đa dạng hóa) ≤ ~+0,2 bộ/file,
bằng phần chênh "tốt nhất của 3 lần chạy".

## 4. Đề xuất hướng cải tiến (để team chốt)

| # | Hướng | Ưu điểm | Nhược điểm | Ước lượng lợi ích |
|---|---|---|---|---|
| A | **Đổi/thêm chiến lược xếp nền**: cột mảnh dài xen kẽ 0°/180° để cạnh thon lồng nhau, ghép cặp theo cột, nhét mảnh nhỏ vào hốc sau cùng; chạy song song với BLF hiện tại, giữ cách tốt hơn | Nhắm đúng nút thắt (khe hình nêm giữa cột — xem `cloud_report.md` mục 3.1); BLF chỉ mất ~20 s nên có sẵn ~50 s để thử chiến lược khác | Tốn công nhất, phải tự viết; cần thử nhiều trên dữ liệu ngoài train (hình tròn, 30 loại) | Cao nhất: mỗi % mật độ ≈ +0,3 bộ/file; khoảng "thật" ước ~2 bộ |
| B | **Đa dạng hóa thay vì đào sâu**: khi GLS kẹt (không giảm dải sau X giây) thì dừng, chạy BLF với thứ tự/góc/bước quét khác làm nền mới, hoặc dùng nhiều nhân chạy các nền khác nhau | Dễ làm, ít rủi ro, tận dụng ~70 s GLS đang bị kẹt | Trần thấp nếu các nền vẫn cùng kiểu BLF; máy chấm có thể ít nhân | ~+0,1–0,2 bộ/file |
| C | **GLS mạnh hơn** (thay vì nhanh hơn): bước di chuyển lớn/đổi chỗ 2 mảnh, xoay nhiều góc hơn 4 góc, co dải theo vùng thừa thay vì cả dải | Có thể vượt cực tiểu cục bộ ~1–2 % đang kẹt | Khó điều chỉnh; dữ liệu cho thấy thêm thời gian GLS không giúp, nên phải đổi cách tìm chứ không chỉ tăng tốc | Chưa chắc; nếu đạt thì +0,2–0,5 |

Khuyến nghị (để team chốt): A là hướng chính, B làm nhanh song song vì rẻ. **Không** nên đầu tư riêng vào tăng tốc GLS.
Gợi ý ghi vào bảng "Quyết định của team" trong PROGRESS.md:
`| 10/12/2026 | Hướng cải tiến sau đo trần: (A) xếp nền mới / (B) đa dạng hóa / (C) GLS mạnh hơn — chọn: … | Đo trần: 105→600 s chỉ +0,15 bộ/file (79,3 % → 79,8 %), bão hòa ở 300 s | |`

## 5. Lệnh chạy lại

```bash
uv run python scripts/benchmark.py --list results/eval_files.txt --time 300 --jobs 3 --solver-args=--verbose \
  --out results/ceiling_300.csv --tsv results/ceiling_300.tsv
mkdir -p results/ceiling_logs/300 && cp results/outputs/ceiling_300/*.log results/ceiling_logs/300/
uv run python scripts/ceiling_logs.py results/ceiling_logs/300 300
uv run python scripts/ceiling_summary.py 105 300 600
```
(Lưu ý: `--solver-args --verbose` bị argparse hiểu sai, phải viết `--solver-args=--verbose`.)

## Gợi ý cho AI_USAGE.md (bảng "Nhật ký sử dụng")

```
| 10/12/2026 | scripts/ceiling_logs.py, scripts/ceiling_summary.py | Claude Code trên cloud | Sinh toàn bộ | Phân tích log --verbose (bộ từ BLF/GLS, lý do dừng) và gộp bảng nhiều mức thời gian | |
| 10/12/2026 | results/ceiling_report.md, results/ceiling_*.csv/tsv, results/ceiling_logs/ | Claude Code trên cloud | Sinh toàn bộ | Đo trần solver ở 105/300/600 s trên 40 file, kết luận nút thắt là cách xếp, đề xuất hướng cải tiến | |
```

## Gợi ý cho PROGRESS.md

- **Bảng công việc:** việc 11 (Tối ưu) giữ 🟡, ghi chú: "Đo trần: 105→600 s chỉ +0,15 bộ/file, nút thắt là cách xếp nền; chờ chốt hướng A/B/C".
  Việc 10 (`benchmark.py`) giữ 🟡, ghi chú thêm: "Có script phân tích log scripts/ceiling_logs.py".
- **Nhật ký hằng ngày — 10/12:**
  - Đã làm: (cloud) đo trần solver trên 40 file ở 105/300/600 s: n/cận trên 79,3 % → 79,8 % → 79,8 %; BLF hội tụ sau ~20 s ở mọi mức, GLS dùng hết giờ nhưng bão hòa.
  - Vướng: thêm thời gian / tăng tốc không giúp; GLS kẹt khi dải còn thừa ~2 %.
  - Ngày mai: team chốt hướng (A) chiến lược xếp nền mới (cột 0°/180° xen kẽ, nhét hốc) và/hoặc (B) đa dạng hóa nền khi GLS kẹt.
- **Kết quả benchmark (thêm dòng):**
  - `| 10/12/2026 | cloud-wip, đo trần 300 s (cloud 4 CPU, 3 luồng) | 40 | 22,70 (105 s: 22,55) | 76,8 % | 290,5 s | 0 |`
  - `| 10/12/2026 | cloud-wip, đo trần 600 s (cloud 4 CPU, 3 luồng) | 40 | 22,70 | 76,8 % | 590,6 s | 0 |`
