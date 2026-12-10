# Báo cáo chạy trên cloud (Claude Code) — nhánh `cloud-wip`

> Mọi commit đã push lên `cloud-wip` (không đụng `main`). Máy cloud: 4 CPU (nproc = 4), Python 3.13.14, numba 0.68.1.
> Mọi số đo trước/sau trong báo cáo này đo lại trên chính máy cloud (không so trực tiếp với số Kaggle).

## Tóm tắt

- **Lỗi nghiêm trọng đã sửa:** repo chỉ đọc + HOME chỉ đọc làm Numba crash lúc import → không có output (0 điểm). Nay tự chuyển cache sang thư mục tạm hoặc tắt cache.
- **40 file đánh giá (105 s, cùng máy cloud):** n tb **22,38 → 22,60** (+0,22 bộ/file; nhóm (b) 26,20 → 26,65), max thời gian 100,4 → 95,6 s, 0 lỗi verifier.
- **14 bộ stress:** 0 lỗi ở khe 1,0005 mm, không bộ nào kém; s01 198 → 200, s09 10 → 11 (bằng v0). s07 = 9 là **tối ưu** khi khe ≥ 1,0005 mm (đã chứng minh); muốn 10 bộ phải hạ biên → team chốt.
- **Thời gian:** đo nguội `--jobs 1` mọi file < 99 s; thư mục chỉ đọc + chưa cache: biên dịch 7,6 s, tổng 95,4 s.
- **3 cải tiến thử:** giữ 1 (dung sai rút gọn 0,5 mm cho mảnh nhiều phần lồi), revert 2 (bước quét mịn khi thử lại; GLS dừng sớm).
- **Kaggle:** `scripts/kaggle/` sẵn sàng (đã chạy thử giả lập), lệnh ở cuối báo cáo. Kết quả test: 43/43 qua, kể cả khi chưa có cache Numba (trước: 1 fail khi chưa có cache).

## Môi trường và số đo gốc

- `git checkout cloud-wip`, `uv sync` (Python 3.13.14, numba 0.68.1, numpy 2.5.5), dataset clone vào `../ITHackathon` (1000 file). Không có lỗi.
- Test gốc (`uv run python -m unittest discover -s tests`): 42 test. Lần chạy đầu (chưa có cache Numba) **1 fail**:
  `TestSolve.test_example_valid` ra n = 0, vì biên dịch Numba (~8 s) ăn hết hạn 3 s của test. Chạy lại (đã có cache): 42/42 qua.
  Đây cũng là dấu hiệu của vấn đề khởi động nguội ở mục 2.3.
- Tập đánh giá cố định: `results/eval_files.txt` = (a) 20 file trong `results/ab_v1_20x105s.csv` + (b) 20 file có n_ub − n lớn nhất trong `kaggle_v1_1000x105s.tsv` (không trùng (a)).
- `scripts/benchmark.py` thêm `--list` (danh sách file), `--tsv` (cùng cột với file Kaggle), thư mục output riêng cho mỗi lần chạy; bỏ qua `manifest.json` khi chạy trên `tests/stress`.
- `scripts/eval_summary.py`: tóm tắt CSV theo nhóm (a)/(b).

## Số đo gốc (code trước khi sửa, commit `5fdf9e2`)

40 file đánh giá, 105 s/file, `--jobs 3` (`results/eval40_baseline.csv`):

| Nhóm | Số file | n tb | Tỉ lệ vải | P90 (s) | Max (s) | Lỗi verifier |
|---|---|---|---|---|---|---|
| (a) | 20 | 18,55 | 0,7694 | 98,9 | 100,4 | 0 |
| (b) | 20 | 26,20 | 0,7475 | 97,8 | 100,0 | 0 |
| tất cả | 40 | 22,38 | 0,7584 | 98,6 | 100,4 | 0 |

Lưu ý: nhóm (b) trên máy cloud đạt n cao hơn nhiều so với số Kaggle của chính các file đó
(vd. set_000547: Kaggle 15, cloud 24). Một phần lớn "khoảng cách 4,6 bộ" của nhóm (b) trên Kaggle là do
máy Kaggle chậm hơn (4 tiến trình/4 CPU), không phải do thuật toán. Xem thêm mục 3.1.

## MỤC 1 (mục 2 của prompt) — Không bị 0 điểm trên đề ẩn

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

