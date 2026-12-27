"""Phần giải thích soạn sẵn. Trợ lý chỉ được diễn đạt lại các đoạn này, không tự bịa cách dùng phần mềm.

Ví dụ bằng số của đơn đang mở do `so_lieu.vi_du` tính rồi ghép thêm vào, không viết số ví dụ ở đây.
"""
from __future__ import annotations

from web.app import STATIC_DIR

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
File đề là một file .json (mục File đề), chọn đề có sẵn hoặc tải file lên, gồm:
- W: khổ vải, tức bề rộng tấm vải, tính bằng mm.
- order: số lượng đặt của từng cỡ, ví dụ cỡ S bao nhiêu cái, cỡ M bao nhiêu cái.
- pieces: danh sách chi tiết rập. Mỗi chi tiết có tên (id), cỡ (size), số mảnh trong một bộ (quantity) và tọa độ các đỉnh (vertices) tính bằng mm.
Các ô người dùng chỉnh được trên trang:
- Mục Việc cần làm: lập kế hoạch cho cả đơn, hoặc chỉ xếp một sơ đồ với số bộ từng cỡ do mình nhập.
- Mục Giới hạn: số lớp tối đa trên một bàn trải, số bộ tối đa trên một sơ đồ, chiều dài bàn cắt.
- Mục Chiều hướng giác: tất cả 1 chiều, mỗi bộ 1 chiều, hoặc tự do; đặt được góc riêng cho từng chi tiết.
- Mục Thời gian tính: số giây cho mỗi sơ đồ và số sơ đồ thử tối đa.
Khổ vải và hình chi tiết lấy theo file đề, không sửa trên trang. Số lượng từng cỡ cũng lấy từ file nhưng sửa được ngay trong bảng ở mục File đề; bấm Về số trong file để lấy lại số gốc.
Ngoài ra còn thẻ Rập DXF của xưởng: nhận file rập DXF, tự gõ đơn hàng, giá vải và các quy tắc vải như canh sọc, độ co, vùng lỗi, nhiều cuộn.""",
    "dau_ra": """Sau khi chạy, trang cho ra:
- Hàng ô số ở trên cùng: hiệu suất trung bình, tổng vải và định mức, số bàn và sản lượng, kiểm định hình học.
- Danh sách sơ đồ: mỗi sơ đồ ghi các cỡ ghép trên đó, số lớp, chiều dài và hiệu suất. Bấm vào từng sơ đồ để xem hình.
- Hình sơ đồ: vị trí từng chi tiết trên vải, chỉnh tay được.
- Bảng Kế hoạch cắt (mỗi sơ đồ trải mấy bàn, mỗi bàn mấy lớp), bảng Chi tiết cắt theo size (số đặt, số cắt, chênh lệch) và Bảng chỉ tiêu gồm tám chỉ tiêu đề yêu cầu.
- Các nút tải file: File kết quả nộp (JSON đúng định dạng của đề), DXF, SVG, PLT, ISO .cut và Xuất báo cáo SX.""",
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
    "huong_vai": """Hướng vải quy định chi tiết được xoay thế nào khi xếp. Có ba chế độ ở mục Chiều hướng giác:
- Tất cả 1 chiều: mọi chi tiết quay cùng một hướng. Hợp với vải có lông, có tuyết hoặc hoa văn một chiều, vì quay ngược sẽ lệch màu hoặc ngược hình.
- Mỗi bộ 1 chiều: các chi tiết của cùng một sản phẩm quay cùng hướng, nhưng bộ này có thể ngược với bộ kia. Mỗi sản phẩm vẫn đều màu.
- Tự do: từng chi tiết được đặt xuôi (0 độ) hoặc ngược (180 độ). Hợp với vải trơn, hai chiều như nhau.
Càng tự do thì càng dễ lồng các chi tiết vào nhau, nên thường tốn ít vải hơn. Phần mềm không biết xưởng dùng loại vải nào, nên người dùng phải tự chọn cho đúng.""",
    "gioi_han": """Ba giới hạn ở mục Giới hạn mô tả điều kiện của xưởng:
- Số lớp tối đa trên một bàn trải: dao cắt chịu được chồng vải dày tới đâu. Tăng lên thì ít bàn hơn.
- Số bộ tối đa trên một sơ đồ: ghép được tối đa bao nhiêu sản phẩm trên một sơ đồ. Tăng lên thì dễ xếp khít hơn, nhưng sơ đồ dài hơn và tính lâu hơn.
- Chiều dài bàn cắt: sơ đồ không được dài hơn bàn.
Phần mềm điền sẵn số đề xuất theo từng đơn. Người dùng sửa ô nào thì phần mềm giữ đúng số đó; xóa trống ô thì phần mềm tự đề xuất lại.""",
    "thoi_gian": """Mục Thời gian tính có hai ô:
