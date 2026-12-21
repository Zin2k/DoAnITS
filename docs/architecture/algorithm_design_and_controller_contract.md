# Thiết Kế Thuật Toán Điều Khiển Đèn Tín Hiệu & Đề Xuất Giao Diện `BaseController` (`W1-04`)

- **Đề tài:** Xây dựng mô phỏng tối ưu điều khiển đèn tín hiệu giao thông thích ứng theo lưu lượng phương tiện tại nút giao bốn hướng (`DoAnITS`)
- **Mã công việc:** `W1-04` (Tuần 1, Ngày 3–6)
- **Phụ trách chính:** Đào Duy Quân (`src/controllers/`, `src/optimization/`)
- **Phối hợp trực tiếp:** Bùi Quang Long (`KPI / Benchmark`), Nguyễn Quang Vinh (`src/simulation/`), Chu Thanh Tùng (`sumo_env/`), Lê Văn Trần Lộc (`config/`, `tests/`)
- **Trạng thái:** `PROPOSAL v1.0` — Chờ nhóm xác nhận các mục ở **Phần 6** trước khi đóng băng code `src/controllers/base_controller.py`.

---

## 1. Mục tiêu & Nguyên tắc kiến trúc

Tài liệu này xác định:
1. Cơ sở lý thuyết, công thức toán học và cơ chế an toàn cho các bộ điều khiển đèn tín hiệu (**Fixed-Time**, **Dynamic Webster**, **Max-Pressure**) và hàm mục tiêu tối ưu (**Objective Function**).
2. **Hợp đồng giao diện (Interface Contract)** chuẩn giữa module mô phỏng (`src/simulation/`), cấu hình (`config/`), mạng lưới (`sumo_env/`), và module điều khiển (`src/controllers/`).

### Nguyên tắc tách biệt (Decoupling Principle)
- Các module trong `src/controllers/` và `src/optimization/` **KHÔNG import trực tiếp `traci` hay `libsumo`**.
- Bộ điều khiển chỉ nhận đối tượng trạng thái thuần Python (`TrafficState`) và trả về quyết định pha đèn (`ControlAction`).
- **Lợi ích:**
  1. Dễ dàng chạy cả `traci` (SUMO-GUI để demo) lẫn `libsumo` (benchmark tốc độ cao) mà không sửa code thuật toán.
  2. Bộ unit test ở `tests/test_controllers/` (`W2-06`) chạy **offline 100%**, không phụ thuộc SUMO và dễ giả lập các tình huống biên (kẹt xe cực đại, vắng xe, bất đối xứng).

### Luồng tương tác giữa các module

```mermaid
flowchart LR
    SUMO["SUMO / TraCI<br/>(sumo_env/)"] --> SR["SumoRunner<br/>(src/simulation/sumo_runner.py)"]
    SR --> SE["StateExtractor<br/>(src/simulation/state_extractor.py)"]
    SE -->|"TrafficState"| BC["BaseController<br/>(src/controllers/base_controller.py)"]
    CFG["controller_config.yaml<br/>(config/)"] -->|"dict config"| BC
    BC --> FT["FixedTimeController"]
    BC --> AC["AdaptiveController"]
    AC <--> WO["WebsterOptimizer<br/>(src/optimization/)"]
    AC <--> MP["MaxPressure<br/>(src/optimization/)"]
    BC -->|"ControlAction"| SR
    SR -->|"setPhase / step"| SUMO
    SR --> LOG["Metrics & Logger<br/>(src/utils/, data/results/)"]
```

---

## 2. Mô hình pha đèn nút giao 4 hướng & Máy trạng thái an toàn

### 2.1. Quy ước pha đèn nút giao 4 hướng (không hardcode)

Để thích ứng với thiết kế `.tll.xml` của Chu Thanh Tùng (`W1-03`), `BaseController` **không hardcode số pha hay ID làn** mà đọc toàn bộ danh sách pha và ánh xạ làn từ `config/controller_config.yaml`.

**Phương án khuyến nghị (4 pha xanh bảo vệ rẽ trái — chuẩn nút giao 4 hướng có làn rẽ trái riêng):**

