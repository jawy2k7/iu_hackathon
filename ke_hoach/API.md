# Hợp đồng giữa máy chủ và giao diện (kế hoạch cắt)

Mọi chiều dài hình học là mm, tổng vải là mét. Lỗi trả `{"loi": "câu tiếng Việt"}` với mã 4xx.
Trục x là chiều dài vải (canh dọc), trục y là khổ vải.

## GET /api/cau-hinh
```json
{"mac_dinh": {"kho_mm": 1500, "dai_ban_mm": 10000, "max_lop": 80, "min_lop": 1, "max_bo": 60, "max_lan_cat": 6,
              "dau_ban_mm": 40, "huong": "moi_bo", "co_doc": 0, "co_ngang": 0, "lop_chan": false, "cat_du": 0, "giay": 300, "gia_cat_m": 8,
              "giu_m": 10},
 "gioi_han": {"kho_mm": [300, 4000], "dai_ban_mm": [500, 30000], "max_lop": [1, 500], "min_lop": [1, 500], "max_bo": [1, 200],
              "max_lan_cat": [1, 60], "dau_ban_mm": [0, 1000], "co_doc": [0, 20], "co_ngang": [0, 20], "cat_du": [0, 20],
              "giay": [15, 300], "so_luong": [1, 20000], "so_co": [1, 12], "gia_cat_m": [0, 200], "giu_m": [0, 200]},
 "huong": [{"id": "mot_chieu", "ten": "Tất cả một chiều", "mo_ta": "..."}, {"id": "moi_bo", ...}, {"id": "manh_180", ...}, {"id": "tu_do", ...}],
 "ti_le_co": {"XS": [0.94, 0.90], "S": [0.97, 0.95], "M": [1, 1], "L": [1.03, 1.05], "XL": [1.06, 1.10]},
 "wash": [{"id": "khong", "ten": "Không bù", "co_doc": 0, "co_ngang": 0}, {"id": "nhe", "ten": "Wash nhẹ (ví dụ)", ...}, ...],
 "mau": [{"id": "r01_quan_jean", "ten": "Quần jean", "so_manh": 14}]}
```
## GET /api/mau/<id>  → `{"ten", "pieces": [{"id", "quantity", "vertices": [[x,y],…]} | {"id","quantity","radius"}]}`

## POST /api/jobs
```json
{"ten": "Đơn thử", "rap": {"mau": "r01_quan_jean"},
 "co": [{"ten": "S", "so_luong": 37, "ti_le": [0.97, 0.95]}, {"ten": "M", "so_luong": 83, "ti_le": [1, 1]}],
 "cai_dat": {…các khóa trong mac_dinh, thiếu khóa nào thì lấy mặc định…}}
```
Mỗi dòng của `co` có thể kèm `co_doc`, `co_ngang` (bù co riêng của dòng đó, thay cho mức chung) và `rap_co` (tên cỡ trong file rập, khi
hai dòng dùng chung một cỡ). Nhờ vậy một đơn trộn được hai mức wash: `{"ten": "M W2", "rap_co": "M", "so_luong": 20, "co_doc": 5, "co_ngang": 2.5}`.
`gia_cat_m`: tiền một lần cắt đổi ra mét vải. Bộ tính tìm kế hoạch rẻ nhất theo số này, kèm phương án hơn và kém một lần cắt nếu có ích.
`rap` là một trong: `{"mau": id}`; `{"pieces": […]}` (một rập, các cỡ phóng theo `ti_le`);
`{"sizes": [{"size": "S", "pieces": […]}, …]}` (rập thật từng cỡ: `co[].ten` phải trùng `size`, bỏ qua `ti_le`).
Mảnh có thể kèm `"phu": {"bam": [[x,y]], "dui": [[x,y]], "noi_bo": [[[x,y],…]], "may": [[[x,y],…]]}` (dấu bấm, dấu dùi, đường bên trong,
đường may): không dùng khi xếp, chỉ đi theo file SVG, DXF, PLT tải về.
Rập tải lên có thể kèm `"ten_rap": "tên file"`. Trả 200 `{"id": "20261222-191500-ab12"}`.

