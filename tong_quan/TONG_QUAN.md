# Tổng quan dự án: xếp rập lên vải (IT Hackathon 2026)

> Cập nhật: 12/12/2026, 18:20. Đọc file này để biết chương trình làm gì, đang đứng ở đâu, gặp vấn đề gì và làm gì tiếp.
>
> Số liệu lấy từ các báo cáo trong repo (`results/*_report.md`) và kết quả Kaggle 1000 đề (thư mục `kaggle_kq/` cạnh file này).
> Muốn tự phân tích: kết quả từng đề ở `kaggle_kq/<tên kernel>/result.csv`; đặc trưng đề gộp với kết quả mọi kernel ở `eda/data/master.csv` (xem `README.md` cùng thư mục).
> Chỗ nào ghi "cloud" là đo trên máy cloud 4 CPU, chỗ nào ghi "Kaggle" là đo trên máy Kaggle 4 CPU với 4 tiến trình song song.
> Thuật ngữ được giải thích ở mục 10.

---

## 0. Đọc nhanh trong 1 phút

- **Bản tốt nhất trên Kaggle (từ 13:25 ngày 12/12) là "mbr-m6":** mbr-moi (góc MBR, tắt GLS, `--retry moi`) cộng nước thử lại M6 (đổi tập góc gốc ↔ MBR cho loại mảnh hỏng), nhánh `cloud-retry-ai`.
  **18,27 bộ/đề** (82,5 % cận trên). So với mbr-moi: **+0,086 ±0,018 bộ/đề, hơn 83 đề, kém 0**; 860 đề sạch +0,079 (66 / 0). So với bản nộp mbr-nogls: +0,117 ±0,023 (127 / 15).
  0 lỗi, đề chậm nhất 97,8 s (0 đề > 100 s). Lợi tăng theo cỡ đề: +0,05 ở đề cận < 15, +0,17 ở đề cận ≥ 35.
  Trước đó: mbr-moi 18,19; mbr-nogls và angles-g0 18,16; nogls 17,97. Bản v1 ban đầu đạt 17,53, nên vải dùng cho mỗi bộ đã giảm khoảng 4,1 %.
- **Lưu ý ràng buộc mới (12/12):** team chốt chỉ xoay theo góc MBR khi mảnh lệch trục ≤ 8° (thực tiễn xưởng may).
  Mọi số Kaggle có góc MBR ở file này đo khi **chưa** giới hạn 8°, nên cần đo lại dưới ràng buộc đó trước khi chốt bản nộp.
- **Bản này chưa nằm ở `main`.** Trên `main`, file `src/placer.py` chỉ có 1 dòng, tức là `main` chưa có solver.
  Code thật nằm rải ở các nhánh `cloud-*` (xem mục 3). Bản chuẩn bị nộp trên máy cá nhân (đặt sẵn mặc định mbr-moi) chưa có M6 và chưa có giới hạn 8°, nên cần làm lại trước khi gộp `main`.
- **Phát hiện quan trọng nhất (11/12):** khoảng **41–80 % thời gian chạy bị phí vào các lượt BLF lặp y hệt nhau**.
  Đây là lý do cho thêm giờ, thêm AI hay thêm cấu hình đều tăng rất ít.
  Sửa lỗi này không đụng tới hình học, nên không có rủi ro làm sai lời giải. **Đây là việc nên làm đầu tiên** (mục 8).
  **Đã đo trên Kaggle (`iu-retry-moi`, 02:05 12/12):** bỏ lượt lặp (`--retry moi`) trên nền nogls cho **+0,055 ±0,022 bộ/đề** (hơn 84 / kém 33), đạt 4 ngưỡng, nhưng nhỏ hơn nhiều so với góc MBR (+0,19).
  **Cộng dồn được (`iu-mbr-moi`, 06:57 12/12):** góc MBR + tắt GLS + `--retry moi` cho **18,19 bộ/đề, +0,031 ±0,020 so với bản nộp** (hơn 62 / kém 33, 860 đề sạch +0,033, 0 lỗi, max 100,7 s). Vừa đủ ngưỡng +0,03 → đề xuất làm bản nộp mới (chờ duyệt).
- **Nền của bản nộp: góc xoay MBR + tắt GLS** (mỗi mảnh xoay theo hình chữ nhật bao nhỏ nhất của nó, dồn hết giờ cho BLF).
  Trên 100 đề kiểm định mới (val100, cloud): **+23 bộ/100 đề** so với nogls (hơn 28 đề, kém 6), tỉ lệ n/cận 81,2 % → 82,2 %, 0 lỗi, max 96,3 s.
  **Kaggle 1000 đề (`iu-mbr-nogls`, 23:49): 18,16 bộ/đề, +0,19 ±0,04 so với nogls (hơn 246 / kém 70), 860 đề sạch +0,18, 0 lỗi, max 99,3 s.** Đạt cả 4 ngưỡng → thay nogls làm bản nộp.
  Bằng angles-g0 về số bộ (hơn 64 / kém 62 đề), nhưng nhanh hơn (0 đề > 100 s, angles-g0 có 10) và chỉ một cấu hình.
- **Chưa biết gì về máy chấm** (CPU, số nhân, phiên bản Python, có cho chạy song song không).
  Nhiều quyết định phụ thuộc vào thông tin này, nên cần hỏi BTC ngay.

---

## 1. Bài toán

| Mục | Nội dung |
|---|---|
| Đầu vào | JSON: kích thước vải L × W = 6000 × 1500 mm, các loại mảnh (đa giác lồi/lõm hoặc hình tròn) và số lượng mỗi loại trong một bộ |
| Đầu ra | JSON: tọa độ đỉnh của từng mảnh đã đặt |
| Ràng buộc | Mảnh nằm trong vải; mọi cặp mảnh cách nhau ≥ 1 mm; được xoay góc bất kỳ, **không lật**; checker cho sai số 10⁻⁶ mm |
| Mục tiêu | Tối đa số **bộ đủ** n. Bộ thiếu mảnh không được tính. Tương đương tối thiểu vải thừa WA = L·W − n·A_bộ |
| Xếp hạng | Theo WA; bằng nhau thì bài chạy nhanh hơn thắng |
| Thời gian | 2 phút mỗi đề. Solver tự đặt `--time 105`, hạn nội bộ 95 s, chừa 10 s cho kiểm tra và ghi file |
| Dữ liệu | 1000 đề huấn luyện ở `../ITHackathon/train` (không commit vào repo) |

