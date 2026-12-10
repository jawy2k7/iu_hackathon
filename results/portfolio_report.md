TRẠNG THÁI: ĐANG LÀM

# Báo cáo A2 (portfolio cấu hình BLF) + A1 (cận trên đã chứng minh, dừng sớm) — nhánh `cloud-portfolio`

Nhánh `cloud-portfolio` tạo từ `origin/cloud-lgbm`. Máy cloud 4 CPU, Python 3.13, mọi lần đo `--time 105 --jobs 3 --ml-oof`, cùng máy, chạy lần lượt.

## Tóm tắt

- **A2 portfolio: 40 file, n tb 22,48 → 22,73 (+10 bộ, hơn 10 / kém 1), 0 lỗi verifier, max 95,6 s.** Cao hơn cả mức 600 s của báo cáo đo trần
  (22,70) — tức là đa dạng hóa pha BLF đáng giá hơn gấp 6 lần thời gian GLS. Stress 14/14 hợp lệ (khe 1,0005), không bộ nào kém (s11 50 → 51).
  → **Mặc định `--portfolio on`** (danh mục 8 cấu hình, chừa 40 % giờ cho GLS).
- **A1 cận trên:** viết `src/bounds.py` với 3 cận có chứng minh (diện tích chặt chẽ có khe, bề rộng nhỏ nhất, đĩa nội tiếp). 0 vi phạm trên
  1000 file × 2 bản Kaggle + 40 file × 3 mức đo trần + 6 lần đo của bài này. **Không tìm được cận chặt hơn cận diện tích trên dữ liệu train**
  (0/1000 file), chưa file nào đạt cận → dừng sớm theo cận tiết kiệm 0 s trên train; chỉ có tác dụng ở đề mảnh rất lớn (s02, s03, s05).
  Dừng sớm theo cận bật mặc định (`--bound-stop on`, an toàn tuyệt đối).
- **Dừng sớm theo kinh nghiệm (chỉ phân tích):** dừng cứng ở 60 s mất 2–3 bộ/40 file, tiết kiệm ~35 s/file; 3 phương án ở mục A1.4 để team chốt.
- Đã sửa 1 lỗi nghiêm trọng của bản portfolio đầu (cấu hình phụ nhận bố cục BLF dở dang → verifier bỏ gần hết bộ); có test hồi quy.

## A2 — Nhiều cấu hình BLF trong cùng 105 s

### Cách làm (`src/placer.py`)

- `BlfConfig(name, step, pairs, order, interleave, seed, cost)`: một cấu hình của pha BLF. `pairs`: `auto` (thử có/không cặp ghép 180°,
  giữ cách tốt hơn — như cũ), `on`, `off`. `order`: `area` (diện tích giảm dần — như cũ), `length` (cạnh dài nhất của hình bao),
  `height` (bề cao nhỏ nhất qua các góc), `shuffle:<seed>` (diện tích × nhiễu ±35 %).
- `blf_phase(...)`: pha BLF cũ (xen kẽ + tìm nhị phân mục tiêu + 2 lần hỏng ở best+1) tách thành hàm theo cấu hình. Với cấu hình gốc,
  hành vi giống hệt `--portfolio off` (cùng hạn 60 %, cùng bộ sinh ngẫu nhiên, cùng dự đoán LightGBM).
- **Cấu hình phụ không chạy lại lượt xen kẽ** (mất ~8–14 s): chúng nhận *sàn* = số bộ tốt nhất đang có, nhắm thẳng mục tiêu
  `ml_target(n̂, sàn)` (≥ sàn + 1) và hội tụ sau 2 lần hỏng ở sàn + 1. Mỗi cấu hình phụ chỉ tốn ~4–8 s (bảng dưới). Bản đầu có chạy lại
  lượt xen kẽ thì chỉ đủ giờ cho 1 cấu hình.
- Dự đoán n̂ LightGBM tính **một lần** ở cấu hình gốc (từ `n_il` của nó, đúng như lúc huấn luyện) rồi dùng chung cho mọi cấu hình.
- Chọn bố cục: nhiều bộ hơn; bằng bộ thì **dải ngắn hơn** (mép phải xa nhất nhỏ hơn → GLS có nhiều chỗ hơn). GLS chạy trên bố cục thắng,
  với cặp ghép và thứ tự loại mảnh của cấu hình thắng.
