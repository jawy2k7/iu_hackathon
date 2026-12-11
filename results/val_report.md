TRẠNG THÁI: XONG

# Báo cáo kiểm định val100 + cờ --no-gls + profile BLF (nhánh `cloud-val`)

Nhánh `cloud-val` tạo từ `origin/cloud-angles` (b71e082). Máy cloud 4 CPU, Python 3.13 (uv).
Các lần đo val100 chạy từ bản code đóng băng (`git worktree` ở commit `c9010ae`), lần lượt, `--jobs 3`.

## Tóm tắt

- `--no-gls` mới cho bố cục **giống hệt** nogls của cloud-wip (so mã băm). Nhận định "`--gls-share 0` không tắt GLS" là **đúng**.
- val100: `=xk_mbr --no-gls` hơn nogls **+23 bộ / 100 file** (hơn 28, kém 6), 0 lỗi, max 96,3 s, stress 0 lỗi
  → **đã đẩy kernel `iu-mbr-nogls`** lên Kaggle (commit `6733fc4`, Actions đang chạy).
- GLS 40 %: không lợi trên máy nhanh (cw −6 so với nogls; mbr_gls ≈ mbr_nogls, +1).
- Profile: ~97 % thời gian BLF là `_mink_line` trong `_bl_scan`; **41–80 % tổng giờ là lượt BLF lặp y hệt** (chỉ k − 1 thứ tự khác nhau).

## Việc 1: cờ `--no-gls`

- `solve.py --no-gls` truyền `use_gls=False` vào `solve_layout` (cả `--portfolio on` và `off`).
- **Nhận định về GLS là ĐÚNG** (đọc `solve_layout` trong `src/placer.py`):
  - `use_gls` mặc định True; trước commit này CLI không có cờ tắt.
  - Cấu hình đầu (`k == 0`): `blf_deadline = Deadline(deadline.left() * blf_share) if use_gls else deadline`, tức 60 % giờ còn lại,
    bất kể `--gls-share`. `--gls-share` chỉ là `reserve` cho các cấu hình SAU.
  - Sau vòng lặp, `_strip_phase` (GLS) chạy với phần giờ còn lại nếu `use_gls`.
  - Hệ quả: `--portfolio-set =xk_mbr --gls-share 0` = BLF 60 % + GLS 40 % (như cloud-wip), không phải tắt GLS.
    `=goc --gls-share 0` cũng không tương đương nogls.
  - Thêm: khi `use_gls=False`, `gls_can_run()` luôn False nên vòng BLF tìm mục tiêu không dừng sau 2 lần thất bại, chạy tới hạn.
- **Kiểm chứng `--portfolio off --no-gls`:**
  - Log `--verbose` (`--time 30 --ml-oof`) trên set_000000, set_000644, set_000998: chỉ có cấu hình `[goc]`,
    BLF xen kẽ → các lượt BLF tìm mục tiêu tới `còn -0.0s`, không có dòng GLS / co dải.
  - So mã băm bố cục với cloud-wip f909181 gọi `solve_layout(use_gls=False)` (script ngoài repo), cùng `--time 40`:
    **giống hệt cả 3 file** (set_000000 28 bộ, set_000644 33, set_000998 20).
    Lưu ý: f909181 **chưa có** mô hình ML và dừng theo cận, nên phải so với `--ml off --bound-stop off`.
    Mốc Kaggle nogls 17,967 vì vậy tương đương `--portfolio off --no-gls --ml off --bound-stop off`; R1 dưới đây có `--ml-oof`.
- Đã sửa `scripts/QUY_TRINH_DO.md` (dùng `--portfolio off --no-gls`) và chú thích `iu-mbr-g0` trong `scripts/kaggle/queue.txt`
  (không đổi tham số, không xóa dòng).
- Test mới `tests/test_no_gls.py`: nghiệm hợp lệ ở khe 1,0005 với `use_gls=False` (portfolio off và `=xk_mbr`, có hình tròn),
  GLS không bị gọi (mock `_strip_phase`), và CLI truyền đúng cờ.
  `uv run --with pytest python -m pytest -q`: **68 passed, 1 skipped**.
  (`uv run pytest` gọi pytest hệ thống, ngoài venv nên lỗi `No module named 'src'`; pytest không nằm trong dependency.)

## Việc 2: val100