## MỤC 2 (mục 3 của prompt) — Cải thiện thuật toán xếp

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

| # | Cải tiến | 40 file: n tb (trước → sau) | Hơn / kém | Max thời gian | Lỗi | Stress | Kết luận |
|---|---|---|---|---|---|---|---|
| 1a | Dung sai rút gọn 0,2 → 0,5 mm cho mọi mảnh | 22,27 → 22,65 | 16 / 2 | 95,6 s | 0 | **s09 11 → 10** | Không giữ (stress kém), làm lại thành 1b |
| 1b | Dung sai 0,5 mm chỉ cho loại mảnh giảm ≥ 25% số phần lồi | 22,27 → **22,60** | 13 / 1 | 95,6 s | 0 | giống hệt mục 1 | **Giữ** (commit "Cải tiến 1") |
| 2 | Lượt BLF thử lại ở best+1 dùng bước quét 4 mm thay vì đổi chỗ loại mảnh | 22,60 → 22,50 | 0 / 4 | 97,0 s | 0 | s01 200 → 204 | **Revert** (`git revert`, commit b48a247) |
| 3 | GLS dừng sớm giữa các cặp phần lồi khi chi phí đã vượt mức tốt nhất (đo vi mô: `_cost` 125 → 77 µs, quyết định GLS giữ nguyên) | 22,60 → 22,52 | 1 / 4 | 95,7 s | 0 | giữ nguyên | **Revert** (commit 550a8a3); số vòng GLS chỉ +10% (144 → 158 trên set_000547) |

Ý tưởng đã thử nhanh nhưng bỏ trước khi chạy 40 file (không đạt ngay trên phép đo nhỏ):
- **Chỉ mục trục X cho `_bl_scan`** (cửa sổ trượt): BLF 73,0 s → 72,1 s trên set_000547, không đáng kể.
- **Kiểm tra bao lồi trước các cặp phần lồi trong GLS**: `_cost` 125 → 127 µs (các cặp trong GLS thật sự chồng nhau nên không lọc được).
- **GLS chèn thẳng bộ mới vào tấm dài L** (đặt ngẫu nhiên rồi gỡ lấn, kiểu sparrow) trước khi dùng dải 2L: 0/4 lần thành công
  trên set_000543, 000600, 000382, 000000, mỗi lần tốn 17–30 s (patch: không commit).

**Nhận xét về độ nhiễu:** cải tiến 3 không đổi quyết định của GLS mà vẫn ra 1 file hơn / 4 file kém → kết quả từng file dao động ±1 bộ
theo thời điểm (BLF/GLS dừng theo đồng hồ, 3 tiến trình song song). Chênh lệch trung bình < ~0,1 bộ trên 40 file nên coi là nhiễu;
cải tiến 1 (+0,33, 13 hơn / 1 kém) vượt rõ mức này.

### Bảng trước/sau cuối cùng (40 file, 105 s, `--jobs 3`, máy cloud)

| Phiên bản | Nhóm | n tb | Tỉ lệ vải | P90 (s) | Max (s) | Lỗi verifier |
|---|---|---|---|---|---|---|
| Gốc (`eval40_baseline.csv`) | (a) | 18,55 | 0,7694 | 98,9 | 100,4 | 0 |
| | (b) | 26,20 | 0,7475 | 97,8 | 100,0 | 0 |
| | tất cả | 22,38 | 0,7584 | 98,6 | 100,4 | 0 |
| Sau mục 1 (`eval40_muc1.csv`) | (a) | 18,45 | 0,7663 | 96,1 | 96,3 | 0 |
| | (b) | 26,10 | 0,7446 | 96,1 | 96,3 | 0 |
| | tất cả | 22,27 | 0,7554 | 96,1 | 96,3 | 0 |
| **Cuối: mục 1 + cải tiến 1** (`eval40_exp1b.csv`) | (a) | 18,55 | 0,7687 | 95,5 | 95,5 | 0 |
| | (b) | 26,65 | 0,7602 | 95,4 | 95,6 | 0 |
| | tất cả | **22,60** | 0,7645 | 95,5 | 95,6 | 0 |

Ghi chú: "tỉ lệ dùng vải" lấy từ verifier như trong benchmark. Bản cuối trên `cloud-wip` có thêm commit "GLS nhớ thời gian một vòng"
(chỉ ảnh hưởng thời gian, đã có trong lượt đo `eval40_exp1b`).