**Tiêu chí chấm** (Thể lệ): sáng tạo 20, kỹ thuật & AI 25, khả thi 20, sản phẩm & demo 15, thuyết trình 10, AI có trách nhiệm 10.

**Mốc thời gian:**
- 18/12: đóng băng code (kế hoạch nhóm).
- **20/12 trước 20:00: nộp hồ sơ vòng loại.** Bản nháp ở `ho-so-vong-loai-nhap.md` (máy cá nhân, chưa đẩy lên repo).
- Trước 26/12: công khai repo, cập nhật `AI_USAGE.md`, làm slide (≤ 12 trang) và video (≤ 3 phút).

---

## 2. Chương trình chạy thế nào

Điểm vào là `solve.py input.json output.json`. Mỗi đề đi qua các bước sau, theo đúng thứ tự:

```
1. Đọc đề                         src/io_json.py
2. Khởi động Numba an toàn        src/jit.py      (thư mục chỉ đọc / chưa có cache vẫn chạy được)
3. Tính cận trên có chứng minh    src/bounds.py   (đạt cận thì dừng ngay)
4. Dựng hình                      src/geometry.py + src/nfp.py
     rút gọn đa giác "phình ra" → chia phần lồi → nới mỗi phần thêm khe/2 → xoay 4 góc 0/90/180/270
     → ghép sẵn cặp mảnh xoay 180° nếu khít
5. Pha BLF                        src/placer.py   (mặc định 60 % thời gian còn lại)
     a. Lượt xen kẽ: xếp từng bộ một cho tới khi hết chỗ → được n_xk bộ
     b. AI dự đoán n̂ (src/features.py + src/ml.py, LightGBM) từ đặc trưng hình học và n_xk
     c. Tìm mục tiêu: thử xếp n̂ bộ, rồi tìm nhị phân. Lượt hỏng thì đổi thứ tự mảnh rồi thử lại
     d. (portfolio) chạy thêm các cấu hình BLF khác nếu còn giờ, giữ bố cục tốt nhất
6. Pha GLS co dải                 src/gls.py      (phần giờ còn lại; tắt được bằng --no-gls trên nhánh cloud-val)
     xếp n+1 bộ trên dải dài hơn vải, rồi ép chồng lấn về 0 để co dải về đúng L
7. Tự kiểm tra                    src/verifier.py (viết độc lập, khe 1,0005 mm); bộ nào lỗi thì bỏ bộ đó
8. Ghi kết quả
```

**Ý tưởng cốt lõi.** Mảnh P đặt tại điểm (X, Y) sẽ đụng phần lồi Q khi (X, Y) nằm trong tổng Minkowski Q ⊕ (−P).
Giao tổng đó với một đường thẳng đứng cho ra một *khoảng cấm*. Vì vậy, tìm chỗ trống trên một đường thẳng trở thành bài toán gộp khoảng.
BLF quét X từ trái sang phải (bước 8 mm), trên mỗi đường tìm Y thấp nhất còn trống, rồi trượt mảnh sang trái và xuống cho tới khi chạm.

---

## 3. Bản đồ mã nguồn và các nhánh

### Thư mục và file chính (nhánh `cloud-val`; `cloud-retry` thêm `src/retry.py`, `cloud-retry-ai` thêm `src/retry_ai.py`)

| File | Vai trò | Ghi chú |
|---|---|---|
| `solve.py` | Điểm vào, các cờ dòng lệnh | `--portfolio`, `--portfolio-set`, `--gls-share`, `--no-gls`, `--ml`, `--ml-oof`, `--bound-stop`, `--verbose` |
| `src/placer.py` | BLF, lượt xen kẽ, tìm mục tiêu, portfolio, gọi GLS | ~1180 dòng, trái tim của solver |
| `src/geometry.py` | Xoay/dời, rút gọn phình ra, chia lồi, nới khe, góc MBR | Mọi phép biến đổi chỉ làm hình **to ra**, nên an toàn |
| `src/nfp.py` | Lõi Numba: giao tổng Minkowski với đường thẳng (`_mink_line`) | Chiếm ~97 % thời gian quét |
| `src/gls.py` | Guided Local Search: ép chồng lấn về 0 | Ý tưởng rút gọn từ sparrow / jagua-rs |
| `src/verifier.py` | Kiểm tra lời giải giống checker của BTC | Viết độc lập, chỉ dùng thư viện chuẩn |
| `src/bounds.py` | 3 cận trên có chứng minh | Chứng minh: `results/portfolio_report.md`, mục A1 |
| `src/features.py`, `src/ml.py` | Đặc trưng đề + suy luận LightGBM bằng Python thuần | Mô hình ở `models/*.json`, không cần cài LightGBM khi chạy |
| `src/jit.py`, `src/timer.py`, `src/io_json.py` | Bọc Numba an toàn, hẹn giờ, đọc/ghi JSON | |
| `scripts/benchmark.py` | Chạy nhiều đề, xuất CSV/TSV | `--list results/val100_files.txt` |
| `scripts/portfolio_compare.py` | So từng đề giữa 2 CSV | `--bo` để tính riêng các đề "sạch" |
| `scripts/kaggle/` | Đóng gói và đẩy benchmark 1000 đề lên Kaggle | Thêm 1 dòng vào `queue.txt` rồi push là GitHub Actions tự đẩy |
| `scripts/QUY_TRINH_DO.md` | Quy trình đo và ngưỡng quyết định | Xem mục 9 |
| `tests/` | 68 test (unittest/pytest) + 14 đề thử thách trong `tests/stress/` | |

### Các nhánh: mỗi nhánh xây tiếp lên nhánh trước

