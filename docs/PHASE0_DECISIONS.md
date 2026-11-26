# Phase 0 — Hợp đồng và quyết định triển khai

Ngày cập nhật 08/11/2026. Phạm vi triển khai gồm phase 0, 1, 2. Backend và bridge cung cấp OpenAPI/Swagger cho nhóm xây web/app.

## Môi trường

| Hạng mục | Quyết định / bằng chứng |
|---|---|
| IDE / thẻ mục tiêu | VS Code và Oracle Java Card Simulator 26.0 |
| Java Card API | Applet target 3.0.5, runtime Oracle hỗ trợ 3.2 |
| Build applet | Oracle Tools 26.0, JDK 25 `javac --release 8`, verifier bật |
| Host backend/bridge | Python 3.12.10, FastAPI, SQLite; phiên bản thư viện trong requirements.lock.txt |
| Kênh thẻ thật của demo | Windows winscard PC/SC, Oracle Java Card PCSC Reader 0, T=1, quyền exclusive |
| Harness test bổ sung | Applet Java Card thật chạy trong jCardSim 3.0.5.9 qua subprocess; được gắn nhãn TEST ONLY |
| Android | SDK build-tools 35.0.0, android-32.jar; AVD Pixel_7, emulator-5554 trong lần kiểm chứng |
| Phân chia UI | Nhóm khác làm web/app; Swagger backend 8000 và bridge 8765 là giao diện kiểm tra API |

## Chính sách đã chốt cho bản đầu

- ADMIN là quyền quản trị toàn bộ tài khoản/registry, không tự có quyền APPROVER/OPERATOR.
- DEVELOPER, APPROVER, OPERATOR, AUDITOR được gắn theo project. Bản phase 2 chỉ mở global audit cho ADMIN; audit nghiệp vụ theo project/Auditor sẽ hoàn thiện cùng thực thể phát hành ở phase 4–6.
- Một thẻ ACTIVE cho mỗi user, cấp lại sinh cardId/key mới, keyVersion tăng và thu hồi thẻ cũ. Giữ public key cũ để audit.
- Chỉ cấp thẻ cho tài khoản active có vai trò APPROVER. Chỉ ADMIN đã tạo enrollment được hoàn tất enrollment đó.
- PIN 6–12 chữ số ASCII, tối đa 3 lần sai liên tiếp. Reset/deselect không mở khóa thẻ. Quên PIN/hết lượt thì cấp thẻ mới; không có PUK mặc định.
- Enrollment hết hạn sau 300 giây ở backend. Challenge xác thực thẻ sống 60 giây, chỉ dùng một lần và gắn với đúng login session/user/card.
- Card-auth session sống tối đa 300 giây, phải có tài khoản active, thẻ ACTIVE và quyền APPROVER hiện hành. Bridge giữ token này trong RAM, hết hạn thì reset/đóng kênh.
- Login token sống 3.600 giây; logout/khóa tài khoản vô hiệu token và card session. Sai login 5 lần trong cửa sổ 60 giây thì tạm giới hạn.
- Phase 4 trở đi: cấm tự duyệt, một approval cho một artifact/đích/lần bắt đầu; challenge ký 5 phút, approval 30 phút; cài lỗi sau commit vẫn đã tiêu thụ quyền. Phase 2 chưa có API cài/duyệt để đi vòng các quy tắc này.

## Dữ liệu và trạng thái

```mermaid
erDiagram
    users ||--o{ memberships : has
    projects ||--o{ memberships : contains
    users ||--o{ login_tokens : authenticates
    users ||--o{ enrollments : owns
    enrollments ||--o| cards : activates
    cards ||--o{ auth_challenges : proves
    cards ||--o{ card_sessions : authorizes
    users ||--o{ audit : acts
```

- Enrollment: PENDING → COMPLETED; hết hạn bị từ chối và không thể dùng để cấp quyền. Đã complete chỉ retry idempotent với cùng khóa công khai/bằng chứng hợp lệ.
- Registry card: ACTIVE → REVOKED, không chuyển ngược ACTIVE. Thẻ thay thế là một bản ghi mới.
- Challenge: PENDING → USED hoặc INVALIDATED; thời hạn được kiểm tra trong cùng transaction với việc tiêu thụ.
- Kênh bridge: chưa kết nối → SELECT thành công → PIN verified + backend proof accepted → disconnect/expired/lost card. Mỗi lần reconnect phải VERIFY_PIN lại.
- Request/Approval/Deployment state machine tương lai nằm trong spec mục 7; chưa được triển khai trong phase 2.

## Hợp đồng tích hợp

- [Backend OpenAPI](contracts/backend.openapi.json), [Bridge OpenAPI](contracts/bridge.openapi.json).
- [APDU v1](APDU_V1.md), [hướng dẫn nhóm web/app](INTEGRATION.md).
- Timestamp epoch seconds UTC; UUID dạng chuẩn có dấu gạch, truyền APDU bằng UUID 16 byte; số nhiều byte big-endian.
- Lỗi API: `{"detail":{"code":"ERROR_CODE"}}`; validation chỉ trả tên trường, không phản hồi lại PIN/mật khẩu. `X-Correlation-ID` do backend tạo.
- Auth dùng Bearer token, không cookie. Bridge cần thêm X-Bridge-Token; không đưa token/PIN vào URL hoặc log.

