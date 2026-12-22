# Đo rẻ trước, chạy đủ 1000 đề sau

**Chưa nên chạy đủ 1000 đề ngay. Nên dành 22–24/12 cho vài phép thử rẻ, rồi chỉ đưa 1–2 thay đổi sống sót vào lần chạy lớn.** Mốc trung bình trên 90% không khả thi trước vòng chung kết 26–27/12: kể cả khi *mọi* đề đều xếp thêm được một bộ, trung bình cũng chỉ lên 87,54%. Mục tiêu thực tế hơn là khoảng 83,5–85,5% (ước lượng, chưa đo). AI có chỗ dùng, nhưng hợp nhất là lúc phát triển: dò tham số, dự đoán lượt chạy nào nên bỏ sớm, và nhờ mô hình ngôn ngữ đề xuất một hàm nhỏ. Bằng chứng hiện có không ủng hộ việc để AI xếp thay thuật toán. Có một việc nên làm trước mọi cải tiến mật độ: xử lý lỗi góc 180° của trang chấm thử, vì lỗi này có thể làm cả bài nộp về 0 bộ. **Mức lợi của mọi ý tưởng mới dưới đây trên solver của đội đều chưa được đo.** Thứ tự ưu tiên là khuyến nghị, team chốt.

Nhãn bằng chứng dùng trong bài:

| Nhãn | Nghĩa |
|---|---|
| **[Đo]** | Đã đo trong repo của đội |
| **[Đọc]** | Đọc trực tiếp từ nguồn gốc (mã nguồn, tài liệu dự án) |
| **[Trích]** | Chỉ thấy qua đoạn trích của công cụ tìm kiếm, vì arXiv và phần lớn nhà xuất bản bị chặn. Chưa kiểm chứng |
| **[Tính]** | Tự tính từ dữ liệu có sẵn |
| **[Suy luận]** | Nhận định, chưa có số đo |

## Mốc 90% vướng ở việc làm tròn xuống, không chỉ ở thuật toán

Solver hiện đạt 19,087 bộ/đề, dùng 82,40% vải, và một bộ trung bình chiếm 5,14% tấm **[Đo]** ([CSV 1000 đề](../results/pc_8t_spoon2_duoi8.csv)). Vì chỉ tính bộ đủ mảnh, phần vải lẻ chưa đủ một bộ bị mất trắng. Muốn đạt trung bình 90% phải thêm khoảng 1,48 bộ ở mỗi đề. Chỉ 14,4% số đề vượt 90% khi thêm đúng một bộ **[Tính]**.

