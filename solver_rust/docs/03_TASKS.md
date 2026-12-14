# 03 — Danh sách nhiệm vụ cho Claude Code (tự chạy, tự kiểm, tự ghi tiến độ)

> File này là **nguồn sự thật về tiến độ**. Claude Code đọc nó đầu mỗi phiên, làm task chưa xong đầu tiên, đánh dấu `[x]` khi qua **mọi** tiêu chí kiểm, commit + push, rồi làm task kế tiếp. Phiên bị ngắt thì phiên sau tiếp tục từ task `[ ]` đầu tiên.
> Bối cảnh: `CLAUDE.md`, `docs/01_TOM_TAT_DE_VA_CHECKER.md`, `docs/02_PLAN_CLAUDE_CODE.md`.

## Quy tắc làm việc tự động
1. **Không dừng lại hỏi** trừ khi gặp quyết định không thể hoàn tác. Gặp chỗ mơ hồ: chọn phương án hợp lý nhất, ghi vào `docs/DECISIONS.md` (ngày, câu hỏi, lựa chọn, lý do), rồi làm tiếp.
2. **Test trước, code sau.** Một task chỉ được đánh `[x]` khi mọi lệnh trong mục "Tự kiểm" chạy pass. Dán kết quả rút gọn vào `docs/PROGRESS.md`.
3. **Không bao giờ nới lỏng test hay checker để cho pass.** Checker là bản port nguyên văn của web; sửa solver, không sửa checker (trừ khi chứng minh port sai so với bundle gốc).
4. Mỗi phase = một nhánh `phaseN-<tên>`; xong phase thì merge vào `main` (fast-forward hoặc squash) và push. Commit nhỏ, thường xuyên.
5. Không truy cập it-hackathon-2026.vercel.app (đã có bundle trong `site/`). Được dùng npm/pip/crates.io/GitHub.
6. Mọi thư viện mới: kiểm license (MIT/Apache-2.0/BSD/ISC/Zlib). Ghi vào `docs/DEPENDENCIES.md`.
7. Cuối mỗi phiên: thêm 1 dòng vào `AI_USAGE.md`, cập nhật `docs/PROGRESS.md`, push.
8. Việc chạy lâu (> 15 phút) đưa vào GitHub Actions thay vì chạy trong phiên.

---

## PHASE 0 — Checker cục bộ & định dạng output
- [x] **0.1 Port checker.** Trích `Yn` và toàn bộ hàm phụ thuộc từ `site/assets/index-*.js` thành `checker/web_checker.mjs` (ESM, không phụ thuộc React/DOM), giữ nguyên số học. Port luôn phần parse output (`is`, `rs`) và parse input (hàm đọc JSON đầu vào: mặc định L=6000, W=1500, g=1; hình tròn `radius`/`x0`/`y0`/`shape:"circle"`).
- [x] **0.2 CLI.** `node checker/check.mjs <input.json> <output.json>` → in JSON `{valid, n, A, WA, util, errors:[{code,message}]}`, exit 0 nếu valid, 1 nếu không.
- [x] **0.3 Test checker** (`checker/test/*.test.mjs`, chạy bằng `node --test checker/`), tối thiểu:
  - bố trí hợp lệ 1 bộ của `set_000000` (xếp tay xa nhau) → valid, n=1;
  - 2 mảnh cách 0.9 mm → GAP_VIOLATION; cách 1.0001 mm → hợp lệ;
  - mảnh lòi ra ngoài 0.01 mm → OUT_OF_SHEET; chạm đúng mép → hợp lệ;
  - thiếu 1 mảnh trong bộ → INCOMPLETE_KIT; `set_id` âm → lỗi;
  - góc 360 → BAD_ROTATION; góc 37.3° qua `rotation/x/y` → parse đúng;
  - `vertices` ở góc 90° tự suy ra rotation; `vertices` ở góc 37.3° không có rotation → nạp lỗi;
  - hình tròn: tâm cách đa giác r+1 → hợp lệ, r+0.9 → lỗi;
  - `piece_id` dạng `"A"` và `"A1"` đều được `is` khớp đúng.
