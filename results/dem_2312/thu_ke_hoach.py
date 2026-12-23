"""Thử công cụ kế hoạch cắt: đơn 560 quần, so "mỗi cỡ một bản vẽ riêng" với ghép cỡ, một khổ và ba khổ.

python thu_ke_hoach.py <ra.json>
"""
import json
import statistics as st
import sys
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(GOC))
from scripts.tao_don import tao_don  # noqa: E402
from src.ke_hoach_cat import lap_ke_hoach  # noqa: E402
from src.so_do import giai  # noqa: E402

TRAIN = Path("F:/CODING/first hackathon/ITHackathon/train")
SO = {"S": 120, "M": 200, "L": 160, "XL": 80}
kq = []
for f in (103, 557, 827):  # ba đơn trong 16 đơn "moi", loại rập và số mảnh khác nhau
    de = json.loads((TRAIN / f"set_{f:06d}.json").read_text(encoding="utf-8-sig"))
    sizes = [{"size": c["size"], "so_luong": SO[c["size"]], "pieces": c["pieces"]} for c in tao_don(de, dict.fromkeys(SO, 1))["sizes"]]
    yc = {"kho": 1500, "max_L": 10000, "max_lop": 60, "hao_dau": 40, "sizes": sizes}
    xep = lambda d, t: giai(d, t, 8)  # noqa: E731
    het: dict[float, list[float]] = {}
    rieng: dict[float, float] = {}
    def ghi(s: str) -> None:
        W, m2 = float(s.split()[1].rstrip(":")), float(s.split()[-2])
        if s.count(" lớp x ") == 4 and s.count(",") == 1:
            rieng[W] = m2
        else:
            het.setdefault(W, []).append(m2)
        print("  ", s, flush=True)
    kh = lap_ke_hoach({**yc, "kho": [1450, 1500, 1600]}, 10, 260, xep, ghi)
    r = {"de": f, "rieng_tung_co": rieng, "ghep_1500_tot": min(het[1500]), "ghep_1500_tb": st.mean(het[1500]),
         "ba_kho_tot": kh["m2_vai"], "kho_chon": kh["kho"], "so_phuong_an": {k: len(v) for k, v in het.items()}}
    kq.append(r)
    print(r, flush=True)
Path(sys.argv[1]).write_text(json.dumps(kq, indent=1), encoding="utf-8")
