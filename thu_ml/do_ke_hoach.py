"""Đo `ke_hoach` với nhiều cấu hình trên cùng đơn, cùng máy (so từng cặp). Mỗi biến: phần cài đặt ghi đè, khóa KH_ là biến môi trường.

    GOC=mihu python thu_ml/do_ke_hoach.py /tmp/co_cau --tap train --moi-buoc 5 --manh 0/20 --bien '{"goc": {"giay": 60}, "ml": {"giay": 60, "KH_ML": 1}}' --ra kq.csv
"""
from __future__ import annotations
import argparse, csv, json, os, random, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
GOC = Path(os.environ.get("GOC", Path(__file__).resolve().parents[1])).resolve()
sys.path[:0] = [str(GOC), str(GOC / "scripts")]
from do_don_lon import don_cua, don_xuong  # noqa: E402
from ke_hoach.don import dien_tich_bo  # noqa: E402
GIA = 500_000 / 60_000  # mét vải bằng tiền một lần cắt
COT = ["id", "bien", "giay_that", "vai", "lan", "chi_phi", "do_phu", "vong", "xep", "qua_ban", "chon", "ml", "ke_hoach", "loi"]


def mot(d, bai, ten, them, luong):
    dong = {"id": d["id"], "bien": ten}
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory() as tam:
        vao = Path(tam) / "don.json"
        vao.write_text(json.dumps(don_cua(bai, them)), encoding="utf-8")
        r = subprocess.run([sys.executable, "-m", "ke_hoach.chay", str(vao), tam, "--luong", str(luong)], cwd=GOC, capture_output=True, text=True,
                           encoding="utf-8", env={**os.environ, **{k: str(v) for k, v in them.items() if k.startswith("KH_")}})
        dong["giay_that"] = round(time.monotonic() - t0, 1)
        if r.returncode:
            return {**dong, "loi": r.stderr.strip()[-200:].replace("\n", " ")}
        kq = json.loads((Path(tam) / "ket_qua.json").read_text(encoding="utf-8"))
        dem = json.loads((Path(tam) / "tien_do.json").read_text(encoding="utf-8")).get("dem", {})
    pa = [p for p in kq["phuong_an"] if p["so_lan_cat"] <= bai["max_cat"]]
    if not pa:
        return {**dong, "loi": "không có phương án trong giới hạn"}
    p = min(pa, key=lambda p: p["tong_vai_m"] + GIA * p["so_lan_cat"])
    return {**dong, "vai": p["tong_vai_m"], "lan": p["so_lan_cat"], "chi_phi": round(p["tong_vai_m"] + GIA * p["so_lan_cat"], 3), "do_phu": p["do_phu"],
            **{k: (round(v, 1) if isinstance(v, float) else v) for k, v in dem.items()},
            "ke_hoach": " + ".join("/".join(str(s["bo"].get(z["size"], 0)) for z in bai["sizes"]) + f"x{s['tong_lop']}={s['dai_mm']:.0f}" for s in p["so_do"]),
            "loi": r.stderr.strip()[-120:].replace("\n", " ")}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("thu_muc", type=Path); ap.add_argument("--tap", default="train"); ap.add_argument("--moi-buoc", type=int, default=1); ap.add_argument("--dich", type=int, default=0)
    ap.add_argument("--manh", default="0/1"); ap.add_argument("--bien", required=True); ap.add_argument("--luong", type=int, default=2); ap.add_argument("--song-song", type=int, default=2)
    ap.add_argument("--huong", default=""); ap.add_argument("--id", nargs="*"); ap.add_argument("--ra", type=Path, required=True)
    a = ap.parse_args()
    i, n = map(int, a.manh.split("/"))
    cap = [(d, b) for d, b in don_xuong(a.thu_muc, dien_tich_bo) if d["split"] in a.tap.split(",") and (not a.id or d["id"] in a.id)][a.dich::a.moi_buoc][i::n]
    viec = []
    for d, bai in cap:
        if a.huong:
            bai = {**bai, "huong": a.huong}
        bien = list(json.loads(Path(a.bien[1:]).read_text() if a.bien[0] == "@" else a.bien).items())
        random.Random(d["id"]).shuffle(bien)  # không biến nào luôn chạy cùng lúc với một biến khác
        viec += [(d, bai, t, th) for t, th in bien]
    with a.ra.open("w", newline="", encoding="utf-8") as fh, ThreadPoolExecutor(a.song_song) as ex:
        w = csv.DictWriter(fh, fieldnames=COT)
        w.writeheader()
        for t in as_completed([ex.submit(mot, *v, a.luong) for v in viec]):
            w.writerow(t.result())
            fh.flush()


if __name__ == "__main__":
    main()
