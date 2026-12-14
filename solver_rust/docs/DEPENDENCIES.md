# Thư viện phụ thuộc

Lõi chấm thi (`nest`) chỉ phụ thuộc các crate dưới đây (MIT / Apache-2.0 / Unlicense-hoặc-MIT). Mọi thứ khác
chỉ dùng offline (kiểm chứng, huấn luyện, vẽ hình) và không cần có trên máy chấm. Máy chấm cần **Node.js ≥ 18**
để `nest` tự gọi `checker/check.mjs` trước khi ghi nghiệm (không có Node thì `nest` vẫn chạy, dựa vào validator nội bộ).

## Lõi (Rust, `core/`)
| Crate | Phiên bản (Cargo.lock) | License | Ghi chú |
|---|---|---|---|
| serde_json (+float_roundtrip) | 1.0.157 | MIT OR Apache-2.0 | đọc/ghi JSON |
| serde_core | 1.0.230 | MIT OR Apache-2.0 | phụ thuộc của serde_json |
| itoa | 1.0.19 | MIT OR Apache-2.0 | phụ thuộc của serde_json |
| memchr | 2.8.4 | Unlicense OR MIT | phụ thuộc của serde_json |
| zmij | 1.0.23 | MIT | phụ thuộc của serde_json (in số thực) |
| serde, serde_derive, proc-macro2, quote, syn, unicode-ident | xem Cargo.lock | MIT OR Apache-2.0 (unicode-ident: + Unicode-3.0) | chỉ có trong Cargo.lock, không biên dịch vào `nest` |

## Checker và công cụ
| Thư viện | Dùng ở | License | Ghi chú |
|---|---|---|---|
| Node.js stdlib (`node:test`, `fs`) | checker/ | MIT | checker là bản port nguyên văn bundle web |
| shapely | checker/verify.py (kiểm chứng độc lập, không ở lõi) | BSD-3-Clause | |
| prettier (chỉ để đọc bundle, không commit) | — | MIT | |
| numba | bench/spike (chỉ spike Phase 1) | BSD-2-Clause | |
| Python stdlib | bench/, tools/, viewer/, ai/features.py | PSF | viewer xuất SVG thuần, không cần thư viện |
| lightgbm 4.7 | ai/train.py (huấn luyện offline) | MIT | mô hình xuất JSON, Rust tự đánh giá cây, **không** cần Python lúc chạy |
| numpy, scipy | ai/train.py (phụ thuộc lightgbm) | BSD-3-Clause | |
