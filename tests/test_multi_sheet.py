"""Unit tests cho MR1 (src/ext/multi_sheet.py): kiểm chứng N1–N5, bẫy W > L và hàm bọc verify_multi."""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MR1_ROOT = os.path.abspath(os.path.join(HERE, ".."))
if MR1_ROOT not in sys.path:
    sys.path.insert(0, MR1_ROOT)

from src.ext.multi_sheet import (  # noqa: E402
    GAP_DEFAULT,
    area_bound_multi,
    solve_multi_sheet,
    verify_multi,
)


def test_n5_hand_example() -> None:
    """Kiểm chứng ví dụ tính tay N5: S1=1300x1000, S2=700x1000, A=600x1000, B=300x1000."""
    inp = {
        "sheets": [
            {"id": "S1", "L": 1300, "W": 1000},
            {"id": "S2", "L": 700, "W": 1000},
        ],
        "split_sets": True,
        "pieces": [
            {"id": "A", "quantity": 1, "vertices": [[0, 0], [600, 0], [600, 1000], [0, 1000]]},
            {"id": "B", "quantity": 1, "vertices": [[0, 0], [300, 0], [300, 1000], [0, 1000]]},
        ],
    }
    ub = area_bound_multi(inp, gap=1.0)
    assert ub["ub_nosplit"] == 1, f"Expected ub_nosplit=1, got {ub}"
    assert ub["ub_split"] == 2, f"Expected ub_split=2, got {ub}"

    res = solve_multi_sheet(inp, time_limit=3.0, backend="python", gap_safe=GAP_DEFAULT)
    assert res["nosplit_verify"]["valid"], res["nosplit_verify"]["errors"]
    assert res["verify"]["valid"], res["verify"]["errors"]
    assert res["n_nosplit"] == 1, f"Expected n_nosplit=1, got {res['n_nosplit']}"
    assert res["n_split"] == 2, f"Expected n_split=2 (optimal), got {res['n_split']}"
    assert res["delta"] == 1
    assert res["verify"]["split_sets_count"] == 1  # S1 chứa bộ nguyên + B, S2 chứa A -> tối thiểu chỉ 1 bộ tách!
    print(f"PASS test_n5_hand_example: no={res['n_nosplit']} -> sp={res['n_split']}/{ub['ub_split']} (split_sets={res['verify']['split_sets_count']})")


def test_w_gt_l_trap() -> None:
    """Kiểm chứng bẫy 2.7: tấm có W > L (650 x 1500) tự hoán đổi L, W rồi quay cứng +90° (không lật)."""
    inp = {
        "sheets": [{"id": "S_tall", "L": 650, "W": 1500}],
        "split_sets": False,
        "pieces": [
            # Hình chữ L bất đối xứng để bắt ngay lỗi lật gương qua Procrustes!
            {"id": "Lshape", "quantity": 1, "vertices": [[0, 0], [400, 0], [400, 120], [120, 120], [120, 300], [0, 300]]},
            {"id": "C1", "quantity": 1, "radius": 80},
        ],
    }
    res = solve_multi_sheet(inp, time_limit=2.0, backend="auto", gap_safe=GAP_DEFAULT)
    assert res["verify"]["valid"], res["verify"]["errors"]
    assert res["n_split"] >= 2, f"Expected >=2 sets on 650x1500, got {res['n_split']}"
    print(f"PASS test_w_gt_l_trap: n={res['n_split']}, valid=True, min_gap={res['verify']['min_gap']:.5f}")


