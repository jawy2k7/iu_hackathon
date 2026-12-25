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
| `sua.py`, `cuon.py` | Sửa sơ đồ bằng tay, chia cuộn vải |
| `goi_windows.py` | Gói bản Windows bấm đúp là chạy |
| `server.py`, `API.md` | Máy chủ và hợp đồng với giao diện |
| `static/` | Giao diện, không cần internet |
| `mau/` | Đơn mẫu đã tính sẵn |
| `dong_goi.py` | Đóng giao diện và đơn mẫu thành một file HTML chỉ xem |

Test: `uv run python -m unittest tests.test_ke_hoach tests.test_dxf_plt`. Đo: `uv run python scripts/do_ke_hoach.py --help`.

## Kết quả đo
200 đơn giữ riêng của bộ theo cơ cấu sản phẩm (`benchmarks/don_xuong`, `co_cau.json`, tập holdout, chấm đúng một lần), 402.010 cái,
mỗi đơn 300 giây, 2 luồng, máy GitHub Actions, đêm 23/12/2026. Chi phí = mét vải + 8,33 m cho mỗi lần cắt.

| | Mỗi cỡ cắt riêng (lấy lần tốt hơn trong hai lần chạy) | Bản chiều 23/12 (`6901287`) | Bản này |
|---|---:|---:|---:|
| Tổng số lần cắt | 2.077 | 1.024 | **1.007** |
| Tổng vải (km) | 276,8 | 278,9 | **272,5** |
| Đơn ra kế hoạch | 200 | 200 | 200 |

- So với bản chiều 23/12, trung bình cặp: chi phí −1,97% ± 0,09 mỗi đơn, tổng −2,26%, rẻ hơn ở 189/200 đơn. Phần lớn nhờ lõi xếp mới.
- Độ phủ trung bình: 85,4% khi mỗi bộ một chiều (135 đơn), 82,4% khi tất cả một chiều (65 đơn).
- Theo nhóm hàng: denim 84,5% (54 đơn), dệt kim 84,2% (90), dệt thoi 85,0% (46), khác 83,5% (10). Thấp nhất là áo ngực thể thao 81,0%.
- Cơ cấu denim 27, dệt kim 45, dệt thoi 23, khác 5 là **ước lượng**; sửa `co_cau.json` rồi sinh lại nếu có số thật.

So với `giac-so-do` bản `bbb220d` (24/12, 1:27) trên các đơn val đọc được số (75 đơn), 2 luồng mỗi công cụ, hai đơn song song: bản này ra kế hoạch 75/75 đơn,
`giac` 65/75 và 67/75 với hai cấu hình (các đơn còn lại hết giờ). Trên 68 đơn `giac` giải được bằng ít nhất một cấu hình, lấy cấu hình tốt hơn
của `giac`: chi phí bản này −3,1% ± 0,3 khi chạy 60 giây và −4,4% ± 0,3 khi chạy 300 giây (`giac` trung bình 67 giây).
Đơn có lớp tối thiểu, lớp chẵn hoặc cho cắt dư không đưa vào phép so này vì `giac` không có các lựa chọn đó.

Chạy lại 1.027 đơn cũ, 60 giây mỗi đơn, để canh không hỏng gì: trên 599 đơn đọc được số ở cả hai bản, chi phí −1,48% ± 0,06 mỗi đơn, tổng
−2,33%, rẻ hơn ở 483 đơn, đắt hơn ở 26 đơn. Có 1 đơn không ra kế hoạch, ở cả bản cũ lẫn bản này.

Mỗi đơn chạy một lần. Rập tự sinh hoặc lấy từ đề thi, chưa có rập của xưởng. Bộ đơn và script đo do cùng một công cụ AI viết ra.
Tắt từng phần để đo: `KH_COT=0` (chọn lại theo chiều dài đã đo), `KH_DON=0` (dồn đuôi), `KH_CHIA=0` (`nest chia` góp ý), `KH_ML=0` (mô hình đoán chiều dài), `KH_CO="..."` (thêm
cờ cho lõi khi đo thử; mặc định để lõi tự chọn cách dựng).

## Đoán chiều dài sơ đồ bằng mô hình học sẵn (mặc định bật)

Từ 25/12/2026 mặc định bật. `KH_ML=0` để tắt, `KH_ML=2` dùng công thức ba số thay cho cây. Cây LightGBM đọc từ `doan_dai.json`, lúc chạy không
cần cài LightGBM; thiếu tệp này thì công cụ báo ra stderr và chạy như cũ.

Mô hình đoán chiều dài sơ đồ từ hình rập và số bộ từng cỡ, khoảng 0,2 ms một cách ghép, rồi được chỉnh theo các sơ đồ dài đã xếp của
chính đơn đó. Nhờ vậy lọc được hàng trăm cách ghép cỡ và chỉ xếp thật vài cách tốt nhất. Mã ở `doan_dai.py`, vòng chọn là `Lap._vong_ml`.
Kế hoạch xuất ra vẫn là sơ đồ đã xếp thật và đã kiểm tra, mô hình không quyết định độ hợp lệ.

Xác nhận trên 200 đơn val theo cơ cấu sản phẩm, chạy một lần, không chỉnh gì theo val. So với bản `96e7f9a`, cùng đơn, cùng máy, 2 luồng mỗi đơn:

| | Chi phí mỗi đơn, 60 giây | Số lần cắt, 60 giây | Chi phí mỗi đơn, 300 giây | Số lần cắt, 300 giây |
|---|---|---|---|---|
| Tắt | 0 | 1.067 | 0 | 1.016 |
| `KH_ML=2` (công thức) | −0,30% ± 0,07 | 1.005 | −0,21% ± 0,09 | 959 |
| `KH_ML=1` (LightGBM) | −0,54% ± 0,09 | 977 | −0,36% ± 0,07 | 949 |

Cả 600 lượt ở mỗi mức thời gian đều ra kế hoạch. `KH_ML=1` so thẳng với `KH_ML=2`: −0,23% ± 0,07 (60 giây), −0,15% ± 0,06 (300 giây). Không phải đơn nào cũng
rẻ hơn: ở 60 giây `KH_ML=1` rẻ hơn 129 đơn, đắt hơn 66 đơn (4 đơn đắt hơn quá 1%, nhiều nhất 4,5%). Trong các đơn này chưa có rập của xưởng.
Mô hình chỉ học từ đơn "tất cả một chiều" và "mỗi bộ một chiều", 200 đơn val ở trên cũng vậy. Hai kiểu còn lại đo riêng trên cùng 200 đơn val,
60 giây, chạy một lần, so với tắt: từng mảnh 0/180 −0,46% ± 0,09 (1.048 → 993 lần cắt), tự do −0,11% ± 0,05; đơn nào cũng ra kế hoạch. Ở hai kiểu
này cây không hơn công thức ba số (−0,05% ± 0,06 và +0,04% ± 0,04): phần lợi đến từ cách tìm mới, không phải từ cây.
Dữ liệu học là sơ đồ do chính lõi của đội xếp trên các đơn train; script sinh dữ liệu và học ở nhánh `claude/day-do-phu`, thư mục `thu_ml/`.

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
Phần NFP, quét đường và xếp theo hàng của lõi lấy từ các nhánh `claude/admiring-ptolemy-usnm4e` và `claude/day-do-phu` (tới `bf2fa00`) của đội.
