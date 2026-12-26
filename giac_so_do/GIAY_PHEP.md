# Giấy phép các thành phần của `giac_so_do`

Kiểm ngày 22/12/2026. Luật của đội: ưu tiên MIT, BSD, Apache-2.0, tránh GPL/AGPL, vì nhà tài trợ có quyền ưu tiên đàm phán thương mại hóa (Thể lệ Điều 21). Thể lệ Điều 9.2 chỉ cho dùng mã nguồn mở có giấy phép phù hợp. Ở đây chặn luôn LGPL cho chắc.

Kiểm lại sau mỗi lần thêm thư viện:

```bash
cd giac_so_do
uv run python scripts/kiem_giay_phep.py     # thoát mã 1 nếu có gói không đạt
```

## 1. Gói Python (kể cả gói kéo theo)

Chỉ có 2 phụ thuộc trực tiếp là **ezdxf** (đọc/ghi DXF) và **ortools** (CP-SAT, GLOP và SCIP để chọn kế hoạch cắt). Bảng dưới do script in ra:

| Gói | Bản | Giấy phép chính | Kết quả | Thành phần kèm thuộc họ GPL |
|---|---|---|---|---|
| absl-py | 2.5.1 | Apache-2.0 | đạt |  |
| ezdxf | 1.4.5 | MIT License | đạt |  |
| fonttools | 4.69.1 | MIT | đạt |  |
| immutabledict | 4.3.1 | MIT | đạt |  |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | đạt | GCC runtime library libgfortran: GPL-3.0-or-later WITH GCC-exception-3.1 |
| ortools | 9.15.6755 | Apache Software License | đạt |  |
| pandas | 3.1.2 | BSD-3-Clause | đạt |  |
| protobuf | 6.33.6 | 3-Clause BSD License | đạt |  |
| pyparsing | 3.3.4 | MIT | đạt |  |
| python-dateutil | 4.0.0 | BSD-3-Clause | đạt |  |
| typing_extensions | 4.16.0 | PSF-2.0 | đạt |  |
| tzdata | 2026.6 | Apache-2.0 | đạt |  |

**numpy và libgfortran.**
- Bản numpy cho Linux (ví dụ trên Kaggle) có đóng gói kèm libgfortran. Thư viện này dùng GPL-3.0 kèm *GCC Runtime Library Exception*.
- Ngoại lệ này cho phép chương trình gọi thư viện mà không phải theo GPL.
- Bản numpy cho Mac chip M không chứa thư viện này: thư mục `numpy/.dylibs` không có.

## 2. Thư viện đóng gói sẵn trong ortools

Metadata của ortools chỉ ghi Apache-2.0. Liệt kê các thư viện có trong wheel `ortools-9.15.6755-cp313-cp313-macosx_11_0_arm64.whl` và giấy phép của từng thư viện.

Giấy phép ở cột phải lấy theo dự án gốc (suy ra từ tên thư viện), vì wheel không kèm file giấy phép riêng:

| Thư viện trong wheel | Dự án | Giấy phép |
|---|---|---|
| `libortools` | Google OR-Tools | Apache-2.0 |
| `libabsl_*` | Abseil | Apache-2.0 |
| `libCbc*`, `libClp*`, `libCgl`, `libOsi*`, `libCoinUtils` | COIN-OR | EPL-2.0 |
| `libhighs` | HiGHS | MIT |
| `libscip` | SCIP | Apache-2.0 |
| `libprotobuf`, `libutf8_validity` | Protocol Buffers | BSD-3-Clause |
| `libre2` | RE2 | BSD-3-Clause |
| `libz`, `libbz2` | zlib, bzip2 | zlib, bzip2 (kiểu BSD) |

- Không có thư viện nào thuộc họ GPL.
- EPL-2.0 chỉ ràng buộc khi sửa chính mã của COIN-OR, và cho phép dùng thương mại.
- Dự án gọi CP-SAT, GLOP (`giac/ke_hoach.py`) và SCIP (`ke_hoach/kho_cuon.py`), đều Apache-2.0. Không gọi COIN-OR.

## 3. Lõi giác `nest` (C++)

- Có hai lõi: `solver_cpp/src/` (`nest`, mặc định) và `solver_cpp_giac/src/` (`nest_giac`, cho canh sọc và vùng lỗi), do đội tự viết. File `json.hpp` cũng là bộ đọc JSON đội tự viết.
- Chỉ dùng thư viện chuẩn C++ và `pthread`, không có thư viện ngoài.
- Hai cách tìm kiếm (đi tiếp từ nghiệm chưa hợp lệ, đổi chỗ mảnh nhỏ bị mảnh lớn trùm) viết lại bằng C++ theo **ý tưởng** của Sparrow (MIT).
- Là **mã có sẵn trước cuộc thi**, đã công khai trên nhánh `claude/kho-cuon` của repo `jawy2k7/iu_hackathon`. Phải khai báo trong hồ sơ chung kết (Thể lệ Điều 9.2).

## 4. Đã loại

| Gói | Lý do |
|---|---|
| shapely 2.2.0 | Gói này đóng gói kèm thư viện GEOS (`libgeos*.dylib`, giấy phép **LGPL-2.1**). Tài liệu gốc dùng shapely để tính diện tích, xoay/dời và kiểm chồng nhau. Các việc này làm bằng numpy (BSD) và `solver_cpp/tools/checker.py` của đội (chỉ dùng numpy) |
| sparrow / spyrrow | Team chốt ngày 22/12 chỉ dùng lõi `nest` của đội. Trang PyPI của spyrrow 0.10.0 cũng để trống mục giấy phép |
