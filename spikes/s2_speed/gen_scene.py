"""Sinh dữ liệu chung cho thử nghiệm S2 (Python+Numba so với Rust).

Cả hai bản đọc cùng một file scene.txt nên làm đúng cùng một khối việc:
  - 500 đa giác 20 đỉnh, lấy từ mảnh rập thật trong tập train
    (lấy đều 20 đỉnh rồi thu nhỏ vào hình tròn bán kính 60 mm);
  - thả từng mảnh (góc ngẫu nhiên, x ngẫu nhiên) từ trên xuống tới khi sắp chạm
    mảnh bên dưới, giống xếp gạch: sơ đồ ban đầu hợp lệ và dày, nhiều mảnh sát
    nhau ~1 mm như lúc solver chạy thật;
  - 10.000 bước di chuyển: chọn 1 mảnh, xoay ±0,15 rad, dời ±3 mm.

Chạy:  python3 gen_scene.py [--train ../../../ITHackathon/train] [--n 500] [--steps 10000]

Định dạng scene.txt (số cách nhau bởi khoảng trắng):
  N V L W gap
  N dòng, mỗi dòng 2*V số: đỉnh cục bộ x0 y0 x1 y1 ... (đã dời về trung bình đỉnh)
  N dòng: theta tx ty
  M
  M dòng: chỉ_số_mảnh dtheta dx dy
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import random
import sys

os.environ["S2_PURE"] = "1"  # dùng hàm Python thuần của bench_py để kiểm tra va chạm
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from bench_py import too_close  # noqa: E402

DEFAULT_TRAIN = os.path.normpath(os.path.join(HERE, "..", "..", "..", "ITHackathon", "train"))


def load_shapes(train_dir: str, v: int, radius: float) -> list[list[tuple[float, float]]]:
    """Lấy các mảnh có >= v đỉnh, giữ v đỉnh cách đều, dời về tâm và thu vào bán kính `radius`."""
    shapes = []
    for path in sorted(glob.glob(os.path.join(train_dir, "set_*.json")))[:200]:
        with open(path, encoding="utf-8") as f:
            for p in json.load(f)["pieces"]:
                pts = p.get("vertices")
                if not pts or len(pts) < v:
                    continue
                pick = [pts[round(k * len(pts) / v) % len(pts)] for k in range(v)]
                mx = sum(x for x, _ in pick) / v
                my = sum(y for _, y in pick) / v
                r = max(math.hypot(x - mx, y - my) for x, y in pick)
                s = radius / r
                shapes.append([((x - mx) * s, (y - my) * s) for x, y in pick])
    if not shapes:
        raise SystemExit(f"Không tìm thấy mảnh nào trong {train_dir}")
    return shapes


def drop_layout(shapes: list[list[tuple[float, float]]], L: float, W: float, gap: float,
                rng: random.Random) -> list[tuple[float, float, float]]:
    """Thả lần lượt từng mảnh từ mép trên xuống; trả về (theta, tx, ty) của mỗi mảnh."""
    g2 = gap * gap
    placed_world: list[list[float]] = []
    placed_box: list[tuple[float, float, float, float]] = []
    poses = []
    for sh in shapes:
        for _ in range(200):
            th = rng.uniform(0, 2 * math.pi)
            c, s = math.cos(th), math.sin(th)
            rot = [(c * x - s * y, s * x + c * y) for x, y in sh]
            rx0 = min(x for x, _ in rot)
            ry0 = min(y for _, y in rot)
            w = max(x for x, _ in rot) - rx0
            h = max(y for _, y in rot) - ry0
            x = rng.uniform(0, L - w)
            # chỉ các mảnh cùng "cột" mới có thể chạm khi trượt xuống
            near = [j for j, b in enumerate(placed_box) if b[0] - (x + w) < gap and x - b[2] < gap]

            def ok(y: float) -> bool:
                flat = [v for px, py in rot for v in (px - rx0 + x, py - ry0 + y)]
                for j in near:
                    b = placed_box[j]
                    if b[1] - (y + h) >= gap or y - b[3] >= gap:
                        continue
                    if too_close(flat, 0, placed_world[j], 0, len(sh), g2):
                        return False
                return True

            y_ok = W - h
            if not ok(y_ok):
                continue
            y_bad = None
            while y_ok > 0:
                y = max(0.0, y_ok - 10.0)
                if ok(y):
                    y_ok = y
                else:
                    y_bad = y
                    break
            if y_bad is not None:
                for _ in range(30):
                    mid = (y_ok + y_bad) / 2
                    if ok(mid):
                        y_ok = mid
                    else:
                        y_bad = mid
            tx, ty = x - rx0, y_ok - ry0
            placed_world.append([v for px, py in rot for v in (px + tx, py + ty)])
            placed_box.append((x, y_ok, x + w, y_ok + h))
            poses.append((th, tx, ty))
            break
        else:
            raise SystemExit(f"Không thả được mảnh thứ {len(poses) + 1}: vải đã đầy, hãy giảm --n")
    return poses


def main() -> None:
    """Ghi scene.txt cạnh file này."""
    ap = argparse.ArgumentParser(description="Sinh dữ liệu cho thử nghiệm S2.")
    ap.add_argument("--train", default=DEFAULT_TRAIN)
    ap.add_argument("--n", type=int, default=500)
    ap.add_argument("--v", type=int, default=20)
    ap.add_argument("--steps", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--out", default=os.path.join(HERE, "scene.txt"))
    args = ap.parse_args()

    L, W, gap, radius = 6000.0, 1500.0, 1.0, 60.0
    rng = random.Random(args.seed)
    pool = load_shapes(args.train, args.v, radius)
    shapes = [rng.choice(pool) for _ in range(args.n)]

    lines = [f"{args.n} {args.v} {L:g} {W:g} {gap:g}"]
    for sh in shapes:
        lines.append(" ".join(f"{c:.10f}" for pt in sh for c in pt))
    for th, tx, ty in drop_layout(shapes, L, W, gap, rng):
        lines.append(f"{th:.10f} {tx:.10f} {ty:.10f}")
    lines.append(str(args.steps))
    for _ in range(args.steps):
        lines.append(f"{rng.randrange(args.n)} {rng.uniform(-0.15, 0.15):.10f} "
                     f"{rng.uniform(-3, 3):.10f} {rng.uniform(-3, 3):.10f}")
    with open(args.out, "w") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Đã ghi {args.out}: {args.n} mảnh x {args.v} đỉnh, {args.steps} bước (pool {len(pool)} hình)")


if __name__ == "__main__":
    main()
