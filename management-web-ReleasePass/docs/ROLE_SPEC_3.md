# ReleasePass — Đặc tả quyền 3 vai trò (ROLE_SPEC_3)

**Cập nhật 22/12 — Developer ký gửi duyệt:** mọi submit/resubmit mới cần xác nhận thẻ/PIN của đúng Developer tạo yêu cầu, ràng buộc nội dung và revision. Backend kiểm tra và tiêu thụ bằng chứng một lần khi gửi. Approver ký quyết định độc lập; xác nhận Developer không tính là chữ ký Approver, không cấp quyền triển khai. Giữ nguyên thẻ và lịch sử cũ. Chi tiết: [DEVELOPER_SUBMISSION.md](DEVELOPER_SUBMISSION.md).

**Cập nhật 22/12 — chủ thẻ tự sửa hồ sơ:** Web Admin → Quản lý thẻ chỉ xem hồ sơ/ảnh, không có form sửa. Developer và Approver sửa hồ sơ/ảnh của chính mình tại Thẻ của tôi → Hồ sơ, xác nhận PIN trong bridge rồi mới ghi thẻ và đồng bộ DB. Card ID, mã nhân viên, chủ thẻ và quyền không được tự sửa. API tạo yêu cầu cập nhật mở cho chủ thẻ; giữ tương thích các yêu cầu Admin cũ, nhưng không thể hoàn tất thay chủ thẻ. Luồng ghi vẫn xác minh chữ ký, phiên bản hồ sơ, hiệu lực thẻ và counter. Quy định này thay các mô tả cũ chỉ Admin được sửa định danh/ảnh.

**Giao diện PIN 22/12:** PIN & bảo mật có ba ô Đổi PIN / Quên PIN / Mở khóa thẻ. Đổi PIN mở trang `/my-card/change-pin`; màn hình lựa chọn không nhúng form đổi PIN. Quên PIN và mở khóa giữ hai luồng riêng.

**Cổng Oracle tuần tự (cập nhật mới):** các ảnh thẻ SDK được cấp cổng từ19001 tăng dần, lưu `simulator_port` theo thẻ và `last_simulator_port` trong catalog. Bỏ qua cổng đang bận/đã cấp; không quay về đầu khi restart. Thẻ gốc PC/SC giữ9025 để tương thích. Các mô tả chọn cổng ngẫu nhiên trước đó không còn áp dụng.


**Cập nhật — thẻ cá nhân Developer:** Admin được cấp thẻ cho tài khoản active có DEVELOPER hoặc APPROVER. Mỗi tài khoản tối đa một thẻ ACTIVE, dùng chung thẻ cá nhân khi kiêm nhiệm; các tài khoản khác nhau luôn có ảnh NVM, khóa và PIN riêng. Developer được kết nối, xác thực PIN, đọc hồ sơ, đồng ý cập nhật hồ sơ, đổi PIN và lưu biên nhận của chính mình. Việc có thẻ không cấp quyền duyệt, triển khai hoặc nhận hạn mức Approver. Các kiểm tra requester/assigned Approver vẫn giữ nguyên. Quy định này thay các chỗ cũ giới hạn thao tác thẻ cá nhân chỉ cho Approver.

**Nhiều Oracle Simulator:** thẻ mới được gán cổng SDK riêng, lưu trong catalog cùng ảnh NVM; chạy VM khi chọn/kết nối. Bridge 8766 định tuyến theo phiên đăng nhập tới đúng bridge state/transport/lock của thẻ. Hai tài khoản với hai thẻ được kết nối đồng thời; hai phiên khác nhau tranh cùng một thẻ vẫn bị chặn. Thẻ ban đầu giữ đường PC/SC 9025. Không gán cổng cho tài khoản chưa được cấp thẻ. Card ID do bộ đếm PostgreSQL cấp theo serial RP-YYYYA-NNNN, tăng tuần tự, không tạo UUID mới cho thẻ; ID legacy giữ nguyên.


