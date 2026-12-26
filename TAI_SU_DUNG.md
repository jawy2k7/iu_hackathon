# Dùng lại phần tái lập ShapeShifter ở Vòng Chung kết

Phần này đi từ rập CAD và đơn hàng tới kế hoạch cắt, sơ đồ và file cho máy cắt, chạy không cần mạng. Tài liệu nói cách chép sang repo mới cho
đúng thể lệ, việc nào gọi hàm nào, số nào được nói với giám khảo. Mọi lệnh và đoạn mã ở đây đã chạy thử trong một thư mục trống.

**Bản được dùng lại là commit `d39d7cd`**, lên GitHub lúc 18:07 ngày 25/12/2026. Tài liệu này và hai script `dong_goi_co_san.py`, `vi_du_dung_lai.py`
lên GitHub sau giờ khai mạc, nên chỉ để đọc và chạy từ repo cũ: **không chép vào repo mới**.

## 1. Luật phải nhớ

| Điều | Nội dung | Đội phải làm |
|---|---|---|
| 9.1 | Mã của sản phẩm chung kết viết trong 24+ giờ thi; sản phẩm kế thừa Vòng loại và phát triển thêm; mở repo mới **sau** khi công bố đề, commit ít nhất mỗi 2 giờ | Tạo repo sau 08:00 ngày 26/12, mã cũ để riêng một thư mục |
| 9.2 | Mã có sẵn của đội chỉ được dùng nếu đã công khai **trước ngày khai mạc** và khai báo đủ; phần này không tính điểm sáng tạo, kỹ thuật | Chỉ lấy commit `d39d7cd`; không lấy thứ gì push từ ngày 26/12 |
| 10, 32 | Khai báo công cụ AI và mã có sẵn. Thiếu hoặc sai: trừ tới 30 điểm hoặc truất quyền thi | Dán mục 8 vào README của repo mới |

**Cần hỏi BTC trước khi chép**, vì Điều 9.1 và 9.2 đọc chặt thì ngược nhau:

> Đội em có mã nguồn viết trước cuộc thi, đã công khai trên GitHub trước ngày 26/12. Đội em chép vào thư mục riêng `co_san/` trong repo mới, khai báo
> theo Điều 9.2 và không tính vào phần làm trong 24 giờ. Như vậy có đúng Điều 9.1 không ạ?

BTC trả lời không thì vẫn dùng được tài liệu này để viết lại, nhưng không chép `co_san/`.

## 2. Chép sang repo mới

Làm trong giờ đầu, mất khoảng 5 phút. Cần g++ hoặc clang++, `uv`, và mạng cho lần cài đầu.

```bash
# trong repo cũ, nhánh claude/kho-cuon; script luôn lấy đúng commit d39d7cd
python3 scripts/dong_goi_co_san.py ../repo-moi/co_san

# trong repo mới
cd ../repo-moi/co_san
shasum -a 256 -c SHA256SUMS                        # đúng nguyên văn bản đã công khai
sh solver_cpp/build.sh                             # biên dịch hai lõi C++, khoảng 45 giây
(cd giac_so_do && uv sync)                         # tạo giac_so_do/.venv

# quay lại repo cũ, chạy thử 10 việc chính trên bản vừa chép: khoảng 2 phút, phải ra 10/10
cd -
CO_SAN=../repo-moi/co_san ../repo-moi/co_san/giac_so_do/.venv/bin/python scripts/vi_du_dung_lai.py
```

Lần chạy Python đầu tiên sau `uv sync` có thể đứng yên chừng một phút (nạp thư viện lần đầu), không phải treo.

Gói khoảng 3 MB, script ghi thêm `NGUON.md` (địa chỉ repo, commit, số file). Commit `co_san/` thành **một commit riêng**, ghi rõ
"mã có sẵn, Điều 9.2", trước khi viết dòng mới đầu tiên.

```
repo-moi/
  co_san/      mã cũ, giữ nguyên, không sửa
  san_pham/    mã viết trong 24 giờ, gọi sang co_san
  README.md    cài đặt, khai báo mã có sẵn và công cụ AI
```

Không sửa trong `co_san/`: lịch sử commit sẽ cho giám khảo thấy ngay phần nào làm trong 24 giờ. Muốn đổi hành vi thì xem mục 5.

## 3. Việc nào gọi gì

Cột "Ví dụ" là tên hàm trong [scripts/vi_du_dung_lai.py](scripts/vi_du_dung_lai.py), đọc để biết cách gọi, rồi tự viết phần gọi trong `san_pham/`. API cổng 8765 là `giac_so_do/web`,
cổng 8770 là `ke_hoach`.

