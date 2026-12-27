import copy
import json
import time
from pathlib import Path

import pytest

from app.check import check, polygon
from app.drawing import report_html
from app.edit import check_marker, missing_pieces, nest_marker, suggest_ratio
from app.model import InputError, parse
from app.nest import NestJob, Settings, SoDoJob, nest
from app.plan import Infeasible, Limits, Plan, Planner, Row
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
    p = parse(json.loads((ROOT / "data" / "V3207-BLUE.json").read_text()))
    m = nest(p, {"S": 1, "M": 1}, Settings(mode, margin, gap), 2)
    doc = {"markers": [{"marker_id": 1, "spreads": [1]}], "placements": export_rows(p, m)}
    assert {e["code"] for e in check(p, doc, mode)["errors"]} <= {"order"}
    polys = [polygon(r["vertices"]) for r in doc["placements"]]
    assert min(q.bounds[1] for q in polys) >= margin - 0.001 and max(q.bounds[3] for q in polys) <= p.W - margin + 0.001
    if gap:
        assert min(a.distance(b) for i, a in enumerate(polys) for b in polys[:i]) >= gap - 0.001


def frame_free(p, doc, margin, table=None):
    """Khoảng trống nhỏ nhất tới mép trái, hai mép khổ và tới cuối bàn cắt, tính thẳng từ tọa độ trong file kết quả."""
    points = [v for r in doc["placements"] for v in r["vertices"]]
    xs, ys = zip(*points)
    assert min(xs) >= margin - 0.01 and min(ys) >= margin - 0.01 and max(ys) <= p.W - margin + 0.01
    assert table is None or max(xs) + margin <= table + 0.01


@pytest.mark.parametrize("mode", ["one_way", "set_way", "free"])
@pytest.mark.parametrize("margin,gap,table", [(25, 0, None), (40, 2, 2600)])
def test_plan_keeps_frame(mode, margin, gap, table):
    """Biên như khung tranh: cả kế hoạch không lấn vào bốn cạnh, và bàn cắt chứa đủ biên cuối."""
    p = parse(json.loads((ROOT / "data" / "V3207-BLUE.json").read_text()))
    lim, st = Limits(table_mm=table), Settings(mode, margin, gap)
    for plan in Planner(p, st, lim, 6).run():
        doc = json.loads(json.dumps(export(p, plan)))
        frame_free(p, doc, margin, table)
        r = check(p, doc, mode, table_mm=table, margin=margin, gap=gap)
        assert r["ok"], r["errors"][:3]
        assert abs(r["efficiency"] - metrics(p, plan, 1)["efficiency"]) < 1e-3
    page = report_html(p, plan, st, lim, 6)
    assert "bốn cạnh" in page and "stroke-dasharray" in page


def test_judge_sees_margin_and_gap():
    two = [placed(10, 10, 1), placed(61, 10, 2)]  # chi tiết 50 x 80, cách nhau 1 mm
    assert judge(two, margin=10, gap=1) == set()
    assert "margin" in judge(two, margin=11)
    assert "gap" in judge(two, gap=1.5)
    assert judge(two, table_mm=121, margin=10) == set()
    assert "table" in judge(two, table_mm=120, margin=10)


@pytest.mark.parametrize("core", [NestJob, SoDoJob])
def test_renest_keeps_frame(core):
    """Ép tiếp từ bản đang có vẫn giữ biên, và chiều dài báo ra khớp tọa độ."""
    p, st = parse(json.loads((ROOT / "data" / "228.json").read_text())), Settings("set_way", margin=30)
    m = SoDoJob(p, {"S": 1, "XL": 1}, st, 2).result()
    again = (NestJob(p, m.ratio, st, 2, 1, m.items, m.length) if core is NestJob else SoDoJob(p, m.ratio, st, 2, start=m)).result()
    assert not check_marker(p, again.items, st)
    assert abs(again.length - max(v[0] for it in again.items for v in it.vertices(p))) < 0.01