| Phase ID (SUMO) | Loại pha | Hướng được phép đi | Pha vàng chuyển tiếp |
| :---: | :---: | :--- | :---: |
| `0` | Green | Bắc – Nam đi thẳng & rẽ phải (N-S Through/Right) | `1` |
| `1` | Yellow | Vàng kết thúc pha `0` | — |
| `2` | Green | Bắc – Nam rẽ trái (N-S Left) | `3` |
| `3` | Yellow | Vàng kết thúc pha `2` | — |
| `4` | Green | Đông – Tây đi thẳng & rẽ phải (E-W Through/Right) | `5` |
| `5` | Yellow | Vàng kết thúc pha `4` | — |
| `6` | Green | Đông – Tây rẽ trái (E-W Left) | `7` |
| `7` | Yellow | Vàng kết thúc pha `6` | — |

> *Ghi chú:* Nếu mạng lưới `W1-03` dùng phương án **2 pha xanh** (Bắc–Nam chung = `0`, vàng = `1`, Đông–Tây chung = `2`, vàng = `3`) hoặc có thêm **pha All-Red**, toàn bộ bộ điều khiển vẫn hoạt động bình thường chỉ bằng cách thay đổi cấu hình YAML.

### 2.2. Máy trạng thái chuyển pha an toàn (Safety FSM)

```mermaid
stateDiagram-v2
    [*] --> GREEN
    GREEN --> GREEN: elapsed < min_green (khóa xanh tối thiểu)
    GREEN --> GREEN: min_green <= elapsed < max_green & quyết định GIỮ pha
    GREEN --> YELLOW: (elapsed >= min_green & quyết định ĐỔI sang next_green) hoặc elapsed >= max_green
    YELLOW --> YELLOW: elapsed_yellow < yellow_time
    YELLOW --> ALL_RED: elapsed_yellow >= yellow_time & all_red_time > 0
    YELLOW --> GREEN: elapsed_yellow >= yellow_time & all_red_time == 0 (chuyển sang next_green)
    ALL_RED --> ALL_RED: elapsed_all_red < all_red_time
    ALL_RED --> GREEN: elapsed_all_red >= all_red_time (chuyển sang next_green)
```

### 2.3. 5 bất biến an toàn bắt buộc (Safety Invariants)

Mọi lớp kế thừa `BaseController` đều phải kế thừa và tuân thủ lớp bảo vệ an toàn tích hợp sẵn ở `BaseController`:
1. **Ràng buộc xanh tối thiểu (`min_green`):** Không bao giờ kết thúc pha xanh trước `min_green` giây (mặc định đề xuất: `10s`).
2. **Ràng buộc xanh tối đa (`max_green`):** Khi `elapsed_green >= max_green` (mặc định đề xuất: `60s`), bắt buộc chuyển pha nếu còn pha khác có xe chờ (hoặc chuyển xoay vòng theo thứ tự).
3. **Bắt buộc qua đèn vàng (`yellow_time`):** Tuyệt đối không nhảy trực tiếp từ pha xanh $p_a$ sang pha xanh $p_b$ ($p_a \ne p_b$). Mọi lệnh chuyển pha đều phải đi qua pha vàng tương ứng của $p_a$ trong đúng `yellow_time` giây (mặc định đề xuất: `3s`–`4s`).
4. **Đỏ toàn phần tùy chọn (`all_red_time`):** Hỗ trợ thời gian dọn nút giao `all_red_time` (`0s`–`2s`, cấu hình được).
5. **Chống bỏ đói pha (Starvation Prevention):** Theo dõi thời gian đã chờ kể từ lần xanh gần nhất của mỗi pha xanh (`time_since_last_green[p]`). Nếu một pha có ít nhất 1 xe chờ và đã chờ vượt `max_wait_without_green` (ví dụ `120s`), pha đó được ưu tiên phục vụ ngay sau khi pha hiện tại đạt `min_green`.

---

## 3. Thiết kế chi tiết các thuật toán & Tối ưu hóa

### 3.1. Bộ điều khiển cố định — `FixedTimeController` (`W2-02`, Baseline)

