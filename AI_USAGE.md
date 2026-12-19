# Khai báo sử dụng công cụ AI

Theo Thể lệ IT Hackathon 2026 (Điều 10 và 32), đội phải khai báo đầy đủ việc dùng công cụ AI. Nếu không khai báo hoặc khai báo sai, đội có thể bị trừ tới 30 điểm hoặc bị truất quyền thi.

Mỗi khi dùng AI để sinh code, viết tài liệu hoặc phân tích, hãy thêm một dòng vào bảng bên dưới.

## Công cụ AI đã dùng

| Công cụ | Phiên bản / mô hình | Mục đích chính |
|---|---|---|
| Claude (Anthropic) | | Lên kế hoạch, sinh code, giải thích đề |
| Gemini (Google) | | Phân tích EDA |
| Claude Code (Anthropic) | Claude Opus 5.5 | Sinh code solver, công cụ kiểm tra và đo, các mô hình ML, web demo; phân tích số liệu Kaggle |
| Claude Code – tác vụ chạy trên cloud (Anthropic) | Claude Sonnet 5.5 | Chạy stress 14 đề trên máy cloud, viết báo cáo số đo (không sửa code) |
| Antigravity (Google Deepmind) | | Điều phối song song, ghép C++ + Python (`src/ghep_cpp.py`), phân bổ CPU động, đồng bộ `floor_file`, tổng hợp số liệu Kaggle & hồ sơ |

## Nhật ký sử dụng

Cột **Mức độ** dùng một trong các giá trị sau:
- **Sinh toàn bộ**: AI viết gần như toàn bộ.
- **Sinh một phần**: AI viết một phần, người chỉnh sửa nhiều.
- **Gợi ý / review**: AI chỉ góp ý.
- **Tài liệu**: AI hỗ trợ viết văn bản hoặc phân tích, không phải code.

