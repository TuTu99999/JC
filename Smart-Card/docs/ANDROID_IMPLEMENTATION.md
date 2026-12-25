> Cập nhật giao diện theo vai trò: menu, công cụ, phần dịch vụ kết nối và hướng dẫn ViewPager lấy quyền từ dự án đang chọn qua RoleUiPolicy. Nhiều role được hợp lại; Admin không mặc nhiên là Developer/Approver/Operator. Hướng dẫn có trang riêng cho quản trị, thẻ/hạn mức và tra cứu; giữ bản tổng quan khi chưa đăng nhập. Không thay thế kiểm tra quyền của repository/backend.

> Cập nhật 03/12/2026: Android đã nối JC Oracle V3 theo JC `f2dafa8` và backend tích hợp `bb107945`. Backend mặc định 8001, Bridge 8766. Luồng Thẻ đã có đọc/ghi hồ sơ và ảnh, quota claim/reconcile, archive/ACK, enrollment và thu hồi; ký kiểm tra descriptor TLV V3. Xem [BRIDGE_INTEGRATION.md](BRIDGE_INTEGRATION.md) cho trạng thái hiện tại. Các mục giai đoạn bên dưới mô tả lịch sử trước bản tích hợp; các ghi chú “chưa có Bridge/schema” đã được thay thế bởi bản cập nhật này. Chưa nghiệm thu PC/SC/ADB thật, không chạy UI test.

# Android — MVVM + Repository

## Phạm vi hiện tại

Đã triển khai nền tảng và luồng tài khoản/dự án (giai đoạn 0–1), kho APK và yêu cầu phát hành (giai đoạn 2), so sánh/kiểm chứng và client ký qua Card Bridge (giai đoạn 3), hạn mức/sổ giao dịch và cấp/hủy khoản cấp qua backend (giai đoạn 4), triển khai/lịch sử/rollback (giai đoạn 5), quản trị/hồ sơ/ảnh/biên nhận/khôi phục bền (giai đoạn 6), và bổ sung các khả năng backend còn thiếu (giai đoạn 7). Giữ Android Views/XML, một `MainActivity`, các Fragment và Navigation Component. Sau giai đoạn 7 đã thống nhất một bộ layout và luồng MVVM chung cho Live/Preview; hai flavor chỉ thay nguồn dữ liệu.

| Biến thể | Nội dung | Application ID |
| --- | --- | --- |
| `liveDebug` | Đăng nhập, dự án, kho/upload APK, vòng đời yêu cầu, so sánh, kiểm chứng, client Card Bridge, hạn mức, khoản cấp, triển khai, lịch sử, rollback, quản trị, hồ sơ/ảnh/biên nhận và khôi phục bền | `com.example.smartcard` |
| `previewDebug` | Cùng layout/Fragment/ViewModel với Live; dữ liệu mẫu offline, thao tác nghiệp vụ chỉ đọc | `com.example.smartcard.preview` |
| `liveRelease` | Cấu hình chỉ cho phép HTTPS; cần đặt địa chỉ backend triển khai | `com.example.smartcard` |

Không tạo `previewRelease`. Hai bản Debug có thể cài cùng lúc. Chọn biến thể trong **Build Variants** trước khi Run. Bản Live khởi đầu ở đăng nhập; Preview tạo phiên/dự án mẫu ở tầng dữ liệu rồi mở workspace chung.

Live đã mở tab Yêu cầu và lối vào Kho APK từ Tổng quan/Thêm. Live đã mở so sánh/nhóm duyệt/kiểm chứng từ chi tiết yêu cầu và tab Thẻ cho Approver. Client Bridge đã có kết nối, xác thực PIN và gửi quyết định; chưa xác nhận tương thích với một Bridge/Oracle thật. Live có số dư, lịch sử và khoản cấp cho chủ thẻ; Admin có thể tạo/hủy khoản cấp. Live đã mở tab Lịch sử, danh sách/chi tiết triển khai, chuẩn bị job, client Bridge run và tạo bản nháp rollback v2. Live đã nối quản trị, hồ sơ/ảnh trên backend, biên nhận lưu trữ và client đổi PIN. Giai đoạn 7 bổ sung công cụ runner, CSV/tải APK, sự cố, thông báo thẻ và các luồng backend xuất ticket/challenge, nhập bằng chứng đã ký để cấp thẻ, nhận lượt, hoàn tất quyết định, PIN, thu hồi, archive và đối soát. Tự động hóa APDU/ghi hồ sơ, ảnh hoặc ACK trên thẻ vẫn chờ Bridge thực. Xem [bảng đủ 101 endpoint](BACKEND_API_COVERAGE.md). Tổng quan/Thêm hiển thị tài khoản, dự án đã chọn và lối vào tính năng đã tích hợp.

## Cấu trúc và chiều dữ liệu

```text
Fragment (render, nhận thao tác)
    ↓
LoginViewModel / WorkspaceViewModel / ReleaseFeatureViewModel / ApprovalViewModel / QuotaViewModel / DeploymentViewModel / AccountFeatureViewModel / BackendToolsViewModel (StateFlow<UiState>)
    ↓
AuthRepository / ProjectRepository / InventoryRepository / ReleaseRepository / ApprovalRepository / CardBridgeRepository / QuotaRepository / DeploymentRepository / DeploymentRunner / PersonalRepository / AdministrationRepository / BackendToolsRepository
    ↓
Các implementation trong data/repository và data/remote/bridge
    ↓
AccountApi / HttpReleaseApi / HttpApprovalApi / HttpCardBridgeRepository / HttpQuotaApi / HttpDeploymentApi / AccountFeatureApi → BackendClient + NetworkRecovery → HttpTransport
    ↓
Backend ReleasePass hoặc Card Bridge trong Live; fixture offline trong Preview
```

- `domain/model`: tài khoản, membership, vai trò dự án, dự án, phiên không chứa token, kết quả và lỗi.
- `domain/repository`: hợp đồng truy cập dữ liệu cho ViewModel.
- `data/remote/backend`: DTO, JSON và bốn endpoint tài khoản/dự án. DTO được ánh xạ sang model domain trước khi tới UI.
- `data/repository`: kết hợp API, phiên và dữ liệu dự án. Fragment không gọi HTTP trực tiếp.
- `data/local/BackendSettings`: chỉ lưu địa chỉ backend.
- `core/session/SessionStore`: giữ token trong bộ nhớ tiến trình và thời hạn phiên.
- `core/network`: kiểm tra URL, timeout, Bearer token, correlation ID và đọc phản hồi HTTP có giới hạn kích thước.
- `core/permissions/RoutePermissions`: điều kiện mở màn theo tài khoản/dự án. Backend vẫn quyết định quyền của từng request.
- `core/AppContainer`: tạo dependency và ViewModel factory; chưa dùng framework DI.
- `ui/auth`, `ui/workspace`, `ui/home`: render StateFlow theo vòng đời view, danh sách dự án dùng `ListAdapter`/`DiffUtil`.

