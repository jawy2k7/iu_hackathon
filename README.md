# IT Hackathon 2026 — 2D Irregular Fabric Nesting (`own_verse_hackathon`)

Bộ giải tối ưu hóa xếp mảnh rập 2D bất quy tắc (đa giác lõm & hình tròn) viết bằng **C++20 + OpenMP**, đạt **100% pass rate** trên bộ kiểm chứng hình học chính xác (Shapely + khớp cứng Procrustes $\le 10^{-6}\text{ mm}$).

---

## 1. Mục tiêu & Ràng buộc bài toán

- **Khổ vải:** $L = 6000\text{ mm}$, $W = 1500\text{ mm}$.
- **Mục tiêu:** Tối đa hóa số bộ rập đầy đủ $n$ (`n_sets`), qua đó tối thiểu hóa diện tích phế liệu $\text{WA} = L \cdot W - n \cdot A_{\text{set}}$.
- **Ràng buộc hình học:**
  - Mảnh nằm trọn trong $[0, L] \times [0, W]$.
  - Khoảng cách Euclid giữa hai mảnh bất kỳ $\ge 1.0\text{ mm}$ (solver dùng biên an toàn nội bộ `G_SAFE = 1.0005 mm`).
  - Chỉ xoay liên tục và tịnh tiến, **không lật gương**, không biến dạng.
  - Giới hạn thời gian: $\le 120\text{ s/file}$.
- **Thư viện bên thứ ba (thuần MIT / ISC / BSD):** `mapbox/earcut.hpp` (ISC), `nlohmann/json.hpp` (MIT).

---

## 2. Kiến trúc hệ thống (Hiện tại: **V2.6**)

| Tầng | Thành phần | Cơ chế cốt lõi |
| :--- | :--- | :--- |
| **Tầng 0** | [src/geom_kernel.hpp](src/geom_kernel.hpp) | Phân rã đa giác lõm thành tập đa giác lồi (`earcut` + ghép lồi bảo toàn hình học), tính khoảng cách chính xác SAT + vòng tròn ngoại tiếp/nội tiếp, đối chiếu sai số với GEOS/Shapely ở mức $2.842 \times 10^{-14}\text{ mm}$. |
| **Tầng 1** | Multi-Order Seeder + OpenMP | 29 cấu hình sắp xếp song song (`SKY_RES = 1.0 mm`, `slide_down_pair` lồng khớp lõm đến 40 khối lồi, `orient_mode` lượng tử hóa theo $W=1500$, ghép cặp cùng loại & khác loại `Cross-Type`/`Spoon-Nesting`), kết hợp **Evo-Portfolio** đột biến từ 4 họ hình học khác nhau. |
| **Tầng 1+** | Periodic $k$-Set Tiling *(V2.6)* | Nén sẵn gạch cơ sở $k = 1..4$ bộ song song, lát ngang bằng tìm kiếm nhị phân bước nhảy `dx_pitch` (gồm cả bản xoay $180^\circ$ xen kẽ). |
| **Tầng 2–3** | Parallel GLS Compactor + `SharedElite` | 4 luồng OpenMP chạy song song trên 4 họ cấu trúc đa dạng (luôn giữ cả nhánh `LDL` và `non-LDL`), co chiều dài $L \to 6000\text{ mm}$, giải phóng kẹt cục bộ và chia sẻ nghiệm tốt nhất qua `SharedElite`. |

---

## 3. Tiến độ & Kết quả Benchmark (16/12/2026)

Toàn bộ kết quả đều được kiểm chứng độc lập bằng Shapely + Procrustes (`100%` Valid).  
Thước đo chính: `% UB_ex` so với cận trên chính xác Shapely $n_{\text{UB\_exact}} = \left\lfloor \frac{(L+1)(W+1)}{\sum q_i \cdot \text{Area}(\text{offset}(P_i, 0.5))} \right\rfloor$.

