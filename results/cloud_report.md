# Báo cáo chạy trên cloud (Claude Code) — nhánh `cloud-wip`

> Bản nháp, cập nhật sau mỗi mục. Máy cloud: 4 CPU (nproc = 4), Python 3.13.14, numba 0.68.1.
> Mọi số đo trước/sau trong báo cáo này đo lại trên chính máy cloud (không so trực tiếp với số Kaggle).

## Môi trường và số đo gốc

- `git checkout cloud-wip`, `uv sync` (Python 3.13.14, numba 0.68.1, numpy 2.5.5), dataset clone vào `../ITHackathon` (1000 file). Không có lỗi.
- Test gốc (`uv run python -m unittest discover -s tests`): 42 test. Lần chạy đầu (chưa có cache Numba) **1 fail**:
  `TestSolve.test_example_valid` ra n = 0, vì biên dịch Numba (~8 s) ăn hết hạn 3 s của test. Chạy lại (đã có cache): 42/42 qua.
  Đây cũng là dấu hiệu của vấn đề khởi động nguội ở mục 2.3.
- Tập đánh giá cố định: `results/eval_files.txt` = (a) 20 file trong `results/ab_v1_20x105s.csv` + (b) 20 file có n_ub − n lớn nhất trong `kaggle_v1_1000x105s.tsv` (không trùng (a)).
- `scripts/benchmark.py` thêm `--list` (danh sách file), `--tsv` (cùng cột với file Kaggle), thư mục output riêng cho mỗi lần chạy; bỏ qua `manifest.json` khi chạy trên `tests/stress`.
- `scripts/eval_summary.py`: tóm tắt CSV theo nhóm (a)/(b).

## Số đo gốc (code trước khi sửa, commit `a45c885`+WIP `5fdf9e2`)

40 file đánh giá, 105 s/file, `--jobs 3` (`results/eval40_baseline.csv`):

| Nhóm | Số file | n tb | Tỉ lệ vải | P90 (s) | Max (s) | Lỗi verifier |
|---|---|---|---|---|---|---|
| (a) | 20 | 18,55 | 0,7694 | 98,9 | 100,4 | 0 |
| (b) | 20 | 26,20 | 0,7475 | 97,8 | 100,0 | 0 |
| tất cả | 40 | 22,38 | 0,7584 | 98,6 | 100,4 | 0 |

Lưu ý: nhóm (b) trên máy cloud đạt n cao hơn nhiều so với số Kaggle của chính các file đó
(vd. set_000547: Kaggle 15, cloud 24). Một phần lớn "khoảng cách 4,6 bộ" của nhóm (b) trên Kaggle là do
máy Kaggle chậm hơn (4 tiến trình/4 CPU), không phải do thuật toán. Xem thêm mục 3.1.

## MỤC 1 — Không bị 0 điểm trên đề ẩn

### 1. s07 (khe nội bộ 1,001 mm)

- **Nguyên nhân gốc:** 10 dải 599,1 × 1500 chỉ vừa khi 9 khe **đúng bằng 1,000 mm** (10 × 599,1 + 9 × 1 = 6000).
  Solver xếp với khe 1,001 mm, verifier tự kiểm 1,0005 mm.
- **Không thể vừa giữ 10 bộ vừa giữ mọi khe ≥ 1,0005 mm.** Chứng minh bằng cận trên diện tích sau khi nới
  mỗi mảnh khe/2 (chính là `upper_bound`): với khe g = 1,0005, 10 mảnh nới chiếm 9 007 509,4 mm² > vải nới
  (6000 + g)(1500 + g) = 9 007 504,8 mm². Với g = 1,0 thì 9 007 498,9 ≤ 9 007 501 (vừa đúng).
- Solver hiện đạt **9 bộ = tối ưu** dưới biên 1,0005 mm. Không đổi code solver; thêm test
  `test_s07_margin_optimal` khẳng định cận trên = 9 với khe 1,0005 và solver đạt đúng 9, khe hợp lệ.
- Muốn lấy 10 bộ thì phải hạ biên an toàn → quyết định của team (xem "Quyết định chờ team chốt").

### 2. s09 (v1 kém v0)

- Số đo (40 s): v0 = 11 bộ, v1 = 9 bộ. Log cho thấy hai nguyên nhân:
  1. **Cặp ghép 180°** làm lượt BLF xen kẽ kém hơn: có cặp 9 bộ, không cặp 10 bộ (30 loại mảnh, cặp chiếm chỗ của nhiều mảnh nhỏ).
  2. Pha BLF của v1 chỉ được 60% thời gian, mỗi lượt BLF ~6 s, các lượt nhắm cao ra 0 bộ; pha GLS với ~440 mảnh không co nổi dải (còn 6009–6572 mm).
