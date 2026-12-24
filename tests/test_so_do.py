"""Test bản vẽ nhiều cỡ (src/so_do.py + `nest so-do`). Chạy: uv run python -m tests.test_so_do"""
from __future__ import annotations

import copy
import json
import math
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.tao_don import tao_don
from src.ghep_cpp import tim_hoac_build_cpp
from src.so_do import giai, kiem_tra

JEAN = Path(__file__).resolve().parent / "stress" / "r02_quan_jean_nho.json"
DE_845 = Path(os.environ.get("DU_LIEU_TRAIN", Path(__file__).resolve().parents[2] / "ITHackathon" / "train")) / "set_000845.json"

# Bộ nhỏ để dựng tay lời giải: thân, túi (không đối xứng qua 180 độ nên hướng có ý nghĩa) và nút.
MANH = [
    {"id": "than", "quantity": 2, "vertices": [[0, 0], [400, 0], [400, 150], [0, 90]]},
    {"id": "tui", "quantity": 1, "vertices": [[0, 0], [120, 0], [0, 100]]},
    {"id": "nut", "quantity": 1, "radius": 30},
]


def phong(k: float) -> list[dict]:
    """Bản phóng k lần của bộ mảnh mẫu."""
    ra = copy.deepcopy(MANH)
    for m in ra:
        if "vertices" in m:
            m["vertices"] = [[x * k, y * k] for x, y in m["vertices"]]
        else:
            m["radius"] *= k
    return ra


def don(huong: str, s: int = 3, l: int = 2, **them) -> dict:
    """Đơn thử hai cỡ trên khổ 700 mm."""
    return {"W": 700, "huong": huong, **them,
            "sizes": [{"size": "S", "sets": s, "pieces": phong(1.0)}, {"size": "L", "sets": l, "pieces": phong(1.15)}]}


def quay(p: dict) -> dict:
    """Mảnh quay 180 độ quanh tâm hộp bao."""
    xs, ys = [x for x, _ in p["vertices"]], [y for _, y in p["vertices"]]
    sx, sy = min(xs) + max(xs), min(ys) + max(ys)
    return {**p, "vertices": [[sx - x, sy - y] for x, y in p["vertices"]]}


