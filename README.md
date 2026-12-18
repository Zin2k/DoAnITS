# Mô Phỏng Tối Ưu Điều Khiển Đèn Tín Hiệu Giao Thông Thích Ứng Theo Lưu Lượng Phương Tiện Tại Nút Giao Bốn Hướng

## 1. Giới thiệu đề tài

Trong bối cảnh mật độ phương tiện giao thông đô thị ngày càng tăng cao, các hệ thống điều khiển đèn tín hiệu giao thông theo chu kỳ cố định (Fixed-Time Control) thường bộc lộ nhiều hạn chế như gây ùn tắc cục bộ vào giờ cao điểm, lãng phí thời gian chờ ở các hướng có ít phương tiện và làm tăng lượng khí thải.

Đề tài **"Xây dựng mô phỏng tối ưu điều khiển đèn tín hiệu giao thông thích ứng theo lưu lượng phương tiện tại nút giao bốn hướng"** tập trung nghiên cứu, thiết kế và xây dựng một hệ thống mô phỏng giao thông thông minh (ITS). Hệ thống cho phép thu thập trạng thái lưu lượng xe theo thời gian thực tại nút giao ngã tư (Bắc - Nam - Đông - Tây) và tự động điều chỉnh thời lượng các pha đèn tín hiệu nhằm tối ưu hóa các chỉ số vận hành giao thông như: giảm thời gian chờ trung bình, rút ngắn độ dài hàng đợi và nâng cao thông lượng phương tiện qua nút giao.

---

## 2. Nhóm thực hiện & Thời gian triển khai

- **Thời gian thực hiện:** 4 tuần (28 ngày)
- **Kế hoạch chi tiết & Phân công:** Xem tại [docs/plans/KeHoach_DoAn_4Tuan.xlsx](docs/plans/KeHoach_DoAn_4Tuan.xlsx)

| STT | Họ và tên | Vai trò chính | Module / Thư mục phụ trách |
| :-: | :--- | :--- | :--- |
| 1 | **Nguyễn Quang Vinh** | Nhóm trưởng, Kiến trúc hệ thống & Tích hợp SUMO-TraCI | `src/simulation/`, tích hợp toàn hệ thống |
| 2 | **Chu Thanh Tùng** | Thiết kế mạng lưới nút giao 4 hướng & Sinh lưu lượng xe | `sumo_env/`, `src/traffic_flow/` |
| 3 | **Đào Duy Quân** | Nghiên cứu & Cài đặt thuật toán điều khiển thích ứng, tối ưu | `src/controllers/`, `src/optimization/` |
| 4 | **Bùi Quang Long** | Nhận diện video (OpenCV + YOLO), Xử lý dữ liệu, Benchmark & Trực quan hóa | `src/vision/`, `data/`, `experiments/`, `src/visualization/`, `outputs/` |
| 5 | **Lê Văn Trần Lộc** | Cấu hình hệ thống, Tiện ích, Kiểm thử & Tài liệu báo cáo | `config/`, `src/utils/`, `tests/`, `docs/` |

---

## 3. Chi tiết các chức năng của đề tài

1. **Mô hình hóa nút giao bốn hướng (4-Way Intersection Modeling):**
   - Xây dựng bản đồ nút giao ngã tư gồm 4 hướng tiếp cận (Bắc, Nam, Đông, Tây) với đầy đủ các làn đường (đi thẳng, rẽ trái, rẽ phải), vạch dừng và cảm biến đếm xe (inductive loop / lane area detectors).
   - Định nghĩa các pha đèn tín hiệu chuẩn (xanh - vàng - đỏ) đảm bảo an toàn xung đột giữa các luồng rẽ trái và đi thẳng.

2. **Lấy dữ liệu từ video camera bằng OpenCV & YOLO (Vehicle Detection & Counting):**
   - Đọc video/luồng hình ảnh từ camera giao thông bằng **OpenCV** (`cv2`).
   - Sử dụng mô hình **YOLO** (Ultralytics YOLOv8) để nhận diện, phân loại phương tiện (xe máy, ô tô con, xe buýt, xe tải) và đếm lưu lượng xe theo từng hướng/khung thời gian.
   - Chuyển đổi kết quả đếm phương tiện thành dữ liệu lưu lượng chuẩn hóa (`CSV/JSON`) làm đầu vào trực tiếp cho bộ sinh luồng xe của mô phỏng SUMO.