**Lịch sử Approver 15/12:** `/history` gom ký/hủy duyệt, triển khai/rollback và hạn mức, lọc loại/dự án/ngày và phân trang server. Chỉ đọc sự kiện phát hành thuộc dự án đang có APPROVER; giao dịch hạn mức chỉ của mình. Admin không tự có quyền lịch sử cá nhân Approver. Bỏ tab lịch sử trùng trong Hạn mức ký, giữ Biên nhận thẻ và Nhật ký yêu cầu. CSV theo cùng bộ lọc/quyền, nút bên phải tiêu đề dòng thời gian.

**Điều chỉnh kết nối 15/12:** chỉ giữ một khu vực Kết nối/Ngắt kết nối ở Thẻ của tôi. Nút Kết nối tự chọn ảnh ứng với Card ID và chủ thẻ đang đăng nhập, kiểm lại danh tính qua APDU; không hiển thị thêm khung kết nối bên dưới. Các form PIN/ký/nhận hạn mức dùng lại kết nối. Tài khoản khác không được chiếm đầu đọc đang bận. Admin vẫn chọn ảnh thẻ ở quy trình cấp thẻ, khác với lựa chọn đầu đọc.

**Cập nhật 15/12/2026:** F5 khôi phục phiên web bằng cookie HttpOnly/Strict do backend cấp, cùng hạn phiên hiện có; đăng xuất/hết hạn/thu hồi vẫn mất hiệu lực. Không lưu token/PIN trong localStorage hoặc URL. Reader Oracle được tự nhận, không có dropdown chọn đầu đọc. Admin vẫn chọn ảnh thẻ riêng khi cấp thẻ. Chi tiết tại `CONTRACT_DECISIONS.md` mục 15/12.

Cập nhật: 08/12/2026. Tài liệu này thay mục 2 của `WEB_ARCHITECTURE.md` (mô hình 4 role cũ) và là nguồn quyền cho backend, web, `tools/`. Chức năng/UI xem `docs/WEB_ARCHITECTURE_3_ROLES.md`.

Thứ tự ưu tiên khi mâu thuẫn: **ROLE_SPEC_3.md > WEB_ARCHITECTURE_3_ROLES.md > WEB_ARCHITECTURE.md > AGENTS.md**. Điểm nào tài liệu không quy định → ghi quyết định vào `docs/CONTRACT_DECISIONS.md` mục "3 role".

Các mục đánh dấu **[QĐ]** là quyết định thiết kế được chốt khi chưa có đặc tả gốc; muốn đổi thì sửa ở đây trước, rồi backend, rồi web.

## 1. Vai trò

| Vai trò | Lưu ở đâu | Phạm vi |
|---|---|---|
| Admin | `users.is_admin = true` | Toàn hệ thống. **Không** ngầm có role dự án |
| Developer | membership `DEVELOPER` theo dự án | Dự án được gán |
| Approver | membership `APPROVER` theo dự án | Dự án được gán. Gộp quyền ký duyệt **và** triển khai (thay Operator cũ) |

- Enum `project_role` chỉ còn `DEVELOPER`, `APPROVER`. API nhận role khác → 422 `VALIDATION_ERROR`.
- Một người có thể có cả hai role trong một dự án, khác role giữa các dự án, và có thể vừa là Admin vừa có membership (ví dụ `admin_appr`). Quyền = hợp của các nguồn, nhưng **các luật chặn ở mục 3 luôn áp dụng**.
- "Admin thuần" = `is_admin` và không có membership nào trong dự án đang xét.

## 2. Ma trận quyền

Ký hiệu: ✔ có; ✘ không (backend trả 403); "chủ" = người tạo/sở hữu đối tượng.

