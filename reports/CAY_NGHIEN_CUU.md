# Cây nghiên cứu: số liệu gom từ mọi nhánh

Tệp này gom kết quả đo của **48 nhánh** trên GitHub (chụp lúc 11:30 UTC ngày 25/12/2026, thêm `claude/ca-tam` lúc 01:40 UTC ngày 26/12) để người hoặc AI mới vào đọc một chỗ là đủ.
Số lấy từ báo cáo, CSV và commit của từng nhánh, **không đo lại**. Phần duy nhất đo mới là mục 5.

Ba ảnh vẽ từ chính nội dung tệp này: `uv run --with matplotlib python scripts/ve_cay.py`.

## 1. Đọc nhanh

- **Vòng loại, đúng hạn 2 phút** (đếm số bộ trên tấm 6000 × 1500, 1.000 đề): từ 17,53 lên **19,357 bộ/đề**, độ phủ **83,6%**. Bản tốt nhất ở nhánh `cai-tien-main`; `main` đo trên cùng loại máy là 19,026, độ phủ 82,1%.
- **Vòng loại, nếu cho 5 phút**: nhánh `claude/ca-tam` (26/12) được **19,563 bộ/đề**, độ phủ **84,5%**. Chạy 290 giây mỗi đề nên **không dùng để nộp theo luật 2 phút** được.
- **Chung kết** (cho sẵn số bộ mỗi cỡ, tìm chiều dài ngắn nhất): quần BTC, 5 phút, 4 luồng được **84,7%** khi mỗi bộ một hướng và **81,8%** khi tất cả một hướng. Từng đơn ở mục 5.
- **Kế hoạch cắt cả đơn** (200 đơn giữ riêng, 5 phút): 1.684 xuống **993 lần cắt** (−41%), chi phí **−2,3%** so với cắt riêng từng cỡ.
- **Lõi mới nhất của đội nằm ở `gop-tat-ca`** (và `ml-ke-hoach` dựng trên nó). Nhánh `claude/admiring-ptolemy-usnm4e` thiếu 39 commit so với nhánh đó; phần riêng của nó là tệp này và các script đo máy (`scripts/do_luong.py`, `scripts/vast/`).
- Ba thứ ăn điểm nhiều nhất: **xếp theo hàng**, **bảng NFP** và **ghép cặp, lặp khối**. AI chỉ có lợi rõ ở một chỗ: đoán chiều dài để chọn kế hoạch cắt.

![Tổng hợp bài gốc và bài mở rộng](../results/fig/tong_hop_goc_mo_rong.png)

## 2. Các thước đo, đừng so chéo

| Thước đo | Nghĩa | Dùng ở |
|---|---|---|
| bộ/đề | Số bộ trọn xếp được trên một tấm cố định | Vòng loại |
| điểm | Chênh lệch **điểm phần trăm** độ phủ (81 lên 82 là +1 điểm) | Chung kết, một bản vẽ |
| % dài | Chiều dài sơ đồ thay đổi bao nhiêu phần trăm; âm là tốt | Chung kết, MR2 |
| % chi phí | Mét vải + 8,33 m cho mỗi lần cắt; âm là tốt | Kế hoạch cắt |

- Dấu ± phần lớn là **sai số chuẩn**: chênh lệch dưới 2 lần số này thì coi như chưa chắc.
- Khác máy, khác số giây, khác tập đơn thì không trừ thẳng hai con số cho nhau. Chỉ các phép so cặp trong cùng một dòng là so được.
- `mot_chieu` = tất cả 1 hướng; `moi_bo` = 1 bộ 1 hướng; `manh_180` = từng mảnh 0/180; `tu_do` = xoay tự do.

Ký hiệu: ✅ giữ · ❌ bỏ vì kém hoặc không lợi · ➖ hòa, tắt mặc định · 🟡 còn mở.

## 3. Cây nghiên cứu

![Cây vòng loại](../results/fig/cay_vong_loai.png)

![Cây chung kết](../results/fig/cay_chung_ket.png)

### Vòng loại

#### Thuật toán Python
- ✅ Ghép cặp 180° + GLS sau BLF · 17,85 → 18,50 bộ/đề (20 đề) · `cloud-wip`
- ✅ Góc hình bao nhỏ nhất (MBR), tắt GLS · +0,19 ±0,04 bộ/đề · `cloud-angles`
- ✅ Thử lại không lặp trạng thái · +0,055 ±0,022 bộ/đề; trước đó 59% giờ chạy là lặp · `cloud-retry`
- ✅ Đổi tập góc theo từng loại mảnh (M6) · +0,086 ±0,018 bộ/đề · `cloud-retry-ai`
- ✅ Khóa góc nghiêng ≤ 8° + GLS 25 s · 18,250 bộ/đề, đúng ràng buộc xưởng · `m6-8do`
- ✅ Dàn 8 cấu hình BLF · 22,48 → 22,73 bộ/đề (40 đề) · `cloud-portfolio`
- ❌ Thêm góc lẻ cạnh 0/90 · 22,45 so với 22,68 bộ/đề (40 đề) · `cloud-angles`
- ❌ Chạy lâu gấp 6 lần · +0,15 bộ/đề, bão hòa từ 300 s · `cloud-ceiling`

