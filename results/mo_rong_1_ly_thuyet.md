# Mở rộng 1 (MR1): Xếp nhiều tấm vải khác cỡ cho cùng một bộ rập — Báo cáo Lý thuyết (Mức 1)

> **Ngày lập:** 16/12/2026  
> **Phạm vi:** Mức 1 (Phát biểu bài toán, Đề xuất `[TEAM CHỐT]`, Chứng minh N1–N5, Ví dụ tính tay N5 kèm hình vẽ, Giả mã chi tiết Bước A–B–C và Định dạng JSON).  
> **Nguyên tắc:** Không sửa hành vi mặc định của `solve.py`, không sửa `src/verifier.py`; mọi quyết định đánh dấu `[TEAM CHỐT]` được trình bày ở dạng đề xuất kèm lập luận để team cùng thống nhất.

---

## 1. Phát biểu bài toán (Mục 2.1)

Cho một bộ rập gồm $T$ loại mảnh $\mathcal{T} = \{1, \dots, T\}$, trong đó mỗi loại $t$ có hình học cố định $P_t$ (đa giác đơn hoặc hình tròn bán kính $R_t$), diện tích $A_t$ và số lượng cần có trong mỗi bộ là $q_t \in \mathbb{Z}_{>0}$. Tổng diện tích một bộ hoàn chỉnh là:

$$A_{\text{bộ}} = \sum_{t=1}^{T} q_t A_t.$$

Thay vì 1 tấm vải cố định $L \times W$ như đề vòng loại, bài toán **MR1** cho trước **$K$ tấm vải hình chữ nhật** (có thể khác nhau về kích thước):

$$\mathcal{S} = \{(id_k, L_k, W_k)\}_{k=1}^{K}, \qquad L_k > 0,\; W_k > 0.$$

### Ràng buộc hình học & tổ hợp
1. **Ràng buộc trong từng tấm:** Mọi mảnh đặt trên tấm $k$ phải nằm trọn trong $[0, L_k] \times [0, W_k]$ (được chạm biên vải); hai mảnh bất kỳ nằm **trên cùng một tấm $k$** phải có khoảng cách Euclid $\ge g = 1{,}0\text{ mm}$ (biên an toàn khi giải & kiểm tra: $g_{\text{safe}} = 1{,}0005\text{ mm}$). Hai mảnh nằm ở hai tấm khác nhau không có ràng buộc khoảng cách.
2. **Biến đổi cứng bảo toàn hướng:** Chỉ được xoay (góc bất kỳ hoặc theo giới hạn góc canh sợi nếu có) và tịnh tiến từ đỉnh gốc; **tuyệt đối không lật gương** hay biến dạng tỉ lệ (sai số Procrustes $\le 10^{-6}\text{ mm}$).
3. **Đủ bộ hoàn chỉnh:** Chỉ xuất các mảnh thuộc $n$ bộ hoàn chỉnh (`set_id` $\in \{1, \dots, n\}$), mỗi bộ chứa đúng $q_t$ mảnh loại $t$. Không xuất mảnh dư thừa hay bộ dở dang.

### Hàm mục tiêu (xét theo thứ tự từ điển)
- **Mục tiêu chính:** Tối đa hóa tổng số bộ đủ $n$ trên cả $K$ tấm, tương đương tối thiểu hóa tổng phế liệu:
  $$\text{WA} = \sum_{k=1}^{K} L_k W_k - n \cdot A_{\text{bộ}}.$$
- **Mục tiêu phụ (khi $n$ bằng nhau, xét theo thứ tự ưu tiên):**
  1. **Dùng ít tổng diện tích tấm hơn** ($\sum_{k \in \mathcal{S}_{\text{used}}} L_k W_k$ nhỏ nhất), vì tấm còn nguyên chưa cắt được trả về kho.
  2. **Ít số bộ bị tách liên tấm hơn** (tối thiểu số `set_id` có mảnh nằm trên $\ge 2$ tấm khác nhau).
  3. **Thời gian chạy nhanh hơn.**