| Việc (như ShapeShifter) | Gọi hàm | API | Ví dụ |
|---|---|---|---|
| Đọc rập CAD (DXF kiểu AAMA, `.rul`) | `giac.doc_rap.doc_rap`, `doc_rap_kem_rul`; `ke_hoach.dxf.doc_dxf` | 8770 `/api/doc-dxf` | `doc_file_cad` |
| Báo giá nhanh, định mức mét vải mỗi áo, so nhiều khổ | `giac.erp.chay_pre_costing` | 8765 `/api/precosting`, `/api/erp/quote` | `bao_gia` |
| Giác một sơ đồ có luật vải | `giac.quy_tac.giac_co_quy_tac` | 8765 `/api/plan` | `giac_mot_so_do` |
| Canh sọc, né vùng lỗi vải | như trên, đặt `chu_ky_soc_x`, `nhom_canh_soc`, `vung_loi_vai` trong `CauHinh` | 8765 `/api/plan` | `soc_va_loi_vai` |
| Khóa mảnh giác lại, nén chặt, chỗ nối vải | `giac.phan_tich.giac_phan_con_lai`, `nen_chat_so_do`, `tinh_vung_noi_vai` | 8765 `/api/pin-renest`, `/api/optimize-marker` | `sua_so_do` |
| Chia đơn nhiều cỡ thành các sơ đồ | `giac.vong_lap.toi_uu` | 8765 `/api/plan` | `chia_don` |
| Vải chính, lót, keo | `giac.vong_lap.toi_uu_da_ma_vai` | 8765 `/api/plan/multi-fabric` | `nhieu_ma_vai` |
| Nhiều khổ, nhiều lô màu, nhiều độ co | `giac.vong_lap.toi_uu_da_cuon` | 8765 `/api/plan/multi-roll` | `nhieu_cuon` |
| **Kế hoạch cắt trộn cỡ, theo từng cuộn vải trong kho** | `ke_hoach.chay.lap_ke_hoach` | 8770 `/api/jobs`, `/api/jobs/<id>/theo-kho` | `kho_cuon` |
| Ghép đơn nhỏ cắt chung | `ke_hoach.gop.gop_don` | 8770 `/api/gop-don` | `gop_don_nho` |
| File cho máy cắt, máy vẽ | `giac.xuat.xuat` (DXF, SVG, PLT), `xuat_iso_cut` (.cut); `ke_hoach.xuat.*` | tải file ở cả hai cổng | `giac_mot_so_do`, `kho_cuon` |
| Đối chứng với số của xưởng | `giac.erp.doi_chung_shadow_mode` | 8765 `/api/shadow-compare` | `bao_gia` |
| Kiểm sơ đồ độc lập với bộ giải | `giac.kiem_tra.kiem_tra`, `src.so_do.kiem_tra`, `src/verifier.py` | 8765 `/api/recheck` | mọi ví dụ |

Tham số luật vải (hướng canh sợi, độ nghiêng, độ co, khe riêng, ép keo, chống lệch màu…) nằm trong `CauHinh`, file `giac_so_do/giac/cau_hinh.py`,
mỗi trường có chú thích. Dạng dữ liệu cổng 8770: `ke_hoach/API.md`.

**Hai bộ lập kế hoạch, chọn cái nào**

- `ke_hoach`: mặc định cho đơn một loại vải. Rẻ hơn ở phép đo cũ, luôn ra kế hoạch, biết chiều dài từng cuộn. Cần từ 15 giây tới 5 phút.
- `giac.vong_lap`: khi cần nhiều mã vải, lô màu, canh sọc, vùng lỗi, góc riêng từng mảnh, hoặc báo giá dưới 1 phút.

**Hai lõi C++.** `nest` là lõi mặc định. `nest_giac` là lõi cũ, chỉ còn dùng cho canh sọc, vùng lỗi, góc riêng, khóa mảnh và nén chặt; `giac` tự chọn
lõi, người gọi không phải lo.

## 4. Chạy hai web có sẵn

```bash
cd co_san
sh giac_so_do/scripts/chay_demo.sh                       # http://127.0.0.1:8765, giác sơ đồ và báo giá
giac_so_do/.venv/bin/python -m ke_hoach.server           # http://127.0.0.1:8770, kế hoạch cắt và kho cuộn
```

Kịch bản demo 3 phút, cờ dòng lệnh của `nest` và cách đổi format đề trong 15 phút: `giac_so_do/docs/KICH_BAN_DEMO_3PHUT.md`.
Bản trong `co_san/` còn hai số cũ sai (245,5 m; 15,29 triệu) và khoảng cách ESICUP cũ; bản đúng ở nhánh `giac-so-do`, commit `dbe6933`, cũng lên
GitHub ngày 25/12.

## 5. Viết phần mới mà không sửa mã cũ