`AppScreens` là registry layout/tiêu đề dùng chung. `ReleasePassFragment`, các Controller và ViewModel bind giống nhau ở cả hai flavor. `src/live/.../VariantDataSource` cấp HTTP thật; `src/preview/.../VariantDataSource` cấp transport đọc fixture offline, không fallback network. `DesignPreview`, `PreviewLists` và controller prototype đã được gỡ. Các màn còn chưa tích hợp hiển thị trạng thái chưa khả dụng trong Live nếu được khởi tạo trực tiếp; host đồng thời đưa điều hướng về màn Live hợp lệ.

## Hợp đồng API đã tích hợp

Đối chiếu với `backend/app/routers/accounts.py` và `backend/app/schemas/accounts.py` của dự án `management-web-ReleasePass`.

| API | Sử dụng |
| --- | --- |
| `POST /auth/login` | Gửi `username`, `password`; nhận `token`, `expires_at` theo epoch giây |
| `GET /me` | Nạp tài khoản, `active`, `is_admin`, `memberships`; chỉ công bố phiên sau khi API này thành công |
| `GET /projects` | Tải danh sách; chỉ cho chọn dự án tài khoản được đọc |
| `POST /auth/logout` | Thu hồi phiên trên máy chủ; phiên trên thiết bị được xóa ngay khi đăng xuất |

Các request được bảo vệ gửi `Authorization: Bearer …`. Mỗi request có `X-Correlation-ID`. Lỗi được đọc từ envelope `error`, gồm `code`, `field_errors`, correlation ID và `Retry-After` khi có. UI có loading, empty, error, retry và field validation; lỗi giới hạn đăng nhập/bảo trì có đếm ngược trước khi thử lại. Không tự gửi lại mật khẩu.

## Giai đoạn 2: kho APK và yêu cầu phát hành

| Luồng | Đã tích hợp trên Live |
| --- | --- |
| Kho APK | Danh sách theo dự án, tìm theo package/version/hash, xem metadata và chứng thư/quyền từ backend |
| Upload | Chọn tệp bằng SAF, sao chép có giới hạn vào cache riêng, tính SHA-256, gửi binary và đối chiếu hash/size phản hồi |
| Yêu cầu | Danh sách, tìm kiếm, lọc tất cả/của tôi/chờ tôi duyệt, mở chi tiết bằng ID thật |
| Bản nháp | Chọn APK, môi trường, thiết bị theo môi trường và 1–2 người duyệt; tạo/sửa bản nháp của mình bằng API v2 |
| Vòng đời | Gửi duyệt, rút, từ chối có lý do và gửi lại vòng duyệt mất hiệu lực theo quyền/trạng thái |
| Chính sách | Đọc số người duyệt theo môi trường và trạng thái freeze từ server; loại người tạo khỏi lựa chọn người duyệt |

Luồng tạo mới: **Yêu cầu → Tạo yêu cầu → Lưu bản nháp → Chi tiết → Gửi yêu cầu → Xác nhận**. Backend yêu cầu đủ APK, môi trường, thiết bị, người duyệt và lý do ngay khi lưu nháp. Form Live dùng nút Lưu bản nháp; bước gửi duyệt là thao tác riêng trên chi tiết. Đổi môi trường xóa thiết bị và người duyệt cũ. Bản nháp rollback không được sửa bằng form phát hành thông thường.

### API

- `GET /artifacts?project_id=…`, `POST /artifacts?project_id=…` với `application/octet-stream`.
- `GET /projects/{id}/environments`, `GET /environments/{id}/devices`, `GET /projects/{id}/members`.
- `GET /projects/{id}/approval-policy`, `GET /projects/{id}/release-control`.
- `GET /release-requests?project_id=…`, `GET /release-requests/{id}`.
- `POST /v2/release-requests`, `PUT /v2/release-requests/{id}` gửi `approver_ids`.
- `POST /release-requests/{id}/submit|withdraw|reject|resubmit`, gửi revision và lý do khi từ chối.

`HttpReleaseApi` đọc DTO/JSON và ánh xạ sang domain. `DefaultInventoryRepository`, `DefaultReleaseRepository` dùng `ProjectAccess` để kiểm tra phiên, dự án, quyền và loại phản hồi thuộc scope cũ trước khi trả cho ViewModel. Không đưa token vào Fragment/ViewModel. Dữ liệu danh sách được tải lại khi quay về màn; không dùng cache nghiệp vụ xuyên dự án.

Mọi mutation gửi `Idempotency-Key`. ViewModel giữ cùng key và payload cho lần thử lại khi chưa xác nhận kết quả; trong lúc đó khóa chỉnh sửa lựa chọn và cho thử lại cùng thao tác. Key và bản nháp đang nhập được giữ khi xoay Activity trong cùng tiến trình. Key chưa được lưu để khôi phục sau process death; sau đăng nhập lại cần tra danh sách để kiểm tra kết quả trước khi tạo yêu cầu mới. Không tự retry mutation trong UI.

Khi revision/trạng thái xung đột, khóa mutation cho tới khi người dùng tải lại. Backend vẫn kiểm tra revision, quyền, self approval, quorum và freeze ở thời điểm thực hiện. Freeze chặn gửi/gửi lại; lưu nháp, rút và từ chối vẫn theo quyền backend. Trạng thái được hiển thị từ phản hồi server, không tự giả định đã duyệt hoặc đã cài đặt.

### Tệp APK

Giới hạn client là **100 MiB**, bằng cấu hình backend mặc định; nếu server đặt giới hạn thấp hơn, app xử lý phản hồi 413. Không đọc toàn bộ APK vào RAM. Không giữ URI hoặc cấp quyền đọc URI dài hạn; dùng bản sao trong cache riêng, giữ qua recreate và xóa sau upload thành công, thay tệp, đổi scope hoặc ViewModel bị hủy. Cache còn sót sau process death được dọn khi khởi tạo container ở lần chạy sau.

SHA-256 và số byte phản hồi phải khớp bản đã gửi. Package/version/chứng thư/quyền do backend phân tích APK; Android chưa tự phân tích APK; giai đoạn 7 có tải về để xuất tệp sau kiểm tra hash, không cài trực tiếp. Chữ ký APK và chữ ký phê duyệt bằng thẻ là các phần riêng.

## Giai đoạn 3: bằng chứng và client ký