| Bộ dữ liệu | Phiên bản | Điều kiện chạy | Valid | `Sum n` (min / avg / max) | `% UB_ex` | Tận dụng vải thực |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **`All-1000`** *(toàn bộ train)* | Gate A1 | Kaggle `90s`, 1 seed, 4T | `1000/1000` | `17,821` / `22,147` | **`80.47%`** | `77.04%` *(đỉnh `85.12%`)* |
| **`Holdout-100`** | Gate A1 | Kaggle `90s`, 1 seed, 4T | `100/100` | `1,709` / `2,116` | **`80.77%`** | — |
| **`Dev-30`** | Gate A1 | Kaggle `90s`, 3 seeds, 4T | `90/90` | `531 / 534.3 / 537` | `80.23%` avg / `80.63%` max | `76.93%` |
| **`Dev-30`** | **V2.5** | Kaggle `90s`, 3 seeds, 4T | `90/90` | **`538 / 544.3 / 548`** | **`81.73%` avg / `82.28%` max** | **`78.31%` avg / `78.71%` max** |
| **`OOD-5`** *(tròn, 256 đỉnh, 30 loại...)* | **V2.6** | Local `10s`, 1 seed, 4T | `5/5` | `126` / `170` | `74.12%` | — |
| **`HARD-10`** *(10 ca khó nhất Dev-30)* | **V2.6** | Local `15s`, 1 seed, 4T | `10/10` | `L1=165`, `GLS=169` / `215` | `78.60%` | Kỷ lục Layer 1 (`76.74%`) |

- **Đóng góp của V2.5 trên `Dev-30 @ 90s`:** Tăng `+10.0` bộ trung bình (`+1.50% UB_ex`) so với A1 (`14` file thắng, `16` hòa, `0/30` tụt điểm); giảm phế liệu trung bình `124,308 mm²/tấm`.
- **Trạng thái hiện tại:** Đã đóng gói bản **V2.6** ([kaggle_bundle.zip](kaggle_bundle.zip)), đang chờ kết quả chạy song song trên Kaggle cho `Dev-30 @ 108s` và `Holdout-100 @ 108s`.

---

## 4. Cấu trúc thư mục & Cách chạy

```text
├── build.ps1                  # Tải header MIT/ISC & biên dịch gate3_compactor.exe (Windows)
├── src/
│   ├── geom_kernel.hpp        # Lõi hình học vector C++20
│   └── gate3_compactor.cpp    # Seeder + Periodic Tiling + GLS Compactor (V2.6)
├── third_party/               # mapbox/earcut.hpp (ISC) & nlohmann/json.hpp (MIT)
├── scripts/
│   ├── run_bench.py           # Runner benchmark + Shapely/Procrustes verifier + sharding
│   ├── merge_shards.py        # Gộp kết quả chạy 5 shard trên 1.000 file
│   ├── make_splits.py         # Chia Dev-30 / Holdout-100 cố định
│   └── eda/                   # Script EDA, baseline B0 & probe thế hệ đầu
├── suites/                    # Tập test Dev-30, OOD-5 và benchmark_splits.json
├── tests/                     # Verifier độc lập, unit tests & probes
├── results/                   # Báo cáo JSON kết quả benchmark các phiên bản
├── docs/                      # Tài liệu đề bài & báo cáo EDA gốc (PDF)
├── PROGRESS.md                # Nhật ký chi tiết từng gate & khai báo công cụ AI (Điều 10)
└── AGENT_CONTEXT.md           # Spec & ngưỡng kỹ thuật của bài toán
```

### Build & Chạy đơn lẻ
- **Windows (PowerShell):**
  ```powershell
  .\build.ps1
  .\gate3_compactor.exe --input suites\ood_5\ood_02_mixed_circles_polys.json --output out.json --mode gls --out-format official --time-limit 108 --threads 4
  ```
- **Linux / Kaggle:**
  ```bash
  g++ -std=c++20 -O3 -march=native -fopenmp -I. -Ithird_party src/gate3_compactor.cpp -o gate3_compactor
  ./gate3_compactor --input input.json --output output.json --mode gls --out-format official --time-limit 108 --threads 4
  ```

### Chạy Benchmark
```powershell
python scripts/run_bench.py --suite ood5 --modes gls --time-limit 10 --threads 4 --seeds 2026 --cleanup-out
```

---

## 5. Kế hoạch hoàn thiện trước Vòng loại (`20/12/2026`)

1. Ghi nhận kết quả Kaggle **V2.6** trên `Dev-30 @ 108s` & `Holdout-100 @ 108s`.
2. Chạy lại **Full Sweep 1.000 file** (5 shard song song trên Kaggle) cho bản chốt cuối.
3. Chạy **Ablation Layer 1**, xuất **4 hình SVG** minh họa xếp lồng hốc lõm & khe cắt `1.0005 mm`.
4. Hợp nhất phần khai báo AI ([PROGRESS.md](PROGRESS.md)) vào `AI_USAGE.md` chuẩn của nhóm trước khi public repo.
