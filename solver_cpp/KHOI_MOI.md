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
Bước dựng cũng dừng sớm: mảnh lớn đã đủ ngắn để chèn nốt mảnh nhỏ (chừa 1,4 lần diện tích mảnh nhỏ chia khổ vải) thì không dựng tiếp.
Đề 617, 60 giây: 31 bộ xong ở giây 15 thay vì 48, nên còn giờ xếp được 32 bộ.

| Cờ | Ý nghĩa | Trạng thái |
|---|---|---|
| `--ca-tam F` | Dành F phần giờ cuối cho bước cả tấm, khi n+1 bộ cần phủ không quá 88,5% | F = 0,5 trên 1.000 đề: 19.357 so với 19.318 bộ (+0,039 ± 0,011 bộ/đề), độ phủ +0,21 ± 0,05 điểm, 0 lỗi |
| `--ca-tam 0.8 --khoi-a 0.2` | Dành 80% giờ cho bước cả tấm, lượt dựng khối đầu rút còn 20% phần giờ của nó. Bản cả tấm của `bo3` dày tương đương ít nhất n + 0,25 bộ ở cả 32 đề, nên phần xếp n bộ chỉ cần đủ để biết n | Cùng làn và nén LP (biến thể `lp80`), 1.000 đề, 290 giây mỗi đề: +0,206 ± 0,013 bộ/đề so với `--ca-tam 0.5` ở 110 giây, 0 lỗi (bảng "Hạn 5 phút" ở mục cuối) |
| `--ca-tam-ep P` | Chừa P phần giờ của bước cả tấm để ép tiếp bản còn dài hơn tấm (trước đây bản này bị bỏ) | Chưa đo |
| `--ca-tam-gan X` | Khối ghép n+1 bộ chỉ còn dài hơn tấm X% thì dồn hết giờ cho khối, không chuyển sang cả tấm | Chưa đo |
| `--ca-tam-khoi T` | Luồng không xếp theo hàng thì dựng khối dài T mm rồi lặp, thay vì xếp thẳng cả tấm | T = 1200 trên 62 đề, 50 giây, 4 luồng: ngắn hơn 0,20 ± 0,08% |
| `--ca-tam-lp 1` | Nén cả bản vẽ bằng quy hoạch tuyến tính (mục dưới) | 38 đề, 14 giây, 2 luồng: ngắn hơn 0,23 ± 0,07% |
| `--ca-tam-nhieu 1` | Dựng nhiều bản ngắn cùng dự thi, dồn giờ cho các bản đứng đầu, có thêm làn so le (mục cuối). Cần `--ca-tam-lan` và `--ca-tam-lp` | 12 đề, 120 giây, 4 luồng: ngắn hơn 0,83 ± 0,20% so với cùng bộ cờ mà không có cờ này, vừa tấm 6 đề thay vì 2. Trên 1.000 đề, 290 giây (biến thể `nhieu`): +0,109 ± 0,011 bộ/đề so với `lp80`, 0 lỗi |
| `--ca-tam-phu X` | Chỉ thử bước cả tấm khi n+1 bộ cần phủ không quá X (mặc định 0,885) | Biến thể `lp80` thêm được bộ ở 3% số đề cần phủ 89 tới 89,5% và 1 trong 26 đề cần 90 tới 90,5%, nên từ lượt `nhieu` đặt 0,91: thêm được bộ ở 12% số đề cần phủ 89 tới 90% và 5% số đề cần 90 tới 91% |
| `--ca-tam-lan K` | K trong mỗi 4 luồng dựng bản đầu theo làn (mục dưới) | K = 3 cùng `--ca-tam-khoi 1200` trên 32 trong 62 đề đó: ngắn hơn 1,17 ± 0,19% so với không có cả hai |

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

