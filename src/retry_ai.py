"""AI chọn nước đi khi một lượt BLF tìm mục tiêu thất bại (--retry ai / tanso).

- Đặc trưng của một cặp (trạng thái, nước đi): dùng CHUNG cho huấn luyện (scripts/train_retry.py) và lúc chạy.
- Mô hình LightGBM xuất JSON (booster.dump_model()), suy luận bằng Python thuần: mỗi cây được dịch thành một
  hàm if/else (compile một lần lúc nạp), nên mỗi quyết định (vài nước đi) chỉ tốn cỡ 0,1–0,5 ms.
- File mô hình: models/retry_ai.json (toàn bộ dữ liệu, cho bản nộp) và models/retry_ai_fold{k}.json (cho --ml-oof).
  Spec: {"version": 1, "kind": "reg" | "clf" | "mix", "label": ..., "features": [...], "booster": {...},
         "booster_clf": {...} (chỉ "mix"), "lam": float (chỉ "mix"), "tanso": ["M1", ...]}  (tanso: thứ tự nước theo tỉ lệ thành công chung trên dữ liệu huấn luyện)

Chạy thử:
    uv run python -m src.retry_ai models/retry_ai.json ../ITHackathon/train/set_000000.json
"""
from __future__ import annotations

import json
import math
import os
from typing import Any

from src.features import STATIC_NAMES, _hull_stats, static_features

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(ROOT, "models")
MOVES = ("M1", "M2", "M3", "M4", "M5", "M6")

DEC_NAMES = ["target", "gap_t", "tgt_ub", "prev_pf", "prev_sets_t", "fail_pos", "fail_pos_rel", "fail_frac",
             "n_tried", "time_left", "n_cands"]
TYPE_NAMES = ["f_area_rel", "f_share", "f_qty", "f_conv", "f_rect", "f_aspect", "f_verts", "f_area_rank", "f_ang",
              "f_pair"]
MOVE_NAMES = [f"is_{m}" for m in MOVES] + ["new_pos_rel", "dpos_rel", "swap_pos_rel", "swap_has_fail", "new_ang"]
FEATURES = STATIC_NAMES + DEC_NAMES + TYPE_NAMES + MOVE_NAMES + ["nen_mbr"]  # nen_mbr: 1 = nền góc MBR (A2)


def type_geom(types: list) -> list[dict[str, float]]:
    """Hình học từng loại mảnh: diện tích tương đối, phần diện tích trong bộ, độ lồi, độ chữ nhật, tỉ lệ cạnh.

    >>> from src.verifier import PieceType
    >>> g = type_geom([PieceType("a", 2, pts=[(0, 0), (10, 0), (10, 5), (0, 5)])])
    >>> round(g[0]["f_conv"], 3), round(g[0]["f_share"], 3)
    (1.0, 1.0)
    """
    out = []
    for t in types:
        if t.pts is None:
            a = math.pi * t.radius ** 2
            out.append(dict(area=a, f_qty=float(t.quantity), f_conv=1.0, f_rect=math.pi / 4, f_aspect=1.0,
                            f_verts=0.0))
            continue
        hull, diam, minw, rect = _hull_stats(t.pts)
        a = t.area
        out.append(dict(area=a, f_qty=float(t.quantity), f_conv=a / hull if hull > 0 else 1.0,
                        f_rect=a / rect if rect > 0 else 1.0, f_aspect=diam / minw if minw > 1e-9 else 1e3,
                        f_verts=float(len(t.pts))))
    amax = max((g["area"] for g in out), default=1.0) or 1.0
    tot = sum(g["area"] * g["f_qty"] for g in out) or 1.0
    rank = sorted(range(len(out)), key=lambda i: -out[i]["area"])
    n = max(1, len(out) - 1)
    for r, i in enumerate(rank):
        g = out[i]
        g["f_area_rel"] = g["area"] / amax
        g["f_share"] = g["area"] * g["f_qty"] / tot
        g["f_area_rank"] = r / n
    return out


def move_feats(name: str, param: Any, new_order: list[int] | tuple[int, ...], fail_t: int, fail_pos: int,
               new_ang: int | None, cur_ang: int) -> dict[str, float]:
    """Đặc trưng của một nước đi (tên, tham số, thứ tự mới, tập góc mới của loại hỏng)."""
    n = max(1, len(new_order) - 1)
    new_pos = list(new_order).index(fail_t)
    f = {f"is_{m}": float(name == m) for m in MOVES}
    f["new_pos_rel"] = new_pos / n
    f["dpos_rel"] = (new_pos - fail_pos) / n
    if name == "M3":
        i = int(param)
        f["swap_pos_rel"] = i / n
        f["swap_has_fail"] = float(fail_pos in (i, i + 1))
    elif name == "M5":
        a, b = (int(v) for v in param)
        f["swap_pos_rel"] = -1.0
        f["swap_has_fail"] = float(fail_t in (a, b))
    else:
        f["swap_pos_rel"] = -1.0
        f["swap_has_fail"] = float(name in ("M1", "M2"))
    f["new_ang"] = float(cur_ang if new_ang is None else new_ang)
    return f


