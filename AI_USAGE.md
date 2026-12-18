# Khai báo sử dụng công cụ AI

Theo Thể lệ IT Hackathon 2026 (Điều 10 và 32), đội phải khai báo đầy đủ việc dùng công cụ AI. Nếu không khai báo hoặc khai báo sai, đội có thể bị trừ tới 30 điểm hoặc bị truất quyền thi.

Mỗi khi dùng AI để sinh code, viết tài liệu hoặc phân tích, hãy thêm một dòng vào bảng bên dưới.

## Công cụ AI đã dùng

| Công cụ | Phiên bản / mô hình | Mục đích chính |
|---|---|---|
| Claude (Anthropic) | Claude / Claude Code (Opus) | Lên kế hoạch, giải thích đề, sinh công cụ kiểm định (`src/verifier.py`, `scripts/draw_svg.py`, `scripts/gen_stress.py`) và lõi `solver_cpp/` nền (GLS, tuần hoàn, ghép đôi, LightGBM) |
| Gemini (Google) | Gemini / Antigravity | Phân tích EDA 1.000 file, thiết kế & cài đặt luật khóa góc `≤ 8°`, tối ưu vòng lặp nóng GLS, module **Spoon-Stacking v1/v2 + `slab_envelope`**, pipeline cloud Kaggle/Colab, điểm vào `solve.py`/`scripts/reproduce.py` và báo cáo kỹ thuật |

## Nhật ký sử dụng

Cột **Mức độ** dùng một trong các giá trị sau:
- **Sinh toàn bộ**: AI viết gần như toàn bộ.
- **Sinh một phần**: AI viết một phần, người chỉnh sửa nhiều.
- **Gợi ý / review**: AI chỉ góp ý.
- **Tài liệu**: AI hỗ trợ viết văn bản hoặc phân tích, không phải code.

| Ngày | File / phần | Công cụ | Mức độ | Mô tả ngắn | Người kiểm tra |
|---|---|---|---|---|---|
| 08/12/2026 | `document/EDA_IT_Hackathon_2026_Gemini_vs_Claude.docx` | Gemini, Claude | Tài liệu | Phân tích dữ liệu 1.000 bộ train, so sánh hướng giải | |
| 09/12/2026 | Kế hoạch học và thi (Claude Docs) | Claude | Tài liệu | Lập kế hoạch theo ngày | Huy |
| 09/12/2026 | Cấu trúc repo | Claude | Gợi ý / review | Đề xuất cách chia thư mục và các file | Huy |
| 09/12/2026 | `src/verifier.py` | Claude Code | Sinh toàn bộ | Verifier độc lập giống checker: khớp xoay + dời, nằm trong vải, đủ bộ, khe 1 mm (hình tròn chính xác), 34 unit tests | |
| 09/12/2026 | `scripts/draw_svg.py` | Claude Code | Sinh toàn bộ | Vẽ sơ đồ cắt (màu theo bộ, tô đỏ mảnh lỗi) và vẽ các loại mảnh của một bộ | |
| 09/12/2026 | `scripts/gen_stress.py`, `tests/stress/` | Claude Code | Sinh toàn bộ | Sinh 14 bộ test khó (hình tròn, 256 đỉnh, 30 loại/40 mảnh, L/T/U/sao, n = 0/1/2, khe đúng 1 mm, xoay chéo) | |
| 09/12/2026 | `tests/test_verifier.py` | Claude Code | Sinh toàn bộ | 34 unit test cho `src/verifier.py`, gồm ví dụ R1/C1 trong đề và các ca stress | |
| 10–15/12/2026 | `solver_cpp/` (toàn bộ lõi nền C++17, `ml/`, `tools/`, `EXPERIMENTS.md`, `README.md`) | Claude Code | Sinh toàn bộ | Cài đặt solver C++17 không thư viện ngoài: GLS kiểu sparrow, khối tuần hoàn, ghép đôi keyhole, LightGBM prior xoay & chọn cấu hình, `pool_tries`/`noimp`, tối ưu `poly_poly`, bộ công cụ A/B & Kaggle (`v1`→`v4`: `18.781` bộ) | |
| 16/12/2026 | `solver_cpp/src/{shape,layout,pairs,tiling,search,main}.{hpp,cpp}`, `solver_cpp/tools/{checker,bench}.py`, `solver_cpp/ml/{harness.cpp,compare_kaggle.py,colab_bench.ipynb,kaggle/*}` | Antigravity (Gemini) | Sinh một phần | Khóa góc canh sợi `--max-tilt 8`, cận trên kerf Brunn–Minkowski/Steiner, ghép cặp vi nghiêng `±8°` + lồng hốc `cavity_contact`, tối ưu AABB phẳng & `row_w_`, cài khối `T+rot180` + Stage B `n+1`, pipeline Kaggle/Colab (`nesting-8deg`: `18.823` bộ, `+42` vs `v4`, 100% `≤ 8,00°`, `0` lỗi) | |
| 16/12/2026 | `solver_cpp/src/{pairs.hpp,pairs.cpp,main.cpp}`, `solver_cpp/ml/harness.cpp`, `solver_cpp/ml/kaggle/curved_312_ids.json` | Antigravity (Gemini) | Sinh một phần | Thiết kế & cài đặt **Spoon-Stacking v1 + v2** (xếp thìa song song cùng loại `k=2..12` & liên loại cùng độ cong, bao ngoài `slab_envelope` số đỉnh hằng số, tự cấp 75% luồng Stage A & stack vừa `≤ 6`), chạy riêng 312 file dải cong trên Kaggle (`+70` bộ, `70` thắng / `3` thua) | |
| 16–18/12/2026 | `solver_cpp/CONTEXT_SPOON_EDA.md`, `solver_cpp/EXPERIMENTS.md`, `solver_cpp/README.md`, `results/kaggle_spoon8_1000.csv` | Antigravity (Gemini) | Tài liệu | EDA 1.000 file từ kết quả thật `nesting-8deg` & `nesting-spoon`, tổng hợp bảng chốt chính thức `18.893` bộ (`+112` vs `v4`) và lộ trình cải tiến P0–P3 | |
| 18/12/2026 | `solve.py`, `scripts/reproduce.py`, `scripts/benchmark.py`, `README.md`, `requirements.txt`, `.gitattributes`, `solver_cpp/src/{layout,search,pairs,main}.*` | Antigravity (Gemini) | Sinh một phần | Review toàn diện mã nguồn; vá 3 lỗi biên (`finalize` log, chặn `--free` theo `--max-tilt`, đệm `0.05f` AABB phẳng); tách `SpoonParams`; dựng CLI thống nhất `solve.py` + `scripts/reproduce.py` tái lập 1 lệnh cho reviewer | |

## Phần do đội tự viết hoàn toàn

- Định hướng chiến lược bài toán, quyết định khóa góc canh sợi `≤ 8°`, kiểm tra kết quả trực quan & đề xuất khai thác xếp thìa dải cong, thiết kế quy trình chạy phân tán Kaggle/Colab và đối chiếu toàn bộ đầu ra bằng 2 bộ kiểm định độc lập. *(Đội bổ sung tên thành viên kiểm tra vào cột "Người kiểm tra" trước khi nộp Hồ sơ.)*

## Cam kết

Mọi phần code do AI sinh đều đã được thành viên trong đội đọc, chạy thử và kiểm tra bằng 2 bộ verifier độc lập (`solver_cpp/tools/checker.py` và `src/verifier.py`) trên 14 stress tests và 1.000 file train trước khi đưa vào sản phẩm.
