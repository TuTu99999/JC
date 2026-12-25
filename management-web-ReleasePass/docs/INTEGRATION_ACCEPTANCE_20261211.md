# Nghiệm thu tích hợp Oracle, web và Android · 11/12/2026

## Phạm vi và dữ liệu

Nối main mới của BE/FE và Android với applet Oracle V3 hiện có, theo ba vai trò Admin/Developer/Approver. Không tạo lại khóa thẻ cũ, không ghi đè NVM, không sửa labs. Tài khoản, dự án và ảnh Oracle phát sinh khi nghiệm thu thuộc dữ liệu thử riêng.

Web/API hiện chạy trên DB **`releasepass_upgrade_20261211`**, bản sao của `releasepass_original`. DB gốc chưa chuyển đổi; bước đó bị bộ xét duyệt tự động chặn và cần xác nhận riêng. Bản tích hợp vẫn chứa dữ liệu cũ từ lúc sao chép, đồng thời có các bản ghi nghiệm thu mới.

## Kiểm thử tự động

| Phần | Kết quả/bằng chứng |
|---|---|
| Backend lint, typecheck | Ruff đạt; mypy đạt 73 module |
| Backend API/PostgreSQL/Oracle | **296/296 đạt**, gồm các bài Oracle native; `.runtime/final-backend-tests.log`, 810 giây |
| Web lint, typecheck, build | Đạt; Vite có cảnh báo kích thước chunk JS |
| Web unit | 90 ca đạt, gồm kiểm tra origin/source/flow/op trước khi chuyển phiên vào iframe |
| Web mock E2E | 65/65 đạt trong một lần chạy với một worker; `.runtime/final-web-e2e.log` |
| Android build, unit, lint | Build live + APK instrumentation đạt; 196 ca unit; lint 0 lỗi, 79 cảnh báo; `D:\JavaCard\build\android-main-final-checks.log` |

Các bài browser ban đầu gặp crash thiếu bộ nhớ khi chạy đồng thời nhiều worker; đã chạy lại tuần tự và đạt. Một ca self-approval từng dùng API danh sách Admin; đã đổi test sang API thẻ cá nhân, vẫn xác nhận 403 `SELF_APPROVAL_FORBIDDEN`.

## Nghiệm thu thật, không dùng thẻ mock

| Luồng | Kết quả |
|---|---|
| React Admin tạo Enrollment, chọn ảnh thẻ trống, nhập hồ sơ/ảnh và PIN | Thẻ được cá nhân hóa bằng APDU tới Oracle; Card ID của cùng enrollment được ghi nhận ở backend |
| Approver web nhận khoản cấp bằng PIN/ECC | Số dư trên thẻ và backend được đối soát; Admin tạo khoản cấp chưa tự cộng số dư |
| Đổi PIN trên web | Thế hệ PIN tăng, phiên kết thúc; dùng PIN mới trong các luồng tiếp theo |
| Web xem APK, tạo challenge và ký | Oracle ký descriptor TLV V3; backend chấp nhận và kiểm chứng chữ ký |
| Web chuẩn bị và triển khai | Approver chuẩn bị qua web, runner kiểm chứng bundle, cài APK v2 thật lên Pixel_7 và trả SUCCEEDED |
| Web chủ thẻ xác nhận hồ sơ Admin | Nội dung server đã chuẩn bị được ghi và đọc lại từ thẻ; phiên ProfileChange chuyển COMPLETED |
| Web lưu trữ biên nhận | Backend xác minh và lưu trước ACK; số biên nhận trên thẻ được cập nhật |
| Android Developer → Approver → runner | Trong tiến trình Android thật: upload/tạo/gửi yêu cầu v1, ký Oracle, cài v1; lặp với v2; Developer tạo rollback, ký quyết định mới và cài lại v1. Đối chiếu Android package: versionCode=1, versionName=1.0-ui sau rollback |
| Android hồ sơ, hạn mức, PIN và biên nhận | Chủ thẻ nhận yêu cầu Admin, nhập PIN để ghi hồ sơ; đọc lại đúng hồ sơ; nhận khoản cấp; archive biên nhận; đổi PIN; kết nối lại bằng PIN mới và đọc được dữ liệu đã mã hóa lại |
| Giao diện Android thật | Đăng nhập bằng form, chọn dự án từ danh sách, cấu hình kết nối trên màn hình, bấm kết nối Oracle, nhập PIN trong dialog và đọc hồ sơ; đạt |

Bằng chứng:

- `.runtime/main-live.report.json`, `.runtime/main-live-web.png`: web/Oracle thật.
- `.runtime/android-oracle-e2e.log`: `OracleLiveIntegrationTest.developerToOracleApprovalInstallationAndRollback`, OK.
- `.runtime/android-profile-e2e.log`: `ownerConsentQuotaPinAndArchiveUseOracleCard`, OK.
- `.runtime/android-ui-e2e.log`, `.runtime/android-ui.png`: `OracleUiSmokeTest`, OK.
- Các ca native dùng ảnh riêng trong thư mục pytest: PIN sai/khóa, đổi PIN/hết hạn, ảnh/hồ sơ, lưu bền sau restart, hạn mức cuối, chữ ký sai/chỉnh bundle, hủy duyệt, quay vòng khóa và chống phát lại.

Không công khai `.runtime/*access.json`, cấu hình kiểm thử có PIN, token, khóa hay ảnh NVM.

## Backup 21h và dung lượng máy ảo

- Task `ReleasePass-Full-Backup-21h` tự chạy ngày 11/12 lúc 21:00 mà không cần mở Codex.
- DB gốc: `rpstack-20261211T210014-e0b4db94.rpsys`, 988 tệp, phục hồi kiểm tra đạt, có DB và NVM. SHA-256: `eaf53d2713b45f47c5aaeb4f6bb9645bbdaca7d408d7d45ec30b0e96b632b66e`.
- DB tích hợp: `integration/rpstack-20261211T210054-0c980439.rpsys`, 1069 tệp, phục hồi kiểm tra đạt, có DB và NVM. SHA-256: `541466a4e3505f8e004c7c79f39cacdc05b07b711575940b80fe2cf5fe4647d4`.
- Cả hai archive mã hóa AES-256-GCM và có bản trên D/E. Hai bộ có retention riêng.
- Pixel_7 userdata tăng 6144 → 6244 MiB; filesystem đã mở rộng, không wipe. Kiểm tra sau cùng: Android `ro.debuggable=0`, SELinux `Enforcing`, `/data` tổng 6.182.488 KiB. Dung lượng trống thay đổi theo app cài thêm.

## Giới hạn cần trình bày đúng

- Thẻ giả lập Oracle trên laptop, app Android giao tiếp qua bridge. Không tuyên bố Emulator có NFC hay thẻ vật lý.
- Một đầu đọc/ảnh thẻ được một phiên sử dụng tại một thời điểm; ngắt kết nối trước khi chuyển web/app.
- Dữ liệu thẻ và DB là hai nơi lưu khác nhau. Backend đối soát nghiệp vụ, role, thời gian và approval một lần; applet kiểm PIN, mã hóa và ký.
- Bộ nhớ biên nhận hữu hạn: cần archive và ACK hợp lệ; không ghi đè biên nhận chưa lưu bền.
- Cập nhật DB gốc, khôi phục đè dữ liệu hoặc thay applet của thẻ đã cấp là bước riêng, không thực hiện ngầm.