| # | Hành động | Admin thuần | Developer | Approver |
|---|---|---|---|---|
| 1 | Đọc dự án: APK, yêu cầu, approval, deployment, lịch sử, so sánh, kiểm chứng, CSV | ✔ mọi dự án | ✔ dự án tham gia | ✔ dự án tham gia |
| 2 | Tạo/khóa tài khoản; tạo dự án; gán/gỡ membership | ✔ | ✘ | ✘ |
| 3 | APK policy, môi trường, thiết bị, runner, binding | ✔ | ✘ (chỉ đọc danh sách đích của dự án) | ✘ (chỉ đọc) |
| 4 | Chính sách duyệt 1/2 người; khóa/mở phát hành (có lý do) | ✔ | ✘ | ✘ |
| 5 | Upload APK | ✘ | ✔ | ✘ |
| 6 | Archive/khôi phục APK | ✔ | ✔ nếu là người upload | ✘ |
| 7 | Tạo/sửa draft, gửi, rút, gửi lại release/rollback | ✘ | ✔ chủ yêu cầu, đúng trạng thái/revision | ✘ |
| 8 | Từ chối yêu cầu (có lý do) | ✘ | ✘ | ✔ được chỉ định, không phải requester |
| 9 | Ký duyệt / ký hủy approval của mình | ✘ | ✘ | ✔ được chỉ định, không phải requester, thẻ ACTIVE của chính mình |
| 10 | Prepare triển khai | ✘ | ✘ | ✔ xem mục 3.4 |
| 11 | Chạy (commit qua runner) | ✘ | ✘ | ✔ chỉ đúng người đã prepare |
| 12 | Hủy khẩn cấp approval chưa dùng (có lý do) | ✔ | ✘ | ✘ |
| 13 | Đánh dấu job UNKNOWN (STARTED/UNKNOWN) | ✔ | ✘ | ✘ (đối soát qua runner/report) |
| 14 | Cấp thẻ (enrollment), thu hồi, chính sách PIN/khóa | ✔ | ✘ | ✘ |
| 15 | Xem registry thẻ | ✔ tất cả | ✔ thẻ của mình (nếu có) | ✔ thẻ của mình |
| 16 | Sửa định danh/ảnh trên hồ sơ thẻ | Chỉ xem trên web; tương thích API yêu cầu cũ | ✔ chính mình, xác nhận PIN | ✔ chính mình, xác nhận PIN |
| 17 | Tạo/hủy khoản cấp hạn mức chưa nhận | ✔ | ✘ | ✘ |
| 18 | Ký nhận khoản cấp hạn mức | ✘ | ✘ | ✔ chủ thẻ được cấp |
| 19 | Đổi PIN, lưu biên nhận | ✘ | ✘ | ✔ chủ thẻ |
| 20 | Đọc audit toàn hệ thống | ✔ | ✘ | ✘ |
| 21 | Đổi mật khẩu đăng nhập của mình | ✔ | ✔ | ✔ |

Cột Developer/Approver đúng cho tài khoản **không** phải Admin. Admin có membership thì được thêm quyền của membership đó trong đúng dự án.

## 3. Luật chặn bắt buộc (backend kiểm, kể cả gọi HTTP trực tiếp)

1. **Không tự duyệt:** requester không được từ chối/ký approval của yêu cầu mình → 403 `SELF_APPROVAL_FORBIDDEN`, kể cả khi có cả hai role.
2. **Admin không thay Approver:** `is_admin` không mở quyền ký, nhận hạn mức, prepare, run, upload. Admin chỉ làm được các việc đó khi có membership tương ứng.
3. **Approver phải hợp lệ lúc thao tác:** active, còn membership APPROVER trong dự án, được chỉ định trên yêu cầu (`APPROVER_MISMATCH`), thẻ ACTIVE, khóa/PIN chưa hết hạn.
4. **Prepare [QĐ]:** người prepare phải là Approver của dự án, **không phải requester** của yêu cầu đó (→ 403 `SELF_DEPLOY_FORBIDDEN`), approval/group còn effective, dự án không frozen, đối soát hạn mức không treo. **Không bắt buộc** người prepare là người đã ký (để dự án 2 người duyệt vẫn có một người triển khai).
5. **Run [QĐ]:** commit cần runner token của runner bind với thiết bị **và** Bearer của đúng người đã prepare; tại thời điểm commit người đó vẫn active và còn APPROVER (→ 403 `PREPARER_MISMATCH` nếu khác người, 403 `FORBIDDEN` nếu mất role). Commit kiểm lại toàn bộ điều kiện ở mục 3.4.
6. **Không có SUCCEEDED thủ công:** chỉ runner `report` mới đặt SUCCEEDED/FAILED. Admin chỉ được chuyển STARTED → UNKNOWN.
7. **Hạn mức:** Admin tạo khoản, số dư chỉ tăng khi chủ thẻ ký nhận và backend xác minh. Không endpoint nào cho Admin nhận thay.
8. **Đọc theo phạm vi:** không phải thành viên và không phải Admin → 403 `FORBIDDEN`, không tiết lộ dự án/đối tượng có tồn tại hay không.
9. **Không tự khóa:** Admin không được vô hiệu hóa chính mình; vô hiệu hóa user thì thu hồi mọi phiên.
10. Ẩn nút ở web chỉ để trải nghiệm; mọi quyền phải được backend kiểm lại.

