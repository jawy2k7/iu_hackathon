# IT Hackathon 2026 — Gói bàn giao (handoff) để lên kế hoạch

Bài toán: **2D Irregular Fabric Nesting** (xếp rập may). Vải cố định 6000×1500 mm. Mục tiêu: xếp được **nhiều bộ hoàn chỉnh nhất** (n) trên mỗi file input. Xoay tự do, không lật gương, khe tối thiểu g = 1 mm giữa mọi cặp mảnh (kể cả cùng bộ), mảnh nằm trong vải (chạm mép được). Giới hạn 2 phút/test. Test ẩn có thể có hình tròn, tới 30 loại mảnh, 256 đỉnh.

## Cấu trúc gói
| Đường dẫn | Nội dung |
|---|---|
| `train/set_000000..000999.json` | 1.000 input train (từ repo github.com/miqua2308/ITHackathon). Format: `{"L","W","pieces":[{"id","quantity","vertices":[[x,y],...]}]}` |
| `docs/EDA_report_Gemini_vs_Claude.pdf` | Báo cáo EDA + so sánh 2 góc nhìn (thể lệ, mốc thời gian, chấm điểm, hướng A–G, spike S1–S4) — **đọc đầu tiên** |
| `docs/dataset_README.md` | README gốc của dataset |
| `site/` | Frontend của web demo/checker `it-hackathon-2026.vercel.app` (SPA đã tải về). Logic checker thật nằm trong `site/assets/index-DDIBCydP.js` (minified): hàm `Yn` (validate), `re` (biến đổi), `rs` (parse output), `Yt` (kiểm tra khe), `kt` (kiểm tra góc) |
| `solver/solve.py` | Baseline Python (shapely): Bottom-Left-Fill theo từng bộ hoàn chỉnh + verifier |
| `solver/results.txt` | Kết quả baseline trên 12 file mẫu |

## Thông tin then chốt đã xác nhận
- **Không có test/hidden data công khai**; chỉ có 1.000 file train. Train: không có hình tròn, ≤16 loại, ≤96 đỉnh, 9–40 mảnh/bộ, n_UB (cận trên thô) 6–44.
- **Format output web checker nhận** (`placements` là mảng):
  `{"set_id":int>=0, "piece_id":"<id gốc>", "vertices":[[x,y],...]` (cùng số đỉnh, cùng thứ tự input; web chỉ tự suy ra góc khi là 0/90/180/270) **hoặc** `"rotation":deg∈[0,360), "x":..., "y":...}`.
  Quy ước `rotation,x,y` của web: với đa giác P có tâm trọng lực g và bán kính R = max‖v−g‖, đỉnh sau biến đổi = `(x+R, y+R) + Rot(rotation)·(v − g)`. Hình tròn: `center:[cx,cy]` hoặc `radius`/`x0,y0` ở input.
- **Checker**: mọi vi phạm (OUT_OF_SHEET, GAP_VIOLATION < g−1e-6, INCOMPLETE_KIT, NOT_SIMPLE, BAD_ROTATION, NON_INTEGER) ⇒ web trả `valid:false, n:0`. Mỗi `set_id` phải đủ đúng số lượng từng loại mảnh. Tài liệu nói thể lệ chính thức có thể khác (mâu thuẫn "trừ bộ lỗi" vs "n=0") ⇒ luôn xuất nghiệm sạch, lùi về n−1 nếu có lỗi.
- Hình tròn ở web = đa giác 128 cạnh.

## Trạng thái baseline (`solver/solve.py`)
- Thuật toán: sắp mảnh giảm dần diện tích; mỗi bộ đặt lần lượt; 8 góc (bội 45°); ứng viên vị trí từ bbox các mảnh đã đặt; bitmap 1 mm lọc nhanh + kiểm tra chính xác shapely (khe 1.0005 mm). Thêm từng bộ một, lùi snapshot khi thất bại. Output có cả `vertices` và `rotation,x,y` (kiểu web).
- Kết quả 12 file mẫu (45 s/file, thực tế 5–29 s): **12/12 verifier nội bộ pass; tổng 200 bộ / cận trên 292 (≈68%); hiệu suất vải trung bình 65.4%** (60–73%).
- **Chưa**: tiling/periodic, xoay liên tục, GLS/ILS giảm chồng lấn, dùng AI/ML, chạy đủ 1.000 file, kiểm bằng checker JS thật (hàm trong bundle không export), xử lý hình tròn, stress test.
- Hạn chế môi trường: không có checker offline chính thức; verifier là bản shapely tự viết (chưa kiểm rigid-body fit ε=1e-6).

## Việc cần plan (gợi ý)
1. Port/trích checker JS (`site/assets/index-*.js`) chạy trong Node để verify cục bộ y như web.
2. Chọn ngôn ngữ lõi (Rust/C++ vs Python+Numba) — spike S2 trong báo cáo.
3. Tầng 2: periodic/pairwise strip tiling + BLF; Tầng 3: collision-driven GLS (kiểu sparrow/jagua-rs), thử n→n+1, dừng khi n = n_UB_kerf; Anytime guard ≤108 s.
4. Thành phần AI: mô hình nhẹ (LightGBM/bandit) chọn thứ tự/góc/chiến lược; đo trước/sau trên val 200 file.
5. Benchmark đủ 1.000 file; stress test (tròn, 256 đỉnh, 30 loại, n=0/1/2).
6. Deliverables Chung kết: repo public trước 26/12, khai báo AI trung thực, license MIT/Apache/BSD, kiến trúc modular (core-engine tách web-viewer/AI-tuner), SVG viewer.

## Mốc thời gian
Nộp proposal vòng loại: hạn 20/12/2026 23:59 (nên kèm benchmark ở mục B3). Chung kết 26/12 09:00 → 27/12 11:00. Hôm nay: 09/12/2026.

## Câu hỏi còn mở (nên hỏi BTC)
(1) Lỗi khe: trừ bộ lỗi hay n=0? (2) CPU/môi trường đo thời gian? (3) Vòng loại nộp chỉ Proposal hay kèm code? (4) Ranh giới "kế thừa vòng loại" vs "code 24h"? (5) Định dạng output chính thức (đề thi file 02 chưa có trong gói này).
