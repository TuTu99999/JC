# ReleasePass — Phân quyền và chức năng theo 3 vai trò

Cập nhật: 06/12/2026. Backend, bridge và web đã áp dụng mô hình **Admin / Developer / Approver** bằng migration `0017`. Tài liệu này là hợp đồng quyền chung. **Android chỉ có tài liệu bàn giao cho nhóm app; mã nguồn Android không được thay đổi trong đợt gộp role này.**

> Bàn giao thiết kế UI/UX: [Web](WEB_UI_UX_SPEC.md), [Android](ANDROID_UI_UX_SPEC.md), [quy chuẩn chung](UI_UX_DESIGN_SYSTEM.md). Chỉ thiết kế trong docs; giữ nguyên quyền và luồng mật mã hiện hành.

## 1. Phạm vi và nhận diện vai trò

- Admin quản trị toàn hệ thống, biểu diễn bằng `is_admin`; không bổ sung một membership `ADMIN` khác với cơ chế hiện tại.
- Membership của dự án chỉ còn `DEVELOPER` và `APPROVER`. Một tài khoản có thể có vai trò khác nhau ở nhiều dự án.
- Chức năng triển khai của Operator chuyển sang Approver. Không còn vai trò Auditor riêng: thành viên được tra cứu trong dự án; Admin xem audit toàn hệ thống.
- Role được backend cấp, không lấy từ hồ sơ, tên ảnh thẻ, Card ID hoặc dữ liệu client tự gửi.
- App quản lý ReleasePass khác với APK đích được phát hành. Oracle chạy trên laptop; app Android dùng bridge cục bộ để giao tiếp thẻ.

## 2. Ma trận quyền bắt buộc

| Chức năng | Admin thuần | Developer của dự án | Approver của dự án |
|---|---|---|---|
| Đăng nhập, đăng xuất, đổi mật khẩu bản thân | Có | Có | Có |
| Xem dữ liệu dự án | Tất cả dự án | Dự án có membership | Dự án có membership |
| Tạo/khóa tài khoản, tạo dự án, gán/gỡ thành viên | Có | Không | Không |
| APK policy, môi trường, thiết bị, runner, khóa phát hành | Có | Không | Không |
| Upload APK | Cần thêm Developer | Có | Không |
| Lưu trữ/ẩn APK khỏi danh sách sử dụng | Có | Bản mình tải lên, theo trạng thái cho phép | Không |
| Tạo release/rollback, sửa draft, gửi/rút yêu cầu | Cần Developer, đúng chủ yêu cầu/trạng thái | Có, đúng chủ yêu cầu/trạng thái | Không |
| Xem/so sánh APK và kiểm chứng bằng chứng | Có | Trong dự án | Trong dự án |
| Từ chối hoặc ký duyệt | Cần Approver và được phân công | Không, trừ có thêm Approver đủ điều kiện | Được phân công, không phải requester |
| Ký hủy lượt duyệt chưa dùng | Cần thêm Approver, đúng chủ lượt duyệt | Không | Chủ lượt duyệt, còn điều kiện hợp lệ |
| Chuẩn bị và chạy triển khai | Cần thêm Approver | Không | Có, trong dự án; đúng người đã prepare |
| Cấp/thu hồi thẻ, chu kỳ PIN/khóa, hạn mức | Có | Không | Không |
| PIN, nhận hạn mức, hồ sơ/biên nhận thẻ cá nhân | Không quản lý PIN cá nhân thay chủ thẻ | Chỉ khi có thêm Approver và sở hữu thẻ | Thẻ của mình |
| Sửa định danh/ảnh chủ thẻ | Admin chuẩn bị; chủ thẻ xác nhận PIN để ghi thẻ đã cấp | Không | Gửi yêu cầu cho Admin; chỉ tự sửa email theo chính sách hiện tại |
| Lịch sử và CSV dự án | Có | Có | Có |
| Audit toàn hệ thống | Có | Không | Không |
| Hủy khẩn cấp, ghi nhận job UNKNOWN | Có, có lý do và đúng trạng thái | Không | Đối soát job được phép; không tự gán thành công |

Admin không tự có Developer/Approver. Tài khoản có nhiều vai trò chỉ được hợp quyền trong đúng dự án, không vượt các điều kiện về chủ sở hữu và trạng thái.

## 3. Chức năng Admin