### 3.7. Sửa hồ sơ thẻ có đồng ý của chủ thẻ [QĐ]

Admin tạo "phiên sửa hồ sơ" gồm các trường định danh/ảnh mới → backend trả challenge có `descriptor` chứa hash nội dung mới. Chủ thẻ xác nhận bằng PIN tại frame bridge, thẻ ký descriptor; backend xác minh chữ ký rồi mới áp dụng. Mã nhân viên bất biến. Challenge gắn phiên của **chủ thẻ** khi hoàn tất (chủ thẻ phải đăng nhập), TTL 10 phút, dùng một lần.

## 4. Chuyển dữ liệu từ mô hình 4 role [QĐ]

Migration `0013_three_roles`:

1. Membership `OPERATOR` → `APPROVER` cùng dự án (bỏ qua nếu đã có APPROVER).
2. Membership `AUDITOR` → **xóa**. Ghi một audit event `membership.legacy_role_removed` cho từng dòng (user, project, role cũ).
3. Deployment đang `PREPARED` do người không còn APPROVER prepare → giữ nguyên dữ liệu, commit sẽ bị chặn theo mục 3.5 (không tự hủy).
4. Đổi enum Postgres `project_role` thành chỉ `DEVELOPER, APPROVER` (tạo type mới, chuyển cột, xóa type cũ). Downgrade chỉ khôi phục kiểu enum, không khôi phục dữ liệu đã chuyển — ghi rõ trong docstring migration.

## 5. Mã lỗi bổ sung

| Mã | HTTP | Khi nào |
|---|---|---|
| `SELF_DEPLOY_FORBIDDEN` | 403 | Requester prepare yêu cầu của chính mình |
| `PREPARER_MISMATCH` | 403 | Commit/run bởi người không phải người prepare |
| `ARTIFACT_ARCHIVED` | 409 | Dùng APK đã archive cho yêu cầu mới |
| `ARTIFACT_IN_USE` | 409 | Archive APK đang gắn yêu cầu chưa kết thúc (DRAFT…APPROVED, chưa CONSUMED) |
| `PASSWORD_INVALID` | 400 | Mật khẩu hiện tại sai khi đổi mật khẩu |
| `PROFILE_CHANGE_INVALID` | 409 | Phiên sửa hồ sơ hết hạn/đã dùng/nội dung đổi |

## 6. API mới/đổi theo 3 role

Đường dẫn dưới là hợp đồng mục tiêu. Backend làm xong thì xuất OpenAPI; web chỉ dùng sau khi có trong `contracts/backend.openapi.json`.

