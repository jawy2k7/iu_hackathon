TRẠNG THÁI: XONG

# AI chọn cách thử lại khi lượt BLF tìm mục tiêu thất bại (`--retry ai`)

**Tóm tắt.** M6 (đổi tập góc theo loại) + chống lặp (`moi`) hơn mốc +8 bộ/100 đề. Đã đưa `iu-mbr-m6` lên hàng đợi Kaggle.
**AI (`--retry ai`) không thắng:** kém `moi` 6 bộ/100 đề (hơn 3, kém 9) và kém `tanso` 9 bộ. Vì vậy **không** đẩy `iu-retry-ai`,
mặc định giữ nguyên, code AI giữ sau cờ. Vẫn chưa có phần ML nào tạo ra lợi đo được trên nền này.

Nhánh `cloud-retry-ai`, máy cloud 4 CPU, `--jobs 3`, `--time 105`. Nền: góc MBR tắt GLS
(`--portfolio on --portfolio-set =xk_mbr --no-gls`, ứng viên bản nộp).

## Việc 1: nước đi M6, tập góc theo từng loại mảnh

- `State(order, flags, ang)` (`src/retry.py`): `ang[t]` = 0 dùng tập góc của cấu hình (MBR), 1 = tập còn lại (gốc 0/90/180/270).
  `ang = ()` nghĩa là tắt M6 (hành vi cũ).
- **M6:** đảo `ang[t]` của loại hỏng đầu tiên. Chỉ khả dụng cho loại có tập góc thứ hai khác tập đầu (`can_ang`; hình tròn và loại
  có góc MBR trùng 0/90/180/270 thì không). `moi` thử theo thứ tự M1 → M2 → M4 → **M6** → M3; `khampha` chọn đều trong các nước khả dụng.
  Các nước M1–M5 giữ nguyên `ang`; trạng thái đã thử tính cả `ang` (không lặp).
- `with_alt_angles` (`src/placer.py`): dựng tập góc thứ hai MỘT lần lúc đầu (gồm cặp ghép 180°), nối các hình vào sau hình của
  tập đầu trong cùng `shapes/Arrays`, nên chỉ số cũ không đổi và một lượt BLF có thể trộn hai tập góc theo loại
  (`g_run[t] = alt_groups[t] if ang[t] else groups[t]`). Cặp ghép của loại dùng tập thứ hai: bật nếu cặp ghép đang bật chung
  và cờ cặp của loại đang bật (hoặc loại đó chỉ có cặp ở tập thứ hai).
- Dựng tập thứ hai tốn > 5 % ngân sách thì tắt M6 cho đề đó (`ALT_MAX_SHARE`).
  Đo trên val100 + 14 đề stress (`results/retry_ai/build_time_m6.txt`): thời gian dựng thêm / ngân sách có **trung vị 0,58 %,
  P90 1,1 %, lớn nhất 1,8 %** (s08, 256 đỉnh); không đề nào chạm 5 %. 68 % loại mảnh có tập góc thứ hai khác tập đầu.
- **Không đổi hành vi khi tắt M6:** `--retry cu` và `--retry moi --no-m6` (nền góc MBR tắt GLS, `--time 105`) cho output giống hệt
  bản trước (md5 của 6 file output trên set_000010/058/066 trùng nhau).
- Test: `tests/test_retry.py` (M6 đúng, không sinh lại trạng thái đã thử kể cả `ang`, lượt BLF có M6 không lặp trạng thái, nghiệm
  hợp lệ ở khe 1,0005), `tests/test_retry_ai.py`. Toàn bộ test qua.

## Việc 2: dữ liệu

- 300 đề của A1 (`results/retry_data/files300.txt`: không thuộc val100, 60 đề mỗi fold), chạy
  `--portfolio on --portfolio-set =xk_mbr --no-gls --retry khampha --ml-oof --time 105 --jobs 3 --trial-log`:
  n tb 18,33, 0 lỗi verifier, P90 thời gian 95,8 s (`results/retry_data/collect_mbr.csv`).
