# Đặc Tả Pipeline Dữ Liệu Video (OpenCV + YOLO) & Schema KPI Benchmark (`W1-05`)

- **Đề tài:** Xây dựng mô phỏng tối ưu điều khiển đèn tín hiệu giao thông thích ứng theo lưu lượng phương tiện tại nút giao bốn hướng (`DoAnITS`)
- **Mã công việc:** `W1-05` (Tuần 1, Ngày 4–7)
- **Phụ trách chính:** Bùi Quang Long (`src/vision/`, `data/`, `experiments/`, `src/visualization/`, `outputs/`)
- **Phối hợp trực tiếp:** Lê Văn Trần Lộc (`src/utils/metrics.py`, `config/`), Chu Thanh Tùng (`src/traffic_flow/flow_generator.py`), Nguyễn Quang Vinh (`src/simulation/`), Đào Duy Quân (`src/controllers/`, `src/optimization/`)
- **Trạng thái:** `PROPOSAL v1.0` — Chờ nhóm xác nhận các mục ở **Phần 7** trước khi chốt code `W2-05`, `W2-01` và `W3-04`.

---

## 1. Mục tiêu & Luồng dữ liệu End-to-End

Tài liệu này khóa chuẩn giao tiếp dữ liệu cho hai đầu cầu quan trọng nhất của hệ thống:
1. **Đầu vào mô phỏng (Vision → Traffic Flow):** Chuẩn file `data/processed/traffic_counts.csv` xuất từ module nhận diện video (`src/vision/`) để Chu Thanh Tùng (`W2-01`) chuyển đổi trực tiếp sang file lộ trình `.rou.xml` của SUMO.
2. **Đầu ra đánh giá (Simulation → Benchmark & Visualization):** Chuẩn bảng tổng hợp `data/results/benchmark_summary.csv` và log chuỗi thời gian `data/results/step_metrics_<run_id>.csv` để đồng bộ với `metrics.py` (Lộc), `objective.py` & `BaseController.get_metrics_snapshot()` (Quân), `SumoRunner` (Vinh) và `plot_metrics.py` (Long).

```mermaid
flowchart LR
    VID["Video giao thông<br/>(data/raw/*.mp4)"] --> VIS["OpenCV + YOLOv8n + ByteTrack<br/>(Colab GPU / src/vision/)"]
    VIS -->|"traffic_counts.csv"| FLOW["FlowGenerator<br/>(src/traffic_flow/, Tùng)"]
    FLOW -->|".rou.xml"| SUMO["SUMO + SumoRunner<br/>(src/simulation/, Vinh)"]
    CTRL["BaseController<br/>(src/controllers/, Quân)"] <--> SUMO
    SUMO --> MET["Metrics & Logger<br/>(src/utils/metrics.py, Lộc)"]
    MET -->|"benchmark_summary.csv<br/>step_metrics_*.csv"| BENCH["Benchmark & Plot<br/>(experiments/, src/visualization/, Long)"]
    BENCH --> OUT["Biểu đồ & Video Demo<br/>(outputs/charts/, outputs/videos/)"]
```

---

## 2. Quy ước nhận diện video (OpenCV + YOLOv8) & Quy trình chạy Colab

### 2.1. Chiến lược thực thi mô hình
- **Chạy model suy luận (YOLOv8n + ByteTrack):** Thực hiện trên **Google Colab (GPU T4)** thông qua `experiments/notebooks/eda_analysis.ipynb` (hoặc script tương thích Colab) nhằm đảm bảo tốc độ xử lý cao, không phụ thuộc GPU trên máy cá nhân.
- **Xử lý nhẹ cục bộ (`src/vision/`):** Kiểm định schema, cấu hình vạch đếm, đọc metadata video, hậu xử lý và tổng hợp CSV chạy nhẹ trên Python 3.10+.

### 2.2. Ánh xạ lớp phương tiện COCO → Đồ án ITS / SUMO (`vType`)

YOLOv8 pretrained trên tập COCO có 80 lớp; hệ thống chỉ lọc **4 lớp phương tiện cơ giới** tương ứng trực tiếp với các loại xe trong SUMO:

| COCO Class ID | Nhãn COCO | Giá trị chuẩn `vehicle_type` (CSV & SUMO `vType`) | Ghi chú |
| :---: | :--- | :--- | :--- |
| `3` | `motorcycle` | `motorcycle` | Xe máy (hệ số quy đổi PCU nhỏ, tăng tốc nhanh) |
| `2` | `car` | `car` | Ô tô con / bán tải / minivan |
| `5` | `bus` | `bus` | Xe buýt |
| `7` | `truck` | `truck` | Xe tải |

> *Ghi chú:* Các đối tượng khác (`person`, `bicycle`, `traffic light`...) bị bỏ qua ở bước đếm lưu lượng phương tiện cơ giới. Ngưỡng tin cậy mặc định đề xuất: `conf = 0.25`, `iou = 0.45`, kích thước đầu vào `imgsz = 640`.

### 2.3. Cơ chế đếm xe theo hướng nút giao (`N`, `S`, `E`, `W`)
- Mỗi hướng tiếp cận vào nút giao được gán một **đoạn vạch đếm** `(x1, y1) -> (x2, y2)` đặt tại vạch dừng / vạch người đi bộ của làn đi vào.
- Kết hợp bộ theo dõi đa đối tượng (**ByteTrack** tích hợp sẵn trong `ultralytics`) để gán `track_id` duy nhất cho từng phương tiện.
- Một phương tiện chỉ được cộng `+1` vào hướng `d` **tối đa một lần** khi tâm đáy bounding box (`(cx, y2)`) cắt ngang vạch đếm của hướng `d` theo chiều **từ ngoài đi vào tâm nút giao** (chống đếm trùng khi xe dừng chờ đèn đỏ và loại bỏ xe đi ngược chiều thoát khỏi nút giao).

---

## 3. Schema 1 — Dữ liệu đếm lưu lượng (`data/processed/traffic_counts.csv`)

### 3.1. Đặc tả các cột (chốt với Chu Thanh Tùng `W2-01`)

| Tên cột | Kiểu dữ liệu | Bắt buộc | Miền giá trị / Đơn vị | Ý nghĩa |
| :--- | :---: | :---: | :--- | :--- |
| `time_bin_start_s` | `float` | Có | `>= 0.0` (giây) | Mốc bắt đầu của khung thời gian gom nhóm (vd: `0.0`, `10.0`, `20.0`) |
| `time_bin_end_s` | `float` | Có | `> time_bin_start_s` (giây) | Mốc kết thúc khung thời gian (độ rộng khung mặc định `bin_size_s = 10.0` cho video ngắn 50s, hoặc `60.0` cho video dài) |
| `direction` | `str` | Có | `N` \| `S` \| `E` \| `W` | Hướng tiếp cận đi vào nút giao 4 hướng |
| `vehicle_type` | `str` | Có | `motorcycle` \| `car` \| `bus` \| `truck` | Loại phương tiện chuẩn hóa khớp `vType` SUMO |
| `count` | `int` | Có | `>= 0` (xe) | Số lượng phương tiện đếm được trong khung thời gian |
| `flow_veh_per_hour` | `float` | Có | `>= 0.0` (xe/giờ) | Lưu lượng quy đổi: $\text{count} \times \frac{3600}{\text{time\_bin\_end\_s} - \text{time\_bin\_start\_s}}$ (dùng trực tiếp cho `vehsPerHour` trong SUMO `<flow>`) |
| `source_video` | `str` | Có | Tên file (vd `sample_intersection.mp4`) | Truy xuất nguồn gốc dữ liệu video |