Hai đoạn mã dưới đây là mẫu cách nối. Phần nối trong sản phẩm phải viết mới trong giờ thi.

**Cách 1, gọi hàm.** Thêm một luật vải bằng cách bọc hàm giác rồi đưa vào `ham_giac`. `toi_uu`, `toi_uu_da_ma_vai`, `toi_uu_da_cuon` và
`chay_pre_costing` đều nhận tham số này.

```python
# san_pham/luat_moi.py
import dataclasses, sys
from pathlib import Path

CO_SAN = Path(__file__).resolve().parents[1] / "co_san"
sys.path[:0] = [str(CO_SAN / "giac_so_do"), str(CO_SAN)]

from giac.cau_hinh import CauHinh
from giac.doc_rap import doc_rap
from giac.kiem_tra import kiem_tra
from giac.quy_tac import giac_co_quy_tac
from giac.vong_lap import toi_uu


def chua_dau_tam(rap, ty_le, cfg):
    """Luật mới: sơ đồ dài hơn 2,5 m phải chừa 100 mm ở đầu tấm để kẹp vải."""
    sd = giac_co_quy_tac(rap, ty_le, cfg)
    return dataclasses.replace(sd, dai=sd.dai + 100) if sd.dai > 2500 else sd


cfg = CauHinh(don_hang={"S": 100, "M": 200, "L": 100})
rap = doc_rap(sys.argv[1], cfg.sizes)
ke_hoach, da_giac, _ = toi_uu(rap, cfg, "re_nhat", ham_giac=chua_dau_tam)
print(ke_hoach, kiem_tra(rap, ke_hoach, da_giac, cfg))
```

**Cách 2, gọi HTTP.** Để hai web cũ chạy như dịch vụ, viết giao diện hoặc tầng mới bên ngoài. Hợp khi cả đội làm song song hoặc phần mới không
viết bằng Python.

```python
import json, time, urllib.request

def goi(duong, than=None):
    r = urllib.request.Request("http://127.0.0.1:8770" + duong, None if than is None else json.dumps(than).encode(),
                               {"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=60) as f:
        return json.load(f)

don = {"ten": "Thử", "rap": {"mau": "r01_quan_jean"}, "co": [{"ten": "M", "so_luong": 30}],
       "cuon": [{"ten": "A1", "met": 40, "kho_mm": 1500}], "cai_dat": {"giay": 15}}
ma = goi("/api/jobs", don)["id"]
while (j := goi(f"/api/jobs/{ma}"))["trang_thai"] in ("cho", "chay"):
    time.sleep(1)
print([(p["id"], p["so_lan_cat"], p["tong_vai_m"]) for p in j["ket_qua"]["phuong_an"]])
```

**Đề yêu cầu gì thì nối vào đâu**

| Đề công bố yêu cầu | Nối vào |
|---|---|
| Định dạng rập khác | Tự đổi sang `{"sizes": [{"size", "pieces": [{"id", "quantity", "vertices"}]}]}`, đưa vào `rap` của `/api/jobs` |
| Định dạng kết quả khác | Đọc `so-do/<id>.json` (tọa độ mm từng mảnh) rồi ghi lại |
| Luật xếp mới | Bọc `ham_giac` như cách 1; luật hình học mới thì viết thêm bước kiểm của riêng nó |
| Giá, mục tiêu mới | Lấy mọi `phuong_an` rồi chấm lại; `gia_cat_m` đổi tiền một lần cắt ra mét vải |
| Theo dõi thực tế ở xưởng (chưa có) | Tầng mới, dùng `/theo-kho` với `da_cat` để tính lại phần chưa cắt trong vài giây |

## 6. Số liệu được dùng

![Kế hoạch theo kho cuộn so với hai cách mốc](results/fig/kho_cuon.png)

