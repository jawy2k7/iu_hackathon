TRẠNG THÁI: XONG

# Thử lại không lặp (`--retry moi`) và dữ liệu cho A2

Nhánh `cloud-retry`, máy cloud 4 CPU, `--jobs 3`, `--time 105`, val100. 

## Thiết kế
- `src/retry.py`: trạng thái = (thứ tự loại, bật/tắt cặp ghép theo loại). Nước đi: M1 đưa loại hỏng đầu tiên lên đầu; M2 đổi loại hỏng với loại đứng trước; M3 đổi hai loại kề nhau (ngẫu nhiên); M4 bật/tắt cặp 180° của loại hỏng; M5 đổi hai loại có diện tích gần nhau nhất.
- Chính sách không AI (`moi`): thử M1 → M2 → M4 → M3, lấy nước đầu tiên cho trạng thái chưa thử. Nước đi cộng dồn từ trạng thái vừa hỏng; đổi mục tiêu thì về trạng thái gốc. Hết trạng thái mới ở một mục tiêu: nếu mục tiêu > best+1 thì hạ theo nhị phân, nếu đã sát best+1 thì dừng sớm.
- `khampha`: chọn đều ngẫu nhiên giữa các loại nước đi còn dùng được (thu dữ liệu). `cu` giữ đúng hành vi cũ: so mã băm 3 đề (set_000010/058/066), kể cả khi bật `--trial-log`, bố cục giống hệt.
- Test: `tests/test_retry.py` (không lặp trạng thái, nghiệm hợp lệ ở khe 1,0005).

## Kết quả (val100, cùng máy, chạy lần lượt)
| Lần | Tham số | n tb | Δ so B0 | hơn/kém | lỗi | max |
|---|---|---|---|---|---|---|
| B0 | `--portfolio off --no-gls --ml-oof` | 18,240 | — | — | 0 | 96,0 s |
| B1 | `+ --retry moi` | 18,350 | **+11** (+0,11/đề) | 13 / 3 | 0 | 96,0 s |
| B2 | `--retry moi --ml off` | 18,350 | +11 so B0; **0 so B1** (5 hơn / 5 kém) | 0 | 96,1 s |
| Stress 14 đề (B1) | | | | | 0 | 95,6 s |

![so sánh B0, B1, B2](fig/val100_retry.png)

Vượt ngưỡng +4 bộ/100 đề (nhiễu ~4 bộ ở 100 đề). → thêm `iu-retry-moi` vào `scripts/kaggle/queue.txt`. B1 = B2 (Δ 0, ngưỡng +2): **AI vai trò 1 (LightGBM dự đoán số bộ) không thêm gì trên nền mới**; không thêm `iu-retry-moi-noml`. Sửa lượt lặp đã lấy hết phần lợi mà ML từng mang lại (lgbm_report: +0,03 bộ/đề, trong nhiễu).

## Thống kê lượt thử (val100, `results/trial_stats/compare_table.md`)
| | B0 (cũ) | B1 (moi) |
|---|---|---|
| lượt thử / đề | 39,8 | 39,6 |
| lượt hỏng / đề | 39,0 | 38,6 |
| trạng thái khác nhau / đề | 12,1 | 39,6 |
| lượt lặp / đề | 27,8 | 0,0 |
| % thời gian chạy của lượt hỏng | 89,0 | 88,8 |
| % thời gian chạy của lượt lặp | 59,1 | 0,0 |

![lượt thử](fig/retry_trials_B0_B1.png)

B1 hết lượt lặp (cũ: 70 % lượt chạy lại trạng thái đã thử), số lượt giữ nguyên nên thời gian lặp được chuyển sang trạng thái mới. Lượt hỏng vẫn chiếm ~89 % thời gian: hầu hết lượt đều hỏng, vì vậy chọn nước đi tốt (AI, A2) mới là chỗ còn lợi.

## Dữ liệu cho A2 (Việc 3)
- Đường dẫn: `results/retry_data/trials.csv.gz` (0,29 MB); CSV chạy: `results/retry_data/collect.csv` (300 đề, n tb 18,17, 0 lỗi, max 96,5 s); danh sách đề `results/retry_data/files300.txt` (không thuộc val100, 60 đề mỗi fold). Cách chạy: `--portfolio off --no-gls --retry khampha --ml-oof --time 105 --jobs 3`.
- **11.806 mẫu** (mỗi dòng một lượt tìm mục tiêu), 300 đề, thành công chung 2,7 %; 11.161 mẫu là lượt thử lại (có kết quả lượt trước ở cùng mục tiêu).
- Cột: `file, fold, cfg, attempt, target, lvl, n_ub, n_types, order, pairs` (trạng thái trước nước đi: thứ tự loại, cặp ghép bật theo loại), `first` (1 = lượt đầu ở mục tiêu), `prev_n_sets, prev_placed_frac, prev_fail_type, prev_fail_pos, prev_fail_placed, prev_fail_need` (kết quả lượt trước), `n_tried, time_left_frac`, `move, move_param` (nước đi đã chọn), nhãn: `success, n_sets, placed_frac, secs`. Nối đặc trưng tĩnh của đề (`src/features.py`) theo `file`; CV theo cột `fold`.
- Log thô từng đề (`results/retry_data/*.jsonl`) không commit; tạo lại bằng `python scripts/retry_stats.py collect`.

Tỉ lệ thành công theo nước đi (chỉ lượt thử lại):

| nước đi | số mẫu | thành công | tỉ lệ |
|---|---|---|---|
| M1 (loại hỏng lên đầu) | 1824 | 33 | 1,81 % |
| M2 | 2607 | 19 | 0,73 % |
| M3 | 3209 | 17 | 0,53 % |
| M4 | 1514 | 8 | 0,53 % |
| M5 | 2007 | 2 | 0,10 % |
| mọi nước | 11161 | 79 | 0,71 % |

![tín hiệu dữ liệu](fig/retry_signal.png)

**Có tín hiệu:** M1 cao gấp ~2,5 lần mức chung và gấp ~18 lần M5. Chú ý: nước nào khả dụng phụ thuộc trạng thái (M1/M2 cần loại hỏng không đứng đầu; M5 thường còn lại ở cuối), nên bảng có nhiễu do chọn mẫu, A2 cần mô hình điều kiện theo trạng thái chứ không chỉ đếm theo nước đi. Tỉ lệ thành công thấp (0,7 %) nên nhãn rất mất cân bằng.
Chính sách không AI hiện thử M1 trước nên đã nằm đúng chỗ tốt nhất theo bảng này; phần AI phải thắng được B1 (+11 so B0 trên val100).

## Quyết định đẩy Kaggle
- `iu-retry-moi | --portfolio off --no-gls --retry moi --ml-oof`: **đã thêm** (B1 − B0 = +11 ≥ +4, 0 lỗi, max 96 s, stress 0 lỗi).
- `iu-retry-moi-noml`: **không thêm** (B1 − B2 = 0 < +2).
- Mặc định của solver vẫn là `--retry cu`; chỉ đổi mặc định sau khi có số Kaggle 1000 đề (QUY_TRINH_DO.md bước 2).
