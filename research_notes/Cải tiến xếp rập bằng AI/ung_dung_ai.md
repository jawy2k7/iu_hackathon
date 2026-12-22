# Ứng dụng AI/ML vào xếp rập 2D bất quy tắc: chỗ nào có bằng chứng, chỗ nào không (22/12/2026)

**Mức tin cậy của nguồn (đọc trước khi trích dẫn).** Mạng của phiên này chặn arxiv.org và openaccess.thecvf.com, nên không mở được toàn văn bài báo nào.
- **[S]** = chỉ thấy qua kết quả tìm kiếm (đoạn trích hoặc tóm tắt). Đúng hướng, nhưng phải mở bài gốc trước khi đưa con số vào hồ sơ.
- **[P]** = đã đọc trực tiếp nguồn gốc (README/LICENSE trong repo git, metadata PyPI).
- **[N]** = số liệu nội bộ của repo, chỉ đọc file, không chạy solver.
- Mục "Inferences" là suy luận của người nghiên cứu, không phải kết quả đã công bố.

## Xếp hạng tổng hợp: nên thêm ML vào đâu?

### Takeaway
Bằng chứng nghiêng hẳn về ML **quanh** solver (chọn lượt chạy nào đáng chạy tiếp, dò tham số offline, để LLM sửa heuristic offline), không phải ML **thay** solver. Không tìm thấy bài nào cho thấy mô hình học máy thắng sparrow ở cùng ngân sách thời gian trên đề cỡ rập may. Ba thành phần ML mà repo đã thử cũng đều không hơn quy tắc cố định.

### Cited Findings
Bảng xếp hạng (thứ hạng và cột "kỳ vọng" là suy luận; bằng chứng có nguồn ở các mục sau).

| Hạng | Chỗ thêm ML | Vào → Ra | Dữ liệu, nhãn | Mô hình, chi phí CPU | Bằng chứng | Kỳ vọng / rủi ro | Phép thử rẻ nhất |
|---|---|---|---|---|---|---|---|
| **1** | **Đua nhiều seed/khối ở giai đoạn A, bỏ sớm lượt kém** (successive halving, sau đó mới thêm mô hình dự đoán đường cong) | (k, kiểu ghép, seed, chiều dài khối ở 5/10/20 s, độ dốc) → chiều dài cuối dự đoán, giữ hay bỏ | Log quỹ đạo co dải; nhãn = chiều dài lúc hết giờ. Khoảng 300 đề × 8 seed | Bản 1: không cần mô hình. Bản 2: LightGBM ~100 cây, µs mỗi lần gọi | Gián tiếp: L2R cho định tuyến xe [S]; nhiễu seed lớn trong nội bộ [N] | Tốt nhất trong danh sách. Rủi ro: thứ hạng sớm không giữ tới cuối; `--restarts` từng chỉ được +4/250 đề | Ghi log 40 đề × 8 seed × 40 s, tính tương quan hạng giữa 10 s và 40 s **offline** trước khi sửa solver |
| **2** | **Dò tham số tự động offline** (Optuna/SMAC) | ~12–15 hằng số trong `search.hpp`, chia giờ A/B → 1 bộ tham số cố định | Không cần nhãn, chỉ cần A/B so cặp | 0 lúc chạy | Tốt ở MIP, định tuyến [S]; không tìm thấy số cho nesting | Nhỏ tới vừa; nhiều tham số đã quét tay. Rủi ro: quá khớp seed/đề | 60–100 cấu hình × 40 đề × 20 s, kiểm lại 5 bản đầu trên đề và seed mới |
| **3** | **LLM tiến hóa một hàm C++ nhỏ, offline** (OpenEvolve, ShinkaEvolve) | mã 1 hàm + điểm A/B → mã mới | Harness mức khối có sẵn | 0 lúc chạy | Mạnh ở bài toán lân cận; chưa có bài nào cho nesting [S] | Phương sai cao: có thể 0, có thể lớn. Phải khai báo AI | 20–30 đề xuất độc lập (không tiến hóa) cho 1 hàm, lọc bằng harness |
| **4** | **Xếp hạng cặp/cụm mảnh trước khi xếp** | đặc trưng 2 mảnh + tư thế → mật độ khối khi dùng cặp đó | Chạy khối ngắn có/không từng cặp | LightGBM, < 10 ms cho vài trăm cặp | Không có bài trực tiếp; GeoNest gần nhất [S] | Trung bình; nhãn nhiễu, dễ lặp thất bại của bộ chọn cấu hình | Đo trần: chọn cặp bằng "oracle" chạy lâu so với luật hiện tại; trần < 0,3 điểm % thì bỏ |
| **5** | **Chọn vùng phá–xếp lại theo lỗi** (kiểu GeoNest) | đồ thị mảnh kẹt – hốc trống – mảnh chặn → vùng nào sửa | RL hoặc nhãn "sửa có lợi không" | GNN nhỏ, ms/lần; bản luật không cần mô hình | +0,87 so với +0,37 của LNS thường, 650 s [S] | Lấy **luật**, chưa cần mạng: phần lớn lợi đến từ luật | Thêm nước "phá quanh hốc lớn nhất", A/B so với `disrupt_hotspot` |
| **6** | Bandit chọn nước đi/loại phá | thành công gần đây → xác suất | Không cần | ~0 | Tổng hợp 25 bài: chỉ +0,14% [S] | Rất nhỏ | Chỉ thử nếu có ≥ 3 nước phá thật sự khác nhau |
| **7** | Khởi tạo từ mô hình bắt chước lượt chạy dài | rập → bố cục khối ban đầu | Hàng nghìn bố cục tốt | GNN/diffusion; CPU có thể vài giây | Không có bằng chứng thắng khởi tạo + GLS ở cùng giờ | Thấp; 1000 đề là ít, lệch miền khi có hình tròn | Trần rẻ: khởi động từ nghiệm 600 s của **chính** đề rồi chạy 30 s |
| **8** | Dự đoán mật độ/số bộ | đặc trưng → n̂ | 1000 nhãn, đã có | LightGBM 340 KB, ms | Làm được về dự báo, nhưng không ra thêm bộ [N] | Đã thử: ~0 | Không thử lại để tăng điểm; chỉ dùng để giải thích hoặc làm đầu vào cho hạng 1 |
| **9** | Thay solver bằng RL/diffusion, hoặc học NFP/hàm chồng lấn | | 10⁴–10⁹ mẫu | GPU | Thua hoặc chỉ ngang trên đề 4–8 mảnh [S]; `eval` hiện ~2 µs [N] | **Không làm** | — |

