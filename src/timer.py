"""Hẹn giờ: dừng trước giới hạn 2 phút của đề."""
from __future__ import annotations

import time


class Deadline:
    """Mốc dừng tính từ thời điểm start (mặc định: lúc tạo)."""

    def __init__(self, seconds: float, start: float | None = None) -> None:
        self.end = (time.monotonic() if start is None else start) + seconds

    def left(self) -> float:
        """Số giây còn lại (có thể âm)."""
        return self.end - time.monotonic()

    def expired(self) -> bool:
        """Đã hết giờ chưa."""
        return self.left() <= 0.0