- Cấu hình trùng (cùng bước, cặp ghép thực tế, thứ tự, seed) thì bỏ qua (BLF tất định → cùng kết quả).
- Danh sách: `CONFIGS` (11 cấu hình có tên) và `PORTFOLIO` (danh mục mặc định) trong `src/placer.py` — sửa trực tiếp, hoặc chọn từ dòng lệnh
  `--portfolio-set khongcap,dai,buoc6` (luôn có `goc` đứng đầu), `--portfolio-size k` (k cấu hình đầu của `PORTFOLIO`).

| Tên | Tham số | Ghi chú |
|---|---|---|
| `goc` | bước 8, cặp `auto`, thứ tự diện tích, xen kẽ | = `--portfolio off` |
| `khongcap` | không cặp ghép | |
| `dai` | thứ tự theo cạnh dài nhất | |
| `buoc6` | bước quét 6 mm | `cost` 1,4 |
| `cocap` | luôn có cặp ghép | |
| `xao1`, `xao2` | thứ tự diện tích × nhiễu (seed 1, 2) | |
| `cao` | thứ tự theo bề cao nhỏ nhất | |
| `buoc4` | bước 4 mm | `cost` 2,4; hiếm khi kịp chạy → bỏ khỏi mặc định |
| `xk_buoc4`, `xk_xao1` | có lượt xen kẽ riêng | chỉ để thử tay, không dùng |

**Mặc định `PORTFOLIO` = goc, khongcap, dai, buoc6, cocap, xao1, cao, xao2** (sắp theo số lần thắng ở lần đo `all8`).

### Chia giờ (thích ứng)

- `T0` = thời gian còn lại sau khi dựng hình. Luôn chừa `gls_share · T0` cho GLS (`--gls-share`, mặc định **0,4**).
- Cấu hình gốc: hạn như cũ (60 % thời gian còn lại). Đo `base` = thời gian trung bình một lượt BLF tìm mục tiêu của nó.
- Cấu hình phụ k chỉ chạy nếu thời gian còn cho BLF (= còn lại − phần chừa GLS) ≥ 1,2 × 2 lượt × `base` × `cost_k`
  (+ lượt xen kẽ nếu cấu hình có). Không đủ thì bỏ qua (log "bỏ qua: còn …s cho BLF, ước cần …s"), thử cấu hình rẻ hơn sau nó.
  Cấu hình đang chạy bị cắt ở hạn BLF chung nên không bao giờ lấn phần GLS.
- Đề lớn/nhiều đỉnh: cấu hình gốc chậm → `base` lớn → tự chạy ít cấu hình (thường 1–3). Đề không đặt nổi bộ nào ở cấu hình gốc: bỏ cấu hình phụ.
- Đạt cận trên (của solver hoặc cận đã chứng minh) thì dừng ngay.
- Log `--verbose`: mỗi cấu hình một dòng `[tên] xong: n bộ, dải … mm, …s`, cuối cùng `portfolio: thắng <tên> (…); goc=…, khongcap=…`.

### Kết quả 40 file (`results/eval40_pf_*.csv`, log ở `results/portfolio_logs/`)

| Biến thể | Cấu hình | GLS | Nhóm | n tb | Tỉ lệ vải | Max (s) | Lỗi |
|---|---|---|---|---|---|---|---|
| `off` (gốc) | goc | — | (a) | 18,35 | 0,7620 | 95,5 | 0 |
| | | | (b) | 26,60 | 0,7590 | 95,8 | 0 |
| | | | **tất cả** | **22,48** | 0,7605 | 95,8 | 0 |
| `3g55` | goc, khongcap, xao1 | 55 % | (a) | 18,40 | 0,7641 | 95,7 | 0 |
| | | | (b) | 26,75 | 0,7649 | 95,5 | 0 |
| | | | **tất cả** | **22,57** | 0,7645 | 95,7 | 0 |
| `5g40` | goc, khongcap, xao1, dai, buoc6 | 40 % | (a) | 18,50 | 0,7681 | 95,5 | 0 |
| | | | (b) | 26,85 | 0,7669 | 96,6 | 0 |
| | | | **tất cả** | **22,68** | 0,7675 | 96,6 | 0 |
| `all8` | goc + khongcap, xao1, dai, cao, buoc6, xao2, cocap, buoc4 | 40 % | (a) | 18,65 | 0,7720 | 95,5 | 0 |
| | | | (b) | 26,85 | 0,7669 | 95,6 | 0 |
| | | | **tất cả** | **22,75** | 0,7695 | 95,6 | 0 |
| **`ord8` (mặc định)** | goc, khongcap, dai, buoc6, cocap, xao1, cao, xao2 | 40 % | (a) | 18,65 | 0,7720 | 95,5 | 0 |
| | | | (b) | 26,80 | 0,7658 | 95,6 | 0 |
| | | | **tất cả** | **22,73** | 0,7689 | 95,6 | 0 |
| `ord8g25` | như `ord8` | 25 % | (a) | 18,65 | 0,7721 | 95,9 | 0 |
| | | | (b) | 26,80 | 0,7655 | 95,6 | 0 |
| | | | **tất cả** | **22,73** | 0,7688 | 95,9 | 0 |

