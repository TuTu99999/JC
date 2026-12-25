# Đăng nhập và kết nối Android

- App xác thực tài khoản với backend rồi kiểm tra `/me` trước khi tạo phiên trong app. Tài khoản Admin không có membership Developer/Approver bị từ chối ngay tại form, với thông báo dùng trang quản trị web. Tài khoản chưa có vai trò di động cũng ở lại form.
- Khi từ chối, app thu hồi đúng token vừa tạo bằng `/auth/logout`; không đăng xuất phiên web của người dùng. Nếu không gọi logout được, app vẫn không giữ token/không mở workspace.
- Admin có membership nghiệp vụ rõ ràng vẫn được dùng phần nghiệp vụ tương ứng. Quyền dựa trên dữ liệu backend, không dựa trên tên đăng nhập. Màn hình thiếu quyền vẫn giữ làm chốt bảo vệ khi vai trò bị thu hồi giữa phiên.
- Ẩn nút Cài đặt kết nối ở màn hình đăng nhập. App dùng địa chỉ đã lưu hoặc địa chỉ cấu hình khi build; backend/bridge bản lab là `http://127.0.0.1:8001` và `http://127.0.0.1:8766` qua ADB reverse.
- Mục Tài khoản có **Kết nối nâng cao** để cấu hình dịch vụ/mã ghép nối. Không đặt mã ghép nối trong APK, SharedPreferences hoặc log; nó vẫn giới hạn theo phiên.
- Nếu để trống đầu đọc, app hỏi bridge danh sách thật, chọn đầu đọc Oracle duy nhất hoặc đầu đọc duy nhất hiện có. Nếu không có hoặc có nhiều đầu đọc không phân biệt được, dừng và yêu cầu chọn trong phần nâng cao. Không tự đổi thẻ hoặc thử PIN.
- Khi đóng gói cho máy chủ khác, phải cấp địa chỉ backend đúng khi build hoặc bằng cấu hình triển khai. Chỉ đổi tên/ẩn nút không tự tạo mạng giữa các máy.

Kiểm tra: unit đăng nhập/thu hồi token/role kết hợp, chọn đầu đọc thực và trường hợp mơ hồ; instrumentation `LoginAccessSmokeTest` chạy opt-in với thông tin nhập qua file riêng của app, không đóng gói mật khẩu vào APK. Không dùng PIN và không sửa dữ liệu thẻ.

Kết quả 21/12/2026: 205 unit đạt, 0 lỗi; lint 0 lỗi/74 cảnh báo hiện có. Build live APK và instrumentation đạt. Ca UI thật trên Pixel_7 đạt: nút cấu hình bị ẩn, Admin thuần bị từ chối tại form và không có phiên app, Approver đăng nhập được. Lần kiểm tra đầu bị hết thời gian trong lúc Gradle/lint vẫn chạy; chạy lại sau build cuối đạt trong khoảng 10 giây. Đã cài APK cuối và mở lại màn hình đăng nhập, file thông tin thử riêng đã xóa; không nhập PIN hoặc sửa thẻ.
