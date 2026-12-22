# Kết quả đo trên Train-v1.1 (đêm 22/12/2026)

Máy 4 nhân, mỗi ca một lần chạy, một seed. Số liệu từng dòng ở `so_lieu/`. 60 đơn chuẩn: 24 train, 16 val, 20 holdout
(`do_chuan.chon_don`). Holdout đã chấm **một lần** sau khi chốt cấu hình; từ nay không chỉnh gì dựa trên tập này nữa.

## 1. Độ phủ một sơ đồ nhiều size, 60 giây, 1 luồng
Lõi `nest so-do` của nhánh `ke-hoach-cat`. Cả 180 sơ đồ đều qua bộ kiểm độc lập. Bảng chỉ tính 46 đơn cắt vải chính.

| Tập | Tất cả một chiều | Mỗi bộ một chiều | Xoay tự do |
|---|---:|---:|---:|
| train (19 đơn) | 81,3% | 83,7% | 86,9% |
| val (11) | 81,2% | 84,0% | 86,9% |
| holdout (16) | 80,2% | 82,5% | 87,2% |
| **cả 46** | **80,9%** | **83,3%** | **87,0%** |

- Đạt mốc 82%: 18/46 đơn khi tất cả một chiều, 31/46 khi mỗi bộ một chiều.
- Đạt mốc 90% khi xoay tự do: chỉ 5/46 đơn.
- 14 đơn còn lại (keo, túi, vải phối) có độ phủ rất rải rác vì vài mảnh nhỏ không lấp hết được khổ vải; không gộp vào bảng.

## 2. Kế hoạch cắt cả đơn: `giac` so với `ke_hoach`
Cùng đơn, cùng rập đã bù co, cùng ràng buộc, 2 luồng, không cắt dư. Chi phí = mét vải + 8,33 m cho mỗi lần cắt. `giac` không có chế độ
xoay tự do nên các đơn đó chạy ở chế độ mỗi bộ một chiều. Số âm nghĩa là `giac` rẻ hơn. ± là sai số chuẩn.

| Tập | Số đơn cả hai cùng giải được | Chi phí của `giac` so với `ke_hoach` | Tổng vải |
|---|---:|---:|---:|
| train | 23/24 | −0,27% ± 0,47 | −0,16% ± 0,65 |
| val | 16/16 | +0,62% ± 1,28 | +0,48% ± 0,84 |
| val, tính 1 m mỗi lần cắt | 16/16 | +0,33% ± 0,78 | +0,37% ± 0,85 |
| holdout | 18/20 | −1,17% ± 0,75 | +0,54% ± 0,90 |
| **cả 60** | 57/60 | **−0,30% ± 0,47** | **+0,24% ± 0,45** |

**Về vải và chi phí, hai công cụ ngang nhau:** mọi chênh lệch đều nằm trong khoảng hai lần sai số chuẩn.

| Độ tin cậy, 60 đơn | `giac` | `ke_hoach` |
|---|---:|---:|
| Ra kế hoạch hợp lệ | 57 | 59 |
| Thời gian trung bình / lâu nhất | 48 s / 230 s | 55 s / 68 s |
| Phải giảm `ao_toi_da` thì mới chạy được | 9 | 0 |
| Số lần cắt trung bình (57 đơn chung) | 4,75 | 4,96 |

- `giac` dừng với lỗi "Sơ đồ đầu tiên không xếp vừa" khi sơ đồ thử đầu tiên dài quá bàn. Script đo tự giảm `ao_toi_da` như lời báo lỗi;
  người dùng thật sẽ phải tự làm.
- `giac` không có ngân sách thời gian cho cả đơn; `ke_hoach` có. Vì vậy hai bên không dùng đúng cùng số giây.
- `ord_001004`: cả hai đều không ra kế hoạch. Chưa kiểm tra đơn này có lời giải hay không.

## 3. Chỉnh tham số `giac` trên train
| Cấu hình | Chi phí so với `ke_hoach` | Thời gian trung bình |
|---|---:|---:|
| `giac_doc`: 2 s, lọc 1 s (ví dụ trong README) | +0,78% ± 0,54 | 33 s |
| **`giac_ky`: 8 s, lọc 2 s (được chọn)** | −0,27% ± 0,47 | 46 s |
| `giac_nhieu`: 6 s, lọc 1 s, không ước tính thông minh | −0,06% ± 0,52 | 47 s |

`giac_ky` có trung bình tốt nhất, nhưng khoảng cách với `giac_nhieu` nhỏ hơn sai số.

## 4. Khóa dữ liệu
SHA-256 của `MANIFEST.json` (seed 2026, có `--train-dir`): `e2a333d1fadb8fe0c38ed624811ffe68031034ab3bdc4bd0e4ce25c9d1d9fa9a`