| Biến thể | Δ bộ so với gốc | Hơn / kém (file) | Bộ do GLS thêm (40 file) |
|---|---|---|---|
| `off` | — | — | 12 |
| `3g55` | +4 | 5 / 1 | 7 |
| `5g40` | +8 | 8 / 1 | 4 |
| `all8` | **+11** | **10 / 0** | 5 |
| `ord8` | +10 | 10 / 1 | 4 |
| `ord8g25` | +10 | 10 / 1 | 4 |

File được thêm bộ (giống nhau giữa các biến thể 8 cấu hình): set_000000, 050, 250, 600 (+2 ở `all8`/`ord8`), 650, 853, 181, 257, 844, 644
(cả nhóm a và b). File kém 1 bộ (mỗi biến thể một file khác nhau: 700, 196, 124, 644) đều là do GLS ngẫu nhiên / ít giờ hơn — không có file kém lặp lại.

**Cấu hình thắng** (số file; "đạt NHIỀU bộ hơn goc" ở pha BLF):

| Biến thể | goc thắng | khongcap | dai | buoc6 | cocap | xao1 | cao, xao2, buoc4 |
|---|---|---|---|---|---|---|---|
| `all8` | 24 | 6 (hơn goc: 7) | 3 (3) | 3 (3) | 2 (2) | 2 (2) | 0 |
| `ord8` | 24 | 6 (7) | 4 (4) | 4 (4) | 2 (2) | 0 (đã chạy 25 file) | 0 |
| `ord8g25` | 24 | 6 (7) | 4 (4) | 4 (4) | 2 (2) | 0 (36 file) | 0 |

Thời gian mỗi cấu hình (`ord8`, trung bình / max): goc 16,7 / 28,6 s; khongcap 5,4 / 15,1; dai 6,3 / 11,5; buoc6 7,8 / 15,0; cocap 5,9 / 10,9;
xao1 5,0 / 7,0; cao 4,8 / 8,9; xao2 4,2 / 5,6. Số file chạy được từng cấu hình (`ord8`): 40, 40, 40, 38, 35, 25, 21, 14 (26/40 file có ít nhất
một cấu hình bị bỏ vì hết phần giờ BLF).

Nhận xét:
1. BLF tất định nên "thêm giờ cho cùng cấu hình" vô ích (báo cáo đo trần), còn **đổi cấu hình** cho bố cục khác hẳn: ~1/4 file có cấu hình
   phụ thắng. GLS bị bớt giờ nên chỉ thêm 4–5 bộ thay vì 12, nhưng BLF thêm ~+18 bộ → lời ròng +10/+11.
2. Càng nhiều cấu hình càng tốt (3 → 5 → 8: +4, +8, +10/11); 3 cấu hình đuôi (`xao1`, `cao`, `xao2`) chưa thắng lần nào ở danh mục đã sắp
   nhưng gần như miễn phí (chỉ chạy khi còn giờ). GLS 25 % hay 40 % như nhau trên 40 file → giữ 40 % (an toàn hơn cho đề lớn/ít giờ).
3. Khi team có dữ liệu Kaggle 1000 file của `--step 4`, `--no-gls`, `--no-pairs`, `--tile-share 0.3`: thêm cấu hình tương ứng vào `CONFIGS`
   (vd. `BlfConfig("buoc4", step=4.0, interleave=False, cost=2.4)` đã có) và sắp lại `PORTFOLIO` theo số file mỗi cấu hình thắng.