3. **Sinh và quản lý kịch bản lưu lượng phương tiện (Traffic Flow Generation):**
   - Chuyển đổi dữ liệu đếm thực tế từ video camera thành file lộ trình `.rou.xml` cho SUMO, đồng thời hỗ trợ sinh các kịch bản giả lập (giờ thấp điểm, bình thường, cao điểm, lưu lượng bất đối xứng, biến thiên theo thời gian).
   - Hỗ trợ nhiều loại phương tiện (xe máy, ô tô con, xe buýt/xe tải) với các thông số động học riêng.

4. **Thu thập trạng thái giao thông thời gian thực (Real-time Traffic State Extraction):**
   - Kết nối trực tiếp với môi trường mô phỏng SUMO thông qua giao thức TraCI.
   - Trích xuất liên tục các đặc trưng: số lượng xe đang chờ trên từng làn, độ dài hàng đợi, vận tốc trung bình, thời gian dừng tích lũy và mật độ phương tiện.

5. **Điều khiển đèn tín hiệu cơ sở và thích ứng tối ưu (Traffic Signal Controllers):**
   - **Bộ điều khiển cơ sở (Baseline - Fixed-Time):** Điều khiển đèn theo chu kỳ thời gian cố định để làm mốc so sánh.
   - **Bộ điều khiển thích ứng (Adaptive / Actuated / Webster / Max-Pressure):** Tự động gia hạn hoặc chuyển pha đèn dựa trên ngưỡng lưu lượng và áp lực hàng đợi thực tế.
   - **Bộ tối ưu hóa thông số / Học tăng cường (Optimization / RL):** Tối ưu hóa thời lượng pha xanh tối thiểu/tối đa hoặc chính sách chọn pha nhằm cực tiểu hóa tổng thời gian chờ của toàn nút giao.

6. **Đánh giá và so sánh hiệu năng (Benchmarking & Evaluation):**
   - Chạy thực nghiệm đối chứng giữa phương pháp đèn cố định và các phương pháp điều khiển thích ứng trên cùng tập kịch bản lưu lượng.
   - Tính toán và lưu trữ các chỉ số KPI: Thời gian chờ trung bình (Average Waiting Time), Độ dài hàng đợi trung bình (Average Queue Length), Thời gian hành trình trung bình (Average Travel Time) và Thông lượng qua nút (Throughput).

7. **Trực quan hóa kết quả mô phỏng (Visualization & Reporting):**
   - Tự động sinh biểu đồ so sánh hiệu năng (biểu đồ cột, biểu đồ đường theo thời gian thực, heatmap mật độ).
   - Hỗ trợ chạy mô phỏng trực quan trên SUMO-GUI và xuất video/ảnh minh họa quá trình điều phối giao thông.

8. **Kiểm thử tự động và quản lý cấu hình (Testing & Configuration):**
   - Tách biệt toàn bộ tham số hệ thống (thời gian đèn, tham số thuật toán, kịch bản lưu lượng) ra file cấu hình.
   - Cung cấp bộ unit test và integration test đảm bảo tính ổn định của bộ điều khiển và môi trường mô phỏng.

---

## 4. Cây thư mục đồ án

