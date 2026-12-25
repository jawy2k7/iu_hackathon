"""Đo xem một máy nên chạy `nest so-do` bằng mấy luồng, và máy đó nhanh cỡ nào.

Hai phép đo:
  1. Tốc độ (khoảng 2 phút): bước xếp hàng thử được bao nhiêu lần mỗi giây khi tăng dần số luồng.
  2. Độ phủ: cùng đơn, cùng số giây, mỗi mức luồng một lượt, rồi so từng cặp trên cùng đơn.

Chỉ cần Python 3.10 trở lên và g++, không cần cài thư viện (riêng --hinh cần matplotlib). Kết quả ghi ngay từng lượt
vào results/do_luong/<tên máy>/, nên đứt giữa chừng thì chạy lại đúng lệnh cũ là đo tiếp.

Trên máy thuê (Linux):
    PGO=1 NATIVE=1 sh solver_cpp/build.sh
    python3 scripts/do_luong.py --chi-toc-do              # biết máy nhanh hay chậm trước khi thuê tiếp
    python3 scripts/do_luong.py --time 60                 # so các mức luồng
    python3 scripts/do_luong.py --time 300 --luong 8 16   # đo lại hai mức sát nhau ở đúng 5 phút
Mức "4x8" nghĩa là 4 lượt cùng lúc, mỗi lượt 8 luồng, lấy bản ngắn nhất.

Xem lại và vẽ hình (nhiều thư mục thì so các máy với nhau):
    uv run --with matplotlib python scripts/do_luong.py --xem results/do_luong/may_a results/do_luong/may_b --hinh so.png
"""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import json
import math
import os
import platform
import re
import statistics
import subprocess
import sys
import time
import zlib
from pathlib import Path
from typing import Any

GOC = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(GOC))

from scripts.tao_don import tao_don  # noqa: E402
from src.ghep_cpp import tim_hoac_build_cpp  # noqa: E402
from src.so_do import kiem_tra  # noqa: E402
from src.song_song import so_nhan  # noqa: E402

# Đơn mẫu dựng từ rập có sẵn trong repo, nên máy thuê không cần dataset của BTC.
DON_MAU = {
    "quan_jean": ("tests/stress/r01_quan_jean.json", {"S": 5, "M": 10, "L": 5}),
    "quan_jean_nho": ("tests/stress/r02_quan_jean_nho.json", {"S": 4, "M": 7, "L": 3}),
    "short_nam": ("tests/denim/short_nam.json", {"S": 4, "M": 8, "L": 4}),
    "ong_rong": ("tests/denim/ong_rong.json", {"S": 3, "M": 6, "L": 3}),
}
# Ngưỡng 95% của Student t theo số cặp đơn: ít cặp thì phải chênh nhiều mới dám nói hơn kém.
T95 = {1: math.inf, 2: 12.71, 3: 4.30, 4: 3.18, 5: 2.78, 6: 2.57, 7: 2.45, 8: 2.36, 9: 2.31, 10: 2.26}
COT_TOC_DO = ["lan", "luong", "giay", "so_lan_thu"]
COT_DO_PHU = ["don", "huong", "so_bo", "so_manh", "cau_hinh", "giay", "hat_giong", "dai_mm", "do_phu", "khe_mm", "loi", "thoi_gian_s"]


# ---------- máy ----------
def han_muc_cgroup(goc: Path = Path("/sys/fs/cgroup")) -> float | None:
    """Số luồng CPU container được chia (cgroup v2 rồi v1); None nếu không giới hạn."""
    try:
        q, p = (goc / "cpu.max").read_text().split()
        return None if q == "max" else int(q) / int(p)
    except (OSError, ValueError):
        pass
    try:
        q, p = (int((goc / "cpu" / f"cpu.cfs_{t}_us").read_text()) for t in ("quota", "period"))
        return q / p if q > 0 else None
    except (OSError, ValueError):
        return None


