"""Đưa phép đo hai lõi giác lên Kaggle (dataset và kernel đều riêng tư, không bật mạng), dùng chung hàm với day_kaggle.py.

    .venv/bin/python kaggle/day_hai_loi.py goi --data <thư mục ket_qua/ppj_v1> --ra <thư mục>   # chỉ đóng gói goi.zip
    .venv/bin/python kaggle/day_hai_loi.py upload --data <thư mục ket_qua/ppj_v1>
    .venv/bin/python kaggle/day_hai_loi.py run | status | fetch
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from day_kaggle import REPO, kaggle, ten_tai_khoan  # noqa: E402

DATASET, KERNEL, SO_PHAN = "giac-hai-loi", "giac-hai-loi-p", 4
RA_MAC_DINH = HERE.parent / "ket_qua" / "hai_loi"


def dong_goi(data: Path, dich: Path) -> Path:
    """goi.zip: nguồn hai lõi, gói `giac`, verifier.py và 12 đề PPJ-Core đã đọc từ DXF."""
    from benchmarks.ppj_v1.chay_benchmark import _cfg_cho_ma_hang
    from benchmarks.ppj_v1.danh_muc import lay_danh_muc
    from giac.doc_rap import doc_rap

    tep_dxf = {m["ma"]: m["file_dxf"] for m in json.loads((data / "manifest.json").read_text(encoding="utf-8"))["ma_hang"]}
    tep = dich / "goi.zip"
    with zipfile.ZipFile(tep, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in [REPO / "solver_cpp/build.sh", REPO / "src/verifier.py", *sorted((REPO / "solver_cpp/src").iterdir()),
                  *sorted((REPO / "solver_cpp_giac/src").iterdir()), *sorted((HERE.parent / "giac").glob("*.py"))]:
            if f.is_file():
                zf.write(f, str(f.relative_to(REPO)))
        for mh in lay_danh_muc("core"):
            cfg = _cfg_cho_ma_hang(mh, "hai_chieu", 0.0, giay_loi=1.0, luong=1, seed=1)
            truong = ("don_hang", "kho_vai", "dai_toi_da", "lop_toi_da", "ao_toi_da", "gia_vai", "chi_phi_ban", "do_co_x",
                      "do_co_y", "nhom_ep_keo", "chong_lech_mau", "ao_moi_doan")
            rap = doc_rap(str(data / tep_dxf[mh.ma]), mh.sizes)
            zf.writestr(f"de/{mh.ma}.json", json.dumps({
                "ma": mh.ma, "khoi": mh.phan_khoi, "ty_le": mh.ty_le_loi, "cfg": {t: getattr(cfg, t) for t in truong},
                "rap": {s: [[ct.ten, ct.hinh, ct.so_luong] for ct in ds] for s, ds in rap.items()}}))
    return tep


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("lenh", choices=["goi", "upload", "run", "status", "fetch"])
    ap.add_argument("--data", type=Path, default=HERE.parent / "ket_qua" / "ppj_v1")
    ap.add_argument("--ra", type=Path, default=RA_MAC_DINH)
    a = ap.parse_args()
    if a.lenh == "goi":
        a.ra.mkdir(parents=True, exist_ok=True)
        print(dong_goi(a.data, a.ra))
        return
    user = ten_tai_khoan()
    if a.lenh == "upload":
        with tempfile.TemporaryDirectory() as d:
            dong_goi(a.data, Path(d))
            Path(d, "dataset-metadata.json").write_text(json.dumps(
                {"title": DATASET, "id": f"{user}/{DATASET}", "licenses": [{"name": "other"}]}), encoding="utf-8")
            if kaggle("datasets", "status", f"{user}/{DATASET}", check=False).returncode == 0:
                print(kaggle("datasets", "version", "-p", d, "-m", time.strftime("cap nhat %Y-%m-%d %H:%M")).stdout)
            else:
                print(kaggle("datasets", "create", "-p", d).stdout)  # mặc định riêng tư
        return
    for i in range(SO_PHAN):
        ten = f"{KERNEL}{i}"
        if a.lenh == "run":
            with tempfile.TemporaryDirectory() as d:
                ma = (HERE / "chay_hai_loi.py").read_text(encoding="utf-8")
                assert ma.count("PHAN, SO_PHAN = 0, 1") == 1
                Path(d, "chay_hai_loi.py").write_text(ma.replace("PHAN, SO_PHAN = 0, 1", f"PHAN, SO_PHAN = {i}, {SO_PHAN}"),
                                                      encoding="utf-8")
                Path(d, "kernel-metadata.json").write_text(json.dumps({
                    "id": f"{user}/{ten}", "title": ten, "code_file": "chay_hai_loi.py", "language": "python",
                    "kernel_type": "script", "is_private": "true", "enable_gpu": "false", "enable_internet": "false",
                    "dataset_sources": [f"{user}/{DATASET}"], "competition_sources": [], "kernel_sources": []}), encoding="utf-8")
                print(kaggle("kernels", "push", "-p", d).stdout.strip())
        elif a.lenh == "status":
            print(kaggle("kernels", "status", f"{user}/{ten}", check=False).stdout.strip())
        else:
            a.ra.mkdir(parents=True, exist_ok=True)
            print(kaggle("kernels", "output", f"{user}/{ten}", "-p", str(a.ra), check=False).stdout.strip()[-200:])


if __name__ == "__main__":
    main()
