"""Test chạy nhiều tiến trình cho một đề (solve.py --luong, src/song_song.py).

Chạy: uv run -q --with pytest python -m pytest -q tests/test_song_song.py
"""
from __future__ import annotations

import json
import os
import tempfile
import time
import unittest
from unittest import mock

import solve
from src import placer
from src.io_json import read_problem
from src.placer import portfolio_from_names
from src.song_song import chay_song_song, co_fork, so_luong
from src.timer import Deadline
from src.verifier import verify

INP = {"L": 600, "W": 150, "pieces": [
    {"id": "L", "quantity": 2, "vertices": [[0, 0], [60, 0], [60, 15], [15, 15], [15, 45], [0, 45]]},
    {"id": "T", "quantity": 1, "vertices": [[0, 0], [50, 0], [25, 40]]},
    {"id": "C", "quantity": 1, "radius": 12}]}
FLAGS = dict(portfolio=portfolio_from_names("=xk_mbr"), use_gls=False, retry="moi", gls_gan=1.0)


class _Co:
    """SoChung giả: get() trả về giá trị cố định, ghi lại các lần push."""

    def __init__(self, v: int) -> None:
        self.v, self.pushed = v, []

    def get(self) -> int:
        return self.v

    def push(self, n: int) -> None:
        self.pushed.append(n)


def _problem():
    d = tempfile.mkdtemp()
    path = os.path.join(d, "in.json")
    with open(path, "w") as f:
        json.dump(INP, f)
    return path, read_problem(path)


@unittest.skipUnless(co_fork(), "cần fork")
class TestChaySongSong(unittest.TestCase):
    def test_gom_ket_qua_va_so_chung(self) -> None:
        """Mỗi tiến trình đẩy số của mình; tiến trình chính thấy được số lớn nhất; kết quả sắp n giảm dần."""
        def chay(i: int, chung) -> tuple[int, list]:
            chung.push(10 + i)
            time.sleep(0.3)
            return 10 + i + (chung.get() >= 12), [i]

        out = chay_song_song(3, chay, Deadline(5.0))
        self.assertEqual([(n, i) for n, i, _ in out], [(13, 2), (12, 1), (11, 0)])

    def test_tien_trinh_phu_loi(self) -> None:
        """Tiến trình phụ lỗi: bỏ qua nó, vẫn có kết quả của tiến trình chính."""
        def chay(i: int, chung) -> tuple[int, list]:
            if i:
                raise RuntimeError("hỏng")
            return 5, []

        self.assertEqual([(n, i) for n, i, _ in chay_song_song(2, chay, Deadline(5.0))], [(5, 0)])

    def test_solve_nhieu_luong_hop_le(self) -> None:
        """solve(luong=2): nghiệm hợp lệ ở khe 1,0005, log lượt thử có bản ghi tổng kết các luồng."""
        _, (inp, L, W, types) = _problem()
        log: list[dict] = []
        placements, rep = solve.solve(inp, L, W, types, Deadline(4.0), trial_log=log.append, luong=2, **FLAGS)
        self.assertTrue(rep["valid"])
        self.assertGreater(rep["n"], 0)
        self.assertTrue(verify(inp, {"placements": placements}, gap=1.0005)["valid"])
        tong = [d for d in log if d.get("cfg") == "luong"]
        self.assertEqual(len(tong), 1)
        self.assertEqual(tong[0]["n"], rep["n"])


class TestBlfChung(unittest.TestCase):
    def test_dat_can_tren_chung_thi_dung(self) -> None:
        """Số chung đã bằng cận trên: blf_phase không chạy lượt tìm mục tiêu nào."""
        _, (inp, L, W, types) = _problem()
        p = placer.prepare(L, W, types)
        cfg = placer.CONFIGS["xk_mbr"]
        logs: list[dict] = []
        r = placer.blf_phase(p, L, W, types, cfg, Deadline(5.0), Deadline(5.0), use_gls=False, retry="moi",
                             trial_log=logs.append, chung=_Co(p.n_ub))
        self.assertEqual(logs, [])
        self.assertLessEqual(r.n, p.n_ub)

    def test_nham_tren_so_chung(self) -> None:
        """Số chung = k: mọi lượt tìm mục tiêu đều nhắm trên k; tiến trình phụ (bo_goc) không chạy trạng thái gốc."""
        _, (inp, L, W, types) = _problem()
        p = placer.prepare(L, W, types)
        k = max(1, p.n_ub - 2)
        cfg = placer.CONFIGS["xk_mbr"]
        for bo_goc in (False, True):
            logs: list[dict] = []
            co = _Co(k)
            placer.blf_phase(p, L, W, types, cfg, Deadline(3.0), Deadline(3.0), use_gls=False, retry="moi",
                             trial_log=logs.append, chung=co, bo_goc=bo_goc)
            self.assertTrue(logs)
            self.assertTrue(all(d["target"] > k for d in logs), [d["target"] for d in logs])
            if bo_goc:
                self.assertTrue(all(d["move"] != "none" for d in logs))


class TestCli(unittest.TestCase):
    def test_co_luong(self) -> None:
        """--luong mặc định 1; --luong 2 truyền min(2, số nhân) xuống solve()."""
        path, _ = _problem()
        out = path.replace("in.json", "out.json")
        for extra, want in (([], 1), (["--luong", "2"], so_luong(2))):
            with mock.patch.object(solve, "solve", return_value=([], {"n": 0, "WA": 0.0, "utilization": 0.0})) as m:
                solve.main([path, out, "--time", "30", "--bound-stop", "off"] + extra)
            self.assertEqual(m.call_args.kwargs["luong"], want, extra)


if __name__ == "__main__":
    unittest.main()