#### AI cho vòng loại
- ➖ LightGBM đoán số bộ · bớt lượt hỏng 3,30 → 2,25 nhưng số bộ như nhau · `cloud-lgbm`
- ❌ AI chọn nước thử lại · −6 bộ/100 đề so với luật đơn giản · `cloud-retry-ai`
- ❌ AI chọn lúc chuyển BLF sang GLS · +0,013 ±0,015 bộ/đề, dưới ngưỡng 0,03 · `da-luong`
- ✅ LightGBM gợi ý góc xoay trong lõi C++ · +0,26 ±0,18 điểm, chưa chắc · `mihu`
- ❌ AI trong bản Rust · −7,9% trên đề lạ · `claude/rust-solver-qthinh`

#### Song song và ghép hai lõi
- ✅ 3 tiến trình Python · +0,065 ±0,016 bộ/đề · `da-luong`
- ✅ 1 C++ + 1 Python · +0,213 ±0,031 bộ/đề · `ghep-cpp`
- ✅ 3 C++ + 1 Python · 18,743 bộ/đề · `ghep-cpp`
- ✅ Chia giờ và luồng thích nghi · 18,785 bộ/đề · `kich-ban-3`
- ✅ 8 luồng trên máy PC · 18,953 bộ/đề · `thang-mihu-8luong`

#### Lõi C++ lặp khối
- ✅ Lặp khối tuần hoàn · +0,75 ±0,10 điểm · `mihu`
- ✅ Ghép cặp khớp hõm · +1,13 ±0,29 điểm; cùng lặp khối +2,17 ±0,23 · `mihu`
- ✅ Tăng lên 24 cực khi đo độ chồng · +0,43 ±0,14 điểm · `mihu`
- ✅ SPOON: xếp thìa mảnh cong · 18.823 → 18.893 bộ, hơn 70 kém 3 trên 312 đề cong · `mihu`
- ✅ SPOON v2 + 8 luồng, thành bản `main` · 19,087 bộ/đề, 82,40% · `thang-spoon-v2-8luong`
- ❌ Bỏ căn góc, dùng hệ góc gốc · −1,86 ±0,19 điểm · `mihu`
- ❌ Trọng số phạt ×3 · −0,66 điểm · `mihu`
- ❌ Khối 3–4 mảnh · +0,03 / −0,08 điểm · `mihu`
- ❌ Pha tối ưu toàn cục cuối · 0/48 đề có lợi · `mihu`

#### Đưa lõi chung kết về đề vòng loại
- ✅ Dựng khối bằng lõi so-do + ép tấm · 19.026 → 19.320 bộ (+0,294 ±0,015) · `cai-tien-main`
- ✅ Nửa giờ cuối xếp thẳng cả tấm · 19.318 → 19.357 bộ (+0,039 ±0,011) · `cai-tien-main`
- 🟡 Dựng cả tấm theo làn dọc vải + nén LP, 290 giây · 19.357 → 19.563 bộ, gồm cả phần chạy lâu hơn 2,6 lần · `claude/ca-tam`
- ➖ Ép sát khối theo hình gốc · +0,025 ±0,019 bộ/đề · `cai-tien-main`

#### Solver viết riêng để đối chiếu
- ➖ C++20 V2.6 · 17.821 bộ (90 s, bản A1); bản V2.5 đạt 81,73% cận trên ở 30 đề · `feat/tuki-solver-v26`
- ➖ Rust + raster + lưới · 17.808 bộ (10 s) · `claude/rust-solver-qthinh`

#### Mở rộng 1: nhiều tấm vải
- ✅ Tách bộ qua nhiều tấm, 150 ca · 4.860 → 4.986 bộ, hơn 88 kém 3 · `mo-rong-1`
- ✅ Riêng 5 khúc tồn nhỏ · 503 → 576 bộ, độ phủ 59,6 → 70,2% · `mo-rong-1`

