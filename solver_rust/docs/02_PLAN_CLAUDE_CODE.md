# 02 — Plan triển khai với Claude Code + hướng đi khác biệt

> Đọc sau file 01. Mục tiêu: (a) phản biện các hướng đã có trong HANDOFF/EDA, (b) đề xuất hướng **khác biệt mà vẫn hiệu quả**, (c) chia việc thành các phase có tiêu chí "xong" rõ ràng để giao cho Claude Code.

---

## PHẦN A — Phản biện các hướng hiện có

Các hướng A–G trong EDA (BLF, NFP, GA, GLS kiểu sparrow, strip tiling, LightGBM chọn thứ tự) là **những gì bất kỳ đội nào hỏi AI cũng sẽ nhận được**. Chúng không sai, nhưng có 6 điểm yếu hoặc giả định chưa được kiểm:

1. **Baseline xếp theo từng bộ liền khối là sai về cấu trúc.** `set_id` chỉ là *nhãn gán sau cùng*, checker không yêu cầu các mảnh của một bộ nằm gần nhau. Bài toán thật là: *xếp n·qᵢ bản của mỗi loại i, rồi chia nhãn*. Xếp kit-by-kit tự trói tay, đó là lý do baseline dừng ở ~68% cận trên.
2. **Tie-break theo thời gian bị đánh giá thấp.** Khi hai đội cùng n thì WA bằng nhau tuyệt đối, đội **nhanh hơn thắng**. Nhiều file sẽ có nhiều đội cùng đạt một n, nên khả năng **chứng minh đã tối ưu rồi dừng ngay** (cận trên chặt) quan trọng ngang với việc tăng n.
3. **Không thể dùng web để xác minh nghiệm thật**, vì giới hạn 400 mảnh. Mọi quyết định "an toàn" phải dựa trên checker cục bộ được port nguyên văn.
4. **Phân phối test ẩn ≠ train** (web có mẫu 20 loại, mẫu toàn hình chữ nhật; đề nói có hình tròn, 256 đỉnh, 30 loại). Một mô hình ML học trên 1.000 file rập quần sẽ học sai phân phối. AI phải được huấn luyện và đánh giá trên cả **dữ liệu giả lập ngoài phân phối**.
5. **"Hình tròn = đa giác 128 cạnh"** trong HANDOFF chỉ đúng cho phần vẽ. Checker kiểm hình tròn bằng giải tích, nên solver phải xử lý hình tròn thật (hoặc đa giác ngoại tiếp khi tìm kiếm, kiểm chính xác lúc cuối).
6. **`piece_id` chưa chắc chắn** ("A" hay "A1"). Nếu sai định dạng thì toàn bộ điểm bằng 0. Đây là rủi ro số 1, phải khoá trong ngày đầu.

---

## PHẦN B — 5 ý tưởng khác biệt (lõi của chiến lược)

### B1. Định khung lại: "Multiset packing + gán nhãn sau" thay vì "xếp bộ"
- Bài toán quyết định: *với n cho trước, xếp được N_i = n·q_i bản mỗi loại không?* Gán `set_id` là bước cuối, tầm thường (bản thứ k của loại i thuộc bộ ⌊k/q_i⌋).
- Mở ra hai chiến lược mà kit-by-kit không có: **xếp đồng loại** (các mảnh giống nhau lồng vào nhau rất khít khi xoay 180°) và **tách đá tảng/cát triệt để** (xếp toàn bộ mảnh lớn của cả n bộ trước, rồi rải mảnh nhỏ vào mọi khe hở trên toàn tấm).

### B2. Đóng gói theo mạng tinh thể (lattice / wallpaper group p1 & p2), không chỉ "strip tiling"
- Các đội khác làm "ghép 2 mảnh đầu–đuôi rồi nhân bản theo dải chữ nhật". Cách khác biệt hơn là xem bài toán như **xếp tuần hoàn 2D tối ưu**: tìm cụm C (1 bộ, 1 cặp đồng loại, hoặc k bộ) và hai vectơ tịnh tiến t₁, t₂ (**được phép xiên**) sao cho C + i·t₁ + j·t₂ không chạm nhau (khe ≥ 1 mm). Mật độ = diện tích(C)/|det(t₁,t₂)|.
- Vì **không được lật gương**, chỉ các nhóm đối xứng **p1** (chỉ tịnh tiến) và **p2** (thêm xoay 180°) là hợp lệ. Nghiên cứu về xếp chặt đa giác cho thấy với các mảnh giống nhau, xếp dạng p2 thường đặc nhất. Đây là chỗ đội có thể dùng ngôn ngữ toán học/tinh thể học để thuyết trình, ăn điểm Sáng tạo.
- Bài toán tìm (C, t₁, t₂) **nhỏ** (vài chục mảnh, không phải 1.400) nên có thể tối ưu kỹ trong vài giây. Sau đó "cắt" mạng bằng hình chữ nhật 6000×1500: chọn hướng và độ lệch mạng để **đếm được nhiều bản sao trọn vẹn nhất**, rồi lấp viền bằng BLF/GLS.
- Với hình chữ nhật thì dùng giải thuật guillotine/MaxRects chính xác. Với hình tròn thì dùng lưới lục giác. Đây là các bộ giải chuyên biệt mà **bộ chọn chiến lược (B4)** sẽ kích hoạt.

