# ReleasePass — Đặc tả Android: chức năng, API và UI/UX theo 3 vai trò

Ngày: 06/12/2026. **Tài liệu bàn giao cho nhóm app, chưa triển khai thay đổi mã nguồn Android.** Backend/bridge đã chuyển sang ba vai trò; nhóm app cần cập nhật quyền theo [ma trận chung](ROLE_SPEC_3.md) và các màn hình/API bên dưới trước khi nghiệm thu. Repo `Smart-Card` dùng Kotlin/Views/XML, Live `com.example.smartcard`; Preview không chứng minh Oracle thật.

> **Bản bàn giao đầy đủ trong một file.** Chức năng/API ở các mục đầu; quy chuẩn UI/UX tại mục 8, thiết kế màn hình và luồng tại mục 9. Thiết kế giao diện là đề xuất, chưa được áp dụng vào sản phẩm. Khi bố trí menu, ưu tiên phần UI/UX mới; quyền, điều kiện nghiệp vụ và API vẫn phải giữ nguyên.

## 1. Kết nối và trách nhiệm

```text
App Android → Backend FastAPI → PostgreSQL/kho APK/audit
App Android → Bridge trên laptop → Windows PC/SC → Applet Oracle V3
Approver → yêu cầu triển khai → Runner trên laptop → ADB → Emulator đích
```

Backend dev 8001, bridge 8766. Emulator dùng ADB reverse về `127.0.0.1`; không dùng localhost của điện thoại như thể đó là laptop nếu chưa có reverse. Cài app quản lý lên một emulator không tự đăng ký emulator đó làm thiết bị triển khai của mọi dự án.

App giữ token phiên trong RAM, mã ghép nối bridge trong RAM và PIN chỉ trong thao tác đang thực hiện. Không chứa private key của thẻ hoặc runner credential. Không ký ECDSA thay applet. Backend quyết định quyền ở từng request; app và web dùng chung dữ liệu, trạng thái và chính sách.

## 2. Điều hướng theo vai trò

| Role | Màn hình chính | Chức năng không được mở chỉ vì đăng nhập |
|---|---|---|
| Admin | Tổng quan, dự án, người dùng, thành viên, thẻ/hồ sơ/ảnh, hạn mức, môi trường/runner, audit | Upload/ký/cài nếu chưa có membership tương ứng |
| Developer | Tổng quan, chọn dự án, kho APK, yêu cầu, lịch sử/rollback, tài khoản | PIN, cấp thẻ, ký duyệt, triển khai |
| Approver | Tổng quan, hàng chờ, thẻ, đổi PIN, hạn mức, triển khai, lịch sử/biên nhận, tài khoản | Tạo tài khoản, cấp thẻ/hạn mức, upload APK nếu không có thêm Developer |

Hợp quyền theo dự án đang chọn; không còn picker Operator/Auditor. Truy cập deep link, screen registry và repository cũng phải kiểm quyền, không chỉ ẩn tab.

## 3. Admin cần xây

- Tạo/khóa tài khoản và tạo dự án. Màn thành viên ghi rõ dự án đích, chọn user và Developer/Approver, hiển thị quyền đã gán và gỡ từng quyền. Thay đổi dự án không tự đổi role của user.
- Quản lý policy package/chứng chỉ, environment/device/runner; không đưa runner token vào chức năng thẻ.
- Tạo/chọn ảnh Oracle qua bridge khi laptop hỗ trợ. Hiển thị tên ảnh, Slot ID, ảnh trong đầu đọc và thông tin thẻ thực tế sau Connect; chưa đọc không gán bừa chủ thẻ.
- Cấp mới cho user đủ Approver: hồ sơ, ảnh và PIN ban đầu 6 số; backend tạo enrollment/Card ID, thẻ sinh public/private key. Không cá nhân hóa lại ảnh đã cấp.
- Form nhận ảnh PNG/JPEG hợp lệ, nén bản sao phù hợp giới hạn thẻ trước khi gửi; không báo toàn bộ cấp thẻ thất bại nếu thẻ đã cấp nhưng bước ảnh chưa hoàn tất.
- Cập nhật định danh/ảnh thẻ có chủ thẻ xác nhận PIN; đọc lại và đối chiếu trước khi báo thành công. Không cho sửa mã nhân viên bất biến bằng UI.
- Thu hồi backend và ghi trạng thái xuống thẻ là hai bước hiển thị riêng; đổi chu kỳ PIN/khóa; tạo/hủy khoản hạn mức có hạn nhận.
- Giám sát/audit/sự cố; không có chức năng xem lại PIN, reset retry hoặc tự mở lại thẻ đã thu hồi khi chưa có API/appet hỗ trợ.

## 4. Developer cần xây

- File picker chọn APK, kiểm dung lượng và upload có tiến trình; backend đọc metadata/hash/chứng chỉ. Tải lại file trùng có thể dùng artifact hiện có, không tạo phiên bản giả.
- Danh sách yêu cầu, tạo/sửa draft của mình, chọn đúng project/APK/environment/device/approver và lý do, gửi/rút/gửi lại đúng trạng thái.
- Review so sánh/kiểm chứng chỉ đọc, theo dõi tiến trình ký/cài, tải APK và xem lịch sử trong dự án.
- Tạo rollback từ deployment cũ; không dùng nút ADB hoặc ký thay Approver.

## 5. Approver cần xây

### Kết nối và PIN