- **So sánh APK:** đọc baseline/proposed, SHA-256, chứng thư, version/SDK/dung lượng, quyền thêm/bớt và cảnh báo policy từ backend. Bản đầu tiên hiển thị chưa có bản nền.
- **Xác nhận đã xem:** lưu trong bộ nhớ theo login generation, project, request, revision, hash APK, baseline và `comparison_version`. Tải lại comparison bỏ xác nhận cũ; đổi revision/baseline/policy không dùng lại xác nhận. Cảnh báo bắt buộc không thể bỏ qua bằng checkbox.
- **Nhóm phê duyệt:** đọc group, policy hash, thành viên/tiến độ, phần đã ký và hiệu lực. Dùng enum backend `PENDING`/`PARTIALLY_APPROVED`; group `INVALIDATED` không được ký thêm.
- **Ký/hủy:** chỉ Approver được giao, khác requester, đúng thẻ đăng ký của mình. Tạo challenge v2 khi có group, v1 khi là vòng cũ; hủy dùng revocation challenge của phần duyệt thuộc mình. Hủy có lý do và không bị chặn chỉ vì project frozen hoặc Bridge không hỗ trợ quota.
- **Descriptor:** lấy nguyên nội dung backend, kiểm tra canonical SHA-256 cùng các ràng buộc request/revision/project/đích/APK/card/key/group/policy/comparison. Không dựng payload ký từ form, không sinh private key hoặc ký ECDSA trong APK.
- **Kiểm chứng:** hiển thị riêng bảy kết quả từ backend, thời điểm kiểm tra, `can_deploy` và evidence. Chữ ký đúng không đồng nghĩa đủ quorum, chưa sử dụng hoặc được phép triển khai. Evidence công khai có thể sao chép; không có PIN/pairing/private key trong danh sách.

### API backend bổ sung

`GET /release-requests/{id}/comparison`, `/verification`, `/approvals`, `/approval-group`; `GET /cards`; `POST /v2/release-requests/{id}/signing-challenges` (hoặc endpoint v1 cho vòng cũ); `POST /approvals/{id}/revocation-challenges`; `GET /signing-challenges/{id}`; `GET /approvals/{id}`.

Backend vẫn kiểm tra quyền, comparison, phiên tạo challenge, expiry, freeze, counter, quota receipt và chữ ký. App không gọi backend complete bằng chữ ký tự tạo; Bridge thực hiện ký/nộp.

### Client Card Bridge

Chi tiết ranh giới và cấu hình ở [BRIDGE_INTEGRATION.md](BRIDGE_INTEGRATION.md). Adapter sử dụng các endpoint/flag được ghi rõ trong `APP_ARCHITECTURE.md` do người dùng cung cấp. Mã nguồn/OpenAPI Bridge thực tế chưa có trong workspace; những phần này được kiểm thử bằng HTTP fixture, chưa chứng minh Bridge hiện hữu trả đúng các flag đó hoặc hỗ trợ quota/Oracle.

Pairing và login token gửi qua hai header riêng, chỉ tới endpoint Bridge loopback đã cấu hình. Pairing chỉ giữ trong bộ nhớ và bị xóa khi đổi dự án/phiên; không đưa vào UiState/Bundle/SharedPreferences. PIN là tham số thao tác đang chạy, xóa khỏi trường nhập sau gửi và khi view dừng. Không tự retry verify PIN hoặc ký; kiểm thử trên emulator xác nhận một lần gửi cả khi mất phản hồi. App xuống nền bỏ cờ xác thực Bridge; xoay Activity giữ ngữ cảnh nhưng xóa trường PIN.

Tạo challenge, xác nhận descriptor, gọi Bridge ký và đọc kết quả backend là các bước riêng. `backend_accepted=true` chưa đủ để báo ghi nhận: app đọc lại cùng challenge và approval/revocation phù hợp. Khi mất phản hồi hoặc Bridge báo chưa nhận, khóa ký mới và chỉ kiểm tra lại challenge cũ. `PendingDecisions` giữ ID/descriptor công khai trong phiên/tiến trình hiện tại để mở lại màn hoặc đổi dự án rồi quay lại không tạo lượt ký mới.

**Khôi phục:** giai đoạn 6 bổ sung journal metadata mã hóa qua process death/đăng nhập lại; payload/PIN/token không được lưu. Các đối tượng pending đầy đủ của giai đoạn 3 vẫn chỉ ở RAM. Backend ràng buộc challenge với phiên gốc; không gắn receipt cũ sang challenge/token mới. Trường hợp thẻ đã ký nhưng backend chưa nhận cần Bridge cung cấp receipt/đối soát. App hiện chỉ đọc lại kết quả backend, chưa đọc/chọn receipt rồi gọi `/decisions/complete` vì schema receipt Bridge chưa được công bố trong workspace. PIN hết hạn được chặn và thông báo; client đổi PIN được nối ở giai đoạn 6, vẫn cần Bridge thực để vận hành.

## Giai đoạn 4: hạn mức và khoản cấp

Hạn mức gắn với **thẻ/chủ thẻ**, dùng giữa các dự án; không phụ thuộc vai trò Approver của dự án đang chọn hoặc project freeze. Chủ thẻ mở **Hạn mức của tôi** từ Tổng quan/Thêm; Admin có thêm **Quản lý khoản cấp**. Màn chọn dự án cũng có các lối vào này khi tài khoản chưa có dự án. `AccountAccess` kiểm tra `AccountScope(generation, accountId)` và quyền Admin trước/sau request, độc lập với `ProjectAccess`.

- **Chủ thẻ:** chọn thẻ của mình, đọc số dư/thời điểm đồng bộ/giao dịch chờ; xem khoản cấp và chi tiết. Lịch sử riêng hỗ trợ tất cả thẻ của mình hoặc một thẻ, loại/trạng thái, khoảng thời gian và cursor 50 hàng mỗi trang. Không lấy số dư riêng từ ledger công khai của dự án.
- **Admin:** chọn thẻ và chủ thẻ từ registry, xem số dư/ledger, tạo khoản cấp với số lượt, lý do và hạn nhận. Tạo thành công chỉ tạo `PENDING_ACCEPTANCE`; Android không tăng số dư. Hủy yêu cầu lý do và `expected_version`, chỉ khi còn chờ nhận, chưa hết hạn và chưa có operation. `CLAIMING`/`PENDING_RECONCILIATION` không được hủy bằng nút này.
- **Số lớn:** amount/balance/counter giữ dưới dạng chuỗi uint64, giới hạn `18446744073709551615`. Không dùng `Long`, `Double` hoặc định dạng làm mất độ chính xác cho số lượt. Tạo khoản cấp yêu cầu số nguyên dương, không có số 0 đầu.
- **Thử lại:** `QuotaOperations` giữ một mutation chưa rõ kết quả cho mỗi phiên, độc lập với màn và dự án. Bản gốc gồm payload, key, thẻ và version được giữ qua recreate/điều hướng. Khi mất phản hồi, khóa cấp/hủy mới và yêu cầu xác nhận thử lại chính thao tác cũ; không tự gửi lại. Replay giữ nguyên hạn nhận gốc ngay cả khi đã qua hạn trong lúc mất kết nối; backend quyết định replay. HTTP 409 yêu cầu tải lại; 401 xóa phiên/dữ liệu riêng. Payload retry vẫn ở RAM; giai đoạn 6 giữ bền metadata/key để chặn thao tác mới trùng và mở lại danh sách kiểm tra sau đăng nhập. Không tự khôi phục payload hoặc gửi lại khi tiến trình đã bị hủy.
- **Đối soát:** chỉ đọc cờ toàn hệ thống cho Admin, chặn tạo khi restore cần đối soát hoặc số dư chưa `SYNCED`. Không thêm nút xác nhận đối soát tự động.
- **Nhận lên thẻ:** chi tiết chủ thẻ có trạng thái nhận chưa khả dụng; không hỏi PIN, không gọi thẳng backend claim/complete và không giả lập receipt. Cần hợp đồng ticket/receipt và thao tác Oracle/appet thực từ Bridge; xem `BRIDGE_INTEGRATION.md`.

