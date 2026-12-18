# Nhật ký thí nghiệm solver C++ (cập nhật 18/12/2026)

File này liệt kê **mọi hướng đã thử** cho solver trong `solver_cpp/`: hướng đã giữ, hướng trung tính, hướng làm kém đi, và hướng đang đo. Mục đích là để người (hoặc agent) tiếp theo không thử lại những gì đã biết là không có lợi. Mô tả thuật toán đầy đủ nằm trong `solver_cpp/README.md`. Lý do chọn từng quyết định chính (và vì sao không chọn phương án khác) ở mục 9.

> **Trạng thái mã nguồn.** Mã tương ứng với mọi hướng đã giữ nằm ở commit `106b65c` (nhánh `mihu`). Các hướng làm kém đi đã gỡ khỏi mã, chỉ còn số liệu ở đây.
>
> **Mô hình LightGBM** (prior góc xoay, chọn cấu hình) và model card: [MihuCoding/nesting-solver-lightgbm](https://huggingface.co/MihuCoding/nesting-solver-lightgbm) trên Hugging Face (public).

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
| v4 (v3 + pool + noimp 100) | 18.781 | 83,44% | 84,88% | 0,8106 | +25 bộ: hơn ở 81 file, kém ở 56; hiệu suất +0,11 ± 0,06 điểm % *(lưu ý: xoay tới 45°, vi phạm `≤ 8°` ở 799/1000 file)* |
| v5 (v4 + `--tile-frac 0.97`) | thử 250 file | | | | kernel `nesting-v5-{0..3}`. Thử trên shard 0 với mã v4: +11 bộ, hơn ở 11 file, **không kém file nào**, hiệu suất +0,22 ± 0,07 |
| **`nesting-8deg`** (`--max-tilt 8`, micro-tilt `±8°`, cavity, AABB phẳng + `row_w_`, cài khối `T+rot180`, `n+1`, `tf97`) | **18.823** | **83,63%** | **85,07%** | **0,8126** | **+42 bộ** vs v4 (`82` thắng / `40` thua / `878` hòa; `+0,19 ± 0,06 pp`); 100% `≤ 8,00°`, `0` lỗi (`nesting-8deg-{0..4}`) |
| **`nesting-8deg` + `SPOON v2`** *(xếp thìa dải cong + `slab_envelope` + 75% luồng Stage A trên 312 file cong)* | **18.893** | **83,94%** | **85,39%** | **0,8153** | **+112 bộ** vs v4 (`140` thắng / `28` thua / `832` hòa; **`+0,46 ± 0,06 pp`, `7,7σ`**); riêng 312 file cong **+70 bộ** vs `nesting-8deg` (`70` thắng / `3` thua; `+0,86 ± 0,11 pp`). 100% `≤ 8,00°`, `0` lỗi, `max_t = 96,6s` (`results/kaggle_spoon8_1000.csv`) |

0 lời giải không hợp lệ ở mọi bản. Không file nào đạt đúng cận trên; thường thiếu 2–5 bộ.

**Bài học từ v4:** pool + noimp 100 cho +0,61 ± 0,14 điểm % ở A/B mức khối (một khối, một luồng, xếp từ đầu trong 40 s), nhưng trên toàn tập chỉ còn +0,11 ± 0,06. Giả thuyết (chưa kiểm chứng): trong pipeline thật, mỗi khối còn được chạy tiếp ở giai đoạn B, có mảnh ghép đôi và khối tuần hoàn, nên phần lợi của một lần xếp từ đầu bị pha loãng. Mọi kết quả A/B mức khối cần được xác nhận lại bằng toàn tập.

## 3. Hướng đã giữ (đang là mặc định)

| Ngày | Kỹ thuật | Bằng chứng | Ở đâu |
|---|---|---|---|
| trước 10/12 | GLS kiểu sparrow: tách chồng lấn với trọng số phạt, co dải, ép trọng lực, đổi chỗ 2 mảnh lớn khi bế tắc | Nền của mọi thứ | `src/search.cpp` |
| trước 10/12 | Ghép khối k bộ + knapsack phủ 6000 mm | 170 → 175 bộ trên 10 file (30 s) | `src/tiling.cpp` |
| 10/12 | Tăng tốc GLS: ứng viên chỉ dời thì cộng độ dời, kết luận va chạm sớm bằng pole, đo chồng lấn bằng float vector hóa, `-O3` | Lượt dời/giây ×1,6; mật độ +0,36 điểm % ở strip packing 12 s. Không thấy ở benchmark 100 s (184 = 184 bộ) | `src/layout.cpp` |
| 10/12 | Prior xoay LightGBM: P(cạnh dài nằm dọc tấm) | +0,26 ± 0,18 điểm % so với prior cũ (70% nằm ngang). Hằng số 0,3 cũng được +0,29 ± 0,22 | `src/learned.cpp`, `ml/train.py`, [Hugging Face](https://huggingface.co/MihuCoding/nesting-solver-lightgbm) |
| 10/12 | Cấu hình `fine` (rút gọn đỉnh 0,1% thay vì 0,3%) | +0,38 điểm % so với `base` | `src/learned.cpp` |
| 10/12 | Khối tuần hoàn (biên tuần hoàn theo x, co chu kỳ) | Mật độ hiệu dụng +0,75 ± 0,10 điểm %, thắng 36/40 | `src/tiling.cpp`, `src/layout.hpp` |
| 10/12 | Ghép đôi mảnh (pairwise clustering của GCS, Elkeran 2013), cặp cứng dạng keyhole | +1,13 ± 0,29; kết hợp với tuần hoàn +2,17 ± 0,23, thắng 38/40 | `src/pairs.cpp` |
| 11/12 | Cắt chu kỳ ở chỗ ít mảnh thò ra nhất (130–190 mm → 15–25 mm) | Trước khi sửa, khối tuần hoàn không bao giờ được chọn | `rewrap_min_extent` |
| 12/12 | **24 pole** thay vì 12 | +0,43 ± 0,14 (16 pole +0,30; 32 ngang 24; 48 kém hơn 24 −0,11) | `apply_config` case 1 |
| 12/12 | **92% thời gian cho pha khối** thay vì 80% | Pha toàn cục thêm được bộ ở 0/48 lượt chạy thử | `--tile-frac` |
| 14/12 | Pool + noimp 100 (xem 2 dòng dưới) trên toàn tập | v4: 18.781 bộ, +25 so với v3 | |
| 14/12 | **Ở lại chiều dài tách thất bại, pool 20 sơ đồ gần khả thi** (pha khám phá của sparrow): chỉ ở bước co nhỏ nhất | Pool 20: +0,18 ± 0,09 và +0,15 ± 0,06 (2 lần đo, 20 s). Pool 5: +0,08; pool 100: +0,17 | `Searcher::persist`, `SearchParams::pool_tries` |
| 14/12 | **Tách kiên nhẫn hơn: 100 vòng không cải thiện mới tính một strike** (trước là 40) | Cùng pool 20, ở 40 s: **+0,61 ± 0,14**, thắng 26/40. 70 vòng +0,19; 150 vòng +0,55. Ở 20 s: 200 vòng +0,46, 400 vòng +0,34 | `SearchParams::sep_no_improve` |
| 14/12 | Dừng sớm trong `overlap_proxy` khi tổng vượt ngưỡng của `eval` (quyết định không đổi) | Lượt dời/giây +3–10% (đo thô) | `src/layout.cpp` |
| 15/12 | `poly_poly`: tính hộp bao các cạnh gần của mảnh b một lần, lọc cạnh của a theo hộp bao chung của các cạnh đó (quyết định không đổi) | Lượt dời/giây **+8,5%**, 6/6 file nhanh hơn (+3% đến +15%); đo bằng cách chạy đồng thời bản cũ và mới | `src/layout.cpp` |
| 16/12 | Khóa góc `--max-tilt 8` + ghép cặp vi nghiêng `±8°` + `cavity_contact` + AABB phẳng/`row_w_` + cài khối `T+rot180` + Stage B `n+1` + `--tile-frac 0.97` | Toàn tập 1000 file (`nesting-8deg`): **18.823 bộ (+42 vs v4)**, `81,26%` util, 100% `≤ 8,00°`, `0` lỗi; tốc độ moves/s `+9,2–10,5%` | `src/{shape,layout,pairs,tiling,search,main}.cpp` |
| 16–18/12 | **Spoon-Stacking v1 + v2** cho dải cong (`conv < 0,60`): xếp thìa cùng loại `k=2..12` & liên loại cùng độ cong + bao ngoài `slab_envelope` (số đỉnh hằng số) + tự cấp 75% luồng Stage A & stack vừa `≤ 6` (`has_spoon`) | Toàn tập 1000 file (`nesting-8deg` + `nesting-spoon`): **18.893 bộ (+112 vs v4, +70 trên 312 file cong: 70 thắng / 3 thua)**, `81,53%` util (`85,39%` cận trừ khe), `0` lỗi, `≤ 8,00°` | `src/pairs.{hpp,cpp}`, `src/main.cpp`, `CONTEXT_SPOON_EDA.md` |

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
| v5 = v4 + `--tile-frac 0.97` | Toàn tập, kernel `nesting-v5-{0..3}`, so từng file với v4 | Đang chạy (từ 15/12) |
| Chiều dài khối mục tiêu 600 mm (`--tile-mm 600`, cùng tile-frac 0.97) | 125 file (`--shard 1/8`), kernel `nesting-v5t600-1`, so với các file tương ứng của `nesting-v5-1` | Đang chạy. Ở mức khối (mật độ hiệu dụng, 40 s): 400 mm +0,12 ± 0,28; 600 mm +0,18 ± 0,13; 1200 mm −0,68 ± 0,17 |

## 6. Phát hiện quan trọng

- **Phần thiếu nằm ở mật độ, không ở đuôi tấm.** Trên 250 lời giải baseline, mật độ theo chiều dài đã dùng trung bình 0,831.
  - Để thêm 1 bộ cần tăng mật độ tương đối: trung vị 2,4%. 53/250 file chỉ cần ≤ 1%; 100/250 file cần ≤ 2%.
  - Đuôi tấm bỏ trống: trung vị 168 mm. Đây là phần lẻ dưới 1 bộ, không tránh được.
- **Mật độ ≈ tỉ lệ diện tích/bao lồi** (ví dụ 902: 0,78 so với 0,78). Các mảnh lõm gần như chưa cài vào nhau. Ảnh lời giải cho thấy hai kiểu chỗ hở: khe hình nêm giữa các thân quần vát cạnh nhau, và hõm đáy quần.
- **Nhiễu seed lớn hơn hiệu ứng của thời gian** (đo trên 1 file, đã được thay bằng số đo 40 file ở mục "Best-of-N" dưới đây). Khối 071 k=3: 8 seed × 38 s cho 0,776–0,807. Tăng 4 lần thời gian chỉ được +0,4%. Seed tốt nhất ở 19 s cũng là tốt nhất ở 77 s: đã vào cực tiểu sâu thì chạy tiếp không thoát ra.
- **Profile** (luồng lấy mẫu RIP mỗi ~1 ms, MinGW gprof không dùng được): `overlap_proxy` 44% thời gian, `poly_poly` (va chạm đoạn–đoạn) 24%, `conflict` 6%, `transform_shape` 4%.
- **Prior góc:** khi bốc góc đều, chỉ ~28% mảnh cuối cùng nằm ngang. Mảnh dài nên nằm ngang khổ vải để khối ngắn lại.
- Khe cắt chiếm trung bình 1,6% diện tích (tối đa 2,9%). Độ lồi trung bình (diện tích/bao lồi) là 0,884.

### Phân tích pipeline (15/12, 24 file × 100 s, 4 luồng, `--tile-frac 0.97`)

Đọc log của solver (dòng `stage A:` và danh sách khối cuối):
- **Khối ghép đôi thắng 65/84 khối tốt nhất (77%)**, trong khi giai đoạn A chia đôi số luồng cho khối đơn.
- **Giai đoạn B rút ngắn khối thẳng rất ít:** trung bình 0,54%, trung vị 0,41% so với cuối giai đoạn A.
- **Khối tuần hoàn chỉ ngắn hơn khối thẳng cùng k trung bình 0,58%** (trung vị 0,43%). Chỉ 11/24 file thực sự dùng bản sao tuần hoàn; ở các file còn lại, phần mảnh thò ra 2 đầu xóa hết phần lợi.
- Kết luận: mật độ được quyết định chủ yếu ở giai đoạn A (xếp mới). Đang thử `--paired-share 0.75` (3/4 luồng giai đoạn A cho khối ghép đôi) và `--stage-a 0.65` (giai đoạn A dài hơn), mỗi cái trên 250 file.

| Ngày | Thử | Kết quả |
|---|---|---|
| 15/12 | Bảng sin/cos chính xác cho góc bội số 90° trong `transform_shape` (tránh gọi `sincos`, 3% thời gian) | Không nhanh thêm đo được; sai số làm tròn khác đi làm đường tìm kiếm rẽ khác. Đã gỡ |

### Best-of-N seed và thời gian mỗi lượt (16/12, kernel `nesting-bestn-{0..3}`)

Câu hỏi: chạy N lượt độc lập rồi giữ khối tốt nhất thì được bao nhiêu, và với cùng tổng thời gian CPU thì nhiều lượt ngắn hay ít lượt dài tốt hơn. Dùng để quyết có nên bỏ giới hạn 8 luồng hay làm bản GPU. 40 file holdout, mật độ khối (harness, một luồng mỗi lượt), 40 s × 32 seed và 160 s × 8 seed; 3200 lượt, không lượt nào lỗi. Phân tích: `ml/best_of_n.py` (kỳ vọng chính xác của max khi bốc N trong m seed).

| Khối | 1 lượt 40 s | Best-of-N ở 40 s, so với N=1: N=4 / 8 / 32 | Ngoại suy chuẩn N=256 / 1024 | 1 lượt 160 s so với 1 lượt 40 s | 4 lượt × 40 s so với 1 lượt × 160 s (cùng CPU) |
|---|---|---|---|---|---|
| Thường (`cfg=fine ml=1`) | 0,8198 | +0,81 / +1,11 / +1,60 | +2,20 / +2,53 | **+0,82 ± 0,04**, hơn ở 40/40 | −0,09 ± 0,04, thắng 15/40 |
| Ghép đôi (`pairs=0.05`) | 0,8260 | +0,55 / +0,77 / +1,13 | +1,55 / +1,78 | **+0,66 ± 0,05**, hơn ở 40/40 | −0,13 ± 0,03, thắng 10/40 |

(điểm %; sai số chuẩn của các cột best-of-N là 0,03–0,08)

- **Cùng tổng CPU, lượt dài thắng nhẹ** ở mọi mức ngân sách đã đo (−0,09 đến −0,19 điểm % cho phía nhiều lượt ngắn). Đổi tốc độ lấy số lượt (kiểu GPU: nhiều lượt nhưng mỗi lượt chậm) là lỗ nhẹ.
- **Thời gian mỗi lượt quan trọng hơn ước tính cũ**: ×4 thời gian được +0,66–0,82 điểm %, tức khoảng +0,33–0,41 mỗi lần gấp đôi, không phải +0,4% cho ×4 như số đo trên 1 file.
- **Best-of-N có lợi khi phần cứng tăng thêm** (thêm lõi, cùng thời gian thực): mỗi lần gấp đôi N được +0,2–0,4 điểm %, giảm dần. Mô hình chuẩn khớp số đo tới N = 32 (sai lệch ≤ 0,03). Ngoại suy N ≥ 256 độ tin thấp.
- Độ lệch chuẩn theo seed: 0,78 / 0,63 (thường, 40 / 160 s), 0,55 / 0,39 (ghép đôi): nhỏ hơn con số 1,1% cũ.
- Đây là số đo mức khối. Pipeline thật chia luồng cho nhiều kích thước khối và giai đoạn B, nên lợi ích trên toàn tập có thể nhỏ hơn (bài học v4: +0,61 ở mức khối còn +0,11 trên toàn tập).

## 7. Chưa thử, có thể đáng thử

- Dùng nhiều thời gian hơn: solver dừng ở ~96,6 s trong khi giới hạn là 120 s. Theo đường cong thời gian, `--time 110–115` có thể thêm ~0,1–0,2 điểm %, nhưng đội phải chốt biên an toàn.
- Tách chồng lấn song song kiểu sparrow (nhiều worker trên cùng một sơ đồ, giữ kết quả tốt nhất mỗi vòng). **Tạm gác:** mọi luồng đang bận xếp các khối khác nhau, và nhiễu seed cho thấy nhiều lần chạy độc lập đã đa dạng hóa tương đương; phải bớt số khối chạy song song mới có luồng cho worker.
- Nén bằng quy hoạch tuyến tính (giữ quan hệ trái–phải giữa các mảnh, tối thiểu chiều dài) ở cuối mỗi khối. **Tạm gác:** cần bộ giải LP (không có thư viện ngoài), và giai đoạn B cho thấy nén thêm một khối đã chặt chỉ được ~0,5%.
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

## 9. Lý do chọn từng quyết định chính

Mỗi dòng ghi: vì sao chọn, các phương án khác đã cân nhắc, và cơ sở (bài báo, số đo, hay đặc điểm của đề).

| Quyết định | Vì sao chọn | Phương án khác đã cân nhắc, vì sao không chọn | Cơ sở |
|---|---|---|---|
| **Quy về strip packing**: xếp được n bộ khi và chỉ khi dải ngắn nhất chứa n bộ ≤ 6000 mm | Bài toán "nhiều bộ nhất trên tấm cố định" có phương pháp mạnh nhất ở dạng strip packing | Tối đa hóa số bộ trực tiếp: hàm mục tiêu rời rạc, rất khó tìm kiếm cục bộ | Tương đương toán học; khung của sparrow |
| **GLS kiểu sparrow** (cho phép chồng lấn tạm, phạt có trọng số, co dải) | Hiện là phương pháp mạnh nhất cho xếp đa giác bất quy tắc trên các bộ benchmark chuẩn; mã nguồn mở nên kiểm chứng được | (1) Xếp tham lam trái–dưới + thuật toán di truyền chọn thứ tự: kém vài điểm % mật độ. (2) No-fit polygon (GCS, SVGnest): NFP của đa giác lõm 256 đỉnh, xoay tự do, khó tính bền vững và tốn bộ nhớ. (3) MIP/chính xác: chỉ giải được vài chục mảnh, đề có 100–400 mảnh/tấm trong 120 s. (4) Học tăng cường đầu–cuối: không có dữ liệu/thời gian, và các công trình đã đọc chưa hơn metaheuristic ở bài toán cỡ này | Khảo sát SOTA (Gardeyn & Vanden Berghe 2025; Elkeran 2013; các bài MergeDJD 2026) |
| **C++17, không thư viện ngoài, build `-static`** | GLS cần hàng triệu phép thử va chạm mỗi phút; máy chấm chưa rõ môi trường | Python/NumPy: ước lượng chậm 1–2 bậc độ lớn ở vòng lặp va chạm (chưa đo). Rust (như sparrow): đội quen C++ hơn | Đo: một lần `eval` ~2 µs |
| **Ghép khối k bộ + knapsack** | Mọi bộ giống hệt nhau: xếp chặt một khối nhỏ rồi nhân bản; GLS trên 30–100 mảnh hội tụ tốt hơn nhiều so với 400 mảnh của cả tấm | GLS trên cả tấm (pha toàn cục): 0/48 lần thêm được bộ | 170 → 175 bộ trên 10 file (30 s); đặc điểm đề (bộ lặp lại) |
| **Khối tuần hoàn** | Khối thẳng có 2 vách đứng nên các bản sao không cài răng lược vào nhau; biên tuần hoàn bỏ vách đó, chỉ mất phần thò ở 2 đầu dãy | Khối thẳng dài hơn: ít vách hơn nhưng GLS chậm hơn (1200 mm kém 800 mm 0,68 điểm %) | +0,75 ± 0,10 điểm %, thắng 36/40 |
| **Ghép đôi mảnh dạng keyhole** | Thân trước/sau của quần cài vào nhau khi xoay 180°; ghép sẵn giúp GLS không phải tự tìm cách cài | Đối tượng nhiều đa giác: phải sửa mọi hàm hình học. Keyhole (2 đường bao nối bằng cầu nối độ rộng 0) dùng lại nguyên mã va chạm, pole, điểm-trong-đa-giác | "Pairwise clustering" của GCS (Elkeran 2013); đo +1,13 ± 0,29 |
| **Giữ cặp 2 mảnh, không gộp 3–4** | Gộp nhiều hơn không có lợi | MergeDJD (gộp lặp nhiều mảnh) | Đo: +0,03 / −0,08, trung tính |
| **LightGBM chỉ chạy 1 lần lúc khởi động** | Dữ liệu dạng bảng, vài nghìn dòng: cây tăng cường là lựa chọn chuẩn; xuất được thành mảng C++, không cần thư viện lúc chạy | Mạng nơ-ron: cần nhiều dữ liệu hơn, khó nhúng vào C++. ML trong vòng lặp tìm kiếm: một lần dự đoán chậm hơn một lần `eval` (~2 µs) | logloss holdout 0,538 so với 0,593 của hằng số; nhưng mật độ chỉ hơn hằng số trong sai số |
| **4 góc trục trong hệ hộp bao nhỏ nhất** | Rập quần là các mảnh dài; hệ hộp bao nhỏ nhất làm mảnh chiếm ít chỗ nhất khi nằm dọc/ngang | Xoay tự do (`--free`), góc dựng thẳng cạnh vát, hệ theo hướng gốc của file đề: đều kém hơn | Đo: hướng gốc −1,86 ± 0,19; góc vát −0,31; `--free` kém hơn ở benchmark |
| **24 pole** | Đo chồng lấn chính xác hơn với mảnh dài, mảnh cong | 12/16/32/48 pole | Quét: 16 +0,30, 24 +0,43, 32 ngang 24, 48 kém hơn |
| **92% thời gian cho pha khối** | Pha toàn cục gần như vô dụng | Giữ 80% | 0/48 lượt pha toàn cục thêm được bộ; v3 +136 bộ trên 1000 file |
| **Pool sơ đồ gần khả thi ở bước co nhỏ nhất** | Phát hiện: kết quả phụ thuộc seed nhiều hơn thời gian, vì đã kẹt cực tiểu sâu thì chạy tiếp không thoát. Ở lại chiều dài khó và xáo trộn có kiểm soát là cách thoát | Chạy lại nhiều lượt từ đầu (`--restarts`): +4 bộ/250 file, không có ý nghĩa. Dùng pool ở mọi bước co: −0,31 | Pha khám phá của sparrow; đo +0,15–0,18 |
| **Tách 100 vòng không cải thiện** | Cho mỗi lần tách đủ thời gian hạ chồng lấn trước khi bỏ cuộc | 40 (cũ), 70, 150, 200, 400 vòng | Sparrow dùng giới hạn lớn hơn mình nhiều; quét: 100 tốt nhất (+0,61 ± 0,14 cùng pool) |
| **Không làm mỗi bước dời đắt hơn** | Thời gian là tài nguyên chính: lượt dời rẻ thì có nhiều lượt hơn | Tinh chỉnh top-2/3 (như sparrow), trọng số GLS mạnh hơn, nhiều mẫu hơn | Đo: −0,42 / −0,80 / −0,66 |
| **Dừng sớm trong `overlap_proxy`** | Hàm này chiếm 44% thời gian; dừng sớm không đổi quyết định nào | AVX2: chỉ +0–8% và có rủi ro máy chấm thiếu lệnh | Profile bằng luồng lấy mẫu RIP |
| **Đánh giá bằng A/B so cặp 40 file × 2 seed, chốt bằng 1000 file** | Nhiễu seed ~1,1% lớn hơn hầu hết hiệu ứng cần đo | Benchmark 10–16 file như lúc đầu: từng cho kết luận sai (ví dụ 319 = 319 bộ không phân biệt được) | Độ lệch chuẩn đo trên 8 seed × nhiều file |
| **Khe 1,0001 mm khi tìm kiếm** | An toàn trước sai số làm tròn; checker cần ≥ 1 − 1e-6 | Khe đúng 1 mm: thêm được bộ ở ca vừa khít (s07: 9 → 10) nhưng rủi ro lời giải không hợp lệ | Đội cần chốt (xem README, mục Biên an toàn) |
