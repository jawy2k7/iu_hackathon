# EDA: bộ đề, các phiên bản solver và mối liên hệ giữa chúng

> Cập nhật: 11/12/2026, 21:00. Bản viết lại cho dễ đọc. Mọi bảng số chi tiết nằm ở **Phụ lục** cuối file.
>
> **Dữ liệu dùng:**
> - 1000 đề train;
> - kết quả Kaggle của 12 phiên bản (1000 đề × 105 s);
> - 6 lượt đo val100 trên cloud;
> - lần đo trần thời gian (40 đề);
> - sơ đồ xếp chạy lại ở máy.
>
> Chưa có `iu-mbr-g0` và `iu-mbr-nogls` (chưa chạy xong).

## Đọc trong 1 phút

![Các mối liên hệ nối với nhau thế nào](eda/eda_22_chuoi_lien_he.png)

1. **Đề được sinh từ một bộ khuôn mảnh may.** Chỉ khoảng 12 khuôn lớn chiếm phần lớn diện tích vải.
2. **Đề dễ hay khó là do hình dạng mảnh.** Mảnh nhỏ và lồi xếp được khoảng 83 % vải, mảnh to và lõm chỉ khoảng 74 %. Số loại mảnh không ảnh hưởng.
3. **Mọi đề đều bắt đầu từ cùng một mức.** Lượt xếp đầu tiên đạt khoảng 76 % cận ở mọi đề. Phần chênh lệch sinh ra ở **giai đoạn tìm kiếm** sau đó, và đề tính nhanh được thêm nhiều hơn đề tính chậm.
4. **Góc MBR lợi nhất khi mảnh lớn chỉ lệch trục vài độ.** GLS lấy mất phần lợi đó vì chiếm thời gian tìm kiếm.
5. **Qua 12 phiên bản, số bộ tăng từ 17,53 lên 18,16 bộ/đề.** Ba bước lớn là v2, tắt GLS và góc MBR. Phần tăng dồn nhiều vào đề có cận lớn.
6. **Phần ML:**
   - Mô hình n̂ đã cũ: đoán thấp nhất đúng ở những đề góc MBR lợi.
   - Chọn cấu hình riêng cho từng đề chỉ thêm tối đa +0,09 bộ/đề, nên không đáng làm.

---

## Cách đọc file này

Mỗi mục là một **câu hỏi**. Trả lời ngắn nằm ngay dưới câu hỏi, rồi đến hình, rồi đến "Nghĩa là gì".

**Từ cần biết:**

| Từ | Nghĩa |
|---|---|
| **Cận** | Số bộ tối đa nếu vải được lấp kín 100 % (làm tròn xuống). Không đề nào đạt cận. |
| **Dùng vải** | Phần trăm diện tích vải được dùng. Đây là thước đo "đề khó / dễ" công bằng nhất. |
| **Δ** | Chênh lệch số bộ giữa hai phiên bản trên **cùng** một đề. |
| **ρ** | Mức liên hệ giữa hai đại lượng, từ −1 đến +1. +1 là cùng tăng; −1 là cái này tăng thì cái kia giảm; 0 là không liên quan. Từ 0,3 trở lên (theo trị tuyệt đối) là liên hệ rõ. |
| **Góc MBR** | Xoay mỗi mảnh cho hình chữ nhật bao nhỏ nhất của nó nằm thẳng theo vải. |
| **Lệch trục** | Mảnh trong file đề nằm nghiêng bao nhiêu độ so với vải. |
| **BLF** | Thuật toán đặt từng mảnh vào chỗ thấp nhất, trái nhất. |
| **GLS** | Bước tối ưu cục bộ chạy sau BLF. |
| **nogls** | Bản chỉ chạy BLF, không có GLS. Đây là mốc so sánh. |
| **angles-g0** | Bản tốt nhất hiện tại: danh mục cấu hình có góc MBR, không GLS. 18,16 bộ/đề. |

---

## A. Đề trông như thế nào?

### A1. Một đề gồm những gì?

**Trả lời:** mỗi đề là một bộ quần áo gồm 6–16 loại mảnh và 9–40 mảnh. Vải lúc nào cũng là 6000 × 1500 mm. Cận dao động từ 6 đến 43 bộ, trung vị 21.

![Sáu đề tiêu biểu](eda/eda_03_vi_du_de.png)

![Phân bố các đại lượng chính](eda/eda_01_tong_quan_de.png)

**Nghĩa là gì:** đề cận 6 và đề cận 43 rất khác nhau. Vì vậy khi so sánh nên dùng Δ trên cùng một đề, hoặc tỉ lệ dùng vải.

### A2. Mảnh lấy từ đâu ra?

