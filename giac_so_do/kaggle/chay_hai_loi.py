"""Kernel Kaggle (CPU, không mạng): đo ghép cặp hai lõi giác `nest_giac` (wave6) và `nest so-do` (nfp) trên PPJ-Core.

Đầu vào: dataset riêng tư giac-hai-loi (goi.zip) do kaggle/day_hai_loi.py đóng gói: mã nguồn hai lõi, gói `giac`,
`src/verifier.py` và de/<mã>.json (rập đã đọc sẵn từ DXF, tỷ lệ size, cấu hình).
Mỗi mã × seed × mức giây chạy mọi lõi trên cùng một máy, thứ tự đổi theo seed, nên so được theo cặp.
Mỗi sơ đồ được kiểm lại bằng `kiem_so_do` (verifier của đội). Đầu ra: hai_loi_p<PHAN>.jsonl, log_p<PHAN>.txt.
Chạy thử trên máy: HL_VAO=<thư mục có goi.zip> HL_RA=<thư mục ra> HL_NHANH=1 python kaggle/chay_hai_loi.py
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

PHAN, SO_PHAN = 0, 1  # day_hai_loi.py thay dòng này cho từng kernel
SEEDS, LUONG = (1, 2, 3), 4
CHE_DO = (("hai_chieu", "hai_chieu", 0.0), ("mot_chieu", "mot_chieu", 0.0), ("cung_chieu_ao", "cung_chieu_ao", 0.0),
          ("tu_do", "tu_do", 0.0), ("bon_chieu", "bon_chieu", 0.0), ("nghieng_1", "nghieng_nhe", 1.0),
          ("nghieng_2", "nghieng_nhe", 2.0), ("nghieng_3", "nghieng_nhe", 3.0))
CO_NFP = ("hai_chieu", "mot_chieu", "cung_chieu_ao", "tu_do")  # lõi mới không nhận 4 chế độ còn lại
LOI = {4.0: ("wave6", "nfp"), 15.0: ("wave6", "nfp", "song_song")}
VAO, RA = Path(os.environ.get("HL_VAO", "/kaggle/input")), Path(os.environ.get("HL_RA", "/kaggle/working"))
LAM = Path(os.environ.get("HL_LAM", "/tmp/hai_loi"))
NHANH = bool(os.environ.get("HL_NHANH"))
T0 = time.time()


def log(msg: str) -> None:
    """In và ghi log có mốc thời gian (phút)."""
    dong = f"[{(time.time() - T0) / 60:6.1f} ph] {msg}"
    print(dong, flush=True)
    with (RA / f"log_p{PHAN}.txt").open("a", encoding="utf-8") as f:
        f.write(dong + "\n")


def lay_goc() -> Path:
    """Thư mục chứa mã nguồn và đề: giải nén goi.zip, hoặc bản Kaggle đã tự giải nén."""
    for z in VAO.rglob("goi.zip"):
        if z.is_file():
            with zipfile.ZipFile(z) as zf:
                zf.extractall(LAM)
            return LAM
    for p in VAO.rglob("verifier.py"):
        subprocess.run(["cp", "-r", f"{p.parents[1]}/.", str(LAM)], check=True)  # /kaggle/input chỉ đọc
        return LAM
    raise SystemExit(f"không thấy goi.zip trong {VAO}")


def main() -> None:
    LAM.mkdir(parents=True, exist_ok=True)
    goc = lay_goc()
    cpu = next((d.split(":", 1)[1].strip() for d in Path("/proc/cpuinfo").read_text().splitlines()
                if d.startswith("model name")), "?") if Path("/proc/cpuinfo").exists() else "?"
    p = subprocess.run(["sh", "build.sh"], cwd=goc / "solver_cpp", capture_output=True, text=True)
    log(f"cpu={cpu} x{os.cpu_count()} | build.sh mã {p.returncode} {p.stdout[-120:]!r} {p.stderr[-300:]}")
    if p.returncode:
        raise SystemExit("không dựng được lõi")

    # Kernel không có mạng để cài gói: phép đo không đọc DXF, không chia đơn, nên hai thư viện này được phép vắng mặt
    for goi, con in (("ezdxf", ("path", "edgeminer", "edgesmith", "disassemble")),
                     ("ortools", ("sat", "sat.python", "sat.python.cp_model", "linear_solver", "linear_solver.pywraplp"))):
        try:
            __import__(goi)
        except ImportError:
            sys.modules[goi] = MagicMock()
            sys.modules.update({f"{goi}.{c}": MagicMock() for c in con})
    sys.path[:0] = [str(goc / "giac_so_do"), str(goc)]
    from giac.cau_hinh import CauHinh
    from giac.doc_rap import ChiTiet
    from giac.kiem_tra import kiem_so_do
    from giac.quy_tac import ap_dung_do_co, giac_co_quy_tac

    de_ds = sorted((goc / "de").glob("*.json"))[PHAN::SO_PHAN]
    seeds, loi_ds = SEEDS, LOI
    if NHANH:
        de_ds, seeds, loi_ds = de_ds[:1], (1,), {1.0: ("wave6", "nfp")}
    with (RA / f"hai_loi_p{PHAN}.jsonl").open("w", encoding="utf-8") as fh:
        for seed in seeds:
            for tep in de_ds:
                de = json.loads(tep.read_text(encoding="utf-8"))
                rap = {s: [ChiTiet(t, s, tuple(map(tuple, h)), q) for t, h, q in ds] for s, ds in de["rap"].items()}
                ty_le = tuple(de["ty_le"])
                for giay, loi_giay in loi_ds.items():
                    for nhan, che_do, nghieng in CHE_DO:
                        ds_loi = loi_giay if nhan in CO_NFP else ("wave6",)
                        k = seed % len(ds_loi)
                        for dong_co in ds_loi[k:] + ds_loi[:k]:
                            cfg = CauHinh(**{**de["cfg"], "nhom_ep_keo": tuple(de["cfg"]["nhom_ep_keo"])},
                                          giay_moi_so_do=giay, luong=LUONG, seed=seed, che_do_canh_soi=che_do,
                                          nghieng_toi_da=nghieng, dong_co=dong_co)
                            t = time.monotonic()
                            sd = giac_co_quy_tac(rap, ty_le, cfg)
                            t = time.monotonic() - t
                            vua = math.isfinite(sd.dai)
                            loi = kiem_so_do(ap_dung_do_co(rap, cfg), sd, cfg) if vua else ["không xếp vừa"]
                            fh.write(json.dumps({
                                "ma": de["ma"], "khoi": de["khoi"], "che_do": nhan, "giay": giay, "seed": seed,
                                "dong_co": dong_co, "dai": round(sd.dai, 4) if vua else None,
                                "hs": round(100 * sd.hieu_suat, 4), "so_manh": len(sd.vi_tri), "loi": loi[:2],
                                "giay_that": round(t, 2),
                                **({"vi_tri": [[v.ma, v.goc, v.tx, v.ty] for v in sd.vi_tri]} if seed == 1 else {}),
                            }, ensure_ascii=False) + "\n")
                            fh.flush()
                log(f"seed {seed} xong {de['ma']}")
    log("xong")


if __name__ == "__main__":
    main()
