# Bộ 1.000 đơn cỡ xưởng

Dùng để đo chi phí `ke_hoach` (mét vải + 8,333 m mỗi lần cắt) trên đơn lớn. Chia **600 train / 200 val / 200 holdout**.
Chỉ chỉnh trên `train`.

> Các mức số lượng, bàn, lớp, khổ vải là **tham khảo từ tài liệu công khai** cộng với giả định của đội. Đây **không phải số của
> một doanh nghiệp nào**, và rập sinh bằng công thức cũng không phải rập của ai.

## Lệnh (chạy ở gốc repo, `$P` là Python có ortools)
Cần thư mục `giac_so_do` của nhánh `so-hai-ban` (chỉ đọc, đã thử ở commit `2fc3d77`) và bộ Train-v1.1 đủ 1.040 đơn
(có rập `jeans_that`, sinh bằng `sinh_train --train-dir`).

```bash
$P benchmarks/don_xuong/sinh_don.py --repo-do ../giac_so_do --v11 /tmp/s/dl --ra /tmp/s/xuong      # khoảng 15 giây
$P benchmarks/don_xuong/kiem_don.py /tmp/s/xuong --v11 /tmp/s/dl --giai 10                          # khoảng 3 phút
$P scripts/do_don_lon.py /tmp/s/xuong --don-xuong --ra kq.csv --tap train --moi-buoc 20 --bien '{"moi": {"giay": 60}}'
cmp /tmp/s/xuong/MANIFEST.json benchmarks/don_xuong/MANIFEST.json                                   # giống từng byte
```

Hạt giống mặc định 2027. **Không commit các file JSON đơn**: 120 đơn dựng từ rập đề train. Repo chỉ giữ code,
`MANIFEST.json` (sha256 từng đơn) và `splits.csv`.

## Nguồn rập
| Nguồn | Số đơn | Ghi chú |
|---|---:|---|
| Sinh mới bằng `mau_rap` (8 họ sản phẩm), hạt giống riêng | 880 | mỗi đơn một bộ rập riêng |
| Mượn rập `jeans_that` của v1.1 | 120 | train 72, val 24, holdout 24; giữ đúng tập của đơn gốc, mỗi đơn gốc dùng một lần |

Jeans là nhóm lớn nhất: 230 đơn `jeans5` + 120 `jeans_that`. Không mảnh rập nào xuất hiện ở hai tập (`kiem_don.py` kiểm).
Không có `--v11` thì 120 đơn mượn thay bằng `jeans5` sinh mới (ra bộ khác, không khớp MANIFEST).

## Phân bố
| Mục | Mức đặt |
|---|---|
| Số cái mỗi đơn (một mẫu, một màu) | 90%: 300–6.000 (đều theo log); 5%: 60–300; 5%: 6.000–12.000 |
| Số cỡ | 4–9 (hay gặp nhất 5–7); 15 đơn 12 cỡ. Đơn mượn jeans giữ 4–7 cỡ của đơn gốc |
| Tỉ lệ cỡ | hình chuông lệch |
| Bàn | 6–12 m, trọng tâm 8–10 m |
| Số lớp tối đa | 40–120, trọng tâm 80; denim dày ít lớp hơn |
| Khổ vải | 1,30–1,80 m theo loại vải |
| Số bộ tối đa mỗi sơ đồ | khoảng 70% để 60, khoảng 30% đặt 6–10 |
| Hướng | khoảng 70% `moi_bo`, 30% `mot_chieu` |
| Thừa đầu bàn | 2–5 cm |
| Lớp chẵn / lớp tối thiểu (5, 10, 20) / cắt dư 1–3% | mỗi thứ khoảng 10% |

60 đơn khó, mỗi kiểu 15 (train 9, val 3, holdout 3): `kho_co12` (12 cỡ), `kho_co_vai_cai` (một cỡ 1–7 cái; nếu đơn có lớp
tối thiểu thì đã đặt về 1), `kho_so_nguyen_to` (mọi cỡ là số nguyên tố), `kho_ban_ngan` (bàn 4–5 m, cố ý ngoài khoảng 6–12 m).

## Định dạng
Mỗi file là thân yêu cầu của `ke_hoach` (xem `ke_hoach/API.md`), `doc_don` đọc thẳng. Rập là **rập cắt**, đã bù co sẵn nên
`co_doc = co_ngang = 0`. Khóa thêm `meta`: `id`, `split`, `nhom`, `ho`, `nhom_vai`, `nguon_rap`, `hat_giong`.

`max_lan_cat` = lớn hơn trong hai số: số lần cắt theo diện tích + 6, và số lần cắt chắc đủ khi mỗi cỡ cắt riêng. Trần này
rộng hơn `do_don_lon.py --xuong` cũ, nên không so chi phí giữa hai bộ.

## Giới hạn
- Tỉ lệ các mức là giả định của đội, chưa đối chiếu được với dữ liệu đơn hàng thật.
- "Giải được" mới chứng minh bằng phép đếm (cắt riêng từng cỡ, coi xếp được 65% bàn) và chạy thử 10 đơn, không phải cả 1.000.
- Chạy lại ra đúng từng byte trên cùng máy; chưa thử trên hệ điều hành khác.