class KiemTra(unittest.TestCase):
    """Bộ kiểm tra phải bắt được từng loại lỗi (không cần lõi C++)."""

    def setUp(self) -> None:
        self.don = {"W": 700, "huong": "moi_bo", "sizes": [{"size": "S", "sets": 1, "pieces": MANH}]}
        dat = [("than", 0, 0), ("than", 0, 200), ("tui", 0, 400)]
        v = {m["id"]: m for m in MANH}
        self.kq = {"placements": [
            {"size": "S", "set_id": 1, "piece_id": i, "vertices": [[x + dx, y + dy] for x, y in v[i]["vertices"]]}
            for i, dx, dy in dat] + [{"size": "S", "set_id": 1, "piece_id": "nut", "center": [200, 450]}]}

    def loi(self, kq: dict, huong: str = "moi_bo") -> str:
        """Gộp các thông báo lỗi."""
        return "; ".join(kiem_tra({**self.don, "huong": huong}, kq)["errors"])

    def test_dung(self) -> None:
        r = kiem_tra(self.don, self.kq)
        self.assertEqual(r["errors"], [])
        self.assertAlmostEqual(r["length"], 400)
        dt = 2 * 400 * 120 + 6000 + math.pi * 900
        self.assertAlmostEqual(r["density"], dt / (400 * 700))

    def test_huong(self) -> None:
        mot = copy.deepcopy(self.kq)
        mot["placements"][0] = quay(mot["placements"][0])
        self.assertIn("ngược chiều nhau", self.loi(mot))
        self.assertEqual(self.loi(mot, "manh_180"), "")
        self.assertIn("một chiều", self.loi(mot, "mot_chieu"))
        ca_bo = {"placements": [quay(p) if "vertices" in p else p for p in self.kq["placements"]]}
        self.assertEqual(self.loi(ca_bo), "")
        self.assertIn("một chiều", self.loi(ca_bo, "mot_chieu"))

    def test_nghieng(self) -> None:
        c, s = math.cos(0.01), math.sin(0.01)
        ng = copy.deepcopy(self.kq)
        p = ng["placements"][1]
        p["vertices"] = [[c * x - s * y + 10, s * x + c * y + 1] for x, y in p["vertices"]]
        for h in ("moi_bo", "manh_180", "mot_chieu"):
            self.assertIn("chỉ được 0 hoặc 180", self.loi(ng, h))
        self.assertEqual(self.loi(ng, "tu_do"), "")

    def test_khe_kho_so_luong_lat(self) -> None:
        def sua(i: int, f) -> dict:
            k = copy.deepcopy(self.kq)
            k["placements"][i]["vertices"] = [f(x, y) for x, y in k["placements"][i]["vertices"]]
            return k
        self.assertIn("khe", self.loi(sua(1, lambda x, y: [x, y - 60])))
        self.assertIn("ngoài khổ", self.loi(sua(2, lambda x, y: [x, y + 201])))
        self.assertIn("lật", self.loi(sua(2, lambda x, y: [120 - x, y])))
        self.assertIn("số lượng", self.loi({"placements": self.kq["placements"][1:]}))
        self.assertIn("số lượng", self.loi({"placements": self.kq["placements"] + [
            {"size": "S", "set_id": 2, "piece_id": "nut", "center": [600, 600]}]}))

    def test_khac_chieu(self) -> None:
        """Mảnh đánh dấu khac_chieu được ngược chiều bộ; mảnh khác thì không."""
        d = copy.deepcopy(self.don)
        d["sizes"][0]["pieces"] = [{**m, "khac_chieu": m["id"] == "tui"} for m in MANH]
        for i, duoc in ((2, True), (0, False)):
            kq = copy.deepcopy(self.kq)
            kq["placements"][i] = quay(kq["placements"][i])
            self.assertEqual(kiem_tra(d, kq)["valid"], duoc)

    def test_khe_theo_don(self) -> None:
        """Khe lấy theo đơn: túi cách thân 50 mm nên khe 49 đạt, khe 51 không đạt."""
        self.assertEqual(kiem_tra({**self.don, "khe": 49}, self.kq)["errors"], [])
        self.assertFalse(kiem_tra({**self.don, "khe": 51}, self.kq)["valid"])