```
main (09/12, chưa có solver)
 └─ cloud-wip     f909181  v2: rút gọn thô, sửa lỗi khởi động            → results/cloud_report.md
     ├─ cloud-ceiling d773543  đo trần theo thời gian                    → results/ceiling_report.md
     └─ cloud-lgbm    d9fa09c  AI vai trò 1 (LightGBM)                    → results/lgbm_report.md
         └─ cloud-portfolio c28f031  portfolio + cận trên + GitHub Actions → results/portfolio_report.md
             └─ cloud-angles    b71e082  góc MBR, quy trình đo mới        → results/angles_report.md
                 └─ cloud-val       969090c  cờ --no-gls, val100, đo thời gian → results/val_report.md
cloud-retry        63d305f  A1: thử lại không lặp (--retry moi), nền của mbr-moi   → results/retry_report.md
 ├─ cloud-retry-ai 7db8800  A2: AI chọn cách thử lại, nước M6 đổi tập góc        → results/retry_ai_report.md
 └─ phuong-an-moi  b239f65  MBR chỉ khi lệch ≤ 8° (mặc định --goc-mbr duoi8), GLS cho bản sửa
                            (--gls-gan), cặp khác loại (--cap-khac-loai)
     └─ m6-8do (chưa push)  gộp M6 của cloud-retry-ai vào nhánh 8°; nước đổi cặp khác loại đổi tên thành M7
```

Mặc định của nhánh `cloud-angles`/`cloud-val` hiện là **portfolio góc MBR có GLS**. Cấu hình này **chưa** được chứng minh hơn nogls trên 1000 đề.

---

## 4. Các phương án đang dùng: ưu điểm, nhược điểm

### 4.1 Hình học: rút gọn phình ra, chia lồi, nới khe, tổng Minkowski
- **Ưu:**
  - Chính xác và an toàn, vì hình dùng để tìm kiếm luôn chứa mảnh gốc.
  - Lõi Numba nhanh (gần bằng Rust, đã đo ở spike S2).
  - 0 lỗi trên mọi lần chạy 1000 đề.
- **Nhược:**
  - "Phình ra" và đa giác ngoại tiếp hình tròn làm mất một chút diện tích dùng được.
  - `_mink_line` duyệt O(số đỉnh) mỗi lần gọi và chiếm ~97 % thời gian quét. Đây là chỗ tốn thời gian nhất của chương trình.
  - Đề có mảnh 256 đỉnh: một lần đặt mảnh mất tới 274 ms.

### 4.2 Verifier độc lập, biên an toàn 1,0005 mm
- **Ưu:** không dùng chung code với solver, nên bắt được lỗi của solver. Biên an toàn lớn hơn nhiều so với sai số checker.
- **Nhược:**
  - **Chưa đối chiếu với web checker của BTC** (việc 6 trong PROGRESS).
  - Biên 1,0005 làm đề s07 chỉ được 9 bộ thay vì 10. Đây là quyết định của team, chưa chốt.

### 4.3 BLF + lượt xen kẽ + tìm mục tiêu + ghép cặp 180°
- **Ưu:**
  - Nhanh, luôn có lời giải hợp lệ.
  - Ghép cặp 180° có giá trị lớn: bỏ đi thì mất 0,23 bộ/đề.
  - Tìm mục tiêu giúp nhắm thẳng vào số bộ cao.
- **Nhược:**
  - **Tất định và thiếu đa dạng.** Khi một lượt hỏng, thứ tự mới chỉ là thứ tự gốc đổi đúng **một** cặp kề nhau, chọn ngẫu nhiên và không cộng dồn.
    Vì vậy chỉ có (số loại − 1) thứ tự khác nhau, và các lượt sau lặp lại y hệt lượt trước.
    Đo thật: **41–80 % tổng thời gian** là lượt lặp. Ví dụ set_000376 có 49 lượt hỏng nhưng chỉ ~7 kết quả khác nhau.
  - Trên cloud, BLF hội tụ sau ~20 s. Thời gian sau đó hầu như không thêm được bộ nào.
  - Chỉ có 4 góc 0/90/180/270, trong khi rập trong dữ liệu thường nằm xiên.
  - Bước quét 8 mm khá thô. Bước 4 mm cho kết quả kém hơn (−0,46 bộ/đề) vì chậm, và có 96 đề quá 100 s.

### 4.4 GLS co dải
- **Ưu:** về lý thuyết là hướng mạnh nhất trong các nghiên cứu (sparrow). Nó có thể nhét thêm bộ mà BLF không tìm ra.
- **Nhược:**
  - Chậm. Thường chỉ thêm được ≤ 1 bộ, và lượt co dải dừng vì hết giờ khi dải còn dài hơn vải ~2 %.
  - **Trên Kaggle, tắt GLS lại tốt hơn: +0,14 bộ/đề.** Bản tắt GLS còn ít đề quá 100 s hơn (0 so với 5).
  - Trên cloud (máy nhanh), bật hay tắt GLS cho kết quả ngang nhau. Vậy tắt GLS là lựa chọn an toàn ở cả hai loại máy.

### 4.5 Portfolio: nhiều cấu hình BLF trong cùng 105 s
- **Ưu:** trên cloud tăng +10 bộ/40 đề, và phần code tổng quát dùng lại được (góc MBR cắm vào dễ dàng).
- **Nhược:**
  - **Trên Kaggle 1000 đề, portfolio không thắng:** tắt GLS được 17,96, bật GLS được 17,88, còn nogls là 17,97.
  - Các cấu hình được chọn dựa trên chính 40 đề dùng để đo, nên mức lợi trên đó bị thổi phồng.
  - Phức tạp hơn. Bản tắt GLS có 10 đề quá 100 s (chậm nhất 101,6 s).
  - Có bẫy: `--gls-share 0` **không tắt** GLS ở cấu hình đầu (xem mục 7).

### 4.6 Góc xoay MBR (ứng viên bản nộp, đang kiểm chứng trên Kaggle)
- **Ưu:**
  - Một cấu hình góc MBR chạy một mình đã hơn bản không portfolio **14 bộ/40 đề** trên cloud. Cấu hình này không được chọn dựa trên 40 đề đó.
  - **Trên val100 (100 đề chưa từng dùng để chọn cấu hình), bản góc MBR tắt GLS hơn nogls +23 bộ**: hơn 28 đề, kém 6,
    khoảng tin cậy 95 % của Δ là +0,12 đến +0,34 bộ/đề. Tăng đều ở 4/5 nhóm cận trên. Stress 14 bộ 0 lỗi, max 95,8 s.
  - Không tốn thêm chi phí, vẫn chỉ 4 góc mỗi loại mảnh.
  - Có lý do rõ ràng: rập trong dữ liệu nằm xiên.