**Trả lời:** từ một bộ khuôn. 11 593 loại mảnh chỉ có 35 số đỉnh khác nhau. Các mảnh cùng số đỉnh là cùng một khuôn, được phóng to hoặc thu nhỏ, đôi khi co giãn lệch theo một chiều.

![12 khuôn chiếm nhiều diện tích nhất](eda/eda_15_khuon_manh.png)

| Nhóm mảnh | % số loại | % diện tích vải |
|---|---|---|
| Mảnh cạnh thẳng, ≤ 8 đỉnh (chữ nhật, dải) | 27 % | 3 % |
| 9–32 đỉnh | 19 % | 4 % |
| Mảnh cong, > 32 đỉnh | 54 % | **93 %** |

- 4 khuôn lớn nhất (74, 75, 89, 81 đỉnh) chiếm 69 % diện tích của cả bộ đề.
- Mảnh dài nhất chỉ 561 mm, chưa tới nửa khổ vải. Mảnh nào cũng lọt khổ vải ở mọi góc xoay.

**Nghĩa là gì:**
- Bài toán thực chất là **xếp vài khuôn cong lớn cho khít**. Mảnh nhỏ chỉ để lấp khe.
- Nếu đề chấm dùng cùng bộ khuôn thì những gì học được trên train (khuôn nào khó, góc nào tốt) sẽ dùng được ở đó. Đây là suy luận, chưa kiểm chứng được.

### A3. Mảnh có nằm thẳng theo vải không?

**Trả lời:** phần lớn là không. 71 % diện tích là mảnh nghiêng 2–10°. Chỉ 8 % diện tích là mảnh nằm thẳng tuyệt đối, và đó toàn là mảnh nhỏ.

![Kích thước, góc lệch, nhóm số đỉnh](eda/eda_02_manh.png)

**Nghĩa là gì:** xếp ở góc 0°/90° như bản cũ nghĩa là đặt mảnh nghiêng vài độ. Mảnh dài 500 mm nghiêng 5° chiếm thêm một dải rộng khoảng 44 mm. Đây là lý do góc MBR có tác dụng (mục C3).

---

## B. Đề nào khó, và vì sao?

### B1. Đo độ khó bằng gì?

**Trả lời:** bằng tỉ lệ dùng vải, không bằng tỉ lệ "n / cận". Cận bị làm tròn xuống: đề có cận thật 22,9 và đề có cận thật 22,1 đều ghi cận 22. Vì vậy n / cận phụ thuộc vào phần lẻ bị bỏ đi (ρ +0,30), trong khi tỉ lệ dùng vải thì không (ρ −0,01).

![n/cận bị méo, dùng vải thì không](eda/eda_08_phan_le_can.png)

**Nghĩa là gì:** khi so hai *nhóm đề* với nhau thì dùng tỉ lệ dùng vải. Khi so hai *phiên bản* trên cùng bộ đề thì n / cận vẫn dùng được, vì mẫu số giống nhau.

### B2. Đặc điểm nào liên quan tới độ khó?

**Trả lời:** hình dạng mảnh quan trọng nhất, rồi đến cỡ mảnh. Số loại mảnh không liên quan.

![Bản đồ liên hệ](eda/eda_16_ban_do_lien_he.png)

| Đặc điểm của đề | Liên hệ với dùng vải | Nhóm ít nhất → nhóm nhiều nhất |
|---|---|---|
| Mảnh lồi | **rõ, +0,52** | 76,1 % → 81,4 % |
| Cận lớn (bộ nhỏ) | rõ, +0,48 | 75,3 % → 80,8 % |
| Nhiều diện tích mảnh nhỏ cạnh thẳng | rõ, +0,37 | 76,2 % → 80,3 % |
| Mảnh thuôn dài | rõ, +0,33 | 77,1 % → 80,5 % |
| Mảnh lệch trục > 5° | vừa, −0,30 | 80,3 % → 77,1 % |
| Nhiều đỉnh (đề nặng tính) | rõ, −0,32 | |
| Nhiều mảnh cong / bộ | rõ, −0,37 | 80,0 % → 75,7 % |
| Mảnh to | **rõ, −0,48** | 80,5 % → 74,9 % |
| Nhiều đỉnh lõm | **rõ, −0,49** | 80,7 % → 75,4 % |
| Số loại mảnh; mỗi loại lặp nhiều lần | không (≈ 0) | |
| Mảnh xếp chồng theo khổ vải bị dư | yếu (−0,15), hết hẳn khi đã tính tới hình dạng | |

![Dùng vải theo 6 đặc điểm](eda/eda_07_hieu_suat_theo_dac_trung.png)

