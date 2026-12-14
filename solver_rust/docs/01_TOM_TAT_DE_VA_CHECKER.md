# 01 — Tóm tắt đề bài, web checker và những việc phải làm

> Nguồn: đọc trực tiếp https://it-hackathon-2026.vercel.app (7 slide "Quy tắc", 7 bước "Thao tác", thử nộp bài thật, đọc mã `index-DDIBCydP.js` và `layoutAnalysis.worker-*.js`) + HANDOFF.md + báo cáo EDA. Ngày đọc: 09/12/2026.

## 1. Bài toán trong 5 dòng
- Tấm vải **L × W = 6000 × 1500 mm** (nếu input thiếu L/W thì web mặc định 6000×1500; khe `g` mặc định 1).
- Input là danh sách loại mảnh `{id, quantity, vertices}` (đa giác đơn, ngược chiều kim đồng hồ) hoặc hình tròn (`radius` nguyên ≥ 1, `x0`,`y0` tuỳ chọn, hoặc `shape:"circle"`). Một **bộ** = đúng `quantity` mảnh của mỗi loại.
- Đặt được **n bộ hoàn chỉnh**, càng nhiều càng tốt. Xoay góc bất kỳ trong [0°, 360°), **không lật gương**.
- Mọi mảnh nằm trong vải (chạm mép được); mọi cặp mảnh, kể cả cùng bộ, cách nhau **≥ 1 mm**.
- Điểm: WA = L·W − n·A_bộ (nhỏ hơn là tốt hơn). Bằng nhau trong 0,01 mm² thì so thời gian. Quá 2 phút hoặc sai hình học thì bị tính WA = L·W.

## 2. Những gì web checker thực sự làm (đã kiểm bằng mã + nộp thử)

| Hạng mục | Hành vi thật | Hệ quả cho đội |
|---|---|---|
| Hệ toạ độ | Gốc ở góc dưới trái, X sang phải, Y lên | — |
| Quy ước `rotation,x,y` | Ô đặt là hình vuông cạnh 2R, tâm tại trọng tâm G (tâm diện tích); `(x,y)` = góc dưới trái ô; xoay ngược kim đồng hồ quanh G. Đỉnh = `(x+R, y+R) + Rot(θ)(v − G)` | Phải dùng **trọng tâm diện tích** (công thức shoelace), không dùng trung bình đỉnh |
| Nạp output bằng `vertices` | Chỉ nhận ra góc **0/90/180/270** (sai số 1e-5). Góc khác mà chỉ có `vertices` thì nạp lỗi | Luôn xuất **cả** `vertices` **và** `rotation,x,y` |
| `piece_id` | Web **tự sinh** dạng `"A1","A2"` (mã hiển thị + số thứ tự). Khi nạp, web nhận: đúng `id`, hoặc `label`, hoặc `mã hiển thị + chữ số`. Mã hiển thị được gán **theo vị trí** (A, B, C…) chứ không theo id | ⚠️ Mâu thuẫn với HANDOFF ("id gốc"). **Phải thử cả 2 dạng trên web** và hỏi BTC định dạng chính thức |
| `set_id` | Số nguyên ≥ 0 (web tự đánh từ 1) | Không cần liên tục |
| Kiểm tra khe | Đa giác–đa giác: có giao nhau thì sai; ngược lại, khoảng cách đỉnh–cạnh nhỏ nhất + 1e-10 < (g − 1e-6) thì sai. Toạ độ **nguyên** thì dùng BigInt chính xác tuyệt đối; toạ độ thực thì dùng float64 | Biên an toàn 1e-4 mm là đủ, 5e-4 thì thoải mái |
| Hình tròn | Kiểm tra **giải tích**: khoảng cách tâm → đa giác ≥ r + g; xuất `center:[cx,cy]` | Handoff ghi "tròn = đa giác 128 cạnh" chỉ đúng cho phần vẽ. Checker dùng hình tròn thật |
| Biên vải | Hộp bao của mảnh nằm trong [0,L]×[0,W] với dung sai 1e-6 | Kiểm tra biên trên đỉnh gốc, không nới |
| Bộ thiếu/thừa | `INCOMPLETE_KIT` nếu mỗi `set_id` không đúng chính xác số lượng mỗi loại | — |
| Hình phạt | **Một lỗi bất kỳ ⇒ `valid:false, n:0`, vải thừa 100%** (đã nộp thử và xác nhận) | Không bao giờ xuất nghiệm chưa qua verifier. Lùi về n−1 |
| Mã lỗi | OUT_OF_SHEET, GAP_VIOLATION, INCOMPLETE_KIT, NOT_SIMPLE, BAD_ROTATION, NON_INTEGER, UNKNOWN_PIECE, INSUFFICIENT_FABRIC (lỗi riêng của chế độ mô phỏng cắt trên web) | Port đủ các mã này sang checker cục bộ |
| **Giới hạn web** | `MAX_PLACED_PIECES = 400` | ⚠️ Nghiệm thật có 300–1.400 mảnh, **web không nạp nổi**. Chỉ dùng web cho test nhỏ; checker cục bộ (port từ JS) là bắt buộc |
| Auto-layout có sẵn | Web có thuật toán MaxRects (best-short-side-fit) với góc 0/90/180/270 trên hộp bao | Đây là mức sàn mà BTC tự viết. Đội phải vượt xa mức này |

