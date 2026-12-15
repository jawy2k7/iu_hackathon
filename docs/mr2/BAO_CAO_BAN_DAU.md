# MR2: cho N bộ, tìm L ngắn nhất (kết quả đo 14/12/2026)

## Thuật toán (chế độ `--sets N` thêm vào solver C++ của mihu)
1. Đọc đề, tiền xử lý như solver gốc (rút gọn phình ra, chia lồi, prior góc, cấu hình `fine`). Cho chiều dài vải tự do.
2. Mỗi luồng xếp N bộ bằng bottom-left-fill vào dải dài rồi co dải bằng GLS (tách chồng lấn, co 1% rồi mịn dần).
3. Luồng chẵn xếp từng mảnh; luồng lẻ xếp các cặp mảnh lồng nhau như vật cứng, rồi tách ra và co tiếp.
4. Lấy sơ đồ ngắn nhất, kiểm bằng checker độc lập, ghi file. Khúc vải tồn = 6000 − L, rộng đủ khổ 1500 mm.

## Số đo (8 đề train, N = 5, 10, 15, 30 s, 4 luồng, so với Rust `min_length` 40 s)
22 trường hợp so sánh được: L ngắn hơn trung bình 8,7% (3,1% đến 12,8%). Hiệu suất u từ 0,748 lên 0,819.
24/24 sơ đồ C++ đủ N bộ, 23 hợp lệ; trường hợp còn lại (set_000500, N=15) cần 8744 mm nên vượt vải 6000 mm, đúng như cận diện tích.
Chi tiết: bang_L_theo_N.csv. Patch: mihu_sets_mode.patch (áp lên nhánh mihu).
Lưu ý: mỗi cấu hình chạy 1 lần, nhiễu seed khoảng 1%.