### Định dạng JSON đầu vào & đầu ra (tương thích ngược 100%)
- **Đầu vào:** Nếu JSON **không có khóa `"sheets"`**, solver chạy y như đề gốc 1 tấm (`L`, `W`). Nếu có `"sheets"`:
  ```json
  {
    "sheets": [
      {"id": "S1", "L": 6000, "W": 1500},
      {"id": "S2", "L": 1800, "W": 1500}
    ],
    "split_sets": true,
    "order_sets": null,
    "pieces": [
      {"id": "R1", "quantity": 2, "vertices": [[0, 0], [60, 0], [60, 80], [0, 80]]}
    ]
  }
  ```
- **Đầu ra:** Giữ nguyên cấu trúc `"placements"` của đề gốc, mỗi phần tử bổ sung trường `"sheet"`:
  ```json
  {
    "placements": [
      {"set_id": 1, "piece_id": "R1", "sheet": "S1", "vertices": [[0.0, 0.0], ...]},
      {"set_id": 1, "piece_id": "C1", "sheet": "S2", "center": [50.0, 50.0]}
    ]
  }
  ```

---

## 2. Đề xuất cho các quyết định `[TEAM CHỐT]` (Q1–Q3)

| Mã | Câu hỏi `[TEAM CHỐT]` | Đề xuất | Lý do kỹ thuật & thực tiễn |
| :--- | :--- | :--- | :--- |
| **Q1** | Một bộ có được tách sang nhiều tấm không? | **Phương án (c): có cờ `split_sets`, mặc định `true`** | Phủ trọn cả hai tình huống xưởng may: `split_sets=false` (khác lô nhuộm, tránh lệch màu — đồng thời làm mốc đối chứng) và `split_sets=true` (cùng lô vải / tận dụng khúc tồn nhỏ, thể hiện giá trị cốt lõi của MR1). |
| **Q2** | Giới hạn 2 phút tính cho cả đề hay cho mỗi tấm? | **2 phút cho cả đề**, chia ngân sách theo diện tích tấm | Khắt khe hơn và an toàn tuyệt đối nếu BTC giữ nguyên luật 120 s/test ở Chung kết. Cụ thể: dành tối đa $T_{\text{total}} \le 105\text{ s}$ (chừa đệm cho verify + I/O), phân bổ pha Bước A cho từng kích cỡ tấm duy nhất $u$ theo tỉ lệ diện tích $T_u \propto L_u W_u$ (tối thiểu $0{,}5\text{ s}$/cỡ tấm), giữ `15–20%` thời gian cuối cho Bước B (lấp chỗ dư có điều phối). |
| **Q3** | Khi có đơn hàng cố định $D$ bộ (`order_sets`)? | **Đưa sang Mức 3**; tiêu chí: đủ $D$ bộ với tổng diện tích tấm nhỏ nhất | Tách bạch để không làm phức tạp Mức 2; khi lên Mức 3 chỉ cần chọn tập con tấm tối ưu diện tích (nhánh-cận / tham lam chọn tấm lớn trước rồi cắt bớt tấm thừa không dùng), kết nối tự nhiên với MR2 (vòng khép kín cắt cuộn → khúc tồn → MR1). |

---

## 3. Các nhận xét lý thuyết & Chứng minh (N1–N5)

Ký hiệu $c_{t,k} \in \mathbb{Z}_{\ge 0}$ là số mảnh loại $t$ đặt hợp lệ trên tấm $k$, và $C_t = \sum_{k=1}^{K} c_{t,k}$ là tổng số mảnh loại $t$ trên cả $K$ tấm.

### N1. `set_id` chỉ là nhãn — công thức xác định số bộ đủ $n$
- **Phát biểu:** Ràng buộc hình học (nằm trong tấm, khe $\ge g$) không phụ thuộc nhãn `set_id`. Do đó từ tập vị trí các mảnh đã đặt hợp lệ:
  - Chế độ **cho tách** (`split_sets = true`):
    $$n_{\text{tách}} = \min_{1 \le t \le T} \left\lfloor \frac{C_t}{q_t} \right\rfloor.$$
  - Chế độ **không tách** (`split_sets = false`):
    $$n_{\text{không tách}} = \sum_{k=1}^{K} n_k, \qquad n_k = \min_{1 \le t \le T} \left\lfloor \frac{c_{t,k}}{q_t} \right\rfloor.$$
