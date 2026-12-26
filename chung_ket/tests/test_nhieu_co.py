"""Đơn nhiều cỡ và nhiều khổ vải (dữ liệu tự tạo từ bench/nhieu_co.py): phải chạy đúng giờ, không lỗi vòng lặp, hợp lệ."""
import time

import pytest

from app.check import check
from app.model import InputError, parse
from app.nest import Settings
from app.plan import Limits, Planner
from app.report import export
from bench.nhieu_co import CHU, SO, gen


def solve(data: dict, seconds: float):
    p, st = parse(data), Settings("set_way")
    planner = Planner(p, st, Limits(), seconds)
    t0 = time.monotonic()
    plans = planner.run()
    used = time.monotonic() - t0
    assert not planner.crashed
    r = check(p, export(p, plans[0]), "set_way")
    assert not r["errors"], r["errors"][:5]
    return used


def test_16_co_so():
    assert solve(gen("228", SO), 8) < 16


@pytest.mark.parametrize("W,scale", [(900, 0.6), (1150, 0.8), (1422.4, 1.0), (1830, 1.0), (2200, 1.0)])
def test_nhieu_kho_vai(W, scale):
    data = gen("228", CHU[1:8], W=W, total=300)
    for p in data["pieces"]:  # khổ hẹp: thu nhỏ rập cho vừa, vì rập không được xoay 90 độ
        p["vertices"] = [[x * scale, y * scale] for x, y in p["vertices"]]
    assert solve(data, 5) < 12


def test_rap_cao_hon_kho_thi_bao_ro():
    with pytest.raises(InputError, match="lớn hơn khổ vải"):
        parse(gen("228", CHU[1:8], W=900))