#### Mở rộng 2: cho N bộ, tìm L ngắn nhất
- ✅ Tinh chỉnh GLS và ngân sách giờ · −2,09 ±0,15% dài, hơn 71/74 · `mr2-improve`
- ✅ Thứ tự dao cắt · −81% quãng chạy không ở một đề mẫu · `mr2-tools`
- ❌ Ghép các khối nhỏ · tưởng −1,08%, đo công bằng thời gian lại là +0,19% dài · `mr2-tools`
- ❌ Khớp khối xoay 180°, nén trái · 0,02–0,15% dài và gần 0 · `mr2`

### Chung kết

#### Lõi so-do: tìm chỗ đặt
- ✅ Bảng NFP tính sẵn · nhanh 1,5 lần · `claude/admiring-ptolemy-usnm4e` 5b808c1
- ✅ Phạt chồng bằng căn bậc hai · moi_bo +0,86 ±0,31, mot_chieu +0,96 ±0,33 điểm · `claude/day-do-phu` 0792d55
- ✅ So hộp bao 8 mảnh một lệnh · thử nhanh 1,6 lần, mot_chieu +0,24 ±0,08 điểm · `claude/day-do-phu` cb37652
- ✅ tu_do luôn dùng NFP · +1,3 đến +1,6 điểm ở lượt 3–20 s · `claude/day-do-phu` 5ac79ac

#### Lõi so-do: xếp theo hàng
- ✅ Dựng theo hàng + luyện kim · moi_bo +1,02 ±0,27, mot_chieu +0,40 ±0,26 điểm · `claude/day-do-phu` 50eb660
- ✅ Cho mảnh vừa vào hàng (quần, 5 phút) · moi_bo +0,47 ±0,16, mot_chieu +0,40 ±0,14 điểm · `claude/admiring-ptolemy-usnm4e` 634fb79
- ✅ Khóa hướng thì luôn xếp hàng, mọi loại đồ · mot_chieu +0,28 ±0,13, moi_bo +0,20 ±0,11 điểm · `claude/day-do-phu` 17ed621
- ✅ Xếp hàng nhanh 1,5 lần (v17) · +0,51 ±0,12 điểm so với bản gộp trước · `claude/day-do-phu` a245d5f, 1dd899d
- ✅ Các luồng cùng ép một bản · mot_chieu +0,25 ±0,12, moi_bo +0,06 ±0,11 điểm · `claude/day-do-phu` be21f16
- ✅ tu_do thử dựng đứng mảnh lớn · lợi ở 31/87 đơn quần, có đơn +2,5 điểm · `claude/day-do-phu` f3ef655
- ✅ Đường chân trời lấy trung bình bậc 8 · tốt hơn 0,12 ±0,06% dài · `claude/day-do-phu` 7cf656c
- ❌ Luyện kim nhiều nhiệt độ song song · kém 0,1–0,3% dài · `claude/day-do-phu` 1f3823c
- ❌ Lồng mảnh kề nhau trong hàng (SA_KE) · −0,08 ±0,12 và −0,16 ±0,20 điểm · `claude/admiring-ptolemy-usnm4e` 5646327
- ❌ Dời mảnh, đổi đuôi hàng, tráo giữ chiều, di truyền · không lợi · `claude/day-do-phu` 1f3823c

#### Lõi so-do: chồng mảnh mỏng, mảnh nhỏ
- ✅ Chồng mảnh lưỡi liềm · mot_chieu +0,09 ±0,05, tu_do +0,19 ±0,07 điểm · `claude/day-do-phu` 5580c56
- ✅ Chèn mảnh nhỏ vào hốc trước · tu_do +0,33 ±0,10, mot_chieu +0,20 ±0,08 điểm (4 s) · `claude/day-do-phu` 4026d67
- ✅ Gom chồng + cài cặp mảnh có khấc, lõi tự chọn · bớt 0,31 ±0,14% vải (12 đơn) · `gop-tat-ca` 1675404, c38fb38
- ➖ Gom cạp, nẹp kiểu đơn giản (`--gom`) · moi_bo −0,10 ±0,14, mot_chieu +0,07 ±0,13 điểm · `claude/admiring-ptolemy-usnm4e` f8b1e20
- ❌ Đặt lại mảnh nhỏ quanh vết cắt · +0,02 ±0,07 và +0,04 ±0,08 điểm · `claude/day-do-phu` 51e9397
- ❌ Các luồng chèn chung mảnh nhỏ · kém 0,17 ±0,24% dài · `gop-tat-ca` ad5cc3c