- Log thêm: `ang` của trạng thái, và **`cands`** = mọi nước khả dụng ở mỗi quyết định (tên, tham số, thứ tự mới, góc mới của loại
  hỏng). `khampha` chọn đều trong `cands`, nên biết xác suất chọn (1/|cands|) và chấm được chính sách khác ngoài dữ liệu (Việc 3).
- `results/retry_data/trials_mbr.csv.gz` (0,83 MB): **11 408 lượt nền mbr** (cột `nen = mbr`, 300 đề) + 11 806 lượt của A1
  (`nen = nogls`, không có `cands`/`ang`). Cột `file`, `fold`, `ang`, `cands` + các cột của A1.
  Tạo lại: `python scripts/retry_stats.py collect_mbr`; thống kê: `uv run --with matplotlib python scripts/retry_stats.py signal_mbr`.
- 10 775 lượt thử lại có nước đi, chỉ **68 lượt thành công (0,63 %)**.

| nước đi | số mẫu | thành công | tỉ lệ | placed_frac tb | Δ so lượt trước tb |
|---|---|---|---|---|---|
| M1 | 2211 | 21 | 0,95 % | 0,506 | −0,0102 |
| M2 | 1915 | 18 | 0,94 % | 0,518 | −0,0046 |
| M3 | 2169 | 10 | 0,46 % | 0,519 | +0,0067 |
| M4 | 965 | 4 | 0,41 % | 0,495 | −0,0011 |
| M5 | 1733 | 3 | 0,17 % | 0,518 | −0,0045 |
| **M6** | 1782 | 12 | **0,67 %** | 0,510 | +0,0025 |

![dữ liệu lượt thử](fig/retry_ai_data.png)

- **M6 đứng thứ 3** (sau M1, M2), hơn M3/M4/M5. 12 lượt M6 thành công đều là đổi **MBR → gốc** (1 258 lượt); gốc → MBR (524) 0 lượt.
  Tức là có loại mảnh mà góc gốc tốt hơn góc MBR, đúng như sơ đồ set_000285 gợi ý.
- Theo vị trí loại hỏng: loại hỏng nằm ở cuối thứ tự (> 2/3) thành công 1,16 %, giữa 0,59 %, đầu ≤ 1/3 0,54 %.
- Theo `placed_frac` lượt trước: < 0,5 → 0,48 %; 0,7–0,8 → 1,15 %; 0,8–0,9 → 1,77 %; ≥ 0,9 → 1,92 %. Lượt trước càng gần thì càng dễ thành công.
- Lệch thứ tự vẫn thấy rõ: M1 thành công nhiều nhất nhưng làm `placed_frac` **giảm** nhiều nhất (−0,010); M3 làm tăng (+0,007).
- Bảng đầy đủ: `results/retry_ai/data_stats.md`.

## Việc 3: mô hình và `--retry ai`

**Cách làm.** `scripts/train_retry.py`, đặc trưng dùng chung với lúc chạy (`src/retry_ai.py`): 23 đặc trưng tĩnh của đề
(`src/features.py`), trạng thái lượt trước (mục tiêu, target − best, target/n_ub, `prev_placed_frac`, số bộ lượt trước/target,
vị trí loại hỏng tuyệt đối/tương đối, tỉ lệ mảnh của loại hỏng, số trạng thái đã thử, tỉ lệ thời gian còn, số nước khả dụng),
hình học loại hỏng (diện tích tương đối, phần diện tích trong bộ, số lượng, độ lồi, độ chữ nhật, tỉ lệ cạnh, số đỉnh, hạng diện tích,
`ang`, cặp ghép), nước đi (one-hot M1–M6, vị trí mới của loại hỏng, độ dời, vị trí cặp đổi, cặp đổi có chứa loại hỏng, góc mới).
LightGBM (15 lá, 300 cây hồi quy / 150 cây phân loại), 5 fold theo `models/folds.json`, đánh giá out-of-fold. Đề val100 không
nằm trong 300 đề huấn luyện.

