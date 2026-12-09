# Khai báo sử dụng công cụ AI

Theo Thể lệ IT Hackathon 2026 (Điều 10 và 32), đội phải khai báo đầy đủ việc dùng công cụ AI. Nếu không khai báo hoặc khai báo sai, đội có thể bị trừ tới 30 điểm hoặc bị truất quyền thi.

Mỗi khi dùng AI để sinh code, viết tài liệu hoặc phân tích, hãy thêm một dòng vào bảng bên dưới.

## Công cụ AI đã dùng

| Công cụ | Phiên bản / mô hình | Mục đích chính |
|---|---|---|
| Claude (Anthropic) | | Lên kế hoạch, sinh code, giải thích đề |
| Gemini (Google) | | Phân tích EDA |
| Claude Code (Anthropic) | Claude Opus 5.5 | Sinh code công cụ kiểm tra: verifier, vẽ SVG, sinh test khó |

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
| | src/io_json.py | | | | |
| | src/geometry.py | | | | |
| | scripts/benchmark.py | | | | |
| | solve.py | | | | |

## Phần do đội tự viết hoàn toàn

- (liệt kê ở đây)

## Cam kết

Mọi phần code do AI sinh đều đã được thành viên trong đội đọc, chạy thử và kiểm tra bằng verifier trước khi đưa vào sản phẩm.
