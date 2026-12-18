"""Thử nghiệm S1, phần 2: các bản "nghi ngờ" để dò web checker ở những chỗ đề viết chưa rõ.

Chạy:  uv run python spikes/s1_checker/make_probes.py
Ghi vào spikes/s1_checker/files/nghi_ngo/: các input, các output (định dạng web: có piece_ref,
rotation, x, y) và manifest.json ghi kết quả verifier của đội cho từng bản, để so với web.
Bản p01–p18: set 1 sạch làm mốc, set 2 chứa điểm nghi ngờ. Bản f1–f4: dò định dạng web.
"""
from __future__ import annotations

import copy
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from make_files import (CIRCLES, EXAMPLE, L, R1, TRI, TRI_PAIR, W, parallel_180,  # noqa: E402
                        place, web_placement)
from src.verifier import verify  # noqa: E402  (make_files đã thêm thư mục gốc vào sys.path)

SQ_BIG = [[0, 0], [200, 0], [200, 200], [0, 200]]
SQ = [[0, 0], [20, 0], [20, 20], [0, 20]]
# Chữ U (lõm): khe hở rộng 40 (x 30..70), sâu 60 (y 40..100), đỉnh ngược chiều kim đồng hồ.
U = [[0, 0], [100, 0], [100, 100], [70, 100], [70, 40], [30, 40], [30, 100], [0, 100]]
# Hình bình hành có cạnh xiên: hai bản sao cùng hướng đặt cạnh nhau có cạnh xiên song song.
PB = [[0, 0], [100, 0], [150, 100], [50, 100]]
INPUTS = {
    "input_tam_giac_doi": TRI_PAIR,
    "input_hinh_binh_hanh": {"L": L, "W": W, "pieces": [{"id": "P", "quantity": 1, "vertices": PB}]},
    "input_vi_du_de": EXAMPLE,
    "input_hinh_tron": CIRCLES,
    "input_long_nhau": {"L": L, "W": W, "pieces": [
        {"id": "S", "quantity": 1, "vertices": SQ_BIG}, {"id": "s", "quantity": 1, "vertices": SQ}]},
    "input_chu_u": {"L": L, "W": W, "pieces": [
        {"id": "U", "quantity": 1, "vertices": U}, {"id": "s", "quantity": 1, "vertices": SQ}]},
}


def bo_r1(sid: int, x0: float, y0: float = 0.0, khe_tru: float = 0.0) -> list[dict]:
    """Một bộ như ca 1 (R1, R1 xoay 90°, C1) đặt từ x0; khe giữa hai R1 bằng 1 - khe_tru mm."""
    return [
        {"set_id": sid, "piece_id": "R1", "vertices": place(R1, 0, x0, y0)},
        {"set_id": sid, "piece_id": "R1", "vertices": place(R1, 90, x0 + 141 - khe_tru, y0)},
        {"set_id": sid, "piece_id": "C1", "center": [x0 + 192, y0 + 50]},
    ]


def sua_dinh(bo: list[dict], k: int, ham) -> list[dict]:
    """Trả bản sao của bộ, với đỉnh của mảnh thứ k được thay bằng ham(đỉnh cũ)."""
    bo = copy.deepcopy(bo)
    bo[k]["vertices"] = ham(bo[k]["vertices"])
    return bo


def bo_tron(sid: int, x0: float, c2: tuple[float, float] | None = None) -> list[dict]:
    """Một bộ input_hinh_tron đặt từ x0: hai C1 cách xa nhau, T, và C2 (mặc định đặt xa)."""
    return [
        {"set_id": sid, "piece_id": "C1", "center": [x0 + 50, 50]},
        {"set_id": sid, "piece_id": "C1", "center": [x0 + 200, 50]},
        {"set_id": sid, "piece_id": "T", "vertices": place(TRI, 0, x0 + 300, 0)},
        {"set_id": sid, "piece_id": "C2", "center": list(c2) if c2 else [x0 + 450, 50]},
    ]