**Chấm chính sách trên fold giữ lại.** Với mỗi quyết định ở fold giữ lại, mỗi chính sách chọn một nước trong `cands`. Dữ liệu là
khám phá đều, nên tỉ lệ thành công thật của chính sách ước bằng IPS tự chuẩn hóa: Σ w·success / Σ w, với w = |cands| khi chính sách
chọn đúng nước đã chạy (~2 200 quyết định khớp mỗi chính sách). Đây là **tỉ lệ thành công thật**, không phải `placed_frac`.

### Sai số mô hình (out-of-fold, 10 775 lượt nền mbr)

| | giá trị |
|---|---|
| MAE `placed_frac` (mô hình) | 0,032 |
| MAE nếu đoán = `prev_placed_frac` | 0,027 |
| MAE nếu đoán = trung bình | 0,116 |
| Spearman (dự đoán, thật) | 0,936 |
| Spearman của **mức thay đổi** (dự đoán − prev, thật − prev) | 0,25 |
| AUC của `placed_frac` dự đoán khi đoán `success` | 0,64 |
| AUC của mô hình phân loại `success` | 0,90 |
| AUC của `prev_placed_frac` khi đoán `success` | 0,58 |

Spearman 0,94 chủ yếu nhờ `prev_placed_frac` (chiếm 56 % gain). Mức thay đổi do nước đi chỉ đoán được yếu (Spearman 0,25),
và MAE của mô hình còn kém hơn cách đoán "bằng lượt trước" (hàm mất mát L2, không tối ưu MAE). Mô hình `success` phân biệt tốt
(AUC 0,90), nhưng phần lớn là phân biệt **trạng thái** dễ hay khó, không phải nước đi tốt hay xấu.

![mô hình placed_frac](fig/retry_ai_model_on.png)

Độ quan trọng (gain, mô hình `placed_frac`): `prev_pf` 0,56, `fail_pos_rel` 0,27, `time_left` 0,06, `dpos_rel` 0,019,
`new_pos_rel` 0,014, `tgt_ub` 0,012; các đặc trưng còn lại đều < 0,6 %.

### Kiểm tra lệch thứ tự: 4 chính sách (+ biến thể) trên fold giữ lại

Dữ liệu huấn luyện = nền mbr + nogls của A1 (`--nogls on`; chỉ nền mbr cho kết quả cùng chiều, `results/retry_ai/eval_off.json`).

| chính sách | tỉ lệ thành công thật (IPS) | `placed_frac` (IPS) | chọn M1 | chọn M6 |
|---|---|---|---|---|
| mô hình `placed_frac` (`ai_pf`) | 0,69 % | **0,524** | 34 % | 18 % |
| mô hình `success` (`ai_succ`) | 0,88 % | 0,502 | 90 % | 4 % |
| `tanso` (thứ tự cố định M1 > M2 > M6 > …) | 0,72 % | 0,506 | 66 % | 1 % |
| `moi` (M1 > M2 > M4 > M6 > M3) | 0,88 % | 0,502 | 97 % | 0,1 % |
| ngẫu nhiên (dữ liệu khám phá) | 0,59 % | 0,509 | 21 % | 17 % |
| nhãn phụ "loại hỏng cũ đã đủ mảnh" | 0,87 % | 0,502 | 97 % | 0,4 % |
| **`placed_frac` + 5·P(success)** (`ai_mix5`) | **0,96 %** | 0,515 | 51 % | 14 % |

![chính sách trên fold giữ lại](fig/retry_ai_policies_on.png)

- **Lỗi lệch thứ tự xảy ra đúng như dự đoán:** mô hình `placed_frac` đạt `placed_frac` cao nhất (0,524) nhưng tỉ lệ thành công thật
  thấp nhất trong các chính sách có học (0,69 %), vì nó né M1 (34 % so với 97 % của `moi`). Nó thua cả mô hình `success` và `tanso`.
