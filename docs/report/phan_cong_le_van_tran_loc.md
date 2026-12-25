# Nội dung phụ trách: Lê Văn Trần Lộc

## 1. Nhiệm vụ
Trong đồ án mô phỏng tối ưu điều khiển đèn tín hiệu giao thông thích ứng tại nút
giao bốn hướng, em phụ trách cấu hình hệ thống, xây dựng tiện ích dùng chung,
kiểm thử và hỗ trợ tài liệu báo cáo.

## 2. Cấu hình hệ thống
Các tham số mô phỏng và điều khiển được tách khỏi mã nguồn và lưu trong các file
YAML. Cách tổ chức này giúp nhóm thay đổi bước thời gian, số bước mô phỏng và
thời lượng các pha đèn mà không phải sửa trực tiếp chương trình. Bộ đọc cấu hình
có kiểm tra dữ liệu đầu vào nhằm phát hiện thiếu mục hoặc thông số không hợp lệ.

## 3. Tiện ích dùng chung
Thư mục `src/utils/` cung cấp các chức năng dùng chung gồm đọc cấu hình YAML,
ghi log, tạo thư mục, xuất dữ liệu JSON và tổng hợp các chỉ số hiệu năng. Các
chức năng được tách thành module riêng để thuận tiện tái sử dụng và bảo trì.

## 4. Kiểm thử
Các kiểm thử đơn vị tập trung vào việc đọc cấu hình, kiểm tra tham số, tính trung
bình, tổng hợp KPI và thao tác với tệp. Kiểm thử tích hợp bước đầu xác nhận hai
file cấu hình chính của dự án có thể được nạp và kiểm tra. Khi module SUMO-TraCI
được tích hợp hoàn chỉnh, nhóm cần bổ sung kiểm thử khởi tạo mô phỏng, đọc trạng
thái làn đường và chạy một chu kỳ mô phỏng.

## 5. Kết quả bàn giao
- Hai file cấu hình YAML cho mô phỏng và bộ điều khiển.
- Các tiện ích đọc cấu hình, ghi log, xử lý tệp và tổng hợp KPI.
- Bộ kiểm thử tự động bằng Pytest.
- Tài liệu mô tả thiết kế module và nội dung báo cáo.

## 6. Giới hạn và hướng hoàn thiện
Các file trong gói này là phần nền tảng theo cấu trúc README của nhóm. Việc xác
nhận toàn bộ hệ thống hoạt động cần được thực hiện sau khi ghép với mã nguồn
`src/simulation/`, `src/controllers/` và môi trường SUMO thực tế. Không nên kết
luận hiệu quả điều khiển tăng lên nếu chưa chạy benchmark và thu thập số liệu.
