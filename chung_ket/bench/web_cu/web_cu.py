"""Bản web đang nộp (lõi vòng loại) trên một đề, với đúng thông số trình duyệt gửi đi. Chạy trong giac_so_do/ của bản web.

python web_cu.py <đề.json> <chế độ> <giây mỗi sơ đồ> <số sơ đồ thử>   in một dòng KQ, chấm bằng bộ kiểm độc lập
"""
import dataclasses, json, sys, time
from pathlib import Path

sys.path[:0] = [".", str(Path(__file__).resolve().parents[1] / "ba_huong")]
from kiem_ck import kiem
from giac.doc_de import ket_qua_nop
from web import app as web

f, huong, giay, lan = sys.argv[1:5]
de, t = json.load(open(f)), time.time()
try:
    phien = web._xu_ly_chay_ke_hoach({"de": de, "ten_file": Path(f).stem, "huong": huong, "giay_moi_so_do": float(giay), "so_lan_giac": int(lan),
                                      "song_song_so_do": 2, "dung_uoc_tinh_thong_minh": True})[0]
    so_do = []
    for r in phien.ds_ty_le:
        vt = [dataclasses.asdict(v) for v in phien.da_giac[r].vi_tri]
        sd, dinh = web._dung_so_do_tu_vi_tri(r, vt, phien.rap_cat, phien.cfg_chay)
        so_do.append((*phien.ke_hoach[r], [(*reversed(v.ma.split("|", 1)), v.goc, d) for v, d in zip(sd.vi_tri, dinh)]))
    z = kiem(de, ket_qua_nop(phien.rap_cat, huong, so_do), huong)
    kq = [round(z["hieu_suat"], 4) if z["dat"] else None, z["dat"], round(z["vai_m"], 3), round(time.time() - t, 1), str(z["loi"][:1])[:100]]
except Exception as e:
    kq = [None, False, None, round(time.time() - t, 1), repr(e)[:200]]
print("KQ", json.dumps(["web", ["ke", Path(f).stem, {"tu_do": "free", "moi_bo": "set_way", "mot_chieu": "one_way"}[huong], giay, lan], kq], ensure_ascii=False), flush=True)
# chạy lại sau khi đổi tên thư mục
