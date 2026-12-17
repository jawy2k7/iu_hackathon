# Nhật ký thí nghiệm solver C++ (cập nhật 14/12/2026)

File này liệt kê **mọi hướng đã thử** cho solver trong `solver_cpp/`: hướng đã giữ, hướng trung tính, hướng làm kém đi, và hướng đang đo. Mục đích là để người (hoặc agent) tiếp theo không thử lại những gì đã biết là không có lợi. Mô tả thuật toán đầy đủ nằm trong `solver_cpp/README.md`.

> **Trạng thái mã nguồn.** Mã tương ứng với mọi hướng đã giữ nằm ở commit `106b65c` (nhánh `mihu`). Các hướng làm kém đi đã gỡ khỏi mã, chỉ còn số liệu ở đây.

## 1. Thước đo

| Thước đo | Cách đo | Dùng để |
|---|---|---|
| **Số bộ toàn tập** | Solver đầy đủ, 1000 file train, 100 s/file, 4 luồng, seed 1, mọi lời giải qua `tools/checker.py`. Chạy trên 4 kernel Kaggle (`push.py run --shard k/4`). So từng file vì cùng seed. | Kết luận cuối cùng |
| **Mật độ khối** ("điểm %") | `ml/ab_test.py`: `bin/harness` xếp chặt một khối k bộ (dài ~800 mm) trong 20 s hoặc 40 s, trên 40 file holdout (`i % 5 == 0`) × 2 seed. Mật độ = diện tích / (1500 × chiều dài đã dùng). Báo chênh lệch **so cặp từng file** với biến thể đầu: trung bình ± sai số chuẩn, và số file thắng. | Lọc nhanh ý tưởng (8–25 phút trên máy 16 luồng) |
| Mật độ hiệu dụng (`--field eff`) | Như trên, nhưng khối được lặp tuần hoàn; tính theo chu kỳ. | So kích thước khối |

**Quy tắc đọc kết quả.** Cùng một khối, chỉ đổi seed, mật độ đã có độ lệch chuẩn khoảng 1,1%. A/B dưới 40 file, hoặc benchmark 10–16 file, gần như không kết luận được. Chỉ tin chênh lệch ≥ 2 sai số chuẩn.

## 2. Kết quả toàn tập (1000 file train, Kaggle)

Cận trên diện tích Σ floor(L·W / diện tích bộ) = 22.508 bộ. Trừ khe cắt 1 mm thì còn 22.126 bộ.

| Bản | Số bộ | / cận trên | / cận trừ khe cắt | Hiệu suất TB | So với bản trước |
|---|---|---|---|---|---|
| Trước 12/12 (12 pole, 80% thời gian cho pha khối) | 18.620 | 82,73% | 84,15% | 0,8046 | |
| **v3** (24 pole, 92% thời gian cho pha khối) | **18.756** | **83,33%** | **84,77%** | **0,8096** | +136 bộ: hơn ở 163 file, kém ở 30, bằng ở 807; hiệu suất +0,49 ± 0,06 điểm % |
| v4 (v3 + pool + noimp 100) | đang chạy | | | | kernel `nesting-v4-{0..3}` |

0 lời giải không hợp lệ ở mọi bản. Không file nào đạt đúng cận trên; thường thiếu 2–5 bộ.

## 3. Hướng đã giữ (đang là mặc định)

