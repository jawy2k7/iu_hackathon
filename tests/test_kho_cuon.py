"""Kiểm kế hoạch theo kho cuộn: đọc cuộn, chọn khổ, so với vét cạn, bất biến trên kho ngẫu nhiên. Chạy: python tests/test_kho_cuon.py"""
from __future__ import annotations

import itertools
import json
import random
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ke_hoach import don as D  # noqa: E402
from ke_hoach import kho_cuon as K  # noqa: E402
from ke_hoach.server import tao_may_chu  # noqa: E402
from src.so_do import kiem_tra  # noqa: E402

CD = {**D.MAC_DINH, "dai_ban_mm": 10000, "dau_ban_mm": 0, "max_lop": 20, "max_lan_cat": 4, "gia_cat_m": 1}


def kiem(t: unittest.TestCase, ck: K.ChonKho, kh: K.KeHoachKho) -> None:
    """Các điều luôn phải đúng với mọi kế hoạch trả ra."""
    cd = ck.cd
    for r, w in enumerate(ck.cuon):
        t.assertLessEqual(sum(ck.dai(c) * n for (c, q), n in kh.items() if q == r), 1000 * w.met + 1e-6, "trải quá chiều dài cuộn")
    for (c, r), n in kh.items():
        t.assertGreater(n, 0)
        t.assertLessEqual(c.kho_mm, ck.cuon[r].kho_mm, "sơ đồ rộng hơn cuộn")
        t.assertLessEqual(c.dai_mm, cd["dai_ban_mm"] - cd["dau_ban_mm"] + 1e-6)
    lop = K.so_lop(kh)
    for s, tren in enumerate(ck.tren):
        t.assertLessEqual(sum(c.v[s] * p for c, p in lop.items()), tren, "cắt quá số cho phép")
    t.assertTrue(all(ck.lan_cat(p) for p in lop.values()), "không chia lớp đúng luật được")
    t.assertLessEqual(sum(len(ck.lan_cat(p)) for p in lop.values()), cd["max_lan_cat"])


class DocCuon(unittest.TestCase):
    def test_doc(self) -> None:
        self.assertEqual(D.doc_cuon_kho([{"ten": "A1", "met": 98.5, "kho_mm": 1520}, {"met": 80}], 1500),
                         [D.Cuon("A1", 98.5, 1520.0), D.Cuon("Cuộn 2", 80.0, 1500)])
        for sai in ([], "x", [1], [{"met": 0}], [{"met": True}], [{"met": 50, "kho_mm": 10}], [{"met": float("nan")}],
                    [{"ten": "A", "met": 5}, {"ten": "A", "met": 6}], [{"met": 5}] * 201):
            with self.assertRaises(D.LoiDon, msg=str(sai)[:40]):
                D.doc_cuon_kho(sai, 1500)

    def test_don_lay_kho_hep_nhat(self) -> None:
        don = {"rap": {"mau": "r01_quan_jean"}, "co": [{"ten": "M", "so_luong": 20}], "cuon": [{"met": 50, "kho_mm": 1510}, {"met": 60, "kho_mm": 1480}]}
        d = D.doc_don(don)
        self.assertEqual((d["cai_dat"]["kho_mm"], len(d["cuon"])), (1480, 2))
        self.assertEqual(D.doc_don({**don, "cuon": []})["cuon"], [])


class ChonKho(unittest.TestCase):
    def test_chon_kho(self) -> None:
        c = [D.Cuon(str(i), m, w) for i, (m, w) in enumerate(((100, 1480), (10, 1485), (100, 1500), (100, 1520)))]
        self.assertEqual(K.chon_kho(c), [1480, 1500, 1520])
        self.assertEqual(K.chon_kho(c, 1), [1480])
        self.assertEqual(K.chon_kho(c[:1]), [1480])
        self.assertEqual(K.chon_kho(c, 9), [1480, 1485, 1500, 1520])

    def test_chon_kho_dung_vet_can(self) -> None:
        R = random.Random(5)
        for _ in range(30):
            c = [D.Cuon(str(i), R.randint(20, 100), R.choice(range(1450, 1531, 10))) for i in range(R.randint(1, 9))]
            muc = sorted({x.kho_mm for x in c})
            bo = lambda ds: sum(x.met * (x.kho_mm - max(w for w in ds if w <= x.kho_mm)) for x in c)  # noqa: E731
            tot = min(bo((muc[0], *q)) for n in range(3) for q in itertools.combinations(muc[1:], n))
            self.assertAlmostEqual(bo(K.chon_kho(c)), tot)


