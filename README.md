# Bộ dữ liệu giác sơ đồ và kế hoạch cắt, vòng chung kết IT Hackathon 2026

Mọi file đề đều theo đúng định dạng của đề chung kết: `W` (khổ vải, mm), `order` (số lượng từng cỡ), `pieces` (bộ rập).

| Thư mục | Số file | Nội dung | Dùng để |
|---|---:|---|---|
| `btc/` | 11 | File gốc của BTC, không sửa ([nguồn](https://github.com/miqua2308/dataset-FinalHackathon)) | Báo cáo kết quả chính |
| `train/` | 754 | 690 đơn sinh từ Train-v1.1 của đội, 64 biến thể của 8 mã BTC | Chỉnh tham số, huấn luyện |
| `test/` | 193 | 169 đơn khác, 24 biến thể của 3 mã BTC còn lại | Chỉ chấm, không chỉnh theo |
| `kho/` | 10 | Ca khó: số lượng lẻ, một sản phẩm, vắng cỡ, đỉnh trùng, đỉnh ngược chiều, tọa độ âm, khổ lẻ, hình lõm | Kiểm phần mềm không hỏng |

`danh_sach.csv` ghi từng file thuộc tập nào, nguồn, khổ vải, số lượng từng cỡ, số miếng mỗi bộ và số mét vải tối thiểu theo diện tích.

## Lấy về

```bash
git clone --single-branch --branch dataset-chung-ket https://github.com/jawy2k7/iu_hackathon dataset-chung-ket
```

```python
import json, glob
de = [json.load(open(f, encoding="utf-8")) for f in glob.glob("dataset-chung-ket/train/*.json")]
```

## “Train” ở đây là train cái gì

File chỉ có đề, chưa có đáp án, vì bài toán này không biết trước đáp án tốt nhất. Hai cách dùng:

1. **Chỉnh tham số của lõi giác.** Chạy trên `train/`, chọn tham số cho hiệu suất cao nhất, rồi xác nhận một lần trên `test/`.
2. **Huấn luyện mô hình đoán chiều dài sơ đồ.** Phải tự tạo nhãn trước: chọn một tỷ lệ cỡ, giác, ghi lại chiều dài.

Đừng chỉnh theo kết quả của `test/`. Đã chỉnh theo rồi thì tập này không còn cho biết phần mềm chạy tốt trên dữ liệu mới hay không.

## Cần biết khi dùng

- Rập trong 859 đơn Train-v1.1 được sinh bằng công thức, không phải rập thật của doanh nghiệp. Hiệu suất đo trên đó chỉ để so các phiên bản với nhau.
- Biến thể BTC giữ nguyên rập, chỉ đổi số lượng, khổ vải, và đôi khi bỏ một cỡ. Mã `54304`, `PPJ-QJM-002-100CT`, `V3207-BLUE` chỉ có biến thể ở `test/`.
- Đơn gốc có hơn 4 cỡ thì lấy 4 cỡ giữa và đặt tên lại thành S, M, L, XL. Chi tiết tròn được thay bằng đa giác 24 cạnh.
- 37 đơn Train-v1.1 bị loại vì có chi tiết cao hơn khổ vải, tự cắt, hoặc cố ý không giải được.
- Tạo lại: `python cong_cu/tao_du_lieu.py <don/orders của nhánh du-lieu-train-don-hang>`.

Dữ liệu và script do Claude Code (Claude Opus 5.6) tạo theo yêu cầu của đội ngày 26/12/2026.
