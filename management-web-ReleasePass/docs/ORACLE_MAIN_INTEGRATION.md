# Web và Android với thẻ Oracle · 11/12/2026

## Phiên bản mã nguồn

- BE/FE: `Thees-Anh/management-web-ReleasePass`, main tại `c1583245458560e41ac1ed7609a0005b06da77d4`; bản tích hợp trên `codex/upstream-main-20261211`.
- Android: `huuxuan0711/Smart-Card`, main tại `82f7ae63361b8254f86bc6e90f33a082ba2e36a2`; bản tích hợp trên `codex/integrate-main-20261211`.
- Web dùng ba vai trò Admin, Developer, Approver. Android cung cấp nghiệp vụ Developer/Approver; quản trị ở web. Admin không tự có quyền của hai vai trò dự án.

## Hệ thống đang dùng dữ liệu nào?

**Bản tích hợp dùng PostgreSQL `releasepass_upgrade_20261211`.** Đây là bản sao từ DB gốc, đã được bổ sung cấu trúc mới và đối chiếu 37 bảng trước/sau chuyển đổi. Mã định danh, khóa, dữ liệu mã hóa, lịch sử và bộ đếm cũ được giữ nguyên.

DB gốc `releasepass_original` vẫn ở revision legacy `0017`, chưa chuyển đổi. Không chạy migration main trực tiếp lên DB này: cùng mã revision nhưng hai nhánh có cấu trúc khác nhau. Công cụ xét duyệt yêu cầu xác nhận riêng trước bước thay đổi DB gốc. Script `scripts/migrate_legacy_native.py` thực hiện các thay đổi còn thiếu trong một transaction, kiểm tra khóa giải mã và đối chiếu toàn bộ dữ liệu trước khi đổi dấu revision.

Bản nguồn trước cập nhật được giữ tại `D:\JavaCard\build\befe-before-main-20261211`. Không xóa thư mục đó trong giai đoạn chuyển tiếp: nó còn phục vụ backup DB gốc.

## Khởi động

Chạy PowerShell một lần:

```powershell
Set-Location -LiteralPath 'D:\JavaCard\management-web-ReleasePass'
& '.\scripts\start-oracle-demo.ps1'
```

Nạp mã mới: `-RestartBackend` cho backend, `-RestartBridge` cho bridge. Không tắt bridge bằng `Stop-Process`/Task Manager: `-RestartBridge` để bridge xử lý xong yêu cầu, tắt nguồn và ghi NVM từng thẻ ảo; tắt cưỡng bức để lại simulator giữ cổng (190xx) khiến thẻ đó không kết nối lại được.

- Web thật: <http://127.0.0.1:5173>
- API: <http://127.0.0.1:8001/docs>
- Khung thao tác thẻ: bridge `127.0.0.1:8766`, được web mở tự động.
- Log APDU: <http://127.0.0.1:8766/apdu-monitor> — đăng nhập Admin.
- App: `D:\JavaCard\Smart-Card\app\build\outputs\apk\live\debug\app-live-debug.apk`.

Máy ảo Pixel_7 dùng cấu hình trong `D:\Android_AVD`, đã tăng userdata từ 6144 lên 6244 MiB và mở rộng filesystem; không wipe dữ liệu. Lệnh mở:

```powershell
$env:ANDROID_USER_HOME = 'D:\Android_AVD'
$env:ANDROID_EMULATOR_HOME = 'D:\Android_AVD'
& 'C:\Users\ASUS\AppData\Local\Android\Sdk\emulator\emulator.exe' -avd Pixel_7 -no-snapshot-load -gpu swiftshader -feature -Vulkan
```

Chỉ mở một instance Pixel_7. Nếu đã chạy headless thì đóng đúng instance bằng `adb emu kill` trước khi mở cửa sổ; không dùng wipe-data.

## Kết nối app

Khi Emulator dùng kết nối đảo cổng:

```powershell
$env:ANDROID_USER_HOME = 'D:\Android_AVD'
& 'C:\Users\ASUS\AppData\Local\Android\Sdk\platform-tools\adb.exe' reverse tcp:8001 tcp:8001
& 'C:\Users\ASUS\AppData\Local\Android\Sdk\platform-tools\adb.exe' reverse tcp:8766 tcp:8766
```

Trong phần cấu hình kết nối của app, dùng backend `http://127.0.0.1:8001`, bridge `http://127.0.0.1:8766`, đầu đọc **Oracle Java Card PCSC Reader 0**. Mã ghép nối đọc cục bộ từ `.runtime\bridge\bridge-token.txt`; chỉ nhập trong app, không gửi vào chat hay đưa vào tài liệu công khai. Mã ghép nối chỉ giữ trong bộ nhớ của phiên app.

Một đầu đọc chỉ giữ một thẻ và một phiên đăng nhập tại một thời điểm. Ngắt kết nối hoặc đóng khung thẻ ở web trước khi dùng app; làm tương tự khi chuyển ngược lại.

Sau nghiệm thu, đầu đọc đang chọn ảnh **E2E main ef4f451c**, thuộc tài khoản thử riêng. Khi dùng lại tài khoản cũ, Admin chọn lại ảnh thẻ tương ứng trong bước chọn thẻ; không cấp lại PIN hay tạo lại danh tính chỉ vì đang đặt nhầm ảnh. Các ảnh cũ vẫn còn nguyên.

## Demo từ giao diện