- Giây / sơ đồ và Số sơ đồ thử tối đa. Khi lập kế hoạch cho cả đơn, hai số này nhân với nhau ra tổng thời gian máy được tính: mặc định 6 giây và 8 sơ đồ thì chờ khoảng 40 giây. Máy tự chia thời gian đó, sơ đồ nào ăn nhiều vải thì được xếp lâu hơn, nên số sơ đồ thử thật có thể nhiều hơn số ở ô này.
- Khi chỉ xếp một sơ đồ thì chỉ dùng ô Giây / sơ đồ.
Tăng ô nào thì thời gian chờ cũng tăng theo. Cho lâu hơn thì thường khít hơn, nhưng lợi thêm ít dần. Nên chạy nhanh trước để xem, rồi tăng thời gian khi chốt.""",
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
2. Một mô hình học máy nhỏ (cây quyết định, học sẵn) đoán trước chiều dài của các cách ghép chưa xếp thử, để chọn cách đáng thử trước và bớt thời gian. Nó chỉ gợi ý thứ tự thử, không quyết định vị trí mảnh nào.
3. Với cách ghép được chọn, lõi hình học xếp thật các chi tiết cho khít nhất trong số giây đã chọn. Phần này tính bằng hình học chính xác, không phải AI.
4. Bộ tối ưu chọn vài sơ đồ và số lớp của từng sơ đồ, để cắt đúng số lượng từng cỡ với ít vải nhất.
5. Bộ kiểm tính lại toàn bộ rồi mới hiện kết quả.
Kết quả là cách tốt nhất tìm được trong thời gian cho phép, chưa chắc là tốt nhất có thể. Chạy lại có thể ra kết quả hơi khác.
Vậy AI có mặt ở hai chỗ: mô hình nhỏ gợi ý cách ghép nên thử, và trợ lý hỏi đáp này. Trợ lý chỉ đọc kết quả để giải thích, không tham gia xếp hay tính số liệu.""",
    "giam_vai": """Các cách có thể giúp bớt vải, xếp từ dễ làm nhất:
1. Tăng số giây mỗi sơ đồ và số sơ đồ thử tối đa ở mục Thời gian tính. Không phải đổi gì ở xưởng, chỉ chờ lâu hơn.
2. Tăng số bộ tối đa trên một sơ đồ hoặc chiều dài bàn cắt ở mục Giới hạn, nếu xưởng cho phép. Ghép nhiều bộ thì có nhiều mảnh nhỏ để lấp khe hơn.
3. Chọn chế độ hướng tự do hơn ở mục Chiều hướng giác, nếu loại vải cho phép.
4. Chỉnh tay hoặc bấm Nén chặt cho sơ đồ dùng nhiều vải nhất.
Phải chạy lại mới biết giảm được bao nhiêu. Nên đổi từng thứ một để biết cái nào có tác dụng.""",
    "chay_don": """Các bước chạy một đơn, làm từ trên xuống ở cột trái:
1. Mục File đề: chọn một đề có sẵn, hoặc tải file .json của mình lên. Trang hiện ngay khổ vải và số lượng từng cỡ để kiểm lại.
2. Mục Việc cần làm: để Kế hoạch cả đơn. Chỉ muốn thử một sơ đồ với số bộ tự chọn thì bấm Một sơ đồ theo tỷ lệ.
3. Mục Giới hạn: phần mềm đã điền sẵn. Sửa nếu xưởng có mức khác, ví dụ bàn cắt ngắn hơn.
4. Mục Chiều hướng giác: chọn theo loại vải. Chưa chắc thì để Mỗi bộ 1 chiều.
5. Mục Thời gian tính: để số nhỏ khi muốn xem nhanh, tăng lên khi chốt.
6. Bấm Chạy chia đơn & giác ở cuối cột trái rồi chờ. Kết quả hiện ở bên phải.
Sau đó bấm vào từng sơ đồ để xem hình, chỉnh tay nếu cần, rồi tải file để cắt.""",
    "doi_gioi_han": """Trợ lý không tự đổi được, người dùng làm như sau:
1. Sửa ô tương ứng ở mục Giới hạn, hoặc chọn chế độ khác ở mục Chiều hướng giác.
2. Bấm Chạy chia đơn & giác ở cuối cột trái để tính lại. Sửa ô mà không chạy lại thì kết quả bên phải vẫn là của lần trước.
3. Hỏi trợ lý so hai lần chạy để biết tốn thêm hay đỡ được bao nhiêu vải.
Siết giới hạn (ít lớp hơn, bàn ngắn hơn) thường làm tăng số bàn hoặc tốn thêm vải.""",
    "xoa": """Trang này không có nút xóa đơn hay xóa sơ đồ. Các sơ đồ đi cùng nhau mới cắt đủ số lượng, nên bỏ một sơ đồ thì đơn sẽ thiếu sản phẩm.
Muốn cách chia khác thì đổi giới hạn ở mục Giới hạn hoặc hướng ở mục Chiều hướng giác rồi chạy lại; mỗi lần chạy cho ra bộ sơ đồ mới thay cho bộ cũ.""",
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
- File kết quả nộp: file JSON đúng định dạng của đề, có số lớp từng bàn và tọa độ từng chi tiết. Phần mềm kiểm lại lần cuối, còn lỗi thì không cho xuất. Chỉ có khi chạy Kế hoạch cả đơn từ file đề.
- PLT và ISO .cut: đưa vào máy vẽ, máy cắt.
- DXF: mở bằng phần mềm CAD để sửa tiếp.
- SVG: để xem trên trình duyệt hoặc in.
- Xuất báo cáo SX: báo cáo khổ A4 cho tổ cắt, gồm bảng chỉ tiêu và hình từng sơ đồ.
- ERP JSON: số liệu để đưa sang phần mềm quản lý, chỉ hiện ở thẻ Rập DXF của xưởng.
Nên xem ô Kiểm định hình học ghi HỢP LỆ rồi hãy xuất file đem cắt.""",
    "so_phuong_an": """Nút So 3 mục tiêu (Pareto) ở cuối cột trái tính cùng một đơn theo ba cách rồi đặt cạnh nhau trong một bảng:
