# ReleasePass — Đặc tả web: chức năng, API và UI/UX theo 3 vai trò

**Developer ký gửi duyệt (22/12):** form tạo chỉ lưu bản nháp; tại chi tiết yêu cầu, nút **Ký xác nhận và gửi duyệt** mở màn xem nội dung và nhập PIN trong bridge cục bộ. Chỉ sau khi backend xác minh chữ ký thẻ Developer mới chuyển sang Chờ duyệt. Gửi lại cũng cần chữ ký mới. Approver vẫn ký duyệt độc lập. Xem [DEVELOPER_SUBMISSION.md](DEVELOPER_SUBMISSION.md).

**Điều chỉnh hồ sơ và PIN 22/12:** Admin → Quản lý thẻ chỉ xem hồ sơ/ảnh trong trang chi tiết riêng. Chủ thẻ Developer/Approver tự sửa tại Thẻ của tôi → Hồ sơ, xác nhận PIN trong frame để ghi lên thẻ và đồng bộ; mã nhân viên/Card ID giữ nguyên. PIN & bảo mật có ô Đổi PIN rộng phía trên, hai ô Quên PIN và Mở khóa thẻ cạnh nhau phía dưới; từng ô mở trang thao tác riêng. Quyết định này thay mô tả cũ chỉ Admin sửa định danh/ảnh.

**Cổng thẻ giả lập:** bridge tự quản lý dải19001–65535 tăng dần; frontend không đổi địa chỉ5173/bridge8766 và không thêm ô nhập cổng. Cổng gắn với ảnh thẻ, không gắn với lần đăng nhập.


**Cập nhật — Developer có thẻ riêng:** menu Thẻ cá nhân mở Thẻ của tôi cho cả Developer và Approver. Developer có hình thẻ tông indigo và nhãn vai trò, hồ sơ, kết nối/ngắt kết nối, PIN & bảo mật, biên nhận của mình; không có Hạn mức ký hay Chờ duyệt. Admin → Cấp thẻ mới chọn được cả hai role. Kết nối tự định tuyến tới Oracle của thẻ, không thêm dropdown cổng/đầu đọc cho người dùng. Các phiên hai thẻ khác nhau không chiếm đầu đọc của nhau. Cấp thẻ không tự cấp quyền ký duyệt hoặc tự thay đổi luồng gửi yêu cầu của Developer.


**Kết nối khi F5 (15/12):** reload/chuyển route không nhả thẻ. Sau khôi phục đăng nhập, web đọc lại snapshot của đúng phiên từ bridge. Khi đăng xuất/hết hạn, đợi frame gửi lệnh release trước khi gỡ workspace; nút Ngắt kết nối vẫn tác động trực tiếp. Không giả trạng thái connected từ browser storage, không kéo dài phiên web hoặc tự khôi phục xác thực PIN. Cấu hình hiện tại: web 8 giờ, PIN authorization khoảng 5 phút.

**UI/UX 15/12:** Approver dùng một Lịch sử `/history`, bộ lọc Tất cả / Ký duyệt-hủy duyệt / Triển khai-rollback / Nhận-sử dụng hạn mức, dự án và ngày; 10 sự kiện/trang, URL giữ bộ lọc khi F5. Mỗi sự kiện có thời điểm, loại, dự án/APK, kết quả, liên kết Nhật ký yêu cầu/Xem triển khai hoặc bằng chứng hạn mức. Hạn mức ký không có tab Lịch sử riêng. Thẻ của tôi giữ Biên nhận thẻ; chi tiết yêu cầu đổi Lịch sử thành Nhật ký yêu cầu. CSV nằm bên phải Dòng thời gian phát hành; bỏ subtitle tên dự án dưới heading.

**Trang Tài khoản:** hai cột thẻ tài khoản nhỏ và danh sách Dự án & vai trò, nút Đổi mật khẩu nằm trong thẻ tài khoản, một cột trên mobile. Dự án phân trang 10 mục, chỉ hiển thị vai trò thực đã gán. Không có bảng dài hoặc khung Bảo mật đăng nhập riêng. Chưa đọc biên nhận từ thẻ hiện Chưa đọc từ thẻ; overview thẻ bỏ dòng lượt thử PIN và ECDSA/phiên bản khóa theo yêu cầu, giữ hạn PIN/khóa.

**Điều chỉnh UI kết nối 15/12:** bỏ khung Kết nối thẻ Oracle và nút Ẩn bảng thao tác lặp trong Thẻ của tôi. Một nút phía trên thực hiện kết nối thật bằng khung điều khiển ẩn; khi đã kết nối chỉ hiện Ngắt kết nối. Bridge tự chọn đúng ảnh thẻ của tài khoản theo Card ID/chủ thẻ và đối chiếu danh tính thực. Form nghiệp vụ không còn cặp nút kết nối riêng, chỉ hiện nội dung và thao tác PIN/ký/đọc cần thiết. Không hiển thị trạng thái thành công khi ảnh đang chọn thuộc người khác.

**Cập nhật 15/12/2026:** F5 giữ đăng nhập và URL hiện tại qua `POST /auth/session`, cookie HttpOnly/SameSite=Strict; không kéo dài hạn phiên và không tự xác thực PIN. Chờ khôi phục trước khi điều hướng; lỗi mạng giữ trang và cho Thử lại. Bỏ lựa chọn đầu đọc trên các khung Oracle, tự nhận một Oracle PCSC reader; giữ lựa chọn ảnh thẻ của Admin. Quyết định này thay các mô tả cũ về chọn đầu đọc/F5 phải đăng nhập lại.

Cập nhật: 06/12/2026. Backend/bridge/web đã áp dụng quyền ba vai trò. Bản này mô tả giao diện, thao tác và API để nhóm web tiếp tục phát triển, dùng cùng [đặc tả quyền chung](ROLE_SPEC_3.md). Không có lựa chọn Operator/Auditor trong form gán quyền mới.

> **Bản bàn giao đầy đủ trong một file.** Chức năng/API ở các mục đầu; quy chuẩn UI/UX tại mục 7, thiết kế màn hình và luồng tại mục 8. Thiết kế giao diện là đề xuất, chưa được áp dụng vào sản phẩm. Khi bố trí menu, ưu tiên phần UI/UX mới; quyền, điều kiện nghiệp vụ và API vẫn phải giữ nguyên.

## 1. Kiến trúc và dữ liệu

Web React/TypeScript gọi backend FastAPI; môi trường laptop hiện có web 5173, backend 8001, bridge Oracle PC/SC 8766 và PostgreSQL 55433/database releasepass_original. Backend là nguồn quyền và trạng thái cho cả web/app. Client không truy cập trực tiếp DB, NVM hoặc chạy ADB.

PIN chỉ nhập tại frame cục bộ khác origin do bridge cung cấp hoặc tại app Android. React không nhận PIN/token ghép nối qua postMessage. Không public bridge để phục vụ web từ xa; bản triển khai từ xa cần thiết kế kết nối cục bộ và HTTPS riêng.

## 2. Menu theo tài khoản

| Nhóm | Admin thuần | Developer | Approver |
|---|---|---|---|
| Cá nhân | Tổng quan, đổi mật khẩu | Tổng quan, đổi mật khẩu | Tổng quan, hồ sơ, đổi mật khẩu |
| Quản trị | Người dùng; dự án/phân quyền; thẻ/chính sách; môi trường/runner; cấp hạn mức; audit | Không | Không |
| Phát hành | Chỉ khi có Developer | Kho APK; yêu cầu; lịch sử/rollback | Hàng chờ duyệt; kiểm chứng; triển khai; lịch sử |
| Thẻ cá nhân | Chỉ khi có Approver | Không | Thẻ của tôi; đổi PIN; hạn mức ký; biên nhận |
| Giám sát | Dữ liệu hệ thống theo quyền Admin | Dữ liệu dự án tham gia | Dữ liệu dự án tham gia |

Menu hợp quyền của tài khoản trong dự án đang chọn. Không hiện role Operator/Auditor trong form gán quyền; không hiển thị nút mutate trên tab chỉ đọc.

## 3. Màn hình và thao tác bắt buộc