- **Nguyên lý:** Xoay vòng tuần tự qua danh sách các pha xanh cấu hình sẵn (`green_phases`), mỗi pha xanh giữ cố định đúng thời lượng `fixed_durations[p]` (ví dụ `30s` cho pha đi thẳng, `15s` cho pha rẽ trái), xen kẽ pha vàng `yellow_time`.
- **Vai trò:** Mốc đối chứng chuẩn (Baseline) trong mọi thực nghiệm benchmark (`W3-04`). Không phụ thuộc dữ liệu hàng đợi.

---

### 3.2. Thuật toán Webster động — `WebsterOptimizer` (`src/optimization/webster_optimizer.py`, `W2-04`)

#### Công thức toán học
Với $n$ pha xanh chính ($i \in \{1, \dots, n\}$):
- Tốc độ dòng đến quan sát được của pha $i$: $q_i$ (xe/giây), lấy theo làn tới hạn (critical lane) có tỷ số lưu lượng lớn nhất trong pha $i$:
  $$y_i = \max_{l \in \mathcal{L}_{\text{in}}(i)} \frac{q_l}{s_l}$$
  trong đó $s_l$ là lưu lượng bão hòa của làn $l$ (mặc định chuẩn HCM: $s_l \approx 1800\text{ xe/giờ/làn} = 0.5\text{ xe/giây/làn}$, có thể hiệu chỉnh theo loại xe hỗn hợp xe máy/ô tô ở `W3-02`).
- Tổng tỷ số lưu lượng tới hạn của toàn nút giao:
  $$Y = \sum_{i=1}^{n} y_i$$
- Tổng thời gian tổn thất mỗi chu kỳ:
  $$L = \sum_{i=1}^{n} l_i$$
  (với $l_i$ gồm tổn thất khởi hành + tổn thất dọn nút giao mỗi pha, thường $l_i \approx 3\text{–}4\text{s}$).
- **Độ dài chu kỳ tối ưu Webster:**
  $$C_0 = \frac{1.5 L + 5}{1 - Y}$$
- **Phân bổ thời gian xanh hiệu dụng cho từng pha:**
  $$g_i = \frac{y_i}{Y} \cdot (C_0 - L)$$

#### Mở rộng Webster động (Dynamic / Rolling-Window Webster)
Thay vì dùng $q_l$ tĩnh cho cả ngày, cập nhật lưu lượng ước lượng $\hat{q}_l$ bằng cửa sổ trượt độ dài $W$ giây (mặc định `120s`) kết hợp làm mượt lũy thừa (EMA):
$$\hat{q}_l^{(k)} = \alpha \cdot q_l^{\text{window}(W)} + (1 - \alpha) \cdot \hat{q}_l^{(k-1)}, \quad \alpha \in (0, 1]$$
Các thời lượng xanh $g_i$ mới được tính lại **tại thời điểm kết thúc mỗi chu kỳ** (hoặc mỗi chu kỳ cập nhật `update_interval_s`) để tránh giật cục giữa chu kỳ.

#### Xử lý các trường hợp biên (Edge-Case Guards)
1. **Lưu lượng cực thấp / vắng xe ($Y \le \epsilon$, với $\epsilon = 10^{-4}$):** Tránh chia cho $0$; đặt $g_i = g_{\min}$ cho mọi pha.
2. **Quá bão hòa ($Y \ge Y_{\text{cap}}$, mặc định $Y_{\text{cap}} = 0.85\text{–}0.90$):** Khi $Y \to 1$, mẫu số $(1 - Y) \to 0$ làm $C_0 \to \infty$ hoặc âm. Khắc phục bằng cách chặn $Y_{\text{eff}} = \min(Y, Y_{\text{cap}})$ và chặn $C_0 \in [C_{\min}, C_{\max}]$ (mặc định $[40\text{s}, 120\text{s}]$).
3. **Cắt biên thời gian xanh:** Sau khi tính $g_i$, áp dụng $g_i \leftarrow \text{clip}(g_i, g_{\min}, g_{\max})$ và làm tròn theo bội số `step_length`.

---

### 3.3. Thuật toán Max-Pressure — `MaxPressure` (`src/optimization/max_pressure.py`, `W2-04`)

Dựa trên Varaiya (2013), thuật toán tối đa hóa khả năng giải tỏa hàng đợi theo thời gian thực mà không cần biết trước phân phối lưu lượng đến.

