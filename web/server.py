"""Web demo solver xếp mảnh rập. Chỉ dùng thư viện chuẩn của Python.

Chạy (từ thư mục repo):  uv run python web/server.py   rồi mở http://127.0.0.1:8765
Tùy chọn: --port 8765 --host 127.0.0.1

API (JSON):
  GET  /api/config                 phiên bản, tham số, cột bảng lịch sử
  GET  /api/inputs                 danh sách đề (mẫu + đã tải lên)
  POST /api/inputs                 {ten, noi_dung}: tải đề mới lên
  GET  /api/inputs/<id>/preview.svg   hình các loại mảnh của đề
  GET  /api/jobs                   lịch sử các lần chạy
  POST /api/jobs                   {version, input, params}: thêm một lần chạy vào hàng đợi
  GET  /api/jobs/<id>              trạng thái, log, kết quả phân tích
  POST /api/jobs/<id>/huy          hủy
  GET  /api/jobs/<id>/output.json  bố trí theo định dạng đề (tải về)
  GET  /api/jobs/<id>/layout.svg   hình xếp thực tế
"""
from __future__ import annotations

import argparse
import base64
import hmac
import json
import mimetypes
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

WEB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(WEB_DIR))
sys.path.insert(1, str(WEB_DIR.parent))

import inputs  # noqa: E402
from analyze import LICH_SU_COT  # noqa: E402
from config import (HOST, MAX_UPLOAD_BYTES, PARAMS, PORT, VERSIONS, VERSIONS_THIEU,  # noqa: E402
                    clamp_params, version_by_id)
from jobs import JobManager, draw_svg  # noqa: E402

STATIC_DIR = WEB_DIR / "static"
MANAGER: JobManager | None = None
MAT_KHAU = ""   # rỗng = không hỏi mật khẩu (chỉ nên dùng khi chạy trên máy mình)
HANG_DOI = 3    # tối đa bấy nhiêu lần chạy đang chờ/chạy cùng lúc; 0 = không giới hạn


