# Train-v1.1: 1.040 đơn hàng nhiều size để hiệu chỉnh công cụ giác sơ đồ và kế hoạch cắt

## 1. "Train" ở đây nghĩa là gì
Công cụ của đội không có mạng học sâu cần dữ liệu. Thứ được chỉnh từ dữ liệu là **tham số và quyết định của công cụ**: thời gian xếp mỗi
sơ đồ, cách ước tính hiệu suất, chọn nhánh nào làm nền. Cách dùng ba tập:
- `train` (628 đơn): thử và chỉnh thoải mái.
- `val` (209): xác nhận lựa chọn đã chỉnh trên `train`.
- `holdout` (203): chỉ chấm một lần ở cuối. Đã xem kết quả holdout rồi mà còn chỉnh tiếp thì tập này mất giá trị.

## 2. Nội dung (seed 2026)
| Nhóm | Số đơn | Nguồn rập |
|---|---:|---|
| 8 họ sản phẩm (jeans, chinos, short, sơ mi, thun/polo, hoodie, áo khoác, váy) | 756 | sinh bằng công thức (`mau_rap.py`) |
| Bổ sung: khổ hẹp 1.300–1.400 mm | 20 | như trên |
| Bổ sung: cắt chung hai mức wash (`"32|nhe"`, `"32|nang"`) | 20 | như trên |
| `jeans_that` | 144 | rập đề train, nhảy size không đồng dạng; cần `--train-dir`, **không commit** |
| `bien` (10 kiểu x 10) | 100 | hình tròn, lõm, 256 đỉnh, 30 loại mảnh, mảnh rất to, đơn không giải được... |

Một đơn là một nhóm vải: vải chính, túi lót, vải phối hoặc keo. Nhu cầu từng size có dạng chuông, lệch, dồn một size, hoặc rất nhỏ.

**Không rò rỉ giữa các tập** (`kiem_train.py` kiểm): mỗi rập thật chỉ dùng cho một đơn, 200 đề `giu_rieng` trong
`solver_cpp/tools/mr2_split.json` chỉ có thể nằm ở holdout, và mỗi kiểu `bien` có mặt ở cả ba tập (6/2/2).

**Có sẵn trong repo:** thư mục `don/` chứa 896 đơn dùng được ngay (`don/orders/*.json`, `don/splits.csv`, `don/MANIFEST.json`), thay cho 30 đơn
mẫu trước đây. 144 đơn `jeans_that` không nằm trong repo vì dựng từ đề train; muốn có đủ 1.040 đơn thì chạy lệnh sinh ở mục 4.

## 3. Định dạng `orders/ord_NNNNNN.json`
```jsonc
{ "id": "ord_000123", "family": "jeans5", "split": "train",
  "fabric": { "type": "denim", "group": "chinh|tui|phoi|keo", "width_W_mm": 1500, "gap_mm": 1.0, "wash": "nang",
              "shrink_pct": {"x": 6.5, "y": 3.0},        // đơn trộn wash: null, xem từng size
              "pattern_includes_shrink": false },        // true: rập đã bù co, không phóng thêm
  "constraints": { "rotation_mode": "per_set_one_way|all_one_way|free", "allowed_angles_deg": [0, 180],
                   "max_length_mm": 8000, "max_sets_per_marker": 6,   // null = không giới hạn
                   "max_layers": 50, "layer_step": 1, "end_loss_mm": 40, "time_limit_s": 300 },
  "targets": { "efficiency_target": 0.82, "total_sets": 640, "area_lower_bound_length_mm": 0, "fabric_length_at_target_mm": 0 },
  "sizes": [ { "name": "32", "demand": 120, "wash": "nang", "shrink_pct": {"x": 6.5, "y": 3.0},
               "pieces": [ {"id": "truoc_L", "quantity": 1, "vertices": [[0, 0]]}, {"id": "nut", "quantity": 4, "radius": 12} ] } ] }
```
- **Trục x là chiều dài vải và là canh sợi**, y là chiều khổ. Thân, ống, tay nằm dọc theo x.
- `pieces` là rập thành phẩm. Rập để cắt lấy bằng `sinh_train.rap_cat(don, size)`: phóng `1/(1 − co)` theo từng trục, đúng một lần.
- `area_lower_bound_length_mm` tính trên rập đã bù co. Độ phủ thật không bao giờ đạt 100% nên đây chỉ là cận dưới.
- `demand` luôn là bội của `layer_step`.

## 4. Lệnh (trong `giac_so_do/`)
| Lệnh | Việc |
|---|---|
| `python -m benchmarks.train_v1.sinh_train --ra DU_LIEU [--train-dir .../train]` | sinh lại đúng từng byte |
| `python -m benchmarks.train_v1.kiem_train DU_LIEU` | kiểm mọi size, rập gốc lẫn rập đã bù co, và cách chia tập |
| `python -m benchmarks.train_v1.xuat_de_thi DU_LIEU --ra de_thi --tap train --k 4` | tách thành đề một size cho `nest` / `solve.py` |
| `python -m benchmarks.train_v1.do_chuan DU_LIEU --repo-khc ... --ra sodo.csv` | bộ đo chuẩn 60 đơn, sơ đồ nhiều size, 3 chế độ xoay |
| `python -m benchmarks.train_v1.so_hai_nhanh DU_LIEU --repo-khc ... --ra kehoach.csv` | so `giac` với `ke_hoach` trên cả đơn |
| `python -m unittest tests.test_train_v1` | kiểm thử |

Kết quả đo nằm ở [KET_QUA.md](KET_QUA.md).

## 5. Giới hạn
- Rập sinh bằng công thức **không phải rập của một doanh nghiệp nào**. Số độ phủ dùng để so các công cụ với nhau, không dùng để hứa con số
  ngoài xưởng. Có rập thật thì thêm vào cùng định dạng.
- Mức co, số lớp, khổ vải và mục tiêu 82% / 90% là giá trị giả định của đội.
- Ở chế độ `free`, mảnh xoay góc bất kỳ mà vải co khác nhau hai chiều thì bù co trước khi xoay chỉ là gần đúng.
- v1.1 thay hẳn v1.0: bản cũ đặt thân và ống vuông góc với canh sợi, và để lọt rập giữa các tập. Đừng dùng số đo của bản cũ.
