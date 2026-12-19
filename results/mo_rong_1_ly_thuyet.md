# Mở rộng 1 (MR1): Xếp nhiều tấm vải, cùng một bộ rập — Báo cáo Lý thuyết (Mức 1)

> **Nhánh phát triển:** `mo-rong-1` (tách từ `thang-mihu-8luong`, không làm thay đổi hành vi mặc định của bản nộp 1 tấm).  
> **Ngày hoàn thiện:** 17/12/2026 | **Kế thừa đặc tả:** `mo-rong-1-nhieu-tam.md` | **Biên kiểm định hình học:** `gap = 1,0005 mm` (bọc ngoài `src/verifier.py`, không sửa lõi verifier gốc).

---

## 1. Phát biểu bài toán

### 1.1 Đầu vào
Cho một bộ rập gồm $M$ loại mảnh $P_1, \dots, P_M$, mỗi loại $t \in \{1, \dots, M\}$ cần $q_t \in \mathbb{Z}_{\ge 1}$ mảnh trong một bộ hoàn chỉnh (diện tích 1 bộ là $A_{\text{bộ}} = \sum_{t=1}^M q_t \cdot \text{Area}(P_t)$), và danh sách $K$ tấm vải hình chữ nhật có kích thước (có thể khác nhau):
$$\mathcal{S} = \{(L_k, W_k)\}_{k=1}^K, \qquad L_k > 0,\; W_k > 0.$$

Cờ chế độ:
- `split_sets` $\in \{\text{true}, \text{false}\}$ (mặc định `true`): cho phép hay cấm một bộ rập có các mảnh nằm rải rác trên nhiều tấm vải khác nhau.
- `target_sets` $= D \in \mathbb{Z}_{\ge 1}$ (tùy chọn — chế độ đơn hàng Q3): thay vì tối đa hóa $n$ không giới hạn, cần xếp đủ $D$ bộ (hoặc nhiều nhất có thể nếu kho không đủ chỗ) với tổng diện tích tấm sử dụng nhỏ nhất để trả tấm nguyên về kho.

### 1.2 Ràng buộc hình học
Mọi ràng buộc của đề gốc được áp dụng **độc lập trong từng tấm $k \in \{1, \dots, K\}$**:
1. Mọi mảnh đặt trên tấm $k$ nằm trọn trong $[0, L_k] \times [0, W_k]$ (được phép chạm mép).
2. Mọi cặp mảnh phân biệt cùng nằm trên tấm $k$ có khoảng cách Euclid $\ge g = 1{,}0\text{ mm}$ (solver dùng biên an toàn nội bộ $g_{\text{safe}} = 1{,}0005\text{ mm}$). Hai mảnh nằm trên hai tấm khác nhau không cần ràng buộc khoảng cách.
3. Chỉ cho phép phép dời hình cứng trực tiếp (xoay góc $\theta \in [0, 2\pi)$ và tịnh tiến $(t_x, t_y)$, định thức $+1$), **không lật gương**, không biến dạng.
4. Khi áp dụng chuẩn xưởng may (`--goc-mbr duoi8`), chỉ xoay theo góc MBR đối với mảnh có độ lệch trục $\le 8^\circ$ (giữ nguyên tính nhất quán canh sợi với bản nộp chính).
5. Chỉ tính các bộ đầy đủ; mọi mảnh lẻ không ghép thành bộ hoàn chỉnh phải bị loại bỏ khỏi đầu ra.

### 1.3 Hàm mục tiêu (thứ tự từ điển)
- **Mục tiêu chính:** tối đa hóa tổng số bộ đầy đủ $n$ (tương đương tối thiểu hóa tổng phế liệu $\text{WA} = \sum_{k=1}^K L_k W_k - n \cdot A_{\text{bộ}}$).
- **Mục tiêu phụ** (khi $n$ bằng nhau, xét lần lượt):
  1. Tối thiểu hóa tổng diện tích các tấm phải sử dụng $A_{\text{dùng}} = \sum_{k:\, m_k > 0} L_k W_k$ (tấm không dùng giữ nguyên trả kho).
  2. Tối thiểu hóa số bộ bị tách liên tấm $n_{\text{tách}}$ (giảm sai lệch màu nhuộm và công gom mảnh giữa các bàn cắt).
  3. Tối thiểu hóa thời gian tính toán (dừng sớm ngay khi đạt cận trên đã chứng minh hoặc đạt mục tiêu đơn hàng $D$).