### Inferences
- Nếu chỉ chọn một việc có "chất AI" và có cơ chế rõ ràng: **hạng 1**. Bản 1 (không ML) là mốc bắt buộc; bản 2 (LightGBM dự đoán chiều dài cuối) chỉ được giữ khi thắng bản 1.
- Hạng 1 và 2 dùng chung một hạ tầng: harness mức khối có log quỹ đạo.
- Thời gian: `PROGRESS.md` ghi vòng 24 giờ là 26–27/12 với repo mới. Hạng 1 và 2 vừa khung này; hạng 5 (bản có mạng) và 7 thì không.

### Gaps
- Mọi con số "kỳ vọng" chưa được đo trên solver này.

## Bằng chứng nội bộ: ML đã thử và phần dư còn lại

### Takeaway
Ba lần thử ML đều kết thúc ở "dự báo tốt hơn mốc, nhưng số bộ không tăng". Nguyên nhân chung là nhiễu seed (~1,1%) lớn hơn chênh lệch giữa các lựa chọn. Chính nhiễu đó lại là cơ hội cho việc đua seed.

### Cited Findings
- LightGBM dự đoán số bộ: MAE 0,489 so với 0,583 của mốc, nhưng trên val100 bật và tắt cho cùng 18,350 bộ (Δ 0) sau khi sửa lỗi lặp lượt — [results/lgbm_report.md](/home/user/iu_hackathon/results/lgbm_report.md), [results/retry_report.md](/home/user/iu_hackathon/results/retry_report.md) [N]
- LightGBM chọn nước thử lại: **kém** luật cố định 6 bộ/100 đề (hơn 3, kém 9). Chỉ có 68 lượt thành công trong 10.775 lượt để học — [results/retry_ai_report.md](/home/user/iu_hackathon/results/retry_ai_report.md) [N]
- AI chọn lúc chuyển BLF → GLS: +0,013 ± 0,015 bộ/đề, dưới ngưỡng +0,03 — [PROGRESS.md](/home/user/iu_hackathon/PROGRESS.md) [N]
- Prior góc xoay LightGBM trong lõi C++: +0,26 ± 0,18 điểm %; **hằng số 0,3** được +0,29 ± 0,22, tức mô hình không hơn hằng số — [solver_cpp/EXPERIMENTS.md](/home/user/iu_hackathon/solver_cpp/EXPERIMENTS.md) [N]
- Bộ chọn cấu hình theo từng đề (500 đề × 5 cấu hình × 2 seed × 8 s): holdout bằng đúng cấu hình cố định `fine` (+0,378%), nên đã tắt. "Oracle (nhiễu)" là +1,156% — [solver_cpp/ml/report.json](/home/user/iu_hackathon/solver_cpp/ml/report.json) [N]
- Nhiễu seed: cùng một khối, 8 seed × 38 s cho mật độ 0,776–0,807. Gấp 4 thời gian chỉ được +0,4%. Seed tốt nhất ở 19 s cũng là seed tốt nhất ở 77 s (**quan sát trên 1 khối**) — [solver_cpp/EXPERIMENTS.md](/home/user/iu_hackathon/solver_cpp/EXPERIMENTS.md) [N]
- Giai đoạn B chỉ rút ngắn khối thẳng trung bình 0,54%; mật độ được quyết định chủ yếu ở giai đoạn A — cùng nguồn [N]
- Chạy lại nhiều lượt ngắn (`--restarts`, 5 lượt): +4 bộ/250 đề, +0,15 ± 0,12 điểm %, đã gỡ. Dồn luồng vào khối gần đạt n+1: 316 so với 319 bộ, đã gỡ — cùng nguồn [N]
- **Đua seed chưa có trong mã.** `main.cpp` có cờ `halving` nhưng ghi chú là "reserved flag"; phần trợ giúp lại viết "two-wave multi-seed screening". Hàm `two_stages` chỉ gọi `run_tiles` một lần ở giai đoạn A, mỗi luồng 1 việc — [solver_cpp/src/main.cpp](/home/user/iu_hackathon/solver_cpp/src/main.cpp) [N]
- So 2 bản đo 1000 đề mới nhất (19.087 và 18.953 bộ): chọn đúng bản tốt hơn cho từng đề cũng chỉ thêm **13 bộ/1000 đề** so với luôn dùng bản mới — tính từ [pc_8t_spoon2_duoi8.csv](/home/user/iu_hackathon/results/pc_8t_spoon2_duoi8.csv) và [pc_8t_duoi8.csv](/home/user/iu_hackathon/results/pc_8t_duoi8.csv) [N]