#### Công thức toán học
- Với mỗi luồng di chuyển $(l, m)$ từ làn đi vào $l$ đến làn đi ra $m$:
  $$w(l, m) = x_{\text{in}}(l) - \beta \cdot x_{\text{out}}(m)$$
  trong đó:
  - $x_{\text{in}}(l)$: độ dài hàng đợi (số xe dừng `lane_queues[l]` hoặc tổng xe có trọng số thời gian chờ) trên làn vào $l$.
  - $x_{\text{out}}(m)$: số xe/hàng đợi trên làn ra $m$ tương ứng (với nút giao 4 hướng cô lập, nếu đầu ra thông thoáng không có nút giao hạ lưu thì đặt $\beta = 0$ hoặc đo thực tế `lane_queues[m]` với $\beta \in [0, 1]$).
- **Áp lực của pha xanh $p$:**
  $$P(p) = \sum_{(l, m) \in \mathcal{M}(p)} s(l, m) \cdot \max\big(0,\, w(l, m)\big) \quad \text{hoặc} \quad \sum_{(l,m) \in \mathcal{M}(p)} s(l, m) \cdot w(l, m)$$
  *(Tùy chọn thêm thành phần trọng số thời gian chờ $w_{\text{wait}} \cdot W_{\text{lane}}(l)$ để tránh bỏ quên làn có ít xe nhưng đã chờ lâu).*

#### Luật ra quyết định (đánh giá tại mỗi bước khi `elapsed_green >= min_green`)
1. Tính $P(p)$ cho mọi pha xanh $p \in \mathcal{P}_{\text{green}}$.
2. Tìm pha có áp lực lớn nhất: $p^* = \arg\max_{p} P(p)$.
3. **Trễ chuyển mạch (Hysteresis) chống dao động pha liên tục:**
   - Chỉ chuyển từ pha hiện tại $p_{\text{cur}}$ sang $p^*$ khi:
     $$P(p^*) > P(p_{\text{cur}}) + \Delta P_{\text{switch}}$$
     *(hoặc khi `elapsed_green >= max_green`, hoặc khi kích hoạt luật chống bỏ đói pha)*.
4. Nếu chuyển pha, máy trạng thái an toàn ở `BaseController` tự động chèn pha vàng của $p_{\text{cur}}$ trước khi bật $p^*$.

---

### 3.4. Bộ điều khiển thích ứng hợp nhất — `AdaptiveController` (`src/controllers/adaptive_controller.py`)

`AdaptiveController` kế thừa `BaseController` và hỗ trợ chuyển đổi chiến lược linh hoạt qua `config/controller_config.yaml`:
- **`strategy: "webster"`** — Điều khiển chu kỳ bằng **Dynamic Webster** (phù hợp đánh giá cải thiện theo phân bổ chu kỳ tối ưu).
- **`strategy: "max_pressure"`** — Điều khiển phi chu kỳ theo thời gian thực bằng **Max-Pressure** (rất mạnh ở kịch bản **bất đối xứng** và **biến thiên đột ngột** `dynamic_flow`).
- **`strategy: "hybrid"`** *(tùy chọn mở rộng)* — Dùng Dynamic Webster đặt ngưỡng xanh mục tiêu $g_i^*$ và dùng Max-Pressure để kết thúc pha sớm khi làn hiện tại đã giải tỏa hết hàng đợi (`queue == 0`) hoặc gia hạn tới `max_green` khi áp lực hướng hiện tại vẫn vượt trội.

> *Ưu điểm cho Benchmark (`W3-04`):* Nhóm có thể so sánh cả 3 đường cong **Fixed-Time vs Dynamic Webster vs Max-Pressure** trên cùng 1 kịch bản chỉ bằng thay đổi 1 dòng trong YAML, làm phần phân tích thuật toán (`W4-03`) cực kỳ thuyết phục.

---

### 3.5. Hàm mục tiêu & Tinh chỉnh siêu tham số — `objective.py` (`W2-04`, `W3-02`)

Định nghĩa hàm chi phí tổng hợp $J(\theta)$ để đánh giá và tối ưu vector siêu tham số $\theta$ (ví dụ: `min_green`, `max_green`, `ema_alpha`, `window_size`, `switch_threshold`, `saturation_flow`) bằng `scipy.optimize`:

$$J(\theta) = w_{\text{wait}} \cdot \frac{\overline{T}_{\text{wait}}(\theta)}{T_{\text{wait}}^{\text{ref}}} + w_{\text{queue}} \cdot \frac{\overline{Q}(\theta)}{Q^{\text{ref}}} + w_{\text{travel}} \cdot \frac{\overline{T}_{\text{travel}}(\theta)}{T_{\text{travel}}^{\text{ref}}} - w_{\text{tp}} \cdot \frac{\text{TP}(\theta)}{\text{TP}^{\text{ref}}}$$

Trong đó các đại lượng có chỉ số $^{\text{ref}}$ là giá trị của **Fixed-Time Baseline** trên cùng kịch bản và tập seed tinh chỉnh, giúp 4 chỉ số khác đơn vị (`s/veh`, `veh`, `s/veh`, `veh/h`) được đưa về cùng thang đo không thứ nguyên trước khi lấy tổng trọng số ($w_{\text{wait}} + w_{\text{queue}} + w_{\text{travel}} + w_{\text{tp}} = 1.0$).

**Ánh xạ khớp trực tiếp với Schema `data/results/benchmark_summary.csv` (`W1-05` của Bùi Quang Long):**
- $\overline{T}_{\text{wait}} \leftrightarrow$ `avg_waiting_time_s` (`s/veh`)
- $\overline{Q} \leftrightarrow$ `avg_queue_length_veh` (`veh`)
- $\overline{T}_{\text{travel}} \leftrightarrow$ `avg_travel_time_s` (`s/veh`)
- $\text{TP} \leftrightarrow$ `throughput_veh_per_h` (`veh/h`)
- Giá trị đầu ra $J(\theta) \leftrightarrow$ `objective_score` (`float`, có thể âm khi thông lượng cải thiện vượt trội so với baseline)

---

## 4. Đề Xuất Hợp Đồng Giao Diện Module (Interface Contract)

Đây là phần đề xuất chuẩn giao tiếp để **Vinh**, **Tùng**, **Lộc**, **Long** và **Quân** có thể code song song mà không lệch kiểu dữ liệu.

### 4.1. Đầu vào từ `StateExtractor` → `BaseController`: `TrafficState`

Đề xuất định nghĩa dưới dạng `@dataclass` (hoặc `dict` tương đương có hàm `from_dict()` để linh hoạt):

| Trường | Kiểu dữ liệu | Đơn vị | Nguồn TraCI gợi ý (`src/simulation/state_extractor.py`) | Bắt buộc |
| :--- | :--- | :---: | :--- | :---: |
| `sim_time` | `float` | giây | `traci.simulation.getTime()` | Có |
| `step_length` | `float` | giây | `traci.simulation.getDeltaT()` (mặc định `1.0`) | Có |
| `current_phase` | `int` | index | `traci.trafficlight.getPhase(tls_id)` | Có |
| `elapsed_phase_time` | `float` | giây | Bộ đếm tích lũy trong `EnvWrapper` / `StateExtractor` | Có |
| `lane_queues` | `dict[str, int]` | xe | `traci.lane.getLastStepHaltingNumber(lane)` | Có |
| `lane_vehicle_counts` | `dict[str, int]` | xe | `traci.lane.getLastStepVehicleNumber(lane)` | Có |
| `lane_waiting_times` | `dict[str, float]` | giây | `traci.lane.getWaitingTime(lane)` | Có |
| `lane_mean_speeds` | `dict[str, float]` | m/s | `traci.lane.getLastStepMeanSpeed(lane)` | Tùy chọn |
| `lane_occupancies` | `dict[str, float]` | % | `traci.lane.getLastStepOccupancy(lane)` | Tùy chọn |
| `lane_arrivals` | `dict[str, int]` | xe/bước | Số xe mới vào cảm biến/làn trong bước hiện tại (dùng cho Webster) | Tùy chọn* |
| `outgoing_lane_queues` | `dict[str, int]` | xe | `traci.lane.getLastStepHaltingNumber(out_lane)` (cho Max-Pressure) | Tùy chọn |

