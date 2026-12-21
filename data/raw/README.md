# Dữ liệu video giao thông mẫu (`data/raw/`)

Thư mục này chứa các video camera giao thông đầu vào cho module thị giác máy tính (`src/vision/`).

> **Lưu ý Git:** Các file video `.mp4` / `.avi` / `.mov` có dung lượng lớn nên **không commit trực tiếp lên GitHub** (chỉ giữ metadata, link nguồn và script tải tại đây).

## 1. Danh sách video mẫu cho `W1-05` & `W2-05`

| Tên file lưu cục bộ | Vai trò | Độ phân giải | FPS | Thời lượng | Dung lượng | Nguồn tải trực tiếp |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `sample_intersection.mp4` | **Video chính** — Ngã tư 4 hướng có đèn tín hiệu thực tế (Downtown Coldwater webcam) | 1920×1080 | 23.98 | 50.0s (1,199 frames) | ~98.3 MB | [GitHub Raw (`YusufCelebii/Intersection-Anylsis-with-YOLOv8`)](https://raw.githubusercontent.com/YusufCelebii/Intersection-Anylsis-with-YOLOv8/main/intersection.mp4) |
| `sample_vehicles_highway.mp4` | **Video phụ** — Tuyến đường nhiều làn mật độ cao (ô tô, xe tải) | 3840×2160 | 25.00 | 21.5s (538 frames) | ~33.7 MB | [Roboflow Supervision (`vehicles.mp4`)](https://media.roboflow.com/supervision/video-examples/vehicles.mp4) |

## 2. Cách tải nhanh (PowerShell / Bash / Colab)

```bash
# Video chính (ngã tư 4 hướng)
curl -L -o data/raw/sample_intersection.mp4 \
  "https://raw.githubusercontent.com/YusufCelebii/Intersection-Anylsis-with-YOLOv8/main/intersection.mp4"

# Video phụ (nhiều làn mật độ cao)
curl -L -o data/raw/sample_vehicles_highway.mp4 \
  "https://media.roboflow.com/supervision/video-examples/vehicles.mp4"
```

## 3. Quy ước ánh xạ 4 hướng trên `sample_intersection.mp4` (1920×1080)

4 hướng tiếp cận đi vào nút giao được quy ước khớp trực tiếp với bản đồ SUMO 4 hướng (`N`, `S`, `E`, `W`):
- **`N` (Bắc → vào nút giao):** Nhánh đường phía trên bên trái đi chéo xuống nút giao.
- **`S` (Nam → vào nút giao):** Nhánh đường phía dưới bên phải đi chéo lên nút giao.
- **`W` (Tây → vào nút giao):** Nhánh đường bên trái đi ngang sang phải vào nút giao.
- **`E` (Đông → vào nút giao):** Nhánh đường bên phải đi ngang sang trái vào nút giao.
