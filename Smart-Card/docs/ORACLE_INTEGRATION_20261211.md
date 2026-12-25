# Kết nối main Android với Oracle V3 · 11/12/2026

App hiện nối với backend main mới và thẻ Oracle thật qua bridge trên laptop. Hai vai trò nghiệp vụ trên app là Developer/Approver; Admin quản trị ở web. Không gán quyền dựa trên tên tài khoản hay tự coi Admin là Approver.

## Các thay đổi

- Cho Approver triển khai qua `POST /card-console/runner/{id}/run`. Không dùng endpoint runner của mô hình Operator cũ. Vẫn kiểm tra đúng người chuẩn bị, role, trạng thái PREPARED và bằng chứng ở backend/runner.
- Trong **Thẻ của tôi → Thao tác**, chủ thẻ xem phiên sửa hồ sơ do Admin chuẩn bị và nhập PIN để đồng ý ghi. App gửi Change ID; hồ sơ/ảnh được bridge lấy từ server, không nhận bản thay thế tùy ý từ chủ thẻ.
- Sau khi đổi hồ sơ, đọc lại trạng thái ProfileChange ở backend trước khi xóa bản ghi khôi phục. Mất phản hồi giữ thao tác chờ đối soát và không tự lặp PIN.
- Đổi PIN, nhận hạn mức, archive, ký duyệt và rollback tiếp tục dùng APDU/khóa riêng trên Oracle. Không ký thay thẻ trong app.
- Dọn các ca instrumentation tham chiếu form Admin đã được upstream bỏ; quyền quản trị vẫn có test ở web/backend.

## Chạy

1. Bật bộ dịch vụ bằng `D:\JavaCard\management-web-ReleasePass\scripts\start-oracle-demo.ps1`.
2. Bật Pixel_7, nối `adb reverse tcp:8001 tcp:8001` và `adb reverse tcp:8766 tcp:8766`.
3. Cài `app\build\outputs\apk\live\debug\app-live-debug.apk`.
4. App → Kết nối: backend `http://127.0.0.1:8001`, bridge `http://127.0.0.1:8766`; chọn **Oracle Java Card PCSC Reader 0**. Mã ghép nối nằm ở `.runtime\bridge\bridge-token.txt` của repo BE/FE. Không đưa mã đó, PIN hay token vào Git.
5. Đăng nhập bằng tài khoản có Developer/Approver trong dự án. Chủ thẻ phải chọn đúng ảnh Oracle đã cấp cho tài khoản đó. Ngắt kết nối web trước khi dùng app.

Backend tích hợp hiện dùng DB sao chép `releasepass_upgrade_20261211`; DB gốc chưa chuyển đổi. Xem hướng dẫn và báo cáo chung ở `D:\JavaCard\management-web-ReleasePass\docs\ORACLE_MAIN_INTEGRATION.md` và `INTEGRATION_ACCEPTANCE_20261211.md`.

## Kết quả kiểm thử

- Build APK live và instrumentation: đạt.
- Unit: **196 ca**, 0 lỗi.
- Lint: 0 lỗi, 79 cảnh báo từ các phần hiện có.
- `OracleLiveIntegrationTest.developerToOracleApprovalInstallationAndRollback`: chạy trong Android thật, upload/tạo/gửi → ký Oracle → cài v1 → v2 → rollback về v1; đạt, có kiểm tra chặn chạy lại.
- `ownerConsentQuotaPinAndArchiveUseOracleCard`: xác nhận hồ sơ Admin, đọc lại thẻ, nhận hạn mức, archive/ACK, đổi PIN và đọc dữ liệu sau mã hóa lại; đạt.
- `OracleUiSmokeTest`: đăng nhập từ form, chọn dự án, nhập cấu hình kết nối, bấm kết nối, nhập PIN trong dialog và đọc hồ sơ; đạt.

Các ca Oracle thật yêu cầu cấu hình nghiệm thu riêng trong app-private files và mặc định skip nếu không có. Không chạy lại chúng trên thẻ của người dùng hoặc với PIN đoán. Không sao chép app-private PIN về host; cấu hình nghiệm thu không được đóng gói trong APK.

## Rà soát lại buổi tối 11/12

- Chạy mới bằng package `com.releasepass.review.d20261211`, dự án/thẻ mới: upload v1 → ký Oracle → cài v1 → nâng v2 → ký rollback riêng về v1; đạt. Mỗi quyết định trừ đúng một lượt, chạy lại deployment bị từ chối và không trừ thêm.
- React hiển thị ba deployment do Android tạo. Android đọc được deployment v2 do web tạo, rồi xác nhận hồ sơ Admin, nhận thêm hạn mức, archive và đổi PIN; đạt.
- Sửa `BridgeStatus.pinRetries` để cập nhật sau PIN sai và sau PIN đúng.
- Phát hiện lỗi đăng xuất chưa nhả đầu đọc, làm lần đăng nhập kế tiếp bị READER_BUSY. Thêm bước disconnect trước khi xóa phiên, giới hạn 2 giây; lỗi bridge không ngăn đăng xuất và tác vụ cũ không xóa phiên mới.
- Log và kết quả chi tiết nằm ở repo BE/FE: `docs/E2E_REVIEW_20261211.md`, `.runtime/review-*.log`. Các kết quả trước ở phần trên là đợt nghiệm thu đầu, không dùng thay cho lần chạy mới này.
- Kết quả bản sửa cuối: **200 unit đạt**, build live + instrumentation đạt, lint **0 lỗi/79 cảnh báo**. Sau restart NVM, thao tác UI đăng nhập/kết nối/xác thực/đọc thẻ đạt hai lần liên tiếp; đăng xuất có `POST /disconnect` thành công. PIN mới, hồ sơ và hạn mức vẫn còn sau restart.