@unittest.skipUnless(K.co_san(), "cần OR-Tools")
class Giai(unittest.TestCase):
    A = [1.2e6, 1.4e6]

    def test_so_voi_vet_can(self) -> None:
        """Bài nhỏ: 3 sơ đồ, 3 cuộn; vét cạn mọi cách chia lớp rồi so chi phí."""
        R = random.Random(2)
        cd = {**CD, "max_lop": 6, "max_lan_cat": 3, "giu_m": 4}
        for lan in range(6):
            cot = [K.Cot((1, 1), 1480, 1900.0), K.Cot((1, 1), 1520, 1840.0), K.Cot((1, 0), 1480, 950.0)]
            cuon = [D.Cuon(f"C{i}", round(R.uniform(5, 9), 1), R.choice([1480, 1520])) for i in range(3)]
            Q = [R.randint(4, 6), R.randint(3, 4)]
            ck = K.ChonKho(Q, [q + 1 for q in Q], self.A, cd, cuon, 4, 2)
            o = [(c, r) for c in cot for r in range(3) if c.kho_mm <= cuon[r].kho_mm]
            tot = 1e9
            for x in itertools.product(*(range(int(1000 * cuon[r].met) // ck.dai(c) + 1) for c, r in o)):
                kh = {k: n for k, n in zip(o, x) if n}
                cat = [sum(c.v[s] * n for (c, _), n in kh.items()) for s in (0, 1)]
                if all(q <= c <= q + 1 for q, c in zip(Q, cat)):
                    t = ck.tong(kh)
                    if t["lan_cat"] <= 3 and all(sum(ck.dai(c) * n for (c, q), n in kh.items() if q == r) <= 1000 * cuon[r].met for r in range(3)):
                        tot = min(tot, t["chi_phi_m"])
            kh = ck.giai(cot, 1.5)
            if tot == 1e9:
                self.assertTrue(any(ck.thieu(kh)), f"lần {lan}")
                continue
            kiem(self, ck, kh)
            self.assertAlmostEqual(ck.tong(kh)["chi_phi_m"], tot, 6, f"lần {lan}")

    def kho(self, seed: int, du: float, **them: object) -> tuple[K.ChonKho, list[K.Cot]]:
        """Đơn 2 cỡ, sơ đồ dài theo diện tích ở ba khổ, kho cuộn ngẫu nhiên có tổng số mét bằng `du` lần mức cần."""
        R = random.Random(seed)
        cd = {**CD, "max_lan_cat": 8, **them}
        cot = [K.Cot((a, b), W, (a * 1.2e6 + b * 1.4e6) / W / R.uniform(0.80, 0.86))
               for W in (1480, 1500, 1520) for a in range(5) for b in range(5) if a + b]
        Q = [R.randrange(60, 120, 2), R.randrange(60, 120, 2)]
        can, cuon = sum(q * a for q, a in zip(Q, self.A)) / 1480 / 0.85 / 1000, []
        while sum(c.met for c in cuon) < du * can:
            cuon.append(D.Cuon(f"C{len(cuon)}", round(R.uniform(25, 60), 1), R.choice([1480, 1500, 1520])))
        return K.ChonKho(Q, [D.tran_cat(q, cd) for q in Q], self.A, cd, cuon, 10, 2), cot

    def test_kho_ngau_nhien(self) -> None:
        for seed, them in ((1, {}), (2, {"lop_chan": True}), (3, {"min_lop": 5, "cat_du": 3}), (4, {"dau_ban_mm": 40})):
            ck, cot = self.kho(seed, 1.25, **them)
            kh = ck.giai(cot, 1.5)
            kiem(self, ck, kh)
            self.assertFalse(any(ck.thieu(kh)), f"seed {seed}")
            hep = ck.giai([c for c in cot if c.kho_mm == 1480], 1.5)  # chỉ khổ hẹp nhất: không thể rẻ hơn hẳn
            self.assertLessEqual(ck.tong(kh)["chi_phi_m"], ck.tong(hep)["chi_phi_m"] * 1.01)

    def test_kho_vua_khit(self) -> None:
        """Kho 10–12 cuộn chỉ dư chút ít: luôn phải ra kế hoạch, kể cả khi không cách nào chia trọn được ngay."""
        for seed in (2, 7):
            a, cot = self.kho(seed, 1.25)
            b, _ = self.kho(seed + 50, 1.25)
            cuon = [c._replace(ten=f"C{i}") for i, c in enumerate(a.cuon + b.cuon)]
            ck = K.ChonKho([x + y for x, y in zip(a.Q, b.Q)], [x + y for x, y in zip(a.tren, b.tren)], self.A, {**a.cd, "max_lop": 60}, cuon, 10, 2)
            kh = ck.giai(cot, 1.5)
            self.assertTrue(kh, f"seed {seed}")
            kiem(self, ck, kh)

    def test_thieu_vai(self) -> None:
        ck, cot = self.kho(7, 0.6)
        kh = ck.giai(cot, 1.5)
        kiem(self, ck, kh)
        self.assertTrue(any(ck.thieu(kh)))
        ma = {c: f"s{i}" for i, c in enumerate(cot)}
        pa = K.phuong_an(ck, kh, ma, ["S", "M"])
        self.assertGreater(pa["kho_cuon"]["mua_them_m"], 0)
        self.assertEqual(pa["kho_cuon"]["thieu"], {t: n for t, n in zip(("S", "M"), ck.thieu(kh)) if n})

    def test_phieu_trai_khop(self) -> None:
        """Phiếu trải, bảng cuộn và bảng sơ đồ phải nói cùng một số lớp."""
        ck, cot = self.kho(9, 1.3)
        moc = ck._chon_nhom(ck.loc([c for c in cot if c.kho_mm == 1480]), 1, 8, 0.0, False)
        sau = ck.gan(moc, 1.5)  # tính một lần như chay.py: `giai` chỉ bảo đảm không đắt hơn đúng cách chia này
        kh = ck.giai(cot, 1.5, [sau])
        pa = K.phuong_an(ck, kh, {c: "s1" for c in cot}, ["S", "M"], moc, sau)
        kc = pa["kho_cuon"]
        for s in pa["so_do"]:
            phieu = [x for x in kc["phieu"] if x["so_do"] == s["stt"]]
            self.assertEqual([x["lop"] for x in phieu], s["lop_tung_lan"])
            self.assertEqual(sum(c["lop"].get(str(s["stt"]), 0) for c in kc["cuon"]), s["tong_lop"])
            for c in kc["cuon"]:
                self.assertEqual(sum(y["lop"] for x in phieu for y in x["cuon"] if y["cuon"] == c["ten"]), c["lop"].get(str(s["stt"]), 0))
        self.assertAlmostEqual(kc["bo_m"], sum(c["con_m"] for c in kc["cuon"] if c["viec"] == "bo"), 1)
        self.assertLessEqual(kc["chi_phi_m"], kc["moc"]["chia_sau"]["chi_phi_m"] + 1e-6)
        self.assertLessEqual(kc["moc"]["chia_sau"]["chi_phi_m"], kc["moc"]["lan_luot"]["chi_phi_m"] + 1e-6)

    def test_doi_dai(self) -> None:
        """Sửa tay làm sơ đồ ngắn đi: các con số phải đúng bằng khi tính lại từ đầu. Dài quá thì báo cuộn không còn đủ."""
        ck, cot = self.kho(3, 1.3)
        kh = ck.giai(cot, 1.5)
        ma = {c: f"s{i}" for i, c in enumerate(cot)}
        dau = next(iter(K.so_lop(kh)))
        for them, du in ((-30.0, True), (0.0, True), (4000.0, False)):
            moi = dau._replace(dai_mm=dau.dai_mm + them)
            pa = K.phuong_an(ck, kh, ma, ["S", "M"])
            for s in pa["so_do"]:
                if s["id"] == ma[dau]:
                    s["dai_mm"] = moi.dai_mm
                    s["vai_m"] = s["tong_lop"] * ck.dai(moi) / 1000
            pa["tong_vai_m"] = sum(s["vai_m"] for s in pa["so_do"])
            self.assertEqual(K.doi_dai(pa, ck.e), du)
            if du:
                dung = K.phuong_an(ck, {(moi if c == dau else c, r): n for (c, r), n in kh.items()}, {**ma, moi: ma[dau]}, ["S", "M"])
                for k in ("trai_m", "bo_m", "tra_m", "cuon_do", "chi_phi_m"):
                    self.assertAlmostEqual(pa["kho_cuon"][k], dung["kho_cuon"][k], delta=0.06, msg=k)
                self.assertEqual([c["viec"] for c in pa["kho_cuon"]["cuon"]], [c["viec"] for c in dung["kho_cuon"]["cuon"]])

    def test_so_do_ngan_an_dau_cuon(self) -> None:
        """Mọi sơ đồ dài đều gần 9,5 m, cuộn nào cũng thừa một khúc: phải tự thêm sơ đồ ngắn để dùng đầu cuộn, dù sơ đồ ngắn kém khít hơn."""
        R = random.Random(3)
        cuon = [D.Cuon(f"C{i}", round(R.uniform(40, 80), 1), 1480) for i in range(23)]
        cot = [K.Cot((6, 1), 1480, 9500.0), K.Cot((1, 6), 1480, 9510.0), K.Cot((3, 4), 1480, 9505.0), K.Cot((1, 1), 1480, 2850.0)]
        ck = K.ChonKho([420, 420], [420, 420], self.A, {**CD, "max_lop": 60, "max_lan_cat": 8, "gia_cat_m": 8}, cuon, 10, 2)
        dai = ck.gan(ck._chon_nhom(cot[:3], 1, 8, 0.0, False), 0.5)
        kh = ck.giai(cot, 3, [dai])
        kiem(self, ck, kh)
        self.assertLess(ck.tong(kh)["chi_phi_m"], 0.985 * ck.tong(dai)["chi_phi_m"])
        self.assertLess(ck.tong(kh)["bo_m"], 0.4 * ck.tong(dai)["bo_m"])
        self.assertEqual(list(K.so_lop(kh))[-1], cot[3])
        phieu = K.phuong_an(ck, kh, {c: "s1" for c in cot}, ["S", "M"])["kho_cuon"]["phieu"]
        self.assertTrue(any(x["mo_do"] for x in phieu[-1]["cuon"]))
        self.assertFalse(any(x["mo_do"] for x in phieu[0]["cuon"]))

    def test_lan_luot(self) -> None:
        """9 m một lớp: cuộn 20 m trải 2 lớp dư 2 m, cuộn 30 m trải 3 lớp dư 3 m."""
        c = K.Cot((1, 0), 1480, 9000.0)
        ck = K.ChonKho([5, 0], [5, 0], self.A, CD, [D.Cuon("a", 20, 1480), D.Cuon("b", 30, 1480)], 2.5, 2)
        kh = ck.lan_luot({c: 5})
        self.assertEqual(kh, {(c, 0): 2, (c, 1): 3})
        t = ck.tong(kh)
        self.assertEqual((t["trai_m"], t["bo_m"], t["tra_m"], t["lan_cat"], t["thieu_bo"]), (45, 2, 3, 1, 0))
        self.assertAlmostEqual(t["chi_phi_m"], 45 + 2 + 1 + 3)  # một lần cắt 1 m, một cuộn mở dở phải cất lại 3 m
        c2 = K.Cot((0, 1), 1480, 2000.0)
        self.assertAlmostEqual(ck.tong({**kh, (c2, 0): 1})["chi_phi_m"], 45 + 2 + 0 + 2 + 3 + 0.2)  # cuộn a lên bàn lần nữa: 0,2 m


@unittest.skipUnless(K.co_san(), "cần OR-Tools")
class MayChu(unittest.TestCase):
    """Một đơn nhỏ tính thật qua HTTP, rồi tính lại theo kho khác, theo phần đã cắt dở, và với kho thiếu vải."""

    CUON = [{"ten": "A1", "met": 32, "kho_mm": 1500}, {"ten": "A2", "met": 28.5, "kho_mm": 1520}, {"ten": "=A3", "met": 30, "kho_mm": 1510}]
    DON = {"ten": "Theo kho", "rap": {"mau": "r01_quan_jean"}, "co": [{"ten": "S", "so_luong": 20}, {"ten": "M", "so_luong": 30}],
           "cuon": CUON, "cai_dat": {"giay": 15, "dai_ban_mm": 6000, "max_lop": 20, "gia_cat_m": 2}}

    @classmethod
    def setUpClass(cls) -> None:
        cls.tam = tempfile.TemporaryDirectory()
        cls.sv = tao_may_chu("127.0.0.1", 0, Path(cls.tam.name))
        threading.Thread(target=cls.sv.serve_forever, daemon=True).start()
        cls.ma = cls.tinh(cls.DON)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.sv.shutdown()
        cls.sv.RequestHandlerClass.quan_ly.tat()
        cls.sv.server_close()
        cls.tam.cleanup()

    @classmethod
    def goi(cls, d: str, than: object = None) -> tuple[int, object]:
        r = urllib.request.Request(f"http://127.0.0.1:{cls.sv.server_address[1]}{d}", None if than is None else json.dumps(than).encode(),
                                   {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=60) as f:
                du_lieu = f.read()
                return f.status, json.loads(du_lieu) if "json" in f.headers["Content-Type"] else du_lieu
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    @classmethod
    def tinh(cls, don: dict) -> str:
        """Gửi đơn, đợi tính xong, trả mã đơn."""
        ma = cls.goi("/api/jobs", don)[1]["id"]
        while cls.goi(f"/api/jobs/{ma}")[1]["trang_thai"] in ("cho", "chay"):
            time.sleep(0.5)
        return ma

    def kiem_pa(self, p: dict, cuon: list[dict], dat: dict[str, int], ma: str = "") -> None:
        kho = {c["ten"]: c for c in cuon}
        dung = dict.fromkeys(kho, 0.0)
        for s in p["so_do"]:
            sd = self.goi(f"/api/jobs/{ma or self.ma}/so-do/{s['id']}.json")[1]
            self.assertEqual(sd["W"], s["kho_mm"])
            for c in p["kho_cuon"]["cuon"]:
                n = c["lop"].get(str(s["stt"]), 0)
                dung[c["ten"]] += n * (sd["dai_mm"] + 40)
                self.assertTrue(not n or sd["W"] <= kho[c["ten"]]["kho_mm"])
        for t, d in dung.items():
            self.assertLessEqual(d, 1000 * kho[t]["met"])
        for t, n in dat.items():
            self.assertEqual(sum(s["bo"].get(t, 0) * s["tong_lop"] for s in p["so_do"]), n, t)

    def test_ket_qua(self) -> None:
        j = self.goi(f"/api/jobs/{self.ma}")[1]
        self.assertEqual((j["trang_thai"], j["don"]["cai_dat"]["kho_mm"]), ("xong", 1500), j["loi"])
        p = next(p for p in j["ket_qua"]["phuong_an"] if p["id"] == "kho")
        self.kiem_pa(p, self.CUON, {"S": 20, "M": 30})
        don = D.doc_don(self.DON)
        for s in p["so_do"]:  # từng sơ đồ qua bộ kiểm độc lập
            sd = self.goi(f"/api/jobs/{self.ma}/so-do/{s['id']}.json")[1]
            b = kiem_tra({"W": sd["W"], "huong": "moi_bo", "sizes": [{**c, "sets": s["bo"][c["size"]]} for c in don["sizes"] if s["bo"].get(c["size"])]},
                         {"placements": [{"size": m["co"], "set_id": m["bo"], "piece_id": m["id"], "vertices": m["dinh"]} for m in sd["manh"]]})
            self.assertTrue(b["valid"], b["errors"][:2])
        ma, csv = self.goi(f"/api/jobs/{self.ma}/kho.csv")
        self.assertEqual(ma, 200)
        self.assertIn("\nCuộn;Dài (m)", csv.decode("utf-8-sig").replace("\r", ""))
        self.assertIn("'=A3;", csv.decode("utf-8-sig"))  # tên cuộn không được thành công thức Excel
        self.assertEqual(self.goi(f"/api/jobs/{self.ma}/kho/1.dxf")[0], 200)

    def test_tinh_lai(self) -> None:
        d = f"/api/jobs/{self.ma}/theo-kho"
        cuon = [{"ten": "B1", "met": 60, "kho_mm": 1520}, {"ten": "B2", "met": 45}]
        ma, p = self.goi(d, {"cuon": cuon})
        self.assertEqual(ma, 200, p)
        self.kiem_pa(p, [cuon[0], {**cuon[1], "kho_mm": 1500}], {"S": 20, "M": 30})
        self.assertFalse(p["kho_cuon"]["thieu"])
        ma, p2 = self.goi(d, {"cuon": cuon})  # bấm lại với cùng kho: không được kém đi
        self.assertLessEqual(p2["kho_cuon"]["chi_phi_m"], p["kho_cuon"]["chi_phi_m"] + 0.01)
        ma, p = self.goi(d, {"cuon": cuon, "da_cat": {"S": 20, "M": 11}})  # cắt dở: chỉ còn 19 bộ M
        self.assertEqual(ma, 200, p)
        self.kiem_pa(p, [cuon[0], {**cuon[1], "kho_mm": 1500}], {"S": 0, "M": 19})
        self.assertEqual(p["da_cat"], {"S": 20, "M": 11})
        luu = self.goi(f"/api/jobs/{self.ma}")[1]["ket_qua"]["phuong_an"]
        self.assertEqual([x for x in luu if x["id"] == "kho"], [p])
        ma, p = self.goi(d, {"cuon": [{"met": 20}]})  # không đủ vải
        self.assertEqual(ma, 200, p)
        self.assertGreater(p["kho_cuon"]["mua_them_m"], 10)
        self.assertTrue(p["kho_cuon"]["thieu"])

    def test_don_tinh_truoc_khi_co_cuon(self) -> None:
        """Đơn tính không kèm cuộn, và đơn không có bảng sơ đồ (bản cũ, đơn mẫu), vẫn tính theo kho được."""
        cuon = [{"ten": "B1", "met": 60, "kho_mm": 1520}, {"ten": "B2", "met": 45, "kho_mm": 1500}]
        ma = self.tinh({**self.DON, "cuon": []})
        bang = Path(self.tam.name) / ma / "bang_so_do.json"
        self.assertGreater(len(json.loads(bang.read_text(encoding="utf-8"))), 2)
        for _ in range(2):
            c, p = self.goi(f"/api/jobs/{ma}/theo-kho", {"cuon": cuon})
            self.assertEqual(c, 200, p)
            self.kiem_pa(p, cuon, {"S": 20, "M": 30}, ma)
            bang.unlink(missing_ok=True)

    def test_sua_tay(self) -> None:
        """Lưu sửa tay ở đơn theo kho: kiểm theo khổ của chính sơ đồ, phần còn của cuộn đổi theo, thiếu vải thì bỏ kế hoạch kho."""
        ma = self.tinh(self.DON)
        d, thu_muc = f"/api/jobs/{ma}", Path(self.tam.name) / ma
        lay = lambda: next((p for p in self.goi(d)[1]["ket_qua"]["phuong_an"] if p["id"] == "kho"), None)  # noqa: E731
        p = lay()
        sd = self.goi(f"{d}/so-do/{p['so_do'][0]['id']}.json")[1]
        len_20 = {str(i): [0, 20, False] for i in range(len(sd["manh"]))}
        self.assertFalse(self.goi(f"{d}/so-do/{sd['id']}/kiem", {"doi": len_20})[1]["hop_le"])  # chạm mép trên khổ 150 cm
        (thu_muc / "so-do" / "s999.json").write_text(json.dumps({**sd, "id": "s999", "W": 1520}), encoding="utf-8")
        b = self.goi(f"{d}/so-do/s999/kiem", {"doi": len_20})[1]
        self.assertTrue(b["hop_le"], b["loi"])

        dich = {str(i): [3, 0, False] for i in range(len(sd["manh"]))}  # cả sơ đồ dời 3 mm: dài thêm 3 mm mỗi lớp
        c, b = self.goi(f"{d}/so-do/{sd['id']}/luu", {"doi": dich})
        self.assertEqual((c, b.get("hop_le"), b.get("bo_kho")), (200, True, None), b)
        q = lay()
        self.assertEqual(q["so_do"][0]["id"], b["id"])
        self.assertAlmostEqual(q["kho_cuon"]["trai_m"] - p["kho_cuon"]["trai_m"], 0.003 * p["so_do"][0]["tong_lop"], delta=0.02)
        self.kiem_pa(q, self.CUON, {"S": 20, "M": 30}, ma)
        c, r = self.goi(f"{d}/theo-kho", {"cuon": self.CUON})  # sơ đồ vừa sửa dùng lại được khi tính theo kho
        self.assertEqual(c, 200, r)

        kq = json.loads((thu_muc / "ket_qua.json").read_text(encoding="utf-8"))
        p = next(p for p in kq["phuong_an"] if p["id"] == "kho")
        s = p["so_do"][0]
        for w in p["kho_cuon"]["cuon"]:  # mọi cuộn vừa khít: dài thêm 3 mm là không đủ
            w["met"] = sum((x["dai_mm"] + 40) / 1000 * w["lop"].get(str(x["stt"]), 0) for x in p["so_do"])
        (thu_muc / "ket_qua.json").write_text(json.dumps(kq), encoding="utf-8")
        n = len(self.goi(f"{d}/so-do/{s['id']}.json")[1]["manh"])
        c, b = self.goi(f"{d}/so-do/{s['id']}/luu", {"doi": {str(i): [3, 0, False] for i in range(n)}})
        self.assertEqual((c, b.get("bo_kho")), (200, True), b)
        self.assertIsNone(lay())
        self.assertTrue(self.goi(d)[1]["ket_qua"]["phuong_an"])

    def test_bao_loi(self) -> None:
        d = f"/api/jobs/{self.ma}/theo-kho"
        for than, chu in (({}, "Chưa nhập cuộn"), ({"cuon": [{"met": 50, "kho_mm": 1200}]}, "150 cm"), ({"cuon": [{"met": 50}], "da_cat": {"X": 1}}, "không thuộc"),
                          ({"cuon": [{"met": 50}], "da_cat": {"S": 20, "M": 30}}, "đủ số lượng"), ({"cuon": [{"met": 50}], "da_cat": {"S": -1}}, "âm"),
                          ({"cuon": [{"met": 50}], "giu_m": "x"}, "số hợp lệ"), ({"cuon": "x"}, "cuộn")):
            ma, r = self.goi(d, than)
            self.assertEqual(ma, 400, than)
            self.assertIn(chu, r["loi"])


if __name__ == "__main__":
    unittest.main()
