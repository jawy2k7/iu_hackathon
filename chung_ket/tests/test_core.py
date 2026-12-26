import copy
import json
from pathlib import Path

import pytest

from app.check import check
from app.edit import check_marker, missing_pieces, nest_marker, suggest_ratio
from app.model import InputError, parse
from app.nest import Settings, SoDoJob, nest
from app.plan import Infeasible, Limits, Planner
from app.report import export, metrics
from tests.make_cases import BROKEN, build

ROOT = Path(__file__).resolve().parent.parent
CASES = build()
RECT = {"W": 100, "order": {"S": 2}, "pieces": [{"id": "A", "size": "S", "quantity": 1, "vertices": [[0, 0], [50, 0], [50, 30], [0, 40]]}]}


def placed(x, y, sid, rot=0, base=RECT["pieces"][0]["vertices"], **kw):
    s = -1 if rot else 1
    return {"marker_id": 1, "set_id": sid, "size": "S", "piece_id": "A", "vertices": [[x + s * a, y + s * b] for a, b in base]} | kw


def judge(rows, mode="free", spreads=(1,), **kw):
    r = check(parse(RECT), {"markers": [{"marker_id": 1, "spreads": list(spreads)}], "placements": rows}, mode, **kw)
    return {e["code"] for e in r["errors"]}


# ---- trọng tài phải bắt được từng loại lỗi, và không báo oan ----
def test_touching_is_fine():
    assert judge([placed(0, 0, 1), placed(50, 0, 2)]) == set()


@pytest.mark.parametrize("dx,ok", [(0.005, True), (0.02, False), (25, False), (50, False)])
def test_overlap_tolerance(dx, ok):
    assert (judge([placed(0, 0, 1), placed(50 - dx, 0, 2)]) == set()) is ok


def test_cross_overlap():  # bắt chéo: không đỉnh nào nằm trong hình kia
    p = parse({"W": 100, "order": {"S": 1}, "pieces": [{"id": "A", "size": "S", "quantity": 1, "vertices": [[0, 40], [100, 40], [100, 60], [0, 60]]},
                                                       {"id": "B", "size": "S", "quantity": 1, "vertices": [[40, 0], [60, 0], [60, 100], [40, 100]]}]})
    doc = {"markers": [{"marker_id": 1, "spreads": [1]}], "placements": [
        {"marker_id": 1, "set_id": 1, "size": "S", "piece_id": q.id, "vertices": [list(v) for v in q.vertices]} for q in p.pieces]}
    assert "overlap" in {e["code"] for e in check(p, doc, "free")["errors"]}


def test_bounds_shape_and_flip():
    assert "bounds" in judge([placed(0, 61, 1), placed(50, 0, 2)])
    assert "bounds" in judge([placed(-0.02, 0, 1), placed(50, 0, 2)])
    flipped = [[-a, b] for a, b in RECT["pieces"][0]["vertices"]]
    assert "shape" in judge([placed(50, 0, 1, base=flipped), placed(50, 0, 2)])
    assert "shape" in judge([placed(0, 0, 1, base=RECT["pieces"][0]["vertices"][:3]), placed(50, 0, 2)])
    shifted = RECT["pieces"][0]["vertices"][1:] + RECT["pieces"][0]["vertices"][:1]  # đúng hình nhưng sai thứ tự đỉnh
    assert "shape" in judge([placed(0, 0, 1, base=shifted), placed(50, 0, 2)])


def test_direction_limits_and_order():
    turned = placed(100, 40, 2, rot=180)
    assert judge([placed(0, 0, 1), turned]) == set()
    assert "direction" in judge([placed(0, 0, 1), turned], "one_way")
    assert judge([placed(0, 0, 1), turned], "set_way") == set()
    two = [placed(0, 0, 1), placed(50, 0, 2)]
    assert "max_sets" in judge(two, max_sets=1)
    assert "table" in judge(two, table_mm=99)
    assert judge(two, table_mm=100) == set()
    assert "order" in judge(two, spreads=(2,))
    assert {"plies", "order"} <= judge(two, spreads=(3,), max_plies=2)


def test_missing_piece_is_named():
    p = parse(CASES["hinh_lom_moc_nhau"])
    doc = {"markers": [{"marker_id": 1, "spreads": [1]}], "placements": [
        {"marker_id": 1, "set_id": 1, "size": "S", "piece_id": "U", "vertices": [list(v) for v in p.pieces[0].vertices]}]}
    texts = " ".join(e["text"] for e in check(p, doc, "free")["errors"])
    assert "thiếu 1 chi tiết U" in texts and "thiếu 3 chi tiết THANH" in texts


# ---- dữ liệu vào sai phải báo rõ ----
@pytest.mark.parametrize("name", BROKEN)
def test_broken_input(name):
    data = copy.deepcopy(CASES["so_luong_le"])
    BROKEN[name](data)
    with pytest.raises(InputError):
        parse(data)