### B3. Cận trên chặt + "chứng nhận tối ưu" để dừng sớm (khai thác tie-break thời gian)
- Cận diện tích có khe: A_bộ_kerf = Σ (A + 0,5·P + π·0,25) (EDA đã làm).
- Cận hình học bổ sung: mảnh có chiều rộng tối thiểu (min-width qua mọi góc) > W/2 thì không thể xếp 2 mảnh chồng theo chiều rộng. Từ đó tính số mảnh tối đa theo chiều dài bằng 1D knapsack, cho cận chặt hơn với mảnh to (các ca n = 0/1/2).
- Khi n_found = n_UB thì **dừng ngay**, in kết quả trong < 1 giây. Có thể ghi vào Proposal: "X% file chứng minh được tối ưu".

### B4. AI = "chưng cất tính toán" (offline nặng → online nhanh) + bộ chọn chiến lược, huấn luyện trên dữ liệu ngoài phân phối
Đây là phần "train mô hình". Thay vì LightGBM chọn thứ tự mảnh (ai cũng làm), đề xuất 3 mô hình **có số đo trước/sau**:

| Mô hình | Đầu vào | Đầu ra | Dùng để |
|---|---|---|---|
| **M1 – Dự báo n** (gradient boosting + hồi quy phân vị) | ~40 đặc trưng hình học của file (diện tích, độ lồi, tỉ lệ đá tảng/cát, min-width, số đỉnh, có tròn/chữ nhật…) | phân phối n đạt được | Đặt mục tiêu, chia ngân sách thời gian, quyết định có nên thử n+1 không |
| **M2 – Chọn chiến lược** (bandit/classifier) | cùng đặc trưng | xếp hạng {lattice-p1, lattice-p2, đồng loại, BLF+GLS, guillotine, hex} | Chạy chiến lược hợp nhất trước, chiến lược khác dùng thời gian còn lại |
| **M3 – Gợi ý tư thế ghép cặp** (stretch goal) | cặp loại mảnh (mô tả hình dạng bằng đặc trưng Fourier/turning function) | góc tương đối tốt nhất để 2 mảnh lồng khít | Gieo khởi tạo cho lattice/GLS |

- **Dữ liệu huấn luyện ("teacher")**: chạy solver với ngân sách **10–20 phút/file** offline trên 1.000 file train + ~2.000 file giả lập để lấy nghiệm tốt nhất và chiến lược thắng. Mô hình học để **trong 2 phút tái tạo được kết quả của 20 phút**. Đây là câu chuyện AI rõ ràng, trung thực, đo được.
- **Đánh giá**: train 800 / val 200 / **OOD 500 file giả lập** (tròn, chữ nhật, 30 loại, 256 đỉnh). Báo cáo Δn và Δ thời gian-đạt-kết-quả-tốt-nhất, có và không có AI.
- Không làm RL/GNN đầu-cuối (đồng ý với EDA: rủi ro cao, không kịp).

### B5. Mở rộng công nghiệp cho chung kết (chuẩn bị sẵn giao diện)
Web có sẵn hoạt ảnh "cắt laser", vùng đã cắt và lỗi `INSUFFICIENT_FABRIC`, nên BTC đang nghĩ đến **quá trình cắt**. Đề phần mở rộng có thể xoay quanh:
- **Thứ tự và đường dao cắt**: tối ưu tổng quãng chạy không tải (bài toán kiểu TSP), và **cắt chung đường**: khi hai cạnh thẳng song song cách đúng 1 mm thì một nhát dao (bề rộng = khe) cắt được cả hai. Đây là mục tiêu phụ có giá trị thực cho PPJ.
- **Canh sợi** (chỉ cho phép xoay 0/180° hoặc ±α), **lỗi vải** (vùng cấm), **nhiều size** (S/M/L với tỉ lệ cho trước), **cuộn vải dài vô hạn** (giảm thiểu chiều dài).
- ⇒ Lõi solver phải nhận `allowed_rotations`, `obstacles`, `demands` (số lượng mỗi loại), `objective` qua cấu hình ngay từ vòng loại, để 24h chỉ cần cắm thêm.

---

## PHẦN C — Kiến trúc đề xuất