| Màn hình/route | Nội dung cần xây | Quyền |
|---|---|---|
| `/login`, `/change-password` | Đăng nhập/đăng xuất; mật khẩu hiện tại/mới/xác nhận; lỗi/hết phiên | Tài khoản active |
| `/dashboard` | Chọn dự án; yêu cầu chờ, triển khai, cảnh báo đúng phạm vi | Theo quyền đọc |
| `/admin/users` | Tạo tài khoản, trạng thái hoạt động, không tự khóa Admin hiện tại | Admin |
| `/admin/projects` | Tạo dự án; chọn rõ dự án; gán/gỡ Developer/Approver; danh sách thành viên | Admin |
| `/admin/cards` | Chủ thẻ bằng tên tài khoản, Card ID, trạng thái, key/PIN expiry, xem chi tiết và thu hồi | Admin |
| `/local-app` | Frame Admin tạo/chọn ảnh Oracle, cấp thẻ/PIN, sửa hồ sơ/ảnh có PIN chủ thẻ; đồng bộ thu hồi | Admin; phần triển khai chỉ cho Approver |
| `/admin/environments` | APK policy, môi trường, emulator, runner và binding theo dự án | Admin |
| `/admin/quota-grants` | Chọn tên chủ/thẻ ACTIVE; số lượt, lý do, hạn nhận; tạo/hủy khoản chưa nhận | Admin |
| `/admin/audit` | Actor, action, entity, correlation ID, thời gian; chỉ đọc | Admin |
| `/projects/:id/artifacts` | Upload APK, metadata tự đọc, tải xuống, archive/khôi phục theo quyền | Thành viên đọc; Developer upload; Admin hoặc uploader archive |
| `/projects/:id/requests`, `/requests/:id` | Tạo/sửa draft; gửi/rút; tiến trình, revision và người chịu trách nhiệm | Developer quản lý yêu cầu của mình; thành viên đọc |
| `/approvals/inbox` | Yêu cầu được phân công; từ chối có lý do; mở bước ký | Approver |
| `/requests/:id/compare` | Bản đang cài/đề nghị, version, hash, chứng chỉ và permissions | Thành viên |
| `/requests/:id/verification` | Phân biệt chữ ký hợp lệ với còn quyền triển khai | Thành viên |
| `/deployments` | Chọn approval/group còn hiệu lực; prepare; xem thiết bị; xác nhận chạy; theo dõi và đối soát | Approver thao tác; thành viên đọc |
| `/projects/:id/history` | Lịch sử, bằng chứng, CSV; tạo rollback qua yêu cầu mới | Thành viên đọc; Developer tạo rollback |
| `/my-card` | Chủ thẻ, Card ID, trạng thái đã cấp, connect và xác thực PIN, hồ sơ/ảnh từ thẻ | Approver sở hữu thẻ |
| `/my-card/pin` | Đổi PIN; kết nối đúng thẻ; phản hồi ngay tại form | Chủ thẻ |
| `/my-quota` | Số dư, khoản chờ nhận, ký nhận tại trang, lịch sử nhận/chi; không lẫn form duyệt APK | Chủ thẻ |
| `/my-receipts` | Biên nhận trên thẻ/đã lưu, chi tiết chữ ký và archive đã xác minh | Chủ tài khoản |
| `/admin/projects/:id/release-control` | Chính sách một/hai người, khóa/mở phát hành có lý do | Admin |

## 4. Yêu cầu trải nghiệm

- Chọn dự án trên thanh đầu trang phải đổi dữ liệu và quyền trên mọi màn. Form gán vai trò ghi rõ tên dự án đích; thêm dự án mới không tự di chuyển thành viên.
- Không bắt người dùng đoán UUID: hiển thị tên tài khoản, version, tên thiết bị kèm ID/copy khi cần. Xem thẻ đưa người dùng tới khung chi tiết ngay.
- Phân biệt bốn bước: tạo tài khoản → gán Approver → tạo ảnh Oracle trống → cấp thẻ/PIN. Đăng nhập/Connect không thay thế cá nhân hóa hoặc xác thực PIN.
- Thẻ đã cấp phải khóa form tạo PIN ban đầu, nhưng chỉ rõ chủ thẻ và đường đến Thẻ của tôi/Đổi PIN. Thẻ sai chủ không cho nhập thử PIN. Không gọi PIN là OTP.
- Nhận khoản cấp hiển thị khoản nào/số lượt/hạn nhận; mã điền sẵn; kết nối rồi nhập PIN một lần, báo nhận và đọc lại số dư. Không yêu cầu APK.
- Ký: xem APK → xác nhận đã xem → lấy descriptor → xác nhận nội dung → PIN ký. Chưa có descriptor thì khóa form ký, lỗi hiển thị sát nút.
- Triển khai: hiển thị kiểm chứng trước khi chạy, xác nhận đúng emulator; không có nút đánh dấu SUCCEEDED. Không cài APK chỉ vì một cờ xanh ở frontend.
- Phân biệt hash APK và chứng chỉ Android với chữ ký phê duyệt bằng thẻ. Bản APK demo cần launcher nếu muốn mở được trên Emulator.
- Mọi form có pending, lỗi, thành công, hướng khôi phục và correlation ID; không tự retry PIN hoặc thao tác thẻ chưa rõ kết quả. Không lưu credential trong URL/localStorage/log.

## 5. Nhóm API cần nối và sửa quyền

Các đường dẫn dưới đây tham chiếu hợp đồng hiện hành trong `management-web-ReleasePass/contracts/backend.openapi.json`. Schema chính xác theo OpenAPI; backend/bridge đã áp dụng quyền Approver triển khai trong migration 0017. Thiết kế UI/UX mới là đề xuất trình bày, chưa được áp dụng vào giao diện.

| Nhóm API | Quyền đích/điều kiện |
|---|---|
| `/auth/login`, `/auth/logout`, `/auth/change-password`, `/me` | Phiên người dùng; không liên quan PIN thẻ |
| `/users`, `/users/{id}/state` | Admin |
| `/projects`, `/projects/{id}/members` | Đọc theo quyền; tạo/gán/gỡ do Admin; chỉ Developer/Approver trong membership mới |
| APK policy, environments/devices/runners | Admin mutate; thành viên đọc danh sách đích được cho phép |
| `/artifacts`, `/projects/{id}/artifacts` và archive | Developer upload; giữ kiểm chữ ký/hash/policy và quyền archive hiện hành |
| `/release-requests` và các action submit/withdraw/reject | Đúng actor, project, trạng thái và revision; Approver reject được phân công |
| signing challenges, complete approvals và `/oracle/*` | Backend tạo/kiểm chứng; thẻ ký qua bridge; requester không tự ký |
| deployments prepare/v2 prepare và run qua bridge | Guard Approver; kiểm project, effective approval/group và người prepare |
| runner bundle/artifact/commit/report | Credential runner + phiên đúng Approver; consume một lần trước cài |
| `/cards`, enrollment/revoke/policies | Admin quản trị; chủ thẻ chỉ đọc thẻ của mình |
| profile-access và profile/photo | Admin quản lý định danh/ảnh có consent PIN; chủ thẻ email; không mở CRUD hồ sơ người khác |
| quota-grants/claim challenges/quota receipts | Admin tạo/hủy khoản; chủ thẻ ký nhận, backend đối soát |
| receipts/archive/history/verification/CSV | Theo owner hoặc quyền đọc project; audit toàn hệ thống riêng Admin |

Không tạo endpoint giả để giao diện trông đủ chức năng. Khi sửa quyền hoặc enum phải cập nhật backend trước, xuất lại OpenAPI và sinh TypeScript. Web không tự gửi OPERATOR ngầm để giả mô hình 3 role.

## 6. Nghiệm thu giao diện và API

1. Admin tạo hai dự án và hai tài khoản; gán Developer ở A, Approver ở B; user chỉ thấy hành động đúng từng dự án.
2. Developer gửi APK; không có PIN/prepare/run; gọi HTTP trực tiếp các action bị cấm phải trả 403.
3. Approver được giao ký, rồi prepare/run; không có upload/quản trị dù sửa URL thủ công.
4. Requester kiêm Approver vẫn bị chặn tự duyệt; Admin thuần không được ký/cài.
5. Quota nhận riêng, thay PIN giữ dữ liệu, reconnect đúng Card ID, sai chủ thẻ không mở PIN. Không thay đổi thẻ thật trong test không có ủy quyền.
6. Kiểm tra revoke, freeze, quorum, hết hạn, đổi APK, replay, phiên hết hạn, 409 revision và job UNKNOWN. Gộp role không làm mất các chặn này.
7. Mọi trạng thái hiển thị phải từ backend; đối chiếu E2E thẻ thật qua Oracle/PCSC và runner/ADB sau khi sửa quyền.

<!-- UI_UX_INTEGRATED -->

## 7. Quy chuẩn thiết kế UI/UX

Phần này chứa quy chuẩn dùng chung để nhóm giao diện triển khai trực tiếp từ bản bàn giao. Cột/nội dung cho hai nền tảng được ghi rõ; áp dụng phần phù hợp với nền tảng của tài liệu.

### 7.1. Định hướng