def test_locked_piece_in_frame():
    p, st = parse(json.loads((ROOT / "data" / "V3207-BLUE.json").read_text())), Settings("set_way", margin=30)
    m = nest_marker(p, st, 1, ratio={"S": 1, "M": 1}, workers=2)
    m.items[0].locked = True
    again = nest_marker(p, st, 1, items=m.items, workers=2)
    assert (again.items[0].x, again.items[0].y) == (m.items[0].x, m.items[0].y) and not check_marker(p, again.items, st)
    m.items[0].x -= min(v[0] for v in m.items[0].vertices(p)) - 5  # khóa ở chỗ lấn vào biên
    with pytest.raises(InputError, match="biên"):
        nest_marker(p, st, 1, items=m.items, workers=1)


def export_rows(p, m):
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


def test_shared_tables_are_reused_and_removed():
    """Lượt giác sau đọc lại bảng va chạm của lượt trước, tệp hỏng thì tự dựng lại; thư mục mất cùng với đơn."""
    p = parse(json.loads((ROOT / "data" / "228.json").read_text()))
    assert SoDoJob(p, {"S": 1}, Settings("set_way"), 1).result().items
    folder = Path(p._tables.name)
    files = {f.name: f.read_bytes() for f in folder.iterdir()}
    assert files
    for name in files:
        (folder / name).write_bytes(files[name][:50])
    m = SoDoJob(p, {"S": 1}, Settings("set_way"), 1).result()
    assert not check_marker(p, m.items, Settings("set_way"))
    assert any((folder / name).read_bytes() == data for name, data in files.items())
    p._tables.cleanup()
    assert not folder.exists()
    assert SoDoJob(p, {"S": 1}, Settings("set_way"), 1).result().items


# ---- bám sát lời đề: chế độ hướng, góc riêng, ba phương án, báo cáo ----
EXAMPLE = {"W": 1500, "order": {"S": 60, "M": 30}, "pieces": [
    {"id": "R1", "size": "S", "quantity": 1, "vertices": [[0, 0], [60, 0], [60, 80], [0, 80]]},
    {"id": "R1", "size": "M", "quantity": 1, "vertices": [[0, 0], [64, 0], [64, 84], [0, 84]]}]}
EXAMPLE_OUT = {"markers": [{"marker_id": 1, "spreads": [30]}], "placements": [
    {"marker_id": 1, "set_id": 1, "size": "S", "piece_id": "R1", "vertices": [[0, 0], [60, 0], [60, 80], [0, 80]]},
    {"marker_id": 1, "set_id": 2, "size": "S", "piece_id": "R1", "vertices": [[120, 80], [60, 80], [60, 0], [120, 0]]},
    {"marker_id": 1, "set_id": 3, "size": "M", "piece_id": "R1", "vertices": [[120, 0], [184, 0], [184, 84], [120, 84]]}]}


def test_example_in_the_statement():
    """Ví dụ 1 mục 3.3: hợp lệ ở "mỗi bộ 1 chiều" và "tự do", sai ở "tất cả 1 chiều" vì bộ 2 xoay 180°, dù hình chữ nhật đối xứng."""
    p = parse(EXAMPLE)
    for mode in ("set_way", "free"):
        r = check(p, EXAMPLE_OUT, mode)
        assert r["ok"] and r["markers"][0]["length_mm"] == 184
    assert {e["code"] for e in check(p, EXAMPLE_OUT, "one_way")["errors"]} == {"direction"}


@pytest.mark.parametrize("mode", ["one_way", "set_way", "free"])
@pytest.mark.parametrize("lim", [Limits(), Limits(max_sets=1), Limits(max_plies=20, max_sets=3, table_mm=6000)])
def test_three_plans_in_every_mode(mode, lim):
    p = parse(json.loads((ROOT / "data" / "V3207-BLUE.json").read_text()))
    plans = Planner(p, Settings(mode), lim, 8).run()
    assert len(plans) >= 3
    for plan in plans:
        r = check(p, json.loads(json.dumps(export(p, plan))), mode, lim.max_plies, lim.max_sets, lim.table_mm)
        assert r["ok"], r["errors"][:3]
    docs = [json.dumps(export(p, plan)) for plan in plans]
    assert len(set(docs)) == len(docs)