### Stress 14 bộ (`results/stress_pf_old.csv` = `--portfolio off --bound-stop off`, `stress_pf_new.csv` = mặc định mới)

Cả 28 output đều qua `src.verifier --gap 1,0005` (0 lỗi). n giống hệt ở 13 bộ, **s11_mirror_pair 50 → 51**; không bộ nào kém.
Thời gian: các bộ 0 / 1 / 2 / 9 bộ (s02–s05, s07, s14) vẫn < 1,1 s; còn lại ~95,3 s như cũ (max 95,8 s, s13 có 10 472 bộ).

### Khuyến nghị A2

Bật `--portfolio on` mặc định (đã bật: `PORTFOLIO_DEFAULT = "on"` trong `solve.py`). Đạt mọi điều kiện: n tb 22,73 ≥ 22,48, 0 lỗi, max 95,6 s
< 100 s, stress không kém. Gói Kaggle: `BENCH_SOLVER_ARGS="--portfolio on --ml-oof"` đã kiểm tra truyền đúng xuống `solve.py`
(`DRY_RUN=1 KAGGLE_USER=test bash scripts/kaggle/make.sh` chạy được; cờ đi qua `benchmark.py --solver-args=...` tới `solve.py`, đã chạy thử).
Gợi ý ghi vào "Quyết định của team":
`| 10/12/2026 | Pha BLF chạy danh mục 8 cấu hình (portfolio), chừa 40 % giờ cho GLS | 40 file: 22,48 → 22,73, 0 lỗi, stress không kém | |`

## A1 — Cận trên đã chứng minh và dừng sớm

### A1.1 Các cận (`src/bounds.py`) và chứng minh

Ký hiệu: vải R = [0, L] × [0, W]; mỗi mảnh là đa giác đơn P (hoặc hình tròn) đặt bằng phép quay + dời (bảo toàn
diện tích, khoảng cách); hai mảnh khác nhau cách nhau ≥ g = 1 mm; r = g/2; D = đĩa đóng bán kính r; ⊕ = tổng Minkowski.
Cận dùng khe **đúng của đề** (1,0 mm), không phải khe an toàn 1,001 của solver (khe lớn hơn chỉ làm cận nhỏ đi, có thể sai).

**Cận 1 — diện tích chặt chẽ (`area_bound`).**
*Bổ đề:* phần trong của P_i ⊕ D và P_j ⊕ D rời nhau. Nếu điểm z thuộc cả hai phần trong thì d(z, P_i) < r và d(z, P_j) < r,
suy ra d(P_i, P_j) < 2r = g, mâu thuẫn. Mọi P_i ⊕ D nằm trong R ⊕ D (hình chữ nhật bo góc, lồi, diện tích chính xác
LW + 2r(L + W) + πr²). Vậy Σ_i |P_i ⊕ D| ≤ |R ⊕ D|, và với n bộ: n · Σ_t q_t |P_t ⊕ D| ≤ |R ⊕ D|.
Chỉ cần một **chặn dưới** ℓ_t ≤ |P_t ⊕ D|: n ≤ ⌊|R ⊕ D| / Σ_t q_t ℓ_t⌋.

- Cận cũ `upper_bound` dùng công thức Steiner ℓ = A + r·chu vi + πr². Công thức này **chỉ đúng cho hình lồi**: ở đỉnh lõm hai dải cạnh
  chồng nhau (mất r²·tan(ψ/2)), nên với mảnh lõm nó có thể LỚN hơn diện tích thật → về lý thuyết cận cũ chưa được chứng minh.
- ℓ_t mới = max của hai chặn dưới đúng:
  1. Brunn–Minkowski (đúng cho mọi tập compact): |P ⊕ D| ≥ (√|P| + √|D|)² = A + 2r√(πA) + πr².
  2. Dải cạnh + Bonferroni: R_e = hình chữ nhật dày r phía ngoài mỗi cạnh e, cộng đa giác nội tiếp hình quạt bán kính r ở mỗi đỉnh lồi.
     Mọi điểm của chúng cách P ≤ r nên P ∪ ⋃R_e ⊂ P ⊕ D. Bonferroni bậc 2:
     |P ∪ ⋃R_e| = A + |⋃R_e \ P| ≥ A + Σ_e (|R_e| − |R_e ∩ P|) − Σ_{e<f} |R_e ∩ R_f|.
     |R_e ∩ P| = Σ_i |R_e ∩ C_i| trên phân hoạch lồi P = ∪C_i (cắt tai + Hertel–Mehlhorn; chỉ dùng khi Σ|C_i| = A tới 1e-9,
     ngược lại chỉ dùng chặn 1). Mọi giao là giao hai đa giác lồi (Sutherland–Hodgman), tính chính xác.