### API backend hạn mức

Đối chiếu `backend/app/routers/quota.py`, `schemas/quota.py`, `services/quota.py` và `services/cards.py`:

| API | Sử dụng |
| --- | --- |
| `GET /cards`, `GET /users` (Admin) | Registry thẻ và tên chủ thẻ |
| `GET /cards/{id}/quota` | Số dư, thời điểm và trạng thái đồng bộ |
| `GET /cards/{id}/quota-grants` | Lọc trạng thái, cursor/limit; chi tiết tìm theo ID qua các trang vì backend chưa có GET một grant |
| `GET /me/quota-transactions` | Ledger riêng của tài khoản; filter `card_id`, `type`, `status`, `from`, `to` |
| `GET /cards/{id}/quota-transactions` | Ledger theo thẻ dành cho Admin |
| `GET /quota-reconciliation` | Cờ restore/reconciliation toàn hệ thống dành cho Admin |
| `POST /cards/{id}/quota-grants` | Admin tạo, `amount` là chuỗi, có `Idempotency-Key` |
| `POST /quota-grants/{id}/cancel` | Admin hủy với version/lý do và `Idempotency-Key` |

Không dùng GET danh sách với giả định chỉ có một trang. Cursor lặp bị báo lỗi; hàng cũ được giữ và không append trùng. Màn danh sách dùng RecyclerView với header có thể cuộn để dành diện tích trên màn hình nhỏ.

## Giai đoạn 5: triển khai, lịch sử và rollback

Các route có sẵn trong Nav Graph `history`, `deployments`, `prepare`, `deployment_detail`, `rollback` dùng `DeploymentViewModel`, `DefaultDeploymentRepository` và client `HttpDeploymentRunner`. Không thêm Activity hoặc destination mới. Preview vẫn giữ layout/tương tác mẫu; Live bind dữ liệu HTTP riêng. Tab Lịch sử được mở cho tài khoản có quyền đọc dự án; Tổng quan/Thêm có lối vào triển khai và lịch sử.

### Triển khai

1. Operator mở **Chuẩn bị triển khai** từ chi tiết yêu cầu hoặc nhóm duyệt/kiểm chứng. App đọc lại comparison, nhóm duyệt/phê duyệt, verification, release control và registry thiết bị.
2. Runner lấy từ `runner_id` đã gắn với thiết bị. `GET /runners` dành Admin nên Android không dùng endpoint đó để đoán runner cho Operator. Chưa gắn runner thì không thể chuẩn bị.
3. Người dùng xác nhận APK/thiết bị. Có nhóm duyệt thì dùng **v2 prepare với approval_group_id**, không ghép các approval riêng hoặc vượt quorum bằng v1. Legacy v1 chỉ áp dụng khi yêu cầu thực sự không có group policy và có đúng một approval còn hiệu lực.
4. API prepare chỉ tạo job `PREPARED`. App mở chi tiết, chưa gửi lệnh chạy hoặc báo đã cài.
5. Đúng Operator đã prepare nhập địa chỉ Bridge và pairing để chạy. App gửi đúng một `POST /deployments/{id}/run` tới Bridge. Không cần PIN của Approver, không có runner token hoặc ADB trong APK. HTTP thành công chỉ là phản hồi lệnh; trạng thái cài đặt luôn đọc lại backend.
6. Chi tiết thể hiện đủ `PREPARED`, `STARTED`, `SUCCEEDED`, `FAILED`, `UNKNOWN`, `CANCELLED`, hash/version quan sát và thời điểm. Poll GET khi màn đang hiển thị và job đang chạy/chờ kết quả, dừng khi màn dừng hoặc có trạng thái cuối. `UNKNOWN` cho kiểm tra cùng job, không gửi lại run/cài lại hoặc tự kết luận thành công. Đối soát thực tế thuộc runner; workspace chưa có API Bridge reconcile đã xác nhận.

`DeploymentOperations` giữ mutation prepare/rollback cùng payload/Idempotency-Key khi mất phản hồi; thử lại cần xác nhận. Giữ qua recreate/điều hướng/đổi dự án trong cùng phiên, nhưng phải quay lại đúng scope để thử lại. Một journal riêng ghi job đã gửi run trước khi gọi Bridge, chặn gửi lần hai khi chưa rõ kết quả kể cả backend vẫn trả PREPARED. Nếu Bridge từ chối pairing/PIN rõ ràng thì có thể sửa và xác nhận lại. Giai đoạn 6 giữ journal bền khi lỗi Bridge chung chưa chứng minh thao tác chưa chạy, kể cả 401/403/422; 401 từ Bridge không tự xóa phiên backend. Chỉ đọc lại kết quả. 409 chặn mutation tới khi tải lại; phiên cũ/phản hồi sai dự án bị loại. Freeze chặn prepare/run mới nhưng không chặn đọc/kiểm tra kết quả job đang chạy.

### Lịch sử

`GET /projects/{id}/history` trả yêu cầu, phê duyệt, hủy duyệt và triển khai. Android ghép thành danh sách RecyclerView theo thời điểm; tìm mã/app/version/nội dung, lọc thiết bị/loại sự kiện/trạng thái và mở chi tiết đúng ID. Danh sách triển khai chỉ hiển thị job. API lịch sử hiện chưa phân trang; app không giả lập cursor. Header có thể cuộn lên trên màn hình nhỏ.

`GET /devices/{id}/deployments` cung cấp **current_deployment_id** làm nguồn xác định bản hiện hành; không suy ra bằng thứ tự danh sách hoặc version code lớn nhất. Các bản ghi được kiểm tra request/device/project; Auditor chỉ đọc. Dữ liệu trạng thái mới hơn từ endpoint thiết bị được ưu tiên so với bản snapshot lịch sử.

### Rollback

Developer chọn một deployment `SUCCEEDED` cũ trên cùng thiết bị và khác current pointer backend. App hiển thị phiên bản đang cài và đích, chọn đúng 1–2 Approver theo môi trường, loại requester và yêu cầu lý do. Đổi đích xóa người duyệt cũ. Trước khi tạo, repository đọc lại current pointer/đích và chính sách để chặn dữ liệu đã thay đổi.