| Ngày | Kỹ thuật | Bằng chứng | Ở đâu |
|---|---|---|---|
| trước 10/12 | GLS kiểu sparrow: tách chồng lấn với trọng số phạt, co dải, ép trọng lực, đổi chỗ 2 mảnh lớn khi bế tắc | Nền của mọi thứ | `src/search.cpp` |
| trước 10/12 | Ghép khối k bộ + knapsack phủ 6000 mm | 170 → 175 bộ trên 10 file (30 s) | `src/tiling.cpp` |
| 10/12 | Tăng tốc GLS: ứng viên chỉ dời thì cộng độ dời, kết luận va chạm sớm bằng pole, đo chồng lấn bằng float vector hóa, `-O3` | Lượt dời/giây ×1,6; mật độ +0,36 điểm % ở strip packing 12 s. Không thấy ở benchmark 100 s (184 = 184 bộ) | `src/layout.cpp` |
| 10/12 | Prior xoay LightGBM: P(cạnh dài nằm dọc tấm) | +0,26 ± 0,18 điểm % so với prior cũ (70% nằm ngang). Hằng số 0,3 cũng được +0,29 ± 0,22 | `src/learned.cpp`, `ml/train.py` |
| 10/12 | Cấu hình `fine` (rút gọn đỉnh 0,1% thay vì 0,3%) | +0,38 điểm % so với `base` | `src/learned.cpp` |
| 10/12 | Khối tuần hoàn (biên tuần hoàn theo x, co chu kỳ) | Mật độ hiệu dụng +0,75 ± 0,10 điểm %, thắng 36/40 | `src/tiling.cpp`, `src/layout.hpp` |
| 10/12 | Ghép đôi mảnh (pairwise clustering của GCS, Elkeran 2013), cặp cứng dạng keyhole | +1,13 ± 0,29; kết hợp với tuần hoàn +2,17 ± 0,23, thắng 38/40 | `src/pairs.cpp` |
| 11/12 | Cắt chu kỳ ở chỗ ít mảnh thò ra nhất (130–190 mm → 15–25 mm) | Trước khi sửa, khối tuần hoàn không bao giờ được chọn | `rewrap_min_extent` |
| 12/12 | **24 pole** thay vì 12 | +0,43 ± 0,14 (16 pole +0,30; 32 ngang 24; 48 kém hơn 24 −0,11) | `apply_config` case 1 |
| 12/12 | **92% thời gian cho pha khối** thay vì 80% | Pha toàn cục thêm được bộ ở 0/48 lượt chạy thử | `--tile-frac` |
| 14/12 | **Ở lại chiều dài tách thất bại, pool 20 sơ đồ gần khả thi** (pha khám phá của sparrow): chỉ ở bước co nhỏ nhất | Pool 20: +0,18 ± 0,09 và +0,15 ± 0,06 (2 lần đo, 20 s). Pool 5: +0,08; pool 100: +0,17 | `Searcher::persist`, `SearchParams::pool_tries` |
| 14/12 | **Tách kiên nhẫn hơn: 100 vòng không cải thiện mới tính một strike** (trước là 40) | Cùng pool 20, ở 40 s: **+0,61 ± 0,14**, thắng 26/40. 70 vòng +0,19; 150 vòng +0,55. Ở 20 s: 200 vòng +0,46, 400 vòng +0,34 | `SearchParams::sep_no_improve` |
| 14/12 | Dừng sớm trong `overlap_proxy` khi tổng vượt ngưỡng của `eval` (quyết định không đổi) | Lượt dời/giây +3–10% (đo thô) | `src/layout.cpp` |

## 4. Hướng trung tính hoặc làm kém đi (đã gỡ, hoặc để tắt)

Số liệu là chênh lệch mật độ khối (điểm %) so với mặc định lúc đo, trừ khi ghi khác.

### Tìm kiếm (GLS, co dải)

| Ngày | Thử | Kết quả | Ghi chú |
|---|---|---|---|
| 12/12 | Số mẫu toàn tấm 30 (thay 50), mẫu quanh vị trí 40 (thay 25) | +0,07 ± 0,13 / −0,10 ± 0,13 | Trung tính |
| 12/12 | Bước co khởi đầu 0,5%, bước co nhỏ nhất 0,05%, bước tinh chỉnh nhỏ nhất 0,02 mm | +0,05 / +0,01 / −0,18 ± 0,12 | Trung tính hoặc kém |
| 12/12 | Phủ pole: coverage 0,95 + bán kính min 0,1; coverage 0,98 + 0,05; pmin 0,3; coverage 0,85 | −0,26 / −0,22 / +0,08 / +0,11 | Phủ kín hơn lại kém hơn |
| 14/12 | (nền pool + noimp 100, 40 s) strike 2 / strike 5 | −0,14 ± 0,12 / +0,07 ± 0,09 | Giữ 3 |
| 14/12 | (cùng nền) 32 pole | −0,09 ± 0,13 | Giữ 24 |
| 14/12 | (cùng nền) bước co khởi đầu 0,5% / 2% | −0,34 ± 0,16 / −0,38 ± 0,16 | Giữ 1% |
| 14/12 | Tinh chỉnh tọa độ cho 2 hoặc 3 mẫu tốt nhất (như sparrow), thay vì 1 | −0,42 ± 0,16 / −0,80 ± 0,15 | Mỗi lượt dời đắt hơn nên ít lượt hơn. Đã gỡ |
| 14/12 | Trọng số GLS: tăng tối đa ×3 (thay ×2); suy giảm 0,9 (thay 0,95) | −0,66 ± 0,16 / −0,20 ± 0,15 | Giữ hệ số của sparrow |
| 14/12 | Dùng pool ở **mọi** bước co, không chỉ bước nhỏ nhất | −0,31 ± 0,13 (pool 10 cũng vậy) | Đã gỡ |
| 14/12 | Biên dịch AVX2 (`-mavx2`) | Lượt dời/giây chỉ +0–8% | Không đáng rủi ro máy chấm thiếu AVX2 |