- **Sửa** (commit "s09: thử thêm lượt BLF xen kẽ không ghép cặp"): sau lượt xen kẽ có cặp, chạy thêm một lượt
  xen kẽ không ghép cặp; nếu nhiều bộ hơn thì dùng cách không ghép cặp cho mọi lượt BLF sau. Kết quả s09: 9–10 → **11** (bằng v0).
- Kèm theo (commit "BLF dùng hết thời gian khi pha GLS không thể chạy"): khi số mảnh vượt 2500 (GLS bỏ qua), BLF trước đây
  vẫn dừng sau 2 lần hỏng → s01 dừng ở 9 s, s13 ở 18 s. Nay BLF chạy hết giờ: s01 198 → 200.

### 3. Khởi động khi chưa có cache Numba + thư mục chỉ cho đọc

- Thời gian biên dịch toàn bộ hàm Numba khi chưa có cache: **~8,0–8,6 s** trên máy cloud (đã có cache: 0,2 s).
  Trước đây biên dịch "lười": BLF biên dịch lúc đầu, GLS biên dịch khi pha GLS bắt đầu (~57 s), có thể rơi sát hạn chót.
- **Lỗi nghiêm trọng tìm thấy:** chép repo vào thư mục chỉ đọc (mount bind `ro`, vì chạy bằng root thì `chmod a-w` không có tác dụng)
  - HOME ghi được: chạy được, Numba tự dùng `~/.cache/numba`.
  - **HOME cũng chỉ đọc: crash ngay lúc import** — `RuntimeError: cannot cache function '_mink_line': no locator available` → không có output → 0 điểm.
- **Sửa** (`src/jit.py`): bọc `njit`; nếu `src/__pycache__` không ghi được thì đặt `NUMBA_CACHE_DIR` sang thư mục tạm;
  thư mục tạm cũng không ghi được thì tắt cache (vẫn chạy, chỉ biên dịch lại). Thêm `warmup()` biên dịch trước mọi hàm
  ngay khi khởi động (đã nằm trong ngân sách vì đồng hồ tính từ lúc process bắt đầu); kiểm tra không còn biên dịch thêm giữa chừng.

| Phép thử (bài nhỏ, `--time 20`) | Trước sửa | Sau sửa |
|---|---|---|
| Repo ghi được, chưa cache | chạy, biên dịch rải rác | khởi động 8,5 s, chạy đủ |
| Repo chỉ đọc, HOME ghi được | chạy (cache ở `~/.cache/numba`) | chạy |
| Repo chỉ đọc, HOME chỉ đọc | **crash, không output** | khởi động 9,0 s lần đầu, 0,5 s lần sau (cache ở `/tmp`) |
| Repo, HOME và thư mục tạm đều chỉ đọc | crash | chạy, cache tắt, biên dịch 8,0 s |

### 4. Biên thời gian (`--jobs 1`, xóa cache Numba trước MỖI file)

`solve.py --time 105` (hạn nội bộ 95 s tính từ lúc process bắt đầu). Đo bằng `scripts/benchmark.py` (gồm cả nạp Python + biên dịch).
Cột "gốc" và "sau mục 1" chạy song song 2 tiến trình trên 4 lõi (không tranh nhau lõi).

| File | n gốc | Thời gian gốc (s) | n sau mục 1 | Thời gian sau mục 1 (s) |
|---|---|---|---|---|
| s08_poly256 (256 đỉnh) | 11 | 96,2 | 11 | 95,7 |
| s14_huge_plus_sand (mảnh rất lớn) | 1 | 5,4 | 1 | 10,0 (*) |
| set_000247 (chậm nhất Kaggle, 106,7 s) | 31 | 96,0 | 31 | 96,9 |
| set_000864 | 8 | 96,1 | 8 | 95,6 |
| set_000109 | 16 | 97,0 | 16 | 96,1 |
| set_000900 | 16 | 96,0 | 16 | 96,3 |
| set_000170 | 19 | 98,7 | 19 | 98,3 |

(*) s14 xong sớm (n = 1 = cận trên); thời gian tăng vì `warmup()` biên dịch cả phần GLS lúc khởi động (~8 s khi chưa có cache).

- Mọi lần chạy < 99 s, dư > 11 s so với mốc 110 s. Số 106,7 s trên Kaggle là do 4 tiến trình song song trên CPU chậm hơn.
- Phần lố sau hạn 95 s là 0,6–3,7 s. Verifier chỉ tốn ~0,05 s, phần lố đến từ bước đang chạy dở khi hết giờ.
  Chỗ rủi ro nhất: `gls.resolve` chỉ kiểm tra hạn sau mỗi 3 vòng GLS; một vòng với N = 675 mảnh mất ~0,85 s, với N gần 2500 có thể vài giây.