`POST /v2/rollback-requests` gửi `{target_deployment_id,approver_ids,reason}` với key riêng. Backend tạo **DRAFT**, ràng buộc target/base; app mở chi tiết yêu cầu để người tạo gửi duyệt riêng. Đã tách điều kiện submit khỏi editable: rollback draft được gửi nhưng không sửa qua form release. Không tái sử dụng chữ ký triển khai cũ, không tự cài khi tạo rollback. Freeze vẫn cho lưu draft theo backend; submit/ký/prepare phải theo trạng thái mới trên server.

### Giới hạn và kiểm thử

Client Bridge run dùng đường dẫn/body đã ghi trong `APP_ARCHITECTURE.md`; workspace vẫn chưa có Bridge HTTP thực để kiểm chứng. Không diễn giải body Bridge thành kết quả cài; ngay cả phản hồi giống SUCCEEDED cũng không ghi đè trạng thái backend. Pairing chỉ giữ trong bộ nhớ cho scope Operator, xóa trường nhập khi đóng/nền/xoay và không có trong ViewModel/Bundle/log.

Journal bền giai đoạn 6 giữ job/request ID qua process death và đăng nhập lại. Chặn run/prepare mới cho cùng yêu cầu đang chưa rõ kết quả, đồng thời cho phép yêu cầu độc lập khác. Sau khởi động lại dùng màn Thao tác cần kiểm tra để đọc trạng thái gốc; không tự chạy lại job cũ. Chưa chạy cài APK thực hoặc E2E backend/PostgreSQL/Bridge/runner.

- `DeploymentRulesTest`: 8 ca cho group/verification, chặn bypass v1, quyền/preparer/freeze, current pointer, submit rollback, replay cùng key không retry run sau mất phản hồi và cho sửa pairing sau HTTP từ chối rõ ràng.
- `LiveDeploymentFlowTest`: 6 ca UI/HTTP cho prepare v2/replay không tạo trùng, backend là nguồn trạng thái cài, 6 trạng thái job/lịch sử, run mất phản hồi qua recreate/điều hướng, xóa pairing, rollback draft→submit riêng, chính sách/current pointer stale, freeze, quyền Admin/Auditor, dữ liệu khác dự án và 401. Fixture không chạy ADB/cài APK.
- Ảnh chụp ở `docs/previews/deployments/`; log chung ở `docs/previews/live-instrumentation.txt`.

## Giai đoạn 6: quản trị, hồ sơ và khôi phục trên Android

Theo yêu cầu của người dùng, giai đoạn này **không thêm hoặc chạy kiểm thử UI**, không khởi động emulator. Kiểm tra bằng build Live/Preview, lint và unit test. Các log/ảnh instrumentation từ giai đoạn 5 được giữ làm lịch sử, không phải chứng cứ kiểm thử UI cho giai đoạn 6.

### Quản trị

`AccountFeatureViewModel`, `AdministrationRepository`, `AccountFeatureApi`, `LiveAccountController` và `AdminEditor` nối các route có sẵn `admin`, `members`, `admin_cards`, `card_detail`, `policy`, `release_control`, `audit`. Các kiểm tra dùng `AccountScope` và quyền `is_admin`, cộng ràng buộc dự án trước/sau gọi API. Nút quản trị có ở workspace và màn chưa có dự án, nên Admin có thể tạo dự án đầu tiên.

- Tạo tài khoản, tạo dự án; kích hoạt/vô hiệu hóa tài khoản, chặn tự vô hiệu hóa mình. Mật khẩu chỉ nằm trong dialog/request đang chạy, không có trong ViewModel hoặc retry.
- Thêm/gỡ từng vai trò Developer, Approver, Operator, Auditor; gỡ chỉ role hiện có. Admin vẫn không mặc nhiên có vai trò dự án. Sau thay đổi thành viên/tài khoản, đọc lại `/me` và danh sách dự án.
- Danh sách/chi tiết thẻ, thu hồi có lý do, thời hạn khóa/PIN 1–365 ngày. Đây là registry backend; thu hồi vật lý vẫn cần Bridge/app­let.
- Chính sách package/chứng thư APK với expected_version; số người duyệt theo môi trường với policy_version; khóa/mở phát hành với version/lý do và xác nhận tác động tới vòng duyệt/job chưa chạy.
- Tạo môi trường/thiết bị, kiểm tra serial `emulator-…`, gắn runner đã đăng ký/đang hoạt động. Giai đoạn 7 bổ sung tạo/rotate token runner và xuất một lần qua SAF; không lưu token runner trong APK/preferences/journal, runner vẫn chạy và được cấu hình riêng trên laptop.
- Nhật ký quản trị lấy tối đa 500 bản ghi theo API hiện có, tìm kiếm tại client. Không gọi đây là toàn bộ lịch sử khi vượt giới hạn server; không đưa raw audit payload hoặc credential vào UI.

Các dialog quản trị, hồ sơ, biên nhận và khôi phục gắn vòng đời view: đóng khi rời màn/nền/hết phiên, không để nội dung riêng hoặc callback xác nhận của màn cũ tồn tại trên màn đăng nhập.

Các endpoint user/project/member/card-policy/APK-policy/binding hiện không hỗ trợ idempotency trong backend: client không tự giả định gửi key là đủ để retry. Khi chưa rõ kết quả, mở dữ liệu hiện hành và dùng màn khôi phục để kiểm tra. Các endpoint approval-policy/freeze/environment/device có key thì giữ payload/key cho thử lại rõ ràng trong cùng ViewModel.

### Hồ sơ, ảnh và biên nhận của chính tài khoản

- `GET/PUT /me/profile`: tên, email, phòng ban, chức vụ và expected_version; mã nhân viên không sửa. UI ghi rõ **hồ sơ trên hệ thống**, không báo đã ghi APDU lên thẻ.
- `GET/PUT /me/profile/photo`: ảnh có auth, không dùng URL công khai. Bộ chọn Android đọc có giới hạn kích thước ảnh, thu về tối đa 256 px, nén JPEG <=32 KiB trước upload. Nhận profile version mới, đọc lại ảnh backend và kiểm tra SHA-256 với metadata backend (backend có chuẩn hóa lại ảnh nên không so hash phản hồi với bytes JPEG gửi ban đầu). Không lưu URI dài hạn, không ghi ảnh/tệp plaintext xuống đĩa.
- Biên nhận đã archive dùng `/me/receipt-archives` hoặc thẻ đích thuộc mình, phân trang offset/limit=30. Kiểm tra owner/card/page, giữ counter dưới dạng chuỗi uint64. Có chi tiết hash/counter/key/signature và sao chép bằng chứng công khai. Không suy ra đã archive/ACK/giải phóng bộ nhớ trên thẻ từ danh sách backend này.
- Profile/photo/archives hoạt động theo tài khoản, không cần Approver hoặc dự án. Chế độ dữ liệu cá nhân không tự cấp quyền xem dữ liệu chủ thẻ khác cho Admin.

