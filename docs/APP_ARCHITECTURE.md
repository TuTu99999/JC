# Kiến trúc app Android ReleasePass

> Cập nhật 06/12/2026: dùng [Kiến trúc app 3 role](APP_ARCHITECTURE_3_ROLES.md) và [ma trận quyền chung](ROLE_SPEC_3.md) để triển khai phiên bản mới. Nội dung 5 role dưới đây là thiết kế trước đó. Backend/bridge đã chuyển quyền; tài liệu app mới dành cho nhóm Android triển khai, chưa sửa mã nguồn APK.

Ngày cập nhật: 26/11/2026. Đối tượng: nhóm xây dựng app và tích hợp Card Bridge. App mục tiêu chạy trên Android Emulator. Bản bàn giao gồm nền tảng Android Java/applet V2 hiện tại và yêu cầu mở rộng tại mục 12–17: hồ sơ có chức vụ/ảnh, hạn mức ký duyệt, so sánh APK, kiểm chứng chữ ký/hash, duyệt hai người và khóa phát hành theo dự án.

**Cập nhật demo V3:** thẻ demo và phần backend/bridge/runner tối thiểu đã nâng cấp cho luồng một người duyệt, hạn mức/ledger, chức vụ và ảnh trên thẻ. Giao diện chưa thay đổi. Các bảng đề xuất bên dưới vẫn là yêu cầu cho sản phẩm, không tự coi duyệt đôi/so sánh permission/freeze đã có. API demo V3 đã triển khai và các khác biệt được liệt kê tại [CARD_V3 mục 10](CARD_V3.md#10-tích-hợp-demo-v3-đang-chạy); ưu tiên OpenAPI hiện hành khi tích hợp. Ảnh chưa đồng bộ backend.

App là giao diện trực tiếp cho chủ thẻ: nhập PIN, đọc/sửa hồ sơ, xem descriptor và ký. App có thể cung cấp chức năng Developer, Operator và Admin theo quyền tài khoản; cùng dữ liệu nghiệp vụ với web, không có backend hoặc bộ quyền độc lập trong APK.

**Trạng thái bàn giao:** mục 1–11 mô tả nền tảng hiện tại. Mục 12–17 là yêu cầu cần phát triển, được ưu tiên khi mở rộng hành vi duyệt đơn hiện tại. API đề xuất chưa có trong OpenAPI hiện hành; cần backend/bridge/applet mới để chạy thật. Nhóm app xây UI và tích hợp, không tự thay applet/crypto bằng mã trong APK để giả hỗ trợ các nghiệp vụ mới.

## 1 Kiến trúc kết nối

```mermaid
flowchart LR
    U[Người dùng Android app] --> UI[Giao diện theo role]
    UI --> BA[Backend API client]
    UI --> CA[Card Bridge client]
    BA --> T[ADB reverse 8000]
    T --> B[Backend trên Windows]
    CA --> L[ADB reverse 8765]
    L --> C[Card Bridge trên Windows]
    C --> B
    C --> P[Windows PCSC]
    P --> J[Oracle Simulator và applet V2]
    C --> R[Runner cục bộ]
    R --> B
    R --> E[ADB cài APK mục tiêu]
    B --> D[(PostgreSQL và kho APK)]
```

| Nội dung | Cấu hình hiện tại |
| --- | --- |
| App quản lý | Package `com.releasepass.demo`, source `android-demo`, Android Views/Java |
| Thiết bị lab | Pixel_7, `emulator-5554`, Android API tối thiểu 26 |
| Backend app gọi | `http://127.0.0.1:8000` trên Android, đi qua ADB reverse |
| Bridge app gọi | `http://127.0.0.1:8765` trên Android, đi qua ADB reverse |
| Thẻ và reader thật của lab | Oracle Simulator trên laptop; `Oracle Java Card PCSC Reader 0` |
| Nơi cài APK mục tiêu | Emulator đã đăng ký với backend/runner; khác khái niệm APK quản lý ReleasePass |

Android không đọc Oracle trực tiếp qua NFC. Không gắn nhãn nút là quét NFC; dùng **Kết nối thẻ Oracle**. App không chạy applet Java Card hoặc lưu private key ký thay thẻ. Một Emulator có thể chứa cả app quản lý và APK mục tiêu, nhưng package/policy/signing identity của hai APK là hai đối tượng khác nhau.

Thiết lập từ laptop, sau mỗi lần khởi động lại ADB/Emulator nếu cần:

```powershell
$env:ANDROID_USER_HOME = 'D:\JavaCard\data\android-user'
$env:ANDROID_SDK_HOME = 'D:\JavaCard\data\android-home'
& "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" -s emulator-5554 reverse tcp:8000 tcp:8000
& "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" -s emulator-5554 reverse tcp:8765 tcp:8765
```

Launcher `scripts/open_android.py` tự làm phần kết nối này. Không bật reverse thì localhost trong Android là chính Android, không phải backend laptop. Điện thoại vật lý/Internet chưa có đường kết nối tương đương; cần thiết kế kết nối có xác thực riêng, không public bridge hay mở cleartext tùy ý. App desktop tương lai có thể dùng cùng API bridge trên laptop, không cần ADB reverse.

## 2 Cấu trúc module app cần xây

| Module | Trách nhiệm |
| --- | --- |
| Session và quyền | Đăng nhập một tài khoản, lưu token trong bộ nhớ, đọc `/me`, chọn project và tính quyền giao diện |
| BackendApi | Request nghiệp vụ, idempotency, revision, lỗi HTTP và DTO đúng OpenAPI |
| BridgeApi | Pairing, connect/verify/session/profile/sign/archive; không tự gửi APDU |
| CardSession | Trạng thái reader/thẻ/PIN, chủ thẻ, timeout; điều phối thao tác nối tiếp |
| ReleaseWorkflow | Tạo/gửi yêu cầu, đọc descriptor, ký/hủy, quản lý requestId/challengeId/approvalId |
| DeploymentWorkflow | Prepare, chạy/đối soát cùng jobId và đọc kết quả |
| ReceiptHistory | Phân biệt lô hiện tại trên thẻ và lịch sử PostgreSQL, phục hồi mất phản hồi |
| AdminWorkflow | Người dùng/project/membership, policy, enrollment và thu hồi theo quyền |
| ApproverProfile | Hồ sơ/ảnh, upload chia khối qua bridge, phân biệt bản thẻ và bản đồng bộ |
| SigningQuota | Số dư, grant chờ nhận, xác nhận PIN/ECC, ledger và đối soát giao dịch |
| ArtifactComparison | Bản nền/bản mới, quyền Android thêm/bớt, certificate/hash, dữ liệu gắn revision |
| EvidenceVerification | Kết quả kiểm chứng từ backend, phân biệt chữ ký đúng với còn quyền cài |
| ApprovalGroup | Tiến độ 0/2–2/2, quyết định của từng người, group và hiệu lực |
| ProjectReleaseControl | Banner dự án khóa/mở, vô hiệu thao tác tương ứng; Admin điều khiển có lý do |

Tách API client khỏi màn hình để Activity/Fragment không chứa mã ký ECDSA, mã hóa AES hoặc ADB. PIN chỉ tồn tại ngắn trong form/bộ nhớ yêu cầu, không đưa vào ViewModel lưu bền, saved state, crash report, analytics hoặc log HTTP. Nếu có lưu credential bền trong sản phẩm, cần thiết kế Android Keystore cho dữ liệu phù hợp; bản lab hiện không phải cơ chế đăng nhập bền của sản phẩm.

## 3 Vai trò và phân quyền trên app

Role lấy từ `GET /me`: `is_admin` toàn hệ thống và danh sách `memberships[{project_id,role}]`. Không dùng role gán trong APK hoặc chỉ dựa trên màn hình đang chọn.

Giá trị role trong API là `DEVELOPER`, `APPROVER`, `OPERATOR`, `AUDITOR`. Một user có thể có nhiều membership trong cùng project. Kiểm tra role theo project đang thao tác; quyền Admin lấy từ `is_admin`, không đưa `ADMIN` vào membership.

| Chức năng | Admin | Developer theo project | Approver theo project | Operator theo project | Auditor theo project |
| --- | --- | --- | --- | --- | --- |
| Đọc yêu cầu, APK, deployment/lịch sử project | Có | Có | Có | Có | Có |
| Upload, tạo release/rollback | Cần thêm Developer | Có | Không | Không | Không |
| Sửa/gửi/rút yêu cầu | Theo role/chủ yêu cầu | Requester, đúng trạng thái | Không | Không | Không |
| Từ chối hoặc ký duyệt/hủy | Cần thêm Approver và được chỉ định | Không | Đúng người được giao, đúng thẻ/PIN | Không | Không |
| Đọc/sửa hồ sơ thẻ, đổi PIN, archive | Không thao tác hộ thẻ active | Chỉ khi đồng thời là chủ thẻ Approver | Thẻ của mình, phiên hợp lệ | Chỉ khi đồng thời có Approver phù hợp | Không chỉ vì có Auditor |
| Đọc archive của chính tài khoản | Lịch sử của mình hoặc card cụ thể theo quyền Admin | Có nếu có lịch sử của mình | Có | Có nếu có lịch sử của mình | Có nếu có lịch sử của mình |
| Prepare và chạy job | Cần thêm Operator | Không | Không | Đúng Operator đã prepare | Không |
| Cấp/thu hồi thẻ, đặt policy | Có | Không | Không | Không | Không |
| Đồng bộ thu hồi bền lên thẻ | Có, thẻ hiện diện và phiên Admin | Không | Không | Không | Không |
| Audit toàn hệ thống, hủy khẩn cấp | Có | Không | Không | Không | Không |

Requester không được tự duyệt, kể cả đồng thời có Developer và Approver. Operator không có quyền ký chỉ vì được phép cài. Một tài khoản có thể nhiều role; backend hiện không bắt Operator là người thứ ba độc lập.

Kết nối đầu đọc chưa chứng minh quyền dùng dữ liệu: mọi người có tài khoản/pairing hợp lệ có thể tới bước connect, còn thao tác bảo vệ phải đúng chủ thẻ và được backend/applet cho phép. Admin chỉ cấp thẻ hoặc đẩy thu hồi; không có grant thao tác như chủ của một thẻ active khác.

## 4 Màn hình và nội dung giao diện

| Màn hình | Nội dung chính | Hành động và điều kiện |
| --- | --- | --- |
| Đăng nhập | Username/password, thông báo lỗi, dịch vụ đang kết nối | Đăng nhập chính mình; không có chọn tài khoản demo của mọi role trong sản phẩm |
| Cấu hình kết nối lab | Backend/bridge URL, trạng thái đường hầm, pairing đã thiết lập | Kiểm tra health; bảo vệ pairing, không in token trên dashboard |
| Trang chủ | Project, role hiện hành, việc được giao, cảnh báo PIN/khóa, job chưa xong | Điều hướng theo quyền; số liệu lấy từ API hiện có |
| Thẻ của tôi | Reader, cardId, keyVersion, retries, hạn, trạng thái xác thực, count/capacity/counter | Kết nối/ngắt, nhập PIN, xác thực; sai thẻ thì chặn |
| Hồ sơ trên thẻ | Tên hiển thị, mã nhân viên, email, đơn vị | Sửa ba trường liên hệ qua bridge; employee_code không cho sửa sau personalization |
| Đổi PIN | PIN cũ, PIN mới và xác nhận | 6–12 chữ số, chặn trùng, xác nhận rồi đổi; mở lại phiên bằng PIN mới |
| Biên nhận trên thẻ | Lô hiện tại, index, action, version, hash, counter/challengeId | Đọc, gửi lại khi mất phản hồi, archive có xác nhận |
| Lịch sử đã lưu | Archive từ mọi thẻ của tài khoản, phân trang, thẻ cũ | Đọc backend; không tạo quyền cài từ lịch sử |
| Kho APK | Package/version/hash/certificate | Developer chọn tệp raw/upload; thành viên đọc |
| Yêu cầu của tôi | Tạo/gửi/sửa/rút request, revision | Developer, theo quyền sở hữu/trạng thái |
| Chờ tôi duyệt | Request PENDING_APPROVAL giao cho mình | Approver chọn request; không dựa vào badge frontend để bỏ kiểm tra |
| Chi tiết quyết định | Action, package/version/hash/size, project, đích, requester, revision, hạn, keyVersion | Đọc trước khi ký; không cho chỉnh descriptor nhận từ backend |
| Triển khai | Approval, runner/device, PREPARED/STARTED/UNKNOWN và kết quả | Operator prepare/chạy/đối soát; disable nếu approval ineffective |
| Lịch sử và rollback | Job SUCCEEDED cũ, deployment hiện hành, hash quan sát | Developer tạo rollback; Approver ký riêng; Operator triển khai |
| Quản trị | User/project/roles, registry thẻ, policy và emergency revoke | Chỉ Admin; nghiệp vụ vẫn cần role tương ứng |

Màn hình thẻ phải tách **PIN đã đúng trên thẻ** với **đã được backend xác thực**. Khi `/verify-pin` trả `verified=false,pin_verified=true,pin_change_required=true`, chỉ hướng dẫn đổi PIN; không hiện thẻ đã sẵn sàng ký.

## 5 API backend app gọi trực tiếp

Các endpoint dưới đây thuộc cổng `8000`; headers dùng Bearer token của chính người đang đăng nhập. `K` là `Idempotency-Key` bắt buộc 8–128 ký tự. [OpenAPI backend](contracts/backend.openapi.json) chứa schema đầy đủ; không tự đổi tên JSON field.

| Nhóm | Method và API | Dữ liệu/điều kiện |
| --- | --- | --- |
| Phiên | `POST /auth/login`, `GET /me`, `POST /auth/logout` | Login trả token opaque và expires_at; chưa có refresh token |
| Project | `GET /projects`, `GET /projects/{project_id}/environments`, `GET /environments/{environment_id}/devices` | Chọn đích theo phạm vi được đọc |
| APK | `POST /artifacts` với query project_id, K | Raw bytes `application/octet-stream`, tối đa 100 MiB; Developer |
| Đọc APK | `GET /artifacts`, `GET /artifacts/{artifact_id}`, `GET /artifacts/{artifact_id}/download` | List có query project_id |
| Tạo release | `POST /release-requests`, K | `{project_id,artifact_id,environment_id,device_id,approver_id,reason}` |
| Danh sách/chi tiết | `GET /release-requests`, `GET /release-requests/{request_id}` | List có query project_id; lọc hàng chờ theo approverId ở UI |
| Sửa draft | `PUT /release-requests/{request_id}`, K | Draft đầy đủ và revision; chỉ DRAFT của requester |
| Chuyển trạng thái | `POST /release-requests/{request_id}/submit`, `POST /release-requests/{request_id}/withdraw`, `POST /release-requests/{request_id}/resubmit`, `POST /release-requests/{request_id}/reject`, K | `{revision}`, reject thêm reason; quy tắc như bản web |
| Tạo challenge | `POST /release-requests/{request_id}/signing-challenges`, K | `{revision,card_id}`; Approver được chỉ định |
| Đọc challenge | `GET /signing-challenges/{challenge_id}` | Đúng user và cùng phiên đã tạo |
| Challenge hủy | `POST /approvals/{approval_id}/revocation-challenges`, K | `{card_id,reason}`; chưa consumed |
| Đọc approval | `GET /approvals/{approval_id}`, `GET /release-requests/{request_id}/approvals` | Dùng `effective`, không chỉ status lưu |
| Rollback | `POST /rollback-requests`, K | `{target_deployment_id,approver_id,reason}`, sau đó submit |
| Prepare | `POST /deployments/prepare`, K | `{approval_id,runner_id}`, role Operator |
| Đối soát trạng thái | `GET /deployments/{deployment_id}`, `GET /devices/{device_id}/deployments` | Giữ cùng jobId khi mất phản hồi |
| Lịch sử | `GET /projects/{project_id}/history`, `GET /projects/{project_id}/history.csv` | Phạm vi project |
| Thẻ và cảnh báo | `GET /cards`, `GET /cards/{card_id}`, `GET /cards/{card_id}/keys`, `GET /cards/key-notices`, `GET /cards/pin-notices` | Chủ thẻ hoặc Admin theo API |
| Archive dài hạn | `GET /me/receipt-archives`, `GET /cards/{card_id}/receipt-archives` | `offset>=0`, `limit=1..100`; card cụ thể cần owner/Admin |
| Hồ sơ đã sync | `GET /me/profile` | Bản liên hệ backend; khác dữ liệu đang nằm trên thẻ |

Nếu xây đủ màn hình Admin trong app, dùng các API hiện có: `GET /users`, `POST /users`, `POST /users/{user_id}/state`, `POST /projects`, `POST /projects/{project_id}/members`, `DELETE /projects/{project_id}/members/{user_id}/{role}`, `PUT /projects/{project_id}/apk-policy`, `GET /projects/{project_id}/apk-policy`, `POST /projects/{project_id}/environments` K, `POST /environments/{environment_id}/devices` K, `POST /runners` K, `POST /devices/{device_id}/runner`, `POST /cards/{card_id}/revoke`, `POST /cards/{card_id}/rotation-policy`, `POST /cards/{card_id}/pin-policy`, `POST /approvals/{approval_id}/emergency-revoke`, `POST /deployments/{deployment_id}/mark-unknown`, `GET /audit-events`. Quyền và payload chi tiết ở [kiến trúc web](WEB_ARCHITECTURE.md).

## 6 API bridge app gọi

Các API dưới đây thuộc cổng `8765`, không phải backend. Ngoại trừ health, cần cả `Authorization: Bearer <login-token>` và `X-Bridge-Token: <pairing>`. Dùng cùng token app khi tạo challenge ở backend và khi gọi bridge ký.

| Method và API | Body hoặc query | Kết quả/điều kiện |
| --- | --- | --- |
| `GET /health` | Không | Bridge sẵn sàng, chưa chứng minh có thẻ |
| `GET /readers` | Không | Danh sách reader Windows |
| `POST /connect` | `{reader}` | SELECT applet, trả info; mở phiên exclusive gắn token hiện tại |
| `POST /disconnect` | Không | Nhả reader và phiên trong bộ nhớ |
| `GET /session` | Không | Info và backend_authenticated; xử lý reset/expiry |
| `POST /verify-pin` | `{pin}` | Auth proof, có thể tự rollover; đọc verified/pin_change_required |
| `GET /storage` | Không | receipt_count/capacity, sign_counter, profile limit; không phải API đọc bí mật |
| `GET /profile` | Không | Hồ sơ thật từ thẻ, cần phiên bảo vệ |
| `POST /profile` | `{display_name,email,department}` | Ghi hồ sơ vào thẻ; employee_code giữ nguyên |
| `POST /profile/sync` | Không | Đọc thẻ rồi đồng bộ backend; chưa sửa thẻ nếu chỉ sync |
| `POST /change-pin` | `{old_pin,new_pin}` | Đổi và mã hóa lại; kết thúc phiên, kết nối lại bằng PIN mới |
| `GET /receipts` | `offset=0..32`, `limit=1..32` | Biên nhận lô hiện tại và index |
| `GET /receipts/{index}` | index 0–31 | Một biên nhận còn trên thẻ |
| `POST /receipts/archive` | Không | Lưu đủ lô, ACK ký rồi giải phóng; giữ counter |
| `POST /decisions/sign` | `{challenge_id,pin}` | Bridge ký/nộp; trả receipt và approval hoặc revocation |
| `POST /decisions/complete` | `{receipt_index}` | Nộp lại receipt có sẵn; không ký lại |
| `POST /deployments/{deployment_id}/run` | Không | Gọi runner cục bộ; đúng Operator đã prepare |
| `POST /enrollments/prepare` | `{user_id,key_validity_days,pin_validity_days}` | Admin tổ chức cấp; tạo ticket/backend enrollment |
| `POST /enrollments/personalize` | `{enrollment_id,pin,profile?}` | Cùng phiên Admin; chủ thẻ nhập PIN trên máy tin cậy |
| `POST /control/sync` | Không | Admin chuyển thông báo thu hồi vào thẻ; cần connect bằng phiên Admin |

Phản hồi `/decisions/sign` gồm `backend_accepted`, `receipt` và `approval`. Khi hủy, trường `approval` chứa đối tượng revocation với `kind=REVOCATION`, không giả định luôn có approval.status=ISSUED.

App không gọi `/runner/jobs/...` bằng token người dùng. Runner token nằm trên laptop. Không có API bridge gửi APDU tùy ý; giữ ranh giới này trong sản phẩm.

## 7 Những API do bridge tự điều phối

Frontend gọi các API mức nghiệp vụ ở phần 6, không viết lại logic bên dưới:

| API backend nội bộ luồng thẻ | Mục đích |
| --- | --- |
| `POST /cards/{card_id}/auth-challenges` và `POST /card-auth-challenges/{challenge_id}/complete` | Chứng thực thẻ và tạo card session |
| `GET /cards/{card_id}/access` | Bridge gửi thêm X-Card-Session để kiểm tra quyền hiện hành |
| `POST /cards/{card_id}/pin-state-challenges` và `POST /cards/{card_id}/pin-state-challenges/{challenge_id}/complete` | Chứng minh PIN generation đã đổi; không gửi PIN tới backend |
| `POST /cards/{card_id}/key-rotations` và `POST /cards/{card_id}/key-rotations/{rotation_id}/complete` | Tự rollover khi đến hạn, proof khóa cũ/mới |
| `POST /cards/{card_id}/operation-grants` | Grant gắn nonce do thẻ sinh, INS và hash payload; không phải quyền cài APK |
| `POST /cards/{card_id}/receipt-archives` | Backend xác minh/lưu lô rồi ký ACK |
| `POST /signing-challenges/{challenge_id}/complete` | Nộp counter/chữ ký quyết định |
| `POST /cards/enrollments` và `POST /cards/enrollments/{enrollment_id}/complete` | Cấp danh tính và kiểm tra proof personalization |
| `PUT /me/profile` | Đồng bộ liên hệ đọc từ thẻ; API không biến hồ sơ này thành bằng chứng nhận dạng ký |

Runner dùng credential riêng để gọi `GET /runner/jobs/{deployment_id}`, `GET /runner/jobs/{deployment_id}/artifact`, `POST /runner/jobs/{deployment_id}/commit`, `POST /runner/jobs/{deployment_id}/report`. Bridge `/run` điều phối việc này, app không giữ credential hoặc tự báo SUCCEEDED.

## 8 Luồng người dùng quan trọng

### Đăng nhập và dùng thẻ

1. Login backend, giữ token/expires_at; đọc `/me` và project. Kết nối health backend/bridge.
2. Đọc readers, connect reader đã chọn; đối chiếu cardId/userId với tài khoản và registry.
3. Người dùng nhập PIN, gọi `/verify-pin` một lần. Sai PIN hiển thị số lượt còn lại, không tự thử lại.
4. Nếu key hết hạn, vẫn cho dùng verify-pin để bridge rollover; không khóa luôn nút xác thực. Nếu PIN hết hạn, chuyển form đổi PIN theo phản hồi.
5. Khi verified và backend_authenticated phù hợp, cho đọc hồ sơ/biên nhận. Deselect/reset/đổi phiên phải bỏ trạng thái verified ở UI.

### Phát hành và ký

1. Developer tạo/gửi request trên web hoặc app. Approver chọn requestId được giao và đọc lại nội dung.
2. App tạo signing challenge bằng token hiện tại của Approver. Không nhận challenge do phiên web khác tạo rồi dùng token app mới để ký.
3. Màn hình quyết định hiển thị action RELEASE/ROLLBACK/REVOKE_APPROVAL, APK/package/version/hash/size/certificate, đích, revision, thời hạn và keyVersion. Dùng descriptor backend trả về, không dựng lại từ form.
4. Người duyệt xác nhận nội dung và nhập PIN cho quyết định mới; gọi bridge `/decisions/sign`. “Nhập lại PIN” không có nghĩa phải đổi sang PIN khác mỗi lần ký.
5. Bridge kiểm tra owner/quyền, nonce/grant tại thẻ, tự archive nếu đầy, nhận chữ ký và nộp backend. UI chỉ báo duyệt thành công khi `backend_accepted=true`.
6. Refresh request/approval và web có thể poll cùng dữ liệu. Mỗi người dùng một tài khoản; không chuyển tự động token Developer sang Approver như launcher demo.

### Operator cài và đối soát

App Operator có thể nhận approvalId hoặc deploymentId từ web. Với approvalId chưa prepare, gọi backend prepare rồi bridge run. Nếu web đã prepare, cùng user Operator có thể chạy job bằng phiên app riêng: ràng buộc job là operatorId, khác ràng buộc challenge là login_digest. Vẫn phải có pairing và đúng runner/device.

Giữ màn hình progress, cho đọc lại cùng job. PREPARED chuyển STARTED khi backend commit và approval thành CONSUMED; SUCCEEDED chỉ từ runner kiểm tra APK thực tế. Mất mạng/UNKNOWN thì đối soát cùng job, không tạo job mới hoặc cài lại bằng ADB trong app.

### Archive và khôi phục phản hồi

Thẻ có 32 ô cho một lô. Bridge lưu đủ lô, chờ backend commit và ký ACK gắn count/counter/hash rồi applet mới giải phóng. Không đặt lại counter/PIN/khóa/hồ sơ; lỗi DB/mạng/ACK giữ lô trên thẻ. Archive không làm approval cũ còn hiệu lực trở lại.

Index 0–31 là vị trí trong **lô hiện tại**, không phải định danh lịch sử bền. Khi khôi phục, đối chiếu cardId, sign_counter, challengeId và descriptor_hash; không giữ index qua một lần archive rồi dùng mù.

Nếu receipt còn trên thẻ, gọi `/decisions/complete` đúng index. Nếu chỉ còn ở archive, có thể dùng counter/signature đã lưu để gọi backend `/signing-challenges/{id}/complete` trong cùng phiên gốc và khi challenge còn được phép; backend vẫn quyết định chấp nhận. Đăng nhập lại bằng token mới, hết hạn hoặc revision thay đổi có thể khiến receipt chỉ còn giá trị bằng chứng; không tự tạo challenge mới rồi gắn chữ ký cũ.

### Cấp và thu hồi

Admin chọn owner đã có Approver, dùng app để connect thẻ trắng, prepare enrollment, cho chủ thẻ nhập PIN rồi personalize. Cùng phiên Admin tổ chức hai bước bridge. Applet sinh khóa riêng; backend chỉ nhận public key/proof. Cấp lại thu hồi thẻ active cũ, không sửa NVM/ID để giả giữ cùng thẻ.

Form personalization cần chuẩn bị hồ sơ ban đầu, đặc biệt employee_code, vì trường này không sửa qua API cập nhật hồ sơ sau đó. Backend cho phép profile tùy chọn; giao diện sản phẩm nên yêu cầu thông tin nhân sự cần thiết ngay khi cấp.

Admin thu hồi tại backend trước; muốn ghi cờ thu hồi bền vào thẻ thì ngắt phiên cũ, connect bằng token Admin và `/control/sync`. Không báo đã ghi vào thẻ nếu thẻ không hiện diện. Đồng bộ không mở lại được thẻ đã latch thu hồi.

## 9 Trạng thái và xử lý lỗi

| Tình huống | Cách hiển thị và hành động |
| --- | --- |
| READER_NOT_FOUND, NO_CARD, CARD_REMOVED | Chưa có đầu đọc/thẻ; xóa verified, cho kết nối lại |
| BRIDGE_PAIRING_REQUIRED, ORIGIN_FORBIDDEN, HOST_FORBIDDEN | Sửa pairing/địa chỉ/allowlist của môi trường, không tắt xác thực bridge để bỏ qua |
| READER_BUSY, BRIDGE_SESSION_MISMATCH | Web/app khác giữ phiên hoặc token đã đổi; yêu cầu ngắt đúng phiên, không giành reader |
| PIN_INVALID | Hiện retries trả về; một lần bấm là một lần thử, không tự retry |
| CARD_BLOCKED | Hết lượt PIN, dừng thao tác; không có PUK/unblock trong bản hiện tại |
| CARD_KEY_EXPIRED | Cho verify-pin để rollover; khóa nút ký/cài với khóa cũ |
| PIN_CHANGE_REQUIRED, PIN_REUSED | Mở form đổi PIN; chặn PIN hiện tại và PIN trước, không ký trước khi đổi xong |
| CARD_REVOKED, CARD_REVOKED_ON_CARD | Dừng thao tác; phân biệt thu hồi backend và latch tại thẻ |
| CARD_SIGNED_BACKEND_REJECTED | Thẻ đã ký, có thể backend chưa nhận; giữ định danh receipt và khôi phục, không ký lại mù |
| AUTH_INVALID, CARD_SESSION_EXPIRED, CARD_RESET | Xóa trạng thái tương ứng, đăng nhập/kết nối/xác thực lại |
| APPROVAL_CONSUMED, APPROVAL_REVOKED, VERSION_CONFLICT | Đọc lại dữ liệu, không tự chọn approval cũ hoặc bỏ kiểm tra revision |
| BACKUP_IN_PROGRESS hoặc service restart | Hiển thị sao lưu, disable mutation; sau phục hồi kết nối và nhập PIN lại khi cần |
| Job UNKNOWN hoặc timeout cài | Đọc/đối soát cùng deploymentId, giữ thiết bị bị khóa đến khi có kết luận |

Bridge giữ một kết nối exclusive và gắn nó với token đăng nhập. Cùng user nhưng token khác cũng không được giả dùng lại phiên thẻ. Khi đổi tài khoản/project cần đánh giá lại quyền; khi đổi tài khoản phải ngắt reader. Tác vụ đang chạy được điều phối ngoài vòng render để xoay màn hình không tự gửi lại PIN/ký/cài. Không tự disconnect giữa một lệnh thẻ đang thực hiện chỉ vì Activity tạm thay đổi cấu hình.

## 10 Điều kiện tương thích V2 và việc cần bổ sung

Applet V2 vẫn giữ `protocol_version=1` của byte format identity; capability APDU INS 15 trả 02. Không dùng riêng trường protocol_version để kết luận applet cũ/mới. Bridge hiện chưa có REST capabilities riêng; nếu app cần badge phiên bản chắc chắn, cần bổ sung endpoint bridge chỉ đọc, không mở APDU tùy ý cho frontend.

Các thao tác V2 đã nằm trong bridge nên client cũ dùng các API mức cao vẫn có thể hoạt động sau cập nhật cấu hình/thẻ. Màn hình archive/lịch sử qua các thẻ là phần nhóm app cần bổ sung nếu bản giao diện hiện chưa có. Chức năng demo có sẵn không đồng nghĩa đã có màn hình sản phẩm hoàn chỉnh.

API directory thành viên để chọn approver, danh sách/quản trị runner, phân trang danh sách lớn và thông báo/deep link còn cần thống nhất với backend, như [bản web](WEB_ARCHITECTURE.md). Không dùng `GET /users` bằng token Developer; endpoint này dành Admin. Không đọc file credential hoặc tự ghép cấu hình demo thành cơ chế chọn approver của sản phẩm.

Đăng ký runner trong backend chưa tự cài runner lên Windows. Đặt credential vào cấu hình cục bộ là bước vận hành trên laptop; chưa có API cho app Android ghi `runner-config.json` từ xa. Không nhúng token runner vào APK để bù phần này.

Bản lab hiện import nhiều token qua launcher và có nút điền PIN demo. Sản phẩm cần login một người, nhập PIN thực và pairing có quản lý; không hardcode các giá trị demo trong APK. Không đưa private key, khóa AES thẻ, runner token, profile plaintext hoặc PIN vào tài liệu/log/clipboard.

## 11 Triển khai và nghiệm thu cho nhóm app

1. Dựng giao diện login/project và hai HTTP client tách base URL, không trộn path giữa backend/bridge.
2. Tích hợp reader/connect/session/PIN; thử đúng thẻ, sai chủ, sai pairing, reset và reader bị web giữ.
3. Tích hợp hồ sơ/đổi PIN/hạn/rollover; xử lý `verified=false` khi quá hạn PIN.
4. Hàng chờ ký, descriptor bất biến, ký/hủy riêng và phục hồi receipt khi mất phản hồi.
5. Archive chủ động/tự động, lịch sử thẻ cũ và phân trang; kiểm tra ký lần 33 không đổi counter về 1.
6. Developer và Operator: upload raw APK, revision/idempotency, prepare/run, rollback, UNKNOWN.
7. Admin: enrollment/thu hồi/policy theo quyền; không ký hộ bằng tài khoản Admin thuần.

Nghiệm thu trên Oracle thật qua Windows PCSC và ADB reverse, dùng NVM/DB test cho ca sai PIN/thu hồi/mất nguồn. Kiểm tra app nền/xoay màn hình/đổi tài khoản không gây ký hai lần, token khác không nhận challenge cũ, Operator khác người prepare bị chặn và app không giữ runner credential. Kiểm thử riêng cả endpoint trực tiếp và thao tác giao diện; không làm đầy/khóa thẻ demo chỉ để thử ca âm.

Hợp đồng và bằng chứng: [backend OpenAPI](contracts/backend.openapi.json), [bridge OpenAPI](contracts/bridge.openapi.json), [Applet V2](CARD_CONTROLS.md), [PIN](PIN_POLICY.md), [khóa ký](KEY_LIFECYCLE.md), [app demo hiện có](ANDROID_DEMO.md), [luồng job](PHASE56.md).

## 12 Nghiệp vụ mở rộng và màn hình app

### Hồ sơ người duyệt

Hồ sơ gồm `employee_code` (mã nhân viên), `display_name` (họ tên), `department` (đơn vị), `job_title` (chức vụ), `email`, ảnh. CardId lấy từ danh tính thẻ và registry; membership/role lấy từ backend theo project, không từ trường chức vụ hay hồ sơ do người dùng sửa. Mã nhân viên chỉ đọc sau enrollment; sửa sai danh tính qua Admin/cấp lại có audit.

Applet V2 chỉ có bốn trường text, giới hạn 512 byte; `job_title` và ảnh cần applet/bridge/backend mới. Ảnh phải được lưu mã hóa thực sự trên thẻ, không chỉ URL trên backend. Mục tiêu ảnh JPEG/PNG tối đa 32 KiB sau chuẩn hóa, cạnh dài tối đa 256 px; capability của applet mới là giới hạn được áp dụng thực tế. Bridge kiểm tra lại loại/size/hash, không tin chỉ kiểm tra ở Android. Ảnh chia khối, kiểm tra toàn vẹn, chỉ kích hoạt phiên bản mới sau khi ghi đủ; mất kết nối giữ hồ sơ/ảnh cũ hợp lệ hoặc upload chờ tiếp tục, không lộ hồ sơ nửa cập nhật.

App đọc capability trước khi mở form mới, hiển thị dữ liệu thẻ và bản đồng bộ backend riêng với `profile_version`, `photo_sha256`, `synced_at`. Chủ thẻ xác thực PIN để đọc/sửa thẻ; sync không tự chứng minh thông tin là dữ liệu nhân sự đã được cơ quan xác nhận. Hồ sơ và ảnh đều mã hóa AES theo thiết kế khóa dẫn xuất từ PIN của thẻ; đổi PIN phải rekey cả ảnh và trạng thái hạn mức. Không tự lưu khóa AES hoặc private key trên Android. Không cache ảnh/hồ sơ plaintext bền mặc định, không đưa PIN/ảnh/hồ sơ vào log, backup Android hoặc crash report.

### Hạn mức ký duyệt và lịch sử

Hạn mức tính bằng lượt ký, thuộc CardId và dùng chung cho các project mà chủ thẻ có Approver. Không phải tiền hoặc phí phát hành. Admin tạo khoản cấp, chủ thẻ nhận bằng PIN và chữ ký ECC. Mỗi quyết định RELEASE/ROLLBACK mới sử dụng 1 lượt; retry đúng cùng quyết định không trừ thêm. Ký hủy duyệt, đọc/sửa hồ sơ, đổi PIN, archive và cài APK không tốn lượt. Duyệt hai người sử dụng 1 lượt trên thẻ của mỗi người.

App thêm các màn hình sau, cùng các màn hình nền tảng tại mục 4:

| Màn hình | Nội dung và hành động | Quyền |
| --- | --- | --- |
| Hồ sơ người duyệt | Mã nhân viên/CardId chỉ đọc; sửa họ tên/đơn vị/chức vụ/email, chọn/chụp ảnh, xem preview/kích thước, lưu thẻ và sync | Chủ thẻ sau PIN; Admin tổ chức hồ sơ ban đầu |
| Hạn mức của tôi | Số dư đã đối soát, số dư vừa đọc thẻ, thời điểm sync, grant chờ nhận, giao dịch chờ đối soát | Chủ thẻ |
| Nhận hạn mức | grantId, số lượt, Admin cấp, lý do, CardId đích, hạn nhận; xác nhận nội dung rồi nhập PIN/ký ECC | Đúng chủ thẻ |
| Lịch sử hạn mức | Cấp/sử dụng, trước/sau, người thực hiện, project/request/revision, counter/keyVersion, chữ ký và tình trạng đối soát | Owner; Admin toàn thẻ; Auditor chỉ lần dùng thuộc project |
| Cấp hạn mức | Chọn owner/CardId, số nguyên dương, lý do, hạn nhận; trạng thái chờ/đã nhận/hủy/hết hạn | Admin |
| So sánh APK | Bản đang cài và bản đề nghị, version/hash/certificate, quyền Android thêm/bớt, cảnh báo policy | Thành viên project |
| Kiểm chứng | Từng kết quả chữ ký, hash file, ràng buộc descriptor, quorum và quyền cài hiện tại | Thành viên project |
| Duyệt nhiều người | Danh sách người được giao, 0/2–2/2, ai ký/đang chờ, hạn quyết định; chỉ ký phần của mình | Thành viên xem; Approver được giao ký |
| Khóa dự án | Banner toàn bộ màn hình project, lý do/thời điểm/người khóa; Admin khóa/mở có xác nhận | Thành viên xem; Admin thao tác |

Số dư hết không chặn nút hủy duyệt/đổi PIN. UI chỉ báo nhận thành công khi card receipt đã được backend xác minh; nếu thẻ đã cộng nhưng backend mất phản hồi, hiển thị chờ đối soát. Không tự giảm/tăng số dư bằng tính toán cục bộ rồi coi là dữ liệu chính thức.

## 13 Hợp đồng API mở rộng cho app và bridge

**Các API trong mục này đều là đề xuất cần triển khai.** Backend và bridge phải phát hành schema/OpenAPI mới trước tích hợp thật; không thay file OpenAPI hiện tại để giả các endpoint đã có. Mutation mới có `Idempotency-Key`; counter/balance/amount là chuỗi số nguyên thập phân không dấu, backend kiểm tra giới hạn và tràn số. Timestamp dùng epoch giây như nền tảng hiện có.

### Backend cổng 8000

| Method và API đề xuất | Dữ liệu chính | Quyền/người gọi |
| --- | --- | --- |
| `GET /projects/{project_id}/members` | Thành viên active/role tối thiểu để chọn một/hai approver | Thành viên project/Admin |
| `GET /me/quota` | CardId, balance, as_of, pending_transactions, sync_status | Owner |
| `GET /cards/{card_id}/quota` | Số dư đã đối soát và trạng thái sync | Owner/Admin |
| `POST /cards/{card_id}/quota-grants` | `{amount,reason,claim_expires_at}` → grantId PENDING_ACCEPTANCE | Admin |
| `GET /cards/{card_id}/quota-grants` | Lọc status/cursor/limit, khoản cấp và CardId đích | Owner/Admin |
| `POST /quota-grants/{grant_id}/cancel` | `{expected_version,reason}`; chỉ khoản chưa bắt đầu nhận | Admin |
| `GET /me/quota-transactions` | Toàn bộ giao dịch của owner, lọc/phân trang | Owner |
| `GET /cards/{card_id}/quota-transactions` | Ledger, trước/sau, actor, counter, chữ ký | Owner/Admin |
| `GET /projects/{project_id}/quota-transactions` | Chỉ lần sử dụng trong project, không tổng số dư cá nhân | Thành viên project/Admin |
| `POST /quota-grants/{grant_id}/claim-challenges` | `{card_id,key_version,card_nonce,quota_state_hash}` → operationId, ticket/descriptor ký bởi backend | Bridge dưới token owner và phiên thẻ được chứng thực |
| `POST /quota-claim-challenges/{operation_id}/complete` | Receipt canonical gồm state trước/sau, counter, signature_hex | Bridge, đúng owner/thẻ; retry idempotent |
| `GET /quota-claim-challenges/{operation_id}` | Trạng thái/payload hash để khôi phục; không thay operationId khi timeout | Owner qua bridge |
| `GET /release-requests/{request_id}/comparison` | Bản nền/bản mới, permission delta, policy/revision, comparison_version | Thành viên project/Admin |
| `GET /release-requests/{request_id}/verification` | Từng kết quả kiểm chứng, checked_at, can_deploy/reasons | Thành viên project/Admin |
| `POST /release-requests/{request_id}/verification-tests` | Raw APK bản sao, tối đa 100 MiB; chỉ lab bật, không sửa artifact/quyền cài | Thành viên project/Admin trong lab |
| `GET /projects/{project_id}/approval-policy` | required_approvals theo environment, policy_version | Thành viên project/Admin |
| `PUT /projects/{project_id}/approval-policy` | `{expected_version,environments:[{environment_id,required_approvals}]}` | Admin |
| `GET /projects/{project_id}/release-control` | frozen/version/reason/changed_by/changed_at | Thành viên project/Admin |
| `POST /projects/{project_id}/freeze` | `{expected_version,reason}` | Admin |
| `POST /projects/{project_id}/unfreeze` | `{expected_version,reason}` | Admin |
| `GET /release-requests/{request_id}/approval-group` | GroupId, required_count, signed_count, members, effective/reasons | Thành viên project/Admin |

`GET /me/profile` và sync mở rộng `job_title`, photo metadata/hash, profile_version, synced_at; endpoint lấy ảnh backend phải có auth/owner/Admin, không public URL. Create/update release/rollback dùng `approver_ids` trong phiên bản hợp đồng mới. Body tạo challenge thêm `comparison_version` và `comparison_ack=true`; backend kiểm tra bản so sánh còn hiện hành và ghi nhận người xác nhận đã xem. Descriptor bổ sung groupId/policyHash/comparison_version; prepare mới dùng `{approval_group_id,runner_id}`. API cũ dùng `approver_id`/`approval_id` không được trở thành đường vượt chính sách hai người.

### Bridge cổng 8765

Các endpoint mới vẫn cần login token owner và `X-Bridge-Token`. Owner phải đang giữ reader; Admin không dùng phiên thẻ active của người khác để nhận hộ. Các thao tác ảnh/quota đều điều phối APDU ở bridge, không ở Activity/Fragment.

| Method và API đề xuất | Dữ liệu chính | Hành vi |
| --- | --- | --- |
| `GET /capabilities` | profile_schema, photo_max_bytes, photo_chunk_bytes, quota_supported, receipt_schema | Đọc khả năng thực tế, chỉ cho bật tính năng được hỗ trợ |
| `GET /quota` | Balance/stateHash/counter đọc từ thẻ, đối chiếu backend, sync_status | Sau xác thực owner; không sửa số dư |
| `POST /quota/claim` | `{grant_id,pin}` | Bridge xin challenge/ticket mới, card nhận hạn mức và ký, nộp receipt; trả operationId/backend_accepted |
| `POST /quota/reconcile` | `{operation_id}` | Đọc/nộp lại receipt đã có, không phát sinh khoản cấp hoặc trừ lượt mới |
| `GET /profile/photo` | Ảnh thẻ sau PIN, không cache public | Bridge đọc và kiểm tra đủ các khối |
| `POST /profile/photo-uploads` | `{mime_type,size_bytes,sha256,expected_profile_version}` | Bắt đầu upload sau PIN, trả uploadId và chunk size hỗ trợ |
| `PUT /profile/photo-uploads/{upload_id}/chunks/{index}` | Raw bytes của một khối | Cùng khối/hash retry được, sai dữ liệu cùng index báo conflict |
| `POST /profile/photo-uploads/{upload_id}/commit` | `{expected_profile_version}` | Xác minh size/hash/ảnh; kích hoạt nguyên tử, trả photo hash/version |
| `DELETE /profile/photo-uploads/{upload_id}` | Không body | Hủy vùng upload tạm, giữ ảnh cũ |

POST `/profile` bản mới thêm `job_title` và `expected_profile_version`, giữ employee_code bất biến. `/profile/sync` đọc cả hồ sơ/ảnh đã commit trên thẻ và đồng bộ mã hóa lên backend. Chốt TTL, thứ tự khối, cơ chế dọn upload và mã lỗi trong OpenAPI mới; không mặc định toàn bộ ảnh có thể nhét vào một APDU.

POST `/decisions/sign` tiếp tục nhận `{challenge_id,pin}` ở mức giao diện; phiên bản bridge/applet mới tự kiểm tra hạn mức, giảm 1 cùng receipt/counter cho RELEASE/ROLLBACK. Trả thêm quota_transaction_id, balance_after, sync_status và approval_group progress; frontend không tự gọi API trừ lượt riêng. `/decisions/complete` nộp lại receipt phải giữ nguyên giao dịch hạn mức đã ghi.

Receipt mới cần domain phân biệt nhận hạn mức và quyết định duyệt, ràng buộc operationId, số dư trước/sau, counter và chữ ký. Đây là thay đổi định dạng thẻ phải được nhóm applet/bridge/backend công bố; receipt V2 hiện tại chưa có dữ liệu hạn mức.

Mã lỗi mới đề xuất: `QUOTA_INSUFFICIENT`, `QUOTA_RECONCILIATION_REQUIRED`, `GRANT_EXPIRED`, `GRANT_CANCELLED`, `GRANT_ALREADY_ACCEPTED`, `QUORUM_NOT_MET`, `APPROVAL_GROUP_INVALID`, `PROJECT_FROZEN`, `COMPARISON_STALE`, `PHOTO_TOO_LARGE`, `CARD_UPGRADE_REQUIRED`. Chốt enum và HTTP status trong OpenAPI mới; app hiển thị nhận thêm lượt/đối soát/tải lại/nâng cấp phù hợp, không retry PIN/ký tự động. Retry cùng idempotency key đã thành công phải nhận kết quả gốc, không tạo lần cộng/trừ mới.

## 14 Quy trình nhận hạn mức và ký có đối soát

### Nhận hạn mức

1. Admin tạo grant gắn owner/CardId, số lượt, lý do và hạn nhận trên web hoặc app. Chỉ tạo trạng thái `PENDING_ACCEPTANCE`, chưa tăng số dư.
2. App owner nhận **grantId**, đăng nhập bằng phiên của mình, đọc lại grant và nối đúng thẻ. Chủ thẻ kiểm tra số lượt/Admin/lý do rồi nhập PIN; PIN chỉ gửi bridge, không backend.
3. Bridge lấy nonce/trạng thái thẻ, backend kiểm tra danh tính/PIN/key/role và grant, giữ quyền nhận bằng một operationId. Backend phát ticket ký, ràng buộc cardId, owner, keyVersion, grantId, amount, operationId, nonce và trạng thái hạn mức trước khi nhận.
4. Applet xác minh ticket/grant trực tuyến như cơ chế V2, chống replay, cộng hạn mức, tăng counter nghiệp vụ và tạo receipt ECC trong một giao dịch nguyên tử. Khóa riêng không rời thẻ. Auth proof thông thường không tự làm tăng counter nghiệp vụ.
5. Backend xác minh chữ ký bằng public key đúng keyVersion, payload/counter và số dư trước/sau, ghi ledger rồi chuyển grant `ACCEPTED`. Chỉ lúc đó app báo nhận hoàn tất và refresh web/app.
6. Timeout sau bước thẻ: giữ operationId/receipt, chuyển `PENDING_RECONCILIATION`, dùng reconcile để nộp lại. Không tự tạo grant/operation mới, không cộng lại và không tự kết luận thất bại chỉ vì HTTP timeout.

Trạng thái grant mục tiêu: `PENDING_ACCEPTANCE → CLAIMING → ACCEPTED`; chưa bắt đầu nhận có thể `CANCELLED`/`EXPIRED`; CLAIMING không rõ kết quả chuyển `PENDING_RECONCILIATION`. Cancel/hết hạn chỉ chặn khởi tạo nhận mới, không được xóa một lần nhận có thể đã commit trên thẻ. Backend khóa grant khi nhận/hủy cạnh tranh; receipt hợp lệ của lần nhận đã được cấp quyền phải được đối soát theo operation gốc, kể cả phản hồi đến sau hạn. Không dựa vào đồng hồ Android/applet để tự quyết thời gian thực.

### Sử dụng một lượt

1. App lấy request/revision, project control, policy, comparison và group progress mới nhất. Nếu frozen/thiếu quyền/sai thẻ/hết hạn hoặc không có lượt thì không tạo quyết định mới.
2. Approver xem descriptor bất biến, baseline và quyền Android thay đổi, xác nhận đã xem rồi nhập PIN. Bridge/backend/thẻ vẫn kiểm tra lại, không tin trạng thái UI.
3. Applet kiểm tra payload/nonce/quyền và số dư; trừ 1, tạo chữ ký/receipt và tăng counter nguyên tử. Cùng quyết định retry trả receipt gốc, không tạo lần trừ mới. Nếu đổi challenge vì phiên hết hạn thì là quyết định mới; phải cho người dùng biết trước khi ký.
4. Backend tiếp nhận chữ ký, đối chiếu giao dịch và cập nhật phần duyệt của người này. Nếu cần hai người, hiển thị 1/2 và chờ người thứ hai; không báo đã đủ quyền cài.
5. Nếu thẻ đã ký nhưng backend từ chối do hết hạn/freeze/revision, vẫn ghi/đối soát sự kiện dùng lượt thực tế, không tạo approval có hiệu lực. Không hoàn lượt tự động; grant bù là nghiệp vụ mới có lý do và owner nhận.

Ledger lưu transactionId/type, cardId/owner, Admin cấp, project/request/revision/decision, grantId/operationId, delta và balance trước/sau, counter, keyVersion, descriptorHash, chữ ký, thời điểm server, trạng thái đối soát. Counter khác số dư, không reset khi archive/đổi PIN/rollover. Applet giữ số dư và receipt chưa archive; backend giữ lịch sử phân trang qua nhiều lô, không chỉ 32 dòng.

Số dư thấp không cản ký hủy duyệt hoặc đổi PIN. Operator chỉ prepare/run bằng role của mình, không dùng thêm lượt và không cần Approver nhập PIN lần nữa. Cài thất bại/hủy/hết hạn không hoàn lượt tự động. Cấp lại thẻ không tự nhân bản số dư; cần quy trình đối soát/chuyển có khóa nguồn và audit, ngoài luồng tự động đầu tiên.

## 15 So sánh APK và kiểm chứng trên app

Màn hình so sánh dùng dữ liệu backend phân tích APK thật: package/versionName/versionCode/size, SHA-256 file, certificate signer, quyền Android thêm/bớt. Gắn base_deployment_id, artifactHash, requestId/revision, policyVersion, comparison_version. Bản đầu tiên ghi chưa có bản nền; rollback so với bản đang cài. Đổi bản nền/revision/policy thì bắt tải lại, không ký theo comparison cũ. Khai báo permission không có nghĩa đã được cấp quyền runtime.

App cho mở chi tiết quyền tăng và xác nhận đã xem trước ký; xác nhận này không được bỏ qua lỗi policy bắt buộc. Không lấy permission do client tự gửi làm dữ liệu chuẩn. Màn hình ký hiển thị rõ action, hash, đích, baseline, số lượt sẽ dùng và phần duyệt của người hiện tại.

Màn hình kiểm chứng tách: chữ ký ECDSA đúng theo public key lịch sử; descriptor đúng request/revision/đích; hash file thực tế khớp; quorum đủ; approval còn hiệu lực/chưa dùng; thẻ/key/PIN/quyền còn hợp lệ; project không frozen. Có thể hiển thị **chữ ký hợp lệ, quyền cài đã hết hạn**, không gộp thành một badge xanh gây nhầm.

Backend cung cấp kết quả; runner vẫn kiểm tra lại file/bundle và backend kiểm tra tại commit. App cho copy descriptorHash, signature, counter và key fingerprint để trình bày; không private key/PIN. Demo sửa file gửi bản sao tạm tới API kiểm chứng test chỉ bật trong lab, không ghi đè APK gốc và không cấp quyền cài từ kết quả demo.

## 16 Duyệt hai người và trạng thái khóa dự án

Admin đặt required_approvals 1 hoặc 2 theo môi trường, mặc định 1. Requester chọn đủ người active có Approver, đều khác requester; nếu cần 2 thì hai tài khoản/chủ thẻ độc lập. Backend chụp danh sách/policy lúc submit. UI mở rộng `PARTIALLY_APPROVED`, tiến độ 0/2–2/2, người đã ký/đang chờ, hạn từng chữ ký và lý do group không effective.

Mỗi Approver dùng token app/challenge/PIN/thẻ của mình, ký cùng nội dung phát hành gồm requestId/revision/APK hash/đích/bản nền/policyHash. Không chia sẻ PIN/token, không tạo hai chữ ký của cùng user thành hai người. Người đã ký được hủy phần mình; một người từ chối kết thúc vòng. Hủy/hết hạn/mất quyền một phần làm cả nhóm mất quyền cài, cần revision mới và đầy đủ chữ ký mới; không trộn chữ ký revision cũ.

Khi đủ nhóm, prepare bằng approval_group_id; runner kiểm tra mọi bằng chứng, commit tiêu thụ group và toàn bộ approval trong cùng giao dịch. App không được tự ghép hai approval bất kỳ hoặc chỉ đếm số dòng để bật quyền cài. Đổi nội dung/danh sách/chính sách làm vô hiệu quyền chưa dùng; giảm ngưỡng không tự hồi sinh yêu cầu cũ.

Freeze project do Admin, bắt buộc lý do và audit. App hiển thị banner và chặn submit/resubmit, tạo/hoàn tất ký duyệt, prepare/commit mới cho cả release và rollback. Vẫn đọc, upload/lưu draft, hủy duyệt, quản lý hồ sơ/PIN và đối soát job STARTED/UNKNOWN. Hạn mức thuộc thẻ không tự bị khóa bởi project. Backend vô hiệu challenge/approval/group chưa dùng và hủy PREPARED; mở khóa cần vòng duyệt mới, không hồi sinh quyền/job cũ. Nếu commit đã hoàn thành trước khi khóa thì vẫn cho runner báo cáo kết quả; nếu khóa thắng trước commit thì chặn cài.

Không tự retry ký nếu frozen trong khi thẻ xử lý: lưu receipt/counter/giao dịch đã dùng để đối soát, refresh trạng thái và giải thích backend không cấp quyền cài. Kiểm tra này ở backend/runner, không chỉ disable nút app.

## 17 Phase bàn giao và kiểm thử mở rộng

| Phase | Nhóm app thực hiện | Phụ thuộc và nghiệm thu |
| --- | --- | --- |
| 1 Hợp đồng | DTO/module/mock cho các API mới, capability và mã lỗi | Backend/bridge/applet chốt schema; phần mới không gọi nhầm endpoint V2 |
| 2 Hồ sơ | Form chức vụ/ảnh, preview/upload khối/commit/sync, CardId/mã nhân viên chỉ đọc | Applet mới mã hóa đủ text/ảnh; đổi PIN/restart vẫn đọc được; ảnh lỗi không hỏng ảnh cũ |
| 3 Hạn mức | Admin tạo grant, owner nhận PIN/ECC, số dư/ledger/reconcile và cảnh báo hết lượt | Backend/app cùng thấy trạng thái; sai chủ/replay/timeout không cộng/trừ hai lần |
| 4 Bằng chứng | Compare permissions/hash/certificate/baseline, trang verification, demo tamper riêng lab | Kết quả APK thật, stale comparison phải tải lại; chữ ký đúng nhưng quyền hết hạn vẫn bị chặn |
| 5 Duyệt đôi và freeze | Chọn người, progress, ký phần mình, group prepare; banner và Admin control | Hai người độc lập, policy/revision được ràng buộc; freeze chặn đúng và unfreeze không phục hồi quyền cũ |
| 6 E2E | Web tạo → app nhận grant/ký → người thứ hai ký → Operator cài → lịch sử/rollback | Oracle/PCSC thật của lab, PostgreSQL, runner và Android Emulator; backup/restore đồng bộ |

Ngoài ca nền tảng mục 11, phải kiểm thử:

- Amount không nguyên/âm/0/quá giới hạn; sai owner/CardId/keyVersion; grant hủy/hết hạn; nhận đồng thời và retry mất phản hồi. CLAIMING chưa rõ kết quả không được tự chuyển thành grant mới.
- Hai lần ký đồng thời khi số dư 1; mất nguồn giữa cập nhật số dư/receipt/counter; backend từ chối sau khi thẻ ký. Số dư không âm, mỗi quyết định mới chỉ trừ một lần và có bằng chứng đối soát.
- Ký lần 33/archive/đổi PIN/rollover không reset số dư/counter; lưu đủ ảnh/hồ sơ/hạn mức sau rekey; ảnh sai hash/quá lớn/mất khối không commit.
- Xoay màn hình/app nền/đăng nhập lại không tự gửi lại PIN, tự ký mới hoặc chuyển receipt sang challenge khác. Pending operation khôi phục theo ID và quyền, không lưu PIN bền để retry.
- 2/2 đúng hai người; cùng user hai thẻ bị chặn; một chữ ký sai revision/hash/đích/policy không ghép được; thiếu/hủy/hết hạn một phần không cài được; API cũ không vượt quorum.
- Freeze giữa sign/complete/prepare/commit; job STARTED vẫn báo cáo; mở khóa không hồi sinh approval/job cũ; rollback cũng bị khóa cho tới khi Admin mở và duyệt mới.
- Owner/Admin và Auditor đúng phạm vi: người ngoài không xem hồ sơ/ảnh hoặc tổng số dư; export không lộ dự án khác. Không PIN/private key/runner credential trong APK/log.
- Restore DB/NVM cùng bộ backup; nếu lệch mốc thì chặn nghiệp vụ và đối soát, không âm thầm khôi phục lượt đã dùng. Việc restore/migration do nhóm vận hành/backend/applet thực hiện, không phải nút tự sửa số dư ở app.

Nhóm app chịu trách nhiệm giao diện và tích hợp API. Nhóm backend làm ledger/grant/quorum/freeze/parser/verification và OpenAPI; nhóm bridge/applet làm ảnh, số dư mã hóa, ticket/receipt/chống replay và giao dịch nguyên tử; runner nâng cấp để kiểm tra/tiêu thụ đủ group. V2 thiếu capability phải báo cần nâng cấp, không mô phỏng crypto hoặc số dư trong Android để coi như đã hỗ trợ.
