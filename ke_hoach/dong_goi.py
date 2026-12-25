"""Đóng gói giao diện và đơn mẫu thành một file HTML xem được không cần máy chủ (bản xem thử, chỉ đọc).

Chạy: python -m ke_hoach.dong_goi ra.html
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ke_hoach.server import DON_MAU, STATIC, cau_hinh, doc_json
from ke_hoach.don import MAU, doc_mau


def du_lieu() -> dict[str, object]:
    """Trả lời dựng sẵn cho mọi đường dẫn GET mà trang cần."""
    ra: dict[str, object] = {"/api/cau-hinh": cau_hinh(), **{f"/api/mau/{m}": doc_mau(m) for m in MAU}}
    ds = []
    for tm in sorted(p.parent for p in DON_MAU.glob("*/job.json")):
        j, kq = doc_json(tm / "job.json"), doc_json(tm / "ket_qua.json")
        d = f"/api/jobs/{j['id']}"
        t = min((p for p in kq["phuong_an"] if p["id"] not in ("rieng", "kho")), key=lambda p: p["tong_vai_m"] + p["so_lan_cat"] * j["don"]["cai_dat"].get("gia_cat_m", 1))
        ds.append({**{k: j[k] for k in ("id", "ten", "tao_luc", "trang_thai", "tong_bo", "so_co")}, "mau": True,
                   "tom_tat": {k: t[k] for k in ("tong_vai_m", "so_lan_cat", "do_phu")}})
        ra[d] = {**{k: j[k] for k in ("id", "ten", "tao_luc", "trang_thai", "loi", "canh_bao", "don", "giay_toi_da")}, "mau": True,
                 "vi_tri_cho": 0, "tien_do": 1, "giay_da_chay": round(j["ket_thuc"] - j["bat_dau"], 1), "buoc": "", "ket_qua": kq}
        ra[f"{d}/don.json"] = doc_json(tm / "don.json")
        for f in (tm / "so-do").glob("*.json"):
            ra[f"{d}/so-do/{f.name}"] = doc_json(f)
    ra["/api/jobs"] = ds
    return ra


MO_TA = ('<meta name="claude:search" content="Bản xem thử công cụ lập kế hoạch cắt vải: chọn số lần cắt, số lớp và sơ đồ xếp rập '
         'cho một đơn quần nhiều cỡ. Người xem so các phương án ít vải và ít lần cắt, phóng to từng sơ đồ. Fabric cut plan, marker making.">')

GOI = """window.XEM_THU = true;
const DU_LIEU = JSON.parse(document.getElementById('du-lieu').textContent);
async function goi(duongDan, tuyChon) {
  const d = DU_LIEU[decodeURIComponent(duongDan)];
  if (d === undefined || (tuyChon && tuyChon.method && tuyChon.method !== 'GET')) {
    const loi = new Error('Bản xem thử không có phần này.');
    loi.ma = 404;
    throw loi;
  }
  return JSON.parse(JSON.stringify(d));
}"""


def dong_goi() -> str:
    """Nhúng CSS, JS và dữ liệu vào index.html."""
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    html = re.sub(r'<link[^>]*href="/static/style\.css"[^>]*>',
                  lambda _: f"<style>\n{(STATIC / 'style.css').read_text(encoding='utf-8')}\n</style>", html)
    dl = json.dumps(du_lieu(), ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")

    def js(m: re.Match) -> str:
        if m[1] == "goi.js":
            return f'<script type="application/json" id="du-lieu">{dl}</script>\n<script>\n{GOI}\n</script>'
        return f"<script>\n{(STATIC / m[1]).read_text(encoding='utf-8')}\n</script>"

    html = re.sub(r'<script[^>]*src="/static/([\w-]+\.js)"[^>]*></script>', js, html)
    html = html.replace("</title>", "</title>\n" + MO_TA, 1)
    if "/static/" in re.sub(r"<script.*?</script>", "", html, flags=re.S):
        raise SystemExit("còn file ngoài chưa được nhúng")
    return html


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(dong_goi(), encoding="utf-8")
