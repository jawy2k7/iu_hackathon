TRẠNG THÁI: ĐANG LÀM

# Thử lại không lặp (`--retry moi`) — báo cáo lần 1 (sau Việc 1)

Nhánh `cloud-retry`, máy cloud 4 CPU, `--jobs 3`, `--time 105`, val100. Thu dữ liệu A2 (Việc 3) và B2 đang chạy nền; phần đó ghi ở báo cáo lần cuối.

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
| Stress 14 đề (B1) | | | | | 0 | 95,6 s |

![so sánh B0 và B1](fig/val100_retry_B1.png)

Vượt ngưỡng +4 bộ/100 đề (nhiễu ~4 bộ ở 100 đề). → thêm `iu-retry-moi` vào `scripts/kaggle/queue.txt`. Quyết định `iu-retry-moi-noml` chờ B2.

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

## Còn thiếu
B2 (đo lại AI vai trò 1), thu dữ liệu A2 300 đề + thống kê tín hiệu, hình so sánh 3 bản.
