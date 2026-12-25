# Dựng khối bằng lõi `so-do` (nhánh `cai-tien-main`)

Nhánh này tách từ `main` (4785655). `main` không bị sửa. Cách mới **đã bật mặc định**; muốn chạy cách cũ thì đặt `NEST_CO="--khoi cu --ep-tam 0"`.

## Đổi gì so với `main`

`main` xếp một khối nhỏ gồm k bộ rồi lặp khối đó dọc tấm 6000 mm. Nhánh này giữ khung đó và đổi các bước sau:

| Cờ của `bin/nest` (hai cờ đầu là mặc định) | Việc | Mã nguồn |
|---|---|---|
| `--khoi moi` | Dựng khối bằng lõi `so-do` (bảng NFP, xếp theo hàng có luyện kim, dồn chặt), dài khoảng 1000 mm | `tile_phase_moi` trong `main.cpp`, `pack_block` trong `so_do.cpp` |
| `--ep-tam 1` | Lấy tấm n+1 bộ hơi dài rồi ép cho vừa 6000 mm | `ep_tam.cpp` |
| `--noi 1` | Cách ghép khối khác, chưa thấy lợi nên để tắt | `tiling.cpp` |

Luật giữ nguyên: khe từ 1 mm, không lật, góc lệch tối đa 8°. Đề quá ít thời gian hoặc mảnh quá nhỏ thì tự quay về cách cũ.

## Chạy thử

```
sh solver_cpp/build.sh
python solve.py de.json ra.json
```

Muốn nhanh hơn trên CPU có AVX2 (cần g++, dựng khoảng 3 phút) thì dựng thêm bản sau; `solve.py` tự chọn nó khi máy chạy được:

```
PGO=1 NATIVE=1 OUT=bin/nest_avx2 sh solver_cpp/build.sh
```

So hai bản trên cùng máy, với `../goc` là một bản tải `main` đã build:

```
python scripts/do_de.py DE_TRAIN --tap huan_luyen --moi-buoc 30 --ra kq.csv \
  --bien '{"main":{"GOC":"../goc"},"moi":{}}'
```

## Số đo hiện có

1.000 đề, mỗi đề chạy lần lượt `main` rồi bản này trên cùng máy GitHub, 110 giây, 4 luồng. Mọi nghiệm qua `src/verifier.py`: 0 lỗi, không mảnh nào lệch quá 8°, lâu nhất 107,4 giây. Bản này dùng `nest_avx2`; `main` không có bản đó.

| Nhóm đề | Số đề | `main` | Bản này | Hơn / bằng / kém |
|---|---:|---:|---:|---|
| Tất cả | 1.000 | 19.026 | 19.320 (+1,55%) | 301 / 692 / 7 |
| `huan_luyen` | 600 | 11.434 | 11.605 | 177 / 417 / 6 |
| `phat_trien` | 200 | 3.754 | 3.815 | 62 / 137 / 1 |
| `giu_rieng` | 200 | 3.838 | 3.900 | 62 / 138 / 0 |

Trung bình thêm 0,294 ± 0,015 bộ mỗi đề; độ phủ trung bình từ 82,1% lên 83,4%. Số từng đề nằm trong `results/cai_tien_main/`.
Trong nhóm `giu_rieng` có một đề (71) từng được chạy thử một lần trước khi chia tập.

## Chỗ còn cải tiến được

1. **Bước ghép khối vào tấm.** Trên 200 đề, khối tốt nhất phủ trung bình 86,1%, còn cả tấm của `main` phủ 82,4%. Phần chênh nằm ở chỗ nối khối và đuôi tấm.
2. **Thêm bộ thứ n+1.** Ép tấm mới thêm được rất ít; nên thử bỏ ra vài mảnh ở đuôi rồi xếp lại cả đoạn cuối.
3. **Độ dài khối.** Khối ngắn 200–400 mm kém khối tốt nhất 3,4 điểm phủ, 800–1600 mm kém khoảng 0,8 điểm. Nhưng dựng khối 1500 hoặc 2000 mm thay cho 1000 mm không thêm bộ nào (120 đề), vì khối dài tốn thời gian hơn.

Đã thử và không có lợi: tắt xếp theo hàng (`hang 0`), đổi số phương án xếp (`plans` 0 và 5).
`--noi 1`, `--khoi-ep 0` và `--cpp chi` hơn 5 đến 8 bộ trên 120 đề `huan_luyen`, nhưng trên 200 đề `phat_trien` thì chênh từ −1 đến +2 bộ, nên để tắt.

## Lỗi 180° của trang chấm thử

Trang chấm thử của ban tổ chức có thể báo hai mảnh chồng nhau khi cạnh của chúng song song tuyệt đối (xoay lệch đúng 180°), dù khe vẫn đủ 1 mm.
Đây là lỗi của trang, không phải của nghiệm, nên mặc định đội **không** sửa nghiệm theo trang. Muốn né thì chạy `solve.py --va-180`: nó gọi `src/web_180.py` để xoay thêm một góc cực nhỏ (đỉnh xa nhất dịch không quá 0,0001 mm) cho các mảnh dính lỗi, rồi kiểm lại khe và mép vải.
Nếu nghiệm sau khi sửa không qua `src/verifier.py` thì giữ nghiệm cũ. Test: `python -m unittest tests.test_web_180`.

## Khi đo

`benchmarks/de_thi/chia_tap.json` chia 1.000 đề thành 600 `huan_luyen`, 200 `phat_trien`, 200 `giu_rieng`. Chỉnh trên `huan_luyen`, xác nhận trên `phat_trien`, và chỉ dùng `giu_rieng` cho lần chấm cuối.
Sửa `.github/workflows/do-de.yml` trên nhánh này sẽ khởi động 20 máy GitHub, nên đừng sửa khi đang có lượt đo khác.