def test_verify_multi_catches_errors() -> None:
    """Kiểm chứng hàm bọc verify_multi bắt đúng lỗi khe, thiếu bộ và vi phạm split_sets=False."""
    inp = {
        "sheets": [{"id": "S1", "L": 1000, "W": 1000}, {"id": "S2", "L": 1000, "W": 1000}],
        "split_sets": False,
        "pieces": [
            {"id": "P1", "quantity": 1, "vertices": [[0, 0], [100, 0], [100, 100], [0, 100]]},
            {"id": "P2", "quantity": 1, "vertices": [[0, 0], [100, 0], [100, 100], [0, 100]]},
        ],
    }
    # 1. Bộ tách liên tấm khi split_sets=False -> phải bị từ chối
    out_split = {
        "placements": [
            {"set_id": 1, "piece_id": "P1", "sheet": "S1", "vertices": [[0, 0], [100, 0], [100, 100], [0, 100]]},
            {"set_id": 1, "piece_id": "P2", "sheet": "S2", "vertices": [[0, 0], [100, 0], [100, 100], [0, 100]]},
        ]
    }
    r_forbid = verify_multi(inp, out_split, gap=GAP_DEFAULT, split_sets=False)
    assert not r_forbid["valid"] and any(e["code"] == "split_forbidden" for e in r_forbid["errors"])
    # Cùng bố cục nhưng cho phép split_sets=True -> phải hợp lệ, n=1, split_sets_count=1
    r_allow = verify_multi(inp, out_split, gap=GAP_DEFAULT, split_sets=True)
    assert r_allow["valid"] and r_allow["n"] == 1 and r_allow["split_sets_count"] == 1

    # 2. Khe 0.9 mm trên cùng 1 tấm -> phải bị bắt bởi src/verifier.py
    out_gap = {
        "placements": [
            {"set_id": 1, "piece_id": "P1", "sheet": "S1", "vertices": [[0, 0], [100, 0], [100, 100], [0, 100]]},
            {"set_id": 1, "piece_id": "P2", "sheet": "S1", "vertices": [[100.9, 0], [200.9, 0], [200.9, 100], [100.9, 100]]},
        ]
    }
    r_gap = verify_multi(inp, out_gap, gap=GAP_DEFAULT, split_sets=True)
    assert not r_gap["valid"] and any(e["code"] == "gap" for e in r_gap["errors"])
    print("PASS test_verify_multi_catches_errors")


def test_real_garment_smoke() -> None:
    """Chạy thử thực tế trên set_000742.json với kịch bản S3 (kiểm định qua src/verifier.py)."""
    cands = [
        os.path.abspath(os.path.join(MR1_ROOT, "dataset", "train", "set_000742.json")),
        os.path.abspath(os.path.join(MR1_ROOT, "..", "ITHackathon", "train", "set_000742.json")),
        os.path.abspath(os.path.join(MR1_ROOT, "..", "dataset", "train", "set_000742.json")),
    ]
    train_p = next((p for p in cands if os.path.isfile(p)), "")
    if not train_p:
        print("SKIP test_real_garment_smoke (set_000742.json not found)")
        return
    base = json.load(open(train_p, "r", encoding="utf-8"))
    inp_s3 = {
        "sheets": [
            {"id": "S1", "L": 1200, "W": 1400},
            {"id": "S2", "L": 1100, "W": 1300},
            {"id": "S3", "L": 900, "W": 1200},
            {"id": "S4", "L": 1400, "W": 1100},
            {"id": "S5", "L": 800, "W": 1500},
        ],
        "split_sets": True,
        "pieces": base["pieces"],
    }
    res = solve_multi_sheet(inp_s3, time_limit=5.0, threads=4, seed=2026, backend="auto", gap_safe=GAP_DEFAULT)
    assert res["verify"]["valid"], res["verify"]["errors"]
    assert res["n_split"] >= res["n_nosplit"]
    print(
        f"PASS test_real_garment_smoke (S3): no={res['n_nosplit']} -> sp={res['n_split']} "
        f"(Δ=+{res['delta']}, split_sets={res['verify']['split_sets_count']}, util={res['verify']['utilization']*100:.1f}%)"
    )


def test_step_d_breaks_step_a_trap() -> None:
    """Kiểm chứng Bước D phá bẫy Bước A+B: S1=1205x1000, S2=905x1000, A=600x1000, B=350x1000.

    Bước A đặt A+B lên S1 (còn 254mm), Bước B đặt A lên S2 (còn 304mm < 350mm) -> kẹt n=1.
    Bước D xếp Boulders-First: 2A vào S1 (1201<=1205), 2B vào S2 (701<=905) -> đạt n=2 (cận N4!).
    """
    inp = {
        "sheets": [
            {"id": "S1", "L": 1205, "W": 1000},
            {"id": "S2", "L": 905, "W": 1000},
        ],
        "split_sets": True,
        "pieces": [
            {"id": "A", "quantity": 1, "vertices": [[0, 0], [600, 0], [600, 1000], [0, 1000]]},
            {"id": "B", "quantity": 1, "vertices": [[0, 0], [350, 0], [350, 1000], [0, 1000]]},
        ],
    }
    res_no_d = solve_multi_sheet(inp, time_limit=3.0, backend="python", gap_safe=GAP_DEFAULT, enable_step_d=False)
    res_d = solve_multi_sheet(inp, time_limit=3.0, backend="python", gap_safe=GAP_DEFAULT, enable_step_d=True)
    assert res_no_d["verify"]["valid"] and res_no_d["n_split"] == 1, f"Expected A+B stuck at 1, got {res_no_d['n_split']}"
    assert res_d["verify"]["valid"] and res_d["n_split"] == 2 and res_d["step_d_used"], f"Expected Step D n=2, got {res_d}"
    print(f"PASS test_step_d_breaks_step_a_trap: A+B={res_no_d['n_split']} -> StepD={res_d['n_split']}/2 (step_d_used=True)")