1. Chọn dịch vụ/đầu đọc, Connect. Đọc applet version, Card ID, User ID và retries; đối chiếu account/registry.
2. Hiển thị rõ: chưa cấp; đúng thẻ nhưng chưa nhập PIN; sai chủ; bị thu hồi; PIN khóa; mất kết nối. **Chưa xác thực sau Connect là trạng thái bình thường**.
3. Chỉ bật xác thực khi đúng chủ, đã cá nhân hóa và còn lượt. Ô nhập ghi PIN 6 chữ số, không gọi OTP. Legacy PIN cũ 6–12 số chỉ để tương thích thẻ đã tồn tại, PIN tạo/đổi mới đúng 6 số.
4. Nhập PIN → bridge kiểm OwnerPIN và proof ECC → backend xác nhận phiên. Không báo xác thực đầy đủ chỉ dựa vào SELECT/GET_INFO trả 9000.
5. Đổi PIN ở màn riêng: PIN cũ/mới/xác nhận, chỉ gửi một lần, xóa input, báo kết thúc phiên và dùng PIN mới khi kết nối lại. Không tự retry nếu kết quả chưa rõ.

### Hồ sơ, ảnh, hạn mức và biên nhận

- Đọc hồ sơ/ảnh thật từ thẻ, phân biệt bản đồng bộ backend. Chủ thẻ tự sửa email; các trường định danh/ảnh do Admin xử lý có consent.
- Nhận khoản cấp tại Hạn mức: tự điền grant ID từ khoản đã chọn, hiện số lượt/lý do/hạn nhận, PIN ký nhận, đọc lại số dư. Không mở review APK để nhận lượt.
- Danh sách giao dịch/biên nhận có actor, request/grant, counter và chữ ký; giữ số lớn dưới dạng chuỗi số thập phân, không dùng kiểu float.
- Archive lên backend, xác minh rồi ACK để giải phóng lô trên thẻ; không xóa/ghi đè biên nhận chưa được lưu.

### Duyệt và triển khai

1. Chọn yêu cầu được phân công; xem bản đang cài/bản đề nghị, hash/chứng chỉ/permissions và cảnh báo.
2. Xác nhận đã xem, lấy descriptor/challenge gắn đúng phiên. Đối chiếu nội dung TLV V3 với review trước khi bật nút ký.
3. Chủ thẻ nhập PIN cho quyết định, gửi tới bridge; bridge nhận signed ticket, gửi APDU, trả receipt. Backend xác minh trước khi báo approved.
4. Hủy duyệt là thao tác ký riêng, không tiêu thêm lượt và không tự gỡ ứng dụng đã cài.
5. Màn Triển khai thuộc Approver: xem kiểm chứng, chọn device/runner, prepare và xác nhận chạy. Không bắt nhập PIN lần nữa chỉ để cài nếu hợp đồng triển khai không yêu cầu; vẫn cần approval hợp lệ.
6. Runner kiểm hash file thực, chữ ký, trạng thái/quyền và consume approval trước ADB. Ghi nhận hash/version quan sát thật, không chỉ kiểm HTTP 200.
7. UNKNOWN/mất phản hồi: đọc lại trạng thái và đối soát cùng job; không tự cài lặp. Rollback cũng phải có request và chữ ký riêng.

## 6. Nhóm API và chỗ cần đổi

| Nhóm | Cách tích hợp |
|---|---|
| Auth/me/projects/members | Backend REST; gán quyền do Admin; xóa lựa chọn role cũ sau migration |
| Artifacts/releases/comparison/verification | Backend REST theo quyền dự án; không tính hash thay backend |
| Cards/enrollment/policy/revoke/profile-access | Backend cấp bằng chứng; bridge thực thi thao tác trên đúng thẻ |
| `/readers`, `/connect`, `/session`, `/verify-pin`, `/change-pin` | Bridge loopback, Bearer phiên app + pairing RAM; PIN không gửi vào backend |
| `/profile`, `/profile/photo`, `/quota`, `/quota/claim`, `/receipts` | Bridge có kiểm quyền/challenge; đối chiếu backend sau thao tác |
| Signing challenges, `/decisions/sign`, `/decisions/complete` | Phối hợp backend/bridge; validate descriptor/receipt, giữ domain/counter/keyVersion |
| Prepare deployment và `/deployments/{id}/run` | Backend/bridge đã dùng Approver; nhóm app cần cập nhật repository Android theo hợp đồng mới |
| Runner commit/report | Runner trên laptop thực hiện; không chuyển token/ADB vào Android |

Schema chi tiết theo OpenAPI backend hiện hành và `Smart-Card/docs/BRIDGE_INTEGRATION.md`. Backend/bridge đã chuyển sang Approver; nhóm app phải cập nhật model/guard và nghiệm thu quyền thực, không ngầm xin thêm OPERATOR để che chênh lệch mô hình.

## 7. Phục hồi và nghiệm thu

- Không tự retry PIN, ký, cấp thẻ, đổi PIN hoặc nhận hạn mức. Nếu đã gửi mà mất phản hồi, ghi trạng thái chưa rõ và đọc lại bằng chứng để đối soát.
- Journal phục hồi mã hóa, không chứa PIN/token/pairing. Process death không tự khôi phục phiên thẻ hoặc xác nhận ký của người dùng.
- Test tài khoản mới qua toàn luồng cấp mới, đăng nhập, Connect, PIN đúng/sai, hồ sơ tồn tại, thẻ khác ID và restart giữ ID. Dữ liệu test dùng ảnh riêng, không reset ảnh của người dùng.
- Test quyền trực tiếp repository/API, đổi project, tài khoản nhiều role, self-approval và Admin thuần; thử Approver prepare/run sau khi cập nhật backend.
- Test real Oracle/PCSC, hash APK bị đổi, approval dùng lại, revoke/freeze/quorum/hết hạn, mất phản hồi, archive và rollback. Unit test codec không thay thế nghiệm thu trên thẻ thật.
- Bàn giao APK Live, cấu hình địa chỉ theo môi trường, danh sách test và giới hạn còn mở. Tài liệu/ảnh Preview không được dùng làm bằng chứng đã tích hợp Oracle.

<!-- UI_UX_INTEGRATED -->

## 8. Quy chuẩn thiết kế UI/UX

