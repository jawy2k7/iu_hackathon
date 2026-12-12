# Hướng dẫn cho AI trợ lý lập trình

Repo này là bài dự thi IT Hackathon 2026, bài toán xếp mảnh rập 2D lên tấm vải (2D irregular fabric nesting). Hãy trả lời bằng tiếng Việt và giải thích ngắn gọn. Thành viên đội đã biết Python nhưng mới làm quen với thuật toán và AI.

## Bắt buộc sau MỖI lần viết hoặc sửa code

Cuối mỗi câu trả lời có thay đổi code, luôn thêm 2 khối gợi ý sau để người dùng dán vào:

1. **Dòng cho `AI_USAGE.md`** (bảng "Nhật ký sử dụng"):
   `| <ngày dd/mm/yyyy> | <file/phần> | <tên công cụ AI> | <Sinh toàn bộ / Sinh một phần / Gợi ý / review / Tài liệu> | <mô tả ngắn> | <để trống> |`
2. **Cập nhật cho `PROGRESS.md`**: nói rõ việc số mấy trong "Bảng công việc" đổi trạng thái (⬜ → 🟡 → ✅), và một dòng cho "Nhật ký hằng ngày" (Đã làm / Vướng / Ngày mai).

Không tự sửa 2 file này trừ khi người dùng yêu cầu. Chỉ gợi ý nội dung để người dùng tự dán vào.
Lý do: Thể lệ phạt tới 30 điểm hoặc truất quyền thi nếu khai báo AI sai hoặc thiếu.

## Cấu trúc repo

```
solve.py            # uv run python solve.py input.json output.json
src/io_json.py      # đọc đề, ghi kết quả
src/geometry.py     # xoay, dời, đơn giản hóa đa giác
src/verifier.py     # kiểm tra mảnh nằm trong vải và khe ≥ 1 mm
src/placer.py       # thuật toán xếp
src/timer.py        # ngân sách thời gian
scripts/benchmark.py, scripts/draw_svg.py
results/            # CSV benchmark
```
Dataset nằm ngoài repo, ở `../ITHackathon/train/set_000000.json` … `set_000999.json`. Không commit dataset.

## Quy tắc của đề (không được vi phạm)

- Tấm vải L = 6000, W = 1500 mm. Mảnh phải nằm trọn trong [0, L] × [0, W], chạm mép vẫn được.
- Hai mảnh bất kỳ phải cách nhau **≥ 1 mm**, kể cả 2 mảnh cùng bộ. Không áp dụng giữa mảnh và mép vải.
- Chỉ được xoay (góc bất kỳ) và dời. **Không được lật** hoặc đổi kích thước.
- Chỉ tính các bộ đầy đủ. Không xếp bộ dở dang.
- Tối đa **2 phút** cho mỗi bộ test. Dừng sớm ở khoảng 105 giây và luôn giữ sẵn một nghiệm hợp lệ.
- Không dùng mạng khi chạy. Không nhận diện file test để trả kết quả dựng sẵn.
- Đầu ra: `{"placements": [{"set_id", "piece_id", "vertices": [[x, y], ...]}]}`, đỉnh giữ đúng thứ tự gốc. Hình tròn thì ghi `"center": [x, y]` thay cho `vertices`.

## Nguyên tắc kỹ thuật

- Lõi solver viết bằng Python + Numba (team chốt 09/12, xem `spikes/s2_speed/`). Numba cần Python 3.13, nên mọi lệnh chạy qua `uv run python ...`, không gọi `python3` trực tiếp.
- Bên trong chương trình chỉ lưu `(theta, tx, ty)` cho mỗi mảnh. Khi xuất, tính tọa độ từ **đỉnh gốc** bằng float64 và in ít nhất 10 chữ số thập phân.
- Luôn chạy `verifier.py` trước khi ghi output, với biên an toàn khe 1,0005 mm. Nếu có lỗi thì lùi về nghiệm hợp lệ trước đó (n − 1).
- Không dùng bitmap hoặc ảnh để quyết định va chạm, chỉ dùng hình học vector.
- Hình tròn: khi tìm kiếm thì xấp xỉ bằng đa giác **ngoại tiếp**, khi kiểm tra thì dùng hình tròn thật.
- Đơn giản hóa đa giác chỉ được làm theo hướng **phình ra ngoài** (bao trọn hình gốc).
- Đừng chỉ tối ưu cho dữ liệu train (toàn rập quần). Đề ẩn có thể có hình tròn, tới 30 loại mảnh, 256 đỉnh, mảnh rất lớn, hoặc trường hợp n = 0.
- Ưu tiên thư viện giấy phép MIT, BSD, Apache-2.0. **Tránh GPL/AGPL**, vì nhà tài trợ có quyền đàm phán thương mại hóa.

## Cách làm việc

- Code nhỏ, dễ đọc, có type hint và docstring ngắn bằng tiếng Việt.
- Hàm mới phải kèm ví dụ chạy thử hoặc test nhỏ. Với geometry, thử lại ví dụ trong đề: R1 xoay 90° quanh (30, 40) rồi đặt ở (140, 30) phải ra các đỉnh (180, 0), (180, 60), (100, 60), (100, 0).
- Khi đổi thuật toán, gợi ý lệnh chạy `scripts/benchmark.py` và ghi số liệu vào bảng "Kết quả benchmark" trong `PROGRESS.md`.
- Đo và quyết định đổi mặc định theo `scripts/QUY_TRINH_DO.md`: tinh chỉnh trên `results/eval_files.txt`, lọc nhanh trên `results/val100_files.txt`, chỉ đổi mặc định khi Kaggle 1000 file đạt Δ ≥ +0,03 bộ/file so với mốc. Không báo cáo mức lợi đo trên chính các file đã dùng để tinh chỉnh.
- Báo cáo hiệu quả của mô hình hay cấu hình (benchmark, Kaggle, val100, đánh giá AI) phải có **hình trực quan**, không chỉ bảng số: `uv run --with matplotlib python scripts/plot_compare.py <mốc.csv> <bản thử.csv>... --labels ... --out results/fig/<tên>.png`, rồi nhúng ảnh vào báo cáo. Đánh giá thành phần AI thì thêm hình dự đoán so với thực tế và phân bố sai số. Kèm thêm **hình sơ đồ xếp thật** (mốc và bản thử cạnh nhau trên cùng đề): `uv run --with matplotlib python scripts/plot_layouts.py <mốc.csv> <bản thử.csv> --labels ... --out results/fig/<tên>_xep.png` (cần `results/outputs/` của benchmark.py).
- Các quyết định lớn như thuật toán chính, biên an toàn hay phần AI: đưa ra 2–3 lựa chọn kèm ưu nhược điểm rồi để team chốt, không tự quyết. Gợi ý ghi lại vào bảng "Quyết định của team".
- Không commit hoặc push khi chưa được yêu cầu. Gợi ý commit message ngắn, rõ ràng.