def test_q3_order_sets_min_area() -> None:
    """Kiểm chứng Q3 (order_sets=2): chọn đúng tập con S2+S3 (2.1M mm²), trả tấm S1 (9.0M mm²) về kho."""
    inp = {
        "sheets": [
            {"id": "S1_full", "L": 6000, "W": 1500},
            {"id": "S2_rem", "L": 1300, "W": 1000},
            {"id": "S3_rem", "L": 700, "W": 1000},
        ],
        "split_sets": True,
        "order_sets": 2,
        "pieces": [
            {"id": "A", "quantity": 1, "vertices": [[0, 0], [600, 0], [600, 1000], [0, 1000]]},
            {"id": "B", "quantity": 1, "vertices": [[0, 0], [300, 0], [300, 1000], [0, 1000]]},
        ],
    }
    res = solve_multi_sheet(inp, time_limit=4.0, backend="python", gap_safe=GAP_DEFAULT)
    assert res["verify"]["valid"], res["verify"]["errors"]
    assert res["order_fulfilled"] and res["n_split"] == 2
    assert set(res["selected_sheets"]) == {"S2_rem", "S3_rem"}, f"Expected S2+S3, got {res['selected_sheets']}"
    assert abs(res["saved_area"] - 9_000_000.0) < 1.0
    print(f"PASS test_q3_order_sets_min_area: sheets={res['selected_sheets']}, saved={res['saved_area']/1e6:.1f} m²")


def test_solve_py_integration() -> None:
    """Kiểm chứng hồi quy solve.py: chạy được cả đề gốc 1 tấm (không có 'sheet') và đề đa tấm MR1."""
    import subprocess
    import tempfile

    from src.verifier import verify as verify_orig

    with tempfile.TemporaryDirectory(prefix="mr1_cli_") as td:
        # 1. Đề gốc 1 tấm (s01_circles_only.json)
        s01 = os.path.join(MR1_ROOT, "tests", "stress", "s01_circles_only.json")
        out1 = os.path.join(td, "out_single.json")
        p1 = subprocess.run(
            [sys.executable, os.path.join(MR1_ROOT, "solve.py"), s01, out1, "--time", "2.0", "--threads", "4"],
            capture_output=True, text=True,
        )
        assert p1.returncode == 0, f"solve.py 1-sheet failed: {p1.stdout}\n{p1.stderr}"
        inp1 = json.load(open(s01, "r", encoding="utf-8"))
        res1 = json.load(open(out1, "r", encoding="utf-8"))
        v1 = verify_orig(inp1, res1, gap=GAP_DEFAULT)
        assert v1["valid"] and v1["n"] >= 1, v1
        assert all("sheet" not in pl for pl in res1["placements"]), "Đề 1 tấm không được gắn khóa 'sheet'"

        # 2. Đề đa tấm MR1 (N5 + Step D trap)
        in_m = os.path.join(td, "in_multi.json")
        out_m = os.path.join(td, "out_multi.json")
        inp_m = {
            "sheets": [{"id": "S1", "L": 1205, "W": 1000}, {"id": "S2", "L": 905, "W": 1000}],
            "split_sets": True,
            "pieces": [
                {"id": "A", "quantity": 1, "vertices": [[0, 0], [600, 0], [600, 1000], [0, 1000]]},
                {"id": "B", "quantity": 1, "vertices": [[0, 0], [350, 0], [350, 1000], [0, 1000]]},
            ],
        }
        json.dump(inp_m, open(in_m, "w", encoding="utf-8"))
        p2 = subprocess.run(
            [sys.executable, os.path.join(MR1_ROOT, "solve.py"), in_m, out_m, "--time", "3.0", "--backend", "python"],
            capture_output=True, text=True,
        )
        assert p2.returncode == 0, f"solve.py MR1 failed: {p2.stdout}\n{p2.stderr}"
        res_m = json.load(open(out_m, "r", encoding="utf-8"))
        vm = verify_multi(inp_m, res_m, gap=GAP_DEFAULT)
        assert vm["valid"] and vm["n"] == 2, vm
        print(f"PASS test_solve_py_integration: 1-sheet(s01) n={v1['n']} valid=True | MR1 n={vm['n']} valid=True")


if __name__ == "__main__":
    test_n5_hand_example()
    test_step_d_breaks_step_a_trap()
    test_q3_order_sets_min_area()
    test_w_gt_l_trap()
    test_verify_multi_catches_errors()
    test_real_garment_smoke()
    test_solve_py_integration()
    print("ALL MR1 TESTS PASSED!")