> *\*Ghi chú về `lane_arrivals`:* Nếu `StateExtractor` chưa cung cấp `lane_arrivals` (đếm xe qua detector mỗi bước), `WebsterOptimizer` vẫn có thể ước lượng tốc độ đến từ độ biến thiên `lane_vehicle_counts` và `lane_queues`, tuy nhiên có `lane_arrivals` (từ induction loop `e1` hoặc so sánh tập `vehicle_ids` giữa bước $t-1$ và $t$) sẽ chính xác hơn nhiều.

### 4.2. Đầu ra từ `BaseController` → `SumoRunner`: `ControlAction`

Đề xuất kiến trúc **Step-based Control** (vòng lặp mô phỏng gọi `controller.select_action(state)` ở mỗi bước `dt = 1s`):

| Trường | Kiểu dữ liệu | Ý nghĩa |
| :--- | :--- | :--- |
| `target_phase` | `int` | Chỉ số pha SUMO cần áp dụng ở bước tiếp theo |
| `should_switch` | `bool` | `True` nếu `target_phase != state.current_phase` (yêu cầu `sumo_runner` gọi `setPhase`) |
| `phase_duration_hint` | `float \| None` | Thời lượng gợi ý (giây) cho pha hiện tại nếu runner cần log/hiển thị |
| `reason` | `str` | Lý do ngắn gọn phục vụ debug/log (vd: `"fixed_cycle"`, `"min_green_lock"`, `"yellow_clearance"`, `"max_pressure_switch"`, `"max_green_forced"`, `"starvation_guard"`) |
| `debug_info` | `dict[str, float]` | Thông số phụ phục vụ phân tích (vd: áp lực từng pha `P(p)`, chu kỳ Webster $C_0$, $Y$) |

**Cách `sumo_runner.py` (của Vinh) thực thi cực kỳ đơn giản:**
1. Khi khởi chạy pha mới hoặc khởi tạo mô phỏng, đặt thời lượng pha nội bộ đủ lớn (`setPhaseDuration(tls_id, 1e5)`) để SUMO không tự ý nhảy pha ngoài tầm kiểm soát của Python.
2. Ở mỗi bước mô phỏng `step()`:
   - Trích xuất `state = state_extractor.extract()`
   - Gọi `action = controller.select_action(state)`
   - Nếu `action.should_switch`: gọi `traci.trafficlight.setPhase(tls_id, action.target_phase)` và đặt lại `setPhaseDuration(tls_id, 1e5)`.
   - Gọi `traci.simulationStep()`.

### 4.3. Đặc tả chữ ký lớp `BaseController` (Design Spec — chưa tạo code)

```python
class BaseController(ABC):
    def __init__(self, config: dict) -> None:
        """Khởi tạo các ràng buộc an toàn (min_green, max_green, yellow_time,
        all_red_time), danh sách pha xanh/vàng và ánh xạ pha -> làn từ config."""

    def reset(self) -> None:
        """Đặt lại toàn bộ trạng thái nội bộ (FSM, bộ đếm pha, lịch sử lưu lượng)
        trước khi bắt đầu một episode/kịch bản mô phỏng mới."""

    def select_action(self, state: TrafficState) -> ControlAction:
        """Hàm công khai (Template Method):
        1. Cập nhật bộ đếm nội bộ & kiểm tra trạng thái YELLOW / ALL_RED.
        2. Thực thi ràng buộc an toàn (min_green, max_green, starvation guard).
        3. Gọi _decide_next_green_phase(state) do lớp con cài đặt.
        4. Nếu đổi pha xanh -> tự động chuyển qua pha vàng tương ứng."""

    @abstractmethod
    def _decide_next_green_phase(self, state: TrafficState) -> int:
        """Lớp con cài đặt logic chọn pha xanh tiếp theo (giữ pha hiện tại
        hoặc trả về green_phase_id khác)."""

    def get_metrics_snapshot(self) -> dict[str, int | float | dict[int, float]]:
        """Trả về thống kê nội bộ của controller khớp với benchmark_summary.csv (W1-05)
        và góp ý trên PR #1:
        - 'phase_switches' (int): tổng số lần chuyển pha xanh
        - 'avg_green_duration_s' (float): thời lượng pha xanh trung bình toàn cục (giây)
        - 'avg_green_duration_by_phase' (dict[int, float]): thời lượng xanh trung bình từng pha (giây)
        - 'total_green_time_by_phase' (dict[int, float]): tổng thời gian xanh đã cấp cho từng pha (giây)
        - 'starvation_guard_triggers' (int): số lần kích hoạt luật chống bỏ đói pha
        """
```