- **Nhược:**
  - ~~Chưa có số 1000 đề~~: đã có (23:49), +0,19 bộ/đề so với nogls, đạt.
  - ~~Lo máy bận lúc đo R1 làm R2 lợi nhẹ~~: đã loại trừ. A1 chạy lại nogls (B0) ở phiên khác, ra **giống hệt R1 trên cả 100 đề**: solver tất định, tải máy không đổi kết quả.
  - Kernel Kaggle có `--ml-oof` còn mốc nogls 17,967 thì không, nên Δ gộp cả góc MBR và ML (để chọn bản nộp thì không cần tách).
  - Nhóm cận trên > 40 (4 đề) giảm nhẹ, chưa đủ đề để kết luận.
- **Nhìn sơ đồ xếp thật** (hình ở mục 5):
  - Đề hơn nhiều nhất (set_000502, 20 → 22 bộ): mảnh dựng thẳng, xếp thành cột đều, gần như không còn khe xiên.
  - Đề kém (set_000285, 10 → 9 bộ): còn một khoảng trống lớn ở cuối tấm, đủ diện tích cho thêm 1 bộ nhưng BLF không nhét vừa.
    Đây đúng là chỗ cách thử lại tốt hơn (A1/A2) có thể lấy lại.
  - Thêm góc (8 góc, bước 45°) làm mỗi lượt đắt gấp ~2 lần, nên kết quả kém đi (22,45 so với 22,82 trên 40 đề).

### 4.7 AI vai trò 1: LightGBM dự đoán số bộ
- **Ưu:**
  - Đoán sát hơn cách cũ: sai số trung bình 0,583 → 0,489 bộ, đoán lệch ≤ 1 bộ ở 89 % đề (cách cũ 62 %).
  - Giảm lượt tìm thất bại: 3,30 → 2,25 lượt mỗi đề.
  - Suy luận bằng Python thuần. Có bộ chặn "đề lạ", và mọi lỗi đều quay về heuristic gốc.
  - Đánh giá trung thực bằng out-of-fold.
- **Nhược:**
  - **Chưa làm tăng số bộ:** 17,84 so với 17,83 trên 1000 đề, nằm trong mức nhiễu.
    Nguyên nhân là thời gian tiết kiệm được lại bị đổ vào các lượt BLF lặp (4.3).
  - Đây là rủi ro cho tiêu chí "Kỹ thuật & AI" (25 điểm).
- **AI vai trò 2 (chọn cấu hình theo từng đề): đã dừng.** Nếu luôn chọn đúng cấu hình tốt nhất cho từng đề thì chỉ hơn được +0,07.
  Mức này bằng đúng chênh lệch ngẫu nhiên giữa hai lần chạy cùng một thuật toán.

### 4.8 Cận trên có chứng minh, dừng sớm
- **Ưu:** chứng minh chặt chẽ, đúng cả với mảnh lõm. 0 vi phạm trên hàng nghìn lần kiểm. Cho biết solver còn cách tối ưu bao xa.
- **Nhược:**
  - Trên dữ liệu train, không cận nào chặt hơn cận diện tích, nên dừng sớm tiết kiệm 0 s.
  - Cận diện tích cách thực tế khá xa: bản tốt nhất mới đạt 81 % cận.

### 4.9 Hạ tầng đo
- **Ưu:**
  - Đo được trên đủ 1000 đề (Kaggle) mà không cần máy cá nhân.
  - GitHub Actions tự đẩy kernel. Có quy trình đo với ngưỡng rõ ràng.
  - Có agent cloud chạy thử nghiệm song song.
- **Nhược:**
  - Mỗi lượt Kaggle 1000 đề mất ~7 giờ, tối đa 5 kernel cùng lúc.
  - Máy Kaggle chậm hơn cloud: cùng một code được ít hơn 0,23–0,36 bộ/đề.
  - Chưa biết máy chấm giống loại máy nào.

---

## 5. Kết quả hiện tại (Kaggle, 1000 đề × 105 s, mọi bản 0 lỗi verifier)

| Bản | Bộ/đề | n / cận trên | So với cloud-wip | Đề chậm nhất | Số đề > 100 s | Kết luận |
|---|---|---|---|---|---|---|
| v1 (BLF + cặp 180° + GLS) | 17,53 | 79,2 % | −0,30 | 106,7 s | — | bản đầu |
| cloud-wip (v2) | 17,83 | 80,5 % | mốc | 106,7 s | 5 | |
| cloud-wip + LightGBM | 17,84 | 80,5 % | +0,01 | 102,9 s | 2 | trong nhiễu |
| **angles-g0** (danh mục góc MBR, không GLS) | **18,16** | **82,0 %** | **+0,33** | 102,2 s | 10 | từng là bản tốt nhất (11/12, 20:10); +0,19 so với nogls |
| **mbr-m6** (mbr-moi + nước thử lại M6) | **18,27** | **82,5 %** | **+0,45** (414 hơn / 24 kém) | 97,8 s | 0 | **bản tốt nhất (12/12, 13:25)**: +0,086 ±0,018 so với mbr-moi (83 / 0), +0,117 ±0,023 so với mbr-nogls (127 / 15); chưa có giới hạn MBR 8° |
| **mbr-moi** (góc MBR, tắt GLS, `--retry moi`) | **18,19** | **82,1 %** | **+0,36** (356 hơn / 35 kém) | 100,7 s | 1 | từng là bản tốt nhất (12/12, 06:57): +0,031 ±0,020 so với mbr-nogls (62 / 33), 860 đề sạch +0,033; +0,22 so với nogls |
| **mbr-nogls** (một cấu hình góc MBR, tắt GLS) | **18,16** | **82,0 %** | **+0,33** | 99,3 s | 0 | **bản nộp (11/12, 23:49)**; +0,19 so với nogls; bằng angles-g0 nhưng nhanh hơn |
| angles-run (danh mục góc MBR + GLS) | 17,89 | 80,8 % | +0,07 | 101,0 s | 4 | GLS lại kéo xuống |
| mbr-g0 (một cấu hình góc MBR, BLF 60 % + GLS 40 %) | 18,02 | 81,4 % | **+0,19** (239 hơn / 64 kém) | 100,7 s | 1 | góc MBR có ích cả khi có GLS; vẫn kém angles-g0 −0,14 |
| retry-moi (nogls + thử lại không lặp `--retry moi`) | 18,02 | 81,4 % | **+0,19** (201 hơn / 16 kém) | 101,0 s | 1 | đạt 4 ngưỡng so với nogls (+0,055 ±0,022; 860 đề sạch +0,050); kém bản nộp −0,135 (88 hơn / 214 kém) |
| nogls (tắt GLS) | 17,97 | 81,1 % | +0,14 | 98,9 s | 0 | mốc so của quy trình đo |
| portfolio, tắt GLS | 17,96 | 81,1 % | +0,13 | 101,6 s | 10 | ngang nogls, chậm hơn |
| portfolio + GLS | 17,88 | 80,7 % | +0,05 | 101,0 s | 1 | kém nogls |
| pha lặp khối (tile) | 17,81 | 80,4 % | −0,02 | 100,5 s | 1 | loại |
| không ghép cặp 180° | 17,60 | 79,5 % | −0,23 | 99,3 s | 0 | loại |
| bước quét 4 mm | 17,37 | 78,4 % | −0,46 | 105,4 s | 96 | loại |