### Khởi động nguội và thư mục chỉ đọc — code cuối

`set_000170` (file chậm nhất ở phép đo thời gian), repo mount `ro`, HOME = thư mục chỉ đọc, xóa mọi cache:
khởi động (nạp + biên dịch) **7,8 s**, tổng **95,4 s**, n = 19, verifier `--gap 1,0005`: hợp lệ.

## Benchmark 1000 file trên Kaggle — lệnh chạy trên máy cá nhân

Chi tiết trong `scripts/kaggle/README.md`. Đã kiểm tra `bash -n make.sh`, `py_compile` cho `run.py`/`compare.py`, JSON metadata hợp lệ,
và chạy thử đầu-cuối trên máy cloud (giả lập `/kaggle/input` bằng `KAGGLE_INPUT_DIR`, 2 file): cài Python 3.13 + numba qua `uv sync --frozen`,
xuất `result.tsv` đúng 6 cột. Không chạy gì trên Kaggle.

```bash
git fetch origin cloud-wip && git checkout cloud-wip
git clone https://github.com/miqua2308/ITHackathon.git ../ITHackathon      # nếu chưa có
# khóa API ở ~/.kaggle/kaggle.json (chmod 600)
export KAGGLE_USER=<tên-tài-khoản-kaggle>
bash scripts/kaggle/make.sh                       # tạo/cập nhật dataset riêng tư + đẩy kernel CPU (≈ 7,5 giờ)
uvx kaggle kernels status $KAGGLE_USER/iu-nesting-bench-run
uvx kaggle kernels output $KAGGLE_USER/iu-nesting-bench-run -p /tmp/kaggle_out
cp /tmp/kaggle_out/result.tsv results/kaggle_cloudwip_1000x105s.tsv
uv run python scripts/kaggle/compare.py results/kaggle_v1_1000x105s.tsv results/kaggle_cloudwip_1000x105s.tsv
```

## Quyết định đang chờ team chốt

1. **Biên an toàn khe (liên quan s07).** Hiện: xếp với khe 1,001 mm, tự kiểm 1,0005 mm. Đã giữ nguyên (an toàn nhất).
   - (A) Giữ 1,001/1,0005 mm. + An toàn trước sai số làm tròn của máy chấm. − Mất bộ ở ca "vừa khít đúng 1 mm" như s07 (9 thay vì 10); trên dữ liệu train ảnh hưởng không đáng kể.
   - (B) Hạ xuống 1,0001/1,00005 mm. + Gần như không mất ca vừa khít thật (s07 vẫn chỉ 9 vì cần đúng 1,000). − Biên nhỏ, cần kiểm chứng web checker (việc 6) làm tròn thế nào.
   - (C) Hai lượt: xếp với biên (A); nếu cận trên với khe đúng 1 mm lớn hơn n thì thử thêm lượt với khe 1,0 + 1e-9 và chỉ nhận nếu verifier ≥ 1,0 mm. + Lấy được s07 = 10. − Có rủi ro bị checker coi 0,9999999999 là vi phạm → mất bộ / bị phạt; cần web checker để quyết.
2. **Phân thời gian BLF/GLS và vai trò GLS.** Log 40 file: BLF thêm 43 bộ so với lượt xen kẽ, GLS thêm 14 bộ (13/40 file) dù dùng ~70% thời gian.
   - (A) Giữ như hiện tại. − GLS tốn nhiều giờ cho ít bộ.
   - (B) Đầu tư tăng tốc GLS (lưới không gian, proxy độ lấn rẻ kiểu sparrow) — đây là hướng có thể lấy lại ~2 bộ "thật". − Tốn công, rủi ro.
   - (C) Thêm chiến lược xếp nền khác cho mảnh vừa (xen kẽ 0°/180° theo cột, nhiều góc hơn) vì SVG cho thấy phí vải chủ yếu ở khe giữa các cột mảnh thon.
3. **Dung sai rút gọn (cải tiến 1)**: 0,5 mm cho mảnh nhiều phần lồi làm mảnh "to" ra tối đa 0,5 mm mỗi phía. Hợp lệ (luôn phình ra ngoài), nhưng nếu team muốn khe thực tế sát 1 mm hơn thì có thể đổi `COARSE_TOL` trong `src/placer.py`.

## Gợi ý cho AI_USAGE.md (bảng "Nhật ký sử dụng")

