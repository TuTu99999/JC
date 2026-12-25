# ReleasePass — Đặc tả chức năng và kế hoạch triển khai

**Cập nhật mô hình khóa cho thẻ cấp mới:** K AES sinh ngẫu nhiên trên thẻ; KEK dẫn xuất chỉ từ PIN + salt bằng PBKDF2-HMAC-SHA256 để bọc K. Bí mật khôi phục độc lập không tham gia KEK. Đổi PIN bọc lại K, không mã hóa lại dữ liệu. Public key lưu trên thẻ và DB; private key giữ trên thẻ; K dạng rõ chỉ ở RAM transient. Thẻ cũ giữ CAP/NVM cũ đến khi có quy trình chuyển đổi riêng. Chi tiết: [CARD_KEY_ENVELOPE.md](docs/CARD_KEY_ENVELOPE.md).

> Từ 06/12/2026, backend/bridge/web áp dụng **Admin, Developer, Approver**. Approver kiêm triển khai; thành viên đọc lịch sử dự án, Admin xem audit toàn hệ thống. Xem [quyền và chức năng](docs/ROLE_SPEC_3.md), [bàn giao web](docs/WEB_ARCHITECTURE_3_ROLES.md), [bàn giao app](docs/APP_ARCHITECTURE_3_ROLES.md). Android chỉ có tài liệu để nhóm app thực hiện; các phase/API lịch sử bên dưới không thay thế đặc tả quyền mới.

Phiên bản 1.9 · Ngày 08/11/2026 · Phase 0–6 đã có code và kiểm chứng luồng Oracle/PCSC → backend/bridge → runner → Android Emulator. Phase 7 đã có web demo, APK Android native, E2E với dịch vụ thật và tài liệu bàn giao. Bổ sung hạn khóa/tự rollover theo KEY_LIFECYCLE.md và chu kỳ đổi PIN mặc định 180 ngày theo PIN_POLICY.md. Android kết nối Oracle qua bridge trên laptop và ADB reverse, xem ANDROID_DEMO.md. Nghiệm thu web/app sản phẩm tiếp tục do nhóm giao diện thực hiện. Bằng chứng ở PHASE_STATUS.md và PHASE7.md.

**Trạng thái triển khai** được ghi trong [PHASE_STATUS.md](docs/PHASE_STATUS.md). Hợp đồng phase 3–6 nằm trong [PHASE34.md](docs/PHASE34.md) và [PHASE56.md](docs/PHASE56.md). Hợp đồng identity nằm trong [APDU_V1.md](docs/APDU_V1.md) và [INTEGRATION.md](docs/INTEGRATION.md). Hướng dẫn môi trường Oracle nằm trong [ORACLE_SETUP.md](ORACLE_SETUP.md).

## 1. Mục tiêu và phạm vi

ReleasePass quản lý yêu cầu phát hành APK, dùng thẻ Java Card giả lập để xác thực người duyệt và ký quyết định phát hành. Chỉ thành phần triển khai được phép của hệ thống mới cài APK lên Android Emulator sau khi kiểm tra chữ ký, file thực tế, quyền và trạng thái lượt duyệt.

Đặc tả này bao gồm chức năng web/app cần xây, backend, applet, giao tiếp APDU, bộ cài APK có kiểm soát, kiểm thử và các phase triển khai. Đây là tài liệu thiết kế; không triển khai web hoặc app.

### 1.1. Các giả định của bản đầu

- **Web** là cổng quản trị, quản lý yêu cầu, theo dõi trạng thái và lịch sử.
- **App** là ứng dụng desktop trên máy có Oracle Java Card Simulator, đầu đọc Oracle PC/SC và Android Emulator. App làm giao diện cho chủ thẻ và kết nối Card Bridge qua PC/SC. Nếu chọn app mobile, cần bridge trên máy phát triển để tiếp cận simulator và ADB.
- **Simulator mục tiêu** là Oracle Java Card Simulator **26.0**, hỗ trợ Java Card 3.2. Oracle Tools 26.0 tạo CAP target Java Card 3.0.5 bằng JDK 25 với `--release 8`. VS Code dùng để sửa mã và chạy lệnh.
- **jCardSim** được dùng cho test harness bổ sung. Nghiệm thu tích hợp sử dụng Oracle Simulator → Windows PC/SC → bridge/backend.
- **APK mục tiêu** là ứng dụng Android được phát hành, tách biệt với app quản lý ReleasePass.
- Phát hành website lên hosting chưa nằm trong bản đầu. Website trong tài liệu là giao diện quản lý; muốn kiểm soát deploy website cần bổ sung loại artifact và deployment runner tương ứng.
- Một lượt duyệt áp dụng cho **một APK bất biến, một môi trường, một emulator đã đăng ký và một lần bắt đầu cài**.
- Bản đầu yêu cầu một người duyệt độc lập; người tạo yêu cầu không được tự duyệt. Chưa làm nhiều cấp duyệt.
- Mọi thao tác triển khai đều online với backend; không cấp quyền cài offline.
- Thu hồi thẻ và hủy duyệt có hiệu lực đối với lần cài chưa được backend cho bắt đầu. Không thể coi việc hủy sau khi đã cài là tự động gỡ ứng dụng.

### 1.2. Các giới hạn phải thể hiện trong báo cáo

1. Chữ ký ReleasePass là chữ ký trên **bản mô tả phát hành**, khác với chữ ký APK mà Android dùng để nhận diện nhà phát triển. APK đầu vào vẫn phải được ký theo yêu cầu của Android.
2. Việc “chỉ cho phép cài” được bảo đảm trong đường triển khai do ReleasePass quản lý. Người có quyền quản trị máy, truy cập ADB trực tiếp hoặc sửa simulator có thể đi ngoài đường này. Muốn cưỡng chế toàn môi trường cần cô lập emulator, giới hạn ADB và quyền máy chạy.
3. Thẻ giả lập chứng minh chức năng và giao thức; không cung cấp bảo vệ vật lý/chống trích xuất khóa như thẻ phần cứng.
4. Applet không được giả định có đồng hồ tin cậy hoặc kết nối backend. Backend quyết định thời hạn và thu hồi; applet kiểm tra cấu trúc, PIN và bằng chứng được backend cấp.
5. Quay lại APK cũ không tự hoàn tác dữ liệu hoặc database của ứng dụng.