Bước 3 chia thành nhiều lượt: 16 lượt ngắn (trước 26/12 là 8), mỗi lượt từ một nghiệm quy hoạch khác; nửa số lượt tốt nhất đi tiếp; bản tốt nhất đi tới hết giờ.
Một lượt dài hay kẹt (chạy lâu gấp bốn chỉ ngắn thêm 0,25%), còn chia lượt thì bản dựng ngắn hơn 0,35 ± 0,08% với cùng thời gian (24 đề x 2 hạt, 8 giây).
Mỗi phép thử cũng nhanh hơn 1,2 đến 2 lần nhờ bỏ qua các thay đổi không làm bản vẽ khác đi và cho từng bó chạy riêng tới gần chỗ hết mảnh.
Bảng ở mục dưới đo trước khi có hai thay đổi này.

Luyện kim hàng nhận bản này đi tiếp; mảnh nhỏ hơn 6% mảnh lớn nhất (trừ nẹp dài và mảnh cong) vẫn chèn sau như cũ.

**Cài các làn vào nhau.** Mép làn thường răng cưa, vì đầu to và đầu nhỏ của mảnh nằm so le, nên hai làn đặt sát nhau vẫn hở vải ở giữa.
Hai làn có chu kỳ chênh nhau dưới 3% thì cho chạy cùng nhịp và lệch pha, để răng của làn này lọt vào khe của làn kia. Các làn cài nhau gọi là một bó:

1. Với mỗi nhóm chu kỳ, `weave` tính cho từng cặp làn khoảng cách ngắn nhất mà vẫn còn một độ lệch pha không chạm nhau.
2. `best_path` (quy hoạch động theo khổ vải) tìm dãy làn đáng giá nhất theo giá của quy hoạch tuyến tính; dãy đó thành một cột mới.
3. `join` tính thứ tự thả sao cho mảnh nằm dưới luôn được thả trước, nên bó thật giữ đúng nhịp như lúc tính.

Hai đầu bó lệch pha thì răng cưa. Quy hoạch trừ năng suất của làn lệch pha theo độ lệch (`kEnds`); không trừ thì bản dựng thật dài hơn cả cách không cài.
Cờ `--lan-bo` của `nest so-do`: 0 là không cài, 1 (mặc định) là nửa số luồng làn có cài, 2 là mọi luồng làn đều cài.

Đo 50 giây, 4 luồng, mọi nghiệm qua `src/verifier.py`, 0 lỗi; số từng đề ở `results/cach_dung_ca_tam/kq_62_de.csv`:

| Bản | 32 đề: chiều dài so với `goc` | 32 đề: số đề vừa n+1 bộ | 62 đề: chiều dài so với `goc` | 62 đề: số đề vừa n+1 bộ |
|---|---:|---:|---:|---:|
| `--ca-tam` hiện tại (`goc`) | 0 | 5 | 0 | 8 |
| thêm `--ca-tam-khoi 1200` (`khoi1200`) | −0,31 ± 0,11% | 6 | −0,20 ± 0,08% | 9 |
| thêm 2 luồng làn, không cài (`lan2`) | −0,78 ± 0,18% | 8 | −0,76 ± 0,13% | 15 |
| thêm 2 luồng làn, một luồng cài (`bo2`) | −0,99 ± 0,17% | 8 | chưa đo | |
| thêm 3 luồng làn, hai luồng cài (`bo3`, tức `--ca-tam-lan 3`) | −1,17 ± 0,19% | 10 | chưa đo | |

8 trong 32 đề chưa từng dùng để chỉnh; riêng 8 đề này `bo3` ngắn hơn 1,45 ± 0,30%. Số bộ trên cả lời giải 110 giây chưa đo, nên cờ này còn tắt.
Ví dụ thuận lợi, đề 617: `main` 110 giây xếp 30 bộ (82,4%), dựng theo làn 60 giây xếp 32 bộ (87,9%), cùng máy, 4 luồng.

![Đề 617: main và dựng theo làn](../results/fig/ca_tam_lan_617.png)

