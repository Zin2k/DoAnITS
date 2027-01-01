# Điều Kiện Tích Hợp Module Điều Khiển Đèn Tín Hiệu (`W1-04` → `W2-02` / `W2-04` / `W3-01`)

- **Liên quan:** `W1-04` (`BaseController`) → `W2-02` (`FixedTimeController`), `W2-04` (`AdaptiveController` + `Optimization`), `W3-01` (Tích hợp End-to-End)
- **Nhánh đồng bộ:** `main` (`def2bfd`) / `feat/adaptive-controller`
- **Người tổng hợp:** Đào Duy Quân
- **Ngày cập nhật:** `2027-01-01`
- **Mục đích:** Theo dõi trạng thái đồng bộ hợp đồng (contract) trên `main` trước khi triển khai và tích hợp các module Tuần 2–3.

> **Hướng dẫn cho AI Agent (bắt buộc sau khi `git pull`):** Trước khi sửa code hoặc thực hiện task mới, hãy quét và đọc mọi file `.md` mới nhất trong `docs/` và đối chiếu các mục bên dưới với module của thành viên đang làm việc. **Nếu tất cả điều kiện cho module đó đã đáp ứng** thì bỏ qua và tiến hành làm. **Nếu còn điều kiện chưa đáp ứng hoặc bị lệch contract/schema/đường dẫn**, phải dừng lại và báo rõ từng mục đó cho người dùng biết trước khi code (xem thêm `AGENTS.md` ở thư mục gốc repo).

---

## 1. Trạng thái hợp nhất Tuần 1 trên `main` (`def2bfd`)

Toàn bộ sản phẩm **Tuần 1 (`W1-01` → `W1-06`)** của cả 5 thành viên đã được **Leader Nguyễn Quang Vinh** merge vào `main` và đồng bộ hàm tại commit `def2bfd`:

| Mã CV | Phụ trách | Thành phần đã có trên `main` (`def2bfd`) | Trạng thái |
| :--- | :--- | :--- | :---: |
| `W1-01` | Nguyễn Quang Vinh | `docs/architecture/architecture.md` | ✅ Đã merge `main` |
| `W1-02` | Lê Văn Trần Lộc | `config/controller_config.yaml`, `config/simulation_config.yaml` *(đã sửa trỏ `sim.sumocfg`)*, `src/utils/config_loader.py`, `logger.py`, `metrics.py` *(đã đồng bộ 4 key KPI chuẩn)*, `tests/test_utils/`, `tests/test_integration/` | ✅ Đã merge & đồng bộ |
| `W1-03` | Chu Thanh Tùng | `sumo_env/network/intersection.net.xml`, `.nod/.edg/.con/.tll.xml` (`J0`, 12 làn, vàng `1/3/5/7` 3s + All-Red `8/9/10/11` 1s), `detectors.add.xml` (`e1_`/`e2_`), `sumo_env/configs/sim.sumocfg`, `sumo_env/routes/test.rou.xml` | ✅ Đã merge `main` |
| `W1-04` | Đào Duy Quân | `docs/architecture/algorithm_design_and_controller_contract.md`, `src/controllers/base_controller.py`, `tests/test_controllers/test_base_controller.py`, `AGENTS.md` | ✅ Đã merge `main` |
| `W1-05` | Bùi Quang Long | `docs/architecture/vision_and_kpi_schema.md`, `src/vision/*`, `data/processed/traffic_counts.csv`, `experiments/notebooks/eda_analysis.ipynb`, `outputs/charts/*` | ✅ Đã merge `main` |
| `W1-06` | Nguyễn Quang Vinh | `src/simulation/sumo_runner.py` (`PHASE_HOLD_DURATION_S = 1e5`, gọi `controller.select_action(state)` → `ControlAction`, `build_basic_state()` cung cấp `lane_queues`, `lane_vehicle_counts`, `lane_waiting_times` tách từng làn) | ✅ Đã merge & khớp `W1-04` |

**Các tồn đọng Tuần 1 đã được giải quyết hoàn toàn ở commit `def2bfd`:**
- ✅ 3 điểm chênh lệch trước đây giữa `architecture.md` và `W1-04` đã được chốt đồng nhất trong `SumoRunner`: gọi `select_action(state)` → `ControlAction`, cung cấp dữ liệu tách theo làn (`lane_queues`), và giữ `PHASE_HOLD_DURATION_S = 1e5` để `BaseController` quản lý pha vàng 3s + All-Red 1s.
- ✅ `config/simulation_config.yaml` đã trỏ đúng `sumo_env/configs/sim.sumocfg`.
- ✅ `src/utils/metrics.py` đã xuất đúng 4 key KPI chuẩn: `avg_waiting_time_s`, `avg_queue_length_veh`, `avg_travel_time_s`, `throughput_veh_per_h`.
- ✅ Đã thêm `.gitignore` và xóa file lock tạm `docs/plans/~$KeHoach_DoAn_4Tuan.xlsx`.