```text
DoAnITS/
├── README.md                       # Tài liệu giới thiệu tổng quan, hướng dẫn & cấu trúc đồ án
├── config/                         # Cấu hình tham số hệ thống và thuật toán
├── data/                           # Lưu trữ dữ liệu đầu vào, đã xử lý và kết quả thô
│   ├── raw/                        # Dữ liệu lưu lượng gốc hoặc log thô từ SUMO
│   ├── processed/                  # Dữ liệu đã làm sạch, chuẩn hóa cho thuật toán/đánh giá
│   └── results/                    # Kết quả KPI xuất ra dạng CSV/JSON sau mỗi lần chạy
├── docs/                           # Tài liệu thiết kế, kế hoạch và báo cáo đồ án
│   ├── architecture/               # Sơ đồ kiến trúc hệ thống, luồng dữ liệu, UML
│   ├── plans/                      # File kế hoạch tiến độ 4 tuần (Excel) & phân công việc
│   └── report/                     # Báo cáo tổng kết đồ án, slide thuyết trình
├── experiments/                    # Kịch bản thực nghiệm đối chứng và phân tích
│   ├── benchmarks/                 # Script chạy so sánh các bộ điều khiển trên nhiều kịch bản
│   └── notebooks/                  # Jupyter Notebooks phân tích dữ liệu & thử nghiệm nhanh
├── outputs/                        # Sản phẩm trực quan hóa đầu ra
│   ├── charts/                     # Biểu đồ so sánh hiệu năng (PNG, SVG, PDF)
│   └── videos/                     # Video quay màn hình mô phỏng SUMO-GUI
├── src/                            # Mã nguồn chính của hệ thống
│   ├── controllers/                # Các bộ điều khiển đèn (Fixed-Time, Adaptive, RL...)
│   ├── optimization/               # Thuật toán tối ưu hóa tham số / hàm mục tiêu
│   ├── simulation/                 # Giao tiếp SUMO-TraCI, vòng lặp mô phỏng, trích xuất trạng thái
│   ├── traffic_flow/               # Bộ sinh lưu lượng xe và kịch bản giao thông
│   ├── utils/                      # Các hàm tiện ích (logger, đọc config, xử lý file)
│   ├── vision/                     # Nhận diện, đếm phương tiện từ video camera (OpenCV + YOLO)
│   └── visualization/              # Module vẽ biểu đồ, xuất báo cáo trực quan
├── sumo_env/                       # Tài nguyên môi trường mô phỏng của SUMO
│   ├── configs/                    # File cấu hình tổng của SUMO (.sumocfg) & cài đặt GUI
│   ├── network/                    # File định nghĩa nút giao, làn đường, đèn tín hiệu (.nod.xml, .edg.xml, .net.xml)
│   └── routes/                     # File định nghĩa luồng xe và lộ trình di chuyển (.rou.xml)
└── tests/                          # Bộ kiểm thử tự động (Pytest)
    ├── test_controllers/           # Kiểm thử logic của các bộ điều khiển đèn
    └── test_simulation/            # Kiểm thử môi trường mô phỏng và kết nối TraCI
```

---

## 5. Chi tiết chức năng và nội dung từng thư mục

- **`config/`**: Chứa các file cấu hình định dạng YAML/JSON (ví dụ: `simulation_config.yaml`, `controller_config.yaml`) quy định bước thời gian mô phỏng, thời gian đèn xanh tối thiểu/tối đa, đèn vàng, và siêu tham số thuật toán tối ưu.
- **`data/`**:
  - `data/raw/`: Chứa video camera giao thông đầu vào, dữ liệu lưu lượng thu thập ban đầu hoặc các file log XML/CSV thô xuất trực tiếp từ SUMO.
  - `data/processed/`: Chứa dữ liệu đếm phương tiện trích xuất từ video (OpenCV + YOLO) và dữ liệu đã lọc, chuẩn hóa theo khung thời gian phục vụ tạo luồng xe hoặc đánh giá.
  - `data/results/`: Lưu bảng kết quả KPI (thời gian chờ, độ dài hàng đợi, thông lượng) sau khi chạy các kịch bản mô phỏng.
- **`docs/`**:
  - `docs/architecture/`: Chứa sơ đồ khối kiến trúc hệ thống, biểu đồ tuần tự tương tác giữa Python và SUMO-TraCI, đặc tả các pha đèn.
  - `docs/plans/`: Chứa file kế hoạch làm đồ án chi tiết trong 4 tuần cho 5 thành viên (`KeHoach_DoAn_4Tuan.xlsx`).
  - `docs/report/`: Chứa báo cáo đồ án (Word/PDF/LaTeX) và slide bảo vệ đồ án.
- **`experiments/`**:
  - `experiments/benchmarks/`: Chứa các script chạy hàng loạt kịch bản thử nghiệm (thấp điểm, cao điểm, bất đối xứng) để so sánh công bằng giữa các thuật toán.
  - `experiments/notebooks/`: Chứa các file `.ipynb` dùng để khám phá dữ liệu, thử nghiệm công thức tối ưu và vẽ biểu đồ nhanh.