---

## 2. Đề xuất cho 3 quyết định `[TEAM CHỐT]` (Q1–Q3)

| Quyết định | Các lựa chọn | Đề xuất | Lý do kỹ thuật & thực tiễn |
| :--- | :--- | :--- | :--- |
| **Q1. Cho tách bộ giữa nhiều tấm?** | (a) Cấm tách<br>(b) Luôn cho tách<br>(c) Cờ `split_sets`, mặc định `true` | **(c) Cờ `split_sets`, mặc định `true`** | Hỗ trợ đầy đủ cả hai kịch bản xưởng may (cùng lô nhuộm thì tách để tận dụng tối đa khúc vải tồn; khác lô thì bật `split_sets: false`), đồng thời chế độ không tách làm mốc đo trực tiếp lợi ích $\Delta$ trên báo cáo và slide. |
| **Q2. Ngân sách thời gian** | (a) 2 phút cho cả đề<br>(b) 2 phút cho mỗi tấm | **(a) Tổng $\le 2$ phút (`105–108 s`) cho cả đề** | An toàn tuyệt đối nếu BTC giữ trần 120 s/test ở vòng chung kết. Thời gian được phân bổ động: Bước A chia theo diện tích tấm cho các **cỡ tấm duy nhất** (tấm giống cỡ chỉ giải 1 lần theo N3), còn Bước B + Bước D tự thích nghi tỉ trọng theo tỉ lệ khúc vải tồn. |
| **Q3. Chế độ đơn hàng $D$ bộ** | (a) Bỏ qua<br>(b) Hỗ trợ qua khóa tùy chọn `target_sets` | **(b) Hỗ trợ sẵn ở Mức 3 (`target_sets` / `--target-sets D`)** | Nối thẳng MR1 với bài toán "chọn tấm từ kho khúc tồn" và tạo vòng khép kín với MR2 (`MR2 cắt đơn hàng → sinh khúc tồn → MR1 tận dụng khúc tồn cho đơn sau`). Không ảnh hưởng mặc định khi `target_sets` bỏ trống. |

---

## 3. Các nhận xét & chứng minh lý thuyết (N1–N5 và Tính tối ưu Bước C)

Ký hiệu $c_{t,k} \in \mathbb{Z}_{\ge 0}$ là số mảnh loại $t$ đã đặt hợp lệ trên tấm $k$, và $C_t = \sum_{k=1}^K c_{t,k}$ là tổng số mảnh loại $t$ trên cả $K$ tấm.

### N1. Tính bất biến nhãn `set_id` và công thức đếm bộ
- **Phát biểu:** Ràng buộc hình học không phụ thuộc vào việc hai mảnh có cùng `set_id` hay không. Do đó, với một bố cục hợp lệ cho trước có số lượng mảnh $\{c_{t,k}\}$:
  - Khi **cho tách**: $n_{\text{tách}} = \min_{t=1..M} \left\lfloor \frac{C_t}{q_t} \right\rfloor$.
  - Khi **không tách**: $n_{\text{không}} = \sum_{k=1}^K n_k$, với $n_k = \min_{t=1..M} \left\lfloor \frac{c_{t,k}}{q_t} \right\rfloor$.
- **Chứng minh:**
  - *Chiều cần:* Để tạo được $n$ bộ hoàn chỉnh, tổng số mảnh loại $t$ phải thỏa $C_t \ge n \cdot q_t$ với mọi $t$, suy ra $n \le \min_t \lfloor C_t / q_t \rfloor$.
  - *Chiều đủ:* Với $n = \min_t \lfloor C_t / q_t \rfloor$, ta chọn tùy ý $n \cdot q_t$ mảnh loại $t$ rồi chia thành $n$ nhóm, mỗi nhóm $q_t$ mảnh và gắn nhãn `set_id` $= 1, \dots, n$; loại bỏ $C_t - n \cdot q_t$ mảnh thừa. Vì tập mảnh giữ lại là tập con của bố cục hợp lệ, mọi ràng buộc biên và khe $\ge g$ vẫn được bảo toàn.
  - Trường hợp không tách thu được bằng cách áp dụng cùng lập luận độc lập trên từng tấm $k$ rồi cộng tổng. $\blacksquare$