Đề có quần nằm dọc vải (831, 902, 135) được lợi rất ít hoặc không, vì vậy vẫn để một luồng trong mỗi 4 luồng xếp theo cách cũ.
Lỗi đã sửa ngày 26/12: nẹp hẹp hơn vài cột của đường chân trời (rộng dưới 35 mm) có lúc không thấy mặt trên của khối trước nên rơi xuống đáy tấm
và đè lên mảnh khác. Đề 342 bị 8/16 lượt, sửa rồi còn 0/16 và bản sau luyện kim ngắn hơn khoảng 1% (`test_lan_hep`).

Bản dựng `PGO=1` phải chạy tập cả chế độ này (`build.sh` đã có), nếu không g++ sẽ dịch phần dựng làn cho gọn thay vì cho nhanh.

### Nén cả bản vẽ bằng quy hoạch tuyến tính (`src/nen_lp.cpp`, `--ca-tam-lp 1`)

Bản dựng xong vẫn còn khe thừa rải khắp tấm, mỗi chỗ vài phần mười mm. Ép từng đoạn không gom được các khe này vì mỗi lần chỉ dời
các mảnh trong một đoạn, còn `nen_xoay.cpp` quét lặp thì chưa hội tụ khi các mảnh kê nhau thành chuỗi dài 6 m. Bước này dời (và xoay nhẹ)
mọi mảnh cùng lúc:

1. Mỗi cặp mảnh gần nhau được ngăn bằng vài đường thẳng, lấy theo hướng gần nhau nhất của từng cặp cạnh. Cạnh nào dùng lại được đường đã có
   thì dùng lại, nhờ vậy mảnh vẫn trượt được qua góc của mảnh bên cạnh.
2. "Bản vẽ ngắn nhất mà không mảnh nào vượt đường ngăn" là một bài quy hoạch tuyến tính, giải đúng tối ưu bằng phương pháp điểm trong.
   Mảnh chỉ chạm mảnh ở gần, nên khi sắp mảnh theo chiều dài thì ma trận có dạng dải: 2 đến 40 mili giây một bài.
3. Dời mảnh theo lời giải, tính lại đường ngăn rồi giải tiếp, khoảng 10 đến 40 vòng. Bản nào cũng phải qua phép thử va chạm chính xác thì mới nhận.

Trong một bước, mỗi mảnh đi tối đa 2 mm mỗi trục và đỉnh xa nhất xoay đi tối đa 2 mm, nên hai mảnh có thể lại gần nhau tới 4,83 lần bước đi.
Mọi cặp cạnh trong tầm đó đều phải có đường ngăn. Lúc đầu chỉ xét tới 2 lần bước đi thì có đề mảnh đâm vào nhau và cả lượt nén bị bỏ (đề 702).

Thứ tự trong bước cả tấm: nén mọi bản dựng (chỉ dời), rồi 4 lượt "ép từng đoạn, nén", rồi nén có xoay, ép cả bản vẽ, nén có xoay lần cuối.
Nếu còn dài hơn tấm dưới 0,4% thì nén thêm một lần theo đúng hình gốc, vì hình dùng khi tìm kiếm phình ra khoảng 0,1% diện tích.

| Phép đo | Kết quả |
|---|---|
| Cả luồng dựng và ép, 38 đề không dùng để chỉnh, 14 giây, 2 luồng, cùng tổng thời gian | ngắn hơn 0,229 ± 0,069% (25/38 đề), vừa tấm 5 đề so với 3 |
| Chỉ bước ép, cùng 24 bản dựng, 8 giây, 4 luồng: chia 1 / 2 / 4 lượt | ngắn hơn 0,115 / 0,129 / 0,153% (± 0,03) so với không nén |
| Nén thêm theo hình gốc, 10 bản đã nén xong, 1 luồng, 0,3 đến 4,2 giây | ngắn thêm 0,06% (0,004 đến 0,18%) |

Dùng nén này cho pha dựng khối thì kém đi (24 đề, 22 giây, 4 luồng: −0,055 ± 0,024 bộ quy đổi mỗi đề) nên chỉ bật ở bước cả tấm.