**Nghĩa là gì:**
- **Mảnh lõm để lại chỗ trống không lấp được.** Mảnh to thì ít cách xoay xở.
- **Mảnh nhỏ cạnh thẳng là "vữa" lấp khe.** Đề có nhiều mảnh như vậy thì chặt hơn.
- **Đã thử và loại một giả thuyết:** "khổ 1500 mm chia không chẵn cho chiều dài mảnh lớn làm phí vải" không đúng. Mảnh được lồng vào nhau chứ không xếp như hộp.

### B3. Hai yếu tố mạnh nhất cộng lại thì sao?

**Trả lời:** chúng cộng dồn. Mảnh nhỏ và lồi dùng được 83,1 % vải; mảnh to và lõm chỉ 73,6 %. Hai đầu chênh nhau gần 10 điểm.

![Bản đồ nhiệt: độ lồi × cỡ mảnh](eda/eda_17_hai_yeu_to.png)

**Nghĩa là gì:**
- Chỉ từ hình học của đề, một mô hình đơn giản giải thích được khoảng 55 % độ khó (mục E1).
- Khi một đề cho kết quả thấp, nên xem đề đó thuộc ô nào trước khi kết luận solver kém.

### B4. Khuôn mảnh nào làm đề khó?

**Trả lời:** khuôn 75, 74 và 73 đỉnh: mảnh to, lõm, có một mỏm nhô. Khuôn 74 và 75 còn nghiêng khoảng 6°. Đề có khuôn 75 đỉnh dùng vải kém 2,8 điểm. Ngược lại, đề có các khuôn nhỏ cạnh thẳng (17, 21, 4 đỉnh) tốt hơn 1,2–1,4 điểm.

![Khuôn làm khó, khuôn làm dễ](eda/eda_18_khuon_kho_de.png)

**Nghĩa là gì:** khuôn khó *vì* nó to và lõm. Khi đã tính tới độ lồi và cỡ mảnh thì khác biệt gần như biến mất. Không có khuôn nào "kỳ lạ" cần xử lý riêng. Nhưng nếu muốn cải tiến nhắm vào một chỗ, thì khuôn 74/75 đỉnh chiếm 45 % diện tích là chỗ đáng nhắm nhất.

### B5. Đề khó với bản này có khó với mọi bản không?

**Trả lời:** có. Thứ hạng độ khó gần như giữ nguyên giữa các phiên bản (ρ 0,79 giữa nogls và angles-g0). Chênh lệch giữa các đề (độ lệch chuẩn 4,0 điểm % cận) lớn gấp đôi chênh lệch giữa các phiên bản trên cùng một đề (1,8 điểm).

**Nghĩa là gì:** độ khó là tính chất của đề, không phải của solver. Cải tiến nào cũng chỉ dời cả bộ đề lên một ít.

---

## C. Các phiên bản tiến bộ thế nào?

### C1. Hành trình 12 phiên bản

**Trả lời:** tăng từ 17,53 lên 18,16 bộ/đề (+0,63) qua 4 bước được giữ. 7 thử nghiệm khác bị loại.

![Hành trình phiên bản](eda/eda_19_hanh_trinh.png)

### C2. Mỗi thay đổi đóng góp bao nhiêu?

**Trả lời:**

| Thay đổi | Δ bộ/đề | Giữ / loại |
|---|---|---|
| v1 → v2 (xen kẽ từng bộ, tìm nhị phân mục tiêu, ...) | **+0,30** | giữ |
| Ghép cặp 180° (đo bằng cách bỏ đi) | **+0,23** | giữ |
| Góc MBR (cùng danh mục, cùng không GLS) | **+0,20** | giữ |
| Tắt GLS, BLF dùng hết giờ | **+0,14** | giữ |
| LightGBM chọn mục tiêu | +0,01 | giữ (là phần ML, trong nhiễu) |
| Danh mục nhiều cấu hình, góc 0/90/180/270 | −0,01 | không lợi |
| Lặp khối | −0,02 | loại |
| Bước quét 4 mm | −0,46 | loại (chậm quá, 96 đề > 100 s) |

![12 phiên bản so với nogls](eda/eda_05_phien_ban.png)

### C3. Cải tiến lợi ở loại đề nào?

**Trả lời:** góc MBR lợi nhiều nhất ở đề mảnh **lệch nhẹ**, đề mảnh **lồi** và đề **cận lớn**. Ghép cặp 180° cũng lợi nhiều ở đề lồi. Cả quãng tiến bộ từ v1 đến angles-g0 dồn vào đề cận lớn: +0,39 bộ ở đề cận 6–14, +1,02 bộ ở đề cận 32–43.