- Rẻ nhất: tính cả tiền vải lẫn tiền công mỗi bàn.
- Ít vải nhất: chỉ quan tâm số mét vải.
- Ít bàn cắt nhất: đỡ công trải và cắt, có thể tốn thêm vải.
Bảng ghi tổng vải, định mức, số bàn, hiệu suất, chi phí và phần chênh lệch để người dùng tự chọn.""",
    "chi_phi": """Tổng chi phí = số mét vải nhân giá vải, cộng số bàn nhân chi phí mỗi bàn.
Khi chạy từ file đề, trang không hiện chi phí vì đề không cho giá. Muốn ước tính thì tự lấy số mét vải và số bàn nhân với giá của xưởng.
Ở thẻ Rập DXF của xưởng thì có ô nhập giá vải và chi phí bàn, và trang hiện tổng chi phí dự toán theo giá đó.
Phần mềm không biết giá vải trên thị trường.""",
    "noi_vai": """Điểm nối vải là chỗ nên nối khi đang trải mà cuộn vải hết giữa chừng. Người trải phải chồng đầu cuộn mới lên đầu cuộn cũ một đoạn (gọi là đoạn gối) để chi tiết nằm ngang chỗ nối vẫn được cắt nguyên vẹn. Đoạn gối càng dài thì càng phí vải.
Phần mềm làm gì: quét dọc sơ đồ, gợi ý tối đa 3 vị trí cần đoạn gối ngắn nhất, cách hai đầu sơ đồ ít nhất 25 cm. Vị trí không cắt qua chi tiết nào gọi là khe sạch, gần như không phải gối.
Cách xem: mở một sơ đồ rồi đánh dấu ô Điểm nối vải ở hàng nút trên hình. Hình hiện các vạch SPLICE #1, #2, #3, số 1 là tốt nhất, kèm số mảnh mà vạch đi qua.
Đây là gợi ý cho người trải vải, không làm đổi sơ đồ và không tính vào tổng vải.
Cần phân biệt: phần mềm không ghép hay nối hai chi tiết rập lại với nhau; mỗi chi tiết luôn được cắt nguyên miếng.""",
    "quy_tac_vai": """Ở thẻ Rập DXF của xưởng, mục Quy tắc & Tối ưu nâng cao có các quy tắc cho từng loại vải. File đề chung kết không dùng các quy tắc này.
- Canh sợi: 2 chiều, 1 chiều, nghiêng nhẹ vài độ, cùng chiều mỗi áo, 4 chiều hoặc xoay tự do.
- Bù độ co: vải co khi giặt thì rập được phóng to trước để giặt xong vừa đúng cỡ.
- Khe riêng: chừa thêm khoảng trống quanh chi tiết dễ tưa mép.
- Ép keo: các chi tiết cần ép keo được gom liền thành một khối.
- Chống lệch màu: chi tiết của cùng một áo nằm gần nhau theo chiều dài vải.
- Canh sọc, caro: khai khoảng lặp của sọc, các chi tiết cùng nhóm phải trùng sọc.
- Vùng lỗi vải: khai ô chữ nhật bị lỗi, phần mềm không đặt chi tiết lên đó.
- Nhiều cuộn vải khác khổ, khác độ co: chia đơn theo từng nhóm cuộn.
- Vải chính, vải lót và keo: lập kế hoạch cùng một lúc, số áo khớp nhau.
Càng nhiều quy tắc thì càng khó xếp khít, nên thường tốn vải hơn.""",
    "duong_cat": """Ô Đường cắt ở hàng nút trên hình sơ đồ vẽ thứ tự đầu cắt của máy đi qua các chi tiết. Có ba lựa chọn:
- Tắt: không vẽ.
- Trước: cắt lần lượt theo thứ tự gốc của sơ đồ, khi phần mềm chưa sắp lại.
- Sau: thứ tự đã được phần mềm sắp lại để đầu cắt bớt chạy không, tức là bớt di chuyển lúc dao đang nhấc lên.
Trên hình, số là thứ tự cắt, chấm tròn là chỗ dao bắt đầu cắt, mũi tên là đoạn dao chạy không. Dòng Dao chạy không cho biết quãng đường này giảm từ bao nhiêu xuống bao nhiêu milimét.
Việc này chỉ giúp máy cắt xong nhanh hơn. Vị trí chi tiết và lượng vải không đổi. File ISO .cut dùng thứ tự đã sắp lại.""",
    "mot_so_do": """Có hai việc ở mục Việc cần làm:
- Kế hoạch cả đơn: phần mềm tự chia cỡ, tính số sơ đồ, số lớp, số bàn để cắt đúng số lượng đặt.
- Một sơ đồ theo tỷ lệ: người dùng nhập số bộ từng cỡ, phần mềm chỉ xếp đúng một sơ đồ đó và báo chiều dài, hiệu suất. Nút Phần mềm gợi ý điền số bộ theo tỷ lệ các cỡ trong đơn.
Cách thứ hai dùng để thử nhanh một cách ghép; nó không cho biết cắt cả đơn hết bao nhiêu vải và không xuất được File kết quả nộp.""",
    "thieu_chi_tiet": """Thiếu chi tiết nghĩa là một cỡ không có chi tiết mà cỡ khác có, ví dụ cỡ khác có túi mà cỡ này không có.
Phần mềm báo cỡ nào thiếu chi tiết nào ở mục File đề và vẫn cho chạy với các chi tiết đang có. Người dùng nên kiểm lại file rập trước khi cắt, vì cắt xong mới phát hiện thiếu thì phải cắt bù.""",
    "quy_trinh_cat": """Cắt theo kế hoạch của phần mềm thì dùng tất cả các sơ đồ đã ra, không chọn một sơ đồ, vì chúng ghép lại mới đủ số lượng từng cỡ. Với mỗi sơ đồ:
1. Xem hình và chắc rằng ô Kiểm định hình học ghi HỢP LỆ, rồi tải file cho máy vẽ hoặc máy cắt.
2. Trải vải dài bằng chiều dài sơ đồ, đủ số lớp ghi ở sơ đồ đó. Sơ đồ có nhiều bàn thì chia số lớp ra từng bàn.
3. Cắt cả chồng một lượt, rồi gom chi tiết theo từng cỡ.
Cắt xong mọi sơ đồ thì đối chiếu với bảng Chi tiết cắt theo size. Nên cắt sơ đồ nhiều lớp trước, vì chiếm phần lớn số lượng.
Muốn ít lần trải hơn thì chạy So 3 mục tiêu và xem cách Ít bàn cắt nhất. Phần mềm chưa tính vải hao ở hai đầu bàn và lỗi vải, nên xưởng cần cộng thêm theo thực tế của mình.""",
    "thuat_toan_xep": """Phần xếp chi tiết lên vải (lõi hình học, viết bằng C++) làm bốn bước cho mỗi sơ đồ:
1. Lập bảng va chạm: với mỗi cặp chi tiết, tính sẵn vùng mà nếu đặt chi tiết thứ hai vào đó thì hai chi tiết chồng nhau (gọi là NFP). Nhờ vậy, kiểm chồng nhau chỉ còn là xem một điểm nằm trong hay ngoài vùng, nên thử được rất nhiều vị trí mỗi giây.
2. Dựng bản đầu: xếp các mảnh lớn thành từng hàng, rồi đổi chỗ mảnh giữa các hàng để tìm cách ngắn hơn. Lúc đầu máy chấp nhận cả vài bước đổi xấu đi để khỏi kẹt, về sau thì khắt khe dần (gọi là luyện kim). Mảnh nhỏ được chèn vào chỗ trống sau. Đơn không hợp xếp hàng thì máy xếp khít một khối nhỏ rồi lặp lại khối đó; máy thử cả hai kiểu trên sơ đồ ngắn rồi dùng kiểu hợp với đơn.
3. Ép ngắn: cắt bớt một chút chiều dài, một số mảnh sẽ chồng nhau; máy dời từng mảnh tới chỗ ít chồng nhất cho tới khi hết chồng. Cặp mảnh nào chồng mãi thì bị phạt nặng dần để buộc phải tìm chỗ khác (gọi là tìm kiếm cục bộ có dẫn hướng). Gỡ được thì giữ bản ngắn hơn rồi ép tiếp, không gỡ được thì quay về bản trước. Khi kẹt, máy tạm nhận bản dài hơn khoảng 1 mm để tìm lối khác, nhưng luôn giữ lại bản tốt nhất.
4. Kiểm lại trên hình gốc bằng hình học chính xác.
Nhiều luồng máy tính cùng làm với điểm xuất phát khác nhau rồi giữ bản ngắn nhất. Bản đang giữ luôn là bản hợp lệ, nên dừng lúc nào cũng dùng được; cho thêm thời gian thì thường khít hơn.
Phần này không dùng AI và không dùng ảnh, chỉ dùng tọa độ các đỉnh.""",
    "thuat_ngu": """Các từ kỹ thuật dùng trong phần mềm này:
- Luyện kim (mô phỏng luyện kim): một cách tìm kiếm của máy tính, đặt tên theo việc kim loại nguội dần. Lúc đầu máy chấp nhận cả bước đổi làm sơ đồ dài hơn để khỏi kẹt ở một cách xếp tầm thường, về sau chỉ nhận bước làm ngắn hơn.
- NFP: vùng cấm đặt mảnh. Đặt mảnh thứ hai vào vùng này thì nó chồng lên mảnh thứ nhất.
- Tìm kiếm cục bộ có dẫn hướng: dời từng mảnh tới chỗ ít chồng hơn; cặp mảnh hay chồng nhau bị phạt nặng dần để buộc phải tìm chỗ khác.
- Cây quyết định: mô hình học máy hỏi lần lượt vài câu về hình rập và cách ghép cỡ rồi đoán chiều dài sơ đồ chưa xếp.
- Hồi quy: đoán một con số từ các số đã đo. Phần báo giá nhanh dùng cách này để đoán chiều dài sơ đồ.
- Sinh cột: khi có quá nhiều cách ghép cỡ, không liệt kê hết mà chỉ thêm dần cách nào có khả năng giảm vải.
- CP-SAT: bộ giải của Google OR-Tools, chọn các sơ đồ và số lớp sao cho cắt đúng số lượng với ít vải nhất.
- Pareto: đặt các phương án cạnh nhau theo nhiều mục tiêu, mỗi phương án hơn ở một mặt.
- Lệch Y (Y-band): chi tiết cùng cỡ nằm trải rộng theo khổ vải thì dễ chênh màu giữa biên và giữa vải.
- SPLICE: vạch chỉ vị trí nên nối vải.""",
    "thuat_toan_chia_don": """Phần chia đơn quyết định cần những sơ đồ nào và mỗi sơ đồ trải bao nhiêu lớp. Máy làm ba chặng trong tổng thời gian đã cho:
1. Chặng sơ đồ ngắn: xếp nhanh các sơ đồ ít bộ, để sớm có một kế hoạch dùng được và biết loại hàng này xếp khít tới đâu.
2. Chặng sơ đồ dài: có rất nhiều cách ghép cỡ, ví dụ 3 bộ S với 2 bộ M. Mô hình học máy đoán chiều dài của từng cách, bộ giải chọn cách hứa hẹn nhất, lõi hình học xếp thật, rồi lấy số đo thật sửa lại phần đoán và chọn tiếp.
3. Chặng dồn sức: thời gian còn lại dành cho các sơ đồ đang ăn nhiều vải nhất trong kế hoạch tốt nhất. Máy xếp lại, ép chặt thêm, hoặc đổi cỡ một bộ để có sơ đồ mới khít hơn.
Trong lúc đó bộ giải quy hoạch nguyên (CP-SAT của Google OR-Tools) liên tục chọn lại trên mọi sơ đồ đã xếp thật: lấy những sơ đồ nào, mỗi sơ đồ mấy lớp, sao cho mỗi cỡ cắt đúng bằng số đặt, không vượt giới hạn và tổng vải ít nhất.
Máy tính "giá" của từng cỡ, tức một bộ cỡ đó đang đáng bao nhiêu mét vải, để biết nên dồn thời gian cho cách ghép nào.
Kế hoạch cuối chỉ dùng sơ đồ đã xếp thật và qua bộ kiểm, không dùng số đoán. Trang báo giá nhanh dùng cách gọn hơn, chỉ thử vài sơ đồ, nên số vải thường nhỉnh hơn khi chạy đủ.""",
    "do_tin_cay": """Cần tách hai chuyện: kết quả có đúng không, và có phải tốt nhất không.
Đúng hay không thì kiểm được:
- Mỗi kết quả đều qua bộ kiểm tính lại từ tọa độ gốc: không chồng, không ra ngoài vải, đúng hướng, đủ số lượng. Không đạt thì không ghi HỢP LỆ.
- Nhóm còn viết một bộ kiểm thứ hai theo đúng mục 6 của đề, không dùng chung mã với bộ kiểm trên. Đã chạy 11 đơn của đề, mỗi đơn 3 chế độ hướng, tổng 33 kết quả: cả 33 đều đạt. Bộ kiểm này cũng bắt được các kết quả cố ý làm hỏng như dời mảnh cho chồng nhau, thêm lớp cho dư số lượng, xoay mảnh sai chiều.
Tốt nhất hay không thì không bảo đảm được: máy tìm trong thời gian có hạn nên chạy lại có thể khác một chút, và không có bằng chứng rằng không còn cách nào ít vải hơn.
Điều chưa kiểm chứng: chưa cắt thử trên vải thật ở xưởng, và chưa so trực tiếp với phần mềm thương mại trên cùng các đơn này.""",
    "kha_nang_toi_da": """Hiệu suất cao nhất có thể là bao nhiêu:
- 100% là không thể, vì chi tiết có đường cong luôn để lại khe. Mức cao nhất có thể của từng đơn thì chưa ai tính được chính xác: bài toán này thuộc loại chưa có cách nào vừa nhanh vừa chắc chắn ra cách xếp tốt nhất khi có nhiều mảnh. Vì vậy chỉ nói được mức đã đạt khi thử, không nói được mức trần.
- Mức đạt được phụ thuộc nhiều vào hình chi tiết và chế độ hướng, nên phải xem theo từng loại, không có một con số chung.
Quy mô đã thử: đơn từ 105 đến 1.330 sản phẩm, 1 đến 4 cỡ, 4 đến 23 loại chi tiết, chi tiết tới 119 đỉnh.
Giới hạn của phần mềm:
- Tối đa 50 bộ trên một sơ đồ. File đề tối đa 32 MB.
- Máy chủ giữ 32 kết quả gần nhất, kết quả cũ hơn phải chạy lại.
- Theo đề, chi tiết chỉ xoay 0 hoặc 180 độ và không lật mặt, nên không khai thác được góc khác dù có thể khít hơn.
- Tính lâu hơn thì khít hơn nhưng lợi thêm ít dần.""",
    "mo_hinh_ai": """Có hai mô hình AI, làm hai việc khác nhau:
1. Mô hình đoán chiều dài sơ đồ: cây quyết định (LightGBM), nhỏ, chạy ngay trên máy tính thường. Nhóm cho nó học trước từ các sơ đồ đã xếp thật của những đơn tập. Khi chạy một đơn, máy đo các sơ đồ vừa xếp của chính đơn đó để chỉnh lại phần đoán. Nó nhìn hình rập và cách ghép cỡ để đoán sơ đồ sẽ phủ kín vải tới đâu. Nó chỉ giúp chọn cách ghép đáng thử. Đoán sai thì tốn thêm lượt thử, không làm kết quả sai, vì kế hoạch cuối chỉ dùng sơ đồ đã xếp thật.
2. Trợ lý hỏi đáp này: mô hình ngôn ngữ Muse Glimmer 1.5, 30 tỉ tham số, chạy trên máy chủ riêng nên câu hỏi và số liệu đơn không gửi cho dịch vụ AI bên ngoài. Trợ lý chỉ đọc số do phần mềm tính sẵn. Mỗi câu trả lời được máy dò lại: có con số nào không nằm trong dữ liệu thì phải viết lại; viết lại 2 lần vẫn sai thì hiện câu dự phòng.
Khi chọn mô hình, nhóm hỏi thử 15 câu mới về đơn hàng: Muse đúng 15, Qwen3.8 27B đúng 14, Qwen4 35B đúng 11. 15 câu là ít, đủ để chọn mô hình nhưng chưa đủ để nói tỉ lệ đúng chung.
Giới hạn của trợ lý: nhớ 4 lượt hỏi gần nhất, câu dài mất 5 đến 20 giây, có thể giải thích chưa trúng ý dù số đúng.""",
    "vi_sao_cach_nay": """Vì sao không để AI xếp luôn: xếp rập đòi chính xác tới phần trăm milimét, chồng nhau một chút là hỏng cả lớp vải. Mô hình học máy chỉ đoán gần đúng, nên vị trí phải do hình học tính và kiểm được.
Vì sao không thử hết mọi cách: một sơ đồ có hàng chục đến hàng trăm mảnh, số cách sắp xếp quá lớn, nên phải tìm kiếm có định hướng.
Vì sao tách làm hai phần chia đơn và xếp: chọn ghép cỡ là bài toán số nguyên, có bộ giải chuyên dụng; xếp mảnh là bài toán hình học. Tách ra thì mỗi phần dùng đúng công cụ, rồi lặp qua lại để số liệu của phần xếp sửa cho phần chia.
Nhóm đã đo đổi lõi xếp trước khi chọn: trên 12 mã hàng khác với đơn của đề, mỗi mã 3 lần chạy, tổng 1.008 lượt, lõi hiện tại phủ vải cao hơn lõi cũ 1,84 điểm phần trăm khi mảnh được xoay ngược từng cái, 3,08 điểm khi tất cả 1 chiều và 3,99 điểm khi mỗi bộ 1 chiều, ở mức 4 giây mỗi sơ đồ.
Bản lõi sáng 27/12 (thêm bước tạm nhận bản dài hơn để thoát chỗ kẹt) được đo với bản liền trước trên 11 đơn của đề, 3 chế độ hướng, 10 phút mỗi đơn, máy 4 luồng: hiệu suất trung bình tăng 0,23 điểm phần trăm, sai số chuẩn 0,08, khít hơn ở 22 trên 33 kết quả. Riêng chế độ Tự do, mức tăng 0,14 nhỏ hơn sai số nên chưa kết luận được.""",
    "ve_tro_ly": """Tôi là trợ lý AI, không phải nhân viên. Tôi có thể:
- Tóm tắt và giải thích kết quả đang mở, so hai sơ đồ hoặc so các lần chạy.
- Giải thích từ chuyên môn và chỉ cách dùng trang này.
- Ước tính số vải cho số lượng khác, dựa trên định mức của đơn đang mở.
Tôi không sửa đơn, không chạy lại, không xóa, không gửi file và không xem được đơn của người khác. Tôi có thể sai, nên hãy đối chiếu với số liệu gốc trên trang. Quyết định cắt vải là của người dùng.""",
}

# Ví dụ khi chưa có đơn nào mở. Số giả định, đã tính sẵn cho khớp nhau.
# Web từ chiều 26/12 đổi tên các mục và có thêm khung Các phương án. Trang cũ thì giữ nguyên lời ở trên.
DOI_TEN = (
    ("ục File đề", "ục Đề và đơn hàng"), ("ục Giới hạn", "ục Giới hạn của xưởng"), ("ục Chiều hướng giác", "ục Cách giác"), ("ục Thời gian tính", "ục Cách giác"),
    ("ô Kiểm định hình học ghi HỢP LỆ", "nhãn ở khung 8 chỉ tiêu ghi HỢP LỆ"),
    ("- Hàng ô số ở trên cùng: hiệu suất trung bình, tổng vải và định mức, số bàn và sản lượng, kiểm định hình học.",
     "- Khung 8 chỉ tiêu ở trên cùng: số sơ đồ, số bàn trải, chiều dài và hiệu suất từng sơ đồ, tổng vải, định mức, vải thừa, thời gian xử lý; kèm nhãn HỢP LỆ khi đạt kiểm tra.\n"
     "- Khung Các phương án: tối đa 4 cách cắt cho cùng đơn, bấm để đổi qua lại."),
    (" và Bảng chỉ tiêu gồm tám chỉ tiêu đề yêu cầu", ""), ("- Giây / sơ đồ: thời gian máy", "- Giây tính mỗi sơ đồ: thời gian máy"),
)
THAY_MOI = {
    "khe_ho": """Ô Khe giữa các chi tiết (mm) ở mục Giới hạn của xưởng đặt khoảng trống nhỏ nhất giữa hai chi tiết, từ 0 đến 20 mm.
Để 0 (mặc định) là cho các chi tiết chạm nhau nhưng không chồng lên nhau, đúng như đề. Khi đó phần mềm chỉ chừa 0,001 mm để bộ kiểm phân biệt được chạm và chồng, nhỏ hơn sai số cho phép của đề là 0,01 mm.
Tăng khe khi dao cắt cần chỗ để không phạm sang chi tiết bên cạnh. Khe càng rộng thì càng tốn vải.
Khung 8 chỉ tiêu ghi khe nhỏ nhất đo được trong các sơ đồ.""",
    "so_phuong_an": """Chạy từ file đề thì trang có sẵn khung Các phương án, tối đa 4 cách cắt (PA 1 đến PA 4) cho cùng đơn. Cách nào cũng cắt đúng số lượng từng cỡ và đã qua bộ kiểm.
