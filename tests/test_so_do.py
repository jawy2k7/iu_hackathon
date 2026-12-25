"""Test bản vẽ nhiều cỡ (src/so_do.py + `nest so-do`). Chạy: uv run python -m tests.test_so_do"""
from __future__ import annotations

import copy
import json
import math
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.tao_don import tao_don
from src.ghep_cpp import tim_hoac_build_cpp
from src.so_do import giai, kiem_tra

JEAN = Path(__file__).resolve().parent / "stress" / "r02_quan_jean_nho.json"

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
                self.assertEqual(r.stderr.count(" 0 lệch, 0 cặp"), 2, r.stderr)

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

    def test_dung_theo_lan(self) -> None:
        """--lan (bản đầu gồm các làn chạy dọc vải): 700 + 1 + 798 mm mới khít khổ 1500 nên phải ghép hai loại cạnh nhau;
        rập jean có nẹp dài và mảnh nhỏ thì vẫn phải ra bản vẽ hợp lệ."""
        hai = [{"id": "a", "quantity": 2, "vertices": [[0, 0], [1000, 0], [1000, 700], [0, 700]]},
               {"id": "b", "quantity": 2, "vertices": [[0, 0], [1000, 0], [1000, 798], [0, 798]]}]
        kq = giai({"W": 1500, "huong": "tu_do", "sizes": [{"size": "M", "sets": 3, "pieces": hai}]}, 2, 2, extra=["--lan", "4"], nest=self.nest)
        self.assertLess(kq["length"], 6006)  # 6 mảnh nối nhau và 5 khe
        d = tao_don(json.loads(JEAN.read_text(encoding="utf-8")), {"M": 4}, "tu_do")
        for seed in (1, 2):
            kq = giai(d, 3, 2, seed, extra=["--lan", "2", "--max-tilt", "8"], nest=self.nest)
            self.assertEqual(kiem_tra(d, kq)["errors"], [])
            self.assertGreater(kq["density"], 0.65)

    def test_cai_lan(self) -> None:
        """--lan-bo (cài các làn vào nhau): ba mảnh chữ T đặt cạnh nhau rộng 1.659 mm, quay đầu mảnh giữa thì lọt khổ 1.500 mm."""
        def chu_t(rong: float) -> list[list[float]]:
            a, b = 90, rong - 90
            return [[0, 0], [480, 0], [480, a], [1000, a], [1000, b], [480, b], [480, rong], [0, rong]]
        d = {"W": 1500, "huong": "tu_do", "sizes": [{"size": "M", "sets": 6, "pieces": [
            {"id": i, "quantity": 1, "vertices": chu_t(r)} for i, r in (("a", 555), ("b", 553), ("c", 551))]}]}
        dai = {}
        with tempfile.TemporaryDirectory() as tmp:
            vao = Path(tmp) / "don.json"
            vao.write_text(json.dumps(d), encoding="utf-8")
            for bo in ("0", "2"):  # chỉ chạy bước dựng theo làn rồi đọc chiều dài nó dựng được
                r = subprocess.run([str(self.nest), "so-do", str(vao), str(Path(tmp) / "ra.json"), "--time", "20", "--threads", "1", "--chi-hang", "1",
                                    "--lan", "4", "--lan-phan", "1", "--lan-bo", bo], capture_output=True, text=True, encoding="utf-8",
                                   env={**os.environ, "SASTAT": "1"})
                dai[bo] = float(re.search(r"dựng được ([\d.]+)", r.stderr).group(1))
        self.assertGreater(dai["0"], 8000)  # không cài thì khổ 1.500 mm không đủ chỗ cho ba làn
        self.assertLess(dai["2"], 6010)     # cài được: ba làn, mỗi làn 6 mảnh nối nhau
        kq = giai(d, 2, 2, extra=["--lan", "4", "--lan-bo", "2"], nest=self.nest)
        self.assertLess(kq["length"], 6010)

    def test_lan_so_le(self) -> None:
        """--lan-bo 4 (hai mảnh trong một làn lệch hẳn nhau sang bên): ống quần hai đầu to, eo hẹp thì xếp so le khít hơn hẳn làn thẳng."""
        ong = [[0, 40], [160, 45], [360, 0], [380, 90], [290, 120], [270, 165], [160, 140], [0, 145]]
        d = {"W": 1500, "huong": "tu_do", "sizes": [{"size": "M", "sets": 30, "pieces": [{"id": "ong", "quantity": 4, "vertices": ong}]}]}
        dai = {}
        with tempfile.TemporaryDirectory() as tmp:
            vao = Path(tmp) / "don.json"
            vao.write_text(json.dumps(d), encoding="utf-8")
            for bo in ("2", "4"):  # chỉ chạy bước dựng theo làn
                r = subprocess.run([str(self.nest), "so-do", str(vao), str(Path(tmp) / "ra.json"), "--time", "20", "--threads", "1", "--chi-hang", "1",
                                    "--lan", "4", "--lan-phan", "1", "--lan-bo", bo], capture_output=True, text=True, encoding="utf-8",
                                   env={**os.environ, "SASTAT": "1"})
                dai[bo] = float(re.search(r"dựng được ([\d.]+)", r.stderr).group(1))
        self.assertLess(dai["4"], 0.96 * dai["2"])  # đo được 70,0% và 75,2% độ phủ
        kq = giai(d, 3, 2, extra=["--lan", "4", "--lan-bo", "4", "--max-tilt", "8"], nest=self.nest)
        self.assertEqual(kiem_tra(d, kq)["errors"], [])

    def test_lan_hep(self) -> None:
        """Lỗi cũ: nẹp hẹp hơn một cột của đường chân trời không thấy mặt trên của khối trước nên rơi xuống đáy tấm, đè lên mảnh khác.
        Khi đó luyện kim nhận bản dựng theo làn thì thấy nó dài hơn hẳn số bước làn đã báo."""
        def cong(rong: float, cao: float, lom: float) -> list[list[float]]:
            return [[0, 0], [rong * .3, -lom * cao], [rong * .7, -lom * cao], [rong, 0],
                    [rong * .92, cao], [rong * .6, cao * (1 - lom)], [rong * .35, cao * (1 - lom)], [rong * .06, cao]]

        def nep(a: float, b: float) -> list[list[float]]:
            return [[0, 0], [a, 0], [a, b], [0, b]]
        hinh = [(2, cong(377, 116, .18)), (2, cong(325, 152, .12)), (1, cong(406, 114, .2)), (1, cong(353, 162, .15)), (2, cong(359, 134, .1)),
                (2, nep(4.4, 46)), (2, nep(4.7, 47.5)), (2, nep(14.7, 51.5)), (2, nep(219, 11.2)), (4, nep(223, 11.3))]
        d = {"W": 1500, "huong": "tu_do", "sizes": [{"size": "M", "sets": 20, "pieces": [
            {"id": f"p{i}", "quantity": q, "vertices": v} for i, (q, v) in enumerate(hinh)]}]}
        with tempfile.TemporaryDirectory() as tmp:
            vao = Path(tmp) / "don.json"
            vao.write_text(json.dumps(d), encoding="utf-8")
            chay = [subprocess.Popen([str(self.nest), "so-do", str(vao), str(Path(tmp) / f"{seed}.json"), "--time", "60", "--threads", "1", "--seed",
                                      str(seed), "--max-tilt", "8", "--max-dinh", "96", "--lan", "4", "--chi-hang", "4"], stdout=subprocess.DEVNULL,
                                     stderr=subprocess.PIPE, text=True, encoding="utf-8", env={**os.environ, "SASTAT": "1"}) for seed in (1, 2, 3, 4)]
            for seed, p in enumerate(chay, 1):
                loi = p.communicate(timeout=60)[1]
                with self.subTest(seed):
                    lan = float(re.search(r"dựng được ([\d.]+)", loi).group(1))
                    self.assertLess(float(re.search(r"nhận bản theo làn: .* dài ([\d.]+)", loi).group(1)), 1.001 * lan)

    def test_nhieu_ban(self) -> None:
        """--nhieu 1 (nhiều bản ngắn cùng dự thi): bản vẽ hợp lệ ở đơn quần jean, đơn nhiều hình tròn nhỏ phải chèn sau và đơn ít mảnh;
        không đơn nào được bỏ sót mảnh."""
        jean = json.loads(JEAN.read_text(encoding="utf-8"))["pieces"]
        tron = [*phong(1.0), {"id": "tron", "quantity": 6, "radius": 22}]
        to = [{"id": "to", "quantity": 1, "vertices": [[0, 0], [1300, 0], [1300, 900], [0, 700]]}]
        for ten, manh, so in (("jean", jean, 4), ("tron", tron, 5), ("to", to, 2)):
            with self.subTest(ten):
                d = {"W": 1500, "huong": "tu_do", "sizes": [{"size": "M", "sets": so, "pieces": manh}]}
                kq = giai(d, 4, 2, extra=["--lan", "3", "--nen-lp", "1", "--nhieu", "1", "--max-tilt", "8"], nest=self.nest)
                self.assertEqual(kiem_tra(d, kq)["errors"], [])
                self.assertEqual(len(kq["placements"]), so * sum(m["quantity"] for m in manh))

    def test_tu_do_dung_goc_khoa(self) -> None:
        """tu_do dựng bằng NFP ở góc khóa rồi mới xoay (--td-nfp 1), có và không dựng theo hàng: bản vẽ vẫn hợp lệ."""
        for co in ([], ["--hang", "1"], ["--hang", "1", "--hang-lon", "0.1"], ["--win-nen", "3", "--win2", "0.5"]):
            with self.subTest(co=co):
                d = don("tu_do", 8, 6)
                kq = giai(d, 3, 2, extra=["--td-nfp", "1", "--win", "0.7", *co], nest=self.nest)
                self.assertEqual(kiem_tra(d, kq)["errors"], [])
                self.assertGreater(kq["density"], 0.6)

    def test_ep_tiep_tu_huong_khac(self) -> None:
        """Bản vẽ mỗi bộ một chiều nạp vào tu_do hay chính nó đều hợp lệ và không dài ra; đơn khác thì báo lỗi, không sập."""
        with tempfile.TemporaryDirectory() as t:
            f = str(Path(t) / "ban.txt")
            dau = giai(don("moi_bo", 5, 4), 2, 2, extra=["--save-best", f], nest=self.nest)
            for huong in ("moi_bo", "tu_do"):
                with self.subTest(huong):
                    d = don(huong, 5, 4)
                    kq = giai(d, 2, 2, extra=["--load-start", f], nest=self.nest)
                    self.assertEqual(kiem_tra(d, kq)["errors"], [])
                    self.assertLessEqual(kq["length"], dau["length"] + 0.01)
            with self.assertRaisesRegex(Exception, "không khớp|thiếu hoặc thừa|bản vẽ"):
                giai(don("moi_bo", 6, 4), 1, 1, extra=["--load-start", f], nest=self.nest)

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
        with self.assertRaisesRegex(RuntimeError, "rỗng"):
            self.chay(don("moi_bo", 0, 0))


class NhieuDinh(unittest.TestCase):
    """--max-dinh: mảnh 256 đỉnh phải xếp xong trong hạn giờ (không rút gọn thêm thì quá 90 giây vẫn chưa xong)."""

    def test_poly256(self) -> None:
        de = json.loads((JEAN.parent / "s08_poly256.json").read_text())
        with tempfile.TemporaryDirectory() as t:
            vao, ra = Path(t) / "v.json", Path(t) / "r.json"
            vao.write_text(json.dumps({"W": de["W"], "huong": "tu_do", "sizes": [{"size": "A", "sets": 2, "pieces": de["pieces"]}]}))
            subprocess.run([str(tim_hoac_build_cpp()), "so-do", str(vao), str(ra), "--time", "8", "--threads", "2",
                            "--max-tilt", "8", "--max-dinh", "96", "--quiet"], check=True, timeout=45)
            self.assertGreater(json.loads(ra.read_text())["density"], 0.4)


if __name__ == "__main__":
    unittest.main()
