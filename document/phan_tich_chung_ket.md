# Phân tích đề chung kết: yêu cầu, mã có sẵn, việc còn lại

Cập nhật lúc 10:45 ngày 26/12/2026. Phiên nào sửa file này thì đổi lại giờ ở dòng này.

- Đề gốc: `document/04 - Đề thi Vòng Chung kết IT Hackathon 2026.docx`. Phiên AI đọc nhanh bằng `pandoc -t plain --wrap=none <file>`.
- Luật thi, định dạng file và mốc giờ nằm ở `rules.md`, nhánh `claude/admiring-ptolemy-usnm4e`. Chỗ nào khác nhau thì theo `rules.md`.
- **Repo này công khai.** Không ghi vào đây cách giải, số đo, rủi ro hay kế hoạch thuyết trình (`rules.md` mục 5.1). Các phần đó nằm ở tài liệu riêng của đội.

## 1. Đội chưa chốt

1. Dùng lại mã cũ tới đâu.
2. Cách chọn kế hoạch cắt.
3. AI làm việc gì trong sản phẩm.
4. Web app chạy trên máy nào.

Các lựa chọn kèm ưu nhược điểm nằm ở tài liệu riêng.

## 2. Đề khác vòng loại ở đâu

| | Vòng loại | Chung kết |
|---|---|---|
| Mục tiêu | Xếp được nhiều bộ nhất | Cắt đúng đơn hàng và ít vải nhất |
| Tấm vải | 6000 × 1500 mm | Khổ lấy từ file đề, chiều dài tùy cách xếp |
| Cỡ | Một loại bộ | S, M, L, XL trộn trên cùng một sơ đồ |
| Góc xoay | Bất kỳ | Chỉ 0° hoặc 180°, theo ba chế độ |
| Khe giữa hai mảnh | Ít nhất 1 mm | Được chạm nhau, sai số 0,01 mm |
| Sản phẩm nộp | Chương trình chạy bằng dòng lệnh | Web app có đường dẫn |

## 3. Yêu cầu của đề và tình trạng

Các file `chung_ket/...` nằm ở nhánh `claude/admiring-ptolemy-usnm4e`. Ký hiệu: ⬜ chưa làm, 🟡 làm dở, ✅ xong.

| Yêu cầu | Tình trạng | Đã có | Còn phải làm, xong khi |
|---|---|---|---|
| Đọc file đề | 🟡 | `chung_ket/don_hang.py`: bỏ cỡ không đặt, báo lỗi bằng câu dễ hiểu | File thiếu `size`, `quantity` hoặc `vertices` cũng ra câu báo; hiện còn ra `KeyError` |
| Kiểm hợp lệ theo mục 6 của đề | ✅ | `chung_ket/kiem_tra.py`: cho qua hai mảnh chạm nhau, bắt được hai mảnh đè nhau 0,02 mm | |
| 8 chỉ tiêu | ✅ | `chung_ket/chi_tieu.py`: khớp tính tay trên ví dụ 1 của đề (5,52 m vải, hiệu suất 5,43%) | Web app tự đo thời gian xử lý rồi truyền vào |
| File kết quả JSON | 🟡 | `chung_ket/ket_qua.py`: ghép các sơ đồ, đánh lại số bộ | Nút xuất trên web; file vừa xuất phải qua `kiem_tra` rồi mới cho tải |
| Hình vẽ sơ đồ | 🟡 | `chung_ket/xem.html`: tô màu theo cỡ hoặc chiều, phóng to; đã mở thử với hai đơn | Đưa vào web app |
| Giác một sơ đồ khi biết số bộ từng cỡ | ⬜ | Lõi cũ, xem mục 4 | Nhập số bộ hoặc bấm gợi ý; ra chiều dài và hiệu suất ở cả ba chế độ hướng |
| Đặt 0° hoặc 180° cho từng chi tiết | ⬜ | Bộ kiểm đã nhận `khoa_goc` | Chi tiết đặt 180° luôn ra 180°, chi tiết khác vẫn tự chọn |
| Kế hoạch cắt đúng đơn, ít nhất 3 phương án | ⬜ | | Đúng số lượng từng cỡ, kể cả đơn chỉ có một cỡ; tự chọn phương án hiệu suất cao nhất |
| Tự đề xuất và cho nhập đè số lớp, số bộ, chiều dài bàn | ⬜ | Bộ kiểm đã nhận `GioiHan` | Hiện giá trị đề xuất; ô nào nhập thì phải theo, ô còn lại vẫn tự đề xuất; giới hạn không làm được thì nói rõ lý do |
| Chỉnh tay, khóa, giác lại phần còn lại | ⬜ | | Mảnh khóa không xê dịch sau khi giác lại |
| Báo ngay khi một bộ thiếu chi tiết | 🟡 | `thieu_chi_tiet` trong `don_hang.py`: báo khi mở file | Kéo một mảnh ra khỏi sơ đồ thì trang báo bộ số mấy, cỡ nào, thiếu gì |
| Báo cáo Cutting Plan | ⬜ | | In được ra giấy A4 |
| Web app có đường dẫn | ⬜ | | Mở được bằng 4G, có họ tên và MSSV; hai người bấm cùng lúc vẫn chạy |