#### Lõi so-do: ép chặt
- ✅ Ép từng đoạn có nén QP · moi_bo +0,24 ±0,11 điểm · `claude/admiring-ptolemy-usnm4e` 99e7385
- ➖ Nén khối có xoay nhẹ (`--nen`) · +0,025 ±0,044 bộ/đề · `claude/admiring-ptolemy-usnm4e` a3baa63
- ❌ AI dừng sớm lượt xếp khối · +0,10 điểm, trần chỉ +0,13, ngưỡng 0,3 · `claude/admiring-ptolemy-usnm4e` a97b12c
- ❌ Chạy lâu hơn · mỗi lần gấp đôi giờ chỉ thêm khoảng 0,25 điểm · `claude/day-do-phu` be64858

#### Luật xếp: cần BTC trả lời
- 🟡 Khe 0,5 mm thay cho 1 mm · +0,58 ±0,11 điểm, chỉ khi luật cho phép · `claude/admiring-ptolemy-usnm4e` 99e7385
- 🟡 Nghiêng canh sợi 1–3° · chưa hợp lệ ở chế độ khóa góc · `claude/admiring-ptolemy-usnm4e` d8850ed
- ❌ Mảnh khuất cho quay ngược chiều · −0,05 ±0,18 điểm · `claude/admiring-ptolemy-usnm4e` 99e7385

#### Kế hoạch cắt cả đơn
- ✅ Trộn cỡ bằng CP-SAT, 200 đơn giữ riêng · 1.684 → 993 lần cắt, chi phí −2,3% · `ghep-hai-ban`
- ✅ Ghép nhiều đơn nhỏ cùng vải · chi phí −16,5 ±0,7% (60 ca tự sinh) · `ghep-hai-ban`
- ✅ ML đoán chiều dài để lọc cách ghép cỡ · chi phí −0,54 ±0,09% (60 s), −0,36 ±0,07% (300 s) · `ml-ke-hoach`
- ✅ Tính theo kho cuộn vải · chi phí −3,36 ±0,17% (kho cuộn giả lập) · `claude/kho-cuon`
- ✅ Lõi 4026d67 cho kế hoạch cắt · khóa chiều −0,13 ±0,05%, tu_do −1,08 ±0,11% · `ghep-hai-ban`
- ❌ Kho NFP dùng lại giữa các lần gọi · chi phí +0,7 ±0,6% · `gop-tat-ca` 5122a3a
- ❌ Kế hoạch cắt riêng kỹ (KH_RIENG) · chi phí +0,31 ±0,09% · `ghep-hai-ban` 329ee59
- ❌ tu_do xếp 0/180 trước rồi mới xoay · kém 0,8% · `thu-loi-moi` 975a262

#### Công cụ giác riêng (giac_so_do)
- ✅ Đổi lõi wave6 sang so-do · một chiều +3,08 / +2,53, hai chiều +1,84 / +1,49 điểm (4 s / 15 s) · `claude/kho-cuon` d70174f
- ✅ Quy tắc sọc, vùng lỗi vải, xuất DXF/PLT/ISO · chức năng, không so điểm · `giac-so-do`
- ➖ `ghep-hai-ban` so với bản còn lõi wave6 · rẻ hơn 3,1 ±0,3% (60 s), 4,3 ±0,3% (300 s) · `so-hai-ban` f044455

#### So với bên ngoài
- ✅ Hơn sparrow ở 120 s · một chiều +3,7, từng mảnh 0/180 +0,6 điểm · `claude/day-do-phu` 1dd899d
- 🟡 Thua sparrow chạy 20 phút trên ESICUP · còn cách 0,40–4,03 điểm (lõi wave6, khoảng 4 s) · `giac-so-do` dbe6933
- ❌ Bản Gemini `finals-free-rot` · quần BTC kém 5,6 (một chiều) và 2,6 điểm (tự do) · `finals-free-rot`
- 🟡 Phần mềm BTC đang dùng · chưa có đơn nào chạy ở cả hai bên để so · chưa có

## 4. Cây nhánh

![Cây nhánh git](../results/fig/cay_nhanh.png)

Nhánh con thụt vào dưới nhánh mà nó chứa trọn hoặc tách ra gần nhất. Dấu ↳ là có gộp thêm từ nhánh khác.