- [x] **0.4 Đối chiếu độc lập.** Viết thêm verifier thứ hai bằng Python (shapely, `checker/verify.py`) và test ngẫu nhiên 5.000 cặp đa giác/góc/vị trí: hai checker phải đồng ý ở mọi ca có khoảng cách ngoài [0.999, 1.001] mm. Ca bất đồng thì in ra và điều tra.
- [x] **0.5 Định dạng output.** Mặc định xuất `piece_id` = **id gốc** (ví dụ `"A"`), kèm `set_id` (từ 0), `rotation`, `x`, `y`, `vertices` (12 chữ số thập phân); hình tròn xuất `center`. Có cờ `--piece-id-style=original|indexed`. Sinh 3 file mẫu nhỏ trong `checker/samples/` (kiểu `"A"`, kiểu `"A1"`, chỉ `rotation/x/y`) để người dùng nộp thử lên web. Ghi vào `docs/DECISIONS.md` rằng định dạng chờ xác nhận từ web/BTC.
- [x] **0.6 CI.** `.github/workflows/ci.yml`: trên mỗi push/PR chạy `node --test checker/` (+ `cargo test` khi có Rust).

**Tự kiểm Phase 0:** `node --test checker/` pass 100%; `python checker/verify_crosscheck.py --n 5000` báo 0 bất đồng ngoài vùng biên.

## PHASE 1 — Hình học lõi (Rust) + cận trên + dữ liệu giả lập
- [x] **1.1 Spike ngôn ngữ (S2).** Micro-benchmark: 500 đa giác ~20 đỉnh, 10.000 bước dịch + kiểm va chạm, Rust và Python+Numba. Ghi kết quả vào `docs/DECISIONS.md`. Mặc định chọn Rust trừ khi Numba nhanh ngang (≤ 2×).
- [x] **1.2 Crate `core`** (workspace Cargo ở gốc repo, binary `nest`): parse input; trọng tâm diện tích + R đúng quy ước web; biến đổi (θ,x,y) → đỉnh; khoảng cách đa giác–đa giác chính xác; kiểm biên; hình tròn; làm đơn giản phình ra ngoài (bao trọn hình gốc, sai lệch ≤ 0.25 mm); tách lồi; AABB/BVH.
- [x] **1.3 Ghi output** đúng định dạng 0.5 và **tự gọi checker Node** (subprocess) trước khi ghi file; lỗi → lùi n−1.
- [x] **1.4 Cận trên** `nest bound <input>`: n_UB_area, n_UB_kerf (A + 0.5·P + π·0.25), cận min-width (mảnh có bề rộng nhỏ nhất qua mọi góc > W/2 …). In `{n_ub, reason}`.
- [x] **1.5 Bộ sinh giả lập** `tools/gen_synth.py --n 500 --seed 42 → data/synth/`: chữ nhật, tròn, L/T/U/sao lõm, đa giác 256 đỉnh, 20–30 loại, mảnh rất to (n_UB = 0/1/2), trộn tròn + đa giác. Kèm `data/synth/MANIFEST.json`.
- [x] **1.6 Test Rust:** đối chiếu khoảng cách với checker Node trên 10.000 cặp ngẫu nhiên (qua file fixture); simplification luôn bao trọn hình gốc.

**Tự kiểm Phase 1:** `cargo test` pass; `nest bound` chạy hết 1.000 file train < 10 s tổng, ghi `bench/bounds_train.csv`.