- **`outputs/`**:
  - `outputs/charts/`: Chứa các hình ảnh biểu đồ so sánh hiệu năng giữa điều khiển cố định và điều khiển thích ứng.
  - `outputs/videos/`: Chứa các video minh họa trực quan hoạt động của nút giao 4 hướng trên SUMO-GUI.
- **`src/`**:
  - `src/controllers/`: Cài đặt các lớp bộ điều khiển tuân theo giao diện thống nhất (BaseController, FixedTimeController, AdaptiveController, MaxPressureController / RLController).
  - `src/optimization/`: Cài đặt các hàm mục tiêu (giảm thiểu độ trễ/hàng đợi) và thuật toán tối ưu (Webster, GA/PSO hoặc bộ tối ưu chính sách điều khiển).
  - `src/simulation/`: Đóng gói kết nối SUMO qua `traci`/`libsumo`, quản lý vòng lặp bước mô phỏng (`step()`), thu thập trạng thái từ các cảm biến làn đường và gửi lệnh chuyển pha đèn.
  - `src/traffic_flow/`: Sinh file `.rou.xml` tự động theo phân phối lưu lượng (Poisson/Uniform/Time-varying) cho 4 hướng nút giao.
  - `src/utils/`: Chứa các module dùng chung như ghi log, đọc/ghi file cấu hình, tính toán các chỉ số thống kê.
  - `src/vision/`: Đọc video camera giao thông bằng OpenCV, chạy mô hình YOLO nhận diện và đếm số lượng phương tiện theo làn/hướng, xuất dữ liệu lưu lượng sang `data/processed/` làm đầu vào cho mô phỏng.
  - `src/visualization/`: Đọc dữ liệu từ `data/results/` để vẽ các biểu đồ đánh giá trực quan và lưu vào `outputs/charts/`.
- **`sumo_env/`**:
  - `sumo_env/configs/`: Chứa file `.sumocfg` liên kết mạng lưới và luồng xe, cùng file cài đặt giao diện `gui-settings.xml`.
  - `sumo_env/network/`: Chứa các file mô tả hình học nút giao 4 hướng (`.nod.xml`, `.edg.xml`, `.con.xml`, `.tll.xml`) và file mạng lưới hoàn chỉnh `.net.xml` biên dịch bằng `netconvert`.
  - `sumo_env/routes/`: Chứa các file định nghĩa luồng phương tiện (`.rou.xml`) tương ứng với từng kịch bản giao thông.
- **`tests/`**:
  - `tests/test_controllers/`: Kiểm thử đơn vị cho logic tính toán pha đèn, ràng buộc thời gian xanh tối thiểu/tối đa, chuyển pha an toàn.
  - `tests/test_simulation/`: Kiểm thử khả năng khởi tạo SUMO, đọc dữ liệu cảm biến và chạy trọn vẹn một chu kỳ mô phỏng không lỗi.

---

## 6. Công nghệ sử dụng & Vai trò trong đồ án

| Nhóm công nghệ | Công cụ / Thư viện | Mục đích sử dụng |
| :--- | :--- | :--- |
| **Ngôn ngữ lập trình** | Python 3.10+ | Ngôn ngữ chính phát triển toàn bộ hệ thống điều khiển, xử lý dữ liệu và kiểm thử |
| **Mô phỏng giao thông** | SUMO (Simulation of Urban MObility) | Mô phỏng vi mô dòng phương tiện, hình học nút giao 4 hướng và đèn tín hiệu |
| **Giao tiếp mô phỏng** | TraCI / Libsumo | Giao diện lập trình cho phép Python đọc trạng thái xe và điều khiển đèn thời gian thực |
| **Thị giác máy tính (CV)** | OpenCV (`cv2`), YOLO (Ultralytics YOLOv8) | Đọc video camera giao thông, nhận diện, phân loại và đếm phương tiện làm đầu vào cho mô phỏng |
| **Tính toán & Dữ liệu** | NumPy, Pandas, SciPy | Xử lý ma trận trạng thái, thống kê lưu lượng và tính toán các chỉ số hiệu năng KPI |
| **Tối ưu hóa / AI** | Thuật toán Webster / Max-Pressure / RL (PyTorch hoặc Stable-Baselines3) | Tối ưu thời lượng pha đèn thích ứng theo mật độ và hàng đợi thực tế |
| **Trực quan hóa** | Matplotlib, Seaborn, SUMO-GUI | Vẽ biểu đồ đánh giá so sánh và hiển thị mô phỏng trực quan |
| **Cấu hình & Định dạng** | YAML, JSON, XML | Quản lý tham số hệ thống và định nghĩa mạng lưới/luồng xe trong SUMO |
| **Kiểm thử & Quản lý mã** | Pytest, Git / GitHub, Jupyter Notebook | Kiểm thử tự động, quản lý phiên bản nhóm và phân tích thực nghiệm |

