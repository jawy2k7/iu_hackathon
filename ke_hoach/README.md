# Kế hoạch cắt vải

Nhập đơn (số bộ từng cỡ), khổ vải, bàn cắt; công cụ trả lời: **cần mấy sơ đồ, mỗi sơ đồ mấy bộ từng cỡ, trải mấy lớp, hết
bao nhiêu mét vải**. Tối đa 5 phút, có phương án tạm sau khoảng 15 giây.

```bash
sh solver_cpp/build.sh                  # một lần, cần g++ hoặc clang++
uv run python -m ke_hoach.server        # rồi mở http://127.0.0.1:8770
```

**Windows, không cần cài gì:** tải gói `KeHoachCat-Windows` ở lần chạy "Goi Windows" mới nhất trong mục Actions, giải nén, bấm đúp
`MO_KE_HOACH_CAT.bat`.

Ngoài thư viện chuẩn chỉ cần `ezdxf` (MIT) để đọc rập DXF và `ortools` (Apache-2.0) để chọn kế hoạch; `uv run` tự cài. Đóng trình duyệt vẫn tính tiếp; tắt máy chủ giữa chừng thì lần mở sau tự tính lại đơn dở.
Mở cho máy khác: đặt `MAT_KHAU_DEMO=...` rồi thêm `--host 0.0.0.0`.
Dòng lệnh, không cần web: `uv run python -m ke_hoach.chay don.json thu_muc_ra` (dạng đơn: thân POST trong `API.md`).

## Hai cách làm, một lần chạy
"Một lần cắt" là một lần trải chồng vải rồi cắt cả chồng. Hai mục tiêu kéo ngược nhau:
- **Ít vải nhất:** nhiều sơ đồ hơn, mỗi sơ đồ hợp với phần đơn còn lại.
- **Ít lần cắt nhất:** gom các cỡ vào ít sơ đồ, trải nhiều lớp.

Công cụ tính phương án tốt nhất cho từng số lần cắt, nên cả hai đầu và các mức ở giữa đều có sẵn. Người dùng kéo thanh "bớt một
lần cắt đáng bao nhiêu mét vải" là đổi lời khuyên ngay, không phải chạy lại. Luôn kèm **cách thường** (mỗi cỡ một sơ đồ
riêng), được xếp kỹ ngang phương án của công cụ, để so sánh.

## Ghép đơn nhỏ
Nhiều đơn may cùng loại vải (cùng khổ, cùng cài đặt bàn) cắt chung một kế hoạch để bớt lần cắt. Trên trang web: mở "Các lần đã chạy",
đánh dấu 2 đến 6 đơn đã tính rồi bấm "Cắt chung các đơn đã chọn". Dòng lệnh, kèm bảng so cắt riêng với cắt chung:

```bash
uv run python -m ke_hoach.gop a.json b.json --ra thu_muc [--giay 60]
```

`--giay` là tổng thời gian mỗi bên; mỗi đơn riêng được ít nhất 15 giây, đơn ghép được bằng tổng các đơn riêng. Đơn ghép là một đơn
thường, tên cỡ "A·M", "B·M"…, tối đa 12 cỡ.

**Chưa đo lợi ích trên đơn thật.** Phần mềm không biết loại vải và màu: người dùng tự xác nhận các đơn cùng loại vải, cùng màu, cùng
cây vải.

## Cách tính
1. Xếp nhanh vài khối ngắn của từng cỡ bằng `nest so-do`, để luôn có sẵn một kế hoạch dùng được.
2. **Trộn cỡ** (`tron_co.py`): từ các sơ đồ đã xếp, học một mô hình "sơ đồ gồm chừng này bộ mỗi cỡ thì dài bao nhiêu". CP-SAT chọn
   kế hoạch rẻ nhất theo mô hình: mỗi lần cắt mấy bộ từng cỡ, trải mấy lớp. Các sơ đồ mới của kế hoạch đó được xếp thật, đo lại, học
   lại rồi chọn lại. Mô hình hết ý thì đo thử các sơ đồ hơn kém một bộ, vì chiều dài thật có bậc thang.
