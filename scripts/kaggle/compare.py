"""So sánh hai file TSV benchmark (cột: file, n, n_ub, tỉ lệ dùng vải, thời gian, trạng thái).

Chạy: uv run python scripts/kaggle/compare.py results/kaggle_v1_1000x105s.tsv results/kaggle_new.tsv
"""
from __future__ import annotations

import sys


def load(path: str) -> dict[str, tuple[int, int, float, float, str]]:
    """Đọc TSV thành {file: (n, n_ub, tỉ lệ vải, thời gian, trạng thái)}."""
    out = {}
    with open(path, encoding="utf-8") as f:
        for ln in f:
            c = ln.rstrip("\n").split("\t")
            if len(c) >= 6 and c[1].isdigit():
                out[c[0]] = (int(c[1]), int(c[2]), float(c[3]), float(c[4]), c[5])
    return out


def main(old_path: str, new_path: str) -> int:
    old, new = load(old_path), load(new_path)
    common = sorted(set(old) & set(new))
    if not common:
        print("Hai file không có tên file chung")
        return 1
    k = len(common)
    for name, d in (("cũ", old), ("mới", new)):
        rows = [d[f] for f in common]
        times = sorted(r[3] for r in rows)
        print(f"{name:4}: n tb {sum(r[0] for r in rows) / k:.3f} | vải {sum(r[2] for r in rows) / k:.4f} | "
              f"cách cận trên {sum(r[1] - r[0] for r in rows) / k:.3f} | P90 {times[int(0.9 * (k - 1))]:.1f}s | "
              f"max {times[-1]:.1f}s | lỗi {sum(r[4] != 'OK' for r in rows)} | >110s {sum(t > 110 for t in times)}")
    diff = [new[f][0] - old[f][0] for f in common]
    print(f"{k} file chung: hơn {sum(d > 0 for d in diff)}, hòa {sum(d == 0 for d in diff)}, "
          f"kém {sum(d < 0 for d in diff)}, tổng chênh {sum(diff):+d} bộ ({sum(diff) / k:+.3f}/file)")
    worst = sorted(common, key=lambda f: new[f][0] - old[f][0])[:5]
    print("Kém nhất:", ", ".join(f"{f} {old[f][0]}->{new[f][0]}" for f in worst))
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2]))