- `cloud-wip` · sửa lỗi 0 điểm, bộ đo 40 đề: 22,38 → 22,60 · ✅
  - `cloud-ceiling` · đo trần theo thời gian: bão hòa từ 300 s · ✅
  - `cloud-lgbm` · AI đoán số bộ · ➖
    - `cloud-portfolio` · 8 cấu hình BLF: 22,48 → 22,73 (40 đề) · ✅
      - `cloud-angles` · góc MBR: 22,85 (40 đề) · ✅
      - `cloud-val` · tập val100, cờ tắt GLS · ✅
        - `cloud-retry` · thử lại không lặp · ✅
          - `phuong-an-moi` · thử web chấm: lỗi 180° phạt cả bài · ✅
          - `cloud-retry-ai` · M6; AI chọn nước đi thua luật · ➖
            - `kt-nhieu` · đo nhiễu máy Kaggle · ✅
            - `m6-8do` · khóa góc ≤ 8°: 18,250 · ✅
              - `da-luong` · nhiều tiến trình: 18,345 · ✅
                - `ghep-tiem-nang` · thử 7 C++ + 1 Python: 286/336 bộ (16 đề) · ➖
                - `ghep-cpp` · 3 C++ + 1 Python: 18,743 · ✅
                  - `ghep-dong-bo` · hai lõi báo số bộ cho nhau · ✅
                    - `kich-ban-3` · 18,785 · ✅
                      - `mo-rong-1` · nhiều tấm vải: +126 bộ/150 ca · ✅
                      - `thang-spoon-v2-8luong` · 19,087 · ✅
                      - `thang-mihu-8luong` · 18,953 · ✅
                        - `mr1-unified` · gộp nhiều tấm vào bản chính · ➖
                        - `web-thuat-toan` · web demo · ✅
                          - `main` · bản chốt vòng loại: 19,087 · ✅
                            - `cai-tien-main` · 19,357, cao nhất vòng loại · 🟡
                              - `claude/ca-tam` · dựng theo làn + nén LP: 19,563 (290 giây) · 🟡
                            - `finals-free-rot` · bản Gemini, kém 2,6–5,6 điểm · ❌
                            - `ke-hoach-cat` · lõi so-do + kế hoạch cắt đầu tiên · ✅
                              - `claude/day-do-phu` · ↳ lõi xếp hàng, ML đoán chiều dài · ✅
                              - `ke-hoach-cat-dxf` · đọc DXF, xuất PLT · ✅
                                - `claude/admiring-ptolemy-usnm4e` · ↳ khóa góc, NFP, QP · ✅
                                  - `gop-tat-ca` · ↳ gộp lõi mới nhất · 🟡
                                    - `ml-ke-hoach` · ↳ thêm ML: −0,54% chi phí · 🟡
                                - `thu-loi-moi` · thử lõi mới trong kế hoạch cắt · ✅
                                  - `ghep-hai-ban` · 993 lần cắt/200 đơn · ✅
                                    - `claude/kho-cuon` · kho cuộn thật, giac dùng lõi so-do · 🟡
- `mihu` · lõi C++ lặp khối: 18.893 bộ/1.000 đề · ✅
  - `tuki-mr1` · nhiều tấm vải trên lõi mihu · ➖
  - `mr2` · cho N bộ tìm L ngắn nhất · ✅
    - `mr2-defects` · vải có lỗi · ➖
    - `mr2-multisize` · nhiều cỡ, mỗi cỡ một khối · ➖
    - `mr2-tools` · dao cắt, so sparrow · ✅
      - `mr2-improve` · −2,09% dài · ✅
        - `giac-so-do` · công cụ giác, web, xuất máy cắt · 🟡
        - `du-lieu-train-don-hang` · 896 đơn Train-v1.1 · ✅
          - `so-hai-ban` · so hai công cụ trên 1.027 đơn · ✅
- `feat/tuki-solver-v26` · solver C++20 viết riêng: 17.821 bộ · ➖
- `claude/rust-solver-qthinh` · solver Rust: 17.808 bộ (10 s) · ➖
- `tong-quan` · tài liệu tổng quan tới 12/12 · ✅
- `claude/project-thread-xr6plv` · tài liệu cấu trúc repo · ✅

## 5. Số liệu theo từng loại đồ và từng đơn

### Bài gốc: 1.000 đề, chia theo số bộ của mỗi đề

Mọi bản chạy 4 luồng trên máy GitHub, 0 lỗi. Nhóm chia theo số bộ mà `main` xếp được. Số gốc: `results/bai_goc/tong_hop_1000_de.csv`,
tính từ CSV ở `results/cai_tien_main/` và `results/xep_ca_tam/` của nhánh `claude/ca-tam`. Mỗi ô là bộ/đề và độ phủ trung bình.