![Lợi ích theo nhóm đề](eda/eda_09_loi_ich_theo_nhom.png)

| Nhóm đề | Góc MBR thêm | GLS thêm vào MBR | Ghép cặp thêm |
|---|---|---|---|
| Mảnh gần như không lệch quá 5° | **+0,40** | **−0,42** | +0,34 |
| Hầu hết diện tích lệch > 5° | +0,12 | −0,15 | +0,21 |
| Mảnh lồi nhất | **+0,39** | −0,31 | **+0,40** |
| Mảnh lõm nhất | +0,11 | −0,23 | +0,11 |
| Cận 32–43 | +0,35 | −0,39 | +0,25 |
| Cận 6–14 | +0,07 | −0,21 | +0,10 |

**Nghĩa là gì:**
- **Mảnh lệch nhẹ:** dựng thẳng lại thì xếp được thành cột khít (xem sơ đồ set_000709, mục G).
- **Mảnh lệch mạnh** thường cũng là mảnh lõm. Xoay mọi mảnh theo MBR không giúp được.

  Điều này ủng hộ nước thử **M6 trong A2: chọn góc riêng cho từng loại mảnh**, thay vì xoay tất cả.
- **Đề cận lớn** có nhiều bộ nên nhiều cơ hội thêm bộ thứ n+1.

### C4. Vì sao GLS lại làm hại?

**Trả lời:** GLS chiếm 40 % thời gian. Phần thời gian đó đúng là lúc BLF góc MBR cần để tìm thêm bộ.

![MBR và GLS kéo ngược nhau](eda/eda_20_mbr_gls.png)

| Đề mà góc MBR… | Số đề | Thêm GLS vào thì mất | Sau khi thêm GLS, vẫn hơn nogls |
|---|---|---|---|
| kém nogls 1 bộ | 40 | +0,07 (gần như không đổi) | 0 |
| bằng nogls | 745 | −0,11 | 7 |
| hơn 1 bộ | 202 | **−0,83** | 44 (22 %) |
| hơn 2–3 bộ | 13 | **−1,23** | 7 |

**Nghĩa là gì:** ở 78 % số đề mà góc MBR thêm được 1 bộ, GLS lấy lại hết. Hai thứ này kéo ngược nhau (ρ −0,61). Kết luận "tắt GLS" là chắc chắn, không phải nhiễu.

---

## D. Thời gian

### D1. Đề chậm thua ở đâu?

**Trả lời:** ở giai đoạn tìm kiếm, không phải ở lượt xếp đầu.

- Sau lượt đầu, đề nhanh và đề chậm đều đạt khoảng 76 % cận.
- Sau đó, đề nhanh được thêm 6,2 % cận, đề chậm chỉ thêm 4,4 %.
- Điều này vẫn đúng khi so các đề có cận tương tự nhau.

Thời gian lượt đầu do tổng số đỉnh quyết định (ρ +0,85).

![Tốc độ và giai đoạn tìm kiếm](eda/eda_21_toc_do_tim_kiem.png)

**Nghĩa là gì:**
- Làm solver nhanh hơn ở đề nhiều đỉnh, ví dụ bằng cách rút gọn đa giác mạnh hơn, sẽ chuyển thành thêm bộ.
- Thời gian là tài nguyên chính. Vì thế GLS (chiếm 40 % giờ) mới gây hại.

### D2. Cho chạy lâu hơn thì sao? Đề nào vượt 100 s?

**Trả lời:**
- **Thêm thời gian lợi ít:** từ 105 s lên 300 s chỉ được +0,15 bộ/đề, lên 600 s không thêm gì.
- **10 đề vượt 100 s của angles-g0 đều là đề cận lớn** (trung bình 30,8 so với 22,1), không phải đề nhiều đỉnh. Có thể lượt BLF cuối ở đề nhiều bộ dài hơn nên vượt hạn.

![Cloud và Kaggle; trần thời gian](eda/eda_11_cloud_kaggle_tran.png)

![Thời gian theo số đỉnh và theo cận](eda/eda_10_thoi_gian.png)

**Nghĩa là gì:** kiểm tra hạn giờ bên trong `_bl_scan` nên được thử trên đề cận ≥ 30.

### D3. Đo trên cloud có tin được không?

**Trả lời:** có. Trên cùng 100 đề, cloud cao hơn Kaggle 0,07 bộ/đề, nhưng chênh lệch giữa hai phiên bản thì giống hệt nhau (+0,23). Solver cũng tất định: chạy lại cho ra kết quả giống hệt trên cả 100 đề.

---

## E. Phần ML

### E1. Mô hình n̂ trong solver còn đúng không? Sai ở đâu?

