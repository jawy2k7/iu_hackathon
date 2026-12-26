"""Nhiều cỡ: thứ tự cỡ, nối nhãn viết khác nhau, màu và báo cáo. Chạy vài giây, không giác."""
from __future__ import annotations

import random
import re

import pytest

from app.drawing import COLORS, palette, report_html
from app.model import InputError, parse, size_rank, sort_sizes
from app.nest import Marker, Placed, Settings
from app.plan import Limits, Plan, Row

SQUARE = [[0, 0], [10, 0], [10, 10], [0, 10]]


def piece(size, side=10, pid="A"):
    return {"id": pid, "size": size, "quantity": 1, "vertices": [[x * side / 10, y * side / 10] for x, y in SQUARE]}


def problem(order, sides=None, pieces=None):
    sides = sides or {}
    return parse({"W": 1000, "order": order, "pieces": pieces or [piece(s, sides.get(s, 10)) for s in order]})


@pytest.mark.parametrize("chain", [
    "XXXS XXS XS S M L XL XXL XXXL 4XL 5XL 10XL", "3XS 2XS XS S M L XL 2XL 3XL", "XL 1X 2X 6X", "M MT L LT XLT 2XLT",
    "S S/M M M/L L L/XL XL",
    "000 00 0 2 4 6 8 10 12 14 16", "28 30 32 34 34.5 35 36 60 100", "33,5 34 34,5 35", "2 4P 4 6", "12 14 14W 16",
    "30S 32S 32R 32L 34S", "W30L32 W32L30 W32L34", "30x32 32x30 32x34", "30/32 32/30 32/34",
    "0-3M 3-6M 6M 12M 18M 2T 3T 6-7Y 8Y", "5/6 7/8 9/10", "92cm 104cm 110 cm 128CM",
])
def test_size_order(chain):
    labels = re.split(r" (?!cm)", chain)
    mixed = random.Random(1).sample(labels, len(labels))
    got, warning = sort_sizes(dict.fromkeys(mixed, 1), {})
    assert got == labels and warning is None


def test_rank_traps():
    assert size_rank("M")[0] != size_rank("12M")[0] and size_rank("S")[0] != size_rank("32S")[0]
    for a, b in [(" xl ", "XL"), ("2XL", "XXL"), ("3XS", "XXXS"), ("34", "34.0"), ("34,5", "34.5"), ("32x34", "W32L34"), ("32/34", "32X34"),
                 ("one size", "OS"), ("F", "Free")]:
        assert size_rank(a) == size_rank(b), (a, b)
    assert size_rank("Size A") is None and size_rank("Cỡ lớn") is None and size_rank("") is None


@pytest.mark.parametrize("order", [{"XL": 1, "S": 2, "L": 3, "M": 4}, {"XL": 1, "S": 0, "M": 4}, {"L": 2}])
def test_s_to_xl_unchanged(order):
    old = sorted(order, key=("S", "M", "L", "XL").index)
    p = problem(order)
    assert list(p.order) == old and p.sizes == [s for s in old if order[s]] and not p.warnings


@pytest.mark.parametrize("labels", [["Size A", "Size B", "Size C"], ["Nhỏ", "Vừa", "Đại"], ["M", "12M", "XL"], ["34", "S", "L"]])
def test_unknown_or_mixed_sorted_by_area(labels):
    sides = dict(zip(labels, (30, 10, 20)))
    p = problem(dict.fromkeys(labels, 1), sides)
    assert p.sizes == sorted(labels, key=sides.get) and any("diện tích" in w for w in p.warnings)


def test_equal_area_falls_back_to_label_and_one_size_is_silent():
    assert problem({"b?": 1, "a?": 1}).sizes == ["a?", "b?"]
    assert not problem({"Size A": 5}).warnings


def test_thirty_sizes():
    order = {str(n): 1 for n in range(58, 27, -1)}
    p = problem(order)
    assert p.sizes == [str(n) for n in range(28, 59)]


@pytest.mark.parametrize("ordered,written", [("XL", " xl"), ("XXL", "2XL"), ("34", 34), ("34", 34.0), ("34.0", "34"), ("34.5", "34,5"),
                                             ("Size A", "size a ")])
def test_piece_label_is_matched(ordered, written):
    p = problem({ordered: 2}, pieces=[piece(written)])
    assert p.pieces[0].size == ordered and p.sizes == [ordered] and len(p.warnings) == (str(written) != ordered)


def test_number_keys_and_labels_kept():
    p = problem({" 2xl": 1, "34.0 ": 0}, pieces=[piece(" 2xl")])
    assert p.sizes == [" 2xl"] and p.pieces[0].size == " 2xl" and not p.warnings


def test_same_meaning_in_order_stays_two_sizes():
    p = problem({"XXL": 1, "2XL": 1}, pieces=[piece("XXL"), piece("2XL", 20)])
    assert sorted(p.sizes) == ["2XL", "XXL"] and [len(p.by_size[s]) for s in p.sizes] == [1, 1]
    assert problem({"XXL": 1, "2XL": 1}, pieces=[piece("XXL"), piece("2xl")]).pieces[1].size == "2XL"  # chỉ khác hoa thường
    with pytest.raises(InputError):  # "xxxl" nghĩa là gì đã rõ, nhưng hai cỡ cùng nghĩa thì không đoán
        problem({"XXXL": 1, "3XL": 1}, pieces=[piece("XXXL"), piece("xxx l "), piece("3 xl x")])


def test_variant_never_doubles_a_set():
    p = problem({"XL": 1}, pieces=[piece("XL"), piece("xl"), piece("xl", pid="B")])  # "xl" A trùng "XL" A: bỏ cả nhóm
    assert [(x.id, x.size) for x in p.pieces] == [("A", "XL")] and any("không dùng" in w for w in p.warnings)
    p = problem({"XL": 1}, pieces=[piece("XL"), piece("xl", pid="B")])  # viết lẫn trong cùng một bộ rập: nối
    assert [(x.id, x.size) for x in p.pieces] == [("A", "XL"), ("B", "XL")]


def drawn(order):
    p = problem(order)
    marker = Marker({s: 1 for s in p.sizes}, [Placed(k, k + 1, x=20 * k, placed=True) for k in range(len(p.pieces))], 20 * len(p.pieces))
    plan = Plan("thu", "thử", [Row(marker, 1, [1])])
    return p, report_html(p, plan, Settings("set_way"), Limits(), 1)


def test_colors_and_report():
    p, page = drawn({s: 1 for s in ("S", "M", "L", "XL")})
    assert palette(p) == COLORS and 'class="scroll"' not in page
    assert palette(problem({"M": 1, "XL": 1})) == {s: COLORS[s] for s in ("M", "XL")}
    p, page = drawn({str(n): 1 for n in range(28, 58)})
    colors = palette(p)
    assert len(set(colors.values())) == 30 and all(f'fill="{c}"' in page for c in colors.values()) and 'class="scroll"' in page
    for c in colors.values():  # chữ đen đọc được: tương phản tối thiểu 7:1
        r, g, b = (((int(c[i:i + 2], 16) / 255 + 0.055) / 1.055) ** 2.4 for i in (1, 3, 5))
        assert (0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05) / 0.05 >= 7
    assert len(set(palette(problem({"S": 1, "M": 1, "XXL": 1})).values())) == 3