Phần này chứa quy chuẩn dùng chung để nhóm giao diện triển khai trực tiếp từ bản bàn giao. Cột/nội dung cho hai nền tảng được ghi rõ; áp dụng phần phù hợp với nền tảng của tài liệu.

### 8.1. Định hướng

ReleasePass là công cụ làm việc: người dùng cần biết việc nào đang chờ, ai chịu trách nhiệm và bước tiếp theo. Phong cách thống nhất: nền sáng, chữ rõ, xanh ngọc làm màu hành động, xanh đậm cho điều hướng. Hình khiên/thẻ chỉ làm nhận diện; không dùng hiệu ứng quét NFC hoặc vân tay để mô tả Oracle giả lập.

Mục tiêu thiết kế:

- Người mới nhận ra vai trò và dự án hiện tại ngay ở đầu màn hình.
- Một màn hoặc một bước có một hành động chính; thao tác nguy hiểm tách khỏi thao tác thường dùng.
- Tên người, dự án, APK và thiết bị là nhãn chính. UUID/hash đặt ở chi tiết có nút sao chép.
- Tách nghiệp vụ khỏi chẩn đoán: không hiển thị JSON/APDU dài làm nội dung chính.
- Web và Android dùng cùng thuật ngữ/trạng thái, nhưng có bố cục riêng phù hợp thiết bị.
- Không thêm quyền hoặc bỏ điều kiện bảo mật chỉ để giảm số bước.

### 8.2. Phạm vi và thứ tự ưu tiên tài liệu

| Tài liệu | Trách nhiệm |
|---|---|
| `ROLE_SPEC_3.md` | Quyền và điều kiện nghiệp vụ bắt buộc |
| `WEB_ARCHITECTURE_3_ROLES.md`, `APP_ARCHITECTURE_3_ROLES.md` | Chức năng và tích hợp |
| Tài liệu này | Màu, chữ, thành phần, quy tắc phản hồi và ngôn ngữ |
| `WEB_UI_UX_SPEC.md`, `ANDROID_UI_UX_SPEC.md` | Bố cục và luồng màn hình thiết kế mới |
| OpenAPI backend + hợp đồng bridge | API/schema và hành vi thật khi xây giao diện |

Đây là yêu cầu bàn giao, không xác nhận mọi cách bố trí/đường dẫn con đã có trong sản phẩm. Không tự tạo API giả để khớp bản vẽ. Nếu thiếu API, ghi rõ nhu cầu, giữ trạng thái “chưa hỗ trợ”, và thống nhất hợp đồng trước khi làm chức năng đó.

### 8.3. Hệ màu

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

### 8.4. Chữ, khoảng cách và hình khối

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

### 8.5. Thành phần dùng chung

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

### 8.6. Nhập liệu và phản hồi

1. Nhãn luôn ở trên ô nhập; placeholder chỉ gợi ý, không thay nhãn. Ghi đơn vị/định dạng ngay tại ô: “Số lượt ký”, “Hạn nhận · giờ Việt Nam”.
2. Ô lỗi có thông báo gần ô, giữ nội dung không nhạy cảm, đưa focus tới ô lỗi đầu tiên. Form nhiều lỗi có phần tóm tắt ở đầu form.
3. Khi gửi: khóa nút submit cùng ý định, đổi nhãn “Đang cấp thẻ…”, giữ rõ người/thẻ đang thao tác. Không cho double-submit tạo ý định mới.
4. Kết quả thành công hiển thị trong form: đối tượng + kết quả + bước tiếp theo. Không chỉ cuộn tới toast xa phía trên.
5. Mất phản hồi: “Chưa xác định kết quả. Kiểm tra trạng thái trước khi thực hiện lại.” Đối soát cùng operation/job; không tự phát lệnh ký, đổi PIN hoặc cài lại.
6. Lỗi hệ thống có “Chi tiết lỗi” chứa mã lỗi và mã tra cứu/copy. Không lộ PIN, token, khóa hoặc nội dung hồ sơ trong lỗi/log.
7. Nút khóa do thiếu điều kiện phải có lý do nhìn thấy được. Với người không có quyền, ẩn hành động; nếu mở URL trực tiếp, hiển thị trang từ chối quyền.

### 8.7. Thuật ngữ và trạng thái bắt buộc phân biệt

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

### 8.8. Thao tác thẻ và dữ liệu nhạy cảm

- Form PIN web nằm trong thành phần cục bộ khác origin của bridge; áp dụng cùng theme tại thành phần đó. React cha không đọc PIN, không giả lập bằng ô nhập ở trang chính rồi chuyển tiếp.
- Android nhập PIN trong dialog/màn xác nhận một thao tác; xóa sau hoàn tất/thoát/lỗi; không giữ qua đổi tài khoản hoặc process death.
- PIN/mật khẩu mặc định che; nút hiện tạm thời có nhãn truy cập và luôn trở về che khi đổi màn. Không cho copy PIN từ kết quả hoặc log.
- Ảnh/hồ sơ chỉ tải khi đúng quyền; không dùng cache công khai. Ảnh trên thẻ vẫn giới hạn theo hợp đồng; tệp gốc lớn được tối ưu bản sao và cho xem trước khi ghi.
- Ký nhận hạn mức, ký duyệt APK, đổi PIN là ba luồng độc lập. Không yêu cầu người nhận hạn mức đi qua form duyệt APK.
- Chỉ hiển thị bước/tình trạng đã được API hoặc APDU xác nhận. Không mô phỏng thẻ “đã quẹt” nếu chỉ nhận sự kiện click.
- Diện tích màn hình dành cho Card ID/fingerprint/khóa/hạn PIN là thông tin phụ có giải thích. Fingerprint là mã nhận dạng public key, không phải vân tay sinh học.

### 8.9. Trạng thái toàn màn hình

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

### 8.10. Khả năng truy cập và nội dung

