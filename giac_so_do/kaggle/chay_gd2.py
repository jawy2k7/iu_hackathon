"""GĐ 2 (kernel Kaggle, CPU, không mạng): đo nest --grain --gap 1.0005 theo thời gian giác.

Đầu vào: dataset riêng tư giac-so-do-gd2 gồm src.zip (solver_cpp/build.sh, solver_cpp/src/, verifier.py)
và de.zip (đề JSON + danh_sach.csv), do kaggle/day_kaggle.py tải lên.
Mỗi seed × mỗi đề × mỗi mức giây: chạy nest, kiểm lại bằng verifier.py của đội (khe 1,0005 mm,
trong vải [0, dài] × [0, khổ]), ghi ngay một dòng CSV để kernel có dừng giữa chừng vẫn giữ được số.
Cả lưới chạy trong một kernel, trên cùng một máy, nên các mức giây so được với nhau theo cặp.
Đầu ra (/kaggle/working/): gd2.csv, log.txt, ra.zip (mọi output của nest).
"""
from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

GIAY = [4, 8, 15, 30]
SEEDS = [1, 2, 3]
LUONG = 4
KHE = 1.0005
# Chạy thử trên máy: GD2_VAO=<thư mục có 2 zip> GD2_RA=<thư mục ra> GD2_NHANH=1 (2 đề, 1 giây, 1 seed)
VAO = Path(os.environ.get("GD2_VAO", "/kaggle/input"))
RA = Path(os.environ.get("GD2_RA", "/kaggle/working"))
LAM = RA / "work"
NHANH = bool(os.environ.get("GD2_NHANH"))
if NHANH:
    GIAY, SEEDS = [1], [1]
T0 = time.time()


def log(msg: str) -> None:
    """In và ghi log có mốc thời gian (phút)."""
    dong = f"[{(time.time() - T0) / 60:6.1f} ph] {msg}"
    print(dong, flush=True)
    with (RA / "log.txt").open("a", encoding="utf-8") as f:
        f.write(dong + "\n")


def tim(ten_file: str) -> Path:
    """Tìm file trong /kaggle/input; nếu Kaggle chưa giải nén thì giải nén các zip vào thư mục làm việc."""
    for p in VAO.rglob(ten_file):
        return p
    for z in VAO.rglob("*.zip"):
        with zipfile.ZipFile(z) as zf:
            zf.extractall(LAM / z.stem)
    for p in LAM.rglob(ten_file):
        return p
    raise SystemExit(f"không tìm thấy {ten_file} trong {VAO}")


def dung_nest(build: Path) -> Path:
    """Copy solver_cpp vào thư mục làm việc rồi dựng; thử lại không -static nếu ảnh Linux thiếu thư viện tĩnh."""
    solver = LAM / "solver_cpp"
    if not solver.exists():
        shutil.copytree(build.parent, solver)
    for env in ({}, {"STATIC": ""}):
        p = subprocess.run(["sh", "build.sh"], cwd=solver, env={**os.environ, **env}, capture_output=True, text=True)
        log(f"build.sh {env or ''}: mã {p.returncode} {p.stderr[-300:]}")
        if p.returncode == 0:
            return solver / "bin" / "nest"
    raise SystemExit("không dựng được nest")


def mep_phai(placements: list[dict], ban_kinh: dict[str, float]) -> float:
    """x lớn nhất của mọi chi tiết; hình tròn lấy bán kính từ đề (output chỉ ghi tâm)."""
    return max(p["center"][0] + ban_kinh[p["piece_id"]] if "center" in p else max(v[0] for v in p["vertices"])
               for p in placements)


def main() -> None:
    LAM.mkdir(parents=True, exist_ok=True)
    cpuinfo = Path("/proc/cpuinfo")
    dong_cpu = cpuinfo.read_text().splitlines() if cpuinfo.exists() else []
    cpu = next((l.split(":", 1)[1].strip() for l in dong_cpu if l.startswith("model name")), "?")
    log(f"cpu_count={os.cpu_count()} cpu='{cpu}' GIAY={GIAY} SEEDS={SEEDS} LUONG={LUONG} KHE={KHE}")
    nest = dung_nest(tim("build.sh"))
    sys.path.insert(0, str(tim("verifier.py").parent))
    from verifier import verify  # noqa: E402  (verifier.py của đội, chỉ dùng thư viện chuẩn)

    ds_file = tim("danh_sach.csv")
    danh_sach = list(csv.DictReader(ds_file.open(encoding="utf-8")))
    if NHANH:
        danh_sach = [danh_sach[0], danh_sach[-1]]
    thu_muc_de = ds_file.parent / "de"
    thu_muc_ra = LAM / "ra"
    thu_muc_ra.mkdir(exist_ok=True)
    cot = ["ten", "nguon", "giay", "seed", "status", "sets", "dai", "lower_bound", "hieu_suat", "valid",
           "min_gap", "so_loi", "time_s", "giay_that"]
    with (RA / "gd2.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cot)
        w.writeheader()
        for seed in SEEDS:
            for d in danh_sach:
                de = json.loads((thu_muc_de / f"{d['ten']}.json").read_text(encoding="utf-8"))
                ban_kinh = {q["id"]: q["radius"] for q in de["pieces"] if "radius" in q}
                for g in GIAY:
                    ra, bc = thu_muc_ra / f"{d['ten']}_g{g}_s{seed}.json", LAM / "bc.json"
                    bc.unlink(missing_ok=True)
                    t = time.time()
                    p = subprocess.run([str(nest), str(thu_muc_de / f"{d['ten']}.json"), str(ra), "--grain",
                                        "--gap", repr(KHE), "--time", str(g), "--threads", str(LUONG),
                                        "--seed", str(seed), "--quiet", "--report", str(bc)],
                                       capture_output=True, text=True, timeout=g + 120)
                    giay_that = time.time() - t
                    dong = {"ten": d["ten"], "nguon": d["nguon"], "giay": g, "seed": seed, "giay_that": round(giay_that, 2)}
                    if p.returncode != 0 or not bc.exists():
                        dong.update(status=f"loi_{p.returncode}")
                        log(f"{d['ten']} g{g} s{seed}: nest lỗi {p.stderr[-200:]}")
                    else:
                        r = json.loads(bc.read_text(encoding="utf-8"))
                        dong.update(status=r["status"], sets=r["sets"], lower_bound=r["lower_bound"], time_s=r["time_s"])
                        if r["status"] == "ok":
                            out = json.loads(ra.read_text(encoding="utf-8"))
                            dai = mep_phai(out["placements"], ban_kinh)
                            kq = verify({**de, "L": dai}, out, gap=KHE)
                            dong.update(dai=round(dai, 4), hieu_suat=round(float(d["dien_tich"]) / (dai * de["W"]), 6),
                                        valid=kq["valid"], min_gap=kq["min_gap"], so_loi=len(kq["errors"]))
                    w.writerow(dong)
                    fh.flush()
                log(f"seed {seed} xong {d['ten']}")
    with zipfile.ZipFile(RA / "ra.zip", "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(thu_muc_ra.glob("*.json")):
            zf.write(f, f.name)
    shutil.rmtree(LAM, ignore_errors=True)  # chỉ giữ gd2.csv, log.txt, ra.zip trong output
    log("xong")


if __name__ == "__main__":
    main()