- **Sửa** (commit "GLS kiểm tra hạn thường hơn"): số vòng mỗi lần gọi tự thích ứng để mỗi lần ≤ ~0,3 s, và không bắt đầu lần gọi
  khi còn ít giờ hơn thời gian ước lượng của nó. Ngân sách 105/95 s giữ nguyên.

### 5. 14 bộ stress qua `solve.py` + verifier `--gap 1.0005` (105 s)

Gốc: `--jobs 1` (`results/stress_baseline.csv`); sau mục 1: `--jobs 3` (`results/stress_muc1.csv`). Verifier `--gap 1.0005` trên mọi output sau mục 1: **0 lỗi** ở cả 14 bộ.

| Bộ | Cận trên | n gốc | n sau mục 1 | Thời gian gốc (s) | Thời gian sau (s) |
|---|---|---|---|---|---|
| s01_circles_only | 247 | 198 | 200 | 9.43 | 95.42 |
| s02_circle_n0 | 5 | 0 | 0 | 0.24 | 4.25 |
| s03_rect_n0 | 1 | 0 | 0 | 0.29 | 4.2 |
| s04_rect_n1 | 1 | 1 | 1 | 1.35 | 0.53 |
| s05_rect_n2 | 2 | 2 | 2 | 0.7 | 0.63 |
| s06_diagonal_only | 69 | 2 | 2 | 95.28 | 95.18 |
| s07_exact_gap_strips | 10 | 9 | 9 | 0.54 | 0.69 |
| s08_poly256 | 19 | 11 | 11 | 95.36 | 96.13 |
| s09_max_types | 17 | 10 | 11 | 95.6 | 96.48 |
| s10_concave_LTU_star | 17 | 10 | 10 | 95.23 | 95.28 |
| s11_mirror_pair | 60 | 50 | 50 | 95.84 | 95.4 |
| s12_slivers_collinear | 113 | 110 | 110 | 97.36 | 95.32 |
| s13_triangle_min | 11030 | 10472 | 10472 | 18.23 | 95.89 |
| s14_huge_plus_sand | 1 | 1 | 1 | 0.8 | 0.69 |

Không bộ nào kém đi; s01 +2, s09 +1. s01 và s13 giờ dùng hết thời gian (trước dừng ở 9 s / 18 s).

### Kết quả 40 file sau mục 1 (`results/eval40_muc1.csv`)

| Nhóm | Số file | n tb | Tỉ lệ vải | P90 (s) | Max (s) | Lỗi verifier |
|---|---|---|---|---|---|---|
| (a) | 20 | 18,45 (gốc 18,55) | 0,7663 | 96,1 | 96,3 | 0 |
| (b) | 20 | 26,10 (gốc 26,20) | 0,7446 | 96,1 | 96,3 | 0 |
| tất cả | 40 | 22,27 (gốc 22,38) | 0,7554 | 96,1 | 96,3 (gốc 100,4) | 0 |

5 file −1 bộ, 1 file +1 bộ. Phần lớn là chi phí của lượt BLF xen kẽ thứ hai (không ghép cặp) cho s09, cộng
dao động do các tiến trình chạy song song. Mục 1 là sửa an toàn nên vẫn giữ; mục 3 bù lại phần này.

## MỤC 2 — Cải thiện thuật toán xếp

### 3.1 Vải bị phí ở đâu (SVG nhóm (b), ảnh trong `results/svg/`)

Vẽ 6 file nhóm (b) (547, 853, 572, 105, 124, 257) từ output gốc. Quan sát:

1. **Khe giữa các cột mảnh vừa** (lớn nhất): mảnh ống quần thon dần / có cạnh lõm xếp thành cột đứng; hai mảnh cạnh nhau
   chỉ chạm ở một điểm nên còn khe hình nêm 10–40 mm dọc cả cột (set_000105, 257, 547 giữa tấm). Chỉ có 4 góc 0/90/180/270
   và BLF chọn góc theo "mép phải nhỏ nhất", không ưu tiên xen kẽ 0°/180° để các cạnh thon lồng vào nhau.
2. **Vùng mảnh trung bình xếp theo cặp 180°** (set_000853, x ≈ 900–1600 mm/1800 px): cặp có lỗ khuyết ở giữa, các cặp đặt
   so le kiểu bàn cờ với khoảng trống 20–40 mm — mật độ vùng này chỉ khoảng 60%.
