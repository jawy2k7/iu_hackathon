# Kế hoạch cắt vải

Nhập đơn (số bộ từng cỡ), khổ vải, bàn cắt; công cụ trả lời: **cần mấy sơ đồ, mỗi sơ đồ mấy bộ từng cỡ, trải mấy lớp, hết
bao nhiêu mét vải**. Tối đa 5 phút, có phương án tạm sau khoảng 15 giây.

```bash
sh solver_cpp/build.sh                  # một lần, cần g++ hoặc clang++
uv run python -m ke_hoach.server        # rồi mở http://127.0.0.1:8770
```

Ngoài thư viện chuẩn chỉ cần `ezdxf` (MIT) để đọc rập DXF; `uv run` tự cài. Đóng trình duyệt vẫn tính tiếp; tắt máy chủ giữa chừng thì lần mở sau tự tính lại đơn dở.
Mở cho máy khác: đặt `MAT_KHAU_DEMO=...` rồi thêm `--host 0.0.0.0`.
Dòng lệnh, không cần web: `uv run python -m ke_hoach.chay don.json thu_muc_ra` (dạng đơn: thân POST trong `API.md`).

## Hai cách làm, một lần chạy
"Một lần cắt" là một lần trải chồng vải rồi cắt cả chồng. Hai mục tiêu kéo ngược nhau:
- **Ít vải nhất:** nhiều sơ đồ hơn, mỗi sơ đồ hợp với phần đơn còn lại.
- **Ít lần cắt nhất:** gom các cỡ vào ít sơ đồ, trải nhiều lớp.

Công cụ tính phương án tốt nhất cho từng số lần cắt, nên cả hai đầu và các mức ở giữa đều có sẵn. Người dùng kéo thanh "bớt một
lần cắt đáng bao nhiêu mét vải" là đổi lời khuyên ngay, không phải chạy lại. Luôn kèm **cách thường** (mỗi cỡ một sơ đồ
riêng), được xếp kỹ ngang phương án của công cụ, để so sánh.

## Cách tính
1. Xếp khít vài khối ngắn cho từng cỡ bằng `nest so-do`.
2. Nối đuôi các khối thì mọi tỉ lệ cỡ đều có ngay chiều dài. `chon.py` dò tổng số lớp từ nhỏ lên, chia cho 1–3 sơ đồ mỗi nhóm
   cỡ, bỏ qua khi cận dưới của lượng vải không còn tốt hơn, rồi ghép các nhóm cỡ. Bài nhỏ khớp với thử hết mọi cách; khi hết giờ dò
   thì trả cái tốt nhất đã thấy.
3. Xếp liền cả sơ đồ được chọn, giữ bản ngắn hơn giữa xếp liền và nối khối.
4. Giờ còn lại dồn cho khối tốn vải nhất, đổi cách khởi đầu.
5. Mỗi sơ đồ qua `src.so_do.kiem_tra` (khe, khổ, đủ mảnh, đúng hướng) trước khi ghi. Sai thì bỏ phương án đó.

| File | Việc |
|---|---|
| `don.py` | Đọc và kiểm đơn, phóng cỡ, bù co: kích thước cắt = kích thước xong / (1 − độ co), riêng dọc và ngang |
| `chon.py` | Chọn kế hoạch, không gọi bộ xếp rập |
| `chay.py` | Chia thời gian, gọi lõi, kiểm và ghi kết quả |
| `dxf.py` | Đọc rập DXF kiểu AAMA: mọi cỡ trong file, mảnh lật gương, dấu bấm, dấu dùi, đường bên trong, đường may |
| `xuat.py` | CSV, SVG, DXF, PLT (HPGL, 40 đơn vị = 1 mm) |
| `server.py`, `API.md` | Máy chủ và hợp đồng với giao diện |
| `static/` | Giao diện, không cần internet |
| `mau/` | Đơn mẫu đã tính sẵn |
| `dong_goi.py` | Đóng giao diện và đơn mẫu thành một file HTML chỉ xem |

Test: `uv run python -m unittest tests.test_ke_hoach tests.test_dxf_plt`. Đo: `uv run python scripts/do_ke_hoach.py --help`.

## Kết quả đo
8 đơn (đề 440, 447, 453, 485; 3 cỡ và 5 cỡ), mỗi đơn 60 giây, 2 luồng, mỗi bộ một chiều, bàn 10 m, tối đa 80 lớp. So với cách
thường được xếp trong cùng lần chạy:

| Ưu tiên | Vải so với cách thường | Số lần cắt (cách thường 7,0) |
|---|---|---|
| Ít vải nhất | −0,07% ± 0,02 | 3,2 |
| Cân bằng, 1 m vải cho một lần cắt | +0,20% ± 0,15 | 2,6 |
| Ít lần cắt nhất | +2,05% ± 0,85 | 2,0 |

**Lợi ích là bớt lần cắt, không phải bớt vải.** Mỗi đơn mới chạy một lần, và các cỡ được phóng từ một rập.

![Số lần cắt từng đơn](../results/ke_hoach_60s_8don.png)

## Giới hạn cần nói thật
- Cỡ phóng từ một rập chỉ là ước lượng. Có rập từng cỡ thì tải file DXF, hoặc JSON `{"sizes": [{"size", "pieces"}]}`.
- Các mức wash trong danh sách là **số ví dụ**. Phải thử co thật từng loại vải; rập đã bù co thì để 0.
- "1 m vải cho một lần cắt" là mặc định tạm, chưa có số thật từ xưởng.
- Chưa có: gom tông màu, chiều dài từng cuộn vải, sơ đồ ngắn cho vải cuối cuộn.
- Đọc DXF mới thử với file do đội tự tạo, chưa có file xuất từ phần mềm rập của xưởng. Mỗi mảnh phải là một block có đường cắt ở lớp 1,
  canh sợi ở lớp 7 và dòng chữ `Size:`. File chỉ có một cỡ kèm bảng nhảy cỡ riêng (.rul) thì chỉ dùng được cỡ đó.
- Trong DXF, canh sợi không cho biết đầu nào là đầu trên. Công cụ giữ chiều các mảnh như hình vẽ trong file.
- DXF (R12) và PLT xuất ra chưa thử trên máy cắt thật. Tọa độ PLT làm tròn 0,025 mm.
- Dấu bấm và đường may chỉ đi theo file tải về, chưa vẽ trên trang web.

## Nguồn ý tưởng
Đọc DXF và ghi PLT viết lại từ `giac_so_do/giac/doc_rap.py` và `xuat.py` của jawy2k7 (nhánh `giac-so-do`, 664ec41).
Cách nghĩ "chọn kế hoạch cắt chứ không chỉ xếp khít một sơ đồ", nhiều mục tiêu và số lớp chẵn lấy từ tài liệu và bài nói công khai của
Shapeshifter ([Platform](https://www.shapeshifter.com/platform), [Hamish Dean](https://www.youtube.com/watch?v=8s8rZhQY51U)). Không
dùng mã hay dữ liệu của họ. Lõi xếp rập là `solver_cpp` của repo này.
