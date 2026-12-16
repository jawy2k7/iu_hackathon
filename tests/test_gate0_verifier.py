"""Unit tests for gate0/verifier.py (A_set, WA, util, and quantity>1 enforcement)."""
from __future__ import annotations

import math

from gate0_verifier import verify_solution


def test_quantity_gt_1_and_wa() -> None:
    # 2 rectangles (60x80 = 4800 each -> 9600) + 1 circle (r=50 -> pi*2500)
    problem = {
        "L": 6000,
        "W": 1500,
        "pieces": [
            {"id": "R1", "quantity": 2, "vertices": [[0, 0], [60, 0], [60, 80], [0, 80]]},
            {"id": "C1", "quantity": 1, "radius": 50},
        ],
    }
    expected_a_set = 2 * (60.0 * 80.0) + math.pi * 50.0 * 50.0

    # Valid n=2 layout with safe >= 1 mm spacing
    sol_valid = {
        "placements": [
            {"set_id": 1, "piece_id": "R1", "vertices": [[0, 0], [60, 0], [60, 80], [0, 80]]},
            {"set_id": 1, "piece_id": "R1", "vertices": [[62, 0], [122, 0], [122, 80], [62, 80]]},
            {"set_id": 1, "piece_id": "C1", "center": [200, 50]},
            {"set_id": 2, "piece_id": "R1", "vertices": [[300, 0], [360, 0], [360, 80], [300, 80]]},
            {"set_id": 2, "piece_id": "R1", "vertices": [[362, 0], [422, 0], [422, 80], [362, 80]]},
            {"set_id": 2, "piece_id": "C1", "center": [500, 50]},
        ]
    }
    res = verify_solution(problem, sol_valid)
    assert res.valid, res.errors
    assert res.n == 2
    expected_wa = 6000 * 1500 - 2 * expected_a_set
    assert abs(res.wa - expected_wa) < 1e-6, f"WA mismatch: {res.wa} vs {expected_wa}"
    assert abs(res.util - (2 * expected_a_set) / (6000 * 1500)) < 1e-9

    # Missing 1 copy of R1 (quantity=1 instead of 2) in set 2 -> must fail with n=0
    sol_missing_qty = {"placements": sol_valid["placements"][:-2] + [sol_valid["placements"][-1]]}
    res_bad = verify_solution(problem, sol_missing_qty)
    assert not res_bad.valid and res_bad.n == 0

    print(f"PASS test_quantity_gt_1_and_wa: n={res.n}, A_set={expected_a_set:.4f}, WA={res.wa:.4f}, util={res.util:.6f}")


if __name__ == "__main__":
    test_quantity_gt_1_and_wa()