1. Tạo tài khoản, kích hoạt/vô hiệu hóa; không vô hiệu hóa chính phiên quản trị đang dùng. Đổi mật khẩu tài khoản khác không được mô tả là đã có nếu chưa có API.
2. Tạo nhiều dự án; thêm tài khoản vào dự án được chọn và gán Developer/Approver; gỡ từng quyền có audit. Thêm vào dự án mới không tự gỡ dự án cũ.
3. Cấu hình package/chứng chỉ Android được phép, môi trường, thiết bị và runner. Thiết bị đích lấy từ cấu hình dự án, không cho người dùng thay lệnh ADB tùy ý.
4. Tạo ảnh Oracle trống độc lập, chọn ảnh vào đầu đọc, kiểm tra trước khi cấp. Tên ảnh và ID ảnh không phải danh tính chủ thẻ.
5. Cấp thẻ cho người có Approver: mã nhân viên, họ tên, đơn vị, chức vụ, email, ảnh và PIN ban đầu 6 chữ số. Backend tạo Card ID ngẫu nhiên; applet tạo khóa riêng. Một người chỉ có một thẻ ACTIVE.
6. Sửa hồ sơ/ảnh thẻ đã cấp sau khi chủ thẻ xác nhận PIN tại thành phần cục bộ. Không cấp đè lên thẻ đã cá nhân hóa; mã nhân viên bất biến theo applet hiện tại.
7. Thu hồi thẻ trên backend, đồng bộ trạng thái lên đúng ảnh khi có thẻ. Không thể coi thu hồi là tạm dừng có thể mở lại; cấp lại dùng thẻ và Card ID mới.
8. Đặt chu kỳ PIN/khóa; cấp khoản hạn mức có số lượt, lý do, hạn nhận. Admin tạo khoản cấp chưa làm tăng số dư cho đến khi chủ thẻ ký nhận.
9. Theo dõi kiểm soát phát hành, chính sách một/hai người duyệt nếu cấu hình, audit, sự cố và sao lưu. Không sửa trực tiếp chữ ký hoặc trạng thái SUCCEEDED để vượt kiểm tra.

## 4. Chức năng Developer

1. Chọn dự án được phân công, upload APK Android đã ký. Backend tự đọc package/version/chứng chỉ, tính SHA-256 và kiểm policy; không gõ hash thay nội dung file.
2. Chọn APK từ kho để tạo yêu cầu: môi trường, thiết bị, người duyệt, lý do. Backend gắn requester/releaseId, revision và metadata APK.
3. Sửa bản nháp của mình, gửi duyệt, rút/gửi lại khi trạng thái cho phép. Không sửa file phía sau artifact đã duyệt.
4. Theo dõi ký/từ chối/triển khai; tải APK, so sánh và xem bằng chứng trong dự án.
5. Tạo yêu cầu rollback từ deployment trước đó của đúng thiết bị. Rollback phải qua vòng ký duyệt mới; không tái dùng approval đã tiêu.
6. Không có form PIN, cấp thẻ, cấp hạn mức hay nút chạy triển khai khi chỉ có Developer.

## 5. Chức năng Approver

1. Kết nối đúng thẻ của tài khoản; xem Card ID/chủ thẻ/số lần thử. **Connect chưa xác thực PIN** và không tự tạo thẻ/PIN.
2. Xác thực PIN và bằng chứng ECC; PIN mới đúng 6 chữ số, đổi PIN không trùng hiện tại hoặc lần đổi trước; sai 3 lần liên tiếp khóa thẻ. Không có xem lại PIN hoặc reset/unblock trong phạm vi hiện tại.
3. Đọc hồ sơ/ảnh từ thẻ; email được cập nhật theo quyền hiện tại; định danh và ảnh do Admin quản lý có xác nhận của chủ thẻ.
4. Vào Hạn mức ký, chọn khoản cấp chờ nhận, kết nối thẻ và nhập PIN để ký nhận. Không yêu cầu chọn APK ở bước nhận lượt.
5. Xem hàng chờ được phân công, so sánh APK đang cài/đề nghị, kiểm quyền Android và cảnh báo; xác nhận nội dung rồi lấy descriptor để ký.
6. Ký phát hành/rollback bằng thẻ. Mỗi quyết định phê duyệt mới tiêu một lượt; việc gửi lại cùng bằng chứng để đối soát không được tiêu lần hai. Từ chối có lý do không tạo chữ ký duyệt.
7. Ký hủy approval của mình khi được phép; không trừ thêm lượt vì hủy và không tự gỡ APK đã cài.
8. **Kiêm triển khai:** chọn approval/group còn hiệu lực, thiết bị và runner, xem báo cáo kiểm chứng, prepare rồi xác nhận chạy. Người chạy phải là người đã prepare và còn Approver trong dự án.
9. Đọc kết quả runner, phiên bản/hash quan sát trên thiết bị. Khi UNKNOWN phải đối soát job cũ, không tự bấm chạy lại bằng chứng đã dùng.
10. Xem lịch sử dự án, biên nhận thẻ và archive/ACK sau khi hệ thống xác minh. Thẻ có lô tối đa 32 biên nhận; lưu trữ đã xác minh để giải phóng lô, không ghi đè bằng chứng chưa lưu.

