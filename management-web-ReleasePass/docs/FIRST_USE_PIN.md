# PIN lần đầu và thông báo

Áp dụng cho tài khoản mới được Admin tạo từ đợt cập nhật này. PIN thẻ khác mật khẩu đăng nhập web.

1. Admin tạo tài khoản và gán Developer hoặc Approver trong dự án.
2. Admin cấp thẻ giả lập riêng và ghi hồ sơ/ảnh như bình thường. Bridge đặt PIN ban đầu là `111111`; không lưu PIN trong PostgreSQL.
3. Người dùng đăng nhập web. Chưa cấp thẻ thì hiện Chờ cấp thẻ. Đã cấp thẻ thì chỉ hiện Thiết lập PIN của bạn, tự kết nối đúng thẻ.
4. Nhập PIN mới đúng 6 chữ số và nhập lại. PIN ban đầu để trống được hiểu là `111111`; nếu Admin đã đặt lại PIN thì nhập PIN được cấp lại vào ô PIN hiện tại.
5. Sau bằng chứng đổi PIN hợp lệ có chữ ký thẻ, backend mở nghiệp vụ và gửi thông báo tới chủ thẻ/Admin. F5 hoặc đi thẳng URL không bỏ qua được bước này.

PIN sai vẫn trừ lượt trên thẻ; tối đa 3 lần liên tiếp. Admin đặt lại PIN trên cùng thẻ mới có recovery không tự hoàn tất kích hoạt thay người dùng. Không có chức năng xem PIN cũ.

Chuông thông báo ở đầu trang: tài khoản mới, cấp thẻ, hoàn tất kích hoạt. Mỗi người chỉ xem/đánh dấu đã đọc thông báo của mình; 10 mục/trang. Nội dung thông báo trong DB được mã hóa AES-GCM.

Hai thẻ cũ approver/tutu giữ nguyên theo lựa chọn của chủ dự án; không đổi Card ID, khóa, PIN hoặc ảnh NVM. Vì quên PIN và applet cũ không có recovery, không thể khôi phục dữ liệu chưa đồng bộ bằng quyền Admin. Không áp chính sách PIN ban đầu hồi tố lên các tài khoản cũ.

## Kiểm tra

- Oracle native: PIN mặc định, PIN sai, PIN trùng, khóa/khôi phục trước kích hoạt, bằng chứng đổi PIN, restart còn dữ liệu.
- Oracle native: khôi phục PIN giữ hồ sơ/ảnh/hạn mức/biên nhận; Developer và Approver dùng VM/cổng riêng đồng thời.
- PostgreSQL: thông báo riêng theo chủ sở hữu, 21 thông báo chia 10/10/1, ciphertext trong bảng.
- Web: 172 unit test; lint/typecheck/build; frame thật trên Edge 1440 và 390 px với API thẻ được chặn giả lập để không chạm thẻ người dùng.