### Inferences
- **Trần của chọn cấu hình theo đề có thể chỉ là nhiễu.** Với 5 cấu hình, 2 seed và nhiễu ~1,1%/seed, lấy max sẽ tự sinh ra ~0,9 điểm % (1,16 × 1,1/√2). Phần dư "oracle" quan sát được là 1,156 − 0,378 ≈ 0,78 điểm %. Không có bằng chứng về tín hiệu thật để học.
- **Trần của đua seed.** Nếu mật độ theo seed gần chuẩn với σ ≈ 1,1%, kỳ vọng của max là +1,6 điểm % với 8 seed, +1,9 với 16, +2,1 với 24. Tăng từ 8 lên 16 seed mà không giảm chất lượng mỗi seed cho tối đa ~+0,4 điểm %, tức ~+0,09 bộ/đề. Con số thực sẽ thấp hơn, vì 8 luồng đang chạy các k và kiểu ghép khác nhau, và mỗi seed bị chia bớt giờ.
- `--restarts` không bác bỏ hạng 1: nó chạy lại từ đầu và không bỏ sớm lượt kém. Nhưng nó là lời cảnh báo.

### Gaps
- Chưa có log quỹ đạo nhiều seed trên nhiều đề, nên chưa biết tương quan giữa kết quả sớm và kết quả cuối. Đây là phép đo quyết định cho hạng 1.

## Câu hỏi 1: Các phương pháp ML xếp hình bất quy tắc đã công bố so với heuristic mạnh

### Takeaway
Phương pháp học đầu–cuối tốt nhất tìm được chỉ nhỉnh hơn sparrow ở đề **4 mảnh** và thua ở **8 mảnh**. GFPack/GFPack++ so với SVGnest và NFP, không thấy so với sparrow. Kết quả đáng học nhất là GeoNest, vì nó dùng ML bên trong tìm kiếm lân cận lớn.