```
| 10/12/2026 | scripts/benchmark.py (--list, --tsv, log), scripts/eval_summary.py, results/eval_files.txt | Claude Code trên cloud | Sinh toàn bộ | Benchmark theo danh sách file cố định 40 file, xuất TSV kiểu Kaggle, tóm tắt theo nhóm | |
| 10/12/2026 | scripts/kaggle/ (make.sh, run.py, compare.py, metadata, README.md), .gitignore | Claude Code trên cloud | Sinh toàn bộ | Đóng gói code + dữ liệu train thành dataset Kaggle riêng tư, kernel CPU chạy benchmark 1000 file, so sánh TSV | |
| 10/12/2026 | src/jit.py, src/gls.py, src/nfp.py, src/placer.py (warmup), solve.py | Claude Code trên cloud | Sinh toàn bộ | Không crash khi thư mục chỉ đọc (cache Numba sang thư mục tạm/tắt cache), biên dịch trước khi khởi động | |
| 10/12/2026 | src/placer.py (BLF xen kẽ không ghép cặp, BLF dùng hết giờ khi không chạy được GLS), src/gls.py (kiểm tra hạn thích ứng) | Claude Code trên cloud | Sinh toàn bộ | Sửa s09 kém v0, s01/s13 dừng sớm, GLS lố hạn khi N lớn | |
| 10/12/2026 | src/placer.py (COARSE_TOL: rút gọn 0,5 mm cho mảnh nhiều phần lồi) | Claude Code trên cloud | Sinh toàn bộ | Cải tiến 1 sau khi profile: BLF nhanh ~2 lần, 40 file n tb 22,27 → 22,60 | |
| 10/12/2026 | tests/test_solver.py (s07, warmup) | Claude Code trên cloud | Sinh toàn bộ | Test chứng minh s07 tối đa 9 bộ với khe 1,0005 mm; test không còn phụ thuộc cache Numba | |
| 10/12/2026 | results/cloud_report.md | Claude Code trên cloud | Sinh toàn bộ | Báo cáo phân tích, số đo trước/sau, các cải tiến thử và revert | |
```

## Gợi ý cho PROGRESS.md

- **Bảng công việc:**
  - Việc 8 (`timer.py`): giữ ✅, sửa ghi chú: "Đo nguội --jobs 1: max 98,7 s; GLS kiểm tra hạn ≤ 0,3 s/lần".
  - Việc 10 (`benchmark.py`): 🟡 → 🟡 (giữ), ghi chú: "Có --list/--tsv; script Kaggle ở scripts/kaggle/, chờ chạy 1000 file".
  - Việc 11 (Tối ưu): 🟡 (giữ), ghi chú: "Cải tiến 1 (dung sai 0,5 mm) +0,33 bộ/file trên 40 file; ô lặp khối chưa thắng".
  - Việc 13 (Test giống đề ẩn): 🟡 → ✅, ghi chú: "14 bộ stress 0 lỗi; s09 = 11 (bằng v0); s07 = 9 là tối ưu với khe 1,0005; repo chỉ đọc không còn crash".
- **Nhật ký hằng ngày — 10/12:**
  - Đã làm: (cloud) sửa crash khi thư mục chỉ đọc + biên dịch Numba trước; sửa s09 (11 bộ), s01/s13 dừng sớm; GLS kiểm tra hạn thích ứng; profile: BLF ~2/3 thời gian, chỗ nóng là Minkowski cặp phần lồi; cải tiến 1 dung sai 0,5 mm: 40 file n tb 22,38 → 22,60; thử và revert bước quét mịn; script Kaggle 1000 file.
  - Vướng: s07 cần khe đúng 1 mm (chờ chốt biên an toàn); GLS vẫn chậm (~0,4 s/vòng với 700 mảnh), chỉ thêm bộ ở 13/40 file.
  - Ngày mai: chạy scripts/kaggle/make.sh cho 1000 file; thử web checker (việc 6) để chốt biên an toàn; team chọn hướng tăng tốc GLS hay xếp nền mới.
- **Kết quả benchmark (thêm dòng):**
  - `| 10/12/2026 | cloud-wip sau mục 1 + cải tiến 1 (105 s, cloud 4 CPU, 3 luồng) | 40 | 22,60 (gốc cùng máy 22,38) | 76,5% | 95,5 s | 0 |`