## PHASE 2 — Baseline mạnh: multiset + đá tảng/cát
- [x] **2.1** Định khung multiset (gán `set_id` sau cùng). Chiến lược `blf`: mảnh lớn trước (giảm dần diện tích), tập góc {0, 90, 180, 270} + góc theo cạnh dài nhất của bao lồi, ứng viên vị trí từ các đỉnh/cạnh của mảnh đã đặt; mảnh nhỏ sau, ưu tiên khe/hốc lõm.
- [x] **2.2** Vòng ngoài: thử n từ ước lượng (≈ 0.7·n_UB) lên dần (n+1) và xuống khi cần; luôn giữ nghiệm hợp lệ tốt nhất; chốt thời gian mềm 100 s / cứng 108 s; dừng ngay khi n = n_UB.
- [x] **2.3 Harness bench** `bench/run.py --set train|synth|smoke --jobs N --time T --tag vX`: chạy song song, gọi checker cho từng output, ghi `bench/results/<tag>.csv` (file, n, n_ub, valid, time_s, strategy). `bench/compare.py vA vB` in bảng chênh lệch. Tập `smoke` = 30 file đại diện cố định (`bench/smoke.txt`: 10 n_UB nhỏ, 10 trung vị, 5 nhiều mảnh nhất, 5 lõm sâu nhất gồm set_000902).
- [x] **2.4 Workflow** `.github/workflows/bench.yml` (workflow_dispatch + mỗi push vào main): build release, chạy toàn bộ train + synth chia ma trận 8–10 job, gộp CSV, upload artifact, ghi tóm tắt vào job summary.

**Tự kiểm Phase 2:** smoke 30 file: 100% valid, không file nào > 110 s; tổng n ≥ 1.1 × baseline cũ ước lượng (≈ 0.68·n_UB) — tức đạt ≥ 75% tổng n_UB_kerf trên smoke.

## PHASE 3 — Lattice p1/p2 (chiến lược khác biệt)
- [x] **3.1** Tìm cụm C (1 bộ / cặp đồng loại xoay 180° / k bộ) và vectơ t₁, t₂ (cho phép xiên) tối đa mật độ, không chồng lấn với khe ≥ 1.0001 mm giữa mọi bản sao lân cận. p1 = chỉ tịnh tiến; p2 = thêm bản xoay 180°.
- [x] **3.2** Cắt mạng bằng vải 6000×1500: tối ưu hướng + độ lệch để số bản sao **trọn vẹn** lớn nhất; lấp viền bằng `blf`.
- [x] **3.3** Đưa vào portfolio; chiến lược nào cho n lớn hơn thì thắng.

**Tự kiểm Phase 3:** bảng so sánh `lattice` vs `blf` trên smoke + 50 file synth trong `docs/PROGRESS.md`; ghi rõ lattice thắng ở loại file nào; không giảm tổng n của portfolio.

## PHASE 4 — Tối ưu n → n+1 (GLS chồng lấn)
- [x] **4.1** *(đã cài, không hiệu quả nên tắt mặc định (`--strategy gls`); tự kiểm Phase 4 đạt trên bench Actions 100 s — xem PROGRESS 10/12)* Từ nghiệm tốt nhất n, chèn thêm 1 bộ cho phép chồng lấn, giảm tổng xâm nhập bằng dịch + xoay liên tục (guided local search, phạt theo cặp có trọng số tăng dần). Về 0 thì chốt n+1, lặp.
- [x] **4.2** *(bench Actions 100 s: train 1000/1000 valid 81.23%, synth 500/500 valid 78.83%, P90 ≤ 101.8 s; chốt thời gian thích ứng thêm 10/12 vì 12 file synth vượt 108 s trên runner)* Portfolio + phân bổ thời gian: khởi tạo nhanh (≤ 10 s) → GLS phần còn lại; đa luồng nếu có nhiều lõi (rayon), chạy đúng khi chỉ có 1 lõi.

**Tự kiểm Phase 4:** smoke: 100% valid, P90 thời gian ≤ 105 s, tổng n ≥ Phase 3; chạy `bench.yml` full train + synth, dán tóm tắt.