### Client đổi PIN

Dùng `/change-pin {old_pin,new_pin}` từ hợp đồng Bridge cũ đã được mô tả. Yêu cầu thẻ active duy nhất của chính mình, project Approver và Bridge đã connect; kiểm tra PIN 6–12 chữ số, xác nhận khớp và khác PIN cũ. Không gọi verify-pin thêm để thử PIN hai lần. PIN không nằm trong state/Bundle/journal và được xóa khỏi input khi gửi, rời màn hoặc recreate.

Sau một lần POST, app đọc lại `/cards/{id}` và chỉ báo hệ thống ghi nhận khi đúng owner/card, version tăng và `pin_changed_at` mới hơn baseline. Luôn bỏ phiên Bridge để kết nối lại. HTTP thành công mà metadata chưa chứng minh sự kiện PIN thì giữ chờ kiểm tra, không báo đổi thành công hoặc tự thử lại. Endpoint/body có trong spec nhưng Bridge HTTP thực chưa có trong workspace: phần này mới được build/static-check, chưa được kiểm chứng với thẻ thật.

### Journal bền và màn khôi phục

`RecoveryJournal`, `EncryptedRecoveryStore`, `NetworkRecovery` ghi metadata **trước khi gửi** mutation. File AtomicFile nằm trong `noBackupFilesDir`, mã hóa AES-GCM bằng khóa Android Keystore. Không có PIN, mật khẩu, token, pairing, request body hoặc hồ sơ plaintext; chỉ có owner hash theo backend URL/account ID, đường dẫn, key, fingerprint, project/reference IDs và thời điểm. V1 metadata được đọc/migrate sang V2 có số lần gửi.

- Chỉ đăng nhập lại đúng tài khoản và đúng backend URL mới nhìn thấy các thao tác tương ứng. Không khôi phục token cũ hoặc tự gửi lại mutation.
- Lưu thất bại thì chặn trước network; đọc/giải mã lỗi thì giữ nguyên dữ liệu và chặn ghi, vẫn cho tra cứu server. Tối đa 128 record chưa xử lý; không xóa âm thầm record cũ để nhường chỗ.
- Mất mạng, 5xx, 408, body thành công không đúng JSON hoặc kết quả gốc chưa rõ được giữ. Lỗi quyền của lần replay không xóa dấu thao tác ban đầu. Cùng key chỉ tiếp tục được với cùng fingerprint/path/method; lệnh mới trùng bị chặn.
- Lệnh Bridge run/sign/change-PIN chưa rõ kết quả không có nút bỏ qua. Chỉ bằng chứng backend khớp mới giải quyết: job đạt SUCCEEDED/FAILED/CANCELLED; decision khớp descriptor hash, hoặc revocation đúng chủ; PIN metadata tăng đúng baseline. Challenge cũ bị khóa theo session nên sau đăng nhập lại tra approval bằng descriptor hash thay vì dùng lại challenge/token cũ.
- Run giữ cả job/request IDs; chặn prepare/run khác cho cùng request khi chưa rõ kết quả, không chặn request độc lập khác.
- Mutation backend thông thường có thể mở dữ liệu hiện hành, sau đó người dùng xác nhận đã kiểm tra để xóa nhắc cục bộ. Hành động đó không gửi lại request và không đổi dữ liệu server. Reload trong form chỉ GET và bỏ retry trong RAM; journal bền vẫn chặn gửi mới trùng cho tới khi giải quyết.
- Journal giữ **tham chiếu để tra cứu**, không giữ payload để tự điền/replay sau process death. Nếu backend chưa nhận receipt gốc, vẫn cần Bridge đọc/nộp receipt gốc; app không ký lại để bù.

Màn `RecoveryFragment` mới nằm trong Nav Graph `nav_more`; vẫn một Activity. Tổng cộng 42 destination Fragment, 41 layout `fragment_*` cũ và các view Live tái sử dụng. Không thêm Activity mới.

### Còn phụ thuộc dịch vụ ngoài Android

Tự động personalize thẻ, ghi hồ sơ/ảnh trực tiếp, đọc lô receipt và ACK bộ nhớ cần Bridge/app­let thực. Giai đoạn 7 đã tích hợp phần backend create enrollment/claim/complete/archive/PIN-event/revocation-sync/quota-reconcile theo schema mã nguồn, thông qua xuất dữ liệu và nhập bằng chứng thật; không dựng giả proof hoặc suy đoán APDU.

## Phiên, quyền và đổi dự án

- Token chỉ giữ trong `SessionStore`, không đưa vào UiState, Bundle, log hoặc SharedPreferences. Mật khẩu không nằm trong state của ViewModel; trường nhập được xóa sau khi gửi và khi màn dừng.
- Khôi phục Activity khi xoay giữ tài khoản/dự án trong cùng tiến trình. Sau khi tiến trình bị hủy, người dùng đăng nhập lại.
- Hết thời hạn hoặc nhận 401 từ endpoint được bảo vệ sẽ xóa phiên, dự án và lịch sử điều hướng riêng tư. API hiện không có refresh token.
- Mỗi phiên có `generation`. Phản hồi trễ hoặc 401 của phiên cũ không được ghi đè dữ liệu hay đăng xuất tài khoản mới. Đăng xuất cũng vô hiệu hóa một lần đăng nhập đang chờ hoàn tất.
- Vai trò `DEVELOPER`, `APPROVER`, `OPERATOR`, `AUDITOR` gắn với từng dự án. `is_admin` là quyền quản trị riêng, không tự cấp quyền ký, tạo yêu cầu hoặc triển khai.
- Đổi dự án cập nhật vai trò và xóa ngữ cảnh so sánh/bộ lọc cùng các stack tab đã lưu. Các repository APK/yêu cầu đã gắn request với `ProjectScope(sessionGeneration, projectId)`; các phần mở rộng tiếp theo cần giữ cùng quy tắc.
- Nếu không có dự án hoặc tải dự án lỗi, giữ màn chọn dự án với thử lại/đăng xuất và lối vào hạn mức theo tài khoản. Các màn hạn mức vẫn hoạt động khi chưa chọn dự án. Không tự chọn hoặc tạo dự án giả.
- Đăng xuất luôn có hiệu lực cục bộ; nếu mạng lỗi thì không thể xác nhận việc thu hồi token trên server. Repository trả lỗi trong trường hợp này.

## Địa chỉ backend

Trong Debug, mặc định `http://10.0.2.2:8001`: `10.0.2.2` là máy host nhìn từ Android Emulator. Có thể sửa địa chỉ ở form đăng nhập. Backend phải thực sự chạy ở địa chỉ đó và tài khoản phải có sẵn.

Debug chỉ cho HTTP với `10.0.2.2`, `127.0.0.1`, `localhost`; địa chỉ khác cần HTTPS. Release chỉ cho HTTPS. URL có thông tin đăng nhập, query hoặc fragment bị từ chối. HTTP redirect không được tự động theo để tránh chuyển credential sang địa chỉ khác.

