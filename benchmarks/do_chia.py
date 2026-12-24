"""Đo riêng bộ chia đơn (không xếp rập): so tiền theo mô hình của CP-SAT (`BoChon.chon`) và `nest chia`.

Mô hình: dài(v) = 200 mm + Σ A[s]/(W·0,84)·v[s]. Chỉ lấy đơn train.

    python benchmarks/do_chia.py --don /tmp/s/co_cau /tmp/s/xuong --moi 30 --cach cp1,chia1 --ra kq.json
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ke_hoach import tron_co as T  # noqa: E402
from ke_hoach.don import dien_tich_bo, doc_don, tran_cat  # noqa: E402


def doc_train(thu_muc: Path, so: int) -> list[Path]:
    """Lấy `so` đơn train rải đều trong thư mục."""
    ds = [f for f in sorted((thu_muc / "orders").glob("*.json")) if json.loads(f.read_text("utf-8"))["meta"]["split"] == "train"]
    return ds[:: max(1, len(ds) // so)][:so]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--don", nargs="+", type=Path, default=[Path("/tmp/s/co_cau"), Path("/tmp/s/xuong")])
    ap.add_argument("--moi", type=int, default=30, help="số đơn mỗi thư mục")
    ap.add_argument("--file", nargs="*", type=Path, help="đo đúng các file này")
    ap.add_argument("--cach", default="cp1,cp2.5,chia0.3,chia1,chia2.5", help="cp<giây>[x<luồng>] hoặc chia<giây>")
    ap.add_argument("--ra", type=Path, required=True)
    a = ap.parse_args()
    nest = Path(__file__).resolve().parents[1] / "solver_cpp/bin/nest"
    ket: dict[str, dict] = json.loads(a.ra.read_text("utf-8")) if a.ra.exists() else {}
    for f in a.file or [f for d in a.don for f in doc_train(d, a.moi)]:
        don = doc_don(json.loads(f.read_text("utf-8")))
        cd = don["cai_dat"]
        Q = [s["sets"] for s in don["sizes"]]
        mh = T.MoHinhDai.__new__(T.MoHinhDai)
        mh.a, mh.b = 200.0, [dien_tich_bo(s["pieces"]) / cd["kho_mm"] / 0.84 for s in don["sizes"]]
        gia = 1000.0 * cd["gia_cat_m"]
        tren = [tran_cat(q, cd) for q in Q]
        dong = ket.setdefault(f.stem, {"thu_muc": f.parts[-3], "S": len(Q), "tong": sum(Q), "cach": {}})
        for c in a.cach.split(","):
            t0 = time.monotonic()
            bo = T.BoChon(Q, tren, cd, gia, 2)
            if c.startswith("cp"):
                giay, _, luong = c[2:].partition("x")
                bo.luong = int(luong or 2)
                ds = [bo.chon(mh, {}, set(), float(giay))]
            else:
                with tempfile.TemporaryDirectory() as tam:
                    vao, ra = Path(tam) / "v.json", Path(tam) / "r.json"
                    vao.write_text(json.dumps({"Q": Q, "tren": tren, "a": mh.a, "b": mh.b, "e": cd["dau_ban_mm"],
                                               "D": bo.D, "gia_cat": gia, **{k: cd[k] for k in (
                                                   "max_lop", "min_lop", "lop_chan", "max_bo", "max_lan_cat")}}), "utf-8")
                    subprocess.run([nest, "chia", vao, ra, "--time", c[4:], "--threads", "2"], check=True, timeout=60)
                    ds = [[(tuple(v), p) for v, p in kh] for kh in json.loads(ra.read_text("utf-8"))["ke_hoach"]]
            ds = [k for k in ds if k]
            for kh in ds:  # kiểm độc lập mọi kế hoạch
                cat = [sum(v[s] * p for v, p in kh) for s in range(len(Q))]
                assert all(q <= x <= t for q, x, t in zip(Q, cat, tren)), (f.stem, c, cat, Q)
                assert bo.so_lan(kh) is not None and bo.so_lan(kh) <= cd["max_lan_cat"], (f.stem, c, kh)
                assert all(sum(v) <= cd["max_bo"] and mh(v) <= bo.D * 1.005 + 0.5 for v, _ in kh), (f.stem, c, kh)
            tot = min(ds, key=lambda k: bo.chi_phi(k, mh), default=None)
            dong["cach"][c] = {"tien_m": bo.chi_phi(tot, mh) / 1000 if tot else None, "lan": bo.so_lan(tot) if tot else None,
                               "so_kh": len(ds), "giay": round(time.monotonic() - t0, 2)}
        a.ra.write_text(json.dumps(ket), "utf-8")
        print(f.stem, len(Q), sum(Q), {c: (x["tien_m"] and round(x["tien_m"], 1), x["lan"]) for c, x in dong["cach"].items()}, flush=True)


if __name__ == "__main__":
    main()