ReleasePass là công cụ làm việc: người dùng cần biết việc nào đang chờ, ai chịu trách nhiệm và bước tiếp theo. Phong cách thống nhất: nền sáng, chữ rõ, xanh ngọc làm màu hành động, xanh đậm cho điều hướng. Hình khiên/thẻ chỉ làm nhận diện; không dùng hiệu ứng quét NFC hoặc vân tay để mô tả Oracle giả lập.

Mục tiêu thiết kế:

- Người mới nhận ra vai trò và dự án hiện tại ngay ở đầu màn hình.
- Một màn hoặc một bước có một hành động chính; thao tác nguy hiểm tách khỏi thao tác thường dùng.
- Tên người, dự án, APK và thiết bị là nhãn chính. UUID/hash đặt ở chi tiết có nút sao chép.
- Tách nghiệp vụ khỏi chẩn đoán: không hiển thị JSON/APDU dài làm nội dung chính.
- Web và Android dùng cùng thuật ngữ/trạng thái, nhưng có bố cục riêng phù hợp thiết bị.
- Không thêm quyền hoặc bỏ điều kiện bảo mật chỉ để giảm số bước.

### 7.2. Phạm vi và thứ tự ưu tiên tài liệu

| Tài liệu | Trách nhiệm |
|---|---|
| `ROLE_SPEC_3.md` | Quyền và điều kiện nghiệp vụ bắt buộc |
| `WEB_ARCHITECTURE_3_ROLES.md`, `APP_ARCHITECTURE_3_ROLES.md` | Chức năng và tích hợp |
| Tài liệu này | Màu, chữ, thành phần, quy tắc phản hồi và ngôn ngữ |
| `WEB_UI_UX_SPEC.md`, `ANDROID_UI_UX_SPEC.md` | Bố cục và luồng màn hình thiết kế mới |
| OpenAPI backend + hợp đồng bridge | API/schema và hành vi thật khi xây giao diện |

Đây là yêu cầu bàn giao, không xác nhận mọi cách bố trí/đường dẫn con đã có trong sản phẩm. Không tự tạo API giả để khớp bản vẽ. Nếu thiếu API, ghi rõ nhu cầu, giữ trạng thái “chưa hỗ trợ”, và thống nhất hợp đồng trước khi làm chức năng đó.

### 7.3. Hệ màu

Ưu tiên giao diện sáng trong đợt đầu; chưa yêu cầu dark mode toàn ứng dụng. Màu tối chỉ dành cho thanh điều hướng web và vùng mã/log mở rộng.

| Token | Giá trị | Sử dụng |
|---|---|---|
| `canvas` | `#F6F8FB` | Nền trang |
| `surface` | `#FFFFFF` | Bảng, form, dialog |
| `surface-subtle` | `#F1F5F9` | Phần phụ, tiêu đề nhóm, skeleton |
| `nav-background` | `#0F172A` | Sidebar web |
| `text-primary` | `#0F172A` | Tiêu đề và nội dung chính |
| `text-secondary` | `#475569` | Mô tả, metadata |
| `text-muted` | `#596B80` | Thời gian và ghi chú phụ |
| `border` | `#CBD5E1` | Đường chia và viền card trang trí |
| `control-border` | `#7C8DA3` | Viền ô nhập/control cần phân biệt với nền |
| `focus-ring` | `#1D4ED8` | Viền focus 3px, cách control 2px; trên sidebar tối dùng `#5EEAD4` |
| `primary` | `#0F766E` | Nút chính, mục đang chọn |
| `primary-hover` | `#115E59` | Hover/pressed |
| `primary-soft` | `#F0FDFA` | Nền mục đang chọn, thông tin thẻ |
| `info` | `#1D4ED8` | Chờ/xử lý/thông tin, chữ trên nền `#EFF6FF` |
| `success` | `#166534` | Kết quả thành công, chữ trên nền `#F0FDF4` |
| `warning` | `#92400E` | Sắp hết hạn/cần chú ý, nền `#FFFBEB` |
| `danger` | `#B91C1C` | Lỗi/thu hồi/xác nhận nguy hiểm, nền `#FEF2F2` |
| `disabled-background` | `#E2E8F0` | Nút bị khóa, chữ `#64748B` |

Nút chính dùng chữ trắng trên `primary`. Chữ bình thường cần tỷ lệ tương phản tối thiểu 4,5:1; chữ lớn 3:1. Kiểm tra cả trạng thái hover, focus, lỗi và badge trước nghiệm thu. Không dùng màu xanh/đỏ đơn lẻ để diễn đạt kết quả: luôn có chữ và biểu tượng.

### 7.4. Chữ, khoảng cách và hình khối

| Thành phần | Web | Android |
|---|---|---|
| Font | Be Vietnam Pro đang có trong dự án; fallback sans-serif | Font hệ thống có tiếng Việt; dùng `sp`, theo cỡ chữ hệ thống |
| Tiêu đề trang | 28px/36px, 700 | 24sp/32sp, 700 |
| Tiêu đề khu vực | 18px/26px, 600 | 18sp/26sp, 600 |
| Nội dung | 14–16px, line-height 1,5 | 16sp/24sp |
| Metadata | 12–13px, không dùng cho thông tin quyết định | 12–14sp |
| Hash/APDU | Font monospace 12–13px | Font monospace, cho cuộn và sao chép |

- Dùng thang khoảng cách `4, 8, 12, 16, 24, 32, 48`. Web padding vùng nội dung 24–32px; Android 16dp.
- Card/form bo 16px; ô nhập/nút 10–12px; badge trạng thái bo tròn. Không biến mọi nút thành viên thuốc lớn.
- Card tĩnh có viền mảnh, bóng rất nhẹ hoặc không bóng. Dialog/sheet có độ nổi rõ hơn.
- Web control thông thường cao 44px; vùng bấm tối thiểu 44×44px. Android vùng chạm tối thiểu 48×48dp; ô nhập thông thường cao ít nhất 56dp.
- Icon nét đồng nhất, kích thước 20–24. Chữ luôn đi cùng icon cho hành động nghiệp vụ; icon-only phải có tên truy cập được.
- Motion ngắn khoảng 150–200ms cho mở/đóng; tôn trọng giảm chuyển động. Spinner chỉ nói đang chờ, không giả phần trăm.

### 7.5. Thành phần dùng chung

| Thành phần | Nội dung và hành vi |
|---|---|
| Project switcher | Tên dự án + vai trò ở dự án đó; tìm kiếm; đổi dự án phải tải lại quyền/dữ liệu |
| Page header | Tiêu đề, một câu mô tả nếu cần, tối đa một CTA chính và menu phụ |
| Status badge | Chữ ngắn + icon + màu; không biến chữ ký hợp lệ thành “được triển khai” |
| Person label | Tên hiển thị, username phụ; avatar chữ cái nếu chưa có ảnh, không dùng ảnh giả |
| Artifact label | Tên app/package, versionName và versionCode; không chỉ hiển thị artifact UUID |
| Card summary | Chủ thẻ, trạng thái, tên ảnh giả lập; Card ID đầy đủ ở chi tiết/copy |
| Evidence panel | Các kết quả kiểm chứng riêng lẻ, nguồn/thời điểm kiểm tra; raw payload ở mở rộng |
| Timeline | Ai, thao tác, thời gian, kết quả; nguồn từ lịch sử thật |
| Empty state | Lý do chưa có dữ liệu + bước có thể thực hiện theo quyền |
| Inline feedback | Đang gửi/lỗi/thành công ngay cạnh nút vừa bấm; toast chỉ hỗ trợ |
| Confirm dialog | Đối tượng cụ thể, hậu quả, lý do nếu cần; nút “Thu hồi thẻ”, không chỉ “OK” |

Không bọc mọi hàng dữ liệu trong nhiều card lồng nhau. Bảng phù hợp danh sách; card phù hợp tóm tắt hoặc nhóm thông tin có ý nghĩa.

### 7.6. Nhập liệu và phản hồi

