"""Phần giải thích soạn sẵn. Trợ lý chỉ được diễn đạt lại các đoạn này, không tự bịa cách dùng phần mềm.

Ví dụ bằng số của đơn đang mở do `so_lieu.vi_du` tính rồi ghép thêm vào, không viết số ví dụ ở đây.
"""
from __future__ import annotations

KIEN_THUC: dict[str, str] = {
    "tong_quan": """Phần mềm giúp xưởng may lập kế hoạch cắt vải cho một đơn hàng. Đưa vào đơn hàng và hình các chi tiết rập, phần mềm cho ra cách cắt đủ số lượng với ít vải.
Phần mềm làm được:
- Chia đơn: quyết định cần mấy sơ đồ cắt, mỗi sơ đồ ghép những cỡ nào, trải bao nhiêu lớp, để cắt đúng số lượng từng cỡ, không thừa không thiếu.
- Giác sơ đồ: xếp các chi tiết của từng sơ đồ lên khổ vải sao cho khít nhất, tức là tốn ít chiều dài vải nhất.
- Kiểm tra: tính lại bằng hình học để chắc các chi tiết không chồng nhau, nằm trong khổ vải, đúng hướng, đủ số lượng.
- Chỉnh tay: kéo, xoay, khóa từng mảnh rồi cho máy xếp lại phần còn lại.
- So sánh: tính cùng một đơn theo ba mục tiêu (rẻ nhất, ít vải nhất, ít bàn cắt nhất).
- Xuất file cho máy cắt, máy vẽ, phần mềm CAD và báo cáo sản xuất.
Dùng cho người lập kế hoạch cắt, người giác sơ đồ, người tính định mức vải.""",
    "dau_vao": """Đầu vào gồm hai phần: file đề và các ô thiết lập.
File đề là một file .json (mục 01), chọn đề có sẵn hoặc tải file lên, gồm:
- W: khổ vải, tức bề rộng tấm vải, tính bằng mm.
- order: số lượng đặt của từng cỡ, ví dụ cỡ S bao nhiêu cái, cỡ M bao nhiêu cái.
- pieces: danh sách chi tiết rập. Mỗi chi tiết có tên (id), cỡ (size), số mảnh trong một bộ (quantity) và tọa độ các đỉnh (vertices) tính bằng mm.
Các ô người dùng chỉnh được trên trang:
- Mục 02 Giới hạn: số lớp tối đa trên một bàn trải, số bộ tối đa trên một sơ đồ, chiều dài bàn cắt.
- Mục 03 Chiều hướng giác: tất cả 1 chiều, mỗi bộ 1 chiều, hoặc tự do; đặt được góc riêng cho từng chi tiết.
- Mục 04 Thời gian tính: số giây cho mỗi sơ đồ và số sơ đồ thử tối đa.
Khổ vải và số lượng đặt lấy theo file đề, không sửa trên trang; muốn đổi thì sửa trong file. Ngoài ra trang còn nhận rập DXF của xưởng ở thẻ Rập DXF của xưởng.""",
    "dau_ra": """Sau khi chạy, trang cho ra:
- Hàng ô số ở trên cùng: tổng vải tiêu hao và định mức, số bàn và sản lượng, tổng chi phí dự toán, hiệu suất trung bình, kiểm định hình học.
- Danh sách sơ đồ: mỗi sơ đồ ghi các cỡ ghép trên đó, số lớp, chiều dài và hiệu suất. Bấm vào từng sơ đồ để xem hình.
- Hình sơ đồ: vị trí từng chi tiết trên vải, chỉnh tay được.
- Bảng Chi tiết cắt theo size: số đặt, số cắt và chênh lệch của từng cỡ.
- Các nút tải file DXF, SVG, PLT, ISO .cut, ERP JSON và Xuất báo cáo SX.""",
    "hieu_suat": """Hiệu suất cho biết bao nhiêu phần trăm diện tích vải thật sự thành chi tiết may.
Cách tính cho một sơ đồ: tổng diện tích các chi tiết, chia cho diện tích vải của sơ đồ đó (chiều dài sơ đồ nhân khổ vải).
Phần còn lại là vải vụn nằm ở khe giữa các chi tiết, không dùng được. Hiệu suất càng cao càng đỡ phí vải, nhưng không thể đạt 100% vì các chi tiết có đường cong, không ghép kín được.
Hiệu suất trung bình của đơn tính trên toàn bộ vải, nên sơ đồ nào dùng nhiều vải thì ảnh hưởng nhiều hơn.""",
    "dinh_muc": """Định mức là số mét vải trung bình để may một sản phẩm.
Cách tính: tổng số mét vải của đơn chia cho tổng số sản phẩm.
Xưởng dùng định mức để đặt mua vải và báo giá: lấy định mức nhân số sản phẩm ra số vải cần. Số này càng nhỏ càng đỡ tốn vải.
Định mức khác hiệu suất: hiệu suất nói xếp khít tới đâu, còn định mức phụ thuộc cả vào sản phẩm to hay nhỏ, nên chỉ nên so định mức giữa các cách cắt của cùng một đơn.""",
    "so_do_la_gi": """Sơ đồ cắt là bản xếp các chi tiết lên khổ vải, giống bản đồ để dao cắt đi theo.
- Bộ: đủ các chi tiết để may một sản phẩm. Một sơ đồ thường ghép nhiều bộ, có thể nhiều cỡ.
- Lớp: xưởng trải nhiều lớp vải chồng lên nhau rồi cắt một lượt, nên mỗi lớp đều cho ra đúng số bộ có trên sơ đồ.
- Số sản phẩm cắt được từ một sơ đồ = số bộ trên sơ đồ nhân số lớp.
Một đơn thường cần vài sơ đồ khác nhau để ghép cho vừa đúng số lượng từng cỡ.""",
    "lop_va_ban": """- Số lớp là số tấm vải chồng lên nhau khi cắt. Càng nhiều lớp thì mỗi lượt cắt ra càng nhiều sản phẩm, nhưng chồng vải dày quá thì dao cắt lệch, nên xưởng đặt mức tối đa.
- Số bàn (còn gọi là lần trải) là số lượt phải trải vải rồi cắt. Sơ đồ cần nhiều lớp hơn mức tối đa thì phải chia thành nhiều bàn.
Ít bàn thì đỡ công trải và cắt. Dùng nhiều sơ đồ khác nhau thì dễ khớp số lượng từng cỡ, nhưng thường phải thêm bàn.""",
    "huong_vai": """Hướng vải quy định chi tiết được xoay thế nào khi xếp. Có ba chế độ ở mục 03:
- Tất cả 1 chiều: mọi chi tiết quay cùng một hướng. Hợp với vải có lông, có tuyết hoặc hoa văn một chiều, vì quay ngược sẽ lệch màu hoặc ngược hình.
- Mỗi bộ 1 chiều: các chi tiết của cùng một sản phẩm quay cùng hướng, nhưng bộ này có thể ngược với bộ kia. Mỗi sản phẩm vẫn đều màu.
- Tự do: từng chi tiết được đặt xuôi (0 độ) hoặc ngược (180 độ). Hợp với vải trơn, hai chiều như nhau.
Càng tự do thì càng dễ lồng các chi tiết vào nhau, nên thường tốn ít vải hơn. Phần mềm không biết xưởng dùng loại vải nào, nên người dùng phải tự chọn cho đúng.""",
    "gioi_han": """Ba giới hạn ở mục 02 mô tả điều kiện của xưởng:
- Số lớp tối đa trên một bàn trải: dao cắt chịu được chồng vải dày tới đâu. Tăng lên thì ít bàn hơn.
- Số bộ tối đa trên một sơ đồ: ghép được tối đa bao nhiêu sản phẩm trên một sơ đồ. Tăng lên thì dễ xếp khít hơn, nhưng sơ đồ dài hơn và tính lâu hơn.
- Chiều dài bàn cắt: sơ đồ không được dài hơn bàn.
Phần mềm điền sẵn số đề xuất theo từng đơn. Người dùng sửa ô nào thì phần mềm giữ đúng số đó; xóa trống ô thì phần mềm tự đề xuất lại.""",
    "thoi_gian": """Mục 04 có hai ô:
- Giây / sơ đồ: thời gian máy tìm cách xếp cho mỗi sơ đồ. Cho lâu hơn thì thường khít hơn, nhưng lợi thêm ít dần.
- Số sơ đồ thử tối đa: máy được thử bao nhiêu cách ghép cỡ. Nhiều hơn thì có thêm lựa chọn để chia đơn.
Tăng ô nào thì thời gian chờ cũng tăng theo. Nên chạy nhanh trước để xem, rồi tăng thời gian khi chốt.""",
    "khe_ho": """Theo đề chung kết, các chi tiết được chạm nhau nhưng không được chồng lên nhau.
Phần mềm chừa một khe rất nhỏ là 0,001 mm để bộ kiểm phân biệt được chạm và chồng. Khe này nhỏ hơn sai số cho phép của đề là 0,01 mm, nên coi như không tốn thêm vải.
Ô Kiểm định hình học trên trang ghi khe nhỏ nhất đo được trong các sơ đồ.""",
    "kiem_tra": """Sau khi xếp, một bộ kiểm riêng tính lại từ đầu bằng hình học, không dùng lại kết quả của phần xếp. Nó kiểm:
- Mọi chi tiết nằm trong khổ vải và không dài quá bàn cắt.
- Không chi tiết nào chồng lên nhau.
- Đủ số lượng từng chi tiết, từng cỡ.
- Chi tiết chỉ xoay theo hướng được phép.
Đạt hết thì ô Kiểm định hình học ghi HỢP LỆ. Nếu không đạt thì không nên đem cắt.""",
    "cach_tinh": """Phần mềm làm lần lượt:
1. Thử nhiều cách ghép cỡ trên một sơ đồ, ví dụ mấy bộ cỡ S ghép với mấy bộ cỡ M.
2. Một mô hình học máy nhỏ (hồi quy) đoán trước chiều dài của các cách ghép chưa xếp thử, để chọn cách đáng thử trước và bớt thời gian. Nó chỉ gợi ý thứ tự thử, không quyết định vị trí mảnh nào.
3. Với cách ghép được chọn, lõi hình học xếp thật các chi tiết cho khít nhất trong số giây đã chọn. Phần này tính bằng hình học chính xác, không phải AI.
4. Bộ tối ưu chọn vài sơ đồ và số lớp của từng sơ đồ, để cắt đúng số lượng từng cỡ với ít vải nhất.
5. Bộ kiểm tính lại toàn bộ rồi mới hiện kết quả.
Kết quả là cách tốt nhất tìm được trong thời gian cho phép, chưa chắc là tốt nhất có thể. Chạy lại có thể ra kết quả hơi khác.
Vậy AI có mặt ở hai chỗ: mô hình nhỏ gợi ý cách ghép nên thử, và trợ lý hỏi đáp này. Trợ lý chỉ đọc kết quả để giải thích, không tham gia xếp hay tính số liệu.""",
    "giam_vai": """Các cách có thể giúp bớt vải, xếp từ dễ làm nhất:
1. Tăng số giây mỗi sơ đồ và số sơ đồ thử tối đa ở mục 04. Không phải đổi gì ở xưởng, chỉ chờ lâu hơn.
2. Tăng số bộ tối đa trên một sơ đồ hoặc chiều dài bàn cắt ở mục 02, nếu xưởng cho phép. Ghép nhiều bộ thì có nhiều mảnh nhỏ để lấp khe hơn.
3. Chọn chế độ hướng tự do hơn ở mục 03, nếu loại vải cho phép.
4. Chỉnh tay hoặc bấm Nén chặt cho sơ đồ dùng nhiều vải nhất.
Phải chạy lại mới biết giảm được bao nhiêu. Nên đổi từng thứ một để biết cái nào có tác dụng.""",
    "chay_don": """Các bước chạy một đơn, làm từ trên xuống ở cột trái:
1. Mục 01 File đề: chọn một đề có sẵn, hoặc tải file .json của mình lên. Trang hiện ngay khổ vải và số lượng từng cỡ để kiểm lại.
2. Mục 02 Giới hạn: phần mềm đã điền sẵn. Sửa nếu xưởng có mức khác, ví dụ bàn cắt ngắn hơn.
3. Mục 03 Chiều hướng giác: chọn theo loại vải. Chưa chắc thì để Mỗi bộ 1 chiều.
4. Mục 04 Thời gian tính: để số nhỏ khi muốn xem nhanh, tăng lên khi chốt.
5. Mục 05: bấm Chạy chia đơn & giác rồi chờ. Kết quả hiện ở bên phải.
Sau đó bấm vào từng sơ đồ để xem hình, chỉnh tay nếu cần, rồi tải file để cắt.""",
    "doi_gioi_han": """Trợ lý không tự đổi được, người dùng làm như sau:
1. Sửa ô tương ứng ở mục 02 Giới hạn, hoặc chọn chế độ khác ở mục 03.
2. Bấm Chạy chia đơn & giác ở mục 05 để tính lại. Sửa ô mà không chạy lại thì kết quả bên phải vẫn là của lần trước.
3. Hỏi trợ lý so hai lần chạy để biết tốn thêm hay đỡ được bao nhiêu vải.
Siết giới hạn (ít lớp hơn, bàn ngắn hơn) thường làm tăng số bàn hoặc tốn thêm vải.""",
    "xoa": """Trang này không có nút xóa đơn hay xóa sơ đồ. Các sơ đồ đi cùng nhau mới cắt đủ số lượng, nên bỏ một sơ đồ thì đơn sẽ thiếu sản phẩm.
Muốn cách chia khác thì đổi giới hạn ở mục 02 hoặc hướng ở mục 03 rồi chạy lại; mỗi lần chạy cho ra bộ sơ đồ mới thay cho bộ cũ.""",
    "sua_tay": """Cách chỉnh tay một mảnh:
1. Bấm chọn mảnh trên hình sơ đồ.
2. Kéo chuột để dời, hoặc dùng phím mũi tên để dời 1 mm, giữ Shift thì dời 10 mm.
3. Bấm Xoay 180° để quay ngược mảnh, nếu chế độ hướng cho phép.
Phần mềm kiểm lại chồng lấn sau khi sửa. Muốn bỏ các chỗ đã sửa thì bấm Đặt lại gốc.""",
    "khoa_manh": """Khóa mảnh dùng khi muốn giữ một vài mảnh đúng chỗ và để máy xếp lại phần còn lại:
1. Bấm chọn mảnh rồi bấm Khóa mảnh.
2. Bấm Giác phần còn lại. Mảnh đã khóa đứng yên, các mảnh khác được xếp lại quanh nó.
Nút Nén chặt thì khác: nó dồn các mảnh sát nhau hơn để rút ngắn sơ đồ.""",
    "xuat_file": """Các nút tải file nằm phía trên hình sơ đồ:
- PLT và ISO .cut: đưa vào máy vẽ, máy cắt.
- DXF: mở bằng phần mềm CAD để sửa tiếp.
- SVG: để xem trên trình duyệt hoặc in.
- ERP JSON: số liệu của đơn để đưa sang phần mềm quản lý.
- Xuất báo cáo SX: báo cáo khổ A4 cho tổ cắt.
Nên xem ô Kiểm định hình học ghi HỢP LỆ rồi hãy xuất file đem cắt.""",
    "so_phuong_an": """Nút So 3 mục tiêu (Pareto) ở mục 05 tính cùng một đơn theo ba cách rồi đặt cạnh nhau trong một bảng:
- Rẻ nhất: tính cả tiền vải lẫn tiền công mỗi bàn.
- Ít vải nhất: chỉ quan tâm số mét vải.
- Ít bàn cắt nhất: đỡ công trải và cắt, có thể tốn thêm vải.
Bảng ghi tổng vải, định mức, số bàn, hiệu suất, chi phí và phần chênh lệch để người dùng tự chọn.""",
    "chi_phi": """Tổng chi phí dự toán = số mét vải nhân giá vải, cộng số bàn nhân chi phí mỗi bàn.
Khi chạy từ file đề, giá vải và chi phí mỗi bàn là số giả định có sẵn trong phần mềm, vì đề không cho giá và trang không có ô nhập ở chế độ này. Vì vậy con số này chỉ để so các cách cắt với nhau, không dùng để báo giá thật.
Phần mềm không biết giá vải trên thị trường.""",
    "thieu_chi_tiet": """Thiếu chi tiết nghĩa là một cỡ không có chi tiết mà cỡ khác có, ví dụ cỡ khác có túi mà cỡ này không có.
Phần mềm báo cỡ nào thiếu chi tiết nào ở mục 01 và vẫn cho chạy với các chi tiết đang có. Người dùng nên kiểm lại file rập trước khi cắt, vì cắt xong mới phát hiện thiếu thì phải cắt bù.""",
    "ve_tro_ly": """Tôi là trợ lý AI, không phải nhân viên. Tôi có thể:
- Tóm tắt và giải thích kết quả đang mở, so hai sơ đồ hoặc so các lần chạy.
- Giải thích từ chuyên môn và chỉ cách dùng trang này.
- Ước tính số vải cho số lượng khác, dựa trên định mức của đơn đang mở.
Tôi không sửa đơn, không chạy lại, không xóa, không gửi file và không xem được đơn của người khác. Tôi có thể sai, nên hãy đối chiếu với số liệu gốc trên trang. Quyết định cắt vải là của người dùng.""",
}