> **Điểm mạnh của mẫu thiết kế Template Method này:** Toàn bộ logic an toàn (`min_green`, `max_green`, chuyển qua `yellow_time`, `all_red_time`, chống bỏ đói pha) được viết **một lần duy nhất và kiểm thử kỹ** trong `BaseController`. Cả `FixedTimeController`, `AdaptiveController` (Webster / Max-Pressure) và bất kỳ controller mở rộng nào sau này (như RL) đều tự động đạt chuẩn an toàn pha đèn.

---

### 4.4. Đề xuất cấu trúc `config/controller_config.yaml` (phối hợp Lộc & Tùng)

```yaml
controller:
  type: "adaptive"                  # "fixed_time" | "adaptive"
  tls_id: "J0"                      # ID nút giao trong intersection.net.xml (Tùng chốt)

  # Ràng buộc an toàn pha đèn (áp dụng cho mọi controller)
  safety:
    min_green: 10.0                 # giây
    max_green: 60.0                 # giây
    yellow_time: 3.0                # giây
    all_red_time: 0.0               # giây (0 nếu .tll.xml không có pha all-red)
    max_wait_without_green: 120.0   # giây (chống bỏ đói pha)

  # Khai báo pha & ánh xạ làn (cập nhật khớp 100% với sumo_env/network/*.tll.xml)
  phases:
    green_phases: [0, 2, 4, 6]
    yellow_map:
      0: 1
      2: 3
      4: 5
      6: 7
    all_red_phase: null             # đặt phase_id nếu all_red_time > 0
    incoming_lanes:
      0: ["N2J_0", "N2J_1", "S2J_0", "S2J_1"]   # ví dụ placeholder
      2: ["N2J_2", "S2J_2"]
      4: ["E2J_0", "E2J_1", "W2J_0", "W2J_1"]
      6: ["E2J_2", "W2J_2"]
    outgoing_lanes:                 # tùy chọn cho Max-Pressure
      0: ["J2S_0", "J2S_1", "J2N_0", "J2N_1"]
      2: ["J2E_2", "J2W_2"]
      4: ["J2W_0", "J2W_1", "J2E_0", "J2E_1"]
      6: ["J2S_2", "J2N_2"]

  # Tham số Fixed-Time Baseline (W2-02)
  fixed_time:
    green_durations:
      0: 30.0
      2: 15.0
      4: 30.0
      6: 15.0

  # Tham số Adaptive Controller (W2-04 & tinh chỉnh W3-02)
  adaptive:
    strategy: "max_pressure"        # "webster" | "max_pressure" | "hybrid"

    webster:
      saturation_flow_veh_per_s: 0.50   # ~1800 veh/h/lane
      lost_time_per_phase_s: 4.0
      min_cycle_s: 40.0
      max_cycle_s: 120.0
      max_flow_ratio_cap: 0.85          # chặn biên tránh Y -> 1
      rolling_window_s: 120.0
      ema_alpha: 0.3

    max_pressure:
      downstream_weight: 0.5            # beta: 0.0 nếu bỏ qua làn ra
      switch_threshold: 2.0             # delta P chống nhấp nháy pha
      waiting_time_weight: 0.05         # trọng số phụ ưu tiên xe chờ lâu

  # Trọng số hàm mục tiêu để tinh chỉnh siêu tham số (W3-02)
  objective:
    w_waiting_time: 0.40
    w_queue_length: 0.30
    w_travel_time: 0.20
    w_throughput: 0.10
```

---

## 5. Kế hoạch Kiểm thử Đơn vị (`tests/test_controllers/` — phối hợp Lộc `W2-06`)

Các nhóm test case bắt buộc phải đạt **100% pass** trước khi tích hợp End-to-End (`W3-01`):