3. Tìm thêm phương án hơn và kém một lần cắt.
4. Giờ còn lại (hơn nửa) dồn cho các sơ đồ của kế hoạch rẻ nhất: xếp mới xen kẽ với ép tiếp bản đang có. Vài lần trong lúc đó, chọn lại kế hoạch
   chính xác trên mọi sơ đồ đã xếp, theo chiều dài thật.
5. Mỗi sơ đồ qua `src.so_do.kiem_tra` (khe, khổ, đủ mảnh, đúng hướng) trước khi ghi. Sai thì bỏ phương án đó.

Không có OR-Tools, hoặc cách trên không ra kế hoạch, thì tự lùi về cách nối khối (`chon.py`): mỗi cỡ vài khối ngắn, nối đuôi nhau
thành sơ đồ, rồi xếp liền lại các sơ đồ được chọn.

## Những việc ngoài xếp rập
- **Wash:** bù co dọc và ngang riêng, tính độ co từ ô mẫu giặt thử, trộn hai mức wash trong một đơn (mỗi mảnh bù theo mức của nó).
- **Cuộn vải** (`cuon.py`): nhập chiều dài từng cuộn, công cụ chia cuộn nào trải sơ đồ nào mấy lớp để đầu cuộn thừa ít nhất, và gợi ý
  sơ đồ ngắn cắt vừa đầu cuộn. Mỗi lớp lấy trọn từ một cuộn nên một sản phẩm luôn cùng tông màu.
- **Kho cuộn thật** (`kho_cuon.py`): nhập chiều dài và khổ của từng cuộn, công cụ chọn cùng lúc sơ đồ, khổ sơ đồ (tối đa 3 khổ), số lớp và cuộn;
  in phiếu trải theo cuộn, báo cuộn nào trả kho, kho thiếu thì báo thiếu mấy bộ và cần mua thêm bao nhiêu mét. Cắt dở mà thiếu vải thì nhập số
  đã cắt, tính lại phần còn lại trong vài giây.
- **Sửa tay** (`sua.py`): kéo mảnh trên trang web, mảnh tự dừng khi còn cách mảnh khác 1 mm; lưu thì máy chủ kiểm lại bằng cùng bộ kiểm.
- **So với kế hoạch xưởng đang dùng:** nhập số mét và số lần cắt cũ, giá vải, số đơn mỗi tháng thì ra số tiền chênh.

| File | Việc |
|---|---|
| `don.py` | Đọc và kiểm đơn, phóng cỡ, bù co: kích thước cắt = kích thước xong / (1 − độ co), riêng dọc và ngang |
| `tron_co.py` | Mô hình chiều dài và bộ chọn kế hoạch bằng CP-SAT |
| `solver_cpp/src/chia.cpp` | `nest chia`: chia đơn theo véc-tơ số lớp. Bật bằng `KH_CHIA=1` (mặc định tắt) |
| `chon.py` | Bộ chọn dự phòng, không cần OR-Tools |
| `chay.py` | Chia thời gian, gọi lõi, kiểm và ghi kết quả |
| `dxf.py` | Đọc rập DXF kiểu AAMA: mọi cỡ trong file, mảnh lật gương, dấu bấm, dấu dùi, đường bên trong, đường may |
| `xuat.py` | CSV, SVG, DXF, PLT (HPGL, 40 đơn vị = 1 mm) |
| `gop.py` | Ghép nhiều đơn nhỏ cùng loại vải, cùng cài đặt để cắt chung |
| `sua.py`, `cuon.py` | Sửa sơ đồ bằng tay, chia cuộn vải |
| `kho_cuon.py` | Kế hoạch theo kho cuộn thật: chọn sơ đồ, khổ và cuộn cùng lúc (CP-SAT, cái túi, sửa dần) |
| `goi_windows.py` | Gói bản Windows bấm đúp là chạy |
| `server.py`, `API.md` | Máy chủ và hợp đồng với giao diện |
| `static/` | Giao diện, không cần internet |
| `mau/` | Đơn mẫu đã tính sẵn |
| `dong_goi.py` | Đóng giao diện và đơn mẫu thành một file HTML chỉ xem |

