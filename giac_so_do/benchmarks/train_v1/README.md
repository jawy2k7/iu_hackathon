# Train-v1: 1.000 đơn hàng đa size để huấn luyện / hiệu chỉnh bài giác sơ đồ PPJ

## 1. "Train" ở đây nghĩa là gì
Nhánh `giac-so-do` không có mô hình học sâu cần dữ liệu; thứ nó "học" từ dữ liệu là **tham số và quyết định của solver**
(Ridge ước tính hiệu suất, chọn chế độ/ngân sách thời gian, ngưỡng chia đơn, `maxN`...). Bộ này phục vụ ba việc:
1. **Hiệu chỉnh tham số** trên tập `train`, kiểm trên `val`, chấm cuối trên `holdout` (không đụng tới khi chỉnh).
2. **Học bộ dự đoán** (ví dụ L theo số bộ, mức sụt độ phủ khi khóa góc xoay) từ đặc trưng của đơn + nhãn `labels.csv`.
3. **Kiểm độ bền**: họ `bien` cố ý có hình tròn, mảnh lõm, 256 đỉnh, 30 loại mảnh, mảnh quá to, đơn không giải được.

Các con số "82–83% khi khóa góc, ≥ 90% khi xoay tự do" của PPJ nằm trong `targets.efficiency_target` của từng đơn.

## 2. Nội dung (sinh bằng `sinh_train.py`, seed 2026, n = 1000)
| Họ | Số đơn | Nguồn rập |
|---|---:|---|
| jeans5, chinos, shorts, somi, thun_polo, hoodie, ao_khoac, vay_dam | 756 | hình sinh bằng công thức (`mau_rap.py`), giấy phép sạch |
| jeans_that | 144 | rập quần thật của đề train, phóng 4–7 size không đồng dạng (cần `--train-dir`, **không commit**) |
| bien | 100 | 10 kiểu x 10: tròn, tròn hỗn hợp, nhiều loại (22–30), 256 đỉnh, một mảnh, lõm, bộ to, không vừa khổ, mảnh siêu nhỏ, nhỏ lẻ |

Chia tập (theo họ, xoay vòng 3 train : 1 val : 1 holdout): **604 train / 201 val / 195 holdout**.
Một đơn = một nhóm vải (loại vải + màu): chỉ có ít loại mảnh (TB 7,4; thân chính, túi lót, vải phối hoặc mếch/keo), 3–7 size,
nhu cầu mỗi size theo dạng chuông, lệch, một size chiếm đa số, hoặc đơn rất nhỏ.

## 3. Định dạng một đơn (`orders/ord_NNNNNN.json`)
```jsonc
{ "schema": "order_v1", "id": "ord_000123", "family": "jeans5", "split": "train", "seed": "2026-123",
  "fabric": { "type": "denim", "group": "chinh|tui|phoi|keo", "width_W_mm": 1500, "gap_mm": 1.0,
              "wash": "khong|nhe|vua|nang|rat_nang"  // denim co tới 8% chiều dài, "shrink_pct": {"x": 3.0, "y": 2.0},   // x = chiều dài vải (trục L), y = chiều khổ (trục W)
              "pattern_includes_shrink": false,   // true: rập đã bù co, solver KHÔNG phóng thêm
              "shade_grouping": false },
  "constraints": { "rotation_mode": "per_set_one_way|all_one_way|free", "allowed_angles_deg": [0,180] /*free: null*/,
                   "max_length_mm": 8000, "max_sets_per_marker": 6 /*null = không giới hạn*/, "max_layers": 50,
                   "layer_step": 1, "end_loss_mm": 40, "time_limit_s": 300 },
  "targets": { "efficiency_target": 0.82, "total_sets": 640,
               "area_lower_bound_length_mm": 123456.7, "fabric_length_at_target_mm": 150556.0 },
  "sizes": [ { "name": "32", "demand": 120, "area_per_set_mm2": 1.2e6, "n_types": 8, "n_pieces": 19,
               "pieces": [ {"id": "truoc_L", "quantity": 1, "vertices": [[x, y], ...]}, {"id": "nut", "quantity": 4, "radius": 12} ] } ] }
```
- `pieces` đúng định dạng đề thi (đa giác ngược chiều kim đồng hồ, tối đa 6 chữ số thập phân, hình tròn dùng `radius`), nên mỗi size là một
  đề hợp lệ sau `xuat_de_thi.py`. Mảnh trái/phải là hai loại riêng (`truoc_L`, `truoc_R`), đúng quy ước "không bao giờ phải lật".
- `rotation_mode` tương ứng 3 chế độ của phần mềm công ty: *mỗi bộ một chiều* (hai bộ đối chiều nhau), *tất cả một chiều*, *xoay tự do*.
  Theo trao đổi 22/12, hai chế độ đầu chỉ cho góc 0°/180°.
- Co vải: `rập thành phẩm x 1/(1 − co)` theo từng trục, chỉ áp khi `pattern_includes_shrink = false`.
- Cận dưới theo diện tích: `Σ demand x diện tích bộ / W`. `fabric_length_at_target_mm` là chiều dài vải nếu đạt đúng mục tiêu phủ.
- Đơn họ `bien` kiểu `khong_vua` có `meta.du_kien_khong_giai_duoc = true` (solver phải báo n = 0 chứ không được treo).

## 4. Công cụ
| Lệnh (trong `giac_so_do/`) | Việc |
|---|---|
| `python -m benchmarks.train_v1.sinh_train --ra ket_qua/train_v1 --n 1000 --seed 2026 [--train-dir .../train]` | sinh lại đúng từng byte (SHA-256 trong `MANIFEST.json`) |
| `python -m benchmarks.train_v1.kiem_train ket_qua/train_v1 --thong-ke ket_qua/train_v1/THONG_KE.md` | kiểm mọi size bằng `src.verifier.check_input` + schema + SHA-256 |
| `python -m benchmarks.train_v1.xuat_de_thi ket_qua/train_v1 --ra de_thi --tap train --k 4` | tách thành đề cuộc thi một size để chạy `nest`/`solve.py` |
| `python -m benchmarks.train_v1.nhan_nest ket_qua/train_v1 --ra .../labels.csv --giay 6 --so-don 300` | chạy `nest` lấy nhãn: L và độ phủ đúng chế độ xoay và xoay tự do |
| `python -m unittest tests.test_train_v1` | kiểm thử bộ sinh |

## 5. Giới hạn đã biết (đọc trước khi tin số liệu)
- Rập **không phải rập thật của PPJ**: hình sinh bằng công thức nên độ khít của chúng khác rập công ty. Số độ phủ trên bộ này dùng để
  *so sánh các cấu hình solver với nhau*, không phải để dự đoán con số 82%/90% ngoài thực tế. Khi có rập mẫu của PPJ, thêm họ mới vào cùng schema.
- Kích thước size, mức co, số lớp, khổ vải là giá trị hợp lý tham khảo công khai (xem `plan/YEU_CAU_PPJ_...md`), chưa được PPJ xác nhận.
- `nest` chưa có chế độ "mỗi bộ một chiều" thật (cả bộ cùng 0° hoặc cùng 180°); nhãn `per_set_one_way` trong `labels.csv` dùng `--grain`
  (từng mảnh 0/180) nên là cận trên lạc quan. Cột `co_nest` ghi cờ đã dùng.
- Nhãn mới chỉ chạy 6 giây một ca, k ≤ 4 bộ: đủ để so sánh, chưa phải kết quả tốt nhất có thể.
- `jeans_that` bắt nguồn từ dữ liệu đề train của BTC: giữ ngoài repo công khai.
