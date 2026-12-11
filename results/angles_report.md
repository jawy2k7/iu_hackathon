TRẠNG THÁI: XONG

# Báo cáo A4: góc xoay lẻ làm cấu hình mới của portfolio (nhánh `cloud-angles`)

Nhánh `cloud-angles` tạo từ `origin/cloud-portfolio` (c28f031). Máy cloud 4 CPU, Python 3.13.
Mọi lần đo dùng 40 file `results/eval_files.txt`, `--time 105 --jobs 3 --ml-oof`, chạy lần lượt trên cùng máy
(mỗi lần đo chạy từ một bản code đóng băng bằng `git worktree`, để việc sửa code song song không ảnh hưởng số đo).

## Tóm tắt

- **Góc MBR là thay đổi đáng giá nhất.** Góc MBR là góc làm hình chữ nhật bao của mảnh nhỏ nhất (`geometry.mbr_angle`).
  Chỉ riêng một cấu hình `xk_mbr` đã đạt **22,82 bộ/file**, hơn cả portfolio 8 cấu hình mặc định cũ (22,68 trên máy này).
  `xk_mbr` là pha BLF cũ, không portfolio, chỉ đổi góc: mỗi loại mảnh xoay theo góc MBR + k·90°.
  Rập trong dữ liệu train nằm xiên, nên 0/90/180/270° không phải hướng "thẳng" của chúng.
- **Mặc định mới `PORTFOLIO`** = `goc, mbr, m_dai, m_buoc6, khongcap, dai, buoc6, cocap, xao1` (lần đo `pf_G`):
  **22,85 bộ/file, +7 bộ so với gốc (hơn 8 file, kém 1), 0 lỗi verifier, max 95,7 s.**
  Stress 14 bộ: 0 lỗi ở khe 1,0005, max 95,8 s. Có 1 bộ kém so với CSV cũ (s11 51 → 50), nhưng đó là nhiễu GLS:
  pha BLF giống hệt (cả hai 49 bộ), và bản mặc định cũ chạy lại hôm nay cũng chỉ được 50.
  → **Đạt điều kiện mục 5, đã đổi mặc định** (giữ nguyên `--gls-share 0.4`).
- `goc` vẫn đứng đầu danh mục, nên portfolio mới không bao giờ kém pha BLF cũ.
  Bản "mọi cấu hình đều góc MBR" (`pf_M`, 22,82) bị kém thật ở stress s09 (11 → 10 bộ), vì `m_goc` dùng hết phần giờ BLF mà tìm kém hơn `goc` ở đề này.
- **Thêm góc lẻ bên cạnh 0/90 thì không lợi.** Các tập `goc+mbr` (8 góc) và `a8` (bước 45°) làm mỗi lượt BLF đắt gấp ~2 lần.
  `goc+mbr` chạy một mình chỉ được 22,45; thêm `gocmbr` vào portfolio cũ (`pf_A`) chỉ được +2.
- Đã thêm 2 kernel Kaggle 1000 file vào `scripts/kaggle/queue.txt` (`iu-angles-run`, `iu-angles-g0`).
  GitHub Actions "Kaggle benchmark" đã chạy cho commit `ca3ca25`.

## Cách làm (`src/placer.py`)

- `angle_set(pts, L, W, mode, big)`: tập góc cho một loại mảnh. Chỉ giữ các góc lọt tấm vải; không góc nào lọt thì lùi về
  `candidate_angles` (có dò góc xiên như cũ). Các tập góc (`ANGLE_SETS`):

  | Tập góc | Góc | Số góc / loại |
  |---|---|---|
  | `goc` | 0/90/180/270 (= `candidate_angles`, hành vi cũ) | 4 |
  | `mbr` | m + k·90°, m = `mbr_angle` | 4 |
  | `goc+mbr` | hợp của hai tập trên (trùng thì bỏ) | ≤ 8 |
  | `a8` | bước 45° | 8 |
  | `a12` | bước 30° | 12 |
  | `lon+mbr` | `goc+mbr` cho loại có diện tích ≥ 25 % loại lớn nhất, loại nhỏ giữ `goc` | 4–8 |

