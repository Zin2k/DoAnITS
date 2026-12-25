# Hướng dẫn chạy kiểm thử

Tại thư mục gốc `DoAnITS`:

```bash
python -m pip install pyyaml pytest
python -m pytest -v
```

Nếu muốn chỉ chạy kiểm thử tiện ích:

```bash
python -m pytest tests/test_utils -v
```

## Kết quả mong đợi
Pytest hiển thị các test ở trạng thái `PASSED`. Nếu lỗi import `src`, hãy chắc
chắn đang chạy lệnh từ thư mục gốc dự án, nơi chứa thư mục `src/`.

## Lưu ý
Các test hiện tại kiểm tra tiện ích và cấu hình. Chúng chưa chứng minh SUMO,
TraCI hay thuật toán điều khiển hoạt động đúng; phần đó cần test tích hợp sau
khi các module tương ứng được ghép vào dự án.
