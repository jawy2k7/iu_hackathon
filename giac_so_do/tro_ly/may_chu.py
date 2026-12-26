"""Web demo kèm trợ lý AI. Bọc ngoài `web.app`, không sửa file nào của web.

Chạy (trong giac_so_do/, cần máy chủ mô hình ở TRO_LY_URL):
    uv run python -m tro_ly.may_chu --port 8765
Mở ra ngoài thì đặt MAT_KHAU_DEMO để hỏi mật khẩu trước khi vào.
"""
from __future__ import annotations

import argparse
import base64
import dataclasses
import hashlib
import hmac
import http.client
import os
import pickle
import re
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections import OrderedDict
from http import HTTPStatus
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from web import app as web_app

from . import bao_gia, cho_xuong, dien_ho, khung, so_lieu

THU_MUC = Path(__file__).resolve().parent
_JS, _CSS, _HTML = "application/javascript; charset=utf-8", "text/css; charset=utf-8", "text/html; charset=utf-8"
TINH = {"/tro-ly/tro_ly.js": _JS, "/tro-ly/tro_ly.css": _CSS, "/tro-ly/ban_le_chung.js": _JS, "/tro-ly/ban_le.js": _JS, "/tro-ly/xuong.js": _JS, "/tro-ly/ban_le.css": _CSS}
TRANG = {"/": "bat_dau.html", "/bao-gia": "ban_le.html", "/xuong": "xuong.html"}  # trang hỏi vai trò, trang cho người bán hàng nhỏ và cho xưởng
BAN_LE = {"/api/ban-le/nhan-rap": bao_gia.nhan_rap, "/api/ban-le/tinh-vai": bao_gia.tinh_vai, "/api/ban-le/tinh-tien": bao_gia.tinh_tien,
          "/api/ban-le/gui": cho_xuong.gui, "/api/ban-le/cua-toi": cho_xuong.cua_toi, "/api/ban-le/chon": cho_xuong.chon, "/api/ban-le/xoa": cho_xuong.xoa,
          "/api/xuong/tra-loi": cho_xuong.tra_loi, "/api/xuong/lien-he": cho_xuong.lien_he}
CHEN = b'<link rel="stylesheet" href="/tro-ly/tro_ly.css" />\n<script src="/tro-ly/tro_ly.js" defer%s></script>\n</body>'
# Các lượt tính lâu của web. Đường dẫn tạm ngắt mọi yêu cầu quá 100 giây, nên ở bản demo trang gửi việc rồi hỏi lại định kỳ
VIEC_LAU = {"/api/plan", "/api/pareto", "/api/precosting", "/api/pin-renest", "/api/optimize-marker", "/api/plan/multi-roll", "/api/plan/multi-fabric", "/api/shadow-compare"}
DUONG_TAM = THU_MUC.parents[2] / "cf.log"  # may_gpu.sh tạo khi mở đường dẫn tạm của cloudflared
MOI_PHUT = 12  # số câu mỗi phút của một cửa sổ