1. Nhãn luôn ở trên ô nhập; placeholder chỉ gợi ý, không thay nhãn. Ghi đơn vị/định dạng ngay tại ô: “Số lượt ký”, “Hạn nhận · giờ Việt Nam”.
2. Ô lỗi có thông báo gần ô, giữ nội dung không nhạy cảm, đưa focus tới ô lỗi đầu tiên. Form nhiều lỗi có phần tóm tắt ở đầu form.
3. Khi gửi: khóa nút submit cùng ý định, đổi nhãn “Đang cấp thẻ…”, giữ rõ người/thẻ đang thao tác. Không cho double-submit tạo ý định mới.
4. Kết quả thành công hiển thị trong form: đối tượng + kết quả + bước tiếp theo. Không chỉ cuộn tới toast xa phía trên.
5. Mất phản hồi: “Chưa xác định kết quả. Kiểm tra trạng thái trước khi thực hiện lại.” Đối soát cùng operation/job; không tự phát lệnh ký, đổi PIN hoặc cài lại.
6. Lỗi hệ thống có “Chi tiết lỗi” chứa mã lỗi và mã tra cứu/copy. Không lộ PIN, token, khóa hoặc nội dung hồ sơ trong lỗi/log.
7. Nút khóa do thiếu điều kiện phải có lý do nhìn thấy được. Với người không có quyền, ẩn hành động; nếu mở URL trực tiếp, hiển thị trang từ chối quyền.

### 7.7. Thuật ngữ và trạng thái bắt buộc phân biệt

| Nhãn | Ý nghĩa / cách trình bày |
|---|---|
| Kết nối thẻ | Chọn applet và đọc danh tính; chưa xác thực PIN |
| Xác thực PIN | Chủ thẻ nhập PIN cho thao tác được phép; không gọi là OTP |
| Đã cấp thẻ | Đã ràng buộc chủ thẻ; không đồng nghĩa phiên hiện tại đã xác thực |
| Đang trong đầu đọc | Ảnh Oracle được chọn; không đồng nghĩa đã có người sở hữu |
| Thu hồi thẻ | Thay đổi nghiệp vụ có hậu quả; không đặt nhãn “tắt/bật” nếu không có mở lại |
| Chữ ký hợp lệ | Kiểm tra mật mã đạt; approval vẫn có thể hết hạn/đã dùng/bị thu hồi |
| Đủ điều kiện triển khai | Tổng hợp quyền, hiệu lực, quorum, freeze, thiết bị và bằng chứng hiện hành |
| Khoản cấp chờ nhận | Admin đã tạo khoản; số dư trên thẻ chưa tăng |
| Đã nhận hạn mức | Chủ thẻ đã ký nhận và backend đã xác minh/ghi nhận |
| Đang triển khai | Runner đã nhận/commit theo backend; chưa chắc app đã cài xong |
| Thành công | Có kết quả backend/runner đã đối chiếu; không suy từ HTTP 200 đơn lẻ |
| Chưa xác định kết quả | Hiển thị cùng deployment/operation cũ, dẫn đến đối soát |

PIN mới đúng 6 chữ số; PIN cũ 6–12 số chỉ dùng cho thẻ cũ tương thích. Nhập sai tối đa 3 lần liên tiếp; hiển thị số lượt thật được trả về, không đếm tại frontend. Thẻ đã khóa không có nút “quên PIN/reset” khi chưa có hợp đồng hỗ trợ.

### 7.8. Thao tác thẻ và dữ liệu nhạy cảm

- Form PIN web nằm trong thành phần cục bộ khác origin của bridge; áp dụng cùng theme tại thành phần đó. React cha không đọc PIN, không giả lập bằng ô nhập ở trang chính rồi chuyển tiếp.
- Android nhập PIN trong dialog/màn xác nhận một thao tác; xóa sau hoàn tất/thoát/lỗi; không giữ qua đổi tài khoản hoặc process death.
- PIN/mật khẩu mặc định che; nút hiện tạm thời có nhãn truy cập và luôn trở về che khi đổi màn. Không cho copy PIN từ kết quả hoặc log.
- Ảnh/hồ sơ chỉ tải khi đúng quyền; không dùng cache công khai. Ảnh trên thẻ vẫn giới hạn theo hợp đồng; tệp gốc lớn được tối ưu bản sao và cho xem trước khi ghi.
- Ký nhận hạn mức, ký duyệt APK, đổi PIN là ba luồng độc lập. Không yêu cầu người nhận hạn mức đi qua form duyệt APK.
- Chỉ hiển thị bước/tình trạng đã được API hoặc APDU xác nhận. Không mô phỏng thẻ “đã quẹt” nếu chỉ nhận sự kiện click.
- Diện tích màn hình dành cho Card ID/fingerprint/khóa/hạn PIN là thông tin phụ có giải thích. Fingerprint là mã nhận dạng public key, không phải vân tay sinh học.

### 7.9. Trạng thái toàn màn hình

| Trạng thái | Cách thiết kế |
|---|---|
| Đang tải lần đầu | Skeleton theo cấu trúc thật, không hiện 0 giả |
| Tải lại | Giữ dữ liệu cũ, ghi “Đang cập nhật”; không làm nhấp nháy toàn trang |
| Trống | Không có dữ liệu thật; CTA theo quyền |
| Mất backend | Giữ dữ liệu đã đọc ở chế độ chỉ xem, đánh dấu cũ; khóa mutation |
| Bridge/Oracle offline | Chỉ chặn thao tác cần thẻ/runner, không chặn đọc lịch sử backend |
| Sai chủ thẻ | Nêu tên chủ đã được phép biết, yêu cầu chọn đúng thẻ; khóa nhập PIN |
| Hết phiên | Xóa dữ liệu nhạy cảm/phiên thẻ, yêu cầu đăng nhập lại; không tự gửi lại thao tác |
| Dữ liệu thay đổi/revision conflict | Tải lại, yêu cầu xem và xác nhận lại; không giữ checkbox ký cũ |
| Bảo trì/sao lưu | Banner ngắn, đọc vẫn dùng được; mutation khóa theo phản hồi backend |
| Không quyền | Mô tả quyền cần thiết, đường về dự án được cấp; không lộ dữ liệu dự án khác |

### 7.10. Khả năng truy cập và nội dung

- Web thao tác đủ bằng bàn phím, focus rõ, dialog trả focus đúng nơi mở, thông báo mới được trình đọc màn hình đọc. Không dựa tooltip-hover để báo lỗi.
- Android hỗ trợ TalkBack, cỡ chữ lớn, bàn phím số cho PIN; không dùng ô PIN tự tách 6 ô gây khó dán/đọc. Không khóa hướng ngang để che lỗi bố cục.
- Thời gian hiển thị giờ Việt Nam với nhãn múi giờ tại hạn dùng; phần chi tiết có thời gian đầy đủ. Dùng “Hết hạn lúc …” thay vì chỉ màu đỏ.
- Tên dài xuống dòng hợp lý; ID/hash có mở đầy đủ/copy; không buộc cuộn ngang cả trang để đọc một hash.
- Nhãn chính bằng tiếng Việt. Package, mã trạng thái chuẩn và APDU giữ nguyên ở phần kỹ thuật.
- Không dùng tên “Oracle phase 3–6 lab” làm tên môi trường trong thiết kế mẫu; dùng “Thử nghiệm Android”. Đó là ví dụ trình bày, không thay dữ liệu thật trong DB.

### 7.11. Bộ bàn giao cho người xây giao diện

1. Bộ token/component có normal, focus, loading, disabled, error, empty và success.
2. Mỗi luồng có wireframe, màn chính và trạng thái lỗi; thể hiện rõ vai trò, dự án và nguồn dữ liệu.
3. Dữ liệu mẫu đánh dấu “minh họa”; khi nối backend không dùng số liệu mẫu làm fallback.
4. Danh sách màn hình theo hai tài liệu UI/UX; giữ ma trận quyền/API hiện hành.
5. Review ở web desktop/tablet/mobile và Android chữ lớn, bàn phím mở, mất kết nối.
6. Nghiệm thu quyền/flow thật riêng với Oracle/runner; bản vẽ đẹp chưa chứng minh tích hợp.

Thứ tự đề xuất: chốt token và shell → thiết kế tài khoản/dự án → Admin cấp thẻ → Developer gửi yêu cầu → Approver nhận hạn mức/ký/triển khai → lỗi, lịch sử và APDU → bàn giao. Đây là thứ tự công việc để nhóm giao diện thực hiện, không phải yêu cầu build trong lần cập nhật docs này.

## 8. Thiết kế màn hình và luồng web

Thiết kế chi tiết dưới đây đã gộp đầy đủ vào tài liệu này: bố cục, điều hướng, wireframe, từng vai trò, trạng thái và nghiệm thu. Không cần mở file UI/UX rời để đọc phần thiết kế. Đây là tài liệu bàn giao, không xác nhận giao diện đã được lập trình.

### 8.1. Hướng thiết kế

Giao diện workspace chuyên nghiệp: sidebar xanh đậm, vùng làm việc sáng, CTA xanh ngọc, bảng dữ liệu gọn, nhiều khoảng thở vừa đủ. Ưu tiên công việc và nội dung bản phát hành thay vì các thẻ số liệu trang trí.

Thiết kế phải giải quyết các điểm khó dùng hiện tại:

