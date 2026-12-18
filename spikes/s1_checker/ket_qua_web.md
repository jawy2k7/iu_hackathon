# Kết quả thử web checker it-hackathon-2026.vercel.app (17/12/2026)

Thử bằng Claude in Chrome (Claude Code). File thử: `files/` (ca 1–4) và `files/nghi_ngo/` (bản nghi ngờ, sinh bằng `make_probes.py`, kết quả verifier của đội ở `files/nghi_ngo/manifest.json`).
Web là bản demo của Ban tổ chức (BTC). Máy chấm chính thức có thể khác, nên mọi kết luận dưới đây là **về web**, chưa chắc đúng với máy chấm thật.

## Giao diện và cách nạp

- Trái: "JSON đầu vào" (ô chữ + nút "Mở tệp JSON"). Phải: "JSON đầu ra" (nút "Nạp bố trí", "Tải tệp"). Giữa: tấm vải, nút "Vi phạm N", "Nộp", "Xóa hết".
- "Nộp" chạy checker ngay trong trình duyệt và hiện hộp "Kết quả xếp vải" (số bộ, số mảnh, tỉ lệ vải thừa, diện tích vải thừa = WA, trạng thái). **Không gửi request nào lên mạng** (đã theo dõi network khi nạp và bấm Nộp).
- Khi nạp input, web **đổi tên mảnh thành A, B, C…** theo thứ tự trong file.
- Nạp file bằng công cụ `file_upload` vào một ô chọn file tạm, lưu vào `sessionStorage`, rồi gán vào ô của trang bằng `DataTransfer`. Mỗi lần thử đều tải lại trang.

## Ca 1–4

| Ca | Bản nộp | Web trả về | Khớp mong đợi? |
|---|---|---|---|
| 1 khe 1 mm | thường | Không nạp được: *Không tìm thấy mảnh "R1" trong JSON đầu vào đang mở.* | – |
| 1 | `_web` | HỢP LỆ, 4 bộ, WA 8.930.184,073 | ✅ |
| 2 khe 0,5 mm ở set 2 | thường | Không nạp được (như trên) | – |
| 2 | `_web` | KHÔNG HỢP LỆ, **0 bộ**, WA 9.000.000; "Vi phạm khe dao (< 1 mm)" | Phạt cả bài (n = 0) |
| 3 hình tròn | thường | Không nạp được: *…mảnh "C1"…* | – |
| 3 | `_web` | HỢP LỆ, 2 bộ, WA 8.958.276,197 | ✅ |
| 4 cạnh song song | thường | Không nạp được: *…mảnh "T"…* | – |
| 4 | `_web` | KHÔNG HỢP LỆ, 0 bộ; 1 vi phạm khe dao (thực tế cách 5,657 mm) | ❌ báo oan |

## Bản nghi ngờ (set 1 sạch, set 2 chứa điểm cần dò, trừ khi ghi khác)

| Bản | Dò điều gì | Verifier đội | Web | Giống nhau? |
|---|---|---|---|---|
| p01 | khe 1 − 5e-7 | hợp lệ, n 2 | hợp lệ, 2 bộ | ✅ |
| p02 | khe 1 − 2e-6 | lỗi khe | lỗi khe, 0 bộ | ✅ (web phạt cả bài) |
| p03 | lấn mép 5e-7 | hợp lệ | hợp lệ | ✅ |
| p04 | lấn mép 2e-6 | lỗi mép | "Lấn ra ngoài mép vải" ×3, 0 bộ | ✅ |
| p05 | một đỉnh méo 5e-7 | hợp lệ | hợp lệ | ✅ |
| p06 | một đỉnh méo 5e-6 | lỗi hình | **hợp lệ, 2 bộ** | ❌ web không bắt |
| p07 | R1 bị lật | lỗi hình | **hợp lệ, 2 bộ** | ❌ web không bắt |
| p08 | đỉnh đúng chỗ, thứ tự xoay vòng 1 | lỗi hình | lỗi khe dao, 0 bộ | lỗi khác loại |
| p09 | thiếu 1 đỉnh | lỗi số đỉnh | lấn mép + khe dao, 0 bộ | lỗi khác loại |
| p10 | bộ thiếu C1 | bộ chưa đủ | "Bộ chưa đủ mảnh. Còn thiếu: A, B, C, D.", 0 bộ | ✅ (thông báo sai tên mảnh) |
| p11 | bộ thừa 1 R1 | bộ sai số lượng | như p10, 0 bộ | ✅ |
| p12 | set_id 1 và 7 | hợp lệ, n 2 | hợp lệ, 2 bộ | ✅ |
| p13 | set_id 0 và 1 | hợp lệ, n 2 | hợp lệ, 2 bộ | ✅ |
| p14 | danh sách rỗng | hợp lệ, n 0 | hợp lệ, 0 bộ, WA 9.000.000 | ✅ |
| p15 | tròn nằm trong tam giác | lỗi khe | "C và B đang chạm nhau…", 0 bộ | ✅ |
| p16 | tròn nằm trong tròn | lỗi khe | "A và B đang chạm nhau…", 0 bộ | ✅ |
| p17 | vuông nằm trong vuông | lỗi khe | "A và B đang chạm nhau…", 0 bộ | ✅ |
| p18 | mảnh lõm: set 1 khe 1 mm, set 2 khe 0,5 mm | n 1 | lỗi khe, 0 bộ | ✅ (phạt cả bài) |
| p23 | chỉ set 1 của p18 | hợp lệ, n 1 | hợp lệ, 1 bộ | ✅ |
| p19 | chỉ cặp xoay đúng 180° của ca 4 | hợp lệ | **lỗi khe dao, 0 bộ** | ❌ báo oan |
| p20 | chỉ cặp xoay 180,001° của ca 4 | hợp lệ | hợp lệ, 1 bộ | ✅ (né được) |
| p21 | 2 bình hành cùng hướng 0°, cạnh xiên cách 5,37 mm | hợp lệ | hợp lệ, 2 bộ | ✅ |
| p22 | như p21, lệch 0,001° | hợp lệ | hợp lệ, 2 bộ | ✅ |
| f1 | `vertices` đè mảnh khác, `rotation/x/y` thì không | lỗi khe | lỗi khe dao | web có dùng `vertices` |
| f2 | `piece_id` = A, B, không có `piece_ref` | mảnh lạ | Không nạp được: *…mảnh "A"…* | – |
| f3 | có `piece_ref`, không có `rotation/x/y` | hợp lệ | hợp lệ, 2 bộ | ✅ |
| f4 | `piece_ref` ghi `khac.json::A` | hợp lệ | Không nạp được: *…mảnh "R1"…* | – |