- `BlfConfig.angles`: tập góc của cấu hình. `prepare(..., angles=)` dựng **một bộ hình riêng cho mỗi tập góc**.
  Góc lẻ đi qua đúng đường dựng hình cũ: rút gọn phình ra → chia lồi → nới gap/2 → xoay.
  Phần lồi được tính một lần cho mỗi loại mảnh; mỗi góc chỉ xoay các phần đã nới.
  Cặp ghép 180° được tổng quát cho mọi cặp (θ, θ + 180°) (`add_pairs(general=True)`).
  Riêng tập `goc` vẫn đi đúng nhánh cũ.
- **Dựng lười:** bộ hình của một tập góc chỉ được dựng khi có cấu hình cần nó và còn đủ giờ.
  Ước lượng giờ cần có cộng thêm 1,2 × thời gian dựng × `cost`.
  `solve_layout` giữ `preps[tập góc]`. Bố cục thắng mang theo tập góc của nó, và pha GLS / co dải dùng bộ hình của bố cục thắng.
  Nếu cấu hình phụ dùng bộ hình khác bố cục tốt nhất thì chỉ mượn quyết định "có/không ghép cặp".
- Cấu hình mới trong `CONFIGS`:
  - `mbr`, `a8`, `gocmbr`, `a12`, `lonmbr`: cấu hình phụ, nhắm best+1.
  - `xk_mbr`, `xk_a8`, `xk_gocmbr`, `xk_lonmbr`: có lượt xen kẽ, dùng để đo một tập góc chạy một mình.
  - `m_<tên>`: bản góc MBR của 8 cấu hình cũ.
  - `g4`: góc 0/90 làm cấu hình phụ.
- `--portfolio-set "=xk_mbr"`: dấu `=` ở đầu nghĩa là dùng đúng danh sách đó, không tự thêm `goc` vào đầu.
- **Hành vi cũ giữ nguyên:** cấu hình `goc` cho bố cục giống hệt bản trước (so mã băm các mảnh trên set_000000, set_000644, s14).
  `--portfolio off` không đổi. Danh mục cũ vẫn còn ở `PORTFOLIO_GOC`.
- Test mới (`tests/test_portfolio_bounds.py::TestAngles`): kiểm tra tập góc, góc MBR, việc lùi về dò góc xiên,
  và nghiệm hợp lệ ở khe 1,0005 với mảnh xiên + hình tròn khi dùng `=xk_mbr`, `=xk_a8,gocmbr` và portfolio có 4 tập góc.
  Toàn bộ 67 test qua.

## Chi phí dựng hình và BLF

Đo bằng `prepare` + một lượt BLF xen kẽ (bước 8), một tiến trình. Ô ghi: số hình / giây dựng / giây BLF xen kẽ (số bộ).

| Đề (số loại, số đỉnh) | `goc` | `mbr` | `a8` | `goc+mbr` | `a12` | `lon+mbr` |
|---|---|---|---|---|---|---|
| set_000000 (6, 213) | 30 / 0,69 / 4,9 (27) | 30 / 0,70 / 4,7 (**28**) | 60 / 1,35 / 9,6 (27) | 48 / 1,44 / 8,6 (27) | 90 / 1,95 / 13,4 (27) | 48 / 1,45 / 8,9 (27) |
| set_000998 (16, 616) | 74 / 1,04 / 7,9 (19) | 74 / 1,10 / 9,9 (18) | 148 / 1,84 / 14,6 (19) | 124 / 2,04 / 14,2 (19) | 222 / 2,71 / 22,5 (19) | 104 / 2,08 / 13,1 (19) |
| s09 30 loại (30, 461) | 129 / 0,98 / 11,9 (9) | 129 / 1,09 / 13,9 (10) | 263 / 2,00 / 23,3 (10) | 203 / 1,88 / 27,2 (10) | 397 / 3,01 / 40,1 (10) | 175 / 1,97 / 18,2 (10) |
| s08 256 đỉnh (3, 751) | 14 / 2,25 / 22,7 (11) | 12 / 2,20 / 20,3 (11) | 28 / 4,18 / 44,1 (11) | 26 / 4,20 / 43,6 (11) | 42 / 6,00 / 66,6 (11) | 26 / 4,12 / 43,3 (11) |

