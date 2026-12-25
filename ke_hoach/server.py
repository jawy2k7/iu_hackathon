"""Máy chủ web cho kế hoạch cắt. Chỉ dùng thư viện chuẩn của Python; API ở API.md.

Chạy từ thư mục repo:  uv run python -m ke_hoach.server      rồi mở http://127.0.0.1:8770

Mỗi đơn tính trong một tiến trình riêng, lần lượt từng đơn. Đóng trình duyệt thì vẫn tính tiếp; tắt máy chủ giữa chừng
thì lần mở sau tự tính lại các đơn còn dở.
"""
from __future__ import annotations

import argparse
import base64
import hmac
import json
import mimetypes
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from ke_hoach import cuon, kho_cuon, sua
from ke_hoach import don as D
from ke_hoach.chay import ghi_json
from ke_hoach.dxf import doc_dxf
from ke_hoach.gop import gop_don
from ke_hoach.xuat import csv_ke_hoach, dxf_so_do, plt_so_do, svg_so_do, them_phu

GOC = Path(__file__).resolve().parent.parent
STATIC = Path(__file__).resolve().parent / "static"
MAX_THAN = 8 * 1024 * 1024
XONG = {"xong", "loi", "huy"}
DON_MAU = Path(__file__).resolve().parent / "mau"  # đơn đã tính sẵn, chỉ đọc


def doc_json(f: Path) -> Any:
    """Nội dung JSON, hoặc None nếu chưa có hay đang hỏng."""
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


class DangDung(RuntimeError):
    """Thư mục dữ liệu đang có máy chủ khác dùng."""


