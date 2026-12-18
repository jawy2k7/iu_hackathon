# Kết quả thử web checker của Ban tổ chức (17/12/2026)

Web checker là trang demo của Ban tổ chức (BTC) tại https://it-hackathon-2026.vercel.app/. Ta nạp input và output lên, bấm "Nộp", trang báo số bộ, diện tích vải thừa (WA) và các vi phạm.
Đội đã thử 4 ca mẫu, 27 file "nghi ngờ" (mỗi file dò một chỗ đề viết chưa rõ) và 3 output thật của solver. Mục đích là xem web chấm có giống verifier của đội (`src/verifier.py`) không.

## Tóm tắt

1. **Web báo lỗi oan khi hai mảnh xoay lệch nhau đúng 180° nằm cạnh nhau.** 169/172 output hiện có của solver dính lỗi này. Nếu máy chấm chính thức giống web, các output đó bị tính 0 bộ. **Cần team chọn cách xử lý (mục 4).**
2. **Có bất kỳ lỗi nào là cả bài bị tính 0 bộ**, không chỉ trừ bộ bị lỗi.
3. **Web không đọc `piece_id` như đề viết.** Muốn thử trên web, phải đổi output bằng `spikes/s1_checker/sang_web.py`.
4. Các quy tắc còn lại web chấm **giống verifier của đội**, kể cả WA khớp đến 3 chữ số thập phân. Verifier của đội còn chặt hơn web ở phần kiểm tra hình, nên vẫn tin được.

## 1. Lỗi 180°: chuyện gì xảy ra

![Hai cặp mảnh đúng luật nhưng bị web báo vi phạm](../results/fig/web_checker_180.png)

- **Bên trái:** tam giác và bản xoay 180° của nó. Hai cạnh đỏ song song, cách nhau 5,66 mm, vượt xa mức 1 mm mà đề yêu cầu. Web vẫn báo "vi phạm khe dao".
- **Bên phải:** một cặp mảnh thật trong output `set_000012` của solver. `piece0` ở bộ 9 xoay 90° và ở bộ 12 xoay 270°, tức lệch nhau 180°. Hai cạnh đỏ cách nhau 1,04 mm, vẫn đúng luật, nhưng web báo vi phạm và cả bài bị tính 0 bộ.

**Nguyên nhân (đoán từ code của web, nhánh `mr2-improve` đã chép lại):** khi hai cạnh song song, web không đo khoảng cách giữa chúng. Nó chỉ xem hai cạnh có nằm trong cùng một vùng chữ nhật bao quanh hay không, nếu có thì coi như chạm nhau. Hai mảnh lệch 180° thường có cạnh song song quay mặt vào nhau, nên hay dính lỗi này.

**Bằng chứng trên web:**

| Thử nghiệm | Web chấm |
|---|---|
| Tam giác + bản xoay đúng 180°, cách 5,66 mm | ❌ vi phạm khe dao |
| Như trên nhưng xoay 180,001° (lệch thêm 0,001°) | ✅ hợp lệ |
| Hai hình bình hành **cùng hướng**, cạnh xiên cách 5,37 mm | ✅ hợp lệ |
| Output thật `set_000006` (không có cặp nào bị dự đoán báo) | ✅ hợp lệ, 15 bộ, WA khớp verifier |
| Output thật `set_000012` (3 cặp lệch 180°) | ❌ 0 bộ, đúng 3 vi phạm |
| Output thật `set_000025` (7 cặp lệch 180°) | ❌ 0 bộ, 5 vi phạm |

**Mức độ ảnh hưởng.** Dùng lại hàm kiểm tra của web để mô phỏng trên 172 output trong `results/outputs/`:
- 169 file có ít nhất một cặp lệch 180° bị báo, tổng cộng 3.855 cặp.
- Chỉ 3 file không có cặp nào.

Đây là mô phỏng, nhưng đã khớp với web ở cả 3 file thử thật.

## 2. Các quy tắc chấm khác của web

| Tình huống | Web | Verifier của đội | Ghi chú |
|---|---|---|---|
| Có một lỗi bất kỳ (khe, lấn mép, bộ thiếu/thừa mảnh) | **Cả bài 0 bộ** | `n` trừ bộ lỗi; `n_strict` = 0 | Đề có hai câu mâu thuẫn; web theo kiểu `n_strict` |
| Khe hoặc lấn mép sai lệch 5e-7 mm | Hợp lệ | Hợp lệ | Ngưỡng sai số ε = 1e-6 giống nhau |
| Khe hoặc lấn mép sai lệch 2e-6 mm | Lỗi | Lỗi | |
| Khe đúng 1 mm, mảnh chạm mép hoặc góc vải, góc xoay lẻ | Hợp lệ | Hợp lệ | |
| Mảnh lõm, nhét vật vào hốc cách đúng 1 mm | Hợp lệ | Hợp lệ | |
| Mảnh nằm trọn trong mảnh khác (không chạm cạnh) | Lỗi | Lỗi | Thử cả tròn, tam giác, vuông |
| Bộ thiếu hoặc thừa mảnh | Lỗi | Lỗi | Web ghi "Còn thiếu: A, B, C, D" dù input chỉ có A, B (lỗi hiển thị) |
| `set_id` không liên tục (1, 7) hoặc bằng 0 | Hợp lệ | Hợp lệ | |
| Danh sách rỗng | Hợp lệ, 0 bộ, WA = L × W | Như web | |
| Mảnh bị **lật** | **Hợp lệ** | Lỗi | Web không kiểm tra lật như đề viết |
| Một đỉnh bị méo 5e-6 mm | **Hợp lệ** | Lỗi | Web lỏng hơn đề |
| Output chỉ có `piece_id` như đề | Không nạp được | Đọc được | Web đổi tên mảnh thành A, B, C… và cần `piece_ref` |