- Mỗi thẻ ghi hiệu suất, tổng vải, số sơ đồ, số bàn và số mét tốn thêm so với cách ít vải nhất. Trang mở sẵn cách có hiệu suất cao nhất.
- Bấm một thẻ để xem hình, chỉnh tay và tải file theo cách đó. Mỗi phương án giữ riêng phần chỉnh tay.
- Muốn đỡ tốn vải thì chọn thẻ ghi Hiệu suất cao nhất. Muốn đỡ công trải và cắt thì xem thẻ ghi Ít bàn nhất, đổi lại có thể tốn thêm ít vải.
Ngoài ra còn nút So 3 mục tiêu (Pareto) ở cuối cột trái: tính lại đơn theo ba mục tiêu rẻ nhất, ít vải nhất, ít bàn cắt nhất rồi đặt cạnh nhau trong một bảng.""",
}
# Web từ 16:46 ngày 26/12: xoay mảnh ngay trên hình, thu phóng bằng chuột, toàn màn hình.
SUA_TAY_MOI = """Cách chỉnh tay một chi tiết:
1. Bấm chọn chi tiết trên hình sơ đồ.
2. Kéo chuột để dời, hoặc dùng phím mũi tên để dời 1 mm, giữ Shift thì dời 10 mm.
3. Xoay: phím R quay ngược 180°, phím Q và E xoay sang góc được phép kế tiếp; cũng có các nút xoay trên thanh công cụ. Ở chế độ Mỗi bộ 1 chiều thì phải xoay cả bộ: dùng nút Xoay bộ 180° hoặc phím R.
Phần mềm kiểm lại chồng lấn sau mỗi lần sửa. Bấm Hoàn tác (Ctrl+Z) để lùi lại, tối đa 50 bước; bấm Đặt lại gốc để bỏ hết các chỗ đã sửa.
Xem cho rõ: lăn chuột để phóng to hay thu nhỏ quanh con trỏ, kéo nền để di chuyển, nhấp đúp một chi tiết để soi gần, nhấp đúp nền để về vừa khung, phím F để bật hoặc tắt toàn màn hình."""
# Web từ sáng 27/12: thẻ phương án mang tên đặc trưng, có khu Chi phí & báo giá và khu Kiểm định file, xem máy tính trực tiếp.
PHUONG_AN_MOI = """Chạy từ file đề thì trang có sẵn khung Các phương án, tối đa 4 cách cắt cho cùng đơn. Cách nào cũng cắt đúng số lượng từng cỡ và đã qua bộ kiểm.
- Mỗi thẻ mang tên theo điểm mạnh: Hiệu suất cao nhất, Ít bàn nhất, Rẻ nhất, Cân bằng, Bàn ngắn, Xấp mỏng hoặc Dự phòng. Một cách đứng đầu nhiều mặt thì mang nhiều tên.
- Trên thẻ có hiệu suất, tổng vải, số bàn, chi phí theo giá vải và giá bàn đang đặt; số nhỏ bên dưới là chênh lệch so với cách hiệu suất cao nhất. Trang mở sẵn cách có hiệu suất cao nhất.
- Bấm một thẻ để xem hình, chỉnh tay và tải file theo cách đó. Mỗi phương án giữ riêng phần chỉnh tay.
- Muốn đỡ tốn vải thì chọn Hiệu suất cao nhất. Muốn đỡ công trải và cắt thì chọn Ít bàn nhất. Bàn cắt của xưởng ngắn thì xem Bàn ngắn; vải khó cắt dày thì xem Xấp mỏng.
Ở khu Chi phí & báo giá có ba thanh kéo số bàn, số lớp và chiều dài bàn: kéo tới mức mong muốn rồi bấm Mở phương án này để thêm một cách nữa."""
CHI_PHI_MOI = """Khu Chi phí & báo giá (nút ở đầu trang) tính giá vốn cắt một cái: tổng mét vải nhân giá vải, cộng số bàn nhân chi phí mỗi bàn, rồi chia cho số cái.
- Kéo giá vải hoặc chi phí mỗi bàn thì giá đổi ngay, không phải chạy lại. Có ô công may, phụ liệu và lãi để ra giá báo khách, và nút Chép báo giá.
- Giá ban đầu, 60.000 đồng một mét vải và 500.000 đồng một bàn, chỉ là giá mẫu. Xưởng cần nhập giá thật.
- Đơn chưa tròn lớp thì trang gợi ý thêm hoặc bớt vài cái để giá mỗi cái giảm. Nhập giá khách muốn thì trang chỉ ra cần đổi gì mới đạt.
Đề của cuộc thi không cho giá, nên đừng coi số tiền này là chi phí thật."""
THOI_GIAN_MOI = """Mục Thời gian tính có hai ô:
- Giây tính mỗi sơ đồ và Số lượt tính. Khi lập kế hoạch cho cả đơn, hai số này nhân với nhau ra tổng thời gian máy được tính: mặc định 6 giây và 18 lượt thì chờ khoảng 1 phút rưỡi đến 2 phút. Máy tự chia thời gian đó, sơ đồ nào ăn nhiều vải thì được xếp lâu hơn.
- Trong lúc chạy, trang vẽ tổng vải giảm dần. Thấy đủ tốt thì bấm Đủ rồi để dừng và dùng ngay bản tốt nhất đang có.
- Khi chỉ xếp một sơ đồ thì chỉ dùng ô Giây tính mỗi sơ đồ.
Cho lâu hơn thì thường khít hơn, nhưng lợi thêm ít dần. Nên chạy nhanh trước để xem, rồi tăng thời gian khi chốt."""
_TRANG = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
if 'id="rot-control"' in _TRANG:
    THAY_MOI["sua_tay"] = SUA_TAY_MOI
if 'id="khu-bao-gia"' in _TRANG:
    THAY_MOI |= {"so_phuong_an": PHUONG_AN_MOI, "chi_phi": CHI_PHI_MOI, "thoi_gian": THOI_GIAN_MOI}
    DOI_TEN = (("Mục Chiều hướng giác", "Ô Chiều hướng"), ("mục Chiều hướng giác", "ô Chiều hướng"), ("số sơ đồ thử tối đa", "số lượt tính"),
               *((c, m) for c, m in DOI_TEN if "Cách giác" not in m))
if 'id="phuong-an-ds"' in _TRANG:
    for _k, _v in KIEN_THUC.items():
        for _cu, _moi in DOI_TEN:
            _v = _v.replace(_cu, _moi)
        KIEN_THUC[_k] = THAY_MOI.get(_k, _v)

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
    "noi_vai": "Giả sử đường nối cắt ngang một thân trước dài 70 cm thì hai đầu vải phải gối nhau 70 cm. Dời đường nối tới khe giữa hai chi tiết thì gần như không phải gối.",
}
