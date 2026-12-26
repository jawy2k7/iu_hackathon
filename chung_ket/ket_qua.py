"""Ghép các sơ đồ của lõi `nest so-do` thành file kết quả đúng định dạng mục 3.2."""

from typing import Any, Iterable, Mapping


def ghep(so_do: Iterable[tuple[Mapping[str, Any], list[int]]]) -> dict[str, list[dict[str, Any]]]:
    """Mỗi phần tử là (sơ đồ lõi trả về, số lớp từng bàn trải).

    Lõi đánh số bộ riêng cho từng cỡ (S bộ 1, M bộ 1), còn đề đòi hai bộ khác nhau trong một sơ đồ phải khác set_id,
    nên ở đây đánh số lại từ 1 cho cả sơ đồ.
    """
    kq: dict[str, list[dict[str, Any]]] = {"markers": [], "placements": []}
    for ma, (s, lop) in enumerate(so_do, 1):
        kq["markers"].append({"marker_id": ma, "spreads": list(lop)})
        so: dict[tuple[str, Any], int] = {}
        for p in s["placements"]:
            bo = so.setdefault((p["size"], p["set_id"]), len(so) + 1)
            kq["placements"].append({"marker_id": ma, "set_id": bo, "size": p["size"], "piece_id": p["piece_id"], "vertices": p["vertices"]})
    return kq