- **Chứng minh:**
  - (*Chiều thuận*): Nếu tồn tại phép gán $n$ bộ hoàn chỉnh thì mỗi loại $t$ phải có ít nhất $n q_t$ mảnh, tức $C_t \ge n q_t \implies n \le \lfloor C_t / q_t \rfloor$ với mọi $t$, suy ra $n \le \min_t \lfloor C_t / q_t \rfloor$.
  - (*Chiều đảo*): Đặt $n^* = \min_t \lfloor C_t / q_t \rfloor$. Với mỗi loại $t$, ta có $C_t \ge n^* q_t$, nên chỉ cần lấy đúng $n^* q_t$ mảnh loại $t$ chia thành $n^*$ nhóm kích thước $q_t$ (mỗi nhóm nhận một `set_id` từ $1$ đến $n^*$) và loại bỏ $C_t - n^* q_t$ mảnh dư thừa. Việc bỏ mảnh không làm tăng vi phạm biên hay khe cắt, nên thu được đúng $n^*$ bộ hợp lệ. Lập luận tương tự trên từng tấm $k$ rồi cộng lại cho chế độ không tách. $\blacksquare$

### N2. Với cùng một bố cục, chế độ cho tách luôn không kém hơn không tách
- **Phát biểu:** $n_{\text{tách}} \ge n_{\text{không tách}}$ với mọi bố cục hợp lệ $\{c_{t,k}\}$.
- **Chứng minh:** Theo định nghĩa $n_k = \min_t \lfloor c_{t,k} / q_t \rfloor$, ta có $c_{t,k} \ge q_t n_k$ với mọi loại $t$ và mọi tấm $k$. Cộng theo $k = 1 \dots K$:
  $$C_t = \sum_{k=1}^{K} c_{t,k} \ge q_t \sum_{k=1}^{K} n_k \quad (\forall t) \implies \left\lfloor \frac{C_t}{q_t} \right\rfloor \ge \sum_{k=1}^{K} n_k \quad (\forall t).$$
  Lấy $\min$ theo $t$ ở vế trái, ta thu được $n_{\text{tách}} = \min_t \lfloor C_t / q_t \rfloor \ge \sum_{k=1}^{K} n_k = n_{\text{không tách}}$. $\blacksquare$

### N3. $K$ tấm giống hệt nhau ở chế độ không tách
- **Phát biểu:** Nếu $L_1 = \dots = L_K = L$, $W_1 = \dots = W_K = W$ và `split_sets = false`, thì đáp án tối ưu là $n^*_{\text{không tách}} = K \cdot n^*(L, W)$.
- **Chứng minh:** Vì không được ghép mảnh giữa các tấm, bài toán tách rời hoàn toàn thành $K$ bài toán con độc lập cùng đầu vào $(L, W, \mathcal{T})$: $\max \sum_{k=1}^K n_k = \sum_{k=1}^K \max n_k = K \cdot n^*(L, W)$. Do đó chỉ cần giải đúng **1 lần** rồi sao chép bố cục sang $K - 1$ tấm còn lại. $\blacksquare$

### N4. Cận trên diện tích có tính khe cắt (mở rộng `area_bound` / Steiner)
- **Phát biểu:** Gọi $A_{\text{off}}(P_t, r) = \text{Area}(P_t \oplus B(0, r))$ là diện tích mảnh $P_t$ phình ngoài bán kính $r = g/2 = 0{,}5\text{ mm}$, và $A_{\text{set}}^{\text{off}} = \sum_{t=1}^{T} q_t A_{\text{off}}(P_t, r)$. Với mỗi tấm $k$, định nghĩa số bộ thực tối đa theo diện tích phình:
  $$x_k = \frac{(L_k + g)(W_k + g)}{A_{\text{set}}^{\text{off}}}.$$
  Khi đó mọi lời giải hợp lệ đều thỏa:
  $$n_{\text{không tách}} \le \sum_{k=1}^{K} \lfloor x_k \rfloor, \qquad n_{\text{tách}} \le \left\lfloor \sum_{k=1}^{K} x_k \right\rfloor.$$
  Hơn nữa, chênh lệch giữa hai cận trên **không vượt quá $K - 1$ bộ**.