| Nhóm | Số đề | `main`, 110 giây | `cai-tien-main`, 110 giây | `claude/ca-tam`, 290 giây |
|---|---:|---:|---:|---:|
| 5–9 bộ | 91 | 7,93 · 78,4% | 8,16 · 80,6% | 8,24 · 81,3% |
| 10–14 bộ | 248 | 12,08 · 80,9% | 12,33 · 82,6% | 12,45 · 83,3% |
| 15–19 bộ | 246 | 16,89 · 82,3% | 17,22 · 83,9% | 17,39 · 84,7% |
| 20–29 bộ | 292 | 24,14 · 83,2% | 24,51 · 84,4% | 24,81 · 85,4% |
| Từ 30 bộ | 123 | 33,35 · 84,3% | 33,85 · 85,6% | 34,18 · 86,4% |
| **Tất cả** | **1.000** | **19,03 · 82,1%** | **19,36 · 83,6%** | **19,56 · 84,5%** |
| Riêng 200 đề giữ riêng | 200 | 19,19 · 82,2% | 19,53 · 83,8% | 19,70 · 84,5% |

### Quần BTC, một bản vẽ nhiều cỡ, 5 phút

<!-- CHUAN -->
Đủ **29/29 đơn**, đo ngày 25/12/2026 bằng lõi ở commit f8b1e20 của `claude/admiring-ptolemy-usnm4e`, 4 luồng, một hạt giống, trộn cỡ.
58/58 sơ đồ hợp lệ, kiểm hai lần (bộ kiểm của solver và Shapely), khe nhỏ nhất 1,00015 mm. Đây **chưa phải** lõi mới nhất của đội.
Số gốc: `results/so_do/chuan_300s_val.csv`.

- **1 bộ 1 hướng:** trung bình 84,7%, 25/29 đơn đạt từ 82% trở lên. Bốn đơn dưới 82%: 516 (81,98%), 323, 878, 713.
- **Tất cả 1 hướng:** trung bình 81,8%, 15/29 đơn đạt từ 82% trở lên.
- Khóa tất cả một hướng mất trung bình 2,9 ± 0,2 điểm so với mỗi bộ một hướng.

![Độ phủ từng đơn, 5 phút](../results/fig/so_do_chuan_300s.png)

![Sơ đồ của đơn cao nhất và thấp nhất](../results/fig/so_do_chuan_300s_xep.png)

| Đơn | Số bộ | Số mảnh | 1 bộ 1 hướng | Tất cả 1 hướng |
|---|---:|---:|---:|---:|
| đề 618 | 14 | 210 | 87,4% | 83,7% |
| đề 393 | 19 | 399 | 87,2% | 84,5% |
| đề 457 | 11 | 275 | 87,1% | 82,4% |
| đề 209 | 17 | 272 | 87,0% | 83,9% |
| đề 857 | 21 | 273 | 86,8% | 81,6% |
| đề 297 | 7 | 238 | 86,7% | 84,6% |
| đề 769 | 17 | 391 | 86,5% | 85,8% |
| đề 823 | 12 | 312 | 86,3% | 84,4% |
| đề 965 | 7 | 224 | 85,9% | 82,6% |
| đề 594 | 14 | 224 | 85,5% | 81,0% |
| đề 160 | 12 | 384 | 85,4% | 84,3% |
| đề 668 | 12 | 276 | 85,3% | 82,5% |
| đề 242 | 18 | 324 | 85,2% | 82,0% |
| đề 563 | 10 | 400 | 85,1% | 82,2% |
| đề 332 | 16 | 400 | 85,0% | 82,2% |
| đề 045 | 11 | 242 | 84,8% | 82,9% |
| đề 735 | 22 | 396 | 84,8% | 79,5% |
| đề 138 | 23 | 345 | 84,7% | 81,9% |
| đề 022 | 11 | 297 | 84,3% | 81,0% |
| đề 111 | 7 | 231 | 84,2% | 80,6% |
| đề 416 | 15 | 360 | 83,9% | 81,4% |
| đề 930 | 5 | 185 | 83,8% | 82,4% |
| đề 261 | 21 | 315 | 83,5% | 79,0% |
| đề 069 | 9 | 180 | 83,5% | 79,6% |
| đề 436 | 8 | 304 | 82,1% | 80,1% |
| đề 516 | 7 | 273 | 82,0% | 79,2% |
| đề 323 | 12 | 396 | 81,5% | 80,3% |
| đề 878 | 10 | 370 | 81,2% | 79,2% |
| đề 713 | 22 | 396 | 80,5% | 77,4% |
| **Trung bình** | | | **84,7%** | **81,8%** |

### Lõi mới nhất, 10 phút, máy 4 luồng và máy 16 nhân (4 đơn quần BTC)

Đo ngày 25/12/2026. Lõi mới là 96e7f9a của `gop-tat-ca`; lõi cũ là f8b1e20, lấy lại từ bảng trên. Máy 16 nhân là Ryzen 9 9950X3D thuê trên Vast.ai (30 luồng).
4 đơn lấy cách đều trong 29 đơn, chốt trước khi có kết quả, một hạt giống. 16/16 bản vẽ của lõi mới hợp lệ, kiểm bằng bộ kiểm của solver và Shapely.

