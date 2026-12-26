"""Phần giải thích soạn sẵn. Trợ lý chỉ được diễn đạt lại các đoạn này, không tự bịa cách dùng phần mềm."""
from __future__ import annotations

KIEN_THUC: dict[str, str] = {
    "hieu_suat": "Hiệu suất của một sơ đồ = tổng diện tích các chi tiết chia cho (chiều dài sơ đồ nhân khổ vải). Phần còn lại là "
                 "vải vụn nằm giữa các chi tiết. Hiệu suất trung bình của đơn tính trên toàn bộ vải, nên sơ đồ dài và trải nhiều lớp ảnh hưởng nhiều hơn.",
    "dinh_muc": "Định mức = tổng số mét vải chia cho số sản phẩm. Số này càng nhỏ càng đỡ tốn vải.",
    "so_do_la_gi": "Sơ đồ là bản xếp các chi tiết lên khổ vải. Trải nhiều lớp vải chồng lên nhau rồi cắt một lượt theo sơ đồ, nên mỗi lớp cho ra "
                   "đúng số bộ có trên sơ đồ. Một bộ là đủ các chi tiết để may một sản phẩm.",
    "lop_va_ban": "Số lớp là số tấm vải chồng lên nhau của một sơ đồ, cộng trên mọi bàn. Số bàn (lần trải) tăng khi số lớp vượt mức tối đa của một bàn, "
                  "hoặc khi cần nhiều sơ đồ khác nhau. Ít bàn thì đỡ công trải và cắt; nhiều sơ đồ khác nhau thì dễ khớp số lượng từng cỡ.",
    "huong_vai": "Có ba chế độ. Tất cả 1 chiều: mọi chi tiết cùng một hướng, dùng cho vải có tuyết hoặc hoa văn một chiều. Mỗi bộ 1 chiều: các chi tiết của "
                 "cùng một bộ quay cùng hướng, bộ khác được quay ngược 180 độ. Tự do: từng chi tiết được đặt 0 hoặc 180 độ. Càng tự do thì càng dễ xếp khít "
                 "nên thường ít tốn vải hơn, nhưng phải hợp với loại vải. Phần mềm không biết loại vải, người dùng tự chọn.",
    "gioi_han": "Có ba giới hạn: số lớp tối đa trên một bàn trải, số bộ tối đa trên một sơ đồ, chiều dài bàn cắt. Phần mềm điền sẵn theo từng đơn. "
                "Người dùng sửa ô nào thì phần mềm giữ đúng số đó; xóa trống ô thì phần mềm tự đề xuất lại.",
    "khe_ho": "Theo đề chung kết, các chi tiết được chạm nhau nhưng không được chồng lên nhau. Phần mềm chừa một khe rất nhỏ (0,001 mm) để bộ kiểm phân biệt "
              "được chạm và chồng; khe này không làm tốn thêm vải đáng kể.",
    "kiem_tra": "Sau khi xếp, một bộ kiểm riêng tính lại bằng hình học: chi tiết nằm trong khổ vải và trong bàn cắt, không chồng nhau, đủ số lượng, đúng hướng "
                "cho phép. Ô Kiểm định hình học trên trang cho biết kết quả có đạt không.",
    "cach_tinh": "Phần mềm làm hai việc: lõi hình học tìm cách xếp khít cho từng sơ đồ trong số giây đã chọn, và bộ tối ưu chọn các sơ đồ cùng số lớp để cắt "
                 "đúng số lượng với ít vải. Có một mô hình thống kê nhỏ đoán trước chiều dài sơ đồ để bớt số lần xếp thử. Kết quả là cách tốt nhất tìm được "
                 "trong thời gian cho phép, chưa chắc là tốt nhất có thể. Trợ lý AI chỉ giải thích, không tham gia xếp hay tính số liệu.",
    "giam_vai": "Các cách có thể giúp giảm vải: tăng số giây cho mỗi sơ đồ và số sơ đồ thử tối đa ở mục 04; tăng số bộ tối đa hoặc chiều dài bàn cắt ở mục 02 nếu "
                "xưởng cho phép; chọn chế độ hướng tự do hơn ở mục 03 nếu loại vải cho phép. Phải chạy lại mới biết giảm được bao nhiêu.",
    "chay_don": "Ở cột trái: mục 01 chọn đề có sẵn hoặc tải file .json, mục 02 xem hoặc sửa ba giới hạn, mục 03 chọn chế độ hướng, mục 04 chọn thời gian tính, "
                "rồi bấm nút Chạy chia đơn & giác ở mục 05.",
    "doi_gioi_han": "Trợ lý không tự đổi được. Người dùng sửa ô tương ứng ở mục 02 Giới hạn (hoặc chế độ hướng ở mục 03), rồi bấm Chạy chia đơn & giác để tính lại.",
    "xoa": "Trang này không có nút xóa đơn hay xóa sơ đồ. Các sơ đồ đi cùng nhau mới cắt đủ số lượng, nên bỏ một sơ đồ thì đơn sẽ thiếu sản phẩm. Muốn cách chia "
           "khác thì đổi giới hạn ở mục 02 rồi chạy lại; mỗi lần chạy cho ra bộ sơ đồ mới.",
    "sua_tay": "Bấm chọn một mảnh trên sơ đồ rồi kéo để dời. Phím mũi tên dời 1 mm, giữ Shift thì dời 10 mm. Nút Xoay 180° để quay mảnh, nút Đặt lại gốc để trở "
               "về bản đầu. Phần mềm kiểm lại chồng lấn sau khi sửa.",
    "khoa_manh": "Bấm chọn mảnh, bấm Khóa mảnh, rồi bấm Giác phần còn lại: mảnh đã khóa giữ nguyên chỗ, các mảnh khác được xếp lại. Nút Nén chặt dồn các mảnh "
                 "sát hơn để rút ngắn sơ đồ.",
    "xuat_file": "Các nút DXF, SVG, PLT, ISO .cut và ERP JSON nằm phía trên sơ đồ. PLT và ISO .cut dành cho máy vẽ, máy cắt; DXF cho phần mềm CAD; SVG để xem hoặc in; "
                 "ERP JSON chứa số liệu. Nút Xuất báo cáo SX tạo báo cáo khổ A4.",
    "so_phuong_an": "Nút So 3 mục tiêu (Pareto) ở mục 05 tính cùng một đơn theo ba mục tiêu: rẻ nhất, ít vải nhất, ít bàn cắt nhất, rồi đặt cạnh nhau trong một bảng.",
    "thieu_chi_tiet": "Thiếu chi tiết nghĩa là có cỡ không có một chi tiết mà cỡ khác có. Phần mềm báo cỡ nào thiếu chi tiết nào ở mục 01. Người dùng nên kiểm lại "
                      "file rập trước khi cắt.",
    "ve_tro_ly": "Tôi là trợ lý AI, không phải nhân viên. Tôi chỉ đọc kết quả đang mở để trả lời và giải thích, có thể sai. Tôi không sửa đơn, không chạy lại, "
                 "không xóa, không gửi file và không xem được đơn của người khác. Quyết định cắt vải là của người dùng.",
}