```
nesting/
├── CLAUDE.md                 # bộ nhớ dự án cho Claude Code (quy ước, lệnh, luật)
├── AI_USAGE.md               # nhật ký khai báo AI (cập nhật mỗi phiên)
├── LICENSE                   # MIT
├── data/train/               # 1.000 file
├── data/synth/               # bộ sinh giả lập (seed cố định)
├── checker/
│   ├── web_checker.mjs       # port nguyên văn từ bundle web (Node)
│   └── check.py              # gọi Node, trả JSON {valid,n,WA,errors}
├── core/  (Rust crate)       # lõi solver
│   ├── geom/                 # đa giác, làm đơn giản phình ra ngoài, tách lồi, khoảng cách, hình tròn
│   ├── collide/              # BVH/lưới không gian, phạt chồng lấn
│   ├── bounds/               # n_UB kerf + cận min-width
│   ├── strategies/           # lattice_p1, lattice_p2, homogeneous, blf, gls, guillotine, hex
│   ├── portfolio/            # chia ngân sách thời gian, anytime, chốt thời gian
│   └── io/                   # parse input, xuất vertices + rotation/x/y, tự kiểm tra
├── ai/                       # Python: đặc trưng, M1/M2/M3, huấn luyện, ONNX/JSON export
├── bench/                    # chạy song song, bảng kết quả, so sánh phiên bản
└── viewer/                   # SVG viewer (tái dùng quy ước toạ độ của web)
```

**Ngôn ngữ lõi:** khuyến nghị **Rust** (một binary duy nhất, nhanh, đa luồng an toàn; Claude Code viết Rust tốt). Python chỉ dùng cho AI, benchmark và tooling. Nếu Spike S2 cho thấy đội không theo kịp Rust thì quay về Python + Numba, chỉ viết riêng phần va chạm bằng Rust/PyO3.
**Tham khảo mã nguồn mở:** `jagua-rs`, `sparrow` (GLS cho nesting). **Kiểm tra license trước khi dùng**: nếu không phải MIT/Apache/BSD thì chỉ học ý tưởng và viết lại, ghi rõ nguồn trong README.

---

## PHẦN D — Lộ trình theo phase (9/12 → 20/12, rồi đến chung kết)

Mỗi phase có: mục tiêu, tiêu chí "xong", gợi ý prompt cho Claude Code.

### Phase 0 — Nền móng & khoá rủi ro định dạng (09–10/12)
- Tạo repo, CLAUDE.md, AI_USAGE.md, LICENSE MIT.
- Port checker: trích `Yn` cùng mọi hàm phụ thuộc từ `site/assets/index-DDIBCydP.js` sang `checker/web_checker.mjs`, giữ nguyên logic số học.
- Thử định dạng trên web (≤ 400 mảnh): `piece_id` "A" và "A1"; có và không `vertices`; `set_id` bắt đầu 0; góc lẻ (37,3°).
- **Xong khi:** checker cục bộ cho kết quả trùng với web trên ≥ 20 bố trí (cả hợp lệ lẫn cố tình lỗi); định dạng output đã khoá; câu hỏi đã gửi BTC.
- *Prompt gợi ý:* "Đọc site/assets/index-DDIBCydP.js, trích hàm Yn và toàn bộ phụ thuộc thành module ESM checker/web_checker.mjs, không đổi logic số học. Viết CLI `node check.mjs input.json output.json` in JSON {valid,n,WA,errors}. Viết test so khớp với 5 mẫu có sẵn."

### Phase 1 — Hình học lõi + cận trên + spike ngôn ngữ (10–12/12)
- Rust: đa giác, trọng tâm diện tích (đúng quy ước web), biến đổi, làm đơn giản phình ra ngoài 0,2 mm, tách lồi, khoảng cách chính xác, hình tròn.
- Cận trên: kerf-area + min-width/knapsack.
- Spike S2: 500 đa giác × 10.000 bước va chạm, so Rust và Numba.
- Bộ sinh dữ liệu giả lập `data/synth` (tròn, chữ nhật, L/T/sao, 256 đỉnh, 30 loại, mảnh rất to).
- **Xong khi:** bộ kiểm hình học tự viết khớp 100% với checker Node trên 10.000 cặp ngẫu nhiên; có bảng n_UB cho 1.000 file.

### Phase 2 — Baseline mạnh: đồng loại + đá tảng/cát (12–14/12)
- Định khung multiset (B1). BLF trên toàn tấm cho mảnh lớn (đồng loại ghép cặp 180°), rồi rải mảnh nhỏ vào khe.
- Vòng lặp n tăng dần với snapshot; checker cục bộ là cổng cuối cùng.
- **Xong khi:** chạy đủ 1.000 file, 100% hợp lệ theo checker Node, tổng n vượt baseline cũ (200/292 trên 12 file mẫu) ít nhất 10%.

