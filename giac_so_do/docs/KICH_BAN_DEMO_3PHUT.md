# Kịch bản demo 3 phút và checklist phòng thủ 24h Chung kết

- **Phần A** dùng để quay video hoặc thuyết trình đúng 3 phút (nộp 25/12).
- **Phần B** dùng trong 24h Chung kết (26–27/12). Lệnh ghi rõ thư mục chạy; "gốc repo" là thư mục chứa `solver_cpp/`.

---

## Phần A. Kịch bản 0:00–3:00

### Chuẩn bị trước khi bấm quay

1. Khởi động: `sh scripts/chay_demo.sh` (trong `giac_so_do/`), mở `http://127.0.0.1:8765`.
2. Tắt Wi-Fi để chứng minh chạy offline. Cho phép pop-up với `127.0.0.1` để bản in tự mở.
3. Chạy nháp trọn kịch bản một lần, ghi lại thời gian chờ thật của từng nút. Bước nào chờ lâu hơn mốc dưới đây thì cắt đoạn chờ khi dựng video và ghi chữ "đã cắt thời gian chờ".
4. Để sẵn một tab đã chạy xong. Khi thuyết trình trực tiếp mà máy chậm thì chuyển sang tab này.

### Mốc thời gian

| Mốc | Thao tác trên màn hình | Lời nói |
|---|---|---|
| **0:00–0:25** Vấn đề & kiến trúc | Trang chủ NestFlow, lướt qua 5 thẻ bên trái | "Vải là khoản chi lớn của một đơn may. NestFlow nhận đơn hàng nhiều size, chia bàn cắt rồi giác sơ đồ. Bộ não gồm hai phần: OR-Tools chia đơn, lõi C++ xếp mảnh bằng hình học vector. Một bộ kiểm định độc lập soát lại từng sơ đồ. Tất cả chạy trên máy này, không cần mạng." |
| **0:25–0:55** Demo sọc + lỗi | Chọn tab **Rập DXF của xưởng**, bấm **Demo sọc + lỗi** (nút tự nạp rập và chạy ngay). Chỉ vào ô lỗi đỏ, sọc vải, thẻ kết quả | "Đây là vải sọc 40 × 30 mm, có hai vùng lỗi. Một cú bấm: hệ thống né vùng lỗi, canh sọc giữa thân trước và thân sau, giữ đúng canh sợi. Khe cắt giữa hai mảnh luôn từ 1 mm trở lên." |
| **0:55–1:30** Khóa mảnh & nén chặt | Bấm một mảnh, **Khóa mảnh**, rồi **Giác phần còn lại**. Sau đó bấm **Nén chặt (SS-Opt)**, chỉ vào số mm rút ngắn | "Thợ giác vẫn là người quyết định. Tôi khóa mảnh đã ưng, máy giác lại phần còn lại quanh nó. Nén chặt dồn sát các mảnh để rút ngắn sơ đồ. Nếu không ngắn hơn, bản cũ được giữ nguyên." |
| **1:30–2:00** Điểm nối vải, Y-band, Pareto | Bật **Điểm nối vải**, chỉ vào nhãn `SPLICE #1` và **Lệch Y**. Bấm **So 3 mục tiêu (Pareto)** | "Khi cây vải hết giữa bàn, thợ biết nối ở đâu để ít phí nhất. Y-band báo nguy cơ lệch màu theo khổ vải. Bảng Pareto đặt ba phương án cạnh nhau: ít vải nhất, rẻ nhất, ít bàn cắt nhất." |
| **2:00–2:30** Báo cáo & file máy cắt | Bấm **Xuất báo cáo SX**, cuộn qua KPI và sơ đồ, chỉ nút **In / Lưu PDF**. Quay lại chỉ các nút **DXF**, **PLT**, **ISO .cut** | "Một cú bấm ra báo cáo A4 cho quản đốc: mét vải, định mức, chi phí, sơ đồ vector và mã lưu vết SHA-256. File cho máy cắt có DXF, PLT và ISO." |
| **2:30–3:00** Số liệu & cam kết | Màn hình kết: 3 con số lớn | "Trên PPJ-Bench v1, 333 trên 333 ca đạt kiểm định. Mười hai đơn hàng doanh nghiệp đều có phương án hợp lệ ở cả bốn chế độ canh sợi, và với vải một chiều, phiên bản này bớt được gần 123 mét vải so với phiên bản trước. Chạy offline hoàn toàn, không dùng thư viện GPL. Cảm ơn ban giám khảo." |