- Hình tròn: |C ⊕ D| = π(R + r)² chính xác. Làm tròn số: nhân phần cộng thêm với (1 − 1e-9) và thương với (1 + 1e-9) trước khi lấy sàn
  (đều nghiêng về phía cận lớn hơn).
- Kiểm tra: hình vuông 1000²: ℓ = 1 002 000,780 so với đúng 1 002 000,785; hình L (một đỉnh lõm 90°): 200,725 so với đúng
  A + r·chu vi + r²(5π/4 − 1) = 200,732 (Steiner cho 200,785 > đúng: đúng là Steiner vượt diện tích thật ở hình lõm);
  sao 5 cánh rất lõm: ℓ < ước lượng Monte Carlo (test `tests/test_portfolio_bounds.py`).

**Cận 2 — bề rộng (`width_zero`).** Ở mọi góc xoay, chiều cao hình bao của mảnh ≥ bề rộng nhỏ nhất w_min (rotating calipers trên bao lồi:
min theo cạnh bao lồi của khoảng cách xa nhất tới cạnh đó). Nếu w_min > W thì mảnh không lọt ở góc nào → 0 bộ. Tương tự đường kính > đường chéo
vải, hoặc hình tròn 2R > W.

**Cận 3 — đĩa nội tiếp (`disk_bound`).** Nếu mảnh chứa đĩa bán kính ρ (tâm c, d(c, biên) ≥ ρ — mọi điểm tìm được đều cho chặn dưới đúng của
bán kính nội tiếp) thì các đĩa của hai mảnh khác nhau cách nhau ≥ g: |c_i − c_j| ≥ 2ρ + g; tâm nằm trong [ρ, L − ρ] × [ρ, W − ρ] nên
|Δy| ≤ W − 2ρ. Khi 2ρ + g > W − 2ρ (tức ρ > (W − g)/4): |Δx| ≥ d = √((2ρ + g)² − (W − 2ρ)²) > 0, sắp tâm theo x được
số đĩa ≤ ⌊(L − 2ρ)/d⌋ + 1 =: M(ρ). Với mỗi ngưỡng ρ, c(ρ) = số mảnh/bộ có bán kính nội tiếp ≥ ρ → n ≤ ⌊M(ρ)/c(ρ)⌋.
(ρ > W/2: M = 0.) Ví dụ đúng chặt: hình tròn R = 700 → cận 4, và xếp thật được 4.

**Điều KHÔNG dùng (vì không chứng minh được):** gợi ý "mảnh có w_min > (W − 1)/2 thì hai mảnh không chồng theo chiều ngang" là **sai**:
hai tam giác vuông cân cạnh 1500 có w_min = 1061 > 750 nhưng lồng vào nhau thành hình vuông 1500 × 1500, hình chiếu x trùng hoàn toàn.
Vì vậy cận theo chiều dài chỉ làm được ở dạng đĩa (cận 3), không làm theo bề rộng. Cận "số mảnh lớn tối đa" cũng chỉ còn dạng đĩa.

### A1.2 Kiểm tra thực nghiệm (`scripts/bounds_stats.py` → `results/bounds_1000.csv`)

| Kết quả so với cận đã chứng minh | Số file | n > cận (vi phạm) | n = cận | cận − n tb | n / cận tb |
|---|---|---|---|---|---|
| Kaggle v1 (`kaggle_v1_1000x105s.tsv`) | 1000 | **0** | 0 | 4,62 | 0,786 |
| Kaggle tile (`kaggle_tile_1000x105s.tsv`) | 1000 | **0** | 0 | 4,66 | 0,785 |
| Đo trần 105 s | 40 | **0** | 0 | 5,90 | 0,791 |
| Đo trần 300 s | 40 | **0** | 0 | 5,75 | 0,796 |
| Đo trần 600 s | 40 | **0** | 0 | 5,75 | 0,796 |
| 6 lần đo 40 file của bài này (off, 3g55, 5g40, all8, ord8, ord8g25) | 240 | **0** | 0 | 5,97 (off) → 5,72 (ord8) | 0,788 → 0,797 |