- **Thời gian dựng tăng gần tuyến tính theo số góc**, chủ yếu do tìm cặp ghép 180° cho mỗi cặp góc.
  Ca xấu nhất là s08 với `a12`: 6 s. Với `mbr` (4 góc), thời gian dựng bằng `goc`.
  Trong lần đo `pf_G`, dựng thêm bộ hình `mbr` mất trung bình 0,92 s, tối đa 1,74 s.
- **Mỗi lượt BLF tỉ lệ với số góc**, vì mỗi lần đặt mảnh phải quét mọi góc của loại: 8 góc đắt ~1,8–2,3 lần, 12 góc ~2,7–3,4 lần.
  Đây mới là chi phí thật, nên `cost` của cấu hình được đặt theo đó: `mbr` 1,0; `lonmbr` 1,5; `a8`/`gocmbr` 2,0; `a12` 3,0.
  Cơ chế chia giờ của portfolio tự bỏ cấu hình đắt khi không đủ giờ.
- Thời gian một cấu hình trong portfolio (trung bình / max, giây): `goc` 21,0 / 34,7. Ở `pf_A`, `gocmbr` mất 14,6 / 28,5,
  gấp ~2,4 lần `khongcap` (5,6 / 16,2), nên nó lấy mất giờ của các cấu hình khác.
  Ở `pf_G`, `mbr` (đứng thứ 2) mất 8,6 / 15,9.

## Kết quả 40 file (`results/eval40_ang_*.csv`, log `--verbose` ở `results/angles_logs/<tên>/`)

Gốc = mặc định hiện tại `--portfolio on` đo lại trên máy này (`eval40_ang_base`).
`eval40_pf_off` lấy từ báo cáo portfolio (cùng loại máy, khác lần chạy), chỉ để tham khảo.

| Lần đo | Cấu hình | GLS | n tb | Δ bộ so với gốc | Hơn / kém (file) | Tỉ lệ vải | Max (s) | Lỗi |
|---|---|---|---|---|---|---|---|---|
| `base` (gốc) | goc, khongcap, dai, buoc6, cocap, xao1, cao, xao2 | 40 % | 22,68 | — | — | 0,7668 | 96,1 | 0 |
| `pf_off` (tham khảo) | goc | — | 22,48 | −8 | 1 / 9 | 0,7605 | 95,8 | 0 |
| `alone_mbr` | `=xk_mbr` (một cấu hình) | — | **22,82** | **+6** | 13 / 7 | 0,7721 | 95,6 | 0 |
| `alone_gocmbr` | `=xk_gocmbr` (một cấu hình) | — | 22,45 | −9 | 4 / 10 | 0,7603 | 97,3 | 0 |
| `pf_A` | goc, **gocmbr**, khongcap, dai, buoc6, cocap, **mbr**, xao1, cao, xao2 | 40 % | 22,73 | +2 | 3 / 1 | 0,7680 | 95,5 | 0 |
| `pf_M` | m_goc, m_khongcap, m_dai, m_buoc6, m_cocap, g4, m_xao1, m_cao, m_xao2 | 40 % | 22,82 | +6 | 11 / 5 | 0,7728 | 95,8 | 0 |
| **`pf_G` (mặc định mới)** | goc, **mbr, m_dai, m_buoc6**, khongcap, dai, buoc6, cocap, xao1 | 40 % | **22,85** | **+7** | **8 / 1** | 0,7738 | 95,7 | 0 |
| `base_g0` | như `base` | 0 % | 22,68 | 0 | 1 / 1 | 0,7675 | 96,9 | 0 |
| `pf_M_g0` | như `pf_M` | 0 % | 22,82 | +6 (so với `base_g0`: +6, 8 / 3) | 9 / 3 | 0,7724 | 96,6 | 0 |
| `pf_G_g0` | như `pf_G` | 0 % | 22,82 | +6 (so với `base_g0`: +6, 6 / 1) | 7 / 1 | 0,7723 | 96,8 | 0 |

