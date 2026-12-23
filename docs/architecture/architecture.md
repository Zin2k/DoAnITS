# Đặc Tả Kiến Trúc Hệ Thống & Giao Diện Module (W1-01)

- **Đề tài:** Xây dựng mô phỏng tối ưu điều khiển đèn tín hiệu giao thông thích ứng theo lưu lượng phương tiện tại nút giao bốn hướng
- **Phụ trách chính:** Nguyễn Quang Vinh (Phối hợp: Cả nhóm)
- **Mục tiêu tài liệu:** Thống nhất phạm vi nút giao 4 hướng, bộ chỉ số KPI, sơ đồ kiến trúc tổng thể và giao diện (interface) giữa các module để 5 thành viên có thể phát triển song song.

---

## 1. Mục tiêu & Phạm vi hệ thống

### 1.1. Mục tiêu cốt lõi
1. Tự động trích xuất dữ liệu lưu lượng phương tiện từ video camera giao thông bằng **OpenCV + YOLO (YOLOv8)**.
2. Chuyển đổi dữ liệu đếm phương tiện (và các kịch bản giả lập) thành luồng giao thông đầu vào cho môi trường mô phỏng **SUMO**.
3. Xây dựng vòng lặp điều khiển thời gian thực qua **TraCI**, so sánh hiệu năng giữa:
   - **Bộ điều khiển cơ sở (Baseline):** Đèn chu kỳ cố định (`FixedTimeController`).
   - **Bộ điều khiển thích ứng tối ưu:** Tự động điều chỉnh thời lượng pha đèn theo mật độ/hàng đợi (`AdaptiveController` sử dụng Webster động / Max-Pressure).
4. Đánh giá định lượng qua bộ chỉ số KPI và trực quan hóa kết quả bằng biểu đồ & video SUMO-GUI.

### 1.2. Phạm vi nút giao 4 hướng
- **Cấu trúc hình học:** Ngã tư gồm 4 hướng tiếp cận: **Bắc (N)**, **Nam (S)**, **Đông (E)**, **Tây (W)**.
- **Cấu hình làn đường mỗi hướng (đề xuất chuẩn 3 làn vào / 2-3 làn ra):**
  - Làn ngoài cùng bên phải: Đi thẳng + Rẽ phải.
  - Làn giữa: Đi thẳng.
  - Làn trong cùng bên trái: Rẽ trái.
- **Loại phương tiện hỗ trợ:** Xe máy (`motorcycle`), Ô tô con (`car`), Xe buýt (`bus`), Xe tải (`truck`).
- **Hệ thống pha đèn chuẩn (4 pha chính + pha vàng chuyển tiếp):**
  - **Pha 0 (Bắc - Nam đi thẳng & rẽ phải):** Xanh cho luồng N→S và S→N (cùng rẽ phải).
  - **Pha 1 (Bắc - Nam rẽ trái):** Xanh cho luồng N→E và S→W.
  - **Pha 2 (Đông - Tây đi thẳng & rẽ phải):** Xanh cho luồng E→W và W→E (cùng rẽ phải).
  - **Pha 3 (Đông - Tây rẽ trái):** Xanh cho luồng E→S và W→N.
  - *Giữa mỗi lần chuyển pha xanh bắt buộc chèn pha vàng (3 giây) để đảm bảo an toàn giao thông.*

---

## 2. Bộ chỉ số đánh giá hiệu năng (KPI)

Toàn bộ các bộ điều khiển sẽ được đánh giá công bằng trên cùng tập kịch bản thông qua 4 chỉ số KPI chính:

| Mã KPI | Tên chỉ số | Đơn vị | Công thức / Ý nghĩa | Mục tiêu tối ưu |
| :--- | :--- | :---: | :--- | :---: |
| `avg_waiting_time` | Thời gian chờ trung bình | giây/xe | Trung bình tổng thời gian xe đứng yên (`speed < 0.1 m/s`) tại nút giao | **Giảm thiểu** |
| `avg_queue_length` | Độ dài hàng đợi trung bình | xe (hoặc mét) | Trung bình số lượng xe đang dừng chờ trên các làn tiếp cận theo từng bước thời gian | **Giảm thiểu** |
| `avg_travel_time` | Thời gian hành trình trung bình | giây/xe | Thời gian trung bình từ lúc xe vào mạng lưới đến khi thoát khỏi nút giao | **Giảm thiểu** |
| `throughput` | Thông lượng qua nút | xe/giờ (hoặc xe/lượt) | Tổng số phương tiện hoàn thành hành trình qua nút giao trong khoảng thời gian mô phỏng | **Tối đa hóa** |