**Trả lời:**
- Mô hình học từ kết quả của v1 nên nay đoán thấp. Lệch trung bình so với angles-g0 là −0,54 bộ, so với v1 chỉ +0,09.
- **Nó đoán sai nhiều nhất đúng ở những đề góc MBR lợi:** −0,82 bộ ở nhóm mảnh lệch nhẹ, −0,30 ở nhóm lệch mạnh.

Riêng độ khó thì dự đoán được khá tốt chỉ từ hình học: R² 0,54–0,58. Các yếu tố mạnh nhất là độ lồi, cỡ mảnh, diện tích bộ và số đỉnh lõm.

![Mô hình n̂ và mô hình độ khó](eda/eda_12_ml.png)

**Nghĩa là gì:** huấn luyện lại n̂ bằng kết quả của bản mới sẽ sửa đúng chỗ đang sai. Việc này rẻ: chỉ cần đổi file nhãn.

### E2. Có nên dùng ML chọn cấu hình riêng cho từng đề?

**Trả lời:** không đáng.
- Kể cả khi mỗi đề luôn chọn đúng bản tốt nhất trong 12 bản, cũng chỉ thêm +0,09 bộ/đề.
- Mô hình dự đoán "đề nào được lợi từ MBR" chỉ đạt AUC 0,64 (0,5 là đoán bừa, 1,0 là đúng hết).

**Nghĩa là gì:** ML có ích nên nằm *bên trong* solver, như A2 (học chọn nước thử lại) và n̂ (chọn mục tiêu), chứ không phải ở mức chọn cấu hình cho cả đề.

---

## F. Vải thừa (WA) giảm được bao nhiêu?

**Trả lời:** mỗi đề thừa trung bình 1,97 m² vải.

- 0,37 m² không tránh được, vì cận phải làm tròn xuống.
- 1,60 m² là do còn thiếu trung bình 4 bộ so với cận.
- Thêm 1 bộ giảm WA đúng bằng diện tích một bộ, từ 0,20 đến 1,35 m² tuỳ đề.

![Vải thừa](eda/eda_13_vai_thua.png)

**Nghĩa là gì:**
- Nếu điểm tính bằng *tổng* WA, một bộ thêm ở đề cận nhỏ đáng bằng khoảng 3 bộ ở đề cận lớn. Nhưng đề cận nhỏ lại là nơi khó thêm bộ nhất.
- Cần hỏi BTC điểm được cộng thế nào.

---

## G. Sơ đồ xếp thật

![Sơ đồ xếp thật](eda/eda_14_xep_that.png)

Các sơ đồ này chạy lại ở máy, 105 s, cùng cấu hình kernel. set_000367 ở máy được 8 bộ, trên Kaggle được 7; 3 đề còn lại bằng Kaggle.

- **Đề khó nhất (set_000367):** mảnh to, lõm, nhiều cung cong. Giữa các mảnh còn khe khắp tấm vải.
- **Đề dễ nhất (set_000971):** mảnh thuôn xếp thành 3 hàng cột đều, mảnh nhỏ lấp mép phải.
- **set_000709, nogls → angles-g0 (26 → 28 bộ):** nogls để mảnh nghiêng vài độ nên cột không khít và mép phải trống. Góc MBR dựng thẳng mảnh, xếp thành cột khít; dùng vải tăng từ 78,7 % lên 84,8 %.

Thêm: [kaggle_1000_angles_xep.png](kaggle_kq/kaggle_1000_angles_xep.png) (set_000884, +3 bộ).

---

## H. Tổng hợp mọi mối liên hệ đã tìm

| # | Mối liên hệ | Độ mạnh | Mục |
|---|---|---|---|
| 1 | Mảnh lồi → đề chặt hơn | rõ (ρ +0,52) | B2 |
| 2 | Mảnh to / nhiều đỉnh lõm → đề lỏng hơn | rõ (−0,48 / −0,49) | B2 |
| 3 | Nhiều mảnh nhỏ cạnh thẳng → lấp khe, chặt hơn | rõ (+0,37) | B2 |
| 4 | Độ lồi và cỡ mảnh cộng dồn: 83 % so với 74 % | rõ | B3 |
| 5 | Khuôn 74/75 đỉnh (to, lõm, nghiêng 6°) → đề kém 1,8–2,8 điểm | rõ, do hình dạng | B4 |
| 6 | Số loại mảnh, mức lặp lại, dư theo khổ vải → không ảnh hưởng | không | B2 |
| 7 | n / cận bị méo do phần lẻ của cận | rõ (+0,30) | B1 |
| 8 | Đề khó với mọi phiên bản như nhau | rõ (ρ 0,79) | B5 |
| 9 | Tổng số đỉnh → lượt đầu chậm | rất rõ (+0,85) | D1 |
| 10 | Lượt đầu chậm → giai đoạn tìm kiếm thêm ít hơn (6,2 → 4,4 % cận) | rõ, đúng cả khi so đề cùng cận | D1 |
| 11 | Mảnh lệch nhẹ → góc MBR lợi nhiều (+0,40 so với +0,12) | rõ | C3 |
| 12 | Góc MBR lợi ↔ GLS hại | rõ (ρ −0,61) | C4 |
| 13 | Cận lớn → mọi cải tiến lợi nhiều hơn (v1 → angles-g0: +0,39 → +1,02) | rõ | C3 |
| 14 | Cận lớn → dễ vượt 100 s | rõ (30,8 so với 22,1) | D2 |
| 15 | n̂ sai nhiều nhất đúng ở đề MBR lợi | rõ (−0,82 so với −0,30) | E1 |
| 16 | Thêm thời gian 105 → 300 s: +0,15 rồi dừng | | D2 |
| 17 | Cloud và Kaggle khác mức nhưng cùng Δ | rõ | D3 |