- **Chứng minh:** Trên tấm $k$, nếu phình mọi mảnh đã đặt thêm bán kính $r = g/2$ thì: (i) hai mảnh bất kỳ cách nhau $\ge g$ nên phần phình của chúng đôi một rời nhau (chỉ có thể chạm biên); (ii) mọi mảnh nằm trong $[0, L_k] \times [0, W_k]$ nên phần phình nằm trọn trong $[-r, L_k + r] \times [-r, W_k + r]$ có diện tích $(L_k + g)(W_k + g)$. Do đó:
  $$\sum_{t=1}^{T} c_{t,k} A_{\text{off}}(P_t, r) \le (L_k + g)(W_k + g) \quad (\forall k).$$
  - Với không tách: $c_{t,k} \ge n_k q_t \implies n_k A_{\text{set}}^{\text{off}} \le (L_k + g)(W_k + g) \implies n_k \le \lfloor x_k \rfloor \implies n_{\text{không tách}} \le \sum_k \lfloor x_k \rfloor$.
  - Với cho tách: cộng bất đẳng thức qua mọi $k = 1 \dots K$ và dùng $C_t \ge n_{\text{tách}} q_t$:
    $$n_{\text{tách}} A_{\text{set}}^{\text{off}} \le \sum_{t=1}^{T} C_t A_{\text{off}}(P_t, r) \le \sum_{k=1}^{K} (L_k + g)(W_k + g) \implies n_{\text{tách}} \le \left\lfloor \sum_{k=1}^{K} x_k \right\rfloor.$$
  - Chênh lệch: gọi $f_k = x_k - \lfloor x_k \rfloor \in [0, 1)$. Khi đó $\left\lfloor \sum_k x_k \right\rfloor - \sum_k \lfloor x_k \rfloor = \left\lfloor \sum_{k=1}^K f_k \right\rfloor \le \lfloor K - \epsilon \rfloor = K - 1$. $\blacksquare$

### N5. Điều kiện không khả thi ($n = 0$) & Ví dụ tính tay (khúc vải tồn nhỏ)
- **Phát biểu:** Nếu tồn tại loại mảnh $t \in \mathcal{T}$ không lọt vào bất kỳ tấm $k \in \{1, \dots, K\}$ nào ở mọi góc xoay, thì $c_{t,k} = 0\;\forall k \implies C_t = 0 \implies n = 0$ ở cả hai chế độ.
- **Ví dụ tính tay:** Xét bộ gồm 2 hình chữ nhật $A = 600 \times 1000\text{ mm}$ ($q_A = 1$) và $B = 300 \times 1000\text{ mm}$ ($q_B = 1$), $A_{\text{bộ}} = 0{,}90\text{ m}^2$, khe $g = 1\text{ mm}$. Hai tấm vải: $S_1 = 1300 \times 1000\text{ mm}$ ($1{,}30\text{ m}^2$) và khúc tồn $S_2 = 700 \times 1000\text{ mm}$ ($0{,}70\text{ m}^2$).
  - **Không tách (`split_sets = false`):**
    - $S_1$: chứa được $A + B$ ($600 + 1 + 300 = 901 \le 1300\text{ mm}$), nhưng không chứa được 2 bộ vì diện tích 2 bộ là $1{,}80\text{ m}^2 > 1{,}30\text{ m}^2 \implies n_1 = 1$.
    - $S_2$: không chứa nổi $A + B$ ($901 > 700$); xoay $A$ đi $90^\circ$ thì chiều ngang thành $1000 > 700\text{ mm}$ (không lọt) $\implies n_2 = 0$.
    - **Tổng: $n_{\text{không tách}} = 1$ bộ** ($\text{WA} = 1{,}10\text{ m}^2$, hiệu suất $45{,}0\%$).
  - **Cho tách (`split_sets = true`):**
    - $S_1$: chứa $A + A$ ($600 + 1 + 600 = 1201 \le 1300\text{ mm}$).
    - $S_2$: chứa $B + B$ ($300 + 1 + 300 = 601 \le 700\text{ mm}$).
    - Theo N1: $C_A = 2,\; C_B = 2 \implies$ **Tổng $n_{\text{tách}} = 2$ bộ**, đạt **đúng cận trên N4** $\left\lfloor \frac{1301 \cdot 1001 + 701 \cdot 1001}{A_{\text{set}}^{\text{off}}} \right\rfloor = \lfloor 2{,}219 \rfloor = 2$, giảm phế liệu từ $1{,}10\text{ m}^2$ xuống $0{,}20\text{ m}^2$ (hiệu suất tăng gấp đôi lên $90{,}0\%$).

