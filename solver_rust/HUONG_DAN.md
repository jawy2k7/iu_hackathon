# Solver Rust (nhánh claude/rust-solver-qthinh)

Bản solver Rust của qthinh718-tech/fabric-nesting, đẩy vào repo này để so sánh với `solver_cpp/` (nhánh `mihu`). Không kèm dữ liệu train (lấy từ github.com/miqua2308/ITHackathon, đặt vào `solver_rust/data/train/`).

```bash
cd solver_rust
cargo build --release
./target/release/nest data/train/set_000000.json -o out.json --time 100   # tự kiểm bằng checker/check.mjs (cần node)
node checker/check.mjs data/train/set_000000.json out.json
cargo test --release     # cần data/train và data/synth cho một số test
```

Kết quả (Kaggle, cùng máy, 365 file × 100 s, 1 luồng): train 3.983 bộ / cận diện tích 4.976 = **80,0%**, mọi nghiệm hợp lệ. Chi tiết: `docs/PROGRESS.md`, `docs/DECISIONS.md`, `docs/REPORT.md`.

Điểm khác với `solver_cpp/`: danh mục nhiều cách xếp chạy song song (BLF lưới raster, lattice, ghép cặp mảnh lõm, bộ tách nén dải, LNS), mỗi nghiệm qua checker Rust rồi checker Node mô phỏng web trước khi ghi. Thiếu so với `solver_cpp/`: pha ghép khối nhân bản và GLS nhanh của họ (xem `docs/PROGRESS.md`, dòng nhánh tile-block).

`CLAUDE_rust_solver.md` và `AI_USAGE_rust_solver.md` là hướng dẫn và nhật ký AI của solver này (Claude Opus 5.5 / Sonnet 5.5 qua Claude Code). Chưa gộp vào `AI_USAGE.md` của đội: đội cần tự chốt và khai báo.