Theo nhóm (a)/(b) của `eval_files.txt` (n tb): `base` 18,50 / 26,85; `alone_mbr` 18,70 / 26,95; `pf_M` 18,75 / 26,90.

`pf_G` hơn gốc ở 8 file: set_000000, 050, 650, 850, 572, 196, 896, 012 (mỗi file +1). Kém 1 file: set_000853 (32 → 31).
Cấu hình thắng trong `pf_G` (số file):

| goc | mbr | m_dai | m_buoc6 | khongcap | cocap | buoc6 | dai |
|---|---|---|---|---|---|---|---|
| 22 | 8 | 3 | 2 | 2 | 1 | 1 | 1 |

`mbr` đạt NHIỀU bộ hơn `goc` ở 9/40 file. Số file mỗi cấu hình kịp chạy: goc 40, mbr 40, m_dai 38, m_buoc6 26, khongcap 22,
dai 14, cocap 6, buoc6 6, xao1 4.

Nhận xét:
1. **Góc MBR cho bố cục tốt hơn và khác hẳn góc 0/90.** Một mình `xk_mbr` hơn `--portfolio off` 14 bộ.
   Trong portfolio, `mbr` là cấu hình phụ thắng nhiều nhất (9 file hơn `goc`, trước đó `khongcap` nhiều nhất là 7).
2. **Thêm góc thì đắt mà không lợi.** `goc+mbr` cho BLF nhiều lựa chọn hơn ở mỗi lần đặt, nhưng một lượt đắt gấp đôi,
   nên được ít lượt tìm mục tiêu hơn. Cách xếp tham lam "chọn góc có mép phải nhỏ nhất" cũng không tận dụng được góc thừa.
   Kết quả 22,45 (kém `xk_mbr` 15 bộ). Lần đo `a8` một mình bị bỏ vì hết giờ; theo bảng chi phí, nó cùng giá với `goc+mbr`.
3. **Thứ tự danh mục quan trọng.** `pf_M` (mọi cấu hình góc MBR) bằng `alone_mbr`: các cấu hình phụ không thêm được gì
   (hơn 2 / kém 2 file). `pf_G` giữ `goc` đầu, có cả hai họ góc, nên kém ít nhất (1 file) và được nhiều nhất (+7).
4. `--gls-share 0` không làm tốt hơn trên 40 file: `pf_G_g0` 22,82 (kém `pf_G` 1 bộ, max 96,8 s), `pf_M_g0` = `pf_M` = 22,82,
   mốc `base_g0` = `base` = 22,68. Với `--gls-share 0` mọi cấu hình đều kịp chạy (`xao1` 23/40 file thay vì 4/40), nhưng
   phần GLS bị thu hẹp bù lại. Lợi thế của góc MBR (+6/+7) giữ nguyên ở cả hai mức.

## Stress 14 bộ (`results/stress_ang_pfG.csv`, `results/stress_ang_pfM.csv`)

So với `results/stress_pf_new.csv` (mặc định cũ). Cả 28 output đều qua `src.verifier` ở khe 1,0005 (0 lỗi).

