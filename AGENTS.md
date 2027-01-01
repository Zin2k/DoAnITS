# AGENTS.md — Quy Tắc Bắt Buộc Cho Mọi AI Coding Agent (`DoAnITS`)

> **BẮT BUỘC (Pre-Work Gate):** Trước khi viết code, sửa file hoặc chạy bất kỳ tác vụ nào (đặc biệt sau khi `git pull`), AI Agent **PHẢI** quét và đọc toàn bộ các file tài liệu/Markdown mới nhất trong dự án rồi kiểm tra hợp đồng & điều kiện tích hợp dưới đây.

## 1. Quét & đọc toàn bộ file `docs/` và `.md` mới trước khi làm việc

Trước khi bắt đầu công việc, AI Agent **bắt buộc** thực hiện đủ 2 bước:
1. **Quét các file tài liệu `.md` hiện có & mới cập nhật:**
   - Liệt kê toàn bộ `*.md` trong `docs/` (gồm `docs/architecture/*.md`, `docs/*.md`, `docs/report/*.md`) và các `README.md` của module liên quan (`README.md`, `sumo_env/README.md`, `data/raw/README.md`, ...).
   - Kiểm tra nhanh các thay đổi tài liệu gần đây (ví dụ `git log -n 10 --stat -- "*.md"`).
2. **Đọc các file đặc tả cốt lõi và mọi file `.md` mới thêm / mới chỉnh sửa liên quan tới module sắp làm:**
   - `docs/architecture/architecture.md` (`W1-01` — kiến trúc tổng thể)
   - `docs/architecture/algorithm_design_and_controller_contract.md` (`W1-04` — hợp đồng `BaseController`, `TrafficState`, `ControlAction`, KPI)
   - `docs/architecture/vision_and_kpi_schema.md` (`W1-05` — schema đếm xe & KPI benchmark)
   - `docs/architecture/controller_integration_prerequisites.md` (bảng trạng thái các nhánh & danh sách điều kiện chưa đáp ứng)
   - **Mọi file `.md` / tài liệu mới khác** trong `docs/` hoặc thư mục module liên quan (ví dụ `docs/architecture/loc_module.md`, `docs/README_testing.md`, `sumo_env/README.md`, và bất kỳ tài liệu thiết kế/giao diện nào được nhóm bổ sung ở Tuần 2–4).

## 2. Quy tắc xử lý kết quả kiểm tra

- **Nếu tất cả điều kiện & contract liên quan đến module của thành viên hiện tại ĐÃ đáp ứng:** Bỏ qua cảnh báo thừa và tiến hành công việc người dùng yêu cầu.
- **Nếu còn điều kiện, schema, đường dẫn file, hoặc interface contract CHƯA đáp ứng hoặc xung đột với module của thành viên khác:** **DỪNG trước khi viết code gây xung đột**, báo rõ ràng cho người dùng từng mục chưa đáp ứng (ghi rõ tên file, nhánh và mục tương ứng trong `docs/architecture/controller_integration_prerequisites.md` hoặc file `.md` mới liên quan), rồi hỏi người dùng muốn sửa/chốt trước hay chỉ làm phần offline.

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