Android quy định cơ chế ký và tính tương thích chữ ký khi cập nhật ứng dụng; nhóm phải chuẩn bị các APK demo với signing identity tương thích. Tham khảo [Android App Signing](https://developer.android.com/studio/publish/app-signing).

## 2. Kiến trúc và trách nhiệm

```mermaid
flowchart LR
    W[Web quản trị] --> B[Backend API]
    A[App desktop] --> B
    A --> C[Card Bridge cục bộ]
    C --> P[Windows PC/SC - Oracle Reader]
    P --> J[Oracle Simulator - ReleasePass Applet]
    B --> D[(Database và Audit)]
    B --> S[Kho APK bất biến]
    R[Deployment Runner] --> B
    R --> S
    R --> E[ADB / Android Emulator]
```

| Thành phần | Trách nhiệm chính | Không được giao cho thành phần này |
|---|---|---|
| Web | Quản trị, tạo yêu cầu, xem kết quả và lịch sử | Tự quyết định quyền cài chỉ dựa trên nút bị ẩn |
| App desktop | Kết nối thẻ, nhập PIN, đọc/sửa hồ sơ, trình bày và ký quyết định | Tự đặt vai trò, thời hạn hoặc tự báo chữ ký hợp lệ |
| Card Bridge | Tìm đầu đọc qua PC/SC, nhận trạng thái thẻ, SELECT applet, APDU và quản lý phiên kết nối | Lưu PIN, suy ra danh tính từ tên đầu đọc hoặc cung cấp endpoint ký tùy ý cho mọi website |
| Đầu đọc ảo / Windows PC/SC | Đưa kênh giao tiếp thẻ Oracle tới ứng dụng desktop qua giao diện smart card | Tự xác thực chủ thẻ hoặc tự cấp quyền phát hành |
| Applet | Kiểm tra PIN, mã hóa dữ liệu, giữ khóa riêng, ký và lưu biên nhận | Tự suy ra trạng thái duyệt online hoặc trạng thái cài trên emulator |
| Backend | Đăng nhập, RBAC, chính sách, public key, xác minh chữ ký, trạng thái một lần | Lưu PIN thẻ hoặc tin hash do frontend khai báo |
| Artifact Store | Lưu file APK đã kiểm tra theo SHA-256, không ghi đè | Cho thay file bên dưới một artifact đã duyệt |
| Deployment Runner | Đọc đúng file, kiểm tra lại, xin quyền bắt đầu, gọi ADB, đối soát | Chạy lệnh ADB trước khi quyền được xác nhận và tiêu thụ |

Bridge và Runner có thể được đóng gói cùng app desktop trong bản demo, nhưng phải có module và quyền riêng. Backend phải kiểm soát trạng thái ngay cả khi UI gửi request trực tiếp.

### 2.1. Môi trường Oracle và trạng thái tích hợp

| Hạng mục | Trạng thái đã xác nhận |
|---|---|
| Tools / Simulator | Oracle Java Card Development Kit 26.0 |
| Thư mục bộ công cụ | `D:\JavaCard\tools\OracleJCDK26` |
| Runtime đã cấu hình | `data/oracle/runtime/jcsw.exe`, SCP03 keys của môi trường dev |
| Đầu đọc ảo | `Oracle Java Card PCSC Reader 0`, Windows nhận trạng thái OK, giao thức T=1 |
| Applet | `card/src/releasepass/card`, CAP tại `build/card/releasepass/card/javacard/card.cap` |
| Ảnh thẻ | `data/oracle-card/card.nvm`, khôi phục khi chạy lại cùng thẻ |
| Kiểm chứng | 23 pytest đạt, crypto/Extended APDU qua PC/SC đạt, cấp/PIN/auth/revoke qua API đạt, khóa và bộ đếm giữ qua restart |

Quá trình kiểm chứng ghi nhận JCIDE mặc định làm mất state sau Terminate/Run. Người dùng chọn chuyển sang Oracle để giữ trạng thái thẻ. Nguồn tải, giấy phép và cách vận hành được ghi trong [ORACLE_SETUP.md](ORACLE_SETUP.md).

### 2.2. Quy trình phát triển và kết nối sau khi chuyển

1. Viết mã trong VS Code, build bằng `.venv\Scripts\python.exe scripts\build_card.py` với API/target đã chốt.
2. Khởi động bằng `.venv\Scripts\python.exe -m releasepass.dev`. Runtime cài CAP một lần cho thẻ mới và nạp lại NVM cho thẻ đã tồn tại.
3. Bridge dùng Windows winscard PC/SC, liệt kê reader và chọn `Oracle Java Card PCSC Reader 0`.
4. SELECT applet, GET_INFO/GET_PUBLIC_KEY và đối chiếu registry, sau đó xác thực PIN và challenge proof.
5. Bridge giữ kênh exclusive. Khi mất kênh hoặc simulator dừng, phiên xác thực bị đóng và lần kết nối tiếp theo phải xác thực lại.
6. Dừng/chạy lại runtime bằng `... -m releasepass.oracle_runtime stop` và `... start`. Manifest kiểm tra nội dung CAP, file lock giữ một chủ ghi ảnh thẻ.

Luồng trạng thái kết nối dành cho UI: `NO_READER → READER_READY_NO_CARD → CARD_PRESENT → APPLET_SELECTED → PIN_VERIFIED`. Lỗi mất thẻ/kênh kết nối quay về trạng thái thực tế quan sát được, không tiếp tục hiển thị đã xác thực. Thẻ khóa PIN là trạng thái riêng, không phải mất kết nối.

Tài liệu đầu đọc Oracle mô tả driver PC/SC trên Windows và cách làm mới trạng thái reader khi simulator dừng. [Tài liệu Oracle](https://docs.oracle.com/en/java/javacard/3.2/jcdksu/windows--install-pcsc-driver-optional.html)

### 2.3. Phân biệt reset thẻ và khởi động lại simulator

- Reset/deselect giữ identity, khóa và số lượt PIN, đồng thời xóa phiên xác thực.
- Dừng/chạy lại Oracle nạp cùng ảnh NVM. Bài kiểm tra dùng các process khác nhau và đối chiếu public key, chữ ký, số lượt PIN, trạng thái khóa và counter.
- Bài thử dừng process đột ngột sau một lần sai PIN đã xác nhận số lượt còn lại được lưu.
- Khi ảnh thẻ thiếu/hỏng hoặc CAP khác manifest, áp dụng fail closed và quy trình phục hồi/migration có quản trị.
- Khi cần thẻ mới, tạo ảnh thẻ riêng và cấp cardId/keyVersion theo registry. Dữ liệu mã hóa và signCounter nghiệp vụ đã được kiểm tra trong phase 3–6.

## 3. Vai trò và phân quyền

Admin là quyền toàn hệ thống `is_admin`. Developer và Approver là membership của từng dự án; cùng tài khoản có thể có quyền khác nhau ở các dự án.

| Vai trò | Chức năng được phép |
|---|---|
| Administrator | Quản lý người dùng, dự án, thành viên, cấp/thu hồi thẻ, cấu hình emulator và chu kỳ thay khóa; hủy khẩn cấp với lý do. Applet tự sinh/thay khóa, Admin không nhập khóa |
| Developer / Requester | Tải APK, tạo/sửa bản nháp, gửi yêu cầu, rút yêu cầu chưa được duyệt; tạo yêu cầu rollback |
| Approver | Xem yêu cầu được phân công; dùng thẻ/PIN duyệt, từ chối, hủy duyệt; nhận hạn mức; chuẩn bị/chạy triển khai và rollback đã được duyệt; xem bằng chứng |

Không còn Operator/Auditor trong mô hình đích. Thành viên đọc lịch sử/CSV của dự án mình tham gia; Admin đọc audit toàn hệ thống. Requester không tự ký duyệt, kể cả có nhiều role. Khi chuyển dữ liệu, Admin quyết định việc cấp Approver cho tài khoản cũ, không tự nâng quyền toàn bộ Operator/Auditor.

Quy tắc:

- Đăng nhập tài khoản và xác thực PIN là hai lớp khác nhau. Một mình đăng nhập tài khoản không đủ để ký duyệt.
- `cardId`, `userId`, `keyVersion` phải khớp registry backend; hồ sơ hiển thị trên thẻ không tạo ra quyền hệ thống.
- Administrator không được bỏ qua chữ ký để phát hành. Vai trò quản trị không mặc nhiên có Developer/Approver. Approver triển khai phải có quyền đúng dự án, approval/group còn hiệu lực và chạy bằng đúng người đã prepare.
- Kiểm tra quyền ở API khi tạo challenge, nhận chữ ký và bắt đầu triển khai. Nếu người duyệt bị mất quyền trước khi cài thì lượt duyệt không còn dùng được.
- Bản đầu: một thẻ ACTIVE cho mỗi người dùng. Cấp lại làm thẻ cũ và các lượt duyệt chưa dùng của khóa cũ mất hiệu lực.

## 4. Các chức năng web cần làm

Chỉ đặc tả chức năng, không bao gồm xây dựng UI trong công việc này.

| Mã | Màn hình / nhóm chức năng | Nội dung bắt buộc |
|---|---|---|
| WEB-01 | Đăng nhập và tài khoản | Đăng nhập/đăng xuất, hết phiên, xem thông tin bản thân, đổi mật khẩu tài khoản; thông báo quyền truy cập |
| WEB-02 | Dashboard | Yêu cầu chờ duyệt, lượt duyệt sắp hết hạn, trạng thái triển khai, thẻ đang hoạt động/thu hồi; lọc theo dự án |
| WEB-03 | Người dùng và quyền | Tạo/khóa tài khoản, thêm thành viên dự án, cấp/gỡ vai trò; lịch sử thay đổi quyền |
| WEB-04 | Quản lý thẻ | Khởi tạo yêu cầu cấp, liên kết thẻ với chủ, fingerprint public key, keyVersion, trạng thái, lý do thu hồi và cấp lại |
| WEB-05 | Dự án và môi trường | Tên dự án, packageName cho phép, signing certificate fingerprint được chấp nhận, emulator/runner, phiên bản đang chạy |
| WEB-06 | Kho APK | Upload, tiến độ xử lý, versionName/versionCode, packageName, SHA-256 do server tính, kích thước, chứng thư ký APK; trạng thái hợp lệ/lỗi |
| WEB-07 | Tạo yêu cầu phát hành | Chọn artifact, môi trường/emulator, mô tả thay đổi, người duyệt, thời hạn theo chính sách; lưu nháp, gửi duyệt, rút yêu cầu |
| WEB-08 | Chi tiết yêu cầu | Snapshot bất biến khi gửi, file/hash, người tạo, người duyệt, trạng thái, thời hạn, chữ ký/fingerprint, lý do từ chối hoặc hủy |
| WEB-09 | Duyệt và từ chối | Danh sách chờ duyệt, đối chiếu nội dung; mở app ký bằng challengeId. Web chỉ hiển thị APPROVED sau khi backend xác minh |
| WEB-10 | Hủy duyệt | Chủ lượt duyệt mở app để ký hủy; quản trị hủy khẩn cấp kèm lý do; nút và thông báo phù hợp trạng thái |
| WEB-11 | Triển khai | Kiểm tra điều kiện trước cài, chọn đúng đích đã ký, theo dõi job, log đã lọc bí mật, kết quả và phiên bản sau cài |
| WEB-12 | Rollback | Chọn một deployment thành công trước đó, chọn đích, lý do, tạo yêu cầu rollback riêng và theo dõi duyệt/cài |
| WEB-13 | Lịch sử / Audit | Tra cứu theo dự án, người dùng, thẻ, releaseId, hash, emulator, khoảng thời gian; timeline; xuất CSV/JSON có phân quyền |
| WEB-14 | Trạng thái tích hợp | Bridge/runner/emulator online hay offline, đầu đọc có sẵn/chưa có thẻ/applet chưa chạy, lỗi kết nối và phiên bản giao thức; không hiển thị PIN/khóa bí mật |

Yêu cầu tương tác:

- Phân biệt “từ chối yêu cầu”, “rút yêu cầu” và “hủy lượt duyệt”.
- Hiển thị trạng thái từ backend; cập nhật qua polling hoặc SSE/WebSocket. Không báo thành công ngay khi app trả APDU `9000`.
- Khi nhận lỗi hết hạn, đã dùng, thu hồi, không đủ quyền hoặc đang cài, hiển thị lý do cụ thể.
- Upload APK mới hoặc đổi emulator sau khi gửi phải tạo revision/yêu cầu mới và duyệt lại.
- Web không thu PIN. Nếu mở app qua deep link, chỉ truyền mã tham chiếu ngẫu nhiên, app tải dữ liệu đã xác thực từ backend.

## 5. Các chức năng app desktop cần làm

| Mã | Nhóm chức năng | Nội dung bắt buộc |
|---|---|---|
| APP-01 | Tài khoản | Đăng nhập backend, hiển thị tài khoản/dự án, đăng xuất và xóa phiên thẻ |
| APP-02 | Kết nối thẻ | Liệt kê/chọn Oracle Reader qua PC/SC, phát hiện có/rút thẻ, SELECT applet, đọc capabilities/cardId/keyVersion, xử lý runtime chưa chạy, mất kết nối/reset và yêu cầu xác thực lại |
| APP-03 | Xác thực PIN | Nhập PIN bằng ô che, VERIFY_PIN, hiển thị số lượt còn lại, báo khóa; không tự retry PIN |
| APP-04 | Đổi PIN | PIN hiện tại, PIN mới, nhập lại; báo quá trình tái mã hóa; yêu cầu xác thực lại sau thành công |
| APP-05 | Hồ sơ chủ thẻ | Đọc hồ sơ sau PIN, sửa trường được phép, ghi qua APDU, đọc lại để đối chiếu; hỗ trợ Unicode trong giới hạn byte |
| APP-06 | Cấp thẻ | Chế độ quản trị để chạy enrollment được backend cấp phép; sinh khóa trên thẻ, xác minh sở hữu khóa, thiết lập PIN riêng tư |
| APP-07 | Ký duyệt | Nhận challenge, tải bản mô tả từ backend, hiển thị project/package/version/hash/đích/hạn duyệt; xác nhận, nhập PIN và gửi Extended APDU |
| APP-08 | Trả kết quả ký | Gửi nguyên descriptor, chữ ký, cardId/keyVersion và signCounter tới backend; chỉ báo duyệt thành công sau xác nhận backend |
| APP-09 | Từ chối / hủy duyệt | Nhập lý do từ chối ở backend; ký quyết định hủy bằng thẻ khi hủy lượt duyệt của mình |
| APP-10 | Lịch sử trên thẻ | Đọc danh sách biên nhận đã ký, phân trang, xem releaseId/version/hash/action; phân biệt với trạng thái hiện hành trên backend |
| APP-11 | Cài APK | Chọn emulator đăng ký, hiển thị kiểm tra hash/chữ ký/quyền; khởi chạy Runner và theo dõi kết quả |
| APP-12 | Rollback | Hiển thị từ phiên bản nào về phiên bản nào, hash mục tiêu, cảnh báo tương thích dữ liệu; ký quyết định ROLLBACK riêng |
| APP-13 | Chẩn đoán | Log mã lệnh, độ dài, status word, correlationId; che PIN, profile nhạy cảm và khóa; chế độ APDU dev tách khỏi giao diện thường |

App không được có chức năng xuất khóa riêng hoặc sửa vai trò thông qua hồ sơ thẻ. Lựa chọn file cục bộ phải đối chiếu với artifact đã ký; không được thay file chỉ vì cùng tên.

Nếu bridge phục vụ localhost: chỉ bind loopback, kiểm tra Origin allowlist và token phiên, chặn web lạ, không đặt PIN/token trong URL. Kênh tới backend dùng HTTPS ngoài môi trường dev cô lập.

## 6. Backend và mô hình dữ liệu cần làm

### 6.1. Dữ liệu chính

| Thực thể | Các trường chính |
|---|---|
| User / ProjectMembership | userId, trạng thái, dự án, vai trò, thời điểm thay đổi |
| Card | cardId, userId, publicKey, fingerprint, keyVersion, status, issuedAt, revokedAt, reason, lastAcceptedSignCounter, keyActivatedAt, keyExpiresAt, keyValidityDays, keyExpiredAt; lịch sử public key theo keyVersion |
| Project / Environment / Device | projectId, packageName, chứng thư APK cho phép, environmentId, deviceId, runnerId, hiện trạng cài |
| Artifact | artifactId, sha256, storageKey, size, packageName, versionName, versionCode, APK certificate fingerprint, immutableAt |
| ReleaseRequest | requestId, releaseId, revision, action, artifactId, target, requesterId, assignedApproverId, reason, trạng thái |
| SigningChallenge | challengeId, approvalId dự kiến, nonce, descriptorBytes, descriptorHash, cardId, keyVersion, expiresAt, trạng thái |
| Approval | approvalId, requestId/revision, descriptorBytes, signingInputBytes, signatureDER, cardId/keyVersion, signCounter, signedAtReceived, expiresAt, status |
| Deployment | deploymentId, approvalId, action, fromDeploymentId, targetArtifactId, targetDeviceId, runnerId, startedAt, finishedAt, status, actualVersion/hash |
| AuditEvent | eventId, actorId, action, entityId, before/after đã lọc, reason, serverTimestamp, correlationId |

Ràng buộc:

- Unique `approvalId` trên bản ghi tiêu thụ; một lượt duyệt không tạo hai lần bắt đầu triển khai.
- Unique `(cardId, keyVersion, signCounter)`; xử lý retry cùng challenge/idempotency key trả cùng kết quả.
- Mỗi device chỉ có một deployment đang chạy hoặc UNKNOWN chưa được đối soát.
- Artifact đã gửi duyệt là bất biến; file được lưu theo hash, không dựa vào filename.
- Lưu toàn bộ bytes đã ký, không chỉ lưu JSON tái dựng về sau.
- Giữ public key lịch sử để xác minh audit sau khi thẻ bị thu hồi; không dùng chữ ký cũ để tạo quyền mới.
- Audit chỉ ghi thêm ở tầng ứng dụng, không cho sửa/xóa qua API. Đây không phải tuyên bố chống sửa bởi quản trị database; hash-chain/WORM là mở rộng.

### 6.2. Nhóm API dự kiến

| Nhóm | Endpoint minh họa |
|---|---|
| Auth / RBAC | `POST /auth/login`, `POST /auth/logout`, `GET /me`, `/projects/{id}/members` |
| Thẻ | `POST /cards/enrollments`, `POST /cards/enrollments/{id}/complete`, `POST /cards/{id}/revoke`, `GET /cards/{id}` |
| APK | `POST /artifacts`, `GET /artifacts/{id}`, tải file có quyền từ kho bất biến |
| Yêu cầu | `POST /release-requests`, `POST /release-requests/{id}/submit`, `/reject`, `/withdraw` |
| Ký | `POST /release-requests/{id}/signing-challenges`, `GET /signing-challenges/{id}`, `POST /signing-challenges/{id}/complete` |
| Hủy duyệt | `POST /approvals/{id}/revocation-challenges`, `POST /approvals/{id}/emergency-revoke` |
| Triển khai | `POST /deployments/prepare`, `POST /deployments/{id}/commit`, `POST /deployments/{id}/report`, `GET /deployments/{id}` |
| Rollback | `POST /rollback-requests` — dùng lại pipeline yêu cầu/ký với action khác |
| Lịch sử | `GET /audit-events`, `GET /devices/{id}/deployments`, API xuất báo cáo |

API mutation cần idempotency key, correlationId, kiểm tra quyền, kiểm tra revision và transaction phù hợp. Mã lỗi nghiệp vụ tối thiểu: `CARD_REVOKED`, `CARD_BLOCKED`, `PIN_INVALID`, `SIGNATURE_INVALID`, `ARTIFACT_HASH_MISMATCH`, `APPROVAL_EXPIRED`, `APPROVAL_REVOKED`, `APPROVAL_CONSUMED`, `TARGET_MISMATCH`, `VERSION_CONFLICT`, `DEVICE_BUSY`, `DEPLOYMENT_UNKNOWN`.

## 7. Trạng thái nghiệp vụ

Không gộp trạng thái yêu cầu, lượt duyệt và cài đặt vào một cột.

### 7.1. Thẻ

`PENDING_ENROLLMENT → ACTIVE → REVOKED`.

PIN có trạng thái riêng `UNVERIFIED / VERIFIED / BLOCKED` trong applet. Thẻ có thể ACTIVE ở backend nhưng bị khóa PIN cục bộ; backend cập nhật trạng thái quan sát được khi nhận thông tin, không giả định luôn đồng bộ tức thì.

### 7.2. Yêu cầu

`DRAFT → PENDING_APPROVAL → APPROVED` hoặc `REJECTED / WITHDRAWN`.

Nếu lượt duyệt hết hạn, bị hủy hoặc đã tiêu thụ nhưng cài lỗi, yêu cầu có thể được **gửi xin duyệt lại bằng challenge và approvalId mới**, giữ lịch sử cũ. Không sửa hoặc phục hồi lượt duyệt cũ.

### 7.3. Lượt duyệt

`ISSUED → CONSUMED`, hoặc `ISSUED → REVOKED / EXPIRED`.

`CONSUMED` là kết thúc đối với quyền dùng một lần, dù ADB sau đó thành công hay thất bại. `ISSUED` chỉ có hiệu lực khi thẻ, người duyệt và quyền hiện hành cũng hợp lệ. UI có thể hiển thị `INVALIDATED` theo nguyên nhân thu hồi thẻ/quyền; backend tuyệt đối không cho commit.

### 7.4. Deployment

`PREPARED → STARTED → SUCCEEDED / FAILED / UNKNOWN`.

- PREPARED chưa cho chạy ADB, chưa tiêu thụ lượt duyệt.
- STARTED được tạo cùng transaction tiêu thụ lượt duyệt.
- Nếu mất kết nối sau STARTED mà chưa biết tác dụng thực tế: UNKNOWN; giữ device bị khóa nghiệp vụ đến khi đối soát.
- Timeout không đưa lượt duyệt về ISSUED và không tự chạy lại ADB.

## 8. Applet Java Card

### 8.1. Cấp thẻ và khóa

1. Admin tạo enrollment gắn với userId, cardId và phiên cấp có thời hạn.
2. Applet mới có trạng thái chưa cá nhân hóa; không có lệnh “reset về trắng” cho người dùng thông thường.
3. Applet tạo key pair ECDSA P-256 bên trong thẻ; trả public key và ký challenge chứng minh sở hữu khóa.
4. Backend kiểm tra enrollment, fingerprint và proof of possession rồi liên kết public key với đúng chủ thẻ. Trong demo, tin cậy bước cấp do admin kiểm soát; chưa có manufacturer attestation.
5. Chủ thẻ đặt PIN, applet tạo salt và dữ liệu mã hóa ban đầu. Khởi tạo backend verification key để kiểm tra các challenge sau này.
6. Backend chỉ đánh dấu ACTIVE khi các bước đã hoàn tất; lỗi giữa chừng không tạo thẻ dùng để duyệt.

Khóa riêng ký không rời thẻ và không có APDU export. Danh tính khóa lấy từ registry được cấp hợp lệ, không chấp nhận một public key tùy ý gửi cùng chữ ký.

### 8.2. PIN và phiên xác thực

- Đề xuất PIN 6–12 chữ số, mặc định tối đa **3 lần nhập sai liên tiếp**; thông số được chốt ở phase 0.
- Dùng `OwnerPIN` để đếm số lần sai và khóa. Reset thẻ/deselect trên cùng instance không được khôi phục số lần còn lại; Terminate/restart simulator là bài kiểm thử riêng theo mục 2.3, không được gọi thao tác tạo thẻ mới là reset thẻ cũ.
- Xóa trạng thái xác thực và khóa giải mã tạm khi logout, deselect hoặc reset; bridge đóng phiên sau thời gian không hoạt động, đề xuất 5 phút. Thẻ không được tự giả định có timer tin cậy.
- Mỗi quyết định ký yêu cầu VERIFY_PIN mới và tiêu thụ quyền ký đó; chỉ đọc hồ sơ trước đó không tạo quyền ký vô hạn.
- PIN chỉ đi từ app tới applet qua bridge tin cậy; không gửi lên backend, ghi log, lưu cấu hình hoặc nhớ PIN tự động.
- Hết lượt: khóa thao tác bảo vệ. Bản đầu không có PIN mặc định, PUK hoặc endpoint mở khóa; thu hồi và cấp thẻ mới. Không hứa khôi phục ciphertext cũ khi quên PIN.

Theo [Oracle OwnerPIN](https://docs.oracle.com/en/java/javacard/3.2/jcapi/api_classic/javacard/framework/OwnerPIN.html), trạng thái kiểm tra PIN và số lần thử có quy tắc transaction riêng; không được dùng rollback transaction để phục hồi lượt nhập sai.

### 8.3. Hồ sơ trên thẻ

| Nhóm | Dữ liệu |
|---|---|
| Identity | cardId, userId bất biến; keyVersion chỉ tăng qua rollover có proof hoặc cấp thẻ mới, không sửa bằng UPDATE_PROFILE |
| Hồ sơ đọc sau PIN | Họ tên, mã nhân viên, email, đơn vị, phiên bản schema |
| Trường chủ thẻ được sửa | Tên hiển thị, email liên hệ, đơn vị hiển thị theo chính sách |
| Trường không tạo quyền | Chức danh/đơn vị/vai trò dạng nhãn trên thẻ, nếu có |

Giới hạn đề xuất: profile tối đa 512 byte UTF-8; kiểm tra theo byte, không theo số ký tự. Thay cardId/userId phải cấp lại theo quy trình quản trị; thay khóa định kỳ tự tăng keyVersion trên cùng thẻ. Dữ liệu liên hệ được đồng bộ về backend theo API rõ ràng; lỗi đồng bộ không được biến thành thay đổi quyền.

### 8.4. Biên nhận APK đã ký

Mỗi lần ký thành công, applet lưu bản ghi mã hóa gồm:

- approvalId, releaseId, revision, action `RELEASE / ROLLBACK / REVOKE_APPROVAL`;
- packageName, versionName, versionCode, SHA-256 của APK;
- projectId, environmentId, targetDeviceId;
- descriptorHash, signCounter, cardId/keyVersion;
- thời gian/hạn được backend đưa vào nội dung ký — chỉ là giá trị đã ký, không phải thời gian do thẻ chứng thực;
- chữ ký trả về để có thể đọc lại sau lỗi truyền thông.

Dung lượng là 32 bản ghi/lô, tối đa 1.024 byte/bản ghi. V2 đã có archive có chứng thực: bridge lưu trọn lô vào PostgreSQL, backend kiểm tra chữ ký và commit rồi ký ACK gắn cardId/keyVersion/count/counter/hash cả lô. Applet kiểm tra ACK trước giải phóng; counter, PIN, khóa và hồ sơ giữ nguyên để ký tiếp, không cần cấp lại ở lần 33. Lỗi DB/mạng/ACK thì giữ lô, không ghi đè âm thầm. Xem [CARD_CONTROLS.md](docs/CARD_CONTROLS.md).

Không cho UPDATE_PROFILE hay APDU thường sửa/xóa hash hoặc quyết định đã ký. Biên nhận trên thẻ ghi nhận sự kiện ký; trạng thái còn hiệu lực/đã dùng được lấy từ backend.

### 8.5. Mã hóa dữ liệu bằng khóa dẫn xuất từ PIN

Phạm vi AES: hồ sơ và biên nhận nghiệp vụ lưu trên thẻ. Metadata công khai tối thiểu gồm cardId, public key, keyVersion, schema, salt/tham số KDF. Khóa ECDSA và PIN object được bảo vệ bằng cơ chế Key/OwnerPIN của Java Card; không chuyển khóa riêng thành chuỗi để mã hóa trong hồ sơ.

Phương án baseline cần chứng minh được trên simulator:

```text
B = PBKDF2-HMAC-SHA256(PIN_ASCII, salt_16_bytes, iterations, 32_bytes)
Kenc = first_16_bytes(HMAC-SHA256(S_card, "ReleasePass/enc/v1" || B))
Kmac = first_16_bytes(HMAC-SHA256(S_card, "ReleasePass/mac/v1" || B))
```

`S_card` là bí mật ngẫu nhiên 32 byte tạo riêng bên trong mỗi thẻ, không xuất. Đây là lựa chọn thiết kế của ReleasePass để bổ sung bí mật ngoài PIN; không phải thuật toán KDF chuẩn mới. PIN vẫn là đầu vào bắt buộc và đổi PIN làm thay đổi cả hai khóa. Chốt test vector độc lập và review cách ghép byte, encoding, độ dài ở phase 0.

- Chọn iteration count qua benchmark trên simulator, ghi vào crypto profile đã version hóa; mục tiêu UX xác thực dưới 2 giây. Không coi một con số iteration thấp là đủ để bảo vệ PIN số khi toàn bộ ảnh simulator bị trích xuất.
- Nếu simulator không đáp ứng HMAC/KDF, chọn simulator phù hợp hoặc triển khai PBKDF2 được kiểm thử theo vector chuẩn; không âm thầm thay bằng `SHA256(PIN)`.
- Mỗi bản ghi dùng AES-128-CBC, IV ngẫu nhiên 16 byte mới mỗi lần ghi, padding ISO9797 method 2; nếu API chỉ có NOPAD thì padding tường minh.
- Bảo vệ toàn vẹn bằng AES-CMAC với `Kmac` trên encoding cố định của `schemaVersion || recordType || recordId || generation || IV || ciphertext`. Hai khóa mã hóa/MAC độc lập theo domain ở trên.
- Kiểm tra MAC trước giải mã và trả lỗi chung khi hỏng dữ liệu; không trả plaintext chưa xác minh.
- Không dùng ECB, IV cố định hoặc chỉ CBC mà không có xác thực toàn vẹn.
- Khóa dẫn xuất và plaintext scratch nằm trong bộ nhớ tạm, được xóa sau phiên. Không persist PIN đầu vào hoặc B/Kenc/Kmac như field dữ liệu nghiệp vụ.
- MAC không chống được toàn bộ việc quay ngược snapshot simulator. Backend kiểm tra counter, keyVersion và trạng thái để từ chối sử dụng lại trên đường triển khai online.

PBKDF2, salt và lựa chọn chi phí có cơ sở từ [NIST SP 800-132](https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-132.pdf); tham số thực tế phải đo và ghi rõ. Simulator không tạo ra cam kết bảo mật phần cứng cho `S_card`.

### 8.6. Đổi PIN và mã hóa lại

1. Xác thực PIN cũ; lấy khóa cũ trong RAM.
2. Kiểm tra PIN mới và xác nhận phía app; tạo salt mới, dẫn xuất khóa mới.
3. Tạm khóa cập nhật/duyệt. Giải mã, kiểm tra và mã hóa lại **toàn bộ** profile và biên nhận vào vùng shadow bằng IV mới.
4. Kiểm tra lại vùng shadow. Khi chưa hoàn tất, vùng hiện hành vẫn dùng PIN cũ.
5. Trong transaction nhỏ, đồng thời cập nhật OwnerPIN, salt/KDF metadata và con trỏ active generation. Không đưa tất cả ciphertext vào transaction buffer.
6. Commit thành công mới xóa khóa tạm, kết thúc phiên và yêu cầu PIN mới. Dọn vùng cũ an toàn sau commit, có thể tiếp tục sau reset.

Phải đo transaction capacity và xác minh hành vi `OwnerPIN.update` trên runtime được chọn. Reset/mất điện tại bất kỳ bước nào chỉ được cho ra một trong hai trạng thái nhất quán: PIN cũ + dữ liệu cũ, hoặc PIN mới + dữ liệu mới. Không được PIN mới nhưng ciphertext còn khóa cũ. Vùng shadow đòi hỏi bộ nhớ xấp xỉ gấp đôi dữ liệu nghiệp vụ; nếu không đủ phải giảm capacity trước khi chốt spec kỹ thuật.

### 8.7. Ký ECDSA và khả năng phục hồi

- Thuật toán: ECDSA P-256 với SHA-256, API mục tiêu `Signature.ALG_ECDSA_SHA_256`.
- Applet nhận descriptor đầy đủ, tự hash và ký; không chỉ ký một hash không được kiểm tra cấu trúc do host tùy ý gửi.
- Ký `signingInputBytes` có domain, signCounter và descriptor đầy đủ như mục 10.1; counter do thẻ sinh cũng phải nằm trong chữ ký, không tin một counter trả ngoài chữ ký. Khi sử dụng API SHA-256 tích hợp không tự hash trước rồi lại SHA-256 lần nữa.
- Wire format chữ ký: ASN.1 DER `(r,s)`; backend/runner dùng đúng định dạng, không mặc định chữ ký luôn dài 64 byte.
- Chuẩn bị chữ ký và biên nhận trong RAM; lưu bền vững biên nhận, counter và dấu idempotency trước khi trả thành công. Nếu ghi thất bại thì không trả một chữ ký được coi là đã hoàn tất.
- Retry cùng challengeId + descriptorHash trả lại đúng chữ ký đã lưu; cùng challengeId nhưng nội dung khác bị từ chối. Challenge mới tăng signCounter bền vững; không wrap counter.
- Khi backend nhận chữ ký sau khi challenge hết hạn, giữ dấu vết nhưng không tạo quyền cài. Biên nhận trên thẻ có thể tồn tại mà không có approval có hiệu lực.

Oracle mô tả [ECDSA với SHA-256 và encoding chữ ký](https://docs.oracle.com/en/java/javacard/3.2/jcapi/api_classic/javacard/security/Signature.html). Phải thử thực tế các thuật toán trên runtime, không chỉ dựa vào việc SDK có hằng số API.

## 9. Giao thức APDU

### 9.1. Bộ lệnh đề xuất

CLA proprietary demo: `0x80`; AID, INS chính thức và protocolVersion được đóng băng sau phase 0.

| INS | Lệnh | Điều kiện | Dữ liệu / kết quả |
|---|---|---|---|
| `0x10` | GET_INFO | Đã SELECT | protocol/capabilities, cardId, keyVersion, PIN retries, capacity |
| `0x11` | GET_PUBLIC_KEY | Đã cá nhân hóa | Public key P-256 và fingerprint liên quan |
| `0x14` | GET_PIN_GENERATION | Đã cá nhân hóa | Bộ đếm đổi PIN bền vững 4 byte |
| `0x20` | VERIFY_PIN | Chưa bị khóa | PIN; mở phiên tạm và quyền ký một quyết định |
| `0x21` | LOGOUT | Đã SELECT | Xóa xác thực, khóa tạm, quyền ký |
| `0x22` | CHANGE_PIN | PIN cũ được xác thực trong thao tác | PIN cũ/mới theo encoding đã chốt; tái mã hóa |
| `0x30` | READ_PROFILE | PIN hợp lệ | Hồ sơ đã giải mã, schemaVersion |
| `0x31` | UPDATE_PROFILE | PIN hợp lệ | Chỉ trường được phép, kiểm tra kích thước/schema |
| `0x40` | SIGN_DECISION | PIN mới xác thực + challenge backend hợp lệ | Extended APDU chứa descriptor và chứng thực backend; trả signature/counter/receiptId |
| `0x41` | LIST_RECEIPTS | PIN hợp lệ | Phân trang các biên nhận |
| `0x42` | READ_RECEIPT | PIN hợp lệ | Chi tiết và chữ ký đã lưu; hỗ trợ retry sau mất response |
| `0x70` | PERSONALIZE | Chế độ cấp ban đầu có kiểm soát | Liên kết định danh, PIN, backend trust key; không dùng lại sau activation |
| `0x71` | ROTATE_KEY | PIN mới xác thực + ticket backend đúng card/user/phiên bản/khóa cũ | Sinh cặp khóa trong slot dự phòng, chuyển atomic và lưu proof bằng khóa cũ/mới |
| `0x72` | GET_ROTATION_PROOF | PIN hợp lệ | Đọc proof bền vững để khôi phục mất phản hồi, không tạo thêm khóa |
| `0x74` | PIN_STATE_PROOF | PIN mới xác thực và ticket backend | Ký nonce/login/card/user và bộ đếm đổi PIN để backend ghi nhận kỳ PIN mới |

SELECT dùng lệnh chuẩn với AID, không dùng CLA `0x80`. READ/UPDATE chỉ giải mã/mã hóa bên trong applet; không xuất AES key.

### 9.2. Extended APDU và giới hạn

- Applet implements `javacardx.apdu.ExtendedLength`.
- Giới hạn payload của giao thức ReleasePass đề xuất 4.096 byte, bao gồm envelope backend; đây là giới hạn sản phẩm, không phải tuyên bố giới hạn chung của APDU.
- Nhận đủ dữ liệu bằng `setIncomingAndReceive()` và lặp `receiveBytes()`, sử dụng `getIncomingLength()`/`getOffsetCdata()`; không hardcode offset của short APDU.
- Không gửi toàn bộ APK lên thẻ. Chỉ gửi descriptor gồm hash APK và metadata ràng buộc.
- Kiểm tra field thiếu, trùng, thứ tự sai, overflow độ dài, UTF-8 lỗi, enum sai và nội dung bị cắt.
- Extended APDU phải đi qua app → bridge → Windows PC/SC → Oracle Reader → Oracle Simulator. Kiểm tra payload lớn hơn 255 byte, dữ liệu đến nhiều chunk, protocol T=1 và giới hạn Lc/Le của driver. Bài hiện tại đã truyền và hash đúng payload 4.096 byte.

Xem [Oracle: tạo applet nhận Extended APDU](https://docs.oracle.com/en/java/javacard/3.1/guide/creating-applet-that-can-send-and-receive-extended-length-apdus.html). Vòng nhận dữ liệu vẫn cần thiết dù một lệnh có Lc lớn.

### 9.3. Status word

| SW | Ý nghĩa ReleasePass |
|---|---|
| `9000` | Lệnh thẻ thành công; chưa đồng nghĩa được backend duyệt hoặc đã cài |
| `63Cx` | Sai PIN, còn x lần; khi x = 0 đã hết lượt |
| `6983` | PIN đã khóa |
| `6982` | Chưa đáp ứng xác thực/quyền bảo vệ |
| `6985` | Trạng thái không cho phép, challenge không phù hợp hoặc lỗi toàn vẹn |
| `6700` | Sai độ dài APDU |
| `6A80` | Dữ liệu sai schema/giá trị |
| `6A82` | Không tìm thấy đối tượng |
| `6A84` | Không đủ dung lượng |
| `6D00` / `6E00` | INS / CLA không hỗ trợ |

Đây là ánh xạ giao thức đề xuất, cần thống nhất test vector cho cả applet và bridge. Response lỗi không chứa PIN hoặc plaintext nhạy cảm.

## 10. Nội dung được ký và challenge

### 10.1. Descriptor bất biến

Đề xuất encoding TLV nhị phân có schema v1, tag 2 byte big-endian, length 2 byte big-endian, sắp tag tăng dần, không trùng, không có field thừa. UUID dạng 16 byte, hash dạng 32 byte, số không dấu big-endian, chuỗi UTF-8 không tự chuẩn hóa lại sau khi đã encode. Backend tạo duy nhất một byte sequence và các bên ký/xác minh đúng byte sequence đó.

| Trường | Mục đích |
|---|---|
| domain = `ReleasePass/Decision/v1`, schemaVersion | Ngăn dùng chữ ký cho giao thức khác |
| action = RELEASE / ROLLBACK / REVOKE_APPROVAL | Không dùng chữ ký release làm quyền rollback hoặc hủy |
| challengeId, approvalId, nonce 32 byte | Ràng buộc phiên ký và chống tái gửi tạo quyền mới |
| requestId, releaseId, revision | Định danh yêu cầu và nội dung bất biến |
| projectId, artifactId, packageName | Đúng dự án và ứng dụng |
| versionName, versionCode, apkSha256, apkSize, apkCertificateSha256 | Đúng APK sau khi đã ký Android |
| environmentId, targetDeviceId | Ngăn dùng duyệt cho đích khác |
| requesterId, approverId, cardId, keyVersion | Ràng buộc người và khóa duyệt |
| issuedAt, expiresAt | Thời gian UTC từ backend, tính bằng epoch seconds |
| fromDeploymentId | Bắt buộc với ROLLBACK; bản cài hiện tại phải khớp |
| approvalToRevokeId, reasonHash | Bắt buộc tương ứng khi ký hủy; lý do đầy đủ lưu backend |

Các field định danh chuẩn dùng UUID. Chuỗi packageName tối đa 255 byte, versionName tối đa 64 byte; descriptor/envelope tổng cộng tối đa 4.096 byte. Chốt bảng tag, fixed/variable length và các trường bắt buộc theo action thành tài liệu wire protocol ở phase 0, trước khi hai nhóm viết parser riêng.

Applet tạo đầu vào ký có cấu trúc cố định:

```text
signingInputBytes = ASCII("ReleasePass/CardSignature/v1")
                   || uint64_be(signCounter)
                   || uint32_be(length(descriptorBytes))
                   || descriptorBytes
signatureDER = ECDSA_P256_SHA256(cardPrivateKey, signingInputBytes)
```

signCounter là số 8 byte do applet tăng bền vững, không phải field do host chọn; hết miền giá trị thì từ chối ký và cấp khóa mới. Backend và runner dựng lại đúng input này khi xác minh. Backend lưu cả descriptorBytes và signingInputBytes; counter đã chấp nhận tăng đơn điệu cho từng card/keyVersion, ngoại trừ retry idempotent của kết quả đã nhận. Nếu một kết quả ký đến trễ với counter thấp hơn thì từ chối, yêu cầu ký lại, không bỏ qua kiểm tra counter để thuận tiện UX.

Thời hạn đề xuất: challenge ký 5 phút; lượt duyệt cài 30 phút tính từ issuedAt. Backend phải kiểm tra cả hạn challenge lẫn hạn approval tại lúc hoàn tất ký. Không gia hạn bằng cách sửa expiresAt sau khi ký.

### 10.2. Chứng thực challenge từ backend

- Backend chỉ tạo challenge cho yêu cầu đang chờ, đúng Approver, thẻ ACTIVE và revision chưa thay đổi.
- Backend ký envelope có domain riêng `ReleasePass/Challenge/v1`, descriptorHash, challengeId, cardId và keyVersion bằng khóa backend; public key kiểm tra đã được nạp khi cấp thẻ.
- Applet kiểm tra chữ ký backend, tính lại descriptorHash, đối chiếu định danh trên thẻ, schema và action trước khi ký.
- Applet không kiểm tra được “bây giờ đã quá expiresAt hay chưa” khi không có clock; backend luôn kiểm tra lúc nhận kết quả và commit.
- signCounter bền vững và challengeId idempotent trên thẻ giúp theo dõi replay. Quyền một lần vẫn do database backend thực thi; một chữ ký hợp lệ tự nó không chứng minh còn hiệu lực.
- Applet không có màn hình tin cậy: chủ thẻ phải tin app/bridge hiển thị đúng nội dung. Demo phải nêu rõ giới hạn này.

## 11. Các luồng nghiệp vụ

### 11.1. Tạo và duyệt phát hành

1. Developer upload APK đã được ký Android.
2. Backend đọc file thực tế, tính SHA-256, trích metadata và xác minh chữ ký APK/certificate theo policy.
3. Developer tạo yêu cầu, chọn môi trường/emulator và gửi duyệt; backend đóng băng snapshot/revision.
4. Approver mở yêu cầu trên web/app, xem nội dung và yêu cầu challenge.
5. App tải descriptor từ backend, hiển thị đúng nội dung, xác thực PIN và gửi SIGN_DECISION bằng Extended APDU.
6. Applet kiểm tra challenge, ký, lưu biên nhận mã hóa rồi trả chữ ký/counter.
7. Backend xác minh bằng public key trong registry, kiểm tra quyền/thẻ/challenge/revision/counter; lưu Approval ISSUED và audit trong transaction.
8. UI cập nhật APPROVED. Nếu backend từ chối, UI hiển thị “thẻ đã ký nhưng chưa có lượt duyệt hợp lệ”, không cho cài.

### 11.2. Cài APK có kiểm soát

1. Operator chọn lượt duyệt và Runner đã đăng ký; backend kiểm tra sơ bộ, tạo PREPARED và khóa nghiệp vụ device.
2. Runner tải file từ kho bất biến vào vùng staging riêng, không cho người dùng sửa. Kiểm tra lại SHA-256 **của toàn bộ file**, package/version/certificate và chữ ký descriptor bằng public key đúng phiên bản.
3. Đối chiếu targetDeviceId, môi trường, hiện trạng package và điều kiện version. Không có lỗi thì xin `commit` online.
4. Trong transaction có khóa/CAS: backend kiểm tra lại approval = ISSUED, chưa hết hạn, chưa bị hủy, card ACTIVE, Approver vẫn có quyền, revision/hash/đích đúng và device không có job xung đột; chuyển Approval thành CONSUMED và Deployment thành STARTED.
5. Backend trả lệnh cho đúng runner/job/device. Nếu response bị mất, runner truy vấn cùng deploymentId; không tạo job hoặc tự chạy ADB lần thứ hai.
6. Chỉ sau xác nhận STARTED, runner cài đúng file staging đã kiểm tra qua ADB vào serial đã đăng ký. Không dựng câu lệnh shell bằng filename/người dùng; dùng danh sách argument và đường dẫn do hệ thống kiểm soát.
7. Runner đọc kết quả, kiểm tra package/versionCode và hash APK đã cài bằng cơ chế đối soát được thử trên emulator. Bản đầu chỉ hỗ trợ một APK nguyên khối, không split APK.
8. Backend ghi SUCCEEDED/FAILED; khi chưa thể kết luận thì UNKNOWN và đối soát. Dashboard lấy trạng thái backend làm nguồn.

Vùng staging cần chặn ghi giữa lúc hash và lúc ADB đọc file để giảm rủi ro thay file sau kiểm tra. Với APK nguyên khối, có thể đối soát base.apk của package từ emulator và so hash; khả năng truy cập phải được chứng minh trên image demo ở phase 1.

**Quy tắc thất bại:** nếu đã commit nhưng ADB lỗi, lượt duyệt vẫn CONSUMED. Muốn thử lại cần lượt duyệt mới. Hệ thống bảo đảm một lần cấp quyền bắt đầu trên backend; không tuyên bố transaction phân tán “exactly once” giữa database và Android Package Manager.

### 11.3. Từ chối, hủy duyệt và thu hồi thẻ

- **Từ chối:** Approver từ chối yêu cầu chờ duyệt, bắt buộc lý do, lưu audit; không tạo lượt cài.
- **Rút yêu cầu:** Requester rút bản đang chờ; challenge đang mở bị backend vô hiệu hóa.
- **Hủy duyệt thường:** chủ lượt duyệt dùng thẻ ký `REVOKE_APPROVAL` chứa approvalToRevokeId, hash descriptor gốc và reasonHash; backend kiểm tra rồi chuyển ISSUED → REVOKED.
- **Hủy khẩn cấp:** Administrator có quyền hủy server-side với lý do rõ ràng, không cần thẻ đã mất/đã khóa; không được tạo chữ ký duyệt giả.
- **Thu hồi thẻ:** backend đánh dấu REVOKED tức thì, vô hiệu challenge và mọi lượt duyệt chưa dùng thuộc card/keyVersion. Không cần truy cập vật lý thẻ để có hiệu lực trên đường triển khai online.
- Registry giữ public key và chữ ký cũ để audit. Mất thẻ thì cấp key pair mới; không sao chép khóa riêng cũ.
- Hủy/thu hồi và commit phải dùng khóa/transaction nhất quán. Nếu hủy thắng, commit bị chặn. Nếu commit đã thắng, API trả “đã bắt đầu”; có thể yêu cầu dừng theo best effort nhưng không cam kết ngăn cài. Cần rollback riêng nếu đã cài thành công.

### 11.4. Rollback

1. Chọn một deployment SUCCEEDED trước đó của cùng package/môi trường/đích và artifact vẫn còn nguyên trong kho.
2. Tạo request action ROLLBACK với lý do, fromDeploymentId hiện hành và hash APK mục tiêu.
3. Approver ký riêng qua thẻ; không dùng lại approval của lần phát hành cũ.
4. Backend/runner áp dụng cùng toàn bộ kiểm tra chữ ký/hash/trạng thái một lần.
5. Trước commit và trước cài kiểm tra phiên bản hiện hành vẫn khớp fromDeploymentId; nếu đã thay đổi thì yêu cầu duyệt lại, không rollback nhầm nền.
6. Runner dùng phương án downgrade đã chứng minh được trên emulator, sau đó kiểm tra phiên bản/hash và ghi deployment mới action ROLLBACK.

ADB có tùy chọn `-d`, nhưng [tài liệu AOSP](https://android.googlesource.com/platform/packages/modules/adb/+/refs/heads/main/docs/user/adb.1.md) nêu giới hạn downgrade cho debuggable packages. Vì vậy demo chọn APK debug tương thích và emulator image đã kiểm chứng; không hứa rollback APK release bất kỳ chỉ bằng `adb install -r -d`. Không tự gỡ app để né lỗi vì có thể mất dữ liệu; nếu cần phương án uninstall/reinstall thì phải là luồng riêng có phê duyệt rủi ro dữ liệu.

## 12. Yêu cầu phi chức năng

- Backend là nguồn trạng thái hiệu lực; applet là nguồn chữ ký và dữ liệu đã ký tại thời điểm thao tác.
- Fail closed: không đọc được registry, backend offline, không xác minh được chữ ký/hash hoặc chưa rõ trạng thái thì không bắt đầu cài.
- Timestamp lưu UTC ở backend; giao diện chuyển sang giờ người dùng.
- Mật khẩu tài khoản được hash theo thư viện chuẩn; PIN thẻ không đi vào cơ sở dữ liệu.
- Phiên đăng nhập/runner có hạn và quyền riêng; bridge chỉ phục vụ client được phép.
- CorrelationId xuyên web → backend → bridge/runner. Log không chứa PIN, khóa, access token hoặc toàn bộ APDU nhạy cảm.
- Mục tiêu demo ban đầu: xác thực/đọc hồ sơ dưới 2 giây; ký dưới 3 giây trên máy chuẩn đã ghi cấu hình. Upload và ADB có tiến độ/timeout riêng, không dùng SLA ký cho việc cài.
- Backup database và kho APK đồng bộ; không khôi phục bản database cũ rồi tự cho approval đã dùng trở lại ISSUED. Có quy trình đối soát hoặc vô hiệu toàn bộ quyền tồn đọng sau phục hồi.
- Khởi động lại hệ thống phải khôi phục trạng thái khóa PIN, dữ liệu mã hóa, thẻ và quyền đã tiêu thụ. Phase 1 đã kiểm chứng identity/khóa/PIN/counter trên Oracle, dữ liệu mã hóa và quyền phát hành được bổ sung theo phase 3–5. Áp dụng gate lưu trạng thái ở mục 2.3.

## 13. Kế hoạch theo phase

Thời lượng dưới đây là gợi ý cho một nhóm nhỏ, không phải cam kết. Các nhóm web/app chỉ thực hiện phần được giao; tài liệu này không yêu cầu viết giao diện ngay.

### Phase 0 — Chốt phạm vi và hợp đồng tích hợp

**Cần làm:**

- Xác nhận app desktop/mobile, ai phụ trách backend/applet/bridge/runner và nhóm UI.
- Dùng Oracle Tools + Simulator 26.0, driver Oracle PC/SC và VS Code. Chốt API/target, JDK applet/host và Android image/ADB theo báo cáo capability.
- Chốt RBAC, self-approval, thời hạn, PIN retries, capacity thẻ và chính sách một lần thất bại.
- Hoàn thiện ERD, state machine, API schema, bảng tag TLV/APDU, key encoding/signature DER, enrollment trust và crypto profile.
- Chuẩn bị APK v1/v2 cùng package/signing identity, một file bị sửa, tài khoản của các vai trò, emulator đã đăng ký.

**Web/app cần làm:** thống nhất danh sách màn hình, navigation, trạng thái/loading/error, DTO và hợp đồng gọi bridge; chưa cần nối thẻ thật để thiết kế màn hình.

**Đầu ra / đạt phase:** spec được thống nhất, API/protocol version đầu tiên, mock dữ liệu và danh sách test. Không còn mơ hồ “một lượt duyệt dùng cho bao nhiêu lần/đích”. Gợi ý 2–3 ngày.

### Phase 1 — Chứng minh khả năng kỹ thuật trước UI

**Cần làm:**

- Build/convert applet bằng Oracle Tools, nạp vào Oracle Simulator và trao đổi SELECT/APDU qua Windows PC/SC từ bridge/CLI.
- Thử ECDSA P-256/SHA-256, sinh khóa trên applet, public key export, backend verifier và chữ ký DER trên đúng chip profile đã chọn; không thay việc ký trong applet bằng Java crypto ở host.
- Thử AES-CBC/CMAC, HMAC/PBKDF2, RNG, bộ nhớ persistent/transient và transaction capacity; benchmark KDF.
- Gửi Extended APDU qua Windows PC/SC/Oracle Reader/Oracle Simulator, nhận nhiều chunk và kiểm tra payload đến 4.096 byte. Ghi rõ protocol và giới hạn driver.
- Dùng runner thử cài v1 → v2 → quay về v1 trên emulator; chứng minh kiểm tra hash APK sau cài và ghi lại các giới hạn downgrade.
- Kiểm tra riêng reset/deselect, ngắt/kết nối lại và dừng/chạy lại Oracle. Đối chiếu PIN retries, khóa ký/public key và counter. Kiểm tra dữ liệu mã hóa và signCounter nghiệp vụ khi triển khai các phase tương ứng.
- Thử các lỗi chưa có đầu đọc, reader có nhưng chưa có thẻ, sai AID/applet chưa chạy và client khác đang giữ kênh. Kiểm tra app xóa phiên khi mất thẻ và không tự gửi lại lệnh ký/PIN.

**Web/app cần làm:** dựng khung màn hình và dùng mock API nếu nhóm UI triển khai song song; chưa lấy UI làm bằng chứng thuật toán đã hoạt động.

**Đầu ra / đạt phase** gồm báo cáo capability/benchmark trên Oracle, cấu hình SDK/target đã pin, demo APDU qua PC/SC và kiểm chứng cài v1 → v2 → v1 trên emulator. Báo cáo có kết luận riêng cho crypto, Extended APDU và lưu trạng thái. Gợi ý 3–5 ngày.

### Phase 2 — Nền quản trị và vòng đời thẻ

**Cần làm:**

- Backend đăng nhập, RBAC theo dự án, registry thẻ, enrollment và audit cơ bản.
- Applet personalisation, sinh key pair, proof of possession, PIN/retry/block/logout.
- Bridge quản lý đầu đọc PC/SC, sự kiện có/mất thẻ, kết nối/phiên, GET_INFO và lỗi APDU; tách role admin cấp thẻ. Mất thẻ đóng phiên, reconnect không tự khôi phục quyền đã nhập PIN.
- Thu hồi/cấp lại thẻ; giữ khóa công khai lịch sử; chặn thẻ không ACTIVE.

**Web cần làm:** màn hình tài khoản, thành viên/quyền, danh sách/chi tiết/cấp/thu hồi thẻ.

**App cần làm** gồm đăng nhập, chọn đầu đọc PC/SC, nhận có/rút thẻ, kết nối applet Oracle, cấp thẻ, nhập PIN, số lượt còn lại, trạng thái khóa và logout.

**Đầu ra / đạt phase:** admin cấp được thẻ cho A, B không dùng thẻ A dưới tài khoản B; sai PIN 3 lần bị khóa sau reset; thu hồi chặn mọi ký/commit online mới. Gợi ý 4–6 ngày.

### Phase 3 — Hồ sơ mã hóa, biên nhận và đổi PIN

**Cần làm:**

- READ/UPDATE_PROFILE có kiểm soát, encoding UTF-8 và ràng buộc immutable identity.
- PBKDF2/key separation, AES-CBC/CMAC, salt/IV, xóa khóa tạm.
- Storage biên nhận có giới hạn; vùng shadow và transaction đổi PIN.
- Test sai MAC, sửa ciphertext, đầy bộ nhớ và reset tại các điểm trước/trong/sau commit đổi PIN.

**Web cần làm:** hiển thị hồ sơ đã đồng bộ, trạng thái đồng bộ và lịch sử cập nhật theo quyền.

**App cần làm:** đọc/sửa hồ sơ, đổi PIN có tiến độ và xác thực lại, xem lịch sử biên nhận.

**Đầu ra / đạt phase:** dữ liệu nghiệp vụ không persist dạng rõ; PIN cũ không dùng được sau đổi; PIN mới đọc đúng profile và toàn bộ biên nhận; mất điện không làm hỏng thế hệ dữ liệu đang dùng. Gợi ý 4–6 ngày.

### Phase 4 — Kho APK, yêu cầu phát hành và ký duyệt

**Cần làm:**

- Upload bất biến, tính hash server-side, trích/kiểm tra metadata và APK signing certificate.
- Workflow yêu cầu và revision, phân công Approver, reject/withdraw.
- Challenge backend có chữ ký, descriptor TLV, SIGN_DECISION extended, signCounter/idempotency, lưu biên nhận.
- Backend xác minh chữ ký và tạo Approval ISSUED; kiểm tra race khi request đã bị rút/thẻ bị thu hồi.

**Web cần làm:** kho APK, tạo/chi tiết yêu cầu, danh sách chờ duyệt, chuyển sang app ký, hiển thị chứng cứ và lỗi.

**App cần làm:** xem bản mô tả đúng bytes, xác thực lại PIN, ký và gửi kết quả, khôi phục gửi kết quả sau mất response.

**Đầu ra / đạt phase:** duyệt đúng APK tạo quyền hợp lệ; sửa một byte descriptor/APK hoặc đổi public key làm xác minh thất bại; retry không tạo hai approval. Gợi ý 5–7 ngày.

### Phase 5 — Deployment có kiểm soát và quyền một lần

**Cần làm:**

- Registry runner/device, staging bất biến, verifier độc lập ở runner.
- PREPARE/COMMIT, transaction tiêu thụ approval, khóa theo device.
- ADB gọi đúng serial/file, đối soát sau cài, report kết quả, phục hồi UNKNOWN.
- Test đồng thời hai request commit, file bị thay sau duyệt, hết hạn, backend offline, runner crash sau commit và report trùng.

**Web cần làm:** preflight, trạng thái job, log, phiên bản hiện hành và lý do không được cài.

**App cần làm:** chọn đích đã đăng ký, gọi runner, tiến độ và phục hồi trạng thái khi mở lại app; không có nút cài bỏ qua kiểm tra.

**Đầu ra / đạt phase:** đúng chữ ký + đúng file + đúng đích + approval còn hiệu lực mới bắt đầu ADB; hai commit đồng thời chỉ một thành công; lỗi cài không khôi phục quyền cũ. Gợi ý 4–6 ngày.

### Phase 6 — Hủy duyệt, rollback và tra cứu đầy đủ

**Cần làm:**

- Ký REVOKE_APPROVAL và hủy khẩn cấp; kiểm thử race với COMMIT.
- Yêu cầu ROLLBACK riêng, fromDeploymentId và kiểm tra current state.
- Lịch sử liên kết User → Card → Request → Approval → Deployment; export và phân quyền Auditor.
- Vô hiệu quyền chưa dùng khi thẻ/quyền người duyệt bị thu hồi.

**Web cần làm:** hủy duyệt, tạo/duyệt rollback, timeline, bộ lọc và xuất báo cáo.

**App cần làm:** ký hủy và rollback, trình bày rõ phiên bản từ/đến, đọc biên nhận và đối chiếu backend.

**Đầu ra / đạt phase:** hủy trước commit chặn được cài; rollback dùng approvalId mới và APK cũ đúng hash; truy vết đủ ai duyệt, khóa nào, file nào, cài lên đâu và kết quả. Gợi ý 3–5 ngày.

### Phase 7 — Tích hợp, nghiệm thu và bàn giao

Trạng thái bản lab: đã có demo và bằng chứng trong [PHASE7.md](docs/PHASE7.md). Các ca backend/applet/runner và luồng handler demo đã kiểm tra; chưa khẳng định toàn bộ ma trận đã chạy qua web/app sản phẩm hoặc môi trường máy sạch khác.

**Cần làm:**

- Chạy ma trận ở mục 14 qua web/app thật, không chỉ unit test.
- Test restart, reset thẻ, mất mạng, timeout, phân quyền trái phép, bridge origin/token và không lộ PIN trong log.
- Review threat model, phạm vi cưỡng chế ADB, giới hạn giả lập và downgrade; sửa tài liệu theo cấu hình thật.
- Viết hướng dẫn cài môi trường, chạy demo, reset dữ liệu demo an toàn, backup/restore và xử lý UNKNOWN.
- Bàn giao source từng module, API/wire protocol, bộ APK demo, test report và kịch bản trình bày.

**Web/app cần làm:** sửa lỗi tích hợp, hoàn thiện thông báo trạng thái, kiểm tra nút theo quyền và trải nghiệm lỗi; không bổ sung tính năng ngoài spec nếu chưa thống nhất.

**Đầu ra / đạt phase:** chạy được toàn bộ kịch bản demo và ca âm bắt buộc từ môi trường sạch; nhóm khác có thể dựng lại từ hướng dẫn. Gợi ý 3–5 ngày.

Thứ tự phụ thuộc: 0 → 1 → 2 → 3 → 4 → 5 → 6 → 7. Sau phase 0, nhóm UI có thể dùng mock theo hợp đồng; capability gate phase 1 phải qua trước khi chốt triển khai crypto/rollback.

## 14. Ma trận nghiệm thu tối thiểu

| ID | Tình huống | Kết quả bắt buộc |
|---|---|---|
| T01 | Cấp thẻ và xác thực đúng PIN | Thẻ ACTIVE, public key liên kết đúng user, đọc hồ sơ thành công |
| T02 | Sai PIN liên tiếp đến giới hạn rồi reset thẻ trên cùng instance | Thẻ vẫn khóa, không đọc dữ liệu bảo vệ hoặc ký |
| T03 | Chưa PIN gọi READ/UPDATE/SIGN | Bị từ chối, không thay dữ liệu/counter ký |
| T04 | Sửa hồ sơ bằng UPDATE_PROFILE | Trường cho phép đổi đúng; userId/cardId/role không đổi |
| T05 | Đổi PIN khi đã có nhiều biên nhận | PIN mới giải mã đúng tất cả; PIN cũ thất bại |
| T06 | Reset tại các điểm đổi PIN | Chỉ còn cặp PIN/dữ liệu cũ hoặc mới nhất quán |
| T07 | Sửa IV/ciphertext/tag | Lỗi toàn vẹn, không trả plaintext |
| T08 | Extended APDU >255 byte qua PC/SC/Oracle Reader/Oracle Simulator, nhiều chunk | Nhận đủ, ký đúng, verifier độc lập xác minh được |
| T09 | Descriptor bị cắt/trùng tag/overflow | Từ chối, không tạo chữ ký hoặc approval hợp lệ |
| T10 | Developer tự duyệt hoặc dùng thẻ người khác | Backend từ chối ở challenge/complete/commit phù hợp |
| T11 | Chữ ký sai hoặc public key tự thay | Không tạo quyền cài |
| T12 | Thay APK sau ký hoặc đổi version/package/đích | Không bắt đầu ADB |
| T13 | Approval hết hạn, bị hủy, thẻ bị thu hồi hoặc mất quyền | Commit bị từ chối dù chữ ký vẫn đúng về toán học |
| T14 | Hai commit đồng thời cùng approval | Một STARTED duy nhất; request còn lại bị từ chối/trả cùng job nếu idempotent |
| T15 | Dùng lại approval đã CONSUMED | Không tạo lần cài thứ hai |
| T16 | ADB lỗi sau commit | Giữ UNKNOWN khi chưa xác định package manager đã cài hay chưa; xác định thất bại thì FAILED, quyền vẫn CONSUMED; thử lại cần duyệt mới |
| T17 | Runner crash/mất report sau commit | UNKNOWN, không tự cài lại; đối soát trước thao tác tiếp |
| T18 | Hủy duyệt đua với commit | Kết quả tuân theo transaction thắng; audit ghi rõ thứ tự |
| T19 | Rollback bằng approval release cũ | Bị từ chối |
| T20 | Rollback có chữ ký riêng, current state đúng | Cài APK mục tiêu, ghi deployment ROLLBACK mới |
| T21 | Current state thay sau khi ký rollback | VERSION_CONFLICT, không cài |
| T22 | Thẻ đầy / mất response ký | Không ghi đè âm thầm; retry đọc đúng receipt hoặc lỗi rõ ràng |
| T23 | Backend offline hoặc trạng thái không rõ | Không bắt đầu cài |
| T24 | Người không có quyền đọc audit/export | Bị từ chối; log không chứa PIN/token/khóa |
| T25 | Audit chữ ký từ thẻ đã thu hồi | Vẫn xác minh được lịch sử; không tạo quyền mới |
| T26 | Driver được Windows nhận, Oracle runtime chưa chạy | Hiển thị thiếu thẻ/applet theo lỗi thực tế |
| T27 | Bridge tìm đầu đọc, kết nối thẻ và SELECT đúng AID qua PC/SC | Đọc đúng cardId/keyVersion/capabilities; không nhận diện chủ thẻ chỉ bằng tên reader/ATR |
| T28 | Rút thẻ/mất kênh trong phiên đã xác thực rồi kết nối lại | App hủy phiên và yêu cầu PIN mới; không tự retry ký hoặc giảm thêm lượt PIN do retry tự động |
| T29 | Hai client cùng truy cập đầu đọc | Bridge tuần tự hóa thao tác hoặc trả lỗi bận; không chia sẻ nhầm phiên xác thực |
| T30 | Dừng/chạy lại Oracle bằng cùng ảnh NVM | Giữ dữ liệu/khóa/retries/counter theo mục 2.3 |
| T31 | Applet/Extended APDU lỗi trên PC/SC/Oracle | Báo lỗi tích hợp và xử lý tương thích theo kết quả thực tế |

## 15. Kịch bản demo đề xuất

1. Khởi động Oracle runtime, backend và bridge. App chọn Oracle Reader và SELECT applet. Admin tạo Developer A, Approver B, Operator C và cấp thẻ B.
2. B xác thực, đọc/sửa hồ sơ, đổi PIN; kiểm tra lại các dữ liệu trên thẻ.
3. A upload APK v1, tạo yêu cầu; B dùng thẻ ký; C cài lên emulator.
4. Thử dùng lại cùng lượt duyệt: hệ thống chặn.
5. Tạo v2, ký; thay file cục bộ một byte: hệ thống chặn hash mismatch.
6. Dùng file v2 nguyên vẹn và một lượt duyệt còn hiệu lực để cài thành công.
7. Tạo một lượt duyệt khác rồi ký hủy; thử cài và quan sát bị chặn.
8. Tạo rollback v2 → v1, B ký ROLLBACK riêng, C thực hiện và xem lịch sử.
9. Thu hồi thẻ B; thử hoàn tất challenge/cài bằng quyền chưa dùng của thẻ đó và quan sát bị chặn.
10. Dùng thẻ demo phụ để nhập sai PIN đến khóa, tránh làm gián đoạn các bước trước.

## 16. Phân chia công việc bàn giao cho từng nhóm

| Nhóm | Những gì cần thực hiện |
|---|---|
| Java Card | Applet chạy trên Oracle, SDK/target, crypto/storage/PIN, APDU/ExtendedLength, enrollment/signing/receipts, test reset/đổi PIN và persistence |
| Backend | Auth/RBAC, card registry, artifact metadata/hash, workflow/challenge/verifier, trạng thái một lần, audit và API |
| Bridge / Runner | Windows PC/SC/Oracle Reader, có/rút thẻ và phiên APDU tới Oracle, xác minh/hash/staging, ADB, đối soát, phục hồi UNKNOWN |
| Web — nhóm khác triển khai | Các chức năng WEB-01…WEB-14, màn hình theo vai trò, API integration và cập nhật trạng thái |
| App — nhóm khác triển khai | Các chức năng APP-01…APP-13, PIN/profile/signing, bridge integration và theo dõi cài đặt |
| Kiểm thử / tích hợp | Test vector liên nền tảng, APK v1/v2, ma trận nghiệm thu, môi trường dựng lại được và demo |

Ưu tiên không cắt khỏi bản đầu: PIN/retry, mã hóa và đổi PIN nhất quán, khóa ký trên thẻ, Extended APDU, xác minh chữ ký/hash thực tế, quyền một lần, thu hồi/hủy, rollback duyệt riêng và audit. Có thể để sau: nhiều cấp duyệt, nhiều thiết bị mỗi approval, thẻ vật lý, deploy website thật, split APK/AAB, archive thẻ và audit WORM.

## Khôi phục PIN quản trị (bổ sung 14/12/2026)

Thẻ tạo từ applet có khôi phục PIN bổ sung capsule mã hóa cặp khóa dữ liệu, được bảo vệ bằng khóa riêng dẫn xuất từ bí mật nội bộ của từng thẻ. Admin có thể đặt lại PIN mới đúng 6 số trên cùng thẻ khi quên hoặc nhập sai bị khóa, sau khi backend cấp vé có chữ ký authority cho đúng CardId/chủ thẻ/phiên bản khóa/generation/nonce/commitment HMAC. PIN mới chỉ nhập tại bridge cục bộ, không gửi backend.

Applet kiểm vé, giải bọc khóa trong thẻ và mã hóa lại các bản ghi bằng khóa dẫn xuất từ PIN mới; cập nhật PIN, bộ đếm generation và bank dữ liệu trong cùng transaction, mở lại 3 lượt thử. CardId, khóa ECDSA, counter, hạn mức, hồ sơ, ảnh và biên nhận giữ nguyên. Backend kiểm bằng chứng ECDSA hoàn tất, kết thúc các phiên thẻ và vô hiệu hóa lượt duyệt/challenge chưa sử dụng. Không đọc hoặc trả PIN cũ cho Admin.

Khả năng được nhận diện bằng byte 11 của APDU capabilities bằng 1. Các ảnh thẻ cũ chưa có capsule không tự hỗ trợ tính năng này và không được ghi đè CAP/NVM; tạo thẻ mới từ bản applet có recovery. Xem hướng dẫn tại `management-web-ReleasePass/docs/PIN_RECOVERY.md`.