`BACKEND_BASE_URL` của Release hiện là `https://releasepass.invalid`, cần thay bằng cấu hình triển khai trước khi phát hành. Không có credential mặc định trong app. Các URL Card Bridge/runner của bản Preview vẫn là lựa chọn giao diện mẫu, chưa được tích hợp kết nối.

## Kiểm tra

Dùng JBR đi kèm Android Studio:

```sh
JAVA_HOME='/Applications/Android Studio.app/Contents/jbr/Contents/Home' ./gradlew \
  :app:assembleLiveDebug :app:assemblePreviewDebug \
  :app:testLiveDebugUnitTest \
  :app:assembleLiveDebugAndroidTest :app:assemblePreviewDebugAndroidTest \
  :app:lintLiveDebug :app:lintPreviewDebug --offline --no-configuration-cache
```

- `AccountRepositoriesTest`: 6 ca kiểm tra quyền Admin/membership, URL, hết phiên, vô hiệu hóa đăng nhập đang chờ và loại phản hồi/401 trễ của tài khoản cũ. Cộng test mẫu sẵn có là 7 unit test.
- `ReleaseRepositoriesTest`: 4 ca kiểm tra phản hồi/401 trễ, payload sai dự án, Admin không tự có vai trò Developer và quyền thao tác theo ownership/trạng thái. Tổng cộng trước giai đoạn 3 là 11 unit test.
- `LiveAccountFlowTest`: kiểm tra qua HTTP thật tới server fixture cục bộ đúng hợp đồng bốn endpoint; bao gồm đổi dự án, recreate, đăng xuất, lỗi 401/403/422/429/503, empty/retry, lỗi field, correlation ID, Bearer và từ chối redirect. Kiểm tra cả điều hướng trực tiếp để chặn màn riêng tư hoặc nghiệp vụ chưa tích hợp.
- `LiveReleaseFlowTest`: 6 ca HTTP/UI kiểm tra API v2 hai người duyệt, reset thiết bị/người duyệt khi đổi môi trường, giữ form qua recreate, thử lại create khi mất phản hồi không tạo trùng, gửi/rút/từ chối/gửi lại, revision conflict, freeze, upload binary/hash, role chỉ đọc, đổi dự án và 401. Kiểm tra tìm kiếm/lọc và bộ chọn với bàn phím.
- `ApprovalRulesTest`: 7 ca cho canonical JSON đối chiếu golden vector Python, binding xác nhận so sánh, policy/role/self approval, ký trùng, hủy đúng chủ, enum group và journal chờ xử lý. Tổng cộng 18 unit test.
- `LiveApprovalFlowTest`: 7 ca UI/HTTP cho so sánh, verify PIN, challenge, recreate/xóa PIN, ký và đọc lại, kiểm chứng chữ ký đúng nhưng chưa có quyền cài/hash sai, comparison stale/policy bắt buộc, descriptor sai hash/hết hạn, không retry PIN/sign khi mất phản hồi, thiếu quota capability, backend chưa nhận, khôi phục journal qua điều hướng và hủy trong freeze/không có quota.
- `QuotaRepositoriesTest`: 7 ca cho uint64, quyền chủ thẻ/Admin, phản hồi/401 phiên cũ, retry cùng payload/key khi đã qua hạn gốc và đọc chi tiết qua cursor/chặn cursor lặp. Tổng cộng 25 unit test.
- `LiveQuotaFlowTest`: 6 ca HTTP/UI cho phân trang grant/ledger, lọc loại/ngày, số dư uint64 lớn nhất, quyền xem riêng và từ chối mode Admin giả, tạo/hủy từ tài khoản Admin không có dự án, giữ form qua recreate, mất phản hồi/replay không nhân đôi, version conflict/CLAIMING, validation/reconciliation, 401 và retry cursor lỗi.
- Các test layout trước đây nằm trong `androidTestPreview`; test dùng chung nằm trong `androidTest`.
- Chạy runner `com.example.smartcard.test/androidx.test.runner.AndroidJUnitRunner` cho Live và `com.example.smartcard.preview.test/androidx.test.runner.AndroidJUnitRunner` cho Preview. Truyền `-e capture_layouts true` để chụp ảnh.
- Kết quả Live: `docs/previews/live-instrumentation.txt`; ảnh tài khoản ở `docs/previews/live/`, ảnh giai đoạn 2 ở `docs/previews/releases/`, giai đoạn 3 ở `docs/previews/approvals/`, giai đoạn 4 ở `docs/previews/quota/`, giai đoạn 5 ở `docs/previews/deployments/`. Kết quả Preview: `docs/previews/instrumentation.txt`.

Giai đoạn 5 ngày 01/12/2026 đã qua 33 unit test, 32 instrumentation Live và 18 Preview. Giai đoạn 6 chỉ chạy build, lint và unit test theo yêu cầu; không chạy lại UI và không coi kết quả UI cũ là xác nhận bản mới. Kết quả build/unit/lint cuối được ghi ở phần kiểm chứng giai đoạn 6 bên dưới.

Backend ở cổng 8000 chưa chạy trong phiên triển khai này. Kiểm thử fixture xác nhận phía Android và các hợp đồng HTTP đã mô phỏng; chưa xác nhận E2E với backend/DB thật, Card Bridge, applet hoặc runner. Ca upload fixture dùng dữ liệu nhị phân thử nghiệm để kiểm tra truyền tệp/hash/idempotency, chưa kiểm tra backend phân tích một APK có chữ ký thật.

## Kiểm chứng giai đoạn 6 — 01/12/2026

- `assembleLiveDebug`, `assemblePreviewDebug`: thành công.
- `testLiveDebugUnitTest`: **53 test, 0 failure, 0 error**. Có 6 ca mới cho quyền/validation quản trị và 14 ca cho journal, owner/backend isolation, replay, khôi phục qua đăng nhập lại, đối chiếu PIN/descriptor, lỗi storage, định dạng V1/V2 và ngăn gửi lại request chưa rõ kết quả.
- `lintLiveDebug`, `lintPreviewDebug`: **0 lỗi**, còn 68 cảnh báo mỗi biến thể về typography/layout và các gợi ý hiện hữu.
- `git diff --check`: qua.
- Không thêm/chạy test UI, không chụp ảnh hoặc chạy emulator trong giai đoạn này theo yêu cầu. Không chạy backend/Bridge/Oracle/runner thật.
- Báo cáo: `docs/validation/phase6-checks.txt`. Các log UI ở `docs/previews/` thuộc giai đoạn trước.

## Giai đoạn 7: khả năng backend còn thiếu — 01/12/2026