- Web thao tác đủ bằng bàn phím, focus rõ, dialog trả focus đúng nơi mở, thông báo mới được trình đọc màn hình đọc. Không dựa tooltip-hover để báo lỗi.
- Android hỗ trợ TalkBack, cỡ chữ lớn, bàn phím số cho PIN; không dùng ô PIN tự tách 6 ô gây khó dán/đọc. Không khóa hướng ngang để che lỗi bố cục.
- Thời gian hiển thị giờ Việt Nam với nhãn múi giờ tại hạn dùng; phần chi tiết có thời gian đầy đủ. Dùng “Hết hạn lúc …” thay vì chỉ màu đỏ.
- Tên dài xuống dòng hợp lý; ID/hash có mở đầy đủ/copy; không buộc cuộn ngang cả trang để đọc một hash.
- Nhãn chính bằng tiếng Việt. Package, mã trạng thái chuẩn và APDU giữ nguyên ở phần kỹ thuật.
- Không dùng tên “Oracle phase 3–6 lab” làm tên môi trường trong thiết kế mẫu; dùng “Thử nghiệm Android”. Đó là ví dụ trình bày, không thay dữ liệu thật trong DB.

### 8.11. Bộ bàn giao cho người xây giao diện

1. Bộ token/component có normal, focus, loading, disabled, error, empty và success.
2. Mỗi luồng có wireframe, màn chính và trạng thái lỗi; thể hiện rõ vai trò, dự án và nguồn dữ liệu.
3. Dữ liệu mẫu đánh dấu “minh họa”; khi nối backend không dùng số liệu mẫu làm fallback.
4. Danh sách màn hình theo hai tài liệu UI/UX; giữ ma trận quyền/API hiện hành.
5. Review ở web desktop/tablet/mobile và Android chữ lớn, bàn phím mở, mất kết nối.
6. Nghiệm thu quyền/flow thật riêng với Oracle/runner; bản vẽ đẹp chưa chứng minh tích hợp.

Thứ tự đề xuất: chốt token và shell → thiết kế tài khoản/dự án → Admin cấp thẻ → Developer gửi yêu cầu → Approver nhận hạn mức/ký/triển khai → lỗi, lịch sử và APDU → bàn giao. Đây là thứ tự công việc để nhóm giao diện thực hiện, không phải yêu cầu build trong lần cập nhật docs này.

## 9. Thiết kế màn hình và luồng Android

Thiết kế chi tiết dưới đây đã gộp đầy đủ vào tài liệu này: bố cục, điều hướng, wireframe, từng vai trò, trạng thái và nghiệm thu. Không cần mở file UI/UX rời để đọc phần thiết kế. Đây là tài liệu bàn giao, không xác nhận giao diện đã được lập trình.

### 9.1. Định hướng thiết kế

Android là ứng dụng quản lý ReleasePass, không phải APK đích được phát hành. Người dùng xử lý công việc trên điện thoại; Oracle/thẻ giả lập và runner/ADB vẫn ở laptop. Giao diện không mô tả Android Emulator như một thẻ NFC vật lý.

Phong cách: nền sáng, header gọn, CTA xanh ngọc, card ít viền, chữ rõ, trạng thái bằng icon và chữ. Dùng thành phần native phù hợp nền tảng Kotlin/Views/XML hiện tại; không yêu cầu chuyển framework chỉ để áp dụng thiết kế.

Thiết kế chuẩn ở chiều rộng 360–430dp, nội dung một cột. Hỗ trợ màn lớn/tablet bằng rail và list/detail; thao tác được ở hướng ngang và cỡ chữ lớn. Không đưa bảng desktop nhiều cột vào một WebView rồi coi là giao diện app.

### 9.2. Khung ứng dụng

#### 9.2.1. Điều hướng dưới thống nhất

| Tab | Người được thấy | Nội dung |
|---|---|---|
| Trang chủ | Mọi tài khoản active | Việc cần xử lý, dự án hiện tại, cảnh báo liên quan |
| Công việc | Mọi tài khoản active | Nhóm thao tác theo quyền Admin/Developer/Approver |
| Dự án | Theo quyền đọc | Danh sách dự án, APK, yêu cầu, lịch sử và triển khai được phép |
| Thẻ | Admin hoặc tài khoản có Approver | Quản lý thẻ với Admin; thẻ cá nhân với chủ thẻ Approver |
| Tài khoản | Mọi tài khoản active | Đổi mật khẩu, kết nối dịch vụ, trợ giúp, đăng xuất |

Developer thuần có 4 tab; không giữ một tab Thẻ trống/khóa gây hiểu nhầm. Thứ tự tab còn lại ổn định. Tài khoản nhiều role vẫn tối đa 5 tab, không tạo thêm thanh Operator/Auditor hoặc thanh tab thứ hai.

Tab Công việc là hub ngắn, không phải danh sách 20 chức năng bằng nhau:

- **Admin:** Người dùng; Dự án & thành viên; Cấp hạn mức; Cấu hình triển khai; Audit. Thao tác thẻ đi vào tab Thẻ.
- **Developer:** Tải APK; Yêu cầu của tôi; Tạo yêu cầu; Lịch sử & rollback.
- **Approver:** Chờ tôi duyệt; Triển khai; Hạn mức ký; Biên nhận.
- Nhiều role: chia nhóm có tiêu đề và hợp quyền, không nhân đôi cùng chức năng. Không có nút “đổi role” tự cấp quyền.

Tab Thẻ của Admin có Approver tách hai mục rõ: **Quản lý thẻ** và **Thẻ của tôi**; không tự dùng PIN hoặc thẻ của người khác trong mục quản trị.

#### 9.2.2. App bar và chọn dự án

Trang cấp đầu có logo nhỏ/tên trang, tên dự án hiện tại và vai trò. Bấm tên dự án mở sheet có tìm kiếm, tên và vai trò từng dự án. Admin quản trị toàn hệ thống có nhãn tương ứng; không gán mọi form quản trị vào dự án đang chọn một cách ngầm định.

