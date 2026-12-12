# Tổng quan dự án và số liệu đo (cập nhật 12/12/2026)

Thư mục này giúp cả nhóm nắm tình hình dự án và tự phân tích số liệu, nhất là cho hai bài mở rộng (MR1: nhiều tấm vải, MR2: khổ cố định, chiều dài tự do).
Ở đây không có code solver. Code nằm ở các nhánh `cloud-*` (xem `TONG_QUAN.md`, mục 3).
Ở đây cũng không có dữ liệu đề gốc: 1000 đề nằm ở `../ITHackathon/train` trên máy mỗi người và không được commit.

**Đọc trước `TONG_QUAN.md`.** File đó cho biết bài toán, cách solver chạy, bản nào tốt nhất, vì sao, và việc tiếp theo.

## Có gì trong thư mục

| File | Nội dung |
|---|---|
| `TONG_QUAN.md` | Tổng quan dự án, bảng kết quả, vấn đề đang gặp, việc tiếp theo |
| `EDA.md`, `eda/*.png` | Phân tích bộ đề: đề khó hay dễ do đâu, góc MBR lợi ở đâu, thời gian đi đâu |
| `eda/data/master.csv` | Mỗi dòng là một đề (1000 dòng). Gồm đặc trưng hình học, cận trên `n_ub`, đề có thuộc `eval40`/`val100` không, và số bộ của từng phiên bản (cột `n_k_*`: Kaggle, `n_c_*`: cloud) |
| `eda/data/pieces.csv.gz` | Mỗi dòng là một loại mảnh: số lượng mỗi bộ, diện tích, số đỉnh, độ lồi, kích thước MBR, góc lệch trục. Chỉ có chỉ số thống kê, không có tọa độ đỉnh |
| `eda/data/ml_oof.csv` | Số bộ LightGBM dự đoán (`n_hat`), đánh giá out-of-fold |
| `eda/scripts/` | Script dựng dữ liệu và vẽ hình. Đường dẫn đang viết cứng theo máy cũ: sửa các biến `DATA`, `OUT`, `KQ` trước khi chạy |
| `kaggle_kq/<kernel>/result.csv` | Kết quả từng đề của một lượt Kaggle (1000 đề, 105 s mỗi đề, 4 tiến trình song song) |
| `kaggle_kq/<kernel>/result.tsv`, `bench.log`, `<kernel>.log` | Cùng kết quả ở dạng TSV, log benchmark và log kernel |
| `kaggle_kq/*.png` | Các hình dùng trong `TONG_QUAN.md`: số liệu và sơ đồ xếp thật |
| `kaggle_kq/so_sanh.py` | So từng đề giữa các kernel. File v1 nó cần nằm ở `results/kaggle_v1_1000x105s.tsv` trên nhánh `cloud-wip` |

**Các cột của `result.csv`:**

| Cột | Nghĩa |
|---|---|
| `file` | Tên đề, ví dụ `set_000000` |
| `n_ub` | Cận trên diện tích (có tính khe) |
| `time_s` | Thời gian chạy (giây) |
| `n` | Số bộ đủ đã xếp |
| `valid` | Qua verifier |
| `utilization` | n·A_bộ / (L·W) |
| `WA` | Vải thừa L·W − n·A_bộ (mm²) |
| `error` | Lỗi (trống nếu không lỗi) |

## Các lượt Kaggle (1000 đề, mọi lượt 0 lỗi)

| Kernel | Phiên bản | Bộ/đề | Đề chậm nhất |
|---|---|---|---|
| `iu-mbr-m6` | như `iu-mbr-moi`, thêm nước thử lại M6 (đổi tập góc gốc ↔ MBR cho loại mảnh hỏng): cùng cờ, nhánh `cloud-retry-ai` | **18,274** (tốt nhất) | 97,8 s |
| `iu-mbr-moi` | góc MBR, tắt GLS, thử lại không lặp: `--portfolio on --portfolio-set =xk_mbr --no-gls --retry moi --ml-oof` (nhánh `cloud-retry`) | 18,188 | 100,7 s |
| `iu-mbr-nogls` | góc MBR, tắt GLS: `--portfolio on --portfolio-set =xk_mbr --no-gls --ml-oof` | 18,157 | 99,3 s |
| `iu-angles-g0` | danh mục 9 cấu hình góc MBR: `--portfolio on --gls-share 0 --ml-oof` | 18,157 | 102,2 s |
| `iu-retry-moi` | nogls + thử lại không lặp: `--portfolio off --no-gls --retry moi --ml-oof` | 18,022 | 101,0 s |
| `iu-mbr-g0` | một cấu hình góc MBR, BLF 60 % + GLS 40 %: `--portfolio on --portfolio-set =xk_mbr --gls-share 0 --ml-oof` | 18,017 | 100,7 s |
| `iu-port-nogls` | **nogls (mốc so)**: BLF một cấu hình, không GLS | 17,967 | 98,9 s |
| `iu-pf-g0` | danh mục cũ: `--portfolio on --gls-share 0 --ml-oof` | 17,959 | 101,6 s |
| `iu-angles-run` | danh mục góc MBR + GLS: `--portfolio on --ml-oof` | 17,895 | 101,0 s |
| `iu-nesting-bench-portfolio-run` | danh mục cũ + GLS: `--portfolio on --ml-oof` | 17,880 | 101,0 s |
| `iu-nesting-bench-lgbm-run` | cloud-wip + LightGBM | 17,836 | 102,9 s |
| `iu-nesting-bench-cloudwip-run` | cloud-wip (v2): BLF 60 % + GLS | 17,829 | 106,7 s |
| `iu-port-tile03` | thêm pha lặp khối | 17,814 | 100,5 s |
| `iu-port-nopairs` | bỏ ghép cặp 180° | 17,601 | 99,3 s |
| `iu-port-step4` | bước quét 4 mm | 17,371 | 105,4 s |
| `iu-ci-test` | thử GitHub Actions, chỉ 4 đề | — | — |

Mọi kernel trên đo khi **chưa** giới hạn góc MBR ≤ 8° (ràng buộc team chốt 12/12).
Đang chạy, nhánh `phuong-an-moi`, dự kiến xong khoảng 00:30 ngày 13/12: `iu-mbrmoi8`, `iu-mbrmoi8-sua25`, `iu-mbrmoi8-gan25`, `iu-mbrmoi-tatca` (xem `TONG_QUAN.md`, mục 6).

`eda/data/master.csv` chưa có cột cho `iu-mbr-nogls`, `iu-mbr-moi`, `iu-mbr-m6`, `iu-retry-moi`, `iu-mbr-g0`: ghép từ `kaggle_kq/<kernel>/result.csv` theo cột `file`.

## Lưu ý khi so sánh

- So từng đề giữa hai phiên bản chạy trên **cùng loại máy**. Máy Kaggle chậm hơn cloud, cùng code được ít hơn 0,2–0,4 bộ/đề.
- Nhiễu giữa hai lần chạy khoảng ±4 bộ trên 100 đề. Ngưỡng đổi mặc định trên Kaggle 1000 đề: hơn mốc ít nhất +0,03 bộ/đề, vẫn dương trên 860 đề "sạch", 0 lỗi, đề chậm nhất ≤ 105 s (`TONG_QUAN.md`, mục 9).
- 40 đề `eval40` đã dùng để chọn cấu hình, nên mức lợi đo trên đó bị thổi phồng. Muốn kiểm định thì dùng `val100` hoặc cả 1000 đề.