## 6. Quy tắc không được mất khi gộp role

- Requester không được ký duyệt yêu cầu do mình tạo, kể cả Admin có nhiều role.
- Triển khai là quyền Approver của dự án; KHÔNG buộc người triển khai phải là người đã ký nếu chính sách không yêu cầu. Việc chạy một job vẫn ràng buộc người đã prepare.
- Approver chỉ triển khai khi yêu cầu đã đủ chữ ký, kể cả chính sách hai người. Gộp role không được bỏ quorum, freeze hay expiry.
- Commit phải kiểm lại chữ ký, đúng descriptor/revision/project/environment/device, hash file APK thực tế, package/chứng chỉ, trạng thái quyền/thẻ/PIN/khóa, baseline hiện hành và approval chưa dùng.
- Backend tiêu approval một lần trước khi runner gọi ADB. Mất phản hồi không tự cài lại. Idempotency, expected_version và khóa đồng thời phải được giữ.
- Runner là thành phần kỹ thuật có credential riêng, không phải role người dùng. App không lấy runner token/private key, không ký thay thẻ.
- Thu hồi thẻ hoặc gỡ Approver chặn các hành động và lượt duyệt chưa dùng theo trạng thái backend. Dữ liệu lịch sử/public key không bị xóa theo role.
- Quyền đọc dự án không đồng nghĩa đọc hồ sơ, ảnh hoặc NVM của người khác. Không cho thành viên thường xem audit toàn hệ thống.
- PIN đi trong app/frame cục bộ → bridge → applet, không tới backend quản lý; log che PIN. Giữ mã hóa AES trên thẻ, AES-GCM DB/backup và Argon2id mật khẩu như hiện tại.

## 7. Card ID và trạng thái cấp thẻ

| Khái niệm | Ý nghĩa |
|---|---|
| Slot ID/ID ảnh Oracle | ID bản mô phỏng vật lý, tạo khi tạo ảnh trống |
| Card ID | Backend dùng UUID v4 khi tạo enrollment; ghi một lần khi cá nhân hóa; giữ nguyên qua connect/restart/đổi PIN/rollover |
| User ID | ID tài khoản nhận thẻ, được ràng buộc trong registry và applet |
| Chưa đọc danh tính | Chưa biết ảnh đó đã cấp hay chưa; không được suy ra là thẻ trống |
| Chưa cá nhân hóa | Thẻ trống chưa có chủ/PIN nghiệp vụ; ID toàn 0 trong phản hồi thẻ không phải Card ID hợp lệ |
| Đã cấp nhưng chưa xác thực | Có chủ và PIN, cần chủ thẻ nhập PIN trong phiên mới |
| Sai chủ thẻ | Đang đặt ảnh của tài khoản khác vào cùng đầu đọc; Admin cần chọn đúng ảnh |

Tạo enrollment rồi retry cùng idempotency key giữ cùng Card ID; enrollment chưa hoàn tất không đồng nghĩa đã cấp thẻ. Không sinh ID mới mỗi lần kết nối, không lấy tên chủ thẻ làm ID. Unique constraint xử lý trùng UUID nếu có; không dùng Card ID như bí mật xác thực.

## 8. Quy trình demo