Đã thử mà không có lợi: gỡ chồng bằng quy hoạch trong từng đoạn (khoảng 1% số lần gỡ được), ép từng đoạn với mảnh đã nghiêng
(dài hơn 0,045 ± 0,036%), lắc ngẫu nhiên rồi nén lại (về đúng chỗ cũ). Bỏ hẳn một mảnh nhỏ khỏi bản đã nén chỉ ngắn được 0,01 đến 0,4 mm,
nên chiều dài chủ yếu do cách xếp mảnh lớn quyết định.

**Lỗi đã sửa ngày 26/12: mảnh nghiêng quá 8° một chút.** Mảnh đã nghiêng tới mức cho phép vẫn được nhích thêm 0,001 mm mỗi vòng nén; với mảnh nhỏ,
vài chục vòng cộng lại thành tới 0,18°. Lượt đo `lp80` có 11 trong 1.000 đề bị (lớn nhất 8,18°). Đề thi cho xoay góc bất kỳ nên các nghiệm này vẫn hợp lệ,
nhưng vượt mức 8° đội tự đặt. Nay cận của biến xoay tính theo góc còn lại nên không vượt được nữa (`test_khong_qua_lech_canh_soi`).

### Dựng nhiều bản, dồn giờ cho bản đứng đầu (`DraftPool` trong `src/so_do.cpp`, `--ca-tam-nhieu 1`)

Trước đây mỗi luồng dựng một bản làn thật lâu rồi luyện kim tiếp. Nhưng chiều dài cuối chủ yếu do cách chia làn quyết định:
12 đề, 8 bản làn khác nhau cho kết quả tản 0,42%, còn luyện lại 4 lần trên cùng một bản làn chỉ tản 0,12%.
Vì vậy nay mỗi luồng làm lần lượt nhiều việc ngắn, việc nào cũng dưới vài giây:

1. **Dựng bản mới** theo làn, luyện một chút, nén LP, chèn mảnh nhỏ rồi xếp hạng theo chiều dài thật.
2. **Sửa bản đứng đầu**: bắt đầu từ cách chia làn của nó và tìm tiếp. Bản sửa trung bình ngắn hơn bản mới 1,2%.
3. **Luyện thêm**, **chèn lại** mảnh nhỏ hoặc **co** các bản ngắn nhất.

Hai kiểu xếp theo hàng (mảnh nằm dọc vải, mảnh dựng đứng) cũng dự thi, và loại nào đang dẫn đầu thì được dựng thêm.

**Chèn mảnh nhỏ bằng cách quét mọi chỗ (`src/chen.cpp`).** Cách cũ đặt mảnh nhỏ vào rồi gỡ chồng, mất 1 tới 6 giây một bản. Cách mới sắp mảnh lớn theo
thứ tự từ đầu tới cuối vải, thử chen từng mảnh nhỏ vào mọi chỗ trong thứ tự đó ở mọi vị trí ngang (lưới 2 mm), mỗi khuôn chỉ mất khoảng 0,1 mili giây,
nên bản nào cũng được chèn đủ mảnh trong chưa tới nửa giây.

**Làn so le.** Ống quần có hai đầu to, eo hẹp và chỉ lấp 64 tới 68% hộp bao của nó. Trong một làn, hai mảnh kề nhau trước đây chỉ được lệch sang bên 60 mm.
Muốn đầu to của mảnh này lọt vào eo mảnh kia thì phải lệch 0,27 tới 0,32 lần bề dài mảnh (100 tới 120 mm). Tính trên ô lặp vô hạn của riêng mảnh lớn nhất:

| Đề | Làn thẳng | Cài các làn | So le |
|---:|---:|---:|---:|
| 339 | 76,8% | 84,8% | 88,7% |
| 897 | 79,8% | 84,1% | 87,6% |