`max_lan_cat` bỏ trống (hoặc `null`) thì máy chủ tự tính theo đơn: 6, đơn lớn thì theo số lần cần khi phủ 75% mặt bàn cộng 3; trên 6 cỡ thì không ít hơn số cỡ.

`cuon` (không bắt buộc): kho cuộn thật, 1 đến 200 dòng `{"ten": "A1", "met": 98.5, "kho_mm": 1500}`, thiếu `kho_mm` thì lấy khổ của đơn. Có `cuon`
thì `kho_mm` của đơn bị thay bằng khổ cuộn hẹp nhất, và kết quả có thêm phương án `"kho"` (xem dưới). `giu_m`: đầu cuộn dài từ
chừng này mét trở lên thì cất lại kho, không tính là bỏ.

## POST /api/goi-y  → `{"it_nhat": 5, "goi_y": 10}`
Thân như POST /api/jobs. `it_nhat` là cận dưới số lần cắt, `goi_y` là số sẽ dùng khi để trống `max_lan_cat`.

## POST /api/doc-dxf
`{"b64": "nội dung file DXF, base64", "don_vi": "tu_dong|mm|cm|inch"}` → `{"sizes": [{"size", "pieces"}], "don_vi": "mm", "canh_bao": ["…"]}`.
`sizes` dùng thẳng cho `rap` của POST /api/jobs. Lỗi 400 kèm câu nói rõ mảnh nào sai.

## POST /api/gop-don  (ghép đơn nhỏ)
`{"id": ["<mã đơn>", "<mã đơn>", …], "ten": "tên đơn ghép (không bắt buộc)"}` → `{"id"}` của đơn mới, như POST /api/jobs.
Từ 2 đến 6 đơn đã lưu. Đơn mới có `rap.sizes`, mỗi dòng cỡ tên `"A·M"`, `"B·M"`… (A là đơn đứng đầu danh sách), rập đã phóng cỡ, độ co
ghi theo từng dòng, số lần cắt tối đa tự tính, thêm khóa `ghep: {"don": [tên các đơn], "canh_bao": […]}`. Lỗi 400 kèm câu khi khổ vải,
chiều dài bàn, lớp tối đa hoặc tối thiểu, hướng, lớp chẵn, cắt dư, thừa hai đầu hay giá cắt khác nhau, hoặc tổng quá 12 cỡ.
`max_bo` lấy mức nhỏ nhất. Loại vải và màu máy chủ không biết: người dùng phải tự xác nhận trước khi gọi.

## GET /api/jobs → `[{"id","ten","tao_luc","trang_thai","tong_bo","so_co","mau": false, "tom_tat": null | {"tong_vai_m","so_lan_cat","do_phu"}}]` mới nhất trước

## GET /api/jobs/<id>
```json
{"id", "ten", "tao_luc": "2026-12-22T19:15:00+07:00", "trang_thai": "cho|chay|xong|loi|huy", "vi_tri_cho": 0,
 "tien_do": 0.42, "giay_da_chay": 126, "giay_toi_da": 300, "buoc": "Đang xếp liền sơ đồ 5 S, 12 M", "loi": null,
 "canh_bao": ["…"], "don": {…đúng như thân POST, rap chỉ còn tên…}, "ket_qua": null | KET_QUA}
```
`ket_qua` có thể xuất hiện khi còn đang chạy (phương án tạm, hợp lệ) và tốt dần lên.

