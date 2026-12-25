# Tài khoản ReleasePass mock

Chạy `npm.cmd run dev:mock` trong `web/` trên PowerShell. Mật khẩu mock mặc định là `releasepass-demo`. Có thể đặt `VITE_DEV_SEED_PASSWORD` thành giá trị `DEV_SEED_PASSWORD` của môi trường dev. Tài khoản và quyền theo `docs/ROLE_SPEC_3.md` mục 9.

| Tài khoản | Quản trị hệ thống | Vai trò dự án |
| --- | --- | --- |
| admin | Có | — |
| dev1 | — | DEVELOPER P1-Demo |
| appr1 | — | APPROVER P1-Demo |
| appr2 | — | APPROVER P1-Demo |
| dev_appr | — | DEVELOPER + APPROVER P1-Demo |
| multi1 | — | DEVELOPER P1-Demo, APPROVER P2-Other |
| admin_appr | Có | APPROVER P1-Demo |

Mỗi dự án có môi trường `staging`, thiết bị `emulator-5554` và một runner. P1 có dữ liệu yêu cầu và lượt triển khai mẫu. P2 minh họa dự án chưa có yêu cầu hoặc lượt triển khai. Đăng nhập lại sau khi tải lại trang.

P1-Demo có hai bản APK mẫu. Lượt triển khai thành công dùng bản 1.0.0. Dùng dev1 để kiểm tra kho APK, yêu cầu, triển khai và tải CSV. Dùng appr2 để xem cảnh báo PIN và thử phân trang hai biên nhận mẫu. P2-Other là dự án mẫu cho trạng thái rỗng.

Để thử ký, đăng nhập appr1 và mở yêu cầu Bản phát hành staging trong Hàng chờ duyệt. Chọn Xem và ký duyệt, xác nhận đã kiểm tra APK, lấy bản cần ký rồi mở thẻ. Trong bridge giả, kết nối thẻ và chọn Mô phỏng xác thực PIN và ký duyệt. Đăng xuất và đăng nhập appr2 trong cùng tab để chọn lượt duyệt, runner và mô phỏng chạy. MSW giữ dữ liệu trong bộ nhớ tab qua các lần đổi tài khoản.

Đăng nhập admin để thử quản trị người dùng, dự án, môi trường, runner, thẻ và audit. Token runner chỉ hiện trong dialog tạo mới. Các thay đổi mock được giữ trong bộ nhớ tab.