| Vấn đề | Thiết kế thay thế |
|---|---|
| Nhiều tab chỉ có hiển thị, không biết thao tác ở đâu | Mỗi màn có hành động chính theo quyền, trạng thái và bước tiếp theo |
| Thao tác thẻ lẫn với ký APK và nhận hạn mức | Tách trang và bước, truyền sẵn đối tượng cần thao tác |
| Dropdown toàn UUID | Nhãn tên người/phiên bản/thiết bị; ID chỉ là phụ/copy |
| JSON dài che mất nút ký | Tóm tắt nghiệp vụ + bảng so sánh; không hiển thị khối JSON kỹ thuật |
| Connect bị hiểu là đã xác thực | Hiển thị riêng kết nối, chủ thẻ, xác thực PIN |
| Bấm nút không thấy phản hồi | Trạng thái sát nút; kết quả nằm ngay trong luồng |
| Không rõ web 5173 và monitor 8766 | Web là điểm thao tác chính; APDU là màn chẩn đoán phụ theo quyền |

### 8.2. Khung trang và điều hướng

#### 8.2.1. Desktop

Mốc thiết kế chính: 1440×900; kiểm tra thêm 1280×800. Sidebar 240px, header 72px, padding nội dung 24–32px. Nội dung tối đa 1440px; grid 12 cột, gap 24px. Form dài tối đa khoảng 880px; phần còn lại dành cho ngữ cảnh hoặc để trống có chủ đích.

```text
┌──────────────────┬──────────────────────────────────────────────────────────┐
│ ◇ ReleasePass    │ Dự án: [ReleasePass Demo ▾]      Developer   [Tài khoản] │
│                  ├──────────────────────────────────────────────────────────┤
│ Tổng quan        │ Phát hành / Yêu cầu                                      │
│                  │ Yêu cầu phát hành                     [+ Tạo yêu cầu]   │
│ PHÁT HÀNH        │ Theo dõi phiên bản và các bước kiểm duyệt.               │
│ Kho APK          │                                                          │
│ Yêu cầu          │ [Tìm theo tên/phiên bản] [Trạng thái ▾] [Thiết bị ▾]     │
│                  │ ┌──────────────────────────────────────────────────────┐ │
│ TRA CỨU          │ │ Phiên bản   Người duyệt   Thiết bị    Trạng thái     │ │
│ Lịch sử          │ │ v2.0 · #2   phamtu        Pixel 7     Chờ duyệt  →   │ │
│ Triển khai (xem) │ │ v1.0 · #1   tutu          Pixel 7     Đã triển khai→│ │
│                  │ └──────────────────────────────────────────────────────┘ │
│                  │ 1–20 kết quả                      [Trước] [Tiếp]        │
└──────────────────┴──────────────────────────────────────────────────────────┘
```

Dữ liệu trong wireframe là minh họa. Badge vai trò luôn được tính từ tài khoản/dự án thật.

#### 8.2.2. Menu theo vai trò

| Nhóm | Admin thuần | Developer | Approver |
|---|---|---|---|
| Chung | Tổng quan | Tổng quan | Tổng quan |
| Quản trị | Người dùng; Dự án & thành viên; Quản lý thẻ; Cấp hạn mức; Cấu hình triển khai; Audit | Không | Không |
| Phát hành | Chỉ thêm khi có membership | Kho APK; Yêu cầu phát hành | Chờ duyệt; Triển khai |
| Thẻ cá nhân | Chỉ thêm khi có Approver | Không | Thẻ của tôi; Hạn mức ký |
| Tra cứu | Giám sát triển khai; Lịch sử hệ thống theo quyền | Lịch sử; Triển khai chỉ xem | Lịch sử |
| Menu tài khoản | Thông tin tài khoản, đổi mật khẩu, đăng xuất | Tương tự | Tương tự |

- Đổi PIN và biên nhận là mục con trong **Thẻ của tôi**, không tạo nhiều mục sidebar ngang cấp. Deep link vẫn dẫn thẳng được.
- Hồ sơ người duyệt nằm trong trang thẻ; thông tin tài khoản đăng nhập nằm trong menu tài khoản. Không đồng nhất hai loại hồ sơ.
- Approver xem APK từ yêu cầu hoặc đường tra cứu; không đặt nút upload tại menu của Approver thuần.
- Nhiều role: hợp quyền theo dự án, giữ nhóm rõ ràng; một route chỉ xuất hiện một lần. Không thêm nhóm Operator/Auditor.
- Admin đang quản trị toàn hệ thống có nhãn “Toàn hệ thống”. Khi chỉnh membership/policy, tiêu đề luôn ghi rõ dự án đích.
- Không bắt đăng xuất để đổi dự án. Khi đổi dự án, hủy ngữ cảnh ký/chọn APK cũ và tải quyền mới; nếu form đang có thay đổi chưa gửi, hỏi giữ lại trong phiên hoặc rời trang. Không giữ PIN.

#### 8.2.3. Responsive

| Chiều rộng | Bố cục |
|---|---|
| Từ 1200px | Sidebar đầy đủ; detail 8/4 cột |
| 768–1199px | Sidebar thu gọn 72px hoặc drawer có nhãn; detail một cột nếu không đủ chỗ |
| Dưới 768px | Header gọn + menu drawer; form một cột; danh sách chuyển thành hàng/card; filter trong sheet |

Không giấu hành động vào hover. Bảng kỹ thuật có thể cuộn trong vùng riêng; toàn trang không tràn ngang. Thanh hành động sticky phải chừa khoảng cuối nội dung, không che ô nhập hoặc thông báo.

### 8.3. Dashboard theo công việc

| Vai trò | Nội dung ưu tiên | CTA |
|---|---|---|
| Admin | Việc cần xử lý: thẻ cần cấp, cảnh báo khóa/PIN, sự cố triển khai; tóm tắt người dùng/dự án | Tạo tài khoản hoặc Cấp thẻ |
| Developer | Yêu cầu của tôi đang chờ/từ chối, bản nháp gần nhất, phiên bản vừa triển khai | Tải APK |
| Approver | Hàng chờ được giao, thẻ hiện tại, lượt ký còn lại, lượt đã duyệt chờ triển khai | Xem yêu cầu cần duyệt |

Tối đa 3–4 chỉ số có ý nghĩa và đường đến dữ liệu gốc. Không tính số liệu từ một trang phân trang rồi gọi là tổng hệ thống. Nếu API chưa có thống kê, dùng danh sách việc thật và ghi đúng phạm vi.

Thông tin kết nối Oracle nằm trong chip nhỏ “Dịch vụ thẻ” ở dashboard/trang thẻ. Không đặt banner lớn chiếm toàn trang khi người dùng chỉ đọc yêu cầu. Trạng thái backend/bridge/reader/thẻ/PIN phải tách biệt.

### 8.4. Các màn Admin

#### W-A01 · Người dùng

- Header “Người dùng” + `Tạo tài khoản`.
- Filter tìm username/tên, trạng thái; cột: tài khoản, tên, trạng thái, dự án/quyền đã được phép xem, thao tác.
- Tạo tài khoản trong drawer 560–640px; nhãn mật khẩu rõ, không sinh dữ liệu giả vào form. Tạo xong có `Gán vào dự án`; không tự cấp Approver.
- Trạng thái inactive nhìn rõ. Tài khoản cũ gắn lịch sử không được diễn đạt là đã xóa vật lý.
- Chi tiết tài khoản: dự án và membership; thêm/gỡ có xác nhận đúng dự án. Không có chức năng reset mật khẩu nếu API chưa hỗ trợ.

#### W-A02 · Dự án & thành viên

Trang đầu là danh sách dự án dạng bảng, không chỉ một combobox. Chi tiết dự án có tabs `Tổng quan · Thành viên · Chính sách APK · Phát hành · Thiết bị`.

Thành viên: chọn tài khoản bằng tên, chỉ hai lựa chọn Developer/Approver, mô tả ngắn quyền; kết quả ngay trong hàng thành viên. Admin toàn hệ thống biểu diễn riêng, không xuất hiện như một role dự án thứ ba trong picker.

Tab Phát hành tách `Chính sách duyệt` và `Khóa phát hành`. Khóa/mở có lý do và ảnh hưởng; không dùng switch khiến người dùng thay đổi vô tình. Không biến nút này thành thu hồi thẻ.

#### W-A03 · Quản lý thẻ

Danh sách chính: chủ thẻ/tên tài khoản, trạng thái nghiệp vụ, hạn PIN/khóa, tên ảnh Oracle nếu được biết, `Xem chi tiết`. Card ID là metadata có copy; không dùng làm nhãn người dùng.