![Các bản so với mốc nogls trên Kaggle 1000 đề](kaggle_kq/kaggle_1000_angles.png)
![Sơ đồ xếp thật: angles-g0 so với nogls](kaggle_kq/kaggle_1000_angles_xep.png)
![Kaggle 1000 đề: mbr-g0 so với nogls, angles-g0, cloud-wip](kaggle_kq/kaggle_1000_mbr_g0.png)
![Sơ đồ xếp thật: cloud-wip so với mbr-g0 (đề 610 hơn 2 bộ, đề 971 kém 2 bộ)](kaggle_kq/kaggle_1000_mbr_g0_xep.png)
![Kaggle 1000 đề: mbr-nogls (bản nộp) so với nogls](kaggle_kq/kaggle_1000_mbr_nogls.png)
![Sơ đồ xếp thật (chạy lại trên Mac): nogls so với mbr-nogls, đề 884 và 446](kaggle_kq/kaggle_1000_mbr_nogls_xep.png)
![Kaggle 1000 đề: retry-moi so với nogls, kèm bản nộp mbr-nogls](kaggle_kq/kaggle_1000_retry_moi.png)
![Sơ đồ xếp thật (chạy lại trên Mac): nogls so với retry-moi; đề 644 hơn 3 bộ (khớp Kaggle), đề 004 bằng nhau trên Mac (Kaggle kém 1)](kaggle_kq/kaggle_1000_retry_moi_xep.png)
![Kaggle 1000 đề: mbr-moi và retry-moi so với bản nộp mbr-nogls](kaggle_kq/kaggle_1000_mbr_moi.png)
![Sơ đồ xếp thật (chạy lại trên Mac): mbr-nogls so với mbr-moi; đề 370 hơn 1 bộ (Kaggle hơn 2), đề 088 kém 1 bộ (khớp Kaggle)](kaggle_kq/kaggle_1000_mbr_moi_xep.png)
![Kaggle 1000 đề: mbr-moi và mbr-m6 so với bản nộp mbr-nogls](kaggle_kq/kaggle_1000_mbr_m6.png)
![Sơ đồ xếp thật (chạy lại trên Mac): mbr-moi so với mbr-m6; đề 644 hơn 2 bộ (khớp Kaggle), đề 765 bằng nhau trên Mac (Kaggle hơn 2)](kaggle_kq/kaggle_1000_mbr_m6_xep.png)

**Kiểm định val100 trên cloud (lọc trước khi lên Kaggle, cùng `--ml-oof`):**

| Bản | Bộ/đề | n / cận trên | Δ so với nogls | Hơn / kém | Max | Lỗi |
|---|---|---|---|---|---|---|
| nogls (R1, mốc) | 18,24 | 81,2 % | — | — | 95,8 s | 0 |
| nogls chạy lại ở phiên khác (B0, agent A1) | 18,24 | 81,2 % | 0 | 0 / 0 | 96,0 s | 0 |
| **góc MBR, tắt GLS (R2)** | **18,47** | **82,2 %** | **+23 bộ/100 đề** | 28 / 6 | 96,3 s | 0 |
| cloud-wip, BLF 60 % + GLS (R3) | 18,18 | 80,8 % | −6 | 6 / 12 | 95,6 s | 0 |
| góc MBR, BLF 60 % + GLS (R4, như `iu-mbr-g0`) | 18,46 | — | +22 | 26 / 6 | 95,8 s | 0 |
| **thử lại không lặp `--retry moi` (B1, agent A1)** | **18,35** | — | **+11** | 13 / 3 | 96,0 s | 0 |

Lưu ý: trên đúng 100 đề này, Kaggle cho mbr-g0 chỉ +10 bộ so với nogls, trong khi cloud R4 cho +22. Các bản có GLS nhạy với tốc độ máy hơn, nên val100 trên cloud đã đánh giá chúng quá cao.

![val100: các bản so với nogls](kaggle_kq/val100_tong_19h.png)
![Sơ đồ xếp thật: thử lại không lặp so với nogls](kaggle_kq/val100_B1_retry_xep.png)
![val100: tỉ lệ n/cận trên theo nhóm](kaggle_kq/val100_ti_le_can_tren.png)
![Sơ đồ xếp thật: nogls và góc MBR trên đề hơn / kém nhiều nhất](kaggle_kq/val100_R2_mbr_nogls_xep.png)

Cận trên diện tích trung bình là 22,15 bộ/đề.
Phần hụt rải đều ở mọi loại đề: tỉ lệ n/cận chỉ dao động 0,79–0,82 từ đề ít bộ tới đề nhiều bộ. Không có loại đề nào hỏng riêng để vá.

---

## 6. Đang thực hiện (11–12/12)