Test: `uv run python -m unittest tests.test_ke_hoach tests.test_dxf_plt tests.test_gop tests.test_kho_cuon`. Đo: `uv run python scripts/do_ke_hoach.py --help`.

## Kết quả đo
200 đơn giữ riêng của bộ theo cơ cấu sản phẩm (`benchmarks/don_xuong`, `co_cau.json`, tập holdout), 402.010 cái, mỗi đơn 300 giây, 2 luồng,
máy GitHub Actions, 24/12/2026. Chi phí = mét vải + 8,33 m cho mỗi lần cắt.

| | Mỗi cỡ một sơ đồ riêng | Bản này |
|---|---:|---:|
| Tổng số lần cắt | 1.684 | **993** |
| Tổng vải (km) | 272,71 | **271,81** |
| Độ phủ trung bình | 83,5% | 84,6% |
| Đơn ra kế hoạch | 200 | 200 |

- "Mỗi cỡ một sơ đồ riêng" cũng do công cụ này tính, dành trọn 300 giây cho riêng cách đó. Số 2.077 lần ghi ở bản trước không công bằng vì
  cách cắt riêng khi đó chỉ được một phần nhỏ thời gian tính.
- Số lần cắt giảm 41%, vải giảm 0,3%, tổng chi phí giảm 2,3%, rẻ hơn ở 192/200 đơn. Vải gần như không đổi: lợi chính là bớt lần cắt. Trung bình
  mỗi đơn giảm 8,7%, kéo lên bởi các đơn nhỏ (vải lót, keo, phối).
- Độ phủ trung bình: 85,6% khi mỗi bộ một chiều (135 đơn), 82,6% khi tất cả một chiều (65 đơn). Dao động lớn theo rập: vải lót và keo thấp hơn.
- Theo nhóm hàng: denim 84,8% (54 đơn), dệt kim 84,3% (90), dệt thoi 85,3% (46), khác 83,8% (10).
- Tập này được chấm hai lần: một lần đêm 23/12 cho bản `6e012ce` (so với bản chiều 23/12: chi phí −1,97% ± 0,09 mỗi đơn, tổng −2,26%, rẻ hơn
  189/200 đơn), một lần 24/12 để có mốc cắt riêng công bằng. Không lần nào dùng để chỉnh công cụ.
- Cơ cấu denim 27, dệt kim 45, dệt thoi 23, khác 5 là **ước lượng**; sửa `co_cau.json` rồi sinh lại nếu có số thật.

So với `giac-so-do` bản `bbb220d` (24/12, 1:27) trên các đơn val đọc được số (75 đơn), 2 luồng mỗi công cụ, hai đơn song song: bản này ra kế hoạch 75/75 đơn,
`giac` 65/75 và 67/75 với hai cấu hình (các đơn còn lại hết giờ). Trên 68 đơn `giac` giải được bằng ít nhất một cấu hình, lấy cấu hình tốt hơn
của `giac`: chi phí bản này −3,1% ± 0,3 khi chạy 60 giây và −4,4% ± 0,3 khi chạy 300 giây (`giac` trung bình 67 giây).
Đơn có lớp tối thiểu, lớp chẵn hoặc cho cắt dư không đưa vào phép so này vì `giac` không có các lựa chọn đó.