### N2. Đơn điệu giữa chế độ tách và không tách
- **Phát biểu:** Trên cùng một bố cục $\{c_{t,k}\}$, luôn có $n_{\text{tách}} \ge n_{\text{không}}$.
- **Chứng minh:** Với mọi tấm $k$ và mọi loại $t$, theo định nghĩa $n_k = \min_s \lfloor c_{s,k} / q_s \rfloor$, ta có $c_{t,k} \ge q_t n_k$. Cộng theo $k = 1, \dots, K$:
  $$C_t = \sum_{k=1}^K c_{t,k} \ge q_t \sum_{k=1}^K n_k \implies \left\lfloor \frac{C_t}{q_t} \right\rfloor \ge \sum_{k=1}^K n_k \quad (\forall t).$$
  Lấy $\min_t$ hai vế suy ra $n_{\text{tách}} \ge \sum_{k=1}^K n_k = n_{\text{không}}$. $\blacksquare$

### N3. Đối xứng $K$ tấm đồng nhất ở chế độ không tách
- **Phát biểu:** Nếu $K$ tấm có cùng kích thước $(L, W)$ và `split_sets = false`, thì lời giải tối ưu toàn cục là $K \cdot n^*(L, W)$ đạt được bằng cách giải 1 tấm duy nhất rồi sao chép bố cục sang $K - 1$ tấm còn lại.
- **Hệ quả cài đặt:** Bước A nhóm các tấm có cùng cặp kích thước chuẩn hóa $(\max(L_k, W_k), \min(L_k, W_k))$ và chỉ giải đúng 1 lần cho mỗi nhóm cỡ tấm duy nhất — tiết kiệm đến $K\times$ ngân sách CPU ở kịch bản S1.

### N4. Cận trên diện tích có tính khe cắt ($g = 1{,}0\text{ mm}$)
- **Phát biểu:** Đặt $r = g/2 = 0{,}5\text{ mm}$. Gọi $a_t^{\text{lb}}(r) \le |P_t \oplus B(0, r)|$ là chặn dưới chặt chẽ diện tích mảnh $P_t$ phình bán kính $r$ (tính bằng `piece_offset_area_lb` trong `src/bounds.py`, lấy $\max$ của bất đẳng thức Brunn–Minkowski và khai triển Bonferroni bậc 2 trên dải cạnh), và $A_{\text{bộ}}^{\text{lb}}(r) = \sum_{t=1}^M q_t a_t^{\text{lb}}(r)$. Với mỗi tấm $k$, diện tích tấm phình $r$ là hình chữ nhật bo tròn góc:
  $$S_k(r) = L_k W_k + 2r(L_k + W_k) + \pi r^2, \qquad x_k = \frac{S_k(r)}{A_{\text{bộ}}^{\text{lb}}(r)}.$$
  Khi đó:
  $$n_{\text{không}} \le \sum_{k=1}^K \lfloor x_k \rfloor, \qquad n_{\text{tách}} \le \left\lfloor \sum_{k=1}^K x_k \right\rfloor, \qquad \left\lfloor \sum_{k=1}^K x_k \right\rfloor - \sum_{k=1}^K \lfloor x_k \rfloor \le K - 1.$$
- **Chứng minh:** Trên mỗi tấm $k$, vì mọi cặp mảnh cách nhau $\ge g = 2r$, các hình phình $P_i \oplus B(0, r)$ đôi một không giao phần trong và cùng nằm trọn trong $[0, L_k]\times[0, W_k] \oplus B(0, r)$ có diện tích $S_k(r)$. Do đó:
  $$\sum_{t=1}^M c_{t,k} \cdot a_t^{\text{lb}}(r) \le S_k(r) \quad (\forall k).$$
  - *Không tách:* $c_{t,k} \ge n_k q_t \implies n_k A_{\text{bộ}}^{\text{lb}}(r) \le S_k(r) \implies n_k \le \lfloor x_k \rfloor$, cộng theo $k$ ra cận không tách.
  - *Cho tách:* Cộng bất đẳng thức trên theo $k=1..K$ và thay $C_t \ge n q_t$:
    $$n \cdot A_{\text{bộ}}^{\text{lb}}(r) \le \sum_{t=1}^M C_t a_t^{\text{lb}}(r) \le \sum_{k=1}^K S_k(r) \implies n \le \left\lfloor \sum_{k=1}^K x_k \right\rfloor.$$
  - *Độ lệch hai cận:* Vì $\{x_k\} = x_k - \lfloor x_k \rfloor \in [0, 1)$, ta có $\sum_{k=1}^K \{x_k\} < K$, suy ra phần nguyên $\left\lfloor \sum_k \{x_k\} \right\rfloor \le K - 1$. $\blacksquare$