class XuLy(web_app.GiacRequestHandler):
    """Thêm khung chat vào trang chính và API `/api/tro-ly`; mọi đường dẫn khác giữ nguyên của web."""

    server: "MayChu"

    def _duoc_vao(self) -> bool:
        mk = self.server.mat_khau
        if not mk:
            return True
        ma = self.headers.get("Authorization", "")
        try:
            dung = ma.startswith("Basic ") and hmac.compare_digest(base64.b64decode(ma[6:]).split(b":", 1)[-1], mk.encode())
        except ValueError:
            dung = False
        if "Cf-Ray" in self.headers and "urllib" not in self.headers.get("User-Agent", ""):  # người mở qua đường dẫn tạm, không phải máy tự kiểm
            self.server.khach(self.command, urlsplit(self.path).path, dung)
        if not dung:
            self.close_connection = True
            self._gui_bytes(HTTPStatus.UNAUTHORIZED, "Cần mật khẩu".encode(), "text/plain; charset=utf-8", {"WWW-Authenticate": 'Basic realm="demo"'})
        return dung

    def do_GET(self) -> None:
        if not self._duoc_vao():
            return
        d = urlsplit(self.path).path
        if d in ("/ke-hoach", "/index.html"):  # trang chính của web, cho người làm rập
            self._gui_bytes(HTTPStatus.OK, (web_app.STATIC_DIR / "index.html").read_bytes().replace(b"</body>", CHEN % ((b" data-nhat-ky" if self.server.nhat_ky else b"") + (b" data-duong-tam" if DUONG_TAM.exists() else b""))), "text/html; charset=utf-8")
        elif d == "/api/tro-ly/ranh":  # bộ câu tự hỏi xem có ai đang dùng không để nhường
            self._gui_json(HTTPStatus.OK, {"giay": time.monotonic() - self.server.khach_luc})
        elif d.startswith("/api/tro-ly/viec/"):
            v = self.server.viec.get(d.rsplit("/", 1)[1])
            self._gui_json(HTTPStatus.OK, {"mat": True} if v is None else {"xong": v["xong"], "ma": v.get("ma"), "than": v.get("than")})
        elif d in TINH:
            self._gui_bytes(HTTPStatus.OK, (THU_MUC / d.rsplit("/", 1)[1]).read_bytes(), TINH[d])
        elif d in TRANG:
            self._gui_bytes(HTTPStatus.OK, (THU_MUC / TRANG[d]).read_bytes(), _HTML)
        elif d == "/api/ban-le/danh-muc":
            self._gui_json(HTTPStatus.OK, {"rap": bao_gia.rap_co_san(), "vai": bao_gia.loai_vai(), "ai": khung.dang_chay()})
        elif d == "/api/xuong/danh-sach":
            self._gui_json(HTTPStatus.OK, {"yeu_cau": cho_xuong.danh_sach()})
        elif d.startswith("/api/xuong/de/"):
            try:
                self._gui_json(HTTPStatus.OK, cho_xuong.file_de(d.rsplit("/", 1)[1]))
            except web_app.LoiYeuCau as e:
                self._gui_json(HTTPStatus.NOT_FOUND, {"loi": e.thong_bao})
        else:
            super().do_GET()

    def do_POST(self) -> None:
        if not self._duoc_vao():
            return
        d = urlsplit(self.path).path
        lam = {"/api/tro-ly": self._tro_ly, "/api/tro-ly/viec": self._nhan_viec, "/api/ban-le/dien-ho": self._dien_ho, **BAN_LE}.get(d)
        if lam is None:
            super().do_POST()
            return
        try:
            self._gui_json(HTTPStatus.OK, lam(self._doc_json()))
        except web_app.LoiYeuCau as e:
            self._gui_json(e.status, {"loi": e.thong_bao})
        except Exception as e:  # không đưa chi tiết lỗi ra trang
            sys.stderr.write(f"trợ lý lỗi: {e!r}\n")
            self._gui_json(HTTPStatus.BAD_GATEWAY, {"loi": "Máy chủ gặp lỗi khi xử lý, bạn thử lại sau." if d in BAN_LE else "Trợ lý đang bận hoặc chưa sẵn sàng. Phần còn lại của trang vẫn dùng bình thường, bạn thử hỏi lại sau."})

    def _nhan_viec(self, d: dict[str, Any]) -> dict[str, Any]:
        """Nhận một lượt tính lâu, trả mã việc ngay; kết quả lấy ở GET /api/tro-ly/viec/<mã>."""
        duong, than = d.get("duong"), d.get("than")
        if duong not in VIEC_LAU or not isinstance(than, str):
            raise web_app.LoiYeuCau("Yêu cầu không hợp lệ")
        return {"viec": self.server.chay_viec(duong, than)}

    @staticmethod
    def _kiem_cau(cau: Any, cua_so: Any) -> None:
        if not isinstance(cau, str) or not cau.strip():
            raise web_app.LoiYeuCau("Bạn chưa nhập câu hỏi")
        if len(cau) > khung.HOI_DAI_NHAT:
            raise web_app.LoiYeuCau(f"Câu hỏi dài quá {khung.HOI_DAI_NHAT} ký tự, bạn hỏi ngắn lại giúp")
        if not isinstance(cua_so, str) or not 16 <= len(cua_so) <= 64:
            raise web_app.LoiYeuCau("Yêu cầu không hợp lệ")

    def _dien_ho(self, d: dict[str, Any]) -> dict[str, Any]:
        """Đổi một câu nói thành đề nghị điền biểu mẫu báo giá. Không đổi gì cho tới khi người dùng đồng ý trên trang."""
        self._kiem_cau(d.get("cau"), d.get("cua_so"))
        self.server.lay_hoi_thoai(d["cua_so"])  # chỉ để giới hạn số câu mỗi phút
        t = time.monotonic()
        kq = dien_ho.de_nghi(d["cau"].strip(), d.get("dang_co"), d.get("luot"), d.get("ket_qua"))
        self.server.ghi(f"điền hộ {time.monotonic() - t:.1f} s | {d['cau'].strip()!r} => {kq!r}")
        return kq

    def _tro_ly(self, d: dict[str, Any]) -> dict[str, Any]:
        hoi, cua_so, cac_ma = d.get("hoi"), d.get("cua_so"), d.get("phien", [])
        self._kiem_cau(hoi, cua_so)
        if not isinstance(cac_ma, list) or not all(isinstance(m, str) for m in cac_ma):
            raise web_app.LoiYeuCau("Yêu cầu không hợp lệ")
        ht, khoa = self.server.lay_hoi_thoai(cua_so)
        ds = [p for m in cac_ma[-5:] if (p := self.server.kho_phien.lay(m)) is not None]
        t = time.monotonic()
        with khoa:  # một cửa sổ hỏi lần lượt để giữ đúng mạch
            kq = khung.tra_loi(hoi.strip(), ds, ht, khung.goi_mo_hinh, mat_phien=bool(cac_ma) and not ds)
        kq["giay"] = round(time.monotonic() - t, 1)
        kq["so_lieu_goc"] = _so_goc(ds[-1]) if ds else []
        self.server.ghi(f"{kq['giay']} s, sửa {kq['so_lan_sua']}, dự phòng {kq['du_phong']} | {hoi.strip()!r} => {kq['tra_loi']!r}")
        return kq


