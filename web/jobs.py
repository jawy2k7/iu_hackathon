"""Hàng đợi chạy solver: mỗi lần chạy một thư mục web/runs/<id>/, chạy lần lượt từng job.

Chạy lần lượt (không song song) để các phiên bản đa luồng không tranh CPU với nhau, số liệu so sánh mới công bằng.
Thư mục một lần chạy: input.json (đề gốc), solve_input.json (đề đã phình, chỉ khi khe > 1), solver_output.json,
output.json (bố trí cuối theo định dạng đề), layout.svg, log.txt, job.json (tham số + kết quả phân tích).
"""
from __future__ import annotations

import importlib.util
import json
import os
import queue
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from analyze import phan_tich
from config import PARAMS, REPO_MIHU, ROOT, RUNS_DIR, Version
from khe import doi_nguoc, phinh_de

QUA_GIO_THEM = 90.0  # quá thời gian đặt + chừng này giây thì dừng solver
LOG_MAX = 3000       # số dòng log giữ trong bộ nhớ


def _nap_draw_svg():
    """Nạp scripts/draw_svg.py của repo (vẽ sơ đồ cắt, tô đỏ mảnh lỗi)."""
    spec = importlib.util.spec_from_file_location("draw_svg", ROOT / "scripts" / "draw_svg.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


draw_svg = _nap_draw_svg()

# Đường dẫn trên máy chủ bị thay bằng nhãn ngắn trước khi gửi cho trình duyệt (log.txt trên đĩa vẫn giữ nguyên).
_TMP = tempfile.gettempdir()
_AN = sorted({(str(RUNS_DIR), "<runs>"), (str(ROOT), "<repo>"), (str(REPO_MIHU), "<repo-mihu>"),
              (str(ROOT.parent), "<thu-muc-du-an>"),
              ("/private" + _TMP, "<tmp>"), (_TMP, "<tmp>"), (str(Path.home()), "~")},
             key=lambda kv: -len(kv[0]))


def an_duong_dan(s: str | None) -> str | None:
    """Ẩn đường dẫn trên máy chủ (thư mục nhà, repo, thư mục tạm) trong một dòng log hoặc thông báo lỗi."""
    if not s:
        return s
    for goc, nhan in _AN:
        s = s.replace(goc, nhan)
    return s


def phien_ban_dict(v: Version) -> dict[str, Any]:
    """Version -> dict gửi được qua JSON (lưu kèm job, phòng khi config đổi sau này)."""
    d = asdict(v)
    d["repo"] = str(v.repo)
    return d


@dataclass
class Job:
    id: str
    version: dict[str, Any]
    params: dict[str, float]
    input_id: str
    input_ten: str
    input_path: str
    trang_thai: str = "cho"          # cho | chay | xong | loi | huy
    tao_luc: float = field(default_factory=time.time)
    bat_dau: float | None = None
    ket_thuc: float | None = None
    loi: str | None = None
    ket_qua: dict[str, Any] | None = None
    log: list[str] = field(default_factory=list)

    @property
    def thu_muc(self) -> Path:
        return RUNS_DIR / self.id

    def tom_tat(self) -> dict[str, Any]:
        """Dữ liệu cho một dòng bảng lịch sử."""
        t = dict(self.ket_qua["tom_tat"]) if self.ket_qua else {}
        t.update({"luc": time.strftime("%H:%M:%S %d/%m", time.localtime(self.tao_luc)),
                  "phien_ban": self.version.get("ten", ""), "de": self.input_ten,
                  "time": f"{self.params.get('time', 0):g} s", "khe": f"{self.params.get('khe', 1):g} mm"})
        return {"id": self.id, "trang_thai": self.trang_thai, "loi": an_duong_dan(self.loi), "cot": t}

    def chi_tiet(self, log_tail: int = 400) -> dict[str, Any]:
        """Toàn bộ thông tin một job cho giao diện (đã ẩn đường dẫn trên máy chủ)."""
        now = time.time()
        version = {k: v for k, v in self.version.items() if k != "repo"}
        return {"id": self.id, "trang_thai": self.trang_thai, "loi": an_duong_dan(self.loi), "version": version,
                "params": self.params, "input_id": self.input_id, "input_ten": self.input_ten,
                "tao_luc": self.tao_luc, "bat_dau": self.bat_dau, "ket_thuc": self.ket_thuc,
                "da_chay": ((self.ket_thuc or now) - self.bat_dau) if self.bat_dau else 0.0,
                "ket_qua": self.ket_qua, "log": [an_duong_dan(s) for s in self.log[-log_tail:]],
                "tom_tat": self.tom_tat()}

    def luu(self) -> None:
        """Ghi job.json (không kèm log; log nằm ở log.txt)."""
        d = {k: v for k, v in asdict(self).items() if k != "log"}
        (self.thu_muc / "job.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


class JobManager:
    """Giữ mọi job (cả lịch sử trên đĩa) và một luồng nền chạy lần lượt."""

    def __init__(self) -> None:
        self.jobs: dict[str, Job] = {}
        self.q: queue.Queue[str] = queue.Queue()
        self.proc: subprocess.Popen | None = None
        self.lock = threading.Lock()
        self._nap_lich_su()
        threading.Thread(target=self._worker, daemon=True).start()

    # ---------------------------------------------------------------- lịch sử
    def _nap_lich_su(self) -> None:
        if not RUNS_DIR.is_dir():
            return
        for f in sorted(RUNS_DIR.glob("*/job.json")):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
                job = Job(**d)
                if job.trang_thai in ("cho", "chay"):  # server tắt giữa chừng
                    job.trang_thai, job.loi = "loi", "server dừng khi đang chạy"
                log_f = f.parent / "log.txt"
                job.log = log_f.read_text(encoding="utf-8").splitlines()[-LOG_MAX:] if log_f.exists() else []
                self.jobs[job.id] = job
            except Exception:
                continue

    def danh_sach(self) -> list[dict[str, Any]]:
        """Lịch sử, mới nhất trước."""
        return [j.tom_tat() for j in sorted(self.jobs.values(), key=lambda j: j.tao_luc, reverse=True)]

    # ---------------------------------------------------------------- tạo / hủy
    def tao(self, version: Version, params: dict[str, float], input_item: dict[str, Any]) -> Job:
        jid = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
        job = Job(id=jid, version=phien_ban_dict(version), params=params, input_id=input_item["id"],
                  input_ten=input_item["ten"], input_path=str(input_item["_path"]))
        job.thu_muc.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(input_item["_path"], job.thu_muc / "input.json")
        job.luu()
        with self.lock:
            self.jobs[jid] = job
        self.q.put(jid)
        return job

    def so_dang_cho(self) -> int:
        """Số lần chạy đang chờ hoặc đang chạy."""
        return sum(1 for j in self.jobs.values() if j.trang_thai in ("cho", "chay"))

    def vi_tri_cho(self, jid: str) -> int:
        """Số job đang chờ trước job này (0 = chạy kế tiếp)."""
        cho = sorted((j for j in self.jobs.values() if j.trang_thai == "cho"), key=lambda j: j.tao_luc)
        return next((i for i, j in enumerate(cho) if j.id == jid), 0)

    def huy(self, jid: str) -> bool:
        job = self.jobs.get(jid)
        if job is None or job.trang_thai not in ("cho", "chay"):
            return False
        if job.trang_thai == "cho":
            job.trang_thai, job.loi = "huy", "đã hủy trước khi chạy"
            job.luu()
            return True
        job.loi = "đã hủy"
        self._dung_tien_trinh()
        return True

    def _dung_tien_trinh(self) -> None:
        p = self.proc
        if p is None or p.poll() is not None:
            return
        try:
            os.killpg(p.pid, signal.SIGTERM)  # cả tiến trình con (bin/nest, tiến trình Python phụ)
            p.wait(timeout=3)
        except Exception:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except Exception:
                pass

    # ---------------------------------------------------------------- chạy
    def _worker(self) -> None:
        while True:
            jid = self.q.get()
            job = self.jobs.get(jid)
            if job is None or job.trang_thai != "cho":
                continue
            try:
                self._chay(job)
            except Exception as e:  # lỗi bất ngờ: báo lên giao diện, không làm chết luồng nền
                job.trang_thai, job.loi = "loi", f"{type(e).__name__}: {e}"
            finally:
                job.ket_thuc = job.ket_thuc or time.time()
                job.luu()
                (job.thu_muc / "log.txt").write_text("\n".join(job.log), encoding="utf-8")

    def _ghi_log(self, job: Job, line: str) -> None:
        job.log.append(line.rstrip("\n"))
        if len(job.log) > LOG_MAX:
            del job.log[: len(job.log) - LOG_MAX]

    def _chay(self, job: Job) -> None:
        d_job = job.thu_muc
        v = job.version
        inp = json.loads((d_job / "input.json").read_text(encoding="utf-8"))
        khe = float(job.params.get("khe", 1.0))
        d = (khe - 1.0) / 2.0
        solve_in = d_job / "input.json"
        inp_phinh = None
        if d > 1e-9:
            inp_phinh = phinh_de(inp, d)
            solve_in = d_job / "solve_input.json"
            solve_in.write_text(json.dumps(inp_phinh), encoding="utf-8")
            self._ghi_log(job, f"[web] khe {khe:g} mm: phình mỗi mảnh {d:g} mm, tấm vải {inp_phinh['L']:g} × "
                               f"{inp_phinh['W']:g} mm, rồi đổi ngược về mảnh gốc")
        solver_out = d_job / "solver_output.json"
        cmd = [*v["lenh"], str(solve_in), str(solver_out), *v["args"]]
        for p in PARAMS:
            if p.cli is not None and p.key in job.params:
                cmd += p.cli(job.params[p.key])
        cmd += v.get("co_log", ["--verbose"])  # job lưu trước khi có trường co_log: mặc định --verbose
        self._ghi_log(job, "[web] " + " ".join(cmd))

        env = {k: val for k, val in os.environ.items() if k != "VIRTUAL_ENV"}
        job.trang_thai, job.bat_dau = "chay", time.time()
        job.luu()
        han = float(job.params.get("time", 115)) + QUA_GIO_THEM
        self.proc = subprocess.Popen(cmd, cwd=v["repo"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     text=True, bufsize=1, env=env, start_new_session=True)
        hen_gio = threading.Timer(han, self._dung_tien_trinh)
        hen_gio.start()
        try:
            for line in self.proc.stdout:
                self._ghi_log(job, line)
            rc = self.proc.wait()
        finally:
            hen_gio.cancel()
            self.proc = None
        t_thuc = time.time() - job.bat_dau
        if job.loi == "đã hủy":
            job.trang_thai = "huy"
            return
        if rc != 0 or not solver_out.exists():
            job.trang_thai = "loi"
            job.loi = (f"solver dừng sau {han:.0f} s (quá giờ)" if t_thuc >= han - 1
                       else f"solver thoát với mã {rc}, xem log")
            return

        out = json.loads(solver_out.read_text(encoding="utf-8"))
        if inp_phinh is not None:
            out = doi_nguoc(inp, inp_phinh, out, d)
        (d_job / "output.json").write_text(json.dumps(out), encoding="utf-8")
        self._ghi_log(job, "[web] đang kiểm tra và phân tích ...")
        ket_qua, rep = phan_tich(inp, out, khe, v, float(job.params.get("time", 0)), t_thuc,
                                 "\n".join(job.log), job.input_ten)
        svg = draw_svg.render_layout(inp, out, rep, labels=False, px_width=1800)
        (d_job / "layout.svg").write_text(svg, encoding="utf-8")
        job.ket_qua = ket_qua
        job.ket_thuc = time.time()
        job.trang_thai = "xong"
        self._ghi_log(job, f"[web] xong: {ket_qua['so_lieu']['n']} bộ, "
                           f"{'hợp lệ' if rep['valid'] else str(len(rep['errors'])) + ' lỗi'} ở khe {khe:g} mm")
