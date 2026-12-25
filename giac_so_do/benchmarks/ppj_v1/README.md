# PPJ-Bench v1 — Bộ Benchmark Chuẩn Hóa Theo Thực Tế Doanh Nghiệp PPJ Group (Việt Nam)

## 1. Cơ sở số liệu doanh nghiệp PPJ Group
Thiết kế dựa trên các số liệu công khai của **PPJ Group (CTCP Quốc tế Phong Phú)** (`ppj-international.com`, `ppj-group.com.vn`):
- **Tổng công suất may mặc:** ~46 triệu sản phẩm/năm (16 nhà máy may, 4 nhà máy vải, 8 xưởng giặt công nghiệp).
- **Năng lực vải nội bộ:** Denim **24 triệu yd/năm** (Đà Nẵng), Woven **40 triệu yd/năm** (Đà Nẵng), Knit **7.000 tấn/năm** (Nha Trang, Quảng Trị).
- **Trọng số 4 phân khối trong điểm tổng PPJ:**
  - **Denim / Jeans (35%):** khổ `1480–1500 mm`, `40–50 lớp`, 6–10 size waist (`W28–W40`), độ co wash `2–3%`.
  - **Woven / Dệt thoi (30%):** khổ `1480 mm`, `60–70 lớp`, 6–8 size, có ép keo cổ/măng-sét.
  - **Knit / Dệt kim (25%):** khổ `1750–1800 mm`, `80–110 lớp`, 5–6 size, độ co `3–4%`.
  - **Suit & Outerwear (10%):** khổ `1480 mm`, `20–30 lớp`, 6 size EU (`46–56`), ép keo ve/cổ + chống lệch màu theo đoạn.

## 2. Nguồn rập mở sạch giấy phép (0 GPL/LGPL)
1. **ESICUP 2D Irregular** (`trousers`, `shirts`, `swim`, `albano`, `mao`, `marques`, `dagli` — chuẩn đối chứng SOTA quốc tế).
2. **GarmentCode (ETH Zurich, MIT License)** — sinh rập 2D đường cong Bezier/chiết ly thật với nhảy size nhân trắc học 1:1 (jeans 5 túi, áo khoác denim, sơ mi tay dài, chinos, đầm 6 mảnh xòe, áo thun, hoodie có nón, veston/blazer chiết ly, polo, jogger, chân váy bút chì, quần âu).
3. **`ITHackathon/train`** — 41 bộ đề công nghiệp chuẩn hóa tỷ lệ 1:1 và nhảy size phi tuyến (trong đó 1 mã 10 size nằm ở `PPJ-Core` và 40 mã mở rộng ở `PPJ-Full`).

Tổng quy mô bất biến (kiểm SHA-256 trong `ket_qua/ppj_v1/manifest.json`):
- **`PPJ-Core`:** **12 mã hàng** (`4 Denim + 4 Woven + 3 Knit + 1 Suit`) × **6 cấu hình canh sợi** (`hai_chieu`, `mot_chieu`, `nghieng ±1°/±2°/±3°`, `cung_chieu_ao`) × **3 seed** + **7 bộ ESICUP SOTA** + **12 đơn hàng PO doanh nghiệp** (`PO_BELL`, `PO_BROKEN`, `PO_BULK`).
- **`PPJ-Full`:** **60 mã hàng** đúng tỷ trọng `21 Denim (35%) · 18 Woven (30%) · 15 Knit (25%) · 6 Suit (10%)`.

## 3. Cách tái lập và đo so sánh trước / sau khi tối ưu thuật toán

```bash
# 1. Sinh (hoặc tái tạo) đủ 60 file DXF AAMA + 7 bộ ESICUP SOTA + manifest SHA-256
MPLCONFIGDIR=/tmp/mpl /Users/macc/hackathon/benchmarks_raw/.venv/bin/python \
  benchmarks/ppj_v1/sinh_du_lieu.py --tang full

# 2. Chạy đo đầy đủ PPJ-Core (hoặc đổi --ra ket_qua/ppj_v1/sau_toi_uu sau khi sửa lõi C++/Python)
.venv/bin/python benchmarks/ppj_v1/chay_benchmark.py --tang core --track all --ra ket_qua/ppj_v1/baseline

# 3. Chạy tiếp nếu bị ngắt (nhờ checkpoint JSONL từng ca)
.venv/bin/python benchmarks/ppj_v1/chay_benchmark.py --tang core --track all --ra ket_qua/ppj_v1/baseline --tiep-tuc

# 4. Chạy mở rộng đủ 60 mã PPJ-Full (chạy qua đêm / Kaggle)
.venv/bin/python benchmarks/ppj_v1/chay_benchmark.py --tang full --track grain --ra ket_qua/ppj_v1/full_60

# 5. Xuất báo cáo Markdown và biểu đồ 4 panel
MPLCONFIGDIR=/tmp/mpl /Users/macc/hackathon/benchmarks_raw/.venv/bin/python \
  benchmarks/ppj_v1/ve_bao_cao.py --kq ket_qua/ppj_v1/baseline
```