## Xếp thẳng cả tấm (`--ca-tam`, mặc định tắt)

Bước này để lõi so-do xếp thẳng n+1 bộ lên cả tấm, không lặp khối. Vừa tấm thì dừng ngay và thử tiếp n+2 nếu còn ít nhất 25% giờ.

| Cờ | Ý nghĩa | Trạng thái |
|---|---|---|
| `--ca-tam F` | Dành F phần giờ cuối cho bước cả tấm, khi n+1 bộ cần phủ không quá 88,5% | F = 0,5 trên 1.000 đề: 19.357 so với 19.318 bộ (+0,039 ± 0,011 bộ/đề), độ phủ +0,21 ± 0,05 điểm, 0 lỗi |
| `--ca-tam-ep P` | Chừa P phần giờ của bước cả tấm để ép tiếp bản còn dài hơn tấm (trước đây bản này bị bỏ) | Chưa đo |
| `--ca-tam-gan X` | Khối ghép n+1 bộ chỉ còn dài hơn tấm X% thì dồn hết giờ cho khối, không chuyển sang cả tấm | Chưa đo |
| `--ca-tam-khoi T` | Luồng không xếp theo hàng thì dựng khối dài T mm rồi lặp, thay vì xếp thẳng cả tấm | T = 1200 trên 62 đề, 50 giây, 4 luồng: ngắn hơn 0,20 ± 0,08% |
| `--ca-tam-lan K` | K trong mỗi 4 luồng dựng bản đầu theo làn (mục dưới) | K = 2 cùng `--ca-tam-khoi 1200` trên 62 đề đó: ngắn hơn 0,76 ± 0,13% so với không có cả hai |

Chạy không có `--quiet` thì dòng `moc:` ngay trước dòng cuối ghi các mốc dạng `tên@giây:số bộ nhắm tới:% dài hơn tấm`.
`khoi` là bản ghép khối, `tam` là bản cả tấm, `ep` và `xong` là trước và sau pha ép.

Ghép khối cho pha ép (`assemble_over`) nay so theo chiều dài thật. Trước đây hàm này coi như bỏ bộ dư thì bản vẽ ngắn lại theo
tỉ lệ, trong khi mảnh dài gần bằng cả khối thì gần như không ngắn đi. Đề 826: 34 bộ từng được ghép dài 6.360 mm nên quá trần 5% và
không được ép, nay là 6.025 mm từ cùng bộ khối. Trên 6 đề thử ép từ cùng bộ khối thì chưa đề nào thêm được bộ, nên lợi thật phải đo.

Số đo ở `results/xep_ca_tam/ca_1000_de.csv`. So hai lượt chạy `main` giống hệt nhau thì 38 đề hơn, 40 đề kém; so `--ca-tam 0.5` với `main` thì
83 đề hơn, 45 đề kém. Vậy số đề kém gần bằng mức nhiễu, còn lợi nằm ở các đề mà n+1 bộ cần phủ dưới 86% (57 hơn, 19 kém).

Đã thử mà không có lợi cho bước cả tấm: luyện kim hàng tự chỉnh nhiệt của `gop-tat-ca` (6 đề, 24 giây, 4 luồng: chiều dài +0,005 ± 0,056%).

### Dựng theo làn (`src/lan.cpp`)

Nhiều bản vẽ tốt có dạng vài làn chạy dọc 6.000 mm. Mỗi làn là một chuỗi mảnh nối nhau, thường xen kẽ xuôi ngược, và tổng bề rộng
các làn phải vừa khít khổ 1.500 mm. Luyện kim hàng khó tự tìm ra bộ làn khít vì phải đổi nhiều mảnh cùng lúc, nên bước này làm ba việc:

1. Với từng cặp loại mảnh, tính các kiểu làn đáng dùng: rộng bao nhiêu, cứ bao nhiêu mm vải thì hết một cặp mảnh.
2. Quy hoạch tuyến tính chọn các bộ làn tốn ít vải nhất mà đủ số mảnh mỗi loại. Mỗi bộ làn khít khổ được sinh ra bằng bài toán cái túi.
3. Luyện kim đổi thứ tự các khối và các làn, mỗi lần thử dựng lại bản vẽ thật bằng cách thả từng mảnh xuống tới khi chạm.

Luyện kim hàng nhận bản này đi tiếp; mảnh nhỏ hơn 6% mảnh lớn nhất (trừ nẹp dài và mảnh cong) vẫn chèn sau như cũ.

Đo trên 62 đề `huan_luyen`, 50 giây, 4 luồng, mọi nghiệm qua `src/verifier.py`, 0 lỗi; số từng đề ở `results/cach_dung_ca_tam/kq_62_de.csv`:

| Bản | Chiều dài so với `--ca-tam` hiện tại | Số đề vừa n+1 bộ |
|---|---:|---:|
| `--ca-tam` hiện tại (`goc`) | 0 | 8 |
| thêm `--ca-tam-khoi 1200` (`khoi1200`) | −0,20 ± 0,08% | 9 |
| thêm cả `--ca-tam-lan 2` (`lan2`) | −0,76 ± 0,13% | 15 |

Trên 38 đề chưa từng dùng để chỉnh thì lợi so với `goc` cũng là 0,76 ± 0,15%. Số bộ trên cả lời giải 110 giây chưa đo, nên cờ này còn tắt.
Đề có quần nằm dọc vải (831, 902, 135) được lợi rất ít hoặc không, vì vậy chỉ cho nửa số luồng dựng theo làn.
