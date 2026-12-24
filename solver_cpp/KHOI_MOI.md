# Dựng khối bằng lõi `so-do` (nhánh `cai-tien-main`)

Nhánh này tách từ `main` (4785655). `main` không bị sửa. Cách mới **chưa bật mặc định**: phải thêm cờ như dưới đây.

## Đổi gì so với `main`

`main` xếp một khối nhỏ gồm k bộ rồi lặp khối đó dọc tấm 6000 mm. Nhánh này giữ khung đó và đổi các bước sau:

| Cờ của `bin/nest` | Việc | Mã nguồn |
|---|---|---|
| `--khoi moi` | Dựng khối bằng lõi `so-do` (bảng NFP, xếp theo hàng có luyện kim, dồn chặt), dài khoảng 1000 mm | `tile_phase_moi` trong `main.cpp`, `pack_block` trong `so_do.cpp` |
| `--ep-tam 1` | Lấy tấm n+1 bộ hơi dài rồi ép cho vừa 6000 mm | `ep_tam.cpp` |
| `--noi 1` | Cách ghép khối khác, chưa thấy lợi nên để tắt | `tiling.cpp` |

Luật giữ nguyên: khe từ 1 mm, không lật, góc lệch tối đa 8°. Đề quá ít thời gian hoặc mảnh quá nhỏ thì tự quay về cách cũ.

## Chạy thử

```
sh solver_cpp/build.sh
NEST_CO="--khoi moi --ep-tam 1" python solve.py de.json ra.json
```

Trên Windows PowerShell thì gõ `$env:NEST_CO="--khoi moi --ep-tam 1"` trước, rồi chạy `python solve.py de.json ra.json`.

So hai bản trên cùng máy, với `../goc` là một bản tải `main` đã build:

```
python scripts/do_de.py DE_TRAIN --tap huan_luyen --moi-buoc 30 --ra kq.csv \
  --bien '{"main":{"GOC":"../goc"},"moi":{"NEST_CO":"--khoi moi --ep-tam 1"}}'
```

## Số đo hiện có

120 đề của tập `huan_luyen`, 110 giây, 4 luồng, mọi nghiệm qua `src/verifier.py`:

| Bản | Tổng số bộ | Hơn / bằng / kém `main` |
|---|---|---|
| `main` | 2.174 | |
| `--khoi moi` | 2.200 | 27 / 92 / 1 |
| `--khoi moi --ep-tam 1` | 2.203 | 30 / 89 / 1 |

Phần thêm của `--ep-tam` (3 bộ) chưa vượt sai số. Đây là các đề dùng để chỉnh; lượt đo 1.000 đề đang chờ chạy.

## Chỗ còn cải tiến được

1. **Bước ghép khối vào tấm.** Trên 200 đề, khối tốt nhất phủ trung bình 86,1%, còn cả tấm của `main` phủ 82,4%. Phần chênh nằm ở chỗ nối khối và đuôi tấm.
2. **Thêm bộ thứ n+1.** Ép tấm mới thêm được rất ít; nên thử bỏ ra vài mảnh ở đuôi rồi xếp lại cả đoạn cuối.
3. **Độ dài khối.** Khối ngắn 200–400 mm kém khối tốt nhất 3,4 điểm phủ, 800–1600 mm kém khoảng 0,8 điểm. Đang đo 1000, 1500 và 2000 mm.

Đã thử và không có lợi: tắt xếp theo hàng (`hang 0`), đổi số phương án xếp (`plans` 0 và 5).

## Khi đo

`benchmarks/de_thi/chia_tap.json` chia 1.000 đề thành 600 `huan_luyen`, 200 `phat_trien`, 200 `giu_rieng`. Chỉnh trên `huan_luyen`, xác nhận trên `phat_trien`, và chỉ dùng `giu_rieng` cho lần chấm cuối.
Sửa `.github/workflows/do-de.yml` trên nhánh này sẽ khởi động 20 máy GitHub, nên đừng sửa khi đang có lượt đo khác.