**Nhận xét chung:** mọi thay đổi làm **mỗi bước dời mảnh đắt hơn** đều kém đi. Thay đổi giúp được là cho **cả quá trình tách** kiên nhẫn hơn (noimp, pool).

### Góc xoay

| Ngày | Thử | Kết quả |
|---|---|---|
| trước 10/12 | `--free`: 15% mẫu bốc góc bất kỳ, mẫu quanh vị trí nghiêng thêm ~±3°, tinh chỉnh góc liên tục | Kém hơn chỉ dùng 4 góc trục trên dữ liệu rập quần, cả trên chữ L và mảnh chỉ vừa khi xoay chéo. Để tắt |
| 14/12 | Thêm các góc làm một cạnh dài (≥ 1/4 đường kính) của bao lồi song song với trục, để cạnh vát của thân quần áp sát mảnh bên cạnh. Xác suất 0,2, trọng số theo góc trục gần nhất | −0,31 so với mặc định. Đã gỡ |
| 14/12 | Hệ trục theo **hướng gốc của mảnh trong file đề** (quay 90° nếu mảnh cao hơn rộng) thay vì hộp bao nhỏ nhất. 54% số mảnh lệch > 1° giữa hai hệ, 39% lệch > 3° | **−1,86 ± 0,19** (thắng 3/40) có prior LightGBM; −1,96 khi không có prior. Hệ hộp bao nhỏ nhất tốt hơn hẳn. Đã gỡ |

Hiện trạng góc xoay: mỗi mảnh được xoay sẵn về hướng có hộp bao nhỏ nhất (lưới 0,5°, cạnh dài dọc tấm). Trong hệ đó chỉ dùng 0/90/180/270°, và chỉ những góc mà mảnh vừa khổ 1500 mm. Mẫu toàn tấm bốc góc theo prior; 35% mẫu quanh vị trí lật 180°; bước tinh chỉnh không đổi góc. Chỉ khi không góc trục nào vừa mới bốc góc trên lưới 0,5°.

### Ghép khối và chia thời gian

| Ngày | Thử | Kết quả |
|---|---|---|
| 11/12 | Gộp nhóm 3 hoặc 4 mảnh (MergeDJD, Zhou 2026) thay vì cặp 2 mảnh | +0,03 ± 0,12 / −0,08 ± 0,11; benchmark 185 = 185 bộ. Giữ `--group 2` |
| 12/12 | Xếp lại phần đuôi tấm (đóng băng các mảnh bên trái điểm cắt) | 0 lần thêm được bộ: cửa sổ cần mật độ cao hơn mật độ của chính khối |
| 12/12 | Chèn bộ mới vào chỗ trống trong tấm rồi tách chồng lấn | 0 lần: một lần tách ngốn hết 19 s |
| 12/12 | Dồn luồng vào khối có khoảng cách nhỏ nhất tới n+1 bộ, chia sẻ kết quả giữa các luồng | 316 so với 319 bộ trên 16 file. Đã gỡ |
| 12/12 | Pha khối chạy thành 5 lượt ngắn, mỗi lượt xếp lại từ đầu (`--restarts`) | Toàn tập (250 file): +4 bộ (hơn 17 file, kém 13), hiệu suất +0,15 ± 0,12. Đã gỡ |
| 12/12 | Pha toàn cục (thêm bộ n+1 vào cả tấm rồi co về 6000 mm) | 0/48 lượt thêm được bộ. Giảm xuống 8% thời gian |
| 10/12 | Bộ chọn cấu hình LightGBM theo từng instance | +0,12 so với luôn `fine` +0,44: không thắng trên valid, đã tắt (`kCfgUseModel = false`) |

## 5. Đang đo

| Thử | Cách đo | Trạng thái |
|---|---|---|
| v4 = pool 20 + noimp 100 | Toàn tập, kernel `nesting-v4-{0..3}`, so từng file với v3 | Đang chạy |
| `--tile-frac 0.97` | 250 file (shard 0), kernel `nesting-v4tf-0`, so với `nesting-v4-0` | Đang chạy |
| Chiều dài khối mục tiêu `--tile-mm` 800 / 600 / 400 | 125 file (`--shard 1/8`), kernel `nesting-tile-{800,600,400}` | Chờ slot Kaggle. Ở mức khối (mật độ hiệu dụng, 40 s): 400 mm +0,12 ± 0,28; 600 mm +0,18 ± 0,13; 1200 mm −0,68 ± 0,17 |