### KET_QUA
```json
{"phuong_an": [
   {"id": "k2", "so_lan_cat": 2, "tong_vai_m": 62.58, "do_phu": 0.822, "nhan": ["it_lan_cat"],
    "cat_du": {"S": 0, "M": 0, "L": 0},
    "so_do": [{"id": "s1", "bo": {"S": 5, "M": 15, "L": 5}, "so_bo": 25, "tong_lop": 5, "lop_tung_lan": [5], "stt": 1,
               "dai_mm": 8500.2, "do_phu": 0.827, "vai_m": 42.7}]}],
 "cat_rieng": "rieng", "ban_tam": false}
```
- `phuong_an` xếp theo `so_lan_cat` tăng dần và `tong_vai_m` giảm dần: phương án sau tốn thêm lần cắt nhưng ít vải hơn.
- `nhan`: `it_lan_cat` (đầu danh sách), `it_vai` (cuối danh sách). Danh sách có thể chỉ có một phương án mang cả hai nhãn.
- Phương án `id = "rieng"` (nhãn `cat_rieng`) là cách thường: mỗi cỡ một sơ đồ riêng, chỉ để so sánh, luôn nằm cuối mảng
  và không theo thứ tự trên. Có thể vắng mặt.
- `tong_vai_m` đã gồm phần thừa hai đầu mỗi lớp. `do_phu` của phương án tính trên toàn bộ vải đó.
- Giao diện tự tính phương án **nên chọn** = nhỏ nhất của `tong_vai_m + so_lan_cat × quy_doi`, `quy_doi` là số mét vải đổi lấy
  một lần cắt (người dùng kéo, ban đầu lấy `gia_cat_m` của đơn), không phải chạy lại.

- `stt` là số thứ tự sơ đồ trong phương án (1, 2, …). Màn hình, bảng CSV, tên file tải và bản in đều gọi "Sơ đồ <stt>"; `id`
  chỉ dùng để tải hình, là duy nhất trong cả đơn.
- Cách thường được phép vượt số lần cắt tối đa; khi đó phương án `rieng` có `"vuot_lan_cat": true` và phải ghi rõ trên trang.
- `dai_mm + dau_ban_mm ≤ dai_ban_mm`: phần thừa hai đầu cũng nằm trên bàn.

## Đơn mẫu có sẵn kết quả
Trong GET /api/jobs, đơn có `"mau": true` là đơn mẫu đã tính sẵn (đi kèm phần mềm): luôn nằm cuối danh sách, mở được ngay,
không xóa được. Dùng cho nút "Xem kết quả mẫu".

## GET /api/jobs/<id>/don.json → đúng thân POST đã gửi, để nạp lại vào biểu mẫu ("Sửa đơn này")

## GET /api/jobs/<id>/so-do/<sơ đồ>.json
`{"id", "W": 1500, "dai_mm": 8500.2, "bo": {…}, "manh": [{"co": "S", "bo": 1, "id": "ThanTruoc", "nguoc": false, "dinh": [[x,y],…]} | {…, "tam": [x,y], "r": 30}]}`

## POST /api/jobs/<id>/so-do/<sơ đồ>/kiem và …/luu  (sửa bằng tay)
`{"doi": {"<số thứ tự mảnh trong manh>": [dx_mm, dy_mm, quay_180]}}` → `{"hop_le", "dai_mm", "do_phu", "cham": [số thứ tự], "loi": ["câu"]}`.
`luu` mà hợp lệ thì ghi thành sơ đồ mới, thay vào mọi phương án đang dùng sơ đồ cũ và trả thêm `id` mới; sơ đồ đó có `"sua_tay": true`.
Sơ đồ thuộc phương án `kho` đổi chiều dài thì phần còn của từng cuộn được tính lại; nếu có cuộn không còn đủ vải thì phương án `kho` bị bỏ và kết quả có `"bo_kho": true`.
Tọa độ tính lại từ rập gốc và kiểm bằng cùng bộ kiểm với bản tự động. Đơn mẫu chỉ kiểm được, không lưu được.

## POST /api/jobs/<id>/<phương án>/cuon  (chia cuộn vải)
`{"cuon": [{"ten": "A1", "met": 98.5}]}` → `{"cuon": [{"ten", "met", "dung", "lop": {"<stt>": số lớp}, "con_m", "goi_y"}], "mo", "dau_cuon_m", "can_m", "toi_uu"}`.
Mỗi lớp lấy trọn từ một cuộn. `goi_y`: sơ đồ ngắn của chính đơn này còn cắt vừa đầu cuộn.

