"""Cấu hình web demo: muốn mở rộng thì sửa file này là chính.

- Thêm phiên bản: thêm một `Version(...)` vào VERSIONS (cờ solve.py, hoặc trỏ `repo` sang nhánh khác).
- Thêm tham số: thêm một `Param(...)` vào PARAMS. Nếu tham số chỉ là một cờ của solve.py thì khai báo `cli`
  là đủ; nếu cần xử lý trước/sau khi giải (như khe) thì viết thêm ở jobs.py.
- Thêm đề mẫu: thêm một dòng vào SAMPLES.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

WEB_DIR = Path(__file__).resolve().parent
ROOT = WEB_DIR.parent                           # repo chứa solve.py
DATA_DIR = ROOT.parent / "ITHackathon" / "train"  # dataset nằm ngoài repo (không commit)
STRESS_DIR = ROOT / "tests" / "stress"
RUNS_DIR = WEB_DIR / "runs"                     # mỗi lần chạy một thư mục con
UPLOAD_DIR = WEB_DIR / "uploads"                # file input người dùng tải lên
HOST, PORT = "127.0.0.1", 8765
MAX_UPLOAD_BYTES = 10 * 1024 * 1024


@dataclass(frozen=True)
class Version:
    """Một phiên bản solver hiện trên giao diện."""

    id: str                          # khóa duy nhất (chữ thường, số, gạch ngang)
    ten: str                         # tên hiện trên giao diện
    mo_ta: str
    args: tuple[str, ...]            # cờ thêm cho solve.py (ngoài input, output và cờ của tham số)
    luong: int                       # số luồng CPU phiên bản dùng (để hiển thị)
    gioi_han_goc: float | None       # độ lệch trục tối đa; None = xoay tự do
    so_lieu: str = ""                # số liệu đã đo, hiển thị để tham khảo
    repo: Path = ROOT                # thư mục chứa solve.py; đổi để chạy nhánh khác
    lenh: tuple[str, ...] = ("uv", "run", "python", "solve.py")


VERSIONS: tuple[Version, ...] = (
    Version(
        id="manh-nhat",
        ten="Bản mạnh nhất hiện tại",
        mo_ta="Ghép C++ + Python, 8 luồng, xoay tự do (nhánh thang-mihu-8luong). "
              "Tự chia nhân theo đề: phần lớn đề dồn hết cho C++.",
        args=("--cpp", "ghep", "--luong", "8", "--goc-mbr", "tatca"),
        luong=8,
        gioi_han_goc=None,
        so_lieu="EVAL-20, 30 s: 392 bộ (bản ≤ 8° được 388, mihu v5 được 390)",
    ),
    Version(
        id="1luong-tudo",
        ten="1 luồng mạnh nhất, không giới hạn góc",
        mo_ta="Chỉ C++ 1 luồng (ghép khối tuần hoàn + cặp keyhole + GLS), xoay theo hộp bao nhỏ nhất cho mọi mảnh.",
        args=("--cpp", "chi", "--luong", "1", "--goc-mbr", "tatca"),
        luong=1,
        gioi_han_goc=None,
        so_lieu="Kaggle 1000 đề (bản ghep-cpp): C++ 1 luồng 18,426 bộ/đề, Python 1 luồng 18,255",
    ),
    Version(
        id="1luong-8do",
        ten="1 luồng mạnh nhất, góc ≤ 8°",
        mo_ta="Chỉ C++ 1 luồng, chỉ xoay lệch trục khi mảnh lệch ≤ 8° (chuẩn xưởng may), còn lại bội số 90°.",
        args=("--cpp", "chi", "--luong", "1", "--goc-mbr", "duoi8"),
        luong=1,
        gioi_han_goc=8.0,
        so_lieu="Cùng lõi với bản 2, thêm --max-tilt 8 cho C++",
    ),
)


@dataclass(frozen=True)
class Param:
    """Một tham số chỉnh được trên giao diện (ô số)."""

    key: str
    ten: str
    mac_dinh: float
    min: float
    max: float
    buoc: float
    don_vi: str = ""
    goi_y: str = ""
    cli: Callable[[float], list[str]] | None = None  # giá trị -> cờ solve.py; None = jobs.py tự xử lý


PARAMS: tuple[Param, ...] = (
    Param("time", "Thời gian chạy", 30, 5, 115, 5, "giây",
          "Đề cho tối đa 120 s mỗi bộ test; bản nộp dùng 115 s.",
          cli=lambda v: ["--time", f"{v:g}"]),
    Param("khe", "Khe tối thiểu giữa 2 mảnh", 1.0, 1.0, 20.0, 0.5, "mm",
          "Đề yêu cầu ≥ 1 mm. Khe lớn hơn: web phình mỗi mảnh thêm (khe − 1)/2 trước khi giải "
          "rồi trả về mảnh gốc, nên dùng được với mọi phiên bản."),
)

# Đề mẫu: (đường dẫn, mô tả). Mô tả None = lấy từ tests/stress/manifest.json. File không tồn tại thì bỏ qua.
SAMPLES: tuple[tuple[Path, str | None], ...] = (
    (DATA_DIR / "set_000000.json", "Đề ví dụ trong README"),
    (DATA_DIR / "set_000536.json", "Đề nhỏ nhất, 37 mảnh/bộ"),
    (DATA_DIR / "set_000972.json", "Đề nhỏ, 16 loại mảnh"),
    (DATA_DIR / "set_000219.json", "Đề trung bình"),
    (DATA_DIR / "set_000054.json", "Đề khá lớn"),
    (DATA_DIR / "set_000966.json", "Đề lớn nhất, mảnh thon dài"),
    (STRESS_DIR / "s01_circles_only.json", None),
    (STRESS_DIR / "s06_diagonal_only.json", None),
    (STRESS_DIR / "s09_max_types.json", None),
    (STRESS_DIR / "s10_concave_LTU_star.json", None),
    (STRESS_DIR / "s14_huge_plus_sand.json", None),
)


def version_by_id(vid: str) -> Version | None:
    """Tìm phiên bản theo id."""
    return next((v for v in VERSIONS if v.id == vid), None)


def clamp_params(raw: dict) -> dict[str, float]:
    """Lấy giá trị tham số từ yêu cầu, thiếu thì dùng mặc định, ngoài khoảng thì kẹp lại."""
    out = {}
    for p in PARAMS:
        try:
            v = float(raw.get(p.key, p.mac_dinh))
        except (TypeError, ValueError):
            v = p.mac_dinh
        out[p.key] = min(p.max, max(p.min, v))
    return out