Lệnh (từ worktree đóng băng ở `c9010ae`, lần lượt, cùng máy):
`uv run python scripts/benchmark.py --list results/val100_files.txt --time 105 --jobs 3 --solver-args="<tham số>" --out results/val100_<tên>.csv`,
so bằng `uv run python scripts/portfolio_compare.py results/val100_nogls.csv results/val100_<tên>.csv`.

| Lần đo | Tham số | n tb | Δ so với R1 | Hơn / kém (file) | Max (s) | Lỗi |
|---|---|---|---|---|---|---|
| R1 `nogls` (mốc) | `--portfolio off --no-gls --ml-oof` | 18,24 | — | — | 95,8 | 0 |
| R2 `mbr_nogls` | `--portfolio on --portfolio-set =xk_mbr --no-gls --ml-oof` | **18,47** | **+23** | 28 / 6 | 96,3 | 0 |
| R3 `cw` (BLF 60 % + GLS) | `--portfolio off --ml-oof` | 18,18 | −6 | 6 / 12 | 95,6 | 0 |
| R4 `mbr_gls` (như iu-mbr-g0) | `--portfolio on --portfolio-set =xk_mbr --ml-oof` | 18,46 | +22 | 26 / 6 | 95,8 | 0 |

- R3: trên máy nhanh, tắt GLS vẫn lợi (cw kém nogls −6 bộ, cùng chiều với Kaggle 17,829 < 17,967). R2 so với R3: +29 (hơn 34, kém 6).
- R4: góc MBR + GLS 40 % (= kernel `iu-mbr-g0`) hơn cw +28 (hơn 31, kém 4); R2 so với R4 chỉ +1 (hơn 9, kém 8), trong mức nhiễu.
  Tức là trên máy nhanh, lợi gần như hoàn toàn đến từ góc MBR; tắt GLS chỉ thêm rất ít khi đã dùng góc MBR.
  Khi có số Kaggle: so `iu-mbr-g0` với cloud-wip 17,829 và `iu-mbr-nogls` với nogls 17,967.
- Tải máy: trong ~70 % thời gian R1, CPU thứ 4 bận việc 3 (profile) và stress; R2 thì CPU thứ 4 gần như rảnh.
  Mỗi tiến trình solver đơn luồng nên ảnh hưởng nhỏ, nhưng có thể làm R2 lợi nhẹ.
- Tham khảo: R1 trên cloud hơn kết quả Kaggle nogls trên cùng 100 file +7 bộ (hơn 7, kém 0): máy cloud nhanh hơn và R1 có ML.
- Stress 14 bộ (`results/stress_val_*.csv`, `--jobs 1`, kiểm lại bằng `src.verifier` ở khe 1,0005): **0 lỗi cả hai**.
  `mbr_nogls` max 95,8 s; `nogls` max 100,3 s (s08). Khác nhau duy nhất: s12 110 (nogls) → 109 (mbr_nogls).

### Quyết định

R2 đạt cả 4 điều kiện (Δ +23 ≥ +4, 0 lỗi, max 96,3 < 100 s, stress 0 lỗi ở 1,0005)
→ **đã thêm `iu-mbr-nogls | --portfolio on --portfolio-set =xk_mbr --no-gls --ml-oof` vào `scripts/kaggle/queue.txt` và push.**
Không đổi mặc định của solver. Lưu ý khi đọc kết quả Kaggle: mốc 17,967 là f909181 **không có ML**; R2 có `--ml-oof`,
nên một phần Δ có thể đến từ ML (trên cloud R1 có ML đã hơn mốc Kaggle +7/100 file, nhưng đó là khác máy).

## Việc 3: thời gian BLF tiêu vào đâu (`--portfolio off --no-gls --ml-oof --time 105`)

**Cách đo.** Chạy `solve.main` trong một script bọc ngoài (ngoài repo): đồng hồ quanh từng pha (`prepare`, `_blf_run` từng lượt,
`Packer.place/_scan/_compact`, `verify`, ghi file) + `cProfile` cho cả lần chạy. Một tiến trình, chạy **song song với val100 R1
(3 tiến trình)** trên máy 4 CPU, nên giây tuyệt đối hơi chậm hơn bình thường; tỉ lệ % dùng được.
Hàm Numba gọi từ Python (`_bl_scan`, `_compact`) hiện trong cProfile; các hàm Numba gọi lồng bên trong (`_line_intervals`,
`_mink_line`, `_lowest_free`, `_slide_stop`) thì không, nên đo thêm bằng một hàm Numba đếm vòng lặp, chạy lại đúng các bước X
của mỗi lần quét (`--time 40`, 3 đề).

