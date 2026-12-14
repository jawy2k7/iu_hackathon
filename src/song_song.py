"""Chạy một đề trên nhiều tiến trình (solve.py --luong N). Ý từ solver C++ nhánh mihu: tận dụng nhiều nhân CPU.

Tiến trình chính (i = 0) chạy đúng cấu hình bản nộp. N - 1 tiến trình phụ chạy cùng cấu hình nhưng khác seed.
Mọi tiến trình dùng chung số bộ tốt nhất (SoChung): tiến trình nào xếp được n bộ thì cả nhóm chuyển sang nhắm n + 1,
nên N tiến trình cùng thử mục tiêu kế tiếp bằng N chuỗi nước đi khác nhau, gần giống một máy nhanh hơn.
Hết giờ, tiến trình chính nhận bố cục của mọi tiến trình và giữ bố cục nhiều bộ nhất.

Chỉ dùng cách "fork" (Linux, macOS): tiến trình con thừa hưởng hàm Numba đã biên dịch, không phải nạp lại.
Không có fork (Windows) thì chạy 1 tiến trình như cũ.
"""
from __future__ import annotations

import multiprocessing as mp
import os
import queue as _queue
from typing import Any, Callable

from src.timer import Deadline


class SoChung:
    """Số bộ tốt nhất dùng chung giữa các tiến trình (chỉ tăng).

    >>> c = SoChung(mp.get_context())
    >>> c.push(5); c.push(3); c.get()
    5
    """

    def __init__(self, ctx: Any) -> None:
        self._v = ctx.Value("i", 0)

    def get(self) -> int:
        return int(self._v.value)

    def push(self, n: int) -> None:
        with self._v.get_lock():
            if n > self._v.value:
                self._v.value = int(n)


def so_nhan() -> int:
    """Số nhân CPU tiến trình này được dùng (tôn trọng giới hạn affinity/cgroup trên Linux)."""
    try:
        return len(os.sched_getaffinity(0))
    except AttributeError:  # macOS, Windows
        return os.cpu_count() or 1


def co_fork() -> bool:
    return "fork" in mp.get_all_start_methods()


def so_luong(yeu_cau: int) -> int:
    """--luong: 0 = theo số nhân; luôn không quá số nhân; không có fork thì 1.

    >>> so_luong(1)
    1
    """
    if not co_fork():
        return 1
    n = so_nhan()
    return max(1, n if yeu_cau <= 0 else min(yeu_cau, n))


def _con(i: int, chay: Callable, chung: SoChung, q: Any) -> None:
    """Thân tiến trình phụ: chạy rồi gửi (i, n, layout) về; lỗi thì gửi n = -1."""
    try:
        n, layout = chay(i, chung)
        q.put((i, int(n), layout))
    except BaseException as e:  # không để tiến trình phụ làm hỏng cả lời giải
        q.put((i, -1, f"{type(e).__name__}: {e}"))


def chay_song_song(n_luong: int, chay: Callable[[int, SoChung], tuple[int, list]], deadline: Deadline,
                   cho_them: float = 2.0, log=None) -> list[tuple[int, int, list]]:
    """Chạy chay(i, chung) ở n_luong tiến trình (i = 0 ở tiến trình này). Trả về [(n, i, layout)] của các tiến
    trình xong kịp (chờ tối đa tới hạn + cho_them giây), sắp theo n giảm dần, cùng n thì i nhỏ trước.
    """
    ctx = mp.get_context("fork")
    chung = SoChung(ctx)
    q = ctx.Queue()
    procs = []
    for i in range(1, n_luong):
        pr = ctx.Process(target=_con, args=(i, chay, chung, q), daemon=True)
        pr.start()
        procs.append(pr)
    n0, layout0 = chay(0, chung)
    out = [(int(n0), 0, layout0)]
    for _ in procs:  # đọc hết hàng đợi trước khi join (gói lớn sẽ chặn tiến trình con nếu chưa ai đọc)
        try:
            i, n, layout = q.get(timeout=max(0.2, deadline.left() + cho_them))
        except _queue.Empty:
            if log:
                log("luồng: hết giờ chờ tiến trình phụ")
            break
        if n < 0:
            if log:
                log(f"luồng {i}: lỗi {layout}")
            continue
        out.append((n, i, layout))
    for pr in procs:
        pr.join(timeout=0.2)
        if pr.is_alive():
            pr.terminate()
    out.sort(key=lambda e: (-e[0], e[1]))
    return out


if __name__ == "__main__":
    import doctest
    print(doctest.testmod())
