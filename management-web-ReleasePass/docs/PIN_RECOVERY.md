> **Luồng hiện hành cho thẻ cấp mới:** [Admin duyệt, chủ thẻ tự đặt PIN](OWNER_PIN_RECOVERY.md). Phần dưới mô tả cơ chế Admin đặt PIN của CAP legacy; không dùng luồng đó cho thẻ custody mới. Không nâng cấp tại chỗ các thẻ cũ.

# Đặt lại PIN trên cùng thẻ — Admin

## Thao tác

Admin → Quản lý thẻ → Xem chi tiết đúng chủ thẻ → Khôi phục PIN.

1. Nhập lý do và bấm Tiếp tục đặt lại PIN.
2. Trong khung Oracle, chọn đúng đầu đọc rồi Kết nối thẻ. Card ID phải khớp thẻ đang quản lý.
3. Nhập PIN mới đúng 6 chữ số và nhập lại; không được dùng PIN hiện tại hoặc PIN liền trước.
4. Bấm Đặt lại PIN và mở khóa. Chỉ báo thành công khi thẻ đã ký bằng chứng và backend chấp nhận.
5. Admin ngắt kết nối hoặc đăng xuất để bàn giao đầu đọc. Approver đăng nhập bằng tài khoản của mình, kết nối và xác thực bằng PIN mới. Số lượt nhập sai trở lại 3. Việc hoàn tất khôi phục tự kết thúc xác thực cũ, không tự ngắt kết nối đang thuộc phiên Admin.

Không cần PIN cũ. Admin không xem được PIN cũ. Giữ Card ID, khóa ECDSA, hồ sơ, ảnh, hạn mức, counter và các biên nhận trên thẻ. Backend kết thúc phiên thẻ và vô hiệu hóa các lượt duyệt/challenge chưa sử dụng trước khôi phục; dữ liệu lịch sử vẫn được giữ.

## Điều kiện tương thích

**Chỉ thẻ đã cài applet có khả năng khôi phục mới dùng được.** Lệnh capabilities `80 16` trả byte bổ sung tại vị trí 11 bằng 1. Applet cũ báo PIN_RECOVERY_UNSUPPORTED, giữ nguyên dữ liệu. Không thể bổ sung khóa khôi phục vào ảnh NVM cũ chỉ bằng đổi web/bridge. Không ghi đè CAP vào thư mục ảnh thẻ cũ hoặc bỏ kiểm tra fingerprint.

Từ bản này, Tạo thẻ trống dùng CAP `D:\JavaCard\build\card-recovery\releasepass\card\javacard\card.cap` nếu có; các slot đã tạo tiếp tục dùng CAP được ghim với NVM của chúng. Build bằng `D:\JavaCard\.venv\Scripts\python.exe D:\JavaCard\scripts\build_card.py --output-dir D:\JavaCard\build\card-recovery`.

## Thiết kế mật mã

- Dữ liệu tiếp tục mã hóa AES-128-CBC + AES-CMAC bằng khóa dẫn xuất từ PIN (PBKDF2-HMAC-SHA256 và bí mật riêng thẻ).
- Applet lưu thêm hai bản capsule mã hóa của cặp khóa dữ liệu, bảo vệ bằng các khóa wrapping độc lập dẫn xuất từ bí mật riêng của thẻ. Capsule không chứa PIN và không có APDU xuất khóa này.
- APDU `80 77` nhận PIN mới tại bridge, tạo nonce và commitment HMAC; applet ký yêu cầu bằng ECDSA. Backend chỉ nhận nonce/commitment/generation/chữ ký, không nhận PIN hoặc hash trực tiếp của PIN để dò offline.
- Backend chỉ Admin được phát vé khôi phục, ràng buộc phiên đăng nhập, thẻ, chủ thẻ, phiên bản khóa, generation, nonce và commitment. Vé được ký bởi authority và có thời hạn ngắn.
- APDU `80 78` kiểm chữ ký authority và challenge còn trong RAM, mở capsule trong thẻ, dẫn xuất khóa mới và mã hóa lại toàn bộ bản ghi vào bank chưa hoạt động. PIN, con trỏ bank, generation và capsule được chuyển cùng transaction. Dữ liệu khóa tạm bị xóa khi kết thúc.
- Mất điện trước commit dùng PIN/bank cũ; sau commit dùng PIN/bank mới. Thẻ lưu digest vé cuối để ký lại bằng chứng nếu mất phản hồi, không áp dụng reset lần thứ hai. Vé cũ sau một thay đổi PIN khác bị từ chối.
- Thẻ không có đồng hồ riêng: thời gian dựa trên watermark authority và challenge mới của phiên; không tuyên bố tự kiểm thời gian thực khi ngoại tuyến.
- Bridge có thể lấy lại bằng chứng công khai từ thẻ sau mất phản hồi. Thao tác chưa được đối chiếu không được coi là thành công; không cấp quyền phát hành dựa trên thông báo UI.

## API

- `POST /oracle/cards/{card_id}/pin-resets` (Admin + Idempotency-Key): tạo ý định, chỉ có reason.
- `GET /oracle/pin-resets/{id}`: đọc ý định trong cùng phiên Admin.
- `POST /oracle/pin-resets/{id}/ticket`: yêu cầu đã được thẻ ký, không chứa PIN.
- `POST /oracle/pin-resets/{id}/complete`: bằng chứng ECDSA + generation, đối chiếu trạng thái.
- `/replay-ticket`: chỉ cùng phiên Admin, dùng đối chiếu phản hồi thất lạc; không phải API đọc PIN.
- `/card-console/pin-reset`: endpoint cục bộ của bridge, cùng origin, kiểm role Admin và kết nối đúng thẻ. PIN mới chỉ đi từ frame cục bộ vào applet.

Không xóa, thay thế hay sửa dữ liệu các thẻ cũ trong kiểm thử. Bộ thử Oracle dùng NVM và schema PostgreSQL riêng.