@pytest.mark.parametrize("every", [True, False])
def test_user_angles_in_free_mode(every):
    """Mục 1.2: ở "Tự do" người dùng đặt 0° hoặc 180° riêng cho từng chi tiết, cả kế hoạch phải theo."""
    p = parse(json.loads((ROOT / "data" / "228.json").read_text()))
    want = {f"{x.id}|{x.size}": 180 * (k % 2) for k, x in enumerate(p.pieces) if every or k % 5 == 0}
    for plan in Planner(p, Settings("free", pins=want), Limits(max_sets=2), 8).run():
        for row in plan.rows:
            for it in row.marker.items:
                x = p.pieces[it.piece]
                assert want.get(f"{x.id}|{x.size}", it.rot) == it.rot
        assert check(p, export(p, plan), "free")["ok"]


def test_unknown_input_field_is_reported():
    assert any("table" in w for w in parse(EXAMPLE | {"table": 8000}).warnings)


def test_cutting_plan_report():
    p = parse(EXAMPLE | {"order": {"S": 6, "M": 3}})
    plan = Planner(p, Settings("set_way"), Limits(), 5).run()[0]
    page = report_html(p, plan, Settings("set_way"), Limits(max_plies=100), 5)
    assert all(f"{k}. " in page for k in range(1, 9)) and page.count("<svg") == len(plan.rows) and "người dùng nhập" in page


# ---- đúng hạn và rập nhỏ ----
@pytest.mark.parametrize("trouble", ["kẹt", "lỗi"])
def test_long_marker_loop_cannot_break_the_result(monkeypatch, trouble):
    """Vòng lặp sơ đồ dài kẹt hoặc văng lỗi thì vẫn có kết quả hợp lệ, trễ hạn không quá vài giây."""
    from app import team

    def broken(self):
        if trouble == "lỗi":
            raise ZeroDivisionError("thử")
        self.pl.short_pass(2)
        time.sleep(60)

    monkeypatch.setattr(team.TeamLoop, "chay", broken)
    p = parse(CASES["so_luong_le"])
    start = time.monotonic()
    planner = Planner(p, Settings("set_way"), Limits(), 6)
    plans = planner.run()
    assert planner.crashed and time.monotonic() - start < 16
    assert check(p, export(p, plans[0]), "set_way")["ok"]


def test_tiny_pieces_fill_the_width():
    """Ví dụ 1 của đề có chi tiết 60×80 mm: phải xếp nhiều bộ cho đầy khổ, không dừng ở vài bộ một sơ đồ."""
    p = parse(EXAMPLE)
    assert metrics(p, Planner(p, Settings("set_way"), Limits(), 6).run()[0], 1)["efficiency"] > 80
    plan = Planner(p, Settings("one_way"), Limits(max_sets=20, table_mm=70), 6).run()[0]
    assert metrics(p, plan, 1)["efficiency"] > 80 and max(r.marker.sets for r in plan.rows) <= 20


# ---- đổi cỡ vài bộ của một sơ đồ rồi ép tiếp ----
@pytest.mark.parametrize("mode", ["one_way", "set_way", "free"])
def test_resized_marker_is_valid(mode):
    from app.breed import resize, twins
    p = parse(json.loads((ROOT / "data" / "228.json").read_text()))
    st = Settings(mode, margin=20)
    parent = SoDoJob(p, {"S": 2, "L": 1}, st, 1).result()
    draft = resize(p, twins(p), parent, tuple({"S": 1, "M": 1, "XL": 1}.get(s, 0) for s in p.sizes), st.margin)
    child = SoDoJob(p, draft.ratio, st, 3, start=draft).result()
    assert child.ratio == {"S": 1, "M": 1, "XL": 1}
    assert not check_marker(p, child.items, st)
    assert child.length < 1.3 * parent.length


def test_no_twins_when_sizes_have_different_pieces():
    from app.breed import twins
    data = json.loads((ROOT / "data" / "228.json").read_text())
    data["pieces"].pop()
    assert twins(parse(data)) is None
