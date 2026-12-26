"""Đo nhiều cách chạy trên nhiều file bằng nhiều máy song song (GitHub Actions, xem .github/workflows/do-chung-ket.yml).

    python bench/run.py run 3/20 --data đường_dẫn_bộ_dữ_liệu   # máy số 3 trong 20 máy, in các dòng KQ,...
    python bench/run.py report ket_qua.txt                      # gộp các dòng KQ,... của mọi máy thành bảng

Danh sách phép đo ở bench/jobs.json. Mọi cách chạy của cùng một file và seed nằm trên cùng một máy, để so sánh không lệch vì máy khác nhau.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
LINE = re.compile(r"(ĐẠT|LỖI) ([\d.]+)% ([\d.]+) m.*\| ([\d.]+) s")
NONE = ("LỖI", 0.0, 0.0, 0.0)
CORES = ["solver_cpp/bin/nest_pgo", "chung_ket/engine/nester"]


def units(spec: list[dict], data: Path) -> list[tuple[dict, Path, int]]:
    """Mọi cặp (phép đo, file, seed), việc nặng đứng trước."""
    out = [(e, f, s) for e in spec for f in sorted(data.glob(e["files"])) for s in range(1, e["seeds"] + 1)]
    return sorted(out, key=lambda u: -weight(u[0]))


def weight(e: dict) -> float:
    return sum(v["seconds"] for v in e["ways"].values())


def share(spec: list[dict], data: Path, index: int, count: int) -> list[tuple[dict, Path, int]]:
    """Phần việc của một máy: mỗi việc giao cho máy đang nhận ít giờ nhất."""
    load, mine = [0.0] * count, []
    for u in units(spec, data):
        k = load.index(min(load))
        load[k] += weight(u[0])
        if k == index:
            mine.append(u)
    return mine


def checkout(ref: str | None) -> Path:
    """Thư mục chứa mã ở commit `ref`, lõi đã biên dịch. Không ghi ref thì dùng mã đang có."""
    if not ref:
        return REPO
    root = REPO.parent / f"ref_{ref}"
    if not root.exists():
        subprocess.run(["git", "-C", REPO, "worktree", "add", "--detach", root, ref], check=True)
        same = subprocess.run(["git", "-C", REPO, "diff", "--quiet", ref, "HEAD", "--", "solver_cpp/src", "chung_ket/engine"]).returncode == 0
        if same:
            for core in CORES:
                (root / core).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(REPO / core, root / core)
        else:
            subprocess.run(["sh", root / "chung_ket/build.sh"], check=True)
    return root


def run(spec: list[dict], data: Path, index: int, count: int):
    for e, file, seed in share(spec, data, index, count):
        for name, way in e["ways"].items():
            root = checkout(way.get("ref"))
            args = [a.replace("{root}", str(root)) for a in way["args"].split()]
            cmd = [sys.executable, *args, "--seed", str(seed), "--time", str(way["seconds"]), str(file)]
            done = subprocess.run(cmd, cwd=root / "chung_ket", capture_output=True, text=True, env={**os.environ, **way.get("env", {})})
            text, found = done.stdout, LINE.search(done.stdout)
            if not found:
                print(text, done.stderr[-2000:], sep="\n", flush=True)
            status = "LỖI" if not found or "LỖI" in text else "ĐẠT"
            print("KQ", e["name"], file.stem, seed, name, status, *(found.groups()[1:] if found else ("0", "0", "0")), sep=",", flush=True)


def report(text: str):
    rows = defaultdict(dict)
    order = defaultdict(dict)
    for line in re.findall(r"KQ,(.*)", text):
        exp, file, seed, way, status, eff, fabric, sec = line.strip().split(",")
        rows[exp][file, seed, way] = status, float(eff), float(fabric), float(sec)
        order[exp][way] = None
    for exp, got in rows.items():
        ways = list(order[exp])
        pairs = sorted({(f, s) for f, s, _ in got if all(got.get((f, s, w), NONE)[2] for w in ways)})
        bad = [k for k, v in got.items() if v[0] != "ĐẠT"]
        print(f"\n{exp}: {len(pairs)} cặp file và seed, {len(bad)} lỗi {bad[:3] or ''}")
        if not pairs:
            continue
        for f in sorted({f for f, _ in pairs}):
            seeds = [s for g, s in pairs if g == f]
            print(f"  {f:22s}", *(f"{sum(got[f, s, w][1] for s in seeds) / len(seeds):8.3f}" for w in ways))
        for w in ways:
            v = [got[f, s, w] for f, s in pairs]
            gain = [got[f, s, w][1] - got[f, s, ways[0]][1] for f, s in pairs]
            files = {f: sum(g for g, (h, _) in zip(gain, pairs) if h == f) for f, _ in pairs}
            pooled = sum(x[1] * x[2] for x in v) / sum(x[2] for x in v)
            print(f"  {w:16s} gộp {pooled:.3f}%  hơn {ways[0]} {sum(gain) / len(gain):+.3f} điểm, "
                  f"thắng {sum(g > 0 for g in files.values())}/{len(files)} file, {max(x[3] for x in v):.0f} s")


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = a.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("part", help="số thứ tự máy / số máy, ví dụ 3/20")
    r.add_argument("--data", type=Path, required=True)
    r.add_argument("--jobs", type=Path, default=HERE / "jobs.json")
    sub.add_parser("report").add_argument("files", nargs="+", type=Path)
    o = a.parse_args()
    if o.cmd == "report":
        report("\n".join(f.read_text(encoding="utf-8") for f in o.files))
    else:
        index, count = map(int, o.part.split("/"))
        run(json.loads(o.jobs.read_text(encoding="utf-8")), o.data.resolve(), index, count)


if __name__ == "__main__":
    main()
