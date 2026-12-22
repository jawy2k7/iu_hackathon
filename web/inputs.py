"""Danh sách file input: đề mẫu (config.SAMPLES) và file người dùng tải lên (config.UPLOAD_DIR)."""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.verifier import check_input, load_problem  # noqa: E402

from config import SAMPLES, STRESS_DIR, UPLOAD_DIR  # noqa: E402


def _manifest() -> dict[str, str]:
    """Mô tả các ca stress lấy từ tests/stress/manifest.json."""
    try:
        data = json.loads((STRESS_DIR / "manifest.json").read_text(encoding="utf-8"))
        return {d["file"]: d.get("description", "") for d in data}
    except Exception:
        return {}


def _thong_tin(path: Path) -> dict[str, Any]:
    """Số loại mảnh, mảnh/bộ, cận diện tích của một đề."""
    inp = json.loads(path.read_text(encoding="utf-8"))
    L, W, types = load_problem(inp)
    area = sum(t.quantity * t.area for t in types.values())
    return {"L": L, "W": W, "so_loai": len(types), "manh_bo": sum(t.quantity for t in types.values()),
            "can_dien_tich": int(L * W // area) if area > 0 else 0,
            "co_tron": any(t.pts is None for t in types.values())}


def danh_sach() -> list[dict[str, Any]]:
    """Mọi input chọn được: [{id, ten, nhom, mo_ta, ...thông tin đề}]."""
    man = _manifest()
    items = []
    for path, mo_ta in SAMPLES:
        if not path.is_file():
            continue
        nhom = "Quần denim và ca giới hạn" if path.parent == STRESS_DIR else "Đề mẫu (train)"
        pref = "stress" if path.parent == STRESS_DIR else "train"
        items.append({"id": f"{pref}/{path.stem}", "ten": path.stem, "nhom": nhom,
                      "mo_ta": mo_ta if mo_ta is not None else man.get(path.name, ""), "_path": path})
    if UPLOAD_DIR.is_dir():
        for path in sorted(UPLOAD_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            items.append({"id": f"upload/{path.stem}", "ten": path.stem, "nhom": "Đã tải lên",
                          "mo_ta": "file người dùng tải lên", "_path": path})
    out = []
    for it in items:
        try:
            it.update(_thong_tin(it["_path"]))
        except Exception:
            continue  # file hỏng: không hiện
        out.append(it)
    return out


def tim(input_id: str) -> dict[str, Any] | None:
    """Tìm input theo id; trả về cả đường dẫn (khóa _path)."""
    return next((it for it in danh_sach() if it["id"] == input_id), None)


def _ten_file_an_toan(ten: str) -> str:
    """Bỏ dấu tiếng Việt, chỉ giữ chữ, số, '_' và '-'. Ví dụ: 'Đề thử 1' -> 'De_thu_1'."""
    s = unicodedata.normalize("NFD", ten.replace("đ", "d").replace("Đ", "D"))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^A-Za-z0-9_-]+", "_", s).strip("_")[:60] or "input"


def luu_tai_len(ten: str, noi_dung: str) -> dict[str, Any]:
    """Kiểm tra rồi lưu file người dùng tải lên. Báo ValueError (tiếng Việt) nếu file không hợp lệ."""
    try:
        inp = json.loads(noi_dung)
    except json.JSONDecodeError as e:
        raise ValueError(f"không phải JSON hợp lệ (dòng {e.lineno}, cột {e.colno})") from None
    try:
        load_problem(inp)
    except ValueError as e:
        raise ValueError(f"sai định dạng đề: {e}") from None
    canh_bao = check_input(inp)
    stem = _ten_file_an_toan(Path(ten).stem)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    path, k = UPLOAD_DIR / f"{stem}.json", 2
    while path.exists() and path.read_text(encoding="utf-8") != noi_dung:
        path, k = UPLOAD_DIR / f"{stem}-{k}.json", k + 1
    path.write_text(noi_dung, encoding="utf-8")
    it = tim(f"upload/{path.stem}")
    if it is None:
        raise ValueError("không đọc lại được file vừa lưu")
    it["canh_bao"] = canh_bao[:5]
    return it


def cong_khai(it: dict[str, Any]) -> dict[str, Any]:
    """Bỏ các khóa nội bộ (đường dẫn) trước khi gửi cho trình duyệt."""
    return {k: v for k, v in it.items() if not k.startswith("_")}