### Phase 3 — Lattice p1/p2 (điểm khác biệt chính) (14–16/12)
- Tìm cụm C và (t₁,t₂) tối ưu mật độ; cắt mạng bằng hình chữ nhật, tối ưu hướng và độ lệch để đếm bản sao trọn vẹn; lấp viền.
- Thử 3 loại cụm: 1 bộ, cặp đồng loại, k bộ (k = 2..4).
- **Xong khi:** có bảng so sánh lattice với Phase 2 trên 1.000 file + bộ OOD; biết lattice thắng ở loại file nào.

### Phase 4 — GLS / cố gắng n+1 (15–17/12, song song)
- Từ nghiệm tốt nhất, thêm 1 bộ vào chỗ chồng lấn, giảm tổng xâm nhập bằng dịch + xoay liên tục (kiểu sparrow). Thành công thì chốt n+1, thử tiếp.
- Portfolio + chốt thời gian: mềm 100 s, cứng 108 s, luôn giữ nghiệm hợp lệ tốt nhất; dừng ngay khi n = n_UB.
- **Xong khi:** không file nào vượt 110 s trên máy yếu nhất của đội; có thống kê thời gian P50/P90/max.

### Phase 5 — AI (16–18/12)
- Chạy "teacher" offline (10–20 phút/file, chạy qua đêm), lưu nghiệm tốt nhất + chiến lược thắng.
- Huấn luyện M1, M2 (M3 nếu kịp). Xuất mô hình thành JSON/ONNX nhỏ để Rust đọc (không phụ thuộc Python lúc chạy).
- **Xong khi:** có bảng Δn và Δ thời gian có/không AI trên val + OOD. Nếu AI không cải thiện thì vẫn ghi trung thực vào Proposal.

### Phase 6 — Benchmark, viewer, Proposal (18–20/12)
- Benchmark đủ 1.000 + OOD: tổng n, % so với n_UB, % file chứng minh tối ưu, thời gian, 100% hợp lệ.
- Viewer SVG: hình đẹp các ca khó (lõm sâu set_000902, nhiều mảnh nhất, có tròn).
- Điền Proposal mục B3; public repo.
- **Xong khi:** nộp trước 20/12 23:59 (đặt mục tiêu nộp sớm 19/12).

### Phase 7 — Chuẩn bị chung kết (21–25/12)
- Giao diện cấu hình: `allowed_rotations`, `obstacles`, `demands`, `objective` (cut-path, chiều dài cuộn).
- Kịch bản 24h cho từng dạng đề mở rộng có thể gặp (canh sợi, lỗi vải, đa size, đường dao).
- Luyện pitch 5 phút + video 3 phút; phân vai.

---

## PHẦN E — Cách làm việc với Claude Code cho hiệu quả
- **CLAUDE.md** ghi: quy ước toạ độ của web, định dạng output đã khoá, lệnh build/test/bench, luật "không bao giờ xuất nghiệm chưa qua checker", luật license.
- **Mỗi phase = một nhánh + một PR**; yêu cầu Claude Code viết test trước khi viết thuật toán.
- **Hook sau mỗi lần chỉnh code**: chạy `cargo test` + kiểm nhanh 20 file đại diện bằng checker Node. Nếu có nghiệm không hợp lệ thì chặn commit.
- **Benchmark chạy nền** qua đêm; sáng hôm sau đọc bảng so sánh phiên bản (`bench/compare.py v12 v13`).
- **AI_USAGE.md**: cuối mỗi phiên ghi công cụ, phần việc AI hỗ trợ, phần đội tự viết. Thể lệ trừ tới 30 điểm nếu khai báo sai.
- Chung kết: commit ít nhất 2 giờ/lần (đặt nhắc lịch), repo mới, kế thừa repo vòng loại đã public.

## PHẦN F — Rủi ro chính & cách phòng
| Rủi ro | Mức | Phòng |
|---|---|---|
| Sai định dạng `piece_id`/output | Rất cao | Phase 0 thử trên web + hỏi BTC; xuất đủ trường |
| Nghiệm sai hình học ⇒ n = 0 | Rất cao | Checker port nguyên văn là cổng cuối; biên khe 1e-4 |
| Quá 2 phút trên máy chấm chậm | Cao | Chốt thời gian 100/108 s; đo trên máy yếu nhất |
| Quá khớp vào rập quần | Cao | Bộ OOD giả lập; AI đánh giá trên OOD |
| Lattice tốn công mà không thắng | Trung bình | Phase 2 + 4 đã cho nghiệm tốt độc lập; lattice chỉ là một chiến lược trong portfolio |
| Không kịp Rust | Trung bình | Quyết định ở Spike S2 ngày 11/12 |