| Việc | Ở đâu | Trạng thái | Có kết quả |
|---|---|---|---|
| **`iu-mbr-nogls`: góc MBR + tắt GLS** | Kaggle | **xong: 18,16 (+0,19 so với nogls), đạt 4 ngưỡng → bản nộp** | — |
| `iu-angles-g0`: danh mục góc MBR, không GLS | Kaggle | **xong: 18,16 (+0,19 so với nogls), bản tốt nhất** | — |
| `iu-angles-run`: danh mục góc MBR + GLS | Kaggle | xong: 17,89 (−0,07) | — |
| `iu-mbr-g0`: một cấu hình góc MBR (thực chất BLF 60 % + GLS 40 %, **so với cloud-wip**) | Kaggle | **xong: 18,02 (+0,19 so với cloud-wip, +0,05 so với nogls, −0,14 so với angles-g0)** | — |
| Cờ `--no-gls` (đã kiểm chứng: bố cục giống hệt nogls cũ) | agent `cloud-val` | xong | — |
| Kiểm định val100: R2 MBR tắt GLS +23, R3 cloud-wip −6, R4 MBR có GLS +22 | agent `cloud-val` | **xong** (`results/val_report.md`) | — |
| Đo thời gian BLF tiêu vào đâu | agent `cloud-val` | xong | `results/val_report.md` |
| A1: thử lại không lặp (`--retry moi`), đo lại AI vai trò 1, sinh dữ liệu lượt thử | agent `cloud-retry` (Sonnet) | **xong:** B1 +11 bộ; B2 (tắt ML) = B1 → LightGBM vai trò 1 không thêm gì; 11 806 lượt cho A2 | `results/retry_report.md` |
| `iu-retry-moi`: thử lại không lặp, nền nogls | Kaggle | **xong 02:05 12/12: 18,02, +0,055 ±0,022 so với nogls, đạt 4 ngưỡng; −0,135 so với bản nộp.** Trên val100: Kaggle +5 bộ, cloud A1 +11 | — |
| **`iu-mbr-moi`: bản nộp + thử lại không lặp** (đẩy 00:05 12/12, nhánh `cloud-retry`) | Kaggle | **xong 06:57: 18,19, +0,031 ±0,020 so với bản nộp (62 / 33), đạt 4 ngưỡng (vừa sát) → đã đặt `--retry moi` làm mặc định trong bản chuẩn bị cục bộ `wt-nop`** | — |
| **A2: AI chọn cách thử lại + M6 đổi góc theo loại** (nhãn `placed_frac`, nền góc MBR tắt GLS) | agent `cloud-retry-ai` (Opus), tạo 00:07 12/12 | **xong 06:43.** Val100 so với nền C0: `moi`+M6 +8, `tanso` +11, **`ai` +2 (kém `moi` −6)** → ML không thắng thứ tự cố định; M6 có ích như nước dự phòng | `results/retry_ai_report.md` |
| `iu-mbr-m6`: bản nộp + `--retry moi` có M6 (A2 đẩy 06:43, nhánh `cloud-retry-ai`) | Kaggle | **xong 13:25: 18,27, +0,086 ±0,018 so với mbr-moi (83 hơn / 0 kém), đạt 4 ngưỡng rõ → bản tốt nhất.** Val100 trên Kaggle +8, khớp cloud A2 (+8) | — |
| Bản nộp chuẩn bị cục bộ: góc MBR tắt GLS + `--retry moi` + hạn giờ trong `_bl_scan` | máy cá nhân (worktree `wt-nop`), commit f24e91b (**chưa push**) | xong: test qua, md5 3 đề giống hệt, stress 0 lỗi, thử merge vào `main` 0 xung đột | chờ duyệt gộp `main` |
| **Đo lại dưới giới hạn MBR ≤ 8°** (chưa có M6): `iu-mbrmoi8` (mốc 8°), `iu-mbrmoi8-sua25` (GLS cho bản sửa tốt nhất), `iu-mbrmoi8-gan25` (GLS cho best + 1 bộ), `iu-mbrmoi-tatca` (không giới hạn, để so) | Kaggle, nhánh `phuong-an-moi`, đẩy 16:53 12/12 | đang chạy. Val100 trên Mac (47 đề): sua25 +8 bộ so với mốc 8° (8 hơn / 0 kém), gan25 +1 | ~00:30 13/12 |
| **Gộp M6 vào nhánh 8°** (nhánh `m6-8do`) | máy cá nhân | gộp xong, 94 test qua; đang kiểm tra kết quả giống hệt 2 nhánh gốc, rồi val100: 8° không M6 / có M6 / có M6 + GLS bản sửa, và stress | ~21:00 12/12 |
| Hồ sơ vòng loại (bản nháp) | `ho-so-vong-loai-nhap.md` | còn trống thông tin nhóm, số góc MBR | 20/12 |

---

## 7. Các vấn đề đang gặp (xếp theo mức nghiêm trọng)

1. **Lãng phí thời gian tìm kiếm.**
   - 41–80 % thời gian là lượt BLF lặp y hệt nhau. Lượt tìm thất bại chiếm 55–93 % tổng thời gian.
   - Vì thế cho thêm giờ (105 s lên 600 s chỉ +0,15 bộ), thêm AI hay thêm cấu hình đều tăng rất ít.
   - **Đã sửa phần lặp** (`--retry moi`, A1): lượt lặp 59 % → 0 % thời gian, +11 bộ/100 đề trên val100.
   - **Còn lại:** lượt hỏng vẫn chiếm ~89 % thời gian, vì gần như lượt nào cũng hỏng. Chọn nước thử lại tốt hơn (A2, ML) là chỗ còn lợi.
2. **`main` chưa có solver.** Bản tốt nhất (mbr-moi) chạy được từ nhánh `cloud-retry` nhưng phải truyền đủ cờ.
   Bản chuẩn bị nộp đặt sẵn đúng mặc định đã xong trên máy cá nhân, đang chờ team duyệt gộp vào `main`.
3. **Chưa biết máy chấm.**
   - Câu hỏi cho BTC: CPU, số nhân, chấm từng đề hay song song, có được chạy nhiều tiến trình không, 2 phút tính từ lúc nào.
   - Còn một câu quan trọng: **máy chấm dùng Python bản nào?** Numba chưa chạy trên Python 3.15.
   - Hệ quả: quyết định bật hay tắt GLS, có đáng tăng tốc không, có chạy song song không, đều phụ thuộc câu trả lời.
4. **Rủi ro vượt giờ.**
   - Hàm quét `_bl_scan` không kiểm tra hạn giờ. Đề s08 (256 đỉnh) chạy hết 101,1 s dù hạn nội bộ là 95 s.
     Đã thêm kiểm tra hạn giờ trong bản chuẩn bị nộp (chưa gộp `main`).
   - Portfolio tắt GLS có 10/1000 đề quá 100 s.
   - Vẫn dưới 120 s, nhưng nếu máy chấm chậm hơn thì biên an toàn còn mỏng.