- Thời gian tính cận: max 134 ms/file (1000 file train), 0,14 s cho s08 (256 đỉnh).
- **Cận mới chặt hơn cận diện tích Steiner: 0/1000 file, 0 bộ.** Cận chặt chẽ bằng đúng cận Steiner (khe 1,0) ở cả 1000 file
  (chênh diện tích chỉ cỡ 0,1–1 mm²/mảnh, không bao giờ đổi phần nguyên). Cận đĩa / bề rộng: áp dụng ở 0 file train
  (mảnh lớn nhất chỉ rộng ≤ 12 % W, cần > 50 %).
- Stress: cận bề rộng/đĩa cho 0 ở s02, s03 (đúng như kỳ vọng); s04 = 1, s05 = 2 (cận diện tích, đúng); còn lại = cận diện tích.
- **File v1 đã đạt n = cận (tối ưu đã chứng minh): 0/1000 → thời gian tiết kiệm nhờ dừng sớm theo cận trên train: 0 s.**
- Không thêm cột vào `results/features_1000.csv`: cột mới trùng `n_ub` (khác nhau chỉ ở khe 1,0 so với 1,001) nên không thêm thông tin cho mô hình.

**Kết luận A1:** không tìm được cận chặt hơn cận diện tích cho dữ liệu kiểu train. Khoảng cách ~21 % giữa n và cận là bài toán mở
(chứng minh cận tốt cho xếp đa giác tự do với góc xoay bất kỳ là vấn đề nghiên cứu: cần lập luận về hình học lãng phí không tránh được giữa
các mảnh, không có công thức đơn giản). Giá trị thực của A1: (1) cận diện tích nay **đã được chứng minh chặt chẽ** (cận cũ dùng Steiner, sai về lý thuyết cho mảnh lõm),
(2) phát hiện chắc chắn đề 0 bộ (mảnh quá to/tròn quá lớn) mà không phải dựng hình, (3) dừng ngay khi đạt cận cho đề dễ (mảnh rất lớn, đề kiểu s04/s05).

### A1.3 Dừng sớm theo cận (đã gắn, bật mặc định)

- `solve.py --bound-stop {on,off}` (mặc định **on**): tính cận đã chứng minh trước khi xếp (bọc try/except → None nếu lỗi);
  `solve_layout(proven_ub=...)`: cận = 0 thì trả lời ngay 0 bộ; mọi pha (BLF mọi cấu hình, lặp khối, GLS) dừng khi n ≥ min(n_ub, cận).
- An toàn: cận ≥ mọi n hợp lệ (đã chứng minh), nên dừng khi n = cận không thể làm mất bộ. Trên train cận ≥ cận nội bộ của solver (`n_ub`,
  khe 1,001) ở 100 % file nên hành vi không đổi; trên stress: xem bảng stress (n không đổi).
### A1.4 Dừng sớm theo kinh nghiệm (chỉ phân tích, KHÔNG bật)

Script `scripts/early_stop_stats.py <thư mục log> <ngân sách> --ml`: đọc log `--verbose`, lấy các mốc n tăng
(BLF xen kẽ, BLF lượt k, GLS lượt "được"), mô phỏng các chính sách. "đạt round(n̂ + m)": n̂ của mô hình fold không chứa file (như `--ml-oof`).
Lưu ý: log đo trần là code `cloud-wip` (không có ML lúc chạy); hai log cuối là của bài này.

**Thời điểm đạt n cuối cùng** (% file đã đạt n cuối trước mốc):

| Log | 20 s | 30 s | 45 s | 60 s | 90 s | 120 s | 200 s |
|---|---|---|---|---|---|---|---|
| đo trần 105 s | 70 % | 72 % | 82 % | 95 % | 100 % | | |
| đo trần 300 s | 58 % | 68 % | 68 % | 80 % | 82 % | 92 % | 95 % |
| đo trần 600 s | 55 % | 58 % | 70 % | 78 % | 88 % | 95 % | 98 % |
| bài này, `--portfolio off` | 75 % | 78 % | 88 % | 92 % | 100 % | | |
| bài này, `--portfolio on` (`ord8`) | 58 % | 78 % | 92 % | 95 % | 100 % | | |

**Chính sách dừng (105 s, 40 file; "tiết kiệm" so với ~95 s hiện tại)**