Đổi dự án tải lại quyền, nội dung và hành động. Nếu đang review/ký, bỏ xác nhận ngữ cảnh cũ. Không tự phát lại thao tác đang có kết quả chưa rõ. Rời form chưa gửi có xác nhận; PIN không được lưu trong draft.

Chi tiết dùng nút Back với tiêu đề ngắn. Back từ dialog PIN quay về bản tóm tắt, không tự gửi hoặc coi là từ chối yêu cầu. Deep link vẫn kiểm phiên/quyền/dự án tại repository/backend.

#### 9.2.3. Wireframe màn chính Approver

```text
┌───────────────────────────────────┐
│ ReleasePass            [Tài khoản]│
│ ReleasePass Demo ▾  ·  Approver   │
├───────────────────────────────────┤
│ Chào Tú                           │
│ Bạn có yêu cầu đang chờ xem xét.  │
│                                   │
│ CẦN XỬ LÝ                         │
│ v2.0 · ReleasePass                │
│ Developer gửi · Pixel 7          │
│ Chờ bạn duyệt                     │
│ [Xem và duyệt]                    │
│                                   │
│ THẺ CỦA TÔI                      │
│ Đã cấp · Chưa kết nối             │
│ 6 lượt ký còn lại                 │
│ [Kết nối]      [Xem hạn mức]       │
│                                   │
│ Gần đây                           │
│ v1.0 · Đã triển khai   10:30      │
├───────────────────────────────────┤
│ Nhà   Việc   Dự án   Thẻ   Tôi    │
└───────────────────────────────────┘
```

Đây là dữ liệu minh họa. Số lượt/việc chờ chỉ hiển thị khi đã có dữ liệu thật, không dùng giá trị mẫu trong chế độ Live.

### 9.3. Thành phần đặc trưng Android

| Thành phần | Thiết kế |
|---|---|
| Bottom navigation | 4–5 mục, có nhãn; icon và tên được TalkBack đọc; không đè nội dung |
| Page header | App bar ngắn; mô tả một câu ở nội dung nếu cần |
| Card công việc | Version, đối tượng, trạng thái, người chịu trách nhiệm; một CTA |
| Bottom sheet | Chọn dự án, filter, chọn APK/thẻ/thiết bị; nội dung dài chuyển màn riêng |
| Dialog xác nhận | Một quyết định ngắn, tóm tắt đối tượng; không chứa toàn bộ form hồ sơ |
| Form toàn màn | Cấp thẻ, tạo yêu cầu, đổi PIN; bước hiện rõ ở đầu |
| Sticky action | Ở đáy vùng làm việc, trên thanh hệ thống/bàn phím; có padding chống che nội dung |
| Snackbar | Thông báo hỗ trợ; lỗi/cấp thẻ/ký phải có trạng thái bền ngay trong màn |
| Chi tiết kỹ thuật | Khối mở rộng, hash/UUID có copy; không là nội dung chính |

- Ô nhập có nhãn, lỗi và hướng dẫn; không bó hẹp chữ ở cỡ 16sp trở lên.
- Với danh sách, pull-to-refresh chỉ tải lại dữ liệu đọc. Không bao giờ dùng thao tác kéo để ký/claim/cấp thẻ/cài.
- Nếu nhiều trang dữ liệu: nút “Tải thêm” hoặc phân trang theo API; giữ vị trí cuộn khi trở về. Không gọi một trang là toàn bộ lịch sử.
- File picker dùng tài liệu hệ thống; không đòi quyền toàn bộ bộ nhớ khi chỉ cần một APK/ảnh. Hiển thị lỗi file bị thu hồi quyền đọc.
- Bàn phím mở không che CTA/ô lỗi. Không tự chia PIN thành 6 ô; một trường số được che dễ dùng và dễ hỗ trợ TalkBack hơn.

### 9.4. Màn chung

#### M-C01 · Đăng nhập và dịch vụ

Màn đăng nhập có logo nhỏ, tên app, username, mật khẩu, `Đăng nhập`; link `Thiết lập kết nối` thứ cấp. Không trộn server URL, pairing token và PIN thẻ vào form đăng nhập.

Trong Tài khoản → Kết nối:

- Máy chủ quản lý: địa chỉ, trạng thái, kiểm tra kết nối.
- Dịch vụ thẻ trên laptop: địa chỉ, ghép nối phiên khi cần; chỉ hiển thị cấu hình/thao tác nhạy cảm theo quyền.
- Thông tin thiết bị đích khi được phép; không hiện runner token.
- “Nâng cao” giải thích ADB reverse trong môi trường lab; không đưa lệnh PowerShell vào bước nghiệp vụ hằng ngày.

Hỗ trợ hai trạng thái độc lập: đăng nhập backend thành công nhưng dịch vụ thẻ offline; backend offline nhưng còn dữ liệu đọc được từ lần trước. Không gọi cả hai là “sai mật khẩu”.

#### M-C02 · Trang chủ

Ưu tiên một việc cần làm nhất và tối đa 2–3 số liệu được phép. Admin thấy việc quản trị, Developer thấy draft/yêu cầu của mình, Approver thấy yêu cầu được giao và thẻ/hạn mức. Không trải toàn bộ chức năng thành lưới icon nhiều hàng.

#### M-C03 · Dự án và lịch sử

Danh sách dự án có tên/vai trò; chi tiết có các mục `APK · Yêu cầu · Triển khai · Lịch sử` theo quyền. Người có quyền đọc vẫn vào xem chi tiết, nhưng không xuất hiện CTA mutate trái role.

Lịch sử dùng timeline hoặc danh sách ngày; filter trong sheet, chi tiết bằng chứng mở màn riêng. CSV/tải APK theo API hiện có; chỉ tạo nút share/export khi đầu ra và phạm vi được hỗ trợ. Không đưa token vào URL download.