## 6. Phát hiện quan trọng

- **Phần thiếu nằm ở mật độ, không ở đuôi tấm.** Trên 250 lời giải baseline, mật độ theo chiều dài đã dùng trung bình 0,831.
  - Để thêm 1 bộ cần tăng mật độ tương đối: trung vị 2,4%. 53/250 file chỉ cần ≤ 1%; 100/250 file cần ≤ 2%.
  - Đuôi tấm bỏ trống: trung vị 168 mm. Đây là phần lẻ dưới 1 bộ, không tránh được.
- **Mật độ ≈ tỉ lệ diện tích/bao lồi** (ví dụ 902: 0,78 so với 0,78). Các mảnh lõm gần như chưa cài vào nhau. Ảnh lời giải cho thấy hai kiểu chỗ hở: khe hình nêm giữa các thân quần vát cạnh nhau, và hõm đáy quần.
- **Nhiễu seed lớn hơn hiệu ứng của thời gian.** Khối 071 k=3: 8 seed × 38 s cho 0,776–0,807. Tăng 4 lần thời gian chỉ được +0,4%. Seed tốt nhất ở 19 s cũng là tốt nhất ở 77 s: đã vào cực tiểu sâu thì chạy tiếp không thoát ra.
- **Profile** (luồng lấy mẫu RIP mỗi ~1 ms, MinGW gprof không dùng được): `overlap_proxy` 44% thời gian, `poly_poly` (va chạm đoạn–đoạn) 24%, `conflict` 6%, `transform_shape` 4%.
- **Prior góc:** khi bốc góc đều, chỉ ~28% mảnh cuối cùng nằm ngang. Mảnh dài nên nằm ngang khổ vải để khối ngắn lại.
- Khe cắt chiếm trung bình 1,6% diện tích (tối đa 2,9%). Độ lồi trung bình (diện tích/bao lồi) là 0,884.

## 7. Chưa thử, có thể đáng thử

- Dùng nhiều thời gian hơn: solver dừng ở ~96,6 s trong khi giới hạn là 120 s. Theo đường cong thời gian, `--time 110–115` có thể thêm ~0,1–0,2 điểm %, nhưng đội phải chốt biên an toàn.
- Tách chồng lấn song song kiểu sparrow (nhiều worker trên cùng một sơ đồ, giữ kết quả tốt nhất mỗi vòng), thay vì mỗi luồng một khối riêng.
- Nén bằng quy hoạch tuyến tính (giữ quan hệ trái–phải giữa các mảnh, tối thiểu chiều dài) ở cuối mỗi khối.
- Tăng tốc `poly_poly` (24% thời gian).
- Chiến lược chuyên cho hõm đáy quần: cặp/nhóm có tính tới mảnh nhỏ lấp hõm.

## 8. Cách tái lập

```bash
sh solver_cpp/build.sh --ml                       # bin/nest và bin/harness
# A/B mức khối: biến thể đầu là mốc; khóa harness: cfg, ml, poles, cs, fs, noimp, strikes, shrink,
# shrinkmin, rmin, pool, wlo, whi, wdec, periodic, pairs, group, split; tile=MM chỉ ab_test dùng
python solver_cpp/ml/ab_test.py --data ../ITHackathon/train --secs 40 --files 40 --seeds 2 \
    --variants "cfg=fine ml=1" "cfg=fine ml=1 noimp=150"
# Toàn tập trên Kaggle (4 kernel × ~7 giờ, tối đa 5 phiên cùng lúc; kernel giữ phiên bản dataset lúc khởi động)
python solver_cpp/ml/kaggle/push.py upload --code-only
python solver_cpp/ml/kaggle/push.py run --kernel ten-thi-nghiem-0 --shard 0/4   # ... đến 3/4
kaggle kernels output OWNER/ten-thi-nghiem-0 -p out0 --file-pattern 'bench_.*\.txt$'   # chỉ tải bảng kết quả
```

Biến thể solver trong benchmark Kaggle khai báo ở `RUN["bench"]["variants"]` của `ml/kaggle/run_kaggle.py`, ví dụ `{"tf97": ["--tile-frac", "0.97"]}`. `RUN["require"]` chặn kernel chạy nhầm bản mã cũ.

## 9. MR2 (cho N bộ, tìm L ngắn nhất), 15/12/2026

Chế độ `--sets N`, đo bằng `tools/bench_mr2.py`; số liệu thô ở `results/mr2/`.

