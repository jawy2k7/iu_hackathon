# Chung kết: kế hoạch cắt và giác sơ đồ

Đọc một file đề, tự lập kế hoạch cắt, giác sơ đồ, kiểm hợp lệ rồi xuất file JSON kết quả. Phần này chỉ có lõi, chưa có giao diện.

## Chạy

Cần Python 3.13, `g++` và CPU có AVX2.

```bash
git clone --single-branch --branch chung-ket-nang-cap https://github.com/jawy2k7/iu_hackathon chung-ket
cd chung-ket/chung_ket
pip install -r requirements.txt
sh build.sh                                                  # khoảng 2 phút, làm một lần
python tools/solve.py data/228.json --time 60 --out ket_qua  # ghi ket_qua/228.json
python -m pytest -q -n 4 tests
```

Tùy chọn của `tools/solve.py`: `--mode one_way|set_way|free`, `--plies` (số lớp tối đa), `--sets` (số bộ tối đa), `--table` (bàn cắt, mm),
`--gap 1` (khe 1 mm, mặc định 0), `--margin` (chừa biên mỗi bên, mặc định 0), `--cores both|so_do|nester` (đo riêng từng lõi), `--seed`.

## Các file

| File | Việc |
|---|---|
| `app/model.py` | Đọc và kiểm file đề, báo lỗi bằng tiếng Việt |
| `app/nest.py` | Gọi hai lõi giác: `so-do` (lõi cũ của đội, `../solver_cpp`) và `nester` (lõi mới, `engine/nester.cpp`) |
| `app/plan.py` | Chọn sơ đồ nào, trải mấy lớp để đúng đơn và ít vải nhất |
| `app/check.py` | Bộ kiểm độc lập theo mục 6 của đề, sai số 0,01 mm |
| `app/report.py` | File JSON kết quả, 8 chỉ tiêu, ba giá trị đề xuất |
| `app/edit.py` | Gợi ý số bộ, khóa chi tiết rồi giác lại, báo thiếu bộ |
| `tools/solve.py` | Chạy từ dòng lệnh |
| `tools/old_plan.py` | Chạy nguyên bộ lập kế hoạch cũ (`../ke_hoach`) theo luật chung kết, để làm mốc |
| `tools/duel.py` | So hai lõi trên cùng một sơ đồ, cùng thời gian |

## Gọi từ code khác

```python
from app.model import parse
from app.nest import Settings
from app.plan import Limits, Planner
from app.report import export, metrics, proposed

problem = parse(du_lieu_json, "228")
planner = Planner(problem, Settings("set_way"), Limits(max_plies=None, max_sets=None, table_mm=None), seconds=60)
plans = planner.run()                 # thường có 3 phương án, phương án đầu ít vải nhất; planner.stop() để dừng sớm
ket_qua = export(problem, plans[0])   # file JSON theo mục 3.2
```

## Đang ở đâu (11:10 ngày 26/12)

- Đã thử `228` và `44720`, chế độ mỗi bộ một chiều, khe 0. Kết quả nằm trong `ket_qua/`, hai bộ kiểm viết riêng đều báo hợp lệ.
- Chưa chạy đủ 11 mã bằng bản này.
- Bộ lập kế hoạch cũ có lúc cho hiệu suất cao hơn bản này, vì nó dùng sơ đồ dài hơn. Đang đo lại cho công bằng và sẽ ghép cách làm đó vào.
- Phần kế thừa: `solver_cpp/`, `ke_hoach/`, `src/` là code cũ của đội từ nhánh `claude/kho-cuon`, có trước ngày thi. Phần viết trong ngày thi nằm trong `chung_ket/`.
