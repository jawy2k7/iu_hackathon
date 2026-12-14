# CLAUDE.md — IT Hackathon 2026 Fabric Nesting

Đọc `docs/01_TOM_TAT_DE_VA_CHECKER.md` và `docs/02_PLAN_CLAUDE_CODE.md` trước khi làm bất cứ việc gì. **Danh sách việc và tiến độ nằm ở `docs/03_TASKS.md`**: mỗi phiên làm tiếp task `[ ]` đầu tiên, theo đúng mục "Quy tắc làm việc tự động" trong file đó. `docs/HANDOFF.md` và `docs/EDA_report_Gemini_vs_Claude.pdf` là bối cảnh gốc.

## Bài toán
Xếp nhiều bộ hoàn chỉnh nhất lên vải 6000×1500 mm. Xoay tự do, không lật gương, khe ≥ 1 mm giữa mọi cặp mảnh, mảnh nằm trong vải. 120 s/test. Một lỗi bất kỳ ⇒ n = 0.

## Môi trường
- Làm việc chủ yếu qua **Claude Code trên web** (repo GitHub `fabric-nesting`, private đến trước 26/12). Lệnh shell viết cho bash/Linux. `scripts/setup.ps1` chỉ dùng khi làm trên máy Windows của chủ repo.
- Mỗi phase làm trên nhánh riêng và mở PR vào `main`. Việc chạy lâu (bench 1.000 file, teacher offline) đưa vào GitHub Actions.
- `site/` do workflow `fetch-site` tải tự động. Môi trường cloud có thể bị chặn truy cập it-hackathon-2026.vercel.app, nên **không** tự tải lại từ phiên Claude Code.
- Dữ liệu: `data/train/set_000000.json … set_000999.json` (format `{"pieces":[{"id","quantity","vertices"}]}`, có thể kèm `L`,`W`,`g`; thiếu thì mặc định 6000/1500/1).
- Bundle web checker: `site/assets/index-*.js` (hàm `Yn` = validate, `re` = biến đổi, `rs` = parse output, `is` = khớp piece_id, `Yt`/`ln` = kiểm khe, `kt` = kiểm góc).
- Baseline Python cũ trong HANDOFF (`solver/solve.py`) **không có trong repo này**; không cần khôi phục, Phase 2 sẽ thay thế nó.

## Luật bất di bất dịch
1. **Không bao giờ xuất nghiệm chưa qua `checker/web_checker.mjs`.** Có lỗi thì lùi về n−1.
2. Quy ước biến đổi của web: G = trọng tâm **diện tích** (shoelace), R = max‖v−G‖, đỉnh = (x+R, y+R) + Rot(θ)(v−G), θ tính bằng độ, ngược kim đồng hồ, θ ∈ [0,360).
3. Output luôn có cả `vertices` (float64, ≥ 9 chữ số thập phân) **và** `rotation, x, y`. Hình tròn: `center:[cx,cy]`. Định dạng mã mảnh (đã thử trên web 10/12/2026): `piece_id` = id gốc trong input (`--piece-id-style=indexed` để xuất "A1") **và** `piece_ref` = "<tên file input>::<A|B|C… theo thứ tự mảnh>". Web tự đổi tên mảnh thành A, B, C… khi nạp và luôn nạp kèm 5 đề mẫu, nên chỉ `piece_ref` được web nhận; `checker/check.mjs` kiểm `piece_ref` theo đúng đường nạp của web. Máy chấm thật dùng trường nào: chờ BTC trả lời câu 1.
4. Lưu nội bộ chỉ (θ, tx, ty); tính đỉnh xuất từ toạ độ gốc, không cộng dồn sai số.
5. Khe an toàn nội bộ: 1.0001 mm. Biên vải kiểm trên đỉnh gốc, không nới.
6. Chốt thời gian: mềm 100 s, cứng 108 s. Dừng ngay khi n = n_UB.
7. Chỉ dùng thư viện MIT/Apache-2.0/BSD trong lõi. Ghi nguồn mọi ý tưởng tham khảo.
8. Không hardcode theo tên/nội dung file test. Không truy cập mạng lúc chạy solver.
9. Web chỉ nạp tối đa 400 mảnh ⇒ checker cục bộ là nguồn sự thật cho nghiệm lớn.

## Lệnh (cập nhật khi các phase hoàn thành)
- Build: `cargo build --release`
- Test: `cargo test && node --test checker/`
- Giải 1 file: `./target/release/nest data/train/set_000000.json -o out.json --time 100` (tự gọi `node checker/check.mjs` trước khi ghi; `--piece-id-style=indexed` để xuất "A1")
- Cận trên: `./target/release/nest bound data/train/*.json --csv bench/bounds_train.csv`
- Đặc trưng AI: `./target/release/nest features data/train/*.json > ai/data/features_rust.csv`; huấn luyện: `python3 ai/train.py --default … --lattice …`; bật AI: `--ai on` (mặc định off, xem docs/AI_REPORT.md)
- Vẽ nghiệm: `python3 viewer/render.py <input> <output> -o out.svg`; stress: `bash tools/stress.sh 5`
- Sinh dữ liệu giả lập: `python tools/gen_synth.py --n 500 --seed 42`
- Kiểm: `node checker/check.mjs data/train/set_000000.json out.json`
- Bench: `python bench/run.py --set train --jobs 8 --tag vNN` rồi `python bench/compare.py vA vB`

## Quy trình
- Mỗi phase trong docs/02 = một nhánh git. Lập plan → viết test → cài đặt → bench.
- Viết test trước, thuật toán sau.
- Cuối mỗi phiên: thêm một dòng vào `AI_USAGE.md` (ngày, công cụ, việc AI làm, việc người làm).
- Mọi thay đổi solver phải kèm số liệu bench so với phiên bản trước.