Đổi lại, hai đầu của làn so le răng cưa nhiều nên phí vải ở đầu tấm và chỗ nối khối. Không kiểu nào thắng ở mọi đề, nên có năm kiểu quy hoạch cùng dự thi
(`kLaneStyle` trong `hang.cpp`): làn đơn, cài làn, cài làn có trừ phần phí hai đầu, và hai kiểu so le. Kiểu nào có bản đứng đầu thì được dựng nhiều hơn.
Đề 339 chỉ cần phủ 82,4% để thêm một bộ mà mọi bản trước đều hụt; nhờ làn so le, bản vẽ ngắn từ 6.121 xuống 5.988 mm nên vừa tấm
(kết quả còn tùy may rủi: một lượt khác của cả chương trình vẫn dài hơn tấm 8 mm).
Cho lệch nhiều hơn 0,34 lần bề dài thì giới hạn của quy hoạch gần như không giảm nữa (12 đề, nhiều nhất 0,08%).

Đo riêng bước cả tấm với n+1 bộ, 12 đề, 120 giây, 4 luồng, cùng máy. Các đề này đã dùng khi chỉnh nên con số có thể hơi lạc quan:

| Bản | Chiều dài so với hàng đầu | Số đề vừa tấm |
|---|---:|---:|
| Bộ cờ của `lp80` | 0 | 2 |
| Nhiều bản cùng dự thi, chèn bằng quét, chỉ làn thẳng | −0,25 ± 0,16% | 3 |
| Thêm làn so le và bản hàng mới (`--ca-tam-nhieu 1`) | −0,83 ± 0,20% | 6 |

**Hạn 5 phút.** Mỗi đề chạy 290 giây, 4 luồng trên máy GitHub, đủ 1.000 đề, mọi nghiệm qua `src/verifier.py`, 0 lỗi, lâu nhất 289,1 giây
(`results/xep_ca_tam/ca_1000_de_290s.csv`):

| Bản | Hạn mỗi đề | Tổng số bộ | Độ phủ trung bình | So với `--ca-tam 0.5` |
|---|---:|---:|---:|---:|
| Mặc định hiện tại (`moi`) | 110 giây | 19.318 | 83,41% | |
| `--ca-tam 0.5` | 110 giây | 19.357 | 83,62% | 0 |
| `lp80` | 290 giây | 19.563 | 84,46% | +0,206 ± 0,013 bộ/đề (209 đề hơn, 5 kém) |
| `nhieu` | 290 giây | 19.672 | 84,88% | +0,315 ± 0,015 bộ/đề (315 đề hơn, 4 kém) |
| `ho` (các thay đổi từ "Mỗi họ góp một bản" trở xuống), 500 đề đầu | 290 giây | 9.817 | 84,91% | +0,320 ± 0,022 bộ/đề (161 đề hơn, 2 kém) |

Trên cùng 500 đề đó `nhieu` phủ 84,90%, nên `ho` **chưa có lợi**: +0,002 ± 0,010 bộ/đề (13 đề hơn, 12 kém). Lượt đo này bị hủy trưa 26/12, nên `ho` chỉ có số của 500 đề đầu.

**Thử nhanh nhiều nghiệm quy hoạch hơn.** Làn so le tìm lâu mới ổn: cho 5 giây thay vì 1,2 giây thì bản làn ngắn thêm 0,78 ± 0,28%, cho 20 giây thì
1,25 ± 0,31% (8 đề, 6 hạt, 1 luồng). Mà điểm xuất phát quyết định nhiều nhất, nên mỗi bản nay thử nhanh tới 16 nghiệm quy hoạch (0,025 giây trở lên mỗi
nghiệm) thay vì 2 tới 4. Với 1,2 giây mỗi bản, bản làn ngắn thêm khoảng 0,5% ở cả làn so le lẫn làn thẳng (12 đề, 8 hạt). Đo cả bước cả tấm, 12 đề,
60 giây, 3 luồng: ngắn thêm 0,34 ± 0,15% (9/12 đề). Bảng 12 đề, 120 giây ở trên đo trước khi có thay đổi này.

