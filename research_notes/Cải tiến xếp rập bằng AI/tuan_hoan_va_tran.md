# Xếp tuần hoàn / lưới, cấu trúc nhiều bộ và trần hiệu suất thực tế cho sơ đồ cắt

**Cách đọc nguồn.** Phiên làm việc chỉ mở được trang GitHub; arXiv, ScienceDirect, Springer, ACM, DiVA... đều bị chặn mạng. Vì vậy:
- **[trích]** = chỉ thấy qua đoạn trích của công cụ tìm kiếm, CHƯA đọc toàn văn. Cần mở lại trước khi trích số vào hồ sơ.
- **[đọc]** = đã đọc trực tiếp trang hoặc file.
- **[tính]** = tự tính ngày 22/12/2026 từ dữ liệu train và `results/*.csv`, không chạy solver. Script: `/tmp/claude-0/s/792975025975/scratchpad/research_tran/` (`a.py`, `p2.py`, `p2b.py`, `calib.py`). Thư mục tạm, có thể bị xóa.

## 1. Trung bình trên 90% có thực tế không? Số liệu ngành và học thuật nói gì?

### Takeaway
**Không thực tế khi chỉ tính bộ đầy đủ.** Thêm đúng 1 bộ ở cả 1000 đề mới được 87,5%; muốn trung bình 90% cần khoảng +1,48 bộ/đề. Mục tiêu hợp lý theo ước lượng là **khoảng 83,5–85,5%**; 86% trở lên phải ngang kỷ lục học thuật tốt nhất trên từng đề.

### Cited Findings
**Số học trên 1000 đề [tính]** (từ `results/pc_8t_spoon2_duoi8.csv`, `results/features_1000.csv`)
- Hiện tại: 19,087 bộ/đề, 82,40%. Một bộ trung bình chiếm 5,14% tấm vải.
- Cận diện tích có tính khe, làm tròn xuống số bộ nguyên: 95,9%. Không làm tròn: 98,5%. Riêng việc làm tròn đã mất khoảng 2,6 điểm.
- Nếu mọi đề được n+1 bộ: trung bình **87,54%**. Chỉ 14,4% số đề có hiệu suất tại n+1 vượt 90%; 40,6% vượt 88%.
- Nếu mọi đề đạt cùng một mật độ liên tục c rồi làm tròn xuống (không để đề nào kém hiện tại):

| Mật độ c | Hiệu suất TB | Bộ/đề |
|---|---|---|
| 86% | 83,7% | 19,38 |
| 87% | 84,5% | 19,54 |
| 88% | 85,4% | 19,76 |
| 89% | 86,5% | 20,00 |
| 90% | 87,4% | 20,21 |
| 92% | 89,5% | 20,68 |
| 93% | 90,4% | 20,90 |

→ Trung bình 90% đòi mật độ liên tục **khoảng 92,5–93%** ở mọi đề.