### N5. Điều kiện khả thi theo loại mảnh, cận siết theo sức chứa riêng & Ví dụ tính tay
- **Mở rộng điều kiện vô nghiệm:** Gọi $\mathcal{K}_t \subseteq \{1, \dots, K\}$ là tập các tấm mà mảnh loại $t$ thỏa điều kiện cần để lọt được ($\text{min\_width}(P_t) \le \min(L_k, W_k)$ và đường kính $\text{diam}(P_t) \le \sqrt{L_k^2 + W_k^2}$).
  1. Nếu tồn tại $t$ sao cho $\mathcal{K}_t = \emptyset$ thì $n^* = 0$.
  2. Tấm $k$ không thuộc $\bigcup_t \mathcal{K}_t$ không thể chứa bất kỳ mảnh nào nên đặt $x_k = 0$.
  3. **Cận siết theo loại mảnh khan hiếm (cải tiến trong `src/ext/multi_bounds.py`):** Trên mỗi tấm $k \in \mathcal{K}_t$, số bản sao mảnh $t$ tối đa bị chặn bởi $\lfloor S_k(r) / a_t^{\text{lb}}(r) \rfloor$, do đó:
     $$n_{\text{tách}} \le \min\left(\left\lfloor \sum_{k=1}^K x_k \right\rfloor,\; \min_{t=1..M} \left\lfloor \frac{\sum_{k \in \mathcal{K}_t} \lfloor S_k(r) / a_t^{\text{lb}}(r) \rfloor}{q_t} \right\rfloor \right).$$
- **Ví dụ tính tay N5:** Bộ rập gồm mảnh $A$ ($600 \times 1000\text{ mm}$) và mảnh $B$ ($300 \times 1000\text{ mm}$), trên 2 tấm $S_1 = 1300 \times 1000\text{ mm}$ và khúc tồn $S_2 = 700 \times 1000\text{ mm}$:
  - **Không tách:** $S_1$ chứa $A + B$ ($600 + 1 + 300 = 901 \le 1300$) nhưng không chứa nổi 2 bộ ($2 \times 0{,}9 = 1{,}8\text{ m}^2 > 1{,}3\text{ m}^2$) $\Rightarrow n_1 = 1$. $S_2$ không chứa nổi $A + B$ ($901 > 700$, xoay $90^\circ$ thì cạnh $1000 > 700$) $\Rightarrow n_2 = 0$. **Tổng $n = 1$ bộ.**
  - **Cho tách:** $S_1$ chứa $A_1 + A_2$ ($600 + 1 + 600 = 1201 \le 1300$), $S_2$ chứa $B_1 + B_2$ ($300 + 1 + 300 = 601 \le 700$). **Tổng $n = 2$ bộ**, đạt đúng cận trên N4 $\lfloor (1{,}3 + 0{,}7) / 0{,}9 \rfloor = 2$.
  - **Bẫy cục bộ của Bước A + Bước B (lý do cần Bước D):** Nếu thu nhỏ $S_2$ xuống $590 \times 1000\text{ mm}$ và $B$ là $290 \times 1000\text{ mm}$, mảnh $A$ không lọt $S_2$. Bước A đặt $A + B$ trên $S_1$ (chỉ còn dư $409\text{ mm} < 600\text{ mm}$), khiến Bước B giữ nguyên mảnh cũ bị kẹt ở $n = 1$. Khi chạy **Bước D (xếp lại toàn cục theo độ khan hiếm loại mảnh)**, toàn bộ 2 mảnh $A$ được đặt trước vào $S_1$ ($1201 \le 1300$) và 2 mảnh $B$ vào $S_2$ ($581 \le 590$), phá bẫy đạt **$n = 2$ bộ**!

