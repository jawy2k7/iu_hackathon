#!/usr/bin/env python3
"""Pipeline chạy trên Kaggle CPU (kernel script, chạy nền, không cần máy cá nhân bật).

Các bước, bật/tắt qua RUN:
- train: sinh dữ liệu rot -> train prior xoay -> build lại harness -> sinh dữ liệu cfg -> train cả hai.
- ab: so A/B ở mức khối (bin/harness) trên file holdout, nhiều biến thể key=value. Một dict hoặc danh sách
  dict (mỗi dict có "tag"); shard k chạy các file holdout từ k*files; kết quả từng lượt ở ab_<tag>.jsonl.
- bench: solver đầy đủ trên các file benchmark, mỗi biến thể cờ dòng lệnh x mỗi seed (tùy chọn kèm bản cũ).

Đầu vào (dataset riêng tư do ml/kaggle/push.py tải lên): src.zip (solver_cpp + solver_cpp_old) và train.zip.
Đầu ra: /kaggle/working/results/ (log.txt, ab.txt, bench_*.txt; khi train: ml_trees.inc, models/, data/).
Chỉnh RUN bên dưới rồi `push.py run` để đổi thí nghiệm.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

SHARD = (0, 1)  # (k, n): kernel này chạy file thứ i với i % n == k; push.py run --shard k/n ghi đè dòng này
RUN = {
    "require": ["src/shape.hpp:max_tilt_deg", "src/tiling.hpp:target_tiles", "src/pairs.hpp:has_spoon", "ml/kaggle/curved_312_ids.json"],  # "file" hoặc "file:chuỗi" chỉ có trong bản mã nguồn cần chạy
    "train": None,  # ví dụ {"rot_step": 1, "rot_secs": 6, "cfg_step": 2, "cfg_offset": 1, "cfg_secs": 8, "seeds": 2}
    # 10/12: ab 4 biến thể x 40 file; bench plain/periodic/pairs/all x 2 seed (kernel nesting-lgbm-pipeline).
    # 11/12: bench pairs/all x 3 seed sau khi sửa phần thò của khối tuần hoàn (cùng kernel).
    # 11/12: gộp nhóm 2/3/4 mảnh, ab + bench (kernel nesting-groups-ab): trung tính.
    # 12/12: cả 1000 file train, cấu hình mặc định, 4 kernel nesting-full-{0..3} (--shard k/4): 18.620 bộ.
    # 12/12: như trên với bản chạy lại nhiều lượt (v2, 12 pole), kernel nesting-v2-0 (1/4 số file): +4 bộ so với baseline, đã gỡ.
    # 12/12: v3 = 24 pole + 92% thời gian cho khối, 4 kernel nesting-v3-{0..3}: 18.756 bộ (+136).
    # 14/12: v4 = v3 + giữ pool nghiệm gần khả thi (pool_tries 20) + noimp 100, 4 kernel nesting-v4-{0..3}: 18.781 bộ (+25 so với v3).
    # 14/12: v4 + --tile-frac 0.97 (biến thể tf97), kernel nesting-v4tf-0 (1/4 số file), so cặp với nesting-v4-0: +11 bộ (hơn 11 file, kém 0).
    # 14/12: chiều dài khối mục tiêu 800/600/400 mm (--tile-mm), 125 file (--shard 1/8), kernel nesting-tile-{800,600,400}: chưa chạy (hàng đợi dừng khi tắt phiên).
    # 15/12: v5 = v4 + --tile-frac 0.97 (biến thể tf97), 4 kernel nesting-v5-{0..3}; tf97 + --tile-mm 600 trên --shard 1/8, kernel nesting-v5t600-1.
    # 15/12: mã có poly_poly nhanh hơn; tf97 đối chứng nesting-v6c-2, tf97 + --paired-share 0.75 nesting-v6p-0,
    #        tf97 + --stage-a 0.65 nesting-v6a-1, huấn luyện lại LightGBM + tf97 trên --shard 3/8 nesting-ml2-3.
    # 16/12: best-of-N seed (có đáng chạy nhiều lượt độc lập / GPU không): 40 file holdout x 2 biến thể,
    #        40 s x 32 seed và 160 s x 8 seed, 4 kernel nesting-bestn-{0..3} (--shard k/4, mỗi kernel 10 file).
    # 16/12 (bản mới <= 8°): khóa max_tilt=8°, ghép cặp vi nghiêng ±8° + lồng hốc lõm, tối ưu AABB phẳng + row_w_,
    #        trượt cài răng lược khối + rot180, mục tiêu giai đoạn B (n+1), tile-frac 0.97: 5 kernel nesting-8deg-{0..4} (--shard k/5).
    # 16/12 (spoon <= 8°): chạy riêng 312 file có dải cong (conv < 0.60) với spoon-stacking + slab_envelope: nesting-spoon-{0..4}.
    "ab": None,
    "bench": {
        "secs": 100, "threads": 4, "seeds": [1], "old": False, "files": "ml/kaggle/curved_312_ids.json", "chunk": 20,
        "max_tilt": 8.0,
        "variants": {"spoon8": ["--max-tilt", "8"]},
    },
}
WORK = Path("/kaggle/working/work")
RESULTS = Path("/kaggle/working/results")
LOG = RESULTS / "log.txt"
T0 = time.time()


def log(msg: str) -> None:
    """In và ghi log có mốc thời gian."""
    line = f"[{(time.time() - T0) / 60:6.1f} min] {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def sh(cmd: list[str] | str, cwd: Path | None = None, env: dict | None = None, out: Path | None = None) -> None:
    """Chạy lệnh, dừng cả pipeline nếu lỗi; stdout ghi vào log (và file `out` nếu có)."""
    log(f"$ {cmd if isinstance(cmd, str) else ' '.join(map(str, cmd))}")
    p = subprocess.run(cmd, cwd=cwd, env={**os.environ, **(env or {})}, shell=isinstance(cmd, str),
                       capture_output=True, text=True)
    text = (p.stdout or "") + (p.stderr or "")
    with LOG.open("a", encoding="utf-8") as f:
        f.write(text[-20000:] + "\n")
    if out is not None:
        out.write_text(p.stdout or "", encoding="utf-8")
    print(text[-3000:], flush=True)
    if p.returncode != 0:
        raise SystemExit(f"command failed ({p.returncode})")


def find_input(name: str, marker: str) -> Path:
    """Tìm thư mục chứa `marker` trong /kaggle/input; giải nén `name`.zip nếu Kaggle chưa giải nén."""
    def shallowest(root: Path) -> Path | None:
        hits = sorted(root.rglob(marker), key=lambda p: len(p.parts))
        return hits[0].parent if hits else None

    root = Path("/kaggle/input")
    if (hit := shallowest(root)) is not None:
        return hit
    for z in root.rglob(f"{name}.zip"):
        dest = WORK / name
        with zipfile.ZipFile(z) as zf:
            zf.extractall(dest)
        if (hit := shallowest(dest)) is not None:
            return hit
    raise SystemExit(f"không tìm thấy {marker} hay {name}.zip trong /kaggle/input")


def build(solver: Path) -> None:
    """Build nest + harness; thử -static trước, ảnh Linux thiếu thư viện tĩnh thì bỏ."""
    try:
        sh(["sh", "build.sh", "--ml"], cwd=solver)
    except SystemExit:
        sh(["sh", "build.sh", "--ml"], cwd=solver, env={"STATIC": ""})


def train(cfg: dict, solver: Path, train_dir: Path, jobs: str) -> None:
    """Sinh dữ liệu, huấn luyện 2 mô hình LightGBM, gom kết quả."""
    ml, py = solver / "ml", sys.executable
    sh([py, "gen_data.py", "rot", "--data", str(train_dir), "--secs", str(cfg["rot_secs"]),
        "--step", str(cfg["rot_step"]), "--jobs", jobs], cwd=ml)
    sh([py, "train.py", "--rot-only"], cwd=ml)
    build(solver)
    sh([py, "gen_data.py", "cfg", "--data", str(train_dir), "--secs", str(cfg["cfg_secs"]), "--seeds",
        str(cfg["seeds"]), "--step", str(cfg["cfg_step"]), "--offset", str(cfg["cfg_offset"]), "--ml", "--jobs", jobs],
       cwd=ml)
    sh([py, "train.py"], cwd=ml, out=RESULTS / "train_stdout.txt")
    build(solver)
    sh([py, "check_export.py", str(train_dir / "set_000000.json"), str(train_dir / "set_000611.json")], cwd=ml)
    shutil.copy(solver / "src" / "ml_trees.inc", RESULTS)
    shutil.copy(ml / "report.json", RESULTS)
    shutil.copytree(ml / "models", RESULTS / "models", dirs_exist_ok=True)
    shutil.copytree(ml / "data", RESULTS / "data", dirs_exist_ok=True)
    log("training done")


def bench(cfg: dict, solver: Path, train_dir: Path) -> None:
    """Solver đầy đủ: mỗi biến thể x mỗi seed, kết quả từng lượt ở bench_<tên>_s<seed>.txt."""
    py = sys.executable
    variants = [(name, solver / "bin" / "nest", flags) for name, flags in cfg["variants"].items()]
    if cfg.get("old"):
        old = WORK / "code" / "solver_cpp_old"
        old_bin = old / "nest_old"
        try:
            sh(f"g++ -std=c++17 -O2 -pthread -static -o {old_bin} {old}/src/*.cpp")
        except SystemExit:
            sh(f"g++ -std=c++17 -O2 -pthread -o {old_bin} {old}/src/*.cpp")
        variants.insert(0, ("old", old_bin, []))
    if cfg["files"] == "all":
        all_f = sorted(train_dir.glob("set_*.json"))
    elif isinstance(cfg["files"], str) and (solver / cfg["files"]).exists():
        import json
        ids = json.loads((solver / cfg["files"]).read_text(encoding="utf-8"))
        all_f = [train_dir / f"set_{i:06d}.json" for i in ids]
    else:
        all_f = [train_dir / f"set_{i:06d}.json" for i in cfg["files"]]
    files = [str(f) for i, f in enumerate(all_f) if i % SHARD[1] == SHARD[0]]
    chunk = cfg.get("chunk") or max(1, len(files))  # ghi kết quả theo từng phần: kernel quá 12 giờ vẫn giữ được phần đã xong
    for seed in cfg["seeds"]:
        for name, solver_bin, flags in variants:
            for j in range(0, len(files), chunk):
                part = f"_p{j // chunk:02d}" if chunk < len(files) else ""
                try:  # một phần lỗi thì ghi log và chạy tiếp các phần sau
                    tilt_args = ["--max-tilt", str(cfg["max_tilt"])] if cfg.get("max_tilt") is not None else []
                    sh([py, str(solver / "tools" / "bench.py"), *files[j:j + chunk], "--solver", str(solver_bin),
                        "--out", str(WORK / f"bench_{name}_s{seed}"), "--time", str(cfg["secs"]), "--jobs", "1",
                        *tilt_args, "--", "--threads", str(cfg["threads"]), "--seed", str(seed), *flags],
                       out=RESULTS / f"bench_{name}_s{seed}{part}.txt")
                except SystemExit as e:
                    log(f"bench {name} s{seed}{part} failed: {e}")
    log("bench done")


def main() -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    jobs = str(os.cpu_count() or 4)
    log(f"cpu_count={jobs}, SHARD={SHARD}, RUN={RUN}")
    src_root = find_input("src", "build.sh").parent       # .../solver_cpp/build.sh -> thư mục cha
    train_dir = find_input("train", "set_000000.json")
    shutil.copytree(src_root, WORK / "code", dirs_exist_ok=True)  # bản ghi được (input chỉ đọc)
    solver = WORK / "code" / "solver_cpp"
    for req in RUN.get("require", []):  # dataset mã nguồn có thể còn là phiên bản cũ ngay sau khi tải lên
        rel, _, needle = req.partition(":")
        p = solver / rel
        if not p.exists() or (needle and needle not in p.read_text(encoding="utf-8")):
            raise SystemExit(f"thiếu {req}: dataset mã nguồn chưa phải bản mới, push lại sau vài phút")
    build(solver)
    sh([str(solver / "bin" / "harness"), str(train_dir / "set_000611.json"), "1", "1", "1", "ml=1"])  # smoke test

    if RUN["train"]:
        train(RUN["train"], solver, train_dir, jobs)
    if RUN["ab"]:
        abs_ = RUN["ab"] if isinstance(RUN["ab"], list) else [{"tag": "", **RUN["ab"]}]
        for ab in abs_:
            name = f"ab_{ab['tag']}" if ab["tag"] else "ab"
            sh([sys.executable, "ab_test.py", "--data", str(train_dir), "--variants", *ab["variants"],
                "--files", str(ab["files"]), "--first", str(SHARD[0] * ab["files"]), "--secs", str(ab["secs"]),
                "--seeds", str(ab["seeds"]), "--field", ab["field"], "--jobs", jobs,
                "--raw", str(RESULTS / f"{name}.jsonl")], cwd=solver / "ml", out=RESULTS / f"{name}.txt")
        sh([sys.executable, "best_of_n.py", *sorted(map(str, RESULTS.glob("ab*.jsonl")))], cwd=solver / "ml",
           out=RESULTS / "best_of_n.txt")
    if RUN["bench"]:
        bench(RUN["bench"], solver, train_dir)
    log("all done")


if __name__ == "__main__":
    main()