### Giới thiệu nhanh công dụng từng công nghệ chính
- **Python (3.10+):** Là ngôn ngữ trung tâm kết nối mọi thành phần từ xử lý video, chạy thuật toán tối ưu đến điều khiển mô phỏng và xuất báo cáo.
- **SUMO & SUMO-GUI:** Phần mềm mô phỏng giao thông đô thị mã nguồn mở, dùng để dựng bản đồ nút giao 4 hướng, mô phỏng chuyển động từng chiếc xe, làn đường, cảm biến và hiển thị trực quan hoạt động của đèn tín hiệu.
- **TraCI & Libsumo:** Cầu nối giữa Python và SUMO. `TraCI` cho phép Python can thiệp từng bước mô phỏng (`step`) để đọc số xe đang chờ, vận tốc và gửi lệnh đổi pha đèn theo thời gian thực; `Libsumo` hỗ trợ tăng tốc độ chạy khi thực nghiệm benchmark nhiều kịch bản.
- **OpenCV (`opencv-python`):** Thư viện xử lý ảnh/video dùng để đọc từng khung hình (frame) từ video camera giao thông, cắt vùng quan tâm (ROI), vẽ bounding box, đường đếm xe và xuất video kết quả.
- **YOLO (`ultralytics` - YOLOv8):** Mô hình học sâu nhận diện vật thể tốc độ cao, dùng để phát hiện và phân loại phương tiện (xe máy, ô tô, xe buýt, xe tải) trong video camera, từ đó đếm lưu lượng xe theo từng hướng làm dữ liệu đầu vào cho mô phỏng.
- **NumPy, Pandas & SciPy:** `NumPy` xử lý mảng/ma trận trạng thái nhanh; `Pandas` tổng hợp dữ liệu đếm xe và bảng chỉ số KPI (CSV/JSON); `SciPy` hỗ trợ tính toán các bài toán tối ưu tham số đèn tín hiệu.
- **Matplotlib & Seaborn:** Vẽ các biểu đồ so sánh hiệu năng (thời gian chờ trung bình, độ dài hàng đợi, thông lượng) giữa phương pháp đèn cố định và đèn thích ứng.
- **PyYAML & XML:** `PyYAML` giúp đọc/ghi các tham số cấu hình dễ dàng; `XML` là định dạng chuẩn để mô tả mạng lưới (`.net.xml`) và luồng xe (`.rou.xml`) trong SUMO.
- **Pytest, Git & Jupyter Notebook:** `Pytest` chạy kiểm thử tự động tránh lỗi logic pha đèn; `Git` giúp 5 thành viên làm việc song song không xung đột mã nguồn; `Jupyter Notebook` dùng để thử nghiệm nhanh thuật toán và phân tích dữ liệu.

---

## 7. Hướng dẫn tải và cài đặt chi tiết các công nghệ

### Bước 1: Tải và cài đặt Python (3.10 trở lên)
1. Truy cập trang chủ Python: https://www.python.org/downloads/
2. Tải phiên bản **Python 3.10+** phù hợp với hệ điều hành (Windows 64-bit).
3. Chạy file cài đặt, **bắt buộc tích chọn ô `Add python.exe to PATH`** ở màn hình đầu tiên rồi nhấn **Install Now**.
4. Mở Terminal / PowerShell và kiểm tra cài đặt:
   ```powershell
   python --version
   pip --version
   ```