- **Nền (P1):** 24 đề train ngẫu nhiên (seed 7) × N = 5, 10, 15 × 12 s, 2 luồng. 72/72 sơ đồ qua checker. Mật độ trung bình theo N: 0,806 (N=5), 0,801 (N=10), 0,797 (N=15). L/cận diện tích khoảng 1,25. 14/72 lượt `infeasible` vì N bộ cần hơn 6000 mm (chủ yếu N=15), bản vẫn trả số bộ lớn nhất vừa.
- **Nhiều seed ngắn (P2 ý 1):** 10 đề, N=10. Lấy tốt nhất của 3 seed × 12 s so với một lần 36 s: **kém hơn 0,94%** (0/10 thắng). Một lần 36 s ngắn hơn lần 12 s trung bình 1,22%. Lệch giữa các seed khoảng 0,9%. Kết luận: dồn thời gian vào một lần chạy dài, không chia nhiều lần khởi động. Đã bỏ ý này.
- **Ghép khối cho N lớn (P2 ý 3, cờ `--block B`, mặc định tắt):** chia N bộ thành các khối ≤ B bộ rồi nối đuôi (T3). 12 đề × N = 15, 20 × 12 s, B = 5 so với không ghép. Trong 24 cặp có 17 ca không vừa vải 6000 mm ở cả hai bản và 0 ca được cứu. Số bộ đặt được ở các ca đó bằng nhau (202 = 202). Ở 7 ca so được: L ngắn hơn trung bình 0,01% (N=15, 5 ca) và 1,21% (N=20, chỉ 2 ca). Kết luận: trung tính, chưa đủ để bật mặc định. Cần đề có N lớn vừa trong vải để đo lại.
- **Canh sợi (P3 ý 3, cờ `--grain`):** mỗi mảnh chỉ giữ hướng gốc hoặc quay 180° (tắt xoay tinh chỉnh và ghép cặp). Kiểm trên set_000000: 0/120 mảnh lệch, trong khi bản không cờ có 101/120 mảnh lệch. 12 đề × N = 5, 10 × 12 s: 24/24 hợp lệ, L dài hơn trung bình 1,88% (tối đa 4,37%) so với bản xoay tự do. Tức là canh sợi chỉ tốn khoảng 2% vải trên dữ liệu rập quần.
- **Đo rộng (P1 mở rộng):** 100 đề × N = 10 × 12 s: 100/100 sơ đồ hợp lệ; 86 đề vừa vải 6000 mm; u trung bình 0,810 (0,77–0,86), L/cận diện tích 1,236. 40 đề × N = 20 và N = cận diện tích × 15 s: 76/76 hợp lệ. N = 20 vừa vải ở 16/40 đề (u 0,815). N = cận diện tích gần như luôn không vừa (cận diện tích bỏ qua khe và hình dạng), và khi đó chế độ `--sets` chỉ đặt được trung bình 0,74 số bộ yêu cầu, thấp hơn nhiều so với solver đề gốc (khoảng 0,83 cận). **Kết luận: khi N gần sức chứa của vải, dùng solver đề gốc (chế độ n tối đa), còn `--sets` dành cho N nhỏ hơn khoảng 80% sức chứa.**
- **Nén trái sau cùng (thay cho nén LP):** lấy sơ đồ cuối của set_000000 N=10 và N=29, dời từng mảnh sang trái từng bước 1 mm tới khi chạm (khe ≥ 1,0005 mm), theo thứ tự từ trái sang phải. L chỉ giảm 0,012 mm (2029,677 → 2029,664) và 0,71 mm (5869,13 → 5868,42). Sơ đồ của GLS đã nén sát trái, nên nén LP (cũng chỉ dời theo x) gần như không có thêm gì. Đã bỏ ý này, không viết LP.
- **Điểm xuất phát từ BLF của Rust:** không viết. BLF của Rust cho mật độ khoảng 0,74, thấp hơn nhiều so với kết quả cuối 0,81 của C++, và GLS co dải từ mọi điểm xuất phát về các cực tiểu tương tự (lệch giữa seed 0,9%, lấy tốt nhất của 3 seed kém hơn một lần chạy dài). Chưa đo trực tiếp.
- Vải lỗi và đa size: xem nhánh `mr2-defects` và `mr2-multisize`, `docs/mr2/README.md`.