Đề chọn: set_000376 (7 loại, 249 đỉnh, n_ub 43), set_000345 (11 loại, 374 đỉnh, n_ub 27), set_000383 (16 loại, 698 đỉnh, n_ub 8),
stress s08 (3 loại, 256 đỉnh/mảnh), stress s09 (30 loại).

### Theo pha (% của tổng thời gian chạy)

| Pha | set_000376 | set_000345 | set_000383 | s08 | s09 |
|---|---|---|---|---|---|
| khởi động (import + warmup Numba, đã có cache) | 0,5 % | 0,4 % | 0,4 % | 0,4 % | 0,4 % |
| cận đã chứng minh + nạp mô hình ML | 0,1 % | 0,1 % | 0,2 % | 0,5 % | 0,1 % |
| dựng hình (`prepare`, gồm ghép cặp 180°) | 0,6 % | 0,9 % | 1,7 % | 2,4 % | 1,1 % |
| BLF xen kẽ (2 lượt: có / không ghép cặp) | 4,2 % | 8,2 % | 14,5 % | 30,0 % | 17,8 % |
| BLF tìm mục tiêu, lượt thành công | 1,7 % | 3,0 % | 0,0 % | 11,3 % | 5,9 % |
| BLF tìm mục tiêu, lượt thất bại | **92,6 %** | **87,0 %** | **82,9 %** | 55,0 % | **74,5 %** |
| … trong đó lượt **lặp y hệt** một lượt trước (cùng mục tiêu, cùng kết quả, cùng số lần đặt) | **80,0 %** | **60,7 %** | **62,9 %** | 0 % | **40,9 %** |
| verify (khe 1,0005) + `to_placements` + ghi file | 0,3 % | 0,4 % | 0,2 % | 0,3 % | 0,1 % |
| tổng (s) | 95,3 | 95,4 | 95,2 | 101,1 | 95,4 |
| số lượt mục tiêu thành công / thất bại | 1 / 49 | 1 / 23 | 0 / 23 | 1 / 5 | 1 / 15 |

### Theo hàm nóng

| Đề | lượt BLF | lần `place` | ms / `place` | `_bl_scan`: lần / ms mỗi lần / % thời gian `place` | bước X mỗi lần quét | mảnh đã đặt tb (nq) | `_compact`: ms / % |
|---|---|---|---|---|---|---|---|
| set_000376 | 52 | 14081 | 6,7 | 44968 / 1,77 / 85 % | 13 | 163 | 0,99 / 15 % |
| set_000345 | 26 | 6750 | 13,9 | 20734 / 4,11 / 91 % | 21 | 155 | 1,21 / 9 % |
| set_000383 | 25 | 1760 | 52,7 | 4448 / 20,15 / 97 % | 69 | 55 | 1,83 / 3 % |
| s08 | 8 | 356 | 274,0 | 1242 / 73,92 / 94 % | 41 | 24 | 16,34 / 6 % |
| s09 | 18 | 6315 | 14,8 | 23012 / 3,91 / 96 % | 31 | 170 | 0,56 / 4 % |

Bên trong `_bl_scan` (đếm, `--time 40`):

| Đề | mảnh duyệt / bước X | qua lọc bbox X | cặp phần lồi / mảnh qua lọc | lần gọi `_mink_line` / bước X | ns / `_mink_line` (≈ thời gian scan ÷ số lần gọi) |
|---|---|---|---|---|---|
| set_000345 | 156 | 6,0 % | 169 | 613 | 286 |
| set_000383 | 77 | 9,4 % | 327 | 853 | 294 |
| s08 | 27 | 18,7 % | 6299 | 4752 | 338 |

- Toàn bộ phần lọc (duyệt mảnh + bbox + lọc cặp phần lồi) chạy lại riêng chỉ mất 0,6–0,9 s trên ~26 s quét, tức **~97 % thời gian
  `_bl_scan` là `_mink_line`** (`_lowest_free` sắp xếp vài chục khoảng, không đáng kể).
