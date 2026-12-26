"""Tính 8 chỉ tiêu của mục 3.2 từ file kết quả."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any, Mapping

from chung_ket.don_hang import DonHang


@dataclass(frozen=True)
class ChiTieu:
    """Bảng chỉ tiêu của một phương án. Chiều dài tính bằng mét, hiệu suất bằng %."""

    so_so_do: int
    so_ban_trai: int
    dai_so_do: dict[Any, float]
    hieu_suat_so_do: dict[Any, float]
    tong_vai: float
    dinh_muc: float
    dinh_muc_co: dict[str, float]
    vai_thua: float
    hieu_suat: float  # toàn đơn, dùng để xếp hạng (mục 7)
    phut: float | None = None


def tinh(don: DonHang, kq: Mapping[str, Any], giay: float | None = None) -> ChiTieu:
    """Tính chỉ tiêu của một kết quả đã hợp lệ. Vải thừa = tổng vải trừ phần chi tiết chiếm, quy ra mét dài."""
    lop = {m["marker_id"]: sum(m["spreads"]) for m in kq["markers"]}
    dai: dict[Any, float] = defaultdict(float)
    bo: dict[Any, dict[Any, str]] = defaultdict(dict)
    for p in kq["placements"]:
        dai[p["marker_id"]] = max(dai[p["marker_id"]], max(x for x, _ in p["vertices"]))
        bo[p["marker_id"]][p["set_id"]] = p["size"]
    vai_co: Counter[str] = Counter()
    sp_co: Counter[str] = Counter()
    hs, tong, phu = {}, 0.0, 0.0
    for ma, n in lop.items():
        so = Counter(bo[ma].values())
        dt = {co: k * don.dien_tich_bo(co) for co, k in so.items()}
        ca = sum(dt.values())
        hs[ma] = 100 * ca / (dai[ma] * don.W)
        tong += n * dai[ma]
        phu += n * ca
        for co, k in so.items():
            vai_co[co] += n * dai[ma] * dt[co] / ca
            sp_co[co] += n * k
    return ChiTieu(
        so_so_do=len(lop), so_ban_trai=sum(len(m["spreads"]) for m in kq["markers"]),
        dai_so_do={ma: dai[ma] / 1000 for ma in lop}, hieu_suat_so_do=hs, tong_vai=tong / 1000,
        dinh_muc=tong / 1000 / sum(sp_co.values()), dinh_muc_co={co: vai_co[co] / 1000 / sp_co[co] for co in don.dat if sp_co[co]},
        vai_thua=(tong - phu / don.W) / 1000, hieu_suat=100 * phu / (tong * don.W), phut=None if giay is None else giay / 60)


def hieu_suat_chung(cac: list[tuple[DonHang, ChiTieu]]) -> float:
    """Hiệu suất chung của nhiều bộ dữ liệu (mục 7): cộng diện tích rồi mới chia."""
    return 100 * sum(d.tong_dien_tich for d, _ in cac) / sum(c.tong_vai * 1000 * d.W for d, c in cac)


def bang(c: ChiTieu) -> str:
    """Bảng chỉ tiêu dạng chữ, để in ra màn hình."""
    so = lambda x, k=2: f"{x:.{k}f}".replace(".", ",")  # noqa: E731
    dong = [("Số lượng sơ đồ", str(c.so_so_do)), ("Số bàn trải", str(c.so_ban_trai))]
    dong += [(f"Sơ đồ {ma}", f"dài {so(d, 3)} m, hiệu suất {so(c.hieu_suat_so_do[ma])}%") for ma, d in c.dai_so_do.items()]
    dong += [("Tổng lượng vải", f"{so(c.tong_vai)} m"), ("Định mức bình quân", f"{so(c.dinh_muc, 4)} m/sản phẩm")]
    dong += [(f"Định mức cỡ {co}", f"{so(x, 4)} m/sản phẩm") for co, x in c.dinh_muc_co.items()]
    dong += [("Lượng vải thừa", f"{so(c.vai_thua)} m"), ("Hiệu suất toàn đơn", f"{so(c.hieu_suat)}%")]
    if c.phut is not None:
        dong.append(("Thời gian xử lý", f"{so(c.phut)} phút"))
    return "\n".join(f"{a:<22} {b}" for a, b in dong)