So lại với bản `ff9a3c2` (24/12, 12:53), 75 đơn val, mỗi công cụ 2 luồng: bản này ra kế hoạch 75/75, `giac` 66/75 ở mỗi cấu hình
(các đơn còn lại hết giờ). Trên 68 đơn `giac` giải được bằng ít nhất một cấu hình, lấy cấu hình tốt hơn: chi phí −3,1% ± 0,3 khi chạy 60 giây
(rẻ hơn 63 đơn, đắt hơn 4) và −4,3% ± 0,3 khi chạy 300 giây (rẻ hơn 65, đắt hơn 2). Thua nhiều nhất 3,7% ở một đơn vải lót túi 35 m
(`cc_000263`): vòng chọn kế hoạch dừng sớm nên bỏ sót tỷ lệ cỡ tốt hơn. Cho vòng này tìm lâu hơn thì chữa được đơn đó, nhưng trên 80 đơn train
chi phí tăng 0,1–0,2% vì bớt giờ ép sơ đồ, nên giữ như cũ.

14 trường hợp từ đề ESICUP (đề công khai, không do công cụ AI tạo), mỗi trường hợp 3 lượt, 60 giây, so với `ff9a3c2`: khít hơn 27 lượt, kém 9,
bằng 6, trung bình +0,45 ± 0,12 điểm độ phủ. Kém ở `swim` một chiều (−0,37) và `trousers` hai chiều (−0,33). So với `bbb220d`: 30, 9, 3, +0,58.
Bài gốc cuộc thi (đếm số bộ trên tấm 6 × 1,5 m, 160 đề): bản của jawy2k7 trên `main` 2.955 bộ, ghép thêm lõi này 2.951 bộ (hơn 3 đề,
kém 7, bằng 150). Bài đó nên giữ bản trên `main`.

Bản chiều 24/12 lấy thêm lõi `5580c56` của nhánh `claude/day-do-phu`, dựng bằng PGO và AVX2. Trên 95 đơn val, 300 giây: chi phí −0,37% ± 0,06
mỗi đơn, không đơn nào hỏng.

Bản tối 24/12 lấy thêm lõi `4026d67` của cùng nhánh. Trên 95 đơn val so với bản chiều: khóa chiều −0,25% ± 0,07 khi chạy 60 giây và
−0,13% ± 0,05 khi chạy 300 giây; xoay tự do −1,08% ± 0,11 khi chạy 60 giây. Không đơn nào hỏng. Xoay tự do giờ rẻ hơn khóa chiều
1,94% ± 0,21 mỗi đơn (tổng −1,85%), rẻ hơn ở 89/95 đơn. Bảng 200 đơn giữ riêng ở trên và các phép so với `giac-so-do` đo trước khi có lõi này.

Ghép đơn nhỏ cùng loại vải (`gop.py`, 60 ca, mỗi ca 2–4 đơn, tổng 113–477 cái, số lượng tự sinh): chi phí −16,5% ± 0,7 so với làm riêng từng đơn,
số lần cắt 351 còn 168, vải +0,44%, không ca nào đắt hơn. Lợi đến từ bớt lần cắt nên phụ thuộc giá một lần cắt.

Chạy lại 1.027 đơn cũ, 60 giây mỗi đơn, để canh không hỏng gì: trên 599 đơn đọc được số ở cả hai bản, chi phí −1,48% ± 0,06 mỗi đơn, tổng
−2,33%, rẻ hơn ở 483 đơn, đắt hơn ở 26 đơn. Có 1 đơn không ra kế hoạch, ở cả bản cũ lẫn bản này.

Kế hoạch theo kho cuộn (25/12/2026, `benchmarks/kho_cuon/`, 66 đơn = 11 mã × 700/3.500 m × khổ lệch 0/±1/±2 cm, 120 giây, 4 luồng Kaggle, kho cuộn
**giả lập**). Chi phí gồm vải trải, mẩu bỏ, lần cắt và công đổi cuộn, quy ra vải:

- So với lấy cuộn theo thứ tự danh sách: −3,36% ± 0,17, rẻ hơn ở cả 62 đơn so được. Mẩu bỏ ở đơn 3.500 m từ 167 m còn 17 m. Bốn đơn còn lại, cách theo
  danh sách thiếu vải (20–361 bộ) dù kho dư 10%, còn bản này cắt đủ cả 66 đơn. Xưởng có nối vải giữa lớp thì mức lợi này nhỏ hơn.