### Màn hình kết (một slide, 3 dòng)

- **333/333** ca PPJ-Bench v1 đạt kiểm định
- **−122,8 m vải, −7,14 triệu VNĐ** trên 12 PO vải 1 chiều, so với phiên bản Wave 2.1
- **100% offline, 0 GPL/AGPL**

### Câu hỏi dễ gặp

| Câu hỏi | Trả lời ngắn |
|---|---|
| "Tiết kiệm 122,8 m là so với xưởng thật?" | Không. Đó là so với phiên bản Wave 2.1 của chính hệ thống, trên 12 PO của PPJ-Bench v1 ở chế độ 1 chiều: giảm 0,28% chi phí, 11/12 PO rẻ hơn. Ba chế độ còn lại chênh trong khoảng sai số đo. So với xưởng thì dùng nút **Đối chứng với xưởng** và số thật của xưởng. |
| "Có vượt kỷ lục thế giới không?" | Chưa. So với Sparrow quy đổi sang khe 1 mm: `mao/chuan_esicup` thấp hơn `0,40 đ%` (`85,04%`), `trousers/nghieng_2` thấp hơn `1,88 đ%` (`89,25%`), `swim/nghieng_2` thấp hơn `3,61 đ%` (`73,78%`), xa nhất là `shirts` thấp hơn `4,03 đ%`. Sparrow chạy 20 phút mỗi lần (trung bình 100 lần, arXiv 2509.13329, Bảng 2), còn `nest` chạy khoảng 4 giây. Phải quy đổi vì bài báo không dùng khe 1 mm. |
| "Sao tin sơ đồ hợp lệ?" | `src/verifier.py` tách khỏi bộ giải, kiểm bằng hình học vector, có thể chạy tại chỗ trên file kết quả. |

---

## Phần B. Checklist phòng thủ 24h Chung kết (26–27/12)

### B1. Kiểm nhanh khi vừa tới nơi

Chạy lần lượt, dừng lại ở lệnh đầu tiên bị lỗi.

| # | Thư mục | Lệnh | Đạt khi |
|---|---|---|---|
| 1 | gốc repo | `sh solver_cpp/build.sh` | in `built …/bin/nest`, không cảnh báo |
| 2 | `giac_so_do/` | `uv sync` (cần mạng, làm **trước** khi tới) | có `.venv/bin/python` |
| 3 | `giac_so_do/` | `.venv/bin/python -m unittest discover -s tests` | `OK` |
| 4 | gốc repo | `python solver_cpp/tools/bench.py tests/stress/s*.json --time 20 --jobs 1 -- --threads 8` | cuối bảng ghi `invalid=0` (14 ca, khoảng 5 phút) |
| 5 | `giac_so_do/` | `uv run --offline python scripts/kiem_giay_phep.py` | không có gói GPL/AGPL |

`bench.py` và `checker.py` cần `numpy`; hãy dùng Python có sẵn gói này.

Kiểm ASan/UBSan, chỉ cần khi vừa sửa C++ (gốc repo):

```sh
g++ -std=c++17 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -pthread -o /tmp/nest_asan solver_cpp/src/*.cpp
python solver_cpp/tools/bench.py tests/stress/s*.json --solver /tmp/nest_asan --time 20 --jobs 1 -- --threads 2
```

Đạt khi `invalid=0` và cột lỗi không có `AddressSanitizer` hay `runtime error`. Bản này chạy chậm hơn nhiều nên số bộ `n` thấp hơn là bình thường. Lỗi UBSan mặc định chỉ in ra màn hình, muốn chương trình dừng hẳn thì đặt `UBSAN_OPTIONS=halt_on_error=1` trước lệnh thứ hai.

