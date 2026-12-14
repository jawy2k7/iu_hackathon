# Báo cáo kỹ thuật — Fabric Nesting (IT Hackathon 2026)

Nguyên liệu cho mục B3 của Proposal. Mọi con số bên dưới đều tái tạo được bằng lệnh ghi kèm; file CSV gốc nằm
trong `bench/results/`. Ngày đo: 09/12/2026, máy cloud 4 lõi.

## 1. Kết quả

**100% nghiệm hợp lệ trên mọi lần chạy** (mỗi nghiệm đã qua checker Node trước khi ghi).

| Lần đo | Tập | File | Valid | Σn | Σn_UB | Σn / Σn_UB | n = n_UB | Thời gian P50 / P90 / max |
|---|---|---|---|---|---|---|---|---|
| v5, 100 s, 1 luồng | smoke (30 file train đại diện) | 30 | 30 | 521 | 631 | **82.6%** | 0 | 100.25 / 100.37 / 100.44 s |
| v6, 10 s, 1 luồng | train | 1.000 | 1.000 | 17.808 | 22.147 | **80.4%** | 0 | 10.16 / 10.21 / 10.41 s |
| v6, 10 s, 1 luồng | synth (OOD) | 500 | 500 | 11.407 | 16.956 | 67.3% | 45 | 10.08 / 10.54 / 18.32 s |
| v8, 10 s, 1 luồng | val (set_000800–999) | 200 | 200 | 3.547 | 4.406 | 80.5% | 0 | |
| stress (`tools/stress.sh`) | 14 file biên | 14 | 14 | | | | | không crash |

Lệnh: `python3 bench/run.py --set train|synth|smoke --jobs 4 --time T --extra "--threads 1" --tag vNN`;
CSV gốc trong `bench/results/`. Bench đầy đủ 100 s chạy trên GitHub Actions (`bench.yml`, workflow_dispatch).

- Trung vị n / n_UB trên train là 0.80; không file train nào chứng minh được tối ưu vì n_UB (diện tích phình) là cận lỏng
  với rập may lõm: 7 file chỉ cách n_UB 1 bộ.
- Synth theo nhóm (v6, n / n_UB): rect 96.4%, circle 81.6%, trapezoid 80.6%, poly256 79.5%, train_mix 76.9%, huge 76.3%,
  circle_mix 66.5%, many_types 47.6%, ltu 33.6%, star 32.3%. So với số bộ mà bộ sinh dữ liệu xây được (`design_n`),
  solver đạt ≥ design_n ở 423/500 file; thua ở ltu (28/50) và star (17/50).
- Lattice thắng portfolio ở 208/1.000 file train (job thứ hai, sau BLF).
- Sau Phase 4 thêm hai sửa đổi (v8): (1) hạ nhanh khi điểm bắt đầu quá cao: synth +136 bộ trên 429 file không bị ảnh
  hưởng bởi (2), riêng nhóm L/T/U 478 → 605; val 3.546 → 3.547; (2) chừa thời gian cho checker Node với nghiệm cực lớn
  (2.600 mảnh × 256 đỉnh cần ~7 s để kiểm): ở 100 s file xấu nhất tổng 99.0 s. Ở ngân sách 10 s, bước (2) làm 71 file
  synth lớn dừng sớm (chốt cứng 10.8 s không đủ cho tìm kiếm + kiểm) nên Σn synth v8 ở 10 s (10.962) thấp hơn v6;
  đây là hiện tượng của ngân sách ngắn, không xảy ra ở 100 s.

## 2. Kiến trúc

```
input.json ──► parse (core/src/io.rs) ──► bound n_UB (bounds.rs) ──► portfolio đa luồng (solver.rs)
                                                                        │  grid an toàn (luôn valid)
                                                                        │  BLF raster nhiều cấu hình (blf.rs, raster.rs)
                                                                        │  lattice p1/p2 cho loại mảnh lặp nhiều (lattice.rs)
                                                                        │  khởi động ngẫu nhiên khi hết job
                                                                        ▼
                         validator Rust (verify.rs, port đúng số học web) + sửa lỗi "cạnh song song"
                                                                        ▼
                         checker Node (checker/check.mjs = bundle web nguyên văn) ──► lỗi ⇒ bỏ 1 bộ, kiểm lại
                                                                        ▼
                                                                   output.json
```

**Checker là nguồn sự thật.** `checker/web_checker.mjs` chép nguyên văn các hàm của bundle web (`Yn`, `re`, `rs`,
`is`, `Yt`/`ln`, `kt`…); chỉ phần đọc file viết lại. Kiểm chứng chéo với một bộ kiểm độc lập viết bằng shapely
trên 5.000 ca ngẫu nhiên: 0 bất đồng. Hai "đặc tính" của web được phát hiện khi port và được solver xử lý chủ động:
(1) hai cạnh song song tuyệt đối (|tích chéo| ≤ 1e-12) chỉ được kiểm bằng hộp bao ⇒ mảnh và bản xoay 180° của nó
có thể bị báo vi phạm khe dù cách xa; (2) khi nạp `vertices`, góc lệch 0/90/180/270° dưới 1e-5 bị "bắt" về góc
vuông và x, y làm tròn 6 chữ số. Validator Rust mô phỏng cả hai, và bước sửa xoay mỗi bộ bị dính một góc rất nhỏ
(đỉnh xa nhất dịch > 1e-5 mm) để thoát vùng song song.