---

## 2. Đánh giá điều kiện cho các task Tuần 2 của Đào Duy Quân

| Mã CV | Nhiệm vụ | Mức độ sẵn sàng | Điều kiện đã đủ | Điều kiện còn chờ từ nhóm |
| :--- | :--- | :---: | :--- | :--- |
| **`W2-02`** | `src/controllers/fixed_time_controller.py` | **✅ Đã hoàn thành trên `feat/adaptive-controller`** | Đã code `FixedTimeController`, pass unit test offline & smoke-test chạy SUMO thật 200 bước qua `SumoRunner` + `sim.sumocfg` + `config/controller_config.yaml` | Chờ Vinh merge `chuthanhtung` (`W2-01`) vào `main` để chạy xác nhận thêm trên đủ 4 file `low`/`normal`/`high`/`asymmetric` |
| **`W2-04`** | `adaptive_controller.py`, `webster_optimizer.py`, `max_pressure.py`, `objective.py` | **✅ Đã hoàn thành trên `feat/adaptive-controller`** | Đã code đầy đủ 3 chiến lược (`max_pressure`, `webster`, `hybrid`) + `objective.py`, pass 46/46 pytest gồm 3 bài smoke-test chạy SUMO thật qua `SumoRunner` + fallback khi chưa có `lane_arrivals` / `outgoing_lane_queues` | Khi Vinh xong `StateExtractor` (`W2-03`) bổ sung `lane_arrivals` (`e1_`) và `outgoing_lane_queues`, thuật toán tự tận dụng ngay mà không cần sửa code |

---

## 3. Các hạng mục Tuần 2 còn thiếu trên `main` (Checklist phối hợp)

- [x] **Chu Thanh Tùng (`W2-01` — đã xong trên nhánh `chuthanhtung` `bcee0ad`, chờ Vinh merge vào `main`):**
  - [x] Code `src/traffic_flow/flow_generator.py`, `src/traffic_flow/scenarios.py`.
  - [x] Sinh 5 bộ `.rou.xml` (`low`, `normal`, `high`, `asymmetric`, `camera`). *(Lưu ý nhỏ: thống nhất tên kịch bản cao điểm `high` vs `peak` với Long trước `W3-04`.)*
- [ ] **Nguyễn Quang Vinh (`W2-03` & dọn repo nhỏ):**
  - [ ] Merge nhánh `chuthanhtung` (`W2-01`) và `feat/adaptive-controller` (`W2-02`, `W2-04` + `AGENTS.md`) vào `main`.
  - [ ] Code `src/simulation/state_extractor.py` & `src/simulation/env_wrapper.py` (ưu tiên xuất `lane_arrivals` từ detector `e1_` và `outgoing_lane_queues` cho 12 làn ra `J2N/J2E/J2S/J2W`).
  - [ ] *(Dọn dẹp nhỏ)* Gỡ 2 file bytecode đã lỡ commit trước `.gitignore`: `git rm --cached -r src/simulation/__pycache__`.
- [x] **Đào Duy Quân (`W2-02`, `W2-04` — Điều phối Tuần 2):**
  - [x] Triển khai `src/controllers/fixed_time_controller.py` (`W2-02`) + unit tests + smoke-test trực tiếp với `SumoRunner`.
  - [x] Triển khai `src/optimization/webster_optimizer.py`, `max_pressure.py`, `objective.py` và `src/controllers/adaptive_controller.py` (`W2-04`) + unit tests + smoke-test với `SumoRunner` (46/46 pytest pass).

> **Lưu ý môi trường Windows + SUMO:** Khi chạy `SumoRunner` trong thư mục chứa dấu tiếng Việt trên Windows, luôn truyền đường dẫn tương đối thuần ASCII (`sumo_env/configs/sim.sumocfg`) từ thư mục gốc dự án để tránh lỗi ANSI codepage của CLI `sumo.exe`.
- [ ] **Bùi Quang Long (`W2-05`):**
  - [ ] Hoàn thiện `src/vision/video_detector.py`, `vehicle_counter.py`, cập nhật `data/processed/traffic_counts.csv` theo tọa độ vạch `E` mới và pipeline log KPI.
- [ ] **Lê Văn Trần Lộc (`W2-06`):**
  - [ ] Mở rộng bộ kiểm thử `tests/test_controllers/test_controllers.py` và `tests/test_simulation/test_env.py` (phối hợp với Quân & Vinh).