## Phương án `"kho"` (kế hoạch theo kho cuộn)
Có khi đơn gửi kèm `cuon`, hoặc sau khi gọi `/theo-kho`. Luôn nằm cuối mảng `phuong_an`, không tính vào `tom_tat`. Khác phương án thường:
mỗi sơ đồ có `kho_mm` riêng (tối đa 3 khổ), và có thêm
```json
"kho_cuon": {"giu_m": 10, "trai_m": 1385.1, "bo_m": 8.8, "tra_m": 34.5, "cuon_mo": 18, "cuon_do": 1, "len_lai": 12, "lan_cat": 3, "thieu_bo": 0, "chi_phi_m": 1423.3,
  "phieu": [{"so_do": 1, "lop": 80, "cuon": [{"cuon": "A1", "lop": 12, "mo_do": false}]}],
  "cuon": [{"ten": "A1", "met": 98.5, "kho_mm": 1500, "lop": {"1": 12}, "con_m": 0.4, "viec": "bo|tra_kho|khong_dung"}],
  "thieu": {"M": 12}, "mua_them_m": 18.2, "moc": {"lan_luot": {…}, "chia_sau": {…} | null}}
```
- `phieu`: từng lần cắt theo thứ tự, lấy mấy lớp từ cuộn nào. Mỗi lớp lấy trọn từ một cuộn, không nối vải.
  `mo_do`: cuộn này đã mở ở lần cắt trước, lớp trải trên phần còn lại. Sơ đồ ngắn trải trên đầu cuộn luôn đứng cuối phiếu.
- `chi_phi_m` = `trai_m` + `bo_m` + `lan_cat` × `gia_cat_m` + `cuon_do` × 3 (số cuộn mở dở phải cất lại) + 0,2 × `len_lai` (số lần đưa lại lên bàn một cuộn đã mở). Kho không đủ vải thì `thieu` khác rỗng, `mua_them_m` là số mét cần mua thêm.
- `moc`: cùng đơn, cùng các cuộn, nhưng kế hoạch lập theo khổ hẹp nhất. `lan_luot`: cắt từng sơ đồ một, mỗi lớp lấy từ cuộn đầu tiên trong danh sách còn đủ dài; `chia_sau`: chia cuộn tối ưu.

## POST /api/jobs/<id>/theo-kho  (tính lại theo kho cuộn, vài giây)
`{"cuon": […], "da_cat": {"M": 40}, "giu_m": 10}` → phương án `"kho"` mới, thay phương án `"kho"` cũ. Chỉ dùng các sơ đồ đã xếp của đơn
(`bang_so_do.json`) nên không xếp lại. `da_cat`: số bộ đã cắt xong của từng cỡ, chỉ lập kế hoạch cho phần còn lại; khi đó phương án có thêm
`da_cat`. Đơn tính không kèm cuộn vẫn gọi được. Đơn mẫu tính được nhưng không lưu. Lỗi 400 khi đơn đang chạy hoặc khi mọi cuộn đều hẹp hơn sơ đồ hẹp nhất.

## Tải file
`/api/jobs/<id>/<phương án>/<stt>.svg`, `/api/jobs/<id>/<phương án>/<stt>.dxf`, `/api/jobs/<id>/<phương án>/<stt>.plt`, `/api/jobs/<id>/<phương án>.csv` (cả `rieng`, `kho`; file của `kho` có thêm phiếu trải và tình trạng từng cuộn), `/api/jobs/<id>/ket-qua.json`

## POST /api/jobs/<id>/huy, POST /api/jobs/<id>/xoa → `{"ok": true}`
Mọi POST phải có `Content-Type: application/json` và thân JSON (`{}` nếu không có gì). Xóa đơn đang chạy được: máy chủ tự dừng rồi xóa.
