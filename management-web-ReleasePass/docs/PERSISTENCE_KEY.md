# Khóa dữ liệu backend độc lập hệ điều hành

Backend mã hóa S trong `recovery_secrets.payload` và dữ liệu nhạy cảm bằng AES-256-GCM. Khóa chủ 32 byte dùng chung cho cơ chế persistence hiện có, tên cấu hình là `AUDIT_KEY`/`AUDIT_KEY_FILE`; tên này không có nghĩa chỉ dùng cho audit.

Backend không gọi DPAPI và không phụ thuộc tài khoản Windows để đọc khóa này. Chọn một nguồn:

- `AUDIT_KEY`: 64 ký tự hex, được hệ thống triển khai cấp qua môi trường chạy.
- `AUDIT_KEY_FILE`: đường dẫn tới file UTF-8/ASCII chứa đúng 64 ký tự hex, có thể có newline cuối. Thích hợp với secret mount hoặc file cấu hình riêng ngoài source control và DB. Nếu đặt cả hai, `AUDIT_KEY` được ưu tiên như trước.

File chứa khóa dạng rõ, **không tự được mã hóa**. Bảo vệ bằng quyền hệ điều hành: trên Linux/macOS cấp quyền 600 và thư mục 700 cho tài khoản chạy dịch vụ; trên Windows giới hạn ACL cho tài khoản chạy dịch vụ. Backend từ chối file có quyền group/other trên POSIX. Windows ACL phải được cấu hình khi triển khai, không được backend tự nới quyền. Không đưa khóa vào API, giao diện, log hoặc Git. Tài khoản quản trị hệ điều hành vẫn có thể đọc file.

Đổi máy/hệ điều hành: chuyển DB và **chính khóa đang dùng** qua kênh riêng, cấp lại đường dẫn/quyền cho dịch vụ. Không sinh khóa mới khi thiếu file: backend dừng thay vì làm dữ liệu cũ không đọc được. Mất cả khóa và bản sao khóa đồng nghĩa không thể đọc S và các trường DB đã mã hóa.

## Chuyển bản demo cũ

Trên tài khoản Windows từng bảo vệ khóa, chạy `backend/.venv/Scripts/python.exe scripts/migrate_persistence_key.py --apply` từ thư mục repo. Công cụ chỉ mở khóa cũ một lần, ghi **cùng khóa** vào `.runtime/persistence-secrets/persistence.key` với quyền riêng, đối chiếu đọc/giải mã, rồi đổi `backend/.env`. Không sửa DB, thẻ, PIN hoặc tạo khóa thay thế. File khóa cũ vẫn giữ nguyên. Khởi động lại backend để nạp cấu hình.

DPAPI chỉ còn trong công cụ chuyển đổi một lần và các công cụ Windows cũ ngoài backend; không phải điều kiện chạy backend mới. Toàn bộ Oracle simulator, driver PC/SC và script khởi động Windows cần được cấu hình phù hợp nếu triển khai trên hệ điều hành khác; thay cách giữ khóa không tự chuyển cả hệ thống sang Linux/macOS.

Backup toàn hệ thống đưa file khóa đang cấu hình vào **archive đã mã hóa**, không tạo bản sao khóa rời. Cơ chế mã hóa/giữ khóa backup Windows hiện có là phần riêng, chưa được thay đổi trong tác vụ này.