### 3.2. Quy tắc chuẩn hóa dữ liệu
1. **Định dạng Dense Grid (đầy đủ tổ hợp):** Với mỗi khung thời gian `[start, end)`, xuất đủ `4 hướng × 4 loại xe = 16 dòng` (những loại xe không xuất hiện trong khung đó ghi `count = 0`, `flow_veh_per_hour = 0.0`). Giúp `flow_generator.py` và biểu đồ EDA không phải tự nội suy khoảng trống.
2. **Thứ tự sắp xếp chuẩn:** Sắp tăng dần theo `(time_bin_start_s, direction, vehicle_type)`.
3. **File metadata đi kèm (tùy chọn):** `data/processed/traffic_counts_meta.json` lưu thông số cấu hình khi chạy (model, `conf`, `fps`, `bin_size_s`, tọa độ 4 vạch đếm, tổng thời lượng video, tốc độ suy luận FPS trên Colab).

### 3.3. Ví dụ nội dung `data/processed/traffic_counts.csv`

```csv
time_bin_start_s,time_bin_end_s,direction,vehicle_type,count,flow_veh_per_hour,source_video
0.0,10.0,E,bus,0,0.0,sample_intersection.mp4
0.0,10.0,E,car,2,720.0,sample_intersection.mp4
0.0,10.0,E,motorcycle,0,0.0,sample_intersection.mp4
0.0,10.0,E,truck,1,360.0,sample_intersection.mp4
0.0,10.0,N,bus,0,0.0,sample_intersection.mp4
0.0,10.0,N,car,3,1080.0,sample_intersection.mp4
```

---

## 4. Schema 2 — Bảng tổng hợp KPI Benchmark (`data/results/benchmark_summary.csv`)