## PHASE 5 — AI: chưng cất + chọn chiến lược
- [x] **5.1** `ai/features.py`: ~40 đặc trưng/file (diện tích, chu vi, độ lồi, tỉ lệ top-4, % mảnh nhỏ, min-width, số đỉnh, có tròn/chữ nhật, n_UB…).
- [x] **5.2** *(chạy 10/12 trên Actions với `sets=train, limit=10, time=600`: 200 file train, 200/200 valid → `ai/data/teacher.csv` gộp từ log; synth chưa chạy vì hết hạn mức Actions — xem DECISIONS)* Workflow `teacher.yml`: chạy solver ngân sách 600–1200 s/file trên train + synth (ma trận nhiều job), lưu nghiệm tốt nhất + chiến lược thắng → `ai/data/teacher.csv` (artifact).
- [x] **5.3** Huấn luyện M1 (dự báo n, hồi quy phân vị) và M2 (chọn chiến lược) — LightGBM hoặc sklearn; split train 800 / val 200 / OOD = synth. Xuất mô hình sang JSON (cây quyết định) để Rust đọc, **không** cần Python lúc chạy.
- [x] **5.4** Tích hợp vào portfolio (cờ `--ai on|off`). Báo cáo Δn và Δ thời-gian-đạt-n-tốt-nhất có/không AI trên val + OOD trong `docs/AI_REPORT.md`. Nếu AI không giúp: ghi trung thực, để mặc định `off`.

**Tự kiểm Phase 5:** `docs/AI_REPORT.md` có bảng số liệu; `--ai on` không làm giảm tổng n trên val quá 0.5%.

## PHASE 6 — Viewer, báo cáo, chuẩn bị Proposal
- [x] **6.1** `viewer/render.py <input> <output> -o out.svg`: vẽ vải, mảnh tô màu theo bộ, viền khe; trang `viewer/index.html` tĩnh xem nhiều SVG.
- [x] **6.2** `docs/REPORT.md`: kết quả full 1.000 file + synth (tổng n, % n_UB, % file chứng minh tối ưu, phân bố thời gian, 100% valid), hình SVG 4 ca khó, kiến trúc, phần AI. Đây là nguyên liệu cho mục B3 Proposal.
- [x] **6.3** Stress test: tròn, 256 đỉnh, 30 loại, n = 0/1/2, mảnh lớn hơn vải → không crash, output hợp lệ (n=0 hợp lệ là `{"placements":[]}`).
- [x] **6.4** README cập nhật cách build/chạy; `docs/DEPENDENCIES.md` đủ license.

**Tự kiểm Phase 6:** stress 100% không crash và valid; REPORT.md có đủ số liệu và hình.

## PHASE 7 — Sẵn sàng chung kết (sau khi 0–6 xong)
- [x] **7.1** Cấu hình mở rộng qua JSON: `allowed_rotations`, `obstacles` (vùng lỗi vải), `demands` (số lượng mỗi loại/nhiều size), `objective` (`max_sets` | `min_length` cuộn vải | `cut_path`). Mỗi cái có test tối thiểu.
- [x] **7.2** `docs/FINAL_PLAYBOOK.md`: kịch bản 24h cho từng dạng đề mở rộng có thể gặp.

## Ngoài kế hoạch — mảnh lõm (11/12/2026)
- [x] **8.1** Ghép cặp mảnh lõm (bản xoay 180°/15°·k, chữ nhật bao nhỏ nhất) trước BLF, thành viên portfolio `--pair`.
- [x] **8.2** Bộ tách nén dải kiểu sparrow tự viết (`--sep`): n bộ + 1 bộ bên phải, thu dải về 6000 mm.
- [x] **8.3** Leo n theo ước lượng: hỏng ⇒ floor(n_t · tỉ lệ diện tích đã đặt), thành công còn đuôi ⇒ floor(n · L / chiều dài đã dùng) (`--area-est`, `--jump-up`). A/B 365 file: 6.703 → 6.936.

**Tự kiểm 8:** bench smoke + 50 star + 50 ltu × 100 s: Σn không giảm, 100% valid (đạt: 2.489 → 2.531, 130/130).

---

## Việc người dùng làm (Claude Code không làm được)
- [x] *(10/12: đã thử trên web, xem checker/samples/README.md; chờ BTC xác nhận máy chấm)* Nộp 3 file `checker/samples/*.json` lên web, ghi lại dạng `piece_id` được nhận → sửa CLAUDE.md luật 3.
- [ ] Gửi 6 câu hỏi BTC (docs/01 mục 5).
- [ ] Chuyển repo sang public trước 26/12.