| Chính sách | Đo trần 105 s: Σ bộ mất / file mất | `ord8`: Σ bộ mất / file mất | Thời gian tb (`ord8`) | Tiết kiệm tb |
|---|---|---|---|---|
| dừng cứng 20 s | 14 / 12 | 18 / 17 | 20 s | 75 s |
| dừng cứng 30 s | 11 / 11 | 9 / 9 | 30 s | 65 s |
| dừng cứng 45 s | 7 / 7 | 3 / 3 | 45 s | 50 s |
| dừng cứng 60 s | 2 / 2 | 2 / 2 | 60 s | 35 s |
| không tiến bộ sau 10 s | 15 / 12 | 18 / 16 | 21,4 s | 73,5 s |
| không tiến bộ sau 20 s | 12 / 11 | 8 / 8 | 34,7 s | 60,3 s |
| không tiến bộ sau 30 s | 7 / 7 | 3 / 3 | 47,7 s | 47,3 s |
| đạt round(n̂) | 13 / 13 | 20 / 17 | 17,5 s | 77,5 s |
| đạt round(n̂ + 0,5) | 5 / 5 | 12 / 10 | 36,0 s | 59,0 s |
| đạt round(n̂ + 1) | 1 / 1 | 3 / 2 | 68,4 s | 26,6 s |

(Ở 300/600 s mọi chính sách mất nhiều hơn: dừng cứng 60 s mất 8–9 bộ vì GLS dài thỉnh thoảng thêm bộ rất muộn; xem output đầy đủ bằng lệnh trên.)

**Đánh giá:** WA quyết định trước, thời gian chỉ phân định khi hòa WA. Mất 1 bộ ở một đề tương đương thua hẳn đề đó, còn nhanh hơn chỉ có
lợi khi đội khác ra **đúng cùng n** — nên chỉ đáng dừng sớm khi tỉ lệ mất bộ rất nhỏ. Ba phương án để team chốt:

| # | Phương án | Mất bộ (40 file, `ord8`) | Tiết kiệm | Ưu | Nhược |
|---|---|---|---|---|---|
| 1 | **Không dừng sớm theo kinh nghiệm** (hiện tại; chỉ dừng khi đạt cận đã chứng minh) | 0 | 0 | Không bao giờ mất bộ | Luôn ~95 s, thua mọi đội cùng n mà nhanh hơn |
| 2 | **Không tiến bộ sau 30 s** (chỉ tính từ khi pha portfolio xong) | 3 bộ / 3 file (0,075 bộ/file) | ~47 s/file | Thắng phần lớn trường hợp hòa WA | Mất bộ ở ~7 % file; ngưỡng 30 s cần đo lại trên 1000 file Kaggle |
| 3 | **Dừng cứng ở 60 s** (hoặc `--time 70` khi nộp) | 2 bộ / 2 file | ~35 s/file | Đơn giản, dễ giải thích; dễ đo trên Kaggle (chạy `--time 70`) | Vẫn mất bộ; ít tiết kiệm hơn phương án 2 |

Khuyến nghị (để team chốt): phương án 1 cho tới khi có số liệu 1000 file; nếu team tin hòa WA phổ biến (đề dễ, nhiều đội cùng n), đo phương án 3
trên Kaggle bằng `BENCH_TIME=70` (rẻ, không cần sửa code) rồi quyết định. Dừng theo n̂ LightGBM **không** khuyến nghị: mô hình sai ±1 bộ ở 11 % file
nên mất bộ nhiều nhất trong khi tiết kiệm không hơn.
Gợi ý ghi "Quyết định của team": `| 10/12/2026 | Dừng sớm theo kinh nghiệm: (1) không / (2) không tiến bộ 30 s / (3) dừng cứng 60 s — chọn: … | 40 file: mất 0 / 3 / 2 bộ, tiết kiệm 0 / 47 / 35 s/file | |`

## Đoạn cho hồ sơ vòng loại (~100 chữ)