| Chế độ | Đơn | Số bộ | Số mảnh | Lõi cũ, 5 phút, 4 luồng | Lõi mới, 10 phút, 4 luồng | Lõi mới, 10 phút, 16 nhân | 16 nhân so với 4 luồng |
|---|---|---:|---:|---:|---:|---:|---:|
| 1 bộ 1 hướng | đề 111 | 7 | 231 | 84,19% | 84,45% | 85,36% | +0,90 |
| 1 bộ 1 hướng | đề 323 | 12 | 396 | 81,48% | 85,91% | 86,45% | +0,54 |
| 1 bộ 1 hướng | đề 563 | 10 | 400 | 85,08% | 85,15% | 86,36% | +1,21 |
| 1 bộ 1 hướng | đề 823 | 12 | 312 | 86,29% | 87,32% | 88,08% | +0,76 |
| **1 bộ 1 hướng** | **trung bình** | | | **84,26%** | **85,71%** | **86,56%** | **+0,85** |
| Tất cả 1 hướng | đề 111 | 7 | 231 | 80,58% | 81,07% | 81,08% | +0,01 |
| Tất cả 1 hướng | đề 323 | 12 | 396 | 80,28% | 83,20% | 83,48% | +0,28 |
| Tất cả 1 hướng | đề 563 | 10 | 400 | 82,23% | 82,81% | 83,01% | +0,20 |
| Tất cả 1 hướng | đề 823 | 12 | 312 | 84,35% | 84,71% | 85,06% | +0,35 |
| **Tất cả 1 hướng** | **trung bình** | | | **81,86%** | **82,95%** | **83,16%** | **+0,21** |

- Máy 16 nhân thử nhanh gấp khoảng 11 lần máy 4 luồng (86 so với 7,8 triệu lần thử/giây), đổi ra **+0,85 ± 0,14 điểm** (1 bộ 1 hướng) và **+0,21 ± 0,07 điểm** (tất cả 1 hướng).
- Lõi mới cao hơn lõi cũ trên cùng 4 luồng +1,45 ± 1,01 và +1,09 ± 0,61 điểm, gồm cả phần chạy 10 phút thay vì 5 phút. Phần lớn đến từ đề 323, nên **chưa chắc** cho cả 29 đơn.
- Đề 111 (1 bộ 1 hướng) chạy hai lần trên máy 16 nhân ra 85,06% và 85,36%: chênh cỡ 0,3 điểm ở từng đơn là do ngẫu nhiên.
- Chưa đo máy 32 nhân.

![Lõi mới và máy 16 nhân](../results/fig/vast_16_nhan.png)

![Sơ đồ xếp thật của đề 323 và đề 111](../results/fig/vast_16_nhan_xep.png)

### Kế hoạch cắt, 200 đơn giữ riêng theo cơ cấu sản phẩm, 5 phút

Nguồn: `ghep-hai-ban`. Độ phủ tính trên toàn bộ vải của đơn.

| Nhóm | Số đơn | Độ phủ |
|---|---:|---:|
| Denim | 54 | 84,8% |
| Dệt kim | 90 | 84,3% |
| Dệt thoi | 46 | 85,3% |
| Đơn khó | 10 | 83,8% |
| Theo hướng: 1 bộ 1 hướng | 135 | 85,6% |
| Theo hướng: tất cả 1 hướng | 65 | 82,6% |

### Quần BTC khi đổi mức khóa hướng (12 đề, 38 giây, 1 luồng)

Nguồn: `claude/admiring-ptolemy-usnm4e` b393b08. Đây là lõi cũ và chạy ngắn, chỉ dùng để thấy **khóa hướng tốn bao nhiêu**.

| Tất cả 1 hướng | 1 bộ 1 hướng | Từng mảnh 0/180 | Xoay tự do |
|---:|---:|---:|---:|
| 77,4% | 81,1% | 81,6% | 84,3% |

## 6. Mốc vòng loại

![Mốc vòng loại](../results/fig/tien_hoa_vong_loai.png)

Cùng 1.000 đề nhưng khác máy và số luồng, nên khoảng cách giữa hai mốc gồm cả phần do máy mạnh hơn.

