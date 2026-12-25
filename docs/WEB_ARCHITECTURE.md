# Kiến trúc web quản lý ReleasePass

> Cập nhật 06/12/2026: tài liệu hiện hành là [Kiến trúc web 3 role](WEB_ARCHITECTURE_3_ROLES.md), dùng cùng [ma trận quyền 3 role](ROLE_SPEC_3.md). Backend/bridge/web đã áp dụng mô hình mới. Nội dung 5 role bên dưới được giữ để tham chiếu lịch sử, không thay thế đặc tả quyền mới.

Ngày cập nhật: 26/11/2026. Đối tượng: nhóm xây dựng web và nhóm tích hợp backend. Bản bàn giao gồm nền tảng applet V2 hiện có và yêu cầu mở rộng tại mục 10–15: hồ sơ có chức vụ/ảnh, hạn mức ký duyệt, so sánh APK, kiểm chứng chữ ký/hash, duyệt hai người và khóa phát hành theo dự án.

**Cập nhật demo V3:** thẻ demo và phần backend/bridge/runner tối thiểu đã nâng cấp cho luồng một người duyệt, hạn mức/ledger, chức vụ và ảnh trên thẻ. Giao diện chưa thay đổi. Các bảng đề xuất bên dưới vẫn là yêu cầu cho sản phẩm, không tự coi duyệt đôi/so sánh permission/freeze đã có. API demo V3 đã triển khai và các khác biệt được liệt kê tại [CARD_V3 mục 10](CARD_V3.md#10-tích-hợp-demo-v3-đang-chạy); ưu tiên OpenAPI hiện hành khi tích hợp. Ảnh chưa đồng bộ backend.

Web quản lý tài khoản, dự án, APK, yêu cầu, lượt duyệt và triển khai. App của người duyệt thực hiện nhập PIN và giao tiếp thẻ. Hai giao diện dùng chung backend và nhìn thấy cùng trạng thái nghiệp vụ. Các màn hình dưới đây là phần nhóm web cần xây; bảng API phân biệt endpoint hiện có với phần cần bổ sung.

**Trạng thái bàn giao:** mục 1–9 mô tả nền tảng hiện tại và cách tích hợp. Mục 10–15 là yêu cầu cần phát triển, được ưu tiên khi mở rộng hành vi duyệt đơn hiện tại. Các API đề xuất trong phần mở rộng chưa nằm trong OpenAPI hiện hành; cần nhóm backend/bridge/applet triển khai và công bố hợp đồng mới trước khi tích hợp thật. Việc cập nhật tài liệu không có nghĩa các chức năng mới đã được cài vào hệ thống.

## 1 Kiến trúc kết nối

```mermaid
flowchart LR
    W[Web quản lý] --> B[Backend FastAPI 8000]
    A[App Android trên Emulator] --> B
    A --> C[Card Bridge Windows 8765]
    C --> B
    C --> P[Windows PCSC]
    P --> J[Oracle Simulator và applet V2]
    B --> D[(PostgreSQL và audit mã hóa)]
    B --> S[Kho APK theo SHA256]
    C --> R[Runner cục bộ]
    R --> B
    R --> E[ADB và Emulator đích]
```

| Thành phần | Trách nhiệm |
| --- | --- |
| Web | Hiển thị dữ liệu, form, điều hướng theo quyền; gửi yêu cầu nghiệp vụ và theo dõi kết quả |
| Backend | Xác thực, quyền theo dự án, trạng thái yêu cầu/approval/job, kiểm tra chữ ký và tiêu thụ quyền cài một lần |
| App và bridge | Nhập PIN cục bộ, kết nối thẻ, ký, quản lý phiên; bridge thực hiện grant/APDU/archive V2 |
| Applet V2 | PIN, dữ liệu mã hóa, khóa riêng ECDSA, kiểm tra grant/ACK, ký và giữ lô biên nhận hiện tại |
| Runner | Kiểm tra APK, xin commit, cài bằng ADB và đối soát; giữ token riêng trên laptop |

Backend dev là `http://127.0.0.1:8000`, bridge là `http://127.0.0.1:8765`. Web sản phẩm ưu tiên chuyển việc dùng thẻ sang app; trình duyệt không truy cập PostgreSQL, NVM hoặc ADB. Web demo cục bộ hiện có thể gọi bridge và nhập PIN trên chính laptop; đây là chế độ lab, không mặc nhiên áp dụng cho website public.

Nếu triển khai web từ xa, cần cấu hình backend qua HTTPS, CORS và kết nối app tới backend. Backend hiện chỉ bind loopback; việc hosting, xác thực qua cookie và cơ chế mở app bằng deep link chưa được triển khai. Không public cổng bridge để giải quyết kết nối từ xa.

## 2 Vai trò và nguyên tắc phân quyền

`is_admin` là quyền quản trị toàn hệ thống. Bốn role `DEVELOPER`, `APPROVER`, `OPERATOR`, `AUDITOR` nằm trong membership theo từng project; một người có thể có nhiều role và khác role giữa các project. Không có role `ADMIN` trong membership dự án.

| Chức năng | Admin toàn hệ thống | Developer của dự án | Approver của dự án | Operator của dự án | Auditor của dự án |
| --- | --- | --- | --- | --- | --- |
| Đọc APK, yêu cầu, deployment, lịch sử dự án | Có | Có | Có | Có | Có |
| Tạo tài khoản/dự án, cấp và gỡ membership | Có | Không | Không | Không | Không |
| Cấu hình APK policy, môi trường, thiết bị và runner | Có | Không | Không | Không | Không |
| Upload APK, tạo release/rollback | Cần thêm Developer | Có | Không | Không | Không |
| Sửa draft và gửi/rút yêu cầu | Cần đúng role/chủ yêu cầu | Chủ yêu cầu, đúng trạng thái | Không | Không | Không |
| Từ chối yêu cầu | Cần thêm Approver và được chỉ định | Không | Approver được chỉ định | Không | Không |
| Ký duyệt hoặc ký hủy | Cần thêm Approver, được chỉ định, sở hữu thẻ/PIN | Không | Qua app/bridge, đúng thẻ của mình | Không | Không |
| Chuẩn bị và chạy cài | Cần thêm Operator | Không | Không | Có; chạy bằng đúng người đã prepare | Không |
| Hủy khẩn cấp approval chưa dùng | Có, cần lý do | Không | Không | Không | Không |
| Đánh dấu job không rõ kết quả | Có, chỉ STARTED/UNKNOWN | Không | Không | Đối soát cùng job qua runner | Không |
| Cấp/thu hồi thẻ, đặt chu kỳ PIN/khóa | Có; cấp thẻ có bước cục bộ | Không | Quản lý PIN/hồ sơ của mình trên app | Không | Không |
| Đọc audit toàn hệ thống | Có | Không | Không | Không | Không |
| Xuất lịch sử CSV của dự án | Có | Có | Có | Có | Có |

Các điều kiện bắt buộc:

1. Admin không được thay chữ ký Approver hoặc bỏ bước kiểm tra APK. Quyền quản trị không tự tạo membership nghiệp vụ.
2. Người tạo không được là người ký duyệt cùng yêu cầu, kể cả có cả hai role. Approver phải đang active và được chỉ định trên yêu cầu.
3. Backend hiện không bắt Operator là người thứ ba khác requester/approver; nếu muốn bắt buộc ba người độc lập cần mở rộng backend.
4. Quyền đọc dữ liệu dự án thuộc thành viên dự án, không chỉ người tạo; quyền sửa/ký/cài còn phụ thuộc chủ sở hữu và trạng thái.
5. Registry thẻ không mở cho toàn bộ thành viên dự án: người thường xem thẻ của mình, Admin xem toàn bộ. Auditor xem bằng chứng phát hành qua lịch sử dự án, không mặc nhiên đọc hồ sơ thẻ.
6. Ẩn nút chỉ hỗ trợ trải nghiệm. Mọi quyền phải tiếp tục được backend kiểm tra khi gọi API và tại commit cài.

## 3 Cấu trúc giao diện

Đường dẫn dưới đây là route giao diện đề nghị, không phải endpoint backend đã cài.

| Màn hình | Route web | Nội dung và hành động | Ai sử dụng |
| --- | --- | --- | --- |
| Đăng nhập | `/login` | Username/password, trạng thái lỗi, hết phiên; đăng nhập một người thật | Mọi tài khoản active |
| Tổng quan | `/dashboard` | Chọn project; số yêu cầu theo trạng thái, job hiện hành, cảnh báo thẻ của mình | Theo dữ liệu được phép đọc |
| Kho APK | `/projects/:id/artifacts` | Package, version, size, SHA256, certificate; upload/tải xuống | Thành viên đọc; Developer upload |
| Yêu cầu phát hành | `/projects/:id/requests` | Danh sách, lọc requester/approver/status/action; tạo yêu cầu | Thành viên; Developer tạo |
| Chi tiết yêu cầu | `/requests/:id` | Revision, lý do, APK/đích, người tạo/duyệt, approval, lịch sử; sửa/gửi/rút/từ chối theo quyền | Theo ma trận |
| Hàng chờ duyệt | `/approvals/inbox` | PENDING_APPROVAL được giao cho mình; kiểm tra nội dung và mở app để ký | Approver |
| Triển khai | `/deployments` | Approval effective, thiết bị/runner, prepare, job và đối soát | Operator; thành viên đọc |
| Lịch sử và rollback | `/projects/:id/history` | Release/rollback/revocation, hash thực tế, trạng thái hiện hành, CSV | Thành viên; Developer tạo rollback |
| Thẻ của tôi | `/my-card` | CardId, keyVersion, fingerprint, hạn PIN/khóa; hướng dẫn mở app | Chủ thẻ |
| Biên nhận đã lưu | `/my-receipts` | Lịch sử qua các thẻ, lọc hiển thị, phân trang và chi tiết chữ ký | Chủ tài khoản |
| Người dùng | `/admin/users` | Tạo tài khoản, active/disable, không cho tự disable | Admin |
| Dự án và phân quyền | `/admin/projects` | Tạo dự án, gán/gỡ các role theo project | Admin |
| Thẻ và chính sách | `/admin/cards` | Registry, cấp lại/thu hồi có lý do, chu kỳ PIN/khóa, public key lịch sử | Admin |
| Môi trường và runner | `/admin/environments` | APK policy, environment/device, đăng ký/bind runner | Admin |
| Audit | `/admin/audit` | Sự kiện toàn hệ thống, actor, entity, correlationId, thời điểm | Admin |
| Hồ sơ người duyệt | `/my-profile` | Mã nhân viên, họ tên, đơn vị, chức vụ, email, ảnh; phân biệt bản thẻ và bản đồng bộ | Chủ thẻ; sửa trên app |
| Hạn mức ký | `/my-quota` | Số lượt còn lại, khoản cấp chờ nhận, lịch sử cấp/sử dụng và bằng chứng | Chủ thẻ |
| Cấp hạn mức | `/admin/quota-grants` | Chọn chủ thẻ/CardId, số lượt, lý do, hạn nhận; theo dõi nhận bằng PIN/ECC | Admin |
| So sánh APK | `/requests/:id/compare` | Bản đang cài/bản đề nghị, hash, certificate, quyền Android thêm/bớt | Thành viên dự án |
| Kiểm chứng | `/requests/:id/verification` | Kết quả chữ ký, hash file, quorum, trạng thái sử dụng và lý do bị chặn | Thành viên dự án |
| Chính sách duyệt và khóa dự án | `/admin/projects/:id/release-control` | Duyệt một/hai người theo môi trường; khóa/mở khóa có lý do và audit | Admin |

Dashboard tổng hợp từ các API danh sách hiện có; chưa có API thống kê riêng. Dữ liệu hồ sơ từ `GET /me/profile` là bản đồng bộ thông tin liên hệ do người dùng cung cấp, không phải bằng chứng nhận dạng có chữ ký. Web không thay đổi role hoặc danh tính thẻ dựa trên hồ sơ này.

Form hiện tại cần project, artifact, environment, device, approver và reason. Bản mở rộng thay lựa chọn một approver bằng danh sách theo chính sách một/hai người ở mục 12; backend tự gán requester/releaseId, tự lấy hash từ artifact, không dùng hash do người dùng gõ thay hash file.

## 4 Danh mục API web hiện có

Các đường dẫn trong phần này thuộc backend `8000`, trừ nơi ghi rõ bridge. `K` nghĩa là endpoint yêu cầu `Idempotency-Key` dài 8–128 ký tự. Chi tiết schema ở [backend.openapi.json](contracts/backend.openapi.json).

### Tài khoản và tổ chức

| Method và API | Payload hoặc query chính | Quyền |
| --- | --- | --- |
| `POST /auth/login` | `{username,password}` | Công khai, giới hạn đăng nhập sai |
| `GET /me` | Trả `is_admin`, `memberships` | Đã đăng nhập |
| `POST /auth/logout` | Không body | Phiên hiện tại |
| `GET /users` | Danh sách tài khoản | Admin |
| `POST /users` | `{username,password}` | Admin |
| `POST /users/{user_id}/state` | `{active}` | Admin, không tự disable |
| `GET /projects` | Project nhìn thấy được | Theo membership hoặc Admin |
| `POST /projects` | `{name}` | Admin |
| `POST /projects/{project_id}/members` | `{user_id,role}` | Admin |
| `DELETE /projects/{project_id}/members/{user_id}/{role}` | Path | Admin |

### APK và thiết bị

| Method và API | Payload hoặc query chính | Quyền |
| --- | --- | --- |
| `PUT /projects/{project_id}/apk-policy` | `{package_name,certificate_sha256}` | Admin |
| `GET /projects/{project_id}/apk-policy` | Path | Đọc project |
| `POST /projects/{project_id}/environments` | `{name}`, K | Admin |
| `GET /projects/{project_id}/environments` | Path | Đọc project |
| `POST /environments/{environment_id}/devices` | `{name,serial}`, K | Admin; serial dạng `emulator-N` |
| `GET /environments/{environment_id}/devices` | Path | Đọc project |
| `POST /runners` | `{name}`, K | Admin; token chỉ trả rõ lần đầu |
| `POST /devices/{device_id}/runner` | `{runner_id}` | Admin; thiết bị không bị giữ bởi job |
| `POST /artifacts` | `?project_id=UUID`, raw APK, K | Developer |
| `GET /artifacts` | `?project_id=UUID` | Đọc project |
| `GET /artifacts/{artifact_id}` | Path | Đọc project |
| `GET /artifacts/{artifact_id}/download` | Trả file | Đọc project |

Upload dùng `Content-Type: application/octet-stream`, không phải multipart. Giới hạn hiện tại 100 MiB, single APK, một signer, versionName dạng literal. Backend kiểm tra APK, package/certificate policy và tính SHA256. Token runner chỉ cấu hình ở máy runner; web không lưu hoặc sử dụng token để gọi `/runner/jobs/...`.

### Yêu cầu và phê duyệt

| Method và API | Body chính | Quyền và điều kiện |
| --- | --- | --- |
| `POST /release-requests` | `{project_id,artifact_id,environment_id,device_id,approver_id,reason}`, K | Developer, không tự chọn mình làm approver |
| `GET /release-requests` | Query `project_id` | Đọc project; lọc giao diện sau khi lấy danh sách |
| `GET /release-requests/{request_id}` | Không body | Đọc project |
| `PUT /release-requests/{request_id}` | Toàn bộ draft và `revision`, K | Requester có Developer, chỉ DRAFT |
| `POST /release-requests/{request_id}/submit` | `{revision}`, K | Requester/Developer, DRAFT |
| `POST /release-requests/{request_id}/withdraw` | `{revision}`, K | Requester; DRAFT/PENDING_APPROVAL |
| `POST /release-requests/{request_id}/reject` | `{revision,reason}`, K | Approver được chỉ định, PENDING_APPROVAL |
| `POST /release-requests/{request_id}/resubmit` | `{revision}`, K | Requester/Developer; APPROVED nhưng approval không còn effective, tăng revision |
| `POST /rollback-requests` | `{target_deployment_id,approver_id,reason}`, K | Developer; deployment cũ SUCCEEDED, kiểm tra phiên bản nền |
| `POST /release-requests/{request_id}/signing-challenges` | `{revision,card_id}`, K | Approver được chỉ định, đúng thẻ; ưu tiên gọi từ app |
| `GET /signing-challenges/{challenge_id}` | Không body | Approver và đúng phiên tạo challenge |
| `POST /signing-challenges/{challenge_id}/complete` | `{sign_counter,signature_hex}`, K | Bridge nộp thay người ký; không phải nút ký bằng JS |
| `POST /approvals/{approval_id}/revocation-challenges` | `{card_id,reason}`, K | Approver được chỉ định, approval chưa consumed; gọi từ app |
| `GET /approvals/{approval_id}` | Không body | Đọc project |
| `GET /release-requests/{request_id}/approvals` | Không body | Đọc project |

### Triển khai và lịch sử

| Method và API | Body hoặc kết quả | Quyền |
| --- | --- | --- |
| `POST /deployments/prepare` | `{approval_id,runner_id}`, K → job PREPARED | Operator |
| `GET /deployments/{deployment_id}` | Deployment hiện tại | Đọc project |
| `POST /approvals/{approval_id}/emergency-revoke` | `{reason}` | Admin, không hủy quyền đã consumed |
| `POST /deployments/{deployment_id}/mark-unknown` | `{reason}` | Admin, chỉ STARTED/UNKNOWN |
| `GET /devices/{device_id}/deployments` | `current_deployment_id`, danh sách jobs | Đọc project |
| `GET /projects/{project_id}/history` | `requests,approvals,deployments,revocations` | Đọc project |
| `GET /projects/{project_id}/history.csv` | File CSV deployment | Đọc project |
| `GET /audit-events` | Query `limit` 1–500 | Admin |
| `POST /deployments/{deployment_id}/run` tại bridge | Chạy/đối soát job | Đúng Operator đã prepare, có pairing; app hoặc web cục bộ |

Web từ xa chuyển `deployment_id` cho app của chính Operator. Hành động chạy job nằm ở bridge; backend cổng 8000 chỉ cung cấp các API nghiệp vụ/runner theo bảng, không có API run cho frontend. Cổng dịch vụ phải được phân biệt rõ.

### Registry thẻ và chính sách

| Method và API | Ý nghĩa | Quyền |
| --- | --- | --- |
| `GET /cards` và `GET /cards/{card_id}` | Thẻ và hạn/quyền hiện tại | Chủ thẻ hoặc Admin |
| `GET /cards/key-notices` và `GET /cards/pin-notices` | Cảnh báo theo phạm vi nhìn thấy | Chủ thẻ hoặc Admin |
| `GET /cards/{card_id}/keys` | Public key các phiên bản | Chủ thẻ hoặc Admin |
| `POST /cards/{card_id}/revoke` | `{reason}`, thu hồi online | Admin |
| `POST /cards/{card_id}/rotation-policy` | `{key_validity_days}` trong 1–365 | Admin |
| `POST /cards/{card_id}/pin-policy` | `{pin_validity_days}` trong 1–365 | Admin |
| `POST /cards/enrollments` | `{user_id,key_validity_days,pin_validity_days}` | Admin; app dùng bridge orchestration |
| `POST /cards/enrollments/{enrollment_id}/complete` | Public key và proof | Cùng Admin đã tạo enrollment; bridge nộp |
| `GET /me/profile` | Hồ sơ backend đã đồng bộ | Tài khoản hiện tại |
| `GET /me/receipt-archives` | `offset`, `limit` 1–100, lịch sử qua các thẻ | Tài khoản hiện tại |
| `GET /cards/{card_id}/receipt-archives` | `offset`, `limit` 1–100 | Chủ thẻ hoặc Admin |

Mặc định PIN 180 ngày, cảnh báo trước 14 ngày; khóa ký 365 ngày, cảnh báo trước 30 ngày. Tăng chu kỳ áp dụng cho kỳ sau, không làm sống lại hạn đã hết. Không có API xem PIN, xuất private key hoặc chỉnh keyVersion bằng form.

## 5 Luồng phối hợp web và app

### Phát hành

1. Developer upload APK, chọn artifact/đích/approver, tạo DRAFT rồi submit với revision đúng.
2. Approver xem yêu cầu trên web. Web chuyển **request_id** cho app; có thể copy mã. Deep link là tính năng frontend cần xây, chưa có trong APK hiện tại.
3. App đăng nhập bằng chính Approver, đọc lại request, kết nối thẻ của người đó và tạo signing challenge bằng **token của app**.
4. App trình bày descriptor nhận từ backend, nhập PIN và gọi bridge ký. Bridge tự xử lý grant V2 và nộp chữ ký; web chỉ đọc lại approval.
5. Operator prepare job trên web hoặc app. Nếu prepare trên web, chuyển `deployment_id` sang app của cùng user Operator để chạy bằng bridge.
6. Web poll deployment/history, hiển thị hash thực tế khi SUCCEEDED; approval đã consumed không được dùng cho job mới.

**Không chuyển challenge tạo bằng token web sang app đăng nhập bằng token khác.** Challenge gắn `login_digest`; cùng username nhưng khác phiên cũng bị từ chối. Không chia sẻ Bearer token giữa web/app để né ràng buộc này.

### Hủy và rollback

Approver tạo challenge hủy trong app, xem action REVOKE_APPROVAL và ký riêng. Admin emergency revoke là thao tác quản trị có audit, không phải chữ ký của Approver. Hủy sau khi cài không tự gỡ APK.

Developer chọn một deployment SUCCEEDED cũ, tạo rollback request rồi submit. App ký descriptor action ROLLBACK riêng, sau đó Operator triển khai. Không thể dùng lại approval cũ hoặc tự đặt version thấp trong form cài. Rollback APK không tự rollback database của ứng dụng mục tiêu.

### Quản trị thẻ

Web Admin chọn người có Approver, đặt chính sách và mở phiên cấp trên app/workstation tin cậy. Với API hiện tại, app Admin nên tự gọi bridge `/enrollments/prepare` và `/enrollments/personalize` trong cùng phiên bridge; web không tạo enrollment bằng token khác rồi giả định app nhận tiếp được.

Thu hồi trên web có hiệu lực backend ngay. Đồng bộ cờ thu hồi bền trên applet cần thẻ hiện diện và app Admin gọi bridge `/control/sync`. UI hiển thị riêng **đã thu hồi trên hệ thống** và **đã ghi vào thẻ**; không báo đã ghi khi thẻ offline.

## 6 Trạng thái và cách hiển thị

| Đối tượng | Trạng thái | Quy tắc giao diện |
| --- | --- | --- |
| Request | DRAFT, PENDING_APPROVAL, APPROVED, REJECTED, WITHDRAWN | Sửa chỉ DRAFT; gửi/từ chối/rút theo trạng thái và role |
| Approval | ISSUED, CONSUMED, REVOKED, EXPIRED, INVALIDATED | Chỉ cho prepare khi `effective=true`; có trạng thái được tính từ hạn/quyền |
| Job | PREPARED, STARTED, SUCCEEDED, FAILED, UNKNOWN, CANCELLED | PREPARED chưa tiêu thụ; commit chuyển STARTED và consumed atomically |
| Thẻ | ACTIVE/REVOKED; key_status và pin_status riêng | ACTIVE không đồng nghĩa PIN/khóa vẫn dùng được |

UNKNOWN phải giữ khóa thiết bị và đối soát cùng deploymentId. Frontend không sửa thành SUCCEEDED, không tạo job mới để vượt khóa và không gọi ADB trực tiếp. Job đã commit vẫn consumed khi cài thất bại hoặc mất mạng.

## 7 Quy ước tích hợp và bảo vệ dữ liệu

- Backend dùng `Authorization: Bearer <login-token>`; token hiện tại là chuỗi opaque, không giả định là JWT, không có refresh endpoint. Hết phiên thì đăng nhập lại.
- Bridge thêm `X-Bridge-Token`; pairing chỉ dùng trên máy tin cậy. Không đưa pairing của laptop hoặc runner token vào bundle web public, query string hay log.
- Frontend lưu auth trong bộ nhớ và xóa khi logout. Nếu thiết kế phiên bền hơn cần cơ chế lưu trữ/xác thực phù hợp được bổ sung; cookie HttpOnly hiện chưa có trong hợp đồng.
- Mutation có K phải giữ cùng key/body khi retry do mất phản hồi; một ý định mới dùng key mới. Revision cũ trả VERSION_CONFLICT thì tải lại, không ghi đè mù.
- `sign_counter` và `version_code` là chuỗi số thập phân; dùng string/BigInt thay vì ép sang Number gây mất chính xác. Timestamp backend là epoch giây, chuyển mili giây khi hiển thị.
- Không tự tính lại hoặc chỉnh descriptor để nộp chữ ký; bản nhị phân/hash do backend cấp là nội dung ràng buộc.
- Poll danh sách khi tab hiện, có thể 5–15 giây; chưa có WebSocket/SSE. Dừng poll khi logout hoặc mất quyền.
- `BACKUP_IN_PROGRESS` trả 503 và Retry-After: hiển thị đang sao lưu, khóa mutation, tải lại sau khi dịch vụ sẵn sàng; không retry PIN/ký tự động.

| Nhóm lỗi | Hành vi giao diện |
| --- | --- |
| 401 AUTH_INVALID | Hết phiên, dừng mutation và đăng nhập lại |
| 403 FORBIDDEN, APPROVER_MISMATCH, SELF_APPROVAL_FORBIDDEN | Giải thích thiếu quyền/sai người được giao; không tạo lại request để né kiểm tra |
| 409 VERSION_CONFLICT, APPROVAL_CONSUMED/REVOKED, DEVICE_BUSY | Tải trạng thái mới; giữ job đang có và đối soát khi cần |
| 422 VALIDATION_ERROR | Gắn lỗi field theo schema; không hiển thị lại PIN/password từ request |
| 429 LOGIN_RATE_LIMITED | Chờ hết giới hạn, không lặp login tự động |
| BACKEND_UNAVAILABLE hoặc mất phản hồi ký/cài | Giữ request/job/receipt ID và key retry, chuyển app khôi phục theo luồng đã mô tả |

Hiển thị `X-Correlation-ID` backend trả về khi cần hỗ trợ; không gửi nguyên request chứa mật khẩu/PIN vào báo lỗi.

## 8 Phần backend cần bổ sung cho web sản phẩm

Các mục sau **chưa có endpoint tương ứng**; nhóm web cần thống nhất trước khi xây màn hình phụ thuộc:

| Nhu cầu | Phần bổ sung đề nghị |
| --- | --- |
| Developer chọn approver và Admin xem roster theo project | `GET /projects/{project_id}/members`, chỉ thông tin tối thiểu của thành viên active; role directory theo phạm vi dự án |
| Quản trị danh sách/tình trạng runner và thu hồi credential | `GET /runners`, API disable/rotate runner token; hiện có create và bind, chưa có danh sách quản trị đầy đủ |
| Dashboard lớn, lọc và phân trang request/job | Query filter/pagination hoặc API tổng hợp; hiện nhiều danh sách trả toàn bộ phạm vi project |
| Thông báo chờ ký và mở app | Quy ước deep link/trao requestId và UI app; push/SSE chưa có |
| Theo dõi backup trên web | API Admin chỉ đọc trạng thái từ báo cáo backup, thiết kế riêng; hiện backup chạy bằng Windows Task Scheduler, không có REST backup/restore |
| Đổi/reset mật khẩu hoặc phiên dài hạn | Endpoint và chính sách riêng; không dựng nút gọi API giả |
| Bổ nhiệm Admin toàn hệ thống | Hiện chưa có API sửa `is_admin`; form POST users chỉ nhận username/password, không tự thêm checkbox cấp Admin |

Không yêu cầu frontend viết lại backend, crypto, applet hoặc runner để bù các khoảng trống này. Đọc hợp đồng hiện tại và thống nhất thay đổi API trước khi triển khai.

## 9 Thứ tự xây dựng và nghiệm thu

1. Đăng nhập, `/me`, chọn project và điều hướng theo quyền.
2. Danh mục read-only: APK/request/approval/job/history/cards.
3. Form Developer với upload raw APK, revision và idempotency; chốt API chọn approver.
4. Hàng chờ Approver và chuyển requestId sang app; kiểm tra đổi phiên không dùng lại challenge.
5. Operator prepare, chuyển job sang app và poll/đối soát; rollback/hủy ký riêng.
6. Admin, audit, thông báo hạn và trạng thái sao lưu.

Nghiệm thu bằng các tài khoản tách biệt: chặn trái project, tự duyệt, Admin thiếu role, Operator khác người prepare, approval consumed/revoked/expired, revision cũ, APK hash sai, grant replay, mất phản hồi ký/cài, đổi PIN và archive trước lần ký 33. HTTP giả mạo trực tiếp cũng phải bị chặn, không chỉ kiểm tra nút ẩn.

Tài liệu liên quan: [App Android](APP_ARCHITECTURE.md), [Applet V2](CARD_CONTROLS.md), [API backend](contracts/backend.openapi.json), [API bridge](contracts/bridge.openapi.json), [luồng triển khai](PHASE56.md), [backup đầy đủ](FULL_BACKUP.md).

## 10 Phạm vi nghiệp vụ mở rộng cần bàn giao

### Hồ sơ người duyệt và định danh thẻ

| Trường | Nguồn và quy tắc |
| --- | --- |
| `employee_code` | Mã nhân viên, gắn tài khoản lúc cấp thẻ; chủ thẻ không tự sửa. Sửa sai danh tính qua quy trình quản trị/cấp lại có audit |
| `display_name` | Họ tên người duyệt, UTF-8 |
| `department` | Đơn vị/phòng ban |
| `job_title` | Chức vụ; trường mới cần mở rộng applet và API |
| `email` | Email liên hệ |
| `photo` | Ảnh đại diện thực tế được lưu mã hóa trên thẻ; backend giữ bản đồng bộ mã hóa theo quyền. Không chỉ lưu URL ảnh rồi coi là đã lưu ảnh trên thẻ |
| `card_id` | Backend cấp lúc enrollment, applet lưu danh tính; UI chỉ đọc, không nhập thay thế |
| `roles` | Đọc membership từ backend theo project; không lưu quyền có hiệu lực trong hồ sơ tự sửa trên thẻ |

Web hiển thị CardId và mã nhân viên riêng, kèm thời điểm đồng bộ, phiên bản hồ sơ và trạng thái thẻ. Hồ sơ/ảnh chỉ chủ thẻ và Admin có quyền quản lý được đọc; danh sách thành viên dự án chỉ trả thông tin tối thiểu để chọn approver, không tự lộ ảnh/email/hồ sơ đầy đủ cho mọi thành viên.

Hồ sơ hiện có bốn trường `display_name`, `employee_code`, `email`, `department`; applet V2 giới hạn hồ sơ 512 byte. Chức vụ và ảnh là phần phải nâng cấp backend, bridge và định dạng lưu thẻ. Mục tiêu tích hợp: JPEG/PNG tối đa 32 KiB sau chuẩn hóa, cạnh dài tối đa 256 px; backend/bridge xác minh định dạng và loại metadata. Giới hạn thực tế phải được capability của applet mới xác nhận; UI không gửi ảnh vào payload hồ sơ V2. Toàn bộ hồ sơ và ảnh dùng mã hóa AES gắn khóa dẫn xuất từ PIN theo thiết kế thẻ; đổi PIN phải mã hóa lại cả ảnh. Không xuất khóa AES/private key ra web.

### Hạn mức ký duyệt

Đơn vị là **lượt ký duyệt**, không phải tiền. Hạn mức thuộc một CardId, dùng chung cho các dự án mà chủ thẻ có Approver; quyền dự án vẫn kiểm tra độc lập. Cấp lại thẻ không tự sao chép số dư: cần quy trình đối soát/chuyển có audit, khóa nguồn, chống nhận ở hai thẻ. Trong phạm vi đầu tiên, chặn chuyển tự động và yêu cầu Admin xử lý rõ số dư cũ.

| Sự kiện | Thay đổi hạn mức | Điều kiện |
| --- | --- | --- |
| Admin tạo khoản cấp | Chưa tăng | Số nguyên dương, CardId/chủ thẻ đúng, có lý do và hạn nhận |
| Chủ thẻ nhận khoản cấp | Tăng đúng số được cấp một lần | Thẻ active, chủ thẻ nhập PIN và ký ECC xác nhận đúng grant; backend đối chiếu biên nhận |
| Ký quyết định RELEASE hoặc ROLLBACK mới | Trừ 1 trên thẻ của người ký | Có ít nhất 1 lượt, quyền/challenge còn hợp lệ; ghi receipt và counter cùng giao dịch trên thẻ |
| Cùng quyết định gửi lại sau timeout | Không trừ thêm | Cùng định danh quyết định/challenge; trả/nộp lại receipt cũ |
| Ký hủy duyệt, đổi PIN, đọc/sửa hồ sơ, archive | Không trừ | Không dùng hết hạn mức làm lý do cản thao tác bảo vệ thẻ/hủy quyền |
| Duyệt hai người | Mỗi người trừ 1 | Hai chủ thẻ khác nhau, mỗi người ký quyết định của mình |
| Cài APK bằng approval đã có | Không trừ thêm | Operator dùng quyền cài một lần; không cần PIN Approver |

Hạn mức không hoàn lại tự động khi hủy duyệt, hết hạn, bị người thứ hai từ chối hoặc cài thất bại: lượt đã dùng ghi nhận thao tác ký thực tế. Khoản cấp mới để bù phải có lý do/audit và vẫn do chủ thẻ nhận. Nếu thẻ đã ký nhưng backend chưa chấp nhận, hiển thị **đã dùng trên thẻ, chờ đối soát**, không báo chưa trừ hoặc tự ký lại.

Admin chỉ cấp quyền nhận; không biết PIN, không ký thay chủ thẻ và không trực tiếp sửa số dư trên thẻ. Web hiển thị riêng số dư đã đối soát, thời điểm đọc thẻ gần nhất và giao dịch chờ xác nhận; không hiển thị số cũ như số dư trực tiếp khi thẻ offline.

### Lịch sử hạn mức và bằng chứng

Mỗi dòng gồm `transaction_id`, loại `GRANT_RECEIVED`/`APPROVAL_SPENT`, CardId, owner, Admin cấp (nếu có), project/request/revision/decision tương ứng, số thay đổi, số dư trước/sau, grantId, operationId, keyVersion, counter ký, thời điểm server, trạng thái đối soát, descriptorHash và chữ ký ECC. Các số dư/counter dùng chuỗi số nguyên thập phân để tránh mất chính xác trên JavaScript; số dư không bao giờ âm.

Phân biệt counter ký tăng đơn điệu với số dư: archive, đổi PIN, rollover khóa không reset counter hoặc cấp thêm lượt. Lịch sử bền ở backend; thẻ giữ trạng thái hạn mức và các biên nhận chưa archive. Không giới hạn tổng lịch sử theo 32 ô của lô thẻ. Chủ thẻ xem đầy đủ lịch sử của mình; Admin xem toàn bộ; Auditor/thành viên chỉ xem bằng chứng sử dụng thuộc project được phép, không toàn bộ số dư/giao dịch ở dự án khác.

## 11 So sánh APK và kiểm chứng bằng chứng

### So sánh trước khi ký

Màn hình đặt bản hiện hành trên thiết bị cạnh bản đề nghị: artifactId, packageName, versionName/versionCode, kích thước, SHA-256 file, SHA-256 certificate signer, quyền Android thêm/bớt và cảnh báo policy. Backend phân tích APK thực tế; không nhận danh sách permission do frontend tự khai. Bản đầu tiên hiển thị không có bản nền, không giả tạo phép so sánh. Tên quyền được khai báo trong manifest không có nghĩa hệ điều hành đã cấp quyền runtime.

Kết quả phải gắn `base_deployment_id`, artifactHash, requestId/revision và policyVersion. Thiết bị đổi bản hiện hành, APK/revision thay đổi hoặc policy thay đổi thì đánh dấu kết quả cũ và tải lại. Cảnh báo quyền tăng cần người duyệt xác nhận đã xem trước khi tạo challenge; không cho cảnh báo này vượt qua lỗi package/certificate/hash bắt buộc chặn. Rollback cũng so sánh với bản đang cài, không chỉ với lần phát hành đầu.

### Kiểm chứng chữ ký và hash

Hiển thị các kết quả độc lập: chữ ký ECDSA hợp lệ theo public key lịch sử, descriptor có khớp request/revision/đích, hash APK thực tế có khớp nội dung ký, đủ người duyệt hay chưa, thẻ/khóa/PIN/quyền hiện tại có hợp lệ, approval đã hủy/hết hạn/dùng chưa, dự án đang khóa hay mở. Chữ ký toán học đúng không đồng nghĩa hiện còn quyền cài.

Trang bằng chứng hiển thị descriptor, descriptorHash, SHA-256 APK, keyVersion/fingerprint, counter và chữ ký ở dạng copy được; tuyệt đối không private key/PIN. Backend trả kết quả kiểm chứng, frontend chỉ trình bày. Runner vẫn tính lại hash và kiểm tra bundle khi chạy, backend kiểm tra lại trước commit; dấu xanh trên web không thay thế các bước đó.

Demo sửa file chỉ dùng bản sao tạm ở môi trường test, kiểm chứng trả `artifact_hash_valid=false` và `can_deploy=false`. Không ghi đè APK gốc đã được phê duyệt hoặc thêm nút bỏ qua kiểm tra.

## 12 Duyệt hai người và khóa phát hành dự án

### Chính sách duyệt một hoặc hai người

Admin đặt `required_approvals=1|2` theo project/environment, mặc định 1; môi trường quan trọng có thể đặt 2. Developer chọn đủ số người active có Approver, khác requester; khi cần 2 phải là hai tài khoản và hai CardId của hai chủ thẻ khác nhau. Không tính hai chữ ký/hai thẻ của cùng một người thành hai người.

Backend chụp chính sách và danh sách approver khi submit. Mỗi người ký riêng bằng PIN/thẻ của mình, ràng buộc cùng requestId, revision, APK hash, đích, bản nền và policyHash. Challenge, CardId, counter và chữ ký riêng cho từng người. Thay đổi nội dung/đích/danh sách/chính sách làm các quyết định chưa dùng mất hiệu lực; cần revision mới, không ghép chữ ký giữa hai revision. Nếu giảm chính sách từ 2 xuống 1 cũng không tự làm sống lại yêu cầu cũ.

UI mở rộng trạng thái yêu cầu với `PARTIALLY_APPROVED`, tiến độ `0/2`, `1/2`, `2/2`, người đã ký/đang chờ và hạn từng approval. Một người từ chối kết thúc vòng duyệt đó; người ký chỉ hủy quyết định của mình. Bất kỳ chữ ký bắt buộc bị hủy/hết hạn/mất quyền đều làm nhóm mất quyền triển khai. Để xin duyệt lại, tạo revision mới và lấy lại đủ chữ ký; không tái dùng chữ ký còn lại của vòng cũ.

Chỉ tạo quyền triển khai tổng hợp `approval_group` khi có đủ chữ ký còn hiệu lực. Prepare dùng group thay vì chọn một approval tùy ý. Runner nhận đầy đủ bằng chứng; backend commit tiêu thụ group và tất cả approval thành viên trong một giao dịch, giữ nguyên quy tắc một lần cho một job. Job STARTED/UNKNOWN vẫn phải được báo cáo/đối soát, không bị mất lịch sử khi policy thay đổi.

### Khóa phát hành khẩn cấp

Admin khóa/mở khóa project, bắt buộc lý do; mọi thành viên thấy banner người thực hiện, thời điểm, lý do và trạng thái. Khi khóa, chặn submit/resubmit, tạo/hoàn tất challenge duyệt, tạo nhóm đủ duyệt, prepare và commit mới cho cả release và rollback. Vẫn cho đọc, upload/lưu draft, hủy duyệt, thu hồi thẻ, xử lý hồ sơ/PIN và báo cáo job đã STARTED. Hạn mức thuộc thẻ nên không bị khóa chỉ vì một dự án đóng băng.

Thao tác khóa và commit phải được backend tuần tự hóa: nếu khóa có hiệu lực trước commit thì cài bị chặn; nếu commit đã thắng thì job tiếp tục báo cáo kết quả. Khi khóa, hủy challenge/nhóm/approval chưa dùng của project và job PREPARED. Mở khóa chỉ cho bắt đầu vòng duyệt mới, không hồi sinh approval, challenge hoặc job đã hủy. Không có nút vượt khóa bằng tài khoản Operator/Admin; muốn rollback cần Admin mở khóa có audit rồi duyệt rollback riêng.

## 13 Hợp đồng API mở rộng đề xuất

**Toàn bộ bảng sau là hợp đồng cần bổ sung, chưa phải endpoint hiện có.** Giữ namespace backend `8000`; các mutation nghiệp vụ mới yêu cầu `Idempotency-Key`, `expected_version` khi sửa trạng thái và lỗi máy đọc được. Body dưới đây là trường cốt lõi; backend phải công bố schema, giới hạn, enum, phân trang và ví dụ OpenAPI trước khi frontend bỏ mock. Không sửa giả OpenAPI hiện hành để coi backend đã hỗ trợ.

| Method và API đề xuất | Body/query hoặc dữ liệu trả về | Quyền |
| --- | --- | --- |
| `GET /projects/{project_id}/members` | Thành viên active và role tối thiểu phục vụ chọn người duyệt | Thành viên project/Admin |
| `GET /me/quota` | CardId, balance đã đối soát, as_of, pending_transactions, sync_status | Chủ tài khoản |
| `GET /cards/{card_id}/quota` | Trạng thái hạn mức tương tự; không đọc bí mật trực tiếp từ thẻ | Owner/Admin |
| `POST /cards/{card_id}/quota-grants` | `{amount,reason,claim_expires_at}` → grantId, owner/card binding, PENDING_ACCEPTANCE | Admin |
| `GET /cards/{card_id}/quota-grants` | Khoản cấp; lọc status, cursor, limit | Owner/Admin |
| `POST /quota-grants/{grant_id}/cancel` | `{expected_version,reason}`; chỉ khoản chưa bắt đầu nhận, khóa cạnh tranh với thao tác nhận | Admin |
| `GET /me/quota-transactions` | Bộ lọc cardId/type/status/time/cursor/limit, bằng chứng cấp/sử dụng | Chủ tài khoản |
| `GET /projects/{project_id}/quota-transactions` | Chỉ các lần dùng cho project này, lọc và phân trang; ẩn tổng số dư | Thành viên project/Admin |
| `GET /cards/{card_id}/quota-transactions` | Lịch sử toàn thẻ, gồm chữ ký và trạng thái đối soát | Owner/Admin |
| `GET /release-requests/{request_id}/comparison` | Bản nền/bản mới, permissions_added/removed, hashes, policy warnings, comparison_version | Thành viên project/Admin |
| `GET /release-requests/{request_id}/verification` | Các kiểm tra độc lập, lý do chặn, checked_at, can_deploy | Thành viên project/Admin |
| `POST /release-requests/{request_id}/verification-tests` | Raw APK bản sao test, giới hạn 100 MiB, không lưu đè artifact/không cấp quyền cài | Chỉ môi trường lab được bật, thành viên project/Admin |
| `GET /projects/{project_id}/approval-policy` | Chính sách theo environment và policy_version | Thành viên project/Admin |
| `PUT /projects/{project_id}/approval-policy` | `{expected_version,environments:[{environment_id,required_approvals}]}` | Admin |
| `GET /projects/{project_id}/release-control` | `{frozen,version,reason,changed_by,changed_at}` | Thành viên project/Admin |
| `POST /projects/{project_id}/freeze` | `{expected_version,reason}` | Admin |
| `POST /projects/{project_id}/unfreeze` | `{expected_version,reason}` | Admin |
| `GET /release-requests/{request_id}/approval-group` | GroupId, required_count, signed_count, thành viên, effective/reasons | Thành viên project/Admin |

Các endpoint hiện có cần **phiên bản hợp đồng mới**:

- Create/update release và rollback: thay `approver_id` bằng `approver_ids`, backend kiểm tra policy; phản hồi bổ sung policy snapshot, approver progress, groupId. Không gửi field mới vào API cũ rồi giả định đã có duyệt đôi.
- Challenge: vẫn tạo bằng token của từng Approver; body mới có `comparison_version` và `comparison_ack=true`, backend kiểm tra bản so sánh còn hiện hành và ghi nhận người xác nhận đã xem. Descriptor bổ sung groupId/policyHash và ràng buộc comparison_version. Mỗi chữ ký là quyết định riêng có chi phí 1 lượt.
- `POST /deployments/prepare`: bản mới nhận `{approval_group_id,runner_id}`; bundle và commit mở rộng để xác minh/tiêu thụ đủ nhóm. Không cho request cần 2 dùng payload cũ `{approval_id}` để vượt quorum.
- `GET /me/profile` và sync: thêm `job_title`, photo metadata/hash, profile_version, synced_at; dữ liệu ảnh được lấy qua endpoint được kiểm tra quyền, không URL public. Mã nhân viên và CardId vẫn chỉ đọc.
- History/CSV/audit: thêm grant/transaction, policy changes, frozen/unfrozen, partial approval, group và các ID liên quan; mã hóa trường nhạy cảm và kiểm tra quyền khi export.

Backend/bridge cần thêm luồng nhận hạn mức bằng challenge + ticket ký của backend + receipt ECC trên thẻ, xem mục 13 của [kiến trúc app](APP_ARCHITECTURE.md). Web Admin tạo grant, web chủ thẻ chuyển **grantId** sang app; không chuyển token/PIN hoặc challenge của phiên web. Nếu không có app, hiển thị đang chờ nhận, không tự đánh dấu nhận thành công.

Luồng grant phải giữ quyền nhận khi phát ticket: `PENDING_ACCEPTANCE → CLAIMING → ACCEPTED`; không rõ kết quả thẻ thì `PENDING_RECONCILIATION`. Chỉ grant chưa bắt đầu nhận mới hủy/hết hạn được; không hủy một operation có thể đã cộng trên thẻ. Receipt đến muộn phải được đối soát theo operation gốc. Backend và applet chốt định dạng receipt mới có domain, operationId, số dư trước/sau, counter và chữ ký; không giả định receipt quyết định V2 đã chứa hạn mức.

Mã lỗi mới đề xuất dùng chung web/app: `QUOTA_INSUFFICIENT`, `QUOTA_RECONCILIATION_REQUIRED`, `GRANT_EXPIRED`, `GRANT_CANCELLED`, `GRANT_ALREADY_ACCEPTED`, `QUORUM_NOT_MET`, `APPROVAL_GROUP_INVALID`, `PROJECT_FROZEN`, `COMPARISON_STALE`, `PHOTO_TOO_LARGE`, `CARD_UPGRADE_REQUIRED`. Đây là enum cần bổ sung vào hợp đồng, chưa phải lỗi API hiện tại. Hiển thị hành động tải lại/đối soát/nhận thêm lượt phù hợp, không retry PIN/ký tự động; backend vẫn trả lại kết quả gốc khi cùng idempotency key đã thành công, thay vì coi là một lần nhận/chi mới.

## 14 Trách nhiệm của các nhóm triển khai

| Nhóm | Phần phải làm |
| --- | --- |
| Web | Màn hình/role, ảnh và trạng thái sync, tạo grant, ledger, compare/verification, tiến độ duyệt đôi, freeze banner, lỗi/retry/export |
| Backend | Schema hồ sơ/ảnh mã hóa, ledger/grant chống lặp, APK permission parser, policy/quorum/group, freeze checks, kiểm chứng, audit, APIs và OpenAPI |
| Bridge | Nhận hạn mức có PIN/ECC, điều phối nộp lại receipt, ảnh chia khối, capability negotiation; không để frontend gửi APDU tùy ý |
| Applet | Phiên bản mới cho chức vụ/ảnh, hạn mức mã hóa và chống replay, cộng/trừ nguyên tử cùng receipt/counter, rekey đầy đủ khi đổi PIN |
| Runner | Xác minh đủ chữ ký/group, kiểm tra APK thực tế, dùng quyền một lần, xử lý freeze/commit race, báo cáo job đã bắt đầu |
| App | Nhập PIN, nhận grant, ký/quota, hồ sơ/ảnh, compare/bằng chứng/duyệt đôi và phối hợp handoff; xem bản bàn giao app |

Frontend có thể xây màn hình bằng mock cho phần mới, nhưng không được giả số dư, chữ ký hoặc cập nhật trạng thái thành công ở production khi chưa có API/thẻ hỗ trợ. V2 thiếu capability thì hiển thị cần nâng cấp, vẫn cho dùng chức năng tương thích hiện có.

## 15 Các phase triển khai và tiêu chí nghiệm thu mở rộng

| Phase | Kết quả bàn giao và điều kiện hoàn tất |
| --- | --- |
| 1 Chốt hợp đồng | Nhóm backend/bridge/applet chốt schema phiên bản, capability, giới hạn ảnh, enums/errors, chính sách hạn mức và quorum; xuất OpenAPI mới và mock dùng chung web/app |
| 2 Hồ sơ và thẻ | Web xem hồ sơ/ảnh đúng quyền, app đọc/sửa thẻ; kiểm thử Unicode, ảnh lỗi/quá lớn, employee_code bất biến, đổi PIN còn đọc được cả hồ sơ/ảnh |
| 3 Hạn mức và ledger | Admin tạo grant, owner nhận PIN/ECC; ký mới trừ 1, retry cùng giao dịch không trừ thêm; zero balance chặn ký duyệt nhưng không cản hủy/đổi PIN |
| 4 So sánh và kiểm chứng | Backend trả dữ liệu từ APK thật, web/app hiển thị quyền thêm/bớt, bản nền, chữ ký/hash; bản sao APK bị sửa phải bị chặn |
| 5 Duyệt đôi và freeze | Hai người độc lập đạt 2/2; nhóm thiếu/mất một chữ ký không prepare/commit được; khóa dự án chặn mutation đúng thời điểm, mở khóa không hồi sinh quyền |
| 6 Tích hợp và E2E | Cùng tài khoản và trạng thái trên web/app, Oracle/PCSC thật của lab, runner và Emulator; backup/restore toàn bộ DB + NVM + khóa/config theo quy trình hiện có |

Ca nghiệm thu bắt buộc: không nhận grant bằng sai chủ/sai thẻ; grant hết hạn/hủy/replay không cộng; mất phản hồi nhận/ký có thể đối soát mà không cộng/trừ hai lần; hai lệnh ký đồng thời với số dư 1 chỉ thành công một quyết định mới; mất nguồn không có trường hợp receipt có mà chưa trừ hoặc trừ hai lần. Thử ký lần 33, archive/đổi PIN/rollover không tăng số dư hay reset counter. Restore DB/NVM lệch mốc phải vào đối soát và chặn giao dịch mới, không khôi phục lượt đã dùng bằng rollback dữ liệu.

Với duyệt đôi: cùng user hai thẻ không được tính hai người; chữ ký khác revision/hash/đích/policy không ghép; request cần 2 không dùng API cũ để cài; hủy/hết hạn một thành viên chặn cả nhóm; commit nhóm chỉ dùng một lần. Với freeze: kiểm tra khóa giữa challenge/sign/complete/prepare/commit, vẫn nhận báo cáo STARTED/UNKNOWN và mở khóa không hồi sinh job PREPARED đã hủy. Kiểm tra quyền bằng HTTP trực tiếp, không chỉ bằng nút ẩn.