| Nội dung | Kết quả | So với | Cách đo |
|---|---|---|---|
| Kế hoạch theo kho cuộn | chi phí **−3,36% ± 0,17** | lấy cuộn theo thứ tự danh sách | Kaggle, 66 đơn, 120 giây, 0 lỗi; so được ở 62 đơn, 4 đơn kia cách mốc thiếu vải |
| | chi phí −0,38% ± 0,15 | lập kế hoạch trước rồi chia cuộn tối ưu | cùng lượt đo; đơn 3.500 m coi như ngang nhau |
| Mẩu đầu cuộn phải bỏ, đơn 3.500 m | 167 m còn **17 m** | lấy cuộn theo danh sách | cùng lượt đo |
| Kế hoạch trộn cỡ | số lần cắt 1.684 còn **993**, vải −0,3%, chi phí −2,3% | mỗi cỡ một sơ đồ riêng, cùng công cụ | 200 đơn giữ riêng, 300 giây |
| Ghép đơn nhỏ | chi phí **−16,5% ± 0,7**, số lần cắt 351 còn 168, vải +0,44% | cắt riêng từng đơn | 60 ca giả lập; lợi hoàn toàn nhờ bớt lần cắt |
| Lõi giác mới | **+1,2 đến +4,0** điểm độ phủ, tùy chế độ canh sợi | lõi cũ của đội | Kaggle, 1.008 lượt ghép cặp, 0 lỗi |
| Độ phủ PPJ-Core | 85,18% hai chiều; 82,41% một chiều | | đo bằng lõi cũ (Wave 4), 333/333 đạt kiểm định |
| ESICUP | **kém** Sparrow 0,40 đến 4,03 điểm | Sparrow chạy 20 phút, của đội khoảng 4 giây | đo bằng lõi cũ, quy đổi khe 1 mm |
| Đường dao chạy không tải | −58,7% đến −65,4% | cắt theo thứ tự chưa tối ưu | ước tính trên sơ đồ, chưa chạy máy thật |

Phải nói kèm:

- Kho cuộn và đơn hàng là **dữ liệu giả lập**. Chưa có số của xưởng nào.
- Giá một lần cắt (8 m vải) và công cất lại cuộn dở (3 m) là số tạm. Xưởng cho nối vải giữa lớp thì mức lợi 3,36% sẽ nhỏ hơn.

Không được nói:

- "Tương đương ShapeShifter" hay "tốt hơn ShapeShifter": chưa hề chạy so trực tiếp. Nói được: làm cùng các khâu báo giá, chia đơn, giác, cắt; chạy
  tại chỗ không cần mạng; có giao diện tiếng Việt.
- "Tiết kiệm 245,5 m / 15,29 triệu": số cũ, sai vì cộng bốn chế độ của cùng 12 đơn. Số đúng là 122,8 m / 7,14 triệu cho 12 đơn vải một chiều,
  so với bản trước của chính đội.

## 7. Lỗi hay gặp

| Hiện tượng | Xử lý |
|---|---|
| "Chưa có lõi xếp rập" | `sh solver_cpp/build.sh` trong `co_san/` |
| `No module named giac` hoặc `ke_hoach` | Thiếu hai dòng `sys.path` ở mục 5, hoặc không dùng `giac_so_do/.venv/bin/python` |
| `uv sync` lỗi vì không có mạng | Chạy trước một lần ở máy đó khi có mạng; lần sau thêm `--offline` |
| Kết quả hai lần chạy hơi khác nhau | Bình thường: bộ giải dừng theo đồng hồ. Khi so sánh phải chạy cùng máy, cùng lúc, nhiều lượt |
| `test_phieu_trai_khop` hỏng khi máy đang bận | Lỗi của test ở bản `d39d7cd` (tính mốc hai lần), không phải của sản phẩm. Chạy lại lúc máy rảnh; không sửa trong `co_san/` |

Test đầy đủ, trong `co_san/`, mỗi lệnh 3 đến 5 phút:

```bash
(cd giac_so_do && .venv/bin/python -m unittest discover -s tests)
giac_so_do/.venv/bin/python -m unittest tests.test_ke_hoach tests.test_gop tests.test_dxf_plt tests.test_kho_cuon tests.test_so_do
```

## 8. Khai báo để dán vào README của repo mới

> **Mã nguồn có sẵn (Điều 9.2).** Thư mục `co_san/` do đội viết trước cuộc thi, công khai tại https://github.com/jawy2k7/iu_hackathon, nhánh
> `claude/kho-cuon`, commit `d39d7cd` (25/12/2026), chép nguyên văn, mã băm từng file trong `co_san/SHA256SUMS`. Gồm: đọc rập DXF, giác sơ đồ (`giac_so_do/`), lập kế
> hoạch cắt (`ke_hoach/`), hai lõi xếp C++ (`solver_cpp/`, `solver_cpp_giac/`) và bộ kiểm (`src/verifier.py`). Phần làm trong 24 giờ thi nằm
> ngoài thư mục này.
>
> **Công cụ AI của phần có sẵn.** Claude, Claude Code, Gemini, Antigravity; chi tiết từng phần trong `co_san/AI_USAGE.md`.
>
> **Thư viện ngoài.** ezdxf (MIT), OR-Tools (Apache-2.0, dùng CP-SAT, GLOP, SCIP); danh sách đủ ở `co_san/giac_so_do/GIAY_PHEP.md`. Hai cách tìm kiếm
> trong lõi C++ viết lại theo ý tưởng của Sparrow (MIT).

Mã viết trong 24 giờ có dùng AI thì mở `AI_USAGE.md` **mới** ở gốc repo mới, không ghi tiếp vào file cũ.