### Bước 2: Tải và cài đặt SUMO (Simulation of Urban MObility)
1. Truy cập trang tải chính thức của SUMO: https://eclipse.dev/sumo/ (chọn mục **Download**).
2. Với **Windows**: Tải bộ cài đặt `.msi` (ví dụ `sumo-win64-1.x.x.msi`) và cài đặt bình thường (mặc định thường ở `C:\Program Files (x86)\Eclipse\Sumo`).
3. **Thiết lập biến môi trường `SUMO_HOME` (quan trọng để TraCI hoạt động):**
   - Nhấn phím `Windows`, tìm **Edit the system environment variables** → chọn **Environment Variables...**
   - Ở mục **System variables**, nhấn **New...**:
     - Variable name: `SUMO_HOME`
     - Variable value: `C:\Program Files (x86)\Eclipse\Sumo` *(đường dẫn thư mục cài SUMO của bạn)*
   - Chọn biến `Path` → **Edit...** → **New** → thêm `%SUMO_HOME%\bin`.
4. Mở lại Terminal / PowerShell mới và kiểm tra:
   ```powershell
   sumo --version
   sumo-gui
   ```
   *(Nếu cửa sổ giao diện SUMO-GUI mở lên là đã cài đặt thành công).*

### Bước 3: Tải và cài đặt Git
1. Truy cập https://git-scm.com/downloads và tải bản cài đặt cho Windows.
2. Cài đặt với các tùy chọn mặc định, sau đó kiểm tra:
   ```powershell
   git --version
   ```

### Bước 4: Tạo và kích hoạt môi trường ảo Python (Virtual Environment)
Tại thư mục gốc dự án (`DoAnITS`), chạy lệnh tạo môi trường ảo để tránh xung đột thư viện:
```powershell
python -m venv venv
```
Kích hoạt môi trường ảo:
- **Trên Windows (PowerShell):**
  ```powershell
  .\venv\Scripts\Activate.ps1
  ```
- **Trên Windows (CMD):**
  ```cmd
  venv\Scripts\activate.bat
  ```
- **Trên Linux / macOS:**
  ```bash
  source venv/bin/activate
  ```

### Bước 5: Cài đặt các thư viện Python
Sau khi kích hoạt `venv`, nâng cấp `pip` và cài đặt các thư viện theo từng nhóm (hoặc chạy 1 lệnh gộp bên dưới):

```powershell
# 1. Nâng cấp pip
python -m pip install --upgrade pip

# 2. Giao tiếp mô phỏng SUMO
pip install traci sumolib libsumo

# 3. Thị giác máy tính (đọc video camera, nhận diện & đếm xe)
pip install opencv-python ultralytics

# 4. Xử lý dữ liệu, tính toán & tối ưu hóa
pip install numpy pandas scipy

# 5. Trực quan hóa biểu đồ
pip install matplotlib seaborn

# 6. Đọc cấu hình, kiểm thử & phân tích notebook
pip install pyyaml pytest jupyter openpyxl
```

**Hoặc cài đặt nhanh toàn bộ bằng một lệnh duy nhất:**
```powershell
pip install traci sumolib libsumo opencv-python ultralytics numpy pandas scipy matplotlib seaborn pyyaml pytest jupyter openpyxl
```

> **Lưu ý về YOLO & GPU (tùy chọn):**
> - Khi chạy `ultralytics` lần đầu, mô hình nhẹ `yolov8n.pt` sẽ được tự động tải về.
> - Nếu máy có card đồ họa NVIDIA (CUDA) và muốn nhận diện video nhanh hơn, hãy cài bản PyTorch hỗ trợ CUDA tại https://pytorch.org/get-started/locally/ trước khi dùng `ultralytics`.

### Bước 6: Kiểm tra toàn bộ môi trường sau khi cài đặt
Chạy lệnh sau để xác nhận tất cả thư viện và `SUMO_HOME` đã sẵn sàng:
```powershell
python -c "import os, cv2, ultralytics, traci, numpy, pandas, matplotlib, yaml, pytest; print('SUMO_HOME:', os.environ.get('SUMO_HOME')); print('Tat ca thu vien da san sang!')"
```