#### M-C04 · Tài khoản

Username, tên, vai trò theo dự án; các hàng `Đổi mật khẩu · Kết nối · Hướng dẫn · Đăng xuất`. Đổi mật khẩu là màn riêng, không gọi là đổi PIN.

Đăng xuất xóa token/PIN/pairing và dữ liệu phiên nhạy cảm. Nếu đã gửi thao tác có kết quả chưa rõ, giữ tham chiếu phục hồi được phép theo hợp đồng, không giữ credential và không tự retry sau login.

### 9.5. Admin trên Android

#### M-A01 · Người dùng và thành viên

Danh sách tài khoản dạng hàng: avatar chữ cái, username/tên, trạng thái; search/filter và CTA `Tạo tài khoản`. Tạo xong có bước tiếp `Thêm vào dự án` với tên dự án rõ ràng.

Màn Gán quyền có dự án đích, tài khoản, hai lựa chọn Developer/Approver kèm mô tả. Review quyền đã có trước khi lưu. Admin toàn hệ thống hiển thị riêng; không cho thêm bằng picker role dự án.

Tài khoản mới tạo chưa có dự án: empty state ở lần login đầu tiên hướng liên hệ Admin; không đưa vào ReleasePass Demo mặc định.

#### M-A02 · Quản lý thẻ và cấp mới

Tab Thẻ của Admin: danh sách chủ thẻ + username, trạng thái, Card ID rút gọn/copy ở chi tiết. Đừng dùng avatar hoặc tên ảnh Oracle để kết luận danh tính thẻ.

Cấp mới là wizard toàn màn, mỗi bước tối đa một nhóm nhiệm vụ:

| Bước | UI |
|---|---|
| Chọn chủ thẻ | Danh sách tài khoản đủ Approver và điều kiện cấp mới |
| Chuẩn bị thẻ | Chọn ảnh Oracle hoặc tạo trống qua bridge; đọc lại danh tính và trạng thái |
| Hồ sơ & ảnh | Họ tên, mã nhân viên, đơn vị, chức vụ, email; picker ảnh và preview bản tối ưu |
| Kiểm tra & PIN | Tóm tắt chủ/thẻ/hồ sơ; PIN ban đầu + xác nhận; CTA Cấp thẻ |
| Kết quả | Card ID, chủ thẻ, trạng thái lưu hồ sơ/ảnh và bước đăng nhập của chủ thẻ |

Tạo/chọn ảnh Oracle là thao tác trên laptop qua bridge; nếu app chưa có API hoặc quyền đó, hiển thị “Chuẩn bị thẻ trên máy tính” và cho đọc lại. Không giả tạo ảnh bằng file Android riêng rồi gọi là Oracle card.

Ảnh lớn hợp lệ được tối ưu bản sao phù hợp giới hạn thật 32.000 byte; preview và thông báo nén, không thay tệp gốc. Không thiết kế crop/edit phức tạp nếu chưa cần cho nhận diện; ảnh mặc định là chữ cái khi chưa có ảnh.

Thẻ đã cấp/sai chủ/PIN khóa được hiển thị cụ thể; form cấp không cho ghi đè. Trường hợp ảnh lỗi sau khi đã cấp có CTA cập nhật ảnh, không lặp cá nhân hóa.

#### M-A03 · Sửa hồ sơ, thu hồi, cấp hạn mức

- Sửa định danh/ảnh: Admin chuẩn bị phần được phép, chủ thẻ nhập PIN trong màn consent riêng; đọc lại và đối chiếu. Mã nhân viên bất biến read-only.
- Thu hồi: chọn thẻ, lý do, xác nhận hậu quả; kết quả backend và ghi xuống thẻ tách riêng. Không dùng toggle bật/tắt.
- Cấp hạn mức: chọn chủ bằng tên, số lượt, lý do, ngày/giờ hạn nhận. Sau tạo ghi “Chờ chủ thẻ nhận”; không giả tăng số dư.
- Audit: danh sách sự kiện lọc được, chi tiết chỉ đọc. Cấu hình môi trường/runner là chức năng quản trị riêng; không nằm trong form PIN.

Form cấu hình dài có thể nhiều bước; nếu chưa triển khai chức năng app tương ứng, nêu rõ trạng thái bàn giao thay vì vẽ nút dẫn tới màn trống.

### 9.6. Developer trên Android

#### M-D01 · Kho APK và upload

Mỗi hàng có tên/package, version, dung lượng, thời gian; mở metadata đầy đủ ở detail. CTA `Tải APK lên` trong Công việc/đầu trang kho, không che nội dung bằng nhiều FAB cùng lúc.

Upload: picker `.apk` → tên/dung lượng → gửi → backend kiểm chứng → kết quả. Thể hiện upload/đang phân tích riêng nếu có dữ liệu thật. Giới hạn 100 MiB theo hợp đồng; không yêu cầu nhập hash hoặc chứng chỉ bằng tay.

Nếu file trùng: “APK này đã có trong kho”, dẫn artifact backend trả về. Nếu sai chữ ký/policy: nêu nguyên nhân cụ thể và mã tra cứu; không khuyên đổi tên file để qua kiểm tra.

#### M-D02 · Tạo/gửi yêu cầu

Từ chi tiết APK có CTA `Tạo yêu cầu`. Ba bước:

1. APK và phiên bản đã điền sẵn.
2. Môi trường, thiết bị, Approver đủ điều kiện và lý do.
3. Review, `Lưu nháp` hoặc `Gửi duyệt`.

Danh sách dài dùng sheet có tìm kiếm; mỗi mục cho thấy tên rõ, ID ở phụ nếu cần. Chưa có thiết bị/Approver thì chỉ rõ mục thiếu và liên hệ Admin, không để nút im lặng.