### Cited Findings
**RL + transformer (Lehuger & Henon-Just, 6/2026)**
- Agent nhỉnh hơn sparrow một chút ở đề 4 đa giác; còn "scaling gap" rõ ở đề 8 đa giác. Sparrow phải được sửa cho bài toán hộp tự do và chạy 3 lần mỗi chiều cao — [arXiv 2606.10611](https://arxiv.org/html/2606.10611v1) [S]
- Một đoạn trích nêu mức thua trung bình 3,76% diện tích, không rõ cho nhóm đề nào — [arXiv 2606.10611](https://arxiv.org/pdf/2606.10611) [S]
- Repo yêu cầu GPU CUDA. Bảng README: P4 81,18%, P8 81,79% trên 15 đề kiểm tra. Cấu hình huấn luyện mẫu nhắc tới checkpoint tên `checkpoint_9953280000.pt` (có vẻ là ~10 tỉ bước, README không giải thích) — [github.com/alehuger/rl_nester](https://github.com/alehuger/rl_nester) [P]

**Diffusion/score-based (GFPack, GFPack++)**
- Rập may, 48 đa giác: GFPack++ 74,25%, chồng lấn 0,08%, 7,9 s; GFPack 69,82%, 0,85%, 81,2 s; bản GFPack++ (E) 77,04%, 0,00%, 10,5 s — [arXiv 2406.07579](https://arxiv.org/html/2406.07579) [S]
- Mốc so sánh là XAtlas, NFP và SVGnest; SVGnest đồng thời là **thuật toán thầy** sinh dữ liệu. Một bảng ghi SVGnest 70,98% trên rập may, nhưng cột khó đọc trong đoạn trích — cùng nguồn [S]
- Tỉ lệ lời giải hợp lệ 100% / 98,4% / 96,3% trên 3 bộ dữ liệu, tức không bảo đảm hợp lệ — cùng nguồn [S]
- README: học "từ minh họa của thầy", huấn luyện bằng `torchrun` phân tán, đánh giá mặc định trên 1 GPU — [github.com/TimHsue/GFPack-pp](https://github.com/TimHsue/GFPack-pp) [P]

**RL chọn vùng sửa trong LNS (GeoNest, 9/2026)** — bài toán gần nhất với "ML bên trong tìm kiếm"
- Ghép đa giác chưa đặt được với hốc trống, tìm mảnh đang chặn, rồi chính sách đồ thị (học bằng RL) chọn bài toán con để giải — [arXiv 2609.38863](https://arxiv.org/abs/2609.38863) [S]
- Cùng ngân sách 650 s: hơn PackingSolver ~0,9 điểm % trung bình trên 3 bộ chính, ~0,6 trên bộ công nghiệp giữ lại (14 đề CAD) — [arXiv 2609.38863](https://arxiv.org/pdf/2609.38863) [S]
- Tách phần đóng góp: LNS thường +0,37, GeoNest +0,87; các nước "biết lỗi" chiếm **phần lớn** mức hơn LNS thường. Bộ chọn học được vẫn hơn Random, Score và MLP một cách có ý nghĩa — [arXiv 2609.38863](https://arxiv.org/html/2609.38863) [S]
- Thùng chứa hình tròn; mốc là PackingSolver, không phải sparrow — cùng nguồn [S]

**Heuristic mạnh để đối chiếu**
- Sparrow "vượt trội nhất quán" so với các phương pháp tốt nhất trước đó, mã Rust — [arXiv 2509.13329](https://arxiv.org/abs/2509.13329) [S]. Mặc định 600 s; lệnh benchmark trong README là 1200 s trên Ryzen 9 7950X — [README thí nghiệm](https://github.com/JeroenGar/sparrow/tree/main/data/experiments) [P]
- Cuộc thi Kaggle Santa 2025 (xếp 1–200 cây giống nhau): hạng 1 dùng thuật toán di truyền + "GPU relaxation" ([repo](https://github.com/jcottaar/packing) [P cho link và tên bài, S cho nội dung]); hạng 2 dùng luyện kim, tìm kiếm cục bộ lặp, beam search ([bài viết](https://www.kaggle.com/competitions/santa-2025/writeups/2nd-place-simulated-annealing-iterated-local-sea) [S]); hạng 3 dùng sparrow tùy biến ([bài viết](https://www.kaggle.com/competitions/santa-2025/writeups/third-place-solution-a-customized-sparrow-algorit) [S]). Không thấy nhắc tới mô hình học máy.

**Dự đoán hiệu suất xếp**
- GNN + CNN dự đoán hiệu suất, dữ liệu 100.000 tác vụ xếp thật — [Zenodo](https://zenodo.org/records/6610253), [HAL](https://hal.science/hal-03952756/) [S]
- CNN + GNN cho rập may, nhãn từ Deepnest: MAE 0,0347, RMSE 0,0410 — [MDPI Algorithms](https://www.mdpi.com/1999-4893/19/9/757) [S]

### Inferences
- **Mốc yếu.** GFPack++ được dạy bởi SVGnest và so với SVGnest. "Nhanh hơn, chặt hơn" trong bài không nói gì về sparrow hay về solver này. Không được so 74–77% của họ với 82,4% của repo, vì khác bộ rập, số mảnh, khổ và luật khe.
- Với GeoNest, thứ chuyển giao được ngay là **luật** tạo vùng lân cận theo hốc trống và mảnh chặn. Phần mạng chỉ là lớp thêm. 650 s dài gấp ~5,7 lần 115 s, nên mức lợi có thể co lại.
- MAE 3,5 điểm % khi dự đoán hiệu suất là quá thô: thêm 1 bộ cần trung bình ~5,1 điểm % mật độ, và quyết định ở đây cần sai số < 1 điểm %.
- Học hàm chồng lấn hoặc NFP không hợp lý: `eval` hiện ~2 µs và mọi thay đổi làm mỗi bước dời đắt hơn đều kém đi trong thí nghiệm nội bộ.

### Gaps
- Không tìm thấy bài nào so GFPack++ với sparrow ở cùng thời gian, cũng không tìm thấy mạng thay NFP/chồng lấn hay mạng dự đoán ghép cặp cho nesting.
- Chưa có thời gian chạy và số tham số của PoT, GeoNest và GFPack++; cần mở bài gốc.

## Câu hỏi 2: ML quanh solver (chọn thuật toán, dò tham số, dừng sớm, bandit, khởi tạo)

### Takeaway
Dò tham số tự động có nền tảng tốt, nhưng mức lợi phụ thuộc mặc định đã tốt tới đâu. Bandit chọn nước đi có bằng chứng **yếu** (+0,14%). Dừng sớm/khởi động lại có học là hướng có lý, bằng chứng mới ở định tuyến xe.

### Cited Findings
- **Dò tham số:** irace và SMAC giảm thời gian giải SCIP trung bình 9–20% so với thiết lập sẵn tốt nhất — [Honda Research](https://www.honda-ri.de/pubs/pdf/4236.pdf) [S]. Đây là lợi về tốc độ, không phải chất lượng nghiệm.
- Trong định tuyến xe, cấu hình do SMAC tìm hơn mặc định ở 84,1% số lần thử — [Journal on Vehicle Routing Algorithms](https://d-nb.info/1181325730/34) [S]
- Khi chọn mặt cắt MILP, lợi trung vị nhỏ: 1,6% (train) và 2,5% (test) — [arXiv 2202.10962](https://arxiv.org/pdf/2202.10962) [S]
- irace-evo dò cả tham số lẫn mã bằng LLM, có thử trên bin packing kích thước thay đổi; mới cho sửa đúng 1 hàm — [arXiv 2511.14794](https://arxiv.org/pdf/2511.14794) [S]
- **Chọn thuật toán theo đề:** khảo sát ghi mức lấp 25–96% khoảng cách giữa solver đơn tốt nhất và lựa chọn lý tưởng — [Kerschke và cộng sự](https://arxiv.org/html/1811.11597v1) [S]. Trong tối ưu hộp đen, ~20% phần mất là do thời gian tính đặc trưng — [arXiv 2605.04954](https://arxiv.org/html/2605.04954) [S]
- **Bandit/lớp thích nghi:** phân tích tổng hợp 25 cài đặt ALNS cho thấy lớp thích nghi chỉ cải thiện trung bình 0,14% — Turkeš, Sörensen, Hvattum, EJOR 292(2), [bản working paper](https://ideas.repec.org/p/ant/wpaper/2019002.html) [S]; dữ liệu đi kèm ở [DTU](https://orbit.dtu.dk/en/publications/data-for-a-meta-analysis-of-the-adaptive-layer-in-adaptive-large-/) [S]
- **Khởi động lại có học:** L2R huấn luyện mạng giá trị dự đoán kết quả cuối từ nghiệm ban đầu, rồi lọc điểm xuất phát; hơn bản không học trên CVRP — [arXiv 2008.03424](https://arxiv.org/pdf/2008.03424) [S]
- **Successive halving/ASHA:** cho nhiều cấu hình chạy ngắn, giữ phần tốt nhất, lặp lại; có bản cho nhiều luồng bất đồng bộ — [arXiv 1810.05934](https://arxiv.org/pdf/1810.05934) [S]

### Inferences
- Các mức lợi lớn của "chọn thuật toán" đến từ những bài toán mà solver bổ sung nhau mạnh. Ở đây hai bản solver gần nhất chỉ bổ sung nhau 13 bộ/1000 đề, nên AutoFolio và bộ chọn theo đề xếp thấp.
- Với seed nhiễu, đua thích ứng **quan sát trực tiếp** chất lượng của lượt chạy đang diễn ra, thay vì đoán từ hình dạng rập. Vì vậy nó ít phụ thuộc phân bố dữ liệu và an toàn hơn với đề ẩn (hình tròn, 30 loại mảnh).
- Thiết kế gợi ý cho hạng 1: 16 lượt × 8 s, giữ 8 lượt, tới ~20 s giữ 4, rồi luồng trống chạy tiếp bản sao đã xáo trộn của các lượt tốt. Luôn giữ ít nhất 1 lượt cho mỗi k cần để ráp n+1 bộ, vì khối ngắn nhất chưa chắc là khối cần dùng.
- Danh sách tham số cho hạng 2 (có trong `search.hpp`/`main.cpp`): `sep_no_improve`, `sep_strikes`, `shrink_init`, `shrink_min`, `max_fails`, `disrupt_every`, `pool_tries`, `container_samples`, `focused_samples`, `refine_min`, `stage_a`, `paired_share`, `tile_mm`, `tile_frac`. Phần lớn đã quét **từng cái một**; phần chưa khai thác là tương tác giữa chúng.

### Gaps
- Không tìm thấy số liệu dò tham số tự động cho nesting, cũng không tìm thấy bài về mô hình dừng lượt giữa chừng cho nesting.

## Câu hỏi 3: LLM tự tìm thuật toán (FunSearch, AlphaEvolve, OpenEvolve, ShinkaEvolve, EoH, ReEvo)

### Takeaway
Dùng LLM sửa một thành phần của solver mạnh rồi chọn lọc offline đã có kết quả thật ở định tuyến xe và xếp hình tròn. Nhưng nghiên cứu phản biện cho thấy lấy mẫu độc lập đơn giản thường ngang với khung tiến hóa phức tạp. Chưa tìm thấy bài nào cho nesting bất quy tắc.

### Cited Findings
**Kết quả tích cực**
- AILS-AHD (LLM chỉ thiết kế phần "phá", các phần khác do người viết): 8/10 nghiệm tốt nhất mới trên bộ AGS cỡ lớn của CVRPLib — [arXiv 2602.23092](https://www.alphaxiv.org/abs/2602.23092) [S]. Nguồn khác đếm 9, gồm 1 ở bộ X.
- Hai trong ba đội dẫn đầu cuộc thi CVRPLib BKS dùng LLM để tiến hóa heuristic trong metaheuristic của họ — [arXiv 2601.11467](https://arxiv.org/pdf/2601.11467) [S]
- PyVRP+ dùng LLM sửa thành phần của HGS (Python, phần nóng C++) — [arXiv 2604.07872](https://arxiv.org/pdf/2604.07872) [S]. Các con số gap trong đoạn trích không rõ nghĩa, không nên trích.
- AlphaEvolve: heuristic lập lịch Borg thu hồi trung bình 0,7% tài nguyên tính toán của Google — [blog DeepMind](https://deepmind.google/blog/alphaevolve-a-gemini-powered-coding-agent-for-designing-advanced-algorithms/) [S]
- Discovery Loop: 10 kỷ lục Packomania (N trong 101–114), hơn 2,4–5,4%, trong 15 vòng, chi phí LLM 27,72 USD, được Packomania chấp nhận — [README](https://github.com/ucsandman/discovery-loop) [P], [arXiv 2609.05093](https://arxiv.org/html/2609.05093v1) [S]
- ShinkaEvolve: n = 26 hình tròn, tổng bán kính 2,635983 sau ~150 lần chấm; AlphaEvolve 2,635 — [arXiv 2509.19349](https://arxiv.org/pdf/2509.19349) [S]

**Phản chứng**
- "Simple Baselines are Competitive with Code Evolution": lấy mẫu độc lập và lấy mẫu tuần tự ngang hoặc hơn các khung phức tạp ở cả 3 miền thử; không gian tìm kiếm, kiến thức trong prompt và độ tin cậy của phép chấm quan trọng hơn thuật toán tiến hóa — [arXiv 2602.16805](https://arxiv.org/html/2602.16805) [S]. Một bài sau phản biện rằng các mốc này không nhất quán hơn AlphaEvolve/ShinkaEvolve — [arXiv 2609.25510](https://arxiv.org/pdf/2609.25510) [S]
- Heuristic bin packing của FunSearch rút về luật ngưỡng đơn giản: ab-FirstFit +2,1% so với +2,0% (c12); ab-WorstFit 3,3% ngang c14 — [arXiv 2510.27353](https://arxiv.org/pdf/2510.27353) [S]
- Xếp thùng 3D, LLM viết trọn solver: chỉ ngang heuristic tham lam do người viết. Khi cấy **hàm chấm điểm** của LLM vào metaheuristic của người thì gần bằng solver tốt, nhưng hiệu quả giảm khi ràng buộc chặt — [arXiv 2509.02297](https://arxiv.org/html/2509.02297v1) [S]
- Với Discovery Loop, một bình luận độc lập nói 10 kỷ lục đã bị phá bởi **chương trình khởi đầu**; các vòng LLM chỉ nâng điểm gộp 59,39 → 59,98 — [AGI Hunt](https://agihunt.info/en/papers/2609.05093) [S, nguồn thứ cấp]. README của chính dự án ghi các bài toán khác (CVRP, MIPLIB…) là "unvalidated" — [README](https://github.com/ucsandman/discovery-loop) [P]

**Công cụ và chi phí**
- OpenEvolve có ví dụ tiến hóa mã Rust; bảng ngôn ngữ ghi "Python, Rust, R, Metal" — [README](https://github.com/algorithmicsuperintelligence/openevolve) [P]
- ShinkaEvolve có tham số `language` và trần chi phí `max_api_costs` (không phải giới hạn cứng) — [README](https://github.com/SakanaAI/ShinkaEvolve) [P]
- So trực tiếp trên hình tròn: một khung khác đạt 2,63598 sau 63 lần chấm, tốn 3,18 USD; OpenEvolve đạt 2,6307 với hơn 3 lần số lượt — [arXiv 2605.19633](https://arxiv.org/pdf/2605.19633) [S, do tác giả khung kia báo cáo]
- AlphaEvolve không có mã công khai; repo kết quả ghi rõ "does not contain the code to run AlphaEvolve" — [README](https://github.com/google-deepmind/alphaevolve_results) [P]

### Inferences
- Với solver C++ này, chi phí nút cổ chai là **CPU chấm điểm**, không phải tiền LLM. Lọc 40 đề × 1 seed × 20 s trên 4 nhân ≈ 200 s mỗi ứng viên cộng thời gian biên dịch; 100 ứng viên ≈ 5,6 giờ. Hình tròn chấm gần như không nhiễu, còn ở đây nhiễu lớn hơn hiệu ứng, nên cách chọn "lấy điểm cao nhất" sẽ chọn trúng may mắn.
- Bắt đầu bằng 20–30 đề xuất độc lập cho **một** hàm, có ghi sẵn bảng "đã thử và thất bại" trong `EXPERIMENTS.md` vào prompt. Chỉ dựng khung tiến hóa nếu đợt này cho ít nhất một ứng viên sống sót qua đề giữ lại.
- Hàm phù hợp: chọn nước xáo trộn khi kẹt (`disrupt_hotspot`), cập nhật trọng số GLS, luật chọn mảnh lấp hốc, luật cấp giờ cho các khối. Không động vào kiểm tra va chạm chính xác, verifier, xuất file.
- Tuân thủ: mã do LLM sinh phải khai trong `AI_USAGE.md`. Nhớ rằng đây là "AI giúp viết thuật toán", không phải "AI chạy lúc giải".

### Gaps
- Không tìm thấy chi phí token/USD đáng tin của AlphaEvolve hay các bản LLM + CVRP, cũng không có kết quả so cùng thời gian của AILS-AHD.

## Câu hỏi 4: Cái nào chạy được với ~1000 đề và CPU vài ms tới vài giây?

### Takeaway
Hợp: cây tăng cường trên đặc trưng bảng, đua seed, dò tham số, LLM offline. Không hợp: diffusion hoặc RL đầu–cuối.

### Cited Findings
- Đặc trưng tĩnh tốn 1–5 ms/đề, mô hình LightGBM ~340 KB dạng JSON — [results/lgbm_report.md](/home/user/iu_hackathon/results/lgbm_report.md) [N]
- Lõi C++ đã có sẵn đường nhúng cây LightGBM thành mảng, không cần thư viện lúc chạy — [solver_cpp/src/learned.cpp](/home/user/iu_hackathon/solver_cpp/src/learned.cpp) [N]
- Mốc quy mô dữ liệu của bài công bố: 100.000 tác vụ cho GNN dự đoán hiệu suất ([Zenodo](https://zenodo.org/records/6610253) [S]); cấu hình huấn luyện mẫu 100 triệu bước cho RL ([rl_nester](https://github.com/alehuger/rl_nester) [P])

### Inferences
| Hướng | 1000 đề đủ? | CPU lúc chạy | Lệch miền (hình tròn, 30 loại, 256 đỉnh) |
|---|---|---|---|
| Đua seed không ML | Không cần dữ liệu | 0 | An toàn |
| Đua seed + LightGBM | Đủ: mỗi đề sinh nhiều quỹ đạo | µs | Khá an toàn nếu đầu vào là tỉ lệ (chiều dài/cận dưới, độ dốc), không phải hình dạng |
| Dò tham số, LLM offline | Đủ để chấm | 0 | Cần thêm đề stress vào tập chấm |
| Xếp hạng cặp | Có thể: nhiều cặp mỗi đề | ms | Trung bình |
| GNN chọn vùng sửa | Có thể, nhiều quyết định mỗi đề | ms/lần | Trung bình |
| GNN/diffusion khởi tạo | Rất ít | giây, chưa đo | Cao |
- Đề train toàn rập quần. Mọi mô hình phải có **đường lui**: đặc trưng ngoài khoảng đã học, hoặc có hình tròn, thì dùng luật cố định.

### Gaps
- Chưa có số đo độ trễ CPU của GFPack++/PoT.

## Câu hỏi 5: Đánh giá lợi của ML sao cho không tự lừa mình

### Takeaway
Dùng mật độ liên tục, so cặp cùng đề cùng seed, để lọc; dùng số bộ trên tập lớn để chốt. Làm tròn số bộ **không** làm mất lợi tính trung bình: +1 điểm % mật độ ≈ +0,23 bộ/đề. Nó chỉ làm phép đo nhiễu hơn.

### Cited Findings
- COSEAL khuyên: định trước phép kiểm định cùng thiết kế thí nghiệm, luôn có mốc ngẫu nhiên, xem biến thiên giữa các seed; thử thêm trên tập con sau khi phép chính thất bại sẽ tăng dương tính giả — [arXiv 2512.16491](https://arxiv.org/html/2512.16491v2) [S]
- Dò trên một seed cho kết quả tốt trên seed đó nhưng không tổng quát sang seed khác; nên dò trên nhiều seed — [JMLR 25, 23-0183](https://jmlr.org/papers/volume25/23-0183/23-0183.pdf) [S, không chắc đoạn trích đúng từ bài này]
- "Quá dò" (over-tuning) là một cạm bẫy có tên riêng trong dò tham số — [Eggensperger, Lindauer, Hutter, JAIR 2019](https://arxiv.org/pdf/1705.06058) [S]
- Dùng chung số ngẫu nhiên (cặp seed) có thể giảm phương sai — [arXiv 2007.03488](https://arxiv.org/pdf/2007.03488) [S, không chắc đoạn trích đúng từ bài này]
- Bài học tại chỗ: danh mục BLF được chọn trên 40 đề cho +10 bộ, nhưng ngang mốc trên 1000 đề — [scripts/QUY_TRINH_DO.md](/home/user/iu_hackathon/scripts/QUY_TRINH_DO.md) [N]
- Lợi ở mức khối co lại nhiều khi lên toàn tập: +0,61 ± 0,14 → +0,11 ± 0,06 điểm % — [solver_cpp/EXPERIMENTS.md](/home/user/iu_hackathon/solver_cpp/EXPERIMENTS.md) [N]
- Độ lệch chuẩn của hiệu số bộ giữa 2 bản đo gần nhất là 0,377 bộ/đề, tức sai số chuẩn 0,012 trên 1000 đề — tính từ 2 CSV `pc_8t_*` [N]

### Inferences
- **Quy đổi:** diện tích 1 bộ trung bình 5,1% tấm vải. Nếu phần lẻ phân bố đều, +0,5 điểm % ≈ +0,115 bộ/đề. Ngưỡng +0,03 bộ/đề của team ≈ **+0,13 điểm %** mật độ toàn tấm.
- **Cỡ mẫu** (lực 80%, α 5% hai phía): để thấy +0,03 bộ/đề bằng số bộ cần ~1.240 đề, tức 1000 đề còn hơi thiếu. Bằng mật độ khối (độ lệch chuẩn hiệu số ~0,9 điểm % mỗi đề khi 2 seed × 40 s) cần ~370 đề. Tính theo giờ-luồng: ~16 so với ~630, rẻ hơn khoảng 39 lần. Đổi lại, lợi mức khối chỉ chuyển một phần sang toàn tập.
- **Quy trình 4 bước đề xuất:**
  1. Đo trần bằng oracle offline. Trần nhỏ hoặc bằng mức do nhiễu sinh ra thì dừng.
  2. Lọc: mật độ khối, so cặp, 40 đề × 2 seed. Loại bản kém rõ rệt.
  3. Xác nhận trên 200+ đề và seed **chưa từng dùng để chọn**; chỉ mang tối đa 3 ứng viên. Đo lại từ đầu, không dùng lại điểm lúc lọc.
  4. Chốt bằng 1000 đề đầy đủ, với ngưỡng cũ ≥ +0,03 bộ/đề. Báo cáo Δ, khoảng tin cậy và số đề hơn/kém.
- **Ba mốc bắt buộc** cho mọi thành phần ML: (a) luật cố định tốt nhất, (b) chọn ngẫu nhiên, (c) dùng chính thời gian đó để chạy GLS thêm.
- Chia fold theo **đề**, không theo dòng log. Kiểm tra thêm một tập lệch miền (14 đề stress + đề sinh có hình tròn/30 loại) với yêu cầu "không kém đi".
- Chỉ số liên tục nên ghi cho cả lần chạy đầy đủ: chiều dài ngắn nhất ước tính cho n+1 bộ so với 6000 mm.

### Gaps
- Độ lệch chuẩn 0,9 điểm % suy từ sai số chuẩn ±0,14 trên 40 đề; chưa tính trực tiếp từ dữ liệu thô.

## Câu hỏi 6: Giấy phép

### Takeaway
Bộ công cụ nên dùng (LightGBM, Optuna, SMAC, OpenEvolve, ShinkaEvolve) đều là MIT/BSD/Apache-2.0. Cần tránh: irace (GPL), GFPack-pp (không có LICENSE) và mã giải nhất Santa 2025 (CC BY-SA).

### Cited Findings
| Thành phần | Giấy phép | Nguồn |
|---|---|---|
| LightGBM | MIT | [LICENSE](https://github.com/lightgbm-org/LightGBM) [P] |
| ONNX Runtime 1.32.0 | MIT | [PyPI](https://pypi.org/project/onnxruntime/) [P] |
| PyTorch 2.16.0 | Nhiều giấy phép thoáng (BSD-3, BSD-2, Apache-2.0, MIT, BSL-1.0, ISC, Zlib) | [PyPI](https://pypi.org/project/torch/) [P] |
| Optuna 5.1.0 | MIT | [PyPI](https://pypi.org/project/optuna/) [P] |
| SMAC3 2.4.1 | BSD-3-Clause | [LICENSE](https://github.com/automl/SMAC3) [P] |
| AutoFolio | Kiểu BSD; commit cuối 10/2023 | [LICENSE](https://github.com/automl/AutoFolio) [P] |
| pycma 4.6.0 | BSD-3-Clause | [PyPI](https://pypi.org/project/cma/) [P] |
| XGBoost 3.5.0, Treelite 5.0.0 | Apache-2.0 | [PyPI](https://pypi.org/project/xgboost/), [PyPI](https://pypi.org/project/treelite/) [P] |
| **irace** | **GPL (≥ 2)** | [DESCRIPTION](https://github.com/MLopez-Ibanez/irace) [P] |
| OpenEvolve, ShinkaEvolve, FunSearch | Apache-2.0 | [OpenEvolve](https://github.com/algorithmicsuperintelligence/openevolve), [ShinkaEvolve](https://github.com/SakanaAI/ShinkaEvolve), [FunSearch](https://github.com/google-deepmind/funsearch) [P] |
| EoH, ReEvo, Discovery Loop | MIT | [EoH](https://github.com/FeiLiu36/EoH), [ReEvo](https://github.com/ai4co/reevo), [Discovery Loop](https://github.com/ucsandman/discovery-loop) [P] |
| sparrow | MIT | [LICENSE](https://github.com/JeroenGar/sparrow) [P] |
| rl_nester | MIT, nhưng phụ thuộc CGAL qua `cgalpy` | [README](https://github.com/alehuger/rl_nester) [P] |
| **GFPack-pp** | **Không có file LICENSE trong repo** | [repo](https://github.com/TimHsue/GFPack-pp) [P] |
| **Santa 2025 hạng 1** | **CC BY-SA 4.0** (phải giữ cùng giấy phép) | [readme](https://github.com/jcottaar/packing) [P] |

### Inferences
- Không có LICENSE nghĩa là mặc định không được cấp quyền dùng lại; không chép mã hay trọng số của GFPack-pp.
- Dùng irace offline để tìm tham số thường không làm mã nộp thành GPL, nhưng Optuna/SMAC làm được việc tương tự, nên không cần chịu rủi ro này. Đây không phải tư vấn pháp lý.
- Cách gọn nhất để giao nộp: xuất cây thành mảng C++ như hiện tại. Khi đó máy chấm không cần LightGBM hay ONNX Runtime.

### Gaps
- Chưa kiểm tra giấy phép của các gói CGAL mà `cgalpy` dùng (nhiều phần của CGAL là GPL theo hiểu biết chung, chưa xác minh ở đây).