Drawer chi tiết mở rõ ở bên phải, có tên chủ thẻ và Card ID đầy đủ. Tabs: `Thông tin · Hồ sơ & ảnh · Chính sách · Lịch sử`. Hành động `Thu hồi thẻ` ở vùng nguy hiểm phía dưới; giải thích hai trạng thái “Backend đã thu hồi” và “Đã ghi thu hồi xuống thẻ” riêng.

**Cấp thẻ mới là trang wizard riêng**, CTA duy nhất từ danh sách, không nhét hai form dài cạnh nhau:

| Bước | Nội dung | Điều kiện sang bước tiếp |
|---|---|---|
| 1. Chủ thẻ | Chọn tài khoản Approver, hiện tình trạng có thẻ ACTIVE | Backend cho phép cấp mới |
| 2. Thẻ giả lập | Chọn ảnh đã có hoặc tạo ảnh trống; đặt vào đầu đọc; đọc danh tính | Xác nhận đúng ảnh chưa cá nhân hóa |
| 3. Hồ sơ | Họ tên, mã nhân viên, đơn vị, chức vụ, email, ảnh và preview bản tối ưu | Dữ liệu hợp lệ, phù hợp dung lượng thẻ |
| 4. PIN & cấp thẻ | Tóm tắt chủ/thẻ, PIN ban đầu và xác nhận trong frame cục bộ; `Cấp thẻ` | Gửi một lần, phản hồi ngay tại đây |
| 5. Kết quả | Chủ thẻ, Card ID, ảnh/hồ sơ đã ghi hay chưa; bước đăng nhập chủ thẻ | Theo kết quả thật |

Tên dropdown: `PhamTU · đã cấp cho tutu · đang trong đầu đọc`; hoặc `Thẻ mới · chưa cấp`. Chỉ ghi chủ/trạng thái khi đã có bằng chứng registry/đọc thẻ phù hợp; chưa biết dùng “Chưa đọc danh tính”. Không mở lần lượt mọi ảnh chỉ để làm đầy nhãn.

Thẻ đã cấp: khóa nút cấp đè, chỉ dẫn chọn ảnh trống hoặc mở chi tiết thẻ. Sai chủ/thẻ khóa: hiển thị lý do, không mời nhập thử PIN. Không có nút tạo lại ID/khóa nhằm sửa lỗi giao diện.

Kết quả cấp thẻ và lưu ảnh có thể khác nhau: nếu thẻ đã cấp nhưng ảnh lỗi, hiển thị **“Đã cấp thẻ; chưa lưu được ảnh”** và `Cập nhật ảnh`; không hiện lỗi chung rồi khuyến khích cấp lại.

Admin sửa hồ sơ/ảnh trên trang chi tiết: đọc bản hiện tại, nhập sửa các trường được phép, preview khác biệt, chủ thẻ xác nhận PIN trong thành phần cục bộ, đọc lại xác nhận. Mã nhân viên bất biến là read-only.

#### W-A04 · Cấp hạn mức

Chọn chủ thẻ bằng tên + Card ID phụ; cột số lượt, lý do, hạn nhận, trạng thái, người tạo. Form tạo khoản cấp ghi rõ **“Số dư chỉ tăng sau khi chủ thẻ ký nhận”**. Hạn nhận có ngày/giờ Việt Nam, không chỉ nhập một số khó hiểu.

Tạo xong: hiện khoản chờ nhận và hướng dẫn chủ thẻ vào Hạn mức ký. Admin không được bấm nhận thay Approver bằng quyền Admin thuần.

#### W-A05 · Cấu hình triển khai, audit và chẩn đoán

- Cấu hình gắn theo dự án: môi trường, thiết bị, runner/binding; chỉ rõ `Thử nghiệm Android`, tên emulator và serial phụ. Token runner chỉ hiện theo hợp đồng một lần, không ở bảng thẻ.
- Audit là bảng timeline lọc theo thời gian/actor/action/dự án; nhấn mở chi tiết đã được quyền giải mã. Không có nút sửa sự kiện.
- APDU monitor ở mục Chẩn đoán của Admin; có link từ kết quả thao tác. Tách khỏi form cấp thẻ; không buộc người dùng vào 8766 mới thấy nút nghiệp vụ.
- Backup hiển thị trạng thái/thời điểm nếu có API cho phép; không vẽ nút backup/restore hoạt động giả. Thiết kế cho thao tác mới phải ghi rõ cần bổ sung hợp đồng.

### 8.5. Các màn Developer

#### W-D01 · Kho APK

Header `Kho APK` + `Tải APK`; bảng cột vừa đủ: tên/version, package, dung lượng, người tải, thời gian, trạng thái. Hash và chứng chỉ mở trong chi tiết, không kéo bảng thành 10 cột.

Upload trong drawer hoặc trang tập trung:

1. Chọn tệp `.apk`; hiện tên/dung lượng, giới hạn thật 100 MiB.
2. Upload có progress theo dữ liệu thực; nếu không đo được, hiển thị “Đang tải” thay phần trăm giả.
3. Backend phân tích/chữ ký/policy; hiện lỗi cụ thể với trường cần xử lý, giữ mã tra cứu.
4. Thành công: tên app/package, version, chứng chỉ/hash ở mở rộng; CTA `Tạo yêu cầu từ APK này`.

Không có form nhập SHA-256 bằng tay. APK trùng được thông báo và dẫn đến artifact hiện có theo backend. File unsigned/tampered/sai package/chứng chỉ được giải thích khác nhau; không đổi nhãn thành upload thành công.

Hành động archive ghi `Ẩn khỏi kho` hoặc `Lưu trữ APK`, nêu không xóa lịch sử. Chỉ hiện cho Admin/uploader đủ quyền; không đề xuất xóa file đã gắn yêu cầu hoặc bằng chứng.

#### W-D02 · Yêu cầu phát hành / rollback

Danh sách có tabs/filter trạng thái, tìm theo phiên bản/package, chip dự án; mỗi hàng dẫn tới chi tiết. Tạo mới dùng 3 bước:

| Bước | Nội dung |
|---|---|
| Chọn bản phát hành | APK trong kho, tự điền package/version/hash; không chỉnh metadata của APK |
| Nơi triển khai & người duyệt | Môi trường, thiết bị hợp lệ, Approver được phân công; loại requester |
| Kiểm tra & gửi | Tóm tắt/lý do; `Lưu bản nháp` thứ cấp, `Gửi duyệt` chính |

Không có thiết bị: empty state ghi rõ dự án chưa cấu hình đích, hướng liên hệ Admin; không cho gửi rồi lỗi âm thầm. Khi đổi môi trường, bỏ lựa chọn thiết bị không còn hợp lệ.

Rollback bắt đầu từ lịch sử của đúng thiết bị, prefill bản đích và baseline. Badge lớn “Quay lại phiên bản trước”; xác nhận ảnh hưởng nhưng không bỏ bước duyệt mới.

#### W-D03 · Chi tiết yêu cầu dùng chung

Theo ảnh người dùng duyệt ngày 15/12: tiêu đề Chi tiết yêu cầu, tabs `Tổng quan · So sánh APK · Bằng chứng · Nhật ký yêu cầu`. Không có card APK/trạng thái phía trên hoặc khối Hoạt động mới nhất bên cạnh.

Tổng quan chỉ có một card Thông tin yêu cầu: môi trường/thiết bị, người tạo/người duyệt, thời điểm tạo theo giờ Việt Nam, lý do và mã yêu cầu rút gọn kèm sao chép đầy đủ. Dữ liệu lấy theo các ID của chính yêu cầu; không thay người tạo bằng tài khoản đang đăng nhập hoặc lấy thiết bị đầu tiên của môi trường. Không hiển thị Revision, hash, card APK và bảng Lượt duyệt rỗng ở đây; bằng chứng/so sánh và trang ký giữ chi tiết cần thiết.

Nút thao tác nằm cuối card, căn phải và tự xuống dòng trên mobile. Developer quản lý yêu cầu của mình: sửa/gửi/rút/gửi lại theo trạng thái; Approver được giao có Từ chối / Xem và ký duyệt, người có lượt duyệt hợp lệ có hành động hủy/chuẩn bị triển khai theo quyền; Admin chỉ có hành động giám sát như hủy khẩn cấp khi được phép, không tự có quyền Developer hoặc Approver. Giữ nguyên hộp xác nhận, revision/idempotency, kiểm freeze, kiểm chủ thể và đối soát kết quả. Trang ký vẫn thể hiện tiến độ nhóm nếu cần nhiều người duyệt.

### 8.6. Các màn Approver

#### W-P01 · Chờ duyệt

