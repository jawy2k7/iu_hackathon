# Fabric Nesting — IT Hackathon 2026

Solver xếp rập may 2D (6000×1500 mm, xoay tự do, khe 1 mm). Tài liệu: `docs/` (đọc `docs/01` rồi `docs/02`).

## Nội dung repo
| Đường dẫn | Nội dung |
|---|---|
| `CLAUDE.md` | Bộ nhớ dự án cho Claude Code (luật, quy ước, lệnh) |
| `docs/` | Tóm tắt đề + checker (01), plan & hướng khác biệt (02), HANDOFF, báo cáo EDA, README dataset |
| `data/train/` | 1.000 file input train (từ github.com/miqua2308/ITHackathon) |
| `site/` | Bundle web checker — **tự động tải bởi GitHub Action `fetch-site`** |
| `checker/` | Bản port checker web (`check.mjs`), test, kiểm chứng shapely, nghiệm mẫu |
| `core/` | Solver Rust (`nest`): bound, raster BLF, lattice, đa luồng, AI tuỳ chọn |
| `ai/` | Đặc trưng, huấn luyện M1/M2 (LightGBM, offline), mô hình JSON nhúng vào `nest` |
| `bench/` | Harness benchmark, kết quả CSV (`bench/results/`), smoke set |
| `tools/` | Sinh dữ liệu giả lập (`gen_synth.py`), stress test (`gen_stress.py`, `stress.sh`) |
| `viewer/` | Vẽ nghiệm ra SVG (`render.py`), gallery (`gallery.py`, `index.html`) |
| `scripts/setup.ps1` | Tuỳ chọn: cài đặt khi muốn làm trên máy Windows |

## Build và chạy
Cần Rust (stable), Node.js ≥ 18, Python 3 (chỉ cho bench/công cụ).
```bash
cargo build --release
cargo test --release && node --test checker/          # test
./target/release/nest data/train/set_000000.json -o out.json --time 100   # giải 1 file (tự kiểm bằng checker/check.mjs)
node checker/check.mjs data/train/set_000000.json out.json               # kiểm lại độc lập
./target/release/nest bound data/train/*.json --csv bench/bounds_train.csv  # cận trên n_UB
python3 viewer/render.py data/train/set_000000.json out.json -o out.svg   # vẽ nghiệm
python3 bench/run.py --set smoke --jobs 4 --time 100 --tag vNN           # benchmark (xem bench/)
```
Cờ của `nest`: `--time T` (giây, mặc định 100; chốt cứng 1.08·T), `--threads N` (0 = mọi lõi, tối đa 8),
`--piece-id-style original|indexed`, `--strategy auto|blf|grid|gls`, `--ai on|off` (mặc định off, xem `docs/AI_REPORT.md`),
`--pair on|off` (ghép cặp mảnh lõm, mặc định on), `--sep on|off` (bộ tách nén dải, mặc định on), `--fast-blf on|off` (quét y thô rồi tinh cho job phụ + LeftEdge sớm, mặc định off), `--area-est on|off` (lần leo đầu hỏng thì nhảy tới ước lượng diện tích, mặc định on), `--jump-up on|off` (lần leo đầu thành công mà còn đuôi trống thì nhảy theo chiều dài đã dùng, mặc định on), `--contact on|off` (job leo trên bộ góc mở rộng chọn chỗ ôm sát nhất thay vì mép phải nhỏ nhất, mặc định on), `--lns on|off` (sau khi hết danh sách job, xen kẽ job phá-xếp lại `lns.rs` với xếp lại ngẫu nhiên, mặc định on), `--finish on|off` (xoay mịn 5° cho mảnh còn thiếu khi lần leo đạt ≥ 95% diện tích, tối đa 5 s, mặc định off), `--no-node-check`, `-v`. `nest features <files>` in đặc trưng AI dạng CSV.
Nghiệm n = 0 được ghi là `{"placements":[]}`.
Trường input mở rộng cho chung kết (tuỳ chọn): `allowed_rotations`, `obstacles`, `demands`, `objective` (`max_sets` | `min_length`);
xem `docs/FINAL_PLAYBOOK.md`. Kết quả và kiến trúc: `docs/REPORT.md`.

### Mảnh lõm: ghép cặp và bộ tách nén dải (11/12/2026)
- `core/src/pair.rs`: mỗi loại mảnh lõm được ghép với một bản xoay 180° (hoặc lệch 15°·k, cho sao chẵn cánh) bằng cách trượt trên raster,
  chọn vị trí có hình chữ nhật bao nhỏ nhất; BLF đặt cặp như một khối cứng, không vừa thì đặt lẻ. Ý tưởng "pairwise clustering" trước
  heuristic dựng nghiệm trong tài liệu nesting (vd. Bennell & Oliveira 2008, *The geometry of nesting problems: a tutorial*); code tự viết.
- `core/src/sep.rs`: bộ tách chồng lấn kiểu **sparrow**, viết lại từ đầu chỉ dựa trên ý tưởng của bài báo Gardeyn & Wauters,
  *An open-source heuristic to reboot 2D nesting research*, arXiv:2509.13329: nghiệm n bộ + bộ thứ n+1 đặt bên phải (dải dài hơn 6000 mm),
  thu ngắn dải từng bước, gỡ chồng lấn bằng proxy vòng tròn nội tiếp (poles of inaccessibility) + độ sâu đỉnh, di chuyển bằng mẫu ngẫu nhiên
  + hạ toạ độ, trọng số cặp tăng dần (GLS). **Không** dùng code hay crate jagua-rs/sparrow (MPL-2.0 nằm ngoài luật license của dự án).

## Làm việc với Claude Code trên web
1. Mở **claude.ai/code**, chọn repo `fabric-nesting`, nhánh `main`.
2. Dán **prompt duy nhất** này (dùng lại y nguyên cho mọi phiên sau, nó sẽ tự làm tiếp chỗ còn dở):

> Bạn là kỹ sư chính của dự án này. Đọc CLAUDE.md, docs/01, docs/02, rồi docs/03_TASKS.md. Làm lần lượt các task `[ ]` trong docs/03_TASKS.md, bắt đầu từ task chưa xong đầu tiên, theo đúng mục "Quy tắc làm việc tự động": không dừng lại hỏi tôi, gặp chỗ mơ hồ thì tự quyết và ghi vào docs/DECISIONS.md; viết test trước; chỉ đánh `[x]` khi mọi lệnh "Tự kiểm" pass và đã ghi kết quả vào docs/PROGRESS.md; commit và push thường xuyên; xong mỗi phase thì merge vào main. Không bao giờ nới lỏng test hay checker để cho pass. Cứ làm liên tục đến khi hết task hoặc hết phiên; trước khi phiên kết thúc, cập nhật PROGRESS.md và AI_USAGE.md rồi push. Cuối cùng báo cho tôi: đã xong task nào, số liệu tự kiểm, và việc gì cần tôi làm.

3. Xem tiến độ bất cứ lúc nào: `docs/03_TASKS.md` (ô đã tích), `docs/PROGRESS.md` (số liệu tự kiểm), `docs/DECISIONS.md` (các quyết định nó tự đưa ra), tab **Actions** (CI, benchmark).

Benchmark 1.000 file và chạy "teacher" nhiều giờ (Phase 5) chạy bằng GitHub Actions, không chạy trong phiên Claude Code.

## License
MIT — xem `LICENSE`. Khai báo sử dụng AI: `AI_USAGE.md`.