def decision_feats(static: dict[str, float], geom: list[dict[str, float]], target: int, lvl: int, n_ub: int,
                   prev: dict, n_tried: int, time_left: float, n_cands: int, n_types: int,
                   fail_ang: int, fail_pair: int) -> dict[str, float]:
    """Đặc trưng của trạng thái lúc quyết định (chung cho mọi nước đi). prev: kết quả lượt trước (fail_type, ...)."""
    ft = int(prev["fail_type"])
    f = {k: float(static[k]) for k in STATIC_NAMES}
    f.update(target=float(target), gap_t=float(target - lvl), tgt_ub=target / n_ub if n_ub > 0 else 0.0,
             prev_pf=float(prev["placed_frac"]), prev_sets_t=prev["n_sets"] / max(1, target),
             fail_pos=float(prev["fail_pos"]), fail_pos_rel=prev["fail_pos"] / max(1, n_types - 1),
             fail_frac=prev["fail_placed"] / max(1, prev["fail_need"]), n_tried=float(n_tried),
             time_left=float(time_left), n_cands=float(n_cands), nen_mbr=1.0)
    g = geom[ft]
    for k in TYPE_NAMES[:-2]:
        f[k] = float(g[k])
    f["f_ang"] = float(fail_ang)
    f["f_pair"] = float(fail_pair)
    return f


# ---------------------------------------------------------------- suy luận Python thuần

def _tree_src(node: dict[str, Any], idx: dict[int, str], depth: int) -> list[str]:
    """Dịch một cây LightGBM thành mã if/else (chỉ phép chia '<=', thiếu giá trị đi theo default_left)."""
    pad = "    " * depth
    if "leaf_value" in node:
        return [f"{pad}return {float(node['leaf_value'])!r}"]
    if node.get("decision_type", "<=") != "<=":
        raise ValueError("chỉ hỗ trợ phép chia '<='")
    v = f"x[{int(node['split_feature'])}]"
    thr = float(node["threshold"])
    mt = node.get("missing_type", "None")
    left = node.get("default_left", True)
    if mt == "NaN":
        cond = f"({v} <= {thr!r})" + (f" or ({v} != {v})" if left else f" and ({v} == {v})")
    elif mt == "Zero":
        raise ValueError("không hỗ trợ missing_type Zero")
    else:
        cond = f"({v} <= {thr!r})"
    return ([f"{pad}if {cond}:"] + _tree_src(node["left_child"], idx, depth + 1)
            + [f"{pad}else:"] + _tree_src(node["right_child"], idx, depth + 1))


class MoveModel:
    """Mô hình chấm điểm nước đi (đọc JSON). kind = "reg": điểm = placed_frac dự đoán; "clf": P(success);
    "mix": placed_frac dự đoán + lam * P(success)."""

    def __init__(self, spec: dict[str, Any]) -> None:
        self.features: list[str] = list(spec["features"])
        self.kind: str = spec.get("kind", "reg")
        self.tanso: list[str] = list(spec.get("tanso", []))
        self.spec = spec
        booster = spec["booster"]
        names = booster.get("feature_names")
        if names and list(names) != self.features:
            raise ValueError("thứ tự đặc trưng trong booster khác với 'features'")
        self._trees = self._compile(booster)
        # kind "mix": điểm = placed_frac dự đoán + lam * P(success) (booster_clf); xem results/retry_ai_report.md
        self.lam = float(spec.get("lam", 0.0))
        self._trees_clf = self._compile(spec["booster_clf"]) if self.kind == "mix" else ()

    @staticmethod
    def _compile(booster: dict[str, Any]) -> tuple:
        src = []
        for k, t in enumerate(booster["tree_info"]):
            src.append(f"def _t{k}(x):")
            src += _tree_src(t["tree_structure"], {}, 1)
        src.append("TREES = (" + ", ".join(f"_t{k}" for k in range(len(booster["tree_info"]))) + ",)")
        ns: dict[str, Any] = {}
        exec(compile("\n".join(src), "<retry_ai>", "exec"), ns)  # noqa: S102 - mã sinh từ cây của chính ta
        return ns["TREES"]

    @classmethod
    def load(cls, path: str) -> "MoveModel":
        with open(path, encoding="utf-8") as f:
            return cls(json.load(f))

    def raw(self, feats: dict[str, float]) -> float:
        x = [float(feats.get(k, math.nan)) for k in self.features]
        return sum(t(x) for t in self._trees)

    def score(self, feats: dict[str, float]) -> float:
        """Điểm để xếp hạng nước đi (càng cao càng tốt)."""
        r = self.raw(feats)
        if self.kind == "clf":
            return 1.0 / (1.0 + math.exp(-r))
        if self.kind == "mix":
            x = [float(feats.get(k, math.nan)) for k in self.features]
            c = sum(t(x) for t in self._trees_clf)
            return r + self.lam / (1.0 + math.exp(-c))
        return r