- Mỗi lần `place` quét ~3,2 hình (4 góc, bỏ góc đã biết không đặt được), mỗi lần quét đi 13–69 bước X (lưới 8 mm, bắt đầu từ `ptr`).
- Dựng hình, verify, ghi file, khởi động: tổng < 3 %. Không đáng tối ưu.
- **Rủi ro giờ:** s08 vượt hạn nội bộ 5,9 s (log: `còn -5.9s`, tổng 101,1 s với `--time 105`): `_bl_scan` không kiểm tra hạn,
  một lần `place` ở đề 256 đỉnh mất tới vài giây. Vẫn dưới 120 s, nhưng máy chấm chậm hơn thì biên còn mỏng.

### Ba chỗ tăng tốc đáng làm nhất (chỉ đề xuất, chưa làm)

1. **Bỏ lượt BLF lặp y hệt trong vòng tìm mục tiêu** (`blf_phase`, dòng ~986).
   Khi thất bại, thứ tự chỉ là `base_order` đổi **một** cặp kề nhau chọn ngẫu nhiên (không cộng dồn), nên chỉ có k − 1 thứ tự khác nhau;
   BLF tất định nên lượt trùng thứ tự cho đúng kết quả cũ. Đo được **41–80 % tổng giờ** là lượt lặp (set_000376: 49 lượt thất bại,
   chỉ ~7 kết quả khác nhau). Cách sửa: nhớ tập (thứ tự, mục tiêu, cặp ghép) đã chạy; trùng thì sinh thứ tự khác
   (đổi cộng dồn, đổi 2 cặp, hoặc đổi cặp ghép / bước lưới).
   *Ước lượng:* không nhanh hơn mỗi lượt, nhưng trả lại 40–80 % giờ cho các lượt mới (tương đương tăng tốc 1,7–5× số lượt có ích).
   Lợi về số bộ chưa biết, phải đo val100. *Rủi ro hình học:* không có (không đụng hình học).
2. **Cắt sớm khi quét các góc trong `Packer.place`.** Mỗi lần đặt quét mọi góc rồi chọn mép phải `x + w` nhỏ nhất.
   Truyền thêm giới hạn `x_max = best_right − w_s` vào `_bl_scan`: góc sau chỉ quét tới khi còn có thể thắng góc tốt nhất hiện có
   (giữ đúng thứ tự so khóa `(x + w, y)`, dùng so sánh chặt để hòa vẫn như cũ). Không cập nhật `ptr` khi bị cắt.
   *Ước lượng:* 1,3–2× cho `_bl_scan` (phụ thuộc số góc; ~3,2 lần quét / lần đặt). *Rủi ro hình học:* không có, bố cục giống hệt
   — kiểm được bằng so mã băm như việc 1. Cần cẩn thận để `ptr[s]` vẫn đúng (chỉ tăng khi đã quét thật).
3. **Giảm chi phí `_mink_line` (~97 % `_bl_scan`, ~290–340 ns / lần, 600–4750 lần / bước X).**
   Hướng (a): dựng sẵn (lười, có cache) tổng Minkowski của từng cặp phần lồi theo cặp (hình đã đặt, hình đang quét), tách thành
   xích trên/dưới đơn điệu theo X, rồi giao với đường X = c bằng tìm kiếm nhị phân O(log n) thay cho duyệt O(na + nb) mỗi lần.
   Hướng (b), rẻ hơn: lọc thêm cặp phần lồi bằng bbox theo Y của cả hai trước khi gọi (bỏ cặp chắc chắn cho khoảng nằm ngoài [0, ymax]).
   *Ước lượng:* (a) 2–4× cho `_bl_scan`; (b) 1,1–1,3×. *Rủi ro hình học:* (a) trung bình — thứ tự phép cộng float khác bản cũ nên
   biên khoảng cấm lệch ~1e-12 mm, phải giữ nới gap/2 với 1,001 và verifier 1,0005; bộ nhớ cache lớn ở đề 30 loại / 256 đỉnh.
   (b) thấp, nhưng phải chứng minh bbox lọc đúng cho mọi góc xoay.

Ngoài ra (không xếp hạng): chạy song song các góc trong `place` bằng `numba.prange` (bố cục giống hệt) chỉ lợi nếu máy chấm cho
nhiều lõi cho một tiến trình — chưa rõ; và thêm kiểm tra hạn bên trong `_bl_scan` để chặn vượt giờ như s08.