# Ví dụ khi chưa có đơn nào mở. Số giả định, đã tính sẵn cho khớp nhau.
VI_DU_CHUNG: dict[str, str] = {
    "hieu_suat": "Giả sử sơ đồ dài 10 m trên khổ vải 1,5 m, tức 15 m² vải. Các chi tiết chiếm 12,6 m² thì hiệu suất là 84%, còn 2,4 m² là vải vụn.",
    "dinh_muc": "Giả sử đơn 800 cái dùng hết 760 m vải. Lấy 760 chia 800 thì định mức là 0,95 m mỗi cái. Đơn 1.000 cái cùng loại sẽ cần khoảng 950 m.",
    "so_do_la_gi": "Giả sử đơn đặt 60 cái cỡ S và 30 cái cỡ M. Một sơ đồ ghép 2 bộ cỡ S với 1 bộ cỡ M, trải 30 lớp, là cắt đủ cả đơn.",
    "lop_va_ban": "Giả sử một sơ đồ cần 100 lớp mà bàn chỉ trải được tối đa 60 lớp, thì phải chia làm 2 bàn, ví dụ 60 lớp rồi 40 lớp.",
    "huong_vai": "Vải nhung có lông mượt về một phía: nếu tay áo quay ngược với thân áo thì hai phần trông khác màu, nên phải chọn Tất cả 1 chiều hoặc Mỗi bộ 1 chiều. "
                 "Vải kate trơn thì chọn Tự do được.",
    "gioi_han": "Giả sử bàn cắt của xưởng chỉ dài 8 m thì nhập 8.000 vào ô chiều dài bàn cắt; phần mềm sẽ không xếp sơ đồ nào dài hơn 8 m.",
    "thoi_gian": "Để 2 giây và 8 sơ đồ khi muốn xem nhanh; để 20 giây và 15 sơ đồ khi chốt phương án đem cắt.",
    "chi_phi": "Giả sử dùng 700 m vải giá 60.000 đồng mỗi mét và 6 bàn, mỗi bàn 500.000 đồng: tiền vải 42.000.000 đồng, tiền bàn 3.000.000 đồng, tổng 45.000.000 đồng.",
}
