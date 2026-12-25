# Khai báo sử dụng công cụ AI

Theo Thể lệ IT Hackathon 2026 (Điều 10 và 32), đội phải khai báo đầy đủ việc dùng công cụ AI. Nếu không khai báo hoặc khai báo sai, đội có thể bị trừ tới 30 điểm hoặc bị truất quyền thi.

Mỗi khi dùng AI để sinh code, viết tài liệu hoặc phân tích, hãy thêm một dòng vào bảng bên dưới.

## Công cụ AI đã dùng

| Công cụ | Phiên bản / mô hình | Mục đích chính |
|---|---|---|
| Claude (Anthropic) | | Lên kế hoạch, sinh code, giải thích đề |
| Gemini (Google) | | Phân tích EDA |
| Claude Code (Anthropic) | Claude Opus 5.5 | Sinh code công cụ kiểm tra và lõi solver C++ (`solver_cpp/`) |
| Claude Code (Anthropic) | Claude Sonnet 5.5 | Phát triển chế độ MR2 (`--sets`), công cụ MR2, benchmark và báo cáo |
| Antigravity (Google) | Gemini Neon (XHigh) | Điều phối đa agent, kiểm duyệt độc lập, dựng benchmark PPJ-Bench v1, sửa 5 điểm nghẽn, hoàn thiện & tích hợp Wave 1 |
| Claude Code (Anthropic) | Claude Opus 5.6 | Phối hợp song song Wave 1 (lõi C++ `solver_cpp`, quy tắc & lập kế hoạch PPJ, CAD AAMA/CNC/ERP) |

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
| 09/12/2026 | solver_cpp/src/ (toàn bộ solver C++), solver_cpp/tools/ (checker.py, viz.py, bench.py, gen_stress.py), solver_cpp/README.md | Claude Code (Opus 5.5) | Sinh toàn bộ | Solver strip packing + GLS kiểu sparrow, ghép khối + knapsack, kiểm tra cuối trên hình gốc, checker độc lập và tài liệu | |
| 09–10/12/2026 | solver_cpp/src/ (layout, search, shape, features, learned, tiling, pairs, main), solver_cpp/ml/ | Claude Code (Opus 5.5) | Sinh toàn bộ | Tăng tốc GLS, prior góc xoay LightGBM, khối tuần hoàn, ghép đôi keyhole, knapsack hỗn hợp | |
| 11–14/12/2026 | solver_cpp/src/ (pairs, tiling, layout, search, main), solver_cpp/ml/kaggle/, solver_cpp/EXPERIMENTS.md | Claude Code (Opus 5.5) | Sinh toàn bộ | Gộp nhóm, cắt chu kỳ ít thò, 24 pole, pool 20 + noimp 100 kiểu sparrow, pipeline Kaggle 1000 đề và nhật ký thí nghiệm | |
| 15/12/2026 | solver_cpp/src/main.cpp, shape.*, search.*, solver_cpp/tools/ (bench_mr2, mr2_table, mr2_stock, mr2_multi, mr2_defects), docs/mr2/demo.html | Claude Code (Sonnet 5.5) | Sinh toàn bộ | Chế độ MR2 `--sets N`, `--grain`, `--block`, cầu nối đề gốc, bảng L(N), kho khúc tồn, đa size, vải lỗi và trang demo | |
| 16/12/2026 | solver_cpp/tools/ (mr2_cutplan, mr2_quote, mr2_knife, mr2_predict, mr2_compose, mr2_ab_compose, mr2_split.json), results/mr2/, solver_cpp/EXPERIMENTS.md | Claude Code (Sonnet 5.5) | Sinh toàn bộ | Công cụ kế hoạch/đường dao/dự đoán ML, chạy 1000 đề N=5/10/20, A/B `fine`, đính chính T3, so sánh sparrow và chia dữ liệu cố định | |
| 17/12/2026 | solver_cpp/src/ (main, output, shape, layout, search, pairs), solver_cpp/build.sh, solver_cpp/tools/ (mr2_run, mr2_multi, mr2_defects, mr2_predict), tests/test_mr2.py, docs/mr2/README.md, solver_cpp/EXPERIMENTS.md | Antigravity (Gemini) | Sinh một phần | Sửa lỗi `--report` khi n=0, sửa lỗi bỏ phí 60% thời gian & tách cặp Stage 2, xuất `piece_ref`/`rotation`/`x`/`y` + bảo vệ cạnh song song web checker, tối ưu `poly_poly` & ghép cặp hốc lõm, tinh chỉnh bước co mịn MR2 (A/B 80 cặp: −2,09%, thắng 71/74), tích hợp công cụ đa size/vải lỗi/dự đoán thuần NumPy và bộ test tự động | |
| 22/12/2026 | giac_so_do/benchmarks/ppj_v1/*, giac_so_do/tests/test_ppj_bench.py | Antigravity (Gemini Neon XHigh) | Sinh toàn bộ | Dựng bộ benchmark chuẩn doanh nghiệp PPJ-Bench v1 (12 mã Core / 60 mã Full, 7 ESICUP SOTA, 12 PO xuất khẩu) kèm kiểm định SHA-256 và công cụ so sánh trước/sau | |
| 22/12/2026 | solver_cpp/src/{main,pairs,search,shape}.{hpp,cpp}, giac_so_do/giac/{ke_hoach,vong_lap,quy_tac}.py, giac_so_do/tests/test_{quy_tac,toi_uu}.py | Antigravity (Gemini Neon XHigh) | Sinh một phần | Phân tích và sửa 5 điểm nghẽn từ PPJ-Bench v1 (nghiêng canh sợi, vải 1 chiều, cùng chiều áo song song, ghép cặp hốc lõm, CP-SAT marker-slot PO lớn 8–10 size), nâng từ 318/333 lên 333/333 PASS verifier.py | |
| 23/12/2026 | solver_cpp/src/{shape,layout,pairs,search,output,main}.{hpp,cpp}, giac_so_do/giac/*, giac_so_do/web/*, giac_so_do/tests/test_{ppj_wave1,cad_cnc_wave1}.py | Claude Code (Opus 5.6) + Antigravity (Gemini Neon XHigh) | Sinh một phần | Hoàn tất & tích hợp Wave 1 đa nhánh (C1: góc riêng allowed_angles/--piece-rules, lồng hốc lõm, contact LBF, density squeeze, đảo chiều Y + ablation; C2: goc_chi_tiet, phân nhóm độ co Denim, chia đơn đa khổ cuộn & lô màu CP-SAT, kiểm vector vùng lỗi & canh sọc; C3: CAD V/T-notch, mở đôi fold-line, ma_vai, .rul, tự sửa tự cắt phình ngoài, tối ưu CNC NN+2-opt & ISO .cut, Pre-Costing <60s, Shadow Mode & Web API/UI); 205/205 unittest + E2E + 285/285 PPJ-Bench v1 PASS | |
| 23/12/2026 | solver_cpp/src/{shape,layout,main,output,pairs,search}.{hpp,cpp}, giac_so_do/giac/{cache,giac,quy_tac,rap_mau,vong_lap,xuat}.py, giac_so_do/web/*, giac_so_do/tests/test_wave2.py | Claude Code (Opus 5.6) + Antigravity (Gemini Neon High) | Sinh một phần | Hoàn tất & tích hợp Wave 2 + 2.1: native C++ né vùng lỗi vải (defects/--defects) & canh sọc/caro (pattern_repeat/match_group khớp đẳng thức tọa độ), 2-pass compact + Tail Re-Seat (tự tắt khi avg_fill < 0,65), target-aware ruin_recreate, đồng bộ đa mã vải CHINH/LOT/KEO, snap lưới sọc, overlay đường bay CNC, UI đa mã vải & nút 1-click Demo sọc+lỗi; 27/27 test_wave2 (5/5 E2E) + 11/11 test_web_erp + 144/144 PPJ-Core PASS | |
| 23/12/2026 | giac_so_do/web/static/{style.css,index.html,app.js} | Antigravity (Gemini Neon High) + ui-ux-pro-max skill | Sinh một phần | Thiết kế lại giao diện Web Demo chuẩn Swiss Industrial CAD (`#0f172a`/`#1d4ed8`/`#047857` WCAG AA+, 100% offline không CDN, `tabular-nums`, sticky sidebar + card 05, focus trap & phím `Escape`); QA trình duyệt thật `1440×900` & `375×812` PASS | |
| 23/12/2026 | solver_cpp/src/main.cpp, giac_so_do/giac/{cau_hinh,quy_tac,giac,cache,erp,kiem_tra,xuat,phan_tich}.py, giac_so_do/web/*, giac_so_do/tests/test_wave3_{core,web}.py | Claude Code (Opus 5.6) + Antigravity (Gemini Neon High) | Sinh một phần | Hoàn tất & tích hợp Wave 3 Trục 1+2: C++ `--init` (`SS-Optimiser` re-compaction + guard `fits`), 6 chế độ canh sợi ShapeShifter (`bon_chieu`, `tu_do`, nghiêng độc lập), `phan_tich.py` thuần vector (`Splice Marks`, `Y-band`, `Pin/Renest`, `nen_chat_so_do`), Pareto 3 mục tiêu, API `/api/{pin-renest,optimize-marker,pareto}` & UI tương tác; kiểm toán vá 4 điểm, `255/255` unittest + `14/14` stress + QA trình duyệt thật (`SS-Opt` rút ngắn `13,6 mm`) PASS | |
| 23–24/12/2026 | solver_cpp/src/{shape,layout,output,search,main}.{hpp,cpp}, giac_so_do/tests/test_web_erp.py | Claude Code (Opus 5.6) + Antigravity (Gemini Neon High) | Sinh một phần | Hoàn tất & tích hợp Wave 4 tối ưu hiệu suất vải: ma trận trọng số GLS phẳng `N<=512` (fallback map cho `N>512`/defects), `eval()` coll-first + guard `i>=0`, `bound_r=1e100`, tổ hợp `CORE` (`FLIP3` lật 180° trước `refine`, `SEAT` `reseat_tail` 1-pass rập lõm, `SHARE1` `SharedStrip` mutex `margin=0,2%` + `sync_phases`), revert các ý lỗ qua ablation; kiểm toán `PASS`, ASan/UBSan `6/6`, `15/15` stress+train, `255/255` unittest, `333/333` PPJ-Bench v1 đỉnh mới (`+13,0%` `evals/s`, vải 1 chiều `-122,8 m` / `-7,14 tr` trên 12 PO) | |
| 24/12/2026 | giac_so_do/web/*, giac_so_do/benchmarks/ppj_v1/so_sanh.py, giac_so_do/README.md, giac_so_do/scripts/chay_demo.sh, giac_so_do/docs/{KICH_BAN_DEMO_3PHUT.md,slide_chung_ket.html}, giac_so_do/tests/test_wave5_prod.py | Claude Code (Opus 5.6) + Antigravity (Gemini Neon High) | Sinh một phần | Hoàn tất & tích hợp Wave 5 (Kit Chung kết 25/12): vá 3 lỗi CSS QA, thêm `/api/export-report` xuất báo cáo A4/PDF offline (SVG nhúng + KPI/Shadow/Pareto/Splice/Y-band + SHA-256), fallback SVG thuần Python cho `so_sanh.py`, mục 5.5 `README.md`, `chay_demo.sh`, kịch bản demo 3 phút, bộ slide 12 trang Swiss CAD 100% offline, `test_wave5_prod.py` (20 test); ablation 5 ý `w5a` C++ không vượt nhiễu nên revert sạch về Wave 4; vá 4 điểm Auditor, `275/275` unittest + `12/12` giấy phép + QA Web UI & Slide 12 trang PASS | |
| 24/12/2026 | solver_cpp/src/main.cpp | Claude Code (Opus 5.6) + Antigravity (Gemini Neon High) | Sinh một phần | Hoàn tất & tích hợp Wave 6 chạy lâu `4s→60s`: thêm Stage 3 `exact_compress()` (`simplify_frac=0.0`, `>=10s`, bù góc `theta0` qua `move_to`) + 4 bản vá Auditor (`used_stage3`, `s2_frac` theo `stage1_frac`, kiểm `Lorig`, ngưỡng `1e-9`); ablation & revert sạch 3 ý `w6a` (`search.cpp`) và `stage1_frac=0.25`/`make_pairs 1.5s`/`max_parts=3`; kiểm chứng `0` warning, `8/8` ASan/UBSan, `15/15` stress+train, `275/275` unittest, `full25 3s -0.006 pp`, `0` lỗi verifier (`trousers/nghieng_2 60s 90,31%`, `DN03 60s 91,28%`, `DN02 30s` 4-seed `+1,02 pp`) | |
| 25/12/2026 | giac_so_do/docs/{slide_chung_ket.html,KICH_BAN_DEMO_3PHUT.md}, giac_so_do/README.md, PROGRESS.md, AI_USAGE.md | Claude Code (Opus 5.6) | Tài liệu | Đối chiếu lại số liệu và sửa hai chỗ sai: mốc ESICUP lấy theo Sparrow (arXiv 2509.13329, Bảng 2; khoảng cách thật 0,4–4,0 điểm), và tiết kiệm 12 PO không còn cộng bốn chế độ của cùng 12 đơn (chỉ vải 1 chiều -7,14 tr vượt sai số đo) | |
| | src/io_json.py | | | | |
| | src/geometry.py | | | | |
| | scripts/benchmark.py | | | | |
| | solve.py | | | | |

## Phần do đội tự viết hoàn toàn

- (liệt kê ở đây)

## Cam kết

Mọi phần code do AI sinh đều đã được thành viên trong đội đọc, chạy thử và kiểm tra bằng verifier trước khi đưa vào sản phẩm.