5. **Đo đạc dễ sai.**
   - 40 đề `eval_files.txt` đã bị dùng để chọn cấu hình, nên mức lợi đo trên đó bị thổi phồng.
   - Máy cloud và Kaggle cho số khác nhau 0,2–0,4 bộ/đề.
   - Nhiễu giữa hai lần chạy khoảng ±4 bộ trên 100 đề.
   - Đã có quy trình mới (mục 9), nhưng mỗi lượt kiểm chứng trên Kaggle tốn ~7 giờ.
6. **Bẫy tham số.** Khi chạy portfolio, `--gls-share 0` **không** tắt GLS ở cấu hình đầu: cấu hình này vẫn chỉ được 60 % giờ, phần còn lại cho GLS.
   Muốn tắt GLS thật phải dùng `--no-gls` (mới có trên nhánh `cloud-val`).
7. **AI chưa tạo ra điểm.** Vai trò 1 đoán đúng hơn nhưng số bộ không tăng; vai trò 2 đã dừng.
   Cần một câu chuyện AI trung thực và có số liệu cho hồ sơ và vòng chung kết.
8. **Chưa đối chiếu với web checker của BTC.** Cũng chưa rõ luật phạt: một lỗi khe làm mất bộ đó hay làm cả bài thành n = 0.
9. **Quyết định team còn để trống** (bảng "Quyết định của team" trong PROGRESS):
   - biên an toàn khe (s07: 9 hay 10 bộ);
   - phần AI dùng cho việc gì;
   - phương án dừng sớm (3 phương án trong `portfolio_report.md`, mục A1.4);
   - cấu hình nộp và việc gộp các nhánh vào `main`;
   - nhân sự: đội đủ 3–5 người.

---

## 8. Việc tiếp theo (theo thứ tự ưu tiên)

### Hướng đã chốt (11/12, 17:50: team chọn phương án 1)
- **Bản nộp:** chuyển sang **góc MBR + tắt GLS** nếu Kaggle 1000 đề đạt ngưỡng (Δ ≥ +0,03 bộ/đề so với 17,967, 0 lỗi, max ≤ 105 s).
  Không đạt thì giữ nogls.
- **Cải tiến chính và phần ML bắt buộc:** chống lượt BLF lặp (A1), rồi AI chọn cách thử lại (A2) **trên nền góc MBR**.
  A2 thêm nước đi M6: đổi tập góc (gốc ↔ MBR) riêng cho loại mảnh hỏng, vì sơ đồ xếp thật cho thấy tập góc tốt nhất khác nhau theo loại.
  Mốc không ML để so: `--retry moi` (thứ tự cố định) và `--retry tanso` (thứ tự học từ tỉ lệ thành công, không ngữ cảnh).
- **Dừng:** các biến thể có GLS (`iu-angles-run`, `iu-angles-g0`, `iu-mbr-g0` vẫn chạy cho xong để ghi hồ sơ, không làm tiếp).

### Tối nay 11/12
1. **~18:00–19:00:** đọc R3, R4 trong `results/val_report.md`. **~20:10:** chấm `iu-angles-*`. **~21:50:** chấm `iu-mbr-g0`, so với cloud-wip.
   Chấm theo ngưỡng của `QUY_TRINH_DO.md`, kèm hình số liệu và hình sơ đồ xếp thật.
2. **~23:45:** đọc `results/retry_report.md` của A1 (nhánh `cloud-retry`).
3. ~~**~00:10:** chấm `iu-mbr-nogls`~~: xong 23:55, đạt → bản nộp là góc MBR + tắt GLS.
4. **Nhóm gửi câu hỏi về máy chấm cho BTC.** Bản nháp có trong lịch sử trao đổi; thêm câu hỏi về phiên bản Python.

### 12–14/12: sửa nút thắt và chốt bản nộp
5. **Chốt bản nộp và gộp vào `main` (sáng 12/12).**
   - Bản nộp là góc MBR + tắt GLS (`--portfolio on --portfolio-set =xk_mbr --no-gls`; `iu-mbr-nogls` đã đạt).
   - Đặt mặc định đúng trong `solve.py`, để chạy không cần tham số vẫn ra bản nộp.
   - Thêm kiểm tra hạn giờ bên trong `_bl_scan` để chặn trường hợp vượt giờ như s08.
6. **Bỏ lượt BLF lặp** (A1, `--retry moi`; đề xuất 1 trong `val_report.md`).
   - A1 đo trên nền nogls. Nếu đạt, đo thêm **góc MBR + tắt GLS + `--retry moi`** trên val100 rồi Kaggle.
   - Không đụng hình học. Trả lại 40–80 % thời gian cho các lượt thử mới.
   - Sau khi sửa, LightGBM (vai trò 1) và thời gian dư mới có chỗ phát huy.
7. **A2 (AI chọn cách thử lại, phương án 1):** đã tạo agent lúc 00:07 12/12 (nhánh `cloud-retry-ai`, nền góc MBR tắt GLS, nhãn `placed_frac`). Báo cáo ~08:00. Kết quả Kaggle dự kiến 13/12.
8. **Cắt sớm khi quét góc** (đề xuất 2). Bố cục giống hệt bản cũ, `_bl_scan` nhanh hơn 1,3–2 lần. Kiểm bằng so mã băm bố cục.
9. **Thử web checker của BTC** với vài lời giải. Ghi lại luật phạt thực tế.

### 15–18/12: cải tiến cách xếp
10. **Giảm chi phí `_mink_line`** (đề xuất 3): dựng sẵn tổng Minkowski theo cặp và tìm nhị phân, nhanh hơn 2–4 lần.
   Rủi ro hình học ở mức trung bình, phải giữ biên nới khe và verifier.
11. Nếu góc MBR thắng: **chọn góc theo từng loại mảnh** (gốc hay MBR) và **góc MBR của cả cặp ghép 180°**.
12. **Ghép cụm mảnh khác loại** (2 loại có hình bù nhau, cụm 3 mảnh). Bỏ ghép cặp thì mất 0,23 bộ, nên đây là đòn bẩy lớn, nhưng tốn công.
13. **Mốc dừng AI (phương án A, team chốt 11/12):** nếu đến 16/12 bản có AI (A2) chưa thắng bản chống lặp không AI (A1)
    thì dừng, nộp với vai trò 1. Prompt A1/A2: `prompt_agent_A_retry.md` (máy cá nhân).