| API | Quyền | Ghi chú |
|---|---|---|
| `POST /auth/change-password` `{current_password, new_password}` (K) | Mọi user | Tối thiểu 10 ký tự, khác mật khẩu cũ; thu hồi các phiên khác, giữ phiên hiện tại |
| `GET /me` | Mọi user | Thêm `projects[]`: `{project_id, project_name, roles[], capabilities[]}`; `capabilities` là danh sách mã hành động ở mục 7 |
| `GET /users/{user_id}` | Admin | Thông tin + membership + có thẻ ACTIVE hay không |
| `GET /users?query=&active=&limit=&offset=` | Admin | Thêm lọc/phân trang, giữ tương thích response cũ nếu web đang dùng (bọc `{items,total}` ở `/v2/users` nếu cần) |
| `GET /projects/{id}/artifacts?include_archived=&limit=&offset=` | Thành viên/Admin | Phân trang, mặc định ẩn archived |
| `POST /artifacts/{id}/archive`, `POST /artifacts/{id}/restore` `{reason}` (K) | Admin hoặc uploader còn DEVELOPER | Không xóa file/lịch sử |
| `GET /release-requests?project_id=&status=&assigned_to_me=&mine=&q=&limit=&offset=` | Thành viên/Admin | `assigned_to_me` cho hàng chờ duyệt, `mine` cho Developer |
| `GET /deployments?project_id=&prepared_by_me=&status=&limit=&offset=` | Thành viên/Admin | Danh sách job cho màn Triển khai |
| `POST /deployments/prepare`, `/v2/deployments/prepare` | Approver (mục 3.4) | Đổi guard từ OPERATOR |
| `POST /runner/jobs/{id}/commit` | Runner + preparer Approver | Đổi guard từ OPERATOR |
| `GET /cards?owner_query=&status=` | Admin | Trả thêm `owner_username`, `owner_display_name` |
| `POST /cards/{card_id}/profile-changes` (K) | Admin | Tạo phiên sửa hồ sơ (mục 3.7) |
| `GET /profile-changes/{id}`, `POST /profile-changes/{id}/complete` (K) | Chủ thẻ (complete), Admin tạo (đọc) | Complete nhận chữ ký thẻ |
| `GET /quota-grants?status=&card_id=&limit=&offset=` | Admin | Danh sách toàn hệ thống cho màn Cấp hạn mức |
| `GET /me/quota-grants?status=` | Chủ thẻ | Khoản chờ nhận của mình |
| `GET /projects/{id}/work-summary` | Thành viên/Admin | Số liệu đúng phạm vi người gọi: yêu cầu chờ mình duyệt, yêu cầu của mình theo trạng thái, job đang chạy/UNKNOWN, cảnh báo thẻ của mình. Không có thì web dùng danh sách |

Không thêm: API mở ứng dụng trên emulator, reset PIN, backup/restore qua web, APDU monitor qua backend (APDU thuộc bridge).

## 7. Mã capability (trả trong `/me.projects[].capabilities`)

`project.read`, `artifact.upload`, `artifact.archive_own`, `request.manage_own`, `request.review`, `deployment.prepare`, `deployment.run_own`, `history.export`. Toàn hệ thống (trong `/me.system_capabilities` khi `is_admin`): `admin.users`, `admin.projects`, `admin.environments`, `admin.cards`, `admin.quota`, `admin.release_control`, `admin.audit`, `admin.emergency_revoke`, `admin.mark_unknown`.

Capability chỉ để web dựng menu/nút. Backend vẫn kiểm từng điều kiện theo đối tượng (chủ, trạng thái, revision, chỉ định).

## 8. Bridge và frame PIN cục bộ [QĐ, cần nhóm bridge xác nhận]

- Bridge chạy `http://127.0.0.1:8766`, là process cục bộ. Web chỉ **nhúng iframe** của bridge và nhận sự kiện kết quả; React không đọc PIN, token ghép nối hay APDU nhạy cảm.
- URL frame: `http://127.0.0.1:8766/frame/<flow>?op=<operation_id>&theme=releasepass`, `flow` ∈ `enroll`, `sign`, `revoke-approval`, `claim-quota`, `change-pin`, `profile-consent`, `connect`. `operation_id` là ID backend đã cấp (challenge/grant/enrollment/profile-change); không bao giờ đưa token, PIN hay dữ liệu hồ sơ lên URL.
- Sự kiện `window.postMessage` từ frame về trang cha: `{type: "releasepass.bridge", version: 1, flow, operation_id, status: "ready"|"card_connected"|"completed"|"cancelled"|"failed"|"unknown", card_id?, owner_user_id?, error_code?}`. Trang cha **phải** kiểm `event.origin === "http://127.0.0.1:8766"` và bỏ qua mọi message khác.
- Sau `completed`/`unknown`, web **đọc lại trạng thái từ backend** mới hiển thị kết quả; không tin trạng thái trong message.
- Dev/test khi chưa có bridge thật: web dùng frame giả trong mock MSW (`/mock-bridge/frame/...`, cùng giao thức message), còn backend dùng `tools/card_sim` hoàn tất thao tác qua HTTP.

## 9. Seed dev mới

Mật khẩu chung `DEV_SEED_PASSWORD`. Dự án `P1-Demo`, `P2-Other` (mỗi dự án: môi trường `staging`, thiết bị `emulator-5554`, một runner).