# ---- lõi giác ----
@pytest.mark.parametrize("mode", ["one_way", "set_way", "free"])
@pytest.mark.parametrize("gap,margin", [(0, 0), (1, 10)])
def test_nest_modes_gap_margin(mode, gap, margin):
    from app.check import polygon
    p = parse(json.loads((ROOT / "data" / "V3207-BLUE.json").read_text()))
    m = nest(p, {"S": 1, "M": 1}, Settings(mode, margin, gap), 2)
    doc = {"markers": [{"marker_id": 1, "spreads": [1]}], "placements": export_rows(p, m)}
    assert {e["code"] for e in check(p, doc, mode)["errors"]} <= {"order"}
    polys = [polygon(r["vertices"]) for r in doc["placements"]]
    assert min(q.bounds[1] for q in polys) >= margin - 0.001 and max(q.bounds[3] for q in polys) <= p.W - margin + 0.001
    if gap:
        assert min(a.distance(b) for i, a in enumerate(polys) for b in polys[:i]) >= gap - 0.001


def export_rows(p, m):
    from app.plan import Plan, Row
    return export(p, Plan("x", "x", [Row(m, 1, [1])]))["placements"]


def test_locked_pieces_stay():
    p = parse(json.loads((ROOT / "data" / "V3207-BLUE.json").read_text()))
    st = Settings("set_way")
    m = nest(p, {"S": 1, "M": 1}, st, 1)
    for k in (0, 5, 9):
        m.items[k].locked = True
    again = nest(p, m.ratio, st, 2, items=m.items)
    for k in (0, 5, 9):
        assert (again.items[k].x, again.items[k].y, again.items[k].rot) == (m.items[k].x, m.items[k].y, m.items[k].rot)
    doc = {"markers": [{"marker_id": 1, "spreads": [1]}], "placements": export_rows(p, again)}
    assert {e["code"] for e in check(p, doc, "set_way")["errors"]} <= {"order"}


def test_pinned_rotation():
    p = parse(json.loads((ROOT / "data" / "V3207-BLUE.json").read_text()))
    pid = p.pieces[0].id
    m = nest(p, {p.pieces[0].size: 2}, Settings("free", pins={pid: 180}), 1)
    assert {it.rot for it in m.items if p.pieces[it.piece].id == pid} == {180}


# ---- cả kế hoạch, trên file khó và dưới các giới hạn ----
@pytest.mark.parametrize("name", CASES)
def test_plan_on_hard_cases(name):
    p = parse(CASES[name])
    plans = Planner(p, Settings("set_way"), Limits(), 6).run()
    for plan in plans:
        doc = json.loads(json.dumps(export(p, plan)))
        r = check(p, doc, "set_way")
        assert r["ok"], r["errors"][:3]
        assert abs(r["efficiency"] - metrics(p, plan, 1)["efficiency"]) < 1e-3
    assert plans[0].fabric == min(q.fabric for q in plans)
    if p.total > 20:
        assert len(plans) >= 3


@pytest.mark.parametrize("lim", [Limits(max_plies=1), Limits(max_sets=1), Limits(table_mm=2200), Limits(30, 2, 2500)])
def test_plan_obeys_limits(lim):
    p = parse(CASES["so_luong_le"])
    for plan in Planner(p, Settings("one_way"), lim, 6).run():
        r = check(p, export(p, plan), "one_way", lim.max_plies, lim.max_sets, lim.table_mm)
        assert r["ok"], r["errors"][:3]


def test_table_too_short():
    with pytest.raises(Infeasible, match="Bàn cắt"):
        Planner(parse(CASES["so_luong_le"]), Settings("set_way"), Limits(table_mm=300), 5).run()


# ---- các việc trên một sơ đồ ----
def test_suggest_ratio_cuts_most_of_the_order():
    p = parse(json.loads((ROOT / "data" / "V3207-BLUE.json").read_text()))
    r = suggest_ratio(p)
    assert r["covers"] > 0.7 and all(r["plies"] * n <= p.order[s] for s, n in r["ratio"].items())
    assert sum(suggest_ratio(p, max_sets=1)["ratio"].values()) == 1


def test_missing_piece_then_renest():
    p = parse(CASES["hinh_lom_moc_nhau"])
    st = Settings("set_way")
    m = nest_marker(p, st, 1, ratio={"S": 1, "L": 1}, workers=2)
    assert not missing_pieces(p, m.items) and not check_marker(p, m.items, st)
    gone = m.items.pop(0)
    lack = missing_pieces(p, m.items)
    assert list(lack) == [gone.set_id] and lack[gone.set_id][0]["missing"] == 1
    m.items[0].locked = True
    keep = m.items[0]
    again = nest_marker(p, st, 1, items=m.items, workers=2)
    assert not missing_pieces(p, again.items) and not check_marker(p, again.items, st)
    assert any((i.x, i.y, i.rot, i.piece) == (keep.x, keep.y, keep.rot, keep.piece) for i in again.items)


def test_overlapping_locks_are_refused():
    p = parse(CASES["hinh_lom_moc_nhau"])
    m = nest_marker(p, Settings("free"), 1, ratio={"S": 1}, workers=1)
    m.items[1].x, m.items[1].y = m.items[0].x, m.items[0].y
    m.items[0].locked = m.items[1].locked = True
    with pytest.raises(InputError, match="khóa"):
        nest_marker(p, Settings("free"), 1, items=m.items, workers=1)


@pytest.mark.parametrize("mode", ["one_way", "set_way", "free"])
def test_old_core_agrees_with_checker(mode):
    p = parse(json.loads((ROOT / "data" / "228.json").read_text()))
    m = SoDoJob(p, {"S": 1, "XL": 1}, Settings(mode, margin=5), 2).result()
    assert not check_marker(p, m.items, Settings(mode))
    assert min(v[1] for it in m.items for v in it.vertices(p)) >= 5 - 0.001