def _so_goc(phien: Any) -> list[list[str]]:
    """Vài số chính lấy thẳng từ bộ tính, hiện cạnh câu trả lời để người dùng tự đối chiếu."""
    vn = lambda x, le: f"{x:,.{le}f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    k = so_lieu.tom_tat(phien)["ket_qua"]
    return [["Tổng vải", f"{vn(k['tong_vai_m'], 2)} m"], ["Định mức", f"{vn(k['dinh_muc_m_moi_san_pham'], 3)} m/sản phẩm"], ["Hiệu suất trung bình", f"{vn(k['hieu_suat_trung_binh_pct'], 2)}%"],
            ["Số sơ đồ", str(k["so_so_do_khac_nhau"])], ["Số bàn trải", str(k["tong_so_ban_trai"])], ["Kiểm định", k["kiem_dinh"]]]


class MayChu(web_app.GiacHTTPServer):
    def __init__(self, dia_chi: tuple[str, int], mat_khau: str = "", nhat_ky: bool = False) -> None:
        self.mat_khau, self.nhat_ky, self.khach_luc = mat_khau, nhat_ky, float("-inf")
        self._ht: OrderedDict[str, tuple[khung.HoiThoai, threading.Lock, list[float]]] = OrderedDict()
        self._khoa = threading.Lock()
        self.viec: OrderedDict[str, dict[str, Any]] = OrderedDict()
        super().__init__(dia_chi, XuLy, quiet=True)

    def khach(self, cach: str, duong: str, vao_duoc: bool) -> None:
        """Ghi lại lượt mở trang và lượt hỏi (không ghi địa chỉ người dùng) để biết yêu cầu có tới máy chủ không."""
        if duong in ("/api/tro-ly", "/api/ban-le/dien-ho") and vao_duoc:
            self.khach_luc = time.monotonic()
        if self.nhat_ky and (duong in ("/", "/ke-hoach", "/bao-gia", "/xuong", "/api/tro-ly", "/api/tro-ly/viec") or (cach == "POST" and duong.startswith("/api/"))):
            print("KHACH", time.strftime("%T"), cach, duong, "" if vao_duoc else "CHƯA QUA MẬT KHẨU", flush=True)

    def chay_viec(self, duong: str, than: str) -> str:
        """Chạy một yêu cầu của web ở luồng riêng bằng cách tự gọi chính mình; giữ 50 việc gần nhất."""
        ma, v = uuid.uuid4().hex, {"xong": False}

        def lam() -> None:
            c = http.client.HTTPConnection("127.0.0.1", self.server_address[1], timeout=1800)
            try:
                c.request("POST", duong, than.encode(), {"Content-Type": "application/json", "Authorization": "Basic " + base64.b64encode(f"demo:{self.mat_khau}".encode()).decode()})
                r = c.getresponse()
                v.update(ma=r.status, than=r.read().decode())
            except (OSError, http.client.HTTPException):
                v.update(ma=500, than='{"loi": "Lượt tính bị ngắt giữa chừng, bạn chạy lại giúp"}')
            finally:
                c.close()
                v["xong"] = True
        with self._khoa:
            self.viec[ma] = v
            while len(self.viec) > 50:
                self.viec.popitem(last=False)
        threading.Thread(target=lam, daemon=True).start()
        return ma

    def cat_phien(self, tep: Path) -> None:
        """Ghi các kết quả đang mở ra đĩa khi tắt, để mở lại web không làm mất đơn người dùng đang xem."""
        ds = [{f.name: getattr(p, f.name) for f in dataclasses.fields(p) if f.name != "lock"} for p in self.kho_phien._du_lieu.values()]
        tep.write_bytes(pickle.dumps(ds))

    def nap_phien(self, tep: Path) -> None:
        if tep.exists():
            for d in pickle.loads(tep.read_bytes()):  # tệp do chính `cat_phien` ghi trên máy này
                self.kho_phien.luu(web_app.PhienLamViec(**d))
            print(f"giữ lại {len(self.kho_phien._du_lieu)} kết quả từ lần mở trước", flush=True)
            tep.unlink()

    def lay_hoi_thoai(self, ma: str) -> tuple[khung.HoiThoai, threading.Lock]:
        """Hội thoại của một cửa sổ (giữ 200 cái gần nhất), kèm giới hạn số câu mỗi phút."""
        with self._khoa:
            ht, khoa, luc = self._ht.setdefault(ma, (khung.HoiThoai(), threading.Lock(), []))
            self._ht.move_to_end(ma)
            while len(self._ht) > 200:
                self._ht.popitem(last=False)
            now = time.monotonic()
            luc[:] = [x for x in luc if now - x < 60]
            if len(luc) >= MOI_PHUT:
                raise web_app.LoiYeuCau("Bạn hỏi hơi nhanh, chờ một chút rồi hỏi tiếp nhé", HTTPStatus.TOO_MANY_REQUESTS)
            luc.append(now)
            return ht, khoa

    def ghi(self, dong: str) -> None:
        if self.nhat_ky:
            for i in range(0, len(dong), 160):  # nhật ký máy thuê cắt dòng dài
                print("HOI" if i == 0 else "  +", dong[i:i + 160], flush=True)


