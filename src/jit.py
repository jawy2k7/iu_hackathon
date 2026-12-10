"""Bọc numba.njit để cache biên dịch không bao giờ làm solver crash.

Numba ghi cache vào src/__pycache__. Nếu máy chấm chép repo vào thư mục chỉ cho đọc và
HOME cũng không ghi được, `@njit(cache=True)` ném RuntimeError ngay lúc import -> không có
output. Ở đây: thư mục cạnh mã nguồn không ghi được thì chuyển cache sang thư mục tạm;
thư mục tạm cũng không ghi được thì tắt cache (vẫn chạy, chỉ phải biên dịch lại mỗi lần).
"""
from __future__ import annotations

import os
import tempfile


def _writable(d: str) -> bool:
    """Tạo được thư mục d và ghi được một file thử vào đó không."""
    try:
        os.makedirs(d, exist_ok=True)
        fd, p = tempfile.mkstemp(dir=d)
        os.close(fd)
        os.remove(p)
        return True
    except OSError:
        return False


def _setup_cache() -> bool:
    """Chọn chỗ ghi cache cho Numba; trả về False nếu không có chỗ nào ghi được."""
    user = os.environ.get("NUMBA_CACHE_DIR")
    if user:
        if _writable(user):
            return True
        os.environ.pop("NUMBA_CACHE_DIR")
    if _writable(os.path.join(os.path.dirname(os.path.abspath(__file__)), "__pycache__")):
        return True
    tmp = os.path.join(tempfile.gettempdir(), "iu_nesting_numba_cache")
    if _writable(tmp):
        os.environ["NUMBA_CACHE_DIR"] = tmp
        return True
    return False


CACHE_OK = _setup_cache()

import numba  # noqa: E402  (phải import sau khi đặt NUMBA_CACHE_DIR)

if CACHE_OK and os.environ.get("NUMBA_CACHE_DIR"):
    numba.config.CACHE_DIR = os.environ["NUMBA_CACHE_DIR"]  # phòng khi numba đã được import trước


def njit(*args, cache: bool = True, **kw):
    """Như numba.njit, nhưng chỉ bật cache khi có chỗ ghi được."""
    return numba.njit(*args, cache=cache and CACHE_OK, **kw)