**Mỗi họ góp một bản.** Một bản dựng mới và mọi bản sửa từ nó là một họ. Trước đây các bản đứng đầu thường cùng một họ và gần giống nhau, nên họ dẫn đầu
chiếm gần hết lượt sửa (đề 911: 65 bản, còn một họ chỉ dài hơn 2 mm được 2 bản). Nay bản để sửa lấy từ 6 họ đứng đầu, mỗi họ một bản tốt nhất:
ngắn thêm 0,32 ± 0,11% (12 đề đã dùng để chỉnh, 120 giây, 3 luồng, 11/12 đề).

**Bỏ sớm bản làn dài.** Bản làn dài hơn bản làn ngắn nhất quá 0,7% thì bỏ, khỏi luyện và nén. Tính lại trên 24 lượt đã ghi: bớt khoảng 38% số bản phải làm tiếp,
chiều dài cuối chỉ thiệt khoảng 0,01%.

**Nén LP nhanh gấp đôi.** Phân rã ma trận theo khối 2 hoặc 3 biến của một mảnh, bỏ các cặp đỉnh chắc chắn thừa khi có xoay, và cho mỗi vòng dời 4 mm thay vì 2 mm khi
chỉ dời. Cùng 3 bộ bài đã ghi (đề 339, 123, 911): 24,5 giây còn 12,2 giây, chiều dài sau nén chênh không quá 0,08%, không bản nào còn chồng. Khi chỉ cần xếp hạng thì
còn dừng sớm hơn (`kCoarse`), bản sát bản ngắn nhất mới nén kỹ.

Cả ba thay đổi, 12 đề **chưa từng dùng để chỉnh**, 120 giây, 3 luồng: ngắn hơn 0,185 ± 0,083% so với bản trước (9/12 đề), vừa tấm 7 đề thay vì 5.
Nhưng 500 đề đầu trên GitHub không thấy phần lợi này (biến thể `ho` trong bảng "Hạn 5 phút").

**Hướng tiếp theo.** Đo 383 bản làn ở 6 đề: chiều dài sau khi nén LP bản làn gần như đã là chiều dài cuối (tương quan 0,96 trở lên ở 4 đề), luyện kim sau đó
chỉ rút thêm 0 tới 0,1%. Vậy có thể tìm thẳng trên cách chia làn và chấm bằng nén LP. Hiện mỗi lần chấm mất khoảng 0,15 giây nên bản thử đầu tiên còn thua
(+0,54 ± 0,26%, 2 đề, 60 giây); muốn có lợi thì phép chấm phải nhanh hơn nhiều lần.

Còn thiếu bao nhiêu: tính trên 500 đề đầu của `ho`, bản vẽ ngắn thêm 0,2% thì 15 đề nữa vừa n+1 bộ (+0,13 điểm độ phủ), ngắn thêm 0,5% thì 49 đề (+0,43 điểm).

Chưa kết luận: bảng độ cao dùng để dựng làn (`bang_cao.hpp`) cộng dư 1 mm ngang mỗi phía ở mọi chỗ chạm, dù trong một bó làn độ lệch luôn nằm đúng ô lưới.
Thử bỏ phần dư này, hai lượt thử nhanh trái ngược nhau: 6 đề thì bản làn tốt nhất ngắn hơn 0,56 ± 0,27%, chạy lại 3 trong 6 đề lúc máy bận thì dài hơn 0,91 ± 0,48%.

Đã thử mà không có lợi: tháo một cụm mảnh lớn rồi xếp lại, cho cả mảnh nhỏ hơn vào luyện kim, đẩy mảnh nhỏ đang làm nêm theo lực của bài LP,
chấm bản vẽ theo diện tích lỗ trống, chia lại giờ giữa các việc (−0,03 ± 0,08%), xếp hạng bản theo chiều dài sau khi xoay (−0,04 ± 0,16%),
cấm dựng lại bản làn đã có (+0,08 ± 0,10%), nửa đầu mỗi luồng giữ riêng các bản đứng đầu (−0,14 ± 0,11%, kém cách mỗi họ một bản), chỉ luyện thêm bản tốt nhất
của mỗi họ (−0,120 ± 0,123%, không hơn), xô ngẫu nhiên rồi nén lại (ngắn thêm 0,007% sau 20 lần).