**Đo trong học thuật (thuật toán)**
- sparrow, 100 lần chạy × 20 phút: TROUSERS trung bình 91,73% (tứ phân vị 91,51–91,93), ROMA 90,48%, GCS 89,02%; SHIRTS trung bình 89,66%, GCS 87,59% [trích] — [arXiv 2509.13329](https://arxiv.org/pdf/2509.13329)
- Kỷ lục từng đạt: TROUSERS 92,62% (trước đó 91,06%), SHIRTS 90,92% (trước đó 88,96%), SWIM 79,83% (trước đó 75,94%; tên cột của dòng SWIM không rõ trong trích đoạn) [trích] — [arXiv 2509.13329](https://arxiv.org/pdf/2509.13329)
- File TROUSERS chỉ cho xoay 0/180° (thấy ở mảnh đầu tiên) [đọc] — [trousers.json](https://raw.githubusercontent.com/JeroenGar/sparrow/main/data/input/trousers.json). File này có 64 mảnh, SHIRTS có 99 mảnh [tính]. Đây là bài strip packing: chiều dài liên tục, **không mất phần làm tròn số bộ**.

**Đo trong thực nghiệm may mặc**
- Sơ đồ quần thường đạt 85–91% [trích] — [Harvard, Marker Making](https://hctar.seas.harvard.edu/marker-making-1)
- Sơ đồ quần do **chuyên gia** xếp: 89,62%, sau nén còn 90,56%; ví dụ khác 88,89% → 89,49% [trích] — [Li & Milenkovic 1993](https://dl.acm.org/doi/pdf/10.1145/160985.161013)
- Quần trên 3 loại vải: 90,93% / 88,76% / 84,45% [trích] — [Academia](https://www.academia.edu/116532163/Investigation_of_the_effect_of_fabric_properties_on_the_fabric_use_efficiency)
- Quần ôm trên 36 khổ vải 127–216 cm: hai bản của cùng bài cho đỉnh khác nhau (khoảng 86–87% và 89–90%). **Số liệu mâu thuẫn**, chưa phân xử được [trích] — [AUTEX](https://www.degruyterbrill.com/document/doi/10.2478/aut-2019-0044/html?lang=en)
- Jeans: chỉ tìm được hồi quy định mức vải (R² = 0,602), không thấy số hiệu suất [trích] — [Springer](https://link.springer.com/chapter/10.1007/978-981-95-1750-3_49)

**Người so với máy**
- Một phần mềm nghiên cứu "không vượt được chuyên gia" trên vải trơn [trích] — [ResearchGate](https://www.researchgate.net/publication/4028708_Software_tool_development_for_marker_making_operations_in_textile_industry)

**Nhà cung cấp và blog (tiếp thị, không kiểm chứng được)**
- NShaker: hơn phần mềm khác ít nhất 1–3% chiều dài [trích] — [n-hega](https://www.n-hega.com/nshaker-nesting-marker-making)
- Nester v7: hơn bản trước tới 2% [trích] — [TextileWeb](https://www.textileweb.com/doc/nester-launches-next-generation-auto-marker-s-0001)
- iFactory: "AI giảm phế liệu 10–15% so với thủ công" [trích] — [iFactory](https://ifactoryapp.com/industries/textile-manufacturing/ai-pattern-cutting-fabric-waste-reduction)

**Canh sợi và xoay tự do**
- Blog ngành nói nghiêng 1–2 độ có thể tăng hiệu suất "đáng kể", không có số đo [trích] — [Apparel Merchandising Learner](https://apparelmerchandisinglearner.blogspot.com/2019/11/marker-efficiency.html)
- [tính] Lưới một loại mảnh trên tấm 6000×1500: xoay tự do 80,6%, giới hạn ≤ 8° 79,7%. Bỏ giới hạn 8° chỉ hơn khoảng 0,9 điểm ở phép thử này (50 mảnh, lưới tìm góc và vị trí thô).

### Inferences
- **Hiệu chuẩn trần [tính].** Với mỗi đề, tính mật độ "p2 tách loại": mỗi loại mảnh xếp lưới đôi riêng trên mặt phẳng vô hạn, rồi gộp theo diện tích. So với kỷ lục đã công bố:

| Bộ dữ liệu | Độ lồi | p2 tách loại | sparrow TB | TB / p2 | Kỷ lục / p2 |
|---|---|---|---|---|---|
| TROUSERS (bỏ qua khe) | 0,944 | 96,5% | 91,73% | 0,951 | 0,960 |
| SHIRTS (bỏ qua khe) | 0,931 | 95,8% | 89,66% | 0,936 | 0,949 |
| SWIM (rất lõm) | 0,793 | 97,0% | — | — | 0,823 |
| Train (40 đề, khe 1 mm) | 0,889 | 92,4% | solver: 82,2% | **0,890** | — |

- Áp tỉ lệ đó cho 40 đề mẫu rồi làm tròn số bộ:

| Tỉ lệ so với p2 | Mật độ | Đề được thêm bộ | Bộ thêm/đề | Hiệu suất TB |
|---|---|---|---|---|
| 0,92 | 85,0% | 4/40 | +0,13 | 82,5% |
| 0,936 (ngang SHIRTS) | 86,4% | 13/40 | +0,35 | 83,6% |
| 0,951 (ngang TROUSERS) | 87,8% | 24/40 | +0,75 | 85,3% |
| 0,96 (ngang kỷ lục) | 88,7% | 31/40 | +0,95 | 86,3% |
| 1,00 (mặt phẳng vô hạn, không mất gì ở mép) | 92,4% | 39/40 | +1,75 | **89,8%** |

- Dòng cuối là lập luận mạnh nhất: đạt đúng mật độ lưới vô hạn mà không mất gì ở mép thì mẫu này vẫn dưới 90%.
- Mốc 85–91% của ngành không so thẳng được với 82,4%: họ được chọn chiều dài sơ đồ nên không mất phần lẻ dưới 1 bộ. So công bằng phải dùng mật độ trên chiều dài đã dùng.
- Rập train lõm hơn TROUSERS (0,889 so với 0,944), lại có khe 1 mm, nên không nên kỳ vọng 91–92%.

### Gaps
- p2 tách loại **không phải cận trên**: ghép khác loại có thể dày hơn. Con số p2 cũng là ước lượng thấp (chỉ xét kiểu chồng hàng theo đường bao). SWIM cho thấy tỉ lệ này dự đoán kém với hình rất lõm. Hệ số hiệu chuẩn chỉ dựa trên 2 bộ dữ liệu.
- Không có nghiên cứu độc lập nào đo Gerber / Lectra / Optitex trên quần, và không có so sánh có kiểm soát giữa xoay tự do và 0/180°.

## 2. Mật độ tăng thế nào theo số bộ? Một bộ so với nhiều bộ?

### Takeaway
Tăng rõ khi đi từ 1 lên khoảng 2 bộ, sau đó gần như phẳng. Lợi ích của khối k lớn hơn bị bài toán khó hơn triệt tiêu trong cùng thời gian chạy.

### Cited Findings
- Luận văn DiVA (khoảng 200 lần thử sơ đồ 2 cỡ, 1.400 lần 4 cỡ): khổ 138 cm cho TB khoảng 88,9 / 89,4 / 89,7 / 89,6% với 1 / 2 / 3 / 4 cỡ [trích] — [DiVA](https://www.diva-portal.org/smash/get/diva2:1474621/FULLTEXT01.pdf). **Mâu thuẫn:** một trích đoạn khác của cùng tài liệu cho khoảng 77% với 1 cỡ ở khổ 148 cm và 88,6–88,8% với 2–4 cỡ ở khổ 138 cm. Phải mở PDF mới biết bảng nào đúng.
- Sơ đồ trộn cỡ 12 sản phẩm đạt 89,05%, sơ đồ một cỡ TB 88,16% [trích] — [SAPUB 2016](http://article.sapub.org/10.5923.j.textile.20160505.02.html). Một trích đoạn khác ghi một sơ đồ đơn cỡ 84,87% và nói đây là áo sơ mi, không phải quần.
- Trộn cỡ trên các khổ vải khác nhau: khoảng 86–93% tùy tổ hợp [trích] — [ResearchGate](https://www.researchgate.net/publication/385070225_Investigation_of_marker_efficiency_combining_different_size_garments_and_using_different_width_materials)
- Hiệu suất của solver theo số bộ n [tính]:

| n | < 10 | 10–14 | 15–19 | 20–24 | ≥ 25 |
|---|---|---|---|---|---|
| Số đề | 89 | 250 | 246 | 162 | 253 |
| Hiệu suất | 78,8% | 81,3% | 82,6% | 83,1% | 84,1% |

- Thí nghiệm nội bộ: khối 1200 mm kém khối mặc định 0,68 ± 0,17 điểm; khối 600 mm +0,18 ± 0,13 — `solver_cpp/EXPERIMENTS.md`, mục 5 [đọc]

### Inferences
- "Nhiều cỡ" của ngành khác bài này: ở đây mọi bộ giống hệt nhau, nên phần lợi từ đa dạng cỡ không áp dụng được. Phần còn lại chỉ là lợi do nhiều mảnh hơn và ít mép hơn.
- Phần tăng theo n trong bảng trên lẫn 2 nguyên nhân: mất do làm tròn nhỏ hơn và mảnh nhỏ hơn so với khổ vải. Không nên đọc thành "xếp nhiều bộ thì dày hơn".

### Gaps
- Không tìm được nghiên cứu nào nhân bản cùng một bộ quần k = 1, 2, 4, 8... rồi vẽ mật độ theo k.

## 3. Xếp lưới, lưới đôi (p2) và k-tuần hoàn: thuật toán, mật độ, thời gian

### Takeaway
Lưới đôi của **một loại mảnh** tính rất nhanh và rất dày: trung bình 92% với thân quần, có khe 1 mm. Nhưng trên tấm hữu hạn, mép ăn mất hơn 11 điểm, còn 80,6%.

### Cited Findings
**Thuật toán**
- Kuperberg & Kuperberg đưa lưới đôi dày nhất của hình lồi về bài toán hình bình hành nội tiếp; thuật toán Mount chạy tuyến tính theo số đỉnh với đa giác lồi [trích] — [Kallus & Kusner, arXiv 1509.02241](https://arxiv.org/pdf/1509.02241)
- Milenkovic 2002: lưới tịnh tiến dày nhất cho đa giác **không lồi**, tối đa 4 đa giác trong một ô; ví dụ 4 đa giác mất 1.869 giây [trích] — [Comp. Geometry 22](https://www.sciencedirect.com/science/article/pii/S0925772101000517/pdf?md5=939d03ff38793e1d6f5d594dc62a0d8a&pid=1-s2.0-S0925772101000517-main.pdf). Bản hội nghị báo 3,5 đến hơn 16 giờ tùy độ chính xác [trích] — [SCG 2000](https://dl.acm.org/doi/pdf/10.1145/336154.336214)
- Stoyan & Pankratov 1999: tìm mảnh cắt tốt nhất của lưới đơn/đôi trên **tấm chữ nhật**, hàng hoặc cột song song mép [trích] — [EJOR 113](https://www.sciencedirect.com/science/article/abs/pii/S0377221798000502)
- Costa, Gomes, Oliveira 2009: 3 heuristic (góc song song, góc cách đều, góc tự do) cho một loại mảnh trên tấm hữu hạn. Hướng xoay không đổi mật độ trên mặt phẳng nhưng rất quan trọng khi có mép [trích] — [EJOR 192](https://www.sciencedirect.com/science/article/abs/pii/S0377221707009320)
- Có mã Python lấy ý tưởng từ bài trên; README không có benchmark, chưa xác định được giấy phép nên không nên chép mã [đọc] — [NestingLattice](https://github.com/la667-j/NestingLattice)
- Nye 2000 (dập kim loại): thuật toán chính xác theo tổng Minkowski, ra cả góc đặt và bề rộng dải tối ưu, có xét giới hạn hướng thớ; sau này mở rộng cho cặp mảnh [trích] — [Nye](https://www.researchgate.net/publication/239545894_Stamping_strip_layout_for_optimal_raw_material_utilization)

**Tuần hoàn nhiều loại mảnh**
- Egeblad, Nielsen, Odgaard: nesting có lặp dọc cuộn vải; TROUSERS bản lặp tốt nhất 86,02% [trích] — [ACM](https://dl.acm.org/doi/pdf/10.5555/1273694.1273709). Thấp hơn kỷ lục không lặp hiện nay, nhưng thuật toán và thời kỳ khác nhau nên không kết luận được là lặp kém hơn.
- Nội bộ: khối tuần hoàn +0,75 ± 0,10 điểm; ghép đôi +1,13 ± 0,29; kết hợp **+2,17 ± 0,23** (thắng 38/40). Trong pipeline thật, khối tuần hoàn chỉ ngắn hơn khối thẳng 0,58% — `solver_cpp/EXPERIMENTS.md` [đọc]

**Tự đo trên train [tính]**
- 40 đề: p2 tách loại TB **92,4%** (p10 91,1%; p90 93,5%), khoảng 3–4 giây CPU/đề bằng Python thuần numpy. Riêng các loại mảnh lớn: 92,1%. Mọi đề trong mẫu đều có p2 cao hơn hiệu suất solver.
- Đã kiểm tra chồng lấn độc lập trên 50 mảnh (25 đề × 2 loại lớn nhất): 0 chồng lấn đáng kể.
- Cùng 50 mảnh đó, đếm mảnh nằm trọn trong khung hữu hạn:

| Khung | Mật độ TB (một loại mảnh) |
|---|---|
| Mặt phẳng vô hạn | 92,1% |
| Tấm 6000 × 1500, góc tự do | 80,6% |
| Tấm 6000 × 1500, nghiêng ≤ 8° | 79,7% |
| Khối 1500 × 1500 | 66,1% |

### Inferences
- **Điểm nghẽn là mép, không phải lõi.** Khớp thô 2 số trên: mất khoảng 7% theo khổ 1500 (tương đương ~110 mm) và khoảng 340 mm theo chiều dài cho mỗi khối. Đây là chỗ để mảnh nhỏ lấp vào.
- Solver đang ở 0,89 lần mật độ p2, so với 0,94–0,95 của sparrow trên áo/quần. Khoảng hở 5–6% tương đối này là phần còn có thể cải thiện.

### Gaps
- Không lấy được bảng số của Costa (2009) và Stoyan (1999), nên không so được lưới với nesting tổng quát theo số của tác giả.
- Không tìm được thuật toán công bố nào cho lưới p2 **nhiều loại mảnh, cân bằng bộ, có 2 mép vải**.

## 4. Tách theo loại mảnh so với khối nguyên bộ; column generation; mảnh lớn trước, mảnh nhỏ sau

### Takeaway
"Mảnh lớn trước, mảnh nhỏ vào hốc" là cách làm chuẩn cho quần, nhưng không nguồn nào đo được lợi bao nhiêu điểm. Chia tấm thành **khối riêng từng loại** gần như chắc chắn thua do mất mép; nếu tách loại thì phải tách theo **hàng chạy dọc 6000 mm**.

### Cited Findings
- Bài toán sơ đồ quần thường làm 2 giai đoạn: xếp thân lớn trước, rồi mảnh nhỏ vào khoảng trống. Giai đoạn 2 được mô hình hóa thành phủ cực đại, giải bằng Lagrange; tìm được nghiệm tối ưu ở mọi đề thử, nhanh hơn nhánh cận ở 10/12 đề [trích] — [Grinde & Daniels 1999](https://www.tandfonline.com/doi/abs/10.1080/07408179908969875)
- Nén các mảnh lớn ở pha 1, xếp mảnh nhỏ vào giữa ở pha 2 [trích] — [arXiv 1707.07177](https://arxiv.org/pdf/1707.07177)
- Song & Bennell 2014: column generation cho cắt mảnh bất quy tắc; bài toán con không giải tối ưu được nên dùng beam search [trích] — [JORS 65](https://link.springer.com/article/10.1057/jors.2013.44). Bài này tính trên **nhiều tấm**, không phải nhiều khối trong một tấm.
- Tạo sơ đồ mới từ cơ sở dữ liệu sơ đồ của chuyên gia: chọn sơ đồ tương tự, gỡ chồng lấn, nén [trích] — [EP0664091](https://patents.google.com/patent/EP0664091A1/en). Cách này được báo cáo là tiệm cận chuyên gia [trích] — [Li & Milenkovic](https://dl.acm.org/doi/pdf/10.1145/160985.161013)
- [tính] Khối một loại 1500 × 1500 chỉ đạt 66,1%, so với 80,6% khi loại đó trải hết tấm.
- [tính] Các loại chiếm dưới 8% diện tích cộng lại khoảng 16% diện tích bộ. Nếu toàn bộ lọt được vào hốc giữa các mảnh lớn, mật độ lý thuyết là 99,5%. Con số này chỉ cho thấy đủ **diện tích** hốc, không cho thấy hốc đủ **rộng**.
- Nội bộ: gộp nhóm 3 hoặc 4 mảnh thay cho cặp cho +0,03 ± 0,12 / −0,08 ± 0,11, tức không lợi — `solver_cpp/EXPERIMENTS.md`, mục 4 [đọc]

### Inferences
Các hướng cấu trúc, xếp theo mức đáng thử (**đều là suy luận, chưa có số đo**):

1. **Khởi tạo khối bằng hàng p2 của thân lớn.** Tính lưới p2 cho từng loại lớn (vài giây CPU), dựng hàng dọc theo chiều dài, chọn tổ hợp hàng vừa khổ 1500 mm, thêm mảnh nhỏ rồi cho GLS sửa. Khác nhóm 3–4 mảnh đã thử ở chỗ: khóa cả **chu kỳ và hướng** của hàng, không chỉ một cụm rời. Rủi ro: cân bằng bộ buộc trộn loại, và kết quả nhóm 3–4 mảnh là tín hiệu xấu.
2. **Khối tuần hoàn kiểu frieze p2** (chu kỳ gồm T rồi T xoay 180°, cả hai mép nối đều tối ưu trong lúc xếp). Biến vẫn là k bộ nhưng chu kỳ dài 2k bộ. Hiện tại `T + rot180(T)` chỉ được ghép sau khi khối đã xếp xong (`solver_cpp/src/tiling.cpp`, dòng 232–241) [đọc].
3. **Column generation trên HÀNG** (mỗi cột là một hàng tuần hoàn cao h, chứa một số mảnh mỗi loại; ràng buộc tổng h ≤ 1500 và cân bằng bộ). Đẹp về lý thuyết, nhưng khổ vải chỉ chứa vài hàng thân quần nên mất do làm tròn theo khổ có thể lớn. Chỉ nên thử giấy trước.
4. **Không nên:** chia tấm thành khối riêng từng loại theo chiều dài.

### Gaps
- Không có số "lợi bao nhiêu điểm" cho phương pháp 2 pha hay column generation trên dữ liệu may mặc.

## 5. Đuôi tấm, mép nối khối, nén toàn tấm

### Takeaway
Bằng chứng nghiêng về phía **xử lý đuôi không tạo thêm bộ**. Nén toàn sơ đồ được khoảng 0,7–1% tương đối, chỉ đủ cho các đề đã sát ngưỡng.

### Cited Findings
- Nén sơ đồ của chuyên gia: 89,62 → 90,56% và 88,89 → 89,49%, tức +1,05% và +0,67% tương đối [trích] — [Li & Milenkovic](https://dl.acm.org/doi/pdf/10.1145/160985.161013)
- Mô hình lớp biên trong vật lý hạt: mật độ gần tuyến tính theo nghịch đảo kích thước thùng [trích] — [arXiv 1902.00565](https://arxiv.org/pdf/1902.00565). Nghiên cứu này về que trong thùng 3D, chỉ dùng làm trực giác.
- Nội bộ — `solver_cpp/EXPERIMENTS.md` [đọc]:
  - Xếp lại đuôi với phần trái đóng băng: 0 lần thêm được bộ.
  - Pha toàn cục thêm bộ n+1 rồi co: 0/48 lượt.
  - Chèn bộ mới vào chỗ trống: 0 lần.
  - Trên bản cũ (250 đề), để thêm 1 bộ cần tăng mật độ tương đối trung vị 2,4%; 53/250 đề chỉ cần ≤ 1%.
  - Dồn luồng vào khối gần ngưỡng n+1 nhất: 316 so với 319 bộ, kém hơn.
- Trộn khối nhiều cỡ k bằng knapsack đã có sẵn trong `solver_cpp/src/tiling.cpp` [đọc]

### Inferences
- Đuôi không sinh ra mật độ: cửa sổ đuôi phải dày hơn chính khối mới chứa thêm một bộ. Lợi chỉ đến từ việc cộng dồn phần tiết kiệm của mọi mép nối, tức là mật độ khối và chu kỳ.
- Nén toàn tấm bằng quy hoạch tuyến tính đáng thử **chỉ ở đề cần ≤ 1%**. Theo tỉ lệ cũ là khoảng 1/5 số đề; tỉ lệ ở bản hiện tại phải đo lại.

### Gaps
- Không tìm được bài nào đo riêng chiến lược đuôi, mép nối răng lược hay trộn k cho nesting bất quy tắc.

## 6. Cận trên chặt hơn diện tích

### Takeaway
Không có cận chứng minh được nào dùng nổi ở cỡ này (hàng trăm mảnh). Nên thay bằng **trần mềm theo p2** để ước lượng đề nào còn cửa thêm bộ.

### Cited Findings
- Giải tối ưu chỉ tới cỡ nhỏ: 7 mảnh trong một thiết lập của mô hình clique; các bài khác tới 16–56 mảnh khi vị trí bị rời rạc hóa theo lưới [trích] — [clique covering MIP](https://www.sciencedirect.com/science/article/abs/pii/S0305054816302702), [arXiv 2206.00032](https://arxiv.org/pdf/2206.00032)
- Mô hình MIP hiện có không giải tối ưu được đề lớn, có đề còn không tìm được nghiệm [trích] — [arXiv 2206.00032](https://arxiv.org/pdf/2206.00032)
- Cận SDP tổng quát cho ngũ giác đều là 0,98103, trong khi cách xếp tốt nhất chỉ 0,9213 [trích] — [arXiv 1308.4893](https://arxiv.org/html/1308.4893). Hales & Kusner công bố chứng minh 0,9213 là tối ưu [trích] — [ResearchGate](https://www.researchgate.net/publication/301844805_Packings_of_Regular_Pentagons_in_the_Plane)
- Nội bộ: 3 cận đã chứng minh trong `src/bounds.py` không chặt hơn cận diện tích ở bất kỳ đề nào (0/1000) — `results/portfolio_report.md` [đọc]

### Inferences
- Ngay với **một** hình lồi đơn giản, cận tổng quát còn lỏng 6 điểm. Đừng đầu tư vào cận chứng minh được.
- Trần mềm: `n_mềm = floor(c × p2_tách_loại × 9.000.000 / diện_tích_bộ)`, c ≈ 0,936–0,951. Dùng để phân tích hoặc làm đặc trưng cho mô hình AI, **không** dùng để dừng sớm.
- p2 tách loại là đặc trưng mới hợp lý cho mô hình dự đoán số bộ. Trên 40 đề, tương quan với hiệu suất hiện tại là 0,48, thấp hơn độ lồi (0,56), nên giá trị bổ sung chưa rõ.

### Gaps
- Chưa tìm được cận lý thuyết nào khai thác độ lõm của mảnh hoặc 2 mép vải.
- Mẫu p2 mới có 40/1000 đề; chạy đủ 1000 đề mất khoảng 1 giờ CPU.