**Cận trên n_UB.** n_UB = ⌊(L+g)(W+g) / Σ q·A_phình⌋ với A_phình là diện tích đa giác phình r = g/2
(A + rP + r²(π + Σ_lõm(|φ|/2 − tan(|φ|/2)))); mảnh có bề rộng nhỏ nhất lớn hơn min(L, W) ⇒ n_UB = 0.
Dừng ngay khi n = n_UB.

**Raster an toàn.** Vải được chia ô h = 1 mm (2 mm khi nghiệm > 2.500 mảnh). Mỗi mảnh ở mỗi góc xoay đánh dấu
mọi ô giao với đa giác phình (g + 1e-4)/2; hai mảnh không chung ô thì chắc chắn cách nhau ≥ g + 1e-4 (có test).
Mỗi hàng là bitset; tìm x hợp lệ đầu tiên bằng bước nhảy an toàn, nên BLF đặt ~1.000 mảnh trong vài trăm ms.

**BLF đa bộ ("đá tảng/cát").** Xếp các mảnh lớn của mọi bộ trước, mảnh nhỏ lấp sau; điểm chọn vị trí là mép phải
nhỏ nhất (hoặc mép trái), có nén (compaction) về trái/dưới, sau đó `augment` nhét thêm bộ vào chỗ trống. Hai tập
góc: chỉ 0/90/180/270 (thắng trên rập quần) và thêm góc theo bề rộng nhỏ nhất/cạnh dài nhất của bao lồi.

**Lattice.** Với các loại mảnh chiếm nhiều diện tích, tìm cụm p1 (một mảnh) hoặc p2 (mảnh + bản xoay 180°) và
hai véc-tơ tịnh tiến (t₁ ngang nhỏ nhất, t₂ có dy nhỏ nhất khả thi), lát kín một phần vải, phần còn lại BLF.

**Portfolio đa luồng.** Job "leo" chính bắt đầu ở 0.75·n_UB (hoặc theo AI), thành công thì +1, thất bại thì −1;
các job lattice và BLF cấu hình khác chạy song song (tối đa 8 luồng; chạy đúng khi 1 lõi), chia sẻ n tốt nhất.
Chốt mềm 100 s, cứng 108 s.

**An toàn đầu ra.** Không ghi nghiệm chưa qua checker Node; checker báo lỗi thì bỏ bộ có số lớn nhất trong các
mảnh bị báo, kiểm lại. Tổng số mảnh xuất giới hạn 5.000 (đầu vào suy biến). Đầu vào lỗi hoặc n = 0 ⇒
`{"placements":[]}`.

## 3. AI

Chi tiết: `docs/AI_REPORT.md`. Hai mô hình LightGBM nhỏ (M1 dự báo điểm bắt đầu, M2 chọn thứ tự job) xuất sang JSON
và đánh giá bằng Rust, không cần Python lúc chạy. Trên val: Σn −0.03%, thời gian đạt n tốt nhất −4%; trên OOD: −7.9%
do M1 đoán quá cao khi dữ liệu khác train. Kết luận trung thực: AI **tắt mặc định** (`--ai on` để bật); giá trị chính
hiện tại là hạ tầng (đặc trưng, nhãn, workflow teacher, kiểm tra Rust = LightGBM) để huấn luyện lại với nhãn dài hơn.

## 4. Hình minh hoạ

Vẽ bằng `python3 viewer/gallery.py --solve --time 30 <files>` (30 s, mọi lõi); mở `viewer/index.html` qua
`python3 -m http.server` để xem. Mỗi bộ một màu; viền mờ là khe 1 mm.

| Ca | Vì sao khó | n / n_UB | Hình |
|---|---|---|---|
| set_000902 | rập lõm sâu nhất train | 14 / 18 | ![](../viewer/gallery/set_000902.svg) |
| set_000749 | nhiều mảnh nhất train (~1.400 mảnh ở n_UB) | 36 / 41 | ![](../viewer/gallery/set_000749.svg) |
| synth_000002 | toàn hình tròn | 2 / 3 | ![](../viewer/gallery/synth_000002.svg) |
| synth_000004 | mảnh L/T/U lồng nhau | 9 / 14 | ![](../viewer/gallery/synth_000004.svg) |

## 5. Hạn chế đã biết

- Mảnh lõm tổng hợp (sao, L/T/U) và đề 30 loại mảnh: 32–48% n_UB; BLF raster không chủ động lồng mảnh vào chỗ lõm.
- GLS n → n+1 (Phase 4.1) chưa bao giờ thành công; tắt mặc định.
- Bench đầy đủ ở 100 s mới chạy trên smoke 30 file; cần chạy `bench.yml` trên Actions để có số 1.000 file ở 100 s.
- Checker Node là cổng cuối: máy chấm cần Node ≥ 18; không có Node thì chỉ còn bộ kiểm Rust (port cùng số học).