def cau_hinh() -> dict[str, Any]:
    """Cấu hình gửi cho giao diện (sinh từ config.py, giao diện không cần biết trước)."""
    return {
        "versions": [{"id": v.id, "ten": v.ten, "mo_ta": v.mo_ta, "args": list(v.args), "luong": v.luong,
                      "gioi_han_goc": v.gioi_han_goc, "so_lieu": v.so_lieu, "tom_tat": v.tom_tat} for v in VERSIONS],
        "params": [{"key": p.key, "ten": p.ten, "mac_dinh": p.mac_dinh, "min": p.min, "max": p.max,
                    "buoc": p.buoc, "don_vi": p.don_vi, "goi_y": p.goi_y} for p in PARAMS],
        "lich_su_cot": [{"key": k, "ten": t} for k, t in LICH_SU_COT],
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "XepManhDemo/1.0"

    def log_message(self, fmt: str, *args: Any) -> None:  # chỉ in lỗi, không in mọi request
        if len(args) > 1 and isinstance(args[1], str) and args[1].startswith(("4", "5")):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    # ---------------------------------------------------------------- trả lời
    def _gui(self, code: int, body: bytes, ctype: str, extra: dict[str, str] | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data: Any, code: int = 200) -> None:
        self._gui(code, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _loi(self, code: int, msg: str) -> None:
        self._json({"loi": msg}, code)

    def _file(self, path: Path, ctype: str | None = None, tai_ve: str | None = None) -> None:
        if not path.is_file():
            return self._loi(404, "không có file")
        extra = {"Content-Disposition": f'attachment; filename="{tai_ve}"'} if tai_ve else None
        ctype = ctype or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if ctype.startswith(("text/", "image/svg", "application/json", "application/javascript")):
            ctype += "; charset=utf-8"
        self._gui(200, path.read_bytes(), ctype, extra)

    def _xac_thuc(self) -> bool:
        """HTTP Basic Auth: tên đăng nhập gì cũng được, chỉ so mật khẩu. Sai thì trả 401 để trình duyệt hỏi lại."""
        if not MAT_KHAU:
            return True
        h = self.headers.get("Authorization", "")
        if h.startswith("Basic "):
            try:
                _, _, mk = base64.b64decode(h[6:]).decode("utf-8").partition(":")
                if hmac.compare_digest(mk.encode("utf-8"), MAT_KHAU.encode("utf-8")):
                    return True
            except (ValueError, UnicodeDecodeError):
                pass
        self._gui(401, "Cần mật khẩu để dùng web demo.".encode("utf-8"), "text/plain; charset=utf-8",
                  {"WWW-Authenticate": 'Basic realm="Demo xep manh rap", charset="UTF-8"'})
        return False

    def _doc_body(self) -> Any:
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_UPLOAD_BYTES:
            raise ValueError(f"dữ liệu quá lớn (> {MAX_UPLOAD_BYTES // 1024 // 1024} MB)")
        return json.loads(self.rfile.read(n).decode("utf-8") or "{}")

    # ---------------------------------------------------------------- GET
    def do_GET(self) -> None:
        if not self._xac_thuc():
            return
        path = unquote(urlparse(self.path).path)
        if path in ("/", "/index.html"):
            return self._file(STATIC_DIR / "index.html", "text/html")
        if path.startswith("/static/"):
            f = (STATIC_DIR / path[len("/static/"):]).resolve()
            if STATIC_DIR.resolve() not in f.parents:
                return self._loi(404, "không có file")
            return self._file(f)
        if path == "/api/config":
            return self._json(cau_hinh())
        if path == "/api/inputs":
            return self._json([inputs.cong_khai(it) for it in inputs.danh_sach()])
        m = re.fullmatch(r"/api/inputs/(.+)/preview\.svg", path)
        if m:
            it = inputs.tim(m.group(1))
            if it is None:
                return self._loi(404, "không có đề này")
            svg = draw_svg.render_pieces(json.loads(it["_path"].read_text(encoding="utf-8")), px_width=900)
            return self._gui(200, svg.encode("utf-8"), "image/svg+xml; charset=utf-8")
        if path == "/api/jobs":
            return self._json(MANAGER.danh_sach())
        m = re.fullmatch(r"/api/jobs/([\w-]+)(?:/(output\.json|layout\.svg))?", path)
        if m:
            job = MANAGER.jobs.get(m.group(1))
            if job is None:
                return self._loi(404, "không có lần chạy này")
            if m.group(2) == "output.json":
                n = job.ket_qua["so_lieu"]["n"] if job.ket_qua else 0
                ten = f"{job.input_ten}_{job.version['id']}_n{n}.json"
                return self._file(job.thu_muc / "output.json", "application/json", tai_ve=ten)
            if m.group(2) == "layout.svg":
                return self._file(job.thu_muc / "layout.svg", "image/svg+xml")
            d = job.chi_tiet()
            d["vi_tri_cho"] = MANAGER.vi_tri_cho(job.id) if job.trang_thai == "cho" else 0
            return self._json(d)
        return self._loi(404, "không có đường dẫn này")

    # ---------------------------------------------------------------- POST
    def do_POST(self) -> None:
        if not self._xac_thuc():
            return
        path = urlparse(self.path).path
        try:
            body = self._doc_body()
        except (ValueError, UnicodeDecodeError) as e:
            return self._loi(400, f"yêu cầu không hợp lệ: {e}")
        if path == "/api/inputs":
            try:
                it = inputs.luu_tai_len(str(body.get("ten", "input.json")), str(body.get("noi_dung", "")))
            except ValueError as e:
                return self._loi(400, str(e))
            return self._json(inputs.cong_khai(it))
        if path == "/api/jobs":
            v = version_by_id(str(body.get("version", "")))
            it = inputs.tim(str(body.get("input", "")))
            if v is None:
                return self._loi(400, "phiên bản không tồn tại")
            if it is None:
                return self._loi(400, "đề không tồn tại")
            if HANG_DOI > 0 and MANAGER.so_dang_cho() >= HANG_DOI:
                return self._loi(429, f"hàng đợi đang đầy ({HANG_DOI} lần chạy), đợi một lần chạy xong rồi thử lại")
            job = MANAGER.tao(v, clamp_params(body.get("params") or {}), it)
            return self._json(job.chi_tiet())
        m = re.fullmatch(r"/api/jobs/([\w-]+)/huy", path)
        if m:
            return self._json({"ok": MANAGER.huy(m.group(1))})
        return self._loi(404, "không có đường dẫn này")


def main() -> None:
    global MANAGER, MAT_KHAU, HANG_DOI
    ap = argparse.ArgumentParser(description="Web demo solver xếp mảnh rập")
    ap.add_argument("--host", default=HOST)
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--mat-khau", default=os.environ.get("MAT_KHAU_DEMO", ""),
                    help="hỏi mật khẩu này trước khi cho dùng (mặc định lấy từ biến môi trường MAT_KHAU_DEMO; "
                         "nên dùng biến môi trường để mật khẩu không hiện trong danh sách tiến trình)")
    ap.add_argument("--hang-doi", type=int, default=HANG_DOI,
                    help="tối đa bấy nhiêu lần chạy đang chờ/chạy cùng lúc (0 = không giới hạn)")
    a = ap.parse_args()
    MAT_KHAU, HANG_DOI = a.mat_khau, max(0, a.hang_doi)
    MANAGER = JobManager()
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    print(f"Web demo: http://{a.host}:{a.port}  (Ctrl+C để dừng)", flush=True)
    print(f"  mật khẩu: {'BẬT' if MAT_KHAU else 'tắt'} · hàng đợi tối đa: {HANG_DOI or 'không giới hạn'}", flush=True)
    for v in VERSIONS_THIEU:
        print(f"  Ẩn phiên bản “{v.ten}”: không thấy {v.repo / v.lenh[-1]} (xem web/README.md, mục Phiên bản)",
              flush=True)
    if not MAT_KHAU and a.host not in ("127.0.0.1", "localhost", "::1"):
        print("  Cảnh báo: đang mở cho máy khác truy cập mà không có mật khẩu (thêm MAT_KHAU_DEMO=...)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