Xem chi tiết yêu cầu từ list/dự án, theo dõi timeline, sửa/rút theo trạng thái và quyền sở hữu. Requester không có đường tự ký dù tài khoản còn có Approver.

#### M-D03 · Rollback

Từ lịch sử thiết bị → bản cũ → `Yêu cầu quay lại bản này`. Màn review ghi bản đang cài, bản đích, thiết bị, lý do và Approver. Gửi yêu cầu mới, không cài trực tiếp hoặc tái dùng approval cũ.

### 9.7. Approver trên Android

#### M-P01 · Chờ duyệt

List yêu cầu được phân công, filter trạng thái; card gồm app/version, người gửi, thiết bị, thời gian và cảnh báo. Chạm mở review; không có swipe ký ngay. Từ chối yêu cầu phải có lý do và xác nhận đúng đối tượng.

Chính sách nhiều người: hiển thị “Đã ký 1/2”, người còn chờ theo quyền; trạng thái đã ký của bản thân không đồng nghĩa được triển khai.

#### M-P02 · Review và ký

Trên điện thoại, dùng chuỗi màn ngắn thay vì panel cạnh nhau:

```text
Yêu cầu v2.0
    ↓
So sánh APK → Kiểm tra bản cần ký → Xác thực thẻ & PIN → Kết quả
```

**Review:** tên app/version, requester, thiết bị, lý do; so sánh theo từng hàng “Đang cài / Đề nghị”. Permissions mới có badge và danh sách mở rộng; hash/chứng chỉ ở phần kỹ thuật. Không render JSON nguyên khối để người dùng tự tìm thông tin.

**Bản cần ký:** lấy descriptor/challenge từ backend đúng phiên; trình bày action, version, thiết bị, request/revision và hạn dùng. Checkbox xác nhận chỉ xuất hiện khi dữ liệu đã tải; đổi revision/baseline bỏ xác nhận cũ.

**Xác thực thẻ:** chọn/đọc thẻ, kiểm đúng chủ, còn lượt thử và quota. PIN là màn/dialog gắn với thao tác cụ thể:

```text
┌───────────────────────────────────┐
│ Xác nhận ký duyệt                 │
│ ReleasePass v2.0 · Pixel 7       │
│ Thẻ của tutu                     │
│ Sử dụng 1 lượt ký                │
│                                   │
│ PIN thẻ                          │
│ [● ● ● ● ● ●                ◉]  │
│                                   │
│ [Hủy]          [Ký duyệt v2.0]    │
└───────────────────────────────────┘
```

Luôn che PIN ban đầu; bàn phím số, không tự gửi khi nhập ký tự thứ sáu. Hiển thị số lượt còn lại sau phản hồi sai; không tự thử lại và không ghi PIN vào journal/log/analytics.

**Kết quả:** chỉ “Đã duyệt” khi backend chấp nhận; nếu đủ vòng duyệt có CTA `Xem triển khai`. Thiếu quota dẫn tới nhận khoản cấp rồi quay lại kiểm tra challenge; không ký tiếp với descriptor cũ đã hết hạn.

Nếu thẻ đã ký nhưng phản hồi backend chưa rõ, hiển thị “Cần đối soát” cùng operation cũ; không có nút ký mới như thể chưa làm gì.

#### M-P03 · Thẻ của tôi và PIN

Màn Thẻ hiển thị chủ/ảnh và trạng thái nghiệp vụ. Khu Kết nối có tên reader/dịch vụ, tên ảnh hiện tại và nút `Kết nối`. Sau đọc danh tính, trạng thái **“Đã kết nối · Chưa xác thực PIN”** là trạng thái bình thường, kèm CTA thích hợp.

Các mục con: `Hồ sơ · Đổi PIN · Hạn mức ký · Biên nhận · Thông tin kỹ thuật`. Không đặt form đổi PIN, cấp hạn mức, ký request và deploy cùng một ScrollView.

| Tình huống | Hiển thị / hành động |
|---|---|
| Không có reader/Oracle offline | Cách kiểm tra kết nối laptop; đọc backend vẫn dùng được |
| Chưa đọc danh tính | Không gán chủ thẻ bằng tên ảnh |
| Ảnh chưa cá nhân hóa | “Thẻ chưa được cấp”; liên hệ Admin; không mở form tạo PIN cho Approver |
| Sai chủ | Khóa PIN, yêu cầu chọn đúng thẻ |
| Đúng chủ, chưa PIN | Cho nhập/xác thực theo thao tác; không báo lỗi tài khoản |
| PIN sai | Báo còn bao nhiêu lần thật, giữ nguyên đối tượng, xóa giá trị PIN |
| Hết lượt thử | “Thẻ bị khóa PIN”; liên hệ Admin/cấp thay theo chính sách, không reset giả |
| Thu hồi/hết hạn | Lý do và bước phù hợp; không tự cho ký/cài |

Đổi PIN là màn riêng: PIN cũ, PIN mới đúng 6 số, xác nhận; điều kiện không trùng PIN hiện tại hoặc lần đổi trước. Thành công xóa input, kết thúc phiên và hướng kết nối bằng PIN mới. Đổi PIN không mô tả là đổi Card ID/cặp khóa ký.

Fingerprint và key version ở mục kỹ thuật có giải thích, không gọi fingerprint là vân tay. Hồ sơ/ảnh theo quyền hiện tại: Approver đọc, chỉ tự sửa email nếu được phép; định danh/ảnh do Admin quản lý có consent.

#### M-P04 · Hạn mức ký

Màn riêng gồm số dư/trạng thái đối soát, khoản chờ nhận và lịch sử. Khoản có số lượt, lý do, người cấp, hạn nhận; CTA `Nhận 7 lượt` mở xác nhận gắn sẵn grant.

Luồng nhận: review khoản → kết nối đúng thẻ → nhập PIN → ký nhận → backend ghi nhận → đọc số dư. Không nhập grant ID bằng tay và không chọn APK. Retry đọc/đối soát không biến thành claim mới.