def lay_web_moi(kho: Path, nhanh: str = "ck/ghep-web-loi-ai") -> bool:
    """Bản demo trên máy thuê: lấy phần web mới nhất của đội. Trả về True nếu có đổi, khi đó phải khởi động lại để nạp mã mới."""
    git = lambda *a: subprocess.run(["git", "-C", str(kho), *a], capture_output=True, text=True, timeout=60)  # noqa: E731
    if git("fetch", "-q", "--depth", "1", "origin", nhanh).returncode:
        return False
    if not git("diff", "--name-only", "FETCH_HEAD", "--", "giac_so_do/web", "giac_so_do/giac").stdout.strip():
        return False
    ma = git("rev-parse", "--short", "FETCH_HEAD").stdout.strip()
    ok = git("checkout", "-q", "FETCH_HEAD", "--", "giac_so_do/web", "giac_so_do/giac").returncode == 0
    print(f"WEB MOI {ma}: {'đã lấy' if ok else 'lấy hỏng'}", flush=True)
    return ok


def giu_duong_dan(tep: Path, cong: int) -> None:
    """Cứ hai phút kiểm đường dẫn tạm một lần; hỏng thì mở đường dẫn mới (địa chỉ sẽ đổi) và in ra."""
    while True:
        if not kiem_duong_dan(tep):
            print("DUONG DAN: mở đường dẫn mới", flush=True)
            with tep.open("w") as f:
                subprocess.Popen([str(tep.with_name("cloudflared")), "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{cong}"], stdout=f, stderr=f, start_new_session=True)
            time.sleep(8)
            continue
        time.sleep(120)


_DA_IN: set[str] = set()