1. **Admin web:** tạo người dùng, gán Developer/Approver vào đúng dự án; cấu hình package/chứng chỉ APK và thiết bị/runner.
2. **Admin web → Quản lý thẻ → Cấp thẻ:** chọn Approver chưa có thẻ active; tạo/chọn ảnh Oracle trống; kết nối đúng đầu đọc Oracle; nhập mã nhân viên, hồ sơ và ảnh; nhập PIN sáu số trong khung bridge để cấp thẻ. Hồ sơ/ảnh được ghi lên thẻ thật.
3. **Admin web → Cấp hạn mức:** tạo khoản cấp cho đúng Card ID.
4. **Approver web/app:** chọn thẻ đã cấp cho mình, kết nối và nhận khoản cấp bằng PIN. Tạo khoản cấp chưa cộng ngay số dư; số dư tăng sau khi chữ ký nhận được xác minh.
5. **Developer web/app:** tải APK đã ký hợp lệ và khớp chính sách dự án; tạo yêu cầu với APK, môi trường, thiết bị và Approver; gửi duyệt.
6. **Approver web/app:** xem bản so sánh APK; xác nhận nội dung, tạo phiên ký; nhập PIN trong bridge/app và ký bằng khóa riêng trên Oracle.
7. **Approver web/app:** kiểm chứng chữ ký, chuẩn bị triển khai, xác nhận thiết bị và chạy runner. Chỉ đúng người chuẩn bị được chạy. Không tự triển khai yêu cầu do chính mình tạo, kể cả tài khoản có nhiều vai trò.
8. **Rollback:** Developer chọn một lượt triển khai cũ thành công, tạo và gửi yêu cầu rollback; Approver ký một quyết định mới rồi triển khai.
9. **Đổi hồ sơ/ảnh:** Admin tạo phiên sửa; chủ thẻ xem thông tin và xác nhận PIN trên web/app. Mã nhân viên không thay đổi. Chủ thẻ tự sửa email theo quyền cho phép.
10. **Đổi PIN:** Approver → Thẻ của tôi → PIN & bảo mật. PIN mới đúng sáu số, khác PIN hiện tại và lần liền trước; dữ liệu trên thẻ được mã hóa lại, phiên cũ kết thúc.
11. **Biên nhận:** chủ thẻ đọc, lưu trữ lên backend; backend xác minh và lưu bền trước khi trả ACK dọn bộ nhớ thẻ. Không ghi đè lịch sử chưa lưu trữ.

Hai APK nhẹ dùng thử riêng ở `D:\JavaCard\build\native-main-e2e-apk`, package `com.releasepass.integration.d20261211`. Chính sách dự án phải khớp package và chứng chỉ thực tế của chúng. Không dùng các APK `unsigned`/`tampered` cho luồng thành công.

## Các điểm nối đã sửa

- Khung `/frame/{flow}` thật cho kết nối, cấp thẻ, ký/hủy, nhận hạn mức, đổi PIN, xác nhận hồ sơ và triển khai. Chỉ cho phép nhúng bởi web cục bộ 5173.
- Web truyền phiên đăng nhập trong bộ nhớ qua postMessage đến đúng origin/cửa sổ/flow/operation. PIN nằm trong khung bridge; token và PIN không vào URL hoặc browser storage.
- Loại đầu đọc JCIDE khỏi lựa chọn mặc định của khung Oracle.
- Cấp thẻ dùng cùng Enrollment ID của backend mới, đưa hồ sơ/ảnh từ form thật vào metadata mã hóa trước khi cá nhân hóa.
- `/me/cards` dành cho danh sách thẻ của người đăng nhập. `/cards` vẫn dành cho Admin; mock cũng thực thi phân biệt này.
- Hồ sơ Oracle hỗ trợ phiên Admin tạo và chủ thẻ xác nhận, chặn dữ liệu thay thế tùy ý từ phía chủ thẻ; ràng buộc owner/card/key/profile version/session/expiry.
- Adapter native giữ descriptor TLV, biên nhận V3 và bằng chứng ECDSA; runner kiểm tra chúng cùng SHA-256 APK trước commit/cài đặt.
- App dùng runner native theo vai trò Approver. Bộ khôi phục giữ thao tác chưa rõ kết quả và đối chiếu backend trước khi cho lặp lại.

## Dữ liệu và backup

- Không thay `.nvm` bằng RAM; các ảnh nằm trong `D:\JavaCard\data\oracle-card` và `data\oracle-cards`.
- PostgreSQL giữ mã hóa AES-256-GCM với khóa bảo vệ cục bộ cũ. Không tạo khóa mới để đọc ciphertext cũ.
- Đã kiểm tra phục hồi backup trước cập nhật và xác nhận task 21h tự chạy ngày 11/12: DB gốc có archive `rpstack-20261211T210014-e0b4db94.rpsys`; DB tích hợp có archive `integration/rpstack-20261211T210054-0c980439.rpsys`. Cả hai có bản trên D/E và gồm NVM.
- Task Windows `ReleasePass-Full-Backup-21h` gọi `scripts/backup_transition.py --due`, giữ lịch cũ và sao lưu cả DB gốc lẫn bản tích hợp trong giai đoạn chuyển tiếp. Không cần mở Codex.
- Bản backup DB gốc ở `D:\JavaCard\backups\full\synchronized` và `E:\ReleasePassBackups\full\synchronized`; bản DB tích hợp nằm trong thư mục con `integration`. Tách bộ lưu giữ để hai DB không dọn nhầm backup của nhau; mỗi bộ giữ chính sách 7 bản ngày + 4 bản tuần.
- Không tự xóa DB cũ, ảnh thẻ cũ, labs hoặc thư mục nguồn lưu trữ.

## Kiểm thử và bằng chứng

Kết quả từng lần chạy và các giới hạn còn mở được ghi tại `docs/INTEGRATION_ACCEPTANCE_20261211.md`. Tệp `.runtime/*access.json`, `oracle-live-test.json` và dữ liệu thẻ thử có chứa bí mật demo, không commit/push.
