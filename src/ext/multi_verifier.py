"""Kiểm chứng lời giải MR1 (nhiều tấm vải) bọc ngoài src/verifier.py mà không sửa src/verifier.py.

Quy tắc:
- Mọi kiểm tra hình học trong từng tấm (nằm trong [0, L_k] × [0, W_k], khớp bản sao cứng,
  không lật, khe cắt >= gap) ủy thác trực tiếp cho src.verifier.verify.
- Biên an toàn mặc định: SAFE_GAP_MR1 = 1.0005 mm (theo đặc tả mo-rong-1-nhieu-tam.md).
- Kiểm tra đủ bộ trên toàn bộ các tấm (khi split_sets=True) hoặc trọn trong từng tấm
  (khi split_sets=False), không chấp nhận mảnh lẻ không đủ bộ.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from src.verifier import EPS, PieceType, load_problem, verify

SAFE_GAP_MR1 = 1.0005


@dataclass(frozen=True)
class SheetSpec:
    """Thông số một tấm vải trong bài toán MR1."""

    id: str
    L: float
    W: float

    @property
    def area(self) -> float:
        return self.L * self.W


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def is_multi_input(inp: Any) -> bool:
    """True nếu JSON đầu vào có danh sách tấm 'sheets'."""
    return isinstance(inp, dict) and "sheets" in inp


def load_multi_problem(inp: Any) -> tuple[list[SheetSpec], bool, int | None, dict[str, PieceType]]:
    """Đọc đề MR1. Trả về (sheets, split_sets, target_sets, {piece_id: PieceType}).

    Nếu đầu vào không có 'sheets' (đề 1 tấm gốc), tự coi là 1 tấm id='S1' để dùng chung API.
    """
    if not isinstance(inp, dict):
        raise ValueError("input phải là object JSON")

    split_sets = inp.get("split_sets", True)
    if not isinstance(split_sets, bool):
        raise ValueError("split_sets phải là boolean (true/false)")

    target_sets = inp.get("target_sets", None)
    if target_sets is not None:
        if not isinstance(target_sets, int) or isinstance(target_sets, bool) or target_sets < 0:
            raise ValueError("target_sets phải là số nguyên >= 0")

    if "sheets" not in inp:
        L, W, types = load_problem(inp)
        return [SheetSpec("S1", L, W)], split_sets, target_sets, types

    raw_sheets = inp.get("sheets")
    if not isinstance(raw_sheets, list) or not raw_sheets:
        raise ValueError("sheets phải là danh sách không rỗng")

    sheets: list[SheetSpec] = []
    seen: set[str] = set()
    for k, sh in enumerate(raw_sheets):
        if not isinstance(sh, dict):
            raise ValueError(f"sheets[{k}] phải là object")
        sid = sh.get("id")
        if not isinstance(sid, str) or not sid.strip():
            raise ValueError(f"sheets[{k}].id phải là chuỗi không rỗng")
        if sid in seen:
            raise ValueError(f"sheets[{k}].id bị trùng: {sid!r}")
        seen.add(sid)
        L, W = sh.get("L"), sh.get("W")
        if not (_is_num(L) and _is_num(W) and L > 0 and W > 0):
            raise ValueError(f"tấm {sid}: L, W phải là số dương")
        sheets.append(SheetSpec(sid, float(L), float(W)))

    # Dùng load_problem với tấm đầu tiên để kiểm tra pieces theo đúng chuẩn đề gốc
    dummy = {"L": sheets[0].L, "W": sheets[0].W, "pieces": inp.get("pieces")}
    _, _, types = load_problem(dummy)
    return sheets, split_sets, target_sets, types


def verify_multi(
    inp: Any,
    out: Any,
    gap: float = SAFE_GAP_MR1,
    eps: float = EPS,
    split_sets: bool | None = None,
) -> dict[str, Any]:
    """Kiểm chứng lời giải MR1 trên mọi tấm ở biên khe `gap` (mặc định 1.0005 mm).

    Trả về báo cáo chi tiết gồm:
    - valid, n, n_strict, n_submitted, split_count, unsplit_count
    - sheets_used, num_sheets_used, total_sheet_area, used_sheet_area
    - WA, WA_used, utilization, utilization_used, set_area, min_gap
    - per_sheet (báo cáo từng tấm), errors, bad_sets, bad_placements
    """
    sheets, inp_split, target_sets, types = load_multi_problem(inp)
    allow_split = inp_split if split_sets is None else split_sets
    sheet_map = {s.id: s for s in sheets}
    set_area = sum(t.quantity * t.area for t in types.values())
    total_sheet_area = sum(s.area for s in sheets)

    errors: list[dict[str, Any]] = []
    bad_sets: set[int] = set()
    bad_placements: set[int] = set()

    def add_err(code: str, msg: str, idxs: list[int] | None = None, sids: list[Any] | None = None) -> None:
        errors.append({
            "code": code,
            "message": msg,
            "placements": list(idxs or []),
            "sets": [s for s in (sids or []) if s is not None],
        })
        if idxs:
            bad_placements.update(idxs)
        if sids:
            bad_sets.update(s for s in sids if isinstance(s, int) and not isinstance(s, bool))

    placements = out.get("placements") if isinstance(out, dict) else None
    if not isinstance(placements, list):
        add_err("format", "output phải là object có khóa 'placements' là danh sách")
        placements = []

    by_sheet: dict[str, list[tuple[int, dict[str, Any]]]] = {s.id: [] for s in sheets}
    set_counts: dict[int, dict[str, int]] = {}
    set_sheets: dict[int, set[str]] = {}
    set_indices: dict[int, list[int]] = {}
    per_sheet_set_counts: dict[str, dict[int, dict[str, int]]] = {s.id: {} for s in sheets}

    for i, p in enumerate(placements):
        if not isinstance(p, dict):
            add_err("format", f"placement {i}: không phải object", [i])
            continue
        sh_id = p.get("sheet")
        sid = p.get("set_id")
        pid = p.get("piece_id")

        if not isinstance(sh_id, str) or sh_id not in sheet_map:
            add_err("unknown_sheet", f"placement {i}: sheet {sh_id!r} không có trong danh sách tấm", [i], [sid])
            continue
        by_sheet[sh_id].append((i, p))

        if isinstance(sid, int) and not isinstance(sid, bool):
            set_indices.setdefault(sid, []).append(i)
            set_sheets.setdefault(sid, set()).add(sh_id)
            if pid in types:
                set_counts.setdefault(sid, {})[pid] = set_counts.get(sid, {}).get(pid, 0) + 1
                sc = per_sheet_set_counts[sh_id].setdefault(sid, {})
                sc[pid] = sc.get(pid, 0) + 1

    # 1. Kiểm hình học độc lập trên từng tấm thông qua src.verifier.verify
    per_sheet_reports: dict[str, dict[str, Any]] = {}
    global_min_gap: float | None = None
    sheets_used: list[str] = []

    raw_pieces = inp.get("pieces", [])
    for sh in sheets:
        entries = by_sheet[sh.id]
        if entries:
            sheets_used.append(sh.id)
        local_pls = [p for _, p in entries]
        global_idxs = [gi for gi, _ in entries]
        sheet_inp = {"L": sh.L, "W": sh.W, "pieces": raw_pieces}
        rep = verify(sheet_inp, {"placements": local_pls}, gap=gap, eps=eps)

        # Với chế độ cho tách, một tấm được phép chứa mảnh thuộc bộ tách sang tấm khác
        # -> lọc bỏ riêng mã lỗi 'incomplete_set' ở mức từng tấm, giữ nguyên 100% lỗi hình học.
        geom_errors = []
        for e in rep["errors"]:
            if allow_split and e["code"] == "incomplete_set":
                continue
            mapped_idxs = [global_idxs[li] for li in e["placements"] if 0 <= li < len(global_idxs)]
            mapped_err = {
                "code": e["code"],
                "sheet": sh.id,
                "message": f"[tấm {sh.id}] {e['message']}",
                "placements": mapped_idxs,
                "sets": list(e["sets"]),
            }
            geom_errors.append(mapped_err)
            errors.append(mapped_err)
            bad_placements.update(mapped_idxs)
            bad_sets.update(s for s in e["sets"] if isinstance(s, int) and not isinstance(s, bool))

        mg = rep["min_gap"]
        if mg is not None and (global_min_gap is None or mg < global_min_gap):
            global_min_gap = mg

        # Đếm số bộ nằm trọn trên tấm này
        full_on_sheet = 0
        for sid, cnts in per_sheet_set_counts[sh.id].items():
            if len(set_sheets.get(sid, ())) == 1 and all(cnts.get(t.id, 0) == t.quantity for t in types.values()):
                full_on_sheet += 1

        per_sheet_reports[sh.id] = {
            "id": sh.id,
            "L": sh.L,
            "W": sh.W,
            "area": sh.area,
            "num_placements": len(entries),
            "n_full_on_sheet": full_on_sheet,
            "min_gap": mg,
            "valid": len(geom_errors) == 0,
            "num_errors": len(geom_errors),
        }

    # 2. Kiểm tra đủ bộ trên toàn bộ các tấm & ràng buộc split_sets
    for sid in sorted(set_indices):
        cnts = set_counts.get(sid, {})
        wrong = [
            f"{t.id}: {cnts.get(t.id, 0)}/{t.quantity}"
            for t in types.values()
            if cnts.get(t.id, 0) != t.quantity
        ]
        if wrong:
            add_err(
                "incomplete_set",
                f"set {sid}: sai số lượng mảnh toàn cục ({', '.join(wrong[:5])}"
                f"{', ...' if len(wrong) > 5 else ''})",
                set_indices[sid],
                [sid],
            )
        if not allow_split and len(set_sheets.get(sid, ())) > 1:
            sh_list = ", ".join(sorted(set_sheets[sid]))
            add_err(
                "split_forbidden",
                f"set {sid}: bị tách qua nhiều tấm ({sh_list}) khi split_sets=False",
                set_indices[sid],
                [sid],
            )

    all_sets = set(set_indices)
    valid_sets = all_sets - bad_sets
    n = len(valid_sets)
    valid = len(errors) == 0
    n_strict = n if valid else 0

    split_count = sum(1 for sid in valid_sets if len(set_sheets.get(sid, ())) > 1)
    unsplit_count = n - split_count
    used_sheet_area = sum(sheet_map[sh_id].area for sh_id in sheets_used)

    return {
        "valid": valid,
        "n": n,
        "n_strict": n_strict,
        "n_submitted": len(all_sets),
        "split_sets_allowed": allow_split,
        "target_sets": target_sets,
        "split_count": split_count,
        "unsplit_count": unsplit_count,
        "sheets_used": sheets_used,
        "num_sheets_used": len(sheets_used),
        "num_sheets_total": len(sheets),
        "total_sheet_area": total_sheet_area,
        "used_sheet_area": used_sheet_area,
        "WA": total_sheet_area - n * set_area,
        "WA_strict": total_sheet_area - n_strict * set_area,
        "WA_used": used_sheet_area - n * set_area if used_sheet_area > 0 else 0.0,
        "utilization": (n * set_area / total_sheet_area) if total_sheet_area > 0 else 0.0,
        "utilization_used": (n * set_area / used_sheet_area) if used_sheet_area > 0 else 0.0,
        "set_area": set_area,
        "num_placements": len(placements),
        "min_gap": global_min_gap,
        "gap": gap,
        "eps": eps,
        "per_sheet": per_sheet_reports,
        "errors": errors,
        "bad_sets": sorted(bad_sets),
        "bad_placements": sorted(bad_placements),
    }