def kiem_duong_dan(tep: Path) -> bool:
    """Chờ tới khi đường dẫn tạm của cloudflared (ghi trong `tep`) vào được từ ngoài, rồi in ra. Web có mật khẩu nên 401 là đạt."""
    loi = "chưa có địa chỉ"
    for _ in range(24):
        if m := re.search(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", tep.read_text()):
            try:
                urllib.request.urlopen(m[0], timeout=10)
                loi = "vào được mà không hỏi mật khẩu"
            except urllib.error.HTTPError as e:
                if e.code == 401:
                    if m[0] not in _DA_IN:
                        _DA_IN.add(m[0])
                        print("DUONG DAN CHAY TOT:", m[0], flush=True)
                    return True
                loi = f"HTTP {e.code}"
            except OSError as e:
                loi = str(e)[:200]
        time.sleep(5)
    print("DUONG DAN HONG:", loi, *(x[:300] for x in tep.read_text().splitlines()[-4:]), sep="\n  ", flush=True)
    return False


def main() -> int:
    ap = argparse.ArgumentParser(description="Web demo kèm trợ lý AI hỏi đáp")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--nhat-ky", action="store_true", help="in câu hỏi và câu trả lời ra màn hình, chỉ dùng khi thử")
    a = ap.parse_args()
    mk = os.environ.get("MAT_KHAU_DEMO", "")
    if a.host not in ("127.0.0.1", "localhost") and not mk:
        ap.error("mở ra ngoài thì phải đặt MAT_KHAU_DEMO")
    if DUONG_TAM.exists() and "DA_LAY_WEB" not in os.environ:
        os.environ["DA_LAY_WEB"] = "1"
        if lay_web_moi(THU_MUC.parents[1]):
            os.execv(sys.executable, [sys.executable, "-u", "-m", "tro_ly.may_chu", *sys.argv[1:]])
    s = MayChu((a.host, a.port), mk, a.nhat_ky)
    print(f"Web kèm trợ lý: http://{a.host}:{s.server_address[1]}  (mô hình: {khung.DIA_CHI})", flush=True)
    phien_cu = THU_MUC.parents[2] / "phien.pkl"
    s.nap_phien(phien_cu)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # để chạy phần cất phiên bên dưới
    if DUONG_TAM.exists():
        threading.Thread(target=giu_duong_dan, args=(DUONG_TAM, s.server_address[1]), daemon=True).start()
        # Tự hỏi chiếm mô hình vài phút, nên chỉ chạy khi phần trả lời đã đổi, không chạy khi chỉ thêm số đo hay đổi giao diện
        ma, da_hoi = hashlib.sha256(b"".join((THU_MUC / t).read_bytes() for t in ("khung.py", "kien_thuc.py", "so_lieu.py", "tinh_nang.py", "tu_hoi.py"))).hexdigest(), DUONG_TAM.with_name("da_tu_hoi.txt")
        if not da_hoi.exists() or da_hoi.read_text() != ma:
            da_hoi.write_text(ma)
            subprocess.Popen([sys.executable, "-u", "-m", "tro_ly.tu_hoi", f"http://127.0.0.1:{s.server_address[1]}"])
        thu, ban = DUONG_TAM.with_name("da_thu_ra_lenh.txt"), hashlib.sha256(b"".join((THU_MUC / x).read_bytes() for x in ("thu_ra_lenh.py", "dien_ho.py"))).hexdigest()
        if not thu.exists() or thu.read_text() != ban:
            thu.write_text(ban)
            subprocess.run(["pkill", "-f", "tro_ly.thu_ra_lenh"])  # bài thử của bản trước còn chạy thì bỏ
            subprocess.Popen([sys.executable, "-u", "-m", "tro_ly.thu_ra_lenh", f"http://127.0.0.1:{s.server_address[1]}"])
        if "DO_WEB" in os.environ and not (do := DUONG_TAM.with_name("do_web.csv")).exists():  # đo chất lượng xếp: chiếm nhiều nhân, chỉ bật khi không có ai dùng thử
            subprocess.Popen([sys.executable, "-u", "-m", "tro_ly.do_web", "--ra", str(do), "--song-song", "3"])
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if DUONG_TAM.exists():  # chỉ bản demo trên máy thuê mới tự cập nhật và cần giữ phiên
            s.cat_phien(phien_cu)
        os._exit(0)  # không chờ các lượt đang tính dở


if __name__ == "__main__":
    sys.exit(main())