1. **An toàn pha đèn (`BaseController`):**
   - Không chuyển pha khi `elapsed_phase_time < min_green` dù pha khác có hàng đợi rất lớn.
   - Bắt buộc chuyển pha khi `elapsed_phase_time >= max_green` và có pha khác đang có xe chờ.
   - Luôn đi qua đúng pha vàng `yellow_map[current_green]` đủ `yellow_time` giây trước khi bật `next_green`.
   - Kích hoạt chống bỏ đói pha khi một pha có xe chờ vượt `max_wait_without_green`.
2. **Đúng đắn toán học (`WebsterOptimizer`):**
   - Lưu lượng bằng $0$ ($Y = 0$) không gây lỗi `ZeroDivisionError`, trả về `min_green`.
   - Quá bão hòa ($Y = 0.95$, $Y = 1.2$) không sinh chu kỳ âm hoặc vô cực, luôn nằm trong `[min_cycle_s, max_cycle_s]`.
   - Lưu lượng bất đối xứng (Bắc–Nam gấp 3 lần Đông–Tây) phân bổ thời gian xanh Bắc–Nam lớn hơn rõ rệt.
3. **Đúng đắn toán học (`MaxPressure`):**
   - Chọn đúng pha có áp lực lớn nhất khi chênh lệch vượt `switch_threshold`.
   - Giữ nguyên pha hiện tại khi chênh lệch áp lực nhỏ hơn `switch_threshold` (không dao động).
   - Khi hạ lưu bị ùn (`outgoing_lane_queues` cao, `downstream_weight > 0`), áp lực pha tương ứng giảm hợp lý.
4. **Tính lặp lại (`reset()`):**
   - Gọi `reset()` đưa toàn bộ trạng thái nội bộ về sạch như mới khởi tạo.

---

## 6. Bảng Chốt Nhanh Với Nhóm (Sign-off Checklist cho `W1-01` → `W1-04`)

Đề nghị cả nhóm xác nhận 5 điểm sau để Quân đóng băng và code `src/controllers/base_controller.py`:

| # | Câu hỏi cần chốt | Người xác nhận | Đề xuất của Quân | Trạng thái |
| :-: | :--- | :--- | :--- | :---: |
| 1 | Kiểu điều khiển vòng lặp TraCI: **Step-based mỗi 1 giây** (`select_action(state)` trả `ControlAction`) có khớp với thiết kế `sumo_runner.py` không? | **Nguyễn Quang Vinh** | Dùng Step-based `dt = 1s`, runner set duration lớn (`1e5`) để Python chủ động đổi pha | Chờ xác nhận |
| 2 | `StateExtractor` (`W2-03`) có cung cấp đủ các trường bắt buộc trong `TrafficState` (và có thể thêm `lane_arrivals` cho Webster) không? | **Nguyễn Quang Vinh** | Dùng `@dataclass TrafficState` như Mục 4.1 | Chờ xác nhận |
| 3 | Nút giao 4 hướng (`W1-03`) dùng **4 pha xanh** (tách rẽ trái) hay **2 pha xanh**, có pha `All-Red` không, và quy ước đặt tên `tls_id` / làn như thế nào? | **Chu Thanh Tùng** | Khuyến nghị 4 pha xanh (0/2/4/6) + vàng (1/3/5/7), nạp qua YAML | Chờ xác nhận |
| 4 | Cấu trúc khóa trong `config/controller_config.yaml` (Mục 4.4) có khớp với `config_loader.py` (`W1-02`) không? | **Lê Văn Trần Lộc** | Dùng YAML lồng nhau theo Mục 4.4 | Chờ xác nhận |
| 5 | 4 KPI chuẩn (`avg_waiting_time_s`, `avg_queue_length_veh`, `avg_travel_time_s`, `throughput_veh_per_h`), `objective_score` và các trường `get_metrics_snapshot()` (`phase_switches`, `avg_green_duration_s`, `avg_green_duration_by_phase`, `total_green_time_by_phase`, `starvation_guard_triggers`) có khớp với `W1-05` / `W3-04` không? | **Bùi Quang Long** | Đã xác nhận OK trên PR #1 & đồng bộ 100% với `docs/architecture/vision_and_kpi_schema.md` (`W1-05`) | Đã xác nhận (PR #1 & W1-05) |