## Output thật của solver (`results/outputs/`, đổi bằng `sang_web.py`)

| File | Mảnh | Verifier đội | Web | Mô phỏng lỗi 180° |
|---|---|---|---|---|
| set_000006 | 210 | hợp lệ, 15 bộ, WA 2.301.474,475 | **hợp lệ, 15 bộ, WA 2.301.474,475** | 0 cặp |
| set_000012 | 230 | hợp lệ, 23 bộ | KHÔNG HỢP LỆ, 0 bộ, 3 vi phạm khe dao | 3 cặp, đều khác bộ, lệch 180° |
| set_000025 | 195 | hợp lệ, 13 bộ | KHÔNG HỢP LỆ, 0 bộ, 5 vi phạm khe dao | 7 cặp, đều khác bộ, lệch 180° |

Mô phỏng trên toàn bộ 172 output thật: 169 file có ít nhất một cặp mảnh sẽ bị web báo oan. Trong các cặp đó, 3.855 cặp lệch nhau đúng 180° và 243 cặp thuộc loại khác. Loại khác có thể là mô phỏng báo thừa, vì p21 cho thấy web không báo cặp cùng hướng. Chỉ 96/172 file có ≤ 400 mảnh, mà web chỉ nạp tối đa 400 mảnh.

## Trả lời 4 câu hỏi

1. **Định dạng:** web không nhận `piece_id` của đề. Phải có `piece_ref` = `<tên file input>::<A, B, …>`, và tên file input phải khớp (f4). `rotation/x/y` không bắt buộc (f3). Dùng `sang_web.py` để đổi.
2. **Lỗi khe:** web **phạt cả bài** (0 bộ, WA = L × W), không chỉ trừ bộ lỗi (ca 2, p02, p18). Lỗi lấn mép, bộ thiếu/thừa mảnh cũng vậy. Khớp `n_strict` của verifier đội. Đề có hai câu mâu thuẫn ("trừ các bộ bị vi phạm" và "chỉ một vi phạm khe là n = 0").
3. **Khe đúng 1 mm, góc lẻ, chạm mép/góc vải, mảnh lõm:** web chấp nhận hết (ca 1, 3, p23). Ngưỡng ε = 1e-6 cho khe và mép giống verifier đội (p01–p04).
4. **Lỗi cạnh song song:** **còn**. Hai mảnh lệch nhau đúng 180° có cạnh đối diện song song bị báo "khe dao" dù cách xa hơn 1 mm (ca 4, p19, 2 output thật). Lệch thêm 0,001° là qua (p20). Hai mảnh cùng hướng không bị (p21).

## Khác biệt giữa web và verifier của đội

- Web **không kiểm hình đúng là bản xoay + dời**: lật (p07) và méo 5e-6 mm (p06) vẫn hợp lệ. Verifier đội làm đúng đề nên chặt hơn; giữ nguyên.
- Web báo oan cặp lệch 180° (verifier đội đúng).
- Còn lại (ε, nằm trong nhau, bộ thiếu/thừa, set_id, danh sách rỗng, WA) khớp nhau tới 3 chữ số thập phân.

## Việc cần team quyết

- **Hỏi BTC**, kèm bằng chứng ở trên:
  - Máy chấm chính thức có dùng chung code với web không: lỗi 180°, cần `piece_ref`, không kiểm lật.
  - Lỗi khe trừ bộ hay phạt cả bài.
- **Lỗi 180°**: nếu máy chấm thật giống web thì gần như mọi output hiện tại bị 0 điểm. Các lựa chọn:
  - (a) Chờ BTC trả lời, chưa sửa gì. Không tốn công, nhưng rủi ro nếu BTC trả lời muộn.
  - (b) Thêm bước cuối: xoay lệch rất nhỏ (cỡ 0,001°) các mảnh lệch 180° với hàng xóm, rồi chạy lại verifier như nhánh C++ đã làm. An toàn cho cả hai trường hợp, nhưng cần code và đo lại, và có thể làm mất vài bộ khi khe đang sát 1 mm.
  - (c) Không để hai mảnh lệch nhau 180° nằm cạnh nhau, ví dụ mỗi loại mảnh chỉ dùng 0° và 90°, bỏ 180° và 270°. Cặp bị báo trong output thật gồm cả 90°/270° lẫn 0°/180°. Đơn giản, nhưng mất ghép cặp 180° của solver v1, chắc chắn giảm số bộ.
- **Phạt cả bài**: theo `CLAUDE.md`, solver phải chạy verifier trước khi ghi và lùi về nghiệm hợp lệ, nên một lỗi không lọt ra ngoài. Nên coi `n_strict` là số chính thức khi báo cáo.
