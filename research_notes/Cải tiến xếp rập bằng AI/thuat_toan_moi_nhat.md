# Thuật toán xếp mảnh 2D bất quy tắc (không dùng ML), tính đến 12/2026

*Quy ước nhãn: **[snippet]** = chỉ thấy trong kết quả tìm kiếm, chưa mở được trang gốc (arxiv.org, kaggle.com và trang của một hãng phần mềm bị chặn mạng). **[tự tính]** = tôi tính từ log/dữ liệu thô tác giả công bố. Không ghi nhãn = đọc trực tiếp trên GitHub.*

## 1. Phương pháp nào mạnh nhất trên benchmark may mặc?

### Takeaway
Sparrow (GLS, cho phép chồng lấn tạm) vẫn là mốc chuẩn; các engine mới năm 2026 hơn nó trung bình dưới khoảng 1%, và phần lớn tự báo cáo. Không thấy phương pháp không-ML nào hứa hẹn bước nhảy vài điểm % so với GLS cùng kiểu.

### Cited Findings
- Sparrow có giấy phép MIT ([repo](https://github.com/JeroenGar/sparrow)); bài báo gốc: [arXiv 2509.13329](https://arxiv.org/abs/2509.13329) **[snippet]**.
- Mật độ trung bình / tốt nhất (%) của sparrow, 100 lần chạy × 1200 s, 3 worker, Ryzen 9 7950X **[tự tính]** từ [log tác giả công bố](https://github.com/JeroenGar/sparrow/tree/main/data/experiments):

| Bộ | TB | Tốt nhất | Bộ | TB | Tốt nhất |
|---|---|---|---|---|---|
| trousers | 91,73 | 92,29 | shirts | 89,66 | 90,86 |
| marques | 90,93 | 91,42 | swim | 78,26 | 79,83 |
| albano | 89,47 | 89,67 | dagli | 89,26 | 90,17 |
| fu | 92,23 | 92,40 | mao | 86,14 | 86,83 |
| jakobs1 | 89,08 | 89,25 | jakobs2 | 84,76 | 86,96 |
| blaz1 | 84,67 | 86,01 | shapes0 | 68,59 | 69,97 |
| shapes1 | 75,68 | 76,72 | | | |

- Pha nén cuối (240 s) của sparrow chỉ thêm 0,05–0,27 điểm % trên 13 bộ ESICUP và 0,24–0,75 trên bộ gardeyn **[tự tính]** từ cùng [log](https://github.com/JeroenGar/sparrow/tree/main/data/experiments).
- Kỷ lục tốt nhất của sparrow trên swim/shirts/trousers là 79,83/90,92/92,62, so với 75,94/88,96/91,06 trước đó ([arXiv 2509.13329](https://arxiv.org/abs/2509.13329)) **[snippet]**. Số của ROMA/GCS lấy từ bài báo của họ, không chạy lại trên cùng máy **[snippet]**.
- Tính toán thêm trên 6 kỷ lục (10/2026) chỉ rút ngắn 0,028–0,468% ([PR #175](https://github.com/JeroenGar/sparrow/pull/175)).
- Đường cong thời gian của sparrow 1 luồng, 5 seed, tấm 2500 × 1250, khe 5 mm: 60 s → 600 s rút ngắn 1,19% (trousers), 1,18% (shirts), trung bình 1,82% trên 23 bộ; 10 s → 60 s là 2,17% **[tự tính]** từ [dữ liệu Dunnock](https://github.com/Polhem-AB/dunnock/tree/main/benchmarks/results/2.0.0/rivals).
- **Dunnock** (Apache-2.0, C++17): chiều dài trung vị ngắn hơn sparrow 0,74/0,46/0,54% ở 10/60/600 s trên bộ công khai và 1,64–1,85% trên bộ giữ kín. Tự báo cáo, 1 luồng, chỉ xoay bước 90° ([README benchmark](https://github.com/Polhem-AB/dunnock/blob/main/benchmarks/README.md)).
- Ablation Dunnock (35 bộ, preset fast), chiều dài tăng khi tắt từng phần **[tự tính]** từ [các dòng ablation](https://github.com/Polhem-AB/dunnock/tree/main/benchmarks/paper/ablation): tắt pha GLS "squeeze" +14,7%; tắt beam search −0,04%; tắt nén cuối +0,03%; dùng đường bao thô +0,27%.
- **PackingSolver** (MIT, C++), engine kiểu sparrow: khoảng cách trung bình tới kỷ lục 1,54 so với 1,69 của sparrow; 13 bộ, 120 s, 2 seed ([PR #725](https://github.com/fontanf/packingsolver/pull/725)).
- Hãng phần mềm: PolygonLogix 86,889% so với sparrow 86,687%, 60 s ([trang hãng](https://polygonlogix.com/nesting-benchmark)) **[snippet]**; Velmar Cut 87,65% so với một phần mềm thương mại khác 86,89%, 60 s ([trang hãng](https://velmar.io/velmar-cut/benchmarks)) **[snippet]**. Cả hai là số của bên bán.
- GCDH (Umetani & Murakami 2022) dùng coordinate descent + GLS trên hình raster độ phân giải cao ([EJOR](https://www.sciencedirect.com/science/article/pii/S0377221722002582)) **[snippet]**. GCS (Elkeran 2013) dùng ghép đôi mảnh + guided cuckoo search ([bản mô tả](https://www.researchgate.net/publication/270725215)) **[snippet]**.

### Inferences
- 82,4% của solver không so trực tiếp được với 91,7% của trousers: tấm cố định, số bộ nguyên, khe 1 mm và hình dạng đều khác.
- Pha nén cuối gần như không phải chỗ còn lợi; lợi nằm ở *cách sắp* (topology) tìm được lúc co dải. Kết quả nội bộ (giai đoạn B chỉ rút 0,54%) khớp với điều này.
- Tăng 10 lần thời gian cho khoảng 1,2% trên đồ may, cùng cỡ với số nội bộ (4 lần → +0,4%). Tối ưu tốc độ thuần túy khó bù được mức trung vị 2,4% cần để thêm một bộ.

### Gaps
- Chưa có số mật độ kiểm chứng được cho GCS, GCDH, ROMA; một snippet về ROMA mâu thuẫn nên đã bỏ.
- Chưa có bên thứ ba độc lập xác nhận Dunnock, PackingSolver hay các hãng hơn sparrow.

## 2. Xoay liên tục được lợi bao nhiêu?

### Takeaway
Không tìm thấy số liệu có kiểm soát nào chứng minh xoay liên tục hay nghiêng nhỏ có lợi đáng kể trên rập may. Cách rẻ nhất là thêm bước xoay nhỏ vào coordinate descent; NLP/phi-function quá chậm cho hàng trăm mảnh.

### Cited Findings
- Sparrow hỗ trợ xoay liên tục từ 06/2025, PR không kèm số lợi ích ([PR #89](https://github.com/JeroenGar/sparrow/pull/89)). Bước xoay tinh chỉnh 5°→1° rồi 0,5°→0,05° ([consts.rs](https://github.com/JeroenGar/sparrow/blob/main/src/consts.rs)).
- Trường hợp có số: mảnh vành khuyên mỏng, 300 s, sparrow xoay tự do cho 454,1 so với 466 khi giới hạn tập góc (ngắn hơn khoảng 2,6%) ([PR #878](https://github.com/fontanf/packingsolver/pull/878)). Hình này rất khác rập may.
- Engine NLP (quasi-phi) của PackingSolver: mỗi bước ≤ ±5°, tốn 0,1 s đến vài giây, bài lớn "barely moves", cần Knitro thương mại ([tài liệu](https://github.com/fontanf/packingsolver/blob/master/doc/internals/irregular/local_search_nonlinear_programming.rst)).
- L-BFGS trên bình phương penetration depth (góc cố định) thua rõ engine lấy mẫu ở 60 s: fu 36,05 so với 31,69; jakobs1 13,40 so với 11,00 ([PR #746](https://github.com/fontanf/packingsolver/pull/746)).
- Trên bài một hình lặp lại, giải nhất Santa 2025 dùng L-BFGS trên GPU với gradient giải tích gồm cả góc, chạy trên RTX 5090 ([repo](https://github.com/jcottaar/packing)).
- Các mô hình separation-line + IPOPT ([arXiv 1707.07177](https://arxiv.org/abs/1707.07177)) và khảo sát xoay liên tục ([USP](https://repositorio.usp.br/directbitstream/715b17a5-ab93-4e5f-9cd4-bde32a88dd4f/3014421.pdf)) **[snippet]**.
- Blog ngành may nói nghiêng 1–2 "percent" có thể tăng hiệu suất "noticeably", không có số đo ([Textile Era](http://textileera.blogspot.com/2013/09/garment-marker-marker-efficiency.html)) **[snippet]**.

### Inferences
- Thử nghiệm nội bộ `--free` kém đi là hợp lý: không gian tìm rộng hơn trong khi số mẫu không đổi. Kết quả đó không loại trừ việc xoay nhỏ ở pha nén, vốn đã có trong `nen_xoay.cpp`.
- Nếu thử tiếp: chỉ xoay quanh góc hiện tại (bước 0,5°→0,05°, trong ±8°), chỉ khi đã gần khả thi, để không tốn mẫu ở pha đầu. Kỳ vọng thấp.

### Gaps
- Không có so sánh "0/180", "4 góc" và "liên tục" trên cùng thuật toán, cùng thời gian, cho swim/shirts/trousers.
- Repo sparrow có biến thể `_c` (liên tục) nhưng log công bố chỉ nêu tên các bộ rời rạc.

## 3. Tăng tốc tính va chạm và chồng lấn

### Takeaway
Hướng đáng chú ý là bỏ quadtree để dùng hộp bao sắp theo x, và lưu NFP theo cặp loại mảnh × góc. Có số tăng tốc cho cách đầu; cách sau chưa có số tách riêng.

### Cited Findings
- jagua-rs 2.0.0 (11/2026) thay quadtree bằng hộp bao sắp theo trục x; bước thu thập va chạm nhanh khoảng 2,4 lần trên microbenchmark `cde_collect_1k` ([release](https://github.com/JeroenGar/jagua-rs/releases/tag/v2.0.0)).
- Sparrow ước lượng chồng lấn bằng tổng penetration depth giữa các "pole" (đường tròn nội tiếp), mã SIMD dạng SoA ([overlap_proxy.rs](https://github.com/JeroenGar/sparrow/blob/main/src/quantify/overlap_proxy.rs)).
- PackingSolver không dùng chỉ mục không gian, chỉ lọc hộp bao và dừng sớm khi loss vượt ứng viên tệ nhất đang giữ ([tài liệu](https://github.com/fontanf/packingsolver/blob/master/doc/internals/irregular/local_search.rst)).
- Dunnock lưu NFP cho mỗi cặp loại × góc, kẹp giữa đa giác lõi và đa giác ngoài, nên chỉ kiểm tra chính xác khi điểm nằm giữa hai lớp ([engine.md](https://github.com/Polhem-AB/dunnock/blob/main/docs/engine.md)).
- Giải nhất Santa 2025 dùng bảng tra 3 chiều (dx, dy, θ) của khoảng tách ([repo](https://github.com/jcottaar/packing)); giải nhì lọc AABB 3 tầng + AVX2 theo lô 4 ([repo](https://github.com/terry-u16/santa2025)).
- ROMA chuyển phần tính chồng lấn sang tiền xử lý bằng bản đồ penetration raster ([EJOR 279, 2019](https://www.sciencedirect.com/science/article/abs/pii/S0377221719304837)) **[snippet]**.

### Inferences
- Solver có ít loại mảnh và chủ yếu 4 góc, nên bảng NFP nhỏ (loại² × số góc tương đối). Truy vấn "điểm trong NFP + khoảng cách tới biên" có thể thay cả `overlap_proxy` (44%) và `poly_poly` (24%). Góc nghiêng lẻ (cặp keyhole, nén xoay) phải quay về cách cũ.
- Trần lợi ích thấp: máy nhanh gấp 2,1 lần chỉ cho +0,165 bộ/đề. Giá trị chính của NFP là mở ra mẫu "chạm" ở mục 4, không phải tốc độ.
- Raster chỉ hợp để lọc; quy tắc repo không cho dùng ảnh để quyết định va chạm.

### Gaps
- Không có số tăng tốc toàn chương trình cho NFP cache, raster hay GPU trên bài may mặc.

## 4. Chiến lược khám phá ngoài "co dải + chạy lại"

### Takeaway
Sparrow có một chi tiết mà solver hiện chưa có: sau khi hoán đổi hai mảnh lớn, dời luôn các mảnh nhỏ nằm trong vùng bị đè sang chỗ vừa trống. Rẻ, nên thử trước. Beam search và quần thể chưa có bằng chứng lợi riêng.

### Cited Findings
- Sparrow: co 0,1%; lưu các sơ đồ gần khả thi theo mức chồng lấn, chọn theo |N(0; 0,25)|; hoán đổi hai mảnh lớn khác loại, đổi góc sang góc hợp lệ gần nhất của mảnh kia, dời mảnh bị bao vào chỗ trống; 80% khám phá / 20% nén ([explore.rs](https://github.com/JeroenGar/sparrow/blob/main/src/optimizer/explore.rs)).
- PackingSolver sửa bước hoán đổi (khớp góc, 3 lượt thử tách): chiều rộng 483,0 → 475,4 trên một đề thật; trên bộ chuẩn gần như trung tính (−0,48% đến +0,94%) ([PR #878](https://github.com/fontanf/packingsolver/pull/878)).
- Trọng số GLS kiểu nhân (sparrow) hơn kiểu cộng (Umetani): mật độ 0,8368 so với 0,8293, tốt hơn ở 12/13 bộ ([PR #746](https://github.com/fontanf/packingsolver/pull/746)).
- Dunnock thêm 16 mẫu "chạm" tại đỉnh NFP của mảnh khác, bên cạnh 50 mẫu toàn cục và 25 mẫu gần ([engine.md](https://github.com/Polhem-AB/dunnock/blob/main/docs/engine.md)); pool sơ đồ gần khả thi có trong mã nhưng mặc định tắt ([experiments.md](https://github.com/Polhem-AB/dunnock/blob/main/docs/experiments.md)).
- PackingSolver giữ quần thể 4–8 sơ đồ, xếp hạng theo loss + độ đa dạng ([tài liệu](https://github.com/fontanf/packingsolver/blob/master/doc/internals/irregular/local_search.rst)).
- PackingSolver sinh khối tuần hoàn từ NFP: ô cơ sở 1 hoặc 2 mảnh (r và r + 180°), vector lưới lấy từ NFP, cắt lưới theo khổ và giữ cả ô lẻ; tự chạy khi loại có trên 16 bản chiếm trên 80% diện tích ([tài liệu](https://github.com/fontanf/packingsolver/blob/master/doc/internals/irregular/tree_search_periodic_packing.rst)).
- Sparrow 1 luồng: chạy một lần 600 s tốt hơn lấy tốt nhất của 5 lần × 60 s ở 21/23 bộ; trousers hơn 0,71% **[tự tính]** từ [dữ liệu Dunnock](https://github.com/Polhem-AB/dunnock/tree/main/benchmarks/results/2.0.0/rivals). Lưu ý tổng CPU là 600 so với 300 s.

### Inferences
- Đối chiếu mã (chỉ đọc): `swap_large` trong `solver_cpp/src/search.cpp` đã đổi vị trí và góc bội 90°, nhưng **không dời mảnh bị bao**; nó tráo tọa độ gốc `(x, y)` chứ không căn theo tâm hộp bao. `ruin_band` (LNS theo dải) và pool đã có.
- Thứ tự nên thử, theo suy luận của tôi:
  1. Hoán đổi kèm dời mảnh bị bao và căn tâm. Công sức thấp, rủi ro thấp; lợi có thể gần 0 như PR #878 trên bộ chuẩn.
  2. Mẫu "chạm" tại đỉnh NFP, *thay* một phần mẫu ngẫu nhiên để giữ nguyên chi phí mỗi bước (thử nghiệm tinh chỉnh top 2–3 mẫu trước đây đã âm vì tốn hơn). Công sức trung bình.
  3. Mồi lưới 1–2 mảnh/ô từ NFP cho từng loại rồi để GLS trộn các loại. Công sức trung bình đến cao; khác khối tuần hoàn hiện có ở chỗ vector lưới được tính, không phải tìm ngẫu nhiên. Rủi ro: rập có tỷ lệ diện tích/bao lồi quyết định mật độ, ít cài nhau.
- Kỳ vọng thấp với chạy lại, thêm quần thể, trọng số GLS mạnh hơn: nội bộ đo trung tính hoặc âm.

### Gaps
- Không có ablation công khai nào tách riêng lợi ích của: dời mảnh bị bao, mẫu chạm, quần thể, khối tuần hoàn.
- Chưa đo gì trên solver của đội; mọi mức lợi ở trên là phỏng đoán.

## 5. Bài học từ các cuộc thi

### Takeaway
Với hình lặp lại nhiều, nghiệm tốt đến từ mồi lưới/đối xứng cộng tinh chỉnh vật lý và "thừa kế" nghiệm của n lân cận. Các giải đầu dùng nhiều giờ GPU/CPU nên chỉ chuyển được ý tưởng, không chuyển được mức lợi.

### Cited Findings
- Santa 2025, giải nhất: thuật toán di truyền nhiều đảo, lai ghép bằng cách thay một vùng, đối xứng 180° (chỉ tối ưu nửa số mảnh), mồi tinh thể cho N lớn vì GA khó tự tìm ra, dựng N lẻ từ N ± 1 ([repo](https://github.com/jcottaar/packing)).
- Giải nhì: mồi tuần hoàn dày; LNS bỏ 1–4 mảnh ở vùng lộn xộn → nới → đặt lại (MCMC + clique) → siết bằng SA ([repo](https://github.com/terry-u16/santa2025)).
- Giải ba: sparrow sửa nhiều, nhận nghiệm mồi, ghép các hình chữ nhật con, siết bằng SA C++ ([bài viết](https://www.kaggle.com/competitions/santa-2025/writeups/third-place-solution-a-customized-sparrow-algorit)) **[snippet]**.
- Giải năm: thêm/bớt một mảnh từ nghiệm N ± 1 rồi nén ([repo](https://github.com/saharan/santa-2025)).
- Hạng 108 dùng sparrow cho bài hình vuông ([bài viết](https://www.kaggle.com/competitions/santa-2025/writeups/sparrow-for-square-packing-108th-place-solution)) **[snippet]**.
- CG:SHOP 2024 (chỉ dời, dạng knapsack): Shadoks 173,91; SmartPlacer 167,67; CGA Lab Salzburg 156,62 ([tổng kết](https://arxiv.org/abs/2403.16203)) **[snippet]**. Shadoks = khởi tạo bằng ILP/tham lam + local search ([arXiv 2403.20123](https://arxiv.org/abs/2403.20123)) **[snippet]**.

### Inferences
- "Thừa kế N ± 1" ứng với việc thử n + 1 bộ từ nghiệm n bộ. Pha toàn cục n + 1 nội bộ đạt 0/48, nên không ưu tiên lại y nguyên. Biến thể còn lại là LNS "nới → đặt lại → siết" trên một vùng.
- Khối đối xứng 180° giảm một nửa số biến nên GLS hội tụ nhanh hơn trong cùng thời gian; chỉ hợp khi khối chứa số bộ chẵn. Đây là ý tưởng rẻ để thử ở giai đoạn A, nhưng có thể trùng một phần với ghép đôi đã có.

### Gaps
- Không mở được bài viết Kaggle gốc; không có số lợi tách riêng cho đối xứng hay mồi lưới.

## 6. Giấy phép mã nguồn

### Takeaway
Dùng hoặc tham khảo mã an toàn: sparrow, PackingSolver (MIT), Dunnock (Apache-2.0). Tránh chép từ jagua-rs (MPL), libnest2d (LGPL) và hai repo đứng đầu Santa.

### Cited Findings
- MIT: [sparrow](https://github.com/JeroenGar/sparrow), [PackingSolver](https://github.com/fontanf/packingsolver), [Shadoks CG:SHOP 2024](https://github.com/gfonsecabr/shadoks-CGSHOP2024), [Santa hạng 5](https://github.com/saharan/santa-2025).
- Apache-2.0: [Dunnock](https://github.com/Polhem-AB/dunnock) (kèm Clipper2, giấy phép BSL-1.0).
- MPL-2.0 (copyleft theo từng file): [jagua-rs](https://github.com/JeroenGar/jagua-rs), là thư viện mà sparrow phụ thuộc.
- CC BY-SA 4.0 (chia sẻ tương tự): [Santa hạng nhất](https://github.com/jcottaar/packing).
- Không có file giấy phép: [Santa hạng nhì](https://github.com/terry-u16/santa2025).

### Inferences
- Không có giấy phép nghĩa là mặc định giữ mọi quyền: chỉ học ý tưởng, không chép mã. MPL không phải GPL nhưng phải công khai các file đã sửa; nên tự viết lại.
- Nếu port mã MIT/Apache, giữ thông báo bản quyền và khai trong tài liệu dự thi.

### Gaps
- Đây không phải tư vấn pháp lý. Giấy phép của wrapper spyrrow chưa kiểm tra; LGPL của libnest2d cũng chưa có nguồn trích ở đây, nên xác nhận lại trước khi dùng.
