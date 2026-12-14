# Kịch bản chung kết 24h (26/12 09:00 → 27/12 11:00)

Mục tiêu: khi đề mở rộng được công bố, đội chỉ cần **cắm thêm** vào lõi có sẵn, không viết lại. Mọi dạng dưới đây
đã có giao diện cấu hình trong `nest` (task 7.1, test `core/tests/ext_tests.rs`), trừ chỗ ghi "chưa có".

## 0. Nguyên tắc trong 24h
- Kế thừa repo vòng loại (đã public trước 26/12); repo chung kết mới, **commit ít nhất 2 giờ/lần** (đặt nhắc lịch).
- Ghi `AI_USAGE.md` sau mỗi phiên làm với AI. Code viết trước 26/12 không tính điểm sáng tạo: mọi thứ mới phải
  nằm trong commit sau 09:00 26/12 và ghi rõ trong README chung kết.
- Luật bất biến giữ nguyên: không xuất nghiệm chưa qua checker; có checker mới của BTC thì **port nó trước tiên**
  (giờ 0–2), như Phase 0 (`checker/web_checker.mjs` + test đối chiếu), rồi mới đụng solver.
- Bench nhanh: `python3 bench/run.py --set smoke --time 30 --jobs 4 --tag fNN` trước/sau mỗi thay đổi.

## 1. Giờ 0–1: đọc đề và phân loại
| Câu hỏi | Nếu có | Đi tới |
|---|---|---|
| Chỉ cho phép một số góc (canh sợi vải, 0/180°, ±α)? | `allowed_rotations` | §2 |
| Vải có vùng lỗi / lỗ / vùng cấm? | `obstacles` | §3 |
| Nhiều size (S/M/L) hoặc số lượng yêu cầu? | `demands` | §4 |
| Cuộn vải dài vô hạn, giảm chiều dài? | `objective: "min_length"` | §5 |
| Thứ tự cắt / đường dao / cắt chung đường? | chưa có | §6 |
| Định dạng output mới? | sửa `core/src/io.rs::output_json` + `checker/` | §7 |

## 2. Canh sợi (`allowed_rotations`)
- Input: `"allowed_rotations": [0, 180]` ở gốc (mọi mảnh) hoặc trong từng mảnh (ghi đè). Góc chuẩn hoá về [0, 360).
- Đã làm: BLF chỉ thử các góc này, lattice chỉ ghép cặp khi góc 180° được phép, lưới an toàn dùng góc đầu tiên;
  validator Rust báo `RotationNotAllowed`.
- Rủi ro: bước sửa "cạnh song song" của web (xoay δ rất nhỏ) bị tắt khi góc bị giới hạn ⇒ cặp mảnh 0°/180° có cạnh xiên
  song song sẽ bị bỏ bộ. Nếu checker chung kết vẫn là web: thêm sửa bằng **tịnh tiến** (dịch 1 mảnh sao cho hộp bao
  của hai cạnh song song không chồng nhau) trong `solver::repair_parallel`.
- Nếu đề cho "±α quanh 0°": sinh danh sách góc rời rạc (bước 1°) đưa vào `allowed_rotations`.

## 3. Lỗi vải (`obstacles`)
- Input: `"obstacles": [[[x,y],...], {"vertices": [[x,y],...]}]` toạ độ trên vải; mảnh phải cách ≥ g.
- Đã làm: lưới raster đánh dấu sẵn ô của vùng cấm (phình r + 1.5h, an toàn), validator báo `Obstacle(i)`.
- Rủi ro: checker Node (web) không biết vùng cấm ⇒ validator Rust là nguồn sự thật cho ràng buộc này; nếu BTC cho
  checker mới thì port phần vùng cấm của họ vào `checker/` và thêm vào test chéo.
- Nếu vùng cấm là hình tròn: đổi thành đa giác 64–128 đỉnh khi đọc input.

## 4. Nhiều size / số lượng (`demands`)
- Đã có: `"demands": {"sets": k}` hoặc `"demands": k` = chỉ cần tối đa k bộ (solver dừng khi đạt k).
- Chưa có: nhiều bộ khác nhau (S/M/L) với tỉ lệ. Kế hoạch (4–6 giờ): `Instance` có nhiều kit; `assign_sets` gán theo
  kit; thứ tự BLF trộn mảnh của mọi kit theo diện tích; mục tiêu = tổng bộ (hoặc theo tỉ lệ, dùng lặp: tăng size đang
  thiếu nhất). Test trước: 2 size của cùng một rập scale 0.9/1.0.

## 5. Cuộn vải dài (`objective: "min_length"`)
- Đã có: xếp k bộ (k = `demands`, hoặc số tối đa tìm được ở pha đầu 30% thời gian) rồi chia đôi chiều dài L, mỗi lần thử
  là một lần giải ngắn trên vải ngắn hơn; output thêm `"length"`. Test: 5 bộ set_000000 trong 1.167 mm (cận diện tích 836 mm).
- Hướng cải thiện trong 24h: dùng BLF điểm "mép phải" + nén về trái trực tiếp (một lần chạy cho k bộ cố định), rồi
  local search dịch mảnh mép phải; giữ chia đôi làm vòng ngoài.

## 6. Đường dao / thứ tự cắt (chưa có)
- Mục tiêu khả dĩ: tổng quãng chạy không tải (TSP trên điểm bắt đầu cắt từng mảnh), và **cắt chung đường** (hai cạnh
  thẳng song song cách đúng g ⇒ một nhát cắt).
- Kế hoạch: (1) xuất thứ tự cắt bằng nearest-neighbour + 2-opt trên tâm mảnh (2 giờ); (2) đo tổng chiều dài cạnh song
  song cách g ± 1e-6 làm chỉ số phụ; (3) chỉ khi đề thưởng cắt chung mới chỉnh BLF ưu tiên tiếp xúc cạnh–cạnh
  (điểm = mép phải − λ·chiều dài cạnh chung).
- Lưu ý: hai cạnh cách **đúng** g nằm sát ngưỡng khe; chỉ làm khi checker cho phép bằng (≥ g) và giữ biên 1e-4.

## 7. Định dạng và kiểm tra
- Đổi output: `core/src/io.rs::output_json` (và `checker/reformat.mjs` để chuyển đổi nghiệm cũ). Thêm mẫu vào
  `checker/samples/`, nộp thử lên web (≤ 400 mảnh) trước khi chạy hàng loạt.
- Không có Node trên máy chấm ⇒ `nest` vẫn chạy với validator Rust (cảnh báo trên stderr).

## 8. Phân vai gợi ý (4 người)
| Vai | Việc |
|---|---|
| Checker | port/đối chiếu checker mới, test chéo, chặn mọi nghiệm sai |
| Solver | cắm ràng buộc mới vào `blf.rs`/`solver.rs`, bench smoke |
| Dữ liệu & AI | sinh test giả lập cho ràng buộc mới (`tools/gen_synth.py`), bench, số liệu cho demo |
| Demo & thuyết trình | viewer SVG (`viewer/`), slide, video 3 phút, pitch 5 phút |

## 9. Mốc thời gian
| Giờ | Việc |
|---|---|
| 0–2 | Đọc đề, phân loại (§1), port checker mới, viết test cho ràng buộc mới |
| 2–8 | Cắm ràng buộc vào solver, smoke 30 s, commit 2 giờ/lần |
| 8–14 | Tối ưu chất lượng, bench nền trên Actions |
| 14–20 | Đóng băng tính năng, chỉ sửa lỗi; viewer, demo |
| 20–24 | Slide, video, kiểm tra lần cuối toàn bộ test + stress, nộp |