### 9b. Đo bổ sung MR2 (16/12)
- P1 đầy đủ: 50 đề x N in {1,2,3,5,8,15,20}, 12 s, 1 seed: 350/350 hợp lệ. Số đề vừa vải: N=1:50, 2:50, 3:50, 5:50, 8:48, 15:31, 20:20. u trung bình 0.799 / 0.816 / 0.815 / 0.810 / 0.808 / 0.798 / 0.798.
- Nhiễu giữa các seed (11 đề, N=10, 3 seed, 12 s): chênh max-min trung bình 1.98% (tối đa 4.72%). So sánh hai thuật toán cần chênh lớn hơn mức này mới tin.
- Thêm thời gian: 100 s so với 12 s (9 đề, N=10): L ngắn hơn trung bình 1.78% (từ -2.77% đến +3.6%), tất cả hợp lệ.
- Công cụ phụ (nhánh mr2-tools): mr2_cutplan.py, mr2_quote.py, mr2_knife.py (quãng đường chạy không giảm 81.4% ở set_000000 N=10), mr2_predict.py (MAE u giảm 29% so với mức nền, CV theo file; set_000000 nằm trong tập train nên số dự đoán cho đề này bị lạc quan).
- Chưa làm: chỉnh tham số GLS cho N nhỏ bằng A/B, lấp mép phải bằng mảnh nhỏ góc tự do, tính L(N+1) liên tục từ L(N).

### 9c. A/B cấu hình GLS cho N nhỏ và ghép khối T3 (16/12)
- A/B 5 cấu hình có sẵn (--config), 12 đề, N=5 và 10, 8 s, 1 seed (21 ca so sánh được): fine -1.03% (thắng 15/21), patient -0.15%, coarse +0.13%, local +0.09% so với base.
- Kiểm lại cấu hình fine trên 12 đề khác (22 ca): -0.98% (thắng 19/22). Gộp 43 ca: thắng 34/43. Nhiễu seed khoảng 2% nên kết luận dựa vào tỉ lệ thắng ổn định giữa hai tập, không dựa vào một con số. Đã đặt `fine` làm mặc định của chế độ `--sets` (chế độ gốc vẫn dùng lựa chọn học máy).
- Ghép khối T3 (`tools/mr2_compose.py`): L(a+b) <= L(a)+L(b)+1,001. 19 ca (12 đề, N=10, 20): ngắn hơn chạy thẳng trung bình 1,08%, thắng 15/19, 19/19 hợp lệ. Bảng set_000000 sau T3: 24/29 giá trị N được cải thiện, trung bình -1,99% (`results/mr2/bang_L_theo_N_set000000_T3.csv`).
- Lấp mép phải bằng mảnh nhỏ: không làm. Mỗi bộ phải đủ mọi mảnh nên không có mảnh phụ để lấp; việc dời mảnh cuối vào chỗ trống ở bên trái đã là việc của vòng GLS co dải.

### 9d. Kiểm tra đề biên (stress_jawy, N=5 và 10, 8 s) (16/12)
- 14 file x 2 giá trị N = 28 lượt: 28/28 đầu ra hợp lệ theo checker, không lỗi chạy. Gồm hình tròn, đa giác 256 đỉnh, 30 loại mảnh, mảnh khuyết hình chữ L/U/T/sao, mảnh mỏng thẳng hàng, tam giác nhỏ nhất, mảnh khổng lồ cộng cát.
- Các ca không đủ chỗ (s04, s05, s06 N=10, s07 N=10, s14) trả status infeasible, mã thoát 3, và số bộ tối đa xếp được (1 đến 9 bộ), đúng thiết kế.
- Lỗi nhỏ còn lại: với đề có n = 0 (s02, s03) đầu ra đúng nhưng file báo cáo `--report` không được ghi mới, nên dễ đọc nhầm báo cáo cũ. Chưa sửa.

### 9e. Chạy toàn bộ 1000 đề train, N=10 (16/12)
- 1000/1000 đề: đầu ra hợp lệ theo checker (không lỗi, không vi phạm khe). 892 đề xếp đủ 10 bộ trong 6000 mm; 108 đề cần hơn 6000 mm nên báo infeasible và trả số bộ tối đa vừa vải (vẫn hợp lệ).
- Trong 892 đề vừa vải: mật độ u trung bình 0.793 (0.710 đến 0.870), L/LB trung bình 1.263, L trung vị 3328 mm (1553 đến 5999). Mỗi đề tối đa 4.4 s (6 s ngân sách, 1 seed). Dữ liệu: `results/mr2/p1_full1000_N10.csv`.

### 9f. Toàn bộ 1000 đề train, N = 5, 10, 20 (16/12)
Một seed, 6 s (N=5, 10) và 8 s (N=20). Đề không vừa 6000 mm (infeasible) vẫn cho đầu ra hợp lệ nhưng không tính vào u và L.

