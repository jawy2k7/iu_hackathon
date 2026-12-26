"""Chạy trọn một hay nhiều bộ dữ liệu từ dòng lệnh: python tools/solve.py data/228.json --time 60 --mode set_way."""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.check import check
from app.drawing import report_html
from app.model import InputError, parse
from app.nest import Settings
from app.plan import Infeasible, Limits, Planner
from app.report import export, metrics, proposed


def read_args() -> argparse.Namespace:
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("files", nargs="+", type=Path)
    a.add_argument("--time", type=float, default=60, help="số giây cho mỗi file")
    a.add_argument("--mode", default="set_way", choices=["one_way", "set_way", "free"], help="chiều hướng giác")
    a.add_argument("--pin", action="append", default=[], help="chế độ tự do: góc riêng của chi tiết, ví dụ --pin R1=180 --pin 'R2|XL=0'")
    a.add_argument("--plies", type=int, help="số lớp tối đa trên một bàn trải")
    a.add_argument("--sets", type=int, help="số bộ tối đa trên một sơ đồ")
    a.add_argument("--table", type=float, help="chiều dài bàn cắt (mm)")
    a.add_argument("--width", type=float, help="khổ vải tối đa (mm); file có khổ nhỏ hơn thì giữ khổ của file")
    a.add_argument("--gap", type=float, default=0, help="khe giữa các chi tiết (mm)")
    a.add_argument("--margin", type=float, default=0, help="chừa biên mỗi bên khổ vải (mm)")
    a.add_argument("--out", type=Path, help="thư mục ghi file kết quả và báo cáo")
    a.add_argument("--cores", default="team", choices=["team", "both", "so_do", "nester"], help="team: thử cả sơ đồ ngắn lẫn dài; còn lại để đo riêng")
    a.add_argument("--cycle", help="để đo: thứ tự các kiểu giác kỹ sơ đồ dài, chọn trong rows,blocks,press,loose,turn,nester")
    a.add_argument("--share", help="để đo: phần thời gian giác nhanh sơ đồ ngắn và thử sơ đồ dài, ví dụ 0.1,0.4")
    a.add_argument("--off", default="", help="để đo: tắt vài cách, chọn trong breed,press,fill,focus,loose_build")
    a.add_argument("--focus", type=int, help="để đo: số sơ đồ dài giác thử ở đầu")
    a.add_argument("--explore", action="store_true", help="để đo: thay lượt giác lại từ đầu bằng một sơ đồ dài mới")
    a.add_argument("--no-ml", action="store_true", help="để đo: tắt mô hình học máy đoán chiều dài sơ đồ")
    a.add_argument("--seed", type=int, default=0)
    a.add_argument("-v", "--verbose", action="store_true", help="in từng sơ đồ và ba giá trị đề xuất")
    return a.parse_args()


def solve(path: Path, o: argparse.Namespace) -> bool:
    """Giải một file, in từng phương án. Trả về True khi mọi phương án đều hợp lệ."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if o.width:
        data["W"] = min(data["W"], o.width)
    problem = parse(data, path.stem)
    for w in problem.warnings:
        print("    lưu ý:", w)
    start = time.monotonic()
    limits = Limits(o.plies, o.sets, o.table)
    settings = Settings(o.mode, o.margin, o.gap, {key: int(angle) for key, angle in (x.rsplit("=", 1) for x in o.pin)})
    planner = Planner(problem, settings, limits, o.time, cores=o.cores, seed=o.seed)
    planner.ml = not o.no_ml
    for name in filter(None, o.off.split(",")):
        assert name in ("breed", "press", "fill", "focus", "loose_build")
        setattr(planner, name, False)
    if o.cycle:
        planner.cycle = o.cycle.split(",")
    if o.focus:
        planner.focus_first = o.focus
    planner.explore = o.explore
    if o.share:
        planner.share = tuple(map(float, o.share.split(",")))
    plans = planner.run()
    seconds = time.monotonic() - start

    all_ok = True
    for plan in plans:
        result = json.loads(json.dumps(export(problem, plan)))
        errors = check(problem, result, o.mode, o.plies, o.sets, o.table)["errors"]
        m = metrics(problem, plan, seconds)
        all_ok &= not errors
        print(f"{problem.name:18s} {plan.title:24s} {'LỖI' if errors else 'ĐẠT'} {m['efficiency']:.3f}% {m['fabric_m']:.2f} m "
              f"sơ đồ {m['marker_count']} bàn {m['spread_count']} dài tb {m['marker_avg_m']:.3f} m | {seconds:.1f} s", flush=True)
        for e in errors[:3]:
            print("   ", e["text"])
        if o.verbose:
            for r in m["markers"]:
                print(f"    {r['ratio']} trải {r['spreads']} lớp, dài {r['length_m']:.3f} m, {r['efficiency']:.2f}%")
        if o.out and plan is plans[0]:
            o.out.mkdir(parents=True, exist_ok=True)
            (o.out / f"{problem.name}.json").write_text(json.dumps(result), encoding="utf-8")
            (o.out / f"{problem.name}.html").write_text(report_html(problem, plan, settings, limits, seconds), encoding="utf-8")
    if o.verbose:
        print("    giới hạn:", {k: v["value"] for k, v in proposed(plans[0], limits).items()})
    return all_ok


def main() -> int:
    o = read_args()
    failed = 0
    for path in o.files:
        try:
            failed += not solve(path, o)
        except (InputError, Infeasible) as e:
            print(f"{path.stem:18s} KHÔNG GIẢI ĐƯỢC: {e}", flush=True)
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