| Bộ | Cũ | `pf_G` (mới) | `pf_M` |
|---|---|---|---|
| s09_max_types | 11 | 11 | **10** |
| s11_mirror_pair | 51 | 50 (*) | 50 (*) |
| 12 bộ còn lại | | giống hệt | giống hệt |
| Max thời gian | 95,8 s | 95,8 s | 96,4 s |

(*) s11: pha BLF giống hệt bản cũ (`goc` = 49 bộ, cùng dải 5860 mm), GLS thêm 1 bộ. Bản mặc định cũ (c28f031) chạy lại hôm nay
cũng được 50 (log ở scratchpad). 51 trong CSV cũ là may mắn của GLS ngẫu nhiên, không phải do góc mới.
Các bộ 0 / 1 / 2 / 9 bộ (s02–s05, s07, s14) vẫn xong trong < 0,7 s.

## Quyết định (mục 5)

`pf_G` đạt cả 4 điều kiện: +7 ≥ +4 bộ, 0 lỗi, stress không kém (trừ nhiễu GLS ở s11 đã giải thích), max 95,7 s < 100 s.
→ `PORTFOLIO` mặc định trong `src/placer.py` = `goc, mbr, m_dai, m_buoc6, khongcap, dai, buoc6, cocap, xao1`.
Không đổi mặc định `--gls-share` (0,4).

## Dòng đã thêm vào `scripts/kaggle/queue.txt` (commit `ca3ca25`, đã push, Actions đang chạy)

```
iu-angles-run                  | --portfolio on --ml-oof
iu-angles-g0                   | --portfolio on --gls-share 0 --ml-oof
```

Mặc định đã đổi nên không cần `--portfolio-set`. Kết quả nên so với `iu-nesting-bench-portfolio-run` và `iu-pf-g0`.

## Rủi ro còn lại

- **Thời gian:** max 95,7–96,9 s trên 40 file, còn cách 100 s 3 giây. Một lần `alone_gocmbr` lên 97,3 s:
  một vòng GLS chạy lố hạn 2,1 s ở đề có ~380 mảnh. Lỗi lố hạn này có từ trước: `resolve` ước giờ một vòng theo vòng trước,
  mà vòng cuối của lần gọi trước rất rẻ. Cấu hình góc MBR (4 góc) không làm nó nặng hơn. Nên giữ nguyên các tập 8–12 góc
  ngoài danh mục mặc định.
- **Đề ẩn:** với mảnh vuông trục (chữ nhật, chữ L…), góc MBR = 0°, nên `mbr` trùng `goc` và chỉ tốn ~1 s dựng hình cùng
  một lượt BLF trùng. Mảnh tròn không đổi. Mảnh quá dài chỉ lọt ở góc xiên thì lùi về dò góc xiên như cũ.
  Đề ít giờ (s08, s09) thì `goc` ăn hết phần giờ BLF và `mbr` tự bị bỏ, nên kết quả như cũ.
- **Dự đoán n̂ (LightGBM)** vẫn tính từ lượt xen kẽ của `goc`, đúng như lúc huấn luyện.
  Ở `pf_M` (`m_goc` đứng đầu), n̂ được tính từ một bố cục khác phân phối huấn luyện. Đây là một lý do nữa để giữ `goc` đầu.
- 40 file là mẫu nhỏ: nhiễu GLS khoảng ±2–3 bộ (bản `base` đo lại được 22,68 so với 22,73 trong báo cáo trước).
  +7 vượt mức nhiễu, nhưng cần số Kaggle 1000 file để chắc.
- Chưa làm (hết giờ): đo `a8`, `a12`, `lon+mbr` chạy một mình; thử thêm thứ tự khác của `pf_G` (vd. bỏ `xao1`, đưa `m_dai` lên trước `mbr`).

## Các quyết định cần team chốt