Web chỉ nạp được tối đa 400 mảnh, mà chỉ 96/172 output thật nằm trong giới hạn này. Bấm "Nộp" không gửi gì lên mạng: checker chạy hoàn toàn trong trình duyệt.

## 3. Ý nghĩa cho đội

- Verifier của đội khớp với web ở mọi chỗ, trừ hai điểm: lỗi 180° (web sai) và kiểm tra hình (web lỏng hơn). Không cần sửa verifier.
- Vì web tính cả bài 0 bộ khi có lỗi, mọi con số báo cáo nên dùng `n_strict`. Solver phải giữ quy tắc "chạy verifier trước khi ghi, lỗi thì lùi về nghiệm hợp lệ".
- Câu hỏi lớn còn bỏ ngỏ: **máy chấm chính thức có dùng chung code với web không?** Nếu có, lỗi 180° làm gần như mọi output bị 0 điểm.

## 4. Cần team quyết: xử lý lỗi 180°

| Lựa chọn | Ưu | Nhược |
|---|---|---|
| (a) Chờ BTC trả lời, chưa sửa gì | Không tốn công | Nếu BTC trả lời muộn hoặc nói "giống web" thì không còn thời gian sửa |
| (b) Thêm bước cuối: mảnh nào lệch 180° với mảnh bên cạnh thì xoay thêm khoảng 0,001°, rồi chạy lại verifier. Nhánh C++ (`mr2-improve`) đã làm cách này | An toàn dù máy chấm thật có lỗi hay không; thử trên web đã qua | Phải viết code và đo lại; nếu khe đang sát 1 mm, xoay thêm có thể làm mất vài bộ |
| (c) Không cho hai mảnh lệch 180° nằm cạnh nhau, ví dụ mỗi loại mảnh chỉ dùng 0° và 90° | Đơn giản | Mất phần ghép cặp 180° của solver v1, chắc chắn giảm số bộ |

Gợi ý, để team chốt: gửi câu hỏi cho BTC ngay (mục 5), đồng thời làm (b) dưới dạng một tùy chọn bật/tắt. Như vậy đo được mất bao nhiêu bộ và có sẵn phương án khi BTC trả lời.
Chốt xong thì ghi vào bảng "Quyết định của team" trong `PROGRESS.md`.

## 5. Câu hỏi gửi BTC (sửa lại rồi gửi)

> Chào Ban tổ chức, đội em thử checker trên trang demo it-hackathon-2026.vercel.app và có vài câu hỏi:
> 1. Máy chấm chính thức có dùng chung code với checker trên trang demo không?
> 2. Trên trang demo, hai mảnh xoay lệch nhau 180° có cạnh song song cách nhau hơn 1 mm (ví dụ 5,66 mm) vẫn bị báo "vi phạm khe dao". Đội em gửi kèm file input và output để tái hiện. Máy chấm chính thức có chấm như vậy không?
> 3. Khi có vi phạm, số bộ được tính là 0 cho cả lời giải (như trang demo) hay chỉ trừ các bộ bị vi phạm?
> 4. Máy chấm chính thức đọc `piece_id` như đề viết, hay `piece_ref` như trang demo?
>
> Đội em cảm ơn ạ.

File đính kèm cho câu 2: `spikes/s1_checker/files/input_tam_giac_doi.json` và `spikes/s1_checker/files/nghi_ngo/p19_song_song_180_chi_set1.json`.

## 6. Tự kiểm lại

Mọi lệnh chạy từ thư mục `IU hackathon`:

```bash
uv run python spikes/s1_checker/make_files.py        # 4 ca mẫu → spikes/s1_checker/files/
uv run python spikes/s1_checker/make_probes.py       # 27 file nghi ngờ → files/nghi_ngo/ (+ manifest.json)
uv run python spikes/s1_checker/sang_web.py <input.json> <output.json> <output_web.json>   # đổi output sang định dạng web
uv run --with matplotlib python spikes/s1_checker/ve_loi_180.py                            # vẽ lại hình ở mục 1
```

- Kết quả từng file thử, nguyên văn thông báo của web: `spikes/s1_checker/ket_qua_web.md`.
- Cách nhờ Claude in Chrome tự nạp file và đọc kết quả trên web: `spikes/s1_checker/HUONG_DAN_THU_WEB.md`.
- Khi nạp lên web, file input phải giữ đúng tên, vì `piece_ref` có ghi tên file input.