| Ngày | Bản | bộ/đề | Máy |
|---|---|---:|---|
| 10/12 | v1: BLF + cặp 180° + GLS | 17,53 | Kaggle, 1 luồng |
| 11/12 | Góc MBR, tắt GLS | 18,16 | Kaggle, 1 luồng |
| 12/12 | Khóa ≤ 8° + M6 + GLS | 18,25 | Kaggle, 1 luồng |
| 15/12 | 1 C++ + 1 Python | 18,53 | Kaggle, 2 luồng |
| 16/12 | 3 C++ + 1 Python | 18,74 | Kaggle, 4 luồng |
| 17/12 | thang-mihu-8luong | 18,95 | PC, 8 luồng |
| 19/12 | main (SPOON v2) | 19,09 | PC, 8 luồng |
| 25/12 | cai-tien-main | 19,36 | GitHub, 4 luồng |
| 26/12 | ca-tam (290 giây) | 19,56 | GitHub, 4 luồng |

`main` chạy trên máy GitHub 4 luồng được 19,03, nên phần tiến bộ thật của `cai-tien-main` là khoảng **+0,33 bộ/đề**.
Mốc 26/12 chạy 290 giây mỗi đề, các mốc trước chạy 105–115 giây, nên không so thẳng.

## 7. Rút ra gì, để khỏi thử lại

1. **Cách xếp quan trọng hơn thời gian.** Gấp 6 lần giờ chỉ thêm 0,15 bộ/đề (Python); gấp đôi giờ chỉ thêm khoảng 0,25 điểm (so-do). Đổi cách dựng thì được 0,4–1 điểm.
2. **AI hay thua luật đơn giản khi bài toán đã có luật tốt.** Năm trong sáu lần thử ở lõi xếp hòa hoặc thua, lần còn lại lợi chưa rõ. AI lợi rõ khi thay được phép tính đắt (xếp thử để biết chiều dài).
3. **Mức lợi nhỏ đo một lần thường biến mất.** Tăng tỉ lệ đổi cả đoạn khi luyện kim: ngắn hơn 0,214 ±0,077% lần đầu, −0,006 ±0,122% khi đo lại bằng hạt giống khác (đo ở nhánh `claude/admiring-ptolemy-usnm4e`, chưa commit). Ghép khối MR2: −1,08% thành +0,19% khi cho hai bên cùng số giây.
4. **Quần và đồ khác cần cách khác nhau.** Cho mảnh vừa vào hàng lợi 0,4 điểm trên quần BTC nhưng hại 0,3–0,5 điểm trên váy và jeans mô phỏng.
5. **Khóa hướng là chi phí lớn nhất.** Từ tự do xuống tất cả 1 hướng mất khoảng 7 điểm (bảng cuối mục 5), lớn hơn bất kỳ cải tiến đơn lẻ nào trong cây.

### Số cũ đã được đính chính

| Từng ghi | Số đúng | Nguồn |
|---|---|---|
| Kế hoạch cắt giảm từ 2.077 lần cắt | Mốc công bằng là 1.684 lần | `ghep-hai-ban` dfea4ae |
| 12 đơn doanh nghiệp tiết kiệm 245,5 m / 15,29 triệu đồng | 122,8 m / 7,14 triệu (số cũ cộng lặp 4 chế độ) | `giac-so-do` dbe6933 |
| Ghép khối MR2 ngắn hơn 1,08% | Dài hơn 0,19% khi cùng số giây | `mr2-tools` |

## 8. Còn mở

**Việc kỹ thuật**
- Gộp `gop-tat-ca` vào `claude/admiring-ptolemy-usnm4e` rồi đo lại 29 đơn ở mục 5. Mới có số của lõi mới trên 4/29 đơn (mục 5), chạy 10 phút.
- `ml-ke-hoach` và `claude/kho-cuon` chưa gộp với nhau: thiếu của nhau 48 và 30 commit.
- `cai-tien-main` hơn `main` nhưng tới 01:40 UTC ngày 26/12 `main` trên GitHub vẫn ở commit 19/12. Chưa có số 1.000 đề của `claude/ca-tam` ở đúng hạn 2 phút.

**Cần hỏi BTC**
- Mức 82–83% có áp cho "tất cả 1 hướng" không?
- `maxN` là số lớp vải hay số bản vẽ? Một lần cắt tốn bao nhiêu tiền?
- Có cho nghiêng 1–3° so với canh sợi không? Khe có buộc 1 mm không?
- Cho một đơn đã chạy bằng phần mềm của họ để so trực tiếp.

## 9. Giới hạn của tệp này

- Số do từng nhánh tự báo. Mình đọc báo cáo và commit, không chạy lại 48 nhánh.
- Nhiều bộ đơn (váy, áo, đơn cỡ xưởng, kho cuộn) là **tự sinh**, không phải đơn thật của doanh nghiệp.
- Ngoài `claude/ca-tam`, nhánh nào có commit sau 11:30 UTC ngày 25/12 thì chưa được tính.