- Theo luật của đề bài, đổi sang nhãn công bằng hơn. Nhãn phụ "loại hỏng cũ đã đủ mảnh" học lại đúng `moi` (M1 97 %), không hơn.
  Điểm kết hợp `placed_frac + 5·P(success)` thắng trên fold giữ lại: 0,96 % so với `moi` 0,88 %, hơn ở 3/5 fold
  (theo fold: 1,33/0,78/0,96/1,31/0,40 % so với 1,53/0,71/0,66/0,87/0,60 %).
  → **`--retry ai` dùng điểm kết hợp này** (`kind = "mix"`, `lam = 5`, `models/retry_ai*.json`).
- **Cảnh báo trung thực:** mỗi chính sách chỉ có ~20 lượt thành công khớp trên fold giữ lại, nên sai số chuẩn cỡ ±0,2 điểm %.
  Ta lại chọn bản thắng trong ~8 biến thể trên cùng các fold. Khoảng +0,08 điểm % hơn `moi` **nằm trong nhiễu**.
  Đánh giá này chỉ chấm một bước (một nước đi), không chấm cả chuỗi thử lại. Kết luận phải dựa vào val100 (Việc 4).
- `tanso` (dữ liệu nhưng không ML) kém `moi`. Thứ tự học từ tỉ lệ chung (M1 > M2 > M6 > M4 > M3 > M5) đặt M2 ngang M1, nhưng M2
  thường cho trạng thái kém hơn khi M1 còn khả dụng.
- Suy luận: Python thuần, mỗi cây dịch thành hàm if/else; 0,12 ms/quyết định, nạp mô hình 0,3 s. Mọi lỗi (thiếu file, ngoại lệ) → `moi`.

## Việc 4: val100

Code và mô hình ở commit `a159f80` (chốt trước khi C3 chạy; các commit sau chỉ sửa báo cáo). Máy cloud 4 CPU, `--list results/val100_files.txt --time 105 --jobs 3`,
chạy lần lượt C1 → C3 → stress → C2 → C0 bằng `run_ai.sh` (cùng máy, cùng phiên). Nền: `--portfolio on --portfolio-set =xk_mbr --no-gls --ml-oof`.

| Lần | Tham số thêm | n tb | Δ so C0 | hơn / kém | lỗi | max |
|---|---|---|---|---|---|---|
| C0 | (mốc) | 18,47 | — | — | 0 | 95,8 s |
| C1 | `--retry moi` (chống lặp + M6) | 18,55 | **+8** | 12 / 4 | 0 | 96,2 s |
| C2 | `--retry tanso` (thứ tự học từ dữ liệu, không ML) | 18,58 | **+11** | 15 / 4 | 0 | 96,3 s |
| C3 | `--retry ai` (LightGBM) | 18,49 | +2 | 9 / 7 | 0 | 96,0 s |
| Stress 14 đề (tham số C3) | | | | | **0** | 95,4 s |

So trực tiếp: **C3 − C1 = −6** (hơn 3 / kém 9), **C3 − C2 = −9** (hơn 3 / kém 12), C2 − C1 = +3 (trong nhiễu ~4 bộ).

![val100: mốc, moi, tanso, ai](fig/val100_retry_ai.png)

Sơ đồ xếp thật, `moi` (C1) và `ai` (C3) trên cùng đề (ai hơn nhiều nhất set_000728, kém set_000010, bằng set_000492):

![sơ đồ xếp moi và ai](fig/val100_retry_ai_xep.png)

Ở set_000728, `ai` đạt 14 bộ nhờ xếp một số loại mảnh thành cột đều (dùng nhiều tập góc khác nhau theo loại). Ở set_000010,
`ai` kém 1 bộ: phần đầu tấm xếp lộn xộn hơn, cuối tấm còn khoảng trống.

### Lượt thử trên val100 (log `--trial-dir`, không commit)