Chỉ liệt kê yêu cầu được giao trong phạm vi quyền. Hàng/card: version, người gửi, thiết bị, thời gian chờ, cảnh báo và tình trạng vòng duyệt. CTA `Xem yêu cầu`, không ký ngay từ hàng bỏ qua review.

Nếu chính sách hai người: hiển thị “Đã ký 1/2”, người đã ký theo quyền và trạng thái còn chờ. Approver ký xong không được diễn đạt là đã đủ quyền cài khi quorum chưa đạt.

#### W-P02 · Review và ký

```text
┌──────────────────────────────────────────┬───────────────────────────────┐
│ ReleasePass · v2.0 → Pixel 7              │ PHIÊN KÝ                      │
│ Chờ bạn duyệt · Developer gửi yêu cầu    │ 1. Xem và so sánh     [x]      │
├──────────────────────────────────────────┤ 2. Kiểm tra bản cần ký         │
│ Bản đang cài        Bản đề nghị          │ 3. Xác thực và ký              │
│ v1.0 · #1           v2.0 · #2            │                               │
│ Quyền Android: +1 quyền mới              │ Thẻ: của tutu                 │
│ [Xem quyền] [Hash và chứng chỉ ▾]        │ Lượt ký: 6                    │
│                                          │ [Tiếp tục kiểm tra]            │
│ Lý do: ...                              │                               │
└──────────────────────────────────────────┴───────────────────────────────┘
```

Desktop dùng vùng nội dung 8 cột + panel bước 4 cột; mobile xếp dọc, CTA ở cuối từng bước. Bản so sánh không trùng hệt JSON thô: version/package/chứng chỉ, permission thêm/bớt, hash và baseline trình bày thành hàng so sánh, tô rõ thay đổi.

Luồng ký:

1. **Xem và so sánh:** tải request/comparison, hiển thị cảnh báo; xác nhận đã kiểm tra APK.
2. **Bản cần ký:** lấy descriptor/challenge; tóm tắt action, version, thiết bị, request/revision và hiệu lực. Nếu lỗi, lỗi nằm ở bước này; nút ký vẫn khóa.
3. **Thẻ & PIN:** thành phần cục bộ kiểm chủ thẻ, thẻ còn dùng được và hạn mức; nhập PIN, CTA `Ký duyệt phiên bản 2.0`. Không hiển thị ô PIN ở React cha.
4. **Kết quả:** chỉ báo đã ký/đã duyệt khi backend xác minh; hiển thị vòng duyệt và CTA `Xem triển khai` nếu đủ điều kiện. Quota thiếu có link đến Hạn mức, không tự nhận khoản cấp thay người dùng.

Đổi revision, APK, thiết bị, baseline hoặc challenge hết hạn: bỏ xác nhận cũ và yêu cầu xem lại. Không giữ sẵn checkbox “Tôi xác nhận ký” khi chưa có descriptor. `Từ chối` là action phụ có dialog lý do; `Hủy lượt duyệt` chỉ hiện đúng chủ/trạng thái và nêu không gỡ APK đã cài.

#### W-P03 · Thẻ của tôi

Header chủ thẻ/ảnh, trạng thái nghiệp vụ và `Kết nối thẻ`. Tabs nội bộ: `Tổng quan · Hồ sơ · PIN & bảo mật · Biên nhận`.

Tổng quan đặt ba khối theo thứ tự:

1. **Kết nối:** dịch vụ thẻ, đầu đọc, tên ảnh đang chọn, chủ thẻ sau khi đọc, bước tiếp theo. Không đổ đường dẫn `.nvm` vào tiêu đề.
2. **Thông tin cần dùng:** trạng thái thẻ, số lượt nhập PIN còn lại, cảnh báo hết hạn nếu có. Card ID/key version/fingerprint nằm trong mở rộng “Thông tin kỹ thuật”.
3. **Liên kết nghiệp vụ:** `Xem hạn mức ký`, `Đổi PIN`, `Xem biên nhận`; không đặt ba form nghiệp vụ dài cùng trang.

PIN & bảo mật: PIN cũ/mới/xác nhận; nhắc đúng 6 số cho PIN mới; lỗi/success ngay tại nút. Thành công kết thúc phiên thẻ, xóa ô và hiện `Kết nối lại bằng PIN mới`. Không hiện lại PIN vừa đổi.

Hồ sơ hiển thị định danh/ảnh chỉ đọc với Approver theo chính sách; email có thao tác riêng nếu được phép. Nhãn “Liên hệ Admin để sửa định danh/ảnh”; không vẽ nút gửi yêu cầu tự động khi chưa có API.

Biên nhận: số đang lưu `2/32`, archive lên server và ACK sau kiểm chứng. Nếu archive chưa hoàn tất, giữ “Chờ đối soát”; không cho xóa bằng nút dọn bộ nhớ tùy ý.

#### W-P04 · Hạn mức ký

Trên cùng: `Lượt còn lại`, trạng thái đồng bộ và `Đọc lại từ thẻ`. Bên dưới tabs `Chờ nhận · Lịch sử`.

Mỗi khoản chờ nhận có số lượt/lý do/người cấp/hạn nhận và `Nhận 7 lượt`. Click mở sheet hoặc vùng cục bộ ngay tại trang: khoản đã điền sẵn, kết nối đúng thẻ, nhập PIN, ký nhận. Không yêu cầu chép grant UUID hoặc tìm lại form ở trang ký APK.

Thành công: “Đã nhận 7 lượt”, số dư đọc lại và dòng lịch sử mới. Backend/thẻ chưa đối soát xong thì hiển thị riêng, không cộng số giả tại client. Khoản hết hạn/đang đối soát không có nút nhận mới.

#### W-P05 · Triển khai

Danh sách chỉ ra job nào mình chuẩn bị, trạng thái và thiết bị. Từ yêu cầu đã đủ duyệt có CTA `Chuẩn bị triển khai`, giữ sẵn context.

Trang chi tiết có 4 vùng:

1. **Bản sẽ cài:** app/version/package và đích. App quản lý ReleasePass khác APK đích.
2. **Kiểm chứng:** chữ ký, hiệu lực/quorum, quyền/thẻ, policy/freeze, thiết bị/runner và hash APK; trạng thái từng điều kiện từ backend. Kết quả có thời điểm kiểm tra, commit vẫn kiểm lại.
3. **Xác nhận:** người prepare, thiết bị, tác động release/rollback; CTA `Triển khai lên Pixel 7`. Chỉ đúng preparer còn Approver được chạy.
4. **Tiến trình/kết quả:** các trạng thái thật của job. `PREPARED` chưa cài; `STARTED` đã bắt đầu; `SUCCEEDED/FAILED/UNKNOWN` theo server. Không vẽ chi tiết “đang xác minh từng byte” nếu không có event thật.

Thành công hiển thị version/hash quan sát và tên thiết bị. Có hướng dẫn mở APK từ launcher khi APK có launcher activity; không mặc định coi thành công cài đặt là đã mở app. Nút “Mở ứng dụng” chỉ thiết kế như tính năng có điều kiện nếu runner có hợp đồng được xác thực; không giả có API đó.

UNKNOWN/mất phản hồi: banner “Chưa xác định kết quả”, giữ job ID và `Kiểm tra lại trạng thái`. Không hiện `Cài lại` tự động hoặc nút tự đánh dấu thành công.

### 8.7. Lịch sử, bằng chứng và APDU

- Lịch sử có filter dự án, thiết bị, action, thời gian; timeline nối yêu cầu → approval → deployment. CSV theo quyền và đúng phạm vi dữ liệu backend.
- Bằng chứng hiển thị riêng SHA-256 APK, chứng chỉ Android, public key thẻ và chữ ký phê duyệt. Có chú thích ngắn, mở raw JSON khi cần trình bày lab.
- APDU cá nhân nằm trong drawer “Giao tiếp thẻ của thao tác này”; Admin có monitor hệ thống theo hợp đồng. Không cho thành viên đọc log phiên người khác.
- Mỗi dòng: tên thao tác, thời gian, TX/RX, SW và thời lượng. Nội dung PIN/hồ sơ/ảnh che ngay tại nguồn; không gửi raw rồi chỉ che bằng CSS.
- Nhóm các lệnh phụ thuộc cùng thao tác khi có context đáng tin; không gắn correlation ID giả. Poll/read tự động để dưới “Lệnh hỗ trợ” cho log dễ hiểu.
- `9000` ở SELECT chỉ ghi “Chọn applet thành công”; không gắn badge “PIN hợp lệ” hoặc “Đã ký duyệt”.

### 8.8. Mapping triển khai UI

