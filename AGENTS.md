# AGENTS.md — Quy Tắc Bắt Buộc Cho Mọi AI Coding Agent (`DoAnITS`)

> **BẮT BUỘC (Pre-Work Gate):** Trước khi viết code, sửa file hoặc chạy tác vụ cho bất kỳ thành viên nào sau khi `git pull`, AI Agent **PHẢI** thực hiện kiểm tra hợp đồng & điều kiện tích hợp dưới đây.

## 1. Kiểm tra tài liệu bắt buộc trước khi làm việc

Đọc các file đặc tả hiện có trong `docs/architecture/`:
1. `docs/architecture/architecture.md` (`W1-01` — kiến trúc tổng thể)
2. `docs/architecture/algorithm_design_and_controller_contract.md` (`W1-04` — hợp đồng `BaseController`, `TrafficState`, `ControlAction`, KPI)
3. `docs/architecture/controller_integration_prerequisites.md` (bảng trạng thái các nhánh & danh sách điều kiện chưa đáp ứng)
4. `docs/architecture/vision_and_kpi_schema.md` (`W1-05` — nếu đã merge vào nhánh hiện tại)

## 2. Quy tắc xử lý kết quả kiểm tra

- **Nếu tất cả điều kiện & contract liên quan đến module của thành viên hiện tại ĐÃ đáp ứng:** Bỏ qua cảnh báo thừa và tiến hành công việc người dùng yêu cầu.
- **Nếu còn điều kiện, schema, đường dẫn file, hoặc interface contract CHƯA đáp ứng hoặc xung đột với module của thành viên khác:** **DỪNG trước khi viết code gây xung đột**, báo rõ ràng cho người dùng từng mục chưa đáp ứng (ghi rõ tên file, nhánh và mục tương ứng trong `docs/architecture/controller_integration_prerequisites.md`), rồi hỏi người dùng muốn sửa/chốt trước hay chỉ làm phần offline.

## 3. Ranh giới thư mục phụ trách (tránh merge conflict)

| Thành viên | Thư mục phụ trách chính |
| :--- | :--- |
| **Nguyễn Quang Vinh** (Leader) | `src/simulation/`, `docs/architecture/` |
| **Chu Thanh Tùng** | `sumo_env/`, `src/traffic_flow/` |
| **Đào Duy Quân** | `src/controllers/`, `src/optimization/` |
| **Bùi Quang Long** | `src/vision/`, `data/`, `experiments/`, `src/visualization/`, `outputs/` |
| **Lê Văn Trần Lộc** | `config/`, `src/utils/`, `tests/`, `docs/report/`, `README.md` |

## 4. Quy ước Git của nhóm

- Mỗi thành viên chỉ làm trên **1 nhánh cá nhân duy nhất** xuyên suốt đồ án và push lên nhánh đó.
- **Không tự merge vào `main`.** Chỉ **Leader Nguyễn Quang Vinh** review và gộp code vào `main`.
- Chạy `pytest` trên các test liên quan trước khi commit/push.
