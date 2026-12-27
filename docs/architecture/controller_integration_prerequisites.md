# Điều Kiện Tích Hợp Module Điều Khiển Đèn Tín Hiệu (`W1-04` → `W2-02` / `W2-04` / `W3-01`)

- **Liên quan:** `W1-04` (`BaseController`) → `W2-02` (`FixedTimeController`), `W2-04` (`AdaptiveController` + `Optimization`), `W3-01` (Tích hợp End-to-End)
- **Nhánh:** `feat/adaptive-controller`
- **Người tổng hợp:** Đào Duy Quân
- **Ngày cập nhật:** `2026-12-27`
- **Mục đích:** Theo dõi trạng thái đồng bộ hợp đồng (contract) trên toàn bộ các nhánh GitHub trước khi tích hợp chạy SUMO thực tế.

> **Hướng dẫn cho AI Agent (bắt buộc sau khi `git pull`):** Trước khi sửa code hoặc thực hiện task mới, hãy đối chiếu các mục bên dưới với module của thành viên đang làm việc. **Nếu tất cả điều kiện cho module đó đã đáp ứng** thì bỏ qua và tiến hành làm. **Nếu còn điều kiện chưa đáp ứng hoặc bị lệch contract/schema/đường dẫn**, phải dừng lại và báo rõ từng mục đó cho người dùng biết trước khi code (xem thêm `AGENTS.md` ở thư mục gốc repo).

---

## 1. Trạng thái các nhánh trên GitHub (cập nhật `2026-12-27`)

| Nhánh | Mã CV / Phụ trách | Trạng thái trên GitHub | Đánh giá đồng bộ |
| :--- | :--- | :--- | :--- |
| `main` (`91571d5`) | `W1-01` (Vinh) + `W1-04` docs (Quân) | Đã merge PR #1 | Mới có `architecture.md` & `algorithm_design_and_controller_contract.md` (chưa merge nhánh Tùng, Lộc, Long, Quân) |
| `feat/sumo-network` (`c15e0bd`) | `W1-03` (Chu Thanh Tùng) | Chưa merge vào `main` | **Đạt yêu cầu `W1-03`:** nút giao `J0`, 12 làn `N2J_0..W2J_2`, cảm biến `e1_`/`e2_`, vàng `1/3/5/7` (3s) + **All-Red `8/9/10/11` (1s)**, `sim.sumocfg` |
| `levantranloc` (`54df531`) | `W1-02` (Lê Văn Trần Lộc) | **PR #2 OPEN** | **Đạt khung `W1-02`**, nhưng còn **2 lỗi chênh lệch nhỏ** (xem Mục 3.3) |
| `feat/long-w1-05-vision-and-kpi-schema` (`73b8b71`) | `W1-05` (Bùi Quang Long) | Chưa merge vào `main` | **Đạt yêu cầu `W1-05`**, đã đồng bộ KPI & 5 trường `get_metrics_snapshot()` với `W1-04` |
| `feat/adaptive-controller` | `W1-04` (Đào Duy Quân) | Đang cập nhật | **Đã nâng cấp `BaseController`** khớp `all_red_map` (`8/9/10/11`), 12 làn thật của Tùng và schema YAML PR #2 của Lộc |

---

## 2. Điều kiện ĐÃ đáp ứng & đã đồng bộ vào `BaseController` (`W1-04`)