---

## I. Gợi ý cho team (chưa làm gì, để team chọn)

1. **Huấn luyện lại n̂** bằng kết quả bản mới (E1). Rẻ, sửa đúng chỗ đang sai. Cần đo trên val100.
2. **Trong A2, ưu tiên M6** (góc riêng cho từng loại mảnh, C3). Có thể thêm đặc trưng của loại mảnh vào mô hình: góc lệch, độ lồi, khuôn. Các đặc trưng này đã có trong `eda/data/pieces.csv.gz`.
3. **Tăng tốc ở đề nhiều đỉnh** (D1): thời gian tiết kiệm được chuyển thẳng thành bộ ở giai đoạn tìm kiếm.
4. **Bỏ ý "ML chọn cấu hình cho từng đề"** (E2).
5. **Kiểm tra hạn giờ trong `_bl_scan`**, thử trên đề cận ≥ 30 (D2).
6. **Hỏi BTC** cách cộng điểm WA (F).

## Giới hạn

- **Một số cặp so sánh khác nhau nhiều hơn một chỗ:**
  - angles-g0 có `--ml-oof`, còn nogls không có. ML chỉ +0,03 bộ/đề trên 40 đề, trong nhiễu.
  - angles-g0 và pf_g0 khác nhau 3 cấu hình trong danh mục.
- **Liên hệ không phải nhân quả.** Các đặc điểm đi cùng nhau: đề lồi thường cũng ít lệch. Mỗi nhóm trong hình có 200 đề; vạch dọc là khoảng tin cậy 95 %.
- **"Bộ khuôn"** là suy ra từ chữ ký hình học (số đỉnh, độ dài cạnh chuẩn hoá), chưa so khớp từng đa giác.
- **Thời gian lượt đầu** đo trên cloud, không phải trên Kaggle.

---

## Phụ lục: bảng số chi tiết

### P1. Bộ đề (1000 đề)

| Đại lượng | Nhỏ nhất | P25 | Trung vị | P75 | Lớn nhất |
|---|---|---|---|---|---|
| Số loại mảnh / đề | 6 | 9 | 12 | 14 | 16 |
| Số mảnh / bộ | 9 | 19 | 25 | 30 | 40 |
| Diện tích một bộ (m²) | 0,20 | 0,30 | 0,42 | 0,57 | 1,35 |
| Cận trên (bộ) | 6 | 15 | 21 | 29 | 43 |
| Tổng số đỉnh / đề | 141 | 355 | 458 | 562 | 959 |
| Tổng số đỉnh lõm / bộ | 158 | 414 | 533 | 708 | 1663 |
| Độ lồi trung bình | 0,81 | 0,88 | 0,89 | 0,90 | 0,95 |
| Tỉ lệ lấp hình chữ nhật bao (MBR) | 0,66 | 0,71 | 0,73 | 0,75 | 0,90 |
| Độ thuôn trung bình | 1,9 | 2,6 | 3,0 | 3,5 | 7,7 |
| Tỉ lệ diện tích loại mảnh lớn nhất | 12 % | 27 % | 33 % | 42 % | 87 % |
| Tỉ lệ diện tích lệch trục > 5° | 0 % | 26 % | 46 % | 63 % | 99 % |
| Diện tích mảnh trung vị (mm²) | 737 | 4 935 | 8 786 | 15 053 | 60 910 |
| Giây cho lượt đầu (cloud) | 1,6 | 5,5 | 7,4 | 9,7 | 19,0 |
| Dùng vải (angles-g0) | 63,5 % | | 78,1 % (trung bình) | | 88,6 % |
| Số bộ còn thiếu so với cận (angles-g0) | 1 | | 4,0 (trung bình) | | 9 |