1. Admin tạo dự án A/B, tài khoản dev và người duyệt; gán đúng vai trò trong từng dự án.
2. Admin tạo ảnh Oracle mới, chọn dùng ảnh mới, cấp thẻ/PIN cho người duyệt. Không dùng lại ảnh của người cũ để cấp đè.
3. Chủ thẻ đăng nhập Approver, connect: phải thấy đúng chủ/Card ID, chưa xác thực PIN; nhập PIN đúng thì đọc hồ sơ được.
4. Admin tạo khoản cấp; Approver ký nhận bằng PIN/ECC, số dư trên thẻ và backend khớp.
5. Developer upload APK v1 có launcher, tạo và gửi yêu cầu cho Approver khác mình.
6. Approver kiểm tra, ký; mở Triển khai, prepare và chạy qua runner; quan sát app v1 trên Emulator.
7. Lặp với v2; Developer tạo rollback về v1, Approver ký riêng rồi triển khai.
8. Demo trường hợp bị chặn: sai chủ thẻ, thiếu quota, chưa đủ duyệt, APK đổi hash, approval dùng lại, thẻ thu hồi và dự án bị khóa.

## 9. Việc phải làm trong code khi triển khai

1. Backend: thay kiểm tra quyền OPERATOR ở prepare/commit/report/reconcile/bridge-run bằng APPROVER, kiểm soát truy cập theo project và người prepare; không chỉ sửa menu.
2. Web/app: role picker chỉ Developer/Approver; menu triển khai thuộc Approver, lịch sử dự án dùng quyền đọc. Admin thuần không hiện nghiệp vụ ký/cài.
3. Bridge/runner: cập nhật guard của endpoint chạy và mô tả actor; giữ token runner, owner binding và quy tắc consume một lần.
4. Dữ liệu membership: APPROVER cũ giữ nguyên; DEVELOPER giữ nguyên. **Không tự biến toàn bộ OPERATOR/AUDITOR thành APPROVER**, vì sẽ cấp thêm quyền ký. Lập danh sách và để Admin quyết định tài khoản nào thực sự trở thành Approver; những người còn lại không có membership sau khi bỏ role cũ.
5. Quiesce các job đang chạy; job PREPARED/UNKNOWN cũ giữ bằng chứng và xử lý đối soát/hủy đúng trạng thái trước khi đổi quyền. Không xóa audit, chữ ký, Card ID hoặc NVM. Thu hồi phiên khi quyền thay đổi để xác thực lại.
6. Xuất OpenAPI từ backend khi enum/quyền thay đổi; sinh type web, cập nhật model Android, seed/mock và tài liệu. Không sửa JSON contract bằng tay.
7. Kiểm thử API trực tiếp: Developer/Admin thuần không prepare/run; Approver đúng dự án được chạy; sai project, sai actor, self-approval, revoke, freeze, quorum và replay bị chặn. Thử hai tài khoản/thẻ mới khác ID, reconnect giữ ID và PIN đúng mở dữ liệu sau restart.

Mô hình này giảm số vai trò cho bài lab, đồng thời chấp nhận việc cùng một Approver vừa ký vừa triển khai. Đây là quyết định nghiệp vụ; không mô tả hệ thống mới còn ba người độc lập ở cả ba bước.


## 8. Trạng thái triển khai ngày 06/12/2026

- Backend/bridge/web: đã đổi enum, guard, picker, menu, mock/seed và hợp đồng OpenAPI; prepare/run thuộc Approver của đúng dự án, đúng người chuẩn bị. Admin thuần không có quyền nghiệp vụ ngầm.
- Runtime PostgreSQL `releasepass_original` đã lên migration `0017`. Hai tài khoản demo `operator`, `auditor` bị vô hiệu hóa, gỡ membership và thu hồi phiên. Giữ hàng người dùng để tra cứu lịch sử; không xóa chữ ký, bản phát hành hoặc NVM. Không tự nâng các membership cũ thành quyền ký.
- Sao lưu AES-256-GCM trước migration ở D và E; đã phục hồi DB cách ly, đối chiếu dữ liệu và 978 tệp.
- Kiểm thử: backend 73 đạt, 11 native opt-in bỏ qua trong suite thường; Oracle native riêng 7 ca đạt và ca browser triển khai Approver đạt sau khi cập nhật kỳ vọng role. Web 82 unit và 44 E2E đạt; lint, typecheck và build đạt. Ca runner native dùng AndroidStub; không coi đó là cài APK thật trên Emulator.
- Luồng tạo tài khoản mới → gán Approver → tạo ảnh Oracle trống → cấp thẻ/PIN → đăng nhập chủ thẻ → Connect → xác thực PIN → reconnect giữ Card ID đã đạt trên web thật. Card ID UUIDv4 do backend tạo khi enrollment; Slot ID của ảnh giả lập là mã khác.
- Android: chỉ giữ tài liệu, không bàn giao bản APK đổi role. Nhóm app cần thực hiện theo APP_ARCHITECTURE_3_ROLES.md.