![Ví dụ tính tay N5 — Không tách 1 bộ vs Cho tách 2 bộ đạt cận trên](fig/mr1_n5_example.png)

### Bổ đề tối ưu cho Bước C (tối thiểu hóa số bộ bị tách)
- **Phát biểu:** Với tập số lượng mảnh đã đặt cố định $\{c_{t,k}\}$ đạt $n = \min_t \lfloor C_t / q_t \rfloor$, thuật toán Bước C (ghép trước $n_k = \min_t \lfloor c_{t,k}/q_t \rfloor$ bộ nằm trọn trên từng tấm $k$, sau đó mới ghép $n - \sum_k n_k$ bộ liên tấm từ phần mảnh dư) đạt **đúng giá trị nhỏ nhất về mặt toán học** cho số bộ bị tách $n_{\text{tách}}$.
- **Chứng minh:** Trong mọi phép gán `set_id` hợp lệ, gọi $u_k$ là số bộ nằm trọn hoàn toàn trên tấm $k$. Khi đó trên tấm $k$ phải có ít nhất $u_k q_t$ mảnh loại $t$ với mọi $t$, tức $u_k \le \min_t \lfloor c_{t,k} / q_t \rfloor = n_k$. Do đó tổng số bộ trọn tấm là $\sum_k u_k \le \sum_k n_k$, kéo theo $n_{\text{tách}} = n - \sum_k u_k \ge n - \sum_k n_k$. Bước C đạt dấu bằng. $\blacksquare$

---

## 4. Đặc tả định dạng JSON chuẩn (tương thích ngược 100% & liên thông MR2)

### 4.1 Đầu vào MR1
Nếu JSON **không có khóa `"sheets"`**, `solve.py` giữ nguyên 100% hành vi đề 1 tấm gốc. Nếu có `"sheets"`:

```json
{
  "sheets": [
    {"id": "S1", "L": 6000.0, "W": 1500.0},
    {"id": "S2", "L": 1800.0, "W": 1500.0}
  ],
  "split_sets": true,
  "target_sets": null,
  "pieces": [
    {"id": "P1", "quantity": 2, "vertices": [[0, 0], [400, 0], [400, 200], [0, 200]]}
  ]
}
```
*(Ghi chú: khóa `"target_sets"` là tùy chọn; khi là số nguyên dương $D$, solver kích hoạt chế độ đơn hàng Q3 ưu tiên chọn tập con tấm có tổng diện tích nhỏ nhất đủ $D$ bộ. Các khúc tồn `leftover` từ báo cáo MR2 được chuyển thẳng sang `"sheets"` bằng `scripts/ext/mr2_to_mr1.py`.)*

### 4.2 Đầu ra MR1
Giống hệt đề gốc, mỗi phần tử trong `"placements"` bổ sung khóa `"sheet"` ghi `id` tấm chứa mảnh đó (hình tròn dùng `"center": [x, y]`, đa giác dùng `"vertices": [[x, y], ...]` tính từ đỉnh gốc float64):

```json
{
  "placements": [
    {"set_id": 1, "piece_id": "P1", "sheet": "S1", "vertices": [[0.0, 0.0], [400.0, 0.0], [400.0, 200.0], [0.0, 200.0]]},
    {"set_id": 1, "piece_id": "P1", "sheet": "S2", "vertices": [[0.0, 0.0], [400.0, 0.0], [400.0, 200.0], [0.0, 200.0]]}
  ]
}
```

---

## 5. Thiết kế & Giả mã thuật toán (Bước A → Cầu nạp → Bước B → Bước D → Bước C)

1. **Chuẩn hóa tấm ($W_k > L_k$):** Nếu $W_k > L_k$, giải trên kích thước chuẩn hóa $(L'_k, W'_k) = (W_k, L_k)$, khi xuất áp dụng phép xoay cứng $+90^\circ$ có định thức $+1$: $(x, y) = (L_k - y', x')$ (bảo toàn hướng đỉnh, không bao giờ lật gương).
2. **Bước A (mốc không tách — hỗ trợ cả C++ `--gap 1.0005` và Python):**
   - Nhóm các tấm cùng kích thước chuẩn hóa $(L'_k, W'_k)$ và chỉ giải 1 lần cho mỗi cỡ tấm có `ub_k >= 1` (theo N3).
   - Chia ngân sách Bước A tỉ lệ diện tích tấm; tự điều chỉnh tỉ trọng Bước A so với Bước B+D tùy tỉ lệ khúc tồn.
   - Bản C++ (`solver_cpp/bin/nest`) truyền thêm cờ `--gap 1.0005` (tìm kiếm ở `kGap = 1.00055 mm`, kiểm nội bộ `kVerifyGap = 1.00051 mm`) giúp 100% nghiệm C++ vượt chuẩn verifier `1.0005 mm`.