![Ví dụ tính tay N5: Không tách vs Cho tách](mr1_fig_n5_example.svg)

---

## 4. Thuật toán đề xuất & Giả mã chi tiết (Bước A, B, C)

### Tổng quan 3 pha
- **Tiền xử lý (xử lý bẫy tấm $W_k > L_k$):** Với bất kỳ tấm nào có $W_k > L_k$, hoán đổi kích thước tạm thành $(L'_k, W'_k) = (W_k, L_k)$ khi gọi bộ giải đơn tấm; sau khi có lời giải $(x, y) \in [0, W_k] \times [0, L_k]$, áp dụng phép quay cứng $+90^\circ$ quanh gốc kèm tịnh tiến $(x', y') = (L_k - y,\; x) \in [0, L_k] \times [0, W_k]$. Ma trận quay có định thức $+1$ nên **không lật gương**, bảo toàn tuyệt đối thứ tự đỉnh và khoảng cách Euclid.
- **Bước A (Mốc không tách):** Gom nhóm các tấm có cùng cỡ $(L_k, W_k)$. Chia ngân sách pha A cho các cỡ tấm duy nhất theo tỉ lệ diện tích (bỏ qua ngay tấm có cận diện tích $< 1$ hoặc có mảnh không lọt). Giải 1 lần cho mỗi cỡ duy nhất, sao chép sang các tấm trùng cỡ (tính chất N3).
- **Bước B (Lấp chỗ dư có điều phối — cốt lõi MR1):** Giữ nguyên các mảnh đã xếp ở Bước A làm tập `preload` cho từng tấm $k$, sau đó lặp cố gắng hoàn thiện thêm từng bộ mới (`n + 1`, `n + 2`, ...) bằng cách luôn đặt mảnh khó nhất (diện tích lớn nhất) trước vào tấm còn nhiều diện tích trống nhất trước.
- **Bước C (Gán `set_id` tối thiểu số bộ bị tách):** Ghép tối đa các bộ nằm trọn trong từng tấm $k$ trước (tính lại $n_k^{\text{local}} = \min_t \lfloor c_{t,k}/q_t \rfloor$ sau Bước B), phần mảnh dư còn lại mới ghép thành bộ liên tấm; mọi mảnh thừa không đủ bộ bị loại bỏ.

### Giả mã chi tiết Bước B (đủ để cài đặt trực tiếp)