val100 đại diện tốt cho cả bộ đề:

| | val100 | 1000 đề |
|---|---|---|
| Cận trung bình | 22,3 | 22,1 |
| n / cận (angles-g0) | 81,7 % | 81,5 % |

### P2. Các nhóm mảnh

| Nhóm | Số loại | % số loại | % diện tích | Diện tích trung vị | Độ lồi | Lấp hình bao theo trục / theo MBR | Lệch trục (trung bình theo diện tích) |
|---|---|---|---|---|---|---|---|
| ≤ 8 đỉnh | 3 139 | 27 % | 3 % | 937 mm² | 1,00 | 0,88 / 0,97 | 0,9° |
| 9–32 đỉnh | 2 203 | 19 % | 4 % | 3 004 mm² | 0,98 | 0,80 / 0,85 | 4,6° |
| > 32 đỉnh | 6 251 | 54 % | 93 % | 30 899 mm² | 0,87 | 0,70 / 0,73 | 4,6° |

Góc lệch trục theo diện tích:

| 0–0,5° | 0,5–2° | 2–5° | 5–10° | 10–20° | 20–45° |
|---|---|---|---|---|---|
| 8 % | 18 % | 29 % | 42 % | 3 % | 0 % |

### P3. Kaggle, 1000 đề × 105 s (mọi bản 0 lỗi verifier)

| Phiên bản | Bộ/đề | Σn / Σcận | Δ so với nogls (± khoảng tin cậy 95 %) | Hơn / kém | Đề chậm nhất | Số đề > 100 s |
|---|---|---|---|---|---|---|
| v1: BLF + cặp 180° + GLS | 17,53 | 79,2 % | −0,44 ± 0,06 | 51 / 381 | 106,7 s | 148 |
| v1 + lặp khối | 17,49 | 79,0 % | −0,48 ± 0,07 | 41 / 410 | 108,3 s | 312 |
| cloud-wip (v2: BLF 60 % + GLS 40 %) | 17,83 | 80,5 % | −0,14 ± 0,03 | 26 / 162 | 106,7 s | 5 |
| cloud-wip + LightGBM | 17,84 | 80,5 % | −0,13 ± 0,03 | 25 / 154 | 102,9 s | 2 |
| lặp khối (tile03) | 17,81 | 80,4 % | −0,15 ± 0,03 | 18 / 171 | 100,5 s | 1 |
| không ghép cặp 180° | 17,60 | 79,5 % | −0,37 ± 0,04 | 42 / 383 | 99,3 s | 0 |
| bước quét 4 mm | 17,37 | 78,4 % | −0,60 ± 0,05 | 23 / 521 | 105,4 s | 96 |
| **nogls (mốc)** | **17,97** | **81,1 %** | — | — | 98,9 s | 0 |
| danh mục + GLS | 17,88 | 80,7 % | −0,09 ± 0,03 | 33 / 123 | 101,0 s | 1 |
| danh mục, không GLS (pf_g0) | 17,96 | 81,1 % | −0,01 ± 0,03 | 67 / 79 | 101,6 s | 10 |
| danh mục góc MBR + GLS (angles-run) | 17,89 | 80,8 % | −0,07 ± 0,03 | 58 / 134 | 101,0 s | 4 |
| **danh mục góc MBR, không GLS (angles-g0)** | **18,16** | **82,0 %** | **+0,19 ± 0,03** | **215 / 40** | 102,2 s | 10 |

So từng cặp phiên bản:

![So từng cặp phiên bản](eda/eda_06_cap_phien_ban.png)

- Các bản chung nền v2 ra cùng số bộ ở 90–96 % số đề.
- angles-g0 chỉ trùng nogls ở 74 % số đề.

Chọn cấu hình tốt nhất cho từng đề (mức tối đa nếu luôn chọn đúng):

| Cách chọn | Bộ/đề | So với angles-g0 |
|---|---|---|
| Chỉ angles-g0 | 18,16 | — |
| Tốt nhất của 2 bản (nogls + angles-g0) | 18,20 | +0,04 |
| Tốt nhất của 3 bản | 18,22 | +0,06 |
| Tốt nhất của 12 bản | 18,24 | +0,09 |

### P4. val100 trên cloud (`--ml-oof`)

