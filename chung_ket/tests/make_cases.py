"""Tạo các file đề khó từ dữ liệu của BTC. File gốc trong data/ không bị sửa. Chạy: python tests/make_cases.py"""
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent / "cases"


def load(name):
    return json.loads((ROOT / "data" / f"{name}.json").read_text(encoding="utf-8"))


def build() -> dict:
    a, z, d = load("V3207-BLUE"), load("Z80252"), load("dev3-105-pcs")
    cases = {}

    c = copy.deepcopy(a); c["order"] = {"S": 37, "M": 41, "L": 53, "XL": 29}
    cases["so_luong_le"] = c  # nguyên tố cùng nhau, không chia đều được
    c = copy.deepcopy(a); c["order"] = {"L": 1}
    cases["don_mot_san_pham"] = c
    c = copy.deepcopy(z); c["order"] = {"S": 0, "M": 60, "XL": 25}
    cases["co_bang_0_va_vang_co"] = c
    c = copy.deepcopy(a); c["W"] = 1390.5
    cases["kho_vai_le"] = c
    c = copy.deepcopy(a)
    for p in c["pieces"]:
        p["vertices"] = p["vertices"][::-1]
    cases["dinh_nguoc_chieu"] = c
    c = copy.deepcopy(z)
    for k, p in enumerate(c["pieces"]):
        v = p["vertices"]
        p["vertices"] = [v[0]] + v if k % 2 else v + [v[0]]  # đỉnh trùng, hoặc đỉnh cuối lặp lại đỉnh đầu
    cases["dinh_trung"] = c
    c = copy.deepcopy(a)
    for k, p in enumerate(c["pieces"]):
        p["vertices"] = [[x - 500 - k, y + 33.3 * k - 900] for x, y in p["vertices"]]
    cases["toa_do_am"] = c
    c = copy.deepcopy(d); c["pieces"].append({"id": "DAI", "size": "M", "quantity": 1, "vertices": [[0, 0], [90, 0], [90, c["W"]], [0, c["W"]]]})
    cases["cao_dung_bang_kho"] = c
    rect = lambda w, h: [[0, 0], [w, 0], [w, h], [0, h]]
    cases["vi_du_de"] = {"W": 1500, "order": {"S": 60, "M": 30}, "pieces": [
        {"id": "R1", "size": "S", "quantity": 1, "vertices": rect(60, 80)}, {"id": "R1", "size": "M", "quantity": 1, "vertices": rect(64, 84)}]}
    cases["hinh_lom_moc_nhau"] = {"W": 1000, "order": {"S": 12, "L": 7}, "pieces": [
        {"id": "U", "size": s, "quantity": 2, "vertices": [[0, 0], [h, 0], [h, 100], [100, 100], [100, 300], [h, 300], [h, 400], [0, 400]]} for s, h in (("S", 400), ("L", 450))
    ] + [{"id": "THANH", "size": s, "quantity": 3, "vertices": rect(280, 190)} for s in ("S", "L")]}
    return cases


BROKEN = {
    "thieu_rap_mot_co": lambda c: c["order"].update(XXL=5),
    "cao_hon_kho": lambda c: c.update(W=200),
    "so_luong_am": lambda c: c["order"].update(S=-1),
    "so_luong_le_phan": lambda c: c["order"].update(S=1.5),
    "thieu_pieces": lambda c: c.pop("pieces"),
    "hai_dinh": lambda c: c["pieces"][0].update(vertices=[[0, 0], [1, 1]]),
}

if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, data in build().items():
        (OUT / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        print(name)
