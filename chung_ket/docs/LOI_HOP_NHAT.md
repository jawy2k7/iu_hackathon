# Lõi hợp nhất: bộ lập kế hoạch của `ck/loi-giac-tu-do` + lõi giác của `ck/loi-tuki`

Cập nhật 26/12, nhánh `ck/loi-tuki-hop-nhat`, tách từ `ck/loi-giac-tu-do` (`9182c2d`).

## Khác gì so với `ck/loi-giac-tu-do`
- `solver_cpp/`: lấy lõi giác của `ck/loi-tuki` (`0e19ffb`), giữ đủ các thay đổi của `42be98d` (bốn bản xếp hàng đầu, ép tiếp dùng hết giờ dư, gỡ chồng trước khi ép).
- `app/team.py`: thêm kế hoạch tập trung vào một hoặc hai sơ đồ dài. Đã **bật mặc định** (4 sơ đồ thử) sau lượt đo 60 giây bên dưới; tắt bằng `--off focus`.
- `solver_cpp/README_SO_DO.md`: cách biên dịch và định dạng vào, ra của `nest so-do`.
- Không đổi mặc định nào khác. Kết quả trong `ket_qua/` vẫn là của lõi `42be98d`, chưa chạy lại.

## Cách chạy
Từ thư mục `chung_ket/`, sau `pip install -r requirements.txt` và `sh build.sh`:

    python tools/solve.py data/228.json --time 300 --mode set_way --out ra
    python tools/solve.py data/228.json --time 300 --mode free --loose-build --out ra
    python tools/solve.py data/228.json --time 60 --off focus

## Số đo
11 file BTC, 300 giây, 4 luồng, 2 seed, cùng một máy, 278 lượt, 0 lượt không đạt. Hiệu suất gộp theo vải của 10 file (không tính `dev3-105-pcs`):

| Chế độ | `47ffd03` | `42be98d` | Hợp nhất | Hợp nhất `--loose-build` | Hợp nhất `TAP=4` |
|---|---|---|---|---|---|
| `free` | 87,97% | 88,51% | 88,56% | 88,80% | 88,80% |
| `set_way` | 87,73% | 88,21% | 88,18% | | 88,17% |
| `one_way` | 85,49% | 85,64% | 85,82% | | 85,84% |

Chênh ghép cặp theo file so với `42be98d` (điểm phần trăm ± sai số chuẩn):
- `free`: hợp nhất +0,04 ± 0,07; thêm `--loose-build` +0,28 ± 0,11; thêm `TAP=4` +0,28 ± 0,10.
- `set_way`: hợp nhất -0,03 ± 0,13.
- `one_way`: hợp nhất +0,16 ± 0,13.

Riêng lõi giác, cùng thời gian, ba lõi gần như ngang nhau. Phần lợi rõ ở `free` đến từ `--loose-build` và `TAP=4`, không phải từ việc ghép lõi.

## Chưa làm
1. Chưa đo `--loose-build` cho lõi `42be98d` ở 300 giây, và chưa đo hai cách bật cùng lúc.
2. Khi chỉ có một luồng và đặt 6 giây, ca kiểm `test_long_marker_loop_cannot_break_the_result[kẹt]` không kịp ra kế hoạch. `42be98d` cũng vậy; có 4 luồng thì đạt.