```text
HÀM coordinated_residual_fill(sheets, pieces, placed_by_sheet, gap_safe = 1.0005, deadline):
    # placed_by_sheet[k]: danh sách mảnh hợp lệ hiện có trên tấm k sau Bước A
    # free_area[k] = L_k * W_k - sum(area(p) for p in placed_by_sheet[k])

    1. Khởi tạo bộ đóng gói hình học vector ResidualPacker(L_k, W_k, gap_safe)
       và preload toàn bộ placed_by_sheet[k] cho từng tấm k = 1..K.
    2. Tiền tính với mỗi loại mảnh t:
       - Diện tích A_t và danh sách góc xoay hợp lệ (0°, 90°, 180°, 270°;
         nếu không vừa ở 4 góc trục trên tấm k thì quét thêm lưới góc xiên 1°).
       - Sắp xếp thứ tự ưu tiên loại mảnh theo A_t giảm dần (mảnh to/khó đặt trước).

    3. Lặp khi chưa quá deadline:
       a) Ghi lại bản chụp (checkpoint) độ dài danh sách mảnh của từng tấm k.
       b) Khởi tạo nhu cầu của bộ tiếp theo: thieu[t] = q_t với mọi t = 1..T.
       c) failed = False
       d) Lặp khi còn tồn tại t mà thieu[t] > 0:
          - Chọn t có thieu[t] > 0 với A_t lớn nhất.
          - Sắp thứ tự các tấm k theo free_area[k] giảm dần
            (chỉ xét các tấm có free_area[k] >= A_t và có ít nhất 1 góc xoay vừa biên L_k, W_k).
          - placed_ok = False
          - Với mỗi tấm k trong danh sách trên:
              * Tìm tập điểm neo ứng viên trên tấm k (vùng lưới thưa trống + biên phải/trên các mảnh đã đặt).
              * Với mỗi góc xoay hợp lệ, lọc nhanh bằng STRtree/AABB rồi kiểm tra khoảng cách vector chính xác >= gap_safe.
              * Nếu tìm thấy vị trí hợp lệ (chọn điểm có mép phải nhỏ nhất trong nhóm đầu),
                trượt nhị phân chính xác sang trái (x -> 0) và xuống dưới (y -> 0) vẫn giữ khoảng cách >= gap_safe.
              * Thêm mảnh vào packer[k], cập nhật free_area[k] -= A_t, thieu[t] -= 1.
              * placed_ok = True; DỪNG duyệt các tấm khác.
          - Nếu NOT placed_ok:
              * failed = True; THOÁT vòng (d).
       e) Nếu failed:
          - Hoàn nguyên (rollback) toàn bộ mảnh vừa thêm của bộ dở dang về checkpoint (a).
          - THOÁT vòng lặp 3.
       f) Ngược lại (mọi thieu[t] == 0):
          - Chấp nhận bộ mới (+1 bộ), lặp tiếp vòng 3.

    4. Trả về placed_by_sheet sau Bước B (gọi tiếp Bước C để gán set_id ít bộ tách nhất).
```

### Hàm bọc kiểm định đa tấm (`verify_multi`, mục 2.7 — không sửa `src/verifier.py`)
1. Tách danh sách `placements` theo trường `"sheet"`.
2. Với từng tấm $k$: dựng input tạm `{"L": L_k, "W": W_k, "pieces": inp["pieces"]}` và gọi trực tiếp `src.verifier.verify(inp_k, out_k, gap=1.0005)`. Bỏ qua **duy nhất** mã lỗi `incomplete_set` ở cấp đơn tấm (mọi lỗi `outside`, `gap`, `shape`, `vertex_count`, `format` đều báo lỗi cứng).
3. Kiểm tra đủ bộ toàn cục: với mọi `set_id`, tổng số mảnh từng `piece_id` cộng trên cả $K$ tấm phải đúng bằng `quantity`; nếu `split_sets == false`, kiểm tra thêm mỗi `set_id` chỉ xuất hiện trên đúng `1` tấm.

---

## 5. Câu hỏi mở cần `[TEAM CHỐT]`

1. **Q1, Q2, Q3:** Thống nhất cờ `split_sets` (mặc định `true`), phân bổ 2 phút cho cả đề theo diện tích tấm, và xếp `order_sets` ($D$ bộ) vào Mức 3.
2. **Backend lõi đơn tấm cho Bước A:** File giao việc nhắc lại `Packer/preload` của bản Python cũ, trong khi bản mạnh nhất hiện tại của đội trên nhánh `mihu` là `solver_cpp/bin/nest` (`81,26%` hiệu suất 1.000 file). Đề xuất thiết kế `src/ext/multi_sheet.py` theo kiểu **adapter cắm được nhiều backend** (mặc định gọi lõi C++ cho Bước A + `ResidualPacker` vector chính xác cho Bước B).
3. **Thống nhất biên khe an toàn giữa `solver_cpp` và `CLAUDE.md`:** `solver_cpp` đang đặt `kGap = 1,0001 mm`, trong khi `CLAUDE.md` và quy tắc MR1 kiểm tra với `--gap 1.0005`. Nhóm cần chốt một giá trị duy nhất (`1,0005 mm` cho toàn bộ pipeline hay nới verifier kiểm tra `1,00005 mm`) trước đợt đóng băng code `18/12`.
