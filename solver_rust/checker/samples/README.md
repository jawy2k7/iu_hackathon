# Mẫu nộp thử lên web checker

Input: `data/train/set_000000.json` (2 bộ, 24 mảnh, một số mảnh xoay 37.3°). Cả 3 file đều valid theo checker cục bộ.

| File | piece_id | Trường vị trí |
|---|---|---|
| `set_000000_original_id.json` | id gốc (`piece0`) | `rotation,x,y` + `vertices` |
| `set_000000_indexed_id.json` | mã web + số thứ tự (`A1`, `A2`, …) | `rotation,x,y` + `vertices` |
| `set_000000_pose_only.json` | id gốc | chỉ `rotation,x,y` |

Cách thử: trên web nạp input `set_000000.json`, rồi "nạp output" từng file. Ghi lại file nào được nhận và n hiển thị, sửa luật 3 trong CLAUDE.md.
Tạo lại: `node checker/make_samples.mjs`. Đổi kiểu piece_id cho một output bất kỳ: `node checker/reformat.mjs in.json out.json --piece-id-style=indexed -o out2.json`.

## Kết quả nộp thử (10/12/2026)
Web đổi tên mảnh của input thành A, B, C… khi nạp và luôn nạp kèm 5 đề mẫu `set_0000`–`set_0004`, nên cả 3 file trên đều bị
báo "Không tìm thấy mảnh". Chỉ dạng có `"piece_ref": "set_000000.json::A"` (tên file input + chữ cái theo thứ tự mảnh) được nhận:
HỢP LỆ, 2 bộ, 24 mảnh. `nest` nay luôn xuất `piece_ref`. Lưu ý: tên file input khi nạp lên web phải đúng tên trong `piece_ref`.
