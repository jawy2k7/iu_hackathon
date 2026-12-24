"""So các cấu hình của lõi `nest so-do` trên cùng sơ đồ, cùng máy: mỗi đơn lấy một cách ghép cỡ dài gần hết bàn.

    GOC=mihu python thu_ml/do_xep.py /tmp/co_cau --tap train --moi-buoc 6 --manh 0/20 --huong tu_do --giay 10 --luong 2 --song-song 2 \
        --bien '{"tat": {"SA_XEM": -1}, "m1": {"SA_XEM": 1}}' --ra kq.csv
Khóa SA_, GLS_ là biến môi trường, còn lại là cờ của lõi. Mỗi bản vẽ đều qua `src.so_do.kiem_tra`.
"""
from __future__ import annotations
import argparse, csv, json, os, random, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sinh_mau import GOC, boc  # noqa: E402
from ke_hoach.don import dien_tich_bo, tran_cat  # noqa: E402
from src.ghep_cpp import tim_hoac_build_cpp  # noqa: E402
from src.so_do import kiem_tra  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("thu_muc", type=Path); ap.add_argument("--tap", default="train"); ap.add_argument("--moi-buoc", type=int, default=1); ap.add_argument("--dich", type=int, default=0)
    ap.add_argument("--manh", default="0/1"); ap.add_argument("--huong", default=""); ap.add_argument("--giay", type=float, default=10); ap.add_argument("--luong", type=int, default=2)
    ap.add_argument("--song-song", type=int, default=2); ap.add_argument("--hat", type=int, default=1); ap.add_argument("--bien", required=True); ap.add_argument("--ra", type=Path, required=True)
    a = ap.parse_args()
    nest = tim_hoac_build_cpp()
    dons = [d for f in sorted((a.thu_muc / "orders").glob("*.json")) if (d := json.loads(f.read_text(encoding="utf-8")))["meta"]["split"] in a.tap.split(",")]
    i, n = map(int, a.manh.split("/"))
    bien = json.loads(Path(a.bien[1:]).read_text() if a.bien[0] == "@" else a.bien)
    viec = []
    for d in dons[a.dich::a.moi_buoc][i::n]:
        cd, S = d["cai_dat"], d["rap"]["sizes"]
        A, Q, rd = [dien_tich_bo(s["pieces"]) for s in S], [c["so_luong"] for c in d["co"]], random.Random("xep-" + d["meta"]["id"])
        tran, D = [min(cd["max_bo"], tran_cat(q, cd)) for q in Q], cd["dai_ban_mm"] - cd["dau_ban_mm"]
        ds = [v for _ in range(200) if (v := boc(rd, A, Q, tran, cd["kho_mm"], D, cd["max_bo"]))]
        v = next((v for v in ds if sum(x * y for x, y in zip(v, A)) > 0.7 * cd["kho_mm"] * D and sum(k > 0 for k in v) > 1), ds[0])
        don = {"W": cd["kho_mm"], "huong": a.huong or cd["huong"], "sizes": [{"size": s["size"], "pieces": s["pieces"], "sets": m} for s, m in zip(S, v) if m]}
        for h in range(1, a.hat + 1):
            b = list(bien.items()); random.Random(f"{d['meta']['id']}{h}").shuffle(b)
            viec += [(d["meta"], don, v, h, t, th) for t, th in b]

    def lam(x):
        m, don, v, h, t, th = x
        co = [y for k, z in th.items() if k.startswith("-") for y in (k, str(z))]
        with tempfile.TemporaryDirectory() as tam:
            f, g = Path(tam) / "v.json", Path(tam) / "r.json"
            f.write_text(json.dumps(don), encoding="utf-8")
            r = subprocess.run([nest, "so-do", str(f), str(g), "--time", str(a.giay), "--threads", str(a.luong), "--seed", str(h), *co], capture_output=True, text=True,
                               env={**os.environ, **{k: str(z) for k, z in th.items() if not k.startswith("-")}})
            if r.returncode or not g.exists():
                return [m["id"], m["nhom"], don["huong"], "-".join(map(str, v)), h, t, "", "", 0]
            kq = json.loads(g.read_text(encoding="utf-8"))
        b = kiem_tra(don, kq)
        return [m["id"], m["nhom"], don["huong"], "-".join(map(str, v)), h, t, round(b["length"], 2), round(100 * b["density"], 3), int(b["valid"])]

    with a.ra.open("w", newline="") as fh, ThreadPoolExecutor(a.song_song) as ex:
        w = csv.writer(fh); w.writerow(["id", "nhom", "huong", "vec", "hat", "bien", "dai", "phu", "ok"])
        for t in as_completed([ex.submit(lam, x) for x in viec]):
            w.writerow(t.result()); fh.flush()


if __name__ == "__main__":
    main()