Gợi ý ghi vào bảng "Quyết định của team" sau khi có số Kaggle:
1. **Giữ `pf_G` làm mặc định?** Đã đặt mặc định vì đạt điều kiện.
   Các lựa chọn:
   - (a) `pf_G`, `goc` đầu, an toàn: 22,85.
   - (b) `pf_M`, mọi cấu hình góc MBR: 22,82, nhưng stress s09 kém 1 bộ.
   - (c) Danh mục cũ (`PORTFOLIO_GOC`): 22,68.
2. **`--gls-share` theo số Kaggle** của `iu-angles-run` và `iu-angles-g0`. Trên 40 file: 0,4 → 22,85, 0 → 22,82 (trong mức nhiễu).
3. **Có nên đổi cả pha GLS sang góc MBR** khi bố cục thắng là `goc` không? Chưa thử: GLS hiện chọn góc trong bộ hình của bố cục thắng.

`| 11/12/2026 | Portfolio mặc định thêm góc xoay MBR (goc, mbr, m_dai, m_buoc6, khongcap, dai, buoc6, cocap, xao1) | 40 file: 22,68 → 22,85, 0 lỗi, stress không kém | |`

## Gợi ý cho `PROGRESS.md` và `AI_USAGE.md` (người dùng tự dán)

- **`AI_USAGE.md`:**
  - `| 11/12/2026 | src/placer.py (angle_set, tập góc cho BlfConfig, dựng hình lười theo tập góc, cấu hình m_*/g4, PORTFOLIO mới) | Claude Code trên cloud | Sinh toàn bộ | Thêm góc xoay lẻ (MBR, 45°, 30°, goc+mbr) làm cấu hình portfolio; đặt mặc định mới | |`
  - `| 11/12/2026 | tests/test_portfolio_bounds.py (TestAngles), results/angles_report.md, scripts/kaggle/queue.txt | Claude Code trên cloud | Sinh toàn bộ | Test tập góc, báo cáo A4, thêm 2 kernel Kaggle | |`
- **`PROGRESS.md`:**
  - Bảng công việc: việc "A4 — góc xoay lẻ / portfolio góc" ⬜ → ✅. Riêng phần benchmark Kaggle 1000 file để 🟡 đến khi có kết quả `iu-angles-run`.
  - Kết quả benchmark (thêm dòng):
    - `| 11/12/2026 | cloud-angles mặc định cũ --portfolio on --ml-oof (đo lại, cloud 4 CPU, 3 luồng) | 40 | 22,68 | 76,7 % | 96,1 s | 0 |`
    - `| 11/12/2026 | cloud-angles --portfolio on --ml-oof (mặc định mới pf_G, góc MBR) | 40 | 22,85 | 77,4 % | 95,7 s | 0 |`
  - Nhật ký hằng ngày: `Đã làm: thêm tập góc xoay (mbr, a8, goc+mbr, a12, lon+mbr) cho portfolio; góc MBR cho +7 bộ/40 file, đặt làm mặc định; đẩy 2 kernel Kaggle. Vướng: góc 8–12 hướng đắt gấp 2–3 lần mà không lợi; s11 nhiễu GLS. Ngày mai: đọc kết quả iu-angles-run / iu-angles-g0, chốt --gls-share, thử GLS với góc MBR.`

## Lệnh chạy lại

```bash
uv run python scripts/benchmark.py --list results/eval_files.txt --time 105 --jobs 3 \
  --solver-args="--portfolio on --ml-oof --verbose" --out results/eval40_ang_pf_G.csv          # mặc định mới
uv run python scripts/benchmark.py --list results/eval_files.txt --time 105 --jobs 3 \
  --solver-args="--portfolio on --portfolio-set =xk_mbr --ml-oof --verbose" --out results/eval40_ang_alone_mbr.csv
uv run python scripts/benchmark.py --data tests/stress --files 100 --time 105 --jobs 3 \
  --solver-args="--portfolio on --ml-oof" --out results/stress_ang_pfG.csv
uv run python scripts/portfolio_compare.py results/eval40_ang_base.csv results/eval40_ang_pf_G.csv results/angles_logs/pf_G
```
