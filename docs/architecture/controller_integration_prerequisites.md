# Điều Kiện Tích Hợp Module Điều Khiển Đèn Tín Hiệu (`W1-04` → `W2-02` / `W2-04` / `W3-01`)

- **Liên quan:** `W1-04` (`BaseController`) → `W2-02` (`FixedTimeController`), `W2-04` (`AdaptiveController` + `Optimization`), `W3-01` (Tích hợp End-to-End)
- **Nhánh:** `feat/adaptive-controller`
- **Người tổng hợp:** Đào Duy Quân
- **Ngày cập nhật:** `2026-12-25`
- **Mục đích:** Ghi rõ các điều kiện **đã đáp ứng** và **chưa đáp ứng** trên `main` (`91571d5`) để cả nhóm phối hợp gỡ chặn trước khi chạy mô phỏng SUMO thực tế.

---

## 1. Điều kiện ĐÃ đáp ứng (`W1-04`)

- **Tài liệu thiết kế & hợp đồng:** [algorithm_design_and_controller_contract.md](algorithm_design_and_controller_contract.md) đã merge vào `main` (PR #1).
- **Lõi `BaseController` & kiểm thử offline:**
  - `src/controllers/base_controller.py`, `src/controllers/__init__.py`
  - `tests/test_controllers/test_base_controller.py` — **11/11 unit test offline pass**, `black --check` và `flake8` **0 lỗi**.
  - Không import `traci`/`libsumo`, chạy độc lập với cả `TraCI` (GUI) lẫn `Libsumo` (benchmark).
  - Hỗ trợ tương thích song song `TrafficState.from_dict()` (`elapsed_phase_time` / `phase_elapsed`, `lane_queues` fallback `queue_by_direction`) và `decide()` theo `architecture.md` §5.4.
- **Đồng bộ KPI & snapshot với Bùi Quang Long (`W1-05`):**
  - 4 cột KPI có đơn vị: `avg_waiting_time_s`, `avg_queue_length_veh`, `avg_travel_time_s`, `throughput_veh_per_h` và đầu ra `objective_score`.
  - 5 trường `BaseController.get_metrics_snapshot()`: `phase_switches`, `avg_green_duration_s`, `avg_green_duration_by_phase`, `total_green_time_by_phase`, `starvation_guard_triggers`.

---

## 2. Các điều kiện CHƯA đáp ứng được (chặn chạy SUMO thực & tích hợp Tuần 2–3)

### Bảng tổng quan

| # | Mã CV | Phụ trách | File / Artifact còn thiếu trên `main` | Mức ảnh hưởng tới `src/controllers/` & `src/optimization/` |
| :-: | :--- | :--- | :--- | :--- |
| 1 | `W1-03` | Chu Thanh Tùng | `sumo_env/network/intersection.net.xml`, `.tll.xml`, `sumo_env/configs/sim.sumocfg` | Chưa có `tls_id`, chỉ số pha thực và danh sách ID làn vào/ra thực tế |
| 2 | `W1-02` | Lê Văn Trần Lộc | `config/controller_config.yaml`, `config/simulation_config.yaml`, `src/utils/config_loader.py` | Chưa kiểm thử nạp cấu hình thực từ file YAML |
| 3 | `W1-06`, `W2-03` | Nguyễn Quang Vinh | `src/simulation/sumo_runner.py`, `src/simulation/state_extractor.py`, `src/simulation/env_wrapper.py` | Chưa có vòng lặp TraCI và nguồn dữ liệu trạng thái real-time |
| 4 | `W1-01` vs `W1-04` | Nguyễn Quang Vinh & Chu Thanh Tùng | Chưa chốt thống nhất 3 điểm chênh lệch giữa `architecture.md` và `W1-04` | Rủi ro lệch giao diện khi ghép nối End-to-End (`W3-01`) |
| 5 | `W2-01` | Chu Thanh Tùng | `sumo_env/routes/*.rou.xml` (4+ kịch bản) | Chưa có luồng xe để chạy thử `FixedTimeController` (`W2-02`) và `AdaptiveController` (`W2-04`) |
| 6 | `W2-02`, `W2-04` | Đào Duy Quân | `fixed_time_controller.py`, `adaptive_controller.py`, `webster_optimizer.py`, `max_pressure.py`, `objective.py` | Thuộc phạm vi Tuần 2 — có thể code offline trước, nghiệm thu sau khi mục 1–5 sẵn sàng |

### Chi tiết 6 nhóm điều kiện chưa đáp ứng

1. **Mạng lưới SUMO 4 hướng (`W1-03` — Chu Thanh Tùng)**
   - Chưa có `sumo_env/network/intersection.net.xml`, `.tll.xml` và `sumo_env/configs/sim.sumocfg` trên `main`.
   - Hiện tại các unit test của `BaseController` đang dùng ID giả lập (`tls_id="J0"`, `N2J_0`, `S2J_0`, ...). Cần mạng lưới thật để xác nhận chính xác `tls_id`, chỉ số pha xanh/vàng và ánh xạ `incoming_lanes` / `outgoing_lanes` cho từng pha.

2. **Cấu hình YAML & Config Loader (`W1-02` — Lê Văn Trần Lộc)**
   - Chưa có `config/controller_config.yaml`, `config/simulation_config.yaml` và `src/utils/config_loader.py` trên `main`.
   - Chưa thể kiểm thử end-to-end việc nạp tham số thật từ YAML (mẫu cấu trúc đề xuất đã có ở Mục 4.4 trong [algorithm_design_and_controller_contract.md](algorithm_design_and_controller_contract.md)).

3. **Vòng lặp SUMO-TraCI & StateExtractor (`W1-06`, `W2-03` — Nguyễn Quang Vinh)**
   - Chưa có `src/simulation/sumo_runner.py`, `src/simulation/state_extractor.py` và `src/simulation/env_wrapper.py`.
   - `BaseController` đã tách khỏi `traci`/`libsumo`, nhưng cần `SumoRunner` gọi `select_action(state)` (hoặc `decide(state_dict)`) mỗi bước thời gian và thực thi `setPhase()` / `setPhaseDuration()`.

4. **3 điểm chênh lệch giao diện giữa `architecture.md` (`W1-01`) và `W1-04` cần chốt chính thức**
   - **Tách dữ liệu theo làn vs gom 4 hướng:** `architecture.md` §5.3 mới đặc tả `queue_by_direction` (`N/S/E/W`), chưa tách làn đi thẳng vs rẽ trái cho mô hình 4 pha xanh. Cần `StateExtractor` cung cấp `lane_queues` (và ưu tiên bổ sung `lane_arrivals` cho **Dynamic Webster**, `outgoing_lane_queues` cho **Max-Pressure**). *(Lưu ý: `BaseController` đã có fallback `queue_by_direction`, nhưng dùng dữ liệu gộp hướng sẽ không phân biệt được nhu cầu rẽ trái vs đi thẳng).*
   - **Chữ ký gọi controller:** `architecture.md` §4 ghi `select_action(state_dict, current_phase, elapsed_time)`, trong khi §5.4 ghi `decide(state: dict) -> dict` (`{"action": "KEEP"|"SWITCH", "next_phase": int, "green_duration": float}`). Cần thống nhất 1 chuẩn gọi chính thức (`BaseController` hiện hỗ trợ sẵn cả hai).
   - **Đánh số pha & trách nhiệm chèn pha vàng 3s:** `architecture.md` đánh số pha xanh `0..3`, còn cấu hình `.tll.xml` chuẩn SUMO thường đánh `0, 2, 4, 6` (xanh) và `1, 3, 5, 7` (vàng). Cần chốt rõ `BaseController` (`manage_yellow_internally: true`) hay `SumoRunner` (`manage_yellow_internally: false`) đảm nhận chèn pha vàng 3 giây.

5. **Kịch bản lưu lượng `.rou.xml` (`W2-01` — Chu Thanh Tùng)**
   - Chưa có các file `.rou.xml` cho 4+ kịch bản (`low`, `normal`, `peak`, `asymmetric`, `dynamic_flow`, `video_real`) để chạy nghiệm thu `FixedTimeController` (`W2-02`) và `AdaptiveController` (`W2-04`) trên SUMO.

6. **Các module thuật toán Tuần 2 (`W2-02`, `W2-04` — Đào Duy Quân)**
   - Chưa triển khai: `src/controllers/fixed_time_controller.py`, `src/controllers/adaptive_controller.py`, `src/optimization/webster_optimizer.py`, `src/optimization/max_pressure.py`, `src/optimization/objective.py`.
   - Có thể code và kiểm thử đơn vị **offline** trước dựa trên `BaseController`, nhưng chỉ chạy nghiệm thu tích hợp trên SUMO sau khi các mục 1–5 hoàn tất.

> **Ghi chú thêm về nhánh `main`:**
> - Nhánh `feat/long-w1-05-vision-and-kpi-schema` (`W1-05` của Bùi Quang Long) hiện chưa merge vào `main`, và tên cột `traffic_counts.csv` trong `architecture.md` §5.1 (`time_interval_start`, `time_interval_end`) đang lệch với `W1-05` (`time_bin_start_s`, `time_bin_end_s`). Cần Vinh/Long/Tùng chốt trước khi chạy pipeline Video → SUMO.
> - Trên `main` đang có file lock tạm `docs/plans/~$KeHoach_DoAn_4Tuan.xlsx` (commit `91571d5`), nên xóa khỏi repo và thêm `~$*.xlsx` vào `.gitignore`.

---

## 3. Checklist gỡ chặn cho nhóm

- [ ] **Chu Thanh Tùng (`W1-03`, `W2-01`):**
  - [ ] Đẩy `sumo_env/network/intersection.net.xml`, `.tll.xml`, `sumo_env/configs/sim.sumocfg` lên repo.
  - [ ] Chốt `tls_id`, chỉ số pha xanh/vàng (có `All-Red` hay không) và ánh xạ `incoming_lanes` / `outgoing_lanes`.
  - [ ] Sinh bộ kịch bản `sumo_env/routes/*.rou.xml` (`low`, `normal`, `peak`, `asymmetric`).
- [ ] **Lê Văn Trần Lộc (`W1-02`):**
  - [ ] Đẩy `config/controller_config.yaml`, `config/simulation_config.yaml`, `src/utils/config_loader.py` lên repo khớp Mục 4.4 của `W1-04`.
- [ ] **Nguyễn Quang Vinh (`W1-06`, `W2-03` & review `main`):**
  - [ ] Xác nhận `StateExtractor` cung cấp `lane_queues` tách làn (và khả năng thêm `lane_arrivals`, `outgoing_lane_queues`).
  - [ ] Chốt chữ ký gọi chính thức (`select_action` hay `decide`) và nơi quản lý pha vàng 3s (`manage_yellow_internally`).
  - [ ] Đẩy `src/simulation/sumo_runner.py`, `src/simulation/state_extractor.py`, `src/simulation/env_wrapper.py`.
  - [ ] Dọn file lock tạm `docs/plans/~$KeHoach_DoAn_4Tuan.xlsx` và thêm `~$*.xlsx` vào `.gitignore`.
- [ ] **Đào Duy Quân (`W2-02`, `W2-04`):**
  - [ ] Triển khai `FixedTimeController`, `WebsterOptimizer`, `MaxPressure`, `AdaptiveController`, `objective.py` + unit tests offline.
  - [ ] Cập nhật `config/controller_config.yaml` theo đúng `tls_id`, phase ID và lane ID thật sau khi Tùng & Lộc merge.