def nghi_ngo() -> list[tuple[str, str, list[dict], str]]:
    """Các bản (tên, input, placements, câu hỏi). Placements ở định dạng đề, chưa có piece_ref."""
    s1 = bo_r1(1, 0)
    r_in = (200 - 100 * math.sqrt(2)) / 2  # bán kính đường tròn nội tiếp tam giác vuông cạnh 100
    return [
        ("p01_khe_tru_5e-7", "input_vi_du_de", s1 + bo_r1(2, 1000, khe_tru=5e-7),
         "Khe 1 mm − 5e-7 (trong ε = 1e-6): web có nhận không?"),
        ("p02_khe_tru_2e-6", "input_vi_du_de", s1 + bo_r1(2, 1000, khe_tru=2e-6),
         "Khe 1 mm − 2e-6 (ngoài ε): web có bắt lỗi không?"),
        ("p03_ra_ngoai_5e-7", "input_vi_du_de", s1 + bo_r1(2, 1000, y0=-5e-7),
         "Set 2 lấn ra ngoài mép dưới 5e-7 mm (trong ε): web có nhận không?"),
        ("p04_ra_ngoai_2e-6", "input_vi_du_de", s1 + bo_r1(2, 1000, y0=-2e-6),
         "Set 2 lấn ra ngoài mép dưới 2e-6 mm (ngoài ε): web có bắt lỗi không?"),
        ("p05_dinh_lech_5e-7", "input_vi_du_de",
         s1 + sua_dinh(bo_r1(2, 1000), 0, lambda v: [v[0], v[1], [v[2][0] + 5e-7, v[2][1]], v[3]]),
         "Một đỉnh lệch 5e-7 mm (méo hình trong ε): web có nhận không?"),
        ("p06_dinh_lech_5e-6", "input_vi_du_de",
         s1 + sua_dinh(bo_r1(2, 1000), 0, lambda v: [v[0], v[1], [v[2][0] + 5e-6, v[2][1]], v[3]]),
         "Một đỉnh lệch 5e-6 mm (méo hình ngoài ε): web có bắt lỗi không?"),
        ("p07_lat_guong", "input_vi_du_de",
         s1 + sua_dinh(bo_r1(2, 1000), 0, lambda v: [[1060, 0], [1000, 0], [1000, 80], [1060, 80]]),
         "R1 bị lật (đỉnh theo chiều kim đồng hồ): web có bắt lỗi không?"),
        ("p08_doi_thu_tu_dinh", "input_vi_du_de",
         s1 + sua_dinh(bo_r1(2, 1000), 0, lambda v: v[1:] + v[:1]),
         "Đỉnh R1 đúng vị trí nhưng xoay vòng thứ tự đi 1: web có bắt lỗi không?"),
        ("p09_thieu_dinh", "input_vi_du_de",
         s1 + sua_dinh(bo_r1(2, 1000), 0, lambda v: v[:3]),
         "R1 thiếu 1 đỉnh: web có bỏ bộ đó không?"),
        ("p10_bo_thieu_manh", "input_vi_du_de", s1 + bo_r1(2, 1000)[:2],
         "Set 2 thiếu C1: web tính n bao nhiêu, có báo lỗi không?"),
        ("p11_bo_thua_manh", "input_vi_du_de",
         s1 + bo_r1(2, 1000) + [{"set_id": 2, "piece_id": "R1", "vertices": place(R1, 0, 1300, 0)}],
         "Set 2 thừa một R1: web tính n bao nhiêu, có báo lỗi không?"),
        ("p12_set_id_roi_rac", "input_vi_du_de", s1 + bo_r1(7, 1000),
         "set_id là 1 và 7 (không liên tục): web có nhận n = 2 không?"),
        ("p13_set_id_0", "input_vi_du_de", bo_r1(0, 0) + bo_r1(1, 1000),
         "set_id là 0 và 1: web có nhận set_id = 0 không?"),
        ("p14_rong", "input_vi_du_de", [],
         "Danh sách rỗng: web có cho hợp lệ, n = 0, WA = L × W không?"),
        ("p15_tron_trong_tam_giac", "input_hinh_tron",
         bo_tron(1, 0) + bo_tron(2, 1000, c2=(1300 + r_in, r_in)),
         "C2 nằm trọn trong tam giác, không chạm cạnh: web có bắt lỗi không?"),
        ("p16_tron_trong_tron", "input_hinh_tron",
         bo_tron(1, 0) + bo_tron(2, 1000, c2=(1050, 50)),
         "C2 nằm trọn trong C1 (đồng tâm): web có bắt lỗi không?"),
        ("p17_da_giac_trong_da_giac", "input_long_nhau",
         [{"set_id": 1, "piece_id": "S", "vertices": place(SQ_BIG, 0, 0, 0)},
          {"set_id": 1, "piece_id": "s", "vertices": place(SQ, 0, 250, 0)},
          {"set_id": 2, "piece_id": "S", "vertices": place(SQ_BIG, 0, 1000, 0)},
          {"set_id": 2, "piece_id": "s", "vertices": place(SQ, 0, 1090, 90)}],
         "Hình vuông nhỏ nằm trọn trong hình vuông lớn, không chạm cạnh: web có bắt lỗi không?"),
        ("p18_trong_hoc_chu_u", "input_chu_u",
         [{"set_id": 1, "piece_id": "U", "vertices": place(U, 0, 0, 0)},
          {"set_id": 1, "piece_id": "s", "vertices": place(SQ, 0, 31, 41)},
          {"set_id": 2, "piece_id": "U", "vertices": place(U, 0, 1000, 0)},
          {"set_id": 2, "piece_id": "s", "vertices": place(SQ, 0, 1030.5, 41)}],
         "Mảnh lõm: set 1 nhét vuông vào hốc chữ U cách đúng 1 mm, set 2 chỉ cách 0,5 mm"),
        ("p19_song_song_180_chi_set1", "input_tam_giac_doi", parallel_180()[:2],
         "Chỉ set 1 của ca 4 (T và bản xoay đúng 180°, cách 5,657 mm): web có báo oan không?"),
        ("p20_song_song_lech_0001_chi_set2", "input_tam_giac_doi", parallel_180()[2:],
         "Chỉ set 2 của ca 4 (xoay lệch thêm 0,001°): cách né này có qua web không?"),
        ("p21_song_song_cung_huong", "input_hinh_binh_hanh",
         [{"set_id": 1, "piece_id": "P", "vertices": place(PB, 0, 0, 0)},
          {"set_id": 2, "piece_id": "P", "vertices": place(PB, 0, 106, 0)}],
         "Hai bình hành cùng hướng 0°, cạnh xiên song song cách 5,37 mm: web có báo oan không?"),
        ("p22_song_song_cung_huong_lech", "input_hinh_binh_hanh",
         [{"set_id": 1, "piece_id": "P", "vertices": place(PB, 0, 0, 0)},
          {"set_id": 2, "piece_id": "P", "vertices": place(PB, 0.001, 106, 0)}],
         "Như p21 nhưng bản thứ hai xoay lệch 0,001°: web có còn báo không?"),
        ("p23_hoc_chu_u_chi_set1", "input_chu_u",
         [{"set_id": 1, "piece_id": "U", "vertices": place(U, 0, 0, 0)},
          {"set_id": 1, "piece_id": "s", "vertices": place(SQ, 0, 31, 41)}],
         "Chỉ set 1 của p18 (vuông trong hốc chữ U, khe đúng 1 mm): web có cho hợp lệ không?"),
    ]