Kiểm một file kết quả bằng hai bộ kiểm độc lập (gốc repo):

```sh
python -m src.verifier input.json output.json --json
python solver_cpp/tools/checker.py input.json output.json
```

### B2. Cheat-sheet cờ `nest`

Mẫu lệnh (gốc repo): `solver_cpp/bin/nest input.json output.json --time 100 --threads 8`

| Đề yêu cầu | Cờ | Lưu ý |
|---|---|---|
| Xoay góc bất kỳ | `--free` | Mặc định ưu tiên bội số 90° khi mảnh vừa. Bị bỏ qua nếu bật `--grain` hoặc `--one-way`. |
| Theo canh sợi, được quay 180° | `--grain` | Chỉ 0° và 180°. |
| Vải tuyết, nhung, in một chiều | `--one-way` | Chỉ 0°. |
| Cho nghiêng nhẹ | `--grain --tilt 2` | Phải đi cùng `--grain` hoặc `--one-way`. Mảnh nghiêng **đúng** ±2° (không phải mọi góc trong khoảng), tối đa 15. |
| Vải có vùng lỗi | `--defects loi.json` | `[[x0,y0,x1,y1], …]` theo mm, hoặc `{"defects": […], "defect_gap": 5}`. |
| Mỗi mảnh một luật góc | `--piece-rules luat.json` | `{"THAN_TRUOC": [0, 180], "TUI": [0, 90, 180, 270]}`, góc theo độ, ngược chiều kim đồng hồ. |
| Đổi khe cắt | `--gap 3` | Từ 1.0001 đến 100 mm. Nhớ kiểm lại bằng `python -m src.verifier … --gap 3`. |
| Đổi hạn thời gian | `--time 50` | Tổng thời gian kể cả ghi file. Đặt thấp hơn hạn của đề khoảng 15% (đề 120 giây thì dùng 100). |
| Máy ít nhân | `--threads 4` | Mặc định là số nhân máy, tối đa 8. |
| Xếp đúng N bộ, dải ngắn nhất | `--sets N --grain` | In chiều dài và phần vải dư ra stderr. |
| Xem bộ giải đang làm gì | `--stats`, `--report bao_cao.json` | Chỉ dùng khi gỡ lỗi. |

### B3. Đề đổi format JSON: thích nghi trong 15 phút

Nguyên tắc: **không sửa C++**. Viết một file Python nhỏ đổi đề mới sang format `nest` hiểu, gọi `nest`, rồi đổi kết quả sang format đề cần.

Format vào của `nest`:

```json
{"L": 6000, "W": 1500, "pieces": [
  {"id": "A", "quantity": 2, "vertices": [[0, 0], [80, 0], [80, 60]]},
  {"id": "B", "quantity": 1, "radius": 25}]}
```

Trường tùy chọn: mỗi mảnh có `allowed_angles`, `match_group`; toàn đề có `defects`, `defect_gap`, `pattern_repeat`.

Format ra: `{"placements": [{"set_id", "piece_id", "vertices" hoặc "center", …}]}`. Đa giác có thêm `rotation`, `x`, `y`; mọi mảnh có thêm `piece_ref`.

| Phút | Việc |
|---|---|
| 0–3 | Đọc đề, ghi ra giấy: đơn vị (mm, cm, inch), chiều trục y, tên trường, góc theo độ hay radian, đầu ra cần đỉnh hay `(góc, x, y)`. |
| 3–8 | Sửa hai hàm `doi_vao` và `doi_ra` trong khung dưới đây. |
| 8–11 | Chạy đề nhỏ nhất với `--time 10`. Kiểm bằng `src.verifier` trên cặp file **trung gian**. |
| 11–13 | Mở file đầu ra cuối, so tay một mảnh: đúng đơn vị, đúng thứ tự đỉnh, đúng trục. |
| 13–15 | Chạy lại với hạn thời gian thật, lưu bản dự phòng. |