def ten_cpu() -> str:
    """Tên CPU như nhà sản xuất ghi."""
    try:
        if os.name == "nt":
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                return str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
        m = re.search(r"^model name\s*:\s*(.+)$", Path("/proc/cpuinfo").read_text(), re.M)
        if m:
            return m[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine() or "cpu"


def so_nhan_that() -> int | None:
    """Số nhân vật lý trong các luồng được dùng (Linux); None nếu không đọc được."""
    try:
        nhan = set()
        for c in os.sched_getaffinity(0):
            t = Path(f"/sys/devices/system/cpu/cpu{c}/topology")
            nhan.add(((t / "physical_package_id").read_text().strip(), (t / "core_id").read_text().strip()))
        return len(nhan) or None
    except (AttributeError, OSError):
        return None


def doc_may() -> dict[str, Any]:
    """Thông tin máy: tên CPU, số luồng thấy được, số luồng thật sự được chia, số nhân vật lý."""
    thay, han = so_nhan(), han_muc_cgroup()
    dung = thay if han is None else max(1, min(thay, math.floor(han + 1e-9)))
    return {"cpu": ten_cpu(), "luong_thay": thay, "luong_duoc_chia": dung, "nhan_that": so_nhan_that()}


def muc_luong(dung: int, nhan: int | None) -> list[int]:
    """Các mức luồng nên thử: lũy thừa của 2, thêm số nhân vật lý và toàn bộ số luồng."""
    muc = {n for n in ((1, 2, 4) if dung <= 4 else (4, 8, 16, 32, 64, 128, 256)) if n <= dung}
    if nhan and 4 <= nhan <= dung:
        muc.add(nhan)
    return sorted(muc | {dung})


def tach(cau_hinh: str) -> tuple[int, int]:
    """'8' -> (1 lượt, 8 luồng); '4x8' -> (4 lượt cùng lúc, mỗi lượt 8 luồng)."""
    m = re.fullmatch(r"(?:([1-9]\d*)x)?([1-9]\d*)", cau_hinh)
    if not m:
        raise ValueError(f"mức luồng không hợp lệ: {cau_hinh!r} (ví dụ đúng: 8 hoặc 4x8)")
    return int(m[1] or 1), int(m[2])


# ---------- tệp ----------
def doc_csv(tep: Path) -> list[dict[str, str]]:
    """Đọc CSV, chưa có tệp thì trả về danh sách rỗng."""
    if not tep.exists():
        return []
    with open(tep, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def ghi_dong(tep: Path, cot: list[str], dong: dict[str, Any]) -> None:
    """Thêm một dòng vào CSV, tệp mới thì ghi tên cột trước."""
    moi = not tep.exists()
    with open(tep, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, cot)
        if moi:
            w.writeheader()
        w.writerow(dong)


def don_mau(huong: str) -> dict[str, dict[str, Any]]:
    """Bốn đơn mẫu ở chế độ `huong`."""
    return {t: tao_don(json.loads((GOC / f).read_text(encoding="utf-8-sig")), bo, huong) for t, (f, bo) in DON_MAU.items()}


def don_tu_tep(tep: list[Path], huong: str) -> dict[str, dict[str, Any]]:
    """Đơn của người dùng, đặt tên theo tên tệp, đổi sang chế độ `huong`."""
    return {t.stem: json.loads(t.read_text(encoding="utf-8-sig")) | {"huong": huong} for t in tep}


def dong_goi(don: dict[str, Any], kq: dict[str, Any]) -> str:
    """Nén bản vẽ 0/180 độ thành một dòng chữ để in ra log: mỗi mảnh chỉ giữ chiều và độ dời."""
    goc = {(c["size"], p["id"]): p["vertices"] for c in don["sizes"] for p in c["pieces"]}
    ra = []
    for m in kq["placements"]:
        (x0, y0), (x1, y1) = goc[(m["size"], m["piece_id"])][:2]
        (a0, b0), (a1, b1) = m["vertices"][:2]
        d = 1 if (a1 - a0) * (x1 - x0) + (b1 - b0) * (y1 - y0) > 0 else -1
        ra.append([m["size"], m["set_id"], m["piece_id"], d, round(a0 - d * x0, 9), round(b0 - d * y0, 9)])
    return base64.b85encode(zlib.compress(json.dumps(ra, separators=(",", ":")).encode(), 9)).decode()


def mo_goi(don: dict[str, Any], chu: str) -> dict[str, Any]:
    """Dựng lại bản vẽ từ `dong_goi`, để kiểm độc lập ở máy khác."""
    goc = {(c["size"], p["id"]): p["vertices"] for c in don["sizes"] for p in c["pieces"]}
    return {"placements": [{"size": s, "set_id": b, "piece_id": p, "vertices": [[d * x + tx, d * y + ty] for x, y in goc[(s, p)]]}
                           for s, b, p, d, tx, ty in json.loads(zlib.decompress(base64.b85decode(chu)))]}


# ---------- đo ----------
def do_toc_do(nest: str, don: Path, luong: int, giay: float) -> int:
    """Tổng số lần thử của `luong` luồng xếp hàng chạy cùng lúc trong `giay` giây."""
    r = subprocess.run([nest, "so-do", str(don), str(don.with_suffix(".bo")), "--chi-hang", str(giay), "--threads", str(luong),
                        "--seed", "1", "--quiet"], capture_output=True, text=True, timeout=giay + 120)
    dong = [d.split() for d in r.stdout.splitlines()]
    if r.returncode or len(dong) != luong:
        raise RuntimeError(f"lõi C++ lỗi {r.returncode}: {r.stderr.strip()[-300:]}")
    return sum(int(d[4]) for d in dong)


def do_mot_luot(nest: str, don: dict[str, Any], cau_hinh: str, giay: float, hat: int, ra: Path) -> dict[str, Any]:
    """Chạy một mức luồng trên một đơn, kiểm lại bằng `kiem_tra`, giữ bản ngắn nhất ở tệp `ra`."""
    so_luot, luong = tach(cau_hinh)
    vao = ra.with_suffix(".don")
    vao.write_text(json.dumps(don), encoding="utf-8")
    tep = [ra.with_suffix(f".{k}") for k in range(so_luot)]
    t0 = time.monotonic()
    tien_trinh = [subprocess.Popen([nest, "so-do", str(vao), str(t), "--time", str(giay), "--threads", str(luong),
                                    "--seed", str(100 * k + hat), "--quiet"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
                  for k, t in enumerate(tep)]
    try:
        bao_loi = [p.communicate(timeout=giay + 120)[1] for p in tien_trinh]
    finally:
        for p in tien_trinh:
            if p.poll() is None:
                p.kill()
    xong = time.monotonic() - t0
    tot, loi = None, []
    for p, t, chu in zip(tien_trinh, tep, bao_loi):
        if p.returncode:
            loi.append(f"lõi C++ lỗi {p.returncode}: {chu.strip()[-150:]}")
            continue
        k = kiem_tra(don, json.loads(t.read_text(encoding="utf-8")))
        if not k["valid"]:
            loi.append(k["errors"][0])
        elif tot is None or k["length"] < tot[0]["length"]:
            tot = (k, t)
    if tot:
        os.replace(tot[1], ra)
    for t in [vao, *tep]:
        t.unlink(missing_ok=True)
    bao = {"loi": "; ".join(loi), "thoi_gian_s": round(xong, 1), "dai_mm": "", "do_phu": "", "khe_mm": ""}
    if tot:
        bao |= {"dai_mm": round(tot[0]["length"], 3), "do_phu": round(100 * tot[0]["density"], 3), "khe_mm": round(tot[0]["min_gap"], 5)}
    return bao


# ---------- đọc kết quả ----------
def bang_toc_do(dong: list[dict[str, str]]) -> list[tuple[int, float, float]]:
    """[(số luồng, triệu lần thử mỗi giây, % chênh giữa các lần đo)] theo số luồng tăng dần."""
    gom: dict[int, list[float]] = {}
    for r in dong:
        gom.setdefault(int(r["luong"]), []).append(int(r["so_lan_thu"]) / float(r["giay"]) / 1e6)
    return [(n, statistics.mean(v), 100 * (max(v) - min(v)) / statistics.mean(v)) for n, v in sorted(gom.items())]


def so_cap(dong: list[dict[str, str]], huong: str | None, giay: str) -> tuple[list[str], dict[str, dict[tuple, float]]]:
    """Các mức luồng và độ phủ {mức: {(đơn, chế độ, hạt giống): %}}, chỉ giữ những cặp mức nào cũng đo xong.

    `huong` None thì lấy mọi chế độ.
    """
    o: dict[str, dict[tuple, float]] = {}
    for r in dong:
        if huong in (None, r["huong"]) and r["giay"] == giay and r["do_phu"]:
            o.setdefault(r["cau_hinh"], {})[(r["don"], r["huong"], r["hat_giong"])] = float(r["do_phu"])
    chung = set.intersection(*(set(v) for v in o.values())) if o else set()
    muc = sorted(o, key=lambda c: (math.prod(tach(c)), tach(c)))
    return muc, {c: {k: x for k, x in o[c].items() if k in chung} for c in muc}


def lech(a: dict[tuple, float], b: dict[tuple, float]) -> tuple[float, float]:
    """Trung bình của a − b trên từng cặp cùng đơn và sai số chuẩn (inf nếu chỉ có một cặp)."""
    d = [a[k] - b[k] for k in a]
    return statistics.mean(d), statistics.stdev(d) / math.sqrt(len(d)) if len(d) > 1 else math.inf


def xep_hang(muc: list[str], o: dict[str, dict[tuple, float]]) -> list[str]:
    """Các dòng so từng mức với mức có độ phủ trung bình cao nhất."""
    if len(muc) < 2:
        return []
    nhat = max(muc, key=lambda c: statistics.mean(o[c].values()))
    ra, ngang = [], []
    for c in muc:
        if c == nhat:
            continue
        m, s = lech(o[c], o[nhat])
        ra.append(f"  {c} luồng so với {nhat}: {m:+.2f}" + (f" ± {s:.2f}" if math.isfinite(s) else "") + f" điểm ({len(o[c])} cặp)")
        if math.isinf(s) or -m <= T95.get(len(o[c]), 2.2) * s:
            ngang.append(c)
    return ra + [f"  Cao nhất: {nhat} luồng." + (f" Chưa phân biệt được với: {', '.join(ngang)}." if ngang else "")]


def tom_tat(may: dict[str, Any], toc_do: list[dict[str, str]], do_phu: list[dict[str, str]]) -> str:
    """Bảng chữ: tốc độ theo luồng, độ phủ từng đơn, và mức luồng cao nhất ở mỗi chế độ."""
    ra = [f"Máy: {may['cpu']}, được dùng {may['luong_duoc_chia']}/{may['luong_thay']} luồng"
          + (f", {may['nhan_that']} nhân vật lý" if may.get("nhan_that") else "")]
    td = bang_toc_do(toc_do)
    if td:
        ra += ["", "Tốc độ xếp hàng", f"{'luồng':>6s} {'triệu lần thử/giây':>19s} {'gấp mức đầu':>12s} {'chênh giữa các lần':>19s}"]
        ra += [f"{n:6d} {v:19.2f} {v / td[0][1]:12.2f} {c:18.1f}%" for n, v, c in td]
        if max(c for *_, c in td) > 10:
            ra.append("Chú ý: tốc độ lệch trên 10% giữa các lần đo, máy có thể đang bị chia sẻ với người khác.")
    for giay in dict.fromkeys(r["giay"] for r in do_phu):
        for h in dict.fromkeys(r["huong"] for r in do_phu if r["giay"] == giay):
            muc, o = so_cap(do_phu, h, giay)
            if not muc or not o[muc[0]]:
                continue
            ra += ["", f"Độ phủ %, {h}, {float(giay):g} giây mỗi lượt", f"{'đơn':16s} {'bộ':>4s} {'mảnh':>5s} " + " ".join(f"{c + ' luồng':>11s}" for c in muc)]
            co = {r["don"]: (r["so_bo"], r["so_manh"]) for r in do_phu}
            for d in dict.fromkeys(k[0] for k in o[muc[0]]):
                tb = [statistics.mean(x for k, x in o[c].items() if k[0] == d) for c in muc]
                ra.append(f"{d:16s} {co[d][0]:>4s} {co[d][1]:>5s} " + " ".join(f"{x:11.2f}" for x in tb))
            ra += xep_hang(muc, o)
        muc, o = so_cap(do_phu, None, giay)
        if muc and len({k[1] for k in o[muc[0]]}) > 1:
            ra += ["", f"Gộp các chế độ, {float(giay):g} giây mỗi lượt (để chọn số luồng)", *xep_hang(muc, o)]
    hong = sum(1 for r in do_phu if r["loi"])
    if do_phu:
        ra += ["", f"Lượt có lỗi: {hong}/{len(do_phu)}"]
    return "\n".join(ra)


def ve_hinh(ds: list[tuple[str, list[dict[str, str]], list[dict[str, str]]]], ra: Path) -> None:
    """Vẽ tốc độ của các máy và chênh độ phủ theo mức luồng của từng máy. ds = [(tên, tốc độ, độ phủ)]."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    mau, muc_chu, mo, nen = ["#257de0", "#f47230", "#00b894", "#f2a600"], "#1f1f1e", "#6b6a66", "#fcfcfb"
    plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": muc_chu, "axes.labelcolor": mo, "xtick.color": mo, "ytick.color": mo})
    o_ve: list[tuple[str, Any]] = [("toc", None)] if any(d[1] for d in ds) else []
    for ten, _, dp in ds:
        for g in dict.fromkeys(r["giay"] for r in dp):
            o_ve.append(("phu", (ten, g, dp)))
    if not o_ve:
        raise ValueError("chưa có số để vẽ")
    fig, truc = plt.subplots(1, len(o_ve), figsize=(5.4 * len(o_ve), 4.4), squeeze=False, facecolor=nen)
    for ax, (loai, gi) in zip(truc[0], o_ve):
        ax.set_facecolor(nen)
        ax.grid(axis="y", color="#e6e4de", lw=0.8)
        ax.set_axisbelow(True)
        for c in ("top", "right", "left"):
            ax.spines[c].set_visible(False)
        ax.tick_params(length=0)
        if loai == "toc":
            for i, (ten, td, _) in enumerate(d for d in ds if d[1]):
                b = bang_toc_do(td)
                ax.plot([math.log2(n) for n, *_ in b], [v for _, v, _ in b], color=mau[i % 4], marker="os^D"[i % 4], ms=7, lw=2, label=ten)
            cac_n = sorted({int(r["luong"]) for d in ds for r in d[1]})
            ax.set_xticks([math.log2(n) for n in cac_n], [str(n) for n in cac_n])
            ax.set_ylim(bottom=0)
            ax.set_title("Tốc độ xếp hàng (cao hơn là nhanh hơn)", loc="left", fontsize=11)
            ax.set_ylabel("triệu lần thử mỗi giây")
        else:
            ten, g, dp = gi
            for i, h in enumerate(dict.fromkeys(r["huong"] for r in dp if r["giay"] == g)):
                muc, o = so_cap(dp, h, g)
                if not muc or not o[muc[0]]:
                    continue
                cap = [lech(o[c], o[muc[0]]) for c in muc]
                ax.errorbar([k + 0.16 * i - 0.08 for k in range(len(muc))], [m for m, _ in cap], yerr=[s if math.isfinite(s) else 0 for _, s in cap], color=mau[i], fmt="os"[i % 2],
                            ms=7, capsize=3, elinewidth=1.4, label=h)
                ax.set_xticks(range(len(muc)), muc)
            ax.axhline(0, color="#b9b7af", lw=1)
            ax.set_title(f"Độ phủ so với mức ít luồng nhất\n{ten}, {float(g):g} giây mỗi lượt", loc="left", fontsize=11)
            ax.set_ylabel("điểm độ phủ (± sai số chuẩn)")
        ax.set_xlabel("số luồng")
        if len(ax.get_legend_handles_labels()[0]) > 1:
            ax.legend(frameon=False, fontsize=9)
        elif loai == "toc":
            ax.set_title(f"Tốc độ xếp hàng (cao hơn là nhanh hơn)\n{next(d[0] for d in ds if d[1])}", loc="left", fontsize=11)
    fig.tight_layout()
    ra.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(ra, dpi=160, facecolor=nen)


def doc_thu_muc(d: Path) -> tuple[dict[str, Any], list[dict[str, str]], list[dict[str, str]]]:
    """Đọc lại một thư mục kết quả."""
    return json.loads((d / "may.json").read_text(encoding="utf-8")), doc_csv(d / "toc_do.csv"), doc_csv(d / "do_phu.csv")


def main() -> int:
    """Đo máy này, hoặc với --xem thì chỉ đọc lại các thư mục kết quả."""
    ap = argparse.ArgumentParser(description="Đo số luồng tốt nhất của một máy cho nest so-do")
    ap.add_argument("--ten", help="tên thư mục kết quả, mặc định lấy theo tên CPU")
    ap.add_argument("--luong", nargs="+", help="các mức cần thử, ví dụ: 4 8 16 32 4x8 (mặc định tự chọn theo máy)")
    ap.add_argument("--time", type=float, default=60, help="giây mỗi lượt đo độ phủ")
    ap.add_argument("--huong", nargs="+", choices=("moi_bo", "mot_chieu"), default=["moi_bo", "mot_chieu"])
    ap.add_argument("--don", nargs="+", choices=list(DON_MAU), default=list(DON_MAU))
    ap.add_argument("--tep-don", nargs="+", type=Path, help="dùng các đơn JSON này thay cho đơn mẫu")
    ap.add_argument("--in-ban-ve", action="store_true", help="in từng bản vẽ đã nén ra màn hình (máy chỉ lấy được log)")
    ap.add_argument("--hat", nargs="+", type=int, default=[1], help="hạt giống; thêm hạt thì sai số nhỏ đi")
    ap.add_argument("--nest", help="lõi C++, mặc định solver_cpp/bin/nest")
    ap.add_argument("--giay-toc-do", type=float, default=10)
    ap.add_argument("--chi-toc-do", action="store_true", help="chỉ đo tốc độ")
    ap.add_argument("--xem", nargs="+", type=Path, help="không đo, chỉ xem các thư mục kết quả này")
    ap.add_argument("--hinh", type=Path, help="vẽ hình PNG (cần matplotlib)")
    a = ap.parse_args()

    if a.xem:
        ds = [(d.name, *doc_thu_muc(d)) for d in a.xem]
        print("\n\n".join(tom_tat(m, td, dp) for _, m, td, dp in ds))
        if a.hinh:
            ve_hinh([(t, td, dp) for t, _, td, dp in ds], a.hinh)
        return 0

    nest = a.nest or tim_hoac_build_cpp()
    if not nest:
        sys.exit("Chưa có lõi C++: chạy PGO=1 NATIVE=1 sh solver_cpp/build.sh")
    may = doc_may() | {"loi_md5": hashlib.md5(Path(nest).read_bytes()).hexdigest()}
    ra = GOC / "results" / "do_luong" / (a.ten or re.sub(r"[^a-z0-9]+", "_", may["cpu"].lower()).strip("_"))
    (ra / "ban_ve").mkdir(parents=True, exist_ok=True)
    if (ra / "may.json").exists():
        cu = json.loads((ra / "may.json").read_text(encoding="utf-8"))
        if cu != may:
            sys.exit(f"{ra} là kết quả của máy hoặc bản lõi khác; đặt tên mới bằng --ten")
    else:
        (ra / "may.json").write_text(json.dumps(may, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        muc = [str(n) for n in muc_luong(may["luong_duoc_chia"], may["nhan_that"])] if not a.luong else list(dict.fromkeys(a.luong))
        can = {c: math.prod(tach(c)) for c in muc}
    except ValueError as e:
        sys.exit(str(e))
    print(f"{may['cpu']}: được dùng {may['luong_duoc_chia']}/{may['luong_thay']} luồng, thử các mức {' '.join(muc)}")
    if may["luong_duoc_chia"] < may["luong_thay"]:
        print("Container này chỉ được chia một phần CPU của máy.")
    qua = [c for c, n in can.items() if n > may["luong_duoc_chia"]]
    if qua:
        print(f"Chú ý: mức {', '.join(qua)} nhiều hơn số luồng được dùng.")

    # 1. Tốc độ: đo hai vòng, vòng sau đi ngược để thấy máy có chậm dần hoặc bị chia sẻ không.
    tep_td = ra / "toc_do.csv"
    da_do = {(int(r["lan"]), int(r["luong"]), float(r["giay"])) for r in doc_csv(tep_td)}
    don_td = ra / "ban_ve" / "toc_do.don"
    don_td.write_text(json.dumps(don_mau("moi_bo")["quan_jean"]), encoding="utf-8")
    cac_muc = sorted({1, *can.values()})
    for lan, thu_tu in ((1, cac_muc), (2, cac_muc[::-1])):
        for n in thu_tu:
            if (lan, n, a.giay_toc_do) in da_do:
                continue
            v = do_toc_do(nest, don_td, n, a.giay_toc_do)
            ghi_dong(tep_td, COT_TOC_DO, {"lan": lan, "luong": n, "giay": a.giay_toc_do, "so_lan_thu": v})
            print(f"tốc độ, vòng {lan}, {n} luồng: {v / a.giay_toc_do / 1e6:.2f} triệu lần thử/giây", flush=True)
    don_td.unlink()

    # 2. Độ phủ: đổi thứ tự các mức theo từng đơn để máy nhanh chậm theo giờ không thiên vị mức nào.
    tep_dp = ra / "do_phu.csv"
    if not a.chi_toc_do:
        da_do_dp = {(r["don"], r["huong"], r["cau_hinh"], float(r["giay"]), int(r["hat_giong"])) for r in doc_csv(tep_dp)}
        viec = []
        nhom = [(s, h, d) for s in a.hat for h in a.huong for d in ([t.stem for t in a.tep_don] if a.tep_don else a.don)]
        for i, (s, h, d) in enumerate(nhom):
            viec += [(d, h, c, a.time, s) for c in muc[i % len(muc):] + muc[:i % len(muc)]]
        viec = [v for v in viec if v not in da_do_dp]
        print(f"độ phủ: {len(viec)} lượt, khoảng {len(viec) * (a.time + 3) / 60:.0f} phút", flush=True)
        mau = {h: don_tu_tep(a.tep_don, h) if a.tep_don else don_mau(h) for h in a.huong}
        for k, (d, h, c, g, s) in enumerate(viec, 1):
            don = mau[h][d]
            tep = ra / "ban_ve" / f"{d}_{h}_{c}_{g:g}s_{s}.json"
            kq = do_mot_luot(nest, don, c, g, s, tep)
            bo = sum(z["sets"] for z in don["sizes"])
            manh = sum(z["sets"] * p["quantity"] for z in don["sizes"] for p in z["pieces"])
            ghi_dong(tep_dp, COT_DO_PHU, {"don": d, "huong": h, "so_bo": bo, "so_manh": manh, "cau_hinh": c, "giay": g, "hat_giong": s} | kq)
            print(f"[{k}/{len(viec)}] {d} {h} {c} luồng: {kq['do_phu'] or 'LỖI'} {kq['loi']}", flush=True)
            if a.in_ban_ve and kq["do_phu"]:
                goi = dong_goi(don, json.loads(tep.read_text(encoding="utf-8")))  # Vast cắt mỗi dòng log còn 500 ký tự
                khuc = [goi[j:j + 400] for j in range(0, len(goi), 400)]
                print("\n".join(f"BANVE {d} {h} {c} {s} {j}/{len(khuc)} {x}" for j, x in enumerate(khuc, 1)), flush=True)

    print("\n" + tom_tat(may, doc_csv(tep_td), doc_csv(tep_dp)))
    print(f"\nKết quả nằm ở {ra.relative_to(GOC)}")
    if a.hinh:
        ve_hinh([(ra.name, doc_csv(tep_td), doc_csv(tep_dp))], a.hinh)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
