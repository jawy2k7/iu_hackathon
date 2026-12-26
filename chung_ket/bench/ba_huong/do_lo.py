"""Chia viec.txt cho nhiều máy. Mỗi dòng: <số nhân> [KH_TÊN=giá trị ...] <phép đo của mot.py>; mọi bản trong ban.json chạy dòng đó liền nhau trên cùng nhân.

python do_lo.py liet_ke                              in danh sách mã phải dựng và danh sách phần việc cho workflow
python do_lo.py <phần> <thư mục chứa các bản> [phút]  chạy một phần, hết giờ thì thôi nhận dòng mới
"""
import json, os, subprocess as sp, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Empty, Queue

O = Path(__file__).resolve().parent
ban = json.loads((O / "ban.json").read_text())
MAY = ban.pop("_may", 20)
viec = [x.split() for x in (O / "viec.txt").read_text().splitlines() if x.strip()]
if sys.argv[1] == "liet_ke":
    print("ma=" + json.dumps(sorted({b["ma"] for b in ban.values()})))
    print("phan=" + json.dumps(list(range(min(MAY, len(viec))))))
    sys.exit()
phan, goc, het = int(sys.argv[1]), Path(sys.argv[2]).resolve(), time.time() + 60 * float(sys.argv[3] if len(sys.argv) > 3 else 300)


def chay(i, dong, nhan):
    rieng = dict(x.split("=", 1) for x in dong if x.startswith("KH_"))  # biến môi trường riêng của dòng này
    dong = [x for x in dong if not x.startswith("KH_")]
    ten = rieng["KH_BAN"].split(",") if "KH_BAN" in rieng else list(ban)[: 1 if dong[0] == "mau" else None]  # KH_BAN: dòng này chỉ đo các bản đó; "mau" chỉ khảo sát bản gốc
    for b in ten[i % len(ten):] + ten[: i % len(ten)]:
        env = {**os.environ, **ban[b].get("env", {}), **rieng, "BAN": "|".join([b, *([rieng["KH_C"]] if "KH_C" in rieng else [])]), "PYTHON_CPU_COUNT": str(len(nhan.split(",")))}
        r = sp.run(["taskset", "-c", nhan, sys.executable, str(O / "mot.py"), *dong, *(ban[b].get("ke", []) if dong[0] == "ke" else [])],
                   cwd=goc / ban[b]["ma"] / "chung_ket", env=env, capture_output=True, text=True)
        print(next((x for x in r.stdout.splitlines() if x.startswith("KQ")), f"LOI {b} {dong} {r.stderr[-400:]!r}"), flush=True)


cua = [(i, x) for i, x in enumerate(viec) if i % MAY == phan]
for so in (1, 2, 4):
    q = Queue()
    for i, x in cua:
        if x[0] == str(so):  # dòng "-" chỉ để giữ chỗ, chia đều việc cho các máy
            q.put((i, x[1:]))

    def tho(nhan):
        while time.time() < het:
            try:
                i, x = q.get_nowait()
            except Empty:
                return
            chay(i, x, nhan)

    nhan = {1: ["0", "1", "2", "3"], 2: ["0,1", "2,3"], 4: ["0,1,2,3"]}[so]
    with ThreadPoolExecutor(len(nhan)) as ex:
        list(ex.map(tho, nhan))