`BackendToolsFragment` → `BackendToolsViewModel` → `BackendToolsRepository` → `DefaultBackendToolsRepository`/`BackendToolsApi`. Một destination trong `nav_more`, layout XML có danh mục/đối tượng RecyclerView và biểu mẫu xác nhận. Danh mục được lọc theo tài khoản/vai trò, project scope và build Debug. Không dùng endpoint tùy ý do người dùng nhập.

- Runner: danh sách, tạo, rotate token, disable với expected_version; bàn giao credential riêng qua SAF một lần. Bind runner vẫn ở quản trị thiết bị. Disable/rotate phải xác nhận; backend xử lý job đang dở và version conflict.
- Tải APK: metadata theo ID, streaming vào cache riêng, kiểm size/hash rồi xuất SAF; không ADB/cài trên Android từ luồng này. Xuất CSV lịch sử chính thức và ledger công khai theo dự án có cursor.
- Sự cố: Admin hủy duyệt khẩn cấp có lý do, đánh dấu job STARTED/UNKNOWN, xem/xác nhận cờ đối soát sau restore với version, lý do và checkbox đã đối chiếu thực tế.
- Thẻ: cảnh báo khóa/PIN, lịch sử khóa, ảnh và archives theo card có quyền owner/Admin; owner nộp lô receipt thật 1–32 mục. Cấp enrollment xuất nonce TTL backend rồi nhập proof nonce để complete; không tự personalize.
- Quota: GET /me/quota; lấy ticket cho grant của mình, xuất ticket, nộp receipt complete với card/operation khớp; đọc lại grant. Không cộng số dư từ ticket hoặc giao diện.
- Chữ ký: xuất challenge có hash/binding đã kiểm tra, nhập CompleteInput thật cùng phiên tạo challenge. Spend reconcile nhận BalanceReceipt gốc trong phiên mới, đối chiếu operation, backend xử lý; chỉ xóa chờ lượt ký sau transaction của đúng owner/type/status/operation. Thông báo rõ đã đối soát, chưa có phê duyệt; không tự ký lại. RAM PendingDecisions được giải quyết cùng journal bền.
- PIN-event và revocation-sync nộp SignedCounter/RevocationSync thật; không báo đã đổi PIN/thu hồi trên thẻ khi chỉ sửa registry. Nhánh archive chỉ nói đã lưu trên backend, không nói ACK/bộ nhớ thẻ đã được dọn.
- Lab verification upload APK thử nghiệm trong Debug; server vẫn giới hạn dev/lab, không ghi đè canDeploy của workflow thật.

Payload JSON bằng chứng được kiểm tra trong tầng data/domain, có trần 64 KiB, từ chối secret/trường dư/counter không phải chuỗi uint64. VM giữ proof/key/payload bất biến để thử lại đúng lệnh; journal qua process death chỉ giữ tham chiếu, cần người dùng đọc lại và cung cấp bằng chứng gốc. Token runner và tệp truyền được dọn khi mất scope; dialog đóng theo vòng đời view. `AccountAccess` hủy kết quả riêng tư đã mất scope trước khi công bố.

Đối chiếu đủ 101 endpoint và trách nhiệm runner/v1 nằm tại [BACKEND_API_COVERAGE.md](BACKEND_API_COVERAGE.md). Giai đoạn này không sửa backend, không khởi chạy backend/Bridge/runner, không thêm hoặc chạy UI test.

## Kiểm chứng giai đoạn 7 — 01/12/2026

- `assembleLiveDebug`, `assemblePreviewDebug`: thành công.
- `testLiveDebugUnitTest`: **81 test, 0 failure, 0 error**. Thêm 28 ca so với giai đoạn 6: quyền/trạng thái của công cụ; schema proof/uint64/trường dư và secret; token một lần/TTL/scope; kết quả SAF theo tài khoản/dự án/đối tượng; loại kết quả riêng tư khi mất scope; đối soát journal và PendingDecisions; tải binary, từ chối redirect và giới hạn kích thước qua HTTP fixture JVM.
- `lintLiveDebug`, `lintPreviewDebug`: **0 lỗi, 68 cảnh báo mỗi biến thể**.
- Đối chiếu 101 endpoint; Nav Graph có 43 Fragment với class đích đầy đủ, 105 XML layout. `git diff --check` qua.
- Không thêm/chạy UI test, không chạy emulator, backend, Bridge, applet hoặc runner. Chưa kiểm chứng E2E với hệ thống thực.
- Báo cáo: [phase7-checks.txt](validation/phase7-checks.txt).

## Một bộ layout chung cho Live và Preview — 01/12/2026

- Một registry `AppScreens` ánh xạ 43 route tới 21 XML màn hình. Tổng cộng 35 XML layout; có một Activity và các item/view/dialog/bottom sheet tái sử dụng. `tools:layout` trong Nav Graph khớp cùng registry.
- Cả hai flavor đi qua cùng Activity, Fragment, Controller, ViewModel, repository và parser API; không có nhánh inflate theo flavor và không còn `PREVIEW_MODE`.
- Live dùng `HttpTransport` thật và đăng nhập chủ động. Preview dùng `PreviewTransport` với asset riêng, tạo phiên mẫu; chỉ cho đọc và phiên đăng nhập mẫu, từ chối mutation/tải nhị phân/kết nối backend hoặc Bridge thật. Mọi entry point network của Preview được override và không fallback sang HTTP.
- Fixture chỉ nằm trong source set Preview, không đóng gói vào APK Live. UI mẫu không có layout hoặc binding riêng; sửa XML chung áp dụng cho cả hai biến thể.
- Form yêu cầu/upload giữ phần nội dung thực và dùng `view_release_status` cho loading/error/retry; không tạo lớp wrapper Preview/Live khác nhau.
- Đã gỡ prototype XML/binding không còn dùng và các test UI Preview của cấu trúc cũ. Không thêm/chạy UI test hoặc emulator. Những kết quả UI ở các giai đoạn trước chỉ là lịch sử.
- Kiểm tra tham chiếu XML, chu trình include, graph/registry, quan hệ ID/hash/version trong fixture và bảo toàn thay đổi có sẵn của người dùng. Kết quả build/unit/lint cuối ở `docs/validation/shared-layout-checks.txt`.
- Build Live/Preview thành công; **82 unit test Live và 85 unit test Preview**, không failure/error. Lint mỗi flavor **0 lỗi, 57 cảnh báo**. Hai APK có cùng tập layout đóng gói, fixture/PreviewTransport chỉ có trong Preview. `git diff --check` qua; không chạy UI test.

## Phần tiếp theo

Chạy E2E với backend/PostgreSQL, Bridge HTTP, Oracle Simulator/app­let và runner thực. Thay bước bàn giao tệp bằng gọi Bridge tự động sau khi có hợp đồng đầy đủ cho personalize, claim, đọc/nộp/ACK receipt, profile/ảnh trên thẻ. Bốn API `/runner/jobs/*` tiếp tục do runner gọi. Chưa coi kiểm tra build/unit/lint là bằng chứng cài APK hoặc thực hiện APDU thành công.