3. **Mép trên mỗi cột**: tổng chiều cao các mảnh trong cột không vừa 1500 mm, còn dải trống 20–80 mm ở trên/dưới.
4. Mảnh nhỏ được nhét vào hốc khá tốt (dồn sát mép trái), không phải nguồn phí chính. Mép phải dải: thường còn < 50 mm.

**Phần nào của 4,6 bộ là thật?**
- Trên 20 file nhóm (b), Kaggle cho n tb 23,5 còn máy cloud 26,2 với cùng code: **~2,7 bộ của khoảng cách nhóm (b) là do máy
  Kaggle chậm** (4 tiến trình/4 CPU), không phải thuật toán. Nhóm (a): Kaggle 18,25, cloud 18,55.
- Cận trên `upper_bound` giả định lấp kín 100% diện tích. Nếu mật độ đạt được thực tế cỡ 85% (mức thường gặp của sơ đồ cắt
  may công nghiệp — giả định, chưa kiểm chứng trên bộ này), n đạt được ≈ n × 0,85 / tỉ lệ vải hiện tại:
  1000 file: 17,53 × 0,85/0,753 ≈ 19,8 → **khoảng cách "thật" ≈ 2,3 bộ**, ~2,3 bộ còn lại là do cận diện tích lỏng.
  Nhóm (a) trên cloud: 18,55 → ~20,3 (≈ 1,7 bộ). Nhóm (b): 26,2 → ~29,7 (≈ 3,5 bộ).

### 3.2 Thời gian đi đâu (cProfile + đếm lượt, set_000547, 95 s)

| Phần | Code gốc (dung sai 0,2 mm) | Dung sai 0,5 mm |
|---|---|---|
| BLF (`_blf_run`) | 7 lượt, 73,0 s (10,4 s/lượt); riêng `_scan` 64,0 s, `_compact` 8,9 s | 8 lượt, 45,4 s (5,7 s/lượt) |
| GLS (`gls_rounds`) | 9 lần gọi × 3 vòng, 22,8 s; **0,85 s/vòng** với N = 675 mảnh | 33 lần gọi, 49,3 s; ~0,5 s/vòng, N = 729 |
| n | 24 | 26 |

- BLF chiếm ~2/3 thời gian. Trung bình mỗi lần `_scan` duyệt ~10 đường X (bước 8 mm), ~0,5 ms/đường.
- Thử thêm chỉ mục theo trục X cho `_bl_scan` (chỉ duyệt mảnh trong cửa sổ x): **không nhanh hơn** (72,1 s so với 73,0 s) →
  chi phí không nằm ở vòng duyệt mảnh mà ở phép Minkowski giữa từng **cặp phần lồi** gần đường quét (tỉ lệ bình phương số phần lồi).
  Bỏ thay đổi này.
- GLS: mỗi vòng, mỗi mảnh còn lấn thử ~210 vị trí, mỗi vị trí duyệt N mảnh; chi phí cũng dồn vào độ sâu lấn giữa các cặp phần lồi.
  Với ~30 vòng trong 23 s, GLS hầu như không kịp co dải (log: dải còn 6082–6157 mm khi hết giờ) — đúng với nhận xét "GLS thường
  chỉ thêm được 1 bộ".
- Số phần lồi mỗi bộ theo dung sai rút gọn (diện tích tăng): 0,2 mm → 273 phần (+0,15%); 0,5 mm → 184 (+0,39%);
  1,0 mm → 137 (+1,0%). → Chỗ nóng chung của cả BLF và GLS là số cặp phần lồi; cải tiến 1 nhắm vào đó.

### 3.3–3.4 Các cải tiến đã thử

Điều kiện giữ: trên 40 file (105 s, `--jobs 3`) n tb tăng so với bản trước nó, verifier 0 lỗi, không file nào > 110 s,
14 bộ stress không kém đi. Mỗi cải tiến được đánh giá trong worktree riêng, chỉ đưa lên `cloud-wip` khi đạt.

Phân tích log `--verbose` của 40 file (bản cải tiến 1 toàn cục) để chọn cải tiến tiếp theo:
- Lượt BLF xen kẽ không ghép cặp (sửa s09) thắng lượt có cặp ở 4/40 file, thua ở 14, hòa 22.
- Pha BLF tìm mục tiêu thêm tổng 43 bộ so với lượt xen kẽ; GLS thêm 14 bộ (13/40 file).
- Lượt BLF ở mục tiêu best+1: lần đầu thành công 23/52; **lần thử lại (đổi chỗ 2 loại mảnh kề nhau) chỉ 1/51**.
- Mục tiêu ≥ best+2: 60 lượt, 7 thành công, +19 bộ.
- Khi GLS hỏng, dải còn 6030–6570 mm (thiếu 0,5–9,5%).