def model_path(input_path: str | None, oof: bool = False, model_dir: str | None = None) -> str:
    """models/retry_ai.json, hoặc với oof: mô hình của fold KHÔNG chứa đề này (đề ngoài folds.json: bản đầy đủ)."""
    model_dir = model_dir or MODEL_DIR
    full = os.path.join(model_dir, "retry_ai.json")
    if not oof:
        return full
    name = os.path.splitext(os.path.basename(input_path or ""))[0]
    with open(os.path.join(model_dir, "folds.json"), encoding="utf-8") as f:
        folds = json.load(f)
    k = folds.get("folds", folds).get(name)
    return full if k is None else os.path.join(model_dir, f"retry_ai_fold{int(k)}.json")


def make_policy(mode: str, input_path: str, L: float, W: float, types: list, oof: bool = False, log=None,
                model_dir: str | None = None):
    """Trả về hàm policy(cands, ctx) -> tên nước, cho blf_phase. Lỗi khi nạp thì ném ngoại lệ (solve.py quay về moi).

    mode "ai": nước có điểm mô hình cao nhất; "tanso": nước đầu tiên theo thứ tự tỉ lệ thành công chung.
    """
    path = model_path(input_path, oof, model_dir)
    model = MoveModel.load(path)
    if log:
        log(f"retry {mode}: dùng {path}")
    if mode == "tanso":
        order = model.tanso or ["M1", "M2", "M4", "M6", "M3", "M5"]

        def pol_tanso(cands: dict, ctx: dict) -> str:
            return next((m for m in order if m in cands), sorted(cands)[0])
        return pol_tanso
    static = static_features(L, W, types)
    geom = type_geom(types)

    def pol_ai(cands: dict, ctx: dict) -> str:
        prev, st = ctx["prev"], ctx["state"]
        if not prev or prev.get("fail_type") is None:
            raise ValueError("không có loại hỏng")
        ft = int(prev["fail_type"])
        cur_ang = st.ang[ft] if st.ang else 0
        pairs = ctx.get("pairs")
        fail_pair = int(pairs[ft]) if pairs is not None else int(st.flags[ft])
        base = decision_feats(static, geom, ctx["target"], ctx["lvl"], ctx["n_ub"], prev, ctx["n_tried"],
                              ctx["time_left_frac"], len(cands), len(st.order), cur_ang, fail_pair)
        best, best_s = None, -math.inf
        for name in sorted(cands):
            prm, ns = cands[name]
            f = dict(base)
            f.update(move_feats(name, prm, ns.order, ft, int(prev["fail_pos"]),
                                ns.ang[ft] if ns.ang else None, cur_ang))
            s = model.score(f)
            if not math.isfinite(s):
                raise ValueError("điểm không hữu hạn")
            if s > best_s:
                best, best_s = name, s
        return best
    return pol_ai


if __name__ == "__main__":
    import sys
    import time

    from src.io_json import read_problem
    from src.retry import State

    m = MoveModel.load(sys.argv[1])
    _, L, W, types = read_problem(sys.argv[2])
    pol = make_policy("ai", sys.argv[2], L, W, types, model_dir=os.path.dirname(os.path.abspath(sys.argv[1])))
    n = len(types)
    st = State(tuple(range(n)), (False,) * n, ang=(0,) * n)
    ft = n - 1
    cands = {"M1": (ft, State((ft,) + tuple(range(n - 1)), st.flags, ang=st.ang)),
             "M6": (ft, State(st.order, st.flags, ang=(0,) * (n - 1) + (1,)))}
    ctx = dict(target=20, lvl=19, n_ub=25, state=st, n_tried=3, time_left_frac=0.5, pairs=[0] * n,
               prev=dict(fail_type=ft, fail_pos=n - 1, placed_frac=0.9, n_sets=10, fail_placed=5, fail_need=20))
    t0 = time.perf_counter()
    for _ in range(100):
        ch = pol(cands, ctx)
    print(f"chọn {ch}; {(time.perf_counter() - t0) * 10:.3f} ms / quyết định")