def dinh_dang() -> list[tuple[str, str, list[dict], str]]:
    """Các bản dò định dạng web. Đã ở dạng cuối cùng, không qua web_placement nữa."""
    inp, ten = EXAMPLE, "input_vi_du_de.json"
    web = lambda bo: [web_placement(inp, ten, p) for p in bo]  # noqa: E731
    sach = bo_r1(1, 0) + bo_r1(2, 1000)

    # f1: rotation/x/y của R1 đầu set 2 vẫn ở chỗ cũ, nhưng vertices dời phải 30 mm (đè lên R1 kia).
    f1 = web(sach)
    f1[3]["vertices"] = [[x + 30, y] for x, y in f1[3]["vertices"]]
    # f2: piece_id đổi sang tên web tự đặt (A, B), không có piece_ref/rotation/x/y.
    f2 = [dict(p, piece_id={"R1": "A", "C1": "B"}[p["piece_id"]]) for p in sach]
    # f3: có piece_ref nhưng không có rotation/x/y.
    f3 = [{k: v for k, v in p.items() if k not in ("rotation", "x", "y")} for p in web(sach)]
    # f4: piece_ref ghi sai tên file input.
    f4 = [dict(p, piece_ref=p["piece_ref"].replace(ten, "khac.json")) for p in web(sach)]
    return [
        ("f1_vertices_khac_rotation_xy", "input_vi_du_de", f1,
         "vertices nói R1 đè lên mảnh khác, rotation/x/y nói không: web tin trường nào?"),
        ("f2_piece_id_A_B", "input_vi_du_de", f2,
         "Dùng tên A, B (tên web tự đặt) trong piece_id, không có piece_ref: web có nhận không?"),
        ("f3_piece_ref_khong_rotation", "input_vi_du_de", f3,
         "Có piece_ref nhưng không có rotation/x/y: web có nhận không?"),
        ("f4_piece_ref_sai_ten_file", "input_vi_du_de", f4,
         "piece_ref ghi khac.json::A thay vì input_vi_du_de.json::A: web có nhận không?"),
    ]


def main() -> None:
    """Ghi input, output và manifest; in kết quả verifier của đội cho từng bản."""
    out_dir = os.path.join(HERE, "files", "nghi_ngo")
    os.makedirs(out_dir, exist_ok=True)
    for name, inp in INPUTS.items():
        with open(os.path.join(out_dir, name + ".json"), "w") as f:
            json.dump(inp, f, indent=1)
    cases = [(n, i, [web_placement(INPUTS[i], i + ".json", p) for p in pl], q)
             for n, i, pl, q in nghi_ngo()] + dinh_dang()
    manifest = []
    for name, inp_name, placements, cau_hoi in cases:
        with open(os.path.join(out_dir, name + ".json"), "w") as f:
            json.dump({"placements": placements}, f, indent=1)
        r = verify(INPUTS[inp_name], {"placements": placements})
        loi = sorted({e["code"] for e in r["errors"]})
        manifest.append({"ten": name, "input": inp_name + ".json", "output": name + ".json",
                         "cau_hoi": cau_hoi, "doi": {"valid": r["valid"], "n": r["n"],
                                                     "n_strict": r["n_strict"], "WA": round(r["WA"], 3),
                                                     "loi": loi}})
        print(f"{name}: hợp lệ={r['valid']}, n={r['n']}, n_strict={r['n_strict']}, "
              f"WA={r['WA']:.3f}, lỗi={loi}")
    with open(os.path.join(out_dir, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