| N | số đề chạy | hợp lệ | vừa vải | u trung bình (min-max) | L/LB | L trung vị (mm) |
|---|---|---|---|---|---|---|
| 5 | 1000 | 1000 | 1000 | 0.801 (0.722-0.875) | 1.249 | 1743 |
| 10 | 1000 | 1000 | 892 | 0.793 (0.710-0.870) | 1.263 | 3328 |
| 20 | 1000 | 1000 | 369 | 0.794 (0.709-0.849) | 1.260 | 4643 |

Kết luận: mật độ gần như không đổi theo N (khoảng 0.79 đến 0.80), nên L tăng gần tuyến tính theo N. Số đề vừa vải giảm mạnh khi N tăng (1000, 892, 369 đề), nên với N lớn phần lớn đề phải dùng đường gốc (bài mihu) hoặc báo infeasible.

### 9g. Đính chính ghép khối T3 và đo sparrow (16/12)
- **Đính chính mục 9c:** mức giảm L 1,08% của ghép khối T3 là do ngân sách không bằng nhau (ghép khối chạy tới 6 khối x 5 s, chạy thẳng chỉ 10 s). Tập phát triển (84 ca N=10): ghép 5 s/khối so với thẳng 10 s: -2,04%, thắng 76/84, Wilcoxon p=4e-13. Nhưng khi cho chạy thẳng 30 s (cùng tổng thời gian, 27 ca N=10): ghép khối +0,19%, thắng 10/27, p=0,43, tức không khác biệt. Kết luận: ghép khối KHÔNG tốt hơn khi tính công bằng thời gian. Ý nghĩa còn lại: nó là cách dùng thời gian hợp lý khi N lớn và có thể dùng khối đã tính sẵn.
- Khớp khối xoay 180 độ (`tools/mr2_mesh.py`): chỉ rút 0,02 đến 0,15%, bỏ.
- sparrow 0.3.0 (MIT, `min_item_separation`=1,0005, xoay liên tục, 2 luồng) so với lõi C++ cùng thời gian: N=10, 15 s, 10 đề: lõi C++ ngắn hơn trung bình 2,07%, thắng 10/10; N=20, 60 s, 5 đề: C++ thắng 5/5 (khoảng 1 đến 3%). Chưa kiểm hợp lệ đầu ra sparrow vì không cần dùng.
- Số liệu: `results/mr2/ab_compose_dev.csv`, `ab_compose_fair.csv`, `sp_cmp10.csv`, `sp_cmp5_n20_60.csv`.

### 9h. Cải tiến MR2: sửa lỗi ngân sách thời gian, tách cặp Stage 2, bước co mịn, tương thích web checker (17/12/2026)
- **Sửa 3 lỗi kỹ thuật trong lõi MR2:**
  1. Lỗi `--report` với đề không khả thi (`n = 0`, vd. `s02`, `s03`): nay luôn ghi báo cáo JSON mới (`status: "infeasible"`, `sets: 0`), xuất nghiệm rỗng hợp lệ và trả mã thoát `3`.
  2. Lỗi lãng phí 60% thời gian & chết bước tách cặp trong `main.cpp`: trước đây `sets_tiled` chỉ chạy `0,4 * budget` rồi thoát ngay khi khả thi (biến `dl` không dùng), và `S2.continue_strip` sau `expand_pairs` nhận `dl` đã hết hạn nên chạy 0 vòng. Nay tách rõ **Stage 1 (40%, single + pairs)** → kiểm khả thi trong `Lorig` → **Stage 2 (60%, tách cặp ra mảnh rời và tiếp tục co dải các phương án tốt nhất)**; khôi phục `inst.L = Lorig` trước `finalize()`; nếu `req > n_ub` chuyển thẳng sang `original_pipeline` với 100% thời gian; sửa `continue_strip` không nhảy lại bước co 1% sau khi đã hội tụ ở `shrink_min`.
  3. Tương thích web checker (`output.cpp`, `shape.cpp`): xuất thêm `piece_ref` (`<basename>::<A..Z,AA..>`), `rotation`, `x`, `y` khớp `re()` (< 1e-9 mm), và bộ bảo vệ `fix_web_parallel_edges` xoay lệch $\delta$ siêu nhỏ chỉ khi phát hiện cặp cạnh song song gây báo sai ở hàm `un()` của web checker (tắt khi dùng `--grain` để giữ đúng 0°/180°).
  4. Sửa lỗi `--grain` trong `search.cpp` (`swap_large` trước đây tráo cả `pose.th` giữa hai loại mảnh có `theta0` khác nhau làm lệch góc sợi): khi bật `--grain` chỉ tráo tọa độ `(x, y)`, giữ nguyên góc 0°/180° của từng mảnh. Sửa lỗi chia 0 ở `mr2_knife.py` khi đầu ra rỗng.