14. Nếu BTC cho chạy nhiều tiến trình: chạy song song 2–4 lượt BLF khác nhau, giữ bản tốt nhất. Riêng độ ngẫu nhiên đã cho khoảng +0,07.

### 18–20/12: đóng băng và nộp
15. 18/12: đóng băng code, chạy benchmark cuối trên Kaggle.
16. 19–20/12: hoàn thiện hồ sơ (điền `[ĐIỀN]`, số cuối, 2 hình SVG). **Nộp trước 20:00 ngày 20/12.**

**Nên dừng hẳn:** tinh chỉnh GLS, chỉnh danh sách portfolio, AI vai trò 2, pha lặp khối, bước quét 4 mm.
Cả năm hướng đều đã đo trên 1000 đề và không có lợi. Các biến thể góc MBR có GLS cũng không làm tiếp.

---

## 9. Quy trình đo (tóm tắt `scripts/QUY_TRINH_DO.md`)

| Bộ đề | Dùng để | Ngưỡng |
|---|---|---|
| `results/eval_files.txt` (40 đề) + 14 đề stress | dò lỗi, tinh chỉnh | không dùng để báo cáo mức lợi |
| `results/val100_files.txt` (100 đề mới, cùng phân bố với 1000 đề) | lọc nhanh trên cloud (~55 phút/lần, `--jobs 3`) | Δ ≥ +4 bộ, 0 lỗi, max < 100 s thì đẩy lên Kaggle |
| Kaggle 1000 đề (~7 giờ) | quyết định đổi mặc định | Δ ≥ +0,03 bộ/đề so với mốc nogls, vẫn dương trên 860 đề "sạch", 0 lỗi, max ≤ 105 s |

Luôn chạy lại mốc trên cùng máy, trong cùng phiên. Không so với CSV của máy khác.
**Báo cáo hiệu quả bắt buộc có hình** (luật từ 11/12):
- Hình số liệu bằng `scripts/plot_compare.py`: Δ so với mốc kèm khoảng tin cậy, số đề hơn/kém, thời gian chạy.
- **Hình sơ đồ xếp thật** bằng `scripts/plot_layouts.py`: mốc và bản thử cạnh nhau trên cùng đề (tự chọn đề hơn nhiều nhất, kém nhiều nhất, bằng mốc).
  Cần file kết quả `results/outputs/` của `benchmark.py`; Kaggle không trả file này nên chạy lại vài đề ở máy hoặc cloud.
- Đánh giá AI thêm hình dự đoán so với thực tế. Ví dụ ở mục 5.
Mốc Kaggle hiện tại: `results/kaggle_nogls_1000.csv` (17,967 bộ/đề).

---

## 10. Thuật ngữ

| Từ | Nghĩa |
|---|---|
| **BLF** (Bottom-Left Fill) | Đặt lần lượt từng mảnh vào chỗ thấp nhất, rồi trái nhất còn trống |
| **Lượt xen kẽ** | Lượt BLF đầu tiên: xếp từng bộ một cho tới khi hết chỗ; cho ra n_xk bộ |
| **Tìm mục tiêu** | Sau lượt xen kẽ: thử xếp đúng n bộ (n từ AI hoặc tìm nhị phân); lượt hỏng thì đổi thứ tự rồi thử lại |
| **Ghép cặp 180°** | Ghép sẵn 2 mảnh cùng loại, một mảnh xoay 180°, nếu khít hơn để riêng |
| **GLS** (Guided Local Search) | Cho phép mảnh chồng nhau tạm thời rồi ép chồng lấn về 0; "co dải" là xếp trên dải dài hơn rồi co về L |
| **nogls** | Chạy với `--no-gls`: BLF một cấu hình dùng hết giờ, không có GLS. Đây là mốc so của quy trình đo |
| **Tổng Minkowski / NFP** | Vùng mà điểm tham chiếu của mảnh P không được vào nếu không muốn đụng Q |
| **Portfolio** | Chạy nối tiếp nhiều cấu hình BLF (bước quét, thứ tự, cặp ghép, góc) trong cùng thời gian, giữ bản tốt nhất |
| **Góc MBR** | Góc xoay làm hình chữ nhật bao quanh mảnh nhỏ nhất; xoay mảnh theo góc này + k·90° |
| **n_ub, cận trên** | Số bộ tối đa có thể (cận diện tích có tính khe); n/cận trên đo mức hiệu quả |
| **eval40 / val100** | 40 đề để tinh chỉnh / 100 đề để kiểm định (mục 9) |
| **OOF** (out-of-fold) | Đánh giá AI bằng mô hình không được huấn luyện trên đề đang giải (`--ml-oof`) |
| **Kernel Kaggle** | Một lượt chạy benchmark trên máy Kaggle; tên dạng `iu-...` |

---

## 11. Tài liệu chi tiết

| Muốn biết | Đọc |
|---|---|
| Cài đặt, lệnh chạy | `README.md` (bản trên nhánh `cloud-angles`/`cloud-val`) |
| Quy tắc làm việc của nhóm và của Claude | `CLAUDE.md` |
| Bảng việc, quyết định của team, nhật ký | `PROGRESS.md` |
| v2: sửa lỗi khởi động, rút gọn thô | `results/cloud_report.md` |
| Đo trần theo thời gian | `results/ceiling_report.md` (nhánh `cloud-ceiling`) |
| AI vai trò 1 | `results/lgbm_report.md` |
| Portfolio, cận trên (có chứng minh), dừng sớm | `results/portfolio_report.md` |
| Góc MBR | `results/angles_report.md` |
| Cờ `--no-gls`, val100, đo thời gian BLF | `results/val_report.md` (nhánh `cloud-val`) |
| Đẩy benchmark lên Kaggle | `scripts/kaggle/README.md` |
| Nhật ký theo giờ ngày 10–12/12 | `ke-hoach-11-12.md` (máy cá nhân, chưa đẩy) |
| Hồ sơ vòng loại (nháp) | `ho-so-vong-loai-nhap.md` (máy cá nhân, chưa đẩy) |
| Kết quả Kaggle từng đề, script so sánh | `kaggle_kq/` (`so_sanh.py`) |
| Phân tích dữ liệu đề (EDA): đặc trưng, tương quan, hình | `EDA.md`, `eda/` |
