# Thiết kế module phụ trách – Lê Văn Trần Lộc

## 1. Phạm vi
Module phụ trách gồm `config/`, `src/utils/`, `tests/` và `docs/`.
Module này hỗ trợ các thành phần mô phỏng và điều khiển, không thay thế chức năng
của SUMO, TraCI, bộ sinh lưu lượng hoặc thuật toán điều khiển.

## 2. Luồng hoạt động
1. Chương trình đọc `simulation_config.yaml` và `controller_config.yaml`.
2. Bộ kiểm tra cấu hình xác nhận các tham số thiết yếu trước khi chạy.
3. Các module khác sử dụng logger chung để ghi nhận quá trình chạy và lỗi.
4. Kết quả đo được chuyển thành bản ghi thống nhất để tính KPI.
5. Kết quả có thể được ghi ra JSON; các bài kiểm thử xác nhận tính đúng đắn
   của tiện ích và tính hợp lệ của cấu hình.

## 3. Quy ước
- Đường dẫn tương đối được tính từ thư mục gốc dự án khi chạy chương trình.
- Thời gian mô phỏng tính bằng giây.
- Các hàm tiện ích không tự khởi chạy SUMO.
- Không ghi số liệu thử nghiệm giả thành kết quả thực nghiệm chính thức.