| | C1 `moi` | C2 `tanso` | C3 `ai` |
|---|---|---|---|
| lượt / đề | 40,8 | 39,6 | 39,1 |
| lượt thử lại | 3 868 | 3 749 | 3 704 |
| thử lại thành công | 25 (0,65 %) | 28 (0,75 %) | **19 (0,51 %)** |
| chọn M1 | 82 % | 62 % | 36 % |
| chọn M2 | 10 % | 29 % | 8 % |
| chọn M3 / M4 / M5 | 1 / 6 / 0 % | 1 / 3 / 0 % | 20 / 16 / 4 % |
| chọn M6 (thành công) | 1,2 % (1) | 4,5 % (0) | 17 % (1) |

Lúc chạy thật, `ai` chia lượt cho M3, M4, M6 (khoảng 53 % số lượt), nhưng các nước này gần như không bao giờ thành công
(1/1 950 lượt). Vì vậy `ai` có tỉ lệ thử lại thành công thấp nhất. Kết quả này khớp cảnh báo ở Việc 3: phần hơn 0,08 điểm %
trên fold giữ lại là nhiễu do chọn bản thắng.

### Kết luận

1. **M6 có ích, nhưng như một nước dự phòng chứ không phải nước chính.** Trên dữ liệu khám phá, M6 đứng thứ 3 (0,67 %), và chỉ
   chiều MBR → gốc là có tác dụng. C1 (chống lặp + M6) hơn C0 +8 bộ. Phiên này không có C1 tắt M6, nên chưa tách được phần của
   M6 với phần chống lặp trên val100. So `iu-mbr-m6` với `iu-mbr-moi` trên Kaggle sẽ tách được.
2. **ML không thắng chính sách cố định.** Mô hình `placed_frac` bị lệch thứ tự (né M1). Điểm kết hợp sửa được một phần, nhưng
   lúc chạy thật vẫn chọn M1 quá ít. Tín hiệu theo ngữ cảnh rất yếu: chỉ 68 lượt thành công trong 10 775 lượt, và Spearman của
   mức thay đổi chỉ 0,25. Với lượng dữ liệu này, một thứ tự cố định tốt (M1 rồi M2) gần như là chính sách tối ưu.
3. `tanso` (+11) và `moi` (+8) chênh nhau trong nhiễu. Cả hai đều xếp M1, M2 lên đầu.
4. Hướng tiếp theo nếu muốn giữ phần AI (gợi ý cho team chốt):
   - (a) AI chỉ quyết định khi nào dùng M6, còn lại theo `moi`;
   - (b) thu thêm dữ liệu có nhiều lượt thành công hơn, ví dụ nhắm best+1 nhiều hơn, hoặc dùng nhãn "đạt target − 1";
   - (c) chuyển AI sang vai trò khác, ví dụ việc phụ: đoán P(đạt target) để bỏ sớm mục tiêu khó.

## Quyết định đẩy kernel lên Kaggle

- `iu-mbr-m6 | --portfolio on --portfolio-set =xk_mbr --no-gls --retry moi --ml-oof`: **đã thêm** vào `scripts/kaggle/queue.txt`
  (C1 − C0 = +8 ≥ +4, 0 lỗi, max 96,2 s < 100 s, stress 0 lỗi).
- `iu-retry-ai`: **không thêm** (C3 − C1 = −6 < +4).
- `iu-mbr-moi` đã có trên Kaggle (code A1, không M6): không thêm lại.
- Mặc định solver không đổi (`--retry cu`). `--retry ai`, `--retry tanso` và M6 giữ sau cờ.

## Việc phụ (AI vai trò 1 đoán P(đạt target))

Không làm: hết giờ (còn < 1,5 giờ sau Việc 4).

## Cách chạy lại

```bash
bash scripts/collect_mbr.sh                                             # Việc 2 (~2,7 giờ)
uv run --with matplotlib python scripts/retry_stats.py signal_mbr       # thống kê + hình dữ liệu
uv run --group train --with matplotlib python scripts/train_retry.py --nogls on --policy mix:5 --fig   # Việc 3 + xuất mô hình
bash run_ai.sh                                                          # Việc 4 (~4 giờ)
```