## Bản mô tả phát hành — hợp đồng thiết kế phase 4

TLV: tag u16, length u16, big-endian, tag tăng dần, không trùng; UUID 16 byte, hash 32 byte, chuỗi UTF-8; không tái encode nội dung sau ký. Toàn envelope/APDU tối đa 4.096 byte. Chưa phải command SIGN_DECISION đã triển khai.

| Tag | Trường | Encoding |
|---|---|---|
| 1 | domain | ASCII ReleasePass/Decision/v1 |
| 2 | schemaVersion | u16, giá trị 1 |
| 3 | action | u8: 1 RELEASE, 2 ROLLBACK, 3 REVOKE_APPROVAL |
| 4–8 | challengeId, approvalId, requestId, releaseId, revision | Bốn UUID và revision u32 |
| 9–11 | projectId, artifactId, packageName | UUID, UUID, UTF-8 tối đa 255 byte |
| 12–16 | versionName, versionCode, apkSha256, apkSize, apkCertificateSha256 | UTF-8 tối đa 64 byte, u64, hash, u64, hash |
| 17–18 | environmentId, targetDeviceId | Hai UUID |
| 19–22 | requesterId, approverId, cardId, keyVersion | Ba UUID và u16 |
| 23–24 | issuedAt, expiresAt | Hai u64 epoch seconds |
| 25 | nonce | 32 byte ngẫu nhiên |
| 26 | fromDeploymentId | UUID bắt buộc khi ROLLBACK |
| 27–29 | approvalToRevokeId, originalDescriptorHash, reasonHash | UUID và hai hash, bắt buộc khi REVOKE_APPROVAL |

Chữ ký card trong phase 4 bao phủ `ASCII(ReleasePass/CardSignature/v1) || signCounter_u64 || descriptorLength_u32 || descriptorBytes`. SIGN_DECISION hiện trả INS_NOT_SUPPORTED, không dùng proof đăng ký/đăng nhập làm chữ ký phát hành.

## Gate chưa được tự giả định đã đạt

Nghiệm thu dựa trên các báo cáo riêng cho harness, Oracle/PCSC, API live và restart. Kết quả hiện tại nằm trong `PHASE_STATUS.md`. Các bài Oracle đã kiểm tra identity, chữ ký bằng cùng khóa sau restart, retry/khóa PIN và persistent counter. Scope dữ liệu mã hóa và biên nhận phát hành sẽ được kiểm tra tiếp cùng phase 3–4.

## Quyết định tương thích HMAC sau probe JCIDE

Signature.ALG_HMAC_SHA_256 trên runtime hiện tại trả sai vector độc lập dù SELECT, SHA-256 streaming, AES và ECDSA đã đạt. Chưa kết luận lỗi thuộc SDK hay implementation runtime. Theo phương án mục 8.5 của SPEC, bổ sung `CardHmac` tính HMAC từ SHA-256 **ngay trong applet**, theo [RFC 2104](https://www.rfc-editor.org/rfc/rfc2104); PBKDF2 diagnostic dùng helper này. Pads, inner digest và cờ khởi tạo nằm trong transient CLEAR_ON_DESELECT; lệnh diagnostic xóa chúng khi hoàn tất. Đây là capability helper cho phase 1, chưa phải triển khai hồ sơ mã hóa/đổi PIN của phase 3.

Giữ riêng INS 64 kiểm tra Signature HMAC native, thêm INS 6A kiểm tra CardHmac. Probe mặc định vẫn yêu cầu HMAC native; cấu hình tương thích phải chọn rõ `--hmac-mode on-card-sha256`. Ở chế độ này kết quả native vẫn được ghi `passed=false`, nhưng được đánh dấu không bắt buộc; CardHmac và PBKDF2 vẫn bắt buộc khớp vector mới được tính đạt. Không tự chuyển sang host KDF hoặc jCardSim. Test [RFC 4231](https://www.rfc-editor.org/rfc/rfc4231) cases 1/2 và các biên key 0/64/65/131 byte, PBKDF2 password/salt tối đa đã đạt trên harness. Đã nạp bản mới và kiểm tra CardHmac/PBKDF2 qua JCIDE/PCSC: `qualified=true` cho mode tương thích. Benchmark 10.000 vòng với password 12 byte/salt 16 byte khoảng 453 ms trên máy hiện tại; số đo demo chưa phải lựa chọn chi phí production.

## Runtime được chọn sau kiểm chứng persistence

JCIDE mặc định làm mất state sau Terminate/Run trong bài thử cùng CAP. Theo lựa chọn của người dùng, Oracle Tools + Simulator 26.0 trở thành toolchain chính. Oracle hỗ trợ ảnh NVM qua `-i` và `-o`. Applet được cài một lần, các lần chạy tiếp theo nạp lại ảnh thẻ. Manifest gắn ảnh với nội dung CAP, file lock giữ một chủ ghi, thẻ có ảnh thiếu/hỏng được xử lý fail closed.

Driver Oracle PC/SC chính thức đã được Windows nhận, catalog có chữ ký Microsoft Windows Hardware Compatibility Publisher hợp lệ. Cả HMAC Signature API và CardHmac đều khớp vector trên Oracle. Khóa ECDSA vẫn được sinh và dùng trong applet, backend xác minh proof bằng public key. Bộ test đã kiểm tra cả dừng process đột ngột sau một lần sai PIN.
