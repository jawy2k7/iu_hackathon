# Solver C++ (nhánh `mihu`)

> **Bản chính thức mới nhất (18/12/2026 — `≤ 8°` + `SPOON v2`):** Đạt **18.893 bộ / 1.000 file trên Kaggle** (`81,53%` util, `83,94%` cận diện tích, `85,39%` cận trừ khe, **`+112 bộ` so với `v4` tự do góc (`+0,46 ± 0,06 pp`, `7,7σ`), riêng 312 file dải cong `+70 bộ` với 70 thắng / 3 thua**, 100% `≤ 8,00°`, `0` lỗi, `max_time = 96,6s`). Xem báo cáo đầy đủ, phân vị, EDA và lộ trình cải tiến tại **[CONTEXT_SPOON_EDA.md](CONTEXT_SPOON_EDA.md)** và bảng từng file tại [`results/kaggle_spoon8_1000.csv`](../results/kaggle_spoon8_1000.csv).

Solver xếp mảnh rập lên tấm vải 6000 × 1500 mm, viết bằng C++17, không dùng thư viện ngoài lúc chạy. Thư mục này độc lập với phần Python ở `src/`. Đầu vào và đầu ra đúng định dạng của đề.

**Bản mới (tăng tốc GLS + LightGBM).** Xem mục [Tăng tốc GLS](#tăng-tốc-gls) và [Học máy](#học-máy-lightgbm). Benchmark trên Kaggle (10 file × 100 s, 4 luồng, mỗi bản chạy 1 lần):

| Bản | Tổng số bộ | Mật độ theo chiều dài đã dùng |
|---|---|---|
| Cũ (`ce30937`) | 184 | 0,810 |
| Mới, `--no-ml` (chỉ tăng tốc) | 184 | 0,810 |
| **Mới + ML (mặc định)** | **185** | **0,816** |

Cả 30 lời giải đều hợp lệ. Chênh lệch nhỏ và mỗi bản chỉ chạy 1 lần: bản ML hơn 1 bộ ở 3 file nhưng kém 1 bộ ở 2 file, nên chưa đủ để khẳng định chắc chắn.

**Khối tuần hoàn và ghép đôi (Kaggle, 10/12/2026).** So A/B ở mức khối: 40 file holdout × 2 seed × 20 s, tính theo chiều dài hiệu dụng khi lặp khối:

| Biến thể | Mật độ | So với thường | Số file thắng |
|---|---|---|---|
| Thường | 0,8007 | | |
| Tuần hoàn | 0,8082 | +0,75 ± 0,10 điểm % | 36/40 |
| Ghép đôi | 0,8120 | +1,13 ± 0,29 | 28/40 |
| **Cả hai** | **0,8224** | **+2,17 ± 0,23** | **38/40** |

Benchmark đầy đủ (10 file × 100 s × 2 seed, 4 luồng): thường 184/185 bộ, tuần hoàn 184/185, **ghép đôi 186/186**, cả hai 186/186. Ở lần này khối tuần hoàn chưa bao giờ được chọn khi ghép tấm, vì phần mảnh thò ra ở 2 đầu dãy (130–190 mm) lớn hơn phần lợi. Đã sửa bằng cách chọn vị trí cắt chu kỳ ít thò nhất (còn 15–25 mm) và ưu tiên phương án ngắn hơn khi số bộ bằng nhau. Benchmark 3 seed của bản đã sửa (11/12): ghép đôi 186/186/187, cả hai 186/186/186. Như vậy trên 10 file này, khối tuần hoàn chưa đổi thêm được bộ nào.

**Gộp nhóm (Kaggle, 11/12/2026).** So A/B ở mức khối (40 file holdout × 2 seed × 20 s), lấy gộp 2 mảnh làm mốc: gộp 3 mảnh +0,03 ± 0,12 điểm % (thắng 10/40), gộp 4 mảnh −0,08 ± 0,11 (thắng 8/40). Benchmark đầy đủ, gộp 2 và gộp 4 mảnh đều đạt 185/186 bộ. Gộp nhóm không có lợi, nên mặc định giữ `--group 2`.

Bảng bên dưới là của **bản cũ**, chạy trên máy 16 luồng.

**Kết quả bản cũ.** Benchmark trên 10 file train đại diện, mỗi file chạy 100 s với 8 luồng:
- Tổng cộng **183 bộ**, so với cận trên diện tích 225.
- Hiệu suất vải trung bình **78,4%**.
- **10/10 lời giải hợp lệ.**

> Toàn bộ code trong thư mục này do **Claude Code (Claude Opus 5.5)** sinh. Đội cần ghi vào `AI_USAGE.md` (xem mục cuối) trước khi dùng.

## Build và chạy

```bash
sh solver_cpp/build.sh                      # -> solver_cpp/bin/nest(.exe), cần g++ có C++17
sh solver_cpp/build.sh --ml                 # thêm bin/harness để sinh dữ liệu huấn luyện
STATIC= sh solver_cpp/build.sh              # Linux không có thư viện tĩnh: bỏ -static
solver_cpp/bin/nest input.json output.json  # mặc định chạy 100 s, tối đa 8 luồng
```

Cờ biên dịch: `-O3 -fno-math-errno -fno-trapping-math -ffp-contract=off`. Hai cờ đầu cho phép vector hóa hàm đo chồng lấn; cờ cuối giữ các phép hình học chính xác kể cả khi có ai thêm `-march=native`.

Tùy chọn:

| Cờ | Ý nghĩa | Mặc định |
|---|---|---|
| `--time S` | Ngân sách thời gian thực (wall-clock), tính cả lúc ghi file | 100 |
| `--threads N` | Số luồng | min(số luồng máy, 8) |
| `--tile-frac F` | Tỉ lệ thời gian dành cho pha ghép khối (0 = tắt) | 0.97 |
| `--tile-mm MM` | Chiều dài khối mục tiêu khi chọn số bộ mỗi khối | 800 |
| `--stage-a F` | Tỉ lệ pha ghép khối dành cho giai đoạn A (xếp mới từ đầu) | 0.5 |
| `--paired-share F` | Tỉ lệ luồng giai đoạn A xếp bằng mảnh ghép đôi (tự nâng lên 0.75 khi có spoon-stack) | 0.5 |
| `--max-tilt DEG` | Góc lệch tối đa so với trục `0/90/180/270°` (`<0` hoặc `≥45`: tự do) | 8 |
| `--free` | Cho phép xoay góc bất kỳ (mặc định chỉ dùng 0/90/180/270° khi mảnh vừa) | tắt |
| `--no-ml` | Tắt prior góc xoay và bộ chọn cấu hình đã học (dùng prior cũ 70% nằm ngang, cấu hình base) | bật ML |
| `--config C` | Ép cấu hình: `base`, `fine`, `coarse`, `local`, `patient` | mô hình chọn |
| `--no-periodic` | Chỉ dùng khối thẳng, không dùng khối tuần hoàn | bật tuần hoàn |
| `--no-pairs` | Không xếp mảnh ghép đôi ở pha ghép khối | bật ghép đôi |
| `--no-spoon` | Tắt chế độ xếp thìa (`spoon-stacking`) cho dải cong lõm sâu | bật spoon |
| `--group N` | Gộp tối đa N mảnh thành một nhóm cứng (kiểu MergeDJD); 2 = chỉ ghép đôi | 2 |
| `--seed S`, `--quiet`, `--stats`, `--trace` | Seed ngẫu nhiên, tắt log, thống kê, in tiến trình co dải | |

Công cụ Python trong `solver_cpp/tools/`:

```bash
python solver_cpp/tools/checker.py input.json output.json          # checker độc lập viết theo đề
python solver_cpp/tools/viz.py input.json output.json out.svg       # vẽ sơ đồ cắt
python solver_cpp/tools/bench.py ../ITHackathon/train/set_0000*.json --time 100 --jobs 2 -- --threads 8
python solver_cpp/tools/gen_stress.py out_dir                       # sinh thêm ca khó
python -m src.verifier input.json output.json --json                # verifier của đội cũng dùng được
```

Trên Windows, nếu `src.verifier` báo lỗi `UnicodeEncodeError` khi in tiếng Việt, hãy đặt `PYTHONIOENCODING=utf-8`.

## Cấu trúc code

```
solver_cpp/
  build.sh          # build bằng g++ -static
  src/json.hpp      # đọc JSON đầu vào, escape chuỗi đầu ra
  src/geom.*        # vector 2D, khoảng cách đoạn–đoạn, điểm trong đa giác
  src/shape.*       # đọc đề và tiền xử lý từng loại mảnh: rút gọn đỉnh, pole, góc xoay khả thi
  src/layout.*      # mảnh đã đặt, kiểm tra va chạm có khe 1 mm, đo chồng lấn, lưới không gian
  src/search.*      # xếp tham lam, tách chồng lấn (GLS), co dải, ép chặt, phá bế tắc
  src/tiling.*      # khối thẳng / khối tuần hoàn, knapsack chọn tổ hợp phủ tấm vải
  src/pairs.*       # tìm cặp mảnh lồng khít, gộp thành mảnh "keyhole", tách lại sau khi xếp
  src/output.*      # chia bộ, kiểm tra lại trên hình gốc, ghi JSON
  src/features.*    # đặc trưng hình học cho ML (dùng chung khi huấn luyện và khi chạy)
  src/learned.*     # áp prior góc xoay, chọn cấu hình; đọc cây trong ml_trees.inc
  src/ml_trees.inc  # cây LightGBM xuất ra mảng C++ (sinh bởi ml/train.py, không sửa tay)
  src/main.cpp      # tham số dòng lệnh, chia thời gian, đa luồng
  tools/            # checker.py, viz.py, bench.py, gen_stress.py
  ml/harness.cpp    # xếp k bộ trong thời gian cố định, in đặc trưng + kết quả (sinh dữ liệu)
  ml/gen_data.py    # chạy harness song song trên tập train -> ml/data/*.jsonl
  ml/train.py       # huấn luyện LightGBM, xuất src/ml_trees.inc, ml/models/, ml/report.json
  ml/ab_test.py     # so A/B các biến thể harness trên file holdout
  ml/check_export.py# kiểm tra cây C++ cho kết quả giống LightGBM
  ml/kaggle/        # chạy toàn bộ pipeline trên Kaggle CPU (push.py, run_kaggle.py)
```

## Thuật toán

Ý tưởng chính lấy từ sparrow (Gardeyn & Vanden Berghe, 2025), hiện là phương pháp mạnh nhất cho bài xếp đa giác bất quy tắc. Solver điều chỉnh nó cho bài "nhiều bộ nhất trên tấm cố định".

**Quy về strip packing.** Xếp được n bộ khi và chỉ khi chiều dài dải vải ngắn nhất chứa n bộ (rộng 1500 mm) không quá 6000 mm.

### Thời gian chạy (`--time 100`)

| Pha | Thời gian | Việc làm |
|---|---|---|
| Tiền xử lý | vài chục ms | Chuẩn bị hình cho từng loại mảnh |
| Ghép khối, giai đoạn A | ~44,4 s | Mỗi luồng xếp chặt một khối k bộ; một nửa số luồng xếp bằng mảnh ghép đôi |
| Ghép khối, giai đoạn B | ~44,4 s | Nửa số luồng tiếp tục các khối thẳng tốt nhất; nửa kia biến chúng thành khối tuần hoàn rồi co chu kỳ |
| Toàn cục | ~7,7 s | Thêm 1 bộ vào sơ đồ đã ghép rồi co về 6000 mm (từ 12/12 chỉ còn 8%: 48 lượt chạy thử không lần nào thêm được bộ) |
| Kiểm tra và xuất | < 1 s | Kiểm tra trên hình gốc, ghi JSON |

Có khoảng 3,5 s dự phòng. Mỗi file kết thúc sau khoảng 97 s.

### Các thành phần

1. **Rút gọn đỉnh chỉ phình ra ngoài.** Mỗi bước hoặc bỏ một đỉnh lõm, hoặc thay một cạnh lồi bằng giao điểm của hai cạnh kề. Diện tích tăng tối đa 0,3%. Hình rút gọn luôn bao trọn hình gốc, ví dụ 74 đỉnh còn 21. Nếu rút gọn làm mất góc xoay mà hình gốc vẫn vừa, giữ nguyên hình gốc.
2. **Pole.** Tối đa 8 đường tròn nội tiếp mỗi mảnh, chỉ dùng để đo mức chồng lấn.
3. **Kiểm tra va chạm chính xác.** Khoảng cách đoạn–đoạn nhỏ hơn khe thì là va chạm; có kiểm tra thêm mảnh nằm trong mảnh. Hình tròn được tính chính xác. Lọc nhanh bằng lưới không gian và hộp bao của từng cạnh.
4. **Xếp tham lam trái–dưới.** Lấy mẫu ngẫu nhiên tư thế, giữ tư thế hợp lệ có mép phải nhỏ nhất, rồi trượt sang trái và xuống dưới. Chỉ dùng để tạo điểm xuất phát.
5. **Tách chồng lấn bằng Guided Local Search.**
   - Cho phép mảnh chồng lấn tạm thời.
   - Mỗi mảnh đang chồng lấn được dời đến tư thế ít chồng lấn nhất: 50 mẫu toàn tấm, 25 mẫu quanh vị trí hiện tại, sau đó tinh chỉnh từng tọa độ x, y, góc.
   - Cặp mảnh chồng lấn lâu thì trọng số phạt tăng, để thoát cực trị địa phương.
   - Dừng sau 3 lượt (strike), mỗi lượt kết thúc khi 100 vòng liền không giảm được chồng lấn (trước 14/12 là 40 vòng).
6. **Co dải.**
   - Cắt bớt 1% chiều dài dải (giảm dần xuống 0,1%): 70% số lần cắt một lát dọc ngẫu nhiên, 30% ép theo tỉ lệ. Sau đó tách chồng lấn và ép trọng lực sang trái, xuống dưới.
   - Ở bước cắt nhỏ nhất (0,1%), nếu tách thất bại thì **ở lại chiều dài đó** như pha khám phá của sparrow: giữ một pool các sơ đồ gần khả thi mà mỗi lần tách để lại, chọn một sơ đồ ít chồng lấn (vị trí |N(0,1)| theo thứ tự chồng lấn), đổi chỗ hai mảnh lớn khác loại rồi tách lại, tối đa 20 lần (từ 14/12).
   - Vẫn thất bại thì quay về sơ đồ hợp lệ trước đó. Thất bại liên tục thì đổi chỗ hai mảnh lớn khác loại.
7. **Ghép khối.**
   - Xếp chặt khối k bộ, chọn k sao cho khối dài khoảng 800 mm và có tối đa 400 mảnh.
   - Giải knapsack để chọn tổ hợp khối phủ 6000 mm được nhiều bộ nhất, rồi nhân bản. Các khối cách nhau ≥ 1 mm.
   - Đây là phần đóng góp nhiều nhất, vì khai thác việc các bộ giống hệt nhau.
8. **Khối tuần hoàn.** Khối thẳng có 2 vách đứng, nên mảnh không cài răng lược sang khối bên cạnh được. Khối tuần hoàn bỏ 2 vách đó:
   - Dải có biên tuần hoàn theo x: mỗi mảnh còn va chạm với "ảnh" của mọi mảnh khác dịch ±P (P là chu kỳ). Mép trái mảnh luôn được quấn về [0, P).
   - Xuất phát từ khối thẳng tốt nhất với P = chiều dài + 1 mm (luôn khả thi), rồi co P như co dải. P không được nhỏ hơn bề rộng mảnh lớn nhất + 1 mm, vì dưới mức đó mảnh sẽ chồng lên ảnh của chính nó.
   - m bản sao đặt cách nhau đúng P thì không bao giờ chạm nhau. Phần thò ra ở 2 đầu dãy chỉ mất một lần, không mất ở mỗi khối.
9. **Ghép đôi mảnh.** Lấy ý "pairwise clustering" của GCS (Elkeran 2013):
   - Với 8 loại mảnh lớn nhất, thử mọi cặp (kể cả 2 mảnh cùng loại) ở 4 góc tương đối: tìm điểm tiếp xúc theo 16 hướng bằng chia đôi, rồi tinh chỉnh để hộp bao của cặp nhỏ nhất.
   - Giữ cặp nếu tỉ lệ lấp hộp bao hơn cả 2 mảnh riêng ít nhất 5 điểm %.
   - Cặp thành một mảnh cứng có đường bao "keyhole": 2 đường bao nối bằng một cầu nối độ rộng 0 qua khe. Nhờ vậy phép thử va chạm, pole và quy tắc điểm-trong-đa-giác dùng lại nguyên vẹn.
   - Xếp xong thì tách cặp về 2 mảnh với tư thế chính xác, rồi tìm kiếm tiếp trên từng mảnh.
   - **Gộp nhóm (`--group N`)**, theo MergeDJD (Zhou và cộng sự, 02/2026): gộp lặp các cặp tốt nhất với mảnh hoặc cặp khác, tối đa N mảnh. Nhóm được giữ nếu hộp bao chung nhỏ hơn tổng 2 hộp bao riêng ít nhất 5%. Mỗi vòng chỉ mang 8 nhóm mới tốt nhất sang vòng sau. Toàn bộ bước ghép bị giới hạn min(2 s, 2% thời gian).
10. **Knapsack hỗn hợp.** Chọn m bản sao của một khối tuần hoàn rồi lấp phần còn lại bằng tổ hợp khối thẳng tốt nhất (cùng một bảng quy hoạch động), so với phương án chỉ có khối thẳng. Pha toàn cục sau đó vẫn thử thêm bộ thứ n+1.
11. **Kiểm tra cuối trên hình gốc.** Gán `set_id`, kiểm tra mọi cặp mảnh và biên vải. Mảnh nào vi phạm thì bỏ và chia lại bộ, nên lời giải luôn hợp lệ.

### Tăng tốc GLS

Đo bằng bộ đếm `rdtsc` gắn vào từng hàm (strip packing 15 s, set_000611): `eval` (đo chồng lấn của một tư thế ứng viên) chiếm 84% thời gian. Riêng bước tinh chỉnh từng tọa độ chiếm 43%, khoảng 60 lần `eval` mỗi lần gọi. Các thay đổi:

1. **Ứng viên chỉ dời, không xoay** (bước tinh chỉnh x/y và khoảng 65% mẫu quanh vị trí hiện tại) được tạo bằng cách cộng độ dời vào hình đã đặt (`translated`), không tính lại sin/cos và xoay từng đỉnh.
2. **Kết luận va chạm sớm bằng pole.** Pole nằm hẳn trong hình tìm kiếm, nên nếu 3×3 pole lớn nhất của hai mảnh cách nhau dưới 1 mm thì chắc chắn va chạm; bỏ qua phép thử đoạn–đoạn. Kiểm tra cuối trên hình gốc **không** dùng lối tắt này.
3. **Hàm đo chồng lấn dùng float, sắp xếp để trình biên dịch vector hóa** (tọa độ lấy tương đối so với pole đầu tiên, tính bằng double trước khi ép kiểu). Một cặp mảnh: 0,45 → 0,18 µs. Một lần `eval`: 3,3 → 2,0 µs.
4. **`-O3`** và bước tinh chỉnh nhỏ nhất 0,01 → 0,05 mm (A/B 60 lượt: không kém đi, nhanh hơn).

Kết quả trên strip packing 12 s (12 file × 2 seed, cùng số bộ): số lượt dời mảnh/giây **×1,6**, mật độ **+0,36 điểm %** (0,7931 → 0,7967).

## Học máy (LightGBM)

Tốc độ của GLS đến từ C++. LightGBM không nằm trong vòng lặp tìm kiếm, vì một lần `eval` (~2 µs) còn nhanh hơn một lần dự đoán. Mô hình chỉ chạy **một lần lúc khởi động** để chọn hai thứ:

| Mô hình | Đầu vào | Dự đoán | Dùng ở đâu |
|---|---|---|---|
| Prior góc xoay | 14 đặc trưng của một loại mảnh (dài/khổ vải, tỉ lệ cạnh, độ lồi, tỉ trọng diện tích, …) | P(cạnh dài nằm dọc tấm vải) | Xác suất bốc góc 0/90/180/270° trong mọi mẫu tư thế |
| Chọn cấu hình | 14 đặc trưng của instance + cấu hình (one-hot) | Mức tăng mật độ so với base | Chọn tham số rút gọn đỉnh, số pole, số mẫu, độ kiên nhẫn |

**Mô hình trên Hugging Face (public):** [MihuCoding/nesting-solver-lightgbm](https://huggingface.co/MihuCoding/nesting-solver-lightgbm). Repo gồm `rot.txt` và `cfg.txt` (định dạng text của LightGBM), `ml_trees.inc` (cây C++), `report.json`, và model card mô tả đặc trưng, dữ liệu, kết quả holdout và giới hạn.

Cây được xuất thành mảng C++ (`src/ml_trees.inc`), nên solver không cần thư viện lúc chạy. `ml/check_export.py` kiểm tra C++ và LightGBM cho cùng kết quả (lệch < 1e-6). Đặc trưng do C++ tính (`src/features.cpp`) và in ra cho Python, nên lúc huấn luyện và lúc chạy giống hệt nhau.

**Dữ liệu.** `ml/harness.cpp` xếp một khối k bộ (dài ~800 mm, giống pha ghép khối) trong thời gian cố định. Mô hình trong `src/ml_trees.inc` được huấn luyện trên Kaggle (`ml/kaggle/run_kaggle.py`, 4 vCPU, khoảng 3,2 giờ):
- Prior xoay: cả 1000 file train, góc bốc đều, ghi mỗi loại mảnh cuối cùng nằm ngang hay dọc (11.593 dòng).
- Chọn cấu hình: 500 file × 5 cấu hình × 2 seed × 8 s (5.000 lượt), dùng prior xoay đã học.
- Tách theo số hiệu file: `i % 5 == 0` là holdout (chỉ để báo cáo), `i % 5 == 1` là valid, còn lại là train.

**Kết quả trên holdout:**

| | Kaggle (mô hình đang dùng) | Lần thử trước trên máy 16 luồng (ít dữ liệu hơn) |
|---|---|---|
| Prior xoay, logloss: prior cũ 0,70 / hằng số / **LightGBM** | 0,966 / 0,593 / **0,538** | 0,964 / 0,596 / 0,534 |
| Prior xoay, mật độ so với prior cũ (40 file × 2 seed) | | LightGBM **+0,26 ± 0,18 điểm %**, hằng số 0,3: +0,29 ± 0,22 |
| Chọn cấu hình, mức tăng mật độ so với base | luôn `fine`: **+0,38 điểm %**; mô hình không thắng trên valid nên bị tắt | luôn `fine`: +0,44 · LightGBM chọn từng instance: +0,12 |

Nhận xét thẳng thắn:
- **Phát hiện có giá trị nhất:** khi góc bốc đều, chỉ khoảng **28%** mảnh nằm ngang. Prior cũ (70% nằm ngang) ngược hướng. Mảnh dài nên nằm ngang khổ vải để khối ngắn lại.
- Prior học được **chưa hơn rõ** một hằng số đơn giản (0,3) về mật độ, dù dự đoán tỉ lệ tốt hơn.
- Bộ chọn từng instance **không hơn** việc luôn dùng `fine` (rút gọn 0,1% thay vì 0,3%; 12 pole, từ 12/12 là 24 pole), vì nhiễu giữa các seed (±1–2 điểm %) lớn hơn khác biệt giữa các cấu hình. Chính sách: mặc định là cấu hình cố định tốt nhất trên train (`fine`); mô hình chỉ được đổi khi dự đoán hơn rõ ràng **và** đã thắng trên valid. Với dữ liệu Kaggle nó không thắng (`kCfgUseModel = false`), nên solver luôn dùng `fine`.
- Tăng tốc GLS đo được trên strip packing (+0,36 điểm %) nhưng **không thấy** ở benchmark 100 s đầy đủ (184 = 184 bộ). Phần cải thiện ở benchmark đến từ prior xoay và cấu hình `fine`.

**Chạy lại pipeline:**
- Trên máy: xem docstring `ml/gen_data.py` (khoảng 40 phút trên 16 luồng).
- Trên Kaggle CPU (chạy nền, tắt máy vẫn chạy, dataset và kernel đều riêng tư):

```bash
python solver_cpp/ml/kaggle/push.py upload --train ../ITHackathon/train  # lần đầu; sau đó --code-only
python solver_cpp/ml/kaggle/push.py run       # Kaggle chạy ml/kaggle/run_kaggle.py
python solver_cpp/ml/kaggle/push.py status
python solver_cpp/ml/kaggle/push.py fetch     # kết quả -> solver_cpp/ml/kaggle_out/results/
```

Kernel Kaggle sinh dữ liệu (1000 file cho prior xoay, 500 file cho cấu hình), huấn luyện, rồi benchmark 3 bản trên 10 file × 100 s × 4 luồng (bản cũ, bản mới `--no-ml`, bản mới). Lần chạy gần nhất mất 243 phút. Muốn dùng mô hình mới thì chép `results/ml_trees.inc` vào `src/` (và `results/models/` vào `ml/models/`) rồi build lại.

### Biên an toàn (đội cần chốt)

| Hằng số | Giá trị | File |
|---|---|---|
| Khe khi tìm kiếm `kGap` | 1,0001 mm | `src/layout.hpp` |
| Mảnh được lấn ra ngoài vải `kEdge` | tối đa 1e-7 mm (checker cho 1e-6) | `src/shape.hpp` |
| Khe khi kiểm tra cuối trên hình gốc | ≥ 1,0000001 mm | `src/output.cpp` |
| Biên vải khi kiểm tra cuối | ±5e-7 mm | `src/output.cpp` |
| Số chữ số thập phân khi in | 10 | `src/output.cpp` |

Biên 0,0001 mm nhỏ hơn mức 1,0005 mm ghi trong `CLAUDE.md`, nhưng vẫn lớn hơn rất nhiều so với sai số tính toán (khoảng 1e-9).

Ca `tests/stress/s07_exact_gap_strips.json` dựng để vừa khít với khe **đúng** 1 mm. Ở đây solver xếp được 9 thay vì 10. Muốn đạt 10 thì phải giảm `kGap` xuống khoảng 1 + 1e-8. Đánh đổi giữa an toàn và các ca vừa khít là quyết định của đội.

## Kết quả

### Toàn bộ 1000 file train (Kaggle, 100 s/file, 4 luồng, seed 1, ngày 12–13/12/2026)

Chạy trên 4 kernel Kaggle song song; kernel k nhận các file có số thứ tự i với i % 4 = k. Mọi lời giải đều qua `checker.py`. Thời gian chạy lâu nhất là 96,6 s.

| Bản | Số bộ | / cận trên diện tích (22.508) | / cận trừ khe cắt (22.126) | Hiệu suất TB | Không hợp lệ |
|---|---|---|---|---|---|
| Trước 12/12 (12 pole, 80% thời gian cho pha khối) | 18.620 | 82,73% | 84,15% | 0,8046 | 0 |
| v3 (24 pole, 92% thời gian cho pha khối) | 18.756 | 83,33% | 84,77% | 0,8096 | 0 |
| **v4 = hiện tại** (v3 + pool sơ đồ gần khả thi + tách 100 vòng) | **18.781** | **83,44%** | **84,88%** | **0,8106** | 0 |

So từng file (cùng seed): v3 hơn bản trước 12/12 ở 163 file (160 file +1 bộ, 3 file +2 bộ), kém ở 30 file (−1 bộ), bằng ở 807 file. Tổng +136 bộ, hiệu suất +0,49 ± 0,06 điểm %. Cả 4 nhóm 250 file đều tăng (+28, +39, +34, +35 bộ). Không file nào đạt đúng cận trên; khoảng cách thường gặp là 2–5 bộ. v4 so với v3: +25 bộ (hơn ở 81 file, kém ở 56), hiệu suất +0,11 ± 0,06 điểm %.

### Benchmark train (100 s/file, 8 luồng, 2 file chạy song song trên máy 16 luồng)

| File | n | Cận trên diện tích | Hiệu suất |
|---|---|---|---|
| set_000563 | 5 | 6 | 0,750 |
| set_000285 | 9 | 12 | 0,722 |
| set_000848 | 12 | 15 | 0,781 |
| set_000762 | 16 | 19 | 0,800 |
| set_000961 | 18 | 21 | 0,836 |
| set_000611 | 19 | 24 | 0,783 |
| set_000717 | 24 | 29 | 0,800 |
| set_000183 | 30 | 36 | 0,821 |
| set_000409 | 36 | 44 | 0,812 |
| set_000902 | 14 | 19 | 0,735 |
| **Tổng** | **183** | **225** | **0,784** |

Quá trình cải tiến:
- Chỉ tìm kiếm toàn cục, 30 s: 170 bộ.
- Thêm ghép khối, 30 s: 175 bộ.
- Bản hiện tại, 100 s: 183 bộ.
- Tắt pha toàn cục (`--tile-frac 1`): 182 bộ.

### Ca khó (`tests/stress/`, 20 s/ca, kiểm tra bằng `src/verifier.py`)

Cả 14 ca đều hợp lệ, và `n` bằng `n_strict`.

| Ca | n | Mong đợi | Ca | n |
|---|---|---|---|---|
| s02_circle_n0 | 0 | 0 | s01_circles_only | 212 |
| s03_rect_n0 | 0 | 0 | s06_diagonal_only | 5 |
| s04_rect_n1 | 1 | 1 | s08_poly256 | 12 |
| s05_rect_n2 | 2 | 2 | s09_max_types | 10 |
| s14_huge_plus_sand | 1 | 1 | s10_concave_LTU_star | 10 |
| s07_exact_gap_strips | 9 | 10 (xem biên an toàn) | s11_mirror_pair | 48 |
| | | | s12_slivers_collinear | 107 |
| | | | s13_triangle_min | 8800 |

`tools/gen_stress.py` sinh thêm 12 ca, cũng đều hợp lệ:
- Vừa khít khổ: hình tròn r = 750 và hình vuông 1500 đều được 3 bộ, dải 6000×100 được 14 bộ. Cả ba là tối ưu.
- Mảnh tí hon đạt hiệu suất 87,6%.

## Khoảng cách tới cận trên (12/12/2026)

**Cận trên.** Trên 1000 file train, cận trên theo diện tích là 22.508 bộ. Cận đó coi mật độ là 100%, nên thực tế không thể đạt. Có hai phần mất không tránh được:
- **Khe cắt 1 mm** chiếm trung bình 1,6% diện tích (tối đa 2,9%). Trừ khe cắt, cận còn 22.126 bộ.
- **Mảnh lõm.** Diện tích mảnh trung bình chỉ bằng 88% bao lồi của nó.

sparrow chạy 20 phút trên bộ rập quần chuẩn (không có khe cắt) đạt khoảng 88–92%.

**Phần thiếu nằm ở mật độ.** Trên 10 file benchmark, mật độ tính trên chiều dài đã dùng chỉ đạt 0,78–0,86, trong khi muốn thêm 1 bộ cần 0,79–0,90. Phần đuôi tấm còn trống chỉ 50–355 mm. Mật độ của mình gần bằng tỉ lệ diện tích/bao lồi (902: 0,78 so với 0,78), nghĩa là các mảnh lõm chưa lồng được vào nhau.

**Đã thử và đo:**

| Kỹ thuật | Kết quả |
|---|---|
| Xếp lại phần đuôi tấm (đóng băng mảnh bên trái điểm cắt) | 0 lần thêm được bộ: cửa sổ cần mật độ cao hơn mật độ của chính khối |
| Chèn bộ mới vào chỗ trống trong tấm rồi tách chồng lấn | 0 lần: một lần tách ngốn hết 19 s |
| Dồn luồng vào khối có khoảng cách nhỏ nhất tới n+1 bộ, chia sẻ kết quả giữa các luồng | 316 so với 319 bộ trên 16 file; đã gỡ |
| Chạy lại nhiều lượt ngắn, mỗi lượt xếp lại từ đầu | +4 bộ trên 250 file (hơn 17 file, kém 13), hiệu suất +0,15 ± 0,12 điểm %: không có ý nghĩa; đã gỡ |
| **24 pole thay vì 12** (cấu hình `fine`) | **+0,43 ± 0,14 điểm %** mật độ khối (40 file holdout × 2 seed); 32 pole ngang bằng, 48 kém hơn; phủ kín hơn kém hơn |
| **92% thời gian cho pha khối** (thay vì 80%) | Pha toàn cục không thêm được bộ nào trong 48 lượt chạy thử |
| **Hai thay đổi trên cùng lúc**, 1000 file | **+136 bộ** (18.620 → 18.756), xem mục Kết quả |
| Số mẫu (`cs` 30, `fs` 40), bước co (0,5%, 0,05%), bước tinh chỉnh 0,02 mm | Trung tính, chênh dưới 1 sai số chuẩn; giữ nguyên |
| **Ở lại chiều dài tách thất bại, pool 20 sơ đồ gần khả thi** (14/12) | +0,15 ± 0,06 điểm % mật độ khối (20 s); pool 5 và 100 không hơn |
| **Tách kiên nhẫn hơn: 100 vòng không cải thiện thay vì 40**, cùng pool (14/12) | **+0,61 ± 0,14 điểm %** (40 file × 2 seed × 40 s, hơn ở 26/40 file); 70 vòng +0,19, 150 vòng +0,55, 200/400 vòng kém dần |
| Thêm góc xoay làm một cạnh dài của bao lồi song song với trục (để cạnh vát áp sát mảnh bên cạnh) | −0,3 điểm % với xác suất 0,2; đã gỡ |
| Hệ trục theo hướng gốc của mảnh trong file đề thay vì hộp bao nhỏ nhất | −1,86 ± 0,19 điểm % (thắng 3/40); đã gỡ. Chi tiết mọi hướng đã thử: `EXPERIMENTS.md` |
| Dùng pool ở mọi bước co, không chỉ bước nhỏ nhất (gần pha khám phá của sparrow hơn) | −0,31 ± 0,13 điểm %; đã gỡ |
| Chiều dài khối mục tiêu 400 / 600 / 1200 mm thay vì 800 (mật độ hiệu dụng khối tuần hoàn) | +0,12 ± 0,28 / +0,18 ± 0,13 / −0,68 ± 0,17; đang đo cả pipeline trên Kaggle (`--tile-mm`) |
| Trên nền mới: strike 2/5, 32 pole, bước co 0,5% hoặc 2% | Trung tính hoặc kém hơn (bước co 0,5%: −0,34; 2%: −0,38) |
| Tinh chỉnh tọa độ cho 2–3 mẫu tốt nhất thay vì 1 (như sparrow) | −0,42 và −0,80 điểm %: mỗi lượt dời đắt hơn nên ít lượt hơn; đã gỡ |
| Trọng số GLS: tăng tối đa ×3 thay vì ×2, suy giảm 0,9 thay vì 0,95 | −0,66 và −0,20 điểm % |
| Profile (luồng lấy mẫu RIP mỗi 1 ms): `overlap_proxy` chiếm 44% thời gian, `poly_poly` 24% | AVX2 chỉ nhanh thêm 0–8% nên không dùng. Thêm điểm dừng sớm trong `overlap_proxy` khi tổng vượt ngưỡng của `eval` (kết quả so sánh y hệt): nhanh thêm khoảng 5% |

**Nhiễu theo seed.** Cùng một khối, mật độ chỉ thay đổi theo seed đã có độ lệch chuẩn khoảng 1,1%. Ví dụ 071, khối k=3, 8 seed × 38 s: 0,776–0,807. Ngược lại, cho thêm 4 lần thời gian chỉ được +0,4%. Seed tốt nhất ở 19 s cũng chính là tốt nhất ở 77 s, nghĩa là đã vào cực tiểu sâu thì chạy tiếp không thoát ra được. Vì vậy:
- Để kết luận cần A/B trên hàng trăm file.
- Hướng cải tiến lớn tiếp theo là thoát được cực tiểu sâu, chứ không phải tăng tốc.

Số đo trên 40 file (16/12, xem mục "Best-of-N" trong `EXPERIMENTS.md`) sửa lại nhận định trên: ×4 thời gian mỗi lượt được +0,66–0,82 điểm % mật độ khối, hơn ở 40/40 file. Với cùng tổng thời gian CPU, một lượt dài thắng nhẹ nhiều lượt ngắn. Vì vậy tăng tốc một lượt vẫn có giá trị, khoảng +0,3–0,4 điểm % mỗi lần nhanh gấp đôi.

## Hạn chế và hướng cải tiến

1. **GLS chưa hội tụ trong 100 s.** Sau khi tăng tốc, số lượt dời mảnh mỗi giây tăng khoảng 1,6 lần, nhưng vẫn chậm hơn sparrow. Phần còn chậm là phép thử va chạm đoạn–đoạn và chi phí tra lưới không gian.
2. **Đo chồng lấn bằng pole kém với mảnh dài, mảnh cong.** Ví dụ set_000848 và set_000902 có hiệu suất dưới 0,79.
3. **Ranh giới giữa các khối.** Khối tuần hoàn xử lý ranh giới giữa các bản sao của cùng một khối. Giữa khối tuần hoàn và khối thẳng lấp phần còn lại vẫn là đường thẳng.
4. **Pha toàn cục không thêm được bộ nào** (0/48 lượt chạy thử ngày 12/12). Vì vậy nó chỉ còn 8% thời gian. Muốn thêm bộ thì phải nâng mật độ của khối.
5. **Xoay tự do (`--free`) đang kém hơn xoay theo trục** trên dữ liệu rập quần, cả trên chữ L và trên mảnh chỉ vừa khi xoay chéo.
6. **ML học từ dữ liệu train toàn rập quần.** Với hình lạ (tròn, tam giác, 256 đỉnh) cây chỉ cho giá trị ở rìa miền đã thấy, và prior bị kẹp trong [0,1; 0,9] nên vẫn luôn thử cả hai hướng. Nhãn phụ thuộc tốc độ máy sinh dữ liệu (máy nhanh hơn tìm được sơ đồ khác).

## Lưu ý thể lệ

- **Thời gian chạy.** `--time` là thời gian thực. Đề chưa nói giới hạn 2 phút đo theo thời gian thực hay tổng CPU. Nếu đo tổng CPU, phải chạy `--threads 1`. Cần hỏi Ban tổ chức.
- **Điều 9.2.** Code viết trước khai mạc chỉ được dùng ở chung kết nếu đã public trước 26/12 và được khai báo. Phần đó không được tính điểm sáng tạo/kỹ thuật.
- **Giấy phép.** Solver không dùng thư viện ngoài lúc chạy. Phần huấn luyện dùng LightGBM (MIT) và numpy (BSD), không vướng GPL hay AGPL.
- **Dữ liệu trên Kaggle.** Tập train được tải lên một dataset **riêng tư** chỉ để huấn luyện. Không đặt public.

## Khai báo AI (gợi ý dòng cho `AI_USAGE.md`)

```
| 09/12/2026 | solver_cpp/src/ (toàn bộ solver C++) | Claude Code (Opus 5.5) | Sinh toàn bộ | Solver strip packing + GLS kiểu sparrow, ghép khối + knapsack, kiểm tra cuối trên hình gốc | |
| 09/12/2026 | solver_cpp/tools/ (checker.py, viz.py, bench.py, gen_stress.py) | Claude Code (Opus 5.5) | Sinh toàn bộ | Checker độc lập, vẽ SVG, chạy benchmark, sinh ca khó | |
| 09/12/2026 | solver_cpp/README.md | Claude Code (Opus 5.5) | Tài liệu | Mô tả thuật toán, kết quả benchmark, hạn chế | |
| 09/12/2026 | solver_cpp/src/layout.*, search.*, shape.*, build.sh (tăng tốc GLS) | Claude Code (Opus 5.5) | Sinh toàn bộ | Dời ứng viên không xoay lại, kết luận va chạm sớm bằng pole, đo chồng lấn float vector hóa, -O3 | |
| 09/12/2026 | solver_cpp/src/features.*, learned.*, ml_trees.inc; solver_cpp/ml/ | Claude Code (Opus 5.5) | Sinh toàn bộ | Prior góc xoay + chọn cấu hình bằng LightGBM (huấn luyện offline, xuất cây ra C++), pipeline Kaggle | |
| 10/12/2026 | solver_cpp/src/layout.*, search.*, tiling.*, pairs.*, main.cpp | Claude Code (Opus 5.5) | Sinh toàn bộ | Khối tuần hoàn, ghép đôi mảnh (keyhole), knapsack hỗn hợp | |
| 11/12/2026 | solver_cpp/src/pairs.*, tiling.*, layout.*, main.cpp | Claude Code (Opus 5.5) | Sinh toàn bộ | Gộp nhóm kiểu MergeDJD, chọn vị trí cắt chu kỳ, sửa theo review | |
| 12/12/2026 | solver_cpp/ml/kaggle/push.py, run_kaggle.py | Claude Code (Opus 5.5) | Sinh toàn bộ | Chia shard để benchmark 1000 file trên 4 kernel Kaggle | |
```