## 4. Mã có sẵn trong repo này

Mã cũ chỉ được vào bản nộp khi đã công khai trước ngày khai mạc và được khai báo (`rules.md` mục 3.1 và 8.2). Vì vậy chỉ lấy từ commit đã đẩy lên GitHub trước 0 giờ ngày 26/12.

Bốn nhánh có commit sau mốc đó, cần xem giờ từng commit trước khi lấy: `claude/admiring-ptolemy-usnm4e`, `claude/awesome-franklin-2dn3ws`, `claude/ca-tam`, `claude/kho-cuon`. Riêng thư mục `chung_ket/` là mã mới viết trong giờ thi nên dùng được.

| Phần | Ở đâu | Dùng thế nào |
|---|---|---|
| Lõi C++ giác một sơ đồ nhiều cỡ, lệnh `nest so-do` | `solver_cpp/`, commit `aa78911`, nhánh `ml-ke-hoach` | Chờ Ban Tổ chức xác nhận rồi mới nhập |
| Chọn tỷ lệ cỡ và số lớp | `ke_hoach/tron_co.py`, cùng commit | Đội chưa chốt |
| Đoán chiều dài sơ đồ | `ke_hoach/doan_dai.py`, chỉ có ở nhánh `ml-ke-hoach` | Đội chưa chốt |
| Kéo mảnh trên trang, máy chủ kiểm lại | `ke_hoach/sua.py`, `ke_hoach/static/sodo.js`, cùng commit | Đọc tham khảo, viết mới |
| Máy chủ web, mỗi đơn một tiến trình | `ke_hoach/server.py`, cùng commit | Đọc tham khảo, viết mới |
| Khóa mảnh rồi giác lại | `giac_so_do/giac/phan_tich.py`, nhánh `giac-so-do` | Đọc tham khảo, viết mới |
| Hoạt cảnh thuật toán | `web/static/hoat-canh.js`, cùng commit | Tham khảo cho phần trình bày |

Ba chỗ dễ nhầm:

- Chế độ “Tự do” của đề là `manh_180` trong lõi cũ. Chế độ `tu_do` của lõi xoay góc bất kỳ, trái đề.
- Lõi cũ để khe mặc định 1 mm. Đề chung kết cho mảnh chạm nhau, nên phải truyền `khe` khi gọi.
- `src/so_do.py` là bộ kiểm cho khe 1 mm của vòng loại. Chung kết dùng `chung_ket/kiem_tra.py`.

## 5. Bằng chứng để khai báo lõi cũ

| Việc | Giờ Việt Nam |
|---|---|
| Repo chuyển sang công khai | 11:37 ngày 09/12/2026 |
| File C++ đầu tiên của lõi, commit `ce30937` | 20:39 ngày 09/12/2026 |
| Lần sửa lõi cuối cùng có trong `aa78911`, commit `c38fb38` | 19:48 ngày 24/12/2026 |
| `aa78911` được đẩy lên GitHub | 13:36 ngày 25/12/2026 |

Điều 9.1 của Thể lệ ghi mọi dòng mã phải viết trong giờ thi, còn Điều 9.2 cho dùng mã đã công khai trước khai mạc nếu khai báo đủ. Vì vậy cần Ban Tổ chức xác nhận bằng văn bản trước khi nhập lõi vào bản nộp.

## 6. Câu hỏi thêm cho Ban Tổ chức

Ngoài 8 câu ở `rules.md` mục 10:

1. Đội muốn dùng lại lõi giác C++ của mình, công khai trên GitHub trước khai mạc và khai báo đủ theo Điều 9.2. Ban Tổ chức xác nhận bằng văn bản được không?
2. Ở chế độ “Tự do”, chi tiết nào người dùng không đặt góc thì phần mềm có được tự chọn 0° hoặc 180° không?
3. Có bộ kiểm chính thức để đội thử file kết quả không?
4. Chấm theo thang điểm trong đề hay Điều 15 của Thể lệ?
