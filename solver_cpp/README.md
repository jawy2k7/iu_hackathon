# Solver C++ (nhánh `mihu`)

Solver xếp mảnh rập lên tấm vải 6000 × 1500 mm, viết bằng C++17, không dùng thư viện ngoài. Thư mục này độc lập với phần Python ở `src/`. Đầu vào và đầu ra đúng định dạng của đề.

**Kết quả chính.** Benchmark trên 10 file train đại diện, mỗi file chạy 100 s với 8 luồng:
- Tổng cộng **183 bộ**, so với cận trên diện tích 225.
- Hiệu suất vải trung bình **78,4%**.
- **10/10 lời giải hợp lệ.**

> Toàn bộ code trong thư mục này do **Claude Code (Claude Opus 5.5)** sinh. Đội cần ghi vào `AI_USAGE.md` (xem mục cuối) trước khi dùng.

## Build và chạy

```bash
sh solver_cpp/build.sh                      # -> solver_cpp/bin/nest(.exe), cần g++ có C++17
solver_cpp/bin/nest input.json output.json  # mặc định chạy 100 s, tối đa 8 luồng
```

Tùy chọn:

| Cờ | Ý nghĩa | Mặc định |
|---|---|---|
| `--time S` | Ngân sách thời gian thực (wall-clock), tính cả lúc ghi file | 100 |
| `--threads N` | Số luồng | min(số luồng máy, 8) |
| `--tile-frac F` | Tỉ lệ thời gian dành cho pha ghép khối (0 = tắt) | 0.8 |
| `--free` | Cho phép xoay góc bất kỳ (mặc định chỉ dùng 0/90/180/270° khi mảnh vừa) | tắt |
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
  src/tiling.*      # ghép khối k bộ và chọn tổ hợp khối (knapsack)
  src/output.*      # chia bộ, kiểm tra lại trên hình gốc, ghi JSON
  src/main.cpp      # tham số dòng lệnh, chia thời gian, đa luồng
  tools/            # checker.py, viz.py, bench.py, gen_stress.py
```

## Thuật toán

Ý tưởng chính lấy từ sparrow (Gardeyn & Vanden Berghe, 2025), hiện là phương pháp mạnh nhất cho bài xếp đa giác bất quy tắc. Solver điều chỉnh nó cho bài "nhiều bộ nhất trên tấm cố định".

**Quy về strip packing.** Xếp được n bộ khi và chỉ khi chiều dài dải vải ngắn nhất chứa n bộ (rộng 1500 mm) không quá 6000 mm.

### Thời gian chạy (`--time 100`)

| Pha | Thời gian | Việc làm |
|---|---|---|
| Tiền xử lý | vài chục ms | Chuẩn bị hình cho từng loại mảnh |
| Ghép khối, giai đoạn A | ~38,6 s | Mỗi luồng xếp chặt một khối k bộ khác nhau |
| Ghép khối, giai đoạn B | ~38,6 s | Mọi luồng tiếp tục các khối có trong tổ hợp tốt nhất, khác seed |
| Toàn cục | ~19,3 s | Thêm 1 bộ vào sơ đồ đã ghép rồi co về 6000 mm |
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
6. **Co dải.**
   - Cắt bớt 1% chiều dài dải (giảm dần xuống 0,1%): 70% số lần cắt một lát dọc ngẫu nhiên, 30% ép theo tỉ lệ. Sau đó tách chồng lấn và ép trọng lực sang trái, xuống dưới.
   - Thất bại thì quay về sơ đồ hợp lệ trước đó. Thất bại liên tục thì đổi chỗ hai mảnh lớn khác loại.
7. **Ghép khối.**
   - Xếp chặt khối k bộ, chọn k sao cho khối dài khoảng 800 mm và có tối đa 400 mảnh.
   - Giải knapsack để chọn tổ hợp khối phủ 6000 mm được nhiều bộ nhất, rồi nhân bản. Các khối cách nhau ≥ 1 mm.
   - Đây là phần đóng góp nhiều nhất, vì khai thác việc các bộ giống hệt nhau.
8. **Kiểm tra cuối trên hình gốc.** Gán `set_id`, kiểm tra mọi cặp mảnh và biên vải. Mảnh nào vi phạm thì bỏ và chia lại bộ, nên lời giải luôn hợp lệ.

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

## Hạn chế và hướng cải tiến

1. **GLS chưa hội tụ trong 100 s.** Mỗi luồng chỉ đánh giá khoảng 170.000 tư thế/s, chậm hơn sparrow nhiều. Mật độ mỗi khối dừng ở khoảng 84%. Đây là chỗ đáng cải thiện nhất.
2. **Đo chồng lấn bằng pole kém với mảnh dài, mảnh cong.** Ví dụ set_000848 và set_000902 có hiệu suất dưới 0,79.
3. **Ranh giới giữa các khối là đường thẳng.** Mảnh không cài răng lược qua ranh giới được, nên mất mật độ ở đó.
4. **Pha toàn cục gần như không thêm được bộ nào.** Đa luồng hiện chỉ là chọn kết quả tốt nhất trong nhiều seed, chưa phối hợp trên cùng một sơ đồ.
5. **Xoay tự do (`--free`) đang kém hơn xoay theo trục** trên dữ liệu rập quần, cả trên chữ L và trên mảnh chỉ vừa khi xoay chéo.

## Lưu ý thể lệ

- **Thời gian chạy.** `--time` là thời gian thực. Đề chưa nói giới hạn 2 phút đo theo thời gian thực hay tổng CPU. Nếu đo tổng CPU, phải chạy `--threads 1`. Cần hỏi Ban tổ chức.
- **Điều 9.2.** Code viết trước khai mạc chỉ được dùng ở chung kết nếu đã public trước 26/12 và được khai báo. Phần đó không được tính điểm sáng tạo/kỹ thuật.
- **Giấy phép.** Không dùng thư viện ngoài, nên không vướng GPL hay AGPL.

## Khai báo AI (gợi ý dòng cho `AI_USAGE.md`)

```
| 09/12/2026 | solver_cpp/src/ (toàn bộ solver C++) | Claude Code (Opus 5.5) | Sinh toàn bộ | Solver strip packing + GLS kiểu sparrow, ghép khối + knapsack, kiểm tra cuối trên hình gốc | |
| 09/12/2026 | solver_cpp/tools/ (checker.py, viz.py, bench.py, gen_stress.py) | Claude Code (Opus 5.5) | Sinh toàn bộ | Checker độc lập, vẽ SVG, chạy benchmark, sinh ca khó | |
| 09/12/2026 | solver_cpp/README.md | Claude Code (Opus 5.5) | Tài liệu | Mô tả thuật toán, kết quả benchmark, hạn chế | |
```