3. **Cầu nạp đa backend (`C++ → Packer`):**
   - Dùng `fit_rigid` trích xuất $(\theta, t_x, t_y)$ chính xác từ các mảnh Bước A (kể cả góc liên tục bất kỳ sinh ra bởi C++), dựng hình cản phình $r = 1{,}001/2\text{ mm}$, nạp sẵn vào một `Packer` bền cho mỗi tấm (tránh cấp phát lại bộ đệm 16 MB mỗi mảnh; rollback giao dịch chỉ tốn $O(K)$).
4. **Bước B (lấp chỗ dư có điều phối — đa chiến lược):**

```text
Với mỗi chiến lược (thứ_tự_mảnh, thứ_tự_tấm) ∈ {
    (area, most_free),          # mốc cơ bản mục 2.4
    (scarcity, best_fit),       # mảnh kén tấm trước, nhét vào tấm vừa khít trước
    (scarcity, used_first)      # ưu tiên lấp tấm đã mở trước để giữ nguyên tấm kho
}:
    khôi phục trạng thái Bước A trên mọi Packer (không cấp phát lại bộ đệm)
    lặp khi cur_n < cap_goal và còn thời gian:
        lưu snapshot (nq, số_mảnh) của cả K tấm; reset con trỏ quét ptr = 0
        tính thiếu[t] = (cur_n + 1)*q_t - tổng_đã_đặt[t]
        với từng loại mảnh t theo thứ_tự_mảnh:
            lặp khi thiếu[t] > 0:
                chọn danh sách tấm khả dụng chứa nổi loại t theo thứ_tự_tấm
                đặt 1 mảnh t lên tấm đầu tiên nhận được -> thiếu[t] -= 1
                nếu không tấm nào nhận được -> khôi phục snapshot cả K tấm và DỪNG
        cập nhật cur_n += 1
    chấm điểm ứng viên theo thứ tự từ điển (n, -used_sheet_area, -split_count)
```

5. **Bước D (xếp lại toàn cục đa tấm — giải bẫy khúc tồn N5):**
   - Nếu `cur_n < cap_goal` và còn thời gian, xóa trắng $K$ `Packer` (tái sử dụng `Arrays` đã dựng sẵn) và tìm nhị phân / tăng dần mục tiêu $N \in (\text{best\_n}, \text{ub\_split}]$ bằng 3 chiến lược: `type_first_large` (đặt đủ $N \cdot q_t$ bản sao của loại kén tấm/lớn nhất trước), `type_first_bestfit`, và `interleaved_bestfit`. Giữ ứng viên tốt nhất theo `(n, -used_sheet_area, -split_count)`.
6. **Bước C & Hậu kiểm:** Gán `set_id` theo bổ đề tối ưu (bỏ sạch mảnh lẻ), kiểm chứng độc lập toàn bộ K tấm qua `verify_multi(..., gap=1.0005)` trước khi ghi file.

---

## 6. Câu hỏi mở chờ team chốt

1. **Q1–Q3:** Cần đội xác nhận chính thức 3 đề xuất ở Mục 2 và ghi vào `PROGRESS.md` / `DECISIONS.md`.
2. **Chi phí đổi cuộn / tách lô nhuộm:** Trong xưởng thực tế có cần thêm ràng buộc mỗi bộ tách chỉ nằm trên tối đa 2 tấm (thay vì tùy ý $\le K$ tấm) hay không?
3. **Bản quyền lõi C++ (`mihu`):** Trước khi công khai repo vòng loại (trước 26/12), cần xác nhận rõ giấy phép MIT/Apache/BSD của `solver_cpp` (nếu cần phương án dự phòng sạch license hoàn toàn, MR1 đã chạy trơn tru 100% trên backend Python thuần `--cpp tat`).
