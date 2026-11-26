# Chu kỳ và tự động thay khóa ký trên thẻ

Admin đặt `key_validity_days` từ 1 đến 365 ngày khi cấp thẻ hoặc qua `POST /cards/{cardId}/rotation-policy`. Mặc định 365 ngày; cảnh báo trước 30 ngày. Đây là giá trị cấu hình của lab, không phải thời hạn bắt buộc của tiêu chuẩn.

Admin chỉ đặt chu kỳ, không nhập/chọn private key và không cần cấp lại thẻ vào mỗi kỳ. Applet tự sinh cặp ECC P-256 mới khi chủ thẻ xác thực PIN sau khi đến hạn. PIN, cardId, khóa AES, hồ sơ, biên nhận và counter ký được giữ nguyên. `keyVersion` tăng và backend đăng ký public key mới. Public key cũ nằm trong `card_key_history` để kiểm chứng lịch sử.

## Cách vận hành

- Web demo có dòng hạn khóa và mục **Admin: chu kỳ hệ thống tự thay khóa**. Người dùng vẫn được nhập PIN khi khóa hết hạn để hoàn tất thay khóa tự động.
- Đến hạn, backend chặn auth proof/ký/prepare/commit mới bằng khóa cũ. Phiên thẻ đóng, challenge chưa dùng vô hiệu, approval ISSUED chuyển REVOKED và job PREPARED chuyển CANCELLED.
- Khi chủ thẻ bấm xác thực PIN như bình thường, bridge phát hiện khóa đến hạn và tự thực hiện quy trình rollover trước khi mở phiên mới. Không có bước Admin nhập khóa hoặc bấm cấp lại.
- Nếu Oracle Simulator chưa chạy hoặc thẻ chưa kết nối/chưa có PIN, hệ thống chờ lần xác thực tiếp theo. Không thể đổi private key trong một thẻ ngoại tuyến hoặc bỏ qua PIN để chạy theo đồng hồ.
- Cảnh báo được lấy qua `GET /cards/key-notices` và thông tin `GET /cards/{id}`. Chủ thẻ chỉ xem thẻ của mình, Admin xem mọi thẻ. Đây là cảnh báo trong ứng dụng/API; chưa gửi email hoặc thông báo ngoài hệ thống.
- Đổi chính sách có thể rút ngắn hạn khóa hiện tại. Tăng chu kỳ chỉ áp dụng đầy đủ cho khóa mới, không gia hạn khóa cũ đã phát hành/hết hạn.

## Giao thức thay khóa

1. Bridge xin `POST /cards/{id}/key-rotations` bằng login của chủ thẻ. Backend kiểm tra chủ thẻ đang hoạt động/có vai trò Approver, thẻ chưa bị thu hồi và khóa đến hạn. Backend giữ một yêu cầu pending duy nhất.
2. Ticket do backend ký chứa rotationId, cardId, userId, phiên bản cũ/mới, SHA-256 public key cũ và nonce. Ticket có domain riêng `RP/ROTATE/v1\0`. Yêu cầu pending bền vững theo phiên bản để phục hồi khi mất mạng; quyền hoàn tất vẫn được kiểm tra lại tại backend. Ticket không tự cho phép phát hành phần mềm.
3. Chủ thẻ nhập PIN; bridge gửi APDU `80 71` kèm envelope ticket. Applet kiểm tra chữ ký backend và toàn bộ binding, sinh khóa trong slot dự phòng.
4. Applet tạo bằng chứng bằng cả private key cũ và mới trên ticket + public key mới, với domain `RP/ROTATE-OLD/v1\0` và `RP/ROTATE-NEW/v1\0` riêng biệt.
5. Applet lưu proof bền vững, rồi chuyển slot khóa và keyVersion trong transaction. Khóa cũ không còn dùng để ký nghiệp vụ, private key cũ được clear sau commit. Public key/proof lịch sử không chứa private key.
6. Bridge gửi proof tới `POST /cards/{id}/key-rotations/{rotationId}/complete`. Backend xác minh cả hai chữ ký, cập nhật khóa hiện hành/hạn mới, vô hiệu quyền cũ và ghi audit `CARD_KEY_ROTATED` trong một transaction.
7. Bridge xác thực lại bằng khóa mới. Nếu mất phản hồi sau khi applet đã chuyển khóa, lần xác thực sau đọc proof bằng APDU `80 72` và gửi lại cùng yêu cầu. Không sinh thêm khóa chỉ để thử lại mạng. Nếu backend đã hoàn tất, completion lặp lại là idempotent.

Ticket pending không phụ thuộc login token cũ: chủ thẻ đăng nhập lại có thể phục hồi, nhưng vẫn cần đúng user, quyền hiện hành, PIN và proof từ thẻ. Thẻ bị thu hồi không được hoàn tất rollover. Rollover không phải cơ chế chữa một private key đã bị lộ; trường hợp nghi lộ phải thu hồi/cấp lại theo quản trị.

## Lịch sử và cài đặt

Approval trước rollover giữ descriptor, chữ ký và keyVersion cũ; public key đúng phiên bản được lấy từ lịch sử. Không biến chữ ký hợp lệ trong lịch sử thành quyền cài mới. Approval chưa dùng của khóa cũ luôn bị vô hiệu.

Mốc quyết định quyền cài là commit. Nếu đã STARTED trước hạn, runner được báo cáo/đối soát sau hạn; approval vẫn CONSUMED. Không chặn report vì khóa hết hạn, không tự cài lại khi chưa rõ kết quả. Runner tự kiểm tra hạn khóa khi nhận bundle trước commit, backend kiểm tra lại tại commit.

## Dữ liệu và giới hạn

Database cũ được thêm cột theo migration: hạn ban đầu = issued_at + 365 ngày, việc mở lại database không kéo dài hạn. `key_expired_at` ghi nhận lần quan sát hết hạn để thay đổi đồng hồ ngược không làm sống lại khóa đã hết hạn. Rollover thành công tạo kỳ mới và xóa latch của khóa hiện hành; lịch sử/audit vẫn được giữ.

Thời gian backend là nguồn kiểm soát. Applet không có đồng hồ đáng tin cậy để tự chạy lúc không được cấp nguồn. Các lệnh APDU mới cần CAP mới; ảnh NVM của applet cũ không tự được sửa cấu trúc. Khi nâng bản lab lần đầu cần lưu ảnh/CAP cũ và cấp một ảnh mới tương thích. Các kỳ thay khóa tiếp theo giữ nguyên thẻ và dữ liệu.

Thẻ giả lập vẫn phụ thuộc bảo vệ laptop/NVM; người có quyền kiểm soát máy không bị ngăn trích xuất/can thiệp chỉ nhờ tính năng thay khóa.

## Kiểm thử

`test_key_lifetime.py`: migration, mốc cảnh báo/hết hạn, phiên cũ, signature/prepare/commit, lịch sử, runner và tự đổi khóa sau PIN.

`test_key_rotation.py`: policy không gia hạn khóa cũ, proof giả mạo, sai chủ thẻ, yêu cầu đồng thời/idempotence, thu hồi khi pending; Oracle thật giữ hồ sơ/biên nhận/AES/counter, khôi phục mất phản hồi qua restart, ký nghiệp vụ bằng khóa mới, và hai fault CAP dừng trước/sau commit chuyển khóa.

Các test dùng NVM/database riêng. Không thay đồng hồ laptop hoặc cố tình làm hết hạn thẻ demo để kiểm thử.