| Tài khoản | Admin | P1 | P2 | Dùng để kiểm |
|---|---|---|---|---|
| `admin` | ✔ | — | — | Admin thuần |
| `dev1` | | DEVELOPER | | Developer |
| `appr1`, `appr2` | | APPROVER | | Duyệt 1/2 người, triển khai |
| `dev_appr` | | DEVELOPER + APPROVER | | Kiêm nhiệm: chặn tự duyệt/tự triển khai |
| `multi1` | | DEVELOPER | APPROVER | Role khác nhau theo dự án |
| `admin_appr` | ✔ | APPROVER | | Admin có membership |

Bỏ `op1`, `aud1`. Web mock dùng đúng danh sách này.

## 10. Nghiệm thu quyền

Ánh xạ mục 6 của `WEB_ARCHITECTURE_3_ROLES.md`:

1. Admin tạo P1/P2, gán `multi1` Developer ở P1, Approver ở P2 → `/me` trả đúng capability từng dự án.
2. `dev1` gọi trực tiếp sign/prepare/run/claim/admin → 403.
3. `appr1` gọi upload/tạo yêu cầu/admin → 403; ký và prepare/run → được.
4. `dev_appr` tạo yêu cầu rồi tự ký → `SELF_APPROVAL_FORBIDDEN`; tự prepare → `SELF_DEPLOY_FORBIDDEN`. `admin` ký/prepare/upload → 403.
5. Người khác preparer commit → `PREPARER_MISMATCH`; preparer bị gỡ APPROVER rồi commit → 403.
6. Các chặn cũ (revoke, freeze, quorum, hết hạn, đổi APK, replay, phiên hết hạn, 409 revision, UNKNOWN) vẫn có test pass sau khi gộp role.

## Cập nhật trải nghiệm web và quản lý tài khoản — 14/12/2026

- Chỉ Admin có Tổng quan hệ thống. Developer đăng nhập vào Yêu cầu phát hành của dự án; Approver vào Chờ duyệt. Người có cả hai vai trò tại dự án được ưu tiên hàng chờ; vai trò còn lại vẫn hiện trong menu. Tài khoản chưa có phân công hiển thị hướng dẫn liên hệ Admin.
- Menu cá nhân chỉ giữ Thẻ của tôi và Hạn mức ký. Hồ sơ, PIN & bảo mật và Biên nhận là các tab trong Thẻ của tôi, không lặp lại ở menu chính. URL cũ `/my-receipts` chuyển về `/my-card/receipts`.
- Thông tin thẻ hiển thị hình thẻ với ảnh hồ sơ đã đồng bộ (nếu có), họ tên, mã nhân viên, đơn vị, Card ID và trạng thái thật từ backend. Đầu đọc/kết nối, hạn PIN và hạn khóa được phân tách; thông tin kỹ thuật thu gọn. Không hiển thị PIN, khóa riêng hay khóa AES.
- Admin có thể đặt lại mật khẩu của tài khoản khác bằng mật khẩu mới tối thiểu 10 ký tự và lý do. Mật khẩu mới được băm Argon2id, khác mật khẩu hiện tại; thu hồi toàn bộ phiên cũ, không tự kích hoạt tài khoản đang vô hiệu hóa. Không trả mật khẩu hoặc hash qua API. User có thể tự đổi mật khẩu sau khi đăng nhập bằng mật khẩu được cấp lại.
- Xóa tài khoản dùng lưu trữ mềm (`archived_at`): không đăng nhập/kích hoạt lại/gán vai trò mới, thu hồi phiên và các thẻ ACTIVE ở backend, giữ ID, tên đăng nhập, yêu cầu và lịch sử. Mặc định ẩn khỏi danh sách; lọc Đã xóa để xem hồ sơ lưu trữ. Không tái sử dụng tên đăng nhập. Không tự xóa ảnh NVM hay lịch sử mật mã. Việc đồng bộ trạng thái thu hồi xuống thẻ vẫn theo luồng quản lý thẻ hiện có.
- PIN quên hoặc thẻ khóa không được đặt lại qua quyền Admin web. Do khóa mã hóa gắn với PIN và applet hiện không có lệnh khôi phục PIN, thực hiện thu hồi/cấp thẻ mới để tạo PIN mới; không tuyên bố khôi phục nguyên dữ liệu thẻ cũ khi không có PIN.