| Ngày | File / phần | Công cụ | Mức độ | Mô tả ngắn | Người kiểm tra |
|---|---|---|---|---|---|
| 08/12/2026 | document/EDA_IT_Hackathon_2026_Gemini_vs_Claude.docx | Gemini, Claude | Tài liệu | Phân tích dữ liệu 1.000 bộ train, so sánh hướng giải | |
| 09/12/2026 | Kế hoạch học và thi (Claude Docs) | Claude | Tài liệu | Lập kế hoạch theo ngày | Huy |
| 09/12/2026 | Cấu trúc repo | Claude | Gợi ý / review | Đề xuất cách chia thư mục và các file | Huy |
| 09/12/2026 | src/verifier.py | Claude Code (Opus 5.5) | Sinh toàn bộ | Verifier độc lập giống checker: khớp xoay + dời, nằm trong vải, đủ bộ, khe 1 mm (hình tròn tính chính xác), báo cả n trừ bộ lỗi và n khắt khe; kiểm tra input đúng cam kết của đề | |
| 09/12/2026 | scripts/draw_svg.py | Claude Code (Opus 5.5) | Sinh toàn bộ | Vẽ sơ đồ cắt (màu theo bộ, tô đỏ mảnh lỗi) và vẽ các loại mảnh của một bộ | |
| 09/12/2026 | scripts/gen_stress.py, tests/stress/ | Claude Code (Opus 5.5) | Sinh toàn bộ | Sinh 14 bộ test khó (hình tròn, 256 đỉnh, 30 loại/40 mảnh, L/T/U/sao, n = 0/1/2, khe đúng 1 mm, xoay chéo) và bộ ngẫu nhiên | |
| 09/12/2026 | tests/test_verifier.py | Claude Code (Opus 5.5) | Sinh toàn bộ | 34 test cho verifier, gồm ví dụ trong đề và lời giải dựng tay cho các ca stress | |
| 09/12/2026 | src/verifier.py, scripts/draw_svg.py, scripts/gen_stress.py, tests/test_verifier.py | Claude Code (Opus 5.5) | Sinh toàn bộ | Thêm type hint, docstring tiếng Việt và test ví dụ xoay R1 90° trong đề | |
| 09/12/2026 | spikes/s2_speed/ (gen_scene.py, bench_py.py, bench_rs.rs, README.md) | Claude Code (Opus 5.5) | Sinh toàn bộ | Thử nghiệm S2: so tốc độ kiểm tra va chạm giữa Python thuần, Numba và Rust | |
| 09/12/2026 | src/geometry.py | Claude Code (Opus 5.5) | Sinh toàn bộ | Xoay/dời từ đỉnh gốc, rút gọn đa giác chỉ phình ra ngoài, chia phần lồi (ear clipping + Hertel-Mehlhorn), nới phần lồi gap/2, đa giác ngoại tiếp hình tròn | |
| 09/12/2026 | src/nfp.py | Claude Code (Opus 5.5) | Sinh toàn bộ | Tổng Minkowski của 2 phần lồi (Numba): giao với đường thẳng ra khoảng cấm, hoặc tính độ sâu lấn | |
| 09/12/2026 | src/placer.py | Claude Code (Opus 5.5) | Sinh toàn bộ | Solver v0 BLF (quét X, Y thấp nhất, trượt trái/xuống, 4 góc + góc xiên), tìm nhị phân số bộ, cận trên n_ub; v1 thêm ghép cặp 180° và pha GLS co dải | |
| 09/12/2026 | src/gls.py | Claude Code (Opus 5.5) | Sinh toàn bộ | Guided Local Search kiểu sparrow: độ lấn theo cặp phần lồi, trọng số cặp, dời mảnh (mẫu toàn cục + cục bộ + tinh chỉnh) | |
| 09/12/2026 | src/timer.py, src/io_json.py | Claude Code (Opus 5.5) | Sinh toàn bộ | Đồng hồ hạn giờ; đọc đề, xuất placements (set_id, đỉnh gốc đã xoay/dời, tâm hình tròn) | |
| 09/12/2026 | solve.py | Claude Code (Opus 5.5) | Sinh toàn bộ | CLI giải một file: hạn ~95 s, tự kiểm tra bằng verifier (khe 1,0005 mm), bỏ bộ lỗi trước khi ghi | |
| 09/12/2026 | scripts/benchmark.py | Claude Code (Opus 5.5) | Sinh toàn bộ | Chạy solve.py song song trên file train, kiểm tra lại (khe 1 mm), ghi CSV từng dòng vào results/ | |
| 09/12/2026 | tests/test_solver.py | Claude Code (Opus 5.5) | Sinh toàn bộ | Test geometry (ví dụ đề, phần lồi phủ hình, khoảng nới), độ lấn GLS = 0 ⇒ khe ≥ 1,0005 mm, solver hợp lệ trên ví dụ và bộ stress | |
| 09/12/2026 | src/placer.py (_compress, _period, _tile_phase), solve.py (--tile-share), scripts/benchmark.py (--solver-args), tests/test_solver.py (TestTile) | Claude Code (Opus 5.5) | Sinh một phần | Phương án A – lặp khối: xếp chặt k bộ thành khối, nhân khối dọc tấm vải với chu kỳ nhỏ nhất, BLF lấp đuôi; lấy kết quả tốt hơn rồi chạy GLS tiếp | |
| 09/12/2026 | Script chạy benchmark trên Kaggle (run.py, make.sh, ngoài repo) | Claude Code (Opus 5.5) | Sinh toàn bộ | Đóng gói code + dữ liệu train thành dataset riêng tư, kernel CPU chạy benchmark.py 1000 file | |
| 10/12/2026 | scripts/benchmark.py (--list, --tsv), results/eval_files.txt | Claude Code (Opus 5.5) | Sinh toàn bộ | Chạy trên tập đánh giá cố định 40 file, ghi TSV và log từng đề | |
| 10/12/2026 | scripts/kaggle/ (run.py, make.sh, compare.py) | Claude Code (Opus 5.5) | Sinh toàn bộ | Đưa script Kaggle vào repo: đóng gói dataset riêng tư, kernel CPU chạy 1000 file, so sánh kết quả | |
| 10/12/2026 | src/placer.py, src/gls.py, solve.py | Claude Code (Opus 5.5) | Sinh toàn bộ | Sửa ca s07/s09, khởi động không lỗi khi thiếu cache Numba, GLS xem giờ ≤ 0,3 s/lần; cải tiến 1 rút gọn thô 0,5 mm (giữ), cải tiến 2 và 3 (đã bỏ vì không lời) | |
| 10/12/2026 | src/features.py, src/ml.py, scripts/make_features.py, scripts/train_target.py, models/target_lgbm*.json | Claude Code (Opus 5.5) | Sinh toàn bộ | Thành phần AI 1: LightGBM dự đoán số bộ n̂ từ đặc trưng đề để BLF nhắm mục tiêu; suy luận Python thuần, cờ --ml / --ml-oof | |
| 10/12/2026 | src/bounds.py, src/placer.py (portfolio), solve.py (--portfolio) | Claude Code (Opus 5.5) | Sinh toàn bộ | Cận trên đã chứng minh để dừng sớm; danh mục cấu hình BLF chạy lần lượt, giữ bố cục tốt nhất | |
| 11/12/2026 | .github/workflows/kaggle-bench.yml, scripts/kaggle/ci_push.sh, scripts/kaggle/queue.txt | Claude Code (Opus 5.5) | Sinh toàn bộ | GitHub Actions tự đẩy kernel Kaggle khi hàng đợi thay đổi | |
| 11/12/2026 | src/placer.py (tập góc MBR, a8, a12), solve.py (--no-gls) | Claude Code (Opus 5.5) | Sinh toàn bộ | Góc xoay theo hình chữ nhật bao nhỏ nhất (MBR) làm cấu hình portfolio; cờ tắt GLS | |
| 11/12/2026 | scripts/QUY_TRINH_DO.md, scripts/plot_compare.py, scripts/plot_layouts.py | Claude Code (Opus 5.5) | Sinh toàn bộ | Quy trình đo (val100 để lọc, Kaggle 1000 file để quyết định); hình so sánh số liệu và hình bố cục bắt buộc trong báo cáo | |
| 11/12/2026 | src/retry.py, scripts/retry_stats.py, solve.py (--retry, --trial-log) | Claude Code (Opus 5.5) | Sinh toàn bộ | Chính sách thử lại BLF không lặp trạng thái (nước đi M1–M5), ghi log từng lượt thử | |
| 11/12/2026 | src/retry.py (M6), src/retry_ai.py, scripts/train_retry.py, models/retry_ai*.json | Claude Code (Opus 5.5) | Sinh toàn bộ | Thành phần AI 2: LightGBM chọn nước thử lại (nhãn placed_frac); nước M6 đổi tập góc theo loại mảnh | Huy (chọn nhãn placed_frac) |
| 12/12/2026 | src/placer.py, solve.py (--goc-mbr, --gls-gan, --gls-gan-du, --gls-gan-nguon) | Claude Code (Opus 5.5) | Sinh toàn bộ | Phương án mới: MBR chỉ khi lệch trục ≤ 8°, GLS co bản sửa tốt nhất ở 25 s cuối; gộp M6; sửa lố giờ trong _bl_scan | Huy (chốt ngưỡng 8°) |
| 13/12/2026 | src/placer.py (log GLS), scripts/kaggle/run.py (--luu-luot) | Claude Code (Opus 5.5) | Sinh toàn bộ | Ghi dữ liệu từng lượt BLF và GLS khi chạy trên Kaggle để huấn luyện AI | Huy (duyệt hướng) |
| 13/12/2026 | src/gls.py (dừng giữa vòng khi hết giờ), src/placer.py (gls_p, _co_nhieu), solve.py (--gls-sua-co) | Claude Code (Opus 5.5) | Sinh toàn bộ | Phương án A – thành phần AI 3: hồi quy logistic gls_p (AUC 0,930 trên 746 lượt GLS) xếp thứ tự co nhiều bản sửa | Huy (duyệt hướng) |
| 13/12/2026 | src/placer.py (q_blf, toc_do_blf, blf_phase(chuyen)), solve.py (--gls-chuyen) | Claude Code (Opus 5.5) | Sinh toàn bộ | Bước 3 – thành phần AI 4: hồi quy logistic q_blf (AUC 0,929 trên 21 954 lượt BLF) để AI chọn lúc chuyển BLF → GLS theo từng đề; ngưỡng chọn bằng kiểm định chéo | Huy (duyệt hướng) |
| 13/12/2026 | tests/test_pa_moi.py (TestPhuongAnA, TestBuoc3) | Claude Code (Opus 5.5) | Sinh toàn bộ | 8 test cho phương án A và bước 3 | |
| 13/12/2026 | results/stress_pa_*, results/stress_b3_* | Claude Code cloud (Sonnet 5.5) | Sinh toàn bộ | Chạy stress 14 đề trên cloud cho phương án A và bước 3, viết báo cáo số đo | |
| 13/12/2026 | TONG_HOP_BAN_TIEM_NANG.md, phân tích dữ liệu kaggle_kq/ai_gls/ (ngoài repo) | Claude Code (Opus 5.5) | Tài liệu | Tổng hợp cơ chế, số liệu Kaggle, các phương án AI; phân tích dữ liệu GLS/BLF và mô phỏng luật chuyển | |
| 14/12/2026 | `src/song_song.py`, `scripts/benchmark.py` (`--shard`, `--resume`), `solve.py` (`--luong`), `tests/test_song_song.py` | Antigravity | Sinh toàn bộ | Chạy nhiều tiến trình BLF+GLS song song theo đề (`--luong`) chia sẻ sàn tốt nhất; chia shard & chạy tiếp trên Kaggle | |
| 14–15/12/2026 | `solver_cpp/` (`src/*.cpp`, `src/*.hpp`, `src/ml_trees.inc`, `ml/`, `tools/`, `build.sh`) | Claude Code (Opus 5.5) (nhánh `mihu`), Antigravity (tích hợp) | Sinh toàn bộ | Tích hợp solver C++ (`nest`: khối tuần hoàn, ghép cặp keyhole, GLS kiểu sparrow, LightGBM prior góc xoay & chọn cấu hình xuất trong `src/ml_trees.inc`) cùng giới hạn `--max-tilt` / `--max-tilt-strict` (`--goc-mbr duoi8`) và biên `kGap = 1,00055 mm` | |
| 15/12/2026 | `src/ghep_cpp.py`, `solve.py` (`--cpp`), `tests/test_ghep_cpp.py` | Antigravity | Sinh toàn bộ | Điều phối ghép `(N-1)` luồng C++ + `1` tiến trình Python (`--cpp ghep`) hoặc chỉ C++ (`--cpp chi`), tự lùi về Python nếu thiếu binary; cùng đi qua verifier `SAFE_GAP = 1,0005 mm` | |
| 16/12/2026 | `solver_cpp/src/main.cpp` (`--floor-file`), `src/ghep_cpp.py`, `solve.py` (`--py-min-ub`), `tests/test_ghep_cpp.py` | Antigravity | Sinh toàn bộ | Phân bổ CPU động theo `n_ub` (`n_ub < 16` dồn toàn bộ nhân cho C++) và đồng bộ hai chiều `floor.txt` theo thời gian thực giữa C++ (`nest`) và Python (`_ChungCppPy`) | |
| 16/12/2026 | `AI_USAGE.md`, `PROGRESS.md`, `TONG_HOP_BAN_TIEM_NANG.md`, `ho-so-vong-loai-nhap.md` | Antigravity | Tài liệu | Cập nhật khai báo `solver_cpp/` + LightGBM, tiến độ và số liệu 1000 đề (`iu-luong3`, `iu-ghep2`, `iu-ghep4`) vào hồ sơ & tài liệu nhóm | |
| 16/12/2026 | Nhánh `kich-ban-3`: `solver_cpp/src/{pairs.cpp,search.hpp,search.cpp,main.cpp,tiling.cpp,shape.hpp,shape.cpp,layout.hpp,output.cpp}`, `src/{placer.py,ghep_cpp.py}`, `solve.py`, `tests/` | Antigravity | Sinh toàn bộ | Triển khai Kịch bản 3 chuẩn 8° (`--goc-mbr duoi8`): ghép cặp cạnh vát/đa-filler/MBR an toàn `≤ 8°`, kẹp góc về `8°` cho mảnh lệch `(8°, 16°]` (cả C++ & Python), vá rò góc `swap_large`, cân bằng Stage A/B `50/50` (`tile_mm = 800`, `2+2` trên 4 luồng, Halving chỉ bật từ `≥ 6` luồng), Knapsack phối 2 khối tuần hoàn, Adaptive Tail (`92%`/`97%`) + Tail Window Compaction, phân bổ động `4/4` C++ hiệu chỉnh theo 1.000 đề `iu-tn4` (`n_ub ≥ 28`, `aspect ≥ 2,8`, `≥ 18` mảnh/bộ), nới `115 s` và biên `1,00015 / 1,0001 mm` | |
| 16–17/12/2026 | Nhánh `thang-mihu-8luong`: `solver_cpp/{build.sh,ml/harness.cpp,src/{geom.hpp,shape.hpp,shape.cpp,layout.hpp,layout.cpp,proxy.cpp,output.cpp,pairs.hpp,pairs.cpp,tiling.hpp,search.hpp,search.cpp,main.cpp}}`, `src/ghep_cpp.py`, `solve.py`, `tests/test_ghep_cpp.py` | Antigravity | Sinh toàn bộ | Đợt 1 + Đợt 2 tối ưu 8 luồng (hỗ trợ đủ cả `--goc-mbr duoi8` lẫn `--goc-mbr tatca`): tăng tốc lõi C++ đạt **`1,33×`** số nước đi/giây nhờ Zero-Copy `Placed` + `AxisTemplate[4]` gọn L1, SIMD float `proxy.cpp`, `seg_seg_dist2_lt` không phép chia, `w_flat` L1, `-flto`; tối ưu 8 luồng (Multi-seed Top-K Stage A `5` ghép + `3` đơn trên 3 cỡ khối tốt nhất, Stage B `4+4` tập trung vào khối thắng + sửa `swap_large` xoay bội 90° giữ `bad8 = 0`, kẹp góc MBR cho cặp ghép `duoi8`, lazy `warmup()` & biên dự phòng `1,5..3,5 s` trong `solve.py`) | |
| 17–18/12/2026 | `solve.py` (fix `--luong` trên Windows), `results/pc_8t_duoi8.{csv,tsv}` | Antigravity | Sinh một phần | Sửa `solve.py` giữ đúng `--luong 8` cho lõi C++ trên Windows khi không có `fork`; chạy benchmark trọn bộ 1.000 đề `thang-mihu-8luong` đạt **18.953 bộ** (81,82% vải, 0 lỗi, `bad8 = 0`) | |
| 18/12/2026 | `web/` (`server.py`, `config.py`, `jobs.py`, `analyze.py`, `inputs.py`, `khe.py`, `static/`, `README.md`) | Claude Code (Opus 5.5) | Sinh toàn bộ | Web demo solver: chọn 3 phiên bản (mạnh nhất 8 luồng / 1 luồng xoay tự do / 1 luồng ≤ 8°), đề mẫu + tải đề mới, hình xếp PNG/SVG + JSON đúng định dạng đề, bảng phân tích và lịch sử chạy, khe tùy chỉnh bằng cách phình mảnh (khe − 1)/2 rồi trả về mảnh gốc; thêm phiên bản/tham số chỉ cần sửa `config.py` | |
| 18/12/2026 | `web/chia_se.sh`, `web/server.py`, `web/jobs.py` | Claude Code (Opus 5.5) | Sinh toàn bộ | Chia sẻ demo qua Internet: Cloudflare quick tunnel, mật khẩu HTTP Basic, giới hạn hàng đợi (429), ẩn đường dẫn máy trong log | |
| 18/12/2026 | `web/static/` (`index.html`, `style.css`, `app.js`) | Claude Code (Opus 5.5) | Sinh toàn bộ | Cột thiết lập bên trái cuộn độc lập, nút Chạy luôn ở đáy cột, bóng mờ báo còn nội dung, thanh tiêu đề cố định | |
| 18/12/2026 | Nhánh `thang-spoon-v2-8luong` → chốt `main`: `solver_cpp/src/{shape.hpp,shape.cpp,pairs.hpp,pairs.cpp,layout.hpp,layout.cpp,proxy.cpp,search.hpp,search.cpp,tiling.hpp,tiling.cpp,main.cpp}`, `AI_USAGE.md`, `PROGRESS.md` | Antigravity | Sinh một phần | Hợp nhất trọn gói **SPOON v2** (`add_spoon_stacks`, `slab_envelope` tương thích Zero-Copy, lịch 8 luồng `6 paired/spoon + 2 single` với 3 full-stack + 3 nimble `≤ 6`, 75/25 expand polish) + tối ưu vòng lặp nóng (quét AABB phẳng `float bx0_/by0_/bx1_/by1_`, trọng số GLS thưa `w_adj_`/`row_w_` L1, `current_cost` `O(deg)`, `squeeze` 32 bin, `disrupt_hotspot`) + cài răng lược `T + rot180(T)` / `abut_offset` / `target_tiles(n+1)` vào nền Zero-Copy 8 luồng; kiểm định 14/14 stress test, A/B 24 đề × 25 s (`+5` bộ, `0` lỗi, `bad8 = 0`), và 80 đề đầu benchmark 1.000 đề (`+8` bộ `8/72/0` vs `pc_8t_duoi8`, `0` lỗi, `bad8 = 0`); gộp cùng `web/` chốt làm nhánh chính `main` | |
| 18/12/2026 | `web/static/thuat-toan.js`, `web/static/thuat-toan/` (`noi-dung.json`, 9 hình PNG), `web/static/index.html`, `style.css` | Claude Code (Opus 5.5) | Sinh toàn bộ | Tab "Thuật toán" trình chiếu 10 trang thuật toán đã chốt khi thuyết trình; hình vẽ từ lần chạy thật lõi C++ (đề `set_000012`, `set_000450`) bằng script ngoài repo; chuyển trang bằng phím/bút trình chiếu, toàn màn hình, nút chạy thử đúng đề đang trình bày | |
| 18/12/2026 | `web/static/hoat-canh.js`, `web/static/thuat-toan/hoat-canh.json`, `thuat-toan.js`, `style.css` | Claude Code (Opus 5.5) | Sinh toàn bộ | Hoạt cảnh SVG cho 8 trang (tổng quan, tiền xử lý, ghép cặp, SPOON v2, ép-tách GLS, khối tuần hoàn, lắp ghép knapsack, dòng thời gian 8 luồng), dữ liệu xuất từ lần chạy thật; dừng/xem lại (K/R), đổi tốc độ, chế độ hình tĩnh, tôn trọng "giảm chuyển động" | |
| 19/12/2026 | `results/pc_8t_spoon2_duoi8.{csv,tsv}`, `PROGRESS.md`, `AI_USAGE.md` | Antigravity | Tài liệu | Hoàn tất & kiểm định benchmark 1.000 đề nhánh `thang-spoon-v2-8luong` (**19.087 bộ**, `82,40%` vải, `86,18%` cận khe, `0` lỗi, `bad8 = 0`, `+134` bộ so với `pc_8t_duoi8`), đối chiếu các mốc chuẩn và cập nhật tài liệu nhóm | |
| 19/12/2026 | `web/config.py`, `web/jobs.py`, `web/server.py`, `web/static/` (`index.html`, `app.js`, `thuat-toan.js`, `style.css`), `web/README.md` | Claude Code (Opus 5.5) | Sinh toàn bộ | Web demo thêm phiên bản 4 "SPOON v2 của mihu" (chạy `solve.py` nhánh `mihu` qua worktree `../mihu-spoon-v2`, 4 luồng, ≤ 8°, tự ẩn khi máy thiếu nhánh), cờ log khai theo từng phiên bản (`co_log`); tab "Hướng dẫn" sử dụng web demo; sửa số liệu bản chốt trên web thành 19,087 bộ/đề | |
| 19/12/2026 | `web/static/` (`index.html`, `style.css`, `app.js`, `thuat-toan.js`), `web/config.py`, `web/server.py`, `web/README.md` | Claude Code (Opus 5.5) | Sinh toàn bộ | Làm lại tab "Hướng dẫn" cho dễ nhìn: sơ đồ màn hình tô sáng theo từng bước, thẻ phiên bản, 4 ô số kết quả, mẹo có biểu tượng, phím tắt trình chiếu, hỏi đáp gập/mở; thêm trường `tom_tat` cho phiên bản | |
| 19/12/2026 | `web/static/hoat-canh.js`, `thuat-toan.js`, `style.css`, `thuat-toan/noi-dung.json`, `thuat-toan/tien_hoa_1000_de.png`, `web/README.md` | Claude Code (Opus 5.5) | Sinh toàn bộ | Cập nhật số liệu bản chốt 19,087 bộ/đề lên tab Thuật toán (trang 9–10, tính lại từ `results/pc_8t_spoon2_duoi8.csv`); hoạt cảnh tiến hóa 14 mốc dạng biểu đồ chấm; thay ảnh tiến hóa bằng bản mới của hồ sơ | |

## Phần do đội tự viết hoàn toàn

- (liệt kê ở đây)

## Cam kết

Mọi phần code do AI sinh đều đã được thành viên trong đội đọc, chạy thử và kiểm tra bằng verifier trước khi đưa vào sản phẩm.