| Lượt | Bộ/đề | Σn / Σcận | Δ so với R1 (bộ/100 đề) | Hơn / kém | Đề chậm nhất |
|---|---|---|---|---|---|
| R1: nogls (mốc) | 18,24 | 81,7 % | — | — | 95,8 s |
| B0: nogls chạy lại ở phiên khác | 18,24 | 81,7 % | 0 | 0 / 0 | 96,0 s |
| R2: một cấu hình góc MBR, không GLS | **18,47** | **82,8 %** | **+23** | 28 / 6 | 96,3 s |
| R3: cloud-wip (BLF 60 % + GLS) | 18,18 | 81,5 % | −6 | 6 / 12 | 95,6 s |
| R4: góc MBR, BLF 60 % + GLS | 18,46 | 82,7 % | +22 | 26 / 6 | 95,8 s |
| B1: thử lại không lặp (`--retry moi`) | 18,35 | 82,2 % | +11 | 13 / 3 | 96,1 s |

Σn / Σcận dùng cùng cách tính với bảng Kaggle. TONG_QUAN ghi 81,2 % → 82,2 % cho R1 → R2, là trung bình tỉ lệ theo từng đề; hai cách cho cùng một Δ.

### P5. Lợi ích theo 5 nhóm tỉ lệ diện tích lệch > 5° (200 đề/nhóm, Δ bộ/đề)

| Nhóm | Góc MBR (angles-g0 − nogls) | Chỉ riêng góc MBR (angles-g0 − pf_g0) | GLS thêm vào MBR | Bật GLS (cloud-wip − nogls) | Ghép cặp |
|---|---|---|---|---|---|
| 0–20 % | +0,40 | +0,38 | −0,42 | −0,14 | +0,34 |
| 20–39 % | +0,22 | +0,27 | −0,29 | −0,14 | +0,25 |
| 39–52 % | +0,13 | +0,19 | −0,25 | −0,19 | +0,22 |
| 52–67 % | +0,09 | +0,09 | −0,21 | −0,15 | +0,13 |
| 67–99 % | +0,12 | +0,07 | −0,15 | −0,08 | +0,21 |

### P6. Vải thừa theo nhóm cận (m²/đề)

| Nhóm cận | Phần lẻ của cận (không tránh được) | Khoảng tới cận: nogls | Khoảng tới cận: angles-g0 | Số bộ còn thiếu (angles-g0) |
|---|---|---|---|---|
| 6–14 | 0,52 | 1,75 | 1,70 | 2,3 |
| 15–18 | 0,39 | 1,73 | 1,66 | 3,2 |
| 19–23 | 0,33 | 1,68 | 1,60 | 3,8 |
| 24–31 | 0,31 | 1,65 | 1,58 | 4,9 |
| 32–43 | 0,29 | 1,52 | 1,44 | 6,0 |

Tổng WA trên 1000 đề: nogls 2039 m², angles-g0 1969 m² (−3,4 %).

### P7. ML

| Mô hình n̂ (LightGBM, ngoài fold), so với | Sai số trung bình | Lệch (n̂ − n) | Đúng ±1 bộ |
|---|---|---|---|
| v1 (nhãn học) | 0,49 | +0,09 | 89 % |
| cloud-wip | 0,48 | −0,21 | 87 % |
| nogls | 0,53 | −0,35 | 85 % |
| angles-g0 | 0,65 | −0,54 | 77 % |

| Mô hình phân tích (scikit-learn, 5 fold, 19 đặc trưng hình học) | Kết quả |
|---|---|
| Dự đoán dùng vải | R² 0,54 (cây tăng cường), 0,58 (tuyến tính) |
| Dự đoán n / cận | R² 0,49 |
| Dự đoán đề được lợi từ MBR | AUC 0,64 |

Ma trận tương quan đầy đủ giữa các đặc trưng:

![Ma trận tương quan](eda/eda_04_tuong_quan.png)

## Tái lập

Script nằm ở `eda/scripts/`. Chúng đang trỏ vào thư mục tạm `/private/tmp/claude-501/s/309769838334/scratchpad/eda`; đổi biến `S`, `E`, `OUT` nếu chạy chỗ khác.

| Script | Việc |
|---|---|
| `build_data.py` | Gom đề và kết quả |
| `rel.py` | Tính đặc trưng mới |
| `ml_eval.py` | Mô hình n̂ ngoài fold |
| `ml2.py` | Mô hình độ khó |
| `plots.py` | Hình 1–14 |
| `plots2.py` | Hình 15–22 |

Dữ liệu gộp: `eda/data/master.csv` (1 dòng/đề, kèm kết quả mọi phiên bản) và `eda/data/pieces.csv.gz` (1 dòng/loại mảnh).

Sơ đồ ở mục G chạy lại solver ở máy:
- angles-g0: `--portfolio on --gls-share 0 --ml-oof`, nhánh `cloud-angles`;
- nogls: `--portfolio off --no-gls`, nhánh `cloud-val`.