> Solver biết mình cách tối ưu bao xa: mô-đun `bounds.py` tính cận trên số bộ **có chứng minh toán học** — diện tích mảnh nới nửa khe được
> chặn dưới chặt chẽ cả với mảnh lõm (không dùng công thức Steiner vốn chỉ đúng cho hình lồi), cộng các cận hình học cho mảnh rất lớn
> (bề rộng nhỏ nhất, đĩa nội tiếp). Trên 1000 đề huấn luyện, cận đúng ở 100 % đề và solver đạt trung bình 79 % cận; khi đạt cận, solver
> dừng ngay vì đã chứng minh tối ưu. Kết hợp danh mục 8 chiến lược xếp chạy trong cùng 105 giây, số bộ tăng thêm 1,1 % so với một chiến lược.

## Gợi ý cho AI_USAGE.md (bảng "Nhật ký sử dụng")

```
| 10/12/2026 | src/placer.py (BlfConfig, CONFIGS, PORTFOLIO, blf_phase, solve_layout), solve.py (--portfolio, --gls-share, --bound-stop) | Claude Code trên cloud | Sinh một phần | Danh mục cấu hình BLF chạy trong cùng ngân sách giờ, chia giờ thích ứng, dừng khi đạt cận đã chứng minh | |
| 10/12/2026 | src/bounds.py | Claude Code trên cloud | Sinh toàn bộ | Cận trên số bộ có chứng minh: diện tích nới khe chặt chẽ (Bonferroni dải cạnh), bề rộng nhỏ nhất, đĩa nội tiếp | |
| 10/12/2026 | scripts/bounds_stats.py, scripts/early_stop_stats.py, scripts/portfolio_compare.py, tests/test_portfolio_bounds.py | Claude Code trên cloud | Sinh toàn bộ | Kiểm tra cận trên 1000 file, phân tích dừng sớm từ log, so sánh biến thể, test | |
| 10/12/2026 | results/portfolio_report.md, results/eval40_pf_*.csv, results/stress_pf_*.csv, results/bounds_1000.csv, results/portfolio_logs/ | Claude Code trên cloud | Sinh toàn bộ | Đo 6 biến thể portfolio trên 40 file + stress, chứng minh cận, phân tích dừng sớm | |
```

## Gợi ý cho PROGRESS.md

- **Bảng công việc:** việc 11 (Tối ưu) 🟡 giữ 🟡, ghi chú "Portfolio 8 cấu hình BLF: 40 file 22,48 → 22,73 (cao hơn mức 600 s); bật mặc định,
  chờ Kaggle 1000 file". Việc về thành phần AI / hồ sơ (nếu có) thêm ghi chú "Có cận trên đã chứng minh (src/bounds.py) cho hồ sơ".
- **Nhật ký hằng ngày — 10/12:**
  - Đã làm: (cloud) portfolio cấu hình BLF (+10 bộ/40 file, 0 lỗi, stress không kém), cận trên có chứng minh + dừng sớm theo cận, phân tích dừng sớm theo kinh nghiệm.
  - Vướng: không tìm được cận chặt hơn cận diện tích cho đề kiểu train; dừng sớm theo kinh nghiệm luôn đổi bộ lấy giây.
  - Ngày mai: chạy Kaggle 1000 file `--portfolio on --ml-oof`; chỉnh `PORTFOLIO` theo dữ liệu Kaggle các cấu hình `--step 4` / `--no-pairs` …; team chốt phương án dừng sớm.
- **Kết quả benchmark (thêm dòng):**
  - `| 10/12/2026 | cloud-portfolio --portfolio off --ml-oof (cloud 4 CPU, 3 luồng) | 40 | 22,48 | 76,1 % | 95,8 s | 0 |`
  - `| 10/12/2026 | cloud-portfolio --portfolio on --ml-oof (mặc định, cloud 4 CPU, 3 luồng) | 40 | 22,73 | 76,9 % | 95,6 s | 0 |`

## Lệnh chạy lại

```bash
uv run python scripts/benchmark.py --list results/eval_files.txt --time 105 --jobs 3 \
  --solver-args="--portfolio on --ml-oof --verbose" --out results/eval40_pf_ord8.csv
uv run python scripts/portfolio_compare.py results/eval40_pf_off.csv results/eval40_pf_ord8.csv results/outputs/eval40_pf_ord8
uv run python scripts/eval_summary.py results/eval40_pf_off.csv results/eval40_pf_ord8.csv
uv run python scripts/bounds_stats.py results/kaggle_v1_1000x105s.tsv results/kaggle_tile_1000x105s.tsv
uv run python scripts/early_stop_stats.py results/portfolio_logs/eval40_pf_ord8 105 --ml
```