class LoiCpp(unittest.TestCase):
    """Chạy thật lõi C++; `giai` tự ném lỗi nếu bản vẽ vi phạm."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.nest = tim_hoac_build_cpp()
        if not cls.nest:
            raise unittest.SkipTest("không có trình biên dịch C++")

    def chay(self, d: dict, t: float = 2.0) -> dict:
        """Giải nhanh với 2 luồng."""
        return giai(d, t, 2, nest=self.nest)

    def chay_tho(self, d: dict) -> None:
        """Gọi thẳng lõi C++, ném RuntimeError kèm thông báo của lõi."""
        with tempfile.TemporaryDirectory() as tmp:
            vao = Path(tmp) / "don.json"
            vao.write_text(json.dumps(d), encoding="utf-8")
            r = subprocess.run([str(self.nest), "so-do", str(vao), str(Path(tmp) / "ra.json"), "--time", "1", "--threads", "1"],
                               capture_output=True, text=True, encoding="utf-8")
            if r.returncode:
                raise RuntimeError(r.stderr)

    def test_bon_che_do(self) -> None:
        for h in ("mot_chieu", "moi_bo", "manh_180", "tu_do"):
            with self.subTest(h):
                kq = self.chay(don(h))
                r = kiem_tra(don(h), kq)
                self.assertEqual(r["errors"], [])
                self.assertAlmostEqual(r["length"], kq["length"], places=6)
                self.assertAlmostEqual(r["density"], kq["density"], places=8)
                self.assertGreater(kq["density"], 0.5)

    def test_quan_jean_nhieu_co(self) -> None:
        """Rập jean 13 loại mảnh, 3 cỡ, hai chế độ của đề: hợp lệ và không quá thưa."""
        de = json.loads(JEAN.read_text(encoding="utf-8"))
        for h in ("mot_chieu", "moi_bo"):
            with self.subTest(h):
                kq = self.chay(tao_don(de, {"S": 1, "M": 2, "L": 1}, h), 6.0)
                self.assertGreater(kq["density"], 0.65)

    def test_moi_bo_so_bo_le(self) -> None:
        for s, l in ((1, 0), (1, 1), (7, 3), (12, 5)):
            with self.subTest(f"{s}+{l}"):
                self.chay(don("moi_bo", s, l))

    def test_dat_lai_duoi(self) -> None:
        """KH_DON bật: bản vẽ vẫn qua bộ kiểm (giai tự gọi kiem_tra)."""
        with mock.patch.dict(os.environ, {"KH_DON": "0.5"}):
            d = don("moi_bo")
            self.assertGreater(giai(d, time_s=3, threads=1)["length"], 0)

    def test_nfp_trung_phep_thu_truc_tiep(self) -> None:
        """Vùng va chạm tính sẵn phải cho cùng quyết định với phép thử hình học trực tiếp, kể cả sát ngưỡng khe."""
        for ten, huong in (("r01", "moi_bo"), ("r03", "mot_chieu"), ("r02", "manh_180")):
            de = json.loads(next(JEAN.parent.glob(ten + "*.json")).read_text(encoding="utf-8"))
            with tempfile.TemporaryDirectory() as tmp:
                don = Path(tmp) / "don.json"
                don.write_text(json.dumps(tao_don(de, {"M": 2, "L": 1}, huong)), encoding="utf-8")
                r = subprocess.run([str(self.nest), "so-do", str(don), str(Path(tmp) / "ra.json"), "--time", "10", "--thu-nfp", "100000"],
                                   capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(r.returncode, 0, r.stderr)
                dong = [x for x in r.stderr.splitlines() if x.startswith("thử ")]  # có gom chồng thì một dòng, không thì thêm dòng của mảnh ghép
                self.assertTrue(dong and all(" 0 lệch, 0 cặp" in x for x in dong), r.stderr)

    def test_ep_hai_dau_va_co_lon(self) -> None:
        """Ép riêng hai đầu bản vẽ vẫn cho kết quả hợp lệ, đủ số bộ, với cỡ XXL và số bộ lẻ."""
        de = json.loads(next(JEAN.parent.glob("r01*.json")).read_text(encoding="utf-8"))
        for huong in ("moi_bo", "mot_chieu"):
            with self.subTest(huong), tempfile.TemporaryDirectory() as tmp:
                don = tao_don(de, {"XS": 1, "M": 3, "XXL": 2}, huong)
                vao, ra = Path(tmp) / "don.json", Path(tmp) / "ra.json"
                vao.write_text(json.dumps(don), encoding="utf-8")
                r = subprocess.run([str(self.nest), "so-do", str(vao), str(ra), "--time", "8", "--threads", "2"],
                                   capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn("ép từng đoạn", r.stderr)
                self.assertEqual(kiem_tra(don, json.loads(ra.read_text(encoding="utf-8")))["errors"], [])

    def test_khac_chieu_va_khe(self) -> None:
        """Hai tùy chọn theo xưởng cho bản vẽ hợp lệ, có dùng thật, và NFP vẫn đúng ở khe khác 1 mm."""
        de = json.loads(JEAN.read_text(encoding="utf-8"))
        lon = max(range(len(de["pieces"])), key=lambda i: len(de["pieces"][i].get("vertices", [])) and max(
            x for x, _ in de["pieces"][i]["vertices"]) - min(x for x, _ in de["pieces"][i]["vertices"]))
        for khe in (0, 0.5, 3):
            with self.subTest(khe), tempfile.TemporaryDirectory() as tmp:
                d = tao_don(de, {"S": 1, "M": 2, "L": 1})
                d["khe"] = khe
                for c in d["sizes"]:
                    c["pieces"] = [{**m, "khac_chieu": i != lon} for i, m in enumerate(c["pieces"])]
                kq = self.chay(d, 4.0)
                self.assertGreaterEqual(kq["min_gap"], khe - 1e-6)
                chat = copy.deepcopy(d)
                for c in chat["sizes"]:
                    c["pieces"] = [{k: v for k, v in m.items() if k != "khac_chieu"} for m in c["pieces"]]
                self.assertTrue(all("ngược chiều" in e for e in kiem_tra(chat, kq)["errors"]))
                self.assertFalse(kiem_tra(chat, kq)["valid"])  # có mảnh thật sự quay ngược chiều bộ
                vao = Path(tmp) / "don.json"
                vao.write_text(json.dumps(d), encoding="utf-8")
                r = subprocess.run([str(self.nest), "so-do", str(vao), str(Path(tmp) / "ra.json"), "--time", "5", "--thu-nfp", "50000"],
                                   capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(r.returncode, 0, r.stderr)

    def test_quet_duong_thang(self) -> None:
        """Quét đường thẳng trên NFP (mặc định) và lấy mẫu ngẫu nhiên (--quet 0) đều cho bản vẽ hợp lệ."""
        de = json.loads(next(JEAN.parent.glob("r03*.json")).read_text(encoding="utf-8"))
        don = tao_don(de, {"S": 1, "M": 2}, "mot_chieu")
        for co in ([], ["--quet", "0"]):
            with self.subTest(co), tempfile.TemporaryDirectory() as tmp:
                vao, ra = Path(tmp) / "don.json", Path(tmp) / "ra.json"
                vao.write_text(json.dumps(don), encoding="utf-8")
                r = subprocess.run([str(self.nest), "so-do", str(vao), str(ra), "--time", "6", "--threads", "2", *co],
                                   capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(kiem_tra(don, json.loads(ra.read_text(encoding="utf-8")))["errors"], [])

    def test_xep_theo_hang(self) -> None:
        """Dựng theo hàng (--hang 1) cho bản vẽ hợp lệ ở hai chế độ khóa góc, cả khi đơn ngắn, khi lặp khối và khi
        đơn không có mảnh nào nằm dài (phải tự quay về cách cũ)."""
        dung = [{"id": "than", "quantity": 2, "vertices": [[0, 0], [100, 0], [90, 400], [0, 400]]}]
        ngan = {"W": 850, "sizes": [{"size": "S", "sets": 3, "pieces": dung}]}
        for huong in ("mot_chieu", "moi_bo"):
            for ten, d, co in (("vừa", don(huong, 8, 6), []), ("lặp khối", don(huong, 12, 12), ["--hang-dai", "2000"]),
                               ("dựng đứng", {**ngan, "huong": huong}, [])):
                with self.subTest(huong=huong, don=ten):
                    kq = giai(d, 3, 2, extra=["--hang", "1", *co], nest=self.nest)
                    self.assertEqual(kiem_tra(d, kq)["errors"], [])
                    self.assertGreater(kq["density"], 0.6)

    def test_xep_theo_hang_khi_voi(self) -> None:
        """Lỗi cũ: tọa độ hàng là float 32 bit, hàng dưới cùng thò khỏi mép khổ vài phần trăm nghìn mm nên cả bản vẽ bị loại."""
        d = tao_don(json.loads(JEAN.read_text(encoding="utf-8")), {"S": 2, "M": 2, "L": 2}, "moi_bo")
        for seed in range(1, 9):
            with self.subTest(seed):
                kq = giai(d, 0.4, 1, seed, extra=["--hang", "1"], nest=self.nest)  # tự ném lỗi nếu bản vẽ không hợp lệ
                self.assertGreater(kq["density"], 0.6)  # lỗi cũ thứ hai: một mảnh bị hất ra xa, bản vẽ dài gấp sáu lần

    @unittest.skipUnless(DE_845.exists(), "cần bộ đề train (đặt biến DU_LIEU_TRAIN)")
    def test_xep_hang_khong_ra_ngoai_kho(self) -> None:
        """Hàng trên ngắn thì mảnh cao nhất nằm ở hàng dưới: trước đây chỉ xét 4 hàng trên nên bản tốt nhất thò ra ngoài
        khổ và bị bộ kiểm cuối loại (3/4 lượt ở đơn này)."""
        d = tao_don(json.loads(DE_845.read_text(encoding="utf-8-sig")), {"S": 4, "M": 8, "L": 4})
        with tempfile.TemporaryDirectory() as tmp:
            vao = Path(tmp) / "don.json"
            vao.write_text(json.dumps(d), encoding="utf-8")
            for seed in "1234":
                r = subprocess.run([str(self.nest), "so-do", str(vao), str(Path(tmp) / "ra.json"), "--time", "4", "--threads", "2",
                                    "--seed", seed, "--hang", "1", "--hang-dai", "2500"], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertNotIn("không qua kiểm tra", r.stderr)

    def test_xep_theo_hang_khong_tho_ra_ngoai(self) -> None:
        """Như trên nhưng không cần bộ đề train: hàng trên cùng gần rỗng, không bản nào bị bộ kiểm cuối loại."""
        d = tao_don(json.loads(JEAN.read_text(encoding="utf-8")), {"M": 3, "L": 1}, "mot_chieu")
        with tempfile.TemporaryDirectory() as tam:
            f = Path(tam) / "don.json"
            f.write_text(json.dumps(d), encoding="utf-8")
            for seed in range(1, 5):
                r = subprocess.run([str(self.nest), "so-do", str(f), str(Path(tam) / "ra.json"), "--time", "1.5", "--threads", "2",
                                    "--seed", str(seed), "--hang", "1", "--hang-lon", "0.05"], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertNotIn("không qua kiểm tra", r.stderr)

    def test_gom_chong(self) -> None:
        """Cạp cong, nẹp dọc, nẹp ngang, viền hình thang gom thành chồng, mảnh có khấc ghép đôi: bản vẽ đủ mảnh, đúng khe, đúng chiều của bộ."""
        def cong(h: float) -> list:  # cạp lưỡi liềm cao h, rộng 40
            ys = [h * k / 8 for k in range(9)]
            lech = [60 * (2 * k / 8 - 1) ** 2 for k in range(9)]
            return [[x + 40, y] for x, y in zip(lech, ys)] + [[x, y] for x, y in reversed(list(zip(lech, ys)))]

        def co(k: int) -> list:
            s = 1 + 0.05 * k
            hinh = {"than": [[0, 0], [450 * s, 20], [450 * s, 150], [120, 190], [0, 140]], "cap": cong(300 * s),
                    "nep": [[0, 0], [280 * s, 0], [280 * s, 14], [0, 14]], "dung": [[0, 0], [30, 0], [30, 330 * s], [0, 330 * s]],
                    "vien": [[0, 0], [250 * s, 0], [240 * s, 12], [0, 12]],
                    "khac": [[0, 0], [230 * s, 0], [230 * s, 14], [205 * s, 20], [198 * s, 80], [0, 80]]}  # khấc ở góc: xuôi, ngược cài vào nhau
            return [{"id": i, "quantity": 2, "vertices": v} for i, v in hinh.items()]

        for huong in ("mot_chieu", "moi_bo"):
            for khe, lap in ((1, "7000"), (4, "7000"), (1, "3200")):  # --hang-dai 3200: khối 3 bộ lặp hai lần, dư một bộ
                with self.subTest(huong, khe=khe, lap=lap), tempfile.TemporaryDirectory() as tam:
                    d = {"W": 1500, "huong": huong, "khe": khe, "sizes": [{"size": f"C{k}", "sets": 7, "pieces": co(k)} for k in range(3)]}
                    vao, ra = Path(tam) / "don.json", Path(tam) / "ra.json"
                    vao.write_text(json.dumps(d), encoding="utf-8")
                    r = subprocess.run([str(self.nest), "so-do", str(vao), str(ra), "--time", "3", "--threads", "2", "--hang-dai", lap],
                                       capture_output=True, text=True, encoding="utf-8")
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertRegex(r.stderr, r"gom [1-9]\d* kiểu chồng mảnh mỏng, " + ("0" if huong == "mot_chieu" else "[1-9]"))
                    self.assertIn("khối x1" if lap == "7000" else "khối x2", r.stderr)
                    self.assertNotIn("không qua kiểm tra", r.stderr)
                    kq = json.loads(ra.read_text(encoding="utf-8"))
                    self.assertEqual(kiem_tra(d, kq)["errors"], [])
                    self.assertGreater(kq["density"], 0.6)

    def test_phuong_an_cuoi(self) -> None:
        """Mọi bản vẽ đều hỏng thì vẫn còn bản xếp cột (--chi-cot giả lập việc đó): hợp lệ ở cả bốn chế độ, có hình tròn."""
        de = json.loads(JEAN.read_text(encoding="utf-8"))
        for huong in ("mot_chieu", "moi_bo", "manh_180", "tu_do"):
            for d in (don(huong), tao_don(de, {"S": 1, "M": 3}, huong), {**don(huong), "khe": 5}):
                with self.subTest(huong, W=d["W"], khe=d.get("khe")):
                    kq = giai(d, 0.5, 2, extra=["--chi-cot"], nest=self.nest)
                    self.assertEqual(kiem_tra(d, kq)["errors"], [])

    def test_tu_do_dung_goc_khoa(self) -> None:
        """tu_do dựng bằng NFP ở góc khóa rồi mới xoay (--td-nfp 1), có và không dựng theo hàng: bản vẽ vẫn hợp lệ."""
        for co in ([], ["--hang", "1"], ["--hang", "1", "--hang-lon", "0.1"], ["--win-nen", "3", "--win2", "0.5"]):
            with self.subTest(co=co):
                d = don("tu_do", 8, 6)
                kq = giai(d, 3, 2, extra=["--td-nfp", "1", "--win", "0.7", *co], nest=self.nest)
                self.assertEqual(kiem_tra(d, kq)["errors"], [])
                self.assertGreater(kq["density"], 0.6)

    def test_nen_trong_doan(self) -> None:
        """Ép từng đoạn có nén QP (--win-nen 2, 3): vẫn hợp lệ và giữ đúng hướng ở hai chế độ khóa góc."""
        for huong in ("mot_chieu", "moi_bo"):
            for muc in ("2", "3"):
                with self.subTest(huong=huong, muc=muc):
                    d = don(huong, 12, 12)
                    kq = giai(d, 3, 2, extra=["--win", "0.8", "--win-nen", muc], nest=self.nest)
                    self.assertEqual(kiem_tra(d, kq)["errors"], [])
                    self.assertGreater(kq["density"], 0.6)

    def test_phat_can_co_mat_hinh_tron(self) -> None:
        """Hai kiểu phạt chồng (--phat-can 1/0) đều cho bản vẽ hợp lệ khi đơn có cả đa giác và hình tròn."""
        d = don("mot_chieu", 6, 5)
        for co in ("1", "0"):
            with self.subTest(co):
                kq = giai(d, 3, 2, extra=["--phat-can", co], nest=self.nest)
                self.assertEqual(kiem_tra(d, kq)["errors"], [])
                self.assertGreater(kq["density"], 0.6)

    def test_max_l(self) -> None:
        self.assertTrue(self.chay(don("moi_bo", max_L=1e5))["fits_max_L"])
        self.assertFalse(self.chay(don("moi_bo", max_L=100))["fits_max_L"])

    def test_dau_vao_sai(self) -> None:
        with self.assertRaises(ValueError):
            giai(don("ngang"), 1, 1, nest=self.nest)
        to = don("moi_bo")
        to["W"] = 80  # mảnh cao 150 mm không vừa khổ
        with self.assertRaisesRegex(RuntimeError, "không vừa"):
            self.chay(to)
        for sai in (-1, "1"):
            with self.assertRaisesRegex(RuntimeError, "khe"):
                self.chay_tho(don("moi_bo", khe=sai))
        with self.assertRaisesRegex(RuntimeError, "rỗng"):
            self.chay(don("moi_bo", 0, 0))


if __name__ == "__main__":
    unittest.main()
