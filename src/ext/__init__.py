"""Gói Mở rộng 1 (MR1): Xếp nhiều tấm vải (multi-sheet irregular fabric nesting)."""
from __future__ import annotations

from src.ext.multi_bounds import MultiBounds, multi_upper_bounds
from src.ext.multi_verifier import SAFE_GAP_MR1, SheetSpec, load_multi_problem, verify_multi

__all__ = [
    "SAFE_GAP_MR1",
    "SheetSpec",
    "MultiBounds",
    "load_multi_problem",
    "verify_multi",
    "multi_upper_bounds",
]