**5 mẫu trên web khác train:** `set_0001` có **20 loại** mảnh (train tối đa 16). `set_0002`, `set_0004` toàn đa giác 4–8 đỉnh kiểu hình chữ nhật/hình thang, không phải rập quần. ⇒ Test ẩn gần như chắc chắn đa dạng hơn train. **Không được tinh chỉnh quá khớp vào rập quần.**

## 3. Thể lệ & mốc thời gian (từ EDA)
- 20/12 23:59: nộp Proposal vòng loại (B1–B6; **B3 = kết quả sơ khởi**, nên có benchmark 1.000 file + hình SVG).
- 26/12 09:00 → 27/12 11:00: chung kết 24h, phải **kế thừa** sản phẩm vòng loại, commit ít nhất 2 giờ/lần, repo cấp quyền đọc cho BTC.
- Code viết trước chỉ được dùng nếu **public trước 26/12** và khai báo. Phần code này không được tính điểm sáng tạo của 24h.
- Khai báo AI sai hoặc thiếu: trừ tới 30 điểm hoặc bị loại. License nên là MIT/Apache/BSD, tránh GPL/AGPL trong lõi.
- Thang BGK 100 điểm: Kỹ thuật & AI 25 (ưu tiên 1 khi hoà), Sáng tạo 20 (ưu tiên 2), Khả thi 20, Demo 15, Thuyết trình 10, AI có trách nhiệm 10 (ưu tiên 3).

## 4. Danh sách việc cần làm (tổng hợp)
1. **Checker cục bộ y như web**: trích hàm `Yn` cùng các phụ thuộc (`re`, `sn`, `Yt`, `ln`, `cn`, `Wn`, `kt`, `rs`, `is`) thành `checker/web_checker.mjs` chạy bằng Node; viết test đối chiếu với web trên các bài ≤ 400 mảnh.
2. **Chốt định dạng output**: thử nộp `piece_id` dạng `"A"` và `"A1"`, có/không `vertices`, `set_id` bắt đầu 0, xem web nhận dạng nào; gửi câu hỏi cho BTC.
3. **Bộ sinh dữ liệu giả lập test ẩn**: hình tròn, chữ nhật, L/T/sao lõm, 256 đỉnh, 30 loại, mảnh rất to (n = 0/1/2).
4. **Solver** (xem file 02): cận trên chặt, khởi tạo nhanh, tối ưu n→n+1, có cơ chế anytime và chốt thời gian.
5. **Thành phần AI** có số liệu trước/sau.
6. **Benchmark** đủ 1.000 file và bộ giả lập; viewer SVG; đưa vào mục B3 Proposal.
7. **Repo public trước 26/12**, có AI_USAGE.md, LICENSE, kiến trúc mô-đun để mở rộng trong 24h.

## 5. Câu hỏi gửi BTC (càng sớm càng tốt)
1. `piece_id` chính thức là `id` gốc hay `id + số thứ tự` (như web sinh)? Có bắt buộc `vertices` không, hay `rotation/x/y` cũng được?
2. Một lỗi khe: tính n = 0 (như web) hay chỉ trừ bộ lỗi?
3. Máy chấm: CPU, số luồng, ngôn ngữ/runtime được phép, cách đo 2 phút (có tính thời gian khởi động không)?
4. Vòng loại nộp chỉ Proposal hay kèm code chạy được?
5. Ranh giới giữa "kế thừa vòng loại" và "code trong 24h"?
6. Test ẩn có cùng phân phối với train không (hình tròn, số loại, kích thước)?