Nếu gọi *mật độ liên tục* là tỉ lệ vải dùng được trước khi làm tròn xuống số bộ nguyên, thì trung bình 90% đòi hỏi mật độ khoảng 92,5–93% trên mọi đề **[Tính]**. Để so sánh, sparrow (chương trình xếp hình mã mở mạnh, dùng làm chuẩn) đạt trung bình 91,73% trên bộ quần và 89,66% trên bộ áo sau 100 lượt, mỗi lượt 1200 giây **[Tính từ [log tác giả công bố](https://github.com/JeroenGar/sparrow/tree/main/data/experiments)]**. Hai số này không so ngang được với 82,40%: ở đó chiều dài vải co giãn tự do, không phải làm tròn theo bộ, khe hở khác, và các mảnh ít lõm hơn.

Phép thử thứ hai dùng *lưới đôi*: lấy một mảnh và bản xoay 180° của nó rồi lặp vô hạn trên mặt phẳng. Bảng dưới tính trên **mẫu 40 đề có mốc riêng là 18,45 bộ và 82,20%**, không phải mốc 1000 đề.

| Solver đạt bao nhiêu so với lưới đôi | Dùng vải (sau làm tròn) | Bộ/đề tăng thêm | Đề được lợi |
|---|---|---|---|
| 0,890 (hiện tại) | 82,2% | – | – |
| 0,92 | 82,5% | +0,13 | 4/40 |
| 0,936 (ngang mức bộ áo của giới nghiên cứu) | 83,6% | +0,35 | 13/40 |
| 0,951 (ngang mức bộ quần) | 85,3% | +0,75 | 24/40 |
| 0,96 (ngang kỷ lục) | 86,3% | +0,95 | 31/40 |
| 1,00 (bằng lưới vô hạn, không mép) | 89,8% | +1,75 | 39/40 |

Bảng này là ước lượng **[Tính]**. Lưới đôi không phải giới hạn trên tuyệt đối, và cách quy đổi chỉ dựa vào hai bộ dữ liệu. Dù vậy, hai phép tính cùng hướng: từ 86% trở lên cần chất lượng ngang kỷ lục học thuật ở mọi đề, trong 2 phút.

Chỗ còn cải thiện được khá rõ. Có 404 đề mà thân quần, loại mảnh lớn và lõm, chiếm từ 40% diện tích; nhóm này chỉ đạt 81,20%. Nhóm 102 đề có tối đa 10 bộ chỉ đạt 78,64% **[Đo]**. Trên 250 lời giải cũ, 100 đề chỉ thiếu tối đa 2% mật độ (tính tương đối) là thêm được một bộ **[Tính]**. Các đề sát ngưỡng này là nơi một cải tiến nhỏ đổi thành điểm.

## Tám hướng nên thử, xếp theo lợi ích kỳ vọng trên công sức

Vài thuật ngữ cho bảng. *Khối* là một đoạn vải xếp chặt vài bộ rồi lặp lại dọc tấm. *Khối tuần hoàn* là khối có mép phải khớp với mép trái của bản sao kế tiếp. *GLS* là lõi tìm kiếm hiện tại: cho các mảnh tạm chồng lên nhau, phạt chỗ chồng, rồi co dần chiều dài. *Seed* là số khởi tạo ngẫu nhiên; đổi seed ra kết quả khác. *Điểm %* là chênh lệch mật độ khối, và "±" là sai số chuẩn: chỉ nên tin khi chênh lệch lớn hơn hai lần số này. Các ngưỡng đạt/rớt là đề xuất.

| # | Ý tưởng | Vì sao có thể lợi | Bằng chứng | Công | Rủi ro | Phép thử rẻ nhất và ngưỡng |
|---|---|---|---|---|---|---|
| 1 | **Sửa nước "đổi chỗ hai mảnh lớn"**: canh theo tâm và dời luôn mảnh nhỏ kẹt trong vùng bị đè | `swap_large` của đội chỉ hoán đổi tọa độ và góc, để lại nhiều chồng lấn. Sparrow có xử lý mảnh kẹt | Vừa: [mã sparrow](https://github.com/JeroenGar/sparrow/blob/main/src/optimizer/explore.rs) **[Đọc]**. Một dự án khác sửa nước này được 483,0 → 475,4 trên một đề thật, nhưng gần như trung tính trên bộ chuẩn ([PR #878](https://github.com/fontanf/packingsolver/pull/878)) | Thấp | Thấp | 40 đề × 2 seed, cùng thời gian. Giữ nếu ≥ +0,2 điểm % và > 2 sai số chuẩn |
| 2 | **Đua seed** (AI ở bước hai): chạy nhiều seed ngắn, bỏ sớm seed kém | Giữ tốt nhất trong 8 lượt 40 giây hơn một lượt 0,77–1,11 điểm % | Vừa **[Đo]**, nhưng *cùng tổng CPU* thì 4 lượt ngắn thua một lượt dài 0,09–0,13. Chỉ lợi nếu thứ hạng sớm đoán đúng thứ hạng cuối, điều này chưa đo | Thấp để đo, vừa để cài | Vừa | Ghi chiều dài ở giây 5/10/20/40, 40 đề × 8 seed. Đi tiếp nếu tương quan hạng 10→40 giây ≥ 0,6 *và* mô phỏng thắng cách cũ ≥ +0,3 điểm % |
| 3 | **Ghép đôi thân quần kèm mảnh nhỏ lấp hốc** | Nhắm đúng 404 đề yếu nhất | Yếu–vừa: ghép đôi đã cho +1,13 ± 0,29 **[Đo]**; bản có lấp hốc trên nhánh `ghep-tiem-nang` chưa có mốc so sánh | Vừa, đã có mã | Vừa | 40 đề trong nhóm này × 2 seed. Giữ nếu ≥ +0,3 và nhóm đề khác không giảm |
| 4 | **Dò tham số tự động** (AI/ML lúc phát triển) bằng Optuna | Đội mới thử từng tham số một, chưa thử tổ hợp, ví dụ tỉ lệ thời gian xếp mới/tinh chỉnh cùng tỉ lệ luồng ghép đôi | Vừa: công cụ cùng loại thắng cấu hình mặc định ở 84,1% lượt trên bài toán định tuyến ([nguồn](https://d-nb.info/1181325730/34)) **[Trích]** | Thấp, chủ yếu tốn máy | Quá khớp: hợp đề đã dò, kém ở đề mới | Dò trên 40 đề, xác nhận tối đa 3 cấu hình trên ≥ 200 đề và seed chưa dùng. Giữ nếu > 2 sai số chuẩn |
| 5 | **Chọn khối theo số bộ của cả tấm** và cỡ khối chia hết n+1 | `target_tiles`/`choose_tiles` chưa tính khối tuần hoàn và phần tiết kiệm khi các khối cài vào nhau | Yếu: suy từ đọc mã **[Suy luận]** | Thấp | Thấp | Toàn solver trên các đề n ≤ 12. Giữ nếu tăng ròng ≥ 4 bộ và không có lỗi |
| 6 | **Khối nối xoay 180°**: đưa điều kiện "bản sao kế tiếp xoay 180°" vào *trong* GLS | Nhắm vào mất mát ở mép, nơi lưới một loại mảnh tụt từ 92,1% xuống 80,6% khi vào tấm thật **[Tính]** | Yếu: mã hiện chỉ lật khối *sau* khi xếp xong; cách làm sau đó trên nhánh `mr2-improve` rút được 0,02–0,15% **[Đo]** | Cao | Cao | 20 đề, một cỡ khối. Dừng nếu < +0,5 điểm % so với khối tuần hoàn |
| 7 | **Nhờ mô hình ngôn ngữ viết 20–30 bản của một hàm** (ví dụ `disrupt_hotspot`), máy chấm tự động | Tìm được luật mà người khó nghĩ ra | Trái chiều: có báo cáo lập kỷ lục mới ở định tuyến ([nguồn](https://www.alphaxiv.org/abs/2602.23092)), có báo cáo rằng lấy mẫu đơn giản cũng ngang ([nguồn](https://arxiv.org/html/2602.16805)) **[Trích]**. Chưa thấy cho xếp rập | Vừa | Quá khớp; phải hiểu và giải thích được mã | Khoảng 200 giây/bản trên 4 nhân. Bản tốt nhất phải thắng mốc trên đề chưa dùng |
| 8 | **Phá và xếp lại quanh hốc lớn nhất**, chọn vùng bằng luật | GeoNest báo cải thiện 0,87 so với 0,37 của cách thường; phần lớn lợi đến từ luật, không phải mạng nơ-ron ([nguồn](https://arxiv.org/abs/2609.38863)) | Yếu, 650 giây/đề **[Trích]** | Vừa | Vừa | So với chọn vùng ngẫu nhiên, 40 đề × 2 seed. Giữ nếu ≥ +0,2; khi đó mới nghĩ tới mô hình |

Hướng 1 đứng đầu vì sửa ít và có mã tham khảo, không phải vì chắc chắn lợi. Hướng 2 đã bị hạ kỳ vọng: ghi chú ban đầu lấy độ dao động giữa các seed là 1,1% từ một đề, còn phép đo 40 đề, 3200 lượt trên nhánh `mihu` cho 0,55–0,78. Đội cũng từng cài một bản "sàng nhanh rồi đào sâu" ở nhánh `kich-ban-3`, sau đó thay bằng lịch hiện tại; không tìm thấy số đo riêng cho nó. Cờ `--no-halving` còn trong mã nhưng không còn tác dụng, nên đừng dùng nó để làm A/B.

## AI hợp với việc chọn lượt chạy, chưa hợp với việc xếp mảnh

Các mô hình xếp trực tiếp chưa đáng đổi sang. Một mô hình học tăng cường nhỉnh hơn sparrow ở 4 đa giác nhưng thua ở 8 ([nguồn](https://arxiv.org/abs/2606.10611)); GFPack++ đạt 74–77% trên rập may 48 mảnh và không bảo đảm lời giải hợp lệ ([nguồn](https://arxiv.org/abs/2406.07579)) **[Trích]**. Đề của đội có thể tới hàng trăm mảnh, và một bộ vi phạm là mất điểm.

Kinh nghiệm trong repo cũng nhất quán **[Đo]** ([nhật ký thí nghiệm](../solver_cpp/EXPERIMENTS.md)). Mô hình LightGBM (nhiều cây quyết định nhỏ cộng lại) đoán số bộ chính xác hơn, sai số 0,489 so với 0,583, nhưng không giúp xếp thêm bộ nào. Mô hình gợi ý góc xoay đang bật cho +0,26 ± 0,18, không hơn hằng số 0,3 với +0,29 ± 0,22. Bộ chọn cấu hình thua cách "luôn dùng `fine`" nên đã tắt. **Các mô hình này học được đề nào khó, chứ không học được hành động nào tốt hơn.**

Vì vậy, mỗi thành phần AI nên qua một cửa rẻ trước khi viết mã: đo *trần*, tức mức lợi nếu mô hình đoán đúng tuyệt đối. Trần dưới 0,3 điểm % thì bỏ. Nếu qua, mô hình phải thắng cả ba mốc đơn giản: luật cố định tốt nhất, chọn ngẫu nhiên, và dùng chính thời gian đó để chạy GLS lâu hơn. Theo tiêu chuẩn này, ứng viên chạy trong solver đáng thử nhất là **bộ dự đoán dừng sớm cho hướng 2**: đầu vào là đường cong co chiều dài, đầu ra là "chạy tiếp hay bỏ". Bản đầu chỉ dùng thứ hạng, không cần AI; LightGBM vào sau nếu thắng bản đó. Gặp đề lạ như hình tròn hay 30 loại mảnh thì lùi về luật cố định.

## Những việc không nên làm lại

Các hướng sau đã đo và không lợi **[Đo]**:

| Hướng | Kết quả |
|---|---|
| Gộp nhóm 3 / 4 mảnh | +0,03 ± 0,12 / −0,08 ± 0,11 |
| Xếp lại đuôi tấm; chèn thêm một bộ vào chỗ trống | Không thêm được bộ nào |
| Thêm bộ n+1 trên cả tấm | 0/48 lượt thành công |
| Dồn mọi luồng vào một khối | 316 so với 319 bộ |
| Tinh chỉnh 2 / 3 mẫu tốt nhất thay vì 1 | −0,42 / −0,80 |
| Phạt chồng lấn mạnh hơn (×3) | −0,66 ± 0,16 |
| Xoay tự do trong GLS | Kém hơn, nhật ký không ghi số |

Mẫu chung: thay đổi làm *mỗi nước đi đắt hơn* thường thua. Ý tưởng lấy mẫu ở điểm tiếp xúc của [Dunnock](https://github.com/Polhem-AB/dunnock/blob/main/docs/engine.md) vì thế chỉ nên thử theo kiểu *thay* mẫu cũ, không cộng thêm. Cũng không nên chia tấm thành các vùng chỉ có một loại mảnh: lưới trên vùng 1500×1500 chỉ còn 66,1%, so với 80,6% trên cả tấm **[Tính]**.

Tùy chọn `--nen` mới thêm **chưa đủ bằng chứng để bật mặc định**. Trên 40 đề, 60 giây, 2 luồng, nó tăng 19,075 → 19,10 bộ/đề, tức đúng một bộ (hơn 2 đề, kém 1), với sai số chuẩn 0,044 **[Đo]**.

![So sánh --nen với mốc trên 40 đề](../results/fig/nen_val40.png)

Hai điểm còn trống. Đội chưa so trực tiếp solver hiện tại với sparrow trên đề của mình: bước biên dịch bị chặn bởi cơ chế cấp quyền của phiên làm việc và cần người dùng quyết định. Nhánh `mr2-improve` có một phép so nhỏ trên bài toán khác (số bộ cố định), trong đó lõi C++ cũ cho dải ngắn hơn 2,07% và thắng 10/10 đề ở 15 giây; đầu ra sparrow chưa được kiểm hợp lệ nên chỉ để tham khảo. Ngoài ra, giới hạn nghiêng 8° là quy ước đội tự đặt, đề cho xoay góc bất kỳ. Bỏ giới hạn này đáng khoảng 0,9 điểm trong phép thử lưới một loại mảnh **[Tính]**, nhưng chưa thấy phép so 1000 đề nào cho lõi C++.

## Luật cho dùng AI, nhưng mã và mô hình làm trước phải công khai trước 26/12

Điều 10.1 viết: "Việc sử dụng công cụ AI không làm giảm điểm nếu được khai báo; việc không khai báo hoặc khai báo sai là hành vi vi phạm." Điều 10.2 đòi đội phải "kiểm tra, hiểu và giải thích được mã nguồn, nội dung do công cụ AI tạo ra". Mức phạt ở Điều 32: "Trừ đến 30 điểm hoặc truất quyền thi tùy mức độ".

Điều 2.5 xếp cả "mô hình" tồn tại trước giờ thi vào "mã nguồn có sẵn". Điều 9.2 quy định mã đội viết trước "chỉ được dùng nếu đã công khai trước ngày khai mạc và được khai báo đầy đủ; phần này không được tính điểm tính sáng tạo, kỹ thuật". *Diễn giải của báo cáo, không phải lời luật:* trọng số huấn luyện trước 26/12 nên được công khai kèm mã huấn luyện, còn mô hình nhỏ huấn luyện trong giờ thi có cơ hội được tính vào tiêu chí "Kỹ thuật & AI" 25 điểm (Điều 15).

Có một điểm nên hỏi ban tổ chức. Điều 9.1 vừa đòi "Mọi dòng mã của sản phẩm dự thi Vòng Chung kết phải được viết trong khoảng thời gian 24+ giờ thi", vừa đòi sản phẩm "kế thừa từ Vòng loại". Đề cũng cấm truy cập mạng khi chạy và cấm nhận diện bộ test để trả bố cục dựng sẵn, nên không thể gọi mô hình ngôn ngữ qua API trong solver.

## Xử lý lỗi 180° trước, rồi mới tới mật độ

Trang chấm thử báo chồng lấn sai khi hai mảnh có cạnh song song do xoay đúng 180°, và trên trang đó một lỗi làm cả bài nộp về 0 bộ **[Đo]** (`document/KET_QUA_THU_WEB_CHECKER.md`, nhánh `phuong-an-moi`). Mô phỏng lại quy tắc này, 15/40 đầu ra của bản hiện tại bị báo lỗi; bản `--nen` là 6/40 **[Đo, mô phỏng]**. Xoay 180,001° thì qua. Bản vá `fix_web_parallel_edges` chỉ có ở nhánh `mr2-improve`, **chưa có ở nhánh hiện tại**. Chưa biết máy chấm chính thức có lỗi này không. Khuyến nghị là hỏi ban tổ chức và đưa bản vá vào như bước cuối tùy chọn; đạt khi 0/40 bị báo, verifier 0 lỗi và không mất bộ nào.

| Ngày | Việc | Điều kiện đi tiếp |
|---|---|---|
| 22/12 | Hỏi ban tổ chức (lỗi 180°, mã kế thừa, trọng số, cách đo giờ). Thử bản vá 180°. Ghi dữ liệu cho hướng 2 | Bản vá đạt; biết đua seed có đáng cài không |
| 23/12 | A/B mức khối cho hướng 1, 3, 5. Dò tham số chạy qua đêm | Giữ tối đa 2 thay đổi |
| 24/12 | Lọc trên `val100` (100 đề) | Tăng ≥ 4 bộ, 0 lỗi |
| 24–25/12 | Chạy đủ 1000 đề, đúng một ứng viên | ≥ +0,03 bộ/đề, 0 lỗi, nhóm đề chưa dùng để chỉnh cũng dương |
| 25/12 | Đóng băng; công khai mã, trọng số, khai báo AI | Xong trước khai mạc 08:00 ngày 26/12 |

Hướng 6, 7, 8 nên để làm phần "phát triển thêm" trong 24 giờ thi, hoặc chỉ khởi động sớm nếu có người rảnh.

Lần chạy 1000 đề cần thiết kế cẩn thận, vì **mốc 19,087 đo trên máy của đội (8 luồng, 115 giây), không phải Kaggle**. Kaggle có 4 CPU, và tốc độ giữa các máy lệch nhau tới 2,2 lần, đủ tạo sai khác ±0,18 bộ/đề. So kết quả Kaggle với 19,087 sẽ cho kết luận sai.

| Lựa chọn | Ưu | Nhược |
|---|---|---|
| **A. Máy của đội, 8 luồng (khuyến nghị)** | So thẳng từng đề với mốc 19,087, đúng cấu hình 8 luồng | Khoảng 16 giờ/cấu hình, chiếm máy |
| B. Kaggle, chạy mốc và bản thử song song (`--cap-b`) | Công bằng về máy; khoảng 6,4 giờ với 5 kernel | Mỗi bản chỉ 2 CPU, không chạy tới lịch dành cho ≥ 6 luồng |
| C. Kaggle, chỉ chạy bản thử | Nhanh gọn | Không có mốc cùng máy, không kết luận được |

Cỡ mẫu cũng quan trọng: muốn phát hiện mức +0,03 bộ/đề với xác suất 80% cần khoảng 1240 đề nếu đếm bộ, hoặc 370 đề nếu so mật độ khối **[Tính]**. Vậy ngay cả 1000 đề cũng hơi thiếu để chắc chắn về một mức lợi sát ngưỡng. Bộ 40 đề chỉ dùng để loại ý tưởng kém, không dùng để công bố mức lợi. Mức lợi ở khối còn bị pha loãng khi lên cả tấm: có thay đổi từng cho +0,61 ở khối nhưng chỉ +0,11 trên toàn tập **[Đo]**. Sau cùng, [quy trình đo](../scripts/QUY_TRINH_DO.md) còn ghi giới hạn 105 giây trong khi solver đang chạy khoảng 112 giây. Team cần chốt lại con số này, vì cách đo giờ chính thức chưa công bố.

## Kết luận

Thứ khan hiếm nhất lúc này không phải ý tưởng mà là số lần đo đáng tin còn lại trước 26/12: thực tế chỉ đủ cho một, cùng lắm hai lần chạy 1000 đề. Vì thế giá trị của các phép thử nhỏ nằm ở việc *loại* ý tưởng nhanh. Nếu tới 24/12 không hướng nào qua ngưỡng, giữ nguyên bản hiện tại là kết quả tốt, và thời gian nên chuyển sang bản vá 180°, hồ sơ khai báo và phần trình bày.

Team cần chốt ba việc: có thêm bản vá 180° vào mặc định không; chạy 1000 đề theo lựa chọn A hay B; và phần AI trong hồ sơ sẽ là gì, mục này trong `PROGRESS.md` vẫn để trống. Khuyến nghị cho việc thứ ba là dò tham số cộng bộ dự đoán dừng sớm. Cả hai đo được, giải thích được, và nếu không thắng luật đơn giản thì báo cáo trung thực kết quả đó vẫn có ích hơn một mô hình bật lên cho có.