- So với lập kế hoạch cho khổ hẹp nhất rồi chia cuộn tối ưu (cách này được thêm 15 giây): −0,38% ± 0,15; đơn 700 m −0,71% ± 0,25, đơn 3.500 m
  −0,03% ± 0,14 nên coi như ngang nhau. Phần lợi chính đến từ việc chia cuộn tối ưu, phần chọn sơ đồ theo cuộn chỉ giúp đơn nhỏ.
- Thêm giờ cho bước chia cuộn (5 lên 40 giây, 4 đơn 49–50 cuộn) chỉ bớt 0,1–0,3% nên giữ như cũ. Hình: `results/fig/kho_cuon.png`.

Mỗi đơn chạy một lần. Rập tự sinh hoặc lấy từ đề thi, chưa có rập của xưởng. Bộ đơn và script đo do cùng một công cụ AI viết ra.
Tắt từng phần để đo: `KH_COT=0` (chọn lại theo chiều dài đã đo), `KH_DON=0` (dồn đuôi), `KH_CHIA=0` (`nest chia` góp ý), `KH_CO=""` (để lõi
tự chọn cách dựng).

## Giới hạn cần nói thật
- Cỡ phóng từ một rập chỉ là ước lượng. Có rập từng cỡ thì tải file DXF, hoặc JSON `{"sizes": [{"size", "pieces"}]}`.
- Các mức wash trong danh sách là **số ví dụ**. Phải thử co thật từng loại vải; rập đã bù co thì để 0.
- Tiền một lần cắt (mặc định bằng 8 m vải) là số tạm, chưa có số thật từ xưởng.
- Chưa có: tránh lỗi vải, khớp sọc và caro, gom khối ép keo.
- Gói Windows chưa có chữ ký số nên Windows sẽ hỏi lại ở lần mở đầu.
- Đọc DXF mới thử với file do đội tự tạo, chưa có file xuất từ phần mềm rập của xưởng. Mỗi mảnh phải là một block có đường cắt ở lớp 1,
  canh sợi ở lớp 7 và dòng chữ `Size:`. File chỉ có một cỡ kèm bảng nhảy cỡ riêng (.rul) thì chỉ dùng được cỡ đó.
- Trong DXF, canh sợi không cho biết đầu nào là đầu trên. Công cụ giữ chiều các mảnh như hình vẽ trong file.
- DXF (R12) và PLT xuất ra chưa thử trên máy cắt thật. Tọa độ PLT làm tròn 0,025 mm.
- Dấu bấm và đường may chỉ đi theo file tải về, chưa vẽ trên trang web.

## Nguồn ý tưởng
Đọc DXF và ghi PLT viết lại từ `giac_so_do/giac/doc_rap.py` và `xuat.py` của jawy2k7 (nhánh `giac-so-do`, 664ec41).
Ý trộn nhiều cỡ trong một sơ đồ và để CP-SAT chọn tỷ lệ cỡ cùng số lớp lấy từ `giac_so_do/giac/ke_hoach.py` của jawy2k7, viết lại cho vòng
học chiều dài ở đây.
Cách nghĩ "chọn kế hoạch cắt chứ không chỉ xếp khít một sơ đồ", nhiều mục tiêu và số lớp chẵn lấy từ tài liệu và bài nói công khai của
Shapeshifter ([Platform](https://www.shapeshifter.com/platform), [Hamish Dean](https://www.youtube.com/watch?v=8s8rZhQY51U)). Không
dùng mã hay dữ liệu của họ. Lõi xếp rập là `solver_cpp` của repo này.
Phần NFP, quét đường và xếp theo hàng của lõi lấy từ các nhánh `claude/admiring-ptolemy-usnm4e` và `claude/day-do-phu` (tới `4026d67`) của đội.