class QuanLy:
    """Hàng đợi các đơn; trạng thái nằm trên đĩa để mở lại được."""

    def __init__(self, thu_muc: Path, luong: int = 0, hang_doi: int = 20) -> None:
        self.goc, self.luong, self.hang_doi = thu_muc, luong, hang_doi
        self.goc.mkdir(parents=True, exist_ok=True)
        self.khoa_file = self._giu_thu_muc()
        self.khoa = threading.RLock()
        self.co_viec = threading.Condition(self.khoa)
        self.jobs: dict[str, dict[str, Any]] = {}
        self.tien_trinh: tuple[str, subprocess.Popen] | None = None
        self.dung = False
        for f in sorted(self.goc.glob("*/job.json")):
            j = doc_json(f)
            if isinstance(j, dict) and j.get("id") == f.parent.name:
                if j["trang_thai"] not in XONG:
                    j["trang_thai"] = "cho"  # lần trước tắt giữa chừng: tính lại
                self.jobs[j["id"]] = j
        self.mau: dict[str, dict[str, Any]] = {}
        for f in sorted(DON_MAU.glob("*/job.json")):
            j = doc_json(f)
            if isinstance(j, dict):
                self.mau[j["id"]] = j
        self.luong_chay = threading.Thread(target=self._vong, daemon=True)
        self.luong_chay.start()

    def _giu_thu_muc(self) -> Any:
        """Mỗi thư mục dữ liệu chỉ một máy chủ dùng; hệ điều hành tự nhả khóa khi tiến trình chết."""
        f = open(self.goc / "khoa", "a+", encoding="utf-8")
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close()
            raise DangDung(f"Đã có một máy chủ khác đang dùng thư mục {self.goc}. Hãy dùng máy chủ đó, hoặc đổi --du-lieu.") from None
        return f

    def thu_muc(self, ma: str) -> Path:
        return (DON_MAU if ma in self.mau else self.goc) / ma

    def co(self, ma: str) -> bool:
        return ma in self.jobs or ma in self.mau

    def _luu(self, j: dict[str, Any]) -> None:
        ghi_json(self.thu_muc(j["id"]) / "job.json", j)

    def tao(self, vao: dict[str, Any]) -> str:
        don = D.doc_don(vao)
        json.dumps(vao, ensure_ascii=False).encode("utf-8")  # chữ hỏng thì báo lỗi trước khi tạo thư mục
        with self.khoa:
            if sum(j["trang_thai"] not in XONG for j in self.jobs.values()) >= self.hang_doi:
                raise D.LoiDon(f"Đang có {self.hang_doi} đơn chờ tính, hãy đợi bớt rồi thử lại")
            ma = f"{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
            self.thu_muc(ma).mkdir(parents=True)
            ghi_json(self.thu_muc(ma) / "don.json", vao)
            rap = vao["rap"]
            ten_rap = str(vao.get("ten_rap") or "Rập tải lên")[:80] if "pieces" in rap or "sizes" in rap else D.MAU[str(rap["mau"])]
            j = {"id": ma, "ten": don["ten"], "tao_luc": datetime.now().astimezone().isoformat(timespec="seconds"),
                 "trang_thai": "cho", "loi": None, "canh_bao": don["canh_bao"], "giay_toi_da": don["cai_dat"]["giay"],
                 "tong_bo": sum(s["sets"] for s in don["sizes"]), "so_co": len(don["sizes"]), "bat_dau": None, "ket_thuc": None,
                 "don": {"ten": don["ten"], "rap": {"ten": ten_rap}, "co": [{"ten": s["size"], "so_luong": s["sets"], **{k: c[k] for k in ("rap_co", "co_doc", "co_ngang") if k in c}}
                                for s, c in zip(don["sizes"], vao["co"])],
                         "cai_dat": don["cai_dat"]}}
            self.jobs[ma] = j
            self._luu(j)
            self.co_viec.notify_all()
            return ma

    def tao_gop(self, vao: Any) -> str:
        """Ghép các đơn đã lưu (POST /api/gop-don) thành một đơn mới."""
        ds = vao.get("id") if isinstance(vao, dict) else None
        if not isinstance(ds, list) or not all(isinstance(m, str) for m in ds) or len(set(ds)) != len(ds):
            raise D.LoiDon("Danh sách đơn cần ghép không đúng dạng hoặc có đơn chọn hai lần")
        don = [doc_json(self.thu_muc(m) / "don.json") if self.co(m) else None for m in ds]
        if any(d is None for d in don):
            raise D.LoiDon("Có đơn không còn dữ liệu nhập, hãy tải lại trang rồi chọn lại")
        return self.tao(gop_don(don, str(vao.get("ten") or "")))

    def _vong(self) -> None:
        while not self.dung:
            try:
                self._mot_vong()
            except Exception as e:  # đĩa đầy, file bị khóa…: hàng đợi vẫn phải sống
                sys.stderr.write(f"lỗi hàng đợi: {e!r}\n")
                with self.khoa:
                    if self.tien_trinh:
                        ma, p = self.tien_trinh
                        self._giet(p)
                        self.tien_trinh = None
                    for j in self.jobs.values():
                        if j["trang_thai"] == "chay":
                            j.update(trang_thai="loi", ket_thuc=time.time(), loi="Máy chủ gặp lỗi khi đọc ghi file của đơn này.")
                time.sleep(0.5)

    def _mot_vong(self) -> None:
        while True:
            with self.khoa:
                j = None
                while j is None:
                    if self.dung:
                        return
                    j = next((x for x in sorted(self.jobs.values(), key=lambda x: x["id"]) if x["trang_thai"] == "cho"), None)
                    if j is None:
                        self.co_viec.wait()
                ma, tm = j["id"], self.thu_muc(j["id"])
                for f in ("ket_qua.json", "loi.json", "tien_do.json", "bang_so_do.json"):
                    (tm / f).unlink(missing_ok=True)
                shutil.rmtree(tm / "so-do", ignore_errors=True)
                j.update(trang_thai="chay", bat_dau=time.time(), ket_thuc=None, loi=None)
                self._luu(j)
                nhat_ky = open(tm / "log.txt", "w", encoding="utf-8")
                them = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
                try:
                    p = subprocess.Popen([sys.executable, "-m", "ke_hoach.chay", str(tm / "don.json"), str(tm), "--luong", str(self.luong), "--theo-cha"],
                                         cwd=GOC, stdin=subprocess.PIPE, stdout=nhat_ky, stderr=subprocess.STDOUT,
                                         env={**os.environ, "PYTHONIOENCODING": "utf-8"}, **them)
                except OSError as e:
                    nhat_ky.close()
                    j.update(trang_thai="loi", ket_thuc=time.time(), loi=f"Không chạy được bộ tính: {e.strerror}")
                    self._luu(j)
                    continue
                self.tien_trinh = (ma, p)
            qua_gio = False
            try:
                p.wait(timeout=j["giay_toi_da"] + 120)
            except subprocess.TimeoutExpired:
                qua_gio = True
                self._giet(p)
            nhat_ky.close()
            p.stdin.close()
            with self.khoa:
                self.tien_trinh = None
                if self.dung or ma not in self.jobs or j["trang_thai"] != "chay":
                    continue
                loi = (doc_json(tm / "loi.json") or {}).get("loi")
                if p.returncode == 0 and not qua_gio:
                    j["trang_thai"] = "xong"
                else:
                    j["trang_thai"] = "loi"
                    j["loi"] = loi or ("Tính quá giờ nên đã dừng." if qua_gio else "Bộ tính dừng bất thường, xem log.txt của đơn này.")
                    if j["loi"].startswith("Không có kế hoạch nào"):
                        j["loi"] += self._them_lan_cat(tm)
                j["ket_thuc"] = time.time()
                self._luu(j)

    @staticmethod
    def _them_lan_cat(tm: Path) -> str:
        """Câu nói thêm khi không ra kế hoạch: số lần cắt đang cho và số nên để."""
        try:
            vao = doc_json(tm / "don.json")
            k = D.doc_don(vao)["cai_dat"]["max_lan_cat"]
            nen = D.goi_y_don(vao)["goi_y"]
        except D.LoiDon:
            return ""
        return f" Số lần cắt tối đa đang là {k}; hãy tăng lên {nen}." if nen > k else ""

    @staticmethod
    def _giet(p: subprocess.Popen) -> None:
        """Dừng cả tiến trình con (lõi xếp rập)."""
        if p.poll() is not None:
            return
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        else:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        p.wait()

    def huy(self, ma: str) -> bool:
        with self.khoa:
            j = self.jobs.get(ma)
            if j is None or j["trang_thai"] in XONG:
                return False
            p = self.tien_trinh[1] if self.tien_trinh and self.tien_trinh[0] == ma else None
            j.update(trang_thai="huy", ket_thuc=time.time())
            self._luu(j)
        if p:
            self._giet(p)
        return True

    def xoa(self, ma: str) -> bool:
        if ma not in self.jobs:
            return False
        self.huy(ma)
        with self.khoa:
            self.jobs.pop(ma, None)
        shutil.rmtree(self.thu_muc(ma), ignore_errors=True)
        return True

    def tat(self) -> None:
        """Dừng khi tắt máy chủ; đơn đang tính giữ trạng thái dở để lần sau tính lại."""
        with self.khoa:
            self.dung = True
            p = self.tien_trinh[1] if self.tien_trinh else None
            self.co_viec.notify_all()
        if p:
            self._giet(p)
        self.luong_chay.join(timeout=5)
        self.khoa_file.close()

    def ket_qua(self, ma: str) -> dict[str, Any] | None:
        kq = doc_json(self.thu_muc(ma) / "ket_qua.json")
        return kq if isinstance(kq, dict) else None

    def sua_so_do(self, ma: str, sd_ma: str, doi: Any, ghi: bool) -> dict[str, Any]:
        """Kiểm một bản sửa tay; `ghi` và hợp lệ thì lưu, trả thêm `id` của sơ đồ mới."""
        tm = self.thu_muc(ma)
        with self.khoa:
            if ghi and ma in self.mau:
                raise D.LoiDon("Đơn mẫu chỉ để xem. Hãy tính lại đơn này rồi sửa.")
            if ma in self.jobs and self.jobs[ma]["trang_thai"] not in XONG:
                raise D.LoiDon("Đơn đang tính, đợi xong rồi hãy sửa")
            sd, kq, vao = doc_json(tm / "so-do" / f"{sd_ma}.json"), self.ket_qua(ma), doc_json(tm / "don.json")
            if not sd or not kq or not vao:
                raise D.LoiDon("Không còn đủ dữ liệu để sửa sơ đồ này")
            don = D.doc_don(vao)
            manh = sua.ap_dung(sd, don["sizes"], doi)
            b = sua.kiem(don, sd, manh)
            if ghi and b["hop_le"]:
                b["id"] = sua.luu(tm, don, kq, sd, manh, b)
            return b

    def chia_cuon(self, ma: str, pa_ma: str, vao: Any) -> dict[str, Any]:
        """Chia lớp cho từng cuộn vải theo một phương án; đầu cuộn được gợi ý bằng các sơ đồ ngắn hơn của chính đơn này."""
        kq = self.ket_qua(ma) or {"phuong_an": []}
        pa = next((p for p in kq["phuong_an"] if p["id"] == pa_ma), None)
        if not pa:
            raise D.LoiDon("Không có phương án này")
        ngan = []
        kho = max(s.get("kho_mm", 0) for s in pa["so_do"])  # phương án theo kho cuộn có sơ đồ ở vài khổ khác nhau
        for f in (self.thu_muc(ma) / "so-do").glob("s*.json"):
            d = doc_json(f)
            if d and (not kho or d["W"] <= kho):
                ngan.append((", ".join(f"{n} {t}" for t, n in d["bo"].items()), d["dai_mm"]))
        dau = (doc_json(self.thu_muc(ma) / "job.json") or {}).get("don", {}).get("cai_dat", {}).get("dau_ban_mm", 0)
        return cuon.chia(pa["so_do"], cuon.doc_cuon(vao), ngan, dau)

    def theo_kho(self, ma: str, vao: dict[str, Any]) -> dict[str, Any]:
        """Tính lại kế hoạch theo kho cuộn, chỉ dùng các sơ đồ đã xếp của đơn nên mất vài giây. Kết quả thành phương án "kho" của đơn.

        vao: {"cuon": [...], "da_cat": {cỡ: số bộ đã cắt xong}, "giu_m": mét}. Có `da_cat` thì chỉ tính phần còn thiếu.
        """
        if not kho_cuon.co_san():
            raise D.LoiDon("Máy này chưa cài OR-Tools nên không tính theo kho cuộn được. Vẫn dùng được nút chia cuộn.")
        tm = self.thu_muc(ma)
        kq, vao_cu = self.ket_qua(ma), doc_json(tm / "don.json")
        if ma in self.jobs and self.jobs[ma]["trang_thai"] not in XONG:
            raise D.LoiDon("Đơn đang tính, đợi xong rồi hãy tính theo kho cuộn")
        if not kq or not vao_cu:
            raise D.LoiDon("Đơn này chưa có kết quả. Hãy bấm “Sửa đơn này” rồi tính lại một lần.")
        them = {"giu_m": vao["giu_m"]} if vao.get("giu_m") is not None else {}
        don = D.doc_don({**vao_cu, "cuon": vao.get("cuon") or [], "cai_dat": {**(vao_cu.get("cai_dat") or {}), **them}}, kiem_kho=False)
        if not don["cuon"]:
            raise D.LoiDon("Chưa nhập cuộn vải nào")
        cd, ten = don["cai_dat"], [s["size"] for s in don["sizes"]]
        da = vao.get("da_cat") or {}
        if not isinstance(da, dict) or set(da) - set(ten):
            raise D.LoiDon("Số đã cắt có cỡ không thuộc đơn này")
        da = {t: int(D._so(n, f"Số đã cắt cỡ {t}", True)) for t, n in da.items()}
        if any(n < 0 for n in da.values()):
            raise D.LoiDon("Số đã cắt không được âm")
        Q = [max(0, s["sets"] - da.get(t, 0)) for s, t in zip(don["sizes"], ten)]
        if not any(Q):
            raise D.LoiDon("Đơn này đã cắt đủ số lượng rồi")
        tren = [max(0, D.tran_cat(s["sets"], cd) - da.get(t, 0)) if q else 0 for s, t, q in zip(don["sizes"], ten, Q)]
        tren = [t + t % 2 if cd["lop_chan"] else t for t in tren]  # đã cắt số lẻ mà phải trải lớp chẵn: cho dư một bộ
        cd["min_lop"] = min(cd["min_lop"], min(t for t in tren if t))  # phần còn lại ít hơn số lớp tối thiểu thì đành trải ít lớp
        bang = doc_json(tm / "bang_so_do.json") or [  # đơn mẫu và đơn tính bằng bản cũ: dùng các sơ đồ có trong kết quả
            {"id": s["id"], "v": [s["bo"].get(t, 0) for t in ten], "kho_mm": cd["kho_mm"], "dai_mm": s["dai_mm"] + 0.05}
            for p in kq["phuong_an"] if p["id"] != "kho" for s in p["so_do"]]
        ma_so_do = {kho_cuon.Cot(tuple(b["v"]), b["kho_mm"], b["dai_mm"]): b["id"] for b in bang}
        ck = kho_cuon.ChonKho(Q, tren, [D.dien_tich_bo(s["pieces"]) for s in don["sizes"]], cd, don["cuon"], cd["giu_m"], self.luong)
        if not ck.loc(list(ma_so_do)):
            hep = min(b["kho_mm"] for b in bang)
            raise D.LoiDon(f"Không cuộn nào trải được sơ đồ của đơn này. Sơ đồ hẹp nhất rộng {hep / 10:g} cm. Hãy tính lại đơn với khổ của các cuộn này.")
        moc, sau, theo_ma = {}, None, {m: c for c, m in ma_so_do.items()}
        thuong = [p for p in kq["phuong_an"] if p["id"] not in ("rieng", "kho")]
        if thuong and not any(da.values()):  # so với phương án rẻ nhất lập theo một khổ, trên cùng các cuộn
            re = min(thuong, key=lambda p: p["tong_vai_m"] + p["so_lan_cat"] * cd["gia_cat_m"])
            if all(s["id"] in theo_ma for s in re["so_do"]):
                moc = {theo_ma[s["id"]]: s["tong_lop"] for s in re["so_do"]}
        if moc:
            sau = ck.gan(moc, 2.0)
        cu = next((p for p in kq["phuong_an"] if p["id"] == "kho"), None)  # bấm lại với cùng kho thì chỉ có thể tốt hơn
        cu = kho_cuon.doc_lai(ck, cu, theo_ma, ten) if cu else None
        kh = ck.giai(list(ma_so_do), 8.0, [x for x in (sau, cu) if x])
        if not kh:
            raise D.LoiDon("Không chia được theo các giới hạn của đơn. Hãy tính lại đơn với số lần cắt tối đa lớn hơn hoặc số lớp tối thiểu nhỏ hơn.")
        pa = kho_cuon.phuong_an(ck, kh, ma_so_do, ten, moc, sau)
        if any(da.values()):
            pa["da_cat"] = da
        with self.khoa:
            if ma in self.jobs and self.jobs[ma]["trang_thai"] in XONG:  # đơn mẫu chỉ để xem: trả kết quả mà không ghi
                kq = self.ket_qua(ma) or kq
                kq["phuong_an"] = [p for p in kq["phuong_an"] if p["id"] != "kho"] + [pa]
                ghi_json(tm / "ket_qua.json", kq)
        return pa

    def danh_sach(self) -> list[dict[str, Any]]:
        with self.khoa:
            ds = [dict(j) for j in [*sorted(self.jobs.values(), key=lambda x: x["id"], reverse=True), *self.mau.values()]]
        ra = []
        for j in ds:
            kq = self.ket_qua(j["id"]) if j["trang_thai"] != "cho" else None
            tt = None
            if kq:
                t = min((p for p in kq["phuong_an"] if p["id"] not in ("rieng", "kho")), key=lambda p: p["tong_vai_m"] + p["so_lan_cat"] * j.get("don", {}).get("cai_dat", {}).get("gia_cat_m", 1))
                tt = {k: t[k] for k in ("tong_vai_m", "so_lan_cat", "do_phu")}
            ra.append({**{k: j[k] for k in ("id", "ten", "tao_luc", "trang_thai", "tong_bo", "so_co")}, "mau": j["id"] in self.mau, "tom_tat": tt})
        return ra

    def chi_tiet(self, ma: str) -> dict[str, Any] | None:
        with self.khoa:
            goc = self.jobs.get(ma) or self.mau.get(ma)
            if goc is None:
                return None
            j = dict(goc)
            cho = sorted(x["id"] for x in self.jobs.values() if x["trang_thai"] == "cho")
            vi_tri = cho.index(ma) + (1 if self.tien_trinh else 0) if ma in cho else 0
        td = doc_json(self.thu_muc(ma) / "tien_do.json") or {}
        da = (j["ket_thuc"] or time.time()) - j["bat_dau"] if j["bat_dau"] else 0.0
        tien_do = {"cho": 0.0, "xong": 1.0}.get(j["trang_thai"], min(0.99, da / j["giay_toi_da"]))
        kq = self.ket_qua(ma) if j["trang_thai"] != "cho" else None
        return {**{k: j[k] for k in ("id", "ten", "tao_luc", "trang_thai", "loi", "canh_bao", "don", "giay_toi_da")},
                "mau": ma in self.mau, "vi_tri_cho": vi_tri, "tien_do": round(tien_do, 4), "giay_da_chay": round(da, 1),
                "buoc": td.get("buoc", "Đang chuẩn bị") if j["trang_thai"] == "chay" else "", "ket_qua": kq}