Đồng bộ trực tiếp với **4 KPI chuẩn** trong `W1-04` (PR #1 của Đào Duy Quân) và phục vụ `run_benchmark.py` (`W3-04`) + `metrics.py` (`W1-02`).

### 4.1. Định nghĩa toán học & đơn vị 4 KPI cốt lõi

| KPI | Cột CSV | Đơn vị | Công thức tính chuẩn |
| :--- | :--- | :---: | :--- |
| Thời gian chờ trung bình | `avg_waiting_time_s` | `s/veh` | Trung bình tổng thời gian chờ tích lũy (xe có vận tốc `< 0.1 m/s`) trên tất cả các xe đã tham gia mô phỏng (hoặc lấy từ `tripinfo.xml` của SUMO: `waitingTime`). |
| Độ dài hàng đợi trung bình | `avg_queue_length_veh` | `veh` | Trung bình theo thời gian của tổng số xe đang dừng trên toàn bộ các làn vào nút giao: $\frac{1}{T}\sum_{t=1}^{T}\sum_{l \in \mathcal{L}_{\text{in}}} q_l(t)$. |
| Thời gian hành trình trung bình | `avg_travel_time_s` | `s/veh` | Trung bình thời gian từ lúc xe xuất phát đến lúc hoàn thành hành trình (`duration` trong `tripinfo.xml`, tính trên các xe đã hoàn thành). |
| Thông lượng qua nút giao | `throughput_veh_per_h` | `veh/h` | Số xe hoàn thành qua nút giao quy đổi theo giờ: $\text{total\_arrived\_vehicles} \times \frac{3600}{\text{sim\_duration\_s}}$. |

### 4.2. Đặc tả đầy đủ các cột của `data/results/benchmark_summary.csv`

| Tên cột | Kiểu dữ liệu | Nguồn dữ liệu | Ý nghĩa |
| :--- | :---: | :--- | :--- |
| `run_id` | `str` | `run_benchmark.py` | Mã định danh duy nhất cho mỗi lượt chạy (vd `peak__max_pressure__seed42`) |
| `scenario` | `str` | `scenarios.py` | Tên kịch bản (`low`, `normal`, `peak`, `asymmetric`, `dynamic_flow`, `video_real`) |
| `controller_type` | `str` | `controller_config.yaml` | `fixed_time` hoặc `adaptive` |
| `strategy` | `str` | `controller_config.yaml` | `fixed_time`, `webster`, `max_pressure`, `hybrid` |
| `seed` | `int` | `simulation_config.yaml` | Seed ngẫu nhiên của SUMO để tái lập kết quả |
| `sim_duration_s` | `float` | `SumoRunner` | Tổng thời lượng mô phỏng (giây, vd `3600.0`) |
| `step_length_s` | `float` | `SumoRunner` | Bước thời gian mô phỏng (`1.0` giây) |
| `avg_waiting_time_s` | `float` | `metrics.py` | KPI 1 — Thời gian chờ trung bình (`s/veh`) |
| `avg_queue_length_veh` | `float` | `metrics.py` | KPI 2 — Độ dài hàng đợi trung bình toàn nút (`veh`) |
| `avg_travel_time_s` | `float` | `metrics.py` | KPI 3 — Thời gian hành trình trung bình (`s/veh`) |
| `throughput_veh_per_h` | `float` | `metrics.py` | KPI 4 — Thông lượng qua nút (`veh/h`) |
| `total_arrived_vehicles` | `int` | `metrics.py` | Tổng số xe đã thoát khỏi nút giao trong lượt chạy (`veh`) |
| `phase_switches` | `int` | `controller.get_metrics_snapshot()` | Tổng số lần chuyển pha xanh |
| `avg_green_duration_s` | `float` | `controller.get_metrics_snapshot()` | Thời lượng pha xanh trung bình (`s`) |
| `starvation_guard_triggers` | `int` | `controller.get_metrics_snapshot()` | Số lần kích hoạt luật chống bỏ đói pha |
| `objective_score` | `float` | `objective.py` (tùy chọn) | Giá trị hàm chi phí tổng hợp $J(\theta)$ so với Baseline |
| `step_metrics_path` | `str` | `run_benchmark.py` | Đường dẫn tương đối tới file log chuỗi thời gian tương ứng |

---

## 5. Schema 3 — Log chuỗi thời gian theo bước (`data/results/step_metrics_<run_id>.csv`)

Phục vụ trực tiếp cho **biểu đồ đường theo thời gian thực** và **heatmap mật độ** ở `W3-05` (`src/visualization/plot_metrics.py`).

- **Tần suất ghi đề xuất:** Mỗi `1s` (hoặc cấu hình `log_interval_s: 5` nếu chạy benchmark rất dài để giảm dung lượng file).

| Tên cột | Kiểu dữ liệu | Đơn vị | Ý nghĩa |
| :--- | :---: | :---: | :--- |
| `sim_time_s` | `float` | `s` | Thời điểm mô phỏng hiện tại |
| `current_phase` | `int` | index | Chỉ số pha đèn SUMO đang hoạt động |
| `phase_changed` | `bool` | — | `True` nếu có lệnh đổi pha ở bước này |
| `action_reason` | `str` | — | Lấy từ `ControlAction.reason` (vd `fixed_cycle`, `max_pressure_switch`, `starvation_guard`) |
| `total_queue_length` | `int` | `veh` | Tổng số xe đang dừng trên tất cả các làn vào nút giao |
| `queue_N` | `int` | `veh` | Tổng số xe dừng nhánh Bắc (`N`) |
| `queue_S` | `int` | `veh` | Tổng số xe dừng nhánh Nam (`S`) |
| `queue_E` | `int` | `veh` | Tổng số xe dừng nhánh Đông (`E`) |
| `queue_W` | `int` | `veh` | Tổng số xe dừng nhánh Tây (`W`) |
| `mean_waiting_time_s` | `float` | `s` | Thời gian chờ tức thời trung bình của xe đang có mặt tại nút |
| `mean_speed_mps` | `float` | `m/s` | Vận tốc trung bình toàn nút giao ở bước hiện tại |
| `vehicles_in_network` | `int` | `veh` | Tổng số xe đang hiện diện trong mạng lưới SUMO |
| `cumulative_arrived` | `int` | `veh` | Tổng số xe đã hoàn thành hành trình tính đến `sim_time_s` |

---

## 6. Kết quả thử nghiệm Prototype trên Google Colab GPU (`W1-05`)

Prototype `experiments/notebooks/eda_analysis.ipynb` đã được chạy thực nghiệm trực tiếp trên **Google Colab (Tesla T4 GPU, 15 GB VRAM)** với video mẫu `data/raw/sample_intersection.mp4` (`1920×1080`, `23.98 fps`, `50s`, `1,199 frames`):

- **Cấu hình chạy:** `yolov8n.pt` + `ByteTrack`, `conf=0.25`, `iou=0.45`, `imgsz=640`, `bin_size_s=10.0`.
- **Hiệu năng suy luận:** `63.92 giây` cho `1,199 frames` (**~18.8 FPS** trên T4 GPU, đã bao gồm bước ghi video overlay).
- **Sản phẩm đầu ra thực tế đã kiểm định pass Schema 1:**
  - `data/processed/traffic_counts.csv` (80 dòng Dense Grid cho 5 khung 10 giây × 4 hướng × 4 loại xe).
  - `data/processed/traffic_counts_meta.json`
  - `outputs/charts/w1_05_yolo_preview.png` & `outputs/charts/w1_05_eda_traffic_flow.png`
- **Thống kê đếm thực tế (`total = 13 xe`):** `S = 7` (4 car, 3 truck), `W = 5` (4 car, 1 truck), `N = 1` (1 car), `E = 0` — phản ánh đúng pha đèn thực tế trong đoạn 50s (0–30s luồng Tây–Đông đi, 30–50s luồng Nam–Bắc đi).
- **Nhận xét kỹ thuật chuyển tiếp sang `W2-05`:**
  1. Đã nới rộng vạch đếm hướng `E` xuống `(1530, 665)` trong `src/vision/schema.py` để phủ trọn làn đi vào bên dưới của hướng Đông.
  2. Với phương tiện kích thước nhỏ ở xa (như xe máy trong khung 1080p), ở `W2-05` sẽ thử nghiệm `imgsz=1280` hoặc `yolov8s.pt` trên Colab GPU để tăng recall cho lớp `motorcycle`.

---

## 7. Bảng Chốt Nhanh Với Nhóm (Sign-off Checklist cho `W1-05`)

Đề nghị các thành viên liên quan xác nhận 4 điểm sau để chốt giao diện dữ liệu giữa các module:

| # | Câu hỏi cần chốt | Người xác nhận | Đề xuất của Long | Trạng thái |
| :-: | :--- | :--- | :--- | :---: |
| 1 | Schema `data/processed/traffic_counts.csv` (Mục 3) với 4 hướng `N/S/E/W`, 4 loại xe `motorcycle/car/bus/truck`, cột `flow_veh_per_hour` và định dạng Dense Grid đã khớp với đầu vào `flow_generator.py` (`W2-01`) chưa? | **Chu Thanh Tùng** | Dùng Dense Grid theo `bin_size_s` + có sẵn `flow_veh_per_hour` để đổ thẳng vào `<flow>` | Chờ xác nhận |
| 2 | Định nghĩa đơn vị 4 KPI (Mục 4.1) và schema `benchmark_summary.csv` (Mục 4.2) có khớp với module `src/utils/metrics.py` (`W1-02`) không? | **Lê Văn Trần Lộc** | 4 KPI chuẩn (`s/veh`, `veh`, `s/veh`, `veh/h`) + `total_arrived_vehicles` | Chờ xác nhận |
| 3 | `SumoRunner` / `StateExtractor` (`W1-06`, `W2-03`) có thể ghi/cung cấp đủ các cột của `step_metrics_<run_id>.csv` (Mục 5), bao gồm `queue_N/S/E/W` để vẽ biểu đồ đường theo thời gian ở `W3-05` không? | **Nguyễn Quang Vinh** | Ghi log từng bước hoặc theo chu kỳ `log_interval_s` (mặc định `1s` hoặc `5s`) | Chờ xác nhận |
| 4 | Các trường snapshot (`phase_switches`, `avg_green_duration_s`, `starvation_guard_triggers`) và cột `objective_score` trong `benchmark_summary.csv` có khớp với `BaseController` & `objective.py` (`W1-04`, `W2-04`) không? | **Đào Duy Quân** | Đọc trực tiếp từ `controller.get_metrics_snapshot()` và `objective.py` | Chờ xác nhận |