- **Tối ưu hình học & ghép cặp mảnh lõm:**
  - `layout.cpp`: tính trước tọa độ/bbox/nghịch đảo bình phương độ dài cạnh trong `poly_poly` và đưa hằng ra ngoài vòng trong `overlap_proxy`.
  - `pairs.cpp`: tăng `kMaxTypes` 8 → 12 (vẫn giới hạn 2% thời gian), bổ sung quét lưới 5×5 trong hộp bao khi mảnh lõm sâu (`fill < 0.72`) để tìm tư thế cài vào hốc lõm, chọn cầu nối `keyhole` không cắt cạnh.
- **Chỉnh tham số GLS cho MR2 trên `phat_trien` (không chạm `giu_rieng`):**
  - Vòng 1 (`phat_trien[0:15]`, N ∈ {5, 10}, 30 cặp, 6 s, 2 luồng): giảm kiên nhẫn (`noimp 60/70`, `strikes 2`, `pool 10/15`, `shrink-init 0.02`, `stage1 0.30`) đều kém hơn mặc định +0,21% đến +0,37%.
  - Vòng 2 (`phat_trien[0:15]`, 30 cặp): bước co mịn `--shrink-init 0.007 --shrink-min 0.0005` thắng **−0,379% ± 0,178%** (18/12, Wilcoxon p = 0,046).
  - Kiểm chứng chéo độc lập (`phat_trien[15:40]`, 45 cặp ok): `--shrink-init 0.007 --shrink-min 0.0005` tiếp tục thắng **−0,156% ± 0,171%** (27/18; gộp 75 cặp: thắng 45/75, TB −0,245%). Đã đặt làm mặc định riêng cho chế độ `--sets` (chế độ đề gốc giữ nguyên 0,01 / 0,001).
- **Đo A/B chốt so với `mr2-tools` gốc trên 40 đề chưa đụng thuộc `phat_trien[40:80]`** (N ∈ {5, 10}, 80 cặp, 8 s, 2 luồng, xen kẽ thứ tự chạy; `results/mr2/ab_mr2_improve_dev40_8s.csv`):
  - **80/80 hợp lệ** theo checker, `max_t = 7,10 s < 8,0 s`.
  - **N = 5 (40 cặp ok):** L ngắn hơn **−1,959% ± 0,201%** (trung vị −1,564%), u: 0,8041 → 0,8201 (+1,60 điểm %), thắng **39/40**, Wilcoxon p = 4,32e-08.
  - **N = 10 (34 cặp ok):** L ngắn hơn **−2,241% ± 0,231%** (trung vị −2,214%), u: 0,7988 → 0,8171 (+1,83 điểm %), thắng **32/34**, Wilcoxon p = 9,26e-07 (6 ca không vừa: tổng bộ 45 = 45).
  - **Gộp (74 cặp ok):** L ngắn hơn **−2,088% ± 0,151%** (trung vị −1,864%), u: 0,8017 → 0,8187 (+1,71 điểm %), thắng **71/74**, Wilcoxon **p = 3,38e-13**.
- **Đo 3 seed trên đề mẫu & ca khó (N = 5, 8 s, 2 luồng):** `set_000000` 1003,2 → 988,3 mm (**−1,49%**, u 0,8339 → 0,8465); `s09_max_types` (30 loại mảnh) 2860,4 → 2799,8 mm (**−2,12%**, u 0,5820 → 0,5945); `s10_concave_LTU_star` (L/T/U/sao lõm) 2833,3 → 2704,1 mm (**−4,56%**, u 0,5882 → 0,6165, +2,83 điểm %).
- **Công cụ & kiểm thử bổ sung:** `mr2_run.py` (wrapper bắt buộc qua checker + `src/verifier.py` + kiểm định dạng web, tùy chọn `node check.mjs`), tích hợp & sửa lỗi `mr2_multi.py` (đa size S/M/L, sửa biên hình tròn) và `mr2_defects.py` (vải lỗi, giữ đồng bộ `rotation/x/y`), nâng cấp `mr2_predict.py` chạy không cần `scikit-learn` (RBF Kernel Ridge thuần NumPy + chống rò rỉ dữ liệu, MAE 0,012 trên 599 đề `huan_luyen`), và bộ test tự động `tests/test_mr2.py`. Tập `giu_rieng` (200 đề) vẫn giữ nguyên hoàn toàn chưa đụng.
