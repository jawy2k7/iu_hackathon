"""Điều phối ghép song song solver C++ (solver_cpp/bin/nest) và solver Python (BLF + M6 + GLS bản sửa).

Thiết kế (chế độ mặc định --cpp ghep):
- Trên máy N >= 2 nhân: chạy song song (N - 1) luồng C++ (ghép khối tuần hoàn + cặp keyhole + GLS kiểu sparrow)
  và 1 tiến trình Python (BLF toàn tấm + M6 + GLS bản sửa), cùng ràng buộc góc (--goc-mbr duoi8/duoi5/tatca).
- Trên máy 1 nhân: chia thời gian (70 % đầu cho C++ 1 luồng; nếu chưa đạt cận trên thì 30 % sau cho Python với
  sàn mục tiêu = kết quả C++).
- Dừng sớm hai chiều: bên nào đạt cận trên đã chứng minh (proven_ub) trước thì dừng ngay bên còn lại để tối ưu
  tiêu chí phụ thời gian chạy. Nếu thiếu trình biên dịch / binary C++ hoặc C++ gặp lỗi, tự động lùi về Python.
- Mọi đầu ra (cả C++ và Python) đều lọc qua src/verifier.py độc lập ở SAFE_GAP = 1,0005 mm.
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import signal
import subprocess
import tempfile
import time
from typing import Any, Callable

from src.song_song import so_nhan
from src.timer import Deadline

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CPP_DIR = os.path.join(ROOT, "solver_cpp")
HAN_BUILD = 40.0  # tổng số giây tối đa cho việc tự biên dịch: giờ này trừ thẳng vào 2 phút của đề đang giải


def _can_rebuild(bin_path: str) -> bool:
    """True nếu chưa có binary hoặc mã nguồn C++ mới hơn binary."""
    if not (os.path.isfile(bin_path) and os.access(bin_path, os.X_OK)):
        return True
    try:
        bm = os.path.getmtime(bin_path)
        srcs = glob.glob(os.path.join(CPP_DIR, "src", "*.cpp")) + glob.glob(os.path.join(CPP_DIR, "src", "*.hpp"))
        return any(os.path.getmtime(p) > bm for p in srcs)
    except OSError:
        return False


def _lock_build(build_fn: Callable[[], str | None]) -> str | None:
    """Khóa file khi biên dịch để nhiều tiến trình benchmark (--jobs) không biên dịch đè nhau."""
    lock_path = os.path.join(tempfile.gettempdir(), "iu_hackathon_nest_build.lock")
    try:
        import fcntl
        with open(lock_path, "w") as lf:
            fcntl.flock(lf, fcntl.LOCK_EX)
            return build_fn()
    except ImportError:
        return build_fn()
    except OSError:
        return build_fn()


def _chay_build(build_sh: str, dst: str, giay: float) -> bool:
    """Chạy build.sh ghi ra dst trong tối đa `giay` giây. Quá giờ thì dừng cả các tiến trình g++ con, không chỉ sh."""
    nhom = {"start_new_session": True} if os.name == "posix" else {}
    p = subprocess.Popen(["sh", build_sh], cwd=CPP_DIR, env={**os.environ, "OUT": dst}, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **nhom)
    try:
        return p.wait(timeout=giay) == 0
    except subprocess.TimeoutExpired:
        if os.name == "posix":
            os.killpg(p.pid, signal.SIGKILL)  # start_new_session nên nhóm này chỉ gồm build vừa mở
        else:
            p.kill()
        p.wait()
        raise


def tim_hoac_build_cpp(log=None) -> str | None:
    """Tìm solver_cpp/bin/nest(.exe); nếu chưa có hoặc cũ hơn mã nguồn thì tự biên dịch (tối đa HAN_BUILD giây).

    Nên chạy sẵn `sh chuan_bi.sh` một lần trước khi giải đề, để bước này không ăn vào giờ của đề đầu tiên.
    """
    build_sh = os.path.join(CPP_DIR, "build.sh")
    if not os.path.isdir(CPP_DIR):
        return None
    exe = "nest.exe" if os.name == "nt" else "nest"
    repo_bin = os.path.join(CPP_DIR, "bin", exe)
    h = hashlib.md5(CPP_DIR.encode("utf-8")).hexdigest()[:10]
    tmp_bin = os.path.join(tempfile.gettempdir(), f"iu_nest_{h}", exe)

    for cand in (repo_bin, tmp_bin):
        if not _can_rebuild(cand):
            return cand

    if not os.path.isfile(build_sh):
        return repo_bin if os.path.isfile(repo_bin) else None

    def _do_build() -> str | None:
        for cand in (repo_bin, tmp_bin):
            if not _can_rebuild(cand):
                return cand
        het = time.monotonic() + HAN_BUILD
        for dst in (repo_bin, tmp_bin):  # chỗ thứ hai dành cho khi không ghi được vào repo
            t0 = time.monotonic()
            if het - t0 < 5.0:
                break
            try:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                if _chay_build(build_sh, dst, het - t0) and os.path.isfile(dst) and os.access(dst, os.X_OK):
                    if log:
                        log(f"C++: biên dịch {dst} ({time.monotonic() - t0:.1f}s)")
                    return dst
            except Exception as e:
                if log:
                    log(f"C++: không biên dịch được vào {dst} ({type(e).__name__}: {e})")
        return repo_bin if os.path.isfile(repo_bin) else None

    res = _lock_build(_do_build)
    if res is None and log:
        log("C++: không có binary khả dụng, tự động chạy thuần Python")
    return res


def ban_nhanh(nest: str) -> str:
    """`nest_avx2` cạnh `nest` nếu có, không cũ hơn, và CPU chạy được; không thì `nest`. Cùng mã nguồn, khác lệnh máy."""
    goc, duoi = os.path.splitext(nest)
    nhanh = f"{goc}_avx2{duoi}"
    if os.environ.get("KH_AVX2") == "0" or not os.path.isfile(nhanh) or _can_rebuild(nhanh):
        return nest
    try:
        if os.name == "nt":
            import ctypes
            co = bool(ctypes.windll.kernel32.IsProcessorFeaturePresent(40))  # PF_AVX2_INSTRUCTIONS_AVAILABLE
        else:
            with open("/proc/cpuinfo", encoding="utf-8") as f:
                chu = f.read()
            co = " avx2" in chu and " fma" in chu
    except (OSError, AttributeError):
        co = False
    return nhanh if co else nest


def phan_chia_nhan(
    cpp_mode: str,
    luong: int,
    luong_dat_tay: bool,
    n_ub: int | None = None,
    py_min_ub: int = 28,
    aspect_wmean: float | None = None,
    pieces_per_set: int | None = None,
) -> tuple[int, int, bool]:
    """Trả về (số luồng C++, số tiến trình Python, chia_gio_1_nhan) theo chế độ --cpp và --luong.

    - tat: (0, luong, False)
    - chi: (tong, 0, False)
    - ghep: tổng nhân = luong nếu người dùng truyền --luong (> 0), ngược lại = so_nhan().
            Nếu tổng >= 2:
              + Trên máy ≤ 4 nhân: chỉ tách 1 nhân cho Python ở phân khúc Python thực sự có lợi thế trên
                1.000 đề iu-tn4 (n_ub ≥ py_min_ub mặc định 28, mảnh thon aspect_wmean ≥ 2,8 và ≥ 18 mảnh/bộ;
                giữ 7/11 đề Python thắng trong khi dồn đủ 4/4 luồng C++ cho 86,4 % số đề còn lại).
              + Trên máy ≥ 5 nhân: ngưỡng tự hạ về min(py_min_ub, 16) để giữ 1 nhân Python từ n_ub ≥ 16.
            Nếu tổng == 1: (1, 1, True) — chạy nối tiếp chia thời gian trên 1 nhân.
    """
    if cpp_mode == "tat":
        return 0, max(1, luong), False
    nhan = max(1, so_nhan())
    tong = max(1, min(luong, nhan) if (luong_dat_tay and luong > 0) else nhan)
    if cpp_mode == "chi":
        return tong, 0, False
    if tong >= 2:
        if py_min_ub > 0:
            # Trên cả 4 nhân lẫn 8 nhân: chỉ tách 1 nhân cho Python ở phân khúc thực sự có lợi thế trên 1.000 đề iu-tn4
            # (n_ub >= 28, mảnh thon aspect_wmean >= 2,8 và >= 18 mảnh/bộ -> 136/1.000 đề giữ 7/11 đề Python thắng),
            # dồn trọn N/N luồng C++ (đủ 4 cặp hợp tác trên 8 nhân) cho 86,4 % số đề còn lại.
            if n_ub is not None and n_ub < py_min_ub:
                return tong, 0, False
            if (
                (aspect_wmean is not None and aspect_wmean < 2.8)
                or (pieces_per_set is not None and pieces_per_set < 18)
            ):
                return tong, 0, False
        return tong - 1, 1, False
    return 1, 1, True


def _co_goc_cpp(goc_mbr: str) -> list[str]:
    if goc_mbr == "duoi8":
        return ["--max-tilt", "8"]
    if goc_mbr == "duoi5":
        return ["--max-tilt-strict", "5"]
    return []


def _ngan_sach_cpp(rem: float) -> float:
    """Quy đổi giây tìm kiếm còn lại sang tham số --time của bin/nest (nest trừ reserve = 1.2 + 0.01 * T)."""
    return max(0.8, (max(0.2, rem) + 1.2) / 0.99)


def _dem_bo_json(inp: dict[str, Any], placements: list[dict[str, Any]]) -> int:
    """Đếm nhanh số bộ đủ trong danh sách placements (trước khi qua verifier đầy đủ)."""
    if not placements:
        return 0
    qty = {p["id"]: int(p["quantity"]) for p in inp.get("pieces", []) if int(p.get("quantity", 0)) > 0}
    if not qty:
        return 0
    by_set: dict[Any, dict[str, int]] = {}
    for pl in placements:
        sid = pl.get("set_id")
        pid = pl.get("piece_id")
        if sid is not None and pid in qty:
            d = by_set.setdefault(sid, {})
            d[pid] = d.get(pid, 0) + 1
    return sum(1 for d in by_set.values() if all(d.get(k, 0) == q for k, q in qty.items()))


def _doc_ket_qua_cpp(inp: dict[str, Any], out_path: str, log=None) -> tuple[int, list[dict[str, Any]]]:
    if not os.path.isfile(out_path):
        return 0, []
    try:
        with open(out_path, encoding="utf-8") as f:
            data = json.load(f)
        pls = data.get("placements", [])
        if not isinstance(pls, list):
            return 0, []
        return _dem_bo_json(inp, pls), pls
    except Exception as e:
        if log:
            log(f"C++: lỗi đọc JSON đầu ra ({type(e).__name__}: {e})")
        return 0, []


def _doc_floor(path: str | None) -> int:
    if not path:
        return 0
    try:
        with open(path, encoding="utf-8") as f:
            txt = f.read().strip()
        return int(txt) if txt else 0
    except (OSError, ValueError):
        return 0


def _ghi_floor_nguyen_tu(path: str | None, n: int) -> None:
    if not path or n <= 0:
        return
    if n <= _doc_floor(path):
        return
    tmp = f"{path}.pytmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(f"{int(n)}\n")
        os.replace(tmp, path)
    except OSError:
        pass


class _ChungCppPy:
    """Đối tượng đồng bộ hai chiều giữa tiến trình Python và tiến trình con C++ qua floor_file.

    - C++ ghi số bộ tốt nhất (từ pha ghép khối tuần hoàn hoặc worker) vào floor_file theo thời gian thực.
    - Python đọc floor_file trong get() để nâng sàn mục tiêu (hoặc dừng sớm BLF nếu đã bằng stop_at),
      và ghi lại qua push() khi Python vượt lên trước để C++ biết dừng sớm nếu chạm proven_ub.
    """

    def __init__(
        self,
        proc: subprocess.Popen,
        inp: dict[str, Any],
        out_path: str,
        floor_file: str | None = None,
        floor0: int = 0,
    ) -> None:
        self._proc = proc
        self._inp = inp
        self._out_path = out_path
        self._floor_file = floor_file
        self._v = max(int(floor0), _doc_floor(floor_file))
        self._checked_cpp = False
        self.cpp_result: tuple[int, list[dict[str, Any]]] | None = None

    def get(self) -> int:
        n_live = _doc_floor(self._floor_file)
        if n_live > self._v:
            self._v = n_live
        if not self._checked_cpp and self._proc.poll() is not None:
            self._checked_cpp = True
            n_cpp, pls = _doc_ket_qua_cpp(self._inp, self._out_path)
            self.cpp_result = (n_cpp, pls)
            if n_cpp > self._v:
                self._v = n_cpp
        return self._v

    def push(self, n: int) -> None:
        n_int = int(n)
        if n_int > self._v:
            self._v = n_int
            _ghi_floor_nguyen_tu(self._floor_file, n_int)


def chay_ghep_cpp(
    inp: dict[str, Any],
    input_path: str,
    cpp_bin: str,
    cpp_threads: int,
    py_procs: int,
    goc_mbr: str,
    proven_ub: int | None,
    deadline: Deadline,
    chay_py_1: Callable[[Deadline, Any], tuple[int, list]],
    seed: int = 1,
    chia_gio: bool = False,
    log=None,
    nen: int = 0,
) -> list[tuple[int, int, str, list]]:
    """Chạy C++ (luồng id = -1, kind = 'pls') kết hợp hoặc riêng lẻ với Python (luồng id = 0, kind = 'py').

    Trả về danh sách ứng viên [(n_ước_lượng, id_luồng, kind, dữ_liệu)] sắp theo n giảm dần.
    """
    if proven_ub is not None and proven_ub <= 0:
        return [(0, 0, "py", [])]
    rem = deadline.left()
    if rem <= 0.2:
        n_py, lay = chay_py_1(deadline, None)
        return [(n_py, 0, "py", lay)]

    with tempfile.TemporaryDirectory(prefix="iu_ghep_") as tmpdir:
        in_file = input_path if (input_path and os.path.isfile(input_path)) else os.path.join(tmpdir, "in.json")
        if in_file != input_path:
            with open(in_file, "w", encoding="utf-8") as f:
                json.dump(inp, f)
        out_file = os.path.join(tmpdir, "cpp_out.json")
        err_file = os.path.join(tmpdir, "cpp.err")
        floor_file = os.path.join(tmpdir, "floor.txt")

        def _make_cmd(t_sec: float, n_th: int, use_floor: bool = False) -> list[str]:
            cmd = [ban_nhanh(cpp_bin), in_file, out_file, "--time", f"{t_sec:.2f}", "--threads", str(n_th), "--seed", str(seed)]
            cmd += _co_goc_cpp(goc_mbr)
            cmd += os.environ.get("NEST_CO", "").split()  # cờ thêm cho lõi C++, chỉ dùng khi đo thử
            if nen > 0:  # nén khối có xoay nhẹ (solver_cpp/src/nen_xoay.hpp)
                cmd += ["--nen", str(nen)]
            if proven_ub is not None:
                cmd += ["--n-ub", str(proven_ub)]
            if use_floor:
                cmd += ["--floor-file", floor_file]
            if log is None:
                cmd.append("--quiet")
            return cmd

        # Chế độ 1: chỉ chạy C++ (--cpp chi)
        if py_procs <= 0:
            t_cpp = _ngan_sach_cpp(rem)
            try:
                with open(err_file, "w", encoding="utf-8") as ef:
                    r = subprocess.run(_make_cmd(t_cpp, cpp_threads), stdout=ef, stderr=subprocess.STDOUT,
                                       timeout=max(2.0, rem + 4.5))
                if log and os.path.isfile(err_file):
                    for ln in open(err_file, encoding="utf-8").read().strip().splitlines()[-6:]:
                        log(f"[C++] {ln}")
                n_cpp, pls = _doc_ket_qua_cpp(inp, out_file, log)
                if r.returncode == 0 and (n_cpp > 0 or os.path.isfile(out_file)):
                    return [(n_cpp, -1, "pls", pls)]
            except Exception as e:
                if log:
                    log(f"C++: lỗi chạy --cpp chi ({type(e).__name__}: {e}) -> lùi về Python")
            n_py, lay = chay_py_1(deadline, None)
            return [(n_py, 0, "py", lay)]

        # Chế độ 2: giới hạn 1 nhân (chia_gio=True) -> chia thời gian nối tiếp 70 % C++ + 30 % Python
        if chia_gio:
            cpp_rem = rem * 0.7
            dl_cpp = Deadline(cpp_rem)
            n_cpp, pls = 0, []
            try:
                with open(err_file, "w", encoding="utf-8") as ef:
                    subprocess.run(_make_cmd(_ngan_sach_cpp(cpp_rem), 1), stdout=ef, stderr=subprocess.STDOUT,
                                   timeout=max(2.0, cpp_rem + 3.5))
                if log and os.path.isfile(err_file):
                    for ln in open(err_file, encoding="utf-8").read().strip().splitlines()[-4:]:
                        log(f"[C++ 1-nhân] {ln}")
                n_cpp, pls = _doc_ket_qua_cpp(inp, out_file, log)
            except Exception as e:
                if log:
                    log(f"C++ 1-nhân lỗi ({type(e).__name__}: {e})")
            cands: list[tuple[int, int, str, list]] = [(n_cpp, -1, "pls", pls)]
            if (proven_ub is None or n_cpp < proven_ub) and deadline.left() > 1.0:
                class _SanTinh:
                    def __init__(self, v: int) -> None:
                        self.v = v
                    def get(self) -> int:
                        return self.v
                    def push(self, n: int) -> None:
                        if n > self.v:
                            self.v = int(n)
                n_py, lay = chay_py_1(deadline, _SanTinh(n_cpp))
                cands.append((n_py, 0, "py", lay))
            cands.sort(key=lambda e: (-e[0], e[1]))
            return cands

        # Chế độ 3 (mặc định trên máy >= 2 nhân): chạy SONG SONG (N-1) luồng C++ và 1 tiến trình Python
        t_cpp = _ngan_sach_cpp(rem)
        ef = open(err_file, "w", encoding="utf-8")
        proc = None
        try:
            proc = subprocess.Popen(_make_cmd(t_cpp, cpp_threads, use_floor=True), stdout=ef, stderr=subprocess.STDOUT)
        except Exception as e:
            ef.close()
            if log:
                log(f"C++: không khởi chạy được ({type(e).__name__}: {e}) -> chạy thuần Python")
            n_py, lay = chay_py_1(deadline, None)
            return [(n_py, 0, "py", lay)]

        chung = _ChungCppPy(proc, inp, out_file, floor_file=floor_file)
        n_py, lay = 0, []
        try:
            n_py, lay = chay_py_1(deadline, chung)
        finally:
            # Nếu Python đã chạm cận trên đã chứng minh thì dừng ngay C++ để tiết kiệm thời gian chạy
            if proven_ub is not None and n_py >= proven_ub and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=0.5)
                except subprocess.TimeoutExpired:
                    proc.kill()
            elif proc.poll() is None:
                try:
                    proc.wait(timeout=max(0.5, deadline.left() + 4.0))
                except subprocess.TimeoutExpired:
                    if log:
                        log("C++: quá hạn chờ -> dừng tiến trình C++")
                    proc.terminate()
                    try:
                        proc.wait(timeout=0.5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
            ef.close()

        if log and os.path.isfile(err_file):
            for ln in open(err_file, encoding="utf-8").read().strip().splitlines()[-6:]:
                log(f"[C++] {ln}")
        n_cpp, pls = chung.cpp_result if chung.cpp_result is not None else _doc_ket_qua_cpp(inp, out_file, log)
        cands = [(n_cpp, -1, "pls", pls), (int(n_py), 0, "py", lay)]
        cands.sort(key=lambda e: (-e[0], e[1]))
        return cands