```python
"""Đổi format đề mới. Chạy: python doi_format.py de_moi.json ket_qua.json"""
import json, subprocess, sys
from pathlib import Path

DON_VI = 1.0  # đề dùng cm thì 10.0, inch thì 25.4


def doi_vao(de: dict) -> dict:
    manh = [{"id": str(p["name"]), "quantity": int(p["count"]),
             "vertices": [[x * DON_VI, y * DON_VI] for x, y in p["points"]]} for p in de["parts"]]
    return {"L": de["sheet"]["length"] * DON_VI, "W": de["sheet"]["width"] * DON_VI, "pieces": manh}


def doi_ra(kq: dict) -> dict:
    return {"result": [{"name": p["piece_id"], "set": p["set_id"],
                        "points": [[x / DON_VI, y / DON_VI] for x, y in p["vertices"]]} for p in kq["placements"]]}


de, ra = Path(sys.argv[1]), Path(sys.argv[2])
tam_vao, tam_ra = ra.with_suffix(".vao.json"), ra.with_suffix(".ra.json")
tam_vao.write_text(json.dumps(doi_vao(json.loads(de.read_text(encoding="utf-8")))), encoding="utf-8")
subprocess.run(["solver_cpp/bin/nest", str(tam_vao), str(tam_ra), "--time", "100"], check=True)
subprocess.run([sys.executable, "-m", "src.verifier", str(tam_vao), str(tam_ra)], check=True)
ra.write_text(json.dumps(doi_ra(json.loads(tam_ra.read_text(encoding="utf-8")))), encoding="utf-8")
```

Khung này dùng tên trường ví dụ (`parts`, `name`, `points`…), chưa xử lý hình tròn. Chạy ở gốc repo.

Bẫy hay gặp:

- **Trục y hướng xuống:** đổi `y` thành `W − y` ở cả đầu vào và đầu ra. Chỉ lật một phía là **lật gương mảnh**, vi phạm đề.
- **Đề cho hộp bao thay vì đỉnh:** tự dựng 4 đỉnh theo ngược chiều kim đồng hồ.
- **Làm tròn khi xuất:** giữ ít nhất 10 chữ số thập phân. Làm tròn 2 chữ số có thể làm khe tụt dưới 1 mm.
- **Đề đổi khe theo cm hoặc inch:** `--gap` luôn tính bằng mm.

### B4. Khi có sự cố

| Hiện tượng | Xử lý |
|---|---|
| Web báo cổng đã dùng | `PORT=9000 sh scripts/chay_demo.sh` |
| Báo thiếu `.venv` | `uv sync` trong `giac_so_do/`; không có mạng thì chép `.venv` từ máy cùng hệ điều hành và cùng đường dẫn |
| Bấm **Xuất báo cáo SX** không mở tab | Trình duyệt chặn pop-up. File `.html` vẫn được tải về, mở từ thư mục tải |
| Báo cáo có khung đỏ **KHÔNG HỢP LỆ** | Có mảnh sửa tay bị chồng hoặc ra ngoài vải. Sửa lại hoặc chạy lại rồi xuất bản mới |
| Lỗi build `-static` trên Linux | `STATIC= sh solver_cpp/build.sh` |
| Kết quả sai sau khi sửa C++ | Quay về commit chạy tốt gần nhất, build lại, chạy lại mục B1 |

### B5. Trước khi nộp

- [ ] `python solve.py input.json output.json` chạy được trên máy sạch, nếu đề yêu cầu đúng lệnh này
- [ ] B1 mục 1, 3, 4, 5 đều đạt trên đúng commit sẽ nộp
- [ ] `AI_USAGE.md` và `PROGRESS.md` đã cập nhật (khai báo AI thiếu bị phạt tới 30 điểm)
- [ ] Không có dataset, `.venv`, `ket_qua/` trong commit
- [ ] Video dài không quá 3:00, xem lại một lượt có tiếng
