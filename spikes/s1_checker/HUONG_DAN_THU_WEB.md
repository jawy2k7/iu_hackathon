# Thử web checker bằng Claude in Chrome

Mục 1–2 dành cho người chạy thử. Mục 3 dành cho Claude Code: Claude đọc và tự làm theo.

> Đã chạy 17/12/2026, kết quả ở `ket_qua_web.md`. Rút ra cho lần sau:
> - Web chỉ nhận bản có `piece_ref`, nên nộp thẳng bản `_web`. Đổi output thật bằng `sang_web.py`.
> - Nạp file bằng `file_upload` vào một ô chọn file tạm, rồi gán vào ô của trang bằng `DataTransfer`.
> - Tải lại trang trước mỗi lần thử.

## 1. Chuẩn bị (làm một lần)

1. Cài extension **Claude in Chrome** từ Chrome Web Store, đăng nhập đúng tài khoản Claude đang dùng cho Claude Code.
2. Mở terminal (terminal tích hợp của VS Code cũng được) tại thư mục `IU hackathon`, chạy:
   ```bash
   claude --chrome
   ```
   Nếu đang ở trong một phiên Claude Code, gõ `/chrome` để bật Chrome và xem đã kết nối chưa.
   Nên chạy trong Claude Code, không chạy trong khung chat của extension: Claude Code đọc được các file JSON trong máy, còn extension chạy một mình thì không.
3. Để Chrome mở trong suốt lúc thử. Khi extension hỏi quyền cho trang `it-hackathon-2026.vercel.app`, chọn **Allow**.

## 2. Bắt đầu

Dán câu sau vào Claude Code:

> Đọc spikes/s1_checker/HUONG_DAN_THU_WEB.md và làm mục 3 "Việc cho Claude".

Nếu Claude xin bạn tự chọn file trong hộp thoại của máy thì chọn đúng file nó nêu tên, trong `spikes/s1_checker/files/`.
Thử xong, Claude ghi kết quả vào `spikes/s1_checker/ket_qua_web.md`.

## 3. Việc cho Claude

**Mục tiêu:** nộp 4 ca thử lên https://it-hackathon-2026.vercel.app/, chép lại nguyên văn kết quả web trả về rồi so với cột "Mong đợi". Chỉ ghi file `ket_qua_web.md`. Không sửa solver, không sửa các file trong `files/`, không sửa `PROGRESS.md` và `AI_USAGE.md`.

### Các ca thử (file nằm trong `spikes/s1_checker/files/`)

| Ca | Input | Output | Output dự phòng | Thử điều gì | Mong đợi nếu web đúng đề |
|---|---|---|---|---|---|
| 1 | `input_vi_du_de.json` | `1_hop_le_khe_1mm.json` | `1_hop_le_khe_1mm_web.json` | Khe đúng 1 mm, xoay 90°/37°/123,456789°, hình tròn chạm mép vải | Hợp lệ, n = 4, WA = 8 930 184,07 |
| 2 | `input_vi_du_de.json` | `2_loi_khe_set2.json` | `2_loi_khe_set2_web.json` | Set 2 có một khe 0,5 mm | Báo lỗi khe ở set 2. n = 3 (WA 8 947 638,06) nếu chỉ trừ bộ lỗi, n = 0 (WA 9 000 000) nếu phạt cả bài |
| 3 | `input_hinh_tron.json` | `3_hinh_tron.json` | `3_hinh_tron_web.json` | Tròn–tròn, tròn–cạnh xiên đúng 1 mm, tròn chạm góc vải | Hợp lệ, n = 2, WA = 8 958 276,20 |
| 4 | `input_tam_giac_doi.json` | `4_canh_song_song_180.json` | `4_canh_song_song_180_web.json` | Tam giác và bản xoay 180°, cách nhau 5,657 mm. Set 2 lệch thêm 0,001° | Hợp lệ, n = 2, WA = 8 980 000. Nếu web còn lỗi cạnh song song: set 1 bị báo khe, n = 1 (WA 8 990 000) hoặc n = 0 |

### Các bước

1. Gọi `tabs_context_mcp`, mở **tab mới** tới trang web. Đọc trang và ghi lại: nạp input và output ở đâu (ô dán chữ hay nút chọn file), bấm gì để chấm, kết quả hiện ở đâu.
   Nếu trang đòi đăng nhập, không cho nạp input riêng, hoặc khác hẳn mô tả trên: dừng lại, mô tả cho người dùng và hỏi cách làm.
2. Làm lần lượt ca 1 → 4, mỗi ca nộp **bản thường trước**:
   - Có ô dán chữ: đọc file trong máy rồi dán nguyên nội dung vào.
   - Chỉ có `<input type="file">`: **không bấm vào**, vì nó mở hộp thoại của hệ điều hành mà Claude không điều khiển được. Dùng `javascript_tool`: tạo `File` từ nội dung JSON, **giữ đúng tên file gốc** (bản `_web` ghi tên file input trong `piece_ref`), gán vào ô qua `DataTransfer`, rồi phát sự kiện `input` và `change` (`bubbles: true`). Nếu trang không nhận, nhờ người dùng tự chọn file đó rồi chờ.
   - Bấm chấm, đọc kết quả: hợp lệ hay không, n, WA, tỉ lệ sử dụng vải, danh sách lỗi (chép nguyên văn).
   - Nếu web báo lỗi định dạng, không tìm thấy mảnh, hoặc n = 0 mà không có lỗi khe nào: nộp lại bằng **bản dự phòng** `_web.json` và ghi cả hai kết quả.
   - Trước mỗi ca, tải lại trang hoặc xóa dữ liệu cũ để kết quả ca trước không lẫn vào.
3. Ghi `spikes/s1_checker/ket_qua_web.md`, gồm:
   - Ngày thử và mô tả ngắn giao diện web (bước 1).
   - Bảng: ca, bản đã nộp, web trả gì (hợp lệ, n, WA, lỗi nguyên văn), khớp mong đợi không.
   - Trả lời 4 câu hỏi, mỗi câu kèm bằng chứng từ bảng:
     1. Web nhận định dạng `piece_id` của đề, hay cần bản `_web` (`piece_ref`/`rotation`/`x`/`y`)?
     2. Gặp lỗi khe thì web chỉ trừ bộ lỗi (n = 3) hay phạt cả bài (n = 0)? (ca 2)
     3. Khe đúng 1 mm, góc xoay lẻ, mảnh chạm mép và góc vải có được chấp nhận không? (ca 1, 3)
     4. Web còn lỗi cạnh song song không: set 1 của ca 4 có bị báo oan không, set 2 (lệch 0,001°) có qua không?
4. Đóng các tab đã mở. Báo tóm tắt 4 câu trả lời cho người dùng, kèm dòng gợi ý cho `AI_USAGE.md` và `PROGRESS.md` (việc 6) theo `CLAUDE.md`.

### Khi nào dừng lại hỏi

- Extension không kết nối, hoặc một thao tác lỗi 2–3 lần liên tiếp.
- Trang hiện hộp thoại (alert/confirm) làm trình duyệt đứng: báo người dùng tự đóng hộp thoại.
- Web hỏi gì ngoài input và output (đăng nhập, gửi bài chính thức, thông tin đội): không điền, hỏi người dùng trước.
