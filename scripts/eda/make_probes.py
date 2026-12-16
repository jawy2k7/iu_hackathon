"""Generate the 4 Gate 0 Checker probe JSONs and run local verifier on them."""
from __future__ import annotations

import json
import math
from pathlib import Path

from verifier import verify_solution

PROBES_DIR = Path(__file__).parent / "probes"


def rot_pts(pts: list[list[float]], theta: float, tx: float, ty: float, decimals: int) -> list[list[float]]:
    c, s = math.cos(theta), math.sin(theta)
    out = []
    for x, y in pts:
        nx = round(c * x - s * y + tx, decimals)
        ny = round(s * x + c * y + ty, decimals)
        out.append([nx, ny])
    return out


def dump(name: str, obj: dict) -> Path:
    p = PROBES_DIR / name
    p.write_text(json.dumps(obj, indent=2), encoding="utf-8")
    return p


def main() -> None:
    PROBES_DIR.mkdir(parents=True, exist_ok=True)

    # Probe 1: 1.0000 mm vs 0.9999 mm gap
    p1_in = {
        "L": 6000,
        "W": 1500,
        "pieces": [{"id": "R1", "quantity": 2, "vertices": [[0, 0], [100, 0], [100, 100], [0, 100]]}],
    }
    p1_pass = {
        "placements": [
            {"set_id": 1, "piece_id": "R1", "vertices": [[0, 0], [100, 0], [100, 100], [0, 100]]},
            {"set_id": 1, "piece_id": "R1", "vertices": [[101.0, 0], [201.0, 0], [201.0, 100], [101.0, 100]]},
        ]
    }
    p1_fail = {
        "placements": [
            {"set_id": 1, "piece_id": "R1", "vertices": [[0, 0], [100, 0], [100, 100], [0, 100]]},
            {"set_id": 1, "piece_id": "R1", "vertices": [[100.9999, 0], [200.9999, 0], [200.9999, 100], [100.9999, 100]]},
        ]
    }
    dump("probe1_input.json", p1_in)
    dump("probe1_out_1_0000.json", p1_pass)
    dump("probe1_out_0_9999.json", p1_fail)

    # Probe 2: 2 valid sets + 1 bad set (0.5 mm gap breach)
    p2_in = {
        "L": 6000,
        "W": 1500,
        "pieces": [{"id": "R1", "quantity": 2, "vertices": [[0, 0], [100, 0], [100, 100], [0, 100]]}],
    }
    p2_out = {
        "placements": [
            {"set_id": 1, "piece_id": "R1", "vertices": [[0, 0], [100, 0], [100, 100], [0, 100]]},
            {"set_id": 1, "piece_id": "R1", "vertices": [[102, 0], [202, 0], [202, 100], [102, 100]]},
            {"set_id": 2, "piece_id": "R1", "vertices": [[300, 0], [400, 0], [400, 100], [300, 100]]},
            {"set_id": 2, "piece_id": "R1", "vertices": [[402, 0], [502, 0], [502, 100], [402, 100]]},
            # Bad set 3: gap = 0.5 mm
            {"set_id": 3, "piece_id": "R1", "vertices": [[600, 0], [700, 0], [700, 100], [600, 100]]},
            {"set_id": 3, "piece_id": "R1", "vertices": [[700.5, 0], [800.5, 0], [800.5, 100], [700.5, 100]]},
        ]
    }
    dump("probe2_input.json", p2_in)
    dump("probe2_out_drop_vs_n0.json", p2_out)

    # Probe 3: Circle touching x=0, y=0
    p3_in = {
        "L": 6000,
        "W": 1500,
        "pieces": [{"id": "C1", "quantity": 1, "radius": 50}],
    }
    p3_out = {
        "placements": [{"set_id": 1, "piece_id": "C1", "center": [50.0, 50.0]}]
    }
    dump("probe3_input.json", p3_in)
    dump("probe3_out_circle_touch.json", p3_out)

    # Probe 4: 6 vs 10 decimal precision under rotation
    verts4 = [[0.0, 0.0], [500.123456, 0.0], [500.123456, 50.654321], [250.0, 20.0], [0.0, 50.654321]]
    p4_in = {
        "L": 6000,
        "W": 1500,
        "pieces": [{"id": "P4", "quantity": 1, "vertices": verts4}],
    }
    p4_dec6 = {"placements": [{"set_id": 1, "piece_id": "P4", "vertices": rot_pts(verts4, 0.731, 400.0, 400.0, 6)}]}
    p4_dec10 = {"placements": [{"set_id": 1, "piece_id": "P4", "vertices": rot_pts(verts4, 0.731, 400.0, 400.0, 10)}]}
    # Also test 5 decimals to see exact threshold behavior if 6 decimals happens to pass
    p4_dec5 = {"placements": [{"set_id": 1, "piece_id": "P4", "vertices": rot_pts(verts4, 0.731, 400.0, 400.0, 5)}]}
    dump("probe4_input.json", p4_in)
    dump("probe4_out_dec6.json", p4_dec6)
    dump("probe4_out_dec10.json", p4_dec10)
    dump("probe4_out_dec5.json", p4_dec5)

    cases = [
        ("probe1_1.0000", p1_in, p1_pass),
        ("probe1_0.9999", p1_in, p1_fail),
        ("probe2_drop_vs_n0", p2_in, p2_out),
        ("probe3_circle_touch", p3_in, p3_out),
        ("probe4_dec5", p4_in, p4_dec5),
        ("probe4_dec6", p4_in, p4_dec6),
        ("probe4_dec10", p4_in, p4_dec10),
    ]
    for label, prob, sol in cases:
        res = verify_solution(prob, sol)
        print(f"{label:20s} -> valid={res.valid} n={res.n} valid_sets={res.valid_sets} errors={res.errors[:2]}")


if __name__ == "__main__":
    main()