def cau_hinh() -> dict[str, Any]:
    """Mặc định, giới hạn và danh sách lựa chọn cho giao diện."""
    return {"mac_dinh": D.MAC_DINH, "gioi_han": {k: list(v) for k, v in D.GIOI_HAN.items()}, "huong": D.HUONG,
            "ti_le_co": {k: list(v) for k, v in D.TI_LE_CO.items()}, "wash": D.WASH,
            "mau": [{"id": m, "ten": t, "so_manh": sum(p["quantity"] for p in D.doc_mau(m)["pieces"])} for m, t in D.MAU.items()]}


class XuLy(BaseHTTPRequestHandler):
    """Một yêu cầu HTTP. `quan_ly` và `mat_khau` gắn vào lớp con khi khởi động."""

    quan_ly: QuanLy
    mat_khau = ""
    server_version = "KeHoachCat/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        if len(args) > 1 and str(args[1]).startswith("5"):
            sys.stderr.write(f"{self.address_string()} - {fmt % args}\n")

    def _gui(self, ma: int, than: bytes, loai: str, them: dict[str, str] | None = None) -> None:
        self.send_response(ma)
        dau = {"Content-Type": loai, "Content-Length": str(len(than)), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
               "Content-Security-Policy": "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'",
               **(them or {})}
        for k, v in dau.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(than)

    def _json(self, d: Any, ma: int = 200) -> None:
        self._gui(ma, json.dumps(d, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _loi(self, ma: int, chu: str) -> None:
        self._json({"loi": chu}, ma)

    def _tai(self, than: bytes, loai: str, ten: str) -> None:
        self._gui(200, than, loai, {"Content-Disposition": f'attachment; filename="{ten}"'})

    def _duoc_vao(self) -> bool:
        if not self.mat_khau:
            # không mật khẩu thì chỉ nhận đúng tên máy này, để trang web lạ không trỏ tên miền của họ vào đây
            may = (urlparse("//" + self.headers.get("Host", "")).hostname or "").lower()
            if self.server.server_address[0] in ("127.0.0.1", "::1") and may not in ("127.0.0.1", "localhost", "::1"):
                self._loi(403, "Hãy mở bằng địa chỉ 127.0.0.1")
                return False
            return True
        h = self.headers.get("Authorization", "")
        if h.startswith("Basic "):
            try:
                mk = base64.b64decode(h[6:]).decode("utf-8").partition(":")[2]
                if hmac.compare_digest(mk.encode(), self.mat_khau.encode()):
                    return True
            except ValueError:
                pass
        self._gui(401, "Cần mật khẩu.".encode(), "text/plain; charset=utf-8", {"WWW-Authenticate": 'Basic realm="Ke hoach cat", charset="UTF-8"'})
        return False

    def do_GET(self) -> None:
        try:
            if self._duoc_vao():
                self._get(unquote(urlparse(self.path).path))
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            self._hong(e)

    def _hong(self, e: Exception) -> None:
        """Lỗi ngoài dự tính: ghi ra cửa sổ máy chủ, người dùng chỉ thấy câu chung."""
        sys.stderr.write(f"lỗi khi xử lý {self.path[:200]!r}: {e!r}\n")
        self.close_connection = True
        try:
            self._loi(500, "Máy chủ gặp lỗi khi xử lý yêu cầu này.")
        except OSError:
            pass

    do_HEAD = do_GET

    def _get(self, d: str) -> None:
        q = self.quan_ly
        if d == "/":
            d = "/static/index.html"
        if d.startswith("/static/"):
            if "\0" in d:
                return self._loi(404, "Không có file này")
            f = (STATIC / d[8:]).resolve()
            if STATIC not in f.parents or not f.is_file():
                return self._loi(404, "Không có file này")
            loai = {".js": "text/javascript", ".css": "text/css", ".html": "text/html"}.get(f.suffix) or mimetypes.guess_type(f.name)[0]
            return self._gui(200, f.read_bytes(), f"{loai or 'application/octet-stream'}; charset=utf-8")
        if d == "/api/cau-hinh":
            return self._json(cau_hinh())
        if m := re.fullmatch(r"/api/mau/(\w+)", d):
            try:
                return self._json(D.doc_mau(m[1]))
            except D.LoiDon as e:
                return self._loi(404, str(e))
        if d == "/api/jobs":
            return self._json(q.danh_sach())
        m = re.fullmatch(r"/api/jobs/([\w-]+)(?:/(.+))?", d)
        if not m or not q.co(m[1]):
            return self._loi(404, "Không có đơn này")
        ma, duoi = m[1], m[2]
        if duoi is None:
            j = q.chi_tiet(ma)
            return self._json(j) if j else self._loi(404, "Không có đơn này")
        if n := re.fullmatch(r"so-do/(s\d+)\.json", duoi):
            sd = doc_json(q.thu_muc(ma) / "so-do" / f"{n[1]}.json")
            if sd is None:
                return self._loi(404, "Không có sơ đồ này")
            return self._json(sd)
        if duoi == "don.json":
            vao = doc_json(q.thu_muc(ma) / "don.json")
            return self._json(vao) if vao is not None else self._loi(404, "Không còn dữ liệu nhập của đơn này")
        kq = q.ket_qua(ma)
        if kq is None:
            return self._loi(404, "Đơn này chưa có kết quả")
        if duoi == "ket-qua.json":
            return self._tai(json.dumps(kq, ensure_ascii=False, indent=1).encode("utf-8"), "application/json; charset=utf-8", f"{ma}.json")
        if n := re.fullmatch(r"(k\d+|rieng|kho)(?:\.csv|/(\d{1,3})\.(svg|dxf|plt))", duoi):
            pa = next((p for p in kq["phuong_an"] if p["id"] == n[1]), None)
            if pa and n[2] is None:
                return self._tai(csv_ke_hoach(pa, [c["ten"] for c in (q.jobs.get(ma) or q.mau[ma])["don"]["co"]]), "text/csv; charset=utf-8", f"{ma}-{n[1]}.csv")
            s = next((s for s in pa["so_do"] if str(s["stt"]) == n[2]), None) if pa else None
            sd = doc_json(q.thu_muc(ma) / "so-do" / f"{s['id']}.json") if s else None
            if sd:
                ten = f"{ma}-{n[1]}-so-do-{n[2]}.{n[3]}"
                try:
                    sd = them_phu(sd, D.doc_don(doc_json(q.thu_muc(ma) / "don.json"))["sizes"])
                except D.LoiDon:
                    pass  # đơn cũ không còn dữ liệu nhập: xuất như trước, không có dấu
                if n[3] == "svg":
                    return self._tai(svg_so_do(sd).encode("utf-8"), "image/svg+xml; charset=utf-8", ten)
                if n[3] == "plt":
                    return self._tai(plt_so_do(sd), "application/vnd.hp-hpgl", ten)
                return self._tai(dxf_so_do(sd), "application/dxf", ten)
        return self._loi(404, "Không có đường dẫn này")

    def do_POST(self) -> None:
        try:
            if self._duoc_vao():
                self._post(unquote(urlparse(self.path).path))
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            self._hong(e)

    def _post(self, d: str) -> None:
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if not 0 <= n <= MAX_THAN:
            self.close_connection = True
            return self._loi(413, f"Dữ liệu quá lớn (tối đa {MAX_THAN // 1024 // 1024} MB)")
        than = self.rfile.read(n)
        # chặn trang web khác gửi lệnh vào máy chủ đang chạy trên máy này
        nguon = self.headers.get("Origin")
        if nguon and urlparse(nguon).netloc != self.headers.get("Host"):
            return self._loi(403, "Yêu cầu đến từ trang khác")
        if self.headers.get_content_type() != "application/json":
            return self._loi(415, "Chỉ nhận JSON")
        q = self.quan_ly
        if d == "/api/jobs":
            try:
                return self._json({"id": q.tao(json.loads(than.decode("utf-8")))})
            except D.LoiDon as e:
                return self._loi(400, str(e))
            except (ValueError, RecursionError):
                return self._loi(400, "Dữ liệu gửi lên không đọc được")
        if d == "/api/gop-don":
            try:
                return self._json({"id": q.tao_gop(json.loads(than.decode("utf-8")))})
            except D.LoiDon as e:
                return self._loi(400, str(e))
            except (ValueError, TypeError, KeyError, RecursionError):
                return self._loi(400, "Dữ liệu gửi lên không đọc được")
        if d == "/api/goi-y":
            try:
                return self._json(D.goi_y_don(json.loads(than.decode("utf-8"))))
            except D.LoiDon as e:
                return self._loi(400, str(e))
            except (ValueError, TypeError, KeyError, RecursionError):
                return self._loi(400, "Dữ liệu gửi lên không đọc được")
        if d == "/api/doc-dxf":
            try:
                vao = json.loads(than.decode("utf-8"))
                return self._json(doc_dxf(base64.b64decode(vao["b64"], validate=True), str(vao.get("don_vi", "tu_dong"))))
            except D.LoiDon as e:
                return self._loi(400, str(e))
            except (ValueError, KeyError, TypeError, RecursionError):
                return self._loi(400, "Dữ liệu gửi lên không đọc được")
        if m := re.fullmatch(r"/api/jobs/([\w-]+)/(?:so-do/(s\d+)/(kiem|luu)|(k\d+|rieng|kho)/cuon|theo-kho)", d):
            if not q.co(m[1]):
                return self._loi(404, "Không có đơn này")
            try:
                vao = json.loads(than.decode("utf-8"))
                if not isinstance(vao, dict):
                    raise ValueError
                if m[2]:
                    return self._json(q.sua_so_do(m[1], m[2], vao.get("doi"), m[3] == "luu"))
                return self._json(q.chia_cuon(m[1], m[4], vao.get("cuon")) if m[4] else q.theo_kho(m[1], vao))
            except D.LoiDon as e:
                return self._loi(400, str(e))
            except (ValueError, RecursionError):
                return self._loi(400, "Dữ liệu gửi lên không đọc được")
        if m := re.fullmatch(r"/api/jobs/([\w-]+)/(huy|xoa)", d):
            return self._json({"ok": True}) if getattr(q, m[2])(m[1]) else self._loi(404, "Không có đơn này hoặc đơn đã xong")
        return self._loi(404, "Không có đường dẫn này")


def tao_may_chu(host: str, cong: int, thu_muc: Path, mat_khau: str = "", luong: int = 0) -> ThreadingHTTPServer:
    """Máy chủ sẵn sàng `serve_forever()`; test dùng cổng 0."""
    lop = type("XuLyCuThe", (XuLy,), {"mat_khau": mat_khau})
    may = type("MayChu", (ThreadingHTTPServer,), {"allow_reuse_address": os.name != "nt", "daemon_threads": True})
    sv = may((host, cong), lop)  # giữ cổng trước: cổng bận thì chưa đụng gì tới các đơn
    try:
        lop.quan_ly = QuanLy(thu_muc, luong)
    except BaseException:
        sv.server_close()
        raise
    return sv


def main() -> None:
    """Dòng lệnh."""
    ap = argparse.ArgumentParser(description="Máy chủ web kế hoạch cắt")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--du-lieu", default=str(Path(__file__).resolve().parent / "runs"), help="nơi lưu các đơn")
    ap.add_argument("--luong", type=int, default=0, help="số luồng cho bộ tính, 0 = mọi nhân")
    ap.add_argument("--mo", action="store_true", help="mở trình duyệt khi máy chủ sẵn sàng")
    a = ap.parse_args()
    mk = os.environ.get("MAT_KHAU_DEMO", "")
    if a.host not in ("127.0.0.1", "localhost", "::1") and not mk:
        print("Cảnh báo: máy khác vào được mà không cần mật khẩu. Đặt biến môi trường MAT_KHAU_DEMO để hỏi mật khẩu.", flush=True)
    try:
        sv = tao_may_chu(a.host, a.port, Path(a.du_lieu), mk, a.luong)
    except DangDung as e:
        if a.mo:  # bấm đúp lần nữa khi công cụ đang chạy: chỉ mở lại trang
            webbrowser.open(f"http://127.0.0.1:{a.port}")
        raise SystemExit(str(e))
    except OSError as e:
        raise SystemExit(f"Không mở được cổng {a.port}: {e.strerror}. Có thể công cụ đang chạy sẵn, thử mở http://{a.host}:{a.port}")
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    print(f"Kế hoạch cắt: http://{a.host}:{a.port}   (Ctrl+C để dừng)", flush=True)
    if a.mo:
        threading.Timer(0.5, webbrowser.open, [f"http://127.0.0.1:{a.port}"]).start()
    try:
        sv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        sv.RequestHandlerClass.quan_ly.tat()


if __name__ == "__main__":
    main()