API bổ sung (Admin, có Idempotency-Key):

| API | Nội dung | Kết quả |
|---|---|---|
| `POST /users/{id}/reset-password` | `new_password`, `reason` | 204, thu hồi các phiên của user |
| `POST /users/{id}/archive` | `username` xác nhận, `reason` | 204, lưu trữ tài khoản và thu hồi thẻ ở backend |
| `GET /users?archived=true` | Lọc tài khoản đã xóa | Danh sách phân trang như `/users` |

Cấm tự xóa hoặc dùng reset-password cho chính tài khoản Admin đang thao tác; tự đổi mật khẩu qua `/auth/change-password`. Audit chỉ ghi người thực hiện, tài khoản đích và lý do, không ghi mật khẩu/PIN.

## Cập nhật: khôi phục PIN và trang tài khoản — 14/12/2026

Yêu cầu mới thay thế giới hạn “không reset PIN” ở các phần cũ: Admin có thể đặt lại PIN trên **cùng thẻ có applet hỗ trợ recovery** khi quên/khóa. Hướng dẫn và điều kiện tương thích: `docs/PIN_RECOVERY.md`. Applet cũ không có capsule phục hồi nên không được giả thành hỗ trợ hoặc ghi đè ảnh NVM. PIN cũ không được trả qua API; PIN mới nhập trong frame Oracle, không gửi backend. Giữ Card ID/khóa ký/dữ liệu và ký bằng chứng hoàn tất; thu hồi phiên thẻ và lượt duyệt/challenge chưa dùng.

Giao diện bỏ chip Dịch vụ thẻ, không chạy polling quan sát ở layout. Approver không có mục Thông tin kỹ thuật. Khung Oracle căn ô chọn đầu đọc và nút kết nối cùng hàng, responsive, chiều cao theo nội dung qua postMessage đã kiểm source/origin/flow/operation.

Mỗi tài khoản có trang `/account`: tên đăng nhập, trạng thái, dự án/vai trò và lối đổi mật khẩu. Sidebar có Tài khoản cho cả Admin/Developer/Approver. Menu góc phải chỉ giữ tên và Đăng xuất, bỏ hai mục trùng Thông tin tài khoản/Đổi mật khẩu.

Tải dữ liệu: chia mã theo trang, giữ layout khi tải mô-đun; dữ liệu đọc thường lưu bộ nhớ 30 giây, kiểm quyền/thẻ/decision vẫn đọc mới. Đang cập nhật dữ liệu không chèn banner làm nội dung nhảy. Tìm người dùng đợi 250ms ngừng gõ mới truy vấn. Không lưu cache/token/PIN vào localStorage.


## Khôi phục PIN do chủ thẻ hoàn tất — 21/12/2026

**Backend/applet:** thẻ mới dùng CAP owner-recovery (key model4, recovery mode2). S riêng từng thẻ mã hóa ở backend, RSA-OAEP-SHA256 vận chuyển tới thẻ với public key có chứng thực ECDSA; HKDF tạo R bọc K. KEK vẫn chỉ PIN+salt/PBKDF2, giữ K và ciphertext khi reset. Cập nhật nguyên tử PIN/envelope/counter và hai pha S hiện tại/đang chuyển. Một yêu cầu mở/thẻ, Admin không tự duyệt và không thực thi bước đặt PIN mới; chủ thẻ là người thực hiện. Giữ API legacy tách biệt và chặn Admin reset trực tiếp trên thẻ custody mới. Thẻ cũ không thay đổi CAP/NVM/khóa/PIN.

**Web:** Thẻ của tôi → PIN & bảo mật → Quên PIN / Mở khóa thẻ. Admin vào Quản lý thẻ → Khôi phục PIN chỉ có Duyệt/Từ chối/Gia hạn. PIN mới nhập hai lần trong frame cục bộ của chủ thẻ; không có PIN tạm. Thông báo dẫn tới đúng mục; danh sách 10 mục/trang. Nhãn hiệu lực thẻ tách trạng thái kết nối Oracle.

Chi tiết, API và hướng dẫn: [OWNER_PIN_RECOVERY.md](OWNER_PIN_RECOVERY.md).
