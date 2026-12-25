# Kiểm tra trạng thái thẻ và tải lại dữ liệu

Mở web `http://127.0.0.1:5173`, đăng nhập Admin hoặc Approver, bấm **Dịch vụ thẻ** để xem Backend, Bridge và Đầu đọc.

- **Đã nhận diện:** Windows nhận diện đầu đọc Oracle; chưa xác thực PIN.
- **Đã kết nối:** bridge đang giữ kết nối của phiên hiện tại.
- **Đang được sử dụng:** đầu đọc/bridge đang bận hoặc thuộc phiên khác.
- **Không tìm thấy / Không kiểm tra được / Mất kết nối:** trạng thái lỗi thực tế; không mặc định báo sẵn sàng.

Thông tin được kiểm tra định kỳ 10 giây khi trang hiện; thao tác thẻ kích hoạt đọc lại. Nếu bridge ngừng phản hồi, chip chuyển mất kết nối trong khoảng 20–22 giây. Việc kiểm tra trạng thái không gửi APDU, không nhập PIN và không chiếm đầu đọc. Kết nối/xác thực/cấp thẻ vẫn thực hiện trong khung thao tác riêng.

**Tổng quan Admin** gồm tài khoản, dự án, thẻ hoạt động, thẻ cần kiểm tra, cảnh báo và 5 hoạt động gần đây; phần giám sát dự án nằm riêng. Cảnh báo tính trong 14 ngày, số thẻ cảnh báo không cộng trùng khi cùng thẻ có cả PIN và khóa đến hạn.

Dữ liệu danh sách gần đây được giữ trong bộ nhớ 15 giây, danh mục 30 giây để trở lại tab không gọi lặp ngay. Khi thao tác thành công, các trang tiếp tục vô hiệu hóa dữ liệu liên quan; khi chuyển dự án chỉ nạp dữ liệu có khóa truy vấn dự án tương ứng. Quyền và các kiểm tra quyết định quan trọng không dùng khoảng chờ cache này. Đăng xuất xóa toàn bộ cache của phiên.

Không đổi applet, PIN, hạn mức, cấu trúc database hoặc ảnh NVM trong thay đổi giao diện này.

## Đợt tiếp theo 14/12/2026

Chip Dịch vụ thẻ đã được loại khỏi layout theo yêu cầu; nội dung ở đầu tài liệu về chip chỉ là hướng dẫn của phiên bản trước. Trạng thái thao tác thực tế nằm trong khung kết nối Oracle. Thông tin kỹ thuật được bỏ khỏi trang Approver.

Cache thường hiện 30 giây; các truy vấn quyền/thẻ/xác minh/decision tiếp tục đọc mới. Danh mục và các trang được tải theo nhu cầu; main bundle khoảng 401 kB so với 605 kB trước đợt này. Không hiển thị banner nền khiến trang nhảy. Tìm người dùng chờ ngừng gõ 250ms. Kiểm tra web thật ghi nhận 0 lần gọi lại danh sách khi vừa rời và trở lại trong khoảng cache.

Tài khoản nằm tại `/account`, có menu riêng và đổi mật khẩu. Bỏ hai mục trùng trong dropdown góc phải; vẫn đăng xuất tại đó.

## Giữ kết nối thẻ qua điều hướng

Kết nối thẻ thuộc phiên đăng nhập, không thuộc trang con. Chọn đúng thẻ và kết nối một lần ở Thẻ của tôi; chuyển qua Hồ sơ, PIN, Hạn mức hoặc Tài khoản vẫn giữ kết nối. Bấm Ngắt kết nối tại Thẻ của tôi hoặc đăng xuất để giải phóng. Đổi PIN/kết thúc nghiệp vụ/hết TTL chỉ xóa quyền xác thực; nghiệp vụ sau vẫn yêu cầu PIN thích hợp.

Tab PIN chỉ chứa form đổi PIN. Không có nút đầu đọc/kết nối/log APDU ở đó. Nếu chưa kết nối hoặc thẻ không khớp tài khoản, trang báo rõ và không cho ghi PIN. Khung session ẩn dùng postMessage và tồn tại ở Workspace; không đưa lại chip Dịch vụ thẻ lên giao diện.

## Phiên đăng nhập khi sửa giao diện

Vite Fast Refresh giữ token và hạn phiên trong object bộ nhớ HMR; đổi code trang hoặc remount AuthProvider không yêu cầu đăng nhập lại nếu phiên còn hạn. Đã kiểm chứng trên web thật, giữ nguyên route và document. Đăng xuất, hết hạn hoặc backend trả 401 vẫn kết thúc phiên. Không lưu token vào localStorage/sessionStorage/cookie. F5 hoặc full reload vẫn tạo bộ nhớ mới nên cần đăng nhập lại; thay đổi này chỉ giải quyết cập nhật nóng khi phát triển.
