# Báo cáo AI (Phase 5)

**Kết luận ngắn:** AI giữ nguyên n trên tập val (−0.03%) và đạt n tốt nhất nhanh hơn ~4%, nhưng làm **giảm 7.9%**
trên tập ngoài phân phối (synth). Vì vậy `--ai` **mặc định tắt**. Mô hình, dữ liệu và cách đo được giữ lại để đội
cải tiến khi có nhãn teacher dài hơn.

## 1. AI làm gì
| Mô hình | Đầu vào | Đầu ra | Dùng ở đâu |
|---|---|---|---|
| M1 | 26 đặc trưng hình học tính bằng Rust (`nest features`) | phân vị 20% của r = n_best / n_UB (LightGBM, hồi quy phân vị) | điểm bắt đầu của job "leo" chính (thay cho 0.75·n_UB cố định) |
| M2 | như trên | P(đặt job lattice trước tốt hơn thứ tự mặc định) | thứ tự job trong portfolio |

Mô hình xuất sang JSON (cây quyết định), nhúng vào binary lúc biên dịch (`ai/models/*.json`, `core/src/ai.rs`):
không cần Python lúc chạy. Test `embedded_models_match_python_predictions` đảm bảo dự đoán của Rust trùng
LightGBM (sai số < 1e-9).

## 2. Dữ liệu
- Nhãn: bench cục bộ **10 s/file, 1 luồng** (`bench/results/v6_*`, `v7L_train_t10.csv`), không phải teacher
  10–20 phút như kế hoạch (teacher đầy đủ ≈ 125 giờ runner; workflow `teacher.yml` đã sẵn sàng, xem DECISIONS).
- Split: `set_000000–000799` = huấn luyện, `set_000800–000999` = val, 500 file synth = OOD. Cả M1 và M2 chỉ
  huấn luyện trên 800 file đầu; val và synth không bao giờ được dùng để fit.
- Lệnh: `python3 ai/train.py --default bench/results/v6_train_t10.csv bench/results/v6_synth_t10.csv --lattice bench/results/v7L_train_t10.csv`
  (synth trong `--default` chỉ được dùng để tính chỉ số OOD, hàm `split_of` loại nó khỏi tập fit).
  Chỉ số đầy đủ: `ai/data/train_metrics.json`.

## 3. Chất lượng mô hình (offline)
| M1 | Pinball loss mô hình | hằng số phân vị train | hằng số 0.75 | Độ phủ (dự đoán ≤ thực) | Sai số điểm bắt đầu (bộ) mô hình / 0.75 |
|---|---|---|---|---|---|
| val (200) | **0.0076** | 0.0113 | 0.0124 | 73.5% | **0.84** / 1.65 |
| OOD synth (493) | 0.0993 | 0.0954 | **0.0907** | 43.2% | 5.96 / 6.38 |

Đặc trưng quan trọng nhất (gain): util_needed_ub, convexity_wmean, verts_mean, bbox_fill_wmean, perim_area_ratio, area_cv.

M2: nhãn dương (lattice-first hơn hẳn) chỉ 32/800 file, âm hẳn 42/800, còn lại bằng nhau. Trên val, M2 chọn
"không bao giờ lattice-first" (độ chính xác 96.5% = bằng đoán đa số) ⇒ không có tác dụng. Hai thứ tự cho Σn gần
như bằng nhau trên train (17.808 vs 17.795).

## 4. Đánh giá trong solver (`--ai on` vs `--ai off`, cùng binary v8, 10 s/file, 1 luồng)
Lệnh: `python3 bench/run.py --set bench/val200.txt --time 10 --extra "--threads 1 --ai on|off"` (tương tự `--set synth`),
rồi `python3 ai/report.py --pair val … --pair ood …`.

| Tập | File | valid off/on | Σn off | Σn on | Δn | Δn % | file on>off | file on<off | t_best TB off → on (s) | t_best TB cùng n off → on (s) |
|---|---|---|---|---|---|---|---|---|---|---|
| val | 200 | 200/200 | 3547 | 3546 | -1 | -0.03% | 4 | 5 | 3.65 → 3.49 | 3.48 → 3.35 (191 file) |
| ood | 500 | 500/500 | 10962 | 10093 | -869 | -7.93% | 10 | 52 | 2.75 → 2.60 | 2.16 → 2.17 (438 file) |

OOD theo nhóm (Σn off → on): rect 1587 → 1588, trapezoid 1708 → 1638, circle 1780 → 1779, circle_mix 1134 → 946,
ltu 605 → 604, star 584 → 578, poly256 1130 → 1018, many_types 682 → 506, huge 71 → 71, train_mix 1681 → 1365.

**Tự kiểm Phase 5:** `--ai on` trên val giảm 0.03% (ngưỡng 0.5%) ✓.

## 5. Vì sao AI không giúp, và nên làm gì tiếp
- Trên dữ liệu giống train, điểm bắt đầu cố định 0.75·n_UB đã gần đúng (n trung vị chỉ ~21 bộ), nên bắt đầu đúng
  hơn chỉ tiết kiệm 1–2 lần thử BLF: nhanh hơn ~4%, không thêm bộ nào.
- Ngoài phân phối, M1 dự đoán quá cao (độ phủ 43%): job chính bắt đầu ở n không đạt được, mỗi lần thử thất bại với
  2.000–3.000 mảnh rất tốn thời gian ⇒ mất bộ, nhất là train_mix, circle_mix, many_types.
- Hướng tiếp: (1) nhãn teacher dài (`teacher.yml`) và thêm synth vào tập huấn luyện; (2) dùng phân vị thấp hơn
  (α = 0.05) hoặc kẹp dự đoán ≤ 0.75 khi đặc trưng nằm ngoài miền train; (3) M2 nên học ở mức "chiến lược nào cho
  từng loại mảnh" thay vì một thứ tự job toàn cục.