- **Tài liệu thiết kế & hợp đồng:** [algorithm_design_and_controller_contract.md](algorithm_design_and_controller_contract.md) đã merge vào `main` (PR #1).
- **Đồng bộ với `W1-03` (`feat/sumo-network` — Chu Thanh Tùng):**
  - Mặc định `tls_id="J0"`, `green_phases=(0, 2, 4, 6)`, `yellow_map={0: 1, 2: 3, 4: 5, 6: 7}`, **`all_red_map={0: 8, 2: 9, 4: 10, 6: 11}`**.
  - Mặc định đúng 12 làn vào (`N2J_0..W2J_2`) và 12 làn ra (`J2N_0..J2W_2`) theo `intersection.con.xml` & `intersection.edg.xml`.
  - FSM hỗ trợ chuyển pha `GREEN -> YELLOW (3s) -> ALL_RED (1s) -> GREEN` theo đúng từng pha `8/9/10/11` (không dùng chung 1 pha All-Red duy nhất).
- **Đồng bộ với `W1-02` (`levantranloc` PR #2 — Lê Văn Trần Lộc):**
  - `BaseController` đọc được trực tiếp cấu trúc `config/controller_config.yaml` của Lộc (`controller.default`, top-level `fixed_time:` / `adaptive:`, các alias `green_min`, `green_max`, `yellow`, `all_red`) song song với schema lồng `controller.safety.*` của `W1-04`.
- **Đồng bộ với `W1-05` (`feat/long-w1-05-vision-and-kpi-schema` — Bùi Quang Long):**
  - 4 KPI có đơn vị (`avg_waiting_time_s`, `avg_queue_length_veh`, `avg_travel_time_s`, `throughput_veh_per_h`, `objective_score`) và 5 trường `get_metrics_snapshot()` (`phase_switches`, `avg_green_duration_s`, `avg_green_duration_by_phase`, `total_green_time_by_phase`, `starvation_guard_triggers`).
- **Tương thích `W1-01` (`architecture.md` — Nguyễn Quang Vinh):**
  - Hỗ trợ song song `TrafficState.from_dict()` (`elapsed_phase_time` / `phase_elapsed`, `lane_queues` fallback `queue_by_direction`) và `decide()` (§5.4).
- **Kiểm thử offline:** `pytest tests/test_controllers/test_base_controller.py`, `black --check`, `flake8` đều pass sạch.

---

## 3. Các điều kiện CHƯA đáp ứng (còn chặn tích hợp SUMO thực)

### 3.1. Thiếu module mô phỏng & merge `main` (Nguyễn Quang Vinh — `W1-06`, `W2-03`)
- Chưa có `src/simulation/sumo_runner.py`, `src/simulation/state_extractor.py`, `src/simulation/env_wrapper.py`.
- Chưa merge các nhánh Tuần 1 (`feat/sumo-network`, `feat/long-w1-05-vision-and-kpi-schema`, `levantranloc` PR #2, `feat/adaptive-controller`) vào `main`.
- Chưa chốt chính thức 3 điểm chênh lệch trong `architecture.md`:
  1. `StateExtractor` cung cấp `lane_queues` tách theo từng làn (và ưu tiên thêm `lane_arrivals` cho Webster, `outgoing_lane_queues` cho Max-Pressure).
  2. Chốt chữ ký gọi chính thức (`select_action(state)` hay `decide(state_dict)`).
  3. Chốt nơi quản lý pha vàng 3s + All-Red 1s (`manage_yellow_internally: true` ở `BaseController` hay `false` ở `SumoRunner`).

### 3.2. Thiếu bộ kịch bản lưu lượng (Chu Thanh Tùng — `W2-01`)
- Nhánh `feat/sumo-network` mới có `sumo_env/routes/test.rou.xml`.
- Chưa có `src/traffic_flow/flow_generator.py`, `src/traffic_flow/scenarios.py` và 4+ kịch bản `sumo_env/routes/*.rou.xml` (`low`, `normal`, `peak`, `asymmetric`, `video_real`).

### 3.3. 2 điểm lệch liên nhánh cần sửa trong PR #2 (Lê Văn Trần Lộc — `W1-02`)
1. `config/simulation_config.yaml` đang trỏ `paths.sumo_config: "sumo_env/configs/intersection.sumocfg"` → cần sửa thành **`"sumo_env/configs/sim.sumocfg"`** để khớp với `feat/sumo-network` của Tùng.
2. `src/utils/metrics.py` đang dùng key `average_waiting_time`, `average_queue_length`, `average_travel_time` → cần thống nhất sang bộ key của Long (`W1-05`) & Quân (`W1-04`): **`avg_waiting_time_s`, `avg_queue_length_veh`, `avg_travel_time_s`, `throughput_veh_per_h`**.

### 3.4. Các module thuật toán Tuần 2 (Đào Duy Quân — `W2-02`, `W2-04`)
- Chưa triển khai: `src/controllers/fixed_time_controller.py` (`W2-02`), `src/controllers/adaptive_controller.py`, `src/optimization/webster_optimizer.py`, `src/optimization/max_pressure.py`, `src/optimization/objective.py` (`W2-04`).
- Hiện đã đủ contract để code và test offline ngay (và chạy kiểm thử SUMO ngay khi `feat/sumo-network` merge vào `main`).

> **Ghi chú dọn dẹp `main`:** Vẫn còn file lock tạm `docs/plans/~$KeHoach_DoAn_4Tuan.xlsx` (commit `91571d5`) — nên xóa và thêm `~$*.xlsx` vào `.gitignore`.

---

## 4. Checklist gỡ chặn tiếp theo

- [ ] **Nguyễn Quang Vinh (`W1-06`, `W2-03` & review `main`):**
  - [ ] Merge `feat/sumo-network`, `feat/long-w1-05-vision-and-kpi-schema`, PR #2 (sau khi Lộc sửa 2 điểm), và `feat/adaptive-controller` vào `main`.
  - [ ] Đẩy `src/simulation/sumo_runner.py`, `src/simulation/state_extractor.py`, `src/simulation/env_wrapper.py`.
  - [ ] Xác nhận `lane_queues` (và `lane_arrivals` / `outgoing_lane_queues`), `select_action` vs `decide`, và `manage_yellow_internally`.
  - [ ] Xóa file lock tạm `docs/plans/~$KeHoach_DoAn_4Tuan.xlsx`.
- [ ] **Lê Văn Trần Lộc (PR #2 — `W1-02`, `W2-06`):**
  - [ ] Sửa `sumo_config` trong `config/simulation_config.yaml` thành `sumo_env/configs/sim.sumocfg`.
  - [ ] Đồng bộ tên KPI trong `src/utils/metrics.py` với `W1-05` / `W1-04`.
  - [ ] Phối hợp viết/chạy unit test Tuần 2 (`W2-06`).
- [ ] **Chu Thanh Tùng (`W2-01`):**
  - [ ] Xây dựng `flow_generator.py`, `scenarios.py` và sinh 4+ bộ `.rou.xml`.
- [ ] **Đào Duy Quân (`W2-02`, `W2-04` — Điều phối Tuần 2):**
  - [ ] Code `src/controllers/fixed_time_controller.py` (`W2-02`) + unit tests.
  - [ ] Code `src/optimization/webster_optimizer.py`, `max_pressure.py`, `objective.py` và `src/controllers/adaptive_controller.py` (`W2-04`) + unit tests.