---

## 3. Sơ đồ kiến trúc tổng thể

Hệ thống được thiết kế theo kiến trúc 4 tầng tách biệt, giao tiếp qua các định dạng dữ liệu chuẩn (`CSV`, `JSON`, `YAML`, `XML`):

```mermaid
flowchart LR
    subgraph T1["1. Thị giác máy tính (src/vision)"]
        V["Video Camera\n(data/raw/)"] --> CV["OpenCV + YOLOv8\nNhận diện & Đếm xe"]
        CV --> CSV["traffic_counts.csv\n(data/processed/)"]
    end

    subgraph T2["2. Sinh luồng xe (src/traffic_flow)"]
        CSV --> GEN["Flow Generator\n& Scenarios"]
        GEN --> ROU["File .rou.xml\n(sumo_env/routes/)"]
    end

    subgraph T3["3. Lõi mô phỏng & Tối ưu (src/simulation, controllers, optimization)"]
        CFG["Config YAML\n(config/)"] --> RUN["SUMO Runner\n(TraCI / Libsumo)"]
        ROU --> RUN
        NET["Mạng lưới .net.xml\n(sumo_env/network/)"] --> RUN
        RUN -- "State (Hàng đợi, Vận tốc)" --> EXT["State Extractor"]
        EXT --> CTRL["Controller\n(FixedTime / Adaptive)"]
        OPT["Optimization\n(Webster / Max-Pressure)"] <--> CTRL
        CTRL -- "Action (Giữ / Chuyển pha)" --> RUN
    end

    subgraph T4["4. Đánh giá & Trực quan (experiments, src/visualization)"]
        RUN -- "KPI Logs" --> RES["data/results/\n(.csv / .json)"]
        RES --> VIS["Matplotlib / Seaborn\n(outputs/charts/)"]
        RUN -. "SUMO-GUI" .-> VID["Video Demo\n(outputs/videos/)"]
    end
```

---

## 4. Luồng tương tác thời gian thực (Control Loop)

Biểu đồ tuần tự mô tả chu trình tương tác giữa Python (`SimulationRunner`) và SUMO trong mỗi bước mô phỏng:

```mermaid
sequenceDiagram
    participant Main as main_runner.py
    participant Sim as SumoRunner (TraCI)
    participant Ext as StateExtractor
    participant Ctrl as Controller (Adaptive/Fixed)
    participant Opt as Optimizer

    Main->>Sim: start(sumocfg_path, gui=True/False)
    loop Mỗi bước thời gian (step = 1s)
        Main->>Sim: step()
        Sim->>Ext: get_intersection_state()
        Ext-->>Main: state_dict (queue_per_lane, waiting_time, speed)
        Main->>Ctrl: select_action(state_dict, current_phase, elapsed_time)
        alt Dùng bộ điều khiển thích ứng
            Ctrl->>Opt: compute_optimal_phase_or_duration(state_dict)
            Opt-->>Ctrl: target_phase / green_duration
        end
        Ctrl-->>Main: action (KEEP_PHASE hoặc SWITCH_NEXT_PHASE)
        Main->>Sim: apply_traffic_light_action(action)
    end
    Main->>Sim: close()
    Main->>Main: export_kpi_results(data/results/)
```

---

## 5. Đặc tả giao diện các Module (Module Interfaces)

Quy ước chuẩn hóa tên lớp, hàm và kiểu dữ liệu để các thành viên ghép nối không bị xung đột:

### 5.1. Module `src/vision/` (Phụ trách: Bùi Quang Long)
- **Đầu vào:** Video `.mp4`/`.avi` trong `data/raw/` và vùng đếm (ROI/vạch đếm) cho 4 hướng `N`, `S`, `E`, `W`.
- **Đầu ra:** File `data/processed/traffic_counts.csv` theo định dạng chuẩn:
  ```csv
  time_interval_start,time_interval_end,direction,vehicle_type,count
  0,60,N,car,14
  0,60,N,motorcycle,32
  0,60,E,bus,2
  ```