| Thiết kế | Route hiện hành có thể tái sử dụng | Nguồn dữ liệu |
|---|---|---|
| Quản trị | `/admin/users`, `/admin/projects`, `/admin/cards`, `/admin/quota-grants`, `/admin/environments`, `/admin/audit` | API quản trị trong OpenAPI |
| APK/yêu cầu | `/projects/:id/artifacts`, `/projects/:id/requests`, `/requests/:id` | Artifact/request/comparison/history |
| Review/ký | `/approvals/inbox`, request detail và view ký cục bộ | Challenge/approval + bridge Oracle |
| Triển khai | `/deployments` và chi tiết theo job | Prepare/verification/job + runner qua bridge |
| Thẻ/PIN/biên nhận | `/my-card`, `/my-card/pin`, `/my-receipts` | Registry + dữ liệu thẻ được phép |
| Hạn mức | `/my-quota` | Grants/ledger + thao tác ký nhận |
| Lịch sử | `/projects/:id/history` | API lịch sử/CSV |

Tabs/drawer mới là cách trình bày, không buộc đổi URL hoặc API. Nhóm web quyết định route con khi xây và cập nhật deep link; giữ đường cũ hoặc redirect hợp lý. Bố cục frame cục bộ cũng cần được nhóm bridge chỉnh cùng theme để không còn một “trang web thứ hai” lạc tông; vẫn giữ cách ly PIN/origin.

### 8.9. Nghiệm thu thiết kế và bàn giao

1. Vẽ đủ các màn W-A01…05, W-D01…03, W-P01…05 và màn chung login/tài khoản/lịch sử.
2. Mỗi màn có loading, empty, success, lỗi, thiếu quyền và điều kiện khóa nút; không chỉ vẽ màn đầy dữ liệu đẹp.
3. Kiểm tra 1440, 1280, 768 và 390px; nút/nhãn căn hàng, không tràn ở tên/UUID dài, phóng to trình duyệt 200% vẫn thao tác được.
4. Thử kịch bản mới: tài khoản → membership → ảnh trống → cấp thẻ → đăng nhập chủ → Connect → PIN. Kiểm cả thẻ đã cấp/sai chủ/khóa PIN.
5. Thử riêng nhận hạn mức, ký phát hành, triển khai và rollback; không bắt chép ID để chuyển bước.
6. Admin thuần không thấy nút upload/ký/cài; Developer không có PIN; Approver không có quản trị/upload. Multi-role không lặp menu.
7. Nghiệm thu tương phản/focus/bàn phím, lỗi gần nút, không lộ PIN/token/hồ sơ trong APDU hoặc URL.
8. Bàn giao token, component, màn desktop/mobile, prototype luồng và mapping API; ghi rõ phần đã có/đề xuất thiếu API. Lần cập nhật docs này không tạo prototype chạy hoặc thay giao diện thực tế.

## Bổ sung UI web ngày 14/12/2026

Trang mở đầu: Admin → Tổng quan hệ thống; Developer → Yêu cầu phát hành; Approver → Chờ duyệt. Với hai vai trò cùng dự án, ưu tiên Chờ duyệt và giữ đầy đủ menu nghiệp vụ được cấp.

Thẻ của tôi có bốn tab: Thông tin thẻ, Hồ sơ, PIN & bảo mật, Biên nhận. Menu chính bỏ Đổi PIN/Biên nhận trùng lặp; Hạn mức ký giữ riêng. Hình thẻ sử dụng dữ liệu thật của chủ tài khoản từ backend, không biểu thị rằng thẻ đã được cắm hoặc xác thực PIN. Trạng thái dịch vụ thẻ toàn cục và kết nối của phiên thao tác phải được phân biệt rõ.

Trong Người dùng → Chi tiết, Admin có Đặt lại mật khẩu và Xóa tài khoản. Dùng cửa sổ riêng cho từng thao tác; reset yêu cầu mật khẩu mới/nhập lại/lý do, xóa yêu cầu gõ đúng tên tài khoản/lý do và giải thích giữ lịch sử. Không có nút xem mật khẩu/PIN cũ. Tài khoản đã xóa chỉ đọc, không kích hoạt lại. Có lọc danh sách Đã xóa · giữ lịch sử.

Quên PIN: điều hướng quản lý thẻ đúng username, thu hồi rồi cấp thẻ mới; đây là thay thẻ, không phải ghi đè PIN hoặc giải mã lại bằng quyền Admin web.

## 2026-12-14 — Trải nghiệm kết nối, tài khoản và mạng

- Bỏ chip Dịch vụ thẻ và observer iframe khỏi layout. Approver bỏ mục Thông tin kỹ thuật; giữ thao tác kết nối/xác thực cần thiết.
- Khung Oracle căn select và nút kết nối cùng đáy, đổi sang bố cục responsive. Frame tự gửi chiều cao qua message kiểm origin/source/flow/operation_id, web giới hạn 180–1200px. Không còn cố định khoảng trắng cao 25rem khi chưa thao tác.
- Thêm `/account` cho cả ba vai trò, có tên đăng nhập, trạng thái, dự án/vai trò và đổi mật khẩu. Sidebar có Tài khoản; menu góc phải chỉ giữ tên/Đăng xuất, bỏ hai mục trùng người dùng yêu cầu.
- Tách mã theo trang (React.lazy), giữ sidebar/header trong lúc mở trang. Cache thường trong bộ nhớ tăng 15→30 giây, dữ liệu kiểm quyền/thẻ/decision vẫn đọc mới; không refetch danh mục chỉ do focus cửa sổ. Khi nền cập nhật dùng status cho trình đọc màn hình, không đẩy nội dung xuống do banner tải lại. Tìm người dùng debounce 250ms.
- Bản build đã đo: main JS 605.18 kB → khoảng 401 kB, gzip 181.61 kB → khoảng 127 kB; phần còn lại tải theo trang. Đây là giảm tải ban đầu và request lặp, không tuyên bố mọi độ trễ mạng đã bị loại bỏ. Kiểm tra web thật: chuyển Người dùng → Tài khoản → Người dùng trong 30 giây có 0 request danh sách bổ sung. Ba role mở đúng trang Tài khoản; frame Oracle căn hàng và chiều cao 298px trước kết nối.


## Cập nhật 15/12/2026: Card ID và ký duyệt

Thẻ mới nhận serial tự cấp theo CARD_SERIALS.md, ví dụ `RP-2026A-0001`. Thẻ UUID cũ giữ ID, PIN và dữ liệu. API tiếp tục nhận/trả Card ID dạng string; không ép UUID ở web/app/bridge.

Approver ký qua 4 màn: **So sánh APK → Nội dung ký → PIN và ký duyệt → Kết quả**. Mỗi lần chỉ hiện một màn, Tiếp tục/Quay lại; không có khối kết quả chờ sẵn. Thay đổi nội dung hoặc hết phiên sẽ quay về so sánh và bỏ xác nhận cũ. Backend vẫn quyết định quyền, hiệu lực, chữ ký và điều kiện triển khai.


### Màn ký theo mẫu đã duyệt

Bước kiểm tra APK dùng một thẻ tóm tắt bản đang cài → bản đề nghị, package, thay đổi nội dung/chứng chỉ và số quyền thay đổi khi có. Liên kết Xem so sánh chi tiết mở tab so sánh của đúng yêu cầu; không lặp bảng chi tiết. Nút từ chối nằm trong footer cùng nhóm hành động, nhập lý do qua dialog giữa màn hình. Các bước sau và mọi kiểm tra bảo mật giữ nguyên.


### Nội dung ký và PIN theo mẫu duyệt

- Bước 2: một thẻ nội dung, package và các dòng thao tác/phiên bản, môi trường/thiết bị, người duyệt/hạn phiên. Quay lại bên trái, Từ chối và Xác nhận và tiếp tục bên phải.
- Bước 3: tiêu đề Xác nhận bằng PIN, ngữ cảnh bản phát hành/thiết bị, thẻ đang kết nối và một input PIN 6 chữ số có nút mắt; footer Quay lại/Từ chối/Ký duyệt nằm trong khung cục bộ. Chỉ ghi Đã kết nối sau khi đối chiếu đúng chủ thẻ. UUID cũ rút gọn trên thẻ nhỏ, giữ đầy đủ ở thuộc tính truy cập; serial mới hiển thị nguyên.
- PIN không được gửi bằng postMessage hoặc API backend web. Lỗi PIN dùng số lượt thực; khóa thẻ giữ nguyên qua reconnect/restart theo applet. Trạng thái từ chối/ký đều nhận từ backend. Cơ chế giao tiếp nội bộ được ghi trong CONTRACT_DECISIONS.md.