#### M-P05 · Triển khai

Tiếp nối request đã đủ duyệt; show app/version, emulator, runner, người chuẩn bị. Review bằng chứng trước khi prepare; CTA chạy chỉ cho đúng người prepare còn Approver ở dự án.

Không yêu cầu PIN thêm chỉ để cài nếu hợp đồng runner không yêu cầu. Chữ ký duyệt, quorum, thời hạn, freeze, hash APK và quyền vẫn kiểm lại ở backend/runner.

Tiến trình là trạng thái thật, không animation chạy đầy 100% cố định. Tắt màn app hoặc quay lại không tự hủy job đã commit. Khi mở lại, đọc job cũ theo quyền trước khi tiếp tục.

Màn kết quả ghi rõ:

- `Đã cài và kiểm tra phiên bản` nếu backend báo thành công.
- Package/version/hash quan sát, tên và serial emulator ở chi tiết.
- “Mở app đích trong danh sách ứng dụng của emulator” nếu APK có launcher; không hứa app tự mở sau install.
- Thất bại/chưa rõ: lý do, mã tra cứu, `Kiểm tra lại trạng thái`; không cho tự chọn SUCCEEDED hoặc cài lặp.

#### M-P06 · Biên nhận và giao tiếp thẻ

Biên nhận đang trên thẻ và đã archive có tabs riêng; hiện số lượng `2/32`, counter và action ở từng hàng. Archive/ACK chỉ giải phóng khi backend xác minh, không có swipe xóa bằng chứng.

APDU là mục mở rộng sau thao tác: tên lệnh, SW, thời lượng, TX/RX được che nhạy cảm. Chủ thẻ chỉ xem log được phép của phiên/thao tác mình; monitor toàn hệ thống thuộc Admin. Không gọi SELECT 9000 là xác thực PIN thành công.

### 9.8. Trạng thái, phục hồi và khả năng truy cập

| Trường hợp | Yêu cầu UX |
|---|---|
| App chuyển nền/đổi tiến trình | Không lưu PIN; không tự khôi phục proof/consent; đọc lại trạng thái theo hợp đồng phục hồi |
| Đổi dự án/tài khoản | Xóa ngữ cảnh thẻ/descriptor và các lựa chọn không còn hợp lệ |
| Chưa rõ kết quả thao tác | Giữ tham chiếu phục hồi được phép, dẫn đối soát; không retry tự động |
| Backend/bridge mất kết nối | Phân biệt thành phần lỗi; giữ dữ liệu cũ chỉ xem với thời điểm cập nhật |
| Phiên hết hạn | Yêu cầu login lại, không giữ thao tác nguy hiểm ở trạng thái đã xác nhận |
| Không quyền sau refresh | Bỏ CTA, rời màn chứa dữ liệu không còn được phép; không giữ màn cache để thao tác |
| Font hệ thống lớn/TalkBack | Không cắt nhãn, mô tả icon/button; thứ tự đọc theo luồng |
| Bàn phím/edge-to-edge | Tôn trọng insets, giữ ô nhập/CTA/feedback nhìn thấy; không tràn dưới navigation bar |

Không dùng khóa màn hình/vân tay của laptop làm bằng chứng ECDSA. Nếu sau này thêm bảo vệ bằng sinh trắc học của Android, đó là lớp mở app riêng và phải thiết kế/đánh giá riêng; chưa thuộc tài liệu chức năng hiện tại.

### 9.9. Mapping với tích hợp hiện tại

| UI mới | Nhóm hợp đồng |
|---|---|
| Đăng nhập/tài khoản/dự án | Auth/me/projects/members |
| Admin người dùng/thẻ/cấu hình | Users/cards/enrollments/profile-access/policy/inventory |
| Upload/yêu cầu/rollback | Artifact/release-request/comparison/history |
| Kết nối/PIN | Bridge readers/connect/session/verify-pin/change-pin |
| Ký/nhận hạn mức | Backend challenge/ticket + bridge thao tác thẻ + receipt complete/reconcile |
| Deploy | Prepare/job/verification + runner qua bridge |
| Lịch sử/biên nhận/APDU | API đọc theo quyền, bridge trace đã được che |

Tên màn trong docs là định danh thiết kế, không khẳng định tên class/route Android sẵn có. Nhóm app ánh xạ vào navigation/repository hiện tại, kiểm quyền tại operation boundary. Thiếu hợp đồng thì ghi rõ trước khi làm; không đưa private key, runner token, ADB hoặc thuật toán ký thay thẻ vào APK.

### 9.10. Nghiệm thu và bàn giao cho nhóm app

1. Thiết kế đủ M-C01…04, M-A01…03, M-D01…03, M-P01…06; có trạng thái trống/lỗi/đang tải/mất kết nối/quyền bị gỡ.
2. Kiểm tra tối thiểu 360, 393, 430dp; hướng ngang, màn lớn, bàn phím mở và cỡ chữ hệ thống 200%. Giữ vùng chạm 48dp.
3. Thiết kế bottom nav/hub cho từng role và multi-role; không lẫn “Quản lý thẻ” với “Thẻ của tôi”.
4. Luồng tài khoản mới/cấp thẻ/PIN/Connect phải đi hết bằng UI; PIN có nhãn đúng, không có trạng thái im lặng sau khi bấm.
5. Review/ký, nhận hạn mức, đổi PIN và triển khai là các thao tác riêng, có consent đúng context; không yêu cầu chép ID.
6. Kiểm chứng thực tế Oracle qua bridge và runner sau khi nhóm app xây; mock/Preview không thay nghiệm thu Live.
7. Bàn giao component, token, màn từng trạng thái, prototype điều hướng và mapping API. Đợt docs này chỉ xác định thiết kế và tiêu chí, chưa cung cấp APK hay prototype chạy.