- **Hàm giao diện chính:**
  - `count_vehicles_from_video(video_path: str, roi_config: dict, output_csv: str) -> pd.DataFrame`

### 5.2. Module `src/traffic_flow/` (Phụ trách: Chu Thanh Tùng)
- **Đầu vào:** File `traffic_counts.csv` (từ camera) hoặc tham số kịch bản giả lập (`low`, `normal`, `high`, `asymmetric`, `dynamic`).
- **Đầu ra:** File `.rou.xml` trong `sumo_env/routes/`.
- **Hàm giao diện chính:**
  - `csv_to_sumo_routes(csv_path: str, output_rou_path: str, seed: int = 42) -> str`
  - `generate_scenario_routes(scenario_name: str, duration_sec: int, output_rou_path: str) -> str`

### 5.3. Module `src/simulation/` (Phụ trách: Nguyễn Quang Vinh)
- **Cấu trúc `state_dict` truyền từ `StateExtractor` sang `Controller`:**
  ```python
  state_dict = {
      "sim_time": float,                  # Thời gian mô phỏng hiện tại (giây)
      "current_phase": int,               # Chỉ số pha đèn hiện tại (0..3)
      "phase_elapsed": float,             # Thời gian pha hiện tại đã chạy (giây)
      "queue_by_direction": {             # Số xe đang dừng chờ (speed < 0.1 m/s)
          "N": int, "S": int, "E": int, "W": int
      },
      "vehicle_count_by_direction": {     # Tổng số xe trên làn tiếp cận
          "N": int, "S": int, "E": int, "W": int
      },
      "waiting_time_by_direction": {      # Tổng thời gian chờ tích lũy (giây)
          "N": float, "S": float, "E": float, "W": float
      }
  }
  ```
- **Lớp chính:**
  - `SumoRunner(config: dict)`: các phương thức `start()`, `step()`, `set_phase(phase_id: int)`, `get_kpi_summary() -> dict`, `close()`.

### 5.4. Module `src/controllers/` & `src/optimization/` (Phụ trách: Đào Duy Quân)
- **Lớp cơ sở `BaseController` (`src/controllers/base_controller.py`):**
  ```python
  class BaseController(ABC):
      @abstractmethod
      def decide(self, state: dict) -> dict:
          """
          Trả về quyết định điều khiển:
          {"action": "KEEP" | "SWITCH", "next_phase": int, "green_duration": float}
          """
          pass
  ```
- **Các lớp kế thừa:**
  - `FixedTimeController(BaseController)`: Chuyển pha theo chu kỳ cố định trong `config/controller_config.yaml`.
  - `AdaptiveController(BaseController)`: Dùng `MaxPressureOptimizer` hoặc `WebsterOptimizer` từ `src/optimization/` để quyết định giữ/chuyển pha, tuân thủ ràng buộc `min_green` và `max_green`.

### 5.5. Module `config/` & `src/utils/` (Phụ trách: Lê Văn Trần Lộc)
- **`config/simulation_config.yaml`:** Đường dẫn `.sumocfg`, bước thời gian (`step_length: 1.0`), tổng thời gian chạy (`total_steps: 3600`), bật/tắt GUI.
- **`config/controller_config.yaml`:** `min_green: 10`, `max_green: 60`, `yellow_time: 3`, thời lượng pha cố định, siêu tham số thuật toán tối ưu.
- **`src/utils/`:**
  - `load_config(yaml_path: str) -> dict`
  - `get_logger(name: str) -> logging.Logger`
  - `save_kpi_results(results: list[dict], output_path: str) -> None`

---

## 6. Quy ước làm việc nhóm trên Git (Workflow)

1. Nhánh `main` luôn chứa mã nguồn ổn định đã kiểm thử.
2. Mỗi thành viên tạo nhánh riêng theo quy ước: `feat/<ten-module>` (ví dụ: `feat/vision-yolo`, `feat/adaptive-controller`, `feat/sumo-network`).
3. Trước khi đẩy code hoặc tạo Pull Request (PR), chạy `pytest` để đảm bảo không làm hỏng các module đang hoạt động.
